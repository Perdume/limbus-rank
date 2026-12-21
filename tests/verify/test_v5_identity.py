"""V5 원본 독립 재추출 대조 — 인격 (2026-12-18 검증 V5).

build.py 를 import 하지 않는 작은 판독기(_v5_raw)로 openlethe static-data(personality·skill·passive·personality-passive)와
manual/static 손 입력을 직접 읽어 동기화 4 기준 기대값을 만들고, data/identities.json 의 모든 인격·모든 스킬과 하나씩 견준다.
"""
import re

import pytest

import _v5_cmp as C
import _v5_raw as R

U = R.uptie()[0]


def _fmt(rows, n=12):
    return "\n".join(repr(r) for r in rows[:n]) + (f"\n... 외 {len(rows) - n}건" if len(rows) > n else "")


def test_원본_파일_중복_id_없음():
    """정적 데이터 폴더 전부를 읽었을 때 같은 id 가 다른 내용으로 두 번 나오지 않는다 (build 는 파일 패턴을 골라 읽으므로
    다른 폴더·파일의 같은 id 가 있으면 어느 쪽을 쓰는지가 파일 순서에 달린다)."""
    bad = {sub: R.static(sub, key)[1] for sub, key in (("personality", "id"), ("skill", "id"), ("passive", "id"),
                                                         ("personality-passive", "personalityID"), ("ego", "id"), ("buff", "id"))}
    assert not any(bad.values()), bad


def test_현지화_중복_id_없음():
    """story-data KR 의 같은 종류 파일들 사이에 같은 id 가 다른 문구로 두 번 나오지 않는다 (build.load_loc 은 정렬 순서상 첫 파일이 이김)."""
    bad = {p: R.loc("kr", p)[1] for p in ("Skills*", "Passive*", "Personalities*", "Egos*", "Bufs*", "BattleKeywords*", "EGOgift_*")}
    assert not any(bad.values()), {k: list(v.items())[:5] for k, v in bad.items() if v}


def test_인격_목록이_원본과_같다():
    """현지화 이름(한국어 또는 영문)이 있는 원본 인격 + 원본에 없는 손 입력 인격 = data 의 인격 (빠짐·더함 없음)."""
    exp = set(C.expected_identity_ids())
    got = {i["id"] for i in C.ids()}
    assert exp - got == set(), f"data 에 빠짐: {sorted(exp - got)}"
    assert got - exp == set(), f"원본에 없음: {sorted(got - exp)}"
    man = {i["id"] for i in C.ids() if i.get("manual")}
    assert man == {pid for pid, p in R.personalities().items() if p.get("_manual")}


def test_인격_기본_수치():
    """체력(기본·레벨당), 속도 최소·최대(동기화 4), 물리 내성 3종, 흐트러짐 구간, 방어 보정, 등급·시즌·키워드·소속,
    정신력 증감 조건(mentalConditionInfo), 시작 버프(initBuffList), 한국어 이름."""
    rows = [r for i in C.ids() for r in C.identity_rows(i)]
    assert rows == [], _fmt(rows)


def test_스킬_슬롯과_덱_매수():
    """attributeList 의 덱 스킬(번호 > 0)·추가 스킬(번호 0, 반격용 사본 등)·defenseSkillIDList 수비 스킬의 id, 매수, S1~S3 순서."""
    rows = [r for i in C.ids() for r in C.identity_slots(i)]
    assert rows == [], _fmt(rows)


def test_스킬_수치_전부():
    """모든 인격의 모든 스킬: 기본 위력, 코인(연산·위력·파괴 불가), 코인 수, 공격 가중치, 죄악 속성, 공격 유형,
    행동 유형(ATTACK/GUARD/EVADE/COUNTER), 공격 레벨 보정, 정신력 소모, 합 가능, 등급, 동기화 해금 단계, 숨김 사본(textID), 부여 버프."""
    rows = [r for i in C.ids() for s in C.all_identity_skills(i) for r in C.skill_rows(i["id"], s, U)]
    assert rows == [], _fmt(rows)


def test_스킬_수가_충분히_대조됐다():
    """대조가 헛돌지 않게: 인격 199명·스킬 900개 이상을 실제로 견줬는지."""
    n = sum(len(C.all_identity_skills(i)) for i in C.ids())
    assert len(C.ids()) >= 199 and n >= 900, (len(C.ids()), n)


def test_숨김_사본_스킬에_이름이_있다():
    """README: isHiddenForUI 사본은 textID 로 다른 스킬의 이름·설명을 쓴다. 원본에 한국어 문구가 있는 스킬은 이름이 비지 않는다."""
    bad = []
    for i in C.ids():
        for s in C.all_identity_skills(i):
            raw = R.skills().get(s["id"])
            tid = R.skill_text_id(raw) if raw else None
            has = (tid if tid is not None else s["id"]) in R.loc("kr", "Skills*")[0]
            if has and not s["name_kr"]:
                bad.append((i["id"], s["id"], s["hidden_ui"], s["text_id"]))
    assert bad == []
    hidden = [(i["id"], s["id"]) for i in C.ids() for s in C.all_identity_skills(i) if s["hidden_ui"]]
    assert len(hidden) >= 11   # README: 9개 인격 11개였던 이름 없는 사본


def test_스킬_단계_병합_모호한_곳():
    """동기화 단계 병합에서 빈 목록이 '지움'인지 '변경 없음'인지에 따라 값이 달라지는 곳은 코인 목록 2곳뿐이다
    (10616 동부 섕크 협회 3과 홍루 1061602·1061604 동기화 4: coinList []). 코인 없는 스킬은 없으므로 '변경 없음'이 맞다.
    새 패치로 이런 곳이 늘면 이 테스트가 알린다."""
    amb = []
    used = {s["id"] for i in C.ids() for s in C.all_identity_skills(i)}
    for sid in sorted(used):
        prev = {}
        for d in sorted(R.skills()[sid].get("skillData") or [], key=lambda x: x.get("gaksungLevel", 1)):
            if d.get("gaksungLevel", 1) > U:
                continue
            for k, v in d.items():
                if v in ([], {}) and prev.get(k):
                    amb.append((sid, d.get("gaksungLevel"), k))
                elif v not in (None, [], {}):
                    prev[k] = v
    assert sorted(amb) == [(1061602, 4, "coinList"), (1061604, 4, "coinList")]


@pytest.mark.xfail(strict=True, reason="발견: 10815 LCD 현장추리팀 이스마엘 수비 스킬 1081504 '앞길을 밝힐게요'·1081507 '형세 읽기' 코인이 "
                   "원문 [파괴 불가 코인]·정적 color GREY/grade 2 인데 SuperCoin 스크립트가 없어 data unbreakable=False")
def test_파괴불가_코인_세_신호가_일치():
    """파괴 불가 코인 신호 셋 — 코인 스크립트 SuperCoin, 정적 코인 표시(color GREY·grade 2), 한국어 코인 문구 [SuperCoin] — 중
    하나라도 켜진 코인은 data 의 unbreakable 이 True 여야 한다 (build 는 SuperCoin 스크립트만 본다)."""
    bad = []
    for i in C.ids():
        for s in C.all_identity_skills(i):
            raw = R.skills().get(s["id"])
            if not raw:
                continue
            d = R.level_merge(raw["skillData"], U)
            kr = R.loc_text(R.loc("kr", "Skills*")[0].get(R.skill_text_id(raw) or s["id"]), U)
            kc = kr.get("coinlist") or []
            for j, (c, ours) in enumerate(zip(d.get("coinList") or [], s["coins"])):
                grey = c.get("color") == "GREY" and c.get("grade") == 2
                txt = j < len(kc) and any("[SuperCoin]" in (x.get("desc") or "") for x in kc[j].get("coindescs") or [])
                if (grey or txt) and not ours["unbreakable"]:
                    bad.append((i["id"], i["title_kr"], s["id"], s["name_kr"], j + 1, {"grey": grey, "text": txt}))
    assert bad == [], _fmt(bad)


def test_패시브_목록과_조건():
    """전투 패시브·서포트 패시브(personality-passive, 동기화 4 이하 가장 높은 단계)의 id 와 조건(공명/보유, 죄악, 개수), 해금 단계."""
    rows = [r for i in C.ids() for r in C.passive_rows(i)]
    assert rows == [], _fmt(rows)


def test_패시브_조건은_공명_보유_중_하나만():
    """한 패시브에 attributeResonanceCondition 과 attributeStockCondition 이 같이 있으면 build 는 보유 쪽만 남긴다. 그런 패시브가 없는지."""
    both = sorted({x["id"] for i in C.ids() for f in ("passives", "support_passives") for x in i[f] if R.expect_passive(x["id"])["both"]})
    assert both == []


def test_passiveSet_은_personality_passive_에_포함():
    """세 인격(10304·10305·10310)의 personality 항목에 따로 있는 passiveSet/supporterPassiveSet 은 build 가 읽지 않는다.
    그 목록이 personality-passive(동기화 4) 목록 안에 있어 data 가 더 적게 갖지 않는지 확인한다
    (10310 은 personality-passive 쪽에 1031003 이 하나 더 있다: 보고서 참고)."""
    pp = R.personality_passives()
    for pid, p in R.personalities().items():
        for key, src in (("passiveSet", "battlePassiveList"), ("supporterPassiveSet", "supporterPassiveList")):
            if p.get(key):
                ids_ = set((R.level_pick(pp[pid].get(src), U) or {}).get("passiveIDList", []))
                assert set(p[key]["passiveIdList"]) <= ids_, (pid, key)


def test_서포트_패시브는_동기화3부터():
    """서포트 패시브는 원본에서 동기화 3 단계 목록에 있다. 동기화 4 가정이라 모든 인격이 1개 이상 가진다."""
    none = [i["id"] for i in C.ids() if not i["support_passives"]]
    assert none == []


MENTAL_DECODE = (
    (re.compile(r"^On(Win|Lose)DuelAsParryingCountMultiply(\d+)AndPlus(\d+)Percent(IfMpNotLessThan0)?(WithEmphasis)?$"),
     lambda m: ("win" if m[1] == "Win" else "lose", int(m[2]), int(m[3]), bool(m[4]))),
    (re.compile(r"^On(Win|Lose)DuelLessMpTarget(\d+)$"), lambda m: ("win_less" if m[1] == "Win" else "lose_less", int(m[2]), 0, False)),
    (re.compile(r"^OnKillEnemyByOtherAlly(?:AsLevelRatioMultiply|ExceptSupportiveAction)?(\d+)$"), lambda m: ("ally_kill", int(m[1]), 0, False)),
    (re.compile(r"^OnKillEnemy(?:AsLevelRatioMultiply|Mp)(\d+)$"), lambda m: ("kill", int(m[1]), 0, False)),
    (re.compile(r"^OnDie(?:Ally|BladeLineageAlly)(?:AsLevelRatio|Mp)?(\d+)$"), lambda m: ("ally_die", int(m[1]), 0, False)),
)


def _decode(code):
    for rx, f in MENTAL_DECODE:
        m = rx.match(code)
        if m:
            return f(m)
    return None


def test_정신력_조건_코드를_모두_해석():
    """원본의 모든 mentalConditionInfo 조건 코드(동기화 4)가 독립 해석기로 읽히고, 시뮬 sim.mental_rules 가 같은 사건·부호·값·합 횟수 %·
    '정신력 0 이상일 때만' 으로 읽는다 (조용히 버려지는 코드 없음)."""
    import simenv
    unknown, diff = set(), []
    for i in C.ids():
        exp = []
        for side, codes in i["mental"].items():
            for c in codes:
                d = _decode(c)
                if d is None:
                    unknown.add(c)
                    continue
                exp.append((d[0], 1 if side == "add" else -1, d[1], d[2], d[3]))
        got = simenv.sim.mental_rules(i)
        if sorted(exp) != sorted(got):
            diff.append((i["id"], sorted(exp), sorted(got)))
    assert unknown == set(), sorted(unknown)
    assert diff == [], _fmt(diff)


def test_정신력_조건_한정어는_엔진이_무시함을_기록():
    """코드의 한정어(BladeLineage = 검계 아군만, ExceptSupportiveAction = 지원 행동 제외, WithEmphasis = 표시 강조)는 sim.mental_rules 가 버린다.
    시뮬(sp_event)은 합 승리·패배만 굴리고 처치·아군 사망 사건은 쓰지 않으므로(보스 1 대 1) 지금 값에 영향이 있는 한정어는
    합 사건의 WithEmphasis 뿐이고, 이것은 표시용이다. 합 사건에 다른 한정어가 붙은 코드가 새로 생기면 알린다."""
    bad = sorted({c for i in C.ids() for cs in i["mental"].values() for c in cs
                  if re.match(r"^On(Win|Lose)Duel", c)
                  and re.sub(r"(IfMpNotLessThan0)?(WithEmphasis)?$", "", c) != re.sub(r"^(.*?Percent|.*?Target\d+).*$", r"\1", c)})
    assert bad == [], bad
