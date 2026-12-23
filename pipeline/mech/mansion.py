"""워더링하이츠 버틀러 둘 (10209 파우스트, 11108 오티스)이 함께 쓰는 [저택의 메아리]의 팀원 몫 (2026-12-23).

정의 원문 (sources/story-data/kr/KR_BattleKeywords.json EchoOfMansion): 스킬, 코인의 효과로 침잠 위력이나 횟수가 부여될 때, 50% 확률로 침잠 횟수 1 증가. 턴 종료 시 1 감소.
모형: 먼저 치는 팀원은 턴 시작에, 나머지는 턴 종료에 침잠을 준다. 메아리가 있으면 그 부여마다 반반으로 대상 [침잠] 횟수 +1.
"""
import random

ECHO, SINK = "저택의 메아리", "Sinking"
SAME_KW = 0.8   # 팀원 5명 중 침잠 인격 4명 (sim.measure_team_supply 의 팀 공급과 같은 가정)
GIVES = 1.83    # 침잠 인격 한 명이 한 턴에 대상에게 침잠을 주는 횟수: 32명을 시뮬(시행 40)로 재어 팀 공급처럼 많은 쪽 절반의 평균 (전체 평균 1.26)


def setup(cx):
    cx.mem["mates"] = random.Random(hash(cx.rnd.getstate()[1]) + 1)   # 공용 난수를 흔들지 않게 따로 굴린다


def _mates(cx, n):
    if not (cx.tg.get(ECHO) and cx.tg.get(SINK)):
        return
    r = cx.mem["mates"]
    gives = sum(int(GIVES) + (r.random() < GIVES % 1) for _ in range(n) if r.random() < SAME_KW)
    more = sum(r.random() < 0.5 for _ in range(gives))
    if more:
        cx.tg.add(SINK, 0, more)


def turn_start(cx):
    _mates(cx, cx.me.state["먼저 치는 팀원"])


def turn_end(cx):
    _mates(cx, cx.team["n"] - cx.me.state["먼저 치는 팀원"])
