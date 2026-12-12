"""오트쿠튀르:: 르루주 붉은 신 싱클레어: [끊임없는 허기] -> [고귀한 품격] 형태 전환 (2026-12-12 사용자 "붉은신 싱클레어 어딘가 빠진거같은데 재계산해봐")."""
import json
import os

import team as TM
from .extra_hit import hit

NOTE = ("전에는 공통 규칙이 패시브 '유년기의 끝'의 '- 해당 효과로 발동한 스킬 공격 종료 시 [끊임없는 허기] 모두 소모'를 모든 공격 끝에 적용해 허기가 매 턴 0 이 되고, "
        "허기 획득 조건(맥동 소모·아군 체력 감소·르루주 아군)을 못 읽어 [고귀한 품격] 전환이 8턴 동안 한 번도 안 나왔다 (sim_xuse 비어 있음, 추가 스킬 7개가 점수 가정 몫뿐). "
        "이 스크립트: 패시브 셋(유년기의 끝, 라 무아송, 레 푸부아르 드 라 비)의 줄을 TEXT 로 빼고 아래를 직접 낸다. "
        "[끊임없는 허기] (최대 150, 패시브 획득은 턴당 50까지): 자신의 [맥동] 횟수 소모량만큼 (Unit.spend 를 감싸 셈), "
        "아군 체력 감소 누적 10당 1 (적에게 맞는 몫 = 턴마다 ALLY_HIT 2.5명 x 적 스킬 하나 기댓값 24 (보스 기본 5, 코인 3 x3), 가정), "
        "스킬이 소모하는 몫 = 르 바템 루주 2명·주 마브젝트 2명·라 보라시테 3명 x 최대 체력 15%), 르루주 소속 아군 1명당 턴 종료 5 + 기본 공격 적중 2 x 2.5회. "
        "S1·S2 는 적에게 쓰고, 가중치가 늘면(맥동 위력) 서브 타겟을 아군으로 본다: S1 은 아군 최대 체력 (10 + 맥동 위력)% 회복 -> 그만큼 허기 (아군이 그만큼 다쳐 있다고 가정), S2 는 르루주 아군 체력 10% 소모. "
        "허기 100 이상이고 품격이 없으면 다음 턴에 [고귀한 품격]과 [절박한 허기]를 얻고 흐트러짐 구간을 지우며 그 턴 스킬이 '라 보라시테' (공격 종료 시 허기 모두 소모). "
        "품격이 있으면 S1 -> '주 멕스퓔스', S2 -> '주 마브젝트', S3 -> '라 보라시테', 턴 종료에 허기 150 이면 다음 턴 '라 카스트라시옹' (공격 종료에 허기 모두 소모, 공통 규칙). "
        "품격이 있으면 턴 종료마다 다음 턴 [절박한 허기]. [절박한 허기]의 '코인 시작 시 충전 횟수 1 소모, 출혈 스킬 피해량 +10%'는 스킬마다 '자신에게 [절박한 허기]가 있으면 피해량 +10%' 줄과 "
        "코인마다 [맥동] 횟수 1 소모(있을 때)로. 추가 공격: 품격이 있으면 기본 공격 뒤 대상 [라브젝트] 5 면 '라 드망드' (턴당 1회), "
        "품격이 없으면 충전 인격 아군(소속 아군 가정 모드의 르루주·시지프 아군)이 있을 때 턴마다 '주 부제드' (대상 잃은 체력 몫은 뺌). "
        "아군에게 쓰는 효과(체력 회복·[보좌]·르 망카에트르·아군 [공격 레벨 증가]·[폭주] 부여)는 시뮬 밖. "
        "'1명당 피해량 +15%/+10%'(아군 체력 소모)는 아군이 늘 있다고 보고 +30% 로.")
ME = 11016
HUNGER, GRACE, DESP, PULSE, ABJ = "끊임없는 허기", "고귀한 품격", "절박한 허기", "맥동", "라브젝트(l'abject)"
SOURCES = {"me": {HUNGER, GRACE, DESP}, "tg": {ABJ}}
S1, S2, S3 = 1101601, 1101602, 1101603
JVA, EXP, ABJECT, DEMANDE, VORA, CAST = 1101605, 1101606, 1101607, 1101608, 1101610, 1101611
EXCL = {S1: EXP, S2: ABJECT, S3: VORA}
ATTACKS = (S1, S2, S3, JVA, EXP, ABJECT, DEMANDE, VORA, CAST)
ALLY_HIT = 2.5      # 아군 체력 감소: 팀원 5명 중 턴마다 2.5명이 적 스킬 하나를 맞는다고 본다 (가정)
ENEMY_SKILL = 24.0  # 적 스킬 하나의 기댓값 피해 (sim.ENEMIES boss: 기본 5, 코인 3 x3, 앞면 반반 -> 6.5 + 8 + 9.5)
LR_HITS = 2.5       # 르루주 아군 한 명의 턴당 기본 공격 적중 코인 수 (가정)
HP_USE = {S3: 2, ABJECT: 2, VORA: 3}   # [전투 시작시]/[공격 시작 전] 체력을 소모하는 아군 수 (최대 체력 15%)
DESP_LINE = f"[사용시] 자신에게 [{DESP}]가 있으면, 피해량 +10%"


def _team():
    """(르루주 아군 수, 충전 인격 아군 수) — 소속 아군 가정 모드 (team.py)."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
            ids = json.load(f)
    except (OSError, ValueError):
        return 0, 0
    me = next((i for i in ids if i["id"] == ME), None)
    if not me:
        return 0, 0
    fam = lambda a: a.split(" - ")[0]
    lr_full = len({i["sinner_id"] for i in ids if i["sinner_id"] != me["sinner_id"] and "르루주" in (i.get("associations_kr") or [])})
    lr = TM.allies(ME, "르루주", lr_full)
    mine = {fam(a) for a in me.get("associations_kr") or []}
    ch = {i["sinner_id"] for i in ids if i["sinner_id"] != me["sinner_id"] and "충전" in (i.get("keywords_kr") or [])
          and TM.keep(i["id"]) and mine & {fam(a) for a in i.get("associations_kr") or []}}
    return lr, min(4, len(ch))


LR_N, CHARGE_N = _team()


def TEXT(ident):
    for p_ in ident["passives"]:
        p_["desc_kr"] = ""   # 세 패시브 모두: 허기·품격·추가 공격은 이 스크립트, 나머지는 아군에게 쓰는 효과 (시뮬 밖)
    for s in ident["skills"] + ident.get("extra_skills", []):
        if s["id"] not in ATTACKS:
            continue
        out, skip = [], False
        for l in s["desc_kr"].split("\n"):
            t = l.strip()
            if t.startswith("[전투 시작시]") or t.startswith("[공격 시작 전]") or "대상이 아군이면" in t:
                skip = True   # 아군에게 쓰는 효과 묶음 (아래 '- ' 줄까지)
                continue
            if skip and (t.startswith("-") or t.startswith("·")):
                continue
            skip = False
            if "서브 타겟은" in t:
                continue
            out.append(l)
        if s["id"] in (ABJECT, VORA):
            out.append("[사용시] 피해량 +30%")   # 체력을 소모한 아군 1명당 +15% x 2 / +10% x 3
        out.append(DESP_LINE)
        s["desc_kr"] = "\n".join(out)
        if s["id"] in (S1, S2):
            for c in s["coins"]:
                c["desc_kr"] = [d for d in c["desc_kr"] if "대상이 아군이면" not in d]
    return ident


def _gain(cx, n):
    """패시브 '유년기의 끝'의 허기 획득 (턴당 최대 50, 최댓값 150)."""
    m = cx.mem
    n = max(0, min(n, 50 - m["gt"], 150 - cx.me.get(HUNGER)))
    if n > 0:
        m["gt"] += n
        cx.me.add(HUNGER, n)


def setup(cx):
    m = cx.mem
    m.update(gt=0, hp0=cx.me.hp, ally_loss=0.0, enter=False, entry=-1, cast=-1, dm=-1, consume=False)
    me = cx.me
    orig = me.spend

    def spend(k, n=None, count=False):
        r = orig(k, n, count)
        if k == PULSE and count and r:
            _gain(cx, r)
        return r
    me.spend = spend


def turn_start(cx):
    m, me = cx.mem, cx.me
    m["gt"], m["hp0"] = 0, me.hp
    if m["enter"]:   # 허기 100: 이번 턴 '라 보라시테' 장착 -> [절박한 허기]·[고귀한 품격], 흐트러짐 구간 제거
        m["enter"], m["entry"] = False, cx.turn
        me.add(GRACE, 1)
        me.add(DESP, 1)
        if hasattr(me, "thr"):
            me.thr[:] = []
    elif me.get(GRACE) and m.pop("cast_next", False) and me.get(HUNGER) >= 150:
        m["cast"] = cx.turn


def pick(cx, skill):
    m = cx.mem
    if m["entry"] == cx.turn:
        m["consume"] = True
        return cx.byid.get(VORA)
    if not cx.me.get(GRACE):
        return None
    if m["cast"] == cx.turn:
        return cx.byid.get(CAST)
    return cx.byid.get(EXCL.get(skill["id"]))


def skill_use(cx, skill):
    m, me = cx.mem, cx.me
    k = HP_USE.get(skill["id"])
    if k:   # 르 바템 루주는 르루주 아군을 먼저 25%, 나머지 15%
        lr = min(k, LR_N) if skill["id"] == S3 else 0
        m["ally_loss"] += (lr * 0.25 + (k - lr) * 0.15) * cx.hpmax
    pw = me.get(PULSE)
    if skill["id"] == S1:   # 서브 타겟(가중치 +(맥동 위력 - 1), 최대 2)은 아군: 코인 종료 시 최대 체력 (10 + 맥동 위력)% 회복 (최대 15%) -> 실제 회복량만큼 허기
        n_ = min(2, max(0, pw - 1))
        _gain(cx, int(n_ * min(15, 10 + pw) / 100 * cx.hpmax))
    if skill["id"] == S2:   # 서브 타겟(맥동 위력 2당 +1, 최대 2) 중 르루주 아군은 최대 체력 10% 소모
        m["ally_loss"] += min(min(2, pw // 2), LR_N) * 0.10 * cx.hpmax


def coin_hit(cx, skill, i, head, crit):
    if cx.me.get(DESP) and skill["id"] in ATTACKS and cx.me.get(PULSE, True):
        cx.me.spend(PULSE, 1, True)   # [절박한 허기]: 코인마다 충전([맥동]) 횟수 1 소모 (허기 획득은 spend 가 셈)


def attack_end(cx, skill):
    m, me, tg = cx.mem, cx.me, cx.tg
    if m["consume"]:
        m["consume"] = False
        me.spend(HUNGER)
    if me.get(GRACE) and tg.get(ABJ) >= 5 and m["dm"] != cx.turn and skill["id"] in ATTACKS:
        m["dm"] = cx.turn   # '라 드망드' (턴당 1회)
        up = 1 if me.get(PULSE) >= 3 else 0

        def on(i, head, crit):
            tg.add("Laceration", 3)
            if i == 1:
                tg.spend(ABJ)
                tg.add("색욕 취약", 2, 0, True)
        return hit(cx, 5, [5, 5], final=up, dmg=min(0.3, 0.05 * (tg.get("Laceration") // 3)), on_coin=on)
    return None


def turn_end(cx):
    m, me, tg = cx.mem, cx.me, cx.tg
    m["ally_loss"] += ALLY_HIT * ENEMY_SKILL
    n_ = int(m["ally_loss"] // 10)
    m["ally_loss"] -= n_ * 10
    _gain(cx, n_ + LR_N * (5 + 2 * LR_HITS))
    dmg = 0.0
    if not me.get(GRACE) and CHARGE_N and m.get("jv") != cx.turn:   # '주 부제드': 충전 인격 아군의 기본 공격 뒤 (턴당 1회)
        m["jv"] = cx.turn

        def on(i, head, crit):
            tg.add("Laceration", 0, 2)
            tg.add("색욕 취약", 1)
        dmg = hit(cx, 5, [6], final=min(4, tg.get("Laceration") // 4), dmg=0.5 if me.get("폭주") else 0.0, on_coin=on)
        me.add(HUNGER, min(5, 150 - me.get(HUNGER)))
    if me.get(GRACE):
        me.add(DESP, 1, 0, True)   # 품격: 턴 종료 시 다음 턴에 [절박한 허기]
        if me.get(HUNGER) >= 150:
            m["cast_next"] = True
    elif me.get(HUNGER) >= 100:
        m["enter"] = True
    return dmg
