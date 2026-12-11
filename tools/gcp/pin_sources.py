"""이어 돌릴 때 원본 저장소를 멈춘 실행과 같은 커밋으로 맞춘다 (2026-12-11, 32코어 준비).

새 VM 에서 이어 갈 때(앞 VM 이 스팟 중단으로 지워짐) sources/ 가 없거나, fetch.py 가 그사이 올라온 최신 커밋을 받으면
앞 단계와 뒤 단계가 다른 원본으로 계산된다. 중간 저장(sources/run_state/ckpt/data/sources.json)에 적힌 커밋으로 되돌린다.
사용: python tools/gcp/pin_sources.py   (저장소 최상위에서. 중간 저장이 없거나 fetch 전에 멈췄으면 아무것도 안 함)
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=dict(os.environ, GIT_LFS_SKIP_SMUDGE="1"))


def main():
    st_p = os.path.join(ROOT, "sources", "run_state", "state.json")
    ck_p = os.path.join(ROOT, "sources", "run_state", "ckpt", "data", "sources.json")
    if not os.path.exists(st_p) or not os.path.exists(ck_p):
        print("[pin] 중간 저장 없음: 그대로")
        return
    st = json.load(open(st_p, encoding="utf-8"))
    if ["fetch.py"] in st["steps"] and st["done"] < st["steps"].index(["fetch.py"]):
        print("[pin] fetch 전에 멈춤: 이어 갈 때 fetch 가 최신을 받음")
        return
    want = json.load(open(ck_p, encoding="utf-8"))
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    if not all(os.path.isdir(os.path.join(ROOT, s["dir"], ".git")) for s in cfg["sources"].values()):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "pipeline", "fetch.py")], cwd=ROOT)
        if r.returncode:
            sys.exit("[pin] 원본 내려받기 실패")
        # fetch.py 가 data/sources.json 을 새로 썼지만 run.py --resume 이 ckpt 로 되돌린다
    for name, s in cfg["sources"].items():
        c = (want.get(name) or {}).get("commit")
        d = os.path.join(ROOT, s["dir"])
        if not c:
            continue
        cur = git(["rev-parse", "HEAD"], d).stdout.strip()
        if cur == c:
            print(f"[pin] {name}: {c[:10]} 그대로")
            continue
        r = git(["fetch", "--depth", "1", "origin", c], d)
        if r.returncode or git(["reset", "--hard", "FETCH_HEAD"], d).returncode:
            sys.exit(f"[pin] {name}: 커밋 {c[:10]} 을 못 받음 ({r.stderr.strip()[:200]}). 처음부터 다시 돌려야 합니다.")
        print(f"[pin] {name}: {cur[:10]} -> {c[:10]}")


if __name__ == "__main__":
    main()
