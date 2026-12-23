"""32코어 준비 (2026-12-11): 병렬 도구 par.pmap, 시행 수 배수, run.py 이어 돌리기·재시도."""
import json
import math
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "pipeline"))
import par as PAR  # noqa: E402


def test_pmap_same_values_and_order(monkeypatch):
    monkeypatch.setenv("LIMBUS_PROCS", "3")
    base = 7
    items = list(range(40))
    tm = []
    out = PAR.pmap(lambda x: x * x + base, items, cost=[(x * 37) % 11 for x in items], times=tm)   # 닫힌 함수 + 순서 바꿔 나눠 주기
    assert out == [x * x + base for x in items]
    assert len(tm) == len(items) and all(t >= 0 for t in tm)


def test_pmap_serial_when_one_proc(monkeypatch):
    monkeypatch.setenv("LIMBUS_PROCS", "1")
    seen = []
    out = PAR.pmap(lambda x: seen.append(x) or x + 1, [3, 1, 2], cost=[0, 9, 5])
    assert out == [4, 2, 3] and seen == [3, 1, 2]   # 한 줄이면 원래 순서로 이 프로세스에서


def test_pmap_spawn_path(monkeypatch):
    monkeypatch.setenv("LIMBUS_PROCS", "2")
    monkeypatch.setenv("LIMBUS_MP", "spawn")
    assert not PAR.can_fork()
    items = [5, 3, 8, 1]
    assert PAR.pmap(math.factorial, items, cost=[1, 2, 3, 4], init=os.getpid) == [math.factorial(x) for x in items]
    # init 이 없으면 spawn 으로 못 가니 한 줄로 (닫힌 함수도 됨)
    assert PAR.pmap(lambda x: -x, items) == [-x for x in items]


def test_procs_env(monkeypatch):
    monkeypatch.delenv("LIMBUS_PROCS", raising=False)
    monkeypatch.setenv("SIM_PROCS", "5")
    assert PAR.procs() == 5
    monkeypatch.setenv("LIMBUS_PROCS", "12")
    assert PAR.procs() == 12
    monkeypatch.setenv("LIMBUS_PROCS", "0")
    assert PAR.procs() == 1


def test_cost_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("LIMBUS_CACHE_DIR", str(tmp_path))
    assert PAR.load_cost("x") == {}
    PAR.save_cost("x", {"1": 0.123456, "2": 2.0})
    assert PAR.load_cost("x") == {"1": 0.1235, "2": 2.0}


def test_trials_scaled():
    import sim as S
    old = S.TRIALS_X
    try:
        S.TRIALS_X = 1.0
        assert S.scaled(200) == 200 and S.scaled(60) == 60
        S.TRIALS_X = 2.5
        assert S.scaled(200) == 500 and S.scaled(1) == 2
    finally:
        S.TRIALS_X = old


STEP = '''import os, sys, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
name = os.path.basename(__file__)[:-3]
os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
log = os.path.join(ROOT, "data", "log.txt")
open(log, "a").write(name + ":" + os.environ.get("LIMBUS_PROCS", "") + ":" + os.environ.get("PYTHONHASHSEED", "") + "\\n")
if name == "{fail}" and os.path.exists(os.path.join(ROOT, "FAIL")):
    open(os.path.join(ROOT, "data", "half.txt"), "w").write("반쯤 쓴 파일")
    n = int(open(os.path.join(ROOT, "FAIL")).read() or 0)
    if n > 0:
        open(os.path.join(ROOT, "FAIL"), "w").write(str(n - 1))
        sys.exit(3)
'''


def make_proj(tmp_path, fail="score"):
    """run.py 를 가짜 단계 스크립트로 돌릴 작은 저장소."""
    root = tmp_path / "proj"
    (root / "pipeline").mkdir(parents=True)
    (root / "manual").mkdir()
    (root / "viewer").mkdir()
    (root / "data").mkdir()
    (root / "viewer" / "metrics.json").write_text("{}")
    (root / "config.json").write_text("{}")
    shutil.copy(os.path.join(HERE, "run.py"), root / "run.py")
    shutil.copy(os.path.join(HERE, "pipeline", "runinfo.py"), root / "pipeline" / "runinfo.py")
    for s in ("build", "gifts", "score", "sim", "giftsim", "audit", "craft_sync", "craft", "flow", "guide", "pending", "fetch"):
        (root / "pipeline" / f"{s}.py").write_text(STEP.replace("{fail}", fail))
    return root


def run(root, *args, procs=4, passes=1):
    """passes=1: 수렴 확인 score 는 한 번 돌지만(되돌림) 더 돌리지 않아 단계 기록 줄 수가 예전과 같다."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHASHSEED", "LIMBUS_PROCS")}
    return subprocess.run([sys.executable, str(root / "run.py"), "--no-fetch", "--procs", str(procs), "--passes", str(passes), *args],
                          cwd=root, env=env, capture_output=True, text=True)


def lines(root):
    return (root / "data" / "log.txt").read_text().split()


def test_run_ok_writes_state(tmp_path):
    root = make_proj(tmp_path)
    r = run(root)
    assert r.returncode == 0, r.stdout + r.stderr
    st = json.loads((root / "sources" / "run_state" / "state.json").read_text())
    assert st["finished"] and st["done"] == len(st["steps"]) - 1
    got = lines(root)
    assert got[0] == "build:4:0" and len(got) == 15   # 작업자 수와 해시 씨앗 0 을 단계에 물려줌
    assert (root / "sources" / "run_state" / "report.json").exists()


def test_retry_halves_procs_and_restores(tmp_path):
    root = make_proj(tmp_path)
    (root / "FAIL").write_text("1")   # score 가 한 번 실패한 뒤 성공
    r = run(root, procs=8)
    assert r.returncode == 0, r.stdout + r.stderr
    got = lines(root)
    # 실패한 score 는 직전 ckpt 로 되돌려져 log 에서 지워지고, 다시 시도한 것만 남는다 (작업자 반)
    assert [x for x in got if x.startswith("score")][0] == "score:4:0"
    assert "다시 시도" in r.stdout


def test_resume_after_failure(tmp_path):
    root = make_proj(tmp_path)
    (root / "FAIL").write_text("5")   # 재시도 1번으로도 실패
    r = run(root)
    assert r.returncode != 0 and "--resume" in (r.stdout + r.stderr)
    st = json.loads((root / "sources" / "run_state" / "state.json").read_text())
    assert st["steps"][st["done"]] == ["gifts.py"]
    (root / "FAIL").unlink()
    r = run(root, "--resume")
    assert r.returncode == 0, r.stdout + r.stderr
    got = lines(root)
    assert got[:2] == ["build:4:0", "gifts:4:0"] and got[2].startswith("score") and len(got) == 15   # 끝난 단계는 다시 안 돌림
    assert not (root / "data" / "half.txt").exists()   # 실패한 단계가 반쯤 쓴 파일은 이어 갈 때 지워짐


def test_resume_refuses_changed_code(tmp_path):
    root = make_proj(tmp_path)
    (root / "FAIL").write_text("5")
    run(root)
    (root / "FAIL").unlink()
    (root / "pipeline" / "sim.py").write_text((root / "pipeline" / "sim.py").read_text() + "\n# 고침\n")
    r = run(root, "--resume")
    assert r.returncode != 0 and "다릅니다" in (r.stdout + r.stderr)
    r = run(root, "--resume", "--force")
    assert r.returncode == 0, r.stdout + r.stderr
