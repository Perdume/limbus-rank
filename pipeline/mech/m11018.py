"""취수야객 싱클레어 (2026-12-10 패치): [버림]으로 [한 모금(眞)]을 모아 [정신 각성[취기]] -> S3 '진 - 진진종참', 매 턴 [낭랑검법]."""
import re

NOTE = ("2026-12-10 새 인격. 수치는 공식 원본 openlethe 83f5838 (12/21 까지는 연심 저장소 12/10 게임 데이터를 옮긴 손 입력 manual/static/20261210.json, 흐트러짐 60% 는 같음). "
        "[버림]: S1~S3 을 쓰면 그 슬롯의 장착하지 않은 스킬(손에 남은 스킬)이 버려지고, 가장 왼쪽 슬롯에서 버려진 스킬의 '버려지면' 효과가 난다 (턴당 1회). "
        "2026-12-11 다시 잼: 남은 스킬을 실제로 버려(cx.discard) 다음 턴 손패 2장을 새로 뽑는다 (버린 스킬은 쓴 스킬처럼 이번 덱 순환에서 빠지고 다음 순환에 다시 나옴). "
        "전에는 남은 카드를 손에 둔 채 수량 비율로 버린 셈만 쳐서 스킬 3 이 덜 나왔다. 가장 왼쪽 슬롯: 자신의 슬롯 중 가장 왼쪽 (2026-12-11 Gemini 가정 검토로 바꿈. 게임 정의문이 '가장 왼쪽 슬롯'을 늘 자기 슬롯으로 씀: [미끼 요정] '조작 패널에서 가장 왼쪽 슬롯이 도발치 10 얻음', [짝패] '자신의 가장 왼쪽 슬롯', 스킬 변경 '가장 왼쪽 슬롯의 아래 스킬 우선'). 시뮬은 한 턴에 스킬 하나를 쓰므로 쓰는 슬롯이 가장 왼쪽 슬롯이다 (m10310·m10813 과 같은 가정). 전에는 팀 전체에서 가장 빠를 때만 쳤다. 가정: 손패 중 등급이 높은 스킬을 씀 "
        "(스킬 3 을 일부러 버리는 운용은 안 넣음). '진 - 진진종참'에는 [버림] 줄이 없어 버리지 않는다. "
        "S1 버림 [호흡] 2·[한 모금(眞)] 3, S2 버림 [한 모금(眞)] 4·다음 턴 [신속] 1, S3 버림 [위력 증가] 2·[한 모금(眞)] 6. "
        "'버려지면' 줄은 공통 규칙이 상시 반반 이벤트로 읽어 TEXT 로 뺀다. "
        "[한 모금(眞)] 정의 (최댓값 12): 늘 때 [호흡] 횟수 +1, 전투 종료 시 (수치/2) [호흡] 횟수 (최대 4), 턴 종료 시 다음 턴 (수치/2) [신속] (최대 3), "
        "수치 1당 체력 1% 회복 (최대 8%). 패시브 '턴 시작 시 [정신 각성[취기]]가 없고 [한 모금(眞)] 8 이상이면 8 소모하고 [정신 각성[취기]] 얻음'은 스크립트가 낸다. "
        "[정신 각성[취기]] 정의 '메인 타겟에게 기본 공격 스킬로 가하는 크리티컬 피해량 +20%'는 공격 스킬마다 조건 줄로 넣는다 (2026-12-11). "
        "[낭랑검법]: 패시브 취수의 가르침(탐식 2 공명)이 전투 시작마다 자신에게 준다 (공명 조건은 다른 패시브처럼 늘 켜짐으로 봄). 정의 '기본 스킬 피해량 +(60/코인 수)%'는 "
        "스킬마다 '[낭랑검법]이 있으면 피해량 +N%' 줄로 TEXT 에 넣고, S3 의 '모든 코인이 [파괴 불가 코인]'은 코인 표시로 바꾼다. 아군에게 주는 몫은 시뮬 밖 (kit_review 지원 보정). "
        "S2 '속도 차이만큼 합 위력 (최대 4)'은 1~4 이상 단계 줄로, '메인 타겟의 참격 내성 +0.5'는 피해량 +50% 로 고쳐 쓴다 (가정: 보스 참격 내성 1.0). "
        "'취수낭랑'(낭랑[浪浪]·취기가 있으면 턴 시작에 S3 이 바뀜)은 모형 밖: S3 은 취기가 있으면 늘 '진 - 진진종참'으로 본다.")
SIP, DRUNK, SWORD = "한 모금(眞)", "정신 각성[취기]", "낭랑검법"
SOURCES = {"me": {SIP, DRUNK, SWORD}}
OWNS = {SIP}
SIP_MAX = 12
DISCARDS = (1101801, 1101802, 1101803)   # '[사용시] 이 스킬 슬롯의 장착하지 않은 스킬 [버림]' 이 있는 스킬
ATTACKS = (1101801, 1101802, 1101803, 1101805, 1101806)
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
        if s["id"] in ATTACKS:   # [정신 각성[취기]] 정의: 메인 타겟에게 기본 공격 스킬로 가하는 크리티컬 피해량 +20%
            d += f"\n[사용시] 자신에게 [{DRUNK}]가 있으면, 크리티컬 피해량 +20%"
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
    if skill["id"] not in DISCARDS or not cx.hand:
        return
    other = cx.hand[0]   # 이 슬롯의 장착하지 않은 스킬 (손에 남은 스킬)
    cx.discard(other)    # 패널에서 빠지고 다음 턴에 새로 뽑음
    if cx.mem["disc"] == cx.turn:
        return   # 효과는 턴당 1회. 가장 왼쪽 슬롯 = 자신의 슬롯 중 가장 왼쪽 = 시뮬이 이번 턴 쓰는 슬롯 (2026-12-11)
    cx.mem["disc"] = cx.turn
    slot = other.get("slot")
    if slot == "S1":
        cx.me.add("Breath", 2)
        _sip(cx, 3)
    elif slot == "S2":
        _sip(cx, 4)
        cx.me.add("신속", 1, nxt=True)
    elif slot == "S3":
        cx.me.add("위력 증가", 2)
        _sip(cx, 6)


def turn_end(cx):
    me = cx.me
    v = me.get(SIP)
    if v:
        me.add("Breath", 0, min(4, v // 2))
        me.add("신속", min(3, v // 2), nxt=True)
        hp = getattr(me, "hp", None)
        if hp is not None:
            me.hp = min(cx.hpmax, hp + cx.hpmax * min(8, v) / 100)
