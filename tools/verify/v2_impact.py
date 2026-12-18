"""V2 발견의 크기 재기 (2026-12-18, 검증 트랙 V2 "손계산 기준").

인격마다 보스 시뮬(data/sim.json 과 같은 실행, simenv.run_boss)을 코인 적중 훅을 덧대어 다시 돌리고,
sim 이 낸 코인 피해 하나하나에 위키 Damage Formula 규칙을 1차 근사로 적용했을 때 턴당 직접 피해가 얼마나 바뀌는지 센다.
엔진 코드는 바꾸지 않는다 (훅은 기존 메커니즘 스크립트를 그대로 부르고 기록만 더함, 난수 흐름 같음).

- 합 횟수 몫: 합에서 이긴 공격의 코인 피해 x 0.03 x 합 횟수 (위키 "Each clash count will increase the modifier by +0.03").
- 내림: 코인 피해의 소수 부분 (위키 "rounded down").
- 치명타 더하기: 치명타 코인 피해 x ((L + S + 0.2) / ((L + S) x 1.2) - 1), L = 1 + 스킬 공격 레벨 보정 몫, S = 보스 흐트러짐(1) (근사: 버프 레벨·흐트러짐+ 무시).
- 자기 출혈 합 라운드: 공격 시작 때 자기 [출혈] 위력 x 합 횟수 (근사: 횟수 소진 무시) → 받는 피해 쪽.
출력: <LIMBUS_VERIFY_OUT>/v2_impact.tsv 와 요약(표준 출력). 사용: SIM_PROCS=1 python tools/verify/v2_impact.py [인격 수]
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import simenv  # noqa: E402


def wrap(iid, log):
    orig = simenv.sim.MX.MECHS.get(iid)
    ns = types.SimpleNamespace(**({k: getattr(orig, k) for k in dir(orig) if not k.startswith("__")} if orig else {}))
    if orig is not None:
        ns.__file__ = orig.__file__   # owns_sp 가 원래 스크립트를 읽게
    f0 = getattr(orig, "coin_hit", None) if orig else None

    def coin_hit(cx, s, i, head, crit):
        out = f0(cx, s, i, head, crit) if f0 else None
        log.append((cx.me.state.get("_hit", 0.0), crit, cx.tg.state.get("흐트러짐", 0), cx.won, cx.me.state.get("합 횟수", 0),
                    s.get("offense_correction") or 0, cx.me.get("Laceration") if i == 0 else 0))
        return out
    ns.coin_hit = coin_hit
    return orig, ns


def spearman(a, b):
    def rk(x):
        o = sorted(range(len(x)), key=lambda k: x[k])
        r = [0] * len(x)
        for j, k in enumerate(o):
            r[k] = j
        return r
    ra, rb = rk(a), rk(b)
    n = len(a)
    return 1 - 6 * sum((x - y) ** 2 for x, y in zip(ra, rb)) / (n * (n * n - 1))


def main():
    simenv.setup()
    lim = int(sys.argv[1]) if len(sys.argv) > 1 else None
    ids = [i["id"] for i in simenv.ids() if i["id"] in simenv.committed_sim()][:lim]
    out = os.environ.get("LIMBUS_VERIFY_OUT", "/tmp/limbus_verify_out")
    os.makedirs(out, exist_ok=True)
    rows = []
    for iid in ids:
        log = []
        orig, ns = wrap(iid, log)
        simenv.sim.MX.MECHS[iid] = ns
        try:
            b = simenv.run_boss(iid)
        finally:
            if orig is None:
                simenv.sim.MX.MECHS.pop(iid, None)
            else:
                simenv.sim.MX.MECHS[iid] = orig
        tot = sum(x[0] for x in log) or 1e-9
        cc = sum(x[0] * 0.03 * x[4] for x in log if x[3])
        fl = sum(x[0] - int(x[0]) for x in log if x[0] >= 1)
        cr = 0.0
        for d, crit, stg, won, rnds, oc, lac in log:
            if crit and d > 0:
                L = 1 + oc / (abs(oc) + 25)
                S = 1.0 if stg else 0.0
                cr += d * ((L + S + 0.2) / ((L + S) * 1.2) - 1)
        sb = sum(lac * rnds for *_, rnds, oc, lac in log if lac)
        sd = b["sim_dmg"]
        rows.append((iid, simenv.by_id()[iid]["title_kr"], simenv.by_id()[iid]["sinner_kr"], sd,
                     round(cc / tot, 4), round(-fl / tot, 4), round(cr / tot, 4), round(sb / tot, 4)))
        print(*rows[-1], sep="\t", flush=True)
    with open(os.path.join(out, "v2_impact.tsv"), "w", encoding="utf-8") as f:
        f.write("id\t인격\t수감자\tsim_dmg\t합횟수몫\t내림몫\t치명타더하기몫\t자기출혈합라운드(받는피해/주는피해)\n")
        for r in rows:
            f.write("\t".join(map(str, r)) + "\n")
    base = [r[3] for r in rows]
    for k, name in ((4, "합 횟수 +3%"), (5, "내림"), (6, "치명타 더하기")):
        adj = [r[3] * (1 + r[k]) for r in rows]
        sh = [r[k] for r in rows]
        rb, ra = sorted(range(len(base)), key=lambda j: -base[j]), sorted(range(len(adj)), key=lambda j: -adj[j])
        pos_b, pos_a = {j: p for p, j in enumerate(rb)}, {j: p for p, j in enumerate(ra)}
        mv = [abs(pos_b[j] - pos_a[j]) for j in range(len(rows))]
        print(f"{name}: 몫 평균 {sum(sh) / len(sh):+.4f} 범위 {min(sh):+.4f}~{max(sh):+.4f}, sim_dmg 순위 스피어만 {spearman(base, adj):.4f}, "
              f"순위 이동 평균 {sum(mv) / len(mv):.2f} 최대 {max(mv)}")


if __name__ == "__main__":
    main()
