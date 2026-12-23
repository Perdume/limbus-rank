"""V3 단조성: 더 좋은 입력이면 결과가 나빠지지 않는다 (2026-12-18).

같은 씨앗 여러 개로 기준과 바꾼 입력을 짝지어 돌린다 (_v3_meta.paired). 위력·적 세기를 바꾸면 합 결과가 달라져 난수 흐름이
갈리므로 '평균 짝 차이가 짝 표준오차 3배와 상대 바닥(1~3%)을 모두 넘는 쪽으로 나빠지면' 위반으로 본다.
- 모든 공격 스킬 기본 위력 +1, 코인 위력 +1(빼기 코인은 크기 -1) -> 직접 피해·합 승률이 낮아지지 않음
- 보스 코인 위력 +1 -> 합 승률이 높아지지 않고 받는 피해가 줄지 않음
- 적 레벨 +10 (enemy_level_diff) -> 받는 피해가 줄지 않음
- 시작 정신력 45 (더하기 코인만 가진 인격) -> 합 승률이 낮아지지 않음 (빼기 코인 인격은 반대가 맞다)
- 패시브 피해량 +20%p (metrics.json psv_dmg) -> 직접 피해가 낮아지지 않음
- 8턴 -> 9턴: 전투 전체 누적 피해(sim_curve 합)가 줄지 않음 (보스 체력도 턴 수에 맞춰 커진다: H_B ∝ turns - 1)
전체 명단은 @slow (씨앗 1개 훑기 + 의심만 씨앗 6개로 다시).
"""
import json
import os

import pytest

import _v3_meta as M
from _v3_meta import v3_env  # noqa: F401  모듈마다 sim 전역을 main 과 같게
import simenv

sim = simenv.sim
SAMPLE = (10101, 10211)   # LCB 이상, 홍염살 파우스트 (다른 테스트 파일과 같은 인격: 기준 실행 캐시 공유)
SUB_ID = 10705                   # 로보토미 E.G.O:: 여우비 히스클리프: 모든 편성 스킬이 빼기 코인


def _row_plus_psv(iid, d=20):
    r = dict(simenv.rows().get(iid, {}))
    r["psv_dmg"] = (r.get("psv_dmg") or 0) + d
    return r


REL = {
    # 이름: (paired 인자, 결과 키, 나빠지는 쪽)
    "기본위력+1": (dict(make=M.plus_base()), "sim_dmg", "lower"),
    "코인위력+1_피해": (dict(make=M.plus_coin()), "sim_dmg", "lower"),
    "코인위력+1_합": (dict(make=M.plus_coin()), "sim_clash", "lower"),
    "적코인+1_합": (dict(patch=lambda: M.enemy(dcoin=1)), "sim_clash", "higher"),
    "적코인+1_받는피해": (dict(patch=lambda: M.enemy(dcoin=1)), "sim_taken", "lower"),
    "적레벨+10_받는피해": (dict(patch=lambda: M.sim_state(enemy_level_diff=10)), "sim_taken", "lower"),
    "시작정신력45_합": (dict(patch=lambda: M.start_sp(45)), "sim_clash", "lower"),
    "9턴_누적피해": (dict(alt_kw={"turns": 9}), lambda o: sum(o["sim_curve"]), "lower"),
}


@pytest.mark.parametrize("name", list(REL))
def test_monotone_sample(name):
    kw, key, worse = REL[name]
    bad = []
    for iid in SAMPLE:
        st = M.paired(iid, key=key, k=3, trials=100, **kw)
        if M.violates(st, worse, rel=0.02, absf=0.02 if "합" in name else 0.1):
            bad.append(M.fmt(iid, st))
    assert not bad, bad


def test_passive_dmg_monotone():
    bad = []
    for iid in SAMPLE:
        st = M.paired(iid, key="sim_dmg", k=3, trials=100, alt_kw={"row": _row_plus_psv(iid)})
        if M.violates(st, "lower", rel=0.02):
            bad.append(M.fmt(iid, st))
    assert not bad, bad


def test_sub_coin_sanity_direction():
    """빼기 코인 인격은 정신력이 높으면 앞면(빼기)이 많아 합 승률이 오히려 낮아진다: 시작 정신력 45 가 합 승률을 올리면 이상."""
    st = M.paired(SUB_ID, key="sim_clash", k=3, trials=100, patch=lambda: M.start_sp(45))
    assert st["diff"] < 0.02, M.fmt(SUB_ID, st)


def test_confirm_asks_fresh_seeds():
    """훑기 확인: 첫 씨앗 6개에서만 나온 차이는 우연으로 보고, 새 씨앗 24개에서도 나오면 위반으로 돌려준다."""
    asked = []

    def measure(only_first):
        def f(seeds):
            asked.append(len(seeds))
            drop = 0.1 if not only_first or seeds[0] == 10101 else 0.0
            return M.stat([1.0 + 0.001 * (s % 3) for s in seeds], [1.0 - drop + 0.001 * (s % 3) + 1e-4 * (s % 2) for s in seeds])
        return f
    assert M.confirm(10101, measure(only_first=True), "lower", rel=0.02) is None
    st = M.confirm(10101, measure(only_first=False), "lower", rel=0.02)
    assert st["n"] == 24 and round(st["diff"], 2) == -0.1
    assert asked == [6, 24, 6, 24]
    assert M.confirm(10101, measure(only_first=False), "higher", rel=0.02) is None and asked[4:] == [6]   # 첫 6개가 멀쩡하면 거기서 끝


def _scan(name, ids, outdir):
    """전체 명단 훑기: 씨앗 1개(id)로 단조 관계를 보고, 상대 2% 넘게 거꾸로 간 인격만 씨앗을 늘려 다시 짝 비교 (M.confirm)."""
    kw, key, worse = REL[name]
    sus, bad = [], []
    for iid in ids:
        st = M.paired(iid, key=key, k=1, trials=200, **kw)
        if M.violates(st, worse, rel=0.02, absf=0.02 if "합" in name else 0.1):
            sus.append(iid)
    for iid in sus:
        st = M.confirm(iid, lambda ss, i=iid: M.paired(i, key=key, seeds=ss, trials=200, **kw), worse, rel=0.02, absf=0.02 if "합" in name else 0.1)
        if st:
            bad.append(M.fmt(iid, st))
    with open(os.path.join(outdir, f"v3_mono_{name}.json"), "w", encoding="utf-8") as f:
        json.dump({"suspects": sus, "confirmed": bad}, f, ensure_ascii=False, indent=0)
    return bad


def _all_ids():
    return sorted(i for i, x in simenv.by_id().items() if M.atk_skills(x))


@pytest.mark.slow
@pytest.mark.parametrize("name", ["기본위력+1", "코인위력+1_피해", "코인위력+1_합", "적코인+1_합", "적코인+1_받는피해", "적레벨+10_받는피해", "9턴_누적피해"])
def test_monotone_full_roster(name, outdir):
    bad = _scan(name, _all_ids(), outdir)
    assert not bad, bad


@pytest.mark.slow
def test_sanity_full_roster_add_only(outdir):
    ids = [i for i in _all_ids() if not M.has_sub(M.ident(i))]
    bad = _scan("시작정신력45_합", ids, outdir)
    assert not bad, bad
