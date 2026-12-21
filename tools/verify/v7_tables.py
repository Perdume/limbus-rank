"""V7 결과 표를 마크다운으로 (보고서 verify/reports/v7.md 의 숫자 표 부분, 2026-12-18).

사용: python tools/verify/v7_tables.py [--ci all_K12] [--sim all] > 표.md
읽는 것 (V7_OUT): noise_all_K3.json, noise_prop_<seeds 태그>.json, assume_score.json, assume_lhs.json, assume_sim_<태그>.json, ci_<태그>.json
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tests", "verify"))
import _v7_lib as L  # noqa: E402

NAMES = {
    "sim_weight": "시뮬 비중 sim_weight 0.4", "holistic.weights.c_keyword": "종합 판단 키워드 비중 0.15",
    "holistic.weights.c_damage": "종합 판단 피해 비중 0.28", "holistic.weights.c_clash": "종합 판단 합 비중 0.22",
    "holistic.weights.c_support": "종합 판단 지원 비중 0.175", "enemy_head_chance": "적 코인 앞면 확률 0.5",
    "surv_adj_weight": "생존 보정 섞기 0.2", "clash_panel_size": "합 표 크기 24",
    "enemy_free": "적 일방 공격 확률 enemy_free 0.35", "boss_stagger_gap": "보스 흐트러짐 문턱 간격 40%",
    "stagger_turns": "흐트러짐 팀 몫 턴 1.5", "boss_hp_end": "8턴 뒤 보스 남은 체력 10%", "team_kw_mates": "팀 키워드 인원 4",
    "resonance": "공명 확률 표", "resonance_abs": "완전 공명 확률 표", "team_dmg": "팀 평균 피해(사전 실행 전 기본)",
    "pool_income": "팀 자원 유입", "status_damage_coef.Combustion": "화상 피해 계수 1.0", "status_damage_coef.Laceration": "출혈 피해 계수 1.5",
    "status_damage_coef.Burst": "파열 피해 계수 2.0", "status_damage_coef.Sinking": "침잠 피해 계수 0.5", "status_damage_coef.Vibration": "진동 피해 계수 0.3",
    "aoe_value": "광역 가치 0.3", "counter_rate": "반격 비율 0.5", "crit_rate_poise": "호흡 치명타율 0.4", "crit_rate_other": "그 밖 치명타율 0.15",
    "unbreakable_value": "흐트러짐 방지 가치 0.7", "form_uptime": "변신 유지율 0.5", "extra_auto_rate": "추가 자동 행동 0.3",
    "extra_swap_rate": "추가 교체 0.15", "reuse_var_n": "가변 재사용 횟수 2", "reuse_neg_effects.base": "재사용 부정 효과 수(기본) 1",
    "reuse_neg_effects.cond": "재사용 부정 효과 수(조건) 2", "reuse_review_cap": "재사용 보정 상한 0.5", "neg_team": "팀원 부정 효과 수 1", "enemy_level_diff": "적 레벨 차 0", "reuse_cond": "조건부 재사용 확률 0.5",
}


def nm(k):
    k = k.replace("score_", "", 1) if k.startswith("score_") else k.replace("sim_", "", 1) if k.startswith("sim_") else k
    for a, b in NAMES.items():
        if k == a or k.endswith("." + a):
            return b
    return k


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="all_K3")
    ap.add_argument("--ci", default=None)
    ap.add_argument("--sim", default="all")
    a = ap.parse_args()
    m = L.committed_metrics()
    title = {i: f"{r.get('title', '')} {r.get('sinner', '')}".strip() for i, r in m.items()}
    p = L.load(f"noise_prop_{a.seeds}.json")
    if p:
        print(f"### 씨앗만 바꿨을 때 ({len(p['seeds'])}개, 시행 {p.get('trials', 200)})\n")
        print("| 씨앗 | 평균 \\|Δ순위\\| | 최대 | 90% | 등급 바뀜 | 상위 10 명단 같음 | 1위 같음 | 스피어만 |")
        print("|---|---|---|---|---|---|---|---|")
        for s in sorted(p["seeds"], key=lambda s: int(s["k"])):
            print(f"| {s['k']} | {s['mean_abs']} | {s['max_abs']} | {s['p90_abs']:.0f} | {s['tier_flips']} | {'예' if s['top10_same_set'] else '아니오'} | "
                  f"{'예' if s['top1_same'] else '아니오'} | {s['spearman']} |")
        print()
    sc = L.load("assume_score.json")
    if sc:
        print(f"### score 가정값 하나씩 ±{round(100 * sc['delta'])}% (시뮬 값은 그대로)\n")
        print("| 가정값 | 평균 \\|Δ순위\\| (−/+ 중 큰 쪽) | 최대 | 등급 바뀜 (−/+) | 가장 크게 움직인 인격 |")
        print("|---|---|---|---|---|")
        for k, mean, mx in sc["ranking"][:10]:
            pm = [sc["params"].get(k + s) for s in ("_m", "_p")]
            pm = [x for x in pm if x and "error" not in x]
            w = max((x["worst"][0] for x in pm), key=lambda t: abs(t[1] - t[2]))
            print(f"| {nm(k)} | {mx} | {max(x['max_abs'] for x in pm)} | {'/'.join(str(x['tier_flips']) for x in pm)} | "
                  f"{title.get(w[0], w[0])} {w[1]}→{w[2]} |")
        small = [nm(k) for k, mean, mx in sc["ranking"] if mx < 0.1]
        print(f"\n평균 0.1칸도 안 움직이는 가정값 {len(small)}개: {', '.join(small)}\n")
    lh = L.load("assume_lhs.json")
    if lh:
        print(f"### score 가정값을 함께 ±{round(100 * lh['delta'])}% (LHS {lh['n']}개)\n")
        print(f"평균 |Δ순위| {lh['mean_abs']:.2f}, 최대 {lh['max_abs']}, 등급 바뀜 평균 {lh['tier_flips_mean']:.1f}명, "
              f"상위 10 명단 같은 비율 {lh['top10_same_set_share']:.2f}, 1위 같은 비율 {lh['top1_same_share']:.2f}\n")
    sm = L.load(f"assume_sim_{a.sim}.json")
    if sm:
        print("### 시뮬 가정값 하나씩 ±25%·전투 턴 수 (전체 명단, 같은 씨앗, 종합 판단 순위까지)\n")
        print("| 바꾼 것 | 값 | 시뮬 합계 평균 변화 | 시뮬 순위 스피어만 | 종합 판단 평균 \\|Δ\\| | 최대 | 등급 바뀜 | 상위 10 같음 | 1위 같음 |")
        print("|---|---|---|---|---|---|---|---|---|")
        rows = []
        for k, v in sm["params"].items():
            if "error" in v:
                print(f"| {k} | 오류 | | | | | | | |")
                continue
            val = next(iter(v["patch"].values()), None) if v["patch"] else f"{v['turns']}턴"
            if isinstance(val, list):
                val = "[" + ", ".join(f"{x:.3g}" for x in val) + "]"
            elif isinstance(val, float):
                val = f"{val:.3g}"
            h = v.get("holistic", {})
            rows.append((h.get("mean_abs", 0), k, val, v))
        for _, k, val, v in sorted(rows, key=lambda x: -x[0]):
            h = v.get("holistic", {})
            st = v["sim_total"]
            lab = f"{nm(k[:-2])} ({'−' if k.endswith('_m') else '+'})" if k[-2:] in ("_m", "_p") else \
                f"전투 턴 수 8 → {k.split('_')[1]}" if k.startswith("turns_") else k
            print(f"| {lab} | {val} | "
                  f"{100 * (st['rel_change_mean'] or 0):+.1f}% | {st['spearman']} | {h.get('mean_abs', '')} | {h.get('max_abs', '')} | "
                  f"{h.get('tier_flips', '')} | {'예' if h.get('top10_same_set') else '아니오'} | {'예' if h.get('top1_same') else '아니오'} |")
        print()
    if a.ci:
        c = L.load(f"ci_{a.ci}.json")
        if c:
            print(f"### 순위 90% 구간 ({a.ci}: 씨앗 {c['seeds']}벌, 시행 {c.get('trials', 200)}, LHS {c['lhs_samples']}개)\n")
            print("| 무엇을 흔들었나 | 구간 폭 평균 | 상위 20위 폭 | 최대 폭 | 등급 유지 확률 평균 | 90% 넘게 등급 유지 | 60% 미만 |")
            print("|---|---|---|---|---|---|---|")
            lab = {"noise": "씨앗 잡음만", "assume": "score 가정값만 (±25%)", "both": "둘 다"}
            for key in ("noise", "assume", "both"):
                if key in c:
                    s = c[key]
                    print(f"| {lab[key]} | {s['width_mean']} | {s['width_top20_mean']} | {s['width_max']:.0f} | {s['tier_same_mean']} | "
                          f"{s['tier_stable90']}/{c['n']} | {s['tier_coinflip']} |")
            print()
            key = "both" if "both" in c else "noise"
            print(f"등급 유지 확률이 가장 낮은 인격 ({lab[key]}):\n")
            print("| 인격 | 순위 | 등급 | 등급 유지 확률 | 90% 구간 |")
            print("|---|---|---|---|---|")
            for i, r, t, pr, lo, hi in c[key]["least_stable"][:12]:
                print(f"| {title.get(i, i)} | {r} | {t} | {pr:.2f} | {lo}~{hi} |")
            print()
            print(f"상위 10위 90% 구간 ({lab[key]}):\n")
            print("| 순위 | 인격 | 90% 구간 | S 확률 |")
            print("|---|---|---|---|")
            for i, r, lo, hi, ps in c[key]["top10"]:
                print(f"| {r} | {title.get(i, i)} | {lo}~{hi} | {ps:.2f} |")
            print()


if __name__ == "__main__":
    main()
