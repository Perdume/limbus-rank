"""R사 제 4무리 순록팀 로쟈: S2 2코인 [타격 취약] 조건, 패시브 '메인 타겟에게 [침잠]이 없으면 부여 [침잠] 위력 2배'."""
NOTE = ("2026-12-07 로쟈 미반영 점검에서 더한 것. "
        "(1) S2 2코인 '[충전] 횟수가 8 이상이면, 4 소모하여 다음 턴에 [타격 취약] 1 부여 (턴당 1회)': 공통 규칙은 소모만 읽고 "
        "데이터 부여(GiveBuffOnSAAndUseCharge…)가 조건 없이 [타격 취약]을 줬다. TEXT 로 '8 이상이면 다음 턴에 [타격 취약] 1 부여' 줄과 "
        "'8 이상이면 [충전] 횟수 4 소모' 줄로 나눠 설명문 쪽이 조건을 판정하게 한다 (부여 줄이 먼저라 소모 전 장부로 판정, 데이터 부여는 겹쳐서 빠짐). "
        "(2) 패시브 '적에게 [침잠] 위력을 부여하는 기본 공격 스킬 사용시 메인 타겟에게 [침잠]이 없으면, [침잠]을 5 얻고 해당 스킬 효과로 부여하는 "
        "[침잠] 위력이 2배 (턴당 1회)': 공통 규칙은 자신 [침잠] 5 만 조건 없이 절반으로 줬고 2배는 없었다. TEXT 로 그 문단을 지우고 여기서 "
        "스킬 사용 때 대상 [침잠]이 0 이면 자신 [침잠] 5, 그 스킬 코인의 데이터 [침잠] 위력 부여를 한 번 더 준다")
S2 = 1091402
OLD_C2 = "[적중시] 자신의 [충전] 횟수가 8 이상이면, 4 소모하여 다음 턴에 [타격 취약] 1 부여 (턴당 1회)"
NEW_C2 = ["[적중시] 자신의 [충전] 횟수가 8 이상이면, 다음 턴에 [타격 취약] 1 부여 (턴당 1회)",
          "[적중시] 자신의 [충전] 횟수가 8 이상이면, [충전] 횟수 4 소모 (턴당 1회)"]
PSV_HEAD = "적에게 침잠 위력을 부여하는 기본 공격 스킬 사용시"


def TEXT(ident):
    for s in ident.get("skills", []):
        if s["id"] == S2 and len(s.get("coins") or ()) >= 2:
            out = []
            for x in s["coins"][1].get("desc_kr", ()):
                out.extend(NEW_C2 if x == OLD_C2 else [x])
            s["coins"][1]["desc_kr"] = out
    for p in ident.get("passives", []):
        d = p.get("desc_kr") or ""
        if PSV_HEAD in d:
            p["desc_kr"] = "\n\n".join(x for x in d.split("\n\n") if PSV_HEAD not in x)
    return ident


def _sink_pot(skill, i):
    return sum(b["potency"] for b in skill.get("buffs", ())
               if b["keyword"] == "Sinking" and b["side"] == "enemy" and b["when"] == f"coin{i + 1}" and b["potency"] > 0)


def setup(cx):
    cx.mem["t"] = -1
    cx.mem["dbl"] = None


def skill_use(cx, skill):
    cx.mem["dbl"] = None
    if not any(_sink_pot(skill, i) for i in range(len(skill.get("coins") or ()))):
        return
    if cx.tg.get("Sinking") or cx.mem.get("t") == cx.turn:
        return
    cx.mem["t"] = cx.turn
    cx.mem["dbl"] = skill["id"]
    cx.me.add("Sinking", 5, 0)


def coin_hit(cx, skill, i, head, crit):
    if cx.mem.get("dbl") != skill["id"]:
        return
    n = _sink_pot(skill, i)
    if n:
        cx.tg.add("Sinking", n, 0)
