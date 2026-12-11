"""LCE E.G.O:: 차원찢개 이상: 패시브 '뚫린 골목'의 아군 적중 '차원 베기' 발동, [사색 차원] 3~ 충전 횟수 +1, 누적 소모 장부 합치기."""
import json
import os
import random
import re

from . import m10106 as _W

NOTE = ("사차각 왜곡 시계열 절단 4코인 재사용 '[충전] 위력 5 이상'(u|1011605:0)은 [충전] 위력을 주는 길이 패시브 '뚫린 골목' "
        "'누적 [충전] 횟수 10 소모마다 위력 1' 하나뿐인데, 시뮬 본체는 그 패시브의 둘째 문단(아군 적중 시 [차원 표류] 1 소모 -> '차원 베기' 발동 "
        "-> [사색 차원] 1)과 [사색 차원] 3~ '자신의 스킬로 얻는 충전 횟수 +1'을 돌리지 않아 누적 소모가 8턴에 50에 닿지 못했다. "
        "발동 '차원 베기'는 [사용시] [충전] 횟수 2 소모(있을 때), 적중 [충전] 횟수 6(+1, 스킬당 1회), 남은 [차원 표류] 1로 코인 재사용. "
        "누적 장부: 시뮬 본체 소모(턴 종료에 cx.spent 로 맞춤, 스킬 사용 훅에서 미리 셈)와 발동 소모를 합쳐 10마다 위력 1 "
        "(본체가 이미 준 몫과의 차이만 더하고 뺀다). S3 '7 이상, 15 미만이면' 머리 줄은 공통 규칙이 '15 미만'만 읽어 7 미만에서도 "
        "전부 소모하던 것을 TEXT 로 두 문턱 모두 읽게 고쳤다. "
        "가정: 아군 5명(sim.TEAM_N)은 턴마다 한 번씩 공격해 늘 적중하고, 속도는 인격 전체 속도 범위에서 따로 굴린다(같으면 반반). "
        "이상보다 빠른 아군 수만큼 이상 스킬 전(턴 시작 훅, [사용전] 전환 판정 전), 느린 아군 수만큼 이상 공격 뒤(턴 종료 훅) 발동, "
        "아군 공격 하나가 [차원 표류] 하나. 발동 스킬은 일방 공격이라 늘 적중하고 [사용시] 효과도 낸다. "
        "발동 '차원 베기'의 피해와 [파열]도 넣는다 (2026-12-07 이상 미반영 점검, 전에는 직접 읽은 보정 몫으로 뺐다): 스킬 1 '차원 베기' 그대로 "
        "기본 위력 6 + 코인 7 (앞면 확률 0.5 + 정신력/100, 0.05~0.95), '[충전] 횟수와 대상 [파열]·[차원 균열] 합 6당 최종 위력 +1 (최대 3)', "
        "'[충전] 횟수 2 소모하여 코인 위력 +1', 공격 레벨 보정 3, 적중마다 [파열] 2 부여 후 [파열] 발동 (키워드 피해), 남은 [차원 표류]로 한 번 더. "
        "한 턴 버프·크리티컬은 넣지 않음. "
        "S1 코인 '[차원 표류]를 1 소모하여 이 코인 재사용'은 공용 재사용 해석기가 조건으로 못 읽어 0.5 가정 그대로 둔다 "
        "(읽게 하면 아군 발동이 [차원 표류]를 먼저 써서 충족률 0.005, 대신 그 [차원 표류]는 발동 '차원 베기' 한 코인이 되므로 "
        "피해는 0.5 가정의 재사용 몫이 대신 맡는 셈). "
        "[사색 차원] 최대치 초과분은 다음 턴(정의), 스크립트가 주는 몫에만 적용. 수비 '회피'([전투 시작시] 초과 [충전] 최대 10 소모, "
        "[차원 표류]·[사색 차원])는 시뮬이 수비를 쓰지 않아 넣지 않는다. "
        "모형을 넣어도 위력 5 는 8턴 끝 사차각에서만 드물게 닿아(충족률 시드마다 0~0.03) REAL 로 둔다")
C, DRIFT, FOUR = "Charge", "차원 표류", "사색 차원"
S3 = 1011603
CUM = 10          # 누적 소모 10당 [충전] 위력 1
SLICE_USE, SLICE_GAIN = 2, 6   # '차원 베기' [사용시] 소모, 적중 획득 (스킬당 1회)
SLICE_BASE, SLICE_COIN, SLICE_FIN_CAP, SLICE_BURST = 6, 7, 3, 2   # '차원 베기' 기본 위력, 코인, 합 6당 최종 위력 상한, 적중 [파열]
SLICE_LVL = 1 + 3 / (3 + 25)   # 공격 레벨 보정 3 (시뮬 공격 레벨 배율 1 + lvl/(|lvl|+25))
RIFT = "차원 균열"
FOUR_CAP, FOUR_BONUS = 4, 3    # [사색 차원] 최댓값, 충전 횟수 +1 단계
TEAM_N = 5        # sim.TEAM_N
_SPD = []         # 인격 속도 범위 (sim.TEAM_SPD 와 같은 값, 직접 읽는다)
_USE = {}         # 스킬 id -> 시뮬 본체의 [사용시] [충전] 횟수 소모 (n, 하한, 상한) / ("all", 하한, 상한)
_GAIN = {}        # 스킬 id -> {코인: 스킬당 1회 여부}: "자신의 [충전] 횟수 N 증가" 코인


def TEXT(ident):
    # "[충전] 횟수가 7 이상, 15 미만이면,\n- 전부 소모" 의 '-' 줄은 머리 줄 마지막 문턱만 이어받는다: 두 문턱을 따로 적는다
    for s_ in ident["skills"]:
        if s_["id"] == S3:
            s_["desc_kr"] = s_["desc_kr"].replace("[충전] 횟수가 7 이상, 15 미만이면,",
                                                  "[충전] 횟수가 7 이상이고, 자신의 [충전] 횟수가 15 미만이면,")
    return ident


def _spd_ranges():
    if not _SPD:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
                _SPD[:] = [(i["speed_min"], max(i["speed_min"], i.get("speed_max") or i["speed_min"])) for i in json.load(f) if i.get("speed_min")]
        except (OSError, ValueError, KeyError):
            pass
        _SPD[:] = _SPD or [(3, 6)]
    return _SPD


def _use_of(skill):
    sid = skill["id"]
    if sid not in _USE:
        d = skill.get("desc_kr") or ""
        m = re.search(r"\[충전\] 횟수를 (\d+) 소모", d)
        g = re.search(r"\[충전\] 횟수가 (\d+) 이상, (\d+) 미만이면", d)
        _USE[sid] = (int(m.group(1)), 0, 99) if m else ("all", int(g.group(1)), int(g.group(2))) if "횟수를 전부 소모" in d and g else None
    return _USE[sid]


def _gain_of(skill):
    sid = skill["id"]
    if sid not in _GAIN:
        _GAIN[sid] = {i: any("(스킬당 1회)" in x for x in c.get("desc_kr") or () if "[충전] 횟수" in x and "증가" in x)
                      for i, c in enumerate(skill.get("coins") or ())
                      if any(re.search(r"자신의 \[충전\] 횟수 \d+ 증가", x) for x in c.get("desc_kr") or ())}
    return _GAIN[sid]


def _sync(cx, s_now):
    """누적 소모 = 본체 몫 s_now + 발동 몫 E. 본체가 준 floor(s_now/10) 와 합친 floor((s_now+E)/10) 의 차이만 스크립트가 지닌다."""
    m = cx.mem
    t = (s_now + m["E"]) // CUM - s_now // CUM
    if t != m["p"]:
        cx.me.add(C, t - m["p"], 0)
        m["p"] = t


def _gain_four(u):
    if u.get(FOUR) >= FOUR_CAP:   # 최대치 초과분은 다음 턴에 (정의)
        u.add(FOUR, 1, nxt=True)
    else:
        u.add(FOUR, 1)


def _hit(cx, cpow_up):
    """발동 '차원 베기' 코인 한 번 적중: 직접 피해를 cx.mem["xd"] 에 쌓고, [파열] 2 부여 후 [파열] 발동 (키워드 피해)."""
    u, tg = cx.me, cx.tg
    p = max(0.05, min(0.95, 0.5 + u.sp / 100))
    fin = min(SLICE_FIN_CAP, (u.get(C, True) + tg.get("Burst") + tg.get(RIFT)) // 6)
    cx.mem["xd"] = cx.mem.get("xd", 0.0) + (SLICE_BASE + fin + (SLICE_COIN + cpow_up) * p) * SLICE_LVL
    tg.add("Burst", SLICE_BURST, 0)
    cx.kw += tg.get("Burst")
    tg.tick("Burst")


def _slice(cx):
    """아군 공격 종료시 [차원 표류] 1 소모 -> '차원 베기' 발동 -> [사색 차원] 1. 발동했으면 True."""
    u = cx.me
    if u.get(DRIFT) < 1:
        return False
    u.spend(DRIFT, 1)
    up = 0
    if u.get(C, True) >= SLICE_USE:   # [사용시] 충전 횟수 2 소모하여 코인 위력 +1 (모자라면 소모 없음)
        u.spend(C, SLICE_USE, True)
        cx.mem["E"] += SLICE_USE
        cx.mem["n"] += 1
        up = 1
    _hit(cx, up)
    u.add(C, 0, SLICE_GAIN + (u.get(FOUR) >= FOUR_BONUS))   # 적중: 충전 횟수 6 (+[사색 차원] 3~ 1)
    if u.get(DRIFT) >= 1:   # [차원 표류] 1 소모하여 코인 재사용 (재사용 적중은 충전 획득 없음: 스킬당 1회)
        u.spend(DRIFT, 1)
        _hit(cx, up)
    _gain_four(u)
    return True


def setup(cx):
    _spd_ranges()
    # 공용 난수를 쓰면 앞면·합 판정이 흔들린다: 공용 난수 상태에서 (소비 없이) 씨앗을 뽑는다
    cx.mem.update(r=random.Random(hash(cx.rnd.getstate()[1])), S=0, E=0, p=0, n=0, fast=0, slow=0, once=set())


def turn_start(cx):
    r, sp = cx.mem["r"], cx.me.state.get("속도", 5)
    fast = 0
    for _ in range(TEAM_N):
        lo, hi = r.choice(_SPD)
        a = r.randint(lo, hi)
        fast += a > sp or (a == sp and r.random() < 0.5)
    cx.mem["fast"], cx.mem["slow"] = fast, TEAM_N - fast
    k = fast   # 이상보다 빠른 아군의 공격: 이상 스킬([사용전] 전환 판정)보다 먼저
    while k and _slice(cx):
        k -= 1
    _sync(cx, cx.mem["S"])
    return cx.mem.pop("xd", 0.0)


def skill_use(cx, skill):
    cx.mem["once"] = set()
    u_ = _use_of(skill)
    have = cx.me.get(C, True)
    pred = 0
    if u_ and u_[0] == "all":
        pred = have if u_[1] <= have < u_[2] else 0
    elif u_:
        pred = u_[0] if have >= u_[0] else 0
    # 본체의 [사용시] 소모와 누적 위력 판정은 이 훅 바로 뒤: 합친 장부의 몫을 미리 맞춘다
    _sync(cx, cx.mem["S"] + pred)


def coin_hit(cx, skill, i, head, crit):
    once = _gain_of(skill).get(i)
    if once is None:
        return
    if once:
        if i in cx.mem["once"]:
            return
        cx.mem["once"].add(i)
    if cx.me.get(FOUR) >= FOUR_BONUS:   # [사색 차원] 3~: 자신의 스킬로 얻는 충전 횟수 +1
        cx.me.add(C, 0, 1)


def turn_end(cx):
    m = cx.mem
    m["S"] += cx.spent.get(C, 0)   # 이번 턴 본체 소모 (실제 값으로 맞춤)
    _sync(cx, m["S"])
    k = m["slow"]   # 이상보다 느린 아군의 공격: 이상 공격 뒤
    while k and _slice(cx):
        k -= 1
    _sync(cx, m["S"])
    _W.rift_end(cx)   # 2026-12-11: 대상의 [차원 균열] -> 턴 종료 시 [파열] 횟수 (아군 '차원 베기' 뒤)
    return m.pop("xd", 0.0)


# [충전] 위력 5 = 누적 소모 50 (사차각의 15 포함). 한 턴 스킬 하나로는 8턴 끝 무렵 사차각에서만 닿는다:
# 사차각 4코인 판정 때 위력 분포 1:12 2:28 3:48 4:18 5:6, 충족률 시드마다 0~0.03 -> 0 이 나와도 절반(0.5)으로 돌리지 않는다
REAL = {"u|1011605:0"}
