"""동부 엄지 카포IIII 뫼르소: [호표탄]·[맹호표탄] 장전과 탄환 코인 보너스, [천퇴성[天退星]]."""
NOTE = ("2026-12-07 뫼르소 점검에서 고친 것. 공통 규칙은 (가) [맹호표탄]을 특수 탄환 가정으로 8발 장전한 채 시작시켜 1턴부터 '초절맹호살격난참'으로 바꾸고, "
        "(나) 패시브 '천퇴성도'의 '[호표탄]을 소모하는 스킬 코인 위력 +1, 피해량 +10%' 와 '[맹호표탄]을 소모하는 스킬 코인 위력 +2, 피해량 +30%' 를 "
        "모든 스킬·모든 코인에 조건 없이 함께 붙였고, (다) [천퇴성[天退星]]을 '피격·수비' 때 얻었다. "
        "-> OWNS 로 장전 가정·잘못 읽은 획득을 빼고, TEXT 로 두 줄을 지우고 스크립트가 낸다. "
        "장전 (패시브 '삽시호', 전투당 1회): 처음으로 수비 스킬을 장착했거나 [호표탄]을 다 썼거나 흐트러졌으면 그 턴 종료 시 [맹호표탄] 8, [천퇴성[天退星]] 1, "
        "남은 [호표탄] 소멸, 흐트러짐 해제. 가정(GUARD): 스킬 1 을 쓰게 된 첫 턴에 대신 수비 스킬을 장착해 장전한다 "
        "(prydwen 평가: 장전하고 싶을 때 스킬 1 대신 수비 스킬). 그 턴 스킬 1 의 직접 피해는 빼고 쓴 [호표탄]은 돌려준다 (부여한 진동·화상은 남는 근사). "
        "탄환 코인: 설명문에 '[호표탄] 1 소모' 가 있는 코인 (장전 뒤 기본 스킬은 [맹호표탄]을 대신 소모: 정의 '호표탄의 효과가 적용됨'), "
        "'초절맹호살격난참'은 '[맹호표탄] 1 소모' 코인. 스킬을 쓸 때 남은 탄환 수만큼 앞 코인부터 (소모 가능한 만큼만) 코인 위력 +1/+2 "
        "(그 턴만 스킬 데이터 코인 위력을 올림), 피해량 +10%/+30% (코인 적중 피해에 더함, 다른 피해량 보너스와 더하기 근사), "
        "[맹호표탄] 코인은 부여하는 [화상] 위력·횟수 +2. "
        "[천퇴성[天退星]]: 속도 +1 (신(心): +3), 대상보다 속도 3 이상 높으면 피해량 +(속도 차 x 2.5)% 최대 20% (신: x 5, 최대 40%), 부여하는 [진동] 위력·횟수 +1 (신: +2). "
        "소모한 두 탄환 합이 8 이상이면 턴 종료 시 신(心)으로 바뀐다. "
        "넣지 않은 것: 파괴 불가 코인(공통 엔진 몫), [오버히트] (마지막 [맹호표탄]을 쓴 뒤 기본 스킬 합 위력 최대 -10 과 파괴 불가 코인 피해량 증가, "
        "파괴 불가 코인 모형이 생긴 뒤에 함께), 마지막 탄환 스킬의 가중치 +2 (대상 1명), '맹호의 도약'(가장 빠른 아군 지원)")
import re

TIG, SAV = "호표탄", "맹호표탄"
STAR, STAR2 = "천퇴성[天退星]", "신(心) - 천퇴성[天退星]"
SAV_MAX = 8
S1, S2, S3, XS = 1051201, 1051202, 1051203, 1051205
GUARD = True   # 스킬 1 을 쓰게 된 첫 턴에 수비 스킬 장착으로 장전 (가정)
SOURCES = {"me": {SAV, STAR, STAR2}}
OWNS = {SAV, STAR, STAR2, "오버히트"}
_DROP = ("- [호표탄]을 소모하는 스킬 코인 위력", "- [맹호표탄]을 소모하는 스킬 코인 위력")


_AGAIN = re.compile(r"-\s*\[(호표탄|맹호표탄)\]\s*소모 시,\s*효과 2회 추가 발동")


def TEXT(ident):
    for p in ident.get("passives", []):
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if not l.strip().startswith(_DROP))
    # '쾌도난마' 3코인·'초절맹호살격난참' 5코인 "[적중시] [진동 폭발]. 대상의 [진동] 횟수 1 감소 / - [호표탄] 소모 시, 효과 2회 추가 발동":
    # 공통 규칙은 둘째 줄을 읽지 못해 진동 폭발을 한 번만 냈다 (2026-12-11 Gemini 대조에서 원문을 읽다 찾음, Gemini 도 숫자를 못 넣은 줄).
    # 이 코인이 탄환을 소모했으면 같은 효과(진동 폭발, 진동 횟수 1 감소)를 두 번 더: 공통 규칙이 읽는 '소모하였다면' 조건 줄로 바꾼다
    for s in ident.get("skills", []) + ident.get("extra_skills", []):
        for c in s.get("coins", []):
            c["desc_kr"] = [_AGAIN.sub(lambda m: f"[적중시] 이 코인 효과로 [{m.group(1)}]을 소모하였다면, [진동 폭발] 2회. 대상의 [진동] 횟수 2 감소", x)
                            for x in c.get("desc_kr", [])]
    return ident


def _ammo_coins(skill, name):
    return [i for i, c in enumerate(skill.get("coins", [])) if any(f"[{name}] 1 소모" in x for x in c.get("desc_kr", []))]


def setup(cx):
    cx.mem.update({"loaded": False, "guard": False, "cum": 0, "mod": [], "bon": {}})


def turn_start(cx):
    u = cx.me
    if u.get(STAR2):
        u.state["속도"] = u.state.get("속도", 0) + 3
    elif u.get(STAR):
        u.state["속도"] = u.state.get("속도", 0) + 1
    cx.mem["t0"], cx.mem["s0"] = u.get(TIG), u.get(SAV)


def skill_use(cx, skill):
    u, m = cx.me, cx.mem
    m["sid"], m["bon"], m["cancel"] = skill["id"], {}, False
    if GUARD and not m["loaded"] and not m["guard"] and skill["id"] == S1:
        m["guard"] = m["cancel"] = True   # 이 턴은 스킬 1 대신 수비 스킬: 장전은 턴 종료 시
        return
    if skill["id"] == XS:
        coins, have, pw, dm = _ammo_coins(skill, SAV), u.get(SAV), 2, 0.3
    elif u.get(SAV):
        coins, have, pw, dm = _ammo_coins(skill, TIG), u.get(SAV), 2, 0.3
    else:
        coins, have, pw, dm = _ammo_coins(skill, TIG), u.get(TIG), 1, 0.1
    for i in coins[:have]:
        skill["coins"][i]["power"] += pw
        m["mod"].append((skill, i, pw))
        m["bon"][i] = (dm, pw == 2 and skill["id"] != XS)   # (피해량, 이 스크립트가 [맹호표탄]을 소모하는가)
    sd = u.state.get("속도", 0) - cx.tg.state.get("속도", 0)
    m["spd"] = 0.0 if sd < 3 else min(0.4, 0.05 * sd) if u.get(STAR2) else min(0.2, 0.025 * sd) if u.get(STAR) else 0.0


def coin_hit(cx, skill, i, head, crit):
    u, t, m = cx.me, cx.tg, cx.mem
    hit = cx.me.state.get("_hit", 0.0)
    if m.get("cancel"):
        return -hit
    dm, spend = m["bon"].get(i, (0.0, False))
    if spend:
        u.spend(SAV, 1)
    base = 0.5 if (skill["id"] == S3 and i == 2 and dm) else 0.0   # 쾌도난마 3코인 '[호표탄]을 소모하였다면 피해량 +50%'
    desc = " ".join(skill["coins"][i].get("desc_kr", []))
    if dm >= 0.3:   # [맹호표탄] 코인: 부여하는 [화상] 위력·횟수 +2
        if "[화상] 횟수" in desc:
            t.add("Combustion", 0, 2)
        elif "[화상]" in desc and "부여" in desc:
            t.add("Combustion", 2)
    k = 2 if u.get(STAR2) else 1 if u.get(STAR) else 0
    if k and "[진동] 횟수" in desc and "증가" in desc:
        t.add("Vibration", 0, k)
    elif k and "[진동]" in desc and "부여" in desc:
        t.add("Vibration", k)
    return hit * (dm + m.get("spd", 0.0)) / (1 + base)


def turn_end(cx):
    u, m = cx.me, cx.mem
    for skill, i, pw in m["mod"]:   # 이번 턴에 올린 코인 위력을 되돌린다
        skill["coins"][i]["power"] -= pw
    m["mod"] = []
    if m.get("cancel"):   # 수비 스킬 턴: 스킬 1 이 쓴 [호표탄]을 돌려준다
        u.add(TIG, max(0, m["t0"] - u.get(TIG)))
        m["cancel"] = False
    m["cum"] += max(0, m["t0"] - u.get(TIG)) + max(0, m["s0"] - u.get(SAV))
    if u.get(STAR) and m["cum"] >= 8:   # 천퇴성 정의: 소모한 두 탄환 합 8 이상이면 턴 종료 시 신(心)으로
        u.st.pop(STAR, None)
        u.add(STAR2, 1)
    if not m["loaded"] and (m["guard"] or (m["cum"] and not u.get(TIG)) or u.stg):
        m["loaded"] = True
        u.st.pop(TIG, None)
        u.add(SAV, SAV_MAX)
        u.add(STAR2 if m["cum"] >= 8 else STAR, 1)
        if u.stg:
            u.stg, u.stg_until = 0, -1
