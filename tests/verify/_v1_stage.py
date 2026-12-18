"""V1 파이프라인 단계 재현 검증 공용: 저장소 사본(공유 data/ 를 건드리지 않음)에서 단계 하나를 돌리고 커밋된 결과와 바이트 비교.

사본 = 저장소에서 .git·sources 를 뺀 복사 + sources 는 원본에 심볼릭 링크 (작업 규칙). 사본 위치는 LIMBUS_V1_REPO (기본 /tmp/v1_repo).
reset() 이 사본의 data/·viewer/ 를 커밋된 값(공유 저장소 작업 트리)으로 되돌린다.
"""
import filecmp
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
COPY = os.environ.get("LIMBUS_V1_REPO", "/tmp/v1_repo")
OUTS = ("data", "viewer")


def _ignore(d, names):
    return [n for n in names if n in (".git", "sources", "__pycache__", "_site", ".pytest_cache")]


def make_copy(dst=COPY):
    """사본을 (다시) 만든다. pipeline·config·manual 은 늘 원본 최신으로."""
    if not os.path.isdir(dst):
        shutil.copytree(ROOT, dst, ignore=_ignore, symlinks=True)
    else:
        for sub in ("pipeline", "manual", "data", "viewer"):
            shutil.rmtree(os.path.join(dst, sub), ignore_errors=True)
            shutil.copytree(os.path.join(ROOT, sub), os.path.join(dst, sub), ignore=_ignore)
        for f in ("config.json", "run.py"):
            shutil.copy2(os.path.join(ROOT, f), os.path.join(dst, f))
    link = os.path.join(dst, "sources")
    if not os.path.lexists(link):
        os.symlink(os.path.join(ROOT, "sources"), link)
    return dst


def reset(dst=COPY):
    for sub in OUTS:
        shutil.rmtree(os.path.join(dst, sub), ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, sub), os.path.join(dst, sub), ignore=_ignore)


def run_stage(script, *args, dst=COPY, hashseed=None, timeout=900, env_extra=None):
    env = dict(os.environ)
    env["SIM_PROCS"] = env.get("SIM_PROCS", "1")
    if hashseed is not None:
        env["PYTHONHASHSEED"] = str(hashseed)
    env.update(env_extra or {})
    r = subprocess.run([sys.executable, os.path.join(dst, "pipeline", script), *args], cwd=dst, env=env,
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"{script} 실패: {r.stderr[-3000:]}")
    return r.stdout


def changed(dst=COPY, subs=OUTS):
    """사본의 data/·viewer/ 중 원본(커밋된 작업 트리)과 바이트가 다른 파일 (상대 경로 목록)."""
    out = []
    for sub in subs:
        a, b = os.path.join(dst, sub), os.path.join(ROOT, sub)
        for dp, _, fs in os.walk(a):
            for f in fs:
                pa = os.path.join(dp, f)
                rel = os.path.relpath(pa, dst)
                pb = os.path.join(ROOT, rel)
                if not os.path.exists(pb) or not filecmp.cmp(pa, pb, shallow=False):
                    out.append(rel)
    return sorted(out)


def git_show(rev, path):
    """원본 저장소의 이전 커밋 파일 내용 (bytes)."""
    return subprocess.run(["git", "-C", ROOT, "show", f"{rev}:{path}"], capture_output=True, check=True).stdout
