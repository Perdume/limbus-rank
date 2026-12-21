"""V1 기프트 시뮬(giftsim.py) 재현 공용: main 의 단독 맥락(solo:<id>) 한 인격 몫을 그대로 다시 낸다 (2026-12-18).

giftsim.main 은 모든 맥락을 한 번에 돌리므로, 인격 하나의 data/gift_sim.json identities 행을 내는 단계만 떼어 같은 순서로 부른다:
  편성 번호 찾기(묶음 2 x 번호 1~7, SEARCH_TRIALS) -> 단독 맥락 번호 고르기 -> 기프트 없음·전부·범용만 TRIALS 회 -> pack·slot_avg.
job() 은 giftsim 의 것을 그대로 쓰며, 프로세스 풀 없이 한 줄로 돈다.
"""
import collections
import contextlib
import itertools
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "pipeline"))
import giftsim as GS  # noqa: E402

_L = {}


def load():
    if not _L:
        GS.load()
        W = GS.W
        _L["floor"] = [[g, 2] for g in GS.resolve(g for g in W["eff"] if W["kw"][g] == "범용")]
    return GS.W


@contextlib.contextmanager
def giftsim_process_globals():
    """giftsim.py 프로세스와 같은 sim 전역으로 잠깐 바꿈 (2026-12-21).
    giftsim.load 는 팀 공급·부정 효과·자기 버프·NEVER 만 파일에서 다시 채우고, sim.main 이 재는 TEAM_DMG(보스 흐트러짐 모형 팀 평균)와
    ASSOC(소속 아군, PR #66)는 건드리지 않는다. giftsim.py 를 따로 돌리면 둘 다 비어 있다(config 기본 45·30, 아군 보정 없음).
    같은 pytest 세션의 simenv.setup 이 TEAM_DMG 를 채워 두므로, 그대로 두면 data/gift_sim.json 과 다른 보스 모형으로 돈다
    (12/18 느린 검증에서 87/198명이 어긋났던 원인). 끝나면 되돌려 다른 검증에 영향 없음."""
    S = GS.S
    saved = list(S.TEAM_DMG), dict(getattr(S, "ASSOC", {}))
    S.TEAM_DMG[:] = []
    if hasattr(S, "ASSOC"):
        S.ASSOC.clear()
    try:
        yield
    finally:
        S.TEAM_DMG[:] = saved[0]
        if hasattr(S, "ASSOC"):
            S.ASSOC.clear()
            S.ASSOC.update(saved[1])


def solo_args(i):
    """단독 맥락의 (T, ta, sup, 묶음 전부, 범용만, 맥락 이름)."""
    W = load()
    T, ta, sup = GS.solo_ctx(i)
    fm = GS.families(None, T)
    nm = f"solo:{i}"
    W["dead"][nm] = []
    b = GS.all_in(fm, [i], T, ta, W["dead"][nm])
    W["sup_ctx"][nm] = sup
    return T, ta, sup, b, _L["floor"], nm, fm


def solo_entry(i, search_trials=None, trials=None):
    """data/gift_sim.json identities[str(i)] 와 같은 dict (giftsim.main 단독 맥락 부분과 같은 계산, giftsim.py 프로세스와 같은 sim 전역)."""
    with giftsim_process_globals():
        return _solo_entry(i, search_trials, trials)


def _solo_entry(i, search_trials=None, trials=None):
    W = load()
    ST = search_trials or GS.SEARCH_TRIALS
    TR = trials or GS.TRIALS
    T, ta, sup, b, floor, nm, fm = solo_args(i)
    st_ = GS.seats([i])
    sres = {}
    for gift, bun in (("deck", b), ("floor", floor)):
        for st in st_:
            for n in range(1, 8):
                sres[(gift, st, n)] = GS.job((st, bun, T, n, ta, sup, {"fixer_last": False}, ST))

    def v8(r):
        return sum(r["curve"]) * (1 + r["hp_frac"] / 0.9) if r else 0.0
    slots = {}
    for gift in ("deck", "floor"):
        best_ = max(itertools.permutations(range(1, 8), len(st_)),
                    key=lambda ns: (sum(v8(sres[(gift, x, n)]) for x, n in zip(st_, ns)), [-n for n in ns]))
        slots[gift] = GS.entry_slots(dict(zip(st_, best_)))

    def run(gift):
        sl = slots["floor" if gift == "floor" else "deck"]
        info = {"fixer_last": GS.fixer_last([i], sl) == i}
        bun = b if gift == "deck" else floor if gift == "floor" else None
        return GS.job((i, bun, T, sl.get(i), ta, sup, info, TR) if TR != GS.TRIALS else (i, bun, T, sl.get(i), ta, sup, info))
    rb, rg, rf = run(None), run("deck"), run("floor")

    def slot_avg(gift):
        pick = {x: (slots[gift][GS.entry(x)][x[1]] if isinstance(x, tuple) else slots[gift][x]) for x in st_}
        tot = lambda ns: sum(v8(sres[(gift, x, n)]) for x, n in zip(st_, ns))
        vs = [tot(ns) for ns in itertools.permutations(range(1, 8), len(st_))]
        v0 = tot([pick[x] for x in st_])
        return (sum(vs) / len(vs)) / v0 if vs and v0 > 0 else 1.0

    def pack(b_, g, mult=1.0):
        if not b_ or not g or b_["avg"] <= 0:
            return None
        hp = (g["hp_frac"] / 0.9 + 1) * mult - 1
        b8, g8 = sum(b_["curve"]), sum(g["curve"]) * (1 + hp)
        return {"base_avg": round(b_["avg"], 2), "gift_avg": round(g["avg"] * (1 + hp), 2),
                "base_last": round(b_["curve"][-1], 2), "gift_last": round(g["curve"][-1] * (1 + hp), 2),
                "base_8": round(b8, 1), "gift_8": round(g8, 1), "gain": round(g8 / b8 - 1, 3), "lg": round(math.log(g8 / b8), 4),
                "hp_share": round(hp, 3), "kw_share_base": round(b_["kw"] / b_["avg"], 3) if b_["avg"] else 0,
                "kw_share_gift": round(g["kw"] / g["avg"], 3) if g["avg"] else 0,
                "curve_base": [round(v, 1) for v in b_["curve"]], "curve_gift": [round(v * (1 + hp), 1) for v in g["curve"]]}
    sa, sf = slot_avg("deck"), slot_avg("floor")
    p = pack(rb, rg, sa)
    f = pack(rb, rf, sf)
    if not p:
        return None
    p["floor_gain"] = f["gain"] if f else None
    p["floor_lg"] = f["lg"] if f else None
    p["ctx"] = "단독"
    p["fams"] = fm
    p["slot"] = slots["deck"].get(i)
    p["slot_avg_x"], p["slot_avg_x_floor"] = round(sa, 3), round(sf, 3)
    return p


def one_job(i, trials=40, gift="floor"):
    """단독 맥락 기프트 job 하나 (결정성 검증용, 편성 번호 1)."""
    T, ta, sup, b, floor, nm, fm = solo_args(i)
    with giftsim_process_globals():
        return GS.job((i, floor if gift == "floor" else b, T, 1, ta, sup, {"fixer_last": False}, trials))


def counter_free(o):
    """job 결과의 Counter 를 dict 로 (비교·JSON 용)."""
    return {k: (dict(v) if isinstance(v, collections.Counter) else v) for k, v in o.items()} if o else o
