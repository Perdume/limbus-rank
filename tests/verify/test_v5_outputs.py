"""V5 원본 독립 재추출 대조 — 사람이 보는 산출물 (2026-12-18 검증 V5).

data/*.json 다음 단계(score.py)가 쓰는 표 — data/skills.csv, data/identities.csv, data/egos.csv, viewer/metrics.json — 의
원본에서 바로 나오는 칸(체력, 방어 레벨, 속도, 내성, 흐트러짐 구간, 스킬 위력·코인·최대·최소 위력, 공격 레벨, 가중치, 정신력 소모,
E.G.O 비용·내성·각성 스킬)을 독립 판독기(_v5_raw)로 원본에서 다시 계산해 견준다. score.py 는 import 하지 않는다.

원본에서 바로 나오는 계산 (게임 규칙, README '지표 계산 방식'):
- 체력 = 내림(기본 체력 + 레벨당 체력 x 레벨), 방어 레벨 = 레벨 + defCorrection, 공격 레벨 = 레벨 + skillLevelCorrection (레벨 65)
- 코인 위력: ADD 는 +scale, SUB 는 -scale. 최대 위력 = 기본 + 양수 코인 합, 최소 위력 = max(0, 기본 + 음수 코인 합)
"""
import csv
import json
import math
import os
from functools import lru_cache

import _v5_raw as R

LEVEL = R.read(os.path.join(R.ROOT, "config.json"))["assumptions"]["level"]
U, T = R.uptie()
SIN_KR = {"CRIMSON": "분노", "SCARLET": "색욕", "AMBER": "나태", "SHAMROCK": "탐식", "AZURE": "우울", "INDIGO": "오만",
          "VIOLET": "질투", "WHITE": "백", "BLACK": "흑", "NEUTRAL": "무속성", "NONE": "없음"}
ATK_KR = {"SLASH": "참격", "PENETRATE": "관통", "HIT": "타격", "NONE": "없음"}
DEF_KR = {"ATTACK": "공격", "GUARD": "방어", "EVADE": "회피", "COUNTER": "반격", "NON_ACTION": "행동 없음"}
RANK = {1: "0", 2: "00", 3: "000"}


def _csv(name):
    with open(os.path.join(R.DATA, name), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


@lru_cache(None)
def _viewer():
    with open(os.path.join(R.ROOT, "viewer", "metrics.json"), encoding="utf-8") as f:
        return json.load(f)


def _fmt(rows, n=12):
    return "\n".join(repr(r)[:300] for r in rows[:n]) + (f"\n... 외 {len(rows) - n}건" if len(rows) > n else "")


def _num(x):
    """CSV 글자 -> 숫자 (정수면 int). 숫자가 아니면 그대로."""
    if isinstance(x, (int, float)):
        return x
    try:
        f = float(x)
    except (TypeError, ValueError):
        return x
    return int(f) if f == int(f) else f


def skill_expect(sid, upto):
    """원본 스킬 -> 산출물 칸 기대값."""
    e = R.expect_skill(R.skills()[sid], upto)
    v = [(c["power"] if c["op"] != "SUB" else -c["power"]) for c in e["coins"]]
    return {
        "base_power": e["base_power"], "coin_count": e["coin_count"], "coin_powers": "/".join(str(x) for x in v),
        "unbreakable_coins": sum(1 for c in e["coins"] if c["unbreakable"]),
        "max_power": e["base_power"] + sum(x for x in v if x > 0), "min_power": max(0, e["base_power"] + sum(x for x in v if x < 0)),
        "offense_level": LEVEL + e["offense_correction"], "atk_weight": e["atk_weight"], "sp_cost": e["sp_cost"],
        "can_clash": str(bool(e["can_clash"])), "sin": SIN_KR.get(e["sin"], e["sin"]), "atk_type": ATK_KR.get(e["atk_type"], e["atk_type"]),
        "def_type": DEF_KR.get(e["def_type"], e["def_type"]), "name": e["name_kr"],
    }


def identity_expect(pid):
    p = R.personalities()[pid]
    res = {r["type"]: r["value"] for r in p["resistInfo"]["atkResistList"]}
    deck = [(a["skillId"], a.get("number", 0)) for a in p.get("attributeList", []) if a.get("number", 0) > 0]
    deck = [d for _j, d in sorted(enumerate(deck), key=lambda x: (-x[1][1], x[0]))]
    out = {
        "hp": math.floor(p["hp"]["defaultStat"] + p["hp"]["incrementByLevel"] * LEVEL), "def_level": LEVEL + p.get("defCorrection", 0),
        "speed_min": p["minSpeedList"][U - 1], "speed_max": p["maxSpeedList"][U - 1],
        "res_slash": res["SLASH"], "res_pierce": res["PENETRATE"], "res_blunt": res["HIT"],
        "stagger": "/".join(str(x) for x in p["breakSection"]["sectionList"]), "rarity": RANK.get(p.get("rank"), str(p.get("rank"))),
        "season": "" if p.get("season") is None else p.get("season"),
    }
    for n, (sid, _num_) in enumerate(deck[:3], 1):
        e = skill_expect(sid, U)
        out[f"s{n}_name"], out[f"s{n}_sin"], out[f"s{n}_type"], out[f"s{n}_max"] = e["name"], e["sin"], e["atk_type"], e["max_power"]
    return out


@lru_cache(None)
def PAIRS():
    """identities.csv 에는 pair_ids 칸이 없어 탐색기 행에서 가져온다."""
    return {r["id"]: r["pair_ids"] for r in _viewer()["identities"] if r.get("pair_ids")}


def pair_expect(r):
    """짝 인격(pair_ids "10316/11017", 쐐기 사무소 해결사 돈키호테·싱클레어)은 한 행: S1~S3 최대 위력은 두 인격 평균, 나머지는 행 id 의 원본."""
    exp = identity_expect(int(r["id"]))
    ids_ = [int(x) for x in str(r.get("pair_ids") or "").split("/") if x]
    if len(ids_) == 2:
        ea, eb = identity_expect(ids_[0]), identity_expect(ids_[1])
        for n in (1, 2, 3):
            exp[f"s{n}_max"] = (ea[f"s{n}_max"] + eb[f"s{n}_max"]) / 2
            for k in ("name", "sin", "type"):
                exp.pop(f"s{n}_{k}", None)
    return exp


def ego_expect(eid):
    e = R.egos()[eid]
    a = skill_expect(e["awakeningSkillId"], T)
    # 재사용 E.G.O(additionalList 의 다른 각성 스킬)는 최대 위력을 두 각성 중 큰 값으로 낸다 (score.py 설계: 눈부시지 않은 영광 10/15 -> 15)
    nxt = [x.get("awakeningSkillId") for lv in e.get("additionalList") or [] for x in lv.get("additionalList") or []]
    nxt = [s for s in nxt if s and s != e["awakeningSkillId"] and s in R.skills()]
    awk_max = max([a["max_power"]] + [skill_expect(s, T)["max_power"] for s in nxt])
    out = {"cost": " ".join(f"{SIN_KR[c['attributeType']]}{c['num']}" for c in e.get("requirementList", [])),
           "cost_total": sum(c["num"] for c in e.get("requirementList", [])), "grade": e.get("egoType"),
           "awk_name": a["name"], "awk_sin": a["sin"], "awk_type": a["atk_type"], "awk_sp_cost": a["sp_cost"],
           "awk_atk_weight": a["atk_weight"], "awk_coins": a["coin_count"], "awk_max_power": awk_max}
    for r in e.get("attributeResistList", []):
        if r["type"] in SIN_KR and r["type"] not in ("WHITE", "BLACK", "NEUTRAL", "NONE"):   # egos.csv 는 7대 죄악 내성만
            out[f"res_{SIN_KR[r['type']]}"] = r["value"]
    if e.get("corrosionSkillId"):
        c = skill_expect(e["corrosionSkillId"], T)
        out.update({"cor_name": c["name"], "cor_sin": c["sin"], "cor_type": c["atk_type"], "cor_sp_cost": c["sp_cost"],
                    "cor_atk_weight": c["atk_weight"], "cor_coins": c["coin_count"], "cor_max_power": c["max_power"]})
    return out


def _cmp(key, exp, got, out):
    for k, v in exp.items():
        g = got.get(k)
        if v in (None, "") and g in (None, ""):
            continue
        if _num(g) != _num(v) and str(g) != str(v):
            out.append((key, k, v, g))


def test_skills_csv_원본_수치():
    """data/skills.csv 의 모든 행(인격 덱·추가·수비 스킬, E.G.O 각성·침식·재사용): 기본 위력, 코인 수, 코인 위력(부호), 파괴 불가 코인 수,
    최대·최소 위력, 공격 레벨, 가중치, 정신력 소모, 합 가능, 죄악·공격·행동 유형, 이름이 원본 계산과 같다."""
    bad, n = [], 0
    for r in _csv("skills.csv"):
        sid = int(r["skill_id"])
        if sid not in R.skills():
            bad.append((r["owner_id"], sid, "원본 스킬 없음", None, None))
            continue
        exp = skill_expect(sid, U if r["owner_type"] == "인격" else T)
        _cmp((r["owner_id"], sid, r["slot"]), exp, r, bad)
        n += 1
    assert n >= 1100, n
    assert bad == [], _fmt(bad)


def test_skills_csv_행이_원본_스킬_전부():
    """skills.csv 에 원본 인격(현지화 있음)의 모든 attributeList·defenseSkillIDList 스킬과 E.G.O 의 각성·침식 스킬이 빠짐없이 있다."""
    have = {(int(r["owner_id"]), int(r["skill_id"])) for r in _csv("skills.csv")}
    exp = set()
    for pid, p in R.personalities().items():
        if R.has_loc(pid, "Personalities*"):
            exp |= {(pid, a["skillId"]) for a in p.get("attributeList", [])} | {(pid, s) for s in p.get("defenseSkillIDList", [])}
    for eid, e in R.egos().items():
        if R.has_loc(eid, "Egos*") and not e.get("hidden") and e.get("requirementList"):
            exp |= {(eid, s) for s in (e.get("awakeningSkillId"), e.get("corrosionSkillId")) if s}
    assert exp - have == set(), sorted(exp - have)[:20]


def test_identities_csv_원본_수치():
    """data/identities.csv: 체력(레벨 65), 방어 레벨, 속도(동기화 4), 물리 내성 3종, 흐트러짐 구간, 등급 표기, 시즌, S1~S3 이름·죄악·공격 유형·최대 위력.
    짝 인격(한 행으로 합친 둘)은 그 행 id 의 원본으로 본다."""
    bad, rows = [], _csv("identities.csv")
    for r in rows:
        _cmp(int(r["id"]), pair_expect(dict(r, pair_ids=PAIRS().get(int(r["id"]), ""))), r, bad)
    assert len(rows) >= 198
    assert bad == [], _fmt(bad)


def test_탐색기_인격_원본_수치():
    """viewer/metrics.json 의 인격 행이 identities.csv 와 같은 원본 계산값을 갖는다 (탐색기에 보이는 체력·속도·내성·스킬 최대 위력)."""
    bad = []
    for r in _viewer()["identities"]:
        _cmp(r["id"], pair_expect(r), r, bad)
    assert bad == [], _fmt(bad)


def test_egos_csv_원본_수치():
    """data/egos.csv: 죄악 비용(표기·합계), 등급, 죄악 내성 7종, 각성·침식 스킬 이름·죄악·공격 유형·정신력 소모·가중치·코인 수·최대 위력 (동기화 4)."""
    bad, rows = [], _csv("egos.csv")
    for r in rows:
        _cmp(int(r["id"]), ego_expect(int(r["id"])), r, bad)
    assert len(rows) >= 118
    assert bad == [], _fmt(bad)


def test_탐색기_EGO_원본_수치():
    bad = []
    for r in _viewer()["egos"]:
        if r.get("pending"):
            continue
        _cmp(r["id"], {k: v for k, v in ego_expect(r["id"]).items() if k in r}, r, bad)
    assert bad == [], _fmt(bad)


def test_체력_식이_원본_값과_맞다():
    """체력 계산이 원본 수치를 그대로 쓰는지 몇 명을 손으로: LCB 수감자 이상(10101) 기본 체력 + 레벨당 x 65."""
    p = R.personalities()[10101]
    hp = math.floor(p["hp"]["defaultStat"] + p["hp"]["incrementByLevel"] * LEVEL)
    row = next(r for r in _csv("identities.csv") if r["id"] == "10101")
    assert int(row["hp"]) == hp
