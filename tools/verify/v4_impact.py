"""V4 발견 '사망 뒤 체력 회복' 의 영향 재기 (검증 도구, 2026-12-18).

본 실행과 같은 보스전(200회, NEVER 다시 돌리기)을 계측한 채 두 번 돈다:
  그대로 / 사망한 유닛의 체력이 오르지 않게 (_v4_inv.install(no_revive=True), 고친다면의 흉내)
인격마다 sim_surv(생존: 전투 끝 체력 / 최대, 사망 뒤 더 맞은 몫은 음수)·sim_dead·sim_heal·sim_total 차이를 CSV 로.

  python tools/verify/v4_impact.py [--procs N] [--out /tmp/limbus_verify_out/v4_impact.csv]
"""
import argparse
import csv
import multiprocessing as mp
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))

import pytest  # noqa: E402
import simenv  # noqa: E402
import _v4_inv as V  # noqa: E402

sim = simenv.sim
KEYS = ("sim_surv", "sim_dead", "sim_heal", "sim_total")


def _one(args):
    iid, nr = args
    with pytest.MonkeyPatch.context() as m:
        V.install(m, no_revive=nr)
        o = simenv.run_boss(iid)
        sim.NEVER.pop(iid, None)
        kinds = {r["kind"] for r in V.COL.table()}
    return iid, nr, ({k: o.get(k) for k in KEYS} if o else None), sorted(kinds & V.KNOWN)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=int(os.environ.get("LIMBUS_PROCS") or os.cpu_count() or 1))
    ap.add_argument("--out", default=os.path.join(os.environ.get("LIMBUS_VERIFY_OUT", "/tmp/limbus_verify_out"), "v4_impact.csv"))
    a = ap.parse_args(argv)
    simenv.setup()
    js = [(i["id"], nr) for i in simenv.ids() for nr in (False, True)]
    if a.procs > 1:
        with mp.get_context("fork").Pool(a.procs) as pool:
            res = pool.map(_one, js, chunksize=2)
    else:
        res = [_one(j) for j in js]
    R = {}
    for iid, nr, o, kinds in res:
        R.setdefault(iid, {})[nr] = (o, kinds)
    by = simenv.by_id()
    rows = []
    for iid, d in R.items():
        (a0, k0), (b0, _) = d[False], d[True]
        if not a0 or not b0:
            continue
        rows.append({"id": iid, "name": f"{by[iid]['title_kr']} {by[iid]['sinner_kr']}", "found": " ".join(k0),
                     **{f"{k}": a0[k] for k in KEYS}, **{f"{k}_fixed": b0[k] for k in KEYS},
                     **{f"d_{k}": round((b0[k] or 0) - (a0[k] or 0), 3) for k in KEYS}})
    rows.sort(key=lambda r: r["d_sim_surv"])
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    ch = [r for r in rows if r["d_sim_surv"] or r["d_sim_total"]]
    print(f"[v4 impact] 인격 {len(rows)}, 바뀐 인격 {len(ch)}")
    for r in ch[:25]:
        print(r["id"], r["name"], r["found"], "surv", r["sim_surv"], "->", r["sim_surv_fixed"], "total", r["sim_total"], "->", r["sim_total_fixed"])
    return rows


if __name__ == "__main__":
    main()
