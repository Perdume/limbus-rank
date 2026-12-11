"""관통 기프트 (2026-12-07 관통 기프트 점검 뒤 고친 것): 끈적거리는 진액 팀원 몫, 섕크 표식 두 줄, 흑염 파이프 1번 전용,
정성껏 나눈 약재 한 턴 버프, 축복이었던 ++ 턴당 2회, 튿어진 소매 기술해방연합 공격 레벨, 부러진 창날 [연], 탄환 다시 얻기, 데스페라도 8인."""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import giftval  # noqa: E402
import sim  # noqa: E402


def skill(sid, sl, desc="", atk="관통", sin="오만", coins=3, count=1):
    return {"id": sid, "slot": sl, "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": count, "atk_type_kr": atk, "sin_kr": sin,
            "tier": int(sl[1]), "base_power": 4, "coin_count": coins, "can_clash": True,
            "coins": [{"op": "ADD", "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [], "keywords_kr": [], "desc_kr": desc}


def ident(assoc=(), skills=None):
    sks = skills or [skill(1, "S1", count=3), skill(2, "S2", count=2), skill(3, "S3", coins=1)]
    return {"id": 1, "title_kr": "시험", "sinner_kr": "홍루", "skills": sks, "extra_skills": [], "passives": [], "associations_kr": list(assoc)}


def run(x, bundle, T=None, slot=3, seed=0):
    g = GF.GiftRun(x, bundle, collections.Counter(T or {}), slot=slot)
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(seed))
    return g, me, tg


def test_pierce_gluttony_share_attr():
    """덱 속성 관통탐식몫: 기본 공격 스킬 장수 가중 관통·탐식 비율."""
    x = ident(skills=[skill(1, "S1", atk="참격", sin="분노", count=3), skill(2, "S2", atk="관통", sin="분노", count=2),
                      skill(3, "S3", atk="타격", sin="탐식", count=1)])
    assert giftval.ident_attr(x)["관통탐식몫"] == round(3 / 6, 3)


def test_sticky_sap_team_defense_down():
    """끈적거리는 진액: 나보다 먼저 친 팀원 몫 [방어 레벨 감소]를 스킬 사용 때 건다. 팀원이 없으면(단독) 0."""
    x = ident()
    s1 = x["skills"][0]
    g, me, tg = run(x, [(9019, 0)], T={"관통탐식몫": 1.0 + 6 * 1.0})
    me.state.update({"빠른 팀원": 5, "느린 팀원": 0})
    g.turn_start(0)
    g.skill_use(s1)
    # 2 x 2.3 x 1.0 x 5 x 6/5 = 27.6
    assert tg.get("방어 레벨 감소") in (27, 28)
    g2, me2, tg2 = run(x, [(9019, 0)], T={"관통탐식몫": 1.0})
    me2.state.update({"빠른 팀원": 5, "느린 팀원": 0})
    g2.turn_start(0)
    g2.skill_use(s1)
    assert tg2.get("방어 레벨 감소") == 0


def test_black_flame_pipe_slot1_only():
    """흑염 파이프: 기프트 전체가 편성 1번 전용 (오만 관통 피해량 줄도)."""
    x = ident()
    s3 = x["skills"][2]
    for slot, want in ((1, 0.5), (2, 0.0)):
        g, me, tg = run(x, [(9767, 0)], slot=slot)
        g.turn_start(0)
        g.skill_use(s3)
        o = g.mods(s3, 0, {})
        assert abs(o["dmg"] - want) < 1e-9 and o["final"] == (2 if slot == 1 else 0)


def test_herbs_one_turn_buffs():
    """정성껏 나눈 약재: [피해량 증가]·[공격 위력 증가]는 한 턴짜리라 쓸 때마다 1 (누적 2 상시가 아님)."""
    x = ident(assoc=("쐐기 사무소",), skills=[skill(1, "S1", "[연] : 아무개"), skill(2, "S2"), skill(3, "S3")])
    s1 = x["skills"][0]
    g, me, tg = run(x, [(9293, 0)])
    for t in range(3):
        g.turn_start(t)
        g.skill_use(s1)
        o = g.mods(s1, t, {})
        n = t + 1
        assert abs(o["dmg"] - (0.1 + 0.02 * n + 0.1)) < 1e-9 and o["final"] == 1


def test_blessing_pp_twice_per_turn():
    """축복이었던 ++: 관통 적중(코인)마다, 인격 턴당 2회 -> 다음 턴 [관통 피해량 증가] 2, [신속] 2."""
    x = ident()
    s1 = x["skills"][0]
    g, me, tg = run(x, [(9144, 2)], slot=6)
    g.turn_start(0)
    g.skill_use(s1)
    for i in range(3):
        g.coin_hit(s1, i, True, False, 10.0)
    assert me.next["관통 피해량 증가"][0] == 2 and me.next["신속"][0] == 2


def test_shank_marks_feather_and_manual():
    """섕크 협회가 자기 표식(결투 선포 등) 대상에게: 증명의 깃털 합 승리 뒤 적중 [호흡] 위력 4 (++ 턴당 2회),
    듀엘교본 기본 스킬 피해 다음 턴 [관통 피해량 증가] 2, [신속] 1 (턴당 1회)."""
    x = ident(assoc=("섕크 협회",))
    s1 = x["skills"][0]
    g, me, tg = run(x, [(9198, 2), (9200, 0)])
    tg.add("결투 선포 - 시험", 1)
    g.turn_start(0)
    g.skill_use(s1)
    g.after_clash(True, 2)
    for i in range(3):
        g.coin_hit(s1, i, True, False, 10.0)
    assert me.get("Breath") == 8
    assert me.next["관통 피해량 증가"][0] == 2 and me.next["신속"][0] == 1 + 2   # 신속: 듀엘교본 1 + 깃털 섕크 ++ (인격 턴당 2회) 2
    # 표식이 없으면 둘 다 없음
    g2, me2, tg2 = run(x, [(9198, 2), (9200, 0)])
    g2.turn_start(0)
    g2.skill_use(s1)
    g2.after_clash(True, 2)
    g2.coin_hit(s1, 0, True, False, 10.0)
    assert me2.get("Breath") == 0 and "관통 피해량 증가" not in me2.next


def test_torn_sleeve_tla_level_from_own_negatives():
    """튿어진 소매 ++ 기술해방연합: 턴 시작 [공격 레벨 증가] = 자신의 부정 효과 중 가장 높은 수치 + 1 (최대 5)."""
    x = ident(assoc=("기술해방연합",), skills=[skill(1, "S1", atk="타격", sin="우울"), skill(2, "S2", atk="타격"), skill(3, "S3")])
    s1 = x["skills"][0]
    for sink, want in ((0, 1), (2, 3), (6, 5)):
        g, me, tg = run(x, [(9199, 2)])
        if sink:
            me.add("Sinking", sink, 1)
        g.turn_start(0)
        g.skill_use(s1)
        o = g.mods(s1, 0, {})
        assert o["lvl"] == 2 + want, (sink, o["lvl"])   # 2 = 모든 기본 공격 스킬 공격 레벨 +2 (++ 기술해방연합)


def test_broken_spear_yeon_extra():
    """부러진 창날: [연] 스킬이면 [박힌 창날] +20% 더."""
    plain, yeon = skill(1, "S1"), skill(2, "S2", "[연] : 아무개")
    x = ident(skills=[plain, yeon, skill(3, "S3")])
    g, me, tg = run(x, [(9300, 0)], T={"관통": 3})
    me.add("Breath", 20, 1)
    assert abs(g.coin_dmg(plain, 0) - 0.15 * 0.5) < 1e-9
    assert abs(g.coin_dmg(yeon, 0) - 0.35 * 0.5) < 1e-9


def test_bandolier_refill_once():
    """찢어진 밴돌리어: [탄환]을 다 쓰면 다음 턴 시작 [탄환] 2 (전투당 1회)."""
    x = ident(skills=[skill(1, "S1", "[탄환] 1 소모"), skill(2, "S2"), skill(3, "S3")])
    g, me, tg = run(x, [(9145, 0)])
    me.add("탄환", 3)
    g.turn_start(0)
    me.st.pop("탄환")
    g.turn_start(1)
    assert me.get("탄환") == 2
    me.st.pop("탄환")
    g.turn_start(2)
    assert me.get("탄환") == 0


def test_desperado_eight_stack_and_end_damage():
    """데스페라도 8인 이상: 이전 턴에 [탄환] 스킬을 안 썼으면 [데스페라도] 2 (합 +2, 기본 위력 +2, 코인 +1),
    전투 종료 관통 피해 (아군 [데스페라도] 합 x3, 최대 30) x 편성 수. 아군 합 = 출전한 탄환 인격 수 x 중첩 (2026-12-11: 대기 포함 편성 수로 셌다)."""
    x = ident(skills=[skill(1, "S1", "[탄환] 1 소모"), skill(2, "S2"), skill(3, "S3")])
    x["skills"][0]["desc_kr"] = "[탄환] 1 소모"
    T = {"탄환": 5}   # 12명 환산 5 x 12/7 = 8.6
    g, me, tg = run(x, [(9235, 0)], T=T)
    s2 = x["skills"][1]
    g.turn_start(0)
    g.skill_use(s2)
    o = g.mods(s2, 0, {})
    assert o["clash"] == 1 + 1 and o["base"] == 1   # 5인 합 +1, [데스페라도] 1
    kw = g.turn_end(0)
    f = 5 * 12 / 7
    assert abs(kw - min(30, 3 * 5 * 1) * f / 7) < 1e-6
    g.turn_start(1)                                  # 0턴에 탄환 스킬을 안 씀 -> 2중첩
    g.skill_use(s2)
    o = g.mods(s2, 1, {})
    assert o["clash"] == 1 + 2 and o["base"] == 2 and o["coin"] == 1
