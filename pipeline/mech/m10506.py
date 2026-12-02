"""R사 제 4무리 코뿔소팀 뫼르소: 패시브 '턴 종료 시 충전 횟수 5당 다음 턴의 속도 최대 값 +2 (최대 6)'."""
import random

NOTE = ("패시브: 턴 종료 시 [충전] 횟수 5당 다음 턴의 속도 최댓값 +2 (최대 6). 공통 규칙은 속도 최댓값 증가를 읽지 않아 "
        "'속도가 7 이상이면' 줄이 한 번도 채워지지 않았다 (기본 속도 3~5). -> 턴 종료의 [충전] 횟수로 다음 턴 속도를 3~(5 + 증가)에서 다시 굴린다 "
        "(신속·속박은 공통 규칙과 같이 더하고 뺀다, 따로 굴린 난수). 서포트 패시브(충전 횟수가 가장 높은 아군의 속도 최댓값 +1)는 팀원 몫이라 넣지 않는다")
LO, HI = 3, 5


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))


def turn_start(cx):
    b = cx.mem.get("bonus", 0)
    if b:
        u = cx.me
        u.state["속도"] = cx.mem["r"].randint(LO, HI + b) + u.get("신속") - u.get("속박")


def turn_end(cx):
    cx.mem["bonus"] = min(6, 2 * (cx.me.get("Charge", True) // 5))
