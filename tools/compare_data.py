"""두 실행 결과 폴더(data/, viewer/ 등)가 같은지 대조한다 (2026-12-11, 32코어 준비).

사용: python tools/compare_data.py 기준폴더 새폴더 [--tol 0] [--show 20]
  기준폴더·새폴더: 저장소 최상위(그 아래 data/ viewer/ 를 봄) 또는 data 폴더 자체.
  --tol: 숫자 허용 오차 (기본 0 = 완전히 같아야 함). 같은 코드·같은 시작 데이터면 작업자 수와 상관없이 완전히 같아야 한다.
  끝 상태: 모두 같으면 0, 다르면 1.
파일마다: 바이트가 같으면 '같음'. 다르면 JSON 은 값 단위로, CSV 는 칸 단위로 다른 곳을 몇 개 보여 준다.
"""
import csv
import io
import json
import math
import os
import sys

SKIP = {"flow"}   # 이름만 다른 그림 파일 폴더 등은 바이트 비교만


def files_of(root):
    out = {}
    for sub in ("data", "viewer"):
        base = os.path.join(root, sub)
        if not os.path.isdir(base):
            continue
        for d, _, fs in os.walk(base):
            for f in fs:
                p = os.path.join(d, f)
                out[os.path.relpath(p, root).replace(os.sep, "/")] = p
    if not out and os.path.isdir(root):   # data 폴더 자체를 준 경우
        for d, _, fs in os.walk(root):
            for f in fs:
                p = os.path.join(d, f)
                out[os.path.relpath(p, root).replace(os.sep, "/")] = p
    return out


def num_eq(a, b, tol):
    if tol == 0:
        return a == b
    return math.isclose(a, b, rel_tol=tol, abs_tol=tol)


def walk(a, b, path, tol, diffs, limit):
    if len(diffs) >= limit:
        return
    if isinstance(a, bool) or isinstance(b, bool) or not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
        if type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
            diffs.append((path, a, b))
            return
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                diffs.append((f"{path}.{k}", a.get(k, "<없음>"), b.get(k, "<없음>")))
            else:
                walk(a[k], b[k], f"{path}.{k}", tol, diffs, limit)
            if len(diffs) >= limit:
                return
    elif isinstance(a, list):
        if len(a) != len(b):
            diffs.append((f"{path}[len]", len(a), len(b)))
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}[{i}]", tol, diffs, limit)
            if len(diffs) >= limit:
                return
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if not num_eq(a, b, tol):
            diffs.append((path, a, b))
    elif a != b:
        diffs.append((path, a, b))


def csv_diffs(ta, tb, tol, limit):
    ra, rb = list(csv.reader(io.StringIO(ta))), list(csv.reader(io.StringIO(tb)))
    diffs = []
    if len(ra) != len(rb):
        diffs.append(("[행 수]", len(ra), len(rb)))
    hdr = ra[0] if ra else []
    for i, (x, y) in enumerate(zip(ra, rb)):
        for j in range(max(len(x), len(y))):
            u, v = (x[j] if j < len(x) else "<없음>"), (y[j] if j < len(y) else "<없음>")
            if u == v:
                continue
            try:
                if num_eq(float(u), float(v), tol):
                    continue
            except ValueError:
                pass
            diffs.append((f"행{i} {hdr[j] if j < len(hdr) else j}", u, v))
            if len(diffs) >= limit:
                return diffs
    return diffs


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    tol = float(sys.argv[sys.argv.index("--tol") + 1]) if "--tol" in sys.argv else 0.0
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 20
    if "--tol" in sys.argv:
        args.remove(sys.argv[sys.argv.index("--tol") + 1])
    if "--show" in sys.argv:
        args.remove(sys.argv[sys.argv.index("--show") + 1])
    if len(args) != 2:
        sys.exit(__doc__)
    A, B = files_of(args[0]), files_of(args[1])
    for X in (A, B):   # 실행 기록(시각·시간·환경)은 실행마다 달라 결과 대조에서 뺀다 (2026-12-22)
        X.pop("data/run_manifest.json", None)
        X.pop("run_manifest.json", None)
    bad = 0
    for k in sorted(set(A) | set(B)):
        if k not in A or k not in B:
            print(f"[한쪽만] {k}: {'기준' if k in A else '새'} 폴더에만 있음")
            bad += 1
            continue
        ba, bb = open(A[k], "rb").read(), open(B[k], "rb").read()
        if ba == bb:
            continue
        diffs = []
        if k.endswith(".json") and k.split("/")[1] not in SKIP:
            try:
                walk(json.loads(ba), json.loads(bb), "", tol, diffs, show)
            except ValueError:
                diffs = [("(JSON 읽기 실패)", "", "")]
        elif k.endswith(".csv"):
            diffs = csv_diffs(ba.decode("utf-8", "replace"), bb.decode("utf-8", "replace"), tol, show)
        else:
            diffs = [("(바이트 다름)", len(ba), len(bb))]
        if not diffs:
            print(f"[허용 오차 안] {k}")
            continue
        bad += 1
        print(f"[다름] {k}")
        for p, x, y in diffs[:show]:
            print(f"    {p}: {str(x)[:80]}  ->  {str(y)[:80]}")
    same = len(set(A) & set(B)) - bad
    print(f"파일 {len(set(A) | set(B))}개 중 다름 {bad}개, 같음 {same}개")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
