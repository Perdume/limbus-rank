"""2026-12-11 오티스 인격 Gemini v6 대조에서 나온 오독 고침 (sim.py·conds.py 일반 규칙 + m11103·m11110)."""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import conds as CD  # noqa: E402
import sim  # noqa: E402
from mech import Ctx, get  # noqa: E402

IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}
DEFS = sim.load_defs()
_C = {}


def comp(iid):
    if iid not in _C:
        _C[iid] = sim.compile_identity(IDS[iid], DEFS)
    return _C[iid]


def evs(iid, sid, coin="any"):
    return [e for e in comp(iid)[0][sid]["events"] if coin == "any" or e["coin"] == coin]


def test_stat_split_text_count_with_data_potency():
    # 11105 S3 C1: 데이터 "[진동] 4 부여"(위력)가 있어도 설명문 "[진동] 횟수 3 증가"(횟수)는 따로 읽는다
    e = [e for e in evs(11105, 1110503, 0) if e["op"] == "give" and e["res"] == "Vibration"]
    assert len(e) == 1 and e[0]["cnt"] and e[0]["n"] == 3 and e[0]["who"] == "tg"
    assert e[0]["spec"]["gates"][0][0] == [("used", "Vibration", True)]   # "스킬 사용 시 [진동] 횟수를 소모했으면"
    gs = comp(11105)[0][1110503]["gained_st"]
    assert (0, "tg", "Vibration", True) in gs and (0, "tg", "Vibration", False) not in gs   # 데이터 위력 4 는 그대로 준다


def test_consumed_count_condition_forms():
    P = CD.Parser(["충전", "진동"], [])
    sp = P.parse("[적중시] 스킬 사용 시 [진동] 횟수를 소모했으면, [진동] 횟수 3 증가")
    assert sp["gates"][0][0] == [("used", "Vibration", True)] and sp["gates"][0][3] == 1.0
    sp = P.parse("[공격 시작 전] [충전] 횟수를 15 소모했다면, [파열] 횟수 3 증가")
    assert sp["gates"][0][0] == [("used", "Charge", True)] and sp["gates"][0][3] == 15.0


def test_combo_header_sublines_need_partner():
    # 11116: "[연] : 새벽 사무소 대표 그레고르" 아래 "- 피해량 +30%" 등은 그 인격이 있어야. 시뮬은 혼자라 뺀다
    sk = comp(11116)[0]
    for sid in (1111603, 1111605, 1111606, 1111608):
        assert not [r for r in sk[sid]["rules"] if r["line"].lstrip().startswith("-")], sid
    assert not [e for e in sk[1111603]["events"] if e["res"] == "새벽의 유대"]
    assert sim.COMBO_SCRIPT.match("ComboGiveBuff1111603_11216").group(1) == "11216"
    assert not sim.COMBO_HDR.match("[연] : 쐐기 사무소 해결사 싱클레어의 스킬과 공명 시 아래 효과 발동 (턴당 1회)")   # 짝 인격 꼴은 따로


def test_target_and_self_count_up():
    # 11113 S2 C2 "대상과 자신의 [진동] 횟수 2 증가": 자신과 대상 둘 다
    e = [(e["op"], e["who"]) for e in evs(11113, 1111302, 1) if e["res"] == "Vibration" and e["cnt"] and e["n"] == 2]
    assert ("gain", "me") in e and ("give", "tg") in e


def test_clash_count_amount():
    # 11106 S3 "[합 승리시] 합 횟수만큼 [호흡]을 얻음 (최대 10)"
    assert sim.amount_refs("[합 승리시] 합 횟수만큼 [호흡]을 얻음 (최대 10)") == "[합 승리시] (합 횟수)만큼 [호흡]을 얻음 (최대 10)"
    e = [e for e in evs(11106, 1110603) if e["op"] == "expr"]
    assert len(e) == 1 and e[0]["res"] == "Breath" and e[0]["cap"] == 10 and e[0]["req"] == "win"
    me = sim.Unit({}, set())
    me.state["합 횟수"] = 4
    assert e[0]["P"].expr_value(e[0]["expr"], me, me, {}) == 4


def test_target_sanity_relative_clause():
    # 11108 "정신력이 0 미만인 대상과 합 진행 시": 대상의 정신력 (시뮬이 세지 않아 해석 못 함)
    P = CD.Parser([], [])
    assert P.parse("정신력이 0 미만인 대상과 합 진행 시 합 위력 +1") is False
    assert P.parse("자신의 정신력이 0 미만이면, 합 위력 +1")["gates"]


def test_charge_field_m11110():
    M = get(11110)
    cx = Ctx(sim.Unit({}), sim.Unit({}, is_tg=True), random.Random(1))
    cx.hpmax, cx.me.hp = 100.0, 100.0
    M.setup(cx)
    M.turn_start(cx)
    s2 = next(s for s in IDS[11110]["skills"] if s["id"] == 1111002)
    assert not [l for l in M.TEXT(json.loads(json.dumps(IDS[11110])))["skills"][1]["desc_kr"].split("\n") if "충전 역장" in l]
    cx.me.add("Charge", 3, 5)
    M.skill_use(cx, s2)   # 횟수 5: 소모 못 함
    assert not cx.me.get("충전 역장")
    cx.me.add("Charge", 0, 3)
    M.skill_use(cx, s2)   # 횟수 8: 역장 min(8, 3 + 2) = 5, 보호막 25
    assert cx.me.get("충전 역장") == 5 and cx.me.get("보호막") == 25
    cnt = cx.me.get("Charge", True)
    M.turn_end(cx)
    assert cx.me.get("Charge", True) == cnt + 5 and not cx.me.get("충전 역장")


def test_morale_boost_self_share_m11103():
    i = json.loads(json.dumps(IDS[11103]))
    get(11103).TEXT(i)
    assert i["passives"][0]["desc_kr"] == "턴 종료 시 다음 턴에 [신속] 2 얻음"
