"""V6 산출물 일관성 4: 덱 (2026-12-18 검증).

게시된 덱 = viewer/metrics.json decks (score --feedback, deck_tiers.csv 와 같은 실행). data/deck_picks.json 은 편성을 고른 두 번째 score 의 기록.
- README '12명 편성': 출전 7 + 대기 5, 수감자 12명 각 1명 (짝 인격은 두 자리), 대기 순서 = 대기 점수 내림차순, 대기도 덱 조건 후보 우선.
- 덱 종류 규칙(출전 7명): 키워드 덱 그 키워드 핵심 수감자 5명 이상, 복합 키워드 5명 이상, 소속 4명 이상, 혼합 덱 소속마다 2~4자리.
- README '덱 E.G.O 편성': 출전 수감자마다 등급별 하나, 그 수감자의 E.G.O, 값 = 종합 점수 + 키워드 맞음 + 이어짐 − (1 − 자원 여유).
- README '덱 점수 = 출전 점수 평균 + 덱 시너지 + 대기 가치 + E.G.O 편성', 거울 던전 = 출전(거울) + 시너지 + 대기(거울) + E.G.O(거울) + 기프트 지원.
"""
import pytest

import _v6_data as V

TOL = 0.0025   # 덱 값은 3자리 반올림 값을 여럿 더한 것


@pytest.fixture(scope="module")
def decks():
    return V.decks()


def test_deck_lineup_12(decks):
    """출전 7자리 + 대기 5자리, 12명 모두 다른 수감자 (짝 인격은 수감자 두 자리)."""
    bad = []
    for d in decks:
        ts = sum(V.slots(i) for i in d["team"])
        bs = sum(V.slots(i) for i in d["bench"])
        sins = [s for i in d["team"] + d["bench"] for s in V.sinners_of(i)]
        if (ts, bs) != (7, 5) or len(set(sins)) != 12 or len(sins) != 12 or d["team_size"] != 7:
            bad.append((d["key"], ts, bs, len(set(sins))))
    assert not bad, bad


@pytest.mark.xfail(strict=True, reason="발견 (2026-12-21 다시 계산한 data): 혼합 덱 '거미집 + 약지 + 중지' 가 소속으로 세면 거미집 5자리 "
                                      "(거미집 5, 약지 3, 중지 3). score.py 혼합 덱은 인격마다 한 소속에만 자리를 매겨 세므로 "
                                      "'거미집 약지 아비'처럼 두 소속인 인격이 겹쳐 README 의 '한 소속이 5자리 이상이면 그 소속 덱' 규칙을 못 거름")
def test_deck_type_rules(decks):
    """덱 종류 규칙은 출전 7명에: 핵심 후보(members)의 출전 자리 수 ≥ 키워드·복합 5 / 소속 4 (config deck_min_sinners, deck.min_core_sinners).
    키워드 덱은 출전 중 그 키워드 인격이 5자리 이상, 혼합 덱은 묶은 소속마다 2자리 이상 5자리 미만."""
    cfg = V.config()
    need = {"keyword": cfg["deck_min_sinners"], "hybrid": cfg["deck_min_sinners"], "assoc": cfg["deck"]["min_core_sinners"]}
    bad = []
    for d in decks:
        mem = {m["id"] for m in d["members"]}
        core = sum(V.slots(i) for i in d["team"] if i in mem)
        if d["type"] in need and core < need[d["type"]]:
            bad.append((d["key"], "core", core))
        if d["type"] == "keyword":
            n = sum(V.slots(i) for i in d["team"] if d["key"] in V.by_id()[i]["keywords"].split("/"))
            if n < cfg["deck_min_sinners"]:
                bad.append((d["key"], "kw", n))
        if d["type"] == "hybrid":
            ka, kb = d["key"].split(" + ")
            n = sum(V.slots(i) for i in d["team"] if {ka, kb} <= set(V.by_id()[i]["keywords"].split("/")))
            if n < cfg["deck_min_sinners"]:
                bad.append((d["key"], "hybrid", n))
        if d["type"] == "assoc":
            n = sum(V.slots(i) for i in d["team"] if any(a == d["key"] or a.startswith(d["key"] + " - ") for a in V.by_id()[i]["associations"].split("/")))
            if n < cfg["deck"]["min_core_sinners"]:
                bad.append((d["key"], "assoc", n))
        if d["type"] == "mixed":
            cnt = {g: sum(V.slots(i) for i in d["team"] if any(a == g or a.startswith(g + " - ") for a in V.by_id()[i]["associations"].split("/")))
                   for g in d["key"].split(" + ")}
            if min(cnt.values()) < 2 or max(cnt.values()) >= 5:
                bad.append((d["key"], "mixed", cnt))
    assert not bad, bad


def test_bench_prefers_core_candidates(decks):
    """대기 규칙(bench_ok): 덱 조건 후보(members)에 그 수감자의 인격이 있으면 대기도 그중에서."""
    bad = []
    for d in decks:
        mem = {m["id"] for m in d["members"]}
        csin = set().union(*[V.sinners_of(c) for c in mem])
        bad += [(d["key"], x) for x in d["bench"] if x not in mem and V.sinners_of(x) & csin]
    assert not bad, bad


def test_bench_order_and_items(decks):
    """대기 순서 = 대기 점수(key) 내림차순, bench_items 는 같은 순서, 자리 번호 pos 는 1부터 자리 수만큼."""
    for d in decks:
        assert [x["id"] for x in d["bench_items"]] == d["bench"], d["key"]
        keys = [x["key"] for x in d["bench_items"]]
        assert keys == sorted(keys, reverse=True), d["key"]
        pos, exp = [x["pos"] for x in d["bench_items"]], []
        p = 1
        for i in d["bench"]:
            exp.append(p)
            p += V.slots(i)
        assert pos == exp, d["key"]


def test_ego_plan(decks):
    """E.G.O 편성: 출전 수감자 전원(짝 인격은 둘), 그 출전 인격, 그 수감자의 E.G.O, 등급마다 하나(있는 등급은 모두),
    값 = E.G.O score_overall + 키워드 맞음 + 이어짐 − (1 − 자원 여유) (config deck.ego 가중치 1), raw = 수감자 값 평균 합 / 7."""
    c = V.config()["deck"]["ego"]
    E = V.egos_raw()
    me = {e["id"]: e for e in V.metrics()["egos"]}
    have = {}
    for e in E.values():
        if e["grade"] in V.EGO_GRADES:
            have.setdefault(e["sinner_kr"], set()).add(e["grade"])
    bad, ev, er = [], 0.0, 0.0
    for d in decks:
        lo = d["ego"]["loadout"]
        tsin = {s for i in d["team"] for s in V.sinners_of(i)}
        if {x[0] for x in lo} != tsin or len(lo) != len(tsin):
            bad.append((d["key"], "sinners"))
        tot = 0.0
        for s, i, picks in lo:
            if i not in d["team"] or s not in V.sinners_of(i):
                bad.append((d["key"], s, i))
            gs = [p[0] for p in picks]
            if len(gs) != len(set(gs)) or set(gs) != have.get(s, set()):
                bad.append((d["key"], s, "grades", gs))
            for g, e, v, a, kw, lk in picks:
                if E[e]["sinner_kr"] != s or E[e]["grade"] != g or not (0 <= a <= 1) or not (0 <= kw <= 1):
                    bad.append((d["key"], s, e))
                ev = max(ev, abs(me[e]["score_overall"] + c["kw_weight"] * kw + c["link_weight"] * lk - c["aff_weight"] * (1 - a) - v))
            tot += sum(p[2] for p in picks) / len(picks)
        er = max(er, abs(tot / 7 - d["ego"]["raw"]))
    V.record("deck_ego_value", ev)
    V.record("deck_ego_raw", er)
    assert not bad, bad[:5]
    assert ev <= 0.012   # 자원 여유·키워드 맞음을 2자리로 저장한 몫
    assert er <= 0.002


def test_ego_score_is_weight_times_raw_minus_ref(decks):
    """ego_score = weight(0.3) x (raw − 기준값): ego_score − 0.3 x raw 가 모든 덱에서 같은 상수 (= −0.3 x 기준값)."""
    w = V.config()["deck"]["ego"]["weight"]
    refs = [d["ego_score"] - w * d["ego"]["raw"] for d in decks]
    V.record("deck_ego_ref_spread", max(refs) - min(refs))
    assert max(refs) - min(refs) <= 0.002


def test_deck_score_parts(decks):
    """team_score = base_score + synergy_bonus + standby_score + ego_score.
    base_score = Σ (score_deck − 소속 의존 할인) x 자리 / 7, mirror_base 는 score_mirror 로 같은 식 (dep_items 의 할인).
    synergy_bonus = synergy_items 합 (상한·하한 없음), standby_score = standby_items 합을 ±cap 으로 자른 값."""
    cap = V.config()["deck"]["standby"]["cap"]
    by = V.by_id()
    e = dict.fromkeys(("team", "base", "mbase", "syn", "sb_raw", "sb"), 0.0)
    bad = []
    for d in decks:
        e["team"] = max(e["team"], abs(d["base_score"] + d["synergy_bonus"] + d["standby_score"] + d["ego_score"] - d["team_score"]))
        dep = {x[0]: -x[4] for x in d["dep_items"]}
        assert set(dep) <= set(d["team"]), d["key"]
        e["base"] = max(e["base"], abs(sum((by[i]["score_deck"] - dep.get(i, 0)) * V.slots(i) for i in d["team"]) / 7 - d["base_score"]))
        e["mbase"] = max(e["mbase"], abs(sum((by[i]["score_mirror"] - dep.get(i, 0)) * V.slots(i) for i in d["team"]) / 7 - d["mirror_base"]))
        e["syn"] = max(e["syn"], abs(sum(x[1] for x in d["synergy_items"]) - d["synergy_bonus"]))
        raw = sum(x[1] for x in d["standby_items"])
        e["sb_raw"] = max(e["sb_raw"], abs(raw - d["standby_raw"]))
        e["sb"] = max(e["sb"], abs(max(-cap, min(cap, d["standby_raw"])) - d["standby_score"]))
        if d["standby_clipped"] != (abs(d["standby_raw"]) > cap):
            bad.append(d["key"])
    for k, v in e.items():
        V.record(f"deck_{k}", v)
    assert not bad
    assert max(e.values()) <= TOL, e


def test_deck_mirror_score_parts(decks):
    """mirror_score − (mirror_base + synergy_bonus + ego_score_m + gift_pts) = 대기 가치(거울) 는 ±cap 안 (대기 거울 값은 따로 저장되지 않음)."""
    cap = V.config()["deck"]["standby"]["cap"]
    rest = [d["mirror_score"] - d["mirror_base"] - d["synergy_bonus"] - d["ego_score_m"] - d["gift_pts"] for d in decks]
    assert all(abs(x) <= cap + TOL for x in rest), [(d["key"], round(x, 3)) for d, x in zip(decks, rest) if abs(x) > cap + TOL]


def test_deck_gift_points(decks):
    """기프트 지원: gift_pts = gift_weight x K x (출전 평균 ln 배율 − 범용만 평균 ln 배율) (gift_sim),
    gift_pts_review = gift_weight x (묶음 값 − 범용 묶음) / 덱 사이 묶음 값 표준편차 x 덱 사이 mirror_base 표준편차,
    gift_score = (묶음 값 − 범용) / (가장 높은 덱 − 범용) (README '거울 던전 E.G.O 기프트')."""
    A = V.metrics()["assumptions"]
    K, W = A["gift_sim_unit"]["k"], V.config()["deck"]["gift_weight"]
    gu = A["gift_unit"]
    raws = [d["gift_raw"] for d in decks]
    _, sdg = V.mean_sd(raws)
    _, sdb = V.mean_sd(d["mirror_base"] for d in decks)
    assert abs(sdg - gu["sd_gift_raw"]) <= 5e-4 and abs(sdb - gu["sd_mirror_base"]) <= 5e-4
    hi = max(raws + [gu["floor"] + 1e-6])
    # K 는 탐색기에 소수 셋째 자리로 반올림돼 있어(score.py gift_sim_unit.k) 그 오차 0.0005 x |Δln| 만큼 더 벌어질 수 있다
    # (12/21 공식 원본으로 다시 계산하면 '진동 + 충전' W|Δln| 3.45 에서 0.00105, 반올림 몫 안).
    e1 = max(abs(W * K * (d["gift_sim"]["mean_lg"] - d["gift_sim"]["mean_lg_floor"]) - d["gift_pts"])
             - 5e-4 * W * abs(d["gift_sim"]["mean_lg"] - d["gift_sim"]["mean_lg_floor"]) for d in decks)
    e2 = max(abs(W * max(0.0, d["gift_raw"] - gu["floor"]) / sdg * sdb - d["gift_pts_review"]) for d in decks)
    e3 = max(abs(round(max(0.0, (d["gift_raw"] - gu["floor"]) / (hi - gu["floor"])), 3) - d["gift_score"]) for d in decks)
    V.record("deck_gift_pts", e1)
    V.record("deck_gift_pts_review", e2)
    V.record("deck_gift_score", e3)
    assert e1 <= 1e-3 and e2 <= 1e-3 and e3 <= 1e-9


def test_deck_ranks_and_tiers(decks):
    """덱 순위·티어(team_score), 거울 던전 순위·티어(mirror_score), 거울 던전 딜 순위(기프트 든 8턴 피해 합)가 1..n, 점수 순서, 백분위 티어."""
    n = len(decks)
    for rk, sc, tr in (("rank", "team_score", "tier"), ("mirror_rank", "mirror_score", "mirror_tier")):
        o = sorted(decks, key=lambda d: d[rk])
        assert [d[rk] for d in o] == list(range(1, n + 1))
        assert all(a[sc] >= b[sc] for a, b in zip(o, o[1:])), rk
        assert all(d[tr] == V.tier_of(d[rk] - 1, n) for d in decks), tr
    o = sorted(decks, key=lambda d: d["gift_sim"]["dmg_rank"])
    assert [d["gift_sim"]["dmg_rank"] for d in o] == list(range(1, n + 1))
    assert all(a["gift_sim"]["team_gift_8"] >= b["gift_sim"]["team_gift_8"] for a, b in zip(o, o[1:]))


def test_deck_aliases_rule(decks):
    """제목의 '= 합친 덱 이름'은 그 소속·키워드가 출전 7명 중 deck.alias_min_members(3)명 이상일 때만 (README '티어')."""
    amin = V.config()["deck"]["alias_min_members"]

    def in_group(r, name):
        tags = [a for a in (r.get("associations") or "").split("/") if a] + [k for k in (r.get("keywords") or "").split("/") if k]
        return all(any(t == p or t.startswith(p + " - ") for t in tags) for p in (x.strip() for x in name.split("+")))
    bad = [(d["key"], a) for d in decks for a in d.get("aliases", []) if sum(1 for i in d["team"] if in_group(V.by_id()[i], a)) < amin]
    assert not bad, bad


def test_gift_sim_decks(decks):
    """gift_sim.json 덱: 편성 = deck_picks.json 출전, 출전 7명이 편성 번호 1~7 을 하나씩(짝 인격은 둘), 팀 합·배율·ln 평균이 인원 값과 맞고,
    게시된 덱의 gift_sim.members 는 편성 번호 순서 (README '편성 순서')."""
    gs = V.load("data/gift_sim.json")["decks"]
    dp = {d["key"]: d for d in V.load("data/deck_picks.json")}
    assert set(gs) == set(dp) == {d["key"] for d in decks}
    e = dict.fromkeys(("tb", "tg", "gain", "mlg", "mlgf"), 0.0)
    for k, g in gs.items():
        assert g["team"] == dp[k]["team"], k
        ms = g["members"]
        assert sorted(m["id"] for m in ms) == sorted(g["team"])
        sl = sorted(x for m in ms for x in (m["slot"] if isinstance(m["slot"], list) else [m["slot"]]))
        assert sl == list(range(1, 8)), (k, sl)
        e["tb"] = max(e["tb"], abs(sum(m["base_8"] for m in ms) - g["team_base_8"]))
        e["tg"] = max(e["tg"], abs(sum(m["gift_8"] for m in ms) - g["team_gift_8"]) / g["team_gift_8"])
        e["gain"] = max(e["gain"], abs(g["team_gift_8"] / g["team_base_8"] - 1 - g["gain"]) / (1 + g["gain"]))
        e["mlg"] = max(e["mlg"], abs(sum(m["lg"] for m in ms) / len(ms) - g["mean_lg"]))
        e["mlgf"] = max(e["mlgf"], abs(sum(m["floor_lg"] for m in ms) / len(ms) - g["mean_lg_floor"]))
    for d in decks:
        first = [min(m[5]) if isinstance(m[5], list) else m[5] for m in d["gift_sim"]["members"]]
        assert first == sorted(first), d["key"]
    for k, v in e.items():
        V.record(f"gift_sim_deck_{k}", v)
    assert e["tb"] <= 0.5 and e["tg"] <= 1e-4 and e["gain"] <= 2e-3 and e["mlg"] <= 1e-4 and e["mlgf"] <= 1e-4


def test_deck_tiers_csv_matches_published(decks):
    """rankings/deck_tiers.csv 한 줄 = 게시된 덱 하나 (순위 순서, 이름 '= 별칭', 점수·순위·티어, 출전·대기 '수감자 인격' 문자열, E.G.O 편성 이름)."""
    by = V.by_id()
    en = {e["id"]: e["name_kr"] for e in V.egos_raw().values()}
    rs = V.csv_rows("data/rankings/deck_tiers.csv")
    o = sorted(decks, key=lambda d: d["rank"])
    assert len(rs) == len(o)
    bad = []
    for x, d in zip(rs, o):
        exp = {"rank": str(d["rank"]), "tier": d["tier"], "deck": d["key"] + "".join(f" (= {a})" for a in d.get("aliases", [])),
               "team_score": str(d["team_score"]), "mirror_rank": str(d["mirror_rank"]), "mirror_tier": d["mirror_tier"], "mirror_score": str(d["mirror_score"]),
               "ego_score": str(d["ego_score"]), "standby_score": str(d["standby_score"]), "gift_pts": str(d["gift_pts"]),
               "team": " / ".join(f"{by[i]['sinner']} {by[i]['title']}" for i in d["team"]),
               "bench": " / ".join(f"{n}. {by[i]['sinner']} {by[i]['title']}" for n, i in enumerate(d["bench"], 1)),
               "ego": " / ".join(f"{s} " + ",".join(f"{g[0]} {en[g[1]]}" for g in ps) for s, _, ps in d["ego"]["loadout"]),
               "mirror_dmg_rank": str(d["gift_sim"]["dmg_rank"])}
        bad += [(d["key"], k, x[k][:40], v[:40]) for k, v in exp.items() if x[k] != v]
    assert not bad, bad[:5]


def test_deck_picks_lineup_matches_published(decks):
    """data/deck_picks.json(편성을 고른 실행)과 게시된 덱(--feedback)의 덱 목록·출전·대기·E.G.O 편성이 같다 (README: --feedback 은 편성을 그대로 둔다)."""
    dp = {d["key"]: d for d in V.load("data/deck_picks.json")}
    assert set(dp) == {d["key"] for d in decks}
    for d in decks:
        p = dp[d["key"]]
        # 대기 5명은 실행마다 대기 값 순으로 다시 줄 세운다(synergy.Standby.order). --feedback 은 점수가 바뀌어 비슷한 두 명 순서가
        # 뒤집힐 수 있으므로(12/21 공식 원본 재계산의 '약지' 11217·11018) 대기는 명단으로 견준다.
        assert (p["team"], sorted(p["bench"]), p["ego"]["loadout"], p["type"]) == (d["team"], sorted(d["bench"]), d["ego"]["loadout"], d["type"]), d["key"]


@pytest.mark.xfail(strict=True, reason="발견(경미): data/deck_picks.json 의 점수·순위는 두 번째 score 의 값이라 게시된 덱(--feedback, deck_tiers.csv·탐색기)과 다르다. "
                                      "38개 덱 전부 mirror_score·gift_pts 가 다르고 35개가 mirror_rank 가 다르다 (예: 시지프 mirror_rank 15 vs 게시 2, mirror_score 2.209 vs 4.495)")
def test_deck_picks_scores_match_published(decks):
    """data/deck_picks.json 의 점수·순위 열이 게시된 값과 같다 (같은 덱을 두 파일이 다르게 적지 않는다)."""
    dp = {d["key"]: d for d in V.load("data/deck_picks.json")}
    diff = [(d["key"], f, dp[d["key"]].get(f), d.get(f)) for d in decks
            for f in ("team_score", "rank", "tier", "mirror_score", "mirror_rank", "mirror_tier", "gift_pts", "base_score", "standby_score")
            if dp[d["key"]].get(f) != d.get(f)]
    assert not diff, f"{len(diff)}칸 다름, 예: {diff[:4]}"
