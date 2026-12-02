"""거미집 검지 아비 이상: [지령]·[지령 표식]·[지령의 가호]·[해금] 단계 (검지 지령 공통, m10314 도 씀)."""
NOTE = ("턴 시작 시 조작 슬롯의 기본 공격 스킬(최대 2개)에 [지령 표식]: 시뮬은 한 턴에 스킬 하나라 쓰는 스킬에 늘 표식이 있다고 본다 (가정). "
        "보스 한 명이라 메인 타겟에 늘 [지령 대상] -> 지령 수행 시 정신력 8 회복, [지령의 가호] 3. "
        "[해금 - II]부터는 이번 턴에 [대행 [헤르메스]]가 9가 되었을 때만 [지령의 가호] 3 (정신력 4 회복). "
        "턴 종료 시 [지령의 가호] 3/6/9 -> [해금 - I]/[해금 - II]/[해금 - III], [해금] 단계 = 1/2/3")
MARK, GRACE, TIER, HERMES = "지령 표식", "지령의 가호", "해금", "대행 [헤르메스]"
TIERS = ("해금 - I", "해금 - II", "해금 - III")
SOURCES = {"me": {MARK, GRACE, TIER, *TIERS}}
OWNS = {GRACE, TIER, *TIERS}   # 설명문 이벤트로는 얻지 않는다 (스크립트가 턴 종료에 정한다)
TWO_STAGE = True   # 해금 II 부터 [헤르메스] 9 가 필요한가 (이상 True, 돈키호테 False)


def _tier(cx):
    g = cx.me.get(GRACE)
    return 3 if g >= 9 else 2 if g >= 6 else 1 if g >= 3 else 0


def turn_start(cx):
    u = cx.me
    u.st.pop(MARK, None)
    u.add(MARK, 1)
    cx.mem["h0"] = u.get(HERMES)


def turn_end(cx, two_stage=None):
    u = cx.me
    two_stage = TWO_STAGE if two_stage is None else two_stage
    t = _tier(cx)
    if t < 2 or not two_stage:
        gain, sp = 3, 8
    elif cx.mem.get("h0", 0) < 9 <= u.get(HERMES):
        gain, sp = 3, 8
    else:
        gain, sp = 0, 4
    if gain and u.get(GRACE) < 9:
        u.add(GRACE, min(gain, 9 - u.get(GRACE)))
    u.sp = min(45, u.sp + sp)
    t = _tier(cx)
    for k in TIERS + (TIER,):
        u.st.pop(k, None)
    if t:
        u.add(TIERS[t - 1], 1)
        u.add(TIER, t)
