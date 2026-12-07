"""약지 야수파 스튜던트 뫼르소: 스킬 3 코인 추가 (체력 50% 미만이거나 [찢긴 색채] 5 이상), [야수파 - 마스크 드 시앵] 획득과 효과."""
import re

NOTE = ("2026-12-07 뫼르소 점검에서 추가. "
        "(1) 스킬 3 '[사용시] 자신의 체력이 50% 미만이거나 대상의 찢긴 색채가 5 이상이면, 스킬의 3코인이 1개 추가되고 모든 코인이 [파괴 불가 코인]으로 변경됨 "
        "/ 추가된 코인의 공격 적중 시 대상의 (찢긴 색채/3)만큼 [출혈] 또는 [침잠] 위력을 무작위로 부여 (각각 최대 3, 소수점 버림)': 공통 규칙이 읽지 못했다 "
        "-> 그 턴만 스킬 데이터에 3코인 사본을 붙이고 (합·피해 모두 코인 4개), 추가 코인 적중 시 3코인의 부여(출혈·침잠 횟수 2, [찢긴 색채 [루주]] 1)와 "
        "무작위 위력 부여 (한 단위씩 반반, 각각 최대 3)를 스크립트가 낸다. 파괴 불가 코인은 공통 엔진 몫. 찢긴 색채는 [루주]와 [블뢰]를 더함. "
        "(2) 패시브 '턴 종료 시 이번 전투 동안 자신이 [찢긴 색채 [루주]]를 10 이상 부여했으면 [야수파 - 마스크 드 시앵] 얻음': 공통 규칙은 매 턴 절반 확률 "
        "-> 자신의 코인 적중으로 대상 [찢긴 색채 [루주]]가 늘어난 양을 전투 동안 더해 10 이상이면 얻는다 (OWNS). "
        "(3) [야수파 - 마스크 드 시앵] 정의 '대상의 찢긴 색채 3당 가하는 피해량 +5% (최대 15%)', '기본 스킬로 부여하는 출혈, 침잠 위력 부여량 +1': "
        "피해량은 TEXT 로 공통 규칙이 읽는 꼴의 스킬 줄로 더하고 ('자신에게 [마스크]가 있으면, 대상의 [찢긴 색채 [루주]] 3당 피해량 +5% (최대 15%)'), "
        "위력 부여량 +1 은 코인 적중 시 그 코인이 [출혈]·[침잠] 위력을 부여하면 1 더 준다 (공통 '부여량' 규칙은 횟수만 주는 코인에도 붙어 쓰지 않음). "
        "넣지 않은 것: 정의 '기본 스킬 적중 전 대상에게 출혈이 없으면 출혈 횟수 2 증가' (팀 출혈 공급으로 대상에게 출혈이 늘 있음), "
        "[결점 보완] (도슨트 로쟈 편성 몫)")
MASK = "야수파 - 마스크 드 시앵"
RO, BL = "찢긴 색채 [루주]", "찢긴 색채 [블뢰]"
S3 = 1051503
OWNS = {MASK}
SOURCES = {"me": {MASK}}
_ADD = (f"자신에게 [{MASK}]이 있으면, 대상의 [{RO}] 3당 피해량 +5% (최대 15%)",)


def TEXT(ident):
    for s in ident["skills"]:
        if s.get("def_type") == "ATTACK":
            s["desc_kr"] = "\n".join([s["desc_kr"], *_ADD])
    return ident


def setup(cx):
    cx.mem["given"] = 0


def _torn(t):
    return t.get(RO) + t.get(BL)


def skill_use(cx, skill):
    m = cx.mem
    m["ro"] = cx.tg.get(RO)
    if skill["id"] == S3 and (cx.me.hp < 0.5 * cx.hpmax or _torn(cx.tg) >= 5):
        skill["coins"].append(dict(skill["coins"][2], desc_kr=[]))
        m["extra"] = skill


def coin_hit(cx, skill, i, head, crit):
    t, m = cx.tg, cx.mem
    mask = 1 if cx.me.get(MASK) else 0
    if mask:   # 마스크: 기본 스킬로 부여하는 출혈·침잠 위력 +1
        for x in skill["coins"][i].get("desc_kr", []):
            for kw, nm in (("Laceration", "[출혈]"), ("Sinking", "[침잠]")):
                if f"{nm} 횟수" not in x and re.search(re.escape(nm) + r" \d+ 부여", x):
                    t.add(kw, 1)
    if m.get("extra") is skill and i == len(skill["coins"]) - 1:   # 추가된 3코인 사본
        t.add("Laceration", 0, 2)
        t.add("Sinking", 0, 2)
        t.add(RO, 1 + mask)
        k = _torn(t) // 3
        r = cx.rnd
        lac = sum(1 for _ in range(k) if r.random() < 0.5)
        lac, sink = min(3, lac), min(3, k - lac)
        if lac:
            t.add("Laceration", lac + mask)
        if sink:
            t.add("Sinking", sink + mask)
    v = t.get(RO)
    if v > m.get("ro", 0):   # 이 코인으로 늘어난 [찢긴 색채 [루주]] (자신이 부여한 몫)
        m["given"] += v - m.get("ro", 0)
    m["ro"] = v


def turn_end(cx):
    m = cx.mem
    sk = m.pop("extra", None)
    if sk is not None:   # 붙였던 코인 사본을 뗀다
        sk["coins"].pop()
    if m["given"] >= 10 and not cx.me.get(MASK):
        cx.me.add(MASK, 1)
