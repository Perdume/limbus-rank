"""V8 공식 대 시뮬 대조 도우미 (test_v8_formula_sim.py, tools/verify/v8_formula_sim.py 가 같이 씀).

닫힌 공식(score.py → data/metrics.json)과 몬테카를로 시뮬(sim.py → data/sim.json)은 같은 인격을 따로 계산한다.
- 순위 상관(스피어만)과 로그-로그 회귀 잔차로 둘이 크게 엇갈리는 인격을 고른다.
- 반격 후보 검사: score.counter_ok 가 '다른 스킬로 발동되는 반격'을 빼는지, 한자 꼬리표·'… 스킬 사용' 표현까지 다시 읽어 본다.
data/ 는 읽기만 한다.
"""
import csv
import json
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(ROOT, "data")


def _load(name):
    return json.load(open(os.path.join(D, name), encoding="utf-8"))


def metrics():
    """data/metrics.json 인격 행, id 로."""
    return {r["id"]: r for r in _load("metrics.json")["identities"]}


def sims():
    """data/sim.json 행, id 로."""
    return {r["id"]: r for r in _load("sim.json")}


def identities():
    return {i["id"]: i for i in _load("identities.json")}


def skill_rows():
    """data/skills.csv (score.py 가 쓴 스킬별 지표), 인격 id → 행 목록."""
    out = {}
    with open(os.path.join(D, "skills.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["owner_type"] != "인격":
                continue
            out.setdefault(int(r["owner_id"]), []).append(r)
    return out


def ranks(xs):
    """평균 순위 (동점은 평균)."""
    order = sorted(range(len(xs)), key=lambda k: xs[k])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def pearson(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def pairs(fkey, skey, M=None, S=None):
    """(id, 공식 값, 시뮬 값) — 둘 다 숫자인 인격만."""
    M = M or metrics()
    S = S or sims()
    out = []
    for iid, r in M.items():
        s = S.get(iid)
        if s is None or r.get(fkey) is None or s.get(skey) is None:
            continue
        out.append((iid, float(r[fkey]), float(s[skey])))
    return out


def spearman(fkey, skey, M=None, S=None):
    p = pairs(fkey, skey, M, S)
    return pearson(ranks([x[1] for x in p]), ranks([x[2] for x in p])), len(p)


def rank_of(vals, desc=True):
    """값 목록 → 1 부터 시작하는 순위 (큰 값이 1 위)."""
    order = sorted(range(len(vals)), key=lambda k: -vals[k] if desc else vals[k])
    r = [0] * len(vals)
    for n, k in enumerate(order, 1):
        r[k] = n
    return r


def residuals(fkey="rot_dmg_psv", skey="sim_dmg", M=None, S=None):
    """log(시뮬) 을 log(공식) 에 직선 회귀한 잔차의 z. |z| 큰 순.
    행: id, 공식 값, 시뮬 값, 공식 순위, 시뮬 순위, z (음수면 공식이 시뮬보다 높게 봄)."""
    p = [(i, f, s) for i, f, s in pairs(fkey, skey, M, S) if f > 0 and s > 0]
    lx = [math.log(f) for _, f, _ in p]
    ly = [math.log(s) for _, _, s in p]
    n = len(p)
    mx, my = sum(lx) / n, sum(ly) / n
    b = sum((x - mx) * (y - my) for x, y in zip(lx, ly)) / sum((x - mx) ** 2 for x in lx)
    a = my - b * mx
    res = [y - (a + b * x) for x, y in zip(lx, ly)]
    sd = math.sqrt(sum(e * e for e in res) / (n - 2))
    fr = rank_of([f for _, f, _ in p])
    sr = rank_of([s for _, _, s in p])
    rows = [{"id": iid, "f": f, "s": s, "f_rank": fr[k], "s_rank": sr[k], "z": res[k] / sd}
            for k, (iid, f, s) in enumerate(p)]
    return sorted(rows, key=lambda r: -abs(r["z"])), (a, b, sd)


def cross_outliers(fkey="rot_dmg_psv", skey="sim_dmg", top=20, bottom=50, M=None, S=None):
    """공식 상위 top 인데 시뮬 하위 bottom (또는 거꾸로) 인 인격."""
    p = pairs(fkey, skey, M, S)
    n = len(p)
    fr = rank_of([f for _, f, _ in p])
    sr = rank_of([s for _, _, s in p])
    out = []
    for k, (iid, _, _) in enumerate(p):
        if fr[k] <= top and sr[k] > n - bottom:
            out.append((iid, "공식 상위·시뮬 하위", fr[k], sr[k]))
        if sr[k] <= top and fr[k] > n - bottom:
            out.append((iid, "시뮬 상위·공식 하위", fr[k], sr[k]))
    return out


# ── 반격 후보 다시 읽기 ──
HANJA_TAIL = re.compile(r"\s*\[[^\]]*\]\s*$")   # '운해현현[雲解顯現]' 같은 꼬리표


def referenced(name, texts):
    """다른 스킬 설명문이 이 스킬을 '발동·변경·사용' 대상으로 부르는가 — 한자 꼬리표를 떼고, '… 스킬 사용' 도 본다."""
    if not name:
        return None
    names = {name, HANJA_TAIL.sub("", name)}
    for nm in names:
        e = re.escape(nm)
        pats = (r"[‘'']" + e + r"[’'']\s*(?:으)?로\s*(?:발동|변경)",
                r"(?<![\w가-힣])" + e + r"\s*스킬(?:을|를)?\s*사용",
                r"[‘'']" + e + r"[’'']\s*(?:스킬)?(?:을|를)?\s*사용")
        for t in texts:
            for l in (t or "").split("\n"):
                if any(re.search(p, l) for p in pats):
                    return l.strip()
    return None


def counter_audit(I=None, SK=None, M=None, rate=0.5, all_rows=False):
    """인격마다: score 가 고른 반격 피해(counter_dmg)와, 다른 스킬이 부르는 반격을 뺀 다시 계산.
    score.counter_ok 와 같은 조건(추가 아님·덱 밖·반격·'전용 스킬' 아님)에 위 referenced() 를 더한다.
    all_rows 가 거짓이면 뺀 반격이 있는 인격만."""
    I = I or identities()
    SK = SK or skill_rows()
    M = M or metrics()
    out = []
    for iid, i in I.items():
        r = M.get(iid)
        if r is None:
            continue
        rows = {int(x["skill_id"]): x for x in SK.get(iid, [])}
        skills = i["skills"] + i["extra_skills"] + i["defense_skills"]
        cands, dropped = [], []
        for s in i["skills"] + i["defense_skills"]:
            if s.get("slot") == "추가" or s.get("deck_count", 0) or s.get("def_type_kr") != "반격":
                continue
            if "전용 스킬" in (s.get("desc_kr") or ""):
                continue
            row = rows.get(s["id"])
            dmg = float(row["dmg_total_cond"] or 0) if row else 0.0
            others = [o.get("desc_kr") for o in skills if o is not s]
            others += [d for o in skills if o is not s for c in o.get("coins", []) for d in c.get("desc_kr", [])]
            ref = referenced(s["name_kr"], others)
            (dropped if ref else cands).append((s["name_kr"], dmg, ref))
        if not dropped and not all_rows:
            continue
        new = rate * max([d for _, d, _ in cands] or [0])
        out.append({"id": iid, "name": f"{i['title_kr']} {i['sinner_kr']}", "counter_dmg": r["counter_dmg"],
                    "recalc": round(new, 3), "kept": cands, "dropped": dropped})
    return out
