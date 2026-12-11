"""병렬 실행 공용 도구 (2026-12-11 사용자 "멀티코어 32개를 쉴 타이밍 없이 풀로 돌려볼수있도록 기획과 준비해놔").

작업자 수: 환경 변수 LIMBUS_PROCS (없으면 옛 이름 SIM_PROCS, 그것도 없으면 CPU 수). 1 이면 한 줄로 돈다.
run.py --procs N 이 LIMBUS_PROCS 를 정해 모든 단계(craft_sync 의 동기화 단계 계산 포함)에 물려준다.

시작 방식:
- fork 가 되는 곳(리눅스): 작업자가 부모 메모리 상태를 그대로 물려받는다. 그래서 작업 함수가 main() 안의 닫힌 함수여도 되고,
  작업 목록도 피클하지 않는다(번호만 보냄). 결과만 피클로 돌아온다.
- fork 가 안 되는 곳(윈도우, 맥): init 으로 작업자 상태를 다시 만들 수 있는 작업만 spawn 으로 돌리고, 나머지는 한 줄로.
  LIMBUS_MP=spawn 이면 리눅스에서도 spawn 길을 시험할 수 있다.
결과는 어느 길이든 items 순서 그대로이고 값도 같다 (작업마다 씨앗이 정해져 있고 작업끼리 상태를 나누지 않는다).

나눠 주는 순서: cost(작업마다 예상 시간)를 주면 오래 걸릴 것부터 준다 (LPT). 맨 끝에 오래 걸리는 작업 하나가 남아 다른 작업자가
노는 꼬리를 줄인다. 작업자는 끝나는 대로 다음 작업을 받는다 (imap_unordered).
"""
import multiprocessing as mp
import os
import time

_FN = None      # fork 작업자가 물려받는 작업 함수
_ITEMS = None   # fork 작업자가 물려받는 작업 목록


def procs():
    """작업자 수: LIMBUS_PROCS > SIM_PROCS > CPU 수 (1 이상)."""
    v = os.environ.get("LIMBUS_PROCS") or os.environ.get("SIM_PROCS")
    try:
        n = int(v) if v else (os.cpu_count() or 1)
    except ValueError:
        n = os.cpu_count() or 1
    return max(1, n)


def can_fork():
    return "fork" in mp.get_all_start_methods() and os.environ.get("LIMBUS_MP", "").lower() != "spawn"


def _call(j):
    t0 = time.perf_counter()
    r = _FN(_ITEMS[j])
    return j, r, time.perf_counter() - t0


def _timed(fn, x):
    t0 = time.perf_counter()
    r = fn(x)
    return r, time.perf_counter() - t0


class _Spawned:
    """spawn 작업자용: fn(x) 와 걸린 시간 (피클되는 모듈 최상위 함수를 감쌈)."""
    def __init__(self, fn):
        self.fn = fn

    def __call__(self, x):
        return _timed(self.fn, x)


def _chunk(n_items, n):
    """작업이 작업자 수의 몇 배 안 되면 1개씩, 많으면 작업자마다 대략 48번 받도록 묶음 (주고받는 비용을 줄이되 끝의 꼬리는 묶음 하나 길이로)."""
    return 1 if n_items <= 8 * n else max(1, n_items // (n * 48))


def _order(n_items, cost):
    if cost is None:
        return list(range(n_items))
    return sorted(range(n_items), key=lambda j: -cost[j])   # 같은 값이면 원래 순서 (안정 정렬)


def pmap(fn, items, cost=None, n=None, init=None, initargs=(), chunksize=None, times=None):
    """[fn(x) for x in items] 와 같은 값을 프로세스 여러 개로.
    fn: fork 길에서는 아무 함수(닫힌 함수 포함). spawn 길에서는 모듈 최상위 함수여야 하고 init(*initargs) 가 작업자 상태를 만든다.
    cost: 작업마다 예상 시간 (클수록 먼저 나눠 줌). None 이면 목록 순서.
    times: 리스트를 주면 작업마다 걸린 초를 items 순서로 채움 (다음 실행의 cost 로 쓰라고).
    init 이 없고 fork 도 안 되면 한 줄로 (지금까지와 같음)."""
    global _FN, _ITEMS
    items = list(items)
    n = min(n or procs(), len(items))
    tm = [0.0] * len(items)
    if times is not None:
        times[:] = tm
    if n <= 1 or len(items) < 2 or mp.current_process().daemon:   # 작업자 안에서 다시 부르면 한 줄로 (작업자는 자식을 못 둠)
        out = []
        for j, x in enumerate(items):
            r, tm[j] = _timed(fn, x)
            out.append(r)
        if times is not None:
            times[:] = tm
        return out
    order = _order(len(items), cost)
    cs = chunksize or _chunk(len(items), n)
    out = [None] * len(items)
    if can_fork():
        _FN, _ITEMS = fn, items
        try:
            with mp.get_context("fork").Pool(n) as pool:
                for j, r, dt in pool.imap_unordered(_call, order, chunksize=cs):
                    out[j], tm[j] = r, dt
        finally:
            _FN, _ITEMS = None, None
    elif init is None:
        return pmap(fn, items, n=1, times=times)
    else:
        with mp.get_context("spawn").Pool(n, initializer=init, initargs=initargs) as pool:
            for j, (r, dt) in zip(order, pool.imap(_Spawned(fn), [items[j] for j in order], chunksize=cs)):
                out[j], tm[j] = r, dt
    if times is not None:
        times[:] = tm
    return out


def _cost_path(name):
    d = os.environ.get("LIMBUS_CACHE_DIR") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sources", "run_cache")
    return os.path.join(d, "cost_" + name + ".json")


def load_cost(name):
    """지난 실행에서 잰 작업별 시간 {열쇠: 초} (나눠 주는 순서에만 씀, 계산 값에는 영향 없음).
    이 컴퓨터의 기록(sources/run_cache)이 없으면 저장소에 넣어 둔 힌트(tools/cost_hints, 새 VM 첫 실행용), 그것도 없으면 {}."""
    import json
    hint = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "cost_hints", "cost_" + name + ".json")
    for p in (_cost_path(name), hint):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return {}


def save_cost(name, times):
    """작업별 시간을 다음 실행의 순서 힌트로 남김 (실패해도 계산은 계속)."""
    import json
    try:
        p = _cost_path(name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = f"{p}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({k: round(v, 4) for k, v in times.items()}, f)
        os.replace(tmp, p)
    except OSError:
        pass
