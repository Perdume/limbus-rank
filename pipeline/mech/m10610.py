"""송곳니 사냥 사무소 해결사 홍루: 패시브 '스킬 사용시 자신에게 [출혈]이 있으면, 공격 적중 시 [파열] 3 부여 (턴 당 2회)'."""
import copy

NOTE = ("패시브 둘째 줄 '스킬 사용시 자신에게 [출혈]이 있으면, 공격 적중 시 [파열] 3 부여 (턴 당 2회)': 공통 규칙은 조건을 못 읽어 "
        "스킬 사용 때 절반 확률로 대상 [파열] 3 을 주었다 (2026-12-07 점검: 이 인격에게 자기 [출혈]이 생길 길이 거의 없어 실제로는 거의 0). "
        "TEXT 가 줄을 빼고 스크립트가 스킬 사용 때 자신의 [출혈](시뮬 체력 장부의 자기 출혈)을 보고, 있으면 그 스킬의 코인 적중마다 대상 [파열] 3 (턴당 2회)")
LINE = "스킬 사용시 자신에게 [출혈]이 있으면, 공격 적중 시 [파열] 3 부여 (턴 당 2회)"
LIM = 2


def TEXT(ident):
    j = copy.deepcopy(ident)
    for p in j["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if x.strip() != LINE)
    return j


def turn_start(cx):
    cx.mem["n"] = 0


def skill_use(cx, skill):
    cx.mem["on"] = bool(cx.me.get("Laceration"))


def coin_hit(cx, skill, i, head, crit):
    if cx.mem.get("on") and cx.mem.get("n", 0) < LIM:
        cx.mem["n"] = cx.mem.get("n", 0) + 1
        cx.tg.add("Burst", 3)
