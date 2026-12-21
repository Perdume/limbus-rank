"""V3 변형 관계: 점수 식·덱 식 (순수 함수, 2026-12-18).

시뮬(난수)이 아닌 계산식 층에서 '입력을 이렇게 바꾸면 결과는 이렇게 가야 한다'를 정확히(오차 1e-9) 본다. 손계산 값(V2)과 달리
정답 값이 없어도 두 실행 사이의 관계만으로 틀린 곳을 잡는다.

합 승률 score.clash_win (실제 인격 스킬 모양):
- 맞바꾸기: P(A가 B를 이김) + P(B가 A를 이김) = 1, 자기 자신과는 0.5
- 기본 위력 +1 이면 이길 확률이 낮아지지 않고, 상대 기본 위력 +1 이면 높아지지 않는다
- 더하기 코인만 가진 스킬은 앞면 확률이 오르면 낮아지지 않고, 빼기 코인만 가진 스킬은 높아지지 않는다
- 뒤에 위력 0 이상 코인 하나를 더 붙이면 낮아지지 않는다
- 0 아래로 내려가지 않는 두 스킬은 양쪽 기본 위력에 같은 값을 더해도 똑같다
스킬 지표 score.skill_metrics: 기본 위력 +1 (최대 위력·기대 위력 정확히 +1, 피해·합 승률 비감소), 더하기 코인 +1, 코인 피해량 +10%p,
상태이상 계수 2배(상태 피해 정확히 2배), 정신력 45 대 0.
표준 점수·기준 점수: zscores 는 양의 일차 변환·행 순서에 안 바뀌고, apply_presets 는 가중치를 같은 배수로 키워도 같다. 한 행의 값만 오르면
그 행 점수는 내려가지 않고(기준 하나면 순위도), 덱 식(synergy)의 확률·발동률·공급 값은 입력이 좋아지는 쪽으로 단조, 팀 순서에 안 바뀐다.
"""
import copy
import itertools
import json
import os
import random

import pytest

import simenv
import score as SC
import synergy as SY

EPS = 1e-9
A = json.load(open(os.path.join(simenv.ROOT, "config.json"), encoding="utf-8"))["assumptions"]


def _shapes():
    """실제 인격 공격 스킬의 (기본 위력, 코인 위력 묶음) 모양. 중복 빼고 이름 순으로 고정."""
    out = set()
    for i in simenv.ids():
        for s in i["skills"]:
            if s["def_type"] == "ATTACK" and s["can_clash"] and s["coins"]:
                out.add((s["base_power"], SC.signed(s)))
    return sorted(out)


SHAPES = _shapes()
R = random.Random(20261218)
PAIRS = [tuple(R.sample(SHAPES, 2)) for _ in range(120)]
PS = (0.05, 0.5, 0.725, 0.95)


def _cw(a, b, pa=0.725, pb=0.5):
    return SC.clash_win(a[0], a[1], pa, b[0], b[1], pb)


def test_shapes_cover_both_coin_signs():
    assert len(SHAPES) > 60
    assert any(all(x < 0 for x in c) for _, c in SHAPES) and any(all(x > 0 for x in c) for _, c in SHAPES)


def test_clash_complement():
    bad = []
    for a, b in PAIRS:
        for pa, pb in ((0.725, 0.5), (0.5, 0.5), (0.95, 0.05)):
            s = _cw(a, b, pa, pb) + _cw(b, a, pb, pa)
            if abs(s - 1) > EPS:
                bad.append((a, b, pa, pb, s))
    assert not bad, bad[:5]


def test_clash_self_is_half():
    bad = [(a, p) for a in SHAPES[::3] for p in PS if abs(_cw(a, a, p, p) - 0.5) > EPS]
    assert not bad, bad[:5]


def test_clash_monotone_own_and_enemy_base():
    bad = []
    for a, b in PAIRS:
        w = _cw(a, b)
        if _cw((a[0] + 1, a[1]), b) < w - EPS:
            bad.append(("내 기본 위력 +1", a, b))
        if _cw(a, (b[0] + 1, b[1])) > w + EPS:
            bad.append(("상대 기본 위력 +1", a, b))
    assert not bad, bad[:5]


def test_clash_monotone_heads_by_coin_sign():
    bad = []
    for a, b in PAIRS:
        if all(x >= 0 for x in a[1]):
            ws = [_cw(a, b, p) for p in PS]
            if any(y < x - EPS for x, y in zip(ws, ws[1:])):
                bad.append(("더하기 코인", a, b, ws))
        if all(x <= 0 for x in a[1]):
            ws = [_cw(a, b, p) for p in PS]
            if any(y > x + EPS for x, y in zip(ws, ws[1:])):
                bad.append(("빼기 코인", a, b, ws))
    assert not bad, bad[:5]


@pytest.mark.parametrize("extra", (0, 1, 4))
def test_clash_extra_coin_not_lower(extra):
    bad = [(a, b) for a, b in PAIRS if _cw((a[0], a[1] + (extra,)), b) < _cw(a, b) - EPS]
    assert not bad, bad[:5]


@pytest.mark.parametrize("k", (1, 3, 10))
def test_clash_shift_both_bases(k):
    """0 아래로 안 내려가는 두 스킬(기본 위력 0 이상, 코인 0 이상)은 둘 다 기본 위력 +k 여도 같은 합 결과."""
    pos = [(a, b) for a, b in PAIRS if a[0] >= 0 and b[0] >= 0 and min(a[1] + b[1]) >= 0]
    assert len(pos) > 40
    bad = [(a, b) for a, b in pos if abs(_cw((a[0] + k, a[1]), (b[0] + k, b[1])) - _cw(a, b)) > EPS]
    assert not bad, bad[:5]


@pytest.mark.parametrize("p", PS)
def test_roll_dist_mass_and_mean(p):
    for base, coins in SHAPES[::4]:
        d = SC.roll_dist(base, coins, p)
        assert abs(sum(d.values()) - 1) < EPS
        if base + sum(x for x in coins if x < 0) >= 0:   # 0 에서 자르지 않을 때만 평균이 닫힌 식
            assert abs(sum(k * v for k, v in d.items()) - (base + p * sum(coins))) < 1e-7


# ── 스킬 지표 ──
def _skills(n=60):
    out = [s for i in simenv.ids() for s in i["skills"] if s["def_type"] == "ATTACK" and s["can_clash"] and s["coins"]
           and s.get("deck_count", 0) > 0]
    return random.Random(7).sample(out, n)


SK = _skills()
PANEL = SC.build_panel(simenv.ids(), A["clash_panel_size"])


def _m(s, a=A):
    return SC.skill_metrics(copy.deepcopy(s), a, PANEL)


def _bump(s, f):
    t = copy.deepcopy(s)
    f(t)
    return t


def test_skill_base_plus_one():
    bad = []
    for s in SK:
        a, b = _m(s), _m(_bump(s, lambda t: t.__setitem__("base_power", t["base_power"] + 1)))
        if abs(b["max_power"] - a["max_power"] - 1) > EPS or abs(b["exp_power_sp45"] - a["exp_power_sp45"] - 1) > EPS:
            bad.append((s["id"], "위력 +1 아님"))
        for k in ("dmg_sp45", "dmg_sp0", "dmg_cond", "clash_win_sp45", "clash_win_sp0", "clash_win_cond"):
            if b[k] < a[k] - EPS:
                bad.append((s["id"], k, a[k], b[k]))
    assert not bad, bad[:5]


def test_skill_add_coin_plus_one():
    bad = []
    p = SC.head_chance(A["sp_high"])
    for s in SK:
        n_add = sum(1 for c in s["coins"] if c["op"] == "ADD")
        t = _bump(s, lambda t: [c.__setitem__("power", c["power"] + 1) for c in t["coins"] if c["op"] == "ADD"])
        a, b = _m(s), _m(t)
        if abs(b["exp_power_sp45"] - a["exp_power_sp45"] - p * n_add) > 1e-7:
            bad.append((s["id"], "기대 위력", a["exp_power_sp45"], b["exp_power_sp45"], n_add))
        for k in ("dmg_sp45", "dmg_cond", "clash_win_sp45", "clash_win_cond"):
            if b[k] < a[k] - EPS:
                bad.append((s["id"], k, a[k], b[k]))
    assert not bad, bad[:5]


def test_skill_coin_dmg_bonus_not_lower():
    bad = []
    for s in SK:
        t = _bump(s, lambda t: [c.__setitem__("dmg_bonus", c["dmg_bonus"] + 0.1) for c in t["coins"]])
        a, b = _m(s), _m(t)
        for k in ("dmg_sp45", "dmg_sp0", "dmg_total_sp45"):
            if b[k] < a[k] - EPS:
                bad.append((s["id"], k, a[k], b[k]))
        if a["exp_power_sp45"] != b["exp_power_sp45"] or a["clash_win_sp45"] != b["clash_win_sp45"]:
            bad.append((s["id"], "피해량이 위력·합을 바꿈"))
    assert not bad, bad[:5]


def test_skill_status_coef_linear():
    A2 = {**A, "status_damage_coef": {k: 2 * v for k, v in A["status_damage_coef"].items()}}
    bad = [(s["id"], a["status_dmg"], b["status_dmg"]) for s in SK for a, b in [(_m(s), _m(s, A2))]
           if abs(b["status_dmg"] - 2 * a["status_dmg"]) > 1e-7 or a["status"] != b["status"]]
    assert not bad, bad[:5]


def test_skill_high_sanity_helps_add_only():
    bad = []
    for s in SK:
        m = _m(s)
        if all(c["op"] == "ADD" for c in s["coins"]):
            if m["exp_power_sp45"] < m["exp_power_sp0"] - EPS or m["clash_win_sp45"] < m["clash_win_sp0"] - EPS:
                bad.append((s["id"], m["exp_power_sp0"], m["exp_power_sp45"], m["clash_win_sp0"], m["clash_win_sp45"]))
    assert not bad, bad[:5]


# ── 표준 점수·기준 점수 ──
def _rows(n=40, seed=3):
    r = random.Random(seed)
    return [{"id": i, "a": r.gauss(10, 3), "b": r.uniform(0, 1), "c": r.choice([None, r.gauss(0, 1)])} for i in range(n)]


@pytest.mark.parametrize("mul,add", [(2.0, 0.0), (0.01, 5.0), (37.0, -100.0)])
def test_zscores_affine_invariant(mul, add):
    rows = _rows()
    z = SC.zscores(rows, "a")
    z2 = SC.zscores([{**r, "a": mul * r["a"] + add} for r in rows], "a")
    assert all(abs(z[i] - z2[i]) < 1e-9 for i in z)
    zn = SC.zscores([{**r, "a": -r["a"]} for r in rows], "a")
    assert all(abs(z[i] + zn[i]) < 1e-9 for i in z)


def test_zscores_row_order_and_none():
    rows = _rows()
    z = SC.zscores(rows, "c")
    sh = rows[:]
    random.Random(1).shuffle(sh)
    z2 = SC.zscores(sh, "c")
    assert all(abs(z[i] - z2[i]) < 1e-12 for i in z)
    assert all(z[r["id"]] == 0.0 for r in rows if r["c"] is None)   # 값 없는 행은 평균(0)


PRESETS = {"one": {"weights": {"a": 1.0}}, "mix": {"weights": {"a": 0.5, "b": 0.3, "c": 0.2}},
           "bonus": {"weights": {"a": 0.6, "b": 0.4}, "bonus": ["b"]}}


def _scores(rows, presets=PRESETS):
    rows = copy.deepcopy(rows)
    SC.apply_presets(rows, presets)
    return {r["id"]: r for r in rows}


@pytest.mark.parametrize("f", (0.5, 3.0, 100.0))
def test_presets_weight_scale_invariant(f):
    rows = _rows()
    a = _scores(rows)
    b = _scores(rows, {k: {**p, "weights": {m: f * w for m, w in p["weights"].items()}} for k, p in PRESETS.items()})
    for i in a:
        for k in PRESETS:
            assert abs(a[i][f"score_{k}"] - b[i][f"score_{k}"]) < 1e-4 and a[i][f"rank_{k}"] == b[i][f"rank_{k}"]


def test_presets_one_row_better_not_worse():
    """한 행의 기준 값만 올리면 그 행의 점수는 내려가지 않고, 기준이 하나인 프리셋에서는 순위도 내려가지 않는다."""
    rows = _rows()
    a = _scores(rows)
    bad = []
    for i in range(0, 40, 3):
        for k_, d in (("a", 2.0), ("b", 0.2)):
            up = [dict(r) for r in rows]
            up[i][k_] += d
            b = _scores(up)
            for p in PRESETS:
                if b[i][f"score_{p}"] < a[i][f"score_{p}"] - 1e-4:
                    bad.append((i, k_, p, a[i][f"score_{p}"], b[i][f"score_{p}"]))
            if k_ == "a" and b[i]["rank_one"] > a[i]["rank_one"]:
                bad.append((i, "순위", a[i]["rank_one"], b[i]["rank_one"]))
    assert not bad, bad[:5]


# ── 덱 식 (synergy 순수 함수) ──
def test_resonance_prob_monotone_and_symmetric():
    r = random.Random(5)
    for _ in range(200):
        qs = [r.random() for _ in range(r.randint(1, 7))]
        n = r.randint(0, 5)
        p = SY.resonance_prob(qs, n)
        sh = qs[:]
        r.shuffle(sh)
        assert abs(SY.resonance_prob(sh, n) - p) < 1e-12
        j = r.randrange(len(qs))
        up = qs[:j] + [min(1.0, qs[j] + 0.2)] + qs[j + 1:]
        assert SY.resonance_prob(up, n) >= p - 1e-12
        assert SY.resonance_prob(qs + [r.random()], n) >= p - 1e-12      # 자리 하나 더
        assert SY.resonance_prob(qs, n + 1) <= p + 1e-12                 # 요구 수 +1


def test_owned_rate_monotone():
    for n in range(0, 12):
        for rate in (0.1, 0.5, 1.0, 1.7, 3.0):
            v = SY.owned_rate(rate, n)
            assert 0.0 <= v <= 1.0
            assert SY.owned_rate(rate + 0.3, n) >= v - 1e-12
            assert SY.owned_rate(rate, n + 1) <= v + 1e-12


def test_passive_value_monotone():
    for d in (0, 10, 30, 80):
        for pw in (0, 1, 3, 6):
            v = SY.passive_value(d, pw)
            assert SY.passive_value(d + 10, pw) >= v and SY.passive_value(d, pw + 1) >= v


def _team_q(r, n):
    sins = ("분노", "색욕", "나태", "탐식", "우울", "오만", "질투")
    return [{s: r.random() for s in r.sample(sins, 3)} for _ in range(n)]


def test_passive_rate_team_order_and_more_members():
    r = random.Random(9)
    for _ in range(100):
        tq = _team_q(r, 6)
        sin = r.choice(list(tq[0]))
        for kind in ("resonance", "owned"):
            cond = {"kind": kind, "req": [{"sin_kr": sin, "num": r.randint(1, 4)}]}
            p = SY.passive_rate(cond, tq)
            sh = tq[:]
            r.shuffle(sh)
            assert abs(SY.passive_rate(cond, sh) - p) < 1e-12
            assert SY.passive_rate(cond, tq + _team_q(r, 1)) >= p - 1e-12


def test_keyword_value_monotone_in_supply():
    r = random.Random(11)
    for _ in range(200):
        need = {k: r.random() for k in r.sample(SY.KEYWORDS, 2)}
        sup = {k: r.uniform(0, 6) for k in need}
        assumed = set(r.sample(sorted(need), r.randint(0, 2)))
        v = SY.keyword_value(need, sup, 3.0, assumed)
        k = r.choice(sorted(need))
        assert SY.keyword_value(need, {**sup, k: sup[k] + 1}, 3.0, assumed) >= v - 1e-12


def test_offer_prob_order_and_more_cards():
    ids = simenv.ids()
    for i in ids[::7]:
        sk = [s for s in i["skills"] if s.get("deck_count", 0) > 0]
        q = SY.offer_prob(sk)
        assert SY.offer_prob(list(reversed(sk))) == q
        s0 = sk[0]
        q2 = SY.offer_prob([{**s0, "deck_count": s0["deck_count"] + 1}] + sk[1:])
        assert q2[s0["sin_kr"]] >= q[s0["sin_kr"]] - 1e-12


def test_improve_never_worse_and_fixed_point():
    """편성 바꿔 보기: 목표값이 내려가지 않고, 결과에 다시 돌리면 그대로 (더 오를 데가 없어서 멈춘 것)."""
    r = random.Random(13)
    for _ in range(40):
        n = 14
        val = {i: r.gauss(0, 1) for i in range(n)}
        pair = {(a, b): r.gauss(0, 0.5) for a in range(n) for b in range(n) if a < b}
        obj = lambda t: sum(val[i] for i in t) + sum(pair[(min(a, b), max(a, b))] for a, b in itertools.combinations(t, 2))
        slots = {i: 1 for i in range(n)}
        sinners = {i: {i % 9} for i in range(n)}
        team = [0, 1, 2, 3]
        pools = [list(range(n))] * 4
        out = SY.improve(team, pools, obj, slots, sinners, max_pass=100)
        assert obj(out) >= obj(team) - 1e-12
        assert SY.improve(out, pools, obj, slots, sinners, max_pass=100) == out
        assert len({next(iter(sinners[i])) for i in out}) == 4   # 수감자는 한 명씩


# ── 덱 시너지 Context.team: 편성 순서 ──
ASSOC = ("가", "나", "다", "라")


def _ctx(seed):
    r = random.Random(seed)
    ids = list(range(1, 16))
    slots = {i: (2 if i in (14, 15) else 1) for i in ids}
    rows = {i: {"psv_dmg": r.choice([0, 10, 30]), "psv_power": r.choice([0, 1, 2]), "keywords": "/".join(r.sample(SY.KEYWORDS, 2)),
                **{f"st_{k}": r.choice([0, 0, 1, 3, 6]) for k in SY.KEYWORDS}} for i in ids}
    assoc_of = {i: [r.choice(ASSOC) + "사무소"] for i in ids}
    text_of = {i: (f"{r.choice(ASSOC)}사무소 아군 피해량 +10%" if r.random() < 0.4 else "") for i in ids}
    title_of = {i: f"인격이름{i:02d}" for i in ids}
    excl = {i: ({"전용"} if r.random() < 0.3 else set()) for i in ids}
    grp = frozenset(r.sample(ids, 6))
    links = [(r.choice(ids), r.choice(ids), None, r.choice([1, 2, 3]), "짝묶음") for _ in range(12)]
    links += [(a, None, grp, 3, "큰묶음") for a in r.sample(ids, 4)]
    sins = ("분노", "색욕", "나태", "탐식", "우울", "오만", "질투")
    skills_of = {i: [[{"sin_kr": r.choice(sins), "deck_count": c} for c in (3, 2, 1)]] for i in ids}
    passives_of = {i: [{"kind": r.choice(["resonance", "owned"]), "req": [{"sin_kr": r.choice(sins), "num": r.randint(2, 4)}]}]
                   for i in ids}
    need = {i: {k: r.choice([0, 0.1, 0.4]) for k in SY.KEYWORDS} for i in ids}
    assumed = {i: set(r.sample(SY.KEYWORDS, 1)) for i in ids}
    sets = {"큰묶음": (grp, 6), "짝묶음": (frozenset(ids), 7)}
    return SY.Context(rows, slots, assoc_of, text_of, title_of, excl, links, skills_of, passives_of, need, assumed, 0.7, sets=sets), ids, r


def _order_cases(no_text=False):
    """씨앗 12개 x 팀 6개 x 섞기 5번 중 시너지 값이 목록 순서로 달라진 경우."""
    bad = []
    for seed in range(12):
        ctx, ids, r = _ctx(seed)
        if no_text:
            ctx.mentions = {i: [] for i in ctx.mentions}
        for _ in range(6):
            team = r.sample(ids, 6)
            v = ctx.team(team)
            for _ in range(5):
                sh = team[:]
                r.shuffle(sh)
                if abs(ctx.team(sh) - v) > 1e-9:
                    bad.append((seed, team, sh, v, ctx.team(sh)))
                    break
    return bad


@pytest.mark.xfail(strict=True, reason="발견 V3-4: 소속 지목 점수(text_as)는 받는 사람 3자리 상한(GRP_MAX)을 출전 목록 앞에서부터 채우고, "
                                        "받는 사람마다 게임 시너지 표 점수와 큰 쪽만 고르므로 목록 순서가 바뀌면 합이 달라진다 "
                                        "(실제 덱 38개 중 8개, 거미집 0.79~0.85: tools/verify/v3_deck_order.py)")
def test_context_team_member_order():
    """덱 시너지 값은 출전 인원 목록의 순서와 상관없다 (같은 자리, 순서만 섞기)."""
    bad = _order_cases()
    assert not bad, f"{len(bad)}건: {bad[:3]}"


def test_context_team_order_free_without_text_mentions():
    """소속 지목(설명문)을 빼면 순서와 상관없다: 순서 의존의 출처가 소속 지목 상한 배분임을 확인 (게임 시너지 표 점수는 상한을 채워도 합이 같다)."""
    assert not _order_cases(no_text=True)


@pytest.mark.slow
@pytest.mark.xfail(strict=True, reason="발견 V3-4 (실제 덱): data/deck_picks.json 38개 중 8개 덱의 시너지가 출전 목록 순서로 달라진다")
def test_real_decks_member_order(outdir):
    """저장소 사본에서 score.py --feedback 을 돌려 실제 Context 로 덱마다 출전 순서를 섞어 본다 (약 20초)."""
    import subprocess
    import sys
    out = os.path.join(outdir, "v3_deck_order.json")
    r = subprocess.run([sys.executable, os.path.join(simenv.ROOT, "tools", "verify", "v3_deck_order.py"), "--out", out],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    summ = json.load(open(out, encoding="utf-8"))["summary"]
    assert summ["sb_dependent"] == 0 and summ["eg_dependent"] == 0   # 대기 가치·E.G.O 는 출전 순서와 상관없다 (이건 늘 맞아야 함)
    assert summ["syn_dependent"] == 0, summ
