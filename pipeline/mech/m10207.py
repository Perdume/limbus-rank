"""로보토미 E.G.O::후회 파우스트: S3 진동 폭발의 분노 피해, 패시브 '떠밀린 후회' (2026-12-07 파우스트 점검)."""

NOTE = ("S3 코인마다 '[적중시] 진동 폭발' 뒤 '진동 폭발 시 최종 흐트러짐 손상의 30%만큼 분노 피해를 줌 (최대 20)': 진동 폭발의 흐트러짐 손상은 "
        "대상 진동 위력 (KR_BattleKeywords, 시뮬의 B['tb'] 와 같은 값)이라 폭발마다 min(20, 0.3 x 진동 위력)을 직접 피해로 더한다. "
        "폭발 여부는 코인 직전 대상 진동(위력·횟수)으로 판정 (3코인은 적중 전에 횟수 3 감소가 먼저라 그 뒤에도 남아 있어야 폭발). "
        "패시브 '떠밀린 후회': (1) 합 진행 시 대상이 보유한 부정 효과 3개당 대상 합 위력 -1 (최대 2) -> 스킬을 쓸 때 대상에게 [공격 위력 감소]로 넣고 "
        "턴 끝에 뺀다 (시뮬에서 적 합 위력을 깎는 자리가 공격 위력 감소뿐이라, 지고 맞는 적 코인 피해도 그만큼 줄어드는 근사). "
        "이 감소는 상태가 아니므로 '부정 효과 수' 조건에는 세지 않는다. (2) 진동 폭발을 당하는 적이 방어 레벨 감소 2 (턴당 3회, 그 턴 다음 코인부터). "
        "(3) 정신 오염: 턴 종료 시 정신력 -25 미만이면 다음 턴에 속박 2, 타격 위력 증가 1")
S3 = 1020703
VIB = "Vibration"


def _snap(cx):
    v = cx.tg.st.get(VIB)
    cx.mem["pv"] = (v[0], v[1]) if v else (0, 0)


def turn_start(cx):
    cx.mem["dl"] = 0
    cx.mem["ad"] = 0


def skill_use(cx, skill):
    _snap(cx)
    neg = cx.tg.get("@부정 효과")
    n = min(2, neg // 3)
    if n:
        cx.tg.add("공격 위력 감소", n)
        cx.tg.state["부정 효과+"] = cx.tg.state.get("부정 효과+", 0) - 1   # 상태가 아니라 합 위력 감소: 부정 효과 수에 안 셈
        cx.mem["ad"] = n


def coin_hit(cx, skill, i, head, crit):
    if skill.get("id") != S3:
        _snap(cx)
        return 0.0
    p, c = cx.mem.get("pv", (0, 0))
    if i == 2:
        c -= 3
    _snap(cx)
    if p <= 0 or c <= 0:
        return 0.0
    if cx.mem.get("dl", 0) < 3:
        cx.mem["dl"] = cx.mem.get("dl", 0) + 1
        cx.tg.add("방어 레벨 감소", 2)
    return min(20.0, 0.3 * p)


def turn_end(cx):
    n = cx.mem.get("ad", 0)
    if n:
        cx.tg.add("공격 위력 감소", -n)
        cx.tg.state["부정 효과+"] = cx.tg.state.get("부정 효과+", 0) + 1
        cx.mem["ad"] = 0
    if cx.me.sp < -25:
        cx.me.add("속박", 2, nxt=True)
        cx.me.add("타격 위력 증가", 1, nxt=True)
