"""E.G.O 기프트 Gemini v6 대조 (2026-12-11) 로 고친 오독: 특수 출혈 부여, 화상 위력·횟수 태그, 대기 포함 소속 수,
더하기 코인 강화는 더하기 코인만, 파괴 불가 코인 기프트, 자기 사용 횟수 (의체관절 서보모터), 턴 동안 넘친 충전 합 (변형 추출 AEDD)."""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import giftreg as GR  # noqa: E402
import sim  # noqa: E402


def skill(sid, sl, desc="", sin="분노", atype="참격", coins=3, op="ADD", buffs=()):
    return {"id": sid, "slot": sl, "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": atype, "sin_kr": sin,
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins, "can_clash": True,
            "coins": [{"op": op, "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": list(buffs), "keywords_kr": [], "desc_kr": desc}


def ident(skills=None, assoc=("W사",), iid=1):
    sks = skills or [skill(1, "S1"), skill(2, "S2"), skill(3, "S3")]
    return {"id": iid, "title_kr": "시험", "sinner_kr": "이상", "skills": sks, "extra_skills": [], "passives": [], "associations_kr": list(assoc)}


def run(x, bundle, T=None, slot=3, ta=None, info=None, alias=None):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {}), slot=slot, team_assoc=ta or {}, info=info)
    g.set_charge(alias)
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    return g, me, tg


def test_special_bleed_counts_as_bleed_apply():
    """"[출혈] 위력 또는 특수 출혈을 부여할 때": [못]·[홍매화] 같은 특수 출혈은 횟수만 걸어도 부여, [출혈] 은 위력이 있어야."""
    assert GR.bleed_app("Laceration", 3, 0) and not GR.bleed_app("Laceration", 0, 2)
    assert GR.bleed_app("못", 0, 1) and GR.bleed_app("NailPersonality", 1, 0)
    assert not GR.bleed_app("Burst", 3, 0)


def test_hemorrhagic_shock_on_nail():
    """출혈성 쇼크 (출혈 5인): [못] 을 걸 때도 대상 [출혈] 3 / 1 을 더 건다 (2026-12-11 전에는 [출혈] 위력만)."""
    x = ident()
    g, me, tg = run(x, [(9162, 0)], T={"출혈부여": 5})
    g.turn_start(0)
    g.skill_use(x["skills"][0])
    g.cur = x["skills"][0]
    g.on_add(g.raw, "못", 0, 1, False)
    assert tg.get("Laceration") == 3 and tg.get("Laceration", True) == 1


def test_burn_pot_and_count_tags():
    """화상 위력·횟수 태그: 조건 문장 ('[화상] 횟수가 3 이상이면') 은 부여로 세지 않는다."""
    def tags(desc):
        s = skill(1, "S1", desc)
        s["keywords_kr"] = ["화상"]
        return GF.skill_tags(s)
    t1 = tags("[적중시] 대상에게 [화상] 3 부여")
    t2 = tags("[적중시] 대상에게 [화상] 횟수 2 부여")
    t3 = tags("[적중시] 대상에게 [화상] 3 부여. [사용시] 대상의 [화상] 횟수가 3 이상이면 피해량 +20%")
    assert "화상위력" in t1 and "화상횟수" not in t1
    assert "화상횟수" in t2 and "화상위력" not in t2
    assert "화상위력" in t3 and "화상횟수" not in t3


def test_plus_coin_up_only_on_plus_coins():
    """[더하기 코인 강화] 는 더하기 코인 스킬만 (2026-12-11 전에는 빼기 코인 크기도 키웠다)."""
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    me.add("더하기 코인 강화", 2)
    assert sim.std_bonus(me, tg, "참격")["coin"] == 2
    assert sim.std_bonus(me, tg, "참격", addc=False)["coin"] == 0


def test_bench_assoc_from_deck_info():
    """"대기 인원 포함" 소속 수: 덱 맥락은 giftsim 이 넘긴 실제 대기 인원 소속, 단독 맥락은 출전 비율 5/7."""
    g, _, _ = run(ident(), [], ta={"검계": 3}, info={"bench_assoc": {"검계": 1}})
    assert g.bench_assoc("검계") == 1
    g, _, _ = run(ident(), [], ta={"검계": 3})
    assert abs(g.bench_assoc("검계") - 5 * 3 / 7) < 1e-9


def test_middle_discipline_unbreakable_envy():
    """중지의 규율 (중지 3인): 중지 인격의 질투 기본 스킬 코인은 전부 파괴 불가 (2026-12-11 전에는 빠짐)."""
    x = ident([skill(1, "S1", sin="질투"), skill(2, "S2", sin="분노"), skill(3, "S3")], assoc=("중지",))
    g, _, _ = run(x, [(9829, 0)], ta={"중지": 3})
    assert g.unb_extra(x["skills"][0]) == {0, 1, 2}
    assert g.unb_extra(x["skills"][1]) == set()
    g, _, _ = run(x, [(9829, 0)], ta={"중지": 2})
    assert g.unb_extra(x["skills"][0]) == set()


def test_red_plum_slot1_unbreakable_once_per_turn():
    """역린 [매화첨] (편성 1번): 한 턴 처음 쓰는 기본 공격 스킬 코인 파괴 불가, 공격 레벨 +6. 홍원 군주가 편성에 있으면 [역린] 몫."""
    x = ident()
    g, me, tg = run(x, [(9303, 0)], slot=1)
    g.turn_start(0)
    assert g.unb_extra(x["skills"][0]) == {0, 1, 2}
    assert g.unb_extra(x["skills"][1]) == set()
    g.skill_use(x["skills"][0])
    o = g.mods(x["skills"][0], 0, {})
    assert o["lvl"] >= 6 and o["final"] == 0
    g, me, tg = run(x, [(9303, 0)], slot=4, info={"formed": [1, 10613]})
    g.turn_start(0)
    g.skill_use(x["skills"][0])
    o = g.mods(x["skills"][0], 0, {})
    assert o["final"] == 1 and abs(o["dmg"] - 0.1) < 1e-9 and g.unb_extra(x["skills"][0]) == set()


def test_servo_counts_own_charge_skill_use():
    """의체관절 서보모터: 자신이 이번 턴 쓴 충전 얻는 기본 공격 스킬 수만큼 다음 턴 [신속]·[충전] 횟수 (전에는 팀 충전 인격 수를 모두가)."""
    gain = {"keyword": "Charge", "side": "self", "script": "", "when": "skill"}
    x = ident([skill(1, "S1", buffs=[gain]), skill(2, "S2"), skill(3, "S3")])
    g, me, tg = run(x, [(9738, 0)], T={"충전획득": 5})
    g.turn_start(0)
    g.skill_use(x["skills"][1])
    g.turn_end(0)
    g.turn_start(1)
    assert me.get("신속") == 0
    g.skill_use(x["skills"][0])
    g.turn_end(1)
    g.turn_start(2)
    assert me.get("신속") == 1 and me.get("Charge", True) >= 1


def test_aedd_sums_overflow_in_turn():
    """변형 추출 AEDD: 이번 턴 넘친 충전 횟수를 더해 2당 다음 턴 [공격 레벨 증가] 1 (1씩 두 번 넘쳐도 1)."""
    gain = {"keyword": "Charge", "side": "self", "script": "", "when": "skill"}
    x = ident([skill(1, "S1", buffs=[gain]), skill(2, "S2"), skill(3, "S3")])
    g, me, tg = run(x, [(9245, 0)])
    g.turn_start(0)
    cap = me.caps.get("Charge#횟수", 20)
    me.st["Charge"] = [0, cap]
    g.skill_use(x["skills"][0])
    g.in_skill = True
    me.add("Charge", 0, 1)
    me.add("Charge", 0, 1)
    assert me.next.get("공격 레벨 증가", [0, 0])[0] == 1
