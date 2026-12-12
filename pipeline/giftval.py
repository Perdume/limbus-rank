"""거울 던전 기프트 묶음: 덱마다 한 판에 모을 기프트를 골라, 그 묶음의 값으로 덱의 기프트 지원 점수를 낸다.

기프트 값·조건·공급·짝은 사람이 기프트 설명을 직접 읽고 매긴 data/gift_review.jsonl 을 쓴다
(키워드별 평가 문서: https://claude.ai/artifact/4ZDGtSVPfEDavdwuheTnXB).
한 줄의 형식:
  tiers  [{if, when{덱 속성: 최소}, v[기본, +, ++], scale "속성/분모", nocov}]  덱이 맞는 단계 중 가장 높은 값
  needs  {state, min, who}   상태 조건(적 출혈, 충전 보유 등). 덱 스스로 또는 묶음 안 공급 기프트로 채운 만큼만 값이 남음
  gives  [{state, avg, when}] 그 상태를 공급
  pairs  [{id, add}]         함께 들면 더하는 값

묶음 고르기 (config deck.gift):
  budget 칸(한 판에 모으는 기프트 수, 조합 결과는 1 + 재료당 fusion_extra 칸), upgrades 개는 ++, 나머지는 기본,
  시작 기프트 start_max 개까지, 등급별 개수 상한 tier_cap(기본 없음, 조합 결과는 빼고 셈), 조합 결과와 그 재료는 같이 들지 않음.
  탐욕 채우기(칸당 늘어나는 값) 뒤 한 개씩 넣고 넘치는 것을 빼 보는 바꿔 보기를 더 나아지지 않을 때까지.
"""
import collections
import json
import os
import re
from math import comb

CH = {"Charge", "ChargeNoir", "ChargeNoirAlly", "ChargeRouge", "ChargeRougeAlly", "ChargeKhaki", "ChargeKhakiAlly", "ChargeBodyArt",
      "ThePowerOfLoveAndHate", "BlackTearsAlly", "RedEyeFirst", "RedEyeSecond", "RedEyeThird", "PenanceFirst", "PenanceSecond", "PenanceThird",
      "HumanBoneTheRings", "HumanBloodTheRings", "HumanFleshTheRings"}
BL = {"Laceration", "NailPersonality", "RedApricotBlossom", "NiddlePinAlly", "NiddlePinnedAlly"}
# 한 턴 손패에 그 죄악 공격 스킬이 있을 확률을 덱 속성에 담는 열쇠 머리: "패:죄악:확률" -> 인원 수 (GiftRun.resp, 거울 던전 기프트 공명 조건)
HAND = "패:"
CHRE = r"(충전|보존|맥동|표류 관성|생체 재료|사랑/증오|깊은 눈물|적안|참회)[^\n.]{0,25}소모"
STATES = (("화상", "Combustion"), ("진동", "Vibration"), ("파열", "Burst"), ("침잠", "Sinking"))
SPECIAL_ST = {"화상": ("DarkFlame",)}   # 특수 화상 [흑염] 도 "화상을 부여하는" 스킬 (giftfx.SPECIAL 과 같음)


def sdesc(s):
    return (s.get("desc_kr") or "") + " " + " ".join(sum([c.get("desc_kr", []) for c in s.get("coins", [])], []))


# 키워드 계열 -> 덱 속성 (giftsim.FAM 과 같음: 기프트 계열과 키워드 덱 판정)
FAMS = {"출혈": ("출혈부여",), "화상": ("화상부여",), "진동": ("진동부여",), "파열": ("파열부여", "파열"), "침잠": ("침잠부여", "침잠부여2"),
        "충전": ("충전획득", "충전소모"), "호흡": ("호흡획득",)}
_SIDE = {}


def fam_share(x, fams=FAMS):
    """키워드 계열마다 기본 공격 스킬 덱(S1 3·S2 2·S3 1 장) 중 그 계열 속성(ident_attr)을 내는 스킬 장수 비율. {계열: 비율}, 0 은 뺀다."""
    w_ = {"S1": 3, "S2": 2, "S3": 1}
    atk = [s for s in x["skills"] if s["skill_type"] == "SKILL" and s["def_type"] == "ATTACK" and w_.get(s.get("slot"))]
    tot = sum(w_[s["slot"]] for s in atk)
    out = {}
    for f, at in fams.items():
        w = sum(w_[s["slot"]] for s in atk if any(ident_attr({**x, "skills": [s]}).get(a) for a in at))
        if tot and w:
            out[f] = round(w / tot, 3)
    return out


def side_fams(x, fams=FAMS):
    """곁다리 키워드 계열: 스킬 덱의 절반이 안 되는 스킬에만 붙어 있고 그 인격에서 가장 많이 붙은 계열도 아닌 것
    (2026-12-12 사용자 "LCCB 료슈 다시 계산해봐 / 스킬에 호흡만 붙어있는게 있으니 기존보다 대미지가 내려갈거야": LCCB 대리 료슈는
    S1·S2 가 [호흡]만, S3 하나(6장 중 1장)가 [진동]·[파열]. 전에는 [진동]·[파열] 덱 팀원 공급과 그 계열 기프트까지 받았다).
    곁다리 계열은 그 인격의 키워드 덱으로 보지 않는다: 팀원 공급(sim.run_identity), 거울 던전 단독 맥락의 계열 기프트·5명 몫(giftsim.solo_ctx)."""
    k_ = (x["id"], tuple(fams))
    if k_ not in _SIDE:
        sh = fam_share(x, fams)
        top = max(sh.values(), default=0)
        _SIDE[k_] = {f for f, v in sh.items() if v < 0.5 and v < top}
    return _SIDE[k_]


def ident_attr(x):
    """인격 하나의 덱 속성 (공격 스킬 기준): 키워드 부여·획득, 공격 유형, 죄악, 소속, 특수 자원."""
    a = collections.Counter()
    atk = [s for s in x["skills"] if s["skill_type"] == "SKILL" and s["def_type"] == "ATTACK"]
    for s in atk:
        d, kw = sdesc(s), set(s.get("keywords") or [])
        gain = any(b["keyword"] in CH and b["side"] in ("self", "ally") for b in s.get("buffs", []))
        cons = bool(re.search(CHRE, d))
        if gain: a["충전획득"] = 1
        if cons: a["충전소모"] = 1
        if s["slot"] == "S1" and (gain or cons): a["충전S1"] = 1
        if s["slot"] == "S1" and gain: a["충전S1획득"] = 1
        if "Burst" in kw: a["파열"] = 1
        a["죄악:" + s["sin_kr"]] = 1
    for s in atk:
        d, kk = sdesc(s), set(s.get("keywords_kr") or [])
        bk = [(b["keyword"], b["side"]) for b in s.get("buffs", [])]
        if any(k in BL and sd == "enemy" for k, sd in bk) or "출혈" in kk and re.search(r"출혈[^\n]{0,12}부여", d): a["출혈부여"] = 1
        if re.search(r"혈찬[^\n.]{0,20}소모", d): a["혈찬소모"] = 1
        if ("Laceration", "self") in bk: a["자해출혈"] = 1
        if "탄환" in d: a["탄환"] = 1
        if "주살" in d: a["주살"] = 1
        if "[연]" in d: a["연"] = 1
        if re.search(r"(스킬[^\n.]{0,15}버림|\[버림\])", d): a["버림"] = 1
        if s.get("coin_count") == 1: a["단일코인"] = 1
        if "화상" in kk: a["화상"] = 1
        if any(k == "Breath" for k, _ in bk) or re.search(r"호흡[^\n.]{0,20}(얻|증가|부여)", d): a["호흡획득"] = 1
        if any(c.get("op") == "SUB" for c in s.get("coins", [])): a["빼기코인"] = 1
        if any(k == "Sinking" and sd in ("enemy", "other") for k, sd in bk) or "침잠" in kk: a["침잠부여"] = 1   # 침잠은 키워드만 있어도 셈
        for kr, pref in STATES:
            if any((k.startswith(pref) or k in SPECIAL_ST.get(kr, ())) and sd in ("enemy", "other") for k, sd in bk) \
                    or (kr in kk and re.search(kr + r"\W{0,3}[^\n.]{0,12}(부여|증가)", d)):
                a[kr + "부여" if kr != "침잠" else "침잠부여2"] = 1
            if re.search(kr + r"\W{0,2}\s?횟수", d): a[kr + "횟수"] = 1
        if ("Combustion", "self") in bk: a["자해화상"] = 1
        if re.search(r"진동\W{0,2}\s?폭발", d): a["진동폭발"] = 1
        if re.search(r"침잠\W{0,2}\s?쇄도", d): a["침잠쇄도"] = 1
        if any(k == "VibrationIgnition" for k, _ in bk) or "진동 - 작열" in kk: a["진동작열"] = 1
        if any(k == "VibrationCollapse" for k, _ in bk) or "진동 - 붕괴" in kk: a["진동붕괴"] = 1
        if re.search(r"진폭\W{0,2}\s?(변환|얽힘)", d): a["진폭변환"] = 1
        if re.search(r"진동\W{0,2}\s?횟수[^\n.]{0,15}소모", d): a["진동소모"] = 1
        if s.get("atk_type_kr") in ("참격", "타격", "관통"): a["_" + s["atk_type_kr"]] += 1
    for t in ("참격", "타격", "관통"):   # 공격 스킬 2개 이상이 그 유형
        a[t] = int(a.pop("_" + t, 0) >= 2)
    # 공명 (2026-12-11 Gemini 검토 22번): 게임 설명(KR_TutorialDesc·KR_BattleHint) "한 턴에 같은 속성 스킬을 2개 이상 사용하면 공명,
    # 3개 이상 연속으로 연결하면 완전 공명". 출전 인원은 한 턴에 손패 2장 중 하나를 고르므로, 인격마다 그 죄악 공격 스킬이 손패에 있을 확률
    # (스킬 덱 S1 3·S2 2·S3 1 장에서 2장, 덱 시너지 synergy.offer_prob 와 같은 식)을 열쇠로 남겨 팀 T 에서 인원별 확률을 다시 모은다.
    # 장수는 기본 덱으로 센다 (거울 던전 스킬 교체 사본 md_ident 로 돌려도 팀 T 와 같은 열쇠가 되게)
    hw_ = {"S1": 3, "S2": 2, "S3": 1}
    by_ = collections.Counter()
    for s in atk:
        if hw_.get(s.get("slot")) and s.get("sin_kr"):
            by_[s["sin_kr"]] += hw_[s["slot"]]
    n_ = sum(by_.values())
    for sn_, c_ in by_.items():
        q_ = 1.0 if n_ < 2 else 1 - comb(n_ - c_, 2) / comb(n_, 2)
        a[f"{HAND}{sn_}:{q_:.3f}"] = 1
    # 기본 공격 스킬 덱 중 관통 또는 탐식 스킬 비율: 끈적거리는 진액(9019)이 팀원 적중으로 거는 [방어 레벨 감소] 몫 (giftreg).
    # 장수는 기본 덱 S1 3·S2 2·S3 1 로 센다 (거울 던전 스킬 교체 사본 md_ident 로 돌려도 덱 속성 합과 같은 값이 되게)
    dw_ = {"S1": 3, "S2": 2, "S3": 1}
    w_ = sum(dw_.get(s.get("slot"), 0) for s in atk)
    pg_ = sum(dw_.get(s.get("slot"), 0) for s in atk if s.get("atk_type_kr") == "관통" or s.get("sin_kr") == "탐식")
    if w_ and pg_:
        a["관통탐식몫"] = round(pg_ / w_, 3)
    if "BLOODFIEND" in (x.get("unit_keywords") or []): a["혈귀"] = 1
    if "FIXER" in (x.get("unit_keywords") or []): a["해결사"] = 1
    if "EGO_EQUIPMENT" in (x.get("unit_keywords") or []): a["E.G.O장비"] = 1   # "E.G.O 장비를 입은 인격" (누군가 놓쳐버린 사원증)
    # 스킬 덱 비율 (2026-12-07 범용 기프트 점검): 팀원이 이번 턴 그런 스킬을 쓸 확률 (여우비 "공격 가중치 2 이상", 녹슨 기념 주화 "단일 코인")
    dk = sum(s.get("deck_count", 0) for s in atk) or 1
    a["가중치2비율"] = round(sum(s.get("deck_count", 0) for s in atk if (s.get("atk_weight") or 1) >= 2) / dk, 3)
    a["단일코인비율"] = round(sum(s.get("deck_count", 0) for s in atk if s.get("coin_count") == 1) / dk, 3)
    a["아군출혈원"] = int(bool(a["혈귀"] or a["자해출혈"]))
    a["출혈파열"] = int(bool(a["출혈부여"] or a["파열"]))
    a["색욕탐식"] = int(bool(a["죄악:색욕"] or a["죄악:탐식"]))
    a["충전인격"] = int(bool(a["충전획득"] or a["충전소모"]))
    a["파열충전"] = int(bool(a["파열"] or a["충전획득"]))
    a["파열호흡"] = int(bool(a["파열부여"] or a["호흡획득"]))   # 물 속의 달 "[파열], [호흡]을 부여하거나 획득하는 … 인격" (한 사람은 한 번)
    t = " ".join(sdesc(s) for s in x["skills"]) + json.dumps(x.get("passives", []), ensure_ascii=False)
    a["보호막인격"] = int(bool(re.search(r"보호막[^\n]{0,8}(얻|부여)", t)))
    for z in x.get("associations_kr") or []:
        a["소속:" + z] = 1
    return +a


def ego_attr(e):
    """E.G.O 각성 스킬이 거는·얻는 키워드."""
    a = collections.Counter()
    if not e:
        return a
    s = e["awakening"]
    d, bk = sdesc(s), [(b["keyword"], b["side"]) for b in s.get("buffs", [])]
    a["출혈EGO"] = int(any(k in BL and sd == "enemy" for k, sd in bk) or bool(re.search(r"출혈[^\n]{0,12}부여", d)))
    a["충전EGO"] = int(any(k in CH for k, _ in bk) or bool(re.search(CHRE, d)))
    a["호흡EGO"] = int(any(k == "Breath" for k, _ in bk) or bool(re.search(r"호흡[^\n.]{0,20}(얻|증가|부여)", d)))
    for kr, pref in STATES:
        a[kr + "EGO"] = int(any(k.startswith(pref) and sd in ("enemy", "other") for k, sd in bk) or bool(re.search(kr + r"\W{0,3}[^\n.]{0,12}(부여|증가)", d)))
    return a


def when_ok(w, A):
    return all(A.get(k, 0) >= v for k, v in (w or {}).items())


# 상태 조건을 덱 스스로 채우는 정도: (덱 속성, 몇 명이면 다 채우나)
OWN = {"적출혈": ("출혈부여", 3), "적출혈횟수": ("출혈부여", 5), "모든적출혈": ("출혈부여", 7), "진동폭발": ("진동폭발", 4)}
for _kr, _ in STATES:
    OWN.update({"적" + _kr: (_kr + "부여", 3), "적" + _kr + "횟수": (_kr + "부여", 5), "모든적" + _kr: (_kr + "부여", 7)})
OWNQ = {"충전": (8, "충전획득"), "호흡": (20, "호흡획득")}   # 자원형: 그 자원을 얻는 인격이 스스로 쌓는 평균량


def supply(S, A, state):
    """묶음 S [(행, 단계)] 가 그 상태를 얼마나 주는지. 충전·호흡은 평균 보유량(더함), 나머지는 덮는 정도(가장 큰 것)."""
    tot = 0.0
    for r, lv in S:
        xs = [g["avg"][min(lv, len(g["avg"]) - 1)] for g in r.get("gives", []) if g["state"] == state and when_ok(g.get("when"), A)]
        if xs:
            tot = tot + max(xs) if state in OWNQ else max(tot, max(xs))
    return tot


def coverage(r, A, S, k):
    n = r.get("needs")
    if not n:
        return 1.0
    st = n["state"]
    if st in OWNQ:
        own, at = OWNQ[st]
        need = n["min"][min(k, len(n["min"]) - 1)]
        L = supply(S, A, st)
        ng = min(7, A.get(at, 0))
        if n["who"] == "1명":
            return min(1, max(own + L if ng else 0, L) / need)
        return (ng * min(1, (own + L) / need) + (7 - ng) * min(1, L / need)) / 7
    if st in OWN:
        at, den = OWN[st]
        return max(min(1, A.get(at, 0) / den), supply(S, A, st))
    if st == "아군출혈":
        return max(min(1, 0.2 + A.get("아군출혈원", 0) / 2), supply(S, A, st))
    if st == "보호막":
        return max(min(1, A.get("보호막인격", 0) / 2), supply(S, A, st))
    return 1.0


def value(r, A, S=(), k=None):
    """기프트 한 줄의 값: 덱이 맞는 단계 중 가장 높은 값 x 비례(scale) x 상태 조건을 채운 정도."""
    k = len(r["v"]) - 1 if k is None else k
    S2 = list(S) + ([(r, k)] if r.get("gives") and all(x[0]["id"] != r["id"] for x in S) else [])
    cov = coverage(r, A, S2, k)
    best = 0.0
    for t in r["tiers"]:
        if not when_ok(t.get("when"), A):
            continue
        v = t["v"][min(k, len(t["v"]) - 1)]
        if t.get("scale"):
            attr, den = t["scale"].split("/")
            v *= min(1, A.get(attr, 0) / float(den))
        if not t.get("nocov"):
            v *= cov
        best = max(best, v)
    return round(best, 3)


class Bundler:
    def __init__(self, D, cfg=None):
        cfg = cfg or {}
        self.budget, self.ups, self.start_max = cfg.get("budget", 15), cfg.get("upgrades", 5), cfg.get("start_max", 1)
        self.tcap = cfg.get("tier_cap", {})
        fx = cfg.get("fusion_extra", 0.5)
        self.rows = [json.loads(l) for l in open(os.path.join(D, "gift_review.jsonl"), encoding="utf-8") if l.strip()]
        G = {g["name"]: g for g in json.load(open(os.path.join(D, "gifts.json"), encoding="utf-8"))["gifts"] if g["current"]}
        self.IA = {x["id"]: ident_attr(x) for x in json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))}
        self.assoc = {x["id"]: x.get("associations_kr") or [] for x in json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))}
        self.EA = {e["id"]: ego_attr(e) for e in json.load(open(os.path.join(D, "egos.json"), encoding="utf-8"))}
        g_of = lambda r: G.get(r["name"], {})
        self.recipe = {r["id"]: [set(rc) for rc in g_of(r)["recipes"]] for r in self.rows if g_of(r).get("recipes")}
        self.cost = {r["id"]: 1 + fx * (min(len(rc) for rc in self.recipe[r["id"]]) - 1) if r["id"] in self.recipe else 1 for r in self.rows}
        self.start = {r["id"] for r in self.rows if g_of(r).get("start")}
        self.tier = {r["id"]: "F" if r["id"] in self.recipe else r["tier"] for r in self.rows}
        self.pair = collections.defaultdict(dict)
        for r in self.rows:
            for p in r.get("pairs") or []:
                a, b = sorted((r["id"], p["id"]))
                self.pair[a][b] = max(self.pair[a].get(b, 0), p["add"])
        self.dep = {r["id"] for r in self.rows if r.get("needs")}
        self.givers = [(r, 2) for r in self.rows if r.get("gives")]
        self.cache = {}
        self.floor = self.bundle(collections.Counter())[0]   # 어느 덱이나 쓰는 기프트만으로 찬 묶음

    def deck_attr(self, team, loadout=()):
        A = collections.Counter()
        for i in team:
            A.update(self.IA.get(i, {}))
        for _, _, ps in loadout or ():
            for p in ps:
                A.update(self.EA.get(p[1], {}))
        sc = collections.Counter(z for i in team for z in self.assoc.get(i, []))
        A["소속최다"] = max(sc.values()) if sc else 0
        fx = collections.Counter(z for i in team if self.IA.get(i, {}).get("해결사") for z in self.assoc.get(i, []))
        A["해결사같은소속"] = max(fx.values()) if fx else 0
        A["해결사소속수"] = len(fx)   # 해결사 소속이 몇 갈래인가 (롤모델 "해결사이면서 소속이 서로 다른 인격이 3인 이상")
        return A

    def ok(self, S):
        if sum(self.cost[r["id"]] for r, _ in S) > self.budget + 1e-9 or sum(r["id"] in self.start for r, _ in S) > self.start_max:
            return False
        names = {r["name"] for r, _ in S}
        if any(all(rc & names for rc in self.recipe[r["id"]]) for r, _ in S if r["id"] in self.recipe):
            return False   # 조합 결과와 그 재료를 같이 들 수 없음 (재료는 조합에 쓰여 사라짐)
        c = collections.Counter(self.tier[r["id"]] for r, _ in S)
        return all(c[t] <= n for t, n in self.tcap.items())

    def prefetch(self, attrs):
        """여러 덱 속성의 묶음을 미리 프로세스 여러 개로 골라 cache 에 넣는다 (2026-12-11, 32코어 준비).
        bundle 은 덱 속성만 보는 순수 계산이라 값은 하나씩 부를 때와 같다. 묶음 고르기가 score.py 시간의 절반이었다."""
        import par as PAR
        todo, seen = [], set()
        for A in attrs:
            key = frozenset((k, v) for k, v in A.items() if v)
            if key not in self.cache and key not in seen:
                seen.add(key)
                todo.append(A)
        if len(todo) < 2:
            return
        for A, res in zip(todo, PAR.pmap(self.bundle, todo)):
            self.cache[frozenset((k, v) for k, v in A.items() if v)] = res

    def bundle(self, A):
        """덱 속성 A 로 묶음을 고름 -> (묶음 값, [{id, name, lv, cost, own, drop}]). drop = 묶음에서 뺐을 때 떨어지는 값."""
        key = frozenset((k, v) for k, v in A.items() if v)
        if key in self.cache:
            return self.cache[key]
        vc = {}

        def val(r, k, S):
            if r["id"] in self.dep:
                return value(r, A, S, k)
            if (r["id"], k) not in vc:
                vc[(r["id"], k)] = value(r, A, (), k)
            return vc[(r["id"], k)]

        memo = {}

        def obj(S):
            mk = frozenset((r["id"], k) for r, k in S)
            if mk not in memo:
                ids = {r["id"] for r, _ in S}
                memo[mk] = sum(val(r, k, S) for r, k in S) + sum(add for a in ids for b, add in self.pair.get(a, {}).items() if b in ids)
            return memo[mk]

        top = {r["id"]: value(r, A, self.givers) for r in self.rows}
        cand = [r for r in self.rows if top[r["id"]] > 0 or self.pair.get(r["id"])]
        has = lambda S, c: any(c["id"] == r["id"] for r, _ in S)

        def fill(S):
            while True:
                base, best = obj(S), None
                for c in cand:
                    if has(S, c) or not self.ok(S + [(c, 0)]):
                        continue
                    g = (obj(S + [(c, 0)]) - base) / self.cost[c["id"]]
                    if g > 1e-9 and (best is None or g > best[0]):
                        best = (g, c)
                if not best:
                    return S
                S = S + [(best[1], 0)]

        def upgrade(S):
            S = [(r, 0) for r, _ in S]
            for _ in range(self.ups):
                base, best = obj(S), None
                for i, (r, k) in enumerate(S):
                    if k == 2:
                        continue
                    g = obj(S[:i] + [(r, 2)] + S[i + 1:]) - base
                    if g > 1e-9 and (best is None or g > best[0]):
                        best = (g, i)
                if not best:
                    break
                S[best[1]] = (S[best[1]][0], 2)
            return S

        def repair(T):
            """마지막에 넣은 것은 두고, 조건을 넘으면 빼서 가장 덜 잃는 것부터 뺌."""
            for _ in range(4):
                if self.ok(T):
                    return T
                T = max((T[:j] + T[j + 1:] for j in range(len(T) - 1)), key=obj)
            return T if self.ok(T) else None

        S = upgrade(fill([]))
        for _ in range(6):
            cur, best = obj(S), None
            floor = min([cur - obj(S[:i] + S[i + 1:]) for i in range(len(S))] or [0])
            for c in cand:
                if has(S, c) or top[c["id"]] + 0.2 < floor:
                    continue
                for k in (0, 2):
                    T = repair(S + [(c, k)])
                    if T is None:
                        continue
                    T = upgrade(fill(T))
                    v = obj(T)
                    if v > cur + 1e-6 and (best is None or v > best[0]):
                        best = (v, T)
            if not best:
                break
            S = best[1]
        tot = obj(S)
        items = sorted(({"id": r["id"], "name": r["name"], "keyword": r["keyword"], "lv": k, "cost": self.cost[r["id"]],
                         "own": round(val(r, k, S), 3), "drop": round(tot - obj(S[:i] + S[i + 1:]), 3)} for i, (r, k) in enumerate(S)),
                       key=lambda x: (-x["drop"], x["id"]))
        self.cache[key] = (round(tot, 3), items)
        return self.cache[key]
