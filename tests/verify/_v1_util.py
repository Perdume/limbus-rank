"""V1 결정성·재현성 검증 공용 (2026-12-18).

- boss_row(id): sim.main() 이 data/sim.json 에 쓰는 보스 값(run_identity 결과)을 다시 낸다. 짝 인격(쐐기 사무소 해결사)은
  main 처럼 두 인격을 각각 돌려 수치 sim_ 값을 평균한다.
- strong_clash(id): _main_one 의 강한 적 실행 (seed = id + 1, 보스 실행이 채운 NEVER 그대로) 의 sim_clash.
- diff(a, b): 두 결과 dict 의 다른 칸 목록 (실수는 정확히 같아야 같다).
- SAMPLE: 빠른 검증용 표본. 인격 번호 끝자리 분포·메커니즘 스크립트(mech)·이중 키워드·짝 인격·조건 못 채움(sim_never)을 섞었다.
"""
import copy
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

# run_identity 가 돌려주는 보스 값 (data/sim.json 의 같은 이름 칸)
BOSS_KEYS = ("sim_dmg", "sim_kw", "sim_total", "sim_clash", "sim_unparsed", "sim_transform", "sim_panic", "sim_shared",
             "sim_reuse", "sim_curve", "sim_surv", "sim_dead", "sim_taken", "sim_heal", "sim_staggered", "sim_sp",
             "sim_ally_sp", "sim_ally_hp", "sim_stg_team", "sim_stg_kw", "sim_boss_stg", "sim_thr", "sim_tb", "sim_bleed",
             "sim_reuse_rate", "sim_never")

# 빠른 표본 (15명): 10101 이상 첫 인격, 메커니즘 스크립트 있는 인격 여럿, 짝 인격 10316, 이중 키워드, sim_never 있는 인격
SAMPLE = (10101, 10116, 10203, 10315, 10316, 10404, 10512, 10608, 10614, 10711, 10715, 10917, 11107, 11213, 11216)


def _sim():
    import simenv
    return simenv.sim


def pair_of():
    """main 의 짝 인격 합치기와 같은 규칙: {남는 id: 빠지는 id}."""
    import simenv
    ids, rows = simenv.ids(), simenv.rows()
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


def boss_row(iid, trials=200):
    """data/sim.json 한 행의 보스 몫. 짝 인격이면 main 처럼 평균."""
    import simenv
    b = simenv.run_boss(iid, trials=trials)
    drop = pair_of().get(iid)
    if not drop or b is None:
        return b
    d = simenv.run_boss(drop, trials=trials)
    keep = dict(b)
    for k, v in list(keep.items()):
        if k.startswith("sim_") and isinstance(v, (int, float)) and isinstance(d.get(k), (int, float)):
            keep[k] = (v + d[k]) / 2
    keep["sim_reuse_rate"] = {**d.get("sim_reuse_rate", {}), **keep.get("sim_reuse_rate", {})}
    keep["sim_never"] = sorted(set(keep.get("sim_never", [])) | set(d.get("sim_never", [])))
    return keep


def strong_clash(iid, trials=200):
    """_main_one 의 강한 적 실행: 보스 실행 뒤(NEVER 채워진 채) seed = id + 1."""
    import simenv
    sim = simenv.sim
    simenv.run_boss(iid, trials=trials)
    st = sim.run_identity(simenv.by_id()[iid], simenv.rows().get(iid, {}), "strong", simenv.defs(), seed=iid + 1, trials=trials)
    return st["sim_clash"] if st else None


def strong_row(iid, trials=200):
    """짝 인격이면 두 인격 평균 (main 의 합치기)."""
    v = strong_clash(iid, trials)
    drop = pair_of().get(iid)
    if drop and isinstance(v, (int, float)):
        w = strong_clash(drop, trials)
        if isinstance(w, (int, float)):
            v = (v + w) / 2
    return v


def pick(o, keys=BOSS_KEYS):
    return {k: o.get(k) for k in keys} if o else None


def diff(a, b, keys=BOSS_KEYS):
    """다른 칸 [(칸, a 값, b 값)]. 실수도 == 로 (반올림한 값이라 같은 코드·씨앗이면 비트까지 같아야 한다)."""
    if a is None or b is None:
        return [] if a is b else [("<row>", a is None, b is None)]
    return [(k, a.get(k), b.get(k)) for k in keys if a.get(k) != b.get(k)]


def snapshot(obj):
    """입력 불변 검사용 깊은 사본."""
    return copy.deepcopy(obj)


# ---------- 하위 프로세스 (PYTHONHASHSEED·프로세스 수) ----------
_CHILD = r"""
import json, os, sys
sys.path.insert(0, {here!r})
sys.path.insert(0, os.path.join({root!r}, "pipeline"))
import simenv, _v1_util as U
simenv.setup()
ids = json.loads(sys.argv[1]); trials = int(sys.argv[2]); mode = sys.argv[3]
out = {{}}
if mode == "boss":
    for i in ids:
        out[str(i)] = U.pick(simenv.run_boss(i, trials=trials))
elif mode == "pmap":
    sim = simenv.sim
    sim._P["v1_trials"] = trials
    res = sim.pmap(U._pm_one, [simenv.by_id()[i] for i in ids])
    out = {{str(i): r for i, r in zip(ids, res)}}
json.dump(out, sys.stdout, ensure_ascii=False, sort_keys=True)
"""


def _pm_one(i):
    """pmap 작업자 몫 (fork 로 물려받음): _main_one 의 보스 부분."""
    import simenv
    return pick(simenv.run_boss(i["id"], trials=simenv.sim._P["v1_trials"]))


def child(ids, trials=40, mode="boss", hashseed=None, procs="1", timeout=600):
    """새 파이썬 프로세스에서 ids 를 돌려 {id 문자열: 보스 값} 을 받는다."""
    env = dict(os.environ)
    env["SIM_PROCS"] = str(procs)
    if hashseed is not None:
        env["PYTHONHASHSEED"] = str(hashseed)
    code = _CHILD.format(here=HERE, root=ROOT)
    r = subprocess.run([sys.executable, "-c", code, json.dumps(list(ids)), str(trials), mode], env=env,
                       capture_output=True, text=True, timeout=timeout, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-3000:])
    return json.loads(r.stdout)
