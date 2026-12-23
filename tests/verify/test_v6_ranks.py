"""V6 산출물 일관성 2: 순위·티어 (2026-12-18 검증).

- 순위는 1..n 빠짐 없이 한 번씩, 점수 내림차순과 같은 순서, 동점은 metrics.json 행 순서(안정 정렬) 그대로.
- 티어는 README '티어' 의 순위 백분위 규칙 (상위 10% S, 30% A, 60% B, 85% C, 나머지 D).
- rankings/*.csv 는 metrics.json 값과 같고, 기준마다 파일이 하나씩 있다 (빠짐·남은 옛 파일 없음).
"""
import collections
import math
import os

import pytest

import _v6_data as V


def _check_rank(rs, rank_key, score_key, tier_key=None):
    n = len(rs)
    assert sorted(r[rank_key] for r in rs) == list(range(1, n + 1)), "순위가 1..n 이 아님"
    order = sorted(rs, key=lambda r: r[rank_key])
    inv = [(a["id"], b["id"]) for a, b in zip(order, order[1:]) if a[score_key] < b[score_key]]
    assert not inv, f"점수 순서와 다른 순위 {inv[:3]}"
    # 동점은 원래 행 순서 (sorted 안정 정렬): 같은 점수끼리는 metrics.json 행 순서대로 순위가 이어진다
    pos = {r["id"]: n_ for n_, r in enumerate(rs)}
    ties = [(a["id"], b["id"]) for a, b in zip(order, order[1:]) if a[score_key] == b[score_key] and pos[a["id"]] > pos[b["id"]]]
    assert not ties, f"동점 처리가 행 순서와 다름 {ties[:3]}"
    if tier_key:
        bad = [(r["id"], r[rank_key], r[tier_key]) for r in rs if r[tier_key] != V.tier_of(r[rank_key] - 1, n)]
        assert not bad, bad[:5]


@pytest.mark.parametrize("name", sorted(V.config()["presets"]) + ["mirror_gift"])
def test_identity_rank_tier(name):
    """인격 기준별 rank_* / tier_* (짝 인격 합친 198행)."""
    _check_rank(V.rows(), f"rank_{name}", f"score_{name}", f"tier_{name}")


@pytest.mark.parametrize("name", sorted(V.config()["ego_presets"]))
def test_ego_rank_tier(name):
    _check_rank(V.metrics()["egos"], f"rank_{name}", f"score_{name}", f"tier_{name}")


@pytest.mark.parametrize("group", ["sinner", "rarity"])
def test_rank_in_group(group):
    """수감자별·등급별 순위(rank_in_*)는 그 묶음 안에서 1..k, score_overall 순서."""
    g = collections.defaultdict(list)
    for r in V.rows():
        g[r[group]].append(r)
    for k, rs in g.items():
        _check_rank(rs, f"rank_in_{group}", "score_overall")


@pytest.mark.parametrize("name", sorted(V.config()["presets"]))
def test_ranking_csv_matches_metrics(name):
    """rankings/identity_<기준>.csv 의 순위·티어·점수·구성 지표가 metrics.json 과 같고 순위 순서로 적혀 있다."""
    rs = V.csv_rows(f"data/rankings/identity_{name}.csv")
    by = {(r["sinner"], r["title"]): r for r in V.rows()}
    assert len(rs) == len(V.rows())
    assert [int(x[f"rank_{name}"]) for x in rs] == list(range(1, len(rs) + 1))
    cols = [f"score_{name}", *V.config()["presets"][name]["weights"]]
    bad = []
    for x in rs:
        r = by[(x["sinner"], x["title"])]
        if int(x[f"rank_{name}"]) != r[f"rank_{name}"] or x[f"tier_{name}"] != r[f"tier_{name}"]:
            bad.append((x["title"], "rank/tier"))
        for c in cols:
            v = r[c]
            if isinstance(v, float) and abs(float(x[c]) - round(v, 3)) > 1e-9:
                bad.append((x["title"], c, x[c], v))
    assert not bad, bad[:5]


@pytest.mark.parametrize("name", sorted(V.config()["ego_presets"]))
def test_ego_ranking_csv_matches_metrics(name):
    rs = V.csv_rows(f"data/rankings/ego_{name}.csv")
    by = {(e["sinner"], e["name"]): e for e in V.metrics()["egos"]}
    assert [int(x[f"rank_{name}"]) for x in rs] == list(range(1, len(rs) + 1))
    bad = [x["name"] for x in rs if (lambda e: int(x[f"rank_{name}"]) != e[f"rank_{name}"] or x[f"tier_{name}"] != e[f"tier_{name}"]
                                     or abs(float(x[f"score_{name}"]) - round(e[f"score_{name}"], 3)) > 1e-9)(by[(x["sinner"], x["name"])])]
    assert not bad, bad[:5]


def test_mirror_gift_csv():
    """rankings/identity_mirror_gift.csv = metrics.json 의 기프트 포함 거울 던전 순위."""
    rs = V.csv_rows("data/rankings/identity_mirror_gift.csv")
    by = {(r["sinner"], r["title"]): r for r in V.rows()}
    assert [int(x["rank_mirror_gift"]) for x in rs] == list(range(1, len(V.rows()) + 1))
    for x in rs:
        r = by[(x["sinner"], x["title"])]
        assert (int(x["rank_mirror_gift"]), x["tier_mirror_gift"], int(x["rank_holistic"])) == (r["rank_mirror_gift"], r["tier_mirror_gift"], r["rank_holistic"])
        assert float(x["score_mirror_gift"]) == pytest.approx(round(r["score_mirror_gift"], 3), abs=1e-9)
        assert float(x["gift_x"]) == pytest.approx(r["gift_x"], abs=1e-9)


@pytest.mark.parametrize("kw", V.KWS)
def test_keyword_ranking_recompute(kw):
    """rankings/identity_keyword_<키워드>.csv: 키워드를 가진 인격만, score_keyword = 0.5 z(st_키워드) + 0.5 z(score_overall) (그 인격들 안에서 표준화)."""
    sub = [r for r in V.rows() if kw in r["keywords"].split("/")]
    z1, z2 = V.zscores(sub, f"st_{kw}"), V.zscores(sub, "score_overall")
    sc = {r["id"]: 0.5 * z1[r["id"]] + 0.5 * z2[r["id"]] for r in sub}
    by = {(r["sinner"], r["title"]): r["id"] for r in sub}
    rs = V.csv_rows(f"data/rankings/identity_keyword_{kw}.csv")
    ids = [by[(x["sinner"], x["title"])] for x in rs]
    assert set(ids) == set(sc) and len(ids) == len(sc)
    assert [int(x["rank_keyword"]) for x in rs] == list(range(1, len(rs) + 1))
    err = max(abs(float(x["score_keyword"]) - sc[i]) for x, i in zip(rs, ids))
    V.record(f"keyword_score_{kw}", err)
    assert err <= 0.0006
    assert all(sc[a] >= sc[b] for a, b in zip(ids, ids[1:]))


@pytest.mark.parametrize("sin", V.SINS)
def test_sin_ranking_order(sin):
    """rankings/identity_sin_<죄악>.csv: 그 죄악 스킬이 있는 인격만, (죄악 스킬 수 내림차순, rank_overall) 순서."""
    col = f"sin_{sin}"
    sub = sorted((r for r in V.rows() if r[col] > 0), key=lambda r: (-r[col], r["rank_overall"]))
    rs = V.csv_rows(f"data/rankings/identity_sin_{sin}.csv")
    assert [(x["sinner"], x["title"]) for x in rs] == [(r["sinner"], r["title"]) for r in sub]
    assert all(int(x["rank_overall"]) == r["rank_overall"] for x, r in zip(rs, sub))


def test_by_sinner_csv():
    """rankings/identity_by_sinner.csv: 수감자(짝 인격은 '돈키호테·싱클레어' 따로) 안에서 rank_in_sinner 1..k, score_overall 순서."""
    g = collections.defaultdict(list)
    for x in V.csv_rows("data/rankings/identity_by_sinner.csv"):
        g[x["sinner"]].append(x)
    assert sum(len(v) for v in g.values()) == len(V.rows())
    for k, v in g.items():
        assert [int(x["rank_in_sinner"]) for x in v] == list(range(1, len(v) + 1)), k
        sc = [float(x["score_overall"]) for x in v]
        assert sc == sorted(sc, reverse=True), k


def test_unmodeled_audit_csv():
    """rankings/unmodeled_audit.csv 는 종합 판단 순위 순서, 순위·티어·점수가 metrics.json, 미반영 줄 수가 탐색기 gap 값과 같다 (audit.py)."""
    vi = {(r["sinner"], r["title"]): r for r in V.viewer_metrics()["identities"]}
    by = {(r["sinner"], r["title"]): r for r in V.rows()}
    rs = V.csv_rows("data/rankings/unmodeled_audit.csv")
    assert [int(x["rank"]) for x in rs] == list(range(1, len(V.rows()) + 1))
    for x in rs:
        r, v = by[(x["sinner"], x["title"])], vi[(x["sinner"], x["title"])]
        assert (int(x["rank"]), x["tier"]) == (r["rank_holistic"], r["tier_holistic"])
        assert float(x["score"]) == pytest.approx(r["score_holistic"], abs=1e-9)
        assert (float(x["unmodeled_lines"]), float(x["unmodeled_share"])) == (v["gap_n"], v["gap_share"])


def test_rankings_dir_has_exactly_expected_files():
    """README '구성': 기준별(config presets·ego_presets), 수감자별, 키워드 7, 죄악 7, 거울 던전 기프트, 덱, 미반영 집계. 빠짐도 남은 옛 파일도 없다."""
    cfg = V.config()
    exp = {f"identity_{p}.csv" for p in cfg["presets"]} | {f"ego_{p}.csv" for p in cfg["ego_presets"]}
    exp |= {f"identity_keyword_{k}.csv" for k in V.KWS} | {f"identity_sin_{s}.csv" for s in V.SINS}
    exp |= {"identity_by_sinner.csv", "identity_mirror_gift.csv", "deck_tiers.csv", "unmodeled_audit.csv", "unmodeled_by_tier.csv"}
    got = set(os.listdir(os.path.join(V.D, "rankings")))
    assert got == exp, (sorted(got - exp), sorted(exp - got))


def test_unmodeled_by_tier_counts():
    """unmodeled_by_tier.csv 의 S/A/B 'n/총' 분모는 종합 판단 티어별 인격 수."""
    cnt = collections.Counter(r["tier_holistic"] for r in V.rows())
    for x in V.csv_rows("data/rankings/unmodeled_by_tier.csv"):
        for t in "SAB":
            assert int(x[f"{t}_have"].split("/")[1]) == cnt[t]
    # 티어 인원 = 백분위 규칙으로 정해지는 수
    n = len(V.rows())
    exp = collections.Counter(V.tier_of(k, n) for k in range(n))
    assert cnt == exp
    assert math.isclose(cnt["S"] / n, 0.1, abs_tol=1 / n)


@pytest.mark.xfail(strict=True, reason="발견(경미): data/sim.json 의 rank_holistic 은 시뮬 전 첫 score 의 순위라 게시 순위와 198명 중 154명이 다르다 "
                                      "(최대 16칸, 예: 10102 142 vs 152). 이 열을 읽는 곳은 없지만 같은 이름의 열이 두 파일에서 다른 값")
def test_sim_json_rank_matches_published():
    S = V.sim_rows()
    diff = [(i, S[i]["rank_holistic"], r["rank_holistic"]) for i, r in V.by_id().items() if S[i]["rank_holistic"] != r["rank_holistic"]]
    assert not diff, f"{len(diff)}명: {diff[:4]}"
