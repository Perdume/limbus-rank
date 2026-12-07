"""멀티크랙 사무소 해결사 히스클리프: S2 '[충전] 횟수를 소모했으면, [방어 레벨 감소] 2 부여'."""
NOTE = ("S2 '광전 표식' 코인 1·2 '[적중시] [충전] 횟수를 소모했으면, [방어 레벨 감소] 2 부여': 공통 규칙이 조건을 판정하지 못해 절반으로 넣었다. "
        "같은 스킬의 '[사용시] [충전] 횟수를 10 소모하여 코인 위력 +2'가 실제로 소모했는지(이번 스킬 소모 장부)로 판정한다. TEXT 로 그 줄을 지우고 스크립트가 준다")
S2 = 1070902
LINE = "[적중시] [충전] 횟수를 소모했으면, [방어 레벨 감소] 2 부여"


def TEXT(ident):
    for s in ident["skills"]:
        if s["id"] == S2:
            for c in s["coins"]:
                c["desc_kr"] = [d for d in c["desc_kr"] if d.strip() != LINE]
    return ident


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S2 and i in (0, 1) and (cx.spent or {}).get("Charge"):
        cx.tg.add("방어 레벨 감소", 2)
