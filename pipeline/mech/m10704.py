"""N사 작은 망치 히스클리프: S3 '[앞면 적중시] 피해량 10% 만큼 추가 피해', S2 [더하기 코인 약화]."""
NOTE = ("S3 '미약한 단죄' 코인 1~3 '[앞면 적중시] 피해량 10% 만큼 추가 피해'를 공통 규칙이 읽지 못해 0 이었다. "
        "TEXT 로 '[앞면 적중시] 이 코인의 피해량 +10%'로 고쳐 쓴다 (추가 피해 = 그 코인 피해의 10%). "
        "S2 '[앞면 적중시] 다음 턴에 더하기 코인 약화 2 부여' (정의: 이번 턴 동안 더하기 코인 위력 -N): 공통 규칙의 한 턴 디버프 계산(std_bonus)에 없다. "
        "보스 코인은 3개(ENEMIES boss)이고 앞면은 반쯤 나오므로, 턴 시작에 대상의 [더하기 코인 약화] N 을 [공격 위력 감소] N x 1.5 (반올림)로 바꿔 "
        "적의 합 위력을 깎는다 (가정). [못]의 정의(턴 시작 시 출혈)는 엔진의 대상 보유 상태 정의 해석 몫")
OLD = "[앞면 적중시] 피해량 10% 만큼 추가 피해"
NEW = "[앞면 적중시] 이 코인의 피해량 +10%"
WEAK = "더하기 코인 약화"
HEADS = 1.5


def TEXT(ident):
    for s in ident["skills"]:
        for c in s["coins"]:
            c["desc_kr"] = [NEW if d.strip() == OLD else d for d in c["desc_kr"]]
    return ident


def turn_start(cx):
    n = cx.tg.get(WEAK)
    if n:
        cx.tg.add("공격 위력 감소", int(round(n * HEADS)))
