"""V2 손계산 기준 ③: 키워드 7종의 발동·감소를 통제한 상태에서 손으로 센 값과 맞대기.

훅 setup 으로 시행 시작 때 상태를 직접 걸고(대상·자신), 턴 시작마다 장부를 적어 본다. 스킬은 보스(5 + 3x3, 최대 14)에게
늘 3라운드로 이기는 W1(15 + 1)·W3(15 + 1x3) 과, 늘 1라운드로 지는 L1(0 + 1) 이라 결과가 결정적이다.
보스 흐트러짐 끔, 다른 적 슬롯의 일방 공격(enemy_free) 0, 팀원 키워드 공급 없음(키워드 없는 합성 인격).

게임 규칙 출처: story-data KR_BattleKeywords.json (아래 따옴표), README '전투 시뮬레이션 1단계'·'팀 자원' Gemini 가정 검증 표.
- 화상: "턴 종료 시, 효과 위력만큼 고정 체력 피해를 받음 / 턴 종료 후 횟수 1 감소"
- 출혈: "공격 스킬의 코인 판정 시, 효과 위력만큼 고정 체력 피해를 받음 / 공격 스킬의 코인 판정 후 횟수 1 감소"
  (README: 합 1회 진행마다·공격 코인마다 발동, 위키 Bleed)
- 파열: "공격 스킬로 피격 시, 효과 위력만큼 고정 체력 피해를 받음 / 피격 후 횟수 1 감소"
- 침잠: "공격 스킬로 피격 시, 효과 위력만큼 고정 정신력 피해 (정신력이 없는 대상에게는 우울 속성 피해) / 피격 후 횟수 1 감소"
- 진동: "… / 턴 종료 후 횟수 1 감소", 충전: "횟수를 최대 20까지 얻을 수 있음. 턴 종료 시 횟수 1 감소", 호흡은 test_v2_damage_formula.
"""
import pytest

import _v2_oracle as O

W1, W3, L1 = (15, [1]), (15, [1, 1, 1]), (0, [1])
FLAT = {"base": 5, "coin": 0, "n": 3}   # 코인 위력 0 인 보스: 일방 공격 코인 하나가 늘 5


def _book(shape, start, read, trials=3, enemy=None, hp=100000):
    """start(cx): 시행 시작 때 상태 걸기. read(cx): 턴 시작마다 적을 값. 돌려줌: (시뮬 결과, 시행마다 [턴별 값])."""
    log = []

    def setup(cx):
        log.append([])
        start(cx)

    def ts(cx):
        log[-1].append(read(cx))
    i = O.ident([O.skill(*shape)], hp=hp)
    with O.ctl(hooks={"setup": setup, "turn_start": ts}, free=0, enemy=enemy):
        r = O.run(i, trials)
    assert all(x == log[0] for x in log), "결정적이어야 함"
    return r, log[0]


def _st(u, k):
    v = u.st.get(k)
    return tuple(v) if v else (0, 0)


def test_burn_on_target(env):
    """대상 [화상] 4·횟수 3: 턴 종료마다 4 피해, 횟수 1 감소 → 3턴 12 피해 → 턴당 키워드 피해 12/8 = 1.5."""
    r, seq = _book(W1, lambda cx: cx.tg.add("Combustion", 4, 3), lambda cx: _st(cx.tg, "Combustion"))
    assert seq == [(4, 3), (4, 2), (4, 1)] + [(0, 0)] * 5
    assert r["sim_kw"] == 1.5


def test_rupture_on_target_per_coin_hit(env):
    """대상 [파열] 3·횟수 5, 코인 3개 공격: 적중 코인마다 3 피해·횟수 1 감소 → 첫 턴 3번, 둘째 턴 2번 = 15 → 1.875."""
    r, seq = _book(W3, lambda cx: cx.tg.add("Burst", 3, 5), lambda cx: _st(cx.tg, "Burst"))
    assert seq[:3] == [(3, 5), (3, 2), (0, 0)]
    assert abs(r["sim_kw"] - 15 / 8) <= 0.006


def test_sinking_on_target_is_damage(env):
    """대상 [침잠] 2·횟수 4 (표준 보스는 정신력 없음 → 피해, 사용자 결정 2026-12-07): 적중마다 2 → 4번 = 8 → 1.0."""
    r, seq = _book(W3, lambda cx: cx.tg.add("Sinking", 2, 4), lambda cx: _st(cx.tg, "Sinking"))
    assert seq[:3] == [(2, 4), (2, 1), (0, 0)]
    assert r["sim_kw"] == 1.0


@pytest.mark.parametrize("shape,per_turn", [(W1, 3), (L1, 4)])
def test_bleed_on_target_per_clash_round_and_enemy_coin(env, shape, per_turn):
    """대상 [출혈] 2·횟수 99: 대상이 합 라운드마다, 합에서 이긴 뒤 남은 코인으로 공격할 때 코인마다 발동.
    늘 3라운드로 이기면 턴당 3번, 1라운드로 지면 1 + 남은 적 코인 3 = 4번 → 턴당 출혈 피해 2 x 3 = 6 / 2 x 4 = 8."""
    r, seq = _book(shape, lambda cx: cx.tg.add("Laceration", 2, 99), lambda cx: _st(cx.tg, "Laceration")[1], enemy=FLAT if shape is L1 else None)
    assert seq == [99 - per_turn * t for t in range(8)]
    assert r["sim_bleed"] == 2 * per_turn and r["sim_kw"] == 2 * per_turn


def test_bleed_count_runs_out(env):
    """대상 [출혈] 2·횟수 10, 턴당 3번 발동: 10번만 터지고 사라짐 → 20 / 8 = 2.5."""
    r, seq = _book(W1, lambda cx: cx.tg.add("Laceration", 2, 10), lambda cx: _st(cx.tg, "Laceration"))
    assert seq[:5] == [(2, 10), (2, 7), (2, 4), (2, 1), (0, 0)]
    assert r["sim_bleed"] == 2.5


def test_tremor_count_decays_without_damage(env):
    """대상 [진동] 5·횟수 3: 진동 폭발이 없으면 피해 없이 턴 종료마다 횟수 1 감소."""
    r, seq = _book(W1, lambda cx: cx.tg.add("Vibration", 5, 3), lambda cx: _st(cx.tg, "Vibration"))
    assert seq == [(5, 3), (5, 2), (5, 1)] + [(0, 0)] * 5
    assert r["sim_kw"] == 0.0


def test_charge_count_decay_and_cap(env):
    """자신 [충전] 5·횟수 3: 턴 종료마다 횟수 1 감소, 위력은 횟수 0 이 되어도 남는다(데이터 destroyableOnZero false, README 표).
    횟수 상한 20 ("횟수를 최대 20까지 얻을 수 있음")."""
    r, seq = _book(W1, lambda cx: cx.me.add("Charge", 5, 3), lambda cx: _st(cx.me, "Charge"))
    assert seq == [(5, 3), (5, 2), (5, 1)] + [(5, 0)] * 5
    r, seq = _book(W1, lambda cx: cx.me.add("Charge", 0, 30), lambda cx: _st(cx.me, "Charge"))
    assert seq[0] == (0, 20)


def test_keyword_caps_99(env):
    """기본 키워드 위력·횟수 상한 99 (게임 상한, sim.TEAM_KW_CAP 주석)."""
    r, seq = _book(W1, lambda cx: cx.tg.add("Combustion", 150, 150), lambda cx: _st(cx.tg, "Combustion"))
    assert seq[0] == (99, 99)


def test_self_burn_is_hp_damage(env):
    """자신 [화상] 4·횟수 3: 턴 종료마다 자기 체력 4 → 받은 피해 12 / 8 = 1.5 (늘 이겨서 적에게 맞지 않음)."""
    r, _ = _book(W1, lambda cx: cx.me.add("Combustion", 4, 3), lambda cx: cx.me.hp)
    assert r["sim_taken"] == 1.5


def test_self_rupture_and_sinking_when_hit(env):
    """자신 [파열] 2·횟수 4: 적 코인에 맞을 때마다 2 피해 (늘 1라운드로 져서 턴마다 코인 3개, 하나에 5) → (15 x 8 + 8) / 8 = 16.
    자신 [침잠] 5·횟수 2: 맞을 때마다 정신력 5 감소 → 첫 턴에 -10, 평균 정신력(턴 시작) -70/8."""
    r, _ = _book(L1, lambda cx: cx.me.add("Burst", 2, 4), lambda cx: 0, enemy=FLAT)
    assert r["sim_taken"] == 16.0
    r, seq = _book(L1, lambda cx: cx.me.add("Sinking", 5, 2), lambda cx: cx.me.sp, enemy=FLAT)
    assert seq == [0] + [-10] * 7 and r["sim_sp"] == -8.75


@pytest.mark.xfail(strict=True, reason="발견: 자기 [출혈]은 공격 코인에서만 발동하고 합 라운드에서는 발동하지 않음 (sim.py strike 만 lose_hp). "
                                      "대상 출혈은 합 라운드마다 발동시키는 규칙(README, sim bleed_n = guard + …)과 어긋남: 3합 + 1코인이면 턴당 4 감소여야 하는데 1")
def test_self_bleed_triggers_on_clash_rounds(env):
    """자신 [출혈] 1·횟수 50, 늘 3라운드로 이기는 1코인 스킬: 합 라운드 3번 + 공격 코인 1번 = 턴마다 횟수 4 감소
    (KR_BattleKeywords "공격 스킬의 코인 판정 시", 대상 출혈에 sim 이 쓰는 규칙과 같게)."""
    r, seq = _book(W1, lambda cx: cx.me.add("Laceration", 1, 50), lambda cx: _st(cx.me, "Laceration")[1])
    assert seq[:3] == [50, 46, 42], seq
