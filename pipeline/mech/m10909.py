"""T사 2등급 징수직 직원 로쟈: 수비 '시간 대여' -> [시간 대여] -> S3 [시간 유예] -> 패시브 '[시간 유예] 대상과 합 위력 +2'."""
import json
import os
import random

NOTE = ("패시브 '황금 시간 - 맞서기' '[시간 유예]를 보유한 대상과 합을 진행할 때 합 위력 +2': 공통 규칙은 대상 조건을 못 읽어 늘 붙였다 "
        "(2026-12-07 로쟈 미반영 점검). TEXT 로 대상 장부 [시간 유예] 조건으로 고쳐 쓴다. "
        "[시간 유예]는 S3 4코인 '자신이 [시간 대여] 상태면, [시간 유예] 2 부여'로만 생기고, [시간 대여]는 수비 '시간 대여' "
        "'[전투 시작시] [시간 대여] 상태가 아니면, 턴 종료 시 [시간 대여] 3 얻음'으로만 생긴다. 시뮬은 수비를 쓰지 않으므로 "
        "수비로 바꿔 쓰는 비율을 섬궁·눈물로 벼려낸 검과 같은 config extra_swap_rate (0.15)로 두고 턴 종료에 그 확률로 [시간 대여] 횟수 3 을 준다 "
        "(공격은 그대로 둔다). [시간 유예] 부여는 설명문이 위력 2, 데이터가 횟수 2 라 횟수 2 로 여기서 준다 (OWNS). 두 자원 모두 정의 '턴 종료 시 위력 1 증가, 횟수 1 감소'라 여기서 횟수를 줄이고 0 이면 지운다. "
        "[시간 대여]가 주는 다음 턴 신속·합 위력 증가·취약, [시간 유예]의 피해 저장·나태 피해는 넣지 않음")
LEND, SUSP = "시간 대여", "시간 유예"
SOURCES = {"me": {LEND}, "tg": {SUSP}}
OWNS = {SUSP}   # S3 4코인 부여는 여기서 (설명문은 위력 2, 데이터는 횟수 2: 횟수 2 로 주어 다음 턴 합까지 남게)
S3 = 1090903
NAME = "황금 시간 - 맞서기"
OLD, NEW = "[시간 유예]를 보유한 대상과 합을 진행할 때 합 위력 +2", f"대상의 [{SUSP}]가 1 이상이면, 합 위력 +2"


def _rate():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return float(json.load(f)["assumptions"].get("extra_swap_rate", 0.15))
    except (OSError, ValueError, KeyError):
        return 0.15


P_DEF = _rate()


def TEXT(ident):
    for p in ident.get("passives", []):
        if p.get("name_kr") == NAME:
            p["desc_kr"] = p.get("desc_kr", "").replace(OLD, NEW)
    return ident


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S3 and i == 3 and cx.me.st.get(LEND):
        cx.tg.st[SUSP] = [1, 2]


def _tick(u, k):
    v = u.st.get(k)
    if v:
        v[0] += 1
        v[1] -= 1
        if v[1] <= 0:
            u.st.pop(k, None)


def turn_end(cx):
    had = bool(cx.me.st.get(LEND))
    _tick(cx.me, LEND)
    _tick(cx.tg, SUSP)
    if not had and cx.mem["r"].random() < P_DEF:
        cx.me.st[LEND] = [1, 3]
