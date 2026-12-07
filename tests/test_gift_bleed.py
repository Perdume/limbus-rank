"""출혈 기프트 (2026-12-07 출혈 기프트 점검 뒤 고친 것): [못]·[광신], 완전함·못과 망치, 수작 [영감]·[그림 재료], [육체미]/[야성미],
흰 목화 흐트러짐 풀기, 실과 바늘, 탐식극, 열선 무기, 조각난 칼날, 상처붙이, 가족의 원망, 피로 된 살점."""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import sim  # noqa: E402


def skill(sid, sl, desc="", bleed=True, sin="분노", atype="참격", coins=3, typ="SKILL"):
    return {"id": sid, "slot": sl, "skill_type": typ, "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": atype, "sin_kr": sin,
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins, "can_clash": True,
            "coins": [{"op": "ADD", "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [{"keyword": "Laceration", "side": "enemy", "script": "", "when": "hit"}] if bleed else [],
            "keywords_kr": ["출혈"] if bleed else [], "desc_kr": desc}


def ident(assoc=("N사", "N사 광신도"), sin="분노", desc="[적중시] [출혈] 3 부여"):
    sks = [skill(1, "S1", desc, sin=sin), skill(2, "S2", "[적중시] [출혈] 횟수 2 부여", sin=sin), skill(3, "S3", "", bleed=False, sin=sin)]
    return {"id": 1, "title_kr": "시험", "sinner_kr": "이상", "skills": sks, "extra_skills": [], "passives": [], "associations_kr": list(assoc)}


def run(x, bundle, T=None, slot=3, ta=None, seed=0):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {"출혈부여": 5}), slot=slot, team_assoc=ta or {})
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(seed))
    return g, me, tg


def ts(g, turn):
    """턴 시작 (팀원이 대상 상태 횟수를 줄이는 몫은 끔: 이 시험은 기프트 셈만 본다)."""
    g.turn_start(turn)
    g.mate_cut = {}


def test_bleed_pot_tag_excludes_count_only():
    x = ident()
    t1, t2 = GF.skill_tags(x["skills"][0]), GF.skill_tags(x["skills"][1])
    assert "출혈위력" in t1 and "출혈" in t1
    assert "출혈" in t2 and "출혈위력" not in t2


def test_wound_patch_needs_potency_skill():
    """상처붙이: "[출혈] 위력 또는 특수 출혈을 부여하는 스킬" (횟수만 거는 스킬은 아님)."""
    x = ident(sin="나태")
    for s, want in ((x["skills"][0], 4), (x["skills"][1], 0)):
        g, me, tg = run(x, [(9005, 0)])
        ts(g, 0)
        g.skill_use(s)
        g.coin_hit(s, 0, True, False, 10.0)
        assert tg.get("Laceration") == want


def test_nail_definition_tick_and_halving():
    """[못]: 턴 시작 [출혈] 1, 횟수 +수치. 턴 종료 수치 절반 (버림): 3 -> 1 -> 0 (사라짐)."""
    x = ident(assoc=("W사",))
    g, me, tg = run(x, [(9275, 0)])
    tg.st["못"] = [3, 1]
    ts(g, 0)
    assert tg.get("Laceration") == 1 and tg.get("Laceration", True) == 3
    g.turn_end(0)
    assert tg.get("못") == 1
    ts(g, 1)
    g.turn_end(1)
    assert tg.get("못") == 0 and "못" not in tg.st


def test_hammer_stage_nails_and_basic_clash_bleed_once():
    """못과 망치: 스테이지 시작 [못] 2. [못]이 있는 대상과 기본 스킬로 합 진행 시 [출혈] 3 (스킬당 1회)."""
    x = ident()
    g, me, tg = run(x, [(9252, 0)])
    assert tg.get("못") == 2
    ts(g, 0)
    p0 = tg.get("Laceration")
    s = x["skills"][2]
    g.skill_use(s)
    g.after_clash(True, 2)
    g.after_clash(True, 2)
    assert tg.get("Laceration") == p0 + 3
    o = g.mods(s, 0, {})
    assert o["base"] >= 3 and o["dmg"] >= 1.0


def test_perfection_faith_and_nails_on_clash_win():
    """완전함: N사 광신도 턴 시작 [광신] 1 (못 대상 최종 위력 +1), 출혈 스킬 합 승리 [못] 2~3, 스킬 [못] 부여량 +1."""
    x = ident()
    g, me, tg = run(x, [(9416, 0)])
    ts(g, 0)
    assert g.faith == 1
    s = x["skills"][0]
    g.skill_use(s)
    assert g.mods(s, 0, {})["final"] == 2          # 못이 없으면 [광신] 효과 없음
    g.after_clash(True, 2)
    assert tg.get("못") in (2, 3)
    assert g.mods(s, 0, {})["final"] == 3          # 최종 위력 +2 와 [광신] 1
    n0 = tg.get("못")
    tg.add("못", 1)                                 # 스킬 효과로 거는 [못]: +1
    assert tg.get("못") == n0 + 2
    g.skill_use(x["skills"][2])
    g.after_clash(True, 2)                          # 출혈을 안 거는 스킬은 [못] 없음
    assert tg.get("못") == n0 + 2


def test_hammer_shares_faith_with_perfection():
    """못과 망치: [광신]을 얻으면 모든 N사 광신도도 같은 만큼 (턴당 1회): 완전함 [광신] 1 -> 2 (색욕 공명 없으면)."""
    x = ident()
    g, me, tg = run(x, [(9416, 0), (9252, 0)], T={"출혈부여": 5, "죄악:색욕": 0})
    ts(g, 0)
    assert g.faith == 2
    y = ident(assoc=("W사",))
    g, me, tg = run(y, [(9416, 0), (9252, 0)])
    ts(g, 0)
    assert g.faith == 0


def test_needle_not_divided_by_moon_multiplier():
    x = ident(assoc=("W사",))
    g, me, tg = run(x, [(9704, 0), (9083, 0)])
    ts(g, 0)
    s = x["skills"][2]
    g.skill_use(s)
    g.coin_hit(s, 0, True, False, 90.0)
    g.attack_end(s)
    assert tg.get("Laceration") == 30


def test_white_cotton_releases_boss_stagger():
    """흰 목화: 흐트러진 적을 풀고 [출혈] (12 + 단계 x 6) (++). 보스 장부의 흐트러짐이 풀려 배율·공격 쉼을 잃는다."""
    x = ident(assoc=("W사",))
    g, me, tg = run(x, [(9020, 2)])
    g.boss = {"stg": 2, "until": 1}
    ts(g, 1)
    assert g.boss["stg"] == 0 and tg.get("Laceration") == 24
    assert tg.get("방어 레벨 감소") == 24
    g.boss["stg"] = 1
    ts(g, 2)                                 # 전투 당 1회
    assert g.boss["stg"] == 1


def test_masterpiece_inspire_and_painting_material():
    """수작: 약지 인격 공격 적중 두 번이면 [그림 재료]: 약지 [영감] +10%, 출혈 대상 색욕 받는 피해 +10%."""
    x = ident(assoc=("약지", "야수파"), sin="색욕")
    g, me, tg = run(x, [(9224, 0)], ta={"약지": 1})
    ts(g, 0)
    s = x["skills"][2]
    g.skill_use(s)
    d0 = g.mods(s, 0, {})["dmg"]
    g.coin_hit(s, 0, True, False, 10.0)
    g.coin_hit(s, 1, True, False, 10.0)
    tg.add("Laceration", 5)
    assert abs(g.mods(s, 0, {})["dmg"] - d0 - 0.2) < 1e-9
    # 약지가 아닌 팀원: 둘째 턴부터 [그림 재료] (약지 팀원이 건다고), 색욕 몫만
    y = ident(assoc=("W사",), sin="색욕")
    g, me, tg = run(y, [(9224, 0)], ta={"약지": 2})
    tg.add("Laceration", 5)
    ts(g, 0)
    s = y["skills"][2]
    d0 = g.mods(s, 0, {})["dmg"]
    ts(g, 1)
    assert abs(g.mods(s, 1, {})["dmg"] - d0 - 0.1) < 1e-9


def test_lesser_work_skipped_with_masterpiece():
    x = ident(assoc=("약지",), sin="색욕")
    g, me, tg = run(x, [(9223, 0), (9224, 0)], ta={"약지": 1})
    assert len(g.H.get("mods", [])) == 1


def test_physique_needs_bleed_99_at_turn_start():
    """수작 : 진화하는 약동: 턴 시작 모든 적 [출혈] 합 99 이상이면 신체파 [육체미]: 출혈 20+ 적에게 기본 스킬 코인 +1, 피해 +20%."""
    x = ident(assoc=("약지", "신체파"))
    s = x["skills"][0]
    g, me, tg = run(x, [(9263, 0)], ta={"약지": 3})
    ts(g, 0)
    base = g.mods(s, 0, {})
    g, me, tg = run(x, [(9263, 0)], ta={"약지": 3})
    tg.add("Laceration", 99)
    ts(g, 0)
    o = g.mods(s, 0, {})
    assert o["coin"] == base["coin"] + 1 and abs(o["dmg"] - base["dmg"] - 0.2) < 1e-9


def test_rose_thorn_needs_lust_resonance_and_overflow():
    """탐식극: 색욕 공명 없으면 출혈 횟수 증가 0. 출혈 99 넘게 부여되면 다음 턴 [방어 레벨 감소] (최대 5)."""
    x = ident(assoc=("W사",))
    g, me, tg = run(x, [(9798, 0)], T={"출혈부여": 5})
    tg.add("Laceration", 90, 3)
    ts(g, 0)
    c0 = tg.get("Laceration", True)
    g.skill_use(x["skills"][0])
    tg.add("Laceration", 20)
    g.turn_end(0)
    assert tg.get("Laceration", True) == c0
    ts(g, 1)
    assert tg.get("방어 레벨 감소") == 5


def test_flesh_blood_without_owners_still_bleeds():
    x = ident(assoc=("W사",))
    g, me, tg = run(x, [(9842, 0)], T={"출혈부여": 5})
    ts(g, 0)
    assert tg.get("Laceration") == 3 and tg.get("Laceration", True) == 3


def test_shattered_blade_blackcloud_replaces_base_effect():
    x = ident(assoc=("흑운회",))
    g, me, tg = run(x, [(9714, 0)])
    ts(g, 0)
    s = x["skills"][0]
    g.skill_use(s)
    tg.add("Laceration", 3, 1)                      # 기본 효과(횟수 +2)는 강화 효과로 바뀜
    assert tg.get("Laceration", True) == 1
    g.coin_hit(s, 0, True, False, 10.0)
    assert tg.get("Laceration") == 7 and tg.get("Laceration", True) == 5


def test_heated_weapon_burn_count_instead():
    x = ident(assoc=("W사",))
    g, me, tg = run(x, [(9221, 0)])
    tg.add("Laceration", 5, 1)
    tg.add("Combustion", 5, 3)
    ts(g, 0)
    tg.tick("Laceration")
    assert tg.get("Laceration", True) == 1 and tg.get("Combustion", True) == 2
    tg.tick("Laceration")
    assert tg.get("Laceration", True) == 1 and tg.get("Combustion", True) == 1
    tg.tick("Laceration")                           # 화상 횟수 1 남으면 원래대로
    assert tg.get("Laceration") == 0


def test_family_grudge_power_up_only_when_healed():
    """가족의 원망: 출혈 스킬 공격 종료 체력 회복, 회복했을 때만 다음 턴 [공격 위력 증가] 1 (턴당 최대 2)."""
    x = ident(assoc=("W사",))
    s = x["skills"][0]
    g, me, tg = run(x, [(9827, 0)])
    me.state["체력%"] = 100
    ts(g, 0)
    g.skill_use(s)
    g.coin_hit(s, 0, True, False, 10.0)
    g.attack_end(s)
    assert not me.next.get("공격 위력 증가")
    me.state["체력%"] = 60
    for _ in range(3):
        g.skill_use(s)
        g.coin_hit(s, 0, True, False, 10.0)
        g.attack_end(s)
    assert me.next["공격 위력 증가"][0] == 2
