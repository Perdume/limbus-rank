"""V1 결정성·재현성: 시뮬 결과가 (코드, config, sources, 씨앗) 만의 함수인지, 숨은 상태가 새지 않는지 (2026-12-18 검증).

빠른 검증 (기본 pytest): 표본 15명 보스 값 재현, 강한 적 합 승률 재현, _main_one 한 행 전체 재현, 같은 프로세스 안 순서 바꿈·
되풀이, 입력·전역 불변, 전역 random 무관, 씨앗 효과, PYTHONHASHSEED 세 값, 프로세스 수 1·2, 팀 공급 보조 값·스킬 교체 재현.
느린 검증 (LIMBUS_VERIFY_FULL=1): 같은 것을 198명 전체로. sim.pmap 을 써서 SIM_PROCS 만큼 나눠 돈다.
어긋난 인격 표는 outdir (LIMBUS_VERIFY_OUT) 의 v1_*.json 에 남긴다.
"""
import copy
import json
import os
import random

import pytest

import _v1_util as U

TR = 40   # 상태 새는지 보는 검증은 시행 수와 상관없어 40 회로 (빠르게)
LEAK_IDS = (10101, 10715, 11213, 10608, 10404, 10116)   # 메커니즘 스크립트 모듈 캐시(_CACHE·_SK·_ALLY·_USE)가 있는 인격 위주


def _dump(outdir, name, obj):
    with open(os.path.join(outdir, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str)


# ---------- 1. 회귀 기준: data/sim.json 재현 ----------

def test_boss_oracle_sample(env, outdir):
    """표본 15명(짝 인격 10316 포함)의 보스 값 26칸이 data/sim.json 과 비트까지 같다."""
    cs = env.committed_sim()
    bad = {}
    for iid in U.SAMPLE:
        d = U.diff(U.pick(U.boss_row(iid)), U.pick(cs[iid]))
        if d:
            bad[iid] = d
    _dump(outdir, "v1_oracle_sample.json", bad)
    assert not bad, bad


def _boss_one(i):
    return i["id"], U.pick(U.boss_row(i["id"]))


@pytest.mark.slow
def test_boss_oracle_all(env, outdir):
    """198명 전체 보스 값이 data/sim.json 과 같다 (sim.pmap, SIM_PROCS 만큼 병렬)."""
    cs = env.committed_sim()
    rows = env.sim.pmap(_boss_one, [env.by_id()[i] for i in sorted(cs)])
    bad = {iid: U.diff(r, U.pick(cs[iid])) for iid, r in rows if U.diff(r, U.pick(cs[iid]))}
    _dump(outdir, "v1_oracle_all.json", bad)
    assert not bad, f"{len(bad)}명 어긋남: {list(bad)[:10]}"


def test_strong_oracle_sample(env):
    """강한 적 실행(seed = id + 1, 보스 실행이 채운 NEVER 그대로)의 합 승률이 sim_clash_strong 과 같다."""
    cs = env.committed_sim()
    got = {iid: U.strong_row(iid) for iid in (10101, 10316, 10404, 10608)}
    bad = {iid: (v, cs[iid]["sim_clash_strong"]) for iid, v in got.items() if v != cs[iid]["sim_clash_strong"]}
    assert not bad, bad


def _strong_one(i):
    return i["id"], U.strong_row(i["id"])


@pytest.mark.slow
def test_strong_oracle_all(env, outdir):
    cs = env.committed_sim()
    rows = env.sim.pmap(_strong_one, [env.by_id()[i] for i in sorted(cs)])
    bad = {iid: (v, cs[iid]["sim_clash_strong"]) for iid, v in rows if v != cs[iid]["sim_clash_strong"]}
    _dump(outdir, "v1_strong_all.json", bad)
    assert not bad, f"{len(bad)}명 어긋남"


def _main_rows(env, iids):
    """_main_one 을 그대로 돌린 행 (짝 인격은 main 처럼 합친다). rank_holistic 은 첫 score 의 순위라 뺀다."""
    sim = env.sim
    if "texts" not in sim._P:
        texts, tcount = sim.cover_texts(env.ids())
        sim._P.update(texts=texts, tcount=tcount)
    return sim.pmap(_main_one_row, [env.by_id()[i] for i in iids])


def _main_one_row(i):
    import simenv
    sim = simenv.sim
    sim.NEVER.pop(i["id"], None)   # main 처럼 첫 실행은 NEVER 없이
    res = sim._main_one(i)
    if res is None:
        return i["id"], None
    o, nev = res
    drop = U.pair_of().get(i["id"])
    if drop:
        sim.NEVER.pop(drop, None)
        d, _ = sim._main_one(simenv.by_id()[drop])
        for k, v in list(o.items()):
            if k.startswith("sim_") and isinstance(v, (int, float)) and isinstance(d.get(k), (int, float)):
                o[k] = (v + d[k]) / 2
        o["sim_need"] = {k: round((o["sim_need"].get(k, 0) + d["sim_need"].get(k, 0)) / 2, 3) for k in sim.NEED_KW}
        o["sim_reuse_rate"] = {**d.get("sim_reuse_rate", {}), **o.get("sim_reuse_rate", {})}
        o["sim_never"] = sorted(set(o.get("sim_never", [])) | set(d.get("sim_never", [])))
        o["sim_pair"] = d["title"] + " " + d["sinner"]
    o.pop("rank_holistic", None)
    return i["id"], o


def _row_diff(o, c):
    c = {k: v for k, v in c.items() if k != "rank_holistic"}
    return [(k, o.get(k), c.get(k)) for k in sorted(set(o) | set(c)) if o.get(k) != c.get(k)]


def test_main_one_full_row_sample(env):
    """sim.json 한 행 전체(보스·강한 적·조건 해석 기여 sim_cover·키워드 필요 sim_need·키워드 값 sim_kwv) 재현: 가벼운 두 명."""
    cs = env.committed_sim()
    bad = {iid: _row_diff(o, cs[iid]) for iid, o in _main_rows(env, (10101, 10404)) if _row_diff(o, cs[iid])}
    assert not bad, bad


@pytest.mark.slow
def test_main_one_full_row_all(env, outdir):
    """198 행 전체를 _main_one 으로 다시 내서 data/sim.json 과 같은지 (rank_holistic 제외). 1코어 약 8분."""
    cs = env.committed_sim()
    bad = {iid: _row_diff(o, cs[iid]) for iid, o in _main_rows(env, sorted(cs)) if _row_diff(o, cs[iid])}
    _dump(outdir, "v1_main_rows_all.json", bad)
    assert not bad, f"{len(bad)}명 어긋남: {list(bad)[:10]}"


# ---------- 2. 같은 프로세스 안 숨은 상태 ----------

def test_repeat_and_reverse_order_same(env):
    """A, B, …, F 를 한 번 돌리고, 거꾸로 다시, 그리고 A 를 한 번 더: 세 번 모두 같은 값 (모듈 캐시·NEVER·STAGE 가 새지 않음)."""
    first = {i: U.pick(env.run_boss(i, trials=TR)) for i in LEAK_IDS}
    rev = {i: U.pick(env.run_boss(i, trials=TR)) for i in reversed(LEAK_IDS)}
    again = U.pick(env.run_boss(LEAK_IDS[0], trials=TR))
    assert first == rev
    assert again == first[LEAK_IDS[0]]


def test_shuffled_order_matches_committed(env):
    """섞은 순서(씨앗 7)로 표본을 돌려도 data/sim.json 값 그대로 (pool.map 작업자 배정 순서 무관의 근거)."""
    cs = env.committed_sim()
    ids = [10203, 10404, 10608, 10917, 11107, 10316]
    random.Random(7).shuffle(ids)
    bad = {i: U.diff(U.pick(U.boss_row(i)), U.pick(cs[i])) for i in ids}
    assert not any(bad.values()), bad


@pytest.mark.slow
def test_shuffled_order_all(env, outdir):
    """198명 전체를 섞은 순서로 한 프로세스에서 (앞 인격들이 캐시를 채운 상태) 돌려도 data/sim.json 과 같다. 1코어 약 75초."""
    cs = env.committed_sim()
    ids = sorted(cs)
    random.Random(20261218).shuffle(ids)
    bad = {i: U.diff(U.pick(U.boss_row(i)), U.pick(cs[i])) for i in ids}
    bad = {k: v for k, v in bad.items() if v}
    _dump(outdir, "v1_shuffled_all.json", bad)
    assert not bad


def test_inputs_not_mutated(env):
    """run_identity 가 인격·지표 행·정의문·팀 공급 전역을 바꾸지 않는다 (바꾸면 다음 인격·다음 실행이 달라짐)."""
    sim = env.sim
    watch = {"TEAM_KW_SUPPLY_BY": sim.TEAM_KW_SUPPLY_BY, "TEAM_NEG_BY": sim.TEAM_NEG_BY, "ALLY_SUP": sim.ALLY_SUP, "ASSOC": sim.ASSOC,
             "TEAM_DMG": sim.TEAM_DMG, "TEAM_SPD": sim.TEAM_SPD, "TEAM_ATK": sim.TEAM_ATK, "ASSUME": sim._assume(),
             "ENEMIES": sim.ENEMIES, "ID_TITLE": sim.ID_TITLE, "ASSOC_N": sim.ASSOC_N, "REFRESH": sim.REFRESH,
             "VOLATILE": sim.VOLATILE, "SELF_TICK": sim.SELF_TICK}
    before = copy.deepcopy(watch)
    for iid in LEAK_IDS:
        ident, row, defs = env.by_id()[iid], env.rows().get(iid, {}), env.defs()
        snap = copy.deepcopy((ident, row, defs))
        env.run_boss(iid, trials=TR)
        assert (ident, row, defs) == snap, f"{iid}: 입력이 바뀜"
    assert copy.deepcopy(watch) == before


def _fingerprint(mods):
    """모듈 전역 dict·list·set 의 내용 지문 (repr). NEVER 는 따로 본다."""
    out = {}
    for m in mods:
        for k, v in vars(m).items():
            if k.startswith("__") or k == "NEVER" or not isinstance(v, (dict, list, set)):
                continue
            try:
                out[f"{m.__name__}.{k}"] = repr(sorted(v.items(), key=repr) if isinstance(v, dict) else sorted(v, key=repr) if isinstance(v, set) else v)
            except Exception as e:  # noqa: BLE001
                out[f"{m.__name__}.{k}"] = f"<{type(e).__name__}>"
    return out


def test_module_state_stable_after_warmup(env):
    """한 번 돌린 뒤(캐시가 찬 뒤) 같은 인격들을 다시 돌려도 sim·mech 모듈 전역(캐시 포함)이 그대로: 실행마다 쌓이는 전역이 없다."""
    sim = env.sim
    mods = [sim] + list(sim.MX.MECHS.values())
    for i in LEAK_IDS:
        env.run_boss(i, trials=TR)
    fp1, nev1 = _fingerprint(mods), copy.deepcopy(sim.NEVER)
    for i in reversed(LEAK_IDS):
        env.run_boss(i, trials=TR)
    fp2 = _fingerprint(mods)
    assert {k for k in fp1 if fp1[k] != fp2.get(k)} == set()
    assert sim.NEVER == nev1


def test_global_random_untouched(env):
    """시뮬은 random.Random(seed) 만 쓴다: 전역 random 씨앗을 바꿔도 결과가 같고, 전역 random 상태를 소비하지 않는다."""
    out = []
    for s in (1, 999):
        random.seed(s)
        st = random.getstate()
        out.append([U.pick(env.run_boss(i, trials=TR)) for i in LEAK_IDS[:3]])
        assert random.getstate() == st, "run_identity 가 전역 random 을 썼다"
    assert out[0] == out[1]


def test_seed_actually_matters(env):
    """씨앗이 실제로 쓰인다 (아니면 위 결정성 검증이 헛돈다): 씨앗을 바꾸면 표본 대부분의 sim_total 이 달라진다."""
    a = [env.run_boss(i, trials=TR)["sim_total"] for i in LEAK_IDS]
    b = [env.run_boss(i, trials=TR, seed=i + 7777)["sim_total"] for i in LEAK_IDS]
    env.run_boss(LEAK_IDS[0], trials=TR)   # NEVER 를 기본 씨앗 상태로 되돌림
    assert sum(x != y for x, y in zip(a, b)) >= len(LEAK_IDS) - 1


# ---------- 3. 프로세스 밖 조건: PYTHONHASHSEED·프로세스 수 ----------

HS_IDS = (10101, 10715, 11213, 10608)


def test_hashseed_independent(env):
    """PYTHONHASHSEED 0 / 12345 인 새 프로세스 둘과 이 프로세스(무작위 해시 씨앗)가 같은 값 (문자열 집합 순회 순서가 난수 흐름·합 순서를 바꾸지 않음)."""
    here = {str(i): U.pick(env.run_boss(i, trials=TR)) for i in HS_IDS}
    outs = [U.child(HS_IDS, trials=TR, hashseed=h) for h in (0, 12345)]
    for o in outs:
        assert json.loads(json.dumps(here)) == o


@pytest.mark.slow
def test_hashseed_independent_all(env, outdir):
    """198명 200회를 PYTHONHASHSEED 두 값(0, 4242)으로: 두 프로세스 결과와 data/sim.json 이 모두 같다. 1코어 프로세스당 약 75초."""
    cs = env.committed_sim()
    ids = sorted(cs)
    a = U.child(ids, trials=200, hashseed=0, procs=os.environ.get("SIM_PROCS", "1"), mode="pmap", timeout=3000)
    b = U.child(ids, trials=200, hashseed=4242, procs=os.environ.get("SIM_PROCS", "1"), mode="pmap", timeout=3000)
    bad = [i for i in ids if a[str(i)] != b[str(i)]]
    _dump(outdir, "v1_hashseed_all.json", bad)
    assert not bad
    pairs = U.pair_of()
    assert not [i for i in ids if i not in pairs and U.diff(a[str(i)], U.pick(cs[i]))]


def test_process_count_independent(env):
    """sim.pmap: SIM_PROCS=1 (한 줄) 과 2 (fork 풀, chunksize 1 이라 작업자 배정이 실행마다 다름) 결과가 같다."""
    ids = (10101, 10715, 11213, 10608, 10404, 10116)
    one = U.child(ids, trials=TR, mode="pmap", procs=1)
    two = U.child(ids, trials=TR, mode="pmap", procs=2)
    assert one == two


# ---------- 4. main 이 미리 재는 보조 값 ----------

def test_aux_team_values_reproduce(env):
    """팀원 부정 효과 분포(sim_team_neg.json)·팀원 자기 버프 공급(sim_ally_supply.json)을 다시 재면 커밋된 값과 같다."""
    sim, ids = env.sim, env.ids()
    mates = sim._assume().get("team_kw_mates", 4)
    assert json.loads(json.dumps(sim.measure_neg_team(ids, mates))) == env.load("sim_team_neg.json")
    assert json.loads(json.dumps({str(k): v for k, v in sim.measure_ally_supply(ids, mates).items()})) == env.load("sim_ally_supply.json")


@pytest.mark.slow
def test_aux_team_supply_and_team_dmg(env):
    """팀 키워드 공급(sim_team_supply.json, 60회 x 198명), 거기서 나온 소속 아군 보정(sim_assoc.json), 보스 흐트러짐 모형의
    팀 평균(TEAM_DMG, 40회 x 198명)을 캐시 없이 다시 잰다."""
    sim, ids = env.sim, env.ids()
    saved = dict(sim.TEAM_KW_SUPPLY_BY), list(sim.TEAM_DMG), dict(sim.TEAM_NEG_BY), dict(sim.ALLY_SUP), dict(sim.NEVER)
    try:
        # sim.main 이 measure_team_supply 를 부를 때는 팀 부정 효과·아군 버프·TEAM_DMG·NEVER 가 모두 비어 있다 (2026-12-21).
        # 같은 세션의 simenv.setup 이 채워 둔 채로 재면 Laceration 9.34→9.49 꼴로 어긋난다 (12/21 느린 검증 실패의 원인, 테스트 쪽).
        sim.TEAM_KW_SUPPLY_BY.clear()
        sim.TEAM_NEG_BY.clear()
        sim.ALLY_SUP.clear()
        sim.TEAM_DMG[:] = []
        sim.NEVER.clear()
        sup = sim.measure_team_supply(ids, env.rows(), env.defs(), sim._assume().get("team_kw_mates", 4))
        assert {k: list(v) for k, v in sup.items()} == env.load("sim_team_supply.json")
        assert json.loads(json.dumps(sim.measure_assoc(ids, sim._assume().get("team_kw_mates", 4)))) == env.load("sim_assoc.json")
        sim.TEAM_KW_SUPPLY_BY.update({k: tuple(v) for k, v in env.load("sim_team_supply.json").items()})
        sim.TEAM_NEG_BY.update(saved[2])
        sim.ALLY_SUP.update(saved[3])
        sim._P.update(defs=env.defs(), rows=env.rows())
        pre = [x for x in sim.pmap(sim._pre_one, ids) if x]
        td = [round(sum(x[0] for x in pre) / len(pre), 2), round(sum(x[1] for x in pre) / len(pre), 2)]
        assert td == saved[1]
    finally:
        sim.TEAM_KW_SUPPLY_BY.clear()
        sim.TEAM_KW_SUPPLY_BY.update(saved[0])
        sim.TEAM_DMG[:] = saved[1]
        sim.TEAM_NEG_BY.clear()
        sim.TEAM_NEG_BY.update(saved[2])
        sim.ALLY_SUP.clear()
        sim.ALLY_SUP.update(saved[3])
        sim.NEVER.clear()
        sim.NEVER.update(saved[4])


def _swap_rec(i):
    import simenv
    sim = simenv.sim
    simenv.run_boss(i["id"])   # NEVER 를 main 과 같게
    return sim._swap_one(i)


def _swap_check(env, iids):
    sim, cs, md = env.sim, env.committed_sim(), env.load("md_swap.json")
    pairs = U.pair_of()
    members = set(pairs) | set(pairs.values())
    base = {i: (env.run_boss(i)["sim_total"] if i in members else cs[i]["sim_total"]) for i in iids}
    sim._P["md_base"] = base
    out = {}
    for x in sim.pmap(_swap_rec, [env.by_id()[i] for i in iids]):
        if x and x[1] != md.get(str(x[0])):
            out[x[0]] = (x[1], md.get(str(x[0])))
    return out


def test_md_swap_sample(env):
    """거울 던전 스킬 교체(data/md_swap.json) 고르기 재현: 두 명."""
    assert _swap_check(env, [10101, 10404]) == {}


@pytest.mark.slow
def test_md_swap_all(env, outdir):
    """198명(+짝 인격 둘째) 전부. 짝 인격은 합치기 전 자기 보스 값을 기준으로. 1코어 약 4분."""
    md = env.load("md_swap.json")
    bad = _swap_check(env, sorted(int(k) for k in md))
    _dump(outdir, "v1_md_swap_all.json", bad)
    assert not bad, list(bad)[:10]


# ---------- 5. 저장 형식 ----------

def _floats(x):
    if isinstance(x, float):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _floats(v)
    elif isinstance(x, list):
        for v in x:
            yield from _floats(v)


def test_sim_json_rounded_non_pair(env):
    """짝 인격이 아닌 197 행의 실수는 소수 셋째 자리 이하로 반올림되어 저장된다 (플랫폼 사이 표기 차이 여지 없음)."""
    bad = {o["id"]: [v for v in _floats(o) if v != round(v, 3)][:3] for o in env.load("sim.json") if "sim_pair" not in o}
    assert not {k: v for k, v in bad.items() if v}


@pytest.mark.xfail(strict=True, reason="발견: 짝 인격 합친 행(10316 쐐기 사무소 해결사 돈키호테)은 평균을 반올림하지 않아 "
                                       "sim_boss_stg 2.0949999999999998 같은 값이 저장됨 (sim.main 짝 합치기 keep[k] = (v + drop[k]) / 2)")
def test_sim_json_rounded_pair_row(env):
    bad = [v for o in env.load("sim.json") if "sim_pair" in o for v in _floats(o) if v != round(v, 3)]
    assert not bad, bad[:5]
