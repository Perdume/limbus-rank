"""V8 E.G.O 표본 대조: 엔진이 E.G.O 스킬에서 대상에게 주는 상태(score.ego_buffs — 데이터 buffs 를 설명문으로 맞춘 것)와
Gemini E.G.O JSON(ego.json, 읽기만)이 같은 코인 줄에서 읽은 단순 부여(적에게, 고정 수치)를 맞댄다.

- 맞대는 것: (스킬 id, 코인, 상태 이름, 위력/횟수) 의 양. 확률을 곱하는 부여(앞면·뒷면·크리티컬·범위·조건 스크립트)는 양이 기댓값이라 뺀다.
- JSON 쪽은 receiver.side == enemy, action 부여/증가, value 정수, formula·per 없음, 조건·확률 없음, 시점이 [적중시]·[사용시] 인 것만
  (앞면·뒷면·크리티컬·합 승리 시점은 엔진 쪽도 뺀 확률 곱 부여).

    python tools/verify/v8_ego.py   ->  /tmp/limbus_verify/v8/ego.json, ego.tsv
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import score  # noqa: E402
import sim  # noqa: E402

OUT = os.environ.get("V8_OUT", "/tmp/limbus_verify/v8")
GEM = os.path.join(os.environ.get("LIMBUS_GEMINI_DIR", "/mnt/project-files/limbus-audit/gemini-text/fix7/out"), "ego.json")
PLAIN = re.compile(r"^GiveBuffOn(?:SucceedAttack|Use)$")


def engine_side(s, A):
    """{(코인, 상태, 위력/횟수): 양} — 평범한 부여 스크립트만. '이번 턴과 다음 턴에 X 1' 은 데이터에 두 줄(이번·다음 턴)이라 턴마다 따로 더하고 큰 쪽.
    두 번째 값: 아무 스크립트로든 엔진이 그 상태를 그 코인에서 주는 열쇠 (조건·확률 부여는 양을 맞대지 않고 넘긴다)."""
    per, anyk = {}, set()
    for b in score.ego_buffs(s, A):
        coin = None if b["when"] == "skill" else int(b["when"][4:]) - 1 if b["when"].startswith("coin") else "?"
        nm = sim.KR_KW.get(b["keyword"]) or sim.ID2NAME.get(b["keyword"], b["keyword"])
        for st, v in (("위력", b["potency"]), ("횟수", b["count"])):
            if not v:
                continue
            anyk.add((coin, nm, st))
            if b["side"] == "enemy" and PLAIN.match(b.get("script") or ""):
                k = (coin, nm, st, bool(b.get("next_turn")))
                per[k] = per.get(k, 0) + v
    out = {}
    for (coin, nm, st, _nt), v in per.items():
        out[(coin, nm, st)] = max(out.get((coin, nm, st), 0), v)
    return out, anyk


def json_side(js):
    out, cond = {}, set()
    for c in js.get("coins") or []:
        for e in c.get("effects") or []:
            for a in e.get("status_actions") or []:
                r = a.get("receiver") or {}
                if r.get("side") != "enemy" or a.get("action") not in ("부여", "증가") or not isinstance(a.get("value"), int) \
                        or a.get("formula") or a.get("per") or (r.get("count") or 1) > 1:
                    continue
                k = (int(c["index"]) - 1, (a.get("keyword") or "").strip(), a.get("stat") or "위력")
                if e.get("condition") or e.get("chance") or (e.get("trigger") or "적중시").replace(" ", "") not in ("적중시", "사용시"):
                    cond.add(k)
                    continue
                out[k] = out.get(k, 0) + a["value"]
    return out, cond


def compare(gem=GEM):
    """(맞댄 수, 같은 수, 다른 행 목록). tests/verify/test_v8_ego.py 도 이것을 부른다."""
    sim.load_defs()   # ID2NAME 채우기
    A = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["assumptions"]
    egos = json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8"))
    G = {s["id"]: s for e in json.load(open(gem, encoding="utf-8"))["egos"] for s in e.get("skills") or []}
    rows, n_cmp, n_same = [], 0, 0
    for e in egos:
        for var in ("awakening", "corrosion"):
            s = e.get(var)
            if not s or s["id"] not in G:
                continue
            es, anyk = engine_side(s, A)
            js, cond = json_side(G[s["id"]])
            for k in sorted(set(es) | set(js), key=str):
                if k in cond or k[0] in ("?", None) or (k not in es and k in anyk):
                    continue
                n_cmp += 1
                if es.get(k) == js.get(k):
                    n_same += 1
                    continue
                coin = k[0]
                line = " / ".join(s["coins"][coin]["desc_kr"]) if isinstance(coin, int) and coin < len(s["coins"]) else ""
                rows.append({"ego": e["id"], "name": e["name_kr"], "sinner": e["sinner_kr"], "skill": s["id"], "var": var, "coin": coin,
                             "kw": k[1], "stat": k[2], "engine": es.get(k), "json": js.get(k), "line": line})
    return n_cmp, n_same, rows


def main():
    if not os.path.exists(GEM):
        sys.exit(f"Gemini E.G.O JSON 없음: {GEM}")
    n_cmp, n_same, rows = compare()
    res = {"compared": n_cmp, "same": n_same, "diff": rows}
    os.makedirs(OUT, exist_ok=True)
    json.dump(res, open(os.path.join(OUT, "ego.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "ego.tsv"), "w", encoding="utf-8") as f:
        f.write("ego\tname\tsinner\tskill\tvar\tcoin\tkw\tstat\tengine\tjson\tline\n")
        for r in rows:
            f.write("\t".join(str(r[c]) for c in ("ego", "name", "sinner", "skill", "var", "coin", "kw", "stat", "engine", "json", "line")) + "\n")
    print(f"[v8 ego] 맞댄 (코인, 상태, 위력/횟수) {n_cmp}, 같음 {n_same}, 다름 {len(rows)}")
    for r in rows:
        print(f"  {r['ego']} {r['name']} {r['sinner']} {r['var']} 코인{r['coin'] + 1} [{r['kw']}] {r['stat']}: 엔진 {r['engine']} / JSON {r['json']} | {r['line'][:90]}")


if __name__ == "__main__":
    main()
