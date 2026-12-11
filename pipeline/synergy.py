"""덱 시너지 계산 (설계: 덱 시너지 점수 설계, 2026-12-02 승인).

순수 계산 함수(죄악 확률, 패시브 발동률, 키워드 공급 값, 편성 바꿔 보기)와,
score.py 가 넘겨 주는 데이터로 팀 시너지를 내는 Context 를 담는다.

점수 단위
- 짝 점수(게임 시너지 표, 설명문 지목, 전용 효과 공유): 1점당 point_weight(0.03)
- 피해 몫 항목(키워드 공급, 패시브 발동률): 인격별 v -> log(1 + v) x K / 7 (자리 수만큼)
- 덱 시너지는 [floor, cap] = [-0.5, 0.8] 로 자른다
"""
import math
import re
from collections import Counter
from math import comb

KEYWORDS = ("출혈", "파열", "진동", "화상", "침잠")


# ── 죄악 확률과 패시브 ──
def offer_prob(skills):
    """한 턴에 그 죄악 스킬을 낼 수 있는 확률: 스킬 덱(deck_count 장)에서 2장을 비복원으로 뽑아 한 장이라도 나올 확률."""
    by = Counter()
    for s in skills:
        if s.get("sin_kr") and s.get("deck_count", 0) > 0:
            by[s["sin_kr"]] += s["deck_count"]
    total = sum(s.get("deck_count", 0) for s in skills if s.get("deck_count", 0) > 0)
    if total < 2:
        return {k: 1.0 for k in by}
    return {k: 1 - comb(total - c, 2) / comb(total, 2) for k, c in by.items()}


def resonance_prob(qs, n):
    """P(X >= n), X = 성공 확률이 qs 인 독립 시행의 성공 수 (포아송 이항)."""
    if n <= 0:
        return 1.0
    dist = [1.0]
    for q in qs:
        nxt = [0.0] * (len(dist) + 1)
        for k, p in enumerate(dist):
            nxt[k] += p * (1 - q)
            nxt[k + 1] += p * q
        dist = nxt
    return sum(dist[n:]) if n < len(dist) else 0.0


def owned_rate(rate, n, turns=8):
    """턴당 rate 개씩 쌓이는 자원이 n 개 이상인 턴의 비율 (turns 턴 중). n 개가 모이기 전 턴은 꺼져 있다."""
    if n <= 0:
        return 1.0
    if rate <= 0:
        return 0.0
    return max(0, turns - (math.ceil(n / rate - 1e-9) - 1)) / turns


def passive_value(psv_dmg, psv_power, floor=0.05):
    """패시브가 피해에서 차지하는 몫: 1 - 1 / ((1 + 피해량%/100) x (1 + 0.05 x 위력)). 피해가 아닌 효과만 있으면 floor."""
    v = 1 - 1 / ((1 + (psv_dmg or 0) / 100) * (1 + 0.05 * (psv_power or 0)))
    return max(floor, v)


def passive_rate(cond, team_q):
    """패시브 조건의 발동률. team_q = 자리(수감자)마다 {죄악: 한 턴에 낼 확률}. 요구 죄악이 여럿이면 곱한다."""
    if not cond or not cond.get("req"):
        return 1.0
    out = 1.0
    for rq in cond["req"]:
        qs = [q.get(rq["sin_kr"], 0.0) for q in team_q]
        if cond["kind"] == "resonance":
            out *= resonance_prob(qs, rq["num"])
        else:
            out *= owned_rate(sum(qs), rq["num"])
    return out


def keyword_value(need, supply, ref, assumed):
    """키워드 공급 값 = sum_K need[K] x (min(1, 공급 / 기준 공급) - 가정분). 가정분 = 시뮬레이터가 이미 공급을 가정한 키워드면 1."""
    v = 0.0
    for k, nd in need.items():
        if nd <= 0:
            continue
        v += nd * (min(1.0, supply.get(k, 0.0) / ref) - (1.0 if k in assumed else 0.0))
    return v


# ── 편성 바꿔 보기 ──
def improve(team, pools, objective, slots, sinners, max_pass=20):
    """자리 i 를 pools[i] 의 다른 후보로 바꿔 보고 목표값이 오르면 바꾼다. 가장 많이 오르는 후보를 고르고, 동점이면 그대로 둔다.
    수감자는 한 명씩, 자리 수(짝 인격 2자리)가 같은 후보끼리만 바꾼다. 더 오르지 않거나 max_pass 바퀴면 멈춘다."""
    team = list(team)
    cur = objective(team)
    for _ in range(max_pass):
        moved = False
        for pos in range(len(team)):
            old = team[pos]
            others = set().union(*[sinners[j] for k, j in enumerate(team) if k != pos]) if len(team) > 1 else set()
            best, best_c = cur, None
            for c in pools[pos]:
                if c == old or c in team or slots[c] != slots[old] or (sinners[c] & others):
                    continue
                trial = team[:pos] + [c] + team[pos + 1:]
                v = objective(trial)
                if v > best + 1e-9:
                    best, best_c = v, c
            if best_c is not None:
                team[pos], cur, moved = best_c, best, True
        if not moved:
            break
    return team


def improve_pairs(team, pools, objective, slots, sinners, ctx, base, top=15, max_pass=3, min_link=2.0):
    """두 자리 함께 바꿔 보기 (사용자 지시 2026-12-02 "혼자 있을땐 안좋은데 같이 있으면 빛을 발하는 인격들도 있으니까 그것도 감안해").
    한 자리씩 바꾸기로는 못 찾는 편성: 혼자 넣으면 점수가 내려가지만 서로 이어진(짝 점수 min_link 이상) 두 인격을 함께 넣으면 오르는 경우.
    어림값(출전 점수 차 / 7 + 짝 점수 변화 x point_weight)이 큰 top 개만 목표값으로 정확히 매기고, 가장 많이 오르는 것을 고른다.
    짝 인격(2자리)은 다루지 않는다. base: {id: 자리당 출전 점수}."""
    team = list(team)
    pos_ok = {}
    for p, pool in enumerate(pools):
        for c in pool:
            if slots[c] == 1:
                pos_ok.setdefault(c, set()).add(p)
    cands = sorted(pos_ok)
    L = ctx.pair_link
    pairs = [(a, b) for n, a in enumerate(cands) for b in cands[n + 1:] if not (sinners[a] & sinners[b]) and L(a, b) >= min_link]
    if not pairs:
        return team
    cur = objective(team)
    for _ in range(max_pass):
        where = {s: p for p, i in enumerate(team) for s in sinners[i]}
        tl = {}

        def tlink(c):
            if c not in tl:
                tl[c] = sum(L(c, x) for x in team if x != c)
            return tl[c]
        moves = []
        for a, b in pairs:
            if a in team or b in team:
                continue
            pa = [where[s] for s in sinners[a] if s in where]
            pb = [where[s] for s in sinners[b] if s in where]
            for p1 in (pa or sorted(pos_ok[a])):
                if p1 not in pos_ok[a] or slots[team[p1]] != 1:
                    continue
                for p2 in (pb or sorted(pos_ok[b])):
                    if p2 == p1 or p2 not in pos_ok[b] or slots[team[p2]] != 1:
                        continue
                    o1, o2 = team[p1], team[p2]
                    if (pa and p1 not in pa) or (pb and p2 not in pb):
                        continue
                    l_oo = L(o1, o2)
                    gain = (L(a, b) + tlink(a) - L(a, o1) - L(a, o2) + tlink(b) - L(b, o1) - L(b, o2)
                            - (tlink(o1) - l_oo) - (tlink(o2) - l_oo) - l_oo)
                    moves.append(((base[a] + base[b] - base[o1] - base[o2]) / 7 + ctx.SW * gain, p1, p2, a, b))
        moves.sort(key=lambda m: -m[0])
        best, best_t = cur, None
        for _d, p1, p2, a, b in moves[:top]:
            t = list(team)
            t[p1], t[p2] = a, b
            v = objective(t)
            if v > best + 1e-9:
                best, best_t = v, t
        if best_t is None:
            break
        team, cur = best_t, best
    return team


# ── 팀 시너지 ──
class Context:
    """score.py 가 모은 데이터로 팀 시너지를 계산한다.

    rows: {id: 인격 행}. slots: {id: 자리 수}. assoc_of: {id: [소속]}. text_of: {id: 설명문 전체}. title_of: {id: 인격 이름}.
    excl: {id: {3~10명만 쓰는 전용 효과}}. links: [(주는 id, 받는 id 또는 None, 받는 묶음 frozenset 또는 None, 세기, 묶음 이름)].
    skills_of: {id: [원본 인격별 스킬 목록]} (짝 인격은 둘). passives_of: {id: [전투 패시브 condition]}.
    need: {id: {키워드: 필요도}}. assumed: {id: {시뮬이 공급을 가정한 키워드}}. k_slope: 피해 몫 -> 점수 기울기.
    sets: {묶음 이름: (구성 인격 frozenset, 다 모였다고 볼 인원)}. 게임 시너지 표 점수는 묶음 인원이 모일수록 커진다 (gather).
    """

    def __init__(self, rows, slots, assoc_of, text_of, title_of, excl, links, skills_of, passives_of, need, assumed, k_slope, cfg=None, sets=None):
        cfg = cfg or {}
        self.rows, self.slots, self.assoc_of, self.text_of, self.title_of = rows, slots, assoc_of, text_of, title_of
        self.excl, self.need, self.assumed, self.K = excl, need, assumed, k_slope
        self.SW = cfg.get("point_weight", 0.03)
        # 상한·하한: None 이면 자르지 않는다 (사용자 지시 2026-12-02 "시너지에 점수 제한 두지말고")
        self.CAP, self.FLOOR = cfg.get("cap"), cfg.get("floor")
        self.REF = cfg.get("kw_ref", 3.0)
        self.NEED_MIN = cfg.get("need_min", 0.05)
        self.TEXT_ID, self.TEXT_AS, self.GRP_MAX = cfg.get("text_identity", 1.0), cfg.get("text_assoc", 0.5), cfg.get("group_max", 3)
        self.EXCL_PAIR = cfg.get("excl_pair", 0.5)
        self.sets = sets or {}
        # 짝 사이 연결 미리 모으기
        self.id_link = {}             # (a, b) -> [(세기, 묶음 이름)] (인격끼리)
        self.grp_link = {}            # a -> [(묶음, 세기 / 3, 이름)]
        for a, b, grp, s, name in links:
            if b is not None:
                self.id_link.setdefault((a, b), []).append((s, name))
            elif grp:
                self.grp_link.setdefault(a, []).append((grp, s / 3, name))
        self.mentions = {}            # a -> 설명문이 지목하는 소속, 키워드 인격 묶음("충전 인격")
        all_assoc = {x for v in assoc_of.values() for x in v if len(x) >= 2}
        # 키워드 인격 묶음: 설명문의 "[충전 인격]" = 충전 키워드를 쓰는 인격 (2026-12-02 르루주·르누아르 다시 보기)
        self.kwcls = {i: {f"{k} 인격" for k in str((r or {}).get("keywords") or "").split("/") if k} for i, r in rows.items()}
        all_cls = set().union(*self.kwcls.values()) if self.kwcls else set()
        for a, t in text_of.items():
            self.mentions[a] = sorted(x for x in all_assoc if x in t) + sorted(x for x in all_cls if f"[{x}]" in t)
        # 인격 이름 지목은 띄어쓰기를 빼고 비교한다 (설명문은 "오트쿠튀르::르루주 붉은 신", 이름은 "오트쿠튀르:: 르루주 붉은 신")
        self._tn = {i: re.sub(r"\s+", "", t) for i, t in title_of.items()}
        self._xn = {a: re.sub(r"\s+", "", t) for a, t in text_of.items()}
        # 대기 인원까지 세는 설명문("대기 인원을 포함하여 편성된 X" 등)을 가진 인격: 출전해 있으면 대기 인원도 받는 사람으로 센다
        self.counters = {a for a, t in text_of.items() if any(event_kind(l) == "count" for l in t.split("\n"))}
        self.q = {}
        for i, sks in skills_of.items():
            self.q[i] = [offer_prob(s) for s in sks]
        self.passives_of = passives_of
        self.pv = {i: passive_value(r.get("psv_dmg"), r.get("psv_power")) for i, r in rows.items()}
        self._link = {}

    def gather(self, name, team, bench=()):
        """묶음 인원이 모인 정도 (0~1). 2명이면 낮게, 다 모일수록 1에 가깝게: (모인 인원 - 1) / (다 모인 인원 - 1).
        다 모인 인원 = 묶음 구성 수감자 수 (거미집 10명, 사용자 지적 2026-12-02 "거미집은 5명이 아니라 10명이야").
        모인 인원은 편성 12명(출전 + 대기) 안에서 센다. 2명짜리 묶음은 둘이 모이면 1. (사용자 지시 2026-12-02)"""
        if name not in self.sets:
            return 1.0
        mem, full = self.sets[name]
        if full <= 1:
            return 1.0
        return max(0.0, min(1.0, (self.gathered(name, team, bench) - 1) / (full - 1)))

    def gathered(self, name, team, bench=()):
        """편성(출전 + 대기)에 모인 묶음 인원 (자리 수)."""
        mem = self.sets[name][0]
        return sum(self.slots[i] for i in list(team) + [b for b in bench if b not in team] if i in mem)

    # 설계 1: 짝 점수 (주는 쪽 a -> 받는 쪽 b). 팀 안 묶음별 상한(받는 사람 3명)을 지키려고 팀 단위로 계산한다.
    def pair_points(self, team, gather=True, bench=()):
        """{(a, b): (점수, 종류, 이름, 묶음별 점수)} — 종류: game(시너지 표, 이름 = 가장 큰 묶음), text_id(인격 이름 지목), text_as(소속 지목, 이름 = 소속).
        같은 관계가 게임 시너지 표와 설명문에 모두 걸리면 큰 쪽만. gather=False 면 묶음 모임 정도를 무시한다(두 인격 궁합 보기용).
        bench: 대기 인원. 묶음 모임 정도에 함께 세고, 대기 인원까지 세는 설명문(counters)을 가진 출전 인격의 설명문 지목에서만 받는 사람이 된다."""
        out = {}
        gf = {}
        rate = lambda name: gf.setdefault(name, self.gather(name, team, bench) if gather else 1.0)
        for a in team:
            recv = [b for b in team if b != a] + ([a] if self.slots[a] > 1 else [])
            recv_t = recv + ([b for b in bench if b not in team] if a in self.counters else [])
            gp = {b: Counter() for b in recv_t}
            for b in recv:
                for s_, name in self.id_link.get((a, b), []):
                    gp[b][name] += s_ * rate(name)
            for grp, v, name in self.grp_link.get(a, []):
                n = 0
                for b in recv:
                    if b in grp and b != a and n < self.GRP_MAX:
                        k = min(self.slots[b], self.GRP_MAX - n)
                        gp[b][name] += v * k * rate(name)
                        n += k
            g = {b: sum(gp[b].values()) for b in recv_t}
            t = {b: 0.0 for b in recv_t}
            twhy = {b: (None, None) for b in recv_t}
            txt = self.text_of.get(a, "")
            for b in recv_t:
                if b != a and len(self.title_of[b]) >= 5 and self._tn[b] in self._xn.get(a, ""):
                    t[b] += self.TEXT_ID
                    twhy[b] = ("text_id", None)
            for x in self.mentions.get(a, []):
                n = 0
                for b in recv_t:
                    if b != a and (x in self.assoc_of[b] or x in self.kwcls.get(b, ())) and n < self.GRP_MAX:
                        k = min(self.slots[b], self.GRP_MAX - n)
                        t[b] += self.TEXT_AS * k
                        n += k
                        if twhy[b][0] is None:
                            twhy[b] = ("text_as", x)
            for b in recv_t:
                if g[b] <= 1e-9 and t[b] <= 0:
                    continue
                out[(a, b)] = (g[b], "game", gp[b].most_common(1)[0][0], dict(gp[b])) if g[b] >= t[b] else (t[b], *twhy[b], None)
        return out

    def pair_link(self, a, b):
        """두 인격 사이 짝 점수 (양방향, 묶음 모임 정도 무시) + 전용 효과를 함께 쓰면 1점. 대기 인원이 나왔을 때 덱과 이어지는 정도에 쓴다."""
        key = (a, b) if a < b else (b, a)
        if key not in self._link:
            pp = self.pair_points([a, b], gather=False)
            v = sum(x[0] for (x_, y_), x in pp.items() if x_ != y_)
            if set(self.excl.get(a, ())) & set(self.excl.get(b, ())):
                v += 1.0
            self._link[key] = v
        return self._link[key]

    def raw_points(self, team):
        """팀 짝 점수 + 전용 효과 점수 합 (상한 전)."""
        return sum(x[0] for x in self.pair_points(team).values()) + sum(v for v, _ in self.excl_points(team).values())

    def excl_points(self, team):
        xc = Counter(t for i in team for t in self.excl.get(i, ()))
        out = {}
        for i in team:
            ts = sorted(t for t in self.excl.get(i, ()) if xc[t] >= 3)
            if ts:
                out[i] = (float(self.slots[i]), ts)
        return out

    def team_q(self, team):
        return [q for i in team for q in self.q.get(i, [])]

    def passive_rates(self, i, tq):
        conds = [c for c in self.passives_of.get(i, []) if c and c.get("req")]
        if not conds:
            return None
        return sum(passive_rate(c, tq) for c in conds) / len(conds)

    def kw_supply(self, team):
        """키워드별로 {받는 인격: 공급량}. 공급 = 다른 팀원의 st_K 합 ÷ 그 키워드를 쓰는(필요도가 있는) 팀원 수."""
        out = {}
        for k in KEYWORDS:
            users = [i for i in team if self.need.get(i, {}).get(k, 0) >= self.NEED_MIN]
            if not users:
                continue
            tot = {i: sum((self.rows[j].get(f"st_{k}") or 0) * self.slots[j] for j in team if j != i) for i in users}
            out[k] = {i: tot[i] / len(users) for i in users}
        return out

    def dmg_to_score(self, v, i):
        return math.log(max(1e-6, 1 + v)) * self.K * self.slots[i] / 7

    def team(self, team, detail=False, bench=()):
        """덱 시너지 (점수 단위). detail=True 면 (값, 점수 합, 항목 [[이름, 값, 근거]], 인격별 패시브 발동률). bench 는 pair_points 참고."""
        pp = self.pair_points(team, bench=bench)
        xp = self.excl_points(team)
        pts_pair = sum(x[0] for x in pp.values())
        pts_excl = sum(v for v, _ in xp.values())
        sup = self.kw_supply(team)
        tq = self.team_q(team)
        kw_s, ps_s = 0.0, 0.0
        kw_why, ps_why, rates = [], [], {}
        for i in team:
            nd = {k: v for k, v in self.need.get(i, {}).items() if v >= self.NEED_MIN}
            if nd:
                s_ = {k: sup.get(k, {}).get(i, 0.0) for k in nd}
                v = keyword_value(nd, s_, self.REF, self.assumed.get(i, set()))
                if abs(v) > 1e-4:
                    sc = self.dmg_to_score(v, i)
                    kw_s += sc
                    kw_why.append((sc, i, nd, s_))
            r = self.passive_rates(i, tq)
            if r is not None:
                rates[i] = r
                v = (r - 1) * self.pv[i]
                if v < -1e-4:
                    sc = self.dmg_to_score(v, i)
                    ps_s += sc
                    ps_why.append((sc, i, r))
        total = self.SW * (pts_pair + pts_excl) + kw_s + ps_s
        val = total
        if self.CAP is not None:
            val = min(self.CAP, val)
        if self.FLOOR is not None:
            val = max(self.FLOOR, val)
        val = round(val, 3)
        if not detail:
            return val
        name = lambda i: self.title_of[i]
        items = []
        game = Counter()
        for (x, y), (v, kind, lab, parts) in pp.items():
            if kind == "game":
                game.update(parts)
        if game:
            def lab_(k, v):
                if k not in self.sets:
                    return f"{k} {round(v, 1):g}점"
                gr = self.gather(k, team, bench)
                m, mt = self.gathered(k, team, bench), self.gathered(k, team)
                bw = f", 대기 {m - mt}명 포함" if m > mt else ""
                return f"{k} {round(v, 1):g}점({m}/{self.sets[k][1]}명 모임{bw}, {gr:.0%})"
            items.append(["게임 시너지 표", round(self.SW * sum(game.values()), 3),
                          ", ".join(lab_(k, v) for k, v in game.most_common(4)) + (f" 외 {len(game) - 4}묶음" if len(game) > 4 else "")])
        giv = {}
        for (x, y), (v, kind, lab, _) in pp.items():
            if kind != "game":
                giv.setdefault(x, Counter())[lab or name(y)] += v
        if giv:
            tv = sum(sum(c.values()) for c in giv.values())
            parts = sorted(((sum(c.values()), x, c) for x, c in giv.items()), key=lambda t: (-t[0], t[1]))
            why = "; ".join(f"{name(x)} → " + ", ".join(f"{l} 소속" if l in self.mentions.get(x, []) and not l.endswith(" 인격") else l for l in c) for _, x, c in parts[:4])
            items.append(["설명문 지목", round(self.SW * tv, 3), why + (f" 외 {len(parts) - 4}명" if len(parts) > 4 else "")])
        if xp:
            ts = Counter(t for _, tl in xp.values() for t in tl)
            items.append(["전용 효과 공유", round(self.SW * pts_excl, 3), f"{len(xp)}명이 " + ", ".join(f"[{t}]" for t, _ in ts.most_common(3)) + " 공유"])
        if kw_why:
            kw_why.sort(key=lambda t: t[0])
            parts = []
            for sc, i, nd, s_ in kw_why[:4]:
                k = max(nd, key=nd.get)
                parts.append(f"{name(i)} {k} {'모자람' if sc < 0 else '채워짐'} (팀 공급 {s_[k]:.1f}, 기준 {self.REF:g})")
            items.append(["키워드 공급", round(kw_s, 3), "; ".join(parts)])
        if ps_why:
            ps_why.sort(key=lambda t: t[0])
            items.append(["패시브 발동률", round(ps_s, 3), "; ".join(f"{name(i)} {r:.0%} ({self.cond_label(i)})" for _, i, r in ps_why[:4])])
        items.sort(key=lambda t: -abs(t[1]))
        return val, round(pts_pair + pts_excl, 1), items, rates

    def cond_label(self, i):
        out = []
        for c in self.passives_of.get(i, []):
            if c and c.get("req"):
                out.append(" ".join(f"{r['sin_kr']} {r['num']}" for r in c["req"]) + (" 공명" if c["kind"] == "resonance" else " 보유"))
        return ", ".join(dict.fromkeys(out))

    # 인격 상세용: 잘 맞는 인격 (짝 점수 양방향 + 전용 효과 공유 + 키워드 궁합)
    def partners(self, i, pool, top=5):
        out = []
        for j in pool:
            if j == i:
                continue
            pp = self.pair_points([i, j], gather=False)
            v, why = 0.0, []
            fwd, back = pp.get((i, j)), pp.get((j, i))
            v += (fwd[0] if fwd else 0) + (back[0] if back else 0)
            games = sorted({x[2] for x in (fwd, back) if x and x[1] == "game"})
            if games:
                why.append("게임 시너지 " + ", ".join(f"'{g}'" for g in games))
            tf = fwd if fwd and fwd[1] != "game" else None
            tb = back if back and back[1] != "game" else None
            if tf and tb:
                why.append("설명문에서 서로 지목")
            elif tf:
                why.append(f"이 인격 설명문이 {tf[2] + ' 소속을' if tf[1] == 'text_as' else '상대를'} 지목")
            elif tb:
                why.append(f"상대 설명문이 {tb[2] + ' 소속을' if tb[1] == 'text_as' else '이 인격을'} 지목")
            sh = sorted(set(self.excl.get(i, ())) & set(self.excl.get(j, ())))
            if sh:
                v += self.EXCL_PAIR
                why.append("전용 효과 " + ", ".join(f"[{t}]" for t in sh[:2]) + " 공유")
            kw = {}
            for a, b in ((i, j), (j, i)):
                for k in KEYWORDS:
                    nd = self.need.get(b, {}).get(k, 0)
                    st = self.rows[a].get(f"st_{k}") or 0
                    if nd >= self.NEED_MIN and st > 0:
                        v += nd * min(1.0, st / self.REF) * 3      # 키워드 궁합: 필요도 x 부여량 (피해 몫 1/3 = 짝 점수 1점으로 맞춤)
                        kw.setdefault(k, set()).add(a)
            for k, givers in kw.items():
                why.append(f"{k} 주고받음" if len(givers) == 2 else (f"{k}을 쌓아 줌" if i in givers else f"상대가 {k}을 쌓아 줌"))
            if v > 0:
                out.append((round(v, 2), j, "; ".join(why[:3])))
        out.sort(key=lambda t: (-t[0], t[1]))
        return out[:top]


# ── 12명 편성: 대기 5명 (설계: 12명 편성 덱 점수 설계, 2026-12-02 사용자 수정 반영) ──
# 대기 인원은 서포트 패시브로 쓰이다가 출전 인원이 쓰러지거나 퇴각하면 편성 순서대로 나온다 (사용자 설명).
# 대기 가치 = 교체(나와서 싸우는 몫) + 서포트 패시브(대기 5명 모두) + 등장·퇴각 효과. 대기 순서는 대기 점수가 높은 인격부터 (사용자 지시).
SB_DEFAULT = {"entry_prob": [0.5, 0.25, 0.12, 0.06, 0.02], "entry_time": 0.5, "retreat_share": 0.3, "turns": 8,
              "cond_factor": 0.5, "resource": 0.05, "free_skill": 0.12, "cap": 0.3}
_NUM = r"(\d+(?:\.\d+)?)"
_STD = ("출혈", "파열", "진동", "화상", "침잠", "호흡", "충전", "신속", "보호", "레벨", "위력", "피해량", "속박", "마비", "취약", "인내", "회복",
        "흐트러짐", "탄환", "정신력", "체력", "광신", "반격", "원호 방어", "양극성")
_KW_RE = re.compile(r"(출혈|파열|진동|화상|침잠|호흡|충전|신속)[^0-9%\n]{0,14}?(\d+)(?! ?(?:이상|이하|미만|초과|%|명|회|턴|번|개|감소|으로 감소|만큼))")
_DEBUFF_RE = re.compile(r"공격 레벨 감소|방어 레벨 감소|취약|속박|마비|위력 감소|피해량 감소|합 위력 -")
_COND_RE = re.compile(r"면[ ,]|면$|경우|마다|이상|이하|미만|대신|(?<!시작 )(?<!종료 )(?<!시작)(?<!종료)(?<!다)시[ ,]")
_PER_FIGHT_RE = re.compile(r"전투\s?당 (?:최대 )?(\d+)\s?(?:회|번)")
_FREE_RE = re.compile(r"무작위 대상에게 (?:사용|일방공격)|일방공격 명령")
_TRIG_RE = re.compile(r"(?:대기 ?해제|복귀|사망|1명|없)\S*면,?")   # 등장·퇴각 줄의 발동 조건 자체 (일어나는 횟수 w 로 따로 센다)
_BRACKET_RE = re.compile(r"\[([^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)?)\]")


def parse_lines(text):
    """설명문을 효과 줄로 나눈다. 쉼표로 끝난 줄은 다음 줄과 합친다(조건과 효과가 두 줄에 걸친 경우)."""
    out = []
    for l in (text or "").split("\n"):
        l = l.strip()
        if not l:
            continue
        if out and out[-1].endswith(","):
            out[-1] = out[-1] + " " + l
        else:
            out.append(l)
    return out


def event_kind(l):
    """등장·퇴각 효과 줄의 종류. count(대기 인원을 세는 효과, 시너지에서 셈), last(대기가 다 나왔거나 마지막 1명), die(자신 사망 후 다음 대기에게),
    ally_entry(다른 아군 등장에 반응), self_entry(자신이 대기 해제·복귀로 등장), retreat(자신 퇴각). 해당 없으면 None."""
    if "대기 인원" in l and "편성" in l:
        return "count"
    if "전부 포함" in l or "복귀할 인격이 없" in l:
        return "last"
    if "자신이 사망" in l and ("대기" in l):
        return "die"
    if ("자신을 제외한" in l and ("대기" in l or "복귀" in l)) or re.search(r"대기 ?해제되는 (?:인원|인격)", l):
        return "ally_entry"
    if ("퇴각" in l and "다시 전투에 참여" in l) or re.search(r"대기 ?해제(?: 또는 복귀로 등장|되었거나| 시)", l):
        return "self_entry"
    if re.search(r"퇴각(?:할 때| 시)", l):
        return "retreat"
    return None


def line_value(l, event=False, cfg=None):
    """줄 하나의 값 (피해 몫). (표 값, 고유 자원 값, 공짜 행동 값).
    표: 피해량 +N% = N/100, 공격 레벨 +N = N/(N+25), 위력 +N·[피해량 증가] N = 0.05N, 합 위력 +N = 0.03N, 키워드·[호흡]·[충전]·[신속] N = 0.02N,
    적에게 약화 0.03, 방어 레벨·보호·회복·보호막 0.02, 그 밖 효과 0.01. 괄호 설명 줄, 제약 줄(않음, 불가)은 0. 받는 피해량 증가는 세지 않는다.
    event=True 면 표에 없는 고유 자원을 얻는 줄은 resource, 공짜 스킬·일방공격은 free_skill."""
    c = {**SB_DEFAULT, **(cfg or {})}
    s = l.strip().lstrip("-·").strip()
    if not s or s[0] in "(（" or "않음" in s or "불가" in s:
        return 0.0, 0.0, 0.0
    v = 0.0
    m = re.search(r"(?<!받는 )피해량 \+" + _NUM + "%", s)
    if m:
        v += float(m.group(1)) / 100
    elif re.search(r"(?<!받는 )피해량 \+\(", s):
        m = re.search(r"최대 " + _NUM + "%", s)
        v += float(m.group(1)) / 100 if m else 0.05
    for m in re.finditer(r"공격 레벨 (?:증가\]?(?:를|을)? ?|\+)" + _NUM, s):
        n = float(m.group(1))
        v += n / (n + 25)
    for m in re.finditer(r"(?:코인|최종|기본|공격|관통|참격|타격) 위력 (?:증가\]?(?:를|을)? ?|\+)" + _NUM, s):
        v += 0.05 * float(m.group(1))
    for m in re.finditer(r"피해량 증가\]?(?:를|을)? ?" + _NUM, s):
        v += 0.05 * float(m.group(1))
    for m in re.finditer(r"합 위력 (?:증가\]?(?:를|을)? ?|\+)" + _NUM, s):
        v += 0.03 * float(m.group(1))
    kw = sum(0.02 * float(m.group(2)) for m in _KW_RE.finditer(s))
    v += min(kw, 0.12)
    if _DEBUFF_RE.search(s) and ("적" in s or "대상" in s):
        v += 0.03
    if re.search(r"방어 레벨 증가|\[보호\]|보호 \d|회복|보호막|받는 피해량 -", s):
        v += 0.02
    res = free = 0.0
    if event:
        if re.search(r"얻|부여|최대가", s) and any(not any(w in b for w in _STD) for b in _BRACKET_RE.findall(s)):
            res = c["resource"]
        if _FREE_RE.search(s):
            free = c["free_skill"]
    if v == 0 and res == 0 and free == 0 and re.search(r"부여|얻|증가|감소|\+\d|회복", s):
        v = 0.01
    return v, res, free


def line_cond(l, cfg=None):
    """조건 배수: 조건(이면, 경우, 마다, ~시 등)이 있거나 '-'로 시작하는 덧붙임 줄이면 cond_factor. '전투당 N회'는 N/turns 를 더 곱한다."""
    c = {**SB_DEFAULT, **(cfg or {})}
    s = l.strip()
    f = c["cond_factor"] if (s.startswith("-") or _COND_RE.search(s)) else 1.0
    m = _PER_FIGHT_RE.search(s)
    if m:
        f *= min(1.0, int(m.group(1)) / c["turns"])
    return f


def line_receivers(l, assoc_names):
    """받는 사람: ('n', 수) 또는 ('assoc', 소속). 'X 소속 아군' = 출전 중 X 소속 수, '아군 N명' N, '모든 아군'·'아군의' 7, 그 밖 1."""
    for a in assoc_names:
        if f"{a} 소속 아군" in l:
            return ("assoc", a)
    m = re.search(r"아군 (\d+)명", l)
    if m:
        return ("n", int(m.group(1)))
    if "아군 둘" in l:
        return ("n", 2)
    if "아군 셋" in l:
        return ("n", 3)
    if "가장" in l or "1명" in l or "편성 순서" in l:
        return ("n", 1)
    if "모든 아군" in l or "아군의 " in l:
        return ("n", 7)
    return ("n", 1)


class Standby:
    """대기 5명의 가치와 순서.

    ctx: Context (K, team_q, assoc_of). sup_of: {id: [(조건, [서포트 패시브 줄])]} (사망·마지막 줄 제외).
    ev_of: {id: [(종류, 줄, 조건 또는 None)]} 전투 패시브의 등장·퇴각 줄과 서포트 패시브의 사망·마지막 줄.
    score_deck / score_mirror: {id: 점수}. slots: {id: 자리 수}.
    """

    def __init__(self, ctx, sup_of, ev_of, score_deck, score_mirror, slots, cfg=None, dep=None):
        c = {**SB_DEFAULT, **(cfg or {})}
        self.ctx, self.c, self.slots = ctx, c, slots
        self.dep = dep or (lambda i, team: 0.0)    # 소속 의존 할인 (출전 팀에 그 소속 팀원이 모자란 만큼, 인격 점수 단위)
        self.sd, self.sm = score_deck, score_mirror
        self.p = list(c["entry_prob"])
        self.e = [x * c["entry_time"] for x in self.p]
        out = sum(self.p)
        self.q_ret = out / 7 * c["retreat_share"]
        self.q_die = out / 7 * (1 - c["retreat_share"])
        self.CAP = c["cap"]
        self._fit = {}
        names = sorted({a for v in ctx.assoc_of.values() for a in v if len(a) >= 2}, key=len, reverse=True)
        self.sup = {}
        for i, lst in sup_of.items():
            self.sup[i] = []
            for cond, lines in lst:
                ps = []
                for l in lines:
                    v, _, _ = line_value(l, False, c)
                    v *= line_cond(l, c)
                    if v > 0:
                        ps.append((v, line_receivers(l, names), l))
                self.sup[i].append((cond, ps))
        self.ev = {}
        for i, lst in ev_of.items():
            for kind, l, cond in lst:
                v, res, free = line_value(l, True, c)
                dur = 0.5 if "매 턴" in l else 1 / c["turns"]
                x = (v * dur + res + free) * line_cond(_TRIG_RE.sub("", l), c)
                if x > 0:
                    self.ev.setdefault(i, []).append((kind, x, line_receivers(l, names), cond, l))

    def _n(self, spec, cnt):
        return min(7, cnt.get(spec[1], 0)) if spec[0] == "assoc" else spec[1]

    def _cnt(self, team):
        cnt = Counter()
        for j in team:
            for a in self.ctx.assoc_of.get(j, []):
                cnt[a] += self.slots[j]
        return cnt

    def _val(self, v, n):
        return self.ctx.K / 7 * n * math.log(1 + v)

    def support(self, i, team, tq, cnt=None):
        """서포트 패시브 값 (점수 단위)과 평균 발동률. 발동률은 출전 7명의 스킬로 계산한다."""
        cnt = cnt if cnt is not None else self._cnt(team)
        tot, rates = 0.0, []
        for cond, ps in self.sup.get(i, []):
            r = passive_rate(cond, tq)
            rates.append(r)
            tot += r * sum(self._val(v, self._n(spec, cnt)) for v, spec, _ in ps)
        return tot, (sum(rates) / len(rates) if rates else None)

    def weight(self, kind, pos):
        """한 전투에 그 일이 일어나는 기대 횟수. pos = 대기 위치(0부터), None 이면 평균 위치, 'team' 이면 출전."""
        if pos == "team":
            return {"self_entry": self.q_ret, "ally_entry": sum(self.p) + 6 * self.q_ret, "retreat": self.q_ret,
                    "die": self.q_die, "last": self.p[-1]}.get(kind, 0.0)
        pk = sum(self.p) / len(self.p) if pos is None else self.p[min(pos, len(self.p) - 1)]
        return {"self_entry": pk, "last": self.p[-1]}.get(kind, 0.0)

    def events(self, i, pos, team, tq, cnt=None, once=False):
        """등장·퇴각 효과 값 (점수 단위). once=True 면 자신 등장 효과 1회 값(대기 점수용)."""
        cnt = cnt if cnt is not None else self._cnt(team)
        tot = 0.0
        for kind, x, spec, cond, _ in self.ev.get(i, []):
            if once:
                w = 1.0 if kind == "self_entry" else 0.0
            else:
                w = self.weight(kind, pos)
            if w <= 0:
                continue
            r = passive_rate(cond, tq) if cond else 1.0
            tot += w * r * self._val(x, self._n(spec, cnt))
        return tot

    def fit(self, i, team):
        """나와서 싸울 때 덱 시너지 변화 (점수 단위, 사용자 지시 2026-12-02 "거미집덱 서포트 인격에 거미집 인격 넣고 그래야지").
        = (출전 팀과의 짝 점수 − 출전 1명이 팀과 맺은 평균 짝 점수) x point_weight x 상한 비율. 쓰러진 평균 출전 인원의 연결을 대기 인원이 얼마나 이어받는지."""
        k = frozenset(team)
        if k not in self._fit:
            ctx = self.ctx
            tot = [sum(ctx.pair_link(j, x) for x in team if x != j) for j in team]
            avg = sum(tot) / len(tot) if tot else 0.0
            raw = ctx.SW * ctx.raw_points(team)
            self._fit[k] = (avg, min(1.0, ctx.CAP / raw) if raw > 0 and ctx.CAP is not None else 1.0)
        avg, f = self._fit[k]
        n = len(team)
        mine = sum(self.ctx.pair_link(i, x) for x in team if x != i) * (n - 1) / n if n else 0.0   # 쓰러진 1명을 뺀 나머지와의 연결 (평균)
        return f * self.ctx.SW * (mine - avg)

    def key(self, i, team, tq, cnt=None):
        """대기 점수 (인격 점수 단위) = score_deck − 소속 의존 할인 + 7 x (서포트 + 자신 등장 효과 1회 값 + 덱과 이어지는 정도). 높은 인격부터 대기 1번."""
        return self.sd[i] - self.dep(i, team) + 7 * (self.support(i, team, tq, cnt)[0] + self.events(i, None, team, tq, cnt, once=True) + self.fit(i, team))

    def order(self, bench, team, tq=None, cnt=None):
        tq = tq if tq is not None else self.ctx.team_q(team)
        cnt = cnt if cnt is not None else self._cnt(team)
        return sorted(bench, key=lambda i: (-self.key(i, team, tq, cnt), i))

    def pick(self, i, team, tq, base, cnt=None):
        """대기 후보 고르기용 값 (평균 위치 기준)."""
        es = sum(self.e) / len(self.e) * self.slots[i]
        return es * ((self.sd[i] - self.dep(i, team) - base) / 7 + self.fit(i, team)) + self.support(i, team, tq, cnt)[0] + self.events(i, None, team, tq, cnt)

    def value(self, team, bench, base, mbase=None, detail=False):
        """대기 가치 (점수 단위, ±cap 으로 자름). detail=True 면 dict(total, total_m, raw, clipped, bench(순서), rows, items)."""
        tq = self.ctx.team_q(team)
        cnt = self._cnt(team)
        bench = self.order(bench, team, tq, cnt)
        pos, repl, repl_m, sup, ev = 0, 0.0, 0.0, 0.0, 0.0
        rows = []
        for i in bench:
            es = sum(self.e[pos:pos + self.slots[i]])
            dp, ft = self.dep(i, team), self.fit(i, team)
            rp = es * ((self.sd[i] - dp - base) / 7 + ft)
            rm = es * ((self.sm[i] - dp - mbase) / 7 + ft) if mbase is not None else 0.0
            s, r = self.support(i, team, tq, cnt)
            x = self.events(i, pos, team, tq, cnt)
            repl, repl_m, sup, ev = repl + rp, repl_m + rm, sup + s, ev + x
            if detail:
                rows.append({"id": i, "pos": pos + 1, "key": round(self.key(i, team, tq, cnt), 3), "repl": round(rp, 4), "sup": round(s, 4),
                             "rate": None if r is None else round(r, 3), "ev": round(x, 4), "dep": round(dp, 3), "fit": round(es * ft, 4)})
            pos += self.slots[i]
        ev_team = {}
        for i in team:
            x = self.events(i, "team", team, tq, cnt)
            ev += x
            if x >= 5e-4:
                ev_team[i] = x
        raw = repl + sup + ev
        total = max(-self.CAP, min(self.CAP, raw))
        if not detail:
            return round(total, 4)
        total_m = max(-self.CAP, min(self.CAP, repl_m + sup + ev))
        fit_n = sum(1 for r_ in rows if r_["fit"] > -1e-4)
        items = [["대기 교체", round(repl, 3), f"대기 1~5번이 나와서 싸우는 몫: 출전 평균과의 점수 차이 + 덱 시너지를 이어받는 정도 (덱과 평균만큼 이어지는 대기 {fit_n}명)"],
                 ["대기 서포트", round(sup, 3), f"대기 {len(rows)}명의 서포트 패시브 (발동률 반영)"],
                 ["등장·퇴각 효과", round(ev, 3), (f"대기 해제·복귀·퇴각·쓰러짐 때 켜지는 효과 {n_ev}명" if (n_ev := sum(1 for r_ in rows if r_['ev'] >= 5e-4) + len(ev_team))
                                                  else "이 편성에는 대기 해제·복귀·퇴각 때 켜지는 효과가 거의 없음")]]
        return {"total": round(total, 3), "total_m": round(total_m, 3), "raw": round(raw, 3), "clipped": abs(raw) > self.CAP,
                "bench": bench, "rows": rows, "items": items, "ev_team": {str(i): round(x, 4) for i, x in ev_team.items()}}


# ── 덱 E.G.O 편성 (사용자 지시 2026-12-02 "이제 조합에 에고도 반영해봐") ──
EGO_DEFAULT = {"weight": 0.3, "kw_weight": 1.0, "psv_kw": 0.5, "link_weight": 1.0, "cls_link": 0.5, "aff_weight": 1.0,
               "turns": 10, "uses_ref": 1.0, "key_min": 3, "res_gain": 0.5}
EGO_GRADES = ("ZAYIN", "TETH", "HE", "WAW")
_EGO_RES_RE = re.compile(r"E\.G\.O\s*자원[^\n]*?(얻|획득)")
_BRACKET_ANY_RE = re.compile(r"\[[^\]]*\]")   # 466행 _BRACKET_RE(이름 포획)를 가리지 않도록 다른 이름
_PAREN_RE = re.compile(r"\([^)]*\)")


def ego_res_gain(text):
    """설명문에 E.G.O 자원을 얻는 줄이 있는가 ("획득할 수 없음" 같은 줄은 빼고)."""
    return any(_EGO_RES_RE.search(l) and "없" not in l for l in text.split("\n"))


class EgoPlan:
    """덱마다 출전 수감자별로 등급(ZAYIN·TETH·HE·WAW)마다 E.G.O 하나를 고르고, 그 편성의 값을 덱 점수에 더한다.

    egos: [{id, sinner, grade, score, score_m, cost {죄악: 개수}, kws {각성 스킬 키워드}, names [E.G.O·각성 스킬 이름], psv (패시브 설명)}].
    parts_of: {인격 id: [{sinner, share {죄악: 스킬 덱 비율}, wild (E.G.O 자원을 얻는 효과), title, text}]} (짝 인격은 둘).
    kw_of: {인격 id: {키워드}}. slots: {인격 id: 자리 수}.

    E.G.O 한 개의 값 = 종합 점수 + kw_weight x 덱 키워드 맞음 + link_weight x 인격과 이어짐 − aff_weight x (1 − 자원 여유).
    - 덱 키워드: 출전 key_min 자리 이상이 쓰는 키워드, 세기 = 자리 수 / 7. 각성 스킬이 그 키워드를 쓰면 1, 패시브가 [키워드]를 말하면 psv_kw (합은 1까지).
    - 인격과 이어짐: 같은 수감자의 출전 인격 설명문이 E.G.O 이름을 말하거나(괄호 속 상태 이름 제외) E.G.O 패시브가 인격 이름을 말하면 1,
      E.G.O 패시브의 "[K 인격]" 을 출전 인격이 K 키워드로 채우면 cls_link.
    - 자원 여유: 출전 인격들의 스킬 덱 죄악 비율 합(한 턴 자원) x turns 턴을 출전 수감자 수로 나눈 몫으로 쓸 수 있는 횟수 / uses_ref (1까지).
      E.G.O 자원을 얻는 효과가 있는 인격은 한 턴 res_gain 개를 모자란 속성에 더한다.
    수감자 값 = 등급별 가장 좋은 E.G.O 값의 평균. 덱 E.G.O 점수 = weight x (출전 수감자 값 합 / 7 − 기준값).
    기준값 = 일곱 죄악 자원이 고르게 나오고 덱 키워드·이어짐이 없을 때 열두 수감자 값의 평균.
    """

    def __init__(self, egos, parts_of, kw_of, slots, cfg=None):
        self.c = c = {**EGO_DEFAULT, **(cfg or {})}
        self.parts_of, self.kw_of, self.slots = parts_of, kw_of, slots
        self.by = {}
        for e in egos:
            self.by.setdefault(e["sinner"], {}).setdefault(e["grade"], []).append(e)
        self.egos = {e["id"]: e for e in egos}
        ns = lambda t: re.sub(r"\s+", "", t or "")
        titles = sorted({ns(p["title"]) for ps in parts_of.values() for p in ps if len(ns(p["title"])) >= 2}, key=len, reverse=True)
        self.link_of = {}
        for i, ps in parts_of.items():
            lk = {}
            for p in ps:
                txt = ns(_BRACKET_ANY_RE.sub("", p["text"] or ""))
                for t in titles:
                    txt = txt.replace(t, "#")
                tn = ns(p["title"])
                for g in self.by.get(p["sinner"], {}).values():
                    for e in g:
                        psv = ns(e["psv"])
                        v = 0.0
                        # 이름의 [한자]·(원어) 꼬리는 떼고 비교 ("오혈읍루 - 종[終]" ↔ 설명문 "‘오혈읍루 - 종’")
                        nms = {ns(_PAREN_RE.sub("", _BRACKET_ANY_RE.sub("", n))) for n in e["names"]}
                        # '[가주 후보 이스마엘 전용 상시 효과]': 칭호가 짧아도(가주 후보) 전용 묶음이면 이어짐 (2026-12-11)
                        if any(len(n) >= 2 and n in txt for n in nms) or (len(tn) >= 5 and tn in psv) or f"{tn}{ns(p['sinner'])}전용" in psv:
                            v = 1.0
                        elif any(f"[{k}인격]" in psv for k in kw_of.get(i, ())):
                            v = c["cls_link"]
                        if v:
                            lk[e["id"]] = max(lk.get(e["id"], 0.0), v)
            self.link_of[i] = lk
        even = {s: 1.0 for s in ("분노", "색욕", "나태", "탐식", "우울", "오만", "질투")}
        self.REF = {m: sum(self._sinner(s, None, even, 0.0, 7, {}, m)[0] for s in self.by) / max(1, len(self.by)) for m in (False, True)}
        self._cache = {}

    def afford(self, e, sup, wild, n):
        cost = e["cost"]
        if not cost:
            return 1.0
        share = self.c["turns"] / max(1, n)
        uses = min(share * (sup.get(k, 0.0) + wild / len(cost)) / v for k, v in cost.items() if v > 0)
        return max(0.0, min(1.0, uses / self.c["uses_ref"]))

    def kw_fit(self, e, keys):
        v = sum(w * ((1.0 if k in e["kws"] else 0.0) + (self.c["psv_kw"] if f"[{k}]" in e["psv"] else 0.0)) for k, w in keys.items())
        return min(1.0, v)

    def fit(self, e, i, sup, wild, n, keys, mirror=False):
        """(값, 자원 여유, 키워드 맞음, 이어짐)."""
        a = self.afford(e, sup, wild, n)
        kw = self.kw_fit(e, keys)
        lk = self.link_of.get(i, {}).get(e["id"], 0.0) if i is not None else 0.0
        c = self.c
        v = (e["score_m"] if mirror else e["score"]) + c["kw_weight"] * kw + c["link_weight"] * lk - c["aff_weight"] * (1 - a)
        return v, a, kw, lk

    def _sinner(self, s, i, sup, wild, n, keys, mirror=False):
        """수감자 s (출전 인격 i) 의 값과 등급별 고른 E.G.O [[등급, id, 값, 자원 여유, 키워드, 이어짐]]."""
        picks = []
        for g in EGO_GRADES:
            es = self.by.get(s, {}).get(g, [])
            if not es:
                continue
            best = max(((self.fit(e, i, sup, wild, n, keys, mirror), -e["id"], e) for e in es), key=lambda x: (x[0][0], x[1]))
            (v, a, kw, lk), _, e = best
            picks.append([g, e["id"], round(v, 3), round(a, 2), round(kw, 2), lk])
        return (sum(p[2] for p in picks) / len(picks) if picks else 0.0), picks

    def state(self, team):
        sup, wild = Counter(), 0.0
        nk = Counter()
        who = {}
        for i in team:
            for p in self.parts_of.get(i, []):
                for k, v in p["share"].items():
                    sup[k] += v
                wild += self.c["res_gain"] if p["wild"] else 0.0
                who[p["sinner"]] = i
            for k in self.kw_of.get(i, ()):
                nk[k] += self.slots.get(i, 1)
        keys = {k: min(1.0, v / 7) for k, v in nk.items() if v >= self.c["key_min"]}
        return sup, wild, keys, who

    def value(self, team, detail=False, mirror=False):
        """덱 E.G.O 점수. detail=True 면 dict(score, score_m, raw, keys, supply, loadout [[수감자, 인격 id, 고른 E.G.O 목록]])."""
        key = (frozenset(team), mirror, detail)
        if key in self._cache:
            return self._cache[key]
        sup, wild, keys, who = self.state(team)
        n = len(who)
        tot, tot_m, load = 0.0, 0.0, []
        for s in sorted(who):
            v, picks = self._sinner(s, who[s], sup, wild, n, keys, mirror)
            tot += v
            if detail:
                tot_m += self._sinner(s, who[s], sup, wild, n, keys, True)[0]
                load.append([s, who[s], picks])
        W = self.c["weight"]
        sc = W * (tot / 7 - self.REF[mirror])
        if not detail:
            out = round(sc, 4)
        else:
            out = {"score": round(sc, 3), "score_m": round(W * (tot_m / 7 - self.REF[True]), 3), "raw": round(tot / 7, 3),
                   "keys": {k: round(v, 2) for k, v in keys.items()}, "supply": {k: round(v, 2) for k, v in sorted(sup.items(), key=lambda x: -x[1])},
                   "wild": round(wild, 2), "loadout": load}
        self._cache[key] = out
        return out
