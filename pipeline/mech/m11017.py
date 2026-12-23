"""쐐기 사무소 해결사 싱클레어: [전장 파악] 정의 효과, 파우스트용 패시브 분리, [진동 - 붕괴] 방어 레벨 감소 (2026-12-07 인격별 점검)."""
NOTE = ("패시브 '새벽에 등을 맞대고'는 아군 새벽 사무소 해결사 파우스트의 '정오의 해체' 2코인이 얻는 효과인데, 머리 줄의 '아군'이 '·' 줄까지 "
        "내려가지 않아 싱클레어 자신의 코인 적중마다 화상 2·횟수 2, 진동 2 를 주고 있었다 (시뮬 키워드 피해 과대). TEXT 로 그 패시브를 뺀다. "
        "[전장 파악] 정의에서 공통 규칙이 읽는 것은 '3 ~ : 코인 위력 +1'뿐이라 나머지를 넣는다: "
        "'2 ~'·'4 ~' 스킬 사용 시 피해량 +(30/코인 수)% (소수점 버림)와 '5 ~' 공격 대상 관통 내성 +0.1 (피해 공식에서 더하는 항이라 피해량 +10% 로 둠)은 "
        "기본 공격 스킬 S1~S3 설명문에 '자신의 [전장 파악]이 N 이상이면, 피해량 +X%' 줄로 더한다. 원문은 '스킬 사용 직전의 수치로 판정'인데 "
        "공통 규칙은 [사용시] 효과 뒤 값으로 판정해 S1·S3 ([사용시] [전장 파악] 1 얻음)은 첫 몇 턴에 한 단계 빨리 켜진다 (최댓값 5 에 닿은 뒤로는 같다). "
        "'수치가 증가할 때 호흡 횟수 1 증가'와 '턴 종료 시 수치만큼 호흡 횟수 증가'는 훅으로 [호흡] 횟수를 더한다. "
        "[진동 - 붕괴] '대상의 진동 위력 4 당 방어 레벨 1 감소'는 스킬을 쓸 때 대상의 진동 위력으로 그 스킬 동안만 대상 [방어 레벨 감소]로 둔다. "
        "크리티컬 피해량 (패시브 '도시의 사냥꾼')은 시뮬이 크리티컬 배율을 고정해 범위 밖")
FP, BR, VIB, COLL = "전장 파악", "Breath", "Vibration", "진동 - 붕괴"
DROP_PASSIVE = "새벽에 등을 맞대고"
BASE = (1101701, 1101702, 1101703)


def TEXT(ident):
    ident["passives"] = [p for p in ident["passives"] if p.get("name_kr") != DROP_PASSIVE]
    for s_ in ident["skills"]:
        if s_["id"] not in BASE or not s_["coins"]:
            continue
        x = 30 // len(s_["coins"])
        s_["desc_kr"] = "\n".join([s_["desc_kr"],
                                   f"자신의 [{FP}]이 2 이상이면, 피해량 +{x}%",
                                   f"자신의 [{FP}]이 4 이상이면, 피해량 +{x}%",
                                   f"자신의 [{FP}]이 5 이상이면, 피해량 +10%"])
    return ident


def setup(cx):
    cx.mem["fp"] = 0
    cx.mem["dl"] = 0


def _grew(cx):
    # [전장 파악]이 늘어난 만큼 (한 번에 1씩 얻는다) [호흡] 횟수 +1
    v = cx.me.get(FP)
    d = v - cx.mem["fp"]
    if d > 0:
        cx.me.add(BR, 0, d)
    cx.mem["fp"] = v


def skill_use(cx, skill):
    _grew(cx)   # 턴 시작 패시브의 [전장 파악] 1
    if cx.tg.st.get(COLL):
        n = cx.tg.get(VIB) // 4
        if n:
            cx.tg.add("방어 레벨 감소", n)
            cx.mem["dl"] = cx.own_def = n


def attack_end(cx, skill):
    _grew(cx)   # [사용시] [전장 파악] 1
    if cx.mem["dl"]:
        cx.tg.spend("방어 레벨 감소", cx.mem["dl"])
        cx.mem["dl"] = cx.own_def = 0


def turn_end(cx):
    _grew(cx)
    if cx.mem["dl"]:   # 합에서 져 공격 종료가 없었던 턴
        cx.tg.spend("방어 레벨 감소", cx.mem["dl"])
        cx.mem["dl"] = 0
    v = cx.me.get(FP)
    if v:
        cx.me.add(BR, 0, v)
