import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import reuse as R  # noqa: E402

A = {"reuse_cond": 0.5, "reuse_var_n": 2, "reuse_neg_effects": {"base": 1, "cond": 2}}


def _skill(coin_descs, desc="", n=None):
    n = n or len(coin_descs)
    coins = [{"desc_kr": coin_descs[k] if k < len(coin_descs) else [], "scripts": []} for k in range(n)]
    return {"coins": coins, "desc_kr": desc}


def _one(skill):
    rules = R.parse_reuse(skill, A)
    assert len(rules) == 1, rules
    return rules[0]


def test_hit_reuse_with_cap_is_unconditional_count():
    r = _one(_skill([["[적중시] 이 코인 재사용 (스킬당 1회)"]]))
    assert (r["kind"], r["n"], r["cond"], r["var"]) == ("hit", 1, False, False)
    assert R.expected([r], 1, 0.95, 0.15, 45, False, A) == [1.0]


def test_conditional_reuse_uses_assumed_rate_in_base_and_full_in_cond():
    r = _one(_skill([[], [], ["[적중시] 자신의 속도가 10 이상이면, 코인 1회 재사용 (스킬당 1회)"]]))
    assert r["coin"] == 2 and r["cond"]
    assert R.expected([r], 3, 0.95, 0.15, 45, False, A) == [0.0, 0.0, 0.5]
    assert R.expected([r], 3, 0.95, 0.15, 45, True, A) == [0.0, 0.0, 1.0]


def test_head_trigger_repeats_while_heads():
    r = _one(_skill([[], ["[앞면 적중시] 이 코인 재사용 (스킬당 최대 5회)"]]))
    assert (r["kind"], r["n"], r["coin"]) == ("head", 5, 1)
    e = R.expected([r], 2, 0.5, 0.15, 0, False, A)
    assert e[1] == pytest.approx(0.5 + 0.25 + 0.125 + 0.0625 + 0.03125)


def test_crit_and_probability_triggers():
    rc = _one(_skill([["[크리티컬 적중 시] 이 코인 1회 재사용 (스킬당 2회)"]]))
    assert (rc["kind"], rc["n"]) == ("crit", 2)
    assert R.expected([rc], 1, 0.95, 0.4, 45, False, A)[0] == pytest.approx(0.4 + 0.16)
    rp = _one(_skill([["[적중시] 40% 확률로 코인 재사용. 대상이 보유한 부정적인 효과 1개당 재사용 확률 +20%. (스킬당 최대 2회 재사용 가능)"]]))
    assert (rp["kind"], rp["n"], rp["p0"], rp["bonus"]) == ("prob", 2, 0.4, 0.2)
    assert R.expected([rp], 1, 0.95, 0.15, 45, False, A)[0] == pytest.approx(0.6 + 0.36)


def test_variable_count_uses_cap_as_condition():
    r = _one(_skill([["(소모한 [잿빛 탄환] - 1)만큼 이 코인 재사용 (최대 4회)"]]))
    assert r["var"] and r["n"] == 4
    assert R.expected([r], 1, 0.95, 0.15, 45, False, A) == [2.0]
    assert R.expected([r], 1, 0.95, 0.15, 45, True, A) == [4.0]


def test_skill_level_last_coin_and_dash_line_inherits_header():
    sk = _skill([[], []], "[사용시] [불꽃나비의 관] 10당,\n- 합 위력 +1 (최대 3)\n- 마지막 코인 1회 재사용 (스킬당 최대 2회)")
    r = _one(sk)
    assert (r["coin"], r["kind"], r["n"], r["var"]) == (1, "use", 2, True)
    sk2 = _skill([[]], "[연] : 다른 인격의 스킬과 공명 시 아래 효과 발동 (턴당 1회)\n- [사용시] 마지막 코인 1회 재사용")
    assert _one(sk2)["cond"]


def test_easy_conditions_follow_scenario():
    r = _one(_skill([[], [], ["[적중시] 자신의 정신력이 0 이상이면, 이 코인 재사용 (스킬 당 최대 5회)"]]))
    assert not r["cond"] and r["sp_min"] == 0
    assert R.expected([r], 3, 0.5, 0.15, 0, False, A)[2] == 5.0
    assert R.expected([r], 3, 0.3, 0.15, -20, False, A)[2] == 0.0
    h = _one(_skill([["[앞면 적중시] 자신의 체력이 10% 이상이면, 4 ~ 8 만큼 체력 피해 입음 (코인당 1회)\n- 이후 이 코인 재사용 (스킬당 최대 4회)"]]))
    assert (h["kind"], h["cond"], h["var"], h["n"]) == ("head", False, False, 4)


def test_chain_reuse_needs_prior_reuse():
    sk = _skill([[], ["[크리티컬 앞면 적중 시] 이 코인 재사용 (스킬당 1회)",
                     "[재사용 앞면 적중 시] 자신의 [월하청도]가 10 이상이면, 이 코인 재사용 (스킬당 1회)"]])
    rules = R.parse_reuse(sk, A)
    assert [r["kind"] for r in rules] == ["crit", "chain"]
    e = R.expected(rules, 2, 0.5, 0.4, 0, True, A)
    assert e[1] == pytest.approx(0.2 + 0.2 * 0.5)


def test_not_coin_reuse():
    for line in ["[적 처치 시] 이 스킬 1회 재사용", "이 스킬은 외부 효과로 재사용이 불가능함",
                 "[적중시] 체력 15 회복. 코인 재사용 시 체력 회복량 50% 증가.",
                 "[사용시] 자신이 [구름 장벽]을 보유하고 있으면, 이 스킬 코인의 재사용 효과를 조건 없이 모두 발동",
                 "[재사용 적중시] [화상] 1 부여"]:
        assert R.parse_reuse(_skill([[line]]), A) == [], line


def test_reuse_only_bonus_and_buffs():
    sk = _skill([["[적중시] 이 코인 재사용 (스킬당 1회)",
                  "[재사용 적중시] 이 코인 최종 피해량의 30%만큼 나태 피해",
                  "[재사용 앞면 적중 시] 대상의 [출혈]이 10 이상이면, 피해량 +50%",
                  "[재사용 적중시] 이 코인 최종 피해량의 (대상의 [화상] x 2)%만큼 분노 피해 (최대 40%)"]])
    rb = R.reuse_bonus(sk)
    assert rb[0] == [(0.3, False, False), (0.5, True, True), (0.4, False, True)]
    assert R.bonus_of(rb, 1, 0.5, False) == [pytest.approx(0.3)]
    assert R.bonus_of(rb, 1, 0.5, True) == [pytest.approx(0.3 + 0.25 + 0.4)]
    assert R.reuse_only_buff({"script": "GiveBuffOnSAIfRerolled"})
    assert not R.reuse_only_buff({"script": "GiveBuffOnSucceedAttack"})


def test_measured_rate_replaces_assumed_rate():
    r = _one(_skill([[], [], ["[적중시] 자신의 속도가 10 이상이면, 코인 1회 재사용 (스킬당 1회)"]]))
    r["rate"] = 0.2
    assert R.expected([r], 3, 0.95, 0.15, 45, False, A) == [0.0, 0.0, 0.2]
    assert R.expected([r], 3, 0.95, 0.15, 45, True, A) == [0.0, 0.0, 1.0]
