"""흑운회 와카슈 홍루: S2 '구름 절개' 코인 추가, S3 '구름 파열' 부여 +1, 패시브 흑운도 (사슬 마지막 스킬의 마지막 코인 출혈 3)."""
import copy
import random

NOTE = ("S2 '[공격 시작 전] 대상의 출혈 횟수가 4미만이면 스킬의 1, 2코인이 추가됨': 공통 규칙에 코인을 늘리는 길이 없어 스크립트가 맡는다. "
        "시뮬은 '공격 시작 전'을 스킬 사용 때로 보므로(flow.py 와 같음) skill_use 에서 대상 [출혈] 횟수를 보고 4 미만이면 코인 1·2 의 사본을 뒤에 붙인다 "
        "(코인 4개로 합과 공격, 붙인 코인의 [적중시] 출혈 부여도 원래 코인과 같다). 4 이상이면 원래 2개. "
        "S3 '[전투 시작시] 이 스킬에서 부여하는 출혈, 마비 1 추가 부여': 늘 켜지는 효과라 TEXT 가 S3 데이터 부여(출혈 2·2, 마비 5)의 위력을 1씩 올린다. "
        "패시브 흑운도 '연결한 죄 중 마지막 죄의 마지막 코인으로 공격할 때 출혈 3 부여': 공통 규칙은 시점을 '상시'로 읽어 한 번도 주지 않는다. "
        "TEXT 가 그 줄을 빼고 스크립트가 스킬의 마지막 코인 적중 때 대상에게 출혈 3 을 준다. "
        "가정: 이 인격의 스킬이 그 턴 사슬의 마지막일 확률 P_LAST 0.5 (사슬 순서는 플레이어가 정하지만 다른 인격도 마지막 자리를 원할 수 있어, "
        "빈도를 모르는 조건을 절반으로 치는 프로젝트 관례 assumptions.reuse_cond 0.5 와 같게). 턴마다 따로 굴리는 난수. "
        "가정: 패시브 조건(색욕 공명 3)은 시뮬의 다른 패시브처럼 늘 켜진 것으로 본다")
S2, S3 = 1060202, 1060203
P_LAST = 0.5
CNT_LT = 4   # S2 문턱: 대상 출혈 횟수 4 미만
PSV = "연결한 죄 중 마지막 죄의 마지막 코인으로 공격할 때 출혈 3 부여"
BLEED = "Laceration"


def TEXT(ident):
    j = copy.deepcopy(ident)
    for p in j["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if x.strip() != PSV)
    for s in j["skills"]:
        if s["id"] == S2:   # 코인 추가는 skill_use 가 한다
            s["desc_kr"] = "\n".join(x for x in s["desc_kr"].split("\n") if "코인이 추가됨" not in x)
        if s["id"] == S3:
            s["desc_kr"] = "\n".join(x for x in s["desc_kr"].split("\n") if "1 추가 부여" not in x)
            for b in s["buffs"]:
                if b["keyword"] in (BLEED, "Paralysis") and b["side"] == "enemy" and b["potency"] > 0:
                    b["potency"] += 1
            for c in s["coins"]:
                c["desc_kr"] = [x.replace("출혈 2 부여", "출혈 3 부여").replace("마비 5 부여", "마비 6 부여") for x in c["desc_kr"]]
    return j


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다


def turn_start(cx):
    cx.mem["last"] = cx.mem["r"].random() < P_LAST


def skill_use(cx, skill):
    if skill.get("id") != S2:
        return
    if "_coins0" not in skill:
        skill["_coins0"], skill["_buffs0"] = skill["coins"], skill["buffs"]
    c0, b0 = skill["_coins0"], skill["_buffs0"]
    if cx.tg.get(BLEED, True) < CNT_LT:
        n = len(c0)
        skill["coins"] = c0 + [copy.deepcopy(c0[0]), copy.deepcopy(c0[1])]
        extra = [dict(b, when=f"coin{n + int(b['when'][4:])}") for b in b0 if b["when"] in ("coin1", "coin2")]
        skill["buffs"] = b0 + extra
    else:
        skill["coins"], skill["buffs"] = c0, b0


def coin_hit(cx, skill, i, head, crit):
    if i == len(skill["coins"]) - 1 and cx.mem.get("last"):
        cx.tg.add(BLEED, 3)
