"""V5 원본 판 대조 (2026-12-18 검증 V5).

1) 지금 sources/ 가 data/sources.json 에 적힌 커밋인지 (다른 판이면 V5 대조 전체가 다른 원본과 견주게 된다).
2) LIMBUS_V5_LATEST=<최신 openlethe·story-data 를 받은 폴더> 를 주면, 기록된 원본(+손 입력)과 최신 공식 원본을 같은 독립 판독기로 읽어
   - 손 입력(manual/static) 항목이 공식 원본에 올라왔을 때 손 입력값이 공식값과 같은지
   - 그 밖에 바뀐 수치가 무엇인지(지금은 소속 표식 unit_keywords 만), 그 바뀐 값을 쓰는 문구가 있는지
   를 본다. 표: python tools/verify/v5_drift.py <최신 원본 폴더>.
"""
import json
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
    """최신 원본에만 있거나 기록된 원본(+손 입력)에만 있는 인격·E.G.O·기프트가 없다 (새 패치 항목은 손 입력으로 이미 들어가 있다)."""
    res, _o, _n = drift
    assert res["only_new"] == {"identities": [], "egos": [], "gifts": []}, res["only_new"]
    assert res["only_old"] == {"identities": [], "egos": [], "gifts": []}, res["only_old"]


@need_latest
def test_손입력_항목이_공식_원본에_올라왔다(drift):
    """12/10 패치 손 입력 항목(인격 10516·11018, E.G.O 20811, 기프트 9303~9313)이 최신 공식 원본에 모두 있다 -> 다시 받으면 손 입력은 안 쓰인다."""
    res, _o, _n = drift
    got = {k: sorted(v, key=int) for k, v in res["manual_vs_official"].items()}
    assert got.get("identities") == ["10516", "11018"] and got.get("egos") == ["20811"], got
    assert got.get("gifts") == [str(i) for i in range(9303, 9314)], got


@need_latest
@pytest.mark.xfail(strict=True, reason="발견: 연심에서 손으로 옮긴 12/10 인격 2명은 위력·코인·속도·체력·내성은 공식과 같지만 스킬 부여 데이터 일부가 빠짐 "
                   "(10516 흑수 - 사 필두: [뱀 독]·[합 위력 감소]·[방어 레벨 감소]·[주살【독】]·[사완]·[호흡], 11018 취수야객: [신속]·[취약]·[낭랑[浪浪]]·[호흡] 등, "
                   "1101804 합 가능 true -> 공식 false), E.G.O 20811 패시브 해금 동기화 1 -> 공식 2, 기프트 9303~9313 은 공식에서 현재 드롭 풀. "
                   "공식 값으로 다시 계산하면 흑수 - 사 필두 종합 11위 -> 6위, 취수야객 15위 -> 13위 (호흡 부여 +1), 덱 '호흡' 13위 -> 11위 (A)")
def test_손입력_수치가_공식과_같다(drift):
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
def test_최신_원본에서_바뀐_수치는_소속_표식뿐(drift):
    """손 입력 밖 항목에서 11/26 -> 최신 사이에 바뀐 수치는 unit_keywords(동부·보필하는 자·통치하는 자 표식) 뿐이고,
    지금 data 의 어떤 문구도 그 표식 이름을 쓰지 않아 점수·시뮬 영향이 없다. 바뀐 문구는 영문 이름뿐."""
    res, _o, _n = drift
    paths = {p for kind, d in res["changed_num"].items() for rows in d.values() for p, *_x in rows}
    assert paths <= {"num.unit_keywords"}, sorted(paths)
    tpaths = {p.split(".")[-1] for kind, d in res["changed_text"].items() for rows in d.values() for p, *_x in rows}
    assert tpaths <= {"name_en", "title_en"}, sorted(tpaths)
    words = ("동부>", "<동부", "동부 소속", "보필하는 자", "통치하는 자")
    used = []
    for f in ("identities.json", "egos.json", "gifts.json"):
        t = json.dumps(R.data(f), ensure_ascii=False)
        used += [(f, w) for w in words if w in t]
    assert used == [], used
