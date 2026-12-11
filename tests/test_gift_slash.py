"""참격 기프트 (2026-12-07 참격 기프트 점검 뒤 고친 것): 짧은 케인 소드 세븐 협회 문단, 본국검보 약점·S사·격법 전수,
닳고 닳은 숫돌 약점, 결의 시 협회 체력 상한, 수술용 메스 참격 스킬 없는 인격."""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import giftreg as GR  # noqa: E402
import sim  # noqa: E402

HP = 200.0


def skill(sid, sl, at="참격", sin="분노", coins=3, op="ADD"):
    return {"id": sid, "slot": sl, "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": at, "sin_kr": sin,
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins,
            "coins": [{"op": op, "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [], "keywords_kr": [], "desc_kr": ""}


def ident(assoc=("W사",), at="참격", sins=("분노", "분노", "분노")):
    sks = [skill(i + 1, "S%d" % (i + 1), at=at, sin=sn) for i, sn in enumerate(sins)]
    return {"id": 1, "title_kr": "시험", "sinner_kr": "홍루", "skills": sks, "extra_skills": [], "passives": [],
            "associations_kr": list(assoc)}


def run(x, bundle, T=None, slot=3, ta=None):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {}), slot=slot, team_assoc=ta)
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    me.hp = me.hpmax = HP
    g.begin(me, tg, random.Random(0))
    return g, me, tg


def attack(g, s, turn):
    g.turn_start(turn)
    g.skill_use(s)
    return g.mods(s, turn, {})


# ── 짧은 케인 소드 (9194) ──
def test_cane_sword_win_bonus_only_seven():
    """++ "합 승리 시 해당 스킬의 피해량 +20%" 는 세븐 협회 문단 안: 다른 인격은 0 (전에는 모든 인격)."""
    for assoc, want in ((("세븐 협회",), (0.2, 0.0)), (("W사",), (0.0, 0.0))):
        x = ident(assoc)
        g, me, tg = run(x, [(9194, 2)], ta={"세븐 협회": 1})
        s = x["skills"][0]
        attack(g, s, 0)
        assert g.post_clash(s, 2, 1) == want, assoc
        assert g.post_clash(s, 0, 1) == (0.0, 0.0)   # 일방 공격은 합 승리 아님


def test_cane_sword_weak_analysis_and_clash_down():
    """세븐 협회 + : 합 승리 다음 턴 [약점 분석] (보통 내성 하나 무작위 +0.2 -> 유형당 1/3), ++ 는 [합 위력 감소] 1 도."""
    x = ident(("세븐 협회",))
    s = x["skills"][0]
    for lv, clash_down in ((0, False), (1, False), (2, True)):
        g, me, tg = run(x, [(9194, lv)], ta={"세븐 협회": 1})
        m0 = attack(g, s, 0)
        g.after_clash(True, 2)
        m1 = attack(g, s, 1)
        weak = g.static(s, False) - 1
        if lv == 0:
            assert weak == 0.0
        else:
            assert abs(weak - 0.2 / 3) < 1e-9, lv
        # 합 위력: 세븐 1명이라 인원 몫은 0, ++ 의 [합 위력 감소] 만 1
        assert m0["clash"] == 0 and m1["clash"] == (1 if clash_down else 0), lv


def test_cane_sword_weak_analysis_none_when_all_weak():
    """달의 기억(모든 내성 취약)이면 [약점 분석] 이 고를 '견딤·보통' 내성이 없어 0."""
    x = ident(("세븐 협회",))
    s = x["skills"][0]
    g, me, tg = run(x, [(9194, 2), (9083, 0)], ta={"세븐 협회": 1})
    attack(g, s, 0)
    g.after_clash(True, 2)
    attack(g, s, 1)
    assert abs(g.static(s, False) - (1 + g.res)) < 1e-9


# ── 본국검보 (9280) ──
def test_bonguk_weak_slash_bonus():
    """본국검보 자신의 참격 내성 +0.3 이 보통 적을 1.3 (약점) 으로: 참격 피해량 +(5+13)% = 18%, 달의 기억이면 1.8 -> 23%, 흐트러짐이면 0."""
    x = ident()
    s = x["skills"][0]
    g, me, tg = run(x, [(9280, 2)])
    assert abs(attack(g, s, 0)["dmg"] - 0.18) < 1e-9
    assert abs(g.static(s, False) - 1.3) < 1e-9
    tg.state["흐트러짐"] = 1
    assert attack(g, s, 1)["dmg"] == 0.0
    g, me, tg = run(x, [(9280, 2), (9083, 0)])
    assert abs(attack(g, s, 0)["dmg"] - 0.23) < 1e-9
    # 관통 스킬은 해당 없음
    y = ident(at="관통")
    g, me, tg = run(y, [(9280, 2)])
    assert attack(g, y["skills"][0], 0)["dmg"] == 0.0


def test_bonguk_s_counts_as_geomgye_and_gets_gyeokbeop():
    """S사 인격은 검계로 취급 (검계 인원 +1), 매 턴 [본국검 - 격법 전수]: 죄악 상관없이 모든 스킬 코인 +1, 크리티컬 피해 +15%."""
    x = ident(("S사",), sins=("나태", "색욕", "우울"))
    s = x["skills"][1]
    g, me, tg = run(x, [(9280, 2)], ta={"S사": 1, "검계": 2})
    assert g.bonguk_s and "검계" in g.assoc and g.ta["검계"] == 3
    m = attack(g, s, 0)
    assert m["coin"] == 1
    assert abs(g.static(s, True) - g.static(s, False) - (0.2 + 0.15)) < 1e-9
    g2, _, _ = run(x, [(9716, 2)], ta={"S사": 1, "검계": 2})   # 본국검보 없으면 그대로
    assert not g2.bonguk_s and "검계" not in g2.assoc


def test_bonguk_gyeokbeop_all_skills_of_wrath_pride_geomgye():
    """검계 3인 이상: "전투 시작 시 분노, 오만 스킬을 장착한" (영문 equipped) 검계 인격 = 그 턴 넣은 스킬이 분노·오만일 때 격법 전수.
    시뮬 인격은 한 턴 스킬 하나라 그 스킬에 (2026-12-11 Gemini 대조: 전에는 분노·오만 스킬을 '가진' 인격이면 매 턴 모든 스킬)."""
    x = ident(("검계",), sins=("분노", "나태", "나태"))
    g, me, tg = run(x, [(9280, 2)], ta={"검계": 3})
    assert attack(g, x["skills"][0], 0)["coin"] == 1
    g, me, tg = run(x, [(9280, 2)], ta={"검계": 3})
    assert attack(g, x["skills"][2], 0)["coin"] == 0
    y = ident(("검계",), sins=("나태", "나태", "색욕"))
    g, me, tg = run(y, [(9280, 2)], ta={"검계": 3})
    assert attack(g, y["skills"][0], 0)["coin"] == 0
    g, me, tg = run(x, [(9280, 2)], ta={"검계": 2})   # 2인이면 없음
    assert attack(g, x["skills"][0], 0)["coin"] == 0


# ── 닳고 닳은 숫돌 (9193) ──
def test_whetstone_weak_needs_weak_slash_resist():
    """숫돌 약점 피해는 참격 내성 1.0 초과일 때만: 보통 적이면 0, 붉은 색술(+0.3) 이면 18%, 달의 기억이면 20%."""
    x = ident()
    s = x["skills"][0]
    out = []
    for extra in ((), ((9716, 2),), ((9083, 0),)):
        g, me, tg = run(x, [(9193, 0)] + list(extra))
        base = GF.GiftRun(x, list(extra), collections.Counter(), slot=3)
        base.begin(sim.Unit({}), sim.Unit({}, is_tg=True), random.Random(0))
        out.append(round(attack(g, s, 0)["dmg"] - attack(base, s, 0)["dmg"], 6))
    assert out == [0.0, 0.18, 0.2]
    assert GR.slash_res(run(x, [(9716, 2), (9280, 2)])[0]) == 1.6   # 두 개 다: 1.0 -> 1.3 -> 1.6


# ── 결의 (9140) ──
def test_resolve_si_association_hp_cap():
    """시 협회: 최대 체력 상한 75/50/49% 고정, 받는 피해량·회복량 50/75/75% 감소 (전투 진입 시)."""
    x = ident(("시 협회",))
    for lv, cap, mult in ((0, 0.75, 0.5), (1, 0.5, 0.25), (2, 0.49, 0.25)):
        g, me, tg = run(x, [(9140, lv)])
        assert abs(me.hp - cap * HP) < 1e-9 and me.hp_cap == cap
        assert me.taken_mult == mult and me.heal_mult == mult
    y = ident(("W사",))
    g, me, tg = run(y, [(9140, 2)])
    assert me.hp == HP and me.hp_cap == 1.0 and me.taken_mult == 1.0


def test_resolve_si_slash_power_one_each_level():
    """시 협회 매 턴 참격 위력 증가 1 (+ 단계도 1, 전에는 2), 참격 피해량 증가 1/2/3."""
    x = ident(("시 협회",))
    for lv in (0, 1, 2):
        g, me, tg = run(x, [(9140, lv)])
        g.turn_start(0)
        assert me.get("참격 위력 증가") == 1, lv
        assert me.get("참격 피해량 증가") == (1, 2, 3)[lv]


# ── 수술용 메스 (9137) ──
def test_scalpel_needs_slash_skill():
    """'참격 공격 스킬을 보유한 인격이' 다음 턴 [신속]: 참격 스킬이 없으면 + 단계의 +1 도 없음."""
    for at, want in (("참격", 4), ("관통", 0)):
        x = ident(at=at)
        g, me, tg = run(x, [(9137, 1)], slot=4)
        g.turn_start(0)
        g.turn_end(0)
        assert me.next.get("신속", [0])[0] == want, at
