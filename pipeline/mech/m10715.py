"""중지 작은 형님 히스클리프: [원한 문신] 공명 수만큼 -> 15 이상이면 '전원, 처형이다!!', 피격 시 [복수 대상]·[앙갚음 장부], 반격 '발길질'.

one_sided() 는 패시브가 따로 내는 일방 공격(추가 공격)을 시뮬 안에서 굴리는 도우미다. 다른 히스클리프 스크립트도 가져다 쓴다."""
import json
import os

NOTE = ("패시브 '작은 형님' 첫 줄 '전투 시작시, 질투 공명당 [원한 문신] 1 얻음 (최대 7)': 공통 규칙은 공명 수를 곱하지 않고 턴마다 1 만 줘서 "
        "[원한 문신]이 15 에 거의 닿지 않았고 '전원, 처형이다!!'가 한 번도 안 나왔다. 스크립트가 턴마다 공명 수(sim_state.resonance 분포에서 뽑은 값, "
        "시뮬의 다른 공명 조건과 같은 가정)만큼 준다. 게임 순서대로 턴 시작 판정(15 이상이면 기본 스킬 하나가 '전원, 처형이다!!')이 먼저, "
        "전투 시작 획득이 그 뒤라서 획득은 스킬 사용 때(변환 판정 뒤) 넣는다. 시뮬은 한 턴에 스킬 하나라 쓰는 기본 스킬이 바뀐다고 본다 "
        "(TEXT: S1~S3 에 '[사용전] [원한 문신] 15 이상이면 전원, 처형이다!! 로 발동' 줄을 붙여 공통 변환 규칙에 맡긴다). "
        "패시브 '앙갚음 장부' 첫 줄 '자신 또는 중지 아군이 적에게 피격 시, 대상에게 [복수 대상] 1, [앙갚음 장부 [히스클리프]] 1 (스킬당 1회)': "
        "가정: 중지 아군은 없다고 보고(소속 의존), 자신이 맞은 턴에 1 씩. [복수 대상] 정의 '수치 1당 중지 소속 적에게 받는 피해 +2% (최대 20%)'는 "
        "이 인격이 중지라 자기 코인 피해에 붙인다(스크립트 몫, 엔진은 SOURCES 자원 정의를 다시 읽지 않는다). "
        "[앙갚음 장부] 정의의 '5당 공격 레벨 +1'은 엔진 정의 해석 몫이라 여기서 넣지 않는다 (2026-12-07 엔진 스레드와 나눔). "
        "패시브 '작은 형님' 둘째 줄 '적이 자신을 포함한 중지 아군을 공격했으면 공격 종료 시 공격자를 발길질로 일방 공격 (턴당 1회)': "
        "자신이 맞은 턴의 턴 종료 직전에 '발길질'(추가 스킬) 일방 공격 한 번. 피해는 이번 전투에서 자신의 기본 스킬 코인이 낸 위력당 피해(배율)로 환산한다 "
        "(가정: 레벨·피해량 보정이 같은 기본 스킬과 같다). 앙갚음 장부의 아군 사망 +3, 적 처치 원한 문신, 대기 해제 등장 공격, 수비 스킬 '되갚기'는 모형 밖")
TAT = "원한 문신"
LEDGER = "앙갚음 장부 [히스클리프]"
MARK = "복수 대상"
EXEC = "전원, 처형이다!!"
KICK = 1071507   # 발길질 (패시브 반격용 추가 스킬)
BASE = (1071501, 1071502, 1071503)
SOURCES = {"me": {TAT, LEDGER}, "tg": {MARK}}
OWNS = {TAT}
CAP_GAIN = 7
MARK_PCT, MARK_CAP = 0.02, 10


def _ss():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            c = json.load(f)
        return c.get("assumptions", {}).get("sim_state") or c.get("sim_state") or {}
    except (OSError, ValueError):
        return {}


RES = _ss().get("resonance") or [0.6, 0.35, 0.15, 0.05, 0.02]


def resonance(r):
    """공명 수 1..6: 시뮬 본체가 스킬마다 뽑는 것과 같은 분포 (sim_state.resonance)."""
    u = r.random()
    return 1 + sum(1 for q in RES if u < q)


def heads_p(sp):
    return max(0.05, min(0.95, 0.5 + sp / 100))


def note_mult(cx, skill, key="mult"):
    """코인 적중 뒤: 이 코인의 위력당 피해 (레벨·피해량 보정·흐트러짐 배율이 다 든 값)를 적어 둔다."""
    p = cx.me.state.get("스킬 위력") or 0
    d = cx.me.state.get("_hit") or 0
    if p > 0 and d > 0:
        cx.mem[key] = d / p


KW5 = ("Laceration", "Burst", "Vibration", "Combustion", "Sinking")


def one_sided(cx, skill, mult, coin_add=0, final_add=0, on_hit=None, names=None):
    """추가 일방 공격 한 번: 앞면 확률은 정신력대로, 위력 = 기본 + 앞면 코인 합 + 최종 보정, 코인마다 위력 x mult 피해.
    데이터의 코인 적중 부여(GiveBuffOnSucceedAttack, 앞뒷면 꼬리표 따름)는 대상에게 준다 (기본 키워드, 그 밖은 names 로 장부 이름을 준 것만).
    on_hit(cx, i, head) 는 코인마다 더 할 일 (돌려준 수는 피해). 돌려주는 값은 직접 피해."""
    if not skill or not mult:
        return 0.0
    me, tg, r = cx.me, cx.tg, cx.rnd
    neg = (skill["coins"][0].get("op") or "ADD") != "ADD"
    power = skill["base_power"] + final_add
    dmg = 0.0
    for i, c in enumerate(skill["coins"]):
        head = r.random() < heads_p(me.sp)
        if head:
            cp = abs(c["power"]) + coin_add
            power += -cp if neg else cp
        dmg += max(0, power) * mult
        for b in skill.get("buffs") or ():
            if b["when"] != f"coin{i + 1}" or b["side"] != "enemy" or b["potency"] < 0 or b["count"] < 0:
                continue
            sc = b["script"]
            if ("Head" in sc and not head) or ("Tail" in sc and head) or "Critical" in sc or "If" in sc:
                continue
            k = b["keyword"] if b["keyword"] in KW5 else (names or {}).get(b["keyword"])
            if k:
                tg.add(k, b["potency"], b["count"])
        if on_hit:
            dmg += on_hit(cx, i, head) or 0.0
    return dmg


_SK = {}


def skill_of(sid):
    """데이터(identities.json)에서 스킬 하나 (추가 스킬 포함). 훅은 인격을 받지 않아 직접 읽는다."""
    if not _SK:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
                for i_ in json.load(f):
                    for s_ in i_["skills"] + (i_.get("extra_skills") or []) + (i_.get("defense_skills") or []):
                        _SK[s_["id"]] = s_
        except (OSError, ValueError):
            pass
    return _SK.get(sid)


def TEXT(ident):
    line = f"[사용전] 자신의 [{TAT}]이 15 이상이면, '{EXEC}'로 발동됨"
    for s in ident["skills"]:
        if s["id"] in BASE and line not in s["desc_kr"]:
            s["desc_kr"] = line + "\n" + s["desc_kr"]
    return ident


def setup(cx):
    cx.mem["pend"] = 0


def turn_start(cx):
    cx.mem["pend"] = min(CAP_GAIN, resonance(cx.rnd))   # 전투 시작 획득: 변환 판정 뒤(스킬 사용 때) 넣는다


def _gain(cx):
    if cx.mem.get("pend"):
        cx.me.add(TAT, cx.mem["pend"])
        cx.mem["pend"] = 0


def skill_use(cx, skill):
    _gain(cx)


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] in (BASE[0], KICK):
        note_mult(cx, skill, "kick")
    note_mult(cx, skill)
    n = min(MARK_CAP, cx.tg.get(MARK))
    return (cx.me.state.get("_hit") or 0) * MARK_PCT * n if n else 0.0


def turn_end(cx):
    _gain(cx)   # 패닉·흐트러짐으로 스킬을 못 쓴 턴에도 전투 시작 획득은 있다
    if not cx.hurt:
        return 0.0
    cx.tg.add(MARK, 1)
    cx.me.add(LEDGER, 1)
    if getattr(cx.me, "stg", 0) > 0:
        return 0.0   # 흐트러진 동안은 반격하지 못한다
    kick = skill_of(KICK)
    mult = cx.mem.get("kick") or cx.mem.get("mult")
    if kick is None or not mult:
        return 0.0
    tg = cx.tg
    coin_add = 1 if tg.get("Combustion") + tg.get("Laceration") >= 6 else 0
    final_add = 1 if tg.get("앙갚음 대상") else 0
    n = min(MARK_CAP, tg.get(MARK))
    d = one_sided(cx, kick, mult * (1 + MARK_PCT * n), coin_add, final_add)
    if final_add:
        cx.me.sp = min(45, cx.me.sp + 3)   # 코인1 '- [앙갚음 대상]이면 정신력 3 회복'
    return d
