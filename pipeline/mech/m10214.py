"""검지 수행자: 【쪽지】 파우스트: [지령[쪽지]] 단계별 수행 조건, [지령 대상], [수행자의 검], [카르마] (m10115 의 지령 상수를 씀)."""
from . import m10115 as _B

NOTE = ("턴 시작 시 조작 슬롯의 기본 공격 스킬(최대 2개)에 [지령 표식]: 시뮬은 한 턴에 스킬 하나라 쓰는 스킬에 늘 표식이 있다고 본다 (가정). "
        "보스 한 명이라 '무작위 적 1명에게 [지령 대상]'은 늘 메인 타겟 (패시브 '상시' 줄은 시뮬이 발동하지 않아 스크립트가 턴 시작에 준다). "
        "(2026-12-07 파우스트 점검) 지령은 [지령의 가호]로 정해지는 [지령[쪽지]] 단계마다 수행 조건이 다르다: I(가호 0~2) 표식 스킬 사용 또는 적중, "
        "II(3~5) 표식 스킬 적중, III(6~8) E.G.O 각성 또는 표식 '스킬 3' 적중, IV(9) 모든 적 처치(보스전이라 수행 못 함). "
        "수행하면 메인 타겟에 [지령 대상]이 있으므로 '대신' 쪽: 턴 종료 시 정신력 8, [지령의 가호] 3 (최대 9). "
        "못 하면 [카르마] 5 (가호 9 면 안 얻음). 흐트러짐·패닉으로 스킬을 못 쓴 턴은 수행 여부를 따지지 않는다. "
        "전에는 지령을 늘 수행한 것으로 쳐서 S3 적중 없이 가호가 6 -> 9 로 올랐고, 설명문의 '[카르마] 5' 줄은 조건 없이 매 턴 발동했다. "
        "[카르마] 정의: 턴 시작 시 10당 방어 레벨 감소 1, 20당 취약 1 (자신): 취약만 넣는다 (시뮬 피격 계산이 자신의 방어 레벨 감소를 읽지 않음). "
        "[지령 대상] 정의 '검지 소속에게 받는 피해 +10%': 이 인격이 검지라 기본 스킬마다 '대상에게 [지령 대상]이 있으면, 피해량 +10%' 줄을 더한다 (TEXT). "
        "[수행자의 검]: [지령 대상]이 있는 대상에게 기본 스킬 적중 시 [호흡] 1, [침잠] 1 (턴당 1회 + 가호 3당 1회, 최대 +2). "
        "가호 9 면 기본 스킬의 [침잠] 위력 부여값 +1, [호흡] 위력 획득값 +1 (스킬별 해당 코인·사용시 효과에 1씩)")
MARK, GRACE = _B.MARK, _B.GRACE
TARGET, KARMA = "지령 대상", "카르마"
SOURCES = {"me": {MARK, GRACE, KARMA}, "tg": {TARGET}}
OWNS = {GRACE, KARMA, TARGET}
S1, S2, S3 = 1021401, 1021402, 1021403
LINE = "대상에게 [지령 대상]이 있으면, 피해량 +10%"
# 가호 9 의 '위력 부여값·획득값 +1' 이 붙는 효과: 코인 번호(0부터) -> (호흡 위력 얻음, 침잠 위력 부여)
BREATH_COIN = {S1: {0}, S2: {0}, S3: {0}}
SINK_COIN = {S1: {1}, S2: {1, 2}, S3: {1, 2}}
BREATH_USE = {S2, S3}


def TEXT(ident):
    for s_ in ident["skills"]:
        if s_["id"] in (S1, S2, S3) and LINE not in s_["desc_kr"]:
            s_["desc_kr"] = (s_["desc_kr"] + "\n" + LINE).strip()


def _tier(cx):
    g = cx.me.get(GRACE)
    return 4 if g >= 9 else 3 if g >= 6 else 2 if g >= 3 else 1


def turn_start(cx):
    _B.turn_start(cx)   # [지령 표식]
    cx.tg.st.pop(TARGET, None)
    cx.tg.add(TARGET, 1)
    k = cx.me.get(KARMA)
    if k >= 20:
        cx.me.add("취약", k // 20)
    cx.mem.update(tier=_tier(cx), used=False, hit=False, hit3=False, procs=0)


def skill_use(cx, skill):
    cx.mem["used"] = True
    if cx.me.get(GRACE) >= 9 and skill.get("id") in BREATH_USE:
        cx.me.add("Breath", 1)


def coin_hit(cx, skill, i, head, crit):
    sid = skill.get("id")
    if sid not in (S1, S2, S3):
        return
    cx.mem["hit"] = True
    if sid == S3:
        cx.mem["hit3"] = True
    g = cx.me.get(GRACE)
    if g >= 9:
        if i in BREATH_COIN.get(sid, ()):
            cx.me.add("Breath", 1)
        if i in SINK_COIN.get(sid, ()):
            cx.tg.add("Sinking", 2 if sid == S1 and i == 1 and crit else 1)
    if cx.tg.get(TARGET) and cx.mem.get("procs", 0) < 1 + min(2, g // 3):
        cx.mem["procs"] = cx.mem.get("procs", 0) + 1
        cx.me.add("Breath", 1)
        cx.tg.add("Sinking", 1)


def turn_end(cx):
    if not cx.mem.get("used"):
        return
    t = cx.mem.get("tier", 1)
    done = (t == 1) or (t == 2 and cx.mem.get("hit")) or (t == 3 and cx.mem.get("hit3"))
    u = cx.me
    if done:
        if u.get(GRACE) < 9:
            u.add(GRACE, min(3, 9 - u.get(GRACE)))
        u.sp = min(45, u.sp + 8)
    elif u.get(GRACE) < 9:
        u.add(KARMA, 5)
