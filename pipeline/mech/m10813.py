"""정사무소 대표 이스마엘: [광【光】]·'짝패'·'코오쟌' (패시브 '코이코이', 2026-12-07 인격별 미반영 점검)."""
import json
import os

NOTE = ("[광【光】] 정의: 위력 0~5, 횟수 0~3, '턴 시작 시 위력당 [공격 레벨 증가] 1 얻음', '턴 시작 시 횟수 1 감소'. "
        "패시브 '코이코이': 턴 시작시 [광]이 없으면 위력 0·횟수 3 으로 얻고 (얻은 턴에는 줄지 않음, 가정), '짝패'가 없으면 무작위 짝패를 얻는다. "
        "이번 턴 스킬(시뮬은 한 턴에 스킬 하나라 가장 왼쪽 슬롯 스킬로 본다, 가정)을 쓰면: '사쿠라센'이면 [광] 위력 1, "
        "스킬 죄악 속성이 짝패와 같으면 [광] 위력 1, 이전 턴에도 같았으면 1 더, 적중 시 [진동 폭발] 1회와 대상 [진동] 횟수 1 감소 (스킬당 한 번, 가정), "
        "다음 턴 짝패는 이번 스킬 것 (송학=분노 S1 기본 위력 +2, 억새=나태 S2 +1, 청벚꽃=우울 S3 +1, 정의 효과는 공통 규칙이 읽는다). "
        "스킬 종료 시 [광] 위력 5 또는 횟수 0 이면 '코오쟌' 발동: [광] 3 미만이면 취소되고 다음 턴 [공격 위력 증가] 2, "
        "3 이상이면 합 없이 코인(기본 4, 코인 +5) 하나를 ([광]-1)번 재사용 (최대 4), [광] 1당 피해량 +10%, 4 이상이면 기본 위력 +1, "
        "적중마다 대상 [진동]·[침잠] 횟수 1, 앞면이면 [방어 레벨 감소] 1 (바로 다음 코인부터), 5면 마지막 코인에 [진동 폭발] 2회와 진동 횟수 1 감소. "
        "발동 뒤 [광] 소멸, 다음 턴 짝패는 무작위. 코오쟌 피해는 시뮬 피해식(위력 x 레벨 항 x 피해량, 흐트러진 보스면 내성 x2)을 따라 스크립트가 직접 센다 "
        "(가정: 흐트러짐 단계는 1, 크리티컬 없음, 기프트·패시브 피해량은 빼고 공용 버프 피해량·취약만). 코오쟌·짝패 변경으로 얻는 E.G.O 자원은 시뮬 밖")
L = "광【光】"
PAIRS = {"분노": "짝패 - 송학", "나태": "짝패 - 억새", "우울": "짝패 - 청벚꽃"}
SOURCES = {"me": {L, *PAIRS.values()}}
OWNS = {L, *PAIRS.values()}
SAKURA = 1081303
KOJ = 1081305
NOTE += (" / 2026-12-11 Gemini 대조: 패시브 '낱장치기'의 '사기 저하 또는 패닉 상태인 적에게 가하는 피해량 +10%'를 공통 규칙이 조건 없이 늘 켰다 "
         "(패시브 규칙 최대치를 점수의 psv_dmg 에서 빼고 규칙이 늘 1 이라 +10% 상시). 시뮬의 보스는 정신력이 없어(엔진 공통 결정: [침잠]은 체력 피해) "
         "사기 저하·패닉이 되지 않으므로 0 이다. 줄을 지우면 psv_dmg(계산식 '조건 충족 최대치' 10%)가 그대로 남으므로, "
         "표준 적이면 늘 0 인 대상 조건(conds '대상이 <…>면', 적 종류)으로 바꿔 써서 규칙은 남기고 값은 0 이 되게 한다")
_PANIC = "사기 저하 또는 패닉 상태인 적에게 가하는 피해량 +10%"
_PANIC_AS = "대상이 <사기 저하·패닉 상태>면 피해량 +10%"


def TEXT(ident):
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(_PANIC_AS if x.strip() == _PANIC else x for x in p["desc_kr"].split("\n"))
    return ident


def _koj():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
            i = next(x for x in json.load(f) if x["id"] == 10813)
        s = next(s for s in i["skills"] + i.get("extra_skills", []) if s["id"] == KOJ)
        return s["base_power"], s["coins"][0]["power"], s.get("offense_correction") or 0, \
            [s["sin_kr"] for s in i["skills"] if s.get("deck_count")], [s["deck_count"] for s in i["skills"] if s.get("deck_count")]
    except (OSError, StopIteration, KeyError, IndexError, ValueError):
        return 4, 5, 5, ["분노", "나태", "우울"], [3, 2, 1]


KB, KC, KLV, SINS, DECK = _koj()


def _get(cx):
    return cx.mem.get("L")   # [위력, 횟수] 또는 None


def _put(cx, v):
    cx.mem["L"] = v
    if v is None:
        cx.me.st.pop(L, None)
    else:
        cx.me.st[L] = [v[0], 1]   # 고유 자원은 수치 하나: S3 '[광] 위력 1당 피해량 +10%' 가 위력을 읽는다


def _pair(cx, name):
    for p in PAIRS.values():
        cx.me.st.pop(p, None)
    if name:
        cx.me.st[name] = [1, 1]


def _rand_pair(cx):
    return PAIRS[cx.rnd.choices(SINS, weights=DECK)[0]]


def setup(cx):
    cx.mem.update(L=None, nxt=None, prev=False, s=None, burst=False)
    cx.me.st.pop(L, None)


def turn_start(cx):
    if cx.mem.get("nxt"):
        _pair(cx, cx.mem["nxt"])
        cx.mem["nxt"] = None
    elif not any(cx.me.get(p) for p in PAIRS.values()):
        _pair(cx, _rand_pair(cx))
    v = _get(cx)
    if v is None:
        _put(cx, [0, 3])
    else:
        if v[0]:
            cx.me.add("공격 레벨 증가", v[0])
        _put(cx, [v[0], max(0, v[1] - 1)])
    cx.mem["s"], cx.mem["burst"] = None, False


def skill_use(cx, skill):
    sin = skill.get("sin_kr")
    if sin not in PAIRS or not skill.get("deck_count"):
        return
    cx.mem["s"] = skill
    v = _get(cx) or [0, 3]
    g = 1 if skill["id"] == SAKURA else 0
    match = bool(cx.me.get(PAIRS[sin]))
    if match:
        g += 1 + (1 if cx.mem.get("prev") else 0)
        cx.mem["burst"] = True
    cx.mem["prev"] = match
    _put(cx, [min(5, v[0] + g), v[1]])
    cx.mem["nxt"] = PAIRS[sin]


def coin_hit(cx, skill, i, head, crit):
    if cx.mem.get("burst") and skill is cx.mem.get("s"):
        cx.mem["burst"] = False
        v = cx.tg.get("Vibration")
        if v:
            cx.kw += v * 0.5   # 시뮬의 진동 폭발 환산 (진동 위력의 절반을 피해로)
            cx.tg.tick("Vibration", 1)


def _dmg_mult(cx):
    me, tg = cx.me, cx.tg
    d = min(me.get("피해량 증가"), 10) * 0.1
    for k in ("취약", "참격 취약", "질투 취약"):
        d += min(tg.get(k), 10) * 0.1
    return d


def turn_end(cx):
    s = cx.mem.get("s")
    cx.mem["s"] = None
    v = _get(cx)
    if s is None or v is None or not (v[0] >= 5 or v[1] <= 0):
        return 0.0
    n = v[0]
    _put(cx, None)
    cx.mem["nxt"] = _rand_pair(cx)
    if n < 3:   # 스킬 취소, 다음 턴 [공격 위력 증가] 2
        cx.me.add("공격 위력 증가", 2, nxt=True)
        return 0.0
    me, tg = cx.me, cx.tg
    base = KB + (1 if n >= 4 else 0)
    dm = 1 + 0.1 * n + _dmg_mult(cx)
    total = 0.0
    hits = min(5, n)   # 코인 1개 + ([광] - 1)회 재사용 (최대 4)
    for k in range(hits):
        head = cx.rnd.random() < max(0.05, min(0.95, 0.5 + me.sp / 100))
        lvl = KLV + me.get("공격 레벨 증가") + tg.get("방어 레벨 감소")
        lf = 1 + lvl / (abs(lvl) + 25)
        d = (base + (KC if head else 0)) * lf * dm
        if tg.state.get("흐트러짐"):
            d *= 1 + 1.0 / lf
        total += d
        tg.add("Vibration", 0, 1)
        tg.add("Sinking", 0, 1)
        if head:
            tg.add("방어 레벨 감소", 1)
        for kw in ("Burst", "Sinking"):   # 코인 적중마다 대상 파열·침잠 발동 (시뮬과 같이)
            if tg.get(kw):
                cx.kw += tg.get(kw)
                tg.tick(kw)
        if n >= 5 and k == hits - 1:
            for _ in range(2):
                if tg.get("Vibration"):
                    cx.kw += tg.get("Vibration") * 0.5
            if tg.get("Vibration"):
                tg.tick("Vibration", 1)
    return total
