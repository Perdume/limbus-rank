"""V6 산출물 일관성 7: 실제 탐색기 화면(브라우저)이 보여 주는 순위·티어·점수·표가 게시 데이터와 맞는지 (2026-12-18 검증).

V6 첫 묶음 보고서의 '안 함: viewer JS 가 다시 매기는 순위 (브라우저 필요)' 를 채운다.
- pipeline/site.py 로 임시 폴더에 웹 게시본(_site 와 같은 것)을 만들고, 로컬 http 서버로 띄운 뒤
  헤드리스 Chromium(Node playwright, _v6_viewer_dump.js)으로 탭·순위 기준을 사람이 누르듯 바꿔 가며 화면을 읽는다.
- 넓은 화면(표·티어표)과 폰 화면(목록) 두 번.
- 비교 기준은 그 게시본의 metrics.json 행(rank_*, tier_*, score_*): data/ CSV 와의 일치는 test_v6_ranks·test_v6_viewer 가 본다.
- LIMBUS_VIEWER_SITE=<폴더> 를 주면 그 폴더(예: gh-pages 를 풀어 둔 곳)를 그대로 띄워 같은 검사를 한다 (실제 게시된 웹 확인).
- node 나 playwright 가 없으면 건너뛴다.
"""
import functools
import http.server
import importlib.util
import json
import os
import re
import shutil
import subprocess
import threading

import pytest

import _v6_data as V

HERE = os.path.dirname(os.path.abspath(__file__))
DUMP_JS = os.path.join(HERE, "_v6_viewer_dump.js")
SCORE_TOL = 1e-3          # 탐색기가 4자리 반올림 값으로 다시 매긴 점수와 저장된 점수(4자리)의 차이 허용 (E.G.O 합 기준 최대 8e-4)
TIE_TOL = 1e-3            # 순위가 다르면 저장 점수 차이가 이 안(사실상 동점)일 때만 허용
# 발견으로 따로 적은 것 (아래 xfail 테스트): 이 기준·문제 종류는 본 비교에서 뺀다
KNOWN = {("id", "survival"): {"score", "rank", "tier"}, ("id", "mirror_gift"): {"score"}}
TIERS = "SABCD"
MIRROR_PRESETS = {"mirror", "mirror_gift"}


def _has_node_playwright():
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright')"], capture_output=True, cwd=HERE)
    return r.returncode == 0


pytestmark = pytest.mark.skipif(not _has_node_playwright(), reason="node 와 playwright(Node) 가 있어야 함")


@pytest.fixture(scope="module")
def site_dir(tmp_path_factory):
    d = os.environ.get("LIMBUS_VIEWER_SITE")
    if d:
        return os.path.abspath(d)
    spec = importlib.util.spec_from_file_location("v6_site_mod_b", os.path.join(V.ROOT, "pipeline", "site.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = str(tmp_path_factory.mktemp("v6_site_browser"))
    mod.main(out=out)
    return out


@pytest.fixture(scope="module")
def served(site_dir):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=site_dir))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    srv.shutdown()


def _dump(url, kind, outdir):
    out = os.path.join(outdir, f"v6_viewer_dump_{kind}.json")
    r = subprocess.run(["node", DUMP_JS, url, out, kind], capture_output=True, text=True, cwd=HERE, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    with open(out, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def desk(served, outdir):
    return _dump(served, "desktop", outdir)


@pytest.fixture(scope="module")
def phone(served, outdir):
    return _dump(served, "phone", outdir)


@pytest.fixture(scope="module")
def M(site_dir):
    """띄운 게시본의 metrics.json (탐색기가 실제로 읽는 파일)."""
    with open(os.path.join(site_dir, "metrics.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def cols_src(site_dir):
    """index.html 의 COLS 정의에서 표 종류별 열 키."""
    html = open(os.path.join(site_dir, "index.html"), encoding="utf-8").read()
    body = re.search(r"const COLS = \{(.*?)\n\};", html, re.S).group(1)
    out, cur = {}, None
    for line in body.splitlines():
        m = re.match(r"\s*(id|idm|ego):\s*\[", line)
        if m:
            cur = m.group(1)
            out[cur] = []
        if cur and not line.strip().startswith("//"):
            out[cur] += re.findall(r'\["([a-z_0-9]+)","', line)
    return out


def _rows(M, tab):
    return M["identities"] if tab == "id" else M["egos"]


def _num(s):
    """화면 숫자 글자(short(): −, 만, 억, ×) -> (값, 반 칸 크기)."""
    s = s.strip().replace("×", "")
    if not s:
        return None
    neg = s.startswith("−") or s.startswith("-")
    s = s.lstrip("−-")
    mul = 1e8 if s.endswith("억") else 1e4 if s.endswith("만") else 1
    s = s.rstrip("억만")
    v = float(s)
    dec = len(s.split(".")[1]) if "." in s else 0
    half = 0.5 * 10 ** -dec * mul
    if mul == 1 and dec == 0:
        half = 0.5
    if mul > 1:   # toPrecision(3): 유효숫자 3자리, 끝 0 은 빠졌을 수 있음
        digits = len(s.replace(".", "").lstrip("0")) or 1
        half = max(half, 0.5 * 10 ** (len(str(int(v))) - 3) * mul) if digits < 3 else half
    return (-v if neg else v) * mul, half * 1.0001 + 1e-9


def test_browser_no_errors(desk, phone, M):
    """두 화면 모두 페이지 오류·콘솔 오류·실패한 요청이 없고, 머리 줄 개수가 데이터와 같다."""
    for d in (desk, phone):
        assert not d["errors"], d["errors"][:5]
        assert d["meta"].startswith(f"인격 {len(M['identities'])}개 · E.G.O {len(M['egos'])}개"), d["meta"]


def test_browser_two_main_criteria(desk):
    """순위 기준 칸은 기존 전투·거울 던전 둘만 (2026-12-04 사용자 결정), 나머지는 고급 설정에."""
    assert desk["id"]["main"] == ["holistic", "mirror_gift"]
    assert desk["ego"]["main"] == ["overall", "mirror"]
    assert set(desk["id"]["adv"]) >= {"holistic", "mirror_gift", "mirror", "overall"}


def test_browser_table_per_criterion(desk, cols_src, M):
    """거울 던전 기준(순위 기준 칸·고급 설정 모두)이면 거울 던전 표(기프트 열), 다른 기준이면 기프트 열 없는 표 (2026-12-04 사용자 결정).
    표의 열 키는 index.html COLS 그대로이고, 모든 열 키가 데이터 행에 실제로 있다 (이름이 바뀐 열이 빈칸으로 남지 않게)."""
    bad = []
    for tab in ("id", "ego"):
        for p, s in {**desk[tab]["by"], **{f"main:{k}": v for k, v in desk[tab]["main_by"].items()}}.items():
            name = p.split(":")[-1]
            want_mode = "mirror" if name in MIRROR_PRESETS else "battle"
            if s["mode"] != want_mode:
                bad.append((tab, p, "mode", s["mode"]))
            want = cols_src["ego"] if tab == "ego" else cols_src["idm" if want_mode == "mirror" else "id"]
            if s["cols"] != want:
                bad.append((tab, p, "cols", s["cols"]))
            if tab == "id" and want_mode == "battle" and any(c.startswith("gift_") for c in s["cols"]):
                bad.append((tab, p, "battle table has gift column"))
            if tab == "id" and want_mode == "mirror" and not {"gift_avg", "gift_x"} <= set(s["cols"]):
                bad.append((tab, p, "mirror table without gift columns"))
    keys = {t: set().union(*(r.keys() for r in _rows(M, t))) for t in ("id", "ego")}
    virtual = {"rank", "score", "res", "sins"}
    for kind, ks in cols_src.items():
        miss = [k for k in ks if k not in virtual and k not in keys["ego" if kind == "ego" else "id"]]
        if miss:
            bad.append(("COLS", kind, "no data key", miss))
    assert not bad, bad[:6]


def _rank_problems(ranked, rows, p):
    """탐색기 S.ranked [(id, 순위, 티어, 점수)] 와 저장된 rank_p/tier_p/score_p 비교. 동점 근처가 아닌 순위 차이만 문제로."""
    byid = {r["id"]: r for r in rows}
    stored_at = {r[f"rank_{p}"]: r[f"score_{p}"] for r in rows if r.get(f"rank_{p}") is not None}
    probs, maxd = [], 0.0
    for i, g, t, sc in ranked:
        r = byid[i]
        if r.get(f"rank_{p}") is None:
            probs.append((i, "no stored rank"))
            continue
        maxd = max(maxd, abs(sc - r[f"score_{p}"]))
        if abs(sc - r[f"score_{p}"]) > SCORE_TOL:
            probs.append((i, "score", round(sc, 4), r[f"score_{p}"]))
        if g != r[f"rank_{p}"] and abs(stored_at.get(g, 1e9) - r[f"score_{p}"]) > TIE_TOL:
            probs.append((i, "rank", g, r[f"rank_{p}"]))
        if t != r[f"tier_{p}"] and abs(stored_at.get(g, 1e9) - r[f"score_{p}"]) > TIE_TOL:
            probs.append((i, "tier", t, r[f"tier_{p}"]))
    return probs, maxd


def test_browser_ranks_match_published(desk, M, outdir):
    """모든 순위 기준(인격 10개·E.G.O 7개)에서 탐색기가 매긴 순위·티어·점수 = 게시 데이터의 rank_·tier_·score_ (동점 근처 제외)."""
    report, bad = {}, []
    for tab in ("id", "ego"):
        for p, s in desk[tab]["by"].items():
            probs, maxd = _rank_problems(s["ranked"], _rows(M, tab), p)
            report[f"{tab}:{p}"] = {"max_score_diff": maxd, "problems": probs[:20], "n_problems": len(probs)}
            bad += [(tab, p, *x) for x in probs if x[1] not in KNOWN.get((tab, p), ())]
        for p, s in desk[tab]["main_by"].items():   # 순위 기준 칸으로 고른 것도 같은 결과
            assert [x[:3] for x in s["ranked"]] == [x[:3] for x in desk[tab]["by"][p]["ranked"]], (tab, p)
    with open(os.path.join(outdir, "v6_viewer_ranks.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    assert not bad, f"{len(bad)}건: {bad[:6]}"


def test_browser_rank_reasons_add_up_to_the_score(desk):
    """인격 '순위 이유'의 몫을 더하면 화면 점수다 (두 순위 기준, 모든 인격). 거울 던전은 종합 점수를 그 기준들로 다시 나눈 몫 + 스킬 교체 + 기프트."""
    want = {"holistic": [("c_damage", 0), ("c_clash", 0), ("c_keyword", 0), ("c_support", 0), ("surv_mix", 0), ("team_adj", 0)],
            "mirror_gift": [("score_holistic", 6), ("md_swap_pts", 0), ("gift_pts_id", 0)]}
    for p, parts in want.items():
        s = desk["id"]["main_by"][p]
        score = {i: sc for i, _, _, sc in s["ranked"]}
        assert len(s["why"]) == len(score)
        bad = []
        for i, w in s["why"]:
            assert [(k, len(kids)) for k, _, kids in w] == parts, (p, i)
            if abs(sum(c for _, c, _ in w) - score[i]) > SCORE_TOL or any(kids and abs(sum(c for _, c in kids) - con) > SCORE_TOL for _, con, kids in w):
                bad.append((i, round(sum(c for _, c, _ in w), 4), round(score[i], 4)))
        assert not bad, (p, len(bad), bad[:4])


def test_browser_reason_note_names_only_what_is_added(desk, M):
    """'순위 이유' 설명 줄은 그 기준이 실제로 더하는 몫만 말한다: 생존 보정은 surv_mix, 소속 아군 할인은 team_adj 를 더하는 기준에서만."""
    bad = []
    for p, s in desk["id"]["by"].items():
        add, t = (M["presets"].get(p) or {}).get("add") or {}, s["why_note"]
        assert t, p
        if ("생존 보정" in t) != ("surv_mix" in add) or ("소속 아군" in t) != ("team_adj" in add):
            bad.append((p, sorted(add), t[60:]))
    assert not bad, bad


@pytest.mark.xfail(strict=True, reason="발견: 고급 설정 '생존' 기준에서 탐색기 순위가 rank_survival 과 164명 다르다 (티어 18명). "
                                      "score.py:1621 이 score_survival 에 직접 읽은 생존 보정 adj_surv x 0.5 를 더하는데 presets.survival 에 add 가 없어 탐색기는 빼고 매긴다 "
                                      "(종합 판단의 같은 문제는 PR #58 에서 presets.holistic.add 로 고침). 예: 10309 탐색기 7위·CSV 4위, 11210 점수 1.489 vs 1.689")
def test_browser_survival_criterion_matches(desk, M):
    """고급 설정 '생존' 기준: 탐색기 순위·점수 = rank_survival·score_survival."""
    probs, _ = _rank_problems(desk["id"]["by"]["survival"]["ranked"], M["identities"], "survival")
    assert not probs, f"{len(probs)}건: {probs[:4]}"


@pytest.mark.xfail(strict=True, reason="발견(표시): 거울 던전 기준에서 순위·티어는 rank_mirror_gift 와 같지만 화면 '점수'는 score_mirror_gift 를 한 번 더 표준화한 값이다 "
                                      "(가중치 {score_mirror_gift: 1} 을 zmap 으로 매김). 예: 거미집 검지 아비 10115 화면 3.22, identity_mirror_gift.csv 4.774. "
                                      "순위 이유의 '거울 던전 = 계산식 + 기프트 몫' 설명 숫자도 이 눈금이다")
def test_browser_mirror_gift_shows_published_score(desk, M):
    """거울 던전 기준 화면 점수 = score_mirror_gift."""
    by = {r["id"]: r for r in M["identities"]}
    bad = [(i, round(sc, 3), by[i]["score_mirror_gift"]) for i, g, t, sc in desk["id"]["main_by"]["mirror_gift"]["ranked"]
           if abs(sc - by[i]["score_mirror_gift"]) > SCORE_TOL]
    assert not bad, f"{len(bad)}명: {bad[:4]}"


@pytest.mark.xfail(strict=False, reason="발견(경미, 데이터에 따라 바뀜): 탐색기는 4자리로 반올림된 지표로 점수를 다시 매겨, 저장 점수 차이 0.0005 이하인 동점 근처에서 순서가 뒤집힌다. "
                                       "지금 '저정신력' 기준 20·21위 10216(CSV 21위 A, 화면 20위 S)과 11002(CSV 20위 S, 화면 21위 A)가 S/A 경계에서 티어가 바뀌어 보인다")
def test_browser_tiers_match_exactly(desk, M):
    """동점 허용 없이: 모든 기준에서 화면 티어 = CSV 티어 ('생존' 은 위 발견이라 뺌)."""
    bad = []
    for tab in ("id", "ego"):
        rows = {r["id"]: r for r in _rows(M, tab)}
        for p, s in desk[tab]["by"].items():
            if (tab, p) == ("id", "survival"):
                continue
            bad += [(tab, p, i, t, rows[i][f"tier_{p}"]) for i, g, t, sc in s["ranked"] if t != rows[i][f"tier_{p}"]]
    assert not bad, bad[:6]


def test_browser_displayed_rank_tier_score(desk, phone):
    """화면 글자: 표 첫 칸 '순위 티어', 점수 칸, 행 순서(점수 높은 순)와 티어표 칸이 탐색기 계산(S.ranked)과 같다. 폰 목록도 같다."""
    bad = []
    for d in (desk, phone):
        for tab in ("id", "ego"):
            for p, s in d[tab]["main_by"].items():
                rk = {i: (g, t, sc) for i, g, t, sc in s["ranked"]}
                order = [x[0] for x in s["ranked"]]
                if [r[0] for r in s["rows"]] != order:
                    bad.append((d["kind"], tab, p, "row order"))
                for row in s["rows"]:
                    i = row[0]
                    g, t, sc = rk[i]
                    if d["kind"] == "desktop":
                        shown_rank, shown_score = row[1], row[6 if tab == "id" else 7]
                        if shown_rank != f"{g} {t}":
                            bad.append((d["kind"], tab, p, i, "rank cell", shown_rank, g, t))
                    else:
                        shown_rank, shown_tier, shown_score = row[1:4]
                        if (shown_rank, shown_tier) != (str(g), t):
                            bad.append((d["kind"], tab, p, i, "rank", shown_rank, shown_tier, g, t))
                    if shown_score != f"{sc:.2f}" and abs(float(shown_score) - sc) > 0.005 + 1e-9:
                        bad.append((d["kind"], tab, p, i, "score", shown_score, sc))
                if "board" in s:
                    want = {}
                    for i, g, t, sc in s["ranked"]:
                        want.setdefault(t, []).append(i)
                    if s["board"] != want:
                        bad.append((d["kind"], tab, p, "tier board"))
    assert not bad, bad[:6]


def test_browser_numbers_match_data(desk, cols_src, M, outdir):
    """표의 숫자 칸(short(): 만·억, ×배율)이 metrics.json 값과 표시 자릿수 안에서 같고, 빈칸 비율을 남긴다. 모든 행이 빈 열은 없다."""
    bad, blanks = [], {}
    for tab, p, kind in (("id", "holistic", "id"), ("id", "mirror_gift", "idm"), ("ego", "overall", "ego")):
        s = desk[tab]["main_by"][p]
        byid = {r["id"]: r for r in _rows(M, tab)}
        cols = s["cols"]
        for ci, k in enumerate(cols):
            if k in ("rank", "score", "res", "sins", "sin", "cost"):
                continue
            n_blank = 0
            for row in s["rows"]:
                cell, v = row[1 + ci], byid[row[0]].get(k)
                if cell == "":
                    n_blank += 1
                    if v not in (None, ""):
                        bad.append((tab, p, row[0], k, "blank but value", v))
                    continue
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    got = _num(cell)
                    if got is None or abs(got[0] - v) > got[1]:
                        bad.append((tab, p, row[0], k, cell, v))
            if n_blank:
                blanks[f"{tab}:{p}:{k}"] = f"{n_blank}/{len(s['rows'])}"
            if n_blank == len(s["rows"]):
                bad.append((tab, p, k, "column all blank"))
    with open(os.path.join(outdir, "v6_viewer_blank_cells.json"), "w", encoding="utf-8") as f:
        json.dump(blanks, f, ensure_ascii=False, indent=1)
    assert not bad, f"{len(bad)}건: {bad[:6]}"


def test_browser_deck_cards(desk, M):
    """덱 탭: 종합·거울 던전 정렬 모두 카드 순서 = 순위 1..N, 카드의 티어·N위·점수(소수 2자리)·출전 7명·대기 = metrics.json decks."""
    decks = M["decks"]
    bad = []
    for s, rk, tr, sc in (("overall", "rank", "tier", "team_score"), ("mirror", "mirror_rank", "mirror_tier", "mirror_score")):
        cards = desk["deck"][s]
        want = sorted(decks, key=lambda d: d[rk])
        if len(cards) != len(want):
            bad.append((s, "count", len(cards), len(want)))
        for c, d in zip(cards, want):
            if not c["h3"].startswith(f"{d[tr]}{d[rk]}위 · "):
                bad.append((s, d["key"], "h3", c["h3"][:40], d[tr], d[rk]))
            if c["score"] != f"{d[sc]:.2f}" and abs(float(c["score"]) - d[sc]) > 0.005 + 1e-9:
                bad.append((s, d["key"], "score", c["score"], d[sc]))
            if sorted(c["team"]) != sorted(d["team"]):
                bad.append((s, d["key"], "team", c["team"], d["team"]))
            bench = [b["id"] for b in d.get("bench_items") or []]
            if c["bench"] != bench:
                bad.append((s, d["key"], "bench", c["bench"], bench))
        if [d[rk] for d in want] != list(range(1, len(want) + 1)):
            bad.append((s, "ranks not 1..N"))
    assert not bad, bad[:6]


def test_browser_gift_and_craft_tabs_render(desk, phone):
    """기프트(있는 판만)·도상구축 탭이 오류 없이 그려지고 비어 있지 않다 (도상구축 보기 전부)."""
    for d in (desk, phone):
        if "gift" in d["tabs"]:
            assert d["gift"]["data"] == 0 or d["gift"]["n"] > 0
        assert d["craft"] and all(v > 0 for v in d["craft"].values()), d["craft"]


def test_browser_solo_team_matches_solo_file(desk, site_dir):
    """'혼자 기준' 단추가 있는 판: 그 단추로 본 두 기준의 순위·티어·점수 = metrics_solo.json 의 rank_·tier_·score_ (동점 근처 제외)."""
    if "solo_by" not in desk["id"]:
        pytest.skip("이 판에는 '혼자 기준' 단추가 없음")
    with open(os.path.join(site_dir, "metrics_solo.json"), encoding="utf-8") as f:
        solo = json.load(f)["identities"]
    bad = []
    for p, s in desk["id"]["solo_by"].items():
        probs, _ = _rank_problems(s["ranked"], solo, p)
        bad += [(p, *x) for x in probs if x[1] not in KNOWN.get(("id", p), ())]
    assert not bad, f"{len(bad)}건: {bad[:6]}"


def test_preset_weight_keys_exist(M, outdir):
    """순위 기준의 가중치 키가 데이터 행에 숫자로 있다. 없으면 탐색기 zmap 이 모두 0 으로 보고 그 기준을 조용히 빼 버린다.
    일부 행만 빈 키(지금: 한 코인 E.G.O 21209·20608 의 awk_clash_win_*)는 탐색기·score.py 모두 평균(z 0)으로 보므로 순위는 맞고, 목록만 남긴다."""
    bad, part = [], []
    for tab, ps in (("id", M["presets"]), ("ego", M["ego_presets"])):
        rows = _rows(M, tab)
        for p, spec in ps.items():
            for k in list(spec.get("weights", {})) + list(spec.get("add", {})):
                n = sum(1 for r in rows if isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool))
                if n == 0:
                    bad.append((tab, p, k))
                elif n < len(rows):
                    part.append((tab, p, k, [r["id"] for r in rows if not isinstance(r.get(k), (int, float))]))
    with open(os.path.join(outdir, "v6_preset_partial_keys.json"), "w", encoding="utf-8") as f:
        json.dump(part, f, ensure_ascii=False)
    assert not bad, bad
