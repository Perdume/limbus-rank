"""V2 손계산 기준 ⑥ (2026-12-18 보강): 첫 보고서의 '안 함' 아이디어를 원문 근거로 다시 보고 테스트로 만든 것.

새로 찾은 근거
- 공격 레벨 차 합 위력: story-data KR_TutorialRenewalDesc.json (게임 튜토리얼 원문)
  "또한 공격 레벨이 대상과 3 차이 날 때마다 합 위력이 1씩 증가하여 합에 유리해집니다.",
  KR_TutorialDesc0-4.json "공격 레벨의 차이에 따라 합 진행 시 유리하거나 불리해질 수 있습니다.",
  위키 limbuscompany.wiki.gg Battle "The Skill with the higher Level gains 1 Power per 3 Level difference, rounded down".
  표준 보스의 레벨은 인격 레벨과 같고(enemy_level_diff 0) 적 스킬 보정 0 이므로 차이 = 스킬 공격 레벨 보정(offense_correction).
- [마비]: KR_BattleKeywords "한 턴 동안 수치만큼 코인 위력이 0으로 고정",
  위키 Paralyze "One Stack of Paralyze is spent for each Coin, and Paralyze can be spent in Clashes and Coin flips",
  "1 Paralyze will only cause the first Clash to flip Tails", "Paralyze expires at the end of the Turn".
- 최소 피해: 위키 Damage Formula "Final damage is rounded down to the nearest integer, and cannot be less than 1",
  코인 위력 x 0.05 아래면 코인 위력 x 0.05 (예: 40 → 2).

엔진(pipeline/sim.py)은 건드리지 않는다. 규칙과 다른 곳은 strict xfail 로 두고, 지금 엔진이 실제로 하는 일은 통과 테스트로 따로 적어
xfail 이 엉뚱한 까닭으로 실패하지 않게 한다.
2026-12-21: F11 (공격 레벨 차 합 위력)을 sim.py 합 루프·score.py 합 표본에 넣어 F11 테스트는 xfail 을 떼고 통과 테스트가 됐다
(옛 엔진 동작을 고정하던 test_current_engine_clash_ignores_offense_level 은 지웠다).
"""
import functools

import pytest

import _v2_oracle as O

BOSS = (5, 3, 3)


def _lvl_bonus(oc):
    """공격 레벨 차 oc 의 합 위력 (내 쪽, 적 쪽): 3 차이마다 1, 높은 쪽만."""
    return (oc // 3, 0) if oc >= 0 else (0, (-oc) // 3)


def _cw(base, coins, sp, eb=5, ec=3, en=3):
    w, _, _ = O.clash(base, coins, O.heads(sp), eb, ec, en)
    return sum(w.values())


@functools.lru_cache(maxsize=None)
def _run_oc(oc, sp, trials=1200):
    i = O.ident([O.skill(3, [4, 4, 4], oc=oc)], hp=100000)
    with O.ctl(hooks=O.pin_sp(sp), free=0):
        return O.run(i, trials, seed=301 + oc * 7 + sp)


# ── 공격 레벨 차 합 위력 ──
# 발견 F11 (2026-12-18): 공격 레벨 차 합 위력(3 차이마다 +1, KR_TutorialRenewalDesc 원문)이 sim 합에 없었다.
# 보정 +3·+5 스킬(덱 장수 403/1194)이 합 위력 1 을 잃고, -3 스킬(12장)은 적이 1 을 못 받았다. 3 + 4x3 대 보스, 정신력 0: 규칙 0.537 / sim 0.275.
# 2026-12-21 sim.py 합 루프에 넣어 통과.
@pytest.mark.parametrize("oc,sp", [(0, 0), (2, 0), (3, 0), (5, 0), (6, 0), (-2, 0), (-3, 0), (5, 45)])
def test_offense_level_gives_clash_power(env, oc, sp):
    """규칙: 보정 oc 스킬의 합 = 기본 위력에 oc//3 을 더한 스킬(oc >= 3) 또는 적 기본 위력에 (-oc)//3 을 더한 합(oc <= -3).
    차이 2 이하는 그대로 (0, 2, -2), 6 은 +2."""
    mb, eb = _lvl_bonus(oc)
    cw = _cw(3 + mb, [4, 4, 4], sp, eb=5 + eb)
    r = _run_oc(oc, sp)
    assert abs(r["sim_clash"] - cw) <= O.tol(cw * (1 - cw), 1200 * 8, 3), (oc, sp, r["sim_clash"], cw)


@functools.lru_cache(maxsize=None)
def _run_buff(oc, mine, theirs, ss=None, trials=1200):
    """보정 oc 스킬, 턴 시작마다 자신에게 mine, 대상에게 theirs ({이름: 수치}) 를 건 정신력 0 실행. ss: sim_state 덮어쓸 값."""
    def put(cx):
        for who, d in ((cx.me, mine), (cx.tg, theirs)):
            for k, v in d:
                who.st.pop(k, None)
                who.add(k, v)
    i = O.ident([O.skill(3, [4, 4, 4], oc=oc)], hp=100000)
    with O.ctl(hooks=O.pin_sp(0, extra=put), free=0, state=dict(ss or ())):
        return O.run(i, trials, seed=503 + oc * 11 + len(mine) * 3 + len(theirs))


@pytest.mark.parametrize("oc,mine,theirs,ss,lv", [
    (0, (("공격 레벨 증가", 3),), (), (), 3),            # 자신 [공격 레벨 증가] 3 → +1
    (-3, (("공격 레벨 증가", 3),), (), (), 0),           # 보정 -3 을 버프가 메움 → 0
    (0, (), (("방어 레벨 감소", 6),), (), 0),            # 대상 [방어 레벨 감소] 는 피해에만, 합은 공격 레벨끼리 → 0
    (0, (), (("공격 레벨 감소", 3),), (), 3),            # 대상 [공격 레벨 감소] 3 → 적 공격 레벨 -3 → 내 쪽 +1
    (3, (), (), (("enemy_level_diff", 3),), 0),        # 적 레벨 3 높음 → 보정 +3 상쇄
    (0, (), (), (("enemy_level_diff", 6),), -6),       # 적 레벨 6 높음 → 적 합 위력 +2
])
def test_offense_level_buffs_in_clash(env, oc, mine, theirs, ss, lv):
    """합의 공격 레벨 차 = 스킬 보정 + 자신 [공격 레벨 증가] - (enemy_level_diff - 대상 [공격 레벨 감소]). 대상 [방어 레벨 감소]는 합에 안 들어간다."""
    mb, eb = _lvl_bonus(lv)
    cw = _cw(3 + mb, [4, 4, 4], 0, eb=5 + eb)
    r = _run_buff(oc, mine, theirs, ss)
    assert abs(r["sim_clash"] - cw) <= O.tol(cw * (1 - cw), 1200 * 8, 3), (oc, mine, theirs, ss, r["sim_clash"], cw)


def test_score_panel_offense_level_both_sides(env):
    """score 합 표본 항목의 세 번째 값(상대 스킬 보정)도 레벨 차에 들어간다: 내 보정 0 대 상대 +3 = 상대 기본 위력 +1, 내 +5 대 상대 +3 = 그대로, 내 +6 대 0 = 내 +2."""
    import json
    import os
    import score
    A = json.load(open(os.path.join(O.simenv.ROOT, "config.json"), encoding="utf-8"))["assumptions"]
    m = lambda base, oc, panel: score.skill_metrics(O.skill(base, [4, 4, 4], oc=oc), A, panel)["clash_win_sp45"]
    assert abs(m(3, 0, [(5, (3, 3, 3), 3)]) - m(3, 0, [(6, (3, 3, 3), 0)])) < 1e-12
    assert abs(m(3, 5, [(5, (3, 3, 3), 3)]) - m(3, 0, [(5, (3, 3, 3), 0)])) < 1e-12
    assert abs(m(3, 6, [(5, (3, 3, 3))]) - m(5, 0, [(5, (3, 3, 3))])) < 1e-12
    assert m(3, 0, [(5, (3, 3, 3), 3)]) < m(3, 0, [(5, (3, 3, 3), 0)]) < m(3, 3, [(5, (3, 3, 3), 0)])


def test_score_build_panel_keeps_offense_correction(env):
    """score.build_panel 항목 = (기본 위력, 코인들, 공격 레벨 보정), 보정은 그 스킬의 offense_correction."""
    import score
    pool = {}
    for i in O.simenv.ids():
        for s in i["skills"]:
            if s["def_type"] == "ATTACK" and s["can_clash"] and s["coins"]:
                pool.setdefault((s["base_power"], tuple(c["power"] if c["op"] == "ADD" else -c["power"] for c in s["coins"])), set()).add(s["offense_correction"] or 0)
    panel = score.build_panel(O.simenv.ids(), 24)
    assert len(panel) == 24 and all(len(e) == 3 for e in panel)
    assert all(e[2] in pool[(e[0], tuple(e[1]))] for e in panel), [e for e in panel if e[2] not in pool.get((e[0], tuple(e[1])), ())]


def test_level_clash_rule_matters_by_oracle():
    """규칙의 크기(손계산만): 3 + 4x3 스킬은 보정 +3 에서 합 승률이 0.275 → 0.537 (정신력 0), 1코인 4 + 7 은 0.655 → 0.784 (정신력 45)."""
    assert round(_cw(3, [4, 4, 4], 0), 3) == 0.275 and round(_cw(4, [4, 4, 4], 0), 3) == 0.537
    assert round(_cw(4, [7], 45), 3) == 0.655 and round(_cw(5, [7], 45), 3) == 0.784


# 발견 F11 (score 쪽, 2026-12-18): score.skill_metrics 의 clash_win_sp45 도 공격 레벨 차 합 위력을 넣지 않았다 (패널 적과 clash_win(base, …) 그대로).
# 2026-12-21 score.panel_clash_win 으로 넣어 통과.
def test_score_clash_win_uses_offense_level(env):
    import json
    import os
    import score
    A = json.load(open(os.path.join(O.simenv.ROOT, "config.json"), encoding="utf-8"))["assumptions"]
    panel = [(5, (3, 3, 3))]   # 보정 0 인 적 한 명 (score 패널 항목과 같은 꼴: 기본 위력, 코인 위력들)
    s0, s3 = O.skill(3, [4, 4, 4], oc=0), O.skill(3, [4, 4, 4], oc=3)
    m0, m3 = score.skill_metrics(s0, A, panel), score.skill_metrics(s3, A, panel)
    sb = O.skill(4, [4, 4, 4], oc=0)   # 규칙: 보정 +3 = 기본 위력 +1 인 스킬과 같은 합
    assert abs(m3["clash_win_sp45"] - score.skill_metrics(sb, A, panel)["clash_win_sp45"]) < 1e-9 and m3["clash_win_sp45"] != m0["clash_win_sp45"]


# ── [마비] ──
@functools.lru_cache(maxsize=None)
def clash_paralyzed(base, coins, p, eb, ec, en, para, ep=0.5, keep=False):
    """[마비] para 개가 걸린 적과의 합 승률. 합 라운드마다 적이 던지는 코인 앞에서부터 마비 1 이 코인 1 개를 0 으로 고정하고 사라진다
    (동률 재굴림도 코인을 던지므로 소모). 마비가 다 쓰이면 보통 합. keep=True 면 소모하지 않음 (지금 엔진 모형)."""
    n = len(coins)

    @functools.lru_cache(maxsize=None)
    def go(a, b, k):
        if b == 0:
            return 1.0
        if a == 0:
            return 0.0
        z = min(k, b)
        dm, dh = O.power_dist(base, coins[n - a:], p), O.power_dist(eb, [ec] * (b - z), ep)
        pw = sum(x * y for u, x in dm.items() for v, y in dh.items() if u > v)
        pl = sum(x * y for u, x in dm.items() for v, y in dh.items() if u < v)
        pt = 1 - pw - pl
        if keep:   # 소모하지 않으면 동률은 같은 상태
            return (pw * go(a, b - 1, k) + pl * go(a - 1, b, k)) / (pw + pl)
        if z == 0:   # 마비가 없으면 동률은 같은 상태
            return (pw * go(a, b - 1, 0) + pl * go(a - 1, b, 0)) / (pw + pl)
        return pw * go(a, b - 1, k - z) + pl * go(a - 1, b, k - z) + pt * go(a, b, k - z)
    return go(n, en, para)


@functools.lru_cache(maxsize=None)
def _run_para(para, trials=1200):
    def put(cx):
        cx.tg.st.pop("마비", None)
        cx.tg.add("마비", para)
    i = O.ident([O.skill(3, [4, 4, 4])], hp=100000)
    with O.ctl(hooks=O.pin_sp(0, extra=put), free=0):
        return O.run(i, trials, seed=77 + para)


@pytest.mark.parametrize("para", [1, 3])
def test_current_engine_paralysis_never_spent(env, para):
    """지금 엔진: 대상 [마비] N 이면 합 라운드마다 적 코인 N 개가 0 (std_bonus para, 소모 없음) = 마비를 소모하지 않는 합의 정확값.
    마비 3 이면 적 위력이 늘 5 (정확값 0.904), 마비 1 이면 0.539."""
    r = _run_para(para)
    cw = clash_paralyzed(3, (4, 4, 4), 0.5, 5, 3, 3, para, keep=True)
    assert abs(r["sim_clash"] - cw) <= O.tol(cw * (1 - cw), 1200 * 8, 3), (para, r["sim_clash"], cw)


@pytest.mark.xfail(strict=True, reason="발견 F12: [마비]를 합 라운드마다 다시 써서 소모하지 않는다 (sim.py 합 루프 range(max(0, en_n - sb['para']))). "
                                      "위키 Paralyze: 코인마다 1 소모, 합 라운드에서도 소모 "
                                      "(3 + 4x3 대 보스: 마비 1 규칙 0.341 / sim 0.539, 마비 3 규칙 0.522 / sim 0.904). 마비를 거는 인격 15명")
@pytest.mark.parametrize("para", [1, 3])
def test_paralysis_spent_per_coin(env, para):
    """규칙: 마비 N 은 적이 던지는 코인 N 개(합 라운드 순서대로)만 0 으로 고정하고 사라진다."""
    r = _run_para(para)
    cw = clash_paralyzed(3, (4, 4, 4), 0.5, 5, 3, 3, para)
    assert abs(r["sim_clash"] - cw) <= O.tol(cw * (1 - cw), 1200 * 8, 3), (para, r["sim_clash"], cw)


def test_paralysis_oracle_values():
    """손계산 값 고정: 마비 0 = 보통 합 0.275, 소모하는 규칙 0.341(1)·0.522(3), 소모 안 하는 엔진 모형 0.539(1)·0.904(3)."""
    p = 0.5
    assert abs(clash_paralyzed(3, (4, 4, 4), p, 5, 3, 3, 0) - _cw(3, [4, 4, 4], 0)) < 1e-12
    v1, v3 = clash_paralyzed(3, (4, 4, 4), p, 5, 3, 3, 1), clash_paralyzed(3, (4, 4, 4), p, 5, 3, 3, 3)
    assert 0.275 < v1 < v3 < 1.0
    assert [round(clash_paralyzed(3, (4, 4, 4), p, 5, 3, 3, k, keep=kp), 3) for k in (1, 3) for kp in (False, True)] == [0.341, 0.539, 0.522, 0.904]


# ── 최소 피해 ──
def _one_hit_ratio(base, oc):
    log = []

    def hit(cx, s, i, head, crit):
        log.append((cx.me.state["_hit"], cx.me.state["스킬 위력"]))
    i = O.ident([O.skill(base, [0], oc=oc, can_clash=False)], hp=10 ** 7)
    with O.ctl(hooks={**O.pin_sp(0), "coin_hit": hit}, free=0):
        O.run(i, 5, seed=5)
    return {round(d, 6) for d, pw in log}


def test_current_engine_small_damage_not_floored(env):
    """지금 엔진: 위력 1, 공격 레벨 차 -10 이면 코인 피해 1 x (1 - 10/35) = 0.714 (내림·최소 1 없음)."""
    assert _one_hit_ratio(1, -10) == {round(1 - 10 / 35, 6)}


@pytest.mark.xfail(strict=True, reason="발견 F3 보강: 최소 피해 규칙 없음. 위키 Damage Formula '내림, 1 미만 안 됨, 코인 위력 x 0.05 미만이면 코인 위력 x 0.05'. "
                                      "위력 1·레벨 차 -10: 규칙 1 / sim 0.714, 위력 40·레벨 차 -1000: 규칙 2 / sim 0.976")
@pytest.mark.parametrize("base,oc,want", [(1, -10, 1.0), (40, -1000, 2.0)])
def test_minimum_damage(env, base, oc, want):
    assert _one_hit_ratio(base, oc) == {want}
