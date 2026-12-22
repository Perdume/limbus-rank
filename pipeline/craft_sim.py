"""도상구축: 적 상성과 한 판 모의 실행 (2026-12-04 사용자 요청 "도상구축 계산하도록 해봐"). craft.py 가 불러 쓴다.

1. 적 상성 (enemy_pool, matchup)
   도상구축 적 편성(schema-craft-catalog enemySetList, schema-craft-enemy-set) 132종의 물리·죄악 내성으로, 인격 스킬이
   도상마다 평균 몇 배 피해를 주는지 잰다. 내성 -> 피해 보정은 위키 피해 공식(물리·죄악 보정을 더함, 1 미만은 절반):
   보정 = 1 + f(물리) + f(죄악), f(x) = x-1 (x>=1), (x-1)/2 (0<=x<1), -0.5 (x<0).
   적 가중 = 체력(그 도상 레벨) x 수, 일반 전투·정예·보스 전투 수로 나눔. 환상체는 부위 내성을 체력 가중 평균.

2. 한 판 모의 실행 (Run)
   원본 규칙(schema-craft-dials LimtoScenarioDials·LimtoPackDials·LimtoMapDials·LimtoRewardDials, schema-craft)을 그대로 쓰고,
   데이터에 없는 진행(도상마다 일반 전투 수, 팩 라벨 고르는 법, 카드 동기화 처리, 플레이어 선택)은 config.json craft.run 가정값.
   - 시작: 인격 4명, 코스트 합 6, 동기화 1. 편성 상한 도상별 5/7/9/12, 출격 5/6/7/8/8.
   - 일반 전투: 팩 3개 중 하나 (라벨 키워드 75%·소속 20%·수감자 5%, 키워드는 60% 덱 주력), 팩 등급은 도상별 확률,
     카드 코스트는 등급별 확률, 카드 동기화는 도상별 확률, 카드 구성(인격 3장 중 1장 + E.G.O 2장 중 1장 / 인격 5장 중 2장 / E.G.O 5장 중 2장)도 도상별 확률.
   - 정예: 7장 중 3장 팩 + 정예 보상(조각 3개 또는 동기화 3단계 키워드 인격). 휴식: 동기화 +1. 도상 보스: 동기화 +1 과 무작위 팩.
   - 유혹(3도상 50%, 4·5도상 합쳐 50%): 코스트 4~6 인격을 동기화 2로.
   - 같은 인격 카드는 조각(카드 동기화 1/2/3 -> 조각 1/2/3, 동기화 1->2->3->4 에 2/3/3개), 더 높은 동기화 카드면 그 단계로.
   - E.G.O·기프트·이벤트·도상 왜곡·재도전은 넣지 않는다. 모든 인격 보유(동기화 4 상한)로 본다.
   플레이어는 목표 편성(덱 12명)이 있으면 그 인격에 target_bonus 를 얹어 가장 이득인 팩·카드를 고른다.
"""
import collections
import glob
import json
import math
import os
import random

SINS = ["CRIMSON", "SCARLET", "AMBER", "SHAMROCK", "AZURE", "INDIGO", "VIOLET"]
KW_CODE = {"Combustion": "화상", "Laceration": "출혈", "Vibration": "진동", "Burst": "파열", "Sinking": "침잠", "Breath": "호흡", "Charge": "충전"}


def res_mod(x):
    if x < 0:
        return -0.5
    if x < 1:
        return (x - 1) / 2
    return x - 1


def _load_list(paths):
    out = {}
    for f in paths:
        try:
            for u in json.load(open(f, encoding="utf-8"))["list"]:
                out.setdefault(u["id"], u)
        except Exception:  # noqa: BLE001  (형식이 다른 파일은 건너뜀)
            continue
    return out


def enemy_pool(st, cat, enemy_sets, dials, cr, run_cfg):
    """도상(1~5)마다 [(물리 내성 dict, 죄악 내성 dict, 가중)] 와 도상별 요약."""
    # 파일 이름 순 (같은 id 는 먼저 읽은 쪽이 남으므로 운영체제마다 순서가 같아야 함)
    units = _load_list(sorted(glob.glob(os.path.join(st, "enemy", "*.json"))) + sorted(glob.glob(os.path.join(st, "abnormality-unit", "*.json"))))
    parts = _load_list(sorted(glob.glob(os.path.join(st, "abnormality-part", "*.json"))) + sorted(glob.glob(os.path.join(st, "part", "*.json"))))
    sets = {s["id"]: s for s in enemy_sets}
    lv = dials["LimtoEnemyLevelDials"]

    def resists(u, level):
        """[(물리, 죄악, 체력)] : 일반 적은 1개, 환상체는 부위마다."""
        srcs = [u] if u.get("resistInfo") else [parts[p] for p in u.get("abnormalityPartList", []) if p in parts and parts[p].get("resistInfo")]
        out = []
        for s in srcs:
            ri = s["resistInfo"]
            atk = {r["type"]: r["value"] for r in ri.get("atkResistList", [])}
            sin = {r["type"]: r["value"] for r in ri.get("attributeResistList", [])}
            hp = s.get("hp", {}).get("defaultStat", 100) + s.get("hp", {}).get("incrementByLevel", 0) * level
            out.append((atk, sin, max(hp, 1)))
        return out

    def set_units(sid, seg, kind):
        s = sets.get(sid)
        if not s:
            return []
        level = lv.get(f"F{seg}{kind}", 40) + s.get("levelOffset", 0)
        rows = []
        for e in s["enemies"] + s.get("refill", []):
            u = units.get(e["unitId"])
            if u:
                rows += [(a, b, h * e.get("count", 1)) for a, b, h in resists(u, level)]
        tot = sum(h for _, _, h in rows) or 1
        return [(a, b, h / tot) for a, b, h in rows]

    n_normal, n_elite = run_cfg["normal_battles"], run_cfg["elite_battles"]
    fb = cr.get("finalBossList", [])
    pool = {}
    for seg in range(1, 6):
        lists = {e["roomType"]: e["enemySetIds"] for e in cat["enemySetList"] if seg in e["sections"]}
        groups = [("NORMAL", "Normal", n_normal[seg - 1]), ("ELITE", "Elite", n_elite[seg - 1]),
                  ("SECTION_BOSS", "Boss", 1 if seg < 5 else 0)]
        rows = []
        for rt, kind, n in groups:
            ids_ = lists.get(rt, [])
            for sid in ids_:
                rows += [(a, b, w * n / len(ids_)) for a, b, w in set_units(sid, seg, kind)]
        if seg == 5 and fb:   # 최종 보스: 기본(쥰) 절반, 고를 수 있는 다른 보스 절반 (가정)
            dflt = [b for b in fb if b.get("isDefault")]
            other = [b for b in fb if not b.get("isDefault")]
            for grp, share in ((dflt, 0.5), (other, 0.5)):
                for b in grp:
                    rows += [(a, s_, w * share / len(grp)) for a, s_, w in set_units(b["enemySetId"], 5, "Boss")]
        tot = sum(w for _, _, w in rows) or 1
        pool[seg] = [(a, b, w / tot) for a, b, w in rows]
    summary = {}
    for seg, rows in pool.items():
        summary[seg] = {"atk": {t: round(sum(w * (1 + res_mod(a.get(t, 1))) for a, _, w in rows), 3) for t in ("SLASH", "PENETRATE", "HIT")},
                        "sin": {t: round(sum(w * (1 + res_mod(b.get(t, 1))) for _, b, w in rows), 3) for t in SINS}}
    return pool, summary


def matchup(ident, pool):
    """인격의 공격 스킬(덱 장수 x 기대 피해 가중)이 도상마다 받는 평균 내성 보정 배율. {seg: 배율}."""
    sk = [(s.get("atk_type"), s.get("sin"), s.get("deck_count", 0) * max((s.get("metrics") or {}).get("dmg_sp45", 0) or 0, 0.1))
          for s in ident.get("skills", []) if s.get("deck_count", 0) > 0 and s.get("def_type") == "ATTACK"]
    tot = sum(w for _, _, w in sk) or 1
    out = {}
    for seg, rows in pool.items():
        out[seg] = sum(ws * w * (1 + res_mod(a.get(at, 1)) + res_mod(b.get(sn, 1))) for at, sn, ws in sk for a, b, w in rows) / tot if sk else 1.0
    return out


# ─────────────────────────── 한 판 모의 실행 ───────────────────────────

class Run:
    """도상구축 한 판 모의 실행기. E: {id: {cost, sinners, kw, assoc}}, val: {id: [None, s1, s2, s3, s4]} (덱 점수 눈금)."""

    def __init__(self, cat, dials, cr, E, val, rid, run_cfg):
        self.E, self.val, self.cfg = E, val, run_cfg
        # 빈자리 값: 점수는 평균 0 눈금이라 음수가 흔하다. 빈자리를 가장 약한 인격(동기화 1)보다 조금 아래로 두어 누구든 빈자리보다 낫게 한다.
        self.floor = min(s[1] for s in val.values()) - 0.25
        sc, pk, mp, rw = dials["LimtoScenarioDials"], dials["LimtoPackDials"], dials["LimtoMapDials"], dials["LimtoRewardDials"]
        self.sc, self.pk, self.mp, self.rw = sc, pk, mp, rw
        self.cr = cr
        self.col = {i: (0 if e["cost"] <= 1 else e["cost"] - 1) for i, e in E.items()}   # 코스트 칸: 0~1, 2, 3, 4, 5, 6
        self.by_col = collections.defaultdict(list)
        for i in E:
            self.by_col[self.col[i]].append(i)
        self.packs = []
        for p in cat["packDefinitionList"]:
            ids = sorted({rid(x) for x in p["personalityIds"] if rid(x) in E})
            if not ids:
                continue
            bc = collections.defaultdict(list)
            for i in ids:
                bc[self.col[i]].append(i)
            self.packs.append({"id": p["id"], "kind": p["labelKind"], "name": p["desc"], "ids": set(ids), "by_col": bc,
                               "grades": sorted(g["grade"] for g in p["gradeList"]),
                               "guar": {g["grade"]: g["labelGuaranteeCount"] for g in p["gradeList"]}})
        self.kw_packs = [p for p in self.packs if p["kind"] == "KEYWORD"]
        self.as_packs = [p for p in self.packs if p["kind"] == "ASSOCIATION"]
        self.sn_packs = [p for p in self.packs if p["kind"] == "SINNER"]
        self.fb = cr["pack"].get("tierFallbackOffsets", [0, -1, 1, -2, 2])
        self.frag_cost = sc["FragmentCostBySync"]          # 동기화 1->2, 2->3, 3->4 에 필요한 조각
        self.frag_card = pk["FragmentsByCardSync"]         # 카드 동기화 1/2/3 -> 조각 1/2/3
        self.temp = (cr.get("temptationList") or [{}])[0].get("slotList", [])
        self.temp_sync = rw.get("TemptOriginalSync", 2)

    # ── 확률 뽑기 ──
    @staticmethod
    def pick_w(rng, weights):
        t = rng.random() * sum(weights)
        for k, w in enumerate(weights):
            t -= w
            if t <= 0:
                return k
        return len(weights) - 1

    def draw_id(self, rng, by_col, col, avoid):
        for off in self.fb:
            c = col + off
            if 0 <= c <= 5:
                cand = [i for i in by_col.get(c, []) if i not in avoid]
                if cand:
                    return rng.choice(cand)
        return None

    def gen_cards(self, rng, pack, grade, seg, n):
        """팩 인격 카드 n장: [(id, 카드 동기화)]."""
        out, seen = [], set()
        g = min(pack["grades"], key=lambda x: abs(x - grade)) if pack["grades"] else grade
        guar = pack["guar"].get(g, 0)
        aff = self.pk["AffiliationSlotChanceBySegment"][seg - 1]
        for k in range(n):
            if pack["kind"] == "ASSOCIATION":
                lab = rng.random() < (aff[k] if k < len(aff) else 0)
            else:
                lab = k < guar or rng.random() < self.pk["LabelShare"]
            col = self.pick_w(rng, self.pk["ValueByGrade"][g - 1])
            i = self.draw_id(rng, pack["by_col"] if lab else self.by_col, col, seen)
            if i is None and lab:
                i = self.draw_id(rng, self.by_col, col, seen)
            if i is None:
                continue
            seen.add(i)
            cs = 1 + self.pick_w(rng, self.pk["CardSyncCurve"][seg - 1])
            out.append((i, cs))
        return out

    # ── 편성 값 ──
    def v(self, i, sync, frag=0):
        s = self.val[i]
        sync = max(1, min(4, sync))
        x = s[sync] - self.floor
        if sync < 4 and frag:
            x += (s[sync + 1] - s[sync]) * min(1.0, frag / self.frag_cost[sync - 1])
        return x + (self.tb if i in self.target else 0.0)

    def J(self, R, seg):
        """편성 목적값: 출격 인원은 그대로, 나머지(대기)는 standby_w 배."""
        vals = sorted((x for i, (s, f) in R.items() for x in [self.v(i, s, f)] * len(self.E[i]["sinners"])), reverse=True)
        n = self.sortie[seg - 1]
        return sum(vals[:n]) + self.cfg["standby_w"] * sum(vals[n:])

    def apply(self, R, i, cs, seg, frag_bonus=0):
        """카드 1장(인격 i, 동기화 cs)을 받은 편성(새 dict). 같은 수감자 다른 인격은 교체, 상한이면 가장 낮은 인격을 뺀다."""
        R = dict(R)
        if i in R:
            s, f = R[i]
            if cs > s:
                s = cs
            else:
                f += self.frag_card[cs - 1]
            f += frag_bonus
            while s < 4 and f >= self.frag_cost[s - 1]:
                f -= self.frag_cost[s - 1]
                s += 1
            R[i] = (s, f if s < 4 else 0)
            return R
        for j in [j for j in R if set(self.E[j]["sinners"]) & set(self.E[i]["sinners"])]:
            del R[j]
        R[i] = (cs, 0)
        cap = self.cap[seg - 1]
        while self.sinner_n(R) > cap:
            worst = min((j for j in R if j != i), key=lambda j: self.v(j, *R[j]))
            del R[worst]
        return R

    def sinner_n(self, R):
        return sum(len(self.E[i]["sinners"]) for i in R)

    def best_cards(self, R, cards, keep, seg):
        """카드 중 keep 장을 하나씩 가장 이득인 순서로 받는다 (이득 없으면 안 받음)."""
        cards = list(cards)
        for _ in range(keep):
            base = self.J(R, seg)
            best, bg = None, 1e-9
            for c in cards:
                if self.sinner_n(R) >= 12 and c[0] not in R and not any(set(self.E[j]["sinners"]) & set(self.E[c[0]]["sinners"]) for j in R):
                    continue
                g = self.J(self.apply(R, c[0], c[1], seg), seg) - base
                if g > bg:
                    best, bg = c, g
            if not best:
                break
            R = self.apply(R, best[0], best[1], seg)
            cards.remove(best)
        return R

    def want(self, R, i, seg):
        """팩 고르기용 빠른 이득 추정: 인격 i 카드(동기화 1.5 가정) 1장."""
        if i in R:
            s, f = R[i]
            return 0.0 if s >= 4 else (self.v(i, min(4, s + 1)) - self.v(i, s)) * 1.5 / self.frag_cost[s - 1]
        new = self.v(i, 1)
        rep = [j for j in R if set(self.E[j]["sinners"]) & set(self.E[i]["sinners"])]
        if rep:
            return max(0.0, new - sum(self.v(j, *R[j]) for j in rep))
        n = self.sinner_n(R)
        if n < self.sortie[seg - 1]:
            return new
        if n >= self.cap[seg - 1]:
            return max(0.0, new - min(self.v(j, *R[j]) for j in R))
        return max(new * self.cfg["standby_w"], 0.0)

    def pack_value(self, R, pack, grade, seg, W):
        g = min(pack["grades"], key=lambda x: abs(x - grade)) if pack["grades"] else grade
        cw = self.pk["ValueByGrade"][g - 1]
        tot = sum(cw)
        lab = pack["by_col"]
        share = 0.85 if pack["kind"] == "KEYWORD" else (0.4 if pack["kind"] == "ASSOCIATION" else self.pk["LabelShare"])
        val = 0.0
        for c, w in enumerate(cw):
            if not w:
                continue
            ids = lab.get(c, [])
            if ids:
                val += share * (w / tot) * sum(W.get(i, 0.0) for i in ids) / len(ids)
            gen = self.by_col.get(c, [])
            if gen:
                val += (1 - share) * (w / tot) * sum(W.get(i, 0.0) for i in gen) / len(gen)
        return val

    def offer_packs(self, rng, R, seg, elite):
        gw = self.mp["GradeWeightsBySegment" if elite else "GradeWeightsNormalBySegment"][seg - 1]
        kw_cnt = collections.Counter(k for i in R for k in self.E[i]["kw"])
        as_cnt = collections.Counter(a for i in R for a in self.E[i]["assoc"])
        out = []
        for _ in range(self.sc["PackChoiceCount"]):
            grade = 1 + self.pick_w(rng, gw)
            r = rng.random()
            if r < self.mp["AffiliationPackChance"]:
                cand = [p for p in self.as_packs if grade in p["grades"]] or self.as_packs
                fit = [p for p in cand if as_cnt.get(p["name"])]
                p = rng.choice(fit) if fit and rng.random() < self.pk["LabelFitShare"] else rng.choice(cand)
            elif r < self.mp["AffiliationPackChance"] + self.mp["SinnerPackChance"]:
                p = rng.choice(self.sn_packs)
            else:
                top = [p for p in self.kw_packs if kw_cnt and p["name"] == kw_cnt.most_common(1)[0][0]]
                p = top[0] if top and rng.random() < self.mp["DeckKeywordChance"] else rng.choice(self.kw_packs)
            out.append((p, grade))
        return out

    def battle(self, rng, R, seg, elite, st):
        offers = self.offer_packs(rng, R, seg, elite)
        W = {i: self.want(R, i, seg) for i in self.E if i in self.target or i in R or self.val[i][1] > self.floor_s1}
        p, grade = max(offers, key=lambda o: self.pack_value(R, o[0], o[1], seg, W))
        mix_rows = self.pk["MixElite" if elite else "MixNormal"]
        mix = mix_rows[self.pick_w(rng, self.pk["MixWeightsEliteBySegment" if elite else "MixWeightsNormalBySegment"][seg - 1])]
        n_id, keep_id = mix[0], mix[1]
        if not n_id:
            return R
        cards = self.gen_cards(rng, p, grade, seg, n_id)
        for c in cards:
            st["seen"][c[0]] = st["seen"].get(c[0], 0) + 1
        # 새로고침 기회로 쓸모없는 카드를 바꿔 본다 (카드마다 한 번, 비용 1 + 쓴 횟수/3)
        for k, c in enumerate(list(cards)):
            cost = 1 + st["swaps"] // self.pk["SwapCostEvery"]
            if st["rerolls"] < cost:
                break
            if self.J(self.apply(R, c[0], c[1], seg), seg) - self.J(R, seg) > 1e-9:
                continue
            nc = self.gen_cards(rng, p, grade, seg, 1)
            if nc:
                st["rerolls"] -= cost
                st["swaps"] += 1
                cards[k] = nc[0]
                st["seen"][nc[0][0]] = st["seen"].get(nc[0][0], 0) + 1
        return self.best_cards(R, cards, keep_id, seg)

    def sync_up(self, R, seg, cap):
        """동기화 +1: 가장 이득인 인격 하나 (동기화 cap 단계까지)."""
        best, bg = None, 0
        for i, (s, f) in R.items():
            if s < min(4, cap + 1):
                g = self.v(i, s + 1) - self.v(i, s, f)
                if g > bg:
                    best, bg = i, g
        if best:
            R = dict(R)
            R[best] = (R[best][0] + 1, R[best][1] if R[best][0] + 1 < 4 else 0)
        return R

    def elite_reward(self, rng, R, seg):
        """정예 보상: 조각 3개(가장 이득인 인격) 또는 동기화 3단계 키워드 인격(후보 3명) 중 이득이 큰 쪽."""
        best_R, best = R, self.J(R, seg)
        for i in R:
            R2 = self.apply(R, i, 1, seg, frag_bonus=self.rw["EliteFragmentAmount"] - self.frag_card[0])
            j = self.J(R2, seg)
            if j > best:
                best_R, best = R2, j
        kw_cnt = collections.Counter(k for i in R for k in self.E[i]["kw"])
        if kw_cnt:
            kw = kw_cnt.most_common(1)[0][0]
            pool = [i for i in self.E if kw in self.E[i]["kw"]]
            for i in rng.sample(pool, min(self.rw["EliteSwapChoices"], len(pool))):
                R2 = self.apply(R, i, self.rw["EliteKeywordSync"], seg)
                j = self.J(R2, seg)
                if j > best:
                    best_R, best = R2, j
        return best_R

    def temptation(self, rng, R, seg):
        best_R, best = R, self.J(R, seg)
        joined = {s for i in R for s in self.E[i]["sinners"]}
        for slot in self.temp:
            cw = [c for c in slot.get("costWeightList", []) if c["section"] == seg]
            if not cw:
                continue
            cost = cw[0]["costs"][self.pick_w(rng, cw[0]["weights"])]
            ok = {"EMPTY_SINNER": lambda e: not (set(e["sinners"]) & joined), "JOINED_SINNER": lambda e: bool(set(e["sinners"]) & joined)}.get(slot["kind"], lambda e: True)
            cand = [i for i, e in self.E.items() if e["cost"] == cost and ok(e)]
            if not cand:
                continue
            i = rng.choice(cand)
            R2 = self.apply(R, i, self.temp_sync, seg)
            j = self.J(R2, seg)
            if j > best:
                best_R, best = R2, j
        return best_R

    def start(self, cand_ids):
        """시작 편성: 코스트 합 StartBudget 이하 StartRosterSize 명(수감자 중복 없음), 동기화 1 값 + 목표 가산이 가장 큰 조합."""
        import itertools
        budget, size = self.sc["StartBudget"], self.sc["StartRosterSize"]
        cand = sorted(set(cand_ids), key=lambda i: -self.v(i, 1))
        best, bv = None, -1e9
        for n in (size, size - 1):
            for team in itertools.combinations(cand, n):
                if sum(len(self.E[i]["sinners"]) for i in team) != size or sum(self.E[i]["cost_sum"] for i in team) > budget:
                    continue
                ss = [s for i in team for s in self.E[i]["sinners"]]
                if len(set(ss)) != len(ss):
                    continue
                x = sum(self.v(i, 1) for i in team)
                if x > bv:
                    best, bv = team, x
        return list(best or [])

    def simulate(self, target, start, n, seed, tb):
        """목표 편성 target 으로 n 판. 반환: 도상별 편성 기록과 인격별 통계."""
        self.target, self.tb = set(target), tb
        self.cap, self.sortie = self.sc["RosterCapBySegment"], [min(self.sc["MaxSortieCap"], self.sc["StartSortieCap"] + k * self.sc["SortieCapPerSegment"]) for k in range(5)]
        self.floor_s1 = sorted((self.val[i][1] for i in self.E), reverse=True)[min(60, len(self.E) - 1)]
        rng = random.Random(seed)
        C = self.cfg
        runs = []
        for _ in range(n):
            R = {i: (self.sc["start"]["sync"] if isinstance(self.sc.get("start"), dict) else 1, 0) for i in start}
            st = {"rerolls": 0, "swaps": 0, "seen": {}}
            snaps = []
            for seg in range(1, 6):
                st["swaps"] = 0
                for _ in range(C["normal_battles"][seg - 1]):
                    R = self.battle(rng, R, seg, False, st)
                    st["rerolls"] += self.sc["RerollPerWin"]
                for _ in range(C["elite_battles"][seg - 1]):
                    R = self.battle(rng, R, seg, True, st)
                    R = self.elite_reward(rng, R, seg)
                    st["rerolls"] += self.sc["RerollPerWin"]
                if rng.random() < C["temptation_chance"][seg - 1]:
                    R = self.temptation(rng, R, seg)
                # 휴식(보스 앞): 동기화 +1 (4도상부터 4단계까지, 그 전에는 SmallSyncCap 단계까지)
                R = self.sync_up(R, seg, 3 if seg >= self.rw["RestFullSyncSegment"] else self.rw["SmallSyncCap"] - 1)
                snaps.append(dict(R))
                if seg < 5:   # 도상 보스 보상: 동기화 +1 과 무작위 팩 1개 (가장 흔한 보상 고르기 가정)
                    R = self.sync_up(R, seg, 3)
                    R = self.battle(rng, R, seg, False, st)
                    st["rerolls"] += self.sc["RerollPerWin"]
            runs.append({"snaps": snaps, "seen": st["seen"]})
        return runs


def summarize(run, runs, solo, syn=None, team=None):
    """모의 실행 결과 요약: 도상별 출격 평균 점수(목표 가산 없이, 빈자리는 run.floor) + 시너지 실현분, 완성(동기화 4단계 8명) 확률, 인격별 모은 확률·동기화."""
    n = len(runs)
    seg_v = [0.0] * 5
    got, sync_end, seen = collections.Counter(), collections.Counter(), collections.Counter()
    complete = 0
    syncs = []
    for r in runs:
        for k, R in enumerate(r["snaps"]):
            vals = sorted((x for i, (s, f) in R.items() for x in [solo[i][s]] * len(run.E[i]["sinners"])), reverse=True)
            ns = run.sortie[k]
            order = sorted(R, key=lambda i: -solo[i][R[i][0]])
            sortie_ids, used = [], 0
            for i in order:
                if used >= ns:
                    break
                sortie_ids.append(i)
                used += len(run.E[i]["sinners"])
            v = (sum(vals[:ns]) + max(0, ns - len(vals)) * run.floor) / ns   # 빈 출격 자리는 빈자리 값
            if syn and team:
                f = len(set(team) & set(sortie_ids)) / len(team)
                v += syn * f * f
            seg_v[k] += v / n
        last = r["snaps"][-1]
        complete += sum(1 for s, f in last.values() if s >= 4) >= run.sc["CompletionStage1Count"]
        syncs.append(sum(s for s, f in last.values()) / max(1, len(last)))
        for i, (s, f) in last.items():
            got[i] += 1
            sync_end[i] += s
        for i in r["seen"]:
            seen[i] += 1
    return {"seg_v": [round(x, 4) for x in seg_v], "complete": round(complete / n, 3), "avg_sync": round(sum(syncs) / n, 2),
            "got": {i: round(c / n, 3) for i, c in got.items()}, "sync_end": {i: round(sync_end[i] / got[i], 2) for i in got},
            "seen": {i: round(c / n, 3) for i, c in seen.items()}}
