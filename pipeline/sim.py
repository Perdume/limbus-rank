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
  - 키워드 덱 가정: 같은 키워드 팀원이 턴마다 대상에게 그 인격의 주 키워드를 위력 2·횟수 1씩 더해 준다고 본다 (TEAM_KW_SUPPLY).
    출혈은 적의 코인마다 횟수가 줄어 횟수를 턴당 3 (TEAM_KW_SUPPLY_BY).
  - 조건 해석 (pipeline/conds.py): 여러 자원의 합, 괄호 없는 이름, '-' 줄의 머리 조건, 소모한·소모할 양, "(X + 5)만큼" 계산식.
    조건이 읽는 자원이 장부에 들어올 길이 없으면(패시브 상시 효과, 남이 거는 상태) 0 이 아니라 '해석 못 함'으로 둔다.
  - 상태 조건(속도·체력·부정 효과 수·공명·공격 대상 수·정신력·이전 턴 피격)은 assumptions.sim_state 로 턴마다 정한 값을 읽는다.
  - 판정이 NEVER_MIN 번 넘게 있었는데 한 번도 채워지지 않은 조건(팀이 채워 주는 조건)은 '해석 못 함'으로 돌리고 다시 돌린다 (NEVER).
빠진 것: 그 밖의 팀원 간 효과, 적 AI의 표적 선택, E.G.O, 흐트러짐 상태의 피해 배율, 적 처치 조건(보스는 죽지 않음).
"""
import copy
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

KW = {"출혈": "Laceration", "파열": "Burst", "진동": "Vibration", "화상": "Combustion", "침잠": "Sinking", "호흡": "Breath", "충전": "Charge"}
COUNT_ONLY = set()
TEAM_POOL_INCOME = 30   # 공용 자원(예: 혈찬)이 맞는 덱에서 턴마다 들어오는 양 (가정)
TEAM_KW_SUPPLY = (2, 1)   # 같은 키워드 덱의 팀원이 턴마다 대상에게 더해 주는 그 인격 주 키워드 (위력, 횟수). 대상 키워드는 상한 TEAM_KW_CAP 까지만
TEAM_KW_CAP = (15, 6)
# 출혈은 대상이 코인을 쓸 때마다 횟수가 줄어 (표준 적: 턴당 3번) 턴 종료에 1 줄어드는 화상보다 빨리 사라진다.
# 팀원 횟수 공급을 그 소모만큼(턴당 3) 잡아, 키워드마다 '팀원이 적의 소모분을 메워 준다'는 같은 가정이 되게 한다 (2026-12-02 조건 해석 1차).
TEAM_KW_SUPPLY_BY = {"Laceration": (2, 3)}
ENEMIES = {
    "boss":   {"base": 5, "coin": 3, "n": 3},   # 보통 보스 한 슬롯
    "strong": {"base": 8, "coin": 4, "n": 3},   # 합이 강한 적
}
CONVERT_RE = re.compile(r"\[([^\]]+)\]\s*(?:을|를)?\s*최대 (\d+)\s*소모하여,?\s*(?:소모한\s*)?\[[^\]]+\]\s*(\d+)\s*당,?\s*\[([^\]]+)\]\s*(\d+)\s*(?:얻음|부여)")
SP_RE = re.compile(r"(?<!대상의 )(?<!적의 )정신력(?:을|이)?\s*(\d+)\s*(감소|소모|회복)")
SELF_INCL = ("자신과", "자신을 포함", "본인을 포함", "자신 포함")
SKIP_WORDS = ("아군", "적 처치", "사망", "처치했", "처치 시", "처치하", "흐트러짐 상태가 되거나", "흐트러짐, 부위", "E.G.O", "퇴각", "대기", "편성", "합 패배")


def key(name):
    return KW.get(name, name)


class Unit:
    def __init__(self, caps, dual=()):
        self.st = {}        # 자원 -> [위력, 횟수]
        self.next = {}
        self.sp = 0
        self.caps = caps
        self.dual = set(dual)   # 위력과 횟수를 따로 세는 고유 자원 (정의문 "특수 충전": [생체 재료], [보존], [맥동] 등)
        self.state = {}         # 상태 조건 값 (속도, 체력%, 공명 …): 조건 해석기의 '@이름' 항이 읽는다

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
        if k in KW.values() or k in self.dual:
            return v[1] if count else v[0]
        return v[0]   # 고유 자원은 수치 하나

    def add(self, k, pot=0, cnt=0, nxt=False):
        tgt = self.next if nxt else self.st
        v = tgt.setdefault(k, [0, 0])
        if k in self.dual:
            v[0] = max(0, min(self.caps.get(k, 99), v[0] + pot))
            v[1] = max(0, min(self.caps.get(k + "#횟수", 99), v[1] + cnt))
            if not v[0] and not v[1]:
                tgt.pop(k, None)
        elif k in KW.values():
            if pot and not v[1] and not cnt:
                cnt = 1
            v[0] = min(self.caps.get(k, 99), v[0] + pot)
            v[1] = min(self.caps.get(k + "#횟수", 99), v[1] + cnt)
        else:
            v[0] = max(0, min(self.caps.get(k, 99), v[0] + pot + cnt))
            v[1] = 1 if v[0] else 0
            if not v[0]:
                tgt.pop(k, None)

    def spend(self, k, n=None, count=False):
        v = self.st.get(k)
        if not v:
            return 0
        if n is None:   # 전부 소모: 횟수로 쓴 줄이면 횟수를 돌려준다
            had = v[1] if count and (k in KW.values() or k in self.dual) else v[0]
            self.st.pop(k, None)
            return had
        i = 1 if (count and (k in KW.values() or k in self.dual)) else 0
        if v[i] < n:
            return 0
        v[i] -= n
        if k in self.dual or k == "Charge":   # 충전류는 횟수만 있어도 남는다
            if v[0] <= 0 and v[1] <= 0:
                self.st.pop(k, None)
        elif v[0] <= 0 or (k in KW.values() and v[1] <= 0):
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
CONSUME_RE = re.compile(r"\[([^\]]+)\]\s*(횟수)?\s*(?:을|를)?\s*(?:최대 )?(\d+)\s*(?:까지)?\s*(?:을|를)?\s*소모")
CONSUME_ALL_RE = re.compile(r"\[([^\]]+)\]\s*(횟수)?\s*(?:을|를)?\s*(?:전부|모두) 소모")
GAIN_RE = re.compile(r"\[([^\]]+)\]\s*(?:을|를)?\s*(\d+)\s*(?:을|를)?\s*(?:추가로 )?(?:얻|획득)")
SELFCNT_RE = re.compile(r"자신의\s*\[([^\]]+)\]\s*(횟수)?\s*(\d+)\s*증가")
GIVE_RE = re.compile(r"\[([^\]]+)\]\s*(횟수)?\s*(\d+)\s*(?:을|를)?\s*(?:추가로 )?(?:부여|증가)")
EXPR_RE = re.compile(r"\(([^()]{1,40})\)\s*만큼\s*(자신의\s*|자신에게\s*|대상의\s*|대상에게\s*)?\[([^\]]+)\]\s*(횟수)?\s*(?:을|를)?\s*(증가|얻음|얻고|부여)(?:\s*\(최대\s*(\d+)\))?")
CUMUL_RE = re.compile(r"누적으로\s*(?:자신의\s*)?\[([^\]]+)\]\s*(횟수)?\s*(\d+)\s*(?:을|를)?\s*소모할 때마다,?\s*\[([^\]]+)\]\s*(?:위력\s*)?(?:을|를)?\s*(\d+)\s*(?:을|를)?\s*얻")
# 정의문 "턴 종료 시 횟수 1 감소" ([충전]과 특수 충전 자원). 화상·출혈 등 기본 키워드는 따로 처리한다
DECAY_RE = re.compile(r"턴 종료\s*시,?\s*횟수\s*1\s*감소")
# "[충전]이 3/5 이상이면, 코인 위력 +1/+2" 처럼 문턱과 수치를 단계로 묶은 줄
TIER_RE = re.compile(r"(\d+(?:\s*/\s*\d+)+)\s*(이상|미만)")
TIER_VAL_RE = re.compile(r"\+(\d+)((?:\s*/\s*\+?\d+)+)(%?)")
LIMIT_RE = re.compile(r"(턴|스킬)\s*당\s*(?:최대\s*)?(\d+)\s*회")


def limit_of(line):
    """"(턴당 1회)", "(턴 당 최대 3회)", "(스킬당 2회)": 이벤트 발동 횟수 상한."""
    m = LIMIT_RE.search(line)
    return (m.group(1), int(m.group(2))) if m else None


START_RE = re.compile(r"\[([^\]]+)\]\s*(\d+)\s*(?:을|를)?\s*가지고 시작")
TRANSFORM_RE = re.compile(r"\[사용전\]\s*(.*?)(?:,|이면|면)\s*['‘](.+?)['’]\s*(?:으)?로 발동")
CAP_DEF_RE = re.compile(r"(?:최댓값|최대값|최대치|최대)\s*[:：]\s*(\d+)|^-?\s*최대 (\d+)\s*(?:/|$)")


LIST_RE = re.compile(r"((?:\[[^\]]+\]\s*\d+\s*,\s*)+\[[^\]]+\]\s*\d+)\s*(?:을|를)?\s*(부여|얻음|얻고|획득)")


def expand_list(line):
    """'[A] 2, [B] 2 부여' 처럼 동사 하나에 묶인 목록을 '[A] 2 부여, [B] 2 부여' 로 풀어 각각 읽히게 한다."""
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


def compile_identity(ident, defs):
    """설명문을 흐름 단계별 이벤트(자원 획득·소모)와 조건부 수치 규칙으로 바꾼다."""
    skills = {}
    caps = {}
    for name, d in defs.items():
        m = CAP_DEF_RE.search(d)
        if m:
            caps[key(name)] = int(m.group(1) or m.group(2))
        m = re.search(r"횟수\s*(?:를|을)?\s*(?:최댓값|최대값|최대)\s*[:：]?\s*(\d+)", d)
        if m:
            caps[key(name) + "#횟수"] = int(m.group(1))
    allsk = ident["skills"] + ident["extra_skills"]
    alltext = "\n".join([s["desc_kr"] + "\n" + "\n".join(x for c in s["coins"] for x in c["desc_kr"]) for s in allsk + ident["defense_skills"]]
                         + [p["desc_kr"] for p in ident["passives"]])
    used = {t for t in re.findall(r"\[([^\]]+)\]", alltext) if t in defs}
    shared = {key(n) for n in used if "공유" in defs[n]}
    dual = {key(n) for n in used if key(n) not in KW.values() and ("특수 충전" in defs[n] or "횟수 최댓값" in defs[n])}
    deffx = def_effects(defs, used)
    byname = {s["name_kr"]: s for s in allsk}
    # 조건 해석기 (pipeline/conds.py): 이 인격 설명문의 [자원] 이름을 괄호 없이 쓴 줄도 읽고, 대상에게 부여하는 자원은 주어가 없어도 대상 것으로 본다
    br_names = {n for n in re.findall(CD.BR, alltext)}
    tg_res = {key(m.group(1)) for l in alltext.split("\n") for m in GIVE_RE.finditer(l) if "자신" not in l[:m.start()]}
    tg_res |= {key(ID2NAME.get(b["keyword"], b["keyword"])) for s in allsk for b in s["buffs"] if b["side"] == "enemy"}
    P = CD.Parser(br_names, tg_res)
    for s in allsk:
        rules, events, unparsed, total = [], [], 0.0, 0.0
        lines = [(None, l, None) for l in s["desc_kr"].split("\n") if l.strip()]
        for ci, c in enumerate(s["coins"]):
            for y in c["desc_kr"]:
                lines += [(ci, x, k_) for k_, x in enumerate(y.split("\n")) if x.strip()]
        lines = [(c_, x2, k_) for c_, x, k_ in lines for x2 in expand_tiers(x)]
        transform = None
        header = {}
        for coin, line, _k in lines:
            line = expand_list(line)
            hdr = header.get(coin) if line.lstrip().startswith("-") else None
            if not line.lstrip().startswith("-"):
                header[coin] = line
            ph = flow.phase_of(line) if coin is None else "코인 적중"
            if coin is not None and "공격 종료" in line:
                ph = "공격 종료"
            if coin is not None and line.strip().startswith("[사용시]"):
                ph = "스킬 사용"
            tm = TRANSFORM_RE.search(line)
            if tm and tm.group(2) in byname:
                transform = (tm.group(1), tm.group(2))
                continue
            cv = CONVERT_RE.search(line)
            if cv:
                events.append({"ph": ph, "coin": coin, "op": "convert", "who": "me", "res": key(cv.group(1)), "n": int(cv.group(2)),
                               "per": int(cv.group(3)), "to": key(cv.group(4)), "k": int(cv.group(5)), "cnt": False, "req": None, "line": line})
                continue
            skip = [w for w in SKIP_WORDS if w in line]
            if (skip and not (skip == ["아군"] and any(w in line for w in SELF_INCL))) or "대신" in line or "못했으면" in line:
                continue
            req = "head" if "앞면" in line else "crit" if "크리티컬 적중" in line else "win" if "합 승리" in line else None
            for m in SP_RE.finditer(line):
                if "대상" not in line[:m.start()] and "아군" not in line:
                    events.append({"ph": ph, "coin": coin, "op": "sp", "who": "me", "res": "SP", "n": int(m.group(1)) * (1 if m.group(2) == "회복" else -1),
                                   "cnt": False, "req": req, "line": line})
            # 자원 이벤트
            ev_spec = P.parse(line.split(",")[0] if "," in line else "", hdr) if (hdr or "," in line) else None
            ev_spec = ev_spec if ev_spec and ev_spec["gates"] else None
            n_ev = len(events)
            for rx, op in ((CONSUME_ALL_RE, "all"), (CONSUME_RE, "use"), (GAIN_RE, "gain"), (SELFCNT_RE, "gain")):
                for m in rx.finditer(line):
                    res = m.group(1)
                    if res in ("파괴 불가 코인",):
                        continue
                    n = int(m.group(3)) if op in ("use",) else (None if op == "all" else int(m.group(m.lastindex)))
                    tgt_ = op in ("use", "all") and re.search(r"대상(?:의|에게서|이 보유한)\s*$", line[:m.start()])   # "대상의 [진동]을 4 소모"
                    events.append({"ph": ph, "coin": coin, "op": op, "who": "tg" if tgt_ else "me", "res": key(res), "n": n,
                                   "cnt": rx is not GAIN_RE and bool(m.group(2)), "req": req, "line": line,
                                   "upto": op == "use" and "최대" in m.group(0)})
            if not any(rx.search(line) for rx in (GAIN_RE, SELFCNT_RE, CONSUME_RE, CONSUME_ALL_RE)):
                for m in GIVE_RE.finditer(line):
                    res = m.group(1)
                    if key(res) in KW.values() or res not in defs:
                        continue   # 기본 키워드 부여는 buffs 데이터로 처리
                    # "자신의 [X] 횟수 3 증가" 는 자신, "자신이 [A]를 보유한 상태면, [B] 2 부여" 는 대상
                    pre_ = line[:m.start()]
                    if re.search(r"자신(?:의|에게)\s*(?:\[[^\]]+\]\s*(?:과|와)\s*)?$", pre_):
                        mine = True
                    elif re.search(r"(?:대상|타겟|적)(?:의|에게)\s*$", pre_):
                        mine = False
                    else:   # 주어 없이 "[X] 횟수 2 증가" 는 자신, "[X] 2 부여" 는 대상
                        mine = m.group(0).endswith("증가")
                    events.append({"ph": ph, "coin": coin, "op": "give", "who": "me" if mine else "tg", "res": key(res), "n": int(m.group(3)),
                                   "cnt": bool(m.group(2)), "req": req, "line": line})
            for m in EXPR_RE.finditer(line):   # "([충전] + 5)만큼 자신의 [충전] 횟수 증가 (최대 8)"
                if "소모" in m.group(1) and "소모한" not in m.group(1):
                    continue
                subj = (m.group(2) or "").strip()
                mine = subj.startswith("자신") or (not subj and m.group(5) != "부여")
                events.append({"ph": ph, "coin": coin, "op": "expr", "who": "me" if mine else "tg", "res": key(m.group(3)), "expr": m.group(1),
                               "cap": int(m.group(6)) if m.group(6) else None, "cnt": bool(m.group(4)), "req": req, "line": line, "P": P})
            for e_ in events[n_ev:]:
                e_["spec"] = ev_spec
                e_["lim"] = limit_of(line)
            mod = build.parse_mods([line])
            val = mod["coin"] + mod["final"] + mod["base"] + mod["clash"] + mod["dmg"] * 10
            if not val:
                continue
            total += val
            # "[X]가 10 이상이면, [X]를 5 소모하고 아래 효과" 의 조건은 소모 전 값으로 본다
            r = {"coin": coin, "mod": mod, "line": line, "req": req, "val": val, "pre": coin is None and "소모" in (hdr or "") + line,
                 "sid": s["id"]}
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
            elif any(w in line for w in ("이면", "있으면", "경우", "당 ", "높으면", "낮으면", "미만", "높을수록", "낮을수록")):
                r["half"] = True
                unparsed += val
            rules.append(r)
        covered = {e["res"] for e in events}
        skills[s["id"]] = {"rules": rules, "events": events, "transform": transform, "covered": covered, "parser": P,
                           "unparsed": unparsed / total if total else 0.0, "total": total}
    # 패시브 이벤트 (자기 자원만)
    pev = []
    for p in ident["passives"]:
        for line in re.split(r"\n| / ", p["desc_kr"]):
            line = expand_list(line)
            if not line.strip() or any(w in line for w in SKIP_WORDS):
                continue
            if "제거" in line and "얻" in line:
                continue   # "전부 제거하고 다음 턴에 그만큼 얻음" 같은 이월은 그대로 둔다
            ph = flow.phase_of(line)
            once = "첫 등장" in line or "가지고 시작" in line   # 전투 첫 턴에 한 번만
            if once:
                ph = "전투 시작"
            req = "head" if "앞면" in line else "crit" if "크리티컬 적중" in line else "win" if "합 승리" in line else None
            cm_ = CUMUL_RE.search(line)
            if cm_:   # "전투 중 누적으로 자신의 [충전] 횟수 10을 소모할 때마다, [충전] 1 얻음"
                pev.append({"ph": "누적", "coin": None, "op": "cumul", "who": "me", "res": key(cm_.group(1)), "n": int(cm_.group(3)),
                            "to": key(cm_.group(4)), "k": int(cm_.group(5)), "cnt": bool(cm_.group(2)), "req": None, "line": line})
                continue
            pspec = P.parse(line.split(",")[0]) if "," in line else None
            for rx, op in ((CONSUME_ALL_RE, "all"), (CONSUME_RE, "use"), (GAIN_RE, "gain"), (SELFCNT_RE, "gain"), (START_RE, "gain")):
                for m in rx.finditer(line):
                    n = int(m.group(3)) if op == "use" else (None if op == "all" else int(m.group(m.lastindex)))
                    pev.append({"ph": ph, "coin": None, "op": op, "who": "me", "res": key(m.group(1)), "n": n, "line": line, "req": req, "once": once,
                                "cnt": rx in (SELFCNT_RE, CONSUME_RE) and bool(m.group(2)), "spec": pspec if pspec and pspec["gates"] else None,
                                "lim": limit_of(line)})
    # 조건의 자원이 시뮬레이터 장부에 들어올 길이 없으면 (패시브 '상시' 효과, 다른 인격이 거는 상태 등) 0 으로 판정하지 않고 '해석 못 함'으로 돌린다
    fired = {"턴 시작", "전투 시작", "합", "피격·수비", "공격 종료", "턴 종료", "코인 적중", "스킬 사용"}
    sk_ev = [e for C in skills.values() for e in C["events"]]
    src = {"me": set(shared), "tg": set()}
    for e in sk_ev + [e for e in pev if e["ph"] in fired | {"누적"}]:   # 특수 충전 자원은 위력(X)과 횟수(X#횟수)를 따로 본다
        if e["op"] in ("gain", "give", "expr"):
            src[e["who"]].add(e["res"] + ("#횟수" if e["res"] in dual and e["cnt"] else ""))
        elif e["op"] in ("convert", "cumul"):
            src["me"].add(e["to"])
    for s in allsk:
        for b in s["buffs"]:
            k_ = key(ID2NAME.get(b["keyword"], b["keyword"]))
            src["tg" if b["side"] == "enemy" else "me"] |= {k_ + "#횟수"} if k_ in dual and not b["potency"] else {k_}
    consumed = {e["res"] for e in sk_ev + pev if e["op"] in ("use", "all", "convert")}

    def usable(spec):
        if not spec:
            return spec
        for c in spec["gates"] + ([spec["per"]] if spec["per"] else []):
            for who, res, _cnt in c[0]:
                if res in KW.values() or res[:1] == "@":   # 기본 키워드와 상태 값은 늘 장부에 있다
                    continue
                have = src["me"] | src["tg"]
                if who in ("used", "will") and (res not in consumed or not ({res, res + "#횟수"} & have)):
                    return None
                if who in src and (res + "#횟수" if res in dual and _cnt else res) not in src[who]:
                    return None
        return spec

    for C in skills.values():
        for r in C["rules"]:
            if "spec" in r and not usable(r["spec"]):
                del r["spec"]
                r["half"] = True
                C["unparsed"] += r["val"] / C["total"] if C["total"] else 0.0
        for e in C["events"]:
            if e.get("spec") and not usable(e["spec"]):
                e["spec"] = None
        C["usable"] = usable
    return skills, pev, caps, shared, byname, deffx, dual


DEF_SKIP = ("턴 종료", "받는", "피격", "턴 시작", "사망", "흐트러짐", "회복", "보호막", "아군", "적에게", "대상의", "방어 레벨")


def def_effects(defs, used):
    """자원 정의문에서 '보유하는 동안' 붙는 자기 강화 효과를 읽는다 (위력·피해량·공격 레벨)."""
    out = []
    for name in used:
        if key(name) in KW.values():
            continue
        for seg in re.split(r" / |·|•", defs[name]):
            if not seg.strip() or any(w in seg for w in DEF_SKIP):
                continue
            slots = {int(x) for x in re.findall(r"스킬 (\d)", seg)} or None
            per = "수치당" in seg or "1당" in seg or "스택당" in seg
            mod = build.parse_mods([seg])
            lv = re.search(r"공격 레벨\s*(?:\+\s*)?(\d+)\s*(?:증가)?", seg)
            dm = re.search(r"(\d+)\s*당\s*피해량 증가\s*(\d+)[^(]*(?:\(최대 (\d+)\))?", seg)
            fx = {"res": key(name), "slots": slots, "per": per, "mod": mod, "lvl": int(lv.group(1)) if lv and "감소" not in seg else 0, "seg": seg}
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
        _ONE_TURN[k] = {key(n) for n, d in defs.items() if d.startswith("이번 턴 동안")}
    return _ONE_TURN[k]


def std_bonus(me, tg, atype):
    """게임 공용 한 턴 버프·디버프의 수치 (정의: KR_Bufs). 자신: 공격 위력·공격 레벨·피해량·합 위력 증가, 속성별 위력·피해량 증가.
    대상: 취약(받는 피해 +10%/1), 속성 취약, 방어 레벨 감소(내 공격 레벨과 같은 효과), 공격 위력 감소·마비(적의 합 위력을 깎음)."""
    out = {"final": 0.0, "lvl": 0, "dmg": 0.0, "clash": 0.0, "en": 0.0, "para": 0}
    for name, k in STD_SELF.items():
        v = me.get(name)
        if v:
            out[k] += min(v, 10) * 0.1 if k == "dmg" else v
    if atype:
        out["final"] += me.get(f"{atype} 위력 증가")
        out["dmg"] += min(me.get(f"{atype} 피해량 증가"), 10) * 0.1 + min(tg.get(f"{atype} 취약"), 10) * 0.1
    out["dmg"] += min(tg.get("취약"), 10) * 0.1
    out["lvl"] += tg.get("방어 레벨 감소")
    out["en"] += tg.get("공격 위력 감소")
    out["para"] += tg.get("마비")
    return out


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
        for k in ("coin", "final", "base", "clash", "dmg"):
            v = fx["mod"][k]
            if not v:
                continue
            if fx["per"]:
                unit = fx["unit"] / 100 if k == "dmg" else fx["unit"]
                add[k] += min(v, unit * have) if unit else v
            else:
                add[k] += v
        add["lvl"] += fx["lvl"] * (have if fx["per"] else 1)
    return add


def upward(c):
    """팀이 채워 주면 더 잘 채워지는 조건인가 (N 이상·N당·있으면). '미만·이하' 만으로 된 조건은 혼자 시뮬에서
    안 채워져도 팀이 있다고 채워지지 않으므로 '한 번도 안 채워짐' 처리에서 뺀다."""
    if not c:
        return False
    if isinstance(c, tuple):   # 옛 COND_RE 판정 (who, res, cnt, n, kind)
        return c[4] != "미만"
    return bool(c.get("per")) or any(g[2] not in ("lt", "le") for g in c["gates"])


def frac(r, me, tg, spent=None):
    """조건이 채워진 비율 (0~1)."""
    if "half" in r:
        return 0.5
    if "spec" in r:
        g, steps = CD.value(r["spec"], me, tg, spent)
        if steps is None or not g:
            return g
        mod = r["mod"]
        mx = mod["dmg"] * 100 if mod["dmg"] else max(mod["coin"], mod["final"], mod["base"], mod["clash"])
        i_ = r["line"].find("당")
        m_ = re.search(r"\+\s*(\d+(?:\.\d+)?)", r["line"][i_:] if i_ >= 0 else r["line"])
        per = float(m_.group(1)) if m_ else mx
        return min(1.0, steps * per / mx) if mx else 0.0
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
    tail = r["line"][r["line"].find("당"):]
    m_ = re.search(r"\+\s*(\d+(?:\.\d+)?)", tail)
    per = float(m_.group(1)) if m_ else mx
    return min(1.0, (have // n) * per / mx) if mx else 0.0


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


def run_identity(ident, row, enemy, defs, turns=8, seed=0, trials=200, supply=None, never=None):
    """supply: 팀원이 대상에게 쌓아 준다고 볼 키워드(영문 이름) 목록. None 이면 인격의 주 키워드 (키워드 덱 가정).
    never: 앞선 실행에서 한 번도 채워지지 않은 조건 (NEVER 참고). 그 조건은 못 읽은 것으로 보고 반만 친다."""
    rnd = random.Random(seed)
    base_sk = [s for s in ident["skills"] if s.get("deck_count", 0) > 0 and s["coins"] and s["def_type"] == "ATTACK"]
    if not base_sk:
        return None
    comp, pev, caps, shared, byname, deffx, dual = compile_identity(ident, defs)
    never = NEVER.get(ident["id"], set()) if never is None else never
    for sid, C in comp.items():
        for e in C["events"]:
            e["key"] = f"e|{sid}|{e['ph']}|{e['res']}|{e['line']}"
        for r in C["rules"]:
            r["key"] = f"r|{sid}|{r['coin']}|{r['line']}"
            if r["key"] in never and ("spec" in r or "gate" in r):
                r.pop("spec", None)
                r.pop("gate", None)
                r["half"] = True
                C["unparsed"] += r["val"] / C["total"] if C["total"] else 0.0
    for e in pev:
        e["key"] = f"e|p|{e['ph']}|{e['res']}|{e['line']}"
    for e in [e for C in comp.values() for e in C["events"]] + pev:
        if e["key"] in never and e.get("spec"):
            e["half"] = True
    seen = {}    # 조건 판정 기록: key -> [판정 수, 충족 정도 합] (한 번도 안 채워지는 조건 찾기)

    def judge(r, me_, tg_):
        f = frac(r, me_, tg_, spent)
        if upward(r.get("spec") or r.get("gate")):
            v_ = seen.setdefault(r["key"], [0, 0.0])
            v_[0] += 1
            v_[1] += f
        return f
    team_kw = [KW[k] for k in (ident.get("keywords_kr") or []) if KW.get(k) in ("Laceration", "Burst", "Vibration", "Combustion", "Sinking")]
    if supply is not None:
        team_kw = list(supply)
    psv_dmg = (row.get("psv_dmg") or 0) / 100
    psv_pow = row.get("psv_power") or 0
    E = ENEMIES[enemy]
    SS = _assume()["sim_state"]
    decay = {key(n) for n, t in defs.items() if DECAY_RE.search(t)}
    spd = (ident.get("speed_min") or 3, max(ident.get("speed_min") or 3, ident.get("speed_max") or 6))
    tot_dmg = tot_kw = 0.0
    wins = clashes = transforms = panics = reuses = 0
    rrate = {}   # 조건부 재사용 규칙의 충족 빈도: "스킬id:규칙 번호" -> [판정 수, 충족 정도 합]
    spent = {}   # 이번 스킬에서 소모한 자원 양 ("소모한 [X] N당" 조건용)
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
    unp = sum(comp[s["id"]]["unparsed"] * s["deck_count"] for s in base_sk) / max(1, sum(s["deck_count"] for s in base_sk))
    heads_p = lambda sp: max(0.05, min(0.95, 0.5 + sp / 100))
    ot = one_turn(defs)
    m_sp = re.search(r"합 승리[^\n]*회복하는 정신력 (\d+)% 감소", "\n".join(p["desc_kr"] for p in ident["passives"]))
    win_sp = 10 * (1 - int(m_sp.group(1)) / 100) if m_sp else 10

    def give_buff(b, C):
        """데이터의 부여(buffs). 기본 키워드는 그대로, 그 밖의 효과는 한국어 이름으로 (설명문 조건·공용 버프 계산이 읽도록).
        같은 스킬 설명문 이벤트가 이미 그 자원을 다루면 두 번 주지 않는다."""
        k = b["keyword"]
        if b["potency"] < 0 or b["count"] < 0:
            return   # 계산식으로 정해지는 양 (데이터 자리표시 -1): 설명문의 "(...)만큼" 이벤트가 맡는다
        if k not in KW.values():
            k = key(ID2NAME.get(k, k))
            if k in C.get("covered", ()):
                return
        (tg if b["side"] == "enemy" else me).add(k, b["potency"], b["count"], b["next_turn"])

    def fire(evs, ph, me, tg, coin=None, head=True, crit=False, won=True):
        for e in evs:
            if e["ph"] != ph or (coin is not None and e["coin"] != coin) or (coin is None and e["coin"] is not None and ph == "코인 적중"):
                continue
            if (e["req"] == "head" and not head) or (e["req"] == "crit" and not crit) or (e["req"] == "win" and not won):
                continue
            if e.get("once") and turn:
                continue
            if e.get("lim"):
                lk = (id(e), e["lim"][0])
                if lim_used.get(lk, 0) >= e["lim"][1]:
                    continue
            if e.get("half"):
                if rnd.random() >= 0.5:
                    continue
            elif e.get("spec"):
                ok_ = CD.value(e["spec"], me, tg, spent)[0]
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
            if e.get("lim"):
                lim_used[lk] = lim_used.get(lk, 0) + 1
            u = tg if e["who"] == "tg" else me
            if (e["op"] == "gain" or e["op"] == "give") and e["res"] in u.dual:
                u.add(e["res"], 0 if e["cnt"] else e["n"], e["n"] if e["cnt"] else 0, "다음 턴" in e["line"])
            elif e["op"] == "gain" or e["op"] == "give":
                u.add(e["res"], e["n"] if e["res"] not in KW.values() or e["res"] in ("Breath", "Charge") and "횟수" not in e["line"] else 0,
                      e["n"] if e["res"] in KW.values() and "횟수" in e["line"] else 0, "다음 턴" in e["line"])
            elif e["op"] == "expr":
                v = e["P"].expr_value(e["expr"], me, tg, spent)
                if v:
                    v = min(v, e["cap"]) if e["cap"] else v
                    as_cnt = e["cnt"] and (e["res"] in u.dual or e["res"] in KW.values())
                    u.add(e["res"], 0 if as_cnt else v, v if as_cnt else 0, "다음 턴" in e["line"])
            elif e["op"] == "use":
                n_ = min(e["n"], u.get(e["res"], e["cnt"])) if e.get("upto") else e["n"]
                got = u.spend(e["res"], n_, e["cnt"]) if n_ else 0
                spent[e["res"]] = spent.get(e["res"], 0) + got
                if u is me:
                    note_spend(e["res"], got)
            elif e["op"] == "all":
                got = u.spend(e["res"], None, e["cnt"])
                spent[e["res"]] = spent.get(e["res"], 0) + got
                if u is me:
                    note_spend(e["res"], got)
            elif e["op"] == "sp":
                u.sp = max(-45, min(45, u.sp + e["n"]))
            elif e["op"] == "convert":
                have = u.get(e["res"])
                amt = min(have, e["n"])
                if amt:
                    u.spend(e["res"], amt)
                    u.add(e["to"], amt // e["per"] * e["k"])
                    if u is me:
                        spent[e["res"]] = spent.get(e["res"], 0) + amt
                        note_spend(e["res"], amt)

    cum_rules = [e for e in pev if e["op"] == "cumul"]
    cum = {}
    lim_used = {}   # (이벤트, '턴'|'스킬') -> 이번 턴·이번 스킬에 발동한 횟수

    def note_spend(res, amt):
        """패시브 "전투 중 누적으로 [X] N 을 소모할 때마다 [Y] M 얻음"."""
        for e in cum_rules:
            if e["res"] == res and amt:
                cum[res] = cum.get(res, 0) + amt
                while cum[res] >= e["n"]:
                    cum[res] -= e["n"]
                    me.add(e["to"], e["k"])

    for t_ in range(trials):
        me, tg = Unit(caps, dual), Unit({})
        cum.clear()
        lost, hurt = 0, False
        panic = False
        deck, hand = [], []
        for turn in range(turns):
            for u in (me, tg):
                for k, (p, c) in u.next.items():
                    if k in KW.values() or k in u.dual:
                        u.add(k, p, c)
                    else:
                        u.add(k, p)
                u.next = {}
            for k in shared:
                me.add(k, TEAM_POOL_INCOME)
            for k in team_kw:
                sup_ = TEAM_KW_SUPPLY_BY.get(k, TEAM_KW_SUPPLY)
                if tg.get(k) < TEAM_KW_CAP[0] or tg.get(k, True) < TEAM_KW_CAP[1]:
                    tg.add(k, sup_[0] if tg.get(k) < TEAM_KW_CAP[0] else 0, sup_[1] if tg.get(k, True) < TEAM_KW_CAP[1] else 0)
            # 상태 조건 값 (config assumptions.sim_state)
            me.state["속도"] = rnd.randint(spd[0], spd[1]) + me.get("신속") - me.get("속박")
            tg.state["속도"] = rnd.randint(*SS["enemy_speed"][enemy]) + tg.get("신속") - tg.get("속박")
            hp_ = 100 * max(SS["hp_min"], 1 - SS["hp_turn"] * turn - SS["hp_clash"] * lost)
            thp_ = 100 * (1 - (1 - SS["boss_hp_end"]) * turn / max(1, turns - 1))
            me.state.update({"체력%": hp_, "잃은 체력%": 100 - hp_, "지난 턴 피격": 1 if hurt else 0})
            tg.state.update({"체력%": thp_, "잃은 체력%": 100 - thp_, "부정 효과+": SS["neg_team"]})
            hurt = False
            for lk in [lk for lk in lim_used if lk[1] == "턴"]:
                del lim_used[lk]
            fire(pev, "턴 시작", me, tg)
            fire(pev, "전투 시작", me, tg)
            if panic:   # 패닉: 정신력이 -45에 닿은 다음 턴은 행동하지 못하고, 턴이 끝나면 정신력 0으로 돌아온다
                panic, me.sp = False, 0
                panics += 1
                if tg.get("Combustion"):
                    tot_kw += tg.get("Combustion")
                    tg.tick("Combustion")
                continue
            while len(hand) < 2:
                if not deck:
                    deck = [s for s in base_sk for _ in range(s["deck_count"])]
                    rnd.shuffle(deck)
                hand.append(deck.pop())
            hand.sort(key=lambda s: -s["tier"])
            s = hand.pop(0)
            C = comp[s["id"]]
            if C["transform"]:
                cond, name = C["transform"]
                ok = eval_cond(cond + " 이상", me, tg)
                if ok is None:
                    ok = 1.0 if any(k in cond and me.get(key(k)) for k in re.findall(r"\[([^\]]+)\]", cond)) else 0.0
                if ok and name in byname and byname[name]["coins"]:
                    s = byname[name]
                    C = comp[s["id"]]
                    transforms += 1
            rules, evs = C["rules"], C["events"]
            spent.clear()
            for lk in [lk for lk in lim_used if lk[1] == "스킬"]:
                del lim_used[lk]
            u_ = rnd.random()
            me.state["공명"] = 1 + sum(1 for q in SS["resonance"] if u_ < q)
            me.state["완전 공명"] = 1 + sum(1 for q in SS["resonance_abs"] if u_ < q)
            me.state["빈 가중치"] = max(0, (s.get("atk_weight") or 1) - SS["targets"])
            for e in evs:   # "이 스킬에서 소모할 [X]": 보유량과 이 스킬의 소모 상한 중 작은 값
                if e["who"] == "me" and e["op"] in ("use", "all"):
                    k_ = ("will", e["res"])
                    spent[k_] = spent.get(k_, 0) + (e["n"] if e["op"] == "use" else 99)
            for k_ in [k_ for k_ in spent if isinstance(k_, tuple)]:
                spent[k_] = min(spent[k_], me.get(k_[1], any(e["cnt"] for e in evs if e["res"] == k_[1])))
            fire(evs, "전투 시작", me, tg)
            me0 = Unit(caps, dual)   # 사용시 소모 전 상태 (소모 조건 판정용)
            me0.st, me0.sp = {k_: v_[:] for k_, v_ in me.st.items()}, me.sp
            fire(evs, "스킬 사용", me, tg)
            fire(pev, "스킬 사용", me, tg)
            fire(evs, "상시", me, tg)
            add = {"coin": 0.0, "final": 0.0, "base": 0.0, "clash": 0.0, "dmg": 0.0}
            coin_rules = {}
            for r in rules:
                if r["coin"] is not None:
                    coin_rules.setdefault(r["coin"], []).append(r)
                    continue
                if r["req"] == "win":
                    continue
                if "consume" in r:   # 소모는 같은 줄의 소모 이벤트가 이미 했다 (두 번 빼지 않는다)
                    k, cnt, n = r["consume"]
                    f = 1.0 if spent.get(k, 0) >= n else 0.0
                else:
                    f = judge(r, me0 if r["pre"] else me, tg)
                for k in add:
                    add[k] += r["mod"][k] * f
            for b in s["buffs"]:
                if b["when"] == "skill" and "OnUse" in b["script"]:
                    give_buff(b, C)
            db = def_bonus(deffx, me, s.get("slot") or "S3")
            sb = std_bonus(me, tg, s.get("atk_type_kr"))
            for k in ("final", "clash", "dmg"):
                db[k] += sb[k]
            db["lvl"] += sb["lvl"]
            for k in ("coin", "final", "base", "clash", "dmg"):
                add[k] += db[k]
            coins = s["coins"]
            base = s["base_power"] + add["base"] + add["final"]
            cpow = [c["power"] + add["coin"] for c in coins]
            neg = coins[0]["op"] != "ADD"
            my_n, en_n = len(coins), E["n"]
            won = True
            if s["can_clash"]:
                clashes += 1
                guard = 0
                while my_n > 0 and en_n > 0 and guard < 30:
                    guard += 1
                    p = heads_p(me.sp)
                    mine = base + add["clash"] + psv_pow
                    for i in range(len(coins) - my_n, len(coins)):
                        if rnd.random() < p:   # 앞면: 더하기 코인은 더하고, 빼기 코인은 뺀다
                            mine += cpow[i] if not neg else -abs(cpow[i])
                    his = E["base"] + sum(E["coin"] for _ in range(max(0, en_n - sb["para"])) if rnd.random() < 0.5) - sb["en"]
                    if mine > his:
                        en_n -= 1
                    elif his > mine:
                        my_n -= 1
                won = my_n > 0
                if won:
                    wins += 1
                    me.sp = min(45, me.sp + win_sp)
                    for b in s["buffs"]:
                        if "WinDuel" in b["script"]:
                            give_buff(b, C)
                    fire(evs, "합", me, tg, won=True)
                    fire(pev, "합", me, tg, won=True)
                else:
                    me.sp = max(-45, me.sp - 5)
                    lost += 1
                    hurt = True
                    for _ in range(en_n):
                        if tg.get("Laceration"):
                            tot_kw += tg.get("Laceration")
                            tg.tick("Laceration")
                    fire(pev, "피격·수비", me, tg)
            if won:
                p = heads_p(me.sp)
                power = base
                lvl = s.get("offense_correction", 0) or 0
                lvl += db["lvl"]
                lvlf = 1 + lvl / (abs(lvl) + 25)
                ru, rbon = reuse_for(s)

                def strike(i, power, head, re_):
                    """코인 한 번 적중: 피해, [적중시] 부여, 코인 적중 이벤트. re_ 는 재사용된 코인 ([재사용 적중시] 효과도 낸다)."""
                    nonlocal tot_dmg, tot_kw
                    cadd = 0.0
                    crit = rnd.random() < min(1.0, me.get("Breath") * 0.05)
                    for r in coin_rules.get(i, []):
                        if (r["req"] == "head" and not head) or (r["req"] == "crit" and not crit):
                            continue
                        f = (1.0 if me.get(r["consume"][0], r["consume"][1]) >= r["consume"][2] else 0.0) if "consume" in r else judge(r, me, tg)
                        cadd += r["mod"]["dmg"] * f + 0 * f
                    if re_:
                        cadd += sum(x for x, need_head, only_cond in rbon.get(i, []) if (head or not need_head) and (not only_cond or rnd.random() < rc_))
                    d = max(0, power) * lvlf * (1 + add["dmg"] + psv_dmg + cadd) * (1.2 if crit else 1.0)
                    if crit:
                        me.tick("Breath")
                    tot_dmg += d
                    for b in s["buffs"]:
                        if b["when"] != f"coin{i + 1}":
                            continue
                        sc = b["script"]
                        if ("Head" in sc and not head) or ("Critical" in sc and not crit) or (RU.reuse_only_buff(b) and not re_):
                            continue
                        give_buff(b, C)
                    fire(evs, "코인 적중", me, tg, coin=i, head=head, crit=crit)
                    fire(pev, "코인 적중", me, tg, head=head, crit=crit)
                    if tg.get("Burst"):
                        tot_kw += tg.get("Burst")
                        tg.tick("Burst")
                    if tg.get("Sinking"):
                        tot_kw += tg.get("Sinking")
                        tg.tick("Sinking")
                    return crit

                for i in range(len(coins) - my_n, len(coins)):
                    pre = power
                    head = rnd.random() < p
                    if head:
                        power += cpow[i] if not neg else -abs(cpow[i])
                    crit = strike(i, power, head, False)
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
                                g_, st_ = CD.value(r["spec"], me, tg, spent)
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
                            pw2 = pre + ((cpow[i] if not neg else -abs(cpow[i])) if h2 else 0)
                            last_c = strike(i, pw2, h2, True)
                            last_h, any_re = h2, True
                            reuses += 1
                if any("진동 폭발" in x for c in coins for x in c["desc_kr"]) and tg.get("Vibration"):
                    tot_kw += tg.get("Vibration") * 0.5
                    tg.tick("Vibration")
                fire(evs, "공격 종료", me, tg)
                fire(pev, "공격 종료", me, tg)
            for _ in range(E["n"]):
                if tg.get("Laceration"):
                    tot_kw += tg.get("Laceration")
                    tg.tick("Laceration")
            fire(evs, "턴 종료", me, tg)
            fire(pev, "턴 종료", me, tg)
            for k in [k for k in me.st if k in decay and (k in me.dual or k == "Charge")]:
                v = me.st[k]
                v[1] = max(0, v[1] - 1)
                if v[0] <= 0 and v[1] <= 0:
                    me.st.pop(k)
            if tg.get("Combustion"):
                tot_kw += tg.get("Combustion")
                tg.tick("Combustion")
            if me.sp <= -45:
                panic = True
            for u in (me, tg):
                for k in [k for k in u.st if k in ot]:
                    del u.st[k]
    n = trials * turns
    return {"sim_dmg": round(tot_dmg / n, 2), "sim_kw": round(tot_kw / n, 2), "sim_total": round((tot_dmg + tot_kw) / n, 2),
            "sim_clash": round(wins / clashes, 3) if clashes else None, "sim_unparsed": round(unp, 3),
            "sim_transform": round(transforms / n, 3), "sim_panic": round(panics / n, 3), "sim_shared": 1 if shared else 0,
            "sim_reuse": round(reuses / n, 3),
            "sim_reuse_rate": {k: round(v[1] / v[0], 3) for k, v in rrate.items() if v[0] >= 20},
            "sim_never": sorted([k for k, v in seen.items() if v[0] >= NEVER_MIN and v[1] == 0]
                                + [f"u|{k}" for k, v in rrate.items() if v[0] >= NEVER_MIN and v[1] == 0])}


def strip_lines(ident, pred):
    """설명문에서 pred 에 걸리는 줄을 뺀 사본 (효과 하나를 끄고 다시 돌려 그 효과의 몫을 재기 위해)."""
    j = copy.deepcopy(ident)
    for k in ("passives", "support_passives", "skills", "extra_skills", "defense_skills"):
        for x in j.get(k, []):
            x["desc_kr"] = "\n".join(l for l in x.get("desc_kr", "").split("\n") if not pred(l.strip()))
            for c in x.get("coins", []):
                c["desc_kr"] = ["\n".join(l2 for l2 in l.split("\n") if not pred(l2.strip())) for l in c.get("desc_kr", [])]
    return j


def coverage(ids, rows, defs, trials=60):
    """'점수에 반영되지 않은 효과'(audit.py 분류)마다 그 줄을 지우고 다시 돌려, 시뮬레이터가 그 효과를 실제로 쓰는지와 몫을 잰다.
    같은 시드라 효과를 안 쓰면 결과가 똑같이 나온다. d = 턴당 피해(직접+키워드) 중 그 효과의 몫, c = 합 승률 차이."""
    import audit
    texts = {i["id"]: " ".join(l for _, l in audit.lines_of(i)) for i in ids}
    tcount = {}
    for tx in texts.values():
        for t in set(re.findall(r"\[([^\]]+)\]", tx)):
            tcount[t] = tcount.get(t, 0) + 1
    out = {}
    for i in ids:
        r = rows.get(i["id"], {})
        full = run_identity(i, r, "boss", defs, seed=i["id"], trials=trials)
        if not full:
            continue
        own = {t for t in re.findall(r"\[([^\]]+)\]", texts[i["id"]]) if tcount[t] <= 10}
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


ID2NAME = {}   # 원본 버프 id(영문) -> 한국어 이름 (데이터의 buffs 는 영문 id, 설명문 조건은 한국어 이름)


def load_defs():
    defs = {}
    kr = os.path.join(ROOT, "sources", "story-data", "kr")
    if os.path.isdir(kr):
        for f in os.listdir(kr):
            if f.startswith("KR_Bufs"):
                try:
                    for b in json.load(open(os.path.join(kr, f), encoding="utf-8-sig")).get("dataList", []):
                        if b.get("name") and b.get("id"):
                            ID2NAME.setdefault(b["id"], b["name"])
                        if b.get("name") and b.get("desc"):
                            defs.setdefault(b["name"], re.sub(r"<[^>]+>", "", b["desc"]).replace("\n", " / "))
                except Exception:
                    pass
    return defs


def main():
    D = os.path.join(ROOT, "data")
    ids = json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))
    rows = {r["id"]: r for r in json.load(open(os.path.join(D, "metrics.json"), encoding="utf-8"))["identities"]}
    defs = load_defs()
    out = []
    for i in ids:
        r = rows.get(i["id"], {})
        b = run_identity(i, r, "boss", defs, seed=i["id"])
        if not b:
            continue
        if b["sim_never"]:
            NEVER[i["id"]] = set(b["sim_never"])
            b = {**run_identity(i, r, "boss", defs, seed=i["id"]), "sim_never": b["sim_never"]}
        st = run_identity(i, r, "strong", defs, seed=i["id"] + 1)
        out.append({"id": i["id"], "sinner": i["sinner_kr"], "title": i["title_kr"], **b,
                    "sim_clash_strong": st["sim_clash"], "rank_holistic": r.get("rank_holistic")})
    cov = coverage(ids, rows, defs)
    idx = {i["id"]: i for i in ids}
    for o in out:
        o["sim_cover"] = cov.get(o["id"], {})
        o["sim_need"] = keyword_need(idx[o["id"]], rows.get(o["id"], {}), defs)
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
    json.dump(out, open(os.path.join(D, "sim.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"[sim] 인격 {len(out)}개, 표준 적 2종, 시행 200회 x 8턴, 시뮬에서 한 번도 안 채워진 조건 {sum(len(v) for v in NEVER.values())}개 (인격 {len(NEVER)}명)")


if __name__ == "__main__":
    main()
