"""V1 결정성 (파이프라인 단계 행렬): 같은 입력으로 단계 하나를 여러 실행 조건에서 돌려 출력이 같은지 (2026-12-18 검증).

사용 (저장소 최상위에서, sources/ 는 data/sources.json 커밋에 고정해 둔 상태):
  python tools/verify/v1_stage_matrix.py                         # 기본: 기준 A 사슬 + 변형 B P1 P3 H S Y, 모든 단계
  python tools/verify/v1_stage_matrix.py --variants P1,H --stages sim,score2 --work /tmp/v1m --out /tmp/v1m/report.json
  python tools/verify/v1_stage_matrix.py --resume-check          # run.py 를 중간에 끊고 --resume 한 결과가 A 사슬 끝과 같은지 (par.py 브랜치)

하는 일:
1. 기준 A: 저장소 사본(work/A, .git·sources 빼고 복사 + sources 링크)에서 run.py 의 단계(fetch 빼고)를 차례로 돌리며 단계마다
   data/·viewer/*.json 을 찍어 둔다 (work/A/snap/kk_이름/).
2. 변형 V: 단계 k 마다 A 의 k-1 찍은 상태로 되돌린 사본에서 단계 k 만 V 조건으로 돌려 A 의 k 상태와 바이트·값 단위로 대조.
   (단계마다 같은 입력이라 앞 단계의 차이가 뒤로 번지지 않고, 어긋난 단계를 바로 가리킨다.)
3. 결과: --out JSON (단계 x 변형: same / bytes_only(값은 같고 바이트만: 키 순서 등) / values(값이 다름) + 다른 곳 몇 개).

변형 (환경):
  A  기준: 작업자 4(LIMBUS_PROCS·SIM_PROCS), PYTHONHASHSEED=0, fork
  B  A 와 같은 조건 다시 (실행마다 바뀌는 것: 시간·작업자 배정 순서)
  P1 작업자 1 (한 줄. 윈도우의 score·craft 병렬 구간과 같은 길)
  P3 작업자 3 (작업 나눠 받는 순서가 A 와 다름)
  PN 작업자 = CPU 수 (GCP 32코어 등에서 --procs-n 으로)
  H  PYTHONHASHSEED=12345 (문자열 집합 순회 순서)
  S  LIMBUS_MP=spawn (윈도우의 sim·giftsim 길: 작업자가 상태를 다시 만듦; par.py 있는 브랜치만 의미)
  Y  다른 파이썬 (--alt-python, 기본 python3.12: GCP 우분투 24.04 기본)
"""
import argparse
import csv
import filecmp
import hashlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

# run.py 의 단계 (fetch 빼고). 이름은 보고서용.
STAGES = [("build", ["build.py"]), ("gifts", ["gifts.py"]), ("score1", ["score.py"]), ("sim", ["sim.py"]), ("score2", ["score.py"]),
          ("giftsim", ["giftsim.py"]), ("score_fb", ["score.py", "--feedback"]),
          ("sim_solo", ["sim.py", "--team", "solo"]), ("score_fb_solo", ["score.py", "--feedback", "--team", "solo"]),
          ("audit", ["audit.py"]), ("craft_sync", ["craft_sync.py"]), ("craft", ["craft.py"]), ("flow", ["flow.py"]),
          ("guide", ["guide.py"]), ("pending", ["pending.py"])]


def run_steps():
    """이 브랜치 run.py 의 STEPS 를 그대로 (없는 단계는 빼고): 브랜치마다 단계가 달라서."""
    import ast   # run.py 를 import 하면 안 됨: main 의 run.py 는 __main__ 가드가 없어 import 만으로 전체 실행(fetch 포함)이 돈다
    try:
        tree = ast.parse(open(os.path.join(ROOT, "run.py"), encoding="utf-8").read())
        node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(getattr(t, "id", "") in ("STEPS", "steps") for t in n.targets))
        steps = [s for s in ast.literal_eval(node.value) if s != ["fetch.py"]]
    except Exception:  # noqa: BLE001
        return STAGES
    out, left = [], list(STAGES)
    for s in steps:
        hit = next((x for x in left if x[1] == s), None)
        if hit:
            left.remove(hit)
            name = hit[0]
        else:
            name = "_".join(x.strip("-").replace(".py", "") for x in s)
            while name in [n for n, _ in out]:
                name += "_"
        out.append((name, s))
    return out


def variants(args):
    base = {"LIMBUS_PROCS": "4", "SIM_PROCS": "4", "PYTHONHASHSEED": "0", "LIMBUS_TRIALS_X": repr(float(args.trials_x))}
    n = str(args.procs_n or os.cpu_count() or 4)
    return {
        "A": (base, sys.executable),
        "B": (base, sys.executable),
        "P1": ({**base, "LIMBUS_PROCS": "1", "SIM_PROCS": "1"}, sys.executable),
        "P3": ({**base, "LIMBUS_PROCS": "3", "SIM_PROCS": "3"}, sys.executable),
        "PN": ({**base, "LIMBUS_PROCS": n, "SIM_PROCS": n}, sys.executable),
        "H": ({**base, "PYTHONHASHSEED": "12345"}, sys.executable),
        "S": ({**base, "LIMBUS_MP": "spawn"}, sys.executable),
        "Y": (base, args.alt_python),
    }


def _ignore(d, names):
    return [n for n in names if n in (".git", "sources", "__pycache__", "_site", ".pytest_cache", "run_cache", "run_state")]


def make_copy(dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(ROOT, dst, ignore=_ignore, symlinks=True)
    # sources/ 는 진짜 폴더로 두고 원본 저장소만 링크: run_state·run_cache 가 사본마다 따로 생기게
    src = os.path.realpath(os.path.join(ROOT, "sources"))
    os.makedirs(os.path.join(dst, "sources"))
    for f in os.listdir(src):
        if f not in ("run_state", "run_cache"):
            os.symlink(os.path.join(src, f), os.path.join(dst, "sources", f))
    return dst


def out_files(repo):
    """단계 출력으로 보는 파일: data/ 전체, viewer/*.json (상대 경로 -> 절대 경로)."""
    out = {}
    for d, ds, fs in os.walk(os.path.join(repo, "data")):
        ds.sort()
        for f in sorted(fs):
            p = os.path.join(d, f)
            out[os.path.relpath(p, repo).replace(os.sep, "/")] = p
    v = os.path.join(repo, "viewer")
    for f in sorted(os.listdir(v)) if os.path.isdir(v) else []:
        if f.endswith(".json"):
            out["viewer/" + f] = os.path.join(v, f)
    return out


def snap(repo, dst):
    """repo 의 출력 파일을 dst 에 복사 (data/ 통째, viewer/*.json)."""
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    for rel, p in out_files(repo).items():
        q = os.path.join(dst, rel)
        os.makedirs(os.path.dirname(q), exist_ok=True)
        shutil.copy2(p, q)


def restore(src, repo):
    """찍어 둔 상태로 repo 의 data/ 와 viewer/*.json 을 되돌림."""
    shutil.rmtree(os.path.join(repo, "data"), ignore_errors=True)
    shutil.copytree(os.path.join(src, "data"), os.path.join(repo, "data"))
    v = os.path.join(repo, "viewer")
    for f in os.listdir(v):
        if f.endswith(".json"):
            os.remove(os.path.join(v, f))
    for f in os.listdir(os.path.join(src, "viewer")) if os.path.isdir(os.path.join(src, "viewer")) else []:
        shutil.copy2(os.path.join(src, "viewer", f), os.path.join(v, f))


def run_stage(repo, step, env_v, py, log, timeout):
    env = dict(os.environ)
    for k in ("LIMBUS_PROCS", "SIM_PROCS", "PYTHONHASHSEED", "LIMBUS_MP", "LIMBUS_TRIALS_X"):
        env.pop(k, None)
    env.update(env_v)
    env["LIMBUS_CACHE_DIR"] = os.path.join(repo, "sources_run_cache")   # 작업 순서 힌트를 변형마다 따로 (값에는 영향 없어야 함)
    t0 = time.time()
    with open(log, "a", encoding="utf-8") as lf:
        lf.write(f"\n=== {' '.join(step)} env={env_v} py={py}\n")
        lf.flush()
        r = subprocess.run([py, os.path.join(repo, "pipeline", step[0]), *step[1:]], cwd=repo, env=env, stdout=lf, stderr=subprocess.STDOUT,
                           timeout=timeout)
    return r.returncode, round(time.time() - t0, 1)


# ---------- 대조 ----------

def _walk(a, b, path, out, limit):
    if len(out) >= limit:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append((f"{path}.{k}", a.get(k, "<없음>"), b.get(k, "<없음>")))
            else:
                _walk(a[k], b[k], f"{path}.{k}", out, limit)
            if len(out) >= limit:
                return
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append((f"{path}[len]", len(a), len(b)))
        for i, (x, y) in enumerate(zip(a, b)):
            _walk(x, y, f"{path}[{i}]", out, limit)
            if len(out) >= limit:
                return
    elif a != b or type(a) is not type(b):
        out.append((path, a, b))


def _short(v):
    s = json.dumps(v, ensure_ascii=False, default=str)
    return s if len(s) <= 80 else s[:77] + "..."


def compare_dirs(ref, got, limit=8):
    """ref·got: 찍은 상태 폴더. -> {상대 경로: {"kind": bytes_only|values|missing|extra, "diffs": [...], "n": 다른 곳 수}}."""
    fa, fb = out_files(ref), out_files(got)
    res = {}
    for rel in sorted(set(fa) | set(fb)):
        if rel not in fb:
            res[rel] = {"kind": "missing"}
            continue
        if rel not in fa:
            res[rel] = {"kind": "extra"}
            continue
        if filecmp.cmp(fa[rel], fb[rel], shallow=False):
            continue
        ta, tb = open(fa[rel], "rb").read(), open(fb[rel], "rb").read()
        if rel.endswith(".json"):
            try:
                ja, jb = json.loads(ta), json.loads(tb)
            except ValueError:
                res[rel] = {"kind": "values", "diffs": [["<json 아님>", "", ""]]}
                continue
            if ja == jb:
                res[rel] = {"kind": "bytes_only", "note": _order_note(ja, jb, ta, tb)}
                continue
            ds = []
            _walk(ja, jb, "", ds, 10 ** 6)
            res[rel] = {"kind": "values", "n": len(ds), "diffs": [[p, _short(x), _short(y)] for p, x, y in ds[:limit]]}
        elif rel.endswith(".csv"):
            ra = list(csv.reader(io.StringIO(ta.decode("utf-8-sig", "replace"))))
            rb = list(csv.reader(io.StringIO(tb.decode("utf-8-sig", "replace"))))
            ds = [[f"행{i}", ",".join(x)[:80], ",".join(y)[:80]] for i, (x, y) in enumerate(zip(ra, rb)) if x != y]
            if len(ra) != len(rb):
                ds.insert(0, ["[행 수]", len(ra), len(rb)])
            kind = "values" if ds else "bytes_only"
            if not ds and sorted(ra) == sorted(rb):
                kind = "bytes_only"
            res[rel] = {"kind": kind, "n": len(ds), "diffs": ds[:limit]}
        else:
            res[rel] = {"kind": "values", "diffs": [["<바이트>", hashlib.sha256(ta).hexdigest()[:12], hashlib.sha256(tb).hexdigest()[:12]]]}
    return res


def _order_note(ja, jb, ta, tb):
    """값은 같은데 바이트가 다를 때 이유 짐작: dict 키 순서 / 공백·형식."""
    def keys_order(x, path=""):
        if isinstance(x, dict):
            yield path, list(x)
            for k, v in x.items():
                yield from keys_order(v, f"{path}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                yield from keys_order(v, f"{path}[{i}]")
    a, b = dict(keys_order(ja)), dict(keys_order(jb))
    for p in a:
        if a[p] != b.get(p):
            return f"dict 키 순서 다름 (첫 곳 {p or '<맨 위>'}: {a[p][:5]} vs {b.get(p, [])[:5]})"
    return "공백·숫자 표기 등 형식"


# ---------- 본체 ----------

def chain_A(work, steps, var, log, timeout, keep=False, upto=None):
    """기준 A 사슬: 단계마다 찍는다. 이미 다 찍혀 있으면(keep) 다시 안 돎. upto: 이 번호(1부터) 단계까지만."""
    repo = os.path.join(work, "A")
    sdir = os.path.join(work, "A_snap")
    done = os.path.join(sdir, "done.json")
    if keep and os.path.exists(done):
        return sdir, json.load(open(done))
    first = 1
    have = [k for k in range(len(steps) + 1) if os.path.isdir(os.path.join(sdir, f"{k:02d}_{steps[k - 1][0]}" if k else "00_start"))]
    if keep and have and have == list(range(len(have))) and os.path.isdir(repo):
        # 앞 실행이 중간에 멈춤: 마지막으로 다 찍은 단계(그다음 단계를 시작했으니 찍기는 끝남) 상태로 되돌려 이어 감
        last = have[-1]
        restore(os.path.join(sdir, f"{last:02d}_{steps[last - 1][0]}" if last else "00_start"), repo)
        first = last + 1
        print(f"[A] 찍어 둔 {last}단계까지 그대로, {first}단계부터 이어 감", flush=True)
    else:
        make_copy(repo)
        os.makedirs(sdir, exist_ok=True)
        snap(repo, os.path.join(sdir, "00_start"))
    env_v, py = var["A"]
    times = {}
    for k, (name, step) in enumerate(steps, 1):
        if k < first:
            continue
        if upto and k > upto:
            break
        rc, sec = run_stage(repo, step, env_v, py, log, timeout)
        times[name] = sec
        print(f"[A] {k}/{len(steps)} {name}: {sec}초 rc={rc}", flush=True)
        if rc:
            sys.exit(f"기준 A 의 {name} 단계 실패 (로그 {log})")
        snap(repo, os.path.join(sdir, f"{k:02d}_{name}"))
    json.dump(times, open(done, "w"))
    return sdir, times


def stage_dirs(sdir, steps):
    return [os.path.join(sdir, "00_start")] + [os.path.join(sdir, f"{k:02d}_{n}") for k, (n, _) in enumerate(steps, 1)]


def run_variant(work, sdir, steps, vname, var, only, log, timeout):
    repo = make_copy(os.path.join(work, vname))
    dirs = stage_dirs(sdir, steps)
    env_v, py = var[vname]
    out = {}
    for k, (name, step) in enumerate(steps, 1):
        if only and name not in only:
            continue
        restore(dirs[k - 1], repo)
        rc, sec = run_stage(repo, step, env_v, py, log, timeout)
        if rc:
            out[name] = {"rc": rc, "sec": sec, "status": "failed"}
            print(f"[{vname}] {name}: 실패 rc={rc}", flush=True)
            continue
        got = os.path.join(work, f"{vname}_got")
        snap(repo, got)
        diff = compare_dirs(dirs[k], got)
        status = "same" if not diff else ("values" if any(v["kind"] != "bytes_only" for v in diff.values()) else "bytes_only")
        out[name] = {"rc": 0, "sec": sec, "status": status, "files": diff}
        print(f"[{vname}] {name}: {sec}초 {status}" + (f" ({len(diff)}개 파일)" if diff else ""), flush=True)
    return out


def resume_check(work, sdir, steps, var, log, timeout, stop_after):
    """run.py --no-fetch 를 stop_after 단계 끝난 뒤 다음 단계 도중에 끊고(SIGTERM, 스팟 중단과 같음) --resume 으로 끝까지.
    끝 상태가 A 사슬 끝과 같은지. run.py --resume 이 없는 브랜치면 건너뜀."""
    if "--resume" not in open(os.path.join(ROOT, "run.py"), encoding="utf-8").read():
        return {"status": "skipped", "why": "run.py 에 --resume 없음"}
    repo = make_copy(os.path.join(work, "R"))
    restore(stage_dirs(sdir, steps)[0], repo)
    env = dict(os.environ)
    for k in ("LIMBUS_PROCS", "SIM_PROCS", "PYTHONHASHSEED", "LIMBUS_MP", "LIMBUS_TRIALS_X"):
        env.pop(k, None)
    env["LIMBUS_PROCS"] = var["A"][0]["LIMBUS_PROCS"]
    tx = ["--trials-x", var["A"][0]["LIMBUS_TRIALS_X"]]
    lf = open(log, "a", encoding="utf-8")
    p = subprocess.Popen([sys.executable, "run.py", "--no-fetch", *tx], cwd=repo, env=env, stdout=lf, stderr=subprocess.STDOUT,
                         start_new_session=True)
    # sources 는 링크라 run_state 가 원본 sources/ 아래에 생긴다: 상태 파일 위치
    state = os.path.join(repo, "sources", "run_state", "state.json")
    t0 = time.time()
    killed_at = None
    while p.poll() is None and time.time() - t0 < timeout:
        try:
            st = json.load(open(state, encoding="utf-8"))
            if st.get("done", -1) >= stop_after and killed_at is None:
                time.sleep(5)   # 다음 단계가 시작해 반쯤 쓴 상태에서 끊기
                os.killpg(p.pid, signal.SIGTERM)
                killed_at = st["steps"][st["done"] + 1] if st["done"] + 1 < len(st["steps"]) else None
                break
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(1)
    p.wait()
    r = subprocess.run([sys.executable, "run.py", "--no-fetch", "--resume", *tx], cwd=repo, env=env, stdout=lf, stderr=subprocess.STDOUT,
                       timeout=timeout)
    lf.close()
    got = os.path.join(work, "R_got")
    snap(repo, got)
    diff = compare_dirs(stage_dirs(sdir, steps)[-1], got)
    status = "same" if not diff else ("values" if any(v["kind"] != "bytes_only" for v in diff.values()) else "bytes_only")
    return {"status": status, "killed_during": killed_at, "resume_rc": r.returncode, "files": diff}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default="B,P1,P3,H,S,Y")
    ap.add_argument("--stages", default="", help="쉼표로 (비우면 모두). 이름: " + ",".join(n for n, _ in STAGES))
    ap.add_argument("--work", default="/tmp/v1_matrix")
    ap.add_argument("--out", default="")
    ap.add_argument("--alt-python", default=shutil.which("python3.12") or "python3.12")
    ap.add_argument("--procs-n", type=int, default=0)
    ap.add_argument("--keep-a", action="store_true", help="work/A_snap 이 다 찍혀 있으면 A 사슬을 다시 안 돎")
    ap.add_argument("--resume-check", action="store_true")
    ap.add_argument("--stop-after", type=int, default=3, help="--resume-check: 이 번호(0부터) 단계가 끝난 뒤 다음 단계 도중에 끊음")
    ap.add_argument("--timeout", type=int, default=5400)
    ap.add_argument("--trials-x", type=float, default=1.0, help="시뮬 시행 수 배수 (모든 변형 같게). 0.25 면 시뮬 단계가 약 4배 빨라짐: "
                    "결정성 대조는 시행 수와 상관없이 같은 길을 탄다 (par.py 브랜치만 적용, main 의 sim 은 이 값을 모름)")
    ap.add_argument("--variant-stages", default="", help="변형별 단계 제한: 'P1=score1+sim;S=sim+giftsim' (없으면 --stages)")
    args = ap.parse_args()
    if sys.version_info < (3, 12):
        sys.exit("파이썬 3.12 이상")
    os.makedirs(args.work, exist_ok=True)
    log = os.path.join(args.work, "run.log")
    steps = run_steps()
    var = variants(args)
    only = set(x for x in args.stages.split(",") if x)
    vstages = {kv.split("=")[0]: set(kv.split("=")[1].split("+")) for kv in args.variant_stages.split(";") if "=" in kv}
    upto = max(k for k, (n, _) in enumerate(steps, 1) if n in only) if only else None
    if only - {n for n, _ in steps}:
        sys.exit(f"모르는 단계 {sorted(only - {n for n, _ in steps})}. 이 브랜치 단계: {[n for n, _ in steps]}")
    if args.resume_check:
        upto = None
    sdir, times = chain_A(args.work, steps, var, log, args.timeout, keep=args.keep_a, upto=upto)
    rep = {"root": ROOT, "python": sys.version.split()[0], "cpu": os.cpu_count(), "steps": [n for n, _ in steps], "trials_x": args.trials_x,
           "A_sec": times, "variants": {}}
    for v in [x for x in args.variants.split(",") if x]:
        if v not in var:
            sys.exit(f"모르는 변형 {v}")
        if v == "Y" and not shutil.which(var["Y"][1]):
            rep["variants"][v] = {"skipped": f"{var['Y'][1]} 없음"}
            continue
        if v == "Y":
            rep["alt_python"] = subprocess.run([var["Y"][1], "-c", "import sys;print(sys.version.split()[0])"], capture_output=True, text=True).stdout.strip()
        vonly = vstages.get(v, only)
        rep["variants"][v] = {"env": var[v][0], "stages": run_variant(args.work, sdir, steps, v, var, vonly, log, args.timeout)}
        if args.out:
            json.dump(rep, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if args.resume_check:
        rep["resume"] = resume_check(args.work, sdir, steps, var, log, args.timeout, args.stop_after)
        print("[R] run.py 끊고 --resume:", rep["resume"]["status"], rep["resume"].get("killed_during"), flush=True)
    if args.out:
        json.dump(rep, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    bad = {v: {s: r["status"] for s, r in x.get("stages", {}).items() if r["status"] != "same"} for v, x in rep["variants"].items()}
    print(json.dumps({k: v for k, v in bad.items() if v}, ensure_ascii=False, indent=1) if any(bad.values()) else "모든 변형·단계 같음")


if __name__ == "__main__":
    main()
