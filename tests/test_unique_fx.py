"""2026-12-23 빠진 고유 효과 (사용자 카드 "둘 다 시험 계산"): [나비], [시간 유예]·[시간 대여], [주살【신속】]·[저택의 메아리]의 팀원 몫.
정의 원문: sources/story-data/kr/KR_BattleKeywords*.json (SinkingWhite, ReloadLament, TimeSuspend, TimeRentalTwoPersonality, BurstAgility, EchoOfMansion).
기대값은 원문에서 손으로 셌다. 팀원 몫은 cx.sup (팀이 더 넣는 피해)에, 자기 몫은 cx.kw·돌려주는 직접 피해에 들어간다."""
import json
import os
import random
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
import sim  # noqa: E402
import simenv  # noqa: E402
from mech import Ctx, get  # noqa: E402

IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}


def ctx(iid, seed=1, fast=0, speed=5):
    """대상·자신 장부가 빈 전투 하나. fast: 팀원 5명 중 나보다 먼저 치는 수. 팀원 한 명은 코인 2개, 턴당 피해 30 으로 둔다."""
    cx = Ctx(sim.Unit({}), sim.Unit({}, is_tg=True), random.Random(seed))
    cx.me.hp = cx.hpmax = 100.0
    cx.me.state.update({"속도": speed, "먼저 치는 팀원": fast, "공명": 1, "완전 공명": 1})
    cx.team = {"n": 5, "coins": 2, "hit": 30, "dir": 30}
    get(iid).setup(cx)
    return cx


def skill(iid, sid):
    return next(s for s in IDS[iid]["skills"] if s["id"] == sid)


# ── 엄숙한 애도 이상 [나비] (특수 침잠: 위력 = 산나비, 횟수 = 죽은나비) ──
LAMENT, L1, L2, L3 = 10110, 1011001, 1011002, 1011003


def test_butterfly_turns_into_sinking_at_turn_end():
    """턴 종료 시 죽은나비 0, 산나비만큼 침잠 부여, 산나비가 죽은나비로."""
    M, cx = get(LAMENT), ctx(LAMENT)
    cx.tg.add("Sinking", 10, 5)
    M.butterfly(cx, 6, 4)
    M.turn_end(cx)
    assert cx.tg.get("Sinking") == 16 and cx.tg.get("나비") == 6      # 산나비 6 -> 침잠 +6, 죽은나비 6
    M.turn_end(cx)
    assert cx.tg.get("Sinking") == 16 and cx.tg.get("나비") == 0      # 남은 죽은나비 6 은 사라짐


def test_butterfly_hit_damage_scales_with_departed_and_sinking():
    """피격 시 죽은나비 1당 (침잠 위력 / 5) 우울 피해, 최대 30, 정신력이 없는 대상은 절반."""
    M, cx = get(LAMENT), ctx(LAMENT)
    cx.tg.add("Sinking", 10, 5)
    M.butterfly(cx, 3, 4)
    M.coin_hit(cx, skill(LAMENT, L3), 3, True, False)                # 4코인: 나비를 주지 않는 코인
    assert cx.kw == 4.0                                               # 4 x 10/5 = 8, 절반
    cx.kw = 0.0
    M.butterfly(cx, 0, 15)
    cx.tg.add("Sinking", 10, 0)
    M.coin_hit(cx, skill(LAMENT, L3), 3, True, False)
    assert cx.kw == 15.0                                              # 15 x 20/5 = 60 -> 최대 30, 절반


def test_butterfly_only_living_deals_no_hit_damage():
    M, cx = get(LAMENT), ctx(LAMENT)
    cx.tg.add("Sinking", 10, 5)
    M.butterfly(cx, 8, 0)
    M.coin_hit(cx, skill(LAMENT, L3), 3, True, False)
    assert cx.kw == 0.0


def test_butterfly_hit_heals_attacker_sanity():
    """피격 시 공격자의 정신력을 (산나비 / 4)만큼 회복 (최소 1)."""
    M, cx = get(LAMENT), ctx(LAMENT)
    M.butterfly(cx, 8, 0)
    M.coin_hit(cx, skill(LAMENT, L3), 3, True, False)
    assert cx.me.sp == 2
    M.butterfly(cx, 3, 0)
    M.coin_hit(cx, skill(LAMENT, L3), 3, True, False)
    assert cx.me.sp == 3


def test_funeral_last_coin_counts_every_butterfly_once():
    """S3 4코인 '대상의 모든 [나비]만큼 우울 피해' = 산나비 + 죽은나비."""
    M, cx = get(LAMENT), ctx(LAMENT)
    M.butterfly(cx, 5, 3)
    assert M.coin_hit(cx, skill(LAMENT, L3), 3, True, False) == 8.0


def test_coin_gives_the_kind_of_butterfly_it_spent():
    M, cx = get(LAMENT), ctx(LAMENT)
    M.bullets(cx, 6, 0)
    cx.me.spend(M.B, 1)
    M.coin_hit(cx, skill(LAMENT, L1), 0, True, False)
    assert cx.mem["fly"] == [1, 0] and cx.me.get(M.B) == 5
    M.bullets(cx, 0, 6)
    cx.me.spend(M.B, 5)
    M.coin_hit(cx, skill(LAMENT, L2), 0, True, False)
    assert cx.mem["fly"] == [1, 5] and cx.tg.get("나비") == 6


def test_each_kind_of_butterfly_stops_at_15():
    M, cx = get(LAMENT), ctx(LAMENT)
    M.bullets(cx, 0, 20)
    cx.me.spend(M.B)
    M.coin_hit(cx, skill(LAMENT, L3), 2, True, False)
    assert cx.mem["fly"] == [0, 15]


def test_reload_costs_sanity_and_refills_to_20():
    """재장전: 정신력 ((30 - 보유) / 2) 소모 (버림), 0 으로 만들고 20 을 다시 얻음 (산나비·죽은나비 최소 1씩)."""
    M, cx = get(LAMENT), ctx(LAMENT)
    cx.me.sp = 40
    M.bullets(cx, 1, 2)
    M.attack_end(cx, skill(LAMENT, L3))
    assert cx.me.sp == 27 and cx.me.get(M.B) == 20                    # (30 - 3) / 2 = 13.5 -> 13
    assert min(cx.mem["ammo"]) >= 1 and sum(cx.mem["ammo"]) == 20


def test_reload_mix_follows_sanity():
    """정신력 0 이상이면 산나비 30%, 미만이면 70%."""
    M, cx = get(LAMENT), ctx(LAMENT)
    got = {45: 0, -45: 0}
    for sp in got:
        for _ in range(200):
            cx.me.sp = sp
            M.reload(cx)
            got[sp] += cx.mem["ammo"][0]
    assert abs(got[45] / 4000 - 0.3) < 0.03 and abs(got[-45] / 4000 - 0.7) < 0.03


def test_second_skill_gains_bullets_by_resonance():
    """S2 [공격 종료시]: 최대 공명 수만큼 (최대 6), 완전 공명이면 x2 (최대 12), 완전 공명 4 이상이면 대신 재장전."""
    M, cx = get(LAMENT), ctx(LAMENT)
    for reso, abs_, start, want, sp in ((3, 1, 4, 7, 40), (3, 3, 4, 10, 40), (5, 4, 4, 20, 27)):
        M.bullets(cx, start, 0)
        cx.me.sp = 40
        cx.me.state.update({"공명": reso, "완전 공명": abs_})
        M.attack_end(cx, skill(LAMENT, L2))
        assert (cx.me.get(M.B), cx.me.sp) == (want, sp)


def test_teammates_hits_on_butterflies_go_to_the_team_ledger():
    """나비를 달고 있는 동안 팀원의 적중도 우울 피해를 낸다: 팀원 x 코인 2개 x 적중당 피해."""
    M, cx = get(LAMENT), ctx(LAMENT, fast=3)
    cx.tg.add("Sinking", 10, 5)
    M.butterfly(cx, 0, 5)
    M.turn_start(cx)
    assert cx.sup == 3 * 2 * 5.0 and cx.kw == 0.0                     # 적중당 5 x 10/5 / 2 = 5, 먼저 치는 3명
    cx.sup = 0.0
    M.butterfly(cx, 0, 10)
    M.turn_end(cx)
    assert cx.sup == 2 * 2 * 10.0                                     # 나중에 치는 2명, 적중당 10


# ── T사 셋: [시간 유예] (피해 저장 후 나태 피해), [시간 대여] ──
LEND, SUSP = "시간 대여", "시간 유예"
RODION, DON, OUTIS = 10909, 10309, 11113


def held(iid, sid, coin, **kw):
    """[시간 대여] 상태로 S3 마지막 코인을 맞혀 [시간 유예]를 막 건 전투. 자기 피해 합은 dealt[0] 으로 흉내 낸다."""
    M, cx, dealt = get(iid), ctx(iid, **kw), [1000.0]
    cx.total = lambda: dealt[0]
    cx.me.st[LEND] = [1, 3]
    M.coin_hit(cx, skill(iid, sid), coin, True, False)
    return M, cx, dealt


def test_suspended_damage_bursts_with_bonus_at_the_end_of_next_turn():
    """횟수 2 부여 -> 다음 턴 전투 종료에 횟수 1: 저장된 피해의 (100 + 위력 2 x 15)%. 100% 는 이미 셌으니 30% 만 더한다."""
    for iid, sid, coin in ((RODION, 1090903, 3), (OUTIS, 1111303, 2)):
        M, cx, dealt = held(iid, sid, coin, fast=2)
        assert cx.tg.st[SUSP] == [1, 2]
        dealt[0] += 100
        M.turn_end(cx)                                                # 건 턴: 나보다 늦은 3명 x 30 = 90 저장
        assert cx.kw == 0 and cx.sup == 0 and cx.tg.st[SUSP] == [2, 1]
        M.turn_start(cx)
        dealt[0] += 200
        M.turn_end(cx)                                                # 다음 턴: 5명 x 30 = 150 더 저장
        assert round(cx.kw, 6) == 90.0 and round(cx.sup, 6) == 72.0   # 300 x 0.3, 240 x 0.3
        assert SUSP not in cx.tg.st


def test_suspension_release_bursts_tremor_by_potency():
    """풀릴 때 위력만큼 진동 폭발: 위력 2 -> 2회 x 진동 12 의 절반."""
    M, cx, _ = held(RODION, 1090903, 3)
    cx.team["hit"] = 0
    cx.tg.add("Vibration", 12, 9)
    M.turn_end(cx)
    M.turn_end(cx)
    assert cx.kw == 12.0


def test_suspending_again_releases_at_once():
    """이미 걸린 대상에게 다시 부여하면 그 자리에서 터지고 풀린다 (다시 걸리지 않음)."""
    M, cx, dealt = held(RODION, 1090903, 3, fast=1)
    M.turn_end(cx)                                                    # 늦은 4명 x 30 = 120, 위력 2
    M.turn_start(cx)
    dealt[0] += 50
    M.coin_hit(cx, skill(RODION, 1090903), 3, True, False)            # 다음 턴: 먼저 친 1명 x 30 까지 저장
    assert round(cx.kw, 6) == 15.0 and round(cx.sup, 6) == 45.0 and SUSP not in cx.tg.st


def test_suspension_from_elsewhere_is_stored_from_first_sight():
    """스크립트 밖에서 걸린 [시간 유예](원본 데이터의 부여만 있는 스킬)도 처음 본 때부터 저장한 피해로 센다."""
    M, cx, dealt = get(OUTIS), ctx(OUTIS, fast=1), [40.0]
    cx.total = lambda: dealt[0]
    cx.tg.st[SUSP] = [1, 2]
    M.turn_start(cx)
    dealt[0] = 140.0
    M.turn_end(cx)
    M.turn_start(cx)
    M.turn_end(cx)                                                    # 위력 2: 자기 피해 100 의 30%, 팀원 5명 x 30 x 2턴 = 300 의 30%
    assert round(cx.kw, 6) == 30.0 and round(cx.sup, 6) == 90.0 and SUSP not in cx.tg.st


def test_time_lent_gives_buffs_then_bind():
    """턴 종료: 횟수 2 이상이면 다음 턴 신속·합 위력 증가·취약 (횟수 - 1), 횟수 1 이면 다음 턴 속박 (위력 - 1) x 2."""
    M, cx = get(RODION), ctx(RODION)
    cx.me.st[LEND] = [1, 3]
    seen = []
    for _ in range(3):
        cx.me.next = {}
        M.turn_end(cx)
        seen.append({k: v[0] for k, v in cx.me.next.items()})
    assert seen == [{"신속": 2, "합 위력 증가": 2, "취약": 2}, {"신속": 1, "합 위력 증가": 1, "취약": 1}, {"속박": 4}]


def test_don_spends_tremor_for_suspension_unless_time_is_lent():
    """10309 S3 4코인: 대상 진동 10 이상이면 10 소모하여 [시간 유예] 2, 자신이 [시간 대여] 상태면 소모하지 않음."""
    s3 = skill(DON, 1030903)
    for lent, left in ((False, 5), (True, 15)):
        M, cx = get(DON), ctx(DON)
        cx.tg.add("Vibration", 15, 4)
        if lent:
            cx.me.st[LEND] = [1, 3]
        assert cx.tg.spend("Vibration", 10) == 10
        M.coin_hit(cx, s3, 3, True, False)
        assert cx.tg.get("Vibration") == left and cx.tg.st[SUSP] == [1, 2]
    M, cx = get(DON), ctx(DON)
    cx.tg.add("Vibration", 9, 4)
    assert cx.tg.spend("Vibration", 10) == 0
    M.coin_hit(cx, s3, 3, True, False)
    assert SUSP not in cx.tg.st


def test_outis_third_skill_uses_up_time_lent():
    M, cx, _ = held(OUTIS, 1111303, 2)
    M.attack_end(cx, skill(OUTIS, 1111303))
    assert LEND not in cx.me.st


# ── 흑수 묘 셋: [주살【신속】] 기본 3, 속도 10 이상인 공격자가 파열을 발동시킬 때마다 1 감소·파열 횟수 +1, 0 이 되면 파열 위력만큼 피해 ──
MARK = "주살【신속】"


def test_haste_mark_is_used_up_by_fast_teammates(monkeypatch):
    """내가 건 표식의 남은 수치는 속도 10 이상인 팀원이 줄이고 터뜨린다: 파열 횟수 +3, 터지는 피해는 팀 몫."""
    from mech import heksu
    monkeypatch.setattr(heksu, "P_FAST", 1.0)
    for iid, sid in ((10411, 1041103), (11112, 1111203)):
        M, cx = get(iid), ctx(iid, fast=1, speed=5)
        cx.tg.add("Burst", 12, 4)
        cx.tg.add(MARK, 1)                                            # 데이터 부여
        M.coin_hit(cx, skill(iid, sid), 0, True, False)
        assert cx.tg.st["Burst"] == [12, 4]                           # 내 속도는 5: 내 적중으로는 줄지 않는다
        M.turn_start(cx)                                              # 다음 턴, 먼저 치는 1명 x 코인 2개
        assert cx.tg.st["Burst"] == [12, 6] and cx.sup == 0
        M.turn_end(cx)                                                # 나머지 하나에서 터진다
        assert cx.tg.st["Burst"] == [12, 7] and cx.sup == 12 and cx.kw == 0 and MARK not in cx.tg.st


def test_haste_mark_needs_rupture_and_speed(monkeypatch):
    from mech import heksu
    for p, burst in ((1.0, 0), (0.0, 12)):
        monkeypatch.setattr(heksu, "P_FAST", p)
        for iid, sid in ((10411, 1041103), (11112, 1111203)):
            M, cx = get(iid), ctx(iid, speed=5)
            if burst:
                cx.tg.add("Burst", burst, 4)
            cx.tg.add(MARK, 1)
            M.coin_hit(cx, skill(iid, sid), 0, True, False)
            M.turn_end(cx)
            assert cx.sup == 0 and MARK in cx.tg.st


def test_mao_lead_marks_popped_by_teammates_count_for_the_team():
    """10212: 자기가 건 주살을 팀원이 터뜨린 피해는 팀 기여, 팀원이 건 주살은 아니다."""
    M, cx = get(10212), ctx(10212)
    cx.tg.add("Burst", 10, 5)
    cx.mem["n"] = 0
    for mine, want in ((True, 10), (False, 0)):
        cx.sup = 0.0
        M._give(cx, MARK, mine)
        for _ in range(3):
            M._burst(cx, 10, False, False)
        assert cx.sup == want and MARK not in cx.tg.st


# ── 워더링하이츠 버틀러 둘: [저택의 메아리] 침잠이 부여될 때마다 50% 로 침잠 횟수 +1 ──
ECHO = "저택의 메아리"


def test_teammates_sinking_also_echoes():
    """침잠 팀원 4명 x 한 턴에 침잠 부여 1.83번 x 50% = 턴당 침잠 횟수 +3.66 (메아리가 있는 동안만)."""
    for iid in (10209, 11108):
        M, got = get(iid), 0
        for seed in range(1500):
            cx = ctx(iid, seed=seed, fast=2)
            cx.tg.add("Sinking", 5, 10)
            cx.tg.add(ECHO, 2)
            M.turn_start(cx)
            M.turn_end(cx)
            got += cx.tg.get("Sinking", True) - 10
        assert abs(got / 1500 - 3.66) < 0.15
        cx = ctx(iid, fast=2)
        cx.tg.add("Sinking", 5, 10)
        M.turn_start(cx)
        M.turn_end(cx)
        assert cx.tg.st["Sinking"] == [5, 10]


def test_heksu_count_from_marks_belongs_to_whoever_gave_the_mark():
    """10212: [주살【신속】]이 줄 때 붙는 파열 횟수 1 은 자기가 건 표식이거나 자기가 터뜨렸을 때만 내가 준 상태로 센다."""
    M, cx = get(10212), ctx(10212)
    cx.tg.add("Burst", 10, 5)
    cx.mem["n"] = 0
    cx.tg.given = dict.fromkeys(sim.KW5, 0)
    M._give(cx, "주살【신속】")                    # 팀원이 건 표식
    M._burst(cx, 10, False, False)                 # 팀원이 터뜨림: 횟수는 늘지만 내 몫은 아니다
    assert cx.tg.get("Burst", True) == 6 and cx.tg.given["Burst"] == 0
    M._burst(cx, 10, False, True)                  # 내가 터뜨림
    assert cx.tg.given["Burst"] == 1
    M._set(cx, "주살【신속】", 0)
    M._give(cx, "주살【신속】", True)              # 내가 건 표식을 팀원이 터뜨림
    M._burst(cx, 10, False, False)
    assert cx.tg.given["Burst"] == 2


def test_heksu_defense_down_from_teammates_marks_is_left_out():
    """10212: 팀원이 건 [주살【독】]을 팀원이 터뜨려 붙은 [방어 레벨 감소]는 own_def 에 적어 팀 기여에서 뺀다."""
    M, cx = get(10212), ctx(10212)
    cx.tg.add("Burst", 10, 5)
    cx.mem["n"] = 0
    for mine, want in ((False, "뺌"), (True, "셈")):
        cx.tg.st.pop("방어 레벨 감소", None)
        M._set(cx, "주살【독】", 0)               # 앞에서 남은 표식 (갱신되지 않음)
        cx.own_def = 0
        while not cx.tg.get("방어 레벨 감소"):
            cx.mem["dok"] = 0
            M._give(cx, "주살【독】", mine)
            M._burst(cx, 5, True, False)
        assert cx.tg.get("방어 레벨 감소") == 1 and cx.own_def == (1 if want == "뺌" else 0)


# ── N사 E.G.O::흉탄 이상 [찢어진 추억]: 패시브가 턴마다 이어 준다 ──
def test_torn_memories_carry_over_to_the_next_turn(monkeypatch):
    """패시브 '휘발된 추억': 턴 종료 시 전부 제거하고 다음 턴에 제거한 수치만큼 얻음 = 그대로 이어진다 (한 턴짜리 버프로 지우면 안 된다)."""
    seen, M = [], types.ModuleType("carry")
    M.__dict__.update(vars(get(10113)))
    M.turn_start = lambda cx: seen.append((cx.turn, "시작", cx.me.get("찢어진 추억")))
    M.turn_end = lambda cx: seen.append((cx.turn, "끝", cx.me.get("찢어진 추억")))
    monkeypatch.setitem(sim.MX.MECHS, 10113, M)
    simenv.run_boss(10113, trials=3)
    pairs = [(a[2], b[2]) for a, b in zip(seen, seen[1:]) if a[1] == "끝" and b[0] == a[0] + 1]
    assert len(pairs) == 21 and any(a for a, _ in pairs) and all(a == b for a, b in pairs)
