"""거울 던전 기프트 효과 (pipeline/giftfx.py): 위력 몫, 정적 배율, 부여 가로채기."""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import sim  # noqa: E402


def ident(coins=3, op="ADD", atk="참격", sin="분노", assoc=("림버스 컴퍼니",), desc=""):
    sk = {"id": 1, "slot": "S1", "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": 3, "atk_type_kr": atk, "sin_kr": sin,
          "coins": [{"op": op, "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)], "buffs": [], "keywords_kr": [], "desc_kr": desc}
    return {"id": 1, "title_kr": "시험", "sinner_kr": "이상", "skills": [sk], "extra_skills": [], "passives": [], "associations_kr": list(assoc)}


def test_power_per_coin_and_sub_coins():
    x = ident(coins=3)
    g = GF.GiftRun(x, [(9256, 0), (9257, 0)], collections.Counter())
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    m = g.mods(x["skills"][0], 0, {})
    assert m["coin"] == 2 * (8 // 3) and m["final"] == 0
    y = ident(coins=3, op="SUB")
    g2 = GF.GiftRun(y, [(9256, 0)], collections.Counter())
    g2.begin(sim.Unit({}), sim.Unit({}, is_tg=True), random.Random(0))
    m2 = g2.mods(y["skills"][0], 0, {})
    assert m2["coin"] == 0 and m2["final"] == 8 // 3   # 빼기 코인은 최종 위력


def test_static_multiplier_is_additive():
    x = ident()
    g = GF.GiftRun(x, [(9083, 0), (9070, 2)], collections.Counter())
    # 달의 기억: 물리·속성 취약 +0.5 +0.5, 명경지수 ++: 치명타 2.5배 -> 몫 1.5. 더하기라 1 + 1 + 1.5
    assert g.static(x["skills"][0], False) == 2.0
    assert abs(g.static(x["skills"][0], True) - 3.5) < 1e-9


def test_bleed_amplifier_and_team_reps():
    x = ident()
    g = GF.GiftRun(x, [(9042, 2), (9048, 1)], collections.Counter())
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    tg.add("Laceration", 4, 2)    # 철조망 ++: 위력 2.5배 -> 10, 커터 나이프 +: 위력 2, 횟수 1
    assert tg.st["Laceration"] == [12, 3]
    g.src, g.apps = "team", 3     # 팀원 3명이 한 번씩
    tg.add("Laceration", 2, 0)
    g.src, g.apps = None, 1
    assert tg.st["Laceration"] == [12 + 5 + 6, 6]


def test_team_threshold_gifts_need_five():
    x = ident()
    on = GF.GiftRun(x, [(9731, 0)], collections.Counter({"진동부여": 5}))
    off = GF.GiftRun(x, [(9731, 0)], collections.Counter({"진동부여": 4}))
    assert on.on[9731] and not off.on[9731]
    assoc = GF.GiftRun(x, [(9719, 0)], collections.Counter(), team_assoc={"검계": 3})
    assert assoc.on[9719]


# ── 장부 2 (giftreg.py), 2026-12-04 "아직 전체를 조사한건 아닐텐데" ──
def test_every_current_gift_is_effect_or_skip():
    import json
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "gifts.json")
    if not os.path.exists(p):
        return
    cur = [g["id"] for g in json.load(open(p, encoding="utf-8"))["gifts"] if g["current"]]
    assert GF.coverage(cur) == []
    assert not (GF.COVERED & set(GF.SKIP))


def test_registry_hooks_run_in_sim():
    """장부의 모든 기프트를 ++ 로 한꺼번에 들고 시뮬이 끝까지 돈다 (훅 이름·인자 확인)."""
    import json
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "identities.json")
    if not os.path.exists(p):
        return
    xs = json.load(open(p, encoding="utf-8"))
    allg = sorted(GF.COVERED)
    for x in (xs[0], xs[len(xs) // 2]):
        _all_in_once(x, allg)


def _all_in_once(x, allg):
    T = collections.Counter({k: 7 for k in ("출혈부여", "화상부여", "진동부여", "파열부여", "침잠부여", "충전획득", "호흡획득", "혈찬소모", "해결사")})
    for slot in (1, 7):
        g = GF.GiftRun(x, [(i, 2) for i in allg], T, slot=slot, team_assoc={"림버스 컴퍼니": 7}, info={"fixer_last": True})
        r = sim.run_identity(x, {}, "boss", {}, seed=1, trials=3, gifts=g)
        assert r and r["sim_total"] > 0


def test_bleed_amplifier_counts_bleeds():
    x = ident()
    g = GF.GiftRun(x, [], collections.Counter())
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    g.bleed_m = 0.2
    tg.add("Laceration", 10, 3)
    assert abs(g.bleed_once() - 12.0) < 1e-9 and g.t["bleeds"] == 1 and tg.st["Laceration"] == [10, 2]


def test_shared_state_keys_are_per_gift():
    """두 기프트가 같은 장부 함수를 쓰면 상태 키가 겹치지 않아야 한다 (침잠 횟수 회복은 기프트마다)."""
    x = ident()
    g = GF.GiftRun(x, [(9096, 2), (9174, 2)], collections.Counter({"침잠부여": 5}))
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    g.turn_start(0)
    tg.add("Sinking", 10, 6)
    tg.tick("Sinking", 1)
    assert g.t[("sk_used", 9096)] == 1 and g.t[("sk_used", 9174)] == 1


# ── 대상 상태는 팀 7명이 같이 소모 (2026-12-04 사용자 "상태가 99가 되어도 그 대미지는 주된 대미지가 아니야") ──
def _shared_run(T, sup):
    x = ident()
    g = GF.GiftRun(x, [], collections.Counter(T))
    g.sup = sup
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    g.turn_start(0)
    tg.add("Burst", 6, 3)
    tg.add("Sinking", 4, 3)
    g.skill_use(x["skills"][0])
    g.turn_end(0)
    return tg


def test_gift_status_is_consumed_by_teammates():
    """거는 팀원이 없으면 팀원 6명 x 적중 2.3 코인이 대상 [파열]·[침잠] 횟수를 줄인다: 기프트가 건 횟수 3 은 한 턴에 사라진다."""
    tg = _shared_run({}, set())
    assert "Burst" not in tg.st and "Sinking" not in tg.st


def test_applier_teammates_are_already_in_net_supply():
    """팀 공급이 시뮬에 들어 있고 팀원 6명 모두 그 상태를 걸면, 그 소모는 순공급에 들어 있어 더 줄이지 않는다."""
    tg = _shared_run({"파열부여": 6, "침잠부여": 6}, {"Burst", "Sinking"})
    assert tg.st["Burst"] == [6, 3] and tg.st["Sinking"] == [4, 3]


def _virtue(slot, own, info=None):
    """절차탁마 (9825): 편성 6번이 파열 스킬로 합 승리 -> 다음 턴 공격 레벨. own = 기프트가 짚는 인격(가주 후보)인가."""
    import giftreg as GR
    x = ident(desc="[파열] 2 부여")
    x["skills"][0]["keywords_kr"] = ["파열"]
    x["id"] = 10812 if own else 1
    GR.owners(9825)
    GR.OWNERS[9825] = {10812}
    g = GF.GiftRun(x, [(9825, 2)], collections.Counter(), slot=slot, info=info)
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    g.turn_start(0)
    g.skill_use(x["skills"][0])
    g.after_clash(True, 2)
    g.turn_end(0)
    return me.next.get("공격 레벨 증가", [0, 0])[0], me.next.get("신속", [0, 0])[0], g.fired.get(9825, 0)


def test_hierarch_candidate_virtue_needs_slot_six():
    """2026-12-04 사용자 "가주 후보 … 6번에 있어야 특별 에고기프트를 받을텐데": 가주 후보 소속이면 자기 3 + 모든 아군 3, [신속] 1."""
    assert _virtue(6, own=False)[:2] == (3, 0)
    assert _virtue(6, own=True) == (6, 1, 1)
    assert _virtue(4, own=True) == (0, 0, 0)


def test_hierarch_virtue_reaches_teammates_by_rate():
    lvl, spd, _ = _virtue(3, own=False, info={"aura": {9825: 0.5}})
    assert abs(lvl - 1.5) < 1e-9 and abs(spd - 0.5) < 1e-9
