"""Gemini v6 대조로 찾은 E.G.O 오독 (2026-12-11 사용자 "오독이 너무 심한거같은데 … 이걸 gemini에서 처리해야겠어").
score.ego_text_mods·ego_buffs·ego_skill_metrics 의 대상 수 갈래, egosup 의 고르기·소모·범위·고정 체력·코인 면·하위 줄·연결 5 패시브."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import score  # noqa: E402
import egosup as E  # noqa: E402

EGOS = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8"))}
CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
A = CFG["assumptions"]
NAMES = {f'{i["title_kr"]} {i["sinner_kr"]}' for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}


def awk(i):
    return EGOS[i]["awakening"]


def test_cap_forms():
    # '(각각 최대 8, 최대 30%)' 는 앞 수치마다, '(최대 3, 코인당 1회)' 는 앞 수치, 숫자 없는 '피해량 증가 (최대 20%)' 는 +20%
    assert score.ego_norm_caps("자신의 [호흡] 4당, 합 위력 +1, 피해량 +6% (각각 최대 8, 최대 30%)") == \
        "자신의 [호흡] 4당, 합 위력 +1 (최대 8), 피해량 +6% (최대 30%)"
    assert score.ego_norm_caps("마지막 코인 사용시 최종 위력 +1 (최대 3, 코인당 1회)").endswith("최종 위력 +1 (최대 3)")
    assert score.ego_norm_caps("자신의 잃은 체력 비율만큼 피해량 증가 (최대 20%)") == "자신의 잃은 체력 비율만큼 피해량 +20%"
    assert score.ego_norm_caps("크리티컬 피해량 증가 (최대 50%)") == "크리티컬 피해량 +50%"   # MOD_RE 가 크리티컬은 뺀다


def test_each_cap_reads_max():
    # 착영휘도: 합 위력 +1 → 최대 8, 피해량 +6% → 최대 30%
    sk, _, _, n = score.ego_text_mods(awk(20509), NAMES, None, A)
    assert abs(sk["clash"] - 7) < 1e-9 and abs(sk["dmg"] - 0.24) < 1e-9 and n == 1
    # 하모니: '잃은 체력 비율만큼 피해량 증가 (최대 20%)'
    sk, _, _, _ = score.ego_text_mods(awk(21009), (), None, A)
    assert abs(sk["dmg"] - 0.20) < 1e-9


def test_coin_targeted_bonus_goes_to_that_coin():
    # 광휘: '4번째로 사용할 코인의 피해량 +100%' 는 스킬 전체가 아니라 1번 코인(재사용 3번)의 마지막 타격 하나
    x = EGOS[21209]["awakening_next"][0]
    sk, coins, at, _ = score.ego_text_mods(x, (), "single", A)
    assert (4, 1.0) in at and abs(sk["dmg"] + 1.0) < 1e-9


def test_single_target_bonus_excludes_aoe():
    # 파도의 만가 (가중치 3): '공격 대상이 1명이면, 코인 위력 +2, 피해량 +100%' 와 광역 1.6배는 함께 오지 않는다 → 대상 1명 갈래 (광역 1배)
    m = score.ego_skill_metrics(awk(20810), A, None)
    assert m["tg_branch"] == "대상 1명" and abs(m["dmg_total_cond"] - m["dmg_cond"]) < 1e-9
    multi = score._ego_branch(awk(20810), A, None, (), "multi")
    assert multi["dmg_total_cond"] < m["dmg_total_cond"]


def test_main_target_only_coin_has_no_aoe():
    # 구멍 뫼르소 1번 코인 '이 코인은 메인 타겟에게만 적중함' (재사용 4회): 광역 값은 2번 코인 몫에만
    s = awk(20510)
    multi = score._ego_branch(s, A, None, (), "multi")
    assert multi["dmg_main_cond"] > 0
    assert abs(multi["dmg_total_cond"] - ((multi["dmg_cond"] - multi["dmg_main_cond"]) * score.aoe_mult(7, A) + multi["dmg_main_cond"])) < 1e-6


def test_spent_stack_supplied_only_by_itself():
    # 삼천대세계 료슈 3번 코인 '[나생]을 모두 소모하고, 소모한 수치 5당 피해량 +1% (최대 198%)': [나생]은 이 스킬의 '[공격 종료시] 1 얻음' 뿐
    # (거미집의 검 료슈는 처치 시) → 2번 사용 평균 0.5 → +0.1%, 전에는 +198%
    _, coins, _, _ = score.ego_text_mods(awk(20409), (), None, {**A, "ego_cond_all": False})   # 조건 전부 충족을 끈 PR #35 규칙
    assert abs(coins[2][1] - (0.001 - 1.98)) < 1e-9


def test_status_buff_fixes():
    br = [b for b in score.ego_buffs(awk(20408), A) if b["keyword"] == "Breath"]   # 흉통: 문턱 15·5 대신 얻는 양 최대 6·3
    assert sorted((b["potency"], b["count"]) for b in br)[:2] == [(0, 3), (6, 0)]
    cap = [b for b in score.ego_buffs(awk(20504), A) if b["keyword"] == "Combustion"]   # 카포테: 무작위 적 5명 = 적
    assert all(b["side"] == "enemy" for b in cap)
    bl = [b for b in score.ego_buffs(awk(20806), A) if b["keyword"] == "Laceration"]   # 날갯짓 '[출혈] 1 ~ 4' → 2.5
    assert bl[0]["potency"] == 2.5
    p = score.head_chance(A["sp_high"])
    hd = [b for b in score.ego_buffs(awk(20708), A) if b["keyword"] == "Vibration"]   # 쏠린 관성: 앞면 5, 뒷면 횟수 3
    assert hd[0]["count"] == 1 and abs(hd[1]["potency"] - 5 * p) < 1e-9 and abs(hd[2]["count"] - 3 * (1 - p)) < 1e-9


def test_support_choice_consume_range():
    C = dict(E.DEFAULT)
    # '공격 위력 증가 또는 수비 위력 증가 1': 둘 중 하나
    h = E._buff_hits("무작위 아군에게 공격 위력 증가 또는 수비 위력 증가 1 부여", C["ally"], 0.6)
    assert h == [("공격 위력 증가", 1, 0.5), ("수비 위력 증가", 1, 0.1)]
    # '충전 횟수 2를 소모하여' 는 주는 양이 아니다
    h = E._buff_hits("자신의 충전 횟수 2를 소모하여 아군 1명의 충전 횟수 1 증가", C["ally"], 0.6)
    assert h == [("충전", 1, 0.3)]
    assert E._buff_hits("아군 1명이 [리듬] 1 ~ 3 얻음", C["ally"], 0.6) == [("리듬", 2.0, 0.3)]


def test_support_flat_hp_and_coin_face():
    C = {**E.DEFAULT, "ally_hp": 150, "p_head": 0.9, "crit": 0.2}
    # 소다: 앞면 체력 15 x 2명 (고정값), 뒷면 정신력 15 x 2명
    t, why = E.ego_support(EGOS[20604], C, (1.0, 1.0), ())
    d = {w[0]: w[1] for w in why}
    assert abs(d["체력 15 회복 x 2명 (앞면)"] - 15 / 150 * 10 * C["hp_per10"] * 2 * 0.9) < 0.01
    assert abs(d["정신력 15 회복 x 2명 (뒷면)"] - 1.5 * C["sp_per10"] * E.sp_turns(15, None) * 2 * 0.1) < 0.01


def test_support_sub_lines_inherit_recipients():
    C = dict(E.DEFAULT)
    # 가시 화원: '- (가장 높은 공명 수 - 2)만큼 회복 대상 증가 (최대 3)' → 4 + 3 = 7 → 6명
    _, why = E.ego_support(EGOS[21205], C, (1.0, 1.0), ())
    assert any(w[0] == "체력 22% 회복 x 6명" for w in why)
    # 전기울음 뫼르소: 부여 대상 1 + 5 명, '- 자신과 부여 대상에게 [질투 피해량 증가] 1 부여'
    _, why = E.ego_support(EGOS[20506], C, (1.0, 1.0), ())
    names = [w[0] for w in why]
    assert "[충전] 8 x 6명" in names and names.count("[질투 피해량 증가] 1 x 6명") == 2


def test_sync5_passive_not_counted():
    # 소다 패시브 2개: 연결 2~4 판(2040511)과 연결 5 판(2040512). 연결 4 기준이면 앞의 것만
    C = dict(E.DEFAULT)
    _, why = E.ego_support(EGOS[20405], C, (1.0, 1.0), ())
    assert sum(1 for w in why if "수비 위력 감소" in w[0]) == 1
    _, why5 = E.ego_support(EGOS[20405], {**C, "uptie": 5}, (1.0, 1.0), ())
    assert sum(1 for w in why5 if "수비 위력 감소" in w[0]) == 2
