"""거미집 중지 아비 오티스: 검 단계(봉인된 검 -> 1단계 -> 2단계 봉인 해제 -> [레바테인]) 장부, '포장을 뜯어볼까' 일방 공격,
공명 수만큼 이 스킬의 공격 레벨, 1·2단계 [출혈]만큼 [화상], 피격 시 [중지 - 원한] (2026-12-07 사용자 "일단 각자 나눠서 수정해봐")."""
import json
import os

NOTE = ("검 단계 장부: 첫 등장 시 [봉인된 검], 단계 효과를 얻을 때 [달아오르는 재미]를 봉인된 검 1, 1·2단계 2 로 받고, "
        "'원한 스탬핑'을 쓰거나 질투 완전 공명 6 이상인 턴 종료에 1 감소 (턴당 1회). 0 이면 자신의 스킬 종료 시 '포장을 뜯어볼까'로 "
        "일방 공격하고 그 공격 종료에 검이 다음 단계로 (턴 종료에 0 인데 못 썼으면 다음 턴 시작에). 봉인된 검이면 체력 80% 미만일 때 "
        "재미와 상관없이 쓴다. 전에는 [레바테인]을 만들 길이 없어 첫 턴부터 50% 로 [레바테인] 스킬을 썼다. "
        "단계 정의(적 출혈 또는 화상+출혈 4당 기본 스킬 피해 +2% 최대 10%, 마지막 코인 적중 시 합 20 이상이면 10% 추가 피해)는 "
        "TEXT 로 각 기본 스킬에 단계 조건 줄을 붙여 공통 규칙이 판정. [레바테인] 턴 시작 화상 3 은 적과 자신에게. "
        "'포장을 뜯어볼까'(기본 4, 코인 +3 x4, 공격 레벨 보정 4)는 이 스크립트가 일방 공격 피해를 계산: 앞면 확률은 정신력, "
        "공격 레벨·방어 레벨 감소, 취약·질투 취약·타격 취약, 피해량 증가, 문신(수치당 +5% 최대 50%, 코인마다 25% 참격), "
        "[중지 - 원한] 보유 시 앙갚음 대상(보스 하나라 늘) +20%. 코인 효과 화상 3, 출혈 3, 다음 턴 질투 취약 2. "
        "'(가장 높은 공명 수 [/2])만큼 이 스킬의 공격 레벨 증가'는 시뮬이 스킬마다 굴린 공명 수(me.state 공명)로 (가장 높은 공명의 하한). "
        "1·2단계의 '스킬에서 기본으로 부여하는 [출혈]만큼 [화상]'은 그 코인의 데이터 출혈 부여(조건 없는 것)만큼 화상. "
        "피격 시 [중지 - 원한] 2 (패시브 '상시' 줄이라 시뮬이 안 돌림): 이번 턴 피격이면 2, 2턴째부터 [앙갚음 장부 [거미집]] 몫 1 더. "
        "중지·거미집 소속 아군 피격 몫은 편성에 달려 넣지 않음. 원한 15 의 스킬 변경(전투당 3회)은 손패를 못 바꿔 넣지 않음")

SWORD = ["봉인된 검", "1단계 봉인 해제", "2단계 봉인 해제", "레바테인"]
FUN = "달아오르는 재미"
GRUDGE = "중지 - 원한"
TATTOO = "중지 - 원한 문신 [<s>큰 누님</s>]"
FUN_AT = {0: 1, 1: 2, 2: 2}
SOURCES = {"me": set(SWORD) | {FUN}}
OWNS = set(SWORD) | {FUN}
_MARK = ("자신에게 [봉인된 검]이 있", "자신에게 [1단계 봉인 해제]가 있", "자신에게 [2단계 봉인 해제]가 있", "자신에게 [레바테인]이 있")


class _Real(set):
    """검 단계 조건 줄은 그 단계에 못 닿은 시행이 많다 (8턴 안에 [레바테인]은 드묾): '한 번도 안 채워짐'이어도 절반으로 돌리지 않는다."""
    def __contains__(self, k):
        return set.__contains__(self, k) or any(m in k for m in _MARK)


REAL = _Real({"r|1111503|None|질투 완전 공명의 수가 6 이상이면, 코인 위력 +1"})

STAMP = {1111503, 1111510}                      # '원한 스탬핑' (반격 포함)
RESO_HALF = {1111502, 1111505, 1111506}         # (가장 높은 공명 수 / 2), 최대 3
RESO_FULL = {1111503, 1111507, 1111510, 1111511}  # (가장 높은 공명 수), 최대 6
CONVERT = {1111502, 1111503, 1111510}           # 1·2단계면 기본 출혈만큼 화상
BASE = {1111501, 1111502, 1111503, 1111505, 1111506, 1111507, 1111510, 1111511}   # 기본 스킬과 그 [레바테인] 전용 판
WRAP_ID = 1111508
_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def _wrap_skill():
    try:
        with open(os.path.join(_ROOT, "data", "identities.json"), encoding="utf-8") as f:
            for i in json.load(f):
                if i["id"] == 11115:
                    return next((s for s in i.get("extra_skills") or () if s["id"] == WRAP_ID), None)
    except (OSError, ValueError):
        pass
    return None


WRAP = _wrap_skill()
_DROP = ("이 스킬의 공격 레벨이 증가", "이 스킬의 코인 적중 시 스킬에서 기본으로 부여하는 [출혈]만큼 [화상] 부여")
_PDROP = ("전투 중 아래 조건 만족 시 [중지 - 원한] 2 얻음", "전투 중 아래 조건을 만족 시 [중지 - 원한] 1 얻음",
          "다른 캐릭터의 스킬로 피격 시")
_STAGE_LINES = [
    "[사용시] 자신에게 [봉인된 검]이 있으면, 대상의 [출혈] 4당 피해량 +2% (최대 10%)",
    "[사용시] 자신에게 [1단계 봉인 해제]가 있으면, 대상의 [화상]과 [출혈]의 합 4당 피해량 +2% (최대 10%)",
    "[사용시] 자신에게 [2단계 봉인 해제]가 있으면, 대상의 [화상]과 [출혈]의 합 4당 피해량 +2% (최대 10%)",
    "[사용시] 자신에게 [레바테인]이 있으면, 대상의 [화상]과 [출혈]의 합 4당 피해량 +2% (최대 10%)",
]
_LAST_LINES = [
    "[적중시] 자신에게 [봉인된 검]이 있고 대상의 [출혈]이 20 이상이면, 피해량 +10%",
    "[적중시] 자신에게 [1단계 봉인 해제]가 있고 대상의 [화상]과 [출혈]의 합이 20 이상이면, 피해량 +10%",
    "[적중시] 자신에게 [2단계 봉인 해제]가 있고 대상의 [화상]과 [출혈]의 합이 20 이상이면, 피해량 +10%",
    "[적중시] 자신에게 [레바테인]이 있고 대상의 [화상]과 [출혈]의 합이 20 이상이면, 피해량 +10%",
]


def TEXT(ident):
    for s in list(ident.get("skills") or ()) + list(ident.get("extra_skills") or ()):
        ls = [l for l in s["desc_kr"].split("\n") if not any(d in l for d in _DROP)]
        # 즉결처형 "대상의 [화상]과 [출혈]의 합만큼 피해량이 증가 (최대 40%)": 공통 규칙이 읽는 '1당 +1%' 꼴로
        ls = [l.replace("대상의 [화상]과 [출혈]의 합만큼 피해량이 증가 (최대 40%)", "대상의 [화상]과 [출혈]의 합 1당 피해량 +1% (최대 40%)")
              for l in ls]
        if s["id"] in BASE:
            ls += _STAGE_LINES
            if s.get("coins"):
                s["coins"][-1]["desc_kr"] = list(s["coins"][-1]["desc_kr"]) + _LAST_LINES
        s["desc_kr"] = "\n".join(ls)
    for p in ident.get("passives") or ():
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if not any(d in l for d in _PDROP))
    return ident


def _set_stage(cx, n):
    for r in SWORD:
        cx.me.st.pop(r, None)
    cx.me.add(SWORD[n], 1)
    cx.mem["stage"] = n
    cx.mem["fun"] = FUN_AT.get(n, 0)
    cx.me.st.pop(FUN, None)
    if cx.mem["fun"]:
        cx.me.add(FUN, cx.mem["fun"])


def _dec_fun(cx):
    if cx.mem["fun"] > 0 and cx.mem["dec"] != cx.turn:
        cx.mem["fun"] -= 1
        cx.mem["dec"] = cx.turn
        cx.me.st.pop(FUN, None)
        if cx.mem["fun"]:
            cx.me.add(FUN, cx.mem["fun"])


def _wrap(cx):
    """'포장을 뜯어볼까' 일방 공격 피해, 코인 효과, 검 단계 올리기."""
    cx.mem["wrapped"] = cx.turn
    cx.mem["pending"] = False
    me, tg = cx.me, cx.tg
    s = WRAP or {"base_power": 4, "offense_correction": 4, "coins": [{"power": 3}] * 4}
    hp = max(0.05, min(0.95, 0.5 + me.sp / 100))
    lvl = (s.get("offense_correction") or 0) + me.get("공격 레벨 증가") + tg.get("방어 레벨 감소")
    lvlf = 1 + lvl / (abs(lvl) + 25)
    tat = me.get(TATTOO)
    add = 0.1 * sum(min(10, x) for x in (tg.get("취약"), tg.get("질투 취약"), tg.get("타격 취약"),
                                         me.get("피해량 증가"), me.get("타격 피해량 증가"), me.get("질투 피해량 증가")))
    add += min(0.5, 0.05 * tat) + (0.2 if me.get(GRUDGE) else 0.0)
    power, dmg = s["base_power"], 0.0
    for i, c in enumerate(s["coins"]):
        if cx.rnd.random() < hp:
            power += c["power"]
        d = max(0, power) * lvlf * (1 + add)
        dmg += d * (1.25 if tat else 1.0)
        if i == 0:
            tg.add("Combustion", 3)
        elif i == 1:
            tg.add("Laceration", 3)
        elif i == 3:
            tg.add("질투 취약", 2, 0, True)
    _set_stage(cx, min(3, cx.mem["stage"] + 1))
    return dmg


def setup(cx):
    cx.mem.update(stage=0, fun=0, dec=-1, wrapped=-1, pending=False, lv=0, conv=False)
    _set_stage(cx, 0)


def turn_start(cx):
    d = 0.0
    if cx.mem["stage"] == 3:   # [레바테인]: 턴 시작 시 전장의 모든 캐릭터에게 화상 3
        cx.tg.add("Combustion", 3)
        cx.me.add("Combustion", 3)
    if cx.mem["pending"] and cx.mem["stage"] < 3:
        d += _wrap(cx)
    return d


def skill_use(cx, skill):
    sid = skill["id"]
    reso = int(cx.me.state.get("공명", 1) or 1)
    n = min(3, reso // 2) if sid in RESO_HALF else (min(6, reso) if sid in RESO_FULL else 0)
    cx.mem["lv"] = n
    if n:
        cx.me.add("공격 레벨 증가", n)
    cx.mem["conv"] = cx.mem["stage"] in (1, 2) and sid in CONVERT
    if sid in STAMP:
        _dec_fun(cx)


def coin_hit(cx, skill, i, head, crit):
    if not cx.mem["conv"]:
        return None
    for b in skill.get("buffs") or ():
        if b["when"] == f"coin{i + 1}" and b["keyword"] == "Laceration" and b["side"] == "enemy" and "If" not in b["script"]:
            cx.tg.add("Combustion", b["potency"], b["count"])
    return None


def attack_end(cx, skill):
    if cx.mem["lv"]:
        cx.me.add("공격 레벨 증가", -cx.mem["lv"])
        cx.mem["lv"] = 0
    cx.mem["conv"] = False
    st = cx.mem["stage"]
    if st < 3 and cx.mem["wrapped"] != cx.turn and (cx.mem["fun"] == 0 or (st == 0 and cx.me.hp < 0.8 * cx.hpmax)):
        return _wrap(cx)
    return None


def turn_end(cx):
    if (cx.me.state.get("완전 공명") or 0) >= 6:
        _dec_fun(cx)
    if cx.mem["fun"] == 0 and cx.mem["stage"] < 3 and cx.mem["wrapped"] != cx.turn:
        cx.mem["pending"] = True
    if cx.hurt:   # 다른 캐릭터의 스킬로 피격 시 원한 2 (+ 2턴째부터 보스의 [앙갚음 장부 [거미집]] 몫 1)
        cx.me.add(GRUDGE, 2 + (1 if cx.turn > 1 else 0))
    return None   # 검 단계의 '턴 종료 시 다음 턴에 신속'은 시뮬의 정의 수명 규칙(def_life)이 이미 준다
