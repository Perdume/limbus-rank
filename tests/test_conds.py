import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import conds as CD  # noqa: E402


class U:
    """시뮬레이터 Unit 대신: {(자원, 횟수인지): 값}."""

    def __init__(self, d):
        self.d = d

    def get(self, k, count=False):
        return self.d.get((k, count), 0)


P = CD.Parser(["불꽃나비의 관", "생체 재료", "차원 균열", "보존", "탄환", "우제트의 눈 [선봉]", "과열 연료", "12구산 연료"], ["차원 균열"])


def test_sum_of_two_keywords_per_step():
    spec = P.parse("[사용시] 대상의 [화상]과 [출혈]의 합 6당, 코인 위력 +1 (최대 2)")
    assert spec["gates"] == [] and spec["per"][1] == "sum" and spec["per"][2] == "per" and spec["per"][3] == 6
    tg = U({("Combustion", False): 4, ("Laceration", False): 9})
    assert CD.value(spec, U({}), tg) == (1.0, 2)


def test_mixed_subjects_and_count():
    spec = P.parse("[사용시] 자신의 [충전] 횟수와 대상의 [파열], [차원 균열]의 합 6당, 최종 위력 +1")
    terms = spec["per"][0]
    assert ("me", "Charge", True) in terms and ("tg", "Burst", False) in terms and ("tg", "차원 균열", False) in terms


def test_bare_names_and_default_target():
    g = P.parse("대상의 출혈 횟수가 5 이상이면, 피해량 +20%")["gates"][0]
    assert g[0] == [("tg", "Laceration", True)] and g[2:4] == ("ge", 5.0)
    g2 = P.parse("자신의 방어 레벨 증가 가 5 이상이면, 합 위력 +2")["gates"][0]
    assert g2[0] == [("me", "방어 레벨 증가", False)]
    # 주어가 없으면 기본 키워드와 이 인격이 대상에게 거는 자원은 대상, 나머지는 자신
    assert P.parse("[화상]이 6 이상이면, 코인 위력 +1")["gates"][0][0] == [("tg", "Combustion", False)]
    assert P.parse("[보존]이 3 이상이면, 코인 위력 +1")["gates"][0][0] == [("me", "보존", False)]


def test_bare_bracket_is_potency_and_count_needs_word():
    assert P.parse("[충전]당 피해량 +3% (최대 15%)")["per"][0] == [("me", "Charge", False)]
    assert P.parse("[충전] 횟수 5당 코인 위력 +1 (최대 2)")["per"][0] == [("me", "Charge", True)]


def test_or_has_and_nested_brackets():
    g = P.parse("대상이 [진폭 변환]이나 [진폭 얽힘] 상태면, 피해량 +30%")
    assert g is False or g["gates"]   # 읽을 수 있으면 '있으면' 조건
    h = P.parse("[사용시] 자신에게 [우제트의 눈 [선봉]]이 있으면, 코인 위력 +1")["gates"][0]
    assert h[0] == [("me", "우제트의 눈 [선봉]", False)] and h[2] == "has"
    o = P.parse("대상에게 [화상] 또는 [출혈]이 있으면, 피해량 +10%")["gates"][0]
    assert o[1] == "max" and CD.value({"gates": [o], "per": None}, U({}), U({("Laceration", False): 2}))[0] == 1.0


def test_dash_line_inherits_header_condition():
    hdr = "[사용시] [불꽃나비의 관] 10당,"
    spec = P.parse("- 합 위력 +1 (최대 3)", hdr)
    assert spec["per"][0] == [("me", "불꽃나비의 관", False)] and spec["per"][3] == 10
    hdr2 = "[사용시] 자신의 [생체 재료] 횟수가 10 이상이면, [생체 재료] 횟수를 5 소모하고 아래 효과 적용"
    g = P.parse("- 최종 위력 +2", hdr2)["gates"][0]
    assert g[0] == [("me", "생체 재료", True)] and g[2:4] == ("ge", 10.0)


def test_spent_will_and_offset():
    s = P.parse("[사용시] 소모한 [12구산 연료]당 피해량 +2% (최대 50%)")["per"]
    assert s[0] == [("used", "12구산 연료", False)]
    assert CD.value({"gates": [], "per": s}, U({}), U({}), {"12구산 연료": 25}) == (1.0, 25)
    w = P.parse("이 스킬에서 소모할 [탄환] 1 당 기본 위력 +1")["per"]
    assert w[0] == [("will", "탄환", False)]
    assert CD.value({"gates": [], "per": w}, U({}), U({}), {("will", "탄환"): 3}) == (1.0, 3)
    o = P.parse("- 10 초과하여 소모한 [충전] 횟수 1당 피해량 +12% (최대 60%)", "[사용시] [충전] 횟수가 10 이상이면, [충전] 횟수를 모두 소모하고,")
    assert CD.value(o, U({("Charge", True): 10}), U({}), {"Charge": 14}) == (1.0, 4)


def test_minus_count_and_state_words_left_for_later():
    m = P.parse("(소모한 [진동] - 1)만큼 이 코인 재사용")
    assert m["per"][2] == "minus" and CD.value(m, U({}), U({}), {"Vibration": 4}) == (1.0, 3)
    for line in ["자신의 보호막이 15 이상이면, 코인 위력 +2", "[적중시] 대상의 정신력이 0 미만이면, 피해량 +20%"]:
        assert P.parse(line) is False, line
    assert P.parse("코인 위력 +1") is None


class S(U):
    def __init__(self, d, state, sp=0):
        super().__init__(d)
        self.state, self.sp = state, sp

    def get(self, k, count=False):
        if k == "@정신력":
            return self.sp
        if k[:1] == "@":
            return self.state.get(k[1:], 0)
        return super().get(k, count)


def test_state_conditions():
    me = S({}, {"속도": 8, "체력%": 40, "잃은 체력%": 60, "공명": 3, "빈 가중치": 2, "지난 턴 피격": 0}, sp=-20)
    tg = S({}, {"속도": 4, "체력%": 70, "잃은 체력%": 30, "부정 효과": 4})
    v = lambda line: CD.value(P.parse(line), me, tg)
    assert v("자신의 속도가 대상보다 3 이상 높으면, 코인 위력 +1") == (1.0, None)
    assert v("속도가 10 이상이면, 코인 위력 +2") == (0.0, None)
    assert v("대상의 속도가 자신보다 느리면, 대상과의 속도 차이 2 당 합 위력 +1 (최대 3)") == (1.0, 2)
    assert v("자신의 체력이 50%미만일 때, 코인 위력 +2") == (1.0, None)
    assert v("대상의 체력이 50% 이상이면, 피해량 +20%") == (1.0, None)
    assert v("[사용시] 자신의 잃은 체력 20%당 합 위력 +1 (최대 3)") == (1.0, 3)
    assert v("대상과 자신의 잃은 체력 합 2% 당 피해량 +1% (최대 50%)") == (1.0, 45)
    assert v("대상이 보유한 부정적인 효과 1개당 피해량 +25% (최대 125%)") == (1.0, 4)
    assert v("질투 공명이 4 이상이면 코인 위력 +1") == (0.0, None)
    assert v("이 스킬을 포함한 공명당 피해량 +5% (최대 30%)") == (1.0, 3)
    assert v("[사용시] 이 스킬 공격 가중치보다 낮은 공격 대상 1당 피해량 +30% (집중 전투의 경우, 부위로 판정)") == (1.0, 2)
    assert v("[사용시] 자신의 정신력이 -15 미만일 때 최종 위력 +3") == (1.0, None)
    assert v("[사용시] 정신력이 최대일 경우, 합 위력 +2, 코인 위력 +1") == (0.0, None)
    assert v("이전 턴에 피해를 받지 않은 경우 코인 위력 +3") == (1.0, None)


def test_speed_more_and_body_subject():
    me = S({}, {"속도": 8})
    tg = S({}, {"속도": 4, "체력%": 20})
    spec = P.parse("자신의 속도가 대상보다 높을수록 코인 위력 +1 (속도 차이 2당 코인 위력 +1. 최대 2)")
    assert CD.value(spec, me, tg) == (1.0, 2)
    spec = P.parse("대상(본체)의 체력이 25% 이하거나 대상에게 [화상]이 있으면, 피해량 +60%")
    g = spec["gates"][0]
    assert g[1] == "any" and [b[0][0] for b in g[3]] == [[("tg", "@체력%", False)], [("tg", "Combustion", False)]]
    assert CD.value(spec, me, tg)[0] == 1.0                                # 체력 20% 라 첫 갈래
    assert CD.value(spec, me, S({}, {"속도": 4, "체력%": 80}))[0] == 0.0     # 둘 다 아님


def test_expression_amounts():
    me = U({("Charge", False): 2, ("보존", False): 3, ("Vibration", True): 6})
    tg = U({("Laceration", False): 9})
    assert P.expr_value("[충전] + 5", me, tg) == 7
    assert P.expr_value("소모한 [진동]x2", me, tg, {"Vibration": 4}) == 8
    assert P.expr_value("자신의 [보존] 위력 + 3", me, tg) == 6
    assert P.expr_value("[출혈]/2", me, tg) == 4
    assert P.expr_value("자신의 [진동] 횟수/2", me, tg) == 3
    assert P.expr_value("수치 + 1", me, tg) is None


def test_sim_unit_keeps_charge_like_count_apart():
    import sim
    u = sim.Unit({"생체 재료": 2}, dual={"생체 재료"})
    u.add("생체 재료", 0, 12)
    u.add("생체 재료", 5, 0)
    assert u.get("생체 재료") == 2 and u.get("생체 재료", True) == 12
    assert u.spend("생체 재료", 5, True) == 5 and u.get("생체 재료", True) == 7
    c = sim.Unit({})
    c.add("Charge", 0, 8)
    assert c.spend("Charge", 5, True) == 5 and c.get("Charge", True) == 3   # 위력 0 이어도 횟수가 남으면 유지
    assert c.spend("Charge", None, True) == 3 and c.get("Charge", True) == 0


def test_tiers_caps_decay_and_cumul():
    import sim
    assert sim.expand_tiers("[사용시] 자신의 [충전]이 3/5 이상이면, 코인 위력 +1/+2") == [
        "[사용시] 자신의 [충전]이 3 이상이면, 코인 위력 +1", "[사용시] 자신의 [충전]이 5 이상이면, 코인 위력 +1"]
    assert sim.expand_tiers("- [생체 재료]가 3/5 이상이면, [강렬한 색채] 2/3 부여") == ["- [생체 재료]가 3/5 이상이면, [강렬한 색채] 2/3 부여"]
    u = sim.Unit({"Charge#횟수": 20})
    u.add("Charge", 0, 30)
    assert u.get("Charge", True) == 20
    m = sim.CUMUL_RE.search("전투 중 누적으로 자신의 [충전] 횟수 10을 소모할 때마다 [충전] 위력 1 얻음")
    assert m and m.group(4) == "충전" and m.group(5) == "1"
    assert sim.DECAY_RE.search("소모 시 특정 스킬의 능력이 상승함. 횟수를 최대 20까지 얻을 수 있음. 턴 종료 시 횟수 1 감소.")


def test_never_rule_only_for_upward_conditions():
    import sim
    assert sim.upward(P.parse("대상의 [화상]이 6 이상이면, 코인 위력 +1"))
    assert sim.upward(P.parse("[출혈] 6당 코인 위력 +1 (최대 2)"))
    assert not sim.upward(P.parse("[사용시] 자신의 [충전] 횟수가 10 미만이면, 자신의 [충전] 횟수 2 증가"))
    assert not sim.upward(("me", "Charge", True, 10, "미만")) and sim.upward(("tg", "Combustion", False, 6, "이상"))
