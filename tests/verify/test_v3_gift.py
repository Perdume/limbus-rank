"""V3 기프트 변형 관계 (2026-12-18).

- 피해량 +20%p 만 주는 가짜 기프트: 난수 흐름이 그대로라(합·키워드·받는 피해 똑같음) 직접 피해만 1.0 ~ 1.2 배가 되어야 한다
  (다른 피해량 보정이 더하기라 1.2 를 넘으면 그 인격의 피해 배율 합이 1 아래인 적중이 있다는 뜻).
- 단점 없는 실제 기프트(원문에 감소·비용·확률·받는 피해가 없는 것)를 하나 더하면 sim_total 이 줄지 않아야 한다.
  비교는 '가짜 +0 기프트 묶음' 대 '가짜 +0 + 그 기프트' (_v3_gift 설명: 장부 2 기프트가 있으면 시작 난수를 하나 더 쓴다).
"""
import json
import os

import pytest

import _v3_gift as GX
import _v3_meta as M
from _v3_meta import v3_env  # noqa: F401  모듈마다 sim 전역을 main 과 같게

IDS = (10101, 10412, 10705)
# 표본 기프트: 범용 환상통(가중치 1 스킬 피해량 +15%), 깨어진 대검(참격 합 위력 +2), 고목 함정(침잠 스킬 피해량), 시간 굴레(타격 공격 레벨)
GIFT_SAMPLE = (9022, 9196, 9122, 9150)


@pytest.fixture(scope="module")
def fake():
    with GX.fake_gifts():
        yield


@pytest.mark.parametrize("iid", IDS)
def test_plus20_gift_scales_damage_only(fake, iid):
    a = GX.run_gift(iid, [(GX.INERT, 0)], trials=60)
    b = GX.run_gift(iid, [(GX.INERT, 0), (GX.PLUS20, 0)], trials=60)
    for k in ("sim_clash", "sim_kw", "sim_taken", "sim_surv"):
        assert a[k] == b[k], (iid, k, a[k], b[k])
    r = b["sim_dmg"] / a["sim_dmg"]
    assert 1.0 < r <= 1.2 + 0.01, (iid, a["sim_dmg"], b["sim_dmg"], r)


def test_inert_gift_only_shifts_rng(fake):
    """가짜 +0 기프트만 넣은 묶음은 빈 묶음과 난수 흐름만 다르다: 씨앗 4개 평균은 노이즈 안 (집중 전투 난수 한 번)."""
    iid = 10101
    b, a = [], []
    for s in M.seeds_of(iid, 4):
        b.append(GX.run_gift(iid, [], seed=s, trials=60)["sim_total"])
        a.append(GX.run_gift(iid, [(GX.INERT, 0)], seed=s, trials=60)["sim_total"])
    st = M.stat(b, a)
    assert not M.violates(st, "lower", rel=0.04) and not M.violates(st, "higher", rel=0.04), M.fmt(iid, st)


def test_clean_gift_sample_not_lower(fake):
    names = {g: (nm, lv) for g, nm, lv in GX.clean_gifts()}
    bad = []
    for g in GIFT_SAMPLE:
        assert g in names, g
        for iid in IDS[:2]:
            b, a = [], []
            for s in M.seeds_of(iid, 2):
                b.append(GX.run_gift(iid, [(GX.INERT, 0)], seed=s, trials=60)["sim_total"])
                a.append(GX.run_gift(iid, [(GX.INERT, 0), (g, names[g][1])], seed=s, trials=60)["sim_total"])
            st = M.stat(b, a)
            if M.violates(st, "lower", kz=4.0, rel=0.04):
                bad.append((g, names[g][0], M.fmt(iid, st)))
    assert not bad, bad


# 단점 없는 기프트가 피해를 줄였지만 원인을 확인한 쌍 (2026-12-21, 씨앗 6개). 새로 생기는 쌍만 실패로 본다.
EXPLAINED = {
    (9276, 10412): "백자연적의 [신속] 2: 발견 V3-3 (빠를수록 팀원이 먼저 보스를 흐트러뜨리는 순서 모형)",
    (9204, 10705): "앙갚음 장부의 타격 합 위력 +2: 여우비 히스클리프는 합에서 져야 이득인 인격([합 패배] 침잠 3 -> S2 침잠 소모 피해량 +20%, "
                   "피격 시 타격 피해량 증가, 정신력 -15/-25 미만 최종 위력 +3/+2). 가짜 기프트 '합 위력 +2' 만 넣어도 직접 피해 -8.6% (합 0.44 -> 0.61)",
    # 2026-12-21 고친 뒤 다시 계산한 data (팀원 턴당 피해 TEAM_DMG 60.58 -> 64.18) 에서 새로 문턱을 넘은 쌍. 모두 [신속] 을 주는 기프트이고,
    # 팀원 속도를 (1, 1) 로 고정하면 씨앗 3개 평균이 -3.5% -> +8.6%, -8.7 -> +3.6, -4.7 -> -1.1, -2.9 -> +4.2, -3.0 -> +3.4 % 로 바뀐다: 발견 V3-3.
    (9276, 10101): "백자연적의 [신속] 2: 발견 V3-3 (속도 순서 모형)",
    (9276, 10705): "백자연적의 [신속] 2: 발견 V3-3 (속도 순서 모형)",
    (9276, 10211): "백자연적의 [신속] 2: 발견 V3-3 (속도 순서 모형)",
    (9062, 10211): "이력서의 [신속] (충전 7 이상 아군): 발견 V3-3 (속도 순서 모형)",
    (9414, 10211): "핏빛 갈기의 [신속] 2: 발견 V3-3 (속도 순서 모형)",
    # 2026-12-23: 새 씨앗 24개로 -3.4% (z -6.2). 고치기 전 코드(ea34088)에서도 -3.9% (z -6.9) 이고, 팀원 속도를 (1, 1) 로 고정하면 +5.5%.
    (9276, 10313): "백자연적의 [신속] 2: 발견 V3-3 (속도 순서 모형)",
}


@pytest.mark.slow
def test_clean_gifts_full(fake, outdir):
    """단점 없는 기프트 전부(약 155개, 마지막 단계) x 인격 8명: 씨앗 1개로 3% 넘게 준 쌍만 씨앗을 늘려 다시 (M.confirm)."""
    ids = (10101, 10412, 10705, 10211, 10109, 10106, 10313, 10815)
    sus, bad = [], []
    for iid in ids:
        base = GX.run_gift(iid, [(GX.INERT, 0)], trials=200)["sim_total"]
        for g, nm, lv in GX.clean_gifts():
            alt = GX.run_gift(iid, [(GX.INERT, 0), (g, lv)], trials=200)["sim_total"]
            if alt < base * 0.97:
                sus.append((iid, g, nm, lv))
    def totals(iid, bundle, seeds):
        return [GX.run_gift(iid, [(GX.INERT, 0), *bundle], seed=s, trials=200)["sim_total"] for s in seeds]
    for iid, g, nm, lv in sus:
        st = M.confirm(iid, lambda ss, i=iid, b=(g, lv): M.stat(totals(i, [], ss), totals(i, [b], ss)), "lower", rel=0.02)
        if st:
            bad.append((g, nm, iid, M.fmt(iid, st)))
    with open(os.path.join(outdir, "v3_gift_full.json"), "w", encoding="utf-8") as f:
        json.dump({"suspects": sus, "confirmed": bad, "explained": {f"{g}:{i}": v for (g, i), v in EXPLAINED.items()}}, f, ensure_ascii=False, indent=0)
    new = [b for b in bad if (b[0], b[2]) not in EXPLAINED]
    assert not new, new
