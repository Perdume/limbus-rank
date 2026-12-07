"""어금니 사무소 해결사 이상: [버림] (S2·S3 [사용시] 가장 낮은 등급 스킬 버림 -> 버려진 S1·S2 의 '버려지면 진동 횟수 4')."""
NOTE = ("S2 도박수·S3 어금니 갈기 '[사용시] 자신의 모든 스킬 슬롯에서 등급이 가장 낮은 스킬 1개를 버림': 시뮬은 한 턴에 손패 2장 중 "
        "등급이 높은 것을 쓰므로 남은 한 장(S1 또는 S2)이 버려진다. S1·S2 '이 스킬이 버려지면 자신의 [진동] 횟수 4 증가' 를 "
        "그때 준다 (S2·S3 [사용시], S3 의 '[진동] 횟수 10 소모' 앞). 공통 규칙은 이 줄을 그 스킬을 쓸 때 절반으로 붙였다: TEXT 로 지운다. "
        "가정: 버린 카드는 손패에서 빠지지 않는다 (덱 순환은 그대로). 수비 '가드' 의 버림은 시뮬이 수비를 쓰지 않아 넣지 않음 "
        "(2026-12-07 이상 미반영 점검, 엔진 스레드와 경계: [버림]은 개별 스크립트 몫)")
DISCARDERS = {1010502, 1010503}
LINE = "이 스킬이 버려지면 자신의 진동 횟수 4 증가"
GAIN = 4


def TEXT(ident):
    for s in ident.get("skills", []):
        if LINE in s.get("desc_kr", ""):
            s["desc_kr"] = "\n".join(x for x in s["desc_kr"].split("\n") if LINE not in x)
    return ident


def skill_use(cx, skill):
    if skill["id"] in DISCARDERS:
        cx.me.add("Vibration", 0, GAIN)
