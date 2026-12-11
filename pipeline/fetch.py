"""원본 데이터 저장소를 내려받거나 최신으로 갱신한다.

사용: python pipeline/fetch.py
게임 패치 후 다시 실행하면 최신 커밋으로 갱신된다.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd, cwd=None):
    env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)}\n{r.stderr.strip()}")
    return r.stdout.strip()


def sync(src):
    path = os.path.join(ROOT, src["dir"])
    if not os.path.isdir(os.path.join(path, ".git")):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", src["repo"], path])
        run(["git", "sparse-checkout", "set", *src["sparse"]], cwd=path)
    else:
        branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=path)
        run(["git", "fetch", "--depth", "1", "origin", branch], cwd=path)
        run(["git", "reset", "--hard", "FETCH_HEAD"], cwd=path)
    return {
        "repo": src["repo"],
        "commit": run(["git", "rev-parse", "HEAD"], cwd=path),
        "commit_date": run(["git", "log", "-1", "--format=%cI"], cwd=path),
    }


def main():
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    out = {}
    for name, src in cfg["sources"].items():
        print(f"[fetch] {name}: {src['repo']}")
        out[name] = sync(src)
        print(f"        {out[name]['commit'][:10]} ({out[name]['commit_date']})")
    # 원본에 아직 없는 새 항목을 손으로 넣은 파일 (pipeline/build.py 가 원본에 그 id 가 없을 때만 씀)
    man = sorted(f for f in os.listdir(os.path.join(ROOT, "manual", "static")) if f.endswith(".json")) \
        if os.path.isdir(os.path.join(ROOT, "manual", "static")) else []
    if man:
        out["manual"] = {"paths": [f"manual/static/{f}" for f in man],
                         "note": "원본에 없는 새 인격·E.G.O·기프트 데이터를 팬 사이트 연심 저장소(12/10 게임 데이터)에서 손으로 옮김. 원본에 같은 id 가 생기면 원본이 쓰임"}
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "data", "sources.json"), "w", encoding="utf-8"), indent=2)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"[fetch] 실패: {e}", file=sys.stderr)
        sys.exit(1)
