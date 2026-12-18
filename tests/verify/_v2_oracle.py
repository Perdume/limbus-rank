"""V2 손계산 기준 공용 도구 (2026-12-18, 검증 트랙 V2 "손계산 기준").

- 합성 인격: 설명문·패시브·부여가 없는 맨 스킬만 가진 인격 (data/identities.json 항목과 같은 꼴).
- 통제 실행: 보스 흐트러짐 끄기(문턱 간격을 아주 크게), 적 코인·일방 공격 확률 바꾸기, 정신력 고정,
  메커니즘 훅(pipeline/mech 의 훅 이름 그대로)으로 시행 중 장부를 읽고 쓰기. 바꾼 전역은 끝나면 모두 되돌린다.
- 독립 계산: 합(코인 하나씩 잃기, 동률 재굴림)의 흡수 확률, 공격 피해의 정확한 분포, 덱 순환 기대 사용 횟수.
  게임 규칙(위키 Combat·Damage Formula, story-data KR_BattleKeywords·KR_MentalCondition)을 그대로 옮긴 것이고 sim.py·score.py 코드를 쓰지 않는다.
"""
import contextlib
import copy
import itertools
import math
import types

import simenv

sim = simenv.sim
FAKE_ID = 99990001
ZS = 4.5   # 허용 오차 = ZS x 표본 표준오차 (양쪽 p ≈ 7e-6). 시드가 정해져 있어 결과는 늘 같다


def skill(base, coins, tier=1, deck=3, slot=None, sid=None, can_clash=True, oc=0, unb=(), atk="SLASH"):
    """맨 공격 스킬. coins 는 부호 있는 코인 위력 목록 (음수 = 빼기 코인). unb: 파괴 불가 코인 번호."""
    sid = sid if sid is not None else tier
    kr = {"SLASH": "참격", "PENETRATE": "관통", "HIT": "타격"}[atk]
    return {"id": 99000000 + sid, "name_kr": f"합성{sid}", "name_en": "", "text_id": None, "hidden_ui": False, "skill_type": "SKILL",
            "tier": tier, "min_uptie": 1, "sin": "AZURE", "sin_kr": "우울", "atk_type": atk, "atk_type_kr": kr,
            "def_type": "ATTACK", "def_type_kr": "공격", "base_power": base,
            "coins": [{"op": "ADD" if c >= 0 else "SUB", "power": abs(c), "cond_power": 0.0, "cond_dmg": 0.0, "unbreakable": j in unb,
                       "dmg_bonus": 0.0, "scripts": [], "desc_kr": []} for j, c in enumerate(coins)],
            "coin_count": len(coins), "offense_correction": oc, "atk_weight": 1, "sp_cost": 0, "can_clash": can_clash, "skill_scripts": [],
            "cond": {"coin": 0.0, "final": 0.0, "clash": 0.0, "base": 0.0, "dmg": 0.0}, "buffs": [], "keywords": [], "keywords_kr": [],
            "desc_kr": "", "desc_en": "", "deck_count": deck, "slot": slot or f"S{tier}"}


def ident(skills, resist=(1, 1, 1), dc=0, hp=None, thr=(), mental=None, iid=FAKE_ID):
    """맨 인격. mental=None 이면 정신력 증감 규칙 없음 (정신력이 움직이지 않음). hp: 최대 체력 (레벨 65 기준)."""
    i = copy.deepcopy(simenv.by_id()[10101])
    i.update(id=iid, title_kr="합성", skills=skills, extra_skills=[], defense_skills=[], passives=[], support_passives=[],
             init_buffs=[], init_zero=[], keywords=[], keywords_kr=[], associations=[], associations_kr=[],
             stagger_thresholds=list(thr), resist={"SLASH": resist[0], "PENETRATE": resist[1], "HIT": resist[2]},
             def_correction=dc, mental=mental or {"add": ["NONE"]})
    if hp is not None:
        i.update(hp_base=hp, hp_per_level=0)
    return i


@contextlib.contextmanager
def ctl(no_boss_stagger=True, free=None, enemy=None, hooks=None, state=None, iid=FAKE_ID):
    """통제 실행. enemy: {"base", "coin", "n"} 로 표준 보스 바꾸기. hooks: 메커니즘 훅 dict. state: sim_state 덮어쓸 값."""
    sim._assume()
    old_ss, old_en, old_m = sim._A["sim_state"], dict(sim.ENEMIES["boss"]), sim.MX.MECHS.get(iid)
    ss = dict(old_ss)
    if no_boss_stagger:
        ss["boss_stagger_gap"] = 1e9   # 보스 흐트러짐 문턱이 영영 안 옴
    if free is not None:
        ss["enemy_free"] = free
    ss.update(state or {})
    sim._A["sim_state"] = ss
    if enemy:
        sim.ENEMIES["boss"] = dict(enemy)
    if hooks:
        sim.MX.MECHS[iid] = types.SimpleNamespace(**hooks)
    try:
        yield
    finally:
        sim._A["sim_state"] = old_ss
        sim.ENEMIES["boss"] = old_en
        if old_m is None:
            sim.MX.MECHS.pop(iid, None)
        else:
            sim.MX.MECHS[iid] = old_m


def run(i, trials, seed=1, **kw):
    return sim.run_identity(i, {}, "boss", simenv.defs(), seed=seed, trials=trials)


def pin_sp(sp, extra=None):
    """정신력 고정 훅 (시행 시작·턴 시작마다 sp). extra: 같은 때 더 할 일 f(cx)."""
    def f(cx):
        cx.me.sp = sp
        if extra:
            extra(cx)
    return {"setup": f, "turn_start": f}


def heads(sp):
    """앞면 확률 = 50% + 정신력% (위키 Sanity "H = 50 + SP", 정신력 -45~45)."""
    return min(0.95, max(0.05, 0.5 + sp / 100))


# ── 합: 진 쪽이 남은 코인 중 앞 코인 1개를 잃고, 동률은 다시 굴린다 (위키 Combat) ──
def power_dist(base, coins, p):
    """남은 코인을 모두 던진 위력 분포 {위력: 확률} (빼기 코인은 앞면이면 뺀다). 0 아래로 자르지 않는다."""
    out = {}
    for hs in itertools.product((0, 1), repeat=len(coins)):
        pr = 1.0
        for h in hs:
            pr *= p if h else 1 - p
        v = base + sum(c for c, h in zip(coins, hs) if h)
        out[v] = out.get(v, 0.0) + pr
    return out


def clash(base, coins, p, eb, ec, en, ep=0.5):
    """맨 스킬 대 적 스킬(기본 eb, 코인 ec 를 en 개)의 합.
    돌려줌: (이겨서 남은 내 코인 수 분포 {m: 확률}, 져서 남은 적 코인 수 분포 {k: 확률}, 기대 합 횟수(동률 포함))."""
    n = len(coins)
    reach = {(n, en): 1.0}
    win, lose, rounds = {}, {}, 0.0
    for tot in range(n + en, 0, -1):   # 남은 코인 합이 큰 상태부터 (전이는 늘 하나 줄인다)
        for a in range(n, -1, -1):
            b = tot - a
            if b < 0 or b > en or (a, b) not in reach:
                continue
            r = reach[(a, b)]
            if b == 0:
                win[a] = win.get(a, 0.0) + r
                continue
            if a == 0:
                lose[b] = lose.get(b, 0.0) + r
                continue
            dm, dh = power_dist(base, coins[n - a:], p), power_dist(eb, [ec] * b, ep)
            pw = sum(x * y for u, x in dm.items() for v, y in dh.items() if u > v)
            pl = sum(x * y for u, x in dm.items() for v, y in dh.items() if u < v)
            rounds += r / (pw + pl)   # 동률은 같은 상태에 머문다: 머무는 합 횟수의 기댓값 = 1 / (1 - 동률 확률)
            for key, q in (((a, b - 1), pw), ((a - 1, b), pl)):
                if q:
                    reach[key] = reach.get(key, 0.0) + r * q / (pw + pl)
    return win, lose, rounds


def attack_dist(base, coins, p, mult=1.0):
    """남은 코인으로 공격: 코인마다 다시 던지고, 코인 피해 = 그 시점까지 누적 위력 (0 아래면 0) x mult. {피해 합: 확률}."""
    out = {}
    for hs in itertools.product((0, 1), repeat=len(coins)):
        pr, pw, d = 1.0, base, 0.0
        for c, h in zip(coins, hs):
            pr *= p if h else 1 - p
            pw += c if h else 0
            d += max(0, pw) * mult
        out[d] = out.get(d, 0.0) + pr
    return out


def turn_damage(base, coins, p, eb, ec, en, mult=1.0):
    """합 뒤 공격까지 한 턴 피해의 (평균, 분산, 합 승률)."""
    win, _, _ = clash(base, coins, p, eb, ec, en)
    n = len(coins)
    m1 = m2 = 0.0
    for a, pr in win.items():
        for d, q in attack_dist(base, coins[n - a:], p, mult).items():
            m1 += pr * q * d
            m2 += pr * q * d * d
    return m1, m2 - m1 * m1, sum(win.values())


def onesided(base, coins, p, mult=1.0):
    """합 없이 모든 코인으로 공격한 피해의 (평균, 분산)."""
    m1 = m2 = 0.0
    for d, q in attack_dist(base, coins, p, mult).items():
        m1 += q * d
        m2 += q * d * d
    return m1, m2 - m1 * m1


def tol(var, n, ndig=2):
    """표본 평균 허용 오차: ZS x sqrt(분산 / n) + 반올림 몫."""
    return ZS * math.sqrt(max(var, 0.0) / n) + 0.5 * 10 ** -ndig


# ── 덱 순환: 덱 수량만큼 섞어 2장 공개, 등급 높은 것을 쓰고 남은 한 장은 다음 턴에 남는다 (README '전투 시뮬레이션 1단계') ──
def deck_usage(counts, turns=8):
    """counts: 등급 -> 덱 장수. 턴마다 각 등급을 쓸 확률 [ {등급: 확률} ] (정확한 열거)."""
    full = tuple(sorted(counts.items()))
    out = [dict.fromkeys(counts, 0.0) for _ in range(turns)]

    def draw(deck):
        """덱(등급별 남은 장수 튜플)에서 한 장: [(등급, 남은 덱, 확률)]. 비면 새로 채운다."""
        if sum(c for _, c in deck) == 0:
            deck = full
        tot = sum(c for _, c in deck)
        res = []
        for j, (t, c) in enumerate(deck):
            if c:
                nd = tuple((t2, c2 - (j2 == j)) for j2, (t2, c2) in enumerate(deck))
                res.append((t, nd, c / tot))
        return res

    states = {(full, None): 1.0}   # (덱, 손에 남은 카드)
    for t in range(turns):
        nxt = {}
        for (deck, hold), pr in states.items():
            first = [(hold, deck, 1.0)] if hold is not None else draw(deck)
            for c1, d1, p1 in first:
                for c2, d2, p2 in draw(d1):
                    use, keep = max(c1, c2), min(c1, c2)
                    q = pr * p1 * p2
                    out[t][use] += q
                    nxt[(d2, keep)] = nxt.get((d2, keep), 0.0) + q
        states = nxt
    return out
