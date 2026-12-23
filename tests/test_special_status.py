"""2026-12-23 특수 키워드·약화 세기 (사용자 카드 "둘 다 시험 계산"): 계산식 키워드 기준이 [흑염]·[못]·[깊은 눈물] 같은 특수 상태를 기본 키워드로 세고,
데이터에 양이 비어 있는 부여(자리표시 -1, 설명문에만 있는 부여)는 시뮬에서 잰 평균 양으로 센다. 지원 기준의 적 약화 종류는 부여하는 문장만,
대괄호가 있든 없든 센다. 기대값은 설명문에서 손으로 셌다."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import score  # noqa: E402

IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}
A = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["assumptions"]


def status(iid, slot):
    s = next(s for s in IDS[iid]["skills"] if s["slot"] == slot)
    m = score.skill_metrics({**s, "buffs": score.keyword_buffs(s)}, A, None)
    return {score.MAIN_STATUS[k]: round(v, 2) for k, v in m["status"].items() if v}


@pytest.mark.parametrize("iid,slot,want", [
    (10204, "S2", {"출혈": 5}),             # 쥐어짐: [못] 2 + 3
    (10208, "S3", {"출혈": 10}),            # 흩날리는 홍매화: [홍매화] 5 + 5
    (11114, "S1", {"침잠": 3, "진동": 1}),  # [셰우트의 균열] 2, [침잠] 횟수 1, [진동] 횟수 1
    (10913, "S2", {"침잠": 5, "충전": 3}),  # [침잠] 3, 횟수 2, 자신의 [깊은 눈물] 3 (특수 충전)
])
def test_special_statuses_count_as_their_base_keyword(iid, slot, want):
    assert status(iid, slot) == want


def test_amounts_missing_from_the_data_use_measured_averages():
    """마탄 오티스: S1 [흑염] 1 + 대상의 [흑염]만큼 [화상] 1.5, S2 [마탄]만큼 [흑염] 2.6 (설명문에만 있음) + [화상] 1.1, S3 [흑염] 2.1."""
    assert [status(11107, s)["화상"] for s in ("S1", "S2", "S3")] == [2.5, 3.7, 2.1]


def test_butterflies_count_as_sinking():
    """엄숙한 애도 이상: 소모한 탄환만큼 [나비] (S1 1+1, S2 5+1, S3 1+6+남은 것 평균 9.3)와 합 승리 [침잠] 횟수 2·1·3."""
    assert [status(10110, s)["침잠"] for s in ("S1", "S2", "S3")] == [4, 7, 19.3]


def test_new_skills_with_unknown_amounts_are_reported():
    """새 인격의 자리표시 -1 은 0 으로 세므로 재계산 때 알린다. 이미 잰 스킬과 키워드가 아닌 상태는 알리지 않는다."""
    def grant(kw, pot=-1, cnt=0, side="enemy"):
        return {"when": "coin1", "keyword": kw, "potency": pot, "count": cnt, "side": side, "script": ""}
    new = {"id": 1, "buffs": [grant("Burst"), grant("DarkFlame"), grant("Charge", 0, -1, "self"), grant("Burst", 2), grant("DefenseDown"), grant("Burst", side="self")]}
    assert [b["keyword"] for b in score.unknown_amounts(new)] == ["Burst", "DarkFlame", "Charge"]
    assert not score.unknown_amounts(next(s for s in IDS[11107]["skills"] if s["slot"] == "S1"))


def test_measured_amounts_need_the_line_at_that_sync_stage():
    """도상구축의 동기화 1단계처럼 그 코인에 글이 아직 없으면 잰 양도 없다 (순록팀 홍루 S1 1코인 [충전]은 2단계부터)."""
    s = next(s for s in IDS[10612]["skills"] if s["id"] == 1061201)
    assert any(b["keyword"] == "Charge" and b["count"] == 2.3 for b in score.keyword_buffs(s))
    early = {**s, "buffs": [], "coins": [{**c, "desc_kr": []} for c in s["coins"]]}
    assert score.keyword_buffs(early) == []


def test_ordinary_grants_are_unchanged():
    s = next(s for s in IDS[10212]["skills"] if s["slot"] == "S1")
    assert score.keyword_buffs(s) == s["buffs"]


# ── 지원 기준: 적에게 거는 약화 종류 ──
@pytest.mark.parametrize("line,want", [
    ("[적중시] 취약 5 부여", {"취약"}),                                                  # 대괄호 없이 적힌 2023~24 인격
    ("[적중시] 다음 턴에 [속박] 3, [공격 위력 감소] 2 부여 (턴 당 1회)", {"속박", "공격 위력 감소"}),
    ("- 자신 포함 흑운회 소속이 6명 이상이면, 대신 [취약] 2 부여", {"취약"}),
    ("[앞면 적중시] [참격 취약] 1 부여 (턴 당 1회)", {"참격 취약"}),
    ("[적중시] 다음 턴에 [분노 취약] 1 부여", {"죄악 취약"}),
    ("[적중시] 다음 턴에 [나태 내성 약화] 1 부여", {"내성 약화"}),
    ("- 적중한 모든 대상에게 다음 턴에 [위력 감소] 1 부여 (턴당 1회)", {"위력 감소"}),
    ("- 자신이 생존해있을 때, [진동 폭발]을 당하는 적이 방어 레벨 감소 2를 얻음", {"방어 레벨 감소"}),
    ("다음 턴에 [공격 레벨 감소 ] 1, [방어 레벨 감소] 1 부여 (턴 당 1회)", {"공격 레벨 감소", "방어 레벨 감소"}),
])
def test_debuffs_applied_to_enemies(line, want):
    assert score.debuff_kinds([line]) == want


@pytest.mark.parametrize("line", [
    "[적중시] 대상에게 [속박]이 있으면, [진동 폭발]. 대상의 [진동] 횟수 1 감소",          # 조건
    "편성 순서가 가장 빠른 아군 1명이 [속박]이 부여된 적을 공격할 때, 피해량 +10%",
    "[사용시] 다음 턴에 [속박] 1 얻음",                                                     # 자신이 얻음
    "- 이전 턴 시작 시와의 정신력 차이 5 당 [피해량 증가] 1, [취약] 1 얻음 (최대 5)",
    "이 스킬은 [마비]의 영향을 받지 않음",
])
def test_mentions_are_not_debuffs(line):
    assert score.debuff_kinds([line]) == set()
