"""V5 원본 스냅숏: 독립 판독기(_v5_raw)만으로 인격·E.G.O·기프트의 원본 값을 한 덩어리 dict 로 뽑는다.

data/*.json 이 아니라 *원본 파일* 에서 바로 만든 값이라, 원본 판이 둘일 때(기록된 커밋 vs 최신, 손 입력 vs 공식) 같은 꼴로 견줄 수 있다.
사용: python tests/verify/_v5_snap.py <출력.json>   (원본 위치는 LIMBUS_V5_SOURCES, 손 입력 빼기는 LIMBUS_V5_NO_MANUAL=1)
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _v5_raw as R  # noqa: E402

NUM_SKILL = ("skill_type", "tier", "min_uptie", "hidden_ui", "text_id", "sin", "atk_type", "def_type", "base_power",
             "offense_correction", "atk_weight", "sp_cost", "can_clash", "coin_count")
TEXT_SKILL = ("name_kr", "name_en", "desc_kr", "desc_en", "coin_desc_kr")


def skill(sid, upto):
    raw = R.skills().get(sid)
    if raw is None:
        return None
    e = R.expect_skill(raw, upto)
    num = {k: e[k] for k in NUM_SKILL}
    num["coins"] = [[c["op"], c["power"], c["unbreakable"]] for c in e["coins"]]
    num["coin_scripts"] = [c["scripts"] for c in e["coins"]]
    num["give"] = sorted([list(g) for g in e["give"]])
    return {"num": num, "text": {k: e[k] for k in TEXT_SKILL}, "manual": bool(raw.get("_manual"))}


def identity(pid):
    U, _ = R.uptie()
    p = R.personalities()[pid]
    kr = R.loc("kr", "Personalities*")[0].get(pid, {})
    en = R.loc("en", "Personalities*")[0].get(pid, {})
    pp = R.personality_passives().get(pid, {})
    mental = {}
    for side in ("add", "min"):
        e = R.level_pick((p.get("mentalConditionInfo") or {}).get(side), U)
        if e is not None:
            mental[side] = [c["conditionID"] for c in e.get("conditionIDList", [])]
    ib = (R.level_pick(p.get("initBuffList"), U) or {}).get("list", [])
    num = {
        "sinner_id": p.get("characterId"), "rarity": p.get("rank"), "season": p.get("season"),
        "hp_base": p["hp"]["defaultStat"], "hp_per_level": p["hp"]["incrementByLevel"], "def_correction": p.get("defCorrection"),
        "speed": [p["minSpeedList"][U - 1], p["maxSpeedList"][U - 1]],
        "stagger": p["breakSection"]["sectionList"],
        "resist": {r["type"]: r["value"] for r in p["resistInfo"]["atkResistList"]},
        "keywords": p.get("skillKeywordList", []), "associations": p.get("associationList", []),
        "unit_keywords": p.get("unitKeywordList", []), "mental": mental,
        "init_buffs": sorted([[b["buff"], b.get("stack") or 0, b.get("turn") or 0] for b in ib]),
        "deck": [[a["skillId"], a.get("number", 0)] for a in p.get("attributeList", [])],
        "defense": list(p.get("defenseSkillIDList", [])),
        "battle_passives": list((R.level_pick(pp.get("battlePassiveList"), U) or {}).get("passiveIDList", [])),
        "support_passives": list((R.level_pick(pp.get("supporterPassiveList"), U) or {}).get("passiveIDList", [])),
    }
    passives = {}
    for x in num["battle_passives"] + num["support_passives"]:
        ep = R.expect_passive(x)
        passives[str(x)] = {"num": {"cond": ep["cond"], "min_uptie": ep["min_uptie"]},
                            "text": {k: ep[k] for k in ("name_kr", "name_en", "desc_kr", "desc_en")}}
    sids = [a[0] for a in num["deck"]] + num["defense"]
    return {"num": num, "text": {"title_kr": R.ws(kr.get("title")), "title_en": R.ws(en.get("title"))},
            "skills": {str(s): skill(s, U) for s in sids}, "passives": passives, "manual": bool(p.get("_manual"))}


def ego(eid):
    _, T = R.uptie()
    e = R.egos()[eid]
    kr = R.loc("kr", "Egos*")[0].get(eid, {})
    en = R.loc("en", "Egos*")[0].get(eid, {})
    nxt = []
    for lv in e.get("additionalList") or []:
        for a in lv.get("additionalList") or []:
            sid = a.get("awakeningSkillId")
            if sid and sid != e.get("awakeningSkillId") and sid not in nxt:
                nxt.append(sid)
    num = {"sinner_id": e.get("characterId"), "grade": e.get("egoType"), "season": e.get("season"),
           "cost": {c["attributeType"]: c["num"] for c in e.get("requirementList", [])},
           "resist": {r["type"]: r["value"] for r in e.get("attributeResistList", [])},
           "awakening": e.get("awakeningSkillId"), "corrosion": e.get("corrosionSkillId") or None, "next": nxt,
           "passives": list(e.get("awakeningPassiveList", []))}
    sids = [s for s in [num["awakening"], num["corrosion"]] + nxt if s]
    passives = {}
    for x in num["passives"]:
        ep = R.expect_passive(x)
        passives[str(x)] = {"num": {"cond": ep["cond"], "min_uptie": ep["min_uptie"]},
                            "text": {k: ep[k] for k in ("name_kr", "name_en", "desc_kr", "desc_en")}}
    return {"num": num, "text": {"name_kr": R.ws(kr.get("name")), "name_en": R.ws(en.get("name"))},
            "skills": {str(s): skill(s, T) for s in sids}, "passives": passives, "manual": bool(e.get("_manual"))}


def gifts():
    """거울 던전 기프트(hidden 파일 제외) + 손 입력. 현재 시즌 드롭 풀 여부와 공용 데이터 번호."""
    out = {}
    for f in sorted(glob.glob(os.path.join(R.ST, "ego-gift-mirrordungeon", "*.json"))):
        if os.path.basename(f).startswith("hidden"):
            continue
        for g in R.read(f).get("list", []):
            out.setdefault(g["id"], (g, False))
    for _f, g in R.manual().get("ego-gift-mirrordungeon", []):
        out.setdefault(g["id"], (g, True))
    cs = [R.read(f) for f in glob.glob(os.path.join(R.ST, "mirror-dungeon-common-data", "*.json"))]
    md = max(cs, key=lambda c: c.get("currentDungeonId", 0)).get("currentDungeonId")
    pool = set()
    pf = os.path.join(R.ST, "mirrordungeon-egogift-droppool", f"mirrordungeon-egogift-droppool-{md}.json")
    if os.path.exists(pf):
        for p in R.read(pf).get("list", []):
            pool |= set(p["egoGifts"])
    loc = R.loc("kr", "EGOgift_*")[0]
    kw = R.kw_kr()
    res = {}
    for gid, (g, man) in out.items():
        if gid not in loc:
            continue
        lv = [R.clean(loc[u["localizeID"]].get("desc", ""), kw) for u in g.get("upgradeDataList", []) if u["localizeID"] in loc]
        res[str(gid)] = {"num": {"price": g.get("price"), "tier": sorted(t for t in g.get("tag", []) if t.startswith("TIER_")),
                                 "keyword": g.get("keyword"), "sin": g.get("attributeType"), "levels": len(lv) or 1,
                                 "current": gid in pool},
                         "text": {"name": R.clean(loc[gid].get("name", ""), kw), "levels": lv or [R.clean(loc[gid].get("desc", ""), kw)]},
                         "manual": man}
    return res, md


def snapshot():
    ids = sorted(pid for pid in R.personalities() if R.has_loc(pid, "Personalities*"))
    egs = sorted(eid for eid, e in R.egos().items() if R.has_loc(eid, "Egos*") and not e.get("hidden") and e.get("requirementList"))
    g, md = gifts()
    return {"sources": R.SRC, "manual_used": not R.NO_MANUAL, "uptie": list(R.uptie()), "mirror_dungeon": md,
            "identities": {str(i): identity(i) for i in ids}, "egos": {str(e): ego(e) for e in egs}, "gifts": g}


if __name__ == "__main__":
    snap = snapshot()
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, sort_keys=True)
    print(f"{sys.argv[1]}: 인격 {len(snap['identities'])}, E.G.O {len(snap['egos'])}, 기프트 {len(snap['gifts'])} ({snap['sources']})")
