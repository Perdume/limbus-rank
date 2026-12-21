"""공식 수치 원본에 아직 없는 새 E.G.O·기프트를 탐색기에 '?'(미확인) 행으로 보인다.

2026-12-10 사용자 "작업 안된쪽은 ? 처리해놔": 패치로 새로 나왔지만 수치(등급·코스트·위력, 기프트 등급·키워드·가격)가
없는 것은 빼지도 지어내지도 않고, 한국어 원문(이름·효과 문장)만 넣고 나머지는 '?' 로 둔다. 점수·순위 계산에는 넣지 않는다.
원본에 같은 id 가 생기면 그 행은 이 단계가 더하지 않으므로 저절로 실제 행으로 바뀐다.

출력: viewer/metrics.json 의 egos, viewer/gifts.json 의 gifts 에 pending 행을 더한다 (data/ 는 그대로).
사용: python pipeline/pending.py (run.py 마지막 단계)
"""
import json
import os

import build

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTE = "12/10 패치로 나옴. 공식 수치 원본(openlethe)에 아직 없어 '?'는 미확인 값이고 점수·순위에 넣지 않았습니다."
# 오혈읍루 이스마엘: E.G.O id -> (수감자 번호, 공식 소개 이미지에서 확인한 값). 등급 WAW, 각성·침식 모두 탐식,
# 각성 코인 2개·침식 코인 3개 (모두 파괴 불가). 위력·비용 수치는 이미지에 "증가/감소"로만 있어 '?'
# 2026-12-11: 위키 사본에서 위력·비용을 찾아 manual/static/20261210-ego.json 으로 넣었으므로 이 행은 건너뜀.
# 2026-12-21: 공식 원본(openlethe 83f5838)에 20811·9303~9307 이 올라와 손 입력을 지움 -> 원본 행이 있어 여기 행은 건너뜀 (남겨 둠: 원본이 없을 때만 '?' 행)
EGOS = {20811: (8, {"grade": "WAW", "sin": "탐식", "awk_sin": "탐식", "awk_coins": 2})}
GIFTS = [9303, 9304, 9305, 9306, 9307]   # 거울 던전 시즌 8 새 기프트 (9308~9313 은 이벤트 전용이라 뺌)


def main():
    cfg = build.load_json(os.path.join(ROOT, "config.json"))
    kr = os.path.join(ROOT, cfg["sources"]["localize_kr"]["dir"], cfg["sources"]["localize_kr"]["kr_path"])
    kw = {k: v.get("name", k) for k, v in build.load_loc(kr, "KR_", "BattleKeywords*.json").items()}
    for k, v in build.load_loc(kr, "KR_", "SkillTag*.json").items():
        kw.setdefault(k, (v.get("name") or k).strip("[]"))
    ego_loc = build.load_loc(kr, "KR_", "Egos*.json")
    gift_loc = build.load_loc(kr, "KR_", "EGOgift_*.json")
    sinner = {i["sinner_id"]: i["sinner_kr"] for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}

    mp = os.path.join(ROOT, "viewer", "metrics.json")
    M = json.load(open(mp, encoding="utf-8"))
    have = {e["id"] for e in M["egos"]}
    added = []
    for eid, (sid, known) in EGOS.items():
        if eid in have or eid not in ego_loc:
            continue
        M["egos"].append({"id": eid, "sinner": sinner.get(sid, "?"), "sinner_en": build.SINNER_EN.get(sid, "?"),
                          "name": " ".join(ego_loc[eid].get("name", "").split()), "name_en": "?", "grade": "?", "sin": "?",
                          "cost": "?", "season": 8, "walpurgis": False, "updated": "2026-12-10", "keywords": "", "pending": NOTE, **known})
        added.append(eid)
    json.dump(M, open(mp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    gp = os.path.join(ROOT, "viewer", "gifts.json")
    G = json.load(open(gp, encoding="utf-8"))
    have = {g["id"] for g in G["gifts"]}
    for gid in GIFTS:
        if gid in have or gid not in gift_loc:
            continue
        G["gifts"].append({"id": gid, "name": gift_loc[gid].get("name", ""), "keyword": "?", "tier": "?", "sin": "?", "price": None,
                           "current": False, "pending": NOTE, "start": False, "hard_only": False, "themes": [],
                           "levels": [build.clean_text(gift_loc[gid].get("desc", ""), kw)], "recipes": [], "recipe_note": "",
                           "recipe_mixed": [], "used_in": [], "assoc": [], "identities": []})
        added.append(gid)
    json.dump(G, open(gp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"[pending] 미확인('?') 행 {len(added)}개: {added}")


if __name__ == "__main__":
    main()
