"""검계 살수 파우스트: 대상의 [홍매화] 정의와 [홍매화] 부여 전부 (2026-12-07 파우스트 점검)."""
import random

NOTE = ("[홍매화] 정의 (대상, 최댓값 10): 메인 타겟이면 피격 시 크리티컬 확률 +10%, 크리티컬로 피격 시 수치의 절반만큼 [출혈] 위력을 얻고 "
        "받는 크리티컬 피해량 +(수치 x 3)%, 피격 시 1 감소. 공통 규칙은 대상 자원 정의를 안 읽어 홍매화가 쌓이기만 했다. "
        "부여는 스크립트가 모두 낸다 (OWNS): S1 3코인 크리티컬 1, S2 2코인 크리티컬 2, S3 1·2코인 크리티컬 5, "
        "패시브 '크리티컬 적중 시 [홍매화] 1 부여, 대상의 [홍매화]가 10이면 대신 방어 레벨 감소 1 (최대 6회)' (전에는 패시브 줄이 말없이 절반, '대신' 쪽 없음; "
        "6회는 턴당으로 읽음, 가정). S3 '이 스킬로 크리티컬 적중 시 [홍매화]가 감소하지 않음'. "
        "크리티컬 +10%: 시뮬이 [호흡]으로 정한 크리티컬이 아닌 적중을 0.1/(1-호흡 확률) 확률로 크리티컬로 바꿔 (전체 확률 = 호흡 확률 + 0.1) "
        "크리티컬 배율 1.2 의 차이만큼 피해를 더하고 [호흡] 횟수 1 을 쓴다 (시뮬의 크리티컬과 같게). 받는 크리티컬 피해량 증가는 크리티컬 몫(0.2)에 더하는 것으로 본다. "
        "판정 순서: 이번 적중 피해는 적중 전 홍매화로, 그다음 출혈·감소, 그다음 코인의 크리티컬 부여")
BLOSSOM, BREATH = "홍매화", "Breath"
OWNS = {BLOSSOM, "방어 레벨 감소"}   # 패시브 '대신 방어 레벨 감소 1' 도 스크립트가 낸다 (2026-12-11: 공통 규칙이 괄호 없는 상태 이름을 읽게 되어 두 번 주지 않게)
SOURCES = {"tg": {BLOSSOM}}
S1, S2, S3 = 1020801, 1020802, 1020803
GIVE = {(S1, 2): 1, (S2, 1): 2, (S3, 0): 5, (S3, 1): 5}


def setup(cx):
    # 추가 크리티컬 판정은 따로 굴린다 (공용 난수를 쓰면 다른 판정이 흔들린다). 씨앗은 공용 난수 상태에서 (소비 없이)
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))


def turn_start(cx):
    cx.mem["dl"] = 0


def coin_hit(cx, skill, i, head, crit):
    tg, sid = cx.tg, skill.get("id")
    n = tg.get(BLOSSOM)
    d = cx.me.state.get("_hit", 0.0)
    out = 0.0
    if n and not crit:
        pb = min(1.0, cx.me.get(BREATH) * 0.05)
        if pb < 1.0 and cx.mem["r"].random() < 0.1 / (1.0 - pb):
            crit = True
            out += d * 0.2
            if cx.me.get(BREATH):
                cx.me.tick(BREATH)
            d *= 1.2
    if crit and n:
        out += d / 1.2 * 0.03 * n
        tg.add("Laceration", n // 2)
    if n and not (crit and sid == S3):
        tg.add(BLOSSOM, -1)
    if crit:
        g = GIVE.get((sid, i), 0)
        if g:
            tg.add(BLOSSOM, g)
        if tg.get(BLOSSOM) >= 10:
            if cx.mem.get("dl", 0) < 6:
                cx.mem["dl"] = cx.mem.get("dl", 0) + 1
                tg.add("방어 레벨 감소", 1)
        else:
            tg.add(BLOSSOM, 1)
    return out
