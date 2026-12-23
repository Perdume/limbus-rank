from collections import Counter
"""정규화 데이터에서 지표를 계산하고 순위표를 만든다.

입력: data/identities.json, data/egos.json, config.json
출력: data/*.csv, data/rankings/*.csv, data/metrics.json
사용: python pipeline/score.py
"""
import csv
import json
import re
import math
import os
import sys
from functools import lru_cache

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_STATUS = {"Combustion": "화상", "Laceration": "출혈", "Vibration": "진동", "Burst": "파열",
               "Sinking": "침잠", "Breath": "호흡", "Charge": "충전"}
SINS = ["CRIMSON", "SCARLET", "AMBER", "SHAMROCK", "AZURE", "INDIGO", "VIOLET"]
SIN_KR = {"CRIMSON": "분노", "SCARLET": "색욕", "AMBER": "나태", "SHAMROCK": "탐식", "AZURE": "우울", "INDIGO": "오만", "VIOLET": "질투"}


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reuse as RU   # noqa: E402  코인 재사용 규칙
import giftval as GVAL   # noqa: E402  거울 던전 기프트 묶음
import par as PAR   # noqa: E402  프로세스 여러 개로 나눠 돌기 (2026-12-11)
import egosup as ESUP   # noqa: E402  E.G.O 서포트 효과 (아군 회복·버프, 적 디버프)
import team as TM   # noqa: E402  소속 아군 가정 (2026-12-12, --team usable|solo|full)
TM.set_from_argv(sys.argv)
import mech as MXG   # noqa: E402  인격 스크립트의 GATED (소속 아군이 있어야 나오는 추가 스킬). team 모드를 정한 뒤 불러야 함

NOHIT = {"DealNoTarget", "ChangeAttackDamageToZero"}
TAG_TAIL = re.compile(r"\s*\[[^\]]*\]\s*$")


def untag(nm):
    """스킬 이름 끝의 한자 꼬리표를 뗀다 ('흑수 묘 오의 - 운해현현[雲解顯現]' -> '흑수 묘 오의 - 운해현현'). 설명문은 꼬리표 없이 부른다."""
    return TAG_TAIL.sub("", nm or "")


def blend_metrics(ms, w):
    """재사용 E.G.O 한 번 쓸 때 평균: 피해·상태이상은 사용 비중 w 로 가중 평균, 위력·합 승률은 단계 중 가장 큰 값."""
    out, tw = {}, sum(w)
    for k in ms[0]:
        if isinstance(ms[0][k], (list, str)):   # str: tg_branch (첫 사용 쪽)
            out[k] = ms[0][k]
        elif k == "status":
            st = {}
            for m, wi in zip(ms, w):
                for x, v in m["status"].items():
                    st[x] = st.get(x, 0) + v * wi / tw
            out[k] = st
        elif k in ("max_power", "min_power", "max_power_cond", "offense_level") or k.startswith(("clash_win", "exp_power")):
            vs = [m[k] for m in ms if m[k] is not None]
            out[k] = max(vs) if vs else None
        else:
            out[k] = sum((m[k] or 0) * wi for m, wi in zip(ms, w)) / tw
    return out


def first_use_cost(skill, cost):
    """'전투에서 처음 사용시 필요한 E.G.O 자원이 분노 1, 나태 2 감소' 를 뺀 첫 사용 비용.
    2026-12-11 ("에고쪽 계산을 다시 해봐"): '처음 사용 시 정신력 소모량이 5 감소하고, 필요한 E.G.O 자원이 …' 꼴(구멍 파우스트,
    오혈읍루 이스마엘)은 전에 못 읽었다. 그 줄 하나만 본다: 다음 줄 '- 검계 우두머리 뫼르소면, …' 같은 인격 전용 감소는 뺀다."""
    return first_use(skill, cost)[0]


def first_use(skill, cost):
    """(첫 사용 E.G.O 자원, 첫 사용 정신력 소모 감소)."""
    m = re.search(r"처음 사용\s*시[^\n]*", skill.get("desc_kr") or "")
    out = dict(cost)
    if not m:
        return out, 0
    m2 = re.search(r"E\.G\.O 자원이 (.+?) 감소", m.group(0))
    for sin, n in re.findall(r"(분노|색욕|나태|탐식|우울|오만|질투) (\d+)", m2.group(1) if m2 else ""):
        if sin in out:
            out[sin] = max(0, out[sin] - int(n))
    m3 = re.search(r"정신력 소모량(?:이|을)?\s*(\d+)\s*감소", m.group(0))
    return out, int(m3.group(1)) if m3 else 0


# E.G.O 광역·자기 소모 (2026-12-11 사용자 "에고쪽 계산을 다시 해봐")
EGO_W_RE = re.compile(r"(?:공격\s*)?가중치\s*\+\s*(\d+)(?:\s*\(\s*최대\s*(\d+)\s*\))?")
EGO_W_INC = re.compile(r"공격 가중치(?:가)? 증가\s*\(\s*최대\s*(\d+)")
EGO_LOW_TG = re.compile(r"가중치보다 낮은 (?:공격 )?대상\s*1\s*당,?\s*피해량\s*\+\s*(\d+(?:\.\d+)?)\s*%")
EGO_SP_DRAIN = re.compile(r"(\d+)\s*턴 동안 (?:턴|전투) 종료\s*시\s*정신력\s*(\d+)\s*감소")


EGO_TIER = re.compile(r"\[(상급 )?([^\[\]]+)\]이 있으면")
EGO_FDMG = re.compile(r"(?<!크리티컬 )피해량\s*\+\s*\([^%\n]*\)\s*%[^\n]*?\(\s*최대\s*(\d+(?:\.\d+)?)\s*%\s*\)")


def ego_superseded(s):
    """'[시엔징]이 있으면, 가중치 +1, 피해량 +25%' / '[상급 시엔징]이 있으면, 가중치 +2, 피해량 +45%' 처럼 상급 줄이 있으면
    아랫단 줄은 갈래 하나라 조건 충족 시나리오에서 뺀다 (홍루 점검 '영작오 배타 +25%/+45% 합산', 2026-12-11)."""
    lines = (s.get("desc_kr") or "").split("\n")
    hi = {m.group(2) for l in lines for m in EGO_TIER.finditer(l) if m.group(1)}
    return [l for l in lines if any(not m.group(1) and m.group(2) in hi for m in EGO_TIER.finditer(l)) and f"[상급 " not in l]


def ego_weight_add(s):
    """설명문의 '공격 가중치 +N' 합 (조건 충족 시나리오라 조건을 채웠다고 본다). '대신' 갈래는 가장 큰 값,
    '(최대 N)' 은 N, '(최대 공명 수 / 2)만큼 공격 가중치 증가 (최대 2)' 는 2. 상급 줄에 밀린 아랫단 줄은 뺀다."""
    plain, alt = 0, 0
    sup = set(ego_superseded(s))
    for line in (s.get("desc_kr") or "").split("\n"):
        if line in sup:
            continue
        vals = [int(m.group(2) or m.group(1)) for m in EGO_W_RE.finditer(line)] + [int(m.group(1)) for m in EGO_W_INC.finditer(line)]
        if not vals:
            continue
        if "대신" in line:
            alt = max(alt, max(vals))
        else:
            plain += sum(vals)
    return max(plain, alt)


def aoe_mult(w, A, sub=1.0):
    """광역 값: 인격과 같은 규칙 (score.py aoe_fix). 가중치 1 은 1배, 2 는 1 + aoe_value, 3 이상은 1 + 2 x aoe_value.
    sub: 서브 타겟이 받는 피해 배수 (하모니 '서브 타겟에게 가하는 피해량 -50%' = 0.5)."""
    return 1 + A.get("aoe_value", 0.3) * min(max((w or 1) - 1, 0), 2) * sub


# 튀는 E.G.O 점검 (2026-12-11 사용자 "좀 튀는게 있는데 하모니, 눈물로 벼려낸 검, 공즉시색, 홀리데이")
EGO_SUB = re.compile(r"서브 타겟에게 가하는 피해량\s*-\s*(\d+(?:\.\d+)?)\s*%")
EGO_OWN_STACK = re.compile(r"자신의 \[([^\[\]]+)\]\s*1\s*당,?\s*피해량\s*\+\s*(\d+(?:\.\d+)?)\s*%")
EGO_SELF_DMG = re.compile(r"(\d+)\s*~\s*(\d+)\s*만큼 체력 피해 입음")


def sub_target_mult(s):
    """'서브 타겟에게 가하는 피해량 -N%' 가 있으면 1 − N/100. 광역 값(추가 대상 몫)에만 곱한다."""
    m = EGO_SUB.search(s.get("desc_kr") or "")
    return 1 - float(m.group(1)) / 100 if m else 1.0


def empty_slots(w, A):
    """'이 스킬 공격 가중치보다 낮은 공격 대상 1당' 의 빈 칸 수. 대상은 sim_state.targets(보스 한 부위 = 1)인데,
    광역 값(aoe_mult)이 추가 대상을 aoe_value x min(가중치 − 1, 2) 칸 채운 것으로 세므로 그만큼은 빈 칸이 아니다.
    전에는 빈 칸 전부(가중치 − 1)의 보너스와 광역 1.6배를 같이 받았다 (눈물로 벼려낸 검: +100% 에 1.6배)."""
    w = w or 1
    return max(0.0, w - A.get("sim_state", {}).get("targets", 1) - A.get("aoe_value", 0.3) * min(max(w - 1, 0), 2))


def ego_own_stack(s, uses):
    """'자신의 [X] 1당 피해량 +N%' 의 X 를 이 스킬이 '[공격 종료시] [X] K 얻음' 으로 쌓는 경우 [(X, N/100, 한 번 평균 수치)].
    쓰고 나서 얻으므로 첫 사용은 0, i 번째는 K x (i − 1). 한 전투 uses 번 쓰는 평균 (다른 비용·재사용과 같은 ego_reuse_uses).
    전에는 늘 1 로 셌다 (눈물로 벼려낸 검 +50%). 아군 사망으로 얻는 몫은 보스전 가정이라 0."""
    d = s.get("desc_kr") or ""
    out = []
    for m in EGO_OWN_STACK.finditer(d):
        g = re.search(r"\[공격 종료시\]\s*\[" + re.escape(m.group(1)) + r"\]\s*(\d+)\s*얻음", d)
        if g:
            out.append((m.group(1), float(m.group(2)) / 100, sum(int(g.group(1)) * i for i in range(uses)) / uses))
    return out


# Gemini v6 대조로 찾은 E.G.O 오독 (2026-12-11 사용자 "오독이 너무 심한거같은데 … 이걸 gemini에서 처리해야겠어", "그정도는 알아서 수정하고 반영해").
# build.parse_mods·buffs 는 인격 계산과 같이 쓰므로 그대로 두고 E.G.O 쪽에서만 다시 읽는다. 대조표는 프로젝트 파일 limbus-audit/ego-gemini/.
_MOD_ONE = r"(?:코인의? |최종 |합 |기본 |스킬 )?(?:위력|피해량)\s*[+-]\s*\d+(?:\.\d+)?\s*%?"
EGO_CAP_EACH = re.compile(r"\s*\(\s*각각\s*([^()]*)\)")
EGO_CAP_TAIL = re.compile(r"\(\s*최대\s*([+-]?\s*\d+(?:\.\d+)?\s*%?)\s*,[^()]*\)")
EGO_INC_CAP = re.compile(r"피해량(?:이|가)?\s*증가\s*\(\s*최대\s*(\d+(?:\.\d+)?)\s*%\s*\)")
EGO_COIN_AT = re.compile(r"(?:(\d+)\s*번째로 사용할|마지막(?:에 사용(?:할|하는))?)\s*코인의 피해량\s*\+\s*(\d+(?:\.\d+)?)\s*%")
EGO_ONE_TG = re.compile(r"공격 대상이 1\s*명이면")
EGO_MULTI_TG = re.compile(r"공격 대상이 ([2-9])\s*명 이상")
EGO_SPENT = re.compile(r"자신의 \[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:을|를)?\s*(?:모두|전부) 소모하고,?\s*소모한 수치\s*(\d+)\s*당,?\s*피해량\s*\+\s*(\d+(?:\.\d+)?)\s*%"
                       r"\s*\(\s*최대\s*(\d+(?:\.\d+)?)\s*%\s*\)")
EGO_MAIN_ONLY = re.compile(r"메인 타겟(?:에게)?만 (?:적중|피해)")
# 조건 전부 충족 (2026-12-11 사용자 "그런 조건은 다 만족한다는 전제로 해봐", "특정 수치가 n 이상일때나 n마다 다 만족한다는조건으로 재계산해")
EGO_POW_FORMULA = re.compile(r"((?:최종 |코인 |합 |기본 |스킬 )?위력)\s*\+\s*\((?:[^()]|\([^()]*\))*\)\s*\(\s*최대\s*(\d+)\s*\)")
EGO_SELF_PER = re.compile(r"자신의\s*\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(\d+)\s*당,?\s*((?:합 |코인 |최종 |기본 )?위력|피해량)\s*\+\s*(\d+(?:\.\d+)?)\s*%?")
EGO_ALL_SPENT = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\s*(?:을|를)?\s*(?:전부|모두) 소모")
EGO_SPENT_PER = re.compile(r"소모(?:값|한 수치)\s*(\d+)\s*당,?\s*((?:합 |코인 |최종 |기본 )?위력|피해량)\s*\+\s*(\d+(?:\.\d+)?)\s*%?")
EGO_DOUBLE = re.compile(r"이 효과(?:와 최댓값)?(?:이|가)\s*2배")
EGO_ALT = re.compile(r"(?:위 효과를\s*)?대신(?:하여)?\s*")
_POW_KEY = {"합 위력": "clash", "코인 위력": "coin", "최종 위력": "final", "기본 위력": "base", "피해량": "dmg"}
_MAXSTK = None


@lru_cache(maxsize=None)
def raw_buffs():
    """정적 데이터 버프 항목 (static-data/buff, 파일 이름 순). 원본이 없으면 빈 튜플."""
    try:
        with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
            src = json.load(f)["sources"]["static"]
        d = os.path.join(ROOT, src["dir"], src["static_path"], "buff")
        out = []
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".json"):
                with open(os.path.join(d, fn), encoding="utf-8-sig") as f:
                    out += json.load(f).get("list", [])
        return tuple(out)
    except (OSError, KeyError, ValueError):
        return ()


@lru_cache(maxsize=None)
def special_status():
    """특수 키워드 버프 id → 기본 키워드 (정적 데이터 categoryKeywordList: [흑염] DarkFlame → Combustion, [못] → Laceration, [깊은 눈물] → Charge …)."""
    base = {k.upper(): k for k in MAIN_STATUS}
    return {b["id"]: base[c] for b in raw_buffs() for c in b.get("categoryKeywordList") or () if c in base and b["id"] not in MAIN_STATUS}


# 데이터에 양이 없는 부여의 평균 양: 자리표시 -1 (계산식으로 정해지는 양)과 설명문에만 있는 [나비]·S2 [흑염]. 스킬 id -> (시점, 키워드, 위력, 횟수).
# 시뮬 보스전 200시행에서 그 코인이 맞을 때(skill 은 스킬을 쓸 때)마다 실제로 준 평균, 조건이 안 맞은 때는 0 으로 (2026-12-23).
# [나비]는 소모한 탄환 수 그대로 (S3 3코인 '전부 소모'만 평균). 10605 S3 'K사 앰플'은 스스로 얻는 길이 수비·재생뿐이라 0.
STATUS_AMOUNT = {
    1010802: (("coin2", "Sinking", 1.3, 0), ("coin3", "Sinking", 1.3, 0)),   # [탐구한 지식]만큼
    1011001: (("coin1", "Sinking", 1, 0), ("coin2", "Sinking", 1, 0)),
    1011002: (("coin1", "Sinking", 5, 0), ("coin2", "Sinking", 1, 0)),
    1011003: (("coin1", "Sinking", 1, 0), ("coin2", "Sinking", 6, 0), ("coin3", "Sinking", 9.3, 0)),
    1011303: (("skill", "Breath", 3.1, 0),),   # [찢어진 추억]당 1 (최대 7)
    1021003: (("coin1", "Charge", 0, 5.8), ("coin2", "Charge", 0, 5.7)),   # 충전 + 5 (최대 8)
    1041002: (("coin3", "Charge", 3, 0),),   # 대상 출혈 / 2 만큼 [적안] (최대 3)
    1041302: (("coin2", "Breath", 3.9, 0),),   # 대상 파열 / 5 + 2 (최대 6)
    1051002: (("coin2", "Sinking", 2.1, 0),),   # [탐구한 지식] x 2
    1060503: (("coin2", "Burst", 0, 0),),
    1060702: (("coin3", "Laceration", 0, 1.4),),   # 속도 차이만큼 (최대 4)
    1061201: (("coin1", "Charge", 0, 2.3),),   # 충전 + 1 (최대 4)
    1061203: (("coin1", "Charge", 0, 3.8),),   # 충전 + 3 (최대 8)
    1070903: (("coin3", "Charge", 0, 2.5),),   # 충전 x 3 (최대 9)
    1081202: (("coin3", "Breath", 5, 2.4),),   # 대상 파열만큼 (최대 5), 앞면이면 횟수도 (최대 3)
    1091303: (("coin3", "Sinking", 1.9, 0),),   # [지키는 검]만큼 (최대 5)
    1110603: (("skill", "Breath", 2.3, 0),),   # 합 승리 시 합 횟수만큼
    1110701: (("coin2", "Combustion", 1.5, 0),),   # 대상의 [흑염]만큼
    1110702: (("coin1", "Combustion", 2.6, 0), ("coin2", "Combustion", 1.1, 0)),   # [마탄]만큼 [흑염], [흑염]만큼 화상
    1110703: (("coin1", "Combustion", 2.1, 0),),   # [마탄]만큼 [흑염]
    1121502: (("coin2", "Charge", 0, 3.5),),   # 충전 + 2 (최대 5)
}


def keyword_buffs(s):
    """인격 스킬의 부여를 키워드 기준이 세는 꼴로 (2026-12-23 사용자 카드 "둘 다 시험 계산": 빠진 고유 효과): 특수 키워드는 기본 키워드로,
    데이터에 양이 없는 부여는 STATUS_AMOUNT 의 평균 양으로 (그 동기화 단계에 코인의 글이 아직 없으면 뺀다).
    같은 특수 충전인 [맥동]·[보존]·[표류 관성]은 데이터가 이미 Charge 로 적는다."""
    sp = special_status()
    out = [{**b, "keyword": sp[b["keyword"]]} if b["keyword"] in sp else b for b in s["buffs"]]
    return out + [{"when": w, "keyword": k, "potency": p, "count": c, "side": "self" if k in ("Breath", "Charge") else "enemy", "script": ""}
                  for w, k, p, c in STATUS_AMOUNT.get(s["id"], ()) if w == "skill" or any(x["desc_kr"] for x in s["coins"][int(w[4:]) - 1:int(w[4:])])]


def unknown_amounts(s):
    """키워드 부여인데 양이 자리표시 -1 이고 STATUS_AMOUNT 에도 없는 것 (0 으로 센다)."""
    sp, known = special_status(), {x[:2] for x in STATUS_AMOUNT.get(s["id"], ())}
    out = []
    for b in s["buffs"]:
        k = sp.get(b["keyword"], b["keyword"])
        if min(b["potency"], b["count"]) < 0 and k in MAIN_STATUS and (b["side"] == "enemy" or k in ("Breath", "Charge")) and (b["when"], k) not in known:
            out.append(b)
    return out


_APPLY = r"\s*\d*(?:\s*,\s*[가-힣 ]+?\s*\d+)*[^.\n]{0,12}부여(?!된|되|하는|할|값|받)"   # "3 부여", "3, 공격 위력 감소 2 부여", "1을 다음 턴에 부여"
_SIN_TYPE = tuple(SIN_KR.values()) + ("참격", "관통", "타격")
DEBUFF_RE = {k: re.compile("".join(f"(?<!{w} )" for w in not_) + (rx or re.escape(k)) + _APPLY) for k, not_, rx in (
    ("속박", (), None), ("마비", (), None), ("취약", _SIN_TYPE, None), ("참격 취약", (), None), ("관통 취약", (), None), ("타격 취약", (), None),
    ("죄악 취약", (), "(?:" + "|".join(SIN_KR.values()) + r")\s*취약"), ("내성 약화", (), None),
    ("공격 레벨 감소", (), None), ("방어 레벨 감소", (), None), ("공격 위력 감소", (), None), ("수비 위력 감소", (), None), ("합 위력 감소", (), None),
    ("위력 감소", ("공격", "수비", "합", "코인", "최종", "기본"), None), ("피해량 감소", (), None), ("받는 피해량 증가", (), None),
    ("무장 해제", (), None), ("침묵", (), None))}


def debuff_kinds(lines):
    """설명문이 적에게 거는 약화의 종류. 부여하는 문장만 세고 (조건 "[속박]이 있으면", 자신이 얻는 것은 뺀다) 대괄호는 있어도 없어도 된다
    (2026-12-23. 전에는 '[취약' 꼴이 글에 나오기만 하면 세서 대괄호 없이 적힌 인격 등 51명은 덜 세고, 조건이나 자기 몫만 적힌 4명은 더 셌다)."""
    out = set()
    for l in lines:
        l = re.sub(r"\s+", " ", l.replace("[", "").replace("]", " "))
        l = re.sub(r"적이 (.+?) ?(?:을|를) 얻음", r"\1 부여", l)
        out |= {k for k, rx in DEBUFF_RE.items() if rx.search(l)}
    return out


def support_points(formula, z, w):
    """지원 기준 = (1 - w) x 계산식 + w x 팀 기여 z (w = 시뮬 비중). 평균보다 낮아도 감점하지 않는 가산 기준이라 두 몫 모두 0 아래는 0:
    설명문에 아군 줄이 없다고 시뮬이 잰 팀 기여를 깎지 않고, 시뮬이 못 재는 도움(회복·아군 강화)이 많은 인격도 깎지 않는다 (2026-12-23)."""
    return (1 - w) * max(0.0, formula) + w * max(0.0, z)


def support_loss(formula, lines, w=0.0):
    """소속 팀원이 없을 때 지원 기준에서 빠지는 몫: 계산식(보정 포함) 가운데 소속 의존 줄이 만든 lines. 시뮬이 섞인 비중 w 는 그 기준(쓸만한 아군·혼자)의
    시뮬이 이미 그만큼의 아군으로 쟀으므로 계산식 비중만 뺀다 (support_points 의 차이, 2026-12-23)."""
    return support_points(formula, 0.0, w) - support_points(formula - lines, 0.0, w)


def mirror_points(r, lg, c0, k, share):
    """거울 던전 인격 점수의 몫 (2026-12-23 사용자 카드 "둘 다 시험 계산"): 종합 점수 + 상점 스킬 교체 몫 + 기프트 몫.
    k = ln(시뮬 피해) 1 이 종합 점수로 얼마인가 (덱 시너지의 K). lg = ln(기프트 있음 / 없음 8턴 피해), c0 = 범용 기프트만 든 ln 배율의 인격 평균.
    기프트 몫은 share(config mirror_gift_share)만큼만: 온전히 더하면 기프트 배율의 차이가 인격 차이를 덮는다."""
    swap = round(k * math.log1p(r.get("md_swap_gain") or 0.0), 3)
    gift = round(share * k * (lg - c0), 3)
    return {"md_swap_pts": swap, "gift_pts_id": gift, "score_mirror_gift": round(r["score_holistic"] + swap + gift, 3)}


def buff_max_stack():
    """상태 한국어 이름 → 데이터 최대 수치 (static-data buff maxStack: [나생] 999, [잿빛 탄환] 5, [눈물로 벼려낸 검] 3).
    원본이 없으면 빈 dict (그때 'N당' 줄은 한 번 값 그대로)."""
    global _MAXSTK
    if _MAXSTK is None:
        _MAXSTK = {}
        try:
            ms = {b["id"]: b["maxStack"] for b in raw_buffs() if b.get("maxStack")}
            with open(os.path.join(ROOT, "data", "keywords.json"), encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    if k in ms and v.get("kr"):
                        _MAXSTK[v["kr"]] = ms[k]
        except (OSError, KeyError, ValueError):
            pass
    return _MAXSTK
EGO_KW_KR = {"Combustion": "화상", "Laceration": "출혈", "Vibration": "진동", "Burst": "파열", "Sinking": "침잠", "Breath": "호흡", "Charge": "충전"}


def ego_norm_caps(line):
    """parse_mods 가 못 읽는 상한 꼴을 읽는 꼴로 바꾼다 (Gemini 대조 2026-12-11).
    - '합 위력 +1, 피해량 +6% (각각 최대 8, 최대 30%)' → 각 수치 뒤에 '(최대 8)', '(최대 30%)' (착영휘도: 합 위력 1 → 8, 피해량 6% → 30%)
    - '(최대 3, 코인당 1회)', '(최대 30%, 소수점 버림)' → '(최대 3)', '(최대 30%)'
    - '…만큼 피해량(이) 증가 (최대 20%)' (숫자 없이 '증가') → '피해량 +20%' (하모니 '잃은 체력 비율만큼', 4번째 성냥불 '화상 위력 1당 5%만큼')
    - '최종 위력 + (최대 공명 수) (최대 6)' → '최종 위력 +6' (흉통 료슈, 2026-12-11 조건 전부 충족)"""
    m = EGO_CAP_EACH.search(line)
    if m:
        caps = [c.strip().replace("최대", "").strip() for c in m.group(1).split(",")]
        pre = line[:m.start()]
        mods = list(re.finditer(_MOD_ONE, pre))
        if mods and len(mods) == len(caps):
            out, last = "", 0
            for mm, cap in zip(mods, caps):
                out += pre[last:mm.end()] + f" (최대 {cap})"
                last = mm.end()
            line = out + pre[last:] + line[m.end():]
    line = EGO_CAP_TAIL.sub(lambda m: f"(최대 {m.group(1).strip()})", line)
    line = EGO_POW_FORMULA.sub(lambda m: f"{m.group(1)} +{m.group(2)}", line)
    return EGO_INC_CAP.sub(lambda m: f"피해량 +{m.group(1)}%", line)


def ego_in_branch(l, branch):
    """이 줄이 대상 수 갈래에 들어가나. 코인 설명 한 칸의 '\n- 공격 대상이 1명이면, 이 효과가 2배' 같은 하위 줄은 머리 줄 효과를 바꾸는
    것이라 머리 줄(첫 줄)만 본다."""
    h = l.split("\n")[0]
    return not (branch == "single" and EGO_MULTI_TG.search(h) or branch == "multi" and EGO_ONE_TG.search(h))


def _read(line):
    """parse_mods 가 이 줄에서 읽는 값 ('대신'·'합 패배' 줄은 0)."""
    from build import parse_mods
    return parse_mods([line])


# 대상별 피해 (2026-12-11 상위 E.G.O 원문 대조, 사용자 "파도의 만가도 다시 체크해봐" 뒤 이어서)
EGO_MAIN_DMG = re.compile(r"메인 타겟에게 가하는 피해량\s*\+")
EGO_REPLACE = re.compile(r"해당 효과가\s*피해량\s*\+\s*\d+(?:\.\d+)?\s*%\s*로 적용")
EGO_ALLY_TG = re.compile(r"(?:메인 타겟|대상)이 아군이면")
EGO_SUB_ONLY = re.compile(r"서브 타겟만 피해")


def ego_replaced(s, A=None, names=()):
    """하위 줄이 머리 줄 효과를 바꾸는 꼴의 머리 줄 (착영휘도 '… 메인 타겟에게 가하는 피해량 +100%' /
    '- 검계 우두머리 뫼르소면, 해당 효과가 피해량 +200%로 적용'). 하위 줄을 세면 머리 줄 값은 뺀다 (+300% 가 아니라 +200%).
    조건 전부 충족을 끄면 인격 전용 하위 줄을 안 세므로 머리 줄이 그대로 남는다."""
    lines = (s.get("desc_kr") or "").split("\n")
    on = (A or {}).get("ego_cond_all", True)
    idl = set() if on else {t for t, h, b in ESUP.units(lines) if ESUP.id_specific(t, h, b, names)}
    out, head = [], None
    for l in lines:
        if not l.strip().startswith("-"):
            head = l
        elif head and EGO_REPLACE.search(l) and l not in idl and head not in out:
            out.append(head)
    return out


def ego_main_bonus(s, A=None, names=(), branch=None):
    """메인 타겟에게만 붙는 피해량 보너스 (스킬 몫, 코인별 몫). 광역 값(추가 대상 몫)은 이 보너스를 뺀 피해로 잰다.
    전에는 추가 대상도 같은 보너스를 받았다 (착영휘도 가중치 3: 메인 타겟 +200% 에 광역 1.6배)."""
    lines = (s.get("desc_kr") or "").split("\n")
    on = (A or {}).get("ego_cond_all", True)
    skip = set(ego_replaced(s, A, names)) | set(ego_superseded(s))
    if not on:
        skip |= {t for t, h, b in ESUP.units(lines) if ESUP.id_specific(t, h, b, names)}
    sk, head_main = 0.0, False
    for l in lines:
        sub = l.strip().startswith("-")
        if not sub:
            head_main = bool(EGO_MAIN_DMG.search(l))
        if l in skip or not ego_in_branch(l, branch):
            continue
        if EGO_MAIN_DMG.search(l) or (sub and head_main and EGO_REPLACE.search(l)):
            sk += _read(ego_norm_caps(l))["dmg"]
    coins = []
    for c in s.get("coins") or []:
        coins.append(sum(_read(ego_norm_caps(d))["dmg"] for d in c.get("desc_kr", [])
                         if EGO_MAIN_DMG.search(d) and ego_in_branch(d, branch) and not re.match(r"\s*\[재사용", d)))
    return sk, coins


def ego_random_target(s):
    """코인마다 공격 대상 중 하나를 무작위로 골라 그 대상만 치는 스킬 (엄숙한 애도: 이상 [광역 난사], 그레고르 '이 스킬의 코인을 굴릴 때,
    공격 대상 중에 하나를 무작위로 선택해 공격 … 해당 코인의 피해는 선택된 공격 대상에게만 적용됨', 스크립트 DealRandomTargetAmongTargets…).
    대상이 늘어도 코인 수만큼만 치므로 광역 값은 1배."""
    return any(x.startswith("DealRandomTargetAmongTargets") for x in s.get("skill_scripts") or [])


def ego_text_mods(s, names=(), branch=None, A=None):
    """E.G.O 설명문을 다시 읽은 조건 충족 보정. (스킬 보정 dict, 코인별 [위력, 피해량] 보정, 코인 지정 피해 [(대상, 값)], 고친 줄 수).
    build.py 가 읽은 값(s.cond, 코인 cond_power·cond_dmg)에 더할 차이를 돌려준다.
    branch: '대상 1명'(공격 대상이 1명이면 …) 갈래 'single', 여럿(공격 대상이 N명 이상 …) 갈래 'multi', 둘 다 없으면 None.
      그 갈래에 맞지 않는 줄은 빼고 읽는다.
    - 상한 꼴 (ego_norm_caps).
    - 'N번째로 사용할 코인의 피해량 +X%', '마지막 코인의 피해량 +X%': parse_mods 는 스킬(또는 그 코인) 전체에 더했다 (눈부시지 않은 영광 - 광휘
      '4번째로 사용할 코인의 피해량 +100%' 가 모든 타격에 +100%). 그 코인 몫으로 옮긴다 (ego_skill_metrics 가 재사용 타격 수로 나눔).
    - '자신의 [X]을 모두 소모하고, 소모한 수치 N당 피해량 +K% (최대 M%)' 에서 X 를 이 스킬의 '[공격 종료시] [X] k 얻음' 으로만 얻으면
      (다른 공급은 처치 조건뿐: 삼천대세계 료슈 [나생]) M 대신 쓰고 나서 쌓이는 평균 (ego_own_stack 과 같은 규칙)."""
    A = A or {}
    on = A.get("ego_cond_all", True)   # 조건 전부 충족 (2026-12-11 사용자 결정, config assumptions.ego_cond_all)
    MS = buff_max_stack() if on else {}
    lines = (s.get("desc_kr") or "").split("\n")
    idl = ({t for t, h, b in ESUP.units(lines) if ESUP.id_specific(t, h, b, names)} if not on else set()) | set(ego_superseded(s))
    idl |= set(ego_replaced(s, A, names))   # 하위 줄이 바꾸는 머리 줄 (_ego_branch 가 값을 뺀다)
    uses = max(1, A.get("ego_reuse_uses", 2))
    d = s.get("desc_kr") or ""

    def keep(l):
        # '메인 타겟이 아군이면 … 피해량 +N%' (흉탄 이상 1번 코인 +105%)는 아군을 쏠 때의 값이라 적 피해에서 뺀다
        return ego_in_branch(l, branch) and not EGO_ALLY_TG.search(l.split("\n")[0])

    def one(l):
        """한 줄의 (보정 차이 dict, 코인 지정 [(대상, 값)])."""
        old = _read(l)
        if not keep(l):
            return {k: -v for k, v in old.items()}, []
        nl = ego_norm_caps(l)
        new = _read(nl)
        at = []
        if "대신" not in nl and "합 패배" not in nl:
            for g in EGO_COIN_AT.finditer(nl):
                x = float(g.group(2)) / 100
                new["dmg"] -= x
                at.append((int(g.group(1)) if g.group(1) else "last", x))
            for g in EGO_SPENT.finditer(nl if not on else ""):   # 조건 전부 충족이면 상한 그대로 (삼천대세계 +198%)
                gain = re.search(r"\[공격 종료시\]\s*\[" + re.escape(g.group(1)) + r"\]\s*(\d+)\s*얻음", d)
                if gain and len(re.findall(re.escape(g.group(1)) + r"\]?\s*\d+\s*얻음", d)) == 1:
                    avg = sum(int(gain.group(1)) * i for i in range(uses)) / uses
                    new["dmg"] += min(float(g.group(4)), float(g.group(3)) * avg / int(g.group(2))) / 100 - float(g.group(4)) / 100
            # '자신의 [X] N당 …+K' (상한 없음): 그 상태의 최대 수치(데이터 maxStack)까지 쌓인 것으로 ([잿빛 탄환] 1당 합 위력 +2 → 5개 +10,
            # [닳아버린 긍지] 20당 피해량 +1% → 999 에서 +49%, [눈물로 벼려낸 검] 1당 +50% → 3개 +150%). parse_mods 는 K 한 번을 읽었다.
            h = nl.split("\n")[0]
            for g in EGO_SELF_PER.finditer(h):
                k, mx = _POW_KEY.get(g.group(3)), MS.get(g.group(1))
                if k and mx and "(최대" not in h[g.end():g.end() + 8]:
                    new[k] += float(g.group(4)) / (100 if k == "dmg" else 1) * (mx // int(g.group(2)) - 1)
        # '- 공격 대상이 1명이면, 이 효과가 2배로 적용됨' (삼천대세계 3번 코인): 대상 1명 갈래에서 머리 줄 피해량 2배
        for sub in l.split("\n")[1:]:
            if EGO_DOUBLE.search(sub) and (branch == "single" if EGO_ONE_TG.search(sub) else on):
                new["dmg"] *= 2
        return {k: new[k] - old[k] for k in old}, at

    sk = {"coin": 0.0, "final": 0.0, "clash": 0.0, "base": 0.0, "dmg": 0.0}
    at_all, n_fix = [], 0
    head, spent = "", None
    for l in lines:
        if l in idl:
            continue
        dd, at = one(l)
        sub = l.strip().startswith("-")
        if not sub:
            head, spent = l, None
            g = EGO_ALL_SPENT.search(l)
            if g:
                spent = g.group(1)
        elif on and keep(head):
            # '[잿빛 탄환]을 전부 소모하고 아래 효과 적용 / - 소모값 1당 피해량 +8%': 최대 수치(5)만큼
            g = EGO_SPENT_PER.search(l)
            mx = MS.get(spent) if spent else None
            if g and mx and _POW_KEY.get(g.group(2)):
                k = _POW_KEY[g.group(2)]
                dd[k] = dd.get(k, 0) + float(g.group(3)) / (100 if k == "dmg" else 1) * (mx // int(g.group(1)) - 1)
            # '- [경화막]이 있으면, 이 효과와 최댓값이 2배로 증가' (명령 : 용해): 머리 줄 피해량 한 번 더
            if EGO_DOUBLE.search(l) and not EGO_ONE_TG.search(l):
                dd["dmg"] = dd.get("dmg", 0) + _read(ego_norm_caps(head))["dmg"]
        for k, v in dd.items():
            sk[k] += v
        at_all += at
        n_fix += any(abs(v) > 1e-9 for v in dd.values()) or bool(at)
    # '대신' 위력 갈래 (parse_mods 는 '대신' 줄을 안 읽음): 머리 줄 + '-' 하위 줄 묶음마다 가장 큰 쪽
    # (오혈읍루 - 종 '[오혈]이 3 이상이면 기본 위력 +1 / - 5 이상이면, 위 효과를 대신하여 … 기본 위력 +3' → +3, 흉통 료슈 '대신 최종 위력 + (최대 공명 수) (최대 6)' → +6)
    groups = []
    for l in lines:
        if l.strip().startswith("-") and groups:
            groups[-1].append(l)
        else:
            groups.append([l])
    for g in groups:
        alts = [l for l in g if "대신" in l and l not in idl and keep(g[0])]
        if not alts:
            continue
        for k in ("coin", "final", "clash", "base"):
            plain = sum(_read(ego_norm_caps(l))[k] for l in g if "대신" not in l and l not in idl)
            best = max(_read(ego_norm_caps(EGO_ALT.sub("", l)))[k] for l in alts)
            if best > plain:
                sk[k] += best - plain
                n_fix += 1
    coins = []
    for c in s.get("coins") or []:
        cp, cdm, old = 0.0, 0.0, 0.0
        for l in c.get("desc_kr", []):
            if re.match(r"\s*\[재사용", l):   # build 와 같이: [재사용 적중시] 피해 증가는 재사용 코인에만 (reuse.py)
                continue
            dd, at = one(l)
            cp += dd["coin"] + dd["final"] + dd["base"]
            cdm += dd["dmg"]
            old += _read(l)["dmg"]
            at_all += at
            n_fix += any(abs(v) > 1e-9 for v in dd.values()) or bool(at)
        coins.append([cp, cdm, old])
    return sk, coins, at_all, n_fix


def ego_buffs(s, A):
    """E.G.O 상태이상 부여 (데이터 buffs)를 설명문과 맞춘다 (Gemini 대조 2026-12-11). 입력은 바꾸지 않고 사본을 돌려준다.
    - '대상이 아군이면' 에만 주는 부여(스크립트 …IfAlly…: 눈물로 벼려낸 검 [양극성]의 아군 [호흡] 5·횟수 3·[충전] 6)는 뺀다 (PR #35).
    - 대상 RandomEnemyN(무작위 적 N명)은 적이다. 전에는 대상 분류 'other' 라 안 셌다 (카포테 '무작위 적 5명에게 화상 3', 홍염살 이스마엘).
    - 스크립트 GiveBuffOr…(문턱을 넘으면 대신 위력 증가)의 수치는 문턱이다. 설명문의 '…만큼 [X] 얻음 (최대 N)' 의 N 을 쓴다
      (흉통 료슈: 데이터 [호흡] 15·횟수 5 는 '15 이상이면 대신' 의 문턱, 실제 얻는 양은 최대 6·3).
    - '[출혈] 1 ~ 4 부여', '[충전] 횟수 1~3 증가' 처럼 범위로 주는 스크립트(…Range…, …Random…)는 데이터에 최솟값만 있다. 평균을 쓴다.
    - 앞면(…Head)·뒷면(…Tail)·크리티컬(…Critical…)에만 주는 부여는 그 확률을 곱한다 (정신력 45 앞면 확률, crit_rate_other)."""
    p = head_chance(A["sp_high"])
    crit = A.get("crit_rate_other", 0.15)
    out = []
    for b in s.get("buffs") or []:
        sc = b.get("script") or ""
        if "IfAlly" in sc:
            continue
        b = dict(b)
        if b["side"] == "other" and str(b.get("target") or "").startswith("RandomEnemy"):
            b["side"] = "enemy"
        kr = EGO_KW_KR.get(b["keyword"])
        w = b.get("when") or "skill"
        if w.startswith("coin") and w[4:].isdigit() and int(w[4:]) <= len(s.get("coins") or []):
            txt = "\n".join(s["coins"][int(w[4:]) - 1].get("desc_kr", []))
        else:
            txt = s.get("desc_kr") or ""
        if kr and sc.startswith("GiveBuffOr"):
            for f, pat in (("potency", rf"만큼\s*\[{kr}\]\s*(?:얻음|부여)\s*\(\s*최대\s*(\d+)"), ("count", rf"만큼\s*\[{kr}\]\s*횟수\s*증가\s*\(\s*최대\s*(\d+)")):
                g = re.search(pat, txt)
                if (b.get(f) or 0) > 0 and g:
                    b[f] = int(g.group(1))
        if kr and re.search(r"Range|Random", sc):
            g = re.search(rf"\[?{kr}\]?\s*(횟수\s*)?(\d+)\s*~\s*(\d+)", txt)
            if g:
                b["count" if g.group(1) else "potency"] = (int(g.group(2)) + int(g.group(3))) / 2
        f = p if "Head" in sc else (1 - p) if "Tail" in sc else crit if "Critical" in sc else 1.0
        if f != 1.0:
            b["potency"] = b["potency"] * f if (b.get("potency") or 0) > 0 else b.get("potency", 0)
            b["count"] = b["count"] * f if (b.get("count") or 0) > 0 else b.get("count", 0)
        out.append(b)
    return out


def ego_skill_metrics(s, A, panel, names=()):
    """E.G.O 스킬 지표 (2026-12-11 "에고쪽 계산을 다시 해봐").
    - 총 피해: 전에는 한 대상 피해 x 공격 가중치(가중치 7 이면 7배)였다. 인격은 보스 한 부위를 치는 시뮬에 광역을
      aoe_value 로 1.6배까지만 더한다. E.G.O 도 같은 규칙 (aoe_mult). 조건 충족 시나리오는 설명문의 '공격 가중치 +N' 을 더한 가중치로.
    - '이 스킬 공격 가중치보다 낮은 공격 대상 1당 피해량 +X%': 전에는 X 를 한 번만 셌다. 대상 sim_state.targets(보스 한 부위 = 1)
      기준 빈 자리 수 x X (오혈읍루 이스마엘 가중치 7: +15% → +90%).
    - 인격 전용 줄('검계 우두머리 뫼르소면, 해당 효과가 피해량 +200%로 적용')은 E.G.O 혼자 값의 조건 충족 보정에서 뺀다
      (서포트와 같은 규칙, egosup.id_specific).
    - Gemini 대조 (2026-12-11, ego_text_mods·ego_buffs): 상한 꼴, 코인 지정 피해, 쓰고 나서 쌓는 소모 자원, 상태이상 부여 대상·문턱·범위·면.
      '공격 대상이 1명이면 …' 보너스와 광역 값(대상 여럿)은 함께 일어나지 않는다. 그런 줄이 있으면 대상 1명 갈래(광역 1배, 빈 자리
      가중치 − 1 칸 모두)와 여럿 갈래(광역 aoe_mult, '1명이면' 줄 뺌, 'N명 이상이면' 줄 넣음)를 따로 재서 조건 충족 총 피해가 큰 쪽.
      전에는 둘 다 받았다 (구멍 뫼르소 가중치 7: 2번 코인 +100% 에 광역 1.6배).
    입력 s 는 바꾸지 않는다 (egos.json 은 이 스크립트의 입력이자 출력)."""
    d = s.get("desc_kr") or ""
    alltxt = d + "\n" + "\n".join(x for c in s.get("coins") or [] for x in c.get("desc_kr", []))
    branches = ["single", "multi"] if (EGO_ONE_TG.search(alltxt) or EGO_MULTI_TG.search(alltxt)) else [None]
    best = None
    for br in branches:
        m = _ego_branch(s, A, panel, names, br)
        if best is None or m["dmg_total_cond"] > best["dmg_total_cond"] + 1e-9:
            best = m
    return best


def _ego_branch(s, A, panel, names, branch):
    w0 = s.get("atk_weight") or 1
    w1 = w0 + ego_weight_add(s)
    cd = dict(s.get("cond") or {"coin": 0, "final": 0, "clash": 0, "base": 0, "dmg": 0})
    from build import parse_mods
    on = A.get("ego_cond_all", True)   # 조건 전부 충족이면 인격 전용 줄도 센다 (2026-12-11 사용자 결정)
    idl = [] if on else [t for t, h, b in ESUP.units((s.get("desc_kr") or "").split("\n")) if ESUP.id_specific(t, h, b, names)]
    for k, v in parse_mods(idl + ego_superseded(s) + ego_replaced(s, A, names)).items():
        cd[k] = round(cd.get(k, 0) - v, 4)
    sk_fix, coin_fix, coin_at, n_fix = ego_text_mods(s, names, branch, A)
    for k, v in sk_fix.items():
        cd[k] = round(cd.get(k, 0) + v, 4)
    # '피해량 +(식)% (최대 N%)': 계산식 보정(build.parse_mods)이 못 읽어 0 이었다 (영속, 낮은울음, 구멍 뫼르소 첫 코인).
    # 조건 충족 시나리오라 최대치 N. '대신' 갈래가 있으면 더 큰 쪽 하나.
    def fmax(lines):
        plain, alt = 0.0, 0.0
        for l in lines:
            if not ego_in_branch(l, branch) or EGO_ALLY_TG.search(l):
                continue
            for m in EGO_FDMG.finditer(ego_norm_caps(l)):
                if "대신" in l:
                    alt = max(alt, float(m.group(1)) / 100)
                else:
                    plain += float(m.group(1)) / 100
        return max(plain, alt)
    cd["dmg"] = round(cd.get("dmg", 0) + fmax([l for l in (s.get("desc_kr") or "").split("\n") if l not in idl]), 4)
    coins = []
    for c, (cp, cdm, old) in zip(s.get("coins") or [], coin_fix):
        add = fmax(l for d in c.get("desc_kr", []) for l in [d.replace("\n", " ")])
        if add or cp or cdm:
            # build: cond_dmg = max(설명문 피해량, 스크립트 dmg_bonus). 설명문 쪽에 차이를 더하고 다시 max
            base_dmg = max(old + cdm, c.get("dmg_bonus", 0)) if cdm else c.get("cond_dmg", c.get("dmg_bonus", 0))
            coins.append({**c, "cond_power": c.get("cond_power", 0) + cp, "cond_dmg": base_dmg + add})
        else:
            coins.append(c)
    m_ = EGO_LOW_TG.search(s.get("desc_kr") or "")
    low = 0.0
    if m_:
        x = float(m_.group(1)) / 100
        slots = max(0.0, w1 - A.get("sim_state", {}).get("targets", 1)) if branch == "single" else empty_slots(w1, A)
        low = x * slots - x
        cd["dmg"] = round(cd.get("dmg", 0) + low, 4)
    for _, x, avg in ([] if on else ego_own_stack(s, max(1, A.get("ego_reuse_uses", 2)))):   # 켜져 있으면 ego_text_mods 가 최대 수치로
        cd["dmg"] = round(cd.get("dmg", 0) - x + x * avg, 4)
    # '이 코인은 메인 타겟에게만 적중함', '이 코인에는 메인 타겟만 피해를 입음' (구멍 뫼르소 1번 코인 + 재사용 4회, 흉탄 이상):
    # 그 코인의 피해에는 광역 값을 곱하지 않는다 (Gemini 대조 2026-12-11)
    coins = [{**c, "main_only": True} if any(EGO_MAIN_ONLY.search(x) for x in c.get("desc_kr", [])) else c for c in coins]
    # '이 코인에는 서브 타겟만 피해를 입음' (흉탄 이상 2번 코인): 메인 타겟은 안 맞으므로 한 대상 피해에서 빼고 추가 대상 몫에만 센다
    coins = [{**c, "sub_only": True} if any(EGO_SUB_ONLY.search(x) for x in c.get("desc_kr", [])) else c for c in coins]
    buffs = ego_buffs(s, A)
    m = skill_metrics({**s, "cond": cd, "coins": coins, "buffs": buffs}, A, panel)
    if coin_at and coins:
        # 코인 지정 피해 (ego_text_mods): 그 코인의 타격 수(1 + 조건 충족 재사용 횟수)로 나눠 그 코인에만 더한다
        ru = {i: ex for i, _, ex in m.get("reuse_coins") or []}
        coins = [dict(c) for c in coins]
        n = len(coins)
        for tg, x in coin_at:
            i = n if tg == "last" or tg > n else tg
            coins[i - 1]["cond_dmg"] = coins[i - 1].get("cond_dmg", coins[i - 1].get("dmg_bonus", 0)) + x / (1 + ru.get(i, 0.0))
        m = skill_metrics({**s, "cond": cd, "coins": coins, "buffs": buffs}, A, panel)
    hit = s["def_type"] in ("ATTACK", "COUNTER") and not (NOHIT & set(s.get("skill_scripts") or []))
    sub = sub_target_mult(s)
    # 메인 타겟 전용 보너스(ego_main_bonus)를 뺀 조건 충족 피해: 추가 대상 한 명이 받는 몫
    mb_sk, mb_coins = ego_main_bonus(s, A, names, branch)
    m2 = None
    if mb_sk or any(mb_coins):
        coins2 = [{**c, "cond_dmg": c.get("cond_dmg", c.get("dmg_bonus", 0)) - x} if x else c for c, x in zip(coins, mb_coins)]
        m2 = skill_metrics({**s, "cond": {**cd, "dmg": round(cd.get("dmg", 0) - mb_sk, 4)}, "coins": coins2, "buffs": buffs}, A, panel)
    rand = ego_random_target(s)
    for tag, w in (("sp45", w0), ("sp0", w0), ("cond", w1)):
        for nr in ("", "_nr"):
            mult = 1.0 if ((branch == "single" and tag == "cond") or rand) else aoe_mult(w, A, sub)
            e = m2 if (m2 and tag == "cond") else m
            extra = e[f"dmg_{tag}{nr}"] - e.get(f"dmg_main_{tag}{nr}", 0.0)        # 추가 대상 한 명 몫 (서브 타겟만 맞는 코인 포함)
            main = m[f"dmg_{tag}{nr}"] - m.get(f"dmg_sub_{tag}{nr}", 0.0)          # 메인 타겟이 받는 피해
            m[f"dmg_{tag}{nr}"] = main if hit else 0.0
            m[f"dmg_total_{tag}{nr}"] = (main + (mult - 1) * extra) if hit else 0.0
    m["atk_weight_cond"] = w1
    m["low_tg_dmg"] = round(low, 4)
    m["tg_branch"] = {"single": "대상 1명", "multi": "대상 여럿"}.get(branch, "")
    m["text_fix_lines"] = n_fix
    # 재사용할 때마다 자기 체력을 깎는 코인 (하모니 3번 코인 '4 ~ 8 만큼 체력 피해 입음 … 이후 이 코인 재사용'): 평균 x 재사용 횟수
    ru = {i: ex for i, _, ex in m.get("reuse_coins") or []}
    shp = 0.0
    for i, c in enumerate(s.get("coins") or [], 1):
        for d in c.get("desc_kr", []):
            g = EGO_SELF_DMG.search(d)
            if g:
                shp += (int(g.group(1)) + int(g.group(2))) / 2 * (ru.get(i, 0.0) if "재사용" in d else 1.0)
    m["self_hp_dmg"] = round(shp, 3)
    drain = sum(int(a) * int(b) for a, b in EGO_SP_DRAIN.findall(s.get("desc_kr") or ""))
    m["sp_drain"] = drain
    return m


def head_chance(sp):
    return min(0.95, max(0.05, 0.5 + sp / 100))


def signed(skill):
    return tuple(c["power"] if c["op"] == "ADD" else -c["power"] for c in skill["coins"])


def roll_dist(base, coins, p):
    """코인 묶음의 최종 위력 분포 {위력: 확률}."""
    dist = {base: 1.0}
    for v in coins:
        nxt = {}
        for k, pr in dist.items():
            nxt[k + v] = nxt.get(k + v, 0) + pr * p
            nxt[k] = nxt.get(k, 0) + pr * (1 - p)
        dist = nxt
    return {max(k, 0): v for k, v in dist.items()} if min(dist) < 0 else dist


def clash_level_power(diff):
    """공격 레벨 차 diff(내 공격 레벨 - 상대 공격 레벨)의 합 위력 (내 쪽, 상대 쪽). 게임 원문 story-data KR_TutorialRenewalDesc
    "공격 레벨이 대상과 3 차이 날 때마다 합 위력이 1씩 증가", 위키 Battle "1 Power per 3 Level difference, rounded down": 높은 쪽만 3 당 1.
    sim.clash_level_power 와 같은 규칙 (2026-12-21 검증 V2 발견 F11)."""
    d = int(diff)
    return (d // 3, 0) if d >= 0 else (0, (-d) // 3)


def panel_clash_win(base, coins, p, oc, panel, p_enemy):
    """합 표본(panel) 상대 평균 합 승률. 표본 항목은 (기본 위력, 코인들[, 공격 레벨 보정]). 내 스킬 보정 oc 와 상대 보정의 차로
    공격 레벨 차 합 위력을 더한다 (같은 레벨 인격끼리라 레벨 차 = 스킬 보정 차)."""
    tot = 0.0
    for e in panel:
        b, cv = e[0], e[1]
        lm, le = clash_level_power(oc - (e[2] if len(e) > 2 else 0))
        tot += clash_win(base + lm, coins, p, b + le, cv, p_enemy)
    return tot / len(panel)


@lru_cache(maxsize=None)
def clash_win(base_a, coins_a, p_a, base_b, coins_b, p_b):
    """합 승률. 매 라운드 남은 코인을 모두 던지고, 진 쪽이 앞 코인 1개를 잃는다. 동률은 재굴림."""
    na, nb = len(coins_a), len(coins_b)
    if na == 0:
        return 0.0
    if nb == 0:
        return 1.0

    @lru_cache(maxsize=None)
    def go(i, j):
        if i == na:
            return 0.0
        if j == nb:
            return 1.0
        da, db = roll_dist(base_a, coins_a[i:], p_a), roll_dist(base_b, coins_b[j:], p_b)
        pw = sum(x * y for ka, x in da.items() for kb, y in db.items() if ka > kb)
        pl = sum(x * y for ka, x in da.items() for kb, y in db.items() if ka < kb)
        if pw + pl < 1e-12:
            return 0.5
        return (pw * go(i, j + 1) + pl * go(i + 1, j)) / (pw + pl)
    return go(0, 0)


def skill_metrics(s, A, panel, crit=None):
    """스킬 하나의 위력·피해·합 승률·상태이상. crit 은 주인의 크리티컬 확률 (크리티컬 적중 재사용용, 없으면 crit_rate_other).
    코인 재사용(pipeline/reuse.py)은 재사용된 코인을 기대 횟수만큼 더 친다. *_nr 은 재사용을 뺀 값 (직접 읽은 보정과 이중 계산 정리용)."""
    v = signed(s)
    base = s["base_power"]
    n_c = len(s["coins"])
    ru = RU.parse_reuse(s, A)
    for j, r_ in enumerate(ru):   # 시뮬레이터가 잰 조건 충족 빈도 (sim.json sim_reuse_rate, 조건을 읽은 규칙만). 없으면 reuse_cond 가정값
        r_["rate"] = SIM_REUSE_RATE.get(f"{s.get('id')}:{j}")
    rb = RU.reuse_bonus(s) if ru else {}
    crit = A.get("crit_rate_other", 0.15) if crit is None else crit
    oc = s.get("offense_correction") or 0   # 합 표본과의 공격 레벨 차 합 위력 (panel_clash_win)
    m = {"max_power": base + sum(x for x in v if x > 0), "min_power": max(0, base + sum(x for x in v if x < 0)),
         "offense_level": A["level"] + s["offense_correction"]}
    hit = s["def_type"] in ("ATTACK", "COUNTER")
    for tag, sp in (("sp45", A["sp_high"]), ("sp0", A["sp_low"])):
        p = head_chance(sp)
        m[f"exp_power_{tag}"] = base + p * sum(v)
        ex = RU.expected(ru, n_c, p, crit, sp, False, A) if ru else [0.0] * n_c
        bx = RU.bonus_of(rb, n_c, p, False)
        dmg, dnr, run = 0.0, 0.0, 0.0
        dm, dmn = 0.0, 0.0   # 메인 타겟에게만 적중하는 코인(E.G.O 쪽이 main_only 로 표시)의 몫: 광역 값을 곱하지 않는다
        ds, dsn = 0.0, 0.0   # 서브 타겟만 맞는 코인(sub_only)의 몫: 메인 타겟 피해에서 빼고 추가 대상 몫에만 센다
        for i, (c, x) in enumerate(zip(s["coins"], v)):
            run += p * x
            pw = max(0.0, base + run)
            dnr += (1 + c["dmg_bonus"]) * pw
            dmg += (1 + c["dmg_bonus"]) * pw + ex[i] * (1 + c["dmg_bonus"] + bx[i]) * pw
            if c.get("main_only"):
                dmn += (1 + c["dmg_bonus"]) * pw
                dm += (1 + c["dmg_bonus"]) * pw + ex[i] * (1 + c["dmg_bonus"] + bx[i]) * pw
            if c.get("sub_only"):
                dsn += (1 + c["dmg_bonus"]) * pw
                ds += (1 + c["dmg_bonus"]) * pw + ex[i] * (1 + c["dmg_bonus"] + bx[i]) * pw
        m[f"dmg_{tag}"] = dmg if hit else 0.0
        m[f"dmg_{tag}_nr"] = dnr if hit else 0.0
        m[f"dmg_main_{tag}"] = dm if hit else 0.0
        m[f"dmg_main_{tag}_nr"] = dmn if hit else 0.0
        m[f"dmg_sub_{tag}"] = ds if hit else 0.0
        m[f"dmg_sub_{tag}_nr"] = dsn if hit else 0.0
        m[f"dmg_total_{tag}"] = m[f"dmg_{tag}"] * max(1, s["atk_weight"] or 1)
        m[f"dmg_total_{tag}_nr"] = m[f"dmg_{tag}_nr"] * max(1, s["atk_weight"] or 1)
        m[f"reuse_{tag}"] = round(sum(ex), 3)
        if tag == "sp45":
            ex45 = ex
        if panel and s["can_clash"] and s["def_type"] in ("ATTACK", "GUARD", "EVADE"):
            m[f"clash_win_{tag}"] = panel_clash_win(base, v, p, oc, panel, A["enemy_head_chance"])
        else:
            m[f"clash_win_{tag}"] = None
    # 조건 충족 시나리오: 설명문의 조건부 위력/피해량 증가를 최대치로 적용 (정신력 높음 기준)
    cd = s.get("cond") or {"coin": 0, "final": 0, "clash": 0, "base": 0, "dmg": 0}
    p = head_chance(A["sp_high"])
    cv = tuple((x + cd["coin"] + c.get("cond_power", 0)) if x >= 0 else x for x, c in zip(v, s["coins"]))
    cbase = base + cd["base"] + cd["final"]
    m["max_power_cond"] = cbase + cd["clash"] + sum(x for x in cv if x > 0)
    ex = RU.expected(ru, n_c, p, max(crit, A.get("crit_rate_poise", 0.4)), A["sp_high"], True, A) if ru else [0.0] * n_c
    bx = RU.bonus_of(rb, n_c, p, True)
    dmg, dnr, run = 0.0, 0.0, 0.0
    dm, dmn = 0.0, 0.0
    ds, dsn = 0.0, 0.0
    dpw = 0.0   # 피해량 % 보정을 뺀 코인 피해 (위키 Damage Formula: [피해량 증가]·[취약]·스킬 피해량 +% 는 한 괄호에서 더함, Gemini 검토 2026-12-11)
    for i, (c, x) in enumerate(zip(s["coins"], cv)):
        run += p * x
        pw = max(0.0, cbase + run)
        f = 1 + c.get("cond_dmg", c["dmg_bonus"]) + cd["dmg"]
        dnr += f * pw
        dmg += f * pw + ex[i] * (f + bx[i]) * pw
        dpw += pw + ex[i] * pw
        if c.get("main_only"):
            dmn += f * pw
            dm += f * pw + ex[i] * (f + bx[i]) * pw
        if c.get("sub_only"):
            dsn += f * pw
            ds += f * pw + ex[i] * (f + bx[i]) * pw
    m["dmg_cond"] = dmg if hit else 0.0
    m["dmg_cond_pow"] = dpw if hit else 0.0
    m["dmg_cond_nr"] = dnr if hit else 0.0
    m["dmg_main_cond"] = dm if hit else 0.0
    m["dmg_main_cond_nr"] = dmn if hit else 0.0
    m["dmg_sub_cond"] = ds if hit else 0.0
    m["dmg_sub_cond_nr"] = dsn if hit else 0.0
    m["dmg_total_cond"] = m["dmg_cond"] * max(1, s["atk_weight"] or 1)
    m["dmg_total_cond_nr"] = m["dmg_cond_nr"] * max(1, s["atk_weight"] or 1)
    m["reuse_cond"] = round(sum(ex), 3)
    m["reuse_coins"] = [[i + 1, round(ex45[i], 2), round(ex[i], 2)] for i in range(n_c) if ex[i] or ex45[i]]
    if m["clash_win_sp45"] is not None:
        key = (round(cbase + cd["clash"], 2), tuple(round(x, 2) for x in cv))
        m["clash_win_cond"] = panel_clash_win(key[0], key[1], p, oc, panel, A["enemy_head_chance"])
    else:
        m["clash_win_cond"] = None
    # 적에게 적중하지 않는 스킬(DealNoTarget, ChangeAttackDamageToZero: 오혈읍루 - 시, 눈부시지 않은 영광 - 유수 등)은 피해·적 상태이상 0
    nohit = bool(NOHIT & set(s.get("skill_scripts") or []))
    if nohit:
        for k in ("dmg_sp45", "dmg_total_sp45", "dmg_sp0", "dmg_total_sp0", "dmg_cond", "dmg_total_cond", "dmg_main_sp45", "dmg_main_sp0", "dmg_main_cond",
                  "dmg_sub_sp45", "dmg_sub_sp0", "dmg_sub_cond"):
            m[k] = 0.0
            m[k + "_nr"] = 0.0
        m["dmg_cond_pow"] = 0.0
    # 상태이상: 코인 [적중시] 부여는 재사용마다 한 번 더, [재사용 적중시]에만 붙는 부여는 재사용 횟수만큼 (정신력 높음 기준)
    st, sdmg = {}, 0.0
    coef = A.get("status_damage_coef", {})
    for b in s["buffs"]:
        if nohit and b["side"] == "enemy":
            continue
        k = int(b["when"][4:]) - 1 if b["when"].startswith("coin") and b["when"][4:].isdigit() else None
        e_ = ex45[k] if k is not None and k < n_c else 0.0
        f = e_ if RU.reuse_only_buff(b) else 1 + e_
        if b["keyword"] in MAIN_STATUS:
            # 데이터 자리표시 -1(계산식으로 정해지는 양)은 0 으로, 자기에게 건 [화상]·[진동] 같은 대상 키워드는 상태 점수에서 뺀다 (2026-12-07)
            if b["side"] != "enemy" and b["keyword"] not in ("Breath", "Charge"):
                continue
            st[b["keyword"]] = st.get(b["keyword"], 0) + (max(0, b["potency"]) + max(0, b["count"])) * f
            if b["side"] == "enemy":
                sdmg += coef.get(b["keyword"], 0) * (max(0, b["potency"]) + 0.5 * max(0, b["count"])) * f
    m["status"] = st
    m["status_dmg"] = sdmg
    return m


def build_panel(identities, size):
    """합 기준 상대: 전체 인격 덱 스킬을 기대 위력 순으로 줄 세워 고르게 뽑은 표본. 항목 (기본 위력, 코인들, 공격 레벨 보정)."""
    pool = []
    for i in identities:
        for s in i["skills"]:
            if s["def_type"] == "ATTACK" and s["can_clash"] and s["coins"]:
                v = signed(s)
                pool += [(s["base_power"] + 0.5 * sum(v), s["base_power"], v, s.get("offense_correction") or 0)] * s["deck_count"]
    pool.sort()
    return [pool[int((k + 0.5) * len(pool) / size)][1:] for k in range(size)]


def zscores(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None]
    if not vals:
        return {}
    mu = sum(vals) / len(vals)
    sd = math.sqrt(sum((x - mu) ** 2 for x in vals) / len(vals)) or 1.0
    return {r["id"]: ((r[key] - mu) / sd if r.get(key) is not None else 0.0) for r in rows}


def apply_presets(rows, presets):
    keys = {k for p in presets.values() for k in p["weights"]}
    z = {k: zscores(rows, k) for k in keys}
    for name, p in presets.items():
        # bonus 기준(E.G.O 서포트)은 평균보다 높은 몫만 더하는 가산점: z 를 0 아래로 내리지 않고 나누는 합에도 넣지 않는다.
        # 서포트가 없는 딜 E.G.O 는 그대로, 서포트가 뚜렷한 E.G.O 만 오른다 (2026-12-04)
        bonus = set(p.get("bonus", []))
        tot = sum(w for k, w in p["weights"].items() if k not in bonus)
        if not tot:
            bonus, tot = set(), sum(p["weights"].values())
        zz = lambda k, i: max(0.0, z[k].get(i, 0.0)) if k in bonus else z[k].get(i, 0.0)
        # add: 표준 점수로 바꾸지 않고 그대로 더하는 몫 (E.G.O 필요 자원 감점 cost_pen, 2026-12-12). 탐색기 rescore 의 S.add 와 같다
        add = (p.get("add") or {}).items()
        for r in rows:
            r[f"score_{name}"] = round(sum(w * zz(k, r["id"]) for k, w in p["weights"].items()) / tot
                                       + sum(a * (r.get(k) or 0.0) for k, a in add), 4)
        for rank, r in enumerate(sorted(rows, key=lambda r: -r[f"score_{name}"]), 1):
            r[f"rank_{name}"] = rank
    return z


def write_csv(path, rows, cols=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cols = cols or list(rows[0].keys())
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})


SIM_REUSE_RATE = {}
SIM_XUSE = {}   # (인격 id, 스킬 id) -> 시뮬이 잰 전투(8턴)당 사용 횟수 (sim_xuse, 소속 아군 가정 모드별 시뮬 파일)


def main():
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    A = cfg["assumptions"]
    D = os.path.join(ROOT, "data")
    # 소속 아군 가정 모드 (pipeline/team.py, 2026-12-12 사용자 "혼자 기준이랑 쓸만한 아군 기준 따로 잡아서 점수 보는게 맞겠지 탭 나눠봐"):
    # 기본(usable)은 예전처럼 모든 파일을 쓰고, --team solo 는 그 모드의 시뮬(sim_solo.json)으로 인격 점수만 다시 매겨 viewer/metrics_solo.json 에만 쓴다
    SFX = TM.suffix()
    SIM_FILE = os.path.join(D, f"sim{SFX}.json")
    print(f"[score] 소속 아군 가정: {TM.mode()}")
    if os.path.exists(SIM_FILE):   # 첫 score 는 앞 실행의 sim.json, sim 뒤 두 번째 score 는 새 값을 쓴다
        for o in json.load(open(SIM_FILE, encoding="utf-8")):
            SIM_REUSE_RATE.update(o.get("sim_reuse_rate") or {})
            for k_, v_ in (o.get("sim_xuse") or {}).items():   # 강화·추가 스킬의 시뮬 사용 횟수 (전투당, 이 모드)
                if k_.isdigit():
                    SIM_XUSE[(o["id"], int(k_))] = v_["per_battle"]
    identities = json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))
    raw_by_id = {i["id"]: i for i in identities}     # 짝 인격을 합치기 전 원본 (덱 시너지의 죄악 확률은 수감자 자리마다 따로 본다)
    FEEDBACK = "--feedback" in sys.argv               # 두 번째 덱 계산: 앞 실행이 시너지로 고른 편성(deck_picks.json)으로 결속·소속 가중을 다시 계산
    egos = json.load(open(os.path.join(D, "egos.json"), encoding="utf-8"))
    panel = build_panel(identities, A["clash_panel_size"])
    wts = cfg["deck_weights"]
    # 거울 던전 스킬 교체 (sim.py 가 고른 교체 1회, data/md_swap.json): 거울 던전 기준의 회전 값(md_*)은 교체한 장수로 (2026-12-07)
    mdp = os.path.join(D, "md_swap.json")
    MDSW = json.load(open(mdp, encoding="utf-8")) if os.path.exists(mdp) else {}

    skill_rows, id_rows, passive_rows = [], [], []
    for i in identities:
        owner = {"owner_type": "인격", "owner_id": i["id"], "sinner": i["sinner_kr"], "owner": i["title_kr"]}
        mets = []
        crit_i = A.get("crit_rate_poise", 0.4) if "호흡" in i["keywords_kr"] else A.get("crit_rate_other", 0.15)   # 크리티컬 적중 시 재사용용
        for s in i["skills"] + i["extra_skills"] + i["defense_skills"]:
            m = skill_metrics({**s, "buffs": keyword_buffs(s)}, A, panel, crit_i)
            s["metrics"] = m
            mets.append((s, m))
            skill_rows.append(skill_row(owner, s, m))
        deck = [(s, m) for s, m in mets if s.get("deck_count", 0) > 0]
        wsum = sum(wts[:len(deck)]) or 1

        def rot(key):
            vals = [(m[key], w) for (s, m), w in zip(deck, wts) if m[key] is not None]
            return sum(v * w for v, w in vals) / (sum(w for _, w in vals) or 1) if vals else None
        res = i["resist"]
        r = {
            "id": i["id"], "sinner": i["sinner_kr"], "sinner_en": i["sinner_en"], "title": i["title_kr"], "title_en": i["title_en"],
            "rarity": i["rarity_label"], "season": i["season"], "walpurgis": i["is_walpurgis"], "updated": i["updated_date"],
            "keywords": "/".join(i["keywords_kr"]), "associations": "/".join(i["associations_kr"]),
            "hp": math.floor(i["hp_base"] + i["hp_per_level"] * A["level"]), "def_level": A["level"] + i["def_correction"],
            "speed_min": i["speed_min"], "speed_max": i["speed_max"], "speed_avg": (i["speed_min"] + i["speed_max"]) / 2,
            "res_slash": res["SLASH"], "res_pierce": res["PENETRATE"], "res_blunt": res["HIT"],
            "resist_score": sum(1 - x for x in res.values()),
            "stagger": "/".join(str(x) for x in i["stagger_thresholds"]),
            "stagger_score": 1 - sum(i["stagger_thresholds"]) / 100,
            # 공식 수치 원본에 아직 없어 manual/static 에 위키 수치로 넣은 인격 (2026-12-10 패치 인격, 탐색기에 표시)
            **({"manual": "수치는 팬 사이트 연심 저장소의 12/10 게임 데이터를 손으로 옮김, 위키 값과 맞춰 봄 (공식 수치 원본 대기, 영문 이름 ?)"} if i.get("manual") else {}),
        }
        for n, (s, m) in enumerate(deck, 1):
            r[f"s{n}_name"] = s["name_kr"]
            r[f"s{n}_sin"] = s["sin_kr"]
            r[f"s{n}_type"] = s["atk_type_kr"]
            r[f"s{n}_power"] = f"{s['base_power']}{'+' if not s['coins'] or s['coins'][0]['op'] == 'ADD' else '-'}{s['coins'][0]['power'] if s['coins'] else 0}x{s['coin_count']}"
            r[f"s{n}_max"] = m["max_power"]
        for key in ("dmg_sp45", "dmg_sp0", "dmg_total_sp45", "exp_power_sp45", "exp_power_sp0", "clash_win_sp45", "clash_win_sp0", "max_power", "min_power", "offense_level"):
            r[f"rot_{key}"] = rot(key)
        for key in ("dmg_cond", "dmg_total_cond", "clash_win_cond", "max_power_cond", "status_dmg", "dmg_cond_pow"):
            r[f"rot_{key}"] = rot(key)
        # 코인 재사용 (pipeline/reuse.py): 덱 가중 기대 재사용 횟수, 재사용을 뺀 회전·한 방 피해 (직접 읽은 보정과 이중 계산 정리용)
        r["reuse_rot_sp45"] = round(rot("reuse_sp45") or 0, 3)
        r["reuse_rot_cond"] = round(rot("reuse_cond") or 0, 3)
        r["rot_dmg_sp45_nr"] = rot("dmg_sp45_nr")
        r["rot_dmg_cond_nr"] = rot("dmg_cond_nr")
        r["reuse_skills"] = "; ".join(f"{s['name_kr']} {m['reuse_sp45']:.2g}~{m['reuse_cond']:.2g}" for s, m in mets if m["reuse_cond"] and s["name_kr"])
        # 소속 아군이 있어야 8턴 전투 안에 나오는 추가 스킬 (mech 스크립트의 GATED {스킬 id: (소속, 필요한 아군 수)}, 2026-12-12 홍루 '폐장'):
        # 이 소속 아군 가정 모드(pipeline/team.py)의 아군 수가 모자라면 추가 피해·한 방 피해에서 뺀다
        off_ = {sid_ for sid_, (as_, need_) in getattr(MXG.get(i["id"]), "GATED", {}).items() if TM.have(i["id"], as_) < need_}
        r["team_gated"] = len(off_)
        r["extra_dmg_cond"] = max([m["dmg_total_cond"] for s, m in mets if s["slot"] == "추가" and s["id"] not in off_] or [0])
        r["burst_dmg_cond"] = max([m["dmg_total_cond"] for s, m in deck] + [r["extra_dmg_cond"]])
        r["burst_dmg_cond_nr"] = max([m["dmg_total_cond_nr"] for s, m in deck] + [max([m["dmg_total_cond_nr"] for s, m in mets if s["slot"] == "추가" and s["id"] not in off_] or [0])])
        # 반격: 맞으면 공짜로 나가는 추가 공격. 가장 강한 반격 피해 x 턴당 발동률 가정.
        # 조건부 변환 반격("'정오의 해체'로 발동됨")과 "[원호 방어] 전용 스킬" 같은 전용 반격은 뺀다 (2026-12-07 전에는 그것도 골랐다)
        # 2026-12-21 (검증 V8, 사용자 카드 "원문으로 정해진 것부터"): 이름의 한자 꼬리표('운해현현[雲解顯現]')를 떼고도 맞추고,
        # "골단 스킬 사용"·"반격 시 '…' 스킬을 사용함" 처럼 다른 스킬·코인 설명이 부르는 반격도 변환 반격으로 뺀다
        # (10212 흑수 - 묘 필두 파우스트, 10508 검계 우두머리 뫼르소, 공명 조건 반격 10306·10814·11012).
        skill_txt = [(o, t_) for o in i["defense_skills"] + i["skills"] + i["extra_skills"]
                     for t_ in [o["desc_kr"] or ""] + [d_ or "" for c_ in o.get("coins") or [] for d_ in c_.get("desc_kr") or []] if t_]
        def counter_ok(s_):
            if "전용 스킬" in (s_["desc_kr"] or ""):
                return False
            nm0 = s_["name_kr"] or ""
            if not nm0:
                return True
            for nm in {nm0, untag(nm0)}:
                e_ = re.escape(nm)
                pats = (r"[‘'’]" + e_ + r"[’'']\s*(?:으)?로\s*(?:발동|변경)",
                        r"(?<![\w가-힣])" + e_ + r"\s*스킬(?:을|를)?\s*사용",
                        r"[‘'’]" + e_ + r"[’'']\s*(?:스킬)?(?:을|를)?\s*사용")
                if any(re.search(p_, t_) for o, t_ in skill_txt if o is not s_ for p_ in pats):
                    return False
            return True
        cands_ = [(s, m) for s, m in mets if s["slot"] != "추가" and s.get("deck_count", 0) == 0 and s["def_type_kr"] == "반격" and counter_ok(s)]
        r["counter_dmg"] = A.get("counter_rate", 0.5) * max([m["dmg_total_cond"] or 0 for s, m in cands_] or [0])
        r["counter_dmg_nr"] = A.get("counter_rate", 0.5) * max([m["dmg_total_cond_nr"] or 0 for s, m in cands_] or [0])
        # 원호 방어 추가 행동 (2026-12-21 흑수 - 묘 필두 파우스트 63위 점검, 사용자 결정 카드): 아군이 일방 공격을 받을 때 [원호 방어]를 1 소모해
        # 공격을 대신 받고 쓰는 "[원호 방어] 전용 스킬". 원호 방어를 덱의 공격 스킬("[전투 시작시] [원호 방어] N 얻음")이나 반격 몫으로 세는
        # 반격으로 얻으면, 그 턴의 행동과 별개로 한 번 더 행동한다 (Prydwen: "Assist Defense lets her use two skills at once").
        # 피해 = 전용 스킬이 반격이면 그 피해, "'X'로 발동됨"으로 바뀌면 바뀐 스킬 피해 중 큰 것 (조건 충족 값, 다른 계산식 값과 같은 기준).
        # 턴당 발동률 = cover_hit_rate(그 턴에 아군이 일방 공격을 받을 확률, 가정) x 원호 방어를 가질 확률 1 - Π(1 - 출처 확률).
        # 출처 확률: 덱 스킬은 회전 비중(deck_weights), 반격은 counter_rate (반격 피해와 같은 가정), cover_from_counter 가 거짓이면 반격 출처는 뺀다.
        # 회피·방어 수비 스킬이나 패시브로만 얻는 원호 방어는 그 턴 공격을 대신하거나 조건이 따로라 세지 않는다.
        # 전에는 10212 의 원호 전용 '운해현현'을 반격으로 잘못 세서(counter_dmg 52.5) 이 몫이 우연히 들어 있었다 (2026-12-21 반격 고침으로 빠짐)
        cov_sk = [(s, m) for s, m in mets if s in i["defense_skills"] and re.search(r"\[원호 방어\]\s*전용 스킬", s["desc_kr"] or "")]
        cov_d, cov_d_nr = 0.0, 0.0
        for s_, m_ in cov_sk:
            outs = [(s_, m_)] if s_["def_type_kr"] == "반격" else []
            for nm in re.findall(r"[‘'’]([^‘'’]{2,40})[’'](?:으로|로) 발동됨", s_["desc_kr"] or ""):
                outs += [(e, me) for e, me in mets if e is not s_ and untag(e["name_kr"] or "") == nm]
            cov_d = max([cov_d] + [me["dmg_total_cond"] or 0 for e, me in outs])
            cov_d_nr = max([cov_d_nr] + [me["dmg_total_cond_nr"] or 0 for e, me in outs])
        GAIN_COVER = re.compile(r"\[전투 시작시\][^\n]*\[원호 방어\]\s*\d+\s*얻음")
        p_src = [w / wsum for (s_, m_), w in zip(deck, wts) if GAIN_COVER.search(s_["desc_kr"] or "")]
        if A.get("cover_from_counter", True):
            p_src += [A.get("counter_rate", 0.5) for s_, m_ in cands_ if GAIN_COVER.search(s_["desc_kr"] or "")]
        p_hold = 1 - math.prod(1 - p for p in p_src) if p_src else 0.0
        r["cover_rate"] = round(A.get("cover_hit_rate", 0.5) * p_hold, 3) if cov_d else 0.0
        r["cover_dmg"] = round(r["cover_rate"] * cov_d, 2)
        r["cover_dmg_nr"] = round(r["cover_rate"] * cov_d_nr, 2)
        # ── 설명문에만 있던 효과들 (가정값은 config.json assumptions) ──
        all_lines = [l for x in i["passives"] + i["skills"] + i["extra_skills"] + i["defense_skills"] for l in x["desc_kr"].split("\n")] \
            + [l for x in i["skills"] + i["extra_skills"] for c_ in x["coins"] for d_ in c_["desc_kr"] for l in d_.split("\n")]
        txt_i = "\n".join(all_lines)
        base_rot = r["rot_dmg_cond"] or 0
        # 자동 추가 공격: 저절로 나가는 추가 스킬은 턴당 발동률만큼, 기본 스킬을 대체하는 강화형은 차액만큼 회전 피해에 더한다
        # 형태 전환: 덱 스킬 설명의 "‘X’로 발동됨"을 따라가 강화형 스킬로 바꾼 회전 피해를 구하고, 유지율만큼 섞는다
        # (2026-12-21 흑수 - 묘 필두 파우스트 점검: 추가 스킬 이름 끝의 한자 꼬리표 '[雲解顯現]' 때문에 4명(10212·10516·10714·11018)이
        #  형태 전환으로 안 잡히고 '바뀌는 추가 스킬' 몫(extra_swap_rate)으로 셌다. 꼬리표를 떼고도 맞춘다)
        extras = [(s_, m_) for s_, m_ in mets if s_["slot"] in ("추가",) and s_["name_kr"] and m_["dmg_cond"]]
        form_of, form_names = {}, set()
        for s_, m_ in deck:
            cands = []
            for nm in re.findall(r"[‘'’]([^‘'’]{2,40})[’'](?:으로|로) 발동됨", s_["desc_kr"]):
                cands += [(e, me) for e, me in extras if e["name_kr"] == nm or e["name_kr"].startswith(nm + " ") or untag(e["name_kr"]) == nm]
            if cands:
                e, me = max(cands, key=lambda t: t[1]["dmg_cond"])
                form_of[id(s_)] = me
                form_names.update(c_[0]["name_kr"] for c_ in cands)
        def form_for(ws_, base_):
            """형태 전환 회전 피해와 그 몫 (덱 가중 ws_, 기준 회전 피해 base_)."""
            vals = [(min(form_of.get(id(s_), m_)["dmg_cond"], 4 * base_), w) for (s_, m_), w in zip(deck, ws_)]
            rot_form = sum(v * w for v, w in vals) / (sum(w for _, w in vals) or 1)
            return rot_form, min(A.get("form_uptime", 0.5) * max(0.0, rot_form - base_), base_)
        if form_of and base_rot:
            rot_form, fg_ = form_for(wts, base_rot)
            r["form_rot_dmg"] = round(rot_form, 2)
            r["form_gain"] = round(fg_, 2)
            pw_form = [(form_of.get(id(s_), m_)["max_power_cond"], w) for (s_, m_), w in zip(deck, wts)]
            r["form_power_gain"] = round(A.get("form_uptime", 0.5) * max(0.0, sum(v * w for v, w in pw_form) / (sum(w for _, w in pw_form) or 1) - (r["rot_max_power_cond"] or 0)), 2)
        else:
            r["form_rot_dmg"], r["form_gain"], r["form_power_gain"] = None, 0.0, 0.0
        # 전투당 1회로만 나가는 추가 스킬 (2026-12-12 사용자 "거미집 약지 아비가 체감성능은 그리 쎄진 않을텐데", "1번은 너무 잘못된 계산이야 이건 재계산이 필요해"):
        # 전에는 이런 스킬도 매 턴 발동률(extra_auto_rate 0.3, 강화형 extra_swap_rate 0.15)로 회전 피해에 더해, 홍루 '폐장'(조망이 다 떨어지면 전투당 1회)이
        # 턴마다 15% 나가는 것처럼 셌다 (추가 피해 1위). 그 스킬을 부르는 줄이 모두 '전투당 1회'면 ('- '로 시작하는 줄은 바로 윗줄의 조건까지 본다)
        # 한 전투(once_battle_turns 턴, 시뮬 전투 길이와 같은 8)에 한 번 나간다고 보고 턴당 몫 = 피해(강화형은 회전 피해와의 차이) / 턴 수.
        ONCE = re.compile(r"전투당 1회|스테이지당 1회")

        def once_only(n_):
            hits, parent = [], ""
            for l_ in all_lines:
                sub = l_.lstrip().startswith("-")
                if not sub:
                    parent = l_
                if re.search(n_ + r"[’'」]?\s*(을|를|으로|로)? ?(사용|발동|변경|적용)|" + n_ + r"[’'」]?(으로|로) .{0,20}일방 ?공격", l_):
                    hits.append(bool(ONCE.search(l_) or (sub and ONCE.search(parent))))
            return bool(hits) and all(hits)

        def extra_gain(key, base_):
            gains = []
            for s_, m_ in mets:
                if s_["slot"] != "추가" or not m_["dmg_cond"] or not s_["name_kr"] or s_["name_kr"] in form_names or s_["id"] in off_:
                    continue
                d_ = min(m_[key], 4 * base_)
                n_ = re.escape(s_["name_kr"])
                swap = re.search(n_ + r"[’'」]?\s*(으로|로) ?(발동|변경|적용)", txt_i)
                used = re.search(n_ + r"[’'」]?\s*(을|를)? ?(사용|발동)|" + n_ + r"[’'」]?(으로|로) .{0,20}일방 ?공격", txt_i)
                auto = used and not swap
                if once_only(n_):
                    rate_ = 1 / A.get("once_battle_turns", 8)
                else:
                    rate_ = A.get("extra_auto_rate", 0.3) if auto else A.get("extra_swap_rate", 0.15)
                # 시뮬이 그 스킬을 실제로 쓴 횟수가 있으면 가정 대신 그 빈도 (2026-12-12 사용자 "혼자 기준으로 측정할때는 좀 더 세심한 관찰이
                # 필요하겠어 강화된 스킬 또는 추가스킬을 몇턴 주기로 사용하는지 집중적으로 봐바"): 전투당 사용 횟수 / 턴 수. 강화형 15% 가정(전투당 1.2회)이
                # 시뮬에서는 대개 전투당 0.3~0.9회, 5~7턴째 처음 나왔다. 시뮬이 못 돌리는 스킬(스크립트가 피해를 점수 몫으로 남긴 것 등)은 가정 그대로
                meas_ = SIM_XUSE.get((i["id"], s_["id"]))
                if meas_ is not None:
                    rate_ = meas_ / A.get("once_battle_turns", 8)
                gains.append(rate_ * (d_ if auto else max(0.0, d_ - base_)))
                if key == "dmg_cond":   # 점수가 쓴 사용 빈도 (sim_xuse 와 견주기용, 2026-12-12)
                    x_items.append([s_["id"], s_["name_kr"], ("once_" if once_only(n_) else "") + ("auto" if auto else "swap") + ("_sim" if meas_ is not None else ""),
                                    round(rate_ * A.get("once_battle_turns", 8), 2), round(d_, 1), round(gains[-1], 2)])
            return round(min(sum(sorted(gains, reverse=True)[:2]), 0.6 * base_), 2)
        x_items = []
        r["extra_rot_dmg"] = extra_gain("dmg_cond", base_rot)
        r["extra_items"] = x_items   # [스킬 id, 이름, 종류, 가정한 전투당 사용 횟수, 조건 충족 피해, 턴당 더한 몫]
        r["extra_rot_dmg_nr"] = extra_gain("dmg_cond_nr", r["rot_dmg_cond_nr"] or 0)   # 코인 재사용을 뺀 값
        # 파괴 불가 코인: 합에서 져도 남는 코인 비율 (덱 가중)
        def ub(s_):
            if not s_["coins"]:
                return 0.0
            n_ = sum(1 for c_ in s_["coins"] if c_.get("unbreakable"))
            if "모든 코인이 [파괴 불가 코인]" in s_["desc_kr"]:
                n_ = len(s_["coins"])
            elif "코인이 [파괴 불가 코인]" in s_["desc_kr"] or "[파괴 불가 코인]으로 변경" in s_["desc_kr"]:
                n_ = max(n_, 1)
            return n_ / len(s_["coins"])
        r["unbreak_share"] = round(sum(ub(s_) * w for (s_, m_), w in zip(deck, wts)) / wsum, 3)
        # 광역: 여러 적을 때릴 때의 총 피해 / 단일 피해
        r["aoe_ratio"] = round((r["rot_dmg_total_cond"] or 0) / base_rot, 3) if base_rot else 1.0
        # 치명타: 호흡 인격은 발동률을 높게 가정. 기본 치명타 피해 +20% 에 설명문의 치명타 피해량 증가를 더한다
        cb = 0.0

        def crit_v(l):
            m2 = re.search(r"최대 (\d+(?:\.\d+)?)%", l) or re.search(r"크리티컬 피해량 \+(\d+(?:\.\d+)?)%", l)
            return float(m2.group(1)) if m2 else 10.0
        # 패시브 줄은 회전 전체에, 스킬 줄은 그 스킬의 회전 비중만큼 (2026-12-07 전에는 추가·수비 스킬 줄까지 회전 전체에 곱했다)
        for l in [l for x in i["passives"] for l in x["desc_kr"].split("\n")]:
            if "크리티컬 피해량" in l and "+" in l and "받는" not in l:
                cb += crit_v(l)
        for (s_, m_), w_ in zip(deck, wts):
            ls_ = s_["desc_kr"].split("\n") + [l for c_ in s_["coins"] for d_ in c_["desc_kr"] for l in d_.split("\n")]
            cb += sum(crit_v(l) for l in ls_ if "크리티컬 피해량" in l and "+" in l and "받는" not in l) * w_ / wsum
        has_crit = "크리티컬" in txt_i
        poise = "호흡" in i["keywords_kr"]
        rate = A.get("crit_rate_poise", 0.5) if poise else (A.get("crit_rate_other", 0.15) if has_crit else 0.0)
        r["crit_bonus"] = min(cb, 50.0)
        r["crit_factor"] = round(1 + rate * (0.2 + r["crit_bonus"] / 100), 3)
        r["rot_dmg_full"] = (r["rot_dmg_cond"] or 0) + (r["rot_status_dmg"] or 0) + r["counter_dmg"] + r["cover_dmg"] + r["extra_rot_dmg"] + r["form_gain"]
        r["cond_gain"] = (r["rot_dmg_cond"] or 0) / (r["rot_dmg_sp45"] or 1) - 1
        r["burst_dmg_sp45"] = max([m["dmg_total_sp45"] for s, m in deck] or [0])
        r["extra_skill_count"] = len(i["extra_skills"])
        r["extra_max_power"] = max([m["max_power"] for s, m in mets if s["slot"] == "추가"] or [0])
        r["def_skill_type"] = "/".join(s["def_type_kr"] for s in i["defense_skills"])
        tot = 0.0
        for k, kr in MAIN_STATUS.items():
            v = sum(m["status"].get(k, 0) * w for (s, m), w in zip(deck, wts)) / wsum
            r[f"st_{kr}"] = v
            tot += v
        r["status_total"] = tot
        # 거울 던전 스킬 교체 (data/md_swap.json, sim.py 가 고른 교체 1회): 거울 던전 기준이 쓰는 회전 값을 교체한 장수로 다시 잰다.
        # 교체가 없으면(첫 score.py 실행, 교체가 모두 손해인 인격) 기본 장수와 같은 값.
        sw_ = MDSW.get(str(i["id"])) or {}
        wmd = list(sw_["deck"]) if sw_.get("kind") and len(sw_.get("deck") or ()) == len(deck) else list(wts[:len(deck)])
        r["md_swap"] = sw_.get("kind") or ""
        r["md_swap_gain"] = sw_.get("gain", 0.0) if sw_.get("kind") else 0.0

        def rot_md(key):
            vals = [(m[key], w) for (s, m), w in zip(deck, wmd) if m[key] is not None]
            return sum(v * w for v, w in vals) / (sum(w for _, w in vals) or 1) if vals else None
        for key in ("dmg_cond", "dmg_total_cond", "clash_win_cond", "clash_win_sp45", "status_dmg"):
            r[f"md_rot_{key}"] = rot_md(key)
        md_base = r["md_rot_dmg_cond"] or 0
        md_form = form_for(wmd, md_base)[1] if form_of and md_base else 0.0
        r["md_rot_dmg_full"] = md_base + (r["md_rot_status_dmg"] or 0) + r["counter_dmg"] + r["cover_dmg"] + extra_gain("dmg_cond", md_base) + md_form
        r["md_status_total"] = sum(m["status"].get(k, 0) * w for k in MAIN_STATUS for (s, m), w in zip(deck, wmd)) / (sum(wmd) or 1)
        for sin in SINS:
            r[f"sin_{SIN_KR[sin]}"] = sum(s["deck_count"] for s, m in deck if s["sin"] == sin)
        r["passive_cond"] = "; ".join(cond_text(p) for p in i["passives"] if p["condition"])
        r["support_cond"] = "; ".join(cond_text(p) for p in i["support_passives"] if p["condition"])
        id_rows.append(r)
        for kind, lst in (("전투", i["passives"]), ("서포트", i["support_passives"])):
            for p in lst:
                passive_rows.append({**owner, "kind": kind, "passive_id": p["id"], "name": p["name_kr"], "condition": cond_text(p), "min_uptie": p["min_uptie"], "desc": p["desc_kr"]})

    # E.G.O 서포트를 피해와 같은 단위로 (2026-12-04 사용자 "파우스트 물주머니가 S급이라고 다들 입을 모아서 얘기하던데"):
    # 서포트 1점 = 아군 1명의 스킬 1번에 [피해량 증가] 1 = 인격 회전 피해(중앙값)의 10%. 정신력·체력·보호 값은 인격 데이터와 시뮬 가정에서 잰다.
    ESC = ESUP.derive(id_rows, cfg.get("ego_support"), A.get("sim_state", {}))
    # 코인 앞면·뒷면·크리티컬로 켜지는 서포트 줄의 확률(조건 충족 시나리오 정신력), 연결 단계 (Gemini 대조 2026-12-11)
    ESC.update({"p_head": head_chance(A["sp_high"]), "crit": A.get("crit_rate_other", 0.15), "uptie": A.get("uptie", 4),
                "cond_all": A.get("ego_cond_all", True)})
    A["ego_support_unit"] = {k: ESC[k] for k in ("pt_dmg", "sp_per10", "sp_gain", "hp_per10", "shield_per10", "hp_eff", "hp_rate", "ally_dmg", "ally_hp", "ally_taken")}
    A["ego_support_unit"]["protect1"] = ESC["ally"]["보호"]
    A["ego_support_unit"].update({"p_head": round(ESC["p_head"], 3), "crit": ESC["crit"]})
    # Gemini 검토 확인 (2026-12-11): 피해량 % 버프 희석 비율, 레벨 1 값, 패시브 켜진 턴, 디버프 몫 (egosup.dyn_level_units)
    A["ego_support_unit"].update({k: ESC[k] for k in ("dyn_k", "lvl_k", "passive_mult", "passive_always", "enemy_share_now", "enemy_share_coin") if k in ESC})
    A["ego_support_unit"].update({"dmg_up1": ESC["ally"].get("피해량 증가"), "fragile1": ESC["enemy"].get("취약"),
                                  "atk_lv1": ESC["ally"].get("공격 레벨 증가"), "def_down1": ESC["enemy"].get("방어 레벨 감소")})
    ego_rows = []
    id_names = {}
    for i in identities:
        id_names.setdefault(i["sinner_kr"], set()).add(re.sub(r"\s+", " ", f'{i["title_kr"]} {i["sinner_kr"]}').strip())
    for e in egos:
        owner = {"owner_type": "E.G.O", "owner_id": e["id"], "sinner": e["sinner_kr"], "owner": e["name_kr"]}
        r = {"id": e["id"], "sinner": e["sinner_kr"], "sinner_en": e["sinner_en"], "name": e["name_kr"], "name_en": e["name_en"],
             "grade": e["grade"], "season": e["season"], "walpurgis": e["is_walpurgis"], "updated": e["updated_date"],
             "cost": " ".join(f"{k}{v}" for k, v in e["cost_kr"].items()), "cost_total": e["cost_total"],
             **({"manual": "수치는 팬 사이트 연심 저장소의 12/10 게임 데이터를 손으로 옮김, 위키 값과 맞춰 봄 (공식 수치 원본 대기, 영문 이름 ?)"} if e.get("manual") else {})}
        # 재사용 E.G.O (사용자 지시 2026-12-02 "재사용 에고 추가할것"): 처음 쓰면 각성 스킬, 다시 쓰면 awakening_next 스킬.
        # 한 전투 ego_reuse_uses 번 쓴다고 보고 (첫 번 + 재사용 n−1 번) 한 번 평균으로 매긴다. 비용도 한 번 평균
        # (첫 사용 비용 감소, '이 스킬은 E.G.O 자원을 소모하지 않음' 반영).
        nxt = [x for x in (e.get("awakening_next") or []) if x]
        for x in nxt:
            x["metrics"] = ego_skill_metrics(x, A, panel, id_names.get(e["sinner_kr"], ()))
            skill_rows.append(skill_row(owner, x, x["metrics"]))
        RN = max(1, A.get("ego_reuse_uses", 2))
        # 비용은 한 전투 RN 번 쓰는 한 번 평균. 첫 사용 감소('전투에서 처음 사용 시 …')는 재사용 E.G.O 가 아니어도 넣는다 (2026-12-11).
        # 정신력은 첫 사용 감소와 사용 뒤 'N턴 동안 턴 종료 시 정신력 M 감소'(N x M)를 더한 한 번 평균 (sp_cost_inv 에 씀).
        ws = [1.0, RN - 1.0]
        a0 = e["awakening"]
        if a0:
            fc, fsp = first_use(a0, e["cost_kr"])
            later = nxt[0] if nxt else a0
            cus = [fc, {} if nxt and "E.G.O 자원을 소모하지 않" in nxt[0]["desc_kr"] else dict(e["cost_kr"])]
            e["cost_use"] = {k: sum(c.get(k, 0) * wi for c, wi in zip(cus, ws)) / sum(ws) for k in e["cost_kr"]}
            sps = [max(0, (a0["sp_cost"] or 0) - fsp) + sum(int(x_) * int(y_) for x_, y_ in EGO_SP_DRAIN.findall(a0["desc_kr"] or "")),
                   (later["sp_cost"] or 0) + sum(int(x_) * int(y_) for x_, y_ in EGO_SP_DRAIN.findall(later["desc_kr"] or ""))]
            r["awk_sp_cost_use"] = round(sum(v_ * wi for v_, wi in zip(sps, ws)) / sum(ws), 2)
            if nxt:
                r["reuse"] = nxt[0]["name_kr"]
        else:
            e["cost_use"] = dict(e["cost_kr"])
        r["cost_use_total"] = round(sum(e["cost_use"].values()), 2)
        for tag, s in (("awk", e["awakening"]), ("cor", e["corrosion"])):
            if not s:
                continue
            m = ego_skill_metrics(s, A, panel, id_names.get(e["sinner_kr"], ()))
            s["metrics"] = m
            skill_rows.append(skill_row(owner, s, m))
            if tag == "awk" and nxt:
                m = blend_metrics([m, nxt[0]["metrics"]], [1.0, RN - 1.0])
                e["awk_blend"] = m
            r.update({f"{tag}_name": s["name_kr"], f"{tag}_sin": s["sin_kr"], f"{tag}_type": s["atk_type_kr"],
                      f"{tag}_sp_cost": s["sp_cost"], f"{tag}_atk_weight": s["atk_weight"], f"{tag}_coins": s["coin_count"],
                      f"{tag}_max_power": m["max_power"], f"{tag}_exp_power_sp45": m["exp_power_sp45"],
                      f"{tag}_dmg_sp45": m["dmg_sp45"], f"{tag}_dmg_total_sp45": m["dmg_total_sp45"],
                      f"{tag}_dmg_total_cond": m["dmg_total_cond"], f"{tag}_clash_win_cond": m["clash_win_cond"],
                      f"{tag}_max_power_cond": m["max_power_cond"], f"{tag}_status_dmg": m["status_dmg"],
                      f"{tag}_clash_win_sp45": m["clash_win_sp45"], f"{tag}_clash_win_sp0": m["clash_win_sp0"],
                      f"{tag}_reuse_sp45": m["reuse_sp45"], f"{tag}_reuse_cond": m["reuse_cond"],
                      f"{tag}_atk_weight_cond": round(m["atk_weight_cond"], 2), f"{tag}_low_tg_dmg": round(m["low_tg_dmg"], 3),
                      f"{tag}_tg_branch": m.get("tg_branch", "")})
        a = e["awakening"]
        r["sin"] = a["sin_kr"] if a else ""
        r["keywords"] = "/".join(sorted(set(a["keywords_kr"]) | {k for x in nxt for k in x["keywords_kr"]}, key=lambda k: (k not in a["keywords_kr"], k))[:8]) if a else ""
        r["status_total"] = sum(e.get("awk_blend", a["metrics"])["status"].values()) if a else 0
        r["cost_efficiency"] = r.get("awk_dmg_total_cond", 0) / max(1, r["cost_use_total"])
        # 필요 자원 감점 (2026-12-12 사용자 "에고같은경우에는 필요자원이 많을수록 점점 점수를 깎는식으로 해봐"): 자원이 늘수록 깎는 폭이 커진다.
        # 종합·기본 수치·거울 던전 점수에 그대로 더한다 (config ego_presets 의 add, assumptions.ego_cost_penalty)
        cp_ = A.get("ego_cost_penalty") or {}
        r["cost_pen"] = -round(cp_.get("k", 0.0) * max(0.0, r["cost_use_total"] - cp_.get("free", 4)) ** cp_.get("power", 2), 4)
        r["sp_cost_inv"] = -(r.get("awk_sp_cost_use", r.get("awk_sp_cost")) or 0)
        # 서포트 효과 (2026-12-04 사용자 "딜적인 부분뿐만 아니라 서포트부분도 고려해야할거같애, 특이 에고쪽"):
        # 아군 회복·보호막·버프와 적 디버프를 서포트 점수로 (pipeline/egosup.py). 계산식에는 log(1 + 점수)
        sup_, why_ = ESUP.ego_support(e, ESC, (1.0, RN - 1.0), id_names.get(e["sinner_kr"], ()))
        shp_ = (e.get("awk_blend") or (a or {}).get("metrics") or {}).get("self_hp_dmg", 0)
        if shp_:   # 재사용 자기 체력 피해: 체력 1 = 피해 hp_rate (자기 체력 % 소모 줄과 같은 값)
            v_ = round(shp_ * ESC.get("hp_rate", 1.0) / ESC["pt_dmg"], 2)
            sup_ = round(sup_ - v_, 2)
            why_ = why_ + [(f"재사용 자기 체력 피해 {shp_:.0f}", -v_, "")]
        r["support_pts"] = sup_
        r["ego_support"] = round(math.log1p(max(0.0, sup_)), 4)
        # 종합·거울 던전은 피해 + 서포트 환산 피해(총 효과)와 자원당 효과로 본다
        r["support_dmg"] = round(sup_ * ESC["pt_dmg"], 2)
        r["awk_value_cond"] = round((r.get("awk_dmg_total_cond") or 0) + r["support_dmg"], 2)
        r["value_efficiency"] = r["awk_value_cond"] / max(1, r["cost_use_total"])
        r["support_lines"] = [[t_, v_] for t_, v_, _ in sorted(why_, key=lambda x: -abs(x[1]))[:8]]
        for sin in SINS:
            r[f"res_{SIN_KR[sin]}"] = e["resist"].get(sin, 1)
        ego_rows.append(r)
        for p in e["passives"]:
            passive_rows.append({**owner, "kind": "E.G.O", "passive_id": p["id"], "name": p["name_kr"], "condition": cond_text(p), "min_uptie": p["min_uptie"], "desc": p["desc_kr"]})

    # 짝 인격: 하나를 편성하면 다른 수감자의 인격이 자동으로 함께 편성되는 경우(쐐기 사무소 해결사 돈키호테·싱클레어).
    # 한 인격으로 합친다. 수치는 두 인격의 평균(자리당 값), 편성에서는 두 자리를 차지한다.
    import copy as _copy
    import re as _re0
    ident_all = identities
    byrow = {r["id"]: r for r in id_rows}
    pairs, seen_pair = [], set()
    for i in identities:
        for p in i["passives"]:
            m = _re0.search(r"편성하면, 자동으로 (\S+?)의 인격이 (.+?)로 편성됨", p["desc_kr"])
            if not m:
                continue
            mate = next((o for o in identities if o["sinner_kr"] == m.group(1) and o["id"] != i["id"] and (o["title_kr"] + " " + o["sinner_kr"]) == m.group(2).strip()), None)
            if mate and i["id"] not in seen_pair and mate["id"] not in seen_pair:
                seen_pair |= {i["id"], mate["id"]}
                pairs.append((i, mate))
    for a, b in pairs:
        ra, rb = byrow[a["id"]], byrow[b["id"]]
        merged = dict(ra)
        for k, v in ra.items():
            w = rb.get(k)
            if k != "id" and isinstance(v, (int, float)) and not isinstance(v, bool) and isinstance(w, (int, float)) and not isinstance(w, bool):
                merged[k] = (v + w) / 2
        merged.update({"sinner": f"{ra['sinner']}·{rb['sinner']}", "sinner_en": f"{ra['sinner_en']} & {rb['sinner_en']}", "slots": 2, "pair_ids": f"{a['id']}/{b['id']}"})
        merged["md_swap"] = " / ".join(x for x in (ra.get("md_swap"), rb.get("md_swap")) if x)
        id_rows[id_rows.index(ra)] = merged
        id_rows.remove(rb)
        mi = _copy.deepcopy(a)
        mi["sinner_kr"] = merged["sinner"]
        for key in ("skills", "extra_skills", "defense_skills", "passives", "support_passives"):
            out = []
            for src in (a, b):
                for x in _copy.deepcopy(src[key]):
                    x["name_kr"] = f"[{src['sinner_kr']}] {x.get('name_kr') or ''}".strip()
                    out.append(x)
            mi[key] = out
        identities = [mi if x["id"] == a["id"] else x for x in identities if x["id"] != b["id"]]
    slots_of = {r["id"]: r.get("slots", 1) for r in id_rows}
    sinners_of = lambda r: set(r["sinner"].split("·"))

    apply_presets(id_rows, cfg["presets"])
    apply_presets(ego_rows, cfg["ego_presets"])
    # 수감자별 / 등급별 순위 (종합 기준)
    for rows, groups in ((id_rows, ("sinner", "rarity")), (ego_rows, ("sinner", "grade"))):
        for g in groups:
            seen = {}
            for r in sorted(rows, key=lambda r: -r["score_overall"]):
                seen[r[g]] = seen.get(r[g], 0) + 1
                r[f"rank_in_{g}"] = seen[r[g]]

    def tier_of(pos, n):
        q = pos / max(1, n)
        return "S" if q < 0.10 else "A" if q < 0.30 else "B" if q < 0.60 else "C" if q < 0.85 else "D"
    for rows, ps in ((id_rows, cfg["presets"]), (ego_rows, cfg["ego_presets"])):
        for name in ps:
            for r in rows:
                r[f"tier_{name}"] = tier_of(r[f"rank_{name}"] - 1, len(rows))
    # 키워드 덱: 수감자당 1명씩 종합 점수 상위 7명을 추천 편성으로 잡고, 그 평균으로 덱끼리 비교
    decks = []
    text_of = {}
    for i in identities:
        text_of[i["id"]] = " ".join([p["desc_kr"] for p in i["passives"] + i["support_passives"]] + [s["desc_kr"] for s in i["skills"] + i["extra_skills"]]
                                    + [d for s in i["skills"] + i["extra_skills"] for c in s["coins"] for d in c["desc_kr"]])

    # 덱 = 핵심 인격(조건을 만족) + 빈 자리를 채우는 보조 인격. 수감자당 1명씩 7명.
    # 팀 점수 = 7명 점수 평균 + 결속도 x 가중치. 결속도 = 팀 안에서 서로의 소속이나 전용 효과를 실제로 참조하는 인격의 비율.
    import re as _re
    DC = cfg.get("deck", {})
    SYN = DC.get("synergy", {})
    W_COH, MIN_SINNERS, MIN_CORE = DC.get("cohesion_weight", 0.5), cfg.get("deck_min_sinners", 5), DC.get("min_core_sinners", 4)
    assoc_of = {r["id"]: [a for a in r["associations"].split("/") if a and "<" not in a] for r in id_rows}
    for v in assoc_of.values():          # "흑수 - 묘" 같은 하위 이름을 흑수로 묶는다. 설명문은 "흑수"로 서로를 지목한다.
        if any(x.startswith("흑수 - ") for x in v) and "흑수" not in v:
            v.append("흑수")
    terms = {i: set(_re.findall(r"\[([^\]]+)\]", t)) for i, t in text_of.items()}
    tcount = Counter(t for ts in terms.values() for t in ts)
    excl = {i: {t for t in ts if 3 <= tcount[t] <= 10} for i, ts in terms.items()}   # 3~10명만 쓰는 전용 효과

    title_of = {i["id"]: i["title_kr"] for i in identities}

    def linked(team):
        """효과로 서로 이어진 인격. 주는 쪽(소속·팀원을 지목)과 받는 쪽(지목당한 소속의 팀원, 지목당한 인격)을 모두 센다."""
        ac = Counter(a for i in team for a in assoc_of[i])
        xc = Counter(t for i in team for t in excl[i])
        out = set()
        for i in team:
            for a in ac:
                recv = [j for j in team if j != i and a in assoc_of[j]]
                if a in text_of[i] and len(recv) >= 2:
                    out.add(i)
                    out.update(recv)
            for j in team:
                if j != i and len(title_of[j]) >= 5 and title_of[j].replace(" ", "") in text_of[i].replace(" ", ""):
                    out.update((i, j))
            if any(xc[t] >= 3 for t in excl[i]):
                out.add(i)
        return [i for i in team if i in out]

    def make_deck(dtype, label, scored, extra=None, fill=()):
        """scored: 핵심 [(점수, 행)] 내림차순. fill: 보조 후보 [(점수, 행)]. 수감자당 1명씩 7명."""
        team, used, ncore = [], set(), 0
        for pool in (scored, fill):
            for sc, r in pool:
                if not (sinners_of(r) & used) and len(used) + slots_of[r["id"]] <= 7:
                    used.update(sinners_of(r))
                    team.append((sc, r["id"]))
            if pool is scored:
                ncore = len(team)
        ids = [i for _, i in team]
        link = linked(ids)
        base = sum(sc * slots_of[i] for sc, i in team) / 7
        coh = sum(slots_of[i] for i in link) / 7
        d = {"type": dtype, "key": label, "team_score": round(base + W_COH * coh, 3), "base_score": round(base, 3), "cohesion": round(coh, 2),
             "team": ids, "team_core": ncore, "linked": link,
             "_core": [r["id"] for _, r in scored], "_fill": [r["id"] for _, r in fill][:SYN.get("fill_pool", 60)],
             "team_size": len(used), "size": len(scored), "sinners": len({x for _, r in scored for x in sinners_of(r)}),
             "members": [{"id": r["id"], "score": round(sc, 3), "tier": tier_of(n, len(scored))} for n, (sc, r) in enumerate(scored)]}
        d.update(extra or {})
        decks.append(d)

    kws = list(MAIN_STATUS.values())
    has = lambda r, kr: kr in r["keywords"].split("/")
    zst = {kr: zscores(id_rows, f"st_{kr}") for kr in kws}
    clip = lambda x: max(-1.0, min(2.0, x))
    nsin = lambda sub: len({x for r in sub for x in sinners_of(r)})
    desc = lambda pairs: sorted(pairs, key=lambda t: -t[0])
    med = lambda v: sorted(v)[len(v) // 2]
    for kr in kws:
        tagged = [r for r in id_rows if has(r, kr)]
        cut = med([r[f"st_{kr}"] for r in tagged])      # 태그만 있는 인격은 빼고 부여량 중앙값 이상만 주력으로 인정
        sub = [r for r in tagged if r[f"st_{kr}"] >= cut]
        if nsin(sub) >= MIN_SINNERS:
            make_deck("keyword", kr, desc((r["score_overall"] + 0.1 * clip(zst[kr][r["id"]]), r) for r in sub), {"keys": [kr]})
    for x in range(len(kws)):
        for y in range(x + 1, len(kws)):
            ka, kb = kws[x], kws[y]
            sub = [r for r in id_rows if has(r, ka) and has(r, kb)]
            if nsin(sub) >= MIN_SINNERS:
                scored = desc((r["score_overall"] + 0.05 * (clip(zst[ka][r["id"]]) + clip(zst[kb][r["id"]])), r) for r in sub)
                fill = desc((r["score_overall"], r) for r in id_rows if has(r, ka) != has(r, kb))
                make_deck("hybrid", f"{ka} + {kb}", scored, {"keys": [ka, kb]}, fill)
    byid_pre = {r["id"]: r for r in id_rows}
    assoc = {}
    for r in id_rows:
        for a in assoc_of[r["id"]]:
            assoc.setdefault(a, []).append(r)
    for a, sub in assoc.items():
        if nsin(sub) < MIN_CORE:
            continue
        # 상위 묶음(예: 시지프 = 르누아르 + 르루주)은 구성원 대부분이 더 좁은 소속 덱에 들어가면 따로 세우지 않는다.
        narrow = [r for r in sub if any(x != a and len(assoc[x]) < len(sub) and nsin(assoc[x]) >= MIN_CORE for x in assoc_of[r["id"]])]
        if len(narrow) >= 0.8 * len(sub) and nsin(sub) <= 7:
            continue
        kc = Counter(k for r in sub for k in r["keywords"].split("/") if k in kws)
        dom = [k for k, c in kc.items() if c >= len(sub) / 2]          # 핵심 인격 절반 이상이 쓰는 키워드
        ac = Counter(x for r in sub for x in assoc_of[r["id"]] if x != a)
        kin = {x for x, c in ac.items() if c >= 2}                       # 핵심 인격 둘 이상이 겸하는 다른 소속
        # 보조는 덱의 주력 키워드를 가진 인격이 먼저(점수 + 맞는 키워드 하나당 0.3 순), 겸하는 소속만 맞는 인격은 그 다음.
        nk = lambda r: sum(has(r, k) for k in dom)
        cand = [r for r in id_rows if nk(r) or kin & set(assoc_of[r["id"]])]
        fill = [(r["score_overall"], r) for r in sorted(cand, key=lambda r: (nk(r) == 0, -(r["score_overall"] + 0.3 * nk(r))))]
        syn = sorted(r["id"] for r in sub if a in text_of.get(r["id"], ""))
        make_deck("assoc", a, desc((r["score_overall"], r) for r in sub), {"keys": dom, "synergy": len(syn), "core": syn}, fill)
    decks.sort(key=lambda d: -d["team_score"])
    cands = _copy.deepcopy(decks)        # 겹침 합치기 전 덱 후보 전부: 끝에서 시너지로 편성을 다시 고를 때 쓴다
    # ── 혼합 덱: 작은 소속 2~3개를 묶어 7자리를 채운다 (예: 쐐기 사무소 + 새벽 사무소 + 엄지) ──
    from itertools import combinations as _comb
    MX = cfg.get("deck", {})
    grp = {}
    for a, sub in assoc.items():
        if nsin(sub) < 2 or len(sub) > MX.get("mixed_max_group", 12) or "<" in a or ">" in a:   # 너무 넓은 묶음(해결사 등)은 소속 조합으로 보지 않는다
            continue
        best = {}
        for r in sorted(sub, key=lambda r: -r["score_overall"]):
            best.setdefault(frozenset(sinners_of(r)), r)
        grp[a] = list(best.values())
    mixed = []
    def mixed_ok(ids, combo):
        """README '한 소속이 5자리 이상이면 그 소속 덱': 자리를 매긴 소속(cnt)이 아니라 실제 소속으로 센다 (2026-12-21 검증 V6).
        '거미집 약지 아비'처럼 두 소속인 인격은 양쪽에 다 든다. 소속마다 2자리 이상, 5자리 미만."""
        mem = [sum(slots_of[i] for i in ids if g in assoc_of[i]) for g in combo]
        return min(mem) >= 2 and max(mem) < 5
    for n_g in (2, 3):
        for combo in _comb(sorted(grp), n_g):
            gi = {g: {r["id"] for r in assoc[g]} for g in combo}
            if any(len(gi[x] & gi[y]) * 2 >= min(len(gi[x]), len(gi[y])) for x in combo for y in combo if x < y):   # 서로 절반 이상 겹치는 소속끼리는 조합으로 보지 않는다
                continue
            team, used, cnt, gpos = [], set(), Counter(), []
            def take(r, g):
                if r["id"] in [t["id"] for t in team] or (sinners_of(r) & used) or len(used) + slots_of[r["id"]] > 7:
                    return False
                used.update(sinners_of(r)); team.append(r); cnt[g] += slots_of[r["id"]]; gpos.append(g)
                return True
            for g in combo:                      # 소속마다 먼저 두 자리씩
                for r in grp[g]:
                    if cnt[g] >= 2:
                        break
                    take(r, g)
            pool = sorted(((r, g) for g in combo for r in grp[g]), key=lambda t: -t[0]["score_overall"])
            for r, g in pool:
                take(r, g)
            if len(used) < 7 or min(cnt[g] for g in combo) < 2 or max(cnt.values()) >= 5 or not mixed_ok([r["id"] for r in team], combo):
                continue
            ids = [r["id"] for r in team]
            # 결속은 같은 소속끼리만 센다: 소속별로 따로 이어진 인격을 모은다
            link = [i for i in ids if any(i in linked([j for j in ids if g in assoc_of[j]]) for g in combo)]
            base = sum(r["score_overall"] * slots_of[r["id"]] for r in team) / 7
            coh = sum(slots_of[i] for i in link) / 7
            mixed.append((base + W_COH * coh, base, coh, combo, ids, link, dict(cnt), gpos))
    mixed.sort(key=lambda t: -t[0])
    forced = [set(x) for x in MX.get("mixed_always", [])]

    def mixed_deck(sc, base, coh, combo, ids, link, cnt):
        union = desc((r["score_overall"], r) for r in {r["id"]: r for g in combo for r in assoc[g]}.values())
        kc = Counter(k for i in ids for k in byid_pre[i]["keywords"].split("/") if k in kws)
        return {"type": "mixed", "key": " + ".join(sorted(combo, key=lambda g: -cnt[g])), "team_score": round(sc, 3), "base_score": round(base, 3), "cohesion": round(coh, 2),
                "team": ids, "team_core": len(ids), "linked": link, "team_size": 7, "size": len(union), "sinners": nsin([r for _, r in union]),
                "members": [{"id": r["id"], "score": round(s_, 3), "tier": tier_of(n, len(union))} for n, (s_, r) in enumerate(union)],
                "keys": [k for k, c in kc.items() if c >= 4], "mix": cnt}

    def pick_mixed(ms, others):
        """점수 순 혼합 후보에서 상위 mixed_keep 개와 직접 요청한 조합을 고른다. 다른 덱과 5명, 이미 고른 혼합 덱과 4명 이상 겹치면 건너뛴다."""
        out, n_free = [], 0
        for sc, base, coh, combo, ids, link, cnt, *_ in ms:
            must = set(combo) in forced
            if not must and (n_free >= MX.get("mixed_keep", 8) or any(len(set(ids) & set(d["team"])) >= 5 for d in others) or any(len(set(ids) & set(p["team"])) >= 4 for p in out)):
                continue
            n_free += not must
            out.append(mixed_deck(sc, base, coh, combo, ids, link, cnt))
        return out

    def dedup(ds):
        """편성이 거의 같은 덱(7명 중 5명 이상 겹침)은 높은 쪽 하나로 합치고 이름만 남긴다."""
        kept = []
        for d in sorted(ds, key=lambda d: -d["team_score"]):
            twin = None if d["type"] == "mixed" else next((k for k in kept if k["type"] != "mixed" and len(set(k["team"]) & set(d["team"])) >= 5), None)
            if twin and d["type"] == "assoc" and twin["type"] != "assoc":
                # 같은 편성이면 소속 이름을 대표로 쓴다 (르루주 = 출혈 + 충전)
                d["aliases"] = [twin["key"]] + twin.get("aliases", [])
                kept[kept.index(twin)] = d
            elif twin:
                twin.setdefault("aliases", []).append(d["key"])
            else:
                kept.append(d)
        return sorted(kept, key=lambda d: -d["team_score"])

    def rank_decks(ds):
        for n, d in enumerate(ds):
            d["rank"], d["tier"] = n + 1, tier_of(n, len(ds))
            d["core_in_team"] = len(set(d["team"]) & set(d.get("core", [])))

    decks = dedup(decks + pick_mixed(mixed, decks))
    picks_path = os.path.join(D, "deck_picks.json")
    if FEEDBACK and os.path.exists(picks_path):
        # 앞 실행(시너지로 편성을 고른 결과)의 편성과 점수를 그대로 쓴다. 결속(best_deck)과 소속 한정 효과 가중(assoc_q)이 이 순위를 본다.
        decks = sorted(json.load(open(picks_path, encoding="utf-8")), key=lambda d: -d["team_score"])
    rank_decks(decks)
    byid = {r["id"]: r for r in id_rows}
    # 거울 던전 기준 덱 점수: 팀의 거울 던전 계산식 점수(score_mirror) 평균 + 결속도 + 기프트 지원. 인격 표의 거울 던전 점수(score_mirror_gift)와는 바탕이 다르다.
    # 기프트 지원 = 덱마다 한 판에 모을 기프트 묶음(giftval.py, 사람이 읽고 매긴 data/gift_review.jsonl)의 값을 0~1 로:
    #   0 = 어느 덱이나 쓰는 기프트만으로 찬 묶음, 1 = 가장 높은 덱. (2026-12-03 사용자 "거울던전 덱 티어 넣어봐")
    # gift_review.jsonl 이 없으면 예전 식: 0.6 x 주력 키워드 기프트 풀의 두께 + 0.4 x 전용 기프트 수(4개면 만점).
    gpath = os.path.join(D, "gifts.json")
    gifts = [g for g in json.load(open(gpath, encoding="utf-8"))["gifts"] if g["current"]] if os.path.exists(gpath) else []
    tw = lambda g: {"EX": 5}.get(g["tier"], int(g["tier"] or 0))
    depth = {k: sum(tw(g) for g in gifts if g["keyword"] == k) for k in kws}
    dmax = max(depth.values() or [0]) or 1
    W_GIFT = DC.get("gift_weight", 0.4)
    GV = GVAL.Bundler(D, DC.get("gift", {})) if os.path.exists(os.path.join(D, "gift_review.jsonl")) else None
    # 시뮬레이터로 잰 기프트 효과 (giftsim.py, 2026-12-04 사용자 "인격, 조합별로 기프트 영향을 판정해서 점수, 평균딜, 최종딜")
    gsp = os.path.join(D, "gift_sim.json")
    GSIM = json.load(open(gsp, encoding="utf-8")) if os.path.exists(gsp) else None
    KS = [None]   # 시뮬 피해(log) -> 인격 점수 기울기 K (덱 시너지 계산에서 채움)

    gift_wait = []   # (덱, 그때의 덱 속성): 묶음 고르기는 모아 두었다가 gift_flush 에서 한꺼번에 병렬로 (2026-12-11, 값은 바로 고를 때와 같다)

    def gift_fields(d):
        if GV:
            d.setdefault("gift_raw", None)      # 열쇠 자리는 바로 고를 때와 같게 (출력 JSON 바이트가 같도록)
            d.setdefault("gift_bundle", None)
            gift_wait.append((d, GV.deck_attr(d["team"], (d.get("ego") or {}).get("loadout"))))

    def gift_flush():
        """모아 둔 덱의 기프트 묶음을 고른다. gift_raw·gift_bundle 을 읽는 곳(mirror_rank) 앞에서 부른다."""
        if not gift_wait:
            return
        GV.prefetch([a for _, a in gift_wait])
        for d, a in gift_wait:
            raw, items = GV.bundle(a)
            d["gift_raw"], d["gift_bundle"] = raw, [[x["id"], x["lv"], x["drop"]] for x in items]
        gift_wait.clear()

    def mirror_rank(ds):
        """기프트 지원 점수를 매기고 거울 던전 점수·순위·티어를 매김 (_mpre = 기프트 지원 뺀 거울 던전 점수).
        기프트 지원 점수(2026-12-04 사용자 "거울던전용 덱에서 에고 기프트 계산이 낮게 나오는거같은데"): 전에는 0~1 로 맞춘 값 x 0.4 라
        덱 순위를 평균 1.6칸밖에 못 움직였다. 이제 출전 점수(거울)와 같은 단위로: (묶음 값 − 범용만 묶음) / 덱 사이 묶음 값 표준편차
        x 덱 사이 출전 점수(거울) 표준편차 x gift_weight. gift_weight 1 = 기프트 묶음 차이가 출전 인격 차이만큼 덱을 가른다는 가정."""
        gift_flush()
        if GV:
            raws = [d["gift_raw"] for d in ds]
            hi = max(raws + [GV.floor + 1e-6])
            mu = sum(raws) / len(raws)
            sd_g = math.sqrt(sum((x - mu) ** 2 for x in raws) / len(raws)) or 1.0
            mb = [d["mirror_base"] for d in ds]
            sd_b = math.sqrt(sum((x - sum(mb) / len(mb)) ** 2 for x in mb) / len(mb)) or 1.0
            A["gift_unit"] = {"sd_gift_raw": round(sd_g, 3), "sd_mirror_base": round(sd_b, 3), "floor": GV.floor, "weight": W_GIFT}
            for d in ds:
                d["gift_score"] = round(max(0.0, (d["gift_raw"] - GV.floor) / (hi - GV.floor)), 3)
                d["gift_pts"] = round(W_GIFT * max(0.0, d["gift_raw"] - GV.floor) / sd_g * sd_b, 3)
        else:
            for d in ds:
                d["gift_pts"] = round(W_GIFT * d["gift_score"], 3)
        # 시뮬 기프트 지원 (giftsim.py): 덱 기프트 묶음을 든 출전 7명의 8턴 피해 배율 (기프트 없음 대비) 의 로그 평균을 인격 점수 단위로.
        # 묶음은 개수·등급 제한 없음 (2026-12-04 사용자 "거울던전 기준으로 했을때 기프트 점수랑 개수, 티어에 제한을 두지말아봐"): 덱 키워드(fams)와 범용·참격·관통·타격 기프트 중
        # 시뮬에 효과가 있는 것 전부 ++ (2026-12-07 사용자 결정 "스킬 교체 + 덱 키워드 묶음": 예전에는 키워드를 가리지 않아 43개 덱이 같은 266개를 들었다).
        # gift_pts = gift_weight x K x (출전 평균 ln 배율 − c0), c0 = 모든 인격이 범용 기프트만 든 경우의 ln 배율 평균.
        # 모든 덱의 편성이 시뮬 때와 같을 때만 쓴다 (편성이 바뀌는 첫 덱 계산에서는 앞의 묶음 값 점수 그대로).
        sims = [GSIM["decks"].get(d["key"]) for d in ds] if GSIM and KS[0] is not None else []
        if sims and all(g and g["team"] == d["team"] for g, d in zip(sims, ds)):
            c0 = GSIM["c0"]
            A["gift_sim_unit"] = {"k": round(KS[0], 3), "c0": c0, "c0_x": round(math.exp(c0), 2), "weight": W_GIFT, "trials": GSIM.get("trials"),
                                  "floor_n": len(GSIM.get("floor") or []), "rule": GSIM.get("rule"), "n_effect": GSIM.get("n_effect"),
                                  "n_current": GSIM.get("n_current"), "n_skip": len(GSIM.get("skip") or {})}
            for g, d in zip(sims, ds):
                d["gift_pts_review"] = d["gift_pts"]
                # 덱 기프트 지원 = 비중 x K x 출전 평균 ln(덱 묶음 배율 / 범용만 배율): 덱에 맞는 기프트(키워드·공격 유형)가 범용 기프트 위에 더하는 몫
                d["gift_pts"] = round(W_GIFT * KS[0] * (g["mean_lg"] - (g["mean_lg_floor"] if g.get("mean_lg_floor") is not None else c0)), 3)
                d["gift_sim"] = {k: g.get(k) for k in ("team_base_avg", "team_gift_avg", "team_base_last", "team_gift_last", "team_base_8", "team_gift_8", "gain",
                                                       "mean_lg", "team_floor_avg", "team_floor_8", "team_floor_last", "mean_lg_floor", "fams", "bundle",
                                                       "order", "order_gain", "aura")}
                # 출전 인원은 고른 편성 순서대로 (giftsim.best_order). 마지막 값 = 편성 번호 (짝 인격은 [번호, 번호])
                slot0 = lambda m: min(m["slot"]) if isinstance(m.get("slot"), list) else (m.get("slot") or 99)
                d["gift_sim"]["members"] = [[m["id"], m["base_avg"], m["gift_avg"], m["gain"], m.get("floor_avg"), m.get("slot")]
                                            for m in sorted(g["members"], key=slot0)]
            # 거울 던전 딜 순위: 기프트 전부 ++ 를 든 출전 7명의 8턴 피해 합 (2026-12-04 사용자 "이 덱이 얼마나 강할지 보여주는 척도")
            for n, d in enumerate(sorted(ds, key=lambda d: -d["gift_sim"]["team_gift_8"]), 1):
                d["gift_sim"]["dmg_rank"] = n
        for d in ds:
            d["mirror_score"] = round(d["_mpre"] + d["gift_pts"], 3)
        for n, d in enumerate(sorted(ds, key=lambda d: -d["mirror_score"])):
            d["mirror_rank"], d["mirror_tier"] = n + 1, tier_of(n, len(ds))

    dep_hold = [lambda i, team: 0.0]   # 소속 의존 할인 (덱 점수 계산에서 채움)

    def mirror_fields(d, gift=True):
        ac = Counter(a for i in d["team"] for a in assoc_of[i])
        ded = [g for g in gifts if any(ac[a] >= 3 for a in g["assoc"]) or set(g["identities"]) & set(d["team"])]
        kd = max([depth[k] / dmax for k in d.get("keys", [])] or [0])
        gs = 0.6 * kd + 0.4 * min(len(ded), 4) / 4
        mbase = sum((byid[i]["score_mirror"] - dep_hold[0](i, d["team"])) * slots_of[i] for i in d["team"]) / 7
        top = sorted((g for g in gifts if g["keyword"] in d.get("keys", []) and tw(g) >= 4 and g not in ded), key=lambda g: (-tw(g), g["id"]))
        d.update({"mirror_base": round(mbase, 3), "gift_score": round(gs, 2), "gift_dedicated": [g["id"] for g in ded], "gift_top": [g["id"] for g in top[:8]],
                  "_mpre": mbase + W_COH * d.get("cohesion", 0)})
        if gift:
            gift_fields(d)
    for d in decks:
        mirror_fields(d)
    mirror_rank(decks)
    # ── 종합 판단: 7개 기준 점수 (각각 표준화, 0 = 평균) ──
    #  1 피해  2 합  3 키워드 기여  4 덱 결속  5 패시브·지원  6 범용성  7 운용 난이도(쉬울수록 높음)
    idmap = {i["id"]: i for i in identities}
    Z = lambda key: zscores(id_rows, key)
    BUFF_W = ("위력", "피해량", "레벨", "보호", "회복", "신속", "증가", "얻음", "부여", "감소")
    COND_W = ("이면", "이상", "이하", "미만", "마다", "경우", "않으면", "있으면", "없으면", "대신")
    in_team = Counter(i for d in decks for i in d["team"])
    best_deck = {}
    for d in decks:
        for i in d["team"]:
            best_deck[i] = max(best_deck.get(i, 0), d["team_score"])
        for m_ in d["members"]:
            best_deck.setdefault(m_["id"], 0)
            best_deck[m_["id"]] = max(best_deck[m_["id"]], 0.6 * d["team_score"])
        for i in d.get("bench", []):   # 대기 인격 (12명 편성): 핵심 후보와 같은 비율
            best_deck[i] = max(best_deck.get(i, 0), 0.6 * d["team_score"])
    all_assoc = sorted({a for v in assoc_of.values() for a in v if len(a) >= 2})
    # 소속 한정 효과는 그 소속 덱이 강한 만큼만 값어치가 있다: 덱 순위로 0.25~1 가중 (덱이 없으면 0.25)
    assoc_q = {}
    for d in decks:
        q_ = 0.25 + 0.75 * (1 - (d["rank"] - 1) / max(1, len(decks) - 1))
        for k_ in [d["key"]] + d.get("aliases", []):
            for a in all_assoc:
                if a == k_ or (k_ == "흑수" and a.startswith("흑수")):
                    assoc_q[a] = max(assoc_q.get(a, 0), q_)
    line_q = lambda l: max([assoc_q.get(a, 0.25) for a in all_assoc if a + " 소속" in l] or [1.0])

    # sim.DEF_ONLY·sim.OTHER_HDR 와 같은 식: 수비 스킬에만 붙는 효과, 다른 인격에게 주는 효과의 머리 줄 (2026-12-07)
    DEF_ONLY_ = re.compile(r"수비\s*스킬(?:을 장착한 (?:스킬 )?슬롯|과 합|\s*합 위력|\s*코인 위력|의 (?:코인 |합 )?위력|을 사용한 적)")
    OTHER_HDR_ = re.compile(r"(\S+?)(?:이|가)\s*(?:\[(?:[^\[\]]|\[[^\[\]]*\])+\]\s*으로\s*)?(?:아래|다음)\s*효과\s*(?:를\s*)?(?:전부\s*)?(?:얻|획득)")

    def hdr_skip(h):
        """머리 줄의 아군·사망 조건이나 다른 인격 대상은 아래 '-'·'·' 줄까지 내려간다 (sim.py hskip_ 와 같다)."""
        if not h:
            return False
        m_ = OTHER_HDR_.search(h)
        return any(w in h for w in ("아군", "사망")) or (bool(m_) and m_.group(1) not in ("자신", "자신에게"))

    def psv_parse(pl):
        """전투 패시브의 자기 강화 (조건 충족 최대치): (피해량 % 합, 위력 합)."""
        pd = pw = last = 0.0
        hdr = shdr = ""
        for l in pl:
            s_ = l.lstrip()
            sub_ = s_.startswith("·")   # "- 머리 줄" 아래 "· 하위 줄" (전에는 머리 줄로 읽어 거미집의 검 아군 사망 효과 +10% 가 상시였다)
            if not (s_.startswith("-") or sub_):
                hdr, shdr = l, ""
            else:
                if not sub_:
                    shdr = l
                if re.search(r"사용하는 기본 공격 스킬에 따라\s*아래 효과", hdr):
                    continue   # 바뀐 스킬('섬궁')을 쓸 때만 붙는 슬롯별 강화 (sim.SWAP_SLOT_HDR 와 같다)
                if any(hdr_skip(h_) for h_ in ((hdr, shdr) if sub_ else (hdr,))):
                    continue
            if any(w in l for w in ("아군", "받는", "흐트러짐", "감소")) or DEF_ONLY_.search(l):
                continue
            if "피해량" in l and "+" in l and "크리티컬" not in l:   # 크리티컬 피해량은 crit_bonus 가 따로 센다
                m_ = re.search(r"최대 (\d+(?:\.\d+)?)%", l) or re.search(r"피해량이? \+(\d+(?:\.\d+)?)%", l)
                if m_:
                    v = float(m_.group(1)) * (0.5 if "체력" in l else 1)   # 체력 조건(빈사 등)은 절반만
                    pd, last = (pd - last + max(last, v), max(last, v)) if "대신" in l else (pd + v, v)
            for m_ in re.finditer(r"(코인 위력|최종 위력|합 위력|기본 위력) \+(\d+)(?:/\+?(\d+))?", l):
                pw += max(int(m_.group(2)), int(m_.group(3) or 0)) * (2.5 if m_.group(1) == "코인 위력" else 1) * (0.5 if "체력" in l else 1)
        return pd, pw

    import synergy as SY_
    FAMS = sorted({a.split(" - ")[0] for v in assoc_of.values() for a in v if len(a.split(" - ")[0]) >= 2}, key=lambda a: (-len(a), a))   # 길이가 같으면 이름 순 (실행마다 집합 순서가 달라 동률 계열이 바뀌던 것)
    fam_of = {k: {a.split(" - ")[0] for a in v} for k, v in assoc_of.items()}

    def dep_of(i):
        """소속 의존 줄: 가장 많이 요구하는 소속 계열(흑수 - 유 -> 흑수) F 를 'F 아군 / F 인격 / F 소속 / F 필두 / 아군 F' 로 찾고,
        그 줄에서 얻는 고유 자원([흑수환염] 등)을 쓰는 줄까지 한 단계 더 묶는다. (계열, 줄 집합)."""
        own = [l for p in i["passives"] for l in p["desc_kr"].split("\n") if l.strip()]
        own += [l for s_ in i["skills"] + i["extra_skills"] for l in s_["desc_kr"].split("\n") + [d_ for c in s_["coins"] for d_ in c["desc_kr"]] if l.strip()]
        cnt, hit = Counter(), {}
        for l in own:
            for f in FAMS:
                if re.search(rf"{re.escape(f)} (?:아군|인격|소속|필두)|아군 {re.escape(f)}", l):
                    cnt[f] += 1
                    hit.setdefault(f, []).append(l)
                    break
        if not cnt:
            return None, set()
        f = cnt.most_common(1)[0][0]
        dl = set(hit[f])
        # 시점 태그([사용시]·[공격 종료시]·[코인 시작 시] …)는 자원이 아니다
        res = {b for l in dl if "얻" in l for b in SY_._BRACKET_RE.findall(l)
               if not any(w in b for w in SY_._STD) and not re.search(r"(?:시|시작 전|후)\s*$", b.strip())}
        dl |= {l for l in own if any(f"[{b}]" in l for b in res)}
        return f, dl
    for r in id_rows:
        i = idmap[r["id"]]
        lines = lambda items: [l for x in items for l in x["desc_kr"].split("\n") if l.strip()]
        pl, sl = lines(i["passives"]), lines(i["support_passives"])
        kl = lines(i["skills"] + i["extra_skills"]) + [d_ for s_ in i["skills"] + i["extra_skills"] for c in s_["coins"] for d_ in c["desc_kr"]]
        txt = text_of[r["id"]]
        ally = lambda ls: sum(line_q(l) for l in ls if "아군" in l and any(w in l for w in BUFF_W))
        # 전투 패시브의 자기 강화 (조건 충족 최대치): 피해량 %와 위력
        pd, pw = psv_parse(pl)
        r["psv_dmg"] = min(pd, 50.0) / slots_of[r["id"]]
        r["psv_power"] = min(pw, 4.0) / slots_of[r["id"]]
        # 소속 의존: 설명문이 특정 소속 팀원(흑수 아군, 중지 소속 인격 ...)을 요구하는 줄과, 그 줄로 얻는 고유 자원을 쓰는 줄.
        # 팀원이 없으면 켜지지 않는 자기 강화 몫을 따로 둔다 (2026-12-02 사용자 지적 "홍원 군주 << 얘 왜자꾸 나오는거야")
        fam, dl = dep_of(i)
        pd2, pw2 = psv_parse([l for l in pl if l not in dl])
        r["dep_fam"] = fam or ""
        r["dep_dmg"] = round((min(pd, 50.0) - min(pd2, 50.0)) / slots_of[r["id"]], 2)
        r["dep_power"] = round((min(pw, 4.0) - min(pw2, 4.0)) / slots_of[r["id"]], 2)
        r["dep_lines"] = len(dl)
        # 스킬의 조건부 강화(피해량·위력 +) 줄 중 의존 줄의 비율만큼, 조건 충족으로 늘어난 회전 피해가 팀원 없이는 빠진다
        sk_boost = [l for s_ in i["skills"] + i["extra_skills"] for l in s_["desc_kr"].split("\n") + [d_ for c in s_["coins"] for d_ in c["desc_kr"]]
                    if re.search(r"피해량 \+|위력 \+", l)]
        share = sum(1 for l in sk_boost if l in dl) / len(sk_boost) if sk_boost else 0.0
        full_ = r.get("rot_dmg_full") or 0
        upl = max(0.0, min(1.0, (full_ - (r.get("rot_dmg_sp45") or 0)) / full_)) if full_ > 0 else 0.0
        r["dep_skill"] = round(share * upl, 3)
        # 아군에게 쓰는 지원 스킬([양극성])이 덱에서 차지하는 비율. 그 턴은 피해가 거의 없으니 평균 공격 스킬만큼의 값어치로 쳐서 회전 피해를 보정한다 (최대 1.5배)
        dc = sum(s_.get("deck_count", 0) for s_ in i["skills"]) or 1
        r["sup_polar"] = sum(s_.get("deck_count", 0) for s_ in i["skills"] if "[양극성]" in s_["desc_kr"]) / dc / slots_of[r["id"]]
        polar_fix = min(1.5, 1 / (1 - 0.7 * r["sup_polar"]))
        boost = (1 + r["psv_dmg"] / 100) * (1 + 0.05 * r["psv_power"]) * r["crit_factor"]
        aoe_fix = 1 + A.get("aoe_value", 0.3) * min(max(r["aoe_ratio"] - 1, 0), 2)
        for k_ in ("cond", "sp45", "sp0"):    # 합에서 져도 파괴 불가 코인은 남는다
            cw_ = r[f"rot_clash_win_{k_}"] or 0
            r[f"rot_clash_eff_{k_}"] = round(cw_ + (1 - cw_) * r["unbreak_share"] * A.get("unbreakable_value", 0.7), 4)
        r["rot_dmg_psv"] = round((r["rot_dmg_full"] or 0) * min(boost * polar_fix * aoe_fix, 2.2), 2)   # 보정이 겹쳐도 2.2배까지
        r["burst_dmg_psv"] = round((r["burst_dmg_cond"] or 0) * min(boost, 2.2), 2)
        r["rot_max_power_psv"] = (r["rot_max_power_cond"] or 0) + r["psv_power"] + (r.get("form_power_gain") or 0)
        r["sup_passive_ally"] = min(ally(pl), 8)
        r["sup_support_ally"] = min(sum(line_q(l) for l in sl if any(w in l for w in BUFF_W)), 4)
        r["sup_skill_ally"] = min(ally(kl) + sum(1 for s_ in i["skills"] for b in s_["buffs"] if b["side"] != "enemy" and b["target"] not in ("Self", "Target", "")), 6)
        r["sup_debuffs"] = len(debuff_kinds(pl + sl + kl))
        # 소속 의존 줄이 주는 아군 지원(흑수 아군에게 [호위], 아군 흑수 정신력 회복 등)은 그 소속 팀원이 없으면 받을 사람이 없다
        nb_ = sum(1 for s_ in i["skills"] for b in s_["buffs"] if b["side"] != "enemy" and b["target"] not in ("Self", "Target", ""))
        r["dep_sup_pa"] = r["sup_passive_ally"] - min(ally([l for l in pl if l not in dl]), 8)
        r["dep_sup_sk"] = r["sup_skill_ally"] - min(ally([l for l in kl if l not in dl]) + nb_, 6)
        r["coh_refs"] = min(sum(txt.count(a + " 소속") * assoc_q.get(a, 0.25) for a in all_assoc) + sum(txt.replace(" ", "").count(o["title_kr"].replace(" ", "")) for o in identities if o["id"] != r["id"] and len(o["title_kr"]) >= 5), 8)
        for k_ in ("sup_passive_ally", "sup_support_ally", "sup_skill_ally", "coh_refs", "dep_sup_pa", "dep_sup_sk"):   # 짝 인격은 두 명분 설명문을 합쳤으니 자리당 값으로
            r[k_] = r[k_] / slots_of[r["id"]]
        r["coh_best_deck"] = best_deck.get(r["id"], 0)
        r["coh_shared"] = min(len(excl.get(r["id"], ())), 4) / slots_of[r["id"]] * max([assoc_q.get(a_, 0.25) for a_ in assoc_of[r["id"]]] or [0.25])   # 3~10명만 함께 쓰는 전용 효과(공유 자원) 종류 수
        r["coh_teams"] = in_team.get(r["id"], 0)
        r["kw_main"] = max([clip(zst[k][r["id"]]) for k in kws if has(r, k)] or [-1.0])
        r["kw_use"] = min(sum(1 for l in pl + kl if any(f"[{k}]" in l for k in kws) and any(w in l for w in COND_W + ("당 ",))), 8)
        r["kw_use"] = r["kw_use"] / slots_of[r["id"]]
        own = {SIN_KR[sn]: r[f"sin_{SIN_KR[sn]}"] for sn in SINS}
        ps = [p for p in i["passives"] if p["condition"]]
        r["ver_self"] = (sum(min(1, own.get(q["sin_kr"], 0) / q["num"]) for p in ps for q in p["condition"]["req"])
                         / max(1, sum(len(p["condition"]["req"]) for p in ps))) if ps else 1.0
        r["ver_sins"] = len({s_["sin"] for s_ in i["skills"] if s_.get("deck_count", 0) > 0})
        r["ease_conds"] = sum(1 for l in pl + kl if any(w in l for w in COND_W))
        r["ease_text"] = len(txt)
        r["ease_minus"] = sum(1 for s_ in i["skills"] if s_.get("deck_count", 0) > 0 and s_["coins"] and s_["coins"][0]["op"] != "ADD")

    COMB_SD = {}

    def combine(name, parts):
        zs = {k: Z(k) for k in parts}
        for r in id_rows:
            r[name] = sum(w * zs[k].get(r["id"], 0.0) for k, w in parts.items())
        vals_ = [r[name] for r in id_rows]
        COMB_SD[name] = math.sqrt(sum((x - sum(vals_) / len(vals_)) ** 2 for x in vals_) / len(vals_)) or 1.0
        z2 = Z(name)
        for r in id_rows:
            r[name] = round(min(z2[r["id"]], 2.5), 3)   # 한 기준이 혼자 순위를 끌어올리지 못하게 상한
    for r in id_rows:
        r["burst_log"] = math.log1p(r["burst_dmg_psv"])   # 한 방 피해는 극단값이 커서 로그로 눌러 쓴다
    combine("c_damage", {"rot_dmg_psv": 0.6, "burst_log": 0.25, "rot_dmg_sp45": 0.15})
    # 코인 재사용이 피해 기준(c_damage)에 보탠 몫: 재사용을 뺀 회전·한 방·기본 피해로 같은 가중치를 다시 매긴 차이 (z 단위)
    sd_ = {}
    for k in ("rot_dmg_psv", "burst_log", "rot_dmg_sp45"):
        vals_ = [r[k] for r in id_rows if r.get(k) is not None]
        mu_ = sum(vals_) / len(vals_)
        sd_[k] = math.sqrt(sum((x - mu_) ** 2 for x in vals_) / len(vals_)) or 1.0
    for r in id_rows:
        full_ = r.get("rot_dmg_full") or 0
        cut_ = ((r.get("rot_dmg_cond") or 0) - (r.get("rot_dmg_cond_nr") or 0) + (r.get("counter_dmg") or 0) - (r.get("counter_dmg_nr") or 0)
                + (r.get("cover_dmg") or 0) - (r.get("cover_dmg_nr") or 0)
                + (r.get("extra_rot_dmg") or 0) - (r.get("extra_rot_dmg_nr") or 0))
        psv_nr = r["rot_dmg_psv"] * max(0.0, full_ - cut_) / full_ if full_ > 0 else r["rot_dmg_psv"]
        bc_ = r.get("burst_dmg_cond") or 0
        bl_nr = math.log1p(r["burst_dmg_psv"] * ((r.get("burst_dmg_cond_nr") or 0) / bc_ if bc_ else 1.0))
        d_ = (0.6 * (r["rot_dmg_psv"] - psv_nr) / sd_["rot_dmg_psv"] + 0.25 * (r["burst_log"] - bl_nr) / sd_["burst_log"]
              + 0.15 * ((r.get("rot_dmg_sp45") or 0) - (r.get("rot_dmg_sp45_nr") or 0)) / sd_["rot_dmg_sp45"])
        r["reuse_c_damage"] = round(d_ / COMB_SD["c_damage"], 3)
    combine("c_clash", {"rot_clash_eff_cond": 0.35, "rot_clash_eff_sp45": 0.2, "rot_clash_eff_sp0": 0.15, "rot_max_power_psv": 0.15, "psv_power": 0.15})
    combine("c_keyword", {"kw_main": 0.45, "status_total": 0.25, "rot_status_dmg": 0.15, "kw_use": 0.15})
    combine("c_cohesion", {"coh_best_deck": 0.45, "coh_refs": 0.2, "coh_shared": 0.2, "coh_teams": 0.15})
    combine("c_support", {"sup_passive_ally": 0.3, "sup_support_ally": 0.15, "sup_skill_ally": 0.2, "sup_debuffs": 0.15, "sup_polar": 0.2})
    # 덱 출전 점수용: 서포트 패시브는 대기일 때만 켜지므로 뺀 지원 기준 (12명 편성 설계, 대기 서포트로 따로 센다)
    combine("c_support_nos", {"sup_passive_ally": 0.3, "sup_skill_ally": 0.2, "sup_debuffs": 0.15, "sup_polar": 0.2})
    # ── 직접 읽은 보정 (manual/kit_review.jsonl, 2026-12-02 사용자 지시 "모든 인격 읽고 조정해") ──
    # 196개 인격의 패시브·스킬 원문을 사람이 읽고, 자동 계산이 못 잡는 고유 자원·조건부 강화·지원·생존 효과를 기준별 z 단위로 더한다.
    # 0.1 소폭, 0.3 뚜렷함, 0.5 큼, 0.6~1.0 인격의 핵심. 생존(surv)은 생존 점수에만 들어가고 종합 판단에는 들어가지 않는다.
    kr_path = os.path.join(ROOT, "manual", "kit_review.jsonl")
    review = {}
    if os.path.exists(kr_path):
        for line in open(kr_path, encoding="utf-8"):
            if line.strip():
                o = json.loads(line)
                review[o["id"]] = o
    ADJ = {"dmg": "c_damage", "clash": "c_clash", "kw": "c_keyword", "sup": "c_support"}
    # 코인 재사용과 이중 계산 정리: 보정 메모가 코인 재사용을 근거로 들면 ('스킬 재사용' 제외), 계산식이 이제 재사용으로 보탠 피해 몫만큼
    # 피해 보정을 줄인다. 메모의 다른 근거를 지우지 않게 피해 보정의 reuse_review_cap(가정 0.5) 배까지만.
    RCAP = A.get("reuse_review_cap", 0.5)
    for r in id_rows:
        o = review.get(r["id"])
        r["adj_reviewed"] = bool(o)
        r["adj_note"] = (o or {}).get("note", "")
        r["adj_dmg_reuse_cut"] = 0.0
        for k, c in ADJ.items():
            v = float((o or {}).get(k, 0) or 0)
            if k == "dmg" and v > 0 and r.get("reuse_c_damage", 0) > 0 and re.search(r"(?<!스킬 )재사용", r["adj_note"]):
                cut = round(min(r["reuse_c_damage"], RCAP * v), 3)
                r["adj_dmg_reuse_cut"] = cut
                v = round(v - cut, 3)
            r["adj_" + k] = v
            r[c] = round(r[c] + v, 3)
            if k == "sup":
                r["c_support_nos"] = round(r["c_support_nos"] + v, 3)
        v = float((o or {}).get("surv", 0) or 0)
        r["adj_surv"] = v
        if r.get("score_survival") is not None:
            r["score_survival"] = round(r["score_survival"] + v * 0.5, 4)   # 생존 점수는 z 평균이라 폭이 좁아 절반으로 환산
    if any(r["adj_surv"] for r in id_rows) and "rank_survival" in id_rows[0]:
        for rank, r in enumerate(sorted(id_rows, key=lambda r: -r["score_survival"]), 1):
            r["rank_survival"] = rank
            if "tier_survival" in r:
                r["tier_survival"] = tier_of(rank - 1, len(id_rows))
    fsup_ = {r["id"]: r["c_support"] for r in id_rows}   # 시뮬을 섞기 전 지원 (계산식 + 보정): 소속 아군이 없을 때 빠지는 몫 (support_loss)
    # ── 전투 시뮬레이션 섞기 (3단계, 2026-12-02 사용자 지적 "점수에 반영되지 않은 효과 ... 이건 아직도 반영이 안된거야?") ──
    # 시뮬레이터(pipeline/sim.py)는 고유 자원, 상태 즉시 발동, 한 턴 버프·디버프, 스킬 전환, 패닉처럼 계산식이 줄 수만 세던 효과를 실제로 돌린다.
    # 피해·키워드·합·지원 기준을 (계산식 + 직접 읽은 보정)과 시뮬레이션 z 값의 가중 평균으로 바꾼다. 두 추정을 섞는 것이라 같은 효과를 두 번 세지 않는다.
    # 비중 = sim_weight x (해석한 조건 비율) x (팀 공용 자원 인격은 0.5: 팀 공급량이 가정값이라).
    # sim.json 은 score.py 다음에 sim.py 가 만든다. run.py 가 score.py 를 sim.py 뒤에 한 번 더 돌려 최신 값을 쓴다.
    sim_path = SIM_FILE   # 소속 아군 가정 모드의 시뮬 (기본 sim.json, 혼자 기준 sim_solo.json)
    SIM_W = A.get("sim_weight", 0.4)
    simd = {o["id"]: o for o in json.load(open(sim_path, encoding="utf-8"))} if os.path.exists(sim_path) else {}
    for r in id_rows:
        r["sim_w"] = 0.0
        r["sim_z_surv"] = 0.0
        r["surv_mix"] = r.get("adj_surv", 0.0)
    if simd and SIM_W:
        import statistics
        # 팀 자원 (2026-12-07 사용자 결정 "기존 자리에 나눠 넣기"): 보스 흐트러짐으로 팀이 더 주는 피해(sim_stg_team)는 원인별로 나눈다.
        # 직접 피해로 당긴 몫(sim_stg_team - sim_stg_kw)은 피해 기준에 (직접 피해에 더한다. 2026-12-11 까지는 평균과의 차이만 더했다).
        # 키워드가 당긴 몫(sim_stg_kw: 진동 폭발로 올린 문턱, 화상·파열·침잠 피해로 넘긴 문턱)은 키워드 기준의 키워드 값(sim_kwv)에 들어 있다.
        # 키워드 값 = 인격의 키워드를 모두 끄고 다시 돌려 줄어드는 턴당 몫 (sim.keyword_value). 진동·호흡·충전·[보존]처럼 피해를 직접 내지 않는
        # 키워드도 같은 단위로 잡힌다 (전에는 상태이상 피해만 세서 이런 인격이 키워드 기준 바닥이었다, 2026-12-07).
        # 정신력은 시뮬의 합 승률(데이터 정신력 규칙)로 합 기준에, 생존(sim_surv)은 종합 판단의 생존 보정 자리에.
        # 팀 기여(sim_sup, 2026-12-23 사용자 카드 "둘 다 시험 계산": 지원을 실제 팀 기여로 재기)는 지원 기준에: 대상에게 쌓아 준 상태 횟수,
        # 대상이 받는 피해를 늘린 몫, 팀원이 발동시키는 고유 효과를 턴당 피해로 환산한 값. 아군 줄 수 계산식은 시뮬이 못 재는 아군 버프·회복 몫으로 남는다.
        stg_hit = lambda o: (o.get("sim_stg_team") or 0.0) - (o.get("sim_stg_kw") or 0.0)

        def simv(r, k):
            o = simd.get(r["id"])
            if not o:
                return None
            if k == "dmg":   # 시뮬은 대상 1명이라 광역 공격은 계산식과 같은 가정값(aoe_value)으로 키운다
                aoe = 1 + A.get("aoe_value", 0.3) * min(max((r.get("aoe_ratio") or 1) - 1, 0), 2)
                # 직접 피해 + 직접 피해가 당긴 흐트러짐 팀 몫 (둘 다 턴당 피해, 0 이상). 2026-12-11 Gemini 가정 검토 전에는 log 안에서
                # 흐트러짐 몫의 평균(약 12)을 빼서 직접 피해가 작은 14명이 음수 -> 0 으로 잘려 바닥에 같이 묶였다.
                # 상수를 빼도 순서는 그대로라 빼지 않는다
                return math.log1p(max(0.0, o["sim_dmg"] * aoe + stg_hit(o)))
            if k == "kw":
                if "sim_kwv" in o:
                    return math.log1p(max(0.0, o["sim_kwv"]))
                return math.log1p(max(0.0, o["sim_kw"] - (o.get("sim_tb") or 0.0)))   # 키워드 값이 없는 예전 sim.json
            if k in ("surv", "sup"):
                return o.get("sim_" + k)
            return ((o["sim_clash"] or 0) + (o["sim_clash_strong"] or 0)) / 2
        vs_ = {r["id"]: simv(r, "surv") for r in id_rows if simd.get(r["id"]) and simd[r["id"]].get("sim_surv") is not None}
        if vs_:
            mu_, sd_ = statistics.mean(vs_.values()), statistics.pstdev(vs_.values()) or 1
            for r in id_rows:
                if r["id"] in vs_:
                    o = simd[r["id"]]
                    w = SIM_W * (1 - (o.get("sim_unparsed") or 0)) * (0.5 if o.get("sim_shared") else 1)
                    r["sim_z_surv"] = round(max(-2.5, min(2.5, (vs_[r["id"]] - mu_) / sd_)), 3)
                    r["surv_mix"] = round((1 - w) * r.get("adj_surv", 0.0) + w * r["sim_z_surv"], 4)
        for k, c in (("dmg", "c_damage"), ("kw", "c_keyword"), ("clash", "c_clash"), ("sup", "c_support")):
            vals = {i: v for i, v in ((r["id"], simv(r, k)) for r in id_rows if simd.get(r["id"])) if v is not None}
            if not vals:   # 팀 기여를 재기 전에 만든 sim.json
                continue
            mu, sd = statistics.mean(vals.values()), statistics.pstdev(vals.values()) or 1
            for r in id_rows:
                if r["id"] not in vals:
                    continue
                o = simd[r["id"]]
                z = max(-2.5, min(2.5, (vals[r["id"]] - mu) / sd))
                w = SIM_W * (1 - (o.get("sim_unparsed") or 0)) * (0.5 if o.get("sim_shared") else 1)
                r["sim_z_" + k] = round(z, 3)
                r["sim_w"] = round(w, 3)
                if k == "sup":
                    r["_sup"] = round(support_points(r[c], z, w), 3)
                r[c] = round((1 - w) * r[c] + w * z, 3)
    for r in id_rows:
        r["ver_floor"] = min(r["c_damage"], r["c_clash"], r["score_survival"])   # 가장 약한 축이 높을수록 어디서나 쓸 만함
        r["ver_indep"] = -r["coh_refs"]
    combine("c_versatile", {"ver_floor": 0.35, "ver_sins": 0.25, "ver_self": 0.2, "ver_indep": 0.2})
    # 쉬운 운용: 설명 길이가 아니라 "아무 준비 없이도 성능이 나오는가"를 본다.
    for r in id_rows:
        i = idmap[r["id"]]
        kl = [l for s_ in i["skills"] if s_.get("deck_count", 0) > 0 for l in s_["desc_kr"].split("\n") + [d_ for c in s_["coins"] for d_ in c["desc_kr"]] if l.strip()]
        al = kl + [l for p in i["passives"] for l in p["desc_kr"].split("\n")]
        r["ease_base_ratio"] = min(1.0, (r["rot_dmg_sp45"] or 0) / (r["rot_dmg_cond"] or 1))       # 조건 없이 나오는 피해의 비율
        r["ease_skill_conds"] = sum(1 for l in kl if any(w in l for w in COND_W)) / max(1, len(kl))  # 기본 스킬 효과 중 조건이 붙은 비율
        r["ease_risk"] = sum(1 for l in al if ("자신" in l and "체력" in l and ("소모" in l or "감소" in l)) or ("자신" in l and "정신력" in l and ("감소" in l or "소모" in l)))
        r["ease_swap"] = sum(1 for l in al if "변경" in l and "스킬" in l)                          # 스킬이 바뀌는 조작 요소
    ez = {k: Z(k) for k in ("rot_dmg_sp45", "ease_base_ratio", "rot_clash_win_sp45", "rot_clash_win_sp0", "coh_refs", "ease_skill_conds", "ease_risk", "ease_swap", "ease_minus")}
    for r in id_rows:
        g = lambda k: ez[k].get(r["id"], 0.0)
        r["ease_raw"] = (0.15 * g("rot_dmg_sp45") + 0.10 * g("ease_base_ratio") + 0.10 * g("rot_clash_win_sp45") + 0.10 * g("rot_clash_win_sp0")
                         - 0.15 * g("coh_refs") - 0.15 * g("ease_skill_conds") - 0.12 * g("ease_risk") - 0.08 * g("ease_swap") - 0.05 * g("ease_minus"))
    combine("c_ease", {"ease_raw": 1.0})
    CRIT = ["c_damage", "c_clash", "c_keyword", "c_cohesion", "c_support", "c_versatile", "c_ease"]
    # 덱 결속과 패시브·지원은 가산 기준: 평균보다 낮아도 감점하지 않는다 (혼자 강한 딜러가 깎이지 않게). 백분위는 0점끼리도 원래 값으로 줄을 세운다.
    plus = {c: {r["id"]: max(r[c], 0.0) for r in id_rows} for c in ("c_cohesion", "c_support", "c_support_nos")}
    plus["c_support"].update({r["id"]: r.pop("_sup") for r in id_rows if "_sup" in r})
    for c in CRIT:
        order = sorted(id_rows, key=lambda r: (plus[c][r["id"]] if c in plus else r[c], r[c]))
        for n, r in enumerate(order):
            r["p_" + c[2:]] = round(100 * n / (len(order) - 1))
    for r in id_rows:
        for c, v in plus.items():
            r[c] = v[r["id"]]
    # 종합 판단(holistic)은 피해·합·키워드·패시브·지원 4개 기준 (2026-12-11 사용자 "덱 결속 빼": 인격 점수는 혼자 체급이라
    # 들어가는 덱 순위·팀원 지목으로 매기는 덱 결속을 뺐다. config presets.holistic._note). c_cohesion 은 계속 계산해 CSV 에 남긴다.
    if "holistic" in cfg["presets"]:
        apply_presets(id_rows, {"holistic": cfg["presets"]["holistic"]})
        # 직접 읽은 생존 보정(회복·보호막·자해 위험)도 종합 판단에 넣는다 (사용자 지시 2026-12-02 "넣어야지").
        # 다른 보정처럼 기준 하나의 z 단위로 보고, 기준 평균 가중치(0.2)만큼 더한다.
        SURV_W = cfg.get("assumptions", {}).get("surv_adj_weight", 0.2)
        cfg["presets"]["holistic"]["add"] = {"surv_mix": SURV_W}   # 탐색기가 같은 몫을 더해 목록 순위를 rank_holistic 과 맞춘다 (metrics.json presets)
        for r in id_rows:   # 생존 보정 자리 = (1 - 시뮬 비중) x 직접 읽은 생존 보정 + 시뮬 비중 x 시뮬 생존 z (2026-12-07)
            r["score_holistic"] = round(r["score_holistic"] + SURV_W * r.get("surv_mix", r.get("adj_surv", 0.0)), 4)
        for rank, r in enumerate(sorted(id_rows, key=lambda r: -r["score_holistic"]), 1):
            r["rank_holistic"] = rank
        for r in id_rows:
            r["tier_holistic"] = tier_of(r["rank_holistic"] - 1, len(id_rows))
    # ── 덱 점수 재계산 (사용자 지시 2026-12-02): 인격 점수가 기본, 시너지는 가산점 ──
    # 기본 = 편성 7자리의 인격 점수 평균 (덱 결속 기준을 뺀 값: 결속은 시너지 가산점으로 따로 센다).
    # 2026-12-11 부터 종합 판단에도 덱 결속이 없어 score_solo 는 score_holistic 과 같다 (결속을 다시 넣어도 덱 기본엔 안 들어가게 거르는 줄은 남김)
    hw = {k: v for k, v in cfg["presets"]["holistic"]["weights"].items() if k != "c_cohesion"}
    hz = {k: Z(k) for k in hw}
    for r in id_rows:
        r["score_solo"] = round(sum(w * hz[k].get(r["id"], 0.0) for k, w in hw.items()) / sum(hw.values()) + SURV_W * r.get("surv_mix", r.get("adj_surv", 0.0)), 4)
    # 출전 점수 score_deck = score_solo 에서 지원 기준의 서포트 패시브 몫을 뺀 값 (서포트 패시브는 대기 서포트로 따로 센다)
    z_nos = Z("c_support_nos")
    for r in id_rows:
        r["score_deck"] = round(r["score_solo"] - hw.get("c_support", 0) / sum(hw.values()) * (hz["c_support"].get(r["id"], 0.0) - z_nos.get(r["id"], 0.0)), 4)
    # ── 덱 시너지 (설계 "덱 시너지 점수 설계", 2026-12-02 승인): pipeline/synergy.py ──
    # 짝 점수(게임 시너지 표, 설명문 지목, 전용 효과 공유) x 0.03 + 피해 몫 항목(키워드 공급, 패시브 발동률)을 log(1 + v) x K / 7 로.
    # 편성은 점수 순 탐욕 채우기에서 시작해 같은 후보 목록 안에서 바꿔 보며 (인격 점수 평균 + 덱 시너지)가 가장 높은 편성을 고른다.
    import build
    import synergy as SY
    csrc = cfg["sources"]
    stc = os.path.join(ROOT, csrc["static"]["dir"], csrc["static"]["static_path"])
    syn_sets = build.load_json(os.path.join(stc, "schema-craft-synergy", "schema-craft-synergy.json")).get("list", [])
    syn_ui = {k: v.get("content", "") for k, v in build.load_loc(os.path.join(ROOT, csrc["localize_kr"]["dir"], csrc["localize_kr"]["kr_path"]), "KR_", "LimtochessUI*.json").items()}
    pair_alias = {int(p_): r["id"] for r in id_rows for p_ in str(r.get("pair_ids") or "").split("/") if p_}
    rid_ = lambda x: pair_alias.get(x, x)
    links, set_mem = [], {}
    # 게임 시너지 표의 소속 연결(codeKind association)은 표 데이터가 만들어진 뒤 나온 같은 소속 인격을 빠뜨린다
    # (르루주 표 3명, 실제 4명: B2F 타래둥지). 목록 인격이 함께 가진 소속 중 가장 좁은 것으로 그 소속 인격 전체를 받는 쪽으로 본다.
    assoc_ids = {}
    for i_, v_ in assoc_of.items():
        for a_ in v_:
            assoc_ids.setdefault(a_, set()).add(i_)

    def expand_members(side):
        ids_ = {rid_(x) for x in side.get("memberIds", [])}
        if side.get("codeKind") != "association":
            return frozenset(ids_)
        listed = [x for x in ids_ if x in assoc_of]
        common = set.intersection(*[set(assoc_of[x]) for x in listed]) if listed else set()
        if not common:
            return frozenset(ids_)
        a_ = min(common, key=lambda c: (len(assoc_ids[c]), c))
        return frozenset(ids_ | assoc_ids[a_])
    for st_ in syn_sets:
        for l in st_["links"]:
            for side in (l["a"], l["b"]):
                if "memberIds" in side:
                    side["memberIds"] = sorted(expand_members(side))
    for st_ in syn_sets:
        nm = syn_ui.get(st_["nameKey"], st_["id"])
        mem = {rid_(x) for l in st_["links"] for side in (l["a"], l["b"]) for x in ([side["personalityId"]] if "personalityId" in side else []) + list(side.get("memberIds", []))}
        mem = frozenset(x for x in mem if x in byid)
        n_sin = len({x for i in mem for x in sinners_of(byid[i])})
        set_mem[nm] = (mem, min(SYN.get("gather_full", 12), n_sin))   # 다 모인 인원 = 묶음 구성 수감자 수 (거미집 10명)
        for l in st_["links"]:
            a_, b_ = l["a"], l["b"]
            if "personalityId" not in a_ or rid_(a_["personalityId"]) not in byid:
                continue
            if "personalityId" in b_:
                links.append((rid_(a_["personalityId"]), rid_(b_["personalityId"]), None, l["strength"], nm))
            elif "memberIds" in b_:
                links.append((rid_(a_["personalityId"]), None, frozenset(rid_(x) for x in b_["memberIds"]), l["strength"], nm))
    parts = lambda i: [int(p_) for p_ in str(byid[i].get("pair_ids") or i).split("/")]
    sim_ok = {r["id"]: simd[r["id"]] for r in id_rows if r["id"] in simd and (simd[r["id"]].get("sim_total") or 0) > 0}
    if "k" in SYN:
        K_SLOPE = SYN["k"]
    elif len(sim_ok) > 20:
        xs = [math.log(sim_ok[i]["sim_total"]) for i in sim_ok]
        ys = [byid[i]["score_solo"] for i in sim_ok]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        K_SLOPE = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sum((x - mx) ** 2 for x in xs) or 1)
    else:
        K_SLOPE = 0.7
    KS[0] = K_SLOPE
    if GSIM:
        # 인격별 기프트 효과 (2026-12-07 사용자 "인격표는 혼자서 체급을 측정하는 지표로써 보면 될거같애"): 덱과 상관없는 단독 맥락
        # (자기 키워드 기프트 + 범용·공격 유형, 같은 키워드 팀원 4명 공급, 소속 인원은 자기뿐, giftsim.solo_ctx)으로 잰 평균딜·최종딜.
        # (2026-12-07 전에는 그 인격이 출전하는 거울 던전 최고 덱(없으면 맞는 덱에 바꿔 넣은 편성)의 묶음으로 재서 덱에 따라 갈렸다.)
        # 기프트 포함 점수 = 종합 점수 + K x ln(스킬 교체 이득) + 기프트 비중 x K x (ln(묶음 8턴 피해 / 기프트 없음 8턴 피해) − c0) (mirror_points).
        # 2026-12-23 전에는 바탕이 거울 던전 계산식(score_mirror: 시뮬·직접 읽은 보정·지원 없음)이고 기프트 몫을 온전히 더해,
        # 기프트 배율(2026-12-04 제한 없는 묶음, 중앙 약 190배)이 인격 차이를 덮었다.
        # c0 = 모든 인격의 범용만 ln 배율 평균: 순위는 바꾸지 않고 기프트 몫을 예전과 같은 크기로 두는 상수.
        # 2026-12-11 사용자 "그냥 범용으로 나누는거 빼봐": 12-07~12-11 에는 인격마다 자기 범용만 배율로 나눠(키워드 기프트가 범용 위에 더하는 몫만)
        # 범용 기프트를 잘 받는 인격(취수야객 싱클레어: 범용만 x24, 흑수 - 사 필두 뫼르소 x18)이 그만큼 손해를 봤다.
        # 키워드 기프트 배율(gift_kit_x, 묶음 / 범용만)은 표에 참고로만 남긴다.
        c0_ = GSIM["c0"]
        kit_lg = lambda v: v["floor_lg"] if v.get("floor_lg") is not None else c0_
        for r in id_rows:
            v = GSIM["identities"].get(str(r["id"]))
            if not v:
                continue
            r.update({"gift_base_avg": v["base_avg"], "gift_avg": v["gift_avg"], "gift_base_last": v["base_last"], "gift_last": v["gift_last"],
                      "gift_base_8": v["base_8"], "gift_8": v["gift_8"], "gift_x": round(1 + v["gain"], 2),
                      "gift_floor_x": round(1 + v["floor_gain"], 2) if v.get("floor_gain") is not None else None,
                      "gift_ctx": v["ctx"], "gift_ctx_note": v["ctx_note"], "gift_curve": [v["curve_base"], v["curve_gift"]],
                      "gift_kw": [v["kw_share_base"], v["kw_share_gift"]], "gift_hp": v["hp_share"],
                      "gift_kit_x": round(math.exp(v["lg"] - kit_lg(v)), 2),
                      **mirror_points(r, v["lg"], c0_, K_SLOPE, A.get("mirror_gift_share", 0.25))})
        rg_ = sorted((r for r in id_rows if "score_mirror_gift" in r), key=lambda r: -r["score_mirror_gift"])
        for n, r in enumerate(rg_):
            r["rank_mirror_gift"], r["tier_mirror_gift"] = n + 1, tier_of(n, len(rg_))
    ctx = SY.Context(
        rows=byid, slots=slots_of, assoc_of=assoc_of, text_of=text_of, title_of={r["id"]: r["title"] for r in id_rows}, excl=excl, links=links,
        skills_of={i: [raw_by_id[p_]["skills"] for p_ in parts(i)] for i in byid},
        passives_of={i: [p_["condition"] for q_ in parts(i) for p_ in raw_by_id[q_]["passives"]] for i in byid},
        need={i: (simd.get(i) or {}).get("sim_need", {}) for i in byid},
        assumed={i: {k for k in byid[i]["keywords"].split("/") if k in SY.KEYWORDS} for i in byid},
        k_slope=K_SLOPE, cfg=SYN, sets=set_mem)
    sinners_map = {i: sinners_of(byid[i]) for i in byid}
    MAXP = SYN.get("max_pass", 20)
    # ── 소속 의존 할인 (2026-12-02 사용자 지적 "홍원 군주 << 얘 왜자꾸 나오는거야") ──
    # 인격 점수는 설명문 조건을 다 채운다고 본다. 흑수 아군이 있어야 쌓이는 [흑수환염]처럼 특정 소속 팀원이 있어야 켜지는 자기 강화는
    # 그 소속 팀원이 없는 덱에서는 켜지지 않으므로, 덱 점수에서 의존 몫(dep_score)을 (1 − min(1, 팀원 수 / need)) 만큼 뺀다.
    # 의존 몫 = 의존 줄이 만든 패시브 피해량·위력의 로그 비율 x K + (직접 읽은 보정의 근거가 그 소속이면) 보정 몫 + 그 소속 아군 지원 몫.
    # 지원 몫은 기준마다 다르다 (2026-12-23 지원에도 시뮬을 섞으면서): 덱의 출전 점수(dep_score)는 지원이 계산식뿐이라 전부,
    # 인격 점수(dep_own, 아래 team_adj)는 시뮬 비중을 그 기준의 시뮬이 이미 쟀으므로 계산식 비중만 (support_loss).
    import statistics
    DEP_NEED = DC.get("dependency", {}).get("need", 3)
    sig_ = {c: statistics.pstdev([r[c] for r in id_rows]) or 1 for c in hw}
    sd_pa = statistics.pstdev([r["sup_passive_ally"] for r in id_rows]) or 1
    sd_sk = statistics.pstdev([r["sup_skill_ally"] for r in id_rows]) or 1
    sd_nos = statistics.pstdev([r["c_support_nos"] for r in id_rows]) or 1
    wsup_ = hw.get("c_support", 0) / sum(hw.values())
    for r in id_rows:
        f, ds, own_ = r.get("dep_fam"), 0.0, 0.0
        if f:
            a_ = (1 + r["psv_dmg"] / 100) * (1 + 0.05 * r["psv_power"])
            b_ = (1 + (r["psv_dmg"] - r["dep_dmg"]) / 100) * (1 + 0.05 * (r["psv_power"] - r["dep_power"]))
            ds = K_SLOPE * (math.log(a_ / b_) - math.log(1 - min(0.9, r.get("dep_skill", 0.0))))
            adj_ = 0.0
            if f in (r.get("adj_note") or ""):
                ds += sum(hw[c] * r.get("adj_" + k, 0.0) * (1 - r.get("sim_w", 0.0)) / sig_[c] for k, c in ADJ.items() if c in hw and c != "c_support") / sum(hw.values())
                adj_ = r.get("adj_sup", 0.0)
            raw_ = 0.3 * (r.get("dep_sup_pa") or 0) / sd_pa + 0.2 * (r.get("dep_sup_sk") or 0) / sd_sk
            if raw_:
                r["dep_sup"] = round(wsup_ * support_loss(r["c_support_nos"], raw_ / COMB_SD["c_support_nos"]) / sd_nos, 3)
            own_ = ds + wsup_ * support_loss(fsup_[r["id"]], raw_ / COMB_SD["c_support"] + adj_, r.get("sim_w", 0.0)) / sig_["c_support"]
            ds += wsup_ * support_loss(r["c_support_nos"], raw_ / COMB_SD["c_support_nos"] + adj_) / sd_nos
        r["dep_score"], r["dep_own"] = round(max(0.0, ds), 3), round(max(0.0, own_), 3)

    fam_sin = {}   # 소속 계열 -> 그 계열 인격이 있는 수감자
    for j in byid:
        for f_ in fam_of[j]:
            fam_sin.setdefault(f_, set()).update(sinners_map[j])

    def dep_have(i, team):
        """같은 계열 소속 팀원 자리 수 (자신 제외). 짝 인격(쐐기 사무소 해결사 돈키호테·싱클레어)은 서로가 팀원이라 자기 자리 − 1 도 센다."""
        f_ = byid[i]["dep_fam"]
        return (slots_of[i] - 1 if f_ in fam_of[i] else 0) + sum(slots_of[j] for j in team if j != i and f_ in fam_of[j])

    def dep_need(i):
        """필요한 같은 계열 팀원 수 = DEP_NEED, 단 그 계열 인격이 있는 다른 수감자가 더 적으면 그 수 (2026-12-04 사용자 지적:
        쐐기 사무소는 대표(오티스)와 해결사(돈키호테·싱클레어) 셋뿐이라 3자리를 채울 수 없는데 대표 2/3, 해결사 1/3 으로 깎였음)."""
        f_ = byid[i]["dep_fam"]
        other = len(fam_sin.get(f_, set()) - sinners_map[i]) + (slots_of[i] - 1 if f_ in fam_of[i] else 0)
        return max(1, min(DEP_NEED, other))

    def dep_pen(i, team):
        """소속 의존 할인 (인격 점수 단위): 같은 계열 소속 팀원(자신 제외, 자리 수)이 필요한 수(dep_need)보다 적은 만큼."""
        r = byid[i]
        if not r.get("dep_score"):
            return 0.0
        return r["dep_score"] * (1 - min(1.0, dep_have(i, team) / dep_need(i)))
    dep_hold[0] = dep_pen
    # ── 12명 편성: 출전 7 + 대기 5 (설계 "12명 편성 덱 점수 설계", 2026-12-02 사용자 수정 반영) ──
    # 대기 인원은 서포트 패시브로 쓰이다가 출전 인원이 쓰러지거나 퇴각하면 편성 순서대로 나온다.
    # team_score = 출전 기본(score_deck 평균) + 덱 시너지 + 대기 가치(교체 + 서포트 + 등장·퇴각 효과, ±cap). 대기 순서는 대기 점수 내림차순.
    SBC = DC.get("standby", {})
    ALL_SIN = set().union(*sinners_map.values())
    sup_of, ev_of = {}, {}
    for i in byid:
        for q_ in parts(i):
            raw = raw_by_id[q_]
            for p_ in raw["support_passives"]:
                ls = SY.parse_lines(p_["desc_kr"])
                sup_of.setdefault(i, []).append((p_["condition"], [l for l in ls if SY.event_kind(l) not in ("die", "last")]))
                ev_of.setdefault(i, []).extend((SY.event_kind(l), l, p_["condition"]) for l in ls if SY.event_kind(l) in ("die", "last"))
            for p_ in raw["passives"]:
                for l in SY.parse_lines(p_["desc_kr"]):
                    k_ = SY.event_kind(l)
                    if k_ and k_ != "count":
                        ev_of.setdefault(i, []).append((k_, l, None))
    SB = SY.Standby(ctx, sup_of, ev_of, {i: byid[i]["score_deck"] for i in byid}, {i: byid[i]["score_mirror"] for i in byid}, slots_of, SBC, dep=dep_pen)
    singles = {}
    for i in byid:
        if len(sinners_map[i]) == 1:
            singles.setdefault(next(iter(sinners_map[i])), []).append(i)
    base_of = lambda team: sum((byid[i]["score_deck"] - dep_pen(i, team)) * slots_of[i] for i in team) / 7
    # ── 덱 E.G.O 편성 (사용자 지시 2026-12-02 "이제 조합에 에고도 반영해봐"): pipeline/synergy.py EgoPlan ──
    # 출전 수감자마다 등급별로 E.G.O 하나를 고른다 (종합 점수 + 덱 키워드 맞음 + 출전 인격과 이어짐 − 죄악 자원 부족).
    # 덱 E.G.O 점수 = weight x (고른 편성 값의 평균 − 기준값). 편성 고르기 목표값과 덱 점수에 더한다.
    def raw_text(q, battle=False):
        r_ = raw_by_id[q]
        ps = r_["passives"] + ([] if battle else r_["support_passives"])
        sk = r_["skills"] + r_["extra_skills"] + r_["defense_skills"]
        return "\n".join([p_["desc_kr"] for p_ in ps] + [s_["desc_kr"] for s_ in sk] + [d_ for s_ in sk for c_ in s_["coins"] for d_ in c_["desc_kr"]])

    def sin_share(q):
        by_ = Counter()
        for s_ in raw_by_id[q]["skills"]:
            if s_.get("deck_count", 0) > 0 and s_.get("sin_kr"):
                by_[s_["sin_kr"]] += s_["deck_count"]
        t_ = sum(by_.values()) or 1
        return {k: v / t_ for k, v in by_.items()}
    ego_score_of = {r["id"]: r for r in ego_rows}
    EG = SY.EgoPlan(
        [{"id": e["id"], "sinner": e["sinner_kr"], "grade": e["grade"], "score": ego_score_of[e["id"]]["score_overall"], "score_m": ego_score_of[e["id"]]["score_mirror"],
          "cost": dict(e.get("cost_use") or e["cost_kr"]), "kws": set((e["awakening"] or {}).get("keywords_kr", [])) | {k for x in e.get("awakening_next") or [] for k in x["keywords_kr"]},
          "names": [x for x in (e["name_kr"], (e["awakening"] or {}).get("name_kr"), (e["corrosion"] or {}).get("name_kr"), *[y["name_kr"] for y in e.get("awakening_next") or []]) if x],
          "psv": "\n".join(p_["desc_kr"] for p_ in e["passives"])} for e in egos if e["grade"] in SY.EGO_GRADES],
        {i: [{"sinner": raw_by_id[q]["sinner_kr"], "share": sin_share(q), "wild": SY.ego_res_gain(raw_text(q, True)),
              "title": raw_by_id[q]["title_kr"], "text": raw_text(q)} for q in parts(i)] for i in byid},
        {i: {k for k in str(byid[i].get("keywords") or "").split("/") if k} for i in byid}, slots_of, DC.get("ego", {}))
    used_of = lambda team: set().union(*[sinners_map[i] for i in team]) if team else set()

    def bench_ok(c, core):
        """대기 후보 규칙 (사용자 지시 2026-12-02 "거미집덱 서포트 인격에 거미집 인격 넣고 그래야지"):
        덱 조건(소속·키워드) 핵심 후보 core 에 그 수감자의 인격이 있으면 그중에서만, 없으면 아무 인격이나."""
        return not core or c in core or not any(x in core_sin(core) for x in sinners_map[c])

    _core_sin = {}

    def core_sin(core):
        k_ = frozenset(core)
        if k_ not in _core_sin:
            _core_sin[k_] = set().union(*[sinners_map[c] for c in core]) if core else set()
        return _core_sin[k_]

    def fill_bench(team, prev=(), core=None):
        """대기 5자리: prev 중 아직 쓸 수 있는 인격은 두고, 빈 수감자마다 대기 값(평균 자리 기준)이 가장 큰 인격(덱 조건 후보 우선). 순서는 대기 점수 내림차순."""
        free = ALL_SIN - used_of(team)
        keep, cov = [], set()
        for b_ in prev:
            if sinners_map[b_] <= free and not (sinners_map[b_] & cov) and bench_ok(b_, core):
                keep.append(b_)
                cov |= sinners_map[b_]
        if free - cov:
            tq, base, cnt = ctx.team_q(team), base_of(team), SB._cnt(team)
            for sn in sorted(free - cov):
                cs = [c for c in singles.get(sn, []) if bench_ok(c, core)] or singles.get(sn, [])
                if cs:
                    keep.append(max(cs, key=lambda c: (SB.pick(c, team, tq, base, cnt), -c)))
        return SB.order(keep, team)

    _memo, _syn = {}, {}

    def syn_of(team, bench):
        # 대기 인원도 묶음 모임 정도에 들어가므로(편성 12명 기준) 늘 함께 넘긴다
        k_ = (frozenset(team), frozenset(bench))
        if k_ not in _syn:
            _syn[k_] = ctx.team(team, bench=bench)
        return _syn[k_]

    EGO_ON = [True]

    def lineup(team, bench):
        key = (frozenset(team), frozenset(bench))
        if key not in _memo:
            base = base_of(team)
            _memo[key] = base + syn_of(team, bench) + SB.value(team, bench, base)
        return _memo[key] + (EG.value(team) if EGO_ON[0] else 0.0)

    def objective(team):
        return lineup(team, fill_bench(team))

    def improve_bench(team, bench, core=None):
        """대기 바꿔 보기: 빈 수감자의 모든 인격(짝 인격 포함, 덱 조건 후보 우선)을 넣어 보고 가장 많이 오르는 것을 고른다. 동점이면 그대로."""
        bench = list(bench)
        cur = lineup(team, bench)
        free = ALL_SIN - used_of(team)
        cands = [c for c in byid if sinners_map[c] <= free and bench_ok(c, core)]
        for _ in range(MAXP):
            best, best_b = cur, None
            for c in cands:
                if c in bench:
                    continue
                nb = fill_bench(team, [c] + [x for x in bench if not (sinners_map[x] & sinners_map[c])], core)
                v = lineup(team, nb)
                if v > best + 1e-9:
                    best, best_b = v, nb
            if best_b is None:
                break
            bench, cur = best_b, best
        return bench

    PM = SYN.get("pair_move", {})
    score_deck_of = {i: byid[i]["score_deck"] for i in byid}

    def with_partners(core, fill):
        """보조 후보에 핵심 후보와 짝 점수 min_link 이상으로 이어진 인격을 더한다 (혼자 점수가 낮아 보조 상위 목록에 못 든 인격)."""
        have = set(core) | set(fill)
        extra = [c for c in sorted(byid) if c not in have and slots_of[c] == 1
                 and any(c != x and ctx.pair_link(c, x) >= PM.get("min_link", 2.0) for x in core)]
        return list(fill) + extra

    def pick_lineup(team, pools, core=None):
        """출전 바꿔 보기(자리 인격을 다른 수감자 인격으로 바꾸면 출전·대기 역할이 맞바뀜)와 대기 바꿔 보기를 번갈아 최대 3번.
        core: 덱 조건 핵심 후보 (대기도 그 수감자의 핵심 후보가 있으면 그중에서)."""
        bench = fill_bench(team, (), core)
        for _ in range(3):
            st = {"b": bench}
            obj_ = lambda t: lineup(t, fill_bench(t, st["b"], core))
            t2 = SY.improve(team, pools, obj_, slots_of, sinners_map, MAXP)
            # 혼자는 약하지만 같이 있으면 강한 두 인격을 함께 넣어 보기 (사용자 지시 2026-12-02)
            t2 = SY.improve_pairs(t2, pools, obj_, slots_of, sinners_map, ctx, score_deck_of, PM.get("top", 15), PM.get("passes", 3), PM.get("min_link", 2.0))
            t2 = SY.improve(t2, pools, obj_, slots_of, sinners_map, MAXP)
            b2 = improve_bench(t2, fill_bench(t2, bench, core), core)
            if t2 == team and b2 == bench:
                break
            team, bench = t2, b2
        return team, bench

    def pick_best(team, pools, core=None):
        """두 시작점에서 바꿔 보고 목표값이 높은 쪽: (1) E.G.O 편성을 빼고 고른 편성, (2) 점수 순 탐욕 편성.
        한 자리씩 바꾸는 탐색은 시작점에 따라 다른 편성에 머물 수 있어서, E.G.O 를 넣은 뒤에도 넣기 전 편성보다 나빠지지 않게 한다."""
        EGO_ON[0] = False
        t0, _ = pick_lineup(team, pools, core)
        EGO_ON[0] = True
        return max((pick_lineup(s_, pools, core) for s_ in (t0, team)), key=lambda tb: lineup(*tb))

    def finish(d):
        """편성이 정해진 덱의 기본 점수, 시너지 내역, 대기 가치, 이어진 인격, 거울 던전 점수."""
        if not d.get("bench") or used_of(d["team"]) & used_of(d["bench"]):
            d["bench"] = fill_bench(d["team"], d.get("bench") or ())
        base = base_of(d["team"])
        bonus, pts, items, rates = ctx.team(d["team"], detail=True, bench=d["bench"])
        pp, xp = ctx.pair_points(d["team"]), ctx.excl_points(d["team"])
        lk = {x for ab in pp for x in ab} | set(xp)
        d["linked"] = [i for i in d["team"] if i in lk]
        d["cohesion"] = round(sum(slots_of[i] for i in d["linked"]) / 7, 2)
        mirror_fields(d, gift=False)
        sb = SB.value(d["team"], d["bench"], base, mbase=d["mirror_base"], detail=True)
        d["dep_items"] = [[i, byid[i]["dep_fam"], dep_have(i, d["team"]), dep_need(i), round(-dep_pen(i, d["team"]), 3)]
                          for i in d["team"] if dep_pen(i, d["team"]) >= 5e-4]
        eg = EG.value(d["team"], detail=True)
        d["ego_score"], d["ego_score_m"], d["ego"] = eg["score"], eg["score_m"], {k: eg[k] for k in ("raw", "keys", "supply", "wild", "loadout")}
        d.update({"base_score": round(base, 3), "synergy_bonus": bonus, "synergy_points": pts, "synergy_items": items,
                  "bench": sb["bench"], "bench_items": sb["rows"], "standby_score": sb["total"], "standby_raw": sb["raw"], "standby_clipped": sb["clipped"],
                  "standby_items": sb["items"], "standby_ev_team": sb["ev_team"],
                  "team_score": round(base + bonus + sb["total"] + eg["score"], 3), "passive_rates": {str(i): round(v, 3) for i, v in rates.items()}})
        gift_fields(d)   # E.G.O 편성이 정해진 뒤 (기프트 조건에 E.G.O 가 거는 키워드도 셈)
        d["_mpre"] = d["mirror_base"] + bonus + sb["total_m"] + eg["score_m"]
        d["mirror_score"] = round(d["_mpre"] + W_GIFT * d["gift_score"], 3)   # 기프트 지원은 덱이 다 정해진 뒤 mirror_rank 에서 다시
        return d

    if FEEDBACK and os.path.exists(picks_path):
        # 편성(출전·대기)은 앞 실행 그대로, 바뀐 인격 점수로 점수와 순위만 다시
        decks = [finish(d) for d in decks]
    else:
        new = []
        jobs_ = []
        for d in cands:
            d = {k: v for k, v in d.items() if k != "aliases"}
            nc = d["team_core"]
            pools = [d["_core"]] * nc + ([with_partners(d["_core"], d["_fill"])] * (len(d["team"]) - nc) if len(d["team"]) > nc else [])
            jobs_.append((d, pools))
        # 덱마다 편성 바꿔 보기는 서로 독립이라 프로세스 여러 개로 (2026-12-11). 값은 하나씩 돌 때와 같다 (메모는 순수 계산 저장일 뿐).
        picked = PAR.pmap(lambda dp: pick_best(dp[0]["team"], dp[1], frozenset(dp[0]["_core"])), jobs_)
        for (d, pools), (t_, b_) in zip(jobs_, picked):
            d["team"], d["bench"] = t_, b_
            new.append(finish(d))
        # 혼합 덱: 소속 조합마다 탐욕 편성을 새 목표값으로 매긴 뒤 상위 mixed_improve 개(+ 직접 요청한 조합)만 같은 소속 안에서 바꿔 보기
        gids = {g: [r["id"] for r in sorted(assoc[g], key=lambda r: -r["score_overall"])] for g in grp}
        obj_m = PAR.pmap(lambda m: objective(m[4]), mixed)   # 혼합 조합 수천 개의 목표값 (병렬, 2026-12-11)
        ranked = [mixed[j] for j in sorted(range(len(mixed)), key=lambda j: -obj_m[j])]
        top = ranked[:SYN.get("mixed_improve", 24)] + [m for m in ranked[SYN.get("mixed_improve", 24):] if set(m[3]) in forced]
        mx_, bench_of = [], {}
        core_of = lambda combo: frozenset(x for g in combo for x in gids[g])
        picked = PAR.pmap(lambda m: pick_best(m[4], [gids[g] for g in m[7]], core_of(m[3])), top)
        for (sc, base, coh, combo, ids, link, cnt, gpos), (t2, b2) in zip(top, picked):
            if not mixed_ok(t2, combo):      # 바꿔 보기가 한 소속을 5자리로 만들면 탐욕 편성 그대로 (그것도 규칙 밖이면 뺌)
                if not mixed_ok(ids, combo):
                    continue
                t2, b2 = list(ids), fill_bench(ids, (), core_of(combo))   # 2026-12-23 전에는 빈 대기라 finish 가 덱 조건 후보 규칙(bench_ok) 없이 채웠다
            bench_of[frozenset(t2)] = b2
            mx_.append((lineup(t2, b2), base, coh, combo, t2, link, cnt, gpos))
        mx_.sort(key=lambda m: -m[0])
        new_mixed = []
        for d in pick_mixed(mx_, new):
            d["bench"] = bench_of.get(frozenset(d["team"]), [])
            new_mixed.append(finish(d))
        decks = dedup(new + new_mixed)
    decks.sort(key=lambda d: -d["team_score"])
    rank_decks(decks)
    mirror_rank(decks)
    for d in decks:
        for k in [k for k in d if k.startswith("_")]:
            del d[k]
    if not FEEDBACK and not SFX:
        json.dump(decks, open(picks_path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    # 인격 상세: 잘 맞는 인격 5명, 전투 패시브 조건 발동률 (혼자 / 이 인격이 들어간 덱 평균)
    in_decks = {}
    for d in decks:
        for i, v in d.get("passive_rates", {}).items():
            in_decks.setdefault(int(i), []).append(v)
    allids = sorted(byid)
    for r in id_rows:
        i = r["id"]
        r["partners"] = [[j, v, why] for v, j, why in ctx.partners(i, allids)]
        solo = ctx.passive_rates(i, ctx.team_q([i]))
        r["passive_rate"] = None if solo is None else {"cond": r.get("passive_cond", ""), "solo": round(solo, 3),
                                                       "deck": round(sum(in_decks[i]) / len(in_decks[i]), 3) if in_decks.get(i) else None}
    # 인격 상세: 대기로 뽑힌 덱 수와 그때의 서포트·등장 효과 값, 등장·퇴각 효과 줄 수
    on_bench = {}
    for d in decks:
        for b_ in d.get("bench_items", []):
            on_bench.setdefault(b_["id"], []).append(b_)
    for r in id_rows:
        bl = on_bench.get(r["id"], [])
        avg = lambda k: round(sum(x[k] for x in bl if x[k] is not None) / max(1, sum(1 for x in bl if x[k] is not None)), 4) if any(x[k] is not None for x in bl) else None
        r["standby"] = {"decks": len(bl), "first": sum(1 for x in bl if x["pos"] == 1), "sup": avg("sup"), "rate": avg("rate"), "ev": avg("ev"), "key": avg("key"),
                        "ev_lines": [[k_, round(x_, 3), l_] for k_, x_, _, _, l_ in SB.ev.get(r["id"], [])],
                        "sup_lines": sum(len(ps) for _, ps in SB.sup.get(r["id"], []))}
    sbv = [d["standby_score"] for d in decks]
    print(f"[score] 덱 시너지: K={K_SLOPE:.2f}, 덱 {len(decks)}개, 시너지 평균 {sum(d['synergy_bonus'] for d in decks) / max(1, len(decks)):.2f}"
          f" (범위 {min(d['synergy_bonus'] for d in decks):.2f} ~ {max(d['synergy_bonus'] for d in decks):.2f})" + (" [편성 고정 재계산]" if FEEDBACK else ""))
    egv = [d["ego_score"] for d in decks]
    print(f"[score] 덱 E.G.O: 평균 {sum(egv) / max(1, len(egv)):.3f} (범위 {min(egv):.3f} ~ {max(egv):.3f}), 인격과 이어진 E.G.O {sum(len(v) for v in EG.link_of.values())}쌍")
    print(f"[score] 대기 5명: 대기 가치 평균 {sum(sbv) / max(1, len(sbv)):.3f} (범위 {min(sbv):.3f} ~ {max(sbv):.3f}), ±{SB.CAP} 에 잘린 덱 {sum(1 for d in decks if d['standby_clipped'])}개")
    # 제목의 '= 합친 덱 이름'은 그 이름(소속·키워드)이 출전 7명 중 deck.alias_min_members(3)명 이상일 때만 붙인다.
    # 편성이 5명 넘게 겹쳐 합쳐졌어도 출전 팀에서 그 소속이 둘뿐이면 메인이 아니다 (거미집 = 엄지 는 엄지 2명뿐,
    # 시지프 = 르루주(4), 르누아르(3) 는 메인. 2026-12-03 사용자 "거미집이 메인인데 =엄지 붙으면 안돼").
    # 점수 계산(assoc_q)은 위에서 합친 이름을 다 쓰고 끝났다. 표시만 거른다.
    a_min = cfg.get("deck", {}).get("alias_min_members", 3)

    def in_group(r, name):
        tags = [a for a in (r.get("associations") or "").split("/") if a] + [k for k in (r.get("keywords") or "").split("/") if k]
        return all(any(t == p or t.startswith(p + " - ") for t in tags) for p in (x.strip() for x in name.split("+")))
    for d in decks:
        if d.get("aliases"):
            d["aliases"] = [x for x in d["aliases"] if sum(1 for i in d["team"] if in_group(byid[i], x)) >= a_min]
            if not d["aliases"]:
                del d["aliases"]
    # ── 소속 아군 가정에 따른 인격 순위 할인 (2026-12-12 사용자 "혼자 기준이랑 쓸만한 아군 기준 따로 잡아서 점수 보는게 맞겠지 탭 나눠봐") ──
    # 인격 점수는 설명문 조건을 다 채운다고 본다. 특정 소속 팀원이 있어야 켜지는 자기 강화 몫(dep_score: 흑수 아군이 있어야 쌓이는 [흑수환염] 등)은
    # 지금까지 덱 점수에서만 덜었다 (dep_pen). 인격 순위도 같은 식 dep_own x (1 − min(1, 팀원 수 / dep_need)) 로 덜되,
    # 팀원 수는 소속 아군 가정 모드(pipeline/team.py)로 센다: 쓸만한 아군 = 그 계열 인격이 종합 A 이상인 다른 수감자 수,
    # 혼자 = 0 (짝 인격은 서로가 팀원), full = 그 계열 인격이 있는 다른 수감자 모두 (할인 없음 = 2026-12-12 전과 같음).
    # 시뮬 몫(sim_w)은 그 모드의 시뮬이 맡고, 덱 점수(score_deck)는 실제 편성으로 따로 덜므로 여기서는 건드리지 않는다 (덱 계산이 다 끝난 뒤라 덱에 안 섞임).
    fam_hit = lambda f_: (lambda o: f_ in {a.split(" - ")[0] for a in o.get("associations_kr") or ()})
    for r in id_rows:
        i_, f_, pen_ = r["id"], r.get("dep_fam"), 0.0
        if f_ and (r["dep_score"] or r["dep_own"]):
            have_ = (slots_of[i_] - 1 if f_ in fam_of[i_] else 0) + TM.have(i_, fam_hit(f_))
            r["team_have"] = have_
            pen_ = r["dep_own"] * (1 - min(1.0, have_ / dep_need(i_)))
        r["team_adj"] = round(-pen_, 4)
        for k_ in ("score_holistic", "score_mirror", "score_mirror_gift"):
            if pen_ and r.get(k_) is not None:
                r[k_] = round(r[k_] - pen_, 4)
    for name_ in ("holistic", "mirror", "mirror_gift"):
        rs_ = sorted((r for r in id_rows if r.get(f"score_{name_}") is not None), key=lambda r: -r[f"score_{name_}"])
        for n_, r in enumerate(rs_):
            r[f"rank_{name_}"], r[f"tier_{name_}"] = n_ + 1, tier_of(n_, len(rs_))
    for name_ in ("holistic", "mirror"):   # 탐색기 목록 점수도 같은 할인을 더한다 (순위를 rank_holistic·rank_mirror 와 맞춤. mirror 는 2026-12-23 까지 빠져 있었음)
        if name_ in cfg["presets"]:
            cfg["presets"][name_].setdefault("add", {})["team_adj"] = 1.0
    n_pen = sum(1 for r in id_rows if r["team_adj"])
    print(f"[score] 소속 아군 할인 ({TM.mode()}): 인격 {n_pen}명, 가장 큰 할인 {min([r['team_adj'] for r in id_rows] or [0]):.3f}, "
          f"추가 스킬을 뺀 인격 {sum(1 for r in id_rows if r.get('team_gated'))}명")
    if SFX:
        # 혼자 기준 등 다른 모드: 인격 점수만 따로 쓴다. 기본 출력(metrics.json, CSV, 덱, 상세)은 기본 모드가 쓴 것을 그대로 둔다
        V = os.path.join(ROOT, "viewer")
        os.makedirs(V, exist_ok=True)
        out_ = {"team_mode": TM.mode(), "assumptions": A, "presets": cfg["presets"],
                "identities": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in id_rows]}
        json.dump(out_, open(os.path.join(D, f"metrics{SFX}.json"), "w", encoding="utf-8"), ensure_ascii=False)
        json.dump(out_, open(os.path.join(V, f"metrics{SFX}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"[score] 소속 아군 가정 {TM.mode()}: data/metrics{SFX}.json, viewer/metrics{SFX}.json (인격 {len(id_rows)}) 만 씀")
        return
    ego_name = {e["id"]: e["name_kr"] for e in egos}
    TYPE_KR = {"keyword": "키워드", "hybrid": "복합 키워드", "assoc": "소속", "mixed": "혼합"}
    write_csv(os.path.join(D, "rankings", "deck_tiers.csv"),
              [{"rank": d["rank"], "tier": d["tier"], "type": TYPE_KR[d["type"]], "deck": d["key"] + ("".join(f" (= {x})" for x in d.get("aliases", []))), "team_score": d["team_score"], "base_score": d["base_score"], "cohesion": d["cohesion"], "mirror_rank": d["mirror_rank"], "mirror_tier": d["mirror_tier"], "mirror_score": d["mirror_score"], "gift_score": d["gift_score"], "gift_pts": d.get("gift_pts"), "gift_pts_review": d.get("gift_pts_review"), "gift_raw": d.get("gift_raw"),
                "gift_sim_x": round(1 + d["gift_sim"]["gain"], 2) if d.get("gift_sim") else None,
                "team_avg_no_gift": (d.get("gift_sim") or {}).get("team_base_avg"), "team_avg_gift": (d.get("gift_sim") or {}).get("team_gift_avg"),
                "team_avg_floor": (d.get("gift_sim") or {}).get("team_floor_avg"), "team_8_gift": (d.get("gift_sim") or {}).get("team_gift_8"),
                "mirror_dmg_rank": (d.get("gift_sim") or {}).get("dmg_rank"), "gift_fams": "/".join((d.get("gift_sim") or {}).get("fams") or []),
                "gift_n": len((d.get("gift_sim") or {}).get("bundle") or []) or None,
                "team_size": d["team_size"], "sinners": d["sinners"], "identities": d["size"], "synergy_mentions": d.get("synergy", ""),
                "standby_score": d.get("standby_score"), "ego_score": d.get("ego_score"),
                "ego": " / ".join(f"{s_} " + ",".join(f"{g_[0]} {ego_name[g_[1]]}" for g_ in ps_) for s_, _, ps_ in d.get("ego", {}).get("loadout", [])),
                "team": " / ".join(f"{byid[i]['sinner']} {byid[i]['title']}" for i in d["team"]),
                "bench": " / ".join(f"{n}. {byid[i]['sinner']} {byid[i]['title']}" for n, i in enumerate(d.get("bench", []), 1))} for d in decks])

    write_csv(os.path.join(D, "identities.csv"), id_rows)
    write_csv(os.path.join(D, "egos.csv"), ego_rows, cols=sorted({k for r in ego_rows for k in r}, key=lambda k: (list(ego_rows[0]).index(k) if k in ego_rows[0] else 999, k)))
    write_csv(os.path.join(D, "skills.csv"), skill_rows)
    write_csv(os.path.join(D, "passives.csv"), passive_rows)

    R = os.path.join(D, "rankings")
    id_base = ["sinner", "title", "rarity", "season", "keywords"]
    for name, p in cfg["presets"].items():
        cols = [f"rank_{name}", f"tier_{name}", *id_base, f"score_{name}", *p["weights"].keys()]
        write_csv(os.path.join(R, f"identity_{name}.csv"), sorted(id_rows, key=lambda r: r[f"rank_{name}"]), cols)
    gr_ = sorted((r for r in id_rows if "rank_mirror_gift" in r), key=lambda r: r["rank_mirror_gift"])
    if gr_:   # 거울 던전 기프트 포함 (giftsim.py): 기프트 없음/있음 턴당 피해, 마지막 턴 피해, 8턴 총 피해, 배율
        write_csv(os.path.join(R, "identity_mirror_gift.csv"), gr_,
                  ["rank_mirror_gift", "tier_mirror_gift", *id_base, "score_mirror_gift", "score_holistic", "rank_holistic", "md_swap", "md_swap_pts", "gift_pts_id", "gift_x", "gift_floor_x", "gift_kit_x",
                   "gift_base_avg", "gift_avg", "gift_base_last", "gift_last", "gift_base_8", "gift_8", "gift_ctx", "gift_ctx_note"])
    write_csv(os.path.join(R, "identity_by_sinner.csv"), sorted(id_rows, key=lambda r: (r["id"] // 100, r["rank_in_sinner"])),
              ["sinner", "rank_in_sinner", "title", "rarity", "score_overall", "rank_overall", "rot_dmg_sp45", "rot_clash_win_sp45", "hp"])
    for k, kr in MAIN_STATUS.items():
        sub = [dict(r) for r in id_rows if kr in r["keywords"].split("/")]
        z1, z2 = zscores(sub, f"st_{kr}"), zscores(sub, "score_overall")
        for r in sub:
            r["score_keyword"] = round(0.5 * z1[r["id"]] + 0.5 * z2[r["id"]], 4)
        sub.sort(key=lambda r: -r["score_keyword"])
        for n, r in enumerate(sub, 1):
            r["rank_keyword"] = n
        write_csv(os.path.join(R, f"identity_keyword_{kr}.csv"), sub, ["rank_keyword", *id_base, "score_keyword", f"st_{kr}", "score_overall", "rot_dmg_sp45", "rot_clash_win_sp45"])
    for sin in SINS:
        col = f"sin_{SIN_KR[sin]}"
        sub = sorted([r for r in id_rows if r[col] > 0], key=lambda r: (-r[col], r["rank_overall"]))
        write_csv(os.path.join(R, f"identity_sin_{SIN_KR[sin]}.csv"), sub, [*id_base, col, "rank_overall", "score_overall", "rot_dmg_sp45", "rot_clash_win_sp45"])
    for name, p in cfg["ego_presets"].items():
        cols = [f"rank_{name}", f"tier_{name}", "sinner", "name", "grade", "sin", "cost", f"score_{name}", *p["weights"].keys()]
        write_csv(os.path.join(R, f"ego_{name}.csv"), sorted(ego_rows, key=lambda r: r[f"rank_{name}"]), cols)

    json.dump({"assumptions": A, "presets": cfg["presets"], "ego_presets": cfg["ego_presets"],
               "clash_panel": [{"base": b, "coins": list(c), "oc": o} for b, c, o in panel],
               "identities": id_rows, "egos": ego_rows},
              open(os.path.join(D, "metrics.json"), "w", encoding="utf-8"), ensure_ascii=False)
    def slim(s):
        m = s["metrics"]
        v = signed(s)
        return {"slot": s["slot"], "name": s["name_kr"], "sin": s["sin_kr"], "type": s["atk_type_kr"], "def": s["def_type_kr"],
                "base": s["base_power"], "coins": list(v), "max": m["max_power"], "off": s["offense_correction"], "w": s["atk_weight"],
                "sp": s["sp_cost"], "dmg": round(m["dmg_sp45"], 1), "dmgc": round(m["dmg_cond"], 1), "maxc": m["max_power_cond"],
                "cwc": None if m["clash_win_cond"] is None else round(m["clash_win_cond"], 3), "cw": None if m["clash_win_sp45"] is None else round(m["clash_win_sp45"], 3),
                "desc": s["desc_kr"], "cd": [c["desc_kr"] for c in s["coins"]],
                **({"ru": [m["reuse_sp45"], m["reuse_cond"]]} if m.get("reuse_cond") else {})}

    def slim_p(p, kind):
        return {"kind": kind, "name": p["name_kr"], "cond": cond_text(p), "desc": p["desc_kr"]}
    details = {}
    for i in identities:
        details[i["id"]] = {"skills": [slim(s) for s in i["skills"] + i["extra_skills"] + i["defense_skills"]],
                            "passives": [slim_p(p, "전투") for p in i["passives"]] + [slim_p(p, "서포트") for p in i["support_passives"]]}
    for e in egos:
        details[e["id"]] = {"skills": [slim(s) for s in (e["awakening"], *(e.get("awakening_next") or []), e["corrosion"]) if s],
                            "passives": [slim_p(p, "E.G.O") for p in e["passives"]]}
    V = os.path.join(ROOT, "viewer")
    os.makedirs(V, exist_ok=True)
    src = json.load(open(os.path.join(D, "sources.json"), encoding="utf-8")) if os.path.exists(os.path.join(D, "sources.json")) else {}
    json.dump({"assumptions": A, "presets": cfg["presets"], "ego_presets": cfg["ego_presets"], "sources": src, "decks": decks, "deck_cfg": cfg.get("deck", {}),
               "identities": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in id_rows],
               "egos": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in ego_rows]},
              open(os.path.join(V, "metrics.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(details, open(os.path.join(V, "details.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(ident_all, open(os.path.join(D, "identities.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(egos, open(os.path.join(D, "egos.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    unk = [f"{i['title_kr']} {i['sinner_kr']} {s['name_kr']}" for i in raw_by_id.values() for s in i["skills"] if s.get("deck_count", 0) > 0 and unknown_amounts(s)]
    if unk:
        print(f"[score] 양을 모르는 키워드 부여를 0 으로 셈 {len(unk)}곳 (STATUS_AMOUNT 에 평균 양을 넣을 것): {', '.join(unk)}")
    print(f"[score] 인격 {len(id_rows)}, E.G.O {len(ego_rows)}, 스킬 {len(skill_rows)}, 패시브 {len(passive_rows)} 행 출력")


def cond_text(p):
    c = p.get("condition")
    return "" if not c else " ".join(f"{q['sin_kr']}x{q['num']}" for q in c["req"]) + f" {c['kind_kr']}"


def skill_row(owner, s, m):
    v = signed(s)
    return {**owner, "skill_id": s["id"], "slot": s["slot"], "name": s["name_kr"], "name_en": s["name_en"],
            "sin": s["sin_kr"], "atk_type": s["atk_type_kr"], "def_type": s["def_type_kr"], "deck_count": s.get("deck_count", 0),
            "base_power": s["base_power"], "coin_count": s["coin_count"], "coin_powers": "/".join(str(x) for x in v),
            "unbreakable_coins": sum(1 for c in s["coins"] if c["unbreakable"]),
            "min_power": m["min_power"], "max_power": m["max_power"], "exp_power_sp45": m["exp_power_sp45"], "exp_power_sp0": m["exp_power_sp0"],
            "offense_level": m["offense_level"], "atk_weight": s["atk_weight"], "sp_cost": s["sp_cost"], "can_clash": s["can_clash"],
            "dmg_sp45": m["dmg_sp45"], "dmg_sp0": m["dmg_sp0"], "dmg_total_sp45": m["dmg_total_sp45"],
            "cond_coin_power": (s.get("cond") or {}).get("coin", 0), "cond_final_power": (s.get("cond") or {}).get("final", 0) + (s.get("cond") or {}).get("base", 0),
            "cond_clash_power": (s.get("cond") or {}).get("clash", 0), "cond_dmg_pct": (s.get("cond") or {}).get("dmg", 0),
            "max_power_cond": m["max_power_cond"], "dmg_cond": m["dmg_cond"], "dmg_total_cond": m["dmg_total_cond"],
            "clash_win_cond": m["clash_win_cond"], "status_dmg": m["status_dmg"],
            "clash_win_sp45": m["clash_win_sp45"], "clash_win_sp0": m["clash_win_sp0"],
            "status": " ".join(f"{MAIN_STATUS[k]}{x}" for k, x in m["status"].items()),
            "keywords": "/".join(s["keywords_kr"]), "desc": s["desc_kr"],
            "coin_desc": " | ".join(f"{n}: " + "; ".join(c["desc_kr"]) for n, c in enumerate(s["coins"], 1) if c["desc_kr"])}


if __name__ == "__main__":
    main()
