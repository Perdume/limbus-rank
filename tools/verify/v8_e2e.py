"""V8 두 해석기 대조 — 끝까지 (2026-12-21): 효과 JSON 층을 끈 실행(text)과 켠 실행(json)의 data/ 를 통째로 맞댄다.

인격 컴파일만 바뀌는 스위치(LIMBUS_EFFECT_SOURCE)가 시뮬 → 팀 공급 → 점수·순위 → 덱 편성 → 기프트 시뮬까지 어디로 번지는지 본다.

    # 두 벌 만들기 (원본은 data/sources.json 커밋에 고정, PYTHONHASHSEED=0). build·gifts·첫 score 는 스위치와 무관이라 한 번만:
    #   W=text: build.py gifts.py score.py   -> data/ 를 json 쪽에 복사
    #   두 쪽 다: sim.py score.py giftsim.py "score.py --feedback"   (LIMBUS_EFFECT_SOURCE=text / json)
    python tools/verify/v8_e2e.py <text 쪽 data/> <json 쪽 data/> [--out DIR]

출력 (기본 $LIMBUS_VERIFY_OUT/v8): e2e.md (요약), e2e_ranks.tsv (순위표별 움직인 행), e2e_sim.tsv (인격 시뮬 값 차이).
"""
import argparse
import csv
import json
import os
import sys

KEYS = ("sinner", "title", "name", "deck", "type")


def _rows(p):
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def rank_diff(a_dir, b_dir):
    """rankings/*.csv: 첫 칸(rank…)을 순위로, 이름 칸들로 행을 맞춘다."""
    out = []
    ra, rb = os.path.join(a_dir, "rankings"), os.path.join(b_dir, "rankings")
    for f in sorted(os.listdir(ra)):
        if not f.endswith(".csv") or not os.path.exists(os.path.join(rb, f)):
            continue
        A, B = _rows(os.path.join(ra, f)), _rows(os.path.join(rb, f))
        if not A:
            continue
        rk = next(iter(A[0]))
        if not rk.startswith("rank"):
            continue
        kc = [k for k in KEYS if k in A[0]]
        key = lambda r: tuple(r[k] for k in kc)
        pa = {key(r): r for r in A}
        pb = {key(r): r for r in B}
        moved = []
        for k in pa.keys() & pb.keys():
            try:
                d = int(pb[k][rk]) - int(pa[k][rk])
            except ValueError:
                continue
            if d:
                moved.append((abs(d), d, int(pa[k][rk]), int(pb[k][rk]), " / ".join(k)))
        moved.sort(reverse=True)
        out.append({"file": f, "rows": len(pa), "moved": len(moved), "mean_abs": sum(m[0] for m in moved) / max(1, len(pa)),
                    "max": moved[0][0] if moved else 0, "top": moved[:8], "only_a": len(pa.keys() - pb.keys()), "only_b": len(pb.keys() - pa.keys()),
                    "top10_a": [" / ".join(key(r)) for r in A[:10]], "top10_b": [" / ".join(key(r)) for r in B[:10]]})
    return out


def sim_diff(a_dir, b_dir, fields=("sim_total", "sim_dmg", "sim_kw", "sim_clash", "sim_unparsed")):
    A = {r["id"]: r for r in json.load(open(os.path.join(a_dir, "sim.json"), encoding="utf-8"))}
    B = {r["id"]: r for r in json.load(open(os.path.join(b_dir, "sim.json"), encoding="utf-8"))}
    rows = []
    for i in sorted(A.keys() & B.keys()):
        d = {}
        for f in fields:
            x, y = A[i].get(f), B[i].get(f)
            if isinstance(x, (int, float)) and isinstance(y, (int, float)) and x != y:
                d[f] = (x, y, (y - x) / abs(x) if x else float("inf"))
        if d:
            rows.append((i, A[i].get("sinner"), A[i].get("title"), d))
    return rows, len(A.keys() & B.keys())


def leaves(x, pre=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from leaves(v, f"{pre}.{k}" if pre else str(k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from leaves(v, f"{pre}[{i}]")
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        yield pre, float(x)


def json_diff(a, b, tol=1e-9):
    la, lb = dict(leaves(a)), dict(leaves(b))
    ch = [(k, la[k], lb[k]) for k in la.keys() & lb.keys() if abs(la[k] - lb[k]) > tol * max(1.0, abs(la[k]))]
    return ch, len(la), len(la.keys() ^ lb.keys())


def deck_diff(a_dir, b_dir):
    A = json.load(open(os.path.join(a_dir, "deck_picks.json"), encoding="utf-8"))
    B = json.load(open(os.path.join(b_dir, "deck_picks.json"), encoding="utf-8"))
    pa = {(d["type"], d["key"]): d for d in A}
    pb = {(d["type"], d["key"]): d for d in B}
    out = []
    for k in sorted(pa.keys() & pb.keys()):
        ta, tb = pa[k].get("team") or [], pb[k].get("team") or []
        if ta != tb or abs((pa[k].get("team_score") or 0) - (pb[k].get("team_score") or 0)) > 1e-9:
            out.append((k, ta, tb, pa[k].get("team_score"), pb[k].get("team_score")))
    return out, len(pa), sorted(pa.keys() ^ pb.keys())


def same_files(a_dir, b_dir):
    same, diff = [], []
    for root, _, fs in os.walk(a_dir):
        for f in fs:
            p = os.path.join(root, f)
            q = os.path.join(b_dir, os.path.relpath(p, a_dir))
            if not os.path.exists(q):
                continue
            (same if open(p, "rb").read() == open(q, "rb").read() else diff).append(os.path.relpath(p, a_dir))
    return sorted(same), sorted(diff)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a", help="text 쪽 data/")
    ap.add_argument("b", help="json 쪽 data/")
    ap.add_argument("--out", default=os.path.join(os.environ.get("LIMBUS_VERIFY_OUT", "/tmp/limbus_verify_out"), "v8"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    same, diff = same_files(a.a, a.b)
    R = rank_diff(a.a, a.b)
    S, n_sim = sim_diff(a.a, a.b)
    D, n_deck, d_only = deck_diff(a.a, a.b)
    md = [f"# V8 끝까지: text 대 json 전체 실행 data/ 비교", "", f"- 파일 {len(same) + len(diff)}개 중 같음 {len(same)}, 다름 {len(diff)}",
          f"- 다른 파일: {', '.join(diff)}", ""]
    md += ["## 인격 시뮬 (sim.json)", f"- {n_sim}명 중 값이 바뀐 인격 {len(S)}명"]
    tot = sorted(((abs(d['sim_total'][2]), i, s, t, d['sim_total']) for i, s, t, d in S if "sim_total" in d), reverse=True)
    md += [f"  - {i} {s} {t}: sim_total {v[0]:.2f} → {v[1]:.2f} ({v[2]:+.2%})" for _, i, s, t, v in tot[:15]]
    for name in ("sim_team_supply.json", "sim_ally_supply.json", "sim_team_neg.json", "gift_sim.json", "metrics.json"):
        pa, pb = os.path.join(a.a, name), os.path.join(a.b, name)
        if not (os.path.exists(pa) and os.path.exists(pb)):
            continue
        ch, n, nk = json_diff(json.load(open(pa, encoding="utf-8")), json.load(open(pb, encoding="utf-8")))
        md += ["", f"## {name}", f"- 숫자 {n}개 중 바뀐 것 {len(ch)}, 한쪽에만 있는 열쇠 {nk}"]
        big = sorted(ch, key=lambda c: -abs(c[2] - c[1]) / max(1e-9, abs(c[1])))[:10]
        md += [f"  - {k}: {x:.4g} → {y:.4g} ({(y - x) / abs(x):+.1%})" if x else f"  - {k}: {x:.4g} → {y:.4g}" for k, x, y in big]
    md += ["", "## 순위표 (rankings/*.csv)", "| 표 | 행 | 움직인 행 | 평균 칸 | 최대 칸 | 상위 10 같음 |", "|---|---|---|---|---|---|"]
    for r in R:
        md.append(f"| {r['file']} | {r['rows']} | {r['moved']} | {r['mean_abs']:.2f} | {r['max']} | {'예' if r['top10_a'] == r['top10_b'] else '아니오'} |")
    md += ["", "### 크게 움직인 행 (표별 상위)"]
    for r in R:
        if r["top"]:
            md.append(f"- {r['file']}: " + "; ".join(f"{t[4]} {t[2]}→{t[3]}" for t in r["top"][:5]))
    md += ["", "## 덱 편성 (deck_picks.json)", f"- 덱 {n_deck}개 중 편성·점수가 바뀐 덱 {len(D)}, 한쪽에만 있는 덱 {len(d_only)}"]
    md += [f"  - {k[0]} {k[1]}: 점수 {x} → {y}" + ("" if ta == tb else f", 편성 바뀜 (-{sorted(set(ta) - set(tb))} +{sorted(set(tb) - set(ta))})")
           for k, ta, tb, x, y in D[:20]]
    open(os.path.join(a.out, "e2e.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    with open(os.path.join(a.out, "e2e_ranks.tsv"), "w", encoding="utf-8") as f:
        f.write("file\trow\trank_text\trank_json\tdelta\n")
        for r in R:
            for t in r["top"]:
                f.write(f"{r['file']}\t{t[4]}\t{t[2]}\t{t[3]}\t{t[1]}\n")
    with open(os.path.join(a.out, "e2e_sim.tsv"), "w", encoding="utf-8") as f:
        f.write("id\tsinner\ttitle\tfield\ttext\tjson\trel\n")
        for i, s, t, d in S:
            for k, (x, y, rel) in d.items():
                f.write(f"{i}\t{s}\t{t}\t{k}\t{x}\t{y}\t{rel:.5f}\n")
    print("\n".join(md))
    print(f"[v8_e2e] -> {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
