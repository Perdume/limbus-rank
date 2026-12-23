"""흑수 - 묘 필두 파우스트: [천구성도] (패시브 '흑수화[묘] / 묘 필두'의 주살 효과 발동·[원호 방어] 발동) -> S2 '(속도 차이 x [천구성도])%'."""
import json
import os
import random

import team as TM
from .extra_hit import hit

NOTE = ("패시브 '흑수화[묘] / 묘 필두': 아군이 주살 효과를 발동시킬 때마다 [천구성도] 1 (턴당 최대 5회), 자신이 발동시켰으면 1 더, "
        "[원호 방어] 발동 시 5. [천구성도] 정의: 최대 20, 10 이상이면 턴 종료 시 다음 턴에 [신속] 1. "
        "'주살 효과 발동' = 대상의 주살 표식이 자기 정의 조건으로 수치가 줄어드는 일 (스킬의 '[주살【독】] N 소모·감소'는 발동이 아니라 수치만 줄인다, 가정). "
        "표식 정의: [주살【신속】] 기본값 3, 속도 10 이상인 공격자의 공격 스킬 적중으로 파열이 발동될 때 1 감소. "
        "[주살【파】] 기본값 3, 다른 주살이 있는 상태에서 파열이 발동될 때 1 감소 (다음 턴 [속박]이 3 이상이면 2 감소) "
        "('자신에게 주살이 있는 상태에서'를 주살【파】 말고 다른 주살로 읽음, 가정). [주살【독】] 기본값 5, 크리티컬 적중으로 파열이 발동될 때 1 감소. "
        "셋 다 '갱신되지 않음' (있으면 다시 부여해도 그대로), 0 이 되면 사라진다. 적중의 파열 발동이 그 적중의 [적중시] 부여보다 먼저 (가정). "
        "시뮬 장부: 자기 S3·운해현현이 데이터 부여로 대상에 더한 표식을 갱신 불가로 바로잡고, 자기 코인 적중(파열이 있을 때)마다 위 조건으로 줄인다. "
        "가정: 흑수 소속 덱, 팀원 5명은 흑수 인격을 가진 다른 수감자 8명(오 이상·미 돈키호테·묘 료슈·유 필두 히스클리프·유 싱클레어·묘 오티스·사 그레고르·사 로쟈) "
        "중 시행마다 무작위 5명 (m10613 과 같은 5명). 팀원마다 덱 3/2/1 에서 손패 2장 중 등급 높은 스킬, 속도는 인격 범위 + [신속] "
        "(묘: S3 [각력【묘】] 3 -> 3턴 동안 [신속] 5, 료슈 S2 다음 턴 2, 오티스 S2 1코인 적중 1. 오 이상: S2 다음 턴 2, S3 [각력【오】] 3 -> 3턴 동안 2). "
        "팀원은 속도가 자신보다 빠르면 자신의 공격 전에(턴 시작), 아니면 뒤에(턴 종료) 행동한다. 팀원 스킬이 맞을 확률 0.88 (흑수 8명 v43 sim_clash 평균), "
        "맞으면 코인 수만큼 적중, 적중마다 대상에 파열이 있으면 파열 발동. 크리티컬 확률: 사 0.4 (config crit_rate_poise), 나머지 0.15 (crit_rate_other). "
        "표식 부여: 묘 S3 1코인 [주살【신속】] (속도 10 이상이면 마지막 코인 재사용 적중에도), 사 S2 3코인 [주살【독】], 그레고르 S3 [주살【독】] 2 소모(크리티컬 5) 뒤 부여, "
        "로쟈 S3 3코인 크리티컬에 1 감소·재사용(최대 2). 다른 재사용·팀원 피해는 넣지 않는다. "
        "[원호 방어]: S3 [전투 시작시] 1 (운해현현으로 바뀐 턴에도, 슬롯의 S3 효과라 변환 전에 얻음). 가정: 그 턴에 아군이 일방 공격을 받을 확률 0.5, "
        "발동은 자신의 공격 뒤 (자신이 보스보다 대체로 빠름). 발동하면 [천구성도] 5, 그 뒤 10 이상이면 원호 전용 스킬이 운해현현(반격)으로 바뀌어 "
        "맞으면(0.88) [주살【파】]·[주살【신속】] 부여와 [공격 종료시] 10 소모 (시뮬의 공격 종료 관례대로 합 승리 때만). "
        "패시브 발동 조건(탐식 보유 5)은 시뮬의 다른 패시브 규칙처럼 충족으로 본다. "
        "(2026-12-07 파우스트 점검) 표식 부수 효과: [주살【신속】] 대상 파열 횟수 +1, [주살【파】] 다음 턴 [속박] 1, [주살【독】] 공격·방어 레벨 감소 1 (반반, 턴당 3회), "
        "0 이 될 때 (파열 위력)만큼 탐식 피해 (자신의 적중이 터뜨린 것만 이 인격 피해로, 자신이 건 표식을 팀원이 터뜨린 것은 팀 기여 cx.sup 으로 2026-12-23). S3 3코인 '[재사용 적중시] [주살【신속】]'은 재사용 적중만 (데이터 IfRerolled 절반 대신). "
        "(2026-12-21 63위 점검, 사용자 결정 카드 '턴당 0.25로 넣기') 원호 운해현현은 한 번 더 하는 행동이라 피해도 낸다 (Prydwen 'use two skills at once'): "
        "extra_hit.hit 로 기본 5 + 코인 4x3, 코인 위력 +(속도 차이 2당 1, 최대 2) +(대상 [파열] 10당 1, 최대 2), 피해량 +(속도 차이 x 대상 [파열] 위력)% (최대 50%) "
        "+ 패시브 속도 차이 1당 2% (최대 10%), 3코인 속도 10 이상이면 +30% 와 1회 재사용, [사용시] 속도 10 이상이면 [호흡] 20·횟수 4 까지, [각력【묘】] 3, "
        "[합 승리시] 대상 [파열] 횟수 2, 코인 줄 부여(1코인 횟수 1·주살 둘, 2코인 [파열] 1, 3코인 [파열] 3, 재사용 적중 주살 둘), 적중마다 주살 발동. "
        "흐트러진 보스 배율과 기프트는 넣지 않음 (extra_hit 의 근사). 초속호위(천구성도 10 미만)는 가드라 피해 없음. "
        "넣지 않은 것: 패시브 '천구성'의 [붕괴 표식], 초속호위의 [보호], 수비 '존명.'의 [원호 방어] (시뮬은 수비 스킬을 쓰지 않는다; 계산식 cover_dmg 는 반격 몫 가정으로 셈)")
Z, COVER, HASTE, BIND = "천구성도", "원호 방어", "신속", "속박"
SPD, PA, DOK = "주살【신속】", "주살【파】", "주살【독】"
BASE = {SPD: 3, PA: 3, DOK: 5}   # 정의 기본값
SOURCES = {"me": {Z}, "tg": {SPD, PA, DOK}}
OWNS = {Z}   # 패시브 '[원호 방어] 효과 발동시 [천구성도] 5' 를 스크립트가 낸다 (설명문 '상시' 이벤트는 빼서 두 번 주지 않게)
S3ID = 1021203
UNHAE = 1021205   # S3 의 [사용전] 변환 '흑수 묘 오의 - 운해현현'
CAP_TURN = 5      # 주살 효과 발동으로 얻는 횟수 (턴당)
P_COVER = 0.5     # [원호 방어]를 가진 턴에 아군이 일방 공격을 받을 확률 (가정)
P_LAND = 0.88     # 팀원 스킬·원호 운해현현이 맞을 확률 (가정: 흑수 8명 v43 sim_clash 평균)
MATES = 5
# 흑수 인격을 가진 다른 수감자 8명: id -> (종류, 속도 최소, 최대, S1·S2·S3 코인 수). 덱 수는 모두 3/2/1
TEAM = {
    10114: ("오", 4, 7, (2, 2, 3)),     # 흑수 - 오 필두 이상
    10313: ("미", 4, 7, (2, 3, 4)),     # 흑수 - 미 돈키호테
    10411: ("묘L", 4, 7, (2, 2, 3)),    # 흑수 - 묘 료슈
    10714: ("유", 4, 7, (3, 3, 4)),     # 흑수 - 유 필두 히스클리프
    11014: ("유", 4, 6, (3, 3, 4)),     # 흑수 - 유 싱클레어
    11112: ("묘O", 4, 7, (2, 2, 3)),    # 흑수 - 묘 오티스
    11212: ("사G", 3, 7, (2, 3, 1)),    # 흑수 - 사 그레고르
    10912: ("사R", 3, 7, (2, 3, 3)),    # 흑수 - 사 로쟈
}


def _crit_rates():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            a = json.load(f)["assumptions"]
        return float(a.get("crit_rate_poise", 0.4)), float(a.get("crit_rate_other", 0.15))
    except (OSError, ValueError, KeyError):
        return 0.4, 0.15


CRIT_POISE, CRIT_OTHER = _crit_rates()


def _set(cx, k, v):
    if v > 0:
        cx.tg.st[k] = [v, 1]
    else:
        cx.tg.st.pop(k, None)
    cx.mem["seen"][k] = max(0, v)


def _give(cx, k, mine=False):
    if not cx.tg.get(k):   # 갱신되지 않음: 있으면 그대로
        _set(cx, k, BASE[k])
        cx.mem["mine"][k] = mine   # 이 인격이 건 표식인가


def _count(cx, me_):
    if cx.mem["n"] < CAP_TURN:
        cx.mem["n"] += 1
        cx.me.add(Z, 2 if me_ else 1)   # 최댓값 20 은 장부가 자른다


def _burst(cx, spd, crit, me_):
    """적중 하나의 파열 발동: 조건이 맞는 주살 표식마다 수치 감소 = 주살 효과 발동 1회.
    표식의 부수 효과 (2026-12-07 파우스트 점검): 【신속】 대상 파열 횟수 +1, 【파】 다음 턴 [속박] 1 (다음 턴 속박이 3 이상이면 대신 2 감소),
    【독】 감소할 때 공격 레벨 감소 1 또는 방어 레벨 감소 1 (턴당 3회, 반반 가정), 0 이 되면 (파열 위력)만큼 탐식 피해 (자신의 적중이 터뜨린 것만 자신의 피해로)."""
    if cx.tg.get("Burst") <= 0:
        return
    have = {k: cx.tg.get(k) for k in (SPD, PA, DOK)}
    for k, ok in ((SPD, spd >= 10), (DOK, crit), (PA, have[SPD] or have[DOK])):
        if have[k] and ok:
            nb = cx.tg.next.get(BIND)
            two = k == PA and nb and nb[0] >= 3
            left = have[k] - (2 if two else 1)
            _set(cx, k, left)
            _count(cx, me_)
            own = me_ or cx.mem["mine"][k]   # 팀원이 건 표식을 팀원이 터뜨린 몫은 팀 기여로 세지 않는다
            if k == SPD:
                given, cx.tg.given = cx.tg.given, cx.tg.given if own else None
                cx.tg.add("Burst", 0, 1)
                cx.tg.given = given
            elif k == PA and not two:
                cx.tg.add(BIND, 1, nxt=True)
            elif k == DOK and cx.mem.get("dok", 0) < 3:
                cx.mem["dok"] = cx.mem.get("dok", 0) + 1
                down = "방어 레벨 감소" if cx.mem["r"].random() < 0.5 else "공격 레벨 감소"
                cx.tg.add(down, 1)
                if down == "방어 레벨 감소" and not own:
                    cx.own_def += 1
            if left <= 0 and me_:
                cx.mem["pop"] = cx.mem.get("pop", 0.0) + cx.tg.get("Burst")
            elif left <= 0 and own:
                cx.sup += cx.tg.get("Burst")


def _hit(cx, m, i, re_):
    r, k, sk = cx.mem["r"], m["k"], m["sk"]
    crit = r.random() < (CRIT_POISE if k[0] == "사" else CRIT_OTHER)
    _burst(cx, m["spd"], crit, False)
    # [적중시] 효과 (파열 발동 뒤)
    if k[0] == "묘" and sk == 3 and ((i == 0 and not re_) or (i == 2 and re_)):
        _give(cx, SPD)
    elif k == "묘O" and sk == 2 and i == 0:
        m["nx"] += 1   # 다음 턴에 [신속] 1
    elif k[0] == "사" and sk == 2 and i == 2 and not re_:
        _give(cx, DOK)
    elif k == "사G" and sk == 3:
        _set(cx, DOK, cx.tg.get(DOK) - (5 if crit else 2))   # 2 소모, 크리티컬이면 3 더
        _give(cx, DOK)
    elif k == "사R" and sk == 3 and i == 2 and crit:
        _set(cx, DOK, cx.tg.get(DOK) - 1)
    return crit


def _act(cx, m):
    r, k, sk = cx.mem["r"], m["k"], m["sk"]
    if sk == 3 and k in ("묘L", "묘O", "오"):
        m["gak"] = 3   # [사용시] [각력【묘】]/[각력【오】] 3
    if sk == 2 and k in ("묘L", "오"):
        m["nx"] += 2   # [사용시] 다음 턴에 [신속] 2
    if r.random() >= P_LAND:
        return
    n = m["coins"][sk - 1]
    for i in range(n):
        crit = _hit(cx, m, i, False)
    if k[0] == "묘" and sk in (1, 3) and m["spd"] >= 10:   # 마지막 코인 재사용 (속도 10 이상, 스킬당 1회)
        _hit(cx, m, n - 1, True)
    if k == "사R" and sk == 3:   # 크리티컬 적중 시 이 코인 재사용 (스킬당 2회)
        for _ in range(2):
            if not crit:
                break
            crit = _hit(cx, m, n - 1, True)


def setup(cx):
    # 팀 판정은 따로 굴린다 (공용 난수를 쓰면 다른 판정이 흔들린다). 씨앗은 공용 난수 상태에서 (소비 없이)
    r = cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))
    cx.mem["seen"], cx.mem["mine"] = {}, {}
    # 2026-12-12: 팀원 후보는 소속 아군 가정 모드로 (pipeline/team.py: 쓸만한 아군 = 종합 A 이상인 흑수 인격만, 혼자 = 없음)
    pool = sorted(i for i in TEAM if TM.keep(i))
    cx.mem["team"] = [{"k": TEAM[i][0], "lo": TEAM[i][1], "hi": TEAM[i][2], "coins": TEAM[i][3],
                       "deck": [], "hand": [], "nx": 0, "gak": 0} for i in r.sample(pool, min(MATES, len(pool)))]


def turn_start(cx):
    r = cx.mem["r"]
    cx.mem["n"] = 0
    cx.mem["dok"] = 0
    my = cx.me.state.get("속도", 0)
    early, late = [], []
    for m in cx.mem["team"]:
        m["spd"], m["nx"] = r.randint(m["lo"], m["hi"]) + m["nx"], 0
        while len(m["hand"]) < 2:
            if not m["deck"]:
                m["deck"] = [1, 1, 1, 2, 2, 3]
                r.shuffle(m["deck"])
            m["hand"].append(m["deck"].pop())
        m["hand"].sort(reverse=True)
        m["sk"] = m["hand"].pop(0)
        (early if m["spd"] > my or (m["spd"] == my and r.random() < 0.5) else late).append(m)
    cx.mem["late"] = sorted(late, key=lambda m: -m["spd"])
    for m in sorted(early, key=lambda m: -m["spd"]):
        _act(cx, m)


def skill_use(cx, skill):
    cx.mem["hits"] = set()
    if skill.get("id") == UNHAE and not cx.me.get(COVER):
        cx.me.add(COVER, 1)   # 슬롯의 S3 '[전투 시작시] [원호 방어] 1' 은 [사용전] 변환보다 먼저


def coin_hit(cx, skill, i, head, crit):
    hs = cx.mem.setdefault("hits", set())
    re_ = i in hs
    hs.add(i)
    seen, new = cx.mem["seen"], []
    for k in (SPD, PA, DOK):
        v, s = cx.tg.get(k), seen.get(k, 0)
        if v > s:   # 이번 적중의 데이터 부여: 파열 발동 뒤로 미루고 갱신 불가로
            new.append(k)
            _set(cx, k, s)
        elif v < s:
            seen[k] = v
    _burst(cx, cx.me.state.get("속도", 0), crit, True)
    for k in new:
        if k == SPD and skill.get("id") == S3ID and i == 2 and not re_:
            continue   # S3 3코인 '[재사용 적중시] [주살【신속】] 부여': 데이터(IfRerolled)가 첫 적중에도 절반으로 주던 것을 재사용 적중만으로
        _give(cx, k, True)
    out, cx.mem["pop"] = cx.mem.get("pop", 0.0), 0.0
    return out


def turn_end(cx):
    r = cx.mem["r"]
    for m in cx.mem.get("late", ()):
        _act(cx, m)
    cx.mem["late"] = []
    out = 0.0
    if cx.me.get(COVER) and r.random() < P_COVER:   # 아군이 일방 공격을 받음: [원호 방어] 1 소모
        cx.me.spend(COVER, 1)
        cx.me.add(Z, 5)
        if cx.me.get(Z) >= 10 and r.random() < P_LAND:   # 원호 전용 스킬 [사용전] -> 운해현현 (합에서 이김), [공격 종료시] 10 소모
            out = _unhae(cx)
            cx.me.spend(Z, 10)
    if cx.me.get(Z) >= 10:
        cx.me.add(HASTE, 1, nxt=True)   # 정의: 10 이상이면 턴 종료 시 다음 턴에 [신속] 1
    for m in cx.mem["team"]:
        if m["gak"]:
            m["nx"] += 5 if m["k"][0] == "묘" else 2
            m["gak"] -= 1
    return out


def _unhae(cx):
    """원호 방어로 나가는 '흑수 묘 오의 - 운해현현' 한 번 (합 승리 뒤 일방 적중과 같게 근사). 돌려주는 값: 직접 피해 (주살 소멸 피해 포함)."""
    me, tg = cx.me, cx.tg
    spd = me.state.get("속도", 0)
    diff = spd - tg.state.get("속도", 0)
    burst = tg.get("Burst")
    cp = (min(2, diff // 2) if diff > 0 else 0) + min(2, burst // 10)   # 속도 차이 2당 코인 위력 +1 (최대 2), 대상 [파열] 10당 (최대 2)
    dmg = (min(50, diff * burst) / 100 if diff > 0 else 0.0) + (min(10, 2 * diff) / 100 if diff > 0 else 0.0)   # 스킬 줄 + 패시브
    if spd >= 10:   # [사용시] [호흡] 20, 횟수 4 까지
        me.add("Breath", 20, max(0, 4 - me.get("Breath", True)))
    me.add("각력【묘】", 3)
    tg.add("Burst", 0, 2)   # [합 승리시] [파열] 횟수 2 증가
    n = 4 if spd >= 10 else 3   # 3코인: 속도 10 이상이면 1회 재사용
    cmul = [0.0, 0.0, 0.3 if spd >= 10 else 0.0, 0.3 if spd >= 10 else 0.0]

    def on_coin(i, head, crit):
        _burst(cx, spd, crit, True)   # 적중의 파열 발동이 그 적중의 부여보다 먼저 (coin_hit 과 같은 가정)
        if i == 0:
            tg.add("Burst", 0, 1)
            _give(cx, PA, True)
            _give(cx, SPD, True)
        elif i == 1:
            tg.add("Burst", 1)
        elif i == 2:
            tg.add("Burst", 3)
        else:   # [재사용 적중시] [주살【파】]·[주살【신속】]
            _give(cx, PA, True)
            _give(cx, SPD, True)
    rnd0, cx.rnd = cx.rnd, cx.mem["r"]   # 코인·크리티컬은 스크립트 난수로 (공용 난수를 쓰면 다른 판정이 흔들린다)
    try:
        d = hit(cx, 5, [4 + cp] * n, dmg=dmg, on_coin=on_coin, coin_dmg=cmul[:n])
    finally:
        cx.rnd = rnd0
    out, cx.mem["pop"] = d + cx.mem.get("pop", 0.0), 0.0
    return out
