"""V4 실행 중 불변식 ②: 계측이 찾은 발견 (xfail strict: 고치면 xpass 로 알림). 버그는 보고만 하고 고치지 않는다.

발견 1. 사망 뒤 체력 회복 (dead_revived, dead_end_positive)
  시뮬은 사망해도 피해 계산을 이어 간다 (README "사망해도 피해 계산은 이어 간다(생존은 따로 센다)"). 그런데 회복(sim.vital)과
  메커니즘 스크립트의 직접 회복·체력 1 바닥(max(1, …))이 사망한 유닛의 체력도 올려, 죽은 시행이 체력 양수로 끝나
  생존(sim_surv = 전투 끝 체력 / 최대)에 양수로 들어간다. 사망 수(sim_dead)는 그대로라 둘이 어긋난다.
  - sim.py vital: x = min(x * heal_mult, 최대 - hp) 로 사망 여부를 보지 않음
  - m11011 _hurt, m11006 turn_end: 자기 체력 소모를 max(1.0, hp - n) 로 써서 체력이 음수(사망)면 1 로 올림
  - m11018 turn_end, m10717 _auto_hit, m10605 _heal: 직접 회복 (아래 발견 2)
발견 2. 공통 회복 밖 체력 증가 (hp_raise_direct)
  메커니즘 스크립트가 me.hp 를 직접 올려 sim.vital 을 거치지 않는다: 회복 장부(sim_heal)에 안 들어가고, 받는 회복 배율(heal_mult,
  기프트 시 협회 결의 "받는 회복량 75% 감소")과 체력 상한 배율(hp_cap)을 안 따르며, 사망 여부도 안 본다.
"""
import pytest

import _v4_inv as V
import simenv

sim = simenv.sim
REVIVE = (10310, 11011, 11006)          # vital·체력 1 바닥으로 사망 뒤 체력이 오른 예 (보스 40회)
DIRECT = (11018, 10717, 10605)          # 스크립트 직접 회복


def _kinds(ids, trials=40):
    with pytest.MonkeyPatch.context() as mp:
        col = V.install(mp)
        for iid in ids:
            simenv.run_boss(iid, trials=trials)
            sim.NEVER.pop(iid, None)
        return {r["kind"]: r for r in col.table()}


@pytest.mark.xfail(strict=True, reason="발견: 사망한 유닛도 회복·체력 1 바닥으로 체력이 오름 (sim.vital, m11011 _hurt, m11006 turn_end) "
                                       "-> 사망한 시행이 체력 양수로 끝나 sim_surv 에 생존으로 들어감")
def test_no_revive_after_death(env):
    k = _kinds(REVIVE + DIRECT)
    assert "dead_revived" not in k and "dead_end_positive" not in k, {x: k[x]["ex"][:1] for x in ("dead_revived", "dead_end_positive") if x in k}


@pytest.mark.xfail(strict=True, reason="발견: 메커니즘 스크립트 m11018·m10717·m10605 가 me.hp 를 직접 올림 "
                                       "(sim.vital 을 안 거쳐 sim_heal·heal_mult·hp_cap·사망 여부를 안 봄)")
def test_heal_goes_through_vital(env):
    k = _kinds(DIRECT)
    assert "hp_raise_direct" not in k, k["hp_raise_direct"]["ex"][:1]


def test_findings_are_only_these(env):
    """발견 인격들을 돌려도 알려진 발견·정보 밖의 위반은 없다."""
    with pytest.MonkeyPatch.context() as mp:
        col = V.install(mp)
        for iid in REVIVE + DIRECT:
            simenv.run_boss(iid, trials=40)
            sim.NEVER.pop(iid, None)
        assert V.unexpected(col) == []


def _gift_solo_kinds(iid, trials=60):
    import _v3_gift
    gs = _v3_gift.gs()
    simenv.setup()
    T, ta, sup = gs.solo_ctx(iid)
    b = gs.all_in(gs.families(None, T), [iid], T, ta, [])
    with pytest.MonkeyPatch.context() as mp:
        col = V.install(mp)
        for n in (1, 4, 7):
            gs.job((iid, b, T, n, ta, sup, {"fixer_last": False}, trials))
        return col.table()


@pytest.mark.xfail(strict=True, reason="발견: giftreg.angel_cut (캐스크 스피리츠 9180 · 엔젤스 컷 9178) 이 [호흡] 횟수를 상한(99) 없이 +1 -> 턴 끝에 100 "
                                       "(바로 뒤 턴 종료 감소로 99. 게임대로면 99 에서 +1 은 버려지고 98)")
def test_breath_count_cap_angels_cut(env):
    bad = [r for r in _gift_solo_kinds(10103) if r["kind"] == "over_cap"]
    assert not bad, bad[0]["ex"][:1]


@pytest.mark.xfail(strict=True, reason="발견(퍼징, 실제 문장엔 없음): 'N당' 의 N 이 0 인 줄이면 conds.value 가 0 으로 나눠 ZeroDivisionError "
                                       "(conds.py value: int(v // spec['per'][3]))")
def test_zero_per_step_no_crash(env):
    sim.run_identity(V.fuzz_ident(1038), {}, "boss", simenv.defs(), seed=1038, trials=10)
