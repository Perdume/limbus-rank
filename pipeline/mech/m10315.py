"""르누아르 브랜드 매니저 돈키호테: [약속된 못] 부여 시 [보존] 소모 -> 누적 소모 10당 [보존] 위력 1."""
import json
import os

NOTE = ("패시브 '말레우스 프로미시오니스': 스킬 효과로 [약속된 못] 부여 시 [보존] 횟수가 12 이상이면 부여량 +1·횟수 4 소모, "
        "12 미만이면 2 소모, 2 미만이면 못을 주지 않음. 누적 소모 10당 [보존] 위력 1 (시작 위력 1, 3이 되려면 누적 20). "
        "공용 규칙은 이 패시브 줄을 '상시' 시점으로 읽어 돌리지 않으므로 소모도 위력 획득도 없었다. "
        "못을 주는 것은 S2·S3 첫 코인 적중과 '심판!' (다른 르누아르 아군이 공격하기 전 일방 공격, 턴당 1회, 코인 1개). "
        "가정: '심판!'은 턴마다 assumptions.extra_auto_rate (0.3, 점수의 자동 추가 공격 발동률과 같은 값) 확률로 나가고, "
        "반은 내 스킬 전, 반은 내 스킬 뒤. 심판!의 피해·[진동] 4 는 점수의 extra_rot_dmg 몫이라 여기서는 못 부여와 [보존] 소모만 본다. "
        "시작 횟수 중복, S1 '자신과 … 1명의 [충전] 횟수 4', 팀원 [충전] 공급의 [보존] 전환은 공통 규칙이 처리한다. "
        "2026-12-07 돈키호테 점검으로 더함: "
        "① 패시브 '검은 언약' '기본 공격 스킬로 메인 타겟에게 가하는 피해량 +(자신의 [보존] 위력 x 6)% (최대 30%)'를 공통 규칙이 못 읽어 "
        "점수의 psv_dmg 30 이 '늘 더하는 남는 몫'으로 매번 +30% 붙었다. '자신의 [보존] 1당 피해량 +6% (최대 30%)'로 고쳐 쓴다. "
        "② 패시브 '기본 스킬 1/2/3의 합 위력 +1/+2/+3' ([보존 신역] 보유 시)을 공통 규칙이 스킬 1 의 +1 로만 읽었다. 스킬별 세 줄로 나눈다. "
        "③ 패시브 '기본 스킬의 마지막 코인 시작 시 (자신의 [보존] 위력 + 대상의 [약속된 못]/2)만큼 해당 코인의 최종 위력이 증가함 (최대 5)': "
        "기본 스킬 1~3 의 마지막 코인 줄 '(식)만큼 최종 위력이 증가 (최대 5)'로 옮긴다 (코인 단위 위력은 엔진 공통 수정이 쓴다). "
        "④ [보존 신역] 정의 (자신이 보유, 효과는 적·아군에게): '르누아르 소속 아군 공격 레벨 +(돈키호테의 보존 위력/3) (최대 2)'는 턴 시작 훅에서 "
        "[공격 레벨 증가](한 턴)로, '적이 충전 횟수 또는 특수 충전을 소모하는 스킬로 받는 피해량 +10% (르누아르 소속 아군 스킬이면 2배)'는 "
        "[약속된 못]을 주는 S2·S3 (패시브: 못을 주는 스킬은 [충전] 횟수를 소모하는 스킬로 취급)에 '[보존 신역]이 있으면 피해량 +20%' 줄로. "
        "⑤ [진동 - 보존] 정의 '진동 폭발 시 진동 위력의 (60 + 공격자의 특수 충전 x 8)%만큼 나태 피해 (최대 120%)'와 "
        "[약속된 못] 정의 '스킬 효과로 진동 폭발 시 수치 1당 나태 피해 1 (최대 10, 스킬당 1회)': 자신의 스킬 코인이 진동 폭발을 일으킨 뒤 "
        "코인 적중 훅에서 키워드 피해로 더한다 (팀원 진동 폭발은 팀 몫이라 뺀다)")
P, N = "보존", "약속된 못"
SANCT, CONV = "보존 신역", "진동 - 보존"
PSV_COV, OLD_COV = 1031511, "자신의 기본 공격 스킬로 메인 타겟에게 가하는 피해량 +(자신의 [보존] 위력 x 6)% (최대 30%)"
NEW_COV = "자신의 [보존] 1당 피해량 +6% (최대 30%)"
PSV_SANCT, OLD_SANCT = 1031504, "자신에게 [보존 신역]이 있으면, 기본 스킬 1/2/3의 합 위력 +1/+2/+3"
NEW_SANCT = "\n".join(f"자신에게 [보존 신역]이 있으면, 기본 스킬 {k}의 합 위력 +{k}" for k in (1, 2, 3))
OLD_LAST = "기본 스킬의 마지막 코인 시작 시 (자신의 [보존] 위력 + 대상의 [약속된 못]/2)만큼 해당 코인의 최종 위력이 증가함 (최대 5)"
NEW_LAST = "(자신의 [보존] + 대상의 [약속된 못]/2)만큼 최종 위력이 증가 (최대 5)"
SANCT_DMG = "자신에게 [보존 신역]이 있으면, 피해량 +20%"
NAIL_SKILLS = (1031502, 1031503)


def _auto_rate():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return float(json.load(f)["assumptions"].get("extra_auto_rate", 0.3))
    except (OSError, ValueError, KeyError):
        return 0.3


AUTO = _auto_rate()
SOURCES = {"me": {P}}
# 패시브 "이 효과로 인해서 [약속된 못]을 부여하는 스킬이 [충전] 횟수를 소모하는 스킬로 취급됨": 기프트의 "[충전] 횟수 또는 특수 충전을
# 소모하는 스킬" 조건(관절·배터리·서보모터·쥬얼, 한 잔 더!, 제 5종 등)이 S2·S3 를 그렇게 보게 (2026-12-11, 전에는 태그가 없어 0)
GIFT_TAGS = {sid: {"충전소모"} for sid in NAIL_SKILLS}
_NAIL = {}   # 스킬 id -> 못을 주는 코인 번호


def _nail_coins(skill):
    sid = skill["id"]
    if sid not in _NAIL:
        _NAIL[sid] = {i for i, c in enumerate(skill.get("coins") or ())
                      if any("[약속된 못] 1 부여" in d for d in c.get("desc_kr") or ())}
    return _NAIL[sid]


def _give_nail(cx, given, skill_hit=False):
    """스킬 효과로 못 부여 한 번. given: 공용 규칙(코인 설명문 이벤트)이 이미 대상에게 준 못 1.
    skill_hit: 이 스킬의 코인 적중으로 준 못. 그때 소모한 [보존] 횟수는 이번 스킬 소모 장부(cx.spent)에 적는다:
    기프트가 "그 스킬로 소모한 [충전] 횟수와 특수 충전"·누적 소모로 읽는다 (2026-12-11, 전에는 장부에 없어 0). '심판!'(따로 하는 일방 공격)은 적지 않는다."""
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
    if skill_hit and getattr(cx, "spent", None) is not None:
        cx.spent[P] = cx.spent.get(P, 0) + use
    # 누적 소모 10당 [보존] 위력 1 (시뮬 본체의 누적 장부는 이 소모를 보지 못하므로 여기서 센다)
    cx.mem["cum"] = cx.mem.get("cum", 0) + use
    while cx.mem["cum"] >= 10:
        cx.mem["cum"] -= 10
        u.add(P, 1, 0)


def TEXT(ident):
    for p in ident["passives"]:
        if p["id"] == PSV_COV:
            p["desc_kr"] = p["desc_kr"].replace(OLD_COV, NEW_COV)
        if p["id"] == PSV_SANCT:
            p["desc_kr"] = p["desc_kr"].replace(OLD_SANCT, NEW_SANCT).replace(OLD_LAST + "\n", "").replace(OLD_LAST, "")
    for s in ident["skills"]:
        if (s.get("slot") or "")[:1] == "S" and s["coins"]:
            s["coins"][-1]["desc_kr"] = list(s["coins"][-1]["desc_kr"]) + [NEW_LAST]
        if s["id"] in NAIL_SKILLS:
            s["desc_kr"] = s["desc_kr"] + "\n" + SANCT_DMG


_BURST = {}   # (스킬 id, 코인 번호) -> [(조건 못 수 또는 None)]: 이 코인이 일으키는 진동 폭발


def _bursts(skill, i):
    k = (skill["id"], i)
    if k not in _BURST:
        import re
        out = []
        for d in (skill.get("coins") or [])[i]["desc_kr"] if i < len(skill.get("coins") or ()) else ():
            if "[진동 폭발]" in d or "진동 폭발" in d and "발동" not in d:
                m = re.search(r"대상의 \[약속된 못\]이 (\d+) 이상이면", d)
                out.append(int(m.group(1)) if m else None)
        _BURST[k] = out
    return _BURST[k]


def turn_start(cx):
    lv = min(2, cx.me.get(P) // 3) if cx.me.get(SANCT) else 0
    if lv:
        cx.me.add("공격 레벨 증가", lv)
    cx.mem["nail_dmg"] = set()
    r = cx.rnd.random()
    cx.mem["judge"] = None if r >= AUTO else ("pre" if cx.rnd.random() < 0.5 else "post")


def skill_use(cx, skill):
    if cx.mem.get("judge") == "pre":   # 르누아르 아군이 나보다 먼저 공격: 심판!이 내 스킬 전
        _give_nail(cx, False)


def coin_hit(cx, skill, i, head, crit):
    if i in _nail_coins(skill):
        _give_nail(cx, True, skill_hit=True)
    for need in _bursts(skill, i):
        if need is not None and cx.tg.get(N) < need:
            continue
        if cx.tg.get(CONV):   # [진동 - 보존]: 진동 위력의 (60 + 보존 위력 x 8)% (최대 120%)
            cx.kw += cx.tg.get("Vibration") * min(1.2, 0.6 + 0.08 * cx.me.get(P))
        if cx.tg.get(N) and skill["id"] not in cx.mem.setdefault("nail_dmg", set()):   # [약속된 못]: 스킬당 1회, 수치 1당 1 (최대 10)
            cx.mem["nail_dmg"].add(skill["id"])
            cx.kw += min(10, cx.tg.get(N))


def turn_end(cx):
    if cx.mem.get("judge") == "post":
        _give_nail(cx, False)
