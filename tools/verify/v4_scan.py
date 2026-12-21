"""V4 실행 중 불변식 전체 훑기 (검증 도구, 2026-12-18).

모든 인격을 계측(tests/verify/_v4_inv.py)을 건 채 여러 실행 경로로 돌려 위반을 모은다.

  python tools/verify/v4_scan.py [--modes base,main,swap,gift,deck,ego,fuzz] [--trials 40] [--fuzz 2000]
                                 [--procs N] [--out /tmp/limbus_verify_out/v4_scan.json] [--ids 10101 10102 ...] [--shard k/n]

경로 (mode):
  base  보스(NEVER 다시 돌리기 포함)·강한 적, --trials 회 (예전 v4_scan 과 같음)
  main  sim._main_one 그대로: 보스·강한 적 200회, 효과별 몫(coverage_one), 키워드 의존도(keyword_need, 줄 지우기),
        키워드 값(keyword_value, 키워드 끄기) — data/sim.json 을 만드는 본 실행과 같은 경로·시행 수
  swap  sim._swap_one: 거울 던전 스킬 교체 1회 세 가지 (덱 구성 바꾼 인격)
  gift  giftsim 단독 맥락: 자기 키워드 기프트 전부 / 범용만, 편성 번호 1·4·7, --trials 회
  deck  giftsim 덱 맥락: 덱마다 출전 자리 하나씩 (편성 번호 = 자리 순서), 덱 기프트 묶음, --trials 회
  ego   E.G.O 118개를 가짜 인격(_v4_inv.ego_pseudo)으로 보스전 --trials 회
  fuzz  진짜 설명문 줄을 무작위로 섞은 가짜 인격 --fuzz 개 (줄 속 수를 0·99·999 같은 극단값으로도), 10회씩
일은 인격(또는 덱·E.G.O·퍼징 씨앗) 하나씩 fork 프로세스 --procs 개에 나눈다. 각 일은 자기 위반 표를 돌려주고 여기서 합친다.
예외로 죽은 일은 'crash' 위반으로 남긴다 (예외 종류·마지막 줄).
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
import time
import traceback
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))

import simenv  # noqa: E402
import _v4_inv as V  # noqa: E402

sim = simenv.sim
MODES = ("base", "main", "swap", "gift", "deck", "ego", "fuzz")
_A = {}


def _prep(modes, trials):
    """부모에서 한 번: 전역(팀 공급·TEAM_DMG·NEVER 등)을 본 실행과 같게 채우고, 계측을 건다. fork 자식이 물려받는다."""
    simenv.setup()
    _A["trials"] = trials
    if "main" in modes:
        texts, tcount = sim.cover_texts(simenv.ids())
        sim._P.update(texts=texts, tcount=tcount)
    if "swap" in modes:
        sim._P["md_base"] = {k: v["sim_total"] for k, v in simenv.committed_sim().items() if v.get("sim_total")}
    if "gift" in modes or "deck" in modes:
        import _v3_gift
        _A["gs"] = _v3_gift.gs()   # giftsim.load(): sim 전역을 sim.json 값으로 (simenv.setup 과 같은 값)
        simenv.setup()             # TEAM_DMG 등을 다시 본 실행 값으로
    if "ego" in modes:
        _A["egos"] = {e["id"]: e for e in simenv.load("egos.json")}
    import pytest
    if "mp" in _A:   # 같은 프로세스에서 다시 부르면 (pytest 가 경로마다) 앞 계측을 먼저 되돌린다
        _A["mp"].undo()
    _A["mp"] = pytest.MonkeyPatch()
    V.install(_A["mp"])


def _gift_solo(iid):
    gs = _A["gs"]
    W = gs.W
    if iid not in W["idx"]:
        return
    T, ta, sup = gs.solo_ctx(iid)
    b = gs.all_in(gs.families(None, T), [iid], T, ta, [])
    floor = [[g, 2] for g in gs.resolve(g for g in W["eff"] if W["kw"][g] == "범용")]
    for bun in (b, floor):
        for n in (1, 4, 7):
            gs.job((iid, bun, T, n, ta, sup, {"fixer_last": False}, _A["trials"]))


def _gift_deck(k):
    gs = _A["gs"]
    W = gs.W
    d = W["decks"][k]
    T = gs.formed(d, dict(W["GV"].deck_attr(d["team"], (d.get("ego") or {}).get("loadout"))))
    ta = gs.team_assoc(d["team"])
    b = gs.all_in(gs.families(d.get("keys"), T), d["team"], T, ta, [])
    info = {"fixer_last": False, **gs.deck_info(d)}
    for n, st in enumerate(gs.seats(d["team"]), 1):
        gs.job((st, b, T, n, ta, gs.supply_for(gs.entry(st), d["team"]), info, _A["trials"]))


def _task(job):
    mode, key = job
    V.COL.v.clear()
    V.COL.results.clear()
    V.COL.ends.clear()
    V.COL.n.clear()
    V.COL.calls = 0
    t0 = time.time()
    by = simenv.by_id()
    try:
        if mode == "base":
            simenv.run_boss(key, trials=_A["trials"])
            sim.run_identity(by[key], simenv.rows().get(key, {}), "strong", simenv.defs(), seed=key + 1, trials=_A["trials"])
            sim.NEVER.pop(key, None)
        elif mode == "main":
            sim._main_one(by[key])
            sim.NEVER.pop(key, None)
        elif mode == "swap":
            sim._swap_one(by[key])
        elif mode == "gift":
            _gift_solo(key)
        elif mode == "deck":
            _gift_deck(key)
        elif mode == "ego":
            sim.run_identity(V.ego_pseudo(_A["egos"][key]), {}, "boss", simenv.defs(), seed=key, trials=_A["trials"])
        elif mode == "fuzz":
            V.COL.stack.append((f"fuzz:{key}", "boss"))
            try:
                sim.run_identity(V.fuzz_ident(key), {}, "boss", simenv.defs(), seed=key, trials=10)
            finally:
                V.COL.stack.pop()
    except Exception as e:   # noqa: BLE001
        tb = traceback.extract_tb(e.__traceback__)
        last = tb[-1] if tb else None
        kind = "zero_per_step" if isinstance(e, ZeroDivisionError) and last and last.name == "value" and last.filename.endswith("conds.py") else "crash"
        V.COL.add(kind, f"{type(e).__name__}: {str(e)[:160]}", f"{os.path.basename(last.filename)}:{last.lineno} {last.name}" if last else "?",
                  None, (key if mode != "fuzz" else f"fuzz:{key}", mode))
    rows = V.COL.table()
    for r in rows:
        r["mode"] = mode
    return {"mode": mode, "key": key, "rows": rows, "secs": time.time() - t0, "calls": V.COL.calls, "n": dict(V.COL.n)}


def jobs_for(modes, only, nfuzz):
    ids = [i["id"] for i in simenv.ids() if not only or i["id"] in only]
    out = []
    for m in modes:
        if m in ("base", "main", "swap", "gift"):
            out += [(m, i) for i in ids]
        elif m == "deck":
            out += [(m, k) for k in range(len(_A["gs"].W["decks"]))]
        elif m == "ego":
            out += [(m, k) for k in sorted(_A["egos"])]
        elif m == "fuzz":
            out += [(m, k) for k in range(nfuzz)]
    return out


def merge(results, max_ex=3):
    agg = {}
    for res in results:
        for r in res["rows"]:
            k = (r["mode"], r["id"], r["enemy"], r["kind"], r["where"])
            e = agg.setdefault(k, {"mode": r["mode"], "id": r["id"], "enemy": r["enemy"], "kind": r["kind"], "where": r["where"], "n": 0, "ex": []})
            e["n"] += r["n"]
            e["ex"] = (e["ex"] + r["ex"])[:max_ex]
    return sorted(agg.values(), key=lambda e: (e["kind"], e["mode"], str(e["id"]), e["where"]))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--modes", default="base")
    ap.add_argument("--trials", type=int, default=40)
    ap.add_argument("--fuzz", type=int, default=500)
    ap.add_argument("--procs", type=int, default=int(os.environ.get("LIMBUS_PROCS") or os.cpu_count() or 1))
    ap.add_argument("--out", default=os.path.join(os.environ.get("LIMBUS_VERIFY_OUT", "/tmp/limbus_verify_out"), "v4_scan.json"))
    ap.add_argument("--ids", type=int, nargs="*")
    ap.add_argument("--shard", default="0/1", help="k/n: 일 목록의 k 번째 몫만 (pytest -n 으로 나눠 돌릴 때)")
    a = ap.parse_args(argv)
    modes = [m for m in a.modes.split(",") if m]
    bad = set(modes) - set(MODES)
    if bad:
        raise SystemExit(f"모르는 mode: {bad}")
    t0 = time.time()
    _prep(modes, a.trials)
    js = jobs_for(modes, set(a.ids or ()), a.fuzz)
    sk, sn = (int(x) for x in a.shard.split("/"))
    js = js[sk::sn]
    print(f"[v4] 일 {len(js)}개 ({', '.join(f'{m} {sum(1 for j in js if j[0] == m)}' for m in modes)}), 프로세스 {a.procs}", flush=True)
    if a.procs > 1 and "fork" in mp.get_all_start_methods():
        with mp.get_context("fork").Pool(a.procs) as pool:
            res = []
            for k, r in enumerate(pool.imap_unordered(_task, js, chunksize=1), 1):
                res.append(r)
                if k % 200 == 0:
                    print(f"[v4] {k}/{len(js)} {time.time() - t0:.0f}s", flush=True)
    else:
        res = [_task(j) for j in js]
    rows = merge(res)
    kinds = defaultdict(int)
    for r in rows:
        kinds[r["kind"]] += r["n"]
    stats = {}
    for m in modes:
        rs = [r for r in res if r["mode"] == m]
        n_ = defaultdict(int)
        for r in rs:
            for k, v in r["n"].items():
                n_[k] += v
        stats[m] = {"jobs": len(rs), "run_identity": sum(r["calls"] for r in rs), "cpu_secs": round(sum(r["secs"] for r in rs), 1), **n_,
                    "kinds": dict(sorted(((kd, sum(x["n"] for x in rows if x["mode"] == m and x["kind"] == kd))
                                          for kd in {x["kind"] for x in rows if x["mode"] == m}), key=lambda kv: -kv[1]))}
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    rep = {"modes": modes, "trials": a.trials, "fuzz": a.fuzz, "procs": a.procs, "shard": a.shard, "secs": round(time.time() - t0, 1),
           "kinds": dict(kinds), "stats": stats, "rows": rows, "known": sorted(V.KNOWN), "info": sorted(V.INFO)}
    json.dump(rep, open(a.out, "w"), ensure_ascii=False, indent=1, default=str)
    print(f"[v4] {time.time() - t0:.0f}s 위반 종류:", dict(kinds))
    for m, s in stats.items():
        print(f"[v4]  {m}: {s}")
    return rep


if __name__ == "__main__":
    main()
