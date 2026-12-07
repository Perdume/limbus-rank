"""파열 기프트 (2026-12-07 파열 기프트 점검 뒤 고친 것): 암약 소속 조건, 팀원이 건 [주살【신속】], 공급 쪽 빠진 줄, 파탄 판정, 거울 속의 꽃 인원."""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import giftreg as GR  # noqa: E402
import giftval as GV  # noqa: E402
import sim  # noqa: E402

T5 = {"파열부여": 5, "파열": 5}


def skill(sid, sl, at="참격", burst=True, op="ADD", coins=2):
    return {"id": sid, "slot": sl, "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": at, "sin_kr": "탐식",
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins,
            "coins": [{"op": op, "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [{"keyword": "Burst", "side": "enemy", "script": "", "when": "hit"}] if burst else [],
            "keywords": ["Burst"] if burst else [], "keywords_kr": ["파열"] if burst else [], "desc_kr": ""}


def ident(assoc=("W사",)):
    sks = [skill(1, "S1"), skill(2, "S2", at="관통"), skill(3, "S3", burst=False)]
    return {"id": 1, "title_kr": "시험", "sinner_kr": "이상", "skills": sks, "extra_skills": [], "passives": [], "associations_kr": list(assoc)}


def run(x, bundle, T=None, ta=None, seed=0):
    g = GF.GiftRun(x, bundle, collections.Counter(T or T5), slot=3, team_assoc=ta or {})
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(seed))
    return g, me, tg


def use(g, s, turn=0):
    g.skill_use(s)
    return g.mods(s, turn, {})


def test_amyak_reaches_non_myo():
    """암약: "빠르면 스킬로 거는 [파열] +(속도 차/3)", "빠르거나 일방 공격이면 참격 피해량 +10% x (속도 차/3)" 은 소속 조건이 없다."""
    x = ident()
    g, me, tg = run(x, [(9272, 2)])
    assert g.H.get("add") and g.H.get("mods")
    g.turn_start(0)
    me.state["속도"], tg.state["속도"] = 9, 3
    o = use(g, x["skills"][0])
    assert abs(o["dmg"] - 0.2) < 1e-9
    tg.add("Burst", 3, 1)
    assert tg.get("Burst") == 5 and tg.get("Burst", True) == 3
    # 흑수 - 묘가 아니면 속도 최솟값·턴 종료 [신속] 2 는 없다
    assert not me.next.get("신속")


def test_amyak_myo_lines_stay():
    x = ident(("흑수 - 묘", "H사"))
    g, me, tg = run(x, [(9272, 2)], ta={"흑수 - 묘": 1})
    me.state["속도"] = 4
    g.turn_start(0)
    assert me.state["속도"] == 10 and me.next.get("신속", [0])[0] == 2


def test_heuksu_myo_ring_only_myo():
    """흑수환 - 묘 는 속도 최솟값(흑수 - 묘)과 [각력【묘】] 뿐이라 다른 인격에는 효과가 없다."""
    g, _, _ = run(ident(), [(9271, 2)])
    assert not any(g.H.values())


def _yijeon(x, ta, p):
    old = GR.P_JS_TEAM
    GR.P_JS_TEAM = p
    try:
        g, me, tg = run(x, [(9793, 2)], ta=ta)
        g.turn_start(0)
        g.skill_use(x["skills"][0])
        tg.st["Burst"] = [20, 3]   # 팀원 횟수 감소(SHARED) 뒤에
        return g.mods(x["skills"][0], 0, {})
    finally:
        GR.P_JS_TEAM = old


def test_yijeon_sees_teammate_jusal():
    """이전칠자: 팀원(흑수 - 묘)이 건 [주살【신속】]이 대상에 있으면 합 위력 대신 코인 위력 +(파열/10)."""
    x = ident()
    o = _yijeon(x, {"흑수 - 묘": 1}, 1.0)
    assert o["coin"] == 2 and o["clash"] == 0
    o = _yijeon(x, {}, 1.0)   # 흑수 - 묘 팀원이 없으면 그대로
    assert o["coin"] == 0 and o["clash"] == 1
    # 자기만 흑수 - 묘 이면 팀원 몫은 없다 (자기가 건 것은 대상 상태에 있음)
    o = _yijeon(ident(("흑수 - 묘",)), {"흑수 - 묘": 1}, 1.0)
    assert o["coin"] == 0 and o["clash"] == 1
    o = _yijeon(x, {"흑수 - 묘": 2}, 0.3)   # 확률은 기댓값으로 (난수를 쓰지 않음)
    assert abs(o["coin"] - 0.6) < 1e-9 and abs(o["clash"] - 0.7) < 1e-9


def test_ecstasy_count_bonus_per_battle():
    """황홀경: 대상 [파열] 횟수 3 미만이면 횟수 부여 +1 (전투 당 3회)."""
    x = ident()
    g, me, tg = run(x, [(9094, 2)])
    g.turn_start(0)
    g.skill_use(x["skills"][0])
    tg.add("Burst", 2, 1)
    assert tg.get("Burst", True) == 2
    tg.add("Burst", 0, 3)        # 횟수 2 (3 미만): +1
    assert tg.get("Burst", True) == 6
    tg.st["Burst"][1] = 1
    tg.add("Burst", 0, 1)        # 3회째
    tg.st["Burst"][1] = 1
    tg.add("Burst", 0, 1)        # 다 씀
    assert tg.get("Burst", True) == 2


def test_thorn_rope_count_bonus_when_one():
    x = ident()
    g, me, tg = run(x, [(9169, 2)])
    g.turn_start(0)
    g.skill_use(x["skills"][0])
    tg.st["Burst"] = [5, 1]
    tg.add("Burst", 0, 1)
    assert tg.get("Burst", True) == 3
    tg.add("Burst", 0, 1)        # 횟수 3: 없음
    assert tg.get("Burst", True) == 4


def test_thorn_boots_potency_becomes_count():
    """가시 전투화: 대상에 [파열]이 없으면 위력 부여가 횟수 부여로 (최대 4, 턴당 2회)."""
    x = ident()
    g, me, tg = run(x, [(9773, 2)])
    g.turn_start(0)
    g.skill_use(x["skills"][0])
    tg.add("Burst", 6, 0)
    assert tg.get("Burst") == 1 and tg.get("Burst", True) == 4
    tg.add("Burst", 6, 0)        # 이미 [파열]이 있음: 그대로
    assert tg.get("Burst") == 7


def test_breast_team_supply_uses_turn_quota():
    """목이 뻑뻑 가슴살: 팀원 공급 (apps 명) 도 한 번마다 턴당 3회에서 쓴다."""
    x = ident()
    g, me, tg = run(x, [(9702, 0)])
    g.turn_start(0)
    g.src, g.apps = "team", 2
    tg.add("Burst", 1, 1)
    assert tg.get("Burst", True) == 1 + 6
    tg.add("Burst", 1, 1)        # 턴당 3회 중 1회 남음
    assert tg.get("Burst", True) == 1 + 6 + 1 + 3


def test_ruin_check_before_apply():
    """파탄: "대상의 [파열] 위력이 15 미만이면 [파열] 위력 부여 시 추가 2" 는 거는 때 위력으로, 위력 부여일 때만."""
    x = ident()
    g, me, tg = run(x, [(9171, 2)])
    g.turn_start(0)
    g.skill_use(x["skills"][0])
    tg.st["Burst"] = [13, 2]
    tg.add("Burst", 3, 0)        # 13 -> 16 이지만 거는 때 13: +2 +2
    assert tg.get("Burst") == 13 + 3 + 4
    tg.st["Burst"] = [5, 2]
    tg.add("Burst", 0, 1)        # 횟수만: +2 만
    assert tg.get("Burst") == 5 + 2


def test_mirror_flower_counts_identity_once():
    """거울 속의 꽃: [파열]·[호흡]을 둘 다 다루는 인격은 한 번 (ident_attr 파열호흡)."""
    x = ident()
    x["skills"][1]["desc_kr"] = "[호흡] 3 얻음"
    a = GV.ident_attr(x)
    assert a["파열호흡"] == 1 and a["호흡획득"] == 1 and a["파열부여"] == 1
    # 둘 다인 인격 4명 (편성 12명으로 늘리면 6.9 명): 6인 효과만, 10인 효과(크리티컬 파열 횟수)는 없다
    g, me, tg = run(x, [(9803, 2)], T={"파열부여": 4, "호흡획득": 4, "파열호흡": 4})
    g.turn_start(0)
    s = x["skills"][0]
    g.skill_use(s)
    n = tg.get("Burst", True)
    g.coin_hit(s, 0, True, True, 10.0)
    assert tg.get("Burst", True) == n
