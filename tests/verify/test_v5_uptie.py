"""V5 원본 독립 재추출 대조 — 동기화 1~3 단계 (2026-12-18 검증 V5).

도상구축(craft_sync.py)은 config 의 uptie 를 1·2·3 으로 바꿔 build.py 부터 다시 돌린다. 그 단계의 build 결과도 원본과 같은지:
작업 폴더에 build.py 를 동기화 u 로 돌리고(craft_sync 와 같은 꼴: 코드·손 입력 복사, 원본은 링크), 독립 판독기(_v5_raw)의 동기화 u 기대값과
모든 인격의 기본 수치·스킬 슬롯·스킬 수치·패시브·문구를 견준다. 동기화 단계 병합 규칙(빈 coinList = 변경 없음, 단계 <= u 중 가장 높은 항목)이
4 말고 다른 단계에서도 맞는지 보는 것이 목적이다.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

import _v5_cmp as C
import _v5_raw as R


def _fmt(rows, n=10):
    return "\n".join(repr(r)[:300] for r in rows[:n]) + (f"\n... 외 {len(rows) - n}건" if len(rows) > n else "")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = {}
    for u in (1, 2, 3):
        w = str(tmp_path_factory.mktemp(f"u{u}"))
        os.makedirs(os.path.join(w, "sources"))
        for d in ("pipeline", "manual"):
            shutil.copytree(os.path.join(R.ROOT, d), os.path.join(w, d), ignore=shutil.ignore_patterns("__pycache__", "flow"))
        os.makedirs(os.path.join(w, "data"))
        for s in ("openlethe", "story-data"):
            os.symlink(os.path.join(R.SRC, s), os.path.join(w, "sources", s))
        cfg = json.load(open(os.path.join(R.ROOT, "config.json"), encoding="utf-8"))
        cfg["assumptions"]["uptie"] = u
        json.dump(cfg, open(os.path.join(w, "config.json"), "w", encoding="utf-8"), ensure_ascii=False)
        r = subprocess.run([sys.executable, os.path.join(w, "pipeline", "build.py")], cwd=w, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-1000:]
        out[u] = json.load(open(os.path.join(w, "data", "identities.json"), encoding="utf-8"))
    return out


@pytest.fixture
def at(monkeypatch):
    def set_(u):
        monkeypatch.setattr(R, "uptie", lambda: (u, 4))
    return set_


MANUAL = {p["id"] for _f, p in R.manual().get("personality", [])}


def slot_rows(i, u):
    """동기화 u 의 덱 스킬: 원본 requireIDList 의 CheckAwakenLevelN <= u 인 스킬만 (S3 는 보통 동기화 3 해금). 매수 많은 순 S1~."""
    p = R.personalities()[i["id"]]
    deck = [(a["skillId"], a.get("number", 0)) for a in p.get("attributeList", []) if a.get("number", 0) > 0
            and R.awaken_req(R.skills()[a["skillId"]].get("requireIDList")) <= u]
    order = sorted(range(len(deck)), key=lambda j: (-deck[j][1], j))
    exp = [(deck[j][0], deck[j][1], f"S{n + 1}") for n, j in enumerate(order)]
    got = [(s["id"], s["deck_count"], s["slot"]) for s in i["skills"]]
    return [] if exp == got else [(i["id"], "deck", exp, got)]


@pytest.mark.parametrize("u", [1, 2, 3])
def test_동기화_단계별_인격_수치(built, at, u):
    """동기화 u: 속도(u 번째), 시작 버프·정신력 조건(단계 <= u), 해금된 덱 스킬 슬롯, 모든 스킬의 위력·코인·부여 버프, 패시브 목록·조건.
    손 입력 인격은 빼고 본다 (12/21 부터 손 입력 없음: 12/10 패치 인격 10516·11018 도 원본에서 와서 여기 든다)."""
    at(u)
    I = [i for i in built[u] if i["id"] not in MANUAL]
    rows = [r for i in I for r in C.identity_rows(i)]
    rows += [r for i in I for r in slot_rows(i, u)]
    rows += [r for i in I for s in C.all_identity_skills(i) for r in C.skill_rows(i["id"], s, u)]
    rows += [r for i in I for r in C.passive_rows(i)]
    assert len(I) >= 197
    assert rows == [], _fmt(rows)


# 12/10 패치 인격 10516 흑수 - 사 필두·11018 취수야객. 12/21 까지는 손 입력(manual/static/20261210.json)이 스킬 skillData 를 동기화 4 하나만
# 넣어서 동기화 1~3 build 에 스킬이 하나도 없었다 (발견, 도상구축 craft_sync.json s1~s3 가 -4.1~-4.4 로 바닥). 공식 원본(openlethe 83f5838)으로
# 바꾼 뒤에는 단계 1~4 가 다 있으므로 위 테스트(MANUAL 이 비어 두 인격도 포함)와 이 테스트가 통과해야 한다.
NEW_1210 = {10516, 11018}


@pytest.mark.parametrize("u", [1, 2, 3])
def test_동기화_단계별_12월10일_인격_스킬(built, at, u):
    """12/10 패치 인격 두 명이 동기화 1~3 build 에도 있고, 덱 스킬 슬롯·모든 스킬 수치가 그 단계 원본과 같다 (손 입력이 아니라 원본에서 옴)."""
    at(u)
    I = [i for i in built[u] if i["id"] in NEW_1210]
    assert {i["id"] for i in I} == NEW_1210 and not any(i.get("manual") for i in I)
    rows = [r for i in I for r in slot_rows(i, u)]
    rows += [r for i in I for s in C.all_identity_skills(i) for r in C.skill_rows(i["id"], s, u)]
    assert all(i["skills"] for i in I)
    assert rows == [], _fmt(rows)


@pytest.mark.parametrize("u", [1, 2, 3])
def test_동기화_단계별_문구(built, at, u):
    """동기화 u: 스킬·코인·패시브 문구가 현지화 levelList 의 단계 <= u 중 가장 높은 문구와 같다."""
    at(u)
    I = [i for i in built[u] if i["id"] not in MANUAL]
    rows = [r for i in I for s in C.all_identity_skills(i) for r in C.skill_text_rows(i["id"], s, u)]
    rows += [r for i in I for r in C.passive_text_rows(i)]
    assert rows == [], _fmt(rows)


def test_동기화_단계가_실제로_값을_바꾼다(built):
    """대조가 헛돌지 않게: 동기화 1 과 4 사이에 기본 위력·코인이 다른 스킬이 수백 개, 서포트 패시브는 동기화 1·2 에 없다."""
    four = {s["id"]: s for i in C.ids() for s in C.all_identity_skills(i)}
    one = {s["id"]: s for i in built[1] for s in C.all_identity_skills(i)}
    diff = [k for k in one if k in four and (one[k]["base_power"], [c["power"] for c in one[k]["coins"]]) != (four[k]["base_power"], [c["power"] for c in four[k]["coins"]])]
    assert len(diff) >= 300, len(diff)
    assert sum(1 for i in built[2] if i["support_passives"]) == 0
    assert sum(1 for i in built[3] if i["support_passives"]) >= 199
