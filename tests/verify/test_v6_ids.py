"""V6 산출물 일관성 1: 인격·E.G.O·기프트 id 집합과 한국어 이름이 모든 산출물에서 같은가 (2026-12-18 검증).

- 짝 인격(README '짝 인격'): data/identities.json 은 원본 199개, 점수 계열(metrics.json, sim.json, CSV, 탐색기)은 합친 198개.
  인격별 원문 계열(guides.json, md_swap.json, flow/*.md)은 원본 199개.
- 고아 id(어디에도 없는 인격을 가리키는 id)가 없어야 한다.
"""
import collections
import os
import re

import pytest

import _v6_data as V


# ── 짝 인격 ──

def test_pair_merge_shape():
    """짝 인격은 쐐기 사무소 해결사 돈키호테·싱클레어 한 쌍 (README '짝 인격'). 원본 = 합친 행 + 1, 합친 행 이름은 '수감자·수감자'."""
    pairs = [r for r in V.rows() if r.get("pair_ids")]
    assert len(pairs) == 1
    r = pairs[0]
    a, b = (V.raw_ids()[int(x)] for x in r["pair_ids"].split("/"))
    assert {a["sinner_kr"], b["sinner_kr"]} == {"돈키호테", "싱클레어"}
    assert a["title_kr"] == b["title_kr"] == "쐐기 사무소 해결사" == r["title"]
    assert r["id"] == a["id"] and r["slots"] == 2 and r["sinner"] == f"{a['sinner_kr']}·{b['sinner_kr']}"
    assert set(V.raw_ids()) - V.merged_ids() == {b["id"]}
    assert len(V.raw_ids()) == len(V.rows()) + 1


def test_sim_pair_row_names_mate():
    """sim.json 의 짝 인격 행은 남긴 쪽 이름 + sim_pair 로 합친 짝(빠진 쪽)을 적는다 (sim.main)."""
    r = next(r for r in V.rows() if r.get("pair_ids"))
    a, b = (V.raw_ids()[int(x)] for x in r["pair_ids"].split("/"))
    o = V.sim_rows()[r["id"]]
    assert (o["sinner"], o["title"]) == (a["sinner_kr"], a["title_kr"])
    assert o["sim_pair"] == f"{b['title_kr']} {b['sinner_kr']}"


# ── id 집합 ──

MERGED_SOURCES = {
    "data/sim.json": lambda: {o["id"] for o in V.load("data/sim.json")},
    "data/identities.csv": lambda: {int(x["id"]) for x in V.csv_rows("data/identities.csv")},
    "data/gift_sim.json identities": lambda: {int(k) for k in V.load("data/gift_sim.json")["identities"]},
    "data/craft_sync.json": lambda: {int(k) for k in V.load("data/craft_sync.json")["identities"]},
    "viewer/metrics.json identities": lambda: {r["id"] for r in V.viewer_metrics()["identities"]},
    "viewer/details.json (인격)": lambda: {int(k) for k in V.load("viewer/details.json") if int(k) not in V.egos_raw()},
    "data/rankings/unmodeled_audit.csv": lambda: {_name_to_id()[(x["sinner"], x["title"])] for x in V.csv_rows("data/rankings/unmodeled_audit.csv")},
}


def _name_to_id():
    return {(r["sinner"], r["title"]): r["id"] for r in V.rows()}


@pytest.mark.parametrize("name", sorted(MERGED_SOURCES))
def test_merged_id_sets(name):
    """점수 계열 산출물의 인격 id 집합 = metrics.json 의 합친 198개 (빠짐·고아 없음)."""
    got = MERGED_SOURCES[name]()
    assert got == V.merged_ids(), (sorted(got - V.merged_ids())[:5], sorted(V.merged_ids() - got)[:5])


RAW_SOURCES = {
    "data/guides.json": lambda: {int(k) for k in V.load("data/guides.json")},
    "viewer/guides.json": lambda: {int(k) for k in V.load("viewer/guides.json")["guides"]},
    "data/md_swap.json": lambda: {int(k) for k in V.load("data/md_swap.json")},
    "data/flow/*.md": V.flow_ids,
}


@pytest.mark.parametrize("name", sorted(RAW_SOURCES))
def test_raw_id_sets(name):
    """인격 원문 계열 산출물의 id 집합 = identities.json 원본 199개 (짝 인격도 따로)."""
    got = RAW_SOURCES[name]()
    assert got == set(V.raw_ids()), (sorted(got - set(V.raw_ids()))[:5], sorted(set(V.raw_ids()) - got)[:5])


def test_sim_ally_supply_ids_are_known():
    """sim_ally_supply.json 은 아군 버프를 주는 인격만 (원본 id). 모르는 id 가 없어야 한다."""
    ks = {int(k) for k in V.load("data/sim_ally_supply.json")}
    assert ks <= set(V.raw_ids())


def test_craft_ids_are_catalog_and_scored():
    """도상구축 인격 = 게임 도상구축 카탈로그(personalityList) 인격 중 점수가 있는 것 (짝 인격은 합친 id). 카탈로그에 없는 인격만 빠진다."""
    import build   # pipeline/build.py (읽기만)
    src = V.config()["sources"]["static"]
    st = os.path.join(V.ROOT, src["dir"], src["static_path"])
    cat = build.load_json(os.path.join(st, "schema-craft-catalog", "schema-craft-catalog.json"))["list"][0]
    in_cat = {V.pair_alias().get(p["personalityId"], p["personalityId"]) for p in cat["personalityList"]} & V.merged_ids()
    cj = {e["id"] for e in V.load("data/craft.json")["identities"]}
    cc = {int(x["id"]) for x in V.csv_rows("data/craft_identities.csv")}
    assert cj == cc == in_cat
    missing = V.merged_ids() - cj
    # 2026-12-18 기준: 12/10 패치 새 인격 둘(흑수 - 사 필두 뫼르소 10516, 취수야객 싱클레어 11018)은 원본 카탈로그에 아직 없다
    assert all(V.by_id()[i]["updated"] >= "2026-12-10" for i in missing), sorted(missing)


def test_ego_id_sets():
    """E.G.O id: egos.json = metrics.json egos = egos.csv = rankings/ego_*.csv = 탐색기 (미확인 '?' 행은 pending 표시가 있어야 함)."""
    ids = set(V.egos_raw())
    assert {e["id"] for e in V.metrics()["egos"]} == ids
    assert {int(x["id"]) for x in V.csv_rows("data/egos.csv")} == ids
    ve = {e["id"]: e for e in V.viewer_metrics()["egos"]}
    assert set(ve) >= ids and all(ve[k].get("pending") for k in set(ve) - ids)
    for name in V.config()["ego_presets"]:
        rs = V.csv_rows(f"data/rankings/ego_{name}.csv")
        assert len(rs) == len(ids)
    det = {int(k) for k in V.load("viewer/details.json")}
    assert det == V.merged_ids() | ids


def test_skill_passive_rows_per_owner():
    """skills.csv·passives.csv: 원본 인격(199)·E.G.O 마다 스킬·패시브 줄 수가 identities.json·egos.json 과 같다."""
    sk = collections.Counter(int(x["owner_id"]) for x in V.csv_rows("data/skills.csv"))
    ps = collections.Counter(int(x["owner_id"]) for x in V.csv_rows("data/passives.csv"))
    I, E = V.raw_ids(), V.egos_raw()
    assert set(sk) == set(I) | set(E)
    bad = [i for i, v in I.items() if sk[i] != len(v["skills"]) + len(v["extra_skills"]) + len(v["defense_skills"])
           or ps[i] != len(v["passives"]) + len(v["support_passives"])]
    bad += [e for e, v in E.items() if sk[e] != 1 + len(v.get("awakening_next") or []) + (1 if v.get("corrosion") else 0) or ps[e] != len(v["passives"])]
    assert not bad, bad[:5]


def test_gift_references_exist():
    """덱 기프트 묶음·전용·상위 기프트, gift_sim 의 범용 묶음·시뮬 밖·뺀 기프트, 기프트가 짚는 인격이 모두 실제로 있다."""
    G = {g["id"]: g for g in V.load("data/gifts.json")["gifts"]}
    cur = {k for k, g in G.items() if g["current"]}
    gs = V.load("data/gift_sim.json")
    assert set(gs["floor"]) <= cur
    assert {int(k) for k in gs["skip"]} <= set(G) and {int(k) for k in gs["avoid"]} <= set(G)
    bad = []
    for d in V.decks():
        bad += [(d["key"], "bundle", g) for g in d["gift_sim"]["bundle"] if g not in cur]
        bad += [(d["key"], f, g) for f in ("gift_dedicated", "gift_top") for g in d[f] if g not in G]
        bad += [(d["key"], "gift_bundle", g) for g, _, _ in d["gift_bundle"] if g not in G]
    for k, d in gs["decks"].items():
        bad += [(k, "gs_bundle", g) for g in d["bundle"] if g not in cur]
    assert not bad, bad[:5]
    assert {i for g in G.values() for i in g["identities"]} <= set(V.raw_ids())
    assert {int(x["id"]) for x in V.csv_rows("data/gifts.csv")} == set(G)


# ── 이름 ──

def test_names_metrics_match_identities():
    """metrics.json 의 수감자·인격 이름(한/영)이 identities.json 원본과 같다 (짝 인격은 '수감자·수감자')."""
    bad = []
    for r in V.rows():
        ps = [V.raw_ids()[int(x)] for x in str(r.get("pair_ids") or r["id"]).split("/")]
        if r["sinner"] != "·".join(p["sinner_kr"] for p in ps) or r["title"] != ps[0]["title_kr"] or r["title_en"] != ps[0]["title_en"]:
            bad.append((r["id"], r["sinner"], r["title"]))
    assert not bad, bad[:5]


def test_names_everywhere():
    """sim.json, identities.csv, rankings/*.csv, craft_identities.csv, skills.csv, passives.csv, 탐색기의 이름이 metrics.json·identities.json 과 같다."""
    by = V.by_id()
    I = V.raw_ids()
    bad = []
    for o in V.load("data/sim.json"):
        if (o["sinner"], o["title"]) != (I[o["id"]]["sinner_kr"], I[o["id"]]["title_kr"]):
            bad.append(("sim", o["id"]))
    for x in V.csv_rows("data/identities.csv"):
        r = by[int(x["id"])]
        if (x["sinner"], x["title"]) != (r["sinner"], r["title"]):
            bad.append(("identities.csv", x["id"]))
    for x in V.csv_rows("data/craft_identities.csv"):
        r = by[int(x["id"])]
        if (x["sinner"], x["title"]) != (r["sinner"], r["title"]):
            bad.append(("craft", x["id"]))
    names = {(r["sinner"], r["title"]) for r in V.rows()}
    for p in sorted(os.listdir(os.path.join(V.D, "rankings"))):
        if p.startswith("identity_") or p == "unmodeled_audit.csv":
            bad += [(p, x["sinner"], x["title"]) for x in V.csv_rows(f"data/rankings/{p}") if (x["sinner"], x["title"]) not in names]
    for f in ("data/skills.csv", "data/passives.csv"):
        for x in V.csv_rows(f):
            o = int(x["owner_id"])
            if x["owner_type"] == "인격" and (x["sinner"], x["owner"]) != (I[o]["sinner_kr"], I[o]["title_kr"]):
                bad.append((f, o))
            if x["owner_type"] == "E.G.O" and (x["sinner"], x["owner"]) != (V.egos_raw()[o]["sinner_kr"], V.egos_raw()[o]["name_kr"]):
                bad.append((f, o))
    vi = {r["id"]: r for r in V.viewer_metrics()["identities"]}
    bad += [("viewer", i) for i, r in by.items() if (vi[i]["sinner"], vi[i]["title"]) != (r["sinner"], r["title"])]
    assert not bad, bad[:8]


def test_ego_names_everywhere():
    """E.G.O 이름·수감자·등급이 egos.json, metrics.json, egos.csv, rankings/ego_overall.csv 에서 같고, 수감자는 인격 수감자 중 하나."""
    E = V.egos_raw()
    me = {e["id"]: e for e in V.metrics()["egos"]}
    bad = [k for k, e in E.items() if (me[k]["name"], me[k]["sinner"], me[k]["grade"]) != (e["name_kr"], e["sinner_kr"], e["grade"])]
    bad += [x["id"] for x in V.csv_rows("data/egos.csv") if (x["name"], x["sinner"]) != (E[int(x["id"])]["name_kr"], E[int(x["id"])]["sinner_kr"])]
    names = {(e["sinner_kr"], e["name_kr"], e["grade"]) for e in E.values()}
    bad += [(x["sinner"], x["name"]) for x in V.csv_rows("data/rankings/ego_overall.csv") if (x["sinner"], x["name"], x["grade"]) not in names]
    assert not bad, bad[:5]
    assert {e["sinner_kr"] for e in E.values()} <= {i["sinner_kr"] for i in V.raw_ids().values()}


def test_flow_sheets_order_and_content():
    """flow_sheets.md 는 인격별 흐름 시트를 종합 판단 순위 순서로 이어 붙인 것 (flow.py). 순위가 없는 짝 인격 원본은 끝."""
    txt = open(os.path.join(V.D, "flow", "flow_sheets.md"), encoding="utf-8").read()
    order = [int(m.group(1)) for m in re.finditer(r"^## .+ \(id (\d+)\)$", txt, re.M)]
    assert sorted(order) == sorted(V.raw_ids())
    rk = [V.by_id()[i]["rank_holistic"] if i in V.by_id() else 999 for i in order]
    assert rk == sorted(rk)
    for i in order[:20]:
        one = open(os.path.join(V.D, "flow", f"{i}.md"), encoding="utf-8").read()
        assert one in txt


# ── CSV 열 ──

def test_identities_csv_values_match_metrics():
    """identities.csv 의 칸 값 = metrics.json (실수 3자리 반올림, 목록·dict 는 문자열)."""
    by = V.by_id()
    bad = []
    for x in V.csv_rows("data/identities.csv"):
        r = by[int(x["id"])]
        for k, s in x.items():
            v = r.get(k)
            if isinstance(v, bool) or v is None or isinstance(v, (list, dict)):
                continue
            if isinstance(v, float):
                ok = s != "" and abs(float(s) - round(v, 3)) < 1e-9
            else:
                ok = s == str(v)
            if not ok:
                bad.append((r["id"], k, s, v))
    assert not bad, bad[:5]


@pytest.mark.xfail(strict=True, reason="발견: data/identities.csv 가 metrics.json 인격 행의 열 4개를 빠뜨린다: slots·pair_ids(짝 인격 표시), "
                                      "manual(10516·11018 '수치는 팬 사이트 … 손으로 옮김' 출처 메모), dep_sup. "
                                      "score.write_csv 가 첫 행(10101)의 키만 열로 쓰고 extrasaction='ignore' 로 나머지를 버린다 (egos.csv 는 키 합집합을 씀). "
                                      "README '구성': identities.csv = '모든 지표'")
def test_identities_csv_has_all_metric_columns():
    """identities.csv 열 = metrics.json 인격 행 키의 합집합 (일부 행에만 있는 키도)."""
    h = set(V.csv_rows("data/identities.csv")[0])
    keys = {k for r in V.rows() for k in r}
    assert keys <= h, sorted(keys - h)
