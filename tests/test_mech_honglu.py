"""홍루 인격 개별 메커니즘 스크립트 (2026-12-07 미반영 효과 점검 뒤 수정): TEXT 가 뺀 줄을 공통 규칙이 다시 읽지 않는지, 바꾼 효과가 켜지는지."""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import mech as MX  # noqa: E402
import sim  # noqa: E402

HL = (10602, 10603, 10606, 10607, 10608, 10609, 10610, 10613, 10614, 10615, 10616, 10617)


def _ids():
    p = os.path.join(ROOT, "data", "identities.json")
    if not os.path.exists(p):
        return {}
    return {x["id"]: x for x in json.load(open(p, encoding="utf-8")) if x["id"] in HL}


def _have_defs():
    return os.path.isdir(os.path.join(ROOT, "sources", "story-data", "kr"))


def _alltext(ident):
    sk = ident["skills"] + ident["extra_skills"] + ident["defense_skills"]
    return "\n".join([s["desc_kr"] + "\n" + "\n".join(x for c in s["coins"] for x in c["desc_kr"]) for s in sk]
                     + [p["desc_kr"] for p in ident["passives"]])


def test_scripts_load():
    for i in HL:
        assert MX.get(i) is not None, i


def test_text_drops_lines_the_script_handles():
    ids = _ids()
    if not ids:
        return
    M = MX.get
    gone = {10602: [M(10602).PSV], 10603: [M(10603).PSV], 10606: [M(10606).OLD], 10607: [M(10607).LINE], 10608: [M(10608).PSV],
            10609: [M(10609).PSV], 10610: [M(10610).LINE], 10616: [M(10616).SUB], 10617: [M(10617).DEF_LINE, M(10617).HEAD]}
    for i, lines in gone.items():
        if i not in ids:
            continue
        before, after = _alltext(ids[i]), _alltext(sim.text_ident(ids[i]))
        for line in lines:
            assert line in before, (i, line)       # 원문이 바뀌면 스크립트도 다시 봐야 한다
            assert line not in after, (i, line)
        assert not ids[i].get("_text")             # 원본은 그대로


def test_m10617_spend_tiers_become_per_used_rules():
    ids = _ids()
    if 10617 not in ids:
        return
    t = _alltext(sim.text_ident(ids[10617]))
    for old, new in MX.get(10617).TIERS.items():
        assert old not in t and new in t


def test_m10614_base_skills_turn_into_closing_skill():
    ids = _ids()
    if 10614 not in ids or not _have_defs():
        return
    ident = sim.text_ident(ids[10614])
    comp = sim.compile_identity(ident, sim.load_defs())[0]
    pj = next(s for s in ident["skills"] + ident["extra_skills"] if s["id"] == MX.get(10614).PJ)
    for sid in (1061401, 1061402, 1061403):
        tr = comp[sid]["transform"]
        assert tr and tr[1] == pj["name_kr"], sid


def test_m10602_s2_adds_coins_only_below_bleed_count_4():
    M = MX.get(10602)
    cx = MX.Ctx(sim.Unit({}), sim.Unit({}, is_tg=True), random.Random(1))
    sk = {"id": M.S2, "coins": [{"n": 0}, {"n": 1}], "buffs": [{"when": "coin1", "keyword": "Laceration"}, {"when": "OnUse"}]}
    M.skill_use(cx, sk)
    assert len(sk["coins"]) == 4 and [b["when"] for b in sk["buffs"]] == ["coin1", "OnUse", "coin3"]
    cx.tg.add("Laceration", 3, 4)
    M.skill_use(cx, sk)
    assert len(sk["coins"]) == 2 and len(sk["buffs"]) == 2


def test_smoke_runs():
    ids = _ids()
    if not ids or not _have_defs():
        return
    defs = sim.load_defs()
    for i, x in ids.items():
        r = sim.run_identity(x, {}, "boss", defs, seed=i, trials=4)
        assert r and r["sim_dmg"] > 0, i
