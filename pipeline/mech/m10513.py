"""라만차랜드 왕자 뫼르소: 패시브 '왕자였던 자가 해야하는 일'의 머리 조건, [연기 집중]·[경혈 갑주] 감소, [라만차 퍼레이드]."""
NOTE = ("2026-12-07 뫼르소 점검에서 고친 것. "
        "(1) 패시브 '왕자였던 자가 해야하는 일': 머리 줄 '턴 시작 시 [경혈 갑주]가 최대(5)인 라만차랜드 소속 인격에게 아래 효과 적용'을 공통 규칙이 버려 "
        "아래 두 줄이 조건 없이 매 턴 돌았다 ([연기 집중] 1 상시 획득, '흐트러짐 상태일 때 [경혈 갑주] 전부 소모'가 매 턴 소모 -> 오베르튜레 변환 0%). "
        "TEXT 로 두 줄을 빼고 스크립트가 낸다: 턴 시작 시 [경혈 갑주] 5 이면 [연기 집중] 1, 그때 피해로 흐트러져 있으면 흐트러짐 해제하고 [경혈 갑주] 전부 소모 (전투당 1회). "
        "(2) 정의: [경혈 갑주] '공격 종료 시 체력 피해를 입혔으면 1 감소 (턴당 1회)', [연기 집중] '스킬 3 공격 종료 시 또는 턴 시작 시 [경혈 갑주]가 없으면 1 감소' "
        "(조건이 붙은 정의문이라 공통 규칙이 읽지 않음). 색욕 공명이면 [경혈 갑주]가 줄지 않는 단서는 넣지 않음. "
        "(3) 스킬 1·2 '부여한 아군이 라만차랜드 소속이면 [경혈 갑주] 1 추가 부여': 자신은 늘 받는 쪽이라 [혈찬]을 소모했으면 자신에게 1 더. "
        "(4) 패시브 '피를 두르고…': 전투 시작 시 [경혈 갑주] 3~ 공격 레벨 증가 2, 방어 레벨 증가 2, 4~ 다음 턴에 신속 2; "
        "전투 시작 시 [연기 집중]이 있으면 공격 적중 시 [라만차 퍼레이드] 1 부여 (턴당 2회). "
        "(5) [라만차 퍼레이드] 정의: 공격자가 라만차랜드 소속이면 받는 피해량 +20% -> 코인 적중 전 대상에게 있으면 그 코인 피해 +20%. "
        "'적중 혹은 피격한 스킬 종료 후 1 감소': 자신의 공격 종료, 이번 턴 먼저 친 팀원(대상이 이번 턴 피격), 턴 끝까지 뒤에 친 팀원·보스 자신의 공격으로 "
        "각각 1 감소 (가정: 팀원이 보스를 치고 보스가 공격하는 것을 스킬 하나씩으로 셈). "
        "넣지 않은 것: 아군에게 주는 [경혈 갑주]·퍼레이드 이득(팀 몫), 흡혈 회복, '[혈찬]을 소모하지 못했으면 [출혈] 10' (팀 [혈찬] 수입이 늘 넉넉함)")
GA, SM, PA, HC = "경혈 갑주", "연기 집중", "라만차 퍼레이드", "혈찬"
GA_MAX = 5
S1, S2, S3, OV = 1051301, 1051302, 1051303, 1051305
SOURCES = {"me": {SM}, "tg": {PA}}
_DROP = ("· [연기 집중] 1 얻음", "· 피해로 인한 흐트러짐 상태일 때")


def TEXT(ident):
    for p in ident.get("passives", []):
        if "왕자였던 자가" in p.get("name_kr", ""):
            p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if not l.strip().startswith(_DROP))
    return ident


def _dec(u, k, n=1):
    v = u.st.get(k)
    if v:
        v[0] -= n
        if v[0] <= 0:
            u.st.pop(k, None)


def setup(cx):
    cx.mem["unstg"] = False


def turn_start(cx):
    u, t = cx.me, cx.tg
    if u.get(GA) >= GA_MAX:   # 패시브 '왕자였던 자가 해야하는 일'
        u.add(SM, 1)
        if u.stg and not cx.mem["unstg"]:
            u.stg, u.stg_until = 0, -1
            u.spend(GA)
            cx.mem["unstg"] = True
    if not u.get(GA):   # [연기 집중] 정의: 턴 시작 시 [경혈 갑주]가 없으면 1 감소
        _dec(u, SM)
    ga = u.get(GA)   # 패시브 '피를 두르고…' (전투 시작 시)
    if ga >= 3:
        u.add("공격 레벨 증가", 2)
        u.add("방어 레벨 증가", 2)
    if ga >= 4:
        u.add("신속", 2, nxt=True)
    cx.mem["smoke"] = bool(u.get(SM))
    cx.mem["pg"] = 0
    if t.state.get("이번 턴 피격"):   # 나보다 먼저 친 팀원의 스킬이 끝나며 1 감소
        _dec(t, PA)


def skill_use(cx, skill):
    cx.mem["sid"] = skill["id"]
    cx.mem["hc"] = cx.me.get(HC)
    cx.mem["pv"] = cx.tg.get(PA)
    cx.mem["hit"] = False


def coin_hit(cx, skill, i, head, crit):
    t = cx.tg
    bonus = 0.2 * cx.me.state.get("_hit", 0.0) if cx.mem.get("pv") else 0.0   # 이 코인 적중 전에 [라만차 퍼레이드]가 있었다
    cx.mem["hit"] = True
    if cx.mem.get("smoke") and cx.mem["pg"] < 2:
        t.add(PA, 1)
        cx.mem["pg"] += 1
    cx.mem["pv"] = t.get(PA)
    return bonus


def attack_end(cx, skill):
    u = cx.me
    if cx.mem.get("hit"):
        _dec(u, GA)   # [경혈 갑주] 정의: 공격 종료 시 체력 피해를 입혔으면 1 감소
        _dec(cx.tg, PA)   # 적중한 스킬 종료 후 1 감소
    if skill["id"] in (S3, OV):
        _dec(u, SM)   # [연기 집중] 정의: 스킬 3 공격 종료 시 1 감소


def turn_end(cx):
    u, t = cx.me, cx.tg
    if cx.mem.get("sid") in (S1, S2) and u.get(HC) < cx.mem.get("hc", 0) and u.get(GA) < GA_MAX:
        u.add(GA, 1)   # 스킬 1·2: 부여한 아군(자신)이 라만차랜드 소속이면 1 추가
    cx.mem["sid"] = None
    _dec(t, PA)   # 뒤에 친 팀원의 스킬
    if not t.state.get("흐트러짐"):
        _dec(t, PA)   # 보스 자신의 공격 스킬
