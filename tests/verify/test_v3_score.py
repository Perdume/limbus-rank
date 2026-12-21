"""V3 점수 층 단조성 (2026-12-18): 한 인격의 시뮬 값만 좋아지면 그 인격의 종합 판단 순위는 나빠지지 않는다.

score.py 는 data/ 에 쓰므로 저장소 사본(임시 폴더, sources 는 링크)에서 돈다. sim.json 의 한 인격 값만 바꾸고
`score.py --feedback` (run.py 마지막 점수 단계와 같음)을 다시 돌려 rank_holistic·score_holistic 을 커밋된 metrics.json 과 비교한다.
바꾸는 값: 직접 피해(sim_dmg x1.5), 키워드 값(sim_kwv x1.5 + 5), 합 승률(보통·강한 적 각각 +0.1, 1 까지).
score.py 한 번이 약 23초라 모두 @slow.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from _v3_meta import v3_env  # noqa: F401  모듈마다 sim 전역을 main 과 같게

import simenv

ROOT = simenv.ROOT
TARGETS = (11214, 10509, 10702)   # 커밋 기준 종합 순위 23·102·177위, 시뮬 비중 0.4 (아래 test_targets_spread 가 확인)
FIELDS = ("dmg", "kwv", "clash")


def _copy(dst):
    for d in ("pipeline", "data", "manual", "viewer"):
        shutil.copytree(os.path.join(ROOT, d), os.path.join(dst, d), ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(ROOT, "config.json"), dst)
    os.symlink(os.path.join(ROOT, "sources"), os.path.join(dst, "sources"))


def _score(dst):
    r = subprocess.run([sys.executable, os.path.join(dst, "pipeline", "score.py"), "--feedback"], cwd=dst,
                       capture_output=True, text=True, env={**os.environ, "SIM_PROCS": "1"})
    assert r.returncode == 0, r.stderr[-2000:]
    return {x["id"]: x for x in json.load(open(os.path.join(dst, "data", "metrics.json"), encoding="utf-8"))["identities"]}


def _bump(o, field):
    if field == "dmg":
        o["sim_dmg"] = round(o["sim_dmg"] * 1.5, 2)
        o["sim_total"] = round(o["sim_dmg"] + o["sim_kw"], 2)
    elif field == "kwv":
        o["sim_kwv"] = round(o.get("sim_kwv", 0.0) * 1.5 + 5, 2)
    else:
        o["sim_clash"] = min(1.0, (o["sim_clash"] or 0) + 0.1)
        o["sim_clash_strong"] = min(1.0, (o["sim_clash_strong"] or 0) + 0.1)


def _committed():
    return {x["id"]: x for x in simenv.load("metrics.json")["identities"]}


@pytest.mark.slow
def test_targets_spread():
    m = _committed()
    ranks = sorted(m[i]["rank_holistic"] for i in TARGETS)
    assert ranks[0] < 70 and 70 <= ranks[1] <= 140 and ranks[2] > 140, ranks


@pytest.mark.slow
def test_score_copy_reproduces(tmp_path):
    """사본에서 바꾸지 않고 돌리면 커밋된 metrics.json 의 종합 순위·점수와 똑같다 (아래 비교의 기준)."""
    _copy(str(tmp_path))
    new, old = _score(str(tmp_path)), _committed()
    diff = [i for i in old if (old[i]["rank_holistic"], old[i]["score_holistic"]) != (new[i]["rank_holistic"], new[i]["score_holistic"])]
    assert not diff, diff[:10]


@pytest.mark.slow
@pytest.mark.parametrize("iid", TARGETS)
@pytest.mark.parametrize("field", FIELDS)
def test_better_sim_not_worse_rank(tmp_path, iid, field):
    _copy(str(tmp_path))
    p = os.path.join(str(tmp_path), "data", "sim.json")
    sj = json.load(open(p, encoding="utf-8"))
    o = next(x for x in sj if x["id"] == iid)
    _bump(o, field)
    json.dump(sj, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    new, old = _score(str(tmp_path)), _committed()
    a, b = old[iid], new[iid]
    assert b["score_holistic"] >= a["score_holistic"] - 1e-9 and b["rank_holistic"] <= a["rank_holistic"], \
        (iid, field, a["rank_holistic"], b["rank_holistic"], a["score_holistic"], b["score_holistic"])
