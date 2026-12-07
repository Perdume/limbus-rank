"""흑수 - 유 싱클레어: [혈염 [血炎]] 정의 효과·감소, 잃은 체력 공격 레벨, 코인 추가 피해, 홍루용 줄 분리 (2026-12-07 인격별 점검)."""
NOTE = ("[혈염 [血炎]] 정의 '자신의 기본 스킬로 적에게 부여하는 화상, 파열 위력 +1'과 '턴 종료시 수치 1 감소'를 공통 규칙이 읽지 않아, 부여 +1 은 없고 "
        "[혈염]은 줄지도 않았다. 코인 적중마다 대상의 [화상]·[파열] 위력이 늘었으면 (스킬의 부여) 각각 +1 을 더 주고, 턴 끝에 [혈염] 1 을 뺀다. "
        "패시브 '싸움에 취해보죠' '전투 종료시 자신에게 [화상]이 있으면, 다음 턴 시작시 [혈염] 1 …'의 [혈염] 몫도 빠져 있어 넣는다 (피해량 증가 둘은 공통 규칙). "
        "'전투 시작시 자신의 잃은 체력 20%당 [공격 레벨 증가], [방어 레벨 증가] 1 얻음 (최대 3)'은 방어 레벨만 읽혀 공격 레벨을 턴 시작에 준다. "
        "S2 3코인·S3 3코인 '[앞면 적중시] 이 코인 최종 피해량의 10%만큼 추가 분노/탐식 피해', S3 4코인 '20%만큼 모든 대상에게 추가 탐식 피해'는 "
        "읽히지 않아 앞면 적중 때 그 코인 피해의 10%/20% 를 더한다. "
        "패시브 '투계'의 '- 스킬로 [파열] 위력 또는 횟수 부여 시, [화상] 1 부여 (턴 당 3회)'는 [존명] 때 홍원 군주 홍루가 얻는 효과인데 싱클레어 자신의 "
        "효과로 읽혔다. TEXT 로 뺀다")
BLOOD, BURN, BURST = "혈염 [血炎]", "Combustion", "Burst"
S2, S3 = 1101402, 1101403
EXTRA = {(S2, 2): 0.1, (S3, 2): 0.1, (S3, 3): 0.2}
HONGRU = "- 스킬로 [파열] 위력 또는 횟수 부여 시, [화상] 1 부여"


def TEXT(ident):
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(l_ for l_ in p["desc_kr"].split("\n") if not l_.startswith(HONGRU))
    return ident


def _pot(cx):
    return cx.tg.get(BURN), cx.tg.get(BURST)


def turn_start(cx):
    lost = 100.0 * (1 - cx.me.hp / cx.hpmax)
    n = min(3, int(lost // 20))
    if n:
        cx.me.add("공격 레벨 증가", n)


def skill_use(cx, skill):
    cx.mem["snap"] = _pot(cx)


def coin_hit(cx, skill, i, head, crit):
    x = 0.0
    if head and (skill["id"], i) in EXTRA:
        x = cx.me.state.get("_hit", 0.0) * EXTRA[(skill["id"], i)]
    b0, r0 = cx.mem.get("snap", (0, 0))
    b1, r1 = _pot(cx)
    if cx.me.get(BLOOD):
        if b1 > b0:
            cx.tg.add(BURN, 1)
        if r1 > r0:
            cx.tg.add(BURST, 1)
    cx.mem["snap"] = _pot(cx)
    return x


def turn_end(cx):
    if cx.me.get(BLOOD):
        cx.me.spend(BLOOD, 1)
    if cx.me.get(BURN):
        cx.me.add(BLOOD, 1, nxt=True)
