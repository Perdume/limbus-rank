"""오트쿠튀르:: 르루주 부티크 이스마엘: [탈의실] 해제와 [새단장] (패시브 '탈의실 속으로…', 2026-12-07 인격별 미반영 점검)."""
import copy

NOTE = ("패시브 '턴 종료시 [탈의실]이 0이면, [탈의실] 상태가 해제 되며 [새단장] 상태가 되고, [맥동] 횟수 5 얻음': "
        "공통 규칙은 '[탈의실]이 0이면'을 그냥 0 판정으로 읽어 [탈의실]을 한 번도 안 얻은 턴에도 매 턴 [맥동] 횟수 5 를 주고, [새단장]은 장부에 넣지 않았다. "
        "TEXT 가 그 줄을 지우고, 턴 시작에 [탈의실]이 있었는데 턴 종료에 0 이 되면(정의 '턴 종료시 1 감소'로 2턴 뒤) 그때 한 번 [새단장]과 [맥동] 횟수 5 를 준다. "
        "[탈의실]은 공통 규칙대로 체력 장부가 0 이 되는 피해('버팀')로 얻는다. "
        "[새단장] 정의 중 '기본 스킬로 적에게 부여하는 출혈 위력 부여량 +1' 은 데이터가 [출혈] 위력을 주는 코인 적중마다 위력 1 더, "
        "'속도 최솟값, 최댓값 +1' 은 다음 턴부터 [신속] 1 로 넣는다. S2·S3 '[새단장]이 있으면 이 코인 1회 재사용' 은 장부의 [새단장]으로 판정된다 "
        "(전에는 장부에 들어올 길이 없어 재사용 조건 가정 reuse_cond 0.5). "
        "체력 +25%·받는 피해 -10%·[탈의실] 상태의 전용 스킬만 쓰기·받는 피해 -50% 는 시뮬 밖 (직접 읽은 보정 surv)")
NEW, ROOM = "새단장", "탈의실"
SOURCES = {"me": {NEW}}
OWNS = {NEW}
# [새단장]은 [탈의실](체력 0 이 되는 피해: 강한 적 실행의 약 40%, 보스 실행에선 거의 없음)이 2턴 뒤 풀려야 생겨 S2·S3 재사용·패시브 회복 조건이
# 실행 내내 한 번도 안 채워질 때가 있다:
# 드문 조건이라 절반으로 돌리지 않고 측정값 그대로 (REAL 정책)
REAL = {"u|1081602:0", "u|1081603:0",
        "e|p|코인 적중|HP|자신이 [새단장] 상태면, 기본 스킬 적중시 최대 체력의 8%만큼 체력 회복 (턴당 5회)"}
_L = "턴 종료시 [탈의실]이 0이면, [탈의실] 상태가 해제 되며 [새단장] 상태가 되고, [맥동] 횟수 5 얻음"


def TEXT(ident):
    j = copy.deepcopy(ident)
    for p in j["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if x.strip() != _L)
    return j


def setup(cx):
    cx.mem.update(room=False, new=False)


def turn_start(cx):
    cx.mem["room"] = cx.me.get(ROOM) > 0
    if cx.mem.get("new"):
        cx.me.st[NEW] = [1, 1]


def coin_hit(cx, skill, i, head, crit):
    if not cx.mem.get("new") or not skill.get("deck_count"):
        return
    for b in skill.get("buffs", ()):
        if b.get("keyword") == "Laceration" and b.get("side") == "enemy" and b.get("when") == f"coin{i + 1}" and (b.get("potency") or 0) > 0:
            cx.tg.add("Laceration", 1)


def turn_end(cx):
    if cx.mem.get("new"):
        cx.me.add("신속", 1, nxt=True)
        return
    if cx.mem.get("room") and cx.me.get(ROOM) <= 1:   # 정의 '턴 종료시 1 감소'가 이 훅 뒤에 1 을 0 으로 만든다
        cx.mem["new"] = True
        cx.me.st[NEW] = [1, 1]
        cx.me.add("맥동", 0, 5)
        cx.me.add("신속", 1, nxt=True)
