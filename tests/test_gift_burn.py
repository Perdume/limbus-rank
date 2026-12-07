"""화상 기프트 (2026-12-07 화상 기프트 점검 뒤 고친 것, limbus-audit/gifts/burn.md): 특수 화상, 코인마다 적중, 팀원 부여, 턴당 한도, 단계 수치."""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import giftreg as GR  # noqa: E402
import sim  # noqa: E402


def burn_buff(pot=2, cnt=0, side="enemy", kw="Combustion"):
    return {"keyword": kw, "side": side, "target": "Target", "potency": pot, "count": cnt, "next_turn": False, "script": "", "when": "coin1"}


def skill(sid, sl, buffs=(), sin="분노", coins=3, op="ADD", desc="", name="", stype="SKILL"):
    return {"id": sid, "slot": sl, "skill_type": stype, "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": "참격", "sin_kr": sin,
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins, "name_kr": name,
            "coins": [{"op": op, "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": list(buffs), "keywords_kr": [], "desc_kr": desc}


def ident(skills, assoc=("림버스 컴퍼니",), title="시험", sinner="이상"):
    return {"id": 1, "title_kr": title, "sinner_kr": sinner, "skills": list(skills), "extra_skills": [], "passives": [],
            "associations_kr": list(assoc)}


def run(x, bundle, T=None, slot=3, ta=None):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {"화상부여": 5}), slot=slot, team_assoc=ta or {})
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    return g, me, tg


def test_dark_flame_counts_as_burn_skill():
    """특수 화상 [흑염]만 거는 스킬도 "[화상] 위력, 횟수 또는 특수 화상을 부여하는 스킬" (마탄 오티스 S3)."""
    s = skill(1, "S3", [burn_buff(kw="DarkFlame")])
    assert "화상" in GF.skill_tags(s)
    assert GF.ident_attr(ident([s]))["화상부여"] == 1
    g, me, tg = run(ident([s]), [(9267, 2)])
    assert abs(g.mods(s, 1, {})["dmg"] - 0.3) < 1e-9   # 달궈진 놋쇠 ++ 화상 스킬 +30%


def test_pinpoint_circuit_every_coin_and_microchip():
    """일점타격논리회로: 적중 시 = 코인마다 (사용자 규칙). 대상 화상 99 이상이면 [주민등록 마이크로칩]: 분노·질투 스킬 +10%."""
    s = skill(1, "S1", [burn_buff()], coins=3)
    g, me, tg = run(ident([s]), [(9034, 0)])
    g.turn_start(1)
    g.skill_use(s)
    for i in range(3):
        g.coin_hit(s, i, True, False, 10.0)
    assert tg.get("Combustion") == 3 * 2   # 코인 3개 x 올림(3/2)
    assert g.mods(s, 1, {})["dmg"] == 0.0
    tg.add("Combustion", 99, 1)
    assert abs(g.mods(s, 1, {})["dmg"] - 0.1) < 1e-9
    s2 = skill(2, "S2", [burn_buff()], sin="나태")
    assert g.mods(s2, 1, {})["dmg"] == 0.0


def test_requiem_team_supply_and_sub_coin_final():
    """진혼: 화상 위력·횟수 부여값 +1 은 팀원 부여에도 (팀원 apps 명), 빼기 코인 스킬도 최종 위력 +1."""
    s = skill(1, "S1", [burn_buff()], op="SUB", coins=2)
    g, me, tg = run(ident([s]), [(9088, 0)])
    m = g.mods(s, 1, {})
    assert m["final"] == 1 and m["base"] == 2 and m["coin"] == 0
    g.src, g.apps = "team", 3
    tg.add("Combustion", 2, 1)
    g.src, g.apps = None, 1
    assert tg.st["Combustion"] == [2 + 3, 1 + 3]


def test_stifled_rage_turn_cap_is_team_wide():
    """울화통 턴당 2/3회는 기프트 하나의 한도: 화상 인격 수로 나눈 확률. 화상 인격 1명이면 늘, + 단계 강화는 [신속] 2."""
    s = skill(1, "S1", [burn_buff()])
    g, me, tg = run(ident([s]), [(9103, 1)], T={"화상부여": 1})
    tg.add("Combustion", 5, 2)
    me.add("신속", 1)
    g.turn_start(1)
    g.skill_use(s)
    tg.add("Combustion", 2, 0)
    assert me.next.get("신속", [0])[0] == 2 and me.next.get("공격 레벨 증가", [0])[0] == 2
    hits = 0
    for seed in range(200):   # 화상 인격 6명, ++ 턴당 3회 -> 이 인격이 받을 확률 0.5
        g, me, tg = run(ident([s]), [(9103, 2)], T={"화상부여": 6})
        g.rnd = random.Random(seed)
        tg.add("Combustion", 5, 2)
        g.turn_start(1)
        g.skill_use(s)
        tg.add("Combustion", 2, 0)
        hits += bool(me.next.get("신속"))
    assert 70 < hits < 130


def test_dust_to_dust_plus_level_values():
    """먼지에서 먼지로 +: 첫 턴 위력 6·횟수 3 (전에 4), 나태 완전 공명 위력 4 (전에 3)."""
    s = skill(1, "S1", [burn_buff()], sin="나태")
    g, me, tg = run(ident([s]), [(9053, 1)], T={"화상부여": 5})
    g.rnd = random.Random(0)
    g.T["죄악:나태"] = 0   # 공명 없음
    g.turn_start(0)
    assert tg.st["Combustion"] == [6, 3]


def test_royal_jelly_pheromone_burns_attacker():
    """로열 젤리 퍼퓸 [페로몬]: 피격 시 공격한 적에게 화상 3 (보스가 턴마다 PHEROMONE_HITS 번)."""
    s = skill(1, "S1")
    g, me, tg = run(ident([s]), [(9240, 0)], slot=6)
    g.turn_start(0)
    assert tg.get("Combustion") == 3 * GR.PHEROMONE_HITS


def test_hongyeomsal_clash_only_for_self_burn_count_skill():
    """시험 추출 홍염살: 합 위력 +1 은 자신의 화상 횟수를 올리는 스킬만 (전에는 그런 스킬이 있는 인격의 화상 스킬 전부)."""
    a = skill(1, "S1", [burn_buff(), burn_buff(0, 2, side="self")])
    b = skill(2, "S2", [burn_buff()])
    g, me, tg = run(ident([a, b]), [(9243, 0)])
    assert g.mods(a, 1, {})["clash"] == 1 and g.mods(b, 1, {})["clash"] == 0


def test_waxen_candle_dawn_office():
    """날개 모양 양초: [새벽맞이] 새벽 사무소는 합 위력 대신 기본 위력 +1, 새벽 파우스트 [전투 감각] (속도 +2, '사출' +5%, 기본 스킬 화상 +1/+1)."""
    ta = {"새벽 사무소": 3}
    s = skill(1, "S3", [burn_buff()], name="사출")
    g, me, tg = run(ident([s], assoc=("새벽 사무소",), title="새벽 사무소 해결사", sinner="파우스트"), [(9282, 0)], ta=ta)
    me.state["속도"] = 5
    g.turn_start(0)
    assert me.state["속도"] == 7
    m = g.mods(s, 0, {})
    assert m["base"] == 1 and m["clash"] == 0 and abs(m["dmg"] - (0.15 + 0.05)) < 1e-9
    g.skill_use(s)
    tg.add("Combustion", 2, 1)
    assert tg.st["Combustion"][0] >= 3
    o = skill(2, "S1", [burn_buff()], sin="우울")
    g2, me2, tg2 = run(ident([o]), [(9282, 0)], ta=ta)
    m2 = g2.mods(o, 0, {})
    assert m2["clash"] == 1 and m2["base"] == 0 and abs(m2["dmg"] - 0.1) < 1e-9
    sc = skill(3, "S1", [burn_buff()])
    g3, me3, tg3 = run(ident([sc], assoc=("새벽 사무소",), title="새벽 사무소 해결사", sinner="싱클레어"), [(9282, 0)], ta=ta)
    me3.sp = 0
    g3.turn_start(0)
    assert me3.sp == 10


def test_ignition_gloves_potency_and_count_skill_gets_both():
    """점화 장갑: 위력·횟수를 같이 거는 기본 스킬은 합 승리 시 위력 2 와 횟수 +2 둘 다."""
    s = skill(1, "S1", [burn_buff(2, 0), burn_buff(0, 2)])
    g, me, tg = run(ident([s]), [(9772, 0)])
    g.turn_start(1)
    g.skill_use(s)
    g.left = 2
    g.after_clash(True, 2)
    assert tg.st["Combustion"] == [2 + 1, 2]   # 횟수만 먼저 걸리면 위력 1 로 생김 (sim.Unit.add) + 위력 2


def test_reignition_plug_team_count():
    """재점화 플러그: 팀원 기본 공격 스킬의 화상 횟수 부여에도 +1 (팀원 apps 명)."""
    s = skill(1, "S1", [burn_buff(0, 2)])
    g, me, tg = run(ident([s]), [(9774, 0)])
    g.src, g.apps = "team", 2
    tg.add("Combustion", 1, 1)
    g.src, g.apps = None, 1
    assert tg.st["Combustion"] == [1, 1 + 2]


def test_embers_count_without_burn():
    """잔불: 턴 시작 모든 적 화상 횟수 +1~2 (조건 없음, 전에는 대상에 화상이 있을 때만)."""
    s = skill(1, "S1")
    g, me, tg = run(ident([s]), [(9776, 0)], T={})
    g.turn_start(0)
    assert tg.get("Combustion", True) in (1, 2)


def test_bloodflame_sword_you_branch_hp():
    """혈염도: 흑수 - 유 인격은 최대 체력 49% 상한, 받는 피해 -50% -> 체력 조건 값 = 0.5 x 시뮬 체력% - 1."""
    s = skill(1, "S1")
    g, me, tg = run(ident([s], assoc=("H사", "흑수 - 유")), [(9819, 0)])
    me.state.update({"체력%": 100, "잃은 체력%": 0})
    g.turn_start(0)
    assert me.state["체력%"] == 49 and me.state["잃은 체력%"] == 51
    g2, me2, tg2 = run(ident([s]), [(9819, 0)])
    assert not g2.H   # 흑수 - 유도 자기 화상도 아니면 효과 없음
