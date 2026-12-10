"""취수야객 싱클레어 (2026-12-10 패치): [버림]으로 [한 모금(眞)]을 모아 [정신 각성[취기]] -> S3 '진 - 진진종참', 매 턴 [낭랑검법]."""
import re

NOTE = ("2026-12-10 새 인격. 수치는 manual/static/20261210.json (사용자가 붙여 준 위키 페이지, 흐트러짐 55% 사용자 답). "
        "[버림]: 스킬을 쓰면 그 슬롯의 장착하지 않은 스킬이 버려지고, 가장 왼쪽 슬롯에서 버려진 스킬의 '버려지면' 효과가 난다 (턴당 1회). "
        "시뮬은 손패 2장 중 등급이 높은 1장을 쓰므로, 버려지는 것은 남은 1장: 쓴 스킬보다 등급이 높지 않은 스킬 중 편성 수량 비율로 뽑는다 "
        "(가정: 버려진 카드가 빠져 손패가 새로 차는 효과는 넣지 않음, 싱클레어 슬롯이 가장 왼쪽). S1 버림 [호흡] 2·[한 모금(眞)] 3, S2 버림 [한 모금(眞)] 4·다음 턴 [신속] 1, "
        "S3 은 1장이라 버려지지 않는다. '버려지면' 줄은 공통 규칙이 상시 반반 이벤트로 읽어 TEXT 로 뺀다. "
        "[한 모금(眞)] 정의 (최댓값 12): 늘 때 [호흡] 횟수 +1, 전투 종료 시 (수치/2) [호흡] 횟수 (최대 4), 턴 종료 시 다음 턴 (수치/2) [신속] (최대 3), "
        "수치 1당 체력 1% 회복 (최대 8%). 패시브 '턴 시작 시 [정신 각성[취기]]가 없고 [한 모금(眞)] 8 이상이면 8 소모하고 [정신 각성[취기]] 얻음'은 스크립트가 낸다. "
        "[낭랑검법]: 패시브 취수의 가르침(탐식 2 공명)이 전투 시작마다 자신에게 준다 (공명 조건은 다른 패시브처럼 늘 켜짐으로 봄). 정의 '기본 스킬 피해량 +(60/코인 수)%'는 "
        "스킬마다 '[낭랑검법]이 있으면 피해량 +N%' 줄로 TEXT 에 넣고, S3 의 '모든 코인이 [파괴 불가 코인]'은 코인 표시로 바꾼다. 아군에게 주는 몫은 시뮬 밖. "
        "S2 '속도 차이만큼 합 위력 (최대 4)'은 1~4 이상 단계 줄로, '메인 타겟의 참격 내성 +0.5'는 피해량 +50% 로 고쳐 쓴다 (가정: 보스 참격 내성 1.0). "
        "'취수낭랑'(낭랑[浪浪]·취기가 있으면 턴 시작에 S3 이 바뀜)은 모형 밖: S3 은 취기가 있으면 늘 '진 - 진진종참'으로 본다.")
SIP, DRUNK, SWORD = "한 모금(眞)", "정신 각성[취기]", "낭랑검법"
SOURCES = {"me": {SIP, DRUNK, SWORD}}
OWNS = {SIP}
SIP_MAX = 12
DECK = {"S1": 3, "S2": 2, "S3": 1}
TIER = {"S1": 1, "S2": 2, "S3": 3}
SPEED_LINE = "자신의 속도가 대상보다 높으면, 합 위력 +(속도 차이) (최대 4)"


def TEXT(ident):
    for p_ in ident["passives"]:
        d = p_["desc_kr"]
        d = re.sub(r"[^\n]*\[한 모금\(眞\)\]을 8 소모하고 \[정신 각성\[취기\]\] 얻음[^\n]*", "", d)
        d = re.sub(r"[^\n]*\[낭랑검법\] 부여[^\n]*", "", d)
        p_["desc_kr"] = d
    for s in ident["skills"] + ident.get("extra_skills", []):
        d = re.sub(r"[^\n]*버려지면[^\n]*", "", s["desc_kr"])
        d = d.replace(SPEED_LINE, "\n".join(f"자신의 속도가 대상보다 {n} 이상 높으면, 합 위력 +1" for n in range(1, 5)))
        n = max(1, len(s.get("coins") or ()))
        d += f"\n[사용시] 자신에게 [{SWORD}]이 있으면, 피해량 +{60 // n}%"
        s["desc_kr"] = d
        if s["id"] == 1101803:   # [낭랑검법]이 있으면 모든 코인이 [파괴 불가 코인] (낭랑검법은 매 턴 있음)
            s["desc_kr"] = s["desc_kr"].replace(", 모든 코인이 [파괴 불가 코인]이 됨", "")
            for c in s["coins"]:
                c["unbreakable"] = True
        for c in s.get("coins") or ():
            ls = []
            for l_ in c.get("desc_kr") or ():
                if l_.strip() == "[파괴 불가 코인]":
                    continue
                l_ = re.sub(r"(?:공격 종료 시까지 )?메인 타겟의 참격 내성 \+0\.5", "피해량 +50%", l_)
                ls.append(l_)
            c["desc_kr"] = ls


def setup(cx):
    cx.mem.update(disc=-1)


def _sip(cx, n):
    before = cx.me.get(SIP)
    n = min(n, SIP_MAX - before)   # 정의 최댓값 12 (OWNS 자원이라 엔진 상한표에 없다)
    if n <= 0:
        return
    cx.me.add(SIP, n)
    if cx.me.get(SIP) > before:   # 정의: 수치가 늘 때 [호흡] 횟수 1 증가
        cx.me.add("Breath", 0, 1)


def turn_start(cx):
    me = cx.me
    me.st[SWORD] = [1, 0]   # 취수의 가르침: 전투 시작 시 자신에게 [낭랑검법]
    if not me.get(DRUNK) and me.get(SIP) >= 8:
        me.add(SIP, -8)
        me.st[DRUNK] = [1, 0]


def skill_use(cx, skill):
    slot = skill.get("slot") or ""
    if skill["id"] in (1101805, 1101806):
        slot = "S3"
    if slot not in TIER or cx.mem["disc"] == cx.turn:
        return
    pool = dict(DECK)
    pool[slot] -= 1
    pool = {k: v for k, v in pool.items() if TIER[k] <= TIER[slot] and v > 0}
    if not pool:
        return
    r = cx.rnd.random() * sum(pool.values())
    other = None
    for k, v in pool.items():
        r -= v
        if r < 0:
            other = k
            break
    other = other or next(iter(pool))
    cx.mem["disc"] = cx.turn
    if other == "S1":
        cx.me.add("Breath", 2)
        _sip(cx, 3)
    elif other == "S2":
        _sip(cx, 4)
        cx.me.add("신속", 1, nxt=True)


def turn_end(cx):
    me = cx.me
    v = me.get(SIP)
    if v:
        me.add("Breath", 0, min(4, v // 2))
        me.add("신속", min(3, v // 2), nxt=True)
        hp = getattr(me, "hp", None)
        if hp is not None:
            me.hp = min(cx.hpmax, hp + cx.hpmax * min(8, v) / 100)
