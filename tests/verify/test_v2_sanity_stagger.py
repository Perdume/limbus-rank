"""V2 손계산 기준 ④: 정신력·패닉, 받는 피해 공식, 자신 흐트러짐을 결정적인 경로에서 손으로 센 값과 맞대기.

결정적 경로: 늘 3라운드로 이기는 W1(15 + 1), 늘 지는 L1(0 + 1)·L3(0 + 1x3), 합을 하지 않는 스킬(10 + 0, 피해 늘 10)과
코인 위력 0 인 보스(일방 공격 코인 하나가 늘 5). 보스 흐트러짐 끔, 다른 적 슬롯 일방 공격(enemy_free) 0.

게임 규칙 출처
- 정신력 증감: 인격 데이터 mentalConditionInfo + story-data KR_MentalCondition.json
  "합 승리 시 합 횟수에 비례하여 증가 (증가량: 기본 값 {0}, 2합부터 1합당 {1}%씩 증가)", 'min' 쪽은 감소, "정신력이 {2} 이상이면".
- 정신력 범위 -45~45, -45 이면 패닉(그 턴 행동 못 함), 패닉 턴 뒤 0 으로 (위키 Sanity, 튜토리얼 KR_TutorialRenewalDesc "다음 턴이 되면 … 0으로").
- 받는 피해: 위키 Damage Formula — 정적 몫 = 물리 내성 (x-1, 단 0 <= x < 1 이면 (x-1)/2) + 레벨 차 (Off-Def)/(|Off-Def|+25),
  보호·취약은 동적 몫에 더함. 흐트러지면 물리 내성 몫이 +1 / +1.5 / +2.
- 흐트러짐: 체력이 문턱에 닿으면 그 턴 나머지와 다음 턴 스킬을 못 씀, 흐트러짐+·++ 는 처음 흐트러진 그 턴 안에서만
  (위키 Combat Stagger, 튜토리얼 KR_TutorialDesc "한 턴 동안 흐트러짐 구간을 추가로 넘어갈 때마다 … 단계가 증가"),
  흐트러진 동안 넘긴 문턱은 풀린 뒤 첫 피격에 터짐 (README 'Gemini 가정 검토', 위키 Combat "hit while below an untriggered Stagger Threshold").
"""
import pytest

import _v2_oracle as O

W1, L1, L3 = (15, [1]), (0, [1]), (0, [1, 1, 1])
FLAT = {"base": 5, "coin": 0, "n": 3}


def _sp_run(shape, mental, start=0, trials=3, enemy=None):
    log = []

    def setup(cx):
        cx.me.sp = start
        log.append([])

    def ts(cx):
        log[-1].append(cx.me.sp)
    i = O.ident([O.skill(*shape)], hp=100000, mental=mental)
    with O.ctl(hooks={"setup": setup, "turn_start": ts}, free=0, enemy=enemy):
        r = O.run(i, trials)
    assert all(x == log[0] for x in log)
    return r, log[0]


def _avg(seq):
    return sum(seq) / len(seq)


WIN = "OnWinDuelAsParryingCountMultiply{}AndPlus{}Percent"


@pytest.mark.parametrize("mental,seq", [
    ({"add": [WIN.format(10, 20)]}, [0, 14, 28, 42, 45, 45, 45, 45]),                          # 기본 194명: 10 x (1 + 0.2 x 2)
    ({"add": [WIN.format(15, 20)]}, [0, 21, 42, 45, 45, 45, 45, 45]),                          # 15 기본
    ({"add": [WIN.format(10, 10) + "IfMpNotLessThan0WithEmphasis"]}, [0, 12, 24, 36, 45, 45, 45, 45]),
])
def test_sanity_gain_on_clash_win(env, mental, seq):
    """3라운드로 이긴 합: 증가량 = 기본 x (1 + 합당% x (3 - 1)), 정신력 상한 45. sim_sp = 턴 시작 정신력 평균."""
    r, got = _sp_run(W1, mental)
    assert got == seq
    assert r["sim_sp"] == _avg(seq) and r["sim_panic"] == 0


def test_sanity_gain_needs_nonnegative_when_conditioned(env):
    """"정신력이 0 이상이면" 조건: -10 에서 시작하면 합에서 이겨도 오르지 않는다."""
    r, got = _sp_run(W1, {"add": [WIN.format(10, 10) + "IfMpNotLessThan0WithEmphasis"]}, start=-10)
    assert got == [-10] * 8


def test_sanity_loss_on_clash_win_then_panic(env):
    """'min' 쪽 합 승리(1명, 데이터 ('min', OnWinDuel…10AndPlus20Percent)): 이길 때마다 14 감소 → -45 에서 턴 종료 → 다음 턴 패닉
    (행동 못 함, 정신력 0 으로). 턴 시작 정신력 0, -14, -28, -42, -45(패닉), 0, -14, -28."""
    r, got = _sp_run(W1, {"min": [WIN.format(10, 20)]})
    assert got == [0, -14, -28, -42, -45, 0, -14, -28]
    assert r["sim_panic"] == 1 / 8 and abs(r["sim_sp"] - _avg(got)) <= 0.006


@pytest.mark.parametrize("shape,seq", [(L1, [-5 * t for t in range(8)]), (L3, [-6 * t for t in range(8)])])
def test_sanity_loss_on_clash_lose(env, shape, seq):
    """합 패배 감소(7명, 'min' OnLoseDuel…5AndPlus10Percent): 1라운드로 지면 5, 3라운드로 지면 5 x 1.2 = 6."""
    r, got = _sp_run(shape, {"min": ["OnLoseDuelAsParryingCountMultiply5AndPlus10Percent"]}, enemy=FLAT)
    assert got == seq


def test_panic_alternates(env):
    """합에서 질 때마다 정신력 -50 (→ -45 에서 멈춤): 턴 종료 -45 → 다음 턴 패닉(행동 없음, 끝나면 0) → 다시 짐 …
    8턴 중 패닉 4턴: sim_panic 0.5, 턴 시작 정신력 0, -45, 0, -45 … → 평균 -22.5."""
    r, got = _sp_run(L1, {"min": ["OnLoseDuelAsParryingCountMultiply50AndPlus0Percent"]}, enemy=FLAT)
    assert got == [0, -45] * 4 and r["sim_panic"] == 0.5 and r["sim_sp"] == -22.5


def _taken(resist=(1, 1, 1), dc=0, turn=None, thr=(), hp=100000, trials=3):
    """합을 하지 않는 스킬(10 + 0): 매 턴 보스 코인 3개(하나에 5)를 일방으로 맞고 10 피해로 공격. 턴 시작 체력 기록."""
    log = []

    def setup(cx):
        log.append([])

    def ts(cx):
        log[-1].append(round(cx.me.hp, 6))
        if turn:
            turn(cx)
    i = O.ident([O.skill(10, [0], can_clash=False)], resist=resist, dc=dc, thr=thr, hp=hp)
    with O.ctl(hooks={"setup": setup, "turn_start": ts}, free=0, enemy=FLAT):
        r = O.run(i, trials)
    assert all(x == log[0] for x in log)
    return r, log[0]


@pytest.mark.parametrize("resist,dc,per_hit", [((1, 1, 1), 0, 5.0), ((2, 2, 2), -5, 5 * (2 + 5 / 30)), ((1, 1, 1), 4, 5 * (1 - 4 / 29))])
def test_incoming_damage_resist_plus_level(env, resist, dc, per_hit):
    """받는 피해 = 위력 x (물리 내성 + 레벨 차 몫), 레벨 차 = 적 공격 레벨 - 내 방어 레벨 = -방어 보정 (enemy_level_diff 0).
    턴당 코인 3개 → sim_taken = 3 x 코인 피해."""
    r, _ = _taken(resist, dc)
    assert abs(r["sim_taken"] - 3 * per_hit) <= 0.006


def test_incoming_damage_defense_up(env):
    """[방어 레벨 증가] 5 → 레벨 차 -5 → 5 x (1 - 5/30) 씩 (KR_BattleKeywords "방어 레벨이 수치에 비례하여 증가")."""
    r, _ = _taken(turn=lambda cx: cx.me.add("방어 레벨 증가", 5))
    assert abs(r["sim_taken"] - 15 * (1 - 5 / 30)) <= 0.006


@pytest.mark.parametrize("frag,prot,mult", [(3, 0, 1.3), (0, 3, 0.7), (12, 0, 2.0)])
def test_incoming_fragile_or_protection_alone(env, frag, prot, mult):
    """자신 [취약]·[보호] 하나만: 받는 피해 x (1 ± 0.1 x 수치), 최대 10."""
    def t(cx):
        if frag:
            cx.me.add("취약", frag)
        if prot:
            cx.me.add("보호", prot)
    r, _ = _taken(turn=t)
    assert abs(r["sim_taken"] - 15 * mult) <= 0.006


@pytest.mark.xfail(strict=True, reason="발견: 받는 피해에서 [취약]과 [보호]를 곱함 (sim.py enemy_hits: (1+0.1F)(1-0.1P)). "
                                      "위키는 둘 다 동적 몫이라 더함: 취약 3 + 보호 3 이면 x1.0 이어야 하는데 x0.91")
def test_incoming_fragile_and_protection_are_summed(env):
    """[취약] 3 과 [보호] 3 이 같이 있으면 동적 몫 +0.3 - 0.3 = 0 → 코인 하나 5 (위키 Damage Formula, 나가는 피해는 sim 도 더함)."""
    r, _ = _taken(turn=lambda cx: (cx.me.add("취약", 3), cx.me.add("보호", 3)))
    assert abs(r["sim_taken"] - 15.0) <= 0.006


@pytest.mark.xfail(strict=True, reason="발견: 1 미만 물리 내성을 그대로 곱함 (sim.py enemy_hits rr_ = 내성). 위키 Damage Formula 는 0 <= x < 1 이면 "
                                      "(x-1)/2: 모든 인격이 가진 x0.5 내성이 실제로는 x0.75 (받는 피해 1/3 적게 잡힘)")
def test_incoming_resist_below_one_is_halved(env):
    """물리 내성 0.5 (데이터상 199명 모두 한 속성이 0.5): 정적 몫 (0.5 - 1)/2 = -0.25 → 코인 하나 3.75, 턴당 11.25."""
    r, _ = _taken(resist=(0.5, 0.5, 0.5))
    assert abs(r["sim_taken"] - 11.25) <= 0.006


def _oracle_stagger(hp, thr, turns=8, base=5.0, act_if_staggered=True):
    """문서 규칙대로 센 자신 체력 경로 (합을 못 하는 스킬, 매 턴 적 코인 3개를 먼저 맞음).
    돌려줌: (턴 시작 체력 목록, 받은 피해 합, 흐트러짐 단계가 오른 횟수, 공격한 턴 수). act_if_staggered=False 면
    그 턴에 흐트러진 뒤에는 공격하지 않는다 (README "그 턴과 다음 턴 행동하지 못하고")."""
    h, left, stg, until, t0 = float(hp), sorted(thr, reverse=True), 0, -1, None
    starts, taken, events, acts = [], 0.0, 0, 0
    bon = {1: 2.0, 2: 2.5, 3: 3.0}
    for t in range(turns):
        if until < t:
            stg = 0
        starts.append(round(h, 6))
        idle = stg > 0
        for _ in range(3):
            x = base * (bon[stg] if stg else 1.0)
            h -= x
            taken += x
            p = 100 * h / hp
            hit = [q for q in left if p <= q]
            if hit and (not stg or t0 == t):
                left = [q for q in left if q not in hit]
                if not stg:
                    t0 = t
                stg, until = min(3, stg + len(hit)), t + 1
                events += 1
        if not idle and (act_if_staggered or not stg):
            acts += 1
    return starts, taken, events, acts


@pytest.mark.parametrize("thr", [(85, 75), (90, 88)])
def test_self_stagger_path(env, thr):
    """체력 200, 코인 하나 5 (2.5%):
    (85, 75): 2턴째 85% 에서 흐트러짐 → 3턴째 행동 못 하고 x2 로 맞으며 75% 를 넘김(남겨 둠) → 4턴째 첫 피격에 터짐 → 5턴째 행동 못 함.
    (90, 88): 2턴째 90% 에서 흐트러짐, 같은 턴 다음 코인(x2)으로 88% 를 넘겨 흐트러짐+ → 마지막 코인과 3턴째는 x2.5.
    턴 시작 체력·받은 피해·흐트러짐 횟수가 손으로 센 경로와 같다 (흐트러짐+ 로 오른 것도 sim_staggered 에 1 번으로 셈)."""
    r, starts = _taken(thr=thr, hp=200)
    o_starts, o_taken, o_ev, _ = _oracle_stagger(200, thr)
    assert starts == o_starts
    assert abs(r["sim_taken"] - o_taken / 8) <= 0.006 and r["sim_staggered"] == o_ev


@pytest.mark.xfail(strict=True, reason="발견: 이번 턴에 흐트러진 뒤에도 공격함 (sim.py: 합 못 하는 스킬은 enemy_hits 로 먼저 맞고 흐트러져도 "
                                      "won=True 라 그대로 공격; 파괴 불가 코인 합 패배 공격도 같음). README·위키 \"그 턴 나머지 스킬을 못 씀\". "
                                      "덱 스킬 중 합 불가 1개(10917 오트쿠튀르:: 수선실 로쟈 '르투슈')")
def test_no_attack_after_self_stagger_in_same_turn(env):
    """(85, 75) 경로: 공격 가능한 턴은 1·6·7·8번째 턴(0, 5, 6, 7)뿐 — 2·4번째(1, 3)는 적 코인에 먼저 맞아 그 턴에 흐트러지고,
    3·5번째(2, 4)는 흐트러진 다음 턴 → 직접 피해 10 x 4 / 8 = 5.0 (sim 은 7.5)."""
    r, _ = _taken(thr=(85, 75), hp=200)
    _, _, _, acts = _oracle_stagger(200, (85, 75), act_if_staggered=False)
    assert acts == 4 and r["sim_dmg"] == 10 * acts / 8


def test_boss_stagger_model_with_zero_damage(env):
    """보스 흐트러짐 모형 (README '팀 자원' 보스 흐트러짐, sim_state boss_hp_end 0.1·boss_stagger_gap 40):
    내 피해가 0 이면 보스 체력은 팀원 몫만 턴당 P_B x 5/6 (P_B = 90%/7턴 = 12.86%) → 10.71% 씩 깎인다.
    문턱 40%·80% 는 4번째 턴(3)과 8번째 턴(7) 안에서 넘는다 → 판당 흐트러짐 정확히 2번, 4번째 턴에 넘겼으면(시작이든 끝이든)
    5번째 턴(4)은 늘 흐트러진 채로 시작, 1~3·6·7번째 턴(0, 1, 2, 5, 6)은 늘 흐트러지지 않음."""
    log = []

    def setup(cx):
        log.append([])

    def ts(cx):
        log[-1].append(cx.tg.state.get("흐트러짐", 0))
    i = O.ident([O.skill(0, [0])], hp=10 ** 7)
    with O.ctl(no_boss_stagger=False, hooks={"setup": setup, "turn_start": ts}, free=0):
        r = O.run(i, 200, seed=2)
    assert r["sim_boss_stg"] == 2.0 and r["sim_dmg"] == 0.0 and r["sim_thr"] == 0.0
    assert all(x[4] == 1 and not any(x[t] for t in (0, 1, 2, 5, 6)) for x in log)


@pytest.mark.xfail(strict=True, reason="발견: 패닉 턴 '시작'에 정신력을 0 으로 되돌림 (sim.py `if panic: panic, me.sp = False, 0`). 그 턴에 받은 정신력 감소"
                                      "(자기 [침잠] 등)가 다음 턴으로 넘어감: 게임은 패닉 턴 동안 -45, 그 '다음' 턴에 0 (위키 Sanity, 튜토리얼). 기대 0 인데 -15")
def test_panic_turn_keeps_minus45_then_resets(env):
    """합에서 질 때마다 -50(패닉 유도) + 자신 [침잠] 5·횟수 99 (맞을 때마다 정신력 5 감소). 패닉 턴에도 적 코인 3개에 맞는다.
    게임: 패닉 턴 동안 정신력 -45 (더 내려가지 않음), 다음 턴 시작에 0 → 턴 시작 정신력 0, -45, 0, -45, …
    sim: 패닉 턴 시작에 0 으로 되돌린 뒤 그 턴 침잠 3번으로 -15 → 다음 턴 -15 에서 시작."""
    log = []

    def setup(cx):
        log.append([])
        cx.me.add("Sinking", 5, 99)

    def ts(cx):
        log[-1].append(cx.me.sp)
    i = O.ident([O.skill(*L1)], hp=10 ** 6, mental={"min": ["OnLoseDuelAsParryingCountMultiply50AndPlus0Percent"]})
    with O.ctl(hooks={"setup": setup, "turn_start": ts}, free=0, enemy=FLAT):
        O.run(i, 3)
    assert log[0] == [0, -45] * 4, log[0]
