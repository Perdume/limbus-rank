"""라만차랜드 공주 로쟈: 패시브 '경혈의 가시' [피어나는 가시] 공급, 가시 단계 부여량 보너스, 피격 출혈, [축제의 열기] 피해량."""
import random

NOTE = ("2026-12-07 로쟈 미반영 점검. 공통 규칙은 이 인격 패시브를 하나도 읽지 않았고 ('아군'·'캐릭터' 줄), [피어나는 가시]·[축제의 열기] 정의도 쓰지 않았다. "
        "(1) 패시브 '경혈의 가시' '자신을 제외한 아군이 [출혈] 피해를 받거나 [혈찬]을 소모할 때마다 [피어나는 가시] 1 (턴 당 최대 5회)': "
        "아군의 출혈·혈찬 소모는 시뮬 밖이라 가정으로 턴마다 최대 5회 중 절반 확률씩(이항 5 x 0.5, 평균 2.5) 턴 종료에 준다. "
        "패시브 '피를 피워내..'(아군 [출혈] 위력을 깎아 가시)는 아군 출혈을 몰라 넣지 않음. "
        "(2) [피어나는 가시] 정의: 10 이 차면 2단계, 20 이 차면 3단계 (1단계 최대 10, II 20, III 30) -> "
        "'기본 스킬 코인 효과의 출혈, 파열 위력 부여량 + (현재 단계 - 1)': 그 코인이 데이터에서 [출혈]·[파열] 위력을 주면 대상에게 그만큼 더 준다. "
        "'피격 시 공격자에게 출혈 1 부여 후 수치 1 감소': 이번 턴 피격했으면 턴 종료에 한 번 (근사). 방어 레벨은 넣지 않음. "
        "(3) [축제의 열기] 정의 '출혈이 부여된 대상에게 가하는 피해량 +(수치 x 1.5)%, 혈찬을 소모하거나 얻는 스킬이면 대신 +(수치 x 3)%': "
        "S3·피날레 [사용시] 자신에게 이번 턴과 다음 턴 3/5 + [누적 소모 혈찬] 50당 1 (최대 10). TEXT 로 패시브 줄 "
        "'대상의 [출혈]이 1 이상이면, 자신의 [축제의 열기] 1당 피해량 +1.5% (최대 15%)' 를 더하고, 혈찬을 소모하는 S1·S2 에는 같은 줄을 한 번 더 붙여 3% 로 만든다")
THORN, FEVER, BLOOD = "피어나는 가시", "축제의 열기", "누적 소모 혈찬"
SOURCES = {"me": {FEVER}}
OWNS = {FEVER}
S1, S2, S3, FIN = 1091101, 1091102, 1091103, 1091105
FEVER_BASE = {S3: 3, FIN: 5}
FEVER_LINE = f"대상의 [출혈]이 1 이상이면, 자신의 [{FEVER}] 1당 피해량 +1.5% (최대 15%)"
PASSIVE = "경혈의 가시"
SUPPLY_N, SUPPLY_P = 5, 0.5


def TEXT(ident):
    for p in ident.get("passives", []):
        if p.get("name_kr") == PASSIVE:
            p["desc_kr"] = p["desc_kr"] + "\n" + FEVER_LINE
    for s in ident.get("skills", []):
        if s["id"] in (S1, S2):
            s["desc_kr"] = s["desc_kr"] + "\n" + FEVER_LINE
    return ident


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다
    cx.mem["fever_until"] = -1


def turn_start(cx):
    if cx.turn > cx.mem["fever_until"]:
        cx.me.st.pop(FEVER, None)


def skill_use(cx, skill):
    b = FEVER_BASE.get(skill["id"])
    if b:
        cx.me.st[FEVER] = [min(10, b + int(cx.me.get(BLOOD)) // 50), 1]
        cx.mem["fever_until"] = cx.turn + 1


def _stage(v):
    return 1 + (v >= 10) + (v >= 20)


def coin_hit(cx, skill, i, head, crit):
    bonus = _stage(cx.me.get(THORN)) - 1
    if not bonus:
        return
    for b in skill.get("buffs", ()):
        if b["when"] != f"coin{i + 1}" or b["side"] != "enemy" or b["keyword"] not in ("Laceration", "Burst") or not b["potency"]:
            continue
        sc = b["script"]
        if ("Head" in sc and not head) or ("Tail" in sc and head):
            continue
        cx.tg.add(b["keyword"], bonus, 0)


def turn_end(cx):
    u = cx.me
    if cx.hurt and u.get(THORN) > 0:
        cx.tg.add("Laceration", 1, 0)
        u.spend(THORN, 1)
    n = sum(1 for _ in range(SUPPLY_N) if cx.mem["r"].random() < SUPPLY_P)
    if n:
        u.add(THORN, n)
