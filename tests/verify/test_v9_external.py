"""V9 외부 평가 대조: 커뮤니티 티어표와 우리 종합 판단(`score_holistic`)이 느슨하게라도 맞는지 본다 (2026-12-18).

- 외부 티어표는 tests/verify/_v9_external_tiers.json 스냅숏만 읽는다(네트워크 없음). 만든 방법: tools/verify/v9_build_snapshot.py.
- 최근 목록(게시 2026-10-01 이후)만 합의(consensus)에 쓰고, 오래된 목록(beebom 2026-06)은 보조 통계로만 낸다.
- 티어 → 순서값: 목록의 tier_order 앞이 높다. 같은 목록에 같은 인격이 두 번 나오면 평균.
- 합의 = 목록마다 순서값을 백분위(중간 순위, 0~1, 1 이 위)로 바꾼 뒤, 그 인격을 매긴 최근 목록들의 평균.
- 문턱값은 측정값에 맞춰 깎은 값이 아니라 근거를 적은 하한이다(각 테스트 설명). 어긋나면 고칠 대상이 아니라 발견이다.
- 표 출력: tools/verify/v9_report.py (보고서 /tmp/limbus_verify/reports/v9.md 의 숫자).
"""
import datetime as dt
import json
import math
import os
import statistics as st

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SNAP = os.path.join(HERE, "_v9_external_tiers.json")
RECENT_FROM = "2026-10-01"
OUR_TIERS = ["S", "A", "B", "C", "D"]

# 스냅숏에서 한 목록 안에 같은 id 가 여러 번 나와도 되는 경우 (원문이 두 번 적었거나 짝 인격). 이 밖의 중복은 맞추기 오류.
ALLOWED_DUP = {
    "gamsgo_ko": {10316},  # 쐐기 사무소 해결사 돈키호테·싱클레어가 각각 A (우리 표에서 한 행)
    "pocketgamer_en": {10316, 11115, 10907, 10911, 10104, 11014, 11015, 10413},
    "beebom_en": set(),
    "prydwen_en": {10316},  # 쐐기 사무소 해결사 돈키호테·싱클레어 페이지가 따로 있고 둘 다 SS (우리 표에서 한 행)
}

# 외부 최근 목록이 모두 맨 위 티어로 둔 인격이 우리 D 에 있어도 되는 사유 (문서화된 예외). 지금은 없음.
DOCUMENTED_TOP_IN_OUR_BOTTOM = {}


# ---------------------------------------------------------------- 데이터 읽기

def load_snapshot():
    return json.load(open(SNAP, encoding="utf-8"))


def our_rows():
    m = json.load(open(os.path.join(ROOT, "data", "metrics.json"), encoding="utf-8"))
    return {r["id"]: r for r in m["identities"]}


def is_recent(src):
    return src["published"] >= RECENT_FROM


def ext_ordinal(src):
    """{id: 순서값 평균} (0 = 맨 아래 티어, len-1 = 맨 위)."""
    order = src["tier_order"]
    acc = {}
    for e in src["entries"]:
        acc.setdefault(e["id"], []).append(len(order) - 1 - order.index(e["tier"]))
    return {i: st.mean(v) for i, v in acc.items()}


def ext_tier_index(src):
    """{id: [티어 index...]} (0 = 맨 위)."""
    order = src["tier_order"]
    acc = {}
    for e in src["entries"]:
        acc.setdefault(e["id"], []).append(order.index(e["tier"]))
    return acc


# ---------------------------------------------------------------- 통계 (scipy 없이)

def avg_ranks(v):
    o = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def pearson(a, b):
    ma, mb = st.mean(a), st.mean(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    if sa == 0 or sb == 0:
        return float("nan")
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def spearman(a, b):
    return pearson(avg_ranks(a), avg_ranks(b))


def kendall_tau_b(a, b):
    n = len(a)
    c = d = ta = tb = 0
    for i in range(n):
        for j in range(i + 1, n):
            x = (a[i] > a[j]) - (a[i] < a[j])
            y = (b[i] > b[j]) - (b[i] < b[j])
            if x == 0 and y == 0:
                continue
            if x == 0:
                ta += 1
            elif y == 0:
                tb += 1
            elif x == y:
                c += 1
            else:
                d += 1
    den = math.sqrt((c + d + ta) * (c + d + tb))
    return (c - d) / den if den else float("nan")


def partial(rxy, rxz, ryz):
    """z 를 통제한 x, y 부분 상관 (Spearman 값에 쓰면 부분 순위 상관)."""
    return (rxy - rxz * ryz) / math.sqrt((1 - rxz ** 2) * (1 - ryz ** 2))


def spearman_p_approx(r, n):
    """t 근사 양측 p (n 이 크면 충분). 정규 근사로 꼬리 확률."""
    if n < 4 or abs(r) >= 1:
        return 0.0
    t = r * math.sqrt((n - 2) / (1 - r * r))
    return math.erfc(abs(t) / math.sqrt(2))


def pct(d):
    """{id: 값} -> {id: 중간 순위 백분위 0~1 (1 이 위)}."""
    ids = list(d)
    r = avg_ranks([d[i] for i in ids])
    n = len(ids)
    return {i: (r[k] - 0.5) / n for k, i in enumerate(ids)}


def date_num(s):
    return dt.date.fromisoformat(s).toordinal()


def consensus(snap, rows, recent_only=True):
    """{id: (합의 백분위, 매긴 목록 수)}."""
    acc = {}
    for s in snap["sources"]:
        if recent_only and not is_recent(s):
            continue
        for i, v in pct({k: x for k, x in ext_ordinal(s).items() if k in rows}).items():
            acc.setdefault(i, []).append(v)
    return {i: (st.mean(v), len(v)) for i, v in acc.items()}


def agreement(rows, ext, field="score_holistic"):
    """ext {id: 값} 과 우리 field 의 (n, Spearman, Kendall tau-b, 날짜 통제 부분 Spearman, ρ(날짜, 외부), ρ(날짜, 우리))."""
    ids = [i for i in ext if i in rows]
    a = [rows[i][field] for i in ids]
    b = [ext[i] for i in ids]
    d = [date_num(rows[i]["updated"]) for i in ids]
    rab, rad, rbd = spearman(a, b), spearman(a, d), spearman(b, d)
    return dict(n=len(ids), rho=rab, tau=kendall_tau_b(a, b), partial_date=partial(rab, rad, rbd),
                rho_date_ext=rbd, rho_date_ours=rad)


def top_violations(snap, rows, levels=1, our_bad=("D",)):
    """최근 목록 2개 이상이 매겼고 모두 맨 위 levels 개 티어 안에 둔 인격 중 우리 티어가 our_bad 인 것."""
    per = {}
    for s in snap["sources"]:
        if not is_recent(s):
            continue
        for i, idx in ext_tier_index(s).items():
            per.setdefault(i, []).append(min(idx))
    out = []
    for i, v in per.items():
        if i in rows and len(v) >= 2 and all(x < levels for x in v) and rows[i]["tier_holistic"] in our_bad:
            out.append(i)
    return sorted(out)


def unanimous_top(snap, rows, levels=1):
    per = {}
    for s in snap["sources"]:
        if not is_recent(s):
            continue
        for i, idx in ext_tier_index(s).items():
            per.setdefault(i, []).append(min(idx))
    return sorted(i for i, v in per.items() if i in rows and len(v) >= 2 and all(x < levels for x in v))


def unanimous_bottom(snap, rows, levels=1):
    per = {}
    for s in snap["sources"]:
        if not is_recent(s):
            continue
        L = len(s["tier_order"])
        for i, idx in ext_tier_index(s).items():
            per.setdefault(i, []).append(max(idx) >= L - levels)
    return sorted(i for i, v in per.items() if i in rows and len(v) >= 2 and all(v))


# ---------------------------------------------------------------- 공용 픽스처

@pytest.fixture(scope="module")
def snap():
    return load_snapshot()


@pytest.fixture(scope="module")
def rows():
    return our_rows()


def _recent(snap):
    return [s for s in snap["sources"] if is_recent(s)]


# ---------------------------------------------------------------- 스냅숏 자체

def test_snapshot_has_sources_with_url_and_dates(snap):
    """모든 목록에 원문 주소(https), 게시일, 읽은 날짜, 티어 순서가 있고, 최근(2026-10-01 이후) 목록이 2개 이상이다."""
    assert snap["sources"], "외부 목록이 없다"
    for s in snap["sources"]:
        assert s["url"].startswith("https://"), s["key"]
        dt.date.fromisoformat(s["published"])
        dt.date.fromisoformat(s["accessed"])
        assert s["accessed"] >= s["published"], s["key"]
        assert len(s["tier_order"]) >= 4, s["key"]
        for e in s["entries"]:
            assert e["tier"] in s["tier_order"], (s["key"], e)
    assert len(_recent(snap)) >= 2, "합의를 내려면 최근 목록이 2개 이상 있어야 한다"


def test_snapshot_ids_exist_and_coverage(snap, rows):
    """맞춘 id 는 모두 우리 표(metrics.json)에 있고, 최근 목록은 우리 인격의 70% 이상을 덮는다(덮는 비율이 낮으면 통계가 뽑힌 일부의 이야기가 됨)."""
    for s in snap["sources"]:
        missing = sorted({e["id"] for e in s["entries"]} - set(rows))
        assert not missing, (s["key"], missing)
    for s in _recent(snap):
        cov = len({e["id"] for e in s["entries"]}) / len(rows)
        assert cov >= 0.70, (s["key"], round(cov, 3))


def test_snapshot_no_silent_duplicate_mapping(snap):
    """한 목록 안에서 서로 다른 이름이 같은 id 로 겹치면 맞추기 오류다. 원문이 두 번 적은 경우와 짝 인격만 허용(ALLOWED_DUP)."""
    for s in snap["sources"]:
        seen = {}
        for e in s["entries"]:
            seen.setdefault(e["id"], []).append(e["name"])
        dup = {i: v for i, v in seen.items() if len(v) > 1}
        unexpected = {i: v for i, v in dup.items() if i not in ALLOWED_DUP.get(s["key"], set())}
        assert not unexpected, (s["key"], unexpected)


def test_snapshot_unmapped_lines_have_reasons(snap):
    """못 맞춘 줄은 이유가 적혀 있고, 최근 목록에서 못 맞춘 줄은 전체의 5% 이하다."""
    for s in snap["sources"]:
        for e in s["unmapped"]:
            assert e.get("reason"), (s["key"], e)
        if is_recent(s):
            assert len(s["unmapped"]) <= 0.05 * s["n_lines"], (s["key"], len(s["unmapped"]), s["n_lines"])


# ---------------------------------------------------------------- 일치도

@pytest.mark.parametrize("key", ["gamsgo_ko", "pocketgamer_en", "prydwen_en"])
def test_spearman_per_recent_source(snap, rows, key):
    """최근 목록마다 우리 종합 판단과 Spearman ρ ≥ 0.45.

    근거: 두 최근 목록끼리의 ρ 가 0.57(공통 147명)이라 외부 '정답' 자체가 그 정도로 흔들린다.
    그 80% 쯤인 0.45 를 '느슨하게 맞음'의 하한으로 둔다(n ≥ 150 에서 ρ = 0.45 는 p < 1e-8).
    2026-12-18 측정: gamsgo 0.70, pocketgamer 0.66.
    """
    src = next(s for s in snap["sources"] if s["key"] == key)
    a = agreement(rows, ext_ordinal(src))
    assert a["n"] >= 140
    assert a["rho"] >= 0.45, a


def test_consensus_spearman_and_kendall(snap, rows):
    """최근 목록 합의와 Spearman ρ ≥ 0.55, Kendall τb ≥ 0.40.

    근거: 합의는 목록 하나보다 잡음이 적어 개별 하한(0.45)보다 높게 둔다. τb 는 같은 자료에서 보통 ρ 의 0.7~0.75 배라 0.40.
    2026-12-18 측정: ρ 0.72, τb 0.54 (198명).
    """
    c = consensus(snap, rows)
    a = agreement(rows, {i: v for i, (v, _) in c.items()})
    assert a["n"] >= 190
    assert a["rho"] >= 0.55 and a["tau"] >= 0.40, a


@pytest.mark.parametrize("key", ["gamsgo_ko", "pocketgamer_en", "prydwen_en"])
def test_agreement_beyond_release_date(snap, rows, key):
    """출시일을 통제해도 우리 점수와 외부 티어의 부분 Spearman ≥ 0.20.

    출시일(파워 인플레)만으로 외부 티어와 ρ 0.53~0.67 이 나와서, 날것의 ρ 는 '새 인격이 세다'만 맞혀도 높게 나온다.
    날짜를 빼고도 남는 몫이 n ≈ 150~194 에서 유의(ρ 0.2 ≈ p 0.01)해야 모형이 날짜 이상의 정보를 담는다고 본다.
    2026-12-18 측정: gamsgo 0.31, pocketgamer 0.46.
    """
    src = next(s for s in snap["sources"] if s["key"] == key)
    a = agreement(rows, ext_ordinal(src))
    assert a["partial_date"] >= 0.20, a


def test_model_beats_release_date_baseline_on_consensus(snap, rows):
    """합의와의 ρ 가 '출시일 순서' 기준선보다 높다 (복잡한 모형이 날짜 정렬보다는 나아야 한다).

    2026-12-18 측정: 우리 0.72 vs 날짜 0.64 vs 희귀도(0/00/000) 0.59.
    """
    c = consensus(snap, rows)
    a = agreement(rows, {i: v for i, (v, _) in c.items()})
    assert a["rho"] > a["rho_date_ext"], a


def test_power_creep_seen_by_both(snap, rows):
    """외부 합의와 우리 점수 모두 출시일과 양의 상관 (새 인격일수록 위). 우리 쪽이 훨씬 강하면 보고서에 적는다(테스트는 방향만)."""
    c = consensus(snap, rows)
    a = agreement(rows, {i: v for i, (v, _) in c.items()})
    assert a["rho_date_ext"] > 0.3 and a["rho_date_ours"] > 0.3, a


def test_within_sinner_agreement_mostly_positive(snap, rows):
    """수감자마다(15~17명) 우리 순서와 합의 순서의 ρ 가 12명 중 10명 이상에서 0.3 이상.

    수감자 안 비교는 수감자별 체급 차이를 빼고 본다. 2026-12-18 측정: 12명 모두 0.60~0.88.
    """
    c = consensus(snap, rows)
    by = {}
    for i in c:
        by.setdefault(rows[i]["sinner"], []).append(i)
    good = [s for s, ids in by.items() if len(ids) >= 8 and
            spearman([rows[i]["score_holistic"] for i in ids], [c[i][0] for i in ids]) >= 0.3]
    assert len(good) >= 10, sorted(by)


# ---------------------------------------------------------------- 극단 어긋남

def test_unanimous_top_tier_not_in_our_bottom_tier(snap, rows):
    """최근 목록이 모두 맨 위 티어(gamsgo S, pocketgamer S+)에 둔 인격은 우리 D(하위 15%)에 없다 (문서화된 예외 제외).

    2026-12-18: 해당 5명(거미집 검지 아비 이상 7위, 거미집의 검 료슈 6위, 쐐기 사무소 대표 오티스 9위, 르루주 붉은 신 싱클레어 10위, 흑수 - 묘 필두 파우스트 38위) 모두 S·A.
    """
    assert len(unanimous_top(snap, rows, 1)) >= 3
    v = [i for i in top_violations(snap, rows, 1, ("D",)) if i not in DOCUMENTED_TOP_IN_OUR_BOTTOM]
    assert not v, [(i, rows[i]["sinner"], rows[i]["title"], rows[i]["rank_holistic"]) for i in v]


def test_unanimous_top2_not_in_our_bottom_two_tiers(snap, rows):
    """최근 목록이 모두 위 두 티어(gamsgo S·A, pocketgamer S+·S)에 둔 인격은 우리 C·D(하위 40%)에 없다.

    2026-12-18: 15명 중 가장 낮은 것은 엄숙한 애도 이상 84위(B), 정사무소 대표 이스마엘 68위(B), 잔향・외로움 료슈 65위(B).
    """
    v = top_violations(snap, rows, 2, ("C", "D"))
    assert not v, [(i, rows[i]["sinner"], rows[i]["title"], rows[i]["rank_holistic"]) for i in v]


def test_unanimous_bottom_tier_not_in_our_top_tiers(snap, rows):
    """최근 목록이 모두 맨 아래 티어(gamsgo D, pocketgamer C)에 둔 인격은 우리 S·A(상위 30%)에 없다.

    2026-12-18: 17명(대부분 LCB 수감자) 중 가장 높은 것은 마리아치 보스 싱클레어 157위.
    """
    bot = unanimous_bottom(snap, rows, 1)
    assert len(bot) >= 5
    v = [i for i in bot if rows[i]["tier_holistic"] in ("S", "A")]
    assert not v, [(i, rows[i]["sinner"], rows[i]["title"], rows[i]["rank_holistic"]) for i in v]


def test_unanimous_bottom2_not_in_our_top_tier(snap, rows):
    """최근 목록이 모두 아래 두 티어에 둔 인격은 우리 S(상위 10%)에 없다. 2026-12-18: 34명 중 가장 높은 것은 데드레빗츠 보스 뫼르소 102위."""
    v = [i for i in unanimous_bottom(snap, rows, 2) if rows[i]["tier_holistic"] == "S"]
    assert not v, [(i, rows[i]["sinner"], rows[i]["title"], rows[i]["rank_holistic"]) for i in v]


# ---------------------------------------------------------------- 발견 (xfail strict)

def _mirror_rho(snap, rows):
    c = consensus(snap, rows)
    return agreement(rows, {i: v for i, (v, _) in c.items()}, "score_mirror_gift")["rho"]


@pytest.mark.xfail(strict=True, reason=(
    "발견 2026-12-18: 거울 던전(기프트 포함) 점수 score_mirror_gift 는 커뮤니티 합의(최근 2개)와 ρ 0.44, 출시일 통제 부분ρ 0.02 로, "
    "기프트 전 거울 던전 점수 score_mirror(0.69, 부분ρ 0.35)와 기본 종합 판단(0.72, 0.42)보다 훨씬 낮다. 커뮤니티 평가가 거울 던전 활용을 크게 "
    "반영하는데도 기프트 시뮬 몫(K x ln 배율)이 날짜 이상의 정보를 지운다. 고치거나 근거를 문서화하면 이 xfail 을 지울 것."))
def test_mirror_gift_score_at_least_as_aligned_as_base_mirror(snap, rows):
    """거울 던전 기프트 몫을 더한 점수가 더하기 전(score_mirror)보다 커뮤니티 합의와 덜 맞으면 안 된다 (0.05 여유)."""
    c = consensus(snap, rows)
    ext = {i: v for i, (v, _) in c.items()}
    base = agreement(rows, ext, "score_mirror")["rho"]
    gift = agreement(rows, ext, "score_mirror_gift")["rho"]
    assert gift >= base - 0.05, (round(gift, 3), round(base, 3))


# ---------------------------------------------------------------- 보강 (2026-12-18 오후): Prydwen 태그 대조, 약화 세기

TAG_KW = {"Burn": "화상", "Bleed": "출혈", "Tremor": "진동", "Rupture": "파열", "Sinking": "침잠", "Poise": "호흡", "Charge": "충전"}


def test_prydwen_keyword_tags_mostly_match_ours(snap, rows):
    """Prydwen 인격 페이지 특기 태그(7개 키워드만)와 우리 keywords 열이 같은 인격이 90% 이상.

    근거: 키워드는 원문 데이터에서 뽑는 값이라 대부분 같아야 한다. 다른 것은 점묘파 스튜던트처럼 '모든 상태' 인격이나
    부수 효과로 한 번 거는 키워드를 어느 쪽이 세느냐의 차이다(tools/verify/v9_diagnose.py 4절 목록).
    2026-12-18 측정: 177명 중 166명(94%) 같음.
    """
    src = next(s for s in snap["sources"] if s["key"] == "prydwen_en")
    n = same = 0
    for e in src["entries"]:
        if "tags" not in e or e["id"] not in rows:
            continue
        tg = {TAG_KW[t] for t in e["tags"] if t in TAG_KW}
        ok = set((rows[e["id"]].get("keywords") or "").split("/")) - {""}
        n += 1
        same += tg == ok
    assert n >= 150
    assert same >= 0.90 * n, (same, n)


DEBUFFS = ("속박", "마비", "취약", "공격 레벨 감소", "방어 레벨 감소", "공격 위력 감소", "수비 위력 감소", "위력 감소", "피해량 감소", "받는 피해량 증가",
           "참격 취약", "관통 취약", "타격 취약", "무장 해제", "침묵")


@pytest.mark.xfail(strict=True, reason=(
    "발견(2026-12-18): pipeline/score.py sup_debuffs 는 '[취약' 처럼 대괄호로 시작하는 꼴만 센다. 2023~24 인격 41명은 원문이 "
    "'[적중시] 취약 5 부여' 처럼 대괄호 없이 적혀 약화 부여가 0 으로 잡힌다(LCCB 대리 이스마엘 0→4 등). 지원 기준 15% 몫이라 "
    "종합 순위 영향은 작다(합의 ρ +0.001, LCCB 대리 이스마엘 163→155위). 세는 식을 고치면 이 xfail 을 지울 것."))
def test_sup_debuffs_counts_plain_debuff_application(rows):
    import re
    ids = json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))
    missed = []
    for i in ids:
        if i["id"] not in rows:
            continue
        txt = " ".join([p["desc_kr"] for p in i["passives"] + i.get("support_passives", [])]
                       + [s["desc_kr"] for s in i["skills"] + i.get("extra_skills", [])]
                       + [d for s in i["skills"] + i.get("extra_skills", []) for c in s["coins"] for d in c["desc_kr"]])
        n = sum(1 for w in DEBUFFS if "[" + w in txt or re.search(r"(?<!\[)" + re.escape(w) + r"\s*\d*\s*(을 |를 )?부여", txt))
        if n > (rows[i["id"]].get("sup_debuffs") or 0):
            missed.append((i["id"], i["title_kr"], rows[i["id"]].get("sup_debuffs"), n))
    assert not missed, (len(missed), missed[:5])
