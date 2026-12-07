"""2026-12-07 그레고르 인격별 메커니즘 스크립트와 엄숙한 애도 재사용 (그레고르 점검 문서의 개별 누락)."""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import reuse  # noqa: E402
import sim  # noqa: E402
import mech as MX  # noqa: E402

IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}


def _cx():
    me, tg = sim.Unit({}), sim.Unit({}, is_tg=True)
    return MX.Ctx(me, tg, random.Random(1))


def _pev(ident_id):
    return sim.compile_identity(IDS[ident_id], sim.load_defs())[1]


def test_11202_burn_from_third_coin():
    assert not any("3번째 코인부터" in e["line"] for e in _pev(11202))   # 공통 규칙 이벤트(모든 코인)에서 뺀다
    m, cx = MX.get(11202), _cx()
    s = IDS[11202]["skills"][1]
    m.coin_hit(cx, s, 0, True, False)
    m.coin_hit(cx, s, 1, True, False)
    assert cx.tg.get("Combustion") == 0
    m.coin_hit(cx, s, 2, True, False)
    assert cx.tg.get("Combustion") == 1


def test_11205_give_amp_and_vibration_decrease():
    amp = [e for e in _pev(11205) if e["op"] == "amp"]
    assert amp and amp[0]["res"] == "Burst" and amp[0]["spec"]["gates"][0][0] == [("tg", "Vibration", False)]
    comp = sim.compile_identity(IDS[11205], sim.load_defs())[0]
    tb = [e for e in comp[1120503]["events"] if e["op"] == "tburst"]
    assert tb and tb[0]["dec"] == 2


def test_11206_combat_shield():
    assert not any("공격 타겟" in e["line"] for e in _pev(11206))
    m, cx = MX.get(11206), _cx()
    cx.me.hp, cx.hpmax = 40, 100
    m.TARGETED_P, old = 0.0, m.TARGETED_P
    try:
        m.turn_start(cx)
        assert cx.me.get("방어 레벨 증가") == 3   # 체력 50% 미만
        m.TARGETED_P = 1.0
        cx.me.st.clear()
        cx.me.hp = 80
        m.turn_start(cx)
        assert cx.me.get("방어 레벨 증가") == 2   # 공격 타겟 2개 이상 (가정 확률 1)
    finally:
        m.TARGETED_P = old


def test_11209_sanity_gap_steps():
    assert not any("정신력 차이" in e["line"] for e in _pev(11209))
    m, cx = MX.get(11209), _cx()
    m.turn_start(cx)
    assert cx.me.get("피해량 증가") == 0   # 첫 턴은 비교할 이전 턴 없음
    cx.me.sp = 13
    m.turn_start(cx)
    assert cx.me.get("피해량 증가") == 2 and cx.me.get("취약") == 2
    cx.me.st.clear()
    cx.me.sp = -45
    m.turn_start(cx)
    assert cx.me.get("피해량 증가") == 5   # 최대 5


def test_11212_poison_mark_not_stacking():
    m, cx = MX.get(11212), _cx()
    m.setup(cx)
    m.turn_start(cx)
    s2, s3 = IDS[11212]["skills"][1], IDS[11212]["skills"][2]
    m.coin_hit(cx, s2, 2, True, False)
    m.coin_hit(cx, s2, 2, True, False)   # 갱신되지 않음: 5 그대로
    assert cx.tg.get("주살【독】") == 5
    cx.tg.add("Burst", 4)
    m.coin_hit(cx, s3, 0, True, False)   # 2 소모 -> 3, 레벨 감소 1
    assert cx.tg.get("주살【독】") == 3
    m.coin_hit(cx, s3, 0, True, True)    # 크리: 2 + 3 소모 -> 0 (피해 = 파열 위력), 관통 피해량 증가 다음 턴
    assert cx.tg.get("주살【독】") == 4   # 0 이 된 뒤 같은 코인의 부여로 다시 5, 크리티컬 파열 발동으로 1 감소
    assert cx.kw >= 4 and cx.me.next.get("관통 피해량 증가")


def test_11213_wound_chain():
    m, cx = MX.get(11213), _cx()
    m.setup(cx)
    cx.tg.add("상처", 2)
    m.turn_end(cx)
    m.turn_start(cx)
    assert cx.tg.get("깊은 상처") == 3 and not cx.tg.get("상처")
    m.turn_end(cx)
    assert cx.tg.next.get("속박", [0])[0] == 2   # (수치 - 1)


def test_solemn_lament_reuse_needs_sanity_after_loss():
    egos = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8"))}
    s = egos[21207]["awakening"]
    rules = reuse.parse_reuse(s)
    r = next(r for r in rules if r["sp_min"] is not None)
    assert r["sp_loss"] == 4.0
    n = len(s["coins"])
    assert reuse.expected(rules, n, 0.5, 0.0, 0, False, {})[2] == 0.0      # 정신력 0: 첫 적중의 감소로 0 미만
    assert reuse.expected(rules, n, 0.5, 0.0, 45, False, {})[2] == 5.0     # 정신력 45: 5회 모두
    assert 0 < reuse.expected(rules, n, 0.5, 0.0, 10, False, {})[2] < 5


def test_11216_added_unbreakable_coin():
    comp = sim.compile_identity(IDS[11216], sim.load_defs())[0]
    assert not any("추가된 코인" in e["line"] for e in comp[1121602]["events"])   # 공통 규칙이 다시 읽지 않는다
    m, cx = MX.get(11216), _cx()
    s1 = IDS[11216]["skills"][0]
    m.skill_use(cx, s1)   # [새벽불] 20 미만: 코인 추가 없음
    cx.me.state["스킬 위력"], cx.me.state["_hit"] = 7, 14.0
    m.coin_hit(cx, s1, 1, True, False)
    assert m.attack_end(cx, s1) == 0.0
    cx.me.add("새벽불", 25)
    m.skill_use(cx, s1)
    m.coin_hit(cx, s1, 1, True, False)
    burn = cx.tg.get("Combustion")
    d = m.attack_end(cx, s1)
    assert d >= 14.0   # 마지막 코인 피해 이상 (앞면이면 위력 7 -> 11 배율)
    assert cx.tg.get("Combustion") > burn   # 사본 코인 '[화상] 1 부여'
