"""LCD 현장추리팀 이스마엘: [살수본위] (패시브 '돌아가야 할 곳')와 '상전 청린화' (패시브 '귀화요격'), 2026-12-07 인격별 미반영 점검."""
import json
import os
from collections import Counter

import team as TM

NOTE = ("패시브 '돌아가야 할 곳': 스테이지 첫 등장 시 자신을 제외한 검계 소속 아군 1명당 [살수본위] (최대 3). "
        "공통 규칙의 소속 인원 조건처럼 그 소속으로 모은 편성이라고 본다 (가정: 검계 인격이 있는 수감자 수 - 1, 지금 6 이라 3). "
        "[살수본위] 정의 '수치만큼 공격 레벨 증가', '참격 스킬로 공격 적중시 호흡 1 얻음 (턴당 2회)' 는 여기서 넣는다 (아군 사망 감소는 보스전이라 없음). "
        "패시브 '귀화요격': 기본 공격 스킬 종료 시 [묵 공방 - 예[銳] 2식 발도 / 추력:도깨비불] 15 이상이면 '상전 청린화' 발동 (턴당 1회). "
        "합 없이 코인 4개(기본 5, 코인 +3, 앞면 위력은 앞 코인부터 쌓임): 사용시 [호흡] 횟수 3, 1코인 [호흡] 3, 2~4코인 [출혈] 1, "
        "1~3코인 크리티컬 시 [묵 공방] 1, 4코인 크리티컬이고 [신속] 5 이상이면 1회 재사용, 공격 종료 시 [묵 공방] 모두 소모. "
        "크리티컬 확률은 시뮬과 같이 [호흡] 위력 x 5% (크리티컬마다 호흡 횟수 1 감소), 크리티컬 피해량 = 기본 +20% 에 "
        "[호흡] 1당 +1.5% (최대 30%), [신속] 1당 +5% (최대 25%), 4코인은 [묵 공방] 15 초과 1당 +5% (최대 25%) 를 더한다. "
        "피해는 시뮬 피해식(위력 x 레벨 항 x 피해량, 흐트러진 보스면 내성 x2)을 따라 스크립트가 직접 센다 "
        "(가정: 흐트러짐 단계 1, 기프트·패시브 피해량은 빼고 공용 버프 피해량·취약만). 수비 스킬 합 패배 뒤 '골단'은 수비를 쓰지 않아 뺀다")
SAL = "살수본위"
MUK = "묵 공방 - 예[銳] 2식 발도 / 추력:도깨비불"
SOURCES = {"me": {SAL}}
SANG = 1081506


def _data():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
            ids = json.load(f)
        n = Counter(a for a, _ in {(a, i["sinner_id"]) for i in ids for a in i.get("associations_kr") or []}).get("검계", 1)
        i = next(x for x in ids if x["id"] == 10815)
        s = next(s for s in i["skills"] + i.get("extra_skills", []) if s["id"] == SANG)
        # 2026-12-12: 검계 아군 수는 소속 아군 가정 모드로 (pipeline/team.py: 쓸만한 아군 = 검계 인격이 종합 A 이상인 다른 수감자, 혼자 = 0)
        return min(3, TM.allies(10815, "검계", max(0, n - 1))), s["base_power"], [c["power"] for c in s["coins"]], s.get("offense_correction") or 0
    except (OSError, StopIteration, KeyError, ValueError):
        return 3, 5, [3, 3, 3, 3], 4


N_SAL, SB, SC, SLV = _data()


def setup(cx):
    cx.mem.update(s=None, fired=False, hit=0)
    if N_SAL:
        cx.me.add(SAL, N_SAL)


def turn_start(cx):
    cx.mem.update(s=None, fired=False, hit=0)
    n = cx.me.get(SAL)
    if n:
        cx.me.add("공격 레벨 증가", n)


def skill_use(cx, skill):
    if skill.get("deck_count"):
        cx.mem["s"] = skill


def coin_hit(cx, skill, i, head, crit):
    if cx.me.get(SAL) and skill.get("atk_type_kr") == "참격" and cx.mem.get("hit", 0) < 2:
        cx.mem["hit"] = cx.mem.get("hit", 0) + 1
        cx.me.add("Breath", 1)


def _mult(cx):
    me, tg = cx.me, cx.tg
    d = min(me.get("피해량 증가"), 10) * 0.1
    for k in ("취약", "참격 취약", "분노 취약"):
        d += min(tg.get(k), 10) * 0.1
    return 1 + d


def _strike(cx, i, pw, muk0, dm):
    """상전 청린화 코인 i 한 번 적중: 피해를 돌려주고 [적중시] 효과를 낸다. 크리티컬 여부도 돌려준다."""
    me, tg = cx.me, cx.tg
    crit = cx.rnd.random() < min(1.0, me.get("Breath") * 0.05)
    cb = 0.0
    if crit:
        cb = min(0.30, 0.015 * me.get("Breath")) + min(0.25, 0.05 * me.get("신속"))
        if i == len(SC) - 1:
            cb += min(0.25, 0.05 * max(0, muk0 - 15))
    lvl = SLV + me.get("공격 레벨 증가") + tg.get("방어 레벨 감소")
    lf = 1 + lvl / (abs(lvl) + 25)
    d = max(0, pw) * lf * dm * ((1.2 + cb) if crit else 1.0)
    if tg.state.get("흐트러짐"):
        d *= 1 + 1.0 / lf
    if crit:
        me.tick("Breath")
    if i == 0:
        me.add("Breath", 3)
    else:
        tg.add("Laceration", 1)
    if crit and i < len(SC) - 1:
        me.add(MUK, 1)
    for kw in ("Burst", "Sinking"):   # 코인 적중마다 대상 파열·침잠 발동 (시뮬과 같이)
        if tg.get(kw):
            cx.kw += tg.get(kw)
            tg.tick(kw)
    return d, crit


def _sang(cx):
    me = cx.me
    muk0 = me.get(MUK)
    me.add("Breath", 0, 3)   # [사용시] [호흡] 횟수 3 증가
    dm = _mult(cx)
    hp = max(0.05, min(0.95, 0.5 + me.sp / 100))
    total, power, pre = 0.0, SB, SB
    crit = False
    for i, c in enumerate(SC):   # 앞면이면 코인 위력이 다음 코인까지 쌓인다 (시뮬과 같이)
        pre = power
        if cx.rnd.random() < hp:
            power += c
        d, crit = _strike(cx, i, power, muk0, dm)
        total += d
    if crit and me.get("신속") >= 5:   # 4코인 [크리티컬 적중 시] 신속 5 이상이면 1회 재사용 (스킬당 1회)
        pw = pre + (SC[-1] if cx.rnd.random() < hp else 0)
        total += _strike(cx, len(SC) - 1, pw, muk0, dm)[0]
    me.st.pop(MUK, None)   # [공격 종료시] 묵 공방 모두 소모
    return total


def attack_end(cx, skill):
    if cx.mem.get("fired") or not skill.get("deck_count") or cx.me.get(MUK) < 15:
        return 0.0
    cx.mem["fired"] = True
    return _sang(cx)


def turn_end(cx):
    # 합에서 져 공격하지 못해도 기본 공격 스킬은 끝난다: 그때도 문턱이면 발동
    if cx.mem.get("s") is None or cx.mem.get("fired") or cx.me.get(MUK) < 15:
        return 0.0
    cx.mem["fired"] = True
    return _sang(cx)
