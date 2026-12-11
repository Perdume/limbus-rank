"""LCE E.G.O:: AEDD 그레고르: [충전] 위력 = 누적 [충전] 횟수 소모 10당 1. 공통 규칙이 못 읽는 소모 길(E.G.O 패시브·전투 종료 초과분)과 [고전압 외피]."""
NOTE = ("[충전] 위력은 패시브 '전투 중 누적으로 자신의 [충전] 횟수 10을 소모할 때마다 [충전] 1 얻음' 하나로만 생긴다 (시작 위력 0, 정의상 위력 감소 없음). "
        "공통 규칙의 누적 장부는 설명문 소모 이벤트(S2 5, S3 10, 출력 최대 10+최대 10)만 세므로, 그 줄은 TEXT 로 빼고 스크립트가 [충전] 횟수 소모를 "
        "모두(spend 를 감싸서) 한 장부로 센다. 더하는 소모 길: "
        "(1) E.G.O AEDD 패시브 '교류 방출' (앞면 적중 시 [충전] 횟수 2 소모, 아군 1명 횟수 +1) + 패시브 '교류 방출 지원' "
        "(그때 횟수가 12 이하면 횟수 대신 보호막·체력 4 를 씀, 체력 25% 이상일 때만): 앞면 적중마다 횟수가 12 초과면(또는 체력 25% 미만이고 2 이상이면) 2 소모. "
        "(2) 패시브 '전투 종료 시 횟수가 12 초과면 초과분을 최대 8 소모' (자신의 [충전] 3 이상이면 꺼짐): 턴 종료 훅 맨 앞(횟수 1 감소 전)에. "
        "얻는 길: S3 '[전투 시작시] [고전압 외피]를 [충전]만큼 (최대 5)' -> 정의 '턴 종료 시 충전 횟수를 외피 수치만큼 얻고 소멸' (전투 종료 소모 뒤). "
        "가정: E.G.O AEDD 를 장착(동기화 2 이상)한 채 싸운다 (인격 패시브가 그 E.G.O 패시브를 전제로 쓰였다). "
        "가정: 자신보다 편성 순서가 빠른 아군이 있고 그중 [충전]을 가진 아군이 있다 (충전 덱): 초과분 소모가 켜지고, 공명 효과의 '자신 횟수 +4' 갈래는 없다. "
        "가정: E.G.O 패시브는 코인의 [적중시] 효과 뒤에 판정한다. 체력·보호막 4 지불과 [광전](한 턴 스킬 하나라 자신이 다시 맞히지 못함)·수비 스킬 외피는 피해에 안 들어가 뺀다. "
        "결과(200 시행): 시행당 소모 43 (설명문 26, E.G.O 17, 전투 종료 0.6), 턴 시작 [충전] 평균 0·0.3·0.7·1.0·1.5·2.0·2.6·3.2, 5 이상은 8번째 턴에 2.5% 시행뿐. "
        "REAL: S3 의 '[충전] 5 이상'은 [충전] 3 이상이면 S3 가 '출력 최대'로 바뀌므로(한 턴 스킬 하나) 구조상 못 채우고, "
        "S1·S2 의 '5 이상'은 마지막 턴에 S1·S2 사용의 0.3~1% 만 채운다 (시드에 따라 0 번이 될 수 있어 절반으로 돌리지 않는다). "
        "2026-12-07 그레고르 점검: [전하침]이 장부에 한 번도 안 들어왔다 (S3·출력 최대 3코인 부여 줄을 공통 규칙이 못 읽음). "
        "3코인 적중 시 자신의 [충전]만큼 다음 턴에 대상 [전하침] (최대 5), [충전] 5 이상이면 대신 이번 턴과 다음 턴에 5 (턴당 1회). "
        "정의: [충전] 횟수를 얻거나 소모하는 스킬로 받는 피해량 수치당 4% (최대 20%), 질투 스킬이면 8% (최대 40%), 최댓값 5, 턴 종료 시 1 감소. "
        "이 인격의 공격 스킬은 모두 [충전] 횟수를 얻거나 쓰므로 코인 적중마다 그 코인 피해(me.state['_hit'])에 비율을 곱해 더한다. "
        "가정: 감소는 턴 종료 1 만 센다 (팀원의 충전 스킬로 맞을 때의 감소는 모형 밖)")
CH, EXO = "Charge", "고전압 외피"
CUM_LINE = "전투 중 누적으로 자신의 [충전] 횟수 10을 소모할 때마다 [충전] 1 얻음"
SOURCES = {"me": {EXO}}
REAL = {f"r|{s}|None|[사용시] 자신의 [충전]이 5 이상이면, 코인 위력 +1" for s in (1121501, 1121502, 1121503)}
EGO_FREE, EGO_HP = 12, 25     # 교류 방출 지원: 횟수 12 이하·체력 25% 이상이면 횟수 대신 체력
OVER, OVER_MAX, OFF_AT = 12, 8, 3   # 전투 종료: 12 초과분 최대 8 소모, [충전] 3 이상이면 꺼짐
S3_IDS = (1121503, 1121505)
STING = "전하침"
STING_PCT = {"질투": (0.08, 0.40)}   # 그 밖 속성: (0.04, 0.20)   # 고압 전류 방전 (출력 최대로 바뀌어도 [전투 시작시]는 S3 슬롯의 것)


def TEXT(ident):
    for p_ in ident["passives"]:   # 누적 소모 줄: 스크립트가 모든 소모를 한 장부로 센다 (공통 규칙과 두 번 세지 않게 뺀다)
        p_["desc_kr"] = p_["desc_kr"].replace(CUM_LINE, "")
    # S3 '[전투 시작시] [고전압 외피]를 [충전]만큼 얻음 (최대 5)' 은 skill_use 가 낸다. 데이터 부여(HighVoltageExoshell 1,
    # GiveBuffOnBattleStartByDuplicateStack_Charge)는 공통 규칙이 '양을 못 읽는 조건부 부여'로 보고 절반 확률로 1 을 또 줬다 (2026-12-11 Gemini 대조) -> 뺀다
    for s_ in ident["skills"]:
        if s_["id"] in S3_IDS:
            s_["buffs"] = [b for b in s_["buffs"] if b["keyword"] != "HighVoltageExoshell"]


def setup(cx):
    u = cx.me
    o_spend = u.spend
    cx.mem["cum"] = 0

    def spend(k, n=None, count=False):
        got = o_spend(k, n, count)
        if k == CH and count and got:
            cx.mem["cum"] += got
            while cx.mem["cum"] >= 10:
                cx.mem["cum"] -= 10
                u.add(CH, 1, 0)
        return got
    u.spend = spend


def skill_use(cx, skill):
    if skill["id"] in S3_IDS:
        n = min(5, cx.me.get(CH))
        if n:
            cx.me.add(EXO, n)


def coin_hit(cx, skill, i, head, crit):
    t = cx.tg
    extra = 0.0
    st = t.get(STING)
    if st:   # [전하침]: 이 스킬(충전 스킬)로 받는 피해량 증가
        per, cap = STING_PCT.get(skill.get("sin_kr"), (0.04, 0.20))
        extra = cx.me.state.get("_hit", 0.0) * min(cap, per * st)
    if skill["id"] in S3_IDS and i == 2:
        ch = cx.me.get(CH)
        if ch >= 5 and cx.mem.get("sting_turn") != cx.turn:
            cx.mem["sting_turn"] = cx.turn
            t.add(STING, 5)
            t.add(STING, 5, nxt=True)
        elif ch and ch < 5:
            t.add(STING, min(5, ch), nxt=True)
    _ego(cx, head)
    return extra


def _ego(cx, head):
    if not head:
        return
    u = cx.me
    c = u.get(CH, True)
    if c <= EGO_FREE and u.state.get("체력%", 100) >= EGO_HP:
        return   # 횟수 대신 체력·보호막 4
    if c >= 2:
        u.spend(CH, 2, True)


def turn_end(cx):
    if cx.tg.get(STING):
        cx.tg.add(STING, -1)
    u = cx.me
    c = u.get(CH, True)
    if c > OVER and u.get(CH) < OFF_AT:
        u.spend(CH, min(OVER_MAX, c - OVER), True)
    n = u.get(EXO)
    if n:
        u.st.pop(EXO, None)
        u.add(CH, 0, n)
