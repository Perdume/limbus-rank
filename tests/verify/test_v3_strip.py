"""V3 변형 관계: 설명문 줄 지우기 (2026-12-18).

- 순수한 이득 줄(피해량 +X%, 코인·최종·기본·스킬·합 위력 +N 만 있는 줄, _v3_lines)을 지우면 턴당 직접 피해(sim_dmg)·합 승률이 늘지 않아야 한다.
  늘면 시뮬이 그 줄을 거꾸로 적용했거나, 그 줄 때문에 다른 조건 판정이 갈린 것이다.
  sim_total(직접 + 키워드)은 단조가 아니다: 출혈은 적이 코인을 쓸 때마다 발동하고 합에서 진 쪽의 남은 적 코인이 또 공격하므로
  (2026-12-02 사용자 답), 출혈 인격은 합 위력을 잃으면 합을 더 져서 출혈 피해가 는다 (10109 약지 점묘파 스튜던트 이상: S1 '대상의 [출혈]이
  6 이상이면, 합 위력 +1' 을 지우면 합 -9.9%, 직접 -7.9%, 키워드 +16.3%, 합계 +3.1%, 씨앗 8개). 그래서 기준별로 따로 본다.
- 순수한 자기 손해 줄("[합 패배] 정신력 N 감소")을 지우면 합 승률·피해가 줄지 않아야 한다 (더하기 코인 인격. 빼기 코인 인격은 정신력이
  낮을수록 좋아 반대가 맞다: 쥐어들 자 싱클레어).
- 지운 사본은 metrics 행의 패시브 몫(psv_dmg·psv_power)을 '계산식 나머지'가 같도록 고쳐 돌린다 (_v3_lines.keep_residual_row).
  run_identity 는 계산식 패시브 최대치에서 시뮬이 스스로 판정하는 패시브 규칙을 빼고 나머지를 조건 없이 더하므로, 행을 그대로 두고
  패시브 줄을 지우면 그 줄이 '늘 켜진 상수'로 되살아난다. sim.coverage_one(sim_cover)이 바로 그렇게 재서 몫이 음수로 나온다 (발견 V3-2).
전체 명단은 tools/verify/v3_strip.py 훑기 + @slow 확인.
"""
import json
import os

import pytest

import _v3_lines as L
import _v3_meta as M
from _v3_meta import v3_env  # noqa: F401  모듈마다 sim 전역을 main 과 같게
import simenv

sim = simenv.sim

# (인격, 지울 줄): 표본. 같은 줄 글이 여러 스킬에 있으면 모두 지운다
POS_SAMPLE = (
    (10402, "대상에게 참격 취약 이 있으면 스킬 위력 +2"),   # 남부 세븐 협회 6과 료슈 S2
    (10211, "자신의 [화상] 10 당, 피해량 +10% (최대 20%)"),   # 홍염살 파우스트
    (10109, None),   # 약지 점묘파 스튜던트 이상: 후보 줄 첫 번째
)
NEG_SAMPLE = ((10104, "[합 패배] 정신력 20 감소"), (11009, "[합 패배] 정신력 10 감소"))


def _alt(iid, line):
    """(사본 만들기, 고친 행) 짝."""
    x = M.ident(iid)
    return (lambda y: L.strip_one(y, line)), {"row": L.keep_residual_row(x, L.strip_one(x, line), simenv.rows().get(iid, {}))}


def _line(iid, line):
    c = L.positive_lines().get(iid, [])
    return line if line in c else c[0]


@pytest.mark.parametrize("iid,line", POS_SAMPLE)
def test_strip_positive_line_not_higher(iid, line):
    line = _line(iid, line)
    x = M.ident(iid)
    mk, kw = _alt(iid, line)
    for key in ("sim_dmg", "sim_clash"):
        st = M.paired(iid, make=mk, key=key, k=3, trials=100, alt_kw=kw)
        assert not M.violates(st, "higher", rel=0.02, absf=0.02 if key == "sim_clash" else 0.1), (line, key, M.fmt(iid, st))
    assert x == M.ident(iid)


@pytest.mark.parametrize("iid,line", NEG_SAMPLE)
def test_strip_self_cost_not_lower(iid, line):
    assert not M.has_sub(M.ident(iid))
    mk, kw = _alt(iid, line)
    st = M.paired(iid, make=mk, key="sim_clash", k=3, trials=100, alt_kw=kw)
    assert not M.violates(st, "lower", rel=0.02, absf=0.02), (line, M.fmt(iid, st))


def test_passive_strip_residual_artifact():
    """검계 살수 이상(10103) 패시브 '호흡 횟수 5당 코인 위력 +1 (최대 3)': 행을 그대로 두고 지우면 계산식 몫 psv_power 2.5 가 합 위력 상수로
    되살아나 합 승률이 크게 오르고(씨앗 6개: 0.605 -> 0.924), 나머지를 맞추면 내려간다(0.605 -> 0.584). 두 방식의 차이가 큼을 확인."""
    iid, line = 10103, "호흡 횟수 5당 코인 위력 +1 (최대 3)"
    mk, kw = _alt(iid, line)
    stale = M.paired(iid, make=mk, key="sim_clash", k=2, trials=100)
    kept = M.paired(iid, make=mk, key="sim_clash", k=2, trials=100, alt_kw=kw)
    assert stale["diff"] - kept["diff"] > 0.15 and kept["diff"] < 0.03, (M.fmt(iid, stale), M.fmt(iid, kept))


@pytest.mark.xfail(strict=True, reason="발견 V3-2: sim.coverage_one 은 줄을 지운 사본을 원래 metrics 행으로 돌려, 시뮬이 판정하던 패시브 줄의 "
                                        "계산식 몫(psv_dmg 50)이 조건 없는 상수로 되살아난다 -> 홍원 군주 '고유 자원·전용 효과' 몫 d = -0.383")
def test_coverage_one_passive_share_not_negative():
    iid = 10613   # 홍원 군주 홍루
    texts, tcount = sim.cover_texts(simenv.ids())
    res = sim.coverage_one(M.ident(iid), simenv.rows()[iid], simenv.defs(), texts[iid], tcount)
    assert res["고유 자원·전용 효과"]["d"] > -0.05, res["고유 자원·전용 효과"]


@pytest.mark.slow
def test_strip_positive_full_roster(outdir):
    """전체 후보 줄(약 650개): 씨앗 1개로 직접 피해·합 승률이 2% 넘게 늘어난 줄만 씨앗을 늘려 짝 비교로 다시 (M.confirm). 확인된 것만 실패로."""
    sus, bad = [], []
    for iid, lines in sorted(L.positive_lines().items()):
        if not M.atk_skills(M.ident(iid)):
            continue
        for line in lines:
            mk, kw = _alt(iid, line)
            for key in ("sim_dmg", "sim_clash"):
                st = M.paired(iid, make=mk, key=key, k=1, trials=200, alt_kw=kw)
                if M.violates(st, "higher", rel=0.02, absf=0.02 if key == "sim_clash" else 0.1):
                    sus.append((iid, line, key))
    for iid, line, key in sus:
        mk, kw = _alt(iid, line)
        st = M.confirm(iid, lambda ss, i=iid, m=mk, k=key, a=kw: M.paired(i, make=m, key=k, seeds=ss, trials=200, alt_kw=a), "higher",
                       rel=0.02, absf=0.02 if key == "sim_clash" else 0.1)
        if st:
            bad.append((line, key, M.fmt(iid, st)))
    with open(os.path.join(outdir, "v3_strip_full.json"), "w", encoding="utf-8") as f:
        json.dump({"suspects": sus, "confirmed": bad}, f, ensure_ascii=False, indent=0)
    assert not bad, bad
