"""Gemini v6 대조로 찾은 싱클레어 인격 오독 고침 (2026-12-11, sim.py 공통 규칙)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import sim  # noqa: E402


def test_split_alt_one_line_alternative():
    # 섕크 S3: 본 효과와 '대신' 갈래가 한 줄. 전에는 '대신' 이 든 줄을 통째로 버려 합 승리 [호흡]이 0 이었다
    line = ("[합 승리시] 자신의 [호흡] 횟수 10 소모. (소모한 [호흡] 횟수)만큼 [호흡]을 얻음. "
            "대상에게 [결투 선포]가 있으면, 대신 (소모한 [호흡] 횟수 X 2)만큼 [호흡]을 얻음")
    head, alt = sim.split_alt(line)
    assert head.endswith("[호흡]을 얻음.") and "대신" not in head
    assert alt.startswith("[합 승리시] 대상에게 [결투 선포]가 있으면, 대신")
    # '대신' 하나뿐인 줄과 '못했으면' 줄은 그대로
    assert sim.split_alt("[적중시] 대상에게 [X]가 있으면, 대신 [Y] 2 부여") == ["[적중시] 대상에게 [X]가 있으면, 대신 [Y] 2 부여"]


def test_extra_hit_to_all_targets():
    # 흑수-유 S3 코인3: '모든 대상에게' 추가 피해도 '피해량 +N%' 로 (전에는 '모든 공격 대상에게' 만)
    assert sim.EXTRA_N.search("[앞면 적중시] 이 코인 최종 피해량의 20%만큼 모든 대상에게 추가 탐식 피해")
    assert sim.EXTRA_N.search("이 코인 최종 피해량의 20%만큼 모든 공격 대상에게 추가 피해")


IDS = None


def _comp(i):
    global IDS
    if IDS is None:
        import json
        IDS = {x["id"]: x for x in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}
    return sim.compile_identity(sim.text_ident(IDS[i]), sim.load_defs())[0]


def test_crit_head_needs_both():
    # 거미집 소지 제자: '[크리티컬 앞면 적중 시]' 는 크리티컬이면서 앞면 (전에는 앞면만)
    sk = _comp(11015)
    reqs = [x["req"] for s in sk.values() for x in s["events"] + s["rules"] if "크리티컬 앞면" in x["line"]]
    assert reqs and set(reqs) == {"crithead"}


def test_soldato_special_tremor_is_ignition():
    # 솔다토II: '특수 진동' 조건은 [진동 - 작열] (전에는 보통 [진동])
    sk = _comp(11013)
    gates = [g for sid in (1101301, 1101302) for r in sk[sid]["rules"] if r.get("spec") for g in r["spec"]["gates"]]
    assert gates and all(g[0][0][1] == "진동 - 작열" for g in gates)


def test_special_tremor_marker_survives_turn_end():
    # 특수 진동 표식은 [진동]이 남아 있는 동안 유지 (정의의 '턴 종료 후 횟수 1 감소' 는 [진동] 자체의 감소)
    defs = sim.load_defs()
    life = sim.def_life(defs)
    u = sim.Unit({}, is_tg=True)
    u.st["Vibration"] = [8, 3]
    u.st["진동 - 작열"] = [1, 0]
    sim.life_tick(life, u, "end")
    assert "진동 - 작열" in u.st and u.get("진동 - 작열") == 8
