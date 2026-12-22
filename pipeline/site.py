"""탐색기 웹 게시용 폴더 만들기: viewer/ 를 _site/ 로 복사하면서 index.html 앞에 문서 머리(doctype, charset, viewport)를 붙인다.

viewer/index.html 은 아티팩트 게시용이라 문서 머리 없이 쓰여 있다. GitHub Pages(gh-pages 브랜치 최상위)에는 _site/ 의 내용을 올린다.
    python pipeline/site.py            # _site/ 생성 (실행 기록 확인을 통과할 때만)
    python pipeline/site.py --force    # 확인을 건너뜀 (왜 막혔는지 알고 할 때만)
2026-12-22: 게시 전에 data/run_manifest.json(run.py 실행 기록)을 확인한다. 실행 끝 검사(덱 편성 수렴, 빠른 검증)를 통과했고,
그 뒤 data·viewer 가 그대로이며, 지금 코드·원본이 그 실행과 같아야 게시한다 (pipeline/runinfo.py check).
게시본에는 실행 기록을 run_manifest.json 으로 같이 올려, 웹에 올라간 것이 어느 실행인지 남긴다.
"""
import hashlib
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runinfo as RI  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEAD = '<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'


def main(out=None):
    src = os.path.join(ROOT, "viewer")
    out = out or os.path.join(ROOT, "_site")
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(src):
        if f.endswith(".json"):
            shutil.copyfile(os.path.join(src, f), os.path.join(out, f))
    with open(os.path.join(src, "index.html"), encoding="utf-8") as fi:
        html = fi.read()
    # 데이터 json 주소에 내용 해시를 붙여 브라우저·CDN 이 옛 json 을 계속 쓰지 않게 한다 (2026-12-11 사용자 "웹으로 반영 안한거같은데")
    for f in sorted(os.listdir(src)):
        if f.endswith(".json"):
            h = hashlib.sha1(open(os.path.join(src, f), "rb").read()).hexdigest()[:10]
            html = html.replace(f'fetch("{f}")', f'fetch("{f}?v={h}")')
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as fo:
        fo.write(HEAD + html)
    open(os.path.join(out, ".nojekyll"), "w").close()
    man = os.path.join(ROOT, RI.MANIFEST)
    if os.path.exists(man):
        shutil.copyfile(man, os.path.join(out, "run_manifest.json"))
    print(f"[site] {out}")


if __name__ == "__main__":
    bad = RI.check(ROOT)
    if bad and "--force" not in sys.argv:
        sys.exit("[site] 게시 막힘:\n  - " + "\n  - ".join(bad) + "\n  알고 하는 것이면 python pipeline/site.py --force")
    for x in bad:
        print(f"[site] 경고 (--force): {x}")
    main()
