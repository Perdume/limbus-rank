"""도상구축(베타) 데이터를 정리하고 도상구축 기준 순위를 계산한다. score.py, craft_sync.py 다음에 실행한다.

1. 코스트별 순위, 코스트 대비 성능, 시너지 묶음, 팩 (동기화 4단계 종합 판단 점수)
2. 동기화 1~4단계 점수 (data/craft_sync.json) + 도상구축 적 내성 상성 (craft_sim.enemy_pool/matchup)
3. 한 판 모의 실행 (craft_sim.Run, 가정값은 config.json craft.run):
   - 키워드 판 7개: 인격별로 끝까지 가진 확률·등장 확률·끝 동기화 -> 도상구축 점수(craft_score)·순위
   - 기준 판(목표 없음)과 덱 탭의 덱마다 한 판 -> 덱 순위(제5도상 출격 평균 + 덱 시너지 실현분)
4. 시작 편성 (동기화 1단계 점수 + 시너지)

입력: sources/ (openlethe schema-craft-*, enemy, abnormality-*), viewer/metrics.json, data/identities.json, data/craft_sync.json
출력: data/craft.json, data/craft_identities.csv, data/craft_decks.csv, data/craft_synergy.csv, data/craft_packs.csv, viewer/craft.json
"""
import csv
import itertools
import json
import os

import build

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
KW = {"Combustion": "화상", "Laceration": "출혈", "Vibration": "진동", "Burst": "파열", "Sinking": "침잠", "Breath": "호흡", "Charge": "충전"}
MODE = {"personality": "인격", "affiliation": "소속", "ego": "E.G.O", "sharedState": "공유 효과"}
STR = {1: "약", 2: "중", 3: "강"}
# 한 판 모의 실행 가정 (원본 데이터에 없는 진행). config.json craft.run 으로 덮어쓴다.
DEFAULT_RUN = {"normal_battles": [4, 4, 4, 4, 4],          # 도상마다 일반 전투 수
               "elite_battles": [0, 1, 1, 1, 1],           # 도상마다 정예 전투 수
               "temptation_chance": [0, 0, 0.5, 0.25, 0.25],  # 도상마다 유혹 방을 만날 확률
               "standby_w": 0.25,                          # 대기 인원 가치 (출격 1 대비)
               "target_bonus": 0.6,                        # 목표 편성 인격을 고를 때 얹는 가산
               "runs": 150, "seed": 7}


def main():
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    ccfg = cfg.get("craft", {})
    link_w = ccfg.get("link_weight", 0.1)
    src = cfg["sources"]
    st = os.path.join(ROOT, src["static"]["dir"], src["static"]["static_path"])
    kr = os.path.join(ROOT, src["localize_kr"]["dir"], src["localize_kr"]["kr_path"])
    one = lambda d: build.load_json(os.path.join(st, d, d + ".json"))["list"]
    cat = one("schema-craft-catalog")[0]
    dials = one("schema-craft-dials")[0]
    syn_raw = one("schema-craft-synergy")
    ui = {k: v.get("content", "") for k, v in build.load_loc(kr, "KR_", "LimtochessUI*.json").items()}

    metrics = json.load(open(os.path.join(ROOT, "viewer", "metrics.json"), encoding="utf-8"))
    rows = {r["id"]: r for r in metrics["identities"]}
    alias = {}  # 짝 인격의 두 번째 id -> 합친 행 id
    for r in metrics["identities"]:
        for p in str(r.get("pair_ids") or "").split("/"):
            if p:
                alias[int(p)] = r["id"]
    rid = lambda i: alias.get(i, i)
    egos = {e["id"]: e for e in metrics["egos"]}
    assoc_kr = {}
    for i in json.load(open(os.path.join(D, "identities.json"), encoding="utf-8")):
        assoc_kr.update(dict(zip(i.get("associations", []), i.get("associations_kr", []))))
    for p in cat["packDefinitionList"]:
        if p["labelKind"] == "ASSOCIATION":
            assoc_kr[p["labelCode"]] = p["desc"]
    assoc_kr.update({"BLACK_BEAST": "흑수", "EGO_EQUIPMENT": "E.G.O 장비", "FIXER": "해결사"})

    # 인격: 코스트와 코스트 대비 성능
    by = {}
    for p in cat["personalityList"]:
        i = rid(p["personalityId"])
        if i not in rows:
            continue
        e = by.setdefault(i, {"id": i, "costs": [], "kw": [], "assoc": []})
        e["costs"].append(p["cost"])
        e["kw"] += [KW.get(k, k) for k in p["keywords"] if KW.get(k, k) not in e["kw"]]
        e["assoc"] += [assoc_kr.get(a, a) for a in p["associations"] if assoc_kr.get(a, a) not in e["assoc"]]
    idents = list(by.values())
    for e in idents:
        r = rows[e["id"]]
        e["cost"] = max(e["costs"])  # 짝 인격은 둘 중 높은 코스트로 분류
        e["cost_sum"] = sum(e["costs"])
        e["slots"] = r.get("slots", 1)
        e["score"] = round(r["score_holistic"], 4)
        e["rank"] = r["rank_holistic"]
    n = len(idents)
    mx, my = sum(e["cost"] for e in idents) / n, sum(e["score"] for e in idents) / n
    slope = sum((e["cost"] - mx) * (e["score"] - my) for e in idents) / sum((e["cost"] - mx) ** 2 for e in idents)
    cost_mean = {}
    for c in range(7):
        g = sorted((e for e in idents if e["cost"] == c), key=lambda e: -e["score"])
        cost_mean[c] = round(sum(e["score"] for e in g) / len(g), 4) if g else 0
        for k, e in enumerate(g):
            e["cost_rank"], e["cost_n"] = k + 1, len(g)
    for e in idents:
        e["value"] = round(e["score"] - (my + slope * (e["cost"] - mx)), 4)  # 코스트로 기대되는 점수와의 차이
    for k, e in enumerate(sorted(idents, key=lambda e: -e["value"])):
        e["value_rank"] = k + 1
    E = {e["id"]: e for e in idents}

    # 시너지 묶음
    def side(x):
        if "personalityId" in x:
            return {"t": "id", "id": rid(x["personalityId"])}
        if "egoId" in x:
            return {"t": "ego", "id": x["egoId"], "name": egos.get(x["egoId"], {}).get("name", str(x["egoId"])), "sinner": egos.get(x["egoId"], {}).get("sinner", "")}
        names = "·".join(assoc_kr.get(c, c) for c in x["code"].split(","))
        return {"t": "group", "name": names, "ids": sorted({rid(i) for i in x["memberIds"] if rid(i) in E})}

    sets, in_sets = [], {}
    for s in syn_raw:
        links, mem = [], []
        for l in s["links"]:
            a, b = side(l["a"]), side(l["b"])
            links.append({"strength": l["strength"], "mode": MODE.get(l["mode"], l["mode"]), "mutual": bool(l.get("mutual")), "a": a, "b": b})
            for x in (a, b):
                for i in ([x["id"]] if x["t"] == "id" else x.get("ids", [])):
                    if i in E and i not in mem:
                        mem.append(i)
        core = [x["id"] for l in links for x in (l["a"], l["b"]) if x["t"] == "id" and x["id"] in E]
        core = sorted(set(core), key=core.index)
        mem.sort(key=lambda i: -E[i]["score"])
        top = mem[:7]
        item = {"id": s["id"], "name": ui.get(s["nameKey"], s["id"]), "links": links, "members": mem, "core": core,
                "strength": sum(l["strength"] for l in links), "max_strength": max(l["strength"] for l in links),
                "avg_score": round(sum(E[i]["score"] for i in top) / len(top), 4) if top else 0,
                "avg_cost": round(sum(E[i]["cost"] for i in mem) / len(mem), 2) if mem else 0,
                "core_cost": sum(E[i]["cost_sum"] for i in core)}
        sets.append(item)
        for i in mem:
            in_sets.setdefault(i, []).append(s["id"])
    sets.sort(key=lambda s: (len(s["members"]) < 2, -s["avg_score"]))  # 인격 1명짜리(E.G.O 연결)는 뒤로
    for k, s in enumerate(sets):
        s["rank"] = k + 1
    for e in idents:
        e["sets"] = in_sets.get(e["id"], [])

    # 팩
    packs = []
    for p in cat["packDefinitionList"]:
        ids = sorted({rid(i) for i in p["personalityIds"] if rid(i) in E}, key=lambda i: -E[i]["score"])
        if not ids:
            continue
        packs.append({"id": p["id"], "kind": {"KEYWORD": "키워드", "ASSOCIATION": "소속", "SINNER": "수감자"}.get(p["labelKind"], p["labelKind"]), "name": p["desc"],
                      "n": len(ids), "n_ego": len(p.get("egoIds", [])), "ids": ids,
                      "avg_score": round(sum(E[i]["score"] for i in ids) / len(ids), 4),
                      "top_score": round(sum(E[i]["score"] for i in ids[:5]) / len(ids[:5]), 4),
                      "avg_cost": round(sum(E[i]["cost"] for i in ids) / len(ids), 2),
                      "by_cost": [sum(1 for i in ids if E[i]["cost"] == c) for c in range(7)],
                      "value": sorted(ids, key=lambda i: -E[i]["value"])[:3]})
    packs.sort(key=lambda p: -p["avg_score"])
    for k, p in enumerate(packs):
        p["rank"] = k + 1

    # ── 동기화 단계별 점수와 적 상성 (2026-12-04 "도상구축 계산하도록 해봐") ──
    # s1~s4: 동기화 단계별 종합 판단 (pipeline/craft_sync.py, 4단계 눈금) + 도상구축 적 내성 상성.
    # 상성: 인격 스킬이 도상구축 적에게 받는 내성 보정 배율 / 전체 인격 평균 배율 만큼 피해 지표(계산식·시뮬)를 키우거나 줄여 종합 판단을 다시 잰다.
    import craft_sim as CS
    import par as PAR
    import craft_sync as CSY
    run_cfg = {**DEFAULT_RUN, **ccfg.get("run", {})}
    cr = one("schema-craft")[0]
    pool, esum = CS.enemy_pool(st, cat, one("schema-craft-enemy-set"), dials, cr, run_cfg)
    full = {i["id"]: i for i in json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))}
    mseg = {}
    for e in idents:
        ms = [CS.matchup(full[m], pool) for m in [e["id"]] + [int(p) for p in str(rows[e["id"]].get("pair_ids") or "").split("/") if p] if m in full]
        mseg[e["id"]] = {s: sum(x[s] for x in ms) / len(ms) for s in pool} if ms else {s: 1.0 for s in pool}
    avg_m = sum(sum(v.values()) / len(v) for v in mseg.values()) / len(mseg)
    rel = {i: sum(v.values()) / len(v) / avg_m for i, v in mseg.items()}
    rows4, sim4, _ = CSY.load_run(ROOT)
    SC = CSY.Scale(cfg)
    h0 = SC.run(rows4, sim4, fit=True)
    mod = {i: dict(r, **{k: (r.get(k) or 0) * rel.get(i, 1.0) for k in ("rot_dmg_psv", "burst_dmg_psv", "rot_dmg_sp45")}) for i, r in rows4.items()}
    msim = {i: dict(o, sim_dmg=o["sim_dmg"] * rel.get(i, 1.0)) for i, o in sim4.items()}
    h1 = SC.run(mod, msim, fit=False)
    syp = os.path.join(D, "craft_sync.json")
    sync = json.load(open(syp, encoding="utf-8"))["identities"] if os.path.exists(syp) else {}
    if not sync:
        print("[craft] 경고: data/craft_sync.json 이 없어 동기화 1~3단계 점수를 4단계로 둡니다 (python pipeline/craft_sync.py)")
    for e in idents:
        i, o = e["id"], sync.get(str(e["id"]), {})
        dh, ds = h1[i]["holistic"] - h0[i]["holistic"], h1[i]["solo"] - h0[i]["solo"]
        e["match"] = round(rel[i], 3)
        e["match_seg"] = [round(mseg[i][s] / avg_m, 3) for s in sorted(pool)]
        e["d_match"] = round(dh, 3)
        e["sync"] = [round(o.get(f"s{u}", e["score"]) + dh, 3) for u in (1, 2, 3, 4)]
        e["sync_solo"] = [round(o.get(f"solo{u}", rows[i].get("score_solo", e["score"])) + ds, 3) for u in (1, 2, 3, 4)]
        e["text"] = [o.get(f"text{u}", 1.0) for u in (1, 2, 3)]

    # ── 한 판 모의 실행 (craft_sim.Run): 키워드 런(인격별 획득 확률·동기화)과 덱 런(최종 편성 순위) ──
    ER = {e["id"]: {"cost": e["cost"], "cost_sum": e["cost_sum"], "sinners": rows[e["id"]]["sinner"].split("·"), "kw": e["kw"], "assoc": e["assoc"]} for e in idents}
    val = {e["id"]: [None] + e["sync_solo"] for e in idents}
    RUN = CS.Run(cat, dials, cr, ER, val, rid, run_cfg)
    n_runs, tb = run_cfg["runs"], run_cfg["target_bonus"]

    def start_for(target):   # 목표 편성 중 예산 안에 드는 인격 + 코스트 0~3 마다 동기화 1 점수 상위 6명
        gen = [i for c in range(4) for i in sorted((i for i in ER if ER[i]["cost_sum"] == c), key=lambda i: -val[i][1])[:6]]
        return RUN.start([i for i in target if ER[i]["cost_sum"] <= sc0["StartBudget"]] + gen)
    sc0 = dials["LimtoScenarioDials"]

    def run_one(job):
        """판 하나 (목표 편성, 씨앗, 목표 가산, 시너지, 팀) -> (시작 편성, 요약). RUN 의 목표·가산은 작업마다 새로 정하고 씨앗이 작업마다 정해져
        있어, 프로세스 여러 개로 나눠 돌려도 하나씩 돌 때와 값이 같다 (2026-12-11, 한 코어로 81초 중 88% 가 이 판들이었다)."""
        tgt, seed, tb_, syn, team = job
        RUN.target, RUN.tb = set(tgt), tb_
        stt = start_for(tgt)
        rs = RUN.simulate(tgt, stt, n_runs, seed, tb_)
        return stt, CS.summarize(RUN, rs, val, syn=syn, team=team)
    kws_ = list(KW.values())
    deck_l = list(metrics.get("decks", []))
    deck_tg = [[rid(i) for i in d["team"] + d.get("bench", []) if rid(i) in ER] for d in deck_l]
    jobs_ = ([([i for i in ER if kw in ER[i]["kw"]], run_cfg["seed"] + k, tb, None, None) for k, kw in enumerate(kws_)]
             + [([], run_cfg["seed"], 0.0, None, None)]
             + [(tg, run_cfg["seed"], tb, d.get("synergy_bonus", 0.0), [rid(i) for i in d["team"]]) for d, tg in zip(deck_l, deck_tg)])
    res_ = PAR.pmap(run_one, jobs_)
    # 하나씩 돌 때 마지막 판이 RUN 에 남기던 상태(출격 인원 sortie 등, 아래 출력이 읽음)를 부모에도: 0판 실행은 상태만 정함
    RUN.target, RUN.tb = set(jobs_[-1][0]), jobs_[-1][2]
    RUN.simulate(jobs_[-1][0], [], 0, jobs_[-1][1], jobs_[-1][2])
    kw_runs = {}
    for kw, (stt, sm) in zip(kws_, res_[:len(kws_)]):
        kw_runs[kw] = dict(sm, start=stt)
    for e in idents:
        ks = [kw_runs[k] for k in e["kw"] if k in kw_runs]
        if not ks:
            continue
        e["got_kw"] = round(sum(x["got"].get(e["id"], 0) for x in ks) / len(ks), 3)
        e["seen_kw"] = round(sum(x["seen"].get(e["id"], 0) for x in ks) / len(ks), 3)
        sy_ = [x["sync_end"][e["id"]] for x in ks if e["id"] in x["sync_end"]]
        e["sync_kw"] = round(sum(sy_) / len(sy_), 2) if sy_ else None
    for e in idents:   # 도상구축 점수: 키워드 런에서 모았을 때 끝에 닿는 동기화 단계의 점수 (못 모으면 3단계로 봄)
        s_ = e.get("sync_kw") or 3.0
        lo = int(s_)
        e["craft_score"] = round(e["sync"][lo - 1] + (s_ - lo) * (e["sync"][min(lo, 3)] - e["sync"][lo - 1]), 3)
    for k, e in enumerate(sorted(idents, key=lambda e: -e["craft_score"])):
        e["craft_rank"] = k + 1
    # 기준 판: 목표 없이 그때그때 가장 이득인 카드만 고른 판. 덱 판은 모두 같은 난수(seed)로 돌려 덱끼리 차이를 비교한다.
    base_start, base_run = res_[len(kws_)]
    craft_decks = []
    for k, (d, tgt, (stt, sm)) in enumerate(zip(deck_l, deck_tg, res_[len(kws_) + 1:])):
        craft_decks.append({"type": d["type"], "key": d["key"], "aliases": d.get("aliases"), "team": d["team"], "bench": d.get("bench", []),
                            "md_rank": d.get("rank"), "md_score": d.get("team_score"), "synergy": d.get("synergy_bonus"),
                            "start": stt, "start_cost": sum(ER[i]["cost_sum"] for i in stt), "seg_v": sm["seg_v"], "final": sm["seg_v"][-1],
                            "vs_base": round(sm["seg_v"][-1] - base_run["seg_v"][-1], 4),
                            "complete": sm["complete"], "avg_sync": sm["avg_sync"],
                            "members": [{"id": i, "got": sm["got"].get(i, 0.0), "sync": sm["sync_end"].get(i)} for i in tgt],
                            "gathered": round(sum(sm["got"].get(i, 0.0) for i in tgt) / max(1, len(tgt)), 3)})
    craft_decks.sort(key=lambda d: -d["final"])
    for k, d in enumerate(craft_decks):
        d["rank"] = k + 1

    # 시작 편성: 예산 안에서 인격 n명 (수감자 중복 없음). 점수는 동기화 1단계(+ 적 상성) 값
    sc = dials["LimtoScenarioDials"]
    budget, size = sc["StartBudget"], sc["StartRosterSize"]
    plinks = []  # (필요한 인격 집합 또는 인격 + 그룹, 세기)
    for s in sets:
        for l in s["links"]:
            a, b = l["a"], l["b"]
            if a["t"] == "id" and b["t"] == "id":
                plinks.append((a["id"], {b["id"]}, l["strength"], s["name"]))
            elif a["t"] == "id" and b["t"] == "group":
                plinks.append((a["id"], set(b["ids"]) - {a["id"]}, l["strength"], s["name"]))
    link_ids = {a for a, o, w, _ in plinks if w >= 2} | {i for a, o, w, _ in plinks if w >= 2 for i in o}
    keep = {0: 12, 1: 10, 2: 10, 3: 8, 4: 4, 5: 3, 6: 3}
    cand = []
    for c in range(7):
        g = sorted((e for e in idents if e["cost"] == c), key=lambda e: -e["score"])
        cand += g[:keep[c]] + [e for e in g[keep[c]:] if e["id"] in link_ids and c <= 3]
    sinners = lambda e: rows[e["id"]]["sinner"].split("·")
    found = []
    for n_pick in ({size, size - 1} if any(e["slots"] > 1 for e in cand) else {size}):
        for team in itertools.combinations(cand, n_pick):
            if sum(e["slots"] for e in team) != size or sum(e["cost_sum"] for e in team) > budget:
                continue
            ss = [x for e in team for x in sinners(e)]
            if len(set(ss)) != len(ss):
                continue
            ids = {e["id"] for e in team}
            hit = {}
            for a, o, w, name in plinks:
                if a in ids and o & ids:
                    hit[name] = max(hit.get(name, 0), w)
            bonus = sum(hit.values())
            base = sum(e["sync"][0] * e["slots"] for e in team) / size
            found.append((base + link_w * bonus, base, bonus, sorted(hit), [e["id"] for e in sorted(team, key=lambda e: -e["cost"])], sum(e["cost_sum"] for e in team)))
    found.sort(key=lambda t: -t[0])
    starts = []
    for t in found:
        if all(len(set(t[4]) & set(s["team"])) <= 2 for s in starts):
            starts.append({"team": t[4], "score": round(t[0], 3), "base": round(t[1], 3), "bonus": t[2], "sets": t[3], "cost": t[5]})
        if len(starts) >= 8:
            break

    lc, pk = dials["LimtoCatalog"], dials["LimtoPackDials"]
    meta = {"start_budget": budget, "start_size": size, "roster_cap": sc["RosterCapBySegment"], "max_sync": sc["MaxSync"], "unowned_sync_cap": sc["UnownedSyncCap"],
            "fragment_cost": sc["FragmentCostBySync"], "pack_size": sc.get("PackSize"), "pack_size_elite": sc.get("PackSizeElite"), "pack_choices": sc.get("PackChoiceCount"),
            "cost_appearance": pk["CostAppearanceMultiplier"], "card_sync_curve": pk["CardSyncCurve"],
            "cost_by_season": lc["CostBySeasonRank3"], "cost_delta_by_rank": lc["CostDeltaByRank"], "regular_delta": lc["RegularCostDelta"], "lcb_cost": lc["LcbCost"],
            "cost_mean": cost_mean, "slope": round(slope, 4), "link_weight": link_w,
            "cost_count": [sum(1 for e in idents if e["cost"] == c) for c in range(7)],
            "run": {k: v for k, v in run_cfg.items() if not k.startswith("_")}, "sortie": RUN.sortie, "completion_count": sc["CompletionStage1Count"],
            "sync_mean": [round(sum(e["sync"][u] for e in idents) / len(idents), 3) for u in range(4)],
            "match_range": [min(e["match"] for e in idents), max(e["match"] for e in idents)]}
    kw_out = {kw: {"seg_v": r["seg_v"], "complete": r["complete"], "avg_sync": r["avg_sync"], "start": r["start"],
                   "top": [i for i, _ in sorted(r["got"].items(), key=lambda t: -t[1])[:12]]} for kw, r in kw_runs.items()}
    out = {"meta": meta, "identities": idents, "synergies": sets, "packs": packs, "starts": starts,
           "decks": craft_decks, "kw_runs": kw_out, "enemy": esum,
           "base_run": {"seg_v": base_run["seg_v"], "complete": base_run["complete"], "avg_sync": base_run["avg_sync"], "start": base_start,
                        "top": [i for i, _ in sorted(base_run["got"].items(), key=lambda t: -t[1])[:12]]}}
    for p in (os.path.join(D, "craft.json"), os.path.join(ROOT, "viewer", "craft.json")):
        json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    nm = lambda i: f"{rows[i]['sinner']} {rows[i]['title']}"
    with open(os.path.join(D, "craft_identities.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "sinner", "title", "rarity", "cost", "score_holistic", "rank_holistic", "rank_in_cost", "cost_size", "value", "value_rank",
                    "craft_score", "craft_rank", "sync1", "sync2", "sync3", "sync4", "match", "kept_kw_run", "seen_kw_run", "end_sync_kw_run",
                    "keywords", "associations", "synergy_sets"])
        for e in sorted(idents, key=lambda e: e["craft_rank"]):
            r = rows[e["id"]]
            w.writerow([e["id"], r["sinner"], r["title"], r["rarity"], "+".join(map(str, e["costs"])), e["score"], e["rank"], e["cost_rank"], e["cost_n"], e["value"], e["value_rank"],
                        e["craft_score"], e["craft_rank"], *e["sync"], e["match"], e.get("got_kw", ""), e.get("seen_kw", ""), e.get("sync_kw") or "",
                        "/".join(e["kw"]), "/".join(e["assoc"]), "/".join(e["sets"])])
    with open(os.path.join(D, "craft_decks.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rank", "type", "deck", "md_rank", "seg1", "seg2", "seg3", "seg4", "seg5", "vs_base", "complete", "avg_sync", "gathered", "start_cost", "start"])
        for d in craft_decks:
            w.writerow([d["rank"], d["type"], d["key"], d["md_rank"], *d["seg_v"], d["vs_base"], d["complete"], d["avg_sync"], d["gathered"], d["start_cost"], " | ".join(nm(i) for i in d["start"])])
    side_txt = lambda x: nm(x["id"]) if x["t"] == "id" else (f"E.G.O {x['name']}" if x["t"] == "ego" else f"{x['name']} 소속 인격")
    with open(os.path.join(D, "craft_synergy.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["set", "rank", "avg_score_top7", "members", "avg_cost", "strength", "mode", "mutual", "a", "b"])
        for s in sets:
            for l in s["links"]:
                w.writerow([s["name"], s["rank"], s["avg_score"], len(s["members"]), s["avg_cost"], STR[l["strength"]], l["mode"], int(l["mutual"]), side_txt(l["a"]), side_txt(l["b"])])
    with open(os.path.join(D, "craft_packs.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "kind", "name", "rank", "identities", "egos", "avg_score", "top5_score", "avg_cost"] + [f"cost{c}" for c in range(7)] + ["best", "best_value"])
        for p in packs:
            w.writerow([p["id"], p["kind"], p["name"], p["rank"], p["n"], p["n_ego"], p["avg_score"], p["top_score"], p["avg_cost"]] + p["by_cost"]
                       + [" | ".join(nm(i) for i in p["ids"][:3]), " | ".join(nm(i) for i in p["value"])])
    print(f"[craft] 도상구축 인격 {len(idents)}개, 시너지 묶음 {len(sets)}개, 팩 {len(packs)}개, 시작 편성 {len(starts)}개 (코스트와 점수의 기울기 {slope:.3f})")
    print(f"[craft] 모의 실행: 기준 판 제5도상 {base_run['seg_v'][-1]:+.3f}, 덱 {len(craft_decks)}개 (1위 {craft_decks[0]['key']} {craft_decks[0]['final']:+.3f}), 상성 x{meta['match_range'][0]}~x{meta['match_range'][1]}")


if __name__ == "__main__":
    main()
