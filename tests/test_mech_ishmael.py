"""이스마엘 인격 Gemini v6 대조 수정 (2026-12-11): TEXT 가 고친 줄, 공통 규칙이 다시 읽지 않는지, 바꾼 효과가 켜지는지."""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import mech as MX  # noqa: E402
import sim  # noqa: E402

IS = (10804, 10811, 10812, 10813, 10814)


def _ids():
    p = os.path.join(ROOT, "data", "identities.json")
    if not os.path.exists(p):
        return {}
    return {x["id"]: x for x in json.load(open(p, encoding="utf-8")) if x["id"] in IS}


def _have_defs():
    return os.path.isdir(os.path.join(ROOT, "sources", "story-data", "kr"))


def _alltext(ident):
    sk = ident["skills"] + ident["extra_skills"]   # 수비 스킬(반격 사본)은 시뮬이 쓰지 않아 그대로 둔다
    return "\n".join([s["desc_kr"] + "\n" + "\n".join(x for c in s["coins"] for x in c["desc_kr"]) for s in sk]
                     + [p["desc_kr"] for p in ident["passives"]])


def test_text_drops_lines_the_script_handles():
    ids = _ids()
    if not ids:
        return
    gone = {10811: [MX.get(10811)._ALLY, MX.get(10811)._ALT], 10813: [MX.get(10813)._PANIC], 10814: sorted(MX.get(10814)._DROP)}
    for i, lines in gone.items():
        if i not in ids:
            continue
        before, after = _alltext(ids[i]), _alltext(sim.text_ident(ids[i]))
        for line in lines:
            assert line in before, (i, line)   # 원문이 바뀌면 스크립트도 다시 봐야 한다
            assert line not in after, (i, line)
        assert not ids[i].get("_text")


def test_m10811_ally_buff_not_given_to_target_and_head_vulnerable(monkeypatch):
    monkeypatch.setenv("LIMBUS_TEAM", "full")   # 흑운회 6명을 다 모은 편성: '대신 [취약] 2' 줄이 켜진다
    ids = _ids()
    if 10811 not in ids or not _have_defs():
        return
    comp = sim.compile_identity(ids[10811], sim.load_defs())[0]
    evs = comp[1081102]["events"]
    assert not any(e["res"] == "피해량 증가" and e["who"] == "tg" for e in evs)
    v = [e for e in evs if e["res"] == "취약"]
    assert len(v) == 1 and v[0]["req"] == "head" and v[0]["n"] == 2 and v[0]["lim"] == ("턴", 1) and not v[0].get("half")
    s2 = next(s for s in sim.text_ident(ids[10811])["skills"] if s["id"] == 1081102)
    assert not any(b["keyword"] == "SlashTakeDamageUp" for b in s2["buffs"])


def test_m10811_without_six_allies_keeps_the_slash_vulnerable(monkeypatch):
    """흑운회가 6명이 안 되는 기준(혼자)에서는 1코인이 [참격 취약] 1 그대로고 [취약] 2 는 없다."""
    monkeypatch.setenv("LIMBUS_TEAM", "solo")
    ids = _ids()
    if 10811 not in ids or not _have_defs():
        return
    s2 = next(s for s in sim.text_ident(ids[10811])["skills"] if s["id"] == 1081102)
    lines = s2["coins"][0]["desc_kr"]
    assert "[앞면 적중시] [참격 취약] 1 부여 (턴 당 1회)" in lines and not any("[취약] 2" in x for x in lines)
    evs = sim.compile_identity(ids[10811], sim.load_defs())[0][1081102]["events"]
    assert not any(e["res"] == "취약" for e in evs) and any(b["keyword"] == "SlashTakeDamageUp" for b in s2["buffs"])


def test_m10813_panic_bonus_is_zero_for_standard_boss():
    ids = _ids()
    if 10813 not in ids or not _have_defs():
        return
    comp = sim.compile_identity(ids[10813], sim.load_defs())[0]
    r = next(r for r in next(iter(comp.values()))["prules"] if "사기 저하" in r["line"])
    assert r["mod"]["dmg"] == 0.1 and r["spec"]["gates"][0][0][0][1] == "@적 종류"   # 점수 psv_dmg 에서 빼고, 표준 보스에는 0


def test_m10804_bullets_are_spent():
    ids = _ids()
    if 10804 not in ids or not _have_defs():
        return
    comp = sim.compile_identity(ids[10804], sim.load_defs())[0]
    used = sorted((sid, e["coin"]) for sid, C in comp.items() for e in C["events"] if e["op"] == "use" and e["res"] == "탄환")
    assert used == [(1080402, 1), (1080402, 2), (1080403, 1), (1080403, 2), (1080403, 3)]


def test_init_zero_counter_is_a_source():
    """[시[始]] (데이터 initBuffList 0 + 정적 데이터 턴 종료 1): '자신의 [시[始]]당 크리티컬 피해량' 이 절반이 아니라 비례 규칙."""
    ids = _ids()
    if 10812 not in ids or not _have_defs():
        return
    comp = sim.compile_identity(ids[10812], sim.load_defs())[0]
    r = next(r for r in comp[1081203]["rules"] if "[시[始]]당" in r["line"])
    assert not r.get("half") and r["spec"]["per"]


def test_m10814_heat_from_resonance():
    M = MX.get(10814)
    cx = MX.Ctx(sim.Unit({}), sim.Unit({}, is_tg=True), random.Random(3))
    got = 0
    for _ in range(200):
        cx.me = sim.Unit({})
        M.turn_start(cx)
        got += bool(cx.me.next.get(M.HEAT))
    assert 0 < got < 200   # 공명 분포에서 3 이상일 때만


def test_smoke_runs():
    ids = _ids()
    if not ids or not _have_defs():
        return
    defs = sim.load_defs()
    for i, x in ids.items():
        r = sim.run_identity(x, {}, "boss", defs, seed=i, trials=4)
        assert r and r["sim_dmg"] > 0, i
