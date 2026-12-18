"""V5 원본 독립 재추출 대조 — E.G.O (2026-12-18 검증 V5).

원본 ego/*.json·skill/*.json(+ manual/static 손 입력)을 독립 판독기로 읽어 data/egos.json 의 등급, 죄악 비용, 내성,
각성·침식·재사용 각성 스킬(위력·코인·정신력 소모·가중치), 각성 패시브를 견준다. 동기화(threadspin)는 config 의 4.
"""
import _v5_cmp as C
import _v5_raw as R

T = R.uptie()[1]


def _fmt(rows, n=12):
    return "\n".join(repr(r) for r in rows[:n]) + (f"\n... 외 {len(rows) - n}건" if len(rows) > n else "")


def test_ego_목록이_원본과_같다():
    """현지화 이름이 있고 hidden 이 아니며 비용(requirementList)이 있는 원본 E.G.O + 손 입력 = data (빠짐·더함 없음)."""
    exp, got = set(C.expected_ego_ids()), {e["id"] for e in C.egos()}
    assert exp - got == set() and got - exp == set(), (sorted(exp - got), sorted(got - exp))


def test_ego_숨김_항목은_빠졌다():
    """원본 hidden E.G.O (201011 등 5개, 비용·내성 없음)는 data 에 없다."""
    hidden = {eid for eid, e in R.egos().items() if e.get("hidden")}
    assert len(hidden) >= 5
    assert hidden & {e["id"] for e in C.egos()} == set()


def test_ego_등급_비용_내성_스킬():
    """등급(egoType), 죄악 비용(requirementList)·합계·한국어 키, 죄악 내성 9종, 각성·침식·재사용 각성 스킬 id 와 각 스킬 수치 전부."""
    rows = [r for e in C.egos() for r in C.ego_rows(e)]
    assert rows == [], _fmt(rows)


def test_ego_정신력_소모는_각성_스킬_mpUsage():
    """E.G.O 정신력 소모 = 각성 스킬의 mpUsage (동기화 4 병합). 침식은 비용 없이 발동하므로 따로 보지 않는다."""
    bad = []
    for e in C.egos():
        d = R.level_merge(R.skills()[e["awakening"]["id"]]["skillData"], T)
        if d.get("mpUsage", 0) != e["awakening"]["sp_cost"]:
            bad.append((e["id"], d.get("mpUsage"), e["awakening"]["sp_cost"]))
    assert bad == []
    assert sum(1 for e in C.egos() if e["awakening"]["sp_cost"] > 0) >= 100


def test_ego_재사용_각성_스킬():
    """additionalList 의 다른 각성 스킬(재사용 E.G.O: 홍루 오혈읍루, 그레고르 눈부시지 않은 영광, 파우스트 구멍)이 awakening_next 에 있다."""
    nxt = {e["id"]: [s["id"] for s in e["awakening_next"]] for e in C.egos() if e["awakening_next"]}
    assert len(nxt) == 3, nxt


def test_ego_각성_패시브():
    """awakeningPassiveList 패시브의 이름·설명·조건이 원본 그대로 (조건: 공명/보유, 죄악, 개수)."""
    rows = [r for e in C.egos() for r in C.ego_passive_rows(e)]
    assert rows == [], _fmt(rows)


def test_ego_스킬_문구():
    """각성·침식 스킬 이름·설명·코인 설명이 story-data KR 문구와 같다 (서식 태그 제거, [영문 키] -> [한국어 이름] 후)."""
    rows = [r for e in C.egos() for s in C.ego_skills(e) for r in C.skill_text_rows(e["id"], s, T)]
    assert rows == [], _fmt(rows)


def test_ego_수동_입력은_원본에_없는_id_만():
    """manual/static 의 E.G.O(20811 오혈읍루 이스마엘)는 원본에 같은 id 가 없을 때만 쓰이고, data 에 manual 표시가 붙는다."""
    st, _ = R.static("ego")
    for _f, e in R.manual().get("ego", []):
        d = next(x for x in C.egos() if x["id"] == e["id"])
        assert (e["id"] in st) == (not d.get("manual")), e["id"]
