"""2026-12-07 뫼르소 인격별 메커니즘 스크립트 (pipeline/mech/m105xx.py)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import sim  # noqa: E402

DEFS = sim.load_defs()
IDS = {i["id"]: i for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}


def _comp(i):
    return sim.compile_identity(sim.text_ident(IDS[i]), DEFS)


def _run(i, trials=60):
    return sim.run_identity(IDS[i], {}, "boss", DEFS, seed=i, trials=trials)


def test_10507_passive_line_moved_to_script():
    comp, pev, *_ = _comp(10507)
    s3 = comp[1050703]
    assert [c for c, _, _ in s3["bspec"]] == [0, 2]   # '대상에게 [앙갚음 대상]이 있으면' 으로 고쳐 데이터 부여가 장부로 판정
    assert any(e["res"] == "앙갚음 대상" and e["who"] == "tg" for e in pev)   # 정의 규칙: 2턴째부터 대상에게
    assert all("최종 위력 1 증가" not in p["desc_kr"] for p in sim.text_ident(IDS[10507])["passives"])


def test_10512_no_preload_and_no_blanket_ammo_bonus():
    comp, pev, *_ = _comp(10512)
    assert not any(e["res"] == "맹호표탄" and e["op"] in ("set", "gain") for e in pev)   # 장전은 스크립트가 (전투당 1회)
    assert not next(iter(comp.values()))["prules"]   # 탄환 코인 보너스는 스크립트가 그 코인에만
    j = sim.text_ident(IDS[10512])
    before = [[c["power"] for c in s["coins"]] for s in j["skills"] + j.get("extra_skills", [])]
    sim.run_identity(j, {}, "boss", DEFS, seed=1, trials=20)
    assert [[c["power"] for c in s["coins"]] for s in j["skills"] + j.get("extra_skills", [])] == before   # 올린 코인 위력은 턴 끝에 되돌린다


def test_10513_overture_reachable():
    _, pev, *_ = _comp(10513)
    assert not any(e["res"] == "경혈 갑주" and e["op"] == "all" and e["ph"] == "턴 시작" for e in pev)
    assert _run(10513)["sim_transform"] > 0


def test_10514_spore_not_doubled():
    _, pev, *_ = _comp(10514)
    assert not any(e["res"] == "포자" for e in pev)   # 데이터 코인 부여(MeursaultBeeSpore)만


def test_10515_extra_coin_removed_after_turn():
    j = sim.text_ident(IDS[10515])
    n = [len(s["coins"]) for s in j["skills"]]
    sim.run_identity(j, {}, "boss", DEFS, seed=1, trials=20)
    assert [len(s["coins"]) for s in j["skills"]] == n
