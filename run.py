"""전체 파이프라인 실행: 원본 갱신 -> 정규화 -> 지표와 순위 계산.

사용: python run.py            (원본을 최신으로 갱신한 뒤 전부 다시 계산)
      python run.py --no-fetch (내려받은 원본 그대로 다시 계산)
      python run.py --no-craft-sync (도상구축 동기화 1~3단계 재계산을 건너뛰고 지난 data/craft_sync.json 을 씀. 약 7분 절약)
2026-12-11 (32코어 준비) 더한 것:
      --procs N      작업자 수 (기본: 환경 변수 LIMBUS_PROCS, 없으면 CPU 수). 모든 단계와 craft_sync 의 동기화 단계 계산에 물려줌
      --resume       멈춘 실행(스팟 VM 중단, 끈 컴퓨터, 실패)을 이어 감: 마지막으로 끝난 단계 직후의 data/·viewer/*.json 을 되돌려 놓고 다음 단계부터
      --force        --resume 때 코드·설정이 멈춘 실행과 달라도 이어 감 (기본은 거절: 섞인 결과를 막으려고)
      --retries K    단계가 실패하면 그 단계 직전 상태로 되돌려 작업자 수를 반으로 줄여 다시 (기본 1번)
      --trials-x X   시뮬 시행 수 배수 (기본 1 = 지금과 같은 결과). 2 이상은 결과가 조금 달라지는 무거운 계산
기록: sources/run_state/ 에 state.json(진행), ckpt/(마지막으로 끝난 단계 직후 data/·viewer/*.json), report.json·cpu.csv(단계별 시간·코어 사용률).
같은 코드·같은 시작 데이터면 작업자 수와 상관없이 결과가 같다 (PYTHONHASHSEED 를 0 으로 고정, 안 정해져 있을 때).
"""
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(ROOT, "sources", "run_state")
# score.py 를 sim.py 뒤에 한 번 더: 시뮬레이션 값을 점수에 섞고, 덱 시너지로 편성을 고른다(data/deck_picks.json).
# 그다음 --feedback 으로 한 번 더: 그 편성의 순위로 인격의 결속·소속 가중을 다시 계산한다 (편성은 그대로, 순위만 다시).
# pending.py 는 원본에 아직 없는 새 E.G.O·기프트를 탐색기에 '?' 행으로 더한다 (점수 밖, 2026-12-10).
# giftsim.py 는 두 번째 score.py 가 고른 편성과 기프트 묶음으로 기프트 있음/없음을 시뮬하고, --feedback 이 그 값을 거울 던전 점수에 넣는다.
# --team solo 두 단계 (2026-12-12 사용자 "혼자 기준이랑 쓸만한 아군 기준 따로 잡아서 점수 보는게 맞겠지 탭 나눠봐"): 위 단계는 '쓸만한 아군' 기준
# (같은 소속 A 티어 이상만 아군, pipeline/team.py). 소속 아군 없이 시뮬을 한 번 더 돌려 data/sim_solo.json 을 만들고, 그 값으로 인격 점수만 다시 매겨
# viewer/metrics_solo.json (탐색기 인격 탭의 '혼자 기준') 에 쓴다. 다른 출력은 건드리지 않는다. 기프트 시뮬 몫은 쓸만한 아군 기준 값을 그대로 쓴다.
STEPS = [["fetch.py"], ["build.py"], ["gifts.py"], ["score.py"], ["sim.py"], ["score.py"], ["giftsim.py"], ["score.py", "--feedback"],
         ["sim.py", "--team", "solo"], ["score.py", "--feedback", "--team", "solo"],
         ["audit.py"], ["craft_sync.py"], ["craft.py"], ["flow.py"], ["guide.py"], ["pending.py"]]
# craft_sync.py: 동기화 1~3단계로 build -> score -> sim -> score 를 따로 돌려 도상구축 단계별 점수를 만든다 (craft.py 가 씀).


def arg(name, default=None, cast=str):
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 >= len(sys.argv):
            sys.exit(f"{name} 뒤에 값이 필요합니다.")
        return cast(sys.argv[i + 1])
    return default


def fingerprint(steps, trials_x):
    """코드·설정·손 입력의 지문. --resume 때 멈춘 실행과 같은 계산인지 본다."""
    h = hashlib.sha256()
    h.update(json.dumps([steps, trials_x]).encode())
    for top in ("pipeline", "manual"):
        for d, ds, fs in os.walk(os.path.join(ROOT, top)):
            ds[:] = sorted(x for x in ds if x != "__pycache__")
            for f in sorted(fs):
                if f.endswith((".pyc", ".tmp")):
                    continue
                p = os.path.join(d, f)
                h.update(os.path.relpath(p, ROOT).replace(os.sep, "/").encode())
                h.update(open(p, "rb").read())
    h.update(open(os.path.join(ROOT, "config.json"), "rb").read())
    return h.hexdigest()[:16]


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


def main():
    if sys.version_info < (3, 12):
        sys.exit(f"파이썬 3.12 이상이 필요합니다 (지금 {sys.version.split()[0]}). sim.py 가 3.12 의 f-문자열 문법을 씁니다. "
                 "데비안 12 기본 python3 은 3.11 이라 안 됨: 우분투 24.04 나 데비안 13 을 쓰세요.")
    steps = [list(s) for s in STEPS]
    if "--no-fetch" in sys.argv:
        steps.remove(["fetch.py"])
    if "--no-craft-sync" in sys.argv:
        steps.remove(["craft_sync.py"])
    procs = arg("--procs", None, int) or int(os.environ.get("LIMBUS_PROCS") or os.environ.get("SIM_PROCS") or os.cpu_count() or 1)
    retries = arg("--retries", 1, int)
    trials_x = arg("--trials-x", float(os.environ.get("LIMBUS_TRIALS_X") or 1), float)
    os.makedirs(STATE, exist_ok=True)
    fp = fingerprint(steps, trials_x)
    start = 0
    if "--resume" in sys.argv:
        try:
            st = json.load(open(os.path.join(STATE, "state.json"), encoding="utf-8"))
        except (OSError, ValueError):
            sys.exit("이어 갈 실행 기록(sources/run_state/state.json)이 없습니다. --resume 없이 돌려 주세요.")
        if st.get("finished"):
            sys.exit("마지막 실행은 이미 끝났습니다. 다시 계산하려면 --resume 없이 돌려 주세요.")
        if (st["fingerprint"] != fp or st["steps"] != steps) and "--force" not in sys.argv:
            sys.exit("멈춘 실행과 코드·설정·단계가 다릅니다 (섞인 결과가 됨). 처음부터 다시 돌리거나, 알고 하는 것이면 --resume --force.")
        start = st["done"] + 1
        load_ckpt()
        print(f"[run] 이어 감: {start}/{len(steps)} 단계 끝난 상태로 되돌림 -> {' '.join(steps[start]) if start < len(steps) else '끝'}", flush=True)
    else:
        st = {"fingerprint": fp, "steps": steps, "done": -1, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "procs": procs,
              "trials_x": trials_x, "log": []}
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
    print(f"[run] 작업자 {procs}개 (CPU {ncpu}개), 시행 수 x{trials_x:g}, 단계 {len(steps) - start}개", flush=True)
    t_all = time.time()
    for k in range(start, len(steps)):
        s = steps[k]
        n_try, p_now = 0, procs
        while True:
            env["LIMBUS_PROCS"] = str(p_now)
            t0 = time.time()
            rc = run_step(s, env)
            t1 = time.time()
            util, mem = mon.span(t0, t1)
            rec = {"step": " ".join(s), "rc": rc, "sec": round(t1 - t0, 1), "procs": p_now, "busy_cores": util, "peak_mem_gb": mem}
            st["log"].append(rec)
            print(f"[run] {k + 1}/{len(steps)} {' '.join(s)}: {t1 - t0:.1f}초" + (f", 평균 {util:.1f}코어 바쁨" if util is not None else "")
                  + (f", 메모리 최대 {mem:.1f}GB" if mem is not None else "") + ("" if rc == 0 else f"  [실패 rc={rc}]"), flush=True)
            if rc == 0:
                break
            if n_try >= retries:
                write_state(st)
                sys.exit(f"{' '.join(s)} 단계에서 중단되었습니다. 원인을 고친 뒤 python run.py --resume (코드를 고쳤으면 --resume --force).")
            n_try += 1
            p_now = max(1, p_now // 2)
            load_ckpt()   # 실패한 단계가 반쯤 쓴 파일을 지우고 그 단계 직전 상태로
            print(f"[run] 다시 시도 {n_try}/{retries}: 작업자 {p_now}개로 (메모리 부족이면 이걸로 지나감)", flush=True)
        save_ckpt()
        st["done"] = k
        write_state(st)
    mon.stop.set()
    st["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    st["total_sec"] = round(time.time() - t_all, 1)
    write_state(st)
    if mon.rows:
        with open(os.path.join(STATE, "cpu.csv"), "w", encoding="utf-8") as f:
            f.write("sec,busy_cores,mem_gb\n" + "".join(f"{a},{b},{c}\n" for a, b, c in mon.rows))
        avg = sum(x[1] for x in mon.rows) / len(mon.rows)
        print(f"[run] 전체 {st['total_sec']:.0f}초, 평균 {avg:.1f}/{ncpu}코어 바쁨 ({100 * avg / ncpu:.0f}%), 메모리 최대 {max(x[2] for x in mon.rows):.1f}GB")
        print("[run] 코어 사용률:", timeline(mon.rows, ncpu))
    with open(os.path.join(STATE, "report.json"), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    print("완료. 결과는 data/ 와 viewer/ 에 있습니다.")


if __name__ == "__main__":
    main()
