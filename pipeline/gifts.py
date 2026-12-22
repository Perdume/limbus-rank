"""거울 던전 E.G.O 기프트를 정규화한다.

입력: sources/ (openlethe 정적 데이터, story-data 한국어 문구), data/identities.json
출력: data/gifts.json, data/gifts.csv, viewer/gifts.json
"""
import csv
import glob
import json
import os
import re

import build

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
SIN_KR = {"CRIMSON": "분노", "SCARLET": "색욕", "AMBER": "나태", "SHAMROCK": "탐식", "AZURE": "우울", "INDIGO": "오만", "VIOLET": "질투"}
TIER = {"TIER_1": "1", "TIER_2": "2", "TIER_3": "3", "TIER_4": "4", "TIER_5": "5", "TIER_EX": "EX"}


def main():
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    src = cfg["sources"]
    st = os.path.join(ROOT, src["static"]["dir"], src["static"]["static_path"])
    kr = os.path.join(ROOT, src["localize_kr"]["dir"], src["localize_kr"]["kr_path"])
    kw = {k: v.get("name", k) for k, v in build.load_loc(kr, "KR_", "BattleKeywords*.json").items()}
    for k, v in build.load_loc(kr, "KR_", "SkillTag*.json").items():
        kw.setdefault(k, (v.get("name") or k).strip("[]"))
    cat = {k: v["name"] for k, v in build.load_loc(kr, "KR_", "EgoGiftCategory.json").items()}
    loc = build.load_loc(kr, "KR_", "EGOgift_*.json")
    themes = {k: v["name"] for k, v in build.load_loc(kr, "KR_", "MirrorDungeonTheme*.json").items()}

    raw = {}
    for f in sorted(glob.glob(os.path.join(st, "ego-gift-mirrordungeon", "*.json"))):
        if os.path.basename(f).startswith("hidden"):
            continue
        for g in build.load_json(f).get("list", []):
            raw[g["id"]] = g
    # 원본에 아직 없는 새 기프트는 manual/static/*.json 의 "ego-gift-mirrordungeon"·"mirrordungeon-theme-floor" 를 쓴다
    # (2026-12-10 패치 9303~9307, 연심 저장소에서 옮김). 원본에 같은 id 가 생기면 원본이 이긴다.
    # 드롭 풀·하드 전용 목록은 원본이 없어서, 새 테마팩 전용 기프트는 현재 거울 던전에 나오고 하드 전용이 아니라고 본다 (가정).
    # 2026-12-11 (절차탁춘 복각 9308~9313): 손으로 옮긴 테마팩 전용 풀은 원본에 같은 테마팩이 있어도 더하고 (하드 테마팩 탐식-2·파열-2 에 새 9313),
    # "hard_only" 목록은 하드 전용에 더한다.
    man_gift, man_theme, man_hard = set(), [], set()
    for f in sorted(glob.glob(os.path.join(ROOT, "manual", "static", "*.json"))):
        m = build.load_json(f)
        for g in m.get("ego-gift-mirrordungeon", []):
            if g["id"] not in raw:
                raw[g["id"]] = g
                man_gift.add(g["id"])
        man_theme += m.get("mirrordungeon-theme-floor", [])
        man_hard |= {i for i in m.get("hard_only", []) if i in man_gift}
    common_files = sorted(glob.glob(os.path.join(st, "mirror-dungeon-common-data", "*.json")))
    common = build.load_json(common_files[-1])
    md = common["currentDungeonId"]
    pool_file = os.path.join(st, "mirrordungeon-egogift-droppool", f"mirrordungeon-egogift-droppool-{md}.json")
    current = set()
    for p in build.load_json(pool_file).get("list", []):
        current |= set(p["egoGifts"])
    current |= man_gift
    start = {i for p in common.get("startEgoGiftPools", []) for i in p["normalpool"] + p.get("buffpool", [])}
    fixed = common["egoGiftCombineFixedTable"]
    hard_only = set(fixed.get("nonAcquireableInEasyIds", [])) | man_hard
    # 테마 팩 전용 기프트
    theme_of = {}
    # 파일 이름 순으로 읽는다: 리눅스는 glob 순서가 이름 순이 아니라서 기프트의 첫 테마가 윈도우와 달라졌음 (2026-12-12 GCP 실행)
    floors = [t for f in sorted(glob.glob(os.path.join(st, "mirrordungeon-theme-floor", "*.json"))) for t in build.load_json(f).get("list", [])]
    floors += man_theme   # 같은 테마팩이면 이름이 같아 기프트마다 한 번만 붙는다
    for t in floors:
        for i in t.get("specificEgoGiftPool", []):
            name = themes.get(t["id"], t.get("desc", str(t["id"])))
            if name not in theme_of.setdefault(i, []):
                theme_of[i].append(name)

    name_of = lambda i: build.clean_text(loc[i]["name"], kw) if i in loc else str(i)
    recipes, used_in = {}, {}
    for r in fixed.get("combineFixed", []):
        req = r["requiredEgoGiftIds"]
        recipes.setdefault(r["resultEgoGiftId"], [])
        if req not in recipes[r["resultEgoGiftId"]]:
            recipes[r["resultEgoGiftId"]].append(req)
        for i in req:
            if r["resultEgoGiftId"] not in used_in.setdefault(i, []):
                used_in[i].append(r["resultEgoGiftId"])
    mixed, mixed_req = {}, {}
    for r in fixed.get("combineMixed", []):
        # "다음 중 N개" 조합 (달의 기억 등): [[필요 수, [재료 이름 ...]], ...] (giftsim.resolve 가 결과를 들면 재료를 뺀다, 2026-12-07)
        mixed_req[r["resultEgoGiftId"]] = [[r["aEgoGiftRequiredNum"], [name_of(i) for i in r["aEgoGiftIds"]]],
                                           [r["bEgoGiftRequiredNum"], [name_of(i) for i in r["bEgoGiftIds"]]]]
        mixed[r["resultEgoGiftId"]] = (f"다음 중 {r['aEgoGiftRequiredNum']}개: " + ", ".join(name_of(i) for i in r["aEgoGiftIds"])
                                       + f" / 다음 중 {r['bEgoGiftRequiredNum']}개: " + ", ".join(name_of(i) for i in r["bEgoGiftIds"]))
        for i in r["aEgoGiftIds"] + r["bEgoGiftIds"]:
            if r["resultEgoGiftId"] not in used_in.setdefault(i, []):
                used_in[i].append(r["resultEgoGiftId"])

    identities = json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))
    assoc_names = sorted({a for i in identities for a in i["associations_kr"] if "<" not in a and len(a) >= 2}, key=lambda a: (-len(a), a))
    titles = {i["title_kr"]: i["id"] for i in identities}
    # 띄어쓰기를 빼고 맞춘다: 인격 이름은 '로보토미 E.G.O:: 눈물로 벼려낸 검', 기프트 설명은 '로보토미 E.G.O::눈물로 벼려낸 검'
    # (2026-12-07 침잠 기프트 점검: 비통이 맺힌 검·오트쿠튀르 기프트가 짚는 인격을 못 찾았음)
    nospace = lambda t: re.sub(r"\s+", "", t)

    gifts = []
    for gid, g in sorted(raw.items()):
        if gid not in loc:
            continue
        tags = g.get("tag", [])
        tier = next((TIER[t] for t in tags if t in TIER), "")
        levels = []
        for u in g.get("upgradeDataList", [{"upgradeLevel": 0, "localizeID": gid}]):
            item = loc.get(u["localizeID"])
            if item:
                levels.append(build.clean_text(item.get("desc", ""), kw))
        if not levels:
            levels = [build.clean_text(loc[gid].get("desc", ""), kw)]
        text = " ".join(levels)
        key = g.get("keyword") or "None"
        gifts.append({
            "id": gid, "name": name_of(gid), "keyword": cat.get(key, key), "tier": tier, "sin": SIN_KR.get(g.get("attributeType"), ""),
            "price": g.get("price"), "current": gid in current, "start": gid in start, "hard_only": gid in hard_only,
            "themes": theme_of.get(gid, []), "levels": levels,
            "recipes": [[name_of(i) for i in req] for req in recipes.get(gid, [])] , "recipe_note": mixed.get(gid, ""), "recipe_mixed": mixed_req.get(gid, []),
            "used_in": [name_of(i) for i in used_in.get(gid, [])],
            "assoc": [a for a in assoc_names if a in text],
            "identities": [i for t, i in titles.items() if len(t) >= 4 and nospace(t) in nospace(text)],
            **({"manual": "등급·속성·가격·테마팩은 팬 사이트 연심 저장소의 12/10 게임 데이터 (공식 수치 원본 대기)"} if gid in man_gift else {}),
        })
    os.makedirs(D, exist_ok=True)
    meta = {"mirror_dungeon": md, "combine": common.get("egoGiftCombineTierTable", {}), "upgrade_cost": common.get("egoGiftUpgradeCostTable", {})}
    out = {"meta": meta, "gifts": gifts}
    for p in (os.path.join(D, "gifts.json"), os.path.join(ROOT, "viewer", "gifts.json")):
        json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(D, "gifts.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "keyword", "tier", "sin", "price", "current_md", "start_pool", "hard_only", "themes", "recipe", "used_in", "assoc", "desc", "desc_plus", "desc_plusplus"])
        for g in gifts:
            rec = " | ".join(" + ".join(r) for r in g["recipes"]) or g["recipe_note"]
            w.writerow([g["id"], g["name"], g["keyword"], g["tier"], g["sin"], g["price"], int(g["current"]), int(g["start"]), int(g["hard_only"]),
                        "/".join(g["themes"]), rec, "/".join(g["used_in"]), "/".join(g["assoc"])] + (g["levels"] + ["", "", ""])[:3])
    print(f"[gifts] 거울 던전 {md} 기준, 기프트 {len(gifts)}개 (현재 등장 {sum(g['current'] for g in gifts)}개, 조합식 {sum(1 for g in gifts if g['recipes'] or g['recipe_note'])}개)")


if __name__ == "__main__":
    main()
