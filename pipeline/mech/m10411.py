"""흑수 - 묘 료슈: [주살【신속】] 정의 (S3 1코인·3코인 재사용 적중 시 부여).
정의: 기본값 3. 속도 10 이상인 공격자에게 맞아 [파열]이 발동될 때 1 감소하고 대상의 [파열] 횟수 1 증가.
0 이 되면 ([파열] 위력)만큼 탐식 피해를 받고 사라짐. 갱신되지 않음."""
from mech import heksu as H

NOTE = ("[주살【신속】] 정의(기본값 3, 속도 10 이상 공격자에게 [파열]이 발동될 때 1 감소·[파열] 횟수 +1, 0 이 되면 [파열] 위력만큼 탐식 피해): "
        "공통 규칙에는 정의가 없어 부여만 되고 아무 일도 없었다. 처음 받을 때 3 으로 두고(갱신 안 됨), 료슈의 이번 턴 속도가 10 이상인 코인 적중에서 "
        "[파열]이 발동되기 직전에 1 줄이고 [파열] 횟수 1 을 더한다. 0 이 되면 그 순간의 [파열] 위력을 키워드 피해로 더하고 지운다. "
        "팀원의 공격으로 줄어드는 몫은 heksu.py (2026-12-23, 전에는 모형 밖)")
SOURCES = {"tg": {"주살【신속】"}}
NAME = "주살【신속】"
BASE = 3


def setup(cx):
    H.setup(cx)
    tg, mem = cx.tg, cx.mem
    mem["left"] = 0
    add0 = tg.add

    def add(k, pot=0, cnt=0, nxt=False):
        if k == NAME:
            if mem["left"] > 0:
                return None   # 갱신되지 않음
            mem["left"] = BASE
            mem["given"] = mem.get("given", 0) + 1
        return add0(k, pot, cnt, nxt)
    tg.add = add


def coin_hit(cx, skill, i, head, crit):
    me, tg, mem = cx.me, cx.tg, cx.mem
    if mem.get("left", 0) <= 0 or NAME not in tg.st:
        return None
    if me.state.get("속도", 0) < 10 or not tg.get("Burst"):
        return None
    mem["left"] -= 1
    tg.add("Burst", 0, 1)
    if mem["left"] <= 0:
        cx.kw += tg.get("Burst")
        tg.st.pop(NAME, None)
        tg.next.pop(NAME, None)
        mem["pops"] = mem.get("pops", 0) + 1
    return None


def _mates(cx, n):
    if cx.mem["left"] and NAME in cx.tg.st:
        cx.mem["left"] = H.mates(cx, n, cx.mem["left"])
        if not cx.mem["left"]:
            cx.tg.st.pop(NAME, None)
            cx.tg.next.pop(NAME, None)


def turn_start(cx):
    _mates(cx, cx.me.state["먼저 치는 팀원"])


def turn_end(cx):
    _mates(cx, cx.team["n"] - cx.me.state["먼저 치는 팀원"])
