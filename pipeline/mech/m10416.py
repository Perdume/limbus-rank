"""르누아르 신발관 료슈: [르누아르 개버딘 원단 코트] <-> [아르뮈르 에비이예]."""
NOTE = ("코트 정의: 자신의 스킬·패시브로 [보존] 횟수를 얻으면 얻은 만큼, 소모하면 (소모 x 2)만큼 코트 증가 (턴당 최대 30). "
        "코트가 100이 되면 다음 턴에 [아르뮈르 에비이예] 100으로 바뀌고, 아르뮈르가 0이 되면 다시 코트로")
C, A, P = "르누아르 개버딘 원단 코트", "아르뮈르 에비이예", "보존"
SOURCES = {"me": {C, A}}


def _bump(cx, n):
    if cx.me.get(A):
        return
    room = 30 - cx.mem.get("turn_gain", 0)
    n = min(n, room)
    if n > 0:
        cx.mem["turn_gain"] = cx.mem.get("turn_gain", 0) + n
        cx.me.add(C, n)


def setup(cx):
    u = cx.me
    o_add, o_spend = u.add, u.spend

    def add(k, pot=0, cnt=0, nxt=False):
        if k == P and cnt > 0:
            _bump(cx, cnt)
        return o_add(k, pot, cnt, nxt)

    def spend(k, n=None, count=False):
        got = o_spend(k, n, count)
        if k == P and count and got:
            _bump(cx, 2 * got)
        return got
    u.add, u.spend = add, spend


def turn_start(cx):
    cx.mem["turn_gain"] = 0
    if cx.mem.pop("to_armure", False):   # 아르뮈르가 0 이 되면 코트로 돌아가는 것은 코트가 0 에서 다시 쌓이는 것과 같다
        cx.me.st.pop(C, None)
        cx.me.add(A, 100)


def turn_end(cx):
    if cx.me.get(C) >= 100:
        cx.mem["to_armure"] = True
