"""V9 보강: 외부 평가와 크게 어긋나는 원인을 데이터로 확인한다 (2026-12-18). 네트워크 없음, 몇 초.

실행: python tools/verify/v9_diagnose.py  → 표준 출력(마크다운 조각) + LIMBUS_VERIFY_OUT/v9_diag_*.csv

1. 재구성: score_holistic = Σ w·z(c_k) / Σw + surv_adj_weight·surv_mix 를 metrics.json 열로 다시 만들어 값이 같은지 본다.
   같아야 아래 '바꿔 보기'가 실제 파이프라인과 같은 식 위에서 움직인다.
2. 바꿔 보기(ablation): 한 가지씩 빼거나 바꾼 점수가 외부 합의(최근 목록)와 얼마나 맞는지 Spearman ρ·날짜 통제 부분ρ,
   기준 대비 차이의 부트스트랩 95% 구간(인격을 다시 뽑기 2000회). 기준을 바꾸자는 제안이 아니라, 어긋남이 어느 성분에서 오는지 보는 진단이다.
   - c_k 는 (1 - sim_w)·(계산식 + 직접 읽은 보정 adj) + sim_w·sim_z 이다 (pipeline/score.py). 그래서 보정만 빼기, 시뮬만 빼기, 시뮬만 쓰기를 열로 되돌릴 수 있다.
3. 인격별 성분 몫: 크게 어긋난 인격마다 성분 하나를 평균(z=0)으로 돌리거나 보정·시뮬을 빼면 순위가 몇 칸 움직이는지,
   어느 것이 외부 쪽으로 가장 많이 옮기는지. v9.md (d) 의 진단 문장을 이 숫자로 확인한다.
4. 키워드 대조: Prydwen 인격 페이지의 특기 태그(Burn·Bleed·Tremor·Rupture·Sinking·Poise·Charge)와 우리 keywords 열.
"""
import csv
import importlib.util
import json
import math
import os
import random
import re
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("v9t", os.path.join(ROOT, "tests", "verify", "test_v9_external.py"))
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
OUT = os.environ.get("LIMBUS_VERIFY_OUT", "/tmp/limbus_verify_out")

CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
W = dict(CFG["presets"]["holistic"]["weights"])
SURV_W = CFG.get("assumptions", {}).get("surv_adj_weight", 0.2)
TAG_KW = {"Burn": "화상", "Bleed": "출혈", "Tremor": "진동", "Rupture": "파열", "Sinking": "침잠", "Poise": "호흡", "Charge": "충전"}
KEYS = {"c_damage": "dmg", "c_clash": "clash", "c_keyword": "kw", "c_support": "sup"}


def f(x, n=2):
    return "nan" if x is None or (isinstance(x, float) and math.isnan(x)) else ("%%.%df" % n) % x


def z_of(vals):
    xs = list(vals.values())
    mu = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs)) or 1.0
    return {i: (v - mu) / sd for i, v in vals.items()}


def score(rows, comp=None, weights=None, surv=None, extra=None):
    """comp: {c_k: {id: 값}} (없으면 metrics 값), surv: {id: surv_mix} 또는 False, extra: [(가중, {id: z})] 를 더함."""
    weights = W if weights is None else weights
    comp = comp or {}
    zs = {k: z_of(comp.get(k) or {i: r[k] for i, r in rows.items()}) for k in weights}
    tot = sum(weights.values())
    out = {}
    for i, r in rows.items():
        s = sum(w * zs[k][i] for k, w in weights.items()) / tot
        if surv is not False:
            s += SURV_W * (surv[i] if surv else r.get("surv_mix", 0.0))
        for w, zz in extra or []:
            s += w * zz[i]
        out[i] = s
    return out


def ranks(sc):
    return {i: n for n, i in enumerate(sorted(sc, key=lambda i: -sc[i]), 1)}


def rho_on(ids, a, b):
    return T.spearman([a[i] for i in ids], [b[i] for i in ids])


def partial_date(ids, a, b, rows):
    d = {i: T.date_num(rows[i]["updated"]) for i in ids}
    rab, rad, rbd = rho_on(ids, a, b), rho_on(ids, a, d), rho_on(ids, b, d)
    return T.partial(rab, rad, rbd)


def boot_diff(ids, base, var, ext, n=2000, seed=0):
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        s = [rnd.choice(ids) for _ in ids]
        out.append(T.spearman([var[i] for i in s], [ext[i] for i in s]) - T.spearman([base[i] for i in s], [ext[i] for i in s]))
    out.sort()
    return out[int(0.025 * n)], out[int(0.975 * n)]


DEBUFFS = ("속박", "마비", "취약", "공격 레벨 감소", "방어 레벨 감소", "공격 위력 감소", "수비 위력 감소", "위력 감소", "피해량 감소", "받는 피해량 증가",
           "참격 취약", "관통 취약", "타격 취약", "무장 해제", "침묵")   # pipeline/score.py 와 같은 목록
SUP_PARTS = {"sup_passive_ally": 0.3, "sup_support_ally": 0.15, "sup_skill_ally": 0.2, "sup_debuffs": 0.15, "sup_polar": 0.2}


def id_texts():
    """pipeline/score.py text_of 와 같은 글: 패시브·서포트 패시브·스킬·추가 스킬 설명 + 코인 설명."""
    out = {}
    for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8")):
        out[i["id"]] = " ".join([p["desc_kr"] for p in i["passives"] + i.get("support_passives", [])]
                                + [s_["desc_kr"] for s_ in i["skills"] + i.get("extra_skills", [])]
                                + [d for s_ in i["skills"] + i.get("extra_skills", []) for c in s_["coins"] for d in c["desc_kr"]])
    return out


def debuff_count(txt, plain=True):
    """지금 식은 '[취약' 처럼 대괄호로 시작하는 꼴만 센다. plain=True 면 '취약 5 부여' 같은 대괄호 없는 부여 문장도 센다."""
    n = 0
    for w in DEBUFFS:
        if "[" + w in txt or (plain and re.search(r"(?<!\[)" + re.escape(w) + r"\s*\d*\s*(을 |를 )?부여", txt)):
            n += 1
    return n


def support_from_parts(rows, deb):
    """score.py combine('c_support') 다시 하기: 부분 z 가중합 → z → 상한 2.5 → + 직접 읽은 보정 → 0 아래 자름."""
    zs = {k: z_of({i: (deb[i] if k == "sup_debuffs" else r.get(k, 0) or 0) for i, r in rows.items()}) for k in SUP_PARTS}
    raw = {i: sum(w * zs[k][i] for k, w in SUP_PARTS.items()) for i in rows}
    z2 = z_of(raw)
    return {i: max(0.0, min(z2[i], 2.5) + (rows[i].get("adj_sup", 0.0) or 0.0)) for i in rows}


def variants(rows):
    """이름 -> (설명, 점수). 모두 metrics.json 열만으로 만든다."""
    V = {}
    V["base"] = ("지금 종합 판단(재구성)", score(rows))
    V["no_surv"] = ("생존 보정(0.2·surv_mix) 뺌", score(rows, surv=False))
    # 직접 읽은 보정(kit_review) 빼기: 피해·합·키워드는 (1 - sim_w) 배로 들어가 있고, 지원은 그대로, 생존은 surv_mix 안에 (1 - sim_w) 배
    comp = {}
    for c, k in KEYS.items():
        comp[c] = {}
        for i, r in rows.items():
            a = r.get("adj_" + k, 0.0) or 0.0
            if c == "c_support":
                comp[c][i] = max(0.0, r[c] - a) if r[c] > 0 else r[c]
            else:
                comp[c][i] = r[c] - (1 - r.get("sim_w", 0.0)) * a
    sv = {i: r.get("surv_mix", 0.0) - (1 - r.get("sim_w", 0.0)) * (r.get("adj_surv", 0.0) or 0.0) for i, r in rows.items()}
    V["no_adj"] = ("직접 읽은 보정(kit_review) 모두 뺌", score(rows, comp, surv=sv))
    # 시뮬 빼기 / 시뮬만
    comp_f, comp_s = {}, {}
    for c, k in (("c_damage", "dmg"), ("c_clash", "clash"), ("c_keyword", "kw")):
        comp_f[c], comp_s[c] = {}, {}
        for i, r in rows.items():
            w = r.get("sim_w", 0.0) or 0.0
            sz = r.get("sim_z_" + k)
            comp_f[c][i] = (r[c] - w * (sz or 0.0)) / (1 - w) if w < 1 and sz is not None else r[c]
            comp_s[c][i] = sz if (sz is not None and w > 0) else r[c]
    V["formula_only"] = ("시뮬 섞기 뺌(계산식 + 보정만)", score(rows, comp_f, surv={i: r.get("adj_surv", 0.0) or 0.0 for i, r in rows.items()}))
    V["sim_only"] = ("피해·합·키워드를 시뮬 z 로만", score(rows, comp_s, surv={i: r.get("sim_z_surv", 0.0) or 0.0 for i, r in rows.items()}))
    V["no_kw"] = ("키워드 기준 뺌", score(rows, weights={k: v for k, v in W.items() if k != "c_keyword"}))
    V["no_sup"] = ("지원 기준 뺌", score(rows, weights={k: v for k, v in W.items() if k != "c_support"}))
    V["dmg_clash"] = ("피해·합만", score(rows, weights={"c_damage": W["c_damage"], "c_clash": W["c_clash"]}))
    # 지원을 0 에서 자르지 않기: 자르기 전 순위(p_support 백분위)를 z 로
    V["sup_unclipped"] = ("지원을 0 에서 안 자름(p_support 백분위 z)", score(rows, {"c_support": {i: r.get("p_support", 50) for i, r in rows.items()}}))
    # 정신력 최선: 합 기준을 max(z 합, z 저정신력 점수) 로
    zc, zl = z_of({i: r["c_clash"] for i, r in rows.items()}), z_of({i: r.get("score_low_sanity", 0.0) for i, r in rows.items()})
    V["clash_best_sanity"] = ("합 = max(합, 저정신력 합) (마이너스 코인 가설)", score(rows, {"c_clash": {i: max(zc[i], zl[i]) for i in rows}}))
    V["clash_best_sanity_minus"] = ("위와 같되 마이너스 코인 인격(ease_minus > 0, 4명)만", score(rows, {"c_clash": {
        i: (max(zc[i], zl[i]) if (rows[i].get("ease_minus") or 0) > 0 else zc[i]) for i in rows}}))
    V["plus_speed"] = ("속도 평균 z x 0.1 더함 (속도 가설)", score(rows, extra=[(0.1, z_of({i: r.get("speed_avg", 0.0) for i, r in rows.items()}))]))
    txt = id_texts()
    deb_now = {i: debuff_count(txt.get(i, ""), plain=False) for i in rows}
    deb_new = {i: debuff_count(txt.get(i, ""), plain=True) for i in rows}
    same = sum(1 for i in rows if deb_now[i] == rows[i].get("sup_debuffs"))
    sup_now = support_from_parts(rows, deb_now)
    err = max(abs(sup_now[i] - rows[i]["c_support"]) for i in rows)
    V["_debuff_check"] = (same, err, sum(1 for i in rows if deb_new[i] > deb_now[i]), deb_now, deb_new)
    V["sup_debuff_recount"] = ("약화 부여를 대괄호 없는 '취약 5 부여' 꼴도 셈", score(rows, {"c_support": support_from_parts(rows, deb_new)}))
    return V


def main():
    snap = T.load_snapshot()
    rows = T.our_rows()
    c = T.consensus(snap, rows)
    ce = {i: v for i, (v, _) in c.items()}
    recent = [s for s in snap["sources"] if T.is_recent(s)]
    ext = {s["key"]: {k: v for k, v in T.ext_ordinal(s).items() if k in rows} for s in recent}
    ids = sorted(ce)

    # 1. 재구성
    V = variants(rows)
    base = V["base"][1]
    err = max(abs(base[i] - rows[i]["score_holistic"]) for i in rows)
    rk = ranks(base)
    moved = sum(1 for i in rows if rk[i] != rows[i]["rank_holistic"])
    print("## 1. 재구성 확인")
    print("- 최근 목록 %d개 합의: %s, n %d" % (len(recent), ", ".join(s["key"] for s in recent), len(ids)))
    print("- score_holistic 재구성 최대 오차 %.4f, 순위가 다른 인격 %d명 (반올림 동점 차이)" % (err, moved))

    # 2. 바꿔 보기
    print("\n## 2. 바꿔 보기: 합의(최근 %d)와 ρ, 기준 대비 차이 95%% 구간, 날짜 통제 부분ρ, 목록별 ρ" % len(recent))
    print("| 변형 | 설명 | ρ 합의 | Δρ [95% 구간] | 부분ρ | " + " | ".join(ext) + " |")
    print("|---|---|---|---|---|" + "---|" * len(ext))
    rows_out = []
    same, err_s, n_more, deb_now, deb_new = V.pop("_debuff_check")
    for name, (desc, sc) in V.items():
        r0 = rho_on(ids, sc, ce)
        lo, hi = (0.0, 0.0) if name == "base" else boot_diff(ids, base, sc, ce)
        d = r0 - rho_on(ids, base, ce)
        pr = partial_date(ids, sc, ce, rows)
        per = [rho_on([i for i in e if i in sc], sc, e) for e in ext.values()]
        print("| %s | %s | %s | %s [%s, %s] | %s | %s |" % (name, desc, f(r0), f(d, 3), f(lo, 3), f(hi, 3), f(pr), " | ".join(f(x) for x in per)))
        rows_out.append(dict(variant=name, desc=desc, rho=round(r0, 4), d_rho=round(d, 4), ci_lo=round(lo, 4), ci_hi=round(hi, 4),
                             partial_date=round(pr, 4), **{k: round(x, 4) for k, x in zip(ext, per)}))

    print("\n- 약화 세기 재현: 지금 식(대괄호 꼴만)으로 센 sup_debuffs 가 metrics 값과 같은 인격 %d/%d, c_support 재현 최대 오차 %.3f" % (same, len(rows), err_s))
    print("- 대괄호 없는 부여 문장까지 세면 약화 수가 늘어나는 인격 %d명: " % n_more + ", ".join(
        "%s %s %d→%d" % (rows[i]["sinner"], rows[i]["title"], deb_now[i], deb_new[i]) for i in sorted(rows, key=lambda i: deb_now[i] - deb_new[i])[:n_more]))
    deb_rows = [dict(id=i, sinner=rows[i]["sinner"], title=rows[i]["title"], sup_debuffs_now=deb_now[i], sup_debuffs_plain=deb_new[i],
                     rank_now=rk[i], rank_recount=ranks(V["sup_debuff_recount"][1])[i]) for i in rows if deb_new[i] != deb_now[i]]

    # 3. 인격별 성분 몫
    cons_rank = {i: n for n, i in enumerate(sorted(ids, key=lambda i: -ce[i]), 1)}
    ourp = T.pct({i: rows[i]["score_holistic"] for i in rows})
    srcp = {k: T.pct(e) for k, e in ext.items()}
    robust = {}
    for i in ids:
        ds = [ourp[i] - srcp[k][i] for k in srcp if i in srcp[k]]
        if len(ds) >= 2 and (all(x > 0 for x in ds) or all(x < 0 for x in ds)):
            robust[i] = min(ds, key=abs)
    top = sorted(robust, key=lambda i: -robust[i])[:12] + sorted(robust, key=lambda i: robust[i])[:15]
    # 한 인격만 성분을 평균으로 돌리는 계산(나머지 인격은 그대로)을 빠르게: z 는 거의 안 변하므로 그 인격 점수만 다시 계산
    zs = {k: z_of({i: r[k] for i, r in rows.items()}) for k in W}
    tot = sum(W.values())
    print("\n## 3. 인격별 성분 몫: 하나만 바꿨을 때 우리 순위 (합의 순위 쪽으로 가장 많이 옮기는 것에 *)")
    print("| 인격 | 우리 | 합의 | 외부(%s) | 피해 z | 합 z | 키워드 z | 지원 z | 생존 몫 | 피해=0 | 합=0 | 키워드=0 | 지원=0 | 생존 뺌 | 보정 뺌 | 시뮬 뺌 | 시뮬만 | 정신력 최선 | 약화 다시 셈 |" % "·".join(ext))
    print("|---" * 20 + "|")

    def rank_of(v, i):
        # 다른 인격 점수는 그대로 두고 i 의 점수만 v 로 바꿨을 때의 순위
        return 1 + sum(1 for j, x in base.items() if j != i and x > v)

    diag = []
    for i in top:
        r = rows[i]
        s0 = base[i]
        alt = {}
        for c_, k in KEYS.items():
            alt["%s=0" % k] = s0 - W[c_] * zs[c_][i] / tot
        alt["surv"] = s0 - SURV_W * r.get("surv_mix", 0.0)
        for vn, key in (("no_adj", "adj"), ("formula_only", "nosim"), ("sim_only", "simonly"), ("clash_best_sanity", "sanity"),
                        ("sup_debuff_recount", "debuff")):
            alt[key] = V[vn][1][i]
        rr = {k: rank_of(v, i) for k, v in alt.items()}
        our, cr = rk[i], cons_rank[i]
        best = min(rr, key=lambda k: abs(rr[k] - cr))
        tiers = []
        for s in recent:
            ti = T.ext_tier_index(s).get(i)
            tiers.append("/".join(s["tier_order"][x] for x in ti) if ti else "-")
        cells = []
        for k in ("dmg=0", "clash=0", "kw=0", "sup=0", "surv", "adj", "nosim", "simonly", "sanity", "debuff"):
            cells.append(("*%d" if k == best and abs(rr[k] - cr) < abs(our - cr) else "%d") % rr[k])
        print("| %s %s | %d | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            r["sinner"], r["title"], our, cr, "·".join(tiers), f(zs["c_damage"][i]), f(zs["c_clash"][i]), f(zs["c_keyword"][i]),
            f(zs["c_support"][i]), f(SURV_W * r.get("surv_mix", 0.0)), " | ".join(cells)))
        diag.append(dict(id=i, sinner=r["sinner"], title=r["title"], our_rank=our, cons_rank=cr, ext="·".join(tiers),
                         robust_diff=round(robust[i], 3), z_dmg=round(zs["c_damage"][i], 3), z_clash=round(zs["c_clash"][i], 3),
                         z_kw=round(zs["c_keyword"][i], 3), z_sup=round(zs["c_support"][i], 3), surv_part=round(SURV_W * r.get("surv_mix", 0.0), 3),
                         **{"rank_" + k: v for k, v in rr.items()}, best=best,
                         adj=json.dumps([r.get("adj_dmg"), r.get("adj_clash"), r.get("adj_kw"), r.get("adj_sup"), r.get("adj_surv")]),
                         sim_w=r.get("sim_w"), rank_low_sanity=r.get("rank_low_sanity"), rank_status=r.get("rank_status"),
                         p_support=r.get("p_support"), speed_avg=r.get("speed_avg")))

    # 4. 키워드 대조 (Prydwen 태그 ↔ 우리 keywords)
    pry = next((s for s in snap["sources"] if s["key"] == "prydwen_en"), None)
    kw_rows = []
    if pry:
        print("\n## 4. 키워드 대조: Prydwen 특기 태그 ↔ 우리 keywords 열 (7개 키워드만)")
        n = agree = 0
        miss_ours, miss_pry = [], []
        for e in pry["entries"]:
            if "tags" not in e or e["id"] not in rows:
                continue
            tg = {TAG_KW[t] for t in e["tags"] if t in TAG_KW}
            ok = set((rows[e["id"]].get("keywords") or "").split("/")) - {""}
            n += 1
            agree += tg == ok
            for k in sorted(tg - ok):
                miss_ours.append((e["id"], k))
            for k in sorted(ok - tg):
                miss_pry.append((e["id"], k))
            if tg != ok:
                r = rows[e["id"]]
                kw_rows.append(dict(id=e["id"], sinner=r["sinner"], title=r["title"], ours="/".join(sorted(ok)), prydwen="/".join(sorted(tg)),
                                    prydwen_only="/".join(sorted(tg - ok)), ours_only="/".join(sorted(ok - tg)),
                                    **{"st_" + k: r.get("st_" + k) for k in sorted((tg ^ ok))}))
        print("- 태그 있는 %d명 중 7개 키워드 집합이 같은 인격 %d명 (%.0f%%)" % (n, agree, 100 * agree / max(n, 1)))
        print("- Prydwen 에만 있는 키워드 %d건, 우리에게만 있는 키워드 %d건" % (len(miss_ours), len(miss_pry)))
        from collections import Counter
        print("  - Prydwen 에만: " + ", ".join("%s %d" % kv for kv in Counter(k for _, k in miss_ours).most_common()))
        print("  - 우리에게만: " + ", ".join("%s %d" % kv for kv in Counter(k for _, k in miss_pry).most_common()))
        print("  - 예 (Prydwen 에만): " + ", ".join("%s %s(%s)" % (rows[i]["sinner"], rows[i]["title"], k) for i, k in miss_ours[:25]))
        print("  - 예 (우리에게만): " + ", ".join("%s %s(%s)" % (rows[i]["sinner"], rows[i]["title"], k) for i, k in miss_pry[:25]))

    os.makedirs(OUT, exist_ok=True)
    for name, data in (("v9_diag_variants.csv", rows_out), ("v9_diag_identities.csv", diag), ("v9_diag_keywords.csv", kw_rows),
                       ("v9_diag_debuffs.csv", deb_rows)):
        if data:
            cols = []
            for d_ in data:
                cols += [k for k in d_ if k not in cols]
            with open(os.path.join(OUT, name), "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=cols)
                w.writeheader()
                w.writerows(data)
    print("\n(표 사본: %s/v9_diag_*.csv)" % OUT)


if __name__ == "__main__":
    main()
