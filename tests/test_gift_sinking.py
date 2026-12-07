"""침잠 기프트 (2026-12-07 침잠 기프트 점검 뒤 고친 것): 먹장구름 대기 포함·10인·-45, 미적 감각 정신력 조건, 비통이 맺힌 검 로쟈 전용,
남겨진 신탁 검지, 폭풍이 치는 언덕 와일드헌트 히스클리프 전용, 덮칠 파도 머나먼 별·[역류], 머나먼 별, 검은 악보 팀 소모, 분홍 꽃잎,
장엄 집중 전투, 흘러내린 엔케팔린, 가시밭길 위력 스킬, 기프트가 짚는 인격 이름 띄어쓰기."""
import collections
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import giftfx as GF  # noqa: E402
import sim  # noqa: E402


def skill(sid, sl, atk="관통", sin="우울", coins=2, op="ADD", desc="", buffs=(), name=None, kws=("침잠",)):
    return {"id": sid, "slot": sl, "name_kr": name or f"스킬{sid}", "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": 1,
            "atk_type_kr": atk, "sin_kr": sin, "tier": int(sl[1]) if sl[1:].isdigit() else 3, "base_power": 4, "coin_count": coins,
            "atk_weight": 1, "coins": [{"op": op, "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": list(buffs), "keywords_kr": list(kws), "desc_kr": desc}


POT = ({"keyword": "Sinking", "side": "enemy", "potency": 3, "count": 0},)
CNT = ({"keyword": "Sinking", "side": "enemy", "potency": 0, "count": 3},)


def ident(sks, assoc=(), iid=1, passives=()):
    return {"id": iid, "title_kr": "시험", "sinner_kr": "이상", "skills": sks, "extra_skills": [], "passives": list(passives),
            "associations_kr": list(assoc), "defense_skills": [{"def_type": "GUARD"}]}


def sink_ident(**kw):
    return ident([skill(1, "S1", buffs=POT, desc="[적중시] [침잠] 3 부여"), skill(2, "S2", buffs=CNT, desc="[적중시] [침잠] 횟수 3 증가"),
                  skill(3, "S3", buffs=POT, desc="[적중시] [침잠] 3 부여")], **kw)


def run(x, bundle, T=None, slot=3, ta=None, seed=0):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {"침잠부여": 5}), slot=slot, team_assoc=ta or {})
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(seed))
    return g, me, tg


def test_sinking_potency_tag_skips_count_only_skills():
    """"[침잠] 위력 또는 특수 침잠을 부여하는 스킬" (가시밭길): 횟수만 거는 스킬은 빠진다."""
    x = sink_ident()
    t = {s["id"]: GF.skill_tags(s) for s in x["skills"]}
    assert "침잠" in t[1] and "침잠위력" in t[1]
    assert "침잠" in t[2] and "침잠위력" not in t[2]


def test_storm_cloud_counts_bench_and_10_tier():
    """먹장구름: 6인·10인은 대기 인원 포함 (giftsim 이 넣은 편성 12명 수), 10인이면 코인 위력 +1, 대상 정신력 -45 면 +10%."""
    x = sink_ident()
    s1 = x["skills"][0]
    out = {}
    for n12 in (5, 6, 10):
        g, me, tg = run(x, [(9211, 0)], T={"침잠부여": 5, GF.FORMED + "침잠부여": n12})
        tg.add("Sinking", 20, 20)   # 위력 + 횟수 30 이상, 정신력 10 - 1.5 x 20 = -20
        g.turn_start(0)
        g.skill_use(s1)
        out[n12] = g.mods(s1, 0, {})
    assert out[5]["dmg"] == out[6]["dmg"] - 0.2
    assert out[6]["coin"] == out[5]["coin"] and out[10]["coin"] == out[6]["coin"] + 1
    g, me, tg = run(x, [(9211, 0)], T={"침잠부여": 5, GF.FORMED + "침잠부여": 6})
    tg.add("Sinking", 40, 20)   # 정신력 -45
    g.turn_start(0)
    g.skill_use(s1)
    assert abs(g.mods(s1, 0, {})["dmg"] - out[6]["dmg"] - 0.1) < 1e-9
    # 단독 맥락 (편성 수 없음): 출전 5명 x 12/7 = 8.6 -> 6인은 맞고 10인은 아님
    g, me, tg = run(x, [(9211, 0)], T={"침잠부여": 5})
    assert 6 <= g.on[9211] < 10


def test_aesthetic_sense_needs_low_sp_and_extra_10_only_then():
    """미적 감각: 대상 정신력 조건 (기본 -25 이하, + 이상 0 미만)일 때만 피해량, 침잠 스킬 +10% 도 그때만."""
    x = sink_ident()
    s1 = x["skills"][0]
    for lv, pot, want in ((2, 0, 0.0), (2, 10, 0.6), (0, 10, 0.0), (0, 30, 0.45)):
        g, me, tg = run(x, [(9065, lv)])
        g0, _, tg0 = run(x, [])
        if pot:
            tg.add("Sinking", pot, 5)
            tg0.add("Sinking", pot, 5)
        g.turn_start(0)
        g0.turn_start(0)
        d = g.mods(s1, 0, {})["dmg"] - g0.mods(s1, 0, {})["dmg"]
        assert abs(d - want) < 1e-9, (lv, pot, d)


def test_grief_sword_tsp_and_rodion_tears():
    """비통이 맺힌 검: 대상 정신력 -20 이하면 [침잠] 우울 피해 (절반 확률 아님). 눈물로 벼려낸 검 로쟈(10913)는 [깊은 눈물]을 소모한
    기본 스킬의 마지막 코인 적중 때 그 코인 피해의 (소모량)% 를 더."""
    x = sink_ident()
    s1 = x["skills"][0]
    g, me, tg = run(x, [(9296, 0)])
    g.turn_start(0)
    tg.add("Sinking", 10, 40)   # 정신력 10 - 15 = -5: 조건 밖
    g.skill_use(s1)
    g.mods(s1, 0, {})
    assert g.coin_hit(s1, 0, True, False, 10.0)[1] == 0
    tg.add("Sinking", 10, 0)   # -20
    g.skill_use(s1)
    g.mods(s1, 0, {})
    c = tg.get("Sinking", True)
    assert g.coin_hit(s1, 0, True, False, 10.0)[1] == 20 + c / 2   # 위력 20 + 관통이라 (횟수/2)
    g.skill_use(s1)
    g.mods(s1, 0, {})
    assert g.coin_hit(s1, 0, True, False, 10.0)[1] > 0               # 같은 스킬을 잇달아 써도 스킬마다 1회
    assert g.coin_hit(s1, 1, True, False, 10.0)[1] == 0
    r = ident([skill(1, "S1"), skill(2, "S2"), skill(3, "S3")], iid=10913)
    g, me, tg = run(r, [(9296, 0)])
    g.turn_start(0)
    s2 = r["skills"][1]
    g.skill_use(s2)
    spent = {"깊은 눈물": 5}
    g.mods(s2, 0, spent)
    assert g.coin_hit(s2, 0, True, False, 100.0)[1] == 0          # 첫 코인은 아님
    assert abs(g.coin_hit(s2, 1, True, False, 100.0)[1] - 5.0) < 1e-9


def test_oracle_index_gets_grace_and_unseal():
    """남겨진 신탁 [검지 전용]: 처음 등장 때 [지령의 가호] 6, [해금]을 쓰는 인격은 [해금 - II]. 정의문을 안 쓰는 인격은 공격 레벨 +2 를 직접."""
    p_ = [{"name_kr": "지령", "desc_kr": "턴 종료 시 [지령의 가호]가 3/6/9이면, [해금 - I]/[해금 - II]/[해금 - III] 얻음"}]
    g, me, tg = run(sink_ident(assoc=("검지",), passives=p_), [(9257, 0)])
    assert me.get("지령의 가호") == 6 and me.get("해금 - II") == 1
    g2, me2, _ = run(sink_ident(assoc=("검지",)), [(9257, 0)])
    g3, me3, _ = run(sink_ident(), [(9257, 0)])
    s1 = sink_ident()["skills"][0]
    assert g2.mods(s1, 0, {})["lvl"] == g3.mods(s1, 0, {})["lvl"] + 2
    assert me3.get("지령의 가호") == 0


def test_crashing_wave_backflow_and_far_star():
    """덮칠 파도: 턴 시작 [역류] +1 (최대 3), 적중마다 [역류] 만큼 [침잠] 위력, 정신력 -30 이하면 턴 종료 (침잠 x 역류) 출전 몫 피해.
    재료 머나먼 별 몫: 정신력은 턴 종료에 5 (적중 때가 아님)."""
    x = sink_ident()
    s1 = x["skills"][0]
    g, me, tg = run(x, [(9176, 0)], T={"침잠부여": 5})
    me.sp = 0
    tg.add("Sinking", 10, 10)
    g.turn_start(0)
    assert g.v["wave"] == 1
    g.skill_use(s1)
    g.mods(s1, 0, {})
    p0 = tg.get("Sinking")
    g.coin_hit(s1, 0, True, False, 10.0)
    assert tg.get("Sinking") == p0 + 1
    sp_hit = me.sp
    kw = g.turn_end(0)
    assert me.sp > sp_hit   # 머나먼 별 정신력은 턴 종료에
    assert kw > 0            # 대상 정신력 = 10 - 1.5 x 위력 <= -30
    for t in (1, 2, 3):
        g.turn_start(t)
    assert g.v["wave"] == 3


def test_far_star_full_sp_works_for_any_basic_attack():
    """머나먼 별: 턴 시작 정신력 45 면 침잠 스킬이 아닌 기본 공격 스킬도 [침잠] 발동마다 횟수 2 (턴 2회)."""
    x = ident([skill(1, "S1", kws=(), buffs=()), skill(2, "S2", kws=()), skill(3, "S3", kws=())])
    s1 = x["skills"][0]
    g, me, tg = run(x, [(9125, 0)], T={})
    me.sp = 45
    tg.add("Sinking", 5, 5)
    g.turn_start(0)
    g.skill_use(s1)
    g.mods(s1, 0, {})
    c0 = tg.get("Sinking", True)
    g.coin_hit(s1, 0, True, False, 5.0)
    g.coin_hit(s1, 1, True, False, 5.0)
    g.coin_hit(s1, 1, True, False, 5.0)
    assert tg.get("Sinking", True) == c0 + 4


def test_black_score_does_not_count_mate_cuts_twice():
    """검은 악보: 팀 소모 = 자기 적중 소모 x 7. 팀원 몫 감소(_mates_cut)는 세지 않는다."""
    x = sink_ident()
    g, me, tg = run(x, [(9096, 0)], T={"침잠부여": 5})
    tg.add("Sinking", 20, 30)
    g.turn_start(0)
    g.mate_cut = {"Sinking": (3.0, 0.0)}
    g._mates_cut(0)
    tg.tick("Sinking", 2)    # 자기 적중 2
    g.mate_pre = True
    g.mate_cut = {}
    g.turn_end(0)
    assert g.v[("sk_used", 9096)] == 14


def test_wild_hunt_heathcliff_storm_hill():
    """폭풍이 치는 언덕 [와일드헌트 히스클리프 전용]: 턴 시작 [듀라한]이 없으면 얻고 ([관] 5 이상 2), [관] 2배,
    '비탄하고, 애탄하며, 파탄하라' 정신력 15 더 (-40 아래로는 안 내려감), [우레]."""
    wail = skill(5, "S3", name="비탄하고, 애탄하며, 파탄하라")
    h = ident([skill(1, "S1"), skill(2, "S2"), skill(3, "S3")], assoc=("와일드헌트", "워더링하이츠"), iid=10710)
    h["extra_skills"] = [wail]
    g, me, tg = run(h, [(9301, 0)], ta={"와일드헌트": 1, "워더링하이츠": 1})
    me.add("관", 5)
    g.turn_start(0)
    assert me.get("듀라한") == 2
    g.skill_use(wail)
    me.add("관", 1)
    assert me.get("관") == 7
    me.sp = -30
    o = g.mods(wail, 0, {})
    assert me.sp == -40
    assert o["coin"] >= 1   # [우레] 1
    g0, me0, _ = run(ident([skill(1, "S1")], assoc=("에드가 가문",)), [(9301, 0)], ta={"와일드헌트": 1})
    g1, me1, _ = run(ident([skill(1, "S1")], assoc=("에드가 가문",)), [(9301, 0)], ta={})
    s = g0.ident["skills"][0]
    assert g0.mods(s, 0, {})["coin"] == g1.mods(s, 0, {})["coin"] + 1


def test_petals_per_ten_and_tburst():
    """분홍 꽃잎: 10당 피격 시 [침잠] 횟수 1 (꽃잎 20 이면 2), 진동 폭발 때 (침잠 + 꽃잎)/5."""
    x = sink_ident()
    s1 = x["skills"][0]
    g, me, tg = run(x, [(9238, 0)])
    tg.add("Sinking", 10, 5)
    g.turn_start(0)
    g.v["petal"] = 20
    g.skill_use(s1)
    g.mods(s1, 0, {})
    c0 = tg.get("Sinking", True)
    g.coin_hit(s1, 0, True, False, 5.0)
    assert tg.get("Sinking", True) == c0 + 2
    assert abs(g.tburst_dmg() - (tg.get("Sinking") + g.v["petal"]) / 5) < 1e-9


def test_grandeur_focus_variant():
    """장엄: 집중 전투는 [침잠] 4/5/5, 인격 턴 1회. 피해를 입혀야 발동."""
    x = sink_ident()
    s1 = x["skills"][0]
    g, me, tg = run(x, [(9124, 0)], slot=1)
    g.v["focus"] = True
    tg.add("Sinking", 10, 10)
    g.turn_start(0)
    g.skill_use(s1)
    g.mods(s1, 0, {})
    g.coin_hit(s1, 0, True, False, 0.0)
    p0 = tg.get("Sinking")
    g.attack_end(s1)
    assert tg.get("Sinking") == p0   # 피해 0
    g.skill_use(s1)
    g.coin_hit(s1, 0, True, False, 5.0)
    g.attack_end(s1)
    assert tg.get("Sinking") == p0 + 4
    g.skill_use(s1)
    g.coin_hit(s1, 0, True, False, 5.0)
    g.attack_end(s1)
    assert tg.get("Sinking") == p0 + 4   # 턴 1회


def test_gift_identities_ignore_spacing():
    """기프트가 짚는 인격: 인격 이름 '로보토미 E.G.O:: 눈물로 벼려낸 검' 과 기프트 설명 '…E.G.O::눈물로…' 를 띄어쓰기 없이 맞춘다."""
    G = {g["id"]: g for g in json.load(open(os.path.join(ROOT, "data", "gifts.json"), encoding="utf-8"))["gifts"]}
    assert 10913 in G[9296]["identities"]
    assert 10816 in G[9284]["identities"]
