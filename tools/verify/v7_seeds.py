"""V7 몬테카를로 잡음: 인격마다 씨앗 K개로 다시 돌려 시뮬 값의 씨앗 사이 표준편차와 순위 흔들림을 잰다 (2026-12-18 검증).

씨앗: k=0 은 생산 씨앗(인격 id, 강적 id+1, 키워드 값도 id = data/sim.json 과 같음), k>=1 은 id + 1,000,000 x k.
점수에 들어가는 실행만 돈다 (보스 + 한 번도 안 채워진 조건 다시 돌리기, 강적 합, 키워드 끄고 다시 = sim._main_one 중 coverage·need 빼고).

예:
  # 전체 명단, 다른 씨앗 3개, 200회 (4코어 약 4분, 1코어 약 10~15분) + 종합 판단 순위로 전파 (score.py 순위까지, 씨앗마다 약 10초)
  python tools/verify/v7_seeds.py --ids all --seeds 3 --trials 200 --procs 4 --simjson --propagate
  # 시행 수 척도(√n) 확인: 층화 표본 12명, 50~800회, 씨앗 4개 (보스만)
  python tools/verify/v7_seeds.py --ids sample:12 --seeds 4 --trials 50,100,200,400,800 --parts boss --tag scaling --procs 4
결과: V7_OUT(기본 /tmp/limbus_verify/v7)/seeds_<tag>.json (원값), noise_<tag>.json (요약), noise_prop_<tag>.json (전파).
"""
import argparse
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tests", "verify"))
import numpy as np  # noqa: E402
import _v7_lib as L  # noqa: E402

SEED_STEP = 1_000_000


def seed_of(iid, k):
    return None if k == 0 else iid + SEED_STEP * k


def parse_ids(s):
    if s == "all":
        return [i["id"] for i in L.senv().ids()]
    if s.startswith("sample:"):
        return L.stratified_sample(int(s.split(":")[1]))
    return [int(x) for x in s.split(",") if x]


_PARTS = ("boss", "strong", "kwv")


def _task(t):
    iid, k, trials, turns = t
    t0 = time.time()
    try:
        o = L.sim_one(iid, seed=seed_of(iid, k), trials=trials, turns=turns, parts=_PARTS)
    except Exception as e:   # 한 인격이 깨져도 나머지는 계속 (요약에 실패로 남긴다)
        return iid, k, trials, {"error": repr(e)}, time.time() - t0
    return iid, k, trials, o, time.time() - t0


def load_prev(paths):
    """앞서 돌린 seeds_*.json 들의 원값 {(iid, k, trials): 값}. 같은 씨앗·시행 수는 결정적이라 다시 돌리지 않고 이어 붙인다 (--reuse)."""
    prev = {}
    for p in paths:
        d = json.load(open(p, encoding="utf-8"))
        if d.get("turns", 8) != 8:
            continue
        for o in d["runs"]:
            if "sim_total" in o and "error" not in o:
                prev[(o["id"], o["k"], o["trials"])] = {"id": o["id"], **{x: v for x, v in o.items() if x not in ("id", "k", "trials")}}
    return prev


def run(ids, seeds, trials_list, turns=8, procs=1, parts=_PARTS, reuse_committed=True, log=True, prev=None):
    """{(iid, k, trials): 값}. k=0·trials=200·turns=8·전체 parts 면 커밋된 sim.json 값을 쓴다 (짝 인격 빼고, 테스트가 같음을 확인).
    prev(load_prev) 에 있는 (인격, 씨앗, 시행 수)는 다시 돌리지 않는다."""
    global _PARTS
    _PARTS = tuple(parts)
    L.senv()
    cs = {o["id"]: o for o in L.committed_sim_list()}
    pairs = set(L.pair_map()) | set(L.pair_map().values())
    res, tasks = {}, []
    for T in trials_list:
        for iid in ids:
            for k in range(seeds + 1):
                if prev and (iid, k, T) in prev and turns == 8 and set(parts) == {"boss", "strong", "kwv"}:
                    res[(iid, k, T)] = prev[(iid, k, T)]
                elif (reuse_committed and k == 0 and T == 200 and turns == 8 and set(parts) == set(_PARTS) == {"boss", "strong", "kwv"}
                        and iid in cs and iid not in pairs):
                    o = cs[iid]
                    res[(iid, k, T)] = {"id": iid, **{x: o.get(x) for x in L.NUM_KEYS if x in o}, "sim_shared": o.get("sim_shared"),
                                        "sim_never": o.get("sim_never") or [], "sim_reuse_rate": o.get("sim_reuse_rate") or {}}
                else:
                    tasks.append((iid, k, T, turns))
    # 오래 걸리는 시행 수부터 (풀 끝에 긴 작업이 남지 않게)
    tasks.sort(key=lambda t: -t[2])
    t0 = time.time()
    done = 0
    if procs > 1 and len(tasks) > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(procs) as pool:
            for iid, k, T, o, dt in pool.imap_unordered(_task, tasks, chunksize=1):
                res[(iid, k, T)] = o
                done += 1
                if log and done % 50 == 0:
                    print(f"[v7_seeds] {done}/{len(tasks)} {time.time() - t0:.0f}s", flush=True)
    else:
        for t in tasks:
            iid, k, T, o, dt = _task(t)
            res[(iid, k, T)] = o
            done += 1
            if log and done % 50 == 0:
                print(f"[v7_seeds] {done}/{len(tasks)} {time.time() - t0:.0f}s", flush=True)
    return res


def composite(o, row):
    """score.py 가 섞는 시뮬 값 (simv): 피해 = log1p(직접 피해 x 광역 + 직접 피해가 당긴 흐트러짐 팀 몫), 키워드 = log1p(키워드 값), 합 = 보스·강적 합 평균, 생존."""
    aoe = 1 + 0.3 * min(max((row.get("aoe_ratio") or 1) - 1, 0), 2)
    stg = (o.get("sim_stg_team") or 0.0) - (o.get("sim_stg_kw") or 0.0)
    return {"x_dmg": math.log1p(max(0.0, (o.get("sim_dmg") or 0) * aoe + stg)),
            "x_kw": math.log1p(max(0.0, o.get("sim_kwv") or 0)),
            "x_clash": ((o.get("sim_clash") or 0) + (o.get("sim_clash_strong") or 0)) / 2 if "sim_clash_strong" in o else None,
            "x_surv": o.get("sim_surv"),
            "sim_total": o.get("sim_total")}


KEYS = ("sim_total", "sim_dmg", "sim_clash", "sim_clash_strong", "sim_kwv", "sim_surv", "x_dmg", "x_kw", "x_clash", "x_surv")


def summarize(res, ids, seeds, T):
    """씨앗 사이 잡음 요약 (trials=T)."""
    rows = L.committed_metrics()
    K = seeds + 1
    good = [i for i in ids if all(isinstance(res.get((i, k, T)), dict) and "error" not in res[(i, k, T)] and res[(i, k, T)].get("sim_total") is not None
                                  for k in range(K))]
    vals = {}   # key -> array [n_ids, K]
    for key in KEYS:
        a = []
        for i in good:
            row = []
            for k in range(K):
                o = res[(i, k, T)]
                c = composite(o, rows.get(i, {}))
                v = c.get(key) if key.startswith("x_") or key == "sim_total" else o.get(key)
                row.append(np.nan if v is None else float(v))
            a.append(row)
        vals[key] = np.array(a, float)
    out = {"trials": T, "seeds": K, "n": len(good), "failed": sorted(set(ids) - set(good)), "per_key": {}, "per_id": {}}
    for key, a in vals.items():
        if np.isnan(a).all():
            continue
        sd = np.nanstd(a, axis=1, ddof=1)
        mu = np.nanmean(a, axis=1)
        between = float(np.nanvar(mu, ddof=1))
        within = float(np.nanmean(sd ** 2))
        rel = sd / np.where(np.abs(mu) > 1e-9, np.abs(mu), np.nan)
        sp = [spr for k1 in range(K) for k2 in range(k1 + 1, K)
              for spr in [L.spearman(a[:, k1], a[:, k2])]]
        kd = [L.kendall(a[:, k1], a[:, k2]) for k1 in range(K) for k2 in range(k1 + 1, K)]
        # 씨앗마다 순위 -> 인격별 순위 표준편차
        rk = np.array([L.rankdata(-a[:, k]) for k in range(K)]).T
        rsd = rk.std(axis=1, ddof=1)
        # 생산 값(k=0) 순위에서 이웃끼리 구별되는가: |차이| < 1.96 x sqrt(sd1² + sd2²) 이면 구별 못 함 (한 번 돌린 값끼리 비교)
        o0 = np.argsort(-a[:, 0])
        indist = 0
        for p, q in zip(o0[:-1], o0[1:]):
            if abs(a[p, 0] - a[q, 0]) < 1.96 * math.sqrt(sd[p] ** 2 + sd[q] ** 2):
                indist += 1
        out["per_key"][key] = {
            "mean_sd": float(np.nanmean(sd)), "median_rel_sd": float(np.nanmedian(rel)), "p90_rel_sd": float(np.nanpercentile(rel, 90)),
            "max_rel_sd": float(np.nanmax(rel)),
            "reliability": round(1 - within / between, 5) if between else None,   # 1 - 씨앗 분산 / 인격 사이 분산
            "spearman_min": round(float(np.nanmin(sp)), 5), "spearman_mean": round(float(np.nanmean(sp)), 5),
            "kendall_min": round(float(np.nanmin(kd)), 5),
            "rank_sd_mean": round(float(rsd.mean()), 3), "rank_sd_p90": round(float(np.percentile(rsd, 90)), 3), "rank_sd_max": round(float(rsd.max()), 3),
            "adjacent_indist": indist, "adjacent_pairs": len(o0) - 1,
            # 순위 표준편차는 대략 1/√시행 에 비례 -> 모든 인격 순위 SD < 1 이 되는 시행 수 (가장 흔들리는 인격 기준), 평균 기준
            "trials_for_rank_sd1_max": int(math.ceil(T * max(1.0, float(rsd.max())) ** 2)),
            "trials_for_rank_sd1_mean": int(math.ceil(T * max(1.0, float(rsd.mean())) ** 2)),
        }
        for n_, i in enumerate(good):
            d = out["per_id"].setdefault(str(i), {})
            d[key] = {"mean": round(float(mu[n_]), 4), "sd": round(float(sd[n_]), 4), "rank_sd": round(float(rsd[n_]), 2),
                      "rank_min": int(rk[n_].min()), "rank_max": int(rk[n_].max())}
    nev = {}
    for i in good:
        sets = [tuple(sorted(res[(i, k, T)].get("sim_never") or [])) for k in range(K)]
        if len(set(sets)) > 1:
            nev[str(i)] = [len(s) for s in sets]
    out["never_differs"] = nev   # 씨앗마다 '한 번도 안 채워진 조건' 묶음이 달라지는 인격 (해석 몫·반만 치기가 바뀌는 불연속 잡음)
    return out


def scaling(res, ids, seeds, trials_list, key="sim_total"):
    """시행 수별 씨앗 SD x √시행 (√n 척도면 일정)."""
    K = seeds + 1
    tab = {}
    for i in ids:
        r = {}
        for T in trials_list:
            v = [res.get((i, k, T), {}).get(key) for k in range(K)]
            v = [x for x in v if isinstance(x, (int, float))]
            if len(v) >= 2:
                r[T] = float(np.std(v, ddof=1))
        tab[str(i)] = r
    agg = {}
    for T in trials_list:
        s = [tab[i][T] for i in tab if T in tab[i]]
        agg[T] = {"mean_sd": float(np.mean(s)), "mean_sd_x_sqrtT": float(np.mean(s) * math.sqrt(T))}
    # 로그 기울기: log(SD) ~ a + b log(T), √n 이면 b = -0.5
    xs, ys = [], []
    for i in tab:
        for T, s in tab[i].items():
            if s > 0:
                xs.append(math.log(T))
                ys.append(math.log(s))
    b = float(np.polyfit(xs, ys, 1)[0]) if len(xs) > 2 else None
    return {"key": key, "per_trials": agg, "loglog_slope": b, "per_id": tab}


def propagate(res, ids, seeds, T=200, tag="main", log=True):
    """다른 씨앗 sim.json 으로 score.py 를 종합 판단 순위까지 돌려 커밋 순위와 비교 (잡음만으로 바뀌는 순위).
    T 가 200 이 아니면 생산 씨앗(k=0)도 그 시행 수로 다시 돌린 것이라 k=0 부터 전파한다 (v7_ci.py 는 그때 커밋 값 대신 k=0 을 씀)."""
    files, ks = [], (range(1, seeds + 1) if T == 200 else range(0, seeds + 1))
    for k in ks:
        runs = {i: res[(i, k, T)] for i in ids if isinstance(res.get((i, k, T)), dict) and "error" not in res[(i, k, T)]}
        files.append(L.save(f"sim_seed{k}_T{T}_{tag}.json", L.alt_simjson(runs)))
    out = propagate_files(files, tag, log, ks=list(ks))
    out["trials"] = T
    return out


def propagate_files(files, tag="main", log=True, ks=None):
    """sim.json 사본들로 종합 판단 순위·점수를 다시 내고 커밋 값과 비교. 점수 표준편차로 이웃 순위가 잡음 안인지도 본다."""
    m = L.committed_metrics()
    base = {i: m[i]["rank_holistic"] for i in m}
    out = {"seeds": [], "ranks": {}, "scores": {}}
    pairs = list(zip(ks or range(1, len(files) + 1), files))

    def one(kp):   # 씨앗마다 score.py 하위 프로세스 하나 (스레드로 나란히, V7_PROP_PROCS 개)
        k, p = kp
        sl = json.load(open(p, encoding="utf-8"))
        return k, p, L.fast_rank(L.make_run_dir(f"prop{k}_{tag}", sim_list=sl))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max(1, int(os.environ.get("V7_PROP_PROCS") or os.cpu_count() or 1))) as ex:
        done = list(ex.map(one, pairs))
    for k, p, r in done:
        alt = {i: r[i]["rank_holistic"] for i in r}
        c = L.rank_compare(base, alt)
        c["k"] = k
        c["simjson"] = p
        out["seeds"].append(c)
        out["ranks"][k] = alt
        out["scores"][k] = {i: r[i]["score_holistic"] for i in r}
        if log:
            print(f"[v7_seeds] 씨앗 {k}: 종합 판단 순위 평균 |Δ| {c['mean_abs']}, 최대 {c['max_abs']}, 등급 바뀜 {c['tier_flips']}, 상위 10 같음 {c['top10_same_set']}", flush=True)
    # 인격마다 씨앗 사이 종합 판단 순위 구간 (커밋 포함)
    iv, sd = {}, {}
    for i in base:
        rs = [base[i]] + [out["ranks"][k][i] for k in out["ranks"] if i in out["ranks"][k]]
        iv[str(i)] = [min(rs), max(rs)]
        ss = [m[i]["score_holistic"]] + [out["scores"][k][i] for k in out["scores"] if i in out["scores"][k]]
        sd[i] = float(np.std(ss, ddof=1)) if len(ss) > 1 else 0.0
    out["interval"] = iv
    out["mean_interval_width"] = float(np.mean([b - a for a, b in iv.values()]))
    out["score_sd"] = {str(i): round(v, 5) for i, v in sd.items()}
    out["score_sd_mean"] = float(np.mean(list(sd.values())))
    # 커밋 종합 판단 순위에서 이웃 둘의 점수 차가 잡음(1.96 x √(sd1² + sd2²)) 안이면 '구별 못 함'
    order = sorted(base, key=lambda i: base[i])
    ind = [(a, b) for a, b in zip(order[:-1], order[1:])
           if abs(m[a]["score_holistic"] - m[b]["score_holistic"]) < 1.96 * math.sqrt(sd[a] ** 2 + sd[b] ** 2)]
    out["adjacent_indist"] = len(ind)
    out["adjacent_pairs"] = len(order) - 1
    out["adjacent_indist_top20"] = sum(1 for a, b in ind if base[a] < 20)
    # 등급 경계(S/A, A/B, B/C, C/D)를 사이에 둔 이웃 중 구별 못 하는 쌍
    n = len(order)
    out["tier_boundary_indist"] = [(a, b, base[a], base[b]) for a, b in ind if L.tier_of(base[a] - 1, n) != L.tier_of(base[b] - 1, n)]
    return out


def decompose(simjson, tag="dec"):
    """한 씨앗의 잡음을 두 길로 나눈다: (a) 재사용 빈도(sim_reuse_rate -> score 계산식 재사용 지표)만 바꾼 것,
    (b) 섞는 시뮬 값(피해·키워드·합·생존·해석 비율)만 바꾼 것. 각각 종합 판단 순위 비교."""
    import copy
    m = L.committed_metrics()
    base = {i: m[i]["rank_holistic"] for i in m}
    alt = {o["id"]: o for o in json.load(open(simjson, encoding="utf-8"))}
    com = L.committed_sim_list()
    a_ = copy.deepcopy(com)
    b_ = copy.deepcopy(com)
    for o in a_:
        if o["id"] in alt:
            o["sim_reuse_rate"] = alt[o["id"]].get("sim_reuse_rate", o.get("sim_reuse_rate"))
    for o in b_:
        if o["id"] in alt:
            for k in L.NUM_KEYS + ("sim_never", "sim_shared"):
                if k in alt[o["id"]]:
                    o[k] = alt[o["id"]][k]
    out = {}
    for name, sl in (("reuse_rate_only", a_), ("mix_only", b_)):
        r = L.fast_rank(L.make_run_dir(f"{tag}_{name}", sim_list=sl))
        out[name] = L.rank_compare(base, {i: r[i]["rank_holistic"] for i in r})
    return out


def signal(tag="sig"):
    """시뮬을 섞는 효과 자체의 크기: sim_weight=0 (시뮬 안 섞음) 순위와 커밋 순위의 차이. 잡음 크기를 견줄 잣대."""
    m = L.committed_metrics()
    base = {i: m[i]["rank_holistic"] for i in m}
    r = L.fast_rank(L.make_run_dir(f"{tag}_simw0", {"assumptions.sim_weight": 0.0}))
    return L.rank_compare(base, {i: r[i]["rank_holistic"] for i in r})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="sample:24")
    ap.add_argument("--seeds", type=int, default=3, help="생산 씨앗 말고 더 돌릴 씨앗 수")
    ap.add_argument("--trials", default="200")
    ap.add_argument("--turns", type=int, default=8)
    ap.add_argument("--procs", type=int, default=int(os.environ.get("SIM_PROCS") or 1))
    ap.add_argument("--parts", default="boss,strong,kwv")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--simjson", action="store_true", help="(--ids all) 다른 씨앗 sim.json 을 V7_OUT 에 쓴다")
    ap.add_argument("--propagate", action="store_true", help="(--ids all) 그 sim.json 으로 종합 판단 순위 비교")
    ap.add_argument("--prop-trials", type=int, default=None, help="전파할 시행 수 (기본 200, 없으면 가장 큰 값)")
    ap.add_argument("--reuse", default=None, help="앞서 돌린 seeds_*.json (쉼표): 같은 (인격, 씨앗, 시행 수)는 다시 안 돌림")
    ap.add_argument("--from-files", default=None, help="시뮬 없이 이미 만든 sim_seed*.json (쉼표) 으로 전파·분해만")
    a = ap.parse_args()
    if a.from_files:
        files = a.from_files.split(",")
        tag = a.tag or "files"
        pr = propagate_files(files, tag)
        pr["decompose"] = decompose(files[0], tag)
        pr["signal_simw0"] = signal(tag)
        L.save(f"noise_prop_{tag}.json", pr)
        print("[v7_seeds] 분해:", {k: (v["mean_abs"], v["max_abs"]) for k, v in pr["decompose"].items()},
              "시뮬 섞기 효과(sim_weight=0):", pr["signal_simw0"]["mean_abs"], pr["signal_simw0"]["max_abs"])
        return
    ids = parse_ids(a.ids)
    trials = [int(x) for x in a.trials.split(",")]
    tag = a.tag or f"{a.ids.replace(':', '')}_K{a.seeds}"
    t0 = time.time()
    prev = load_prev([p if os.path.isabs(p) else os.path.join(L.OUT, p) for p in a.reuse.split(",")]) if a.reuse else None
    res = run(ids, a.seeds, trials, a.turns, a.procs, a.parts.split(","), prev=prev)
    el = time.time() - t0
    L.save(f"seeds_{tag}.json", {"ids": ids, "seeds": a.seeds, "trials": trials, "turns": a.turns, "elapsed": el,
                                 "runs": [{"id": i, "k": k, "trials": T, **({x: v for x, v in o.items() if x != "id"} if isinstance(o, dict) else {})}
                                          for (i, k, T), o in sorted(res.items())]})
    summ = {"elapsed_sim": round(el, 1), "procs": a.procs, "by_trials": {T: summarize(res, ids, a.seeds, T) for T in trials}}
    if len(trials) > 1:
        summ["scaling"] = {key: scaling(res, ids, a.seeds, trials, key) for key in ("sim_total", "sim_dmg", "sim_clash")}
    L.save(f"noise_{tag}.json", summ)
    for T, s in summ["by_trials"].items():
        pk = s["per_key"]["sim_total"]
        print(f"[v7_seeds] T={T} n={s['n']} sim_total: 상대 SD 중앙 {pk['median_rel_sd']:.4f}, 씨앗 사이 스피어만 최소 {pk['spearman_min']}, "
              f"순위 SD 평균 {pk['rank_sd_mean']} 최대 {pk['rank_sd_max']}, 이웃 구별 못 함 {pk['adjacent_indist']}/{pk['adjacent_pairs']}")
    if "scaling" in summ:
        print("[v7_seeds] log SD ~ log 시행 기울기 (√n 이면 -0.5):", {k: round(v["loglog_slope"], 3) for k, v in summ["scaling"].items() if v["loglog_slope"] is not None})
    if a.simjson or a.propagate:
        T = a.prop_trials or (200 if 200 in trials else max(trials))
        if T not in trials:
            sys.exit("--prop-trials 는 --trials 안에 있어야 한다")
        pr = propagate(res, ids, a.seeds, T, tag)
        if a.ids == "all" and T == 200:
            pr["decompose"] = decompose(pr["seeds"][0]["simjson"], tag)
            pr["signal_simw0"] = signal(tag)
        L.save(f"noise_prop_{tag}.json", pr)
    print(f"[v7_seeds] 끝 {time.time() - t0:.0f}s, 결과 {L.OUT}")


if __name__ == "__main__":
    main()
