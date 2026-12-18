"""발견 V3-1 의 크기 재기 (2026-12-18): 이중 키워드 인격의 키워드 값을 block 을 재귀에도 넘겨 다시 재고(_v3_meta.kv_fixed),
저장소 사본의 sim.json 에 넣어 score.py --feedback 을 돌려 종합 순위가 얼마나 바뀌는지 본다.

사용: SIM_PROCS=1 python tools/verify/v3_kwv_fix.py --copy /tmp/v3_repo [--out /tmp/limbus_verify_out/v3_kwv_fix.json]
--copy 는 rsync/tar 로 만든 저장소 사본 (data/ 에 쓴다). 원본 data/ 는 건드리지 않는다.
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
import simenv  # noqa: E402

simenv.setup()
import _v3_meta as M  # noqa: E402

sim = simenv.sim


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--copy", required=True)
    ap.add_argument("--out", default="/tmp/limbus_verify_out/v3_kwv_fix.json")
    a = ap.parse_args()
    assert os.path.realpath(a.copy) != os.path.realpath(ROOT), "원본 저장소에는 쓰지 않는다"
    sj = simenv.load("sim.json")
    rows = simenv.rows()
    fixed = {}
    for o in sj:
        x = simenv.by_id()[o["id"]]
        if len(M.status_kws(x)) < 2 or o.get("sim_pair"):
            continue
        full = M.run(x)
        off = M.kv_fixed(x, rows.get(o["id"], {}), simenv.defs())
        fixed[o["id"]] = {"title": o["title"], "sinner": o["sinner"], "kws": x["keywords_kr"], "kwv_old": o["sim_kwv"],
                          "kwv_new": round(max(0.0, sim.kw_part(full) - sim.kw_part(off)), 2), "kwv_off_new": round(sim.kw_part(off), 2)}
        print(o["id"], fixed[o["id"]], flush=True)
    p = os.path.join(a.copy, "data", "sim.json")
    sj2 = json.load(open(p, encoding="utf-8"))
    for o in sj2:
        if o["id"] in fixed:
            o["sim_kwv"], o["sim_kwv_off"] = fixed[o["id"]]["kwv_new"], fixed[o["id"]]["kwv_off_new"]
    json.dump(sj2, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    old = {x["id"]: x for x in simenv.load("metrics.json")["identities"]}
    r = subprocess.run([sys.executable, os.path.join(a.copy, "pipeline", "score.py"), "--feedback"], cwd=a.copy, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    new = {x["id"]: x for x in json.load(open(os.path.join(a.copy, "data", "metrics.json"), encoding="utf-8"))["identities"]}
    moves = sorted(((old[i]["rank_holistic"] - new[i]["rank_holistic"], i, old[i]["title"], old[i]["rank_holistic"], new[i]["rank_holistic"])
                    for i in old), reverse=True)
    json.dump({"fixed": fixed, "moves": moves}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("순위 바뀐 인격", sum(1 for m in moves if m[0]), "최대 오름", moves[:10], "최대 내림", moves[-5:])


if __name__ == "__main__":
    main()
