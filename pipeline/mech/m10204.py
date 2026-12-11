"""쥐는 자 파우스트: 대상의 [못] 정의 (턴 시작 출혈, 턴 종료 절반)와 [주시] (관통·타격 받는 피해 +20%) (2026-12-07 파우스트 점검)."""

NOTE = ("[못] 정의 '턴 시작 시 출혈 1을 얻고, 출혈 횟수가 {0} 증가. 턴 종료 시 수치가 절반으로 감소 (소수점 버림)'는 대상에게 건 고유 자원이라 "
        "공통 규칙(자기 자원 정의만 읽음)이 안 돌려, 못이 줄지 않고 8턴째 평균 15 까지 쌓였고 (S3 '못 5 이상 +70%'가 부풀음) 못에서 나오는 출혈은 0 이었다. "
        "{0} 은 못 수치로 읽는다 (가정). 턴 시작에 대상 출혈 위력 1, 횟수 +못, 턴 종료에 못을 절반으로. "
        "[주시] 정의 '이번 턴동안 관통, 타격 속성 스킬로 받는 피해 +20%': 이 인격 스킬은 모두 관통·타격이라 스킬마다 "
        "'대상에게 [주시]가 있으면, 피해량 +20%' 줄을 더한다 (TEXT, 공통 규칙이 조건 피해로 읽는다). 주시는 S2 3코인이 다음 턴에 부여하는 한 턴짜리. "
        "처치 효과(정신력·광신)는 보스전이라 넣지 않는다")
NAIL, MARK = "못", "주시"
SOURCES = {"tg": {NAIL, MARK}}   # 엔진이 대상 보유 자원 정의를 새로 읽게 되어도 이 둘은 이 스크립트 몫
LINE = "대상에게 [주시]가 있으면, 피해량 +20%"


FANATIC = "대상이 N사 광신도면 광신 2 부여"   # 보스는 N사 광신도가 아니다: 공통 규칙이 괄호 없는 상태 이름을 읽게 되며(2026-12-11) 말없이 절반으로 걸리던 줄


def TEXT(ident):
    for s_ in ident["skills"]:
        if s_.get("atk_type_kr") in ("관통", "타격") and LINE not in s_["desc_kr"]:
            s_["desc_kr"] = (s_["desc_kr"] + "\n" + LINE).strip()
    for p_ in ident["passives"]:
        p_["desc_kr"] = "\n".join(x for x in p_["desc_kr"].split("\n") if x.strip() != FANATIC)


def turn_start(cx):
    n = cx.tg.get(NAIL)
    if n:
        cx.tg.add("Laceration", 1, n)


def turn_end(cx):
    n = cx.tg.get(NAIL)
    if n:
        v = cx.tg.st[NAIL]
        v[0] = n // 2
        if not v[0]:
            cx.tg.st.pop(NAIL, None)
