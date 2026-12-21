"""V5 원본 판 대조 (2026-12-18 검증 V5).

1) 지금 sources/ 가 data/sources.json 에 적힌 커밋인지 (다른 판이면 V5 대조 전체가 다른 원본과 견주게 된다).
2) LIMBUS_V5_LATEST=<최신 openlethe·story-data 를 받은 폴더> 를 주면, 기록된 원본(+손 입력)과 최신 공식 원본을 같은 독립 판독기로 읽어
   - 손 입력(manual/static) 항목이 공식 원본에 올라왔을 때 손 입력값이 공식값과 같은지
   - 그 밖에 바뀐 수치·문구가 무엇인지
   를 본다. 표: python tools/verify/v5_drift.py <최신 원본 폴더>.

2026-12-21: 기록된 원본을 openlethe 83f5838(12/12)·story-data 698fcc4(12/17)로 옮기고, 12/10 패치 손 입력(manual/static/20261210*.json)을
지웠다 (공식 원본에 인격 10516·11018, E.G.O 20811, 기프트 9303~9313 이 모두 올라옴). 그래서 기록된 원본 = 최신이면 차이가 0 이어야 하고,
최신이 앞서면 아래 테스트가 새로 생긴 항목·바뀐 칸을 알린다.
"""
import os
import subprocess
import sys

import pytest

import _v5_raw as R

LATEST = os.environ.get("LIMBUS_V5_LATEST")
TOOLS = os.path.join(R.ROOT, "tools", "verify")
need_latest = pytest.mark.skipif(not LATEST, reason="LIMBUS_V5_LATEST (최신 원본 폴더) 가 있을 때만")


def _head(path):
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def test_원본_체크아웃이_기록된_커밋():
    """sources/openlethe·story-data 의 HEAD 가 data/sources.json 의 커밋과 같다. fetch.py·run.py 는 최신으로 옮기므로,
    검증 전에는 `git -C sources/openlethe checkout <commit>` (story-data 도) 로 맞춘다."""
    src = R.data("sources.json")
    got = {"static": _head(os.path.join(R.SRC, "openlethe")), "localize_kr": _head(os.path.join(R.SRC, "story-data"))}
    if not all(got.values()):
        pytest.skip("sources/ 가 git 체크아웃이 아님")
    assert got == {k: src[k]["commit"] for k in got}, got


@pytest.fixture(scope="module")
def drift():
    sys.path.insert(0, TOOLS)
    import v5_drift as D
    old, new = D.snap(None, True), D.snap(LATEST, False)
    return D.compare(old, new), old, new


@need_latest
def test_최신_원본에_새로_생기거나_빠진_항목(drift):
    """최신 원본에만 있거나 기록된 원본(+손 입력)에만 있는 인격·E.G.O·기프트가 없다 (새 패치 항목이 나오면 원본을 다시 받거나 손 입력으로 넣는다)."""
    res, _o, _n = drift
    assert res["only_new"] == {"identities": [], "egos": [], "gifts": []}, res["only_new"]
    assert res["only_old"] == {"identities": [], "egos": [], "gifts": []}, res["only_old"]


@need_latest
def test_공식_원본에_올라온_손입력이_남아_있지_않다(drift):
    """손 입력(manual/static) 항목 가운데 최신 공식 원본에 같은 id 가 있는 것이 없다. 있으면 build 는 원본을 쓰지만
    (손 입력은 안 쓰임) 손 입력 파일·data/sources.json 의 manual 기록이 남아 헷갈리므로 원본을 다시 받고 그 파일을 지운다.
    12/18 검증 때는 12/10 패치 손 입력(인격 10516·11018, E.G.O 20811, 기프트 9303~9313)이 모두 여기 걸렸고 12/21 에 지웠다."""
    res, _o, _n = drift
    assert {k: sorted(v, key=int) for k, v in res["manual_vs_official"].items() if v} == {}


@need_latest
def test_손입력_수치가_공식과_같다(drift):
    """손 입력 항목이 공식 원본에 올라왔다면 손 입력 수치가 공식과 같다.
    12/18 검증 발견(그때 xfail): 연심에서 손으로 옮긴 12/10 인격 2명은 위력·코인·속도·체력·내성은 공식과 같지만 스킬 부여 데이터 일부가 빠짐
    (10516 흑수 - 사 필두: [뱀 독]·[합 위력 감소]·[방어 레벨 감소]·[주살【독】]·[사완]·[호흡], 11018 취수야객: [신속]·[취약]·[낭랑[浪浪]]·[호흡] 등,
    1101804 합 가능 true -> 공식 false), E.G.O 20811 패시브 해금 동기화 1 -> 공식 2, 기프트 9303~9313 은 공식에서 현재 드롭 풀.
    12/21 손 입력을 지우고 공식 원본으로 바꿔 풀림."""
    res, _o, _n = drift
    bad = {f"{kind}/{k}": [p for p, *_x in v["num"]] for kind, d in res["manual_vs_official"].items() for k, v in d.items() if v["num"]}
    assert bad == {}


@need_latest
def test_손입력_기본_수치는_공식과_같다(drift):
    """손 입력의 위력·코인(연산·위력·파괴 불가)·속도·체력·내성·흐트러짐·덱 매수·패시브 목록은 공식과 같다
    (다른 곳은 코인 스크립트·부여 버프·합 가능·패시브 해금 단계·키워드 순서·드롭 풀 여부만)."""
    res, _o, _n = drift
    allowed = ("coin_scripts", "give", "can_clash", "min_uptie", "num.keywords", "num.current")
    bad = [(kind, k, p, a, b) for kind, d in res["manual_vs_official"].items() for k, v in d.items() for p, a, b in v["num"]
           if not any(x in p for x in allowed)]
    assert bad == [], bad[:10]


@need_latest
def test_기록된_원본과_최신_원본_사이_바뀐_수치_문구(drift):
    """손 입력 밖 항목에서 기록된 원본과 최신 원본 사이에 바뀐 수치·문구가 없다 (12/21 기록 원본 = 최신 83f5838·698fcc4).
    최신이 앞서면 바뀐 칸을 알린다: 표(python tools/verify/v5_drift.py <최신 원본 폴더>)를 보고 원본을 다시 받을지 정한다.
    참고로 11/26(281f0bf) -> 12/12(83f5838) 사이에는 인격 36명의 unit_keywords(동부·보필하는 자·통치하는 자 표식)와 영문 이름만 바뀌었었다."""
    res, _o, _n = drift
    paths = {p for kind, d in res["changed_num"].items() for rows in d.values() for p, *_x in rows}
    assert paths == set(), sorted(paths)
    tpaths = {p.split(".")[-1] for kind, d in res["changed_text"].items() for rows in d.values() for p, *_x in rows}
    assert tpaths == set(), sorted(tpaths)
