"""V3 변형 관계: 키워드 끄기(keyword_value)·팀 키워드 공급·강한 적 (2026-12-18).

- 자기 키워드를 끄면(block) 키워드 몫(sim.kw_part)은 늘지 않아야 한다. 이중 키워드 인격도 같다.
- 팀 키워드 공급을 없애면(supply=[]) 키워드 피해는 늘지 않고, 공급을 2배로 하면 줄지 않아야 한다.
- 강한 적(8+4x3)은 보통 보스(5+3x3)보다 합이 세므로 합 승률은 낮아야 한다 (data/sim.json 의 두 값).
"""
import json
import os

import pytest

import _v3_meta as M
from _v3_meta import v3_env  # noqa: F401  모듈마다 sim 전역을 main 과 같게
import simenv

sim = simenv.sim
DUAL_IDS = (10412, 10715, 10104)   # 이중 키워드 인격 표본: 경멸, 경외 료슈(출혈·진동), 중지 작은 형님 히스클리프(출혈·화상), 개화 E.G.O:: 동백 이상(진동·침잠)
SINGLE_IDS = (10106, 10211, 10109)   # 상태이상 키워드 하나: W사 3등급 정리 요원 이상(충전·파열), LCE E.G.O:: 홍염살 파우스트(화상), 약지 점묘파 스튜던트 이상(출혈)


def _kws(o):
    return [k for k in (simenv.by_id()[o["id"]].get("keywords_kr") or []) if sim.KW.get(k) in sim.KW5]


def test_strong_enemy_lowers_clash_committed():
    """강한 적의 합 승률(sim_clash_strong)은 보통 보스(sim_clash)보다 높지 않다. 씨앗이 달라(id, id+1) 표본 오차 0.03 까지 봐준다."""
    bad = [(o["id"], o["title"], o["sim_clash"], o["sim_clash_strong"]) for o in simenv.load("sim.json")
           if o["sim_clash"] is not None and o["sim_clash_strong"] is not None and o["sim_clash_strong"] > o["sim_clash"] + 0.03]
    assert not bad, bad


def test_keyword_value_unclipped_not_negative_committed():
    """키워드 값은 max(0, …) 로 잘려 저장된다. 자르기 전 값(kw_part(full) - sim_kwv_off)이 크게 음수면 키워드를 끌 때 몫이 늘었다는 뜻."""
    bad = []
    for o in simenv.load("sim.json"):
        if "sim_kwv_off" not in o:
            continue
        full = sim.kw_part(o)
        if full - o["sim_kwv_off"] < -max(0.5, 0.03 * full):
            bad.append((o["id"], o["title"], round(full, 2), o["sim_kwv_off"]))
    assert not bad, bad


def test_dual_keyword_block_changes_result():
    """이중 키워드 인격에 자기 키워드를 모두 끄면(block) 결과가 달라져야 한다 (적어도 키워드 피해가 준다).
    발견 V3-1 (재귀가 block 을 안 넘김) 은 2026-12-21 sim.run_identity 에서 고침."""
    for iid in DUAL_IDS:
        x = M.ident(iid)
        names = [k for k in x["keywords_kr"] if k in sim.KW]
        full = M.run(x, trials=60)
        off = M.run(x, trials=60, block=names)
        assert sim.kw_part(off) < sim.kw_part(full), (iid, x["title_kr"], names, sim.kw_part(full), sim.kw_part(off))


def test_committed_dual_keyword_kwv_not_zero(outdir):
    """발견 V3-1 (12/18 data 에서 이중 키워드 39명 sim_kwv = 0) 은 2026-12-21 고치고 다시 계산함."""
    zero = []
    for o in simenv.load("sim.json"):
        if len(_kws(o)) >= 2 and abs(sim.kw_part(o) - o["sim_kwv_off"]) < 1e-6:
            zero.append((o["id"], o["title"], o["sinner"], _kws(o), round(sim.kw_part(o), 2)))
    with open(os.path.join(outdir, "v3_dual_kwv_zero.json"), "w", encoding="utf-8") as f:
        json.dump(zero, f, ensure_ascii=False, indent=0)
    assert not zero, f"{len(zero)}명: {zero[:5]}"


def test_dual_keyword_block_fixed_lowers():
    """block 을 재귀에도 넘기면(M.kv_fixed, 고친 뒤 기대 동작) 이중 키워드 인격의 키워드 몫이 크게 준다: 발견 V3-1 의 크기 증거.
    둘 다 그 키워드 덱의 팀원 공급이 있는 실행끼리 견준다 (2026-12-12 부터 순위 시뮬의 기본 공급은 소속 아군뿐이라 몫이 작다)."""
    x = M.ident(10412)
    full = max((M.run(x, trials=60, supply=[k]) for k in M.status_kws(x)), key=lambda o: o["sim_total"])
    off = M.kv_fixed(x, simenv.rows()[10412], simenv.defs(), trials=60)
    assert sim.kw_part(off) < 0.8 * sim.kw_part(full), (sim.kw_part(full), sim.kw_part(off))


@pytest.mark.parametrize("iid", SINGLE_IDS)
def test_single_keyword_block_not_higher(iid):
    """키워드 하나인 인격: 자기 키워드를 끄면 키워드 몫이 늘지 않는다 (씨앗 3개 짝 비교, 노이즈 3 SE 또는 2% 까지)."""
    x = M.ident(iid)
    names = [k for k in x["keywords_kr"] if k in sim.KW]
    st = M.paired(iid, key=sim.kw_part, k=3, trials=100, alt_kw={"block": names})
    assert not M.violates(st, worse="higher", rel=0.02), M.fmt(iid, st)


def _supplied(n=3):
    """소속 아군이 대상에게 쌓아 주는 피해 키워드(화상·출혈·파열·침잠)가 가장 많은 인격 n 명. 누가 받는지는 그때의 티어를 따르므로 data/sim_assoc.json 에서 고른다."""
    sup = simenv.assoc()["sup"]
    return sorted(sup, key=lambda i: (-sum(p + c for k, (p, c) in sup[i].items() if k in ("Combustion", "Laceration", "Burst", "Sinking")), i))[:n]


@pytest.mark.parametrize("iid", _supplied())
def test_team_supply_monotone(iid):
    """팀 키워드 공급: 없애면(supply=[]) 키워드 피해가 늘지 않고, 2배로 하면 줄지 않는다."""
    st0 = M.paired(iid, key="sim_kw", k=3, trials=100, alt_kw={"supply": []})
    assert not M.violates(st0, worse="higher", rel=0.02), "공급 0: " + M.fmt(iid, st0)
    st2 = M.paired(iid, key="sim_kw", k=3, trials=100, patch=lambda: M.supply_scale(2.0))
    assert not M.violates(st2, worse="lower", rel=0.02), "공급 2배: " + M.fmt(iid, st2)


@pytest.mark.slow
def test_full_roster_keyword_block_fixed(outdir):
    """전체 명단: block 을 재귀까지 넘긴 '끈' 실행의 키워드 몫이 원래보다 크지 않다 (씨앗 1개, 3% 또는 0.5 까지).
    이중 키워드 인격의 고친 키워드 값(기대값)을 v3_kwv_fixed.json 에 남긴다."""
    rows, out, bad = simenv.rows(), [], []
    for iid, x in sorted(simenv.by_id().items()):
        names = [k for k in (x.get("keywords_kr") or []) if k in sim.KW]
        if not names:
            continue
        full = M.run(x)
        if not full:
            continue
        off = M.kv_fixed(x, rows.get(iid, {}), simenv.defs())
        v = sim.kw_part(full) - sim.kw_part(off)
        out.append({"id": iid, "title": x["title_kr"], "kws": names, "kwv_fixed": round(v, 2), "dual": len(M.status_kws(x)) > 1})
        if v < -max(0.5, 0.03 * sim.kw_part(full)):
            bad.append(out[-1])
    with open(os.path.join(outdir, "v3_kwv_fixed.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    assert not bad, bad
