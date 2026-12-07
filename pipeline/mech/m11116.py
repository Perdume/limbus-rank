"""쐐기 사무소 대표 오티스: 패시브 쐐기 원호의 [승기]와 '쐐기 대형 전개' 추가 공격 (2026-12-07 사용자 "일단 각자 나눠서 수정해봐")."""
import json
import os

NOTE = ("패시브 쐐기 원호: '자신을 포함한 아군 인격이 스킬 사용시 [승기] 1 (인격당 턴당 1회)', '자신을 포함한 아군 쐐기·새벽 사무소 인격이 "
        "합 승리시 [승기] 2 (인격당 턴당 1회)', '자신의 공격 종료시 [승기] 25 이상이면 쐐기 대형 전개 사용 (턴당 1회)'. "
        "'아군' 줄이라 시뮬이 통째로 건너뛰어 [승기]가 안 쌓이고 추가 공격이 없었다. 가정: 편성 6명이 턴마다 스킬을 하나씩 써 "
        "팀원 5명 몫 +5 를 턴 시작에, 자신의 스킬 사용 +1, 자신의 합 승리 +2 (쐐기·새벽 팀원의 합 승리 몫은 편성에 달려 뺌). "
        "[승기] 정의: 최댓값 30, 턴당 최대 20 획득. 쐐기 대형 전개(합 불가능, 기본 5, 코인 +3 x3, 공격 레벨 보정 5): "
        "자신의 [호흡] 8 이상이면 코인 위력 +1, 대상 [진동] 8 이상이면 최종 위력 +1, [사용시] 호흡 횟수 3, "
        "코인 효과 진동 횟수 3 / 진동 2 / 진동 2, [공격 종료시] 승기 25 소모, 새벽의 유대 1. 피해는 이 스크립트가 일방 공격으로 계산 "
        "(앞면 확률은 정신력, 공격 레벨 = 보정 + 공격 레벨 증가 + [쐐기 사무소] 수치 + 대상 방어 레벨 감소, 취약·관통 취약·오만 취약, "
        "피해량·관통 피해량 증가, 크리티컬은 호흡 x 5% 확률로 1.2 배와 호흡 횟수 1 감소: 시뮬 본체와 같은 규칙). "
        "C3 진동 폭발, [연] 효과(돈키호테·싱클레어 편성), 팀원 관통 위력 증가는 넣지 않음")
WIN = "승기"
BOND = "새벽의 유대"
SOURCES = {"me": {WIN, BOND}}
OWNS = {WIN}
_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
_DROP = ("[승기] 1 얻음 (인격당 턴당 1회)", "[승기] 2 얻음 (인격당 턴당 1회)", "'쐐기 대형 전개' 사용 (턴당 1회)")


def _skill():
    try:
        with open(os.path.join(_ROOT, "data", "identities.json"), encoding="utf-8") as f:
            for i in json.load(f):
                if i["id"] == 11116:
                    return next((s for s in i.get("extra_skills") or () if s["name_kr"] == "쐐기 대형 전개"), None)
    except (OSError, ValueError):
        pass
    return None


FORM = _skill()


def TEXT(ident):
    for p in ident.get("passives") or ():
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if not any(d in l for d in _DROP))
    return ident


def _gain(cx, n):
    n = max(0, min(n, 20 - cx.mem["got"]))
    if n:
        cx.mem["got"] += n
        cx.mem["win"] = min(30, cx.mem["win"] + n)
        cx.me.st.pop(WIN, None)
        cx.me.add(WIN, cx.mem["win"])


def setup(cx):
    cx.mem.update(win=0, got=0, used=-1)


def turn_start(cx):
    cx.mem["got"] = 0
    _gain(cx, 5)   # 팀원 5명의 스킬 사용


def skill_use(cx, skill):
    _gain(cx, 1)


def _formation(cx):
    me, tg = cx.me, cx.tg
    s = FORM or {"base_power": 5, "offense_correction": 5, "coins": [{"power": 3}] * 3}
    me.add("Breath", 0, 3)   # [사용시] 자신의 [호흡] 횟수 3 증가
    coin = 1 if me.get("Breath") >= 8 else 0
    power = s["base_power"] + (1 if tg.get("Vibration") >= 8 else 0)
    hp = max(0.05, min(0.95, 0.5 + me.sp / 100))
    lvl = (s.get("offense_correction") or 0) + me.get("공격 레벨 증가") + me.get("쐐기 사무소") + tg.get("방어 레벨 감소")
    lvlf = 1 + lvl / (abs(lvl) + 25)
    add = 0.1 * sum(min(10, x) for x in (tg.get("취약"), tg.get("관통 취약"), tg.get("오만 취약"),
                                         me.get("피해량 증가"), me.get("관통 피해량 증가"), me.get("오만 피해량 증가")))
    dmg = 0.0
    for i, c in enumerate(s["coins"]):
        if cx.rnd.random() < hp:
            power += c["power"] + coin
        crit = cx.rnd.random() < min(1.0, me.get("Breath") * 0.05)
        dmg += max(0, power) * lvlf * (1 + add) * (1.2 if crit else 1.0)
        if crit:
            me.tick("Breath")
        if i == 0:
            tg.add("Vibration", 0, 3)
        else:
            tg.add("Vibration", 2)
    cx.mem["win"] -= 25
    cx.me.st.pop(WIN, None)
    if cx.mem["win"]:
        cx.me.add(WIN, cx.mem["win"])
    me.add(BOND, 1)
    return dmg


def attack_end(cx, skill):
    if cx.won:
        _gain(cx, 2)
    if cx.mem["win"] >= 25 and cx.mem["used"] != cx.turn:
        cx.mem["used"] = cx.turn
        return _formation(cx)
    return None
