"""흑수 - 유 필두 히스클리프: [혈투본능] 쌓기 -> 20 이면 '혈천하계무난도', [혈염] 부여 위력 +1, 잃은 체력 비례 공격 레벨."""
NOTE = ("패시브 '맞부딪치는 혈투' 의 '아래의 조건 만족 시 [혈투본능] 얻음 (턴당 최대 10)' 아래 줄을 공통 규칙이 읽지 못해(상시 머리 줄) "
        "[혈투본능]이 0 이었고 S3 '[사용전] [혈투본능]이 20이면 혈천하계무난도' 변환이 절반 무작위였다. 스크립트가 원문 조건대로 준다: "
        "합 시작 시 3 (시뮬은 합 가능 스킬이면 늘 합을 한다), 기본 공격 스킬 코인 적중마다 1, 턴 종료에 자신에게 [화상]이 있으면([화상] 피해) 1, "
        "각각 자신의 체력이 50% 미만이면 1 더. 턴당 10 까지. 가정: '적중시'는 코인 적중마다, 혈천하계무난도(S3 가 바뀐 것)도 기본 스킬. "
        "정의 '수치 10당 턴 종료 시 다음 턴에 신속 1': 턴 종료에 다음 턴 [신속] (수치당 피해량 +0.75% 는 공통 정의 해석이 이미 넣는다). "
        "같은 패시브 첫 줄 '전투 시작시 자신의 잃은 체력 20%당 공격 레벨 증가, 방어 레벨 증가 1 얻음 (최대 3)': 턴 시작에 [공격 레벨 증가] (방어 레벨은 모형 밖). "
        "[혈염 [血炎]] 정의 '자신의 기본 스킬로 적에게 부여하는 화상, 파열 위력 +1': [혈염]이 있으면 기본 스킬 코인 적중의 데이터 부여([화상]·[파열] 위력)마다 대상에 1 더 "
        "(합 시작 부여는 엔진의 데이터 부여 시점 몫이라 여기서 늘리지 않는다). [혈염]으로 흐트러뜨렸을 때 정신력 회복, 적 처치 [혈투본능] 5, 대기 해제 등장은 모형 밖")
INST = "혈투본능"
BLOOD = "혈염 [血炎]"
BASE = (1071401, 1071402, 1071403, 1071405)
SOURCES = {"me": {INST}}
OWNS = {INST}
TURN_CAP = 10
# 스크립트가 맡는 패시브 줄 (turn_start 의 [공격 레벨 증가]): 공통 규칙이 괄호 없는 상태 이름을 읽게 되어도 두 번 주지 않게 지운다 (2026-12-11)
PLINE = "전투 시작시 자신의 잃은 체력 20%당 공격 레벨 증가, 방어 레벨 증가 1 얻음 (최대 3)"


def TEXT(ident):
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if l.strip() != PLINE)
    return ident
AMP_KW = ("Combustion", "Burst")


def _low(cx):
    return cx.me.hp < 0.5 * cx.hpmax


def _gain(cx, n):
    n = min(n, TURN_CAP - cx.mem.get("got", 0))
    if n > 0:
        cx.me.add(INST, n)
        cx.mem["got"] = cx.mem.get("got", 0) + n


def turn_start(cx):
    cx.mem["got"] = 0
    lost = 1 - cx.me.hp / cx.hpmax if cx.hpmax else 0
    lv = min(3, int(lost * 100 // 20))
    if lv > 0:
        cx.me.add("공격 레벨 증가", lv)


def skill_use(cx, skill):
    if skill["id"] in BASE and skill.get("can_clash"):
        _gain(cx, 3 + (1 if _low(cx) else 0))


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] not in BASE:
        return
    _gain(cx, 1 + (1 if _low(cx) else 0))
    if cx.me.get(BLOOD):
        for b in skill.get("buffs") or ():
            if b["when"] != f"coin{i + 1}" or b["keyword"] not in AMP_KW or b["side"] not in ("enemy", "other") or b["potency"] <= 0:
                continue
            sc = b["script"]
            if ("Head" in sc and not head) or ("Tail" in sc and head) or "Damage" in sc:
                continue
            cx.tg.add(b["keyword"], 1)


def turn_end(cx):
    if cx.me.get("Combustion"):
        _gain(cx, 1 + (1 if _low(cx) else 0))
    n = cx.me.get(INST) // 10
    if n:
        cx.me.add("신속", n, nxt=True)
