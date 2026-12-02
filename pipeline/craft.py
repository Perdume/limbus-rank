"""도상구축(베타) 데이터를 정리하고 코스트 기준 순위를 계산한다. score.py 다음에 실행한다.

입력: sources/ (openlethe schema-craft-*), viewer/metrics.json (종합 판단 점수), data/identities.json
출력: data/craft.json, data/craft_identities.csv, data/craft_synergy.csv, data/craft_packs.csv, viewer/craft.json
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

    # 시작 편성: 예산 안에서 인격 n명 (수감자 중복 없음)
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
            base = sum(e["score"] * e["slots"] for e in team) / size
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
            "cost_count": [sum(1 for e in idents if e["cost"] == c) for c in range(7)]}
    out = {"meta": meta, "identities": idents, "synergies": sets, "packs": packs, "starts": starts}
    for p in (os.path.join(D, "craft.json"), os.path.join(ROOT, "viewer", "craft.json")):
        json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    nm = lambda i: f"{rows[i]['sinner']} {rows[i]['title']}"
    with open(os.path.join(D, "craft_identities.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "sinner", "title", "rarity", "cost", "score_holistic", "rank_holistic", "rank_in_cost", "cost_size", "value", "value_rank", "keywords", "associations", "synergy_sets"])
        for e in sorted(idents, key=lambda e: (e["cost"], e["cost_rank"])):
            r = rows[e["id"]]
            w.writerow([e["id"], r["sinner"], r["title"], r["rarity"], "+".join(map(str, e["costs"])), e["score"], e["rank"], e["cost_rank"], e["cost_n"], e["value"], e["value_rank"],
                        "/".join(e["kw"]), "/".join(e["assoc"]), "/".join(e["sets"])])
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


if __name__ == "__main__":
    main()
