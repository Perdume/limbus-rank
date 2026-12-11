"""2026-12-10 패치 새 인격 (원본에 없어 manual/static 수치로 넣음): 꺾쇠 소속 글자 유지, 손으로 넣은 수치, 메커니즘 스크립트."""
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


def test_manual_identities_built_from_given_numbers():
    m, s = IDS[10516], IDS[11018]
    assert m.get("manual") and s.get("manual")
    assert int(m["hp_base"] + 65 * m["hp_per_level"]) == 271 and int(s["hp_base"] + 65 * s["hp_per_level"]) == 268
    assert m["stagger_thresholds"] == [50] and s["stagger_thresholds"] == [60]
    assert s["resist"] == {"SLASH": 0.5, "PENETRATE": 2, "HIT": 1}
    jin = next(x for x in s["extra_skills"] if x["id"] == 1101805)
    assert (jin["base_power"], [c["power"] for c in jin["coins"]], jin["coins"][0]["unbreakable"], jin["atk_weight"]) == (12, [14], True, 3)
    assert [p["condition"]["req"][0]["num"] if p["condition"] else None for p in s["passives"] + s["support_passives"]] == [None, 2, 5]
    assert any("<H사>" in p["desc_kr"] for p in m["passives"])


def test_manual_ego_built_from_wiki_numbers():
    # 오혈읍루 이스마엘: 위키 사본 수치 (각성 8 +6 x2, 침식 14 -3 x3, 자원 탐식 6·우울 2·질투 2)
    e = EGOS[20811]
    assert e.get("manual") and e["grade"] == "WAW" and e["cost_kr"] == {"탐식": 6, "우울": 2, "질투": 2}
    a, c = e["awakening"], e["corrosion"]
    assert (a["base_power"], [(x["op"], x["power"], x["unbreakable"]) for x in a["coins"]], a["offense_correction"], a["sp_cost"]) == (8, [("ADD", 6, True)] * 2, 2, 10)
    assert (c["base_power"], [(x["op"], x["power"], x["unbreakable"]) for x in c["coins"]], c["offense_correction"], c["sp_cost"]) == (14, [("SUB", 3, True)] * 3, 4, 25)
    assert a["sin_kr"] == "탐식" and a["atk_type_kr"] == "관통" and "파열" in a["keywords_kr"]
    assert e["resist"]["VIOLET"] == 0.5   # 연심 저장소 게임 데이터 (위키 읽기 0.75 는 틀렸음)


def test_manual_gifts_from_game_data():
    # 12/10 새 거울 던전 기프트: 연심 저장소 게임 데이터로 등급·속성·가격·테마팩, 직접 평가 행도 있음
    G = {g["id"]: g for g in json.load(open(os.path.join(ROOT, "data", "gifts.json"), encoding="utf-8"))["gifts"]}
    got = {i: (G[i]["tier"], G[i]["keyword"], G[i]["sin"], G[i]["price"], G[i]["themes"], G[i]["current"], bool(G[i].get("manual"))) for i in range(9303, 9308)}
    assert got[9303] == ("4", "범용", "탐식", 400, ["6호선 - 염오"], True, True)
    assert got[9305][2:5] == ("오만", 401, ["6호선 - 애증"]) and got[9307][2:5] == ("질투", 404, ["블랙 컨슈머"])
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
    m.setup(cx)
    m.turn_start(cx)
    assert cx.me.get(m.SWORD) == 1
    s1 = next(x for x in IDS[11018]["skills"] if x["slot"] == "S1")
    m.skill_use(cx, s1)                  # S1 을 쓰면 버려지는 것도 S1: [호흡] 2, [한 모금(眞)] 3
    assert cx.me.get(m.SIP) == 3 and cx.me.get("Breath") == 2
    m.skill_use(cx, s1)                  # 턴당 1회
    assert cx.me.get(m.SIP) == 3
    cx.me.st[m.SIP] = [11, 0]
    m._sip(cx, 4)
    assert cx.me.get(m.SIP) == 12        # 최댓값 12
    m.turn_start(cx)
    assert cx.me.get(m.DRUNK) == 1 and cx.me.get(m.SIP) == 4


def test_11018_text_rewrites():
    ident = json.loads(json.dumps(IDS[11018]))
    MX.get(11018).TEXT(ident)
    s2 = next(x for x in ident["skills"] if x["slot"] == "S2")
    assert "버려지면" not in s2["desc_kr"] and "3 이상 높으면, 합 위력 +1" in s2["desc_kr"] and "피해량 +20%" in s2["desc_kr"]
    s3 = next(x for x in ident["skills"] if x["id"] == 1101803)
    assert all(c["unbreakable"] for c in s3["coins"])
    jin = next(x for x in ident["extra_skills"] if x["id"] == 1101805)
    assert any("피해량 +50%" in l_ for l_ in jin["coins"][0]["desc_kr"]) and "피해량 +60%" in jin["desc_kr"]
