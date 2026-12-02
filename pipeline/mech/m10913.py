"""눈물로 벼려낸 검 로쟈: [가호]·[절망]과 [지키는 검]·[꿰뚫는 검]."""
NOTE = ("턴 시작 시 정신력이 0 이상이면 [가호], 0 미만이면 [절망] (둘 중 하나만). "
        "[가호] 정의: 턴 시작 시 정신력 8당 [지키는 검] 1 (최대 5). [절망] 정의: 정신력 -8당 [꿰뚫는 검] 1 (최대 5). "
        "[꿰뚫는 검] 정의: 턴 시작 시 수치 1당 [공격 레벨 증가] 1. 두 검은 한 턴짜리라 턴 종료에 사라진다 (정적 데이터 VolatileBuff)")
G, D, PS, PC = "가호", "절망", "지키는 검", "꿰뚫는 검"
SOURCES = {"me": {G, D, PS, PC}}


def turn_start(cx):
    u = cx.me
    sp = u.sp
    for k in (G, D, PS, PC):
        u.st.pop(k, None)
    if sp >= 0:
        u.add(G, 1)
        n = min(5, sp // 8)
        if n:
            u.add(PS, n)
    else:
        u.add(D, 1)
        n = min(5, (-sp) // 8)
        if n:
            u.add(PC, n)
            u.add("공격 레벨 증가", n)
