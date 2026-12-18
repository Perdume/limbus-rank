"""V2 손계산 기준 ②: 코인 한 번의 피해 배율을 게임 피해 공식과 맞대기.

메커니즘 훅 coin_hit 으로 코인마다 sim 이 낸 피해(me.state["_hit"])와 그 코인의 위력(me.state["스킬 위력"])을 받아 비율을 본다.
맨 스킬이라 그 밖의 배율이 없으므로, 비율 = (정적 배율) x (동적 배율) 이 손으로 정확히 나온다.

게임 규칙 출처
- 위키 limbuscompany.wiki.gg Damage Formula (2026-12-18 사본):
  최종 피해 = 코인 위력 x (1 + 정적 몫 합) x (1 + 동적 몫 합), 정적 몫 = 내성(x-1) + 레벨 차 (Off-Def)/(|Off-Def|+25) + 치명타 0.2
  + 합 횟수 x 0.03 …, 흐트러진 적의 물리 내성 몫은 +1 / +1.5 / +2, 동적 몫 = 피해량 증가·취약(각 10%/1, 최대 100%) 등을 더함,
  "Final damage is rounded down to the nearest integer".
- story-data KR_BattleKeywords: 피해량 증가 "스킬로 가하는 피해가 수치에 비례하여 증가 (최대 10)", 취약 "받는 피해가 … 증가 (최대 10)",
  호흡 "적중 시 효과 위력에 비례한 확률로 치명타 피해를 입힘 / 턴 종료 시, 치명타 발동 후 횟수 1 감소".
- README '전투 시뮬레이션 1단계': 피해 = 위력 x (1 + 공격 레벨 / (|공격 레벨| + 25)) x (1 + 피해량 증가) · 크리티컬(호흡) 1.2배.
"""
import pytest

import _v2_oracle as O

W1 = (15, [1])          # 보스(5 + 3x3, 최대 14)에게 늘 이기는 1코인: 합 3라운드, 공격 코인 1개
W3 = (15, [1, 1, 1])    # 늘 이기는 3코인


def _hits(skill_kw=None, shape=W1, trials=60, seed=1, turn=None, stagger=False, sp=0):
    """코인 적중마다 (턴, 피해, 위력, 보스 흐트러짐 표시, 치명타, 합 횟수)."""
    log = []

    def setup(cx):
        cx.me.sp = sp

    def ts(cx):
        cx.me.sp = sp
        if turn:
            turn(cx)

    def hit(cx, s, i, head, crit):
        log.append({"t": cx.turn, "d": cx.me.state["_hit"], "pw": cx.me.state["스킬 위력"], "stg": cx.tg.state.get("흐트러짐", 0),
                    "crit": crit, "rounds": cx.me.state.get("합 횟수", 0)})
    i = O.ident([O.skill(*shape, **(skill_kw or {}))], hp=100000)
    with O.ctl(no_boss_stagger=not stagger, hooks={"setup": setup, "turn_start": ts, "coin_hit": hit}, free=0):
        O.run(i, trials, seed=seed)
    return [h for h in log if h["pw"] > 0]


def _ratios(hs):
    return {round(h["d"] / h["pw"], 6) for h in hs}


@pytest.mark.parametrize("oc", [5, 1, -3])
def test_offense_level_factor(env, oc):
    """스킬 공격 레벨 보정(offense_correction) oc 에서 코인 피해 / 위력 = 1 + oc/(|oc|+25) (표준 보스 방어 레벨 = 인격 레벨, enemy_level_diff 0)."""
    hs = _hits({"oc": oc})
    assert hs and _ratios(hs) == {round(1 + oc / (abs(oc) + 25), 6)}


@pytest.mark.parametrize("me_up,tg_frag,want", [(3, 0, 1.3), (15, 0, 2.0), (0, 3, 1.3), (3, 3, 1.6), (12, 12, 3.0)])
def test_damage_up_and_fragile_are_summed_and_capped(env, me_up, tg_frag, want):
    """[피해량 증가](자신)·[취약](대상)은 각 10%/1, 최대 10, 서로 곱하지 않고 더한다 (위키 Damage Formula 동적 몫, KR_BattleKeywords "최대 10")."""
    def t(cx):
        if me_up:
            cx.me.add("피해량 증가", me_up)
        if tg_frag:
            cx.tg.add("취약", tg_frag)
    hs = _hits(turn=t)
    assert _ratios(hs) == {round(want, 6)}


def test_level_times_dynamic(env):
    """정적 몫(레벨 차)과 동적 몫(피해량 증가 + 취약)은 곱한다: (1 + 5/30) x (1 + 0.3 + 0.3)."""
    hs = _hits({"oc": 5}, turn=lambda cx: (cx.me.add("피해량 증가", 3), cx.tg.add("취약", 3)))
    assert _ratios(hs) == {round((1 + 5 / 30) * 1.6, 6)}


def test_crit_always_with_poise_20(env):
    """[호흡] 위력 20 → 치명타 확률 100% (위력 x 5%), 치명타 피해 +20% (위키 base crit 20%): 피해 / 위력 = 1.2."""
    def t(cx):
        cx.me.st["Breath"] = [20, 99]
    hs = _hits(turn=t)
    assert all(h["crit"] for h in hs) and _ratios(hs) == {1.2}


def test_crit_rate_half_with_poise_10(env):
    """[호흡] 위력 10 → 치명타 확률 50%: 치명타 비율이 이항 표준오차 안, 치명타 코인만 1.2배."""
    def t(cx):
        cx.me.st["Breath"] = [10, 99]
    hs = _hits(turn=t, shape=W3, trials=300)
    k = sum(h["crit"] for h in hs)
    assert abs(k / len(hs) - 0.5) <= O.ZS * (0.25 / len(hs)) ** 0.5
    assert _ratios([h for h in hs if h["crit"]]) == {1.2} and _ratios([h for h in hs if not h["crit"]]) == {1.0}


@pytest.mark.parametrize("shape,seq", [(W1, [5, 3, 1, 0, 0, 0, 0, 0]), (W3, [5, 1, 0, 0, 0, 0, 0, 0])])
def test_poise_count_bookkeeping(env, shape, seq):
    """[호흡] 횟수: 치명타가 날 때마다 1, 턴 종료 시 1 감소 (KR_BattleKeywords "턴 종료 시, 치명타 발동 후 횟수 1 감소").
    위력 20·횟수 5 로 시작: 1코인이면 턴마다 치명타 1 + 턴 종료 1 → 5, 3, 1, 0. 3코인이면 첫 턴 치명타 3 + 1 → 1, 다음 턴 치명타 1 → 0."""
    log = []

    def setup(cx):
        log.append([])
        cx.me.add("Breath", 20, 5)

    def ts(cx):
        log[-1].append(cx.me.get("Breath", True))
    i = O.ident([O.skill(*shape)])
    with O.ctl(hooks={"setup": setup, "turn_start": ts}):
        O.run(i, 3)
    assert all(x == seq for x in log), log


def _stagger_hits(breath=False):
    def t(cx):
        if breath:
            cx.me.st["Breath"] = [20, 99]
    return _hits(turn=t, shape=W3, trials=400, stagger=True, seed=7)


def test_boss_stagger_multiplier(env):
    """흐트러진 보스: 물리 내성 몫이 +1 / +1.5 / +2 (x2, x2.5, x3, 위키 Damage Formula·Combat Stagger). 레벨 차 0, 치명타 없음이면
    피해 / 위력 ∈ {2, 2.5, 3}, 흐트러지지 않은 턴은 1."""
    hs = _stagger_hits()
    st = [h for h in hs if h["stg"]]
    assert len(st) > 50, "보스가 흐트러진 턴이 너무 적음"
    assert _ratios(st) <= {2.0, 2.5, 3.0} and 2.0 in _ratios(st)
    assert _ratios([h for h in hs if not h["stg"]]) == {1.0}


def test_staggered_boss_does_not_clash_or_attack(env):
    """흐트러진 보스는 그 턴 합·공격을 하지 않는다 (README '팀 자원' 보스 흐트러짐, 위키 Stagger "can't use Skills").
    늘 이기는 스킬로: 흐트러진 턴에는 합 승리 표시(cx.won)와 피격(cx.hurt)이 없고, 아닌 턴에는 늘 합 승리."""
    log = []

    def te(cx):
        log.append((cx.tg.state.get("흐트러짐", 0), cx.won, cx.hurt))
    i = O.ident([O.skill(*W3)], hp=100000)
    with O.ctl(no_boss_stagger=False, hooks={"turn_end": te}, free=0.35):
        O.run(i, 200, seed=3)
    st = [x for x in log if x[0]]
    assert st and all(not w and not h for _, w, h in st)
    assert all(w for s, w, _ in log if not s)


@pytest.mark.xfail(strict=True, reason="발견: 치명타 배율을 레벨 배율에 곱함 (sim.py strike: d = 위력 x lvlf x (1+동적) x 1.2). "
                                      "위키 Damage Formula 는 치명타 0.2 를 레벨 차와 같은 정적 몫에 더함: oc +5 에서 1.3667 이어야 하는데 1.4")
def test_crit_is_static_additive_with_level(env):
    """공격 레벨 +5, 치명타 100%: 정적 몫 = 5/30 + 0.2 → 피해 / 위력 = 1.3667 (위키). sim 은 (1 + 5/30) x 1.2 = 1.4."""
    def t(cx):
        cx.me.st["Breath"] = [20, 99]
    hs = _hits({"oc": 5}, turn=t)
    assert _ratios(hs) == {round(1 + 5 / 30 + 0.2, 6)}


@pytest.mark.xfail(strict=True, reason="발견: 흐트러진 보스에 치명타를 곱함 (sim.py strike: (1+STG) x 1.2 = 2.4/3.0/3.6). "
                                      "위키 정적 몫 더하기면 2.2/2.7/3.2 (치명타 흐트러짐 타격이 약 9% 크게 잡힘)")
def test_crit_is_static_additive_with_stagger(env):
    """흐트러진 보스 + 치명타 100%: 정적 몫 = 흐트러짐(+1/+1.5/+2) + 치명타 0.2 → 피해 / 위력 ∈ {2.2, 2.7, 3.2} (위키)."""
    hs = [h for h in _stagger_hits(breath=True) if h["stg"]]
    assert hs and _ratios(hs) <= {2.2, 2.7, 3.2}


@pytest.mark.xfail(strict=True, reason="발견: 합 횟수 정적 몫(+3%/합) 없음. 위키 Damage Formula \"Each clash count will increase the modifier by +0.03\". "
                                      "늘 3합으로 이기는 스킬의 공격이 1.09 배여야 하는데 sim 은 1.0")
def test_clash_count_static_bonus(env):
    """합 횟수 정적 몫: 합을 3번 하고 이긴 공격의 코인 피해 / 위력 = 1 + 3 x 0.03 (위키). sim 은 이 몫이 없다."""
    hs = _hits()
    assert {h["rounds"] for h in hs} == {3}
    assert _ratios(hs) == {1.09}


@pytest.mark.xfail(strict=True, reason="발견: 코인 피해를 내림하지 않음 (sim.py strike 의 d 는 실수). 위키 \"Final damage is rounded down\". "
                                      "코인마다 평균 약 0.5 를 더 센다 (레벨 차 +1, 위력 15 → 15.58, 게임 15)")
def test_damage_rounded_down(env):
    """코인 피해는 정수로 내림 (위키 Damage Formula). 공격 레벨 +1 이면 1 + 1/26 배라 정수가 아닌 피해가 나온다."""
    hs = _hits({"oc": 1})
    assert all(h["d"] == int(h["d"]) for h in hs), sorted({h["d"] for h in hs})[:3]


@pytest.mark.parametrize("who,name", [("me", "공격 레벨 증가"), ("tg", "방어 레벨 감소")])
def test_level_buffs_add_to_level_difference(env, who, name):
    """자신 [공격 레벨 증가] 5 또는 대상 [방어 레벨 감소] 5 → 레벨 차 +5 → 피해 / 위력 = 1 + 5/30 (위키 레벨 차 공식)."""
    hs = _hits(turn=lambda cx: (cx.me if who == "me" else cx.tg).add(name, 5))
    assert _ratios(hs) == {round(1 + 5 / 30, 6)}


@pytest.mark.xfail(strict=True, reason="발견(잠재): sim_state.enemy_level_diff 가 받는 피해(DL_IN)에만 쓰이고 주는 피해 레벨 차(lvl = 스킬 보정)에는 안 쓰임. "
                                      "config 주석 '적 레벨 = 인격 레벨 + enemy_level_diff' 와 어긋남. 지금 값 0 이라 결과 영향 없음")
def test_enemy_level_diff_applies_to_outgoing(env):
    """적 레벨이 5 높으면(enemy_level_diff 5) 내 공격의 레벨 차는 0 - 5 → 피해 / 위력 = 1 - 5/30. sim 은 1.0 그대로."""
    log = []

    def hit(cx, s, i, head, crit):
        log.append(cx.me.state["_hit"] / cx.me.state["스킬 위력"])
    i = O.ident([O.skill(*W1)], hp=100000)
    with O.ctl(hooks={"coin_hit": hit}, free=0, state={"enemy_level_diff": 5}):
        O.run(i, 20)
    assert {round(x, 6) for x in log} == {round(1 - 5 / 30, 6)}
