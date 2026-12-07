"""새벽 사무소 해결사 파우스트: [불꽃나비의 관] 정의, [전투 감각], [진동 - 작열], 사출-정오·연계 문장 (2026-12-07 파우스트 점검)."""

NOTE = ("[불꽃나비의 관] 정의 (최댓값 30, 턴당 최대 20 까지 얻음): '기본 스킬 적중 시, 수치 2 증가'를 공통 규칙이 안 읽어 관이 스킬 사용 획득(4/6/8)으로만 "
        "올랐다. 기본 스킬(사출-정오 포함) 코인 적중마다 2, 이번 턴 획득이 20 을 넘지 않게. 턴 종료 시 20 을 넘으면 넘은 양의 절반만큼 다음 턴에 자신 [화상], "
        "30 이면 대신 [화상] 5, 횟수 2. "
        "[전투 감각] (최대 3, 사출-정오 공격 종료 1): 패시브 '자신에게 [전투 감각]이 있을 때 전투 시작 시 (수치 x 3)만큼 [불꽃나비의 관] 얻음'은 "
        "'수치'를 못 읽어 관을 1 로 올리는 줄이 되었다 -> 이 줄을 지우고 턴 시작에 3 x [전투 감각]. 정의 '기본 스킬로 부여하는 화상 위력·횟수 부여값 +1': "
        "S1 1코인(화상 2, 횟수 1), S2 1코인(횟수), S2 2코인 재사용(화상 1), S3 3코인 재사용(화상 1) 에 1 씩. '사출 피해량 +(수치 x 5)%', "
        "'사출-정오 +(수치 x 10)%' 는 그 스킬에 '[전투 감각] 1당 피해량 +10% (최대 30%)' 줄로 더한다 (TEXT). 사출 +5% 는 시뮬에서 채울 길이 없어 뺀다 "
        "(감각은 사출-정오로만 얻고 그 뒤 관이 30 이라 S3 는 늘 사출-정오, 관을 비우는 정오의 해체는 수비 스킬). 속도 +2 는 이 인격 조건에 쓰이지 않아 넣지 않는다. "
        "패시브 '단열 코트' '[화상] 효과로 받는 피해량 -50% (체력 50% 미만이면 -75%, 소수점 버림)': 시뮬의 턴 종료 자기 화상 피해가 이 줄을 안 읽어, "
        "턴 종료 훅에서 자기 화상 위력을 그 피해만큼(절반·4분의 1, 버림)으로 잠시 낮추고 다음 턴 시작에 되돌린다. "
        "[진동 - 작열] (S3 2코인·사출-정오의 [진폭 변환]): 진동 폭발 시 (진동 위력 + 화상 위력)/2 만큼 분노 피해, 대상 화상 횟수 1 감소. "
        "폭발 코인: S2 2코인 재사용(스킬당 1회), S3·사출-정오 3코인(스킬당 3회). 폭발 여부는 코인 직전 대상 진동으로 판정. 대상 진동이 없어지면 작열도 없앤다. "
        "폭발 스킬 피격의 흐트러짐 손상(효과 위력만큼)은 넣지 않는다. "
        "사출-정오 '피해량 +(자신과 타겟의 [화상] 위력 합)% (최대 20%)'는 말없이 절반이던 것을 '(자신의 [화상] 위력 + 대상의 [화상] 위력)%' 꼴로 (TEXT). "
        "추가 스킬 '연계'의 '[사용시] [불꽃나비의 관] 수치에 따라 / - 1당 피해량 +2% (최대 60%) / - 10당 최종 위력 +1 (최대 3)'도 머리 줄을 풀어 쓴다")
CROWN, SENSE, BURN, VIB, MARK = "불꽃나비의 관", "전투 감각", "Combustion", "Vibration", "진동 - 작열"
S1, S2, S3, LINK, NOON = 1021601, 1021602, 1021603, 1021605, 1021606
BASIC = {S1, S2, S3, NOON}
SOURCES = {"me": {CROWN, SENSE}, "tg": {MARK}}
# 폭발 코인: 스킬 -> (코인 번호, 재사용 적중만인가, 스킬당 한도)
BURST = {S2: (1, True, 1), S3: (2, False, 3), NOON: (2, False, 3)}
P_OLD = "자신에게 [전투 감각]이 있을 때 전투 시작 시 (수치 x 3)만큼 [불꽃나비의 관] 얻음"
NOON_OLD = "피해량 +(자신과 타겟의 [화상] 위력 합)% (최대 20%, 대상별로 적용)"
NOON_NEW = "피해량 +(자신의 [화상] 위력 + 대상의 [화상] 위력)% (최대 20%)"
LINK_OLD = "[사용시] [불꽃나비의 관] 수치에 따라\n- 1당, 피해량 +2% (최대 60%)\n- 10당, 최종 위력 +1 (최대 3)"
LINK_NEW = "[사용시] [불꽃나비의 관] 1당, 피해량 +2% (최대 60%)\n[사용시] [불꽃나비의 관] 10당, 최종 위력 +1 (최대 3)"
# '사출 +(수치 x 5)%' 는 넣지 않는다: 시뮬에서 [전투 감각]은 사출-정오로만 얻고, 그 뒤 관이 30 그대로라 S3 는 늘 사출-정오로 바뀐다 (정오의 해체가 관을 비우지만 수비 스킬이라 시뮬 밖)
SENSE_LINE = {NOON: "[전투 감각] 1당 피해량 +10% (최대 30%)"}


def TEXT(ident):
    for p in ident["passives"]:
        p["desc_kr"] = p["desc_kr"].replace(P_OLD, "").strip()
    for s_ in ident["skills"] + (ident.get("extra_skills") or []):
        d = s_["desc_kr"].replace(NOON_OLD, NOON_NEW).replace(LINK_OLD, LINK_NEW)
        if s_["id"] in SENSE_LINE and SENSE_LINE[s_["id"]] not in d:
            d = (d + "\n" + SENSE_LINE[s_["id"]]).strip()
        s_["desc_kr"] = d


def _vsnap(cx):
    v = cx.tg.st.get(VIB)
    cx.mem["pv"] = (v[0], v[1]) if v else (0, 0)


def turn_start(cx):
    d = cx.mem.pop("coat", 0)
    if d and cx.me.st.get(BURN):   # 단열 코트로 낮춘 자기 화상 위력 되돌리기 (턴 종료 발동으로 사라졌으면 그대로)
        cx.me.st[BURN][0] += d
    cx.mem["c0"] = cx.me.get(CROWN)
    k = cx.me.get(SENSE)
    if k:
        cx.me.add(CROWN, 3 * k)


def skill_use(cx, skill):
    cx.mem["seen"], cx.mem["bursts"] = set(), 0
    _vsnap(cx)


def _gain_crown(cx, n):
    room = 20 - max(0, cx.me.get(CROWN) - cx.mem.get("c0", 0))
    if room > 0:
        cx.me.add(CROWN, min(n, room))


def coin_hit(cx, skill, i, head, crit):
    sid = skill.get("id")
    seen = cx.mem.setdefault("seen", set())
    re_ = i in seen
    seen.add(i)
    out = 0.0
    if sid in BURST:
        ci, only_re, cap = BURST[sid]
        p, c = cx.mem.get("pv", (0, 0))
        if i == ci and (re_ or not only_re) and cx.mem.get("bursts", 0) < cap and p > 0 and c > 0:
            cx.mem["bursts"] = cx.mem.get("bursts", 0) + 1
            if MARK in cx.tg.st:
                out += (p + cx.tg.get(BURN)) / 2
                if cx.tg.get(BURN):
                    cx.tg.tick(BURN)
    if sid in BASIC:
        _gain_crown(cx, 2)
        if cx.me.get(SENSE):
            if sid == S1 and i == 0:
                cx.tg.add(BURN, 1, 1)
            elif sid == S2 and i == 0 and cx.me.get(CROWN) >= 10:
                cx.tg.add(BURN, 0, 1)
            elif re_ and ((sid == S2 and i == 1) or (sid == S3 and i == 2)):
                cx.tg.add(BURN, 1)
    _vsnap(cx)
    return out


def turn_end(cx):
    n = cx.me.get(CROWN)
    if n >= 30:
        cx.me.add(BURN, 5, 2, nxt=True)
    elif n > 20:
        cx.me.add(BURN, (n - 20) // 2, nxt=True)
    if not cx.tg.get(VIB):
        cx.tg.st.pop(MARK, None)
    v = cx.me.st.get(BURN)
    if v and v[0] > 0:   # 단열 코트: 곧 있을 턴 종료 자기 화상 피해를 -50% (체력 50% 미만 -75%)
        keep = v[0] // 4 if cx.me.hp < 0.5 * cx.hpmax else v[0] // 2
        cx.mem["coat"] = v[0] - keep
        v[0] = keep
