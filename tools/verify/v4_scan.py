"""V4 실행 중 불변식 전체 훑기 (검증 도구, 2026-12-18).

모든 인격을 계측(tests/verify/_v4_inv.py)을 건 채 보스·강한 적으로 돌려 위반을 모은다.
  python tools/verify/v4_scan.py [시행 수=40] [출력=/tmp/limbus_verify_out/v4_scan.json] [인격 id ...]
SIM_PROCS 와 상관없이 한 줄로 돈다 (계측 모음이 한 프로세스 안에 있어야 해서).
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))

import pytest  # noqa: E402
import simenv  # noqa: E402
import _v4_inv as V  # noqa: E402


def main():
    trials = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/limbus_verify_out/v4_scan.json"
    only = {int(x) for x in sys.argv[3:]}
    simenv.setup()
    sim = simenv.sim
    t0 = time.time()
    with pytest.MonkeyPatch.context() as mp:
        col = V.install(mp)
        for i in simenv.ids():
            if only and i["id"] not in only:
                continue
            simenv.run_boss(i["id"], trials=trials)
            sim.run_identity(i, simenv.rows().get(i["id"], {}), "strong", simenv.defs(), seed=i["id"] + 1, trials=trials)
            sim.NEVER.pop(i["id"], None)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    rows = col.table()
    json.dump({"trials": trials, "secs": round(time.time() - t0, 1), "kinds": col.kinds(), "rows": rows}, open(out, "w"),
              ensure_ascii=False, indent=1, default=str)
    print(f"[v4] {time.time() - t0:.0f}s 위반 종류:", col.kinds())
    return rows


if __name__ == "__main__":
    main()
