"""V8 줄 단위 대조 (전체 명단): 엔진(설명문 정규식)과 Gemini 효과 JSON 이 같은 원문 줄을 어떻게 읽었는지.

1. 줄 대조: 엔진이 효과를 만든 원문 줄마다 JSON(v7 수정본 원본)의 단순 부여·위력·비례·조건과 맞댐 (_v8_diff.compare_identity).
2. JSON 에만: 엔진이 그 자리에서 같은 자원·수정 종류를 하나도 만들지 않은 JSON 줄 (_v8_diff.json_only), 모형 밖·스크립트 몫 분류.
3. JSON 층을 켰을 때 최종 컴파일이 바뀐 줄 (_v8_diff.line_changes) 과 JSON 층 자기 보고(jsonfx.LOG)의 차이.
4. 효과 JSON 층 집계 (jsonfx.STATS).

    python tools/verify/v8_lines.py   ->  /tmp/limbus_verify/v8/lines.json, lines_diff.tsv, json_only.tsv, line_changes.tsv
"""
import collections
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import _v8_diff as V  # noqa: E402
import jsonfx as JF  # noqa: E402
import sim  # noqa: E402

OUT = os.environ.get("V8_OUT", "/tmp/limbus_verify/v8")


def main():
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    ids = json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))
    defs = sim.load_defs()
    G = V.gemini_by_id()
    name = {i["id"]: f"{i['title_kr']} {i['sinner_kr']}" for i in ids}
    rows, jo, ch = [], [], []
    JF.STATS.clear()
    JF.LOG.clear()
    logged = set()
    for i in ids:
        lines, _ = V.engine_lines(i, defs)
        if G:
            rows += V.compare_identity(i, defs, G.get(i["id"]), lines)
            jo += V.json_only(i, defs, G.get(i["id"]), lines)
        n0 = len(JF.LOG)
        for w, raw, x, y in V.line_changes(i, defs):
            ch.append({"id": i["id"], "where": list(w), "raw": raw, "engine": x, "json_layer": y})
        logged |= {(i["id"], tuple(l["where"]), l["raw"]) for l in JF.LOG[n0:]}
    stats = dict(JF.STATS)
    for c in ch:
        c["logged"] = (c["id"], tuple(c["where"]), c["raw"]) in logged
    summ = {
        "engine_lines": len(rows) if G else None,
        "matched": sum(r["matched"] for r in rows),
        "lines_with_diff": sum(1 for r in rows if r["diffs"]),
        "diff_by_kind": collections.Counter(d[0] for r in rows for d in r["diffs"]),
        "notes_by_kind": collections.Counter(d[0] for r in rows for d in r["notes"]),
        "json_only": len(jo),
        "json_only_by_class": collections.Counter(("모형 밖" if x["out_of_model"] else "모형 안") + "/" + (x["mech"] or "스크립트 없음") for x in jo),
        "line_changes": len(ch), "line_changes_logged": sum(c["logged"] for c in ch),
        "jsonfx_stats": stats,
    }
    json.dump({"summary": summ, "rows": [r for r in rows if r["diffs"] or r["notes"]], "json_only": jo, "line_changes": ch},
              open(os.path.join(OUT, "lines.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    with open(os.path.join(OUT, "lines_diff.tsv"), "w", encoding="utf-8") as f:
        f.write("id\tname\twhere\tkind\tengine\tjson\tjson_bad\traw\n")
        for r in rows:
            for k, a, b in r["diffs"] + r["notes"]:
                f.write(f"{r['id']}\t{name[r['id']]}\t{r['where']}\t{k}\t{a}\t{b}\t{','.join(r['bad'])}\t{r['raw']}\n")
    with open(os.path.join(OUT, "json_only.tsv"), "w", encoding="utf-8") as f:
        f.write("id\tname\twhere\tout_of_model\tmech\tjson_status\tjson_mods\tcond\tdesc\n")
        for x in jo:
            f.write(f"{x['id']}\t{name[x['id']]}\t{x['where']}\t{x['out_of_model']}\t{x['mech']}\t{x['jst']}\t{x['jfix']}\t{x['cond']}\t{x['desc']}\n")
    with open(os.path.join(OUT, "line_changes.tsv"), "w", encoding="utf-8") as f:
        f.write("id\tname\twhere\tlogged\traw\tengine\tjson_layer\n")
        for c in ch:
            f.write(f"{c['id']}\t{name[c['id']]}\t{c['where']}\t{c['logged']}\t{c['raw']}\t{json.dumps(c['engine'], ensure_ascii=False)}\t{json.dumps(c['json_layer'], ensure_ascii=False)}\n")
    print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))
    print("diffs:", sorted({(r["id"], tuple(r["where"]), d[0]) for r in rows for d in r["diffs"]}, key=str))
    print("json_only(모형 안, 스크립트 없음):", sorted({(x["id"], tuple(x["where"])) for x in jo if not x["out_of_model"] and not x["mech"]}, key=str))
    print("changes:", sorted({(c["id"], tuple(c["where"])) for c in ch}, key=str))
    print(f"[v8 lines] {time.time() - t0:.1f}초 -> {OUT}")


if __name__ == "__main__":
    main()
