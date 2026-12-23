"""T사 징수직 직원 셋 (10309 돈키호테, 10909 로쟈, 11113 오티스)이 함께 쓰는 [시간 대여]·[시간 유예] (2026-12-23).

정의 원문 (sources/story-data/kr/KR_BattleKeywords.json):
  [시간 대여] TimeRentalTwoPersonality: 턴 종료 시 횟수 2 이상이면 다음 턴에 신속·합 위력 증가·취약을 (횟수 - 1)만큼, 횟수 1 이면 다음 턴에 속박을 (위력 - 1) x 2 만큼 얻음.
    그 뒤 위력 1 증가, 횟수 1 감소.
  [시간 유예] TimeSuspend: 있는 동안 모든 피해를 받지 않고 저장함. 전투 종료 시 횟수가 1 이면 저장된 피해량의 (100 + 위력 x 15)%만큼 나태 피해, 위력만큼 진동 폭발.
    턴 종료 시 위력 1 증가, 횟수 1 감소. 이미 있는 대상에게 다시 부여하면 그 효과가 즉시 발동하고 해제.
"[시간 유예] 2 부여" 는 데이터가 횟수 2 (위력 1): 건 턴의 남은 피해와 다음 턴 피해를 저장했다가 다음 턴 끝에 130% + 진동 폭발 2회.

모형:
- 저장된 피해의 100% 는 이미 센 피해라 늘어난 몫 (위력 x 15%)만 더한다. 자기 피해 몫은 cx.kw, 팀원 피해 몫(먼저 치는 팀원·나중에 치는 팀원 x 턴당 피해)은 팀 기여 cx.sup.
- [진동 폭발] 은 다른 스크립트처럼 진동 위력의 절반 (흐트러짐 문턱은 옮기지 않음).
- [시간 대여]는 수비 스킬로만 얻는다. 시뮬은 수비를 쓰지 않으므로 섬궁(10213)·눈물로 벼려낸 검(10913)과 같은 config extra_swap_rate (0.15) 확률로 턴 종료에 얻고 그 턴 공격은 그대로 둔다.
- 넣지 않음: 속박이 신속보다 많을 때 [시간 대여] 해제와 흐트러짐 (적이 거는 속박은 모형 밖).
"""
import json
import os
import random

LEND, SUSP = "시간 대여", "시간 유예"
SOURCES = {"me": {LEND}, "tg": {SUSP}}
OWNS = {SUSP}   # 부여는 여기서 (설명문은 위력 2, 데이터는 횟수 2: 횟수 2 로 주어 다음 턴 합까지 남게)


def _rate():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return float(json.load(f)["assumptions"].get("extra_swap_rate", 0.15))
    except (OSError, ValueError, KeyError):
        return 0.15


P_DEF = _rate()


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다


def _held(cx):
    """저장 장부 [건 때까지의 자기 피해, 저장한 팀원 피해]. 여기서 걸지 않은 [시간 유예]는 처음 본 때부터 센다."""
    return cx.mem.setdefault("held", [cx.total(), 0.0])


def _store(cx, mates):
    if cx.tg.st.get(SUSP):
        _held(cx)[1] += mates * cx.team["hit"]


def _release(cx):
    potency = cx.tg.st.pop(SUSP)[0]
    own0, team = _held(cx)
    del cx.mem["held"]
    cx.kw += (cx.total() - own0) * 0.15 * potency + 0.5 * potency * cx.tg.get("Vibration")
    cx.sup += team * 0.15 * potency


def suspend(cx):
    """[시간 유예] 2 부여."""
    if cx.tg.st.get(SUSP):
        _release(cx)
    else:
        cx.tg.st[SUSP] = [1, 2]
        cx.mem["held"] = [cx.total(), 0.0]


def _tick(u, k):
    v = u.st.get(k)
    if v:
        v[0] += 1
        v[1] -= 1
        if v[1] <= 0:
            u.st.pop(k, None)


def turn_start(cx):
    _store(cx, cx.me.state["먼저 치는 팀원"])


def turn_end(cx, lent):
    """lent: 수비 스킬이 주는 [시간 대여] 횟수."""
    me, tg = cx.me, cx.tg
    _store(cx, cx.team["n"] - me.state["먼저 치는 팀원"])
    if tg.st.get(SUSP, (0, 0))[1] == 1:
        _release(cx)
    v = me.st.get(LEND)
    if v and v[1] >= 2:
        for k in ("신속", "합 위력 증가", "취약"):
            me.add(k, v[1] - 1, nxt=True)
    elif v:
        me.add("속박", (v[0] - 1) * 2, nxt=True)
    _tick(me, LEND)
    _tick(tg, SUSP)
    if not v and cx.mem["r"].random() < P_DEF:
        me.st[LEND] = [1, lent]
