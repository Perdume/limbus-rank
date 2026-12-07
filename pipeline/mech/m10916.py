"""거미집 엄지 아비 로쟈: [예지안] 감소 -> [예지안 과열] -> [재장전]·'처분', S3 4코인 가속탄만큼 추가 진동 폭발."""
NOTE = ("2026-12-07 로쟈 미반영 점검: 공통 규칙에는 [예지안]이 줄어드는 길이 없어 늘 30 이었고, 과열·재장전·'처분' 순환이 없었다. "
        "[예지안] (정의: 최대 30, 턴당 최대 10 감소): 매 합마다 1 감소, S1·S2·체르보 [합 승리시] 남은 코인 수만큼, S3 [공격 시작 전] 최대 10, "
        "합 패배 시 '예지' 발동 5 / 일방 공격을 당하면 3 (턴당 1회). 합 횟수는 스크립트가 못 보므로 이기면 적 코인 3 + 깨진 내 코인 수, "
        "지면 내 코인 수 + 1 로 잡는다 (보스 ENEMIES n=3, 근사). "
        "0 이 되면 [예지안 과열] (정의: 공격 레벨 +3, 턴 시작 시 10 증가, 30 이면 [예지안]으로): 과열 동안 턴 시작에 [공격 레벨 증가] 3. "
        "과열된 턴 종료에 [재장전] (전투당 1회, [가속탄] 10) 과 다음 턴 '처분' 예약. 공통 규칙이 '[재장전] (전투당 1회)' 를 첫 턴 끝에 절반으로 "
        "주던 줄은 TEXT 로 지운다. '처분'은 TEXT 로 S1·S3 에 '[사용전] 자신의 [처분 예약]이 1 이상이면, '처분'으로 발동됨' 을 붙여 공통 규칙의 스킬 변환으로 쓴다 "
        "(S2 는 이미 '[가속탄]이 없으면 체르보' 변환이 있어 한 스킬에 변환 하나만 둘 수 있다: S2 를 뽑은 턴은 다음으로 미룸, 근사). "
        "'턴 시작 시 슬롯 내 처분이 있다면 [사냥 표적] 부여' 는 처분 예약이 있을 때만 주도록 TEXT 로 고친다. "
        "S3 4코인 '이 스킬에서 소모한 [가속탄]만큼 효과 추가 발동 (최대 2회)': 진동 폭발(진동 위력의 절반 피해, 횟수 1 감소)을 그만큼 더 한다. "
        "넣지 않은 것: '예지' 회피 반격(코닐리오 일방 공격), [가속하는 미래] 합마다 쌓임, [신(心) - 불명예], 합 승리 '감소한 수치 1당 피해량 +5%' "
        "(스킬 단위 [합 승리시] 피해량은 엔진 공통 몫)")
EYE, HOT, RES = "예지안", "예지안 과열", "처분 예약"
SOURCES = {"me": {EYE, HOT, RES}}
S1, S2, S3, CERVO, DISP = 1091601, 1091602, 1091603, 1091606, 1091607
WIN_DEC = (S1, S2, CERVO)
TURN_CAP, ENEMY_COINS = 10, 3
RELOAD = "- [재장전] (전투당 1회)"
HUNT_OLD = "턴 시작 시 슬롯 내 ‘처분’ 스킬이 있다면,"
HUNT_NEW = f"턴 시작 시 자신의 [{RES}]이 1 이상이면,"


def TEXT(ident):
    for s in ident.get("skills", []):
        if s["id"] in (S1, S3):
            s["desc_kr"] = f"[사용전] 자신의 [{RES}]이 1 이상이면, '처분'으로 발동됨\n" + s["desc_kr"]
    for p in ident.get("passives", []):
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if x.strip() != RELOAD).replace(HUNT_OLD, HUNT_NEW)
    return ident


def setup(cx):
    cx.mem.update(hot=0, reloaded=False, broke=False, dec=0)


def _dec(cx, n):
    u = cx.me
    v = u.get(EYE)
    n = min(n, v, TURN_CAP - cx.mem["dec"])
    if n <= 0 or cx.mem["hot"]:
        return
    cx.mem["dec"] += n
    if v - n <= 0:
        u.st.pop(EYE, None)
        u.st[HOT] = [1, 1]
        cx.mem["hot"] = 0.001   # 이번 턴 과열 (값은 턴 시작에 10씩)
        cx.mem["broke"] = True
    else:
        u.st[EYE][0] = v - n


def turn_start(cx):
    u = cx.me
    cx.mem["dec"] = 0
    cx.mem["yeji"] = False
    if cx.mem["hot"]:
        cx.mem["hot"] = int(cx.mem["hot"]) + 10
        if cx.mem["hot"] >= 30:
            cx.mem["hot"] = 0
            u.st.pop(HOT, None)
            u.st[EYE] = [30, 1]
        else:
            u.add("공격 레벨 증가", 3)


def skill_use(cx, skill):
    sid = skill["id"]
    cx.mem.update(sid=sid, n=len(skill.get("coins") or ()), hit=set(),
                  clash=bool(skill.get("can_clash", True)) and not cx.tg.state.get("흐트러짐"))
    if sid == DISP:
        cx.me.st.pop(RES, None)
    if sid == S3:
        _dec(cx, 10)


def coin_hit(cx, skill, i, head, crit):
    cx.mem["hit"].add(i)
    if skill["id"] == S3 and i == 3:
        for _ in range(min(2, int(cx.spent.get("가속탄", 0) or 0))):
            v = cx.tg.get("Vibration")
            if v:
                cx.kw += v * 0.5
                cx.tg.tick("Vibration", 1)


def attack_end(cx, skill):
    if cx.mem.get("clash"):
        left = len(cx.mem["hit"])
        _dec(cx, ENEMY_COINS + max(0, cx.mem["n"] - left))
        if skill["id"] in WIN_DEC:
            _dec(cx, left)
    cx.mem["clash"] = False


def turn_end(cx):
    if cx.mem.get("clash") and not cx.won:   # 합 패배 (공격 종료 훅이 안 불림): 합 횟수와 '예지' 발동
        _dec(cx, cx.mem["n"] + 1)
        _dec(cx, 5)
        cx.mem["yeji"] = True
    elif cx.hurt and not cx.mem.get("yeji"):
        _dec(cx, 3)
    cx.mem["clash"] = False
    if cx.mem.pop("broke", False):
        if not cx.mem["reloaded"]:
            cx.mem["reloaded"] = True
            cx.me.st["가속탄"] = [10, 1]
        cx.me.st[RES] = [1, 1]
