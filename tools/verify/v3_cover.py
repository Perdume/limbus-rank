"""발견 V3-2 의 크기 (2026-12-18): sim_cover 의 분류마다 패시브 규칙이 바뀌는 것만, 계산식 패시브 나머지를 맞춰 몫 d 를 다시 잰다.
사용: SIM_PROCS=1 python tools/verify/v3_cover.py [--out /tmp/limbus_verify_out/v3_cover.json]
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
import simenv  # noqa: E402

sim = simenv.setup()
import _v3_lines as L  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/limbus_verify_out/v3_cover.json")
    a = ap.parse_args()
    texts, tcount = sim.cover_texts(simenv.ids())
    res = {}
    for o in simenv.load("sim.json"):
        if o.get("sim_pair"):
            continue
        r = L.cover_residual(o["id"], texts, tcount)
        if r:
            res[o["id"]] = {"title": o["title"], "sinner": o["sinner"], "cats": r}
            print(o["id"], o["title"], r, flush=True)
    json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    ch = [(i, c) for i, v in res.items() for c in v["cats"] if abs(c[2] - c[1]) > 0.05]
    print("분류 몫이 0.05 넘게 바뀐 항목:", len(ch), "인격", len({i for i, _ in ch}), "음수였던 항목:", sum(1 for _, c in ch if c[1] < 0))
