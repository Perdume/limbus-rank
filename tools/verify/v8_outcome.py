"""V8 결과 대조: 같은 인격·같은 시드로 설명문 모드와 효과 JSON 모드 시뮬을 돌려 sim_total·sim_dmg·sim_kw 를 맞댄다.

- 팀 맥락(팀 공급·TEAM_DMG·팀원 버프)은 설명문 모드 값(data/*.json, simenv.setup)으로 고정: 인격 자기 줄 읽기 차이만 본다.
- 컴파일 결과가 같은 인격은 같은 시드에서 결과가 같으므로 (확인: --check N 명 표본) 컴파일이 다른 인격만 돌린다.
- 잡음 기준: 설명문 모드를 다른 시드(+7919)로 한 번 더 돌린 차이.
- 팀 공급 측정(measure_team_supply)도 두 모드로 재서 키워드별 차이를 적는다 (--team).

    SIM_PROCS=1 python tools/verify/v8_outcome.py [--trials 200] [--check 6] [--team]
결과: /tmp/limbus_verify/v8/outcome.json, outcome.tsv
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import _v8_diff as V  # noqa: E402
import simenv  # noqa: E402

OUT = os.environ.get("V8_OUT", "/tmp/limbus_verify/v8")
KEYS = ("sim_total", "sim_dmg", "sim_kw", "sim_clash")


def compile_changed(ids, defs):
    """효과 JSON 층을 켜면 컴파일 결과가 바뀌는 인격 id (꼬리표·json 표시·값이 None 인 칸은 빼고 비교)."""
    sim = simenv.sim
    out = []
    for i in ids:
        with V.effect_source("text"):
            a = V.compiled_sig(sim.compile_identity(i, defs), V.JSON_KEYS)
        with V.effect_source("json"):
            b = V.compiled_sig(sim.compile_identity(i, defs), V.JSON_KEYS)
        if a != b:
            out.append(i["id"])
    return out


def team_supply(sim, ids, defs):
    """팀 키워드 공급(sim.measure_team_supply)을 두 모드로: JSON 층이 팀원 줄을 바꾸면 모든 인격의 팀 맥락이 움직인다."""
    rows_ = simenv.rows()
    mates = sim._assume().get("team_kw_mates", 4)
    with V.effect_source("text"):
        tt = sim.measure_team_supply(ids, rows_, defs, mates)
    with V.effect_source("json"):
        tj = sim.measure_team_supply(ids, rows_, defs, mates)
    team = {k: {"text": list(tt.get(k, ())), "json": list(tj.get(k, ()))} for k in sorted(set(tt) | set(tj))}
    print("[v8] 팀 공급 (턴당 위력, 횟수) 설명문 -> JSON:", {k: (v["text"], v["json"]) for k, v in team.items() if v["text"] != v["json"]})
    simenv.setup()   # 전역 되돌리기
    return team


def run(iid, mode, trials, seed=None):
    with V.effect_source(mode):
        return simenv.run_boss(iid, trials=trials, seed=seed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=200)
    ap.add_argument("--check", type=int, default=6, help="컴파일이 같은 인격 중 결과도 같은지 확인할 표본 수")
    ap.add_argument("--team", action="store_true", help="팀 공급 측정도 두 모드로")
    ap.add_argument("--only-team", action="store_true", help="팀 공급 측정만 (outcome_team.json)")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    simenv.setup()
    sim = simenv.sim
    ids, defs = simenv.ids(), simenv.defs()
    by = simenv.by_id()
    cs = simenv.committed_sim()
    if a.only_team:
        team = team_supply(sim, ids, defs)
        json.dump(team, open(os.path.join(OUT, "outcome_team.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"[v8] {time.time() - t0:.0f}초 -> {OUT}/outcome_team.json")
        return
    changed = compile_changed(ids, defs)
    print(f"[v8] 컴파일이 바뀌는 인격 {len(changed)}명: {changed}")
    rows = []
    for iid in changed:
        if iid not in cs:
            continue
        t = run(iid, "text", a.trials)
        j = run(iid, "json", a.trials)
        n = run(iid, "text", a.trials, seed=iid + 7919)
        r = {"id": iid, "name": f"{by[iid]['title_kr']} {by[iid]['sinner_kr']}"}
        for k in KEYS:
            r[k + "_text"], r[k + "_json"], r[k + "_seed2"] = round(t[k], 3), round(j[k], 3), round(n[k], 3)
        base = t["sim_total"] or 1.0
        r["d_total_pct"] = round(100 * (j["sim_total"] - t["sim_total"]) / base, 3)
        r["noise_pct"] = round(100 * abs(n["sim_total"] - t["sim_total"]) / base, 3)
        r["beyond_noise"] = abs(r["d_total_pct"]) > max(r["noise_pct"], 0.5)
        rows.append(r)
        print(f"  {iid} {r['name']}: sim_total {t['sim_total']:.2f} -> {j['sim_total']:.2f} ({r['d_total_pct']:+.2f}%, 잡음 {r['noise_pct']:.2f}%)")
    # sim_total 순위 (sim.json 의 198행 안에서): 그 인격 값만 바꿔 넣었을 때 순위 변화
    allv = {k: v["sim_total"] for k, v in cs.items()}
    for r in rows:
        rank = lambda vals, x: 1 + sum(1 for k, v in vals.items() if v > vals[x])
        v2 = dict(allv)
        v2[r["id"]] = r["sim_total_json"]
        r["rank_text"], r["rank_json"] = rank(allv, r["id"]), rank(v2, r["id"])
    same = []
    for iid in [x["id"] for x in ids if x["id"] not in changed and x["id"] in cs][:: max(1, len(ids) // max(1, a.check))][: a.check]:
        t, j = run(iid, "text", a.trials), run(iid, "json", a.trials)
        same.append({"id": iid, "equal": all(t[k] == j[k] for k in KEYS), "sim_total": t["sim_total"]})
    print(f"[v8] 컴파일이 같은 인격 표본 {len(same)}명: 결과도 같음 {sum(s['equal'] for s in same)}")
    team = team_supply(sim, ids, defs) if a.team else None
    res = {"trials": a.trials, "changed": changed, "rows": rows, "same_sample": same, "team_supply": team, "secs": round(time.time() - t0, 1)}
    json.dump(res, open(os.path.join(OUT, "outcome.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "outcome.tsv"), "w", encoding="utf-8") as f:
        cols = ["id", "name", "sim_total_text", "sim_total_json", "d_total_pct", "noise_pct", "beyond_noise", "rank_text", "rank_json",
                "sim_dmg_text", "sim_dmg_json", "sim_kw_text", "sim_kw_json", "sim_clash_text", "sim_clash_json"]
        f.write("\t".join(cols) + "\n")
        for r in sorted(rows, key=lambda r: -abs(r["d_total_pct"])):
            f.write("\t".join(str(r.get(c)) for c in cols) + "\n")
    print(f"[v8] {time.time() - t0:.0f}초 -> {OUT}/outcome.json")


if __name__ == "__main__":
    main()
