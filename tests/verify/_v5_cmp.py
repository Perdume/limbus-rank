"""V5 대조: 독립 판독기(_v5_raw)의 기대값과 data/*.json 을 견주어 어긋남 목록을 낸다.

각 함수는 [(id, 항목, 원본값, 우리값)] 을 돌려준다. 테스트는 이 목록이 비었는지(또는 알려진 발견만 남았는지) 본다.
"""
import re

import _v5_raw as R

SIN_KR = {"CRIMSON": "분노", "SCARLET": "색욕", "AMBER": "나태", "SHAMROCK": "탐식", "AZURE": "우울", "INDIGO": "오만",
          "VIOLET": "질투", "WHITE": "백", "BLACK": "흑", "NEUTRAL": "무속성", "NONE": "없음"}


def ids():
    return R.data("identities.json")


def egos():
    return R.data("egos.json")


def _ne(out, key, what, raw, ours):
    if raw != ours:
        out.append((key, what, raw, ours))


def identity_rows(i):
    """인격 한 명의 기본 수치 대조."""
    U, _ = R.uptie()
    p = R.personalities().get(i["id"])
    out = []
    if p is None:
        return [(i["id"], "원본 없음", None, i["id"])]
    k = i["id"]
    _ne(out, k, "sinner_id", p.get("characterId"), i["sinner_id"])
    _ne(out, k, "rarity", p.get("rank"), i["rarity"])
    _ne(out, k, "season", p.get("season"), i["season"])
    _ne(out, k, "hp_base", p["hp"]["defaultStat"], i["hp_base"])
    _ne(out, k, "hp_per_level", p["hp"]["incrementByLevel"], i["hp_per_level"])
    _ne(out, k, "def_correction", p.get("defCorrection"), i["def_correction"])
    _ne(out, k, "speed_min", p["minSpeedList"][U - 1], i["speed_min"])
    _ne(out, k, "speed_max", p["maxSpeedList"][U - 1], i["speed_max"])
    _ne(out, k, "stagger_thresholds", p["breakSection"]["sectionList"], i["stagger_thresholds"])
    res = {r["type"]: r["value"] for r in p["resistInfo"]["atkResistList"]}
    _ne(out, k, "resist", res, i["resist"])
    _ne(out, k, "keywords", p.get("skillKeywordList", []), i["keywords"])
    _ne(out, k, "associations", p.get("associationList", []), i["associations"])
    _ne(out, k, "unit_keywords", p.get("unitKeywordList", []), i["unit_keywords"])
    _ne(out, k, "is_walpurgis", bool(p.get("walpurgisType")) or (p.get("season") or 0) >= 9000, i["is_walpurgis"])
    d = str(p.get("updatedDate", ""))
    _ne(out, k, "updated_date", f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 else "", i["updated_date"])
    # 정신력 증감 조건 (동기화 U 이하 가장 높은 단계)
    mental = {}
    for side in ("add", "min"):
        e = R.level_pick((p.get("mentalConditionInfo") or {}).get(side), U)
        if e is not None:
            mental[side] = [c["conditionID"] for c in e.get("conditionIDList", [])]
    _ne(out, k, "mental", mental, i["mental"])
    # 시작 버프
    e = R.level_pick(p.get("initBuffList"), U)
    lst = (e or {}).get("list", [])
    _ne(out, k, "init_buffs", [{"buff": b["buff"], "stack": b.get("stack") or 0, "turn": b.get("turn") or 0} for b in lst if b.get("stack") or b.get("turn")], i["init_buffs"])
    _ne(out, k, "init_zero", [b["buff"] for b in lst if not (b.get("stack") or b.get("turn"))], i["init_zero"])
    # 한국어 이름
    kr = R.loc("kr", "Personalities*")[0].get(k, {})
    _ne(out, k, "title_kr", R.ws(kr.get("title")), i["title_kr"])
    _ne(out, k, "sinner_kr", kr.get("name", ""), i["sinner_kr"])
    return out


def identity_slots(i):
    """덱 스킬(번호 > 0)·추가 스킬(번호 0)·수비 스킬의 id 와 매수, 슬롯 이름."""
    p = R.personalities().get(i["id"])
    out, k = [], i["id"]
    deck = [(a["skillId"], a.get("number", 0)) for a in p.get("attributeList", []) if a.get("number", 0) > 0]
    extra = [a["skillId"] for a in p.get("attributeList", []) if a.get("number", 0) <= 0]
    # 슬롯: 매수 많은 순 (같으면 원본 순서)
    order = sorted(range(len(deck)), key=lambda j: (-deck[j][1], j))
    exp_deck = [(deck[j][0], deck[j][1], f"S{n + 1}") for n, j in enumerate(order)]
    _ne(out, k, "deck", exp_deck, [(s["id"], s["deck_count"], s["slot"]) for s in i["skills"]])
    _ne(out, k, "extra", extra, [s["id"] for s in i["extra_skills"]])
    _ne(out, k, "defense", list(p.get("defenseSkillIDList", [])), [s["id"] for s in i["defense_skills"]])
    return out


SKILL_FIELDS = ("skill_type", "tier", "min_uptie", "hidden_ui", "text_id", "sin", "atk_type", "def_type", "base_power",
                "offense_correction", "atk_weight", "sp_cost", "can_clash", "coin_count")


def skill_rows(owner, s, upto):
    raw = R.skills().get(s["id"])
    if raw is None:
        return [(owner, s["id"], "원본 스킬 없음", None)]
    e = R.expect_skill(raw, upto)
    out = []
    key = (owner, s["id"])
    for f in SKILL_FIELDS:
        _ne(out, key, f, e[f], s.get(f))
    _ne(out, key, "sin_kr", SIN_KR.get(e["sin"], e["sin"]), s.get("sin_kr"))
    _ne(out, key, "coins", [(c["op"], c["power"], c["unbreakable"]) for c in e["coins"]],
        [(c["op"], c["power"], c["unbreakable"]) for c in s["coins"]])
    _ne(out, key, "coin_scripts", [c["scripts"] for c in e["coins"]], [c["scripts"] for c in s["coins"]])
    kws = sorted({(a.get("buffData") or {}).get("buffKeyword") for lst in [R.level_merge(raw.get("skillData"), upto).get("abilityScriptList") or []]
                  + [c.get("abilityScriptList") or [] for c in R.level_merge(raw.get("skillData"), upto).get("coinList") or []]
                  for a in lst if (a.get("buffData") or {}).get("buffKeyword")})
    _ne(out, key, "keywords", kws, s.get("keywords"))
    _ne(out, key, "buffs", sorted(e["give"]), sorted((b["when"], b["keyword"], b["target"], b["potency"], b["count"], b["next_turn"]) for b in s["buffs"]))
    return out


def skill_text_rows(owner, s, upto):
    raw = R.skills().get(s["id"])
    if raw is None:
        return []
    e = R.expect_skill(raw, upto)
    out, key = [], (owner, s["id"])
    _ne(out, key, "name_kr", e["name_kr"], s["name_kr"])
    _ne(out, key, "name_en", e["name_en"], s["name_en"])
    _ne(out, key, "desc_kr", e["desc_kr"], s["desc_kr"])
    _ne(out, key, "desc_en", e["desc_en"], s["desc_en"])
    ours = [c["desc_kr"] for c in s["coins"]]
    exp = (e["coin_desc_kr"] + [[]] * len(ours))[:len(ours)]
    _ne(out, key, "coin_desc_kr", exp, ours)
    return out


def all_identity_skills(i):
    return i["skills"] + i["extra_skills"] + i["defense_skills"]


def passive_rows(i):
    U, _ = R.uptie()
    pp = R.personality_passives().get(i["id"], {})
    out, k = [], i["id"]
    for field, src in (("passives", "battlePassiveList"), ("support_passives", "supporterPassiveList")):
        e = R.level_pick(pp.get(src), U)
        exp_ids = list((e or {}).get("passiveIDList", []))
        _ne(out, k, field + ".ids", exp_ids, [x["id"] for x in i[field]])
        for x in i[field]:
            ep = R.expect_passive(x["id"])
            cond = None
            if x["condition"]:
                cond = {"kind": x["condition"]["kind"], "req": [(c["sin"], c["num"]) for c in x["condition"]["req"]]}
            _ne(out, (k, x["id"]), "condition", ep["cond"], cond)
            _ne(out, (k, x["id"]), "min_uptie", ep["min_uptie"], x["min_uptie"])
            if x["condition"]:
                _ne(out, (k, x["id"]), "sin_kr", [SIN_KR.get(s, s) for s, _ in ep["cond"]["req"]], [c["sin_kr"] for c in x["condition"]["req"]])
    return out


def passive_text_rows(i):
    out = []
    for field in ("passives", "support_passives"):
        for x in i[field]:
            ep = R.expect_passive(x["id"])
            key = (i["id"], x["id"])
            for f in ("name_kr", "name_en", "desc_kr", "desc_en"):
                _ne(out, key, f, ep[f], x[f])
    return out


def ego_rows(e):
    _, T = R.uptie()
    raw = R.egos().get(e["id"])
    if raw is None:
        return [(e["id"], "원본 없음", None, e["id"])]
    out, k = [], e["id"]
    _ne(out, k, "sinner_id", raw.get("characterId"), e["sinner_id"])
    _ne(out, k, "grade", raw.get("egoType"), e["grade"])
    _ne(out, k, "season", raw.get("season"), e["season"])
    cost = {c["attributeType"]: c["num"] for c in raw.get("requirementList", [])}
    _ne(out, k, "cost", cost, e["cost"])
    _ne(out, k, "cost_total", sum(cost.values()), e["cost_total"])
    _ne(out, k, "cost_kr", {SIN_KR.get(a, a): n for a, n in cost.items()}, e["cost_kr"])
    _ne(out, k, "resist", {r["type"]: r["value"] for r in raw.get("attributeResistList", [])}, e["resist"])
    _ne(out, k, "awakening.id", raw.get("awakeningSkillId"), (e["awakening"] or {}).get("id"))
    _ne(out, k, "corrosion.id", raw.get("corrosionSkillId") or None, (e["corrosion"] or {}).get("id"))
    nxt = []
    for lv in raw.get("additionalList") or []:
        for a in lv.get("additionalList") or []:
            sid = a.get("awakeningSkillId")
            if sid and sid != raw.get("awakeningSkillId") and sid in R.skills() and sid not in nxt:
                nxt.append(sid)
    _ne(out, k, "awakening_next.ids", nxt, [s["id"] for s in e["awakening_next"]])
    _ne(out, k, "passives.ids", list(raw.get("awakeningPassiveList", [])), [p["id"] for p in e["passives"]])
    kr = R.loc("kr", "Egos*")[0].get(k, {})
    _ne(out, k, "name_kr", R.ws(kr.get("name")), e["name_kr"])
    for s in [e["awakening"], e["corrosion"]] + e["awakening_next"]:
        if s:
            out += skill_rows(k, s, T)
            # E.G.O 정신력 소모 = 스킬 mpUsage (README 'E.G.O' 절과 같은 정의)
    return out


def expected_identity_ids():
    """현지화(한국어 또는 영문) 이름이 있는 원본 인격 (+ 손 입력)."""
    return sorted(pid for pid in R.personalities() if R.has_loc(pid, "Personalities*"))


def expected_ego_ids():
    return sorted(eid for eid, e in R.egos().items()
                  if R.has_loc(eid, "Egos*") and not e.get("hidden") and e.get("requirementList"))


def ego_passive_rows(e):
    out = []
    for p in e["passives"]:
        ep = R.expect_passive(p["id"])
        key = (e["id"], p["id"])
        for f in ("name_kr", "desc_kr", "name_en", "desc_en"):
            _ne(out, key, f, ep[f], p[f])
        cond = None
        if p["condition"]:
            cond = {"kind": p["condition"]["kind"], "req": [(c["sin"], c["num"]) for c in p["condition"]["req"]]}
        _ne(out, key, "condition", ep["cond"], cond)
    return out


def ego_skills(e):
    return [s for s in [e["awakening"], e["corrosion"]] + e["awakening_next"] if s]
