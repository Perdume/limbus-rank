"""남부 디에치 협회 4과 홍루: [탐구한 지식] = 마지막으로 버린 스킬 등급 (자기 버림), 아군 버림 +1 (패시브 '열쇠 들여다보기')."""
import copy
import json
import os
import random

import team as TM

NOTE = ("[탐구한 지식] 정의: '이 효과를 보유한 캐릭터가 마지막으로 버린 스킬의 등급 (기본값: 1)' -> 자기 버림은 값을 버린 스킬 등급으로 덮어쓴다 (시작 1, 데이터 initBuffList). "
        "패시브 '열쇠 들여다보기' 둘째 줄: 자신을 제외한 아군이 버린 스킬 등급이 [탐구한 지식]보다 높으면 +1 (등급 최대 3 이라 3 에서 멈춤). "
        "[버림] 정의: 명령 페이즈에 선택 가능한 스킬(패널) 중에서 제거, 수비·E.G.O 제외 -> 쓰는 스킬은 빠지고 속도 슬롯 하나면 슬롯에 남은 한 장만 대상 "
        "('무작위 2개'·'가장 낮은 2개'도 한 장). "
        "자기 버림: S1 [사용시] 가장 높은 등급 1개 -> 시뮬 손패 규칙(두 장 중 등급 높은 것을 씀)상 S1 을 쓸 때 남은 한 장은 늘 S1 이라 [탐구한 지식] 1. "
        "S2 [사용시] 무작위 2개 -> 남은 한 장 (같은 손패 규칙으로 잰 S2 사용 중 남은 장이 S2 인 비율 3.3%, 나머지 S1). S3 는 버리지 않는다, 수비는 시뮬이 쓰지 않는다. "
        "가정: 편성은 디에치 협회 덱 (다른 디에치 인격 10108 이상·10510 뫼르소·10907 로쟈, 소속 덱 가정과 같은 생각). "
        "가정: 아군은 턴마다 덱 가중치로 한 장을 쓰고 슬롯에 남은 한 장도 덱에서 뽑은 것 (팀원 스킬을 덱 가중치로 고르는 measure_neg_team 과 같은 규칙), "
        "쓴 스킬에 [사용시] 버림(데이터 Discard… 스크립트: 이상 S1·S2, 뫼르소 S1·S2, 로쟈 S2·S3)이 있으면 남은 한 장을 버린다 (200 시행 턴당 버림 2.0회, 그중 2등급 31%·3등급 18%). "
        "가정: 아군 속도는 그 인격 속도 범위에서 굴려 홍루보다 빠르면 홍루 스킬 전, 느리면 뒤 (같으면 반반), 따로 굴리는 난수. "
        "가정: 패시브 조건(우울 공명 3)은 시뮬의 다른 패시브처럼 늘 켜진 것으로 본다. "
        "결과(200 시행): 아군 버림으로 S3 사용 때 [탐구한 지식] 평균 1.75 (2 이상 62%, 3 이 13%)이지만 S1 은 [사용시] 자기 버림이 등급 1 로 덮어써 적중 때 늘 1 -> "
        "'([탐구한 지식] - 1)만큼 코인 재사용' 은 0 회 (REAL). "
        "패시브 첫 줄 '자신이 스킬을 버릴 때 버린 스킬의 등급만큼 [피해량 증가]를 얻음. (턴 당 최대 3)': 공통 규칙은 '상시 1 로 설정'으로 읽어 발동하지 않았다 "
        "(2026-12-07 점검) -> TEXT 가 줄을 빼고 스크립트가 자기 버림(S1·S2 [사용시]) 때 버린 장의 등급만큼 그 턴 [피해량 증가]를 더한다 (턴당 3 까지). "
        "범위 밖: S1 합 위력·S2 코인 위력 '([탐구한 지식] - 1)만큼', "
        "S3 '[탐구한 지식]만큼 코인 위력' (공통 규칙이 값 0 으로 버림)")
PSV = "자신이 스킬을 버릴 때 버린 스킬의 등급만큼 [피해량 증가]를 얻음. (턴 당 최대 3)"
DMG_CAP = 3


def TEXT(ident):
    j = copy.deepcopy(ident)
    for p in j["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if x.strip() != PSV)
    return j
KE = "탐구한 지식"
S1, S2 = 1060801, 1060802
P_S2_ALT2 = 0.033   # 시뮬 손패 규칙(덱 S1 3·S2 2·S3 1, 두 장 중 높은 등급 사용)에서 S2 를 쓸 때 남은 장이 S2 인 비율 (20000 시행 계산값)
SOURCES = {"me": {KE}}
OWNS = {KE}   # 데이터 시작 버프 1 도 스크립트가 setup 에서 넣는다
# S1 은 자기 [사용시] 버림이 늘 등급 1 을 버려 적중 때 [탐구한 지식] 1 -> (1 - 1) = 0 회
REAL = {"u|1060801:0"}
_ALLY = []   # (덱 등급 목록, (속도 최소, 최대), 버림 있는 등급 집합): 다른 디에치 협회 인격


_LOADED = []   # 2026-12-12: 아군이 0명이어도 한 번만 읽게 (빈 _ALLY 로 매 턴 identities.json 을 다시 읽어 시뮬이 12초 걸렸다)


def _allies():
    if not _LOADED:
        _LOADED.append(1)
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
                ids = json.load(f)
        except (OSError, ValueError):
            ids = []
        me = next((i for i in ids if i["id"] == 10608), None)
        for i in ids:
            if not me or i["sinner_id"] == me["sinner_id"] or "DIECI" not in (i.get("associations") or ()):
                continue
            if not TM.keep(i["id"]):   # 2026-12-12: 소속 아군 가정 모드 (pipeline/team.py: 쓸만한 아군 = 종합 A 이상, 혼자 = 없음)
                continue
            sk = [s for s in i["skills"] if (s.get("deck_count") or 0) > 0]
            disc = {s["tier"] for s in sk if any(x.startswith("Discard") for x in s.get("skill_scripts") or ())}
            if disc:
                _ALLY.append(([s["tier"] for s in sk for _ in range(s["deck_count"])],
                              (i["speed_min"], max(i["speed_min"], i.get("speed_max") or i["speed_min"])), disc))
    return _ALLY


def _set(u, n):
    u.st[KE] = [n, 1]


def _ally_discard(cx, tier):
    """패시브: 아군이 버린 스킬 등급이 [탐구한 지식]보다 높으면 +1."""
    n = cx.me.get(KE)
    if tier > n:
        _set(cx.me, n + 1)


def setup(cx):
    _allies()
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다
    cx.mem["late"] = []
    _set(cx.me, 1)


def turn_start(cx):
    r = cx.mem["r"]
    for t in cx.mem["late"]:   # 지난 턴 홍루보다 늦게 움직인 아군의 버림
        _ally_discard(cx, t)
    late = []
    sp = cx.me.state.get("속도", 5)
    for deck, (lo, hi), disc in _ALLY:
        used, rest = r.sample(deck, 2)
        if used not in disc:
            continue
        a = r.randint(lo, hi)
        if a > sp or (a == sp and r.random() < 0.5):
            _ally_discard(cx, rest)
        else:
            late.append(rest)
    cx.mem["late"] = late


def _gain_dmg(cx, tier):
    """패시브: 버린 스킬 등급만큼 [피해량 증가] (턴당 최대 3)."""
    if cx.mem.get("dmg_turn") != cx.turn:
        cx.mem["dmg_turn"], cx.mem["dmg_n"] = cx.turn, 0
    n = min(tier, DMG_CAP - cx.mem["dmg_n"])
    if n > 0:
        cx.mem["dmg_n"] += n
        cx.me.add("피해량 증가", n)


def skill_use(cx, skill):
    if skill["id"] == S1:   # 가장 높은 등급 1개: 남은 한 장은 늘 S1
        _set(cx.me, 1)
        _gain_dmg(cx, 1)
    elif skill["id"] == S2:   # 무작위 2개(한 장): 남은 한 장의 등급
        t = 2 if cx.mem["r"].random() < P_S2_ALT2 else 1
        _set(cx.me, t)
        _gain_dmg(cx, t)
