"""흑운회 와카슈 히스클리프: [흑운도] 보유 효과, 패시브 조건부 피해량 +10%, 아군 피격 시 스킬 1 일방 반격."""
import json
import os

from . import m10715 as _X

NOTE = ("[흑운도] 정의 '참격 위력 1 증가 / 참격 스킬로 공격 적중시 출혈 1 부여'를 공통 정의 해석이 읽지 못해 보유해도 효과가 0 이었다 "
        "(엔진 스레드와 나눔: 이 꼴은 인격 스크립트 몫). [흑운도]가 있는 턴은 턴 시작에 [참격 위력 증가] 1, 참격 스킬 코인 적중마다 대상 [출혈] 1. "
        "[흑운도]를 얻는 길(패시브 '흑운회 2명 이상이면', S3 합 승리 다음 턴)은 공통 규칙 그대로 둔다 (패시브 줄의 소속 조건은 덱 단계의 소속 의존 할인 몫). "
        "패시브 '이번 턴에 수비 스킬을 사용한 적 또는 공격 시작 전에 최대 체력인 적에게 입히는 피해량 +10%': 공통 규칙이 조건을 버리고 늘 +10% 로 읽었다. "
        "TEXT 로 지우고, 보스는 수비 스킬을 쓰지 않으므로 첫 턴(아직 아무도 때리지 않은 보스)에만 +10% 를 준다 (가정). "
        "패시브 '적이 자신을 제외한 아군을 스킬로 공격하여 피해를 입혔으면, 공격자를 스킬 1로 일방 공격함 (턴 당 1회)': 시뮬은 아군을 모형에 넣지 않으므로 "
        "턴마다 assumptions.extra_auto_rate (0.3, 점수의 자동 추가 공격 발동률·m10315 와 같은 값) 확률로 턴 종료 직전 S1 일방 공격 한 번. "
        "피해는 이번 전투 S1 코인의 위력당 피해로 환산한다. '뒷골목의 규칙' 반격(아군 처치·체력 25% 미만)과 [임전](흑운회 3명 사망)은 모형 밖")
BLADE = "흑운도"
S1 = 1071201
PLINE = "이번 턴에 수비 스킬을 사용한 적 또는 공격 시작 전에 최대 체력인 적에게 입히는 피해량 +10%"


def _rate():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return float(json.load(f)["assumptions"].get("extra_auto_rate", 0.3))
    except (OSError, ValueError, KeyError):
        return 0.3


AUTO = _rate()


def TEXT(ident):
    for p in ident["passives"]:
        if PLINE in p["desc_kr"]:
            p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if l.strip() != PLINE)
    return ident


def turn_start(cx):
    if cx.me.get(BLADE):
        cx.me.add("참격 위력 증가", 1)


def coin_hit(cx, skill, i, head, crit):
    d = 0.0
    if cx.turn == 1:
        d += (cx.me.state.get("_hit") or 0) * 0.10
    if cx.me.get(BLADE) and skill.get("atk_type_kr") == "참격":
        cx.tg.add("Laceration", 1)
    if skill["id"] == S1:
        _X.note_mult(cx, skill, "s1")
    _X.note_mult(cx, skill)
    return d


def _blade_hit(cx, i, head):
    if cx.me.get(BLADE):
        cx.tg.add("Laceration", 1)


def turn_end(cx):
    if getattr(cx.me, "stg", 0) > 0 or cx.rnd.random() >= AUTO:
        return 0.0
    mult = cx.mem.get("s1") or cx.mem.get("mult")
    s1 = _X.skill_of(S1)
    if not mult or not s1:
        return 0.0
    coin_add = min(2, cx.tg.get("Laceration") // 6)   # '대상의 [출혈] 6 당, 코인 위력 +1 (최대 2)'
    final_add = 1 if cx.me.get(BLADE) else 0          # [흑운도] 참격 위력 +1 (배율은 위력당 피해라 위력 보정은 따로 더한다)
    return _X.one_sided(cx, s1, mult, coin_add, final_add, on_hit=_blade_hit)
