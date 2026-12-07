"""에드가 가문 승계자 그레고르: 패시브 '끝 없는 악몽' 정신력 차이 단계, S3 4코인 [침잠] 흡수."""
NOTE = ("패시브 '전투 시작 시 이전 턴 시작 시와의 정신력 차이 5 당 [피해량 증가] 1, [취약] 1 얻음 (최대 5)' 을 공통 규칙은 '5 당' 을 읽지 못해 "
        "매 턴 [피해량 증가] 1, [취약] 1 로 냈다 (2026-12-07 그레고르 점검). TEXT 로 그 줄을 빼고, 턴 시작 훅에서 지난 턴 시작 때 정신력과의 차이(절댓값) 5 당 "
        "1 씩 (최대 5) 둘 다 얻는다. 첫 턴은 비교할 이전 턴이 없어 0. "
        "S3 '악몽 사냥' 4코인 '대상의 [침잠]을 10 흡수하여 … 50% 확률로 [침잠]을 흡수하지 않고 위 효과 발동': 공통 규칙은 버프만 내고 흡수를 하지 않았다. "
        "코인 적중 훅에서 절반 확률로 대상 [침잠] 위력을 10 (있는 만큼) 뺀다 (버프는 공통 규칙 그대로). "
        "가정: 10 미만이면 있는 만큼 흡수한다")
PSV_LINE = "- 전투 시작 시 이전 턴 시작 시와의 정신력 차이 5 당 [피해량 증가] 1, [취약] 1 얻음 (최대 5)"
S3, ABSORB = 1120903, 10


def TEXT(ident):
    for p_ in ident["passives"]:
        p_["desc_kr"] = p_["desc_kr"].replace(PSV_LINE, "")


def turn_start(cx):
    sp, prev = cx.me.sp, cx.mem.get("sp0")
    cx.mem["sp0"] = sp
    if prev is None:
        return
    n = min(5, abs(sp - prev) // 5)
    if n:
        cx.me.add("피해량 증가", n)
        cx.me.add("취약", n)


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] != S3 or i != 3 or cx.rnd.random() < 0.5:
        return
    v = cx.tg.st.get("Sinking")
    if v:
        v[0] -= min(ABSORB, v[0])
        if v[0] <= 0:
            cx.tg.st.pop("Sinking", None)
