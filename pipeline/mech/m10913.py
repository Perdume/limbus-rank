"""눈물로 벼려낸 검 로쟈: [가호]·[절망]과 [지키는 검]·[꿰뚫는 검], [눈물 벼리기], [절망] 빼기 코인 스킬."""
import json
import os
import random

NOTE = ("턴 시작 시 정신력이 0 이상이면 [가호], 0 미만이면 [절망] (둘 중 하나만). "
        "[가호] 정의: 턴 시작 시 정신력 8당 [지키는 검] 1 (최대 5). [절망] 정의: 정신력 -8당 [꿰뚫는 검] 1 (최대 5). "
        "[꿰뚫는 검] 정의: 턴 시작 시 수치 1당 [공격 레벨 증가] 1. 두 검은 한 턴짜리라 턴 종료에 사라진다 (정적 데이터 VolatileBuff). "
        "[눈물 벼리기] (최대 3)는 수비 두 스킬의 '[턴 종료 시] [눈물 벼리기]가 3 미만이면 정신력 15 감소하고 1 얻음, 보유 수치 x 15 정신력 추가 감소'로만 얻는다. "
        "가정: 시뮬은 수비를 쓰지 않으므로 수비로 바꿔 쓰는 비율을 섬궁(10213)과 같은 config extra_swap_rate (0.15)로 두고 턴 종료에 그 확률로 얻는다 "
        "(공격은 그대로 둔다). "
        "2026-12-07 로쟈 미반영 점검에서 더한 것: "
        "(1) [절망]의 '사용하는 기본 스킬이 빼기 코인 스킬로 변경됨': 시뮬이 늘 더하기 코인 스킬만 썼다. TEXT 로 S1·S2·S3 에 "
        "'[사용전] 자신의 [절망]이 1 이상이면, (빼기 코인 스킬)로 발동됨'을 붙여 공통 규칙의 스킬 변환으로 바꾼다 "
        "(빛바랜 믿음·눈물로 벼려낸 검으로·아르카나 티어 앤 피어스, [사용시] 정신력 7/10/15 감소). "
        "패시브 '배신 당한 기사의 속삭임': 자신이 쓰는 기본 스킬의 정신력 감소로는 -40 아래로 내려가지 않음 -> 스킬 사용 전 정신력이 -40 이상이었으면 공격 종료에 -40 으로 올린다 "
        "(그 사이 합 패배 정신력 감소도 함께 막는 근사). "
        "(2) 패시브 '[눈물 벼리기]를 3개 보유하였다면 ... 전부 소모하여 [침잠] 3, [침잠] 횟수 3 ... 해당 코인의 피해량 +50%': 공통 규칙은 조건을 못 읽어 "
        "+50% 를 절반으로 늘 붙이고 소모는 조건 없이 했다. TEXT 로 '자신의 [눈물 벼리기]가 3 이상이면, 피해량 +50%'로 고쳐 쓰고 "
        "(스킬 단위라 마지막 코인만이 아니라 그 스킬 전체에 붙는 근사, 3개는 드물다), 소모·[침잠]·턴 종료 정신력 0 초기화 후 30 회복은 여기서 한다. "
        "(3) [눈물 벼리기] 정의 (장부 자원이라 공통 규칙이 정의를 읽지 않음): 턴 시작 시 [깊은 눈물] 5 (3 이면 5 더), "
        "기본 공격 피해량 수치 x 10% (최대 30%, TEXT 로 패시브 줄을 더함), 턴 종료 시 수치 x 15 정신력 감소, "
        "가호면 턴 시작 시 수치만큼 [합 위력 증가], 절망이면 [관통 위력 증가]")
G, D, PS, PC = "가호", "절망", "지키는 검", "꿰뚫는 검"
T, TEAR = "눈물 벼리기", "깊은 눈물"
SOURCES = {"me": {G, D, PS, PC, T}}
OWNS = {T}
SWAP = {1091301: "빛바랜 믿음", 1091302: "눈물로 벼려낸 검으로", 1091303: "아르카나 티어 앤 피어스"}
NEG = (1091305, 1091306, 1091307)
PASSIVE = "부수고, 찢어, 꿰뚫는다"
FORGE_OLD = ("[눈물 벼리기]를 3개 보유하였다면, 기본 공격 스킬을 사용하여 적에게 마지막 코인 적중 전에 [눈물 벼리기]를 전부 소모하여 "
             "[침잠] 3, [침잠] 횟수 3을 부여하고 해당 코인의 피해량 +50%")
FORGE_SUB = "- 이 효과가 발동하였다면, 해당 턴 종료 시 정신력이 0 미만이면"
FORGE_NEW = [f"자신의 [{T}]가 3 이상이면, 피해량 +50%", f"자신의 [{T}] 1당 피해량 +10% (최대 30%)"]
SP_FLOOR = -40


def _rate():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.json"), encoding="utf-8") as f:
            return float(json.load(f)["assumptions"].get("extra_swap_rate", 0.15))
    except (OSError, ValueError, KeyError):
        return 0.15


P_DEF = _rate()


def TEXT(ident):
    for s in ident.get("skills", []):
        if s["id"] in SWAP:
            s["desc_kr"] = f"[사용전] 자신의 [{D}]이 1 이상이면, '{SWAP[s['id']]}'로 발동됨\n" + s["desc_kr"]
    for p in ident.get("passives", []):
        if p.get("name_kr") == PASSIVE:
            out = []
            for x in p["desc_kr"].split("\n"):
                if x.startswith(FORGE_OLD):
                    out += FORGE_NEW
                elif not x.startswith(FORGE_SUB):
                    out.append(x)
            p["desc_kr"] = "\n".join(out)
    return ident


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 수비 판정은 따로 굴린다 (공용 난수를 흔들지 않게)
    cx.mem["reset"] = False


def turn_start(cx):
    u = cx.me
    sp = u.sp
    for k in (G, D, PS, PC):
        u.st.pop(k, None)
    n = u.get(T)
    if sp >= 0:
        u.add(G, 1)
        k = min(5, sp // 8)
        if k:
            u.add(PS, k)
        if n:
            u.add("합 위력 증가", n)
    else:
        u.add(D, 1)
        k = min(5, (-sp) // 8)
        if k:
            u.add(PC, k)
            u.add("공격 레벨 증가", k)
        if n:
            u.add("관통 위력 증가", n)
    if n:
        u.add(TEAR, 5 + (5 if n >= 3 else 0))


def skill_use(cx, skill):
    cx.mem["sp0"] = cx.me.sp
    cx.mem["forge"] = cx.me.get(T) >= 3


def attack_end(cx, skill):
    u = cx.me
    if skill["id"] in NEG and cx.mem.get("sp0", 0) >= SP_FLOOR and u.sp < SP_FLOOR:
        u.sp = SP_FLOOR
    if cx.mem.pop("forge", False) and u.get(T) >= 3:
        u.st.pop(T, None)
        cx.tg.add("Sinking", 3, 3)
        cx.mem["reset"] = True


def turn_end(cx):
    u = cx.me
    if cx.mem.get("reset"):
        cx.mem["reset"] = False
        u.sp = min(45, max(0, u.sp) + 30)
    n = u.get(T)
    if n:
        u.sp = max(-45, u.sp - 15 * n)   # [눈물 벼리기] 정의
    if n < 3 and cx.mem["r"].random() < P_DEF:
        u.sp = max(SP_FLOOR, u.sp - 15 - 15 * n)   # 수비: 이 감소로는 -40 아래로 내려가지 않음 (패시브)
        u.add(T, 1)
