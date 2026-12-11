"""충전 기프트 (2026-12-07 충전 기프트 점검 뒤 고친 것): 특수 충전, 제 5종 스킬 3 추가, 초아광축전, 차원 건틀릿, 단계 수치."""
import collections
import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import sim  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def skill(sid, sl, desc="", gain=False, sin="분노", coins=3):
    return {"id": sid, "slot": sl, "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": "참격", "sin_kr": sin,
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins,
            "coins": [{"op": "ADD", "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [{"keyword": "Charge", "side": "self", "script": "", "when": "skill"}] if gain else [], "keywords_kr": [], "desc_kr": desc}


def charge_ident(assoc=("W사",), title="시험"):
    sks = [skill(1, "S1", gain=True), skill(2, "S2", "[사용시] [충전] 횟수 3 소모"), skill(3, "S3", "[사용시] [충전] 횟수 5 소모", gain=True)]
    return {"id": 1, "title_kr": title, "sinner_kr": "이상", "skills": sks, "extra_skills": [], "passives": [], "associations_kr": list(assoc)}


def run(x, bundle, T=None, slot=3, alias=None):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {"충전획득": 5, "충전소모": 5}), slot=slot)
    g.set_charge(alias)
    me, tg = sim.Unit({}, dual=[alias] if alias else ()), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    return g, me, tg


def test_special_charge_gets_gift_supply_and_counts():
    """[보존] 인격: 충전식 장갑 공급이 [보존] 으로, 소모 셈도 [보존] (원문 "특수 충전을 포함")."""
    x = charge_ident()
    g, me, tg = run(x, [(9075, 2)], alias="보존")
    assert me.get("보존", True) == 8 and me.get("Charge", True) == 0
    # 충전식 장갑의 "[충전] 횟수 최대치 +10" 은 원문에 특수 충전 포함이 없어 [보존] 최댓값은 20 그대로
    assert me.caps.get("보존#횟수", 20) == 20 and me.caps["Charge#횟수"] == 30
    g.spent = {"보존": 4}
    assert g.used_charge() == 4


def test_special_charge_cap_only_from_choagwang():
    """1번 편성 [초아광축전] 은 "이 버프의 효과는 특수 충전에도 적용됨": 특수 충전 최댓값 +10 은 이것만."""
    x = charge_ident()
    g, me, tg = run(x, [(9075, 2), (9743, 0)], slot=1, alias="보존")
    assert me.caps["보존#횟수"] == 30 and me.caps["Charge#횟수"] == 35


def test_octagon_bolt_potency_not_for_special_charge():
    """1B 타입 팔각 볼트: "[충전] 횟수를 20 소모할 때 [충전] 위력 1 (특수 충전은 적용되지 않음)"."""
    x = charge_ident()
    for alias, want in ((None, 1), ("보존", 0)):
        g, me, tg = run(x, [(9182, 0)], alias=alias)
        s2 = x["skills"][1]
        g.turn_start(0)
        g.skill_use(s2)
        g.spent = {g.CH: 20}
        g.attack_end(s2)
        assert me.get(g.CH) == want, (alias, me.get(g.CH))


def test_fifth_engine_adds_skill3_next_turn():
    x = charge_ident()
    g, me, tg = run(x, [(9184, 0)])
    s3 = x["skills"][2]
    g.turn_start(0)
    g.skill_use(s3)
    g.mods(s3, 0, {})
    me.add("Charge", 2, 0)            # [충전] 위력 2: 아직 안 됨
    g.attack_end(s3)
    assert g.take_card(x["skills"]) is None
    g.turn_start(1)
    g.skill_use(s3)
    g.mods(s3, 1, {})
    me.add("Charge", 1, 0)            # 위력 3
    g.attack_end(s3)
    assert g.take_card(x["skills"]) is s3
    assert g.take_card(x["skills"]) is None   # 한 번만


def test_fifth_engine_needs_five_charge_identities():
    x = charge_ident()
    g, me, tg = run(x, [(9184, 0)], T={"충전획득": 4})
    me.add("Charge", 5, 5)
    g.turn_start(0)
    g.skill_use(x["skills"][2])
    g.mods(x["skills"][2], 0, {})
    g.attack_end(x["skills"][2])
    assert g.take_card(x["skills"]) is None


def test_ultra_storage_slot1():
    """충전식 장갑 ++ 1번 편성: [초아광축전] 20 -> 피해량 +20%, 적 내성 +0.1, 자기 소모 2배와 수치 증가."""
    x = charge_ident()
    g, me, tg = run(x, [(9075, 2)], slot=1)
    assert g.cho == 20 and me.caps["Charge#횟수"] == 40
    g.turn_start(0)
    s2 = x["skills"][1]
    g.skill_use(s2)
    sp = {}
    m = g.mods(s2, 0, sp)
    assert abs(m["dmg"] - 0.2) < 1e-9
    assert abs(g.static(s2, False) - 1.1) < 1e-9
    left = me.get("Charge", True)
    sp["Charge"] = 3                    # 이 스킬이 3 소모
    g.attack_end(s2)
    assert me.get("Charge", True) == left - 3 and g.cho == 26
    other, _, _ = run(x, [(9075, 2)], slot=2)
    assert other.cho is None


def test_ups_plusplus_numbers_and_turn_end():
    """무정전 전원장치 ++: 턴 종료 횟수 5 미만이면 다음 턴 4, 5 이상이면 다음 턴 [피해량 증가] 2."""
    x = charge_ident()
    g, me, tg = run(x, [(9132, 2)])
    me.add("Charge", 0, 4)
    g.turn_end(0)
    assert me.next["Charge"] == [0, 4]
    me.next.clear()
    me.add("Charge", 0, 1)
    g.turn_end(1)
    assert me.next["피해량 증가"][0] == 2


def test_autonomous_joint_damage_up_counted_once():
    """자율 작동식 관절: 소모 기본 공격 횟수만큼 [피해량 증가] 는 다음 턴 상태로 한 번만 (예전에는 스킬 위력에서 한 번 더)."""
    x = charge_ident()
    g, me, tg = run(x, [(9740, 0)])
    s2 = x["skills"][1]
    me.add("Charge", 0, 10)
    g.turn_start(0)
    g.skill_use(s2)
    g.mods(s2, 0, {"Charge": 3})
    g.attack_end(s2)
    g.turn_end(0)
    assert me.next["피해량 증가"][0] == 1
    g.turn_start(1)
    g.skill_use(s2)
    m = g.mods(s2, 1, {})
    assert m["dmg"] == 0.0             # 소모 피해량은 코인마다 (coin_dmg), 피해량 증가는 상태로


def test_consumption_damage_counts_coin_consumption():
    """코인 적중 때 소모한 충전도 '(소모 x 4)%' 에 든다 (그 코인까지 소모한 양)."""
    x = charge_ident()
    g, me, tg = run(x, [(9740, 0), (9742, 0)])
    s2 = x["skills"][1]
    g.skill_use(s2)
    sp = {}
    g.mods(s2, 0, sp)
    assert g.coin_dmg(s2, 0) == 0.0
    sp["Charge"] = 5
    assert abs(g.coin_dmg(s2, 1) - 2 * 0.2) < 1e-9


def test_dimension_gauntlet_reaches_own_later_coins():
    """남겨진 차원 건틀릿: 충전 소모 스킬 첫 적중 뒤 같은 턴 정적 배율이 오른다 (예전에는 공격 종료 때 걸어 0)."""
    x = charge_ident()
    g, me, tg = run(x, [(9818, 2)], T={"충전소모": 1})
    s2 = x["skills"][1]
    g.turn_start(0)
    g.skill_use(s2)
    g.mods(s2, 0, {})
    before = g.static(s2, False)
    g.coin_hit(s2, 0, True, False, 10.0)
    assert g.static(s2, False) > before


def test_pulse_first_turn_lasts_one_turn():
    """작품: 약동: 첫 턴에 10 소모하면 2턴째(1)만 +20% (예전에는 3턴째도)."""
    x = charge_ident()
    g, me, tg = run(x, [(9260, 0)])
    s2 = x["skills"][1]
    g.turn_start(0)
    g.skill_use(s2)
    g.mods(s2, 0, {"Charge": 10})
    g.attack_end(s2)
    g.turn_end(0)
    out = []
    for t in (1, 2):
        g.turn_start(t)
        g.skill_use(s2)
        out.append(g.mods(s2, t, {})["dmg"])
        g.attack_end(s2)
        g.turn_end(t)
    assert out == [0.2, 0.0]


def test_barrier_becomes_charge_at_turn_end():
    """순찰용 손전등 ++ 편성 2번: 충전 스킬이 없어도 [충전 역장] 4 -> 턴 종료 충전 횟수 4."""
    x = charge_ident()
    x["skills"] = [skill(1, "S1")]
    g, me, tg = run(x, [(9134, 2)], slot=2)
    g.turn_start(0)
    g.turn_end(0)
    assert me.get("Charge", True) == 4


def test_lightning_talisman_counts_each_identity_once():
    x = charge_ident()
    g, _, _ = run(x, [(9802, 0)], T={"파열충전": 5, "파열부여": 5, "충전획득": 5})
    s2 = x["skills"][1]
    g.turn_start(0)
    g.skill_use(s2)
    tg = g.tg
    tg.add("Burst", 3, 3)
    g.coin_hit(s2, 0, True, False, 5.0)
    # 편성 수 5 x 12/7 = 8.6 >= 8: 파열 횟수 1 더 (예전 셈은 파열 + 충전 = 17)
    assert tg.st["Burst"][1] == 4


def test_sim_routes_special_charge_alias():
    """시뮬이 인격의 특수 충전 이름을 기프트에 알린다 (르루주 부티크 이스마엘: [맥동])."""
    p = os.path.join(ROOT, "data", "identities.json")
    if not os.path.exists(p) or not os.path.isdir(os.path.join(ROOT, "sources", "story-data", "kr")):
        return
    xs = {x["id"]: x for x in json.load(open(p, encoding="utf-8"))}
    x = xs.get(10816)
    if not x:
        return
    g = GF.GiftRun(x, [(9075, 2), (9184, 2)], collections.Counter({"충전획득": 5}), slot=1)
    r = sim.run_identity(x, {}, "boss", sim.load_defs(), seed=1, trials=3, gifts=g)
    assert r and g.CH == "맥동"


def test_one_more_glass_refund_after_jewel():
    """한 잔 더!(스킬 종료 시 돌려받기)는 하츠 파워드 쥬얼(공격 종료 시 남은 횟수 전부 소모) 뒤 (2026-12-11).
    전에는 기프트 id 순서로 돌려받기가 먼저라, 마지막 코인에서 횟수를 전부 소모한 스킬 3 도 돌려받은 횟수로 쥬얼 +75% 를 받았다 (장미스패너 뫼르소)."""
    x = charge_ident()
    s3 = x["skills"][2]
    # 남은 횟수 0: 쥬얼 추가 피해 없음, 소모 20 의 절반 10 을 돌려받음
    g, me, tg = run(x, [(9254, 0), (9743, 0)])
    g.turn_start(0)
    g.skill_use(s3)
    g.mods(s3, 0, {})
    g.coin_hit(s3, 0, True, False, 100.0)
    g.spent = {"Charge": 20}
    assert g.attack_end(s3) == 0.0
    assert me.get("Charge", True) == 10
    # 남은 횟수 16: 쥬얼이 16 을 소모해 피해의 75% (최대), 그 뒤 스킬 소모 20 의 절반 10 을 돌려받음
    g, me, tg = run(x, [(9254, 0), (9743, 0)])
    g.turn_start(0)
    me.add("Charge", 0, 16)
    g.skill_use(s3)
    g.mods(s3, 0, {})
    g.coin_hit(s3, 0, True, False, 100.0)
    g.spent = {"Charge": 20}
    assert abs(g.attack_end(s3) - 75.0) < 1e-9
    assert me.get("Charge", True) == 10


def test_promised_nail_skills_count_as_charge_spend():
    """르누아르 브랜드 매니저 돈키호테 (2026-12-11): 패시브 "[약속된 못]을 부여하는 스킬이 [충전] 횟수를 소모하는 스킬로 취급됨".
    S2·S3 가 기프트의 충전 소모 스킬 조건을 받고, 못을 줄 때 소모한 [보존] 이 그 스킬의 소모량(used_charge)에 든다. 전에는 둘 다 없어 0."""
    p = os.path.join(ROOT, "data", "identities.json")
    if not os.path.exists(p) or not os.path.isdir(os.path.join(ROOT, "sources", "story-data", "kr")):
        return
    xs = {x["id"]: x for x in json.load(open(p, encoding="utf-8"))}
    x = xs.get(10315)
    if not x:
        return
    g = GF.GiftRun(x, [(9184, 0)], collections.Counter({"충전획득": 5, "충전소모": 5}), slot=3)
    for sid in (1031502, 1031503):
        assert "충전소모" in g.tags[sid], sid
    assert "충전소모" not in g.tags[1031501]
    r = sim.run_identity(x, {}, "boss", sim.load_defs(), seed=1, trials=3, gifts=g)
    assert r and g.CH == "보존"
    assert g.v.get(("ch_used", 9184), 0) > 0   # 제 5종의 누적 소모 장부가 [보존] 소모를 본다
