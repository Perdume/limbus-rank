"""새벽 사무소 해결사 싱클레어: 불안정 E.G.O::밀랍날개 상태 순환, [불안정한 격정], 타오르는 일격, 화상 부여 +1 (2026-12-07 인격별 점검)."""
NOTE = ("상태 관련 줄은 모두 'E.G.O'가 들어 있어 공통 규칙이 건너뛰었다 (상태에 들어가지 않아 타오르는 일격을 한 번도 쓰지 않음). "
        "스크립트가 상태를 [밀랍날개] 1 로 장부에 두고, TEXT 가 '자신이 불안정 E.G.O 상태면'을 '자신의 [밀랍날개]가 1 이상이면'으로 고쳐 쓴다 "
        "(S1 코인 재사용, S2 정신력 소모, S3 -> '타오르는 일격' 변환은 공통 규칙이 그대로 읽는다). "
        "패시브 '불안정한 자아의 껍질': 턴 시작 시 정신력 40 이상이면 20 소모하고 상태에 들어감. 원문 '(이후 턴 시작 시 효과가 추가로 발동되지 않음)'을 "
        "전투당 한 번으로 읽는다 (다시 들어가는 길인 '한 턴에 아군 2명 이상 사망'은 모형 밖). 턴 시작 시 정신력 0 이하면 해제. "
        "상태 동안 [불안정한 격정]: 수치 = 상태로 보낸 턴 수, 턴 종료 시 정신력 수치 x 5 감소 (최대 40; 위키 'Volatile Passion' 문구), "
        "공격 적중 시 화상 1 부여, 메인 타겟에게 화상이 있으면 최종 위력 +1 (정의 효과라 공통 규칙이 이미 읽는다). "
        "패시브 '격정' 둘째 줄 '불안정 E.G.O 상태이고 정신력 0 이상이면 (정신력/20) 코인 위력, 45 면 +3'은 스크립트가 스킬을 쓸 때 "
        "[밀랍날개 위력]에 그 값을 넣고 TEXT 의 '[밀랍날개 위력] 1당, 코인 위력 +1 (최대 3)' 줄이 읽는다. "
        "첫 줄 '자신이 스킬로 부여하는 [화상] 위력과 횟수 +1 (턴 당 최대 6회 발동)': 코인 적중마다 대상의 [화상]이 늘었으면 (스킬의 부여) "
        "위력·횟수 +1 을 더 준다 (턴당 6회). 수비 스킬·'아군 2명 사망' 진입은 범위 밖")
WING, WPOW, FERV, BURN = "밀랍날개", "밀랍날개 위력", "불안정한 격정", "Combustion"
SOURCES = {"me": {WING, WPOW, FERV}}
OWNS = {FERV}
STATE = "자신이 불안정 E.G.O 상태면"
COND = f"자신의 [{WING}]가 1 이상이면"
DROP_PASSIVE = "불안정한 자아의 껍질"
AMP_LINE = "자신이 스킬로 부여하는 [화상] 위력과 횟수 +1"
POW_LINE = "자신이 불안정 E.G.O 상태이고, 정신력이 0 이상이면"
AMP_CAP = 6


def _fix(t):
    t = t.replace(STATE + ", 타오르는 일격으로 발동됨", f"[사용전] {COND}, '타오르는 일격'으로 발동")
    return t.replace(STATE, COND)


def TEXT(ident):
    for s_ in ident["skills"] + ident["extra_skills"] + ident["defense_skills"]:
        s_["desc_kr"] = _fix(s_["desc_kr"])
        for c in s_["coins"]:
            c["desc_kr"] = [_fix(x) for x in c["desc_kr"]]
    ps = []
    for p in ident["passives"]:
        if p.get("name_kr") == DROP_PASSIVE:
            # 상태 진입·해제·[불안정한 격정] 수치는 스크립트. [불안정한 격정] 정의 효과(최종 위력 +1)를 공통 규칙이 읽도록 이름이 든 줄만 남긴다
            # ('E.G.O'가 들어 있어 이벤트로는 읽히지 않는다)
            ps.append({**p, "desc_kr": "\n".join(l_ for l_ in p["desc_kr"].split("\n") if f"[{FERV}]" in l_)})
            continue
        lines = []
        for l_ in p["desc_kr"].split("\n"):
            if l_.startswith(AMP_LINE):
                continue   # 화상 부여 +1 은 스크립트 (턴당 6회)
            if l_.startswith(POW_LINE):
                l_ = f"자신의 [{WPOW}] 1당, 코인 위력 +1 (최대 3)"
            lines.append(l_)
        ps.append({**p, "desc_kr": "\n".join(lines)})
    ident["passives"] = ps
    return ident


def _set(u, k, v):
    u.spend(k)
    if v > 0:
        u.add(k, v)


def setup(cx):
    cx.mem.update(on=False, used=False, turns=0, amp=0, snap=(0, 0))


def turn_start(cx):
    m, me = cx.mem, cx.me
    m["amp"] = 0
    if m["on"] and me.sp <= 0:
        m["on"], m["turns"] = False, 0
    elif not m["on"] and not m["used"] and me.sp >= 40:
        me.sp -= 20
        m["on"] = m["used"] = True
    if m["on"]:
        m["turns"] += 1
    _set(me, WING, 1 if m["on"] else 0)
    _set(me, FERV, m["turns"] if m["on"] else 0)


def _burn(cx):
    return tuple(cx.tg.st.get(BURN) or (0, 0))


def skill_use(cx, skill):
    me = cx.me
    v = (3 if me.sp >= 45 else max(0, me.sp) // 20) if cx.mem["on"] and me.sp >= 0 else 0
    _set(me, WPOW, v)
    cx.mem["snap"] = _burn(cx)


def coin_hit(cx, skill, i, head, crit):
    m = cx.mem
    now = _burn(cx)
    if (now[0] > m["snap"][0] or now[1] > m["snap"][1]) and m["amp"] < AMP_CAP:
        cx.tg.add(BURN, 1, 1)
        m["amp"] += 1
    if m["on"]:
        cx.tg.add(BURN, 1)   # [불안정한 격정] 공격 적중 시 화상 1 (스킬 부여가 아니라 +1 대상 아님)
    m["snap"] = _burn(cx)


def turn_end(cx):
    if cx.mem["on"]:
        cx.me.sp = max(-45, cx.me.sp - min(40, 5 * cx.mem["turns"]))
