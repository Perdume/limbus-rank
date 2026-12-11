"""E.G.O 조건 전부 충족 (2026-12-11 사용자 "그런 조건은 다 만족한다는 전제로 해봐", 카드 '처치·인격 전용 전부',
"특정 수치가 n 이상일때나 n마다 다 만족한다는조건으로 재계산해"). config assumptions.ego_cond_all / egosup cond_all."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import score  # noqa: E402
import egosup as E  # noqa: E402

CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
A = {**CFG["assumptions"], "ego_cond_all": True}
EGOS = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8"))}
C = {**E.DEFAULT, "pt_dmg": 3.6, "ally_dmg": 36.0, "hp_per10": 3.4, "sp_per10": 1.9, "sp_gain": 6.7, "cond_all": True}


def awk(i):
    return EGOS[i]["awakening"]


def nxt(i):
    return EGOS[i]["awakening_next"][0]


def need_stacks():
    if not score.buff_max_stack():
        pytest.skip("원본 static-data 없음 (pipeline/fetch.py)")


def test_default_is_on():
    assert CFG["assumptions"]["ego_cond_all"] is True and E.DEFAULT["cond_all"] is True


def test_max_stack_from_data():
    need_stacks()
    ms = score.buff_max_stack()
    assert ms["나생[羅生]"] == 999 and ms["잿빛 탄환"] == 5 and ms["눈물로 벼려낸 검"] == 3 and ms["닳아버린 긍지"] == 999


def test_spent_stack_at_cap_and_single_target_double():
    need_stacks()
    # 삼천대세계 3번 코인 '[나생]을 모두 소모하고 … (최대 198%)': 상한 그대로 (평균으로 줄이지 않음)
    _, coins, _, _ = score.ego_text_mods(awk(20409), (), None, A)
    assert coins[2][1] == 0.0 and abs(coins[2][2] - 2.48) < 1e-9
    # '- 공격 대상이 1명이면, 이 효과가 2배로 적용됨': 대상 1명 갈래에서만 +198% 한 번 더
    _, coins, _, _ = score.ego_text_mods(awk(20409), (), "single", A)
    assert abs(coins[2][1] - 1.98) < 1e-9
    _, coins, _, _ = score.ego_text_mods(awk(20409), (), "multi", A)
    assert coins[2][1] == 0.0


def test_uncapped_per_n_uses_max_stack():
    need_stacks()
    # 눈물로 벼려낸 검: [눈물로 벼려낸 검] 1당 +50% → 3개 (+1.0), [닳아버린 긍지] 20당 +1% → 999 에서 49 (+0.48)
    sk, _, _, _ = score.ego_text_mods(awk(20611), (), None, A)
    assert abs(sk["dmg"] - 1.48) < 1e-9
    # 부셰: [잿빛 탄환] 1당 합 위력 +2 → 5개 (+8), '- 소모값 1당 피해량 +8%' → 5 (+0.32), 여럿 갈래라 '1명이면 +100%' 는 뺌 (−1.0)
    sk, _, _, _ = score.ego_text_mods(nxt(20211), (), "multi", A)
    assert sk["clash"] == 8.0 and abs(sk["dmg"] - (0.32 - 1.0)) < 1e-9


def test_alt_power_and_double_line():
    # 오혈읍루 - 종: '[오혈]이 3 이상이면 기본 위력 +1 / - 5 이상이면 대신 +3' → +2 더
    sk, _, _, _ = score.ego_text_mods(nxt(20608), (), None, A)
    assert sk["base"] == 2.0
    # 흉통 료슈: '대신 최종 위력 + (최대 공명 수) (최대 6)', '대신 코인 위력 + (최대 공명 수/2) (최대 3)'
    sk, _, _, _ = score.ego_text_mods(awk(20408), (), None, A)
    assert sk["final"] == 6.0 and sk["coin"] == 3.0
    # 명령 : 용해: '- [경화막]이 있으면, 이 효과와 최댓값이 2배로 증가' → 25% 한 번 더
    sk, _, _, _ = score.ego_text_mods(awk(20209), (), None, A)
    assert abs(sk["dmg"] - 0.25) < 1e-9


def test_kill_and_id_specific_lines_count():
    f = lambda t, head="", block="", passive=True, dies=False, names=(): E.line_factor(t, head, block, names, passive, dies, C)
    assert f("[적 처치 시] 아군 전체가 각자 최대 체력의 15%만큼 체력 회복", passive=False) == (1.0, "")
    assert f("정신력이 가장 낮은 <H사> 소속 아군 인격 3명의 정신력 15 회복", block="[가주 후보 이스마엘 전용 상시 효과]") == (1.0, "")
    assert f("자신을 제외한 아군이 대기 해제 또는 복귀할 때 대상에게 [호흡] 위력 4 부여") == (1.0, "")
    assert f("- 다음 턴에 모든 아군에게 [탐식 피해량 증가] 1 부여", "자신 사망시", dies=True) == (1 / C["passive_mult"], "")   # 자기 스킬로 죽는 E.G.O: 한 번
    # 오혈읍루 - 종: 죽는 손해는 그대로 뺀다 (사용자 "자신이 죽는 리스크만큼 마이너스")
    tot, why = E.ego_support(EGOS[20608], C)
    d = {a: b for a, b, _ in why}
    assert d["사용 뒤 사망: 남은 4턴 피해 손해 (재사용)"] == -40.0
    assert d["[죄악 속성의 피해량 증가] 1 x 6명 (패시브)"] > 0
    tot, why = E.ego_support(EGOS[20811], C, names={"가주 후보 이스마엘"})
    assert {a: b for a, b, _ in why}["정신력 15 회복 x 3명 (패시브)"] > 0


def test_support_max_forms():
    def items(i):
        return {a: b for a, b, _ in E.ego_support(EGOS[i], C)[1]}
    d = items(21205)   # 가시 화원: '- 완전 공명 6 이상이면, 다음 턴에도 동일한 효과' → [사용시] 묶음 2배
    assert d["[위력 증가] 1 x 5명 (다음 턴에도)"] == 6.0
    d = items(20807)   # 지난 날 이스마엘: '(10 + …)% 회복 (최대 20% 회복)' → 20%, '- 회복량이 최대 체력의 10%만큼 증가'
    assert "체력 20% 회복 x 2명" in d and "체력 회복량 +10% x 2명" in d
    d = items(20907)   # 저주못 로쟈: '- 회복 대상 수 +1', '1개당 2.5%만큼 회복량이 증가 (최대 10%)'
    assert "체력 15% 회복 x 3명" in d and "체력 회복량 +10% x 3명" in d
    d = items(20208)   # 흉통 파우스트: '[호흡] 위력을 (최대 공명 수)만큼 부여 (최대 부여량 : 6)'
    assert "[호흡] 6 x 6명" in d
    off = {**C, "cond_all": False}   # 끄면 한 번 값
    d = {a: b for a, b, _ in E.ego_support(EGOS[20807], off)[1]}
    assert "체력 10% 회복 x 2명" in d and "체력 회복량 +10% x 2명" in d
