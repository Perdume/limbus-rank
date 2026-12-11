"""탐색기 웹 게시용 폴더 만들기: viewer/ 를 _site/ 로 복사하면서 index.html 앞에 문서 머리(doctype, charset, viewport)를 붙인다.

viewer/index.html 은 아티팩트 게시용이라 문서 머리 없이 쓰여 있다. GitHub Pages(gh-pages 브랜치 최상위)에는 _site/ 의 내용을 올린다.
    python pipeline/site.py            # _site/ 생성
"""
import hashlib
import os
import shutil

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
    print(f"[site] {out}")


if __name__ == "__main__":
    main()
