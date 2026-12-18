"""V8 두 해석기 대조 — E.G.O 표본 (2026-12-18 검증 V8).

엔진이 E.G.O 스킬에서 적에게 주는 단순 부여(score.ego_buffs, 데이터 buffs 를 설명문으로 맞춘 것)와
Gemini E.G.O JSON(v7 수정본, 읽기만)이 같은 코인 줄에서 읽은 양을 맞댄다 (tools/verify/v8_ego.compare).
- 일치 수가 오늘 값보다 떨어지지 않고, 다른 열쇠는 원문을 읽어 판정한 22 개 안에 있다.
- 판정 (보고서 (d)): 나비 표기 12 (무작위 나비·산나비/죽은나비 표현 차이), 무작위·범위 대상 5·조건부 3 (맞대기 밖), 20804 JSON 이 조건부 무작위 2 를 합침 (엔진 맞음),
  20608 데이터 buffs 2 대 설명문 1 (엔진은 데이터를 따름). 엔진이 잘못 읽은 E.G.O 줄은 찾지 못했다.
Gemini 파일이 없으면 건너뛴다.
"""
import importlib.util
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_spec = importlib.util.spec_from_file_location("v8_ego", os.path.join(ROOT, "tools", "verify", "v8_ego.py"))
EG = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(EG)

# ── 오늘(2026-12-18, d71efd6) 값 ──
COMPARED_MIN = 323
SAME_MIN = 301
# (스킬 id, 코인 0부터, 상태, 위력/횟수)
KNOWN = {
    # 나비: '무작위 [나비] N' (엔진은 무작위라 단순 부여로 안 셈) · '[나비](산나비)/(죽은나비)' 를 엔진은 위력/횟수로 나눠 담음 — 표현 차이
    (2010911, 0, "나비", "위력"), (2010911, 1, "나비", "위력"), (2010911, 2, "나비", "위력"), (2010911, 3, "나비", "위력"),
    (2010911, 4, "나비", "위력"), (2010911, 4, "나비", "횟수"), (2010921, 0, "나비", "위력"), (2010921, 1, "나비", "횟수"),
    (2120711, 0, "나비", "위력"), (2120711, 1, "나비", "위력"), (2120721, 0, "나비", "위력"), (2120721, 0, "나비", "횟수"),
    # 무작위·범위 대상 (무작위 적 5명 등) — 한쪽만 대상 1 의 양으로 셈
    (2010521, 0, "나태 취약", "위력"), (2050411, 0, "화상", "위력"), (2050421, 0, "화상", "위력"), (2050711, 2, "장미 쐐기", "횟수"),
    (2110521, 0, "취약", "위력"),
    # 공명 조건부 추가 부여 / 조건부 줄
    (2100711, 1, "저주", "위력"), (2120521, 0, "위력 감소", "위력"), (2120621, 0, "우울 취약", "위력"),
    # 20804 카포테 이스마엘: JSON 7 = 5 + '[진동 폭발]로 흐트러진 경우 무작위 3명 화상 2' (조건부) — 엔진 맞음
    (2080421, 0, "화상", "위력"),
    # 20608 오혈읍루 홍루 침식 코인4: 설명문 '[파열] 1 부여' 대 데이터 buffs 위력 2 — 엔진은 데이터를 따름
    (2060821, 3, "파열", "위력"),
}


@pytest.fixture(scope="module")
def result():
    if not os.path.exists(EG.GEM):
        pytest.skip(f"Gemini E.G.O JSON 없음: {EG.GEM}")
    return EG.compare()


def test_ego_agreement_not_lower(result):
    """맞댄 (코인, 상태, 위력/횟수) 수와 일치 수가 오늘 값 아래로 떨어지지 않는다 (323 중 301, 93.2%)."""
    n_cmp, n_same, _ = result
    assert n_cmp >= COMPARED_MIN and n_same >= SAME_MIN, (n_cmp, n_same)


def test_ego_diffs_known(result):
    """다른 열쇠는 모두 원문을 읽어 판정한 목록 안. 새로 생기면 원문 줄을 읽고 어느 쪽이 맞는지 적은 뒤 KNOWN 에 넣는다."""
    _, _, rows = result
    new = [(r["skill"], r["coin"], r["kw"], r["stat"], r["engine"], r["json"], r["line"][:80]) for r in rows
           if (r["skill"], r["coin"], r["kw"], r["stat"]) not in KNOWN]
    assert not new, new


def _engine(ego_id, var):
    egos = json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8"))
    A = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["assumptions"]
    EG.sim.load_defs()
    s = next(e for e in egos if e["id"] == ego_id)[var]
    return s, EG.engine_side(s, A)[0]


def test_20804_engine_burn_5():
    """카포테 이스마엘 침식 코인1 '[적중시] 화상 5 부여' — 흐트러진 경우의 '무작위 캐릭터 3명에게 화상 2' 는 조건부라 엔진 단순 부여 양은 5 (JSON 은 7 로 합침)."""
    s, es = _engine(20804, "corrosion")
    assert "[적중시] 화상 5 부여" in s["coins"][0]["desc_kr"]
    assert es[(0, "화상", "위력")] == 5


def test_20608_engine_follows_data():
    """오혈읍루 홍루 침식 코인4: 설명문은 '[적중시] [파열] 1 부여' 인데 데이터 buffs 는 Burst 위력 2. 엔진은 데이터(실제 실행 값)를 따른다.
    데이터와 설명문 중 어느 쪽이 게임 동작인지 원본만으로는 가릴 수 없어 지금 읽기를 지키는 시험으로 둔다 (보고서 (d))."""
    s, es = _engine(20608, "corrosion")
    assert "[적중시] [파열] 1 부여" in s["coins"][3]["desc_kr"]
    assert es[(3, "파열", "위력")] == 2
