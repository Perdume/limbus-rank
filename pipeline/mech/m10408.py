"""에드가 가문 치프 버틀러 료슈: 패시브 '집안일 끝내기' ([버.표] 대상 적중 시 [호흡] 횟수·[신속], 크리티컬 시 [버.표] 제거)."""
NOTE = ("패시브 1줄 '[버.표]가 있는 대상에게 공격 적중 시 [호흡] 횟수 1 증가, 다음 턴에 [신속] 1 얻음 (턴 당 최대 3회)': "
        "공통 규칙은 [신속] 만 읽고 [버.표] 조건과 [호흡] 횟수를 버렸다. TEXT 로 지우고, 코인 적중 때 대상에게 그 코인 전부터 [버.표]가 "
        "있었으면 [호흡] 횟수 1·다음 턴 [신속] 1 (턴당 3회). 2줄 '크리티컬 적중 시 대상의 [버.표]를 제거': 크리티컬 코인 뒤 그 코인 전부터 "
        "있던 [버.표]를 지운다 (그 코인이 새로 준 [버.표]는 남김, 순서 가정). 같은 줄의 속도 차이 크리티컬 피해량은 크리티컬 보너스가 "
        "공통 규칙 몫이라 줄을 남겨 둔다")
MARK = "버.표"
LINE1 = "[버.표]가 있는 대상에게 공격 적중 시 [호흡] 횟수 1 증가, 다음 턴에 [신속] 1 얻음 (턴 당 최대 3회)"
CAP = 3
SOURCES = {"tg": {MARK}}


def TEXT(ident):
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if x.strip() != LINE1)
    return ident


def setup(cx):
    tg, mem = cx.tg, cx.mem
    mem["fresh"], mem["n"] = 0, 0
    add0 = tg.add

    def add(k, pot=0, cnt=0, nxt=False):
        if k == MARK and not nxt:
            mem["fresh"] += pot   # 이번 코인이 새로 준 [버.표]
        return add0(k, pot, cnt, nxt)
    tg.add = add


def turn_start(cx):
    cx.mem["n"] = 0
    cx.mem["fresh"] = 0


def skill_use(cx, skill):
    cx.mem["fresh"] = 0
    return None


def coin_hit(cx, skill, i, head, crit):
    me, tg, mem = cx.me, cx.tg, cx.mem
    fresh, mem["fresh"] = mem["fresh"], 0
    had = tg.get(MARK) - fresh   # 이 코인 전부터 있던 [버.표]
    if had <= 0:
        return None
    if mem["n"] < CAP:
        mem["n"] += 1
        me.add("Breath", 0, 1)
        me.add("신속", 1, 0, True)
    if crit:
        if fresh > 0:
            tg.st[MARK][0] = fresh
        else:
            tg.st.pop(MARK, None)
    return None
