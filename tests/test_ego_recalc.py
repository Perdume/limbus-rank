"""E.G.O 계산 다시 보기 (2026-12-11 사용자 "에고쪽 계산을 다시 해봐"): 광역 값, 빈 가중치 피해, 첫 사용 비용, 서포트 줄 조건, 사망 손해."""
import copy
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
# 이 파일은 PR #35 규칙(처치·인격 전용 조건 0, 쓰고 쌓는 자원 평균)을 본다. 2026-12-11 사용자 결정으로 기본은 조건 전부 충족
# (ego_cond_all / cond_all True, tests/test_ego_cond_all.py) 이라 여기서는 끈다.
A_OFF = {**A, "ego_cond_all": False}
C = {**E.DEFAULT, "pt_dmg": 3.6, "ally_dmg": 36.0, "hp_per10": 3.4, "sp_per10": 1.9, "sp_gain": 6.7, "cond_all": False}


def _sup(e, names=()):
    return E.ego_support(e, C, (1.0, 1.0), names)


def test_first_use_reads_sp_and_resources():
    cost = {"탐식": 6, "우울": 2, "질투": 2}
    s = {"desc_kr": "전투에서 처음 사용 시 정신력 소모량이 10 감소하고, 필요한 E.G.O 자원이 탐식 2, 우울 2, 질투 2 감소\n[공격 시작 전] [호흡] 5 얻음"}
    assert score.first_use(s, cost) == ({"탐식": 4, "우울": 0, "질투": 0}, 10)
    # 옛 꼴, 정신력만, 다음 줄의 인격 전용 감소는 안 읽음
    assert score.first_use({"desc_kr": "전투에서 처음 사용시 필요한 E.G.O 자원이 분노 1, 나태 2, 오만 1 감소"}, {"분노": 2, "나태": 3, "오만": 2})[0] == {"분노": 1, "나태": 1, "오만": 1}
    s2 = {"desc_kr": "전투에서 처음 사용 시 정신력 소모량 15 감소\n- 검계 우두머리 뫼르소면, 필요한 E.G.O 자원이 분노 1, 오만 1, 질투 1 감소"}
    assert score.first_use(s2, {"분노": 1, "오만": 4, "질투": 1}) == ({"분노": 1, "오만": 4, "질투": 1}, 15)
    assert score.first_use({"desc_kr": "처음 사용한 코인이면, 피해량 +10%"}, {"오만": 2}) == ({"오만": 2}, 0)


def test_weight_add_and_aoe_mult():
    w = lambda t: score.ego_weight_add({"desc_kr": t})
    assert w("[공격 시작 전] 대상이 적이면, 공격 가중치 +2") == 2
    assert w("[공격 시작 전] 최대 공명이 4 이상이면, 공격 가중치 +1\n- 해당 공명이 탐식 공명이면, 공격 가중치 +1") == 2
    assert w("[사용시] [오혈]이 3 이상이면, 공격 가중치 +1, 기본 위력 +1\n- 4 이상이면, 위 효과를 대신하여 공격 가중치 +2\n- 5 이상이면, 위 효과를 대신하여 공격 가중치 +3") == 3
    assert w("[공격 시작 전] 공명 수 3당 공격 가중치 +1 (최대 2)") == 2
    assert w("[공격 시작 전] (최대 공명 수 / 2)만큼 공격 가중치 증가 (최대 2, 소수점 버림)") == 2
    assert w("[공격 시작 전] [시엔징]이 있으면, 공격 가중치 +1, 피해량 +25%\n[공격 시작 전] [상급 시엔징]이 있으면, 공격 가중치 +2, 피해량 +45%") == 2
    assert w("이 스킬 공격 가중치보다 낮은 공격 대상 1당 피해량 +15%") == 0
    assert [round(score.aoe_mult(x, {"aoe_value": 0.3}), 2) for x in (1, 2, 3, 7)] == [1.0, 1.3, 1.6, 1.6]


def test_ego_metrics_low_target_bonus_and_no_mutation():
    # 오혈읍루 이스마엘: 가중치 7, 보스 한 부위 → 빈 자리 (6 − 광역 값이 채운 0.6) x 15% = +81% (전에는 +15% 한 번), 총 피해는 한 대상 피해 x 1.6
    s = EGOS[20811]["awakening"]
    before = copy.deepcopy({k: v for k, v in s.items() if k != "metrics"})
    m = score.ego_skill_metrics(s, A, None)
    assert {k: v for k, v in s.items() if k != "metrics"} == before
    assert abs(m["low_tg_dmg"] - (0.15 * 5.4 - 0.15)) < 1e-6 and m["atk_weight_cond"] == 7
    assert abs(m["dmg_total_cond"] - m["dmg_cond"] * 1.6) < 1e-6
    assert abs(m["dmg_total_sp45"] - m["dmg_sp45"] * 1.6) < 1e-6
    assert m["sp_drain"] == 30
    base = score.skill_metrics(s, A, None)
    assert m["dmg_cond"] > base["dmg_cond"] * 1.3


def test_formula_damage_and_tier_lines():
    # 낮은울음 홍루: '피해량 +(식)% (최대 30%)' 와 '대신 … (최대 40%)' 는 큰 쪽 하나
    s = EGOS[20606]["awakening"]
    m, b = score.ego_skill_metrics(s, A, None), score.skill_metrics(s, A, None)
    assert abs(m["dmg_cond"] / b["dmg_cond"] - 1.4) < 1e-6
    # 영작오: [시엔징] +25% 와 [상급 시엔징] +45% 를 더하지 않는다
    s = EGOS[20609]["awakening"]
    assert score.ego_superseded(s) == ["[공격 시작 전] [시엔징]이 있으면, 공격 가중치 +1, 피해량 +25%"]
    m, b = score.ego_skill_metrics(s, A, None), score.skill_metrics(s, A, None)
    assert abs(m["dmg_cond"] / b["dmg_cond"] - 1.45 / 1.70) < 1e-6
    # 착영휘도: '검계 우두머리 뫼르소면, … +200%' 는 인격 전용이라 뺌
    s = EGOS[20509]["awakening"]
    m, b = score.ego_skill_metrics(s, A_OFF, None, {"검계 우두머리 뫼르소"}), score.skill_metrics(s, A, None)
    assert m["dmg_cond"] < b["dmg_cond"] * 0.6


def test_units_heads_and_blocks():
    u = E.units(["머리 줄이면", "- 하위 줄", "", "- 떨어진 줄", "[가주 후보 이스마엘 전용 상시 효과]", "전용 줄", "", "[사용 효과]", "쓰는 줄"])
    assert u == [("머리 줄이면", "", ""), ("- 하위 줄", "머리 줄이면", ""), ("- 떨어진 줄", "", ""),
                 ("전용 줄", "", "[가주 후보 이스마엘 전용 상시 효과]"), ("쓰는 줄", "", "[사용 효과]")]


def test_support_conditions():
    f = lambda t, head="", block="", passive=True, dies=False, names=(): E.line_factor(t, head, block, names, passive, dies, C)
    assert f("턴 시작 시 모든 아군의 정신력 3 회복") == (1.0, "")
    assert f("- 다음 턴에 모든 아군에게 [피해량 증가] 1 부여", "자신의 공격 스킬 종료 시 대상이 사망했으면")[0] == 0.0
    assert f("[적 처치 시] 아군 전체가 각자 최대 체력의 15%만큼 체력 회복", passive=False)[1] == "처치·사망 조건"
    assert f("- 다음 턴에 모든 아군에게 [탐식 피해량 증가] 1 부여", "자신 사망시") == (0.0, "처치·사망 조건")
    assert f("- 다음 턴에 모든 아군에게 [탐식 피해량 증가] 1 부여", "자신 사망시", dies=True) == (1 / C["passive_mult"], "")      # 자기 스킬로 죽는 E.G.O: 한 번
    assert f("이 스킬로 대상을 흐트러짐 상태로 만들거나 처치하면, 아군 1명의 체력 회복", passive=False)[0] == 1.0
    assert f("정신력이 가장 낮은 <H사> 소속 아군 인격 3명의 정신력 15 회복", block="[가주 후보 이스마엘 전용 상시 효과]")[1] == "인격 전용"
    assert f("자신을 제외한 정신력이 가장 낮은 검계 소속 아군 인격 4명의 정신력 10 회복", passive=False)[1] == "소속 한정"
    assert f("자신을 제외한 아군이 대기 해제 또는 복귀할 때 대상에게 [호흡] 위력 4 부여")[1] == "대기 해제·복귀 조건"
    assert f("자신이 전투에 처음 등장할 때, 아군 3명의 정신력 15 회복") == (1 / C["passive_mult"], "")
    assert f("- [공격 종료시] 아군 2명 정신력 5 회복", "로보토미 E.G.O::엄숙한 애도 이상이면,", names={"로보토미 E.G.O::엄숙한 애도 이상"})[1] == "인격 전용"
    assert f("최대 공명 수가 3 이상이면, 아군 2명 정신력 5 회복", names={"로보토미 E.G.O::엄숙한 애도 이상"})[0] == 1.0   # '이상이면' 은 이름이 아니다


def test_support_of_new_ishmael_ego_and_honglu_death():
    tot, why = _sup(EGOS[20811], {"가주 후보 이스마엘"})
    d = {a: b for a, b, _ in why}
    assert d["정신력 15 회복 x 3명 (안 셈: 인격 전용) (패시브)"] == 0.0
    assert d["자신 최대 체력 10% 소모"] < 0 and tot < 5
    assert abs(d["적 [탐식 취약] 1"] - 0.6 * 7) < 1e-6 and abs(d["적 [피해량 감소] 1"] - 0.6 * 3) < 1e-6      # 받는 피해 쪽은 7명, 행동 쪽은 3명
    tot, why = _sup(EGOS[20608])
    d = {a: b for a, b, _ in why}
    assert d["사용 뒤 사망: 남은 4턴 피해 손해 (재사용)"] == -40.0
    assert d["[죄악 속성의 피해량 증가] 1 x 6명 (안 셈: 처치·사망 조건) (패시브)"] == 0.0
    assert d["[탐식 피해량 증가] 1 x 6명 (패시브)"] == 3.6       # 자신 사망시: 한 번 (0.6 x 6명)
    assert tot < 0


def test_ally_keyword_supply_counts():
    pts = dict(E.line_points("[공격 시작 전] 편성 순서가 가장 빠른 아군 (3 + 최대 공명 수)명의 [호흡] 횟수 4 증가", C))
    assert abs(pts["[호흡] 4 x 4명"] - 4 * 0.3 * 4) < 1e-9
