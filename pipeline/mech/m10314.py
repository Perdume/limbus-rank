"""검지 대행자 - 개화 E.G.O::대행 돈키호테: 검지 지령 (m10115 와 같고, 해금 II 뒤에도 지령마다 [지령의 가호] 3), 개화 E.G.O::대행 상태."""
from . import m10115 as _B

BLOOM = "개화 대행"
NOTE = (_B.NOTE.replace("[해금 - II]부터는 이번 턴에 [대행 [헤르메스]]가 9가 되었을 때만 [지령의 가호] 3 (정신력 4 회복). ", "")
        + ". 개화 E.G.O::대행 상태 (2026-12-07 돈키호테 점검, 전에는 전혀 없었음): 패시브 '해금/개화' '[해금 - I]을 얻으면 정신력이 25까지 증가한 뒤 "
        "15 소모하여 개화 상태 / 이후 턴 시작 시 [해금]이 있고 정신력 25 이상이면 15 소모하여 개화 / 턴 시작 시 정신력 0 이하면 해제'를 턴 훅으로 돌리고 "
        "(가상 자원 [개화 대행]), 개화 상태에서는 기본 스킬 1~3 을 개화 스킬(이 손으로 대신…, 대행: 새기기, 대행: 말살)로 바꿔 쓴다 "
        "('[사용전] 자신의 [개화 대행]이 1 이상이면 '스킬'로 발동' 줄). 개화 상태의 [당연한 믿음] '속도 최솟값·최댓값 1 증가, 공격 레벨 +3'은 "
        "턴 시작 훅에서 속도 +1 과 [공격 레벨 증가] 3 (한 턴)으로 준다 ([당연한 믿음] 자원은 주지 않아 정의와 겹치지 않음). "
        "[카르마]·방어 레벨·'스킬로 얻는 호흡 위력 +1'은 뺀다")
ENH = {1031401: "이 손으로 대신…", 1031402: "대행: 새기기", 1031403: "대행: 말살"}
SOURCES = {"me": set(_B.SOURCES["me"]) | {BLOOM}}
OWNS = set(_B.OWNS) | {BLOOM}
# 기본 S3 의 [해금] 단계 조건: [해금]을 얻는 턴 종료에 바로 개화하고 개화 중엔 S3 가 '대행: 말살'로 바뀌어, 기본 S3 를 [해금] 상태로 쓰는 일이
# 8턴 안에 없다 (정신력이 0 이하로 떨어져 개화가 풀릴 때뿐). 절반으로 돌리지 않는다
REAL = {"r|1031403|1|[해금] 단계 1당 피해량 +40% (최대 120%)",
        "r|1031403|None|[전투 시작시] [해금] 단계가 2 이상이면, 이 스킬의 모든 코인이 [파괴 불가 코인]으로 변경되고 [해금] 단계 1당 피해량 +20% (최대 60%)"}


def TEXT(ident):
    for s in ident["skills"]:
        if s["id"] in ENH:
            s["desc_kr"] = f"[사용전] 자신의 [{BLOOM}]이 1 이상이면 '{ENH[s['id']]}'로 발동\n" + s["desc_kr"]


def _bloom(u, on):
    have = u.get(BLOOM)
    if on and not have:
        u.add(BLOOM, 1)
    elif not on and have:
        u.st.pop(BLOOM, None)


def turn_start(cx):
    _B.turn_start(cx)
    u = cx.me
    if u.get(BLOOM) and u.sp <= 0:
        _bloom(u, False)
    elif not u.get(BLOOM) and u.get(_B.TIER) and u.sp >= 25:
        u.sp -= 15
        _bloom(u, True)
    if u.get(BLOOM):
        u.add("공격 레벨 증가", 3)
        u.state["속도"] = u.state.get("속도", 0) + 1


def turn_end(cx):
    r = _B.turn_end(cx, two_stage=False)
    u = cx.me
    if u.get(_B.TIER) and not cx.mem.get("first"):   # 처음 [해금 - I]을 얻은 때: 정신력 25 까지 올린 뒤 15 소모하여 개화
        cx.mem["first"] = True
        u.sp = max(u.sp, 25) - 15
        _bloom(u, True)
    return r
