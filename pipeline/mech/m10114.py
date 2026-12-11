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
        "[각력【오】] 정의 '공격 시작 전 진동 위력을 수치만큼 메인 타겟에게 부여 (턴 당 최대 6)' 은 skill_use 에서 준다. "
        "[뇌진탕] 정의 '파열 피해를 1.2배로 받음 (소수점 버림)': 대상에게 [뇌진탕]이 있을 때 코인 적중 뒤 터지는 [파열] 피해의 늘어난 몫을 키워드 피해로 더한다 "
        "(진동 폭발 흐트러짐 손상 1.2배는 넣지 않음). 패시브 '필두선봉' '[호령] 부여 시 이번 턴과 다음 턴에 [공격 레벨 증가] 3': "
        "[호령]은 흑풍마각월참 [사용시] 부여라 그 스킬 사용 때 이번 턴·다음 턴 몫을 준다 (공통 규칙은 이 줄을 '상시'로 두어 발동하지 않았다, "
        "TEXT 로 지워 두 번 세지 않게 한다) (2026-12-07 이상 미반영 점검). "
        "도발치, [적진 주파] 3 이상 [파괴 불가 코인], 패시브의 보호막 방어 레벨은 넣지 않음")
BH, SH, LEG = "적진 주파", "보호막", "각력【오】"
CONC, LEG_CAP, LEG_MAX = "뇌진탕", 6, 3
LEG_USE = "[사용시] [각력【오】] 3 얻음"
HORN_LINE = "[호령] 부여 시 이번 턴과 다음 턴에 [공격 레벨 증가] 3 얻음"
XNAME = "흑풍마각월참"
SOURCES = {"me": {BH, SH}}
OWNS = {BH}       # 패시브 '아래의 조건 만족 시 [적진 주파] 1 얻음' 을 파서가 '상시' 획득으로 읽은 이벤트를 뺀다
TURN_CAP, MAX = 3, 5
HASTE = True      # 공통 규칙이 [각력【오】] 의 '다음 턴에 신속 2' 를 읽게 되면 False (두 번 세지 않게)


# 2026-12-11 Gemini v6 대조 (이상): (1) 패시브 '구마지심'의 "전투 인원에 가주 후보 이스마엘이 있다면, 아래 효과 적용" 아래 줄은
# 이스마엘이 같이 있을 때의 효과인데 공통 규칙이 "- 턴 시작 시 가주 후보 이스마엘에게 [공격 위력 증가] 1 부여"를 대상(적) 부여로 읽어
# 매 턴 적에게 [공격 위력 증가]를 줬다. 특정 팀원 몫이라 머리 줄과 그 아래 '-' 줄을 지운다 (다른 인격 머리 줄 OTHER_HDR 과 같은 처리).
# (2) S2 "[적중시] 대상에게 주살이 없으면, [뇌진탕] 1 부여": '주살'은 정의 없는 이름이라 조건을 못 읽어 절반이었다. 보스에게 주살을 거는 길이
# 시뮬에 없어 늘 '없음'으로 보고 조건을 뗀다.
MATE_HDR = "전투 인원에 가주 후보 이스마엘이 있다면"
NO_JUSAL = ("대상에게 주살이 없으면, [뇌진탕] 1 부여", "[뇌진탕] 1 부여")


def _drop_block(desc, head):
    out, skip = [], False
    for x in desc.split("\n"):
        if head in x:
            skip = True
            continue
        if skip and x.lstrip().startswith("-"):
            continue
        skip = False
        out.append(x)
    return "\n".join(out)


def TEXT(ident):
    for p in ident.get("passives", []):
        if HORN_LINE in p.get("desc_kr", ""):   # 패시브 '필두선봉' 전체 (괄호 줄 포함)를 스크립트가 맡는다
            p["desc_kr"] = ""
        if MATE_HDR in p.get("desc_kr", ""):
            p["desc_kr"] = _drop_block(p["desc_kr"], MATE_HDR)
    for s in ident.get("skills", []):
        for c in s.get("coins", []):
            c["desc_kr"] = [x.replace(*NO_JUSAL) for x in c.get("desc_kr", [])]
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
    cx.mem["legv"] = 0    # 이번 턴 [각력【오】]로 준 [진동] 위력 (턴 당 최대 6)


def turn_start(cx):
    cx.mem["got"] = 0
    cx.mem["legv"] = 0
    n = cx.me.get(BH)
    if n:
        cx.me.add(SH, 10 * n)   # 정의: 턴 시작 시 해당 턴 동안 보호막 (수치 x 10). 보호막은 한 턴짜리라 턴 끝에 사라진다


def _leg(cx, skill):
    """[각력【오】] 정의: 공격 시작 전 진동 위력을 수치만큼 메인 타겟에게 부여 (턴 당 최대 6).
    '공격 시작 전'은 [사용시] 뒤라 이번 스킬의 '[사용시] [각력【오】] 3 얻음' 몫도 들어간다 (최댓값 3)."""
    lv = LEG_MAX if LEG_USE in (skill.get("desc_kr") or "") else cx.me.get(LEG)
    v = min(lv, LEG_CAP - cx.mem["legv"])
    if v > 0:
        cx.tg.add("Vibration", v, 0)
        cx.mem["legv"] += v


def skill_use(cx, skill):
    u = cx.me
    _leg(cx, skill)
    cx.mem["vib"] = cx.tg.get("Vibration")
    if _x(skill):
        u.spend(BH)   # [사용전] 전부 소모하여 변환 (변환 판정은 공통 규칙이 했다)
        # [사용시] 아군에게 [호령] 부여 -> 패시브 '필두선봉': 이번 턴과 다음 턴에 [공격 레벨 증가] 3
        u.add("공격 레벨 증가", 3)
        u.add("공격 레벨 증가", 3, nxt=True)
        return
    if u.state.get("속도", 0) - cx.tg.state.get("속도", 0) >= 2:
        _gain(cx)
    if u.get(BH) >= MAX:
        u.add("공격 위력 증가", 2)   # 정의: 최댓값일 시 최종 위력 +2 (공격 위력 증가는 한 턴짜리라 턴 끝에 사라진다)


def coin_hit(cx, skill, i, head, crit):
    b = cx.tg.get("Burst")
    if b and cx.tg.get(CONC):   # 이 뒤에 터지는 [파열] 피해가 1.2배 (소수점 버림): 늘어난 몫
        cx.kw += int(b * 1.2) - b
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
