"""run.py 의 덱 편성 수렴 확인·실행 기록(data/run_manifest.json)·게시 막기 (2026-12-22, 사용자 "더 빠르고 확실하게 재계산").

가짜 단계 스크립트로 작은 저장소를 만들어 run.py 를 돌린다 (tests/test_run32.py 와 같은 방식).
가짜 score 는 앞 실행의 gift_sim.json 을 읽어 metrics.json·deck_picks.json 을 쓰고, 가짜 giftsim 은 deck_picks.json 으로 gift_sim.json 을 쓴다:
진짜 파이프라인처럼 첫 실행 결과가 앞 실행 파일에 기대므로 두 번째 차례에서 고정점에 닿아야 한다.
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "pipeline"))

import runinfo as RI  # noqa: E402

COMMON = '''import os, sys, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
name = os.path.basename(__file__)[:-3] + ("-fb" if "--feedback" in sys.argv else "") + ("-solo" if "solo" in sys.argv else "")
open(os.path.join(ROOT, "steps.log"), "a").write(name + "\\n")   # data/ 밖: 수렴 비교에 안 섞임
def rd(f, d=None):
    p = os.path.join(D, f)
    return json.load(open(p)) if os.path.exists(p) else d
def wr(f, v):
    json.dump(v, open(os.path.join(D, f), "w"), sort_keys=True)
'''
SCRIPTS = {
    # score: 앞 실행의 gift_sim 에 기대는 덱 편성 + 시뮬 값을 섞은 순위
    "score": COMMON + '''gs = rd("gift_sim.json", {})
sim = rd("sim.json", {"v": 0})
picks = [{"key": "a", "team": [1, 2] if gs.get("a", 0) < 5 else [1, 3]}]
if "--feedback" not in sys.argv:
    wr("deck_picks.json", picks)
wr("metrics.json", {"identities": [{"id": 1, "title": "가", "rank_holistic": 1 + sim["v"], "tier_holistic": "A"}], "egos": []})
''',
    "sim": COMMON + '''m = rd("metrics.json")
wr("sim.json", {"v": 0})
''',
    "giftsim": COMMON + '''p = rd("deck_picks.json")
wr("gift_sim.json", {"a": 7 if p[0]["team"] == [1, 2] else 7})
''',
}


def make_proj(tmp_path):
    root = tmp_path / "proj"
    for d in ("pipeline", "manual", "viewer", "data"):
        (root / d).mkdir(parents=True)
    (root / "viewer" / "metrics.json").write_text("{}")
    (root / "config.json").write_text("{}")
    shutil.copy(os.path.join(HERE, "run.py"), root / "run.py")
    shutil.copy(os.path.join(HERE, "pipeline", "runinfo.py"), root / "pipeline" / "runinfo.py")
    for s in ("build", "gifts", "score", "sim", "giftsim", "audit", "craft_sync", "craft", "flow", "guide", "pending", "fetch"):
        (root / "pipeline" / f"{s}.py").write_text(SCRIPTS.get(s, COMMON))
    return root


def run(root, *args):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHASHSEED", "LIMBUS_PROCS")}
    return subprocess.run([sys.executable, str(root / "run.py"), "--no-fetch", "--procs", "2", *args], cwd=root, env=env, capture_output=True, text=True)


def steps(root):
    return (root / "steps.log").read_text().split()


def test_converges_on_second_pass(tmp_path):
    root = make_proj(tmp_path)
    r = run(root)
    assert r.returncode == 0, r.stdout + r.stderr
    man = json.loads((root / "data" / "run_manifest.json").read_text(encoding="utf-8"))
    conv = man["checks"]["converged"]
    assert conv["ok"] and conv["passes"] == 2, conv
    assert conv["detail"][0]["decks_same"] is False and conv["detail"][0]["lineups_changed"] == 1
    assert conv["detail"][0]["rank_moved_vs_second_score"] == {"moved": 0, "mean_abs": 0.0, "top": []}   # 순위가 얼마나 움직였는지도 적는다 (못 읽으면 None)
    assert conv["detail"][1]["decks_same"] and conv["detail"][1]["sim_input_same"]
    # 첫 차례 score sim score giftsim score-fb, 확인 score(R) 뒤 둘째 차례 sim score giftsim score-fb, 확인 score
    got = steps(root)
    i = got.index("score-fb")
    assert got[i:i + 6] == ["score-fb", "score", "sim", "score", "giftsim", "score-fb"] and got[i + 6] == "score"
    assert got[i + 7:i + 10] == ["sim-solo", "score-fb-solo", "audit"]   # 혼자 기준 두 단계는 수렴이 끝난 뒤 한 번만 (2026-12-12 두 기준)
    # 마지막 확인 score 가 쓴 것은 되돌려져 data 는 score --feedback 직후 상태 (그 뒤 단계가 이어짐)
    assert json.loads((root / "data" / "deck_picks.json").read_text())[0]["team"] == [1, 3]
    assert man["ok"] and man["checks"]["tests"]["ok"] is None   # 가짜 저장소엔 tests/ 가 없음


def test_passes_one_only_checks(tmp_path):
    root = make_proj(tmp_path)
    r = run(root, "--passes", "1")
    assert r.returncode == 0, r.stdout + r.stderr
    man = json.loads((root / "data" / "run_manifest.json").read_text(encoding="utf-8"))
    assert man["checks"]["converged"]["ok"] is False and not man["ok"]
    assert "수렴하지 않음" in r.stdout
    # 확인 score 가 쓴 deck_picks 는 되돌려짐 (두 번째 score 가 고른 [1, 2])
    assert json.loads((root / "data" / "deck_picks.json").read_text())[0]["team"] == [1, 2]


def test_default_passes_wait_for_tiers_to_settle(tmp_path):
    """소속 아군(종합 A 이상)이 시뮬에 들어가 순위 -> 아군 -> 시뮬 -> 순위로 되먹는다 (2026-12-12 두 기준, 2026-12-23 합치며 3번째 차례에야 멈춤).
    세 번 움직인 뒤 멈추는 실행도 기본값으로 고정점까지 가야 한다."""
    root = make_proj(tmp_path)
    (root / "pipeline" / "sim.py").write_text(COMMON + 'wr("sim.json", {"v": min(3, rd("sim.json", {"v": 0})["v"] + ("solo" not in sys.argv))})\n')
    r = run(root)
    assert r.returncode == 0, r.stdout + r.stderr
    conv = json.loads((root / "data" / "run_manifest.json").read_text(encoding="utf-8"))["checks"]["converged"]
    assert conv["ok"] and conv["passes"] == 4, conv


def test_second_run_converges_at_once(tmp_path):
    root = make_proj(tmp_path)
    assert run(root).returncode == 0
    (root / "steps.log").unlink()
    r = run(root)
    assert r.returncode == 0, r.stdout + r.stderr
    man = json.loads((root / "data" / "run_manifest.json").read_text(encoding="utf-8"))
    assert man["checks"]["converged"] == {"ok": True, "passes": 1, "detail": man["checks"]["converged"]["detail"]}
    assert man["changes"]["identities"]["moved"] == 0 and man["changes"]["decks"]["new_lineups"] == 0


def test_manifest_records_and_check(tmp_path):
    root = make_proj(tmp_path)
    assert run(root).returncode == 0
    man = RI.load(str(root))
    assert man["env"]["hashseed"] == "0" and man["source_mode"] == "as-is" and man["code"]["code_hash"] == RI.code_hash(str(root))
    assert "data/metrics.json" in man["outputs"] and "viewer/metrics.json" in man["outputs"] and "data/run_manifest.json" not in man["outputs"]
    assert RI.check(str(root)) == []
    # 실행 뒤 data 를 손으로 바꾸면 게시 막힘
    (root / "data" / "metrics.json").write_text("{}")
    assert any("바뀌었습니다" in x for x in RI.check(str(root)))
    assert run(root).returncode == 0 and RI.check(str(root)) == []
    # 코드를 고치고 다시 계산 안 하면 막힘
    (root / "pipeline" / "sim.py").write_text(SCRIPTS["sim"] + "\n# 고침\n")
    assert any("code_hash" in x for x in RI.check(str(root)))


def test_no_tests_blocks_publish(tmp_path):
    root = make_proj(tmp_path)
    (root / "tests").mkdir()
    r = run(root, "--no-tests")
    assert r.returncode == 0, r.stdout + r.stderr
    man = RI.load(str(root))
    assert man["checks"]["tests"] == {"ok": False, "skipped": "--no-tests"} and not man["ok"]
    assert any("검사" in x for x in RI.check(str(root)))


def _git(cwd, *a):
    subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True,
                   env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))


def test_no_fetch_refuses_other_source_commit(tmp_path):
    root = make_proj(tmp_path)
    src = root / "sources" / "orig"
    src.mkdir(parents=True)
    _git(src, "init", "-q")
    (src / "a.txt").write_text("1")
    _git(src, "add", ".")
    _git(src, "commit", "-q", "-m", "1")
    c1 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True).stdout.strip()
    (root / "config.json").write_text(json.dumps({"sources": {"static": {"dir": "sources/orig"}}}))
    (root / "data" / "sources.json").write_text(json.dumps({"static": {"commit": "0" * 40}}))
    r = run(root)
    assert r.returncode != 0 and "data/sources.json" in (r.stdout + r.stderr)
    (root / "data" / "sources.json").write_text(json.dumps({"static": {"commit": c1}}))
    r = run(root)
    assert r.returncode == 0, r.stdout + r.stderr
    man = RI.load(str(root))
    assert man["sources"]["static"] == {"commit": c1, "recorded": c1, "match": True} and man["ok"]


def test_site_refuses_without_manifest(tmp_path):
    root = make_proj(tmp_path)
    shutil.copy(os.path.join(HERE, "pipeline", "site.py"), root / "pipeline" / "site.py")
    (root / "viewer" / "index.html").write_text('<script>fetch("metrics.json")</script>')
    site = [sys.executable, str(root / "pipeline" / "site.py")]
    r = subprocess.run(site, cwd=root, capture_output=True, text=True)
    assert r.returncode != 0 and "게시 막힘" in (r.stdout + r.stderr) and not (root / "_site").exists()
    assert run(root).returncode == 0
    r = subprocess.run(site, cwd=root, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads((root / "_site" / "run_manifest.json").read_text(encoding="utf-8"))["ok"]
    (root / "data" / "metrics.json").write_text("{}")
    assert subprocess.run(site, cwd=root, capture_output=True, text=True).returncode != 0
    assert subprocess.run(site + ["--force"], cwd=root, capture_output=True, text=True).returncode == 0
