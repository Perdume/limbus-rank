"""V8 두 해석기 대조 — 닫힌 공식(score.py) 대 몬테카를로 시뮬(sim.py) (2026-12-18 검증 V8).

같은 인격을 공식(data/metrics.json)과 시뮬(data/sim.json)이 따로 계산한다. 순위가 크게 엇갈리면 적어도 하나가 설명문을 잘못 읽었을 수 있다.
- 순위 상관이 오늘 값보다 떨어지지 않는지, 공식 상위·시뮬 하위 같은 교차 이상치가 없는지.
- 회귀 잔차가 큰 인격은 손으로 읽어 진단한 목록 안에 있어야 한다 (새 이상치가 생기면 읽고 목록에 넣는다).
- 공식 쪽 반격 후보 고르기(score.counter_ok)가 '다른 스킬로 발동되는 반격'을 빼는지 본다 (12/18 발견, 2026-12-21 고침).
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
    11018: "모형 차이 — 변신·추가 스킬 스크립트",
    10415: "모형 차이 — 공간참 추가 스킬 연쇄",
    11005: "공식 한계 — 마이너스 코인",
    11205: "생존 결합 — 시뮬에서 일찍 죽음",
    11007: "생존 결합",
    11001: "생존 결합",
    10711: "모형 차이 — 집중【저격】 스크립트",
    10613: "팀 가정 차이 — 흑수환염 최대 중첩",
    # 2026-12-21 고친 뒤 다시 계산한 data 에서 새로 문턱(2)을 넘은 셋. 10508·10212(공식 결함)는 counter_ok 고침으로 빠짐.
    10113: "모형 차이 — [찢어진 추억] 턴 종료 소멸(VolatileBuff)을 시뮬만 반영 (12/21 버프 정의 고침, sim_dmg 35.7 → 32.4, 공식 그대로)",
    10702: "생존 결합 (sim_dead 0.19). 값은 그대로, 큰 잔차 둘이 빠져 잔차 폭이 줄며 z -1.81 → -2.16",
    10617: "원인 미진단 — 시뮬 값은 31.4 → 33.5 로 올랐는데 전체 시뮬이 더 올라(공격 레벨 차 합 위력) z -1.88 → -2.08",
    # 2026-12-23 소속 아군 기준(pipeline/team.py: 같은 소속 A 티어 이상만 아군)을 합친 뒤 넘은 넷. 시뮬의 팀 상태 공급이 키워드 덱 평균에서
    # 그 소속 아군의 공급으로 바뀌었고, 공식은 여전히 조건부 이득을 절반으로 본다. 괄호는 공급만 키워드 덱 평균으로 되돌린 sim_dmg (시행 200).
    10602: "팀 가정 차이 — 소속에 출혈 공급이 없어 '구름 절개'의 '대상의 출혈 횟수가 4 미만이면 코인 추가'가 늘 켜짐 (sim_dmg 33.4, 키워드 덱 13.4)",
    10710: "팀 가정 차이 — 소속 아군이 없어 대상에 침잠이 안 쌓임 (sim_dmg 19.3, 키워드 덱 29.9)",
    10914: "팀 가정 차이 — 소속에 침잠·충전 공급이 없음 (sim_dmg 17.0, 키워드 덱 33.6)",
    10215: "모형 차이 — 대상의 출혈·부정적인 효과 수를 세는 최종 위력·피해량이 시뮬에선 거의 늘 최대 (sim_dmg 77.2, 키워드 덱 80.5: 값은 비슷하고 다른 인격들이 내려가 z 2 를 넘음)",
}
# 다른 스킬이 부르는 반격을 빼면 counter_dmg 가 바뀌는 인격 (tools/verify/v8_formula_sim.py).
# 12/18 에는 10212·10306·10508·10814·11012 다섯. 2026-12-21 score.counter_ok 가 같은 규칙으로 고쳐져 이제 없다.
KNOWN_COUNTER = set()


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
    """한자 꼬리표를 떼고 '… 스킬 사용' 까지 읽어도 counter_dmg 가 바뀌는 인격이 없다 (score.counter_ok 와 다시 읽기가 같은 규칙)."""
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


def test_10212_counter_excludes_conversion(data):
    """counter_dmg 는 기본 반격 '존명.' 의 피해(x 반격 발동률 0.5)를 넘지 않아야 한다. 변환 반격은 [천구성도] 10 이상일 때만."""
    cdmg, base = _counter(data, 10212, "존명.")
    assert cdmg <= 0.5 * base + 0.01, f"counter_dmg {cdmg} > 0.5 x 존명. {base}"


def test_10212_cover_extra_action(data):
    """원호 방어 추가 행동 (2026-12-21 사용자 결정 '턴당 0.25로 넣기'): 흑수 - 묘 필두 파우스트는 스킬 3(회전 비중 1/6)과
    반격 '존명.'(반격 발동률 0.5)으로 [원호 방어]를 얻고, 원호 전용 '초속호위'가 [천구성도] 10 이상이면 '운해현현'으로 바뀐다.
    발동률 = 0.5 x (1 - (1 - 1/6)(1 - 0.5)) = 0.292, 피해 = 운해현현 조건 충족 피해 x 발동률."""
    M, _, I, _ = data
    r = M[10212]
    assert abs(r["cover_rate"] - 0.5 * (1 - (5 / 6) * 0.5)) < 0.002, r["cover_rate"]
    un = max(s["metrics"]["dmg_total_cond"] for s in I[10212]["defense_skills"] if s["name_kr"].startswith("흑수 묘 오의 - 운해현현"))
    assert abs(r["cover_dmg"] - r["cover_rate"] * un) < 0.05, (r["cover_dmg"], un)


def test_cover_only_from_attack_or_counter(data):
    """회피·방어 수비 스킬로만 [원호 방어]를 얻는 인격(거미집 약지 아비, 쐐기 사무소 대표)은 원호 추가 행동을 세지 않는다 (그 턴 공격을 대신함).
    반격 '수호자'로 얻는 새벽 사무소 대표는 반격 몫 가정(0.5)으로 0.25."""
    M, _, _, _ = data
    assert M[10614]["cover_dmg"] == 0 and M[11116]["cover_dmg"] == 0
    assert abs(M[11216]["cover_rate"] - 0.25) < 0.002 and M[11216]["cover_dmg"] > 0


@pytest.mark.parametrize("iid", [10212, 10516, 10714, 11018])
def test_form_transform_matches_tagged_name(data, iid):
    """"'X'로 발동됨" 형태 전환은 추가 스킬 이름 끝 한자 꼬리표('[雲解顯現]')를 떼고도 맞춘다 (2026-12-21, 전에는 4명이 빠짐)."""
    M, _, _, _ = data
    assert M[iid]["form_rot_dmg"] is not None


def test_10508_golddan_is_s3_followup(data):
    """검계 우두머리 뫼르소: '골단' 은 S3 '육참' 의 '[합 패배] 피격 후 골단 스킬 사용' 으로만 나가는 반격이다."""
    _, _, I, _ = data
    i = I[10508]
    s3 = next(s for s in i["skills"] if s["name_kr"] == "육참")
    assert "[합 패배] 피격 후 골단 스킬 사용" in s3["desc_kr"]
    assert {s["name_kr"] for s in i["defense_skills"] if s["def_type_kr"] == "반격"} == {"살주", "골단"}


def test_10508_counter_is_overthrow(data):
    """counter_dmg 는 수비 칸 반격 '살주' 의 피해 x 0.5 여야 한다."""
    cdmg, base = _counter(data, 10508, "살주")
    assert cdmg == pytest.approx(0.5 * base, abs=0.01), f"counter_dmg {cdmg} != 0.5 x 살주 {base}"


@pytest.mark.parametrize("iid,base_name", [(10306, "배로 갚기"), (10814, "가만 안둬요"), (11012, "동부에서 몸 좀 풀어보죠")])
def test_resonance_counter_excluded(data, iid, base_name):
    """질투 완전 공명 등 조건으로만 쓰는 반격은 빼고, 기본 반격 피해 x 0.5 가 counter_dmg 여야 한다 (score.py 의 '조건부 변환 반격' 규칙)."""
    cdmg, base = _counter(data, iid, base_name)
    assert cdmg == pytest.approx(0.5 * base, abs=0.01), f"{iid} counter_dmg {cdmg} != 0.5 x {base_name} {base}"
