"""원본 데이터 저장소를 내려받거나 최신으로 갱신한다.

사용: python pipeline/fetch.py        최신 커밋으로 갱신하고 data/sources.json 에 그 커밋을 적는다 (게임 패치 뒤)
      python pipeline/fetch.py --pin  data/sources.json 에 적힌 커밋으로 맞춘다 (없으면 내려받음). data/sources.json 은 그대로
2026-12-22: run.py 는 --pin 이 기본이다. 코드 고침과 원본 갱신이 한 결과에 섞이지 않게, 원본 갱신은 run.py --update-sources 로 따로.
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


def sync(src, pin=None):
    """원본 저장소 하나를 받는다. pin 이 있으면 그 커밋으로 (얕게 그 커밋만 받아 맞춤), 없으면 최신으로."""
    path = os.path.join(ROOT, src["dir"])
    if not os.path.isdir(os.path.join(path, ".git")):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", src["repo"], path])
        run(["git", "sparse-checkout", "set", *src["sparse"]], cwd=path)
    if pin:
        if run(["git", "rev-parse", "HEAD"], cwd=path) != pin:
            run(["git", "fetch", "--depth", "1", "origin", pin], cwd=path)
            run(["git", "reset", "--hard", "FETCH_HEAD"], cwd=path)
        got = run(["git", "rev-parse", "HEAD"], cwd=path)
        if got != pin:
            raise RuntimeError(f"{src['dir']}: 고정 커밋 {pin[:10]} 으로 못 맞춤 (지금 {got[:10]})")
    else:
        branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=path)
        run(["git", "fetch", "--depth", "1", "origin", branch], cwd=path)
        run(["git", "reset", "--hard", "FETCH_HEAD"], cwd=path)
    return {
        "repo": src["repo"],
        "commit": run(["git", "rev-parse", "HEAD"], cwd=path),
        "commit_date": run(["git", "log", "-1", "--format=%cI"], cwd=path),
    }


def pin_main(cfg):
    """data/sources.json 의 커밋으로 sources/ 를 맞춘다. 파일은 바꾸지 않는다 (기록 = 실제 원본)."""
    p = os.path.join(ROOT, "data", "sources.json")
    if not os.path.exists(p):
        sys.exit("[fetch] data/sources.json 이 없어 고정할 커밋을 모릅니다. 처음이면 python run.py --update-sources")
    want = json.load(open(p, encoding="utf-8"))
    for name, src in cfg["sources"].items():
        c = (want.get(name) or {}).get("commit")
        if not c:
            sys.exit(f"[fetch] data/sources.json 에 {name} 커밋이 없습니다. python run.py --update-sources 로 새로 적어 주세요.")
        sync(src, pin=c)
        print(f"[fetch] {name}: {c[:10]} 고정 ({(want[name].get('commit_date') or '')[:10]})")


def main():
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    if "--pin" in sys.argv:
        return pin_main(cfg)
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
