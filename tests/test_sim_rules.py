"""3단계에서 시뮬레이터(pipeline/sim.py)에 더한 설명문 규칙."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import conds as CD  # noqa: E402
import flow  # noqa: E402
import sim  # noqa: E402


def test_split_keeps_slash_inside_bracket_names():
    t = "스킬 종료 시 [묵 공방 - 예[銳] 2식 발도 / 추력:도깨비불] 1 얻음 / 턴 종료 시 소멸"
    assert sim.split_outside(t, r"\n| / ") == ["스킬 종료 시 [묵 공방 - 예[銳] 2식 발도 / 추력:도깨비불] 1 얻음", "턴 종료 시 소멸"]
    assert sim.join_broken(["누적으로 자신의 [보존] 횟수를", "10 소모할 때마다 [보존] 위력 1 얻음", "- 다음 줄"])[0].endswith("위력 1 얻음")


def test_clause_cut_and_numberless_gain():
    assert sim.cut_clause("전투 시작 시 [도깨비팔]을 얻으며, 자신을 제외한 검계 소속 아군 인격의 정신력을 회복") == "전투 시작 시 [도깨비팔]을 얻음"
    assert sim.cut_clause("스테이지 첫 등장 시 자신의 [보존] 횟수 10 증가하고, 자신을 제외한 아군 [충전] 횟수 2 증가") == "스테이지 첫 등장 시 자신의 [보존] 횟수 10 증가"
    assert sim.cut_clause("[X] 1 얻음") == "[X] 1 얻음"
    assert sim.GAIN0_RE.search("전투 시작 시 [도깨비팔]을 얻음").group(1) == "도깨비팔"
    assert not sim.GAIN0_RE.search("[호흡]을 3 얻음")


def test_transform_lines():
    m = sim.TRANSFORM_RE.search("턴 시작 시 [가속탄]이 없다면, ‘세치오나투라 디 체르보’로 변경됨")
    assert m.group(2) == "세치오나투라 디 체르보" and m.group(1).endswith("없다면")
    assert sim.TRANSFORM_RE.search("[사용전] 자신의 [충전]이 3 이상이면, ‘출력 최대’로 발동됨").group(2) == "출력 최대"
    assert sim.TRANSFORM2_RE.search("‘네 피부 아래’로 발동됨 (턴당 1회)").group(1) == "네 피부 아래"


def test_cumulative_spend_wordings():
    for line, res, n, to in [("전투 중 누적으로 자신의 [보존] 횟수를 10 소모할 때마다 [보존] 위력 1 얻음", "보존", "10", "보존"),
                             ("자신이 [중지 - 원한]을 5 소모할 때 마다 [중지 - 원한 문신 [큰 누님]] 1 얻음", "중지 - 원한", "5", "중지 - 원한 문신 [큰 누님]"),
                             ("전투 중 누적으로 자신의 [충전] 횟수 10을 소모할 때마다, [충전] 1 얻음", "충전", "10", "충전")]:
        m = sim.CUMUL_RE.search(line)
        assert (m.group(1), m.group(3), m.group(4)) == (res, n, to), line


def test_any_block_merges_condition_bullets():
    lines = [(None, "아래 조건 중 하나라도 만족 시, 코인 위력 +1", 0), (None, "- 대상의 속도가 자신보다 3 이상 높은 경우", 1),
             (None, "- 자신의 속도가 1 이하인 경우", 2), (None, "[사용시] 피해량 +10%", 3)]
    out = sim.any_blocks(lines)
    assert len(out) == 2 and out[0][1] == "대상의 속도가 자신보다 3 이상 높은 경우 ‖ 자신의 속도가 1 이하인 경우, 코인 위력 +1"


def test_definition_effects_steps_reference_and_threshold():
    defs = {"가속": "- 최댓값: 5 / - 수치 2당, 기본 스킬의 합 위력 +1 / - 수치가 5면, 기본 스킬의 코인 위력 +1",
            "불명예": "- 자신의 호흡 위력 3당, 가하는 피해량 +3% (최대 15%)", "호흡": "x"}
    fx = sim.def_effects(defs, {"가속", "불명예"})

    class M:
        def __init__(self, d):
            self.d = d

        def get(self, k, cnt=False):
            return self.d.get(k, 0)
    add = sim.def_bonus(fx, M({"가속": 4}), "S1")
    assert add["clash"] == 2 and add["coin"] == 0          # 4 // 2 = 2단계, 상한 없음 / 5 미만이라 코인 위력 없음
    add = sim.def_bonus(fx, M({"가속": 5, "불명예": 1, "Breath": 9}), "S1")
    assert add["coin"] == 1 and abs(add["dmg"] - 0.09) < 1e-9   # 호흡 9 // 3 = 3단계 x 3%


def test_definition_life_battle_end_and_skill_end():
    sim._LIFE.clear()
    life = sim.def_life({"도깨비팔": "- 스킬 사용 시 다음 턴에 신속 1 얻음 (턴당 2회) / - 전투 종료 시 소멸하며, 호흡 횟수 2 얻음",
                         "가속": "- 스킬 종료 시 소멸", "신속": "x"})
    assert life["도깨비팔"]["use"][0][:3] == ("gain", "신속", 1) and life["도깨비팔"]["end"][0][1:3] == ("Breath", 2)
    assert life["가속"]["after"] == [("gone",)]
    sim._LIFE.clear()


def test_phase_ignores_resource_names_and_limits():
    assert flow.phase_of("턴 종료 시 다음 턴에 [신속] 1, [합 위력 증가] 1 추가로 얻음") == "턴 종료"
    assert flow.phase_of("[합 승리시] [호흡] 2 얻음") == "합"
    assert sim.limit_of("[충전] 횟수 10 증가 (전투당 1회)") == ("전투", 1)


def test_conds_new_wordings():
    P = CD.Parser(["신속", "도깨비팔", "찢긴 색채 [루주]", "찢긴 색채 [블뢰]", "LCA 균열탄"], ["찢긴 색채 [루주]", "찢긴 색채 [블뢰]"])
    assert P.parse("자신에게 [신속]이 있다면,")["gates"][0][2] == "has"
    sp = P.parse("[도깨비팔]을 보유한 상태로 자신의 [신속]이 3 이상이면,")
    assert [(g[0][0][1], g[2]) for g in sp["gates"]] == [("도깨비팔", "has"), ("신속", "ge")]
    assert P.parse("[신속]이 0이면,")["gates"][0][2:4] == ("lt", 1.0)
    assert P.parse("[LCA 균열탄]이 2발 이하면,")["gates"][0][2:4] == ("le", 2.0)
    g = P.parse("대상에게 찢긴 색채가 2종류 이상 있으면, 피해량 +20%")["gates"][0]
    assert g[1] == "nz" and len(g[0]) == 2
    assert CD.AGG["nz"]([3, 0, 1]) == 2
    assert P.parse("최대 공명 수 1당, 최종 위력 +1 (최대 4)")["per"][0] == [("me", "@공명", False)]


def test_passive_condition_fragment_joins_effect():
    parts = ["전투 종료 시 [폭주] 상태가 아니고, 자신의 [맥동] 횟수가 15 이상이면,", "[맥동] 횟수를 모두 소모하고 다음 턴에 [폭주] 3 얻음", "- 하위 줄"]
    out = sim.join_cond_txt(parts)
    assert len(out) == 2 and out[0].endswith("[폭주] 3 얻음")
    assert sim.join_cond_txt(["[X]가 3 이상이면,", "[적중시] [Y] 1 얻음"]) == ["[X]가 3 이상이면,", "[적중시] [Y] 1 얻음"]   # 시점 태그 줄은 따로
    P = CD.Parser(["폭주", "맥동"], [])
    sp = P.parse("전투 종료 시 [폭주] 상태가 아니고, 자신의 [맥동] 횟수가 15 이상이면,")
    assert [(g[0][0][1], g[2]) for g in sp["gates"]] == [("폭주", "lt"), ("맥동", "ge")]


def test_cumulative_other_order_and_unsigned_damage():
    m = sim.CUMUL2_RE.search("전투 중 소모한 자신의 [맥동] 횟수 누적 10당 [맥동] 위력 1 얻음")
    assert m and (m.group(1), bool(m.group(2)), m.group(3), m.group(4), m.group(5)) == ("맥동", True, "10", "맥동", "1")
    assert sim.build.norm_mod("대상의 [화상] 수치 1당 피해량 1% 증가 (최대 30%)") == "대상의 [화상] 수치 1당 피해량 +1% (최대 30%)"
    assert sim.build.parse_mods(["보유한 부정적인 효과 1개당 피해량이 6% 증가(최대 30%)"])["dmg"] == 0.3
    assert sim.build.parse_mods(["받는 피해량 30% 증가"])["dmg"] == 0.0


def test_consume_all_list_and_used_list():
    assert sim.expand_list("[사용시] 보유 중인 [적안]과 [참회]를 전부 소모") == "[사용시] 보유 중인 [적안] 전부 소모, [참회] 전부 소모"
    P = CD.Parser(["적안", "참회", "진폭 변환", "진폭 얽힘"], ["진폭 변환", "진폭 얽힘"])
    per = P.parse("소모한 [적안], [참회]당 피해량 +4% (최대 160%)")["per"]
    assert per[0] == [("used", "적안", False), ("used", "참회", False)] and per[1] == "sum"
    assert P.parse("[적안]과 [참회]가 각각 15 이상이면,")["gates"][0][1] == "min"
    assert P.parse("대상이 [진폭 변환] 이나 [진폭 얽힘] 상태면, 피해량 +48%")["gates"][0][1] == "max"


def test_equal_wording_and_effect_triggered_header():
    P = CD.Parser(["지키는 검", "가호"], [])
    g = P.parse("- 전투 시작 시 [지키는 검]이 5일 경우, 대신 [보호] 2 얻음", "[가호] 상태일 때,")["gates"]
    assert [(x[0][0][1], x[2], x[3]) for x in g] == [("가호", "has", 1.0), ("지키는 검", "eq", 5.0)]
    sp = P.parse("- [공격 종료시] 이 효과가 발동되었다면 정신력 15 감소", "[사용시] 정신력이 최대일 경우, 합 위력 +2")
    assert sp["gates"][0][0][0][1] == "@정신력"


def test_alternative_cost_and_skill_range_ego():
    assert sim.ALT_COST_RE.search("- [새단장]이 없으면, 자신의 체력을 최대 체력의 20%만큼 소모 후 발동")
    assert "E.G.O" not in sim.skip_txt("- '사쿠라센' 또는 E.G.O 스킬이면, [광【光】] 위력 1 얻음")
    assert "E.G.O" in sim.skip_txt("E.G.O 스킬 사용 시 [X] 1 얻음")
    assert sim.GAIN_RE.search("[광【光】] 위력 1 얻음").group(1) == "광【光】"


def test_coin_consume_tag_lead():
    # 꼬리표 없는 코인 소모 줄은 그 코인 피해 판정 전에, "[적중시] …" 는 적중 뒤에
    assert not sim.TAG_LEAD_RE.match("[작열 추진탄] 1 소모")
    assert not sim.TAG_LEAD_RE.match("보유한 [산나비·죽은나비] 전부 소모")
    assert sim.TAG_LEAD_RE.match("[적중시] [작열 추진탄]을 소모했으면, [진동 폭발]")
    assert sim.TAG_LEAD_RE.match("- [합 승리] [X] 1 소모")
    t = CD.Parser(["작열 추진탄"], []).parse("이 코인 효과로 [작열 추진탄]을 소모하였다면, 피해량 +25%")
    assert t and t["gates"][0][0][0][0] == "used"


def test_hit_this_turn_and_next_panel_skill():
    P = CD.Parser([], [])
    assert P.parse("대상이 이번 턴에 피해를 받은 상태면 피해량 +30%")["gates"][0][1:4] == ("sum", "ge", 1.0)
    assert P.parse("대상이 이번 턴에 공격으로 피해를 받지 않았으면 코인 위력 +3")["gates"][0][2] == "lt"
    assert P.parse("조작 패널에서 다음 스킬이 타격 스킬이면 이 스킬의 코인 위력 +2")["gates"][0][0][0][1] == "@다음 스킬 타격"


def test_stage4_states_and_wordings():
    P = CD.Parser(["눈물 벼리기", "피로 물든 손"], [])
    assert P.parse("[적중시] 대상이 흐트러짐 상태면 피해량 +25%")["gates"][0][0][0][1] == "@흐트러짐"
    g = P.parse("- 대상이 <혈귀>, <피주머니>면, 추가로 코인 위력 +1")["gates"][0]
    assert g[0][0][1] == "@적 종류" and not sim.upward({"gates": [g], "per": None})
    assert P.parse("[눈물 벼리기]를 보유하였거나 이 코인에서 소모하였다면, 피해량 +20%")["gates"][0][1] == "any"
    assert sim.shield_norm("자신의 보호막이 15 이상이면, 코인 위력 +2") == "자신의 [보호막]이 15 이상이면, 코인 위력 +2"
    assert sim.shield_norm("전투 시작 시 호흡 횟수 1 마다 보호막을 2 얻음 (최대 20)").startswith("전투 시작 시 [호흡] 횟수 1 당 [보호막] 2 얻음")
    m = sim.EXCESS_USE_RE.search("[사용시] [피로 물든 손]을 10을 초과하는 만큼 소모하여 아래 효과를 얻음")
    assert m and (m.group(1), m.group(3)) == ("피로 물든 손", "10")
    assert sim.death_branch("대상이 사망했거나 대상의 [현혹]이 3이면, [X] 1 얻음") == "대상의 [현혹]이 3이면, [X] 1 얻음"
    me = sim.Unit({})
    me.state["스킬 위력"] = 12
    assert P.expr_value("이 스킬의 위력 x 5", me, sim.Unit({}), {}) == 60
    # 4차 (2): 속도 머리 줄 아래 "- 대상보다 2 이상 높으면", 시점 꼬리표가 아닌 "[화살 - 시]", 주어 "해당 슬롯의", 섬궁 슬롯 줄
    g = P.parse("- 대상보다 2 이상 높으면, (자신의 [적진 주파] x 20)%만큼 피해량이 증가", "자신의 속도가 대상보다 높으면,")["gates"]
    assert ([t[1] for t in g[-1][0]], g[-1][2], g[-1][3]) == (["@속도", "@속도"], "ge", 2.0)
    assert not sim.TAG_LEAD_RE.match("[화살 - 시] 1 소모") and sim.TAG_LEAD_RE.match("[적중시] 피해량 +10%")
    assert P.terms("해당 슬롯의 [눈물 벼리기] 1 당")[0][0] == "tg"
    assert sim.SWAP_SLOT_HDR.search("사용하는 기본 공격 스킬에 따라 아래 효과 적용 (죄악 속성은 사용한 스킬 속성을 따름)")
    assert sim.self_ally("[사용시] 자신과 자신을 제외한 [충전] 횟수가 가장 적은 르누아르 소속 아군 인격 1명의 [충전] 횟수 4 증가") == "[사용시] 자신의 [충전] 횟수 4 증가"
    assert P.parse("- 메인 타겟에 [눈물 벼리기] 1 부여. 해당 대상과 합을 했으면, 대신 2 부여") is None   # '해당'의 '당'은 per 가 아님
    assert sim.upward({"gates": [], "per": ([("me", "@빈 가중치", False)], "sum", "per", 1.0, 0.0)}) is False


def test_ally_grants_reads_team_buffs():
    i = {"skills": [{"deck_count": 1, "coins": [{"desc_kr": []}], "desc_kr": "[사용시] 모든 아군에게 수비 위력 증가 2, 방어 레벨 증가 3 부여."}],
         "passives": [{"desc_kr": "[적중시] 속도가 가장 느린 아군 2명에게 다음 턴에 신속 2 부여"}]}
    g = sim.ally_grants(i)
    assert g["방어 레벨 증가"] == 3.0 and abs(g["신속"] - 0.8) < 1e-9


def test_stage5_pair_threshold_and_ally_chunks():
    t = CD.PAIR_TH.sub(CD._pair_th, "대상의 [파열]이 15, [파열] 횟수가 3 이상이면, 코인 위력 +1")
    assert t.startswith("대상의 [파열]이 15 이상이면, 대상의 [파열] 횟수가 3 이상이면")
    i = {"skills": [{"deck_count": 1, "coins": [{"desc_kr": []}], "desc_kr": "[사용시] 모든 아군에게 방어 레벨 증가 3 부여."},
                    {"deck_count": 2, "coins": [{"desc_kr": []}], "desc_kr": "공격"}], "passives": []}
    ch = sim.ally_chunks(i)
    assert ch[None]["방어 레벨 증가"]["sk"] == {0: [1 / 3, [(3, 1.0)]]}
    import random
    sup = {"e": 1.0, "m": [{"sk": [[1 / 3, [[3, 1.0]]]], "ps": []}]}
    r = random.Random(0)
    got = [sim.ally_turn(sup, r) for _ in range(3000)]
    assert set(got) == {0, 3} and abs(sum(got) / len(got) - 1.0) < 0.1   # 덩어리째(0 또는 3), 평균은 기댓값


def test_stage5_expr_power_header_ranges_and_subjects():
    m = sim.XPOW.search("[사용시] ([탐구한 지식] - 1)만큼 합 위력이 증가 (최대 2)")
    assert m and m.group(2) == "합" and m.group(3) == "2"
    assert sim.XPOW.search("[사용시] 자신의 [사완]만큼 합 위력이 증가").group(1) == "자신의 [사완]"
    P = CD.Parser([], [])
    sp = P.parse("- 최종 위력 +1", "[사용시] 자신의 [충전] 횟수가 7 이상, 15 미만이면, 전부 소모하여 아래 효과")
    assert [(g[2], g[3]) for g in sp["gates"]] == [("ge", 7.0), ("lt", 15.0)]   # 머리 줄 범위를 둘 다 잇는다


def test_keyword_block_and_special_charge():
    """키워드 값(2026-12-07): 끈 키워드는 누가 주든 쌓이지 않고, [충전]을 끄면 특수 충전도, [진동]을 끄면 특수 진동도 같이 꺼진다."""
    defs = {"보존": "특수 충전 / 충전 위력 및 횟수를 증가, 감소시키는 효과를 동일하게 적용받음", "부적": "최댓값: 10"}
    blk = sim.kw_block(["충전", "진동"], {"보존", "부적"}, defs)
    assert blk == {"Charge", "Vibration", "보존"}
    u = sim.Unit({}, dual={"보존"})
    u.block = blk
    for k in ("Charge", "보존", "Vibration", "진동 - 공명"):
        u.add(k, 3, 2)
    u.add("Combustion", 2, 1)
    assert set(u.st) == {"Combustion"}
    assert sim.kw_block(["화상"], {"보존"}, defs) == {"Combustion"}
    assert sim.kw_part({"sim_dmg": 10.0, "sim_kw": 6.0, "sim_tb": 2.0, "sim_stg_kw": 1.5}) == 15.5
