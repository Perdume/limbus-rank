"""V3 변형 관계·단조성 검증 공용 도구 (2026-12-18).

정답이 없는 인격 시뮬에서 '입력을 이렇게 바꾸면 결과는 이쪽으로 가야 한다'는 관계를 같은 씨앗(공통 난수)으로 잰다.
- run(ident, seed, ...) 은 simenv.run_boss 와 같되, 바꾼 인격 사본을 받고 NEVER(한 번도 안 채워진 조건) 집합을 밖에서 준다.
  기준 실행과 바꾼 실행이 같은 NEVER 를 쓰게 해, 바꾼 입력 때문에 '못 읽은 조건' 판정이 갈려 생기는 차이를 막는다.
- paired(...) 는 씨앗 여러 개로 (기준, 바꾼 것) 짝 차이를 내고, 평균·표준오차·노이즈 대비 크기(z)를 돌려준다.
  바꾼 입력 때문에 난수 흐름이 갈리면 같은 씨앗이어도 결과가 표본 오차만큼 흔들리므로, 위반은 '평균 차이가 짝 표준오차의
  k 배와 상대 바닥(rel) 둘 다를 넘을 때'로 본다.
- 패치 도구(적 강화, 시작 정신력, sim_state 가정값)는 컨텍스트 관리자라 끝나면 원래 값으로 돌린다.
"""
import contextlib
import copy
import math
import statistics

import pytest

import simenv

# sim 전역(팀 공급·아군 공급·TEAM_DMG)을 sim.main 과 같게. 전에는 V3 테스트가 env 픽스처를 쓰지 않아, 앞서 돈 다른 테스트가
# setup 을 불렀는지(또는 giftsim.load 만 불렀는지)에 따라 TEAM_DMG 가 측정값([60.6, 39.0])과 기본값(45, 30) 사이를 오가며
# 같은 테스트가 실행 순서에 따라 통과·실패했다 (2026-12-18: test_v3_gift 다음에 돌면 test_v3_strip 의 10103 합 승률 기준이 0.615 -> 0.545).
sim = simenv.setup()
_NEV = {}


@pytest.fixture(autouse=True, scope="module")
def v3_env():
    """V3 테스트 모듈마다 sim 전역을 main 과 같게 다시 맞춘다 (테스트 파일에서 `from _v3_meta import v3_env` 로 켠다)."""
    simenv.setup()
    yield
_BASE = {}   # 기준 실행 캐시 (인격 id, 씨앗, 시행) -> 결과


def ident(iid):
    return simenv.by_id()[iid]


def never_of(iid, trials=200):
    """sim.main 과 같은 NEVER 집합 (씨앗 = 인격 id, 시행 200 의 첫 실행에서 한 번도 안 채워진 조건)."""
    if (iid, trials) not in _NEV and trials == 200:   # 짝 인격으로 합쳐지지 않은 행은 sim.json 에 남은 값 그대로 (main 의 첫 실행 결과)
        o = simenv.committed_sim().get(iid)
        if o and not o.get("sim_pair"):
            _NEV[(iid, trials)] = set(o.get("sim_never") or ())
    if (iid, trials) not in _NEV:
        sim.NEVER.pop(iid, None)
        b = sim.run_identity(ident(iid), simenv.rows().get(iid, {}), "boss", simenv.defs(), seed=iid, trials=trials)
        _NEV[(iid, trials)] = set((b or {}).get("sim_never") or ())
    return _NEV[(iid, trials)]


def run(x, seed=None, trials=200, never=None, row=None, enemy="boss", **kw):
    """바꾼 인격 사본 x 로 보스전 한 번. never 를 안 주면 원래 인격의 NEVER (기준 실행과 같게)."""
    iid = x["id"]
    nev = never_of(iid) if never is None else never
    return sim.run_identity(x, simenv.rows().get(iid, {}) if row is None else row, enemy, simenv.defs(),
                            seed=iid if seed is None else seed, trials=trials, never=nev, **kw)


def seeds_of(iid, k):
    """짝 비교용 씨앗: 첫 번째는 sim.json 과 같은 id, 나머지는 id 에서 떨어진 값."""
    return [iid] + [iid * 7919 + j for j in range(1, k)]


def stat(base, alt):
    """짝 차이 (alt - base) 평균, 표준오차, 기준 평균. 씨앗 하나면 표준오차는 None."""
    d = [a - b for a, b in zip(alt, base)]
    m = sum(d) / len(d)
    se = statistics.stdev(d) / math.sqrt(len(d)) if len(d) > 1 else None
    return {"diff": m, "se": se, "base": sum(base) / len(base), "alt": sum(alt) / len(alt), "n": len(d),
            "rel": m / max(1e-9, abs(sum(base) / len(base)))}


def paired(iid, make=None, patch=None, key="sim_total", k=3, trials=200, base_kw=None, alt_kw=None, base_ident=None, seeds=None):
    """기준과 바꾼 것을 씨앗 k 개(seeds 를 주면 그 씨앗들)로 돌려 짝 비교. make: 인격 사본을 바꾸는 함수, patch: 바꾼 실행 동안 켤
    컨텍스트 관리자 공장. key 는 결과 키 하나 또는 결과 -> 값 함수."""
    x0 = base_ident or ident(iid)
    x1 = make(copy.deepcopy(x0)) if make else x0
    get = key if callable(key) else (lambda o: o[key] if o[key] is not None else 0.0)
    b, a = [], []
    for s in seeds or seeds_of(iid, k):
        if base_ident is None and not base_kw:   # 바꾸지 않은 기준 실행은 (인격, 씨앗, 시행) 마다 한 번만
            ck = (iid, s, trials)
            if ck not in _BASE:
                _BASE[ck] = run(x0, s, trials)
            b.append(get(_BASE[ck]))
        else:
            b.append(get(run(x0, s, trials, **(base_kw or {}))))
        with (patch() if patch else contextlib.nullcontext()):
            a.append(get(run(x1, s, trials, **(alt_kw or {}))))
    return stat(b, a)


def violates(st, worse="lower", kz=3.0, rel=0.01, absf=0.05):
    """단조 관계 위반: 'lower' 면 alt 가 base 보다 낮으면, 'differs' 면 어느 쪽으로든 다르면 위반. 평균 차이가 kz x 짝 표준오차, rel x 기준, absf 를 모두 넘어야."""
    d = {"lower": -st["diff"], "higher": st["diff"], "differs": abs(st["diff"])}[worse]
    if d <= 0:
        return False
    tol = max(rel * abs(st["base"]), absf, kz * (st["se"] or 0.0))
    return d > tol


def confirm(iid, measure, worse="lower", **lim):
    """전체 명단 훑기(씨앗 1개)에서 의심된 것이나 표본 인격 하나를 확인한다. measure(씨앗 목록) 은 짝 비교(stat)를 낸다. 씨앗 6개로 위반이면 새 씨앗 24개로
    한 번 더 보고, 두 번 다 위반일 때만 두 번째 짝 비교를 돌려준다 (아니면 None).
    씨앗 6개의 z 3 은 차이가 없어도 1.5% 로 나오고, 첫 씨앗은 의심을 부른 바로 그 씨앗이라 의심이 수십 개면 한둘은 우연히 걸린다:
    2026-12-23 에 줄을 지우면 합 승률이 오른다고 걸린 10212(+3.2%, z 4.4)·10810(+3.9%, z 7.2)은 씨앗 30개로 -0.2%, +0.6% 였다."""
    seeds = seeds_of(iid, 30)
    for part in (seeds[:6], seeds[6:]):
        st = measure(part)
        if not violates(st, worse, **lim):
            return None
    return st


def fmt(iid, st):
    x = ident(iid)
    z = st["diff"] / st["se"] if st.get("se") else float("nan")
    return (f"{iid} {x['title_kr']} {x['sinner_kr']}: 기준 {st['base']:.3f} -> {st['alt']:.3f} "
            f"(차 {st['diff']:+.3f}, {100 * st['rel']:+.1f}%, 짝 SE {st['se'] if st['se'] is None else round(st['se'], 3)}, z {z:+.1f})")


# ── 인격 바꾸기 (사본을 받아 제자리에서 고치고 돌려준다) ──
def atk_skills(x):
    return [s for s in x["skills"] if s.get("deck_count", 0) > 0 and s["coins"] and s["def_type"] == "ATTACK"]


def plus_base(n=1):
    def f(x):
        for s in atk_skills(x):
            s["base_power"] += n
        return x
    return f


def plus_coin(n=1):
    """더하기 코인은 위력 +n, 빼기 코인은 크기 -n (빼기 코인은 위력을 양수 크기로 들고 있다: 작을수록 좋다)."""
    def f(x):
        for s in atk_skills(x):
            for c in s["coins"]:
                c["power"] = c["power"] + n if c["op"] == "ADD" else max(0, c["power"] - n)
        return x
    return f


def faster(n=3):
    """인격 속도 범위를 n 올림 (speed_min, speed_max)."""
    def f(x):
        x["speed_min"] = (x.get("speed_min") or 3) + n
        x["speed_max"] = (x.get("speed_max") or 6) + n
        return x
    return f


def rename(x):
    x["title_kr"] = x["title_kr"] + " (사본)"
    x["name_kr"] = x.get("name_kr", "") + "_"
    return x


def reverse_skills(x):
    x["skills"] = list(reversed(x["skills"]))
    return x


def reverse_passives(x):
    x["passives"] = list(reversed(x["passives"]))
    return x


def has_sub(x):
    return any(c["op"] != "ADD" for s in atk_skills(x) for c in s["coins"])


# ── 전역 패치 ──
@contextlib.contextmanager
def enemy(dbase=0, dcoin=0, which="boss"):
    E = sim.ENEMIES[which]
    old = dict(E)
    E["base"] += dbase
    E["coin"] += dcoin
    try:
        yield
    finally:
        E.clear()
        E.update(old)


@contextlib.contextmanager
def sim_state(**kv):
    SS = sim._assume()["sim_state"]
    old = {k: SS.get(k) for k in kv}
    SS.update(kv)
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                SS.pop(k, None)
            else:
                SS[k] = v


@contextlib.contextmanager
def start_sp(v):
    """자신(대상이 아닌 Unit)의 시작 정신력을 v 로 (sim.Unit 은 0 으로 시작한다)."""
    U = sim.Unit

    class U2(U):
        def __init__(self, caps, dual=(), is_tg=False):
            super().__init__(caps, dual, is_tg)
            if not is_tg:
                self.sp = v
    sim.Unit = U2
    try:
        yield
    finally:
        sim.Unit = U


@contextlib.contextmanager
def supply_scale(f):
    """팀 키워드 공급 전체를 f 배: 순위 시뮬의 소속 아군 표(ASSOC["sup"])와 키워드 덱 표(TEAM_KW_SUPPLY_BY)."""
    old, sup = dict(sim.TEAM_KW_SUPPLY_BY), sim.ASSOC["sup"]
    sim.TEAM_KW_SUPPLY_BY.update({k: (v[0] * f, v[1] * f) for k, v in old.items()})
    sim.ASSOC["sup"] = {i: {k: (v[0] * f, v[1] * f) for k, v in d.items()} for i, d in sup.items()}
    try:
        yield
    finally:
        sim.TEAM_KW_SUPPLY_BY.clear()
        sim.TEAM_KW_SUPPLY_BY.update(old)
        sim.ASSOC["sup"] = sup


@contextlib.contextmanager
def team_spd(v):
    """팀원 속도 범위 목록(TEAM_SPD)을 v 로."""
    old = list(sim.TEAM_SPD)
    sim.TEAM_SPD[:] = v
    try:
        yield
    finally:
        sim.TEAM_SPD[:] = old


@contextlib.contextmanager
def patch_dict(d, new):
    old = dict(d)
    d.clear()
    d.update(new)
    try:
        yield
    finally:
        d.clear()
        d.update(old)


def status_kws(x):
    """인격의 상태이상 키워드 5종 (영문, sim.KW5 순서 아님: keywords_kr 순서)."""
    return [sim.KW[k] for k in (x.get("keywords_kr") or []) if sim.KW.get(k) in sim.KW5]


def kv_fixed(x, row, defs, trials=200):
    """keyword_value 를 이중 키워드 재귀에도 block 을 넘겨 다시 잰 값 (발견 V3-1 의 기대값). 키워드 공급 덱마다 block 을 넘겨 높은 쪽."""
    names = [k for k in (x.get("keywords_kr") or []) if k in sim.KW]
    kws = status_kws(x)
    nev = never_of(x["id"])
    if len(kws) > 1:
        outs = [o for o in (sim.run_identity(x, row, "boss", defs, seed=x["id"], trials=trials, supply=[k], never=nev, block=names) for k in kws) if o]
        off = max(outs, key=lambda o: o["sim_total"])
    else:
        off = sim.run_identity(x, row, "boss", defs, seed=x["id"], trials=trials, never=nev, block=names)
    return off
