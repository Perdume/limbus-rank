"""전체 파이프라인 실행: 원본 맞추기 -> 정규화 -> 지표와 순위 계산 -> 수렴 확인 -> 검증 -> 실행 기록.

사용: python run.py                  (data/sources.json 에 적힌 원본 커밋으로 맞춘 뒤 전부 다시 계산. 원본은 안 옮김)
      python run.py --update-sources (원본을 최신으로 옮기고 다시 계산: 게임 패치 뒤. 그 커밋엔 원본 갱신만 넣기)
      python run.py --no-fetch       (sources/ 를 그대로 씀. data/sources.json 과 커밋이 다르면 멈춤)
      python run.py --no-craft-sync  (도상구축 동기화 1~3단계 재계산을 건너뛰고 지난 data/craft_sync.json 을 씀. 약 7분 절약)
2026-12-11 (32코어 준비) 더한 것:
      --procs N      작업자 수 (기본: 환경 변수 LIMBUS_PROCS, 없으면 CPU 수). 모든 단계와 craft_sync 의 동기화 단계 계산에 물려줌
      --resume       멈춘 실행(스팟 VM 중단, 끈 컴퓨터, 실패)을 이어 감: 마지막으로 끝난 단계 직후의 data/·viewer/*.json 을 되돌려 놓고 다음 단계부터
      --force        --resume 때 코드·설정이 멈춘 실행과 달라도 이어 감 (기본은 거절: 섞인 결과를 막으려고)
      --retries K    단계가 실패하면 그 단계 직전 상태로 되돌려 작업자 수를 반으로 줄여 다시 (기본 1번)
      --trials-x X   시뮬 시행 수 배수 (기본 1 = 지금과 같은 결과). 2 이상은 결과가 조금 달라지는 무거운 계산
2026-12-22 (재계산 더 확실하게) 더한 것:
      --passes N     덱 편성 수렴까지 score -> sim -> score -> giftsim -> score --feedback 을 최대 N 번 (기본 5, 1 이면 확인만. 2026-12-23 까지 3:
                     소속 아군이 티어를 따라 바뀌어 순위 -> 아군 -> 시뮬 -> 순위로 되먹으므로 더 넉넉히)
      --no-tests     끝의 빠른 검증(python -m pytest tests)을 건너뜀 (실행 기록에 '안 돌림'으로 남고 게시가 막힘)
  수렴 확인: 첫 score 는 앞 실행의 sim.json·md_swap.json·gift_sim.json 을, 두 번째 score 는 앞 실행의 gift_sim.json 을 읽어
  결과가 코드·원본만이 아니라 앞 실행에도 기댄다. score --feedback 뒤에 score 를 한 번 더 돌려(R) 이번 실행의 두 score 출력과 견준다.
  R 이 두 번째 score 출력과 같고 R 의 metrics.json 이 첫 score 출력과 같으면, 다음 실행도 같은 결과를 낸다(고정점). 아니면 R 을
  다음 차례의 첫 score 로 삼아 sim -> score -> giftsim -> score --feedback 을 다시 (sim.py 는 첫 score 의 metrics.json 만 읽는다).
기록: sources/run_state/ 에 state.json(진행), ckpt/(마지막으로 끝난 단계 직후 data/·viewer/*.json), report.json·cpu.csv(단계별 시간·코어 사용률),
      tests.log(빠른 검증 출력), changes.json(시작 상태 대비 순위 변화). data/run_manifest.json 에 코드·원본·환경·검사 결과·출력 해시 (pipeline/runinfo.py).
같은 코드·같은 원본이면 작업자 수·기계와 상관없이 결과가 같다 (PYTHONHASHSEED 를 0 으로 고정, 안 정해져 있을 때).
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(ROOT, "sources", "run_state")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import runinfo as RI   # noqa: E402  실행 기록 (data/run_manifest.json)

# score.py 를 sim.py 뒤에 한 번 더: 시뮬레이션 값을 점수에 섞고, 덱 시너지로 편성을 고른다(data/deck_picks.json).
# 그다음 --feedback 으로 한 번 더: 그 편성의 순위로 인격의 결속·소속 가중을 다시 계산한다 (편성은 그대로, 순위만 다시).
# pending.py 는 원본에 아직 없는 새 E.G.O·기프트를 탐색기에 '?' 행으로 더한다 (점수 밖, 2026-12-10).
# giftsim.py 는 두 번째 score.py 가 고른 편성과 기프트 묶음으로 기프트 있음/없음을 시뮬하고, --feedback 이 그 값을 거울 던전 점수에 넣는다.
# fetch.py --pin: data/sources.json 의 원본 커밋으로 맞춤 (2026-12-22 부터 기본. --update-sources 면 fetch.py 로 최신)
# --team solo 두 단계 (2026-12-12 사용자 "혼자 기준이랑 쓸만한 아군 기준 따로 잡아서 점수 보는게 맞겠지 탭 나눠봐"): 위 단계는 '쓸만한 아군' 기준
# (같은 소속 A 티어 이상만 아군, pipeline/team.py). 소속 아군 없이 시뮬을 한 번 더 돌려 data/sim_solo.json 을 만들고, 그 값으로 인격 점수만 다시 매겨
# viewer/metrics_solo.json (탐색기 인격 탭의 '혼자 기준') 에 쓴다. 다른 출력은 건드리지 않는다. 기프트 시뮬 몫은 쓸만한 아군 기준 값을 그대로 쓴다.
STEPS = [["fetch.py", "--pin"], ["build.py"], ["gifts.py"], ["score.py"], ["sim.py"], ["score.py"], ["giftsim.py"], ["score.py", "--feedback"],
         ["sim.py", "--team", "solo"], ["score.py", "--feedback", "--team", "solo"],
         ["audit.py"], ["craft_sync.py"], ["craft.py"], ["flow.py"], ["guide.py"], ["pending.py"]]
# craft_sync.py: 동기화 1~3단계로 build -> score -> sim -> score 를 따로 돌려 도상구축 단계별 점수를 만든다 (craft.py 가 씀).
SCORE, SIM, GIFTSIM, FEEDBACK = ["score.py"], ["sim.py"], ["giftsim.py"], ["score.py", "--feedback"]


def arg(name, default=None, cast=str):
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 >= len(sys.argv):
            sys.exit(f"{name} 뒤에 값이 필요합니다.")
        return cast(sys.argv[i + 1])
    return default


def fingerprint(steps, trials_x):
    """코드·설정·손 입력의 지문 + 단계·시행 수. --resume 때 멈춘 실행과 같은 계산인지 본다 (코드 부분은 runinfo.code_hash 와 같은 파일)."""
    return RI.combined({"code": RI.code_hash(ROOT), "steps": steps, "trials_x": trials_x})


def viewer_json():
    v = os.path.join(ROOT, "viewer")
    return sorted(f for f in os.listdir(v) if f.endswith(".json")) if os.path.isdir(v) else []


def save_ckpt():
    """data/ 전체와 viewer/*.json 을 ckpt/ 에 (새로 만든 뒤 바꿔 끼움: 도중에 멈춰도 앞 ckpt 나 새 ckpt 하나는 온전)."""
    new, cur = os.path.join(STATE, "ckpt.new"), os.path.join(STATE, "ckpt")
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(os.path.join(ROOT, "data"), os.path.join(new, "data"))
    os.makedirs(os.path.join(new, "viewer"))
    for f in viewer_json():
        shutil.copy2(os.path.join(ROOT, "viewer", f), os.path.join(new, "viewer", f))
    shutil.rmtree(cur, ignore_errors=True)
    os.replace(new, cur)


def load_ckpt():
    cur, new = os.path.join(STATE, "ckpt"), os.path.join(STATE, "ckpt.new")
    src = cur if os.path.isdir(cur) else new if os.path.isdir(os.path.join(new, "viewer")) else None
    if not src:
        sys.exit("되돌릴 중간 저장(sources/run_state/ckpt)이 없습니다. 처음부터 다시 돌려 주세요.")
    shutil.rmtree(os.path.join(ROOT, "data"))
    shutil.copytree(os.path.join(src, "data"), os.path.join(ROOT, "data"))
    for f in os.listdir(os.path.join(src, "viewer")):
        shutil.copy2(os.path.join(src, "viewer", f), os.path.join(ROOT, "viewer", f))


def write_state(st):
    tmp = os.path.join(STATE, "state.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(STATE, "state.json"))


class Monitor(threading.Thread):
    """1초마다 /proc/stat·/proc/meminfo 로 바쁜 코어 수와 쓰는 메모리를 잰다 (리눅스만, 다른 곳은 아무것도 안 함)."""
    def __init__(self):
        super().__init__(daemon=True)
        self.rows, self.stop, self.ok = [], threading.Event(), os.path.exists("/proc/stat")
        self.t0 = time.time()

    @staticmethod
    def cpu():
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:]]
        idle = v[3] + (v[4] if len(v) > 4 else 0)
        return sum(v), idle

    @staticmethod
    def mem_gb():
        m = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":")
                m[k] = int(v.split()[0])
        return (m["MemTotal"] - m.get("MemAvailable", m["MemFree"])) / 1048576

    def run(self):
        if not self.ok:
            return
        ncpu = os.cpu_count() or 1
        a = self.cpu()
        while not self.stop.wait(1.0):
            b = self.cpu()
            dt, di = b[0] - a[0], b[1] - a[1]
            a = b
            self.rows.append((round(time.time() - self.t0, 1), round(ncpu * (1 - di / dt), 2) if dt else 0.0, round(self.mem_gb(), 2)))

    def span(self, t0, t1):
        r = [x for x in self.rows if t0 - self.t0 <= x[0] <= t1 - self.t0]
        if not r:
            return None, None
        return round(sum(x[1] for x in r) / len(r), 2), max(x[2] for x in r)


CHILD = [None]


def on_signal(sig, _frame):
    """스팟 VM 중단·Ctrl+C: 돌던 단계(과 그 작업자들)를 멈추고 나간다. 끝난 단계까지는 ckpt 에 있어 --resume 으로 이어 감."""
    p = CHILD[0]
    if p and p.poll() is None:
        try:
            if os.name == "posix":
                os.killpg(p.pid, signal.SIGTERM)
            else:
                p.terminate()
        except OSError:
            pass
    print(f"\n[run] 신호 {sig}: 멈춤. 끝난 단계까지는 저장됨 -> python run.py --resume", flush=True)
    sys.exit(130)


def run_step(s, env):
    kw = {"start_new_session": True} if os.name == "posix" else {}
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "pipeline", s[0]), *s[1:]], cwd=ROOT, env=env, **kw)
    CHILD[0] = p
    try:
        return p.wait()
    finally:
        CHILD[0] = None


def timeline(rows, ncpu, width=60):
    """전체 실행의 코어 사용률을 한 줄 그림으로 (칸마다 평균, 0~8 단계). 낮은 칸이 코어가 논 구간."""
    if not rows:
        return ""
    n = max(1, -(-len(rows) // width))
    marks = " ▁▂▃▄▅▆▇█"
    out = []
    for i in range(0, len(rows), n):
        u = sum(x[1] for x in rows[i:i + n]) / len(rows[i:i + n]) / ncpu
        out.append(marks[max(0, min(8, round(u * 8)))])
    return "".join(out) + f"  (한 칸 = {n}초, █ = {ncpu}코어 다 씀)"




def sources_mismatch():
    """sources/ 의 원본 커밋이 data/sources.json 과 다른 것 (원본 설정이 없는 작은 시험 저장소는 빈 목록)."""
    return [f"{n}: sources/ {(v['commit'] or '없음')[:10]}, data/sources.json {(v['recorded'] or '없음')[:10]}"
            for n, v in RI.sources_info(ROOT).items() if not v["match"]]


def _load(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def keep_copy(names, sub):
    """data/ 의 파일 몇 개를 sources/run_state/<sub>/ 에 (수렴 확인·변화표의 견줄 거리)."""
    d = os.path.join(STATE, sub)
    os.makedirs(d, exist_ok=True)
    for n in names:
        p = os.path.join(ROOT, "data", n)
        if os.path.exists(p):
            shutil.copyfile(p, os.path.join(d, n))
        elif os.path.exists(os.path.join(d, n)):
            os.remove(os.path.join(d, n))


def rank_moves(a, b, tab="identities", key="rank_holistic", tier="tier_holistic", name="title", top=10):
    """두 metrics.json 의 순위 변화 요약."""
    if not a or not b:
        return None
    ia, ib = ({r["id"]: r for r in x.get(tab, [])} for x in (a, b))
    common = [i for i in ib if i in ia]
    mv = sorted(((abs((ib[i].get(key) or 0) - (ia[i].get(key) or 0)), i) for i in common if ia[i].get(key) != ib[i].get(key)),
                key=lambda x: (-x[0], x[1]))
    out = {"count": len(ib), "moved": len(mv), "mean_abs": round(sum(m for m, _ in mv) / len(common), 2) if common else 0.0,
           "top": [{"id": i, "name": ib[i].get(name), "from": ia[i].get(key), "to": ib[i].get(key)} for _, i in mv[:top]],
           "added": sorted(set(ib) - set(ia)), "removed": sorted(set(ia) - set(ib))}
    if tier:
        out["tier_changed"] = sum(1 for i in common if ia[i].get(tier) != ib[i].get(tier))
    return out


def lineups(picks):
    return {(d.get("key"), tuple(sorted(d.get("team") or []))) for d in picks or []}


def changes_since(sub):
    """sources/run_state/<sub>/ 의 metrics.json·deck_picks.json 대비 지금 data/ 의 변화."""
    d = os.path.join(STATE, sub)
    a, b = _load(os.path.join(d, "metrics.json")), _load(os.path.join(ROOT, "data", "metrics.json"))
    out = {"identities": rank_moves(a, b), "egos": rank_moves(a, b, "egos", "rank_overall", None, "name")}
    pa, pb = _load(os.path.join(d, "deck_picks.json")), _load(os.path.join(ROOT, "data", "deck_picks.json"))
    if pa is not None and pb is not None:
        la, lb = lineups(pa), lineups(pb)
        out["decks"] = {"count": len(pb), "new_lineups": len(lb - la), "dropped_lineups": len(la - lb)}
    return out


def run_tests(procs):
    """빠른 검증 python -m pytest tests (느린 것은 LIMBUS_VERIFY_FULL=1 일 때만이라 빠짐). 출력은 sources/run_state/tests.log."""
    if not os.path.isdir(os.path.join(ROOT, "tests")):
        return {"ok": None, "skipped": "tests/ 없음"}
    import importlib.util
    if not importlib.util.find_spec("pytest"):
        return {"ok": False, "skipped": "pytest 없음 (pip install pytest pytest-xdist hypothesis numpy)"}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
    if importlib.util.find_spec("xdist") and procs > 1:
        cmd[4:4] = ["-n", str(procs)]
    log = os.path.join(STATE, "tests.log")
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as f:
        rc = subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
    tail = [x for x in open(log, encoding="utf-8", errors="replace").read().splitlines() if x.strip()]
    summ = next((x for x in reversed(tail) if re.search(r"\d+ (passed|failed)", x)), tail[-1] if tail else "")
    out = {"ok": rc == 0, "rc": rc, "sec": round(time.time() - t0, 1), "cmd": " ".join(["python"] + cmd[1:]), "summary": summ.strip("= ")}
    for n, k in re.findall(r"(\d+) (passed|failed|errors?|xfailed|xpassed|skipped)", summ):
        out[k.rstrip("s") if k.startswith("error") else k] = int(n)
    if rc:
        out["failures"] = [x for x in tail if x.startswith(("FAILED", "ERROR"))][:20]
    return out


FLAGS = {"--update-sources", "--no-fetch", "--no-craft-sync", "--resume", "--force", "--no-tests"}
VALUED = {"--procs", "--retries", "--trials-x", "--passes"}


def check_args(argv):
    """모르는 인자는 멈춘다 (전에는 --help 나 오타도 무시하고 원본 갱신까지 전체를 돌렸다)."""
    bad, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a in VALUED:
            i += 2
            continue
        if a not in FLAGS:
            bad.append(a)
        i += 1
    return bad


def main():
    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print(__doc__)
        return
    bad = check_args(sys.argv[1:])
    if bad:
        sys.exit(f"모르는 인자: {' '.join(bad)}  (python run.py --help)")
    if sys.version_info < (3, 12):
        sys.exit(f"파이썬 3.12 이상이 필요합니다 (지금 {sys.version.split()[0]}). sim.py 가 3.12 의 f-문자열 문법을 씁니다. "
                 "데비안 12 기본 python3 은 3.11 이라 안 됨: 우분투 24.04 나 데비안 13 을 쓰세요.")
    steps = [list(s) for s in STEPS]
    mode = "pinned"
    if "--update-sources" in sys.argv:
        steps[0], mode = ["fetch.py"], "updated"
    if "--no-fetch" in sys.argv:
        steps.pop(0)
        mode = "as-is"
        bad = sources_mismatch()
        if bad and "--force" not in sys.argv and "--resume" not in sys.argv:
            sys.exit("원본(sources/)이 data/sources.json 에 적힌 커밋과 다릅니다: " + "; ".join(bad)
                     + "\n  고정 커밋으로 돌리려면 --no-fetch 를 빼고, 최신으로 옮기려면 --update-sources, 알고 하는 것이면 --force.")
    if "--no-craft-sync" in sys.argv:
        steps.remove(["craft_sync.py"])
    procs = arg("--procs", None, int) or int(os.environ.get("LIMBUS_PROCS") or os.environ.get("SIM_PROCS") or os.cpu_count() or 1)
    retries = arg("--retries", 1, int)
    trials_x = arg("--trials-x", float(os.environ.get("LIMBUS_TRIALS_X") or 1), float)
    passes = max(1, arg("--passes", 5, int))
    os.makedirs(STATE, exist_ok=True)
    fp = fingerprint(steps, trials_x)
    start = 0
    if "--resume" in sys.argv:
        st = _load(os.path.join(STATE, "state.json"))
        if not st:
            sys.exit("이어 갈 실행 기록(sources/run_state/state.json)이 없습니다. --resume 없이 돌려 주세요.")
        if st.get("finished"):
            sys.exit("마지막 실행은 이미 끝났습니다. 다시 계산하려면 --resume 없이 돌려 주세요.")
        if "plan" not in st:
            sys.exit("예전 run.py 가 남긴 실행 기록이라 이어 갈 수 없습니다. --resume 없이 처음부터 돌려 주세요.")
        if (st["fingerprint"] != fp or st["steps"] != steps) and "--force" not in sys.argv:
            sys.exit("멈춘 실행과 코드·설정·단계가 다릅니다 (섞인 결과가 됨). 처음부터 다시 돌리거나, 알고 하는 것이면 --resume --force.")
        start = st["done"] + 1
        load_ckpt()
        nxt = "수렴 확인" if st.get("check_pending") else (" ".join(st["plan"][start]) if start < len(st["plan"]) else "끝")
        print(f"[run] 이어 감: {start}/{len(st['plan'])} 단계 끝난 상태로 되돌림 -> {nxt}", flush=True)
    else:
        st = {"fingerprint": fp, "steps": steps, "plan": [list(s) for s in steps], "done": -1, "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "procs": procs, "trials_x": trials_x, "source_mode": mode, "passes_max": passes, "pass": 1, "nscore": 0, "h4": {}, "h6": {},
              "conv": [], "log": [], "start_state": RI.combined(RI.output_hashes(ROOT))}
        keep_copy(("metrics.json", "deck_picks.json"), "start")   # 변화표의 견줄 거리 (실행 전 상태)
        save_ckpt()   # 시작 상태: 첫 단계가 도중에 멈춰도 여기로 되돌림
        write_state(st)
    signal.signal(signal.SIGINT, on_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, on_signal)
    env = dict(os.environ)
    env.setdefault("PYTHONHASHSEED", "0")   # 문자열 집합 순서를 고정: 같은 입력이면 같은 출력 (spawn 작업자도 부모와 같은 순서)
    env["LIMBUS_TRIALS_X"] = repr(trials_x)
    env["LIMBUS_CACHE_DIR"] = os.path.join(ROOT, "sources", "run_cache")
    mon = Monitor()
    mon.start()
    ncpu = os.cpu_count() or 1
    conv_on = all(x in steps for x in (SCORE, SIM, GIFTSIM, FEEDBACK))
    print(f"[run] 작업자 {procs}개 (CPU {ncpu}개), 시행 수 x{trials_x:g}, 원본 {dict(pinned='고정 커밋', updated='최신으로 갱신', **{'as-is': '그대로'})[st.get('source_mode', mode)]}, "
          f"단계 {len(st['plan']) - start}개" + (f", 덱 편성 수렴 최대 {st['passes_max']}번" if conv_on else ""), flush=True)
    t_all = time.time()

    def do_step(s, label=None):
        """단계 하나 (실패하면 직전 상태로 되돌려 작업자 반으로 다시). 돌려줌: 그 단계가 쓴 파일의 해시."""
        n_try, p_now = 0, procs
        while True:
            env["LIMBUS_PROCS"] = str(p_now)
            snap = RI.stat_snapshot(ROOT)
            t0 = time.time()
            rc = run_step(s, env)
            t1 = time.time()
            util, mem = mon.span(t0, t1)
            name = label or " ".join(s)
            st["log"].append({"step": name, "pass": st["pass"], "rc": rc, "sec": round(t1 - t0, 1), "procs": p_now, "busy_cores": util, "peak_mem_gb": mem})
            print(f"[run] {name}: {t1 - t0:.1f}초" + (f", 평균 {util:.1f}코어 바쁨" if util is not None else "")
                  + (f", 메모리 최대 {mem:.1f}GB" if mem is not None else "") + ("" if rc == 0 else f"  [실패 rc={rc}]"), flush=True)
            if rc == 0:
                return RI.written_hashes(snap, ROOT)
            if n_try >= retries:
                write_state(st)
                sys.exit(f"{name} 단계에서 중단되었습니다. 원인을 고친 뒤 python run.py --resume (코드를 고쳤으면 --resume --force).")
            n_try += 1
            p_now = max(1, p_now // 2)
            load_ckpt()   # 실패한 단계가 반쯤 쓴 파일을 지우고 그 단계 직전 상태로
            print(f"[run] 다시 시도 {n_try}/{retries}: 작업자 {p_now}개로 (메모리 부족이면 이걸로 지나감)", flush=True)

    def converge():
        """score --feedback 뒤: score 를 한 번 더 돌려(R) 이번 차례의 두 score 출력과 견준다. 돌려줌: 더 돌릴 단계 (없으면 [])."""
        hr = do_step(SCORE, f"score.py (수렴 확인, {st['pass']}번째 차례)")
        m = "data/metrics.json"
        diff6 = sorted(f for f in set(hr) | set(st["h6"]) if hr.get(f) != st["h6"].get(f))
        sim_same = hr.get(m) is not None and hr.get(m) == st["h4"].get(m)
        c = {"pass": st["pass"], "decks_same": not diff6, "sim_input_same": sim_same, "diff_files": diff6[:30]}
        a6, a4 = os.path.join(STATE, "o6"), os.path.join(STATE, "o4")
        if diff6:   # 사람이 읽을 크기: 두 번째 score 대비 덱 편성·순위가 얼마나 다른가
            c["lineups_changed"] = len(lineups(_load(os.path.join(a6, "deck_picks.json"))) ^ lineups(_load(os.path.join(ROOT, "data", "deck_picks.json")))) // 2
            rm = rank_moves(_load(os.path.join(a6, "metrics.json")), _load(os.path.join(ROOT, m)), top=5)
            c["rank_moved_vs_second_score"] = rm and {k: rm[k] for k in ("moved", "mean_abs", "top")}
        if not sim_same:
            rm = rank_moves(_load(os.path.join(a4, "metrics.json")), _load(os.path.join(ROOT, m)), top=5)
            c["rank_moved_vs_first_score"] = rm and {k: rm[k] for k in ("moved", "mean_abs", "top")}
        st["conv"].append(c)
        ok = not diff6 and sim_same
        print(f"[run] 수렴 확인 {st['pass']}번째 차례: " + ("같음 (고정점)" if ok else
              f"다름 (덱 편성 쪽 {'같음' if not diff6 else f'{len(diff6)}개 파일'}, 시뮬 입력 {'같음' if sim_same else '다름'})"), flush=True)
        if ok or st["pass"] >= st["passes_max"]:
            st["converged"] = ok
            load_ckpt()   # 확인용 score 가 쓴 것을 지우고 score --feedback 직후로
            if not ok:
                print(f"[run] 경고: {st['passes_max']}번 돌려도 덱 편성이 수렴하지 않음 (실행 기록 checks.converged = 거짓, 게시 막힘). --passes 를 늘려 보세요.", flush=True)
            return []
        # R 은 다음 차례의 첫 score 와 같은 입력(이번 sim·md_swap·gift_sim)으로 돈 것이라, 그대로 다음 차례의 첫 score 출력으로 쓴다
        st["pass"] += 1
        st["h4"], st["nscore"] = hr, 1
        keep_copy(("metrics.json",), "o4")
        return [list(SIM), list(SCORE), list(GIFTSIM), list(FEEDBACK)]

    k = start
    while True:
        if st.get("check_pending"):
            extra = converge()
            st["check_pending"] = False
            if extra:
                st["plan"][k:k] = extra
            save_ckpt()
            write_state(st)
        if k >= len(st["plan"]):
            break
        s = st["plan"][k]
        h = do_step(s, f"{k + 1}/{len(st['plan'])} {' '.join(s)}" + (f" ({st['pass']}번째 차례)" if st["pass"] > 1 and s in (SIM, SCORE, GIFTSIM, FEEDBACK) else ""))
        if s == SCORE:
            if st["nscore"] == 0:
                st["h4"] = h
                keep_copy(("metrics.json",), "o4")
            else:
                st["h6"] = h
                keep_copy(("metrics.json", "deck_picks.json"), "o6")
            st["nscore"] += 1
        save_ckpt()
        st["done"] = k
        if s == FEEDBACK and conv_on:
            st["check_pending"] = True
        write_state(st)
        k += 1

    checks = {}
    if conv_on:
        checks["converged"] = {"ok": bool(st.get("converged")), "passes": st["pass"], "detail": st["conv"]}
    if "--no-tests" in sys.argv:
        checks["tests"] = {"ok": False, "skipped": "--no-tests"}
    else:
        print("[run] 빠른 검증: python -m pytest tests ...", flush=True)
        checks["tests"] = run_tests(procs)
        t = checks["tests"]
        print(f"[run] 빠른 검증: {t.get('summary') or t.get('skipped')}" + ("" if t.get("ok") is not False else "  [실패: sources/run_state/tests.log]"), flush=True)
    mon.stop.set()
    st["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    st["total_sec"] = round(time.time() - t_all, 1)
    changes = changes_since("start")
    json.dump(changes, open(os.path.join(STATE, "changes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    import platform
    man = {"schema": 1, "started": st["started"], "finished": st["finished"], "total_sec": st["total_sec"],
           "code": RI.code_info(ROOT), "sources": RI.sources_info(ROOT), "source_mode": st.get("source_mode", mode),
           "env": {"python": sys.version.split()[0], "implementation": platform.python_implementation(), "platform": platform.platform(),
                   "cpus": ncpu, "procs": procs, "hashseed": env["PYTHONHASHSEED"], "trials_x": trials_x},
           "start_state": st.get("start_state"), "passes": st["pass"],
           "steps": [{k_: r[k_] for k_ in ("step", "pass", "sec", "procs")} for r in st["log"] if r["rc"] == 0],
           "checks": checks, "changes": changes}
    man["ok"] = all(v.get("ok") is not False for v in checks.values()) and all(v["match"] for v in man["sources"].values())
    man["outputs"] = RI.output_hashes(ROOT)
    RI.write(man)
    st["ok"] = man["ok"]
    write_state(st)
    if mon.rows:
        with open(os.path.join(STATE, "cpu.csv"), "w", encoding="utf-8") as f:
            f.write("sec,busy_cores,mem_gb\n" + "".join(f"{a},{b},{c}\n" for a, b, c in mon.rows))
        avg = sum(x[1] for x in mon.rows) / len(mon.rows)
        print(f"[run] 전체 {st['total_sec']:.0f}초, 평균 {avg:.1f}/{ncpu}코어 바쁨 ({100 * avg / ncpu:.0f}%), 메모리 최대 {max(x[2] for x in mon.rows):.1f}GB")
        print("[run] 코어 사용률:", timeline(mon.rows, ncpu))
    with open(os.path.join(STATE, "report.json"), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    ci = changes.get("identities")
    if ci:
        print(f"[run] 시작 대비: 인격 종합 순위 바뀐 {ci['moved']}/{ci['count']}명 (평균 {ci['mean_abs']}칸, 등급 {ci.get('tier_changed', 0)}명)"
              + (f", 덱 편성 새로 {changes['decks']['new_lineups']}개" if changes.get("decks") else ""))
    print("[run] 판정: " + ("통과. data 를 커밋·게시해도 됩니다." if man["ok"] else
                           "통과 못 함 (data/run_manifest.json checks). 확인 전에는 게시가 막힙니다 (python pipeline/site.py)."))
    print("완료. 결과는 data/ 와 viewer/ 에 있고, 실행 기록은 data/run_manifest.json 입니다.")


if __name__ == "__main__":
    main()
