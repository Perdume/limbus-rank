"""오트쿠튀르:: 수선실 로쟈: 패시브 '표류 관성'의 '패턴 따기'·'오려내기' 발동 -> [표류 관성] 횟수, [마름질 표식], [꽃가위]."""
import json
import os
import random

NOTE = ("패시브 '표류 관성': [두 가위]를 지닌 다른 아군의 공격 종료시 그 대상에게 '패턴 따기' (턴당 1회), "
        "[사용전] 대상 [마름질 표식]이 2 이상이면 대신 '오려내기'. 공통 규칙은 '아군' 줄이라 건너뛰어 [꽃가위]를 얻는 길이 없었다. "
        "[두 가위](정적 데이터 VolatileBuff, 턴 종료 소멸)는 S3 [전투 시작시] 아군 2명과 S1 [공격 종료시] 대상 아군에게만 주므로 S2 턴엔 발동 없음. "
        "가정: S3 턴엔 [두 가위]를 받은 아군 2명이 공격해 늘 발동하고, 둘 중 하나라도 로쟈보다 빠르면 로쟈 스킬 사용 전, 아니면 로쟈 공격 뒤(턴 종료 훅). "
        "S1 턴엔 로쟈보다 느린 아군을 대상으로 골라 그 아군 공격 뒤 발동, 팀원 5명(sim.TEAM_N) 중 느린 아군이 없으면 발동 없음 "
        "(팀원 속도는 sim 의 '이번 턴 피격'처럼 인격 전체 속도 범위에서 굴림, 같으면 반반, 따로 굴리는 난수). "
        "발동 스킬은 [합 불가능] 일방 공격이라 코인이 늘 적중: 패턴 따기 [사용시] [표류 관성] 횟수 3, [마름질 표식] 1 "
        "(위력 3 이상이면 코인 재사용으로 2), 오려내기 [사용시] 횟수 5, [공격 종료시] 대상 [마름질 표식] 2 소모·[꽃가위] 1. "
        "[꽃가위](최대 2)·[마름질 표식](최대 4)은 NonvolatileBuff 라 전투 내내 남는다. "
        "발동 스킬의 피해·[진동]·[진동 폭발]은 score.py extra_rot_dmg(extra_auto_rate·extra_swap_rate) 몫이라 넣지 않고, "
        "수비 '트리밍'의 [전투 시작시] 횟수 5 는 시뮬이 수비를 쓰지 않아 넣지 않는다. "
        "[꽃가위] 수치당 피해량 +7%(정의), [표류 관성] 소모 누적 10당 위력 1(패시브)은 공통 규칙이 낸다. "
        "S2·S3 [전투 시작시] 줄은 '자신과' 아군에게 주는 줄인데 '아군·편성' 때문에 통째로 버려져 자신 몫이 빠졌다 (2026-12-07 로쟈 미반영 점검). "
        "TEXT 로 자신 몫만 남겨 고쳐 쓴다: S2 [공격 레벨 증가] 2 + 충전 인격 1 = 3 (이 인격은 충전 인격). "
        "S3 [두 가위] 1 은 정의(공격 레벨 +3, 충전 인격 스킬 사용시 정신력 5 회복, 기본 스킬 적중시 그 코인 최종 피해의 5% 참격 피해, 턴 종료 소멸)를 "
        "S3 를 쓰는 턴의 [공격 레벨 증가] 3, 피해량 +5%, 정신력 5 회복으로 바로 쓴다 (정의를 엔진이 따로 읽지 않게 [두 가위]를 장부에 두지 않는다). "
        "방어 레벨 +3·보호막은 시뮬이 수비·피격 피해를 이 몫으로 보지 않아 뺀다")
S2_OLD = "[전투 시작시] 자신과 자신을 제외한 편성 순서가 가장 빠른 아군 (충전 인격 우선) 1명, 현재 체력 비율이 가장 낮은 아군 1명에게 [공격 레벨 증가] 2"
S2_SUB = "- [충전 인격]이면 [공격 레벨 증가] 1"
S3_OLD = "[전투 시작시] 자신과 자신을 제외한 편성 순서가 가장 빠른 아군 (충전 인격 우선) 1명, 현재 체력 비율이 가장 낮은 아군 1명에게 [두 가위] 1을 부여"
S2_NEW = ["[전투 시작시] [공격 레벨 증가] 3 얻음"]
S3_NEW = ["[전투 시작시] [공격 레벨 증가] 3 얻음", "피해량 +5%", "[사용시] 정신력 5 회복"]
X, MARK, CUT = "표류 관성", "마름질 표식", "꽃가위"
S1, S2, S3 = 1091701, 1091702, 1091703
SOURCES = {"me": {CUT, X + "#횟수"}, "tg": {MARK}}
TEAM_N = 5   # sim.TEAM_N (같이 싸우는 팀원 수)
_SPD = []    # 인격 속도 범위 (sim.TEAM_SPD 와 같은 값. sim.py 를 스크립트로 돌리면 mech 가 보는 sim 은 따로 읽힌 사본이라 직접 읽는다)


def _spd_ranges():
    if not _SPD:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
                _SPD[:] = [(i["speed_min"], max(i["speed_min"], i.get("speed_max") or i["speed_min"])) for i in json.load(f) if i.get("speed_min")]
        except (OSError, ValueError, KeyError):
            pass
        _SPD[:] = _SPD or [(3, 6)]
    return _SPD


def TEXT(ident):
    for s_ in ident.get("skills", []):
        ls = s_["desc_kr"].split("\n")
        if s_["id"] == S2 and any(x.startswith(S2_OLD) for x in ls):
            ls = [y for x in ls for y in (S2_NEW if x.startswith(S2_OLD) else [] if x.startswith(S2_SUB) else [x])]
        elif s_["id"] == S3 and any(x.startswith(S3_OLD) for x in ls):
            ls = [y for x in ls for y in (S3_NEW if x.startswith(S3_OLD) else [x])]
        s_["desc_kr"] = "\n".join(ls)
    return ident


def setup(cx):
    _spd_ranges()
    # 공용 난수를 쓰면 다른 판정(앞면·크리티컬 등)이 흔들린다: 공용 난수 상태에서 (소비 없이) 씨앗을 뽑는다
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))


def _ally(r):
    lo, hi = r.choice(_SPD)
    return r.randint(lo, hi)


def _gt(r, a, b):
    return a > b or (a == b and r.random() < 0.5)


def _extra(cx):
    """'패턴 따기' 한 번 (대상 [마름질 표식] 2 이상이면 '오려내기')."""
    me, tg = cx.me, cx.tg
    if tg.get(MARK) >= 2:
        me.add(X, 0, 5)
        tg.spend(MARK, 2)
        me.add(CUT, 1)
    else:
        me.add(X, 0, 3)
        tg.add(MARK, 2 if me.get(X) >= 3 else 1)


def skill_use(cx, skill):
    r = cx.mem["r"]
    sp = cx.me.state.get("속도", 5)
    cx.mem["when"] = None
    if skill["id"] == S3:
        cx.mem["when"] = "pre" if any(_gt(r, _ally(r), sp) for _ in range(2)) else "post"
    elif skill["id"] == S1 and any(_gt(r, sp, _ally(r)) for _ in range(TEAM_N)):
        cx.mem["when"] = "post"
    if cx.mem["when"] == "pre":   # 아군이 먼저 공격: 로쟈 [사용시] 소모·판정 전에
        _extra(cx)


def turn_end(cx):
    if cx.mem.pop("when", None) == "post":
        _extra(cx)


# 위력 5 (누적 소모 40)는 시뮬 스킬 비율로는 8턴 안에 거의 못 닿는다 (위력 분포 1:498 2:640 3:363 4:74 5:1)
REAL = {"r|p|자신의 [표류 관성] 위력이 5 이상이면, 기본 스킬 최종 위력 +1"}
