"""V2 보강 발견 F11(공격 레벨 차 합 위력)·F12([마비] 소모)의 크기 재기 (2026-12-18, 검증 트랙 V2 "손계산 기준").

엔진 파일은 바꾸지 않는다. pipeline/sim.py 의 run_identity 소스만 읽어 규칙대로 고친 사본을 같은 모듈 이름공간에 만들고
(전역 상태는 simenv.setup 그대로), 인격마다 보스 시뮬(simenv.run_boss, data/sim.json 과 같은 실행)을 원본·고친 사본으로 돌려 비교한다.

- F11: 합 루프에서 공격 레벨 차 lv = 스킬 보정 + 자신의 [공격 레벨 증가] - enemy_level_diff 의 3 당 합 위력 1 (높은 쪽만).
  출처 story-data KR_TutorialRenewalDesc "공격 레벨이 대상과 3 차이 날 때마다 합 위력이 1씩 증가", 위키 Battle.
- F12: 대상 [마비]는 합 라운드에서 적이 던지는 코인마다 1 씩 소모 (위키 Paralyze).
- 손계산(시뮬 없이): 덱 스킬(맨 숫자)의 보스 합 승률 정확값을 F11 전후로 (정신력 0, 45), 덱 장수 가중.
출력: <LIMBUS_VERIFY_OUT>/v2_impact_extra.tsv, v2_impact_extra_oracle.tsv 와 요약.
사용: python tools/verify/v2_impact_extra.py [인격 수] [--procs N] [--seeds K (기본 4)] [--only f11|f12]
"""
import inspect
import multiprocessing as mp
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import simenv  # noqa: E402
import _v2_oracle as O  # noqa: E402

sim = simenv.sim
F11_PRE = '                    while my_n > 0 and en_n > 0 and guard < 30:\n'
F11_ADD = ('                    lv_ = (s.get("offense_correction") or 0) + me.get("공격 레벨 증가") - SS.get("enemy_level_diff", 0)\n'
           '                    lvc_m, lvc_e = (lv_ // 3, 0) if lv_ >= 0 else (0, (-lv_) // 3)\n')
MINE0 = 'mine = base + add["clash"] + psv_pow\n'
HIS0 = 'his = E["base"] + sum(E["coin"] for _ in range(max(0, en_n - sb["para"])) if rnd.random() < 0.5) - sb["en"] - tgc_\n'
F12_ADD = '                    para_ = sb["para"]\n'
HIS12 = ('z_ = min(para_, en_n)\n'
         '                        para_ -= z_\n'
         '                        his = E["base"] + sum(E["coin"] for _ in range(en_n - z_) if rnd.random() < 0.5) - sb["en"] - tgc_\n')


def patched(which):
    src = inspect.getsource(sim.run_identity)
    for t in (F11_PRE, MINE0, HIS0):
        assert src.count(t) == 1, t
    pre = ""
    if "f11" in which:
        pre += F11_ADD
        src = src.replace(MINE0, MINE0.rstrip("\n") + " + lvc_m\n")
    if "f12" in which:
        pre += F12_ADD
        src = src.replace(HIS0, HIS12)
    if "f11" in which:
        src = src.replace(" - sb[\"en\"] - tgc_\n", " - sb[\"en\"] - tgc_ + lvc_e\n")
    src = src.replace(F11_PRE, pre + F11_PRE)
    ns = dict(sim.__dict__)
    exec(compile(src, sim.__file__, "exec"), ns)
    return ns["run_identity"]


ORIG = sim.run_identity
FIX = {}


SEEDS = [1]


def _one(arg):
    """시드 SEEDS 개 평균 (난수 흐름이 갈라져 한 시드 차이는 잡음이 크다: 10102 마비 한 시드 +0.033, 6 시드 평균 -0.039).
    첫 시드는 파이프라인과 같은 seed=id 라 원본 값이 data/sim.json 과 같아야 한다 (match)."""
    iid, which = arg
    out = {}
    for tag, fn in (("orig", ORIG), ("fix", FIX[which])):
        acc = []
        for k in range(SEEDS[0]):
            sim.run_identity = fn
            try:
                b = simenv.run_boss(iid, seed=iid + 7919 * k)
            finally:
                sim.run_identity = ORIG
            if not b:
                break
            acc.append((b["sim_clash"] or 0.0, b["sim_total"], b["sim_sp"]))
            if tag == "orig" and k == 0:
                c = simenv.committed_sim().get(iid, {})
                out["match"] = c.get("sim_total") == b["sim_total"] and c.get("sim_clash") == b["sim_clash"]
        out[tag] = tuple(round(sum(x[j] for x in acc) / len(acc), 4) for j in range(3)) if acc else None
    return iid, out


def oracle_rows():
    """덱 스킬 맨 숫자로 보스(5 + 3x3) 합 승률 정확값, F11 전후. 덱 장수 가중 평균."""
    rows = []
    for i in simenv.ids():
        sk = [s for s in i["skills"] if s.get("deck_count", 0) > 0 and s["def_type"] == "ATTACK" and s["can_clash"] and s["coins"]]
        if not sk:
            continue
        w = sum(s["deck_count"] for s in sk)
        res = []
        for sp in (0, 45):
            p = O.heads(sp)
            a = b = 0.0
            for s in sk:
                v = [c["power"] if c["op"] == "ADD" else -c["power"] for c in s["coins"]]
                oc = s.get("offense_correction") or 0
                mb, eb = (oc // 3, 0) if oc >= 0 else (0, (-oc) // 3)
                a += s["deck_count"] * sum(O.clash(s["base_power"], v, p, 5, 3, 3)[0].values())
                b += s["deck_count"] * sum(O.clash(s["base_power"] + mb, v, p, 5 + eb, 3, 3)[0].values())
            res += [a / w, b / w]
        bonus = sum(s["deck_count"] for s in sk if abs(s.get("offense_correction") or 0) >= 3) / w
        rows.append((i["id"], i["title_kr"], i["sinner_kr"], round(bonus, 3), *[round(x, 4) for x in res]))
    return rows


def ranks(vals):
    o = sorted(range(len(vals)), key=lambda k: -vals[k])
    r = [0] * len(vals)
    for p, k in enumerate(o):
        r[k] = p
    return r


def main():
    av = sys.argv[1:]
    args = [a for j, a in enumerate(av) if not a.startswith("--") and not (j and av[j - 1] in ("--procs", "--seeds", "--only"))]
    procs = int(sys.argv[sys.argv.index("--procs") + 1]) if "--procs" in sys.argv else os.cpu_count()
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    lim = int(args[0]) if args and args[0].isdigit() else None
    SEEDS[0] = int(sys.argv[sys.argv.index("--seeds") + 1]) if "--seeds" in sys.argv else 4
    out = os.environ.get("LIMBUS_VERIFY_OUT", "/tmp/limbus_verify_out")
    os.makedirs(out, exist_ok=True)
    simenv.setup()
    orows = oracle_rows()
    with open(os.path.join(out, "v2_impact_extra_oracle.tsv"), "w", encoding="utf-8") as f:
        f.write("id\t인격\t수감자\t보정|3|이상 덱 비율\t합승률_sp0_지금\t합승률_sp0_F11\t합승률_sp45_지금\t합승률_sp45_F11\n")
        for r in orows:
            f.write("\t".join(map(str, r)) + "\n")
    d0 = [r[5] - r[4] for r in orows]
    d45 = [r[7] - r[6] for r in orows]
    print(f"[손계산 F11] 인격 {len(orows)}: 보스 합 승률 변화 정신력 0 평균 {sum(d0) / len(d0):+.4f} (최대 {max(d0):+.4f}, 최소 {min(d0):+.4f}), "
          f"정신력 45 평균 {sum(d45) / len(d45):+.4f} (최대 {max(d45):+.4f}, 최소 {min(d45):+.4f})")
    for r in sorted(orows, key=lambda r: -(r[5] - r[4]))[:8]:
        print("  ", r)
    ids = [i["id"] for i in simenv.ids() if i["id"] in simenv.committed_sim()][:lim]
    for which in ([only] if only else ["f11", "f12"]):
        FIX[which] = patched(which)
        todo = ids
        if which == "f12":   # 마비를 걸 수 있는 인격만 (설명문·부여에 [마비])
            todo = [i for i in ids if "마비" in repr(simenv.by_id()[i]) or "Paralysis" in repr(simenv.by_id()[i])]
        ctx = mp.get_context("fork")
        with ctx.Pool(procs) as pool:
            res = dict(pool.map(_one, [(i, which) for i in todo], chunksize=1))
        mt = [res[i].get("match") for i in todo if res[i].get("orig")]
        print(f"[{which}] 첫 시드 원본 = data/sim.json: {sum(1 for m in mt if m)}/{len(mt)}")
        rows = []
        for iid in todo:
            o, x = res[iid]["orig"], res[iid]["fix"]
            if not o or not x:
                continue
            rows.append((iid, simenv.by_id()[iid]["title_kr"], simenv.by_id()[iid]["sinner_kr"], *o, *x))
        with open(os.path.join(out, f"v2_impact_extra_{which}.tsv"), "w", encoding="utf-8") as f:
            f.write("id\t인격\t수감자\tsim_clash\tsim_total\tsim_sp\tsim_clash_고침\tsim_total_고침\tsim_sp_고침\n")
            for r in rows:
                f.write("\t".join(map(str, r)) + "\n")
        dc = [r[6] - r[3] for r in rows]
        dt = [(r[7] / r[4] - 1) if r[4] else 0.0 for r in rows]
        ra, rb = ranks([r[4] for r in rows]), ranks([r[7] for r in rows])
        mv = [abs(a - b) for a, b in zip(ra, rb)]
        print(f"[시뮬 {which}] 인격 {len(rows)}: sim_clash 변화 평균 {sum(dc) / len(dc):+.4f} 범위 {min(dc):+.4f}~{max(dc):+.4f}, "
              f"sim_total 변화 평균 {100 * sum(dt) / len(dt):+.2f}% 범위 {100 * min(dt):+.2f}%~{100 * max(dt):+.2f}%, "
              f"sim_total 순위 이동 평균 {sum(mv) / len(mv):.2f} 최대 {max(mv)}")
        for r in sorted(rows, key=lambda r: -abs(r[6] - r[3]))[:10]:
            print("  ", r[:3], f"clash {r[3]} -> {r[6]}, total {r[4]} -> {r[7]}, sp {r[5]} -> {r[8]}")


if __name__ == "__main__":
    main()
