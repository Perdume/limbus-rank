"""V8 두 해석기 대조 — 닫힌 공식(score.py) 대 몬테카를로 시뮬(sim.py) (2026-12-18 검증 V8).

같은 인격을 공식(data/metrics.json)과 시뮬(data/sim.json)이 따로 계산한다. 순위가 크게 엇갈리면 적어도 하나가 설명문을 잘못 읽었을 수 있다.
- 순위 상관이 오늘 값보다 떨어지지 않는지, 공식 상위·시뮬 하위 같은 교차 이상치가 없는지.
- 회귀 잔차가 큰 인격은 손으로 읽어 진단한 목록 안에 있어야 한다 (새 이상치가 생기면 읽고 목록에 넣는다).
- 공식 쪽 반격 후보 고르기(score.counter_ok)가 '다른 스킬로 발동되는 반격'을 놓친 인격은 xfail(strict) 로 남긴다.
표와 진단은 tools/verify/v8_formula_sim.py 가 /tmp/limbus_verify/v8/formula_sim.tsv, counter_audit.tsv 에 쓴다.
"""
import pytest

import _v8_fs as F

# ── 오늘(2026-12-18, d71efd6) 값 ──
SPEARMAN_MIN = {("rot_dmg_psv", "sim_dmg"): 0.85,          # 오늘 0.8695
                ("rot_clash_win_sp45", "sim_clash"): 0.76,  # 오늘 0.7838
                ("rot_dmg_total_cond", "sim_total"): 0.70}  # 오늘 0.7236
# log(sim_dmg) ~ log(rot_dmg_psv) 잔차 |z| >= 2 인 인격, 손으로 읽은 진단 (보고서 (d))
KNOWN_RESID = {
    10508: "공식 결함 — 골단(S3 합 패배 뒤 사용)을 반격으로 셈",
    11018: "모형 차이 — 변신·추가 스킬 스크립트",
    10415: "모형 차이 — 공간참 추가 스킬 연쇄",
    11005: "공식 한계 — 마이너스 코인",
    11205: "생존 결합 — 시뮬에서 일찍 죽음",
    11007: "생존 결합",
    11001: "생존 결합",
    10212: "공식 결함 — 운해현현[雲解顯現] 꼬리표 때문에 변환 반격을 못 거름",
    10711: "모형 차이 — 집중【저격】 스크립트",
    10613: "팀 가정 차이 — 흑수환염 최대 중첩",
}
# 다른 스킬이 부르는 반격을 빼면 counter_dmg 가 바뀌는 인격 (tools/verify/v8_formula_sim.py)
KNOWN_COUNTER = {10212, 10306, 10508, 10814, 11012}


@pytest.fixture(scope="module")
def data():
    return F.metrics(), F.sims(), F.identities(), F.skill_rows()


@pytest.mark.parametrize("fkey,skey", list(SPEARMAN_MIN))
def test_rank_agreement_not_lower(data, fkey, skey):
    """공식과 시뮬의 순위 상관(스피어만)이 오늘 값 아래로 떨어지지 않는다 (198 인격 모두 짝)."""
    M, S, _, _ = data
    rho, n = F.spearman(fkey, skey, M, S)
    assert n >= 198
    assert rho >= SPEARMAN_MIN[(fkey, skey)], f"{fkey}~{skey} 스피어만 {rho:.4f}"


def test_no_cross_outliers(data):
    """공식 피해 상위 20 인데 시뮬 하위 50 (또는 반대) 인 인격이 없다."""
    M, S, _, _ = data
    assert F.cross_outliers("rot_dmg_psv", "sim_dmg", 20, 50, M, S) == []


def test_residual_outliers_known(data):
    """로그-로그 회귀 잔차 |z| >= 2 인 인격은 모두 손으로 읽어 진단한 목록 안에 있다. 새로 생기면 원인을 읽고 KNOWN_RESID 에 넣는다."""
    M, S, I, _ = data
    rows, _ = F.residuals("rot_dmg_psv", "sim_dmg", M, S)
    new = {r["id"]: f"{I[r['id']]['title_kr']} {I[r['id']]['sinner_kr']} 공식 #{r['f_rank']} 시뮬 #{r['s_rank']} z {r['z']:+.2f}"
           for r in rows if abs(r["z"]) >= 2.0 and r["id"] not in KNOWN_RESID}
    assert not new, new


def test_counter_audit_matches_score_when_nothing_dropped(data):
    """다시 읽기(_v8_fs.counter_audit)가 score.counter_ok 를 그대로 흉내 내는지: 뺀 반격이 없는 인격은 counter_dmg 가 같아야 한다."""
    M, _, I, SK = data
    rows = F.counter_audit(I, SK, M, all_rows=True)
    assert len(rows) == 198
    bad = [(x["id"], x["counter_dmg"], x["recalc"]) for x in rows if not x["dropped"] and abs(x["counter_dmg"] - x["recalc"]) > 0.01]
    assert not bad


def test_counter_audit_changed_known(data):
    """한자 꼬리표를 떼고 '… 스킬 사용' 까지 읽으면 counter_dmg 가 바뀌는 인격은 오늘 아는 다섯뿐."""
    M, _, I, SK = data
    changed = {x["id"] for x in F.counter_audit(I, SK, M) if abs(x["counter_dmg"] - x["recalc"]) > 0.01}
    assert changed == KNOWN_COUNTER


def _counter(data, iid, name):
    M, _, I, SK = data
    row = next(r for r in SK[iid] if r["name"] == name)
    return M[iid]["counter_dmg"], float(row["dmg_total_cond"])


def test_10212_conversion_counter_is_referenced(data):
    """흑수 - 묘 필두 파우스트: 스킬 '눈으로도 귀로도 쫓지 못하게.'·수비 '초속호위[超速護衛]' 설명문에
    "'흑수 묘 오의 - 운해현현'으로 발동됨" 이 있다 (꼬리표 없이). 곧 운해현현은 [천구성도] 10 이상일 때의 변환 스킬이다."""
    _, _, I, _ = data
    i = I[10212]
    refs = [s["name_kr"] for s in i["skills"] + i["defense_skills"] if "'흑수 묘 오의 - 운해현현'으로 발동됨" in (s["desc_kr"] or "")]
    assert refs == ["눈으로도 귀로도 쫓지 못하게.", "초속호위[超速護衛]"]
    assert "흑수 묘 오의 - 운해현현[雲解顯現]" in [s["name_kr"] for s in i["defense_skills"]]


@pytest.mark.xfail(strict=True, reason="발견: score.counter_ok 가 한자 꼬리표 붙은 변환 반격을 못 거름 — 10212 흑수 - 묘 필두 파우스트, "
                                      "원문 \"[사용전] [천구성도]가 10 이상이면, '흑수 묘 오의 - 운해현현'으로 발동됨\" 인데 스킬 이름은 "
                                      "'흑수 묘 오의 - 운해현현[雲解顯現]' 이라 정규식이 안 맞음. counter_dmg 52.54 (=0.5x105.08), 진짜 반격 '존명.' 이면 12.7")
def test_10212_counter_excludes_conversion(data):
    """counter_dmg 는 기본 반격 '존명.' 의 피해(x 반격 발동률 0.5)를 넘지 않아야 한다. 변환 반격은 [천구성도] 10 이상일 때만."""
    cdmg, base = _counter(data, 10212, "존명.")
    assert cdmg <= 0.5 * base + 0.01, f"counter_dmg {cdmg} > 0.5 x 존명. {base}"


def test_10508_golddan_is_s3_followup(data):
    """검계 우두머리 뫼르소: '골단' 은 S3 '육참' 의 '[합 패배] 피격 후 골단 스킬 사용' 으로만 나가는 반격이다."""
    _, _, I, _ = data
    i = I[10508]
    s3 = next(s for s in i["skills"] if s["name_kr"] == "육참")
    assert "[합 패배] 피격 후 골단 스킬 사용" in s3["desc_kr"]
    assert {s["name_kr"] for s in i["defense_skills"] if s["def_type_kr"] == "반격"} == {"살주", "골단"}


@pytest.mark.xfail(strict=True, reason="발견: score.counter_ok 가 '… 스킬 사용' 표현을 못 거름 — 10508 검계 우두머리 뫼르소, S3 육참 원문 "
                                      "'[합 패배] 피격 후 골단 스킬 사용'. 골단(121.5)을 수비 반격으로 셈해 counter_dmg 60.75, "
                                      "rot_dmg_psv 공식 #6 대 시뮬 #102 (잔차 z -3.05, 전체 1위). 수비 반격 '살주' 면 10.94")
def test_10508_counter_is_overthrow(data):
    """counter_dmg 는 수비 칸 반격 '살주' 의 피해 x 0.5 여야 한다."""
    cdmg, base = _counter(data, 10508, "살주")
    assert cdmg == pytest.approx(0.5 * base, abs=0.01), f"counter_dmg {cdmg} != 0.5 x 살주 {base}"


@pytest.mark.parametrize("iid,base_name", [(10306, "배로 갚기"), (10814, "가만 안둬요"), (11012, "동부에서 몸 좀 풀어보죠")])
@pytest.mark.xfail(strict=True, reason="발견(중간 확신): 공명 조건으로 바뀌는 반격 \"… 이상이면, 반격 시 '…' 스킬을 사용함\" 을 counter_ok 가 "
                                      "못 거름. score.py 주석은 '조건부 변환 반격은 뺀다' 고 하나 정규식은 '…으로 발동/변경' 만 봄 "
                                      "(10306 22.25→10.7, 10814 33.0→11.1, 11012 40.3→10.7)")
def test_resonance_counter_excluded(data, iid, base_name):
    """질투 완전 공명 등 조건으로만 쓰는 반격은 빼고, 기본 반격 피해 x 0.5 가 counter_dmg 여야 한다 (score.py 의 '조건부 변환 반격' 규칙)."""
    cdmg, base = _counter(data, iid, base_name)
    assert cdmg == pytest.approx(0.5 * base, abs=0.01), f"{iid} counter_dmg {cdmg} != 0.5 x {base_name} {base}"
