"""V6 산출물 일관성 7: 값 상태(NaN·None·범위)와 config·README 구조 주장 (2026-12-18 검증).

- 모든 data/·viewer/ JSON 과 CSV 에 NaN·inf 가 없다.
- None 은 뜻이 정해진 열에만 (변신 없는 인격의 form_rot_dmg, 원본에 시즌이 없는 인격의 season, 합을 못 하는 각성 스킬의 합 승률).
- 확률·비율 열은 0~1, 백분위는 0~100.
- 저장된 presets·assumptions 가 config.json 과 같다 (metrics.json 이 더하는 파생 단위 3개 제외).
"""
import glob
import json
import math
import os

import pytest

import _v6_data as V

JSON_FILES = sorted(os.path.relpath(p, V.ROOT) for p in glob.glob(os.path.join(V.D, "*.json")) + glob.glob(os.path.join(V.V, "*.json")))
CSV_FILES = sorted(os.path.relpath(p, V.ROOT) for p in glob.glob(os.path.join(V.D, "*.csv")) + glob.glob(os.path.join(V.D, "rankings", "*.csv")))


def _nonfinite(o, path, out):
    if isinstance(o, float):
        if not math.isfinite(o):
            out.append(path)
    elif isinstance(o, dict):
        for k, v in o.items():
            _nonfinite(v, f"{path}.{k}", out)
    elif isinstance(o, list):
        for n, v in enumerate(o):
            _nonfinite(v, f"{path}[{n}]", out)
    return out


@pytest.mark.parametrize("rel", JSON_FILES)
def test_json_no_nan_inf(rel):
    """JSON 에 NaN·Infinity 토큰이 없고 (json.dump 기본값은 허용해서 쓸 수 있음) 실수는 모두 유한."""
    tok = []
    with open(os.path.join(V.ROOT, rel), encoding="utf-8") as f:
        o = json.load(f, parse_constant=lambda c: tok.append(c) or 0.0)
    assert not tok, tok[:3]
    bad = _nonfinite(o, "", [])
    assert not bad, bad[:3]


@pytest.mark.parametrize("rel", CSV_FILES)
def test_csv_no_nan_inf(rel):
    bad = [(n, k, v) for n, x in enumerate(V.csv_rows(rel)) for k, v in x.items()
           if isinstance(v, str) and v.strip().lower() in ("nan", "inf", "-inf", "infinity", "-infinity", "none")]
    assert not bad, bad[:3]


def test_none_only_where_defined():
    """metrics.json None: 인격 form_rot_dmg(변신·강화형 없는 인격), season(원본 personality 에 season 이 없는 인격),
    E.G.O awk_clash_win_*(합을 할 수 없는 각성 스킬 can_clash False: 눈부시지 않은 영광, 오혈읍루)."""
    allowed = {"form_rot_dmg", "season"}
    bad = [(r["id"], k) for r in V.rows() for k, v in r.items() if v is None and k not in allowed]
    assert not bad, bad[:5]
    assert all(not r["form_gain"] and not r["form_power_gain"] for r in V.rows() if r["form_rot_dmg"] is None)   # 강화형이 없으면 그 몫도 0
    assert all(V.raw_ids()[r["id"]]["season"] is None for r in V.rows() if r["season"] is None)
    E = V.egos_raw()
    for e in V.metrics()["egos"]:
        for k, v in e.items():
            if v is None:
                assert k.startswith("awk_clash_win") and not E[e["id"]]["awakening"]["can_clash"], (e["id"], k)


PROB_COLS = ("rot_clash_win_cond", "rot_clash_win_sp45", "rot_clash_win_sp0", "rot_clash_eff_cond", "rot_clash_eff_sp45", "rot_clash_eff_sp0",
             "md_rot_clash_win_cond", "md_rot_clash_win_sp45", "unbreak_share", "sup_polar", "ver_self", "ease_base_ratio", "sim_w")
SIM_PROB = ("sim_clash", "sim_clash_strong", "sim_dead", "sim_panic", "sim_unparsed", "sim_transform", "sim_surv")


def test_value_ranges():
    """확률·비율 0~1 (합 승률, 파괴 불가 비율, 시뮬 합 승률·사망·패닉·해석 못 한 비율), 백분위 0~100, 체력 > 0, 속도 최소 ≤ 최대,
    덱 결속·패시브 발동률 0~1, 기프트 8턴 피해 > 0."""
    bad = []
    for r in V.rows():
        bad += [(r["id"], k, r[k]) for k in PROB_COLS if not 0 <= r[k] <= 1]
        bad += [(r["id"], k) for k in r if k.startswith("p_") and not 0 <= r[k] <= 100]
        if r["hp"] <= 0 or r["speed_min"] > r["speed_max"] or r["gift_base_8"] <= 0 or r["gift_8"] <= 0:
            bad.append((r["id"], "hp/speed/gift"))
    for o in V.load("data/sim.json"):
        bad += [(o["id"], k, o[k]) for k in SIM_PROB if o.get(k) is not None and not (-1 <= o[k] <= 1 if k == "sim_surv" else 0 <= o[k] <= 1)]
    for e in V.metrics()["egos"]:
        bad += [(e["id"], k) for k in e if ("clash_win" in k) and e[k] is not None and not 0 <= e[k] <= 1]
    for d in V.decks():
        if not 0 <= d["cohesion"] <= 1 or any(not 0 <= x <= 1 for x in d["passive_rates"].values()):
            bad.append((d["key"], "deck"))
    assert not bad, bad[:5]


def test_saved_presets_and_assumptions_match_config():
    """metrics.json 의 presets·ego_presets = config.json (탐색기용 add 만 더함: 종합 판단 {surv_mix: surv_adj_weight, team_adj: 1}, 거울 던전 계산식 {team_adj: 1}),
    assumptions = config.json assumptions + 파생 단위 (ego_support_unit, gift_unit, gift_sim_unit)."""
    cfg, M = V.config(), V.metrics()
    ADD = {"holistic": {"surv_mix": cfg["assumptions"].get("surv_adj_weight", 0.2), "team_adj": 1.0}, "mirror": {"team_adj": 1.0}}
    for name, p in cfg["presets"].items():
        q = dict(M["presets"][name])
        add = q.pop("add", None)
        assert q == p, name
        assert add == ADD.get(name), name
    assert set(M["presets"]) == set(cfg["presets"])
    assert M["ego_presets"] == cfg["ego_presets"]
    A, CA = M["assumptions"], cfg["assumptions"]
    assert {k: A[k] for k in CA} == CA
    assert set(A) - set(CA) == {"ego_support_unit", "gift_unit", "gift_sim_unit"}


def test_readme_structural_claims():
    """README 구조 주장: 합 표본 24개(clash_panel), 회전 3:2:1(md_swap base), 티어 경계 10/30/60/85%, 대기 cap 0.3, E.G.O 등급 넷,
    덱 E.G.O weight 0.3, 시뮬 비중 0.4, z 자르기 ±2.5, 덱 키워드 5명·소속 4명."""
    cfg, M = V.config(), V.metrics()
    A = cfg["assumptions"]
    assert A["clash_panel_size"] == 24 == len(M["clash_panel"])
    assert {tuple(v["base"]) for v in V.load("data/md_swap.json").values()} == {(3, 2, 1)}
    assert [V.tier_of(k, 100) for k in (9, 10, 29, 30, 59, 60, 84, 85)] == list("SAABBCCD")
    assert cfg["deck"]["standby"]["cap"] == 0.3 and cfg["deck"]["ego"]["weight"] == 0.3 and A["sim_weight"] == 0.4
    assert cfg["deck_min_sinners"] == 5 and cfg["deck"]["min_core_sinners"] == 4 and cfg["deck"]["alias_min_members"] == 3
    assert {e["grade"] for e in V.egos_raw().values()} >= set(V.EGO_GRADES)
    assert all(-2.5 <= r[f"sim_z_{k}"] <= 2.5 for r in V.rows() for k in ("dmg", "kw", "clash", "surv"))
