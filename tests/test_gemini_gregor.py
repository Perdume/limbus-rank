"""2026-12-11 Gemini v6 대조로 찾은 그레고르 인격 오독 (엔진 공통 4, 인격 1)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import conds as CD  # noqa: E402
import sim  # noqa: E402

IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}
DEFS = sim.load_defs()


def _rules(iid, sid):
    return sim.compile_identity(IDS[iid], DEFS)[0][sid]["rules"]


def test_enemy_body_is_target():
    # "적(본체)의 체력이 20% 이하면" 은 대상 체력 (전에는 주어 없음으로 보고 자신 체력으로 읽었다)
    P = CD.Parser(set(), set())
    sp = P.parse("- 적(본체)의 체력이 20% 이하면, 피해량 +120%")
    assert sp["gates"][0][0] == [("tg", "@체력%", False)]
    sp = P.parse("적(본체)의 잃은 체력 20%당, 코인 위력 +1 (최대 4)")
    assert sp["per"][0] == [("tg", "@잃은 체력%", False)]


def test_lost_hp_ratio_damage():
    assert sim.prop_norm("적(본체)의 잃은 체력 비율만큼 피해량 증가") == "대상의 잃은 체력 1%당 피해량 +1% (최대 100%)"
    assert sim.prop_norm("메인 타겟의 잃은 체력 비율만큼 피해량이 증가 (최대 100%)") == "대상의 잃은 체력 1%당 피해량 +1% (최대 100%)"
    # 밤의 송곳: 잃은 체력 비율 규칙이 생기고, '대신 피해량 +100%' 갈래는 그 규칙을 끈다 (전에는 [보호막] 줄을 껐다)
    rs = _rules(11213, 1121306)
    lost = [r for r in rs if r.get("spec") and r["spec"]["per"] and r["spec"]["per"][0] == [("tg", "@잃은 체력%", False)]]
    assert len(lost) == 1 and lost[0]["mod"]["dmg"] == 1.0
    assert lost[0]["unless"][0]["gates"][0][0] == [("tg", "@체력%", False)]
    shield = next(r for r in rs if "보호막" in r["line"])
    assert not shield.get("unless")
    # 메르체: 코인 위력 줄은 대상 잃은 체력, '대신' 갈래가 끄지 않는다
    rs = _rules(11213, 1121305)
    coin = next(r for r in rs if r["mod"]["coin"])
    assert coin["spec"]["per"][0] == [("tg", "@잃은 체력%", False)] and not coin.get("unless")


def test_alt_with_gate_and_per_replaces_base():
    # "- 자신에게 [사완]이 있으면, 대신 … 합 5 당 코인 위력 +1 (최대 6)": 앞 줄(8 당, 최대 4)을 끄고 최대 6 그대로
    rs = [r for r in _rules(11212, 1121203) if r["mod"]["coin"]]
    base = next(r for r in rs if "8 당" in r["line"])
    alt = next(r for r in rs if "5 당" in r["line"])
    assert alt["mod"]["coin"] == 6.0
    assert base["unless"][0] == {"gates": alt["spec"]["gates"], "per": None}


def test_self_burn_cut():
    lines = [p_ for p in IDS[11216]["passives"] for p_ in p["desc_kr"].split("\n")]
    cuts = sim.burn_cuts(lines)
    assert sorted(cuts, key=str) == sorted([(None, 0.5), (50.0, 0.75)], key=str)
    assert sim.burn_taken(9, cuts, 80) == 4 and sim.burn_taken(9, cuts, 40) == 2
    assert sim.burn_taken(9, sim.burn_cuts(["[화상] 1 부여"]), 40) == 9


def test_11215_exoshell_data_buff_dropped():
    # S3 '[고전압 외피]를 [충전]만큼 얻음' 은 m11215 skill_use 가 낸다: 데이터 부여(절반 확률 1)를 또 주지 않는다
    t = sim.text_ident(IDS[11215])
    assert not any(b["keyword"] == "HighVoltageExoshell" for s in t["skills"] for b in s["buffs"])
    assert any(b["keyword"] == "HighVoltageExoshell" for s in IDS[11215]["skills"] for b in s["buffs"])   # 원본은 그대로
