"""르누아르 B3F 건조장 이상: [탄환 - 죄수]·[인력 충원]·[무두질된 죄수], 패시브 '태너리 규칙'과 '퍼니싱 버니싱 피니싱'."""
import random

NOTE = ("[인력 충원]: 턴 종료 시 [탄환 - 죄수]가 6 미만이면 [보존] 횟수 2당 탄환 1 (최대치까지). "
        "탄환을 소모한 코인이 적중하면 소모한 만큼 대상에게 [무두질된 죄수] (정의: 소모하여 적중 시 소모한 수치만큼 메인 타겟에게 부여). "
        "패시브 '태너리 규칙' (2026-12-07 이상 미반영 점검): 공통 규칙은 규칙 위반 조건을 '상시'로 읽어 한 번도 발동하지 않아 "
        "[규칙위반에의하는벌칙]이 0 에 머물고 '퍼니싱 버니싱 피니싱'이 나가지 않았다. TEXT 로 패시브를 지우고 여기서 돌린다. "
        "턴 시작: 대상 [태너리 규칙 위반]이 3 이면 벌칙 1 과 [보존] 횟수 4. 아니면 규칙 셋 중 하나를 무작위로 건다. "
        "규칙 정의는 '전투 시작 시 가장 왼쪽 공격 스킬로 지정한' 쪽을 본다: 보스는 늘 공격 스킬을 쓰므로 '공격 스킬 지정 금지'는 늘 위반, "
        "'수비 스킬 지정 금지'는 위반 없음, '르누아르 지정 금지'는 보스가 이상을 지정할 확률 1/6 (편성 6명 중 하나, 가정). "
        "위반하면 위반 1 (최대 3, 줄지 않음), 벌칙 1 (최대 5), [보존] 횟수 4. "
        "벌칙 3 이상이면 기본 공격 스킬(S1~S3) 종료 시 턴당 1회 일방 공격 '퍼니싱 버니싱 피니싱' 후 벌칙 3 감소. "
        "합에서 져 공격 종료가 없으면 턴 종료 때 낸다 (스킬 종료는 합 결과와 무관, 가정). "
        "퍼니싱 피해: 기본 12 + 코인 14 (앞면 확률 기댓값), 대상 [진동]+[무두질된 죄수] 4당 최종 위력 +1 (최대 3), "
        "[보존] 횟수 3 소모해 최종 위력 +2·피해량 +40%, [보존] 위력 3 이상이면 최종 위력 +2·피해량 +60%, 코인 피해량 +120%, "
        "위반 1당 받는 피해량 +20% (정의), 공격 레벨 보정 5 + 자신 공격 레벨 증가 + 대상 방어 레벨 감소, 크리티컬은 [호흡] 확률 기댓값 x1.2, "
        "적중 추가 타격 피해 ([무두질된 죄수] x 5)% (최대 20%). 적중 시 [보존] 횟수 4, [진동] 4, [진동 폭발] (진동 위력 절반을 키워드 피해, 진동 횟수 1 감소). "
        "기본 공격 스킬 코인은 위반 1당 받는 피해량 +5% (정의) 를 코인 피해에 곱해 더한다. "
        "위반 수는 대상 상태로 두지 않고 스크립트 장부로만 센다 (공통 규칙이 대상 상태 정의를 읽게 되어도 두 번 세지 않게). "
        "넣지 않은 것: [진동 폭발]의 흐트러짐 손상, [무두질된 죄수] 정의의 방어 레벨 감소 (대상 고유 상태 정의는 공통 규칙 몫), "
        "흐트러진 보스 내성 배율")
SOURCES = {"me": {"탄환 - 죄수"}, "tg": {"무두질된 죄수"}}
B, P, T, CAP = "탄환 - 죄수", "보존", "무두질된 죄수", 6
RULES = "태너리 규칙"
BASIC = (1011701, 1011702, 1011703)
V_MAX, PEN_MAX, PEN_USE = 3, 5, 3          # [태너리 규칙 위반] 최댓값, [규칙위반에의하는벌칙] 최댓값, 퍼니싱 사용 문턱·감소
P_RENOIR = 1 / 6                            # 보스가 이상을 지정할 확률 (편성 6명, 가정)
PBF_BASE, PBF_COIN, PBF_LVL = 12, 14, 5     # 퍼니싱 버니싱 피니싱: 기본 위력, 코인 위력, 공격 레벨 보정
PBF_COIN_DMG = 1.2                          # 코인 '피해량 +120%'
V_BASIC, V_PBF = 0.05, 0.20                 # 위반 1당 받는 피해량: 기본 공격 스킬, 퍼니싱


def TEXT(ident):
    for p_ in ident.get("passives", []):
        if p_.get("name_kr") == RULES:
            p_["desc_kr"] = ""
    return ident


def setup(cx):
    # 공용 난수를 쓰면 앞면·합 판정이 흔들린다: 공용 난수 상태에서 (소비 없이) 씨앗을 뽑는다
    cx.mem.update(r=random.Random(hash(cx.rnd.getstate()[1])), v=0, pen=0, basic=False, pbf=False)


def _pen(cx):
    cx.mem["pen"] = min(PEN_MAX, cx.mem["pen"] + 1)
    cx.me.add(P, 0, 4)


def turn_start(cx):
    m = cx.mem
    m["basic"] = m["pbf"] = False
    if m["v"] >= V_MAX:
        _pen(cx)
        return
    rule = m["r"].randrange(3)   # 0 르누아르 지정 금지, 1 공격 스킬 지정 금지, 2 수비 스킬 지정 금지
    if rule == 1 or (rule == 0 and m["r"].random() < P_RENOIR):
        m["v"] += 1
        _pen(cx)


def _heads(sp):
    return min(0.95, max(0.05, 0.5 + sp / 100))


def _pbf(cx):
    """'퍼니싱 버니싱 피니싱' 일방 공격 한 번: 직접 피해를 돌려주고 키워드 피해는 cx.kw 에 더한다."""
    me, tg, m = cx.me, cx.tg, cx.mem
    final = min(3, (tg.get("Vibration") + tg.get(T)) // 4)
    dmg = PBF_COIN_DMG + V_PBF * m["v"]
    if me.get(P, True) >= 3:
        me.spend(P, 3, True)
        m["cum"] = m.get("cum", 0) + 3
        while m["cum"] >= 10:
            m["cum"] -= 10
            me.add(P, 1, 0)
        final += 2
        dmg += 0.4
    if me.get(P) >= 3:
        final += 2
        dmg += 0.6
    dmg += min(tg.get("취약"), 10) * 0.1 + min(tg.get("타격 취약"), 10) * 0.1 + min(tg.get("나태 취약"), 10) * 0.1
    lvl = PBF_LVL + me.get("공격 레벨 증가") + tg.get("방어 레벨 감소")
    power = PBF_BASE + final + PBF_COIN * _heads(me.sp)
    crit = 1 + 0.2 * min(1.0, me.get("Breath") * 0.05)
    d = max(0, power) * (1 + lvl / (abs(lvl) + 25)) * (1 + dmg) * crit
    d *= 1 + min(0.2, 0.05 * tg.get(T))
    me.add(P, 0, 4)
    tg.add("Vibration", 4, 0)
    if tg.get("Vibration"):
        cx.kw += tg.get("Vibration") * 0.5
        tg.tick("Vibration")
    m["pen"] -= PEN_USE
    m["pbf"] = True
    return d


def _after_basic(cx):
    m = cx.mem
    if m["basic"] and not m["pbf"] and m["pen"] >= PEN_USE:
        return _pbf(cx)
    return 0.0


def skill_use(cx, skill):
    cx.mem["b"] = cx.me.get(B)
    if skill["id"] in BASIC:
        cx.mem["basic"] = True


def coin_hit(cx, skill, i, head, crit):
    now = cx.me.get(B)
    used = max(0, cx.mem.get("b", now) - now)
    if used:
        cx.tg.add(T, used)
    cx.mem["b"] = now
    if skill["id"] in BASIC and cx.mem.get("v"):
        return cx.me.state.get("_hit", 0.0) * V_BASIC * cx.mem["v"]
    return 0.0


def attack_end(cx, skill):
    return _after_basic(cx) if skill["id"] in BASIC else 0.0


def turn_end(cx):
    out = _after_basic(cx)   # 합에서 져 공격 종료가 없었던 기본 공격 스킬
    cx.mem["basic"] = False
    _refill(cx)
    return out


def _refill(cx):
    have = cx.me.get(B)
    if have >= CAP:
        return
    k = min(CAP - have, cx.me.get(P, True) // 2)
    if k:
        cx.me.spend(P, 2 * k, True)
        cx.me.add(B, k)
        # 패시브 "누적으로 [보존] 횟수를 10 소모할 때마다 [보존] 위력 1 얻음" 몫 (시뮬 본체의 누적 장부와 따로 센다)
        cx.mem["cum"] = cx.mem.get("cum", 0) + 2 * k
        while cx.mem["cum"] >= 10:
            cx.mem["cum"] -= 10
            cx.me.add(P, 1, 0)
