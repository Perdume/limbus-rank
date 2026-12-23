"""V7 검증 공용 (몬테카를로 잡음·가정 민감도, 2026-12-18 사용자 "검증 아이디어와 방안을 구축한다음에 테스트 돌려").

- sim_one(id, seed, trials, turns): sim._main_one 중 점수에 들어가는 실행만 (보스 + NEVER 다시 돌리기, 강적, 키워드 값).
  seed=None·trials=200·turns=8 이면 data/sim.json 값과 같다 (keyword_value 도 같은 씨앗을 쓰도록 seed 를 받게 다시 씀).
- alt_simjson(runs): 다른 씨앗으로 다시 돌린 값으로 data/sim.json 사본을 만든다 (짝 인격 평균은 sim.main 과 같게).
- fast_rank(run_dir): score.py main 을 종합 판단 순위(rank_holistic)를 정한 곳까지만 돌린다 (덱 계산 앞에서 멈춤, 파일 안 씀).
  run_dir 은 config.json · data/ 를 가진 폴더 (make_run_dir 가 만든다: data/ 는 커밋된 파일 심볼릭 링크, 바꾼 sim.json 만 실제 파일).
- 공유 data/ 에는 아무것도 쓰지 않는다. 결과·작업 폴더는 V7_OUT (기본 /tmp/limbus_verify/v7), V7_RUNS (기본 /tmp/v7_runs).
"""
import copy
import json
import math
import os
import re
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PIPE = os.path.join(ROOT, "pipeline")
D = os.path.join(ROOT, "data")
OUT = os.environ.get("V7_OUT", "/tmp/limbus_verify/v7")
RUNS = os.environ.get("V7_RUNS", "/tmp/v7_runs")
sys.path.insert(0, HERE)
sys.path.insert(0, PIPE)

# score.py 가 sim.json 에서 읽는 값 (종합 판단: 피해·키워드·합·생존 섞기, 재사용 빈도) + 비교용 sim_total
SCORE_KEYS = ("sim_dmg", "sim_stg_team", "sim_stg_kw", "sim_kwv", "sim_clash", "sim_clash_strong", "sim_surv",
              "sim_unparsed", "sim_shared", "sim_total")
NUM_KEYS = ("sim_total", "sim_dmg", "sim_kw", "sim_tb", "sim_thr", "sim_stg_team", "sim_stg_kw", "sim_clash", "sim_clash_strong",
            "sim_surv", "sim_unparsed", "sim_kwv", "sim_kwv_off", "sim_kwv_dmg")
TIERS = "SABCD"


# ── 통계 (scipy 없이) ──
def rankdata(x):
    """평균 순위 (동점은 평균), 1부터."""
    x = np.asarray(x, dtype=float)
    o = np.argsort(x, kind="mergesort")
    r = np.empty(len(x))
    r[o] = np.arange(1, len(x) + 1)
    for v in np.unique(x):
        m = x == v
        if m.sum() > 1:
            r[m] = r[m].mean()
    return r


def spearman(a, b):
    ra, rb = rankdata(a), rankdata(b)
    if ra.std() == 0 or rb.std() == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def kendall(a, b):
    """Kendall tau-b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    da = np.sign(a[:, None] - a[None, :])
    db = np.sign(b[:, None] - b[None, :])
    iu = np.triu_indices(len(a), 1)
    da, db = da[iu], db[iu]
    s = float((da * db).sum())
    n1, n2 = float((da != 0).sum()), float((db != 0).sum())
    return s / math.sqrt(n1 * n2) if n1 and n2 else float("nan")


def tier_of(pos, n):
    """score.py tier_of 와 같다 (pos 는 0부터)."""
    q = pos / max(1, n)
    return "S" if q < 0.10 else "A" if q < 0.30 else "B" if q < 0.60 else "C" if q < 0.85 else "D"


def rank_compare(base, alt, top=20):
    """두 {id: rank} 비교: 평균·최대 |Δ순위|, 상위 top 명단 차이, 등급 바뀐 수."""
    ids = sorted(set(base) & set(alt))
    n = len(ids)
    d = np.array([abs(base[i] - alt[i]) for i in ids], float)
    tb = {i for i in ids if base[i] <= top}
    ta = {i for i in ids if alt[i] <= top}
    t10b = [i for i in sorted(ids, key=lambda i: base[i])][:10]
    t10a = [i for i in sorted(ids, key=lambda i: alt[i])][:10]
    flips = [i for i in ids if tier_of(base[i] - 1, n) != tier_of(alt[i] - 1, n)]
    worst = sorted(ids, key=lambda i: -abs(base[i] - alt[i]))[:10]
    return {"n": n, "mean_abs": round(float(d.mean()), 3), "median_abs": float(np.median(d)), "max_abs": int(d.max()),
            "p90_abs": float(np.percentile(d, 90)), "moved": int((d > 0).sum()),
            "spearman": round(spearman([base[i] for i in ids], [alt[i] for i in ids]), 5),
            "top%d_swaps" % top: len(tb - ta), "top10_same_set": set(t10b) == set(t10a), "top10_same_order": t10b == t10a,
            "top1_same": t10b[0] == t10a[0], "tier_flips": len(flips),
            "worst": [(i, base[i], alt[i]) for i in worst]}


# ── 시뮬 다시 돌리기 ──
_SIM = {}


def senv():
    if "env" not in _SIM:
        import simenv
        simenv.setup()
        _SIM["env"] = simenv
    return _SIM["env"]


def kw_value(sim, i, r, full, seed, trials, turns):
    """sim.keyword_value 와 같되 씨앗·시행·턴을 받는다 (본 실행과 같은 씨앗: 공통 난수)."""
    names = [k for k in (i.get("keywords_kr") or []) if k in sim.KW]
    if not names or not full:
        return {"sim_kwv": 0.0, "sim_kwv_off": round(sim.kw_part(full), 2) if full else 0.0}
    off = sim.run_identity(i, r, "boss", senv().defs(), seed=seed, trials=trials, turns=turns, block=names)
    if not off:
        return {"sim_kwv": 0.0, "sim_kwv_off": 0.0}
    return {"sim_kwv": round(max(0.0, sim.kw_part(full) - sim.kw_part(off)), 2), "sim_kwv_off": round(sim.kw_part(off), 2),
            "sim_kwv_dmg": round(full["sim_dmg"] - off["sim_dmg"], 2)}


def sim_one(iid, seed=None, trials=200, turns=8, parts=("boss", "strong", "kwv")):
    """점수에 들어가는 시뮬 값 한 벌. seed=None 이면 생산 씨앗(id, 강적 id+1)."""
    E = senv()
    sim = E.sim
    seed = iid if seed is None else seed
    i, r = E.by_id()[iid], E.rows().get(iid, {})
    b = E.run_boss(iid, trials=trials, seed=seed, turns=turns)
    if not b:
        return None
    o = {"id": iid, **{k: b.get(k) for k in NUM_KEYS if k in b}, "sim_shared": b.get("sim_shared"),
         "sim_never": b.get("sim_never") or [], "sim_reuse_rate": b.get("sim_reuse_rate") or {}}
    if "strong" in parts:
        st = sim.run_identity(i, r, "strong", E.defs(), seed=seed + 1, trials=trials, turns=turns)
        o["sim_clash_strong"] = st["sim_clash"] if st else None
    if "kwv" in parts:
        o.update(kw_value(sim, i, r, b, seed, trials, turns))
    sim.NEVER.pop(iid, None)
    return o


def pair_map():
    """짝 인격 (sim.main 과 같은 규칙): {남기는 id: 합쳐지는 id}."""
    E = senv()
    ids = E.ids()
    rows = E.rows()
    out = {}
    for i in ids:
        for p in i["passives"]:
            m = re.search(r"편성하면, 자동으로 (\S+?)의 인격이 (.+?)로 편성됨", p["desc_kr"])
            mate = m and next((o for o in ids if o["sinner_kr"] == m.group(1) and o["id"] != i["id"]
                               and (o["title_kr"] + " " + o["sinner_kr"]) == m.group(2).strip()), None)
            if not mate:
                continue
            keep, drop = (i["id"], mate["id"]) if i["id"] in rows else (mate["id"], i["id"])
            if keep not in out and drop not in out:
                out[keep] = drop
    return out


def merge_pairs(runs):
    """{id: sim_one 값} -> 짝 인격을 sim.main 처럼 자리당 평균으로 합친 {id: 값}."""
    runs = dict(runs)
    for keep, drop in pair_map().items():
        if keep in runs and drop in runs and runs[keep] and runs[drop]:
            k, d = dict(runs[keep]), runs[drop]
            for x, v in list(k.items()):
                if x.startswith("sim_") and isinstance(v, (int, float)) and isinstance(d.get(x), (int, float)):
                    k[x] = (v + d[x]) / 2
            k["sim_reuse_rate"] = {**d.get("sim_reuse_rate", {}), **k.get("sim_reuse_rate", {})}
            k["sim_never"] = sorted(set(k.get("sim_never", [])) | set(d.get("sim_never", [])))
            runs[keep] = k
            runs.pop(drop)
    return runs


def committed_sim_list():
    return json.load(open(os.path.join(D, "sim.json"), encoding="utf-8"))


def alt_simjson(runs, base=None):
    """커밋된 sim.json 의 점수 관련 값을 runs({id: sim_one 값}, 짝 합치기 전)로 바꾼 목록. runs 에 없는 인격은 그대로."""
    base = copy.deepcopy(base if base is not None else committed_sim_list())
    m = merge_pairs(runs)
    for o in base:
        a = m.get(o["id"])
        if not a:
            continue
        for k, v in a.items():
            if k != "id":
                o[k] = v
    return base


# ── 점수 (score.py) ──
def make_run_dir(name, cfg_patch=None, sim_list=None, cfg=None):
    """RUNS/name 에 config.json(바꾼 것) + data/(커밋 파일 심볼릭 링크, sim.json 만 바꿀 수 있음)."""
    rd = os.path.join(RUNS, name)
    dd = os.path.join(rd, "data")
    os.makedirs(dd, exist_ok=True)
    for f in os.listdir(D):
        p = os.path.join(dd, f)
        if os.path.lexists(p):
            if os.path.islink(p) or os.path.isfile(p):
                os.remove(p)
            else:
                continue
        if f == "sim.json" and sim_list is not None:
            json.dump(sim_list, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        else:
            os.symlink(os.path.join(D, f), p)
    for f in ("manual", "sources", "docs", "pipeline", "viewer", "sim"):
        p = os.path.join(rd, f)
        # 같은 이름의 실행 폴더가 다른 작업 트리(다른 코드)를 가리키고 남아 있으면 다시 잇는다 (2026-12-22: 남은 링크로 엉뚱한 코드를 돌려 실패)
        if os.path.islink(p) and os.readlink(p) != os.path.join(ROOT, f):
            os.remove(p)
        if not os.path.lexists(p) and os.path.exists(os.path.join(ROOT, f)):
            os.symlink(os.path.join(ROOT, f), p)
    c = copy.deepcopy(cfg) if cfg is not None else json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    if cfg_patch:
        for path, v in cfg_patch.items():
            set_path(c, path, v)
    json.dump(c, open(os.path.join(rd, "config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return rd


def get_path(d, path):
    for k in path.split("."):
        d = d[k] if not isinstance(d, list) else d[int(k)]
    return d


def set_path(d, path, v):
    ks = path.split(".")
    for k in ks[:-1]:
        if isinstance(d, list):
            d = d[int(k)]
        else:
            d = d.setdefault(k, {})
    if isinstance(d, list):
        d[int(ks[-1])] = v
    else:
        d[ks[-1]] = v


KEEP = ("rank_holistic", "score_holistic", "tier_holistic", "c_damage", "c_clash", "c_keyword", "c_support", "surv_mix", "sim_w",
        "rank_overall", "rank_damage", "rank_clash", "rank_survival", "rank_mirror")


def fast_rank(run_dir, timeout=600):
    """run_dir 의 config.json·data 로 score.py 를 종합 판단 순위까지 돌려 {id: {rank_holistic, score_holistic, ...}}.
    소속 아군 할인(team_adj, 2026-12-12)은 score.py 가 덱 계산 뒤에 빼므로, run_dir/data/metrics.json 의 할인을 그대로 더해 종합 순위·등급을 다시 매긴다
    (씨앗·가정값을 바꿔도 할인은 그대로라고 본다. 나머지 순위는 할인 전)."""
    p = subprocess.run([sys.executable, os.path.abspath(__file__), "fastscore", run_dir], capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-3000:])
    out = {int(k): v for k, v in json.loads(p.stdout.strip().splitlines()[-1]).items()}
    adj = {r["id"]: r.get("team_adj") or 0.0 for r in json.load(open(os.path.join(run_dir, "data", "metrics.json"), encoding="utf-8"))["identities"]}
    for i, v in out.items():
        v["score_holistic"] = round(v["score_holistic"] + adj.get(i, 0.0), 4)
    for n, i in enumerate(sorted(out, key=lambda i: -out[i]["score_holistic"])):
        out[i]["rank_holistic"], out[i]["tier_holistic"] = n + 1, tier_of(n, len(out))
    return out


def _fastscore_main(run_dir):
    import io
    import types

    class _Stop(Exception):
        pass
    import build   # 진짜 모듈 (parse_mods 는 순위 계산 중에 쓴다). 덱 시너지 표를 읽는 첫 호출에서 멈춘다 (score.py 1747줄, 순위를 정한 뒤)
    _lj = build.load_json

    def load_json(p, *a, **k):
        if "schema-craft-synergy" in str(p):
            raise _Stop(p)
        return _lj(p, *a, **k)
    build.load_json = load_json
    import score
    if os.environ.get("V7_GIFT_STUB", "1") == "1":
        # 거울 던전 덱 기프트 묶음(giftval.Bundler.bundle)은 덱 거울 점수에만 쓰이고 인격 종합 판단에는 안 들어간다. 시간의 3/4 이라 빈 묶음으로 바꾼다
        # (tests/verify/test_v7_noise.py::test_fast_rank_matches_committed 가 커밋 순위와 같음을 확인, V7_GIFT_STUB=0 이면 진짜로)
        score.GVAL.Bundler.bundle = lambda self, A: (0.0, [])
    score.ROOT = run_dir
    cap = {}
    orig = score.apply_presets

    def ap(rows, ps, *a, **k):
        if list(ps) == ["holistic"]:
            cap["rows"] = rows
        return orig(rows, ps, *a, **k)
    score.apply_presets = ap
    sys.argv = ["score.py", "--feedback"]
    so = sys.stdout
    sys.stdout = io.StringIO()
    try:
        score.main()
    except _Stop:
        pass
    finally:
        sys.stdout = so
    rows = cap["rows"]
    print(json.dumps({r["id"]: {k: r.get(k) for k in KEEP} for r in rows}, ensure_ascii=False))


def committed_metrics():
    return {r["id"]: r for r in json.load(open(os.path.join(D, "metrics.json"), encoding="utf-8"))["identities"]}


def stratified_sample(n, seed=7):
    """커밋 종합 판단 순위를 n 칸으로 나눠 칸마다 하나 (짝으로 합쳐지는 인격 제외, 결정적)."""
    import random
    m = committed_metrics()
    simd = {o["id"] for o in committed_sim_list()}
    ids = sorted((i for i in m if i in simd), key=lambda i: m[i]["rank_holistic"])
    rnd = random.Random(seed)
    out = []
    for k in range(n):
        lo, hi = k * len(ids) // n, (k + 1) * len(ids) // n
        if hi > lo:
            out.append(ids[rnd.randrange(lo, hi)])
    return out


def save(name, obj):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    json.dump(obj, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    return p


def load(name):
    p = os.path.join(OUT, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "fastscore":
    _fastscore_main(sys.argv[2])
