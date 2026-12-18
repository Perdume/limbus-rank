"""V5 발견의 시뮬 영향 재기: 엔진이 이 인격의 버프에 쓰는 규칙을 원본(그 인격이 가리키는 버프 id)대로 바꿔 보스전 sim_total 을 다시 잰다.

엔진 코드는 고치지 않는다. 정의문 사전(defs)의 복사본과 sim.VOLATILE 을 이 실행 안에서만 바꾼다.
사용: python tools/verify/v5_impact.py [trials=200]
"""
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import simenv  # noqa: E402
import _v5_buff as V  # noqa: E402

sim = simenv.setup()


def boss(iid, defs, trials):
    i, r = simenv.by_id()[iid], simenv.rows().get(iid, {})
    sim.NEVER.pop(iid, None)
    b = sim.run_identity(i, r, "boss", defs, seed=iid, trials=trials)
    if b and b.get("sim_never"):
        sim.NEVER[iid] = set(b["sim_never"])
        b = sim.run_identity(i, r, "boss", defs, seed=iid, trials=trials)
    return b["sim_total"]


def own_def(bid):
    return V.engine_def_text(V.names()[bid][1])


def main():
    trials = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    base = simenv.defs()
    cases = []
    # 1) 정의 선택: 같은 이름의 다른 버프(적판) 정의 대신 이 인격이 가리키는 버프 정의
    for iid, bids in ((10115, ("UnlockBuffAlly_1", "UnlockBuffAlly_2", "UnlockBuffAlly_3")),
                      (10314, ("UnlockBuffAlly_1", "UnlockBuffAlly_2", "UnlockBuffAlly_3", "Blandishment")),
                      (11215, ("SelfChargeAlly",)), (10110, ("ReloadLament",))):
        cases.append((iid, "정의 선택 " + ",".join(bids), {V.names()[b][0]: own_def(b) for b in bids}, set()))
    # 2) 턴 종료 소멸: 정적 VolatileBuff 인데 엔진이 남겨 두는 자원
    for iid, nm in ((10113, "찢어진 추억"), (10412, "찢어진 추억"), (10310, "일렁임【혈귀】"), (10712, "흑운도"), (10815, "도깨비팔")):
        cases.append((iid, f"턴 종료 소멸 [{nm}]", {}, {nm}))
    # 3) 턴 종료 수치 감소 (정의문 "… 얻고 수치 1 감소" 를 엔진이 못 읽음)
    cases.append((10617, "턴 종료 1 감소 [르누아르 우스티드 원단 코트]",
                  {"르누아르 우스티드 원단 코트": base["르누아르 우스티드 원단 코트"] + " / 턴 종료 시 수치 1 감소"}, set()))
    # 3'') 턴 시작·종료 부여 (정적 GiveBuffOnRoundStart/End): 엔진 def_life 가 읽는 꼴로 정의문에 한 항목을 더한다
    for iid, nm, add in ((10613, "사중구활[死中求活]", "턴 시작 시 수치 1 당 공격 레벨 증가 1 얻음 (최대 5)"),
                         (11016, "라브젝트(l'abject)", "턴 시작 시 출혈 횟수 1 증가"),
                         (10316, "쐐기 - 싱클레어", "턴 종료 시 진동 횟수 1 증가"),
                         (11017, "쐐기 - 싱클레어", "턴 종료 시 진동 횟수 1 증가")):
        cases.append((iid, f"턴 시작·종료 부여 [{nm}]", {nm: base[nm] + " / " + add}, set()))
    # 4') 상한: 정적 maxStack 을 정의문 꼴 "최댓값 : N" 으로 더해 엔진이 상한을 읽게
    for iid, nm, n in ((10912, "주살【독】", 5), (10615, "포박 [홍루]", 3)):
        cases.append((iid, f"상한 {n} [{nm}]", {nm: base[nm] + f" / - 최댓값 : {n}"}, set()))
    print(f"trials={trials}")
    for iid, what, patch, vol in cases:
        t = time.time()
        b0 = boss(iid, base, trials)
        d2 = dict(base)
        d2.update(patch)
        keep = set(sim.VOLATILE)
        sim.VOLATILE |= vol
        try:
            b1 = boss(iid, d2, trials)
        finally:
            sim.VOLATILE.clear()
            sim.VOLATILE.update(keep)
        i = simenv.by_id()[iid]
        print(f"{iid} {i['title_kr']} {i['sinner_kr']} | {what} | sim_total {b0} -> {b1} ({(b1 - b0) / b0 * 100:+.1f}%) [{time.time() - t:.1f}s]")
    # 3') [못] (정적 GiveBuffOnRoundStart + LoseStackOnRoundEndByRatio 0.5): 스크립트가 없는 10304·10704 에 m10504 와 같은 훅을 잠시 붙여 본다
    import types
    for iid in (10304, 10704):
        old_m = sim.MX.MECHS.get(iid)
        def mk(old_m):
            ns = types.SimpleNamespace(**{k: getattr(old_m, k) for k in dir(old_m) if not k.startswith("__")}) if old_m else types.SimpleNamespace()
            src = dict(getattr(ns, "SOURCES", {}) or {})
            src["tg"] = set(src.get("tg", ())) | {"못"}
            ns.SOURCES = src
            ts0, te0 = getattr(ns, "turn_start", None), getattr(ns, "turn_end", None)

            def turn_start(cx):
                n = cx.tg.get("못")
                if n:
                    cx.tg.add("Laceration", 1, n)
                return ts0(cx) if ts0 else None

            def turn_end(cx):
                r_ = te0(cx) if te0 else None
                n = cx.tg.get("못")
                if n:
                    cx.tg.st.pop("못", None)
                    if n // 2:
                        cx.tg.add("못", n // 2)
                return r_
            ns.turn_start, ns.turn_end = turn_start, turn_end
            return ns
        b0 = boss(iid, base, trials)
        sim.MX.MECHS[iid] = mk(old_m)
        try:
            b1 = boss(iid, base, trials)
        finally:
            if old_m is None:
                sim.MX.MECHS.pop(iid, None)
            else:
                sim.MX.MECHS[iid] = old_m
        i = simenv.by_id()[iid]
        print(f"{iid} {i['title_kr']} {i['sinner_kr']} | [못] 턴 시작 출혈·턴 종료 절반 | sim_total {b0} -> {b1} ({(b1 - b0) / b0 * 100:+.1f}%)")
    # 4) 상한: 정적 maxStack 이 있는데 엔진 상한이 없는 자원이 실제로 넘는지 (보스전 trials 동안 자원 최대치)
    seen = {}
    o_add = sim.Unit.add

    def add2(u, k, pot=0, cnt=0, nxt=False):
        o_add(u, k, pot, cnt, nxt)
        v = (u.next if nxt else u.st).get(k)
        if v:
            seen[k] = max(seen.get(k, 0), v[0])
    sim.Unit.add = add2
    try:
        for kind, iid, bid, nm, smax, tmax, eng in V.cap_rows():
            if kind not in ("missing", "engine"):
                continue
            seen.clear()
            boss(iid, base, 40)
            k = sim.key(nm)
            print(f"상한 {kind} {iid} [{nm}] 정적 {smax} 엔진 {eng} -> 시뮬 최대 {seen.get(k)}")
    finally:
        sim.Unit.add = o_add


if __name__ == "__main__":
    main()
