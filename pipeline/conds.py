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
  - "대상이 이번 턴에 피해를 받은 상태면" (팀원이 먼저 공격했는가), "조작 패널에서 다음 스킬이 타격 스킬이면" (팀 스킬 공격 유형 분포)
조건 하나 = (항 목록, 묶는 법, 비교, 기준값). 항 = (누구, 자원, 횟수인지).
누구: me, tg, used(이번 스킬에서 소모한 양), will(이번 스킬이 소모할 양). used·will 값은 시뮬레이터가 spent 에 넣어 준다 (will 은 ("will", 자원) 열쇠).
"""
import re

ENEMY_KW = {"Combustion", "Laceration", "Vibration", "Burst", "Sinking"}
KW_KR = {"출혈": "Laceration", "파열": "Burst", "진동": "Vibration", "화상": "Combustion", "침잠": "Sinking", "호흡": "Breath", "충전": "Charge"}
BARE_STD = ("방어 레벨 증가", "참격 취약", "관통 취약", "타격 취약", "신속", "광신", "취약", "마비", "속박", "못")
BR = r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]"
TAG_RE = re.compile(r"^\s*(?:-\s*)?(?:\[(?:[^\[\]\-]{0,12}시|사용전|연|공격 시작 전|피격 직전|공격 종료 후)\]\s*:?\s*)+")
MOD_AT = re.compile(r"(?:이 스킬의\s*|해당 코인의\s*|마지막 코인의\s*|추가로\s*)?(?:코인의?\s*|최종\s*|기본\s*|합\s*|스킬\s*)?(?:위력|피해량)\s*\+\s*\d")
OR_SPLIT = re.compile(r"(?<=거나),?\s*|\s*‖\s*")
SPLIT_RE = re.compile(r"(?<=면),\s*|(?<=상태로)\s+|(?<=상태에서)\s+|(?<=때),\s*|(?<=경우),\s*|(?<=(?<!해)당),\s*|(?<=이고),?\s*|(?<=아니고),?\s*|(?<=없고),?\s*|(?<=있고),?\s*|(?<=하여)(?<!초과하여),?\s*|(?<=하고),?\s*|(?<=되고),?\s*")
SUBJ = r"(메인 공격 대상|메인 타겟|메인 대상|대상과 자신|해당 슬롯|대상|자신|적(?=의|에게|이|가))(?:에게서|에게|의|이|가)?(?:\s*보유한)?"
CMP_RE = re.compile(
    r"(?:(?:이|가)\s*)?(?P<n1>\d+(?:\.\d+)?)?\s*(?:개|종류|발)?\s*(?:을|를)?\s*(?P<cmp>이상|미만|초과|이하)\s*(?:있으면|이면|면|일 때|일 경우|인 경우)?"
    r"|-\s*(?P<n4>\d+)\s*\)?\s*만큼"
    r"|(?P<n2>\d+(?:\.\d+)?)?\s*(?:개|종류)?\s*(?P<per>(?<!해)당|마다)"
    r"|(?:이|가)?\s*(?P<no>없으면|없다면|없거나|없을 경우|없는 경우|상태가 아니면|상태가 아니고|없고|보유하지 않(?:았으면|으면|았다면|는다면))"
    r"|(?:이|가|을|를)?\s*(?P<has>있으면|있다면|있거나|있고|있을 경우|있는 경우|있을 때|보유하고 있으면|보유하고 있다면|보유 중이면|보유한 경우|보유하면|보유했다면"
    r"|보유한 상태(?:로|에서|라면|이면)|있는 상태(?:로|에서|라면|이면)|상태면|상태이면|상태일 때|새겨졌으면|새겨져 있으면|새겨진 경우)"
    r"|(?:이|가)\s*(?P<n3>\d+)\s*이면"
    r"|(?:이|가)\s*(?P<n5>\d+)\s*일\s*(?:경우|때)"
    r"|(?<=\])\s*(?P<is>이면|면)")


# "[연] 쐐기 사무소 해결사 싱클레어의 스킬과 공명 시 아래 효과 발동": 짝 인격과의 공명 = 공명 수 2 이상으로 본다
PAIR_RESO = re.compile(r"(?:\[연\]\s*)?[^,\[\]]*?의\s*스킬과\s*공명\s*시,?(?:\s*아래 효과 발동)?")

OPS = {"이상": "ge", "초과": "gt", "미만": "lt", "이하": "le"}
WHO = lambda w, d="me": "tg" if w and (w.startswith("대상") or w.startswith("메인")) else ("me" if w else d)
SPEED_VS = re.compile(r"(자신|대상|메인 타겟|메인 대상)의 속도가\s*(자신|대상)보다\s*(?:(\d+)\s*이상\s*)?"
                      r"(높으면|빠르면|낮으면|느리면|높은 경우|빠른 경우|낮은 경우|느린 경우|높다면|빠르다면|낮다면|느리다면|높을 때|빠를 때|낮을 때|느릴 때|높거나|빠르거나|낮거나|느리거나)")
# "대상보다 속도가 3 이상 빠르면" (주어 없음 = 자신), "자신보다 속도가 느리면" (주어 없음 = 대상)
SPEED_VS2 = re.compile(r"(?:(자신|대상|메인 타겟|메인 대상)(?:이|은|는|의)\s*)?(자신|대상)보다\s*속도가\s*(?:(\d+)\s*이상\s*)?"
                       r"(높으면|빠르면|낮으면|느리면|높을 때|빠를 때|높은 경우|빠른 경우|낮은 경우|느린 경우|높다면|빠르다면|낮다면|느리다면|높거나|빠르거나|낮거나|느리거나)")
# "자신의 속도가 대상보다 높을수록 코인 위력 +1 (속도 차이 2당 코인 위력 +1. 최대 2)" -> "높으면, 속도 차이 2당 코인 위력 +1 (최대 2)"
SPEED_MORE = re.compile(r"(속도가\s*(?:자신|대상)보다)\s*(?:높을수록|빠를수록)\s*[^(]*\(\s*(속도 차이\s*\d+\s*당[^.)]*)\.\s*(최대\s*\d+%?)\s*\)")
SPEED_GAP = re.compile(r"속도 차이\s*(\d+)\s*당")
SPEED_ABS = re.compile(r"(?:(자신|대상|메인 타겟)의\s*)?속도가\s*(\d+)\s*(이상|미만|이하|초과)")
# "대상의 현재 체력이 50% 이하면": 전에는 '현재' 에서 다시 잡혀 자신 체력으로 읽혔다 (2026-12-07)
HP_PCT = re.compile(r"(?:(자신|대상|메인 타겟)의\s*)?(?:현재\s*)?체력이\s*(\d+)\s*%\s*(이상|미만|이하|초과)")
HP_LOST = re.compile(r"(?:(대상과 자신|자신|대상)의\s*)?잃은 체력(?:\s*합)?\s*(\d+(?:\.\d+)?)\s*%\s*당")   # 주어 없으면 자신
NEG = re.compile(r"(?:메인 )?(?:대상|타겟)(?:이 보유한|의|에게 있는) 부정적인 효과(?:가)?\s*(\d+)\s*개\s*(당|이상)")
RESO = re.compile(r"(완전\s*)?공명(?:의)?\s*(?:수|개수)?\s*(?:이|가)?\s*(\d+)?\s*(당|이상)")
LOW_TG = re.compile(r"가중치보다 낮은 (?:공격 )?대상\s*1\s*당")
TG_CNT = re.compile(r"(?<!낮은 )공격 대상(?:의 수)?(?:이|가)\s*(\d+)\s*(?:명|개)?\s*(이상|이하|초과|미만)?\s*(?:이면|면|일 때|인 경우)")
SP_CMP = re.compile(r"(?:(자신|대상|메인 타겟)의\s*)?(?:현재\s*)?정신력이\s*(-?\d+)\s*(이상|미만|이하|초과)")
SP_MAX = re.compile(r"(?:(자신|대상|메인 타겟)의\s*)?정신력이 최대")
NO_HURT = re.compile(r"이전 턴에 (?:체력 )?피해를 (?:받지 않은|입지 않은)")
HIT_NOW = re.compile(r"대상이 이번 턴에\s*(?:공격으로\s*)?피해를\s*(받은|받았|받지 않|입은|입었|입지 않)")
NEXT_SKILL = re.compile(r"다음 스킬이\s*(참격|관통|타격)\s*스킬이면")
STAGGER = re.compile(r"대상이\s*(?:흐트러짐\s*상태|흐트러진\s*상태|흐트러졌으)")
# "합 횟수 1 당", "합 진행 횟수 3 이상": 이번 스킬의 합 진행 횟수 (시뮬이 합 뒤에 me.state["합 횟수"] 로 넣는다, 2026-12-07)
CLASH_N = re.compile(r"합\s*(?:진행\s*)?횟수\s*(\d+)?\s*(?:회\s*)?(당|이상|초과)")
ENEMY_TYPE = re.compile(r"대상이\s*<[^<>]+>(?:\s*(?:,|또는|이나)\s*<[^<>]+>)*\s*(?:이)?(?:면|일 때|인 경우)")


def state_clause(seg):
    """상태 조건 하나 (속도·체력·부정 효과 수·공명·공격 대상 수·정신력·이전 턴 피격). 상태 조건이 아니면 None."""
    m = SPEED_VS.search(seg)
    if m:
        a, b = WHO(m.group(1)), WHO(m.group(2))
        if m.group(4)[:1] in ("낮", "느"):
            a, b = b, a
        return ([(a, "@속도", False), (b, "@속도", False)], "diff", "ge" if m.group(3) else "gt", float(m.group(3) or 0), 0.0)
    m = SPEED_VS2.search(seg)
    if m:
        b = WHO(m.group(2))
        a = WHO(m.group(1)) if m.group(1) else ("me" if b == "tg" else "tg")
        if m.group(4)[:1] in ("낮", "느"):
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
    m = TG_CNT.search(seg)
    if m:   # "공격 대상이 1이면": 보스 한 부위 (sim_state.targets)
        return ([("me", "@공격 대상", False)], "sum", OPS.get(m.group(2) or "", "eq"), float(m.group(1)), 0.0)
    if LOW_TG.search(seg):
        return ([("me", "@빈 가중치", False)], "sum", "per", 1.0, 0.0)
    m = SP_CMP.search(seg) or SP_MAX.search(seg)
    if m:
        if WHO(m.group(1)) == "tg" or re.match(r"\s*(?:\S+\s*)?인\s*(?:대상|적|타겟)", seg[m.end():]):
            return False   # 적의 정신력은 시뮬이 따로 세지 않는다. "정신력이 0 미만인 대상과 합 진행 시" (11108) 도 대상 것 (2026-12-11)
        if m.re is SP_MAX:
            return ([("me", "@정신력", False)], "sum", "ge", 45.0, -99.0)
        return ([("me", "@정신력", False)], "sum", OPS[m.group(3)], float(m.group(2)), -99.0)
    if NO_HURT.search(seg):
        return ([("me", "@지난 턴 피격", False)], "sum", "lt", 1.0, 0.0)
    m = HIT_NOW.search(seg)
    if m:   # "대상이 이번 턴에 피해를 받은 상태면": 팀원이 먼저 공격했는가 (시뮬이 속도 순으로 정한다)
        return ([("tg", "@이번 턴 피격", False)], "sum", "lt" if "않" in m.group(1) else "ge", 1.0, 0.0)
    if STAGGER.search(seg):   # "대상이 흐트러짐 상태면": 보스 흐트러짐 모형(sim.py, sim_state.boss_stagger_gap)이 문턱을 넘긴 턴과 그 다음 턴
        return ([("tg", "@흐트러짐", False)], "sum", "ge", 1.0, 0.0)
    if ENEMY_TYPE.search(seg):   # "대상이 <혈귀>, <피주머니>면": 표준 적은 해당 종류가 아니다 (늘 0, '한 번도 안 채워짐' 처리에서 뺌)
        return ([("tg", "@적 종류", False)], "sum", "ge", 1.0, 0.0)
    m = CLASH_N.search(seg)
    if m:
        return ([("me", "@합 횟수", False)], "sum", "per" if m.group(2) == "당" else OPS[m.group(2)], float(m.group(1) or 1), 0.0)
    m = NEXT_SKILL.search(seg)
    if m:   # "조작 패널에서 다음 스킬이 타격 스킬이면": 팀 스킬 공격 유형 분포에서 뽑은 값
        return ([("me", "@다음 스킬 " + m.group(1), False)], "sum", "ge", 1.0, 0.0)
    return None


TAG_WORD = re.compile(r"사용|적중|시작|종료|승리|패배|성공|피격|처치|사망|등장|발동|공격|직전")


def tag_name(n):
    """괄호 안 이름이 시점 태그인가 ("[전투 종료 시]", "[사용시]", "[크리티컬 적중 시]"): 자원이 아니다.
    인격 설명문에 이 태그가 있으면 괄호 없이 쓴 "전투 종료 시 자신의 [호흡] 위력이 10 이상이면" 의 앞머리를 자원 항으로 읽어
    조건 전체가 '해석 못 함'(절반)이 되었다 (2026-12-11 Gemini 대조, 10208 10316 10609 10814 11017 11111). [주시]·[화살 - 시] 같은 자원은 남긴다."""
    return bool(TAG_RE.fullmatch(f"[{n}]")) and bool(TAG_WORD.search(n))


class Parser:
    """인격 하나의 자원 이름(괄호 없이 쓰인 것까지)을 알고 조건을 읽는다.
    names: 그 인격 설명문에 [괄호]로 나온 자원 이름. tg_res: 그 인격이 대상에게 부여하는 자원 (주어 없는 조건의 기본 대상)."""

    def __init__(self, names=(), tg_res=(), cnt_default=()):
        self.tg_res = set(tg_res)
        self.cnt_default = set(cnt_default)
        names = [n for n in names if not tag_name(n)]
        bare = sorted({n for n in list(KW_KR) + list(BARE_STD) + [n for n in names if len(n) >= 2 and not re.search(r"[\[\]()]", n)]},
                      key=len, reverse=True)
        alt = "|".join(re.escape(n) for n in bare)
        # 계열 이름: "[찢긴 색채 [루주]]", "[찢긴 색채 [블뢰]]" -> 괄호 없는 "찢긴 색채" 는 그 자원 전부
        fam = {}
        for n in names:
            mf = re.match(r"^(.+?)\s*(?:\[[^\[\]]+\]|【[^】]+】)$", n)
            if mf:
                fam.setdefault(mf.group(1).strip(), []).append(n)
        self.fam = {k: v for k, v in fam.items() if len(v) >= 2}
        falt = "|".join(re.escape(n) for n in sorted(self.fam, key=len, reverse=True))
        self.tok = re.compile(
            rf"(?P<subj>{SUBJ})|(?P<used>소모한|소모할|소모된)|(?P<br>{BR})|(?P<val>수치|소모값)"
            + (rf"|(?P<fam>(?<![\w\[])(?:{falt})(?!\s*[\[【\w]))" if falt else "")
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
            if g == "fam":
                w = used or who or "me"
                if all(n_ in self.tg_res for n_ in self.fam[m.group("fam")]):
                    w = used or who or "tg"
                out += [(w, n_, False) for n_ in self.fam[m.group("fam")]]
                used = False
                continue
            if g in ("br", "bare"):
                res = (m.group("br")[1:-1] if g == "br" else m.group("bare")).strip()
                last = res
            elif g == "val":
                if re.search(r"\]\s*$", seg[:m.start()]) and out:
                    continue   # "[화상] 수치 1당": 바로 앞 괄호 이름의 수치 (두 번 세지 않는다, 2026-12-07)
                if not last:
                    return None
                res = last
                used = used or ("used" if m.group("val") == "소모값" else False)
            after = seg[m.end():m.end() + 6]
            k = KW_KR.get(res, res)
            cnt = bool(re.match(r"\s*횟수", after)) or (k in self.cnt_default and not re.match(r"\s*위력", after))
            w = used or (who or ("tg" if k in ENEMY_KW or k in self.tg_res else "me"))
            out.append((w, KW_KR.get(res, res), cnt))
            if not re.match(r"\s*(?:,|과|와|및)\s*\[", seg[m.end():]):
                used = False   # "소모한 [적안], [참회]당": 목록이 이어지면 '소모한'도 이어 적용
        return out

    def expr_value(self, expr, me, tg, spent=None):
        """"([충전] + 5)", "소모한 [진동]x2", "자신의 [보존] 위력 x 3" 같은 계산식의 값 (못 읽으면 None)."""
        if " 또는 " in expr:   # "[A]//5*1 또는 대상의 [B]//5*1": 둘 중 큰 값 (sim.amount_refs 의 "A 5 또는 B 5당", 2026-12-11)
            vs_ = [self.expr_value(x_, me, tg, spent) for x_ in expr.split(" 또는 ")]
            return None if any(v_ is None for v_ in vs_) else max(vs_)
        out, pos, who, used, start = [], 0, None, False, None
        # "대상과의 속도 차이" = 자신 속도 − 대상 속도 (0 아래는 0)
        expr = re.sub(r"(?:대상과의\s*)?속도\s*차이", lambda _m: str(max(0, me.get("@속도") - tg.get("@속도"))), expr)
        expr = re.sub(r"(\])\s*수치", r"\1", expr)   # "[코트] 수치" = [코트]
        expr = re.sub(r"이 스킬의\s*(?:최종\s*)?위력", lambda _m: str(me.get("@스킬 위력")), expr)   # 적중 시점까지 쌓인 이 스킬 위력 (시뮬 strike 가 넣는다)
        expr = re.sub(r"(?:[가-힣]+\s*)?(완전\s*)?공명\s*(?:의\s*)?수", lambda _m: str(me.get("@완전 공명" if _m.group(1) else "@공명")), expr)
        expr = re.sub(r"합\s*(?:진행\s*)?횟수", lambda _m: str(me.get("@합 횟수")), expr)   # "[합 승리시] 합 횟수만큼 [호흡]을 얻음"
        # "대상의 [화상]과 [출혈]의 합" -> "대상의 [화상] + 대상의 [출혈]"
        expr = re.sub(r"((?:대상|자신)의\s*)?(\[[^\[\]]+\](?:\s*(?:위력|횟수))?)\s*(?:과|와)\s*(\[[^\[\]]+\](?:\s*(?:위력|횟수))?)\s*(?:의\s*)?합",
                      lambda m_: f"({m_.group(1) or ''}{m_.group(2)} + {m_.group(1) or ''}{m_.group(3)})", expr)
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
        elif m.group("no"):
            op, n = "lt", 1.0   # "[X]가 없으면", "[X] 상태가 아니면"
        elif m.group("n5"):
            op, n = ("eq", float(m.group("n5"))) if float(m.group("n5")) > 0 else ("lt", 1.0)   # "[지키는 검]이 5일 경우": 같을 때
        else:
            op, n = ("ge", float(m.group("n3"))) if float(m.group("n3")) > 0 else ("lt", 1.0)   # "[X]이 0이면" = 없으면
        head = seg[:m.start()]
        if re.search(r"속도|체력|정신력|공명|부정적인 효과|가중치|(?<!메인 )공격 대상|피해를 받|보호막|다음 스킬|패닉|생존한|\d+/\d+", head):
            return False   # 위 state_clause 가 못 읽은 상태 조건
        ts = self.terms(head, ctx_res)
        if not ts:
            return False
        agg = "nz" if "종류" in m.group(0) else "max" if ("또는" in head or "거나" in head or re.search(r"\]\s*(?:이나|나)\s", head)) else \
            ("sum" if ("합" in head or "+" in head or len(ts) == 1 or (op == "per" and "각각" not in head)) else "min")   # "[A], [B]당" = 합 1당
        # "10 초과하여 소모한 [충전] 1당", "자신의 20을 초과하는 [호흡] 위력 1당": N 을 넘긴 몫만 (2026-12-11, 뒤 꼴 추가)
        off = re.search(r"(\d+)\s*(?:을|를)?\s*초과(?:하여|하는)", head)
        if agg == "max" and op == "per":
            # "[딜리버리 캐리어] 10 또는 대상의 [파열] 6당": 항마다 '당' 수가 다르다. 앞 항을 뒤 수에 맞게 늘려 max 단계가
            # max(A//10, B//6) 가 되게 한다 (전에는 둘 다 6당, 2026-12-11 Gemini 대조 로쟈)
            nums = re.findall(r"\]\s*(?:위력|횟수)?\s*(\d+)\s*(?:또는|이나|,)", head)
            if nums and len(nums) == len(ts) - 1 and all(float(x) > 0 for x in nums):
                return (ts, agg, op, n, float(off.group(1)) if off else 0.0, [n / float(x) for x in nums] + [1.0])
        return (ts, agg, op, n, float(off.group(1)) if off else 0.0)

    def parse(self, line, header=None):
        """줄의 조건 전체: {"gates": [...], "per": 조건|None}. 조건이 없으면 None, 일부라도 못 읽으면 False."""
        dash = line.lstrip().startswith("-")
        # "적(본체)의 체력이 20% 이하면", "적(본체)의 잃은 체력 20%당": 보스 한 명 모형에서 적(본체) = 대상 (2026-12-11 Gemini 대조, 전에는 주어 없음으로 보고 자신 체력으로 읽었다)
        text = TAG_RE.sub("", line.lstrip().lstrip("-")).replace("대상(본체)", "대상").replace("적(본체)", "대상")
        text = re.sub(r"모든 공격 대상(?:의|에게 부여된)", "대상의", text)   # 공격 대상 1 (보스 한 부위) 모형
        text = re.sub(r"(\d)\s*면(?=[\s,]|$)", r"\1이면", text)   # "[경혈 갑주]가 5면" -> "5이면"
        text = _two_th(text)
        text = SPEED_MORE.sub(r"\1 높으면, \2 (\3)", text)
        # "[눈물 벼리기]를 보유하였거나 이 코인에서 소모하였다면" -> 있거나, 이번 스킬에서 소모한 양이 1 이상이면
        text = re.sub(r"(\[(?:[^\[\]]|\[[^\[\]]*\])+\])\s*(?:을|를)\s*보유(?:하였|했|하고 있)거나\s*(?:이 (?:코인|스킬)에서\s*)?소모(?:하였|했)(?:다면|으면)",
                      lambda m_: f"{m_.group(1)}이 있거나 소모한 {m_.group(1)}이 1 이상이면", text)
        # "이 코인 효과로 [작열 추진탄]을 소모하였다면", "이 스킬에서 [X]를 3개 소모했으면" -> 이번 스킬에서 소모한 양
        # "스킬 사용시 [충전] 횟수를 15 소모하였으면", "[충전] 횟수를 10 이상 소모했다면", "스킬 사용 시 [진동] 횟수를 소모했으면" -> 소모한 횟수
        # (전에는 '횟수'·수량이 있으면 못 읽어 조건 없이 늘 켰다, 2026-12-11 Gemini 대조: 10105·10106·10609·10909·11110)
        text = re.sub(r"(?:이 (?:코인|스킬)(?: 효과로|에서|으로)\s*|스킬\s*사용\s*시\s*)?(\[(?:[^\[\]]|\[[^\[\]]*\])+\])(\s*횟수)?\s*(?:을|를)?\s*(?:(\d+)\s*(?:개\s*)?(?:이상\s*)?)?소모(?:하였|했)(?:다면|으면)",
                      lambda m_: f"소모한 {m_.group(1)}{m_.group(2) or ''}이 {m_.group(3) or 1} 이상이면", text)
        if header:
            header = _two_th(header.replace("대상(본체)", "대상").replace("적(본체)", "대상"))   # 머리 줄의 범위·문턱 둘도 둘 다 이어받게 (5차)
            header = re.sub(r"\s*\(턴\s*당\s*(?:최대\s*)?\d+\s*회\)", "", PAIR_RESO.sub("공명 수 2 이상이면,", header))
        text = re.sub(r"\s*\(턴\s*당\s*(?:최대\s*)?\d+\s*회\)", "", PAIR_RESO.sub("공명 수 2 이상이면,", text))
        if header and dash:   # "자신의 속도가 대상보다 높으면," 아래 "- 대상보다 2 이상 높으면": 주어·속도를 머리 줄에서 잇는다
            hs_ = re.search(r"(자신|대상)의 속도가\s*(자신|대상)보다", header)
            if hs_:
                text = re.sub(rf"^\s*{hs_.group(2)}보다\s*(\d+)\s*이상", lambda m_: f"{hs_.group(1)}의 속도가 {hs_.group(2)}보다 {m_.group(1)} 이상", text)
        ctx_res = None
        pre = []
        if header and dash:
            h = TAG_RE.sub("", header.lstrip().lstrip("-"))
            if not MOD_AT.search(h):
                pre = [x for x in SPLIT_RE.split(h) if x.strip()]
            elif re.search(r"이 효과가\s*발동(?:되었|했|하였)다면|이 효과가\s*발동했으면", text):
                pre = [x for x in SPLIT_RE.split(h[:MOD_AT.search(h).start()]) if x.strip()]   # 머리 줄 효과의 조건을 그대로
            hb = re.findall(BR, h)
            ctx_res = hb[-1] if hb else None
        mm = MOD_AT.search(text)
        cond = text[:mm.start()] if mm else text
        segs = pre + [x for x in SPLIT_RE.split(cond) if x.strip()]
        gates, per = [], None
        for seg in segs:
            if OR_SPLIT.search(seg):   # "A거나 B이면", "아래 조건 중 하나라도 만족 시" (‖ 로 이은 갈래): 갈래 중 하나만 채워져도
                brs = []
                for b_ in [x for x in OR_SPLIT.split(seg) if x.strip()]:
                    c_ = self.clause(b_, ctx_res)
                    if c_ is False:
                        return False
                    if c_ is not None:
                        brs.append([c_])
                if len(brs) > 1:
                    gates.append(([t for b_ in brs for g_ in b_ for t in g_[0]], "any", "any", brs, 0.0))
                    continue
                if brs:
                    gates.append(brs[0][0])
                    continue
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


_PT = r"(?:자신의\s*|대상의\s*)?\[(?:[^\[\]]|\[[^\[\]]*\])+\](?:\s*(?:위력|횟수))?"
PAIR_TH = re.compile(rf"({_PT})\s*(이|가)\s*(\d+),\s*({_PT})\s*(이|가)\s*(\d+)\s*(이상|초과|미만|이하)(?=이면|면)")



def _two_th(text):
    """문턱 둘을 조건 둘로. 범위 "[충전] 횟수가 7 이상, 15 미만이면" -> "[충전] 횟수가 7 이상이면, [충전] 횟수가 15 미만이면",
    "대상의 [파열]이 15, [파열] 횟수가 3 이상이면" -> "대상의 [파열]이 15 이상이면, 대상의 [파열] 횟수가 3 이상이면" (5차)."""
    text = re.sub(r"((?:자신의\s*|대상의\s*)?\[(?:[^\[\]]|\[[^\[\]]*\])+\](?:\s*횟수)?)\s*(?:이|가)\s*(\d+)\s*(이상|초과),?\s*(\d+)\s*(미만|이하)(?:이면|면)",
                  r"\1이 \2 \3이면, \1이 \4 \5이면", text)
    return PAIR_TH.sub(_pair_th, text)


def _pair_th(m_):
    a, pa, na, b, pb, nb, op = m_.groups()
    if not re.match(r"(?:자신|대상)의", b):   # 뒤 항은 앞 항의 주어를 잇는다
        sj = re.match(r"(?:자신|대상)의\s*", a)
        b = (sj.group(0) if sj else "") + b
    return f"{a}{pa} {na} {op}이면, {b}{pb} {nb} {op}"


def _amount(t, me, tg, spent):
    who, res, cnt = t
    if who == "used":
        return (spent or {}).get(res, 0)
    if who == "will":
        return (spent or {}).get(("will", res), 0)
    return (me if who == "me" else tg).get(res, cnt)


AGG = {"sum": sum, "max": max, "min": min, "diff": lambda v: v[0] - sum(v[1:]), "nz": lambda v: sum(1 for x in v if x > 0)}


def _agg(c, me, tg, spent):
    vals = [_amount(t, me, tg, spent) for t in c[0]]
    if len(c) > 5 and c[5]:   # 항마다 다른 '당' 수 (clause 의 "A 10 또는 B 6당"): 뒤 수 기준으로 늘린 값
        vals = [round(v * w, 9) for v, w in zip(vals, c[5])]
    off = c[4] if len(c) > 4 else 0
    if off < 0:   # 정신력처럼 음수가 되는 값: 자르지 않는다 (off 는 표식)
        return AGG[c[1]](vals)
    return max(0, AGG[c[1]](vals) - off)


def gate_ok(c, me, tg, spent=None):
    if c[1] == "any":   # 갈래 중 하나라도 (갈래 안은 모두)
        return any(all(gate_ok(g_, me, tg, spent) for g_ in b_) for b_ in c[3])
    v, op, n = _agg(c, me, tg, spent), c[2], c[3]
    return {"ge": v >= n, "gt": v > n, "lt": v < n, "le": v <= n, "has": v > 0, "eq": v == n}[op]


def value(spec, me, tg, spent=None):
    """(조건이 채워진 정도 0/1, '당' 단계 수 또는 None)."""
    g = 1.0
    for c in spec["gates"]:
        ok = gate_ok(c, me, tg, spent)
        if not ok:
            g = 0.0
            break
    steps = None
    if spec["per"]:
        v = _agg(spec["per"], me, tg, spent)
        # 'diff per'(속도 차이 2 당)는 느리면 음수가 된다: 단계는 0 아래로 내려가지 않는다 (2026-12-07)
        steps = int(max(0, v - spec["per"][3])) if spec["per"][2] == "minus" else max(0, int(v // spec["per"][3]))
    return g, steps
