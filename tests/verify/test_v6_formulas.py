"""V6 산출물 일관성 3: 저장된 구성 값과 config 가중치로 파생 값을 다시 계산해 저장된 값과 맞춘다 (2026-12-18 검증).

- README '종합 판단', '전투 시뮬레이션 3단계: 점수에 섞기', '덱 시너지 점수'(K), '거울 던전 E.G.O 기프트', '거울 던전 스킬 교체' 의 식.
- 허용 오차는 저장 반올림(3~4자리) 몫만. 최대 절대 오차는 V.record 로 남긴다 (/tmp/limbus_verify_out/v6_recompute.json).
"""
import math
import os
import statistics

import pytest

import _v6_data as V


@pytest.mark.parametrize("kind,name", [("id", p) for p in sorted(V.config()["presets"])] + [("ego", p) for p in sorted(V.config()["ego_presets"])])
def test_preset_scores_recompute(kind, name):
    """score_<기준> = Σ 가중치 x z(지표) / Σ 가중치 (config presets). 생존은 + 0.5 x 직접 읽은 생존 보정, 종합 판단은 + 0.2 x surv_mix.
    종합 판단·거울 던전은 소속 아군 할인 team_adj, E.G.O 는 필요 자원 감점 cost_pen (config 의 add) 을 그대로 더한다 (2026-12-12)."""
    cfg = V.config()
    rs = V.rows() if kind == "id" else V.metrics()["egos"]
    p = (cfg["presets"] if kind == "id" else cfg["ego_presets"])[name]
    W = p["weights"]
    bonus = set(p.get("bonus", []))
    tot = sum(w for k, w in W.items() if k not in bonus) or sum(W.values())
    Z = {k: V.zscores(rs, k) for k in W}
    sw = cfg["assumptions"].get("surv_adj_weight", 0.2)
    err = 0.0
    for r in rs:
        s = sum(w * (max(0.0, Z[k][r["id"]]) if k in bonus else Z[k][r["id"]]) for k, w in W.items()) / tot
        if kind == "id" and name == "survival":
            s += 0.5 * r.get("adj_surv", 0.0)
        if kind == "id" and name == "holistic":
            s += sw * r["surv_mix"]
        if kind == "id" and name in ("holistic", "mirror"):
            s += r["team_adj"]
        s += sum(a * (r.get(k) or 0.0) for k, a in (p.get("add") or {}).items())
        err = max(err, abs(s - r[f"score_{name}"]))
    V.record(f"score_{kind}_{name}", err)
    assert err <= 2e-4   # c_* 를 3자리로 저장한 몫 (가중 평균이라 최대 약 1e-4)


@pytest.mark.parametrize("rel", ["data/metrics.json", "data/metrics_solo.json"])
def test_presets_declare_every_term_they_add(rel):
    """탐색기는 metrics.json 의 presets(비중 + add)만 보고 순위를 다시 매긴다. score.py 가 점수에 더한 몫이 add 에 빠지면 화면 순위가 표와 어긋난다
    (2026-12-23: 소속 아군 할인 team_adj 가 거울 던전 계산식 기준의 add 에 없어 고급 설정에서만 순위가 달랐다)."""
    M = V.load(rel)
    rs, bad = M["identities"], {}
    for name, p in M["presets"].items():
        if name == "survival":   # 알려진 발견 (test_browser_survival_criterion_matches)
            continue
        W, tot = p["weights"], sum(p["weights"].values())
        Z = {k: V.zscores(rs, k) for k in W}
        d = max((abs(sum(w * Z[k][r["id"]] for k, w in W.items()) / tot + sum(a * (r.get(k) or 0.0) for k, a in (p.get("add") or {}).items())
                     - r[f"score_{name}"]), r["id"]) for r in rs)
        if d[0] > 1e-3:   # 지표를 3자리로 저장한 몫 (화면 검사 SCORE_TOL 과 같게)
            bad[name] = d
    assert not bad, bad


def test_holistic_shares_and_solo():
    """README: 종합 판단 비중 피해 0.28, 합 0.22, 키워드 0.15, 지원 0.175 를 합 0.825 로 나눈 실제 몫 33.9/26.7/18.2/21.2%, 덱 결속 없음,
    score_holistic = score_solo + 소속 아군 할인 team_adj (2026-12-12 두 기준, 덱 바탕인 score_solo 는 실제 편성으로 따로 던다)."""
    p = V.config()["presets"]["holistic"]
    W = p["weights"]
    assert W == {"c_damage": 0.28, "c_clash": 0.22, "c_keyword": 0.15, "c_support": 0.175}
    tot = sum(W.values())
    assert [round(100 * W[k] / tot, 1) for k in ("c_damage", "c_clash", "c_keyword", "c_support")] == [33.9, 26.7, 18.2, 21.2]
    assert V.metrics()["presets"]["holistic"].get("add") == {"surv_mix": V.config()["assumptions"].get("surv_adj_weight", 0.2), "team_adj": 1.0}
    assert all(r["team_adj"] <= 0 for r in V.rows()) and any(r["team_adj"] < 0 for r in V.rows())
    err = max(abs(r["score_solo"] + r["team_adj"] - r["score_holistic"]) for r in V.rows())
    V.record("score_solo_vs_holistic", err)
    assert err <= 1.5e-4


@pytest.mark.parametrize("rel", ["data/metrics.json", "data/metrics_solo.json"])
def test_ally_discount_recompute(rel):
    """소속 아군 할인 team_adj (README '소속 아군 가정 두 기준'): 아군이 없으면 dep_own 전부, 모자라면 그만큼, 혼자 기준은 짝 인격 말고는 아군 0.
    dep_own = 덱 할인 몫 dep_score 에서 지원 몫만 인격 점수 기준으로 바꾼 값. 인격 점수의 지원에는 시뮬이 w 만큼 섞이므로 계산식 비중 (1 − w) 만 뺀다."""
    rs = V.load(rel)["identities"]
    W = V.config()["presets"]["holistic"]["weights"]
    ws = W["c_support"] / sum(W.values())
    nos = {"sup_passive_ally": 0.3, "sup_skill_ally": 0.2, "sup_debuffs": 0.15, "sup_polar": 0.2}
    sd = {k: statistics.pstdev(r[k] for r in rs) for k in ("sup_passive_ally", "sup_skill_ally", "c_support", "c_support_nos")}
    comb = {}
    for c, parts in (("c_support_nos", nos), ("c_support", {**nos, "sup_support_ally": 0.15})):
        zs = {k: V.zscores(rs, k) for k in parts}
        comb[c] = statistics.pstdev(sum(w * zs[k][r["id"]] for k, w in parts.items()) for r in rs)

    def drop(f, x):
        return max(0.0, f) - max(0.0, f - x)
    err, n = 0.0, 0
    for r in rs:
        if not r["dep_fam"]:
            assert r["team_adj"] == 0 == r["dep_own"], r["id"]
            continue
        have = r.get("team_have", 0)
        assert have or r["team_adj"] == -r["dep_own"], r["id"]
        assert -r["dep_own"] <= r["team_adj"] <= 0, r["id"]
        assert "solo" not in rel or have == (1 if r.get("pair_ids") else 0), r["id"]
        if not r["dep_score"]:
            continue
        lines = 0.3 * r["dep_sup_pa"] / sd["sup_passive_ally"] + 0.2 * r["dep_sup_sk"] / sd["sup_skill_ally"]
        adj, w = r["adj_sup"] if r["dep_fam"] in r["adj_note"] else 0.0, r["sim_w"]
        before = (r["c_support"] - w * max(0.0, r["sim_z_sup"])) / (1 - w)   # 시뮬을 섞기 전 지원
        want = r["dep_score"] - ws * drop(r["c_support_nos"], lines / comb["c_support_nos"] + adj) / sd["c_support_nos"] \
            + ws * (1 - w) * drop(before, lines / comb["c_support"] + adj) / sd["c_support"]
        err, n = max(err, abs(max(0.0, want) - r["dep_own"])), n + 1
    V.record(f"dep_own_{os.path.basename(rel)}", err)
    assert n >= 15 and err <= 0.003   # dep_score·c_* 를 3자리로 저장한 몫


def test_score_deck_formula():
    """출전 점수 score_deck = score_solo − (지원 비중 / 비중 합) x (z(c_support) − z(c_support_nos)) (서포트 패시브 몫을 뺌, README '덱 점수')."""
    W = V.config()["presets"]["holistic"]["weights"]
    f = W["c_support"] / sum(W.values())
    z1, z2 = V.zscores(V.rows(), "c_support"), V.zscores(V.rows(), "c_support_nos")
    err = max(abs(r["score_solo"] - f * (z1[r["id"]] - z2[r["id"]]) - r["score_deck"]) for r in V.rows())
    V.record("score_deck", err)
    assert err <= 2e-4


def test_sim_weight():
    """sim_w = sim_weight(0.4) x (1 − sim_unparsed) x (팀 공용 자원 인격 0.5)."""
    A = V.config()["assumptions"]
    S = V.sim_rows()
    err = max(abs(round(V.sim_weight(S[r["id"]], A), 3) - r["sim_w"]) for r in V.rows())
    V.record("sim_w", err)
    assert err <= 1e-9
    assert all(0 <= r["sim_w"] <= A["sim_weight"] for r in V.rows())


@pytest.mark.parametrize("k", ["dmg", "kw", "clash", "surv", "sup"])
def test_sim_z_recompute(k):
    """sim_z_* = (시뮬 값 − 평균) / 표준편차 를 ±2.5 로 자른 값 (sim.json 에서 다시 계산). 자르기 전 z 는 평균 0, 표준편차 1."""
    A = V.config()["assumptions"]
    S = V.sim_rows()
    vals = {r["id"]: V.sim_value(r, S[r["id"]], k, A) for r in V.rows()}
    mu, sd = statistics.mean(vals.values()), statistics.pstdev(vals.values())
    z = {i: (v - mu) / sd for i, v in vals.items()}
    err = max(abs(round(max(-2.5, min(2.5, z[r["id"]])), 3) - r[f"sim_z_{k}"]) for r in V.rows())
    V.record(f"sim_z_{k}", err)
    assert err <= 1e-9
    assert all(-2.5 <= r[f"sim_z_{k}"] <= 2.5 for r in V.rows())
    m, s = V.mean_sd(r[f"sim_z_{k}"] for r in V.rows())
    assert abs(m) < 0.05 and abs(s - 1) < (0.1 if k == "sup" else 0.05)   # 팀 기여는 위로 긴 분포라 ±2.5 에서 더 잘린다


def test_support_recompute():
    """지원 = (1 − w) x (줄 수 계산식(상한 2.5) + 직접 읽은 보정) + w x 팀 기여 z, 두 몫 모두 0 아래는 0 (2026-12-23 "지원을 실제 팀 기여로")."""
    parts = {"sup_passive_ally": 0.3, "sup_support_ally": 0.15, "sup_skill_ally": 0.2, "sup_debuffs": 0.15, "sup_polar": 0.2}
    zs = {k: V.zscores(V.rows(), k) for k in parts}
    raw = [{"id": r["id"], "raw": sum(w * zs[k][r["id"]] for k, w in parts.items())} for r in V.rows()]
    z = V.zscores(raw, "raw")
    err = max(abs((1 - r["sim_w"]) * max(0.0, min(z[r["id"]], 2.5) + r["adj_sup"]) + r["sim_w"] * max(0.0, r["sim_z_sup"]) - r["c_support"]) for r in V.rows())
    V.record("c_support", err)
    assert err <= 3e-3   # sim_w·sim_z_sup·계산식 몫을 3자리로 저장한 몫


def test_surv_mix():
    """생존 보정 자리 surv_mix = (1 − w) x 직접 읽은 생존 보정 + w x sim_z_surv."""
    err = max(abs((1 - r["sim_w"]) * r["adj_surv"] + r["sim_w"] * r["sim_z_surv"] - r["surv_mix"]) for r in V.rows())
    V.record("surv_mix", err)
    assert err <= 1.5e-3   # sim_w·sim_z_surv 를 3자리로 저장한 몫


@pytest.mark.parametrize("c,k,adj", [("c_damage", "dmg", "adj_dmg"), ("c_keyword", "kw", "adj_kw"), ("c_clash", "clash", "adj_clash")])
def test_criterion_formula_part_capped(c, k, adj):
    """기준 점수 = (1 − w) x (계산식 + 직접 읽은 보정) + w x 시뮬 z. 계산식 몫은 2.5 상한 (README '종합 판단 보정', 보정은 상한 뒤에 더함)."""
    mx = max(((r[c] - r["sim_w"] * r[f"sim_z_{k}"]) / (1 - r["sim_w"]) - r[adj], r["id"]) for r in V.rows())
    assert mx[0] <= 2.5 + 0.005, mx


def test_additive_criteria_floor_and_percentiles():
    """덱 결속·패시브·지원은 가산 기준이라 0 미만이 없다. 백분위 p_* 는 0~100, 자르지 않는 기준은 c_* 순서와 같다."""
    for c in ("c_cohesion", "c_support", "c_support_nos"):
        assert min(r[c] for r in V.rows()) >= 0.0
    for r in V.rows():   # 줄 수 계산식 몫의 상한 2.5 (서포트 패시브를 뺀 값에는 시뮬을 섞지 않는다)
        assert r["c_support_nos"] - r["adj_sup"] <= 2.5 + 0.001 or r["c_support_nos"] == 0
    for c in ("damage", "clash", "keyword", "support", "versatile", "ease"):
        o = sorted(V.rows(), key=lambda r: r["p_" + c])
        assert 0 == o[0]["p_" + c] and o[-1]["p_" + c] == 100
        # 백분위는 정수로 반올림되어 같은 p 안의 순서는 정해지지 않는다: p 가 작으면 c 도 작거나 같다
        hi = {}
        for r in o:
            hi[r["p_" + c]] = max(hi.get(r["p_" + c], -9e9), r["c_" + c])
        lo = {}
        for r in o:
            lo[r["p_" + c]] = min(lo.get(r["p_" + c], 9e9), r["c_" + c])
        ps = sorted(hi)
        assert all(hi[a] <= lo[b] + 1e-9 for a, b in zip(ps, ps[1:])), c


def test_k_slope_recompute():
    """K (README '덱 시너지 점수': score_solo 를 log(시뮬 턴당 피해)에 회귀한 기울기) = assumptions.gift_sim_unit.k."""
    k = V.kslope()
    st = V.metrics()["assumptions"]["gift_sim_unit"]["k"]
    V.record("K_slope", abs(k - st))
    assert abs(k - st) <= 5e-4


def test_identity_gift_fields():
    """인격 기프트 열 = gift_sim.json identities 값, c0 = 범용만 ln 배율 평균. 거울 던전 점수 score_mirror_gift = 종합 점수 + md_swap_pts + gift_pts_id,
    md_swap_pts = K x ln(1 + 스킬 교체 이득), gift_pts_id = 기프트 비중(0.25) x K x (lg − c0) (2026-12-23 부터)."""
    g = V.load("data/gift_sim.json")
    K = V.metrics()["assumptions"]["gift_sim_unit"]["k"]
    share = V.config()["assumptions"]["mirror_gift_share"]
    c0 = statistics.mean(v["floor_lg"] for v in g["identities"].values())
    assert abs(c0 - g["c0"]) <= 1e-4 and g["c0"] == V.metrics()["assumptions"]["gift_sim_unit"]["c0"]
    e1 = e2 = e3 = 0.0
    for r in V.rows():
        v = g["identities"][str(r["id"])]
        assert (r["gift_base_8"], r["gift_8"], r["gift_base_avg"], r["gift_avg"], r["gift_last"]) == (v["base_8"], v["gift_8"], v["base_avg"], v["gift_avg"], v["gift_last"])
        assert r["gift_x"] == round(1 + v["gain"], 2)
        assert r["gift_floor_x"] == round(1 + v["floor_gain"], 2)
        # K 는 소수 셋째 자리로 반올림돼 있어 0.0005 x |lg − c0| 만큼은 반올림 몫 (12/21 공식 원본 재계산에서 10617 lg − c0 = 3.71 -> 0.0013)
        e1 = max(e1, abs(share * K * (v["lg"] - g["c0"]) - r["gift_pts_id"]) - 5e-4 * share * abs(v["lg"] - g["c0"]))
        e2 = max(e2, abs(r["score_holistic"] + r["md_swap_pts"] + r["gift_pts_id"] - r["score_mirror_gift"]))
        e3 = max(e3, abs(K * math.log1p(r["md_swap_gain"]) - r["md_swap_pts"]))
    V.record("gift_pts_id", e1)
    V.record("score_mirror_gift", e2)
    V.record("md_swap_pts", e3)
    assert e1 <= 1e-3 and e2 <= 1e-3 and e3 <= 1e-3


def test_gift_sim_identity_internal():
    """gift_sim.json 인격: lg = ln(gift_8 / base_8), gain = gift_8 / base_8 − 1, 8턴 곡선 합 = 8턴 합, 마지막 턴 = 곡선 끝, 평균 = 8턴 / 8."""
    e = {"lg": 0.0, "gain_rel": 0.0, "curve": 0.0, "last": 0.0, "avg": 0.0}
    for v in V.load("data/gift_sim.json")["identities"].values():
        e["lg"] = max(e["lg"], abs(math.log(v["gift_8"] / v["base_8"]) - v["lg"]))
        e["gain_rel"] = max(e["gain_rel"], abs(v["gift_8"] / v["base_8"] - 1 - v["gain"]) / (1 + v["gain"]))
        e["curve"] = max(e["curve"], abs(sum(v["curve_base"]) - v["base_8"]), abs(sum(v["curve_gift"]) - v["gift_8"]) / v["gift_8"] * 100)
        e["last"] = max(e["last"], abs(v["curve_base"][-1] - v["base_last"]))
        e["avg"] = max(e["avg"], abs(v["base_8"] / 8 - v["base_avg"]))
    for k, x in e.items():
        V.record(f"gift_sim_id_{k}", x)
    assert e["lg"] <= 2e-3 and e["gain_rel"] <= 2e-3 and e["curve"] <= 0.5 and e["last"] <= 0.06 and e["avg"] <= 0.02


def test_md_swap_consistency():
    """거울 던전 스킬 교체(md_swap.json): 기본 덱 3:2:1, 고른 교체 = 이득이 가장 큰 시도(이득 > 0 일 때만), gain = sim_total / sim_total_base − 1,
    기본 값 = sim.json sim_total, metrics.json md_swap·md_swap_gain 과 같음 (짝 인격은 두 교체를 ' / ' 로 잇고 이득은 평균)."""
    md = V.load("data/md_swap.json")
    S = V.sim_rows()
    bad, err = [], 0.0
    for k, v in md.items():
        k = int(k)
        assert v["base"] == [3, 2, 1] and sum(v["deck"]) == 6 and min(v["deck"]) >= 1
        tr = v["tries"]
        best = max(tr, key=tr.get) if tr else None
        if best and tr[best] > 0:
            if (v["kind"], v["gain"]) != (best, tr[best]):
                bad.append((k, v["kind"], best))
        elif (v["kind"], v["gain"]) != ("", 0.0):
            bad.append((k, "no-gain"))
        err = max(err, abs(v["sim_total"] / v["sim_total_base"] - 1 - v["gain"]))
        r = V.by_id().get(k)
        if r and not r.get("pair_ids"):
            assert v["sim_total_base"] == S[k]["sim_total"]
            if (r["md_swap"], r["md_swap_gain"]) != (v["kind"], v["gain"]):
                bad.append((k, "metrics"))
    pr = next(r for r in V.rows() if r.get("pair_ids"))
    a, b = (md[x] for x in pr["pair_ids"].split("/"))
    assert pr["md_swap"] == " / ".join(x for x in (a["kind"], b["kind"]) if x)
    assert pr["md_swap_gain"] == pytest.approx((a["gain"] + b["gain"]) / 2, abs=1e-9)
    V.record("md_swap_gain_ratio", err)
    assert not bad, bad[:5]
    assert err <= 1e-4
