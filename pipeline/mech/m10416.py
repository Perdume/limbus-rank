"""르누아르 신발관 료슈: [르누아르 개버딘 원단 코트] <-> [아르뮈르 에비이예], 턴 시작 보호막, S3 교체, 보호막 피격 효과."""
NOTE = ("코트 정의: 자신의 스킬·패시브로 [보존] 횟수를 얻으면 얻은 만큼, 소모하면 (소모 x 2)만큼 코트 증가 (턴당 최대 30). "
        "코트가 100이 되면 다음 턴에 [아르뮈르 에비이예] 100으로 바뀌고, 아르뮈르가 0이 되면 다시 코트로. "
        "2026-12-07 인격별 점검에서 더함: 패시브 '턴 시작 시 최대 체력의 (코트 + 아르뮈르)/5% 보호막'(여러 줄로 갈라져 공통 규칙이 못 읽음), "
        "'아르뮈르가 있으면 트리플 스탬피드 스티칭이 원 킥 - 쿠튀르 뮐티플로 적용됨'(S3 를 [사용전] 교체로 바꿔 쓰고, 원 킥의 자리를 S3 로 둬 스킬 3 기프트·패시브가 닿게), "
        "아르뮈르 정의 '턴 시작 시 정신력 8 회복', 보존 패시브 '[보존] 위력 3 이상이고 횟수 12 미만이면 기본 스킬로 얻는 [보존] 횟수 +1', "
        "코트 정의 '보호막이 있을 때 피격 시 5 증가 (턴당 최대 10)'·'턴 종료 시 보호막이 남아 있으면 10 증가', "
        "되먹임 '보호막이 있을 때 피격 시 대상에게 [진동] 2 (턴당 2회)'. 피격 순간을 훅으로 볼 수 없어 턴 끝에 판정: "
        "이번 턴에 맞았고 보호막이 끝까지 남았으면 보호막 상태 피격 2회(적 코인 3개 중), 보호막이 있었다가 다 깎였으면 1회로 센다. "
        "아르뮈르·코트의 '수치 25당 공격·방어 레벨', 보존 패시브 '(소모한 수치 x 5) 보호막'은 공통 규칙 몫으로 남김")
C, A, P = "르누아르 개버딘 원단 코트", "아르뮈르 에비이예", "보존"
SH = "보호막"
SOURCES = {"me": {C, A}}
S1, S2, S3, KICK = 1041601, 1041602, 1041603, 1041605
BASE = {S1, S2, S3, KICK}
SWAP_LINE = "[사용전] 자신의 [아르뮈르 에비이예]가 1 이상이면, ‘원 킥 - 쿠튀르 뮐티플’로 발동됨"
DROP = ("턴 시작 시,", "- 자신의 최대 체력의 ([르누아르 개버딘 원단 코트]", "+ [아르뮈르 에비이예])/5%만큼 보호막 얻음",
        "- [아르뮈르 에비이예]가 있으면, ‘트리플 스탬피드 스티칭’이 ‘원 킥 - 쿠튀르 뮐티플’로 적용됨",
        "자신의 [보존] 위력이 3 이상이면, [보존] 횟수가 12 미만일 때", "자신의 기본 스킬로 획득하는 [보존] 횟수 획득량 +1",
        "자신에게 보호막이 있을 때 적에게 피격 시,", "대상 적에게 [진동] 위력 2 부여 (적 별로 턴당 2회)")
# 보존 패시브 '기본 공격 스킬 사용 시, - 피해량 +(자신의 [보존] 위력 x 2)% (최대 10%) / · 트리플 스탬피드 스티칭, 원 킥 - 쿠튀르 뮐티플이면,
# 대신 피해량 +(자신의 [보존] 위력 x 4)% (최대 20%)' (2026-12-11 Gemini 대조): 엔진이 패시브 계산식 피해량을 읽지 않아 점수 psv_parse 의
# 상한 20% 가 모든 스킬에 늘 붙었다. 스킬 번호 줄로 고쳐 써 엔진 패시브 규칙(슬롯 한정, 식 판정)이 읽게 한다 (원 킥은 S3 자리).
PSV_DMG_OLD = ("- 피해량 +(자신의 [보존] 위력 x 2)% (최대 10%)", "· ‘트리플 스탬피드 스티칭’, ‘원 킥 - 쿠튀르 뮐티플’이면,",
               "대신 피해량 +(자신의 [보존] 위력 x 4)% (최대 20%)")
PSV_DMG_NEW = ("스킬 1, 스킬 2 피해량 +(자신의 [보존] 위력 x 2)% (최대 10%)", "스킬 3 피해량 +(자신의 [보존] 위력 x 4)% (최대 20%)")
SP_MAX = 45
ARM_SP = 8


def TEXT(ident):
    for s in ident["skills"]:
        if s["id"] == S3:
            s["desc_kr"] = SWAP_LINE + "\n" + s["desc_kr"]
    for s in ident.get("extra_skills", []):
        if s["id"] == KICK:
            s["slot"] = "S3"   # 'S3 가 원 킥으로 적용됨': 스킬 3 을 가리키는 기프트·패시브가 그대로 닿게
    for p in ident["passives"]:
        ls_ = [x for x in p["desc_kr"].split("\n") if x.strip() not in DROP]
        if any(x.strip() in PSV_DMG_OLD for x in ls_):
            ls_ = [x for x in ls_ if x.strip() not in PSV_DMG_OLD] + list(PSV_DMG_NEW)
        p["desc_kr"] = "\n".join(ls_)
    return ident


def _bump(cx, n):
    if cx.me.get(A):
        return
    room = 30 - cx.mem.get("turn_gain", 0)
    n = min(n, room)
    if n > 0:
        cx.mem["turn_gain"] = cx.mem.get("turn_gain", 0) + n
        cx.me.add(C, n)


def _coat(cx, n):
    """보존과 상관없는 코트 증가 (보호막 피격·턴 종료 보호막): 30 한도 밖, 아르뮈르 상태에선 없음."""
    if n > 0 and not cx.me.get(A):
        cx.me.add(C, n)


def setup(cx):
    u = cx.me
    o_add, o_spend = u.add, u.spend

    def add(k, pot=0, cnt=0, nxt=False):
        if k == P and cnt > 0:
            if cx.mem.get("base") and u.get(P) >= 3 and u.get(P, count=True) < 12:
                cnt += 1   # 보존 패시브: 기본 스킬로 얻는 [보존] 횟수 +1
            _bump(cx, cnt)
        return o_add(k, pot, cnt, nxt)

    def spend(k, n=None, count=False):
        got = o_spend(k, n, count)
        if k == P and count and got:
            _bump(cx, 2 * got)
        return got
    u.add, u.spend = add, spend


def turn_start(cx):
    me, mem = cx.me, cx.mem
    mem["turn_gain"] = 0
    if mem.pop("to_armure", False):   # 아르뮈르가 0 이 되면 코트로 돌아가는 것은 코트가 0 에서 다시 쌓이는 것과 같다
        me.st.pop(C, None)
        me.add(A, 100)
    sh = cx.hpmax * (me.get(C) + me.get(A)) / 5 / 100
    if sh > 0:
        me.add(SH, sh)
    if me.get(A):
        me.sp = min(SP_MAX, me.sp + ARM_SP)
    mem["sh_seen"] = me.get(SH)


def skill_use(cx, skill):
    cx.mem["base"] = skill["id"] in BASE
    cx.mem["sh_seen"] = max(cx.mem.get("sh_seen", 0), cx.me.get(SH))
    return None


def turn_end(cx):
    me, mem = cx.me, cx.mem
    mem["base"] = False
    left = me.get(SH)
    if cx.hurt and mem.get("sh_seen", 0) > 0:
        n = 2 if left > 0 else 1   # 보호막 상태로 맞은 횟수 (턴당 2회 한도)
        _coat(cx, 5 * n)
        cx.tg.add("Vibration", 2 * n)
    if left > 0:
        _coat(cx, 10)
    if me.get(C) >= 100:
        mem["to_armure"] = True
