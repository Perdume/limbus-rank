"""V3 변형 관계: 설명문 줄 지우기 훑기 (2026-12-18).

'순수한 이득 줄'(피해량 +X%, 코인·최종·기본·합 위력 +N 만 있고 비용·부여·아군·감소가 없는 줄)을 하나씩 지우고(sim.strip_lines)
같은 씨앗(인격 id, 시행 200)으로 다시 돌린다. metrics 행은 계산식 패시브 나머지가 같도록 고친다(_v3_lines.keep_residual_row). 이득을 지웠는데 결과가 늘면 시뮬이 그 줄을 거꾸로 쓰거나 그 줄이 다른 것을 막고 있다는 뜻.
사용: SIM_PROCS=1 python tools/verify/v3_strip.py [--ids ...] [--shard 0/2] [--out /tmp/limbus_verify_out/v3_strip.jsonl]
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
import simenv  # noqa: E402

simenv.setup()
import _v3_meta as M  # noqa: E402
import _v3_lines as L  # noqa: E402

sim = simenv.sim


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--trials", type=int, default=200)
    ap.add_argument("--out", default="/tmp/limbus_verify_out/v3_strip.jsonl")
    a = ap.parse_args()
    k, n = map(int, a.shard.split("/"))
    cand = L.positive_lines()
    ids = [int(x) for x in a.ids.split(",")] if a.ids else sorted(cand)
    ids = ids[k::n]
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "a", encoding="utf-8") as f:
        for iid in ids:
            t0 = time.time()
            x = M.ident(iid)
            base = M.run(x, trials=a.trials)
            if not base:
                continue
            for line in cand.get(iid, []):
                y = L.strip_one(x, line)
                # 계산식 패시브 나머지(psv_dmg/psv_power - 시뮬 패시브 규칙)를 원래대로 둔다 (발견 V3-2)
                o = M.run(y, trials=a.trials, row=L.keep_residual_row(x, y, simenv.rows().get(iid, {})))
                f.write(json.dumps({"id": iid, "line": line, "base": base["sim_total"], "alt": o["sim_total"],
                                    "base_dmg": base["sim_dmg"], "alt_dmg": o["sim_dmg"],
                                    "base_clash": base["sim_clash"], "alt_clash": o["sim_clash"]}, ensure_ascii=False) + "\n")
                f.flush()
            print(iid, round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()
