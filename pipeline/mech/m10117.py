"""르누아르 B3F 건조장 이상: [탄환 - 죄수]·[인력 충원]·[무두질된 죄수]."""
NOTE = ("[인력 충원]: 턴 종료 시 [탄환 - 죄수]가 6 미만이면 [보존] 횟수 2당 탄환 1 (최대치까지). "
        "탄환을 소모한 코인이 적중하면 소모한 만큼 대상에게 [무두질된 죄수] (정의: 소모하여 적중 시 소모한 수치만큼 메인 타겟에게 부여)")
SOURCES = {"me": {"탄환 - 죄수"}, "tg": {"무두질된 죄수"}}
B, P, T, CAP = "탄환 - 죄수", "보존", "무두질된 죄수", 6


def skill_use(cx, skill):
    cx.mem["b"] = cx.me.get(B)


def coin_hit(cx, skill, i, head, crit):
    now = cx.me.get(B)
    used = max(0, cx.mem.get("b", now) - now)
    if used:
        cx.tg.add(T, used)
    cx.mem["b"] = now


def turn_end(cx):
    have = cx.me.get(B)
    if have >= CAP:
        return
    k = min(CAP - have, cx.me.get(P, True) // 2)
    if k:
        cx.me.spend(P, 2 * k, True)
        cx.me.add(B, k)
        # 패시브 "누적으로 [보존] 횟수를 10 소모할 때마다 [보존] 위력 1 얻음" 몫 (시뮬 본체의 누적 장부와 따로 센다)
        cx.mem["cum"] = cx.mem.get("cum", 0) + 2 * k
        while cx.mem["cum"] >= 10:
            cx.mem["cum"] -= 10
            cx.me.add(P, 1, 0)
