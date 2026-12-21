"""V5 원본 독립 재추출 대조 — 거울 던전 E.G.O 기프트 (2026-12-18 검증 V5).

openlethe ego-gift-mirrordungeon(hidden 파일 제외, README)·mirror-dungeon-common-data·mirrordungeon-egogift-droppool·
mirrordungeon-theme-floor 와 story-data KR_EGOgift_*·KR_EgoGiftCategory·KR_MirrorDungeonTheme*, manual/static 손 입력을
독립 판독기로 읽어 data/gifts.json 의 모든 기프트를 견준다. gifts.py 는 import 하지 않는다.
"""
import glob
import os
from functools import lru_cache

import _v5_raw as R

SIN7 = {"CRIMSON": "분노", "SCARLET": "색욕", "AMBER": "나태", "SHAMROCK": "탐식", "AZURE": "우울", "INDIGO": "오만", "VIOLET": "질투"}


@lru_cache(None)
def raw_gifts():
    out = {}
    for f in sorted(glob.glob(os.path.join(R.ST, "ego-gift-mirrordungeon", "*.json"))):
        if os.path.basename(f).startswith("hidden"):
            continue
        for g in R.read(f).get("list", []):
            out.setdefault(g["id"], g)
    man = set()
    for _f, g in R.manual().get("ego-gift-mirrordungeon", []):
        if g["id"] not in out:
            out[g["id"]] = g
            man.add(g["id"])
    return out, frozenset(man)


@lru_cache(None)
def md_common():
    """현재 거울 던전: currentDungeonId 가 가장 큰 공용 데이터 (파일 이름 정렬에 기대지 않는다)."""
    cs = [R.read(f) for f in glob.glob(os.path.join(R.ST, "mirror-dungeon-common-data", "*.json"))]
    return max(cs, key=lambda c: c.get("currentDungeonId", 0))


def ours():
    return {g["id"]: g for g in R.data("gifts.json")["gifts"]}


def _fmt(rows, n=10):
    return "\n".join(repr(r)[:300] for r in rows[:n]) + (f"\n... 외 {len(rows) - n}건" if len(rows) > n else "")


def test_기프트_목록():
    """한국어 문구가 있는 원본 기프트(hidden 파일 제외) + 손 입력 = data/gifts.json."""
    raw, _ = raw_gifts()
    loc = R.loc("kr", "EGOgift_*")[0]
    exp = {i for i in raw if i in loc}
    got = set(ours())
    assert exp == got, (sorted(exp - got)[:10], sorted(got - exp)[:10])
    assert R.data("gifts.json")["meta"]["mirror_dungeon"] == md_common()["currentDungeonId"]


def test_현재_시즌_등장_풀의_기프트는_모두_있다():
    """현재 거울 던전 드롭 풀의 기프트가 hidden 파일 제외 규칙 때문에 빠지지 않았다 (모두 data 에 있고 current=True)."""
    md = md_common()["currentDungeonId"]
    pool = set()
    for p in R.read(os.path.join(R.ST, "mirrordungeon-egogift-droppool", f"mirrordungeon-egogift-droppool-{md}.json")).get("list", []):
        pool |= set(p["egoGifts"])
    G = ours()
    assert pool and pool <= set(G), sorted(pool - set(G))[:10]
    assert all(G[i]["current"] for i in pool)
    _, man = raw_gifts()
    assert {i for i, g in G.items() if g["current"]} == pool | set(man)


def test_기프트_수치와_문구():
    """이름(태그 제거·[키] 치환), 키워드(KR_EgoGiftCategory 이름), 등급(TIER 태그), 죄악, 가격, 강화 단계별 설명, 시작 기프트, 하드 전용, 테마 팩, 조합식."""
    raw, man = raw_gifts()
    loc = R.loc("kr", "EGOgift_*")[0]
    cat = {k: v["name"] for k, v in R.loc("kr", "EgoGiftCategory")[0].items()}
    themes = {k: v["name"] for k, v in R.loc("kr", "MirrorDungeonTheme*")[0].items()}
    kw = R.kw_kr()
    common = md_common()
    start = {i for p in common.get("startEgoGiftPools", []) for i in p["normalpool"] + p.get("buffpool", [])}
    fixed = common["egoGiftCombineFixedTable"]
    hard = set(fixed.get("nonAcquireableInEasyIds", [])) | {i for _f, i in R.manual().get("hard_only", []) if i in man}
    theme_of = {}
    floors = [t for f in glob.glob(os.path.join(R.ST, "mirrordungeon-theme-floor", "*.json")) for t in R.read(f).get("list", [])]
    for t in floors + [t for _f, t in R.manual().get("mirrordungeon-theme-floor", [])]:
        for i in t.get("specificEgoGiftPool", []):
            theme_of.setdefault(i, set()).add(themes.get(t["id"], t.get("desc", str(t["id"]))))
    name = lambda i: R.clean(loc[i]["name"], kw) if i in loc else str(i)
    recipes = {}
    for r in fixed.get("combineFixed", []):
        lst = recipes.setdefault(r["resultEgoGiftId"], [])
        if r["requiredEgoGiftIds"] not in lst:
            lst.append(r["requiredEgoGiftIds"])
    tiers = {"TIER_1": "1", "TIER_2": "2", "TIER_3": "3", "TIER_4": "4", "TIER_5": "5", "TIER_EX": "EX"}
    bad = []
    for gid, g in ours().items():
        r = raw[gid]
        levels = [R.clean(loc[u["localizeID"]].get("desc", ""), kw) for u in r.get("upgradeDataList", [{"localizeID": gid}]) if u["localizeID"] in loc] \
            or [R.clean(loc[gid].get("desc", ""), kw)]
        exp = {"name": name(gid), "keyword": cat.get(r.get("keyword") or "None", r.get("keyword") or "None"),
               "tier": next((tiers[t] for t in r.get("tag", []) if t in tiers), ""), "sin": SIN7.get(r.get("attributeType"), ""),
               "price": r.get("price"), "start": gid in start, "hard_only": gid in hard, "themes": theme_of.get(gid, set()),
               "levels": levels, "recipes": [[name(i) for i in q] for q in recipes.get(gid, [])]}
        got = dict(g, themes=set(g["themes"]))
        for k, v in exp.items():
            if got[k] != v:
                bad.append((gid, k, v, got[k]))
    assert bad == [], _fmt(bad)


def test_기프트_강화_단계_수():
    """강화 단계 설명 수 = 원본 upgradeDataList 길이 (한국어 문구가 있는 단계). 1~3단계."""
    raw, _ = raw_gifts()
    loc = R.loc("kr", "EGOgift_*")[0]
    for gid, g in ours().items():
        n = sum(1 for u in raw[gid].get("upgradeDataList", []) if u["localizeID"] in loc) or 1
        assert len(g["levels"]) == n and 1 <= n <= 3, gid
