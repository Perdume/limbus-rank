"""남부 시 협회 5과 히스클리프: 패시브 '이번 턴에 공격으로 피해를 받으면 피해량 +10%'."""
import json
import os

NOTE = ("패시브 '호흡' '이번 턴에 공격으로 피해를 받으면 피해량 +10%': 공통 규칙이 조건을 판정하지 못해 늘 절반(5%)으로 넣었다. "
        "TEXT 로 지우고 코인 적중 때 판정한다. 이번 턴 공격 전에 이미 맞았으면(합 불가 스킬로 적 공격을 맞음 등, 시뮬의 이번 턴 피격) +10%. "
        "아직 안 맞았으면 다른 적 슬롯이 일방으로 칠 확률 assumptions.enemy_free (0.35) 중 절반은 내 공격보다 먼저 온다고 보고 "
        "기댓값 10% x 0.35 x 0.5 를 넣는다 (가정: 시뮬은 그 일방 공격을 내 공격 뒤에 둔다). 합에서 지면 내 공격이 없으므로 0")
LINE = "이번 턴에 공격으로 피해를 받으면 피해량 +10%"


def _free():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return float(json.load(f)["assumptions"].get("enemy_free", 0.35))
    except (OSError, ValueError, KeyError):
        return 0.35


PRE = _free() * 0.5


def TEXT(ident):
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if l.strip() != LINE)
    return ident


def coin_hit(cx, skill, i, head, crit):
    return (cx.me.state.get("_hit") or 0) * 0.10 * (1.0 if cx.hurt else PRE)
