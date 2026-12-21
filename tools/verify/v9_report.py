"""V9 외부 평가 대조 표 출력 (보고서 /tmp/limbus_verify/reports/v9.md 의 숫자 원천). 네트워크 없음.

실행: python tools/verify/v9_report.py  → 표준 출력(마크다운 조각) + LIMBUS_VERIFY_OUT/v9_disagreements.csv
"""
import csv
import importlib.util
import json
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("v9t", os.path.join(ROOT, "tests", "verify", "test_v9_external.py"))
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
OUT = os.environ.get("LIMBUS_VERIFY_OUT", "/tmp/limbus_verify_out")


def f(x, n=2):
    return ("%%.%df" % n) % x


def audit():
    p = os.path.join(ROOT, "data", "rankings", "unmodeled_audit.csv")
    out = {}
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        out[(r["sinner"], r["title"])] = r
    return out


def kit_review():
    p = os.path.join(ROOT, "manual", "kit_review.jsonl")
    out = {}
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if line:
            d = json.loads(line)
            out[d["id"]] = d
    return out


def main():
    snap = T.load_snapshot()
    rows = T.our_rows()
    sim = {r["id"]: r for r in json.load(open(os.path.join(ROOT, "data", "sim.json"), encoding="utf-8"))}
    aud = audit()
    kr = kit_review()
    ords = {s["key"]: T.ext_ordinal(s) for s in snap["sources"]}

    print("## 목록별 일치도 (score_holistic)")
    print("| 목록 | 게시 | n | ρ | τb | ρ(날짜,외부) | ρ(날짜,우리) | 날짜 통제 부분ρ | ρ(희귀도,외부) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for s in snap["sources"]:
        e = ords[s["key"]]
        a = T.agreement(rows, e)
        ids = [i for i in e if i in rows]
        rr = T.spearman([len(str(rows[i]["rarity"])) for i in ids], [e[i] for i in ids])
        print("| %s | %s | %d | %s | %s | %s | %s | %s | %s |" % (s["key"], s["published"], a["n"], f(a["rho"]), f(a["tau"]),
              f(a["rho_date_ext"]), f(a["rho_date_ours"]), f(a["partial_date"]), f(rr)))
    c = T.consensus(snap, rows)
    ce = {i: v for i, (v, _) in c.items()}
    a = T.agreement(rows, ce)
    ids = list(ce)
    rr = T.spearman([len(str(rows[i]["rarity"])) for i in ids], [ce[i] for i in ids])
    nrec = sum(1 for s_ in snap["sources"] if T.is_recent(s_))
    print("| 합의(최근 %d) | - | %d | %s | %s | %s | %s | %s | %s |" % (nrec, a["n"], f(a["rho"]), f(a["tau"]), f(a["rho_date_ext"]),
          f(a["rho_date_ours"]), f(a["partial_date"]), f(rr)))
    call = T.consensus(snap, rows, recent_only=False)
    a3 = T.agreement(rows, {i: v for i, (v, _) in call.items()})
    print("| 합의(전체 %d개) | - |" % len(snap["sources"]) + " %d | %s | %s | %s | %s | %s | - |" % (a3["n"], f(a3["rho"]), f(a3["tau"]), f(a3["rho_date_ext"]),
          f(a3["rho_date_ours"]), f(a3["partial_date"])))

    print("\n## 목록끼리")
    ks = list(ords)
    for x in range(len(ks)):
        for y in range(x + 1, len(ks)):
            com = [i for i in ords[ks[x]] if i in ords[ks[y]]]
            print("- %s vs %s: n %d, ρ %s, τb %s" % (ks[x], ks[y], len(com), f(T.spearman([ords[ks[x]][i] for i in com], [ords[ks[y]][i] for i in com])),
                  f(T.kendall_tau_b([ords[ks[x]][i] for i in com], [ords[ks[y]][i] for i in com]))))

    print("\n## 우리 다른 점수·기준과 합의(최근 %d)의 ρ (괄호: 날짜 통제 부분ρ)" % nrec)
    for fld in ("score_holistic", "score_overall", "score_base", "score_mirror", "score_mirror_gift", "c_damage", "c_clash",
                "c_keyword", "c_support", "c_cohesion", "score_survival", "score_deck"):
        if fld in rows[10101]:
            a = T.agreement(rows, ce, fld)
            print("- %s: %s (%s)" % (fld, f(a["rho"]), f(a["partial_date"])))

    print("\n## 티어 대조표 (행 = 우리 tier_holistic, 열 = 외부 티어)")
    for s in snap["sources"]:
        ti = T.ext_tier_index(s)
        order = s["tier_order"]
        print("\n%s" % s["key"])
        print("| 우리\\외부 | " + " | ".join(order) + " |")
        print("|---" * (len(order) + 1) + "|")
        for t in T.OUR_TIERS:
            cnt = [0] * len(order)
            for i, idx in ti.items():
                if i in rows and rows[i]["tier_holistic"] == t:
                    cnt[round(st.mean(idx))] += 1
            print("| %s | " % t + " | ".join(str(x) for x in cnt) + " |")

    print("\n## 출시 연도별 (합의 백분위 평균, 우리 백분위 평균, 연도 안 ρ)")
    ourp = T.pct({i: rows[i]["score_holistic"] for i in rows})
    for y in ("2023", "2024", "2025", "2026"):
        sub = [i for i in ce if rows[i]["updated"].startswith(y)]
        print("- %s: n %d, 합의 %s, 우리 %s, ρ %s" % (y, len(sub), f(st.mean(ce[i] for i in sub)), f(st.mean(ourp[i] for i in sub)),
              f(T.spearman([rows[i]["score_holistic"] for i in sub], [ce[i] for i in sub]))))
    for h in ("2025-01", "2025-07", "2026-01", "2026-07"):
        pass
    for lo, hi in (("2026-01-01", "2026-06-30"), ("2026-07-01", "2026-12-31")):
        sub = [i for i in ce if lo <= rows[i]["updated"] <= hi]
        print("- %s~%s: n %d, 합의 %s, 우리 %s, ρ %s" % (lo, hi, len(sub), f(st.mean(ce[i] for i in sub)), f(st.mean(ourp[i] for i in sub)),
              f(T.spearman([rows[i]["score_holistic"] for i in sub], [ce[i] for i in sub]))))
    sub = [i for i in ce if len(str(rows[i]["rarity"])) == 3]
    print("- 000 만: n %d, ρ %s" % (len(sub), f(T.spearman([rows[i]["score_holistic"] for i in sub], [ce[i] for i in sub]))))

    print("\n## 수감자별 (합의, n, ρ)")
    by = {}
    for i in ce:
        by.setdefault(rows[i]["sinner"], []).append(i)
    print(", ".join("%s %d %s" % (k, len(v), f(T.spearman([rows[i]["score_holistic"] for i in v], [ce[i] for i in v])))
                    for k, v in sorted(by.items(), key=lambda kv: -len(kv[1]))))

    # 어긋남
    diff = {i: ourp[i] - ce[i] for i in ce}
    srcs = {s["key"]: T.ext_tier_index(s) for s in snap["sources"]}

    def tiers_of(i):
        out = []
        for s in snap["sources"]:
            ti = srcs[s["key"]].get(i)
            out.append("/".join(s["tier_order"][x] for x in ti) if ti else "-")
        return " · ".join(out)

    def lead(i):
        r, sm = rows[i], sim.get(i, {})
        ad = aud.get((r["sinner"], r["title"]), {})
        k = kr.get(i, {})
        return dict(
            id=i, sinner=r["sinner"], title=r["title"], updated=r["updated"], rarity=r["rarity"], keywords=r["keywords"],
            our_rank=r["rank_holistic"], our_tier=r["tier_holistic"], our_pct=round(ourp[i], 2), cons_pct=round(ce[i], 2),
            n_src=c[i][1], ext_tiers=tiers_of(i), diff=round(diff[i], 2), robust_diff=round(robust[i], 2) if i in robust else None,
            c_damage=r["c_damage"], c_clash=r["c_clash"], c_keyword=r["c_keyword"], c_support=r["c_support"],
            p_damage=r.get("p_damage"), p_clash=r.get("p_clash"), p_keyword=r.get("p_keyword"), p_support=r.get("p_support"),
            rank_mirror_gift=r.get("rank_mirror_gift"), rank_mirror=r.get("rank_mirror"),
            sim_w=r.get("sim_w"), sim_z_dmg=r.get("sim_z_dmg"), cond_gain=r.get("cond_gain"), dep_score=r.get("dep_score"),
            adj=(k.get("dmg"), k.get("clash"), k.get("kw"), k.get("sup"), k.get("surv")),
            unmodeled_share=ad.get("unmodeled_share"), unmodeled_lines=ad.get("unmodeled_lines"),
            sim_total=sm.get("sim_total"), sim_unparsed=sm.get("sim_unparsed"), sim_never=sm.get("sim_never"),
            sim_cover=sm.get("sim_cover"), sim_need=sm.get("sim_need"), sim_surv=sm.get("sim_surv"), sim_clash=sm.get("sim_clash"),
            note=(k.get("note") or "")[:160],
        )

    # 견고한 어긋남: 그 인격을 매긴 목록(오래된 beebom 포함) 2개 이상이 모두 같은 쪽으로 어긋나고, 가장 작은 어긋남으로 줄 세움.
    srcp = {s["key"]: T.pct({k: x for k, x in ords[s["key"]].items() if k in rows}) for s in snap["sources"]}
    robust = {}
    for i in rows:
        ds = [ourp[i] - srcp[k][i] for k in srcp if i in srcp[k]]
        if len(ds) >= 2 and (all(d > 0 for d in ds) or all(d < 0 for d in ds)):
            robust[i] = min(ds, key=abs)
    print("\n견고한 어긋남 후보: %d명 (|최소 차| >= 0.25: 위 %d, 아래 %d)" % (
        len(robust), sum(1 for v in robust.values() if v >= 0.25), sum(1 for v in robust.values() if v <= -0.25)))
    hi = sorted(robust, key=lambda i: -robust[i])[:15]
    lo = sorted(robust, key=lambda i: robust[i])[:15]
    split = sorted((i for i in ce if i in srcp["gamsgo_ko"] and i in srcp["pocketgamer_en"]),
                   key=lambda i: -abs(srcp["gamsgo_ko"][i] - srcp["pocketgamer_en"][i]))[:12]
    print("\n## 두 최근 목록이 가장 갈린 인격 (gamsgo 백분위 − pocketgamer 백분위)")
    print(", ".join("%s %s %s(%s)" % (rows[i]["sinner"], rows[i]["title"], f(srcp["gamsgo_ko"][i] - srcp["pocketgamer_en"][i]), tiers_of(i)) for i in split))
    print("\n## 합의 백분위 차 극단 (목록 갈림 포함) 위 15: " + ", ".join("%s %s %s" % (rows[i]["sinner"], rows[i]["title"], f(diff[i])) for i in sorted(diff, key=lambda i: -diff[i])[:15]))
    print("## 아래 15: " + ", ".join("%s %s %s" % (rows[i]["sinner"], rows[i]["title"], f(diff[i])) for i in sorted(diff, key=lambda i: diff[i])[:15]))
    os.makedirs(OUT, exist_ok=True)
    allrows = [lead(i) for i in sorted(diff, key=lambda i: -diff[i])]
    with open(os.path.join(OUT, "v9_disagreements.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(allrows[0]))
        w.writeheader()
        w.writerows(allrows)
    for name, lst in (("우리가 높게 (견고: 모든 목록이 우리보다 낮게, 최소 차 큰 순)", hi), ("외부가 높게 (견고)", lo)):
        print("\n## " + name)
        for i in lst:
            L = lead(i)
            print("- %(id)s %(sinner)s %(title)s (%(updated)s) 우리 %(our_rank)s위 %(our_tier)s / 외부 %(ext_tiers)s / 차 %(diff)s 최소차 %(robust_diff)s | "
                  "c dmg %(c_damage)s clash %(c_clash)s kw %(c_keyword)s sup %(c_support)s | adj %(adj)s | mirror_gift %(rank_mirror_gift)s위 | "
                  "sim_w %(sim_w)s cond_gain %(cond_gain)s dep %(dep_score)s unmod %(unmodeled_share)s sim_surv %(sim_surv)s | %(note)s" % L)


if __name__ == "__main__":
    main()
