"""LCCB 대리 료슈: S3 '대.박' 3코인 크리티컬 시 [진동]·[파열] 위력과 횟수 2배 부여."""
NOTE = ("S3 '대.박' 3코인 '[크리티컬 적중 시] 진동, 파열 의 위력과 횟수가 2배로 부여됨': 공통 규칙은 이 줄을 읽지 못했다. "
        "TEXT 로 지우고 3코인이 크리티컬로 적중하면 같은 코인의 [진동] 4·횟수 2, [파열] 4·횟수 2 를 한 번 더 준다 "
        "(진동 폭발은 설명문 순서대로 먼저 나간다). S1 '크리티컬 적중 시 대상의 정신력 8 감소'는 보스 정신력을 세지 않아 넣지 않는다")
S3, COIN = 1040603, 2
LINE = "[크리티컬 적중 시] 진동, 파열 의 위력과 횟수가 2배로 부여됨"


def TEXT(ident):
    for s in ident["skills"]:
        if s["id"] == S3:
            s["coins"][COIN]["desc_kr"] = [x for x in s["coins"][COIN]["desc_kr"] if x.strip() != LINE]
    return ident


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S3 and i == COIN and crit:
        cx.tg.add("Vibration", 4, 2)
        cx.tg.add("Burst", 4, 2)
    return None
