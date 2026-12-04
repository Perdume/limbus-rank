"""거울 던전 기프트를 시뮬레이터에 넣어 인격별·덱별로 기프트 있음/없음 피해를 잰다 (2026-12-04 사용자
"인격, 조합별로 기프트 영향을 판정해서 점수, 평균딜, 최종딜 등등으로 내도록", "인격마다. 조합마다, 소속마다 전부 다른법이니 / 방식은 알아서 결정해").

덱: deck_picks.json 의 덱마다 출전 7명을 그 덱의 기프트 묶음을 들고 / 없이 돌린다 (같은 난수 씨앗).
    묶음 (2026-12-04 사용자 "편성으로 덱을 구성했을때 이 덱이 얼마나 강할지 보여주는 척도", "거울던전 기준으로 했을때 기프트 점수랑 개수, 티어에
    제한을 두지말아봐"): 칸 수·개수·등급·시작 기프트 제한 없이, 시뮬에 효과가 있는 현재 기프트 중 덱에 맞는 것 전부를 ++ 로 (all_in).
    2026-12-04 사용자 "거울던전에서 상태가 99가 되어도 그 대미지는 주된 대미지가 아니야 / 오히려 기프트를 이용해서 딜을 넣는게 더 유용할테지":
    덱 키워드가 아닌 키워드 기프트도 전부 넣는다 (예전에는 뺐음). 빼던 까닭(그 키워드를 거는 인원이 없는 덱도 기프트만으로 대상 상태가 99)은
    인격 시뮬이 대상 [파열]·[침잠]·[출혈] 횟수를 자기 타격으로만 줄인 탓이라 giftfx.SHARED 로 고쳤다 (다른 팀원도 같이 줄임).
    fams(덱 키워드 = deck_picks keys + 그 키워드를 거는 출전 인원 3명 이상)는 덱 카드에 보이는 정보로만 남긴다.
    조합 결과와 그 재료는 같이 들 수 없어 (게임 규칙) 결과를 들고 재료를 뺀다 (재료가 가장 적게 겹치는 조합법 하나).
    기프트 효과는 giftfx.GiftRun: 인격의 스킬·소속, 덱의 팀원 속성·소속 인원, 편성 1·2번 전용 효과를 따진다.
    팀 키워드 공급도 덱 맥락으로: 자기 키워드는 같은 키워드 팀원 수 / 4 배, 적중마다 터지는 [파열]·[침잠]은 팀원이 걸면 자기 키워드가 아니어도 (진동은 진동 폭발을 쓰는 인격만).
    턴 종료 [화상] 발동은 대상에 한 번이라 (자신 + 화상 팀원) 수로 나눈 몫만 (기본 시뮬 sim.json 은 인격마다 전부 셈).
인격: 그 인격이 출전하는 덱 중 거울 던전 점수가 가장 높은 덱. 출전하는 덱이 없으면 키워드나 소속이 맞는 덱(없으면 거울 1위 덱)에서
    같은 수감자(없으면 거울 점수가 가장 낮은 인원)와 바꿔 넣고 그 편성으로 묶음을 다시 고른다.
범용 기프트만 (현재 범용 기프트 중 시뮬에 효과가 있는 것 전부 ++) 든 경우도 같은 맥락으로 돌려 기준값 c0 를 잡는다.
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
# 키워드 기프트 묶음 -> 그 키워드를 거는 인격 속성 (giftval.ident_attr). 덱 keys 에 없어도 출전 인원 3명 이상이 걸면 덱에 맞는 것으로
FAM = {"출혈": ("출혈부여",), "화상": ("화상부여",), "진동": ("진동부여",), "파열": ("파열부여", "파열"), "침잠": ("침잠부여", "침잠부여2"),
       "충전": ("충전획득", "충전소모"), "호흡": ("호흡획득",)}
ALWAYS = ("범용", "참격", "관통", "타격")
FAM_MIN = 3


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
    GV = W["GV"]
    W["kw"] = {r["id"]: r["keyword"] for r in GV.rows}
    W["name"] = {r["id"]: r["name"] for r in GV.rows}
    W["eff"] = sorted(GF.COVERED & set(W["kw"]))   # 시뮬에 효과가 있는 현재 기프트


def families(keys, T):
    """덱에 맞는 키워드 기프트 묶음: 덱 키워드 + 그 키워드를 거는 출전 인원이 FAM_MIN 명 이상인 키워드."""
    return sorted((set(keys or ()) & set(FAM)) | {f for f, at in FAM.items() if max(T.get(a, 0) for a in at) >= FAM_MIN})


def resolve(ids):
    """조합 결과와 재료를 같이 들 수 없다 (giftval.Bundler.ok 와 같은 규칙: 조합법마다 재료가 하나라도 있으면 안 됨).
    결과를 들고, 지금 든 재료가 가장 적게 겹치는 조합법 하나의 재료를 뺀다. 재료가 다시 조합 결과인 경우를 위해 깊은 조합부터."""
    GV = W["GV"]
    nm, idn = W["name"], {v: k for k, v in W["name"].items()}
    held = set(ids)

    def depth(r, seen=()):
        if r not in GV.recipe or r in seen:
            return 0
        return 1 + max((depth(idn[n], seen + (r,)) for rc in GV.recipe[r] for n in rc if n in idn), default=0)
    for r in sorted((r for r in held if r in GV.recipe), key=lambda r: -depth(r)):
        if r not in held:
            continue
        hn = {nm[g] for g in held}
        if all(rc & hn for rc in GV.recipe[r]):
            rc = min(GV.recipe[r], key=lambda rc: (len(rc & hn), sorted(rc)))
            held -= {idn[n] for n in rc if n in idn}
    return sorted(held)


def all_in(fams=None):
    """제한 없는 묶음 [[id, 2], ...]: 시뮬에 효과가 있는 현재 기프트 전부 ++ (키워드 가리지 않음, fams 는 쓰지 않음)."""
    ok = set(ALWAYS) | set(FAM)
    return [[g, 2] for g in resolve(g for g in W["eff"] if W["kw"][g] in ok)]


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


def fixer_last(team, slots):
    """편성 순서가 가장 느린 해결사 (롤모델)."""
    fx = [j for j in team if W["GV"].IA.get(j, {}).get("해결사")]
    return max(fx, key=lambda j: slots.get(j, 0)) if len(fx) >= 2 else None


def job(args):
    """(인격 id, 묶음 또는 None, T, 자리, 소속 인원, 공급, 맥락 사실) -> 시뮬 결과 (짝 인격은 평균)."""
    i, bundle, T, slot, ta, sup, info = args
    outs = []
    for p in parts(i):
        x = W["idx"][p]
        # 기프트 없음도 빈 묶음 GiftRun 으로 돌린다: 정적 배율·화상 몫 셈이 기프트 있음과 같게
        G = GF.GiftRun(x, bundle or [], collections.Counter(T), slot=slot, team_assoc=ta, info=info)
        G.burn_w = 1 / (1 + 4 * sup.get("Combustion", 0)) if "Combustion" in sup else 1.0
        G.sup = set(sup)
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
    i, bundle, T, slot, ta, sup, info = a
    return json.dumps([i, bundle, sorted(T.items()) if bundle is not None else None, slot if bundle is not None else None,
                       sorted(ta.items()) if bundle is not None else None, sorted(sup.items()), sorted(info.items()) if bundle is not None else None],
                      ensure_ascii=False)


def main():
    load()
    GV, rows, decks = W["GV"], W["rows"], W["decks"]
    miss = GF.coverage(W["kw"])
    if miss:
        print("[giftsim] 장부에 없는 현재 기프트 (효과도 시뮬 밖 사유도 없음):", miss)
    floor = [[g, 2] for g in resolve(g for g in W["eff"] if W["kw"][g] == "범용")]
    ctx = {}    # 맥락 이름 -> (team, bundle, T, slots, ta, fams)
    for d in decks:
        T = dict(GV.deck_attr(d["team"], (d.get("ego") or {}).get("loadout")))
        fm = families(d.get("keys"), T)
        b = all_in(fm)
        ctx["deck:" + d["key"]] = (d["team"], b, T, slots_for(d["team"], b), team_assoc(d["team"]), fm)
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
        fm = families(d.get("keys"), A)
        b = all_in(fm)
        nm = f"swap:{d['key']}:{i}"
        ctx[nm] = (team, b, dict(A), slots_for(team, b), team_assoc(team), fm)
        home[i] = (nm, "바꿔 넣음 (" + d["key"] + " 덱, " + W["idx"][out_]["title_kr"] + " " + W["idx"][out_]["sinner_kr"] + " 대신)")
    jobs = {}

    def need(i, c, gift):
        team, b, T, sl, ta, _ = ctx[c]
        sup = supply_for(i, team)
        info = {"fixer_last": fixer_last(team, sl) == i}
        a = (i, b if gift == "deck" else floor if gift == "floor" else None, T, sl.get(i), ta, sup, info)
        k = key_of(a)
        jobs[k] = a
        return k
    plan_d = {c: {i: (need(i, c, None), need(i, c, "deck"), need(i, c, "floor")) for i in ctx[c][0]} for c in ctx if c.startswith("deck:")}
    plan_i = {i: (need(i, c, None), need(i, c, "deck"), need(i, c, "floor")) for i, (c, _) in home.items()}
    ks = list(jobs)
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
        p["fams"] = ctx[home[i][0]][5]
        out_i[i] = p
    c0 = sum(v["floor_lg"] for v in out_i.values() if v.get("floor_lg") is not None) / max(1, sum(1 for v in out_i.values() if v.get("floor_lg") is not None))
    out_d = {}
    for c, mem in plan_d.items():
        ms = []
        for i, (kb, kg, kf) in mem.items():
            p = pack(kb, kg)
            f = pack(kb, kf)
            if p and f:
                ms.append({"id": i, **{k: p[k] for k in ("base_avg", "gift_avg", "base_8", "gift_8", "gain", "lg", "base_last", "gift_last")},
                           "floor_avg": f["gift_avg"], "floor_8": f["gift_8"], "floor_last": f["gift_last"], "floor_lg": f["lg"]})
        if not ms:
            continue
        team, b, *_, fm = ctx[c]
        tb, tg_ = sum(m["base_8"] for m in ms), sum(m["gift_8"] for m in ms)
        out_d[c[5:]] = {"team": team, "bundle": [g for g, _ in b], "fams": fm, "members": ms,
                        "team_base_avg": round(sum(m["base_avg"] for m in ms), 1), "team_gift_avg": round(sum(m["gift_avg"] for m in ms), 1),
                        "team_base_last": round(sum(m["base_last"] for m in ms), 1), "team_gift_last": round(sum(m["gift_last"] for m in ms), 1),
                        "team_base_8": round(tb, 1), "team_gift_8": round(tg_, 1), "gain": round(tg_ / tb - 1, 3),
                        "mean_lg": round(sum(m["lg"] for m in ms) / len(ms), 4),
                        # 범용 기프트만 든 경우 (키워드·공격 유형 기프트가 더하는 몫을 보이려고)
                        "team_floor_avg": round(sum(m["floor_avg"] for m in ms), 1), "team_floor_8": round(sum(m["floor_8"] for m in ms), 1),
                        "team_floor_last": round(sum(m["floor_last"] for m in ms), 1),
                        "mean_lg_floor": round(sum(m["floor_lg"] for m in ms) / len(ms), 4)}
    json.dump({"c0": round(c0, 4), "trials": TRIALS, "floor": [g for g, _ in floor], "rule": "all_in",
               "n_effect": len(W["eff"]), "n_current": len(W["kw"]), "skip": {str(g): GF.SKIP[g] for g in sorted(GF.SKIP) if g in W["kw"]},
               "identities": {str(k): v for k, v in out_i.items()}, "decks": out_d},
              open(os.path.join(D, "gift_sim.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    gs = sorted(v["gain"] for v in out_i.values())
    print(f"[giftsim] 인격 {len(out_i)}명: 기프트 배율 중앙 x{1 + gs[len(gs) // 2]:.2f} (범위 x{1 + gs[0]:.2f} ~ x{1 + gs[-1]:.2f}), 범용만 기준 c0 = x{math.exp(c0):.2f}")
    dg = sorted(out_d.items(), key=lambda kv: -kv[1]["mean_lg"])
    print("[giftsim] 덱 기프트 배율 상위:", ", ".join(f"{k} x{math.exp(v['mean_lg']):.2f}" for k, v in dg[:6]), "/ 하위:",
          ", ".join(f"{k} x{math.exp(v['mean_lg']):.2f}" for k, v in dg[-4:]))


if __name__ == "__main__":
    main()
