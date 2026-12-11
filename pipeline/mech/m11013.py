"""동부 엄지 솔다토II 싱클레어: [작열 추진탄] 소모 보상, S3 화상 부여, [진동 - 작열] 폭발 피해 (2026-12-07 인격별 점검)."""
NOTE = ("패시브 '총검술' 둘째 줄 '스킬이나 패시브로 [작열 추진탄]을 소모했다면, 다음 턴에 소모한 만큼 [피해량 증가] (최대 3)'은 공통 규칙이 "
        "1 로 올리는 이벤트로 읽어 양이 틀렸다. 스크립트가 스킬마다 소모한 탄 수를 세어 다음 턴 [피해량 증가]로 준다 (TEXT 로 그 줄을 뺀다). "
        "셋째 줄 '[작열 추진탄]이 없는 경우에도 공격이 취소되지 않는 대신 … [화상] 부여 … 효과가 발동하지 않음'은 부정문인데 코인 적중마다 "
        "반반 화상 1 로 읽혔다. TEXT 로 뺀다 (탄은 15개로 시작하고 S3 만 3개씩 써서 8턴 안에 바닥나지 않는다). "
        "S3 코인 화상 부여 데이터(IfHasStack_FireBulletPropellant1)는 설명문에 조건 줄이 없어 반반으로 주었다. 같은 까닭으로 늘 주도록 TEXT 가 데이터 조건을 뗀다. "
        "[진동 - 작열] 정의 '진동 폭발 시 (진동 위력과 화상 위력의 합/2)만큼 분노 피해를 입고 화상 횟수 1 감소'는 표식만 두고 피해가 없었다. "
        "대상이 [진동 - 작열]이면 진동 폭발마다 그 피해를 키워드 피해로 더하고 [화상] 횟수 1 을 뺀다 (폭발 수: S3 3코인 3회(탄을 썼으므로), "
        "S2 2코인은 대상 [진동] 6 이상이면 1회). '탄환 상납'(아군 [탄환] 보급)은 팀 효과라 범위 밖. "
        "2026-12-11 Gemini 대조: S1 '대상의 [진동]이 특수 진동이면, 합 위력 +1' 과 S2 '대상의 특수 진동이 10 이상이면, 기본 위력 +2' 를 "
        "공통 규칙이 보통 [진동]으로 읽어 진동만 있으면 늘 켜졌다. 이 인격이 거는 특수 진동은 [진동 - 작열] 하나라 TEXT 가 그 이름으로 바꾼다 "
        "(표식이 있으면 값은 대상 [진동] 위력, sim.Unit.get). 팀원이 거는 다른 특수 진동은 모형 밖")
AMMO, BURN, VIB, IGN = "작열 추진탄", "Combustion", "Vibration", "진동 - 작열"
S1, S2, S3 = 1101301, 1101302, 1101303
SPECIAL = {S1: ("대상의 [진동]이 특수 진동이면", f"대상에게 [{IGN}]이 있으면"),
           S2: ("대상의 특수 진동이 10 이상이면", f"대상의 [{IGN}]이 10 이상이면")}
DROP = ("스킬이나 패시브로 [작열 추진탄]을 소모했다면", "[작열 추진탄]을 소모하는 코인을 굴릴 때")
COND_SCRIPT = "GiveBuffOnSucceedAttackIfHasStack_FireBulletPropellant1"


def TEXT(ident):
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(l_ for l_ in p["desc_kr"].split("\n") if not l_.startswith(DROP))
    for s_ in ident["skills"]:
        if s_["id"] in SPECIAL:
            s_["desc_kr"] = s_["desc_kr"].replace(*SPECIAL[s_["id"]])
        if s_["id"] == S3:
            s_["buffs"] = [{**b, "script": "GiveBuffOnSucceedAttack"} if b["script"] == COND_SCRIPT else b for b in s_["buffs"]]
    return ident


def skill_use(cx, skill):
    cx.mem["ammo"] = cx.me.get(AMMO)


def _bursts(cx, n):
    tg = cx.tg
    for _ in range(n):
        if not (tg.st.get(IGN) and tg.get(VIB)):
            return
        cx.kw += (tg.get(VIB) + tg.get(BURN)) / 2
        tg.tick(BURN)


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S3 and i == 2:
        _bursts(cx, 3 if cx.mem.get("ammo", 0) >= 3 else 1)
    elif skill["id"] == S2 and i == 1 and cx.tg.get(VIB) >= 6:
        _bursts(cx, 1)


def attack_end(cx, skill):
    used = cx.mem.get("ammo", 0) - cx.me.get(AMMO)
    if used > 0:
        cx.me.add("피해량 증가", min(3, used), nxt=True)
