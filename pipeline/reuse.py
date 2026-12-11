"""코인 재사용 (2026-12-02 사용자 지시 "스킬이랑 에고에 코인 재사용도 감안해서 넣어봐").

스킬·E.G.O 설명문의 '이 코인 재사용', '마지막 코인 N회 재사용' 줄을 규칙으로 읽고, 시나리오별 기대 재사용 횟수를 낸다.
재사용된 코인은 다시 던져 같은 [적중시] 효과와 피해를 한 번 더 내므로, 피해·상태 계산은 그 코인을 (1 + 기대 재사용) 번 센다.

규칙 한 개 = {coin, kind, head, n, var, cond, sp_min, p0, bonus}
- kind: 적중(hit), 사용시(use), 앞면 적중(head), 크리티컬(crit), 확률(prob), 재사용 적중(chain)
- n: '(스킬당|턴당|최대) N회' 상한, 없으면 'N회 재사용', 없으면 1
- var: '…만큼', '…N당' 처럼 자원 수치에 따라 0~상한번 (조건처럼 다룬다)
- cond: '…면,', '경우', '소모하여' 같은 조건. '정신력이 N 이상', '체력이 50% 이하 기준 이상' 은 시나리오 값으로 따진다
기대 횟수 (상한 n, 다시 발동할 확률 q): 적중·사용시 n, 앞면·크리티컬·확률 Σ q^k (k=1..n).
조건·변동 규칙은 기본 시나리오에서 reuse_cond(가정 0.5) 배, 조건 충족 시나리오에서 1 배.
"""
import re

REUSE_RE = re.compile(r"코인(?:을)?\s*(?:(\d+)\s*회\s*)?재사용(?!\s*(?:시|효과|코인|확률|적중|앞면|된|할|불가|이 불가|이 가능|가능))")
CAP_RE = re.compile(r"(?:최대|스킬\s*당|턴\s*당)\s*(?:최대\s*)?(\d+)\s*회")
TAG_RE = re.compile(r"^\s*-?\s*\[([^\]]+)\]\s*")
COND_RE = re.compile(r"(?<!앞)면(?=[,\s]|$)|경우|소모하여|소모해|일 때|할 때|다면")
HEAD_COND_RE = re.compile(r"\s시\s|\[연\]|공명")
VAR_RE = re.compile(r"만큼|\d+\s*(?:개)?\s*당[,\s]")
HEADER_VAR_RE = re.compile(r"\d+\s*(?:개)?\s*당\s*,?\s*$")
SP_RE = re.compile(r"(?:자신의\s*)?정신력이\s*(-?\d+)\s*이상이면\s*,?")
HP_RE = re.compile(r"(?:자신의\s*)?(?:현재\s*)?체력이\s*(?:최대\s*체력의\s*)?(\d+)\s*%\s*이상이면\s*,?")
PROB_RE = re.compile(r"(\d+)\s*%\s*확률로")
BONUS_RE = re.compile(r"당\s*재사용\s*확률\s*\+\s*(\d+)\s*%")
RB_TAG_RE = re.compile(r"^\s*\[재사용\s*(앞면\s*)?적중\s*시\]")
RB_FIX_RE = re.compile(r"피해량\s*\+\s*(\d+)\s*%|피해량의\s*(\d+)\s*%\s*만큼")
RB_VAR_RE = re.compile(r"\)\s*%\s*만큼.*?\(최대\s*(\d+)\s*%\)")
# 같은 코인의 자기 정신력 감소 ("[적중시] 정신력 2 ~ 6 감소"): '정신력이 N 이상이면 재사용' 은 감소 뒤 정신력으로 따진다 (2026-12-07 엄숙한 애도)
SP_LOSS_RE = re.compile(r"(?<!대상의 )(?<!적의 )정신력(?:이|을)?\s*(\d+)\s*(?:~\s*(\d+))?\s*감소")


def _ease(text):
    """조건 문구에서 시나리오 값으로 따질 수 있는 '정신력 N 이상', '체력 50% 이하 기준 이상' 을 떼어 낸다."""
    sp_min = None
    m = SP_RE.search(text)
    if m:
        sp_min = int(m.group(1))
        text = text[:m.start()] + text[m.end():]
    m = HP_RE.search(text)
    if m and int(m.group(1)) <= 50:
        text = text[:m.start()] + text[m.end():]
    return text, sp_min


# 발동 시점 문구는 _kind 가 읽는다: 조건 해석기에 넘기는 조건 줄에서는 뗀다 ("앞면이 나올 때마다 이 코인 재사용" 이 '당' 조건으로 읽히지 않게)
TRIG_RE = re.compile(r"(?:앞면이 나올|(?:앞면\s*|크리티컬\s*)?적중할)\s*때마다,?\s*(?:이\s+)?")


def _kind(tag, line):
    t = (tag or "").replace(" ", "")
    head = "앞면" in t
    if "재사용" in t:
        kind = "chain"
    elif "크리티컬" in t:
        kind = "crit"
    elif head:
        kind = "head"
    elif "사용시" in t:
        kind = "use"
    else:
        kind = "hit"
    if "앞면이 나올 때마다" in line:
        kind, head = "head", True
    return kind, head


def _rules_in(lines, coin, last, A, inherit=True):
    """한 설명 덩어리(코인 설명 한 항목 또는 스킬 설명)의 줄들에서 규칙을 읽는다.
    '-' 로 시작하는 줄은 바로 위 머리 줄의 발동 시점·조건을 이어받고, 코인 설명의 이어지는 줄은 첫 줄의 발동 시점을 이어받는다."""
    out, header = [], ""
    first = TAG_RE.match(lines[0]) if lines and inherit else None
    for idx, line in enumerate(lines):
        dash = line.lstrip().startswith("-")
        for m in REUSE_RE.finditer(line):
            tag_m = TAG_RE.match(line)
            own_tag = tag_m.group(1) if tag_m and tag_m.end() <= m.start() else None
            prefix = line[tag_m.end():m.start()] if own_tag else line[:m.start()]
            h_tag = TAG_RE.match(header) if dash and header else None
            if dash:
                tag = own_tag or (h_tag.group(1) if h_tag else None)
            else:
                tag = own_tag or (first.group(1) if first and idx > 0 else None)
            kind, head = _kind(tag, line)
            p0 = PROB_RE.search(prefix)
            if p0 and kind in ("hit", "use"):
                kind = "prob"
            rest, sp_min = _ease(PROB_RE.sub("", prefix))
            cond = bool(COND_RE.search(rest))
            var = bool(VAR_RE.search(rest))
            if dash and header:
                h_rest, sp2 = _ease(header[h_tag.end():] if h_tag else header)
                sp_min = sp2 if sp_min is None else sp_min
                cond = cond or bool(COND_RE.search(h_rest) or HEAD_COND_RE.search(h_rest))
                var = var or bool(HEADER_VAR_RE.search(h_rest.strip()))
            cap = CAP_RE.search(line[m.end():])
            if var:
                n = int(cap.group(1)) if cap else int(A.get("reuse_var_n", 2))
            else:
                n = int(cap.group(1)) if cap else int(m.group(1) or 1)
            b = BONUS_RE.search(line)
            last_ = prefix.rstrip().endswith("마지막")
            out.append({"coin": last if (coin is None or last_) else coin, "kind": kind, "head": head, "n": max(1, n),
                        "var": var, "cond": cond, "sp_min": sp_min,
                        "p0": int(p0.group(1)) / 100 if p0 else None, "bonus": int(b.group(1)) / 100 if b else 0.0,
                        "text": line.strip(), "cond_line": TRIG_RE.sub("", line[:m.start()]), "cond_header": header if dash else None})
        if not dash:
            header = line
    return out


def parse_reuse(skill, A=None):
    """스킬 하나의 코인 재사용 규칙 목록 (coin 은 0부터)."""
    A = A or {}
    coins = skill.get("coins") or []
    if not coins:
        return []
    last = len(coins) - 1
    rules = []
    for i, c in enumerate(coins):
        for item in c.get("desc_kr") or []:
            rules += _rules_in(item.split("\n"), i, last, A)
    rules += _rules_in((skill.get("desc_kr") or "").split("\n"), None, last, A, inherit=False)
    # 같은 코인에 자기 정신력 감소가 있으면 적중(재사용 포함)마다 그만큼 줄어든 정신력으로 '정신력 N 이상' 을 따진다 (평균 감소량)
    for r in rules:
        if r["sp_min"] is None:
            continue
        for item in coins[r["coin"]].get("desc_kr") or []:
            for line in item.split("\n"):
                m = SP_LOSS_RE.search(line)
                if m and "대상" not in line[:m.start()] and "재사용" not in line:
                    r["sp_loss"] = (int(m.group(1)) + int(m.group(2) or m.group(1))) / 2
    # 원본 스크립트가 '수치만큼 재사용'(RerollCoinByValue 등)이면 설명문에 조건이 안 보여도 변동 규칙으로 본다.
    # 'Reroll' 로 시작하는 스크립트만: 'GiveBuffOnSAAddTurnByValueIfRerolled'(재사용 때 버프 주기)를 변동 재사용으로 읽어
    # 약지 점묘파 스튜던트 오티스 '혈묘화'의 확률 재사용이 reuse_cond(0.5)로 한 번 더 깎였다 (같은 문장의 10109 는 안 깎임, 2026-12-11 Gemini 가정 검토 12번)
    for r in rules:
        if any(x.startswith("Reroll") and "ByValue" in x for x in coins[r["coin"]].get("scripts") or []):
            r["var"] = True
    return rules


def reuse_bonus(skill):
    """[재사용 (앞면) 적중시] 줄의 피해 증가: 코인별 [(비율, 앞면 필요, 조건 충족 때만)]."""
    out = {}
    for i, c in enumerate(skill.get("coins") or []):
        for item in c.get("desc_kr") or []:
            for line in item.split("\n"):
                t = RB_TAG_RE.match(line)
                if not t:
                    continue
                body = line[t.end():]
                mv = RB_VAR_RE.search(body)
                mf = RB_FIX_RE.search(body)
                if mv:
                    out.setdefault(i, []).append((int(mv.group(1)) / 100, bool(t.group(1)), True))
                elif mf:
                    pct = int(mf.group(1) or mf.group(2)) / 100
                    cond = bool(COND_RE.search(body[:mf.start()]))
                    out.setdefault(i, []).append((pct, bool(t.group(1)), cond))
    return out


def _geo(q, n):
    q = max(0.0, min(1.0, q))
    return float(n) if q >= 1.0 else sum(q ** k for k in range(1, n + 1))


def expected(rules, n_coins, p, crit, sp, cond, A):
    """코인별 기대 재사용 횟수 리스트. p 앞면 확률, crit 크리티컬 확률, sp 시나리오 정신력, cond 조건 충족 시나리오 여부."""
    rc = float(A.get("reuse_cond", 0.5))
    neg = (A.get("reuse_neg_effects") or {}).get("cond" if cond else "base", 2 if cond else 1)
    e = [0.0] * n_coins
    for chain in (False, True):
        for r in rules:
            if (r["kind"] == "chain") != chain or not (0 <= r["coin"] < n_coins):
                continue
            if r["sp_min"] is not None and sp < r["sp_min"]:
                continue
            n_ = r["n"]
            if r.get("sp_loss"):   # 적중마다 정신력이 줄어든 뒤 판정: k 번째 재사용은 (k)번 감소 뒤에도 문턱 이상이어야
                n_ = max(0, min(n_, int((sp - r["sp_min"]) // r["sp_loss"])))
                if not n_:
                    continue
            f = 1.0 if cond or not (r["cond"] or r["var"]) else (r["rate"] if r.get("rate") is not None else rc)
            k = r["kind"]
            if k in ("hit", "use"):
                q = 1.0
            elif k == "head":
                q = p
            elif k == "crit":
                q = crit * (p if r["head"] else 1.0)
            elif k == "prob":
                q = (r["p0"] or 0.0) + r["bonus"] * neg
            else:   # chain: 앞선 재사용이 있었을 때만
                q = p if r["head"] else 1.0
                f *= min(1.0, e[r["coin"]])
            e[r["coin"]] += f * _geo(q, n_)
    return e


def bonus_of(rb, n_coins, p, cond):
    """코인별 재사용 코인 피해 증가 비율."""
    out = [0.0] * n_coins
    for i, lst in rb.items():
        if i < n_coins:
            out[i] = sum(x * (p if head else 1.0) for x, head, only_cond in lst if cond or not only_cond)
    return out


def reuse_only_buff(b):
    """[재사용 적중시]에만 붙는 버프 (GiveBuffOnSAIfRerolled 등)."""
    sc = b.get("script") or ""
    return sc.startswith("Give") and "Reroll" in sc
