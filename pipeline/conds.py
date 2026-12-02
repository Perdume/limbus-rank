"""조건 해석 (2026-12-02 사용자 지시 "조건 해석 안된거 순차적으로 해결하도록 해").

설명문의 조건부 위력·피해량 줄에서 조건 부분을 읽어 시뮬레이터가 그때그때 판정할 수 있게 바꾼다.
1차: 자원 조건
  - "대상의 [화상]과 [출혈]의 합 6당", "자신의 [충전] 횟수와 대상의 [파열], [차원 균열]의 합 6당" (여러 자원의 합)
  - "[충전]당", "[해금] 단계 1당", "[참회]가 7 이상이면" (주어 없는 자원: 기본 키워드 5종은 대상, 나머지는 자신)
  - "자신의 [보존] 위력이 3 이상이면", "충전 횟수가 10 이상이면", "대상에게 못이 5 이상 있으면" (괄호 없는 자원 이름)
  - "대상에게 [A] 또는 [B]가 있으면", "자신에게 [우제트의 눈 [선봉]]이 있으면" (겹친 괄호), "[과열 연료] 상태면"
  - "소모한 [진동] 횟수 1당", "소모한 수치 5당", "소모값 7당" (이번 스킬에서 소모한 양)
  - "- 합 위력 +1" 처럼 '-' 줄은 바로 위 머리 줄("[불꽃나비의 관] 10당,")의 조건을 이어받는다
  - "이 스킬에서 소모할 [탄환] 1당": 이번 스킬이 앞으로 소모할 양 (보유량과 스킬의 소모 상한 중 작은 값)
  - 괄호 이름만 쓰면 위력, "[X] 횟수" 라고 쓰면 횟수 ([충전]·[보존] 처럼 횟수가 주인 자원도 설명문은 "[충전]당"=위력, "[충전] 횟수"=횟수 로 나눠 쓴다)
  - "([충전] + 5)만큼", "(소모한 [진동] x 2)만큼" 같은 계산식은 expr_value 로 그때그때 값을 낸다
2차: 상태 조건 (자원 이름이 '@'로 시작하는 항. 시뮬레이터가 Unit.state 와 Unit.get 으로 값을 준다)
  - 속도: "속도가 10 이상", "자신의 속도가 대상보다 3 이상 높으면", "대상의 속도가 자신보다 느리면, 대상과의 속도 차이 2 당"
  - 체력: "자신의 체력이 50% 미만", "대상의 체력이 50% 이상", "자신의 잃은 체력 20%당", "대상과 자신의 잃은 체력 합 2% 당"
  - "대상이 보유한 부정적인 효과 1개당", "대상의 부정적인 효과가 3개 이상"
  - 공명: "질투 공명이 4 이상", "질투 완전 공명 6 이상", "이 스킬을 포함한 공명당"
  - "이 스킬 공격 가중치보다 낮은 공격 대상 1당", "정신력이 -15 미만", "정신력이 최대", "이전 턴에 피해를 받지 않은 경우"
조건 하나 = (항 목록, 묶는 법, 비교, 기준값). 항 = (누구, 자원, 횟수인지).
누구: me, tg, used(이번 스킬에서 소모한 양), will(이번 스킬이 소모할 양). used·will 값은 시뮬레이터가 spent 에 넣어 준다 (will 은 ("will", 자원) 열쇠).
"""
import re

ENEMY_KW = {"Combustion", "Laceration", "Vibration", "Burst", "Sinking"}
KW_KR = {"출혈": "Laceration", "파열": "Burst", "진동": "Vibration", "화상": "Combustion", "침잠": "Sinking", "호흡": "Breath", "충전": "Charge"}
BARE_STD = ("방어 레벨 증가", "참격 취약", "관통 취약", "타격 취약", "신속", "광신", "취약", "마비", "속박", "못")
BR = r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]"
TAG_RE = re.compile(r"^\s*(?:-\s*)?(?:\[(?:[^\[\]\-]{0,12}시|사용전|연)\]\s*:?\s*)+")
MOD_AT = re.compile(r"(?:이 스킬의\s*|해당 코인의\s*|마지막 코인의\s*|추가로\s*)?(?:코인의?\s*|최종\s*|기본\s*|합\s*|스킬\s*)?(?:위력|피해량)\s*\+\s*\d")
SPLIT_RE = re.compile(r"(?<=면),\s*|(?<=때),\s*|(?<=경우),\s*|(?<=당),\s*|(?<=이고),?\s*|(?<=하여)(?<!초과하여),?\s*|(?<=하고),?\s*|(?<=되고),?\s*")
SUBJ = r"(메인 공격 대상|메인 타겟|메인 대상|대상과 자신|대상|자신|적(?=의|에게|이|가))(?:에게서|에게|의|이|가)?(?:\s*보유한)?"
CMP_RE = re.compile(
    r"(?:(?:이|가)\s*)?(?P<n1>\d+(?:\.\d+)?)?\s*(?:개|종류)?\s*(?P<cmp>이상|미만|초과|이하)\s*(?:있으면|이면|면|일 때|일 경우|인 경우)?"
    r"|-\s*(?P<n4>\d+)\s*\)?\s*만큼"
    r"|(?P<n2>\d+(?:\.\d+)?)?\s*(?:개)?\s*(?P<per>당|마다)"
    r"|(?:이|가)?\s*(?P<has>있으면|있을 경우|있는 경우|있을 때|보유하고 있으면|보유 중이면|보유한 경우|보유하면|상태면|상태이면|상태일 때)"
    r"|(?:이|가)\s*(?P<n3>\d+)\s*이면"
    r"|(?<=\])\s*(?P<is>이면|면)")


OPS = {"이상": "ge", "초과": "gt", "미만": "lt", "이하": "le"}
WHO = lambda w, d="me": "tg" if w and (w.startswith("대상") or w.startswith("메인")) else ("me" if w else d)
SPEED_VS = re.compile(r"(자신|대상|메인 타겟|메인 대상)의 속도가\s*(자신|대상)보다\s*(?:(\d+)\s*이상\s*)?(높으면|빠르면|낮으면|느리면)")
# "자신의 속도가 대상보다 높을수록 코인 위력 +1 (속도 차이 2당 코인 위력 +1. 최대 2)" -> "높으면, 속도 차이 2당 코인 위력 +1 (최대 2)"
SPEED_MORE = re.compile(r"(속도가\s*(?:자신|대상)보다)\s*(?:높을수록|빠를수록)\s*[^(]*\(\s*(속도 차이\s*\d+\s*당[^.)]*)\.\s*(최대\s*\d+%?)\s*\)")
SPEED_GAP = re.compile(r"속도 차이\s*(\d+)\s*당")
SPEED_ABS = re.compile(r"(?:(자신|대상|메인 타겟)의\s*)?속도가\s*(\d+)\s*(이상|미만|이하|초과)")
HP_PCT = re.compile(r"(?:(자신|대상|메인 타겟)의\s*|현재\s*)?체력이\s*(\d+)\s*%\s*(이상|미만|이하|초과)")
HP_LOST = re.compile(r"(대상과 자신|자신|대상)의 잃은 체력(?:\s*합)?\s*(\d+(?:\.\d+)?)\s*%\s*당")
NEG = re.compile(r"대상(?:이 보유한|의|에게 있는) 부정적인 효과(?:가)?\s*(\d+)\s*개\s*(당|이상)")
RESO = re.compile(r"(완전\s*)?공명(?:의 수)?\s*(?:이|가)?\s*(\d+)?\s*(당|이상)")
LOW_TG = re.compile(r"가중치보다 낮은 (?:공격 )?대상\s*1\s*당")
SP_CMP = re.compile(r"(?:(자신|대상|메인 타겟)의\s*)?정신력이\s*(-?\d+)\s*(이상|미만|이하|초과)")
SP_MAX = re.compile(r"(?:(자신|대상|메인 타겟)의\s*)?정신력이 최대")
NO_HURT = re.compile(r"이전 턴에 (?:체력 )?피해를 (?:받지 않은|입지 않은)")


def state_clause(seg):
    """상태 조건 하나 (속도·체력·부정 효과 수·공명·공격 대상 수·정신력·이전 턴 피격). 상태 조건이 아니면 None."""
    m = SPEED_VS.search(seg)
    if m:
        a, b = WHO(m.group(1)), WHO(m.group(2))
        if m.group(4) in ("낮으면", "느리면"):
            a, b = b, a
        return ([(a, "@속도", False), (b, "@속도", False)], "diff", "ge" if m.group(3) else "gt", float(m.group(3) or 0), 0.0)
    m = SPEED_GAP.search(seg)
    if m:   # "대상과의 속도 차이 2 당": 앞 조건이 '대상이 느리면'이라 자신 − 대상
        return ([("me", "@속도", False), ("tg", "@속도", False)], "diff", "per", float(m.group(1)), 0.0)
    m = SPEED_ABS.search(seg)
    if m:
        return ([(WHO(m.group(1)), "@속도", False)], "sum", OPS[m.group(3)], float(m.group(2)), 0.0)
    m = HP_LOST.search(seg)
    if m:
        ws = ["tg", "me"] if m.group(1) == "대상과 자신" else [WHO(m.group(1))]
        return ([(w, "@잃은 체력%", False) for w in ws], "sum", "per", float(m.group(2)), 0.0)
    m = HP_PCT.search(seg)
    if m:
        return ([(WHO(m.group(1)), "@체력%", False)], "sum", OPS[m.group(3)], float(m.group(2)), 0.0)
    m = NEG.search(seg)
    if m:
        return ([("tg", "@부정 효과", False)], "sum", "per" if m.group(2) == "당" else "ge", float(m.group(1)), 0.0)
    m = RESO.search(seg)
    if m and "공명" in seg:
        return ([("me", "@완전 공명" if m.group(1) else "@공명", False)], "sum", "per" if m.group(3) == "당" else "ge", float(m.group(2) or 1), 0.0)
    if LOW_TG.search(seg):
        return ([("me", "@빈 가중치", False)], "sum", "per", 1.0, 0.0)
    m = SP_CMP.search(seg) or SP_MAX.search(seg)
    if m:
        if WHO(m.group(1)) == "tg":
            return False   # 적의 정신력은 시뮬이 따로 세지 않는다
        if m.re is SP_MAX:
            return ([("me", "@정신력", False)], "sum", "ge", 45.0, -99.0)
        return ([("me", "@정신력", False)], "sum", OPS[m.group(3)], float(m.group(2)), -99.0)
    if NO_HURT.search(seg):
        return ([("me", "@지난 턴 피격", False)], "sum", "lt", 1.0, 0.0)
    return None


class Parser:
    """인격 하나의 자원 이름(괄호 없이 쓰인 것까지)을 알고 조건을 읽는다.
    names: 그 인격 설명문에 [괄호]로 나온 자원 이름. tg_res: 그 인격이 대상에게 부여하는 자원 (주어 없는 조건의 기본 대상)."""

    def __init__(self, names=(), tg_res=(), cnt_default=()):
        self.tg_res = set(tg_res)
        self.cnt_default = set(cnt_default)
        bare = sorted({n for n in list(KW_KR) + list(BARE_STD) + [n for n in names if len(n) >= 2 and not re.search(r"[\[\]()]", n)]},
                      key=len, reverse=True)
        alt = "|".join(re.escape(n) for n in bare)
        self.tok = re.compile(
            rf"(?P<subj>{SUBJ})|(?P<used>소모한|소모할|소모된)|(?P<br>{BR})|(?P<val>수치|소모값)"
            + (rf"|(?P<bare>(?<![\w\[])(?:{alt})(?![\w\]]))" if alt else ""))

    def terms(self, seg, ctx_res=None):
        out, who, used, last = [], None, False, ctx_res
        for m in self.tok.finditer(seg):
            g = m.lastgroup
            if g == "subj":
                s = m.group("subj")
                who = None if s.startswith("대상과 자신") else ("me" if s.startswith("자신") else "tg")
                continue
            if g == "used":
                used = "will" if m.group("used") == "소모할" else "used"
                continue
            if g in ("br", "bare"):
                res = (m.group("br")[1:-1] if g == "br" else m.group("bare")).strip()
                last = res
            elif g == "val":
                if not last:
                    return None
                res = last
                used = used or ("used" if m.group("val") == "소모값" else False)
            after = seg[m.end():m.end() + 6]
            k = KW_KR.get(res, res)
            cnt = bool(re.match(r"\s*횟수", after)) or (k in self.cnt_default and not re.match(r"\s*위력", after))
            w = used or (who or ("tg" if k in ENEMY_KW or k in self.tg_res else "me"))
            out.append((w, KW_KR.get(res, res), cnt))
            used = False
        return out

    def expr_value(self, expr, me, tg, spent=None):
        """"([충전] + 5)", "소모한 [진동]x2", "자신의 [보존] 위력 x 3" 같은 계산식의 값 (못 읽으면 None)."""
        out, pos, who, used, start = [], 0, None, False, None
        for m in self.tok.finditer(expr):
            g = m.lastgroup
            if g == "val":
                return None
            if g in ("subj", "used"):
                start = m.start() if start is None else start
                if g == "subj":
                    who = "me" if m.group("subj").startswith("자신") else "tg"
                else:
                    used = "will" if m.group("used") == "소모할" else "used"
                continue
            res = (m.group("br")[1:-1] if g == "br" else m.group("bare")).strip()
            k = KW_KR.get(res, res)
            mm = re.match(r"\s*(위력|횟수)", expr[m.end():])
            cnt = bool(mm and mm.group(1) == "횟수")
            w = used or who or ("tg" if k in ENEMY_KW or k in self.tg_res else "me")
            out += [expr[pos:start if start is not None else m.start()], str(_amount((w, k, cnt), me, tg, spent))]
            pos = m.end() + (mm.end() if mm else 0)
            who, used, start = None, False, None
        s = re.sub(r"[xX×]", "*", "".join(out + [expr[pos:]]))
        if not re.fullmatch(r"[\d\s+\-*/().]+", s):
            return None
        try:
            return max(0, int(eval(s, {"__builtins__": {}})))   # 숫자와 사칙연산만 남은 식
        except (SyntaxError, ZeroDivisionError):
            return None

    def clause(self, seg, ctx_res=None):
        """조건 하나: (항, 묶는 법, 비교, 기준값). 조건이 없으면 None, 읽지 못하면 False."""
        st = state_clause(seg)
        if st is not None:
            return st
        ms = list(CMP_RE.finditer(seg))
        if not ms:
            return None
        m = ms[-1]
        if m.group("cmp"):
            op, n = {"이상": "ge", "초과": "gt", "미만": "lt", "이하": "le"}[m.group("cmp")], float(m.group("n1") or 1)
        elif m.group("n4"):
            op, n = "minus", float(m.group("n4"))   # "([X] - 1)만큼": X − 1 번
        elif m.group("per"):
            op, n = "per", float(m.group("n2") or 1)
        elif m.group("has") or m.group("is"):
            op, n = "has", 1.0
        else:
            op, n = "ge", float(m.group("n3"))
        head = seg[:m.start()]
        if re.search(r"속도|체력|정신력|공명|부정적인 효과|가중치|(?<!메인 )공격 대상|피해를 받|보호막|다음 스킬|패닉|생존한|\d+/\d+", head):
            return False   # 위 state_clause 가 못 읽은 상태 조건
        ts = self.terms(head, ctx_res)
        if not ts:
            return False
        agg = "max" if "또는" in head else ("sum" if ("합" in head or "+" in head or len(ts) == 1) else "min")
        off = re.search(r"(\d+)\s*초과하여", head)   # "10 초과하여 소모한 [충전] 1당": 10 을 넘긴 몫만
        return (ts, agg, op, n, float(off.group(1)) if off else 0.0)

    def parse(self, line, header=None):
        """줄의 조건 전체: {"gates": [...], "per": 조건|None}. 조건이 없으면 None, 일부라도 못 읽으면 False."""
        dash = line.lstrip().startswith("-")
        text = TAG_RE.sub("", line.lstrip().lstrip("-")).replace("대상(본체)", "대상")
        text = SPEED_MORE.sub(r"\1 높으면, \2 (\3)", text)
        if header:
            header = header.replace("대상(본체)", "대상")
        ctx_res = None
        pre = []
        if header and dash:
            h = TAG_RE.sub("", header.lstrip().lstrip("-"))
            if not MOD_AT.search(h):
                pre = [x for x in SPLIT_RE.split(h) if x.strip()]
            hb = re.findall(BR, h)
            ctx_res = hb[-1] if hb else None
        mm = MOD_AT.search(text)
        cond = text[:mm.start()] if mm else text
        segs = pre + [x for x in SPLIT_RE.split(cond) if x.strip()]
        gates, per = [], None
        for seg in segs:
            c = self.clause(seg, ctx_res)
            if c is None:
                continue
            if c is False:
                return False
            if c[2] in ("per", "minus"):
                if per is not None:
                    return False
                per = c
            else:
                gates.append(c)
            ctx_res = c[0][-1][1] if c[0] else ctx_res
        if not gates and per is None:
            return None
        return {"gates": gates, "per": per}


def _amount(t, me, tg, spent):
    who, res, cnt = t
    if who == "used":
        return (spent or {}).get(res, 0)
    if who == "will":
        return (spent or {}).get(("will", res), 0)
    return (me if who == "me" else tg).get(res, cnt)


AGG = {"sum": sum, "max": max, "min": min, "diff": lambda v: v[0] - sum(v[1:])}


def _agg(c, me, tg, spent):
    vals = [_amount(t, me, tg, spent) for t in c[0]]
    off = c[4] if len(c) > 4 else 0
    if off < 0:   # 정신력처럼 음수가 되는 값: 자르지 않는다 (off 는 표식)
        return AGG[c[1]](vals)
    return max(0, AGG[c[1]](vals) - off)


def value(spec, me, tg, spent=None):
    """(조건이 채워진 정도 0/1, '당' 단계 수 또는 None)."""
    g = 1.0
    for c in spec["gates"]:
        v, op, n = _agg(c, me, tg, spent), c[2], c[3]
        ok = {"ge": v >= n, "gt": v > n, "lt": v < n, "le": v <= n, "has": v > 0}[op]
        if not ok:
            g = 0.0
            break
    steps = None
    if spec["per"]:
        v = _agg(spec["per"], me, tg, spent)
        steps = int(max(0, v - spec["per"][3])) if spec["per"][2] == "minus" else int(v // spec["per"][3])
    return g, steps
