"""거미집 중지 제자 이스마엘: 추가 타격 피해, 공명 공격 레벨, [열선] 화상, 질투 공명 추가 참격 피해 (2026-12-07 인격별 미반영 점검).
S2 '십자난무' 3코인 [중지식 강화 문신] 조건(REAL)은 2026-12-02 5차."""
import json
import os

NOTE = ("[중지식 강화 문신]은 패시브 '중지는 잊지 않는다구요'의 '[중지 - 원한]을 5 소모할 때마다 1'로만 얻어 드물게 있다. "
        "보스·강한 적 실행 중 한쪽에서 한 번도 안 나올 때가 있는데, S2 3코인 '[중지식 강화 문신]이 있으면 [마비]·[속박]' 줄은 피해와 무관하다. "
        "REAL: 절반으로 돌리지 않고 측정값 그대로 둔다. "
        "공통 규칙이 못 읽는 줄 (2026-12-07): S1 2코인·S2 3코인 '[적중시] 추가 타격 피해 5' 는 그 코인 적중마다 고정 피해 5. "
        "S2·S3 '[전투 시작시] (가장 높은 공명 수/2)만큼 이 스킬의 공격 레벨이 증가 (최대 3, 소수점 버림)', 완전 공명이 포함되면 2배: "
        "시뮬의 이 스킬 속성 공명·완전 공명(assumptions.sim_state, 완전 공명 2 이상을 '포함'으로)으로 그 스킬을 쓸 때 [공격 레벨 증가]. "
        "가장 높은 공명은 이 스킬 공명보다 작지 않으니 낮게 잡은 값 (가정). "
        "S2·S3 '[열선]이 있으면 1, 2(, 4) 코인 적중시 스킬에서 기본으로 부여하는 [출혈] 만큼 [화상] 부여': 그 코인의 기본 출혈 위력·횟수만큼 화상. "
        "S3 4코인 '이 코인 최종 피해량의 (질투 공명 수 x 5)% 만큼 추가 참격 피해 (최대 30%)': 시뮬이 센 그 코인 피해에 곱한다. "
        "패시브 '전투 시작시 [열선]이 있으면, 턴 종료시 (질투 공명 수 / 3)만큼 [열선] 얻음 (최대 2)': 공통 규칙이 '상시'로 둬 발동하지 않던 줄. "
        "턴 시작에 [열선]이 있었으면 턴 종료에 질투 공명 수를 sim_state 공명 분포에서 따로 뽑아 몫만큼 얻는다 (가정: 질투 공명 = 이 분포)")
_L = "[적중시] [중지식 강화 문신]이 있으면, 다음 턴에 [마비] 1 부여, [속박] 1 부여 (턴당 2회)"
REAL = {f"e|1081402|코인 적중|{r}|{_L}" for r in ("마비", "속박")}
EXTRA = {1081401: {1: 5}, 1081402: {2: 5}}   # 스킬 -> {코인: 추가 타격 피해}
RES_LV = {1081402, 1081403}
BURN = {1081402: {0: (2, 0), 1: (0, 1)}, 1081403: {0: (2, 0), 1: (0, 2), 3: (1, 0)}}   # 코인 -> (화상 위력, 횟수) = 그 코인 기본 출혈
S3, S3_COIN = 1081403, 3
HEAT = "열선"


def _res():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return list(json.load(f)["assumptions"]["sim_state"]["resonance"])
    except (OSError, ValueError, KeyError):
        return [0.6, 0.35, 0.15, 0.05, 0.02]


RES = _res()   # P(공명 >= 2), P(>= 3), ...


def _draw(rnd):
    u = rnd.random()
    return 1 + sum(1 for q in RES if u < q)


def turn_start(cx):
    cx.mem["heat0"] = bool(cx.me.get(HEAT))


def skill_use(cx, skill):
    if skill["id"] in RES_LV:
        lv = min(3, int(cx.me.state.get("공명", 1)) // 2)
        if lv and cx.me.state.get("완전 공명", 1) >= 2:
            lv *= 2
        if lv:
            cx.me.add("공격 레벨 증가", lv)
    cx.mem["heat"] = bool(cx.me.get(HEAT))   # [사용시] 열선이 있으면


def coin_hit(cx, skill, i, head, crit):
    sid = skill["id"]
    out = float(EXTRA.get(sid, {}).get(i, 0))
    b = BURN.get(sid, {}).get(i)
    if b and cx.mem.get("heat"):
        cx.tg.add("Combustion", b[0], b[1])
    if sid == S3 and i == S3_COIN:
        out += cx.me.state.get("_hit", 0.0) * min(0.30, 0.05 * cx.me.state.get("공명", 1))
    return out


def turn_end(cx):
    if cx.mem.get("heat0") and cx.me.get(HEAT):
        n = min(2, _draw(cx.rnd) // 3)
        if n:
            cx.me.add(HEAT, n)
