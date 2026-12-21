"""E.G.O 두 해석 대조 (tools/verify/v8_ego_lines.py, 2026-12-18): 엔진 설명문 읽기 vs Gemini 효과 JSON (manual/json_effects/egos.json).

- 스냅숏 시험: 줄마다 판정·까닭이 tests/verify/_v8_ego_lines_snapshot.json 과 같아야 한다. 엔진(score.py E.G.O 읽기, egosup)이나
  표가 바뀌면 깨진다. 바뀐 것이 의도라면 아래 명령으로 스냅숏을 다시 만든다.
- 줄 시험: 원문을 읽고 어느 쪽이 맞는지 확인한 줄 몇 개.
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "tools", "verify"))

SNAP = os.path.join(ROOT, "tests", "verify", "_v8_ego_lines_snapshot.json")
TABLE = os.path.join(ROOT, "manual", "json_effects", "egos.json")
REGEN = "python tools/verify/v8_ego_lines.py --table manual/json_effects/egos.json --snapshot tests/verify/_v8_ego_lines_snapshot.json"


def _static_buff_dir():
    try:
        src = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["sources"]["static"]
        return os.path.join(ROOT, src["dir"], src["static_path"], "buff")
    except (OSError, KeyError, ValueError):
        return None


_need = [os.path.join(ROOT, "data", "egos.json"), os.path.join(ROOT, "data", "identities.json"), TABLE, SNAP]
_missing = [p for p in _need if not os.path.exists(p)]
if not _static_buff_dir() or not os.path.isdir(_static_buff_dir()):
    _missing.append("sources/ (static buff maxStack)")
pytestmark = pytest.mark.skipif(bool(_missing), reason=f"입력 없음: {_missing}")


@pytest.fixture(scope="module")
def X():
    import v8_ego_lines as effcmp_ego
    return effcmp_ego


@pytest.fixture(scope="module")
def table(X):
    return X.load_json_side(table=TABLE)


@pytest.fixture(scope="module")
def rows(X, table):
    return X.compare_all(table)


def _ego_rows(X, table, eid):
    A = X.assumptions()
    egos = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8"))}
    e = egos[eid]
    return X.ego_rows(e, table["egos"][str(eid)], A, X.sup_cfg(A), X.id_names().get(e["sinner_kr"], ()))


def _row(rs, place_end, raw_start):
    hit = [r for r in rs if r["place"].endswith(place_end) and r["raw"].startswith(raw_start)]
    assert hit, f"줄 없음: {place_end} {raw_start}"
    return hit[0]


def test_snapshot(X, rows):
    want = json.load(open(SNAP, encoding="utf-8"))
    got = X.snapshot(rows)
    if got == want:
        return
    old, new = want["lines"], got["lines"]
    added = sorted(set(new) - set(old))
    fixed = sorted(set(old) - set(new))
    changed = sorted(k for k in set(old) & set(new) if old[k] != new[k])
    msg = ["E.G.O 두 해석 대조가 스냅숏과 다름.", f"판정 수: 전 {want['counts']} -> 지금 {got['counts']}"]
    if added:
        msg.append(f"새로 어긋난 줄 {len(added)}:")
        msg += [f"  + {k} => {new[k]}" for k in added[:25]]
    if fixed:
        msg.append(f"이제 같아진 줄(고쳐짐) {len(fixed)}:")
        msg += [f"  - {k} (전: {old[k]})" for k in fixed[:25]]
    if changed:
        msg.append(f"판정·까닭이 바뀐 줄 {len(changed)}:")
        msg += [f"  ~ {k}: {old[k]} -> {new[k]}" for k in changed[:25]]
    msg.append(f"의도한 변경이면 스냅숏을 다시 만든다: {REGEN}")
    pytest.fail("\n".join(msg), pytrace=False)


def test_table_and_snapshot_shape(X, table, rows):
    assert os.path.getsize(TABLE) < 400 * 1024
    assert len(table["egos"]) >= 100 and sum(len(v) for v in table["egos"].values()) > 1500
    vs = {X.vkey(r["verdict"]) for r in rows}
    assert vs <= set(X.VERDICTS)
    assert {r["cause"] for r in rows if r["cause"]} <= set(X.CAUSES)


def test_stale_text_vs_data_value(X, table):
    # 오혈읍루 침식 4번 코인 '[적중시] [파열] 1 부여': 원문(과 JSON)은 1 이지만 openlethe 원본 연결 3단계 stack 1, 4단계 stack 2.
    # 기준이 연결 4단계라 엔진(데이터 buffs, 2)이 맞고 설명문이 낮은 단계 문구다 -> value differs 로 잡혀야 한다.
    r = _row(_ego_rows(X, table, 20608), "2060821:coin4", "[적중시] [파열] 1 부여")
    assert r["verdict"] == "differ-content" and r["cause"] == "value differs"
    assert "tg 파열 2" in r["engine"] and "tg 파열 1" in r["json"]


def test_json_wrong_receiver(X, table):
    # 전기울음 '- 최대 질투 공명 수가 4 이상이면, 자신과 부여 대상에게 [질투 피해량 증가] 1 부여': '부여 대상' 은 머리 줄의
    # '[충전] 횟수가 가장 낮은 아군 1명' (+ 하위 줄로 최대 5명 늘어남). JSON 은 적(enemy)으로 적었다 -> JSON 이 틀림, 엔진(아군)이 맞음.
    r = _row(_ego_rows(X, table, 20506), "2050611:skill", "- 최대 질투 공명 수가 4 이상이면")
    assert r["verdict"] == "differ-content" and r["cause"] == "receiver differs"
    assert r["engine"].startswith("ally 질투 피해량 증가 1") and r["json"].startswith("tg 질투 피해량 증가 1")


def test_alt_group_and_same_line(X, table):
    # 오혈읍루 재사용 '[사용시] 자신의 [오혈]이 3 이상이면, 공격 가중치 +1, 기본 위력 +1' / '- 5 이상이면, 위 효과를 대신하여 공격 가중치 +3, 기본 위력 +3':
    # 머리 줄은 그 줄만의 값(+1), '대신' 하위 줄은 그 갈래가 켜졌을 때 묶음 값(+3). 엔진(조건 충족)은 묶음에서 +3 을 쓴다.
    rs = _ego_rows(X, table, 20608)
    head = _row(rs, "2060812:skill", "[사용시] 자신의 [오혈]이 3 이상이면")
    alt = _row(rs, "2060812:skill", "- 5 이상이면, 위 효과를 대신하여")
    assert head["engine"] == "base +1; weight +1" and alt["engine"] == "base +3; weight +3"
    assert "relaxed: same" in alt["json_relaxed"]
    # 마탄 '대상의 [화상] 수치 3당 피해량 +3% (최대 30%)': 두 쪽 다 +30% (조건 충족 최대치)
    r = next(r for r in rows_of(X, table) if r["ego"] == "마탄" and r["raw"].startswith("대상의 [화상] 수치 3당"))
    assert r["verdict"] == "same" and r["engine"] == "dmg +30%"


def rows_of(X, table):
    A = X.assumptions()
    out = []
    for e in json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8")):
        if e["name_kr"] == "마탄":
            out += X.ego_rows(e, table["egos"][str(e["id"])], A, X.sup_cfg(A), X.id_names().get(e["sinner_kr"], ()))
    return out


# ---- 발견: 엔진(E.G.O 설명문·데이터 읽기)이 틀린 줄 (2026-12-18 V8 보강, 원문을 읽고 판정). 엔진을 고치면 XPASS -> strict 실패,
# 그때 xfail 을 떼고 스냅숏을 다시 만든다. V8 첫 보고의 'E.G.O: 엔진이 잘못 읽은 줄은 없다' 는 단순 부여 표본(323줄)만 본 결과였다.

@pytest.mark.xfail(strict=True, reason="발견: 20507 갈망-미르칼라 뫼르소 침식 1·2코인 '[적중시] 자신과 대상에게 [출혈] 3 부여' — "
                   "데이터 target 'Both' 가 side 'other' 가 되어 score.ego_buffs 가 버림 (인격은 sim.py 가 Both 를 다룸). 적 [출혈] 3 이 통째로 빠짐. "
                   "같은 원인: 카포테(20504, 20804)·홍염살(20803) 침식의 RandomUnit/EveryUnit 적 몫")
def test_20507_both_target_enemy_part(X, table):
    r = _row(_ego_rows(X, table, 20507), "2050721:coin1", "[적중시] 자신과 대상에게 [출혈] 3 부여")
    assert "tg 출혈 3" in r["engine"], r


@pytest.mark.xfail(strict=True, reason="발견: 20910 거울촉각 로쟈 각성 3코인 '[적중시] [공격 레벨 감소 ] 2 부여' — 원문 괄호 안 끝 공백 때문에 "
                   "egosup 의 이름 정규식이 안 맞아 부여가 빠짐 (침식 3코인 '… 3 부여', 크리스마스 악몽 패시브도 같은 꼴)")
def test_20910_stray_space_in_brackets(X, table):
    r = _row(_ego_rows(X, table, 20910), "2091011:coin3", "[적중시] [공격 레벨 감소 ] 2 부여")
    assert "tg 공격 레벨 감소 2" in r["engine"], r


@pytest.mark.xfail(strict=True, reason="발견: 20307 갈망-미르칼라 돈키호테 침식 '대상의 [출혈]이 10 이상이면 코인 위력 -1', "
                   "'[누적 소모 혈찬]이 200 이상이면 코인 위력 -1' — build.parse_mods 가 음수를 건너뛰어 '조건 모두 충족' 가정에서 "
                   "보너스만 세고 벌점은 안 셈 (코인 위력 2 과대)")
def test_20307_negative_coin_power(X, table):
    r = _row(_ego_rows(X, table, 20307), "2030721:skill", "대상의 [출혈]이 10 이상이면 코인 위력 -1")
    assert "coin -1" in r["engine"], r


@pytest.mark.xfail(strict=True, reason="발견: 20309 사랑과 증오의 이름으로 돈키호테 각성 2코인 '- 자신에게 [마법소녀 등장!]이 있으면, [파열] 횟수 1 증가' — "
                   "데이터 자리표시 -1 을 0 으로 세어 횟수 1 이 빠짐 (침식 '[침잠] 횟수 1' 도 같은 꼴)")
def test_20309_placeholder_count(X, table):
    r = _row(_ego_rows(X, table, 20309), "2030911:coin2", "- 자신에게 [마법소녀 등장!]이 있으면, [파열] 횟수 1 증가")
    assert "tg 파열 횟수 1" in r["engine"], r


@pytest.mark.xfail(strict=True, reason="발견: 20701 시체자루 히스클리프 패시브 '다른 아군이 적을 처치하면 다음 턴 시작 시 공격 위력 증가 1, 신속 1을 얻음' — "
                   "얻는 쪽은 E.G.O 를 쓴 자신인데 egosup.recipients 가 줄에 '아군' 만 있으면 아군 지원 1명으로 셈")
def test_20701_self_gain_not_ally_support(X, table):
    rs = [r for r in _ego_rows(X, table, 20701) if r["place"].endswith("passive:2070111") and r["raw"].startswith("다른 아군이 적을 처치하면")]
    assert rs and not rs[0]["engine"].startswith("ally"), rs
