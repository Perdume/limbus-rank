"""홍원 방랑무사 료슈: 패시브 '군.가.곁.좋' 아군 적중 뒤 '어이, 물러서라' 일방 공격 (턴 당 1회)."""
from .extra_hit import hit

NOTE = ("패시브 '군.가.곁.좋' '자신을 제외한 아군의 스킬이 적에게 적중하면, 해당 공격 종료시 어이, 물러서라로 일방 공격 (턴 당 1회)': "
        "공통 규칙은 패시브가 부르는 추가 공격을 돌리지 않았다 (계산식 extra_rot 0, 직접 읽은 보정만). "
        "아군 5명이 매 턴 공격해 적중하므로 매 턴 한 번, 턴 끝에 S1 '어이, 물러서라'(데이터 위력)로 일방 공격한다: "
        "[사용시] [호흡] 횟수 1, 자신의 [호흡] 위력과 대상 [파열] 위력 합 6당 코인 위력 +1 (최대 2), [일방 공격 시] [파열] 횟수 1, "
        "적중 [파열] 2, 크리티컬 [파열] 1, 크리티컬 피해량 +20% (코인) +30% (패시브 '협객'). "
        "'협객'의 아군 정신력 회복과 아군 체력 25% 미만 때 '가척아원' 반격은 넣지 않는다 (아군 몫, 보스전 체력 모형 밖). "
        "추가 공격은 extra_hit 근사(합 없음, 기프트·흐트러짐 내성 배율 없음)")
S1 = 1041301
CRIT = 0.2 + 0.3
_SK = {}
DROP = ("자신을 제외한 아군의 스킬이 적에게 적중하면, 해당 공격 종료시",)


def TEXT(ident):
    for s in ident["skills"]:
        _SK[s["id"]] = (s["base_power"], [c["power"] for c in s["coins"]], s.get("offense_correction") or 0)
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if not any(d in x for d in DROP))
    return ident


def turn_end(cx):
    me, tg = cx.me, cx.tg
    b, cs, lv = _SK.get(S1, (6, [7], 0))
    me.add("Breath", 0, 1)
    up = min(2, (me.get("Breath") + tg.get("Burst")) // 6)
    tg.add("Burst", 0, 1)   # [일방 공격 시] [파열] 횟수 1 증가

    def on_coin(i, head, crit):
        tg.add("Burst", 2)
        if crit:
            tg.add("Burst", 1)
    return hit(cx, b, [c + up for c in cs], atk="관통", lvl=lv, crit_dmg=CRIT, on_coin=on_coin)
