"""V1 병렬 검증 하위 프로세스용 (2026-12-18): spawn 작업자가 import 할 수 있어야 해서 모듈 최상위 함수로 둔다.

python _v1_par_child.py <모드> <JSON 인자>  ->  stdout 에 JSON 결과.
모드:
  toy      par.pmap 으로 장난감 작업 (init 이 정한 전역을 작업이 읽음: spawn 이 init 을 부르는지 본다)
  sim      sim.pmap(sim._main_one, 표본) : sim.main() 이 병렬로 도는 본 실행 한 행 전체
  giftsim  giftsim.run_jobs : 단독 맥락 기프트 job 몇 개 (시행 수 줄임)
  boss     simenv.run_boss 표본 (파이썬 판 비교용, 병렬 없음)
환경 변수 LIMBUS_PROCS·LIMBUS_MP·PYTHONHASHSEED 는 부모가 정한다.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "pipeline"))

_TOY = {}


def toy_init(k):
    _TOY["k"] = k


def toy_fn(x):
    """init 이 정한 k 와 입력만의 함수. 작업마다 길이가 다르게 (나눠 주는 순서가 결과에 새는지)."""
    s = 0
    for j in range((x % 7) * 2000):
        s = (s * 31 + j + x) % 1000003
    return [x, _TOY.get("k"), s, os.getpid() != _TOY.get("parent")]


def _assoc_from_file(sim, D):
    """sim_assoc.json 이 있으면 sim.ASSOC 를 main 처럼 채운다 (안쪽 인격 번호 키를 정수로)."""
    p = os.path.join(D, "sim_assoc.json")
    if not (os.path.exists(p) and hasattr(sim, "ASSOC")):
        return
    a = json.load(open(p, encoding="utf-8"))
    sim.ASSOC.clear()
    sim.ASSOC.update({k: ({(int(x) if str(x).lstrip("-").isdigit() else x): y for x, y in v.items()} if isinstance(v, dict) else v)
                      for k, v in a.items()})


def main():
    mode, arg = sys.argv[1], json.loads(sys.argv[2])
    if mode == "toy":
        import par
        _TOY["parent"] = os.getpid()
        toy_init(arg["k"])
        cost = arg.get("cost")
        out = par.pmap(toy_fn, list(range(arg["n_items"])), cost=cost, n=arg.get("n"), init=toy_init, initargs=(arg["k"],),
                       chunksize=arg.get("chunksize"))
        print(json.dumps({"out": [o[:3] for o in out], "any_child": any(o[3] for o in out), "fork": par.can_fork()}))
    elif mode == "sim":
        import simenv
        sim = simenv.setup()
        _assoc_from_file(sim, simenv.D)
        texts, tcount = sim.cover_texts(simenv.ids())
        sim._P.update(texts=texts, tcount=tcount)
        ids = arg["ids"]
        res = sim.pmap(sim._main_one, [simenv.by_id()[i] for i in ids])
        out = {str(i): (r[0] if r else None) for i, r in zip(ids, res)}
        print(json.dumps(out, ensure_ascii=False, sort_keys=True, default=sorted))
    elif mode == "giftsim":
        import _v1_gift as VG
        GS = VG.GS
        VG.load()
        jobs = {}
        for i in arg["ids"]:
            T, ta, sup, b, floor, nm, fm = VG.solo_args(i)
            for bun in (b, floor):
                for n in (1, 5):
                    a = (i, bun, T, n, ta, sup, {"fixer_last": False}, arg["trials"])
                    jobs[GS.key_of(a)] = a
        keys = sorted(jobs)
        res = GS.run_jobs("v1test", keys, jobs) if hasattr(GS, "run_jobs") else [GS.job(jobs[k]) for k in keys]
        print(json.dumps({k: VG.counter_free(r) for k, r in zip(keys, res)}, ensure_ascii=False, sort_keys=True, default=sorted))
    elif mode == "boss":
        import simenv
        import _v1_util as U
        simenv.setup()
        print(json.dumps({str(i): U.pick(simenv.run_boss(i, trials=arg["trials"])) for i in arg["ids"]}, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
