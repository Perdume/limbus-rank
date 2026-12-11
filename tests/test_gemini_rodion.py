"""Gemini v6 대조(로쟈 인격, 2026-12-11)에서 찾은 엔진 공통 오독 고침: sim.amount_refs·conds.clause·아군 대상 스킬."""
import os
import sys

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


def test_value_word_amount_becomes_expression():
    # "[X] 수치만큼 [Y]" / "[X] 위력만큼 [Y]": 전에는 계산식으로 바꾸지 못해 말없이 빠졌다 (10913 [지키는 검], 10713 [충전])
    assert sim.amount_refs("[적중시] [지키는 검] 수치만큼 [침잠] 부여 (최대 5)") == "[적중시] ([지키는 검])만큼 [침잠] 부여 (최대 5)"
    assert sim.amount_refs("- 턴 시작시, 자신의 [충전] 위력만큼 [방어 레벨 증가] 얻음 (최대 6)") == \
        "- 턴 시작시, (자신의 [충전])만큼 [방어 레벨 증가] 얻음 (최대 6)"
    # 피해 문장은 그대로 (이벤트가 아님)
    assert "([화상])만큼" not in sim.amount_refs("자신의 [화상] 위력만큼 화상 피해를 받음")


def test_either_per_uses_each_divisor():
    # "[A] 10 또는 대상의 [B] 6당 코인 위력 +1 (최대 2)": 전에는 A 도 6당이었다
    P = CD.Parser(["딜리버리 캐리어 - 로쟈"], [])
    sp = P.parse("[딜리버리 캐리어 - 로쟈] 10 또는 대상의 [파열] 6당 코인 위력 +1 (최대 2)")
    me = U({("딜리버리 캐리어 - 로쟈", False): 12})
    assert CD.value(sp, me, U({("Burst", False): 0}))[1] == 1     # 12 // 10
    assert CD.value(sp, me, U({("Burst", False): 13}))[1] == 2    # 13 // 6
    assert CD.value(sp, U({("딜리버리 캐리어 - 로쟈", False): 20}), U({}))[1] == 2


def test_either_per_gain_takes_larger():
    line = sim.amount_refs("[적중시] [딜리버리 캐리어 - 로쟈] 5 또는 대상의 [파열] 5당 [방어 레벨 감소] 1 부여 (최대 6, 턴 당 1회)")
    assert line.startswith("[적중시] ([딜리버리 캐리어 - 로쟈]//5*1 또는 대상의 [파열]//5*1)만큼 [방어 레벨 감소] 부여")
    P = CD.Parser(["딜리버리 캐리어 - 로쟈"], [])
    ex = "[딜리버리 캐리어 - 로쟈]//5*1 또는 대상의 [파열]//5*1"
    assert P.expr_value(ex, U({("딜리버리 캐리어 - 로쟈", False): 12}), U({("Burst", False): 7}), {}) == 2
    assert P.expr_value(ex, U({}), U({("Burst", False): 16}), {}) == 3


def _ident(desc):
    sk = {"id": 1, "name_kr": "스킬", "desc_kr": desc, "coins": [{"desc_kr": []}], "buffs": [], "def_type": "ATTACK"}
    return {"id": 99999, "skills": [sk], "extra_skills": [], "defense_skills": [], "passives": [], "init_buffs": []}


def test_ally_target_skill_gives_nothing_to_enemy():
    # [양극성]+[대상 변경 불가]+[합 불가능] 스킬(아군에게 씀)의 '대상' 부여는 적에게 가지 않는다 (10917 르투슈)
    desc = "[합 불가능]\n[대상 변경 불가]\n[양극성]\n[공격 종료시] [두 가위] 1 부여"
    skills = sim.compile_identity(_ident(desc), {"두 가위": "공격 레벨 +3"})[0]
    assert skills[1]["ally_only"]
    assert not [e for e in skills[1]["events"] if e["who"] == "tg"]
    skills = sim.compile_identity(_ident("[공격 종료시] [두 가위] 1 부여"), {"두 가위": "공격 레벨 +3"})[0]
    assert [e for e in skills[1]["events"] if e["who"] == "tg"]
