"""남부 섕크 협회 5과 부장 돈키호테: 패시브 '고귀한 결투'(속도 차이 비례 피해량), [결투 선포 - 돈키호테]."""
import json
import os

NOTE = ("2026-12-07 돈키호테 점검. "
        "① 패시브 '고귀한 결투': '모든 아군의 속도가 모든 적보다 높으면, 자신의 피해량이 속도가 가장 느린 적과의 속도 차이에 비례하여 증가 "
        "(속도 차이 1 당 6%. 최대 30%)'는 시뮬·점수(psv_parse)·kit_review 어디에도 없었다. 턴 시작마다 팀원 TEAM_N(5)명의 속도를 "
        "인격 데이터의 속도 범위 전체에서 하나씩 뽑아(시뮬의 '이번 턴 피격' 판정과 같은 가정, 팀원 신속은 없음) 자신과 팀원 모두가 적보다 빠르면 "
        "가상 자원 [고귀한 결투] = 자신 속도 - 적 속도 (최대 5)로 두고, 패시브를 '자신의 [고귀한 결투] 1당 피해량 +6% (최대 30%)'로 고쳐 쓴다. "
        "② [결투 선포 - 돈키호테] (S3 1코인 적중 시 대상에게): 정의 '부여한 캐릭터가 부여된 캐릭터와 합 진행 시 합 위력 +1, 공격 적중 시 다음 턴에 "
        "신속 1을 얻음 (턴 당 최대 4회)'는 대상이 가진 상태가 부여자에게 주는 효과라 공통 규칙(자기 보유 정의만 읽음)이 쓰지 않았다. "
        "기본 스킬마다 '대상에게 [결투 선포 - 돈키호테]가 있으면, 합 위력 +1'과 코인마다 '[적중시] … 다음 턴에 [신속] 1 얻음 (턴당 4회)'를 붙인다. "
        "S2·S3 '[합 승리시] 합 횟수에 비례하여 피해량 증가(합 횟수 1 당 +5%/+10%. 최대 50%/100%)'는 엔진 공통 수정([합 승리시] 판정을 합 뒤로, "
        "합 횟수 상태)이 맡는다")
TEAM_N = 5   # 시뮬 sim.TEAM_N 과 같은 가정 (같이 싸우는 팀원 수). 스크립트는 sim 전역값을 읽지 않는다
CAP = 5      # 6% x 5 = 최대 30%
RES = "고귀한 결투"
DUEL = "결투 선포 - 돈키호테"
PSV = 1030501
PSV_OLD = "모든 아군의 속도가 모든 적보다 높으면, 자신의 피해량이 속도가 가장 느린 적과의 속도 차이에 비례하여 증가 (속도 차이 1 당 6%. 최대 30%)"
PSV_NEW = f"자신의 [{RES}] 1당 피해량 +6% (최대 30%)"
SOURCES = {"me": {RES}}
OWNS = {RES}


def _speeds():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
            ids = json.load(f)
        return [(i["speed_min"], max(i["speed_min"], i.get("speed_max") or i["speed_min"])) for i in ids if i.get("speed_min")] or [(3, 6)]
    except (OSError, ValueError, KeyError):
        return [(3, 6)]


SPD = _speeds()


def TEXT(ident):
    for p in ident["passives"]:
        if p["id"] == PSV:
            p["desc_kr"] = p["desc_kr"].replace(PSV_OLD, PSV_NEW)
    for s in ident["skills"]:
        if (s.get("slot") or "")[:1] != "S":
            continue
        s["desc_kr"] = s["desc_kr"] + f"\n대상에게 [{DUEL}]가 있으면, 합 위력 +1"
        for c in s["coins"]:
            c["desc_kr"] = list(c["desc_kr"]) + [f"[적중시] 대상에게 [{DUEL}]가 있으면, 다음 턴에 [신속] 1 얻음 (턴당 4회)"]


def turn_start(cx):
    me, tg = cx.me, cx.tg
    gap = int(me.state.get("속도", 0) - tg.state.get("속도", 0))
    ok = gap > 0 and all(cx.rnd.randint(*cx.rnd.choice(SPD)) > tg.state.get("속도", 0) for _ in range(TEAM_N))
    have = me.get(RES)
    want = min(CAP, gap) if ok else 0
    if want != have:
        me.add(RES, want - have)
