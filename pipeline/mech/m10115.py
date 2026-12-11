"""거미집 검지 아비 이상: [지령]·[지령 표식]·[지령의 가호]·[해금] 단계 (검지 지령 공통, m10314 도 씀)."""
import re
NOTE = ("턴 시작 시 조작 슬롯의 기본 공격 스킬(최대 2개)에 [지령 표식]: 시뮬은 한 턴에 스킬 하나라 쓰는 스킬에 늘 표식이 있다고 본다 (가정). "
        "보스 한 명이라 메인 타겟에 늘 [지령 대상] -> 지령 수행 시 정신력 8 회복, [지령의 가호] 3. "
        "[해금 - II]부터는 이번 턴에 [대행 [헤르메스]]가 9가 되었을 때만 [지령의 가호] 3 (정신력 4 회복). "
        "턴 종료 시 [지령의 가호] 3/6/9 -> [해금 - I]/[해금 - II]/[해금 - III], [해금] 단계 = 1/2/3")
MARK, GRACE, TIER, HERMES = "지령 표식", "지령의 가호", "해금", "대행 [헤르메스]"
TIERS = ("해금 - I", "해금 - II", "해금 - III")
SOURCES = {"me": {MARK, GRACE, TIER, *TIERS}}
OWNS = {GRACE, TIER, *TIERS}   # 설명문 이벤트로는 얻지 않는다 (스크립트가 턴 종료에 정한다)
TWO_STAGE = True   # 해금 II 부터 [헤르메스] 9 가 필요한가 (이상 True, 돈키호테 False)

# ── 이상 전용 (m10314 는 turn_start·turn_end 만 가져가므로 아래 TEXT·setup·skill_use·coin_hit 은 이상에만 쓰인다) ──
# 2026-12-07 이상 미반영 점검: 패시브 '검지 아비'·'신탁 단말기 [카두세우스]'의 [상처를 가린 가면] -> [이글거리는 상처] 전환과 [지령 탐닉].
NOTE_ISANG = ("[상처를 가린 가면]은 공통 규칙이 첫 등장(전투 시작)에 준다. 스크립트는 전환만 한다: 이번 전투에서 'Furioso-Replica'를 처음 쓴 턴이 끝나면, "
              "또는 가면을 가진 채 처음 흐트러지면 (턴 종료 시 흐트러짐 해제: 다음 턴 시작에 흐트러짐을 풀어 행동하게 한다) "
              "[상처를 가린 가면]을 [이글거리는 상처]로 바꾼다. 턴 시작 시 [이글거리는 상처]가 있고 'Furioso-Replica'를 쓰는 턴이면 [지령 탐닉] "
              "(정의: 피해량 +30% 는 정의 효과로 공통 규칙이 읽음, 적중 시 부여하는 [침잠] 위력 +1·얻는 [호흡] 위력 +1 은 Furioso 의 '적중 시마다 "
              "[침잠] 1 부여 또는 [호흡] 1 얻음'을 반씩 번갈아, '적중 시 [침잠] 횟수 3 증가 (대상별 1회)'는 첫 적중에). "
              "공통 규칙이 '상시'로 두던 '[지령 탐닉] 얻음' 줄은 TEXT 로 지운다. 두 자원의 공격 레벨·방어 레벨·받는 피해는 정의 효과(엔진) 몫")
MASK, SCAR, INDUL = "상처를 가린 가면", "이글거리는 상처", "지령 탐닉"
SOURCES["me"] |= {SCAR, INDUL}
FURIOSO = "Furioso"
INDUL_LINE = "조작 슬롯에 ‘Furioso-Replica’가 있으면 [지령 탐닉] 얻음"


# 2026-12-11 Gemini v6 대조 (이상): 공통 규칙이 읽은 두 가지를 이 스크립트 가정에 맞춘다.
# (1) 패시브 '신탁 대행자 / 해금'의 지령 수행 정신력 회복과 [카르마]: turn_end 가 이미 지령 수행 정신력(8 또는 4)을 주는데
#     공통 규칙도 같은 문단을 읽어 턴 종료마다 정신력 4 + 절반 4 + 절반 4 를 더 줬고, '[지령]을 수행하지 못했으면 [카르마] 5'를
#     조건 없이 매 턴 줬다 (보스 한 명이라 늘 지령 수행으로 본다: 위 NOTE). 그 줄들을 지운다 ([신(心) - 운명]·[해금] 단계 줄은 둔다).
# (2) 기본 스킬 '(75-[카르마]/2)% 확률로 X 무기가 등장 / - X 무기 코인 피해량 +N%': 공통 규칙은 확률 머리 줄을 버리고 +N% 를 늘 줬다.
#     [카르마]는 위 가정으로 0 이라 확률 75%: 기댓값 피해량 +0.75N% 로 고쳐 쓴다.
ORACLE = "신탁 대행자"
ORACLE_DROP = ("이번 턴에 [지령]을 수행했으면", "이번 턴에 [지령[단말기] III]을 수행했으면", "턴 종료 시 정신력 4 회복",
               "[지령] 수행 시 메인 타겟에게 [지령 대상]이 있으면", "대신 정신력 8 회복", "[지령] 수행 시 [대행 [헤르메스]]가 9가 되었으면",
               "이번 턴에 [지령]을 수행하지 못했으면", "턴 종료 시 [카르마] 5 얻음", "[카르마]를 얻지 않음")
WEAPON_P = 0.75   # (75 - [카르마]/2)% , [카르마] 0


def _weapon(line):
    m = re.match(r"(\s*-\s*)(?:타격|관통|참격) 무기 코인 피해량 \+(\d+)%\s*$", line)
    return f"{m.group(1)}피해량 +{int(m.group(2)) * WEAPON_P:g}%" if m else line


def TEXT(ident):
    for p in ident.get("passives", []):
        d = p.get("desc_kr", "")
        if INDUL_LINE in d:
            p["desc_kr"] = d = "\n".join(x for x in d.split("\n") if INDUL_LINE not in x and "[이글거리는 상처]를 보유 중일 때" not in x)
        if p.get("name_kr", "").startswith(ORACLE):
            p["desc_kr"] = "\n".join(x for x in d.split("\n") if not any(k in x for k in ORACLE_DROP))
    for s in ident.get("skills", []):
        if "무기가 등장" in s.get("desc_kr", ""):
            s["desc_kr"] = "\n".join(_weapon(x) for x in s["desc_kr"].split("\n") if "무기가 등장" not in x)
    return ident


def _scar(cx):
    u = cx.me
    if u.get(MASK) and not u.get(SCAR):
        u.st.pop(MASK, None)
        u.add(SCAR, 1)


def setup(cx):
    cx.mem["fu_turn"] = None
    cx.mem["fu_first"] = False


def _isang_turn_start(cx):
    u = cx.me
    if cx.mem.get("fu_turn") is not None and cx.mem["fu_turn"] < cx.turn and not cx.mem["fu_first"]:
        cx.mem["fu_first"] = True   # 'Furioso-Replica'를 처음 사용한 턴 종료 시 전환
        _scar(cx)
    if u.stg > 0 and u.get(MASK) and not u.get(SCAR):   # 가면을 가진 채 처음 흐트러짐: 턴 종료 시 흐트러짐 해제 + 전환
        u.stg, u.stg_until = 0, -1
        _scar(cx)
    cx.mem["scar0"] = bool(u.get(SCAR))   # 턴 시작 시 [이글거리는 상처] 보유 여부 ([지령 탐닉] 판정)
    u.st.pop(INDUL, None)


def _tier(cx):
    g = cx.me.get(GRACE)
    return 3 if g >= 9 else 2 if g >= 6 else 1 if g >= 3 else 0


def turn_start(cx):
    u = cx.me
    u.st.pop(MARK, None)
    u.add(MARK, 1)
    cx.mem["h0"] = u.get(HERMES)
    if "fu_first" in cx.mem:   # 이상 (setup 이 있는 쪽)만: 가면 전환
        _isang_turn_start(cx)


def turn_end(cx, two_stage=None):
    u = cx.me
    two_stage = TWO_STAGE if two_stage is None else two_stage
    t = _tier(cx)
    if t < 2 or not two_stage:
        gain, sp = 3, 8
    elif cx.mem.get("h0", 0) < 9 <= u.get(HERMES):
        gain, sp = 3, 8
    else:
        gain, sp = 0, 4
    if gain and u.get(GRACE) < 9:
        u.add(GRACE, min(gain, 9 - u.get(GRACE)))
    u.sp = min(45, u.sp + sp)
    t = _tier(cx)
    for k in TIERS + (TIER,):
        u.st.pop(k, None)
    if t:
        u.add(TIERS[t - 1], 1)
        u.add(TIER, t)


def skill_use(cx, skill):
    cx.mem["ihit"] = 0
    if not skill.get("name_kr", "").startswith(FURIOSO):
        return
    if cx.mem.get("fu_turn") is None:
        cx.mem["fu_turn"] = cx.turn
    if cx.mem.get("scar0"):
        cx.me.add(INDUL, 1)


def coin_hit(cx, skill, i, head, crit):
    if not skill.get("name_kr", "").startswith(FURIOSO) or not cx.me.get(INDUL):
        return
    n = cx.mem["ihit"] = cx.mem.get("ihit", 0) + 1
    if n == 1:
        cx.tg.add("Sinking", 0, 3)        # 적중 시 [침잠] 횟수 3 증가 (대상별 1회)
    if n % 2:
        cx.tg.add("Sinking", 1, 0)        # 부여하는 [침잠] 위력 +1 (적중 시마다 '[침잠] 1 부여 또는 [호흡] 1 얻음'의 반)
    else:
        cx.me.add("Breath", 1, 0)         # 얻는 [호흡] 위력 +1 (나머지 반)
