"""V4 실행 중 불변식 ①: 계측 장치 자체 검사 (빠름).

- 계측을 걸어도 시뮬 결과가 하나도 안 바뀐다 (난수 흐름·장부 그대로): 그래야 계측 실행에서 찾은 것이 진짜 실행의 일이다.
- 일부러 깨뜨린 상태(메커니즘 훅으로 심음)를 검사기가 종류별로 잡는다: 정신력 범위, 체력 최대 초과, NaN, 음수 장부,
  위력·횟수 상한, 기본 키워드 반쪽(위력만·횟수만), 누적 합계 감소, 보스 흐트러짐 장부, 상태 조건 값.
- 코인 적중 검사(SState)가 코인 번호·첫 적중 두 번·재사용 상한·코인 피해 음수를 잡는다.
- 결과 dict 검사(check_result)가 범위·합계 관계를 잡는다.
"""
import math
import sys

import pytest

import _v2_oracle as O
import _v4_inv as V
import simenv

sim = simenv.sim
SAMPLE = (10101, 10207, 10310, 10605, 10717, 11018,   # 메커니즘 스크립트가 체력을 만지는 인격 포함
          10110, 10209, 10411, 10909)   # 2026-12-23 스크립트가 고유 효과를 맡은 인격 ([나비], [저택의 메아리], [주살【신속】], [시간 유예])


@pytest.fixture
def inst(env):
    with pytest.MonkeyPatch.context() as mp:
        yield V.install(mp)


def test_transparent_results(env):
    """계측 전후 run_identity 결과가 같다 (보스·강한 적, 기프트 없음)."""
    by = env.by_id()
    plain = {}
    for iid in SAMPLE:
        plain[iid] = (env.run_boss(iid, trials=30), sim.run_identity(by[iid], env.rows().get(iid, {}), "strong", env.defs(), seed=iid + 1, trials=30))
        sim.NEVER.pop(iid, None)
    with pytest.MonkeyPatch.context() as mp:
        V.install(mp)
        for iid in SAMPLE:
            got = (env.run_boss(iid, trials=30), sim.run_identity(by[iid], env.rows().get(iid, {}), "strong", env.defs(), seed=iid + 1, trials=30))
            sim.NEVER.pop(iid, None)
            assert got == plain[iid], iid


def test_transparent_main_path(env):
    """sim._main_one (보스·강한 적·효과별 몫·키워드 의존도·키워드 값) 도 계측 전후 같다."""
    texts, tcount = sim.cover_texts(env.ids())
    sim._P.update(texts=texts, tcount=tcount)
    i = env.by_id()[10207]
    a = sim._main_one(i)
    sim.NEVER.pop(10207, None)
    with pytest.MonkeyPatch.context() as mp:
        V.install(mp)
        b = sim._main_one(i)
        sim.NEVER.pop(10207, None)
    assert a == b


def _plant(hooks, trials=2, thr=()):
    col = V.COL
    i = O.ident([O.skill(5, [3, 3]), O.skill(6, [4, 4], tier=2)], hp=300, thr=thr)
    with O.ctl(hooks=hooks):
        O.run(i, trials)
    return {r["kind"] for r in col.table()}


@pytest.mark.parametrize("name,hook,kind", [
    ("정신력 60", lambda cx: setattr(cx.me, "sp", 60), "sp_range"),
    ("정신력 NaN", lambda cx: setattr(cx.me, "sp", float("nan")), "sp_nan"),
    ("체력 최대 x2", lambda cx: setattr(cx.me, "hp", cx.hpmax * 2), "hp_over_max"),
    ("출혈 위력만", lambda cx: cx.tg.st.__setitem__("Laceration", [5, 0]), "kw_half_zero"),
    ("파열 위력 120", lambda cx: cx.tg.st.__setitem__("Burst", [120, 3]), "over_cap"),
    ("고유 자원 음수", lambda cx: cx.me.st.__setitem__("가짜 자원", [-2, 1]), "negative"),
    ("NaN 장부", lambda cx: cx.me.st.__setitem__("가짜 자원", [float("nan"), 1]), "nan_inf"),
    ("add 인자 NaN", lambda cx: cx.me.add("가짜 자원", float("nan")), "add_arg_nan"),
    ("키워드 소수 부여", lambda cx: cx.tg.add("Combustion", 1.5, 1), "add_arg_nonint"),
    ("체력% 범위", lambda cx: cx.tg.state.update({"체력%": 140}), "state_range"),
    ("공명 0", lambda cx: cx.me.state.update({"공명": 0}), "state_range"),
    ("상태 값 NaN", lambda cx: cx.me.state.update({"속도": float("nan")}), "state_nan"),
])
def test_detects_planted_state(inst, name, hook, kind):
    assert kind in _plant({"turn_end": hook}), name


def test_detects_negative_damage(inst):
    """메커니즘 훅이 음수 피해를 돌려주면 누적 직접 피해가 줄어든다 -> acc_decrease."""
    assert "acc_decrease" in _plant({"turn_end": lambda cx: -50.0})


def test_detects_boss_state(inst):
    def bad(cx):
        B = sys._getframe(2).f_locals["B"]   # hook -> run_identity 의 보스 장부
        B["tb"] = -5.0   # 진동 폭발 문턱 몫 음수 (턴 시작에 0 으로 돌아가 시뮬은 안 죽는다)
    assert "boss_state" in _plant({"turn_end": bad})


def test_detects_dead_flag_reset_and_threshold_back(inst):
    def kill(cx):
        cx.me.dead = True

    def revive(cx):
        cx.me.dead = False
        cx.me.thr = [99.0]
    kinds = _plant({"turn_start": kill, "turn_end": revive}, thr=(50,))
    assert {"dead_flag_reset", "stagger_state"} <= kinds


def _sstate(ru):
    """run_identity 프레임 대신: 지역 변수 'ru'(재사용 규칙) 가 있는 끝난 프레임."""
    def frame_with_ru(ru):
        return sys._getframe()
    st = V.SState()
    st.fr0, st.ctx, st.cur, st.turns = frame_with_ru(ru), (0, "test"), None, {}
    return st


def test_coin_checks(inst):
    s = {"id": 1, "coins": [{}, {}]}
    st = _sstate([{"coin": 1, "n": 2}])
    for i, re_ in [(0, False), (1, False), (1, True), (1, True)]:
        _strike(st, s, i, re_)
    assert not V.COL.table()
    _strike(st, s, 1, True)            # 재사용 3번째 > 상한 2
    _strike(st, s, 0, False)           # 코인 0 첫 적중 두 번
    _strike(st, s, 5, False)           # 코인 번호 밖
    _strike(st, s, 1, False, dmg=-3)   # 코인 피해 음수
    _strike(st, s, 1, True, power=math.inf)
    kinds = {r["kind"] for r in V.COL.table()}
    assert {"reuse_over", "coin_twice", "coin_index", "coin_dmg", "coin_power"} <= kinds


def _strike(st, s, i, re_, power=10.0, dmg=5.0):
    """이름이 strike 이고 지역 변수 s·i·re_ 가 있는 프레임에서 SState 에 넣는다 (sim.run_identity 의 strike 와 같은 모양)."""
    ns = {"st": st, "power": power, "dmg": dmg}
    src = ("def strike(s, i, re_):\n"
           "    st['스킬 위력'] = power\n"
           "    st['_hit'] = dmg\n")
    exec(src, ns)  # noqa: S102
    ns["strike"](s, i, re_)


def test_check_result_catches(env):
    o = env.run_boss(10101, trials=10)
    assert V.check_result(o, 8, env.by_id()[10101]) == []
    bad = dict(o, sim_total=o["sim_total"] + 1.0)
    assert any(k == "sum" for k, _ in V.check_result(bad, 8))
    bad = dict(o, sim_sp=50.0)
    assert any(k == "range" for k, _ in V.check_result(bad, 8))
    bad = dict(o, sim_curve=o["sim_curve"][:-1])
    assert any(k == "curve" for k, _ in V.check_result(bad, 8))
    bad = dict(o, sim_dmg=float("nan"))
    assert any(k == "nan_or_missing" for k, _ in V.check_result(bad, 8))


def test_sample_clean(inst, env):
    """한 인격씩 수감자 12명 (첫 인격) + 메커니즘 인격: 보스·강한 적 20회에 알려진 발견 밖 위반이 없다."""
    by = env.by_id()
    pick = sorted({min(i["id"] for i in env.ids() if i["sinner_id"] == s) for s in {i["sinner_id"] for i in env.ids()}} | set(SAMPLE))
    for iid in pick:
        env.run_boss(iid, trials=20)
        sim.run_identity(by[iid], env.rows().get(iid, {}), "strong", env.defs(), seed=iid + 1, trials=20)
        sim.NEVER.pop(iid, None)
    assert V.COL.n["strike"] > 1000 and V.COL.n["sweep"] > 1000   # 계측이 실제로 돌았다
    assert V.unexpected(V.COL) == []


def test_fuzz_small(inst, env):
    """퍼징 40개 (무작위 설명문 줄 조합, 극단값 수): 예외 없이 돌고 위반이 없다. 전체(3000개)는 test_v4_roster."""
    for k in range(40):
        V.COL.stack.append((f"fuzz:{k}", "boss"))
        try:
            sim.run_identity(V.fuzz_ident(k), {}, "boss", env.defs(), seed=k, trials=5)
        finally:
            V.COL.stack.pop()
    assert V.unexpected(V.COL) == []
