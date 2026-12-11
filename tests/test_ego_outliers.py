"""튀는 E.G.O 네 개 (2026-12-11 사용자 "좀 튀는게 있는데 하모니, 눈물로 벼려낸 검, 공즉시색, 홀리데이"):
정신력 회복 단위, 아군 대상일 때만 주는 부여, 빈 가중치와 광역 값 겹침, 쓰고 나서 얻는 상태, 서브 타겟 피해 감소, 재사용 자기 피해."""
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


def test_sp_unit_is_on_the_same_basis_as_pt_dmg():
    # 정신력 0 → 45 가 아군 스킬 한 번에 더하는 기대 피해 = (24 x 0.8 − 16 x 0.5) x 조건 충족 배(36 / 24) = 16.8.
    # 전에는 중간 정신력·합 승률 기준 비율(1.9점)을 조건 충족·합 승리 기준 점수 값(3.6)에 곱해 31 로 셌다 (정신력 45 기대 피해 28.8 보다 큼).
    rows = [{"rot_dmg_full": 36.0, "rot_dmg_sp0": 16.0, "rot_dmg_sp45": 24.0, "rot_clash_win_sp0": 0.5, "rot_clash_win_sp45": 0.8, "hp": 250}] * 3
    C = E.derive(rows, {}, {"sp_team": 0})
    gain45 = 4.5 * C["sp_per10"] * C["pt_dmg"]
    assert abs(gain45 - 16.8) < 0.05
    assert gain45 < 36.0 * 0.8


def test_ally_mode_buffs_are_not_enemy_status():
    # 눈물로 벼려낸 검 [양극성]: '대상이 아군이면' 주는 [호흡] 5·횟수 3·[충전] 6 은 적을 칠 때는 없다. 자기 [호흡] 3·[충전] 6 만.
    m = score.ego_skill_metrics(EGOS[20611]["awakening"], A, None)
    assert m["status"] == {"Breath": 3, "Charge": 6}


def test_empty_slots_do_not_overlap_aoe_value():
    # 광역 값이 추가 대상 0.6칸을 채운 것으로 세므로 빈 칸은 (가중치 − 1) − 0.6
    assert abs(score.empty_slots(3, A) - 1.4) < 1e-9
    assert abs(score.empty_slots(7, A) - 5.4) < 1e-9
    assert abs(score.empty_slots(2, A) - 0.7) < 1e-9
    assert score.empty_slots(1, A) == 0
    m = score.ego_skill_metrics(EGOS[20811]["awakening"], A, None)
    assert abs(m["low_tg_dmg"] - (0.15 * 5.4 - 0.15)) < 1e-6


def test_stack_gained_after_use_is_averaged_over_uses():
    # '자신의 [눈물로 벼려낸 검] 1당 피해량 +50%' + '[공격 종료시] [눈물로 벼려낸 검] 1 얻음': 첫 사용 0, 두 번째 1 → 2번 평균 0.5
    s = EGOS[20611]["awakening"]
    assert score.ego_own_stack(s, 2) == [("눈물로 벼려낸 검", 0.5, 0.5)]
    assert score.ego_own_stack(s, 3) == [("눈물로 벼려낸 검", 0.5, 1.0)]
    assert score.ego_own_stack({"desc_kr": "자신의 [탄환] 1당 피해량 +10%"}, 2) == []
    m, b = score.ego_skill_metrics(s, {**A, "ego_cond_all": False}, None), score.skill_metrics(s, A, None)   # PR #35 규칙 (조건 전부 충족 끔)
    # 피해량: 1 + 스택 0.25 + 빈 칸 0.5 x 1.4 + [닳아버린 긍지] 0.01 (전에는 1 + 0.5 + 1.0 + 0.01)
    assert abs(m["dmg_cond"] / b["dmg_sp45"] - 1.96) < 1e-6


def test_sub_target_penalty_scales_aoe_value():
    # 하모니: '서브 타겟에게 가하는 피해량 -50%' → 광역 값 0.6 의 절반
    s = EGOS[21009]["awakening"]
    assert score.sub_target_mult(s) == 0.5
    assert score.sub_target_mult(EGOS[20704]["awakening"]) == 1.0
    m = score.ego_skill_metrics(s, A, None)
    assert abs(m["dmg_total_cond"] - m["dmg_cond"] * 1.3) < 1e-6


def test_reuse_self_damage_is_a_cost():
    # 하모니 3번 코인: 재사용할 때마다 '4 ~ 8 만큼 체력 피해 입음' (평균 6 x 재사용 횟수)
    s = EGOS[21009]["awakening"]
    m = score.ego_skill_metrics(s, A, None)
    assert abs(m["self_hp_dmg"] - 6 * m["reuse_cond"]) < 0.05 and m["self_hp_dmg"] > 15      # 재사용 횟수는 소수 둘째 자리까지 적힘
    assert score.ego_skill_metrics(EGOS[20704]["awakening"], A, None)["self_hp_dmg"] == 0
