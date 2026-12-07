"""동부 섕크 협회 3과 홍루: [점혈 - 홍루] 정의(부여한 쪽의 합·기본 위력), 점혈 부여 패시브 두 줄, 합 승리 때 점혈만큼 [호흡] 횟수."""
import copy

NOTE = ("[점혈 - 홍루] 정의 '점혈을 부여한 캐릭터가 대상의 점혈 수치에 따라 다음 효과를 얻음 / 1스택 : 합 위력 +1 / 2스택 : 기본 위력 +1 / 3스택 : 합 위력 +1, 기본 위력 +1': "
        "대상이 가진 자원인데 공통 정의 규칙은 자신이 가진 자원만 보아 0 이었다 (2026-12-07 점검). 스크립트가 스킬 사용 때 대상의 점혈로 "
        "[합 위력 증가] (1 이상 1, 3 이상 2) 와 [공격 위력 증가] (기본 위력과 같이 더해짐; 2 이상 1, 3 이상 2) 를 그 턴에 넣는다 (단계는 쌓인다고 봄, 직접 읽은 보정의 '합 +2·기본 +2' 와 같게). "
        "패시브 '기본 공격 스킬로 마지막에 적중한 대상에게 다음 턴에 [점혈 - 홍루] 1 부여 (턴당 1회, …)': 공통 규칙이 괄호 안 '(턴당 1회, 집중 전투면, 부위에 부여)' 를 "
        "'점혈 1 당' 으로 읽어 쌓일수록 배로 주었다 -> TEXT 가 줄을 빼고 스크립트가 공격 종료에 다음 턴 점혈 1 을 준다 (턴당 1회, 최댓값 3 은 장부 상한). "
        "패시브 초염옥구 '합 승리 시 대상에게 점혈이 있으면, [점혈 - 홍루] 1 부여 (턴당 1회)': 조건을 못 읽어 절반이었다 -> TEXT 가 빼고 스크립트가 합에서 이긴 스킬의 첫 코인 적중 때 "
        "(합 승리 직후, 코인 재사용 판정 전) 대상에게 점혈이 있으면 1 을 더한다. "
        "S2·S3 '[합 승리시] [호흡] N 얻음 / - 대상의 [점혈 - 홍루]만큼 추가로 자신의 [호흡] 횟수 증가': 하위 줄이 빠져 있었다 -> 같은 때 [호흡] 횟수 + 점혈. "
        "범위 밖: 패시브 '입회하의 결투'(대기·서포트 인원으로 편성된 섕크 협회 인격 수만큼 [입회]): 시뮬 팀은 출전 팀원만 두므로 넣지 않고 직접 읽은 보정에 남긴다. "
        "크리티컬 피해량, [재사용 적중시] 피해는 엔진 공통 규칙 몫")
MARK = "점혈 - 홍루"
SOURCES = {"tg": {MARK}}
BASE = {1061601, 1061602, 1061603}
WIN_BREATH = {1061602, 1061603}
P1 = "기본 공격 스킬로 마지막에 적중한 대상에게 다음 턴에 [점혈 - 홍루] 1 부여"
P2 = "합 승리 시 대상에게 점혈이 있으면, [점혈 - 홍루] 1 부여"
SUB = "- 대상의 [점혈 - 홍루]만큼 추가로 자신의 [호흡] 횟수 증가"


def TEXT(ident):
    j = copy.deepcopy(ident)
    for p in j["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if not (x.startswith(P1) or x.startswith(P2)))
    for s in j["skills"]:
        if s["id"] in WIN_BREATH:
            s["desc_kr"] = "\n".join(x for x in s["desc_kr"].split("\n") if x.strip() != SUB)
    return j


def turn_start(cx):
    cx.mem["mark_turn"] = cx.mem["win_turn"] = False


def skill_use(cx, skill):
    n = cx.tg.get(MARK)
    if not n:
        return
    c = (n >= 1) + (n >= 3)
    b = (n >= 2) + (n >= 3)
    cx.me.add("합 위력 증가", c)
    if b:
        cx.me.add("공격 위력 증가", b)


def coin_hit(cx, skill, i, head, crit):
    if i != 0 or not cx.won:
        return
    n = cx.tg.get(MARK)
    if skill.get("id") in WIN_BREATH and n:
        cx.me.add("Breath", 0, n)
    if n and not cx.mem.get("win_turn"):
        cx.mem["win_turn"] = True
        cx.tg.add(MARK, 1)


def attack_end(cx, skill):
    if skill.get("id") in BASE and not cx.mem.get("mark_turn"):
        cx.mem["mark_turn"] = True
        cx.tg.add(MARK, 1, nxt=True)
