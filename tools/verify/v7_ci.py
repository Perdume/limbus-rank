"""V7 순위 신뢰구간: 씨앗 잡음과 가정값 불확실성을 합쳐 인격마다 종합 판단 순위 90% 구간과 등급 확률을 낸다 (2026-12-18 검증).

입력 (V7_OUT, 기본 /tmp/limbus_verify/v7):
  noise_prop_<tag>.json  v7_seeds.py --propagate 결과: 씨앗마다 종합 판단 점수 (k=0 은 커밋 metrics.json)
  assume_lhs.json        v7_assume.py score --lhs N 결과 (scores 가 있어야 합침: 2026-12-18 판부터 저장)

방법:
  잡음    인격 i 의 종합 판단 점수 씨앗 사이 표준편차 σ_i (씨앗 K+1 개, 자유도 K) 를 전체 중앙 분산 쪽으로 줄여(가짜 자유도 ν=3) 쓴다.
          '다른 씨앗으로 한 번 더 돌리면 나올 순위' = 모든 인격 점수를 N(씨앗 평균_i, σ_i²) 에서 한꺼번에 뽑아 순위를 매기기를 B 번.
  가정값  LHS 표본 j 마다 점수 이동량 Δ_ij = (LHS 점수 - 커밋 점수) 를 더한다 (score 가정값 ±δ 를 함께 바꾼 효과).
  합침    뽑을 때마다 LHS 표본 하나를 고르고 (기본 가정 포함) Δ 와 잡음을 함께 더해 순위.
  등급은 score.py tier_of (상위 10% S, 30% A, 60% B, 85% C, 나머지 D).
한계: 시뮬 가정값(적 일방 공격 확률 등)은 LHS 에 없다 (v7_assume.py sim 의 한 번에 하나 결과를 보고서에 따로 적음).

사용:
  python tools/verify/v7_ci.py --tag all_K3            # noise_prop_all_K3.json + assume_lhs.json
  python tools/verify/v7_ci.py --tag all_K12 --B 20000
결과: V7_OUT/ci_<tag>.json (요약), ci_<tag>.csv (인격마다)
"""
import argparse
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tests", "verify"))
import numpy as np  # noqa: E402
import _v7_lib as L  # noqa: E402

TIERS = "SABCD"


def tier_index(rank0, n):
    """순위(0부터) 배열 -> 등급 번호 배열 (score.py tier_of 와 같은 경계)."""
    q = rank0 / max(1, n)
    return np.select([q < 0.10, q < 0.30, q < 0.60, q < 0.85], [0, 1, 2, 3], 4)


def ranks_of(S):
    """점수 행렬 [B, n] -> 순위 행렬 (1 이 가장 높음, 동점은 앞 번호)."""
    o = np.argsort(-S, axis=1, kind="stable")
    r = np.empty_like(o)
    r[np.arange(S.shape[0])[:, None], o] = np.arange(1, S.shape[1] + 1)[None, :]
    return r


def seed_scores(prop, ids, m):
    """[n, K+1] 씨앗별 종합 판단 점수 (0 열은 커밋). 시행 수를 바꿔 k=0 부터 다시 돌린 전파면 커밋 값 대신 그 값들만."""
    ks = sorted(prop["scores"], key=int)
    own = "0" in prop["scores"]
    return np.array([([] if own else [m[i]["score_holistic"]]) + [prop["scores"][k][str(i)] for k in ks] for i in ids], float)


def seed_ranks(prop, ids, base):
    ks = sorted(prop["ranks"], key=int)
    own = "0" in prop["ranks"]
    return np.array([([] if own else [base[j]]) + [prop["ranks"][k][str(i)] for k in ks] for j, i in enumerate(ids)])


def shrink_sd(a, nu=3.0):
    """씨앗 사이 SD 를 전체 중앙 분산 쪽으로 (자유도 K 인 추정을 가짜 자유도 nu 로 당김)."""
    K = a.shape[1] - 1
    v = a.var(axis=1, ddof=1)
    v0 = float(np.median(v))
    return np.sqrt((K * v + nu * v0) / (K + nu)), np.sqrt(v)


def lhs_shift(lhs, ids, m):
    """[J+1, n] 가정값 표본별 점수 이동량 (0 행 = 기본 가정, 이동 0)."""
    if not lhs or not lhs.get("scores"):
        return None
    rows = [np.zeros(len(ids))]
    for name in sorted(lhs["scores"]):
        sc = lhs["scores"][name]
        rows.append(np.array([sc[str(i)] - m[i]["score_holistic"] for i in ids], float))
    return np.array(rows)


def simulate(mu, sd, shift=None, B=20000, seed=20261218, noise=True):
    """[B, n] 순위. shift 가 있으면 뽑을 때마다 가정값 표본 하나를 골라 더한다."""
    rng = np.random.default_rng(seed)
    n = len(mu)
    out = np.empty((B, n), dtype=np.int32)
    step = 2000
    for s in range(0, B, step):
        b = min(step, B - s)
        S = np.repeat(mu[None, :], b, axis=0)
        if shift is not None:
            S = S + shift[rng.integers(0, shift.shape[0], size=b)]
        if noise:
            S = S + rng.standard_normal((b, n)) * sd[None, :]
        out[s:s + b] = ranks_of(S)
    return out


def summarize_ranks(R, base_rank, n):
    p5, p50, p95 = np.percentile(R, [5, 50, 95], axis=0)
    T = tier_index(R - 1, n)
    tp = np.stack([(T == t).mean(axis=0) for t in range(5)], axis=1)   # [n, 5]
    bt = tier_index(np.asarray(base_rank) - 1, n)
    same = tp[np.arange(n), bt]
    return {"p5": p5, "p50": p50, "p95": p95, "tier_p": tp, "tier_same": same}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="all_K3", help="noise_prop_<tag>.json")
    ap.add_argument("--lhs", default="assume_lhs.json")
    ap.add_argument("--B", type=int, default=20000)
    ap.add_argument("--nu", type=float, default=3.0)
    a = ap.parse_args()
    prop = L.load(f"noise_prop_{a.tag}.json")
    if not prop:
        sys.exit(f"{L.OUT}/noise_prop_{a.tag}.json 이 없다: v7_seeds.py --ids all --propagate 먼저")
    lhs = L.load(a.lhs)
    m = L.committed_metrics()
    ids = sorted(m, key=lambda i: m[i]["rank_holistic"])
    n = len(ids)
    base = np.array([m[i]["rank_holistic"] for i in ids])
    A = seed_scores(prop, ids, m)
    sd, sd_raw = shrink_sd(A, a.nu)
    mu = A.mean(axis=1)
    sh = lhs_shift(lhs, ids, m)
    res = {"noise": summarize_ranks(simulate(mu, sd, None, a.B), base, n)}
    if sh is not None:
        res["assume"] = summarize_ranks(simulate(A[:, 0], sd, sh, a.B, noise=False), base, n)
        res["both"] = summarize_ranks(simulate(mu, sd, sh, a.B), base, n)
    # 씨앗 실제 순위 (커밋 포함) 최소·최대
    seed_r = seed_ranks(prop, ids, base)
    out_csv = os.path.join(L.OUT, f"ci_{a.tag}.csv")
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        head = ["id", "인격", "순위", "등급", "점수", "씨앗SD", "씨앗순위_최소", "씨앗순위_최대", "잡음90_하", "잡음90_상", "잡음_등급유지"]
        if sh is not None:
            head += ["가정90_하", "가정90_상", "가정_등급유지", "합침90_하", "합침90_상", "합침_등급유지"] + [f"합침_P({t})" for t in TIERS]
        w.writerow(head)
        for j, i in enumerate(ids):
            r = m[i]
            row = [i, f"{r.get('title', '')} {r.get('sinner', '')}".strip(), int(base[j]), r["tier_holistic"], r["score_holistic"],
                   round(float(sd_raw[j]), 4), int(seed_r[j].min()), int(seed_r[j].max()),
                   int(res["noise"]["p5"][j]), int(res["noise"]["p95"][j]), round(float(res["noise"]["tier_same"][j]), 3)]
            if sh is not None:
                row += [int(res["assume"]["p5"][j]), int(res["assume"]["p95"][j]), round(float(res["assume"]["tier_same"][j]), 3),
                        int(res["both"]["p5"][j]), int(res["both"]["p95"][j]), round(float(res["both"]["tier_same"][j]), 3)]
                row += [round(float(x), 3) for x in res["both"]["tier_p"][j]]
            w.writerow(row)
    summ = {"tag": a.tag, "n": n, "seeds": A.shape[1], "trials": prop.get("trials", 200), "lhs_samples": 0 if sh is None else sh.shape[0] - 1, "B": a.B, "nu": a.nu,
            "score_sd_median": float(np.median(sd_raw)), "score_sd_p90": float(np.percentile(sd_raw, 90))}
    for key, r in res.items():
        width = r["p95"] - r["p5"]
        top = [j for j in range(n) if base[j] <= 20]
        summ[key] = {
            "width_mean": round(float(width.mean()), 2), "width_median": float(np.median(width)), "width_max": float(width.max()),
            "width_top20_mean": round(float(width[top].mean()), 2),
            "tier_same_mean": round(float(r["tier_same"].mean()), 3),
            "tier_stable90": int((r["tier_same"] >= 0.9).sum()),   # 90% 넘게 지금 등급에 남는 인격 수
            "tier_coinflip": int((r["tier_same"] < 0.6).sum()),    # 지금 등급에 남을 확률 60% 미만
            "by_tier": {t: {"n": int(sum(1 for j in range(n) if m[ids[j]]["tier_holistic"] == t)),
                            "stable90": int(sum(1 for j in range(n) if m[ids[j]]["tier_holistic"] == t and r["tier_same"][j] >= 0.9)),
                            "width_mean": round(float(np.mean([width[j] for j in range(n) if m[ids[j]]["tier_holistic"] == t])), 2)}
                        for t in TIERS},
            "least_stable": [(ids[j], int(base[j]), m[ids[j]]["tier_holistic"], round(float(r["tier_same"][j]), 3),
                              int(r["p5"][j]), int(r["p95"][j])) for j in np.argsort(r["tier_same"])[:15]],
            "widest": [(ids[j], int(base[j]), int(r["p5"][j]), int(r["p95"][j])) for j in np.argsort(-width)[:15]],
            "top10": [(ids[j], int(base[j]), int(r["p5"][j]), int(r["p95"][j]), round(float(r["tier_p"][j][0]), 3)) for j in range(min(10, n))],
        }
    L.save(f"ci_{a.tag}.json", summ)
    for key in res:
        s = summ[key]
        print(f"[v7_ci] {key}: 90% 구간 폭 평균 {s['width_mean']} (상위 20위 {s['width_top20_mean']}, 최대 {s['width_max']:.0f}), "
              f"등급 유지 확률 평균 {s['tier_same_mean']}, 90% 넘게 유지 {s['tier_stable90']}/{n}, 60% 미만 {s['tier_coinflip']}")
    print(f"[v7_ci] 결과 {out_csv}")


if __name__ == "__main__":
    main()
