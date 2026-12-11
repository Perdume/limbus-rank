"""홍루 인격 Gemini v6 대조(2026-12-11)로 고친 엔진 공통 원인과 개별 스크립트: 컴파일 결과로 확인 (원본 데이터·정의가 있을 때만)."""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import mech as MX  # noqa: E402
import sim  # noqa: E402


def _ids(*want):
    p = os.path.join(ROOT, "data", "identities.json")
    if not os.path.exists(p) or not os.path.isdir(os.path.join(ROOT, "sources", "story-data", "kr")):
        return {}
    return {x["id"]: x for x in json.load(open(p, encoding="utf-8")) if x["id"] in want}


def _comp(ident):
    return sim.compile_identity(sim.text_ident(ident), sim.load_defs())


def test_reuse_front_hit_rules_only_on_reuse():
    ids = _ids(10603)
    if not ids:
        return
    sk = _comp(ids[10603])[0]
    rs = [r for C in sk.values() for r in C["rules"] if "재사용 앞면 적중" in r["line"]]
    assert rs and all(r.get("reuse_only") for r in rs)


def test_stagger_damage_coin_lines_become_events():
    assert sim.STGDMG_RE.search("[적중시] 피해량의 30%만큼 흐트러짐 손상을 입힘").groups() == ("30", None)
    assert sim.STGDMG_RE.search("[적중시] 흐트러짐 손상 5").groups() == (None, "5")
    ids = _ids(10604, 10611)
    if not ids:
        return
    ev = [e for C in _comp(ids[10611])[0].values() for e in C["events"] if e["op"] == "stgdmg"]
    assert [e["pct"] for e in ev] == [15] * 4 and all(e["coin"] is not None for e in ev)   # S3 와 연계 S3, 코인 1·2
    ev = [e for C in _comp(ids[10604])[0].values() for e in C["events"] if e["op"] == "stgdmg"]
    assert len(ev) == 1 and ev[0]["pct"] == 30 and ev[0]["spec"]   # "대상의 [화상] 횟수가 6 이상이면," 조건


def test_commaless_vital_condition_is_read():
    ids = _ids(10605)
    if not ids:
        return
    sk = _comp(ids[10605])[0]
    hp = [e for C in sk.values() for e in C["events"] if e["op"] == "hp" and "이상 있으면" in e["line"]]
    assert hp and all(e["spec"] for e in hp)


def test_target_consume_after_target_condition():
    ids = _ids(10615)
    if not ids:
        return
    sk = _comp(ids[10615])[0]
    use = [e for C in sk.values() for e in C["events"] if e["op"] == "use" and e["res"] == "포박 [홍루]" and "대상의" in e["line"]]
    assert use and all(e["who"] == "tg" for e in use)


def test_m10605_drops_passive_heal_line():
    ids = _ids(10605)
    if not ids:
        return
    pev = _comp(ids[10605])[1]
    assert not [e for e in pev if e["op"] == "hp"]   # 스크립트(turn_end)만 회복한다


def test_m10606_force_field_amount_and_timing():
    ids = _ids(10606)
    if not ids:
        return
    sk = _comp(ids[10606])[0]
    C = sk[1060602]
    ex = [e for e in C["events"] if e["op"] == "expr" and e["res"] == "충전 역장"]
    assert len(ex) == 1 and ex[0]["cap"] == 4 and ex[0]["coin"] == 1 and "충전 역장" in C["covered"]
    M = MX.get(10606)
    u = sim.Unit({})
    cx = MX.Ctx(u, sim.Unit({}, is_tg=True), random.Random(0))
    M.setup(cx)
    u.add("충전 역장", 2)          # 지난 턴 '다음 턴에' 얻은 몫이 이 턴 장부로 옮겨진 상태
    M.turn_start(cx)
    assert u.get("보호막") == 2 * M.K
    M.turn_end(cx)
    assert u.get("Charge", True) == 2 and not u.get("충전 역장")
