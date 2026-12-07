"""밤의 송곳 카피타노 그레고르: [상처] -> [깊은 상처] -> [치명적인 상처] 사슬과 특수 진동 [진동 - 과다출혈]."""
import re

NOTE = ("정의문의 효과 가운데 공통 규칙(def_life)이 읽는 것은 [상처] '턴 종료 시 다음 턴에 속박 1', [깊은 상처]·[치명적인 상처] '턴 종료 시 1 감소' 뿐이었다 "
        "(2026-12-07 그레고르 점검). 스크립트가 나머지를 낸다: "
        "(1) [상처](최댓값 2)가 턴 종료 시 2 면 다음 턴 시작에 [깊은 상처](기본값 3)로 변환. [깊은 상처]·[치명적인 상처]가 있으면 [상처]를 얻지 못한다. "
        "(2) 턴 종료 시 [깊은 상처]는 다음 턴에 (수치 - 1), [치명적인 상처]는 수치만큼 대상에게 [속박]. "
        "(3) '밤의 송곳' 4코인 '다음 턴에 대상의 [깊은 상처]를 [치명적인 상처]로 변환' (남은 수치 그대로). "
        "(4) 진동 폭발마다 [깊은 상처]면 대상 [출혈] 횟수 +1, [치명적인 상처]면 +3 (턴당 2회). "
        "(5) [진동 - 과다출혈]로 [진폭 변환]된 뒤의 진동 폭발: (진동 위력 + 출혈 위력)/2 만큼 피해(키워드 피해로 센다)와 대상 [출혈] 횟수 1 감소. "
        "변환된 진동은 대상 [진동]이 사라질 때까지 과다출혈로 본다 (공통 규칙의 표식은 한 턴 뒤 사라진다). "
        "진동 폭발은 코인 줄의 '[진동 폭발]'(조건 '[속박]이 있으면'은 대상 [속박]으로 판정)과 스킬의 '[합 승리시] … [진동 폭발]'(합 승리 뒤 첫 코인에서)로 센다. "
        "'엑시큐션' -> '밤의 송곳' 발동('대신' 줄)과 '메르체'는 공통 규칙·직접 읽은 보정 몫")
W, DW, FW = "상처", "깊은 상처", "치명적인 상처"
SOURCES = {"tg": {DW, FW}}
NIGHT = 1121306
BURST_LIMIT = 2
_CACHE = {}


def _bursts(skill):
    """(코인별 [(조건 자원 또는 None)], 합 승리 진동 폭발 수) — 설명문에서 한 번만 센다."""
    k = skill["id"]
    if k not in _CACHE:
        coins = []
        for c_ in skill.get("coins") or ():
            row = []
            for l_ in c_.get("desc_kr") or ():
                if "진동 폭발" in l_ and "진폭 변환" not in l_:
                    m = re.search(r"\[(속박)\]이 있으면", l_)
                    row.append(m.group(1) if m else None)
            coins.append(row)
        won = sum(1 for l_ in (skill.get("desc_kr") or "").split("\n") if l_.startswith("[합 승리시]") and "진동 폭발" in l_)
        _CACHE[k] = (coins, won)
    return _CACHE[k]


def setup(cx):
    cx.mem.update(bleedvib=False, deep=False, fatal=False, n=0, vibp=0)


def turn_start(cx):
    t = cx.tg
    cx.mem["n"] = 0
    if cx.mem.pop("deep", False) and not (t.get(DW) or t.get(FW)):
        t.st.pop(W, None)
        t.add(DW, 3)
    if cx.mem.pop("fatal", False) and t.get(DW):
        v = t.get(DW)
        t.st.pop(DW, None)
        t.add(FW, v)
    if not t.get("Vibration"):
        cx.mem["bleedvib"] = False
    cx.mem["vibp"] = t.get("Vibration")


def _burst(cx):
    """진동 폭발 한 번 뒤: 상처 사슬의 [출혈] 횟수, 과다출혈 피해."""
    t = cx.tg
    if cx.mem["n"] < BURST_LIMIT and (t.get(FW) or t.get(DW)):
        t.add("Laceration", 0, 3 if t.get(FW) else 1)
        cx.mem["n"] += 1
    if cx.mem["bleedvib"]:
        cx.kw += (max(t.get("Vibration"), cx.mem["vibp"]) + t.get("Laceration")) / 2
        t.tick("Laceration")


def coin_hit(cx, skill, i, head, crit):
    t = cx.tg
    if t.get(DW) or t.get(FW):
        t.st.pop(W, None)
    coins, won = _bursts(skill)
    for l_ in (skill["coins"][i].get("desc_kr") or ()) if i < len(skill["coins"]) else ():
        if "진폭 변환" in l_ and "과다출혈" in l_:
            cx.mem["bleedvib"] = True
    n = 0
    if i == 0 and cx.won:
        n += won
    if i < len(coins):
        n += sum(1 for c_ in coins[i] if c_ is None or t.get(c_))
    if n and (t.get("Vibration") or cx.mem["vibp"]):
        for _ in range(n):
            _burst(cx)
    if skill["id"] == NIGHT and i == 3 and t.get(DW):
        cx.mem["fatal"] = True
    cx.mem["vibp"] = t.get("Vibration")


def turn_end(cx):
    t = cx.tg
    if t.get(DW) or t.get(FW):
        t.st.pop(W, None)
    if t.get(W) >= 2:
        cx.mem["deep"] = True
    if t.get(DW) > 1:
        t.add("속박", t.get(DW) - 1, nxt=True)
    if t.get(FW):
        t.add("속박", t.get(FW), nxt=True)
