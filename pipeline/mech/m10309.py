"""T사 3등급 징수직 직원 돈키호테: S3 4코인 '대상의 [진동]이 10 이상이면 10 소모하여 [시간 유예] 2 부여, 자신이 [시간 대여] 상태면 소모하지 않음'."""
from mech import tcorp as T

NOTE = ("[시간 유예]·[시간 대여] 정의는 T사 셋이 함께 쓰는 tcorp.py (2026-12-23, 전에는 [시간 유예]가 수치만 쌓이고 아무 효과가 없었다). "
        "S3 4코인은 대상 [진동] 10 이상일 때만 [시간 유예]를 걸고, [시간 대여] 상태면 그 [진동]을 쓰지 않는다: 공통 규칙의 소모(tg.spend 10)를 감싸 "
        "소모했는지 보고 여기서 건다 (부여 줄은 OWNS 로 뺌). 수비 '시간을 끌어와보도록 하지'가 주는 [시간 대여] 는 4. "
        "넣지 않음: [시간 대여] 해제 때 [도발치] 8")
SOURCES, OWNS = T.SOURCES, T.OWNS
S3 = 1030903
COST = 10


def setup(cx):
    T.setup(cx)
    m, me, spend0 = cx.mem, cx.me, cx.tg.spend

    def spend(k, n=None, count=False):
        if k != "Vibration" or n != COST:
            return spend0(k, n, count)
        got = (n if cx.tg.get(k) >= n else 0) if me.st.get(T.LEND) else spend0(k, n, count)
        m["paid"] = got > 0
        return got
    cx.tg.spend = spend


turn_start = T.turn_start


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S3 and i == 3 and cx.mem.pop("paid", False):
        T.suspend(cx)


def turn_end(cx):
    T.turn_end(cx, 4)
