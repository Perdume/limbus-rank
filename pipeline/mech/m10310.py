"""라만차랜드 실장 돈키호테: 패시브 '아류 산초 경혈식'(경혈 15 이상 강화 스킬, 아군 출혈 피해·혈찬 소모 시 경혈), 패시브 '혈갑' 피해량 증가."""
import json
import os

import team as TM

NOTE = ("2026-12-07 돈키호테 점검. 덱 맥락은 시뮬의 팀원 공급(measure_ally_supply)과 같이 이 인격이 들어갈 수 있는 덱 중 가장 많이 주는 쪽, "
        "곧 <라만차랜드> 소속 덱(신부 그레고르·이발사 오티스·공주 로쟈·왕자 뫼르소, 팀원 4명)으로 본다. "
        "① '턴 시작 시 [경혈] 15 이상이고 다음 인격이 전투에 참가 중이면 가장 왼쪽 슬롯의 스킬이 강화됨 (신부 그레고르: 스킬 1, 이발사 오티스: 스킬 2, "
        "자신: 스킬 3)': 시뮬은 한 턴에 스킬 하나를 쓰므로 쓰는 스킬을 가장 왼쪽 슬롯으로 보고, 스킬 1~3 에 "
        "'[사용전] 자신의 [경혈]이 15 이상이면 '강화 스킬'로 발동' 줄을 붙인다 (6식 - 채찍, 8식 - 갈라지도록, 라 샹그레). 전에는 셋 다 쓰지 않았다. "
        "로쟈의 수비 스킬 강화는 시뮬이 수비 스킬을 쓰지 않아 뺀다. "
        "② '자신을 제외한 아군이 출혈 피해를 받거나 [혈찬]을 소모할 때, [경혈] 2 얻음 (턴 당 3회)': 라만차랜드 팀원 4명은 기본 스킬마다 "
        "[혈찬]을 소모하고 못 하면 자신에게 [출혈]을 건다(데이터: 출혈 인격 56명 중 이 넷만). 턴마다 팀원 4명이 한 번씩 → 한도 3회 → 턴 종료 시 [경혈] 6. "
        "출혈 키워드 덱이면 팀원 4명 중 이런 인격 비율이 4/56 이라 턴당 0.6 이 된다 (BLEED_DECK 로 바꿀 수 있음). "
        "③ 패시브 '혈갑' '턴 종료 시 잃은 체력 15%당 다음 턴에 [피해량 증가] 1 얻음 (최대 3)': 공통 규칙은 '15%당'을 못 읽어 매 턴 1 을 주었다. "
        "줄을 지우고 턴 종료 훅에서 시뮬 체력 장부(me.hp / 최대 체력)로 준다")
BLEED_DECK = False   # True 면 출혈 키워드 덱 맥락 (팀원 4명 중 라만차랜드 비율만큼)
ENH = {1031001: "아류 산초 경혈 6식 - 채찍", 1031002: "아류 산초 경혈 8식 - 갈라지도록", 1031003: "산초류 경혈 오의 - 라 샹그레"}
GYEONG = "경혈"
PSV_HG = 1031004
HG_LINE = "턴 종료 시 잃은 체력 15%당 다음 턴에 [피해량 증가] 1 얻음. (최대 3)"
MATES = 4


def _share():
    """출혈 인격 중 [혈찬]을 소모하거나 자신에게 [출혈]을 거는 인격 비율 (자신 제외)."""
    try:
        import re
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
            ids = json.load(f)
        pool = [i for i in ids if "출혈" in (i.get("keywords_kr") or []) and i["id"] != 10310]
        def hit(i):
            t = "\n".join([s["desc_kr"] for s in i["skills"]] + [x for s in i["skills"] for c in s["coins"] for x in c["desc_kr"]])
            return bool(re.search(r"\[혈찬\][을를]?\s*(?:최대\s*\d+\s*)?소모", t) or re.search(r"자신에게\s*\[출혈\]|\[출혈\]\s*\d+\s*(?:을|를)?\s*얻", t))
        return sum(1 for i in pool if hit(i)) / max(1, len(pool))
    except (OSError, ValueError, KeyError):
        return 0.0


# 2026-12-12: 라만차랜드 팀원 수는 소속 아군 가정 모드로 (pipeline/team.py: 쓸만한 아군 = 라만차랜드 인격이 종합 A 이상인 다른 수감자, 혼자 = 0)
MATES = TM.allies(10310, "라만차랜드", MATES)
TRIG = min(3.0, MATES * (_share() if BLEED_DECK else 1.0))   # 턴당 발동 횟수 (한도 3)


def TEXT(ident):
    for s in ident["skills"]:
        if s["id"] in ENH and (not BLEED_DECK or s["id"] == 1031003):   # 출혈 덱이면 신부 그레고르·이발사 오티스가 없어 스킬 3 만
            s["desc_kr"] = f"[사용전] 자신의 [{GYEONG}]이 15 이상이면 '{ENH[s['id']]}'로 발동\n" + s["desc_kr"]
    for p in ident["passives"]:
        if p["id"] == PSV_HG:
            p["desc_kr"] = p["desc_kr"].replace(HG_LINE + "\n", "").replace(HG_LINE, "")


def turn_end(cx):
    n = int(TRIG) + (cx.rnd.random() < TRIG % 1)
    if n:
        cx.me.add(GYEONG, 2 * n)
    lost = 100.0 * (1 - cx.me.hp / max(1.0, cx.hpmax))
    k = min(3, int(lost // 15))
    if k:
        cx.me.add("피해량 증가", k, nxt=True)
