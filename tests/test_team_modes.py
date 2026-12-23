"""소속 아군 가정 두 기준 (쓸만한 아군·혼자, 2026-12-12) 이 다른 계산과 어긋나지 않는지 (2026-12-23, 시험 계산과 합치면서)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import build  # noqa: E402
import craft_sync  # noqa: E402
import giftval  # noqa: E402
import score  # noqa: E402
import sim  # noqa: E402
import team  # noqa: E402


@pytest.fixture
def roster(monkeypatch):
    """수감자 다섯의 작은 명단. 나 = 1 (흑수 - 묘), 2·3·4 는 흑수, 5 는 약지. 종합 A 이상은 2(S)와 3(A)."""
    ids = [{"id": i, "sinner_id": i, "associations_kr": a} for i, a in
           ((1, ["흑수 - 묘"]), (2, ["흑수 - 유"]), (3, ["흑수 - 사"]), (4, ["흑수 - 묘"]), (5, ["약지"]))]
    monkeypatch.setattr(team, "_C", {"ids": ids, "sinner": {i["id"]: i["sinner_id"] for i in ids}, "good": {2, 3, 5}})

    def use(mode):
        monkeypatch.setenv("LIMBUS_TEAM", mode)
        return team
    return use


def test_usable_counts_only_strong_allies_of_the_group(roster):
    t = roster("usable")
    assert (t.have(1, "흑수"), t.allies(1, "흑수", 5), t.assoc_n("흑수", 1, 4)) == (2, 2, 3)   # 2·3 만, 자신을 더하면 3명
    assert t.allies(1, "흑수", 1) == 1            # 규칙의 상한은 넘지 않는다
    assert t.keep(2) and not t.keep(4) and t.suffix() == ""


def test_solo_has_no_allies_and_its_own_files(roster):
    t = roster("solo")
    assert (t.have(1, "흑수"), t.allies(1, "흑수", 5), t.assoc_n("흑수", 1, 4)) == (0, 0, 1)
    assert not t.keep(2) and t.suffix() == "_solo"


def test_full_is_the_old_assumption(roster):
    t = roster("full")
    assert (t.have(1, "흑수"), t.allies(1, "흑수", 5)) == (3, 5) and t.keep(4)


def test_group_limited_damage_counts_the_allies_of_the_basis(roster, monkeypatch):
    """"흑수 소속에게 받는 피해량 +10%" 를 걸어 두면 팀에 보태는 몫도 그 기준의 흑수 아군 수 / 팀원 5명 만큼만 (혼자 기준이면 0)."""
    monkeypatch.setitem(sim.ASSOC_N, "흑수", 4)
    fx = {"표식": [dict.fromkeys(("who", "mul", "step", "cap", "sin", "atk"), None) | {"kind": "dmg", "v": 0.1, "assoc": "흑수"}]}
    tg = sim.Unit({}, is_tg=True)
    tg.st["표식"] = [1, 1]
    got = {}
    for mode in ("usable", "solo", "full"):
        roster(mode)
        got[mode] = round(sim.team_taken(tg, fx, {}, me=1), 4)
    assert got == {"usable": 0.04, "solo": 0.0, "full": 0.06}


def test_missing_group_costs_the_formula_share_of_support():
    """소속 의존 줄이 지원 기준에 보탠 몫: 덱 바탕은 지원이 계산식뿐이라 전부, 인격 점수는 시뮬이 w 만큼 섞이므로 계산식 비중만."""
    assert score.support_loss(2.0, 0.5) == 0.5
    assert round(score.support_loss(2.0, 0.5, 0.4), 6) == 0.3 == round(score.support_points(2.0, 1.1, 0.4) - score.support_points(1.5, 1.1, 0.4), 6)
    assert score.support_loss(0.3, 0.5) == 0.3    # 받은 것보다 많이 빼지 않는다
    assert score.support_loss(-0.2, 0.5) == 0     # 원래 0점이면 뺄 것도 없다


def test_sync_stage_scores_carry_the_ally_discount():
    """도상구축 단계 점수의 종합에도 소속 아군 할인(team_adj)이 들어가고, 덱 바탕(solo)에는 안 들어간다 (덱은 실제 편성으로 따로 던다)."""
    parts = {k: 0 for p in craft_sync.PARTS.values() for k in p}
    parts.update({"st_" + k: 0 for k in craft_sync.KWS}, keywords="파열")
    rows = {0: dict(parts, team_adj=-0.25), 1: dict(parts, team_adj=0.0), 2: dict(parts)}
    sim_ = {i: {"sim_dmg": 1, "sim_kwv": 1, "sim_clash": 1, "sim_clash_strong": 1} for i in rows}
    cfg = {"presets": {"holistic": {"weights": {"c_support": 1.0}}}, "assumptions": {}}
    out = craft_sync.Scale(cfg).run(rows, sim_, fit=True)
    assert [round(out[i]["holistic"] - out[i]["solo"], 6) for i in rows] == [-0.25, 0.0, 0.0]


def test_counted_resource_must_be_spent_by_the_same_skill():
    """'소모한 [X] 1당 피해량 +11%' 는 그 스킬이 [X] 를 소모할 때만 조건 충족 최대치에 넣는다."""
    line = "소모한 [화살 - 시] 1당 피해량 +11% (최대 44%)"
    assert build.own_spend_only([line, "피해량 +10%"]) == ["피해량 +10%"]
    assert build.own_spend_only(["[충전] 횟수를 전부 소모하고, 소모한 [충전] 7당 피해량 +10%"]) == ["[충전] 횟수를 전부 소모하고, 소모한 [충전] 7당 피해량 +10%"]
    assert build.own_spend_only([line], ["[적중시] [화살 - 시] 1 소모"]) == [line]


def test_side_keyword_is_not_a_deck_keyword(monkeypatch):
    """S3 한 장(6장 중 1장)에만 붙은 계열은 곁다리, 가장 많이 붙은 계열은 아무리 적어도 곁다리가 아니다."""
    monkeypatch.setattr(giftval, "_SIDE", {})
    monkeypatch.setattr(giftval, "ident_attr", lambda x: {a: 1 for s in x["skills"] for a in s["attrs"]})

    def one(n, *per_skill):
        return {"id": n, "skills": [{"slot": f"S{k}", "skill_type": "SKILL", "def_type": "ATTACK", "attrs": a} for k, a in enumerate(per_skill, 1)]}
    assert giftval.side_fams(one(1, ("호흡획득",), ("호흡획득",), ("진동부여", "파열부여"))) == {"진동", "파열"}
    assert giftval.side_fams(one(2, (), (), ("진동부여",))) == set()
    assert giftval.side_fams(one(3, ("출혈부여",), ("화상부여",), ("출혈부여",))) == {"화상"}
