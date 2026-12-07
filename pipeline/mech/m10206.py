"""남부 세븐 협회 4과 파우스트: [약점 분석] 정의와 패시브 '차가 식기 전에...' (2026-12-07 파우스트 점검)."""
import random

NOTE = ("S2 3코인이 다음 턴에 주는 [약점 분석]의 정의 (KR_Bufs WeaknessAnalysis) '이번 턴 동안 공격 유형 내성에서 견딤·보통 중 무작위 하나를 "
        "약화[+0.2]'가 시뮬에 없었다. 시뮬 보스는 세 공격 유형 내성이 모두 보통(1.0)이라 셋 중 하나를 고르고, 이 인격 스킬이 모두 참격이므로 "
        "참격이 뽑히면 (1/3) 그 턴 참격 받는 피해 +20% ([참격 취약] 2 와 같은 몫, 턴 끝에 뺀다). "
        "패시브 '상대의 약점, 취약 속성(내성 1 초과)으로 공격할 때, 공격 전 대상의 파열만큼 호흡을 얻음 (턴 당 최대 20)'은 상시 줄이라 안 돌았다: "
        "약점 분석이 참격을 고른 턴에 스킬을 쓰기 전 대상 [파열] 위력만큼 [호흡] (턴당 20 까지). 보스 죄악 내성은 모두 보통이라 죄악 쪽 약점은 없다. "
        "S3 3코인 '대상이 흐트러짐 상태가 되거나 사망하면 신속·참격 위력 증가'는 스크립트가 보스 흐트러짐 순간을 못 봐서 넣지 않는다")
WA, SLASH = "약점 분석", "참격"
SOURCES = {"tg": {WA}}


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))


def turn_start(cx):
    cx.mem["br"], cx.mem["wk"] = 0, False
    if cx.tg.get(WA) and cx.mem["r"].randrange(3) == 0:   # 참격·관통·타격 중 참격
        cx.mem["wk"] = True
        cx.tg.add(f"{SLASH} 취약", 2)


def skill_use(cx, skill):
    if cx.mem.get("wk") and skill.get("atk_type_kr") == SLASH:
        n = min(cx.tg.get("Burst"), 20 - cx.mem["br"])
        if n > 0:
            cx.mem["br"] += n
            cx.me.add("Breath", n)


def turn_end(cx):
    if cx.mem.get("wk"):
        cx.tg.add(f"{SLASH} 취약", -2)
        cx.mem["wk"] = False
