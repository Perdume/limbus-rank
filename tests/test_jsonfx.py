"""효과 JSON 층 (pipeline/jsonfx.py, 2026-12-11 시험): 변환 규칙과, 켰을 때 엔진이 그 줄을 JSON 에서 읽는지."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import jsonfx as JF  # noqa: E402
import sim  # noqa: E402


def test_norm_and_tag():
    assert JF.norm("[적중시] [침잠] 2 부여") == JF.norm("침잠 2 부여")
    assert JF.norm("- [크리티컬 적중 시] [찢긴 상처] 1 부여") == "찢긴상처1부여"
    assert JF.norm("[호흡] 2 얻음") == "호흡2얻음"   # 줄 머리 키워드는 시점 꼬리표가 아니다
    assert JF.tag_of("[크리티컬 적중 시] [찢긴 상처] 1 부여") == JF.trig("크리티컬 적중시")
    assert JF.tag_of("[찢긴 상처] 1 부여") == ""


def test_convert_fixed_and_condition():
    e = {"description": "대상의 [출혈]이 6 이상이면, 합 위력 +1",
         "condition": {"raw": "대상의 [출혈]이 6 이상", "subject": "target", "keyword": "출혈", "operator": ">=", "value": 6, "unit": "flat"},
         "power_modifiers": [{"mode": "fixed", "stat": "합 위력", "direction": "increase", "value": 1, "unit": "flat", "receiver": {"side": "self"}}]}
    items, cond, why = JF.convert(e)
    assert why is None and items == [{"k": "mod", "mod": "clash", "v": 1.0}]
    assert cond == {"who": "tg", "kw": "출혈", "cnt": False, "op": "ge", "n": 6.0}
    e2 = {"description": "침잠 2 부여", "status_actions": [{"action": "부여", "keyword": "침잠", "stat": "위력", "receiver": {"side": "enemy"}, "value": 2}]}
    assert JF.convert(e2)[0] == [{"k": "st", "op": "give", "who": "tg", "kw": "침잠", "n": 2, "cnt": False}]


def test_convert_scaling_and_used():
    e = {"description": "- 소모한 [진동] 횟수 4당 코인 위력 +1 (최대 5)",
         "power_modifiers": [{"mode": "scaling", "stat": "코인 위력", "direction": "increase", "value": 1, "unit": "flat", "per": 4,
                              "per_clause": "소모한 [진동] 횟수 4당", "sources": [{"who": "self", "keyword": "진동", "stat": "횟수"}],
                              "max_value": 5, "max_unit": "flat", "receiver": {"side": "self"}}]}
    items, cond, why = JF.convert(e)
    assert why is None and items[0]["v"] == 5.0 and items[0]["step"] == 1.0 and items[0]["capped"]
    assert items[0]["per"] == {"n": 4.0, "src": [{"who": "used", "kw": "진동", "cnt": True}]}


def test_convert_rejects_unready():
    assert JF.convert({"description": "x", "unparsed_numbers": [3], "status_actions": []})[2] == "unparsed_numbers"
    assert JF.convert({"description": "x", "chance": 50, "status_actions": []})[2] == "chance"
    ally = {"description": "x", "status_actions": [{"action": "부여", "keyword": "신속", "receiver": {"side": "ally"}, "value": 2}]}
    assert JF.convert(ally)[2].startswith("receiver")
    use = {"description": "x", "status_actions": [{"action": "소모", "keyword": "충전", "receiver": {"side": "self"}, "value": 2}]}
    assert JF.convert(use)[2].startswith("action")


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("LIMBUS_EFFECT_SOURCE", raising=False)
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["assumptions"]
    assert cfg.get("effect_source", "text") == "text" and not JF.enabled()
    monkeypatch.setenv("LIMBUS_EFFECT_SOURCE", "json")
    assert JF.enabled()


def _ident(iid):
    p = os.path.join(ROOT, "data", "identities.json")
    if not os.path.exists(p) or not os.path.isdir(os.path.join(ROOT, "sources", "story-data", "kr")) or not os.path.exists(JF.PATH):
        return None
    return next((x for x in json.load(open(p, encoding="utf-8")) if x["id"] == iid), None)


def test_json_fills_missed_give(monkeypatch):
    """10709 패시브 "턴 종료 시 [충전]이 3 이상이면, 다음 턴에 [신속] 1, [합 위력 증가] 1 추가로 얻음": 엔진은 [신속] 을 놓쳤다."""
    i = _ident(10709)
    if not i:
        return
    defs = sim.load_defs()
    monkeypatch.setenv("LIMBUS_EFFECT_SOURCE", "text")
    pev = sim.compile_identity(i, defs)[1]
    line = lambda e: "[신속] 1, [합 위력 증가] 1 추가로 얻음" in e["line"]
    assert {e["res"] for e in pev if line(e)} == {"합 위력 증가"}
    monkeypatch.setenv("LIMBUS_EFFECT_SOURCE", "json")
    pev = sim.compile_identity(i, defs)[1]
    got = [e for e in pev if line(e)]
    assert {e["res"] for e in got} == {"합 위력 증가", "신속"} and all(e.get("json") and e.get("spec") for e in got)
    assert all(e["ph"] == "턴 종료" for e in got)   # 시점은 엔진이 원문에서 읽은 것


def test_json_fills_missed_condition_only_when_engine_has_none(monkeypatch):
    i = _ident(10509)
    if not i:
        return
    monkeypatch.setenv("LIMBUS_EFFECT_SOURCE", "json")
    pr = next(iter(sim.compile_identity(i, sim.load_defs())[0].values()))["prules"]
    r = next(r for r in pr if "[파열]이 있는 대상과 합 진행 시" in r["line"])
    assert r.get("json") and r["spec"]["gates"][0][0] == [("tg", "Burst", False)]


def test_json_same_as_engine_on_scaling(monkeypatch):
    """'대상의 [화상]과 [진동]의 합 4당, 최종 위력 +1 (최대 3)' 은 JSON 수정본(출처 주어 잇기)과 엔진이 같다."""
    i = _ident(10216)
    if not i:
        return
    defs = sim.load_defs()
    monkeypatch.setenv("LIMBUS_EFFECT_SOURCE", "text")
    a = sim.compile_identity(i, defs)[0][1021601]["rules"]
    monkeypatch.setenv("LIMBUS_EFFECT_SOURCE", "json")
    b = sim.compile_identity(i, defs)[0][1021601]["rules"]
    ra = next(r for r in a if "합 4당" in r["line"])
    rb = next(r for r in b if "합 4당" in r["line"])
    assert rb.get("json") and rb["mod"]["final"] == ra["mod"]["final"] == 3.0
    assert sorted(rb["spec"]["per"][0]) == sorted(ra["spec"]["per"][0]) and rb["spec"]["per"][3] == ra["spec"]["per"][3]
    tg = sim.Unit({})
    tg.add("Combustion", 5)
    tg.add("Vibration", 4)
    assert sim.frac(rb, sim.Unit({}), tg) == sim.frac(ra, sim.Unit({}), tg)
