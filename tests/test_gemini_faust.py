"""Gemini v6 수정본 대조로 찾은 파우스트 인격 오독과 엔진 공통 원인 고침 (2026-12-11).

공통: 패시브 '…증가' 줄 이어 붙임, 괄호 없는 상태 이름, 한 줄 '얻고 … 부여', '또는' 선택, 패시브 쉼표 없는 조건, 패시브 '적이 … 얻음'.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import sim  # noqa: E402

DEFS = sim.load_defs()
IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}


def pev_of(iid):
    return sim.compile_identity(sim.text_ident(IDS[iid]), DEFS)[1]


def test_join_broken_keeps_lines_ending_with_jeungga():
    # '증가'의 '가'는 조사가 아니다: 다음 줄(아군 줄)과 붙이면 통째로 SKIP 되었다
    assert sim.join_broken(["공격 종료 시 충전 횟수 1 증가", "공격 종료 시 무작위 아군의 충전 횟수 1 증가"]) == \
        ["공격 종료 시 충전 횟수 1 증가", "공격 종료 시 무작위 아군의 충전 횟수 1 증가"]
    # 문장 중간에서 끊긴 줄은 그대로 잇는다
    assert sim.join_broken(["전투 중 누적으로 자신의 [보존] 횟수를", "10 소모할 때마다 [보존] 위력 1 얻음"]) == \
        ["전투 중 누적으로 자신의 [보존] 횟수를 10 소모할 때마다 [보존] 위력 1 얻음"]


def test_bare_status_names_get_brackets():
    defs = {"신속": "", "속박": "", "타격 위력 증가": "", "보호": ""}
    assert sim.bare_st("다음 턴에 신속 2를 얻음", defs) == "다음 턴에 [신속] 2를 얻음"
    assert sim.bare_st("속박 2,  타격 위력 증가 1을 얻음", defs) == "[속박] 2,  [타격 위력 증가] 1을 얻음"
    # 합성어("보호막"), 이미 괄호 안, 수치가 뒤따르지 않는 이름은 그대로
    assert sim.bare_st("보호막 10 얻음", defs) == "보호막 10 얻음"
    assert sim.bare_st("[신속] 2 얻음", defs) == "[신속] 2 얻음"
    assert sim.bare_st("신속이 있으면", defs) == "신속이 있으면"


def test_choice_norm_puts_verb_on_both_sides():
    assert sim.choice_norm("- [화상] 1 또는 [진동] 1 부여") == "- [화상] 1 부여 또는 [진동] 1 부여"
    assert sim.choice_norm("[침잠] 1 부여 또는 [호흡] 1 얻음") == "[침잠] 1 부여 또는 [호흡] 1 얻음"
    assert sim.choice_norm("[출혈] 또는 [마비]가 있으면") == "[출혈] 또는 [마비]가 있으면"


def test_choice_line_gives_each_half():
    evs = [{"op": "give", "res": "Combustion", "line": "- [화상] 1 또는 [진동] 1 부여"},
           {"op": "give", "res": "Vibration", "line": "- [화상] 1 또는 [진동] 1 부여"},
           {"op": "gain", "res": "Breath", "line": "- 이 스킬 적중 시마다 [침잠] 1 부여 또는 [호흡] 1 얻음"},
           {"op": "give", "res": "Laceration", "line": "대상에게 [출혈] 또는 [마비]가 있으면 [출혈] 2 부여"}]
    sim.mark_prob(evs)
    assert [e.get("prob") for e in evs] == [0.5, 0.5, 0.5, None]


def test_w_corp_faust_passive_charge_at_attack_end():
    # 10202 '자가충전': "공격 종료 시 충전 횟수 1 증가" (다음 줄 아군 몫과 붙어 통째로 빠졌다)
    ev = [e for e in pev_of(10202) if e["res"] == "Charge"]
    assert len(ev) == 1 and ev[0]["ph"] == "공격 종료" and ev[0]["n"] == 1 and ev[0]["cnt"] and ev[0]["who"] == "me"


def test_lobotomy_faust_haste_needs_breath_count():
    # 10203 '각오': "다음 턴 시작 시 호흡 횟수가 4 이상이면 신속 2를 얻음" (괄호 없는 신속, 쉼표 없는 조건)
    ev = [e for e in pev_of(10203) if e["res"] == "신속"]
    assert len(ev) == 1 and ev[0]["n"] == 2 and ev[0]["spec"] and not ev[0].get("half")


def test_regret_faust_passive_lines():
    pev = pev_of(10207)
    dd = [e for e in pev if e["res"] == "방어 레벨 감소"]
    # "[진동 폭발]을 당하는 적이 방어 레벨 감소 2를 얻음": 적이 얻고, 진동 폭발 때
    assert len(dd) == 1 and dd[0]["who"] == "tg" and dd[0]["ph"] == "진동 폭발" and dd[0]["n"] == 2
    # "정신 오염: 턴 종료 시 정신력이 -25 미만일 때 다음 턴에 속박 2, 타격 위력 증가 1을 얻음"
    for res, n in (("속박", 2), ("타격 위력 증가", 1)):
        ev = [e for e in pev if e["res"] == res]
        assert len(ev) == 1 and ev[0]["n"] == n and ev[0]["who"] == "me" and ev[0]["ph"] == "턴 종료" and ev[0]["spec"]


def test_index_faust_gain_and_give_on_one_line():
    # 10214: "[호흡] 1 얻고 [침잠] 1 부여 (턴당 1회)" 부여를 버렸다
    pev = pev_of(10214)
    assert any(e["op"] == "give" and e["who"] == "tg" and e["res"] == "Sinking" and e["n"] == 1 for e in pev)
    assert any(e["op"] == "gain" and e["who"] == "me" and e["res"] == "Breath" and e["n"] == 1 for e in pev)


def test_scripts_keep_their_lines():
    # 10208 '대신 방어 레벨 감소 1' 은 스크립트 몫 (두 번 주지 않음), 10204 N사 광신도 줄은 보스전에 없음
    assert not [e for e in pev_of(10208) if e["res"] == "방어 레벨 감소"]
    assert not [e for e in pev_of(10204) if e["res"] == "광신"]


def test_trigger_phrase_is_not_an_unread_condition():
    # 발동 때를 말하는 구절은 조건이 아니라 절반으로 치지 않는다
    assert not sim.pre_cond(sim.ev_trig_strip("흐트러짐 상태가 되면, "))
    assert not sim.pre_cond(sim.ev_trig_strip("스킬 종료 시 해당 스킬로 체력 또는 보호막 피해를 입혔으면, 자신의 "))
    assert sim.pre_cond(sim.ev_trig_strip("다음 턴 시작 시 [호흡] 횟수가 4 이상이면 "))
    ev = [e for e in pev_of(10215) if e["res"] == "생체 재료" and e["ph"] == "공격 종료"]
    assert ev and not any(e.get("half") for e in ev)
