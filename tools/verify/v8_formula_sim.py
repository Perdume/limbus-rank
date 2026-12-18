"""V8 공식 대 시뮬 대조 (전체 명단, data/ 읽기만).

1. 순위 상관: 공식 회전 피해(rot_dmg_psv) 대 시뮬 피해(sim_dmg), 합 승률 대 sim_clash, 조건부 한 방 대 sim_total.
2. 로그-로그 회귀 잔차 |z| 큰 순 표 + 상위 10 진단 (손으로 읽은 결과를 DIAG 에 적음).
3. 반격 후보 다시 읽기 (_v8_fs.counter_audit): 다른 스킬이 부르는 반격(한자 꼬리표 뗌, '… 스킬 사용')을 빼면 counter_dmg 가 얼마나 바뀌는지,
   rot_dmg_psv 순위 추정 변화 (rot_dmg_psv/rot_dmg_full 배율을 그대로 둔 어림).

    python tools/verify/v8_formula_sim.py  ->  /tmp/limbus_verify/v8/formula_sim.tsv, counter_audit.tsv, formula_sim.json  (1 초 안쪽)
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
import _v8_fs as F  # noqa: E402

OUT = os.environ.get("V8_OUT", "/tmp/limbus_verify/v8")

# 상위 10 잔차 진단 (2026-12-18 손으로 읽음)
DIAG = {
    10508: "공식 결함: counter_dmg 60.75 = 0.5 x '골단' 121.5. 골단은 S3 육참 '[합 패배] 피격 후 골단 스킬 사용' 으로만 나감 — counter_ok 가 이 표현을 못 거름. 진짜 반격 '살주' 21.9",
    11018: "모형 차이: 변신·추가 스킬과 m11018 스크립트를 시뮬만 돌림, 공식 form_gain 0",
    10415: "모형 차이: 공간참-잔/연 추가 스킬 연쇄를 시뮬만 돌림",
    11005: "공식 한계: 마이너스 코인 (adj_note 에 적힌 한계)",
    11205: "생존 결합: sim_dead 0.555, 흐트러짐 1.96 — 시뮬에선 일찍 죽어 피해가 덜 나옴",
    11007: "생존 결합: sim_dead 0.615",
    11001: "생존 결합: sim_dead 0.73",
    10212: "공식 결함: counter_dmg 52.54 = 0.5 x '흑수 묘 오의 - 운해현현[雲解顯現]' 105.08. 설명문은 꼬리표 없이 '…운해현현'으로 발동됨' 이라 counter_ok 가 못 거름. 진짜 반격 '존명.' 25.4",
    10711: "모형 차이: 집중【저격】·고속분쇄탄 스크립트를 시뮬만 돌림 (공식은 손 보정만)",
    10613: "팀 가정 차이: '[흑수환염] 1 당 피해량 +5% (최대 55%)' 를 공식은 최대 중첩(흑수 아군 가정)으로, psv_dmg 50 + extra_rot 23.2",
}


def main():
    os.makedirs(OUT, exist_ok=True)
    M, S, I = F.metrics(), F.sims(), F.identities()
    corr = {f"{a}~{b}": round(F.spearman(a, b, M, S)[0], 4) for a, b in
            (("rot_dmg_psv", "sim_dmg"), ("rot_dmg_total_cond", "sim_total"),
             ("rot_clash_win_sp45", "sim_clash"))}
    # sim_z_dmg 는 metrics.json 쪽에 있다: 짝으로 다시
    corr["rot_dmg_psv~sim_z_dmg"] = round(F.pearson(*[F.ranks(v) for v in zip(*[(r["rot_dmg_psv"], r["sim_z_dmg"]) for r in M.values()
                                                                                 if r.get("sim_z_dmg") is not None])]), 4)
    rows, (a, b, sd) = F.residuals("rot_dmg_psv", "sim_dmg", M, S)
    crows, _ = F.residuals("rot_clash_win_sp45", "sim_clash", M, S)
    cross = F.cross_outliers("rot_dmg_psv", "sim_dmg", 20, 50, M, S)
    with open(os.path.join(OUT, "formula_sim.tsv"), "w", encoding="utf-8") as f:
        f.write("id\t이름\trot_dmg_psv\tsim_dmg\t공식순위\t시뮬순위\tz\tsim_dead\t진단\n")
        for r in rows[:30]:
            i = I[r["id"]]
            f.write(f"{r['id']}\t{i['title_kr']} {i['sinner_kr']}\t{r['f']:.1f}\t{r['s']:.1f}\t{r['f_rank']}\t{r['s_rank']}\t{r['z']:+.2f}\t"
                    f"{S[r['id']].get('sim_dead')}\t{DIAG.get(r['id'], '')}\n")
    # 반격 다시 읽기
    psv_sorted = sorted(((r["rot_dmg_psv"] or 0), iid) for iid, r in M.items())
    audit = []
    for x in F.counter_audit(I, None, M):
        r = M[x["id"]]
        changed = abs(x["counter_dmg"] - x["recalc"]) > 0.01
        mult = (r["rot_dmg_psv"] / r["rot_dmg_full"]) if r["rot_dmg_full"] else 0
        new = r["rot_dmg_psv"] - (x["counter_dmg"] - x["recalc"]) * mult
        old_rank = 1 + sum(1 for v, iid in psv_sorted if iid != x["id"] and v > r["rot_dmg_psv"])
        new_rank = 1 + sum(1 for v, iid in psv_sorted if iid != x["id"] and v > new)
        audit.append({**x, "changed": changed, "psv": r["rot_dmg_psv"], "psv_new": round(new, 2),
                      "psv_rank": old_rank, "psv_rank_new": new_rank, "rank_damage": r["rank_damage"], "rank_overall": r["rank_overall"]})
    with open(os.path.join(OUT, "counter_audit.tsv"), "w", encoding="utf-8") as f:
        f.write("id\t이름\t바뀜\tcounter_dmg\t다시계산\t뺀 반격(피해)\t부르는 원문 줄\tpsv\tpsv_새\tpsv순위\tpsv순위_새\trank_damage\trank_overall\n")
        for x in audit:
            d = "; ".join(f"{n} ({v})" for n, v, _ in x["dropped"])
            ref = " / ".join(r_ for _, _, r_ in x["dropped"])
            f.write(f"{x['id']}\t{x['name']}\t{'예' if x['changed'] else ''}\t{x['counter_dmg']:.2f}\t{x['recalc']:.2f}\t{d}\t{ref}\t"
                    f"{x['psv']:.1f}\t{x['psv_new']:.1f}\t{x['psv_rank']}\t{x['psv_rank_new']}\t{x['rank_damage']}\t{x['rank_overall']}\n")
    json.dump({"spearman": corr, "fit": {"a": a, "b": b, "sd": sd}, "top": rows[:10], "clash_top": crows[:5],
               "cross": cross, "counter_changed": [x["id"] for x in audit if x["changed"]]},
              open(os.path.join(OUT, "formula_sim.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print("스피어만", corr)
    print("교차 이상치 (공식 상위20·시뮬 하위50 또는 반대):", cross or "없음")
    print("잔차 상위 10 (log sim_dmg ~ log rot_dmg_psv):")
    for r in rows[:10]:
        i = I[r["id"]]
        print(f"  {r['id']} {i['title_kr']} {i['sinner_kr']}: 공식 #{r['f_rank']} 시뮬 #{r['s_rank']} z {r['z']:+.2f} | {DIAG.get(r['id'], '')}")
    print("합 승률 잔차 상위 3:", [(r["id"], r["f_rank"], r["s_rank"], round(r["z"], 2)) for r in crows[:3]])
    print("반격 다시 읽기 — counter_dmg 가 바뀌는 인격:")
    for x in audit:
        if x["changed"]:
            print(f"  {x['id']} {x['name']}: {x['counter_dmg']:.2f} -> {x['recalc']:.2f}, rot_dmg_psv #{x['psv_rank']} -> #{x['psv_rank_new']} "
                  f"(rank_damage {x['rank_damage']}, rank_overall {x['rank_overall']}) | {x['dropped'][0][2]}")


if __name__ == "__main__":
    main()
