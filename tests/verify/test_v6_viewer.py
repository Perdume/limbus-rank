"""V6 산출물 일관성 6: 탐색기(viewer/, _site/)와 인격 운용법 (2026-12-18 검증).

- site.py 를 임시 폴더로 돌려(저장소에는 쓰지 않음) index.html 의 내용 해시 주소가 실제 JSON 과 맞는지 본다 (README '탐색기').
- 탐색기가 읽는 JSON(metrics, details, gifts, guides, craft)이 data/ 와 같은 값인지 본다.
- guides.json '추천 덱' 줄이 게시된 덱 순위·편성과 맞는지 본다.
"""
import hashlib
import importlib.util
import json
import os
import re

import pytest

import _v6_data as V

GAP_KEYS = {"gap", "gap_n", "gap_share", "gap_own"}   # audit.py 가 탐색기 행에만 더하는 미반영 효과 열


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """pipeline/site.py main(out=임시 폴더). 표준 라이브러리 site 와 이름이 겹쳐 파일 경로로 읽는다."""
    spec = importlib.util.spec_from_file_location("v6_site_mod", os.path.join(V.ROOT, "pipeline", "site.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = str(tmp_path_factory.mktemp("v6_site"))
    mod.main(out=out)
    return out, mod


def test_site_hashed_urls(site):
    """_site/index.html: 문서 머리 + viewer/index.html, 모든 fetch 주소에 ?v=<sha1 10자리>, 그 JSON 이 _site 에 viewer 와 같은 바이트로 있다."""
    out, mod = site
    html = open(os.path.join(out, "index.html"), encoding="utf-8").read()
    src = open(os.path.join(V.V, "index.html"), encoding="utf-8").read()
    assert html.startswith(mod.HEAD) and html.startswith("<!doctype html>")
    assert not re.search(r'fetch\("[^"?]+\.json"\)', html), "해시 없는 fetch 가 남음"
    refs = re.findall(r'fetch\("([^"?]+\.json)\?v=([0-9a-f]{10})"\)', html)
    assert refs and len(refs) == len(re.findall(r'fetch\("[^"]+\.json', src))
    for f, h in refs:
        p = os.path.join(V.V, f)
        assert os.path.exists(os.path.join(out, f)), f
        b = open(p, "rb").read()
        assert hashlib.sha1(b).hexdigest()[:10] == h, f
        assert open(os.path.join(out, f), "rb").read() == b, f
    body = html[len(mod.HEAD):]
    for f, h in refs:
        body = body.replace(f'fetch("{f}?v={h}")', f'fetch("{f}")')
    assert body == src
    assert {f for f, _ in refs} == {f for f in os.listdir(V.V) if f.endswith(".json")}, "탐색기가 읽지 않는 JSON 이 viewer/ 에 있거나 그 반대"
    assert os.path.exists(os.path.join(out, ".nojekyll"))


def test_viewer_identities_match_data():
    """viewer/metrics.json identities = data/metrics.json 행 (실수는 4자리 반올림) + audit.py 의 gap 열."""
    vi = {r["id"]: r for r in V.viewer_metrics()["identities"]}
    bad = []
    for r in V.rows():
        v = vi[r["id"]]
        if set(v) - set(r) - GAP_KEYS or set(r) - set(v):
            bad.append((r["id"], "keys", sorted((set(v) ^ set(r)) - GAP_KEYS)[:4]))
        for k, x in r.items():
            y = v.get(k)
            if isinstance(x, float) and not isinstance(x, bool):
                if y is None or abs(round(x, 4) - y) > 1e-12:
                    bad.append((r["id"], k, x, y))
            elif x != y:
                bad.append((r["id"], k))
    assert not bad, bad[:5]
    assert len(vi) == len(V.rows())


def test_viewer_egos_and_meta_match_data():
    """탐색기 E.G.O 행 = data/metrics.json egos (4자리), assumptions·presets·ego_presets = data/metrics.json, sources = data/sources.json, deck_cfg = config deck."""
    vm, dm = V.viewer_metrics(), V.metrics()
    ve = {e["id"]: e for e in vm["egos"]}
    for e in dm["egos"]:
        v = ve[e["id"]]
        for k, x in e.items():
            assert (abs(round(x, 4) - v[k]) <= 1e-12) if isinstance(x, float) else x == v[k], (e["id"], k)
    for k in ("assumptions", "presets", "ego_presets"):
        assert vm[k] == dm[k], k
    assert vm["sources"] == V.load("data/sources.json")
    assert vm["deck_cfg"] == V.config()["deck"]


def test_viewer_copies_match_data():
    """viewer/craft.json = data/craft.json, viewer/gifts.json = data/gifts.json (+ '?' 미확인 행은 pending 표시), viewer/guides.json = data/guides.json."""
    assert V.load("viewer/craft.json") == V.load("data/craft.json")
    vg, dg = V.load("viewer/gifts.json"), V.load("data/gifts.json")
    dmap = {g["id"]: g for g in dg["gifts"]}
    for g in vg["gifts"]:
        assert g == dmap[g["id"]] if g["id"] in dmap else g.get("pending"), g["id"]
    assert set(dmap) <= {g["id"] for g in vg["gifts"]}
    assert V.load("viewer/guides.json")["guides"] == V.load("data/guides.json")


def test_viewer_details_cover_rows():
    """viewer/details.json: 합친 인격마다 스킬(기본·추가·수비)·패시브(전투·서포트) 수 = 원본(짝 인격은 둘의 합, '[수감자] ' 머리), E.G.O 는 각성·재사용·침식."""
    det = V.load("viewer/details.json")
    I, E = V.raw_ids(), V.egos_raw()
    for r in V.rows():
        ps = [I[int(p)] for p in str(r.get("pair_ids") or r["id"]).split("/")]
        d = det[str(r["id"])]
        assert len(d["skills"]) == sum(len(p["skills"]) + len(p["extra_skills"]) + len(p["defense_skills"]) for p in ps), r["id"]
        assert len(d["passives"]) == sum(len(p["passives"]) + len(p["support_passives"]) for p in ps), r["id"]
        if len(ps) > 1:
            assert all(s["name"].startswith("[") for s in d["skills"])
    for k, e in E.items():
        d = det[str(k)]
        assert len(d["skills"]) == 1 + len(e.get("awakening_next") or []) + (1 if e.get("corrosion") else 0)
        assert len(d["passives"]) == len(e["passives"])


def _guide_decks():
    """guides.json 의 '추천 덱: 이름 (n위), …' 줄 -> [(인격 원본 id, 합친 id, 덱 이름, 순위)]."""
    out = []
    for k, lines in V.load("data/guides.json").items():
        for l in lines:
            m = re.match(r"추천 덱: (.*)", l)
            if m:
                for part in m.group(1).split(", "):
                    mm = re.fullmatch(r"(.+) \((\d+)위\)", part)
                    assert mm, part
                    out.append((int(k), V.pair_alias().get(int(k), int(k)), mm.group(1), int(mm.group(2))))
    return out


def test_guide_recommended_decks_exist():
    """'추천 덱' 은 게시된 덱 이름과 그 덱의 지금 순위를 적는다 (최대 2개, 순위 순)."""
    pub = {d["key"]: d for d in V.decks()}
    gd = _guide_decks()
    assert gd
    assert all(name in pub and pub[name]["rank"] == rk for _, _, name, rk in gd)
    per = {}
    for k, _, _, rk in gd:
        per.setdefault(k, []).append(rk)
    assert all(len(v) <= 2 and v == sorted(v) for v in per.values())


@pytest.mark.xfail(strict=True, reason="발견: 인격 운용법 '추천 덱' 196줄 중 17줄이 그 인격이 출전·대기 어디에도 없는 덱을 추천한다 (출전 166, 대기만 13). "
                                      "guide.py 가 덱의 실제 편성(team·bench)이 아니라 후보 목록 members 앞 7명을 본다. "
                                      "예: 10106 W사 3등급 정리 요원 이상 -> '파열 + 충전 (24위)', 10305 남부 섕크 협회 5과 부장 돈키호테 -> '섕크 협회 (23위)'")
def test_guide_recommended_decks_contain_identity(outdir):
    """추천 덱에는 그 인격이 실제 12명 편성(출전 7 또는 대기 5)에 들어 있다 (guide.py docstring '이 인격이 핵심으로 들어가는 상위 덱')."""
    pub = {d["key"]: d for d in V.decks()}
    miss = [(k, V.by_id()[i]["sinner"], V.by_id()[i]["title"], name) for k, i, name, _ in _guide_decks()
            if i not in pub[name]["team"] and i not in pub[name]["bench"]]
    with open(os.path.join(outdir, "v6_guide_deck_miss.json"), "w", encoding="utf-8") as f:
        json.dump(miss, f, ensure_ascii=False, indent=0)
    assert not miss, f"{len(miss)}줄: {miss[:3]}"
