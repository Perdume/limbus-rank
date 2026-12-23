"""흑수 묘 둘 (10411 료슈, 11112 오티스)이 함께 쓰는 [주살【신속】]의 팀원 몫 (2026-12-23). 묘 필두 파우스트(10212)는 팀원을 직접 굴리는 자기 모형이 있다.

정의 원문 (sources/story-data/kr/KR_BattleKeywords-a1c9116.json BurstAgility): 기본값 3. 속도가 10 이상인 대상에게 공격 스킬로 피격되어 파열이 발동될 때 1 감소,
자신의 파열 횟수 1 증가. 0 이 될 때 (파열 위력)만큼 탐식 속성 피해를 받고 소멸.
모형: 먼저 치는 팀원은 턴 시작에, 나머지는 턴 종료에 한 번씩 공격하고, 팀원마다 P_FAST 확률로 속도 10 이상이다. 그 팀원의 적중마다 (대상에 [파열]이 있으면) 수치가 줄고
[파열] 횟수가 1 는다. 팀원이 터뜨린 피해는 팀 기여 cx.sup 으로.
"""
import random

P_FAST = 0.095   # 팀원 한 명이 속도 10 이상으로 공격할 비율: m10212 의 흑수 팀 모형(다른 흑수 8명 중 5명)을 3200턴 돌려 잰 값 (묘 0.35, 나머지 0~0.06)


def setup(cx):
    cx.mem["mates"] = random.Random(hash(cx.rnd.getstate()[1]) + 1)   # 공용 난수를 흔들지 않게 따로 굴린다


def mates(cx, n, left):
    """팀원 n 명이 공격한 뒤 남는 표식 수치."""
    tg, r, c = cx.tg, cx.mem["mates"], cx.team["coins"]
    for _ in range(n):
        if r.random() >= P_FAST:
            continue
        for _ in range(int(c) + (r.random() < c % 1)):
            if left and tg.get("Burst"):
                left -= 1
                tg.add("Burst", 0, 1)
                if not left:
                    cx.sup += tg.get("Burst")
    return left
