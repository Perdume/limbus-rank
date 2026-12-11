"""2026-12-11 Gemini v6 수정본 대조로 찾은 뫼르소 인격 오독 (공통 규칙 6개 + 카포IIII 스크립트)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import sim  # noqa: E402

DEFS = sim.load_defs()
IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}


def _comp(i):
    return sim.compile_identity(IDS[i], DEFS)


def test_bare_use_skips_sanity_cost():
    # "정신력 6 소모하여" 는 앞 [자원]의 소모가 아니라 정신력 비용
    line = "[사용전] 자신의 [포자탄[기본]]이 2 이하면, 정신력 6 소모하여 [포자탄[기본]] 3 얻음"
    assert sim.bare_use(line) == line
    assert sim.bare_use("[출혈 표식]을 가지고 있으면, 6 소모하여 코인 위력 +1") != "[출혈 표식]을 가지고 있으면, 6 소모하여 코인 위력 +1"
    comp, *_ = _comp(10514)
    evs = comp[1051403]["events"]
    assert not any(e["op"] == "use" and e["res"] == "포자탄[기본]" and e["coin"] is None for e in evs)
    assert any(e["op"] == "sp" and e["n"] == -6 for e in evs)


def test_negated_give_line_is_not_a_give():
    # 10512 '삽시호': "탄환이 없어도 공격을 취소하지 않는 대신 해당 코인의 적중 시 [화상] 부여 … 효과가 발동하지 않음"
    _, pev, *_ = _comp(10512)
    assert not any(e["op"] == "give" and e["res"] == "Combustion" for e in pev)


def test_sub_line_under_ally_header_is_skipped():
    # 오베르튜레 "본인을 제외한 아군 …명에게 [경혈 갑주] 2 부여 / - 색욕 공명이면, [경혈 갑주] 1 추가 부여": 둘 다 아군 몫
    comp, *_ = _comp(10513)
    assert not any(e["res"] == "경혈 갑주" and e["who"] == "tg" for e in comp[1051305]["events"])
    # 자신이 받는 '[사용시] 자신과 아군 …명에게 [경혈 갑주] 1 부여' 는 남는다
    assert any(e["res"] == "경혈 갑주" and e["who"] == "me" and e["op"] == "give" for e in comp[1051303]["events"])


def test_self_excluded_give_is_not_on_target():
    comp, pev, *_ = _comp(10508)
    assert not any("본국검" in e["res"] for C in comp.values() for e in C["events"])
    assert not any("본국검" in e["res"] for e in pev)
    # "자신과 자신을 제외한 … 아군 1명에게" 는 자신도 받는다 (10315)
    comp, *_ = _comp(10315)
    assert any(e["res"] == "공격 레벨 증가" and e["who"] == "me" for e in comp[1031503]["events"])


def test_other_identity_trigger_is_half():
    _, pev, *_ = _comp(10515)
    e = next(e for e in pev if e["res"] == "결점 보완")
    assert e.get("half")


def test_expr_give_keeps_fixed_data_give():
    # 10511 S1 2코인 "[파열] 1 부여 / 자신이 대상보다 빠르면 속도 차이만큼 [파열] 부여 (최대 3)": 고정 1 은 데이터 부여로 남는다
    comp, *_ = _comp(10511)
    C = comp[1051101]
    assert (1, "tg", "Burst") in C["gained"] and (1, "tg", "Burst") in C["xgained"]
    b = next(b for b in IDS[10511]["skills"][0]["buffs"] if b["when"] == "coin2" and b["potency"] == 1)
    assert sim.PLAIN_GIVE.fullmatch(b["script"])
    # 계산식 자체인 데이터 부여(PerBuffStack 등)는 여전히 막는다
    assert not sim.PLAIN_GIVE.fullmatch("GiveBuffOnUsePerBuffStack_Laceration3_Limit10")
    assert not sim.PLAIN_GIVE.fullmatch("GiveBuffOnSucceedAttackDevideByTurnWithLimit4_Vibration2")


def test_10512_ammo_repeats_tremor_burst():
    comp, *_ = _comp(10512)
    for sid, coin, ammo in ((1051203, 2, "호표탄"), (1051205, 4, "맹호표탄")):
        tb = [e for e in comp[sid]["events"] if e["op"] == "tburst" and e["coin"] == coin]
        assert [e["n"] for e in tb] == [1, 2]
        assert tb[1]["spec"]["gates"][0][0] == [("used", ammo, False)]
