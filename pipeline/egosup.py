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
  디버프는 그 적을 상대하는 아군 몫으로 `enemy_share`(3명) 배.
- E.G.O 패시브(장착 효과)는 여러 턴 켜지므로 `passive_mult` 배. 침식 스킬은 고르지 않는 스킬이라 뺀다.
점수 계산식에는 log(1 + 점수)로 넣는다 (많을수록 덜 늘게).
"""
import re

SINS_KR = ("분노", "색욕", "나태", "탐식", "우울", "오만", "질투")
ATK_KR = ("참격", "관통", "타격")

DEFAULT = {
    "sp_per10": 1.0, "hp_per10": 1.0, "shield_per10": 0.8,
    "ally": {"피해량 증가": 1.0, "공격 위력 증가": 1.0, "위력 증가": 1.0, "보호": 0.8, "신속": 0.3, "공격 레벨 증가": 0.2,
             "방어 레벨 증가": 0.2, "리듬": 0.3, "호흡": 0.3, "충전": 0.3, "E.G.O 자원 획득량": 0.5, "취약": -0.8},
    "ally_specific": 0.6,        # 속성·공격 유형 한정 버프 ([분노 피해량 증가], [참격 피해량 증가] 등)는 일반 버프의 이 배
    "enemy": {"취약": 1.0, "공격 위력 감소": 0.6, "위력 감소": 0.6, "합 위력 감소": 0.4, "수비 위력 감소": 0.4, "피해량 감소": 0.6,
              "공격 레벨 감소": 0.2, "방어 레벨 감소": 0.3, "속박": 0.4, "마비": 0.5, "내성 약화": 0.6, "침묵": 0.3, "무장 해제": 0.5},
    "enemy_specific": 0.6,
    "enemy_share": 3, "team_others": 6, "passive_mult": 2,
}

_N = r"(\d+)"


def recipients(line, team_others=6):
    """이 줄의 효과를 받는 아군 수 (자신 제외). 아군 줄이 아니면 0."""
    if "아군" not in line or re.search(r"아군\s*처치|처치한 아군|아군을 처치", line):
        return 0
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
    """'[X] N', 'X N 부여', 'X와 Y를 N', '[X], [Y] N' 꼴에서 (이름, 양, 가중치). 나열된 이름은 모두 같은 양."""
    names = sorted(table, key=len, reverse=True)
    pre = r"(?:(?:" + "|".join(SINS_KR + ATK_KR) + r"|해당 공명 속성의|가장 높은 공명 속성의|[^\s\[\],]*\s*속성의)\s*)?"
    one = rf"\[?{pre}(?:" + "|".join(re.escape(n) for n in names) + r")\]?"
    res = []
    for m in re.finditer(rf"((?:{one}\s*(?:,|와|과)\s*)*{one})\s*(?:을|를)?\s*(\d+)(?!\s*%)", line):
        spec = False   # 'X 속성의 피해량 증가와 위력 증가' 처럼 앞 이름의 한정어는 뒤 이름에도
        for nm in re.findall(one, m.group(1)):
            nm = nm.strip("[] ")
            base = next((t for t in names if nm.endswith(t)), None)
            if base is None:
                continue
            spec = spec or nm != base
            res.append((nm, int(m.group(2)), table[base] * (spec_mult if spec else 1.0)))
    return res


def line_points(line, C):
    """한 줄의 서포트 점수와 설명 조각. 조건절('…경우,', '…면,')은 떼고 효과절만 본다
    ('아군이 사망한 경우 모든 적에게 [취약] 부여' 는 적 디버프)."""
    items = []
    line = re.split(r"경우\s*,?\s*|(?:이면|다면|면|때)\s*,\s*", line)[-1]
    n_ally = recipients(line, C["team_others"])
    if n_ally:
        m = re.search(r"정신력\s*(?:을\s*)?(\d+)\s*(?:만큼\s*)?회복", line)
        if m and not re.search(r"자신의 정신력\s*\d+\s*회복", line):
            items.append((f"정신력 {m.group(1)} 회복 x {n_ally}명", int(m.group(1)) / 10 * C["sp_per10"] * n_ally))
        m = re.search(r"최대 체력(?:의)?\s*(\d+)\s*%\s*(?:만큼)?\s*(?:대상의\s*)?(?:체력\s*)?회복", line) or re.search(r"체력을 최대 체력의\s*(\d+)\s*%", line)
        if m:
            items.append((f"체력 {m.group(1)}% 회복 x {n_ally}명", int(m.group(1)) / 10 * C["hp_per10"] * n_ally))
        m = re.search(r"최대 체력\s*(?:의\s*)?\(?(\d+)[^%]{0,20}%\s*만큼\s*보호막", line)
        if m:
            items.append((f"보호막 {m.group(1)}% x {n_ally}명", int(m.group(1)) / 10 * C["shield_per10"] * n_ally))
        for name, n, w in _buff_hits(line, C["ally"], C["ally_specific"]):
            items.append((f"[{name}] {n} x {n_ally}명", n * w * n_ally))
        return items
    if "부여" in line and not re.search(r"자신에게[^,.]*부여", line):
        for name, n, w in _buff_hits(line, C["enemy"], C["enemy_specific"]):
            items.append((f"적 [{name}] {n}", n * w * C["enemy_share"]))
    return items


def ego_support(e, cfg=None, reuse_w=(1.0, 1.0)):
    """E.G.O 하나의 서포트 점수(각성 + 재사용 평균, 패시브는 passive_mult 배)와 근거 줄."""
    C = dict(DEFAULT)
    for k, v in (cfg or {}).items():
        C[k] = {**C[k], **v} if isinstance(v, dict) and isinstance(C.get(k), dict) else v

    def skill_lines(s):
        return [l for l in s["desc_kr"].split("\n") + [d for c in s["coins"] for d in c.get("desc_kr", [])] if l.strip()]

    def score_lines(ls):
        tot, why = 0.0, []
        for l in ls:
            for t, v in line_points(l, C):
                tot += v
                why.append((t, round(v, 2), l.strip()[:120]))
        return tot, why

    nxt = [x for x in (e.get("awakening_next") or []) if x]
    parts, why = [], []
    if e.get("awakening"):
        t, w = score_lines(skill_lines(e["awakening"]))
        parts.append((t, reuse_w[0] if nxt else 1.0))
        why += w
    if nxt:
        t, w = score_lines(skill_lines(nxt[0]))
        parts.append((t, reuse_w[1]))
        why += [(a + " (재사용)", b, c) for a, b, c in w]
    sk = sum(t * w for t, w in parts) / max(1e-9, sum(w for _, w in parts)) if parts else 0.0
    pt, pw = score_lines([l for p in e.get("passives", []) for l in p["desc_kr"].split("\n") if l.strip()])
    why += [(a + " (패시브)", round(b * C["passive_mult"], 2), c) for a, b, c in pw]
    return round(sk + pt * C["passive_mult"], 2), why
