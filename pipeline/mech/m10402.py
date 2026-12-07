"""남부 세븐 협회 6과 료슈: S3 '스워시' 합 승리 시 참격 취약 +2, 패시브 '반.갈' 참격 피해량."""
NOTE = ("S3 '스워시' '[합 승리시] 이 스킬에서 부여하는 참격 취약 2 추가 부여': 코인 1 [적중시] '다음 턴에 참격 취약 3 부여'(데이터 부여)에 "
        "합을 이겼으면 2 를 더한다 (다음 턴). 공통 규칙은 이 줄을 읽지 못했다. "
        "패시브 '반.갈' '이번 턴 참격 피해량 +10%': 공통 규칙은 공격 유형을 보지 않고 모든 스킬 피해량 +10% 로 넣었다 (S1 '슬래시'는 타격). "
        "TEXT 로 지우고 턴마다 [참격 피해량 증가] 1 (참격 스킬 피해량 +10%, 한 턴짜리)로 넣는다. 패시브 발동 조건(탐식 5 보유)은 다른 패시브처럼 늘 켜짐")
S3, COIN = 1040203, 0
WIN_LINE = "이 스킬에서 부여하는 참격 취약 2 추가 부여"
PSV_LINE = "이번 턴 참격 피해량 +10%"
VULN, EXTRA = "참격 취약", 2
SLASH_UP = "참격 피해량 증가"


def TEXT(ident):
    for s in ident["skills"]:
        if s["id"] == S3:
            s["desc_kr"] = "\n".join(x for x in s["desc_kr"].split("\n") if WIN_LINE not in x)
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if x.strip() != PSV_LINE)
    return ident


def turn_start(cx):
    cx.me.add(SLASH_UP, 1)   # 한 턴짜리 (정의 '이번 턴 동안'): 턴 끝에 사라진다


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S3 and i == COIN and cx.won and not cx.mem.get("t") == cx.turn:
        cx.mem["t"] = cx.turn   # 스킬 한 번에 한 번 (코인 재사용이 없는 스킬이지만)
        cx.tg.add(VULN, EXTRA, 0, True)
