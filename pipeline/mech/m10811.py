"""흑운회 부조장 이스마엘: [흑운도] 정의 효과 (2026-12-07 인격별 미반영 점검)."""
NOTE = ("[흑운도]는 패시브 '몰려드는 검은 구름'의 '전투 시작시 … 아군 흑운회 소속 인격이 2명 이상이면 [흑운도] 1 얻음'으로 얻는다 "
        "(소속 인원 조건은 공통 규칙이 소속 덱을 가정해 켠다). 정의 '참격 위력 1 증가 / 참격 스킬로 공격 적중시 출혈 1 부여'는 "
        "공통 규칙이 읽지 않는 버프 정의 꼴이라 여기서 넣는다: 보유 중 참격 스킬을 쓰면 그 턴 [참격 위력 증가] 1 (게임 공용 버프와 같은 최종 위력 +1), "
        "참격 스킬의 코인이 적중할 때마다 대상에게 [출혈] 1 부여 (위력 1, 없던 출혈이면 횟수 1)")
NOTE += (" / 2026-12-11 Gemini 대조: S2 '날카로운 칼날'의 '- 자신 포함 흑운회 소속이 6명 이상이면 …' 두 줄을 공통 규칙이 잘못 읽었다. "
         "스킬 줄 '대신 5명에게 [피해량 증가] 4 부여'는 '대신'을 떼고 나니 '아군' 낱말이 없어 대상(적)에게 절반 확률로 [피해량 증가] 4 를 줬고, "
         "그 상태가 대상의 효과 수에 들어가 1~3스킬 '대상이 보유한 부정적인 효과 1개당 피해량 +10%'를 부풀렸다 -> 아군 몫이라 TEXT 로 지운다. "
         "1코인 '- … 대신 [취약] 2 부여'는 머리 줄의 [앞면 적중시]·턴 당 1회를 잃고 코인 적중마다 절반 확률로 [취약] 2 를 주면서 [참격 취약] 1 도 그대로 줬다. "
         "흑운회 인격이 있는 수감자가 6명이라(ASSOC_N) 패시브 소속 인원 조건과 같이 소속 덱을 가정해 켠다: "
         "1코인 앞면 적중 때 [참격 취약] 1 대신 [취약] 2 (턴 당 1회). 데이터의 같은 부여(GiveBuffOnSucceedAttackHead1081102_Vulnerable2 = [참격 취약] 1)는 사본에서 뺀다")
import team as TM  # noqa: E402

R = "흑운도"
SOURCES = {"me": {R}}
S2 = 1081102
_ALLY = "- 자신 포함 흑운회 소속이 6명 이상이면 대신 5명에게 [피해량 증가] 4 부여"
_HEAD = "[앞면 적중시] [참격 취약] 1 부여 (턴 당 1회)"
_ALT = "- 자신 포함 흑운회 소속이 6명 이상이면, 대신 [취약] 2 부여"


def TEXT(ident):
    for s in ident["skills"]:
        if s["id"] != S2:
            continue
        s["desc_kr"] = "\n".join(x for x in s["desc_kr"].split("\n") if x.strip() != _ALLY)
        c = s["coins"][0]
        # 2026-12-12: '자신 포함 흑운회 소속이 6명 이상'은 소속 아군 가정 모드로 (pipeline/team.py). 안 되면 [참격 취약] 1 그대로, '대신' 줄만 지운다
        if _ALT in c["desc_kr"] and 1 + TM.allies(10811, "흑운회", 5) < 6:
            c["desc_kr"] = [d for d in c["desc_kr"] if d != _ALT]
        elif _ALT in c["desc_kr"] and _HEAD in c["desc_kr"]:
            c["desc_kr"] = [("[앞면 적중시] [취약] 2 부여 (턴 당 1회)" if d == _HEAD else d) for d in c["desc_kr"] if d != _ALT]
            s["buffs"] = [b for b in s["buffs"] if not (b["when"] == "coin1" and b["script"].startswith("GiveBuffOnSucceedAttackHead1081102"))]
    return ident


def _slash(skill):
    return skill.get("atk_type_kr") == "참격"


def skill_use(cx, skill):
    if cx.me.get(R) and _slash(skill):
        cx.me.add("참격 위력 증가", 1)


def coin_hit(cx, skill, i, head, crit):
    if cx.me.get(R) and _slash(skill):
        cx.tg.add("Laceration", 1)
