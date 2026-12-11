"""LCE E.G.O::초롱 이상: '자신을 타겟팅 한 스킬의 수'와 '[합 패배] 이 스킬에서 부여하는 [파열] 위력/횟수 +2'."""
import json
import os
import random

NOTE = ("2026-12-11 Gemini v6 대조 (이상): S3 '[전투 시작시] 자신을 타겟팅 한 스킬의 수 만큼 기본 위력 +1 (최대 3)' 을 공통 규칙이 "
        "늘 최대치(+3)로 읽었고, S1·S2 '[전투 시작시] (자신을 타겟팅 한 스킬의 수 [X 2])만큼 합 패배 시 최종 위력이 증가 (최대 3/6)' 와 "
        "'[합 패배] 이 스킬에서 부여하는 [파열] 위력 +2 / [파열] 횟수 +2' 는 읽지 못했다 (2026-12-07 점검에서도 엔진 몫으로 남김). "
        "시뮬 모형에서 이 인격을 노리는 스킬 수 = 보스 스킬 1 + 다른 적 슬롯의 일방 공격 (확률 sim_state.enemy_free, 시뮬 본체와 같은 가정). "
        "턴 시작마다 그 수를 자원 [타겟팅 스킬] 로 두고, TEXT 로 세 줄을 '[타겟팅 스킬] 1당 …' 꼴로 바꿔 공통 규칙이 판정한다 "
        "(S1·S2 는 '[합 패배] … 최종 위력', 합에서 진 뒤 파괴 불가 코인 공격에만). 합에서 지고 친 코인의 [파열] 부여 +2 는 coin_hit 에서 "
        "대상에게 더한다 (같은 스킬 '대상의 [파열]이 15, 횟수가 3 이상이면 [파열]을 부여하지 않음' 이 켜진 사용은 더하지 않는다). "
        "넣지 않은 것: [도발치]로 더 자주 노려지는 몫, 보스 흐트러짐 턴의 0")
TGT = "타겟팅 스킬"
SOURCES = {"me": {TGT}}
S1, S2, S3 = 1011101, 1011102, 1011103
REWRITE = {
    "[전투 시작시] 자신을 타겟팅 한 스킬의 수만큼 합 패배 시 최종 위력이 증가 (최대 3)": f"[합 패배] 자신의 [{TGT}] 1당 최종 위력 +1 (최대 3)",
    "[전투 시작시] (자신을 타겟팅 한 스킬의 수 X 2) 만큼 합 패배 시 최종 위력이 증가 (최대 6)": f"[합 패배] 자신의 [{TGT}] 1당 최종 위력 +2 (최대 6)",
    "[전투 시작시] 자신을 타겟팅 한 스킬의 수 만큼 기본 위력 +1 (최대 3)": f"자신의 [{TGT}] 1당 기본 위력 +1 (최대 3)",
}
LOSE_BURST = {S1: (2, 0), S2: (0, 2)}   # [합 패배] 이 스킬에서 부여하는 [파열] 위력 +2 / [파열] 횟수 +2
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    FREE = json.load(open(os.path.join(_ROOT, "config.json"), encoding="utf-8"))["assumptions"]["sim_state"].get("enemy_free", 0.35)
except Exception:  # noqa: BLE001
    FREE = 0.35


def TEXT(ident):
    for s in ident.get("skills", []):
        d = s.get("desc_kr", "")
        for old, new in REWRITE.items():
            d = d.replace(old, new)
        s["desc_kr"] = d
    return ident


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))


def turn_start(cx):
    cx.me.st.pop(TGT, None)
    cx.me.add(TGT, 1 + (cx.mem["r"].random() < FREE))


def skill_use(cx, skill):
    tg = cx.tg
    cx.mem["supp"] = tg.get("Burst") >= 15 and tg.get("Burst", True) >= 3


def coin_hit(cx, skill, i, head, crit):
    add = LOSE_BURST.get(skill["id"])
    if add and not cx.won and cx.me.state.get("합 횟수") and not cx.mem.get("supp"):   # 합을 하고 졌을 때만 (흐트러진 보스 일방 공격 제외)
        cx.tg.add("Burst", *add)
