"""흑수 - 묘 오티스: 패시브 흑수화[묘] 의 '[각력【묘】]당' 판정, [주살【신속】] 기본값 3·감소·폭발 (2026-12-07 사용자 "일단 각자 나눠서 수정해봐")."""
from mech import heksu as H

NOTE = ("패시브 '자신에게 [각력【묘】]가 있고 대상에게 [주살【신속】]이 있으면 [각력【묘】]당 가하는 피해량 +5% (최대 15%)' 는 "
        "'당' 앞을 대상의 주살 + 대상의 각력으로 읽어 늘 주살 수치(1)만큼 5% 였다: TEXT 로 '대상에게 [주살【신속】]이 있으면, "
        "자신의 [각력【묘】] 1당 피해량 +5% (최대 15%)' 로. "
        "[주살【신속】] 정의: 기본값 3, 갱신되지 않음, 속도 10 이상인 대상에게 공격 스킬로 피격되어 파열이 발동될 때 1 감소하고 자신의 파열 횟수 1 증가, "
        "0 이 되면 (파열 위력)만큼 탐식 피해를 받고 소멸. 시뮬은 데이터 부여(위력 1)만 하고 정의를 안 읽었다: 스크립트가 수치를 장부로 관리 "
        "(S3 C1 적중과 C3 재사용 적중에 없을 때만 3), 이 인격의 코인 적중으로 파열이 발동될 때(대상에 파열이 있고 자신의 속도 10 이상) 감소, "
        "폭발 피해는 키워드 피해로. 팀원의 파열 발동으로 줄어드는 몫은 heksu.py (2026-12-23, 전에는 넣지 않음)")
MARK = "주살【신속】"
LEG = "각력【묘】"
S3 = 1111203
SOURCES = {"tg": {MARK}}
_OLD = "자신에게 [각력【묘】]가 있고 대상에게 [주살【신속】]이 있으면 [각력【묘】]당 가하는 피해량 +5% (최대 15%)"
_NEW = "대상에게 [주살【신속】]이 있으면, 자신의 [각력【묘】] 1당 피해량 +5% (최대 15%)"


def TEXT(ident):
    for p in ident.get("passives") or ():
        p["desc_kr"] = "\n".join(_NEW if l.strip() == _OLD else l for l in p["desc_kr"].split("\n"))
    return ident


def setup(cx):
    H.setup(cx)
    cx.mem["ju"] = 0


def _sync(cx):
    cx.tg.st.pop(MARK, None)
    if cx.mem["ju"]:
        cx.tg.add(MARK, cx.mem["ju"])


def _mates(cx, n):
    cx.mem["ju"] = H.mates(cx, n, cx.mem["ju"])
    _sync(cx)


def turn_start(cx):
    _mates(cx, cx.me.state["먼저 치는 팀원"])


def turn_end(cx):
    _mates(cx, cx.team["n"] - cx.me.state["먼저 치는 팀원"])


def coin_hit(cx, skill, i, head, crit):
    tg = cx.tg
    if skill["id"] == S3 and (i == 0 or (i == 2 and cx.mem.get("re"))) and not cx.mem["ju"]:
        cx.mem["ju"] = 3
    if skill["id"] == S3 and i == 2:
        cx.mem["re"] = not cx.mem.get("re")   # 3코인은 첫 적중 다음 재사용 적중: 두 번째 적중에서 부여
    else:
        cx.mem["re"] = False if i == 0 else cx.mem.get("re")
    _sync(cx)   # 데이터 부여(위력 1)를 장부 값으로 되돌린다 (갱신되지 않음)
    if cx.mem["ju"] and tg.get("Burst") and (cx.me.state.get("속도") or 0) >= 10:
        cx.mem["ju"] -= 1
        tg.add("Burst", 0, 1)
        if not cx.mem["ju"]:
            cx.kw += tg.get("Burst")   # (파열 위력)만큼 탐식 속성 피해
        _sync(cx)
    return None
