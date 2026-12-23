"""V8 두 해석기 대조 — 줄 단위 (2026-12-18 검증 V8).

같은 원문 줄을 엔진(설명문 정규식, sim.compile_identity)과 Gemini 효과 JSON(v7 수정본)이 따로 읽는다. 둘이 다르면 적어도 하나는 틀렸다.
- 오늘의 일치 수준이 떨어지지 않는지 (새로 엇갈린 줄이 생기면 실패: 원문을 읽고 어느 쪽이 맞는지 판정한 뒤 목록에 넣는다).
- 원문을 읽어 엔진이 틀렸다고 판정한 줄은 xfail(strict) 로 남긴다 (엔진을 고치면 XPASS 로 알려 준다).
- JSON 이 틀렸고 엔진이 맞은 줄은 지금 엔진 읽기를 지키는 시험으로 둔다.
표와 근거는 tools/verify/v8_lines.py 가 /tmp/limbus_verify/v8/ 에 쓴다.
"""
import json
import os

import pytest

import _v8_diff as V

JF = V.JF
sim = V.sim

# ── 오늘(2026-12-18, d71efd6) 값 ──
# 2026-12-12 판 수정을 합친 값 (전에는 1054, 3195, 2874): 붉은 신 싱클레어(11016) 허기·맥동 줄 10개를 스크립트가 맡고, 스크립트가 넣은 품격 피해량 줄 11개가 는다.
SAME_MIN = 1053          # jsonfx: JSON 로 바꿈 (엔진과 같음)
# 소속 인원 조건은 다 켜고 센다 (fixture full_team). '쓸만한 아군' 기준에서는 인원이 모자란 줄이 빠져 티어에 따라 조금 적다
# (흑운회 부조장 이스마엘 10811 패시브 [흑운도], N사 광신도 싱클레어 11005 피해량 +10%).
ENGINE_LINES = 3196      # 엔진이 효과를 만든 원문 줄 (README '효과 JSON 층')
MATCHED_MIN = 2865       # 그중 Gemini 원본에서 같은 줄을 찾은 수
# jsonfx.LOG 가 적은 '내용·조건이 다른' 줄 (README 의 5 줄)
LOGGED = {(10509, ("p", 1050911, None)), (10709, ("p", 1070911, None)), (10807, ("p", 1080701, None)),
          (10916, ("s", 1091607, None)), (11014, ("p", 1101401, None))}
# Gemini 원본과 맞대 갈래가 다른 줄 (판정은 보고서 /tmp/limbus_verify/reports/v8.md 의 (d)):
#   JSON 이 수치를 빠뜨림(unparsed_numbers) — 탄환·연료 보유 줄, 10212·10214·10705·10816·10914·11106: 엔진 맞음
#   10216 '[불꽃나비의 관] 10당, - 합 위력 +1 (최대 3)': 엔진 맞음 (JSON 은 머리 줄의 '당' 을 잃음)
#   10415 '[검흔[잔상]] 1 부여': 엔진 맞음 (정의 '참격 속성으로 받는 피해량 +1%' 는 대상 디버프, JSON 은 자신)
#   10706 '파열 부여 값 +1': 엔진은 뒤에서 부여량 증가(amp)로 바꿈, JSON 은 수치를 못 풂 — 엔진 맞음
#   10315 머리 줄 '스킬 효과로 [약속된 못] 부여 시 …': 엔진 틀림 (발동 조건을 부여로 읽음, 아래 xfail)
#   10709 [신속]: 엔진이 놓침 (아래 xfail) · 11014 [혈염 [血炎]]: 설명문 읽기는 놓치나 m11014 스크립트가 줌 (아래 시험)
KNOWN_DIFFS = {
    (10117, ("p", 1011702, None), "상태:엔진에만"), (10212, ("s", 1021203, None), "상태:엔진에만"),
    (10212, ("s", 1021205, None), "상태:엔진에만"), (10214, ("p", 1021401, None), "상태:엔진에만"),
    (10216, ("s", 1021602, None), "비례:엔진은 비례, JSON 은 고정"), (10216, ("s", 1021603, None), "비례:엔진은 비례, JSON 은 고정"),
    (10315, ("p", 1031502, None), "상태:엔진에만"), (10406, ("p", 1040611, None), "상태:엔진에만"),
    (10414, ("p", 1041402, None), "상태:엔진에만"), (10415, ("p", 1041501, None), "상태:대상"),
    (10512, ("p", 1051202, None), "상태:엔진에만"), (10514, ("p", 1051402, None), "상태:엔진에만"),
    (10705, ("s", 1070503, None), "상태:엔진에만"), (10706, ("p", 1070611, None), "상태:엔진에만"),
    (10709, ("p", 1070911, None), "상태:JSON 에만"), (10816, ("p", 1081602, None), "상태:엔진에만"),
    (10914, ("s", 1091402, 1), "상태:엔진에만"), (11013, ("p", 1101312, None), "상태:엔진에만"),
    (11014, ("p", 1101401, None), "상태:JSON 에만"), (11106, ("p", 1110611, None), "상태:엔진에만"),
    (11211, ("p", 1121102, None), "상태:엔진에만"),
}
# 엔진이 그 자리에서 아무것도 안 만들었고 모형 밖·스크립트 몫도 아닌 JSON 줄 (둘 다 엔진이 놓침, 아래 xfail)
KNOWN_JSON_ONLY = {(10101, ("s", 1010103, 2)), (10404, ("s", 1040402, 2))}
# 효과 JSON 층을 켜면 컴파일 결과가 바뀌는 인격 (꼬리표·json 표시·값이 None 인 칸은 빼고)
KNOWN_CHANGED = {10202, 10209, 10309, 10316, 10412, 10509, 10515, 10709, 10715, 10807, 10810, 10916, 11010, 11014, 11017, 11208, 11210, 11114}

_C = {}


@pytest.fixture(scope="module", autouse=True)
def full_team():
    """소속 인원 조건이 다 켜지는 편성(--team full)으로 컴파일한다: 쓸만한 아군(종합 A 이상)은 순위를 따라 바뀌어, 재계산만 해도 켜지는 줄 수가 달라진다."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("LIMBUS_TEAM", "full")
        yield


@pytest.fixture(scope="module")
def roster():
    import simenv
    return simenv.ids(), simenv.defs()


def _text(iid, roster):
    """설명문 모드 컴파일 (캐시)."""
    if iid not in _C:
        ids, defs = roster
        i = next(x for x in ids if x["id"] == iid)
        with V.effect_source("text"):
            _C[iid] = sim.compile_identity(i, defs)
    return _C[iid]


def _events(iid, roster):
    sk, pev = _text(iid, roster)[:2]
    return [e for C in sk.values() for e in C["events"]] + pev


def _rules(iid, roster):
    sk = _text(iid, roster)[0]
    return [r for C in sk.values() for r in C["rules"]] + (next(iter(sk.values()))["prules"] if sk else [])


@pytest.fixture(scope="module")
def json_pass(roster):
    """효과 JSON 층을 켠 컴파일 한 바퀴: jsonfx 집계·기록과, 설명문 모드와 결과가 다른 인격."""
    ids, defs = roster
    saved = (dict(JF.STATS), list(JF.LOG), list(JF.MISS))
    JF.STATS.clear(), JF.LOG.clear(), JF.MISS.clear()
    changed, tag_diff, logged = set(), set(), set()
    try:
        for i in ids:
            with V.effect_source("text"):
                a = V.compiled_sig(sim.compile_identity(i, defs), V.JSON_KEYS)
            with V.tag_only():
                b = V.compiled_sig(sim.compile_identity(i, defs), V.JSON_KEYS)
            n0 = len(JF.LOG)
            with V.effect_source("json"):
                c = V.compiled_sig(sim.compile_identity(i, defs), V.JSON_KEYS)
            logged |= {(i["id"], tuple(l["where"])) for l in JF.LOG[n0:]}
            if a != b:
                tag_diff.add(i["id"])
            if a != c:
                changed.add(i["id"])
        stats = dict(JF.STATS)
    finally:
        JF.STATS.clear(), JF.LOG.clear(), JF.MISS.clear()
        JF.STATS.update(saved[0]), JF.LOG.extend(saved[1]), JF.MISS.extend(saved[2])
    return {"stats": stats, "changed": changed, "tag_diff": tag_diff, "logged": logged}


def test_tag_only_is_text_mode(json_pass):
    """맞대기의 바탕: 효과 JSON 층의 줄 꼬리표만 붙인 실행(_v8_diff.tag_only)은 설명문 모드와 컴파일 결과가 같다 (199명 전부)."""
    assert json_pass["tag_diff"] == set()


def test_jsonfx_agreement_not_lower(json_pass):
    """jsonfx 가 JSON 으로 바꾼 줄 중 엔진과 같은 줄이 오늘 값(SAME_MIN) 밑으로 내려가지 않고, 내용·조건이 다른 줄은 README 의 5 줄뿐."""
    st = json_pass["stats"]
    assert st.get("JSON 로 바꿈 (엔진과 같음)", 0) >= SAME_MIN
    assert st.get("JSON 로 바꿈 (내용 다름)", 0) + st.get("JSON 로 바꿈 (조건만 다름)", 0) <= len(LOGGED)
    assert json_pass["logged"] <= LOGGED
    assert sum(v for k, v in st.items() if k != "조건: 엔진이 이미 읽음 (엔진 것)") == ENGINE_LINES   # 줄마다 갈래 하나 (+조건 메모)


def test_json_layer_changes_known(json_pass):
    """효과 JSON 층을 켜서 컴파일이 바뀌는 인격이 오늘 목록(18명) 밖으로 늘지 않는다 (늘면 그 줄을 원문과 대조할 것)."""
    assert json_pass["changed"] <= KNOWN_CHANGED


@pytest.fixture(scope="module")
def gem_rows(roster):
    if V.gemini_by_id() is None:
        pytest.skip("Gemini 원본 identities.json 없음 (LIMBUS_GEMINI_DIR)")
    ids, defs = roster
    G = V.gemini_by_id()
    rows, jo = [], []
    for i in ids:
        lines, _ = V.engine_lines(i, defs)
        rows += V.compare_identity(i, defs, G.get(i["id"]), lines)
        jo += V.json_only(i, defs, G.get(i["id"]), lines)
    return rows, jo


def test_gemini_line_agreement_not_lower(gem_rows):
    """Gemini 원본과의 줄 대조: 맞춘 줄 수가 줄지 않고, 갈래가 다른 줄은 판정을 마친 목록 안에만 있다."""
    rows, _ = gem_rows
    assert len(rows) == ENGINE_LINES
    assert sum(r["matched"] for r in rows) >= MATCHED_MIN
    got = {(r["id"], tuple(r["where"]), d[0]) for r in rows for d in r["diffs"]}
    assert got <= KNOWN_DIFFS, sorted(got - KNOWN_DIFFS, key=str)


def test_gemini_json_only_known(gem_rows):
    """엔진이 아무것도 안 만든 자리에 JSON 만 단순 부여·위력을 적은 줄 (모형 밖·스크립트 몫 제외)은 판정한 2 줄뿐."""
    _, jo = gem_rows
    got = {(x["id"], tuple(x["where"])) for x in jo if not x["out_of_model"] and not x["mech"]}
    assert got <= KNOWN_JSON_ONLY, sorted(got - KNOWN_JSON_ONLY, key=str)


# ── JSON 이 틀리고 엔진이 맞은 줄: 지금 엔진 읽기를 지킨다 ──

def test_engine_keeps_header_per_10216(roster):
    """새벽 사무소 해결사 파우스트 S2 '나비 베기': '[사용시] [불꽃나비의 관] 10당, / - 합 위력 +1 (최대 3)'.
    JSON 은 고정 합 위력 +1 로 읽었지만 원문은 관 10당 +1, 최대 3. 엔진이 맞다."""
    r = next(r for r in _rules(10216, roster) if r.get("sid") == 1021602 and r["line"].startswith("- 합 위력 +1"))
    assert r["mod"]["clash"] == 3.0 and list(r["spec"]["per"][0]) == [("me", "불꽃나비의 관", False)] and r["spec"]["per"][3] == 10.0


def test_engine_gives_debuff_to_target_10415(roster):
    """거미집의 검 료슈 패시브 '자신의 기본 공격 스킬이 크리티컬 적중시, [검흔[잔상]] 1 부여': [검흔[잔상]] 정의는
    '수치 10당 참격 속성으로 받는 피해량 +1%' (받는 쪽 디버프)라 대상에게. JSON 은 자신(self)으로 적었다. 엔진이 맞다."""
    ev = [e for e in _events(10415, roster) if "[검흔[잔상]] 1 부여" in e["line"] and e["op"] == "give"]
    assert ev and all(e["who"] == "tg" for e in ev)


def test_engine_reads_both_potency_and_count_10806(roster):
    """남부 리우 협회 4과 이스마엘 S3 '대상의 화상과 화상 횟수가 6 이상이면, 피해량 +50%': 위력과 횟수 둘 다 6 이상 (min).
    JSON 은 횟수 하나로 적었다 (README 에도 적힌 엇갈림). 엔진이 맞다."""
    r = next(r for r in _rules(10806, roster) if "[화상] 횟수가 6 이상" in r["line"])
    g = (r.get("spec") or {}).get("gates") or []
    terms = {t for x in g for t in x[0]}
    assert ("tg", "Combustion", False) in terms and ("tg", "Combustion", True) in terms and g[0][1] == "min"


def test_engine_reads_consumed_amount_10106(roster):
    """W사 3등급 정리 요원 이상 S3 '[공격 시작 전] 충전 횟수를 15 소모했다면, 파열 횟수 3 증가': 이번 스킬에서 소모한 양.
    JSON 조건은 주어가 자신·대상뿐이라 보유량(self 충전 횟수 15 이상)으로 적었다. 엔진('used')이 맞다."""
    e = next(e for e in _events(10106, roster) if "횟수를 15 소모했다면" in e["line"] and e["res"] == "Burst")
    assert e["spec"]["gates"][0][0][0][0] == "used"


def test_engine_keeps_unparsed_amount_10705(roster):
    """로보토미 E.G.O:: 여우비 히스클리프 S3 '[사용시] 침잠 6을 얻고, 자신의 침잠 횟수 3 증가': JSON 은 '6 을 얻고' 를 못 풀었다
    (unparsed_numbers). 엔진은 [침잠] 6 과 횟수 3 둘 다. 엔진이 맞다."""
    got = {(e["res"], e["n"], bool(e.get("cnt"))) for e in _events(10705, roster) if e["line"].startswith("[사용시] [침잠] 6을 얻고")}
    assert {("Sinking", 6, False), ("Sinking", 3, True)} <= got


# ── 엔진이 틀린 줄 (원문을 읽고 판정): xfail strict ──

@pytest.mark.xfail(strict=True, reason="발견: 10709 멀티크랙 사무소 해결사 히스클리프 패시브 '턴 종료 시 [충전]이 3 이상이면, 다음 턴에 [신속] 1, "
                                      "[합 위력 증가] 1 추가로 얻음' — 설명문 모드 엔진은 [신속] 을 놓침 (JSON 층만 채움)")
def test_10709_haste_read(roster):
    got = {e["res"] for e in _events(10709, roster) if "[신속] 1, [합 위력 증가] 1 추가로 얻음" in e["line"]}
    assert {"신속", "합 위력 증가"} <= got


def test_11014_blood_flame_by_script():
    """흑수 - 유 싱클레어 패시브 '전투 종료시 자신에게 [화상]이 있으면, 다음 턴 시작시 [혈염 [血炎]] 1, …': 공통 규칙 이벤트에는 [혈염] 이 없지만
    (겹괄호 이름) 메커니즘 스크립트 m11014.turn_end 가 '자신에게 [화상]이 있으면 다음 턴 [혈염] 1' 을 준다. 설명문 모드 전체로는 맞다
    (README 의 'JSON 이 채운 줄, 엔진이 놓침' 은 이벤트만 본 말)."""
    import inspect
    M = sim.MX.get(11014)
    src = inspect.getsource(M.turn_end)
    assert "BURN" in src and "add(BLOOD, 1, nxt=True)" in src


@pytest.mark.xfail(strict=True, reason="발견: 효과 JSON 층이 메커니즘 스크립트가 이미 주는 자원을 다시 이벤트로 넣음 — 11014 흑수 - 유 싱클레어 "
                                      "'다음 턴 시작시 [혈염 [血炎]] 1' 을 JSON 이 채우면 m11014.turn_end 의 1 과 겹쳐 턴마다 2 (혈염 효과가 있음/없음만 "
                                      "봐서 지금 결과 영향은 없음)")
def test_json_layer_no_double_supply_11014(roster):
    ids, defs = roster
    i = next(x for x in ids if x["id"] == 11014)
    with V.effect_source("json"):
        pev = sim.compile_identity(i, defs)[1]
    assert not [e for e in pev if e["res"] == "혈염 [血炎]" and "다음 턴 시작시 [혈염" in e["line"] and e["op"] in ("gain", "give")]


def _gated_on(x, who, res):
    return any(t[0] == who and t[1] == res for g in ((x.get("spec") or {}).get("gates") or ()) for t in g[0]) \
        or (x.get("gate") and x["gate"][0] == who and x["gate"][1] == res)


@pytest.mark.xfail(strict=True, reason="발견: 10509 데드레빗츠 보스 뫼르소 패시브 '[파열]이 있는 대상과 합 진행 시 합 위력 +1' — "
                                      "엔진은 대상 조건을 떼고 늘 +1")
def test_10509_burst_condition(roster):
    r = next(r for r in _rules(10509, roster) if r["line"].startswith("[파열]이 있는 대상과 합 진행 시"))
    assert _gated_on(r, "tg", "Burst")


@pytest.mark.xfail(strict=True, reason="발견: 10807 어금니 보트 센터 해결사 이스마엘 패시브 '[진동]이 있는 대상에게 공격 적중 시 침잠 횟수 1 증가' — "
                                      "엔진은 대상 조건을 떼고 늘 증가 (팀 침잠 횟수 공급 0.65 -> 0.78 로 부풂)")
def test_10807_vibration_condition(roster):
    e = next(e for e in _events(10807, roster) if e["line"].startswith("[진동]이 있는 대상에게 공격 적중 시"))
    assert _gated_on(e, "tg", "Vibration")


@pytest.mark.xfail(strict=True, reason="발견: 10916 거미집 엄지 아비 로쟈 '[사냥 표적]을 보유한 대상 공격 시, 코인 위력 +1' — 엔진은 조건 없이 늘 +1")
def test_10916_hunt_mark_condition(roster):
    r = next(r for r in _rules(10916, roster) if r["line"].startswith("[사냥 표적]을 보유한 대상 공격 시"))
    assert _gated_on(r, "tg", "사냥 표적")


@pytest.mark.xfail(strict=True, reason="발견: 10101 LCB 수감자 이상 S3 '연격' 3코인 '[적중시] 대상의 정신력이 0미만이면 다음 턴에 취약 1 부여' — "
                                      "괄호 없는 '취약' 을 스킬 줄에서는 안 읽고(bare_st 는 패시브 줄만) 데이터 스크립트(1010103_1)도 buffs 로 안 풀려 "
                                      "부여가 통째로 빠짐. JSON 은 tg 취약 1 + 조건")
def test_10101_fragile_read(roster):
    ids = roster[0]
    s = next(s for x in ids if x["id"] == 10101 for s in x["skills"] if s["id"] == 1010103)
    ev = [e for e in _text(10101, roster)[0][1010103]["events"] if e["coin"] == 2 and e["res"] == "취약"]
    assert ev or any(b["when"] == "coin3" and b["keyword"] == "Vulnerable" for b in s["buffs"])


@pytest.mark.xfail(strict=True, reason="발견: 10404 료. 고. 파. 주방장 료슈 S2 '재.사' 3코인 '[적중시] 대상에게 출혈 또는 마비 가 있으면 다음 턴에 "
                                      "체력 회복 감소 4 부여' — 같은 원인(괄호 없는 이름, 스크립트 1040403_3)으로 빠짐. 보스 시뮬 영향은 없음")
def test_10404_heal_down_read(roster):
    assert any(e["coin"] == 2 and e["res"] == "체력 회복 감소" for e in _text(10404, roster)[0][1040402]["events"])


@pytest.mark.xfail(strict=True, reason="발견: 10315 르누아르 브랜드 매니저 돈키호테 패시브 머리 줄 '스킬 효과로 [약속된 못] 부여 시 자신의 [보존] 횟수가' — "
                                      "발동 조건(… 부여 시)을 [약속된 못] 1 부여 이벤트로 읽음 ('상시' 패시브 이벤트라 발동은 안 해 결과 영향은 없음)")
def test_10315_trigger_not_give(roster):
    assert not [e for e in _events(10315, roster) if e["line"].startswith("스킬 효과로 [약속된 못] 부여 시") and e["op"] == "give"]


@pytest.mark.xfail(strict=True, reason="발견: 10412 N사 E.G.O:: 경멸, 경외 료슈 패시브 '- 자신에게 [경멸의 시선]이 있으면, [시선] 1 추가 부여' — "
                                      "머리 줄의 횟수 제한 '(적 당 턴 당 최대 1회)' 의 '적 당' 을 '[시선] 1당' 비례로 읽음 (이벤트라 양은 그대로, 영향 없음)")
def test_10412_no_spurious_per(roster):
    e = next(e for e in _events(10412, roster) if "[시선] 1 추가 부여" in e["line"])
    assert not (e.get("spec") or {}).get("per")


@pytest.mark.xfail(strict=True, reason="발견: 10515 약지 야수파 스튜던트 뫼르소 패시브 '- 이 효과로 정신력 회복 시 자신의 정신력이 최대면, 다음 턴에 "
                                      "[타격 피해량 증가] 1 얻음' — 엔진은 시점을 못 잡아 '상시'로 두는데 패시브 '상시' 이벤트는 발동하지 않음 (늘 0)")
def test_10515_event_can_fire(roster):
    e = next(e for e in _events(10515, roster) if "[타격 피해량 증가] 1 얻음" in e["line"])
    assert e["ph"] != "상시"


@pytest.mark.xfail(strict=True, reason="발견: 효과 JSON 층의 자기 보고(jsonfx.LOG)가 실제로 바뀐 줄을 빠뜨림 — json_override 의 sig() 가 이벤트의 "
                                      "'당'(spec.per)·시점(ph)을 비교하지 않아 10412 '[시선] 1 추가 부여'(per 삭제)와 10515 '[타격 피해량 증가] 1'"
                                      "(조건 채움 -> 시점 '상시'→'턴 시작')이 '엔진과 같음'으로 집계됨")
def test_json_layer_log_covers_semantic_changes(roster):
    ids, defs = roster
    saved = list(JF.LOG)
    missed = []
    try:
        for iid in (10412, 10515):
            i = next(x for x in ids if x["id"] == iid)
            JF.LOG.clear()
            ch = V.line_changes(i, defs)
            logged = {(tuple(l["where"]), l["raw"]) for l in JF.LOG}
            for w, raw, x, y in ch:
                cosmetic = len(x) == len(y) and all({k for k in set(a) | set(b) if a.get(k) != b.get(k)} <= {"half", "op"} for a, b in zip(x, y))
                if not cosmetic and (tuple(w), raw) not in logged:
                    missed.append((iid, raw))
    finally:
        JF.LOG.clear()
        JF.LOG.extend(saved)
    assert not missed, missed
