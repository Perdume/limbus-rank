"""V6 산출물 일관성 검증 공용 (2026-12-18): 커밋된 data/·viewer/ 산출물을 한 번만 읽어 두고, README·config 식으로 다시 계산하는 함수.

- 읽기만 한다. data/·viewer/ 에 쓰지 않는다.
- 다시 계산한 값과 저장된 값의 최대 절대 오차는 record() 로 모아 LIMBUS_VERIFY_OUT/v6_recompute.json 에 남긴다 (보고서용).
"""
import csv
import functools
import glob
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
D = os.path.join(ROOT, "data")
V = os.path.join(ROOT, "viewer")
OUT = os.environ.get("LIMBUS_VERIFY_OUT", "/tmp/limbus_verify_out")

SINS = ("분노", "색욕", "나태", "탐식", "우울", "오만", "질투")
KWS = ("화상", "출혈", "진동", "파열", "침잠", "호흡", "충전")
EGO_GRADES = ("ZAYIN", "TETH", "HE", "WAW")


@functools.lru_cache(maxsize=None)
def load(rel):
    """ROOT 기준 상대 경로의 JSON."""
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


@functools.lru_cache(maxsize=None)
def csv_rows(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def config():
    return load("config.json")


def metrics():
    return load("data/metrics.json")


def rows():
    """data/metrics.json 인격 행 (짝 인격을 합친 198행)."""
    return metrics()["identities"]


@functools.lru_cache(maxsize=None)
def by_id():
    return {r["id"]: r for r in rows()}


@functools.lru_cache(maxsize=None)
def raw_ids():
    """data/identities.json (짝 인격을 합치기 전 원본 199개)."""
    return {i["id"]: i for i in load("data/identities.json")}


@functools.lru_cache(maxsize=None)
def egos_raw():
    return {e["id"]: e for e in load("data/egos.json")}


@functools.lru_cache(maxsize=None)
def sim_rows():
    return {o["id"]: o for o in load("data/sim.json")}


@functools.lru_cache(maxsize=None)
def pair_alias():
    """짝 인격 원본 id -> 합친 행 id (합친 행 자신도 포함)."""
    out = {}
    for r in rows():
        for p in str(r.get("pair_ids") or "").split("/"):
            if p:
                out[int(p)] = r["id"]
    return out


def merged_ids():
    return set(by_id())


def slots(i):
    return by_id()[i].get("slots", 1)


def sinners_of(i):
    return set(by_id()[i]["sinner"].split("·"))


def viewer_metrics():
    return load("viewer/metrics.json")


@functools.lru_cache(maxsize=None)
def decks():
    """게시된 덱 (score --feedback 이 쓴 viewer/metrics.json 의 decks = deck_tiers.csv 와 같은 실행)."""
    return viewer_metrics()["decks"]


def tier_of(pos, n):
    """README '티어': 점수 순 백분위, 상위 10% S, 30% A, 60% B, 85% C, 나머지 D (score.py tier_of 와 같은 식)."""
    q = pos / max(1, n)
    return "S" if q < 0.10 else "A" if q < 0.30 else "B" if q < 0.60 else "C" if q < 0.85 else "D"


def zscores(rs, key):
    """score.zscores 와 같은 모집단 표준화 (None 은 0)."""
    vals = [r[key] for r in rs if r.get(key) is not None]
    mu = sum(vals) / len(vals)
    sd = math.sqrt(sum((x - mu) ** 2 for x in vals) / len(vals)) or 1.0
    return {r["id"]: ((r[key] - mu) / sd if r.get(key) is not None else 0.0) for r in rs}


def mean_sd(vals):
    vals = list(vals)
    mu = sum(vals) / len(vals)
    return mu, math.sqrt(sum((x - mu) ** 2 for x in vals) / len(vals))


def sim_value(r, o, k, A):
    """score.py simv 와 같은 식 (README '전투 시뮬레이션 3단계': 피해 log(1 + 턴당 직접 피해 x 광역), 키워드 log(1 + 키워드 값), 합 보통·강한 적 평균, 지원 턴당 팀 기여)."""
    if k == "dmg":
        aoe = 1 + A.get("aoe_value", 0.3) * min(max((r.get("aoe_ratio") or 1) - 1, 0), 2)
        stg = (o.get("sim_stg_team") or 0.0) - (o.get("sim_stg_kw") or 0.0)
        return math.log1p(max(0.0, o["sim_dmg"] * aoe + stg))
    if k == "kw":
        return math.log1p(max(0.0, o["sim_kwv"]))
    if k in ("surv", "sup"):   # 생존, 팀 기여 (턴당 피해로 환산)
        return o.get("sim_" + k)
    return ((o["sim_clash"] or 0) + (o["sim_clash_strong"] or 0)) / 2


def sim_weight(o, A):
    """README: w = sim_weight x 해석한 조건 비율 x (팀 공용 자원 인격 0.5)."""
    return A.get("sim_weight", 0.4) * (1 - (o.get("sim_unparsed") or 0)) * (0.5 if o.get("sim_shared") else 1)


def kslope():
    """score.py K_SLOPE: score_solo 를 log(시뮬 턴당 피해 sim_total) 에 회귀한 기울기 (sim_total > 0 인 인격)."""
    S = sim_rows()
    ok = [r for r in rows() if (S.get(r["id"], {}).get("sim_total") or 0) > 0]
    xs = [math.log(S[r["id"]]["sim_total"]) for r in ok]
    ys = [r["score_solo"] for r in ok]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sum((x - mx) ** 2 for x in xs) or 1)


def flow_ids():
    return {int(os.path.basename(p)[:-3]) for p in glob.glob(os.path.join(D, "flow", "*.md")) if os.path.basename(p)[:-3].isdigit()}


_REC = {}


def record(name, err):
    """다시 계산한 값의 최대 절대 오차를 남긴다 (보고서용). 테스트 끝날 때마다 파일에 덮어쓴다."""
    _REC[name] = float(err)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "v6_recompute.json"), "w", encoding="utf-8") as f:
        json.dump(dict(sorted(_REC.items())), f, ensure_ascii=False, indent=1)
    return err
