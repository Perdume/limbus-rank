"""R사 제 4무리 토끼팀 히스클리프: 괄호 없는 '탄환 1 소모'와 탄환이 없을 때 공격 취소, 패시브 '[충전] 횟수 5 이상이면 신속 1, 공격 위력 증가 1'.

bullet_* 도우미는 마침표 사무소 해결사(m10711)도 쓴다."""
import re

NOTE = ("코인 줄 '탄환 1 소모'(대괄호 없음, '. [적중시] …'와 한 줄)를 공통 규칙이 읽지 못해 탄환이 줄지 않았다. TEXT 로 '[탄환] 1 소모'와 나머지 줄로 나눈다. "
        "[탄환] 정의 '탄환이 없는 경우 스킬이 취소됨': 탄환을 소모하는 코인을 굴릴 때 탄환이 없으면 그 코인부터 공격이 취소된다고 본다 "
        "(마침표 사무소 대표 홍루 패시브 '탄환이 없는 경우에도 … 공격이 취소되지 않음'의 반대가 기본). 시뮬은 그 코인과 뒤 코인의 피해를 빼서 처리한다. "
        "패시브 '상시 발동: 스테이지 시작 시 탄환 +3': 데이터 시작값 16 에 더해 첫 턴에 3 (가정: 데이터 16 은 이 +3 을 넣지 않은 값). "
        "패시브 '다음 턴 시작 시 (분노 공명 수)만큼 충전 횟수 증가. 충전 횟수가 5 이상이면 신속 1, 공격 위력 증가 1을 얻음': 둘째 문장을 공통 규칙이 읽지 못했다. "
        "턴 시작 획득 뒤(스킬 사용 때) [충전] 횟수가 5 이상이면 이번 턴 [공격 위력 증가] 1, 다음 턴 [신속] 1 (이번 턴 속도는 턴 시작에 이미 굴렸다)")
B = "탄환"
BARE = re.compile(r"^\s*탄환 (\d+) 소모\.?\s*")


def bullet_coins(skill):
    """탄환([탄환] 그 자체, 특수 탄환 제외)을 소모하는 코인 번호."""
    return {i for i, c in enumerate(skill.get("coins") or ()) if any(re.match(r"^\s*\[탄환\] \d+ 소모", d) for d in c["desc_kr"])}


def bullet_skill_use(cx, skill):
    cx.mem["b"] = cx.me.get(B)
    cx.mem["cancel"] = False


def bullet_coin_hit(cx, skill, i, coins):
    """탄환 없이 굴린 탄환 코인부터 공격 취소: 그 코인 피해를 되돌린다 (돌려주는 값은 음수 피해)."""
    if i in coins and cx.mem.get("b", 1) <= 0:
        cx.mem["cancel"] = True
    cx.mem["b"] = cx.me.get(B)
    return -(cx.me.state.get("_hit") or 0) if cx.mem.get("cancel") else 0.0


_COINS = {}


PLINES = ("충전 횟수가 5 이상이면 신속 1, 공격 위력 증가 1을 얻음", "상시 발동: 스테이지 시작 시 탄환 +3")


def TEXT(ident):
    # 스크립트가 맡는 패시브 줄 (skill_use, turn_start): 공통 규칙이 괄호 없는 상태 이름을 읽게 되어도 두 번 주지 않게 지운다 (2026-12-11)
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if l.strip() not in PLINES)
    for s in ident["skills"]:
        for c in s["coins"]:
            out = []
            for d in c["desc_kr"]:
                m = BARE.match(d)
                if m:
                    out.append(f"[탄환] {m.group(1)} 소모")
                    rest = d[m.end():].strip()
                    if rest:
                        out.append(rest)
                else:
                    out.append(d)
            c["desc_kr"] = out
        _COINS[s["id"]] = bullet_coins(s)
    return ident


def setup(cx):
    cx.mem["start"] = True


def turn_start(cx):
    if cx.mem.pop("start", False):
        cx.me.add(B, 3)


def skill_use(cx, skill):
    bullet_skill_use(cx, skill)
    if cx.me.get("Charge", True) >= 5:
        cx.me.add("공격 위력 증가", 1)
        cx.me.add("신속", 1, nxt=True)


def coin_hit(cx, skill, i, head, crit):
    return bullet_coin_hit(cx, skill, i, _COINS.get(skill["id"], ()))
