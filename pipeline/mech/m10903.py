"""LCCB 대리 로쟈: 패시브 '방어 허물기' (이번 턴에 수비 스킬을 사용한 적에게 피해량 +10%)."""
import random

NOTE = ("패시브 '방어 허물기' '이번 턴에 수비스킬을 사용한 적에게 입히는 피해량 +10%': 공통 규칙은 대상 조건을 못 읽어 늘 붙였다 "
        "(2026-12-07 로쟈 미반영 점검). TEXT 로 대상 장부 [수비 스킬 사용] 조건으로 고쳐 쓰고, 턴 시작에 이번 턴 적이 수비 스킬을 쓰는지 굴린다. "
        "가정(데이터): 원본 static-data 적·환상체 1319종의 스킬 목록(attributeList, 장수 가중)에서 수비 스킬(GUARD 617·EVADE 190·COUNTER 301) "
        "비율 1108/7072 = 15.7%. 시뮬 보스는 한 턴에 스킬 3개(ENEMIES boss n=3)라 그중 하나라도 수비일 확률 1 - 0.843^3 = 0.40. "
        "대상이 흐트러지면 행동하지 않으므로 수비도 없다")
X = "수비 스킬 사용"
SOURCES = {"tg": {X}}
P_SLOT, SLOTS = 1108 / 7072, 3
P_TURN = 1 - (1 - P_SLOT) ** SLOTS
NAME = "방어 허물기"
OLD, NEW = "이번 턴에 수비스킬을 사용한 적에게 입히는 피해량 +10%", f"대상의 [{X}]이 1 이상이면, 피해량 +10%"


def TEXT(ident):
    for p in ident.get("passives", []):
        if p.get("name_kr") == NAME:
            p["desc_kr"] = p.get("desc_kr", "").replace(OLD, NEW)
    return ident


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다


def turn_start(cx):
    cx.tg.st.pop(X, None)
    if not cx.tg.state.get("흐트러짐") and cx.mem["r"].random() < P_TURN:
        cx.tg.st[X] = [1, 1]
