"""료.고.파 주방장 료슈: S3 '무엇이든 요리할 수 있지' 의 잃은 체력 고정 추가 피해와 '마지막 코인의 피해량' 코인 줄."""
import json
import os

NOTE = ("S3 '대상의 잃은 체력의 5%만큼 피해량이 증가함 (최대 20)': 데이터 스크립트 AttackDmgAdderByTargetLostHpRatio5Max20 "
        "(Adder = 고정 피해를 더함, 영문 'Boost damage by 5% of target's missing HP (Max 20)'). 공통 규칙은 이 줄을 읽지 못했다. "
        "코인이 적중할 때마다 min(20, 대상의 잃은 체력 x 5%) 피해를 더한다. 대상 잃은 체력 = 시뮬 보스 체력 장부의 잃은 체력% x 보스 체력, "
        "보스 체력 = sim 과 같은 식 (팀 6명 x 7턴 x 팀원 한 명 턴당 문턱 피해 / (1 - boss_hp_end), config sim_state.team_dmg). "
        "기본 값이면 보스 체력 약 2100 이라 잃은 체력 400 (약 19%, 2턴째쯤)부터 늘 20. "
        "코인 1~3 '[앞면 적중시] 마지막 코인의 피해량 10%/5%/5% 증가' (LastCoinDmgUpOnSucceedAttackHeadByRatio): 공통 규칙은 셋 다 "
        "마지막 코인의 앞면으로 판정했다. TEXT 로 지우고 코인 1~3 이 앞면으로 적중할 때마다 쌓아 마지막 코인에만 넣는다. "
        "가정: 고정 추가 피해는 내성·흐트러짐 배율을 받지 않는다 (위키 Damage Formula 의 고정 피해와 같게). "
        "가정: 팀원 문턱 피해는 config 값 (main 사전 실행이 잰 값과 조금 다를 수 있다)")
S3 = 1040403
ADD_LINE = "대상의 잃은 체력의 5%만큼 피해량이 증가함"
RATIO, CAP = 0.05, 20.0
LAST = {0: 1.0, 1: 0.5, 2: 0.5}   # 코인 번호(0부터) -> 앞면 적중 시 마지막 코인 [피해량 증가] (1 = 10%)
UP = "피해량 증가"
_HB = []


def _boss_hp():
    if not _HB:
        td, end, turns, team = 45.0, 0.1, 8, 5
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
                ss = json.load(f)["assumptions"]["sim_state"]
            td, end = float(ss.get("team_dmg", (td,))[0]), float(ss.get("boss_hp_end", end))
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            pass
        _HB.append((team + 1) * (turns - 1) * td / (1 - end))
    return _HB[0]


def TEXT(ident):
    for s in ident["skills"]:
        if s["id"] != S3:
            continue
        s["desc_kr"] = "\n".join(x for x in s["desc_kr"].split("\n") if ADD_LINE not in x)
        for i in LAST:
            s["coins"][i]["desc_kr"] = [x for x in s["coins"][i]["desc_kr"] if "마지막 코인의 피해량" not in x]
    return ident


def _drop(cx):
    n = cx.mem.pop("up", 0)
    if n:
        cx.me.add(UP, -n)


def turn_start(cx):
    cx.mem["last"] = 0


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] != S3:
        return None
    last = len(skill["coins"]) - 1
    if i in LAST and head:
        cx.mem["last"] = cx.mem.get("last", 0) + LAST[i]
    if i == last - 1 and cx.mem.get("last"):
        cx.me.add(UP, cx.mem["last"])
        cx.mem["up"] = cx.mem["last"]
    elif i == last:
        _drop(cx)
    lost = cx.tg.state.get("잃은 체력%", 0) / 100 * _boss_hp()
    return min(CAP, RATIO * lost)


def turn_end(cx):
    _drop(cx)
