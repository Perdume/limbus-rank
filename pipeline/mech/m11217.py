"""오트쿠튀르:: 르루주 B2F 타래둥지 그레고르: [이어진 실] 아군의 색욕 스킬 -> '자아내기' 추격 -> [붉은 결속]."""
NOTE = ("[붉은 결속]은 패시브 '번잡하게 엉킨 타래'로만 얻는다: [이어진 실]을 보유한 아군이 적에게 쓴 색욕 스킬의 공격 종료 시 "
        "그 메인 타겟에게 '자아내기' 사용 (턴당 1회), 이 효과로 쓰면 [붉은 결속] 1 얻음. 정의(정적 데이터 RougeGregWarmUp): 최댓값 2, "
        "NonvolatileBuff 라 턴 종료에 줄지 않고 해제 불가, 수치당 스킬 피해량 +5% (시뮬 정의 효과가 낸다). "
        "가정: 1턴에 수비 스킬 '실 엮기'로 아군 하나를 지정해 '매듭 짓기' -> 1턴 전투 시작부터 그 아군에게 [이어진 실], 전투 내내 유지 "
        "(그 턴 공격을 수비로 쓰는 손실은 시뮬 범위 밖). 연결 아군 편성 덱은 6장 중 색욕 2장 (색욕 스킬을 가진 인격들의 덱 색욕 비율 평균 0.33, "
        "바느질의 왕 히스클리프 2/6), 손패 2장에서 색욕이 있으면 그것부터 쓴다 (연결 목적 편성). 색욕 E.G.O 는 넣지 않는다. "
        "연결 아군 속도 3~7 균등: 나보다 빠르면 (같으면 반반) 이번 턴 내 스킬 [사용시] 전에, 아니면 턴 종료에 얻는다. "
        "2026-12-07 그레고르 점검: '자아내기' 추격 자체의 피해를 더한다 (전에는 범위 밖). 추격이 나갈 때(이번 턴 [붉은 결속]을 얻는 그 시점) "
        "'자아내기'(기본 위력 6, 코인 +2 +2, 합 불가)를 한 번 쓴다: [사용시] [맥동] 횟수 3, 코인마다 앞면 확률 (50 + 정신력)% 로 위력을 쌓아 "
        "코인 위력 합 x (1 + [붉은 결속] x 5%) 를 직접 피해로, 1코인 [출혈] 횟수 2, 2코인 [출혈] 1, 2코인은 [맥동] 횟수 5 를 소모해 한 번 재사용. "
        "가정: 공격 레벨·내성·흐트러짐 배율은 1 로 본다 (보수적), 코인 적중시 체력 회복은 생존 장부 밖")
RB = "붉은 결속"
SOURCES = {"me": {RB}}
OWNS = {RB}   # 패시브 "- 이 효과로 '자아내기' 스킬 사용 시, [붉은 결속] 1 얻음" 을 설명문 이벤트로 또 얻지 않게
DECK = (1, 1, 0, 0, 0, 0)   # 연결 아군 편성 덱: 1 = 색욕 스킬
ALLY_SPD = (3, 7)


CHASE_BASE, CHASE_COINS = 6, (2, 2)


def _chase(cx):
    """'자아내기' 한 번: 직접 피해를 돌려준다."""
    u, t = cx.me, cx.tg
    u.add("맥동", 0, 3)
    p = max(0.0, min(1.0, 0.5 + u.sp / 100))
    mult = 1 + 0.05 * u.get(RB)
    pw, dmg = CHASE_BASE, 0.0
    for k, c in enumerate(CHASE_COINS):
        if cx.rnd.random() < p:
            pw += c
        dmg += max(0, pw)
        if k == 0:
            t.add("Laceration", 0, 2)
        else:
            t.add("Laceration", 1)
            if u.get("맥동", True) >= 5:   # [맥동] 횟수 5 소모하여 이 코인 재사용 (스킬당 1회)
                u.spend("맥동", 5, True)
                dmg += max(0, pw)
                t.add("Laceration", 1)
    return dmg * mult


def setup(cx):
    cx.mem["deck"], cx.mem["hand"] = [], []


def turn_start(cx):
    cx.mem["late"] = False
    deck, hand = cx.mem["deck"], cx.mem["hand"]
    while len(hand) < 2:
        if not deck:
            deck[:] = list(DECK)
            cx.rnd.shuffle(deck)
        hand.append(deck.pop())
    hand.sort()
    if not hand.pop():   # 색욕이 손에 있으면 그것부터, 없으면 이번 턴 추격 없음
        return
    s_, my = cx.rnd.randint(*ALLY_SPD), cx.me.state.get("속도", 0)
    if s_ > my or (s_ == my and cx.rnd.random() < 0.5):
        cx.me.add(RB, 1)   # 아군이 먼저 공격: 이번 턴 내 스킬 [사용시] 판정 전에 있다 (최댓값 2 는 장부 상한)
        return _chase(cx)
    cx.mem["late"] = True


def turn_end(cx):
    if cx.mem.pop("late", False):   # 아군이 나보다 늦게 공격: 다음 턴부터 반영
        cx.me.add(RB, 1)
        return _chase(cx)
