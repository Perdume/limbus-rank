"""V8 끝까지 (2026-12-21): 효과 JSON 층을 끈(text)·켠(json) 전체 계산 두 벌의 data/ 를 맞댄 울타리.

두 벌은 tools/verify/v8_e2e_run.sh 로 만든다 (4코어 약 20분, slow). LIMBUS_V8_E2E=<작업 폴더> (그 아래 text/data, json/data) 가
있을 때만 돈다. 울타리는 '스위치가 인격 컴파일만 바꾼다' 는 설계와, 12-21 첫 측정(원본 고정, main d71efd6 코드)에서 본 크기다:
- E.G.O 순위는 그대로 (스위치는 E.G.O 읽기를 안 건드림)
- 인격 종합 순위 상위 10 구성 그대로 (안에서 자리 바꿈은 허용), 평균 이동 1.5칸 아래
- 팀 키워드 공급 바뀜은 침잠 횟수만 (10807 '[진동]이 있는 대상에게 … 침잠 횟수 1 증가' 조건, test_v8_lines 의 xfail), 30% 아래
"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools", "verify"))

W = os.environ.get("LIMBUS_V8_E2E")
pytestmark = [pytest.mark.slow,
              pytest.mark.skipif(not (W and os.path.isdir(os.path.join(W, "text", "data")) and os.path.isdir(os.path.join(W, "json", "data"))),
                                 reason="LIMBUS_V8_E2E=<작업 폴더> (tools/verify/v8_e2e_run.sh 결과) 일 때만")]


@pytest.fixture(scope="module")
def E():
    import v8_e2e
    return v8_e2e


@pytest.fixture(scope="module")
def ranks(E):
    return {r["file"]: r for r in E.rank_diff(os.path.join(W, "text", "data"), os.path.join(W, "json", "data"))}


def test_ego_ranks_unchanged(ranks):
    moved = {f: r["moved"] for f, r in ranks.items() if f.startswith("ego_") and r["moved"]}
    assert not moved, f"효과 JSON 층은 인격만 바꾸는데 E.G.O 순위가 움직임: {moved}"


def test_identity_top10_and_mean_shift(ranks):
    for f in ("identity_overall.csv", "identity_holistic.csv"):
        r = ranks[f]
        assert set(r["top10_a"]) == set(r["top10_b"]), f"{f} 상위 10 구성이 바뀜: {r['top10_a']} -> {r['top10_b']}"   # 안에서 자리 바꿈은 허용 (12-21: 6↔7, 8↔9)
        assert r["mean_abs"] < 1.5, f"{f} 평균 이동 {r['mean_abs']:.2f}칸 (12-21 측정 0.8 안팎)"


def test_team_supply_only_sinking_count(E):
    import json
    a = json.load(open(os.path.join(W, "text", "data", "sim_team_supply.json"), encoding="utf-8"))
    b = json.load(open(os.path.join(W, "json", "data", "sim_team_supply.json"), encoding="utf-8"))
    ch, _, nk = E.json_diff(a, b)
    big = [(k, x, y) for k, x, y in ch if x and abs(y - x) / abs(x) > 0.05]
    assert nk == 0 and {k for k, _, _ in big} <= {"Sinking[1]"}, big
    assert all(abs(y - x) / abs(x) < 0.30 for _, x, y in big), big
