"""V6 산출물 일관성 5: 도상구축 산출물 (craft.json, craft_*.csv, craft_sync.json) (2026-12-18 검증).

- README '도상구축 (베타)': 동기화 1~3단계 점수는 4단계 실행의 표준화 눈금으로 다시 합친 종합 판단, 4단계 값은 공식 점수와 같아야 한다.
- 도상구축 덱은 덱 탭(게시된 덱)의 편성 그대로, craft.json 의 md_rank·md_score 는 덱 탭의 순위·점수(기존 전투).
- 동기화 단계 검증 일부는 사본에서 build.py 만 동기화 1단계로 다시 돌린다 (0.5초, data/ 는 건드리지 않음).
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

import _v6_data as V


def _craft():
    return V.load("data/craft.json")


def test_craft_scores_match_holistic():
    """도상구축 인격 점수·순위 = 종합 판단 score_holistic·rank_holistic, craft_sync s4 = score_holistic, 4단계 되짚기 오차 ≤ 0.01."""
    by = V.by_id()
    cs = V.load("data/craft_sync.json")
    assert cs["meta"]["check_err"] <= 0.01
    for e in _craft()["identities"]:
        r = by[e["id"]]
        assert e["score"] == round(r["score_holistic"], 4) and e["rank"] == r["rank_holistic"], e["id"]
    for k, v in cs["identities"].items():
        assert v["s4"] == round(by[int(k)]["score_holistic"], 4), k
    for x in V.csv_rows("data/craft_identities.csv"):
        r = by[int(x["id"])]
        assert float(x["score_holistic"]) == pytest.approx(round(r["score_holistic"], 4), abs=1e-9) and int(x["rank_holistic"]) == r["rank_holistic"]


def test_craft_sync_columns():
    """craft.json sync = craft_sync s1~s4 + 상성 보정 d_match, sync_solo ≈ sync (덱 결속이 빠져 4단계 solo = holistic − 소속 아군 할인), 설명문 비율 text 는 0~1 이고 단계마다 줄지 않음,
    craft_score 는 sync 사이 보간값, craft_rank 는 craft_score 순서, craft_identities.csv 의 sync1~4 = sync."""
    cs = V.load("data/craft_sync.json")["identities"]
    csv_, by = {int(x["id"]): x for x in V.csv_rows("data/craft_identities.csv")}, V.by_id()
    err = 0.0
    for e in _craft()["identities"]:
        o = cs[str(e["id"])]
        err = max(err, max(abs(e["sync"][u - 1] - (o[f"s{u}"] + e["d_match"])) for u in (1, 2, 3, 4)))
        if not by[e["id"]].get("dep_score"):   # 소속 의존 인격은 단계마다 할인(team_adj)이 달라 아래에서 4단계만
            assert max(abs(a - b) for a, b in zip(e["sync"], e["sync_solo"])) <= 0.0025, e["id"]
        assert abs(e["sync"][3] - e["sync_solo"][3] - by[e["id"]]["team_adj"]) <= 0.0025, e["id"]
        t = [o[f"text{u}"] for u in (1, 2, 3)]
        assert all(0 <= x <= 1 for x in t) and t == sorted(t), (e["id"], t)
        assert e["text"] == t
        assert min(e["sync"]) - 1e-9 <= e["craft_score"] <= max(e["sync"]) + 1e-9, e["id"]
        assert [float(csv_[e["id"]][f"sync{u}"]) for u in (1, 2, 3, 4)] == e["sync"]
        assert (float(csv_[e["id"]]["craft_score"]), int(csv_[e["id"]]["craft_rank"])) == (e["craft_score"], e["craft_rank"])
    V.record("craft_sync_plus_match", err)
    assert err <= 0.0016
    o = sorted(_craft()["identities"], key=lambda e: e["craft_rank"])
    assert [e["craft_rank"] for e in o] == list(range(1, len(o) + 1))
    assert all(a["craft_score"] >= b["craft_score"] for a, b in zip(o, o[1:]))


def test_craft_decks_match_published():
    """도상구축 덱 = 덱 탭의 덱 (편성·대기·종류·별칭 같음), md_rank·md_score = 덱 탭 순위·team_score, synergy = synergy_bonus,
    순위 = 제5도상 값(final = seg_v[4]) 순서, craft_decks.csv 와 같음."""
    pub = {d["key"]: d for d in V.decks()}
    cd = _craft()["decks"]
    assert {d["key"] for d in cd} == set(pub)
    for d in cd:
        p = pub[d["key"]]
        assert (d["team"], d["bench"], d["type"], d.get("aliases")) == (p["team"], p["bench"], p["type"], p.get("aliases")), d["key"]
        assert (d["md_rank"], d["md_score"], d["synergy"]) == (p["rank"], p["team_score"], p["synergy_bonus"]), d["key"]
        assert len(d["seg_v"]) == 5 and d["final"] == d["seg_v"][-1]
        assert 0 <= d["complete"] <= 1 and 0 <= d["gathered"] <= 1 and 1 <= d["avg_sync"] <= 4
    o = sorted(cd, key=lambda d: d["rank"])
    assert [d["rank"] for d in o] == list(range(1, len(o) + 1))
    assert all(a["final"] >= b["final"] for a, b in zip(o, o[1:]))
    rs = V.csv_rows("data/craft_decks.csv")
    assert [(x["deck"], int(x["rank"]), int(x["md_rank"]), float(x["seg5"])) for x in rs] == [(d["key"], d["rank"], d["md_rank"], d["seg_v"][4]) for d in o]


def test_craft_starts_valid():
    """시작 편성(starts, kw_runs.start, decks.start): 인격 4자리, 수감자 중복 없음, 코스트 합 ≤ 시작 예산 (README '시작 편성')."""
    cj = _craft()
    E = {e["id"]: e for e in cj["identities"]}
    budget, size = cj["meta"]["start_budget"], cj["meta"]["start_size"]
    teams = [(s["team"], s.get("cost")) for s in cj["starts"]] + [(v["start"], None) for v in cj["kw_runs"].values()] + [(d["start"], d["start_cost"]) for d in cj["decks"]]
    bad = []
    for t, cost in teams:
        sins = [s for i in t for s in V.sinners_of(i)]
        c = sum(E[i]["cost_sum"] for i in t)
        if len(sins) != size or len(set(sins)) != size or c > budget or (cost is not None and cost != c):
            bad.append((t, cost, c))
    assert not bad, bad[:3]
    assert set(cj["kw_runs"]) == set(V.KWS)


def test_craft_identity_costs_from_catalog():
    """코스트 = 카탈로그 personalityList 의 cost (짝 인격은 둘의 합 cost_sum, 분류는 큰 쪽 cost)."""
    import build
    src = V.config()["sources"]["static"]
    st = os.path.join(V.ROOT, src["dir"], src["static_path"])
    cat = build.load_json(os.path.join(st, "schema-craft-catalog", "schema-craft-catalog.json"))["list"][0]
    costs = {}
    for p in cat["personalityList"]:
        costs.setdefault(V.pair_alias().get(p["personalityId"], p["personalityId"]), []).append(p["cost"])
    for e in _craft()["identities"]:
        assert sorted(e["costs"]) == sorted(costs[e["id"]]) and e["cost"] == max(e["costs"]) and e["cost_sum"] == sum(e["costs"]), e["id"]


def _nonmono(tol):
    out = []
    for k, v in V.load("data/craft_sync.json")["identities"].items():
        s = [v[f"s{u}"] for u in (1, 2, 3, 4)]
        if any(a > b + tol for a, b in zip(s, s[1:])):
            out.append((int(k), s))
    return out


@pytest.mark.xfail(strict=True, reason="발견: 동기화 단계가 오르는데 도상구축 단계 점수가 내려가는 인격 19명(0.005 넘게 17명, 0.02 넘게 11명). "
                                      "예: 10311 동부 섕크 협회 3과 돈키호테 s1 −0.340 → s2 −0.539 (합 0.174 → −0.375), 10606 W사 2등급 정리 요원 홍루 −1.068 → −1.191, "
                                      "11007 어금니 보트 센터 해결사 싱클레어 s2 −1.562 → s3 −1.568. 게임에서 동기화는 수치를 내리지 않는다 (data/craft_sync.json)")
def test_craft_sync_stage_scores_monotone(outdir):
    """같은 4단계 눈금이면 동기화 1 ≤ 2 ≤ 3 ≤ 4 단계 점수 (허용 0.005)."""
    bad = _nonmono(0.005)
    with open(os.path.join(outdir, "v6_craft_sync_nonmono.json"), "w", encoding="utf-8") as f:
        json.dump([[i, V.by_id()[i]["sinner"], V.by_id()[i]["title"], s] for i, s in _nonmono(0.0)], f, ensure_ascii=False, indent=0)
    assert not bad, f"{len(bad)}명: {bad[:4]}"


def _build_uptie(root, u):
    """사본(root)에 pipeline·manual 을 복사하고 config uptie = u 로 build.py 만 돌린다. 반환: 그 단계 identities.json 목록."""
    os.makedirs(os.path.join(root, "data"), exist_ok=True)
    for sub in ("pipeline", "manual"):
        shutil.copytree(os.path.join(V.ROOT, sub), os.path.join(root, sub), ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
    if not os.path.exists(os.path.join(root, "sources")):
        os.symlink(os.path.join(V.ROOT, "sources"), os.path.join(root, "sources"))
    cfg = json.load(open(os.path.join(V.ROOT, "config.json"), encoding="utf-8"))
    cfg["assumptions"]["uptie"] = u
    json.dump(cfg, open(os.path.join(root, "config.json"), "w", encoding="utf-8"), ensure_ascii=False)
    subprocess.run([sys.executable, os.path.join(root, "pipeline", "build.py")], check=True, capture_output=True, cwd=root, timeout=120)
    return json.load(open(os.path.join(root, "data", "identities.json"), encoding="utf-8"))


@pytest.fixture(scope="module")
def uptie12(tmp_path_factory):
    return {u: _build_uptie(str(tmp_path_factory.mktemp(f"v6_u{u}")), u) for u in (1, 2)}


@pytest.mark.xfail(strict=True, reason="발견: craft_sync 는 동기화 단계마다 계산 전체를 다시 돌려 합 승률 상대 표본(clash panel 24개)도 그 단계 인격으로 만든다. "
                                      "표본 기대 위력이 1단계 6.88 · 2단계 6.90 · 3단계 8.33 · 4단계 8.60 이라 1~2단계 합 기준은 약한 상대에게 잰 값을 4단계 눈금에 올린다 "
                                      "(예: 10108 의 4단계 S1 합 승률이 1단계 표본 상대 0.907, 4단계 표본 상대 0.758)")
def test_craft_sync_clash_panel_same_scale(uptie12):
    """'4단계와 같은 눈금' 이면 단계 점수의 합 승률도 같은 상대(4단계 표본)로 재야 한다: 1단계 실행이 쓰는 표본 = metrics.json clash_panel."""
    import score
    A = V.config()["assumptions"]
    p1 = [{"base": e[0], "coins": list(e[1])} for e in score.build_panel(uptie12[1], A["clash_panel_size"])]
    p4 = V.metrics()["clash_panel"]
    assert len(p4) == A["clash_panel_size"]
    m = lambda p: sum(x["base"] + 0.5 * sum(x["coins"]) for x in p) / len(p)
    assert abs(m(p1) - m(p4)) < 0.1, (round(m(p1), 3), round(m(p4), 3))


@pytest.mark.xfail(strict=True, reason="발견: 시뮬이 더 강한 동기화 2단계 키트에서 더 낮은 값을 낸다. 같은 전역·같은 지표 행·씨앗으로 "
                                      "10606 W사 2등급 정리 요원 홍루 sim_dmg 9.96 → 5.16, 합 0.285 → 0.153 (2단계: 충전 +3, 합 위력 +2, 패시브 추가). "
                                      "10311 은 21.96 → 17.81. 씨앗 1~3 에서도 같은 방향, 속도 차이 때문은 아님 (원인 미확정, 시뮬 담당 확인 필요)")
def test_sim_not_lower_for_stronger_uptie(env, uptie12):
    """동기화 2단계 키트(1단계 키트에 수치·패시브만 더함)로 돌린 보스 시뮬 턴당 피해가 1단계보다 10% 넘게 낮지 않다."""
    sim = env.sim
    rows = env.rows()
    out = {}
    saved = {k: sim.NEVER[k] for k in (10606, 10311) if k in sim.NEVER}  # 다른 테스트에 영향 없게 되돌린다
    try:
        for iid in (10606, 10311):
            v = []
            for u in (1, 2):
                i = next(x for x in uptie12[u] if x["id"] == iid)
                sim.NEVER.pop(iid, None)
                b = sim.run_identity(i, rows[iid], "boss", env.defs(), seed=iid, trials=200)
                v.append(round(b["sim_dmg"], 2))
            out[iid] = v
    finally:
        for k in (10606, 10311):
            sim.NEVER.pop(k, None)
        sim.NEVER.update(saved)
    assert all(v[1] >= 0.9 * v[0] for v in out.values()), out
