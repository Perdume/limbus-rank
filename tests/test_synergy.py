import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import synergy as S  # noqa: E402

SK = [{"sin_kr": "분노", "deck_count": 3}, {"sin_kr": "색욕", "deck_count": 2}, {"sin_kr": "분노", "deck_count": 1}]


def test_offer_prob():
    p = S.offer_prob(SK)
    assert p["분노"] == pytest.approx(14 / 15)
    assert p["색욕"] == pytest.approx(0.6)


def test_offer_prob_empty_and_no_sin():
    assert S.offer_prob([]) == {}
    assert S.offer_prob([{"sin_kr": None, "deck_count": 3}]) == {}


def test_resonance_prob():
    assert S.resonance_prob([1, 1, 0.5], 3) == pytest.approx(0.5)
    assert S.resonance_prob([], 1) == 0
    assert S.resonance_prob([0.5, 0.5], 0) == 1


def test_owned_rate():
    assert S.owned_rate(2.0, 3) == pytest.approx(7 / 8)
    assert S.owned_rate(0, 1) == 0
    assert S.owned_rate(5, 3) == 1.0
    assert S.owned_rate(0.1, 3) == 0


def test_passive_value():
    assert S.passive_value(0, 0) == pytest.approx(0.05)
    assert S.passive_value(25, 0) == pytest.approx(0.2)


def test_passive_rate():
    q = [{"분노": 1.0}, {"분노": 1.0}, {"분노": 0.5}]
    assert S.passive_rate({"kind": "resonance", "req": [{"sin_kr": "분노", "num": 3}]}, q) == pytest.approx(0.5)
    assert S.passive_rate({"kind": "owned", "req": [{"sin_kr": "분노", "num": 3}]}, q) == pytest.approx(7 / 8)
    both = {"kind": "owned", "req": [{"sin_kr": "분노", "num": 3}, {"sin_kr": "색욕", "num": 1}]}
    assert S.passive_rate(both, q) == 0
    assert S.passive_rate(None, q) == 1.0
    assert S.passive_rate({"kind": "owned", "req": []}, q) == 1.0


def test_keyword_value():
    assert S.keyword_value({"출혈": 0.4}, {"출혈": 1.5}, 3.0, {"출혈"}) == pytest.approx(-0.2)
    assert S.keyword_value({"출혈": 0.4}, {"출혈": 6.0}, 3.0, set()) == pytest.approx(0.4)
    assert S.keyword_value({}, {"출혈": 6.0}, 3.0, set()) == 0


def test_improve_takes_only_gains_and_respects_rules():
    # 목표값 = 팀 id 합. 자리 0은 1자리 후보, 자리 1은 짝(2자리) 후보.
    slots = {1: 1, 2: 1, 5: 1, 9: 2, 7: 2, 8: 1}
    sinners = {1: {"a"}, 2: {"b"}, 5: {"b"}, 9: {"c", "d"}, 7: {"e", "f"}, 8: {"a"}}
    team = [1, 2, 7]
    pools = [[1, 5, 9, 8], [2], [7, 9]]
    out = S.improve(team, pools, lambda t: sum(t), slots, sinners)
    # 5는 수감자 b가 자리 1과 겹쳐서 못 들어감, 9는 자리 수가 달라 자리 0에 못 들어감, 8은 수감자 a로 자리 0을 바꾸는 것이라 가능
    assert out == [8, 2, 9]
    assert team == [1, 2, 7]          # 입력은 바꾸지 않는다


def test_improve_no_change_when_tied():
    slots = {1: 1, 2: 1}
    sinners = {1: {"a"}, 2: {"b"}}
    assert S.improve([1], [[1, 2]], lambda t: 0.0, slots, sinners) == [1]


def _ctx(sets, links):
    rows = {i: {"psv_dmg": 0, "psv_power": 0} for i in range(1, 8)}
    slots = {i: 1 for i in rows}
    return S.Context(rows, slots, {i: [] for i in rows}, {i: "" for i in rows}, {i: f"t{i}" for i in rows}, {}, links,
                     {i: [] for i in rows}, {i: [] for i in rows}, {}, {}, 0.7, sets=sets)


def test_gather_scales_set_points_with_members():
    mem = frozenset(range(1, 8))
    links = [(1, j, None, 2, "묶음") for j in range(2, 8)]
    c = _ctx({"묶음": (mem, 5)}, links)
    assert c.gather("묶음", [1, 2]) == pytest.approx(0.25)
    assert c.gather("묶음", [1, 2, 3, 4, 5]) == 1.0
    two = sum(x[0] for x in c.pair_points([1, 2]).values())
    five = sum(x[0] for x in c.pair_points([1, 2, 3, 4, 5]).values())
    assert two == pytest.approx(0.5)            # 세기 2 x 0.25
    assert five == pytest.approx(8.0)           # 세기 2 x 4명 x 1
    assert sum(x[0] for x in c.pair_points([1, 2], gather=False).values()) == pytest.approx(2.0)


def test_gather_counts_bench_toward_full_set_size():
    """거미집처럼 10명짜리 묶음은 10명이 다 모여야 100%, 모인 인원은 대기까지 센다."""
    rows = {i: {"psv_dmg": 0, "psv_power": 0} for i in range(1, 13)}
    slots = {i: 1 for i in rows}
    mem = frozenset(range(1, 11))
    c = S.Context(rows, slots, {i: [] for i in rows}, {i: "" for i in rows}, {i: f"t{i}" for i in rows}, {}, [],
                  {i: [] for i in rows}, {i: [] for i in rows}, {}, {}, 0.7, sets={"거미집": (mem, 10)})
    team, bench = list(range(1, 8)), [8, 9, 10, 11, 12]
    assert c.gather("거미집", team[:4]) == pytest.approx(3 / 9)
    assert c.gather("거미집", team) == pytest.approx(6 / 9)
    assert c.gather("거미집", team, bench) == 1.0
    assert c.gathered("거미집", team, bench) == 10


def test_gather_two_member_set_is_full_when_both_present():
    c = _ctx({"짝": (frozenset({1, 2}), 2)}, [(1, 2, None, 3, "짝")])
    assert c.gather("짝", [1, 2]) == 1.0


# ── 12명 편성: 대기 ──
def test_line_value_table():
    v, r, f = S.line_value("최대 체력이 가장 낮은 아군 1명 가하는 피해량 +20%, 받는 피해량 +20%")
    assert (v, r, f) == (pytest.approx(0.2), 0, 0)                         # 받는 피해량 증가는 세지 않는다
    assert S.line_value("체력 비율이 가장 낮은 아군 1명에게 [공격 레벨 증가] 3 부여")[0] == pytest.approx(3 / 28)
    assert S.line_value("속도가 가장 낮은 아군 1명 마지막 스킬의 최종 위력 +1")[0] == pytest.approx(0.05)
    assert S.line_value("(보호막으로 받은 피해도 포함됨)") == (0.0, 0.0, 0.0)
    assert S.line_value("- 침식 등 회복할 수 없는 대상에게는 적용되지 않음") == (0.0, 0.0, 0.0)
    assert S.line_value("[출혈] 위력이 가장 높은 아군 1명의 [출혈] 위력을 최대 6 감소시키고")[0] == pytest.approx(0.01)


def test_line_value_event_resource_and_free_skill():
    v, r, f = S.line_value("대기 해제 또는 복귀로 등장한 턴에 [발각[發角]] 3 얻음", event=True)
    assert (v, r, f) == (0.0, 0.05, 0.0)
    v, r, f = S.line_value("등장한 턴의 전투 시작시, '내 헤어쿠포오오오온!!!!'을 무작위 대상에게 사용함", event=True)
    assert f == 0.12


def test_line_cond_and_receivers():
    assert S.line_cond("속도가 가장 높은 아군 1명 참격 스킬의 피해량 +10%") == 1.0
    assert S.line_cond("- 해당 인격이 약지 소속 인격이면, [공격 레벨 증가] 1 얻음") == 0.5
    assert S.line_cond("전투 시작시 반격을 장착한 아군에게 [보호] 1 부여 (전투당 최대 2번 발동 가능)") == pytest.approx(2 / 8)
    assert S.line_receivers("정신력이 가장 낮은 아군 2명이 정신력 5 회복", []) == ("n", 2)
    assert S.line_receivers("모든 중지 소속 아군 인격이 [공격 위력 증가] 1 얻음", ["중지"]) == ("assoc", "중지")
    assert S.line_receivers("아군의 스킬 적중 시 대상의 [침잠]을 2 소모", []) == ("n", 7)
    assert S.line_receivers("속도가 가장 빠른 아군이 공격 시", []) == ("n", 1)


def test_event_kind():
    assert S.event_kind("대기 해제 또는 복귀로 등장한 턴에 [혈염] 3 얻음") == "self_entry"
    assert S.event_kind("자신을 제외한 아군 인격이 대기해제 또는 복귀했으면, 정신력을 10 회복") == "ally_entry"
    assert S.event_kind("전투에서 퇴각할 때, 아군에게 공격 레벨 증가 1 부여") == "retreat"
    assert S.event_kind("전투 중 자신이 사망했으면, 이후 대기 해제되는 인격 1명에게 [호흡] 2 부여") == "die"
    assert S.event_kind("스테이지 시작 시, 대기 인원을 포함하여 편성된 흑수 인격 1명 당 1 얻음") == "count"
    assert S.event_kind("대기 해제 또는 복귀할 인격이 없으면, 슬롯 수 +1") == "last"
    assert S.event_kind("속도가 가장 빠른 아군 1명 피해량 +10%") is None


def _sb(sd, slots=None, sup=None, ev=None, cfg=None, assoc=None):
    c = _ctx({}, [])
    c.assoc_of = assoc if assoc is not None else {}
    for i in sd:
        c.assoc_of.setdefault(i, [])
        c.title_of.setdefault(i, f"t{i}")
        c.text_of.setdefault(i, "")
    sl = {i: 1 for i in sd}
    sl.update(slots or {})
    c.slots.update(sl)
    return S.Standby(c, sup or {}, ev or {}, sd, sd, sl, cfg)


def test_standby_order_is_by_standby_score():
    team = list(range(1, 8))
    sd = {i: 0.0 for i in team} | {8: 0.0, 9: 1.0, 10: 0.5}
    sb = _sb(sd, sup={8: [(None, ["아군 1명 가하는 피해량 +20%"])]})
    assert sb.order([8, 9, 10], team) == [9, 10, 8]                       # 대기 점수 = 0.5 + 7 x 서포트 ...
    out = sb.value(team, [8, 10, 9], 0.0, detail=True)
    assert out["bench"] == [9, 10, 8]
    k = sb.ctx.K
    sup = k / 7 * math.log(1.2)
    assert out["rows"][2]["sup"] == pytest.approx(sup, abs=1e-4)
    assert out["total"] == pytest.approx(0.25 * 1.0 / 7 + 0.125 * 0.5 / 7 + sup, abs=1e-3)


def test_standby_pair_takes_two_positions_and_cap():
    team = list(range(1, 8))
    sd = {i: 0.0 for i in team} | {11: 5.0, 9: 1.0}
    sb = _sb(sd, slots={11: 2}, cfg={"cap": 0.2})
    out = sb.value(team, [9, 11], 0.0, detail=True)
    assert out["bench"] == [11, 9]
    assert [r["pos"] for r in out["rows"]] == [1, 3]
    assert out["rows"][0]["repl"] == pytest.approx((0.25 + 0.125) * 5.0 / 7, abs=1e-4)
    assert out["total"] == 0.2 and out["clipped"]


def test_assoc_support_counts_deployed_members():
    team = list(range(1, 8))
    sd = {i: 0.0 for i in team} | {8: 0.0}
    assoc = {i: [] for i in team} | {8: ["중지"]}
    sb = _sb(sd, sup={8: [(None, ["모든 중지 소속 아군 인격이 피해량 +10%"])]}, assoc=assoc)
    assert sb.support(8, team, [])[0] == 0                                # 출전에 중지 소속이 없으면 0
    assoc.update({1: ["중지"], 2: ["중지"]})
    assert sb.support(8, team, [])[0] == pytest.approx(sb.ctx.K / 7 * 2 * math.log(1.1))


def test_standby_fit_prefers_linked_entrant():
    # 출전 1~7 이 묶음으로 서로 이어져 있고, 대기 후보 8 은 이어짐, 9 는 안 이어짐 (점수는 9 가 더 높음)
    team = list(range(1, 8))
    links = [(a, b, None, 2, "묶음") for a in range(1, 9) for b in range(1, 9) if a != b]
    c = _ctx({}, links)
    for i in (8, 9):
        c.title_of[i], c.text_of[i], c.assoc_of[i], c.slots[i] = f"t{i}", "", [], 1
    sd = {i: 0.0 for i in team} | {8: 0.0, 9: 0.3}
    sb = S.Standby(c, {}, {}, sd, sd, c.slots)
    assert sb.fit(8, team) == pytest.approx(0.0, abs=1e-9)          # 평균 출전 인원만큼 이어짐
    assert sb.fit(9, team) < -0.1                                    # 하나도 안 이어지면 쓰러진 인원의 연결만큼 감점
    assert sb.order([9, 8], team) == [8, 9]


def test_improve_pairs_adds_two_weak_but_linked():
    """혼자 넣으면 점수가 내려가지만 둘이 함께면 오르는 두 인격: 한 자리씩 바꾸기로는 못 찾고, 두 자리 함께 바꾸기로 찾는다."""
    rows = {i: {"psv_dmg": 0, "psv_power": 0} for i in range(1, 10)}
    slots = {i: 1 for i in rows}
    links = [(8, 9, None, 3, "짝"), (9, 8, None, 3, "짝")]
    c = S.Context(rows, slots, {i: [] for i in rows}, {i: "" for i in rows}, {i: f"t{i}" for i in rows}, {}, links,
                  {i: [] for i in rows}, {i: [] for i in rows}, {}, {}, 0.7)
    base = {i: 1.0 for i in range(1, 8)} | {8: 0.7, 9: 0.7}
    sinners = {i: {i} for i in rows}
    obj = lambda t: sum(base[i] for i in t) / 7 + c.SW * c.raw_points(t)
    team, pools = list(range(1, 8)), [list(rows)] * 7
    assert S.improve(team, pools, obj, slots, sinners) == team
    out = S.improve_pairs(team, pools, obj, slots, sinners, c, base)
    assert {8, 9} <= set(out) and len(set(out)) == 7
    assert obj(out) > obj(team)


def test_title_mention_ignores_spaces_and_keyword_class_mention():
    """설명문 "오트쿠튀르::르루주 붉은 신"은 이름 "오트쿠튀르:: 르루주 붉은 신"을 지목한다. "[충전 인격]"은 충전 키워드 인격을 지목한다."""
    rows = {1: {"keywords": "출혈/충전"}, 2: {"keywords": "충전/출혈"}, 3: {"keywords": "충전/진동"}, 4: {"keywords": "화상"}}
    for r in rows.values():
        r.update(psv_dmg=0, psv_power=0)
    slots = {i: 1 for i in rows}
    text = {1: "턴 시작시 전장에 아군 오트쿠튀르::르루주 붉은 신 싱클레어 인격이 있으면", 2: "", 3: "대상이 [충전 인격]이면, [공격 위력 증가] 2 부여", 4: ""}
    titles = {1: "오트쿠튀르:: 르루주 바느질의 왕", 2: "오트쿠튀르:: 르루주 붉은 신", 3: "오트쿠튀르:: 수선실", 4: "무관한 인격 이름"}
    c = S.Context(rows, slots, {i: [] for i in rows}, text, titles, {}, [], {i: [] for i in rows}, {i: [] for i in rows}, {}, {}, 0.7)
    pp = c.pair_points([1, 2, 3, 4])
    assert pp[(1, 2)][1] == "text_id"
    assert (3, 1) in pp and (3, 2) in pp and (3, 4) not in pp
    assert "충전 인격" in c.mentions[3]


# ── 덱 E.G.O 편성 (사용자 지시 2026-12-02 "이제 조합에 에고도 반영해봐") ──
def _ego(i, sinner, grade, score, cost, kws=(), names=(), psv=""):
    return {"id": i, "sinner": sinner, "grade": grade, "score": score, "score_m": score, "cost": cost,
            "kws": set(kws), "names": list(names) or [f"E{i}"], "psv": psv}


def _part(sinner, sins, title="", text="", wild=False):
    tot = sum(sins.values())
    return [{"sinner": sinner, "share": {k: v / tot for k, v in sins.items()}, "wild": wild, "title": title or f"{sinner} 인격", "text": text}]


def _plan(egos, parts, kws, cfg=None):
    return S.EgoPlan(egos, parts, kws, {i: 1 for i in parts}, cfg)


def test_ego_plan_prefers_keyword_ego_in_keyword_deck():
    egos = [_ego(1, "A", "ZAYIN", 0.5, {"분노": 2}), _ego(2, "A", "ZAYIN", 0.2, {"분노": 2}, kws=["출혈"])]
    parts = {10 + n: _part(s, {"분노": 1}) for n, s in enumerate("ABCDEFG")}
    bleed = _plan(egos, parts, {i: {"출혈"} for i in parts})
    plain = _plan(egos, parts, {i: set() for i in parts})
    team = sorted(parts)
    pick = lambda p: p.value(team, detail=True)["loadout"][0][2][0][1]
    assert pick(bleed) == 2
    assert pick(plain) == 1
    assert bleed.value(team) > plain.value(team)
    assert bleed.value(team, detail=True)["keys"] == {"출혈": 1.0}


def test_ego_afford_follows_team_sin_supply():
    egos = [_ego(1, "A", "ZAYIN", 0.0, {"우울": 3})]
    gloom = {10 + n: _part(s, {"우울": 1}) for n, s in enumerate("ABCDEFG")}
    wrath = {10 + n: _part(s, {"분노": 1}) for n, s in enumerate("ABCDEFG")}
    af = lambda parts: _plan(egos, parts, {i: set() for i in parts}).value(sorted(parts), detail=True)["loadout"][0][2][0][3]
    assert af(gloom) == 1.0
    assert af(wrath) == 0.0
    # E.G.O 자원을 얻는 인격(wild)은 모자란 속성을 조금 채운다
    wrath[10] = _part("A", {"분노": 1}, wild=True)
    assert 0 < af(wrath) < 1


def test_ego_link_same_sinner_name_mention_and_title_in_ego_passive():
    egos = [_ego(1, "A", "HE", 0.0, {"분노": 1}, names=["흉탄"]), _ego(2, "B", "HE", 0.0, {"분노": 1}, names=["흉탄"]),
            _ego(3, "A", "HE", 0.0, {"분노": 1}, names=["구멍"]),
            _ego(4, "C", "HE", 0.0, {"분노": 1}, psv="[로보토미 E.G.O::마탄 C 전용 상시 효과]"),
            _ego(5, "D", "HE", 0.0, {"분노": 1}, psv="자신이 [호흡 인격]이면, 피해량 +10%")]
    parts = {10: _part("A", {"분노": 1}, title="N사 E.G.O:: 흉탄", text="자신의 E.G.O 흉탄을 사용하여 [흉탄]을 얻음. 몸에 10개 이상의 [구멍]"),
             11: _part("B", {"분노": 1}, text="[흉탄]을 얻음"),
             12: _part("C", {"분노": 1}, title="로보토미 E.G.O:: 마탄"),
             13: _part("D", {"분노": 1})}
    p = _plan(egos, parts, {10: set(), 11: set(), 12: set(), 13: {"호흡"}})
    assert p.link_of[10] == {1: 1.0}          # 같은 수감자 E.G.O 이름만, 괄호 속 상태 이름은 아님
    assert p.link_of.get(11, {}) == {}
    assert p.link_of[12] == {4: 1.0}          # E.G.O 패시브가 인격 이름을 지목
    assert p.link_of[13] == {5: 0.5}          # E.G.O 패시브의 [호흡 인격] = 그 키워드 인격


def test_ego_link_ignores_bracket_suffix_of_ego_skill_name():
    egos = [_ego(1, "A", "WAW", 0.0, {"탐식": 1}, names=["오혈읍루 [汚血泣淚]", "오혈읍루 - 시[始]", "오혈읍루 - 종[終]"])]
    parts = {10: _part("A", {"탐식": 1}, title="홍원 군주", text="E.G.O 스킬 ‘오혈읍루 - 종’ 발동 시, 사망 효과가 발동하지 않음")}
    assert _plan(egos, parts, {10: set()}).link_of[10] == {1: 1.0}
