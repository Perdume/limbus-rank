"""T사 2등급 징수직 직원 로쟈: 수비 '시간 대여' -> [시간 대여] -> S3 [시간 유예] -> 패시브 '[시간 유예] 대상과 합 위력 +2'."""
from mech import tcorp as T

NOTE = ("패시브 '황금 시간 - 맞서기' '[시간 유예]를 보유한 대상과 합을 진행할 때 합 위력 +2': 공통 규칙은 대상 조건을 못 읽어 늘 붙였다 "
        "(2026-12-07 로쟈 미반영 점검). TEXT 로 대상 장부 [시간 유예] 조건으로 고쳐 쓴다. "
        "[시간 유예]는 S3 4코인 '자신이 [시간 대여] 상태면, [시간 유예] 2 부여'로만 생기고, [시간 대여]는 수비 '시간 대여' "
        "'[전투 시작시] [시간 대여] 상태가 아니면, 턴 종료 시 [시간 대여] 3 얻음'으로만 생긴다. "
        "두 효과의 정의(다음 턴 신속·합 위력 증가·취약과 속박, 피해 저장과 (위력 x 15)% 더한 나태 피해·진동 폭발)는 T사 셋이 함께 쓰는 tcorp.py (2026-12-23)")
SOURCES, OWNS = T.SOURCES, T.OWNS
S3 = 1090903
NAME = "황금 시간 - 맞서기"
OLD, NEW = "[시간 유예]를 보유한 대상과 합을 진행할 때 합 위력 +2", f"대상의 [{T.SUSP}]가 1 이상이면, 합 위력 +2"


def TEXT(ident):
    for p in ident.get("passives", []):
        if p.get("name_kr") == NAME:
            p["desc_kr"] = p.get("desc_kr", "").replace(OLD, NEW)
    return ident


setup, turn_start = T.setup, T.turn_start


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S3 and i == 3 and cx.me.st.get(T.LEND):
        T.suspend(cx)


def turn_end(cx):
    T.turn_end(cx, 3)
