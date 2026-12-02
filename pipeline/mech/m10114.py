"""흑수 - 오 필두 이상: [적진 주파] (패시브 '흑풍마각')와 그 정의의 보호막, '흑풍마각월참' 변환."""
NOTE = ("패시브 '흑풍마각': 아래 조건마다 [적진 주파] 1 (턴당 최대 3, 최댓값 5, '흑풍마각월참'으로는 못 얻음). "
        "공격 시작 시 자신 속도가 대상보다 2 이상 높으면 (skill_use: 이번 스킬 판정에 들어감), "
        "자신의 스킬 [진동 폭발] 2회마다 (코인 적중, 대상에게 [진동]이 있을 때만 발동으로 셈, 횟수는 턴을 넘겨 이어 셈), "
        "[각력【오】]를 가진 채 합 승리 (공격 종료: 다음 스킬부터 판정에 들어감). "
        "[적진 주파] 정의: 턴 시작 시 그 턴 동안 [보호막] (수치 x 10), 최댓값(5)이면 최종 위력 +2 (한 턴짜리 [공격 위력 증가] 2 로 넣음). "
        "TEXT: 스킬 3 '[사용전] [적진 주파]가 5면, 전부 소모하여 ‘흑풍마각월참’으로 발동' 을 데이터 이름 ‘흑풍마각월참 [黑風馬脚月斬]’ 으로 고쳐 "
        "공통 변환 규칙이 읽게 하고, 전부 소모는 스크립트가 변환된 스킬 사용 시 한다. "
        "가정: 보호막은 자신의 공격 때까지 깎이지 않음 (합에서 이기면 적 코인이 다 깨지고, 먼저 오는 다른 적 일방 공격은 없다고 봄). "
        "가정: '흑풍마각월참'의 [진동 폭발]은 2회 셈에도 넣지 않음. "
        "가정(HASTE): [각력【오】] 정의 '턴 종료 시 다음 턴에 신속 2' 를 공통 규칙이 못 읽어 스크립트가 넣는다 (턴 종료 1 감소 전 보유 기준). "
        "[각력【오】]의 '공격 시작 전 진동 부여'·도발치, [적진 주파] 3 이상 [파괴 불가 코인], 패시브의 보호막 방어 레벨은 넣지 않음")
BH, SH, LEG = "적진 주파", "보호막", "각력【오】"
XNAME = "흑풍마각월참"
SOURCES = {"me": {BH, SH}}
OWNS = {BH}       # 패시브 '아래의 조건 만족 시 [적진 주파] 1 얻음' 을 파서가 '상시' 획득으로 읽은 이벤트를 뺀다
TURN_CAP, MAX = 3, 5
HASTE = True      # 공통 규칙이 [각력【오】] 의 '다음 턴에 신속 2' 를 읽게 되면 False (두 번 세지 않게)


def TEXT(ident):
    full = next((s["name_kr"] for s in ident.get("extra_skills", []) if s["name_kr"].startswith(XNAME)), None)
    if not full:
        return ident
    for s in ident["skills"]:
        s["desc_kr"] = s["desc_kr"].replace(f"5면, 전부 소모하여 ‘{XNAME}’으로 발동됨", f"5면, ‘{full}’으로 발동됨")
    return ident


def _x(skill):
    return skill.get("name_kr", "").startswith(XNAME)


def _gain(cx, n=1):
    u = cx.me
    n = min(n, TURN_CAP - cx.mem["got"], MAX - u.get(BH))
    if n > 0:
        u.add(BH, n)
        cx.mem["got"] += n


def setup(cx):
    cx.mem["vx"] = 0      # 자신의 스킬 [진동 폭발] 누적 발동 수 (2회마다 [적진 주파] 1)
    cx.mem["got"] = 0


def turn_start(cx):
    cx.mem["got"] = 0
    n = cx.me.get(BH)
    if n:
        cx.me.add(SH, 10 * n)   # 정의: 턴 시작 시 해당 턴 동안 보호막 (수치 x 10). 보호막은 한 턴짜리라 턴 끝에 사라진다


def skill_use(cx, skill):
    u = cx.me
    cx.mem["vib"] = cx.tg.get("Vibration")
    if _x(skill):
        u.spend(BH)   # [사용전] 전부 소모하여 변환 (변환 판정은 공통 규칙이 했다)
        return
    if u.state.get("속도", 0) - cx.tg.state.get("속도", 0) >= 2:
        _gain(cx)
    if u.get(BH) >= MAX:
        u.add("공격 위력 증가", 2)   # 정의: 최댓값일 시 최종 위력 +2 (공격 위력 증가는 한 턴짜리라 턴 끝에 사라진다)


def coin_hit(cx, skill, i, head, crit):
    vib0, cx.mem["vib"] = cx.mem.get("vib", 0), cx.tg.get("Vibration")
    if _x(skill):
        return
    n = sum(x.count("[진동 폭발]") for x in skill["coins"][i].get("desc_kr", ()))
    if n and vib0:   # 대상에게 [진동]이 있어야 폭발이 일어난다 (적중 이벤트 전 값)
        cx.mem["vx"] += n
        while cx.mem["vx"] >= 2:
            cx.mem["vx"] -= 2
            _gain(cx)


def attack_end(cx, skill):
    if cx.won and not _x(skill) and cx.me.get(LEG):
        _gain(cx)


def turn_end(cx):
    if HASTE and cx.me.get(LEG):   # 정의: 턴 종료 시 다음 턴에 신속 2 (1 감소는 이 뒤에 공통 규칙이 한다)
        cx.me.add("신속", 2, nxt=True)
