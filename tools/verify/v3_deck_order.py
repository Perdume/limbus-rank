"""V3 변형 관계: 덱 점수는 출전 7자리의 목록 순서와 상관없어야 한다 (2026-12-18, 발견 V3-4 의 실제 크기).

저장소 사본(임시 폴더, sources 는 링크)에서 `score.py --feedback` 을 돌리며 synergy.Context·Standby·EgoPlan 을 붙잡아,
data/deck_picks.json 의 덱마다 출전 목록 순서만 섞어(무작위 N 번 + 뒤집기) 시너지(ctx.team)·대기 가치(SB.value)·E.G.O(EG.value)를 다시 잰다.
대기 목록과 순서는 그대로 둔다 (대기 순서는 게임에서도 의미가 있다).

사용: python tools/verify/v3_deck_order.py [--perms 30] [--out /tmp/limbus_verify_out/v3_deck_order.json]
"""
import argparse
import json
import os
import random
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def copy_repo(dst):
    for d in ("pipeline", "data", "manual", "viewer"):
        shutil.copytree(os.path.join(ROOT, d), os.path.join(dst, d), ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(ROOT, "config.json"), dst)
    os.symlink(os.path.join(ROOT, "sources"), os.path.join(dst, "sources"))


def capture(dst):
    """사본의 score.main() 을 돌리고 그 안에서 만든 Context·Standby·EgoPlan 을 돌려준다."""
    sys.path.insert(0, os.path.join(dst, "pipeline"))
    import synergy as SY
    cap = {}
    for name in ("Context", "Standby", "EgoPlan"):
        cls = getattr(SY, name)

        def init(self, *a, _o=cls.__init__, _n=name, **k):
            _o(self, *a, **k)
            cap[_n] = self
        cls.__init__ = init
    import score
    argv, sys.argv = sys.argv, ["score.py", "--feedback"]
    try:
        score.main()
    finally:
        sys.argv = argv
    return cap, json.load(open(os.path.join(dst, "data", "deck_picks.json"), encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perms", type=int, default=30)
    ap.add_argument("--out", default="/tmp/limbus_verify_out/v3_deck_order.json")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="v3_deck_order_")
    try:
        copy_repo(tmp)
        cap, decks = capture(tmp)
    finally:
        pass
    ctx, sb, eg = cap["Context"], cap["Standby"], cap["EgoPlan"]
    rnd = random.Random(20261218)
    out = []
    for d in decks:
        team, bench = list(d["team"]), list(d["bench"])
        perms = [team, list(reversed(team))] + [rnd.sample(team, len(team)) for _ in range(a.perms)]
        syn = [ctx.team(t, bench=bench) for t in perms]
        sbv = [sb.value(t, bench, d["base_score"], mbase=d.get("mirror_base")) for t in perms]
        egv = [eg.value(t) for t in perms]
        tot = [x + y + z for x, y, z in zip(syn, sbv, egv)]
        out.append({"key": d["key"], "type": d["type"], "rank": d["rank"], "team_score": d["team_score"], "synergy_pub": d["synergy_bonus"],
                    "syn_listed": syn[0], "syn_min": min(syn), "syn_max": max(syn), "sb_spread": round(max(sbv) - min(sbv), 4),
                    "eg_spread": round(max(egv) - min(egv), 4), "tot_min": min(tot), "tot_max": max(tot), "tot_listed": tot[0],
                    "team": team})
    # 덱마다 순서로 갈 수 있는 점수 범위 [team_score - (listed - min), team_score + (max - listed)] 안에서 순위가 얼마나 흔들리나
    for o in out:
        o["score_lo"] = o["team_score"] - (o["tot_listed"] - o["tot_min"])
        o["score_hi"] = o["team_score"] + (o["tot_max"] - o["tot_listed"])
    for o in out:
        o["rank_best"] = 1 + sum(1 for p in out if p is not o and p["score_lo"] > o["score_hi"])
        o["rank_worst"] = 1 + sum(1 for p in out if p is not o and p["score_hi"] >= o["score_lo"])
    dep = [o for o in out if o["syn_max"] - o["syn_min"] > 1e-9 or o["sb_spread"] > 1e-9 or o["eg_spread"] > 1e-9]
    summ = {"decks": len(out), "order_dependent": len(dep),
            "syn_dependent": sum(1 for o in out if o["syn_max"] - o["syn_min"] > 1e-9),
            "sb_dependent": sum(1 for o in out if o["sb_spread"] > 1e-9),
            "eg_dependent": sum(1 for o in out if o["eg_spread"] > 1e-9),
            "pub_ne_listed": sum(1 for o in out if abs(o["synergy_pub"] - o["syn_listed"]) > 1.5e-3),   # 반올림(소수 3자리) 차이는 봐준다
            "max_syn_spread": max((o["syn_max"] - o["syn_min"] for o in out), default=0),
            "max_tot_spread": max((o["tot_max"] - o["tot_min"] for o in out), default=0),
            "top20_rank_unstable": sum(1 for o in out if o["rank"] <= 20 and o["rank_best"] != o["rank_worst"])}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump({"summary": summ, "decks": sorted(out, key=lambda o: -(o["tot_max"] - o["tot_min"]))}, open(a.out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=0)
    print(json.dumps(summ, ensure_ascii=False))
    for o in sorted(out, key=lambda o: -(o["tot_max"] - o["tot_min"]))[:10]:
        print(o["rank"], o["key"], o["type"], "시너지", round(o["syn_min"], 3), "~", round(o["syn_max"], 3), "합계 폭", round(o["tot_max"] - o["tot_min"], 3),
              "순위", o["rank_best"], "~", o["rank_worst"])
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
