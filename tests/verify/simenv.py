"""검증 테스트 공용: sim.main() 과 같은 전역 상태를 만들고 data/sim.json 값을 다시 낸다.

- data/sim_team_supply.json · sim_team_neg.json · sim_ally_supply.json 과 소속 아군 보정 sim_assoc.json 을 그대로 읽는다 (main 이 쓴 값).
- TEAM_DMG(보스 흐트러짐 모형 팀 평균)는 main 의 사전 실행과 같게 잰 뒤 캐시한다 (LIMBUS_VERIFY_CACHE, 기본 /tmp/limbus_verify_cache).
- run_boss(id) 는 sim._main_one 의 보스 부분(NEVER 다시 돌리기 포함)과 같다.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import runinfo  # noqa: E402
import sim  # noqa: E402

D = os.path.join(ROOT, "data")
CACHE = os.environ.get("LIMBUS_VERIFY_CACHE", "/tmp/limbus_verify_cache")
DMG_INPUTS = ("sources.json", "identities.json", "metrics.json", "sim_team_supply.json", "sim_team_neg.json", "sim_ally_supply.json", "sim_assoc.json")   # 사전 실행이 읽는 data/ 파일
_S = {}


def load(name):
    return json.load(open(os.path.join(D, name), encoding="utf-8"))


def ids():
    if "ids" not in _S:
        _S["ids"] = load("identities.json")
    return _S["ids"]


def by_id():
    if "by" not in _S:
        _S["by"] = {i["id"]: i for i in ids()}
    return _S["by"]


def rows():
    if "rows" not in _S:
        _S["rows"] = {r["id"]: r for r in load("metrics.json")["identities"]}
    return _S["rows"]


def defs():
    if "defs" not in _S:
        _S["defs"] = sim.load_defs()
    return _S["defs"]


def assoc():
    """main 이 쓴 소속 아군 보정 (sim.measure_assoc). json 이 글자로 바꾼 인격 id 를 되돌린다."""
    return {k: ({int(a): b for a, b in v.items()} if isinstance(v, dict) else v) for k, v in load("sim_assoc.json").items()}


def setup(team_dmg=True):
    """sim 전역을 main() 이 만든 상태로. team_dmg=False 면 TEAM_DMG 를 비워 config 기본값(45, 30)을 쓴다."""
    defs()
    sim.TEAM_KW_SUPPLY_BY.clear()
    sim.TEAM_KW_SUPPLY_BY.update({k: tuple(v) for k, v in load("sim_team_supply.json").items()})
    sim.TEAM_NEG_BY.clear()
    sim.TEAM_NEG_BY.update(load("sim_team_neg.json"))
    sim.ALLY_SUP.clear()
    sim.ALLY_SUP.update({int(k): v for k, v in load("sim_ally_supply.json").items()})
    sim.ASSOC.clear()
    sim.ASSOC.update(assoc())
    sim._P.update(defs=defs(), rows=rows())
    sim.TEAM_DMG[:] = team_dmg_value() if team_dmg else []
    return sim


def cache_key(root=ROOT):
    """사전 실행에 들어가는 코드(pipeline·manual·config)와 데이터의 내용 지문. 어느 하나라도 바뀌면 다시 잰다."""
    return f"{runinfo.code_hash(root)}_{runinfo.combined({f: runinfo.file_hash(os.path.join(root, 'data', f)) for f in DMG_INPUTS})}"


def team_dmg_value():
    """main 의 사전 실행(_pre_one, trials 40) 평균. 한 번 재고 캐시."""
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, f"team_dmg_{cache_key()}.json")
    if os.path.exists(p):
        return json.load(open(p))
    sim.TEAM_DMG[:] = []
    sim._P.update(defs=defs(), rows=rows())
    pre = [x for x in sim.pmap(sim._pre_one, ids()) if x]
    v = [round(sum(x[0] for x in pre) / len(pre), 2), round(sum(x[1] for x in pre) / len(pre), 2)]
    json.dump(v, open(p, "w"))
    return v


def run_boss(iid, trials=200, seed=None, **kw):
    """sim._main_one 의 보스 실행과 같다: 처음 돌려 한 번도 안 채워진 조건(sim_never)이 있으면 NEVER 에 넣고 다시."""
    i = by_id()[iid]
    r = rows().get(iid, {})
    seed = iid if seed is None else seed
    sim.NEVER.pop(iid, None)
    b = sim.run_identity(i, r, "boss", defs(), seed=seed, trials=trials, **kw)
    if b and b.get("sim_never"):
        sim.NEVER[iid] = set(b["sim_never"])
        b = {**sim.run_identity(i, r, "boss", defs(), seed=seed, trials=trials, **kw), "sim_never": b["sim_never"]}
    return b


def committed_sim():
    if "simj" not in _S:
        _S["simj"] = {o["id"]: o for o in load("sim.json")}
    return _S["simj"]
