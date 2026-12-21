"""V7 몬테카를로 잡음 검증 (2026-12-18 사용자 "검증 아이디어와 방안을 구축한다음에 테스트 돌려").

공개 순위 중 얼마가 신호이고 얼마가 씨앗 잡음인가.
- 빠른 검증: 도구가 생산 값을 그대로 다시 내는가 (sim_one · 짝 인격 합치기 · score.py 순위까지), 표본 씨앗 잡음 크기, √n 척도,
  잡음에 가장 크게 흔들리는 인격 몇 명만 다른 씨앗으로 바꿔 끼웠을 때 종합 판단 순위가 얼마나 움직이는가.
- 전체 검증(@slow, LIMBUS_VERIFY_FULL=1): 전체 명단 x 씨앗 3개로 시뮬 순위·종합 판단 순위 잡음 (tools/verify/v7_seeds.py 와 같은 함수).
결과 표는 V7_OUT (기본 /tmp/limbus_verify/v7).
"""
import math
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "verify"))
import _v7_lib as L  # noqa: E402
import v7_seeds as S  # noqa: E402

FULL_SEEDS = int(os.environ.get("V7_SEEDS", "3"))   # 전체 검증 씨앗 수 (기본 3 = 보고서 숫자와 같은 결정적 결과)
PROCS = int(os.environ.get("SIM_PROCS") or 1)


# ── 도구 자체 ──
def test_v7_stats_helpers():
    """순위 통계 도우미: 스피어만·켄달·등급 경계가 score.py tier_of 와 같다."""
    a = [1, 2, 3, 4, 5]
    assert L.spearman(a, a) == pytest.approx(1.0)
    assert L.spearman(a, a[::-1]) == pytest.approx(-1.0)
    assert L.kendall(a, [1, 2, 3, 5, 4]) == pytest.approx(0.8)
    assert list(L.rankdata([10, 20, 20, 5])) == [2, 3.5, 3.5, 1]
    tiers = [L.tier_of(p, 198) for p in range(198)]
    assert tiers.count("S") == 20 and tiers.count("A") == 40 and tiers[-1] == "D"
    m = L.committed_metrics()
    assert all(L.tier_of(r["rank_holistic"] - 1, len(m)) == r["tier_holistic"] for r in m.values())


def test_sim_one_matches_committed():
    """생산 씨앗 sim_one(보스 + NEVER 다시 + 강적 + 키워드 값)이 data/sim.json 의 점수 입력과 같다."""
    cs = {o["id"]: o for o in L.committed_sim_list()}
    for iid in (10101, 10104, 10614):
        o = L.sim_one(iid)
        for k in ("sim_total", "sim_dmg", "sim_clash", "sim_clash_strong", "sim_kwv", "sim_surv", "sim_stg_team", "sim_stg_kw", "sim_unparsed"):
            assert o[k] == pytest.approx(cs[iid][k], abs=1e-9), (iid, k)


def test_pair_merge_matches_committed():
    """짝 인격(10316 + 짝)을 sim.main 처럼 자리당 평균으로 합치면 커밋 행과 같다."""
    pm = L.pair_map()
    assert pm, "짝 인격이 없다"
    cs = {o["id"]: o for o in L.committed_sim_list()}
    for keep, drop in pm.items():
        sl = L.alt_simjson({keep: L.sim_one(keep), drop: L.sim_one(drop)})
        row = next(o for o in sl if o["id"] == keep)
        for k in ("sim_total", "sim_dmg", "sim_kwv", "sim_clash_strong"):
            assert row[k] == pytest.approx(cs[keep][k], abs=1e-6), (keep, k)


def test_fast_rank_matches_committed():
    """score.py 를 종합 판단 순위까지만 돌린 값(기프트 묶음은 빈 값)이 커밋 metrics.json 순위·점수와 같다."""
    r = L.fast_rank(L.make_run_dir("t_base"))
    m = L.committed_metrics()
    assert len(r) == len(m)
    bad = [i for i in m if r[i]["rank_holistic"] != m[i]["rank_holistic"] or r[i]["score_holistic"] != m[i]["score_holistic"]]
    assert not bad, bad[:10]


# ── 표본 잡음 ──
SAMPLE = [10101, 10104, 10307, 10614, 10905, 11107]   # 종합 판단 191·137·103·3·159·119위 (위아래 고루)
NSEED = 6   # 생산 씨앗 말고 다른 씨앗 수 (SD 추정 상대 오차 약 30%)
_C = {}


def _boss_seeds(ids, seeds, trials):
    key = (tuple(ids), seeds, trials)
    if key not in _C:
        res = S.run(ids, seeds, [trials], parts=("boss",), reuse_committed=False, log=False)
        _C[key] = np.array([[res[(i, k, trials)]["sim_total"] for k in range(seeds + 1)] for i in ids], float)
    return _C[key]


def test_seed_noise_sample_200():
    """200회에서 sim_total 의 씨앗 사이 상대 표준편차 (표본 6명 x 씨앗 7개). 기준: 중앙 ≤ 5%, 최대 ≤ 10%.
    인격 사이 차이에 견준 신뢰도(1 - 씨앗 분산/인격 사이 분산) ≥ 0.98."""
    a = _boss_seeds(SAMPLE, NSEED, 200)
    sd = a.std(axis=1, ddof=1)
    rel = sd / a.mean(axis=1)
    rel_s = ", ".join(f"{i}:{x:.3f}" for i, x in zip(SAMPLE, rel))
    assert float(np.median(rel)) <= 0.05 and float(rel.max()) <= 0.10, f"상대 SD {rel_s}"
    rel_between = 1 - float(np.mean(sd ** 2)) / float(np.var(a.mean(axis=1), ddof=1))
    assert rel_between >= 0.98, rel_between


def test_sqrt_n_scaling():
    """씨앗 SD 가 1/√시행 으로 준다 (50회 vs 200회, 표본 6명 x 씨앗 7개): log 기울기 -0.5 ± 0.25 (SD 추정 잡음 몫).
    그래야 '순위 SD < 1 에 필요한 시행 수 = 200 x (지금 순위 SD)²' 외삽이 맞다. 씨앗 10개로 따로 잰 값 -0.56."""
    s50 = _boss_seeds(SAMPLE, NSEED, 50).std(axis=1, ddof=1)
    s200 = _boss_seeds(SAMPLE, NSEED, 200).std(axis=1, ddof=1)
    slope = float(np.mean(np.log(s200 / s50)) / math.log(4))
    assert -0.75 <= slope <= -0.25, slope


# ── 순위 신뢰구간 도구 (tools/verify/v7_ci.py) ──
def test_v7_ci_rank_and_tier_helpers():
    """ranks_of 가 큰 점수부터 1, tier_index 가 score.py tier_of 와 같은 경계, 잡음 0 이면 구간 폭 0·등급 유지 1."""
    import v7_ci as C
    S = np.array([[0.3, 0.9, 0.1, 0.5]])
    assert C.ranks_of(S).tolist() == [[3, 1, 4, 2]]
    n = 198
    assert [("SABCD")[t] for t in C.tier_index(np.arange(n), n)] == [L.tier_of(p, n) for p in range(n)]
    mu = np.linspace(2, -2, 50)
    R = C.simulate(mu, np.zeros(50), None, B=200)
    s = C.summarize_ranks(R, np.arange(1, 51), 50)
    assert (s["p95"] - s["p5"]).max() == 0 and s["tier_same"].min() == 1.0


def test_v7_ci_noise_widens_with_sd():
    """점수 잡음이 이웃 간격보다 크면 구간이 넓어지고, 가정값 이동(shift)은 그 표본 순위를 그대로 따른다."""
    import v7_ci as C
    mu = np.linspace(1, 0, 40)   # 간격 0.0256
    small = C.summarize_ranks(C.simulate(mu, np.full(40, 0.002), None, B=4000), np.arange(1, 41), 40)
    big = C.summarize_ranks(C.simulate(mu, np.full(40, 0.05), None, B=4000), np.arange(1, 41), 40)
    assert (big["p95"] - big["p5"]).mean() > 3 * max(1.0, (small["p95"] - small["p5"]).mean())
    sh = np.zeros((2, 40))
    sh[1, 0] = -2.0   # 1위가 꼴찌로 가는 표본
    R = C.simulate(mu, np.zeros(40), sh, B=4000, noise=False)
    assert set(np.unique(R[:, 0])) == {1, 40}


def test_v7_seeds_reuse_roundtrip(tmp_path):
    """--reuse: seeds_*.json 원값을 (인격, 씨앗, 시행 수) 키로 다시 읽는다 (같은 씨앗은 결정적이라 다시 돌리지 않음)."""
    import json as _j
    p = tmp_path / "seeds_x.json"
    _j.dump({"turns": 8, "runs": [{"id": 1, "k": 2, "trials": 200, "sim_total": 3.0, "sim_dmg": 1.0},
                                  {"id": 1, "k": 3, "trials": 200, "error": "x"}]}, open(p, "w"))
    prev = S.load_prev([str(p)])
    assert list(prev) == [(1, 2, 200)] and prev[(1, 2, 200)]["sim_total"] == 3.0
