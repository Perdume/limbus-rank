"""V3 변형 관계: 단점 없는 기프트를 더하면 인격 결과가 줄지 않는다 (2026-12-18).

인격 표본 x 단점 없는 기프트(마지막 단계)마다 '가짜 +0 묶음' 대 '가짜 +0 + 그 기프트' 를 같은 씨앗으로 돌려 sim_total 을 JSON 줄로 남긴다.
사용: SIM_PROCS=1 python tools/verify/v3_gifts.py [--ids 10101,...] [--trials 100] [--seeds 1] [--out /tmp/limbus_verify_out/v3_gifts.jsonl]
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
import simenv  # noqa: E402

simenv.setup()
import _v3_meta as M  # noqa: E402
import _v3_gift as GX  # noqa: E402

IDS = (10101, 10412, 10705, 10211, 10109, 10106, 10313, 10815)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default=",".join(map(str, IDS)))
    ap.add_argument("--gifts", default="")
    ap.add_argument("--trials", type=int, default=100)
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--out", default="/tmp/limbus_verify_out/v3_gifts.jsonl")
    a = ap.parse_args()
    ids = [int(x) for x in a.ids.split(",")]
    gl = GX.clean_gifts()
    if a.gifts:
        want = {int(x) for x in a.gifts.split(",")}
        gl = [g for g in gl if g[0] in want]
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with GX.fake_gifts(), open(a.out, "a", encoding="utf-8") as f:
        for iid in ids:
            for s in M.seeds_of(iid, a.seeds):
                base = GX.run_gift(iid, [(GX.INERT, 0)], seed=s, trials=a.trials)
                for g, nm, lv in gl:
                    o = GX.run_gift(iid, [(GX.INERT, 0), (g, lv)], seed=s, trials=a.trials)
                    f.write(json.dumps({"id": iid, "seed": s, "gift": g, "name": nm, "lv": lv, "base": base["sim_total"], "alt": o["sim_total"],
                                        "base_dmg": base["sim_dmg"], "alt_dmg": o["sim_dmg"], "base_clash": base["sim_clash"], "alt_clash": o["sim_clash"]},
                                       ensure_ascii=False) + "\n")
                    f.flush()
            print(iid, flush=True)


if __name__ == "__main__":
    main()
