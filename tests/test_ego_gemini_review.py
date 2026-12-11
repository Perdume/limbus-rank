"""Gemini 가정 검토 (2026-12-11) 중 E.G.O 13~19·점수화 B 에서 원문·위키·데이터로 확인해 고친 것.

- E.G.O 패시브는 E.G.O 스킬을 쓴 다음 턴부터 전투 끝까지 (KR_TutorialDesc tutorial_403_10), '[상시 효과]' 는 처음부터.
- [피해량 증가]·[취약] 은 피해 공식의 동적 괄호에서 더해져 묽어지고 상태이상 고정 피해는 늘리지 않음 (위키 Damage Formula).
- 이번 턴 중간에 거는 받는 피해 디버프는 그 뒤 아군만, [마비] 수치는 코인 하나에 한 번 (KR_BattleKeywords).
- 레벨 차 1 = 1/26 고정 괄호, 공격 레벨 3 차이당 합 위력 +1 (위키 Combat).
- 서포트 1점의 '회전 피해' 는 스킬 6장 합이 아니라 3:2:1 가중 평균 한 번 (Gemini '6배 과대' 는 틀림).
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import egosup as E  # noqa: E402

CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
EGOS = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8"))}
C = {**E.DEFAULT, "pt_dmg": 3.6, "ally_dmg": 36.0, "hp_per10": 3.4, "sp_per10": 1.9, "sp_gain": 6.7, "cond_all": True}


def pts(line, c=C):
    return sum(v for _, v in E.line_points(line, c))


def test_config_passive_turns():
    sup = CFG["ego_support"]
    assert sup["passive_mult"] == 4 and sup["passive_always"] == 8
    assert sup["enemy_share_now"] == 3 and sup["enemy_share_coin"] == 1 and sup["all_hp_death"] is False


def test_passive_always_block_counts_whole_battle():
    # 구멍 뫼르소: '[상시 효과]' 묶음과 '[사용 효과]' 묶음. 같은 줄이라도 상시 묶음은 passive_always, 사용 효과는 passive_mult 턴
    e = {"awakening": None, "awakening_next": [], "passives": [
        {"desc_kr": "[상시 효과]\n턴 시작 시 모든 아군의 정신력 3 회복\n\n[사용 효과]\n턴 시작 시 모든 아군의 정신력 3 회복", "min_uptie": 1}]}
    tot, why = E.ego_support(e, C)
    vals = sorted(v for _, v, _ in why)
    assert abs(vals[1] / vals[0] - C["passive_always"] / C["passive_mult"]) < 1e-3   # 근거 줄 값은 소수 둘째 자리 반올림
    assert abs(tot - sum(vals)) < 0.05


def test_once_passive_line_is_one_turn():
    f = E.line_factor("자신이 전투에 처음 등장할 때, 아군 3명의 정신력 15 회복", "", "", (), True, False, C, C["passive_mult"])
    assert f == (1 / C["passive_mult"], "")


def test_fragile_now_vs_next_turn():
    now = pts("[적중시] 나태 취약 2 부여")
    nxt = pts("[적중시] 다음 턴에 나태 취약 2 부여")
    assert abs(nxt / now - C["enemy_share_taken"] / C["enemy_share_now"]) < 1e-6
    # 전투 시작 시 조건 + 합 승리 시 부여 = 이번 턴 중간
    assert abs(pts("전투 시작 시 분노 완전 공명이 발동했으면, 합 승리 시 메인 타겟에게 [분노 취약] 1 부여 (턴당 1회)") * 2 - now) < 1e-6
    # 턴 시작 시 부여 = 이번 턴 전체
    assert E.whole_turn("턴 시작 시, 모든 적에게 [취약] 1 부여", "턴 시작 시, 모든 적에게 [취약] 1 부여")


def test_paralysis_one_coin_each():
    v = pts("[적중시] 마비 3 부여")
    assert abs(v - 3 * C["enemy"]["마비"] * C["enemy_share_coin"]) < 1e-6


def rows(full, status, cond, raw):
    return {"rot_dmg_full": full, "rot_status_dmg": status, "rot_dmg_cond": cond, "rot_dmg_cond_pow": raw}


def test_dynamic_dilution_and_level_units():
    c = {**C, "ally": dict(E.DEFAULT["ally"]), "enemy": dict(E.DEFAULT["enemy"]), "pt_dmg": 4.0}
    # 회전 피해 40 중 상태이상 4, 스킬 자체 피해량 % 로 36 / 30 = 1.2 배 → [피해량 증가] 1 = 0.1 x 36 / 1.2 = 3.0 = 0.75 점
    E.dyn_level_units(c, [rows(40, 4, 36, 30)] * 3)
    assert abs(c["dyn_k"] - 0.75) < 1e-6
    assert abs(c["ally"]["피해량 증가"] - 0.75) < 1e-6 and abs(c["enemy"]["취약"] - 0.75) < 1e-6
    # 레벨 1 = 스킬 피해 36 / 26 → 점수 / 4
    assert abs(c["lvl_k"] - round(36 / 26 / 4, 3)) < 1e-6
    assert abs(c["enemy"]["방어 레벨 감소"] - c["lvl_k"]) < 1e-6
    assert abs(c["ally"]["공격 레벨 증가"] - round(c["lvl_k"] + c["enemy"]["합 위력 감소"] / 3, 3)) < 1e-6
    # 공격 위력 증가(최종 위력)는 동적 괄호가 아니라 그대로
    assert c["ally"]["공격 위력 증가"] == E.DEFAULT["ally"]["공격 위력 증가"]


def test_all_hp_death_is_opt_in():
    e = EGOS.get(21008)   # 오혈읍루 싱클레어
    if not e:
        return
    off, why_off = E.ego_support(e, C)
    on, why_on = E.ego_support(e, {**C, "all_hp_death": True})
    assert not any("체력 전부 소모" in a for a, _, _ in why_off)
    assert any("체력 전부 소모" in a for a, _, _ in why_on)
    assert on < off - 30


def test_rotation_is_one_skill_not_six():
    m = os.path.join(ROOT, "viewer", "metrics.json")
    if not os.path.exists(m):
        return
    ids = json.load(open(m, encoding="utf-8"))["identities"]
    # 3:2:1 가중 평균 한 번이면 회전 피해(조건 충족)가 덱에서 가장 센 스킬 한 번을 넘지 않는다
    assert all((r["rot_dmg_cond"] or 0) <= (r["burst_dmg_cond"] or 0) + 1e-6 for r in ids)
