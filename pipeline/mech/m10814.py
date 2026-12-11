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
NOTE += (" / 2026-12-11 Gemini 대조: 2026-12-07 공통 규칙(PR #30)이 생긴 뒤 이 스크립트와 두 번 센 줄을 정리한다. "
         "S3 4코인 '추가 참격 피해 (질투 공명 수 x 5)%'는 공통 규칙 extra_hit 이 '(식)%만큼 피해량이 증가' 규칙으로도 읽어 스크립트 몫과 겹쳤다 -> TEXT 로 지우고 스크립트만 센다. "
         "패시브 '[열선]이 있으면, 턴 종료시 (질투 공명 수 / 3)만큼 [열선] 얻음'은 공통 규칙이 전투 시작에 절반 확률로 또 줬다 -> TEXT 로 지운다. "
         "'[열선]이 없으면, 질투 공명 수의 합이 3 이상일 때, 다음 턴에 [열선] 2 얻음'은 조건을 못 읽어 [열선]이 있든 없든 절반 확률이었다 -> TEXT 로 지우고 "
         "턴 시작에 [열선]이 없으면 같은 공명 분포로 뽑아 3 이상이면 다음 턴 [열선] 2. "
         "S3 '[공격 종료시] 이 스킬을 반격 스킬로 발동했으면 … [타격 피해량 증가] 1'은 시뮬이 S3 를 반격으로 쓰지 않아 0 인데 절반이었다 -> TEXT 로 지운다")
_DROP = {"[적중시] 이 코인 최종 피해량의 (질투 공명 수 x 5)% 만큼 추가 참격 피해 (최대 30%)",
         "[공격 종료시] 이 스킬을 반격 스킬로 발동했으면, 다음 턴에 [타격 피해량 증가] 1 얻음 (턴당 1회)",
         "전투 시작시 자신에게 [열선]이 없으면, 질투 공명 수의 합이 3 이상일 때, 다음 턴에 [열선] 2 얻음",
         "전투 시작시 자신에게 [열선]이 있으면, 턴 종료시 (질투 공명 수 / 3)만큼 [열선] 얻음 (최대 2)"}


def _keep(text):
    return "\n".join(x for x in text.split("\n") if x.strip() not in _DROP)


def TEXT(ident):
    for s in ident["skills"] + ident["extra_skills"]:
        s["desc_kr"] = _keep(s["desc_kr"])
        for c in s["coins"]:
            c["desc_kr"] = [d for d in (_keep(x) for x in c["desc_kr"]) if d.strip()]
    for p in ident["passives"]:
        p["desc_kr"] = _keep(p["desc_kr"])
    return ident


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
    if not cx.mem["heat0"] and _draw(cx.rnd) >= 3:   # 전투 시작시 [열선]이 없고 질투 공명 수의 합이 3 이상: 다음 턴에 [열선] 2
        cx.me.add(HEAT, 2, nxt=True)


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
