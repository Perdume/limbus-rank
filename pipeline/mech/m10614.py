"""거미집 약지 아비 홍루: 첫 등장 [생체 재료] 횟수, [작품명: 티비아] 단계 효과, [조망] 감소와 '폐장' 스킬 변경."""
import copy
import random

import team as TM

NOTE = ("패시브 '일생의 작품 티비아' 첫 줄 '스테이지 첫 등장 시 자신의 [생체 재료] 횟수가 (전장에 있는 약지 소속 아군 수 x 2)만큼 증가 (최대 10)': "
        "공통 규칙이 '아군' 줄을 건너뛰어 빠졌다 -> setup 에서 횟수 + min(10, 2 x ALLIES). "
        "가정: 약지 소속 덱 (약지 인격이 있는 다른 수감자 5명 중 ALLIES 4명이 함께 출전, 키워드 덱 팀원 수 config team_kw_mates 4 와 같게. "
        "흑수 덱을 가정한 홍원 군주 스크립트, 디에치 덱을 가정한 디에치 4과 스크립트와 같은 생각). '아군'은 자신을 뺀다고 본다. "
        "넷째 줄 '위 효과로 [생체 재료] 위력이 2 이상이 되면, [작품명: 티비아] 얻음': 공통 규칙은 시점을 '상시'로 읽어 한 번도 얻지 않았다 (2026-12-07 점검). "
        "[작품명: 티비아] 정의 '생체 재료 위력에 따라 기본 공격 스킬과 합 가능 반격 스킬이 아래 효과 얻음 / 1 ~ : 기본 위력 +1 / 2 ~ : 적에게 출혈이 있으면 피해량 +10% / "
        "3 ~ : 출혈 위력, 횟수 부여 값 +1 / 4 ~ : 기본 위력 +1 / 5 ~ : 기본 위력 +1' 은 단계 문장이라 공통 규칙이 '기본 위력 +1' 세 줄을 다 더한다 -> "
        "OWNS 로 공통 이벤트를 빼고 자원은 장부에 넣지 않으며(정의가 잘못 읽히지 않게), 스크립트가 [생체 재료] 위력이 2 이상이 된 뒤로 단계 효과를 낸다: "
        "기본 공격 스킬(S1~S3, 폐장 포함) 사용 때 [공격 위력 증가](기본 위력과 같이 더해짐) 1~3, 위력 2 이상이고 대상에 [출혈]이 있으면 [피해량 증가] 1 (+10%), "
        "위력 3 이상이면 그 스킬 코인이 [출혈] 위력·횟수를 줄 때 각각 +1. "
        "패시브 '신체극복' '약지 소속 아군 인격이 스킬 사용 시 [조망] 1 감소 (인격별 턴당 1회)': 빠져 있었다 -> 턴 종료에 [조망] - ALLIES (아군이 턴마다 스킬을 쓴다고 봄, [조망] 정의의 턴 종료 2 감소와 함께). "
        "'턴 종료 시 자신에게 [조망]이 없으면, 다음 턴 시작 시 기본 스킬 하나를 ‘폐장 - …’로 변경 (전투당 1회)': 원문 따옴표가 짝이 안 맞아 공통 규칙이 스킬을 찾지 못했다 -> "
        "TEXT 가 S1~S3 에 '[사용전] 자신의 [폐장 준비]가 1 이상이면 ‘<폐장 이름>’로 발동' 줄을 붙이고(공통 스킬 변경 규칙이 읽는 꼴), "
        "스크립트가 턴 종료에 [조망] 0 이면 [폐장 준비] 1 을 넣고 폐장을 쓰면 지운다. 시뮬은 한 턴에 스킬 하나라 바뀐 스킬은 그 턴에 쓴다고 본다. "
        "가정 결과: [조망] 21 이 턴마다 6 (정의 2 + 아군 4) 씩 줄어 4턴 끝에 0, 5턴에 폐장 1회. "
        "범위 밖: S2 코인 3 '간이늑골' 추가 스킬(패시브·코인 추가 스킬은 시뮬이 실행하지 않음), '우린 피와 살을 사랑한답니다'(파우스트 지원), 첫 흐트러짐 해제")
ME = 10614
MAT, VIEW, TIB, READY = "생체 재료", "조망", "작품명: 티비아", "폐장 준비"
# 2026-12-12 사용자 "혼자 기준이랑 쓸만한 아군 기준 따로 잡아서 점수 보는게 맞겠지": 약지 아군 수는 소속 아군 가정 모드로 (pipeline/team.py).
# 쓸만한 아군 = 약지 인격이 종합 A 이상인 다른 수감자 (2026-12-12 기준 파우스트·로쟈 2명 -> [조망] 턴마다 4, 7턴에 폐장), 혼자 = 0 ([조망] 턴마다 2, 8턴 안에 폐장 없음).
ALLIES = TM.allies(ME, "약지", 4)
# 폐장이 8턴 전투 안에 나오는 데 필요한 약지 아군 수: [조망] 21 이 턴 끝마다 (정의 2 + 아군 수)씩 줄어 0 이 된 다음 턴에 바뀐다.
# 아군 1명이면 7턴 끝에 0 -> 8턴에 폐장. score.py 가 이 표로 혼자 기준의 추가 피해·한 방 피해에서 폐장을 뺀다
GATED = {1061406: ("약지", 1)}
FIRST_CAP = 10
BASE = {1061401, 1061402, 1061403, 1061406}   # 기본 공격 스킬 S1~S3 와 그 자리에 들어오는 폐장
PJ = 1061406
SOURCES = {"me": {READY}}
OWNS = {TIB}
BLEED = "Laceration"


def TEXT(ident):
    j = copy.deepcopy(ident)
    nm = next((s["name_kr"] for s in j.get("extra_skills", ()) if s["id"] == PJ), None)
    if nm:
        for s in j["skills"]:
            if s["id"] in BASE and s.get("def_type") == "ATTACK":
                s["desc_kr"] = f"[사용전] 자신의 [{READY}]가 1 이상이면 ‘{nm}’로 발동\n" + s["desc_kr"]
    for p in j["passives"]:   # 스크립트가 맡는 줄은 공통 규칙이 다시 읽지 않게 뺀다
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n")
                                 if not (x.startswith("스테이지 첫 등장 시 자신의 [생체 재료]") or "[조망] 1 감소" in x
                                         or "로 변경 (전투당 1회" in x or x.startswith("- 위 효과로 [생체 재료] 위력이 2 이상")))
    return j


def setup(cx):
    cx.mem.update(tib=False, pj_done=False)
    cx.me.add(MAT, 0, min(FIRST_CAP, 2 * ALLIES))


def _tib(cx):
    if not cx.mem["tib"] and cx.me.get(MAT) >= 2:
        cx.mem["tib"] = True
    return cx.me.get(MAT) if cx.mem["tib"] else 0


def skill_use(cx, skill):
    sid = skill.get("id")
    if sid == PJ:
        cx.me.st.pop(READY, None)
        cx.mem["pj_done"] = True
    cx.mem["amp"] = 0
    if sid not in BASE:
        return
    n = _tib(cx)
    if not n:
        return
    up = (n >= 1) + (n >= 4) + (n >= 5)
    if up:
        cx.me.add("공격 위력 증가", up)
    if n >= 2 and cx.tg.get(BLEED):
        cx.me.add("피해량 증가", 1)
    cx.mem["amp"] = 1 if n >= 3 else 0


def coin_hit(cx, skill, i, head, crit):
    if not cx.mem.get("amp"):
        return
    for b in skill.get("buffs", ()):
        if b["keyword"] == BLEED and b["side"] == "enemy" and b["when"] == f"coin{i + 1}" and b["potency"] >= 0 and b["count"] >= 0:
            cx.tg.add(BLEED, 1 if b["potency"] else 0, 1 if b["count"] else 0)


def turn_end(cx):
    _tib(cx)
    if cx.me.get(VIEW):   # 이번 턴 아군 ALLIES 명이 스킬을 썼다 ([조망] 정의의 턴 종료 2 감소는 공통 규칙이 먼저 했다)
        cx.me.add(VIEW, -min(ALLIES, cx.me.get(VIEW)))
    if not cx.mem["pj_done"] and not cx.me.get(VIEW) and not cx.me.get(READY):
        cx.me.st[READY] = [1, 1]
