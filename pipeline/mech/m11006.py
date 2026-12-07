"""로보토미 E.G.O:: 홍적 싱클레어: [부적] 정의 효과, S3 부적 넘기기, 패시브 '부적 떼기' (2026-12-07 인격별 점검)."""
NOTE = ("[부적]은 데이터 부여로 모이기만 하고 정의 효과가 하나도 돌지 않았다 (이 인격의 주 피해원). 정의: 최댓값 6, "
        "'공격 적중 시 대상의 파열 횟수를 1 소모하여 (수치/2)만큼 파열 부여 (횟수를 소모한 경우 최소 1)', '피격 시 (수치/2)만큼 파열을 얻고 수치 1 감소 "
        "(최소 1)', '턴 종료 시 수치가 6 이상이면 전부 소모하고 수치만큼 고정 피해'. 스크립트가 자신과 대상 양쪽의 [부적]에 이를 돌린다: "
        "자신이 가진 [부적]은 싱클레어의 코인 적중마다 대상 [파열] 횟수 1 -> 위력 (수치/2), 피격된 턴 끝에 한 번 자신 [파열] (수치/2)·수치 1 감소, "
        "6 이상이면 턴 끝에 전부 잃고 그만큼 체력 피해. 대상이 가진 [부적]은 싱클레어의 코인 적중마다 대상 [파열] 위력 (수치/2) (최소 1)·수치 1 감소, "
        "턴 끝에 남은 수치는 팀원 타격이 같은 식으로 다 쓴다고 본다 (가정: 팀원 공격이 턴마다 [부적] 수치보다 많이 적중; 팀원 타격의 피해는 세지 않고 "
        "쌓인 [파열] 위력만 남는다). "
        "S3 1코인 '자신의 부적 5 소모. 부적 5 부여'는 데이터 부여(UsingBuffStack_Talisman5)가 반반으로 주고 자신의 것은 줄지 않았다. "
        "TEXT 로 그 데이터 부여를 빼고 스크립트가 자신 [부적] 5 이상일 때 5 를 옮긴다. 패시브 '부적 떼기'('공격 적중 시 대상에게 [파열]이 있으면 "
        "부적 1을 얻음')는 괄호 없는 자원 이름이라 읽히지 않았다. TEXT 로 빼고 코인 적중마다 준다. 대상 [부적]이 쥔 공격 효과(적의 공격)는 범위 밖")
TAL, BURST = "부적", "Burst"
SOURCES = {"me": {TAL}, "tg": {TAL}}
S3 = 1100603
CAP = 6


def TEXT(ident):
    for s_ in ident["skills"]:
        if s_["id"] == S3:
            s_["buffs"] = [b for b in s_["buffs"] if not (b["keyword"] == "Talisman" and b["side"] == "enemy")]
    for p in ident["passives"]:
        if p.get("name_kr") == "부적 떼기":
            p["desc_kr"] = ""
    return ident


def _tg_tal_hit(tg):
    m = tg.get(TAL)
    if m:
        tg.add(BURST, max(1, m // 2))
        tg.spend(TAL, 1)


def coin_hit(cx, skill, i, head, crit):
    me, tg = cx.me, cx.tg
    if skill["id"] == S3 and i == 0 and me.get(TAL) >= 5:
        me.spend(TAL, 5)
        tg.add(TAL, 5)
    n = me.get(TAL)
    if n:   # 자신의 [부적]: 대상 [파열] 횟수 1 소모 -> (수치/2) 부여
        if tg.get(BURST, True) >= 1:
            tg.tick(BURST)
            tg.add(BURST, max(1, n // 2))
        elif n // 2:
            tg.add(BURST, n // 2)
    _tg_tal_hit(tg)   # 대상의 [부적]: 피격 시
    if tg.get(BURST):   # 패시브 '부적 떼기'
        me.add(TAL, 1)


def turn_end(cx):
    me, tg = cx.me, cx.tg
    n = me.get(TAL)
    if n and cx.hurt:   # 피격: 한 턴에 한 번으로 셈
        me.add(BURST, max(1, n // 2))
        me.spend(TAL, 1)
    n = me.get(TAL)
    if n >= CAP:
        me.spend(TAL)
        me.hp = max(1.0, me.hp - n)
    m = tg.get(TAL)
    if m >= CAP:
        tg.spend(TAL)
        cx.kw += m
    while tg.get(TAL):   # 팀원 타격
        _tg_tal_hit(tg)
