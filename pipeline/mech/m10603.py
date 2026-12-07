"""콩콩이파 두목 홍루: 패시브 유열 (탐식 공명 수 x2 정신력), [앞면 적중시] 고정 추가 피해, S2 코인 3 재사용 조건(적 체력 25% 미만)."""
import copy
import json
import os
import random

NOTE = ("패시브 유열 '다음 턴 시작 시 (탐식 공명 수 x2) 만큼 정신력 회복': 패시브 정신력 줄 중 계산식 꼴이라 공통 규칙이 읽지 못했다 (2026-12-07 점검) -> "
        "TEXT 가 줄을 빼고 스크립트가 턴 시작에 정신력 2 x 공명 수를 더한다. 공명 수는 시뮬 공명 가정(config sim_state.resonance: 2 이상 60%, 3 이상 35% …)에서 "
        "패시브 조건(탐식 공명 2)이 켜졌다는 쪽, 곧 2 이상인 분포로 턴마다 굴린다 (평균 2.95, 정신력 평균 +5.9). 시뮬의 다른 패시브처럼 조건은 늘 켜진 것으로 본다. "
        "S2 코인 1·2 '[앞면 적중시] 추가 피해 +3', S3 코인 1 '[앞면 적중시] 추가 피해 +7': 공통 규칙에 고정 추가 피해 꼴이 없어 스크립트가 앞면 적중마다 더한다 "
        "(배율을 받지 않는 고정 피해로 봄). "
        "S2 코인 3 재사용 '적의 체력이 최대 체력의 25%미만일 때, 대상이 생존한 상태면': 이 인격에만 있는 꼴이라 조건을 못 읽어 0.5 로 굴렸다 -> "
        "TEXT 가 '대상의 체력이 25% 미만이면' 으로 고쳐 공통 조건 해석기가 시뮬 보스 체력(2026-12-07 보스 체력 장부)으로 판정하게 한다")
PSV = "다음 턴 시작 시 (탐식 공명 수 x2) 만큼 정신력 회복"
S2, S3 = 1060302, 1060303
FLAT = {(S2, 0): 3, (S2, 1): 3, (S3, 0): 7}
_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def _res():
    try:
        with open(os.path.join(_ROOT, "config.json"), encoding="utf-8") as f:
            return list(json.load(f)["assumptions"]["sim_state"]["resonance"])
    except (OSError, ValueError, KeyError):
        return [0.6, 0.35, 0.15, 0.05, 0.02]


RES = _res()   # P(공명 2 이상), P(3 이상), …


def TEXT(ident):
    j = copy.deepcopy(ident)
    for p in j["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if x.strip() != PSV)
    for s in j["skills"]:
        if s["id"] != S2:
            continue
        for c in s["coins"]:
            c["desc_kr"] = [x.replace("[앞면 적중시] 적의 체력이 최대 체력의 25%미만일 때, 대상이 생존한 상태면", "[앞면 적중시] 대상의 체력이 25% 미만이면,") for x in c["desc_kr"]]
    return j


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다


def turn_start(cx):
    if cx.turn == 0:
        return   # '다음 턴 시작 시': 첫 턴에는 앞 턴의 공명이 없다
    u = cx.mem["r"].random() * RES[0]   # 2 이상인 쪽에서 굴림
    n = 1 + sum(1 for q in RES if u < q)
    cx.me.sp = min(45, cx.me.sp + 2 * n)


def coin_hit(cx, skill, i, head, crit):
    if head:
        return FLAT.get((skill.get("id"), i), 0)
