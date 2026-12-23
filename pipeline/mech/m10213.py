"""동부 시 협회 3과 파우스트: [화살 - 시] (섬궁 저격으로 소모) -> S2·S3 "소모한 [화살 - 시] 1당 피해량 +11% (최대 44%)"."""
import json
import os
import random

NOTE = ("[화살 - 시](최솟값 0, 최댓값 4)는 데이터 initBuffList 로 4 를 가지고 시작한다 (공통 규칙의 '(데이터) … 가지고 시작' 이벤트가 이미 넣는다). "
        "소모는 '섬궁' 코인 적중 때만: 대상에게 [박힌 화살] 1 부여에 성공하면 [화살 - 시] 1 감소 (대상 하나라 화살이 1 이상이면 늘 성공). "
        "[박힌 화살]은 대상 사망·퇴각·해제 때 화살로 돌아오지만 보스는 8턴 안에 죽지 않아 돌아오지 않는다. "
        "S2·S3 의 '소모한 [화살 - 시]'는 그 스킬의 소모가 아니라 지금까지 쏜 화살 = 4 - 남은 [화살 - 시] (S2·S3 는 화살을 쓰지 않는다, 최대 44% = 4발). "
        "섬궁은 [저격 자세]에서만 나가고 [저격 자세]는 수비 '궁도[弓刀] 전개'를 쓴 턴 종료에 얻으므로 빨라야 2번째 턴. "
        "가정: 시뮬은 수비·섬궁을 쓰지 않으므로 섬궁이 기본 스킬을 대신하는 비율을 score.py 의 섬궁 대체 가정(config extra_swap_rate, 0.15)과 같게 두고 "
        "2번째 턴부터 턴마다 그 확률로 섬궁 1발을 쏜 것으로 본다. 섬궁 피해는 score.py 가 따로 더하므로 여기서는 화살 수만 바꾼다. "
        "조작 슬롯 하나라 섬궁은 그 턴 스킬을 대신하므로 쏜 화살은 다음 턴 스킬부터 센다. "
        "[박힌 화살] 대상 효과 (KR_Bufs ArrowInTheEyeFau, 2026-12-07 파우스트 점검): 턴 시작 시 대상 출혈 위력 +수치, 방어 레벨 -수치 (턴 시작마다 "
        "한 턴짜리 [방어 레벨 감소]로 다시 건다), 턴 종료 시 수치 2 이상이면 다음 턴 [취약] 1. "
        "패시브 '시노유미' 첫 줄 ([화살 - 시]가 4면 기본 공격 스킬로 [호흡] 위력을 얻을 때 [호흡] 횟수 +1, 전투당 3회; 화살이 3 이 될 때 초기화되지만 "
        "그 뒤로는 4 가 아니라 다시 켜지지 않음)은 상시 조건이라 이벤트로 안 돌던 것을 여기서 (S1 사용, S2 2코인, S3 1코인). "
        "둘째 줄 ([목표 조준] 2 이상 섬궁 뒤 참격 피해량 증가 2)은 시뮬 섬궁이 조준 1 로 쏘는 가정이라 넣지 않는다")
A, EYE, CAP = "화살 - 시", "박힌 화살", 4
STD_DEF = {EYE}
SOURCES = {"me": {A}}
# (제안 API) 스크립트가 "소모한 [X]" 값을 정하는 자원. sim 이 consumed 에 USED 를 더하고 cx.spent(이번 스킬 소모 장부)를 열어 줘야 판정된다
USED = {A}
BREATH_GAIN = {(1021301, None), (1021302, 1), (1021303, 0)}   # 기본 공격 스킬의 [호흡] 위력 얻음


def _rate():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return float(json.load(f)["assumptions"].get("extra_swap_rate", 0.15))
    except (OSError, ValueError, KeyError):
        return 0.15


P = _rate()


def setup(cx):
    # 섬궁 판정은 따로 굴린다: 공용 난수를 쓰면 다른 판정(크리티컬·공명 등)이 흔들린다. 씨앗은 공용 난수 상태에서 (소비 없이)
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))


def _shino(cx, sid, i):
    if (sid, i) in BREATH_GAIN and cx.me.get(A) >= CAP and cx.mem.get("shino", 0) < 3:
        cx.mem["shino"] = cx.mem.get("shino", 0) + 1
        cx.me.add("Breath", 0, 1)


def turn_start(cx):
    n = cx.mem.get(EYE, 0)
    if n:   # [박힌 화살]: 턴 시작 시 출혈 위력 +수치, 방어 레벨 -수치
        cx.tg.add("Laceration", n)
        cx.tg.add("방어 레벨 감소", n)


def skill_use(cx, skill):
    sp = getattr(cx, "spent", None)
    if sp is not None:
        sp[A] = CAP - cx.me.get(A)   # 지금까지 쏜 화살
    _shino(cx, skill.get("id"), None)


def coin_hit(cx, skill, i, head, crit):
    _shino(cx, skill.get("id"), i)
    return 0.0


def turn_end(cx):
    # 섬궁 1발: [저격 자세]는 앞 턴 수비로 얻으므로 2번째 턴(turn 1)부터
    if cx.turn >= 1 and cx.me.get(A) >= 1 and cx.mem["r"].random() < P:
        cx.me.spend(A, 1)
        cx.mem[EYE] = min(CAP, cx.mem.get(EYE, 0) + 1)
    if cx.mem.get(EYE, 0) >= 2:   # [박힌 화살] 2 이상: 다음 턴 [취약] 1
        cx.tg.add("취약", 1, nxt=True)
