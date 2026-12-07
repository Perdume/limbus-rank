"""범용 기프트 (2026-12-07 범용 기프트 점검 뒤 고친 것): 한 턴짜리 [화력], 빼기 코인 전용 서리 온도, 장부로 옮긴 [참선]·[의뢰 대상]·[배고픔]·기사의 긍지."""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import giftreg as GR  # noqa: E402
import sim  # noqa: E402


def skill(sid, sl, op="ADD", coins=3, sin="분노"):
    return {"id": sid, "slot": sl, "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": "참격", "sin_kr": sin,
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins, "atk_weight": 1,
            "coins": [{"op": op, "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [], "keywords_kr": [], "desc_kr": ""}


def ident(op="ADD", assoc=("W사",)):
    sks = [skill(1, "S1", op), skill(2, "S2", op), skill(3, "S3", op)]
    return {"id": 1, "title_kr": "시험", "sinner_kr": "이상", "skills": sks, "extra_skills": [], "passives": [], "associations_kr": list(assoc)}


def run(x, bundle, slot=3, T=None, info=None):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {}), slot=slot, info=info)
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    me.hp = 200.0
    me.thr = [70, 40]
    g.begin(me, tg, random.Random(0))
    return g, me, tg


def dmg(g, s, turn):
    g.turn_start(turn)
    g.skill_use(s)
    return g.mods(s, turn, {})["dmg"]


def test_cannon_firepower_is_one_turn():
    """깨어질 화포: [화력]은 VolatileBuff 라 그 턴에 얻은 값만 (2, 3, … 9)."""
    x = ident()
    g, me, tg = run(x, [(9797, 2)])
    got = [round(dmg(g, x["skills"][0], t), 2) for t in range(8)]
    assert got == [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]


def test_frost_temperature_only_for_minus_coin_identities():
    """서리 온도: 스킬 3 피해 증가와 정신력 -15 는 빼기 코인 스킬 2개 이상 인격 전용."""
    plus, minus = ident("ADD"), ident("SUB")
    g, me, tg = run(plus, [(9302, 2)])
    assert dmg(g, plus["skills"][2], 0) == 0
    g, me, tg = run(minus, [(9302, 2)])
    me.sp = 0
    assert abs(dmg(g, minus["skills"][2], 0) - 0.3) < 1e-9
    assert me.sp == -15
    for t in range(1, 5):
        g.turn_start(t)
    assert me.sp == -40


def test_moved_out_of_skip():
    for gid in (9241, 9295, 9752, 9766, 9830):
        assert gid in GR.REG and gid not in GR.SKIP


def test_requested_target_resist():
    x = ident()
    g, me, tg = run(x, [(9766, 2)])
    assert abs(g.static(x["skills"][0], False) - 1.2) < 1e-9


def test_zazen_stacks_and_stays():
    """거짓 광배 ++: 적중마다 [참선] 2 (+1 피격), 스킬당 3회, 사라지지 않음."""
    x = ident()
    g, me, tg = run(x, [(9752, 2)])
    s = x["skills"][0]
    for t in range(2):
        g.turn_start(t)
        g.skill_use(s)
        for i in range(3):
            g.coin_hit(s, i, True, False, 10.0)
        g.turn_end(t)
    assert 12 <= g.v[9752] <= 18
    g.turn_start(2)
    g.skill_use(s)
    assert abs(g.mods(s, 2, {})["dmg"] - g.v[9752] * 0.01) < 1e-9


def test_hunger_builds_when_candy_unused():
    """꼬미의 작은 선물: 체력이 높아 사탕을 안 먹으면 둘째 턴부터 [배고픔] 1씩 (최대 3), 턴 종료에 다음 턴 공격 레벨·피해량."""
    x = ident()
    g, me, tg = run(x, [(9830, 0)])
    for t in range(5):
        me.next = {}   # 시뮬은 턴 시작에 다음 턴 버프를 옮기고 비운다
        g.turn_start(t)
        g.turn_end(t)
    assert g.v[9830]["hunger"] == 3 and g.v[9830]["candy"] == 3
    assert me.next.get("공격 레벨 증가", [0])[0] == 6 and me.next.get("피해량 증가", [0])[0] == 3
    me.hp = 50.0
    g.turn_start(5)
    g.turn_end(5)
    assert g.v[9830]["candy"] == 2 and g.v[9830]["hunger"] == 2 and me.hp > 100


def test_knights_pride_slot_one():
    """기사의 긍지: 편성 1번만, 흐트러짐 구간 제거, 기본 스킬이 준 피해 10% 추가."""
    x = ident()
    g, me, tg = run(x, [(9295, 0)], slot=2)
    assert me.thr == [70, 40]
    g, me, tg = run(x, [(9295, 0)], slot=1)
    assert me.thr == []
    s = x["skills"][0]
    g.turn_start(0)
    g.skill_use(s)
    g.coin_hit(s, 0, True, False, 50.0)
    assert abs(g._sum("aend", s) - 5.0) < 1e-9


def test_rolemodel_needs_three_fixer_associations():
    """롤모델 '서로 다른 소속 3인 이상' 효과(공격 위력 +1)는 해결사 소속이 세 갈래 이상일 때만."""
    x = ident()
    s = x["skills"][0]
    for n_assoc, want in ((2, 0), (3, 1)):
        g, me, tg = run(x, [(9292, 2)], T={"해결사": 4, "해결사같은소속": 2, "해결사소속수": n_assoc}, info={"fixer_last": True})
        g.turn_start(0)
        g.skill_use(s)
        assert g.mods(s, 0, {})["final"] == want
