"""W사 2등급 정리 요원 홍루: [충전 역장] 보호막과 S2 '자신에게 보호막이 있을 때 합 위력 +2'."""
import copy

NOTE = ("S2 '자신에게 보호막이 있을 때 합 위력 +2': 공통 규칙이 '있을 때'를 조건으로 읽지 못해 늘 +2 를 주었다 (2026-12-07 점검) -> "
        "TEXT 가 '자신에게 [보호막]이 있으면, 합 위력 +2' 로 고쳐 공통 조건 해석기가 보호막 장부로 판정하게 한다. "
        "[충전 역장] 정의 '({0} x 3)만큼 보호막을 얻음 / (W사 직원이면 계수 3 대신 5) / 턴 종료 시 충전 횟수를 충전 역장 수치만큼 얻고, 충전 역장과 그 보호막 소멸': "
        "공통 규칙은 정의의 보호막 줄을 건너뛰어(DEF_SKIP) 보호막이 한 번도 생기지 않았다 -> 스크립트가 맡는다. "
        "데이터 부여(S2 코인 2 '다음 턴에 충전 횟수 5 당 충전 역장 1', S3 코인 3 '다음 턴에 충전 역장 2')는 시뮬이 그 턴에 바로 넣으므로, "
        "턴 종료에 그 턴에 새로 얻은 [충전 역장]을 다음 턴 몫으로 옮기고, 다음 턴 시작에 [충전 역장]과 보호막 5 x 수치를 넣는다. "
        "그 턴 종료에 [충전] 횟수를 [충전 역장] 수치만큼 얻고 [충전 역장]은 사라진다 (보호막은 한 턴짜리라 공통 규칙이 지운다). "
        "범위 밖: S3 [사용시] '자신을 포함하여 현재 체력 비율이 낮은 아군 2명에게 (소모한 충전 횟수/2)만큼 충전 역장 부여' (아군 체력 비교), "
        "'보호막을 (수치 x 5) 잃으면 충전 역장 1 감소' (보호막이 다 깎이면 어차피 0), 수비 스킬 충전 역장")
FF, SH = "충전 역장", "보호막"
K = 5   # W사 직원 보호막 계수
SOURCES = {"me": {SH}}
S2 = 1060602
OLD = "자신에게 보호막이 있을 때 합 위력 +2"


def TEXT(ident):
    j = copy.deepcopy(ident)
    for s in j["skills"]:
        if s["id"] == S2:
            s["desc_kr"] = "\n".join("자신에게 [보호막]이 있으면, 합 위력 +2" if x.strip() == OLD else x for x in s["desc_kr"].split("\n"))
    return j


def setup(cx):
    cx.mem.update(nxt=0, act=0)


def turn_start(cx):
    n = cx.mem["nxt"]
    cx.mem.update(nxt=0, act=n)
    if n:
        cx.me.st[FF] = [n, 1]
        cx.me.add(SH, K * n)


def turn_end(cx):
    tot = cx.me.get(FF)
    act = cx.mem["act"]
    if act:
        cx.me.add("Charge", 0, act)
    cx.me.st.pop(FF, None)
    cx.mem.update(nxt=max(0, tot - act), act=0)
