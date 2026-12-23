"""T사 3등급 강력징수직 직원 오티스: S3 3코인 '자신이 [시간 대여]를 보유한 상태면 [진동 폭발], [시간 유예] 2 부여', 공격 종료 [시간 대여] 소멸."""
from mech import tcorp as T

NOTE = ("[시간 유예]·[시간 대여] 정의는 T사 셋이 함께 쓰는 tcorp.py (2026-12-23). 전에는 [시간 대여]를 얻는 곳(수비 '시간 대여 - 공진', 4 얻음)이 없어 "
        "S3 3코인의 두 줄과 패시브 '자신이 [시간 대여] 상태면 최종 위력 +1' 을 절반으로 셌다. S3 [공격 종료시] 자신의 [시간 대여] 소멸도 여기서")
SOURCES, OWNS = T.SOURCES, T.OWNS
S3 = 1111303

setup, turn_start = T.setup, T.turn_start


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S3 and i == 2 and cx.me.st.get(T.LEND):
        T.suspend(cx)


def attack_end(cx, skill):
    if skill["id"] == S3:
        cx.me.st.pop(T.LEND, None)


def turn_end(cx):
    T.turn_end(cx, 4)
