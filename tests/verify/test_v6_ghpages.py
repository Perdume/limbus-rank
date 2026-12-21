"""V6 산출물 일관성 8: 실제로 게시된 웹(gh-pages)이 이 체크아웃의 산출물로 만든 게시본과 같은지 (2026-12-18 검증).

- 게시본은 저장소 밖 상태라 기본 실행에서는 건너뛴다. 이렇게 켠다:
    LIMBUS_GHPAGES=git:origin/gh-pages python -m pytest tests/verify/test_v6_ghpages.py   # git fetch origin gh-pages 먼저
    LIMBUS_GHPAGES=/풀어둔/gh-pages/폴더 python -m pytest tests/verify/test_v6_ghpages.py
- 같은지 보는 대상은 pipeline/site.py 가 이 체크아웃의 viewer/ 로 임시 폴더에 만든 _site (index.html 은 json 해시 주소까지).
- 다르면 무엇이 얼마나 다른지(파일, 인격·E.G.O 순위가 바뀐 수, 덱 목록)를 LIMBUS_VERIFY_OUT/v6_ghpages_diff.json 에 남기고 실패한다.
  실제 웹 화면 자체의 일관성은 LIMBUS_VIEWER_SITE=<그 폴더> 로 test_v6_viewer_browser.py 를 돌려 본다.
"""
import importlib.util
import io
import json
import os
import subprocess
import tarfile

import pytest

import _v6_data as V

SPEC = os.environ.get("LIMBUS_GHPAGES")
pytestmark = pytest.mark.skipif(not SPEC, reason="LIMBUS_GHPAGES (git:<ref> 또는 폴더) 를 줄 때만")


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    if SPEC.startswith("git:"):
        ref = SPEC[4:]
        out = str(tmp_path_factory.mktemp("v6_ghpages"))
        tar = subprocess.run(["git", "archive", ref], cwd=V.ROOT, capture_output=True, check=True).stdout
        tarfile.open(fileobj=io.BytesIO(tar)).extractall(out, filter="data")
        head = subprocess.run(["git", "log", "-1", "--format=%h %cI %s", ref], cwd=V.ROOT, capture_output=True, text=True).stdout.strip()
        return out, head
    return os.path.abspath(SPEC), ""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    spec = importlib.util.spec_from_file_location("v6_site_mod_g", os.path.join(V.ROOT, "pipeline", "site.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = str(tmp_path_factory.mktemp("v6_site_built"))
    mod.main(out=out)
    return out


def _files(d):
    return sorted(f for f in os.listdir(d) if not f.startswith(".git") and os.path.isfile(os.path.join(d, f)))


def _metrics_diff(a, b):
    """두 metrics.json 의 사람에게 보이는 차이 요약."""
    A, B = (json.load(open(os.path.join(x, "metrics.json"), encoding="utf-8")) for x in (a, b))
    out = {}
    for tab, keys in (("identities", ("rank_holistic", "rank_mirror_gift", "tier_holistic", "tier_mirror_gift")), ("egos", ("rank_overall", "rank_mirror"))):
        ia, ib = ({r["id"]: r for r in X[tab]} for X in (A, B))
        out[tab] = {"only_published": sorted(set(ia) - set(ib)), "only_checkout": sorted(set(ib) - set(ia))}
        for k in keys:
            d = [(i, ia[i].get(k), ib[i].get(k)) for i in ia if i in ib and ia[i].get(k) != ib[i].get(k)]
            sh = [abs(x - y) for _, x, y in d if isinstance(x, int) and isinstance(y, int)]
            out[tab][k] = {"changed": len(d), "max_shift": max(sh, default=0), "examples": d[:5]}
    da, db = ({d["key"]: d for d in X.get("decks", [])} for X in (A, B))
    out["decks"] = {"published": len(da), "checkout": len(db), "only_published": sorted(set(da) - set(db)), "only_checkout": sorted(set(db) - set(da)),
                    "rank_changed": sum(1 for k in da if k in db and da[k]["rank"] != db[k]["rank"]),
                    "mirror_rank_changed": sum(1 for k in da if k in db and da[k]["mirror_rank"] != db[k]["mirror_rank"]),
                    "top3_published": [d["key"] for d in sorted(da.values(), key=lambda d: d["rank"])[:3]],
                    "top3_checkout": [d["key"] for d in sorted(db.values(), key=lambda d: d["rank"])[:3]]}
    return out


def test_published_site_equals_checkout_build(pages, built, outdir):
    """게시된 파일 목록과 내용이 이 체크아웃으로 만든 게시본과 바이트까지 같다."""
    pdir, head = pages
    fa, fb = _files(pdir), _files(built)
    report = {"published_head": head, "files_only_published": sorted(set(fa) - set(fb)), "files_only_checkout": sorted(set(fb) - set(fa)),
              "files_differ": [f for f in sorted(set(fa) & set(fb)) if open(os.path.join(pdir, f), "rb").read() != open(os.path.join(built, f), "rb").read()]}
    if "metrics.json" in report["files_differ"]:
        report["metrics"] = _metrics_diff(pdir, built)
    with open(os.path.join(outdir, "v6_ghpages_diff.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    same = not (report["files_only_published"] or report["files_only_checkout"] or report["files_differ"])
    assert same, json.dumps({k: v for k, v in report.items() if k != "metrics"}, ensure_ascii=False) + \
        (" / 순위가 바뀐 인격(종합 판단) %d명" % report["metrics"]["identities"]["rank_holistic"]["changed"] if "metrics" in report else "")
