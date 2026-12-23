"""V1 결정성·재현성 (파이프라인 단계): 커밋된 data/ 가 (코드, config, sources) 로 다시 나오는지, 파일 읽는 순서·해시 씨앗·
앞 실행의 data/ 에 기대지 않는지 (2026-12-18 검증).

모든 단계 실행은 저장소 사본에서 한다 (_v1_stage: .git·sources 뺀 복사 + sources 링크). 공유 data/ 는 읽기만.
빠른 검증: build.py·gifts.py 재현, 같은 단계의 PYTHONHASHSEED 무관, 기프트 테마 파일 순서, 커밋된 덱 편성 파일과 지표의 일치.
느린 검증: score.py (--feedback 재현, 첫 score 의 해시 씨앗 무관, 앞 실행 gift_sim.json 의존).
"""
import json
import os
import shutil
import types

import pytest

import _v1_stage as V

ROOT = V.ROOT


@pytest.fixture(scope="module")
def copy_dir(tmp_path_factory):
    d = str(tmp_path_factory.mktemp("v1repo") / "repo")
    V.make_copy(d)
    return d


def _load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _subset(a, b):
    """a 의 모든 칸이 b 에 같은 값으로 있다 (score.py 가 나중에 칸을 더하므로 build 출력 ⊆ 커밋된 값)."""
    if isinstance(a, dict):
        return isinstance(b, dict) and all(k in b and _subset(v, b[k]) for k, v in a.items())
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(_subset(x, y) for x, y in zip(a, b))
    return a == b


# ---------- build.py · gifts.py ----------

def test_build_reproduces_committed(copy_dir):
    """build.py 를 다시 돌리면: identities.json·egos.json 은 커밋된 값의 부분(score.py 가 metrics·cost_use 등을 더함),
    나머지 build 출력(csv·keywords.json·build_warnings.json)은 바이트까지 같다."""
    V.reset(copy_dir)
    V.run_stage("build.py", dst=copy_dir, hashseed=1)
    ch = V.changed(copy_dir)
    assert set(ch) <= {"data/identities.json", "data/egos.json"}, ch
    for f in ("identities.json", "egos.json"):
        assert _subset(_load(os.path.join(copy_dir, "data", f)), _load(os.path.join(ROOT, "data", f))), f


def test_build_hashseed_bytes(copy_dir):
    """build.py 출력은 PYTHONHASHSEED 1 과 777 에서 바이트까지 같다."""
    outs = []
    for hs in (1, 777):
        V.reset(copy_dir)
        V.run_stage("build.py", dst=copy_dir, hashseed=hs)
        outs.append({f: open(os.path.join(copy_dir, "data", f), "rb").read() for f in ("identities.json", "egos.json", "keywords.json", "identities.csv")})
    assert outs[0] == outs[1]


def test_gifts_reproduces_committed(copy_dir):
    """gifts.py 를 다시 돌리면 data/gifts.json·gifts.csv·viewer/gifts.json 이 바이트까지 같다."""
    for hs in (4242,):
        V.reset(copy_dir)
        V.run_stage("gifts.py", dst=copy_dir, hashseed=hs)
        assert V.changed(copy_dir) == [], hs


def _gift_root(tmp):
    """gifts.main 을 한 프로세스에서 돌릴 작은 ROOT: config·sources·manual 링크, data/identities.json 사본, viewer/ 빈 폴더."""
    os.makedirs(os.path.join(tmp, "data"), exist_ok=True)
    os.makedirs(os.path.join(tmp, "viewer"), exist_ok=True)
    for sub in ("sources", "manual"):
        if not os.path.lexists(os.path.join(tmp, sub)):
            os.symlink(os.path.join(ROOT, sub), os.path.join(tmp, sub))
    shutil.copy(os.path.join(ROOT, "config.json"), tmp)
    shutil.copy(os.path.join(ROOT, "data", "identities.json"), os.path.join(tmp, "data"))
    return tmp


def _gifts_with_order(tmp, order):
    import glob as G
    import gifts
    old = gifts.ROOT, gifts.D, gifts.glob
    try:
        gifts.ROOT, gifts.D = tmp, os.path.join(tmp, "data")
        gifts.glob = types.SimpleNamespace(glob=lambda p: sorted(G.glob(p), reverse=(order == "rev")))
        gifts.main()
    finally:
        gifts.ROOT, gifts.D, gifts.glob = old
    return _load(os.path.join(tmp, "data", "gifts.json"))


def test_gifts_sorted_order_matches_committed(tmp_path):
    """정렬된 파일 순서(Windows NTFS 순서와 같음)로 읽으면 커밋된 gifts.json 과 같다."""
    assert _gifts_with_order(_gift_root(str(tmp_path)), "sorted") == _load(os.path.join(ROOT, "data", "gifts.json"))


GIFTS_SORTED = 'sorted(glob.glob(os.path.join(st, "mirrordungeon-theme-floor"' in open(os.path.join(ROOT, "pipeline", "gifts.py"), encoding="utf-8").read()


@pytest.mark.xfail(not GIFTS_SORTED, strict=True, reason="발견 (main, PR #64 가 고침): gifts.py:65 테마팩 층 파일을 glob 그대로(정렬 없이) 읽어 기프트의 themes 순서가 "
                                       "파일 시스템 나열 순서에 따라 바뀜 (9205 전혈 플라스크·9209·9211·9267 등 5개)")
def test_gifts_reverse_file_order_same(tmp_path):
    """테마팩 층 파일을 거꾸로 나열해도 gifts.json 이 같아야 한다 (파일 시스템마다 glob 순서가 다름: ext4 는 해시 순, 여기서도 t1,t2,t4,t3,...)."""
    assert _gifts_with_order(_gift_root(str(tmp_path)), "rev") == _load(os.path.join(ROOT, "data", "gifts.json"))


def test_craft_enemy_pool_file_order():
    """도상구축 적 풀(craft_sim.enemy_pool)은 enemy·part 파일을 정렬 없이 읽고 같은 id 는 먼저 읽은 것을 쓴다
    (enemy 10개·part 5개 id 가 파일마다 내용이 다름). 지금 쓰는 적 세트에는 그 id 가 없어 순서를 뒤집어도 결과가 같다."""
    import glob as G
    import sys
    sys.path.insert(0, os.path.join(ROOT, "pipeline"))
    import build
    import craft
    import craft_sim as CS
    cfg = _load(os.path.join(ROOT, "config.json"))
    src = cfg["sources"]
    st = os.path.join(ROOT, src["static"]["dir"], src["static"]["static_path"])
    one = lambda d: build.load_json(os.path.join(st, d, d + ".json"))["list"]
    run_cfg = {**craft.DEFAULT_RUN, **cfg.get("craft", {}).get("run", {})}
    out = []
    orig = CS.glob
    try:
        for rev in (False, True):
            CS.glob = types.SimpleNamespace(glob=lambda p, rev=rev: sorted(G.glob(p), reverse=rev))
            out.append(CS.enemy_pool(st, one("schema-craft-catalog")[0], one("schema-craft-enemy-set"), one("schema-craft-dials")[0],
                                     one("schema-craft")[0], run_cfg))
    finally:
        CS.glob = orig
    assert out[0] == out[1]


def test_load_defs_and_mech_order_independent(env, monkeypatch):
    """sim.load_defs(버프 정의 파일)·mech.load(메커니즘 스크립트)는 나열 순서를 뒤집어도 같은 값 (정렬해서 읽음)."""
    import glob as G
    sim = env.sim
    base = sim.load_defs()
    base_mx = sorted(sim.MX.load())
    real_ls, real_glob = os.listdir, G.glob
    monkeypatch.setattr(os, "listdir", lambda p=".": list(reversed(sorted(real_ls(p)))))
    monkeypatch.setattr(sim.glob, "glob", lambda p, **k: list(reversed(sorted(real_glob(p, **k)))))
    try:
        assert sim.load_defs() == base
        assert sorted(sim.MX.load()) == base_mx
    finally:
        monkeypatch.undo()
        sim.load_defs()   # 전역(ID2NAME·VOLATILE·SELF_TICK…)을 원래 순서로 다시


# ---------- score.py: 앞 실행 data/ 의존 ----------

FEEDBACK_TOL = 0.02   # 편성 파일은 마지막 score --feedback(결속·소속 가중 다시 계산) 바로 앞에서 쓰여 덱 점수가 조금 다르다 (12/22·12/23 데이터에서 최대 0.010)


def _stale_decks(dp, vm):
    """편성 파일의 거울 던전 점수·기프트 시뮬 칸이 최종 덱 표와 다른 덱 {덱: (편성 파일 점수, 최종 점수)}."""
    return {k: (d.get("mirror_score"), vm[k].get("mirror_score")) for k, d in dp.items()
            if k in vm and (abs(d["mirror_score"] - vm[k]["mirror_score"]) > FEEDBACK_TOL or (d.get("gift_sim") is None) != (vm[k].get("gift_sim") is None))}


def test_stale_deck_check_tells_old_gift_results_from_feedback_wobble():
    """앞 실행의 기프트 결과로 만든 편성 파일(12/18 발견: 시지프 2.2 vs 4.8, gift_sim 없음)은 걸리고, 0.002 차이로 붙은 두 덱의 자리 바뀜은 안 걸린다."""
    final = {"시지프": {"mirror_score": 4.846, "gift_sim": {}}, "화상 + 출혈": {"mirror_score": 3.266, "gift_sim": {}}, "출혈 + 호흡": {"mirror_score": 3.278, "gift_sim": {}}}
    near = {"시지프": {"mirror_score": 4.845, "gift_sim": {}}, "화상 + 출혈": {"mirror_score": 3.27, "gift_sim": {}}, "출혈 + 호흡": {"mirror_score": 3.268, "gift_sim": {}}}
    assert _stale_decks(near, final) == {}
    assert _stale_decks({**near, "시지프": {"mirror_score": 2.2, "gift_sim": {}}}, final) == {"시지프": (2.2, 4.846)}
    assert _stale_decks({**near, "시지프": {"mirror_score": 4.845, "gift_sim": None}}, final) == {"시지프": (4.845, 4.846)}


def test_deck_picks_consistent_with_final_decks():
    """커밋된 덱 편성 파일(deck_picks.json)의 거울 던전 점수·기프트 시뮬 칸이 최종 덱 표(viewer/metrics.json decks)와 같다 (마지막 피드백이 흔드는 만큼은 빼고).
    12/18 발견(앞 실행의 gift_sim.json 으로 계산돼 38개 덱 모두 gift_sim=None, 시지프 15위 vs 2위)은 12/22 run.py 덱 편성 수렴
    확인으로 풀림: 두 번째 score 가 읽은 gift_sim 이 이번 giftsim 결과와 같은 고정점에서만 실행이 끝난다.
    12/23 까지는 순위가 똑같은지 봤는데, 점수가 0.002 붙은 두 덱은 피드백만으로 자리가 바뀌어 점수로 바꿨다."""
    dp = {d["key"]: d for d in _load(os.path.join(ROOT, "data", "deck_picks.json"))}
    vm = {d["key"]: d for d in _load(os.path.join(ROOT, "viewer", "metrics.json"))["decks"]}
    bad = _stale_decks(dp, vm)
    assert not bad, f"{len(bad)}/{len(dp)} 덱: {list(bad.items())[:5]}"


@pytest.mark.slow
def test_score_feedback_reproduces(copy_dir):
    """마지막 score.py --feedback 을 커밋된 입력으로 다시 돌리면 data/ 전체가 바이트까지 같다 (viewer/metrics.json 은
    뒤 단계 audit·craft·guide·pending 이 고치므로 뺀다). 1코어 약 25초."""
    V.reset(copy_dir)
    V.run_stage("score.py", "--feedback", dst=copy_dir, hashseed=5)
    assert V.changed(copy_dir, subs=("data",)) == []


@pytest.fixture(scope="module")
def score_pass_runs(copy_dir, tmp_path_factory):
    """run.py 의 첫·두 번째 score.py (--feedback 없음) 를 커밋된 data/ 로 PYTHONHASHSEED 1, 2 두 번. 1코어 약 3분."""
    out = {}
    for hs in (1, 2):
        V.reset(copy_dir)
        V.run_stage("score.py", dst=copy_dir, hashseed=hs)
        d = str(tmp_path_factory.mktemp(f"score_hs{hs}"))
        for sub in ("data", "viewer"):
            shutil.copytree(os.path.join(copy_dir, sub), os.path.join(d, sub))
        out[hs] = d
    return out


def _files(d):
    for dp, _, fs in os.walk(d):
        for f in fs:
            yield os.path.relpath(os.path.join(dp, f), d)


@pytest.mark.slow
def test_score_pass_hashseed_semantic(score_pass_runs):
    """첫 score 출력 내용(JSON 값·CSV)은 해시 씨앗과 무관하다."""
    a, b = score_pass_runs[1], score_pass_runs[2]
    bad = []
    for rel in _files(a):
        pa, pb = os.path.join(a, rel), os.path.join(b, rel)
        if rel.endswith(".json"):
            if _load(pa) != _load(pb):
                bad.append(rel)
        elif open(pa, "rb").read() != open(pb, "rb").read():
            bad.append(rel)
    assert bad == []


@pytest.mark.slow
@pytest.mark.xfail(strict=True, reason="발견: 덱 E.G.O 키워드 dict(deck_picks.json·viewer/metrics.json 의 ego.keys) 순서가 "
                                       "PYTHONHASHSEED 에 따라 바뀜 — synergy.py:837 이 키워드 집합(kw_of, set)을 정렬 없이 순회")
def test_score_pass_hashseed_bytes(score_pass_runs):
    a, b = score_pass_runs[1], score_pass_runs[2]
    bad = [rel for rel in _files(a) if open(os.path.join(a, rel), "rb").read() != open(os.path.join(b, rel), "rb").read()]
    assert bad == []


@pytest.mark.slow
@pytest.mark.xfail(strict=True, reason="발견: 커밋된 상태에서 run.py 를 다시 돌리면 deck_picks.json 의 거울 던전 칸이 바뀜 "
                                       "(앞 실행 gift_sim.json 의존, 35/38 덱 mirror_rank)")
def test_score_pass_reproduces_deck_picks(score_pass_runs):
    """커밋된 입력으로 두 번째 score 를 다시 돌린 deck_picks.json 이 커밋된 것과 같다 (고정점)."""
    assert _load(os.path.join(score_pass_runs[1], "data", "deck_picks.json")) == _load(os.path.join(ROOT, "data", "deck_picks.json"))


@pytest.mark.xfail(strict=True, reason="발견: synergy.py:837 키워드 집합(set) 순회 순서가 PYTHONHASHSEED 에 따라 달라 ego.keys 순서가 바뀜")
def test_synergy_keys_order_hashseed():
    """덱 E.G.O 상태(synergy 덱 키워드 dict)의 키 순서가 PYTHONHASHSEED 와 무관한지: 위 바이트 차이의 원인만 빠르게 본다."""
    import subprocess
    import sys
    code = ("import sys, json; sys.path.insert(0, %r); import synergy as S\n"
            "cls = next(v for v in vars(S).values() if isinstance(v, type) and hasattr(v, 'state') and hasattr(v, 'value'))\n"
            "o = cls.__new__(cls); o.parts_of = {}; o.slots = {}; o.c = {'key_min': 1}\n"
            "o.kw_of = {1: {'화상', '진동', '호흡', '출혈', '파열', '침잠', '충전'}}\n"
            "print(json.dumps(list(o.state([1])[2]), ensure_ascii=False))") % os.path.join(ROOT, "pipeline")
    outs = set()
    for hs in (1, 2, 3, 4):
        env = dict(os.environ, PYTHONHASHSEED=str(hs))
        outs.add(subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout)
    assert len(outs) == 1, sorted(outs)
