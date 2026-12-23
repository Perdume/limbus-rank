"""
인격 전투 시뮬레이션 (2026-12-02, 사용자 제안 "모든 인격을 코드로 시뮬레이션 돌려보고 점수 판단", "인격을 플로우대로 읽어봐").

게임 실제 코드는 공개돼 있지 않다. 데이터에는 효과 이름표(스크립트 이름)만 있고 1,179종 중 911종이 인격 하나에만 쓰인다.
그래서 설명문(한국어)을 전투 흐름 순서로 읽어 실행한다 (흐름 시트: pipeline/flow.py).

1단계 (기본 엔진)
  - 정신력에 따른 앞면 확률 (50% + 정신력%), 코인 위력 합산, 합 (진 쪽이 코인 1개를 잃음, 무승부 재굴림)
  - 피해 = 위력 x (1 + 공격 레벨 / (|공격 레벨| + 25)) x (1 + 피해량 증가) · 크리티컬(호흡) 1.2배
  - 키워드 7종: 출혈(대상이 코인 공격할 때마다), 파열(코인 피격마다), 화상(턴 종료), 침잠(피격마다, 정신력 없는 적은 피해),
    진동(진동 폭발은 흐트러짐 피해라 위력 절반만 피해로 환산), 호흡(크리티컬 확률 위력x5%), 충전(자기 자원)
  - 덱 순환: 스킬 3·2·1장(덱 수량)을 섞어 2장 공개, 높은 등급을 고른다.
2단계 (흐름대로 읽기: 고유 자원 장부 실행)
  - 설명문의 모든 [괄호 키워드]를 자원으로 보고, 흐름 단계(턴 시작·사용시·합 승리·코인 적중·공격 종료·턴 종료)마다
    "N 얻음 / 횟수 N 증가 / N 소모 / 전부 소모 / N 부여" 를 실행한다. 최대치는 키워드 정의의 "최대(값) N".
  - 조건부 위력·피해량은 "(대상|자신)의 [X] (횟수) N 이상 / N당 / X당 / 있으면" 을 그때그때 판정한다.
  - "[사용전] ... 이면, '스킬명'으로 발동됨" 을 판정해 강화 스킬로 바꿔 쓴다.
  - 팀 공용 자원(정의에 "모든 캐릭터가 공유")은 맞는 덱에서 쓴다고 보고 턴마다 일정량(assume team_pool_income)이 들어온다고 가정.
  - 해석 못 한 조건부 효과는 절반만 적용하고, 그 비율을 sim_unparsed 로 남긴다.
  - 키워드 덱 가정: 같은 키워드 팀원 team_kw_mates 명이 턴마다 대상에게 그 인격의 주 키워드를 더해 준다고 본다.
    한 명이 더하는 양은 데이터에서 잰다: 팀 공급 없이 돌린 그 키워드 인격들의 턴당 순 위력·횟수 평균
    (더한 양 - 자기 타격으로 줄인 파열·침잠·진동 횟수). measure_team_supply -> TEAM_KW_SUPPLY_BY.
  - 조건 해석 (pipeline/conds.py): 여러 자원의 합, 괄호 없는 이름, '-' 줄의 머리 조건, 소모한·소모할 양, "(X + 5)만큼" 계산식.
    조건이 읽는 자원이 장부에 들어올 길이 없으면(패시브 상시 효과, 남이 거는 상태) 0 이 아니라 '해석 못 함'으로 둔다.
  - 상태 조건(속도·체력·부정 효과 수·공명·공격 대상 수·정신력·이전 턴 피격)은 assumptions.sim_state 로 턴마다 정한 값을 읽는다.
  - 판정이 NEVER_MIN 번 넘게 있었는데 한 번도 채워지지 않은 조건(팀이 채워 주는 조건)은 '해석 못 함'으로 돌리고 다시 돌린다 (NEVER).
3단계 (조건 해석 3차, 2026-12-02)
  - 팀 키워드 공급은 위쪽 절반 평균(measure_team_supply), 대상 부정 효과 수의 팀 몫은 분포에서 뽑는다(measure_neg_team).
  - 시작 버프(initBuffList), 한 턴짜리 버프(정적 데이터 VolatileBuff), 소속 인원 조건(ASSOC_N), 팀원 속도로 정하는 '이번 턴 피격',
    편성 스킬 분포로 뽑는 '다음 스킬 공격 유형'.
  - 코인 줄의 꼬리표 없는 소모는 그 코인 피해 판정 전에 낸다(prehit). [재사용 …] 줄은 재사용된 코인만(reuse).
  - 공통 규칙으로 안 풀리는 고유 메커니즘은 pipeline/mech/m<id>.py 스크립트가 맡는다 (훅: setup, turn_start, skill_use, coin_hit,
    attack_end, turn_end. OWNS 에 적은 자원은 설명문 이벤트로 얻지 않는다).
4단계 (조건 해석 4차, 2026-12-02 사용자 "인격별로 메커니즘 코드 짜서 점수로 환산")
  - 팀원이 주는 자기 버프(신속·방어 레벨 증가·[충전] 횟수 등)는 데이터에서 잰다: 주 키워드 덱과 소속 덱마다 다른 수감자의 가장 많이 주는 인격 4명을 더하고
    덱 중 가장 큰 값 (measure_ally_supply -> ALLY_SUP). [충전]은 [보존]·[표류 관성] 같은 대체 자원이 있으면 그쪽으로.
  - 상태: 보스 흐트러짐(체력 문턱 boss_stagger), 보호막([보호막] 자원), 적 종류(표준 보스는 <혈귀> 등이 아님), 이번 턴 피격, 다음 스킬 유형,
    이 스킬의 위력. 적 종류·빈 가중치는 팀이 있어도 그대로라 '한 번도 안 채워짐' 처리에서 뺀다.
  - 문장: "자신의 속도가 대상보다 높으면," 아래 "- 대상보다 2 이상 높으면", "해당 슬롯의 [X]"(대상), "[X]를 N 초과하는 만큼 소모",
    "자신과 자신을 제외한 … 1명의 [X] 횟수 N 증가"(자기 몫), "[코인 시작 시] … 소모"(그 코인 판정 전), "해당"의 '당'은 '당(per)'이 아님,
    시작 버프와 "스테이지 첫 등장 시 같은 양"은 한 번만, 바뀐 스킬(섬궁) 전용 슬롯 강화 줄은 기본 스킬에 붙이지 않음.
  - 메커니즘 스크립트 API 추가: USED + cx.spent (스크립트가 '소모한 [X]' 값을 정함), TEXT(ident) (그 인격 하나뿐인 문장을 공통 규칙이 읽는 꼴로),
    REAL (8턴 안에 구조적으로 못 채우는 조건은 절반으로 돌리지 않음).
5단계 (조건 해석 5차, 2026-12-02 사용자 "나머지도 마저 분석해": 남은 미해석 3명과 한 번도 안 채워진 조건 11개)
  - 팀원 자기 버프는 평균 대신 팀원마다 턴마다 스킬 하나를 몫대로 뽑아 그 줄의 양을 덩어리째 (ally_chunks, ally_turn). [호흡] 위력·횟수도 공급.
  - 문장: "[X]이 15, [Y] 횟수가 3 이상이면"은 문턱 둘 (전에는 min(X, Y) >= 3), 머리 줄의 범위·문턱 둘을 '-' 줄이 둘 다 잇는다,
    주어 없는 적 키워드 "횟수 N 증가"는 대상, "([X] - 1)만큼 합/코인 위력이 증가"는 계산식 위력 규칙 (XPOW, 전에는 말없이 빠짐).
  - [사용시] 재사용 조건은 [사용시] 효과가 끝난 때의 장부로 (소모하는 줄이면 자기 장부는 소모 전), 스크립트 TEXT 가 재사용 규칙에도 닿게 (text_ident).
빠진 것: 그 밖의 팀원 간 효과, 적 AI의 표적 선택, E.G.O, 흐트러짐 상태의 피해 배율, 적 처치 조건(보스는 죽지 않음).
"""
import copy
import glob
from collections import Counter
import json
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402
import flow   # noqa: E402
import reuse as RU  # noqa: E402
import conds as CD  # noqa: E402
import team as TM  # noqa: E402
TM.set_from_argv(sys.argv)   # --team usable|solo|full: 소속 아군 가정 (pipeline/team.py). mech 스크립트가 불러들일 때 읽으므로 먼저
import mech as MX  # noqa: E402
import jsonfx as JF  # noqa: E402
import par as PAR  # noqa: E402
import giftval as GVAL  # noqa: E402  (곁다리 키워드 side_fams)


def deck_kws(ident):
    """팀원이 대상에게 쌓아 준다고 볼 키워드 덱 상태이상 (영문): 인격 키워드 중 출혈·파열·진동·화상·침잠, 곁다리 계열은 뺀다
    (giftval.side_fams, 2026-12-12 사용자 "LCCB 료슈 다시 계산해봐 / 스킬에 호흡만 붙어있는게 있으니 기존보다 대미지가 내려갈거야")."""
    side = GVAL.side_fams(ident) if ident.get("skills") else set()
    return [KW[k] for k in (ident.get("keywords_kr") or []) if KW.get(k) in ("Laceration", "Burst", "Vibration", "Combustion", "Sinking") and k not in side]

KW = {"출혈": "Laceration", "파열": "Burst", "진동": "Vibration", "화상": "Combustion", "침잠": "Sinking", "호흡": "Breath", "충전": "Charge"}
KR_KW = {v: k for k, v in KW.items()}
COUNT_ONLY = set()
TEAM_POOL_INCOME = (10, 50, 100)   # 공용 자원(예: 혈찬)이 맞는 덱에서 턴마다 들어오는 양: 1턴, 2턴, 3턴부터 (가정, config sim_state.pool_income)
TEAM_NEG_BY = {}   # 주 키워드 -> 팀원 4명이 그 턴 대상에게 거는 다른 부정 효과 종류 수의 분포 [P(0), P(1), ...] (measure_neg_team)
TEAM_KW_SUPPLY = (2, 1)   # 같은 키워드 덱의 팀원이 턴마다 대상에게 더해 주는 그 인격 주 키워드 (위력, 횟수). 대상 키워드는 상한 TEAM_KW_CAP 까지만
TEAM_KW_CAP = (15, 99)   # 위력은 15 까지만. 횟수는 게임 상한(99): 공급과 턴 종료 감소·적 코인 소모가 균형을 정한다 (진동 횟수 중앙 5, 상위 10% 9)
# 출혈은 대상이 코인을 쓸 때마다 횟수가 줄어 (표준 적: 턴당 3번) 턴 종료에 1 줄어드는 화상보다 빨리 사라진다.
# 팀원 횟수 공급을 그 소모만큼(턴당 3) 잡아, 키워드마다 '팀원이 적의 소모분을 메워 준다'는 같은 가정이 되게 한다 (2026-12-02 조건 해석 1차).
TEAM_KW_SUPPLY_BY = {"Laceration": (2, 3)}
DUAL_SUPPLY = "best"   # 이중 키워드 인격의 팀 공급: best = 더 나은 키워드 덱 하나, half = 키워드마다 반씩, both = 둘 다 4명분 (예전)
# 2026-12-02 조건 해석 3차 (사용자 결정 "데이터로 다시 잡기"): main() 이 measure_team_supply 로 키워드마다 다시 정한다.
# 위 두 값은 측정 전(테스트·단독 실행)의 기본값.
KW_V = frozenset(KW.values())   # 키워드 영문 이름 집합 (2026-12-22: `in KW.values()` 를 매번 훑던 30곳을 이것으로, 시뮬 15~20% 빠름, 결과 같음)
KW5 = ("Laceration", "Burst", "Vibration", "Combustion", "Sinking")
# 팀원이 아군에게 주는 자기 버프 (2026-12-02 조건 해석 4차, 사용자 지시 "팀원 공급(덱 맥락) 가정으로"): 인격 id -> {자원: 턴당 양}.
# measure_ally_supply 가 설명문 "아군에게 [신속]/방어 레벨 증가/[충전 역장]/[충전] 횟수 N 부여" 에서 잰다.
ALLY_SUP = {}
# 소속 아군 보정 (2026-12-12 사용자 "아군 보정을 소속을 기준으로 재측정하는게 맞을거같애", measure_assoc): main() 이 채우면 ("on")
# 순위 시뮬(supply·gifts 없음)은 위 키워드 덱 표 대신 인격마다 소속 아군 표를 쓴다. 비면 키워드 덱 표 (기프트 시뮬·키워드 의존도·단독 실행)
PER_SUP = {}   # 인격 -> {키워드: (턴당 위력, 순 횟수)}: 팀 공급 없이 그 인격 혼자 대상에게 더한 양 (_ts_one)
ASSOC = {}
ENEMIES = {
    "boss":   {"base": 5, "coin": 3, "n": 3},   # 보통 보스 한 슬롯
    "strong": {"base": 8, "coin": 4, "n": 3},   # 합이 강한 적
}
OVER_RE = re.compile(r"(\d+)\s*(?:을|를)?\s*초과하는\s*(?:자신의\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(위력|횟수)?\s*(?:을|를)?\s*(?:최대\s*(\d+)\s*까지\s*)?"
                     r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:으)?로\s*전환")   # "25를 초과하는 [호흡] 위력을 최대 15까지 [월하청도]로 전환"
CONVERT_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:을|를)?\s*최대 (\d+)\s*소모하여,?\s*(?:소모한\s*)?\[[^\]]+\]\s*(\d+)\s*당,?\s*\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(\d+)\s*(?:얻음|부여)")
SP_RE = re.compile(r"(?<!대상의 )(?<!적의 )정신력(?:을|이)?\s*(\d+)\s*(감소|소모|회복)")
SELF_INCL = ("자신과", "자신을 포함", "본인을 포함", "자신 포함")

# ── 정신력·체력·흐트러짐 (2026-12-07 사용자 "약한 부분까지 고칠 수 있으면", 팀 자원 모형) ──
# 정신력 증감 조건은 인격 데이터 mentalConditionInfo 를 그대로 읽는다 (Gemini 가정 검증: 합 승리 10 x (1 + 0.2 x (합 수 - 1)) 은 맞고,
# 합 패배 감소는 7명만, 턴마다 팀 회복은 없다. 팀 몫은 처치·아군 사망 때만).
MENTAL_RX = (
    (re.compile(r"^OnWinDuelAsParryingCountMultiply(\d+)AndPlus(\d+)Percent(IfMpNotLessThan0)?"), "win"),
    (re.compile(r"^OnLoseDuelAsParryingCountMultiply(\d+)AndPlus(\d+)Percent"), "lose"),
    (re.compile(r"^OnWinDuelLessMpTarget(\d+)"), "win_less"),
    (re.compile(r"^OnLoseDuelLessMpTarget(\d+)"), "lose_less"),
    (re.compile(r"^OnKillEnemyByOtherAlly\w*?(\d+)$"), "ally_kill"),
    (re.compile(r"^OnKillEnemy(?:AsLevelRatioMultiply|Mp)(\d+)$"), "kill"),
    (re.compile(r"^OnDie\w*?(\d+)$"), "ally_die"),
)
MENTAL_DEFAULT = {"add": ["OnWinDuelAsParryingCountMultiply10AndPlus20Percent", "OnKillEnemyAsLevelRatioMultiply10",
                          "OnKillEnemyByOtherAllyAsLevelRatioMultiply5"], "min": ["OnDieAllyAsLevelRatio10"]}


def mental_rules(ident):
    """[(사건, 부호, 기본값, 합 횟수 1회당 %, 정신력 0 이상일 때만)]: 사건 win/lose/win_less/lose_less/kill/ally_kill/ally_die."""
    out = []
    for side, conds in (ident.get("mental") or MENTAL_DEFAULT).items():
        for c in conds:
            for rx, ev in MENTAL_RX:
                m = rx.match(c)
                if m:
                    g = m.groups()
                    out.append((ev, 1 if side == "add" else -1, int(g[0]), int(g[1]) if len(g) > 1 and g[1] else 0, len(g) > 2 and bool(g[2])))
                    break
    return out


# 체력 회복·소모 (자기 몫)와 아군에게 주는 체력·정신력 (팀 자원 지표). 계산식("(…)만큼")은 읽지 않는다.
HEAL_STEAL = re.compile(r"(?:입힌\s*)?(?:체력\s*)?피해량의\s*(\d+)\s*%\s*만큼\s*(?:자신의\s*)?체력(?:을|이)?\s*회복(?:\s*\(최대\s*(\d+)\s*회복\))?")
HEAL_PCT = re.compile(r"(?<!대상의 )(?<!각 대상의 )최대\s*체력의\s*(\d+)\s*%\s*만큼\s*(?:자신의\s*)?(?:체력(?:을|이)?\s*)?(회복|소모|감소)")
HEAL_FLAT = re.compile(r"(?<![가-힣])체력(?:을|이)?\s*(\d+)\s*(%\s*)?(회복|감소|소모)")
ALLY_N = re.compile(r"아군\s*(?:인격\s*)?(\d+)\s*명|모든\s*아군")


def vital_items(line):
    """한 줄의 자기 체력 증감: [(종류, 값)] 종류 heal(고정)/heal_pct(최대 체력 %)/steal(피해량 %, 상한)/cost/cost_pct."""
    if re.search(r"아군|대상의\s*체력|적의\s*체력|처치|사망|1 미만으로|0이 되는|흐트러짐 상태가 해제|회복량", line):
        return []
    tr_ = re.search(r"감소할 때마다|잃으면|감소하면|잃을 때", line)   # "체력이 최대 체력의 3%만큼 감소할 때마다 …": 발동 조건이지 소모가 아니다
    if tr_:
        line = line[tr_.end():].split(",", 1)[1] if "," in line[tr_.end():] else ""
    out = []
    for m in HEAL_STEAL.finditer(line):
        out.append(("steal", (int(m.group(1)), int(m.group(2)) if m.group(2) else None)))
    if out:
        return out
    for m in HEAL_PCT.finditer(line):
        out.append(("heal_pct" if m.group(2) == "회복" else "cost_pct", int(m.group(1))))
    if out:
        return out
    for m in HEAL_FLAT.finditer(line):
        if "(" in line[max(0, m.start() - 12):m.start()]:
            continue
        pct = bool(m.group(2))
        out.append((("heal" if m.group(3) == "회복" else "cost") + ("_pct" if pct else ""), int(m.group(1))))
    return out


def ally_items(line):
    """아군에게 주는 체력·정신력 회복: [(자원 HP/SP, 한 명당 양, 받는 아군 수, 최대 체력 % 여부)]. 자신을 뺀 아군만 센다."""
    if "아군" not in line or "회복" not in line or re.search(r"사망|처치|대기|복귀|0이 되는", line):
        return []
    m = ALLY_N.search(line)
    k = (5 if "자신을 제외" in line else 6) if m and m.group(0).startswith("모든") else int(m.group(1)) if m else 1
    if m and not m.group(0).startswith("모든") and re.search(r"자신과|자신을 포함", line):
        pass   # "자신과 … 아군 1명": 아군 1명 (자신 몫은 자기 회복 줄로)
    out = []
    for rx, res in ((r"정신력(?:을)?\s*(\d+)\s*(?:을|를)?\s*회복", "SP"), (r"체력(?:을)?\s*(\d+)\s*(?:을|를)?\s*회복", "HP")):
        for x in re.finditer(rx, line):
            out.append((res, int(x.group(1)), k, False))
    for x in re.finditer(r"최대\s*체력의\s*(\d+)\s*%\s*만큼\s*(?:체력(?:을)?\s*)?회복", line):
        out.append(("HP", int(x.group(1)), k, True))
    return out


BURN_SAFE = re.compile(r"\[화상\] 피해로 흐트러짐 상태가 되거나 체력이 1 미만")
# "[화상] 효과로 받는 피해량 -50% (소수점 버림)" / "- 체력이 50% 미만이면 효과가 강화되어, [화상] 효과로 받는 피해량 -75%":
# 자기 [화상] 턴 종료 피해를 줄인다 (2026-12-11 Gemini 대조, 11216·10216. 전에는 자기 화상 피해를 그대로 받았다)
BURN_CUT = re.compile(r"\[화상\] 효과로 받는 피해량\s*-\s*(\d+)\s*%")


def burn_cuts(lines):
    """패시브 줄의 자기 [화상] 피해 감소: [(체력 % 미만 문턱 | None, 감소율)]."""
    return [(float(t_.group(1)) if t_ else None, int(m_.group(1)) / 100) for l in lines for m_ in [BURN_CUT.search(l)] if m_
            for t_ in [re.search(r"체력이\s*(\d+)\s*%\s*미만", l)]]


def burn_taken(b, cuts, hp_pct):
    """자기 [화상] 위력 b 가 턴 종료에 주는 피해. 가장 큰 감소율 하나 (체력 문턱 줄은 체력이 그 % 미만일 때), 줄인 피해의 소수점은 버린다 (가정)."""
    c = max((c_ for t_, c_ in cuts if t_ is None or hp_pct < t_), default=0.0)
    return int(b * (1 - c)) if c else b
COST_SAFE = re.compile(r"체력 (?:감소|소모) 효과로 흐트러지거나 체력이 1 미만")
DEATH_SAVE = re.compile(r"^(?!.*아군)(?:이번 전투에서 )?체력이 0이 되는 피해를 받(?:을|았을) 때")
# 패시브 '상시' 줄 중 발동 때를 읽을 수 있는 꼴 (2026-12-07, 전에는 '상시'라 한 번도 발동하지 않았다)
ALWAYS_PH = (
    (re.compile(r"흐트러짐 상태가 되면|흐트러짐 상태가 될 때"), "흐트러짐"),
    (re.compile(r"체력이 0이 되는 피해를 받"), "버팀"),
    (re.compile(r"\[?진동 폭발\]?\s*(?:발생\s*)?시|\[?진동 폭발\]?\s*을 당하는"), "진동 폭발"),
    (re.compile(r"적이 \[침잠\] 피해를 받으면"), "침잠 발동"),
    (re.compile(r"^\s*-?\s*전투 시작(?!\s*시)"), "전투 시작"),
    (re.compile(r"전투에 (?:첫\s*)?등장할 때"), "등장"),
    (re.compile(r"이번 턴에 자신의 체력을 최대 체력의 \d+% 이상 잃으면"), "턴 종료"),
)
HP_STEP = re.compile(r"체력이 최대 체력의 ([\d.]+)%만큼 감소할 때마다")
TURN_LOSS = re.compile(r"이번 턴에 자신의 체력을 최대 체력의 (\d+)% 이상 잃으면")
GIVE_AMP_RE = re.compile(r"((?:\[(?:[^\[\]]|\[[^\[\]]*\])+\]\s*,?\s*)+)부여\s*(?:량|값)\s*\+\s*(\d+)")
STG_BON = (0.0, 1.0, 1.5, 2.0)   # 흐트러짐·흐트러짐+·흐트러짐++: 물리 내성이 x2/x2.5/x3 로 바뀜 (위키 Stagger)


def owns_sp(M):
    """메커니즘 스크립트가 정신력을 직접 정하는가 (그 인격의 패시브 정신력 줄은 공통 규칙이 다시 읽지 않게)."""
    try:
        t = open(M.__file__, encoding="utf-8").read()
    except (OSError, AttributeError):
        return False
    return bool(re.search(r"\.sp\s*=", t) or "m10115" in t)


def self_incl(t):
    """자신도 받는 아군 대상: "자신을 포함한 …", 제외 말이 없는 "모든 아군에게" (2026-12-02 진단 11216 [새벽맞이])."""
    return any(w in t for w in SELF_INCL) or (bool(re.search(r"모든 아군(?:\s*인격)?에게", t)) and not re.search(r"제외|다른 아군|자신을 뺀|자신 외", t))
SKIP_WORDS = ("아군", "적 처치", "사망", "처치했", "처치 시", "처치시", "처치하", "흐트러짐 상태가 되거나", "흐트러짐, 부위", "E.G.O", "퇴각", "대기", "편성", "합 패배",
              "처음으로 흐트러")


def key(name):
    name = name.strip()   # "[공격 레벨 감소 ]" 같은 괄호 안 공백
    return KW.get(name, name)


class Unit:
    def __init__(self, caps, dual=(), is_tg=False):
        self.is_tg = is_tg  # 시뮬의 대상(적). 자원 상한은 자신과 같은 정의를 쓴다
        self.st = {}        # 자원 -> [위력, 횟수]
        self.next = {}
        self.sp = 0
        self.caps = caps
        self.dual = set(dual)   # 위력과 횟수를 따로 세는 고유 자원 (정의문 "특수 충전": [생체 재료], [보존], [맥동] 등)
        self.block = frozenset()   # 키워드 값 측정(keyword_value)에서 끈 키워드: 누가 주든 얻지 못한다
        self.state = {}         # 상태 조건 값 (속도, 체력%, 공명 …): 조건 해석기의 '@이름' 항이 읽는다
        # 체력 상한·받는 피해·받는 회복 배율 (기프트 결의: 시 협회 "최대 체력 상한 49% 고정 대신 받는 피해량과 회복량 75% 감소", giftreg g9140)
        self.hp_cap, self.taken_mult, self.heal_mult = 1.0, 1.0, 1.0
        self.given = None       # 대상 장부에서: 이 인격이 준 상태 횟수 {키워드: 합} (팀 기여, 2026-12-23). None 이면 세지 않는다

    def get(self, k, count=False):
        if k[:1] == "@":
            if k == "@정신력":
                return self.sp
            if k == "@부정 효과":   # 이 유닛에 걸린 상태 수 + 팀원이 건 다른 효과 (가정)
                return sum(1 for v in self.st.values() if v[0] or v[1]) + self.state.get("부정 효과+", 0)
            return self.state.get(k[1:], 0)
        v = self.st.get(k)
        if not v:
            return 0
        if k.startswith("진동 - "):   # 특수 진동은 대상 [진동]의 위력·횟수를 그대로 쓴다 (표식이 있을 때)
            w = self.st.get("Vibration")
            return (w[1] if count else w[0]) if w else 0
        if k in KW_V or k in self.dual:
            return v[1] if count else v[0]
        return v[0]   # 고유 자원은 수치 하나

    def add(self, k, pot=0, cnt=0, nxt=False):
        if self.block and (k in self.block or (k.startswith("진동 - ") and "Vibration" in self.block)):
            return
        if self.given is not None and cnt > 0 and not nxt and k in self.given:   # 다음 턴 부여는 그 턴이 와서 합쳐질 때
            self.given[k] += cnt
        tgt = self.next if nxt else self.st
        v = tgt.setdefault(k, [0, 0])
        if k in self.dual or k == "Charge":   # [충전]도 위력과 횟수를 따로 센다 (횟수만 얻어도 위력이 생기지 않는다)
            v[0] = max(0, min(self.caps.get(k, 99), v[0] + pot))
            v[1] = max(0, min(self.caps.get(k + "#횟수", 99), v[1] + cnt))
            if not v[0] and not v[1]:
                tgt.pop(k, None)
        elif k in KW_V:   # 위력만 얻으면 횟수 1, 횟수만 얻으면 위력 1 (없던 상태가 생길 때, 충전 제외)
            if pot and not v[1] and not cnt:
                cnt = 1
            if cnt > 0 and not v[0] and not pot:
                pot = 1
            v[0] = min(self.caps.get(k, 99), v[0] + pot)
            v[1] = min(self.caps.get(k + "#횟수", 99), v[1] + cnt)
        else:
            nv = max(v[0], pot + cnt) if k in REFRESH and pot + cnt > 0 else v[0] + pot + cnt
            v[0] = max(0, min(self.caps.get(k, 99), nv))
            v[1] = 1 if v[0] else 0
            if not v[0]:
                tgt.pop(k, None)

    def spend(self, k, n=None, count=False):
        v = self.st.get(k)
        if not v:
            return 0
        if n is None:   # 전부 소모: 횟수로 쓴 줄이면 횟수를 돌려준다
            had = v[1] if count and (k in KW_V or k in self.dual) else v[0]
            if count and v[0] > 0 and (k in self.dual or k == "Charge"):   # "[충전] 횟수를 전부 소모": 위력은 남는다
                v[1] = 0
                return had
            self.st.pop(k, None)
            return had
        i = 1 if (count and (k in KW_V or k in self.dual)) else 0
        if v[i] < n:
            return 0
        v[i] -= n
        if k in self.dual or k == "Charge":   # 충전류는 횟수만 있어도 남는다
            if v[0] <= 0 and v[1] <= 0:
                self.st.pop(k, None)
        elif v[0] <= 0 or (k in KW_V and v[1] <= 0):
            self.st.pop(k, None)
        return n

    def tick(self, k, n=1):
        v = self.st.get(k)
        if v:
            v[1] -= n
            if v[1] <= 0:
                del self.st[k]


NUM = r"(\d+)"
COND_RE = re.compile(r"(대상|자신|메인 대상)(?:에게|의|이|에게서)?\s*\[([^\]]+)\]\s*(횟수)?\s*(?:와 [^,]*?)?(?:이|가)?\s*(\d+)?\s*(이상|당|미만|이면|면|이 있으면|가 있으면|있으면|마다)")
CONSUME_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:위력\s*)?(횟수)?\s*(?:을|를)?\s*(?:최대 )?(\d+)\s*(?:까지)?\s*(?:을|를)?\s*소모(?!했다면|했으면|하였다면|하였으면|한 경우|하지)")
CONSUME_ALL_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:을|를)?\s*(?:전부|모두) 소모(?!했다면|했으면|하였다면|하였으면|한 경우|하지)")
GAIN_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:위력\s*)?(횟수\s*)?(?:을|를)?\s*(\d+)\s*(?:을|를)?\s*(?:추가로 )?(?:얻|획득)")   # "[맥동] 횟수 1 얻음" 도
SELFCNT_RE = re.compile(r"자신의\s*\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(\d+)\s*증가")
NEG_AFTER = re.compile(r"^[^.]*?효과(?:가|는)?\s*발동하지\s*않")   # "… [화상] 부여, [화상] 횟수 증가 효과가 발동하지 않음": 부여가 아니라 막는 줄 (2026-12-11, 10512)
ALLY_HDR = re.compile(r"아군[^.,]{0,40}?에게|대상이 아군이면")   # 아군에게 거는 머리 줄 (패시브는 hskip_ 가 이미 물려준다)
SELF_EXCL = re.compile(r"(?:자신|본인)을 제외한")   # "자신을 제외한 검계 조직원에게 [X] 부여": 아군 몫 (2026-12-11, 10508)
GIVE1_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*()(?:을|를)?\s*부여(?!하|되)")   # 숫자 없는 "[X] 부여" (패시브)
GIVE_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(\d+)\s*(?:을|를)?\s*(?:추가로?\s*)?(?:부여|증가)")
EXPR_RE = re.compile(r"\(([^()]{1,40})\)\s*만큼\s*(?:다음 턴에\s*)?(자신의\s*|자신에게\s*|대상의\s*|대상에게\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:을|를)?\s*(?:추가로\s*)?(증가|얻음|얻고|부여)(?:\.?\s*\(최대\s*(\d+)[^)]*\))?")
CUMUL_RE = re.compile(r"(?:누적으로\s*)?(?:자신(?:의|이)\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:을|를)?\s*(\d+)\s*(?:을|를)?\s*소모할\s*때\s*마다,?\s*"
                      r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:위력\s*)?(?:을|를)?\s*(\d+)\s*(?:을|를)?\s*얻")
# 다른 어순: "전투 중 소모한 자신의 [맥동] 횟수 누적 10당 [맥동] 위력 1 얻음" (그룹 순서는 CUMUL_RE 와 같다)
CUMUL2_RE = re.compile(r"소모한\s*(?:자신의\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:누적\s*)?(\d+)\s*당,?\s*"
                       r"(?:자신의\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:위력\s*)?(?:을|를)?\s*(\d+)\s*(?:을|를)?\s*얻")
# 정의문 "턴 종료 시 횟수 1 감소" ([충전]과 특수 충전 자원). 화상·출혈 등 기본 키워드는 따로 처리한다
TBURST_RE = re.compile(r"\[?진동 폭발\]?\s*(?:(\d+)\s*회)?\s*(?=\.|,|$|발생)")
# "[진동 폭발]의 흐트러짐 피해량 +15%" (패시브), "(소모한 [충전] 횟수 X 5)% 만큼 [진동 폭발]의 흐트러짐 피해량이 증가함 (최대 50%)" (스킬 코인)
TBM_RE = re.compile(r"\[진동 폭발\]의\s*흐트러짐 피해량\s*\+\s*(\d+(?:\.\d+)?)%")
TBX_RE = re.compile(r"\(([^()]+)\)%\s*만큼\s*\[진동 폭발\]의\s*흐트러짐 피해량이\s*증가\S*(?:\s*\(최대\s*(\d+)%\))?")
# 코인 줄 "피해량의 30%만큼 흐트러짐 손상을 입힘" / "흐트러짐 손상 5": 보스 흐트러짐 문턱을 올린다 (진동 폭발처럼, 2026-12-11)
STGDMG_RE = re.compile(r"피해량의\s*(\d+)\s*%\s*만큼\s*흐트러짐 손상|흐트러짐 손상\s*(\d+)")
DEC_RE = re.compile(r"(자신의\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:을|를)?\s*(\d+)\s*감소")
DECAY_RE = re.compile(r"턴 종료\s*시,?\s*횟수\s*1\s*감소")
# "[충전]이 3/5 이상이면, 코인 위력 +1/+2" 처럼 문턱과 수치를 단계로 묶은 줄
TIER_RE = re.compile(r"(\d+(?:\s*/\s*\d+)+)\s*(이상|미만)")
TIER_VAL_RE = re.compile(r"\+(\d+)((?:\s*/\s*\+?\d+)+)(%?)")
LIMIT_RE = re.compile(r"(턴|스킬|전투)\s*당\s*(?:최대\s*)?(\d+)\s*회")
LIMIT_Q_RE = re.compile(r"\(\s*(턴|스킬|전투)\s*당\s*최대\s*(\d+)\s*\)")


def limit_of(line):
    """"(턴당 1회)", "(턴 당 최대 3회)", "(스킬당 2회)": 이벤트 발동 횟수 상한.
    "[적안] 1 얻음 (턴 당 최대 3)" 처럼 '회' 없는 수량 상한은 한 번에 얻는 양으로 나눈 횟수 (전에는 상한 없음, 2026-12-07)."""
    m = LIMIT_RE.search(line)
    if m:
        return (m.group(1), int(m.group(2)))
    m = LIMIT_Q_RE.search(line)
    if m:
        g_ = re.search(r"(\d+)\s*(?:을|를)?\s*(?:추가로\s*)?(?:얻|획득|부여|증가)", line[:m.start()])
        if g_ and int(g_.group(1)) > 0:
            return (m.group(1), max(1, int(m.group(2)) // int(g_.group(1))))
    return None


GAIN0_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:을|를)?\s*(?:얻(?:음|으며|고)(?![가-힣])|획득(?!하))")   # 숫자 없는 상태 획득 ("[도깨비팔]을 얻으며")
CLAUSE_CUT = re.compile(r"(얻으며|얻고|부여하며|부여하고|증가하고|증가하며),\s*")


# "합 횟수에 비례하여 피해량 증가(합 횟수 1 당 +5%. 최대 50%)" -> "합 횟수 1 당 피해량 +5% (최대 50%)" (엔진 공통 원인 정리, 2026-12-07)
PROP_RE = re.compile(r"(?:[가-힣][가-힣 ]*?)에 비례하여\s*(피해량|코인 위력|최종 위력|합 위력)\s*(?:이\s*)?증가\s*\(\s*([^()]*?\d+)\s*당\s*\+?\s*(\d+%?)\s*[.,]\s*(최대\s*\d+%?)\s*\)")


# "적(본체)의 잃은 체력 비율만큼 피해량 증가", "메인 타겟의 잃은 체력 비율만큼 피해량이 증가 (최대 100%)" (2026-12-11 Gemini 대조, 전에는 규칙이 없었다)
LOST_RATIO_RE = re.compile(r"(자신|대상|적\(본체\)|대상\(본체\)|메인 타겟|메인 대상)의\s*잃은 체력 비율만큼\s*피해량(?:이)?\s*증가(?:\s*\(\s*최대\s*(\d+)\s*%\s*\))?")


def prop_norm(line):
    """'~에 비례하여 X 증가 (… N 당 +Y. 최대 Z)' 와 '속도가 대상보다 높을수록 … (속도 차이 N 당 …. 최대 M)' 을 'N 당 X +Y (최대 Z)' 꼴로.
    전에는 위력 줄의 '+1' 두 개를 더해 최대치를 2로 읽었다 ("최대 3" 줄도).
    'X의 잃은 체력 비율만큼 피해량 증가' 는 'X의 잃은 체력 1%당 피해량 +1% (최대 N%)' 로 (상한 없으면 100%)."""
    line = PROP_RE.sub(lambda m: f"{m.group(2)} 당 {m.group(1)} +{m.group(3)} ({m.group(4)})", line)
    line = LOST_RATIO_RE.sub(lambda m: f"{'자신' if m.group(1) == '자신' else '대상'}의 잃은 체력 1%당 피해량 +1% (최대 {m.group(2) or 100}%)", line)
    # "합 진행 시 대상의 합 위력 -2": 합에서 적 위력을 깎는 것 = 내 합 위력 +2 (⟨en⟩ 표시: 점수 psv_power 에서 빼지 않는다, 2026-12-07 전에는 버림)
    line = re.sub(r"대상의\s*합 위력\s*-\s*(\d+)", r"합 위력 +\1⟨en⟩", line)
    return CD.SPEED_MORE.sub(r"\1 높으면, \2 (\3)", line)


def cond_prefix(line):
    """이벤트 앞 조건 마디: 첫 효과 말(얻음·부여·증가·소모·감소·회복) 앞의 마지막 '…면,'·'…경우,'·'…때,'·'…당,' 까지.
    전에는 첫 쉼표에서 잘라 "대상의 [파열]이 15, [파열] 횟수가 3 이상이면, …" 의 조건이 반만 읽혔다 (2026-12-07). 없으면 첫 쉼표 앞."""
    if "," not in line:
        return ""
    v = re.search(r"얻|부여|증가|소모|감소|회복", line)
    lim = v.start() if v else len(line)
    lc = [m for m in re.finditer(r"(?:면|경우|때|당)\s*,", line) if m.end() <= lim]
    return line[:lc[-1].end()].rstrip(" ,") if lc else line.split(",")[0]


def win_gate(line):
    """'합 승리' 가 이 줄의 위력·피해량 효과에 걸리는가. "합 승리 시 [호흡] 횟수 1 증가 [호흡] 횟수 5당 코인 위력 +1" 의 위력은
    앞 효과(증가)로 끝난 마디 뒤라 합 승리와 상관없이 늘 붙는다."""
    i = line.find("합 승리")
    if i < 0:
        return False
    m = CD.MOD_AT.search(line, i)
    return not re.search(r"(?:증가|감소|얻음|부여|회복|소모)(?:하고|하며|하여)?\s+\[", line[i:m.start()] if m else line[i:])


def cut_clause(line):
    """"[X]을 얻으며, 자신을 제외한 … 아군 …" 처럼 뒤 절만 모형 밖이면 그 절을 떼고 앞 절은 살린다."""
    m = CLAUSE_CUT.search(line)
    if m and any(w in line[m.end():] for w in SKIP_WORDS) and not any(w in line[:m.start()] for w in SKIP_WORDS):
        return line[:m.start()] + ("얻음" if m.group(1).startswith("얻") else "부여" if m.group(1).startswith("부여") else "증가")
    return line


START_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(\d+)\s*(?:을|를)?\s*가지고 시작")
AMP_RE = re.compile(r"\[(진동 - [^\[\]]+)\]\s*(?:으)?로\s*\[(진폭 변환|진폭 얽힘)\]")   # 특수 진동: "[진동 - 작열]로 [진폭 변환]"
HOLD_RE = re.compile(r"상시 적용\s*:?\s*(.+?)\s*보유")   # "상시 적용: [작열 추진탄] 15개 보유" (탄환류: 전투를 가득 찬 채 시작)
HOLD_ITEM = re.compile(r"(?:\[((?:[^\[\]]|\[[^\[\]]*\])+)\]|(탄환))\s*(\d+)\s*개")
TRANSFORM_RE = re.compile(r"^\s*(?:\[사용전\]|턴 시작 시)?\s*(.*?)(?:,|이면|면)\s*(?:대신\s*)?['‘](.+?)['’]\s*(?:으)?로\s*(?:발동|변경)")
# '대신' 줄 (엔진 공통 원인 정리, 2026-12-07). 전에는 줄에 '대신'이 있으면 통째로 버렸다.
#  - 갈래: "- [지령의 가호]가 9면, 대신 피해량 +60%" = 조건이 맞으면 앞 줄(위 두 효과) 대신 이 효과. 앞 줄 효과에 'unless'(이 줄 조건)를 붙이고,
#    이 줄 조건을 못 읽으면 앞 줄과 같은 자원·수치의 차이만 더한다 (늘 더 센 갈래).
#  - 막기: "…이면, 이 스킬에서 [파열]과 [파열] 횟수를 부여하지 않는 대신 코인 위력 +1" = 조건이 맞는 사용에서 그 부여를 막고 뒤 효과를 낸다.
ALT_RE = re.compile(r"(면|경우|때)\s*,?\s*(위 두 효과\s*|이 효과\s*|효과를\s*)?대신(?:하여)?\s*,?\s*")
SUPP_RE = re.compile(r"(?:이 스킬(?:에서|의 적중\s*시 효과로)\s*)?((?:\[[^\[\]]+\](?:\s*횟수)?\s*(?:과|와|,)?\s*)+)(?:을|를)\s*부여하지 않는 대신,?\s*")


def _gate_of(x, per_ok=False):
    """규칙·이벤트의 판정 조건 (문턱형만, '당'은 빼고): 갈래의 'unless' 로 쓴다.
    per_ok: 문턱 + '당' 갈래 ("- 자신에게 [사완]이 있으면, 대신 … 합 5 당 코인 위력 +1 (최대 6)")는 문턱만 떼어 쓴다 (2026-12-11 Gemini 대조,
    전에는 앞 줄을 끄지 않고 최대치 차이(6-4)만 더해 사완이 있을 때 min(4, 합/8) + min(2, 합/5) 로 읽었다)."""
    sp_ = x.get("spec") or x.get("xspec")
    if sp_ and sp_.get("gates") and sp_.get("per") and per_ok:
        return {"gates": sp_["gates"], "per": None}
    return sp_ if sp_ and sp_.get("gates") and not sp_.get("per") else None


def link_alt(hist, rules, events):
    """'대신' 갈래 줄의 효과를 앞 줄(같은 코인, '위 두 효과'면 앞 두 줄) 효과에 잇는다. 갈래 조건을 읽었으면 앞 줄 효과에 unless,
    못 읽었으면 같은 자원·같은 수치 종류의 차이만 남긴다 (갈래가 늘 더 센 쪽)."""
    for k, (coin_, rs, re_, es, ee, alt_) in enumerate(hist):
        if not alt_ or alt_[0] != "alt" or (re_ == rs and ee == es):
            continue
        bases = [h for h in hist[:k] if h[0] == coin_ and (h[2] > h[1] or h[4] > h[3]) and not (h[5] and h[5][0] == "alt")][-alt_[2]:]
        b_rules = [r for h in bases for r in rules[h[1]:h[2]]]
        b_evs = [e for h in bases for e in events[h[3]:h[4]]]
        for r in rules[rs:re_]:
            g_ = _gate_of(r, per_ok=True)
            if g_ and b_rules:
                for b in b_rules:
                    b.setdefault("unless", []).append(g_)
            elif b_rules and "xdmg" not in r:
                for b in b_rules:
                    if "xdmg" in b:
                        continue
                    for k_ in r["mod"]:
                        if b["mod"].get(k_):
                            r["mod"][k_] = max(0.0, r["mod"][k_] - b["mod"][k_])
                            r["_alt"] = True
        alt_use = any(e["op"] in ("use", "all") or re.search(r"소모(?!한)", e["line"]) for e in events[es:ee])   # 갈래도 소모하면 앞 줄 소모를 바꾼다
        for e in events[es:ee]:
            g_ = _gate_of(e)
            same = [b for b in b_evs if b["op"] == e["op"] and b["res"] == e["res"] and b["who"] == e["who"] and bool(b.get("cnt")) == bool(e.get("cnt"))]
            if g_ and b_evs:
                for b in b_evs:
                    if b["op"] in ("use", "all") and not alt_use:
                        continue   # 갈래는 얻는 효과만 바꾼다: 앞 줄의 소모는 그대로 ("… 10 소모. 소모한 만큼 얻음. …면, 대신 (소모한 … x 2)만큼", 2026-12-11)
                    b.setdefault("unless", []).append(g_)
            elif same and isinstance(e.get("n"), int) and isinstance(same[-1].get("n"), int):
                e["n"], e["_alt"] = max(0, e["n"] - same[-1]["n"]), True
    rules[:] = [r for r in rules if not r.get("_alt") or any(r["mod"].values())]
    events[:] = [e for e in events if not e.get("_alt") or e["n"]]


# 파괴 불가 코인으로 바꾸는 스킬 줄 (엔진 공통 원인 정리, 2026-12-07): "…이면, 이 스킬의 모든 코인이 [파괴 불가 코인]으로 변경됨",
# "- 마지막 코인이 [파괴 불가 코인]이 됨", "([해금] 단계-1)만큼 마지막 코인부터", "자신의 [충성 페로몬]만큼 3코인부터", "2코인이 …"
UNB_RE = re.compile(r"(?:(\([^()]+\)|(?:자신의\s*)?\[(?:[^\[\]]|\[[^\[\]]*\])+\](?:\s*단계)?)\s*만큼\s*)?(?:이 스킬의\s*|스킬의\s*)?"
                    r"(모든 코인|마지막 코인|(\d)코인)(?:이|부터)?\s*(?:모두\s*)?\[파괴 불가 코인\]")
UNB_ALL_RE = re.compile(r"(?<!코인이 )(?<!코인부터 )\[파괴 불가 코인\]\s*(?:으로|이)\s*(?:변경|됨)")


def unb_of(line, P, hdr):
    """스킬 줄이 코인을 파괴 불가로 바꾸면 {kind, n, expr, spec, half} (아니면 None). 코인을 더하는 줄("1개 추가됨")은 모형 밖."""
    m = UNB_RE.search(line)
    if m and "추가" in line[m.end():m.end() + 12]:
        return None
    if m:
        kind = "all" if m.group(2) == "모든 코인" else "last" if m.group(2) == "마지막 코인" else "idx"
        u = {"kind": kind, "n": int(m.group(3)) - 1 if m.group(3) else None, "expr": None}
        if m.group(1):
            u["expr"] = re.sub(r"\s*단계", "", m.group(1)[1:-1] if m.group(1).startswith("(") else m.group(1))
        pre_ = line[:m.start()]
    else:
        m = UNB_ALL_RE.search(line)
        if not m or not CD.TAG_RE.sub("", line[:m.start()]).strip(" ,-"):
            return None   # 코인 줄의 "[파괴 불가 코인]" 표시 (데이터 SuperCoin 이 맡음)
        u, pre_ = {"kind": "all", "n": None, "expr": None}, line[:m.start()]
    pre_ = re.sub(r"[^,]*(?:최종|기본|코인|합)\s*위력\s*\+\s*\d+[^,]*,?\s*$", "", pre_)   # "…, 기본 위력 +3, 피해량 +30%, [파괴 불가 코인]으로": 앞 효과 마디는 조건이 아니다
    sp_ = P.parse(pre_, hdr) if (CD.TAG_RE.sub("", pre_).strip(" ,") or hdr) else None
    u["spec"] = sp_ if sp_ and sp_["gates"] else None
    u["half"] = sp_ is False or (not u["spec"] and (pre_cond(pre_) or bool(hdr and pre_cond(hdr))))
    return u


def alt_line(line):
    """'대신' 줄을 읽을 수 있는 꼴로: ('alt', 고친 줄, 앞 줄 수) / ('supp', 고친 줄, {(자원, 'pot'|'cnt')}) / None (모형 밖: 그대로 버림)."""
    if "대신" not in line or "못했으면" in line:
        return None
    m = SUPP_RE.search(line)
    if m:
        res = set()
        for r_ in re.finditer(r"\[([^\[\]]+)\](\s*횟수)?", m.group(1)):
            res.add((key(r_.group(1)), "cnt" if r_.group(2) else "pot"))
        rest = line[m.end():]
        return ("supp", line[:m.start()] + ("" if "않" in rest else rest), res, line[:m.start()])
    m = ALT_RE.search(line)
    if m and not re.search(r"[가-힣\]]\.\s", line[:m.start()]):   # "A 1 얻음. B면, 대신 …" 처럼 한 줄에 본 효과와 갈래가 같이 있으면 모형 밖
        return ("alt", line[:m.start()] + m.group(1) + ", " + line[m.end():], 2 if (m.group(2) or "").startswith("위 두") else 1)
    return None


ALT_LEAD = re.compile(r"^\s*-?\s*((?:\[[^\[\]]+\]\s*)*(?:[가-힣 ]{0,12}?(?:적중|사용|종료|시작|승리|패배)\s*시\s+)?)")


def split_alt(line):
    """한 줄에 본 효과와 '대신' 갈래가 같이 있는 줄을 두 줄로 나눈다 (2026-12-11 Gemini 대조, 전에는 스킬 줄이면 통째로 버렸다):
    "[합 승리시] [호흡] 횟수 10 소모. 소모한 [호흡] 횟수만큼 [호흡]을 얻음. 대상이 …면, 대신 (… x 2)만큼 [호흡]을 얻음"
    -> 앞 문장들(본 효과) + 앞머리 시점 꼬리표를 물려받은 갈래 줄 ("[합 승리시] 대상이 …면, 대신 …"). 갈래 줄은 alt_line·link_alt 가 앞 줄에 잇는다."""
    if "대신" not in line or "못했으면" in line or SUPP_RE.search(line):
        return [line]
    m = ALT_RE.search(line)
    cuts = list(re.finditer(r"[가-힣\]]\.\s+", line[:m.start()])) if m else []
    if not cuts:
        return [line]
    c = cuts[-1]
    head = line[:c.start() + 2]
    return [head, ALT_LEAD.match(head).group(1) + line[c.end():]]


TRANSFORM2_RE = re.compile(r"^\s*['‘](.+?)['’]\s*(?:으)?로\s*(?:발동|변경)")   # 앞 줄 "[사용전] …이면," 에 이어지는 줄
# 항목 전체가 "최댓값 N"·"최대 N" 인 꼴은 쌍점이 없어도 상한 ([미끼 요정] '- 최댓값 5', 2026-12-21 V5)
CAP_DEF_RE = re.compile(r"(?<!횟수 )(?<!횟수)(?:최댓값|최대값|최대치|최대)\s*[:：]\s*(\d+)|(?:^|/|\n)\s*-?\s*(?:최댓값|최대값|최대치|최대)\s*(\d+)\s*(?=/|\n|$)")


LIST_RE = re.compile(r"((?:\[[^\]]+\]\s*\d+\s*,\s*)+\[[^\]]+\]\s*\d+)\s*(?:을|를)?\s*(부여|얻음|얻고|획득)")


BARE_KW = re.compile(r"(출혈|파열|진동|화상|침잠|호흡|충전)(?!\s*(?:폭발|범람|증폭|역장))(?!법|량|률|[가-힣]*\])")


NEST_BR = r"\[(?:[^\[\]]|\[[^\[\]]*\])*\]"   # 겹친 괄호 이름 "[묵 공방 - 예[銳] 2식 발도 / 추력:도깨비불]"


def split_outside(text, pat):
    """괄호 이름 밖에서만 나눈다 (이름 안의 " / " 는 구분자가 아니다)."""
    prot = re.sub(NEST_BR, lambda m: m.group(0).replace("/", "\x00"), text)
    prot = re.sub(r"\([^()]*\)", lambda m: m.group(0).replace("/", "\x00"), prot)   # "(보호막 수치 / 10)만큼" 같은 계산식도 (2026-12-07)
    return [x.replace("\x00", "/") for x in re.split(pat, prot)]


ANY_HDR = re.compile(r"아래\s*조건(?:을|를|들)?\s*(?:중\s*)?(?:(하나라도|하나|모두|전부)\s*(?:를|을)?\s*)?만족\s*(?:시|하면|할 경우|하는 경우)\s*,?\s*")


def join_cond(lines):
    """"[사용시] [코트]가 50 이상이면," + 다음 줄 "합 위력 +1, 피해량 +30%" 처럼 조건만 있는 줄과 효과 줄이 갈라진 것을 잇는다
    (다음 줄이 "-"·"·"·"[태그]" 로 시작하면 머리 줄과 하위 줄이라 잇지 않는다)."""
    out = []
    for c, l, k in lines:
        if out and out[-1][0] == c and cond_only(out[-1][1], l):
            out[-1] = (c, out[-1][1].rstrip() + " " + l.strip(), out[-1][2])
            continue
        out.append((c, l, k))
    return out


def cond_only(prev, nxt):
    """prev 가 조건만 있는 줄("…15 이상이면,")이고 nxt 가 그 효과 줄인가 (nxt 가 "-"·"·"·"[시점 태그]" 로 시작하면 하위 줄이라 아님)."""
    return bool(re.search(r"(?:면|경우)\s*,\s*$", prev)) and not CD.MOD_AT.search(prev) and bool(nxt.strip()) \
        and not re.match(r"\s*[-·‘']", nxt) and not re.match(r"\s*\[[^\[\]\-]*(?:시|전|후|패배|승리)\]", nxt) \
        and not re.search(r"얻|부여|소모|증가|감소|발동", prev.split(",")[-2] if "," in prev else "")


def skip_txt(t):
    """SKIP_WORDS 검사용: "기본 공격 스킬 또는 E.G.O 스킬", "'사쿠라센' 또는 E.G.O 스킬" 처럼 스킬 범위만 말하는 E.G.O 는 뺀다."""
    t = re.sub(r"(?:'[^']*'|‘[^’]*’|기본 공격 스킬|기본 스킬)\s*또는\s*E\.G\.O\s*스킬", "", t)
    # '아군' 이라고 쓰지 않은 다른 인격 대상: "자신의 양 옆의 흑운회 소속 인격에게", "[와일드헌트]를 부여한 인격에게" (전에는 적에게 감, 2026-12-07)
    return re.sub(r"양 옆(?:의|에 있는)?\s*[^,]*?(?:인격|캐릭터)에게|부여한 인격에게", "아군에게", t)


def join_cond_txt(parts):
    """패시브의 " / " 조각: "전투 종료 시 …15 이상이면," + "[맥동] 횟수를 모두 소모하고 다음 턴에 [폭주] 3 얻음" 을 잇는다."""
    out = []
    for x in parts:
        if out and cond_only(out[-1], x):
            out[-1] = out[-1].rstrip() + " " + x.strip()
        else:
            out.append(x)
    return out


BARE_USE = re.compile(r"(?:^|(?<=[\s,]))(?:최대\s*)?(\d+)\s*(?:까지\s*)?(?:을|를)?\s*소모(?=하여|하고|함|하면|,)")


def bare_use(line, hdr=None):
    """괄호 없는 "6 소모하여"·"최대 20까지 소모하여": 자원은 같은 줄 앞쪽(없으면 머리 줄)의 마지막 [괄호] (횟수 여부도 그 자리에서)."""
    if CONSUME_RE.search(line) or CONSUME_ALL_RE.search(line):
        return line
    m = BARE_USE.search(line)
    if not m or re.search(r"(?:정신력|체력)(?:을|를|이)?\s*$", line[:m.start()]):
        return line   # "정신력 6 소모하여": 자원 이름 없는 소모가 아니다 (SP_RE 몫, 2026-12-11 Gemini 대조 10514)
    for t in (line[:m.start()], hdr or ""):
        bs = list(re.finditer(NEST_BR + r"(\s*횟수)?", t))
        if bs:
            b = bs[-1]
            return line[:m.start()] + b.group(0).strip() + " " + line[m.start():]
    return line


def any_blocks(lines):
    """스킬의 "아래 조건 중 하나라도 만족 시, 코인 위력 +1" + 뒤따르는 "- … 경우" 줄들 -> "A ‖ B ‖ C, 코인 위력 +1" 한 줄
    (‖ 는 조건 해석기의 '갈래 중 하나라도'. "모두"면 쉼표로 이어 모두 채워야)."""
    out, skip = [], set()
    for i, (c, l, k) in enumerate(lines):
        if i in skip:
            continue
        m = ANY_HDR.search(l)
        if m and not l.lstrip().startswith("-") and CD.MOD_AT.search(l[m.end():]):
            brs, j = [], i + 1
            while j < len(lines) and lines[j][0] == c and lines[j][1].lstrip().startswith("-") and not CD.MOD_AT.search(lines[j][1]):
                brs.append(lines[j][1].lstrip().lstrip("-").strip().rstrip("."))
                j += 1
            if brs:
                skip |= set(range(i + 1, j))
                sep = " ‖ " if m.group(1) in (None, "하나라도", "하나") and len(brs) > 1 and m.group(1) else ", "
                l = l[:m.start()] + sep.join(brs) + ", " + l[m.end():]
        out.append((c, l, k))
    return out


def join_broken(parts):
    """문장 중간에서 끊긴 줄 ("… [보존] 횟수를" / "10 소모할 때마다 …")을 잇는다.
    '증가'·'추가'의 '가'는 조사가 아니라 끝난 문장이다 ("공격 종료 시 충전 횟수 1 증가" 다음 줄을 붙이면 아군 줄로 통째로 빠졌다, 2026-12-11 Gemini 대조)."""
    out = []
    for x in parts:
        if out and re.search(r"(?:을|를|이|(?<![증추])가|의)\s*$", out[-1]) and x.strip() and not x.lstrip().startswith(("-", "·")):
            out[-1] = out[-1].rstrip() + " " + x.strip()
        else:
            out.append(x)
    return out


def bare_kw(line):
    """괄호 없이 쓴 기본 키워드 이름("진동 횟수 3 감소", "충전 횟수를 전부 소모")을 괄호로 감싸 이벤트 정규식이 읽게 한다.
    괄호 이름 안쪽("[진동 - 분배]")과 "진동 폭발"·"호흡법" 같은 합성어는 그대로 둔다."""
    parts = re.split(f"({NEST_BR})", line)
    return "".join(x if i % 2 else BARE_KW.sub(r"[\1]", x) for i, x in enumerate(parts))


_BARE_ST = {}


def bare_st(line, defs):
    """괄호 없이 쓴 상태 이름(기본 7종 밖, 정의문에 있는 이름)이 수치와 함께 나오면 괄호로 감싼다:
    "다음 턴에 신속 2를 얻음", "속박 2,  타격 위력 증가 1을 얻음", "광신 1, 공격 위력 증가 1, 보호 3을 얻음".
    2023년 인격 패시브가 이 꼴이라 이벤트 정규식이 못 읽고 통째로 빠졌다 (스킬 줄은 데이터 부여가 맡음, 2026-12-11 Gemini 대조).
    이름 바로 뒤에 수치가 오는 것만 ("보호막"·"신속히" 같은 합성어, 괄호 안 이름은 그대로)."""
    rx = _BARE_ST.get(id(defs))
    if rx is None:
        names = sorted((n for n in defs if len(n) >= 2 and key(n) not in KW_V and not re.search(r"[\[\]()/{}]", n)), key=len, reverse=True)
        rx = _BARE_ST[id(defs)] = re.compile(r"(?<![\[\w])(" + "|".join(re.escape(n) for n in names) + r")(?![\]\w])(?=\s*\d)") if names else False
    if not rx:
        return line
    parts = re.split(f"({NEST_BR})", line)
    return "".join(x if i % 2 else rx.sub(r"[\1]", x) for i, x in enumerate(parts))


SET_RE = re.compile(r"(자신의\s*|대상의\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:가|이|를|을)?\s*(\d+)\s*(?:으로|로)\s*(증가|초기화|변경)")
HALVE_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:을|를)?\s*절반\s*(?:감소|소모)")
USED_AMT = re.compile(r"(?:(?:소모|감소)한\s*(?:값|양|수치)?|그 수치)\s*만큼")


PER_GAIN = re.compile(r"((?:자신|대상)의\s*|소모한\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수|위력)?\s*(\d+)\s*(?:당|마다),?\s*(다음 턴에\s*)?((?:자신|대상)(?:에게|의)\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:을|를)?\s*"
                      r"(\d+)\s*(?:을|를)?\s*(?:추가로\s*)?(얻음|얻고|얻|획득|부여|증가)")
OR_PER_GAIN = re.compile(r"((?:자신|대상)의\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수\s*)?(\d+)\s*또는\s*((?:자신|대상)의\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수\s*)?(\d+)\s*(?:당|마다),?\s*"
                         r"((?:자신|대상)(?:에게|의)\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수\s*)?(?:을|를)?\s*(\d+)\s*(?:을|를)?\s*(?:추가로\s*)?(얻음|얻고|얻|획득|부여|증가)")
BARE_AMT = re.compile(r"(?<![)\w])((?:자신|대상|메인 공격 대상)의\s*|소모한\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*만큼\s*((?:자신|대상)(?:에게|의)\s*)?\[")


EXTRA_N = re.compile(r"(?:이 코인의?\s*최종\s*)?피해량의\s*(\d+)\s*%\s*만큼\s*(?:모든 (?:공격 )?대상에게\s*)?(?:[가-힣]{1,3}\s*){0,2}피해(?![량가-힣])")
EXTRA_X = re.compile(r"(?:이 코인의?\s*최종\s*)?피해량의\s*\(([^()]{1,60})\)\s*%\s*만큼\s*(?:모든 (?:공격 )?대상에게\s*)?(?:[가-힣]{1,3}\s*){0,2}피해(?![량가-힣])")


def extra_hit(line):
    """"이 코인 최종 피해량의 25%만큼 관통 피해" (추가 피해) -> "피해량 +25%", 계산식이면 "(식)%만큼 피해량이 증가"."""
    line = EXTRA_N.sub(r"피해량 +\1%", line)
    return EXTRA_X.sub(r"(\1)%만큼 피해량이 증가", line)


def amount_refs(line):
    """양이 계산식인 부여·획득을 계산식 이벤트(EXPR_RE)가 읽는 "(식)만큼 [Y] …" 꼴로 바꾼다.
    "소모한 값만큼 [Y]" -> "(소모한 [X] 횟수)만큼 [Y]", "[X] 2 당 [Y] 1 얻음" -> "([X]//2*1)만큼 [Y] 얻음", "[X]만큼 [Y] 부여" -> "([X])만큼 [Y] 부여"."""
    # 어순이 뒤집힌 계산식 획득 (2026-12-07): "[신속]을 (식)만큼 얻음", "[충전] 횟수 (식)만큼 증가", "공격 위력 증가를 (식)만큼 얻음" -> "(식)만큼 [X] 얻음"
    line = re.sub(r"(자신의\s*)?\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수\s*)?(?:을|를)?\s*(\([^()]+\))\s*만큼\s*(얻음|얻고|증가|부여)",
                  lambda m: f"{m.group(4)}만큼 {m.group(1) or ('자신의 ' if m.group(5) == '증가' and m.group(3) and key(m.group(2)) in ('Charge', 'Breath') else '')}"
                            f"[{m.group(2)}] {m.group(3) or ''}{m.group(5)}", line)
    line = re.sub(r"(공격 위력 증가|수비 위력 증가|공격 레벨 증가|방어 레벨 증가|신속|보호|인내)\s*(?:을|를)\s*(\([^()]+\))\s*만큼\s*(얻음|얻고)", r"\2만큼 [\1] \3", line)
    # "[X] 횟수를 5씩 소모하여, 코인 위력 +1 (최대 4)" -> "[X] 횟수를 최대 20까지 소모하여, 소모한 [X] 횟수 5당 코인 위력 +1 (최대 4)"
    line = re.sub(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:을|를)?\s*(\d+)\s*씩\s*소모하여,?\s*(.*?\(최대\s*(\d+)\))",
                  lambda m: f"[{m.group(1)}] {m.group(2) or ''}{'를' if m.group(2) else '을'} 최대 {int(m.group(3)) * int(m.group(5))}까지 소모하여, "
                            f"소모한 [{m.group(1)}]{' 횟수' if m.group(2) else ''} {m.group(3)}당 {m.group(4)}", line)
    # "[가속탄] 소모한 수치 1당," / "[X]을 소모할 때마다, 소모한 수치 2당," -> "소모한 [X] 1당,"
    line = re.sub(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:을|를)?\s*소모한\s*(?:수치|값|양)\s*(\d+)\s*당", r"소모한 [\1] \2당", line)
    # "[딜리버리 캐리어] 5 또는 대상의 [파열] 5당 [방어 레벨 감소] 1 부여" -> "([딜리버리 캐리어]//5*1 또는 대상의 [파열]//5*1)만큼 …" (둘 중 큰 값,
    # 전에는 뒤 항만 읽음. 2026-12-11 Gemini 대조 로쟈)
    line = OR_PER_GAIN.sub(lambda m: f"({m.group(1) or ''}[{m.group(2)}]{' 횟수' if m.group(3) else ''}//{m.group(4)}*{m.group(12)} 또는 "
                                     f"{m.group(5) or ''}[{m.group(6)}]{' 횟수' if m.group(7) else ''}//{m.group(8)}*{m.group(12)})만큼 "
                                     f"{m.group(9) or ''}[{m.group(10)}]{' 횟수' if m.group(11) else ''} {'얻음' if m.group(13).startswith('얻') or m.group(13) == '획득' else m.group(13)}", line)
    if not CONVERT_RE.search(line):
        line = PER_GAIN.sub(lambda m: f"{m.group(5) or ''}({m.group(1) or ''}[{m.group(2)}]{' 횟수' if m.group(3) == '횟수' else ''}//{m.group(4)}*{m.group(9)})만큼 "
                                      f"{m.group(6) or ''}[{m.group(7)}]{' 횟수' if m.group(8) else ''} {'얻음' if m.group(10).startswith('얻') or m.group(10) == '획득' else m.group(10)}", line)
    line = re.sub(r"(?<!\()(?:대상과의\s*)?속도\s*차이\s*만큼", "(대상과의 속도 차이)만큼", line)
    line = re.sub(r"(?<!\()((?:[가-힣]+\s*)?(?:완전\s*)?공명\s*(?:의\s*)?수)\s*만큼", r"(\1)만큼", line)   # "색욕 공명 수만큼 [맥동] 횟수 증가"
    line = re.sub(r"(?<![(\w])((?:진행한\s*)?합\s*(?:진행\s*)?횟수)\s*만큼", r"(\1)만큼", line)   # "[합 승리시] 합 횟수만큼 [호흡]을 얻음 (최대 10)" (11106 S3, 2026-12-11)
    # "(대상의 [파열] / 5) + 2 만큼" -> "(대상의 [파열] / 5 + 2)만큼" (괄호 밖 덧셈·뺄셈)
    line = re.sub(r"\(([^()]{1,40})\)((?:\s*[+\-]\s*\d+)+)\s*만큼", lambda m: f"({m.group(1)}{m.group(2)})만큼", line)
    # "[지키는 검] 수치만큼 [침잠] 부여 (최대 5)", "자신의 [충전] 위력만큼 [방어 레벨 증가] 얻음": [X] 수치·위력 = [X] (2026-12-11 Gemini 대조, 로쟈)
    line = re.sub(r"(\[(?:[^\[\]]|\[[^\[\]]*\])+\])\s*(?:수치|위력)\s*만큼(?=\s*(?:(?:자신|대상)(?:에게|의)\s*)?\[)", r"\1만큼", line)
    line = BARE_AMT.sub(lambda m: m.group(0) if re.search(r"부여(?:하|되)는\s*$", line[:m.start()]) else
                        f"({m.group(1) or ''}[{m.group(2)}]{' 횟수' if m.group(3) else ''})만큼 {m.group(4) or ''}[", line)
    if not USED_AMT.search(line):
        return line
    m = HALVE_RE.search(line) or CONSUME_ALL_RE.search(line) or CONSUME_RE.search(line)
    if not m:
        return line
    return USED_AMT.sub(f"(소모한 [{m.group(1)}]{' 횟수' if m.group(2) else ''})만큼", line)


ALT_COST_RE = re.compile(r"^\s*-.*(?:없으면|아니면|미만이면),.*(?:소모|감소)\s*(?:후|하고|하여)\s*(?:위 효과(?:를|가)?\s*)?발동")
# 수비 스킬에만 붙는 효과 (수비 스킬은 모형 밖): "합 가능 수비 스킬과 합 진행 시 합 위력 +3", "수비 스킬 합 위력 +1", "수비 스킬을 장착한 스킬 슬롯 공격 시",
# "이번 턴에 수비스킬을 사용한 적에게 입히는 피해량 +10%" (표준 보스는 수비 스킬을 쓰지 않는다). score.py psv_parse 도 같은 식 (2026-12-07)
DEF_ONLY = re.compile(r"수비\s*스킬(?:을 장착한 (?:스킬 )?슬롯|과 합|\s*합 위력|\s*코인 위력|의 (?:코인 |합 )?위력|을 사용한 적)")
# 머리 줄이 다른 인격에게 주는 효과: "홍원 군주 홍루가 [흑수환염[黑獣丸染]]으로 아래 효과 얻음", "거미집의 검 료슈 인격이 아래 효과 얻음".
# 아래 '-' 줄은 그 인격의 효과라 자기 것으로 읽지 않는다 (score.py psv_parse 도 같은 식, 2026-12-07)
# "[연] : 새벽 사무소 대표 그레고르" 머리 줄 (스킬·코인 설명): 아래 "- …" 줄은 그 인격이 전장에서 행동 가능할 때만 ([연] 정의).
# 시뮬은 인격 혼자라 편성 상대가 없다고 보고 뺀다 (2026-12-11, 11116). "…의 스킬과 공명 시" 꼴(쐐기 해결사 짝 인격)은 따로 둔다
COMBO_HDR = re.compile(r"^\s*\[연\]\s*[:：]\s*(?!.*스킬과 공명)(.+?)\s*$")
COMBO_SCRIPT = re.compile(r"^Combo\w*?_(\d{5})$")   # 데이터 쪽 같은 효과 ("ComboGiveBuff1111603_11216": 11216 이 있어야)
OTHER_HDR = re.compile(r"(\S+?)(?:이|가)\s*(?:\[(?:[^\[\]]|\[[^\[\]]*\])+\]\s*으로\s*)?(?:아래|다음)\s*효과\s*(?:를\s*)?(?:전부\s*)?(?:얻|획득)")


def other_hdr(h):
    m = OTHER_HDR.search(h or "")
    return bool(m) and m.group(1) not in ("자신", "자신에게")


SWAP_SLOT_HDR = re.compile(r"사용하는 기본 공격 스킬에 따라\s*아래 효과")   # 패시브가 바꿔 쓰는 스킬의 슬롯별 효과 머리 줄 (10213 섬궁)
TAG_LEAD_RE = re.compile(r"\s*-?\s*\[[^\[\]\-]*(?:시|전|후|패배|승리)\]")   # 줄 머리의 시점 꼬리표 ("[적중시]", "[사용전]", "[합 승리]")
EXCESS_USE_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(횟수)?\s*(?:을|를)?\s*(\d+)\s*(?:을|를)?\s*초과하는\s*만큼\s*소모")



SELF_ALLY_RE = re.compile(r"자신과\s*자신을 제외한\s.{0,60}?아군(?:\s*\[[^\[\]]+\])?(?:\s*인격)?\s*\d+\s*명의\s*(?=\[)")


def self_ally(line):
    """"자신과 자신을 제외한 … 아군 인격 1명의 [충전] 횟수 4 증가" -> "자신의 [충전] 횟수 4 증가" (자기 몫만 장부에 넣는다)."""
    return SELF_ALLY_RE.sub("자신의 ", line)


def shield_norm(line):
    """보호막을 자원 [보호막] 으로 (조건 해석 4차): "호흡 횟수 1 마다 보호막을 2 얻음 (최대 20)" -> "[호흡] 횟수 1 당 [보호막] 2 얻음 (최대 20)",
    "자신의 보호막이 15 이상이면" -> "자신의 [보호막]이 15 이상이면", "(보호막 수치 x 2)%" -> "([보호막] x 2)%". 보호막은 턴 종료에 사라진다 (one_turn)."""
    if "보호막" not in line or "[보호막]" in line:
        return line
    line = re.sub(r"\[?(호흡|충전|진동|화상|출혈|파열|침잠)\]?\s*(횟수|위력)?\s*(\d+)\s*마다\s*보호막(?:을|를)?\s*(\d+)\s*(얻|획득)",
                  lambda m: f"[{m.group(1)}] {m.group(2) or ''} {m.group(3)} 당 [보호막] {m.group(4)} {m.group(5)}", line)
    line = re.sub(r"보호막\s*수치", "[보호막]", line)
    line = re.sub(r"(?<!\[)보호막(?=\s*(?:을|를|이|가)?\s*(?:\d|얻|획득|있))", "[보호막]", line)
    line = re.sub(r"만큼\s*보호막", "만큼 [보호막]", line)
    return line
ALL_LIST_RE = re.compile(r"(?:" + NEST_BR + r"\s*(?:과|와|,|및)\s*)+" + NEST_BR + r"\s*(횟수\s*)?(?:을|를)?\s*(?:전부|모두)\s*소모")


CHOICE_NORM = re.compile(r"(\[(?:[^\[\]]|\[[^\[\]]*\])+\]\s*(?:횟수\s*)?\d+)\s*또는\s*(\[(?:[^\[\]]|\[[^\[\]]*\])+\]\s*(?:횟수\s*)?\d+\s*(?:을|를)?\s*(부여|얻음|증가))")


def choice_norm(line):
    """'[화상] 1 또는 [진동] 1 부여' -> '[화상] 1 부여 또는 [진동] 1 부여': 동사가 뒤에만 있어 앞 이름을 못 읽었다.
    둘 중 하나라는 확률은 mark_prob 가 각 절반으로 (2026-12-11)."""
    return CHOICE_NORM.sub(lambda m: f"{m.group(1)} {m.group(3)} 또는 {m.group(2)}", line)


def expand_list(line):
    """'[A] 2, [B] 2 부여' 처럼 동사 하나에 묶인 목록을 '[A] 2 부여, [B] 2 부여' 로 풀어 각각 읽히게 한다.
    '[A]과 [B]를 전부 소모' 도 '[A] 전부 소모, [B] 전부 소모' 로."""
    ma = ALL_LIST_RE.search(line)
    if ma:
        line = line[:ma.start()] + ", ".join(f"{n} {ma.group(1) or ''}전부 소모" for n in re.findall(NEST_BR, ma.group(0))) + line[ma.end():]
    m = LIST_RE.search(line)
    if not m:
        return line
    items = re.findall(r"\[[^\]]+\]\s*\d+", m.group(1))
    return line[:m.start()] + ", ".join(f"{it} {m.group(2)}" for it in items) + line[m.end():]


def expand_tiers(line):
    """'N1/N2 이상이면, X +a/+b' 를 'N1 이상이면, X +a' 와 'N2 이상이면, X +(b-a)' 두 줄로 (단계마다 더해지는 몫)."""
    m = TIER_RE.search(line)
    if not m:
        return [line]
    th = [int(x) for x in re.findall(r"\d+", m.group(1))]
    rest = line[m.end():]
    mv = TIER_VAL_RE.search(rest)
    vals = [int(x) for x in re.findall(r"\d+", mv.group(0))] if mv else []
    if len(vals) != len(th):
        return [line]
    out, prev = [], 0
    for t, v in zip(th, vals):
        out.append(f"{line[:m.start()]}{t} {m.group(2)}{rest[:mv.start()]}+{v - prev}{mv.group(3)}{rest[mv.end():]}")
        prev = v
    return out


def eval_cond(text, me, tg):
    """문장 앞부분 조건을 판정. (참 비율 0~1, 해석했는지)"""
    m = COND_RE.search(text)
    if not m:
        return None
    who, res, cnt, n, kind = m.groups()
    u = tg if who != "자신" else me
    have = u.get(key(res), bool(cnt))
    n = int(n) if n else 1
    if kind in ("미만",):
        return 1.0 if have < n else 0.0
    if kind in ("당", "마다"):
        return None   # 당 계열은 값 계산에서 처리
    return 1.0 if have >= n else 0.0


# 수치 앞(조건 자리)에 "…면 / …다면 / 경우 / 이상 / 수록" 이 있으면 조건부다 ("받지 않았으면", "새겨졌으면", "소모하였다면", "흐트러진 상태면").
# 읽지 못한 조건이 무조건으로 새지 않게 절반으로 돌린다. "앞면이 나오면" 은 req=head 가 맡는다.
# "([탐구한 지식] - 1)만큼 합 위력이 증가 (최대 2)", "자신의 [사완]만큼 합 위력이 증가": 계산식 위력 (5차. 전에는 parse_mods 가 0 이라 말없이 빠졌다)
XPOW = re.compile(r"(\([^()]{1,80}\)|(?:자신의\s*|대상의\s*)?\[(?:[^\[\]]|\[[^\[\]]*\])+\](?:\s*(?:위력|횟수))?)\s*만큼\s*(?:이 스킬의\s*)?"
                  r"(합|코인|최종|기본)\s*위력(?:이|을)?\s*증가(?:\s*\(최대\s*(\d+)[^)]*\))?")
XDMG_A = re.compile(r"\(([^()]{1,80})\)\s*%\s*만큼\s*(?:가하는\s*)?(?:추가로\s*)?피해량이?\s*(?:추가로\s*)?증가(?:함)?(?:\s*\(최대\s*(\d+)\s*%[^)]*\))?")
# "크리티컬 피해량 +70%", "[호흡] 위력당, 크리티컬 피해량 +5% (최대 50%)", "크리티컬 피해량 +(자신의 [호흡] + 대상의 [화상])% (최대 50%)":
# 크리티컬 적중 때 정적 배율의 치명타 몫(0.2)에 더한다 (2026-12-07 전에는 버렸다)
CRIT_N = re.compile(r"크리티컬 피해량\s*\+\s*(\d+(?:\.\d+)?)\s*%")
CRIT_X = re.compile(r"크리티컬 피해량\s*\+\s*\(([^()]{1,80})\)\s*%(?:\s*\(최대\s*(\d+)\s*%[^)]*\))?")


def crit_rule(line, coin, req, P, hdr, sid=None):
    """크리티컬 피해량 줄을 규칙으로 ('crit': 크리티컬 적중에만, mod dmg = 더하는 비율). 없으면 None."""
    if "받는" in line:
        return None
    mx_ = CRIT_X.search(line)
    mn_ = None if mx_ else CRIT_N.search(line)
    if not (mx_ or mn_):
        return None
    r = {"coin": coin, "line": line, "req": req, "val": 0.0, "pre": False, "crit": True, "sid": sid,
         "mod": {"coin": 0.0, "final": 0.0, "base": 0.0, "clash": 0.0, "dmg": 0.0}}
    pre_ = line[:(mx_ or mn_).start()]
    if mx_:
        cap_ = int(mx_.group(2)) if mx_.group(2) else None
        r["mod"]["dmg"] = cap_ / 100 if cap_ else 1.0
        xs_ = P.parse(pre_, hdr) if (COND_HEAD.search(pre_) or hdr) else None
        if P.expr_value(mx_.group(1), Unit({}), Unit({}), {}) is None or (COND_HEAD.search(pre_) and not (xs_ and xs_["gates"])):
            r["half"] = True
        else:
            r.update({"xdmg": mx_.group(1), "xcap": cap_, "P": P})
            if xs_ and xs_["gates"]:
                r["xspec"] = xs_
        return r
    cm_ = re.search(r"최대\s*(\d+(?:\.\d+)?)\s*%", line[mn_.end():])
    r["mod"]["dmg"] = float(cm_.group(1) if cm_ and "당" in line[:mn_.start()] else mn_.group(1)) / 100
    sp_ = P.parse(line[:mn_.end()], hdr) if (pre_.strip(" ,") or hdr) else None
    if sp_ and (sp_["gates"] or sp_["per"]):
        r["spec"] = sp_
    elif sp_ is False or pre_cond(pre_) or (hdr and pre_cond(hdr)) or re.search(r"\d\s*당|(?<!해)당\s*,", pre_):
        r["half"] = True
    return r


XDMG_C = re.compile(r"피해량이\s*\(([^()]{1,80})\)\s*%\s*만큼\s*(?:추가로\s*)?증가(?:함)?(?:\s*\(최대\s*(\d+)\s*%[^)]*\))?")   # 어순만 다른 꼴 (2026-12-07)
XDMG_B = re.compile(r"(?<!크리티컬 )피해량\s*\+\s*\(([^()]{1,80})\)\s*%(?:\s*\(최대\s*(\d+)\s*%[^)]*\))?")
# "당" 은 "N당" 비례이지 "해당 스킬의" 가 아니다 (2026-12-11 Gemini 대조: '합 승리 시 해당 스킬의 피해량 +10%' 같은 조건 없는 줄이 절반 처리됨)
COND_HEAD = re.compile(r"(?<![앞뒷])면(?=\s|,|$)|다면|경우|(?<!해)당(?=[\s,])|미만|이하|초과|이상|수록")


def death_branch(line):
    """보스 한 명과 싸우는 시뮬에서 대상은 죽지 않는다: "메인 타겟이 사망하지 않았으면," 은 늘 참이라 지우고,
    "… 1 얻음. 메인 타겟 사망 시, 대신 2 얻음" 처럼 처치·사망 때의 '대신' 갈래는 잘라 낸다."""
    if not re.search(r"사망|처치", line):
        return line
    line = re.sub(r"(?:메인\s*)?(?:타겟|대상|적)(?:이|가)\s*사망하지 않았(?:으면|다면),?\s*", "", line)
    line = re.sub(r"(?:메인\s*)?(?:타겟|대상|적)(?:이|가)\s*사망했거나\s*", "", line)   # "대상이 사망했거나 대상의 [현혹]이 3이면": 사망 갈래는 늘 거짓
    m = re.search(r"[.,]?\s*[^.,]*(?:사망|처치)[^.,]*,?\s*대신\b.*$", line)
    if m and line[:m.start()].strip():
        line = line[:m.start()]
    return line


def ev_trig_strip(prefix):
    """패시브 앞 구절에서 '조건'이 아니라 발동 때인 말을 뺀다 ("흐트러짐 상태가 되면", "체력이 0이 되는 피해를 받았을 때",
    "적이 [침잠] 피해를 받으면", "스킬 종료 시 해당 스킬로 체력 또는 보호막 피해를 입혔으면"): 그때 발동하는 효과라 조건으로 절반 치지 않는다.
    '해당'의 '당'도 조건 낱말이 아니다."""
    for rx_, _ in ALWAYS_PH:
        prefix = rx_.sub("", prefix)
    prefix = re.sub(r"(?:체력|보호막)?\s*(?:또는\s*(?:체력|보호막)\s*)?피해를 입혔(?:으면|다면)", "", prefix)
    return prefix.replace("해당", "")


def pre_cond(prefix):
    """이벤트 앞 구절에 조건 낱말이 있는가 ("[X]가 3 이상이면 [Y] 1 얻음"): 조건을 못 읽었을 때 절반으로 돌릴지 판정."""
    l_ = re.sub(r"(?:앞|뒷)면이 나오면|(?:앞|뒷)면\s*(?:이면|일 때)", "", CD.TAG_RE.sub("", prefix.lstrip().lstrip("-")))
    return bool(COND_HEAD.search(l_))


def cond_head(line):
    l_ = re.sub(r"(?:앞|뒷)면이 나오면", "", CD.TAG_RE.sub("", line.lstrip().lstrip("-")))
    mm = CD.MOD_AT.search(l_)
    return bool(COND_HEAD.search(l_[:mm.start()] if mm else l_))


def text_ident(ident):
    """메커니즘 스크립트가 공통 규칙이 읽는 문장으로 고쳐 쓴 설명문 (원문 꼴이 그 인격 하나뿐일 때). 한 번만 고친다."""
    M0 = MX.get(ident.get("id"))
    if ident.get("_text") or not (M0 and getattr(M0, "TEXT", None)):
        return ident
    ident = copy.deepcopy(ident)
    ident = M0.TEXT(ident) or ident   # 사본을 제자리에서 고치거나 고친 사본을 돌려준다
    ident["_text"] = True
    return ident


JF_RULE_KEYS = {"coin", "mod", "line", "req", "val", "pre", "sid", "spec", "gate", "half", "slots", "psv_x", "_jraw", "cap", "_nocond"}
JF_EV_KEYS = {"ph", "coin", "op", "who", "res", "n", "cnt", "req", "line", "spec", "lim", "half", "once", "_jraw"}


def _jf_tag(lst, start, tag):
    for x in lst[start:]:
        x.setdefault("_jraw", tag)


def json_override(jx, rules, events, defs, buffs=None, passive=False):
    """효과 JSON 층 (pipeline/jsonfx.py, 시험): 원문 줄 하나에서 엔진이 만든 부여·획득 이벤트와 위력·피해 규칙을,
    그 줄의 JSON 효과가 모두 바로 쓸 수 있고 엔진과 같은 종류(이벤트/규칙)를 만들 때 JSON 것으로 바꾼다.
    - JSON 에서: 누구에게·무엇을·얼마나(위력/횟수), 위력·피해량 수치, 'N당 +X (최대 M)' 의 N·X·M·무엇을 세는지.
    - 엔진 것 그대로: 시점·발동 조건(ph, req, lim, once)과 '다음 턴'. 조건은 엔진이 읽었으면 엔진 것, 못 읽었으면(없음·절반) JSON 이 구조로 적은 것.
    돌려주는 값: (지운 규칙 val, 그중 절반 val, 새 규칙 val, 새 규칙 절반 val) — 스킬의 조건 해석 비율 장부용."""
    old_v = old_h = new_v = new_h = 0.0
    seen = []
    for x in events + rules:
        if x.get("_jraw") is not None and x["_jraw"] not in seen:
            seen.append(x["_jraw"])
    okname = lambda n_: n_ in defs or key(n_) in KW_V or n_.startswith("@")
    for tag in seen:
        wkey, raw = tag
        recs = (jx.get(wkey) or {}).get(JF.norm(raw))
        if recs and len({r.get("tr") for r in recs}) > 1:   # 같은 문장이 다른 시점으로 두 번 ("[적중시] [X] 1 부여" / "[크리티컬 적중 시] [X] 1 부여")
            recs = [r for r in recs if r.get("tr") == JF.tag_of(raw)]
        if not recs:
            JF.stat("JSON 에 같은 줄 없음")
            JF.MISS.append((wkey, raw, sorted(jx.get(wkey) or {})))
            continue
        bad = next((r["bad"] for r in recs if r.get("bad")), None)
        if bad:
            JF.stat("JSON 못 씀: " + bad.split(":")[0])
            continue
        evs = [e for e in events if e.get("_jraw") == tag]
        rs = [r for r in rules if r.get("_jraw") == tag]
        if any(e["op"] not in ("gain", "give") or set(e) - JF_EV_KEYS for e in evs) or any(set(r) - JF_RULE_KEYS for r in rs) or len(rs) > 1:
            JF.stat("엔진 특수 처리 (계산식·소모·전환·여러 규칙)")
            continue
        items = [it for r in recs for it in r["items"]]
        st = [it for it in items if it["k"] == "st"]
        md = [it for it in items if it["k"] == "mod"]
        if bool(st) != bool(evs) or bool(md) != bool(rs):
            JF.stat("엔진과 효과 종류가 다름 (부여/위력·피해)")
            continue
        if any(not okname(it["kw"]) for it in st) or any(not okname(s_["kw"]) for it in md if it.get("per") for s_ in it["per"]["src"]):
            JF.stat("JSON 상태 이름이 정의에 없음")
            continue
        jper = next((it["per"] for it in md if it.get("per")), None)
        eper = next(((x.get("spec") or {}).get("per") for x in rs if (x.get("spec") or {}).get("per")), None) \
            or next((x["gate"] for x in rs if x.get("gate") and x["gate"][4] in ("당", "마다")), None)
        if eper and not jper:
            JF.stat("엔진은 비례, JSON 은 고정")
            continue
        conds = [r.get("cond") for r in recs if r.get("cond")]
        jc = [c for c in conds if "raw" not in c and okname(c["kw"])]
        if len({json.dumps(c, sort_keys=True) for c in jc}) > 1:
            JF.stat("JSON 조건이 여럿")
            continue
        egates = [g for x in evs + rs for g in ((x.get("spec") or {}).get("gates") or ())] + [x["gate"] for x in rs if x.get("gate") and x["gate"][4] not in ("당", "마다")]
        if any(x.get("_nocond") for x in rs):
            jc = []   # 엔진이 일부러 뗀 조건 ("[새단장]이 없으면 체력을 소모하고 발동": 조건을 채우거나 비용을 내서 늘 발동)
            conds = []
        ehalf = any(x.get("half") for x in evs + rs)
        if jc and egates:
            JF.stat("조건: 엔진이 이미 읽음 (엔진 것)")
            jc = []   # JSON 조건은 엔진이 못 읽은 줄(조건 없음·절반)만 채운다 ("[화상]과 [화상] 횟수가 6 이상" 을 JSON 은 횟수 하나로 적음)
        if conds and not jc and not egates:
            JF.stat("조건을 둘 다 구조로 못 읽음")
            continue
        gates = [([(jc[0]["who"], key(jc[0]["kw"]), jc[0]["cnt"])], "sum", jc[0]["op"], jc[0]["n"], 0.0)] if jc else None
        per = ([(s_["who"], key(s_["kw"]), s_["cnt"]) for s_ in jper["src"]], "sum", "per", jper["n"], 0.0) if jper else None

        def cond_to(x, src):
            """조건: 엔진이 읽은 조건(spec 의 gates, 옛 gate)은 그대로, 못 읽었으면 JSON 조건. '당' 은 JSON 것."""
            sp_ = src.get("spec") or {}
            g_ = sp_.get("gates") or ([] if gates is None else gates)
            g_old = src.get("gate") if src.get("gate") and src["gate"][4] not in ("당", "마다") else None
            for k_ in ("spec", "gate", "half"):
                x.pop(k_, None)
            if g_old and not per:
                x["gate"] = g_old
            elif g_old:
                g_ = [([(g_old[0], g_old[1], g_old[2])], "sum", "lt" if g_old[4] == "미만" else "ge", float(g_old[3]), 0.0)]
            if g_ or per:
                x["spec"] = {"gates": list(g_), "per": per}
            elif ehalf and gates is None and not x.get("gate"):
                x["half"] = True   # 엔진도 JSON 도 조건을 구조로 못 읽은 줄: 엔진처럼 절반
            return x
        new_e = []
        for it in st:
            res_ = key(it["kw"])
            coin_ = evs[0]["coin"]
            if buffs is not None and res_ in KW_V:
                w_ = "skill" if coin_ is None else f"coin{coin_ + 1}"
                if any(b["keyword"] == res_ and (b["count"] if it["cnt"] else b["potency"]) for b in buffs if b["when"] == w_ or coin_ is None):
                    continue   # 엔진과 같게: 기본 키워드 부여는 데이터(buffs) 몫
            e_ = {k_: v_ for k_, v_ in evs[0].items() if k_ in ("ph", "coin", "req", "line", "lim", "once", "_jraw")}
            e_.update({"op": it["op"], "who": it["who"], "res": res_, "n": it["n"], "cnt": it["cnt"], "json": True})
            new_e.append(cond_to(e_, evs[0]))
        new_r = []
        if md:
            r0 = rs[0]
            mod_ = {"coin": 0.0, "final": 0.0, "base": 0.0, "clash": 0.0, "dmg": 0.0}
            for it in md:
                mod_[it["mod"]] += it["v"]
            r_ = {k_: v_ for k_, v_ in r0.items() if k_ in ("coin", "line", "req", "pre", "sid", "slots", "psv_x", "_jraw", "_nocond")}
            r_.update({"mod": mod_, "val": 0.0 if passive else mod_["coin"] + mod_["final"] + mod_["base"] + mod_["clash"] + mod_["dmg"] * 10, "json": True})
            sc_ = next((it for it in md if it.get("per")), None)
            if sc_:
                r_["jstep"], r_["jcapped"] = sc_["step"], sc_["capped"]
            new_r.append(cond_to(r_, r0))

        def sig(es_, rs_):
            def step_(r):
                if not ((r.get("spec") or {}).get("per") or (r.get("gate") and r["gate"][4] in ("당", "마다"))):
                    return None
                mx_ = r["mod"]["dmg"] * 100 if r["mod"]["dmg"] else max(r["mod"]["coin"], r["mod"]["final"], r["mod"]["base"], r["mod"]["clash"])
                pr_ = (r.get("spec") or {}).get("per")
                return (round(r["jstep"] if "jstep" in r else per_step(r["line"], r["mod"], mx_), 3),
                        r["jcapped"] if "jcapped" in r else "최대" in r["line"],
                        json.dumps(pr_ if pr_ else [[[r["gate"][0], r["gate"][1], r["gate"][2]]], "sum", "per", float(r["gate"][3]), 0.0]))
            return (sorted((e["who"], e["res"], e["n"], bool(e.get("cnt"))) for e in es_),
                    [(tuple(sorted((k_, round(v_, 4)) for k_, v_ in r["mod"].items() if v_)), step_(r)) for r in rs_],
                    sorted(json.dumps((x.get("spec") or {}).get("gates") or (x.get("gate") if x.get("gate") and x["gate"][4] not in ("당", "마다") else None)
                                      or ("half" if x.get("half") else None), default=str) for x in es_ + rs_))
        before, after = sig(evs, rs), sig(new_e, new_r)
        if before == after:
            JF.stat("JSON 로 바꿈 (엔진과 같음)")
        else:
            JF.stat("JSON 로 바꿈 (" + ("내용 다름" if before[:2] != after[:2] else "조건만 다름") + ")")
            JF.LOG.append({"where": list(wkey), "raw": raw, "before": before, "after": after})
        old_v += sum(r.get("val", 0.0) for r in rs)
        old_h += sum(r.get("val", 0.0) for r in rs if r.get("half"))
        new_v += sum(r["val"] for r in new_r)
        new_h += sum(r["val"] for r in new_r if r.get("half"))
        for lst, olds, news in ((events, evs, new_e), (rules, rs, new_r)):
            if not olds:
                continue
            at = next(i for i, x in enumerate(lst) if x is olds[0])
            lst[:] = [x for x in lst[:at] if not any(x is o for o in olds)] + news + [x for x in lst[at:] if not any(x is o for o in olds)]
    return old_v, old_h, new_v, new_h


_CAPS = {}


def def_caps(defs):
    """정의문 사전의 자원 상한: 이름(key) -> 최댓값, 이름#횟수 -> 횟수 최댓값.
    정의문 "최댓값 : N" 이 먼저. "지령의 가호 최댓값: 3" 처럼 다른 자원 이름 바로 뒤의 최댓값은 그 자원의 것이라 건너뛴다.
    정의문에 없으면 그 정의문의 원본 버프 정적 maxStack (기본 상한 99 보다 작을 때, 7대 키워드·특수 충전 같은 위력·횟수 자원 제외. 2026-12-21 V5:
    전에는 [주살【독】] 정적 5 가 30 까지, [포박 [홍루]] 정적 3 이 7 까지 쌓였다)."""
    k_ = id(defs)
    if k_ in _CAPS and _CAPS[k_][0] is defs:
        return _CAPS[k_][1]
    caps, from_st = {}, set()
    names_ = set(defs)
    for name, d in defs.items():
        for m in CAP_DEF_RE.finditer(d):
            pre_ = d[:m.start()].rstrip().split()
            if any(" ".join(pre_[-j:]) in names_ and " ".join(pre_[-j:]) != name for j in range(1, min(4, len(pre_)) + 1)):
                continue
            caps[key(name)] = int(m.group(1) or m.group(2))
            break
        m = re.search(r"횟수\s*(?:를|을)?\s*(?:최댓값|최대값|최대)\s*[:：]?\s*(\d+)", d)
        if m:
            caps[key(name) + "#횟수"] = int(m.group(1))
    for name, d in defs.items():
        k = key(name)
        if k in caps or k in KW_V or k + "#횟수" in caps or re.search(r"(?:^|/)\s*-?\s*특수 충전\s*(?:/|$)", d):
            continue
        mx_ = buff_static(name, defs).get("maxStack")
        if isinstance(mx_, int) and 0 < mx_ < CAP_DEFAULT:
            caps[k] = mx_
            from_st.add(k)
    for name in list(caps):   # 단계 자원 ("[경혈] 10 이상이면 경혈 II 로 전환"): 상한은 마지막 단계의 것
        m = re.match(r"(.+?)\s+(II|III|IV)$", name)
        if m and m.group(1) in caps:
            caps[m.group(1)] = max(caps[m.group(1)], caps[name])
    _CAPS[k_] = (defs, caps, frozenset(from_st))
    return caps


def static_caps(defs):
    """def_caps 중 정의문이 아니라 정적 maxStack 에서 온 이름들."""
    def_caps(defs)
    return _CAPS[id(defs)][2]


def compile_identity(ident, defs):
    """설명문을 흐름 단계별 이벤트(자원 획득·소모)와 조건부 수치 규칙으로 바꾼다. defs 는 인격별 정의문 사전으로 바꿔 쓴다 (ident_defs)."""
    defs = ident_defs(ident, defs)
    ident = text_ident(ident)
    skills = {}
    caps = dict(def_caps(defs))
    M_c = MX.get(ident.get("id"))   # 메커니즘 스크립트가 맡은 자원은 스크립트의 장부 꼴을 따른다: 정적 maxStack 상한을 두지 않는다
    for r_ in (set(getattr(M_c, "OWNS", ())) | {x for v in getattr(M_c, "SOURCES", {}).values() for x in v}) if M_c else ():   # ([해금] 단계 1~3 = 정적 maxStack 1 표식)
        if key(r_) in static_caps(defs):
            caps.pop(key(r_), None)
    allsk = ident["skills"] + ident["extra_skills"]
    alltext = "\n".join([s["desc_kr"] + "\n" + "\n".join(x for c in s["coins"] for x in c["desc_kr"]) for s in allsk + ident["defense_skills"]]
                         + [p["desc_kr"] for p in ident["passives"]])
    used = {t for t in re.findall(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", alltext) if t in defs}
    # 공용 수치 (혈찬·작열지대·뷔페): 모두가 공유하고 전장에서 쌓이는 값. [정오]·[타오르는 노을] 처럼 공유하지만 쌓이지 않는 상태는 뺀다
    shared = {key(n) for n in used if "공유" in defs[n] and re.match(r"\s*-?\s*최댓값\s*:\s*999", defs[n])}
    dual = {key(n) for n in used if key(n) not in KW_V and (re.search(r"(?:^|/)\s*-?\s*특수 충전\s*(?:/|$)", defs[n]) or "횟수 최댓값" in defs[n])}
    deffx = def_effects(defs, used)
    # [보존]·[맥동] 처럼 "충전 위력 및 횟수를 증가, 감소시키는 효과를 동일하게 적용받음": 자기 [충전] 증감이 그 자원으로 간다
    calias = next((key(n) for n in sorted(used) if key(n) in dual and re.search(r"충전 위력 및 횟수를\s*증가,?\s*감소시키는 효과를 동일하게", defs[n])), None)
    # 특수 탄환 ([LCA 균열탄], [가속탄] …): "[재장전]" 은 최댓값까지 다시 채운다 (정의: 보유한 탄환을 모두 버리고 최대치만큼 다시 얻음)
    # 정적 maxStack 으로만 상한이 생긴 탄환([탄환 - 로직 아틀리에] '외부 효과로 얻을 수 없음')은 특수 탄환 가정(최댓값으로 시작·재장전)에 넣지 않는다
    ammo = {key(n): caps[key(n)] for n in used if "탄환" in defs[n] and key(n) in caps and key(n) not in KW_V and key(n) not in static_caps(defs)}
    byname = {}   # 같은 이름이면 공격 스킬을 (반격용 사본 'COUNTER' 보다)
    for s_ in allsk:
        for nm_ in dict.fromkeys([s_["name_kr"], re.sub(r"\s*\[[^\[\]]*\]$", "", s_["name_kr"] or "")]):   # '흑풍마각월참 [黑風馬脚月斬]' 은 '흑풍마각월참' 으로도 (5차)
            if nm_ and (nm_ not in byname or (s_.get("def_type") == "ATTACK" and byname[nm_].get("def_type") != "ATTACK")):
                byname[nm_] = s_
    # 조건 해석기 (pipeline/conds.py): 이 인격 설명문의 [자원] 이름을 괄호 없이 쓴 줄도 읽고, 대상에게 부여하는 자원은 주어가 없어도 대상 것으로 본다
    br_names = {n for n in re.findall(CD.BR, alltext)}
    # 주어 없는 "[호흡] 횟수 2 증가" 도 GIVE_RE 에 걸리지만 호흡·충전은 늘 자기 자원이다
    # 대상 자원: "[X] N 부여" 이거나 "대상의 [X] N 증가" (주어 없는 "[마탄] 1 증가"는 자기 자원)
    tg_res = {key(m.group(1)) for l in alltext.split("\n") for m in GIVE_RE.finditer(l)
              if "자신" not in l[:m.start()] and (m.group(0).endswith("부여") or re.search(r"(?:대상|적)(?:의|에게)\s*$", l[:m.start()]))} - {"Breath", "Charge"}
    tg_res |= {key(ID2NAME.get(b["keyword"], b["keyword"])) for s in allsk for b in s["buffs"] if b["side"] == "enemy"}
    P = CD.Parser(br_names, tg_res)
    jx = JF.for_identity(ident.get("id")) if JF.enabled() else None   # 효과 JSON 층 (시험, 기본은 꺼짐)
    for s in allsk:
        rules, events, unparsed, total, bspec = [], [], 0.0, 0.0, []
        steal = []   # 스킬 단위 흡혈 ("이 스킬에서 적중 시 … 피해량의 N%만큼 체력 회복"): 코인 적중마다
        lines = [(None, l, None) for l in s["desc_kr"].split("\n") if l.strip()]
        for ci, c in enumerate(s["coins"]):
            for y in c["desc_kr"]:
                lines += [(ci, x, k_) for k_, x in enumerate(y.split("\n")) if x.strip()]
        lines = join_cond(any_blocks([(c_, x3, k_) for c_, x, k_ in lines for x2 in expand_tiers(x) for x3 in split_alt(x2)]))
        transform = None
        header = {}
        weight = []
        prev_line = last_line = None
        hist = []   # 줄마다 (코인, 규칙 시작·끝, 이벤트 시작·끝, '대신' 정보): '대신' 갈래를 앞 줄 효과에 잇는다
        supp = []   # [(조건, {(자원, 'pot'|'cnt')})]: 조건이 맞는 사용에서 이 스킬의 그 부여를 막는다
        unb = []    # 설명문이 파괴 불가로 바꾸는 코인 (unb_of)
        combo_off = {}   # 코인(또는 스킬)별: 지금 "[연] : 다른 인격" 머리 줄 아래에 있는지
        jt_ = None   # 효과 JSON 층: (자리, 원문 줄, 규칙·이벤트 시작) — 줄마다 만든 것에 원문 줄 꼬리표
        for coin, line, _k in lines:
            if jx is not None:
                if jt_:
                    _jf_tag(rules, jt_[1], jt_[0]), _jf_tag(events, jt_[2], jt_[0])
                jt_ = ((("s", s["id"], coin), line), len(rules), len(events))
            cm_ = COMBO_HDR.match(line)
            if cm_:
                combo_off[coin] = cm_.group(1) != f"{ident['title_kr']} {ident['sinner_kr']}"
                continue
            if line.lstrip().startswith("-"):
                if combo_off.get(coin):
                    continue
            else:
                combo_off[coin] = False
            prev_line, last_line = last_line, line
            if hist:
                hist[-1][2], hist[-1][4] = len(rules), len(events)
            line = cut_clause(extra_hit(amount_refs(expand_list(choice_norm(bare_kw(death_branch(self_ally(shield_norm(prop_norm(build.norm_mod(line)))))))))))
            alt_ = alt_line(line)
            if alt_:
                line = alt_[1]
                if alt_[0] == "supp":
                    sp_ = P.parse(alt_[3].rstrip(" ,") + ("" if re.search(r"(?:면|경우)\s*,?\s*$", alt_[3]) else "이면"),
                                  header.get(coin) if line.lstrip().startswith("-") else None)
                    supp.append((sp_ if sp_ and sp_["gates"] else None, alt_[2]))
            hist.append([coin, len(rules), len(rules), len(events), len(events), alt_])
            if "파괴 불가 코인" in line:
                u_ = unb_of(line, P, header.get(coin) if line.lstrip().startswith("-") else None)
                if u_:
                    unb.append(u_)
            hdr = header.get(coin) if line.lstrip().startswith("-") else None
            line = bare_use(line, hdr)
            if hdr and "초과한 [" in line and re.search(r"최대\s*(\d+)", hdr):   # "- (초과한 [진동] x 5)%": 머리 줄 "전부 소모하여 … 부여 (최대 20)" 의 상한을 넘긴 소모량
                line = re.sub(r"초과한\s*(\[(?:[^\[\]]|\[[^\[\]]*\])+\])", lambda m_: f"(소모할 {m_.group(1)} 횟수 - {re.search(r'최대\s*(\d+)', hdr).group(1)})", line)
            if not line.lstrip().startswith("-"):
                header[coin] = line
            if hdr and ALT_COST_RE.search(line):
                # "- [새단장]이 없으면, 체력을 … 소모 후 발동": 조건을 채우거나 비용을 내거나 해서 머리 줄 효과는 늘 발동한다
                for r_ in rules:
                    if r_["line"] == hdr and r_["coin"] == coin:
                        if r_.pop("half", None):
                            unparsed -= r_["val"]
                        r_.pop("spec", None)
                        r_.pop("gate", None)
                        if jx is not None:
                            r_["_nocond"] = True   # 효과 JSON 층이 조건을 다시 채우지 않게
                continue
            ph = flow.phase_of(line) if coin is None else "코인 적중"
            if coin is None and hdr and ph == "상시":   # "[공격 종료시]" 머리 줄 아래 "- …" 줄은 그 시점
                ph = flow.phase_of(hdr)
            if coin is not None and "공격 종료" in line:
                ph = "공격 종료"
            if coin is not None and line.strip().startswith("[사용시]"):
                ph = "스킬 사용"
            tm = TRANSFORM_RE.search(line)
            if tm and tm.group(2) in byname:
                transform = (re.sub(r"^\s*(?:\[사용전\]|턴 시작 시)\s*", "", tm.group(1)), tm.group(2))
                continue
            tm = TRANSFORM2_RE.search(line)
            if tm and tm.group(1) in byname and prev_line and re.search(r"면\s*,?\s*$", prev_line):
                transform = (re.sub(r"^\s*(?:\[사용전\]|턴 시작 시)\s*", "", prev_line).rstrip(" ,"), tm.group(1))
                continue
            ov = OVER_RE.search(line)
            if ov:
                events.append({"ph": ph, "coin": coin, "op": "convert", "who": "me", "res": key(ov.group(2)), "n": int(ov.group(4) or 99), "thr": int(ov.group(1)),
                               "per": 1, "to": key(ov.group(5)), "k": 1, "cnt": ov.group(3) == "횟수", "req": None, "line": line})
                continue
            cv = CONVERT_RE.search(line)
            if cv:
                events.append({"ph": ph, "coin": coin, "op": "convert", "who": "me", "res": key(cv.group(1)), "n": int(cv.group(2)),
                               "per": int(cv.group(3)), "to": key(cv.group(4)), "k": int(cv.group(5)), "cnt": False, "req": None, "line": line})
                continue
            for res_, n_, k_, pct_ in ally_items(line):   # 아군에게 주는 체력·정신력 (팀 자원 지표 sim_ally_*, 2026-12-07)
                events.append({"ph": ph, "coin": coin, "op": "ally", "who": "me", "res": res_, "n": n_, "k": k_, "pct": pct_, "cnt": False,
                               "req": "crithead" if "크리티컬 앞면" in line else "head" if "앞면" in line else "crit" if "크리티컬 적중" in line else "win" if "합 승리" in line else None,
                               "line": line, "spec": None, "lim": limit_of(line), "half": bool(COND_HEAD.search(line.split("아군")[0]))})
            skip = [w for w in SKIP_WORDS if w in line]
            if hdr and ALLY_HDR.search(hdr) and not self_incl(hdr) and not re.search(r"자신(?:의|에게|이|은|는)\s", line):
                skip.append("아군 머리 줄")   # "대상이 아군이면 아래 효과", "본인을 제외한 아군 …명에게 [X] 2 부여" 아래 "- …" 줄도 아군 몫 (2026-12-11, 10513 오베르튜레)
            lose = skip == ["합 패배"] and coin is None and line.lstrip().startswith("[합 패배")   # "[합 패배] 침잠 3 얻음": 진 합 뒤 이벤트만
            if (skip and not lose and not (skip == ["아군"] and self_incl(line))) or "대신" in line or "못했으면" in line:
                cu_ = CONSUME_RE.search(line) if skip == ["아군"] and "대신" not in line else None
                if cu_ and re.search(r"자신의\s*$", line[:cu_.start()]) and line[cu_.end():].startswith("하여"):
                    # "자신의 [맥동] 횟수를 최대 15까지 소모하여 … 아군에게 …": 아군 몫은 모형 밖이지만 자기 비용은 장부에 넣는다
                    events.append({"ph": ph, "coin": coin, "op": "use", "who": "me", "res": key(cu_.group(1)), "n": int(cu_.group(3)), "cnt": bool(cu_.group(2)),
                                   "req": None, "line": line, "upto": "최대" in cu_.group(0), "spec": None, "lim": limit_of(line)})
                continue
            req = "crithead" if "크리티컬 앞면" in line else "head" if "앞면" in line else "tail" if "뒷면 적중" in line else "crit" if "크리티컬 적중" in line else "win" if "합 승리" in line else "lose" if lose else None
            if re.search(r"부여|얻|증가", line):   # 데이터의 조건부 부여(IfHas… 스크립트)가 판정할 설명문 조건
                bs_ = P.parse(line, hdr)
                if bs_ and bs_["gates"]:
                    bspec.append((coin, line, bs_))
            for m in SP_RE.finditer(line):
                if "대상" not in line[:m.start()] and "아군" not in line:
                    sp_ = P.parse(line[:m.start()], hdr) if (hdr or line[:m.start()].strip()) else None   # "정신력이 최대일 경우, …" / "- 이 효과가 발동되었다면"
                    events.append({"ph": ph, "coin": coin, "op": "sp", "who": "me", "res": "SP", "n": int(m.group(1)) * (1 if m.group(2) == "회복" else -1),
                                   "cnt": False, "req": req, "line": line, "spec": sp_ if sp_ and sp_["gates"] else None,
                                   **({"half": True} if sp_ is False else {})})
            for kind_, v_ in vital_items(line):   # 자기 체력 회복·소모 (생존 모형, 2026-12-07)
                pre_ = line.split(",")[0] if "," in line else ""
                if not pre_:   # 쉼표 없는 조건 "대상에게 [파열]이 10 이상 있으면 피해량의 50%만큼 체력 회복" (10605, 10302, 2026-12-11)
                    nc_ = re.match(r"(.*?(?:이면|있으면|없으면|경우|일 때))\s", line)
                    pre_ = nc_.group(1) if nc_ and pre_cond(nc_.group(1)) else ""
                hs_ = P.parse(pre_, hdr) if (hdr or pre_) else None
                if kind_ == "steal" and coin is None:   # "이 스킬에서 적중 시, 입힌 체력 피해량의 30%만큼 체력 회복": 코인마다
                    steal.append((v_, hs_ if hs_ and hs_["gates"] else None, hs_ is False or (not (hs_ and hs_["gates"]) and pre_cond(pre_))))
                    continue
                events.append({"ph": ph, "coin": coin, "op": "hp", "who": "me", "res": "HP", "kind": kind_, "n": v_, "cnt": False, "req": req,
                               "line": line, "spec": hs_ if hs_ and hs_["gates"] else None, "lim": limit_of(line),
                               **({"half": True} if hs_ is False or (not (hs_ and hs_["gates"]) and pre_cond(pre_)) else {})})
            # 자원 이벤트
            ev_spec = P.parse(cond_prefix(line), hdr) if (hdr or "," in line) else None
            ev_per = ev_spec if ev_spec and ev_spec["per"] and not ev_spec["gates"] else None
            ev_spec = ev_spec if ev_spec and ev_spec["gates"] else None
            n_ev = len(events)
            for rx, op in ((CONSUME_ALL_RE, "all"), (CONSUME_RE, "use"), (GAIN_RE, "gain"), (SELFCNT_RE, "gain")):
                for m in rx.finditer(line):
                    res = m.group(1)
                    if res in ("파괴 불가 코인",):
                        continue
                    n = int(m.group(3)) if op in ("use",) else (None if op == "all" else int(m.group(m.lastindex)))
                    tgt_ = op in ("use", "all") and re.search(r"(?:메인\s*)?(?:대상|타겟)(?:의|에게서|이 보유한)\s*$", line[:m.start()])   # "대상의 [진동]을 4 소모"
                    if op in ("use", "all") and not tgt_ and not re.search(r"자신(?:의|이 보유한)\s*$", line[:m.start()]):
                        # 주어 없는 소모가 앞 조건의 대상 자원: "대상의 [포박 [홍루]]가 2 이상이면, [포박 [홍루]]를 1 소모하여" (10615, 2026-12-11)
                        br_ = re.escape("[" + res + "]")
                        tgt_ = bool(re.search(r"(?:대상|타겟)(?:의|에게)\s*" + br_, line[:m.start()])) and not re.search(r"자신(?:의|에게)\s*" + br_, line)
                    events.append({"ph": ph, "coin": coin, "op": op, "who": "tg" if tgt_ else "me", "res": key(res), "n": n,
                                   "cnt": bool(m.group(2)), "req": req, "line": line,
                                   "upto": op == "use" and "최대" in m.group(0), "_at": m.start()})
                    if rx is SELFCNT_RE and re.search(r"대상과\s*$", line[:m.start()]):
                        # "대상과 자신의 [진동] 횟수 2 증가" (11113 S2 C2): 대상 몫도 (2026-12-11)
                        events.append({"ph": ph, "coin": coin, "op": "give", "who": "tg", "res": key(res), "n": n,
                                       "cnt": bool(m.group(2)), "req": req, "line": line, "_at": m.start()})
            for m in EXCESS_USE_RE.finditer(line):   # "[피로 물든 손]을 10을 초과하는 만큼 소모하여": 문턱을 넘는 몫만 소모
                events.append({"ph": ph, "coin": coin, "op": "use", "who": "me", "res": key(m.group(1)), "n": 99, "over": int(m.group(3)),
                               "cnt": bool(m.group(2)), "req": req, "line": line, "upto": True, "_at": m.start()})
            spans_ = [m.span() for rx in (GAIN_RE, SELFCNT_RE, CONSUME_RE, CONSUME_ALL_RE) for m in rx.finditer(line)]
            if True:   # 획득·소모 구간 밖의 부여만 ("[침잠] 1 부여 또는 [호흡] 1 얻음", 2026-12-11 전에는 획득이 한 줄에 있으면 부여를 버렸다)
                for m in GIVE_RE.finditer(line):
                    if any(a_ < m.end() and m.start() < b_ for a_, b_ in spans_):
                        continue
                    res = m.group(1)
                    if key(res) in KW_V:
                        if "당" in line[:m.start()]:
                            continue   # "소모한 [충전] 횟수 5 당 [파열] 3 부여": 양이 계산식이라 고정 부여로 읽지 않는다
                        w_ = "skill" if coin is None else f"coin{coin + 1}"
                        if any(b["keyword"] == key(res) and (b["count"] if m.group(2) else b["potency"]) for b in s["buffs"] if b["when"] == w_ or coin is None):
                            continue   # 기본 키워드 부여는 buffs 데이터로 처리 (그 시점 buffs 에 없는 것만 설명문으로 보충). 위력·횟수는 따로 본다 (2026-12-11, 11105 S3 C1 "[진동] 횟수 3 증가")
                    elif res not in defs:
                        continue
                    # "자신의 [X] 횟수 3 증가" 는 자신, "자신이 [A]를 보유한 상태면, [B] 2 부여" 는 대상
                    pre_ = line[:m.start()]
                    if NEG_AFTER.search(line[m.end():]) or (SELF_EXCL.search(pre_) and not self_incl(pre_) and not re.search(r"(?:대상|타겟|적)(?:의|에게)\s*$", pre_)):
                        continue
                    if re.search(r"자신(?:의|에게)\s*(?:\[[^\]]+\]\s*(?:과|와)\s*)?$", pre_):
                        mine = True
                    elif self_incl(pre_) and "아군" in pre_:   # "자신을 포함한 … 모든 아군 인격에게 [공격 레벨 증가] 1 부여"
                        mine = True
                    elif re.search(r"(?:대상|타겟|적)(?:의|에게)\s*$", pre_):
                        mine = False
                    else:   # 주어 없이 "[X] 횟수 2 증가" 는 자신, "[X] 2 부여" 는 대상. 적에게 거는 키워드(출혈·파열 등)의 "횟수 N 증가"는 대상 (5차)
                        mine = m.group(0).endswith("증가") and key(res) not in CD.ENEMY_KW
                    events.append({"ph": ph, "coin": coin, "op": "give", "who": "me" if mine else "tg", "res": key(res), "n": int(m.group(3)),
                                   "cnt": bool(m.group(2)), "req": req, "line": line, "_at": m.start()})
            for m in HALVE_RE.finditer(line):   # "자신의 [호흡] 횟수를 절반 감소하고, …"
                events.append({"ph": ph, "coin": coin, "op": "halve", "who": "tg" if re.search(r"대상의\s*$", line[:m.start()]) else "me",
                               "res": key(m.group(1)), "n": 0, "cnt": bool(m.group(2)), "req": req, "line": line})
            for m in SET_RE.finditer(line):   # "[충전] 횟수가 10으로 증가", "[탐구한 지식]을 1로 초기화"
                if m.group(2) in defs or key(m.group(2)) in KW_V:
                    events.append({"ph": ph, "coin": coin, "op": "set", "who": "tg" if (m.group(1) or "").startswith("대상") else "me",
                                   "res": key(m.group(2)), "n": int(m.group(4)), "cnt": bool(m.group(3)), "raise": m.group(5) == "증가",
                                   "req": req, "line": line})
            if "[재장전]" in line:
                for r_, cap_ in ammo.items():
                    events.append({"ph": ph, "coin": coin, "op": "set", "who": "me", "res": r_, "n": cap_, "cnt": False, "raise": True,
                                   "req": req, "line": line, "_at": line.index("[재장전]")})
            for m in GAIN0_RE.finditer(line):   # 숫자 없는 상태 획득 ("[본국검술] 얻음"): 1 로 올린다
                if m.group(1) in defs and key(m.group(1)) not in KW_V and not re.search(r"만큼\s*(?:다음 턴에\s*)?(?:자신(?:의|에게)\s*)?$", line[:m.start()]):   # "(식)만큼 [X] 얻음" 은 계산식 이벤트 몫
                    events.append({"ph": ph, "coin": coin, "op": "set", "who": "me", "res": key(m.group(1)), "n": 1, "cnt": False, "raise": True,
                                   "req": req, "line": line, "_at": m.start()})
            for m in TRIG_RE.finditer(line):
                events.append({"ph": ph, "coin": coin, "op": "trig", "who": "tg", "res": KW[m.group(1)], "n": int(m.group(2) or 1), "cnt": False,
                               "req": req, "line": line, "_at": m.start()})
            for m in AMP_RE.finditer(line):   # 대상 [진동]을 특수 진동으로: 표식 두 개(변환 종류, 진동 이름)를 1 로 둔다
                for r_ in (m.group(2), m.group(1)):
                    events.append({"ph": ph, "coin": coin, "op": "set", "who": "tg", "res": r_, "n": 1, "cnt": False, "raise": True,
                                   "req": req, "line": line, "_at": m.start()})
            for m in EXPR_RE.finditer(line):   # "([충전] + 5)만큼 자신의 [충전] 횟수 증가 (최대 8)"
                if "소모" in m.group(1) and "소모한" not in m.group(1):
                    continue
                subj = (m.group(2) or "").strip()
                # 주어 없는 "(식)만큼 [파열] 횟수 증가": 기본 키워드 5종(대상 키워드)의 증가는 대상 것
                mine = subj.startswith("자신") or (not subj and m.group(5) != "부여" and not (m.group(5) == "증가" and key(m.group(3)) in CD.ENEMY_KW))
                events.append({"ph": ph, "coin": coin, "op": "expr", "who": "me" if mine else "tg", "res": key(m.group(3)), "expr": m.group(1),
                               "cap": int(m.group(6)) if m.group(6) else None, "cnt": bool(m.group(4)), "req": req, "line": line, "P": P,
                               "_at": m.start()})
            tb_ = TBURST_RE.search(line)
            if tb_:   # "[진동 폭발] 2회. 대상의 [진동] 횟수 1 감소"
                dm_ = re.search(r"\[진동\]\s*횟수\s*(?:을|를)?\s*(\d+)\s*감소", line[tb_.end():])
                events.append({"ph": ph, "coin": coin, "op": "tburst", "who": "tg", "res": "Vibration", "n": int(tb_.group(1) or 1),
                               "dec": int(dm_.group(1)) if dm_ else 0, "cnt": True, "req": req, "line": line,
                               "half": not ev_spec and bool(COND_HEAD.search(line[:tb_.start()]))})   # "2회 재사용된 경우, … 진동 폭발" 처럼 못 읽은 조건
            elif re.search(r"진동 폭발\]?\s*시", line):   # "진동 폭발 시 진동 횟수 1 감소": 같은 코인의 앞선 진동 폭발에 붙인다
                dm_ = re.search(r"\[진동\]\s*횟수\s*(?:을|를)?\s*(\d+)\s*감소", line)
                tbs_ = [e_ for e_ in events if e_["op"] == "tburst" and e_["coin"] == coin]
                if dm_ and tbs_:
                    tbs_[-1]["dec"] = tbs_[-1]["dec"] or int(dm_.group(1))
                tx_ = TBX_RE.search(line)
                if tx_ and tbs_:   # 같은 코인의 진동 폭발 흐트러짐 피해 배수 (식). "전부 소모하여 (소모한 [X] 횟수 …)" 는 소모 전 보유량으로 판정
                    ex_ = re.sub(r"\s[Xx×]\s", " x ", tx_.group(1))
                    if re.search(r"전부\s*소모", line):
                        ex_ = ex_.replace("소모한", "자신의")
                    tbs_[-1]["tbx"] = (ex_, int(tx_.group(2)) if tx_.group(2) else None, P)
            else:
                for m in DEC_RE.finditer(line):   # "대상의 [화상] 횟수 2 감소"
                    if key(m.group(2)) in KW_V:
                        events.append({"ph": ph, "coin": coin, "op": "use", "who": "me" if m.group(1) else "tg", "res": key(m.group(2)),
                                       "n": int(m.group(4)), "cnt": bool(m.group(3)), "req": req, "line": line, "upto": True})
            sd_ = STGDMG_RE.search(line) if coin is not None and "진동 폭발" not in line else None
            if sd_:   # 이 코인 피해의 N% (또는 고정 N)만큼 흐트러짐 손상
                events.append({"ph": ph, "coin": coin, "op": "stgdmg", "who": "tg", "res": "흐트러짐 손상", "n": int(sd_.group(2) or 0),
                               "pct": int(sd_.group(1) or 0), "cnt": False, "req": req, "line": line})
            for e_ in events[n_ev:]:
                e_["spec"] = ev_spec
                e_["lim"] = limit_of(line)
                if ev_per and e_["op"] in ("gain", "give") and not e_.get("per_spec"):
                    e_["per_spec"] = ev_per   # "[X] 1당, [Y] 1 얻음 (최대 2)" 중 계산식으로 바뀌지 않은 꼴 (상태 '당')
                    cm_ = re.search(r"최대\s*(\d+)", line)
                    e_["cap"] = e_.get("cap") or (int(cm_.group(1)) if cm_ else None)
                at_ = e_.pop("_at", None)
                if not ev_spec and at_ is not None and not e_.get("half") and pre_cond(line[:at_]):
                    sp2_ = P.parse(line[:at_].rstrip(" ,") + ",", hdr)   # 쉼표 없는 "[X]가 3 이상이면 [Y] 1 얻음"
                    if sp2_ and sp2_["gates"]:
                        e_["spec"] = sp2_
                    else:
                        e_["half"] = True   # 앞 조건("…이면", "…했다면")을 못 읽은 이벤트는 무조건이 아니라 절반
            wm_ = re.search(r"(?:공격\s*)?가중치\s*\+\s*(\d+)", line)
            if wm_:   # "[생체 재료]가 3 이상이면, 공격 가중치 +1", "[얽힘] 2당 가중치 +1 (최대 2)": '가중치보다 낮은 공격 대상' 계산에 더한다
                wsp_ = P.parse(line[:wm_.start()].rstrip(" ,") + ",", hdr) if line[:wm_.start()].strip(" ,") else P.parse(line, hdr)
                cm_ = re.search(r"최대\s*(\d+)", line[wm_.end():])
                weight.append({"n": int(wm_.group(1)), "spec": wsp_ if wsp_ and (wsp_["gates"] or wsp_["per"]) else None,
                               "half": wsp_ is False or (not wsp_ and pre_cond(line[:wm_.start()])), "cap": int(cm_.group(1)) if cm_ else None})
            xm = XDMG_A.search(line) or XDMG_B.search(line) or XDMG_C.search(line)
            if xm:   # "(대상과의 속도 차이 x 대상의 [파열] 위력)%만큼 피해량이 증가 (최대 50%)", "피해량 +(소모한 [보존] 횟수)% (최대 20%)"
                cap_ = int(xm.group(2)) if xm.group(2) else None
                mod = {"coin": 0.0, "final": 0.0, "base": 0.0, "clash": 0.0, "dmg": cap_ / 100 if cap_ else 1.0}
                val = mod["dmg"] * 10
                total += val
                pre_ = line[:xm.start()]
                ex_ = xm.group(1)
                hb_ = re.findall(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", hdr or "") if line.lstrip().startswith("-") else []
                sb_ = re.findall(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:을|를)?\s*(?:모두|전부|최대\s*\d+\s*까지|\d+)?\s*소모", pre_)
                if sb_:   # 같은 줄 "대상의 [검흔[잔상]]을 모두 소모하여, (소모값 / 10)%만큼 피해량이 증가" (2026-12-07)
                    ex_ = re.sub(r"소모한\s*수치|소모값", f"소모한 [{sb_[-1]}]", ex_)
                elif hb_ and "소모" in (hdr or ""):   # 머리 줄 "[깊은 눈물]을 최대 20까지 소모" 아래 "- 피해량이 (소모한 수치 x 1.5)%만큼 증가" (2026-12-07)
                    ex_ = re.sub(r"소모한\s*수치|소모값", f"소모한 [{hb_[-1]}]", ex_)
                r = {"coin": coin, "mod": mod, "line": line, "req": req, "val": val, "sid": s["id"],
                     "pre": coin is None and "소모" in re.sub(r"\[(?:[^\[\]]|\[[^\[\]]*\])+\]", "", (hdr or "") + line)}   # 머리 줄 소모 문턱은 소모 전 장부로 (일반 규칙과 같다)
                xs_ = P.parse(pre_, hdr) if (COND_HEAD.search(pre_) or hdr) else None
                if P.expr_value(ex_, Unit({}), Unit({}), {}) is None or "당" in pre_ or (COND_HEAD.search(pre_) and not (xs_ and xs_["gates"])):
                    r["half"] = True   # 계산식이나 앞 조건을 못 읽음 ("관통 내성", "소모한 탄환", "횟수당 +(식)%")
                    unparsed += val
                else:
                    r.update({"xdmg": ex_, "xcap": cap_, "P": P})
                    if xs_ and xs_["gates"]:
                        r["xspec"] = xs_
                rules.append(r)
                continue
            pm_ = XPOW.search(line)
            if pm_ and not any(build.parse_mods([line]).values()):
                cap_ = int(pm_.group(3)) if pm_.group(3) else None
                kp_ = {"합": "clash", "코인": "coin", "최종": "final", "기본": "base"}[pm_.group(2)]
                mod = {"coin": 0.0, "final": 0.0, "base": 0.0, "clash": 0.0, "dmg": 0.0}
                mod[kp_] = float(cap_ or 1)
                val = float(cap_ or 2)   # 상한이 없으면 2 단계로 본다 (전체 대비 비중용)
                total += val
                pre_ = line[:pm_.start()]
                ex_ = pm_.group(1)[1:-1] if pm_.group(1).startswith("(") else pm_.group(1)
                r = {"coin": coin, "mod": mod, "line": line, "req": req, "val": val, "pre": False, "sid": s["id"]}
                xs_ = P.parse(pre_, hdr) if (COND_HEAD.search(pre_) or hdr) else None
                if P.expr_value(ex_, Unit({}), Unit({}), {}) is None or (COND_HEAD.search(pre_) and not (xs_ and xs_["gates"])):
                    r["half"] = True
                    unparsed += val
                else:
                    r.update({"xdmg": ex_, "xcap": cap_, "xdiv": 1, "P": P})
                    if xs_ and xs_["gates"]:
                        r["xspec"] = xs_
                rules.append(r)
                continue
            cr_ = crit_rule(line, coin, req, P, hdr, s["id"])
            if cr_:
                rules.append(cr_)
            # "[합 패배] 피해량 +X%": 파괴 불가 코인이 합에서 지고도 공격할 때만 (build.parse_mods 는 '합 패배' 줄을 버리므로 꼬리표를 떼고 읽는다)
            mod = each_cap(line, build.parse_mods([re.sub(r"\[합 패배[^\]]*\]\s*", "", line) if req == "lose" else line]))
            val = mod["coin"] + mod["final"] + mod["base"] + mod["clash"] + mod["dmg"] * 10
            if not val:
                continue
            total += val
            # "[X]가 10 이상이면, [X]를 5 소모하고 아래 효과" 의 조건은 소모 전 값으로 본다
            r = {"coin": coin, "mod": mod, "line": line, "req": None if req == "win" and not win_gate(line) else req, "val": val, "pre": coin is None and "소모" in re.sub(r"\[(?:[^\[\]]|\[[^\[\]]*\])+\]", "", (hdr or "") + line),   # 자원 이름 안의 "소모"([누적 소모 혈찬])는 빼고
                 "sid": s["id"]}
            if re.search(r"마지막 코인(?:의)?\s*(?:최종\s*|기본\s*)?(?:코인\s*)?(?:위력|피해량)", line) and s["coins"]:
                r["coin"] = len(s["coins"]) - 1   # "[적중시] 마지막 코인의 피해량 +10%", "마지막 코인 위력 +4": 마지막 코인에 붙인다 (스킬 단위 줄도)
                if coin is None:
                    r["reloc"] = True   # 스킬 단위 줄: 위력은 쓸 때 판정해 그 코인 위력(합에도)·최종 위력에 더한다
            elif coin is not None and "다음 코인" in line and coin + 1 < len(s["coins"]):
                r["coin"] = coin + 1   # "[앞면 적중시] 다음 코인 위력 +2"
                r["prev_req"], r["req"] = r["req"], None   # 앞면·크리티컬 조건은 줄이 붙은 앞 코인 것 (2026-12-11 Gemini 대조, 전에는 다음 코인의 앞면으로 판정)
            cm = CONSUME_RE.search(line)
            cd = COND_RE.search(line)
            spec = P.parse(line, hdr)
            if cm and "소모하여" in line and "최대" not in cm.group(0):
                r["consume"] = (key(cm.group(1)), bool(cm.group(2)), int(cm.group(3)))
            elif spec:
                r["spec"] = spec
            elif cd:
                who, res, cnt, n, kind = cd.groups()
                r["gate"] = ("tg" if who != "자신" else "me", key(res), bool(cnt), int(n) if n else 1, kind)
            elif any(w in line for w in ("이면", "있으면", "경우", "높으면", "낮으면", "미만", "높을수록", "낮을수록")) or re.search(r"(?<!해)당 ", line) or cond_head(line) \
                    or re.search(r"\d\s*당", line) or (spec is False and hdr):   # 머리 줄 조건("…와 공명 시 아래 효과")을 못 읽은 "-" 줄도
                r["half"] = True
                unparsed += val
            rules.append(r)
        if hist:
            hist[-1][2], hist[-1][4] = len(rules), len(events)
        if jx is not None and jt_:
            _jf_tag(rules, jt_[1], jt_[0]), _jf_tag(events, jt_[2], jt_[0])
        link_alt(hist, rules, events)
        if jx is not None:
            ov_, oh_, nv_, nh_ = json_override(jx, rules, events, defs, buffs=s["buffs"])
            total += nv_ - ov_
            unparsed += nh_ - oh_
        for r_ in rules:
            if re.search(r"\[재사용 (?:앞면 )?적중\s*시\]|재사용 (?:앞면 )?적중 시", r_["line"]):   # "[재사용 앞면 적중 시]" 도 (10603, 2026-12-11)
                r_["reuse_only"] = True
        mark_prob(events)
        for e in events:
            # 스킬 설명의 코인 번호 없는 적중 줄: "마지막 코인 적중 시, 대상의 [화상] 발동" -> 마지막 코인, "2코인 적중 시" -> 그 코인,
            # 그 밖("이 스킬 적중 시마다 …")은 코인마다 (2026-12-07 전에는 코인 번호가 없어 한 번도 안 냈다). 추가된 코인은 모형 밖.
            if e["ph"] == "코인 적중" and e["coin"] is None and s["coins"] and not re.search(r"추가된 코인", e["line"]):
                mc_ = re.search(r"마지막 (?:재사용 )?코인|(\d)\s*코인", e["line"])
                if mc_:
                    e["coin"] = len(s["coins"]) - 1 if mc_.group(0).startswith("마지막") else min(int(mc_.group(1)), len(s["coins"])) - 1
                else:
                    e["any_coin"] = True
        for e in events:   # "[재사용 적중시] [X] 1 부여": 재사용된 코인이 적중할 때만
            if re.match(r"\s*-?\s*\[재사용", e["line"]):
                e["reuse"] = True
            # 시점 꼬리표 없는 코인 줄의 소모 ("[작열 추진탄] 1 소모"): 그 코인의 피해 판정 전에 낸다
            # ("이 코인 효과로 [X]을 소모하였다면, 피해량 +25%", "이 스킬에서 소모한 [X] 1당 피해량 +4%" 가 이번 코인 소모를 보게)
            # "[코인 시작 시] 자신의 [진동] 횟수를 모두 소모" 도 그 코인의 판정 전 (아래 "- 소모한 [진동] 횟수 4당 코인 위력 +1" 이 본다)
            cs_ = lambda t_: bool(re.match(r"\s*-?\s*\[코인\s*시작\s*시?\]", t_ or ""))
            if e["coin"] is not None and e["ph"] == "코인 적중" and e["op"] in ("use", "all") and not e.get("reuse") \
                    and (cs_(e["line"]) or not TAG_LEAD_RE.match(e["line"])) \
                    and not (e["line"].lstrip().startswith("-") and TAG_LEAD_RE.match(header.get(e["coin"]) or "") and not cs_(header.get(e["coin"]))):
                e["prehit"] = True
        covered = {e["res"] for e in events}
        ally_only_ = all(t in s["desc_kr"] for t in ("[양극성]", "[대상 변경 불가]", "[합 불가능]"))
        if ally_only_:   # 아군을 대상으로 쓰는 스킬: '대상'에게 주는 효과는 그 아군 몫이라 적에게 주지 않는다 (10917 르투슈 [두 가위]·[공격 위력 증가], 2026-12-11 Gemini 대조)
            events = [e for e in events if e.get("who") != "tg"]
        # 같은 시점(스킬 사용시 / 코인 n)·같은 쪽에 설명문 획득·부여 이벤트가 있는 기본 키워드는 데이터 부여(buffs)와 겹친다
        # "- [X] 10 당 [파열] 횟수 1 추가로 증가" (계산식 하위 줄)는 머리 줄 부여에 더하는 몫이라 데이터 부여를 막지 않는다
        gained_st = {(e["coin"], e["who"], e["res"], bool(e.get("cnt"))) for e in events if e["op"] in ("gain", "give", "expr")
                     and not (e["op"] == "expr" and e["who"] == "tg" and e["line"].lstrip().startswith("-"))}
        gained = {g_[:3] for g_ in gained_st}   # 위 3개 (시점, 쪽, 자원). gained_st 는 위력(False)·횟수(True)까지 (2026-12-11)
        # 계산식 이벤트만 있는 자리: 데이터의 고정 부여(스크립트 꼬리 없는 GiveBuffOnUse 등)는 설명문의 다른 줄("[파열] 1 부여")이라 막지 않는다
        # (2026-12-11 Gemini 대조: 10511 S1 '[파열] 1 부여'가 '속도 차이만큼 [파열] 부여' 에 가려 빠졌다)
        xgained = gained - {(e["coin"], e["who"], e["res"]) for e in events if e["op"] in ("gain", "give")}
        skills[s["id"]] = {"rules": rules, "events": events, "transform": transform, "covered": covered, "gained": gained, "gained_st": gained_st,
                           "xgained": xgained, "bspec": bspec, "parser": P,
                           "steal": steal,
                           "weight": weight, "supp": supp, "unb": unb,
                           # [양극성]+[대상 변경 불가]+[합 불가능]: 일반 전투에서 아군을 대상으로 쓰는 스킬 (정의: 대상이 아군이면 공격이 적중하지 않음)
                           "ally_only": ally_only_,
                           "unparsed": unparsed / total if total else 0.0, "total": total}
    # 패시브 이벤트 (자기 자원만)
    pev = []
    prules = []
    tbm = []   # 패시브 "[진동 폭발]의 흐트러짐 피해량 +N%" (2026-12-11)
    for p in ident["passives"]:
        phdr = shdr = None   # 머리 줄 ("턴 종료 시 [X]가 3 이상이면, 아래 효과 적용"): 뒤따르는 "- …"("· …") 줄의 조건·시점
        hflag = None  # (이 줄 이벤트 시작 위치, 머리 줄 조건을 못 읽었는가): 다음 줄에서 절반 표시
        only_other = False   # "【거미집 중지 제자 이스마엘 전용 효과】" 아래는 다른 인격이 받는 효과
        phist = []   # '대신' 갈래 잇기 (스킬 줄과 같은 처리)
        pjt_ = None   # 효과 JSON 층 꼬리표 (스킬 줄과 같게)
        for line in [x3 for x in join_cond_txt(join_broken(split_outside(p["desc_kr"], r"\n| / "))) for x2 in expand_tiers(x) for x3 in split_alt(x2)] + [""]:
            if jx is not None:
                if pjt_:
                    _jf_tag(prules, pjt_[1], pjt_[0]), _jf_tag(pev, pjt_[2], pjt_[0])
                pjt_ = ((("p", p.get("id"), None), line), len(prules), len(pev))
            if phist:
                phist[-1][2], phist[-1][4] = len(prules), len(pev)
            if re.match(r"\s*【[^】]*전용 효과】", line):
                only_other = True
                continue
            am_ = next(((a_, re.search(re.escape(a_) + r"\s*소속 인격이\s*(\d+)\s*명 이상이면", line)) for a_ in ASSOC_N
                        if re.search(re.escape(a_) + r"\s*소속 인격이\s*(\d+)\s*명 이상이면", line)), None)
            if am_ and not only_other:
                # "아군 쐐기 사무소 소속 인격이 2명 이상이면, … 해당 인원 수만큼 [쐐기 사무소] 부여": 그 소속으로 모은 편성이라고 본다 (가정).
                # 2026-12-12: 인원은 소속 아군 가정 모드로 (team.assoc_n: 쓸만한 아군 = A 티어 이상 같은 소속만, 혼자 = 자신 1명)
                a_, m_ = am_
                an_ = TM.assoc_n(a_, ident["id"], ASSOC_N[a_])
                if an_ >= int(m_.group(1)):
                    tail_ = line[m_.end():]
                    bm_ = re.search(r"인원 수만큼\s*\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", tail_)
                    gm_ = None if bm_ else re.search(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(\d+)\s*(?:을|를)?\s*(?:얻|부여|획득)", tail_)
                    r_ = key((bm_ or gm_).group(1)) if (bm_ or gm_) else None
                    if r_:
                        n_ = min(an_, caps.get(r_, 99)) if bm_ else int(gm_.group(2))
                        ph_ = flow.phase_of(line)
                        pev.append({"ph": "전투 시작" if ph_ not in ("턴 시작", "전투 시작") else ph_, "coin": None, "op": "set", "who": "me", "res": r_,
                                    "n": n_, "cnt": False, "raise": True, "req": None, "line": line, "once": "첫 등장" in line, "spec": None, "lim": None})
                continue
            if not line.strip():
                only_other = False
            if only_other:
                continue
            if hflag and hflag[1]:
                for e_ in pev[hflag[0]:]:
                    if not e_.get("spec"):
                        e_["half"] = True
            if hflag and hflag[2]:   # "전투 시작 시 질투 공명 1당 [X] 1 얻음 (최대 7)": 조건이 '당' 뿐이면 단계 수만큼
                for e_ in pev[hflag[0]:]:
                    if e_["op"] in ("gain", "give") and not e_.get("spec"):
                        e_["per_spec"] = hflag[2]
                        e_["cap"] = e_.get("cap") or (int(re.search(r"최대\s*(\d+)", e_["line"]).group(1)) if re.search(r"최대\s*(\d+)", e_["line"]) else None)
            hflag = None
            line = cut_clause(amount_refs(expand_list(choice_norm(bare_st(bare_kw(death_branch(self_ally(shield_norm(prop_norm(build.norm_mod(line)))))), defs)))))
            palt_ = alt_line(line)
            palt_ = palt_ if palt_ and palt_[0] == "alt" else None
            if palt_:
                line = palt_[1]
            phist.append([None, len(prules), len(prules), len(pev), len(pev), palt_])
            sub_ = line.lstrip().startswith("·")   # "- 머리 줄" 아래 "· 하위 줄"
            if sub_:
                line = "-" + line.lstrip()[1:]
            dash_ = line.lstrip().startswith("-")
            if line.strip() and not dash_:
                phdr, shdr = line, None
            elif dash_ and not sub_:
                shdr = line
            hdr_ = ((shdr or phdr) if sub_ else phdr) if dash_ else None
            # 머리 줄의 '아군'·다른 인격 조건은 '·' 하위 줄까지 내려간다 ("아군 … 파우스트 인격이 … 사용 시" > "- [연]" > "· [적중시] [화상] 2 부여", 2026-12-07)
            hskip_ = dash_ and any(h_ and (any(w in skip_txt(h_) for w in SKIP_WORDS) or other_hdr(h_)) for h_ in ((shdr, phdr) if sub_ else (phdr,)))
            hskip_ = hskip_ or bool(DEF_ONLY.search(line))   # 수비 스킬 한정 줄 (모형 밖)
            if dash_ and phdr and SWAP_SLOT_HDR.search(phdr):
                continue   # 바뀐 스킬('섬궁')이 쓰는 슬롯별 강화: 그 스킬을 쓸 때만이라 기본 스킬 규칙이 아니다 (score.py psv_parse 도 뺀다)
            ph_v = flow.phase_of(line)
            if ph_v == "상시" and hdr_:
                ph_v = flow.phase_of(hdr_)
            vonce_ = "첫 등장" in line or bool(re.search(r"(?:전장|전투|스테이지)에\s*(?:첫\s*)?등장\s*(?:시|할 때)|전투 시작\s*시", line))
            for res_, n_, k_, pct_ in ally_items(line):   # 패시브가 아군에게 주는 체력·정신력 (팀 자원 지표, 2026-12-07)
                pev.append({"ph": "전투 시작" if vonce_ else ph_v, "coin": None, "op": "ally", "who": "me", "res": res_, "n": n_, "k": k_, "pct": pct_,
                            "cnt": False, "req": None, "line": line, "spec": None, "lim": limit_of(line), "once": vonce_,
                            "half": bool(COND_HEAD.search(line.split("아군")[0]))})
            if line.strip() and not only_other and not any(w in skip_txt(line) for w in SKIP_WORDS) and not hskip_:
                # 패시브의 자기 정신력·체력 증감 (전에는 스킬 줄만 읽었다, 2026-12-07)
                pre_ = line.split(",")[0] if "," in line else ""
                vs_ = P.parse(pre_, hdr_) if (hdr_ or pre_) else None
                vhalf_ = vs_ is False or (not (vs_ and vs_["gates"]) and (pre_cond(pre_) or bool(hdr_ and pre_cond(hdr_))))
                vev_ = [("sp", "SP", int(m.group(1)) * (1 if m.group(2) == "회복" else -1), None) for m in SP_RE.finditer(line)
                        if "대상" not in line[:m.start()] and not re.search(r"효과에 의해서|않음|소모하여|소모 전|감소 효과|정신력 피해에만", line)]
                vev_ += [("hp", "HP", v_, k_) for k_, v_ in vital_items(line) if k_ != "steal"]
                for op_, res_, n_, kind_ in vev_:
                    pev.append({"ph": "전투 시작" if vonce_ else ph_v, "coin": None, "op": op_, "who": "me", "res": res_, "n": n_, "kind": kind_,
                                "cnt": False, "req": "win" if "합 승리" in line else None, "line": line, "spec": vs_ if vs_ and vs_["gates"] else None,
                                "lim": limit_of(line), "once": vonce_, **({"half": True} if vhalf_ else {})})
            if not line.strip() or any(w in skip_txt(line) for w in SKIP_WORDS) or hskip_:
                continue
            cr_ = crit_rule(line, None, "win" if win_gate(line) else None, P, hdr_)
            if cr_:
                cr_["slots"] = {int(x) for x in re.findall(r"스킬 (\d)", line)} or None
                prules.append(cr_)
            if re.search(r"(?:피해량|위력)\s*\+\s*\d", line) and not any(w in line for w in ("받는", "흐트러짐", "감소")):
                # 패시브의 조건부 자기 강화 ("[X] 1당 피해량 +5% (최대 55%)"): 스킬 규칙처럼 판정한다.
                # 점수의 psv_dmg·psv_power(조건 충족 최대치)에서 이 규칙들의 최대치를 빼고 남는 몫만 늘 더한다
                mod_ = each_cap(line, build.parse_mods([line]))
                if any(mod_.values()):
                    sp_ = P.parse(line, hdr_)
                    r_ = {"coin": None, "mod": mod_, "line": line, "req": "win" if win_gate(line) else None, "pre": False, "val": 0.0,
                          "slots": {int(x) for x in re.findall(r"스킬 (\d)", line)} or None}
                    if sp_ is False or (sp_ is None and pre_cond(line[:CD.MOD_AT.search(line).start()] if CD.MOD_AT.search(line) else line)):
                        r_["half"] = True
                    elif sp_ and (sp_["gates"] or sp_["per"]):
                        r_["spec"] = sp_
                    prules.append(r_)
            xm_ = None if re.search(r"받는|크리티컬 피해|흐트러짐 피해", line) else (XDMG_A.search(line) or XDMG_B.search(line) or XDMG_C.search(line))
            if xm_:
                # 패시브의 계산식 피해량 (2026-12-11 Gemini 대조): "[충전]이 2 이상이면, 피해량이 ([충전] x 3)%만큼 증가 (최대 15%)",
                # "- 피해량 +(자신의 [보존] 위력 x 2)% (최대 10%)". 전에는 패시브 쪽이 규칙을 만들지 않아 점수 psv_parse 가 '(최대 N%)' 를
                # 늘 켜진 값으로 넣거나(상한이 있는 줄) 0 이었다(상한이 없는 줄). 스킬 줄(XDMG)처럼 식으로 판정한다.
                pcap_ = int(xm_.group(2)) if xm_.group(2) else None
                ppre_ = line[:xm_.start()]
                pex_ = xm_.group(1)
                pxs_ = P.parse(ppre_, hdr_) if (COND_HEAD.search(ppre_) or hdr_) else None
                bad_ = P.expr_value(pex_, Unit({}), Unit({}), {}) is None or "당" in ppre_ or pxs_ is False \
                    or (COND_HEAD.search(ppre_) and not (pxs_ and pxs_["gates"])) \
                    or (re.search(r"흐트러", ppre_) and not (pxs_ and pxs_["gates"]))   # "흐트러진 대상에게 가하는": 읽지 못한 대상 조건
                if pcap_ or not bad_:   # 상한이 없는데 못 읽으면 넣지 않는다 (절반이 +50% 가 된다)
                    r_ = {"coin": None, "mod": {"coin": 0.0, "final": 0.0, "base": 0.0, "clash": 0.0, "dmg": pcap_ / 100 if pcap_ else 1.0},
                          "line": line, "req": "win" if win_gate(line) else None, "pre": False, "val": 0.0,
                          "slots": {int(x) for x in re.findall(r"스킬 (\d)", line)} or None, "psv_x": bool(pcap_)}
                    if bad_:
                        r_["half"] = True
                    else:
                        r_.update({"xdmg": pex_, "xcap": pcap_, "P": P})
                        if pxs_ and pxs_["gates"]:
                            r_["xspec"] = pxs_
                    prules.append(r_)
            tbm_ = TBM_RE.search(line)
            if tbm_ and not hskip_:
                # "[진동 폭발]의 흐트러짐 피해량 +15%" (2026-12-11 Gemini 대조): 진동 폭발이 주는 흐트러짐 피해의 배수. 이전엔 읽지 않았다.
                # '대신' 갈래는 앞 줄 값을 바꾸고, "[X] 횟수 N을 소모하여" 는 그만큼 있을 때만 붙는다 (소모 자체는 패시브 이벤트 '진동 폭발' 몫)
                pre_ = line[:tbm_.start()]
                cnd_ = bool(re.search(r"이면|있으면|없으면", pre_))
                ts_ = P.parse(pre_, hdr_) if cnd_ else None
                cm_ = re.search(r"\[([^\[\]]+)\]\s*(횟수)?\s*(\d+)\s*(?:을|를)?\s*소모하여", pre_)
                tbm.append({"pct": float(tbm_.group(1)) / 100, "spec": ts_ if ts_ and ts_["gates"] else None,
                            "half": cnd_ and not (ts_ and ts_["gates"]), "instead": bool(palt_) or "대신" in pre_,
                            "cost": (key(cm_.group(1)), int(cm_.group(3)), bool(cm_.group(2))) if cm_ else None, "line": line})
            if "제거" in line and "얻" in line:
                continue   # "전부 제거하고 다음 턴에 그만큼 얻음" 같은 이월은 그대로 둔다 (한 턴짜리 버프에서도 뺀다: CARRY_RE)
            hm_ = HOLD_RE.search(line)
            if hm_:
                for it in HOLD_ITEM.finditer(hm_.group(1)):
                    nm_, n_ = (it.group(1) or it.group(2)).strip(), int(it.group(3))
                    pev.append({"ph": "전투 시작", "coin": None, "op": "gain", "who": "me", "res": key(nm_), "n": n_, "line": line, "req": None,
                                "once": True, "cnt": False, "spec": None, "lim": None})
                    caps[key(nm_)] = max(caps.get(key(nm_), 0), n_)
                continue
            ph = flow.phase_of(line)
            if re.match(r"\s*\[출혈\]\s*(?:이\s*)?발동\s*시", line):
                ph = "출혈 발동"   # 대상 [출혈]이 발동할 때마다 (턴 끝 bleed_n 회, 합 진행마다)
            for h_ in ((hdr_, phdr) if hdr_ else ()):   # 하위 줄은 머리 줄의 시점 ("- … 스킬 사용시," 다음은 그 위 줄)
                if ph == "상시" and h_:
                    ph = flow.phase_of(h_)
            if ph == "상시" and "소모한 [" in line:
                ph = "공격 종료"   # "[X] 소모한 수치 1당, [Y] 2 얻음": 소모가 일어난 스킬이 끝날 때
            if ph == "상시" and re.match(r"\s*-?\s*다음 턴에", line):
                ph = "턴 종료"   # 시점 없는 "다음 턴에 [신속]을 (식)만큼 얻음": 매 턴 끝에 다음 턴 몫 (2026-12-07 전에는 안 냈다)
            # 전투 첫 턴에 한 번만 ("스테이지 시작 시" 도, 2026-12-07)
            once = "첫 등장" in line or "가지고 시작" in line or bool(re.search(r"(?:전장|전투|스테이지)에\s*(?:첫\s*)?등장\s*시|스테이지 시작\s*시", line))
            if once:
                ph = "전투 시작"
            req = "crithead" if "크리티컬 앞면" in line else "head" if "앞면" in line else "tail" if "뒷면 적중" in line else "crit" if "크리티컬 적중" in line else "win" if "합 승리" in line else None
            ov = OVER_RE.search(line)
            if ov:   # 패시브의 초과분 전환 ("턴 종료시 25를 초과하는 [호흡] 위력을 최대 15까지 [월하청도]로 전환")
                pev.append({"ph": ph, "coin": None, "op": "convert", "who": "me", "res": key(ov.group(2)), "n": int(ov.group(4) or 99), "thr": int(ov.group(1)),
                            "per": 1, "to": key(ov.group(5)), "k": 1, "cnt": ov.group(3) == "횟수", "req": req, "line": line, "once": once,
                            "spec": None, "lim": limit_of(line)})
                continue
            cm_ = CUMUL_RE.search(line) or (CUMUL2_RE.search(line) if "누적" in line else None)
            if cm_:   # "전투 중 누적으로 자신의 [충전] 횟수 10을 소모할 때마다, [충전] 1 얻음"
                pev.append({"ph": "누적", "coin": None, "op": "cumul", "who": "me", "res": key(cm_.group(1)), "n": int(cm_.group(3)),
                            "to": key(cm_.group(4)), "k": int(cm_.group(5)), "cnt": bool(cm_.group(2)), "req": None, "line": line})
                continue
            lc_ = list(re.finditer(r"(?:면|경우)\s*,", line))   # 조건이 쉼표 둘 이상에 걸친 줄("…상태가 아니고, …15 이상이면, …")
            pspec = P.parse(line[:lc_[-1].end()] if lc_ else (line.split(",")[0] if "," in line else ""), hdr_) if ("," in line or hdr_) else None
            hflag = (len(pev), bool(hdr_) and not (pspec and pspec["gates"]) and pre_cond(hdr_),
                     pspec if pspec and pspec["per"] and not pspec["gates"] else None)
            n0_ = len(pev)
            spans_ = []   # 획득·소모로 읽은 구간: 같은 줄의 다른 부여("[호흡] 1 얻고 [침잠] 1 부여")는 이 구간 밖에서만 읽는다
            for rx, op in ((CONSUME_ALL_RE, "all"), (CONSUME_RE, "use"), (GAIN_RE, "gain"), (SELFCNT_RE, "gain"), (START_RE, "gain")):
                for m in rx.finditer(line):
                    spans_.append(m.span())
                    n = int(m.group(3)) if op == "use" else (None if op == "all" else int(m.group(m.lastindex)))
                    # "적중한 대상의 [X]를 3 소모": 대상 것 (2026-12-07 전에는 자기 소모)
                    tgt_ = op in ("use", "all") and re.search(r"(?:메인\s*)?(?:대상|타겟|적)(?:의|에게서|이 보유한)\s*$", line[:m.start()])
                    # "[진동 폭발]을 당하는 적이 [방어 레벨 감소] 2를 얻음": 주어가 적이면 대상이 얻는다 (2026-12-11 Gemini 대조)
                    tgt_ = tgt_ or (rx is GAIN_RE and re.search(r"(?:대상|타겟|적)이\s*$", line[:m.start()]))
                    pev.append({"ph": ph, "coin": None, "op": op, "who": "tg" if tgt_ else "me", "res": key(m.group(1)), "n": n, "line": line, "req": req, "once": once,
                                "cnt": rx in (SELFCNT_RE, CONSUME_RE, CONSUME_ALL_RE, GAIN_RE) and bool(m.group(2)), "spec": pspec if pspec and pspec["gates"] else None,
                                "lim": limit_of(line), "_at": m.start()})
            ps_ = pspec if pspec and pspec["gates"] else None
            if "[재장전]" in line:
                for r_, cap_ in ammo.items():
                    pev.append({"ph": ph, "coin": None, "op": "set", "who": "me", "res": r_, "n": cap_, "cnt": False, "raise": True,
                                "line": line, "req": req, "once": once, "spec": ps_, "lim": limit_of(line), "half": not ps_ and bool(COND_HEAD.search(line))})
            for m in GAIN0_RE.finditer(line):   # 숫자 없는 상태 획득: 1 로 올린다 (쌓지 않음)
                if m.group(1) in defs and key(m.group(1)) not in KW_V and not re.search(r"만큼\s*(?:다음 턴에\s*)?(?:자신(?:의|에게)\s*)?$", line[:m.start()]):   # "(식)만큼 [X] 얻음" 은 계산식 이벤트 몫
                    pev.append({"ph": ph, "coin": None, "op": "set", "who": "me", "res": key(m.group(1)), "n": 1, "cnt": False, "raise": True,
                                "line": line, "req": req, "once": once, "spec": ps_, "lim": limit_of(line),
                                "half": not ps_ and bool(COND_HEAD.search(line[:m.start()]))})
            if True:   # 획득·소모 구간과 겹치지 않는 부여만 (2026-12-11 전에는 획득이 한 줄에 있으면 부여를 통째로 버렸다: 10214 "[호흡] 1 얻고 [침잠] 1 부여")
                gm_ = list(GIVE_RE.finditer(line)) or ([m for m in GIVE1_RE.finditer(line) if not EXPR_RE.search(line)] if not spans_ else [])
                gm_ = [m for m in gm_ if not any(a_ < m.end() and m.start() < b_ for a_, b_ in spans_)]
                for m in gm_:   # 패시브의 부여 ("크리티컬 적중 시 [홍매화] 1 부여", 숫자 없으면 1)
                    if m.group(1) not in defs and key(m.group(1)) not in KW_V:
                        continue
                    pre_ = line[:m.start()]
                    if NEG_AFTER.search(line[m.end():]) or (SELF_EXCL.search(pre_) and not self_incl(pre_) and not re.search(r"(?:대상|타겟|적)(?:의|에게)\s*$", pre_)):
                        continue
                    # 주어 없는 "[X] 횟수 1 증가" 는 자기 자원이지만, 기본 키워드 5종(대상 키워드)은 대상 것 ("- [출혈] 2 부여, [출혈] 횟수 1 증가", 2026-12-07)
                    mine = bool(re.search(r"자신(?:의|에게)\s*$", pre_)) or (not re.search(r"(?:대상|타겟|적)(?:의|에게)\s*$", pre_) and m.group(0).endswith("증가")
                                                                          and key(m.group(1)) not in CD.ENEMY_KW)
                    pev.append({"ph": ph, "coin": None, "op": "give", "who": "me" if mine else "tg", "res": key(m.group(1)),
                                "n": int(m.group(3)) if m.re is GIVE_RE else 1, "cnt": m.re is GIVE_RE and bool(m.group(2)), "line": line, "req": req,
                                "once": once, "spec": ps_, "lim": limit_of(line), "half": not ps_ and bool(COND_HEAD.search(pre_))})
            for m in EXPR_RE.finditer(line):   # "[진동] 횟수만큼 [방어 레벨 증가] 얻음 (최대 5)"
                if "소모" in m.group(1) and "소모한" not in m.group(1):
                    continue
                subj = (m.group(2) or "").strip()
                # 주어 없는 "(식)만큼 [파열] 횟수 증가": 기본 키워드 5종(대상 키워드)의 증가는 대상 것
                mine = subj.startswith("자신") or (not subj and m.group(5) != "부여" and not (m.group(5) == "증가" and key(m.group(3)) in CD.ENEMY_KW))
                pev.append({"ph": ph, "coin": None, "op": "expr", "who": "me" if mine else "tg", "res": key(m.group(3)), "expr": m.group(1),
                            "cap": int(m.group(6)) if m.group(6) else None, "cnt": bool(m.group(4)), "req": req, "line": line, "P": P, "once": once,
                            "spec": ps_, "lim": limit_of(line)})
            for e_ in pev[n0_:]:
                at_ = e_.pop("_at", None)
                # 쉼표 없는 조건("[호흡] 횟수가 4 이상이면 [신속] 2를 얻음")이나 못 읽은 조건 아래 획득·소모: 스킬 줄과 같게
                # 앞 구절을 조건으로 읽고, 못 읽으면 절반 (2026-12-11 전에는 늘 냈다)
                if at_ is None or pspec or e_.get("spec") or e_.get("half") or not pre_cond(ev_trig_strip(line[:at_])):
                    continue
                sp2_ = P.parse(line[:at_].rstrip(" ,") + ",", hdr_)
                if sp2_ and sp2_["gates"]:
                    e_["spec"] = sp2_
                else:
                    e_["half"] = True
        if jx is not None and pjt_:
            _jf_tag(prules, pjt_[1], pjt_[0]), _jf_tag(pev, pjt_[2], pjt_[0])
        if phist:
            phist[-1][2], phist[-1][4] = len(prules), len(pev)
            link_alt(phist, prules, pev)
    if jx is not None:
        json_override(jx, prules, pev, defs, passive=True)
    mark_prob(pev)
    for b_ in ident.get("init_buffs") or ():   # 데이터 initBuffList: 이 버프를 가지고 전투 시작
        r_ = key(ID2NAME.get(b_["buff"], b_["buff"]))
        for n_, c_ in ((b_["stack"], False), (b_["turn"], True)):
            # 설명문의 "스테이지 첫 등장 시 [X] 횟수 10 증가" 와 데이터 시작 버프는 같은 것: 설명문 이벤트가 같은 양을 이미 주면 더하지 않는다
            if n_ and any(e.get("once") and e["op"] in ("gain", "set") and e["who"] == "me" and e["res"] == r_ and e.get("n") == n_
                          and bool(e.get("cnt")) == c_ and re.search(r"첫\s*등장|등장\s*시|가지고 시작|상시 적용\s*:.*보유", e["line"]) for e in pev):
                continue
            if n_ and (not c_ or r_ in dual or r_ in KW_V):
                pev.append({"ph": "전투 시작", "coin": None, "op": "gain", "who": "me", "res": r_, "n": n_, "cnt": c_, "req": None,
                            "line": f"(데이터) [{r_}] {'횟수 ' if c_ else ''}{n_} 가지고 시작", "once": True, "spec": None, "lim": None})
    for r_, cap_ in ammo.items():   # 특수 탄환은 가득 찬 채로 시작한다고 본다 (설명문에 "가지고 시작"·"상시 적용 … 보유" 줄이 없을 때, 가정)
        if not any(e["res"] == r_ and e["ph"] == "전투 시작" for e in pev):
            pev.append({"ph": "전투 시작", "coin": None, "op": "set", "who": "me", "res": r_, "n": cap_, "cnt": False, "raise": True,
                        "req": None, "line": f"(가정) [{r_}] 최댓값으로 시작", "once": True, "spec": None, "lim": None})
    for n_ in used:   # [앙갚음 대상]: "이전 턴에 아군에게 스킬로 가장 많이 피해를 준 대상에게 부여됨" -> 보스 한 명이면 2턴째부터 늘 대상에게
        if re.match(r"\s*-?\s*이전 턴에 아군에게[^/]*피해를 준 대상에게 부여", defs[n_]):
            pev.append({"ph": "턴 시작", "coin": None, "op": "set", "who": "tg", "res": key(n_), "n": 1, "cnt": False, "raise": True,
                        "req": None, "line": defs[n_][:40], "min_turn": 1})
    # 조건의 자원이 시뮬레이터 장부에 들어올 길이 없으면 (패시브 '상시' 효과, 다른 인격이 거는 상태 등) 0 으로 판정하지 않고 '해석 못 함'으로 돌린다
    for C in skills.values():
        C["calias"] = calias
        if calias:
            for e in C["events"]:
                if e["who"] == "me" and e["res"] == "Charge":
                    e["res"] = calias
            C["gained"] = {(c_, w_, calias if (w_ == "me" and r_ == "Charge") else r_) for c_, w_, r_ in C["gained"]}
            C["gained_st"] = {(c_, w_, calias if (w_ == "me" and r_ == "Charge") else r_, n_) for c_, w_, r_, n_ in C["gained_st"]}
    for e in pev if calias else ():
        if e["who"] == "me" and e["res"] == "Charge":
            e["res"] = calias
    amp_lines = set()
    for e in pev:
        if e["ph"] != "상시":
            continue
        l_ = e["line"]
        ma_ = GIVE_AMP_RE.search(l_)
        if ma_ and e["op"] in ("give", "gain", "set"):   # "[X], [Y] 부여량 +1": 내가 대상에게 X 를 줄 때마다 +1 (조건은 원래 줄의 판정)
            if l_ not in amp_lines:
                amp_lines.add(l_)
                for nm_ in re.findall(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", ma_.group(1)):
                    pev.append({**e, "ph": "부여량", "op": "amp", "who": "tg", "res": key(nm_), "n": int(ma_.group(2))})
            e["ph"] = "-"
            continue
        mh_ = HP_STEP.search(l_)
        if mh_:
            e["ph"], e["hp_step"] = "체력 감소", float(mh_.group(1))
            continue
        for rx_, ph_ in ALWAYS_PH:
            if rx_.search(l_):
                e["ph"] = "전투 시작" if ph_ == "등장" else ph_
                if ph_ == "등장":
                    e["once"] = True
                mt_ = TURN_LOSS.search(l_)
                if mt_:
                    e["turn_loss"] = int(mt_.group(1))
                break
        else:
            sp_ = e.get("spec")
            if sp_ and sp_.get("gates") and not sp_.get("per") and all(t[1][:1] == "@" for g in sp_["gates"] for t in g[0]):
                e["ph"] = "턴 시작"   # "자신의 체력이 50% 이하면, [초근성] 3 얻음": 상태 조건만이면 턴 시작에 판정
    fired = {"턴 시작", "전투 시작", "합", "피격·수비", "공격 종료", "턴 종료", "코인 적중", "스킬 사용", "출혈 발동",
             "흐트러짐", "버팀", "진동 폭발", "침잠 발동", "체력 감소"}
    sk_ev = [e for C in skills.values() for e in C["events"]]
    src = {"me": set(shared) | {"누적 소모 " + k_ for k_ in shared if "누적 소모 " + k_ in defs}, "tg": set()}   # [누적 소모 혈찬]: 공용 자원 자기 소모 누적
    # 데이터 initBuffList 0 으로 붙은 채 시작해 정적 데이터가 스스로 늘리는 계수기 ([시[始]] 턴 종료 1, 실행의 ZT): 장부에 들어올 길이 있다
    # (전에는 출처로 몰라 "자신의 [시[始]]당 크리티컬 피해량 +5%" 같은 규칙이 절반, 2026-12-11 Gemini 대조 이스마엘)
    src["me"] |= {key(ID2NAME.get(b_, b_)) for b_ in ident.get("init_zero") or () if any(n_ for _w, n_ in SELF_TICK.get(b_, ()))}
    M_ = MX.get(ident.get("id"))
    if M_ and getattr(M_, "OWNS", None):   # 스크립트가 직접 관리하는 자원: 설명문 이벤트로 또 얻지 않게 뺀다
        pev[:] = [e for e in pev if not (e["op"] in ("gain", "give", "set", "expr") and e["res"] in M_.OWNS)]
        for C in skills.values():
            C["events"] = [e for e in C["events"] if not (e["op"] in ("gain", "give", "set", "expr") and e["res"] in M_.OWNS)]
    if M_ and getattr(M_, "SOURCES", None):   # 메커니즘 스크립트가 장부에 넣는 자원
        for w_, rs_ in M_.SOURCES.items():
            src[w_] |= {key(r_) for r_ in rs_}
    for e in sk_ev + [e for e in pev if e["ph"] in fired | {"누적"}]:   # 특수 충전 자원은 위력(X)과 횟수(X#횟수)를 따로 본다
        if e["op"] in ("gain", "give", "expr", "set"):
            src[e["who"]].add(e["res"] + ("#횟수" if e["res"] in dual and e["cnt"] else ""))
        elif e["op"] in ("convert", "cumul"):
            src["me"].add(e["to"])
    for s in allsk:
        for b in s["buffs"]:
            k_ = key(ID2NAME.get(b["keyword"], b["keyword"]))
            t_ = b.get("target") or ""
            if "ExceptSelf" in t_:
                continue   # 자신을 뺀 아군에게만 주는 버프는 자기 장부가 아니다
            v_ = {k_ + "#횟수"} if k_ in dual and not b["potency"] else {k_}
            for w_ in (("me", "tg") if t_ == "Both" else ("tg",) if b["side"] == "enemy" or "Enemy" in t_ else ("me",)):
                src[w_] |= v_
    consumed = {e["res"] for e in sk_ev + pev if e["op"] in ("use", "all", "convert")}
    if M_ and getattr(M_, "USED", None):   # 스크립트가 "소모한 [X]" 값을 정하는 자원 (cx.spent 에 넣는다)
        consumed |= {key(r_) for r_ in M_.USED}

    def usable(spec):
        if not spec:
            return spec
        def ok(who, res, _cnt):
            if res in KW_V or res[:1] == "@":   # 기본 키워드와 상태 값은 늘 장부에 있다
                return True
            have = src["me"] | src["tg"]
            if who in ("used", "will") and (res not in consumed or not ({res, res + "#횟수"} & have)):
                return False
            if who in src and (res + "#횟수" if res in dual and _cnt else res) not in src[who]:
                return False
            return True
        for c in spec["gates"] + ([spec["per"]] if spec["per"] else []):
            # "[X] 또는 [Y]" (max) 는 하나라도 들어올 길이 있으면 판정할 수 있다
            # "[X] 또는 [Y]" (max)·갈래 중 하나 (any)는 하나라도 들어올 길이 있으면 판정할 수 있다.
            # "[진동]과 [무두질된 죄수]의 합" (sum)도 한 항이라도 들어오면 나머지를 0 으로 둔 하한으로 판정한다
            if not (any if c[1] in ("max", "any", "sum") else all)(ok(*t) for t in c[0]):
                return None
        return spec

    for C in skills.values():
        for r in C["rules"]:
            if "spec" in r and not usable(r["spec"]):
                del r["spec"]
                r["half"] = True
                C["unparsed"] += r["val"] / C["total"] if C["total"] else 0.0
            if "xdmg" in r and not r.get("half"):   # 계산식이 읽는 자원도 장부에 들어올 길이 있어야 (5차)
                ts_ = C["parser"].terms(r["xdmg"]) or []
                if (ts_ and not usable({"gates": [(ts_, "sum", "ge", 1.0, 0.0)], "per": None})) or (r.get("xspec") and not usable(r["xspec"])):
                    r["half"] = True
                    C["unparsed"] += r["val"] / C["total"] if C["total"] else 0.0
        for e in C["events"]:
            if e.get("spec") and not usable(e["spec"]):
                e["spec"] = None
                e["half"] = True   # 조건 자원이 장부에 들어올 길이 없음: 무조건도 0 도 아니라 절반
        C["usable"] = usable
    for r in prules:
        if "spec" in r and not usable(r["spec"]):
            del r["spec"]
            r["half"] = True
    for e in pev:
        if e.get("spec") and not usable(e["spec"]):
            e["spec"] = None
            e["half"] = True
    # 다른 인격 이름이 걸린 줄("약지 야수파 도슨트 로쟈의 '크리틱' 스킬 코인 시작 시, … [결점 보완] 얻음"): 그 인격이 같은 편성에 있어야 하는
    # 효과라 혼자 도는 시뮬에서는 무조건이 아니라 절반 (전투 인원 조건 줄과 같은 처리, 2026-12-11 Gemini 대조 10515)
    others_ = [n_ for i_, n_ in ID_TITLE.items() if i_ != ident.get("id") and n_ not in (ID_TITLE.get(ident.get("id")) or "")]
    if others_:
        for e in [e for C in skills.values() for e in C["events"]] + pev:
            if not e.get("spec") and not e.get("half") and any(n_ in e["line"] for n_ in others_):
                e["half"] = True
    for C in skills.values():
        C["prules"] = prules
        C["tbm"] = tbm
        for w_ in C["weight"]:
            if w_["spec"] and not usable(w_["spec"]):
                w_["spec"], w_["half"] = None, True
    return skills, pev, caps, shared, byname, deffx, dual


DEF_SKIP = ("턴 종료", "받는", "피격", "턴 시작", "사망", "흐트러짐", "회복", "보호막", "아군", "적에게", "대상의", "방어 레벨")


def def_effects(defs, used):
    """자원 정의문에서 '보유하는 동안' 붙는 자기 강화 효과를 읽는다 (위력·피해량·공격 레벨)."""
    out = []
    for name in used:
        if key(name) in KW_V:
            continue
        segs, sub = [], False
        for part in split_outside(defs[name], r"\s*/\s*|\n"):
            p_ = part.strip()
            if re.search(r"[‘'][^’']+[’']\s*에\s*아래 효과", p_):   # "‘타오르는 일격’에 아래 효과 추가 / · 피해량 +100%": 그 스킬 몫이라 뺀다
                sub = True
                continue
            if p_.startswith("-"):
                sub = False
            if not sub:
                segs += re.split(r"·|•", p_)
        for seg in segs:
            if "방어 레벨" in seg and not any(w in seg for w in DEF_SKIP if w != "방어 레벨"):
                # "공격 레벨 +3, 방어 레벨 +3": 방어 레벨 마디만 빼고 같은 마디의 공격 레벨은 읽는다 (2026-12-07 전에는 통째로 버림)
                seg = ", ".join(x for x in seg.split(",") if "방어 레벨" not in x)
            if not seg.strip() or any(w in seg for w in DEF_SKIP):
                continue
            slots = {int(x) for x in re.findall(r"스킬 (\d)", seg)} or None
            pm_ = re.search(r"(?:수치|스택)?\s*(\d+)\s*당", seg)   # "수치 5당 …": 5 단위로 한 단계
            per = "수치당" in seg or "스택당" in seg or bool(pm_)
            rf_ = re.search(r"(?:자신의\s*)?\[?([가-힣][가-힣 ]*?)\]?\s*(위력|횟수)?\s*\d+\s*당", seg)   # "자신의 호흡 위력 3당": 다른 자원 기준
            ref = None
            if rf_ and rf_.group(1).strip() not in ("수치", "스택") and (rf_.group(1).strip() in defs or rf_.group(1).strip() in KW):
                ref = (key(rf_.group(1).strip()), rf_.group(2) == "횟수")
            th_ = re.search(r"수치(?:가|이)\s*(\d+)\s*(?:이상이)?\s*면", seg)   # "수치가 5면, …": 문턱
            mod = build.parse_mods([seg])
            lv = re.search(r"공격 레벨\s*(?:\+\s*)?(\d+)\s*(?:증가)?", seg)
            dm = re.search(r"(\d+)\s*당\s*피해량 증가\s*(\d+)[^(]*(?:\(최대 (\d+)\))?", seg)
            fx = {"res": key(name), "slots": slots, "per": per, "mod": mod, "lvl": int(lv.group(1)) if lv and "감소" not in seg else 0, "seg": seg,
                  "pstep": max(1, int(pm_.group(1))) if pm_ else 1, "ref": ref, "min": int(th_.group(1)) if th_ and not per else 0,
                  "nocap": per and "최대" not in seg}
            if dm:   # "N당 피해량 증가 M (최대 K)": 피해량 증가 1 = +10%
                fx.update(per=False, step=int(dm.group(1)), dmg_step=int(dm.group(2)) * 0.1, dmg_cap=(int(dm.group(3)) * 0.1 if dm.group(3) else 9))
            if any(mod.values()) or fx["lvl"] or dm:
                m_ = re.search(r"\+\s*(\d+(?:\.\d+)?)", seg)
                fx["unit"] = float(m_.group(1)) if m_ else 0
                out.append(fx)
    return out


STD_SELF = {"공격 위력 증가": "final", "공격 레벨 증가": "lvl", "피해량 증가": "dmg", "합 위력 증가": "clash"}
_ONE_TURN = {}


def one_turn(defs):
    """'이번 턴 동안' 효과(공격 위력 증가, 취약, 방어 레벨 감소 같은 한 턴짜리)는 턴이 끝나면 사라진다."""
    k = id(defs)
    if k not in _ONE_TURN:
        # "이번 턴 동안 …", "한 턴 동안 …"(크리티컬 피해량 증가), 공용 합 위력 증가·감소 ("합 진행 시, 합 위력이 수치만큼": 다음 턴에 얻어 그 턴에만 쓰는 버프)
        vol = set(VOLATILE)
        if getattr(defs, "_ident", None) is not None:   # 인격별 정의문 사전: 바꾼 이름은 그 버프 id 의 buffClass 로 (2026-12-21)
            for n in IDENT_DEF_IDS.get(defs._ident, {}):
                (vol.add if is_volatile(n, defs) else vol.discard)(key(n))
        _ONE_TURN[k] = {key(n) for n, d in defs.items() if re.match(r"(?:이번|한) 턴 동안|합 진행 시, 합 위력이 수치만큼", d)} | vol | {"보호막"}
    return _ONE_TURN[k]


# 패시브 "턴 종료 시 자신의 [찢어진 추억]을 전부 제거하고 다음 턴에 제거한 수치만큼 [찢어진 추억]을 얻음": 그대로 이어지는 자원이라 한 턴짜리에서 뺀다
# (2026-12-23. 12/21 에 VolatileBuff 를 정적 데이터대로 지우면서 이 이월까지 사라져 10113 흉탄 이상이 추억을 하나도 못 모았다)
CARRY_RE = re.compile(r"\[([^\[\]]+)\]\s*(?:을|를)?\s*전부 제거하고,?\s*다음 턴에 제거한 수치만큼 \[\1\]")
_LIFE = {}
LIFE_GAIN = re.compile(r"^턴 (종료|시작)\s*시\s*,?\s*((?:다음 턴에\s*)?(?:수치\s*(\d+)\s*당\s*,?\s*)?(?:다음 턴에\s*)?)\[?([가-힣][가-힣 ]*?)\]?\s*(?:을|를)?\s*(\d+)(?:\s*,\s*[가-힣 ]+?\s*\d+)*\s*(?:을|를)?\s*(?:얻|획득)"
                       r"(?:[^(]*\(최대\s*(\d+)\))?")
LIFE_DEC = re.compile(r"^턴 종료\s*(?:시|후)\s*,?\s*(?:수치|횟수|위력)?\s*(\d+)\s*감소\s*\.?$")
LIFE_GONE = re.compile(r"^턴 종료\s*(?:시|후)\s*,?\s*(?:이 (?:효과|버프)\s*)?(?:효과\s*)?(?:소멸|사라짐|제거됨)\s*\.?$|(?:얻|획득)고,?\s*(?:이 효과|사라짐|소멸)")


def def_life(defs):
    """보유 자원 정의문의 턴 시작·종료 효과 (자신의 고유 자원에만 적용):
    "턴 종료 시 다음 턴에 신속을 5 얻음", "턴 시작 시 수치 1당, 호흡 1 얻음", "턴 종료 시 1 감소", "턴 종료 시 소멸".
    조건이 붙은 구절("수치가 4 이상이면", "없으면")과 보호막은 읽지 않는다. 자원 이름 -> {"start": [...], "end": [...]}."""
    k_ = id(defs)
    if k_ in _LIFE:
        return _LIFE[k_]
    out = {}
    for name, d in defs.items():
        r = {"start": [], "end": [], "use": [], "after": []}
        for part in split_outside(d, r"\s*/\s*|\n"):
            part = part.strip().lstrip("-·").strip()
            part = re.sub(r"^전투 (종료|시작)\s*시", r"턴 \1 시", part)   # 정의문의 "전투 종료 시" = 그 턴의 전투가 끝날 때
            part = re.sub(r"\s*\(턴당 \d+회\)\s*$", "", part)   # 시뮬은 한 턴에 스킬 하나라 턴당 횟수 제한은 걸리지 않는다
            # "기본 공격 스킬 사용시 대상에게 파열이 있으면, 호흡 5 얻음", "기본 공격 스킬 사용시 호흡 2, 호흡 횟수 1 얻음"
            if re.match(r"^(?:기본 공격 |공격 )?(?:스킬|공격) 종료\s*(?:시|후)\s*,?\s*(?:이 효과\s*)?(?:소멸|사라짐)\s*\.?$", part):
                r["after"].append(("gone",))   # "스킬 종료 시 소멸": 그 스킬에만 붙는 자원
                continue
            mu = re.match(r"^(?:기본 공격 |공격 )?스킬 사용\s*시,?\s*(?:(대상|자신)에게\s*\[?([가-힣 ]+?)\]?(?:이|가)\s*있으면,?\s*)?(다음 턴에\s*)?(.*)$", part)
            if mu and re.search(r"얻|증가", mu.group(4)) and not re.search(r"\(|보호막|없음|각 아군", mu.group(4)):
                for it in re.finditer(r"(?:자신의\s*)?\[?([가-힣][가-힣 ]*?)\]?\s*(위력|횟수)?\s*(\d+)", mu.group(4)):
                    nm_ = it.group(1).strip()
                    if (nm_ in defs or nm_ in KW) and key(nm_) != key(name):
                        r["use"].append(("gain", key(nm_), int(it.group(3)), None, None, bool(mu.group(3)), it.group(2) == "횟수",
                                         (mu.group(1), key(mu.group(2).strip())) if mu.group(1) else None))
                continue
            if not part.startswith("턴") or re.search(r"이면|없으면|있으면|라면|했으면|경우|때|보호막|{", part):
                continue
            # 여러 항목: "턴 종료 시, 다음 턴에 호흡 3 얻음, 호흡 횟수 2 증가", "턴 종료 시, 호흡 위력 3, 호흡 횟수 1 얻고 …"
            mm = re.match(r"^턴 (종료|시작)\s*시\s*,?\s*(다음 턴에\s*)?(.*)$", part)
            items = []
            if mm and "당" not in mm.group(3):
                seg = mm.group(3)
                for it in re.finditer(r"\[?([가-힣][가-힣 ]*?)\]?\s*(위력|횟수)?\s*(\d+)\s*(?:을|를)?\s*(얻|증가|획득)?", seg):
                    nm_ = it.group(1).strip()
                    if (nm_ in defs or nm_ in KW) and key(nm_) != key(name):
                        items.append((nm_, it.group(2) == "횟수", int(it.group(3))))
                if not re.search(r"얻|증가|획득", seg):
                    items = []
            if len(items) > 1 or (items and items[0][1]):
                for nm_, is_cnt, n_ in items:
                    r["start" if mm.group(1) == "시작" else "end"].append(("gain", key(nm_), n_, None, None, bool(mm.group(2)), is_cnt))
                m = None
            else:
                m = LIFE_GAIN.search(part)
            g_ = m.group(4).strip() if m else ""
            if m and (g_ in defs or g_ in KW) and key(g_) != key(name):
                r["start" if m.group(1) == "시작" else "end"].append(
                    ("gain", key(g_), int(m.group(5)), int(m.group(3)) if m.group(3) else None,
                     int(m.group(6)) if m.group(6) else None, "다음 턴" in m.group(2)))
            m = LIFE_DEC.search(part)
            if m:
                r["end"].append(("dec", int(m.group(1))))
            m = re.search(r"^턴 종료\s*시\s*,?\s*수치\s*(\d+)\s*증가\s*\.?$", part)
            if m:
                r["end"].append(("inc", int(m.group(1))))
            else:   # "턴 시작 시, 3 얻음", "턴 시작 시 1 증가", "턴 종료 시 10 증가": 자기 수치 (2026-12-07 전에는 빠짐, 메커니즘 스크립트 자원은 건너뜀)
                m = re.search(r"^턴 (시작|종료)\s*시\s*,?\s*(?:수치\s*)?(\d+)\s*(?:을|를)?\s*(?:얻음|증가|획득)\s*\.?$", part)
                if m:
                    r["start" if m.group(1) == "시작" else "end"].append(("inc0", int(m.group(2))))
            if LIFE_GONE.search(part):
                r["end"].append(("gone",))
        static_life(name, defs, r)
        if r["start"] or r["end"] or r["use"] or r["after"]:
            out[key(name)] = r
    _LIFE[k_] = out
    return out


STATIC_GONE = ("LoseAllStackOnRoundEnd", "LoseAllStackOnBattleEnd", "DestroyOnRoundEnd")
STATIC_GIVE = {"GiveBuffOnRoundStart": "start", "GiveBuffOnRoundEnd": "end", "GiveBuffOnRSPerStack": "start"}


def static_life(name, defs, r):
    """정의문 해석이 놓친 턴 종료 감소·소멸과 턴 시작·종료 부여를 그 정의문의 원본 버프 정적 데이터에서 더한다 (2026-12-21 V5).
    - LoseStackOnRoundEnd N -> ("dec", N), LoseStackOnRoundEndByRatio r -> ("ratio", r) (수치 x (1 - r), 소수점 버림), LoseAll…/Destroy…OnRoundEnd -> ("gone",)
      ([르누아르 우스티드 원단 코트] '…보호막 얻고 수치 1 감소', [뜻에 따라, 베겠습니다.], [못] '절반으로 감소'). 정의문이 이미 감소·소멸을 내면 그것만.
    - GiveBuffOnRoundStart/End·GiveBuffOnRSPerStack 이 다른 자원 Y 를 자신에게 주면 ("gain", Y …): stack/turn 이 -1 이면 보유 수치만큼
      ([못] 턴 시작 출혈 1·횟수 +수치, 쐐기 표식 '자신의 진동 횟수 1 증가', [라브젝트] '자신의 출혈 횟수 1 증가', [사중구활] '수치 1 당 공격 레벨 증가 1').
      자기 자신을 주는 계수기는 SELF_TICK 몫. 같은 때 Y 를 얻는 정의문 항목이 이미 있으면 더하지 않는다.
    정적에서 더한 항목은 끝에 "static" 표시: 메커니즘 스크립트가 맡은 자원이면 life_tick 이 건너뛴다 (sskip)."""
    st = buff_static(name, defs)
    if not st:
        return
    for a in st.get("list") or []:
        ab, v = a.get("ability") or "", a.get("value")
        has_end = any(x[0] in ("dec", "gone", "ratio") for x in r["end"])
        if ab in STATIC_GONE and not has_end:
            r["end"].append(("gone", "static"))
        elif ab == "LoseStackOnRoundEnd" and v and not has_end:
            r["end"].append(("dec", int(v), "static"))
        elif ab == "LoseStackOnRoundEndByRatio" and v and not has_end:
            r["end"].append(("ratio", float(v), "static"))
        elif ab in STATIC_GIVE:
            bd = a.get("buffData") or {}
            y = bd.get("buffKeyword")
            if not y or y == st.get("id") or (bd.get("target") or "Self") != "Self":
                continue
            ynm = ID2NAME.get(y)
            if not ynm or not (ynm in defs or ynm in KW):
                continue
            yk, when = key(ynm), STATIC_GIVE[ab]
            if any(x[0] == "gain" and x[1] == yk for x in r[when]):
                continue
            per = int(v) if ab == "GiveBuffOnRSPerStack" and v else None
            mul = 1 if per else (v or 1)

            def amt(x):   # (양, 몇 당): -1 은 보유 수치만큼
                x = x or 0
                return (1, 1) if x < 0 else (int(x * mul), per)
            (pn, pp), (cn, cp) = amt(bd.get("stack")), amt(bd.get("turn"))
            if pn or cn:
                r[when].append(("gain", yk, pn, pp, bd.get("limit") or None, bool(bd.get("activeRound")), False, None, "static", cn, cp))


PROB_RE = re.compile(r"(?<!당 )(?<!당)(\d+)\s*%\s*확률로")
CHOICE_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:횟수\s*)?\d+\s*(?:을|를)?\s*(?:부여|얻음|얻고|증가)?\s*또는\s*(?:자신(?:의|에게)\s*|대상(?:의|에게)\s*)?"
                       r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:횟수\s*)?\d+")
# "[출혈] 2회 발동", "대상의 [화상] 발동. 대상의 [화상] 횟수 1 감소" (횟수 없으면 1회). "발동 시·발동할 때" 같은 조건은 아니다
TRIG_RE = re.compile(r"(?:대상의\s*)?\[(출혈|화상)\]\s*(?:(\d+)\s*회\s*)?발동(?!\s*(?:시|할|하|한|된|되|횟수|때|여부|으로|로|했|하였))")


def mark_prob(evs):
    """"공격 적중 시 50% 확률로 출혈 1 부여": 확률 하나만 있는 줄의 이벤트는 그 확률로 낸다 (2026-12-07 전에는 늘).
    재사용 확률(reuse.py 몫)·'공명 당 25% 확률'·확률이 둘인 줄("30% 확률로 A를, 70% 확률로 B를")은 그대로."""
    for e in evs:
        ms_ = PROB_RE.findall(e["line"])
        if len(ms_) == 1 and "재사용" not in e["line"] and not re.search(r"당\s*\d+\s*%\s*확률", e["line"]):
            e["prob"] = int(ms_[0]) / 100
        # "[화상] 1 또는 [진동] 1 부여", "[침잠] 1 부여 또는 [호흡] 1 얻음": 둘 중 하나라 각각 절반 (2026-12-11 전에는 둘 다 냈다)
        if e.get("op") in ("give", "gain", "expr") and not e.get("prob") and "또는" in e["line"]:
            for m_ in CHOICE_RE.finditer(e["line"]):
                if e["res"] in (key(m_.group(1)), key(m_.group(2))):
                    e["prob"] = 0.5
                    break


_TGFX = {}
SINS_KR = ("분노", "색욕", "나태", "탐식", "우울", "오만", "질투")


def tg_state_fx(defs):
    """대상에게 건 고유 상태의 정의: "받는 피해량 +20%", "수치 1당 르루주 소속 인격에게 받는 피해량 +2% (최대 10%)",
    "약지 소속 인격에게 받는 피해량 +(수치 x 2.5)%", "탐식 속성, 우울 속성 스킬로 피격 시 받는 피해량 +10%", "정신력이 없는 대상이면, 합 위력 -1".
    이름 -> [{kind: dmg|clash, v, step, mul, cap, sin, atk, assoc, who}] (2026-12-07 전에는 표준 상태(취약 등)만 셌다).
    표준 상태(취약·속성 취약)는 std_bonus 몫, 사기 저하·패닉·특수 진동·크리티컬·다른 자원 기준 꼴은 모형 밖."""
    k_ = id(defs)
    if k_ in _TGFX:
        return _TGFX[k_]
    out = {}
    for name, d in defs.items():
        if key(name) in KW_V or name in STD_SELF or "{0}" in d or name.endswith("취약"):
            continue
        fx = []
        for seg in split_outside(d, r"\s*/\s*|\n"):
            seg = seg.strip().lstrip("-·•").strip()
            if re.search(r"아군|크리티컬|흐트러짐|사기\s*저하|패닉|자신의 받는|수비 스킬|출혈당|침잠과|진동 위력|주살|감소\s*\(|만큼 감소|% 감소|대신", seg):
                continue
            # "시선 1당 료슈에게 받는 피해량과 료슈에게 가하는 피해량 +10%" 처럼 받는·가하는 피해를 한 번에 쓴 꼴도 (2026-12-07)
            m = re.search(r"받는 피해(?:량)?(?:과\s*[^+%]*?피해량)?\s*\+\s*(?:\(\s*수치\s*[x×]\s*(\d+(?:\.\d+)?)\s*\)|(\d+(?:\.\d+)?))\s*%", seg)
            mc = None if m else re.search(r"(?:정신력이 없는 대상이면,?\s*)?합 위력\s*-\s*(\d+)$", seg)
            if not (m or mc):
                continue
            kwe_ = re.search(r"(출혈|파열|진동|화상|침잠) 효과로 받는 피해", seg)
            if kwe_ and m:   # "[파열] 효과로 받는 피해량 +10%" ([파주]): 그 키워드 피해에만 (2026-12-11, 전에는 직접 피해에 붙었다)
                fx.append({"kind": "kw", "kw": KW[kwe_.group(1)], "v": float(m.group(2) or 0) / 100, "mul": None, "step": None, "cap": None,
                           "sin": None, "atk": None, "assoc": None, "who": None})
                continue
            if mc and not re.match(r"^(?:정신력이 없는 대상이면,?\s*)?합 위력", seg):
                continue
            f = {"kind": "dmg" if m else "clash", "v": float(m.group(2) or 0) / 100 if m else float(mc.group(1)),
                 "mul": float(m.group(1)) / 100 if m and m.group(1) else None, "step": None, "cap": None, "sin": None, "atk": None, "assoc": None, "who": None}
            ps_ = re.search(r"(?:수치|" + re.escape(name) + r")\s*(\d+)\s*당", seg)
            if ps_:
                f["step"] = int(ps_.group(1))
            cp_ = re.search(r"최대\s*(\d+(?:\.\d+)?)\s*%", seg)
            if cp_:
                f["cap"] = float(cp_.group(1)) / 100
            pre_ = seg[:(m or mc).start()]
            sins_ = [x for x in SINS_KR if x in pre_]
            if sins_:
                f["sin"] = set(sins_)
            atk_ = [x for x in ("참격", "관통", "타격") if x in pre_]
            if atk_:
                f["atk"] = set(atk_)
            as_ = re.search(r"([^\s,]+(?:\s[^\s,]+)?) 소속(?: 인격| 적)?에게", pre_)   # "중지 소속 적에게" ([복수 대상], 2026-12-23)
            kid_ = re.findall(r"(출혈|파열|진동|화상|침잠|호흡|충전) 인격", pre_)
            if kid_ and re.search(r"인격(?:\s*또는\s*\S+ 인격)*에게", pre_):
                f["kwid"] = set(kid_)   # "파열 인격 또는 호흡 인격에게 받는 피해량 +10%": 키워드 인격이면 (2026-12-11, 전에는 이름 조건으로 읽혀 안 켜졌다)
            elif as_:
                f["assoc"] = as_.group(1).split()[-1]
            elif re.search(r"[가-힣]+(?:에게|의 공격에|의 ‘)", pre_) and not re.search(r"(?:기본\s*(?:공격\s*)?)?스킬로|속성", pre_):
                f["who"] = re.sub(r"^.*?\d+\s*당\s*", "", re.sub(r"\s*(?:에게|의 공격에).*$", "", re.split(r"[.,]\s+", pre_)[-1])).strip()   # "거미집 엄지 아비 로쟈에게", "돈키호테의 공격에" (앞 문장·"시선 1당"은 뺀다)
            elif re.search(r"[가-힣]+에게\s*기본", pre_):
                f["who"] = re.sub(r"에게.*$", "", pre_).strip()
            elif re.search(r"[가-힣]+의 기본 공격 스킬로\s*$", pre_):   # "거미집의 검 료슈의 기본 공격 스킬로 받는 피해 +5%" ([잔영], 2026-12-23)
                f["who"] = re.sub(r"의 기본 공격 스킬로\s*$", "", pre_).strip()
            fx.append(f)
        if fx:
            out[key(name)] = fx
    _TGFX[k_] = out
    return out


def tg_kw_bonus(fxs, tg, kw):
    """대상이 가진 고유 상태의 "[파열] 효과로 받는 피해량 +N%" (키워드 피해 배율에 더할 몫)."""
    return sum(f["v"] for k, lst in fxs.items() if tg.get(k) for f in lst if f["kind"] == "kw" and f["kw"] == kw)


def tg_bonus(fxs, ident, s, tg, mres=()):
    """대상이 가진 고유 상태가 이 인격의 이 스킬에 주는 (받는 피해량 몫, 적 합 위력 감소)."""
    dmg = clash = 0.0
    for k, lst in fxs.items():
        have = tg.get(k)
        if not have or k in mres:
            continue
        for f in lst:
            if f["sin"] and s.get("sin_kr") not in f["sin"]:
                continue
            if f["atk"] and s.get("atk_type_kr") not in f["atk"]:
                continue
            if f["assoc"] and not any(f["assoc"] in a for a in ident.get("associations_kr") or ()):
                continue
            if f["who"] and not all(w in (ident.get("title_kr", "") + " " + ident.get("sinner_kr", "")) for w in f["who"].split()[-2:]):
                continue
            if f.get("kwid") and not f["kwid"] & set(ident.get("keywords_kr") or ()):
                continue
            if f["kind"] == "kw":
                continue   # 키워드 피해 몫은 tg_kw_bonus
            if f["kind"] == "clash":
                clash += f["v"]
                continue
            v = have * f["mul"] if f["mul"] else (have // f["step"]) * f["v"] if f["step"] else f["v"]
            dmg += min(v, f["cap"]) if f["cap"] else v
    return dmg, clash


def team_taken(tg, fxs, mix, skip=(), own=0, me=None):
    """지금 대상 상태가 팀원 한 명의 직접 피해를 늘리는 비율 (2026-12-23 팀 기여). 표준 취약·내성 약화·방어 레벨 감소와 고유 상태 정의의 '받는 피해량'.
    속성·공격 유형 조건은 같은 키워드 덱의 편성 스킬 비중 mix (TEAM_MIX) 만큼, "X 소속에게" 는 인격 me 가 데려올 그 소속 아군 비율만큼
    (소속 아군 가정 모드, pipeline/team.py: 쓸만한 아군 = 종합 A 이상, 혼자 = 0), 키워드 인격 조건은 모두, 한 인격만 가리키는 상태는 0. skip: 방어 레벨 감소를 스크립트가 표준 상태로 옮겨 적는 자원, own: 스크립트가 자기 스킬 동안만 얹은 [방어 레벨 감소]."""
    dmg, lvl = 0.0, -float(own)
    for k in tg.st:
        v = tg.get(k)
        if k in DEF_DOWN and k not in skip:
            lvl += int(v * DEF_DOWN[k])
        if k == "취약":
            dmg += min(v, 10) * 0.1
        elif k.endswith(" 취약"):
            dmg += min(v, 10) * 0.1 * mix.get(k[:-3], 0)
        elif k.endswith(" 내성 약화"):
            dmg += v * 0.1 * mix.get(k[:-6], 0)
        for f in fxs.get(k, ()):
            if f["kind"] != "dmg" or f["who"]:
                continue
            x = v * f["mul"] if f["mul"] else (v // f["step"]) * f["v"] if f["step"] else f["v"]
            x = min(x, f["cap"]) if f["cap"] else x
            for c in ("sin", "atk"):
                if f[c]:
                    x *= sum(mix.get(n, 0) for n in f[c])
            if f["assoc"]:
                x *= min(TEAM_N, TM.allies(me, f["assoc"], max(0, ASSOC_N.get(f["assoc"], 1) - 1))) / TEAM_N
            dmg += x
    return (1 + dmg) * (1 + lvl / (lvl + 25)) - 1


PLAIN_GIVE = re.compile(r"GiveBuffOn(?:Use|SucceedAttack(?:Head)?|EndSkill|WinDuel|BeforeAttack|StartDuel)")   # 계산식 꼬리 없는 고정 부여 스크립트


def buff_at(b, when):
    """데이터 스킬 단위 부여의 시점 (2026-12-07 전에는 OnUse·WinDuel·LoseDuel 만 냈다). 처치·버림·연계·나눗셈 꼴은 모형 밖."""
    sc = b["script"]
    if re.search(r"Kill|Discard|Div_|LinkUnit|Scarlet|Counter|baseNo|NoGive", sc):
        return False
    if when == "use":
        return "OnUse" in sc or "BattleStart" in sc or "StartTurn" in sc
    if when == "duel":
        return "StartDuel" in sc
    if when == "before":
        return "BeforeAttack" in sc
    if when == "end":
        return bool(re.search(r"EndSkill|OnEndAttack|EndAttack|OnSucceedAttack|OnSuccedAttack", sc))
    return False


_STAGE = {}


def stages(defs):
    """단계 자원: "[경혈]이 10 이상이면, 경혈 II로 전환됨" -> {경혈: [(10, 경혈 II), (20, 경혈 III)]}. 시뮬은 한 이름으로 쌓고 단계 정의를 수치로 고른다."""
    k_ = id(defs)
    if k_ not in _STAGE:
        out = {}
        for name, d in defs.items():
            st_ = []
            for m in re.finditer(re.escape(name) + r"\s*(?:이|가)\s*(\d+)\s*이상이면,?\s*" + re.escape(name) + r"\s*(II|III|IV)\s*(?:로|으로)\s*전환", d):
                if f"{name} {m.group(2)}" in defs:
                    st_.append((int(m.group(1)), key(f"{name} {m.group(2)}")))
            if st_:
                out[key(name)] = sorted(set(st_))
        _STAGE[k_] = out
    return _STAGE[k_]


_DEFUNB = {}


def def_unb(defs):
    """정의가 주는 파괴 불가 코인: "모든 기본 공격 스킬이 파괴 불가 코인으로 변경됨", "수치가 25 이상이면, … 모든 코인이 파괴 불가 코인이 됨".
    이름 -> 그 수치 이상일 때 (2026-12-07 전에는 스킬·패시브 설명문만 읽었다). 특정 스킬·가장 왼쪽 슬롯·맥동만큼·대상 조건 꼴은 모형 밖."""
    k_ = id(defs)
    if k_ not in _DEFUNB:
        out = {}
        for name, d in defs.items():
            for seg in split_outside(d, r"\s*/\s*|\n"):
                seg = seg.strip()
                if seg.startswith("·") or not re.search(r"(?:모든|사용하는 기본 공격 스킬의)\s*(?:기본\s*(?:공격\s*)?)?(?:스킬(?:의|이)?\s*)?(?:코인)?(?:이|가)?\s*(?:스킬 효과를 무시하고\s*)?파괴 불가 코인", seg):
                    continue
                if re.search(r"가장 왼쪽|만큼|메인 공격 대상|최솟값이거나|도 파괴 가능", seg):
                    continue
                m = re.search(r"수치가\s*(\d+)\s*(?:이상이면|일\s*경우|이면)", seg)
                out[key(name)] = int(m.group(1)) if m else 1
        _DEFUNB[k_] = out
    return _DEFUNB[k_]


STAGE = {}   # run_identity 가 채운다 (stages(defs))


def life_tick(life, u, when, skip=(), other=None, mskip=(), sskip=()):
    """턴 시작·종료(·스킬 사용)에 보유 자원의 정의 효과를 낸다 (얻기 먼저, 감소·소멸은 그 뒤). other: 조건 "대상에게 X가 있으면"의 대상.
    단계 자원은 수치에 맞는 단계(X II/III) 정의의 효과를 낸다. mskip: 메커니즘 스크립트가 맡은 자원 (새로 읽은 정의 효과는 건너뜀).
    sskip: 메커니즘 스크립트가 맡은 자원 — 정적 데이터에서 더한 항목(static_life, 끝이 "static")은 자신·대상 모두 건너뛴다."""
    for k in [k for k in u.st if (k in life or k in STAGE) and k not in skip]:
        have = u.get(k)
        lk = k
        if k in STAGE and k not in mskip:
            for thr_, nm_ in STAGE[k]:
                if have >= thr_:
                    lk = nm_
        if lk not in life:
            continue
        acts = [a for a in life[lk][when] if not (a[0] == "inc0" and k in mskip) and not (k in sskip and "static" in a)]
        for a in acts:
            if len(a) > 7 and a[7]:
                w_ = other if a[7][0] == "대상" else u
                if w_ is None or not w_.get(a[7][1]):
                    continue
            if a[0] == "gain" and have:
                n = a[2] * (have // a[3]) if a[3] else a[2]
                n = min(n, a[4]) if a[4] else n
                if len(a) > 9:   # 정적 부여 (static_life): 위력과 횟수를 한 번에 ([못]: 출혈 1, 횟수 +수치)
                    c = a[9] * (have // a[10]) if a[10] else a[9]
                    if n or c:
                        u.add(a[1], n, c, a[5])
                elif n:
                    u.add(a[1], 0 if a[6:] and a[6] else n, n if a[6:] and a[6] else 0, a[5])
        for a in acts:
            if k not in u.st:
                break
            if a[0] == "gone":
                u.st.pop(k, None)
            elif a[0] in ("inc", "inc0") and k not in KW_V and k not in u.dual:
                u.add(k, a[1])
            elif a[0] == "dec" and k not in u.dual and k != "Charge" and k not in KW_V and not k.startswith("진동 - "):
                # 특수 진동 정의의 "턴 종료 후 횟수 1 감소" 는 [진동] 자체의 감소(턴 종료에 따로 뺌)다. 표식은 [진동]이 사라질 때 같이 사라진다
                # (2026-12-11 Gemini 대조: 전에는 표식 수치 1 을 빼서 첫 턴 종료에 사라졌다)
                v = u.st[k]
                v[0] -= a[1]
                if v[0] <= 0:
                    u.st.pop(k, None)
            elif a[0] == "ratio" and k not in u.dual and k != "Charge" and k not in KW_V and not k.startswith("진동 - "):
                v = u.st[k]   # 정적 LoseStackOnRoundEndByRatio: "턴 종료 시 수치가 절반으로 감소 (소수점 버림)"
                v[0] = int(v[0] * (1 - a[1]))
                if v[0] <= 0:
                    u.st.pop(k, None)


def std_bonus(me, tg, atype, sin=None, addc=True):
    """게임 공용 한 턴 버프·디버프의 수치 (정의: KR_Bufs). 자신: 공격 위력·공격 레벨·피해량·합 위력 증가, 속성별 위력·피해량 증가.
    대상: 취약(받는 피해 +10%/1), 속성 취약, 방어 레벨 감소(내 공격 레벨과 같은 효과), 공격 위력 감소·마비(적의 합 위력을 깎음)."""
    out = {"final": 0.0, "lvl": 0, "dmg": 0.0, "clash": 0.0, "en": 0.0, "para": 0, "coin": 0.0}
    if addc:   # 더하기 코인 위력 +1 (2026-12-07 전에는 0). 빼기 코인 스킬은 받지 않음 (2026-12-11: 빼기 코인 크기를 키웠다)
        out["coin"] += me.get("더하기 코인 강화")
    for name, k in STD_SELF.items():
        v = me.get(name)
        if v:
            out[k] += min(v, 10) * 0.1 if k == "dmg" else v
    if atype:
        out["final"] += me.get(f"{atype} 위력 증가")
        out["dmg"] += min(me.get(f"{atype} 피해량 증가"), 10) * 0.1 + min(tg.get(f"{atype} 취약"), 10) * 0.1
    out["dmg"] += min(tg.get("취약"), 10) * 0.1
    if sin:   # 죄악 속성 취약 ("질투 취약"), 자신의 죄악 속성 피해량 증가·감소 ("분노 피해량 증가")
        out["dmg"] += min(tg.get(f"{sin} 취약"), 10) * 0.1
        out["dmg"] += (min(me.get(f"{sin} 피해량 증가"), 10) - min(me.get(f"{sin} 피해량 감소"), 10)) * 0.1
    out["lvl"] += tg.get("방어 레벨 감소")
    out["en"] += tg.get("공격 위력 감소")
    out["para"] += tg.get("마비")
    return out


def clash_level_power(diff):
    """공격 레벨 차 diff(내 공격 레벨 - 상대 공격 레벨)의 합 위력 (내 쪽, 상대 쪽). 게임 원문 story-data KR_TutorialRenewalDesc
    "공격 레벨이 대상과 3 차이 날 때마다 합 위력이 1씩 증가", 위키 Battle "1 Power per 3 Level difference, rounded down": 높은 쪽만 3 당 1.
    score.clash_level_power 와 같은 규칙 (2026-12-21 검증 V2 발견 F11)."""
    d = int(diff)   # 기프트의 평균 레벨(소수)은 0 쪽으로 버림
    return (d // 3, 0) if d >= 0 else (0, (-d) // 3)


def def_bonus(deffx, me, slot):
    """보유한 자원의 정의 효과 합계."""
    add = {"coin": 0.0, "final": 0.0, "base": 0.0, "clash": 0.0, "dmg": 0.0, "lvl": 0}
    sn = int(slot[1]) if slot and slot[0] == "S" and slot[1:].isdigit() else None
    for fx in deffx:
        have = me.get(fx["res"])
        if not have or (fx["slots"] and sn not in fx["slots"]):
            continue
        if "step" in fx:
            add["dmg"] += min(fx["dmg_cap"], have // fx["step"] * fx["dmg_step"])
            continue
        if have < fx.get("min", 0):
            continue
        base_ = me.get(fx["ref"][0], fx["ref"][1]) if fx.get("ref") else have
        steps = base_ // fx.get("pstep", 1)
        for k in ("coin", "final", "base", "clash", "dmg"):
            v = fx["mod"][k]
            if not v:
                continue
            if fx["per"]:
                unit = fx["unit"] / 100 if k == "dmg" else fx["unit"]
                add[k] += (unit * steps if fx.get("nocap") else min(v, unit * steps)) if unit else v
            else:
                add[k] += v
        add["lvl"] += fx["lvl"] * (steps if fx["per"] else 1)
    return add


def upward(c):
    """팀이 채워 주면 더 잘 채워지는 조건인가 (N 이상·N당·있으면). '미만·이하' 만으로 된 조건은 혼자 시뮬에서
    안 채워져도 팀이 있다고 채워지지 않으므로 '한 번도 안 채워짐' 처리에서 뺀다."""
    if not c:
        return False
    if isinstance(c, tuple):   # 옛 COND_RE 판정 (who, res, cnt, n, kind)
        return c[4] != "미만"
    fixed = ("@적 종류", "@빈 가중치")   # 적 종류·공격 대상 수(표준 보스 한 부위)는 팀이 있어도 그대로
    return bool(c.get("per") and not all(t[1] in fixed for t in c["per"][0])) \
        or any(g[2] not in ("lt", "le") and not all(t[1] in fixed for t in g[0]) for g in c["gates"])


def is_per(r):
    """"N 당 +X" 꼴 규칙 (충족 비율이 단계 수라 굴리지 않는다)."""
    if "xdmg" in r:
        return True
    if "spec" in r:
        return bool(r["spec"].get("per"))
    if "gate" in r:
        return r["gate"][4] in ("당", "마다")
    return False


MOD_KEYS = {"합 위력": "clash", "최종 위력": "final", "코인 위력": "coin", "기본 위력": "base", "피해량": "dmg"}


def each_cap(line, mod):
    """"3당, 합 위력 +1, 피해량 +20% (각각 최대 3, 60%)": build.parse_mods 는 '각각 최대'를 몰라 한 단계 값만 준다. 수치마다 상한으로 바꾼다."""
    m = re.search(r"각각\s*최대\s*((?:[\d.%\s,]|최대)+)", line)   # "(각각 최대 3, 최대 120%)" 도
    if not m:
        return mod
    caps_ = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", m.group(1))]
    keys = [MOD_KEYS[re.sub(r"코인의\s*", "코인 ", k)] for k in re.findall(r"(합 위력|최종 위력|코인의?\s*위력|기본 위력|피해량)\s*\+\s*\d", line[:m.start()])]
    if not caps_ or not keys:
        return mod
    mod = dict(mod)
    for j, k in enumerate(keys):
        c = caps_[j] if j < len(caps_) else caps_[-1]
        mod[k] = c / 100 if k == "dmg" else c
    return mod


def per_step(line, mod, mx):
    """'N당 +X' 의 한 단계 X. 위력과 피해량이 같이 붙은 줄("3당, 합 위력 +1, 피해량 +20% (각각 최대 3, 60%)")은
    mx 가 피해량 % 이므로 단계도 피해량 쪽 수치로 잰다."""
    i_ = line.find("당")
    tail = line[i_:] if i_ >= 0 else line
    m_ = re.search(r"피해량\s*\+\s*(\d+(?:\.\d+)?)", tail) if mod["dmg"] else None
    m_ = m_ or re.search(r"\+\s*(\d+(?:\.\d+)?)", tail)
    return float(m_.group(1)) if m_ else mx


def frac(r, me, tg, spent=None):
    """조건이 채워진 비율 (0~1)."""
    if "half" in r:
        return 0.5
    if "xdmg" in r:   # 계산식 피해량: 식의 값 / 최대 (최대가 없으면 mod 가 1.0 이라 값/100)
        g = CD.value(r["xspec"], me, tg, spent)[0] if r.get("xspec") else 1.0
        v = r["P"].expr_value(r["xdmg"], me, tg, spent) or 0
        return g * (min(1.0, v / r["xcap"]) if r["xcap"] else v / r.get("xdiv", 100))
    if "spec" in r:
        g, steps = CD.value(r["spec"], me, tg, spent)
        if steps is None or not g:
            return g
        mod = r["mod"]
        mx = mod["dmg"] * 100 if mod["dmg"] else max(mod["coin"], mod["final"], mod["base"], mod["clash"])
        per = r["jstep"] if "jstep" in r else per_step(r["line"], mod, mx)   # 효과 JSON 층은 단계 값을 JSON 에서
        if not mx:
            return 0.0
        # "(최대 M)" 이 없는 "N 당 +X" 는 상한이 없다: mod 는 X 한 단계뿐이라 단계 수를 그대로 곱한다
        capped = r["jcapped"] if "jcapped" in r else "최대" in r["line"]
        return steps * per / mx if not capped else min(1.0, steps * per / mx)
    if "gate" not in r:
        return 1.0
    who, k, cnt, n, kind = r["gate"]
    have = (tg if who == "tg" else me).get(k, cnt)
    if kind == "미만":
        return 1.0 if have < n else 0.0
    if kind not in ("당", "마다"):
        return 1.0 if have >= n else 0.0
    mod = r["mod"]
    mx = mod["dmg"] * 100 if mod["dmg"] else max(mod["coin"], mod["final"], mod["base"], mod["clash"])
    per = per_step(r["line"], mod, mx)
    if not mx:
        return 0.0
    return (have // n) * per / mx if "최대" not in r["line"] else min(1.0, (have // n) * per / mx)


_A = {}
# 시뮬은 인격 하나만 돌리므로 팀이 채워 주는 조건(아군이 거는 신속, [호흡] 30, 방어 레벨 증가 등)은
# 시뮬 안에서 끝내 0 으로 남는다. 판정이 NEVER_MIN 번 넘게 있었는데 한 번도 채워지지 않은 조건은
# "못 읽은 조건"과 같게 보고 (반만 침, 조건 해석 % 에도 넣음) 그 인격을 다시 돌린다. 인격 id -> 조건 키 집합.
NEVER = {}
NEVER_MIN = 30


def _assume():
    """config.json assumptions (코인 재사용 가정값)."""
    if not _A:
        _A.update(json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["assumptions"])
    return _A


TRIALS_X = float(os.environ.get("LIMBUS_TRIALS_X") or 1)   # 시행 수 배수 (run.py --trials-x, 2026-12-11 32코어 준비). 1 이면 지금과 같다


def scaled(trials):
    """시행 수 x TRIALS_X. run_identity 가 한 번만 곱하고, 시행 수로 나누는 바깥 셈(_ts_one, giftsim.job)도 이 값으로 나눈다."""
    return trials if TRIALS_X == 1 else max(1, round(trials * TRIALS_X))


def run_identity(ident, row, enemy, defs, turns=8, seed=0, trials=200, supply=None, never=None, gifts=None, block=None):
    """supply: 팀원이 대상에게 쌓아 준다고 볼 키워드(영문 이름) 목록. None 이면 인격의 주 키워드 (키워드 덱 가정).
    dict {키워드: 배율} 이면 그 키워드 팀 공급을 배율만큼 (덱의 같은 키워드 팀원 수 / 4).
    never: 앞선 실행에서 한 번도 채워지지 않은 조건 (NEVER 참고). 그 조건은 못 읽은 것으로 보고 반만 친다.
    gifts: 거울 던전 기프트 효과 (giftfx.GiftRun). None 이면 기프트 없이 (난수 흐름도 예전과 같다).
    block: 끌 키워드(한국어 이름, 예: ["진동", "충전"]). 자신·대상 누구도 그 키워드(특수 충전·특수 진동 포함)를 얻지 못한다 (keyword_value)."""
    G = gifts
    kws_ = deck_kws(ident)
    assoc_ = bool(ASSOC.get("on")) and supply is None and G is None   # 소속 아군 보정 (measure_assoc): 키워드 덱 하나를 고를 일이 없다
    if supply is None and G is None and len(kws_) > 1 and DUAL_SUPPLY == "best" and not assoc_:
        # 이중 키워드 인격 (출혈·파열 등): 팀원 4명이 한 키워드만 쌓아 주는 덱으로 키워드마다 돌려 높은 쪽 (전에는 둘 다 4명분이라 공급을 두 번 셌다, 2026-12-07)
        # block 도 넘긴다 (2026-12-21 검증 V3-1: 안 넘기면 키워드를 끈 실행이 원래 실행과 같아 이중 키워드 39명의 키워드 값이 0)
        outs = [o for o in (run_identity(ident, row, enemy, defs, turns, seed, trials, supply=[k], never=never, block=block) for k in kws_) if o]
        if not outs:
            return None
        best = max(outs, key=lambda o: o["sim_total"])
        return {**best, "sim_deck_kw": kws_[outs.index(best)] if len(outs) == len(kws_) else None}
    if supply is None and len(kws_) > 1 and DUAL_SUPPLY == "half" and not assoc_:
        supply = {k: 1.0 / len(kws_) for k in kws_}   # 키워드마다 팀원 공급 반씩
    trials = scaled(trials)   # 위의 이중 키워드 되부름은 곱하기 전 값을 넘긴다 (그 안에서 한 번 곱함)
    rnd = random.Random(seed)
    defs = ident_defs(ident, defs)   # 그 인격이 가리키는 버프 id 의 정의문 (같은 이름의 적판이 아니라, 2026-12-21 V5)
    ident = text_ident(ident)   # 스크립트 TEXT 가 고친 문장을 재사용 규칙(reuse_for)도 읽게 (5차)
    base_sk = [s for s in ident["skills"] if s.get("deck_count", 0) > 0 and s["coins"] and s["def_type"] == "ATTACK"]
    if not base_sk:
        return None
    comp, pev, caps, shared, byname, deffx, dual = compile_identity(ident, defs)
    BLK = kw_block(block, dual, defs) if block else frozenset()
    if G is not None:   # 기프트의 [충전]: [보존]·[맥동] 처럼 충전 증감을 대신 받는 특수 충전이 있으면 그 자원 (giftfx.GiftRun.CH)
        G.set_charge(next((C_["calias"] for C_ in comp.values() if C_.get("calias")), None))
    never = NEVER.get(ident["id"], set()) if never is None else never
    for sid, C in comp.items():
        for e in C["events"]:
            e["key"] = f"e|{sid}|{e['ph']}|{e['res']}|{e['line']}"
        for r in C["rules"]:
            r["key"] = f"r|{sid}|{r['coin']}|{r['line']}"
            if r["key"] in never and ("spec" in r or "gate" in r or "consume" in r):
                r.pop("spec", None)
                r.pop("gate", None)
                r.pop("consume", None)
                r["half"] = True
                C["unparsed"] += r["val"] / C["total"] if C["total"] else 0.0
    for e in pev:
        e["key"] = f"e|p|{e['ph']}|{e['res']}|{e['line']}"
    for r in (next(iter(comp.values()))["prules"] if comp else []):
        r["key"] = f"r|p|{r['line']}"
        if r["key"] in never and "spec" in r:
            r.pop("spec", None)
            r["half"] = True
    for e in [e for C in comp.values() for e in C["events"]] + pev:
        if e["key"] in never and e.get("spec"):
            e["half"] = True
    seen = {}    # 조건 판정 기록: key -> [판정 수, 충족 정도 합] (한 번도 안 채워지는 조건 찾기)

    def cjudge(r, f):
        """소모 조건 규칙("[X] 15 소모하여 코인 위력 +3")도 한 번도 안 채워지는지 기록한다."""
        v_ = seen.setdefault(r["key"], [0, 0.0])
        v_[0] += 1
        v_[1] += f
        return f

    def judge(r, me_, tg_):
        f = frac(r, me_, tg_, spent)
        if upward(r.get("spec") or r.get("gate")):
            v_ = seen.setdefault(r["key"], [0, 0.0])
            v_[0] += 1
            v_[1] += f
        return f
    team_kw = deck_kws(ident)
    neg_dist = ASSOC["neg"].get(ident["id"], [1.0]) if assoc_ else TEAM_NEG_BY.get(team_kw[0] if team_kw else "")
    assoc_sup = ASSOC["sup"].get(ident["id"], {}) if assoc_ else None
    if supply is not None:
        team_kw = list(supply)
    psv_dmg = (row.get("psv_dmg") or 0) / 100
    psv_pow = row.get("psv_power") or 0
    prules = next(iter(comp.values()))["prules"] if comp else []
    # 시뮬이 판정하는 패시브 규칙의 최대치는 점수의 '조건 충족 최대치'에서 뺀다 (두 번 세지 않게)
    # 상한 없는 계산식 패시브 줄("+([잔향])%")은 psv_parse 가 세지 않으므로 빼지 않는다 (2026-12-11)
    psv_dmg = max(0.0, psv_dmg - sum(r["mod"]["dmg"] for r in prules if not r.get("crit") and r.get("psv_x", True)))
    psv_pow = max(0.0, psv_pow - sum(r["mod"]["coin"] * 2.5 + r["mod"]["final"] + r["mod"]["clash"] + r["mod"]["base"] for r in prules if "⟨en⟩" not in r["line"]))
    E = ENEMIES[enemy]
    SS = _assume()["sim_state"]
    decay = {key(n) for n, t in defs.items() if DECAY_RE.search(t)}
    life = def_life(defs)
    STAGE.update(stages(defs))
    TGFX = tg_state_fx(defs)
    DEFUNB = def_unb(defs)
    M0_ = MX.get(ident.get("id"))   # 메커니즘 스크립트가 맡은 자원: 새로 읽은 정의 효과(자기 수치 증가·단계)는 건너뛴다
    mres_ = ({key(r_) for r_ in getattr(M0_, "OWNS", ())} | {key(r_) for rs_ in getattr(M0_, "SOURCES", {}).values() for r_ in rs_}) if M0_ else set()
    spd = (ident.get("speed_min") or 3, max(ident.get("speed_min") or 3, ident.get("speed_max") or 6))
    tot_dmg = tot_kw = 0.0
    wins = clashes = transforms = panics = reuses = 0
    rrate = {}   # 조건부 재사용 규칙의 충족 빈도: "스킬id:규칙 번호" -> [판정 수, 충족 정도 합]
    spent = {}   # 이번 스킬에서 소모한 자원 양 ("소모한 [X] N당" 조건용)
    spent_line = {}   # 이번 스킬에서 줄마다 소모한 양: "[X] N 소모하여 (효과)" 규칙은 자기 줄의 소모로 판정 (2026-12-11)
    rc_ = _assume().get("reuse_cond", 0.5)
    _rcache = {}

    def reuse_for(s_):
        if s_["id"] not in _rcache:
            ru_ = RU.parse_reuse(s_, _assume())
            for j, r_ in enumerate(ru_):
                r_["_i"] = j
                if f"u|{s_['id']}:{j}" in never:
                    r_["spec"] = None
            _rcache[s_["id"]] = (ru_, RU.reuse_bonus(s_) if ru_ else {})
        return _rcache[s_["id"]]
    for C in comp.values():   # 장부에 들어올 길이 없는 "[사용전] …이면 'Y'로 발동": 반반으로 굴리되 그 스킬을 절반 '해석 못 함'으로 센다 (2026-12-07)
        if C["transform"] and "tspec" not in C:
            cond, _ = C["transform"]
            C["tspec"] = C["usable"](C["parser"].parse(cond if re.search(r"면$", cond) else cond + "이면")) or None
            if not C["tspec"]:
                C["unparsed"] = min(1.0, C["unparsed"] + 0.5)
    unp = sum(comp[s["id"]]["unparsed"] * s["deck_count"] for s in base_sk) / max(1, sum(s["deck_count"] for s in base_sk))
    heads_p = lambda sp: max(0.05, min(0.95, 0.5 + sp / 100))
    ot = one_turn(defs) - {key(n_) for p in ident["passives"] for n_ in CARRY_RE.findall(p["desc_kr"])}
    m_sp = re.search(r"합 승리[^\n]*회복하는 정신력 (\d+)% 감소", "\n".join(p["desc_kr"] for p in ident["passives"]))
    win_cut = 1 - int(m_sp.group(1)) / 100 if m_sp else 1.0   # 패시브 "합 승리로 회복하는 정신력 N% 감소"
    MR = mental_rules(ident)   # 정신력 증감 조건 (인격 데이터 mentalConditionInfo, 2026-12-07)
    # 체력·흐트러짐 (2026-12-07 사용자 "약한 부분까지 고칠 수 있으면"): 최대 체력·흐트러짐 문턱·내성은 인격 데이터,
    # 적 레벨 = 인격 레벨 + enemy_level_diff (가정), 적 공격은 ENEMIES 의 코인 위력
    LV = _assume().get("level", 65)
    HPMAX = float((ident.get("hp_base") or 0) + (ident.get("hp_per_level") or 0) * LV) or 200.0
    THR = sorted((t for t in (ident.get("stagger_thresholds") or []) if 0 < t < 100), reverse=True)
    RES = [(ident.get("resist") or {}).get(k, 1) for k in ("SLASH", "PENETRATE", "HIT")]
    DL_IN = SS.get("enemy_level_diff", 0) - (ident.get("def_correction") or 0)
    psv_all = [l for p in ident["passives"] for l in p["desc_kr"].split("\n")]
    burn_safe = any(BURN_SAFE.search(l) for l in psv_all)
    burn_cut = burn_cuts(psv_all)   # 패시브 "[화상] 효과로 받는 피해량 -N%" (2026-12-11)
    cost_safe = any(COST_SAFE.search(l) for l in psv_all)
    death_save = any(DEATH_SAVE.search(l.strip()) for l in psv_all)
    # 보스 흐트러짐: 팀 평균(TEAM_DMG)이면 8턴째에 체력 boss_hp_end 가 되도록 보스 체력 H_B 를 정하고, 체력 GAP% 마다 문턱 (가정)
    TD_HIT, TD_DIR = TEAM_DMG or SS.get("team_dmg", (45, 30))
    # 팀 기여 (2026-12-23): 메커니즘 스크립트가 보는 팀원 평균, 대상 상태를 볼 때 쓰는 그 키워드 덱의 속성·유형 비중
    TEAM = {"n": TEAM_N, "hit": TD_HIT, "dir": TD_DIR, "coins": SS.get("team_coins", 1.7)}
    dk_ = team_kw[0] if team_kw else next((KW[k] for k in (ident.get("keywords_kr") or []) if k in KW), None)
    MIX = TEAM_MIX.get(dk_) or TEAM_MIX.get(None) or {}
    STD_DEF = getattr(M0_, "STD_DEF", ())
    H_B = (TEAM_N + 1) * max(1, turns - 1) * TD_HIT / (1 - SS["boss_hp_end"])
    P_B = 100 * (1 - SS["boss_hp_end"]) / max(1, turns - 1)
    GAP = SS.get("boss_stagger_gap", 40)
    # 문턱 피해 1 의 팀 몫: 문턱 하나(GAP% x H_B)를 넘길 때마다 팀원 TEAM_N 명이 stagger_turns 턴 동안 직접 피해 x (1 + 흐트러짐 1단계)
    V_STG = STG_BON[1] * TEAM_N * TD_DIR * SS.get("stagger_turns", 1.5) / (GAP / 100 * H_B)
    FREE = SS.get("enemy_free", 0.35)
    # 수치 0 으로 붙은 채 시작하는 계수기 (데이터 initBuffList 0): 정적 데이터의 자기 증가를 0 에서도 낸다.
    # 정의문 해석(life_tick)이 같은 때 'inc' 를 이미 내면 0 일 때만 (2026-12-07, 전에는 0 이라 장부에 없어 영영 안 늘었다)
    ZT = []
    for b_ in ident.get("init_zero") or ():
        r_ = key(ID2NAME.get(b_, b_))
        for w_, n_ in SELF_TICK.get(b_, ()):
            if n_:
                ZT.append((w_, r_, n_, any(a_[0] == "inc" for a_ in (life.get(r_) or {}).get(w_, ()))))
    taken = healed = surv = sp_sum = ally_sp = ally_hp = stg_team = stg_kw = tb_sum = bleed_sum = thr_sum = 0.0
    sup_cnt = sup_dmg = sup_fx = 0.0   # 팀 기여: 대상에게 준 상태 횟수, 받는 피해 증가로 팀원이 더 넣는 피해, 팀원이 발동시킨 고유 효과
    deaths = my_stg = boss_stg = 0
    B = {}

    def cross_(turn):
        """보스 체력 깎임 + 진동 폭발로 올린 문턱이 다음 문턱을 넘었으면 흐트러짐 (그 턴 나머지와 다음 턴, 단계는 넘긴 문턱 수만큼)."""
        nonlocal boss_stg
        n_ = 0
        while B["lost"] + B["raise"] >= GAP * B["k"]:
            B["k"] += 1
            B["raise"] = 0.0
            n_ += 1
        for x_ in sorted(B.get("extra") or ()):   # 기프트가 더한 흐트러짐 구간 (잃은 체력 %, 연성진동)
            if B["lost"] + B["raise"] >= x_:
                B["extra"].remove(x_)
                B["raise"] = 0.0
                n_ += 1
        if n_:
            # 흐트러짐+·++ 는 처음 흐트러진 그 턴 안에 문턱을 더 넘길 때만 (게임 튜토리얼 "한 턴 동안 흐트러짐 구간을 추가로 넘어갈 때마다",
            # 위키 Stagger "within the same Turn they are first Staggered"). 흐트러짐은 그 턴 나머지와 다음 턴으로 정해져 있다.
            # 흐트러진 다음 턴에 넘긴 문턱은 터지지 않은 채 남고, 흐트러짐이 풀린 뒤 첫 피격에 터진다 (위키 Combat "Being hit while their
            # current HP is below an untriggered Stagger Threshold"; 가정: 그동안 단계·기간은 그대로). 전에는 다음 턴에 넘겨도 단계가 오르고
            # 흐트러짐이 한 턴 늘었다 (2026-12-11 Gemini 가정 검토)
            if B["stg"] and B.get("t0") != turn:
                B["pend"] += n_
            else:
                if not B["stg"]:
                    B["t0"] = turn
                B["stg"], B["until"] = min(3, B["stg"] + n_), turn + 1
                boss_stg += 1
        return n_

    def vital(u, kind, v, dmg=None):
        """자기 체력 회복·소모: heal(고정)/heal_pct(최대 체력 %)/steal(이번 코인 피해 %, 상한)/cost/cost_pct."""
        nonlocal healed
        if kind == "steal":
            pct_, cap_ = v
            x = min(cap_ or 1e9, (u.state.get("_hit", 0.0) if dmg is None else dmg) * pct_ / 100)
        else:
            x = HPMAX * v / 100 if kind.endswith("_pct") else v
            if kind.startswith("cost"):
                lose_hp(u, x, stg=False, floor=1.0 if cost_safe else None, cost=True)
                return
        x = max(0.0, min(x * u.heal_mult, HPMAX * u.hp_cap - u.hp))
        u.hp += x
        healed += x

    def lose_hp(u, x, stg=True, floor=None, cost=False):
        """체력 피해. 보호막이 먼저 받고, 문턱을 넘으면 흐트러짐 (출혈·체력 소모는 넘기지 않음). 0 이 되면 사망 (패시브 한 번 버팀)."""
        nonlocal taken, deaths, my_stg
        if x <= 0:
            return
        if not cost:
            x *= u.taken_mult
            sh_ = u.get("보호막")
            if sh_:
                a_ = min(sh_, x)
                u.st["보호막"][0] -= a_
                if u.st["보호막"][0] <= 0:
                    u.st.pop("보호막", None)
                x -= a_
        if u.save == cx.turn:   # 버티기 패시브가 발동한 턴: 체력 1 미만으로 내려가지 않음
            floor = 1.0
        before = u.hp
        u.hp -= x
        if floor is not None:
            u.hp = max(min(before, floor), u.hp)
        taken += before - u.hp
        u.state["_tl"] = u.state.get("_tl", 0.0) + max(0.0, before - u.hp)   # 이번 턴에 잃은 체력
        saved_ = False
        if u.hp <= 0 and not u.dead:
            if death_save and u.save is None:
                u.save, u.hp, saved_ = cx.turn, 1.0, True
            else:
                u.dead = True
                deaths += 1
        if stg:
            # 맞았을 때 체력이 아직 터지지 않은 문턱 아래면 흐트러짐 (위키 Combat "Being hit while their current HP is below an
            # untriggered Stagger Threshold"). 출혈·체력 소모는 문턱을 넘기지 않지만 그 문턱은 남아 다음 피격에 터진다
            # (2026-12-11 Gemini 가정 검토. 전에는 이번 피해가 넘긴 문턱만 봐서 출혈로 내려간 문턱은 영영 안 터졌다)
            p1_ = 100 * u.hp / HPMAX
            hit_ = [t for t in u.thr if p1_ <= t]
            # 흐트러짐+·++ 는 처음 흐트러진 그 턴 안에서만 (보스 cross_ 와 같은 규칙). 흐트러진 다음 턴에 넘긴 문턱은 남겨 두어
            # 흐트러짐이 풀린 뒤 첫 피격에 터진다
            if hit_ and (not u.stg or getattr(u, "stg_t0", None) == cx.turn):
                u.thr = [t for t in u.thr if t not in hit_]
                if not u.stg:
                    u.stg_t0 = cx.turn
                u.stg, u.stg_until = min(3, u.stg + len(hit_)), cx.turn + 1
                my_stg += 1
                fire(pev, "흐트러짐", u, tg)   # "흐트러짐 상태가 되면, [보호] 4를 얻고 …"
        if saved_:
            fire(pev, "버팀", u, tg)   # "체력이 0이 되는 피해를 받았을 때, … [오혈] 1 얻음"
        for e_ in HPS:   # "체력이 최대 체력의 3%만큼 감소할 때마다 [맥동] 횟수 1 얻음"
            acc_ = u.state["_hs" + str(id(e_))] = u.state.get("_hs" + str(id(e_)), 0.0) + 100 * max(0.0, before - u.hp) / HPMAX
            k_ = int(acc_ // e_["hp_step"])
            if k_:
                u.state["_hs" + str(id(e_))] = acc_ - k_ * e_["hp_step"]
                for _ in range(k_):
                    fire([e_], "체력 감소", u, tg)

    def enemy_hits(u, n_, en_=0.0):
        """적 스킬 코인 n_ 개가 자신을 침 (코인마다 앞면이면 위력 + 코인, 반반). 내성은 스킬마다 공격 유형 하나, 흐트러지면 x2/x2.5/x3."""
        if n_ <= 0:
            return
        r_ = rnd.choice(RES)
        pw_ = E["base"] - en_
        for _ in range(n_):
            if rnd.random() < 0.5:
                pw_ += E["coin"]
            dl_ = DL_IN - u.get("방어 레벨 증가")
            rr_ = (1 + STG_BON[u.stg]) if u.stg else r_
            x = max(0.0, pw_) * max(0.0, rr_ + dl_ / (abs(dl_) + 25)) * (1 + 0.1 * min(10, u.get("취약"))) * max(0.0, 1 - 0.1 * min(10, u.get("보호")))
            lose_hp(u, x)
            if u.get("Burst"):   # 자신의 파열: 피격마다 위력만큼 피해, 횟수 1 감소
                lose_hp(u, u.get("Burst"))
                u.tick("Burst")
            if u.get("Sinking"):   # 자신의 침잠: 피격마다 위력만큼 정신력 감소, 횟수 1 감소
                u.sp = max(-45, u.sp - u.get("Sinking"))
                u.tick("Sinking")

    def sp_event(u, ev, n_=1):
        """합 승리·패배 정신력 (인격 데이터의 조건, 합 횟수 1회당 +N%). 'LessMpTarget' 은 보스 정신력 0 으로 보고 내 정신력이 0 초과일 때만."""
        for ev_, sg_, b_, pct_, nn_ in MR:
            if ev_ not in (ev, ev + "_less"):
                continue
            if (nn_ and u.sp < 0) or (ev_.endswith("_less") and u.sp <= 0):
                continue
            v_ = b_ * (1 + pct_ / 100 * max(0, n_ - 1))
            if sg_ > 0 and ev == "win":
                v_ *= win_cut
            u.sp = max(-45, min(45, u.sp + sg_ * v_))

    def give_buff(b, C):
        """데이터의 부여(buffs). 기본 키워드는 그대로, 그 밖의 효과는 한국어 이름으로 (설명문 조건·공용 버프 계산이 읽도록).
        같은 스킬 설명문 이벤트가 이미 그 자원을 다루면 두 번 주지 않는다."""
        k = b["keyword"]
        if C.get("ally_only") and b["side"] == "enemy":
            return   # 아군 대상 스킬의 '대상' 부여는 그 아군 몫 (2026-12-11)
        if b["potency"] < 0 or b["count"] < 0:
            return   # 계산식으로 정해지는 양 (데이터 자리표시 -1): 설명문의 "(...)만큼" 이벤트가 맡는다
        cb_ = COMBO_SCRIPT.match(b["script"])
        if cb_ and int(cb_.group(1)) != ident["id"]:
            return   # [연] 상대 인격이 있어야 하는 부여: 시뮬은 혼자 (COMBO_HDR)
        at = None if b["when"] == "skill" else int(b["when"][4:]) - 1 if b["when"].startswith("coin") else "?"
        nm = KR_KW.get(k) or ID2NAME.get(k, k)
        if k not in KW_V:
            k = key(nm)
            if k in C.get("covered", ()):
                return
        else:   # 기본 키워드: 같은 시점·같은 쪽 설명문 이벤트가 이미 주면 두 번 주지 않는다 (설명문 쪽이 조건을 판정한다)
            sd_ = (at, "tg" if b["side"] == "enemy" else "me", k)
            if sd_ in C.get("gained", ()) and not (sd_ in C.get("xgained", ()) and PLAIN_GIVE.fullmatch(b["script"] or "")):
                # 위력과 횟수는 따로 본다: 설명문이 다룬 수치만 빼고 데이터의 다른 수치는 준다
                # (데이터 "[진동] 4 부여" + 설명문 "[진동] 횟수 3 증가" 는 둘 다, 2026-12-11)
                gs_ = C.get("gained_st")
                if gs_ is None:
                    return
                b = dict(b, potency=0 if sd_ + (False,) in gs_ else b["potency"], count=0 if sd_ + (True,) in gs_ else b["count"])
                if not b["potency"] and not b["count"]:
                    return
        sc = b["script"]
        if "Kill" in sc:
            return   # 적 처치 시: 보스는 죽지 않는다
        mv_ = re.search(r"Set(Stack|Turn)AsValueIf(?:Not)?HasStack", sc)
        if mv_:
            # "[화상] 1 부여. 대상에게 [화상]이 있으면 1 추가 부여"(…SetStackAsValueIfHasStack), "… 있으면 [화상] 횟수 1 증가"(…SetTurnAsValue…):
            # 기본 부여는 늘 주고, 설명문 조건이 맞으면 같은 값을 위력(Stack)·횟수(Turn)로 더 준다. 전에는 기본 부여까지 조건에 묶여
            # 조건이 안 맞으면 0, 맞아도 추가분이 없었다 (10604, 2026-12-11). 설명문 이벤트가 같은 시점에 그 수치를 이미 주면 추가분은 거기에 맡긴다
            turn_ = mv_.group(1) == "Turn"
            if not any(e_.get("coin") == at and e_["op"] in ("give", "gain") and e_["res"] == k and bool(e_.get("cnt")) == turn_ for e_ in C.get("events", ())):
                sp_ = next((x for c_, l_, x in C.get("bspec", ()) if c_ == at and nm in l_), None)
                g_ = CD.value(sp_, me, tg, spent)[0] if sp_ is not None else 0.5
                if g_ >= 1 or (g_ > 0 and rnd.random() < g_):
                    v_ = b["potency"] or b["count"]
                    b = {**b, "potency": b["potency"] + (0 if turn_ else v_), "count": b["count"] + (v_ if turn_ else 0)}
            sc = ""   # 아래 조건부 부여 판정(기본 부여까지 막는)은 건너뛴다
        if "If" in sc or "Using" in sc or "Per" in sc or "ByDuplicate" in sc:
            # 데이터 스크립트의 조건부 부여: 같은 시점 설명문 줄("대상에게 [출혈]이 있으면 … [마비] 1 부여")의 조건으로 판정,
            # 그런 줄이 없으면 절반 (조건 해석 못 함과 같은 처리)
            sp_ = next((x for c_, l_, x in C.get("bspec", ()) if c_ == at and nm in l_), None) if "If" in sc else None
            if sp_ is not None:
                g_ = CD.value(sp_, me, tg, spent)[0]
                if not g_ or (g_ < 1 and rnd.random() >= g_):
                    return
            elif rnd.random() >= 0.5:
                return
        t_ = b.get("target") or ""
        if b["side"] == "enemy" or t_.startswith("RandomEnemy") or t_ == "EveryEnemy" or (t_ in ("Custom", "") and k in KW5):
            to = (tg,)   # 대상이 하나뿐인 모형: "[화상] 위력이 가장 낮은 적 2명에게" 같은 부여도 대상에게
        elif t_ == "Both":
            to = (tg, me)
        elif "ExceptSelf" in t_:
            to = ()      # 자신을 뺀 아군에게만
        elif re.match(r"(?:Slowest|Fastest|Lowest|Highest)\w*Ally(\d*)$", t_):
            # "속도가 가장 느린 아군 1명", "체력 비율이 가장 낮은 아군": 자신일 확률 = 고르는 수 / 팀 인원 (전에는 늘 자신, 2026-12-07)
            n_ = int(re.match(r"\D*(\d*)$", t_).group(1) or 1)
            to = (me,) if rnd.random() < min(1.0, n_ / (TEAM_N + 1)) else ()
        else:
            to = (me,)
        pot_, cnt_ = b["potency"], b["count"]
        if SUPP and tg in to:   # "이 스킬에서 [파열]과 [파열] 횟수를 부여하지 않는 대신 …" (조건이 맞은 사용)
            pot_ = 0 if (k, "pot") in SUPP else pot_
            cnt_ = 0 if (k, "cnt") in SUPP else cnt_
            if not pot_ and not cnt_:
                return
        for u_ in to:
            kk = C["calias"] if (k == "Charge" and u_ is me and C.get("calias")) else k   # [보존]: 자기 [충전] 증감을 대신 받음
            if kk != k and (at, "me", kk) in C.get("gained", ()):
                continue
            if u_ is me and b["side"] != "self" and kk in mres_:
                continue   # 아군 쪽 데이터 부여가 자신에게 올 때, 스크립트(OWNS·SOURCES)가 맡는 자원은 두 번 주지 않는다 (10911 [축제의 열기])
            x_ = amp_n(kk, me, tg) if u_ is tg and AMP else 0   # 패시브 "[X] 부여량 +N"
            p_, c_ = (pot_, cnt_) if u_ is tg else (b["potency"], b["count"])
            u_.add(kk, p_ + (x_ if p_ else 0), c_ + (x_ if not p_ else 0), b["next_turn"])

    TBM = next(iter(comp.values())).get("tbm", []) if comp else []

    def tb_bonus(e, me, tg):
        """진동 폭발 흐트러짐 피해 배수 (+몫): 패시브 줄(조건·'대신'·소모 가능)과 같은 코인 줄의 식 (2026-12-11)."""
        tot_ = last_ = 0.0
        for t in TBM:
            ok_ = CD.value(t["spec"], me, tg, spent)[0] if t["spec"] else (0.5 if t["half"] else 1.0)
            if ok_ and t["cost"] and me.get(t["cost"][0], count=t["cost"][2]) < t["cost"][1]:
                ok_ = 0
            if t["instead"]:
                tot_ += ok_ * (t["pct"] - last_)
            else:
                tot_ += ok_ * t["pct"]
                last_ = ok_ * t["pct"]
        if e.get("tbx"):
            ex_, cap_, P_ = e["tbx"]
            v_ = P_.expr_value(ex_, me, tg, spent) or 0.0
            tot_ += (min(v_, cap_) if cap_ else v_) / 100
        return tot_

    def fire(evs, ph, me, tg, coin=None, head=True, crit=False, won=True, reuse=False, prehit=False):
        nonlocal tot_kw, tb_sum, ally_sp, ally_hp, bleed_sum
        got_ = {}   # 줄 -> (자원, 이 줄에서 소모한 양): "소모한 값만큼" 이 같은 줄의 이번 소모량을 읽게
        judged_ = {}   # 줄 -> 조건 판정: "…15 이상이면, [X]를 모두 소모하고 [Y] 3 얻음" 은 소모 전 장부로 한 번만 판정한다
        for e in evs:
            if e["ph"] != ph or (coin is not None and e["coin"] != coin and not e.get("any_coin")) or (coin is None and (e["coin"] is not None or e.get("any_coin")) and ph == "코인 적중"):
                continue
            if (e["req"] == "head" and not head) or (e["req"] == "tail" and head) or (e["req"] == "crit" and not crit) or (e["req"] == "crithead" and not (crit and head)) or (e["req"] == "win" and not won) or (e["req"] == "lose" and won):
                continue
            if e.get("reuse") and not reuse:
                continue
            if bool(e.get("prehit")) != prehit:   # 코인 피해 전 소모는 strike 가 따로 먼저 낸다
                continue
            if e.get("once") and turn:
                continue
            if e.get("min_turn") and turn < e["min_turn"]:
                continue
            if e.get("turn_loss") and 100 * (me.state.get("_tl", 0.0)) / HPMAX < e["turn_loss"]:
                continue
            if e.get("lim"):
                lk = (id(e), e["lim"][0])
                if lim_used.get(lk, 0) >= e["lim"][1]:
                    continue
            if e.get("half"):
                if rnd.random() >= 0.5:
                    continue
            elif e.get("spec"):
                if e["line"] in judged_:
                    ok_ = judged_[e["line"]]
                else:
                    ok_ = judged_[e["line"]] = CD.value(e["spec"], me, tg, spent)[0]
                if upward(e["spec"]):
                    v_ = seen.setdefault(e["key"], [0, 0.0])
                    v_[0] += 1
                    v_[1] += ok_
                if not ok_:
                    continue
            else:
                c = eval_cond(e["line"].split(",")[0] if "," in e["line"] else "", me, tg)
                if c is not None and rnd.random() >= c:
                    continue
            if e.get("unless") and any(CD.value(g_, me, tg, spent)[0] for g_ in e["unless"]):
                continue   # '대신' 갈래의 조건이 맞으면 앞 줄 효과는 내지 않는다
            if e.get("prob") and rnd.random() >= e["prob"]:
                continue
            if e.get("lim"):
                lim_used[lk] = lim_used.get(lk, 0) + 1
            u = tg if e["who"] == "tg" else me
            if u is tg and e["op"] in ("gain", "give", "expr") and SUPP and (e["res"], "cnt" if e.get("cnt") else "pot") in SUPP and evs is not pev:
                continue   # "이 스킬에서 [파열]을 부여하지 않는 대신 …"
            if e.get("per_spec"):
                st_ = CD.value(e["per_spec"], me, tg, spent)[1] or 0
                e = dict(e, n=min(e["n"] * st_, e["cap"]) if e.get("cap") else e["n"] * st_)
                if not e["n"]:
                    continue
            if (e["op"] == "gain" or e["op"] == "give") and e["res"] in u.dual:
                u.add(e["res"], 0 if e["cnt"] else e["n"], e["n"] if e["cnt"] else 0, "다음 턴" in e["line"])
            elif e["op"] == "gain" or e["op"] == "give":   # 기본 키워드: "[X] N" 은 위력, "[X] 횟수 N" 은 횟수
                kc_ = e["res"] in KW_V and e["cnt"]
                n_ = e["n"] + (amp_n(e["res"], me, tg) if u is tg and AMP else 0)
                u.add(e["res"], 0 if kc_ else n_, n_ if kc_ else 0, "다음 턴" in e["line"])
            elif e["op"] == "trig":   # "대상의 [출혈] 3회 발동": 그 자리에서 위력만큼 N번 (횟수 감소는 같은 줄의 감소 문장이 맡는다, 2026-12-07)
                x_ = tg.get(e["res"]) * e["n"]
                if x_ and not (e["res"] == "Laceration" and B["stg"]):
                    tot_kw += x_
                    if e["res"] == "Laceration":
                        bleed_sum += x_
            elif e["op"] == "tburst":   # 진동 폭발: 대상 진동 위력의 절반을 피해로 (흐트러짐 피해 환산), 줄에 적힌 만큼 횟수 감소
                for _ in range(e["n"]):
                    if tg.get("Vibration"):
                        m_ = 1.0 + tb_bonus(e, me, tg)   # "[진동 폭발]의 흐트러짐 피해량 +N%" (2026-12-11)
                        tot_kw += tg.get("Vibration") * 0.5 * m_
                        tb_sum += tg.get("Vibration") * 0.5 * m_
                        B["tb"] = B.get("tb", 0.0) + tg.get("Vibration") * m_   # 흐트러짐 손상 = 진동 위력 (KR_BattleKeywords)
                        if evs is not pev:
                            fire(pev, "진동 폭발", me, tg)
                        if G:
                            G.on_tburst()
                            tot_kw += G.tburst_dmg()
                if e["dec"] and tg.get("Vibration"):
                    tg.tick("Vibration", e["dec"])
            elif e["op"] == "stgdmg":   # 코인 피해의 N%만큼 흐트러짐 손상: 턴 끝에 진동 폭발 몫처럼 문턱을 올린다 (흐트러진 보스에는 없음)
                if not B["stg"]:
                    B["sd"] += me.state.get("_hit", 0.0) * e["pct"] / 100 + e["n"]
            elif e["op"] == "expr":
                sp_ = spent
                if e["line"] in got_:
                    sp_ = dict(spent)
                    sp_[got_[e["line"]][0]] = got_[e["line"]][1]
                v = e["P"].expr_value(e["expr"], me, tg, sp_)
                if v:
                    v = min(v, e["cap"]) if e["cap"] else v
                    as_cnt = e["cnt"] and (e["res"] in u.dual or e["res"] in KW_V)
                    u.add(e["res"], 0 if as_cnt else v, v if as_cnt else 0, "다음 턴" in e["line"])
            elif e["op"] in ("use", "all", "halve"):
                if e["op"] == "all":
                    got = u.spend(e["res"], None, e["cnt"])
                else:
                    n_ = u.get(e["res"], e["cnt"]) // 2 if e["op"] == "halve" else min(e["n"], u.get(e["res"], e["cnt"])) if e.get("upto") else e["n"]
                    if e.get("over") is not None:
                        n_ = max(0, u.get(e["res"], e["cnt"]) - e["over"])
                    got = u.spend(e["res"], n_, e["cnt"]) if n_ else 0
                spent[e["res"]] = spent.get(e["res"], 0) + got
                got_[e["line"]] = (e["res"], got)
                if u is me:
                    note_spend(e["res"], got)
                    spent_line[e["line"]] = spent_line.get(e["line"], 0) + got
            elif e["op"] == "set":
                if G and u is tg and e["res"] in ("진폭 변환", "진폭 얽힘"):   # 기프트의 "[진폭 변환]·[진폭 얽힘] 시" (걸 때마다, 표식이 이미 있어도)
                    tot_kw += G.on_amp()
                cur_ = u.get(e["res"], e["cnt"])
                if e["n"] != cur_ and (not e["raise"] or e["n"] > cur_):
                    kc_ = e["cnt"] and (e["res"] in KW_V or e["res"] in u.dual)
                    u.add(e["res"], 0 if kc_ else e["n"] - cur_, e["n"] - cur_ if kc_ else 0)
            elif e["op"] == "sp":
                u.sp = max(-45, min(45, u.sp + e["n"]))
            elif e["op"] == "hp":
                vital(u, e["kind"], e["n"])
            elif e["op"] == "ally":   # 아군에게 주는 체력·정신력 (자신을 뺀 아군 수 x 양, 최대 체력 % 는 자신의 최대 체력으로)
                if e["res"] == "SP":
                    ally_sp += e["n"] * e["k"]
                else:
                    ally_hp += (HPMAX * e["n"] / 100 if e["pct"] else e["n"]) * e["k"]
            elif e["op"] == "convert":
                have = max(0, u.get(e["res"], e["cnt"]) - e.get("thr", 0))
                amt = min(have, e["n"])
                if amt:
                    u.spend(e["res"], amt, e["cnt"])
                    u.add(e["to"], amt // e["per"] * e["k"])
                    if u is me:
                        spent[e["res"]] = spent.get(e["res"], 0) + amt
                        note_spend(e["res"], amt)

    M = MX.get(ident.get("id"))
    if M is not None and owns_sp(M):   # 정신력을 스크립트가 정하는 인격: 패시브 정신력 줄은 다시 읽지 않는다
        pev = [e for e in pev if e["op"] != "sp"]
    AMP = [e for e in pev if e["op"] == "amp"]
    SUPP = set()   # 이번 스킬 사용에서 막힌 대상 부여 {(자원, 'pot'|'cnt')} ("…이면, 이 스킬에서 [파열]을 부여하지 않는 대신 …")
    HPS = [e for e in pev if e.get("hp_step")]

    def amp_n(res, me_, tg_):
        """패시브 "[X] 부여량 +N": 원래 줄의 조건(장부로 판정, 못 읽으면 반반, 'N당'은 단계 수, 상한)."""
        n_ = 0
        for a_ in AMP:
            if a_["res"] != res:
                continue
            if a_.get("half") and rnd.random() >= 0.5:
                continue
            v_ = a_["n"]
            if a_.get("spec"):
                g_, st_ = CD.value(a_["spec"], me_, tg_, spent)
                if not g_:
                    continue
                if a_["spec"].get("per") and st_ is not None:   # "[충전] 2당 … 부여량 +1 (최대 2)"
                    mc_ = re.search(r"최대\s*(\d+)", a_["line"])
                    v_ = min(v_ * st_, int(mc_.group(1))) if mc_ else v_ * st_
            if a_.get("per_spec"):
                v_ *= CD.value(a_["per_spec"], me_, tg_, spent)[1] or 0
                v_ = min(v_, a_["cap"]) if a_.get("cap") else v_
            n_ += v_
        return n_

    def hook(name, *a):
        """메커니즘 스크립트 훅 (pipeline/mech): 돌려준 피해는 직접 피해, cx.kw 는 키워드 피해, cx.sup 은 팀 기여로 더한다."""
        nonlocal tot_dmg, tot_kw, sup_fx
        f_ = getattr(M, name, None) if M else None
        if f_:
            tot_dmg += f_(cx, *a) or 0.0
            tot_kw += cx.kw
            sup_fx += cx.sup
            cx.kw = cx.sup = 0.0

    def mates_(n_):
        """팀원 n_ 명이 지금 대상 상태로 쳐서 더 넣는 직접 피해 (2026-12-23 팀 기여)."""
        nonlocal sup_dmg
        if n_ and G is None:
            sup_dmg += n_ * TD_DIR * team_taken(tg, TGFX, MIX, STD_DEF, cx.own_def, ident["id"])

    cum_rules = [e for e in pev if e["op"] == "cumul"]
    cum = {}
    lim_used = {}   # (이벤트, '턴'|'스킬') -> 이번 턴·이번 스킬에 발동한 횟수

    def note_spend(res, amt):
        """패시브 "전투 중 누적으로 [X] N 을 소모할 때마다 [Y] M 얻음"."""
        if amt and res in shared and "누적 소모 " + res in defs:   # "자신의 [누적 소모 혈찬] 100당": 이번 전투에서 자신이 소모한 공용 자원 누적 (정의: 최댓값 999)
            me.add("누적 소모 " + res, amt)
        for e in cum_rules:
            if e["res"] == res and amt:
                cum[res] = cum.get(res, 0) + amt
                while cum[res] >= e["n"]:
                    cum[res] -= e["n"]
                    me.add(e["to"], e["k"])

    curve = [0.0] * turns
    # 강화·추가 스킬 사용 기록 (2026-12-12 사용자 "혼자 기준으로 측정할때는 좀 더 세심한 관찰이 필요하겠어 강화된 스킬 또는 추가스킬을
    # 몇턴 주기로 사용하는지 집중적으로 봐바"): 기본 덱 밖의 스킬이 본 흐름에서 쓰인 턴('…로 발동' 강화형, 스크립트가 바꿔 넣은 스킬)과
    # 스크립트의 추가 일방 공격(mech.extra_hit.hit, 기본 위력·코인이 같은 스킬로 이름을 찾음)을 시행마다 모아 sim_xuse 로 낸다. 피해 계산은 그대로
    BASE_IDS = {s_["id"] for s_ in base_sk}
    XNAME = {s_["id"]: s_["name_kr"] for s_ in ident["skills"] + ident["extra_skills"] + ident["defense_skills"]}
    XSIG = {}
    for s_ in ident["extra_skills"] + ident["skills"]:
        if s_.get("coins"):
            XSIG.setdefault((s_.get("base_power"), tuple(c_.get("power") for c_ in s_["coins"])), s_["id"])
    xstat, xguess = {}, set()
    for t_ in range(trials):
        me, tg = Unit(caps, dual), Unit({k_: v_ for k_, v_ in caps.items() if k_ not in KW_V}, is_tg=True)
        me.block = tg.block = BLK
        cx = MX.Ctx(me, tg, rnd)
        cx.byid = {s_["id"]: s_ for s_ in byname.values()}   # pick 훅이 바꿔 넣을 스킬 (이름 표의 스킬, TEXT 로 고친 사본)
        xlog = cx.xlog = []   # (스킬 id 또는 ("hit", 위력, 코인), 턴)
        me.hp, me.thr, me.stg, me.stg_until, me.dead, me.save = HPMAX, list(THR), 0, -1, False, None
        me.hpmax = HPMAX
        cx.hpmax, cx.hurt = HPMAX, False
        cx.team, cx.total = TEAM, lambda: tot_dmg + tot_kw
        tg.given = dict.fromkeys(KW5, 0)
        B.clear()
        B.update({"lost": 0.0, "raise": 0.0, "k": 1, "stg": 0, "until": -1, "tb": 0.0, "sd": 0.0, "pend": 0})
        cx.spent = spent   # 이번 스킬 소모 장부: skill_use 훅이 "소모한 [X]" 값을 넣는다
        if G:
            G.boss, G.note = B, note_spend   # 흰 목화가 보스 흐트러짐을 풀고, 회전 목마 모형의 추가 소모가 [누적 소모 혈찬]에 든다
            G.begin(me, tg, rnd)
        hook("setup")
        mark_ = tot_dmg + tot_kw
        cum.clear()
        lim_used.clear()   # "(전투당 N회)" 는 시행마다 새로
        hurt = False
        panic = False
        deck, hand = [], []

        def discard_card(c_):
            """[버림]: 손에 남은 스킬을 패널에서 빼고 다음 턴에 새로 뽑게 한다 (2026-12-11). 버린 스킬은 쓴 스킬처럼 이번 덱 순환에서 빠지고
            다음 순환에 다시 나온다 (정의 '버린 스킬은 다음 스킬 목록에서 사라지지 않음': 영구히 빠지지 않는다는 뜻으로 읽음)."""
            if c_ in hand:
                hand.remove(c_)
        cx.discard = discard_card
        for turn in range(turns):
            if turn:   # 턴별 피해 (마지막 턴 피해 = 최종 턴 딜)
                curve[turn - 1] += tot_dmg + tot_kw - mark_
                mark_ = tot_dmg + tot_kw
            for u in (me, tg):
                for k, (p, c) in u.next.items():
                    if k in KW_V or k in u.dual:
                        u.add(k, p, c)
                    else:
                        u.add(k, p)
                u.next = {}
            life_tick(life, me, "start", shared, mskip=mres_, sskip=mres_)
            life_tick(life, tg, "start", sskip=mres_)
            for w_, r_, n_, dup_ in ZT:
                if w_ == "start" and not (dup_ and r_ in me.st):
                    me.add(r_, n_)
            for k in shared:
                inc_ = SS.get("pool_income") or TEAM_POOL_INCOME
                me.add(k, inc_[min(turn, len(inc_) - 1)] + (G.pool_income(inc_[min(turn, len(inc_) - 1)]) if G else 0))
                if G and turn == 0 and G.L(9253) is not None and k == "혈찬":
                    me.add(k, 300)   # 회전 목마 모형: 첫 턴 [혈찬] 300
            mine_, tg.given = tg.given, None   # 팀원이 주는 횟수는 이 인격의 몫이 아니다
            for k in team_kw:   # 팀원 공급: 소수 몫은 확률로 (2.87 -> 87% 로 3, 아니면 2), 팀 몫은 TEAM_KW_CAP 까지만
                sp_, sc_ = assoc_sup.get(k, (0.0, 0.0)) if assoc_ else TEAM_KW_SUPPLY_BY.get(k, TEAM_KW_SUPPLY)
                if isinstance(supply, dict):
                    sp_, sc_ = sp_ * supply[k], sc_ * supply[k]
                sp_ = max(0, min(int(sp_) + (rnd.random() < sp_ % 1), TEAM_KW_CAP[0] - tg.get(k)))
                sc_ = max(0, min(int(sc_) + (rnd.random() < sc_ % 1), TEAM_KW_CAP[1] - tg.get(k, True)))
                if sp_ or sc_:
                    if G:   # 기프트의 부여 가로채기: 팀원 공급은 같은 키워드 팀원이 한 번씩 건 것
                        G.src, G.apps = "team", max(1, round(4 * (supply[k] if isinstance(supply, dict) else 1)))
                    tg.add(k, sp_, sc_)
                    if G:
                        G.src, G.apps = None, 1
            tg.given = mine_
            for r_, v_ in (ASSOC["ally"] if assoc_ else ALLY_SUP).get(ident["id"], {}).items():   # 팀원이 주는 자기 버프 (덱 맥락 가정, measure_ally_supply). 팀원마다 스킬 하나씩 덩어리로
                n_ = ally_turn(v_, rnd)
                if n_:
                    if r_ == "Charge":   # [보존] 처럼 자기 [충전] 증감을 대신 받는 자원이 있으면 그쪽으로
                        me.add(next((C_["calias"] for C_ in comp.values() if C_.get("calias")), "Charge"), 0, n_)
                    elif r_ == "Breath:cnt":
                        me.add("Breath", 0, n_)
                    else:
                        me.add(r_, n_)
            # 상태 조건 값 (config assumptions.sim_state)
            me.state["속도"] = rnd.randint(spd[0], spd[1]) + me.get("신속") - me.get("속박")
            tg.state["속도"] = rnd.randint(*SS["enemy_speed"][enemy]) + tg.get("신속") - tg.get("속박")
            # 팀원 TEAM_N 명 중 누가 나보다 먼저 공격했으면 대상은 이번 턴에 이미 피해를 받았다 (속도 순, 같으면 반반. 팀원 속도는 인격 전체 범위에서, 가정)
            fast_ = 0
            for _ in range(TEAM_N):
                s_ = rnd.randint(*rnd.choice(TEAM_SPD))
                fast_ += s_ > me.state["속도"] or (s_ == me.state["속도"] and rnd.random() < 0.5)
            tg.state["이번 턴 피격"] = 1 if fast_ else 0
            me.state["먼저 치는 팀원"] = fast_   # 자신보다 먼저 치는 팀원 수 (조작 패널은 속도 순 왼쪽부터)
            if G:   # 기프트의 "가장 빠른 아군", "가장 느린 아군" 조건 (giftfx)
                me.state["빠른 팀원"], me.state["느린 팀원"] = fast_, TEAM_N - fast_
            # 조작 패널의 다음 스킬: 팀 편성 스킬의 공격 유형 분포에서 뽑는다 (가정)
            nx_ = rnd.choices(TEAM_ATK[0], weights=TEAM_ATK[1])[0]
            me.state.update({f"다음 스킬 {t_}": int(t_ == nx_) for t_ in ("참격", "관통", "타격")})
            # 자신 체력: 피격·회복 장부 (2026-12-07). 흐트러짐은 넘긴 턴과 다음 턴
            if me.stg_until < turn:
                me.stg = 0
            hp_ = max(1.0, 100 * me.hp / HPMAX)
            me.state.update({"체력%": hp_, "잃은 체력%": 100 - hp_, "지난 턴 피격": 1 if hurt else 0, "흐트러짐": 1 if me.stg else 0})
            sp_sum += me.sp
            # 보스 체력: 팀 평균 깎임(턴당 P_B) 중 나보다 빠른 팀원 몫을 먼저, 내 몫은 턴 끝에 실제 문턱 피해로
            if B["until"] < turn:
                B["stg"] = 0
                if B["pend"]:   # 흐트러져 있는 동안 넘긴 문턱: 풀린 뒤 첫 피격(이번 턴 첫 공격)에 터진다
                    B["stg"], B["until"], B["t0"], B["pend"] = min(3, B["pend"]), turn + 1, turn, 0
                    boss_stg += 1
            B["lost"] += P_B * fast_ / (TEAM_N + 1)
            cross_(turn)
            if G and G.boss_turn(B, turn):   # 기프트의 강제 흐트러짐 (연성진동): 그 턴과 다음 턴
                if not B["stg"]:
                    B["t0"] = turn
                B["stg"], B["until"] = max(1, B["stg"]), max(B["until"], turn + 1)
                boss_stg += 1
            thp_ = max(1.0, 100 - B["lost"])
            neg_ = rnd.choices(range(len(neg_dist)), weights=neg_dist)[0] if neg_dist else SS["neg_team"]
            tg.state.update({"체력%": thp_, "잃은 체력%": 100 - thp_, "부정 효과+": neg_, "흐트러짐": 1 if B["stg"] else 0})
            mark_thr = tot_dmg + tot_kw - tb_sum   # 출혈 피해도 체력을 깎아 문턱 아래로 내린다 (아래 thr_)
            mark_hit = tot_dmg
            B["tb"] = 0.0
            B["sd"] = 0.0
            hurt = False
            for lk in [lk for lk in lim_used if lk[1] == "턴"]:
                del lim_used[lk]
            cx.turn, cx.won, cx.hurt, cx.own_def = turn, False, False, 0
            me.state["_tl"] = 0.0
            hook("turn_start")
            if G:
                tot_kw += G.turn_start(turn)
            fire(pev, "턴 시작", me, tg)
            fire(pev, "전투 시작", me, tg)
            idle = panic or me.stg > 0   # 패닉(정신력 -45 다음 턴)·흐트러짐: 이번 턴 행동하지 못함
            if panic:   # 패닉은 턴이 끝나면 정신력 0 으로 돌아온다
                panic, me.sp = False, 0
                panics += 1
            evs = []
            bleed_n = 0 if B["stg"] else E["n"]   # 적은 그대로 일방 공격한다 (보스가 흐트러졌으면 공격하지 않음)
            if idle and not B["stg"]:
                enemy_hits(me, E["n"])
                hurt = cx.hurt = True
                fire(pev, "피격·수비", me, tg)
            if idle and G is not None:   # 행동하지 못한 턴: 기프트가 더한 스킬은 그 턴과 함께 사라짐
                G.take_card(base_sk)
            if idle:
                mates_(fast_)
            if not idle:
                while len(hand) < 2:
                    if not deck:
                        deck = [s for s in base_sk for _ in range(s["deck_count"])]
                        rnd.shuffle(deck)
                    hand.append(deck.pop())
                if G is not None:   # 기프트가 이번 턴 스킬 목록에 더한 스킬 (제 5종 영구기관: 스킬 3 1개)
                    x_ = G.take_card(base_sk)
                    if x_ is not None:
                        hand.append(x_)
                hand.sort(key=lambda s: -s["tier"])
                s = hand.pop(0)
                C = comp[s["id"]]
                if C["transform"]:
                    # "[사용전] 자신의 [X]가 N 이상이면 'Y'로 발동": 조건 해석기로 판정, 장부에 들어올 길이 없거나 못 읽으면 절반
                    cond, name = C["transform"]
                    if "tspec" not in C:
                        C["tspec"] = C["usable"](C["parser"].parse(cond if re.search(r"면$", cond) else cond + "이면")) or None
                    if C["tspec"]:
                        g_ = CD.value(C["tspec"], me, tg, spent)[0]
                        ok = g_ >= 1 or (g_ > 0 and rnd.random() < g_)
                    else:
                        ok = rnd.random() < 0.5
                    if ok and name in byname and byname[name]["coins"]:
                        if not C["tspec"]:
                            xguess.add(byname[name]["id"])   # 조건을 못 읽어 반반으로 굴린 강화형
                        s = byname[name]
                        C = comp[s["id"]]
                        transforms += 1
                pk_ = getattr(M, "pick", None) if M else None
                if pk_:   # 스크립트가 이번 턴 쓸 스킬을 바꿈 (패시브가 슬롯 스킬을 바꾸는 형태 전환, 2026-12-12 붉은 신 싱클레어 [고귀한 품격])
                    s2_ = pk_(cx, s)
                    if s2_ is not None and s2_["id"] != s["id"] and s2_["id"] in comp and s2_.get("coins"):
                        s, C = s2_, comp[s2_["id"]]
                        transforms += 1
                if s["id"] not in BASE_IDS:
                    xlog.append((s["id"], turn))
                rules, evs = C["rules"], C["events"]
                if G:
                    G.skill_use(s)
                spent.clear()
                spent_line.clear()
                for lk in [lk for lk in lim_used if lk[1] == "스킬"]:
                    del lim_used[lk]
                me.state["합 횟수"] = 0
                SUPP.clear()
                for sp_, rs_ in C.get("supp", ()):
                    if (rnd.random() < 0.5) if sp_ is None else CD.value(sp_, me, tg, spent)[0]:
                        SUPP.update(rs_)
                u_ = rnd.random()
                me.state["공명"] = 1 + sum(1 for q in SS["resonance"] if u_ < q)
                me.state["완전 공명"] = 1 + sum(1 for q in SS["resonance_abs"] if u_ < q)
                w_add = 0
                for w_ in C.get("weight", ()):
                    if w_["half"]:
                        w_add += w_["n"] if rnd.random() < 0.5 else 0
                        continue
                    sp_ = C["usable"](w_["spec"]) if w_["spec"] else None
                    if w_["spec"] and not sp_:
                        w_add += w_["n"] if rnd.random() < 0.5 else 0
                        continue
                    if not sp_:
                        w_add += w_["n"]
                        continue
                    g_, st_ = CD.value(sp_, me, tg, spent)
                    if st_ is not None:
                        w_add += min(w_["cap"] or 99, st_ * w_["n"]) if g_ else 0
                    elif g_ >= 1 or (g_ > 0 and rnd.random() < g_):
                        w_add += w_["n"]
                me.state["빈 가중치"] = max(0, (s.get("atk_weight") or 1) + w_add - SS["targets"])
                me.state["공격 대상"] = SS["targets"]
                for e in evs:   # "이 스킬에서 소모할 [X]": 보유량과 이 스킬의 소모 상한 중 작은 값
                    if e["who"] == "me" and e["op"] in ("use", "all"):
                        k_ = ("will", e["res"])
                        spent[k_] = spent.get(k_, 0) + (e["n"] if e["op"] == "use" else 99)
                for k_ in [k_ for k_ in spent if isinstance(k_, tuple)]:
                    spent[k_] = min(spent[k_], me.get(k_[1], any(e["cnt"] for e in evs if e["res"] == k_[1])))
                fire(evs, "전투 시작", me, tg)
                mates_(fast_)   # 나보다 먼저 치는 팀원은 전투 시작까지의 대상 상태로, 나머지는 내 공격이 끝난 상태로 친다
                me0 = Unit(caps, dual)   # 사용시 소모 전 상태 (소모 조건 판정용)
                me0.st, me0.sp = {k_: v_[:] for k_, v_ in me.st.items()}, me.sp
                life_tick(life, me, "use", shared, tg, mskip=mres_)
                cx.hand = hand   # 손에 남은 스킬 (쓴 스킬은 이미 빠짐): [버림]을 짠 스크립트가 cx.discard 로 버린다 (2026-12-11)
                hook("skill_use", s)
                fire(evs, "스킬 사용", me, tg)
                fire(pev, "스킬 사용", me, tg)
                fire(evs, "상시", me, tg)
                for b in s["buffs"]:   # 데이터의 [사용시] 부여는 스킬 단위 조건 판정 전에 (설명문 [사용시] 이벤트와 같은 때)
                    if b["when"] == "skill" and buff_at(b, "use"):
                        give_buff(b, C)
                # [사용시] 효과가 끝난 때의 장부: 스킬 단위 조건과 같은 때 ([사용시] 재사용 조건이 읽는다, 5차)
                use_st = ({k_: v_[:] for k_, v_ in me.st.items()}, {k_: v_[:] for k_, v_ in tg.st.items()}, me.sp)
                add = {"coin": 0.0, "final": 0.0, "base": 0.0, "clash": 0.0, "dmg": 0.0}
                coin_rules = {}
                win_rules, lose_rules = [], []   # [합 승리시]·[합 패배] 스킬·패시브 규칙: 합 결과가 난 뒤 판정 (전에는 버렸다)
                cfin = [0.0] * len(s["coins"])   # 스킬 단위 줄이 코인 하나에 준 최종·기본 위력 ("[사용시] … 마지막 코인의 최종 위력 +1")
                cdmg = [0.0] * len(s["coins"])
                cpw_ = [0.0] * len(s["coins"])   # 같은 줄의 코인 위력 (합에도 쓰인다)
                sn_ = int(s["slot"][1]) if (s.get("slot") or "")[:1] == "S" and s["slot"][1:].isdigit() else None

                def rule_f(r, me_):
                    """규칙 충족 정도. 문턱형은 0/1 로 굴리고, '대신' 갈래 조건이 맞으면 0."""
                    if "consume" in r:   # 소모는 같은 줄의 소모 이벤트가 이미 했다 (두 번 빼지 않는다)
                        k, cnt, n = r["consume"]
                        # 같은 줄의 소모량으로 판정한다: 스킬 누적 소모로 보면 "15 미만이면 10 소모하여 +2 / 15 소모하여 +3" 이 둘 다 켜졌다 (10609, 10612)
                        # (그 줄의 소모 이벤트가 조건에 막혀 안 돌았으면 0. 소모 이벤트가 없는 줄만 예전처럼 스킬 누적 소모로)
                        have_ = spent_line.get(r["line"], 0) if any(e_["line"] == r["line"] and e_["op"] in ("use", "all") for e_ in evs) else spent.get(k, 0)
                        f = cjudge(r, 1.0 if have_ >= n else 0.0)
                    else:
                        f = judge(r, me_, tg)
                        if 0 < f < 1 and not is_per(r):
                            # 문턱형 조건의 충족 비율(절반 처리 등)은 0/1 로 굴린다: 기댓값을 위력에 더하면 합 결과가 계단처럼 튄다
                            f = float(rnd.random() < f)
                    if f and r.get("unless") and any(CD.value(g_, me_, tg, spent)[0] for g_ in r["unless"]):
                        f = 0.0
                    return f

                crit_rules = []
                for r in rules + [r_ for r_ in prules if not r_["slots"] or sn_ in r_["slots"]]:
                    if r.get("crit"):
                        crit_rules.append(r)
                        continue
                    if r["coin"] is not None and r.get("reloc") and (r["mod"]["coin"] or r["mod"]["final"] or r["mod"]["base"]) and r["req"] not in ("win", "lose"):
                        f = rule_f(r, me0 if r["pre"] else me)
                        cpw_[r["coin"]] += r["mod"]["coin"] * f
                        cfin[r["coin"]] += (r["mod"]["final"] + r["mod"]["base"]) * f
                        cdmg[r["coin"]] += r["mod"]["dmg"] * f
                        continue
                    if r["coin"] is not None:
                        coin_rules.setdefault(r["coin"], []).append(r)
                        continue
                    if r["req"] == "win":
                        win_rules.append(r)
                        continue
                    if r["req"] == "lose":
                        lose_rules.append(r)
                        continue
                    f = rule_f(r, me0 if r["pre"] else me)
                    for k in add:
                        add[k] += r["mod"][k] * f
                db = def_bonus(deffx, me, s.get("slot") or "S3")
                sb = std_bonus(me, tg, s.get("atk_type_kr"), s.get("sin_kr"), s["coins"][0]["op"] == "ADD" if s["coins"] else True)
                for k in ("final", "clash", "dmg", "coin"):
                    db[k] += sb[k]
                db["lvl"] += sb["lvl"]
                # 합에 쓰는 내 공격 레벨 보너스: 정의의 공격 레벨 + [공격 레벨 증가] - [공격 레벨 감소] (+ 기프트). 대상 [방어 레벨 감소]는 피해에만 (합은 공격 레벨끼리)
                off_lv = db["lvl"] - tg.get("방어 레벨 감소") - me.get("공격 레벨 감소")
                for k in ("coin", "final", "base", "clash", "dmg"):
                    add[k] += db[k]
                if G:
                    gm_ = G.mods(s, turn, spent)
                    for k in ("coin", "final", "base", "clash", "dmg"):
                        add[k] += gm_[k]
                    db["lvl"] += gm_["lvl"]
                    off_lv += gm_["lvl"] - G.def_now   # 기프트 레벨 중 대상 방어 레벨 감소(def_now)는 합에서 뺀다
                coins = s["coins"]
                base = s["base_power"] + add["base"] + add["final"]
                cpow = [c["power"] + add["coin"] + cpw_[j] for j, c in enumerate(coins)]
                neg = coins[0]["op"] != "ADD"
                my_n, en_n = len(coins), E["n"]
                won = True
                # 파괴 불가 코인 (데이터 SuperCoin + 설명문 "…이면, 이 스킬의 모든 코인이 [파괴 불가 코인]으로 변경됨"):
                # 합에서 져도 부서지지 않고, 합에서 지면 맞은 뒤 코인 위력 1 로 공격한다 (게임 정의)
                unb_set = {j for j, c in enumerate(coins) if c.get("unbreakable")}
                if any(me.get(r_) >= n_ for r_, n_ in DEFUNB.items()):   # 정의가 주는 파괴 불가 ([검은 신의 가호] 25 이상, [아르뮈르 에비이예] 등)
                    unb_set = set(range(len(coins)))
                for u_ in C.get("unb", ()):
                    if (u_["half"] and rnd.random() >= 0.5) or (u_["spec"] and not CD.value(u_["spec"], me, tg, spent)[0]):
                        continue
                    if u_["kind"] == "all":
                        unb_set |= set(range(len(coins)))
                        continue
                    k_ = 1
                    if u_["expr"]:
                        k_ = C["parser"].expr_value(u_["expr"], me, tg, spent)
                        k_ = int(k_) if k_ is not None else (len(coins) if rnd.random() < 0.5 else 0)
                    j0 = len(coins) - 1 if u_["kind"] == "last" else u_["n"]
                    unb_set |= {j for j in range(j0, j0 - k_, -1) if 0 <= j < len(coins)}
                if G:   # 기프트가 바꾸는 파괴 불가 코인 (중지의 규율), 기프트의 '파괴 불가 코인 피해량' 판정에 넘김 (2026-12-11 기프트 Gemini 대조)
                    unb_set |= G.unb_extra(s)
                    G.unb = unb_set
                cracked = set()   # 합에서 진 파괴 불가 코인
                clashed = False
                bleed_n = 0 if B["stg"] else E["n"]   # 대상 [출혈] 발동 수: 일방 공격이면 적 스킬 코인 수, 흐트러진 보스는 공격하지 않음
                guard = 0
                if not s["can_clash"] and not B["stg"]:   # 합을 못 하는 스킬: 나를 노린 적 스킬도 일방으로 맞는다
                    enemy_hits(me, E["n"], sb["en"])
                    hurt = cx.hurt = True
                    fire(pev, "피격·수비", me, tg)
                if s["can_clash"] and not B["stg"]:
                    clashes += 1
                    clashed = True
                    for b in s["buffs"]:   # 데이터 StartDuel: 합 시작 때
                        if b["when"] == "skill" and buff_at(b, "duel"):
                            give_buff(b, C)
                    tgc_ = tg_bonus(TGFX, ident, s, tg, mres_)[1]   # 대상 고유 상태의 "합 위력 -1"
                    # 공격 레벨 차 합 위력: 내 공격 레벨(스킬 보정 + 버프) - 적 공격 레벨(enemy_level_diff - 대상 [공격 레벨 감소], 적 스킬 보정 0)
                    lvc_m, lvc_e = clash_level_power((s.get("offense_correction") or 0) + off_lv - (SS.get("enemy_level_diff", 0) - tg.get("공격 레벨 감소")))
                    while my_n > 0 and en_n > 0 and guard < 30:
                        guard += 1
                        p = heads_p(me.sp)
                        mine = base + add["clash"] + psv_pow + lvc_m
                        for i in range(len(coins) - my_n, len(coins)):
                            if rnd.random() < p:   # 앞면: 더하기 코인은 더하고, 빼기 코인은 뺀다
                                mine += cpow[i] if not neg else -abs(cpow[i])
                        his = E["base"] + sum(E["coin"] for _ in range(max(0, en_n - sb["para"])) if rnd.random() < 0.5) - sb["en"] - tgc_ + lvc_e
                        if mine > his:
                            en_n -= 1
                        elif his > mine:
                            if len(coins) - my_n in unb_set:
                                cracked.add(len(coins) - my_n)
                            my_n -= 1
                    won = my_n > 0
                    cx.won = won
                    me.state["합 횟수"] = guard
                    if G:
                        G.left = my_n
                        tot_kw += G.after_clash(won, guard)
                    # 출혈은 합을 한 번 진행할 때마다 발동하고, 합에서 이긴 적 코인은 남은 수만큼 공격하며 또 발동한다.
                    # 적이 합에서 지면 코인이 모두 깨져 공격하지 못한다 (2026-12-02 사용자 답)
                    bleed_n = guard + (en_n if not won else 0)
                    if not won:   # 합에서 이긴 적 코인이 남은 수만큼 자신을 친다 (파열·침잠은 enemy_hits 가 발동)
                        enemy_hits(me, en_n, sb["en"])
                    if won:
                        wins += 1
                        # 합 승리 정신력: 기본 10 에 합 횟수 1회당 +20% (2026-12-02 사용자 답)
                        sp_event(me, "win", guard)
                        for b in s["buffs"]:
                            if "WinDuel" in b["script"]:
                                give_buff(b, C)
                        fire(evs, "합", me, tg, won=True)
                        fire(pev, "합", me, tg, won=True)
                    else:
                        sp_event(me, "lose", guard)
                        hurt = cx.hurt = True
                        for b in s["buffs"]:
                            if "LoseDuel" in b["script"]:
                                give_buff(b, C)
                        fire([e_ for e_ in evs if e_["req"] == "lose"], "합", me, tg, won=False)
                        # 적 코인의 출혈 발동은 턴 끝의 bleed_n 회에서 센다 (합 진행 횟수 + 합에서 이겨 남은 적 코인 수)
                        fire(pev, "피격·수비", me, tg)
                lost_atk = clashed and not won and bool(unb_set)
                for r in (win_rules if won and clashed else lose_rules if lost_atk else ()):
                    # "[합 승리시] 피해량 +30%", "[합 승리시] 합 횟수 1 당 피해량 +5% (최대 50%)", "[합 패배] 최종 위력 +5"
                    f = rule_f(r, me)
                    add["dmg"] += r["mod"]["dmg"] * f
                    base += (r["mod"]["base"] + r["mod"]["final"]) * f
                    cpow = [c_ + r["mod"]["coin"] * f for c_ in cpow]
                if won or lost_atk:
                    for b in s["buffs"]:   # 데이터 BeforeAttack: 공격 시작 전
                        if b["when"] == "skill" and buff_at(b, "before"):
                            give_buff(b, C)
                    fixed = cracked if won else unb_set   # 합에서 진 파괴 불가 코인: 코인 위력 1 로 공격
                    atk = [i for i in range(len(coins)) if (won and i >= len(coins) - my_n) or i in fixed]
                    p = heads_p(me.sp)
                    power = base
                    lvl = s.get("offense_correction", 0) or 0
                    lvl += db["lvl"]
                    if G and won:   # 기프트의 "합 승리 시 / 일방 공격 시" 피해량·공격 레벨 (합 횟수와 남은 코인 수로)
                        G.left = my_n
                        pd_, pl_ = G.post_clash(s, guard, my_n)
                        add["dmg"] += pd_
                        lvl += pl_
                    lvlf = 1 + lvl / (abs(lvl) + 25)
                    ru, rbon = reuse_for(s)
                    pre_hit = {}   # 코인 i 적중 이벤트 직전 장부 (재사용 조건 판정용)

                    def strike(i, power, head, re_):
                        """코인 한 번 적중: 피해, [적중시] 부여, 코인 적중 이벤트. re_ 는 재사용된 코인 ([재사용 적중시] 효과도 낸다)."""
                        nonlocal tot_dmg, tot_kw
                        cadd, padd = cdmg[i], cfin[i]
                        crit = rnd.random() < min(1.0, me.get("Breath") * 0.05)
                        if G and not crit and G.crit_force(s):
                            crit = True
                        fire(evs, "코인 적중", me, tg, coin=i, head=head, crit=crit, reuse=re_, prehit=True)
                        me.state["스킬 위력"] = power   # "피해량 +(이 스킬의 위력 x 5)%"
                        for r in coin_rules.get(i, []):
                            if r.get("prev_req") and not prev_hc.get((i - 1, r["prev_req"])):
                                continue   # "[앞면 적중시] 다음 코인 위력 +2": 앞 코인이 앞면(크리티컬)으로 적중했을 때만
                            if (r["req"] == "head" and not head) or (r["req"] == "tail" and head) or (r["req"] == "crit" and not crit) or (r["req"] == "crithead" and not (crit and head)) or (r["req"] == "win" and not won) or (r["req"] == "lose" and won) \
                                    or (r.get("reuse_only") and not re_):   # "[재사용 적중시] 피해량 +30%": 재사용된 코인에만 (전에는 모든 적중)
                                continue
                            f = cjudge(r, 1.0 if me.get(r["consume"][0], r["consume"][1]) >= r["consume"][2] else 0.0) if "consume" in r else judge(r, me, tg)
                            if f and r.get("unless") and any(CD.value(g_, me, tg, spent)[0] for g_ in r["unless"]):
                                f = 0.0
                            cadd += r["mod"]["dmg"] * f
                            # 코인 줄의 위력 ("[코인 시작 시] [X] 1당, 이 코인의 최종 위력 +1", "[앞면 적중시] 다음 코인 위력 +2"): 이 코인 피해에 (전에는 버렸다)
                            padd += (r["mod"]["final"] + r["mod"]["base"]) * f + (r["mod"]["coin"] * f if head else 0.0)
                        if re_:
                            cadd += sum(x for x, need_head, only_cond in rbon.get(i, []) if (head or not need_head) and (not only_cond or rnd.random() < rc_))
                        # 앞 코인이 건 취약·속성 취약·방어 레벨 감소는 같은 스킬의 다음 코인에 바로 반영된다 (2026-12-02 사용자 답)
                        sb2 = std_bonus(me, tg, s.get("atk_type_kr"), s.get("sin_kr"), s["coins"][0]["op"] == "ADD" if s["coins"] else True)
                        lvl2 = lvl + sb2["lvl"] - sb["lvl"]
                        lvlf2 = 1 + lvl2 / (abs(lvl2) + 25)
                        if G:
                            cadd += G.coin_dmg(s, i)
                        # 기프트가 있으면 정적 배율 = 1 + 내성 몫 + 치명타 몫 (더하기, 위키 Damage Formula). 없으면 예전 그대로 치명타 1.2
                        cbon = 0.0
                        if crit:   # 크리티컬 피해량 +X%: 치명타 몫(0.2)에 더한다
                            for r in crit_rules:
                                # "[크리티컬 앞면 적중 시]" 는 크리티컬이면서 앞면일 때만 (2026-12-11 Gemini 대조, 전에는 앞면만 보았다)
                                if (r["coin"] is not None and r["coin"] != i) or (r["req"] == "head" and not head) or (r["req"] == "crithead" and not head) or (r["req"] == "win" and not won) or (r["req"] == "lose" and won):
                                    continue
                                cbon += r["mod"]["dmg"] * judge(r, me, tg)
                        cadd += tg_bonus(TGFX, ident, s, tg, mres_)[0]   # 대상 고유 상태의 "받는 피해량 +N%" (정의, 2026-12-07)
                        d = max(0, power + padd) * lvlf2 * (1 + add["dmg"] + sb2["dmg"] - sb["dmg"] + psv_dmg + cadd) * ((G.static(s, crit) + cbon) if G else (1.2 + cbon if crit else 1.0))
                        if B["stg"]:   # 흐트러진 보스: 물리 내성 1 -> 2/2.5/3 (내성 항 더하기, 위키 Damage Formula)
                            d *= 1 + STG_BON[B["stg"]] / lvlf2
                        if C.get("ally_only"):
                            d = 0.0
                        me.state["_hit"] = d
                        for v_, sp_, h_ in C.get("steal", ()):   # 스킬 단위 흡혈: 코인 적중마다
                            if (h_ and rnd.random() >= 0.5) or (sp_ and not CD.value(sp_, me, tg, spent)[0]):
                                continue
                            vital(me, "steal", v_, d)
                        if me.get("Laceration"):   # 자신의 출혈: 코인으로 공격할 때마다 위력만큼 피해 (문턱은 넘기지 않음), 횟수 1 감소
                            lose_hp(me, me.get("Laceration"), stg=False)
                            me.tick("Laceration")
                        if crit:
                            me.tick("Breath")
                        tot_dmg += d
                        for b in s["buffs"]:
                            if b["when"] != f"coin{i + 1}":
                                continue
                            sc = b["script"]
                            if ("Head" in sc and not head) or ("Tail" in sc and head) or ("Critical" in sc and not crit) or (RU.reuse_only_buff(b) and not re_):
                                continue
                            give_buff(b, C)
                        pre_hit[i] = ({k_: v_[:] for k_, v_ in me.st.items()}, {k_: v_[:] for k_, v_ in tg.st.items()})
                        fire(evs, "코인 적중", me, tg, coin=i, head=head, crit=crit, reuse=re_)
                        fire(pev, "코인 적중", me, tg, head=head, crit=crit)
                        hook("coin_hit", s, i, head, crit)
                        if G:
                            x_, k_ = G.coin_hit(s, i, head, crit, d)
                            tot_dmg += x_
                            tot_kw += k_
                        if tg.get("Burst"):
                            tot_kw += tg.get("Burst") * (1 + tg_kw_bonus(TGFX, tg, "Burst"))
                            tg.tick("Burst")
                        if tg.get("Sinking"):
                            tot_kw += tg.get("Sinking") * (1 + tg_kw_bonus(TGFX, tg, "Sinking"))
                            tg.tick("Sinking")
                            fire(pev, "침잠 발동", me, tg)   # "적이 [침잠] 피해를 받으면 …"
                        return crit

                    fh_ = G.force_head(s) if G else None   # 기프트가 공격 코인 앞면(빼기 코인은 뒷면)을 고정 (애달픈 날숨)
                    prev_hc = {}   # (코인 번호, 'head'|'crit') -> 그 코인 결과: "다음 코인" 줄의 조건
                    for i in atk:
                        cp_i = 1 if i in fixed else cpow[i]
                        pre = power
                        head = rnd.random() < p if fh_ is None else fh_
                        if head:
                            power += cp_i if not neg else -abs(cp_i)
                        crit = strike(i, power, head, False)
                        prev_hc[(i, "head")], prev_hc[(i, "crit")] = head, crit
                        # 코인 재사용 (pipeline/reuse.py): 규칙마다 조건을 한 번 따지고, 발동 시점(적중·앞면·크리티컬·확률)이 맞는 동안 상한까지 다시 던진다
                        rules_i = [r for r in ru if r["coin"] == i]
                        if not rules_i:
                            continue
                        last_h, last_c, any_re = head, crit, False
                        for r in sorted(rules_i, key=lambda r: r["kind"] == "chain"):
                            if r["sp_min"] is not None and me.sp < r["sp_min"]:
                                continue
                            if r["kind"] == "chain" and not any_re:
                                continue
                            n_r = r["n"]
                            if r["cond"] or r["var"]:
                                # 조건을 읽을 수 있으면 실제 자원으로 판정하고 ('[X] - 1)만큼'·'N당' 은 횟수도), 못 읽으면 reuse_cond 확률
                                if "spec" not in r:
                                    r["spec"] = C["usable"](C["parser"].parse(r["cond_line"], r["cond_header"]) or None)
                                if r["spec"]:
                                    me_, tg_ = me, tg
                                    if r["kind"] == "use":
                                        # "[사용시] 대상의 [파열]이 15, [파열] 횟수가 3 이상이면, … 마지막 코인을 재사용": 쓸 때의 장부로 판정 (5차)
                                        me_, tg_ = Unit(me.caps, me.dual), Unit(tg.caps, is_tg=True)
                                        (me_.st, tg_.st, me_.sp), me_.state, tg_.state = use_st, me.state, tg.state
                                        if "소모" in r["text"] + (r.get("cond_header") or ""):   # "[X]를 10을 초과하는 만큼 소모하여 / - 소모한 수치가 20이면": 자기 장부는 소모 전
                                            me_.st, me_.sp = me0.st, me0.sp
                                    elif "소모" in r["text"] and i in pre_hit:
                                        # "[호흡]이 30 이상이면, [호흡] 10 소모하여 코인 1회 재사용": 같은 줄 소모 이벤트가 먼저 돌았으니 소모 전 값으로 판정
                                        me_, tg_ = Unit(me.caps, me.dual), Unit(tg.caps, is_tg=True)
                                        (me_.st, tg_.st), me_.state, tg_.state, me_.sp = pre_hit[i], me.state, tg.state, me.sp
                                    g_, st_ = CD.value(r["spec"], me_, tg_, spent)
                                    rk_ = rrate.setdefault(f"{s['id']}:{r['_i']}", [0, 0.0])
                                    rk_[0] += 1
                                    if not g_ or st_ == 0:
                                        continue
                                    if st_ is not None:
                                        n_r = min(n_r, st_)
                                    rk_[1] += n_r / max(1, r["n"])
                                elif rnd.random() >= rc_:
                                    continue
                            for _k in range(n_r):
                                kd = r["kind"]
                                if kd == "head" or (kd in ("crit", "chain") and r["head"]):
                                    if not last_h:
                                        break
                                if kd == "crit" and not last_c:
                                    break
                                if kd == "prob" and rnd.random() >= (r["p0"] or 0) + r["bonus"] * min(5, sum(1 for v_ in tg.st.values() if v_)):
                                    break
                                h2 = rnd.random() < heads_p(me.sp)
                                pw2 = pre + ((cp_i if not neg else -abs(cp_i)) if h2 else 0)
                                last_c = strike(i, pw2, h2, True)
                                last_h, any_re = h2, True
                                reuses += 1
                    fire(evs, "공격 종료", me, tg)
                    fire(pev, "공격 종료", me, tg)
                    for b in s["buffs"]:   # 데이터 EndAttack·EndSkill·SucceedAttack: 공격 종료 때
                        if b["when"] == "skill" and buff_at(b, "end"):
                            give_buff(b, C)
                    hook("attack_end", s)
                    if G:
                        tot_kw += G.attack_end(s)
                    life_tick(life, me, "after", shared, mskip=mres_)
            mates_(TEAM_N - fast_)
            if not B["stg"] and rnd.random() < FREE:   # 다른 적 슬롯이 일방으로 자신을 침 (확률 enemy_free, 가정)
                enemy_hits(me, E["n"])
                hurt = cx.hurt = True
                fire(pev, "피격·수비", me, tg)
            for _ in range(bleed_n):
                if tg.get("Laceration"):
                    x_ = tg.get("Laceration") + (G.on_bleed(tg.get("Laceration")) if G else 0)
                    tot_kw += x_
                    bleed_sum += x_
                    tg.tick("Laceration")
                    fire(pev, "출혈 발동", me, tg)
            fire(evs, "턴 종료", me, tg)
            fire(pev, "턴 종료", me, tg)
            hook("turn_end")
            if G:
                tot_kw += G.turn_end(turn)
                if hand and G.take_drop():   # 기프트의 [버림] (캐스크 스피리츠): 손에 남은 스킬 중 등급이 가장 낮은 1개를 버리고 다음 턴 새로 뽑음
                    hand.sort(key=lambda s_: s_["tier"])
                    hand.pop(0)
            life_tick(life, me, "end", shared, mskip=mres_, sskip=mres_)
            life_tick(life, tg, "end", sskip=mres_)
            for w_, r_, n_, dup_ in ZT:   # 정의문이 같은 증가를 내면 (장부에 있을 때) 그쪽만
                if w_ == "end" and not (dup_ and r_ in me.st):
                    me.add(r_, n_)
            for k in [k for k in me.st if k in decay and (k in me.dual or k == "Charge")]:
                v = me.st[k]
                v[1] = max(0, v[1] - 1)
                if v[0] <= 0 and v[1] <= 0:
                    me.st.pop(k)
            if tg.get("Combustion"):   # 기프트 시뮬(giftsim)은 턴 종료 [화상] 발동을 화상을 거는 팀원 수로 나눈 몫만 센다 (burn_w)
                tot_kw += (tg.get("Combustion") * G.burn_w + G.on_burn(tg.get("Combustion")) * G.burn_w) if G else tg.get("Combustion")
                tg.tick("Combustion")
            if me.get("Combustion"):   # 자신에게 쌓인 화상도 턴 종료에 발동 (자기 체력 피해, 패시브가 막으면 흐트러짐·1 미만 없음), 횟수 1 감소
                b_ = burn_taken(me.get("Combustion"), burn_cut, 100 * me.hp / HPMAX)   # 패시브 "[화상] 효과로 받는 피해량 -N% (소수점 버림)"
                lose_hp(me, b_, stg=not burn_safe, floor=1.0 if burn_safe else None)
                me.tick("Combustion")
            w_ = me.st.get("Breath")
            if w_:   # [호흡]: 턴 종료 시 횟수 1 감소 (게임 정의, 크리티컬 때 감소와 별개, 2026-12-07 전에는 빠짐)
                w_[1] -= 1
                if w_[1] <= 0:
                    del me.st["Breath"]
            for u_ in (me,):   # 자신에게 쌓인 진동도 "{1}턴 동안" (횟수 1 감소)
                w_ = u_.st.get("Vibration")
                if w_:
                    w_[1] -= 1
                    if w_[1] <= 0:
                        del u_.st["Vibration"]
            v_ = tg.st.get("Vibration")
            if v_:   # 진동은 "{1}턴 동안": 턴 종료에 횟수 1 감소 (tick 이 아니라 직접: 팀 공급 측정에서 자기 타격 감소로 세지 않게)
                v_[1] -= 1
                if v_[1] <= 0:
                    del tg.st["Vibration"]
            if "Vibration" not in tg.st:   # 진동이 사라지면 특수 진동 표식도 사라진다
                for k_ in [k_ for k_ in tg.st if k_ in ("진폭 변환", "진폭 얽힘") or k_.startswith("진동 - ")]:
                    del tg.st[k_]
            # 보스 흐트러짐 진행: 나보다 느린 팀원 몫 + 이번 턴 내 문턱 피해(진동 폭발 환산 제외, 출혈은 2026-12-11 부터 셈) + 진동 폭발로 올린 문턱
            if G:   # 기프트가 일으킨 진동 폭발의 흐트러짐 손상 (폭우 턴 종료, 예지안·카포·트리코른·엇낀 시간 …)
                B["tb"] += G.take_tb()
            # 출혈 피해는 그 순간 문턱을 터뜨리지 않지만 체력을 문턱 아래로 내리고, 문턱 아래에서 맞으면 흐트러진다 (위키 Combat
            # "Being hit while their current HP is below an untriggered Stagger Threshold"). 보스는 한 턴에도 여러 번 맞으므로
            # 출혈 피해도 문턱 피해로 센다 (2026-12-11 Gemini 가정 검토. 전에는 출혈을 문턱에서 뺐다)
            thr_ = tot_dmg + tot_kw - tb_sum - mark_thr
            thr_sum += thr_
            stg_team += V_STG * (thr_ + B["tb"] + B["sd"])   # 코인 "흐트러짐 손상"도 문턱 몫 (키워드 몫은 아님)
            # 그중 키워드가 당긴 몫: 상태이상 피해(화상·파열·침잠 …)로 넘긴 문턱 + 진동 폭발로 올린 문턱 (2026-12-07, 키워드 기준으로 간다)
            stg_kw += V_STG * (thr_ - (tot_dmg - mark_hit) + B["tb"])
            # 기프트 시뮬(giftsim)은 기프트로 부푼 피해가 팀 평균(기프트 없음)과 단위가 달라 내 몫도 팀 평균 속도로 둔다 (흐트러짐 빈도는 기프트 없음과 같게)
            B["lost"] += P_B * (TEAM_N - fast_) / (TEAM_N + 1) + (100 * thr_ / H_B if G is None else P_B / (TEAM_N + 1))
            B["raise"] += 100 * (B["tb"] + B["sd"]) / H_B
            cross_(turn)
            if me.sp <= -45:
                panic = True
            for u in (me, tg):
                for k in [k for k in u.st if k in ot]:
                    del u.st[k]
        curve[turns - 1] += tot_dmg + tot_kw - mark_
        surv += max(-1.0, me.hp / HPMAX)
        sup_cnt += sum(v_ * (0.5 if k_ == "Vibration" else 1) for k_, v_ in tg.given.items())   # 진동은 폭발 환산(위력의 절반)과 같은 셈
        xseen, xvia = {}, {}
        for k_, t__ in xlog:
            v_ = "main"
            if isinstance(k_, tuple):   # 스크립트 추가 공격: 기본 위력·코인이 같은 스킬
                k_, v_ = XSIG.get(k_[1:], f"{k_[1]}+{'/'.join(str(c_) for c_ in k_[2])}"), "hit"
            xseen.setdefault(k_, []).append(t__)
            xvia.setdefault(k_, set()).add(v_)
        for k_, ts_ in xseen.items():
            st_ = xstat.setdefault(k_, {"n": 0, "tri": 0, "first": 0, "turns": [0] * turns, "gap": 0, "ng": 0, "via": set()})
            st_["via"] |= xvia[k_]
            st_["n"] += len(ts_)
            st_["tri"] += 1
            st_["first"] += ts_[0]
            dts = sorted(set(ts_))
            for t__ in dts:
                st_["turns"][t__] += 1
            for a_, b_ in zip(dts, dts[1:]):
                st_["gap"] += b_ - a_
                st_["ng"] += 1
    n = trials * turns
    xuse = {str(k_): {"name": XNAME.get(k_, k_ if isinstance(k_, str) else ""), "via": "/".join(sorted(v_["via"])),
                      "per_battle": round(v_["n"] / trials, 2),                 # 전투(8턴)당 사용 횟수
                      "battles": round(v_["tri"] / trials, 3),                  # 한 번이라도 쓴 전투 비율
                      "first": round(v_["first"] / v_["tri"] + 1, 2),           # 처음 쓴 턴 평균 (1부터)
                      "gap": round(v_["gap"] / v_["ng"], 2) if v_["ng"] else None,   # 다시 쓰기까지 턴 수 평균
                      "by_turn": [round(x_ / trials, 3) for x_ in v_["turns"]],  # 턴마다 쓴 전투 비율
                      **({"guess": True} if k_ in xguess else {})}
            for k_, v_ in xstat.items()}
    return {"sim_dmg": round(tot_dmg / n, 2), "sim_kw": round(tot_kw / n, 2), "sim_total": round((tot_dmg + tot_kw) / n, 2),
            "sim_clash": round(wins / clashes, 3) if clashes else None, "sim_unparsed": round(unp, 3),
            "sim_transform": round(transforms / n, 3), "sim_panic": round(panics / n, 3), "sim_shared": 1 if shared else 0,
            "sim_xuse": xuse,
            "sim_reuse": round(reuses / n, 3), "sim_curve": [round(c_ / trials, 2) for c_ in curve],
            # 팀 자원 (2026-12-07): 생존(전투 끝 체력/최대, 음수는 사망 뒤 더 맞은 몫), 받은·회복 체력, 흐트러짐, 정신력, 아군 회복,
            # 보스 흐트러짐 팀 몫(문턱 피해 x V_STG), 문턱 피해(진동 폭발 환산 제외, 출혈 포함), 진동 폭발 환산 키워드 피해
            "sim_surv": round(surv / trials, 3), "sim_dead": round(deaths / trials, 3), "sim_taken": round(taken / n, 2),
            "sim_heal": round(healed / n, 2), "sim_staggered": round(my_stg / trials, 3), "sim_sp": round(sp_sum / n, 2),
            "sim_ally_sp": round(ally_sp / n, 2), "sim_ally_hp": round(ally_hp / n, 2), "sim_stg_team": round(stg_team / n, 2),
            "sim_stg_kw": round(stg_kw / n, 2),
            "sim_boss_stg": round(boss_stg / trials, 3), "sim_thr": round(thr_sum / n, 2), "sim_tb": round(tb_sum / n, 2),
            "sim_bleed": round(bleed_sum / n, 2),
            # 팀 기여 (2026-12-23): 턴마다 대상에게 준 상태 횟수 (횟수 1 = 그 키워드가 한 번 더 발동 = 팀 공급 위력 상한만큼의 피해),
            # 받는 피해 증가로 팀원이 더 넣는 직접 피해, 팀원이 발동시키는 고유 효과 피해. 지원 기준(score.py)이 쓴다
            "sim_sup": round((TEAM_KW_CAP[0] * sup_cnt + sup_dmg + sup_fx) / n, 2),
            "sim_sup_cnt": round(sup_cnt / n, 3), "sim_sup_dmg": round(sup_dmg / n, 2), "sim_sup_fx": round(sup_fx / n, 2),
            "sim_reuse_rate": {k: round(v[1] / v[0], 3) for k, v in rrate.items() if v[0] >= 20},
            # 메커니즘 스크립트의 REAL: 모형이 그 자원을 다 넣어도 8턴 안에 못 채우는 조건 (절반으로 돌리지 않고 실제 값 0 그대로)
            "sim_never": sorted(k for k in [k for k, v in seen.items() if v[0] >= NEVER_MIN and v[1] == 0]
                                + [f"u|{k}" for k, v in rrate.items() if v[0] >= NEVER_MIN and v[1] == 0]
                                if k not in (getattr(MX.get(ident["id"]), "REAL", None) or ()))}


def strip_lines(ident, pred):
    """설명문에서 pred 에 걸리는 줄을 뺀 사본 (효과 하나를 끄고 다시 돌려 그 효과의 몫을 재기 위해)."""
    j = copy.deepcopy(ident)
    for k in ("passives", "support_passives", "skills", "extra_skills", "defense_skills"):
        for x in j.get(k, []):
            x["desc_kr"] = "\n".join(l for l in x.get("desc_kr", "").split("\n") if not pred(l.strip()))
            for c in x.get("coins", []):
                c["desc_kr"] = ["\n".join(l2 for l2 in l.split("\n") if not pred(l2.strip())) for l in c.get("desc_kr", [])]
    return j


def coverage_one(i, r, defs, text, tcount, trials=60):
    """coverage() 의 인격 하나 몫 (병렬 실행용)."""
    import audit
    full = run_identity(i, r, "boss", defs, seed=i["id"], trials=trials)
    if not full:
        return None
    own = {t for t in re.findall(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", text) if tcount.get(t, 0) <= 10}
    cats = [(n, rx.search) for n, _, rx in audit.CATS]
    if own:
        cats.append(("고유 자원·전용 효과", lambda l, own=own: any(f"[{t}]" in l for t in own)))
    res = {}
    for n, hit in cats:
        if not any(hit(l) for _, l in audit.lines_of(i)):
            continue
        ab = run_identity(strip_lines(i, lambda l, hit=hit: bool(hit(l))), r, "boss", defs, seed=i["id"], trials=trials)
        same = all(ab[k] == full[k] for k in ("sim_dmg", "sim_kw", "sim_clash"))
        res[n] = {"used": not same, "d": round((full["sim_total"] - ab["sim_total"]) / max(full["sim_total"], 0.01), 3),
                  "c": round((full["sim_clash"] or 0) - (ab["sim_clash"] or 0), 3)}
    return res


def cover_texts(ids):
    import audit
    texts = {i["id"]: " ".join(l for _, l in audit.lines_of(i)) for i in ids}
    tcount = {}
    for tx in texts.values():
        for t in set(re.findall(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", tx)):
            tcount[t] = tcount.get(t, 0) + 1
    return texts, tcount


def coverage(ids, rows, defs, trials=60):
    """'점수에 반영되지 않은 효과'(audit.py 분류)마다 그 줄을 지우고 다시 돌려, 시뮬레이터가 그 효과를 실제로 쓰는지와 몫을 잰다.
    같은 시드라 효과를 안 쓰면 결과가 똑같이 나온다. d = 턴당 피해(직접+키워드) 중 그 효과의 몫, c = 합 승률 차이."""
    texts, tcount = cover_texts(ids)
    out = {}
    for i in ids:
        res = coverage_one(i, rows.get(i["id"], {}), defs, texts[i["id"]], tcount, trials)
        if res is not None:
            out[i["id"]] = res
    return out


NEED_KW = ("출혈", "파열", "진동", "화상", "침잠")


def keyword_need(ident, row, defs, trials=60):
    """키워드 의존도: 팀원이 대상에게 K 를 쌓아 줄 때와 아닐 때의 턴당 직접 피해 차이 ÷ 쌓아 줄 때 직접 피해.
    진동은 진동 폭발 피해가 키워드 피해로 잡히므로 키워드 피해 차이도 넣는다. 덱 시너지의 키워드 공급 항목이 쓴다."""
    out = {}
    off = run_identity(ident, row, "boss", defs, seed=ident["id"], trials=trials, supply=[])
    if not off:
        return {}
    for k in NEED_KW:
        on = run_identity(ident, row, "boss", defs, seed=ident["id"], trials=trials, supply=[KW[k]])
        a, b = on["sim_dmg"], off["sim_dmg"]
        if k == "진동":
            a, b = a + on["sim_kw"], b + off["sim_kw"]
        out[k] = round(max(0.0, (a - b) / max(a, 0.01)), 3)
    return out


def kw_block(names, dual, defs):
    """끌 키워드 자원: 기본 키워드 + [충전]이면 그 인격의 특수 충전 자원([보존]·[맥동] 등, 정의문 "특수 충전"·"충전 위력 및 횟수를 … 동일하게").
    특수 진동("진동 - X")은 Unit.add 가 [진동]과 같이 막는다."""
    blk = {KW[k] for k in names if k in KW}
    if "Charge" in blk:
        blk |= {r for r in dual if any(key(n) == r and re.search(r"특수 충전|충전 위력 및 횟수를", d) for n, d in defs.items())}
    return frozenset(blk)


def kw_part(o):
    """턴당 키워드가 낼 수 있는 몫: 직접 피해 + 상태이상 피해(진동 폭발 환산 제외) + 키워드가 당긴 흐트러짐 팀 몫."""
    return o["sim_dmg"] + o["sim_kw"] - (o.get("sim_tb") or 0.0) + (o.get("sim_stg_kw") or 0.0)


def keyword_value(ident, row, defs, full, trials=200):
    """키워드 값 (2026-12-07, 키워드 기준 시뮬 몫): 인격의 키워드(keywords_kr)를 모두 끄고 같은 씨앗으로 다시 돌려 줄어드는 턴당 몫.
    끄면 자신·팀원 공급·아군 공급 누구도 그 키워드를 얻거나 걸지 못한다. 줄어드는 몫 = 상태이상 피해 + 키워드가 당긴 흐트러짐 팀 몫
    + 키워드 조건·소모로 커지던 직접 피해([호흡] 치명타, [충전]·[보존] 소모 위력, 대상 키워드 문턱 …). 진동·호흡·충전처럼 피해를 직접 내지 않는
    키워드도 같은 단위(턴당 피해)로 잡힌다. 키워드가 없으면 0."""
    names = [k for k in (ident.get("keywords_kr") or []) if k in KW]
    if not names or not full:
        return {"sim_kwv": 0.0, "sim_kwv_off": round(kw_part(full), 2) if full else 0.0}
    off = run_identity(ident, row, "boss", defs, seed=ident["id"], trials=trials, block=names)
    if not off:
        return {"sim_kwv": 0.0, "sim_kwv_off": 0.0}
    return {"sim_kwv": round(max(0.0, kw_part(full) - kw_part(off)), 2), "sim_kwv_off": round(kw_part(off), 2),
            "sim_kwv_dmg": round(full["sim_dmg"] - off["sim_dmg"], 2)}


ID_TITLE = {}   # 인격 id -> "소속 이름 수감자" (다른 인격 이름이 걸린 줄 찾기, load_defs 가 채움)
ID2NAME = {}   # 원본 버프 id(영문) -> 한국어 이름 (데이터의 buffs 는 영문 id, 설명문 조건은 한국어 이름)


REFRESH = set()
ASSOC_N = {}   # 소속 이름 -> 그 소속 인격을 가진 수감자 수
TEAM_SPD = [(3, 6)]   # 인격들의 속도 범위 목록: 팀원 속도를 여기서 뽑는다 ("대상이 이번 턴에 피해를 받은 상태면")
TEAM_MIX = {}   # 키워드 덱(영문 이름, None 은 전체)의 편성 스킬 속성·공격 유형 비중 {"탐식": 0.26, ..., "참격": 0.49, ...}: 대상 상태가 팀원 피해를 늘리는 몫 (team_taken)
DEF_DOWN = {"방어 레벨 감소": 1.0}   # 대상의 방어 레벨을 수치 1당 낮추는 상태 (정적 데이터 DefAdderByStack: [흑염] 1, [진동 - 붕괴] 진동 위력당 0.25 …). load_defs 가 채운다
TEAM_ATK = (["참격", "관통", "타격"], [1, 1, 1])   # 인격들의 편성 스킬 공격 유형 분포 ("조작 패널에서 다음 스킬이 타격 스킬이면")
TEAM_N = 5   # 같이 싸우는 팀원 수
TEAM_DMG = []   # 팀원 한 명이 턴마다 보스에게 주는 (흐트러짐 문턱 피해, 직접 피해): main 의 사전 실행이 잰다. 비면 config sim_state.team_dmg (2026-12-07)
# 거울 던전 스킬 교체 (2026-12-07 사용자 "거울던전에는 스킬교체라 해가지고 다른 스킬로 교체가 가능한거 알지?", 카드 "스킬 교체 + 덱 키워드 묶음"):
# 상점에서 공격 스킬 1장을 다른 스킬로 바꾼다 (위키 Mirror Dungeon 상점 표: 1스킬→2스킬 45, 2스킬→3스킬 75, 1스킬→3스킬 120 코스트,
# 슈퍼 상점 'ID 스킬 탐색'은 인격·스킬을 직접 고름). 인격마다 교체 1회(인격당 한도는 위키에 없어 가정) 중 보스 시뮬 8턴 평균 피해(sim_total)가
# 가장 큰 것을 고른다. 셋 다 손해면 교체하지 않는다. main 이 data/md_swap.json 에 쓰고, score.py(거울 던전 기준 회전 값)와 giftsim.py 가 읽는다.
MD_SWAPS = {"S1→S2": (-1, 1, 0), "S2→S3": (0, -1, 1), "S1→S3": (-1, 0, 1)}


def md_counts(ident):
    """스킬 덱 장수 (S1, S2, S3 순)."""
    return tuple(s["deck_count"] for s in sorted((s for s in ident["skills"] if s.get("deck_count", 0) > 0), key=lambda s: s.get("slot", "")))


def md_ident(ident, counts):
    """스킬 덱 장수를 counts (S1, S2, S3 순) 로 바꾼 인격 사본. counts 가 없거나 지금과 같으면 그대로 돌려준다."""
    if not counts or tuple(counts) == md_counts(ident):
        return ident
    out = dict(ident)
    sk = [dict(s) for s in ident["skills"]]
    for s, n in zip(sorted((s for s in sk if s.get("deck_count", 0) > 0), key=lambda s: s.get("slot", "")), counts):
        s["deck_count"] = n
    out["skills"] = sk
    return out


def load_md_swap(D=None):
    """data/md_swap.json -> {인격 id: 교체한 스킬 덱 장수 (S1, S2, S3)}. 파일이 없으면 빈 dict (교체 없음)."""
    p = os.path.join(D or os.path.join(ROOT, "data"), "md_swap.json")
    if not os.path.exists(p):
        return {}
    return {int(k): tuple(v["deck"]) for k, v in json.load(open(p, encoding="utf-8")).items() if v.get("kind")}
VOLATILE = set()   # 한 턴짜리 버프 (정적 데이터 buffClass VolatileBuff): 전역 정의문 사전이 쓰는 버프 id 기준 (2026-12-21)
SELF_TICK = {}   # 버프 id -> [(start|end, 양)]: 정적 데이터 GiveBuffOnRoundStart/End 가 자기 자신을 주는 계수기 ([시[始]] 턴 종료 1 등, 2026-12-07)
BUFF_ST = {}   # 원본 버프 id -> 정적 버프 데이터 항목 (static-data/buff, 첫 항목)
DEF_BY_ID = {}   # 원본 버프 id -> (이름, 정의문) (KR_Bufs*, 본편 KR_Bufs.json 먼저)
DEF_ID = {}   # 이름 -> 전역 정의문 사전이 그 이름에 쓰는 원본 버프 id
IDENT_DEF_IDS = {}   # 인격 id -> {이름: 버프 id}: 그 인격이 가리키는 버프가 같은 이름의 전역 정의와 다른 판일 때 (ident_defs)
CAP_DEFAULT = 99   # Unit.add 의 기본 상한: 정적 maxStack 이 이보다 작을 때만 상한으로 쓴다
_KR_REF = re.compile(r"\[([A-Za-z0-9_]+)\]")


class Defs(dict):
    """정의문 사전 (이름 -> 정의문). ids: 이름 -> 그 정의문의 원본 버프 id (정적 데이터 대조용, 2026-12-21)."""
    ids = None


def _kr_items(kr, prefix):
    out = {}
    for f in sorted(glob.glob(os.path.join(kr, prefix + "*.json"))):
        try:
            for it in json.load(open(f, encoding="utf-8-sig")).get("dataList", []):
                if isinstance(it, dict) and "id" in it:
                    out.setdefault(it["id"], it)
        except Exception:
            pass
    return out


def ident_buff_refs(ident, ks=None, kp=None):
    """인격 하나가 가리키는 원본 버프 id, 우선순위 순서의 묶음: (스킬 부여 데이터 id, 스킬 원문 id, 패시브 원문·시작 버프 id).
    원문은 story-data KR_Skills*(데이터와 같은 동기화 단계)·KR_Passive* 의 [영문 id] (데이터 desc_kr 은 한국어 이름으로 바뀌어 id 를 잃음).
    한 인격이 같은 이름의 두 판을 가리키면 앞 묶음 것 (10917 [표류 관성]: 스킬은 ChargeKhakiAlly, 패시브 원문은 ChargeKhaki)."""
    sks = ident.get("skills", []) + ident.get("extra_skills", []) + ident.get("defense_skills", [])
    data = {b["keyword"] for s in sks for b in s.get("buffs", [])}
    stext, ptext = set(), {b.get("buff") for b in ident.get("init_buffs") or [] if b.get("buff")} | set(ident.get("init_zero") or [])
    up = _assume().get("uptie", 4)
    for s in sks:
        it = (ks or {}).get(s.get("text_id") if s.get("text_id") is not None else s["id"])
        if it:   # 동기화 단계는 데이터와 같게 (단계 <= 가정 동기화 중 가장 높은 것, build.loc_level)
            stext |= set(_KR_REF.findall(json.dumps(build.loc_level(it, up) if it.get("levelList") else it, ensure_ascii=False)))
    for p in ident.get("passives", []) + ident.get("support_passives", []):
        it = (kp or {}).get(p.get("id"))
        if it:
            ptext |= set(_KR_REF.findall(json.dumps(it, ensure_ascii=False)))
    return data, stext - data, ptext - data - stext


def ident_defs(ident, defs):
    """인격 하나가 쓰는 정의문 사전: 그 인격 원문·데이터가 가리키는 버프 id 가 같은 이름의 전역 정의와 다른 판이면 그 id 의 정의문으로.
    (같은 이름의 적·이벤트판 정의를 쓰지 않게: [해금 - I] 10115·10314 인격판 '방어 레벨 +1' vs 적판 '공격 레벨 +1, 방어 레벨 +1', 2026-12-21 V5)
    바꿀 것이 없으면 defs 그대로. 바꾼 사전은 캐시해 같은 객체를 돌려준다 (one_turn·def_life 캐시가 id(defs) 를 열쇠로 씀)."""
    iid = ident.get("id") if isinstance(ident, dict) else ident
    if getattr(defs, "_ident", None) is not None:   # 이미 인격별 사전: 같은 인격이면 그대로, 다른 인격이면 원래 사전에서
        if defs._ident == iid:
            return defs
        defs = defs._base
    ov = IDENT_DEF_IDS.get(iid)
    if not ov:
        return defs
    k_ = (id(defs), iid)
    hit = _IDEFS.get(k_)
    if hit is None or hit[0] is not defs:
        d = Defs(defs)
        d.ids = dict(getattr(defs, "ids", None) or DEF_ID)
        d._ident, d._base = iid, defs
        for nm, bid in ov.items():
            d[nm] = DEF_BY_ID[bid][1]
            d.ids[nm] = bid
        hit = _IDEFS[k_] = (defs, d)   # 원래 사전도 붙잡아 id 가 다른 객체에 다시 쓰이지 않게
    return hit[1]


_IDEFS = {}


def buff_static(name, defs=None):
    """이 정의문 사전이 그 이름에 쓰는 원본 버프의 정적 데이터 항목 (없으면 {})."""
    ids = getattr(defs, "ids", None) or DEF_ID
    return BUFF_ST.get(ids.get(name)) or {}


def is_volatile(name, defs=None):
    """정적 buffClass VolatileBuff (그 턴이 끝나면 사라짐). 정의문의 원본 id 기준, 그 id 가 정적 데이터에 없으면 같은 이름이 모두 Volatile 일 때."""
    st = buff_static(name, defs)
    if st:
        return st.get("buffClass") == "VolatileBuff"
    return _CLS_ALL.get(name) == {"VolatileBuff"}


_CLS_ALL = {}


def load_defs():
    """버프 정의문: 이름 -> 설명 (Defs, ids: 이름 -> 원본 버프 id). 같은 이름이 여러 파일에 있으면 본편 KR_Bufs.json 을 먼저 보고,
    인격이 가리키는 버프 id(스킬 부여 데이터, 그다음 원문 [id]·시작 버프)의 정의가 있으면 그것을 쓴다 (스토리·이벤트판 같은 이름 정의가 가리지 않게).
    인격마다 가리키는 id 가 전역에 고른 것과 다른 판이면 IDENT_DEF_IDS 에 적어 ident_defs 가 그 인격에만 바꾼다 (2026-12-21 V5:
    전에는 스킬 부여 데이터의 id 만 골라 원문만 가리키는 [해금 - I]·[당연한 믿음]·[자가 충전]·[재장전] 에 적판·다른 판 정의를 썼다)."""
    defs, byid = Defs(), {}
    ids_of = {}
    kr = os.path.join(ROOT, "sources", "story-data", "kr")
    if os.path.isdir(kr):
        files = sorted((f for f in os.listdir(kr) if f.startswith("KR_Bufs")), key=lambda f: (f != "KR_Bufs.json", f))
        for f in files:
            try:
                for b in json.load(open(os.path.join(kr, f), encoding="utf-8-sig")).get("dataList", []):
                    nm = (b.get("name") or "").strip()
                    if nm and b.get("id"):
                        ID2NAME.setdefault(b["id"], nm)
                    if nm and b.get("desc"):
                        d = re.sub(r"<[^>]+>", "", b["desc"]).replace("\n", " / ")
                        if nm not in defs:
                            defs[nm] = d
                            ids_of[nm] = b.get("id")
                        if b.get("id"):
                            byid.setdefault(b["id"], (nm, d))
            except Exception:
                pass
    DEF_BY_ID.clear()
    DEF_BY_ID.update(byid)
    refs = {}
    try:
        ids_ = json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))
        ID_TITLE.clear()
        ID_TITLE.update({i["id"]: f"{i.get('title_kr') or ''} {i.get('sinner_kr') or ''}".strip() for i in ids_ if i.get("title_kr")})
        used = {b["keyword"] for i in ids_ for s in i["skills"] + i.get("extra_skills", []) for b in s.get("buffs", [])}
        ASSOC_N.clear()
        for a_, n_ in Counter(a_ for a_, _ in {(a_, i["sinner_id"]) for i in ids_ for a_ in i.get("associations_kr") or []}).items():
            ASSOC_N[a_] = n_   # 소속 -> 그 소속 인격이 있는 수감자 수 (한 편성에 같은 소속으로 모을 수 있는 최대 인원)
        TEAM_SPD[:] = [(i["speed_min"], max(i["speed_min"], i.get("speed_max") or i["speed_min"])) for i in ids_ if i.get("speed_min")] or TEAM_SPD
        atk_ = Counter()
        for i in ids_:
            for s_ in i["skills"]:
                if s_.get("deck_count", 0) > 0 and s_.get("def_type") == "ATTACK" and s_.get("atk_type_kr"):
                    atk_[s_["atk_type_kr"]] += s_["deck_count"]
        if atk_:
            globals()["TEAM_ATK"] = (list(atk_), list(atk_.values()))
        TEAM_MIX.clear()
        for kw_ in (None, *KW):
            mix_ = Counter()
            for s_ in (s_ for i in ids_ if kw_ is None or kw_ in (i.get("keywords_kr") or ()) for s_ in i["skills"]):
                if s_.get("deck_count", 0) > 0 and s_.get("def_type") == "ATTACK":
                    mix_.update({s_.get("sin_kr"): s_["deck_count"], s_.get("atk_type_kr"): s_["deck_count"], "": s_["deck_count"]})
            TEAM_MIX[kw_ and KW[kw_]] = {k_: v_ / mix_[""] for k_, v_ in mix_.items() if k_}
        if os.path.isdir(kr):
            ks_, kp_ = _kr_items(kr, "KR_Skills"), _kr_items(kr, "KR_Passive")
            refs = {i["id"]: ident_buff_refs(i, ks_, kp_) for i in ids_}
    except Exception:
        used = set()
    for bid in sorted(used):
        if bid in byid:
            nm, d = byid[bid]
            defs[nm] = d
            ids_of[nm] = bid
    # 인격별로 이름 -> 가리키는 id (스킬 부여 데이터 먼저, 그다음 스킬 원문, 패시브 원문·시작 버프)
    pick = {}
    for iid, grps in refs.items():
        p_ = {}
        for grp in grps:
            for bid in sorted(grp):
                if bid in byid and byid[bid][0] not in p_:
                    p_[byid[bid][0]] = bid
        pick[iid] = p_
    # 스킬 부여 데이터가 고르지 않은 이름: 원문으로 가리키는 인격이 가장 많은 id (같으면 id 순)
    data_nm = {byid[b][0] for b in used if b in byid}
    votes = {}
    for p_ in pick.values():
        for nm, bid in p_.items():
            if nm not in data_nm:
                votes.setdefault(nm, Counter())[bid] += 1
    for nm, c_ in votes.items():
        bid = sorted(c_.items(), key=lambda x: (-x[1], x[0]))[0][0]
        defs[nm] = byid[bid][1]
        ids_of[nm] = bid
    DEF_ID.clear()
    DEF_ID.update(ids_of)
    defs.ids = dict(ids_of)
    IDENT_DEF_IDS.clear()
    for iid, p_ in pick.items():
        ov = {nm: bid for nm, bid in p_.items() if ids_of.get(nm) != bid and byid[bid][1] != defs.get(nm)}
        if ov:
            IDENT_DEF_IDS[iid] = ov
    _IDEFS.clear()
    REFRESH.clear()
    REFRESH.update(key(n) for n, d in defs.items() if "합산되지 않" in d)   # "이 효과는 합산되지 않고, 갱신됨": 더하지 않고 큰 값으로
    # 정적 데이터: buffClass VolatileBuff 는 그 턴이 끝나면 사라진다 (신속·보호·[지키는 검] 등). 정의문을 가져온 그 버프 id 의 것으로 본다
    # (2026-12-21 V5: 전에는 같은 이름 버프가 모두 Volatile 일 때만이라 적판과 이름이 같은 [찢어진 추억]·[흑운도]·[도깨비팔]이 남았다)
    cls = {}
    SELF_TICK.clear()
    BUFF_ST.clear()
    for f in sorted(glob.glob(os.path.join(ROOT, "sources", "openlethe", "src", "OpenLethe.Resources", "StaticData", "static-data", "buff", "*.json"))):
        try:
            d_ = json.load(open(f, encoding="utf-8-sig"))
        except Exception:
            continue
        for b in (d_.get("list", []) if isinstance(d_, dict) else d_):
            if not isinstance(b, dict) or not b.get("id"):
                continue
            BUFF_ST.setdefault(b["id"], b)
            nm = ID2NAME.get(b.get("id"))
            if nm:
                cls.setdefault(nm, set()).add(b.get("buffClass"))
            for a_ in b.get("list") or []:
                bd_ = a_.get("buffData") or {}
                if a_.get("ability") in ("GiveBuffOnRoundStart", "GiveBuffOnRoundEnd") and bd_.get("buffKeyword") == b.get("id") and bd_.get("target") == "Self":
                    SELF_TICK.setdefault(b["id"], []).append(("start" if a_["ability"].endswith("Start") else "end",
                                                              (bd_.get("stack") or 0) * (a_.get("value") or 1)))
    _CLS_ALL.clear()
    _CLS_ALL.update(cls)
    VOLATILE.clear()
    VOLATILE.update(key(n) for n in set(defs) | set(cls) if is_volatile(n, defs))
    DEF_DOWN.clear()
    DEF_DOWN["방어 레벨 감소"] = 1.0
    for nm, bid in ids_of.items():
        for a_ in (BUFF_ST.get(bid) or {}).get("list") or ():
            if a_.get("ability") in ("DefAdderByStack", "DefAdderByStackCeilToInt") and (a_.get("value") or 0) < 0:
                DEF_DOWN[key(nm)] = -a_["value"]
    return defs


def _ts_one(i):
    """measure_team_supply 의 인격 하나 몫: 팀 공급 없이 돌리며 대상 5대 키워드마다 더하기와 자기 타격 감소를 센다.
    (주 키워드 또는 None, {키워드: (턴당 위력, 턴당 순 횟수)}). 주 키워드 표는 주 키워드 값만, 소속 아군 표(measure_assoc)는 키워드마다 쓴다 (2026-12-12)."""
    kws = [KW[k] for k in (i.get("keywords_kr") or []) if KW.get(k) in KW5]
    trials = _P["ts_trials"]
    cur = {k: [0.0, 0.0] for k in KW5}
    o_add, o_tick = Unit.add, Unit.tick

    def add2(u, k, pot=0, cnt=0, nxt=False):
        if u.is_tg and k in cur:
            cur[k][0] += max(0, pot)
            cur[k][1] += max(0, cnt) if cnt else (1 if pot and not (u.st.get(k) or [0, 0])[1] else 0)
        return o_add(u, k, pot, cnt, nxt)

    def tick2(u, k, n=1):
        if u.is_tg and k in ("Burst", "Sinking", "Vibration") and u.st.get(k):
            cur[k][1] -= min(n, u.st[k][1])
        return o_tick(u, k, n)
    Unit.add, Unit.tick = add2, tick2
    try:
        if run_identity(i, _P["rows"].get(i["id"], {}), "boss", _P["defs"], seed=i["id"], trials=trials, supply=[]) is None:
            return None
    finally:
        Unit.add, Unit.tick = o_add, o_tick
    n_ = scaled(trials) * 8   # run_identity 가 실제로 돈 시행 수
    return i["id"], (kws[0] if kws else None), {k: (v[0] / n_, v[1] / n_) for k, v in cur.items()}


def measure_team_supply(ids, rows, defs, mates, trials=60):
    """같은 키워드 팀원 한 명이 턴마다 대상 주 키워드에 더하는 순 위력·횟수 (키워드 인격 평균) x mates.
    팀 공급 없이(supply=[]) 돌리며 대상 장부의 더하기와 자기 타격 감소(파열·침잠·진동)를 센다.
    출혈(적 코인)·화상(턴 종료) 감소는 팀원 몫이 아니라 적·시간 몫이라 빼지 않는다."""
    acc = {}
    _P.update(defs=defs, rows=rows, ts_trials=trials)
    PER_SUP.clear()
    for res in pmap(_ts_one, ids):
        if res:
            PER_SUP[res[0]] = res[2]
            if res[1]:
                acc.setdefault(res[1], []).append(res[2][res[1]])
    def top(xs):   # 키워드 덱은 그 키워드 인격 중 공급이 많은 쪽을 고른다: 위쪽 절반 평균 (2026-12-02 사용자 답 "4명이면 3~4턴에 횟수 10~20")
        xs = sorted(xs)[len(xs) // 2:]
        return sum(xs) / len(xs)
    return {k: (round(mates * top([x[0] for x in v]), 2), round(mates * max(0.0, top([x[1] for x in v])), 2))
            for k, v in acc.items()}


ALLY_RE = re.compile(r"\[?(신속|방어 레벨 증가|충전 역장|충전|호흡)\]?\s*(횟수\s*)?(?:을|를)?\s*(\d+)")
ALLY_RES = ("신속", "방어 레벨 증가", "Charge", "Breath", "Breath:cnt")   # Breath:cnt = [호흡] 횟수 (5차)


def ally_chunks(i):
    """인격 하나가 '나 아닌 아군 한 명'에게 주는 자기 버프를 덩어리로: {소속 키: {자원: {"sk": {스킬 번호: [몫, [(양, 확률)]]}, "ps": [(양, 확률)]}}}.
    소속 키는 None(누구에게나) 또는 ("소속", 이름)(그 소속 아군에게만). 몫 = 그 스킬을 쓸 비율(편성 수량), 확률 = 받는 아군 비율 x 조건.
    스킬 줄은 그 스킬을 쓸 몫, 패시브 줄은 턴마다 (전투 시작 시는 매 턴, 사용자가 붙여 준 답).
    대상: 모든 아군 1, 'N명' N/5, '양 옆' 2/5, 그 밖 한 명 1/5 (팀원 5명 중). 앞에 조건이 붙으면 절반. 적 처치·아군 공격 조건은 뺀다.
    (2026-12-02 조건 해석 5차) 평균만 주면 '방어 레벨 증가 10 이상' 같은 문턱이 덩어리(한 번에 3)째 들어오는 경우를 못 본다."""
    out = {}
    sk = [s_ for s_ in i["skills"] if (s_.get("deck_count") or 0) > 0 and s_.get("coins")]
    tot = sum(s_["deck_count"] for s_ in sk) or 1
    lines = [(n_, s_["deck_count"] / tot, l) for n_, s_ in enumerate(sk) for t in [s_["desc_kr"]] + [y for c in s_["coins"] for y in c["desc_kr"]] for l in t.split("\n")]
    lines += [(None, 1.0, l) for p_ in i.get("passives") or [] for l in (p_.get("desc_kr") or "").split("\n")]
    for n_, f_, l in lines:
        if "아군" not in l or not re.search(r"부여|증가|얻", l) or re.search(r"적 처치|사망|대상이 아군|아군을 공격", l):
            continue
        at = l.index("아군")
        for m in ALLY_RE.finditer(l):
            if m.start() < at:
                continue
            res = {"신속": "신속", "방어 레벨 증가": "방어 레벨 증가", "충전 역장": "Charge", "충전": "Charge", "호흡": "Breath"}[m.group(1)]
            if res == "Breath" and m.group(2):
                res = "Breath:cnt"
            if res == "Charge" and m.group(1) == "충전" and not m.group(2):
                continue   # [충전] 위력은 팀원이 주지 않는다 ("횟수" 만)
            pre = l[:m.start()]
            k_ = re.search(r"(\d+)\s*명", pre)
            pr = 1.0 if "모든 아군" in pre else min(1.0, int(k_.group(1)) / 5) if k_ else 0.4 if re.search(r"양\s*옆", pre) else 0.2
            cond = 0.5 if re.search(r"(?:이면|있으면|경우|라면|했다면|였다면|았다면),", pre) else 1.0
            am_ = re.search(r"(\S+?)\s*소속 아군|아군\s*(\S+?)\s*인격", pre)
            key_ = ("소속", am_.group(1) or am_.group(2)) if am_ and (am_.group(1) or am_.group(2)) in ASSOC_N else None
            d_ = out.setdefault(key_, {}).setdefault(res, {"sk": {}, "ps": []})
            ch = (int(m.group(3)), pr * cond)
            if n_ is None:
                d_["ps"].append(ch)
            else:
                d_["sk"].setdefault(n_, [f_, []])[1].append(ch)
    return out


def ally_grants(i):
    """인격 하나가 '나 아닌 아군 한 명'에게 턴마다 주는 자기 버프 기댓값 {자원: 양, ("소속", 소속): {...}} (ally_chunks 의 평균)."""
    out = {}
    for key_, rd in ally_chunks(i).items():
        sub = out if key_ is None else out.setdefault(key_, {})
        for res, d_ in rd.items():
            sub[res] = sub.get(res, 0.0) + sum(f_ * sum(a_ * p_ for a_, p_ in ch) for f_, ch in d_["sk"].values()) + sum(a_ * p_ for a_, p_ in d_["ps"])
    return out


def measure_ally_supply(ids, mates=4, kw_ctx=True):
    """인격마다 들어갈 수 있는 덱(주 키워드 덱, 소속 덱)에서 팀원 mates 명이 그 인격에게 턴마다 주는 자기 버프.
    덱마다 다른 수감자의 인격 중 그 자원을 가장 많이 주는 인격을 수감자당 하나 골라 위에서 mates 명을 더하고,
    자원마다 덱 중 가장 큰 값을 쓴다 (덱은 공급이 많은 쪽으로 짠다는 가정, 팀 키워드 공급의 위쪽 절반과 같은 생각).
    {인격: {자원: {"e": 턴당 기댓값, "m": [팀원마다 {"sk": [[몫, [[양, 확률]]]], "ps": [[양, 확률]]}]}}}. 시뮬은 팀원마다
    턴마다 스킬 하나를 몫대로 뽑고 그 스킬 줄을 확률대로 준다 (ally_turn)."""
    g = {i["id"]: ally_grants(i) for i in ids}
    ch = {i["id"]: ally_chunks(i) for i in ids}
    mk = lambda i: next((KW[k] for k in (i.get("keywords_kr") or []) if k in KW), None)
    out = {}
    for x in ids:
        ctx = [("kw", mk(x))] if mk(x) and kw_ctx else []   # kw_ctx=False: 소속 덱만 (measure_assoc, 2026-12-12)
        # 소속 덱 맥락은 소속 아군 가정 모드로 (2026-12-12, pipeline/team.py): 혼자면 없음, 쓸만한 아군이면 그 소속 A 티어 이상 인격만. 키워드 덱은 그대로
        ctx += [("as", a_) for a_ in x.get("associations_kr") or []] if TM.mode() != "solo" else []
        best = {}
        for kind, v in ctx:
            pool = [i for i in ids if i["sinner_id"] != x["sinner_id"] and (mk(i) == v if kind == "kw" else (v in (i.get("associations_kr") or []) and TM.keep(i["id"])))]
            for res in ALLY_RES:
                per = {}
                for i in pool:
                    a_ = g[i["id"]].get(res, 0.0) + (g[i["id"]].get(("소속", v), {}).get(res, 0.0) if kind == "as" else 0.0)
                    if a_ > per.get(i["sinner_id"], (0.0, None))[0]:
                        per[i["sinner_id"]] = (a_, i["id"])
                top = sorted(per.values(), key=lambda t_: -t_[0])[:mates]
                tot_ = sum(a_ for a_, _ in top)
                if tot_ > best.get(res, {}).get("e", 0.0):
                    ms = []
                    for _, iid in top:
                        sk_, ps_ = {}, []
                        for key_ in [None] + ([("소속", v)] if kind == "as" else []):
                            d_ = ch[iid].get(key_, {}).get(res)
                            if not d_:
                                continue
                            for n_, (f_, c_) in d_["sk"].items():
                                sk_.setdefault(n_, [round(f_, 4), []])[1].extend([a_, round(p_, 4)] for a_, p_ in c_)
                            ps_ += [[a_, round(p_, 4)] for a_, p_ in d_["ps"]]
                        ms.append({"sk": list(sk_.values()), "ps": ps_})
                    best[res] = {"e": round(tot_, 2), "m": ms}
        if best:
            out[x["id"]] = best
    return out


def ally_turn(sup, rnd):
    """measure_ally_supply 의 한 자원 몫을 한 턴 굴린다: 팀원마다 스킬 하나를 몫대로 뽑아 그 줄을 확률대로, 패시브 줄은 늘."""
    if not isinstance(sup, dict):   # 예전 꼴(평균 하나): 소수 몫은 확률로
        return int(sup) + (rnd.random() < sup % 1)
    n_ = 0
    for m in sup["m"]:
        r_ = rnd.random()
        for f_, c_ in m["sk"]:
            if r_ < f_:
                n_ += sum(a_ for a_, p_ in c_ if rnd.random() < p_)
                break
            r_ -= f_
        n_ += sum(a_ for a_, p_ in m["ps"] if rnd.random() < p_)
    return n_


def measure_neg_team(ids, mates, draws=4000, seed=1):
    """팀원이 그 턴 대상에게 거는 '다른' 부정 효과 종류 수의 분포 (조건 '대상의 부정적인 효과가 N개 이상'의 팀 몫).
    같은 주 키워드 인격 mates 명을 뽑아 덱 가중치로 스킬 하나씩 고르고, buffs 의 적 쪽 상태 종류를 합친 뒤 주 키워드는 뺀다
    (주 키워드는 시뮬 대상 장부에 이미 있다). 키워드 없는 인격은 전체에서 뽑는다. {주 키워드 또는 "": [P(0), P(1), ...]}"""
    r_ = random.Random(seed)
    sk = {}
    for i in ids:
        sk[i["id"]] = [(s["deck_count"], {b["keyword"] for b in s.get("buffs", []) if b["side"] == "enemy" and (b["potency"] or b["count"])})
                       for s in i["skills"] if (s.get("deck_count") or 0) > 0 and s.get("coins")]
    pools = {}
    for i in ids:
        kws = [KW[k] for k in (i.get("keywords_kr") or []) if KW.get(k) in KW5]
        pools.setdefault(kws[0] if kws else "", []).append(i)
    pools[""] = list(ids)
    out = {}
    for kw, pool in pools.items():
        if len(pool) < mates + 1:
            continue
        cnt = {}
        for _ in range(draws):
            me_ = r_.choice(pool)
            st = set()
            for m in r_.sample([x for x in pool if x["id"] != me_["id"]], mates):
                S_ = sk[m["id"]]
                if S_:
                    st |= r_.choices(S_, weights=[a for a, _ in S_])[0][1]
            st.discard(kw)
            cnt[len(st)] = cnt.get(len(st), 0) + 1
        out[kw] = [round(cnt.get(n, 0) / draws, 3) for n in range(max(cnt) + 1)]
    return out


def _same_assoc(a, b):
    """소속 이름 a, b 가 같은 소속인가 ('흑수 - 사'와 '흑수 - 유'처럼 ' - ' 앞 계열이 같아도 같다, team.have 와 같은 규칙)."""
    return a == b or a.split(" - ")[0] == b.split(" - ")[0]


def measure_assoc(ids, mates, draws=1000, seed=1):
    """아군 보정을 소속 아군으로 (2026-12-12 사용자 "아군 보정을 소속을 기준으로 재측정하는게 맞을거같애").
    전에는 같은 주 키워드 인격 mates 명이 팀원이라고 보고 (키워드 덱) 키워드 공급·팀원 버프·대상 부정 효과 수를 그 풀에서 쟀고, 혼자 기준에도 그대로 남았다.
    이제 팀원 = 나와 소속이 같은 다른 수감자의 인격 중 이 모드에서 아군으로 쓸 수 있는 것 (team.keep: 쓸만한 아군 = 종합 A 이상, 혼자 = 없음).
      sup:  키워드 X 마다, 소속마다 수감자당 X 를 가장 많이 주는 인격 하나를 골라 위에서 mates 명의 턴당 (위력, 순 횟수) 합 (PER_SUP, 공급 없이 잰 값).
            소속 중 가장 큰 쪽. 내 덱 키워드만 (팀원이 거는 다른 키워드의 피해를 내 몫으로 세지 않게)
      neg:  팀원이 그 턴 대상에게 거는 다른 부정 효과 종류 수 분포. 수감자가 가장 많은 소속의 아군 중 mates 명을 뽑아 measure_neg_team 처럼
      ally: 팀원이 주는 자기 버프 = measure_ally_supply 의 소속 덱 맥락만
    {"on": True, "sup": {인격: {키워드: [위력, 횟수]}}, "neg": {인격: [P(0), ...]}, "ally": {인격: {...}}}"""
    r_ = random.Random(seed)
    sk = {i["id"]: [(s["deck_count"], {b["keyword"] for b in s.get("buffs", []) if b["side"] == "enemy" and (b["potency"] or b["count"])})
                    for s in i["skills"] if (s.get("deck_count") or 0) > 0 and s.get("coins")] for i in ids}
    sup, neg = {}, {}
    for x in ids:
        mine = x.get("associations_kr") or []
        pools = {a: [i for i in ids if i["sinner_id"] != x["sinner_id"] and TM.keep(i["id"]) and any(_same_assoc(a, b) for b in i.get("associations_kr") or [])]
                 for a in mine} if TM.mode() != "solo" else {}
        best = {}
        for k in deck_kws(x):
            for pool in pools.values():
                per = {}
                for i in pool:
                    p_, c_ = PER_SUP.get(i["id"], {}).get(k, (0.0, 0.0))
                    c_ = max(0.0, c_)
                    if p_ + c_ > per.get(i["sinner_id"], (0.0,))[0]:
                        per[i["sinner_id"]] = (p_ + c_, p_, c_)
                top = sorted(per.values(), reverse=True)[:mates]
                if sum(t[0] for t in top) > sum(best.get(k, (0.0, 0.0))):
                    best[k] = [round(sum(t[1] for t in top), 2), round(sum(t[2] for t in top), 2)]
        if best:
            sup[x["id"]] = best
        pool = max(pools.values(), key=lambda p: len({i["sinner_id"] for i in p}), default=[])
        by_s = {}
        for i in pool:
            by_s.setdefault(i["sinner_id"], []).append(i)
        mk = (deck_kws(x) or [""])[0]
        if not by_s:
            neg[x["id"]] = [1.0]
            continue
        cnt = {}
        for _ in range(draws):
            st = set()
            for s_ in r_.sample(sorted(by_s), min(mates, len(by_s))):
                S_ = sk[r_.choice(by_s[s_])["id"]]
                if S_:
                    st |= r_.choices(S_, weights=[a for a, _ in S_])[0][1]
            st.discard(mk)
            cnt[len(st)] = cnt.get(len(st), 0) + 1
        neg[x["id"]] = [round(cnt.get(n, 0) / draws, 3) for n in range(max(cnt) + 1)]
    return {"on": True, "sup": sup, "neg": neg, "ally": measure_ally_supply(ids, mates, kw_ctx=False)}


_P = {}   # 병렬 작업자에게 넘기는 공용 값 (fork 로 물려받음)


def pmap(fn, items):
    """인격마다 독립인 시뮬을 프로세스 여러 개로 나눠 돈다 (2026-12-07). 시드가 인격마다 정해져 결과는 한 줄로 돌릴 때와 같다.
    작업자 수는 par.procs() (LIMBUS_PROCS > SIM_PROCS > CPU 수). 2026-12-11: par.pmap 으로 옮김 — 오래 걸린 인격부터 나눠 주고
    (지난 실행의 인격별 시간, sources/run_cache), fork 가 없는 곳(윈도우)은 _spawn_init 으로 작업자 상태를 다시 만들어 spawn 으로."""
    costs = PAR.load_cost("sim" + fn.__name__)
    cost = [costs.get(str(x["id"]), 0.0) for x in items] if costs else None
    tm = []
    out = PAR.pmap(fn, items, cost=cost, init=_spawn_init, initargs=(_spawn_state(),), times=tm)
    PAR.save_cost("sim" + fn.__name__, {str(x["id"]): t for x, t in zip(items, tm)})
    return out


def _spawn_state():
    """spawn 작업자에게 넘길 main() 이 정한 모듈 상태 (fork 길에서는 쓰지 않음)."""
    if PAR.can_fork():
        return None
    return {"_P": {k: v for k, v in _P.items() if k != "defs"}, "TEAM_KW_SUPPLY_BY": dict(TEAM_KW_SUPPLY_BY), "TEAM_NEG_BY": dict(TEAM_NEG_BY),
            "ALLY_SUP": dict(ALLY_SUP), "ASSOC": dict(ASSOC), "TEAM_DMG": list(TEAM_DMG), "NEVER": {k: set(v) for k, v in NEVER.items()}}


def _spawn_init(state):
    """spawn 작업자: 정의 표와 load_defs 가 채우는 모듈 표를 다시 만들고 main() 이 정한 상태를 얹는다."""
    defs = load_defs()
    g = globals()
    for k, v in (state or {}).items():
        if isinstance(g[k], list):
            g[k][:] = v
        else:
            g[k].clear()
            g[k].update(v)
    _P["defs"] = defs


def _pre_one(i):
    """사전 실행: 보스 흐트러짐 모형의 팀 평균 (턴당 문턱 피해, 직접 피해)."""
    o = run_identity(i, _P["rows"].get(i["id"], {}), "boss", _P["defs"], seed=i["id"], trials=40)
    return (o["sim_thr"], o["sim_dmg"]) if o else None


def _main_one(i):
    defs, rows = _P["defs"], _P["rows"]
    r = rows.get(i["id"], {})
    b = run_identity(i, r, "boss", defs, seed=i["id"])
    if not b:
        return None
    nev = None
    if b["sim_never"]:
        nev = b["sim_never"]
        NEVER[i["id"]] = set(nev)
        b = {**run_identity(i, r, "boss", defs, seed=i["id"]), "sim_never": b["sim_never"]}
    st = run_identity(i, r, "strong", defs, seed=i["id"] + 1)
    o = {"id": i["id"], "sinner": i["sinner_kr"], "title": i["title_kr"], **b,
         "sim_clash_strong": st["sim_clash"], "rank_holistic": r.get("rank_holistic")}
    # LIMBUS_SIM_LIGHT=1: craft_sync 의 동기화 1~3단계 실행. 미반영 집계(sim_cover)는 audit 만 쓰고 그 실행엔 audit 가 없어 뺀다 (2026-12-22)
    light = os.environ.get("LIMBUS_SIM_LIGHT") == "1"
    o["sim_cover"] = {} if light else (coverage_one(i, r, defs, _P["texts"][i["id"]], _P["tcount"]) or {})
    o["sim_need"] = keyword_need(i, r, defs)   # 덱 시너지(score)가 씀: 동기화 실행에서도 필요 (12/22 빼 보니 인격 15명의 도상구축 지원 몫이 달라짐)
    o.update(keyword_value(i, r, defs, b))
    return o, nev


def _swap_one(i):
    """거울 던전 스킬 교체 1회 (MD_SWAPS) 를 하나씩 돌려 보고 8턴 평균 피해가 가장 큰 것. 기본 값은 main 의 본 실행 값 (같은 씨앗)."""
    base = _P["md_base"].get(i["id"])
    if not base:
        return None
    c0 = md_counts(i)
    tries = {}
    for k, d in MD_SWAPS.items():
        c = tuple(a + b for a, b in zip(c0, d))
        if len(c) != 3 or min(c) < 1:
            continue
        o = run_identity(md_ident(i, c), _P["rows"].get(i["id"], {}), "boss", _P["defs"], seed=i["id"])
        if o:
            tries[k] = (c, o["sim_total"])
    best = max(tries, key=lambda k: tries[k][1], default=None)
    rec = {"kind": "", "deck": list(c0), "base": list(c0), "gain": 0.0, "sim_total_base": base, "sim_total": base,
           "tries": {k: round(v[1] / base - 1, 4) for k, v in tries.items()}}
    if best and tries[best][1] > base:
        rec.update(kind=best, deck=list(tries[best][0]), gain=round(tries[best][1] / base - 1, 4), sim_total=tries[best][1])
    return i["id"], rec


def main():
    D = os.path.join(ROOT, "data")
    # 소속 아군 가정 모드 (pipeline/team.py, 2026-12-12 사용자 "혼자 기준이랑 쓸만한 아군 기준 따로 잡아서 점수 보는게 맞겠지 탭 나눠봐"):
    # 기본(usable)은 예전 파일 이름, --team solo 는 sim_solo.json 처럼 꼬리를 붙여 따로 쓴다
    sfx = TM.suffix()
    print(f"[sim] 소속 아군 가정: {TM.mode()}")
    ids = json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))
    rows = {r["id"]: r for r in json.load(open(os.path.join(D, "metrics.json"), encoding="utf-8"))["identities"]}
    defs = load_defs()
    TEAM_KW_SUPPLY_BY.clear()
    TEAM_KW_SUPPLY_BY.update(measure_team_supply(ids, rows, defs, _assume().get("team_kw_mates", 4)))
    json.dump({k: list(v) for k, v in TEAM_KW_SUPPLY_BY.items()}, open(os.path.join(D, f"sim_team_supply{sfx}.json"), "w"), ensure_ascii=False)
    TEAM_NEG_BY.clear()
    TEAM_NEG_BY.update(measure_neg_team(ids, _assume().get("team_kw_mates", 4)))
    json.dump(TEAM_NEG_BY, open(os.path.join(D, f"sim_team_neg{sfx}.json"), "w"), ensure_ascii=False)
    print("[sim] 팀원이 거는 다른 부정 효과 수 평균:", {k or "무키워드": round(sum(n * p for n, p in enumerate(v)), 2) for k, v in sorted(TEAM_NEG_BY.items())})
    print("[sim] 팀 키워드 공급 (턴당 위력, 횟수):", {k: v for k, v in sorted(TEAM_KW_SUPPLY_BY.items())})
    ALLY_SUP.clear()
    ALLY_SUP.update(measure_ally_supply(ids, _assume().get("team_kw_mates", 4)))
    json.dump({str(k): v for k, v in ALLY_SUP.items()}, open(os.path.join(D, f"sim_ally_supply{sfx}.json"), "w"), ensure_ascii=False)
    print("[sim] 팀원이 주는 자기 버프 (턴당, 인격 수·평균):", {r_: (sum(1 for v in ALLY_SUP.values() if v.get(r_)), round(sum(v[r_]["e"] for v in ALLY_SUP.values() if v.get(r_)) / max(1, sum(1 for v in ALLY_SUP.values() if v.get(r_))), 2))
                                                  for r_ in ALLY_RES})
    # 순위 시뮬의 아군 보정은 소속 아군으로 (위 키워드 덱 표 세 개는 기프트 시뮬·키워드 의존도가 그대로 쓴다)
    ASSOC.clear()
    ASSOC.update(measure_assoc(ids, _assume().get("team_kw_mates", 4)))
    json.dump({k: ({str(a): b for a, b in v.items()} if isinstance(v, dict) else v) for k, v in ASSOC.items()},
              open(os.path.join(D, f"sim_assoc{sfx}.json"), "w"), ensure_ascii=False)
    print("[sim] 소속 아군 보정: 키워드 공급 받는 인격", len(ASSOC["sup"]), "· 팀원 버프 받는 인격", len(ASSOC["ally"]),
          "· 팀원 부정 효과 평균", round(sum(sum(n * p for n, p in enumerate(v)) for v in ASSOC["neg"].values()) / max(1, len(ASSOC["neg"])), 2))
    _P.update(defs=defs, rows=rows)
    TEAM_DMG[:] = []
    pre = [x for x in pmap(_pre_one, ids) if x]
    TEAM_DMG[:] = [round(sum(x[0] for x in pre) / len(pre), 2), round(sum(x[1] for x in pre) / len(pre), 2)]
    print("[sim] 팀원 한 명의 턴당 문턱 피해·직접 피해 (보스 흐트러짐 모형):", TEAM_DMG)
    texts, tcount = cover_texts(ids)
    _P.update(texts=texts, tcount=tcount)
    out = []
    for res in pmap(_main_one, ids):
        if res is None:
            continue
        o, nev = res
        if nev:
            NEVER[o["id"]] = set(nev)
        out.append(o)
    # 거울 던전 스킬 교체 1회 (MD_SWAPS): 본 실행과 같은 씨앗·NEVER 로 교체 셋을 돌려 가장 좋은 것을 data/md_swap.json 에
    _P["md_base"] = {o["id"]: o["sim_total"] for o in out if o.get("sim_total")}
    # 거울 던전 스킬 교체는 기본 모드에서만 고른다 (혼자 기준 점수는 같은 교체 표를 쓴다).
    # 동기화 실행(LIMBUS_SIM_LIGHT=1)도 안 고른다: craft_sync 가 읽는 종합 판단 기준(PARTS)에 거울 던전 값이 없다.
    # 그 작업 폴더의 md_swap.json 은 복사해 온 4단계 것이 그대로 남는다 (2026-12-22, 출력 267개 파일 바이트 같음 확인)
    if not sfx:
        mds = {} if os.environ.get("LIMBUS_SIM_LIGHT") == "1" else dict(x for x in pmap(_swap_one, ids) if x)
        if mds:
            json.dump({str(k): v for k, v in sorted(mds.items())}, open(os.path.join(D, "md_swap.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        gs_ = sorted(v["gain"] for v in mds.values())
        print(f"[sim] 거울 던전 스킬 교체 1회: 인격 {len(mds)}명 중 교체 {sum(1 for v in mds.values() if v['kind'])}명",
              dict(Counter(v["kind"] or "안 함" for v in mds.values())), f"8턴 피해 중앙 +{100 * gs_[len(gs_) // 2]:.1f}%" if gs_ else "")
    idx = {i["id"]: i for i in ids}
    # 짝 인격(편성하면 다른 수감자의 인격이 자동 편성)은 score.py 처럼 한 행으로 합친다: 자리당 평균
    byid = {o["id"]: o for o in out}
    for i in ids:
        for p in i["passives"]:
            m = re.search(r"편성하면, 자동으로 (\S+?)의 인격이 (.+?)로 편성됨", p["desc_kr"])
            mate = m and next((o for o in ids if o["sinner_kr"] == m.group(1) and o["id"] != i["id"]
                               and (o["title_kr"] + " " + o["sinner_kr"]) == m.group(2).strip()), None)
            if not mate or i["id"] not in byid or mate["id"] not in byid:
                continue
            keep, drop = (byid[i["id"]], byid[mate["id"]]) if i["id"] in rows else (byid[mate["id"]], byid[i["id"]])
            for k, v in list(keep.items()):
                if k.startswith("sim_") and isinstance(v, (int, float)) and isinstance(drop.get(k), (int, float)):
                    keep[k] = (v + drop[k]) / 2
            keep["sim_need"] = {k: round((keep["sim_need"].get(k, 0) + drop["sim_need"].get(k, 0)) / 2, 3) for k in NEED_KW}
            keep["sim_reuse_rate"] = {**drop.get("sim_reuse_rate", {}), **keep.get("sim_reuse_rate", {})}
            keep["sim_never"] = sorted(set(keep.get("sim_never", [])) | set(drop.get("sim_never", [])))
            keep["sim_pair"] = drop["title"] + " " + drop["sinner"]
            out = [o for o in out if o is not drop]
            byid.pop(drop["id"])
    json.dump(out, open(os.path.join(D, f"sim{sfx}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"[sim] 인격 {len(out)}개, 표준 적 2종, 시행 {scaled(200)}회 x 8턴, 시뮬에서 한 번도 안 채워진 조건 {sum(len(v) for v in NEVER.values())}개 (인격 {len(NEVER)}명)")


if __name__ == "__main__":
    main()
