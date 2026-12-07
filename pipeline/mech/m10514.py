"""로보토미 E.G.O:: 호넷【변조】 뫼르소: [충성 페로몬] ([포자]가 있는 적이 쓰러질 때 1, 최대 3)."""
NOTE = ("[충성 페로몬]을 얻는 길은 패시브 'E.G.O 변조 / 포자탄'의 '[포자]가 있는 대상 사망 시 [충성 페로몬] 1 얻음' 하나뿐이다 "
        "(정의: 최댓값 3. 정적 데이터 NonvolatileBuff: 턴마다 줄지 않고 자신이 사망·퇴각할 때만 사라짐 -> 전투 내내 쌓인다). "
        "시뮬의 보스는 죽지 않으므로 처치는 가정으로 넣는다: 보스 말고 함께 싸우는 적이 있고, 이번 전투에서 [포자]를 한 번이라도 "
        "부여했으면 턴 종료마다 P_KILL(0.5) 확률로 [포자]를 지닌 적 한 명이 쓰러진다 (가정: 일반 전투의 잡몹 처치와 보스 단독 전투의 평균). "
        "처치가 턴 중간에 일어나도 얻은 수치는 다음 턴 [사용시]부터 쓴다 (가정). "
        "장부에 들어오므로 산탄·분진 작열의 '있으면 합 위력 +1', 분진 작열 4코인 '1당 피해량 +5%', 분진 작열 '3이면 가중치 +1'이 실제로 판정된다. "
        "정의의 턴 종료 효과(1~ 보호 1, 2~ 신속 1, 3 합 위력 증가 1)와 패시브 '포자 확산'(처치 시 [포자] 2배·포자탄 획득)은 맡은 줄 밖이라 넣지 않았다. "
        "2026-12-07 뫼르소 점검에서 추가: (1) [재장전[포자보충]] (정의: 정신력 ((16 - 보유 포자탄 합) / 2) 소모, 포자탄[기본]·[산탄]을 0 으로 하고 최댓값 10·6 만큼 얻음, 소수점 버림) "
        "-> 스킬 2 공격 종료 시 [포자탄[기본]] 1 이하면, 스킬 3 공격 종료 시 늘, 그리고 패시브 '스킬 사용 중 포자탄이 부족하면 … [재장전[포자보충]]' 은 "
        "공격 종료 시 한쪽 포자탄이 0 이면 (남은 코인 취소는 근사로 빼지 않음). 공통 규칙의 '[재장전]' 은 이 이름을 읽지 않았다. "
        "(2) 스킬 3 4코인 '[파괴되지 않고 적중시] 대상의 [포자]가 최댓값(15)이면 ([화상] 위력 x [포자] / 10) 분노 피해 (소수점 버림), [화상] 발동 취급, "
        "[화상] 횟수 1 감소, [포자] 소멸': 공통 규칙은 [화상] 횟수 감소만 조건 없이 냈다 -> TEXT 로 그 줄을 지우고 스크립트가 낸다 (피해는 키워드 피해 몫). "
        "(3) [포자] 정의 '턴 종료 시 수치 5당 [화상] 횟수 1 증가, 다음 턴에 [속박] 1' (대상 쪽 고유 자원 정의라 공통 규칙이 내지 않음). "
        "(4) 스킬 1 '[사용전] [포자탄[기본]]이 최댓값이면 적중 시 [관통 취약] 1 부여' (공통 규칙은 절반) -> 실제 장부로. "
        "(5) 패시브 '포자탄을 소모하는 코인 적중 시 [포자] 2/3 부여'는 스킬 데이터 코인 부여(MeursaultBeeSpore)에 이미 들어 있어 [포자]가 두 번 붙었다 "
        "(코인당 4, 스킬 3 은 첫 턴에 15) -> OWNS 로 패시브 이벤트를 빼고, 데이터에 없는 스킬 3 4코인(산탄 소모)의 [포자] 3 만 스크립트가 붙인다")
P, S, CAP = "충성 페로몬", "포자", 3
LB, SB = "포자탄[기본]", "포자탄[산탄]"
LB_MAX, SB_MAX, S_MAX = 10, 6, 15
S1, S2, S3 = 1051401, 1051402, 1051403
P_KILL = 0.5   # 턴당 [포자]를 지닌 적이 쓰러질 확률 (가정)
SOURCES = {"me": {P}}
OWNS = {S}   # 패시브의 [포자] 부여 이벤트 (데이터 코인 부여와 겹침)
_BURST = "[파괴되지 않고 적중시] 대상의 [포자]가 최댓값이면"


def TEXT(ident):
    for s_ in ident["skills"]:
        for c in s_.get("coins", []):
            c["desc_kr"] = [x for x in c.get("desc_kr", []) if not x.startswith(_BURST)]
        s_["desc_kr"] = "\n".join(l for l in s_["desc_kr"].split("\n") if "[사용전] 자신의 [포자탄[기본]]이 최댓값이면" not in l)
    return ident


def _reload(cx):
    u = cx.me
    have = u.get(LB) + u.get(SB)
    u.sp = max(-45, u.sp - (16 - have) // 2)
    u.st.pop(LB, None)
    u.st.pop(SB, None)
    u.add(LB, LB_MAX)
    u.add(SB, SB_MAX)


def skill_use(cx, skill):
    cx.mem["vuln"] = skill["id"] == S1 and cx.me.get(LB) >= LB_MAX


def attack_end(cx, skill):
    u = cx.me
    if skill["id"] == S3 or (skill["id"] == S2 and u.get(LB) <= 1) or not u.get(LB) or not u.get(SB):
        _reload(cx)


def coin_hit(cx, skill, i, head, crit):
    t = cx.tg
    if cx.mem.get("vuln"):   # 스킬 1: [사용전] 기본 포자탄이 최댓값이었으면 적중 시 [관통 취약] 1 (턴당 1회)
        t.add("관통 취약", 1)
        cx.mem["vuln"] = False
    if skill["id"] == S3 and i == 3 and t.get(S) >= S_MAX:   # 4코인 포자 폭발 (파괴 불가 코인이라 합에서 져도 적중하지만 시뮬은 이긴 공격만 침)
        cx.kw += t.get("Combustion") * t.get(S) // 10
        t.spend("Combustion", 1, count=True)
        t.st.pop(S, None)
    if skill["id"] == S3 and i == 3:   # 산탄 소모 코인: 데이터에 없는 [포자] 3
        t.add(S, 3)
    if t.get(S):   # 포자탄 코인 적중으로 적에게 [포자]가 붙었다
        cx.mem["spore"] = True


def turn_end(cx):
    u, t = cx.me, cx.tg
    n = t.get(S) // 5   # [포자] 정의: 턴 종료 시 수치 5당 [화상] 횟수 1 증가, 다음 턴에 [속박] 1
    if n and t.get("Combustion"):
        t.add("Combustion", 0, n)
    if t.get(S):
        t.add("속박", 1, nxt=True)
    if cx.mem.get("spore") and u.get(P) < CAP and cx.rnd.random() < P_KILL:
        u.add(P, 1)
