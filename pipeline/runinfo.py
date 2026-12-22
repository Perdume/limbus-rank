"""실행 기록 data/run_manifest.json: 어느 코드·원본·환경으로 만든 data 인지 (2026-12-22, 사용자 "더 빠르고 확실하게 재계산").

run.py 가 전체 실행 끝에 쓰고, site.py 가 게시 전에 check() 로 확인한다.
- code_hash: 계산에 들어가는 코드·손 입력의 지문 (pipeline/, manual/, config.json, data/gift_review.jsonl). 커밋이 아니라 내용이라
  코드 고침과 재계산을 한 커밋에 넣어도 "이 data 는 이 코드로 만든 것"을 확인할 수 있다.
- sources: 원본 저장소의 실제 커밋과 data/sources.json 에 적힌 커밋.
- outputs: data/ 아래 파일(이 기록 빼고)과 viewer/*.json 의 sha256 앞 16자. 실행 뒤 손으로 바꾸거나 일부만 다시 돌리면 어긋난다.
- checks: 덱 편성 수렴, 빠른 검증(pytest) 결과. ok 가 거짓이면 게시를 막는다.
"""
import hashlib
import json
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join("data", "run_manifest.json")
CODE_DIRS = ("pipeline", "manual")
CODE_FILES = ("config.json", os.path.join("data", "gift_review.jsonl"))   # gift_review.jsonl: 사람이 기프트를 읽고 매긴 값 (입력, 어느 단계도 안 씀)


def _rel(p, root):
    return os.path.relpath(p, root).replace(os.sep, "/")


def code_files(root=ROOT):
    out = []
    for top in CODE_DIRS:
        for d, ds, fs in os.walk(os.path.join(root, top)):
            ds[:] = sorted(x for x in ds if x != "__pycache__")
            out += [os.path.join(d, f) for f in sorted(fs) if not f.endswith((".pyc", ".tmp"))]
    out += [os.path.join(root, f) for f in CODE_FILES if os.path.exists(os.path.join(root, f))]
    return out


def code_hash(root=ROOT):
    """계산 코드·설정·손 입력 내용의 지문 (경로 + 내용)."""
    h = hashlib.sha256()
    for p in code_files(root):
        h.update(_rel(p, root).encode())
        with open(p, "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:16]


def file_hash(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def output_files(root=ROOT):
    """기록 대상 산출물: data/ 아래 모든 파일(실행 기록 자신 빼고) + viewer/*.json. 경로는 / 로."""
    out = []
    for d, ds, fs in os.walk(os.path.join(root, "data")):
        ds.sort()
        out += [os.path.join(d, f) for f in sorted(fs)]
    v = os.path.join(root, "viewer")
    if os.path.isdir(v):
        out += [os.path.join(v, f) for f in sorted(os.listdir(v)) if f.endswith(".json")]
    skip = os.path.join(root, MANIFEST)
    return [p for p in out if p != skip]


def output_hashes(root=ROOT):
    return {_rel(p, root): file_hash(p) for p in output_files(root)}


def combined(hashes):
    """파일별 해시 묶음 하나의 지문 (시작 상태 기록용)."""
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:16]


def stat_snapshot(root=ROOT):
    """단계가 쓴 파일을 찾으려고: {경로: (mtime_ns, 크기)}."""
    out = {}
    for p in output_files(root):
        try:
            s = os.stat(p)
        except OSError:
            continue
        out[_rel(p, root)] = (s.st_mtime_ns, s.st_size)
    return out


def written_hashes(before, root=ROOT):
    """before(stat_snapshot) 뒤에 새로 생기거나 다시 쓴 파일의 해시."""
    out = {}
    for rel, st in stat_snapshot(root).items():
        if before.get(rel) != st:
            out[rel] = file_hash(os.path.join(root, rel))
    return out


def _git(args, cwd):
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


CODE_INFO = os.path.join("sources", "code_info.json")   # 깃 없이 코드 묶음으로 돌 때(GCP VM) 묶은 쪽이 적어 둔 커밋 (tools/gcp/remote_run.sh)


def code_info(root=ROOT):
    """저장소 커밋과, 그 커밋에서 바뀐(커밋 안 된) 계산 코드 파일."""
    head = _git(["rev-parse", "HEAD"], root)
    if not head and os.path.exists(os.path.join(root, CODE_INFO)):
        info = json.load(open(os.path.join(root, CODE_INFO), encoding="utf-8"))
        return {"commit": info.get("commit"), "branch": info.get("branch"), "uncommitted": info.get("uncommitted"),
                "code_hash": code_hash(root), "packed_code_hash": info.get("code_hash")}
    dirty = None
    if head:
        st = _git(["status", "--porcelain", "--", *CODE_DIRS, *CODE_FILES, "run.py"], root)
        dirty = sorted(line[3:] for line in (st or "").splitlines() if line.strip())
    return {"commit": head, "branch": _git(["rev-parse", "--abbrev-ref", "HEAD"], root) if head else None,
            "uncommitted": dirty, "code_hash": code_hash(root)}


def sources_info(root=ROOT):
    """config.json 의 원본마다 실제 커밋(sources/ 의 HEAD)과 data/sources.json 에 적힌 커밋."""
    try:
        cfg = json.load(open(os.path.join(root, "config.json"), encoding="utf-8")).get("sources") or {}
    except (OSError, ValueError):
        cfg = {}
    try:
        rec = json.load(open(os.path.join(root, "data", "sources.json"), encoding="utf-8"))
    except (OSError, ValueError):
        rec = {}
    out = {}
    for name, s in cfg.items():
        actual = _git(["rev-parse", "HEAD"], os.path.join(root, s["dir"])) if os.path.isdir(os.path.join(root, s["dir"], ".git")) else None
        want = (rec.get(name) or {}).get("commit")
        out[name] = {"commit": actual, "recorded": want, "match": bool(actual) and actual == want}
    return out


def load(root=ROOT):
    p = os.path.join(root, MANIFEST)
    if not os.path.exists(p):
        return None
    return json.load(open(p, encoding="utf-8"))


def write(man, root=ROOT):
    p = os.path.join(root, MANIFEST)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, p)


def check(root=ROOT, man=None):
    """게시해도 되는지: 문제 목록 (빈 목록이면 됨)."""
    man = man if man is not None else load(root)
    if not man:
        return ["실행 기록(data/run_manifest.json)이 없습니다: python run.py 로 전체를 다시 계산해 주세요."]
    bad = []
    if not man.get("ok"):
        why = [k for k, v in (man.get("checks") or {}).items() if isinstance(v, dict) and v.get("ok") is False]
        bad.append("실행 끝 검사가 통과하지 못했습니다" + (f" ({', '.join(why)})" if why else "") + ".")
    now = output_hashes(root)
    rec = man.get("outputs") or {}
    changed = sorted(k for k in set(now) | set(rec) if now.get(k) != rec.get(k))
    if changed:
        bad.append(f"실행 뒤 data·viewer 파일 {len(changed)}개가 바뀌었습니다 (예: {', '.join(changed[:5])}). 일부만 다시 돌렸거나 손으로 고친 data 입니다.")
    ch = code_hash(root)
    if (man.get("code") or {}).get("code_hash") != ch:
        bad.append("지금 코드·설정이 이 data 를 만든 코드와 다릅니다 (code_hash). 고친 코드로 다시 계산해 주세요.")
    src = sources_info(root)
    for name, s in (man.get("sources") or {}).items():
        if not s.get("match"):
            bad.append(f"원본 {name} 이 실행 때 data/sources.json 과 달랐습니다.")
        cur = (src.get(name) or {}).get("recorded")
        if cur and s.get("recorded") and cur != s["recorded"]:
            bad.append(f"data/sources.json 의 {name} 커밋이 실행 기록과 다릅니다.")
    return bad
