"""두 해석기 대조 (기프트): 장부(giftreg/giftfx) vs Gemini 효과 JSON 압축표 (manual/json_effects/gifts.json).

스냅숏이 어긋나면 장부 코드나 압축표가 바뀐 것: 바뀐 줄을 원문으로 확인한 뒤 다시 만든다
    python tools/verify/v8_gift_lines.py --table manual/json_effects/gifts.json --snapshot tests/verify/_v8_gift_lines_snapshot.json
    (Gemini JSON 이 바뀌었으면 --json $LIMBUS_GEMINI_GIFTS --export-table manual/json_effects/gifts.json --snapshot ...)
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "tools", "verify"))
TABLE = os.path.join(ROOT, "manual", "json_effects", "gifts.json")
SNAP = os.path.join(ROOT, "tests", "verify", "_v8_gift_lines_snapshot.json")
REGEN = ("python tools/verify/v8_gift_lines.py --table manual/json_effects/gifts.json --snapshot tests/verify/_v8_gift_lines_snapshot.json"
         "  (Gemini JSON 이 바뀌었으면 --json $LIMBUS_GEMINI_GIFTS --export-table manual/json_effects/gifts.json 도)")

pytestmark = pytest.mark.skipif(not (os.path.exists(TABLE) and os.path.exists(SNAP)
                                     and os.path.isdir(os.path.join(ROOT, "pipeline"))),
                                reason="압축표·스냅숏 없음 (manual/json_effects/gifts.json, tests/verify/_v8_gift_lines_snapshot.json)")


@pytest.fixture(scope="module")
def E():
    try:
        import v8_gift_lines as effcmp_gift
    except Exception as e:   # 장부 모듈을 못 읽는 환경 (data/sources 없음 등)
        pytest.skip(f"effcmp_gift import 실패: {e}")
    return effcmp_gift


@pytest.fixture(scope="module")
def tab():
    return json.load(open(TABLE, encoding="utf-8"))


@pytest.fixture(scope="module")
def rows(E, tab):
    return E.compare(tab)


@pytest.fixture(scope="module")
def by_key(rows):
    return {r["key"]: r for r in rows}


def _diff(got, want):
    out = []
    gl, wl = got["lines"], want["lines"]
    for k in sorted(set(gl) | set(wl), key=lambda k: (int(k.split(":")[0]), k)):
        if gl.get(k) != wl.get(k):
            out.append(f"  {k}: 스냅숏 {wl.get(k, '(없음)')!r} -> 지금 {gl.get(k, '(없음)')!r}")
    for part in ("lines", "by_verdict", "by_cause"):
        a, b = (got["totals"].get(part), want["totals"].get(part)) if part != "lines" else (got["totals"]["lines"], want["totals"]["lines"])
        if a != b:
            out.append(f"  합계 {part}: 스냅숏 {b} -> 지금 {a}")
    return out


def test_snapshot(E, rows):
    got = E.snapshot(rows)
    want = json.load(open(SNAP, encoding="utf-8"))
    d = _diff(got, want)
    assert not d, ("장부 vs Gemini JSON 대조가 스냅숏과 다름 (%d곳):\n%s\n원문을 확인하고 맞으면 다시 만들기: %s"
                   % (len(d), "\n".join(d[:60]), REGEN))


def test_every_current_gift_has_a_verdict(rows, tab):
    assert {r["gift_id"] for r in rows} == {int(g) for g in tab["gifts"]}
    assert all(r["verdict"] for r in rows)
    assert not [r for r in rows if r["verdict"] == "registry-missing"], "현재 거울 던전 기프트가 ENCODED·REG·SKIP 어디에도 없음"


def test_9292_role_model_vulnerable_goes_to_enemy(by_key, E):
    """롤모델 "[본받는 자세]를 보유한 아군이 기본 공격 스킬 적중 시 [취약] 1 부여": 맞은 적이 받는다.
    장부(R.raw = 대상)가 맞고, JSON receiver ally 는 오독."""
    r = by_key["9292:base:0.3.s1"]
    assert r["verdict"] == "differ" and "receiver differs" in r["causes"]
    reg = E.registry([9292])[9292]
    assert ("tg", "취약") in reg["adds"] and ("me", "취약") not in reg["adds"]


def test_9212_breath_is_gained_by_self(by_key, E):
    """모든 악의 끝 "[출혈] … 부여된 적에게 공격 스킬 적중 시 [호흡] 횟수 2 증가 또는 [호흡] 3 얻음": 자신의 [호흡].
    장부(me.add Breath, 둘 중 하나)가 맞고, JSON 의 '[호흡] 횟수 → enemy' 는 오독."""
    r = by_key["9212:base:0.1"]
    assert r["verdict"] == "differ" and r["cause"] == "receiver differs"
    reg = E.registry([9212])[9212]
    assert {w for who, w in reg["adds"] if who == "me"} >= {"호흡"}
    assert ("tg", "호흡") not in reg["adds"]


def test_9760_choice_alternatives_are_compared(by_key):
    """불 꺼진 촛대 "모든 적에게 [공격 레벨 감소] 1 또는 [방어 레벨 감소] 1 부여": JSON choice 의 두 갈래를 다 읽어
    장부(대상에게 [방어 레벨 감소])와 같다고 봐야 한다 (choice 를 못 읽으면 'JSON missed an item' 으로 잘못 나옴)."""
    for k in ("9760:base:0.0", "9760:base:0.1"):
        assert by_key[k]["verdict"] == "same", by_key[k]


def test_stage_values_from_code(E):
    """이력서 "[신속] 1/2/3 (우울 보유 2/3/4)": 장부 `((2, 3, 4) if gl else (1, 2, 3))[lv]` 의 두 갈래를 단계 값으로 읽는다."""
    reg = E.registry([9062])[9062]
    assert (1.0, 2.0, 3.0) in reg["seqs"] and (2.0, 3.0, 4.0) in reg["seqs"]
