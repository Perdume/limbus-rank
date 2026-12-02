"""눈물로 벼려낸 검 로쟈: [가호]·[절망]과 [지키는 검]·[꿰뚫는 검]."""
NOTE = ("턴 시작 시 정신력이 0 이상이면 [가호], 0 미만이면 [절망] (둘 중 하나만). "
        "[가호] 정의: 턴 시작 시 정신력 8당 [지키는 검] 1 (최대 5). [절망] 정의: 정신력 -8당 [꿰뚫는 검] 1 (최대 5). "
        "[꿰뚫는 검] 정의: 턴 시작 시 수치 1당 [공격 레벨 증가] 1. 두 검은 한 턴짜리라 턴 종료에 사라진다 (정적 데이터 VolatileBuff). "
        "[눈물 벼리기] (최대 3)는 수비 두 스킬의 '[턴 종료 시] [눈물 벼리기]가 3 미만이면 정신력 15 감소하고 1 얻음, 보유 수치 x 15 정신력 추가 감소'로만 얻는다. "
        "가정: 시뮬은 수비를 쓰지 않으므로 수비로 바꿔 쓰는 비율을 섬궁(10213)과 같은 config extra_swap_rate (0.15)로 두고 턴 종료에 그 확률로 얻는다 "
        "(공격은 그대로 둔다). 정의 효과(턴 시작 깊은 눈물, 1개당 기본 공격 피해량 +10%)와 3개 소모 패시브는 넣지 않는다")
G, D, PS, PC = "가호", "절망", "지키는 검", "꿰뚫는 검"
T = "눈물 벼리기"
SOURCES = {"me": {G, D, PS, PC, T}}
OWNS = {T}


def _rate():
    import json
    import os
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return float(json.load(f)["assumptions"].get("extra_swap_rate", 0.15))
    except (OSError, ValueError, KeyError):
        return 0.15


P_DEF = _rate()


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


def setup(cx):
    import random
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 수비 판정은 따로 굴린다 (공용 난수를 흔들지 않게)


def turn_end(cx):
    u = cx.me
    n = u.get(T)
    if n < 3 and cx.mem["r"].random() < P_DEF:
        u.sp = max(-40, u.sp - 15 - 15 * n)   # 패시브: 이 감소로는 -40 아래로 내려가지 않음
        u.add(T, 1)
