"""W사 4등급 정리 요원 - CCA 히스클리프: S3 코인4 '소모한 [충전] 횟수만큼 이 코인의 위력 증가', 패시브 [충전] 최대치 초과 피해량."""
NOTE = ("S3 코인4 '[코인 시작 시] [충전] 횟수를 최대 10까지 소모하여, (이 코인에서 소모한 [충전] 횟수)만큼 이 코인의 위력이 증가': "
        "공통 규칙은 소모만 하고 위력을 주지 않았다. TEXT 로 소모 부분만 남기고, 코인4 적중 때 그 코인에서 소모한 횟수(소모 장부 차이)만큼 "
        "위력이 오른 몫의 피해(소모량 x 그 코인의 위력당 피해)를 더한다 (합 위력 몫은 넣지 않음). "
        "패시브 '자신의 스킬로 [충전] 횟수 최대치를 초과하여 [충전] 횟수를 얻으면, 최대치를 초과한 [충전] 횟수 1 당 해당 스킬 피해량 +3% (최대 15%)': "
        "공통 규칙이 '[충전] 횟수 1당 +3%'로 읽어 거의 늘 +15% 였다. TEXT 로 지우고, 이 인격 스킬의 코인 적중 [충전] 횟수 획득(S1 코인1 4, S2 코인1 6, "
        "S3 코인1·2 앞면 1, 코인3 앞면 2)이 최대치 20 을 넘긴 양을 세어 그 스킬의 다음 코인부터 피해량에 붙인다. "
        "[사용시] 소모(S2 6, S3 10 이상이면 10)는 코인1 앞 횟수에서 뺀다")
S1, S2, S3 = 1071301, 1071302, 1071303
CMAX = 20
GAIN = {(S1, 0): (4, False), (S2, 0): (6, False), (S3, 0): (1, True), (S3, 1): (1, True), (S3, 2): (2, True)}
C4 = "[코인 시작 시] [충전] 횟수를 최대 10까지 소모하여, (이 코인에서 소모한 [충전] 횟수)만큼 이 코인의 위력이 증가"
C4_NEW = "[코인 시작 시] [충전] 횟수를 최대 10까지 소모"
OVER = "자신의 스킬로 [충전] 횟수 최대치를 초과하여 [충전] 횟수를 얻으면, 최대치를 초과한 [충전] 횟수 1 당 해당 스킬 피해량 +3% (최대 15%)"


def TEXT(ident):
    for s in ident["skills"]:
        for c in s["coins"]:
            c["desc_kr"] = [C4_NEW if d.strip() == C4 else d for d in c["desc_kr"]]
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if l.strip().lstrip("- ").strip() != OVER)
    return ident


def skill_use(cx, skill):
    n = cx.me.get("Charge", True)
    if skill["id"] == S2 and n >= 6:
        n -= 6
    elif skill["id"] == S3 and n >= 10:
        n -= 10
    cx.mem["cc"] = n
    cx.mem["ov"] = 0
    cx.mem["sp0"] = None


def coin_hit(cx, skill, i, head, crit):
    d = (cx.me.state.get("_hit") or 0) * 0.03 * min(5, cx.mem.get("ov", 0))
    if skill["id"] == S3 and i == 3 and cx.mem.get("sp0") is not None:
        used = cx.spent.get("Charge", 0) - cx.mem["sp0"]
        p = cx.me.state.get("스킬 위력") or 0
        if used > 0 and p > 0:
            d += used * (cx.me.state.get("_hit") or 0) / p
    g = GAIN.get((skill["id"], i))
    cur = cx.me.get("Charge", True)
    if g and (head or not g[1]):
        prev = cx.mem.get("cc", cur)
        if prev + g[0] > CMAX:
            cx.mem["ov"] = cx.mem.get("ov", 0) + prev + g[0] - CMAX
    cx.mem["cc"] = cur
    if skill["id"] == S3 and i == 2:
        cx.mem["sp0"] = cx.spent.get("Charge", 0)   # 코인4 의 '코인 시작 시' 소모 앞
    return d
