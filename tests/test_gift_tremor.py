"""진동 기프트 (2026-12-07 진동 기프트 점검 뒤 고친 것): 진폭 변환 반응, 기프트 진동 폭발의 흐트러짐, 연성진동 강제 흐트러짐, 개별 기프트."""
import collections
import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import sim  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TREMOR5 = {"진동부여": 5, "진동폭발": 5}


def skill(sid, sl, desc="", sin="나태", coins=3, ego=False, tremor=False):
    return {"id": sid, "slot": sl, "skill_type": "EGO" if ego else "SKILL", "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": "타격",
            "sin_kr": sin, "tier": int(sl[1]) if sl[1:].isdigit() else 1, "base_power": 4, "coin_count": coins,
            "coins": [{"op": "ADD", "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [{"keyword": "Vibration", "side": "enemy", "script": "", "when": "hit"}] if tremor else [],
            "keywords_kr": ["진동"] if tremor else [], "desc_kr": desc}


def ident(assoc=("유로지비",), tremor=True):
    sks = [skill(1, "S1", "[적중시] [진동] 2 부여", tremor=tremor), skill(2, "S2", "[적중시] [진동 폭발]"),
           skill(3, "S3", "[사용시] 자신의 [진동] 횟수 3 소모"), skill(4, "S1", "", sin="분노")]
    return {"id": 1, "title_kr": "시험", "sinner_kr": "이상", "skills": sks, "extra_skills": [], "passives": [], "associations_kr": list(assoc)}


def run(x, bundle, T=None, slot=3, alias=None, ta=None):
    g = GF.GiftRun(x, bundle, collections.Counter(T if T is not None else TREMOR5), slot=slot, team_assoc=ta)
    g.set_charge(alias)
    me, tg = sim.Unit({}, dual=[alias] if alias else ()), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    return g, me, tg


# ── 진동 폭발 ──
def test_gift_burst_feeds_boss_stagger():
    """기프트가 일으킨 진동 폭발도 흐트러짐 손상(진동 위력)을 낸다: 폭우의 턴 종료 폭발은 피해는 출전 인원 몫이지만 흐트러짐은 전부."""
    x = ident()
    g, me, tg = run(x, [(9055, 0)])
    g.turn_start(0)
    v = tg.get("Vibration")
    assert v == 2
    g.turn_end(0)
    assert g.take_tb() == v and g.take_tb() == 0


def test_melted_eye_stacks_three_times_per_turn():
    """녹아내린 눈알: 폭발마다 다음 턴 [방어 레벨 감소] 5 (턴당 3회, 최대 15). 전에는 5 에서 멈췄다."""
    x = ident()
    g, me, tg = run(x, [(9024, 0)])
    g.turn_start(0)
    for _ in range(4):
        g.on_tburst()
    g.turn_start(1)
    assert g.def_now == 15


def test_bell_of_truth_limit_only_inside_skill():
    """진실의 종: 공격 스킬로 낸 폭발은 스킬당 1회, 턴 종료 폭우 폭발은 제한 없음."""
    x = ident()
    g, me, tg = run(x, [(9091, 2), (9055, 2)])
    g.turn_start(0)
    s = x["skills"][1]
    g.skill_use(s)
    g.on_tburst(); g.tburst_dmg()
    g.on_tburst(); g.tburst_dmg()
    assert tg.get("취약") == 2
    g.attack_end(s)
    g.turn_end(0)   # 폭우 ++ 폭발 2회
    assert tg.get("취약") == 6


def test_slacks_reads_special_charge_and_not_turn_end_bursts():
    """르누아르 메종 슬랙스: 특수 충전 [보존] 위력으로, 스킬당 2회, 2번이면 다음 턴 [속박] 3, 공격 레벨 턴당 최대 5. 폭우 턴 종료 폭발은 아군 폭발이 아님."""
    x = ident()
    g, me, tg = run(x, [(9286, 0), (9055, 2)], alias="보존")
    me.add("보존", 9, 4)
    g.turn_start(0)
    tg.add("Vibration", 10, 5)
    s = x["skills"][1]
    g.skill_use(s)
    dm = 0.0
    for _ in range(3):
        g.on_tburst()
        dm += g.tburst_dmg()
    assert dm == 2 * 36 and g.lvl_next == 5 and tg.next.get("속박") == [3, 1]
    g.attack_end(s)
    before = g.lvl_next
    assert g.turn_end(0) >= 0 and g.lvl_next == before


# ── 진폭 변환·얽힘 ──
def test_foresight_slot1_converts_to_combustion_tremor():
    """불완전한 예지안 1번: 합 승리 시 [진동 - 작열]로 [진폭 변환] -> 엇낀 시간이 폭발, 상납된 시가 작열 보너스가 엄지 아닌 아군에게도."""
    x = ident(assoc=("W사",))
    g, me, tg = run(x, [(9256, 2), (9812, 0), (9283, 0)], slot=1, ta={"엄지": 3})
    g.turn_start(0)
    s = x["skills"][0]
    g.skill_use(s)
    o0 = g.mods(s, 0, {})["dmg"]
    kw = g.after_clash(True, 2)
    assert "진동 - 작열" in tg.st and "진폭 변환" in tg.st
    assert g.burst_turn == 2 and kw > 0          # 엇낀 시간 + 예지안 폭발
    o1 = g.mods(s, 0, {})["dmg"]
    assert abs((o1 - o0) - min(20, tg.get("Vibration")) / 100) < 1e-9


def test_amp_gifts_fire_on_actual_amp_not_on_skill_text():
    """엇낀 시간·감합된 톱니바퀴: 스킬 설명에 '진폭' 이 있어도 걸리지 않으면 안 켜지고 (조건 줄), 걸리면 (on_amp) 켜진다."""
    x = ident()
    x["skills"][0]["desc_kr"] = "대상이 [진폭 변환]이나 [진폭 얽힘] 상태면, 피해량 +30%"
    g, me, tg = run(x, [(9812, 2), (9165, 0)])
    g.turn_start(0)
    tg.add("Vibration", 10, 5)
    s = x["skills"][0]
    g.skill_use(s)
    assert g.attack_end(s) == 0.0 and g.burst_turn == 0 and not tg.get("취약")
    g.skill_use(s)
    assert g.on_amp() == 5.0 and g.burst_turn == 1 and tg.get("취약") == 1


def test_pocketwatch_l_amp_multiplies_and_breaks_defense():
    x = ident()
    g, me, tg = run(x, [(9728, 0)])
    g.turn_start(1)   # 첫 턴은 회중시계 L 이 진동을 건다
    tg.add("Vibration", 10, 4)
    g.skill_use(x["skills"][0])
    g.on_amp()
    assert tg.st["Vibration"] == [15, 6]
    g.on_amp()   # 턴당 1회
    assert tg.st["Vibration"] == [15, 6]
    g.turn_start(2)
    assert g.def_now == 5


# ── 연성진동 ──
def test_resonant_tremor_forces_stagger_next_turn():
    """연성진동: 이번 턴 폭발 3회 (팀원 폭발 포함) -> 다음 턴 시작 강제 흐트러짐 + 현재 체력 66%·33% 구간 (전투당 1회). 다음 턴 진동 위력 5."""
    x = ident()
    g, me, tg = run(x, [(9092, 0)], T={"진동부여": 5, "진동폭발": 2})
    g.turn_start(0)
    g.skill_use(x["skills"][1])
    g.on_tburst(); g.tburst_dmg()
    assert tg.next["Vibration"][0] == 5
    g.attack_end(x["skills"][1])
    g.turn_end(0)           # 내 폭발 1 + 폭발 팀원 1 < 3
    assert g.force_stg is None
    g.turn_start(1)
    g.on_tburst(); g.on_tburst()
    g.turn_end(1)
    assert g.force_stg == 2
    B = {"lost": 40.0}
    assert not g.boss_turn(B, 1) and g.boss_turn(B, 2)
    assert [round(v, 1) for v in B["extra"]] == [60.4, 80.2]
    g.turn_start(2); g.on_tburst(); g.on_tburst(); g.on_tburst(); g.turn_end(2)
    assert g.force_stg is None   # 전투당 1회


def test_forced_stagger_and_gift_bursts_raise_boss_stagger_in_sim():
    p = os.path.join(ROOT, "data", "identities.json")
    if not os.path.exists(p):
        return
    xs = json.load(open(p, encoding="utf-8"))
    x = next(x for x in xs if any(sim.AMP_RE.search(GF.sdesc(s)) for s in x["skills"]))
    T = collections.Counter({"진동부여": 7, "진동폭발": 7})
    out = {}
    for nm, b in (("none", []), ("rain", [(9055, 2)]), ("rain+force", [(9055, 2), (9092, 2)])):
        g = GF.GiftRun(x, b, T, slot=3)
        out[nm] = sim.run_identity(x, {}, "boss", {}, seed=1, trials=20, gifts=g)["sim_boss_stg"]
    assert out["none"] < out["rain"] < out["rain+force"]


def test_sim_calls_on_amp_for_skill_amp_lines():
    p = os.path.join(ROOT, "data", "identities.json")
    if not os.path.exists(p):
        return
    xs = json.load(open(p, encoding="utf-8"))
    x = next(x for x in xs if any(sim.AMP_RE.search(GF.sdesc(s)) for s in x["skills"]))
    g = GF.GiftRun(x, [], collections.Counter(TREMOR5), slot=3)
    n = [0]
    f0 = g.on_amp

    def on_amp():
        n[0] += 1
        return f0()
    g.on_amp = on_amp
    sim.run_identity(x, {}, "boss", {}, seed=1, trials=10, gifts=g)
    assert n[0] > 0


# ── 개별 기프트 ──
def test_endless_bell_damage_for_every_non_ego_skill():
    """무진팔방종: 피해량 +(소모한 진동 횟수 + 적 진동 위력 + 5)% (최대 50%) 는 스킬 제한 없음 (E.G.O 만 제외)."""
    x = ident()
    g, me, tg = run(x, [(9167, 0)])
    g.turn_start(0)
    tg.add("Vibration", 20, 3)
    plain = x["skills"][3]
    assert abs(g.mods(plain, 0, {})["dmg"] - 0.25) < 1e-9
    ego = skill(9, "S3", "", ego=True)
    assert g.mods(ego, 0, {})["dmg"] == 0
    g.skill_use(x["skills"][0])
    g.left = 2
    g.after_clash(True, 2)
    assert me.get("Vibration", True) == 2   # 합 승리: 자신의 진동 횟수 증가 (스킬당 최대 3)


def test_pocketwatch_p_damage_only_when_clashing():
    x = ident()
    g, me, tg = run(x, [(9731, 0)])
    g.turn_start(0)
    me.state["속도"], tg.state["속도"] = 3, 6
    tg.add("Vibration", 30, 3)
    s = x["skills"][0]
    assert g.mods(s, 0, {})["dmg"] == 0
    assert g.post_clash(s, 0, 3)[0] == 0
    assert abs(g.post_clash(s, 2, 3)[0] - 0.3) < 1e-9


def test_capo_bonus_not_capped_by_burst_count():
    """카포를 위하여: 분노 공명 4 이상 탄환 소모 적중 피해량 +30% 는 적중마다 (전에는 턴당 첫 두 적중만)."""
    x = ident()
    x["skills"][0]["desc_kr"] = "[사용시] [탄환] 1 소모"
    x2 = dict(x)
    # 분노 공명 4 이상: 출전 7명 모두 손패에 분노 스킬 (2026-12-11 공명 확률은 팀 T 의 손패 확률로, giftval.HAND)
    g, me, tg = run(x2, [(9828, 0)], T=dict(TREMOR5, **{"패:분노:1.000": 7}), slot=1)
    g.turn_start(0)
    s = x["skills"][0]
    g.skill_use(s)
    got = [g.coin_hit(s, i, True, False, 100.0)[0] for i in range(4)]
    assert got == [30.0] * 4


def test_one_more_glass_refunds_special_charge_and_own_tremor_only():
    """한 잔 더!: 소모한 횟수 절반을 그 인격의 충전 자원으로, [진동]은 자신의 진동 횟수를 소모한 스킬만."""
    x = ident()
    g, me, tg = run(x, [(9254, 0)], alias="보존")
    s3 = x["skills"][2]
    g.skill_use(s3)
    g.spent = {"보존": 4, "Vibration": 3}
    g.attack_end(s3)
    assert me.get("보존", True) == 2 and me.get("Vibration", True) == 1
    s1 = x["skills"][0]
    g.skill_use(s1)
    g.spent = {"Vibration": 4}
    g.attack_end(s1)
    assert me.get("Vibration", True) == 1


def test_made_to_order_gives_own_tremor_count_at_stage_start():
    x = ident()
    g, me, tg = run(x, [(9407, 0)], slot=3)
    assert me.get("Vibration", True) == 3
    g2, me2, _ = run(x, [(9407, 0)], slot=2)
    assert me2.get("Vibration", True) == 0


def test_silver_case_not_for_burst_only_skill():
    """은빛 시계 케이스: 진동을 부여하는 공격 스킬만 +10% (진동 폭발만 있는 스킬은 아님), 폭우 폭발로 횟수 2 를 주지 않음."""
    x = ident()
    g, me, tg = run(x, [(9721, 0), (9055, 0)])
    g.turn_start(0)
    assert abs(g.mods(x["skills"][0], 0, {})["dmg"] - 0.1) < 1e-9
    assert g.mods(x["skills"][1], 0, {})["dmg"] == 0
    g.turn_end(0)
    assert not tg.next.get("Vibration")
