"""N사 중간 망치 로쟈: '파티의 생존한 N사 광신도 수당 피해량 +5%' (철의 단죄)."""
import json
import os

import team as TM

NOTE = ("'N사 광신도'는 N사 소속 인격 (N사 큰 망치·중간 망치·작은 망치, N사 E.G.O 인격). "
        "가정: 팀원이 주는 자기 버프와 같은 덱 맥락 (주 키워드 덱과 소속 덱 중 가장 큰 쪽)으로 N사 소속 덱을 보고, "
        "자신과 다른 수감자의 N사 인격이 모두 출전해 살아 있다고 본다 (데이터의 N사 인격 수감자 수, 지금 6명 = 자신 포함). "
        "TEXT 로 '자신의 [N사 광신도] 1당 피해량 +5%'로 고쳐 쓰고 전투 시작에 그 수를 장부에 둔다. "
        "2026-12-07 로쟈 미반영 점검에서 더한 것 (정의가 '{0}' 꼴이라 공통 규칙이 읽지 않음, SOURCES 라 엔진이 정의를 따로 읽지 않음): "
        "[못] (대상) '턴 시작 시 출혈 1을 얻고, 출혈 횟수가 (못 수치) 증가. 턴 종료 시 수치가 절반'. "
        "[광신] (자신) '이번 턴 동안 못이 있는 대상 공격 시 최종 위력 +(수치)' -> TEXT 로 패시브 줄 "
        "'대상의 [못]이 1 이상이면, 자신의 [광신] 1당 최종 위력 +1 (최대 3)' 을 더한다")
X, NAIL, ZEAL = "N사 광신도", "못", "광신"
SOURCES = {"me": {X, ZEAL}, "tg": {NAIL}}
ZEAL_LINE = f"대상의 [{NAIL}]이 1 이상이면, 자신의 [{ZEAL}] 1당 최종 위력 +1 (최대 3)"


def _count():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
            ids = json.load(f)
    except (OSError, ValueError):
        return 1
    return len({i["sinner_id"] for i in ids if i.get("title_kr", "").startswith("N사")}) or 1


# 2026-12-12: 함께 출전한 N사 광신도 수는 소속 아군 가정 모드로 (pipeline/team.py: 쓸만한 아군 = 'N사 광신도' 인격이 종합 A 이상인 다른 수감자, 혼자 = 자신 1명)
N = 1 + TM.allies(10904, "N사 광신도", _count() - 1)


def TEXT(ident):
    for s_ in ident["skills"]:
        s_["desc_kr"] = s_["desc_kr"].replace("파티의 생존한 N사 광신도 수당 피해량 +5%", f"자신의 [{X}] 1당 피해량 +5%")
    if ident.get("passives"):
        p = ident["passives"][0]
        p["desc_kr"] = p["desc_kr"] + "\n" + ZEAL_LINE


def setup(cx):
    cx.me.st[X] = [N, 1]


def turn_start(cx):
    n = cx.tg.get(NAIL)
    if n:
        cx.tg.add("Laceration", 1, n)


def turn_end(cx):
    v = cx.tg.st.get(NAIL)
    if v:
        v[0] //= 2
        if v[0] <= 0:
            cx.tg.st.pop(NAIL, None)
