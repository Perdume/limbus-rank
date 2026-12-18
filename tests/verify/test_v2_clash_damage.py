"""V2 손계산 기준 ①: 합 승률·턴당 피해·덱 순환을 닫힌 식과 맞대기.

맨 스킬만 가진 합성 인격을 통제한 조건(보스 흐트러짐 끔, 정신력 고정, 자기 흐트러짐 문턱 없음)에서 돌리면
턴마다 같은 분포를 따르는 시행이 된다. 그 평균을 _v2_oracle 의 정확한 계산과 비교하고,
허용 오차는 정확한 분산에서 낸 표준오차의 4.5배(+ sim.json 반올림 몫)로 둔다.

게임 규칙 출처
- 앞면 확률 = 50 + 정신력 (%), 정신력 -45~45: 위키 limbuscompany.wiki.gg Sanity, README '지표 계산 방식'.
- 합: 위력이 낮은 쪽이 코인 1개를 잃고 다시 합, 동률은 재굴림: 위키 Combat, README '지표 계산 방식'("코인 파괴와 재굴림").
- 공격: 남은 코인을 다시 던지고 코인마다 그때까지 누적된 위력으로 피해 (README '지표 계산 방식' "코인마다 그 시점까지 누적된 위력의 합").
- 표준 적: 보통 보스 5 + 3x3, 강한 적 8 + 4x3, 앞면 50% (sim.ENEMIES, README '전투 시뮬레이션 1단계').
"""
import functools
import itertools
import zlib

import pytest

import _v2_oracle as O

ENEMY = {"boss": (5, 3, 3), "strong": (8, 4, 3)}
SHAPES = {"1코인": (4, [7]), "3코인": (3, [4, 4, 4]), "보스와 같은 꼴": (5, [3, 3, 3]), "빼기 코인": (20, [-5, -5]), "5코인": (6, [2, 2, 2, 2, 2])}
DEFAULT = [("3코인", 0, "boss"), ("5코인", -40, "boss"), ("1코인", 45, "strong"), ("빼기 코인", 0, "strong")]
GRID = [(s, sp, e) for s in SHAPES for sp in (0, 45, -40) for e in ENEMY]


@functools.lru_cache(maxsize=None)
def _run(shape, sp, enemy, trials):
    base, coins = SHAPES[shape]
    i = O.ident([O.skill(base, coins)])
    with O.ctl(hooks=O.pin_sp(sp)):
        r = O.sim.run_identity(i, {}, enemy, O.simenv.defs(), seed=zlib.crc32(f"{shape}|{sp}|{enemy}".encode()) % 10007, trials=trials)
    return r


def _check(shape, sp, enemy, trials):
    base, coins = SHAPES[shape]
    eb, ec, en = ENEMY[enemy]
    p = O.heads(sp)
    r = _run(shape, sp, enemy, trials)
    n = trials * 8
    mean, var, cw = O.turn_damage(base, coins, p, eb, ec, en)
    assert r["sim_boss_stg"] == 0 and r["sim_staggered"] == 0 and r["sim_panic"] == 0, "통제 실패: 매 턴이 같은 분포가 아님"
    assert abs(r["sim_clash"] - cw) <= O.tol(cw * (1 - cw), n, 3), (shape, sp, enemy, r["sim_clash"], cw)
    assert abs(r["sim_dmg"] - mean) <= O.tol(var, n), (shape, sp, enemy, r["sim_dmg"], mean)
    assert r["sim_kw"] == 0.0


@pytest.mark.parametrize("shape,sp,enemy", DEFAULT)
def test_clash_and_turn_damage_match_closed_form(env, shape, sp, enemy):
    """합 승률(sim_clash)과 턴당 직접 피해(sim_dmg)가 정확한 흡수 확률·공격 분포 계산과 표준오차 안에서 같다.
    빼기 코인 스킬(20 - 5x2)은 코인을 잃을수록 위력이 오르므로 보스에게는 지지 않는다(정확한 값 1.0)."""
    _check(shape, sp, enemy, 1000)


@pytest.mark.slow
@pytest.mark.parametrize("shape,sp,enemy", GRID)
def test_clash_and_turn_damage_grid(env, shape, sp, enemy):
    """위와 같은 비교를 모양 5 x 정신력 3 x 적 2 전부, 시행 3000번으로."""
    _check(shape, sp, enemy, 3000)


@pytest.mark.parametrize("shape", list(SHAPES))
def test_oracle_equals_score_clash_win(env, shape):
    """차이 검증: score.py 의 정확한 합 승률(clash_win, "코인 파괴와 재굴림을 정확히 계산")과 이 트랙의 독립 계산이 소수 9자리까지 같다.
    두 모형이 같은 규칙(진 쪽이 앞 코인 1개, 동률 재굴림)을 쓰므로 같아야 한다. score 는 위력을 0 에서 자르지만
    표준 적 위력이 늘 5 이상이라 결과가 같다."""
    import score
    base, coins = SHAPES[shape]
    for sp in (-45, -40, 0, 20, 45):
        p = O.heads(sp)
        for eb, ec, en in ENEMY.values():
            w, _, _ = O.clash(base, coins, p, eb, ec, en)
            assert abs(sum(w.values()) - score.clash_win(base, tuple(coins), p, eb, (ec,) * en, 0.5)) < 1e-9


def _deck_skills():
    import simenv
    out = {}
    for i in simenv.ids():
        for s in i["skills"]:
            if s.get("deck_count", 0) > 0 and s["coins"] and s["def_type"] == "ATTACK" and s["can_clash"]:
                v = tuple(c["power"] if c["op"] == "ADD" else -c["power"] for c in s["coins"])
                out.setdefault((s["base_power"], v), (i["id"], i["title_kr"], i["sinner_kr"], s["name_kr"]))
    return out


def test_tie_cap_is_negligible(env):
    """sim 의 합은 30라운드(guard)에서 끊고, 그때 내 코인이 남아 있으면 이긴 것으로 센다(동률이 끝없이 이어지는 경우).
    실제 덱 스킬 전부 x 정신력 -45~45 x 두 적에서 한 라운드 동률 확률의 최댓값 q 를 구해 q^30 이 1e-9 아래임을 확인한다
    (상한이 결과를 바꿀 일이 없음). 출처: README '지표 계산 방식' "동률은 재굴림"."""
    qmax = 0.0
    for (base, coins) in _deck_skills():
        n = len(coins)
        for sp in (-45, 0, 45):
            p = O.heads(sp)
            for eb, ec, en in ENEMY.values():
                for a in range(1, n + 1):
                    dm = O.power_dist(base, list(coins[n - a:]), p)
                    for b in range(1, en + 1):
                        dh = O.power_dist(eb, [ec] * b, 0.5)
                        qmax = max(qmax, sum(x * dh.get(u, 0.0) for u, x in dm.items()))
    assert qmax ** 30 < 1e-9, qmax


@pytest.mark.slow
def test_real_skill_shapes_clash(env, outdir):
    """실제 덱 스킬 모양(기본 위력, 코인) 전부를 맨 스킬로 만들어 정신력 45 로 보스와 합: sim_clash 가 정확한 값과 표준오차 안.
    결과 표: <outdir>/v2_real_shapes.tsv"""
    rows, bad = [], []
    for k, ((base, coins), who) in enumerate(sorted(_deck_skills().items())):
        i = O.ident([O.skill(base, list(coins))])
        with O.ctl(hooks=O.pin_sp(45)):
            r = O.run(i, 600, seed=k)
        w, _, _ = O.clash(base, list(coins), 0.95, 5, 3, 3)
        cw = sum(w.values())
        t = O.tol(cw * (1 - cw), 600 * 8, 3)
        rows.append((who[0], who[2], who[1], who[3], base, coins, r["sim_clash"], round(cw, 4)))
        if abs(r["sim_clash"] - cw) > t:
            bad.append(rows[-1])
    with open(f"{outdir}/v2_real_shapes.tsv", "w", encoding="utf-8") as f:
        f.write("id\t수감자\t인격\t스킬\t기본\t코인\tsim_clash\t정확\n")
        for x in rows:
            f.write("\t".join(map(str, x)) + "\n")
    assert not bad, bad[:5]


@pytest.mark.parametrize("sp", [0, 45])
def test_onesided_damage_equals_score_formula(env, sp):
    """차이 검증: 합을 하지 않는 스킬(can_clash=False)은 매 턴 모든 코인으로 일방 공격한다. 그 턴당 피해(sim_dmg)가
    score.skill_metrics 의 기대 피해(dmg_sp45 / dmg_sp0: "코인마다 그 시점까지 누적된 위력의 합")와 표준오차 안에서 같다."""
    import score
    base, coins = 3, [4, 4, 4]
    s = O.skill(base, coins, can_clash=False)
    i = O.ident([s], hp=100000)
    with O.ctl(hooks=O.pin_sp(sp)):
        r = O.run(i, 800, seed=11 + sp)
    m = score.skill_metrics(s, O.sim._assume(), None)
    exact, var = O.onesided(base, coins, O.heads(sp))
    assert abs(m[f"dmg_sp{sp}"] - exact) < 1e-9
    assert abs(r["sim_dmg"] - exact) <= O.tol(var, 800 * 8), (r["sim_dmg"], exact)
    assert r["sim_clash"] is None


def _score_vs_exact():
    """identities.json 에 저장된 dmg_sp45_nr 과 정확한 기대 피해의 차이 {(id, 스킬): 정확 - score}."""
    import simenv
    off = {}
    p = O.heads(45)
    for i in simenv.ids():
        for s in i["skills"]:
            if not s["coins"] or s["def_type"] != "ATTACK" or "metrics" not in s:
                continue
            if set(s.get("skill_scripts") or []) & {"DealNoTarget", "ChangeAttackDamageToZero"}:
                continue   # 적에게 적중하지 않는 스킬 (score NOHIT)
            v = [c["power"] if c["op"] == "ADD" else -c["power"] for c in s["coins"]]
            exact = 0.0
            for hs in itertools.product((0, 1), repeat=len(v)):
                pr, pw, d = 1.0, s["base_power"], 0.0
                for c, h, co in zip(v, hs, s["coins"]):
                    pr *= p if h else 1 - p
                    pw += c if h else 0
                    d += max(0, pw) * (1 + co["dmg_bonus"])
                exact += pr * d
            got = s["metrics"]["dmg_sp45_nr"]
            if abs(got - exact) > 1e-6:
                off[(i["id"], s["name_kr"])] = round(exact - got, 3)
    return off


NEG_MIN = {"진창다지기", "퍼져라!", "자멸적 정화"}   # 빼기 코인 최소 위력 < 0 (10705 두 개, 11005)


def test_score_expected_damage_vs_exact_for_real_skills(env):
    """차이 검증: identities.json 의 스킬 지표 dmg_sp45_nr(재사용 제외 기대 피해, 정신력 45)과 정확한 기대 피해
    E[sum max(0, 누적 위력)] x (1 + 코인 피해량) 이 실제 공격 스킬 전부에서 같다 (빼기 코인 최소 위력 < 0 인 3개 제외, 아래 xfail)."""
    off = _score_vs_exact()
    assert set(k[1] for k in off) <= NEG_MIN, off


@pytest.mark.xfail(strict=True, reason="발견: score.skill_metrics 가 코인 위력을 max(0, 기대 위력)으로 잘라 기대 피해를 낮게 냄 "
                                      "(Jensen, 빼기 코인 최소 위력 < 0: 10705 진창다지기 -0.23, 퍼져라! -0.62, 11005 자멸적 정화 -0.94)")
def test_score_expected_damage_negative_coin_skills(env):
    """빼기 코인 스킬의 기대 피해는 코인마다 E[max(0, 누적 위력)] 이어야 한다 (게임: 위력은 0 아래로 가지 않음, 피해는 코인마다).
    score.py skill_metrics: pw = max(0.0, base + run), run = 앞면 확률 x 코인 위력의 누적 → max(0, E[X]) <= E[max(0, X)]."""
    off = _score_vs_exact()
    assert not off, off


def test_deck_cycle_usage(env):
    """덱 순환(스킬 1·2·3 을 3·2·1장 섞어 2장 공개, 등급 높은 것 사용, 남은 1장은 다음 턴에 남음)의 턴별 사용 확률이
    정확한 열거(_v2_oracle.deck_usage)와 표준오차 안에서 같다. 출처: README '전투 시뮬레이션 1단계' "덱 순환".
    참고: 8턴 합계 기대 사용은 3:2:1(score.py 회전 지표 가중)과 다르다 — 높은 등급을 먼저 쓰기 때문 (보고서 v2 참조)."""
    sk = [O.skill(15, [1], tier=t, deck=d) for t, d in ((1, 3), (2, 2), (3, 1))]
    i = O.ident(sk)
    log = []
    hooks = {"setup": lambda cx: log.append([]), "skill_use": lambda cx, s: log[-1].append(s["tier"])}
    trials = 1500
    with O.ctl(hooks=hooks):
        O.run(i, trials, seed=5)
    exact = O.deck_usage({1: 3, 2: 2, 3: 1})
    assert len(log) == trials and all(len(x) == 8 for x in log)
    for t in range(8):
        for tier in (1, 2, 3):
            q = exact[t][tier]
            got = sum(1 for x in log if x[t] == tier) / trials
            assert abs(got - q) <= O.ZS * (q * (1 - q) / trials) ** 0.5 + 1e-9, (t, tier, got, q)
    tot = {k: sum(exact[t][k] for t in range(8)) for k in (1, 2, 3)}
    # 8턴 동안 등급 3 은 평균 tot[3] 번 (3:2:1 몫이면 8/6 = 1.333)
    assert tot[3] > 8 / 6 and tot[1] < 8 * 3 / 6


@pytest.mark.parametrize("sp", [-45, -20, 0, 30, 45])
def test_heads_probability_follows_sanity(env, sp):
    """코인 앞면 확률 = 50% + 정신력% (위키 Sanity "H = 50 + SP", README '지표 계산 방식'). 합을 하지 않는 3코인 스킬로
    정신력을 고정하고 공격 코인의 앞면 비율을 이항 표준오차 안에서 확인."""
    flips = []

    def hit(cx, s, i, head, crit):
        flips.append(head)
    i = O.ident([O.skill(3, [4, 4, 4], can_clash=False)], hp=100000)
    with O.ctl(hooks={**O.pin_sp(sp), "coin_hit": hit}, free=0):
        O.run(i, 150, seed=40 + sp)
    p = O.heads(sp)
    # 정신력 -45 고정이면 턴 종료마다 패닉이라 한 턴 걸러 행동한다 (코인 수 절반)
    assert len(flips) == 150 * 8 * 3 // (2 if sp == -45 else 1)
    assert abs(sum(flips) / len(flips) - p) <= O.ZS * (p * (1 - p) / len(flips)) ** 0.5


@pytest.mark.parametrize("unb,want", [((0, 1, 2), 3.0), ((), 0.0)])
def test_unbreakable_coins_attack_with_power_one_after_losing(env, unb, want):
    """파괴 불가 코인 (KR_BattleKeywords SuperCoin "합 패배 시 코인이 파괴되지 않음 / 피격 후 해당 코인으로 공격함 /
    합 패배 시 파괴되지 않은 코인은 코인 위력이 1이 됨"): 0 + 4x3 스킬이 위력 20 고정 보스에게 늘 지면, 코인 위력 1 로 3번 공격
    → 앞면 50% 에서 기대 피해 0.5 + 1 + 1.5 = 3.0. 파괴 불가가 아니면 공격하지 않음(0)."""
    i = O.ident([O.skill(0, [4, 4, 4], unb=unb)], hp=10 ** 7)
    with O.ctl(hooks=O.pin_sp(0), free=0, enemy={"base": 20, "coin": 0, "n": 3}):
        r = O.run(i, 600, seed=9)
    _, var = O.onesided(0, [1, 1, 1], 0.5)
    assert r["sim_clash"] == 0.0
    assert abs(r["sim_dmg"] - want) <= O.tol(var if unb else 0.0, 600 * 8)


@pytest.mark.parametrize("cut", [2, 5])
def test_enemy_power_reduction_shifts_clash(env, cut):
    """대상 [공격 위력 감소] N: "한 턴 동안 공격 스킬의 최종 위력이 수치만큼 감소" (KR_BattleKeywords) → 보스 합 위력이 N 낮아짐.
    sim 합 승률 = 기본 위력 5 - N 인 적과의 정확한 합 승률."""
    i = O.ident([O.skill(3, [4, 4, 4])])
    with O.ctl(hooks=O.pin_sp(0, extra=lambda cx: cx.tg.add("공격 위력 감소", cut))):
        r = O.run(i, 800, seed=21 + cut)
    w, _, _ = O.clash(3, [4, 4, 4], 0.5, 5 - cut, 3, 3)
    cw = sum(w.values())
    assert abs(r["sim_clash"] - cw) <= O.tol(cw * (1 - cw), 800 * 8, 3), (r["sim_clash"], cw)
