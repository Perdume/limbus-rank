"""E.G.O 서포트 효과 점수 (2026-12-04 사용자 "딜적인 부분뿐만 아니라 서포트부분도 고려해야할거같애, 특이 에고쪽").

E.G.O 점수는 피해·합·위력·자원 효율·상태이상만 셌다. 아군을 회복시키거나 버프를 주는 E.G.O
(하모니 싱클레어, 가시 화원 그레고르, 초롱 싱클레어, 오감도 이상, 여우비 이상 등)와 적에게 피해 외의
디버프(취약, 마비, 속박, 공격 위력 감소 등)를 거는 E.G.O 는 그 몫이 0 이었다.

설명문 한 줄마다 받는 사람 수와 효과 양을 읽어 '서포트 점수'로 바꾼다. 1점 = 아군 1명에게 한 턴
[피해량 증가] 1, 또는 정신력 10 회복, 또는 최대 체력 10% 회복과 비슷한 값(가정, config `ego_support`).
- 아군 줄: '모든 아군'/'아군 전체' = 자신을 뺀 아군 6명, '아군 N명' = N, '(N + 공명 수)명' = N + 1 (최대 표기 있으면 그 값),
  '자신과 …' 의 자신은 빼고, '대상이 아군인 경우'(아군을 공격해 주는 효과)는 1명. '아군 처치' 줄은 서포트가 아니라 뺀다.
- 효과: 정신력 N 회복, 최대 체력 N% 회복, 최대 체력 N% 보호막, 아군 버프([피해량 증가], [공격 위력 증가], [보호], [신속] …).
  아군에게 주는 [취약] 등은 뺀다.
- 적 디버프: 피해 키워드(화상·출혈·진동·파열·침잠)는 상태이상 피해로 이미 세므로 빼고, [취약]·[마비]·[속박]·[공격 위력 감소] 등만.
  디버프는 그 적을 상대하는 아군 몫으로 `enemy_share`(3명, 적의 행동을 약하게 하는 것) 또는 `enemy_share_taken`(7명, 받는 피해를 늘리는 것: 2026-12-11) 배.
- E.G.O 패시브(장착 효과)는 여러 턴 켜지므로 `passive_mult` 배. 침식 스킬은 고르지 않는 스킬이라 뺀다.
  (2026-12-11 Gemini 검토 확인: 게임 안내문 KR_TutorialDesc tutorial_403_10 "E.G.O 스킬을 사용한 다음 턴부터 해당 전투동안
  E.G.O 패시브가 적용됩니다". passive_mult = 처음 쓴 다음 턴부터 전투 끝까지 켜진 턴 수, '[상시 효과]' 묶음은 전투 내내 passive_always.)
점수 계산식에는 log(1 + 점수)로 넣는다 (많을수록 덜 늘게).

2차 (2026-12-04 사용자 "파우스트 물주머니가 S급이라고 다들 입을 모아서 얘기하던데"): 1차는 정신력 10·체력 10%·[피해량 증가] 1 을
같은 1점으로 두고 log 가산점으로 넣어, 아군 전체 정신력 25·체력 15% 회복인 물주머니가 34위였다. 단위를 피해에 맞춘다(`derive`).
- 1점 = 아군 1명의 스킬 1번에 [피해량 증가] 1 = 인격 회전 피해(조건 충족 + 상태이상, 중앙값)의 10% (`pt_dmg`).
- 정신력: 인격 데이터의 정신력 0 → 45 차이(위력 + 합 승률, 합에서 지면 피해 0)로 정신력 1의 한 턴 값을 재고,
  회복한 정신력이 자연 회복(시뮬 가정: 합 승리 10 x 승률 + 팀 회복)에 따라잡힐 때까지 남는 턴 수(`sp_turns`)를 곱한다.
- 체력·보호막: 체력 1 = 피해 1 (`hp_rate`, 서로 체력을 깎는 싸움이라는 가정), 회복의 절반은 넘쳐 버림(`hp_eff`).
- [보호] 1 = 아군이 한 턴에 받는 피해(시뮬 가정: 체력의 4% + 진 합 6%)의 10% 를 막음.
종합·거울 던전 점수는 '총 효과' = 피해 + 서포트 점수 x pt_dmg 와 그 자원당 값으로 본다 (score.py).
"""
import re

SINS_KR = ("분노", "색욕", "나태", "탐식", "우울", "오만", "질투")
ATK_KR = ("참격", "관통", "타격")

DEFAULT = {
    "sp_per10": 1.0, "hp_per10": 1.0, "shield_per10": 0.8,
    "ally": {"피해량 증가": 1.0, "공격 위력 증가": 1.0, "위력 증가": 1.0, "보호": 0.8, "신속": 0.3, "공격 레벨 증가": 0.2,
             "방어 레벨 증가": 0.2, "수비 위력 증가": 0.2, "리듬": 0.3, "호흡": 0.3, "충전": 0.3, "E.G.O 자원 획득량": 0.5, "취약": -0.8},
    "ally_specific": 0.6,        # 속성·공격 유형 한정 버프 ([분노 피해량 증가], [참격 피해량 증가] 등)는 일반 버프의 이 배
    "enemy": {"취약": 1.0, "공격 위력 감소": 0.6, "위력 감소": 0.6, "합 위력 감소": 0.4, "수비 위력 감소": 0.4, "피해량 감소": 0.6,
              "공격 레벨 감소": 0.2, "방어 레벨 감소": 0.3, "속박": 0.4, "마비": 0.5, "내성 약화": 0.6, "침묵": 0.3, "무장 해제": 0.5},
    "enemy_specific": 0.6,
    "enemy_share": 3, "enemy_share_taken": 7, "team_others": 6, "passive_mult": 4, "passive_always": 8,
    # Gemini 검토 확인 (2026-12-11): 이번 턴에 거는 받는 피해 디버프([취약] 등 '한 턴 동안')는 그 뒤에 치는 아군만 (자신 뺀 6명의 절반),
    # [마비] 는 '수치만큼 코인 위력이 0' 이라 한 수치가 적 코인 하나에 한 번만 쓰인다 (1명)
    "enemy_share_now": 3, "enemy_share_coin": 1,
    # '[재사용 적중시] 자신의 모든 체력을 소모' (오혈읍루 싱클레어) 를 조건 전부 충족에서 자기 사망으로 볼지 (사용자 결정 대기, 기본 끔)
    "all_hp_death": False,
    "hp_eff": 0.5, "hp_rate": 1.0, "sp_gain": None, "pt_dmg": 1.0,
    "death_turns": 4,   # 자기 스킬로 죽는 E.G.O 가 잃는 턴 (가정: 대기 편성 standby.turns 8 x entry_time 0.5)
    # Gemini 대조 (2026-12-11): 코인 면·크리티컬로 켜지는 줄의 확률 (score.py 가 조건 충족 시나리오 정신력 45 의 앞면 확률·
    # crit_rate_other 로 채움), 연결 단계 (assumptions.uptie, 그보다 높은 연결 단계 패시브는 안 셈)
    "p_head": 0.95, "crit": 0.15, "uptie": 4,
    # 2026-12-11 사용자 "그런 조건은 다 만족한다는 전제로 해봐" (카드: 처치·인격 전용 전부), "특정 수치가 n 이상일때나 n마다 다 만족한다는조건으로":
    # 처치·사망·인격 전용·소속 한정·대기 복귀 조건을 켜진 것으로, 'N 이상이면'·'N당' 줄은 최대치로. False 면 PR #35 규칙(0)으로 돌아감.
    "cond_all": True,
}

TAKEN = ("취약", "내성 약화", "방어 레벨 감소")   # 받는 피해를 늘리는 적 디버프
COIN_ONCE = ("마비",)                                # 수치 하나가 적 코인 하나에 쓰이고 사라지는 디버프 (KR_BattleKeywords '한 턴 동안 수치만큼 코인 위력이 0')
# 이번 턴 전체에 걸리는 때: '다음 턴', 턴 시작·전투 시작(모든 아군이 치기 전). 그 밖의 '적중 시 [취약] 부여' 는 이번 턴 뒤에 치는 아군만
NEXT_TURN = re.compile(r"다음\s*턴")
START_TRIG = re.compile(r"턴\s*시작\s*시|전투\s*시작\s*시|웨이브 시작")
MID_TRIG = re.compile(r"(?:적중|승리|공격 종료|피격|사용|종료)\s*시")


def whole_turn(line, eff):
    """이번 턴 전체(출전 7명 모두 치기 전)에 걸리는가. eff 는 조건절을 뗀 효과절.
    '다음 턴에 …', '턴 시작 시 …', '전투 시작 시 … 부여' 는 예, '전투 시작 시 공명했으면, 합 승리 시 … 부여' 는 아니오."""
    if NEXT_TURN.search(eff) or START_TRIG.search(eff):
        return True
    return bool(START_TRIG.search(line)) and not MID_TRIG.search(eff)
# 동적 괄호(위키 Damage Formula: 상태이상·패시브·스킬·기프트의 피해량 % 는 한 괄호에서 더함)에 드는 버프 이름
DYN_ALLY = ("피해량 증가",)
DYN_ENEMY = ("취약",)

_N = r"(\d+)"


def sp_turns(h, gain, cap=45):
    """정신력 h 회복이 평균 몇 턴 동안 h 만큼 남는가. 회복 전 정신력을 0..cap 에서 고르게 두고, 매 턴 gain 씩 자연 회복해
    최댓값(cap)에서 따라잡히면 끝. gain 이 없으면 1턴."""
    if not gain:
        return 1.0
    tot = 0.0
    for s in range(cap + 1):
        t = 0
        while True:
            a, b = min(cap, s + h + gain * t), min(cap, s + gain * t)
            if a - b <= 1e-9:
                break
            tot += a - b
            t += 1
    return tot / (cap + 1) / h


def derive(id_rows, cfg=None, sim_state=None):
    """서포트 점수의 단위를 인격 데이터에서 잰다 (2차). 돌려주는 dict 는 ego_support 의 cfg 로 그대로 쓴다."""
    C = dict(DEFAULT)
    for k, v in (cfg or {}).items():
        C[k] = {**C[k], **v} if isinstance(v, dict) and isinstance(C.get(k), dict) else v
    st = sim_state or {}

    def med(key):
        v = sorted(r[key] for r in id_rows if r.get(key) is not None)
        return v[len(v) // 2] if v else 0.0

    def mean(key):
        v = [r[key] for r in id_rows if r.get(key) is not None]
        return sum(v) / len(v) if v else 0.0
    C["ally_dmg"] = round(med("rot_dmg_full"), 2)
    C["pt_dmg"] = round(0.1 * C["ally_dmg"], 3)
    d0, d45, w0, w45 = (mean(k) for k in ("rot_dmg_sp0", "rot_dmg_sp45", "rot_clash_win_sp0", "rot_clash_win_sp45"))
    if d45 and w45:
        slope = (d45 * w45 - d0 * w0) / 45                      # 정신력 1당 스킬 1번 기대 피해 (합에서 지면 0)
        # 1점(pt_dmg)은 정신력 45·합 승리 기준 회전 피해의 10% 다. 전에는 정신력 10 을 '중간 정신력·합 승률 반영' 기준의
        # [피해량 증가] 1 (0.1 x (d0 + d45) / 2 x (w0 + w45) / 2) 로 나눠 점수를 낸 뒤 pt_dmg 를 곱해, 정신력 0 → 45 가
        # 정신력 45 의 기대 피해보다 큰 값이 됐다 (1.76배). 같은 기준(d45)으로 나눈다 (2026-12-11 "좀 튀는게 있는데 … 공즉시색, 홀리데이").
        C["sp_per10"] = round(10 * slope / (0.1 * d45), 3)
        C["sp_gain"] = round(10 * (w0 + w45) / 2 + st.get("sp_team", 5), 2)
    C["ally_hp"] = med("hp")
    C["ally_taken"] = round(C["ally_hp"] * (st.get("hp_turn", 0.04) + st.get("hp_clash", 0.06) * (1 - (w0 + w45) / 2)), 2)
    if C["pt_dmg"] and C["ally_hp"]:
        hp10 = 0.1 * C["ally_hp"] * C["hp_rate"] / C["pt_dmg"]   # 최대 체력 10% 의 피해 환산 점수
        C["hp_per10"] = round(hp10 * C["hp_eff"], 3)
        C["shield_per10"] = round(hp10 * C["hp_eff"], 3)
        C["ally"] = {**C["ally"], "보호": round(0.1 * C["ally_taken"] * C["hp_rate"] / C["pt_dmg"], 3)}
    if C["pt_dmg"] and C.get("dyn_dilute", True):
        dyn_level_units(C, id_rows)
    return C


def dyn_level_units(C, id_rows):
    """Gemini 검토(2026-12-11)로 확인한 피해 공식에 맞춰 버프 값을 고친다 (위키 Damage Formula:
    최종 피해 = 코인 x (1 + 고정 보정) x (1 + 동적 보정), 고정 = 내성·레벨 차·크리티컬·합 횟수, 동적 = [피해량 증가]·[취약]·[보호]·
    스킬·패시브·기프트의 피해량 %, 괄호 안은 더함).
    - [피해량 증가] 1·[취약] 1 (+10%) 은 인격 스킬에 이미 붙은 피해량 % 와 더해져 묽어지고, 상태이상 고정 피해는 늘리지 않는다.
      한 인격의 값 = 0.1 x (회전 피해 − 상태이상 피해) / (조건 충족 피해 / 피해량 % 뺀 피해). 그 중앙값을 1점(pt_dmg)과 견준 비율 dyn_k 를 곱한다.
      (팀원 버프·기프트가 더하는 동적 보정은 안 셈: 더 묽어질 수 있음)
    - 레벨 차 1 = 1 / (1 + 25) 고정 괄호 (묽어지지 않음). 공격 레벨은 합에서도 3 차이당 위력 +1 (위키 Combat).
      [방어 레벨 감소] 1 (적) = 스킬 피해의 1/26, [공격 레벨 증가] 1 = 그것 + 합 위력 1/3 (합 위력 1 = '합 위력 감소' 와 같은 0.4 가정),
      [방어 레벨 증가] 1 = 받는 피해의 1/26 = [보호] 값 x 0.385, [공격 레벨 감소] 1 (적) = 그것 + 적 합 위력 1/3."""
    def median(v):
        v = sorted(v)
        return v[len(v) // 2] if v else 0.0
    dyn, lvl = [], []
    for r in id_rows:
        full, raw, cond = r.get("rot_dmg_full"), r.get("rot_dmg_cond_pow"), r.get("rot_dmg_cond")
        if not full or not raw or not cond:
            continue
        skill = max(0.0, full - (r.get("rot_status_dmg") or 0))
        dyn.append(0.1 * skill / max(1.0, cond / raw))
        lvl.append(skill / 26)
    if not dyn:
        return
    pt = C["pt_dmg"]
    C["dyn_k"] = round(median(dyn) / pt, 3)
    C["lvl_k"] = round(median(lvl) / pt, 3)
    clash1 = C["enemy"].get("합 위력 감소", 0.4)
    prot = C["ally"].get("보호", 0.8)
    C["ally"] = {**C["ally"], **{k: round(C["ally"][k] * C["dyn_k"], 3) for k in DYN_ALLY if k in C["ally"]},
                 "공격 레벨 증가": round(C["lvl_k"] + clash1 / 3, 3), "방어 레벨 증가": round(prot / 2.6, 3)}
    C["enemy"] = {**C["enemy"], **{k: round(C["enemy"][k] * C["dyn_k"], 3) for k in DYN_ENEMY if k in C["enemy"]},
                  "방어 레벨 감소": C["lvl_k"], "공격 레벨 감소": round(prot / 2.6 + clash1 / 3, 3)}


def recipients(line, team_others=6):
    """이 줄의 효과를 받는 아군 수 (자신 제외). 아군 줄이 아니면 0."""
    if "아군" not in line or re.search(r"아군\s*처치|처치한 아군|아군을 처치", line):
        return 0
    if re.search(r"공명에 포함된 (?:모든 )?아군", line):   # 구속 패시브: 4 공명에 든 다른 아군 (가정: 3명, Gemini 대조 2026-12-11)
        return min(3, team_others)
    if re.search(r"모든 아군|아군 전체|아군 모두", line):
        return team_others
    cap = re.search(r"최대(?:\s*부여 대상 수)?\s*[:：]?\s*(\d+)\s*명?\)?", line)
    m = re.search(r"아군\s*(\d+)\s*\+\s*\([^)]*\)\s*명", line) or re.search(r"\((\d+)\s*\+[^)]*\)\s*명", line)
    if m:
        n = int(m.group(1)) + 1
        return min(int(cap.group(1)), team_others) if cap else min(n, team_others)
    m = re.search(r"아군\s*(\d+)\s*명", line)
    if m:
        return min(int(m.group(1)), team_others)
    m = re.search(r"\b(\d+)\s*명", line)
    if m and "아군" in line[:m.start()]:
        return min(int(m.group(1)), team_others)
    return 1


def _buff_hits(line, table, spec_mult):
    """'[X] N', 'X N 부여', 'X와 Y를 N', '[X], [Y] N' 꼴에서 (이름, 양, 가중치). 나열된 이름은 모두 같은 양.
    Gemini 대조로 고친 것 (2026-12-11):
    - 'A 또는 B N 부여' 는 둘 중 하나라 가중치를 이름 수로 나눈다 (집행 '공격 위력 증가 또는 수비 위력 증가 1' 을 [위력 증가] 1 로 셌음).
    - '[리듬] 1 ~ 3' 은 평균 2 (전에는 1).
    - '충전 횟수 2를 소모하여', '[X] 3 감소', '[X] 10 이상이면' 의 숫자는 주는 양이 아니다 (AEDD 패시브 소모 2 를 아군 [충전] 2 로 셌음).
    - '해당 속성 피해량 증가' 도 속성 한정 (가시 화원 하위 줄)."""
    names = sorted(table, key=len, reverse=True)
    pre = r"(?:(?:" + "|".join(SINS_KR + ATK_KR) + r"|해당 공명 속성의|해당 속성의?|가장 높은 공명 속성의|[^\s\[\],]*\s*속성의)\s*)?"
    one = rf"\[?{pre}(?:" + "|".join(re.escape(n) for n in names) + r")\]?"
    res = []
    # '… 신속 2, 공격 레벨 증가 2, 방어 레벨 증가 2 중 무작위 1개 효과를 부여' (홀리데이 히스클리프): 이름 수로 나눈다 (2026-12-11)
    one_of = re.search(r"중\s*(?:무작위\s*)?(?:1|한)\s*개", line)
    # '[호흡] 횟수 4 증가', '[호흡] 위력 4' 도 (2026-12-11, 아군 키워드 공급: 착영휘도·구멍 등)
    for m in re.finditer(rf"((?:{one}\s*(?:,|와|과|또는)\s*)*{one})\s*(?:을|를)?\s*(?:위력|횟수)?\s*(\d+)(?!\d)(?:\s*~\s*(\d+))?(?!\s*%)"
                         r"(?!\s*(?:을|를)?\s*(?:소모|감소|이상|이하|미만|초과))", line):
        spec = False   # 'X 속성의 피해량 증가와 위력 증가' 처럼 앞 이름의 한정어는 뒤 이름에도
        found = re.findall(one, m.group(1))
        pick = 1.0 / len(found) if "또는" in m.group(1) and found else 1.0
        n = (int(m.group(2)) + int(m.group(3))) / 2 if m.group(3) else int(m.group(2))
        for nm in found:
            nm = nm.strip("[] ")
            base = next((t for t in names if nm.endswith(t)), None)
            if base is None:
                continue
            spec = spec or nm != base
            res.append((nm, n, table[base] * (spec_mult if spec else 1.0) * pick))
    if one_of and len(res) > 1:
        res = [(nm, n, w / len(res)) for nm, n, w in res]
    return res


def line_points(line, C, n_override=None):
    """한 줄의 서포트 점수와 설명 조각. 조건절('…경우,', '…면,')은 떼고 효과절만 본다
    ('아군이 사망한 경우 모든 적에게 [취약] 부여' 는 적 디버프).
    n_override: 머리 줄에서 물려받은 받는 아군 수 ('- 자신과 부여 대상에게 [질투 피해량 증가] 1 부여', ego_support)."""
    items = []
    orig = line
    m = SELF_HP.search(line)
    if m:   # 자기 체력 소모 (2026-12-11): 회복의 넘침 몫(hp_eff)은 빼지 않은 체력 10% 값
        v = int(m.group(1)) / 10 * C["hp_per10"] / max(1e-9, C.get("hp_eff", 0.5))
        items.append((f"자신 최대 체력 {m.group(1)}% 소모", -v))
    line = re.split(r"경우\s*,?\s*|(?:이면|다면|면|때)\s*,\s*", line)[-1]
    whole = whole_turn(orig, line)
    if C.get("cond_all"):
        line = max_forms(line)
    n_ally = n_override or recipients(line, C["team_others"])
    if n_ally:
        m = re.search(r"정신력\s*(?:을\s*)?(\d+)\s*(?:만큼\s*)?회복", line)
        if m and not re.search(r"자신의 정신력\s*\d+\s*회복", line):
            h = int(m.group(1))
            items.append((f"정신력 {h} 회복 x {n_ally}명", h / 10 * C["sp_per10"] * sp_turns(h, C.get("sp_gain")) * n_ally))
        m = re.search(r"최대 체력(?:의)?\s*(\d+)\s*%\s*(?:만큼)?\s*(?:대상의\s*)?(?:체력\s*)?회복", line) or re.search(r"체력을 최대 체력의\s*(\d+)\s*%", line) \
            or re.search(r"최대 체력(?:의)?\s*\((\d+)\s*\+[^%]*\)\s*%\s*만큼\s*(?:대상의\s*)?(?:체력\s*)?회복", line)   # "(10 + (…) / 3)%만큼 체력 회복": 식의 고정 몫만 (2026-12-07)
        if m:
            items.append((f"체력 {m.group(1)}% 회복 x {n_ally}명", int(m.group(1)) / 10 * C["hp_per10"] * n_ally))
        g = HEAL_MORE.search(line)
        if g and not m:   # '- 회복량이 최대 체력의 10%만큼 증가', '1개당 최대 체력의 2.5%만큼 회복량이 증가 (최대 10%)' (조건 전부 충족, 2026-12-11)
            h = float(g.group(3) if (C.get("cond_all") and g.group(3)) else (g.group(1) or g.group(2)))
            items.append((f"체력 회복량 +{h:g}% x {n_ally}명", h / 10 * C["hp_per10"] * n_ally))
        elif C.get("ally_hp"):   # '아군 2명의 체력 15 회복' (최대 체력 % 가 아닌 고정값, 소다): 인격 체력 중앙값(ally_hp)에 대한 비율로 (Gemini 대조 2026-12-11)
            m = re.search(r"체력\s*(\d+)\s*회복", line)
            if m:
                items.append((f"체력 {m.group(1)} 회복 x {n_ally}명", int(m.group(1)) / C["ally_hp"] * 10 * C["hp_per10"] * n_ally))
        m = re.search(r"최대 체력\s*(?:의\s*)?\(?(\d+)[^%]{0,20}%\s*만큼\s*보호막", line)
        if m:
            items.append((f"보호막 {m.group(1)}% x {n_ally}명", int(m.group(1)) / 10 * C["shield_per10"] * n_ally))
        for name, n, w in _buff_hits(line, C["ally"], C["ally_specific"]):
            items.append((f"[{name}] {n} x {n_ally}명", n * w * n_ally))
        return items
    if "부여" in line and not re.search(r"자신에게[^,.]*부여", line):
        for name, n, w in _buff_hits(line, C["enemy"], C["enemy_specific"]):
            # 받는 피해를 늘리는 디버프는 그 적을 치는 출전 전원(enemy_share_taken), 적의 행동을 약하게 하는 디버프는 그 적과 맞붙는 아군(enemy_share)
            # 이번 턴 중간에 거는 받는 피해 디버프는 그 뒤에 치는 아군만(enemy_share_now), 수치가 코인 하나에 쓰이는 [마비] 는 1명 (Gemini 검토 확인 2026-12-11)
            if name.endswith(TAKEN):
                share = C.get("enemy_share_taken", C["enemy_share"]) if whole else C.get("enemy_share_now", C["enemy_share"])
            elif name.endswith(COIN_ONCE):
                share = C.get("enemy_share_coin", C["enemy_share"])
            else:
                share = C["enemy_share"]
            items.append((f"적 [{name}] {n}" + ("" if whole or not name.endswith(TAKEN) else " (이번 턴)"), n * w * share))
    return items


SUB_MORE = re.compile(r"만큼\s*(?:회복|부여)\s*대상(?:\s*수)?\s*증가\s*\(\s*최대\s*(\d+)|(?:회복|부여) 대상(?:\s*수)?\s*\+\s*(\d+)")
SUB_INHERIT = re.compile(r"부여 대상|회복 대상|회복받는 대상|회복량|추가(?:로)? 부여")
SUB_ENEMY = re.compile(r"적에게|모든 적|적 \d+\s*명|무작위 적")
FACE = re.compile(r"(앞면|뒷면)\s*(?:적중|공격)|(크리티컬)\s*(?:적중|공격)")
SUB_REPEAT = re.compile(r"다음 턴에도 동일한 효과")
# '회복량이 최대 체력의 10%만큼 증가' / '… 1개당 최대 체력의 2.5%만큼 회복량이 증가 (최대 10%)' (그룹 1·2 = 한 번 값, 3 = 상한)
HEAL_MORE = re.compile(r"(?:회복량이\s*(?:최대 체력의?\s*)?(\d+(?:\.\d+)?)\s*%\s*만큼\s*증가|최대 체력의?\s*(\d+(?:\.\d+)?)\s*%\s*만큼\s*회복량이 증가)"
                       r"(?:\s*\(\s*최대\s*(\d+(?:\.\d+)?)\s*%\s*\))?")
# 조건 전부 충족일 때 최대치로 읽는 꼴 (2026-12-11 사용자 "특정 수치가 n 이상일때나 n마다 다 만족한다는조건으로")
MAX_GIVE = re.compile(r"(?:을|를)?\s*\((?:[^()]|\([^()]*\))*\)\s*만큼\s*부여\s*\(\s*최대(?:\s*부여량)?\s*[:：]?\s*(\d+)\s*\)")
MAX_HEAL = re.compile(r"\((\d+)\s*\+(?:[^()]|\([^()]*\))*\)\s*%\s*만큼\s*(체력\s*)?회복\s*\(\s*최대\s*(\d+)\s*%\s*회복\s*\)")


def max_forms(line):
    """'(최대 공명 수)만큼 부여 (최대 부여량 : 6)' → '6 부여', '최대 체력의 (10 + …)%만큼 체력 회복 (최대 20% 회복)' → '20%만큼 체력 회복'."""
    line = MAX_GIVE.sub(lambda m: f" {m.group(1)} 부여", line)
    return MAX_HEAL.sub(lambda m: f"{m.group(3)}%만큼 {m.group(2) or ''}회복", line)


def face_factor(txt, C):
    """코인 앞면·뒷면·크리티컬로 켜지는 줄의 확률 (Gemini 대조 2026-12-11). 전에는 늘 켜지는 것으로 셌다
    (소다 '[뒷면 공격 종료 시] 정신력 15 회복', 물주머니 '[앞면 공격 종료 시] 아군 전체 정신력 10 회복').
    앞면은 조건 충족 시나리오(정신력 45)의 앞면 확률 p_head, 뒷면은 1 − p_head, 크리티컬은 crit."""
    m = FACE.search(txt)
    if not m:
        return 1.0, ""
    if m.group(1) == "앞면":
        return C.get("p_head", 0.95), "앞면"
    if m.group(1) == "뒷면":
        return 1 - C.get("p_head", 0.95), "뒷면"
    return C.get("crit", 0.15), "크리티컬"


SELF_HP = re.compile(r"자신의 최대 체력의\s*(\d+)\s*%를?\s*소모")
# '[재사용 적중시] 자신의 모든 체력을 소모하여 …' (오혈읍루 싱클레어: 매화침 20 이거나 체력 30% 미만이면 재사용, [불허] 로 그 턴 끝에 사망).
# 조건 전부 충족이면 재사용이 나가므로 '이후 사망' 과 같은 죽는 손해를 뺀다 (Gemini 검토 2026-12-11, 사용자 규칙 '자기 스킬로 죽는 손해는 뺀다')
ALL_HP = re.compile(r"자신의 모든 체력을 소모")
BLOCK_HEAD = re.compile(r"\[[^\[\]]*효과\]")
KILL = re.compile(r"사망|처치")
KILL_OK = re.compile(r"사망하지 않|흐트러")          # '사망하지 않았으면'(보스는 늘 참), '흐트러지거나 사망한 경우'(흐트러짐 갈래)
SELF_DEATH = re.compile(r"자신(?:이)?\s*사망")
ONCE = re.compile(r"처음 등장|전투\s*당\s*1\s*회")
STANDBY = re.compile(r"대기 해제|복귀할 때|복귀 시")
AFF = re.compile(r"(?:<[^<>]+>|\S+)\s*소속\s*아군")


def units(lines):
    """줄마다 (줄, 머리 줄, 묶음 머리). '- '·'· ' 하위 줄은 바로 위 머리 줄의 조건을 물려받고(빈 줄에서 끊김),
    '[… 전용 상시 효과]'·'[사용 효과]' 같은 묶음 머리는 다음 묶음 머리까지 간다."""
    out, head, block = [], "", ""
    for l in lines:
        t = l.strip()
        if not t:
            head = ""
            continue
        if BLOCK_HEAD.fullmatch(t):
            block, head = t, ""
            continue
        if t[0] in "-·":
            out.append((t, head, block))
            continue
        head = t
        out.append((t, "", block))
    return out


def id_specific(t, head, block, names):
    """인격 전용 줄인가: '[… 전용 상시 효과]' 묶음 안, 또는 '검계 우두머리 뫼르소면,' 머리 줄과 그 하위 줄."""
    txt = re.sub(r"\s+", " ", f"{head} {t}")
    return "전용" in block or any(re.search(rf"{re.escape(n)}(?:이)?면\s*,", txt) for n in names)


def line_factor(t, head, block, names, passive, self_dies, C, pm=None):
    """(배수, 안 센 까닭). 2026-12-11 사용자 "에고쪽 계산을 다시 해봐": 전에는 조건을 모두 떼고 효과만 셌다.
    - 인격 전용 효과('[가주 후보 이스마엘 전용 상시 효과]' 묶음, '검계 우두머리 뫼르소면,' 줄): E.G.O 혼자 값에는 안 셈
      (덱에서 그 인격과 함께 쓰면 synergy.EgoPlan 의 이어짐 점수가 맡는다).
    - 적 처치·사망 조건: 보스는 죽지 않는다(인격 시뮬과 같은 가정)라 0. 자기 스킬로 죽는 E.G.O(오혈읍루 - 종)의 '자신 사망시' 는 한 번.
    - '<H사> 소속 아군'·'검계 소속 아군' 처럼 소속을 가리는 효과: 편성에 따라 달라 E.G.O 혼자 값에는 안 셈.
    - '대기 해제 또는 복귀할 때': 편성 교체 때만이라 0 (인격 시뮬의 '대기' 줄과 같다).
    - '전투에 처음 등장할 때'·'전투당 1회' 패시브: 여러 턴 켜지는 몫(passive_mult) 대신 한 번."""
    txt = f"{head} {t}"
    on = C.get("cond_all")   # 조건 전부 충족 (2026-12-11 사용자 결정): 아래 0 규칙을 끈다. 자기 사망 줄 한 번·죽는 손해는 그대로
    if id_specific(t, head, block, names) and not on:
        return 0.0, "인격 전용"
    if KILL.search(txt) and not KILL_OK.search(txt):
        if self_dies and SELF_DEATH.search(txt):
            return (1.0 / (pm or C["passive_mult"]) if passive else 1.0), ""
        if not on:
            return 0.0, "처치·사망 조건"
    if AFF.search(txt) and not on:
        return 0.0, "소속 한정"
    if STANDBY.search(txt) and not on:   # 인격 시뮬도 '대기' 줄은 건너뛴다 (sim.py SKIP_WORDS)
        return 0.0, "대기 해제·복귀 조건"
    if passive and ONCE.search(txt):
        return 1.0 / (pm or C["passive_mult"]), ""
    return 1.0, ""


def ego_support(e, cfg=None, reuse_w=(1.0, 1.0), names=()):
    """E.G.O 하나의 서포트 점수(각성 + 재사용 평균, 패시브는 passive_mult 배)와 근거 줄.
    근거 줄 (이름, 값, 원문): 조건 때문에 안 센 줄은 값 0, 이름 끝에 '(안 셈: 까닭)'.
    names: 그 수감자 인격의 '칭호 수감자' 이름들 ('검계 우두머리 뫼르소면,' 같은 인격 전용 줄 찾기)."""
    C = dict(DEFAULT)
    for k, v in (cfg or {}).items():
        C[k] = {**C[k], **v} if isinstance(v, dict) and isinstance(C.get(k), dict) else v
    nxt = [x for x in (e.get("awakening_next") or []) if x]
    self_dies = any(re.search(r"이후 사망", x.get("desc_kr") or "") for x in [e.get("awakening")] + nxt if x)
    # 처음 쓸 때 죽는 E.G.O: 패시브는 쓴 다음 턴부터라 '[상시 효과]' 와 자신 사망 줄(한 번)만 남는다 (Gemini 검토 2026-12-11)
    a0 = e.get("awakening")
    dies_first = bool(a0) and (bool(re.search(r"이후 사망", a0.get("desc_kr") or "")) or bool(
        C.get("cond_all") and C.get("all_hp_death") and ALL_HP.search("\n".join([a0["desc_kr"]] + [d for c in a0["coins"] for d in c.get("desc_kr", [])]))))
    self_dies = self_dies or dies_first

    def skill_lines(s):
        # 코인 설명 한 칸 속의 '\n- …' 하위 줄도 줄로 나눈다 (가시 화원 '- (가장 높은 공명 수 - 2)만큼 회복 대상 증가 (최대 3)', 2026-12-11).
        # 코인 사이는 빈 줄로 끊어 앞 코인의 머리 줄을 물려받지 않게.
        return s["desc_kr"].split("\n") + [l for c in s["coins"] for d in c.get("desc_kr", []) + [""] for l in d.split("\n")]

    def score_lines(ls, passive=False):
        tot, why = 0.0, []
        us = units(ls)
        # 하위 줄이 머리 줄의 받는 아군 수를 늘림: '- (가장 높은 공명 수 - 2)만큼 회복 대상 증가 (최대 3)' (Gemini 대조 2026-12-11, 가시 화원·전기울음)
        extra = {}
        for t, head, block in us:
            g = head and SUB_MORE.search(t)
            if g:
                extra[head] = extra.get(head, 0) + int(g.group(1) or g.group(2))
        # '- 해당 공명이 완전 공명 6 이상이면, 다음 턴에도 동일한 효과 부여' (가시 화원): 조건 전부 충족이면 머리 줄 묶음 효과가 두 턴
        rep = {head for t, head, block in us if head and SUB_REPEAT.search(t)} if C.get("cond_all") else set()
        for t, head, block in us:
            n_ov = None
            if extra.get(t) and recipients(t, C["team_others"]):
                n_ov = min(C["team_others"], recipients(t, C["team_others"]) + extra[t])
            elif head and not recipients(t, C["team_others"]) and SUB_INHERIT.search(t) and not SUB_ENEMY.search(t):
                # '- 자신과 부여 대상에게 [질투 피해량 증가] 1 부여', '- 해당 속성 피해량 증가를 1 추가 부여': 머리 줄의 아군에게
                nh = recipients(head, C["team_others"])
                n_ov = min(C["team_others"], nh + extra.get(head, 0)) if nh else None
            pts = line_points(t, C, n_ov)
            if not pts:
                continue
            # 패시브 켜진 턴 수: '[상시 효과]' 묶음은 전투 내내, 나머지는 E.G.O 를 처음 쓴 다음 턴부터 (KR_TutorialDesc tutorial_403_10)
            pm = (C.get("passive_always", C["passive_mult"]) if "상시" in block else C["passive_mult"]) if passive else 1.0
            f, skip = line_factor(t, head, block, names, passive, self_dies, C, pm)
            if passive and dies_first and "상시" not in block and not SELF_DEATH.search(f"{head} {t}"):
                f, skip = 0.0, "처음 쓰고 사망, 패시브는 쓴 다음 턴부터"
            f *= pm
            fc, fwhy = face_factor(f"{head} {t}", C)
            if t in rep or head in rep:
                fc, fwhy = fc * 2, (fwhy + " " if fwhy else "") + "다음 턴에도"
            for name, v in pts:
                if v < 0:   # 자기 소모는 조건과 상관없이
                    f_ = 1.0
                else:
                    f_ = f * fc
                tot += v * f_
                why.append((name + (f" (안 셈: {skip})" if not f_ and skip else "") + (f" ({fwhy})" if fwhy and f_ else ""), round(v * f_, 2), t[:120]))
        return tot, why

    parts, why = [], []
    if e.get("awakening"):
        t, w = score_lines(skill_lines(e["awakening"]))
        if C.get("cond_all") and C.get("all_hp_death") and C.get("pt_dmg") and ALL_HP.search("\n".join(skill_lines(e["awakening"]))):
            loss = C.get("ally_dmg", 10 * C["pt_dmg"]) * C.get("death_turns", 4) / C["pt_dmg"]
            t -= loss
            w = w + [(f"재사용으로 체력 전부 소모 뒤 사망: 남은 {C.get('death_turns', 4)}턴 피해 손해", -round(loss, 2), "자신의 모든 체력을 소모")]
        parts.append((t, reuse_w[0] if nxt else 1.0))
        why += w
    if nxt:
        t, w = score_lines(skill_lines(nxt[0]))
        # 쓰고 나서 죽는 재사용 스킬(오혈읍루 - 종 '이후 사망'): 남은 death_turns 턴 동안 그 수감자의 피해(인격 회전 피해 중앙값 ally_dmg)를 잃는다.
        # 2026-12-11 사용자 "자신이 죽는 리스크로 발동하는 버프인데 그것만큼 마이너스가 반영 된건지" (전에는 안 뺐다). 대기 인원이 들어오는 몫은 안 셈.
        if re.search(r"이후 사망", nxt[0].get("desc_kr") or "") and C.get("pt_dmg"):
            loss = C.get("ally_dmg", 10 * C["pt_dmg"]) * C.get("death_turns", 4) / C["pt_dmg"]
            t -= loss
            w = w + [(f"사용 뒤 사망: 남은 {C.get('death_turns', 4)}턴 피해 손해", -round(loss, 2), "이후 사망")]
        parts.append((t, reuse_w[1]))
        why += [(a + " (재사용)", b, c) for a, b, c in w]
    sk = sum(t * w for t, w in parts) / max(1e-9, sum(w for _, w in parts)) if parts else 0.0
    # 연결 5 패시브 (원본 'CheckAwakenLevel5', 동기화 5 단계가 있는 E.G.O 7개: 4번째 성냥불 셋, 평생 스튜 둘, 소다, 9장 2절)는
    # 연결 4 기준에서 안 켜진다. 전에는 연결 2~4 판과 둘 다 셌다 (Gemini 대조 2026-12-11).
    psv = [p for p in e.get("passives", []) if (p.get("min_uptie") or 1) <= C.get("uptie", 4)]
    pt, pw = score_lines([l for p in psv for l in p["desc_kr"].split("\n") + [""]], passive=True)
    why += [(a + " (패시브)", b, c) for a, b, c in pw]
    return round(sk + pt, 2), why
