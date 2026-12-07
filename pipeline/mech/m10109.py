"""약지 점묘파 스튜던트 이상: 패시브 '과제평가' (정신력 회복, 최대면 공격 레벨 증가)와 S3 '부정 효과 3개 이상이면 추가' [출혈]."""
NOTE = ("패시브 '과제평가': 적중 시 대상 [출혈] 4 이상이면 정신력 2 + 대상 부정 효과 1개당 1 (최대 3) 회복, "
        "이 회복 때 정신력이 최대면 다음 턴 [공격 레벨 증가] 2 (턴당 4회). 공통 규칙은 회복 줄을 못 읽고 "
        "'[공격 레벨 증가] 2' 줄만 조건 없이 매 턴 주던 것을 TEXT 로 지우고 여기서 판정한다. "
        "S3 핏방울 채색 2·3코인 '대상이 보유한 부정적인 효과가 3개 이상이면, 추가 2 증가/부여': 데이터 버프는 기본 몫(횟수 1, 위력 1)만 줘서 "
        "추가 몫을 여기서 준다 (2026-12-07 이상 미반영 점검)")
PASSIVE = "과제평가"
S3 = 1010903
SP_MAX, PER_TURN = 45, 4
NEG = "@부정 효과"   # 대상이 보유한 부정 효과 수 (시뮬 상태 값)


def TEXT(ident):
    for p in ident.get("passives", []):
        if p.get("name_kr") == PASSIVE:
            p["desc_kr"] = ""
    return ident


def setup(cx):
    cx.mem["n"] = 0


def turn_start(cx):
    cx.mem["n"] = 0


def coin_hit(cx, skill, i, head, crit):
    tg, me = cx.tg, cx.me
    neg = tg.get(NEG)
    if skill["id"] == S3 and neg >= 3:
        if i == 1:
            tg.add("Laceration", 0, 2)
        elif i == 2:
            tg.add("Laceration", 2, 0)
    if cx.mem["n"] >= PER_TURN or tg.get("Laceration") < 4:
        return
    cx.mem["n"] += 1
    full = me.sp >= SP_MAX
    me.sp = min(SP_MAX, me.sp + 2 + min(3, neg))
    if full:
        me.add("공격 레벨 증가", 2, nxt=True)
