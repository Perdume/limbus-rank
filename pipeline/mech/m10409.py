"""20구 유로지비 료슈: S2 3코인 자기 [진동] 횟수 -> 대상, 패시브 '제.지' 흐트러진 적 S1 추가 공격."""
from .extra_hit import hit

NOTE = ("S2 '압착 태엽 스패너' 3코인 '[적중시] 자신의 [진동] 횟수를 소모하여 소모한 [진동] 횟수만큼 대상의 [진동] 횟수 증가 (최대 5)': "
        "공통 규칙은 소모 이벤트 없이 '소모한 값'을 0 으로 읽어 옮기지도 줄이지도 않았다. TEXT 로 지우고 코인 적중 훅이 자기 [진동] 횟수를 최대 5 소모해 대상에 더한다. "
        "패시브 '제.지' '자신을 제외한 아군의 공격으로 흐트러짐 상태가 된 적을 스킬 1로 공격 (턴 당 1회), 이 효과로 쓰는 스킬 1은 코인 효과로 자신이 얻는 "
        "[진동] 횟수 +1, 마지막 코인 적중시 [진동 폭발]': 공통 규칙은 패시브가 부르는 추가 공격을 돌리지 않았다. "
        "시뮬 보스 체력 장부에서 턴 시작에 보스가 새로 흐트러져 있으면 (지난 턴엔 아니었으면) 그 턴 시작에 S1 '나사빠진 놈들'(데이터 위력)로 일방 공격한다 "
        "([사용시] 자기 [진동] 횟수 2, 1코인 대상 [진동] 횟수만큼 자기 [진동] 횟수 (최대 4) +1, 2코인 대상 [진동] 횟수 2). 흐트러진 보스 받는 피해 x2 가정. "
        "가정: 보스를 흐트러뜨린 공격이 아군의 것인지는 가리지 않는다 (팀 몫이 대부분). 진동 폭발의 흐트러짐 손상은 스크립트 공격에선 넣지 않는다")
S1, S2 = 1040901, 1040902
VIB = "Vibration"
MOVE_CAP = 5
MOVE_LINE = "자신의 [진동] 횟수를 소모하여 소모한 [진동] 횟수만큼 대상의 [진동] 횟수 증가"
DROP_P = ("자신을 제외한 아군의 공격으로 흐트러짐 상태가 된 적을 스킬 1로 공격함", "여러 적이 흐트러졌을 경우 체력이 가장 낮은 적",
          "이 효과로 스킬 1을 사용할 때 코인 효과로 자신이 얻는")
_SK = {}


def TEXT(ident):
    for s in ident["skills"]:
        _SK[s["id"]] = (s["base_power"], [c["power"] for c in s["coins"]], s.get("offense_correction") or 0)
        if s["id"] == S2:
            for c in s["coins"]:
                c["desc_kr"] = [x for x in c["desc_kr"] if MOVE_LINE not in x]
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if not any(d in x for d in DROP_P))
    return ident


def setup(cx):
    cx.mem["was_stg"] = False


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S2 and i == 2:
        n = min(MOVE_CAP, cx.me.get(VIB, True))
        if n:
            cx.me.spend(VIB, n, True)
            cx.tg.add(VIB, 0, n)
    return None


def turn_start(cx):
    stg = bool(cx.tg.state.get("흐트러짐"))
    new, cx.mem["was_stg"] = stg and not cx.mem["was_stg"], stg
    if not new:
        return None
    me, tg = cx.me, cx.tg
    b, cs, lv = _SK.get(S1, (3, [4, 4], 1))
    me.add(VIB, 0, 2)

    def on_coin(i, head, crit):
        if i == 0:
            me.add(VIB, 0, min(4, tg.get(VIB, True)) + 1)
        else:
            tg.add(VIB, 0, 2)
    return hit(cx, b, cs, atk="타격", lvl=lv, on_coin=on_coin, mul=2.0)
