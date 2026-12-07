"""남부 디에치 협회 4과 이상: [버림] (S1·S2 [사용시] 가장 높은 등급 스킬 버림) -> [탐구한 지식]·'버려지면' 보호막, 패시브 보호막 조건."""
import random

NOTE = ("[탐구한 지식] 정의: 마지막으로 버린 스킬의 등급 (기본값 1). 시뮬에 [버림]이 없어 늘 1 이었다 (2026-12-07 이상 미반영 점검). "
        "S1 지식 소모·S2 잠궈닫기 '[사용시] 자신의 모든 스킬 슬롯에서 등급이 가장 높은 스킬 1개를 버림': 시뮬은 손패 2장 중 등급이 높은 것을 쓰므로 "
        "남은 한 장이 버려진다. S1 을 쓸 때 남은 장은 S1, S2 를 쓸 때는 덱 비율(S1 3장, S2 2장 중 쓴 1장 뺌)로 S2 1/4, S1 3/4 (가정, 손패를 스크립트가 못 봄). "
        "버린 등급으로 [탐구한 지식]을 정하고, 버린 스킬의 '이 스킬이 버려지면 ([탐구한 지식] x 최대 체력의 3/6/12%)만큼 보호막' 을 준다. "
        "공통 규칙은 이 보호막 줄을 그 스킬을 쓸 때 절반으로 붙였다: TEXT 로 지운다. "
        "패시브 '가라앉는 지식' 둘째 문장 '보호막이 있는 동안 피격 시 침잠 1 추가' 는 공통 규칙이 조건 없이 늘 붙였다: TEXT 로 지우고 "
        "공격 종료 때 이번 턴 피격했고 보호막이 남아 있으면 1 준다 (첫 문장의 피격 이벤트와 같은 턴당 1회 단위). "
        "수비 '탐구 몰입' 의 무작위 2장 버림은 시뮬이 수비를 쓰지 않아 넣지 않음")
K = "탐구한 지식"
S1, S2 = 1010801, 1010802
SHIELD_PCT = {1: 3, 2: 6, 3: 12}   # 버린 스킬 등급 -> 최대 체력 %
P_S2 = 0.25
DISCARD_LINE = "이 스킬이 버려지면"
PASSIVE = "가라앉는 지식"
EXTRA = "보호막이 있는 동안 피격 시 침잠 1 추가 부여 (최대 4회)"


def TEXT(ident):
    for s in ident.get("skills", []):
        d = s.get("desc_kr", "")
        if DISCARD_LINE in d:
            s["desc_kr"] = "\n".join(x for x in d.split("\n") if DISCARD_LINE not in x)
    for p in ident.get("passives", []):
        if p.get("name_kr") == PASSIVE:
            p["desc_kr"] = p.get("desc_kr", "").replace(". " + EXTRA, "").replace(EXTRA, "")
    return ident


def setup(cx):
    # 공용 난수를 쓰면 앞면·합 판정이 흔들린다: 공용 난수 상태에서 (소비 없이) 씨앗을 뽑는다
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))


def skill_use(cx, skill):
    sid = skill["id"]
    if sid not in (S1, S2):
        return
    g = 2 if sid == S2 and cx.mem["r"].random() < P_S2 else 1
    u = cx.me
    cur = u.get(K)
    if cur != g:
        u.add(K, g - cur)
    u.add("보호막", cx.hpmax * SHIELD_PCT[g] * g / 100)


def attack_end(cx, skill):
    if cx.hurt and cx.me.get("보호막") > 0:
        cx.tg.add("Sinking", 1, 0)
