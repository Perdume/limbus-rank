"""V5 원본 독립 재추출 대조 — 손 입력 원본 manual/static/20261210*.json (2026-12-18 검증 V5).

원본(openlethe)에 아직 없는 12/10 패치 인격 2명(10516·11018)·E.G.O 20811·기프트 9303~9313 을 원본과 같은 꼴로 손으로 넣은 파일이
(1) 원본 꼴(키 이름·중첩 구조)과 맞고 (2) 값이 비지 않고 숫자 자리에 '?'·None 이 없으며 (3) 원본 197명이 모두 지키는 불변식을 지키고
(4) build 가 '원본에 같은 id 가 없을 때만' 쓰는지, (5) pending.py 의 '?'(미확인) 행이 실제 행과 겹치지 않는지 본다.
2026-12-21: 공식 원본(openlethe 83f5838)에 12/10 항목이 모두 올라와 손 입력 4개 파일을 지우고 원본을 쓴다. 지금은 손 입력이 없어 (1)~(3) 은
빈 목록을 돌고, 다음 패치 때 손 입력이 다시 생기면 그 파일을 같은 잣대로 본다.
"""
import glob
import json
import os
import re

import _v5_cmp as C
import _v5_raw as R

SINS = {"CRIMSON", "SCARLET", "AMBER", "SHAMROCK", "AZURE", "INDIGO", "VIOLET", "NEUTRAL", "WHITE", "BLACK"}
RESIST = {0.5, 0.75, 1, 1.25, 1.5, 2}


def _keys(items):
    out = set()
    for x in items:
        out |= set(x)
    return out


def _walk(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _walk(v, f"{path}.{k}")
    elif isinstance(x, list):
        for j, v in enumerate(x):
            yield from _walk(v, f"{path}[{j}]")
    else:
        yield path, x


def test_손입력_파일_목록과_종류():
    """manual/static 의 네 파일이 원본 폴더 이름과 같은 종류 키(personality·skill·passive·personality-passive·ego·ego-gift-mirrordungeon·
    mirrordungeon-theme-floor)와 hard_only 만 쓴다."""
    kinds = set(R.manual())
    assert kinds <= {"personality", "skill", "passive", "personality-passive", "ego", "ego-gift-mirrordungeon", "mirrordungeon-theme-floor", "hard_only"}
    for k in kinds - {"hard_only"}:
        assert os.path.isdir(os.path.join(R.ST, k)), k


def test_손입력_값에_물음표_None_없음():
    """숫자·문자 자리에 '?'·None 이 없고, 빈 문자열은 원본도 빈 문자열을 쓰는 키(buffData 의 buffOwner·target 등)에만 있다
    (pending.py 의 '?' 는 data 밖 탐색기 행에만 쓴다)."""
    empty_ok = set()
    for sub in ("skill", "personality", "passive", "ego", "ego-gift-mirrordungeon"):
        for it in R.static(sub)[0].values():
            empty_ok |= {path.split(".")[-1] for path, v in _walk(it) if v == ""}
    bad = []
    for kind, items in R.manual().items():
        for f, it in items:
            for path, v in _walk(it):
                if v is None or (isinstance(v, str) and ("?" in v or (v.strip() == "" and path.split(".")[-1] not in empty_ok))):
                    bad.append((f, kind, path, v))
    assert bad == [], bad[:10]


def test_손입력_키_이름이_원본_꼴():
    """손 입력 항목의 키가 원본 같은 종류에서 쓰는 키 안에 있다 (오타·다른 이름 없음). 스킬은 skillData·coinList·abilityScriptList·buffData 까지."""
    bad = []
    for kind, sub, key in (("personality", "personality", "id"), ("passive", "passive", "id"), ("personality-passive", "personality-passive", "personalityID"),
                           ("ego", "ego", "id"), ("ego-gift-mirrordungeon", "ego-gift-mirrordungeon", "id")):
        allowed = _keys(R.static(sub, key)[0].values())
        for f, it in R.manual().get(kind, []):
            bad += [(f, kind, it.get(key), k) for k in set(it) - allowed]
    raw_s = list(R.static("skill")[0].values())
    K = {"skill": _keys(raw_s), "sd": _keys(d for s in raw_s for d in s.get("skillData", [])),
         "coin": _keys(c for s in raw_s for d in s.get("skillData", []) for c in d.get("coinList") or []),
         "ab": _keys(a for s in raw_s for d in s.get("skillData", []) for lst in [d.get("abilityScriptList") or []] + [c.get("abilityScriptList") or [] for c in d.get("coinList") or []] for a in lst),
         "bd": _keys(a["buffData"] for s in raw_s for d in s.get("skillData", []) for lst in [d.get("abilityScriptList") or []] + [c.get("abilityScriptList") or [] for c in d.get("coinList") or []] for a in lst if a.get("buffData"))}
    for f, s in R.manual().get("skill", []):
        bad += [(f, "skill", s["id"], k) for k in set(s) - K["skill"]]
        for d in s["skillData"]:
            bad += [(f, "skillData", s["id"], k) for k in set(d) - K["sd"]]
            for lst in [d.get("abilityScriptList") or []] + [c.get("abilityScriptList") or [] for c in d.get("coinList") or []]:
                for a in lst:
                    bad += [(f, "ability", s["id"], k) for k in set(a) - K["ab"]]
                    bad += [(f, "buffData", s["id"], k) for k in set(a.get("buffData") or {}) - K["bd"]]
            for c in d.get("coinList") or []:
                bad += [(f, "coin", s["id"], k) for k in set(c) - K["coin"]]
    assert bad == [], bad


def test_손입력_스크립트_이름():
    """손 입력 스킬의 스크립트 이름이 원본 전체에 있는 이름(숫자만 다른 같은 꼴 포함)이다. 새 E.G.O 고유 스크립트 등 원본에 없는 이름은
    알려진 것뿐 (새 패치 고유 효과라 build 는 GiveBuff·SuperCoin·AttackDmgUpByRatioN 만 읽고 나머지는 설명문으로 읽는다)."""
    raw_s = list(R.static("skill")[0].values())
    fam = lambda n: re.sub(r"\d+", "#", n or "")
    known = {fam(a.get("scriptName")) for s in raw_s for d in s.get("skillData", [])
             for lst in [d.get("abilityScriptList") or []] + [c.get("abilityScriptList") or [] for c in d.get("coinList") or []] for a in lst}
    new = sorted({a.get("scriptName") for f, s in R.manual().get("skill", []) for d in s["skillData"]
                  for lst in [d.get("abilityScriptList") or []] + [c.get("abilityScriptList") or [] for c in d.get("coinList") or []]
                  for a in lst if fam(a.get("scriptName")) not in known})
    # 12/10 패치 손 입력 때는 ["20811DmgUpAndHpUseOnStartCoin_used10", "20811HpUseOnStartCoinAndAdditionalDmg_used51_div10",
    # "20811TargetNumAdderOnBB", "AttackDmgMultiplierBeforeAttackDivideByLessThenTargetNum_1", "SkillPowerResultUp"] 였다 (12/21 손 입력 지움).
    assert new == [], new


def test_손입력_인격_불변식():
    """원본 197명이 모두 지키는 꼴: 속도 목록 4단계·최소 <= 최대·최소 단조 증가, 물리 내성 3종(0.5~2), 흐트러짐 구간 내림차순(0~100),
    덱 스킬 매수 3/2/1, 스킬·수비 스킬·패시브 id 가 손 입력에 있음, 정신력 조건 코드는 원본에 있는 코드, 한국어 이름 있음."""
    raw_codes = {c["conditionID"] for p in R.static("personality")[0].values() for side in ("add", "min")
                 for e in p["mentalConditionInfo"].get(side, []) for c in e["conditionIDList"]}
    sk = {s["id"] for _f, s in R.manual().get("skill", [])}
    pa = {s["id"] for _f, s in R.manual().get("passive", [])}
    pp = {s["personalityID"]: s for _f, s in R.manual().get("personality-passive", [])}
    for _f, p in R.manual().get("personality", []):
        mn, mx = p["minSpeedList"], p["maxSpeedList"]
        assert len(mn) == len(mx) == 4 and all(a <= b for a, b in zip(mn, mx)) and mn == sorted(mn), p["id"]
        res = {r["type"]: r["value"] for r in p["resistInfo"]["atkResistList"]}
        assert set(res) == {"SLASH", "PENETRATE", "HIT"} and set(res.values()) <= RESIST, p["id"]
        bs = p["breakSection"]["sectionList"]
        assert bs == sorted(bs, reverse=True) and all(0 < x < 100 for x in bs), p["id"]
        assert sorted(a["number"] for a in p["attributeList"] if a["number"] > 0) == [1, 2, 3], p["id"]
        assert {a["skillId"] for a in p["attributeList"]} | set(p["defenseSkillIDList"]) <= sk, p["id"]
        assert p["hp"]["defaultStat"] > 0 and p["hp"]["incrementByLevel"] > 0 and isinstance(p["defCorrection"], int)
        codes = {c["conditionID"] for side in ("add", "min") for e in p["mentalConditionInfo"].get(side, []) for c in e["conditionIDList"]}
        assert codes <= raw_codes, codes - raw_codes
        ids_ = {x for lst in ("battlePassiveList", "supporterPassiveList") for e in pp[p["id"]][lst] for x in e["passiveIDList"]}
        assert ids_ <= pa, ids_ - pa
        assert R.has_loc(p["id"], "Personalities*")
        assert p["characterId"] in range(1, 13) and p["rank"] in (1, 2, 3)


def test_손입력_스킬_값():
    """손 입력 스킬: 죄악·공격 유형·행동 유형이 원본 값 집합 안, 위력·코인 수치가 숫자, 동기화 4 병합 결과에 코인이 있고, 한국어 이름이 있다."""
    for _f, s in R.manual().get("skill", []):
        d = R.level_merge(s["skillData"], 4)
        assert d.get("attributeType") in SINS, s["id"]
        assert d.get("atkType") in ("SLASH", "PENETRATE", "HIT", "NONE") and d.get("defType") in ("ATTACK", "GUARD", "EVADE", "COUNTER"), s["id"]
        assert isinstance(d.get("defaultValue"), int) and d.get("coinList"), s["id"]
        assert all(c.get("operatorType") in ("ADD", "SUB", "MUL") and isinstance(c.get("scale"), (int, float)) for c in d["coinList"]), s["id"]
        assert R.loc_text(R.loc("kr", "Skills*")[0].get(s["id"]), 4).get("name"), s["id"]


def test_손입력은_원본에_같은_id_가_없을_때만_쓰인다():
    """build: 원본에 같은 id 가 생기면 원본이 이긴다. 손 입력 id 가 원본에 없고, data 의 manual 표시가 손 입력과 정확히 같다
    (12/21 부터 손 입력이 없으므로 data 에도 manual 표시가 없어야 한다)."""
    for kind, sub in (("personality", "personality"), ("skill", "skill"), ("passive", "passive"), ("ego", "ego"),
                      ("ego-gift-mirrordungeon", "ego-gift-mirrordungeon")):
        st = R.static(sub)[0]
        assert [it["id"] for _f, it in R.manual().get(kind, []) if it["id"] in st] == [], kind
    assert {i["id"] for i in C.ids() if i.get("manual")} == {p["id"] for _f, p in R.manual().get("personality", [])}
    assert {e["id"] for e in C.egos() if e.get("manual")} == {e["id"] for _f, e in R.manual().get("ego", [])}
    gifts = R.data("gifts.json")["gifts"]
    assert {g["id"] for g in gifts if g.get("manual")} == {g["id"] for _f, g in R.manual().get("ego-gift-mirrordungeon", [])}


def test_12월10일_패치_항목은_공식_원본에서_온다():
    """12/10 패치 인격 10516·11018, E.G.O 20811, 기프트 9303~9313 이 기록된 원본(data/sources.json 커밋)에 있고, 손 입력은 없으며,
    data/sources.json 의 manual 기록이 manual/static 파일 목록과 같다 (12/21 에 손 입력을 지우고 원본으로 바꿈)."""
    assert {10516, 11018} <= set(R.static("personality")[0])
    assert 20811 in R.static("ego")[0]
    assert set(range(9303, 9314)) <= set(R.static("ego-gift-mirrordungeon")[0])
    assert R.manual() == {}
    files = sorted(f"manual/static/{os.path.basename(f)}" for f in glob.glob(os.path.join(R.MANUAL, "*.json")))
    assert R.data("sources.json").get("manual", {}).get("paths", []) == files
    ids_ = {i["id"]: i for i in C.ids()}
    assert {10516, 11018} <= set(ids_) and not any(ids_[k].get("manual") for k in (10516, 11018))


def test_손입력_기프트_값():
    """손 입력 기프트: 등급 태그 TIER_1~5/EX, 죄악, 가격 숫자, 키워드가 KR_EgoGiftCategory 키(또는 None), 강화 단계 localizeID 의 KR 문구가 있다."""
    cats = set(R.loc("kr", "EgoGiftCategory")[0]) | {"None"}
    loc = R.loc("kr", "EGOgift_*")[0]
    for _f, g in R.manual().get("ego-gift-mirrordungeon", []):
        assert [t for t in g["tag"] if t.startswith("TIER_")] and g["attributeType"] in SINS | {"NONE"}, g["id"]
        assert isinstance(g["price"], int) and g["keyword"] in cats, g["id"]
        assert all(u["localizeID"] in loc for u in g.get("upgradeDataList", [])), g["id"]


def test_미확인_물음표_행이_실제_행과_겹치지_않는다():
    """pending.py: 원본·손 입력에 수치가 없는 새 E.G.O·기프트만 탐색기에 '?' 행으로 넣는다. 지금은 20811·9303~9307 이 원본(12/21 전에는
    손 입력)으로 실제 행이 있으므로 '?' 행이 없어야 하고, 탐색기 목록에 같은 id 가 두 번 나오지 않으며, data/ 에는 pending 행이 없다."""
    root = R.ROOT
    M = json.load(open(os.path.join(root, "viewer", "metrics.json"), encoding="utf-8"))
    G = json.load(open(os.path.join(root, "viewer", "gifts.json"), encoding="utf-8"))
    for rows in (M["egos"], G["gifts"]):
        ids_ = [r["id"] for r in rows]
        assert len(ids_) == len(set(ids_))
        assert [r["id"] for r in rows if r.get("pending")] == []
    assert all("pending" not in e for e in C.egos())
    assert all("pending" not in g for g in R.data("gifts.json")["gifts"])
    assert 20811 in {e["id"] for e in C.egos()}
    assert {9303, 9304, 9305, 9306, 9307} <= {g["id"] for g in R.data("gifts.json")["gifts"]}
