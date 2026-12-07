"""인격·기프트 점검에서 나온 엔진 공통 원인 고침 (2026-12-07, sim.py·conds.py·score.py)."""
import os
import re
import sys
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import conds as CD  # noqa: E402
import sim  # noqa: E402


class U:
    """시뮬레이터 Unit 대신: {(자원, 횟수인지): 값}."""

    def __init__(self, d):
        self.d = d

    def get(self, k, count=False):
        return self.d.get((k, count), 0)


P = CD.Parser(["보존"], [])


def test_proportional_line_reads_cap():
    # "~에 비례하여 X 증가 (… N 당 +Y. 최대 Z)" -> 단계 줄. 전에는 최대치를 못 읽었다
    assert sim.prop_norm("합 횟수에 비례하여 피해량 증가(합 횟수 1 당 +5%. 최대 50%)") == "합 횟수 1 당 피해량 +5% (최대 50%)"
    # 적 합 위력 감소는 내 합 위력 증가로 (⟨en⟩: 점수 psv_power 에서 빼지 않는 표시)
    assert sim.prop_norm("합 진행 시 대상의 합 위력 -2") == "합 진행 시 합 위력 +2⟨en⟩"


def test_win_gate_only_when_win_governs_the_mod():
    assert sim.win_gate("[합 승리시] 피해량 +10%")
    assert not sim.win_gate("합 승리 시 [호흡] 횟수 1 증가 [호흡] 횟수 5당 코인 위력 +1")


def test_cond_prefix_keeps_comma_inside_condition():
    assert sim.cond_prefix("대상의 [파열]이 15, [파열] 횟수가 3 이상이면, [파열] 2 부여") == "대상의 [파열]이 15, [파열] 횟수가 3 이상이면"


def test_crit_damage_line_is_crit_only_rule():
    r = sim.crit_rule("크리티컬 피해량 +20%", None, None, None, "")
    assert r["crit"] and abs(r["mod"]["dmg"] - 0.2) < 1e-9
    assert sim.crit_rule("받는 크리티컬 피해량 +20%", None, None, None, "") is None


def test_amount_refs_reversed_and_step_spend():
    assert sim.amount_refs("[충전] 횟수 (자신의 [호흡]/2)만큼 증가") == "(자신의 [호흡]/2)만큼 자신의 [충전] 횟수 증가"
    assert sim.amount_refs("[X] 횟수를 5씩 소모하여, 코인 위력 +1 (최대 4)") == "[X] 횟수를 최대 20까지 소모하여, 소모한 [X] 횟수 5당 코인 위력 +1 (최대 4)"


def test_clash_count_condition():
    assert CD.CLASH_N.search("합 횟수 1 당 피해량 +5%").groups() == ("1", "당")
    spec = P.parse("합 횟수 2 당 피해량 +5% (최대 20%)")
    me = U({("@합 횟수", False): 5})
    assert CD.value(spec, me, U({}))[1] == 2


def test_diff_per_steps_never_negative():
    spec = P.parse("대상과의 속도 차이 2 당 피해량 +6% (최대 30%)")
    assert spec["per"][1:3] == ("diff", "per")
    slow, fast = U({("@속도", False): 3}), U({("@속도", False): 8})
    assert CD.value(spec, slow, fast)[1] == 0   # 내가 느리면 0 단계 (전에는 -3 단계)
    assert CD.value(spec, fast, slow)[1] == 2


def test_target_current_hp_is_target():
    m = CD.HP_PCT.search("대상의 현재 체력이 50% 이하면")
    assert CD.WHO(m.group(1)) == "tg"
    assert CD.WHO(CD.HP_PCT.search("현재 체력이 50% 이하면").group(1)) == "me"


def test_trigger_and_probability_lines():
    assert sim.TRIG_RE.search("대상의 [출혈] 2회 발동").groups() == ("출혈", "2")
    evs = [{"line": "공격 적중 시 50% 확률로 [출혈] 1 부여"}, {"line": "공명 1 당 25% 확률로 [출혈] 1 부여"}]
    sim.mark_prob(evs)
    assert evs[0]["prob"] == 0.5 and "prob" not in evs[1]


def test_each_cap_per_value():
    mod = {"clash": 1, "dmg": 0.2, "coin": 0, "final": 0, "base": 0}
    out = sim.each_cap("[X] 3당, 합 위력 +1, 피해량 +20% (각각 최대 3, 60%)", mod)
    assert out["clash"] == 3 and abs(out["dmg"] - 0.6) < 1e-9


def test_defense_only_and_other_identity_headers():
    assert sim.DEF_ONLY.search("- 합 가능 수비 스킬과 합 진행 시, 추가로 합 위력 +3")
    assert sim.DEF_ONLY.search("이번 턴에 수비스킬을 사용한 적에게 입히는 피해량 +10%")
    assert not sim.DEF_ONLY.search("이 스킬은 수비 스킬을 발동시키지 않음")
    assert sim.other_hdr("홍원 군주 홍루와 [존명] 발동 시, 홍원 군주 홍루가 [흑수환염[黑獣丸染]]으로 아래 효과 얻음")
    assert sim.other_hdr("스테이지 시작시 사망한 상태거나 전투 중 사망 시, 거미집의 검 료슈가 아래 효과 얻음")
    assert not sim.other_hdr("전투 시작 시 자신에게 [경혈 갑주]가 있으면, 수치에 따라 아래 효과를 얻음")


def test_stage_resources_and_target_state_defs():
    defs = {"경혈": "- 경혈이 10 이상이면, 경혈 II로 전환됨. / - 경혈이 20 이상이면, 경혈 III으로 전환됨.", "경혈 II": "- 경혈 2단계", "경혈 III": "- 경혈 3단계",
            "표식": "- 받는 피해량 +10%", "낙인": "- 수치 1당 받는 피해량 +2% (최대 10%)"}
    st = sim.stages(defs)
    assert st["경혈"] == [(10, "경혈 II"), (20, "경혈 III")]
    fx = sim.tg_state_fx(defs)
    assert fx["표식"][0]["kind"] == "dmg" and abs(fx["표식"][0]["v"] - 0.1) < 1e-9
    tg = U({("낙인", False): 7})
    tg.get = lambda k, count=False: 7 if k == "낙인" else 0
    dmg, clash = sim.tg_bonus({"낙인": fx["낙인"]}, {}, {}, tg)
    assert abs(dmg - 0.1) < 1e-9 and clash == 0   # 7 x 2% = 14% -> 최대 10%


def _psv_parse():
    """score.py 안쪽 함수 psv_parse 를 꺼낸다 (모듈 전체를 돌리지 않고)."""
    s = open(os.path.join(ROOT, "pipeline", "score.py"), encoding="utf-8").read()
    i = s.index("    # sim.DEF_ONLY·sim.OTHER_HDR")
    j = s.index("    import synergy as SY_", i)
    ns = {"re": re}
    exec(textwrap.dedent(s[i:j]), ns)
    return ns["psv_parse"]


def test_psv_parse_skips_defense_other_identity_and_dot_sublines():
    pp = _psv_parse()
    # 흑수 - 미: 수비 스킬 한정 '대신' 줄·합 위력 줄은 상시로 더하지 않는다
    assert pp(["자신에게 [발각]이 있으면, 적을 공격할 때 기본 스킬 마지막 코인의 피해량 +15%",
               "- 수비 스킬을 장착한 스킬 슬롯 공격 시, 대신 마지막 코인의 피해량 +30%",
               "- 합 가능 수비 스킬과 합 진행 시, 추가로 합 위력 +3"]) == (15.0, 0.0)
    # 다른 인격이 받는 효과 (거미집 엄지 아비 -> 료슈)
    assert pp(["스테이지 시작 시 사망한 상태거나 전투 중 사망 시, 거미집의 검 료슈 인격이 아래 효과 얻음",
               "- 수비 스킬 코인 위력 +1, 보호막을 보유한 대상에게 가하는 기본 공격 스킬 피해량 +10%"]) == (0.0, 0.0)
    # '·' 하위 줄은 머리 줄이 아니다: 아군 사망 조건이 내려간다
    assert pp(["거미집 소속 아군 인격이 사망한 상태면, 아래 효과 적용",
               "- 사망한 인격에 따라 이번 전투 동안 아래 추가 효과를 얻음",
               " · 거미집 검지 아비 이상 : 기본 공격 스킬의 [파괴 불가 코인]의 피해량 +10%"]) == (0.0, 0.0)
    # 자기 '대신' 갈래는 그대로 큰 쪽
    assert pp(["자신의 [지령의 가호] 1당 [지령 표식] 스킬 피해량 +2% (최대 16%)",
               " - [지령의 가호]가 9일 경우, 대신 기본 스킬의 피해량 +20%"]) == (20.0, 0.0)


def test_definition_unbreakable_coins():
    defs = {"검은 신의 가호": "- 최댓값: 100 / - 수치가 25 이상이면, 기본 공격 스킬 사용 시 모든 코인이 파괴 불가 코인이 됨",
            "아르뮈르 에비이예": "- 최댓값 : 100 / - 모든 기본 공격 스킬이 파괴 불가 코인으로 변경됨",
            "매화첨": "- 자신의 조작 패널에서 가장 왼쪽의 기본 공격 스킬이 파괴 불가 코인이 됨",
            "적출 코인": "- 합 진행 시 파괴 불가 코인도 파괴 가능."}
    assert sim.def_unb(defs) == {"검은 신의 가호": 25, "아르뮈르 에비이예": 1}


def test_countless_trigger_line():
    m = sim.TRIG_RE.search("[적중시] 대상의 [화상] 발동. 대상의 [화상] 횟수 1 감소")
    assert m.group(1) == "화상" and m.group(2) is None
    assert not sim.TRIG_RE.search("[출혈] 발동 시 피해량 +10%")


def test_target_state_received_and_dealt_in_one_phrase():
    defs = {"시선": "- 최댓값 : 7 / - 시선 1당 료슈에게 받는 피해량과 료슈에게 가하는 피해량 +10%"}
    f = sim.tg_state_fx(defs)["시선"][0]
    assert f["step"] == 1 and abs(f["v"] - 0.1) < 1e-9 and f["who"] == "료슈"
    tg = U({})
    tg.get = lambda k, count=False: 3 if k == "시선" else 0
    assert abs(sim.tg_bonus({"시선": [f]}, {"title_kr": "N사 E.G.O::경멸, 경외", "sinner_kr": "료슈"}, {}, tg)[0] - 0.3) < 1e-9
    assert sim.tg_bonus({"시선": [f]}, {"title_kr": "LCB 수감자", "sinner_kr": "이상"}, {}, tg)[0] == 0
