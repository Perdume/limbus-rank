"""V8 두 해석기 대조 — 결과 수준 (2026-12-18 검증 V8, 느린 시험: LIMBUS_VERIFY_FULL=1).

같은 인격·같은 시드로 설명문 모드(기본)와 효과 JSON 모드(LIMBUS_EFFECT_SOURCE=json) 시뮬을 돌려 sim_total 을 맞댄다.
팀 맥락은 설명문 모드 값(simenv.setup)으로 고정해 인격 자기 줄 읽기 차이만 본다.
- 컴파일이 바뀌는 18 인격: 오늘 결과가 움직이는 셋(10515·10709·10807)만 움직이고 그 폭은 5% 안.
- 컴파일이 같은 인격: 같은 시드면 결과가 똑같다.
전체 표는 tools/verify/v8_outcome.py (SIM_PROCS=1, 약 75초) 가 /tmp/limbus_verify/v8/outcome.tsv 에 쓴다.
"""
import pytest

import _v8_diff as V

pytestmark = pytest.mark.slow

# test_v8_lines.KNOWN_CHANGED 와 같은 목록 (효과 JSON 층을 켜면 컴파일이 바뀌는 인격)
KNOWN_CHANGED = {10202, 10209, 10309, 10316, 10412, 10509, 10515, 10709, 10715, 10807, 10810, 10916, 11010, 11014, 11017,
                 11208, 11210, 11114}
# 그중 sim_total 이 실제로 움직이는 인격 (2026-12-18, trials 200): 10515 +1.02% (잡음 2.01%), 10709 +1.43% (1.29%), 10807 +2.41% (3.91%)
MOVED = {10515, 10709, 10807}
MAX_PCT = 5.0
# 속도 순서 모형(검증 V3-3: 빠를수록 팀원이 먼저 보스를 흐트러뜨려 내 피해가 준다) 때문에 5% 를 넘는 인격. 팀원 속도를 고정하면 차이가 사라짐을 확인했다.
SPEED_MODEL = {10709: (8.0, "JSON 층이 더하는 '[신속] 1, [합 위력 증가] 1 추가로 얻음' 의 [신속]: 2026-12-21 다시 계산한 data 에서 씨앗 3개 -4.59%, "
                            "팀원 속도 (1, 1) 고정이면 +0.00% (12/18 에는 +1.43%)")}
SAME_SAMPLE = (10101, 10511, 11206)
KEYS = ("sim_total", "sim_dmg", "sim_kw", "sim_clash")


def _run(env, iid, mode, trials=200):
    with V.effect_source(mode):
        return env.run_boss(iid, trials=trials)


@pytest.mark.parametrize("iid", sorted(KNOWN_CHANGED))
def test_json_layer_outcome(env, iid):
    """효과 JSON 층을 켜도 sim_total 이 5% 넘게 움직이지 않는다. 오늘 움직이는 셋 밖의 인격은 값이 똑같다 (바뀐 줄이 결과에 안 닿음)."""
    t = _run(env, iid, "text")
    j = _run(env, iid, "json")
    d = 100 * (j["sim_total"] - t["sim_total"]) / (t["sim_total"] or 1.0)
    lim = SPEED_MODEL.get(iid, (MAX_PCT, ""))[0]
    assert abs(d) <= lim, f"{iid}: sim_total {t['sim_total']:.2f} -> {j['sim_total']:.2f} ({d:+.2f}%)"
    if iid not in MOVED:
        assert j["sim_total"] == t["sim_total"], f"{iid}: 새로 움직임 {d:+.3f}% — 원인을 읽고 MOVED 에 넣는다"


@pytest.mark.parametrize("iid", SAME_SAMPLE)
def test_same_compile_same_outcome(env, iid):
    """컴파일 결과가 같은 인격은 두 모드에서 같은 시드면 결과가 똑같다 (모드 전환이 다른 경로로 새지 않음)."""
    assert iid not in KNOWN_CHANGED
    t = _run(env, iid, "text", trials=100)
    j = _run(env, iid, "json", trials=100)
    assert {k: t[k] for k in KEYS} == {k: j[k] for k in KEYS}
