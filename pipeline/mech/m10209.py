"""워더링하이츠 버틀러 파우스트: 대상의 [저택의 메아리] 정의 (침잠 부여 시 50% 확률로 침잠 횟수 +1) (2026-12-07 파우스트 점검)."""
import random

from mech import mansion as W

NOTE = ("[저택의 메아리] 정의 '스킬, 코인의 효과로 침잠 위력이나 횟수가 부여될 때, 50% 확률로 침잠 횟수 1 증가'는 대상에게 건 자원이라 "
        "공통 규칙(자기 자원 정의만 읽음)이 안 돌렸다. 메아리가 있는 동안 이 인격이 침잠을 주는 코인 "
        "(S1 2코인, S2 2코인, S3 1코인, S3 4코인)과 패시브 '합 승리 시 침잠 부여 (턴당 3회)'마다 50% 확률로 대상 침잠 횟수 +1. "
        "옛 kit_review 근거는 flow.py 가 읽은 이벤트판 정의(KR_Bufs 의 다른 항목)라 틀렸고, 정의는 KR_Bufs EchoOfMansion. "
        "'정신력이 없는 대상: 앞면 확률 -10%'는 보스가 정신력이 있다고 보고 넣지 않는다 (가정). 팀원이 주는 침잠에 붙는 횟수는 mansion.py (2026-12-23, 전에는 넣지 않음). "
        "패시브의 '메아리가 있으면 대신 3 부여'는 '대신' 줄이라 엔진 공통 원인 몫")
ECHO, SINK = "저택의 메아리", "Sinking"
SOURCES = {"tg": {ECHO}}
GIVES = {(1020901, 1), (1020902, 1), (1020903, 0), (1020903, 3)}


def _echo(cx):
    if cx.tg.get(ECHO) and cx.tg.get(SINK) and cx.mem["r"].random() < 0.5:
        cx.tg.add(SINK, 0, 1)


def setup(cx):
    W.setup(cx)
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))


def turn_start(cx):
    cx.mem["pw"] = 0
    W.turn_start(cx)


def coin_hit(cx, skill, i, head, crit):
    if (skill.get("id"), i) in GIVES:
        _echo(cx)
    return 0.0


def attack_end(cx, skill):
    if cx.mem.get("pw", 0) < 3:
        cx.mem["pw"] = cx.mem.get("pw", 0) + 1
        _echo(cx)
    return 0.0


turn_end = W.turn_end
