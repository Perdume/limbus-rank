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


@pytest.mark.slow
def test_clean_gifts_full(fake, outdir):
    """단점 없는 기프트 전부(약 155개, 마지막 단계) x 인격 8명: 씨앗 1개로 3% 넘게 준 쌍만 씨앗 6개로 다시."""
    ids = (10101, 10412, 10705, 10211, 10109, 10106, 10313, 10815)
    sus, bad = [], []
    for iid in ids:
        base = GX.run_gift(iid, [(GX.INERT, 0)], trials=200)["sim_total"]
        for g, nm, lv in GX.clean_gifts():
            alt = GX.run_gift(iid, [(GX.INERT, 0), (g, lv)], trials=200)["sim_total"]
            if alt < base * 0.97:
                sus.append((iid, g, nm, lv))
    for iid, g, nm, lv in sus:
        b, a = [], []
        for s in M.seeds_of(iid, 6):
            b.append(GX.run_gift(iid, [(GX.INERT, 0)], seed=s, trials=200)["sim_total"])
            a.append(GX.run_gift(iid, [(GX.INERT, 0), (g, lv)], seed=s, trials=200)["sim_total"])
        st = M.stat(b, a)
        if M.violates(st, "lower", kz=3.0, rel=0.02):
            bad.append((g, nm, M.fmt(iid, st)))
    with open(os.path.join(outdir, "v3_gift_full.json"), "w", encoding="utf-8") as f:
        json.dump({"suspects": sus, "confirmed": bad}, f, ensure_ascii=False, indent=0)
    assert not bad, bad
