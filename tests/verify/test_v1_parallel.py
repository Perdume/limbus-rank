"""V1 결정성 (병렬 실행 길): 작업자 수·시작 방식(fork/spawn/한 줄)·나눠 주는 순서·시행 수 배수 기본값·파이썬 판이 값을 바꾸지 않는지
(2026-12-18 검증).

32코어 준비(PR #63, pipeline/par.py) 뒤로 같은 계산이 세 길로 돈다: 리눅스는 fork 풀, 윈도우는 sim·giftsim 이 spawn(작업자가 init 으로
상태를 다시 만듦)·score·craft 가 한 줄, LIMBUS_PROCS=1 은 모두 한 줄. 세 길과 작업자 수가 같은 값을 내야 GCP 32코어 결과와 집 4코어
결과를 섞어 쓸 수 있다. par.py 가 없는 브랜치(main)에서는 par 검증은 건너뛰고 파이썬 판 검증만 돈다.

전체 단계 단위(sim·giftsim·score·craft_sync·craft 를 실제로 돌려 바이트 대조)는 tools/verify/v1_stage_matrix.py.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CHILD = os.path.join(HERE, "_v1_par_child.py")
HAS_PAR = os.path.exists(os.path.join(ROOT, "pipeline", "par.py"))
need_par = pytest.mark.skipif(not HAS_PAR, reason="pipeline/par.py 없음 (PR #63 전 브랜치)")


def child(mode, arg, procs=None, mp=None, hashseed="0", py=None, tmp=None, timeout=900):
    env = dict(os.environ)
    for k in ("LIMBUS_PROCS", "SIM_PROCS", "LIMBUS_MP", "LIMBUS_TRIALS_X"):
        env.pop(k, None)
    if procs is not None:
        env["LIMBUS_PROCS"] = env["SIM_PROCS"] = str(procs)
    if mp:
        env["LIMBUS_MP"] = mp
    env["PYTHONHASHSEED"] = str(hashseed)
    if tmp:
        env["LIMBUS_CACHE_DIR"] = str(tmp)   # 작업 순서 힌트(지난 실행 시간)를 저장소 밖에
    r = subprocess.run([py or sys.executable, CHILD, mode, json.dumps(arg)], env=env, capture_output=True, text=True,
                       timeout=timeout, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-3000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


# ---------- par.pmap 자체 ----------

@need_par
def test_pmap_same_as_serial_any_procs_order_chunk(tmp_path):
    """par.pmap: 작업자 1·2·3·5, 나눠 주는 순서(목록 순·긴 것 먼저·거꾸로), 묶음 크기 1·7 에서 [fn(x) for x in items] 와 같은 순서·값."""
    n_items = 60
    want = None
    seen = []
    for n in (1, 2, 3, 5):
        for cost in (None, [x % 7 for x in range(n_items)], [-x for x in range(n_items)]):
            for cs in (None, 1, 7):
                o = child("toy", {"n_items": n_items, "k": 11, "n": n, "cost": cost, "chunksize": cs}, procs=n, tmp=tmp_path)
                seen.append((n, o["any_child"]))
                if want is None:
                    want = o["out"]
                assert o["out"] == want, (n, cost, cs)
    assert want == [[x, 11, want[x][2]] for x in range(n_items)]
    assert any(c for n, c in seen if n > 1), "작업자 프로세스에서 돈 적이 없음 (병렬 길을 안 탐)"


@need_par
def test_pmap_spawn_runs_init_and_matches_fork(tmp_path):
    """LIMBUS_MP=spawn (윈도우 길): init 이 작업자마다 불려 전역을 다시 만들고, 값이 fork 길·한 줄과 같다."""
    arg = {"n_items": 40, "k": 5, "n": 3, "cost": [x % 5 for x in range(40)]}
    fork = child("toy", arg, procs=3, tmp=tmp_path)
    spawn = child("toy", arg, procs=3, mp="spawn", tmp=tmp_path)
    one = child("toy", {**arg, "n": 1}, procs=1, tmp=tmp_path)
    assert fork["fork"] and not spawn["fork"]
    assert spawn["any_child"]
    assert fork["out"] == spawn["out"] == one["out"]


@need_par
def test_pmap_nested_in_worker_runs_serial():
    """작업자 안에서 pmap 을 다시 부르면 한 줄로 돌고(작업자는 자식을 못 둠) 값이 같다."""
    sys.path.insert(0, os.path.join(ROOT, "pipeline"))
    import par
    if not par.can_fork():
        pytest.skip("fork 없음")
    out = par.pmap(_nested, [3, 4, 5], n=3)
    assert out == [[x * y for y in range(x)] for x in (3, 4, 5)]


def _nested(x):
    import par
    return par.pmap(lambda y: x * y, list(range(x)), n=4)


# ---------- 실제 단계: sim 본 실행 ----------

SIM_IDS = [10101, 10404, 10715, 11213]   # 가벼운 인격 + 메커니즘 스크립트(10715·11213)


@need_par
def test_sim_main_rows_fork_spawn_serial(tmp_path):
    """sim.pmap(sim._main_one) 한 행 전체(보스·강한 적·sim_cover·sim_need·키워드 값)가 fork 작업자 3·spawn 작업자 2·한 줄에서 같다.
    spawn 은 _spawn_init 이 정의 표를 다시 읽고 _spawn_state 로 main 이 정한 전역(_P·팀 공급·NEVER…)을 받아야 같다."""
    arg = {"ids": SIM_IDS}
    one = child("sim", arg, procs=1, tmp=tmp_path)
    fork = child("sim", arg, procs=3, tmp=tmp_path)
    spawn = child("sim", arg, procs=2, mp="spawn", tmp=tmp_path)
    assert one == fork, [i for i in one if one[i] != fork[i]]
    assert one == spawn, [i for i in one if one[i] != spawn[i]]
    assert all(one[str(i)] for i in SIM_IDS)


# ---------- 실제 단계: giftsim job ----------

GIFT_IDS = [10101, 10404]


@need_par
def test_giftsim_jobs_fork_spawn_serial(tmp_path):
    """giftsim.run_jobs (기프트 있음·없음 job) 가 fork 작업자 3·spawn 작업자 2(작업자마다 load() 로 입력을 다시 읽음)·한 줄에서 같다."""
    arg = {"ids": GIFT_IDS, "trials": 20}
    one = child("giftsim", arg, procs=1, tmp=tmp_path)
    fork = child("giftsim", arg, procs=3, tmp=tmp_path)
    spawn = child("giftsim", arg, procs=2, mp="spawn", tmp=tmp_path)
    assert len(one) == 8
    assert one == fork, [k[:60] for k in one if one[k] != fork[k]]
    assert one == spawn, [k[:60] for k in one if one[k] != spawn[k]]


# ---------- 시행 수 배수 기본값 ----------

def test_trials_x_default_is_identity():
    """LIMBUS_TRIALS_X 가 없거나 '1'·'1.0'(run.py 가 repr 로 넘김)이면 시행 수가 그대로 (32코어 준비 전과 같은 결과)."""
    code = ("import sys; sys.path.insert(0, %r); import sim; print(getattr(sim, 'TRIALS_X', 1), "
            "getattr(sim, 'scaled', lambda t: t)(200), getattr(sim, 'scaled', lambda t: t)(40))") % os.path.join(ROOT, "pipeline")
    outs = set()
    for v in (None, "1", "1.0"):
        env = dict(os.environ)
        env.pop("LIMBUS_TRIALS_X", None)
        if v:
            env["LIMBUS_TRIALS_X"] = v
        outs.add(tuple(subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout.split()[1:]))
    assert outs == {("200", "40")}


# ---------- 파이썬 판 ----------

ALT_PY = shutil.which("python3.12") if sys.version_info[:2] != (3, 12) else shutil.which("python3.13")


@pytest.mark.skipif(not ALT_PY, reason="비교할 다른 파이썬 판 없음")
def test_boss_same_on_other_python_version():
    """GCP VM(우분투 24.04, 파이썬 3.12)과 이 환경(3.13)처럼 파이썬 판이 달라도 시뮬 값이 같다
    (random.Random(seed)·튜플 hash·float 반올림이 판 사이에 같다). 표본 4명 40회."""
    arg = {"ids": [10101, 10715, 11213, 10608], "trials": 40}
    a = child("boss", arg)
    b = child("boss", arg, py=ALT_PY)
    assert a == b, [i for i in a if a[i] != b[i]]
