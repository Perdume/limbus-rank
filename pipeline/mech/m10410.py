"""로보토미 E.G.O::적안・참회 료슈: [적안]·[참회] 정의(단계), 패시브 'E.G.O 동화'·'거미대가리 / 해골바가지' 획득 줄, S3 정신력 회복, [하얗게 태워버렸군]."""
NOTE = ("[적안](최댓값 20) 정의: 기본 스킬 코인 효과의 [출혈] 부여 값 + 단계 (1단계 1~7: +1, 2단계 8~15 '적안 - 경계': +2, 3단계 16~20 '적안 - 포식': +3). "
        "기본 스킬(진심 대가리 터트리기 포함)을 쓰는 동안 대상에게 주는 [출혈] 위력에 단계만큼 더한다. "
        "[참회](최댓값 20) 정의: [참회]를 얻는 기본 스킬 코인 적중 시 (단계 x 2)만큼 정신력 회복, 턴 시작 시 최대 체력의 ([참회])%만큼 보호막. "
        "공통 규칙은 이 정의들을 돌리지 않았다. "
        "패시브 'E.G.O 동화' '[충전] 횟수를 획득할 때, 대신 [적안] 또는 [참회]를 얻음': 공통 규칙은 '상시' 로 읽어 한 번도 안 냈고 팀원 [충전] 공급이 "
        "[충전]으로 쌓였다. 자신이 얻는 [충전] 횟수를 둘 중 적은 쪽으로 돌린다 (가정: '진심 대가리 터트리기' 전환 조건 '각각 15 이상'에 맞춰 적은 쪽). "
        "패시브 '거미대가리 / 해골바가지' '[적안]을 얻는 코인 적중 시 대상에게 [출혈]이 있으면 [적안] 1 (턴 당 최대 3)', "
        "'[참회]를 얻는 코인 적중 시 자신의 정신력이 20 이상이면 [참회] 1 (턴 당 최대 3)': 공통 규칙은 '회' 없는 한도를 못 읽고, 모든 코인에 붙이고, "
        "정신력 조건을 빼 너무 많이 얻었다. TEXT 로 지우고 스크립트가 얻는 코인에만, 조건과 턴당 3 으로 낸다. 같은 패시브의 피해량 '([적안]/2)%', '([참회]/2)%' 줄은 "
        "TEXT 로 얻는 코인 줄에 옮겨 코인 규칙으로 판정한다 (2026-12-11, 전에는 어디서도 읽지 않아 0). "
        "S3 3코인 '([참회]-10)만큼 정신력 회복 (최소 0)', '진심 대가리 터트리기' 3코인 '(소모한 [참회]-5)만큼 정신력 회복'. "
        "[하얗게 태워버렸군] '다음 턴에' 얻어 그 턴 동안 [적안]·[참회]를 보유할 수 없음, 턴 종료 시 소멸 (공통 규칙은 그 자리에서 걸고 턴 끝에 지워 불이익이 없었다). "
        "가정: S3·진심 3코인과 [하얗게 태워버렸군]의 체력 회복은 넣지 않는다 (대상 최대 체력 비례라 보스전에선 늘 가득 참)")
RED, PEN, WB = "적안", "참회", "하얗게 태워버렸군"
BLEED, CHARGE = "Laceration", "Charge"
S1, S2, S3, TRUE = 1041001, 1041002, 1041003, 1041005
BASE = {S1, S2, S3, TRUE}
RED_COINS = {S1: {1}, S2: {1, 2}, S3: {0}}           # [적안]을 얻는 코인
PEN_COINS = {S1: {0}, S2: {0}, S3: {0, 1}}           # [참회]를 얻는 코인
PEN_HEAD = {(S3, 1)}                                 # 앞면일 때만 얻는 코인
TURN_CAP = 3
SP_MAX = 45
OWNS = {WB}
SOURCES = {"me": {RED, PEN, WB}}
DROP = ("[충전] 횟수를 획득할 때, 대신 [적안] 또는 [참회]를 얻음", "[적안]과 [참회]는 [충전] 위력의 영향을 받지 않음",
        "대상에게 [출혈]이 있으면, [적안] 1 얻음 (턴 당 최대 3)", "자신의 정신력이 20 이상이면 [참회] 1 얻음 (턴 당 최대 3)",
        "피해량이 ([적안]/2)%만큼", "피해량이 ([참회]/2)%만큼")
# 패시브 '거미대가리 / 해골바가지' 의 피해량 줄 (2026-12-11 Gemini 대조): 머리 줄 "[적안]/[참회]를 얻는 코인을 사용하여 적에게 적중 시" 아래라
# 그 코인에만 붙는다. 엔진은 패시브 계산식 피해량을 모든 코인에 붙이므로 TEXT 로 패시브에서 지우고 얻는 코인 줄로 옮긴다 (코인 규칙으로 판정).
# '대상의 정신력이 자신보다 낮으면 (정신력이 없는 대상일 경우, 0으로 계산)': 표준 보스는 정신력이 없어(사용자 결정, 0) 자신의 정신력이 1 이상이면.
RED_DMG = ("피해량이 ([적안]/2)%만큼 증가", "대상의 속도가 자신보다 3 이상 낮으면, 피해량이 ([적안]/2)%만큼 추가로 증가")
PEN_DMG = ("피해량이 ([참회]/2)%만큼 증가", "자신의 정신력이 1 이상이면, 피해량이 ([참회]/2)%만큼 추가로 증가")


def TEXT(ident):
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if not any(d in x for d in DROP))
    for s in ident["skills"]:
        for i, c in enumerate(s["coins"]):
            add = (RED_DMG if i in RED_COINS.get(s["id"], ()) else ()) + (PEN_DMG if i in PEN_COINS.get(s["id"], ()) else ())
            if add and not any(a in c["desc_kr"] for a in add):
                c["desc_kr"] = list(c["desc_kr"]) + list(add)
    return ident


def _stage(v):
    return 0 if v <= 0 else 1 if v <= 7 else 2 if v <= 15 else 3


def _sp(cx, n):
    cx.me.sp = min(SP_MAX, cx.me.sp + n)


def setup(cx):
    me, tg = cx.me, cx.tg
    o_me, o_tg = me.add, tg.add
    cx.mem.update(base=False, red=0, pen=0)

    def me_add(k, pot=0, cnt=0, nxt=False):
        if k == CHARGE and cnt > 0 and not nxt:   # 'E.G.O 동화': [충전] 횟수 대신 [적안] 또는 [참회]
            k = RED if me.get(RED) <= me.get(PEN) else PEN
            pot, cnt = cnt, 0
        if k in (RED, PEN) and not nxt and (pot > 0 or cnt > 0) and me.get(WB):
            return None   # [하얗게 태워버렸군]: 보유할 수 없음
        return o_me(k, pot, cnt, nxt)

    def tg_add(k, pot=0, cnt=0, nxt=False):
        if k == BLEED and pot > 0 and cx.mem["base"]:   # [적안] 단계만큼 기본 스킬 코인 [출혈] 부여 값 +
            pot += _stage(me.get(RED))
        return o_tg(k, pot, cnt, nxt)
    me.add, tg.add = me_add, tg_add


def turn_start(cx):
    cx.mem.update(red=0, pen=0, base=False)
    if cx.me.get(WB):   # 보유할 수 없음
        cx.me.st.pop(RED, None)
        cx.me.st.pop(PEN, None)
    p = cx.me.get(PEN)
    if p:
        cx.me.add("보호막", cx.hpmax * p / 100)


def skill_use(cx, skill):
    cx.mem["base"] = skill["id"] in BASE
    cx.mem["pen_used"] = cx.me.get(PEN)   # 진심: [사용시] 전부 소모 전 값


def coin_hit(cx, skill, i, head, crit):
    sid, me = skill["id"], cx.me
    if i in RED_COINS.get(sid, ()) and cx.tg.get(BLEED) and cx.mem["red"] < TURN_CAP:
        cx.mem["red"] += 1
        me.add(RED, 1)
    pen_coin = i in PEN_COINS.get(sid, ()) and (head or (sid, i) not in PEN_HEAD)
    if pen_coin:
        if me.sp >= 20 and cx.mem["pen"] < TURN_CAP:
            cx.mem["pen"] += 1
            me.add(PEN, 1)
        _sp(cx, 2 * _stage(me.get(PEN)))
    if sid == S3 and i == 2:
        _sp(cx, max(0, me.get(PEN) - 10))
    elif sid == TRUE and i == 2:
        _sp(cx, max(0, cx.mem.get("pen_used", 0) - 5))
    return None


def attack_end(cx, skill):
    cx.mem["base"] = False
    if skill["id"] == TRUE:
        cx.me.add(WB, 1, 0, True)


def turn_end(cx):
    cx.mem["base"] = False
    cx.me.st.pop(WB, None)   # 턴 종료 시 효과 소멸
