"""N사 E.G.O::경멸, 경외 료슈: [시선] <-> [경멸] 순환, '경멸 밑으로…' 공격 종료 소모와 [경멸의 시선], [진동 - 과다출혈] 폭발, S3 [시선] 조건 위력 +2."""
NOTE = ("정의: [시선](최댓값 7) '턴 종료시 수치가 7이면, 다음 턴에 경멸로 변환됨', [경멸](최댓값 1) '경멸이 있는 대상은 시선을 얻을 수 없음, "
        "턴 종료 시 소멸하면서 다음 턴에 시선 7 얻음'. 공통 규칙은 대상 보유 자원의 정의를 돌리지 않아 [경멸]이 장부에 들어올 길이 없었다 "
        "(EX '대상에게 [경멸]이 있으면 피해량 +235%' 가 절반, [사용전] 전환 조건의 '[경멸]의 합이 1 이상' 도 시선 7 로만). "
        "턴 종료 훅이 대상 [시선] 7 -> 다음 턴 [경멸] 1, [경멸] -> 다음 턴 [시선] 7 로 바꾸고, [경멸]이 있으면 [시선] 획득을 막는다. "
        "EX '경멸 밑으로 쏟아지는 경외의 시선' '[공격 종료시] 적중한 모든 대상의 [시선] 또는 [경멸] 전부 소모' 는 공통 규칙이 자기 [경멸] 소모로 읽었다. "
        "TEXT 로 지우고 공격 종료 훅이 대상의 둘을 전부 소모한 뒤, 패시브 '놓쳤던 @#$의 손' '기본 공격 스킬로 적의 [시선] 또는 [경멸]을 소모했다면, "
        "다음 턴에 (소모한 [시선]/2 + 소모한 [경멸]x3)만큼 [경멸의 시선] 획득 (턴 당 최대 6. 소수점 버림)' 을 낸다 (공통 규칙은 '상시' 로 읽어 한 번도 안 냈다, "
        "TEXT 로 지움). [경멸의 시선] 정의 '턴 종료 시 효과 소멸됨' 도 턴 종료 훅이 한다 (7 이면 [시선의 경멸] 변환은 턴당 최대 6 이라 닿지 않음). "
        "[진동 - 과다출혈] 정의 '진동 폭발 시 (진동 위력과 출혈 위력의 합/2)만큼 색욕 속성 피해, 출혈 횟수 1 감소': [진동 폭발] 코인(S2 2코인은 횟수 3 이상일 때, "
        "S3 3코인, EX 1코인)이 적중했을 때 대상에 [진동 - 과다출혈]이 있으면 그 피해를 키워드 피해로 더하고 [출혈] 횟수 1 을 줄인다. "
        "S2 2코인 폭발 여부는 폭발 뒤 횟수 2 이상(폭발 전 3 이상)으로 본다. "
        "S3 '대상에게 [시선]이 있으면, 이 스킬에서 부여하는 [출혈], [진동] 위력 +2': 1코인 [진동]·[출혈] 2 부여에 2 씩 더한다 "
        "(2코인은 횟수만 늘려 위력 부여가 없음). 조건은 스킬 사용 때 대상 장부. TEXT 로 원문 줄을 지운다. "
        "[시선] 1당 받는 피해 +10%, [경멸] -50% 는 엔진 공통 수정(대상에게 건 고유 상태의 받는 피해량) 몫이라 두지 않는다. "
        "가정: 대상은 보스 하나 (사망 시 옮겨감 없음)")
GAZE, SCORN, SG, OVER = "시선", "경멸", "경멸의 시선", "진동 - 과다출혈"
VIB, BLEED = "Vibration", "Laceration"
S2, S3, EX = 1041202, 1041203, 1041205
BURST = {S3: 2, EX: 0}          # 늘 [진동 폭발] 하는 코인
BURST_IF = {S2: (1, 2)}         # 횟수 조건 폭발 코인: (코인, 폭발 뒤 진동 횟수 하한)
S3_LINE = "대상에게 [시선]이 있으면, 이 스킬에서 부여하는 [출혈], [진동] 위력 +2"
EX_LINE = "[공격 종료시] 적중한 모든 대상의 [시선] 또는 [경멸] 전부 소모"
PSV_HEAD = "기본 공격 스킬로 적의 [시선] 또는 [경멸]을 소모했다면,"
PSV_GAIN = "만큼 [경멸의 시선] 획득"
SG_CAP = 6
SOURCES = {"tg": {SCORN}, "me": {SG}}


def TEXT(ident):
    for s in ident["skills"] + ident.get("extra_skills", []):
        if s["id"] in (S3, EX):
            s["desc_kr"] = "\n".join(x for x in s["desc_kr"].split("\n") if x.strip() not in (S3_LINE, EX_LINE))
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if PSV_HEAD not in x and PSV_GAIN not in x)
    return ident


def setup(cx):
    tg = cx.tg
    o_add = tg.add

    def add(k, pot=0, cnt=0, nxt=False):
        if k == GAZE and (pot > 0 or cnt > 0) and (tg.get(SCORN) or (nxt and tg.next.get(SCORN))):
            return None   # [경멸]이 있는 대상은 [시선]을 얻을 수 없음
        return o_add(k, pot, cnt, nxt)
    tg.add = add


def skill_use(cx, skill):
    cx.mem["gaze_at_use"] = bool(cx.tg.get(GAZE))


def coin_hit(cx, skill, i, head, crit):
    sid = skill["id"]
    if sid == S3 and i == 0 and cx.mem.get("gaze_at_use"):
        cx.tg.add(VIB, 2)
        cx.tg.add(BLEED, 2)
    burst = BURST.get(sid) == i
    if sid in BURST_IF:
        c_, n_ = BURST_IF[sid]
        burst = i == c_ and cx.tg.get(VIB, True) >= n_
    if burst and OVER in cx.tg.st and cx.tg.get(VIB):
        cx.kw += (cx.tg.get(VIB) + cx.tg.get(BLEED)) / 2
        if cx.tg.get(BLEED):
            cx.tg.tick(BLEED)
    return None


def attack_end(cx, skill):
    if skill["id"] != EX:
        return
    g, s = cx.tg.get(GAZE), cx.tg.get(SCORN)
    cx.tg.st.pop(GAZE, None)
    cx.tg.st.pop(SCORN, None)
    n = min(SG_CAP, int(g / 2 + s * 3))
    if n:
        cx.me.add(SG, n, 0, True)


def turn_end(cx):
    tg = cx.tg
    cx.me.st.pop(SG, None)   # [경멸의 시선] 턴 종료 시 소멸 (다음 턴 몫은 next 에 있다)
    if tg.get(SCORN):
        tg.st.pop(SCORN, None)
        tg.st.pop(GAZE, None)
        tg.next.pop(SCORN, None)
        tg.next[GAZE] = [7, 1]
    elif tg.get(GAZE) >= 7:
        tg.st.pop(GAZE, None)
        tg.next.pop(GAZE, None)
        tg.next[SCORN] = [1, 1]
