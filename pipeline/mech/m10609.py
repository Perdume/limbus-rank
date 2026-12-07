"""20구 유로지비 홍루: 패시브 '진동 폭발 수만큼 다음 턴 [피해량 증가]', S3 [진동 - 반향]·[진폭 얽힘], S3 코인 4 자기 진동 폭발."""
import copy

NOTE = ("패시브 '턴 종료 시 이번 턴에 자신이 [진동 폭발]을 시킨 횟수만큼 다음 턴에 [피해량 증가]를 얻음 (최대 3)': 공통 규칙은 숫자 없는 획득으로 읽어 "
        "그 턴에 [피해량 증가] 1 로 설정하고 바로 턴 끝 한 턴 버프 삭제에 지워져 사실상 0 이었다 (2026-12-07 점검). "
        "TEXT 가 줄을 '[진동 폭발] 시 [진동 폭발 기록] 1 얻음' 으로 바꿔 공통 규칙의 진동 폭발 이벤트로 횟수를 세고, 스크립트가 턴 종료에 그 수(최대 3)만큼 "
        "다음 턴 [피해량 증가]를 넣고 기록을 비운다. "
        "S3 코인 1 '[적중시] 스킬 사용시 [진동] 횟수를 소모했다면, [진동 - 반향]으로 [진폭 얽힘]': 공통 규칙은 조건을 못 읽어 표식 두 개를 절반 확률로 걸기만 했다. "
        "[진동 - 반향] 정의 '진동 폭발 시 {0}만큼 나태 피해', [진폭 얽힘] 정의 '대상의 진동 계열을 진동 - 중첩으로 합침, 턴 종료시 진동으로 변환' -> "
        "이 스킬에서 [진동] 횟수를 소모했으면 그 턴 남은 진동 폭발마다 대상 [진동] 위력만큼 피해를 더한다 (키워드 피해 몫). "
        "S3 코인 4 '- 소모한 [진동] 횟수가 15 미만이면, 위 효과 발동 후 자신에게도 [진동 폭발]': 공통 규칙은 대상 진동 폭발로 읽어 절반 확률로 적에게 피해를 냈다 -> "
        "TEXT 가 줄을 뺀다 (자신의 진동 폭발은 자기 흐트러짐 게이지만 깎는 위험이라 피해 쪽에서는 0). "
        "가정: 패시브 조건(나태 6 보유)은 시뮬의 다른 패시브처럼 늘 켜진 것으로 본다. "
        "엔진 공통 규칙 몫으로 남긴 것: S3 '[진동] 횟수 10 소모하여 +2 / 15 소모하여 +3' 이 누적 소모로 둘 다 켜지는 것, 코인 3·4 '10 이상 소모했다면' 조건")
REC = "진동 폭발 기록"
SOURCES = {"me": {REC}}
PSV = "턴 종료 시 이번 턴에 자신이 [진동 폭발]을 시킨 횟수만큼 다음 턴에 [피해량 증가]를 얻음 (최대 3)"
S3 = 1060903
VIB = "Vibration"


def TEXT(ident):
    j = copy.deepcopy(ident)
    for p in j["passives"]:
        p["desc_kr"] = "\n".join(f"[진동 폭발] 시 [{REC}] 1 얻음" if x.strip() == PSV else x for x in p["desc_kr"].split("\n"))
    for s in j["skills"]:
        if s["id"] != S3:
            continue
        for k, c in enumerate(s["coins"]):
            out = []
            for x in c["desc_kr"]:
                x = "\n".join(y for y in x.split("\n") if "자신에게도 [진동 폭발]" not in y)
                if k == 0 and "[진폭 얽힘]" in x:
                    continue   # 스크립트가 맡는다
                if x.strip():
                    out.append(x)
            c["desc_kr"] = out
    return j


def turn_start(cx):
    cx.mem["ent"] = False


def skill_use(cx, skill):
    cx.mem["ent"] = False
    cx.mem["rec"] = cx.me.get(REC)


def coin_hit(cx, skill, i, head, crit):
    if skill.get("id") != S3:
        return
    if i == 0 and cx.spent.get(VIB, 0) > 0:
        cx.mem["ent"] = True
    n = cx.me.get(REC) - cx.mem.get("rec", 0)
    cx.mem["rec"] = cx.me.get(REC)
    if cx.mem["ent"] and n > 0:
        cx.kw += n * cx.tg.get(VIB)


def turn_end(cx):
    n = cx.me.get(REC)
    if n:
        cx.me.st.pop(REC, None)
        cx.me.add("피해량 증가", min(3, n), nxt=True)
