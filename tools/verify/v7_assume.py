"""V7 가정 민감도: config.json assumptions 의 가정값을 하나씩 ±δ(기본 25%) 바꿔 종합 판단 순위가 얼마나 움직이는지 (2026-12-18 검증).

두 갈래.
  score  : score.py 만 쓰는 가정값 (상태이상 계수, 반격·추가 행동 비율, 광역 가치, 시뮬 비중, 치명타율, 종합 판단 비중 …).
           바꾼 config.json 으로 score.py 를 종합 판단 순위까지 돌린다 (한 번 약 10초). --lhs N 이면 모두 함께 바꾼 라틴 하이퍼큐브 N개도.
  sim    : 시뮬레이터 가정값 (적 일방 공격 확률, 보스 문턱 간격, 흐트러짐 턴, 팀 키워드 인원, 공명 확률 …)과 전투 턴 수(--turns).
           sim.main 순서대로 팀 키워드 공급·부정 효과·아군 버프·보스 팀 평균(사전 실행)을 다시 잰 뒤 인격을 다시 돌린다 (같은 씨앗 = 공통 난수).
           --ids all --propagate 면 바꾼 sim.json 으로 종합 판단 순위까지. 표본(--ids sample:N)이면 표본 안 시뮬 순위만 (표본만 바꿔 끼우면 z 정규화가 치우친다).
주의: run.py 는 score -> sim -> score 라 score 가정값이 sim 입력(metrics.json psv_dmg·psv_power)에도 닿을 수 있으나, 여기선 score 단계만 바꾼다 (2차 효과 제외).

예 (전체, 4코어):
  python tools/verify/v7_assume.py score --procs 4 --lhs 40                       # 약 5분
  python tools/verify/v7_assume.py sim --ids all --procs 4 --propagate --turns 6,10,12   # 약 25~35분
축소판 (지금 돌린 것):
  python tools/verify/v7_assume.py score --procs 1 --lhs 12
  python tools/verify/v7_assume.py sim --ids sample:24 --procs 1 --turns 6,10,12
결과: V7_OUT/assume_score.json, assume_lhs.json, assume_sim_<tag>.json
"""
import argparse
import copy
import json
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tests", "verify"))
sys.path.insert(0, HERE)
import numpy as np  # noqa: E402
import _v7_lib as L  # noqa: E402

# (경로, 종류): f = 실수 ±δ, i = 정수 ±1, l = 목록 전체 x(1±δ)
SCORE_PARAMS = [
    ("assumptions.status_damage_coef.Combustion", "f"), ("assumptions.status_damage_coef.Laceration", "f"),
    ("assumptions.status_damage_coef.Burst", "f"), ("assumptions.status_damage_coef.Sinking", "f"),
    ("assumptions.status_damage_coef.Vibration", "f"),
    ("assumptions.counter_rate", "f"), ("assumptions.extra_auto_rate", "f"), ("assumptions.extra_swap_rate", "f"),
    ("assumptions.aoe_value", "f"), ("assumptions.sim_weight", "f"), ("assumptions.crit_rate_poise", "f"),
    ("assumptions.crit_rate_other", "f"), ("assumptions.unbreakable_value", "f"), ("assumptions.form_uptime", "f"),
    ("assumptions.reuse_cond", "f"), ("assumptions.reuse_review_cap", "f"), ("assumptions.enemy_head_chance", "f"),
    ("assumptions.surv_adj_weight", "f"),
    ("assumptions.reuse_var_n", "i"), ("assumptions.reuse_neg_effects.base", "i"), ("assumptions.reuse_neg_effects.cond", "i"),
    ("assumptions.clash_panel_size", "f"),
    ("presets.holistic.weights.c_damage", "f"), ("presets.holistic.weights.c_clash", "f"),
    ("presets.holistic.weights.c_keyword", "f"), ("presets.holistic.weights.c_support", "f"),
]
DEFAULTS = {"assumptions.surv_adj_weight": 0.2}   # config 에 없고 score.py 기본값

SIM_PARAMS = [
    ("assumptions.sim_state.enemy_free", "f"), ("assumptions.sim_state.boss_stagger_gap", "f"),
    ("assumptions.sim_state.stagger_turns", "f"), ("assumptions.sim_state.boss_hp_end", "f"),
    ("assumptions.team_kw_mates", "i"), ("assumptions.sim_state.resonance", "l"), ("assumptions.sim_state.resonance_abs", "l"),
    ("assumptions.sim_state.team_dmg", "l"), ("assumptions.sim_state.pool_income", "l"), ("assumptions.sim_state.neg_team", "i"),
    ("assumptions.sim_state.enemy_level_diff", "i3"), ("assumptions.reuse_cond", "f"),
]
SIM_CORE = ["assumptions.sim_state.enemy_free", "assumptions.sim_state.boss_stagger_gap", "assumptions.sim_state.stagger_turns",
            "assumptions.team_kw_mates", "assumptions.sim_state.resonance", "assumptions.sim_state.boss_hp_end"]


def cfg0():
    return json.load(open(os.path.join(L.ROOT, "config.json"), encoding="utf-8"))


def base_val(cfg, path):
    try:
        return L.get_path(cfg, path)
    except (KeyError, IndexError):
        return DEFAULTS[path]


def perturbed(v, kind, sign, delta):
    if kind == "f":
        x = v * (1 + sign * delta)
        return int(round(x)) if isinstance(v, int) and not isinstance(v, bool) else x
    if kind == "i":
        return max(0, v + sign)
    if kind == "i3":
        return v + 3 * sign
    if kind == "l":
        return [x * (1 + sign * delta) for x in v]
    raise ValueError(kind)


def _clip(path, x):
    """확률 가정값은 [0, 1] 안으로."""
    prob = ("rate", "chance", "cond", "free", "uptime", "unbreakable", "hp_end", "resonance", "cap")
    if any(p in path for p in prob):
        if isinstance(x, list):
            return [min(1.0, max(0.0, y)) for y in x]
        if isinstance(x, float):
            return min(1.0, max(0.0, x))
    return x


# ── score 갈래 ──
def _score_job(job):
    name, patch = job
    rd = L.make_run_dir(name, patch)
    t0 = time.time()
    try:
        r = L.fast_rank(rd)
    except Exception as e:
        return name, patch, {"error": str(e)[-500:]}, time.time() - t0
    return name, patch, {i: {"rank": v["rank_holistic"], "tier": v["tier_holistic"], "score": v["score_holistic"]} for i, v in r.items()}, time.time() - t0


def run_jobs(jobs, procs):
    from concurrent.futures import ThreadPoolExecutor   # 작업마다 하위 프로세스(score.py)라 스레드로 충분
    out = []
    with ThreadPoolExecutor(max(1, procs)) as ex:
        for x in ex.map(_score_job, jobs):
            out.append(x)
            print(f"[v7_assume] {x[0]} {x[3]:.0f}s", flush=True)
    return out


def score_oat(delta, procs, params=None):
    cfg = cfg0()
    m = L.committed_metrics()
    base = {i: m[i]["rank_holistic"] for i in m}
    jobs = []
    for path, kind in SCORE_PARAMS:
        if params and path not in params and path.split(".")[-1] not in params:
            continue
        v = base_val(cfg, path)
        for sign in (-1, 1):
            nv = _clip(path, perturbed(v, kind, sign, delta))
            jobs.append((f"score_{path.split('.', 1)[1]}_{'m' if sign < 0 else 'p'}", {path: nv}))
    res = run_jobs(jobs, procs)
    return analyze(base, res, delta)


def analyze(base, res, delta):
    out = {"delta": delta, "params": {}, "per_id": {}}
    allr = {i: [base[i]] for i in base}
    who = {i: (0, None) for i in base}
    for name, patch, r, dt in res:
        if "error" in r:
            out["params"][name] = {"error": r["error"]}
            continue
        alt = {i: v["rank"] for i, v in r.items()}
        c = L.rank_compare(base, alt)
        c["patch"] = patch
        out["params"][name] = c
        for i in base:
            if i in alt:
                allr[i].append(alt[i])
                d = abs(alt[i] - base[i])
                if d > who[i][0]:
                    who[i] = (d, name)
    for i in base:
        out["per_id"][str(i)] = {"base": base[i], "min": min(allr[i]), "max": max(allr[i]), "width": max(allr[i]) - min(allr[i]),
                                 "max_shift": who[i][0], "by": who[i][1]}
    # 가정값마다 (−, +) 평균 |Δ순위|
    agg = {}
    for name, c in out["params"].items():
        if "error" in c:
            continue
        k = name[:-2]
        agg.setdefault(k, []).append(c["mean_abs"])
    out["ranking"] = sorted(((k, round(float(np.mean(v)), 3), round(float(np.max(v)), 3)) for k, v in agg.items()), key=lambda x: -x[1])
    out["fragile"] = sorted(((int(i), d["base"], d["min"], d["max"], d["by"]) for i, d in out["per_id"].items()), key=lambda x: -(x[3] - x[2]))[:20]
    return out


def lhs(n, delta, procs, seed=11):
    """연속 score 가정값을 모두 함께 [1-δ, 1+δ] 배로 (라틴 하이퍼큐브). 정수 가정값은 그대로."""
    cfg = cfg0()
    m = L.committed_metrics()
    base = {i: m[i]["rank_holistic"] for i in m}
    ps = [(p, k) for p, k in SCORE_PARAMS if k == "f"]
    rnd = random.Random(seed)
    cols = []
    for _ in ps:
        u = [(j + rnd.random()) / n for j in range(n)]
        rnd.shuffle(u)
        cols.append(u)
    jobs = []
    for j in range(n):
        patch = {}
        for (p, k), col in zip(ps, cols):
            f = 1 - delta + 2 * delta * col[j]
            v = base_val(cfg, p)
            x = v * f
            patch[p] = _clip(p, int(round(x)) if isinstance(v, int) and not isinstance(v, bool) else x)
        jobs.append((f"lhs_{j:03d}", patch))
    res = run_jobs(jobs, procs)
    out = {"n": n, "delta": delta, "samples": [], "scores": {}}
    R = {i: [] for i in base}
    for name, patch, r, dt in res:
        if "error" in r:
            continue
        alt = {i: v["rank"] for i, v in r.items()}
        c = L.rank_compare(base, alt)
        out["samples"].append({k: v for k, v in c.items() if k != "worst"})
        out["scores"][name] = {str(i): v["score"] for i, v in r.items()}   # v7_ci.py 가 잡음과 합친 순위 구간을 낼 때 쓴다
        for i in base:
            R[i].append(alt[i])
    out["mean_abs"] = float(np.mean([s["mean_abs"] for s in out["samples"]]))
    out["max_abs"] = int(max(s["max_abs"] for s in out["samples"]))
    out["top10_same_set_share"] = float(np.mean([s["top10_same_set"] for s in out["samples"]]))
    out["top1_same_share"] = float(np.mean([s["top1_same"] for s in out["samples"]]))
    out["tier_flips_mean"] = float(np.mean([s["tier_flips"] for s in out["samples"]]))
    out["per_id"] = {str(i): {"base": base[i], "p5": float(np.percentile(R[i], 5)), "p95": float(np.percentile(R[i], 95)),
                              "min": min(R[i]), "max": max(R[i])} for i in base if R[i]}
    out["widest"] = sorted(((int(i), d["base"], d["p5"], d["p95"]) for i, d in out["per_id"].items()), key=lambda x: -(x[3] - x[2]))[:20]
    return out


# ── sim 갈래 ──
def sim_prep(sim, E, turns=8, mates_changed=False):
    """sim.main 순서: 팀 키워드 공급 -> (인원 바뀌면) 부정 효과·아군 버프 -> 소속 아군 보정 -> 보스 팀 평균 사전 실행."""
    ids, rows, defs = E.ids(), E.rows(), E.defs()
    sim.NEVER.clear()
    sim._P.update(defs=defs, rows=rows)
    sim.TEAM_DMG[:] = []
    mates = sim._assume().get("team_kw_mates", 4)
    # main 에서 팀 키워드 공급을 잴 때는 부정 효과 수·아군 버프가 아직 비어 있다 (그 둘이 run_identity 에 들어가므로 같게 비운다)
    neg0, ally0 = dict(sim.TEAM_NEG_BY), dict(sim.ALLY_SUP)
    sim.TEAM_NEG_BY.clear()
    sim.ALLY_SUP.clear()
    sim.TEAM_KW_SUPPLY_BY.clear()
    sim.TEAM_KW_SUPPLY_BY.update(sim.measure_team_supply(ids, rows, defs, mates))
    if mates_changed:
        sim.TEAM_NEG_BY.update(sim.measure_neg_team(ids, mates))
        sim.ALLY_SUP.update(sim.measure_ally_supply(ids, mates))
    else:
        sim.TEAM_NEG_BY.update(neg0)
        sim.ALLY_SUP.update(ally0)
    sim.ASSOC.clear()
    sim.ASSOC.update(sim.measure_assoc(ids, mates))   # 위에서 잰 인격별 공급(PER_SUP)으로
    sim._P.update(defs=defs, rows=rows)
    pre = []
    for i in ids:
        o = sim.run_identity(i, rows.get(i["id"], {}), "boss", defs, seed=i["id"], trials=40, turns=turns)
        if o:
            pre.append((o["sim_thr"], o["sim_dmg"]))
    sim.TEAM_DMG[:] = [round(sum(x[0] for x in pre) / len(pre), 2), round(sum(x[1] for x in pre) / len(pre), 2)]
    return {"team_supply": dict(sim.TEAM_KW_SUPPLY_BY), "team_dmg": list(sim.TEAM_DMG)}


def _sim_job(job):
    name, patch, ids, turns = job
    os.environ["SIM_PROCS"] = "1"
    t0 = time.time()
    E = L.senv()
    sim = E.sim
    sim._assume()
    A0 = copy.deepcopy(sim._A)
    try:
        for p, v in patch.items():
            L.set_path(sim._A, p.split(".", 1)[1], v)
        prep = sim_prep(sim, E, turns=turns, mates_changed=any("team_kw_mates" in p for p in patch))
        runs = {}
        for iid in ids:
            o = L.sim_one(iid, trials=200, turns=turns)
            if o:
                runs[iid] = o
        return name, patch, turns, {"prep": prep, "runs": runs}, time.time() - t0
    except Exception as e:
        import traceback
        return name, patch, turns, {"error": traceback.format_exc()[-1500:]}, time.time() - t0
    finally:
        sim._A.clear()
        sim._A.update(A0)
        E.setup()


def sim_jobs(params, delta, ids, turns_list):
    cfg = cfg0()
    jobs = []
    for path, kind in SIM_PARAMS:
        if params is not None and path not in params and path.split(".")[-1] not in params:
            continue
        v = base_val(cfg, path)
        for sign in (-1, 1):
            nv = _clip(path, perturbed(v, kind, sign, delta))
            jobs.append((f"sim_{path.split('.')[-1]}_{'m' if sign < 0 else 'p'}", {path: nv}, ids, 8))
    for T in turns_list:
        jobs.append((f"turns_{T}", {}, ids, T))
    return jobs


def run_sim(jobs, procs):
    L.senv()
    out = []
    if procs > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(procs) as pool:
            for x in pool.imap_unordered(_sim_job, jobs, chunksize=1):
                out.append(x)
                print(f"[v7_assume] {x[0]} {x[4]:.0f}s", flush=True)
    else:
        for j in jobs:
            x = _sim_job(j)
            out.append(x)
            print(f"[v7_assume] {x[0]} {x[4]:.0f}s", flush=True)
    return out


def sim_analyze(res, ids, propagate=False, tag="x"):
    import v7_seeds as S
    rows = L.committed_metrics()
    cs = {o["id"]: o for o in L.committed_sim_list()}
    pairs = set(L.pair_map()) | set(L.pair_map().values())
    m = rows
    hbase = {i: m[i]["rank_holistic"] for i in m}
    out = {"params": {}, "ids": ids}
    allr = {}
    hr_all = {}
    if propagate:   # 바꾼 sim.json 마다 score.py 하위 프로세스 하나: 스레드로 나란히 (V7_PROP_PROCS 개)
        from concurrent.futures import ThreadPoolExecutor

        def one(x):
            name, patch, turns, r, dt = x
            sl = L.alt_simjson({int(k): v for k, v in r["runs"].items()})
            rd = L.make_run_dir(f"{tag}_{name}", sim_list=sl, cfg_patch={p: v for p, v in patch.items() if p == "assumptions.reuse_cond"})
            return name, L.fast_rank(rd)
        with ThreadPoolExecutor(max(1, int(os.environ.get("V7_PROP_PROCS") or os.cpu_count() or 1))) as ex:
            hr_all = dict(ex.map(one, [x for x in res if "error" not in x[3]]))
    for name, patch, turns, r, dt in res:
        if "error" in r:
            out["params"][name] = {"error": r["error"]}
            continue
        runs = {int(k): v for k, v in r["runs"].items()}
        ok = [i for i in ids if i in runs and i in cs and i not in pairs]
        d = {"patch": patch, "turns": turns, "prep": r["prep"], "secs": round(dt, 1), "n": len(ok)}
        for key in ("sim_total", "x_dmg", "x_kw", "x_clash", "x_surv"):
            b = [S.composite(cs[i], rows.get(i, {}))[key] for i in ok]
            a = [S.composite(runs[i], rows.get(i, {}))[key] for i in ok]
            if any(x is None for x in a + b):
                continue
            rb, ra = L.rankdata([-x for x in b]), L.rankdata([-x for x in a])
            d[key] = {"spearman": round(L.spearman(b, a), 4), "mean_abs_rank": round(float(np.mean(np.abs(rb - ra))), 3),
                      "max_abs_rank": float(np.max(np.abs(rb - ra))),
                      "rel_change_mean": round(float(np.mean(a) / np.mean(b) - 1), 4) if np.mean(b) else None}
        if propagate:
            hr = hr_all[name]
            alt = {i: hr[i]["rank_holistic"] for i in hr}
            d["holistic"] = L.rank_compare(hbase, alt)
            for i in alt:
                allr.setdefault(i, [hbase[i]]).append(alt[i])
        out["params"][name] = d
    if allr:
        out["per_id"] = {str(i): {"base": hbase[i], "min": min(v), "max": max(v)} for i, v in allr.items()}
        out["fragile"] = sorted(((i, hbase[i], min(v), max(v)) for i, v in allr.items()), key=lambda x: -(x[3] - x[2]))[:20]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["score", "sim"])
    ap.add_argument("--delta", type=float, default=0.25)
    ap.add_argument("--procs", type=int, default=1)
    ap.add_argument("--params", default=None, help="쉼표 목록 (경로 또는 끝 이름). sim 기본은 핵심 6개, 'all' 이면 전부")
    ap.add_argument("--lhs", type=int, default=0)
    ap.add_argument("--ids", default="sample:24")
    ap.add_argument("--turns", default="", help="sim: 비교할 전투 턴 수 (예 6,10,12)")
    ap.add_argument("--propagate", action="store_true")
    ap.add_argument("--tag", default=None)
    a = ap.parse_args()
    t0 = time.time()
    if a.mode == "score":
        ps = a.params.split(",") if a.params else None
        if not a.params or a.params != "none":
            o = score_oat(a.delta, a.procs, ps)
            o["elapsed"] = round(time.time() - t0, 1)
            L.save("assume_score.json", o)
            print("[v7_assume] score 가정값 ±%d%% 평균 |Δ순위| 상위:" % round(100 * a.delta), o["ranking"][:10])
        if a.lhs:
            t1 = time.time()
            o = lhs(a.lhs, a.delta, a.procs)
            o["elapsed"] = round(time.time() - t1, 1)
            L.save("assume_lhs.json", o)
            print(f"[v7_assume] LHS {a.lhs}개: 평균 |Δ순위| {o['mean_abs']:.2f}, 최대 {o['max_abs']}, 상위 10 같음 비율 {o['top10_same_set_share']:.2f}, 1위 같음 {o['top1_same_share']:.2f}")
    else:
        import v7_seeds as S
        ids = S.parse_ids(a.ids)
        params = None if a.params == "all" else (a.params.split(",") if a.params else SIM_CORE)
        if a.params == "none":
            params = []
        turns = [int(x) for x in a.turns.split(",") if x]
        jobs = sim_jobs(params, a.delta, ids, turns)
        tag = a.tag or a.ids.replace(":", "")
        res = run_sim(jobs, a.procs)
        o = sim_analyze(res, ids, propagate=a.propagate and a.ids == "all", tag=tag)
        o["elapsed"] = round(time.time() - t0, 1)
        L.save(f"assume_sim_{tag}.json", o)
        for k, v in o["params"].items():
            if "error" in v:
                print("[v7_assume]", k, "오류", v["error"][-300:])
                continue
            print(f"[v7_assume] {k}: sim_total 스피어만 {v['sim_total']['spearman']}, 표본 안 평균 |Δ순위| {v['sim_total']['mean_abs_rank']}, 평균 변화 {v['sim_total']['rel_change_mean']}"
                  + (f", 종합 판단 평균 |Δ| {v['holistic']['mean_abs']} 최대 {v['holistic']['max_abs']}" if "holistic" in v else ""))
    print(f"[v7_assume] 끝 {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
