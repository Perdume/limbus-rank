"""거울 던전 가정 Gemini 검토 (2026-12-11, 20~25번·점수화 C) 뒤 고친 것: 기프트 공명 확률, 강화 단계 없는 기프트."""
import collections
import json
import os
import random
import sys
from math import comb

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftfx as GF  # noqa: E402
import giftreg as GR  # noqa: E402
import giftval as GVAL  # noqa: E402
import sim  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def skill(sid, sl, sin="분노", coins=2):
    return {"id": sid, "slot": sl, "skill_type": "SKILL", "def_type": "ATTACK", "deck_count": {"S1": 3, "S2": 2, "S3": 1}[sl],
            "atk_type_kr": "참격", "sin_kr": sin, "tier": int(sl[1]), "base_power": 4, "coin_count": coins,
            "coins": [{"op": "ADD", "power": 3, "unbreakable": False, "desc_kr": []} for _ in range(coins)],
            "buffs": [], "keywords_kr": [], "desc_kr": ""}


def ident(sins=("분노", "색욕", "나태")):
    sks = [skill(1, "S1", sins[0]), skill(2, "S2", sins[1]), skill(3, "S3", sins[2])]
    return {"id": 1, "title_kr": "시험", "sinner_kr": "이상", "skills": sks, "extra_skills": [], "passives": [], "associations_kr": ["시험"]}


def hand(sin, q, n):
    return {f"{GVAL.HAND}{sin}:{q:.3f}": n}


def run(x, bundle, T, slot=3):
    g = GF.GiftRun(x, bundle, collections.Counter(T), slot=slot)
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    g.begin(me, tg, random.Random(0))
    return g, me, tg


# ── 손패 확률 (giftval.ident_attr) ──
def test_hand_prob_matches_two_card_draw():
    """인격마다 그 죄악 공격 스킬이 손패 2장에 있을 확률: 스킬 덱 6장(S1 3·S2 2·S3 1)에서 2장 (synergy.offer_prob 와 같은 식)."""
    a = GVAL.ident_attr(ident())
    assert a[f"{GVAL.HAND}분노:{1 - comb(3, 2) / comb(6, 2):.3f}"] == 1   # S1 3장: 0.8
    assert a[f"{GVAL.HAND}색욕:{1 - comb(4, 2) / comb(6, 2):.3f}"] == 1   # S2 2장: 0.6
    assert a[f"{GVAL.HAND}나태:{1 - comb(5, 2) / comb(6, 2):.3f}"] == 1   # S3 1장: 0.333
    # 같은 죄악 두 스킬이면 장수를 더한다 (S1 + S3 = 4장)
    b = GVAL.ident_attr(ident(("분노", "색욕", "분노")))
    assert b[f"{GVAL.HAND}분노:{1 - comb(2, 2) / comb(6, 2):.3f}"] == 1


def test_hand_prob_ignores_md_swap_deck_counts():
    """거울 던전 스킬 교체 사본(deck_count 만 바뀜)도 팀 T 와 같은 열쇠: 자기 몫 빼기(resp s=)가 맞으려면 기본 덱으로 센다."""
    x = ident()
    y = sim.md_ident(x, (2, 2, 2))
    assert {k for k in GVAL.ident_attr(x) if k.startswith(GVAL.HAND)} == {k for k in GVAL.ident_attr(y) if k.startswith(GVAL.HAND)}


# ── 공명 확률 (GiftRun.resp) ──
def test_full_resonance_needs_three_holders():
    """완전 공명(같은 속성 3개 이상 연속)은 그 죄악 스킬을 낼 수 있는 출전 인원이 3명 이상이어야 한다. 예전 식(출전 비율 x 0.8)은 2명이면 23%."""
    g, _, _ = run(ident(), [], hand("분노", 1.0, 2))
    assert g.resp("분노") == 0.0          # 완전 공명 (n 3)
    assert g.resp("분노", 2) == 1.0       # 공명 (n 2)
    g, _, _ = run(ident(), [], hand("분노", 1.0, 3))
    assert g.resp("분노") == 1.0
    assert g.resp("분노", 4) == 0.0


def test_resonance_is_poisson_binomial_of_hands():
    """손패 확률 q 인 인원 7명: n 명 이상이 그 죄악을 낼 확률."""
    g, _, _ = run(ident(), [], hand("우울", 0.5, 7))
    want = sum(comb(7, k) for k in range(3, 8)) / 2 ** 7
    assert abs(g.resp("우울", 3) - want) < 1e-9


def test_resonance_including_this_skill():
    """'해당 공격 스킬을 포함하여 나태 공명 3 이상': 이 스킬이 나태이고 다른 팀원 2명 이상 (자기 손패 몫은 뺀다)."""
    x = ident(("나태", "색욕", "분노"))
    q = f"{1 - comb(3, 2) / comb(6, 2):.3f}"
    g, _, _ = run(x, [], {f"{GVAL.HAND}나태:{q}": 1, f"{GVAL.HAND}나태:1.000": 2})
    s1, s2 = x["skills"][0], x["skills"][1]
    assert g.resp("나태", 3, s1) == 1.0    # 팀원 2명이 늘 냄
    assert g.resp("나태", 3, s2) == 0.0    # 이 스킬이 나태가 아님
    g, _, _ = run(x, [], {f"{GVAL.HAND}나태:{q}": 1, f"{GVAL.HAND}나태:1.000": 1})
    assert g.resp("나태", 3, s1) == 0.0


def test_res_count_draws_resonance_size():
    """'공명 수만큼': 공명 수를 뽑는다. 2 미만이면 공명이 아니라 0."""
    g, _, _ = run(ident(), [], hand("질투", 1.0, 4))
    assert {g.res_count("질투") for _ in range(20)} == {4}
    g, _, _ = run(ident(), [], hand("질투", 1.0, 1))
    assert g.res_count("질투") == 0


def test_gift_levels_pick_resonance_kind():
    """사원증 기본은 분노 완전 공명, +·++ 는 분노 공명: 분노 스킬을 낼 인원 2명이면 기본은 꺼지고 + 는 켜진다."""
    x = ident(("색욕", "색욕", "색욕"))
    T = dict(hand("분노", 1.0, 2))
    for lv, want in ((0, 0), (1, 3)):
        g, me, tg = run(x, [(9043, lv)], T)
        g.turn_start(0)
        g.turn_end(0)
        assert me.next.get("Charge", [0, 0])[1] == want


def test_bond_tangle_fires_on_seven_same_sin():
    """인연 얽힘 '완전 공명이 7 이상': 출전 7명이 모두 같은 죄악을 낸 턴 (예전에는 시뮬 본체 공명 단계가 6 까지라 켜지지 않음)."""
    x = ident()
    g, _, _ = run(x, [(9208, 0)], hand("분노", 1.0, 7))
    g.turn_start(0)
    assert g.mods(x["skills"][0], 0, {})["final"] == 5
    g, _, _ = run(x, [(9208, 0)], hand("분노", 1.0, 6))
    g.turn_start(0)
    assert g.mods(x["skills"][0], 0, {})["final"] == 0


def test_resonance_hooks_use_resp_not_engine_state():
    """기프트 장부의 공명 조건은 시뮬 본체 공명 단계(죄악 무관 가정 분포) 대신 팀 손패 확률을 쓴다 ('최대 공명 수' 엔케팔린 하나만 본체 값)."""
    import inspect
    src = inspect.getsource(GR) + inspect.getsource(GF)
    assert src.count('state.get("공명"') == 1 and 'state.get("완전 공명"' not in src


# ── 강화 단계 없는 기프트 ──
def test_unupgradable_gifts_ignore_level():
    """원본 upgradeDataList 가 기본 하나뿐인 기프트(4등급 조합 결과·5등급 등)는 묶음에서 단계 2 로 들어도 효과가 기본과 같다:
    장부 훅이 단계 값을 고르지 않는다 (2026-12-11 Gemini 검토 20번 '강화 불가 기프트를 ++ 로 세는지')."""
    import inspect
    import re
    gifts = {g["id"]: g for g in json.load(open(os.path.join(ROOT, "data", "gifts.json"), encoding="utf-8"))["gifts"] if g["current"]}
    bad = []
    for g, fn in GR.REG.items():
        if g not in gifts or len(gifts[g]["levels"]) > 1:
            continue
        lines = inspect.getsource(fn).split("\n")
        body = "\n".join(lines[next(i for i, ln in enumerate(lines) if ln.lstrip().startswith("def ")) + 1:])
        shared = len([k for k, f in GR.REG.items() if f is fn]) > 1
        if re.search(r"\blv\b", body) and not shared:
            bad.append(g)
    assert bad == []
