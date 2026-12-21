"""V3 변형 관계: 바뀌면 안 되는 것 (2026-12-18).

- 같은 인격·같은 씨앗은 몇 번째로 돌리든, 다른 인격을 먼저 돌렸든 결과가 같다 (병렬 pmap 은 인격 순서가 작업자마다 다르다).
- 시뮬은 입력 인격 사전을 바꾸지 않는다.
- 칭호 이름·패시브 순서는 결과에 상관없다 (같은 씨앗이면 똑같아야 한다).
- 스킬 목록 순서는 덱을 섞기 전 순서만 바꾸므로 같은 분포: 씨앗 여러 개 평균이 노이즈 안에서 같다.
- 시행 수: 시행이 앞에서부터 차례로 같은 난수를 쓰므로 120 회의 앞 60 회 = 60 회 실행 (합에서 빼면 뒤 60 회 평균).
  뒤 60 회도 같은 분포여야 한다 (시행 사이에 상태가 새면 뒤쪽 평균이 앞쪽과 체계적으로 달라진다).
"""
import copy
import json
import math
import statistics

import pytest

import _v3_meta as M
from _v3_meta import v3_env  # noqa: F401  모듈마다 sim 전역을 main 과 같게
import simenv

sim = simenv.sim
IDS = (10101, 10412, 10705, 10313, 10813)   # LCB 이상, 경멸·경외 료슈, 여우비 히스클리프(빼기 코인), 흑수 - 미 돈키호테, 정사무소 대표 이스마엘
NUM = ("sim_total", "sim_dmg", "sim_kw", "sim_clash", "sim_taken", "sim_surv", "sim_curve", "sim_sp", "sim_boss_stg", "sim_stg_team")


def _sig(o):
    return {k: o.get(k) for k in NUM}


def test_order_independent_rerun():
    """인격 여러 개를 앞에서 뒤로, 다시 뒤에서 앞으로 돌려도 인격마다 결과가 같다 (전역 상태가 새지 않음)."""
    fwd = {i: _sig(M.run(M.ident(i), trials=60)) for i in IDS}
    bwd = {i: _sig(M.run(M.ident(i), trials=60)) for i in reversed(IDS)}
    diff = [i for i in IDS if fwd[i] != bwd[i]]
    assert not diff, [(i, fwd[i]["sim_total"], bwd[i]["sim_total"]) for i in diff]


def test_run_does_not_mutate_input():
    for i in IDS[:3]:
        x = M.ident(i)
        before = copy.deepcopy(x)
        M.run(x, trials=20)
        assert x == before, i


@pytest.mark.parametrize("make", [M.rename, M.reverse_passives], ids=["칭호이름", "패시브순서"])
def test_cosmetic_change_identical(make):
    for i in IDS:
        a = M.run(M.ident(i), trials=60)
        b = M.run(make(copy.deepcopy(M.ident(i))), trials=60)
        assert _sig(a) == _sig(b), (i, a["sim_total"], b["sim_total"])


@pytest.mark.parametrize("iid", IDS[:3])
def test_skill_order_same_distribution(iid):
    """스킬 목록을 뒤집어도 덱 분포는 같다: 씨앗 4개 짝 평균 차이가 짝 SE 3배·3% 안."""
    st = M.paired(iid, make=M.reverse_skills, k=4, trials=100)
    assert not M.violates(st, "lower", rel=0.03) and not M.violates(st, "higher", rel=0.03), M.fmt(iid, st)


def test_trials_halves_stationary():
    """시행 앞 절반과 뒤 절반의 평균 차이(씨앗 4개 x 인격 3명)가 0 근처: 시행 사이에 상태가 새지 않는다.
    z = 평균 차이 / 표준오차, |z| < 3.5."""
    d = []
    for i in IDS[:3]:
        for s in M.seeds_of(i, 4):
            a = M.run(M.ident(i), seed=s, trials=60)
            b = M.run(M.ident(i), seed=s, trials=120)
            first, second = a["sim_total"], (b["sim_total"] * 120 - a["sim_total"] * 60) / 60
            d.append((second - first) / max(1e-9, b["sim_total"]))
    m, se = statistics.mean(d), statistics.stdev(d) / math.sqrt(len(d))
    assert abs(m) < 3.5 * se + 0.005, (m, se, d)


@pytest.mark.parametrize("iid", (10305, 10710, 10101))
def test_team_neg_count_irrelevant_without_text(iid):
    """설명문에 '부정 효과'가 없는 인격은 팀원이 거는 다른 부정 효과 수(TEAM_NEG_BY)와 상관없다. 난수 소비를 맞추려고
    분포 길이는 그대로 두고 0개 확정 대 최대 개수 확정을 비교한다 (2026-12-21: 분포를 비우는 비교는 난수 한 번을 덜 써서
    씨앗 6개 짝 비교에서도 +7% 처럼 보였다 -> 노이즈였음)."""
    x = M.ident(iid)
    assert "부정" not in json.dumps(x, ensure_ascii=False)
    lo = {k: [1.0] + [0.0] * (len(v) - 1) for k, v in sim.TEAM_NEG_BY.items()}
    hi = {k: [0.0] * (len(v) - 1) + [1.0] for k, v in sim.TEAM_NEG_BY.items()}
    with M.patch_dict(sim.TEAM_NEG_BY, lo):
        a = M.run(x, trials=60)
    with M.patch_dict(sim.TEAM_NEG_BY, hi):
        b = M.run(x, trials=60)
    assert _sig(a) == _sig(b), (iid, a["sim_total"], b["sim_total"])
