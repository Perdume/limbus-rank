"""2026-12-07 오티스 인격 메커니즘 스크립트 (pipeline/mech/m111xx.py): 검 단계 장부, 흑염, 승기, TEXT 고쳐 쓰기."""
import copy
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import sim  # noqa: E402
from mech import Ctx, get  # noqa: E402

IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}


def ctx(seed=1):
    cx = Ctx(sim.Unit({}), sim.Unit({}, is_tg=True), random.Random(seed))
    cx.hpmax, cx.me.hp = 100.0, 100.0
    return cx


def skill(ident, sid):
    i = IDS[ident]
    return next(s for s in i["skills"] + i.get("extra_skills", []) if s["id"] == sid)


def test_spider_sword_ledger():
    M = get(11115)
    cx = ctx()
    M.setup(cx)
    assert cx.me.get("봉인된 검") == 1 and cx.mem["fun"] == 1
    s1, s3 = skill(11115, 1111501), skill(11115, 1111503)
    cx.turn = 0
    M.skill_use(cx, s1)
    assert M.attack_end(cx, s1) is None and cx.mem["stage"] == 0          # 재미 1, 체력 100%: 포장 안 씀
    cx.turn = 1
    cx.me.state["공명"] = 4
    M.skill_use(cx, s3)                                                   # 원한 스탬핑: 재미 1 -> 0, 공격 레벨 +4
    assert cx.me.get("공격 레벨 증가") == 4
    d = M.attack_end(cx, s3)                                              # 스킬 종료 시 포장을 뜯어볼까
    assert d > 0 and cx.me.get("공격 레벨 증가") == 0
    assert cx.mem["stage"] == 1 and cx.me.get("1단계 봉인 해제") == 1 and not cx.me.get("봉인된 검") and cx.mem["fun"] == 2
    assert cx.tg.get("Combustion") >= 3 and cx.tg.get("Laceration") >= 3
    M.skill_use(cx, s3)                                                   # 같은 턴 두 번째는 감소 안 함 (턴당 1회)
    assert cx.mem["fun"] == 2
    cx.mem["conv"] = True
    M.coin_hit(cx, s3, 0, True, False)                                    # 1단계: 기본 출혈 3 만큼 화상
    assert cx.tg.get("Combustion") >= 6


def test_spider_low_hp_wrap_and_resentment():
    M = get(11115)
    cx = ctx()
    M.setup(cx)
    cx.me.hp = 70.0                                                       # 봉인된 검 + 체력 80% 미만: 재미와 상관없이
    s1 = skill(11115, 1111501)
    M.skill_use(cx, s1)
    assert M.attack_end(cx, s1) > 0 and cx.mem["stage"] == 1
    cx.turn, cx.hurt = 2, True
    M.turn_end(cx)
    assert cx.me.get("중지 - 원한") == 3                                  # 피격 2 + 앙갚음 장부 1


def test_spider_text():
    i = get(11115).TEXT(copy.deepcopy(IDS[11115]))
    txt = "\n".join(s["desc_kr"] for s in i["skills"] + i["extra_skills"])
    assert "이 스킬의 공격 레벨이 증가" not in txt and "[출혈]만큼 [화상] 부여" not in txt
    assert "대상의 [화상]과 [출혈]의 합 1당 피해량 +1% (최대 40%)" in txt
    assert "[사용시] 자신에게 [레바테인]이 있으면, 대상의 [화상]과 [출혈]의 합 4당 피해량 +2% (최대 10%)" in i["skills"][0]["desc_kr"]
    assert any("자신에게 [봉인된 검]이 있고" in l for l in i["skills"][0]["coins"][-1]["desc_kr"])
    assert "다른 캐릭터의 스킬로 피격 시" not in "\n".join(p["desc_kr"] for p in i["passives"])
    assert "r|1111501|1|[적중시] 자신에게 [레바테인]이 있고 대상의 [화상]과 [출혈]의 합이 20 이상이면, 피해량 +10%" in get(11115).REAL


def test_magic_bullet_dark_flame():
    M = get(11107)
    cx = ctx()
    M.setup(cx)
    cx.tg.add("흑염", 3)
    cx.tg.add("Combustion", 10)
    s3 = skill(11107, 1110703)
    cx.me.sp = 45
    M.skill_use(cx, s3)
    assert cx.mem["mb"] == 1 and cx.me.sp == 45 and cx.tg.get("방어 레벨 감소") == 3
    M.attack_end(cx, s3)
    assert not cx.tg.get("방어 레벨 감소")
    M.turn_end(cx)
    assert cx.kw == 30 and not cx.tg.get("흑염")
    cx.mem["mb"] = 7
    M.attack_end(cx, s3)
    assert cx.mem["mb"] == 0                                              # 7 이면 0 으로 초기화
    s2 = skill(11107, 1110702)
    M.coin_hit(cx, s2, 0, True, False)
    assert cx.mem["mb"] == 1 and cx.tg.next.get("흑염")                   # 마탄 4 미만이면 1 증가, 다음 턴에 마탄만큼 흑염


def test_wedge_formation():
    M = get(11116)
    cx = ctx()
    M.setup(cx)
    s = skill(11116, 1111601)
    total = 0.0
    for t in range(4):
        cx.turn, cx.won = t, True
        M.turn_start(cx)
        M.skill_use(cx, s)
        total += M.attack_end(cx, s) or 0.0
    assert cx.mem["used"] == 3 and total > 0                              # 5+1+2 = 8/턴 -> 4턴째 25 이상
    assert cx.mem["win"] == 5                                             # 최댓값 30 에서 25 소모
    assert cx.me.get("새벽의 유대") == 1


def test_text_rewrites():
    p = "\n".join(x["desc_kr"] for x in get(11112).TEXT(copy.deepcopy(IDS[11112]))["passives"])
    assert "대상에게 [주살【신속】]이 있으면, 자신의 [각력【묘】] 1당 피해량 +5% (최대 15%)" in p
    p = "\n".join(x["desc_kr"] for x in get(11108).TEXT(copy.deepcopy(IDS[11108]))["passives"])
    assert "- 대상에게 [저택의 메아리]가 있으면, 피해량 +30%" in p and "자신의 정신력이 45 이상이면, 합 승리 시" in p
    i = get(11110).TEXT(copy.deepcopy(IDS[11110]))
    assert "자신에게 [부하]가 있으면" in skill_desc(i, 1111003)
    assert "W사 직원 ([충전])명에게" not in "\n".join(x["desc_kr"] for x in i["passives"])


def skill_desc(i, sid):
    return next(s["desc_kr"] for s in i["skills"] if s["id"] == sid)
