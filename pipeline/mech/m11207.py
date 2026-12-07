"""쌍갈고리 해적단 부선장 그레고르: 패시브 '총알은 비싸다고' ([탄환] 7, [부당 수익] 쌓기와 탄환 코인 추가 피해)."""
NOTE = ("2026-12-07 그레고르 점검: 패시브의 [부당 수익] 줄을 공통 규칙이 하나도 읽지 못했고, [탄환]은 턴마다 7 로 다시 채워졌으며 "
        "S3 2코인 '탄환 1 소모'(데이터 UseBullet)는 장부에서 빠지지 않았다. 패시브 줄 넷을 TEXT 로 빼고 스크립트가 낸다: "
        "[탄환]은 시행 시작에 7 (전투 하나), S3 2코인 적중 때 1 소모. [부당 수익]은 대상에게 [출혈]이 있을 때 앞면 적중마다 1 (최대 4). "
        "탄환을 소모하는 코인 적중 시 [부당 수익]을 전부 소모해 그 코인 피해(me.state['_hit'])의 (25 x 소모량)% 를 더한다. "
        "[탄환]이 없으면 대신 크리티컬 적중 시 전부 소모해 (5 x 소모량)%. "
        "가정: 같은 코인에서는 소모를 먼저 하고 (그 코인 앞면의 [부당 수익]은 다음에 쓴다). "
        "S3 2코인 '크리티컬 피해량 +100%', 1·2스킬 '+50%' 는 공통 규칙(크리티컬 피해 증가) 몫")
LINES = ("- 상시 적용 : 탄환 7개 보유",
         "- 출혈이 부여된 대상에게 앞면 적중시 부당 수익을 얻음. (최대 4)",
         "- 탄환 소모하는 코인 적중 시 부당 수익을 전부 소모하여, 피해량의 (25 x 소모한 부당 수익)% 만큼 추가 피해를 줌.",
         "- [탄환]이 없는 경우, 대신 크리티컬 적중 시 부당 수익을 전부 소모하여, (5 x 소모한 부당 수익)%만큼 추가 피해를 줌")
BUL, GAIN = "탄환", "부당 수익"
OWNS = {BUL}
SOURCES = {"me": {BUL, GAIN}}
S3, BUL_COIN, BUL_N, GAIN_CAP = 1120703, 1, 7, 4


def TEXT(ident):
    for p_ in ident["passives"]:
        for l_ in LINES:
            p_["desc_kr"] = p_["desc_kr"].replace(l_, "")


def setup(cx):
    cx.me.st[BUL] = [BUL_N, 1]


def coin_hit(cx, skill, i, head, crit):
    u = cx.me
    g = u.get(GAIN)
    extra = 0.0
    if skill["id"] == S3 and i == BUL_COIN and u.get(BUL):
        u.spend(BUL, 1)
        if g:
            extra = u.state.get("_hit", 0.0) * 0.25 * g
            u.st.pop(GAIN, None)
    elif crit and not u.get(BUL) and g:
        extra = u.state.get("_hit", 0.0) * 0.05 * g
        u.st.pop(GAIN, None)
    if head and cx.tg.get("Laceration") and u.get(GAIN) < GAIN_CAP:
        u.add(GAIN, 1)
    return extra
