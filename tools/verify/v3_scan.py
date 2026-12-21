"""V3 변형 관계 전체 명단 훑기 (2026-12-18). 씨앗 = 인격 id, 시행 200 으로 기준과 바꾼 입력을 한 번씩 돌려 JSON 줄로 남긴다.

사용: SIM_PROCS=1 python tools/verify/v3_scan.py --rel bp1,coin,enemy,sp45,lvl,rename,revpsv,sup0,sup2 [--shard 0/2] [--ids 10101,10102] [--out /tmp/limbus_verify_out/v3_scan.jsonl]
의심 사례는 tests/verify/test_v3_*.py 의 여러 씨앗 짝 비교로 다시 확인한다.
"""
import argparse
import contextlib
import copy
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
import simenv  # noqa: E402

simenv.setup()
import _v3_meta as M  # noqa: E402

KEYS = ("sim_total", "sim_dmg", "sim_kw", "sim_clash", "sim_taken", "sim_surv")


def pick(o):
    return {k: o.get(k) for k in KEYS} if o else None


REL = {
    "bp1": lambda x: (M.plus_base()(copy.deepcopy(x)), None, {}),
    "coin": lambda x: (M.plus_coin()(copy.deepcopy(x)), None, {}),
    "enemy": lambda x: (x, lambda: M.enemy(dcoin=1), {}),
    "ebase": lambda x: (x, lambda: M.enemy(dbase=2), {}),
    "sp45": lambda x: (x, lambda: M.start_sp(45), {}),
    "lvl": lambda x: (x, lambda: M.sim_state(enemy_level_diff=10), {}),
    "rename": lambda x: (M.rename(copy.deepcopy(x)), None, {}),
    "revpsv": lambda x: (M.reverse_passives(copy.deepcopy(x)), None, {}),
    "revsk": lambda x: (M.reverse_skills(copy.deepcopy(x)), None, {}),
    "sup0": lambda x: (x, None, {"supply": []}),
    "sup2": lambda x: (x, lambda: M.supply_scale(2.0), {}),
    "psv": lambda x: (x, None, {"row": {**simenv.rows().get(x["id"], {}), "psv_dmg": (simenv.rows().get(x["id"], {}).get("psv_dmg") or 0) + 20}}),
    "turn9": lambda x: (x, None, {"turns": 9}),
    "spd3": lambda x: (M.faster(3)(copy.deepcopy(x)), None, {}),
    "noally": lambda x: (x, lambda: _patch_dict(simenv.sim.ALLY_SUP, {}), {}),
    "noneg": lambda x: (x, lambda: _no_neg(), {}),
    "blkother": lambda x: (x, None, {"block": [k for k in simenv.sim.KW if k not in (x.get("keywords_kr") or [])]}),
}


@contextlib.contextmanager
def _patch_dict(d, new):
    old = dict(d)
    d.clear()
    d.update(new)
    try:
        yield
    finally:
        d.clear()
        d.update(old)


@contextlib.contextmanager
def _no_neg():
    """팀원이 대상에게 거는 다른 부정 효과 0 (TEAM_NEG_BY 비움 + sim_state neg_team 0)."""
    with _patch_dict(simenv.sim.TEAM_NEG_BY, {}), M.sim_state(neg_team=0):
        yield


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rel", default="bp1,coin,enemy,sp45,lvl,rename,revpsv")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--ids", default="")
    ap.add_argument("--trials", type=int, default=200)
    ap.add_argument("--out", default="/tmp/limbus_verify_out/v3_scan.jsonl")
    a = ap.parse_args()
    k, n = map(int, a.shard.split("/"))
    ids = [int(x) for x in a.ids.split(",")] if a.ids else sorted(simenv.by_id())
    ids = ids[k::n]
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    rels = a.rel.split(",")
    with open(a.out, "a", encoding="utf-8") as f:
        for iid in ids:
            t0 = time.time()
            x0 = M.ident(iid)
            base = M.run(x0, trials=a.trials)
            if not base:
                continue
            rec = {"id": iid, "base": pick(base)}
            for r in rels:
                x1, patch, kw = REL[r](x0)
                row = kw.pop("row", None)
                if patch:
                    with patch():
                        o = M.run(x1, trials=a.trials, row=row, **kw)
                else:
                    o = M.run(x1, trials=a.trials, row=row, **kw)
                rec[r] = pick(o)
                if r == "turn9" and o:
                    rec[r]["sum"] = sum(o["sim_curve"])
                    rec["base"]["sum"] = sum(base["sim_curve"])
            rec["sec"] = round(time.time() - t0, 2)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()


if __name__ == "__main__":
    main()
