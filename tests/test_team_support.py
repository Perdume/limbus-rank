"""2026-12-23 지원 기준의 팀 기여 (사용자 카드 "둘 다 시험 계산": 지원을 실제 팀 기여로 재기).

시뮬이 재는 세 몫: 대상에게 쌓아 준 상태 횟수 (횟수 1 = 키워드가 한 번 더 발동 = 위력 15 피해, 진동은 폭발 환산 절반),
대상이 받는 피해를 늘려 팀원이 더 넣는 직접 피해, 팀원이 발동시키는 고유 효과 (cx.sup). 기대값은 손으로 계산했다."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
import _v2_oracle as O  # noqa: E402
import simenv  # noqa: E402

sim = O.sim
FX = sim.tg_state_fx(simenv.defs())
MIX = {"탐식": 0.25, "우울": 0.2, "나태": 0.1, "참격": 0.5, "관통": 0.3, "타격": 0.2}


# ── 상태 횟수 장부 ──
def test_status_counts_are_credited_when_they_arrive():
    u = sim.Unit({}, is_tg=True)
    u.given = dict.fromkeys(sim.KW5, 0)
    u.add("Burst", 3, 2)
    u.add("Burst", 2)                      # 위력만 더함
    u.add("Burst", 0, 1, nxt=True)         # 다음 턴에 부여: 아직 세지 않는다
    assert u.given["Burst"] == 2
    u.add("Burst", *u.next.pop("Burst"))   # 다음 턴이 와서 합쳐진다
    assert u.given["Burst"] == 3
    u.add("방어 레벨 감소", 4)
    assert sum(u.given.values()) == 3


# ── 대상 상태가 팀원의 피해를 늘리는 비율 ──
def taken(**st):
    tg = sim.Unit({}, is_tg=True)
    for k, v in st.items():
        k = k.replace("_", " ")
        tg.st[k] = list(v) if isinstance(v, tuple) else [v, 1]
    return round(sim.team_taken(tg, FX, MIX), 4)


def test_vulnerable_adds_10_percent_a_stack_up_to_10():
    assert taken(취약=3) == 0.3 and taken(취약=14) == 1.0


def test_sin_and_type_vulnerable_count_by_deck_share():
    assert taken(탐식_취약=2) == 0.05        # 0.2 x 탐식 스킬 비중 0.25
    assert taken(참격_취약=2) == 0.1         # 0.2 x 참격 0.5


def test_resistance_down_counts_by_deck_share():
    assert taken(나태_내성_약화=1) == 0.01   # 내성 +0.1 x 나태 0.1


def test_defense_down_uses_the_level_formula():
    assert taken(방어_레벨_감소=5) == round(5 / 30, 4)                    # 1 + 5/(5+25)
    assert taken(취약=3, 방어_레벨_감소=5) == round(1.3 * 35 / 30 - 1, 4)


def test_special_statuses_that_lower_defense():
    """정적 데이터 DefAdderByStack: [흑염] 1당 -1, [진동 - 붕괴] 진동 위력 4당 -1 (버림)."""
    assert taken(흑염=7) == round(7 / 32, 4)
    tg = sim.Unit({}, is_tg=True)
    tg.st.update({"진동 - 붕괴": [1, 1], "Vibration": [13, 3]})
    assert round(sim.team_taken(tg, FX, MIX), 4) == round(3 / 28, 4)
    assert sim.team_taken(tg, FX, MIX, skip={"진동 - 붕괴"}) == 0          # 스크립트가 [방어 레벨 감소]로 옮겨 적는 인격


def test_defense_down_written_only_for_my_own_skill_is_left_out():
    """마탄 오티스(11107)·쐐기 싱클레어(11017)는 자기 스킬 동안만 [방어 레벨 감소]를 얹는다: 합에서 져 남아 있어도 팀원 몫에 겹쳐 세지 않는다."""
    tg = sim.Unit({}, is_tg=True)
    tg.st.update({"흑염": [3, 1], "방어 레벨 감소": [5, 1]})
    assert round(sim.team_taken(tg, FX, MIX, own=3), 4) == round(5 / 30, 4)
    for iid, st in ((11107, {"흑염": [3, 1]}), (11017, {"진동 - 붕괴": [1, 1], "Vibration": [12, 3]})):
        M, me, tg = sim.MX.get(iid), sim.Unit({}), sim.Unit({}, is_tg=True)
        cx = sim.MX.Ctx(me, tg, __import__("random").Random(1))
        tg.st.update(st)
        M.setup(cx)
        s1 = simenv.by_id()[iid]["skills"][0]
        M.skill_use(cx, s1)
        assert cx.own_def == 3 == tg.get("방어 레벨 감소")
        M.attack_end(cx, s1)
        assert cx.own_def == 0 == tg.get("방어 레벨 감소")


def test_unique_statuses_from_definitions():
    assert taken(셰우트의_균열=10) == 0.03   # 수치 1당 나태·우울 스킬 +1%: 10% x (0.1 + 0.2)
    assert taken(파쇄흔=1) == 0.045          # 탐식·우울 스킬 +10%
    assert taken(파주=1) == 0.1              # 파열·호흡 인격에게 +10%: 같은 키워드 덱
    assert taken(악당_표식=1) == 0           # 돈키호테에게만
    assert taken(잔영=1) == 0                # 거미집의 검 료슈의 스킬에만


def test_association_statuses_count_the_mates_who_can_be_there(monkeypatch):
    """[지령 대상] 검지 소속에게 +10%: 검지 인격이 있는 수감자가 3명이면 팀원 5명 중 2명까지. [복수 대상] 은 중지 소속에게 수치 1당 +2%.
    소속 인격을 다 모은 편성(full)에서. 쓸만한 아군·혼자 기준은 tests/test_team_modes.py."""
    monkeypatch.setenv("LIMBUS_TEAM", "full")
    monkeypatch.setitem(sim.ASSOC_N, "검지", 3)
    monkeypatch.setitem(sim.ASSOC_N, "중지", 6)
    assert taken(지령_대상=1) == 0.04
    assert taken(복수_대상=10) == 0.2


# ── 한 전투에서 재는 값 ──
@pytest.fixture
def fight(monkeypatch):
    monkeypatch.setattr(sim, "TEAM_DMG", [60.0, 40.0])

    def go(kws=(), **hooks):
        i = O.ident([O.skill(4, [4, 4], tier=1, deck=3), O.skill(5, [4, 4], tier=2, deck=2), O.skill(6, [4, 4], tier=3, deck=1)])
        i["keywords_kr"] = list(kws)
        with O.ctl(hooks=hooks):
            return O.run(i, trials=50)
    return go


def test_counts_given_per_turn(fight):
    def start(cx):
        cx.tg.add("Burst", 2, 3)

    def tremor(cx):
        cx.tg.add("Vibration", 2, 3)

    def end(cx):
        cx.tg.add("Sinking", 1, 4, nxt=True)
    assert fight()["sim_sup_cnt"] == 0
    assert fight(turn_start=start)["sim_sup_cnt"] == 3
    assert fight(turn_start=tremor)["sim_sup_cnt"] == 1.5     # 진동 위력은 절반으로 환산
    assert fight(turn_end=end)["sim_sup_cnt"] == 3.5          # 8턴 중 7턴에 도착


@pytest.mark.parametrize("assoc", [False, True], ids=["키워드 덱 공급", "소속 아군 공급"])
def test_team_supply_is_not_my_contribution(fight, monkeypatch, assoc):
    """팀원이 대상에게 쌓는 키워드는 내 몫이 아니다. 공급 표는 둘: 키워드 덱(기프트 시뮬·키워드 의존도), 소속 아군(인격 순위, 2026-12-12)."""
    iid = O.ident([O.skill(4, [4], tier=1, deck=3)])["id"]
    monkeypatch.setattr(sim, "ASSOC", {"on": assoc, "sup": {iid: {"Burst": [4.0, 3.0]}}, "neg": {}, "ally": {}})
    monkeypatch.setitem(sim.TEAM_KW_SUPPLY_BY, "Burst", (4, 3))
    seen = []
    o = fight(kws=["파열"], turn_start=lambda cx: seen.append(cx.tg.get("Burst", True)))
    assert max(seen) >= 3 and o["sim_sup_cnt"] == 0


def test_vulnerable_helps_the_mates_who_hit_after_it(fight):
    """취약 2 = 팀원 피해 +20%. 턴 시작에 걸면 5명 모두, 내 공격이 끝날 때 걸면 나보다 늦은 팀원만."""
    slow = []

    def late(cx, skill):
        cx.tg.add("취약", 2)
        slow.append(cx.team["n"] - cx.me.state["먼저 치는 팀원"])
    assert fight(turn_start=lambda cx: cx.tg.add("취약", 2))["sim_sup_dmg"] == 40.0     # 5 x 40 x 0.2
    o = fight(attack_end=late)
    assert 0 < sum(slow) < 5 * 400 and o["sim_sup_dmg"] == pytest.approx(sum(slow) * 8 / 400, abs=0.011)


def test_effects_set_off_by_mates_and_the_total(fight):
    def start(cx):
        cx.sup += 7
        cx.tg.add("Burst", 1, 2)
        cx.tg.add("취약", 1)
    o = fight(turn_start=start)
    assert o["sim_sup_fx"] == 7 and o["sim_sup_dmg"] == 20 and o["sim_sup"] == 15 * 2 + 20 + 7


def test_scripts_see_team_averages_and_damage_so_far(fight):
    seen = {}

    def end(cx):
        seen.update(cx.team, total=cx.total())
    o = fight(turn_end=end)
    assert (seen["n"], seen["hit"], seen["dir"]) == (5, 60.0, 40.0) and seen["coins"] == sim._assume()["sim_state"]["team_coins"]
    assert o["sim_total"] > 0 and round(seen["total"] / 400, 2) == o["sim_total"]   # 시행을 이어 쌓이므로 마지막 값 = 50시행 x 8턴의 합


# ── 지원 기준에 섞기 ──
def sync_scale(sup, adj=(0, 0, 0), unparsed=(0, 0, 0)):
    """인격 셋이 다른 점은 팀 기여·직접 읽은 지원 보정·못 읽은 조건 비율뿐인 craft_sync 채점 (score.py 와 같은 식)."""
    import craft_sync
    parts = {k: 0 for p in craft_sync.PARTS.values() for k in p}
    parts.update({"st_" + k: 0 for k in craft_sync.KWS}, keywords="파열")
    rows = {i: dict(parts, adj_sup=adj[i]) for i in range(3)}
    sim_ = {i: {"sim_dmg": 1, "sim_kwv": 1, "sim_clash": 1, "sim_clash_strong": 1, "sim_unparsed": unparsed[i]} for i in range(3)}
    for i, v in enumerate(sup):
        if v is not None:
            sim_[i]["sim_sup"] = v
    cfg = {"presets": {"holistic": {"weights": {"c_support": 1.0}}}, "assumptions": {"sim_weight": 0.4}}
    out = craft_sync.Scale(cfg).run(rows, sim_, fit=True)
    return [round(out[i]["c_support"], 4) for i in range(3)]


def test_support_mixes_the_measured_team_contribution():
    """팀 기여 0·0·30: 평균 10, 표준편차 14.142 -> z 는 -0.7071·-0.7071·1.4142. 비중 0.4 로 섞는다."""
    assert sync_scale((0, 0, 30)) == [0, 0, 0.5657]                               # 0.4 x 1.4142
    assert sync_scale((0, 0, 30), adj=(0, 0, 1)) == [0, 0, 1.1657]                # 0.6 x 1 + 0.4 x 1.4142
    assert sync_scale((0, 0, 30), unparsed=(0, 0, 0.5)) == [0, 0, 0.2828]         # 못 읽은 조건 절반이면 비중 0.2


def test_support_never_loses_points_for_a_below_average_half():
    """지원은 가산 기준이라 어느 쪽이든 평균보다 낮은 몫은 0 으로 본다 (2026-12-23)."""
    assert sync_scale((0, 0, 30), adj=(0, 0, -1)) == [0, 0, 0.5657]               # 설명문에 아군 줄이 없다고 잰 팀 기여를 깎지 않는다
    assert sync_scale((0, 0, 30), adj=(1, 0, 0)) == [0.6, 0, 0.5657]              # 시뮬이 못 재는 도움(회복·아군 강화)이 많은 인격을 깎지 않는다


def test_support_keeps_the_formula_when_nothing_was_measured():
    """팀 기여를 재기 전에 만든 sim.json 이면 지원은 계산식 그대로."""
    assert sync_scale((None, None, None), adj=(1, 0, 0)) == [1, 0, 0]
