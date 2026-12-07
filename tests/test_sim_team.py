"""2026-12-07 팀 자원 모형(정신력·체력·흐트러짐)과 패시브 '상시' 발동 때 읽기."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import sim  # noqa: E402


def test_mental_rules_from_data():
    r = sim.mental_rules({"mental": {"add": ["OnWinDuelAsParryingCountMultiply10AndPlus20Percent", "OnKillEnemyAsLevelRatioMultiply10",
                                             "OnKillEnemyByOtherAllyAsLevelRatioMultiply5"],
                                     "min": ["OnLoseDuelAsParryingCountMultiply5AndPlus10Percent", "OnDieAllyAsLevelRatio10"]}})
    assert ("win", 1, 10, 20, False) in r and ("lose", -1, 5, 10, False) in r
    assert ("kill", 1, 10, 0, False) in r and ("ally_kill", 1, 5, 0, False) in r and ("ally_die", -1, 10, 0, False) in r
    r = sim.mental_rules({"mental": {"add": ["OnWinDuelAsParryingCountMultiply10AndPlus10PercentIfMpNotLessThan0WithEmphasis",
                                             "OnWinDuelLessMpTarget8"]}})
    assert ("win", 1, 10, 10, True) in r and ("win_less", 1, 8, 0, False) in r
    assert sim.mental_rules({})[0] == ("win", 1, 10, 20, False)   # 데이터가 없으면 기본 규칙


def test_vital_items_self_hp():
    assert sim.vital_items("[적중시] 입힌 피해량의 30%만큼 체력 회복 (최대 10 회복)") == [("steal", (30, 10))]
    assert sim.vital_items("[사용시] 최대 체력의 10%만큼 체력 회복") == [("heal_pct", 10)]
    assert sim.vital_items("[사용시] 체력 5 소모") == [("cost", 5)]
    assert sim.vital_items("아군 1명의 체력 10 회복") == []          # 아군 몫은 ally_items
    assert sim.vital_items("자신의 체력이 최대 체력의 3%만큼 감소할 때마다 [맥동] 횟수 1 얻음") == []   # 발동 조건이지 소모가 아님


def test_ally_items():
    assert sim.ally_items("정신력이 가장 낮은 아군 1명의 정신력 10 회복") == [("SP", 10, 1, False)]
    assert sim.ally_items("자신을 제외한 모든 아군의 체력 5 회복") == [("HP", 5, 5, False)]
    assert sim.ally_items("적 처치 시 아군 1명의 체력 15 회복") == []


def test_always_phases_and_amplifier():
    ph = lambda l: next((p for rx, p in sim.ALWAYS_PH if rx.search(l)), None)
    assert ph("흐트러짐 상태가 되면, [보호] 4를 얻고") == "흐트러짐"
    assert ph("이번 전투에서 체력이 0이 되는 피해를 받았을 때, 해당 피해를 받지 않고") == "버팀"
    assert ph("[진동 폭발] 발생 시, [꽃잎] 2 얻음") == "진동 폭발"
    assert ph("적이 [침잠] 피해를 받으면 [꽃잎] 1 얻음") == "침잠 발동"
    assert ph("전투 시작 자신의 체력 5 회복") == "전투 시작" and ph("전투 시작 시 [X] 1 얻음") is None
    assert ph("이 캐릭터가 전투에 등장할 때, [탄환] 1 얻음") == "등장"
    assert sim.HP_STEP.search("자신의 체력이 최대 체력의 1.5%만큼 감소할 때마다 [못] 1 얻음").group(1) == "1.5"
    m = sim.GIVE_AMP_RE.search("[찢긴 색채 [루주]], [찢긴 색채 [블뢰]], [과감한 터치] 부여량 +1")
    assert m.group(2) == "1" and "[과감한 터치]" in m.group(1)
    assert sim.GIVE_AMP_RE.search("스킬로 부여하는 [파열] 부여 값 +1").group(2) == "1"


def test_survival_passives():
    assert sim.BURN_SAFE.search("[화상] 피해로 흐트러짐 상태가 되거나 체력이 1 미만으로 감소하지 않음.")
    assert sim.DEATH_SAVE.search("이번 전투에서 체력이 0이 되는 피해를 받았을 때, 해당 피해를 받지 않고")
    assert not sim.DEATH_SAVE.search("- 자신을 제외한 르루주 소속 아군 인격이 체력이 0이 되는 피해를 받았을 때")
