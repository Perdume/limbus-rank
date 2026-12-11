"""W사 3등급 정리 요원 팀장 오티스: S3 [전투 시작시] [부하], 패시브 턴 종료 [합 위력 증가] 1 (2026-12-07 사용자 "일단 각자 나눠서 수정해봐")."""

NOTE = ("[부하] 정의: 최댓값 6, 충전 횟수를 소모한 공격 스킬의 피해량 +(수치 x 2.5)% (W사 직원이면 x 5%, 최대 30%), 턴 종료시 소멸. "
        "S3 '[전투 시작시] 자신과 [충전]을 보유한 아군 (최대 공명 수)명에게 [부하]를 [충전]만큼 부여'는 빠져 있었다: S3 를 쓰는 턴에 "
        "S3 가 충전 횟수를 소모하는 조건([충전] 2 이상이고 횟수 7 이상, 또는 횟수 15)이면 [부하]를 [충전]만큼(최대 6) 얻고, "
        "TEXT 로 S3 에 '자신에게 [부하]가 있으면, 자신의 [충전] 1당 피해량 +5% (최대 30%)' 를 붙여 공통 규칙이 판정. "
        "아군에게 주는 몫은 지원 보정(kit_review sup)에 있음. "
        "패시브 '턴 종료 시, 자신을 포함한 W사 직원 ([충전])명에게 편성 순서가 가장 뒤인 순으로 다음 턴에 [합 위력 증가] 1'은 "
        "'편성' 낱말 때문에 통째로 건너뛰어 자신 몫도 없었다: [충전]이 1 이상이면 자신도 받는다고 보고(가장 뒤 순서 가정) 다음 턴 합 위력 증가 1. "
        "S2 '- [충전] 횟수를 소모했다면, 자신과 … 아군 2명에게 [충전 역장]을 ([충전] + 2) 부여 (최대 8, 턴 당 최대 2회 발동)'은 "
        "'아군' 줄이라 자신 몫도 빠져 있었다 (2026-12-11 Gemini v6 대조): S2 가 충전 횟수 6 을 소모하는 사용(횟수 6 이상)에서 "
        "[충전 역장]을 min(8, [충전] + 2) 얻고, 정의대로 보호막 (역장 x 5, W사 직원 계수) 을 얻고, 턴 종료 시 역장만큼 충전 횟수를 얻고 사라진다. "
        "가정: 역장 보호막을 다 잃으면 역장 1 감소(정의 '({0} x 3)만큼 보호막을 잃으면, 충전 역장 1 감소'를 한 번으로 봄). 아군 몫은 모형 밖")
LOAD = "부하"
FIELD = "충전 역장"
S2 = 1111002
S3 = 1111003
SOURCES = {"me": {LOAD, FIELD}}
OWNS = {LOAD, FIELD}
_FIELD_LINE = "[충전 역장]을 ([충전] + 2) 부여"
_PASSIVE = "W사 직원 ([충전])명에게"
_RULE = "[사용시] 자신에게 [부하]가 있으면, 자신의 [충전] 1당 피해량 +5% (최대 30%)"


def TEXT(ident):
    for s in ident.get("skills") or ():
        if s["id"] == S2:
            s["desc_kr"] = "\n".join(l for l in s["desc_kr"].split("\n") if _FIELD_LINE not in l)
        if s["id"] == S3:
            s["desc_kr"] = "\n".join([l for l in s["desc_kr"].split("\n") if "[부하]를 [충전]만큼 부여" not in l
                                      and "최대 부여 대상 수: 자신 제외" not in l] + [_RULE])
    for p in ident.get("passives") or ():
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if _PASSIVE not in l)
    return ident


def setup(cx):
    cx.mem.update(field=0, shield=0, nfield=0)


def turn_start(cx):
    cx.mem["nfield"] = 0


def skill_use(cx, skill):
    me = cx.me
    me.st.pop(LOAD, None)
    if skill["id"] == S2 and me.get("Charge", True) >= 6 and cx.mem["nfield"] < 2:   # 이 스킬이 충전 횟수 6 을 소모하는 사용
        cx.mem["nfield"] += 1
        amt = min(8, me.get("Charge") + 2)
        cx.mem["field"] += amt
        me.st.pop(FIELD, None)
        me.add(FIELD, cx.mem["field"])
        sh = amt * 5   # W사 직원: 보호막 계수 5
        cx.mem["shield"] += sh
        me.add("보호막", sh)
    if skill["id"] != S3:
        return
    pot, cnt = me.get("Charge"), me.get("Charge", True)
    if (pot >= 2 and 7 <= cnt < 15) or cnt >= 15:   # 이 스킬이 충전 횟수를 소모하는 조건
        me.add(LOAD, min(6, pot))


def turn_end(cx):
    me = cx.me
    if me.get("Charge") >= 1:
        me.add("합 위력 증가", 1, 0, True)
    if cx.mem["field"]:
        n = cx.mem["field"] - (1 if me.get("보호막") <= 0 else 0)   # 역장 보호막을 다 잃었으면 1 감소
        if n > 0:
            me.add("Charge", 0, n)   # 턴 종료 시 충전 횟수를 역장 수치만큼
        me.st.pop(FIELD, None)
        cx.mem.update(field=0, shield=0)
    return None
