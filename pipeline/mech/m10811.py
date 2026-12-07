"""흑운회 부조장 이스마엘: [흑운도] 정의 효과 (2026-12-07 인격별 미반영 점검)."""
NOTE = ("[흑운도]는 패시브 '몰려드는 검은 구름'의 '전투 시작시 … 아군 흑운회 소속 인격이 2명 이상이면 [흑운도] 1 얻음'으로 얻는다 "
        "(소속 인원 조건은 공통 규칙이 소속 덱을 가정해 켠다). 정의 '참격 위력 1 증가 / 참격 스킬로 공격 적중시 출혈 1 부여'는 "
        "공통 규칙이 읽지 않는 버프 정의 꼴이라 여기서 넣는다: 보유 중 참격 스킬을 쓰면 그 턴 [참격 위력 증가] 1 (게임 공용 버프와 같은 최종 위력 +1), "
        "참격 스킬의 코인이 적중할 때마다 대상에게 [출혈] 1 부여 (위력 1, 없던 출혈이면 횟수 1)")
R = "흑운도"
SOURCES = {"me": {R}}


def _slash(skill):
    return skill.get("atk_type_kr") == "참격"


def skill_use(cx, skill):
    if cx.me.get(R) and _slash(skill):
        cx.me.add("참격 위력 증가", 1)


def coin_hit(cx, skill, i, head, crit):
    if cx.me.get(R) and _slash(skill):
        cx.tg.add("Laceration", 1)
