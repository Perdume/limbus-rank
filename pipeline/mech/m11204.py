"""료. 고. 파. 조수 그레고르: S1 '신선도 유지' "대상의 [속박]이 4 이상이면, 피해량 +30%" 의 [속박] 팀 몫."""
import json
import os
import random

import team as TM

NOTE = ("[속박] 정의: '이번 턴 동안 속도 -{0}' (정적 데이터 VolatileBuff, 턴 종료에 사라짐, 상한 없음, 더해짐). "
        "자기 공급은 S2 '싱싱한 재료인가?' [적중시] 다음 턴에 속박 2 하나뿐이고 시뮬은 한 턴에 스킬 하나라 혼자서는 2 가 최대 -> 4 는 팀원이 채운다. "
        "시뮬 본체의 [속박] 처리(다음 턴 몫을 턴 시작에 얹고 속도에서 빼고 턴 종료에 지움)는 게임과 같아 고칠 것이 없다. "
        "가정(팀, 2026-12-12 소속 아군으로): 료.고.파 소속 인격이 있는 다른 수감자 중 이 모드에서 아군으로 쓸 수 있는 인격(team.keep)에서 최대 4명(config team_kw_mates)을 시행마다 무작위로 뽑는다. "
        "아래는 예전 가정(주 키워드 덱 = 출혈 인격 중 그레고르를 뺀 다른 수감자 4명)의 기록: "
        "(TEAM_NEG_BY 와 같은 풀: 키워드 중 첫 5대 키워드가 출혈. 소속 료.고.파는 2명뿐이라 덱이 안 됨). 그 47인격(11명) 중 8인격만 대상에게 [속박]을 준다: "
        "N사 큰 망치 뫼르소 S2 3(+못 5 이상이면 2), 주방장 료슈 S2 1, 피쿼드호 이상 S1 1, 검계 살수 파우스트 S2 1, 약지 파우스트·약지 아비 홍루 S2·S3 1, "
        "추노꾼 홍루 S1·S3 1, 중지 제자 이스마엘 S2 1(문신 조건). 모두 '[적중시] 다음 턴에' 부여. "
        "팀원은 시뮬과 같은 손패 규칙(덱 3·2·1 에서 2장, 높은 등급)으로 턴마다 스킬 하나를 쓰고, 시뮬과 같은 합 규칙으로 보스(기본 5, 코인 3x3)와 "
        "합해 이기면 그 스킬의 [속박]이 들어간다 (앞면 확률은 그레고르의 현재 정신력으로, 대상 마비·공격 위력 감소는 무시). "
        "데이터 스크립트 조건(If…)이 붙은 부여는 시뮬 give_buff 처럼 절반 확률. 팀원 [속박]은 턴 종료에 대상의 다음 턴 장부로 넣는다")
BIND = "속박"
SOURCES = {"tg": {BIND}}
ME = 11204
KW5 = {"출혈": "Laceration", "파열": "Burst", "진동": "Vibration", "화상": "Combustion", "침잠": "Sinking"}
BOSS = (5, 3, 3)   # sim.ENEMIES["boss"]: 기본 위력, 코인 위력, 코인 수
_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def _mates():
    try:
        with open(os.path.join(_ROOT, "config.json"), encoding="utf-8") as f:
            return int(json.load(f)["assumptions"].get("team_kw_mates", 4))
    except (OSError, ValueError, KeyError):
        return 4


def _pool():
    """소속이 같은 다른 수감자 인격 중 이 모드에서 아군으로 쓸 수 있는 것: [(수감자, [(스킬, [(속박 위력, 조건부)])])].
    2026-12-12 사용자 "아군 보정을 소속을 기준으로 재측정하는게 맞을거같애": 전에는 같은 주 키워드(출혈) 인격 풀 (sim.measure_assoc 와 같게 바꿈)."""
    try:
        with open(os.path.join(_ROOT, "data", "identities.json"), encoding="utf-8") as f:
            ids = json.load(f)
    except (OSError, ValueError):
        return []
    mk = lambda i: next((KW5[k] for k in (i.get("keywords_kr") or []) if k in KW5), None)
    me = next((i for i in ids if i["id"] == ME), None)
    if not me or not mk(me):
        return []
    out = []
    for i in ids:
        fam = lambda a: a.split(" - ")[0]
        if (i["sinner_id"] == me["sinner_id"] or not TM.keep(i["id"])
                or not any(fam(a) == fam(b) for a in i.get("associations_kr") or () for b in me.get("associations_kr") or ())):
            continue
        sk = [(s, [(b["potency"], "If" in b["script"]) for b in s.get("buffs", ())
                   if b["keyword"] == "Binding" and b["side"] == "enemy" and b["potency"] > 0 and b["next_turn"]])
              for s in i["skills"] if (s.get("deck_count") or 0) > 0 and s.get("coins") and s.get("def_type") == "ATTACK"]
        if sk:
            out.append((i["sinner_id"], sk))
    return out


POOL, MATES = _pool(), _mates()


def _clash(r, s, sp):
    """시뮬 합 규칙 (sim.run_identity): 진 쪽이 코인 1개를 잃고, 같으면 다시. 남은 코인이 있으면 승리 -> 코인 모두 적중."""
    hp = max(0.05, min(0.95, 0.5 + sp / 100))
    cs = s["coins"]
    neg = cs[0]["op"] != "ADD"
    my, en = len(cs), BOSS[2]
    for _ in range(30):
        if my <= 0 or en <= 0:
            break
        mine = s["base_power"] + sum((-abs(c["power"]) if neg else c["power"]) for c in cs[len(cs) - my:] if r.random() < hp)
        his = BOSS[0] + sum(BOSS[1] for _ in range(en) if r.random() < 0.5)
        if mine > his:
            en -= 1
        elif his > mine:
            my -= 1
    return my > 0


def setup(cx):
    # 팀 판정은 따로 굴린다 (공용 난수를 쓰면 그레고르 자신의 합·앞면 판정이 흔들린다). 씨앗은 공용 난수 상태에서 (소비 없이)
    r = cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))
    order = POOL[:]
    r.shuffle(order)
    team, seen = [], set()
    for sinner, sk in order:   # 한 편성에 수감자당 인격 하나
        if sinner not in seen and len(team) < MATES:
            seen.add(sinner)
            team.append({"sk": sk, "deck": [], "hand": []})
    cx.mem["team"] = team


def turn_end(cx):
    r, n = cx.mem["r"], 0
    for m in cx.mem["team"]:
        deck, hand = m["deck"], m["hand"]
        while len(hand) < 2:   # 시뮬과 같은 손패: 덱 수량만큼 섞어 2장, 높은 등급부터
            if not deck:
                deck[:] = [x for x in m["sk"] for _ in range(x[0]["deck_count"])]
                r.shuffle(deck)
            hand.append(deck.pop())
        hand.sort(key=lambda x: -x[0]["tier"])
        s, binds = hand.pop(0)
        if binds and _clash(r, s, cx.me.sp):
            n += sum(p for p, cond in binds if not cond or r.random() < 0.5)
    if n:
        cx.tg.add(BIND, n, 0, True)   # 다음 턴에 부여: 턴 시작에 장부로 옮겨지고 대상 속도에서 빠진다
