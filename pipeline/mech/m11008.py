"""남부 섕크 협회 4과 부장 싱클레어: 속도 최댓값 패시브, 속도 차이 코인 위력, [결투 선포 - 싱클레어], S3 [취약] (2026-12-07 인격별 점검)."""
import random

NOTE = ("패시브 '잠든 살기' 첫 줄 '턴 종료 시 [호흡] 횟수 5당 다음 턴 자신의 속도 최대 값 +2 (최대 6)'은 읽히지 않았다. 턴 끝 [호흡] 횟수로 다음 턴 "
        "속도 최댓값을 올리고, 공통 규칙이 굴린 속도를 넓어진 범위에서 다시 뽑는다 (공용 난수를 흔들지 않게 따로 굴림). "
        "S2·S3 '자신의 속도가 대상보다 높을수록 코인 위력 +1 (속도 차이 2 당 코인 위력 +1. 최대 N)'은 '빠르면 늘 +2'로 읽혔다 (S3 상한 3 도 2 로). "
        "TEXT 가 '자신의 속도가 대상보다 높으면, 속도 차이 2당 코인 위력 +1 (최대 N)'으로 고쳐 쓴다. "
        "[결투 선포 - 싱클레어]는 대상에게 거는 표식인데 정의 효과('부여한 캐릭터가 부여된 캐릭터와 합 진행 시 합 위력 +1, 공격 적중 시 다음 턴에 "
        "신속 1 (턴 당 최대 4회)')를 자신이 가진 것으로만 찾아 0 이었다. 대상에게 표식이 있으면 스킬 동안 [합 위력 증가] 1, 코인 적중마다 다음 턴 [신속] 1 (턴당 4). "
        "S3 '[합 승리시] 적 슬롯의 공격 스킬과 [1대1 대결]을 진행했으면, 적중 시 [취약] 1 부여 (턴 당 최대 2)'는 반반 1 번이었다. 보스 하나와 합하는 "
        "시뮬에서는 합 승리면 1대1 대결이라 보고 코인 적중마다 [취약] 1 (턴당 2). "
        "S3 '[합 승리시] [호흡] 횟수 10 소모 … 대신 (x 2)'와 크리티컬 피해량 +50% 는 공통 규칙 몫 ('대신' 줄, 크리티컬 배율). "
        "2026-12-11 Gemini 대조: 그 '대신' 줄은 본 효과와 갈래가 한 줄이라 공통 규칙이 통째로 버리고 있었다 (S3 합 승리 [호흡] 0). 공통 규칙이 "
        "한 줄을 둘로 나누게 고쳤고 (sim.split_alt), 갈래 조건 '대상이 [결투 선포 - 싱클레어] 대상인 경우'는 이 인격만의 말투라 TEXT 가 "
        "'대상에게 [결투 선포 - 싱클레어]가 있으면'으로 고쳐 쓴다. "
        "'횟수 10 소모. 소모한 횟수만큼 [호흡]' 은 소모량이 변하는 말 (영문 'Gain [Breath] equal to [Breath] Count consumed')이라 "
        "10 보다 적으면 있는 만큼 쓴다고 보고 TEXT 가 '최대 10까지 소모' 로 바꾼다 (공통 규칙의 'N 소모' 는 N 이 없으면 0; 가정). "
        "둘째·셋째 줄(모든 아군이 더 빠름, 가장 빠른 아군 회피)은 팀 조건이라 범위 밖")
S2, S3 = 1100802, 1100803
SPEED_LINE = "자신의 속도가 대상보다 높을수록 코인 위력 +1 (속도 차이 2 당 코인 위력 +1. 최대 {n})"
DUEL = "결투 선포 - 싱클레어"
SPD = [4, 8]   # 속도 범위: TEXT 가 데이터 값으로 채운다


def TEXT(ident):
    SPD[:] = [ident.get("speed_min") or 4, max(ident.get("speed_min") or 4, ident.get("speed_max") or 8)]
    for s_ in ident["skills"]:
        for n in (2, 3):
            s_["desc_kr"] = s_["desc_kr"].replace(SPEED_LINE.format(n=n), f"자신의 속도가 대상보다 높으면, 속도 차이 2당 코인 위력 +1 (최대 {n})")
        if s_["id"] == S3:
            s_["desc_kr"] = "\n".join(l_ for l_ in s_["desc_kr"].split("\n") if "[1대1 대결]" not in l_)
            s_["desc_kr"] = s_["desc_kr"].replace(f"대상이 [{DUEL}] 대상인 경우", f"대상에게 [{DUEL}]가 있으면")
            s_["desc_kr"] = s_["desc_kr"].replace("자신의 [호흡] 횟수 10 소모.", "자신의 [호흡] 횟수를 최대 10까지 소모.")
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(l_ for l_ in p["desc_kr"].split("\n") if not l_.startswith("턴 종료 시 [호흡] 횟수 5당"))
    return ident


def setup(cx):
    cx.mem.update(r=random.Random(hash(cx.rnd.getstate()[1])), up=0, clash=0, haste=0, vul=0)


def turn_start(cx):
    m = cx.mem
    m["haste"] = m["vul"] = 0
    if m["up"]:
        lo, hi = SPD
        cur = cx.me.state.get("속도", lo)
        base = cur - cx.me.get("신속") + cx.me.get("속박")
        if lo <= base <= hi:   # 공통 규칙의 굴림을 넓어진 범위 [lo, hi + up] 의 굴림으로 바꾼다
            cx.me.state["속도"] = cur - base + m["r"].randint(lo, hi + m["up"])


def _duel(cx):
    return any(k.startswith("결투 선포") for k in cx.tg.st)


def skill_use(cx, skill):
    if _duel(cx):
        cx.me.add("합 위력 증가", 1)
        cx.mem["clash"] = 1


def coin_hit(cx, skill, i, head, crit):
    m = cx.mem
    if _duel(cx) and m["haste"] < 4:
        cx.me.add("신속", 1, nxt=True)
        m["haste"] += 1
    if skill["id"] == S3 and cx.won and m["vul"] < 2:
        cx.tg.add("취약", 1)
        m["vul"] += 1


def _off(cx):
    if cx.mem["clash"]:
        cx.me.spend("합 위력 증가", 1)
        cx.mem["clash"] = 0


def attack_end(cx, skill):
    _off(cx)


def turn_end(cx):
    _off(cx)
    cx.mem["up"] = min(6, 2 * (cx.me.get("Breath", True) // 5))
