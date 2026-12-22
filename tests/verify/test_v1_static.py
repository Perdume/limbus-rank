"""V1 결정성·재현성 (코드 정적 검사): 플랫폼·파일 시스템·로캘에 따라 결과가 바뀔 여지를 코드에서 찾는다 (2026-12-18 검증).

- 디렉터리 나열(glob·listdir·scandir·walk)을 sorted() 없이 쓰는 곳: 알려진 곳은 아래 KNOWN 에 까닭과 함께 (새로 생기면 실패).
- open() 을 텍스트 모드로 encoding 없이: Windows(cp949) 와 리눅스(UTF-8) 에서 쓰는 바이트가 달라진다.
- 시뮬 난수: random.Random(seed) 외의 전역 random·time·hash() 기반 씨앗이 없다 (mech 의 정수 튜플 hash 는 예외로 따로 확인).
"""
import ast
import glob
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY = sorted(glob.glob(os.path.join(ROOT, "pipeline", "*.py")) + glob.glob(os.path.join(ROOT, "pipeline", "mech", "*.py")))
LIST_FUNCS = {("glob", "glob"), ("glob", "iglob"), ("os", "listdir"), ("os", "scandir"), ("os", "walk")}

# 정렬 없는 나열 중 확인한 곳 (파일:줄 머리 문자열 -> 까닭). 줄 번호 대신 줄 내용 일부로 찾아 코드가 움직여도 덜 깨진다.
KNOWN = {
    ("craft_sim.py", "enemy"): "같은 id 가 여러 파일에 있으나(enemy 10개·part 5개) 지금 적 세트에 안 쓰여 결과 같음 (test_craft_enemy_pool_file_order)",
    ("craft_sim.py", "abnormality-part"): "위와 같음",
    ("gifts.py", "mirrordungeon-theme-floor"): "themes 순서가 파일 순서를 따름 (test_gifts_reverse_file_order_same 가 xfail 로 기록)",
    ("site.py", "listdir(src)"): "json 복사만 (순서 무관)",
    ("runinfo.py", "os.walk(os.path.join(root, top))"): "실행 기록 코드 지문: 하위 폴더(ds[:] = sorted)와 파일(sorted(fs))을 정렬해서 씀",
    ("runinfo.py", 'os.walk(os.path.join(root, "data"))'): "실행 기록 출력 해시: ds.sort()·sorted(fs), 결과는 경로 키 사전",
}


def _calls(path):
    src = open(path, encoding="utf-8").read()
    lines = src.split("\n")
    tree = ast.parse(src)
    parents = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parents[c] = n
    return tree, lines, parents


def _sorted_wrapped(node, parents):
    """호출이 sorted(...) 안에 (생성식·리스트 내포를 거쳐도) 들어 있는가."""
    p = parents.get(node)
    while p is not None and not isinstance(p, (ast.stmt,)):
        if isinstance(p, ast.Call) and isinstance(p.func, ast.Name) and p.func.id in ("sorted", "set", "frozenset", "len", "any", "all"):
            return True
        p = parents.get(p)
    return False


def unsorted_listings():
    out = []
    for path in PY:
        tree, lines, parents = _calls(path)
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                    and (n.func.value.id, n.func.attr) in LIST_FUNCS and not _sorted_wrapped(n, parents):
                out.append((os.path.relpath(path, os.path.join(ROOT, "pipeline")), n.lineno, lines[n.lineno - 1].strip()))
    return out


def test_unsorted_dir_listing_known_only():
    """정렬 없는 디렉터리 나열은 확인한 곳(KNOWN)뿐이다. 새로 생기면 Linux/Windows 사이 파일 순서 차이(PR #64 류)가 결과에 들어갈 수 있다."""
    new = [(f, ln, t) for f, ln, t in unsorted_listings() if not any(f == kf and kt in t for kf, kt in KNOWN)]
    assert new == [], new


def text_open_without_encoding():
    out = []
    for path in PY:
        tree, lines, _ = _calls(path)
        for n in ast.walk(tree):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open"):
                continue
            mode = n.args[1].value if len(n.args) > 1 and isinstance(n.args[1], ast.Constant) else \
                next((k.value.value for k in n.keywords if k.arg == "mode" and isinstance(k.value, ast.Constant)), "r")
            if "b" in str(mode) or any(k.arg == "encoding" for k in n.keywords) or len(n.args) > 3:
                continue
            out.append((os.path.relpath(path, os.path.join(ROOT, "pipeline")), n.lineno, str(mode), lines[n.lineno - 1].strip()))
    return out


@pytest.mark.xfail(strict=True, reason="발견: sim.py main 이 sim_ally_supply.json(한글 키 '신속'·'방어 레벨 증가')을 "
                                       "open(…, 'w') encoding 없이 ensure_ascii=False 로 씀 → Windows(cp949)에서 cp949 바이트로 저장, "
                                       "giftsim.load 는 utf-8 로 읽어 깨짐. sim_team_supply/neg.json 도 같은 꼴(지금은 ASCII 키)")
def test_json_writes_have_encoding():
    """한글이 들어갈 수 있는 data/*.json 쓰기는 encoding='utf-8' 을 준다 (로그·빈 파일 쓰기는 제외)."""
    bad = [x for x in text_open_without_encoding() if "json" in x[3]]
    assert bad == [], bad


def test_ally_supply_has_non_ascii():
    """위 발견의 근거: 커밋된 sim_ally_supply.json 에 ASCII 밖 글자가 있다 (인코딩이 결과 바이트를 바꾼다)."""
    raw = open(os.path.join(ROOT, "data", "sim_ally_supply.json"), "rb").read()
    assert any(b > 127 for b in raw)


# 시간을 재기만 하는 파일: par.py (PR #63) 는 작업마다 걸린 시간을 재 다음 실행의 나눠 주는 순서 힌트로만 쓴다 (값에는 영향 없음:
# test_v1_parallel.test_pmap_same_as_serial_any_procs_order_chunk 가 순서를 바꿔도 값이 같은지 본다).
TIMING_OK = {"par.py"}


def test_no_global_random_or_time_seed():
    """sim·mech·giftsim·giftfx·giftreg·synergy·score 에서 난수는 random.Random(씨앗) 객체만: 전역 random.random()/choice()/seed(),
    time·datetime 기반 값, hash() 기반 씨앗(PYTHONHASHSEED 의존)이 없다."""
    bad = []
    for path in PY:
        tree, lines, _ = _calls(path)
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name):
                mod, fn = n.func.value.id, n.func.attr
                if mod == "random" and fn != "Random":
                    bad.append((path, n.lineno, f"random.{fn}"))
                if mod in ("time", "datetime") and fn in ("time", "now", "today", "perf_counter", "monotonic") \
                        and os.path.basename(path) not in TIMING_OK:
                    bad.append((path, n.lineno, f"{mod}.{fn}"))
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "hash" \
                    and ast.unparse(n) != HASH_OK:
                bad.append((path, n.lineno, ast.unparse(n)))
    assert bad == [], bad


# 메커니즘 스크립트 26개가 공용 난수를 흔들지 않으려고 쓰는 꼴. 정수 튜플의 hash 라 PYTHONHASHSEED 와 무관하다
# (test_v1_determinism.test_hashseed_independent 가 10116·10608 로 확인). 다만 값은 CPython 튜플 해시 알고리즘(3.8 부터 같음)·
# 64비트 Py_hash_t 에 기대므로 다른 파이썬 구현·32비트에서는 결과가 달라진다 (보고서 참고).
HASH_OK = "hash(cx.rnd.getstate()[1])"


def test_mech_state_hash_seed_independent():
    """HASH_OK 꼴의 값이 PYTHONHASHSEED 와 무관하다 (새 프로세스 둘에서 같은 수)."""
    import subprocess
    import sys
    code = "import random; print(hash(random.Random(10116).getstate()[1]))"
    outs = {subprocess.run([sys.executable, "-c", code], env=dict(os.environ, PYTHONHASHSEED=str(h)),
                           capture_output=True, text=True, check=True).stdout for h in (0, 99)}
    assert len(outs) == 1


def test_pool_start_method_explicit():
    """프로세스 풀은 시작 방식을 정하거나(sim.pmap 은 fork 문맥, 없으면 한 줄) 전역 상태를 넘겨야 한다. 기본 Pool() 을 쓰는 곳 목록."""
    found = []
    for path in PY:
        src = open(path, encoding="utf-8").read()
        for ln, line in enumerate(src.split("\n"), 1):
            if "multiprocessing.Pool(" in line or "mp.Pool(" in line:
                found.append((os.path.basename(path), ln))
    # giftsim.py 만 기본 Pool 을 쓴다: test_v1_giftsim.test_giftsim_job_needs_fork 가 xfail 로 기록
    assert [f for f, _ in found] in ([], ["giftsim.py"]), found
