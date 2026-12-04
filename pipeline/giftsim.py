"""거울 던전 기프트를 시뮬레이터에 넣어 인격별·덱별로 기프트 있음/없음 피해를 잰다 (2026-12-04 사용자
"인격, 조합별로 기프트 영향을 판정해서 점수, 평균딜, 최종딜 등등으로 내도록", "인격마다. 조합마다, 소속마다 전부 다른법이니 / 방식은 알아서 결정해").

덱: deck_picks.json 의 덱마다 출전 7명을 그 덱의 기프트 묶음(gift_bundle)을 들고 / 없이 돌린다 (같은 난수 씨앗).
    기프트 효과는 giftfx.GiftRun: 인격의 스킬·소속, 덱의 팀원 속성·소속 인원, 편성 1·2번 전용 효과를 따진다.
    팀 키워드 공급도 덱 맥락으로: 자기 키워드는 같은 키워드 팀원 수 / 4 배, 적중마다 터지는 [파열]·[침잠]은 팀원이 걸면 자기 키워드가 아니어도 (진동은 진동 폭발을 쓰는 인격만).
    턴 종료 [화상] 발동은 대상에 한 번이라 (자신 + 화상 팀원) 수로 나눈 몫만 (기본 시뮬 sim.json 은 인격마다 전부 셈).
인격: 그 인격이 출전하는 덱 중 거울 던전 점수가 가장 높은 덱. 출전하는 덱이 없으면 키워드나 소속이 맞는 덱(없으면 거울 1위 덱)에서
    같은 수감자(없으면 거울 점수가 가장 낮은 인원)와 바꿔 넣고 그 편성으로 묶음을 다시 고른다.
범용 기프트만(giftval 의 floor 묶음) 든 경우도 같은 맥락으로 돌려 기준값 c0 를 잡는다.
출력 data/gift_sim.json. 점수 반영은 score.py (K = 덱 시너지에서 쓰는 log 시뮬 피해 -> 인격 점수 기울기):
  인격 기프트 포함 점수 = 거울 던전 점수 + K x (ln 기프트 배율 − c0)
  덱 기프트 지원 = gift_weight x K x (출전 평균 ln 기프트 배율 − c0)
기프트 배율 = (기프트 있음 8턴 피해 x (1 + 보스 체력 비율 고정 피해 / 0.9)) / 기프트 없음 8턴 피해.
  보스는 8턴에 체력 90% 를 잃는다고 보므로(sim_state.boss_hp_end) 최대 체력 x% 고정 피해 = 팀 8턴 피해의 x/0.9.
"""
import collections
import json
import math
import multiprocessing
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim as S  # noqa: E402
import giftval as GVAL  # noqa: E402
import giftfx as GF  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
S5 = ("Laceration", "Burst", "Vibration", "Combustion", "Sinking")
ATTR = {"Laceration": ("출혈부여",), "Burst": ("파열부여", "파열"), "Vibration": ("진동부여",), "Combustion": ("화상부여",), "Sinking": ("침잠부여", "침잠부여2")}
TRIALS = 200
W = {}


def load():
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    W["idx"] = {x["id"]: x for x in json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))}
    W["rows"] = {r["id"]: r for r in json.load(open(os.path.join(D, "metrics.json"), encoding="utf-8"))["identities"]}
    W["defs"] = S.load_defs()
    S.TEAM_KW_SUPPLY_BY.clear()
    S.TEAM_KW_SUPPLY_BY.update({k: tuple(v) for k, v in json.load(open(os.path.join(D, "sim_team_supply.json"), encoding="utf-8")).items()})
    S.TEAM_NEG_BY.clear()
    S.TEAM_NEG_BY.update(json.load(open(os.path.join(D, "sim_team_neg.json"), encoding="utf-8")))
    S.ALLY_SUP.clear()
    S.ALLY_SUP.update({int(k): v for k, v in json.load(open(os.path.join(D, "sim_ally_supply.json"), encoding="utf-8")).items()})
    S.NEVER.clear()
    for o in json.load(open(os.path.join(D, "sim.json"), encoding="utf-8")):
        if o.get("sim_never"):
            S.NEVER[o["id"]] = set(o["sim_never"])
    W["GV"] = GVAL.Bundler(D, cfg.get("deck", {}).get("gift", {}))
    W["decks"] = json.load(open(os.path.join(D, "deck_picks.json"), encoding="utf-8"))


def parts(i):
    return [int(p) for p in str(W["rows"].get(i, {}).get("pair_ids") or i).split("/")]


def supply_for(i, team):
    """덱 맥락 팀 키워드 공급 {키워드: 배율}."""
    IA = W["GV"].IA
    x = W["idx"][i]
    own = {S.KW[k] for k in (x.get("keywords_kr") or []) if S.KW.get(k) in S5}
    out = {}
    for k in S5:
        mates = min(6, sum(1 for j in team if j != i and any(IA.get(j, {}).get(a) for a in ATTR[k])))
        if not mates:
            continue
        if k in own or k in ("Burst", "Sinking") or (k == "Vibration" and IA.get(i, {}).get("진동폭발")):
            out[k] = round(mates / 4, 3)
    return out


def slots_for(team, bundle):
    """편성 1·2번 전용 기프트를 받을 인원: 카포를 위하여는 [탄환] 인격, 죽음바라기는 파열 인격, 그 밖은 편성 앞자리 (가정)."""
    IA = W["GV"].IA
    g = {b[0] for b in bundle}
    order = list(team)
    if 9828 in g:
        order = sorted(order, key=lambda j: not IA.get(j, {}).get("탄환"))
    elif 9120 in g:
        order = sorted(order, key=lambda j: not (IA.get(j, {}).get("파열부여") or IA.get(j, {}).get("파열")))
    return {j: n + 1 for n, j in enumerate(order)}


def team_assoc(team):
    return dict(collections.Counter(a for j in team for a in (W["idx"][j].get("associations_kr") or [])))


def job(args):
    """(인격 id, 묶음 또는 None, T, 자리, 소속 인원, 공급) -> 시뮬 결과 (짝 인격은 평균)."""
    i, bundle, T, slot, ta, sup = args
    outs = []
    for p in parts(i):
        x = W["idx"][p]
        # 기프트 없음도 빈 묶음 GiftRun 으로 돌린다: 정적 배율·화상 몫 셈이 기프트 있음과 같게
        G = GF.GiftRun(x, bundle or [], collections.Counter(T), slot=slot, team_assoc=ta)
        G.burn_w = 1 / (1 + 4 * sup.get("Combustion", 0)) if "Combustion" in sup else 1.0
        r = S.run_identity(x, W["rows"].get(i, {}), "boss", W["defs"], seed=p, trials=TRIALS, supply=dict(sup), gifts=G)
        if r:
            outs.append((r, G.hp_frac))
    if not outs:
        return None
    n = len(outs)
    curve = [sum(o[0]["sim_curve"][t] for o in outs) / n for t in range(len(outs[0][0]["sim_curve"]))]
    return {"avg": sum(o[0]["sim_total"] for o in outs) / n, "kw": sum(o[0]["sim_kw"] for o in outs) / n,
            "curve": curve, "hp_frac": outs[0][1], "clash": sum((o[0]["sim_clash"] or 0) for o in outs) / n}


def key_of(a):
    i, bundle, T, slot, ta, sup = a
    return json.dumps([i, bundle, sorted(T.items()) if bundle is not None else None, slot if bundle is not None else None,
                       sorted(ta.items()) if bundle is not None else None, sorted(sup.items())], ensure_ascii=False)


def main():
    load()
    GV, rows, decks = W["GV"], W["rows"], W["decks"]
    floor = [[x["id"], x["lv"]] for x in GV.bundle(collections.Counter())[1]]
    ctx = {}    # 맥락 이름 -> (team, bundle, T, slots, ta)
    for d in decks:
        b = [[g, lv] for g, lv, _ in d["gift_bundle"]]
        T = dict(GV.deck_attr(d["team"], (d.get("ego") or {}).get("loadout")))
        ctx["deck:" + d["key"]] = (d["team"], b, T, slots_for(d["team"], b), team_assoc(d["team"]))
    # 인격의 맥락: 출전하는 덱 중 거울 점수가 가장 높은 덱, 없으면 키워드·소속이 맞는 덱에 바꿔 넣기
    by_m = sorted(decks, key=lambda d: -d.get("mirror_score", 0))
    home = {}
    for i in rows:
        if i not in W["idx"]:
            continue
        own = [d for d in by_m if i in d["team"]]
        if own:
            home[i] = ("deck:" + own[0]["key"], "출전")
            continue
        x = W["idx"][i]
        kws = set(x.get("keywords_kr") or [])
        asc = set(x.get("associations_kr") or [])
        cand = [d for d in by_m if kws & set(d.get("keys", [])) or asc & set([d["key"]] + d.get("aliases", []))] or by_m
        d = cand[0]
        sn = x["sinner_id"]
        team = list(d["team"])
        same = [j for j in team if W["idx"][j]["sinner_id"] == sn]
        out_ = same[0] if same else min(team, key=lambda j: rows.get(j, {}).get("score_mirror", 0))
        team[team.index(out_)] = i
        A = GV.deck_attr(team)
        b = [[x_["id"], x_["lv"]] for x_ in GV.bundle(A)[1]]
        nm = f"swap:{d['key']}:{i}"
        ctx[nm] = (team, b, dict(A), slots_for(team, b), team_assoc(team))
        home[i] = (nm, "바꿔 넣음 (" + d["key"] + " 덱, " + W["idx"][out_]["title_kr"] + " " + W["idx"][out_]["sinner_kr"] + " 대신)")
    jobs = {}

    def need(i, c, gift):
        team, b, T, sl, ta = ctx[c]
        sup = supply_for(i, team)
        a = (i, b if gift == "deck" else floor if gift == "floor" else None, T, sl.get(i), ta, sup)
        k = key_of(a)
        jobs[k] = a
        return k
    plan_d = {c: {i: (need(i, c, None), need(i, c, "deck")) for i in ctx[c][0]} for c in ctx if c.startswith("deck:")}
    plan_i = {i: (need(i, c, None), need(i, c, "deck"), need(i, c, "floor")) for i, (c, _) in home.items()}
    ks = list(jobs)
    miss = sorted({g for a in jobs.values() if a[1] for g, _ in a[1]} - GF.ENCODED)
    if miss:
        print("[giftsim] 효과를 넣지 않은 기프트 (시뮬에서 효과 없음):", miss)
    print(f"[giftsim] 시뮬 {len(ks)}건 (덱 {len(plan_d)}개, 인격 {len(plan_i)}명, 시행 {TRIALS}회 x 8턴)")
    with multiprocessing.Pool(max(1, min(8, (os.cpu_count() or 2)))) as pool:
        res = dict(zip(ks, pool.map(job, [jobs[k] for k in ks], chunksize=4)))

    def pack(kb, kg):
        b, g = res[kb], res[kg]
        if not b or not g or b["avg"] <= 0:
            return None
        hp = g["hp_frac"] / 0.9
        b8, g8 = sum(b["curve"]), sum(g["curve"]) * (1 + hp)
        return {"base_avg": round(b["avg"], 2), "gift_avg": round(g["avg"] * (1 + hp), 2),
                "base_last": round(b["curve"][-1], 2), "gift_last": round(g["curve"][-1] * (1 + hp), 2),
                "base_8": round(b8, 1), "gift_8": round(g8, 1), "gain": round(g8 / b8 - 1, 3), "lg": round(math.log(g8 / b8), 4),
                "hp_share": round(hp, 3), "kw_share_base": round(b["kw"] / b["avg"], 3) if b["avg"] else 0,
                "kw_share_gift": round(g["kw"] / g["avg"], 3) if g["avg"] else 0,
                "curve_base": [round(v, 1) for v in b["curve"]], "curve_gift": [round(v * (1 + hp), 1) for v in g["curve"]]}
    out_i = {}
    for i, (kb, kg, kf) in plan_i.items():
        p = pack(kb, kg)
        f = pack(kb, kf)
        if not p:
            continue
        p["floor_gain"] = f["gain"] if f else None
        p["floor_lg"] = f["lg"] if f else None
        p["ctx"], p["ctx_note"] = home[i][0].split(":")[1], home[i][1]
        out_i[i] = p
    c0 = sum(v["floor_lg"] for v in out_i.values() if v.get("floor_lg") is not None) / max(1, sum(1 for v in out_i.values() if v.get("floor_lg") is not None))
    out_d = {}
    for c, mem in plan_d.items():
        ms = []
        for i, (kb, kg) in mem.items():
            p = pack(kb, kg)
            if p:
                ms.append({"id": i, **{k: p[k] for k in ("base_avg", "gift_avg", "base_8", "gift_8", "gain", "lg", "base_last", "gift_last")}})
        if not ms:
            continue
        team, b, *_ = ctx[c]
        tb, tg_ = sum(m["base_8"] for m in ms), sum(m["gift_8"] for m in ms)
        out_d[c[5:]] = {"team": team, "bundle": b, "members": ms,
                        "team_base_avg": round(sum(m["base_avg"] for m in ms), 1), "team_gift_avg": round(sum(m["gift_avg"] for m in ms), 1),
                        "team_base_last": round(sum(m["base_last"] for m in ms), 1), "team_gift_last": round(sum(m["gift_last"] for m in ms), 1),
                        "team_base_8": round(tb, 1), "team_gift_8": round(tg_, 1), "gain": round(tg_ / tb - 1, 3),
                        "mean_lg": round(sum(m["lg"] for m in ms) / len(ms), 4)}
    json.dump({"c0": round(c0, 4), "trials": TRIALS, "floor": floor, "identities": {str(k): v for k, v in out_i.items()}, "decks": out_d},
              open(os.path.join(D, "gift_sim.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    gs = sorted(v["gain"] for v in out_i.values())
    print(f"[giftsim] 인격 {len(out_i)}명: 기프트 배율 중앙 x{1 + gs[len(gs) // 2]:.2f} (범위 x{1 + gs[0]:.2f} ~ x{1 + gs[-1]:.2f}), 범용만 기준 c0 = x{math.exp(c0):.2f}")
    dg = sorted(out_d.items(), key=lambda kv: -kv[1]["mean_lg"])
    print("[giftsim] 덱 기프트 배율 상위:", ", ".join(f"{k} x{math.exp(v['mean_lg']):.2f}" for k, v in dg[:6]), "/ 하위:",
          ", ".join(f"{k} x{math.exp(v['mean_lg']):.2f}" for k, v in dg[-4:]))


if __name__ == "__main__":
    main()
