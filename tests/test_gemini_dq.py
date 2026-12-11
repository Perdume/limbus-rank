"""돈키호테 인격 Gemini v6 대조 (2026-12-11)에서 나온 고침: 시점 태그 자원 오인, COND_HEAD '해당', 소모했다면 꼴, m10302·m10306."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import conds as CD  # noqa: E402
import mech as MX  # noqa: E402
import sim  # noqa: E402


def test_timing_tags_are_not_resources():
    for n in ("전투 종료 시", "사용시", "적중시", "전투 시작시", "크리티컬 적중 시", "코인 시작 시", "합 승리시", "회피 성공시", "재사용 적중시", "공격 종료 후"):
        assert CD.tag_name(n), n
    for n in ("주시", "화살 - 시", "호흡", "시엔징", "앙갚음 대상"):
        assert not CD.tag_name(n), n


def test_bare_timing_words_do_not_break_condition():
    # 설명문에 [전투 종료 시] 태그가 있으면 괄호 없는 "전투 종료 시" 를 자원 항으로 읽어 조건 전체가 '못 읽음'(절반)이었다 (10316)
    P = CD.Parser(["전투 종료 시", "사용시", "호흡"], [])
    spec = P.parse("전투 종료 시 자신의 [호흡] 위력이 10 이상이면, 다음 턴에 [신속] 1 얻음")
    assert spec is not None
    g = spec["gates"][0]
    assert g[0] == [("me", "Breath", False)] and g[2:4] == ("ge", 10.0)


def test_spent_count_in_this_skill():
    P = CD.Parser(["사용시", "진동", "진동 폭발"], [])
    g = P.parse("스킬 사용시 [진동] 횟수를 10 이상 소모했다면, [진동 폭발]")["gates"][0]
    assert g[0] == [("used", "Vibration", True)] and g[2:4] == ("ge", 10.0)
    g = P.parse("스킬 사용 시 [진동] 횟수를 소모했으면, 진동 폭발")["gates"][0]
    assert g[0] == [("used", "Vibration", True)] and g[2:4] == ("ge", 1.0)
    # 원래 꼴은 그대로
    g = P.parse("이 스킬에서 [진동]를 3개 소모했으면, 코인 위력 +1")["gates"][0]
    assert g[0] == [("used", "Vibration", False)] and g[2:4] == ("ge", 3.0)


def test_cond_head_skips_haedang():
    assert not sim.COND_HEAD.search("합 승리 시 해당 스킬의 피해량 +10%")
    assert sim.COND_HEAD.search("대상의 [진동] 6당 합 위력 +1")


def _ident(i):
    p = os.path.join(ROOT, "data", "identities.json")
    if not os.path.exists(p) or not os.path.isdir(os.path.join(ROOT, "sources", "story-data", "kr")):
        return None
    return next((x for x in json.load(open(p, encoding="utf-8")) if x["id"] == i), None)


def test_w_corp_s3_hp_loss_only_below_10_spent():
    ident = _ident(10302)
    if ident is None:
        return
    assert MX.get(10302) is not None
    sk = sim.compile_identity(ident, sim.load_defs())[0][1030203]
    hp = [e for e in sk["events"] if e["op"] == "hp"]
    assert hp and all(e["spec"] and e["spec"]["gates"][0][0] == [("used", "Charge", True)] and e["spec"]["gates"][0][2:4] == ("lt", 10.0) for e in hp)


def test_revenge_mark_coin_power():
    ident = _ident(10306)
    if ident is None:
        return
    assert MX.get(10306) is not None
    out = sim.compile_identity(ident, sim.load_defs())
    pr = [r for s in out[0].values() for r in s.get("prules", [])]
    assert any(r["mod"]["coin"] == 1 and r.get("spec") and r["spec"]["gates"][0][0] == [("tg", "앙갚음 대상", False)] for r in pr)
