"""V1 결정성·재현성 (거울 던전 기프트 시뮬 giftsim): 같은 job 이 같은 값, 해시 씨앗 무관, data/gift_sim.json 인격 행 재현,
프로세스 시작 방식 의존 (2026-12-18 검증).

giftsim.load() 는 sim 전역(팀 공급·NEVER)을 커밋된 파일 값으로 다시 채운다. simenv 와 같은 값이라 다른 검증에 영향 없음
(run_boss 는 NEVER 를 자기 id 로 다시 정한다).
"""
import json
import multiprocessing
import os
import subprocess
import sys

import pytest

import _v1_gift as VG

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
HAS_PAR = os.path.exists(os.path.join(ROOT, "pipeline", "par.py"))   # PR #63: giftsim 이 par.pmap(init=load) 로 spawn 작업자 상태를 다시 만듦
GIFT_SAMPLE = (10101, 10404, 10316, 10715, 11213, 10608, 10917, 11107)   # 10316 = 짝 인격 (자리 둘)


@pytest.fixture(scope="module")
def gs(env):
    VG.load()
    with open(os.path.join(ROOT, "data", "gift_sim.json"), encoding="utf-8") as f:
        return json.load(f)


def test_gift_job_repeat_same(gs):
    """기프트 job(단독 맥락, 범용 묶음, 편성 1번)을 두 번 돌려도 같은 값, 다른 인격을 사이에 돌려도 같은 값."""
    a = VG.one_job(10101)
    VG.one_job(10715)
    b = VG.one_job(10101)
    assert a == b


_CHILD = r"""
import json, sys
sys.path.insert(0, {here!r})
import simenv, _v1_gift as VG
simenv.setup()
print(json.dumps({{str(i): VG.counter_free(VG.one_job(i, gift=g)) for i in (10101, 10715) for g in ("floor",)}}, sort_keys=True))
"""


def test_gift_job_hashseed(gs):
    """기프트 job 이 PYTHONHASHSEED 777 새 프로세스와 이 프로세스(무작위 해시 씨앗)에서 같다 (기프트 이름 집합·조합 재료 집합 순회 순서 무관)."""
    here = json.loads(json.dumps({str(i): VG.counter_free(VG.one_job(i)) for i in (10101, 10715)}, sort_keys=True))
    for hs in (777,):
        r = subprocess.run([sys.executable, "-c", _CHILD.format(here=HERE)], env=dict(os.environ, PYTHONHASHSEED=str(hs), SIM_PROCS="1"),
                           capture_output=True, text=True, cwd=ROOT, timeout=600)
        assert r.returncode == 0, r.stderr[-2000:]
        assert json.loads(r.stdout.strip().split("\n")[-1]) == here, hs


def _entry_diff(e, c):
    return {k: (e[k], c.get(k)) for k in e if e[k] != c.get(k)}


@pytest.mark.slow
def test_gift_solo_entries_sample(gs):
    """data/gift_sim.json 인격 행(단독 맥락) 재현: 표본 8명 (짝 인격 포함). 인격당 1코어 약 10초."""
    bad = {}
    for i in GIFT_SAMPLE:
        e = VG.solo_entry(i)
        d = _entry_diff(e, gs["identities"][str(i)])
        if d:
            bad[i] = d
    assert not bad, bad


def _solo(i):
    return i, VG.solo_entry(i)


@pytest.mark.slow
def test_gift_solo_entries_all(gs, outdir):
    """198명 전부 (par.pmap 으로 LIMBUS_PROCS 만큼 병렬). 1코어 약 35분, 4코어 약 9분."""
    import par
    ids = sorted(int(k) for k in gs["identities"])
    res = par.pmap(_solo, ids)   # sim.pmap 은 인격별 시간을 x["id"] 로 적어 인격 dict 만 받는다
    bad = {i: _entry_diff(e, gs["identities"][str(i)]) for i, e in res if e is None or _entry_diff(e, gs["identities"][str(i)])}
    with open(os.path.join(outdir, "v1_gift_solo_all.json"), "w", encoding="utf-8") as f:
        json.dump({str(k): str(v)[:2000] for k, v in bad.items()}, f, ensure_ascii=False, indent=1)
    assert not bad, list(bad)[:10]


@pytest.mark.xfail(not HAS_PAR, strict=True, reason="발견 (main): giftsim.main 은 multiprocessing.Pool() 기본 시작 방식을 써서 작업자가 fork 로 물려받은 "
                                       "전역 W 에 기댄다. spawn(Windows 기본)·forkserver(파이썬 3.14 리눅스 기본)에서는 W 가 비어 "
                                       "job 이 KeyError. sim.pmap 처럼 fork 문맥을 명시하거나 한 줄로 돌려야 함. SIM_PROCS 도 안 따름")
def test_giftsim_job_needs_fork(gs):
    """giftsim.job 을 spawn 작업자에서 돌려도 이 프로세스와 같은 값이어야 한다.
    par.py 가 있는 브랜치(PR #63~)는 giftsim.run_jobs 가 par.pmap(init=load) 로 돌므로 같은 꼴(작업자마다 load)로 본다 -> 통과해야 함."""
    import giftsim as GS
    T, ta, sup, b, floor, nm, fm = VG.solo_args(10101)
    a = (10101, floor, T, 1, ta, sup, {"fixer_last": False}, 20)
    here = GS.job(a)
    with multiprocessing.get_context("spawn").Pool(1, initializer=GS.load if HAS_PAR else None) as p:
        there = p.map(GS.job, [a])[0]
    assert there == here
