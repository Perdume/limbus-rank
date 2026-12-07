"""피쿼드호 일등 항해사 이상: 패시브 '일등 항해사의 작살' (크리티컬 적중 시 스킬로 부여하는 [출혈] 위력 +2)."""
NOTE = ("패시브 '일등 항해사의 작살': 크리티컬 적중 시 스킬로 부여하는 [출혈] 위력 +2 (턴 당 최대 6회). "
        "그 코인이 데이터에서 [출혈] 위력을 주는 코인일 때만 (횟수만 주는 코인은 위력 부여가 아니라 뺀다), 이번 코인의 크리티컬로 판정. "
        "공통 규칙은 이 줄을 읽지 않는다: TEXT 로 지워 두 번 세지 않게 한다. "
        "지원 패시브(아군 [호흡] 최다 1명)는 아군 효과라 넣지 않음 (2026-12-07 이상 미반영 점검)")
LINE = "크리티컬 적중 시 스킬로 부여하는 출혈 위력 +2 (턴 당 최대 6회)"
PER_TURN, ADD = 6, 2


def TEXT(ident):
    for p in ident.get("passives", []):
        if LINE in p.get("desc_kr", ""):
            p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if LINE not in x)
    return ident


def _gives_bleed(skill, i, head, crit):
    for b in skill.get("buffs", ()):
        if b["when"] != f"coin{i + 1}" or b["keyword"] != "Laceration" or b["side"] != "enemy" or not b["potency"]:
            continue
        sc = b["script"]
        if ("Head" in sc and not head) or ("Tail" in sc and head) or ("Critical" in sc and not crit):
            continue
        return True
    return False


def setup(cx):
    cx.mem["n"] = 0


def turn_start(cx):
    cx.mem["n"] = 0


def coin_hit(cx, skill, i, head, crit):
    if crit and cx.mem["n"] < PER_TURN and _gives_bleed(skill, i, head, crit):
        cx.mem["n"] += 1
        cx.tg.add("Laceration", ADD, 0)
