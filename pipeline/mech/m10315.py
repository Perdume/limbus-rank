"""르누아르 브랜드 매니저 돈키호테: [약속된 못] 부여 시 [보존] 소모 -> 누적 소모 10당 [보존] 위력 1."""
import json
import os

NOTE = ("패시브 '말레우스 프로미시오니스': 스킬 효과로 [약속된 못] 부여 시 [보존] 횟수가 12 이상이면 부여량 +1·횟수 4 소모, "
        "12 미만이면 2 소모, 2 미만이면 못을 주지 않음. 누적 소모 10당 [보존] 위력 1 (시작 위력 1, 3이 되려면 누적 20). "
        "공용 규칙은 이 패시브 줄을 '상시' 시점으로 읽어 돌리지 않으므로 소모도 위력 획득도 없었다. "
        "못을 주는 것은 S2·S3 첫 코인 적중과 '심판!' (다른 르누아르 아군이 공격하기 전 일방 공격, 턴당 1회, 코인 1개). "
        "가정: '심판!'은 턴마다 assumptions.extra_auto_rate (0.3, 점수의 자동 추가 공격 발동률과 같은 값) 확률로 나가고, "
        "반은 내 스킬 전, 반은 내 스킬 뒤. 심판!의 피해·[진동] 4 는 점수의 extra_rot_dmg 몫이라 여기서는 못 부여와 [보존] 소모만 본다. "
        "시작 횟수 중복, S1 '자신과 … 1명의 [충전] 횟수 4', 팀원 [충전] 공급의 [보존] 전환은 공통 규칙이 처리한다")
P, N = "보존", "약속된 못"


def _auto_rate():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return float(json.load(f)["assumptions"].get("extra_auto_rate", 0.3))
    except (OSError, ValueError, KeyError):
        return 0.3


AUTO = _auto_rate()
SOURCES = {"me": {P}}
_NAIL = {}   # 스킬 id -> 못을 주는 코인 번호


def _nail_coins(skill):
    sid = skill["id"]
    if sid not in _NAIL:
        _NAIL[sid] = {i for i, c in enumerate(skill.get("coins") or ())
                      if any("[약속된 못] 1 부여" in d for d in c.get("desc_kr") or ())}
    return _NAIL[sid]


def _give_nail(cx, given):
    """스킬 효과로 못 부여 한 번. given: 공용 규칙(코인 설명문 이벤트)이 이미 대상에게 준 못 1."""
    u = cx.me
    cnt = u.get(P, True)
    if cnt >= 12:
        use = 4
        cx.tg.add(N, 1 if given else 2)
    elif cnt >= 2:
        use = 2
        if not given:
            cx.tg.add(N, 1)
    else:
        if given:
            cx.tg.spend(N, 1)   # 부족하면 못을 주지 않음
        return
    u.spend(P, use, True)
    # 누적 소모 10당 [보존] 위력 1 (시뮬 본체의 누적 장부는 이 소모를 보지 못하므로 여기서 센다)
    cx.mem["cum"] = cx.mem.get("cum", 0) + use
    while cx.mem["cum"] >= 10:
        cx.mem["cum"] -= 10
        u.add(P, 1, 0)


def turn_start(cx):
    r = cx.rnd.random()
    cx.mem["judge"] = None if r >= AUTO else ("pre" if cx.rnd.random() < 0.5 else "post")


def skill_use(cx, skill):
    if cx.mem.get("judge") == "pre":   # 르누아르 아군이 나보다 먼저 공격: 심판!이 내 스킬 전
        _give_nail(cx, False)


def coin_hit(cx, skill, i, head, crit):
    if i in _nail_coins(skill):
        _give_nail(cx, True)


def turn_end(cx):
    if cx.mem.get("judge") == "post":
        _give_nail(cx, False)
