"""타격 기프트 (2026-12-07 타격 기프트 점검 뒤 고친 것): 작. 형. 등장 반격 코인 강화, 중지의 규율 질투 턴, 시간 굴레 + 단계,
포켓 암기 노트 팀 몫, 동티 무피해 턴, 압박 붕대 내성, 차원지각변환체 타격 버림, 의리 사슬 공격 레벨."""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import sim  # noqa: E402


def skill(sid, sl, atk="타격", sin="분노", coins=2, op="ADD", desc=""):
    return {"id": sid, "slot": sl, "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": atk, "sin_kr": sin,
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins,
            "coins": [{"op": op, "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [], "keywords_kr": [], "desc_kr": desc}


def ident(sks, assoc=(), defense=("GUARD",)):
    return {"id": 1, "title_kr": "시험", "sinner_kr": "이상", "skills": sks, "extra_skills": [], "passives": [],
            "associations_kr": list(assoc), "defense_skills": [{"def_type": d} for d in defense]}


def hit_ident(**kw):
    return ident([skill(1, "S1"), skill(2, "S2", sin="질투"), skill(3, "S3")], **kw)


def run(x, bundle, T=None, slot=3, ta=None, seed=0):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {"타격": 1}), slot=slot, team_assoc=ta or {})
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(seed))
    return g, me, tg


def next_turn(u):
    """sim.run_identity 의 턴 시작: 다음 턴 버퍼를 장부로."""
    for k, (p, c) in u.next.items():
        u.add(k, p, c) if k in sim.KW.values() else u.add(k, p)
    u.next = {}


def test_counter_identity_gets_plus_coin_buff_each_turn():
    """작. 형. 등장: "전투 시작 시 반격 스킬을 장착한 아군" (영문 equipped a Counter Skill at Combat Start) = 그 턴 반격 스킬을 넣은 아군.
    시뮬 인격은 수비 스킬을 넣지 않으므로 반격 인격도 없음 (2026-12-11 Gemini 대조: 전에는 반격 수비 스킬을 가진 인격이면 매 턴)."""
    for defense, want in ((("COUNTER",), 0), (("GUARD",), 0)):
        x = hit_ident(defense=defense)
        g, me, tg = run(x, [(9270, 0)])
        g.turn_start(0)
        g.turn_end(0)
        next_turn(me)
        g.turn_start(1)
        assert me.get("더하기 코인 강화") == want and me.get("빼기 코인 약화") == want, defense
        s1 = x["skills"][0]
        g.skill_use(s1)
        base = g.mods(s1, 1, {})["coin"]
        assert base >= want


def test_minus_coin_weaken_reduces_subtraction():
    """[빼기 코인 약화] N: 빼기 코인 스킬의 코인 위력(시뮬은 양수 크기)을 N 줄인다."""
    x = ident([skill(1, "S1", op="SUB"), skill(2, "S2"), skill(3, "S3")])
    g, me, tg = run(x, [])
    g.turn_start(0)
    s1 = x["skills"][0]
    g.skill_use(s1)
    c0 = g.mods(s1, 0, {})["coin"]
    me.add("빼기 코인 약화", 1)
    assert g.mods(s1, 0, {})["coin"] == c0 - 1


def test_middle_finger_envy_damage_only_on_envy_turns():
    """중지의 규율: 중지 인격의 [타격 피해량 증가] 2 는 질투 기본 스킬을 쓴 턴과 그 다음 턴에만."""
    x = hit_ident(assoc=("중지",))
    g, me, tg = run(x, [(9829, 0)], T={"타격": 7}, ta={"중지": 3})
    s1, s2 = x["skills"][0], x["skills"][1]
    d = lambda s, t: g.mods(s, t, {})["dmg"]
    no_envy = d(s1, 0)
    assert abs(d(s2, 1) - no_envy - 0.2) < 1e-9      # 질투 스킬을 쓴 턴
    assert abs(d(s1, 2) - no_envy - 0.2) < 1e-9      # 그 다음 턴
    assert abs(d(s1, 3) - no_envy) < 1e-9            # 그 다음 다음 턴은 없음


def test_time_loop_plus_level_numbers():
    """시간 굴레 + 단계: 타격 2개 이상 [타격 피해량 증가] 1, 빼기 코인 타격 2개 이상 2 (원문)."""
    for sks, want in (([skill(1, "S1"), skill(2, "S2"), skill(3, "S3", atk="참격")], 1),
                      ([skill(1, "S1", op="SUB"), skill(2, "S2", op="SUB"), skill(3, "S3")], 2)):
        g, me, tg = run(ident(sks), [(9150, 1)])
        g.turn_start(0)
        assert me.get("타격 피해량 증가") == want
        assert me.get("공격 레벨 증가") == (3 if want == 2 else 2)


def test_pocket_note_def_down_from_teammates():
    """포켓 암기 노트: 타격이 아닌 인격도 타격 팀원이 건 [방어 레벨 감소]를 받는다 (팀원 3명, 2턴째부터, 기댓값 2 x (1 − 0.5^3))."""
    x = ident([skill(1, "S1", atk="참격"), skill(2, "S2", atk="참격"), skill(3, "S3", atk="참격")])
    g, me, tg = run(x, [(9202, 0)], T={"타격": 3})
    g.turn_start(0)
    assert tg.get("방어 레벨 감소") == 0
    g.turn_start(1)
    assert abs(tg.get("방어 레벨 감소") - 2 * 0.875) < 1e-9
    g, me, tg = run(x, [(9202, 0)], T={"타격": 3}, ta={"디에치 협회": 1})   # 디에치 팀원 1명: 절반은 3
    g.turn_start(1)
    assert abs(tg.get("방어 레벨 감소") - (0.5 * 3 + 0.5 * 0.875 * 2)) < 1e-9


def test_pocket_note_no_double_stack_with_own():
    """자기가 이겨 다음 턴에 건 감소(2)와 팀 몫(2)은 겹치지 않는다 (동일한 적에게 중첩 불가)."""
    x = hit_ident()
    g, me, tg = run(x, [(9202, 0)], T={"타격": 4})
    g.turn_start(0)
    s1 = x["skills"][0]
    g.skill_use(s1)
    g.mods(s1, 0, {})
    g.after_clash(True, 2)
    next_turn(tg)
    g.turn_start(1)
    assert tg.get("방어 레벨 감소") == 2


def test_dongti_no_damage_turn():
    """동티 ++ (편성 6번): 피해를 못 준 턴은 다음 턴 [신속] 3, [타격 피해량 증가] 2 (사용 시 1 을 이미 받았어도 합이 3, 2)."""
    x = hit_ident()
    g, me, tg = run(x, [(9148, 2)], slot=6)
    g.turn_start(0)
    s1 = x["skills"][0]
    g.skill_use(s1)
    g.mods(s1, 0, {})
    g.turn_end(0)   # 코인 적중 없음
    next_turn(me)
    assert me.get("신속") == 3 and me.get("타격 피해량 증가") == 2
    g.turn_start(1)
    g.skill_use(s1)
    g.mods(s1, 1, {})
    g.coin_hit(s1, 0, True, False, 10.0)
    g.turn_end(1)
    me.st.clear()
    next_turn(me)
    assert me.get("신속") == 1 and me.get("타격 피해량 증가") == 1


def test_bandage_extra_damage_takes_blunt_resist():
    """압박 붕대 추가 타격 피해: 달의 기억(물리 취약 1.5)과 중지식 너클(+0.3) 을 받는다."""
    x = hit_ident()
    s1 = x["skills"][0]
    for bundle, want in (([(9149, 2)], 6.0), ([(9149, 2), (9083, 0)], 9.0), ([(9149, 2), (9083, 0), (9265, 0)], 10.8)):
        g, me, tg = run(x, bundle, slot=5)
        g.turn_start(0)
        g.skill_use(s1)
        _, kw = g.coin_hit(s1, 0, True, False, 10.0)
        assert abs(kw - want) < 1e-9, (bundle, kw)


def test_loyalty_chain_level_on_all_skills():
    """의리 사슬: 중지 인격의 [공격 레벨 증가] 는 타격이 아닌 스킬에도 (피해량 +% 는 타격만)."""
    x = ident([skill(1, "S1", atk="참격"), skill(2, "S2"), skill(3, "S3")], assoc=("중지",))
    g, me, tg = run(x, [(9789, 0)], ta={"중지": 5})
    g.turn_start(1)
    s1 = x["skills"][0]
    o = g.mods(s1, 1, {})
    assert o["lvl"] > 0 and o["dmg"] == 0
