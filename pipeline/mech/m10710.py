"""와일드헌트 히스클리프: [듀라한] 얻기·유지·정신력 비용 -> S3 '비탄하고, 애탄하며, 파탄하라', 비탄의 침잠 비례 우울 피해·낮은 정신력 피해량."""
import random

NOTE = ("[듀라한]을 얻는 길은 수비 스킬 '듀라한이여...!'의 '[전투 시작시] [듀라한]이 없으면, 다음 턴에 [듀라한] 1' 뿐인데 시뮬은 수비 스킬을 쓰지 않아 "
        "[듀라한]이 0 이었고, S3 의 '[듀라한]이 있으면 비탄하고, 애탄하며, 파탄하라로 발동' 변환이 절반 무작위였다. "
        "가정: [듀라한]이 없는 턴에는 P_DEF(0.5, m10711·m10810 의 수비 선택과 같은 값) 확률로 그 수비 스킬을 쓴 것으로 보고 다음 턴에 [듀라한] 1 을 준다 "
        "(수비 턴의 비용인 공격 한 번은 시뮬이 치르지 않는다, m10711 과 같은 처리). "
        "정의: 턴 종료 시 다음 턴에 1 얻음(최대 3, 정신력 -25 이하면 제거), 턴 종료 시 정신력 (15 - [관]/2) 감소 (최소 10). "
        "패시브: 턴 시작에 [듀라한]이 있으면 탑승, 탑승마다 정신력 5. 비탄의 '[턴 종료 시] [듀라한] 제거'. "
        "공격 레벨 3·[듀라한] 1당 피해량 +20% 등 보유 효과는 공통 규칙(정의 해석, 스킬 조건)이 읽는다. "
        "비탄 TEXT: 코인2 '[적중시] 대상의 [침잠]만큼 우울 속성 피해를 줌 (최대 30)'과 '[사용시] 자신의 정신력이 낮을수록 피해량이 증가 (정신력 1당 +0.3%, 최대 21%)'를 "
        "공통 규칙이 읽지 못해 지우고 스크립트가 낸다: 앞의 것은 그 코인 적중마다 대상 [침잠] 위력(최대 30)만큼 직접 피해, "
        "뒤의 것은 최대 21% = 0.3% x 70 이라 정신력 45 에서 내려간 만큼(45 - 정신력)으로 읽는다. "
        "'[공격 종료시] 정신력이 0 미만이면, 정신력 10 회복. 정신력이 0보다 낮을수록 회복량 증가 (차이 1당 2 회복, 최대 50)'는 공통 규칙이 10 만 읽어 "
        "지우고 10 + 2 x (0 - 정신력), 최대 50 으로 준다 (가정: 최대 50 은 회복량 전체). 적 처치·아군 사망 갈래와 수비 스킬 반격은 모형 밖. "
        "(2026-12-11 Gemini 대조) S3·비탄 '[공격 종료시] 이 스킬 공격으로 대상 처치시 [관] 2/3 얻음'을 공통 규칙이 '처치시'(붙여 씀)를 몰라 "
        "처치 없이 매 공격 [관]을 줬다. 엔진 SKIP_WORDS 에 '처치시'를 넣어 고침 (보스는 죽지 않으므로 0)")
DUL = "듀라한"
COF = "관"
GRIEF = (1071005,)
SOURCES = {"me": {DUL}}
OWNS = {DUL}
P_DEF = 0.5
CAP = 3
DROP = ("[적중시] 대상의 [침잠]만큼 우울 속성 피해를 줌 (최대 30)",
        "[사용시] 자신의 정신력이 낮을수록 피해량이 증가 (정신력 1당 +0.3%, 최대 21%)",
        "[공격 종료시] 정신력이 0 미만이면, 정신력 10 회복. 정신력이 0보다 낮을수록 회복량 증가 (차이 1당 2 회복, 최대 50)")


def TEXT(ident):
    for s in ident["extra_skills"]:
        if s["id"] not in GRIEF:
            continue
        s["desc_kr"] = "\n".join(l for l in s["desc_kr"].split("\n") if l.strip() not in DROP)
        for c in s["coins"]:
            c["desc_kr"] = [d for d in c["desc_kr"] if d.strip() not in DROP]
    return ident


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))


def turn_start(cx):
    cx.mem["grief"] = False
    if cx.me.get(DUL):
        cx.me.sp = max(-45, cx.me.sp - 5)   # 탑승마다 정신력 5


def skill_use(cx, skill):
    if skill["id"] in GRIEF:
        cx.mem["grief"] = True


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] not in GRIEF:
        return 0.0
    d = (cx.me.state.get("_hit") or 0) * min(0.21, 0.003 * max(0, 45 - cx.me.sp))
    if i == 1:
        d += min(30, cx.tg.get("Sinking"))
    return d


def attack_end(cx, skill):
    if skill["id"] in GRIEF and cx.me.sp < 0:
        cx.me.sp = min(45, cx.me.sp + min(50, 10 + 2 * (0 - cx.me.sp)))


def turn_end(cx):
    u = cx.me
    if u.get(DUL):
        u.sp = max(-45, u.sp - max(10, 15 - u.get(COF) / 2))
        if cx.mem.get("grief") or u.sp <= -25:
            u.st.pop(DUL, None)
        elif u.get(DUL) < CAP:
            u.add(DUL, 1)   # '턴 종료 시, 다음 턴에 1 얻음' (최대 3)
        return 0.0
    if u.sp > -25 and cx.mem["r"].random() < P_DEF:
        u.add(DUL, 1, nxt=True)   # 수비 스킬 '듀라한이여...!' [전투 시작시] 다음 턴에 [듀라한] 1
    return 0.0
