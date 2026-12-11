"""호흡 기프트 (2026-12-07 호흡 기프트 점검 뒤 고친 것): 캐스크 스피리츠 버림, 물 속의 달 인원, 해진 삿갓 배율, 기쁜 봉제인형 마비,
낡은 목각 인형 팀 공유, 네잎클로버 팀 1회, 지령의 보살핌 3회, 애달픈 날숨, 오랏줄, 근접 전술 교본, 모든 악의 끝 부정 효과 +1, 복주머니 추억 몫."""
import collections
import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import giftval as GV  # noqa: E402
import sim  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def skill(sid, sl, desc="", breath=False, sin="우울", coins=3, op="ADD", power=3, kw=()):
    return {"id": sid, "slot": sl, "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": 1, "atk_type_kr": "참격", "sin_kr": sin,
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins,
            "coins": [{"op": op, "power": power, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [{"keyword": "Breath", "side": "self", "script": "", "when": "skill"}] if breath else [], "keywords_kr": list(kw), "desc_kr": desc}


def breath_ident(assoc=("검계",), op="ADD"):
    sks = [skill(1, "S1", breath=True, op=op), skill(2, "S2", "[사용시] [출혈] 2 부여", op=op, kw=("출혈",)), skill(3, "S3", breath=True, op=op)]
    return {"id": 1, "title_kr": "시험", "sinner_kr": "이상", "skills": sks, "extra_skills": [], "defense_skills": [], "passives": [],
            "associations_kr": list(assoc)}


def run(x, bundle, T=None, slot=3, ta=None, seed=0):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {"호흡획득": 7}), slot=slot, team_assoc=ta or {})
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(seed))
    return g, me, tg


def test_worn_hat_adds_to_crit_multiplier():
    """해진 삿갓 "치명타로 가하는 피해량이 1.5배 증가": 사용자 확인 규칙대로 1.2배에 더해 2.7배, 명경지수 ++ 와 같이면 2.5 + 1.5 = 4.0배."""
    x = breath_ident()
    g, me, tg = run(x, [(9719, 0)], ta={"검계": 3})
    assert abs(g.static(x["skills"][0], True) - 2.7) < 1e-9
    g, me, tg = run(x, [(9719, 0), (9070, 2)], ta={"검계": 3})
    assert abs(g.static(x["skills"][0], True) - 4.0) < 1e-9
    g, me, tg = run(breath_ident(assoc=("림버스 컴퍼니",)), [(9719, 0)], ta={"검계": 3})
    assert abs(g.static(x["skills"][0], True) - 1.2) < 1e-9   # 검계 아닌 인격은 참격 +50% 만


def test_cask_discards_lowest_skill_above_40():
    """캐스크 스피리츠: 턴 종료 [호흡] 위력 40 초과면 15 소모하고 손에 남은 가장 낮은 스킬 1개 버림 (턴당 1회)."""
    x = breath_ident()
    g, me, tg = run(x, [(9180, 0)], T={"호흡획득": 5})
    me.add("Breath", 50, 5)
    g.turn_start(0)
    g.turn_end(0)
    assert me.get("Breath") == 50 - 1 - 15   # 엔젤스 컷 1 (위력 20 초과 -> 횟수) 뒤 15 소모
    assert g.take_drop() and not g.take_drop()
    me.st["Breath"][0] = 40
    g.turn_start(1)
    g.turn_end(1)
    assert not g.take_drop()   # 40 초과가 아님 (엔젤스 컷으로 39)
    g, me, tg = run(x, [(9180, 0)], T={"호흡획득": 4})
    me.add("Breath", 50, 5)
    g.turn_end(0)
    assert not g.take_drop() and me.get("Breath") == 50   # 호흡 인격 5인 미만이면 캐스크 전체가 꺼짐


def test_sim_drops_card_from_hand():
    """sim.run_identity 가 take_drop 이 참이면 손에 남은 가장 낮은 스킬을 버린다: 버림이 있으면 스킬 1 을 덜 쓴다."""
    p = os.path.join(ROOT, "data", "identities.json")
    x = next(i for i in json.load(open(p, encoding="utf-8")) if i["id"] == 10115)
    use = {}
    for drop in (False, True):
        g = GF.GiftRun(x, [], collections.Counter({"호흡획득": 7}))
        g.take_drop = (lambda: True) if drop else (lambda: False)
        n = collections.Counter()
        g.skill_use = (lambda f: (lambda s: (n.update([s.get("slot")]), f(s))[1]))(g.skill_use)
        sim.run_identity(x, {}, "boss", {}, seed=1, trials=40, gifts=g)
        use[drop] = n["S1"] / max(1, sum(n.values()))
    assert use[True] < use[False]


def test_moon_in_water_counts_each_identity_once():
    """물 속의 달: 파열·호흡 둘 다 가진 인격은 한 명. 7명 모두 둘 다면 편성 12명 -> 10% + 12 x 3% = 46% (전에는 24명으로 82%)."""
    x = breath_ident()
    assert GV.ident_attr(x)["파열호흡"] == 1
    g, me, tg = run(x, [(9804, 0)], T={"파열부여": 7, "호흡획득": 7, "파열호흡": 7})
    tg.add("Burst", 20, 1)
    assert abs(g._sum("crit", x["skills"][0]) - 0.46) < 1e-9


def test_happy_doll_paralysis_for_all_minus_coin():
    """기쁜 봉제인형: 모든 스킬이 빼기 코인인 아군은 [마비] 5 -> 코인 값 0 (앞면이어도 위력이 안 깎임). 더하기 코인 인격은 그대로."""
    for op, want in (("SUB", -3), ("ADD", 0)):
        x = breath_ident(op=op)
        g, me, tg = run(x, [(9765, 0)])
        g.turn_start(0)
        s = x["skills"][0]
        g.skill_use(s)
        assert g.mods(s, 0, {})["coin"] == want, op


def test_old_doll_debuff_shared_with_team():
    """낡은 목각 인형 ++: 편성 1~3번이 건 [방어 레벨 감소] 는 대상 하나라 4번 이후도 받음 (앞자리 팀원 1명당 2.5, 가정)."""
    x = breath_ident()
    g, me, tg = run(x, [(9129, 2)], slot=5)
    g.turn_start(0)
    assert tg.get("방어 레벨 감소") == 0
    g.turn_start(1)
    assert tg.get("방어 레벨 감소") == 8   # 3명 x 2.5
    g, me, tg = run(x, [(9129, 0)], slot=1)
    g.turn_start(1)
    assert tg.get("방어 레벨 감소") == 2   # 기본은 1·2번: 팀원 1명 x min(3, 2.5)
    assert "hit" in dict((k, v) for k, v in g.H.items() if v)


def test_four_leaf_clover_once_per_team_turn():
    """네잎클로버 "(턴 당 1회 발동)": 팀 전체 1회 -> 호흡 인격 7명 덱이면 이 인격이 받는 턴은 1/7 쯤."""
    x = breath_ident()
    got = 0
    for seed in range(700):
        g, me, tg = run(x, [(9056, 0)], seed=seed)
        g.turn_start(0)
        g.skill_use(x["skills"][0])
        g.coin_hit(x["skills"][0], 0, True, True, 10.0)
        got += bool(me.next.get("Breath"))
    assert 60 < got < 140


def test_mandate_care_needs_three_then_next_turn():
    """지령의 보살핌: 침잠으로 호흡을 누적 3회 얻은 다음 턴부터 크리티컬 피해 +30%."""
    x = breath_ident()
    g, me, tg = run(x, [(9218, 0)])
    s = x["skills"][1]
    for t in range(5):
        g.turn_start(t)
        g.skill_use(s)
        assert g._sum("crit", s) == (0.3 if t >= 4 else 0.0), t   # 1·2·3턴 시작에 얻음 -> 4턴부터
        g.cur = s
        g.on_add(g.raw, "Sinking", 2, 0, False)


def test_mournful_exhale_whole_skill_and_heads():
    """애달픈 날숨: 편성 5번 호흡 합 50 이상이면 그 스킬 (전투당 1회) 코인 앞면 고정·치명타 피해 +80% 가 모든 코인에. 이 문단은 인원 조건 없음."""
    x = breath_ident()
    g, me, tg = run(x, [(9796, 0)], slot=5, T={"호흡획득": 2})
    me.add("Breath", 30, 20)
    s = x["skills"][0]
    g.turn_start(0)
    g.skill_use(s)
    assert g.force_head(s) is None   # "합 승리 또는 일방 공격시": 합이 끝나기 전에는 아직 쓰지 않음
    g.post_clash(s, 1, 2)
    assert g.force_head(s) is True
    assert abs(g._sum("crit", s) - 0.8) < 1e-9 and abs(g._sum("crit", s) - 0.8) < 1e-9   # 두 번째 코인도
    g.turn_start(1)
    g.skill_use(s)
    g.post_clash(s, 0, 2)
    assert g.force_head(s) is None and g._sum("crit", s) == 0.0   # 전투당 1회
    xs = breath_ident(op="SUB")
    g, me, tg = run(xs, [(9796, 0)], slot=5, T={"호흡획득": 7})
    me.add("Breath", 30, 20)
    g.turn_start(0)
    g.skill_use(xs["skills"][0])
    g.post_clash(xs["skills"][0], 0, 2)
    assert g.force_head(xs["skills"][0]) is False   # 빼기 코인은 뒷면


def test_rope_bind_from_team():
    """오랏줄: 2턴째부터 대상에 [속박] 2 (팀이 턴당 2회), 모든 적 속박 -> 턴 시작 [호흡] 3."""
    x = breath_ident()
    g, me, tg = run(x, [(9274, 0)])
    g.turn_start(0)
    assert me.get("Breath") == 0
    g.turn_start(1)
    assert tg.get("속박") == 2 and me.get("Breath") == 3


def test_close_combat_manual_unspent_bullet():
    """근접 전술 교본: [탄환]을 쓸 수 있는 스킬에서 안 쓰면 다음 턴 [공격 위력 증가] 1."""
    x = breath_ident()
    x["skills"][1]["desc_kr"] = "[사용시] [탄환] 1 소모"
    g, me, tg = run(x, [(9771, 0)], T={"탄환": 1})
    s = x["skills"][1]
    assert g.tag(s, "탄환")
    for spent, want in (({}, 1), ({"탄환": 1}, 0)):
        me.next.clear()
        g.turn_start(0)
        g.skill_use(s)
        g.mods(s, 0, spent)
        g.attack_end(s)
        assert (me.next.get("공격 위력 증가") or [0])[0] == want, spent


def test_whale_heart_negative_effect_plus_one():
    """고래의 심장: 기본 스킬 크리티컬 앞면 적중 시 그 스킬이 거는 부정 효과 수치 +1 (턴당 1회)."""
    x = breath_ident()
    g, me, tg = run(x, [(9428, 0)])
    s = x["skills"][1]   # [출혈] 부여 스킬
    g.turn_start(0)
    g.skill_use(s)   # 첫 스킬 전 팀원 몫 횟수 감소가 끝난 뒤에 대상 [출혈]
    tg.add("Laceration", 3, 3)
    g.coin_hit(s, 0, True, True, 10.0)
    g.coin_hit(s, 1, True, True, 10.0)
    assert tg.get("Laceration") == 4   # 턴당 1회


def test_lucky_pouch_memory_part():
    """복주머니 마지막 문단: 전투 시작 시 무작위 아군 하나 [호흡] 3 (우울 보유 횟수 2) -> 호흡 인격 7명 덱이면 턴의 1/7 쯤."""
    x = breath_ident()
    got = 0
    for seed in range(700):
        g, me, tg = run(x, [(9098, 0)], seed=seed)
        g.turn_start(1)
        got += me.get("Breath") == 3 and me.get("Breath", True) == 2
    assert 60 < got < 140


def test_real_identities_run_with_breath_fixes():
    """실제 인격 몇 명이 고친 호흡 기프트를 다 들고 시뮬이 돈다 (훅 이름·인자 확인)."""
    p = os.path.join(ROOT, "data", "identities.json")
    xs = {x["id"]: x for x in json.load(open(p, encoding="utf-8"))}
    bundle = [(g, 2) for g in (9180, 9804, 9719, 9765, 9129, 9056, 9097, 9218, 9796, 9274, 9771, 9428, 9098, 9070)]
    for i in (10115, 10705, 10815):
        if i not in xs:
            continue
        g = GF.GiftRun(xs[i], bundle, collections.Counter({"호흡획득": 7, "파열호흡": 7, "탄환": 1}), slot=5, team_assoc={"검계": 3})
        r = sim.run_identity(xs[i], {}, "boss", sim.load_defs(), seed=1, trials=3, gifts=g)
        assert r and r["sim_total"] > 0
