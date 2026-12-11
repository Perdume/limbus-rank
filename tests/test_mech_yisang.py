"""2026-12-11 이상 인격 Gemini v6 대조로 고친 것: 소모 조건, '(식)만큼 다음 턴에', mech/m101xx.py TEXT·훅."""
import copy
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import conds  # noqa: E402
import sim  # noqa: E402
from mech import Ctx, get  # noqa: E402

IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}
DEFS = sim.load_defs()


def ctx(seed=1):
    cx = Ctx(sim.Unit({}), sim.Unit({}, is_tg=True), random.Random(seed))
    cx.hpmax, cx.me.hp = 100.0, 100.0
    return cx


def comp(iid):
    return sim.compile_identity(copy.deepcopy(IDS[iid]), DEFS)


def gate(text):
    return conds.Parser().parse(text)["gates"][0]


def test_consumed_count_conditions():
    assert gate("[적중시] 스킬 사용시 [충전] 횟수를 15 소모하였으면, [차원 균열] 2 부여")[1:4] == ("sum", "ge", 15.0)
    assert gate("[공격 시작 전] [충전] 횟수를 15 소모했다면, 파열 횟수 3 증가")[0] == [("used", "Charge", True)]
    assert gate("스킬 사용 시 [진동] 횟수를 소모했으면, [진동 폭발]")[1:4] == ("sum", "ge", 1.0)
    assert gate("스킬 사용시 [진동] 횟수를 10 이상 소모했다면, [진동 폭발]")[1:4] == ("sum", "ge", 10.0)
    assert gate("이 코인 효과로 [작열 추진탄]을 소모하였다면, 피해량 +10%")[0] == [("used", "작열 추진탄", False)]


def test_consumed_condition_is_not_a_spend():
    sk = comp(10106)[0][1010603]
    uses = [e for e in sk["events"] if e["op"] == "use" and e["res"] == "Charge"]
    assert all("소모하였으면" not in e["line"] for e in uses)   # 조건 줄을 또 소모로 읽지 않음
    rift = [e for e in sk["events"] if e["op"] == "give" and e["res"] == "차원 균열"]
    assert rift and all(e["spec"] for e in rift)                # 소모 조건과 함께


def test_expr_next_turn():
    pev = comp(10116)[1]
    e = next(e for e in pev if e.get("res") == "신속" and "다음 턴에" in e["line"])
    assert e["op"] == "expr" and e["cap"] == 2 and "[충전] 위력/2" in e["expr"]


def test_rift_turn_end():
    M = get(10106)
    cx = ctx()
    cx.tg.add("차원 균열", 4)
    M.turn_end(cx)
    assert cx.tg.get("Burst", True) == 4 and not cx.tg.get("차원 균열")


def test_isang_lantern_targeting():
    sk = comp(10111)[0]
    r3 = next(r for r in sk[1011103]["rules"] if "타겟팅 스킬" in r["line"])
    assert r3["mod"]["base"] == 3 and r3["spec"]["per"]                          # 늘 +3 이 아니라 수에 비례
    r1 = next(r for r in sk[1011101]["rules"] if "타겟팅 스킬" in r["line"])
    assert r1["req"] == "lose" and r1["mod"]["final"] == 3
    M = get(10111)
    cx = ctx()
    M.setup(cx)
    M.turn_start(cx)
    assert cx.me.get("타겟팅 스킬") in (1, 2)
    s1 = next(s for s in IDS[10111]["skills"] if s["id"] == 1011101)
    M.skill_use(cx, s1)
    M.coin_hit(cx, s1, 0, True, False)          # 합을 안 한 일방 공격: 더하지 않음
    assert not cx.tg.get("Burst")
    cx.me.state["합 횟수"] = 3
    M.coin_hit(cx, s1, 0, True, False)          # 합 패배 뒤 파괴 불가 코인: [파열] 위력 +2
    assert cx.tg.get("Burst") == 2


def test_text_fixes():
    pev = comp(10110)[1]
    assert not any(e.get("res") == "나비" and "해당 코인에서 소모한" in e["line"] for e in pev)
    sk, pev = comp(10114)[:2]
    assert not any(e.get("res") == "공격 위력 증가" and e["who"] == "tg" and "이스마엘" in e["line"] for e in pev)
    sk, pev = comp(10115)[:2]
    assert not any(e["op"] == "gain" and e.get("res") == "카르마" for e in pev)
    dm = [r["mod"]["dmg"] for s in sk.values() for r in s["rules"] if r["line"].strip().startswith("- 피해량")]
    assert dm and max(dm) < 0.2                 # 무기 등장 75% 기댓값 (25% -> 18.75%)
