"""2026-12-10 패치 새 인격: 꺾쇠 소속 글자 유지, 수치, 메커니즘 스크립트.

처음엔 공식 원본에 없어 manual/static 에 손으로 넣었고(연심 저장소 12/10 게임 데이터), 2026-12-21 공식 원본(openlethe 83f5838)에
모두 올라와 손 입력을 지웠다. 인격·E.G.O 기본 수치는 손 입력과 공식이 같았고, 기프트는 테마팩·하드 전용이 공식 값으로 바뀌었다."""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import build  # noqa: E402
import sim  # noqa: E402
import mech as MX  # noqa: E402

IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}
EGOS = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8"))}


def _cx():
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    return MX.Ctx(me, tg, random.Random(1))


def test_clean_text_keeps_angle_names():
    # 전에는 꺾쇠 안이 영문자로 시작하면 태그로 보고 지웠다 ("<H사> 소속" -> "소속")
    assert build.clean_text("<style=\"highlight\">[WhenUse]</style> <H사> 소속 아군", {"WhenUse": "사용시"}) == "[사용시] <H사> 소속 아군"
    assert build.clean_text("<E.G.O> 장비 <noparse>피해량 증가</noparse>", {}) == "<E.G.O> 장비 피해량 증가"
    assert build.clean_text("<color=#7d7d7d><s>동부십검</s></color>", {}) == "동부십검"


def test_1210_identities_from_official_source():
    m, s = IDS[10516], IDS[11018]
    assert not m.get("manual") and not s.get("manual")   # 12/21 부터 공식 원본 (손 입력 수치와 같음)
    assert int(m["hp_base"] + 65 * m["hp_per_level"]) == 271 and int(s["hp_base"] + 65 * s["hp_per_level"]) == 268
    assert m["stagger_thresholds"] == [50] and s["stagger_thresholds"] == [60]
    assert s["resist"] == {"SLASH": 0.5, "PENETRATE": 2, "HIT": 1}
    jin = next(x for x in s["extra_skills"] if x["id"] == 1101805)
    assert (jin["base_power"], [c["power"] for c in jin["coins"]], jin["coins"][0]["unbreakable"], jin["atk_weight"]) == (12, [14], True, 3)
    assert [p["condition"]["req"][0]["num"] if p["condition"] else None for p in s["passives"] + s["support_passives"]] == [None, 2, 5]
    assert any("<H사>" in p["desc_kr"] for p in m["passives"])


def test_1210_ego_from_official_source():
    # 오혈읍루 이스마엘: 각성 8 +6 x2, 침식 14 -3 x3, 자원 탐식 6·우울 2·질투 2 (손 입력·위키 사본 값과 공식 원본이 같음)
    e = EGOS[20811]
    assert not e.get("manual") and e["grade"] == "WAW" and e["cost_kr"] == {"탐식": 6, "우울": 2, "질투": 2}
    a, c = e["awakening"], e["corrosion"]
    assert (a["base_power"], [(x["op"], x["power"], x["unbreakable"]) for x in a["coins"]], a["offense_correction"], a["sp_cost"]) == (8, [("ADD", 6, True)] * 2, 2, 10)
    assert (c["base_power"], [(x["op"], x["power"], x["unbreakable"]) for x in c["coins"]], c["offense_correction"], c["sp_cost"]) == (14, [("SUB", 3, True)] * 3, 4, 25)
    assert a["sin_kr"] == "탐식" and a["atk_type_kr"] == "관통" and "파열" in a["keywords_kr"]
    assert e["resist"]["VIOLET"] == 0.5   # 공식 원본·연심 저장소 게임 데이터 (위키 읽기 0.75 는 틀렸음)


def test_1210_gifts_from_official_source():
    # 12/10 새 거울 던전 기프트: 공식 원본으로 등급·속성·가격, 직접 평가 행도 있음.
    # 손 입력(연심 저장소) 때는 6호선 테마팩 1525~1529 전용으로 넣었지만 공식 테마팩의 전용 풀(specificEgoGiftPool)은 비어 있고
    # 현재 드롭 풀에만 있다 -> 테마팩 없음 (12/21).
    G = {g["id"]: g for g in json.load(open(os.path.join(ROOT, "data", "gifts.json"), encoding="utf-8"))["gifts"]}
    got = {i: (G[i]["tier"], G[i]["keyword"], G[i]["sin"], G[i]["price"], G[i]["themes"], G[i]["current"], bool(G[i].get("manual"))) for i in range(9303, 9308)}
    assert got[9303] == ("4", "범용", "탐식", 400, [], True, False)
    assert got[9305][2:5] == ("오만", 401, []) and got[9307][2:5] == ("질투", 404, [])
    assert not any(G[i]["hard_only"] for i in range(9303, 9308))
    rev = {json.loads(l)["id"] for l in open(os.path.join(ROOT, "data", "gift_review.jsonl"), encoding="utf-8") if l.strip()}
    assert set(range(9303, 9308)) <= rev


def test_10516_poison_ledger_feeds_heat():
    m, cx = MX.get(10516), _cx()
    m.setup(cx)
    m.turn_start(cx)
    s3 = next(x for x in IDS[10516]["skills"] if x["id"] == 1051603)
    m.coin_hit(cx, s3, 3, True, False)   # C4: 대상의 [주살【독】] 1 감소(없음) -> [주살【독】] 부여 5
    assert cx.tg.get("주살【독】") == 5 and cx.me.get(m.HEAT) == 0
    m.coin_hit(cx, s3, 3, True, False)   # 1 감소 -> 4, [패사암야] 1
    assert cx.tg.get("주살【독】") == 4 and cx.me.get(m.HEAT) == 1
    cx.tg.add("Burst", 3)
    m.coin_hit(cx, s3, 2, True, True)    # C3 크리티컬 1 감소 + 정의 크리티컬 파열 발동 1 감소
    assert cx.tg.get("주살【독】") == 2 and cx.me.get(m.HEAT) == 3
    cx.me.add("Breath", 0, 5)
    m.turn_end(cx)                       # 전투 종료 시 호흡 횟수만큼 (최대 3)
    assert cx.me.get(m.HEAT) == 6


def test_11018_discard_sip_and_drunk():
    m, cx = MX.get(11018), _cx()
    gone = []
    cx.discard = lambda c: (cx.hand.remove(c), gone.append(c))
    m.setup(cx)
    m.turn_start(cx)
    assert cx.me.get(m.SWORD) == 1
    sk = {x["slot"]: x for x in IDS[11018]["skills"] if x["slot"] in ("S1", "S2", "S3")}
    cx.hand = [sk["S1"]]
    m.skill_use(cx, sk["S2"])            # 손에 남은 S1 이 버려짐: [호흡] 2, [한 모금(眞)] 3
    assert cx.me.get(m.SIP) == 3 and cx.me.get("Breath") == 2 and gone == [sk["S1"]] and cx.hand == []
    cx.hand = [sk["S2"]]
    m.skill_use(cx, sk["S3"])            # '버려지면' 효과는 턴당 1회 (버림 자체는 늘)
    assert cx.me.get(m.SIP) == 3 and gone[-1] is sk["S2"]
    cx.turn = 1
    cx.me.state["먼저 치는 팀원"] = 1  # 가장 왼쪽 슬롯은 자신의 슬롯 중 가장 왼쪽: 더 빠른 팀원이 있어도 발동 (2026-12-11 Gemini 가정 검토)
    cx.hand = [sk["S2"]]
    m.skill_use(cx, sk["S3"])            # S2 버림: [한 모금(眞)] 4
    assert cx.me.get(m.SIP) == 7 and cx.hand == []
    jin = next(x for x in IDS[11018]["extra_skills"] if x["id"] == 1101805)
    cx.turn, cx.hand = 3, [sk["S1"]]
    m.skill_use(cx, jin)                 # '진 - 진진종참'에는 [버림] 줄이 없음
    assert cx.hand == [sk["S1"]]
    cx.me.st[m.SIP] = [11, 0]
    m._sip(cx, 4)
    assert cx.me.get(m.SIP) == 12        # 최댓값 12
    m.turn_start(cx)
    assert cx.me.get(m.DRUNK) == 1 and cx.me.get(m.SIP) == 4


def test_11018_discard_refills_hand_in_sim():
    # 버린 스킬은 손에서 빠져 다음 턴에 2장을 새로 뽑으므로 스킬 3 이 덱 순환당 더 자주 나온다 (2026-12-11 다시 잼)
    import collections
    m = MX.get(11018)
    seen, orig = collections.Counter(), m.skill_use
    def spy(cx, s):
        seen["S3" if s["id"] in (1101803, 1101805, 1101806) else "other"] += 1
        return orig(cx, s)
    m.skill_use = spy
    try:
        defs = sim.load_defs()
        sim.run_identity(IDS[11018], {}, "boss", defs, seed=11018, trials=40)
    finally:
        m.skill_use = orig
    assert seen["S3"] / (seen["S3"] + seen["other"]) > 0.25   # 버림 없이 손에 두면 약 1/6


def test_11018_text_rewrites():
    ident = json.loads(json.dumps(IDS[11018]))
    MX.get(11018).TEXT(ident)
    s2 = next(x for x in ident["skills"] if x["slot"] == "S2")
    assert "[정신 각성[취기]]가 있으면, 크리티컬 피해량 +20%" in s2["desc_kr"]
    assert "버려지면" not in s2["desc_kr"] and "3 이상 높으면, 합 위력 +1" in s2["desc_kr"] and "피해량 +20%" in s2["desc_kr"]
    s3 = next(x for x in ident["skills"] if x["id"] == 1101803)
    assert all(c["unbreakable"] for c in s3["coins"])
    jin = next(x for x in ident["extra_skills"] if x["id"] == 1101805)
    assert any("피해량 +50%" in l_ for l_ in jin["coins"][0]["desc_kr"]) and "피해량 +60%" in jin["desc_kr"]


def test_paju_rupture_effect_and_keyword_identity():
    # [파주] "파열 효과로 받는 피해량 +10%" 는 파열 피해에만, "파열 인격 또는 호흡 인격에게 받는 피해량 +10%" 는 키워드 인격에게 (2026-12-11)
    defs = sim.load_defs()
    fx = sim.tg_state_fx(defs)
    tg = sim.Unit({}, is_tg=True)
    tg.add("파주", 1)
    assert abs(sim.tg_kw_bonus(fx, tg, "Burst") - 0.1) < 1e-9 and sim.tg_kw_bonus(fx, tg, "Laceration") == 0
    s = {"sin_kr": "오만", "atk_type_kr": "참격"}
    assert abs(sim.tg_bonus(fx, IDS[11018], s, tg)[0] - 0.1) < 1e-9
    other = next(i for i in IDS.values() if not {"파열", "호흡"} & set(i.get("keywords_kr") or ()))
    assert sim.tg_bonus(fx, other, s, tg)[0] == 0


# ── 절차탁춘 복각 기프트 9308~9313 (2026-12-11 사용자 "절차탁준 복각 에깊 반영되어있는지 봐바") ──
import collections  # noqa: E402
import giftfx as GF  # noqa: E402
import giftreg as GR  # noqa: E402


def _gr(iid, gift, ta=None, T=None):
    x = IDS[iid]
    g = GF.GiftRun(x, [(gift, 0)], collections.Counter(T or {}), slot=3, team_assoc=ta or {})
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(1))
    me.state["속도"], tg.state["속도"] = 5, 5
    g.turn_start(0)
    return g, me, tg, {s["id"]: s for s in x["skills"] + x.get("extra_skills", [])}


def test_bokgak_gifts_data():
    G = {g["id"]: g for g in json.load(open(os.path.join(ROOT, "data", "gifts.json"), encoding="utf-8"))["gifts"]}
    # 12/21 공식 원본: 9308~9312 는 nonAcquireableInEasyIds(하드 전용)에 있고 9313 은 없다 (손 입력 때는 거꾸로 9313 만 하드 전용으로 둠).
    for i in range(9308, 9313):
        assert G[i]["tier"] == "3" and G[i]["current"] and G[i]["themes"] == ["절차탁춘 BokGak"] and G[i]["hard_only"] and not G[i].get("manual")
    assert [G[i]["keyword"] for i in range(9308, 9314)] == ["파열", "파열", "진동", "호흡", "호흡", "파열"]
    assert not G[9313]["hard_only"] and G[9313]["current"] and sorted(G[9313]["themes"]) == ["넘쳐흐른 탐식", "파죽지세"]
    assert G[9819]["themes"] == ["절차탁춘", "절차탁춘 BokGak"]   # 원래 절차탁춘 전용 기프트도 복각 테마팩에서 나옴
    assert G[9312]["identities"] == [11018] and 10516 in G[9311]["identities"]
    rev = {json.loads(l)["id"] for l in open(os.path.join(ROOT, "data", "gift_review.jsonl"), encoding="utf-8") if l.strip()}
    assert set(range(9308, 9314)) <= rev and set(range(9308, 9314)) <= set(GR.REG)


def test_bokgak_speed_h_and_leader():
    g, me, tg, S = _gr(11018, 9308, ta={"H사": 5})
    me.state["속도"] = 9
    o = g.mods(S[1101803], 0, {})   # 진진종참: 오만 3코인 S3
    assert abs(o["dmg"] - (0.3 + 0.5 / 3 + 0.2)) < 1e-9
    o = g.mods(S[1101805], 0, {})   # 진 - 진진종참 (S3 강화, 1코인)
    assert abs(o["dmg"] - (0.3 + 0.5 + 0.2)) < 1e-9
    o = g.mods(S[1101801], 0, {})
    assert abs(o["dmg"] - 0.3) < 1e-9 and o["coin"] == 0   # 싱클레어는 필두가 아님
    g, me, tg, S = _gr(10516, 9308, ta={"H사": 4})
    o = g.mods(S[1051601], 0, {})
    assert o["dmg"] == 0 and o["coin"] == 1   # 느리고 H사 4명: 필두 코인 위력 +1 만


def test_bokgak_red_fan_ishmael():
    g, me, tg, S = _gr(10812, 9309)
    tg.state["부정 효과+"] = 6
    o = g.mods(S[1081202], 0, {})
    assert abs(o["dmg"] - 0.2) < 1e-9 and o["final"] == 2   # 4코인: 8/4
    tg.add("Burst", 20, 10)
    g.mate_pre = True   # 팀원 소모(_mates_cut)를 빼고 본다
    g.skill_use(S[1081203])   # 적춘 (1코인)
    assert g.coin_hit(S[1081203], 0, True, False, 50.0)[0] == 50.0
    g, me, tg, S = _gr(10115, 9309)   # 다른 인격은 6개 미만이면 없음
    assert g.mods(next(iter(S.values())), 0, {})["dmg"] == 0


def test_bokgak_bottle_sinclair_and_crit():
    g, me, tg, S = _gr(11018, 9312, T={"호흡획득": 5})
    assert me.get("정신 각성[취기]") == 1   # 첫 등장
    tg.add("Burst", 15, 1)
    assert g.mods(S[1101802], 0, {})["final"] == 2   # 3코인: 8/3 버림
    g.skill_use(S[1101801])
    g.coin_hit(S[1101801], 0, True, True, 10.0)
    g.turn_start(1)
    assert abs(g.static(S[1101801], True) - (1.2 + (0.2 if GF.GiftRun.tag(g, S[1101801], "파열") else 0.1))) < 1e-9


def test_bokgak_seven_badge():
    g, me, tg, S = _gr(10115, 9313)
    tg.add("Burst", 60, 1)
    assert g.mods(next(iter(S.values())), 0, {})["clash"] == 2
    g, me, tg, S = _gr(10102, 9313, ta={"세븐 협회": 4})
    tg.add("Burst", 30, 7)
    o = g.mods(next(s for s in S.values() if s.get("slot") == "S1"), 0, {})
    assert (o["clash"], o["final"], o["coin"], o["dmg"]) == (4, 2, 2, 0.0)   # 내성 취약이 아니면 +70% 없음


def test_bokgak_snake_scarf_poison():
    g, me, tg, S = _gr(10912, 9311)
    me.add("사완", 3)
    g.turn_start(1)
    s3 = S[1091203]   # 절명사난: 사용 때 [주살【독】]
    g.skill_use(s3)
    assert tg.get("주살【독】") == 5 and g.mods(s3, 1, {})["final"] == 1   # 3코인: 5/3
    assert abs(g.static(s3, True) - 1.5) < 1e-9   # [사완] 3 -> [크리티컬 피해량 증가] 3
    g.attack_end(s3)
    assert tg.get("Burst", True) == 3 and me.get("Breath") == 5 and me.get("Breath", True) == 2
    m, cx = MX.get(10516), _cx()
    m.setup(cx)
    cx.me.state["주살【독】 부여"] = 1
    m.coin_hit(cx, IDS[10516]["skills"][0], 0, True, False)
    assert cx.tg.get("주살【독】") == 5   # 스크립트 장부가 기프트가 준 표식을 받음


def test_bokgak_black_mask_horse():
    g, me, tg, S = _gr(10114, 9310)
    assert me.get("적진 주파") == 3
    me.state["속도"] = 8
    assert g.mods(S[1011403], 0, {})["coin"] == 2 and g.mods(S[1011401], 0, {})["coin"] == 0
    g, me, tg, S = _gr(10115, 9310)
    assert not g.H   # 다른 인격은 효과 없음 (흐트러짐 내성·회복은 방어)
