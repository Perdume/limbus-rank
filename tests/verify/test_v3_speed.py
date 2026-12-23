"""V3 단조성: 속도 (2026-12-18).

시뮬은 팀원 5명 속도를 인격 전체 속도 범위에서 뽑아 나보다 빠른 팀원 수(fast_)만큼 보스 체력을 내 공격 전에 깎는다 (README 팀 자원:
"보스 체력: 팀 평균 깎임(턴당 P_B) 중 나보다 빠른 팀원 몫을 먼저"). 그래서 느릴수록 팀원이 먼저 보스를 흐트러뜨려 내 공격이 흐트러짐 배율을 받고
보스가 합·공격을 못 한다. 반대로 빠를수록 직접 피해가 준다. 속도가 빨라서 얻는 이득(먼저 행동, 합 대상 고르기)은 모형에 없다.
- 관계 '속도 +3 이면 직접 피해가 크게 줄지 않는다'는 지금 어긋난다 (발견 V3-3, xfail).
- 팀원을 모두 나보다 느리게(또는 빠르게) 고정하면 속도 +3 은 결과를 하나도 바꾸지 않는다: 원인이 순서 모형뿐임을 확인.
- 팀원이 주는 [신속](ALLY_SUP)도 같은 이유로 피해를 깎는다 (@slow, 씨앗 24개). 2026-12-12 부터 순위 시뮬의 팀원은 소속 아군(ASSOC)이고
  [신속]을 받는 인격이 없어, 키워드 덱 맥락(supply 를 준 실행 = 기프트 시뮬·키워드 의존도)으로 잰다.
"""
import pytest

import _v3_meta as M
from _v3_meta import v3_env  # noqa: F401  모듈마다 sim 전역을 main 과 같게
import simenv

sim = simenv.sim


@pytest.mark.xfail(strict=True, reason="발견 V3-3: 속도 +3 이면 직접 피해가 준다 (LCB 수감자 료슈 10401 -28.5%, 홍염살 파우스트 10211 -9.8%, "
                                        "씨앗 6개 z -17.9/-12.0): 나보다 빠른 팀원 수만큼만 보스 흐트러짐을 먼저 당기는 순서 모형")
@pytest.mark.parametrize("iid", (10401, 10211))
def test_faster_not_worse(iid):
    st = M.paired(iid, make=M.faster(3), key="sim_dmg", k=6, trials=100)
    assert not M.violates(st, "lower", rel=0.05), M.fmt(iid, st)


@pytest.mark.parametrize("spd", [(1, 1), (99, 99)], ids=["팀원모두느림", "팀원모두빠름"])
def test_speed_only_matters_through_turn_order(spd):
    """팀원 속도를 고정하면 내 속도 +3 은 10401 결과를 바꾸지 않는다 (속도 조건이 없는 인격)."""
    x = M.ident(10401)
    with M.team_spd([spd]):
        a = M.run(x, trials=60)
        b = M.run(M.faster(3)(dict(x)), trials=60)
    assert a["sim_dmg"] == b["sim_dmg"] and a["sim_clash"] == b["sim_clash"], (a["sim_dmg"], b["sim_dmg"])


def test_turn_order_swing_size():
    """같은 인격(10401)이 팀원보다 늘 늦으면 늘 빠를 때보다 직접 피해가 크게 많다 (순서 모형의 크기: 씨앗 6개 11.3 vs 20.9)."""
    x = M.ident(10401)
    with M.team_spd([(1, 1)]):
        first = M.run(x, trials=60)["sim_dmg"]
    with M.team_spd([(99, 99)]):
        last = M.run(x, trials=60)["sim_dmg"]
    assert last > 1.4 * first, (first, last)


@pytest.mark.slow
@pytest.mark.xfail(strict=True, reason="발견 V3-3: 팀원이 주는 [신속]을 빼면 LCB 수감자 이상(10101) 직접 피해가 +10.5% (씨앗 12개, z +3.7). "
                                        "소속 아군 보정 뒤 (팀 평균 피해가 줄어 보스가 늦게 흐트러짐) +8.4% (씨앗 12개, z +2.9) 라 씨앗을 24개로")
def test_ally_haste_not_worse():
    iid = 10101
    only = {k: v for k, v in sim.ALLY_SUP[iid].items() if k != "신속"}
    deck = {"supply": ["Sinking"]}
    st = M.paired(iid, key="sim_dmg", k=24, trials=200, base_kw=deck, alt_kw=deck, patch=lambda: M.patch_dict(sim.ALLY_SUP, {**sim.ALLY_SUP, iid: only}))
    assert not M.violates(st, "higher", kz=3.0, rel=0.03), M.fmt(iid, st)
