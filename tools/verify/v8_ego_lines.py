"""E.G.O 효과 두 해석 대조 (2026-12-18, 사용자 "검증 아이디어와 방안을 구축한 다음에 테스트 돌려").

해석 1 = 엔진: E.G.O 설명문을 읽는 우리 코드
  - 위력·피해량·가중치: build.parse_mods + score._ego_branch(ego_text_mods, ego_norm_caps, 상급 줄, 갈래, '대신', 계산식 최대치 …).
    줄마다의 몫은 '그 줄을 뺀 스킬'과의 차이(leave-one-out)로 잰다. 하위 줄('- …')이 있는 머리 줄은
    (묶음 전체를 뺀 차이) − (하위 줄 각각을 뺀 차이의 합) 이라, '이 효과가 2배' 같은 하위 줄 몫은 하위 줄에 간다.
    코인 스크립트 피해(AttackDmgUpByRatio, dmg_bonus)는 설명문이 아니라 빼고 잰다.
  - 상태이상: 데이터 buffs (score.ego_buffs 로 고친 것) 중 skill_metrics 가 세는 것(주 키워드 7종의 적 부여, 호흡·충전)을
    그 자리(스킬/코인)에서 키워드 이름이 나오는 줄에 붙인다. 앞면·뒷면·크리티컬 배수는 조건 칸에 적고 양은 배수 전 값.
  - 서포트: egosup.ego_support 의 근거 줄 (아군 버프·회복·보호막, 주 키워드 밖의 적 디버프, 자기 체력 소모). 각성·재사용·패시브만 (침식은 엔진이 안 셈).
해석 2 = Gemini 효과 JSON (v7 을 규칙으로 고친 판) 을 jsonfx.convert 로 엔진 꼴로 바꾼 것. 바꿀 수 없으면 그 까닭.
  convert 가 못 쓰는 줄도 참고로 느슨하게 읽은 값(rx: 아군 대상·자원 포함)을 'relaxed' 칸에 적는다 (판정에는 안 씀).

줄 하나에 한 행: E.G.O id, 이름, 자리(스킬 id/코인/패시브), 원문, 엔진 요약, JSON 요약, 판정, 까닭.
  판정: same / differ-content / differ-condition-only / JSON-unusable(이유) / engine-made-nothing-but-JSON-has-effect / line-not-matched
  까닭: value differs / scaling (per N / cap) differs / receiver differs / keyword/stat differs / potency vs count /
        engine missed an item / JSON missed an item / condition differs / by design (engine excludes / does not model)

    python tools/verify/v8_ego_lines.py --json <Gemini ego.json> --out <dir>          # ego_lines.csv, ego_summary.json
    python tools/verify/v8_ego_lines.py --json <...> --export-table manual/json_effects/egos.json   # 시험용 작은 표
    python tools/verify/v8_ego_lines.py --table manual/json_effects/egos.json --snapshot tests/verify/_v8_ego_lines_snapshot.json
--json 을 안 주면 환경 변수 LIMBUS_GEMINI_EGO. --table 을 주면 Gemini 원본 대신 작은 표에서 읽는다 (시험이 쓰는 길).
어긋남은 후보일 뿐이다. 원문을 읽고 어느 쪽이 맞는지 확인한다. 이 도구는 엔진을 바꾸지 않는다.
"""
import argparse
import collections
import csv
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import jsonfx as JF  # noqa: E402
import score  # noqa: E402
import egosup as ESUP  # noqa: E402
from build import parse_mods  # noqa: E402

TABLE = os.path.join(ROOT, "manual", "json_effects", "egos.json")
SNAPSHOT = os.path.join(ROOT, "tests", "verify", "_v8_ego_lines_snapshot.json")
ENV = "LIMBUS_GEMINI_EGO"

MAIN_EN = {"Combustion": "화상", "Laceration": "출혈", "Vibration": "진동", "Burst": "파열", "Sinking": "침잠", "Breath": "호흡", "Charge": "충전"}
MAIN_KR = set(MAIN_EN.values())
SKILL_STATS = ("coin", "final", "clash", "base", "dmg")
CAUSES = ("value differs", "scaling (per N / cap) differs", "receiver differs", "keyword/stat differs", "potency vs count",
          "engine missed an item", "JSON missed an item", "condition differs", "by design (engine excludes / does not model)")
VERDICTS = ("same", "differ-content", "differ-condition-only", "JSON-unusable", "engine-made-nothing-but-JSON-has-effect", "line-not-matched")
TAG_ONLY = re.compile(r"\[[^\[\]\d]+\]")   # '[피아식별불가]', '[파괴 불가 코인]': 효과 줄이 아니라 스킬 표식 (양쪽 다 효과 없음)
COND_RE = re.compile(r"(?<![앞뒷])면(?=\s|,|$)|다면|경우|\d\s*(?:이상|이하|미만|초과)|있으면|없으면|일 때|때\s*,")
PER_RE = re.compile(r"\d+\s*(?:당|마다)|당\s*,|\)\s*만큼|비례|\(\s*최대|각각 최대")


# ---------------------------------------------------------------- JSON 쪽 (Gemini -> 작은 표)

def _walk(where, e):
    yield where, e
    for se in e.get("sub_effects") or []:
        yield from _walk(where, se)


def _effects(eg):
    """(자리, 효과): 자리 = ('s', 스킬 id, 코인 0부터 또는 None) / ('p', 패시브 id, None). jsonfx._effects 의 E.G.O 판 (패시브 키가 passives)."""
    for s in eg.get("skills") or []:
        for e in s.get("skill_effects") or []:
            yield from _walk(("s", s["id"], None), e)
        for c in s.get("coins") or []:
            for e in c.get("effects") or []:
                yield from _walk(("s", s["id"], int(c["index"]) - 1), e)
    for p in eg.get("passives") or []:
        for e in p.get("effects") or []:
            yield from _walk(("p", p["id"], None), e)


SIDE = {"enemy": "tg", "all_enemies": "tg", "self": "me", "ally": "ally", "all_allies": "ally"}


def relaxed(e):
    """convert 가 못 쓰는 효과도 참고로: [종류, 누구, 이름, 횟수?, 양, 받는 수] 목록 (아군·자원·계산식 최대치 포함)."""
    out = []
    for a in e.get("status_actions") or []:
        r = a.get("receiver") or {}
        if a.get("action") not in ("부여", "얻음", "증가") or not JF._num(a.get("value")):
            continue
        side = r.get("side")
        n = 6 if side == "all_allies" else (r.get("count") or 1)
        out.append(["st", SIDE.get(side, side or "?"), (a.get("keyword") or "").strip(), 1 if a.get("stat") == "횟수" else 0,
                    a["value"], n if SIDE.get(side) == "ally" else None])
    for a in e.get("resource_changes") or []:
        r = a.get("receiver") or {}
        side = r.get("side")
        if not JF._num(a.get("value")):
            continue
        n = 6 if side == "all_allies" else (r.get("count") or 1)
        res, unit = a.get("resource") or "?", a.get("unit") or ""
        pct = unit.startswith("percent") and "damage" not in unit
        key = res + ("%" if pct else "") + ("-" if a.get("action") in ("소모", "감소", "잃음", "피해") else "")
        out.append(["res", SIDE.get(side, side or "?"), key, None, a["value"], n if SIDE.get(side) == "ally" else None])
    for kind, lst in (("power", e.get("power_modifiers")), ("damage", e.get("damage_modifiers"))):
        for m in lst or []:
            v = m.get("max_value") if m.get("mode") == "scaling" and JF._num(m.get("max_value")) else m.get("value")
            if not JF._num(v):
                continue
            st = m.get("stat") or "?"
            k = JF.PM.get(st) if kind == "power" else "dmg" if st in ("피해량", "가하는 피해량") else None
            k = k or ("weight" if "가중치" in st else st)
            sg = -1 if m.get("direction") == "decrease" else 1
            out.append(["mod", SIDE.get((m.get("receiver") or {}).get("side"), "me"), k, None,
                        round(sg * abs(v) / (100 if k == "dmg" else 1), 4), "per" if m.get("mode") == "scaling" else None])
    return out


def recs_from_gemini(G):
    """Gemini E.G.O JSON -> {E.G.O id: [기록]} (jsonfx.build 와 같은 꼴 + rx, c)."""
    res = {}
    n_ok = n_bad = 0
    for eg in G["egos"]:
        recs = []
        for (w, xid, coin), e in _effects(eg):
            items, cond, why = JF.convert(e)
            r = {"w": w, "id": xid, "coin": coin, "t": JF.norm(JF.own_text(e)), "tr": JF.trig(e.get("trigger"))}
            if items is None and why != "효과 없음":
                r["bad"] = why
                n_bad += 1
            else:
                r["items"] = items or []
                if cond:
                    r["cond"] = cond
                n_ok += 1
            if e.get("condition"):
                r["c"] = 1
            rx = relaxed(e)
            if rx and items is None:
                r["rx"] = rx
            recs.append(r)
        res[str(eg["id"])] = recs
    meta = G.get("meta") or {}
    return {"meta": {"schema_version": meta.get("schema_version"), "ok": n_ok, "bad": n_bad}, "egos": res}


def write_table(T, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"meta": ' + json.dumps(T["meta"], ensure_ascii=False) + ',\n "egos": {\n')
        f.write(",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in sorted(T["egos"].items())))
        f.write("\n }\n}\n")


def load_json_side(json_path=None, table=None):
    if table:
        with open(table, encoding="utf-8") as f:
            return json.load(f)
    if not json_path or not os.path.exists(json_path):
        sys.exit(f"[effcmp_ego] Gemini E.G.O JSON 이 없음: {json_path!r} (--json 또는 환경 변수 {ENV}, 아니면 --table {os.path.relpath(TABLE, ROOT)})")
    with open(json_path, encoding="utf-8") as f:
        return recs_from_gemini(json.load(f))


# ---------------------------------------------------------------- 엔진 쪽

def assumptions():
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        return json.load(f)["assumptions"]


def sup_cfg(A):
    C = dict(ESUP.DEFAULT)
    C.update({"p_head": score.head_chance(A["sp_high"]), "crit": A.get("crit_rate_other", 0.15), "uptie": A.get("uptie", 4),
              "cond_all": A.get("ego_cond_all", True), "ally_hp": 100.0})   # ally_hp: 고정 체력 회복 줄도 읽게 (값은 안 씀)
    return C


def id_names():
    out = {}
    with open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8") as f:
        for i in json.load(f):
            out.setdefault(i["sinner_kr"], set()).add(re.sub(r"\s+", " ", f'{i["title_kr"]} {i["sinner_kr"]}').strip())
    return out


def _fake_metrics(calls):
    def fake(x, A_, panel, crit=None):
        calls.append(x)
        d = collections.defaultdict(float)
        d["reuse_coins"] = []
        return d
    return fake


def _shape(s):
    """스킬 -> (줄 목록, 코인마다 [칸마다 [조각]])."""
    lines = (s.get("desc_kr") or "").split("\n")
    coins = [[d.split("\n") for d in c.get("desc_kr", [])] for c in s.get("coins") or []]
    return lines, coins


def _rebuild(s, lines, coins):
    """줄을 뺀 스킬 사본: s.cond 는 parse_mods 차이로, 코인 cond_power·cond_dmg 는 다시 읽고 스크립트 피해(dmg_bonus)는 뺀다."""
    old = parse_mods((s.get("desc_kr") or "").split("\n"))
    new = parse_mods([l for l in lines if l is not None])
    cond = {k: (s.get("cond") or {}).get(k, 0.0) - old[k] + new[k] for k in old}
    cs = []
    for c, ents in zip(s.get("coins") or [], coins):
        descs = ["\n".join(p for p in ent if p is not None) for ent in ents]
        descs = [d for d in descs if d.strip()]
        cm = parse_mods([x for x in descs if not re.match(r"\s*\[재사용", x)])
        cs.append({**c, "desc_kr": descs, "cond_power": cm["coin"] + cm["final"] + cm["base"], "cond_dmg": cm["dmg"], "dmg_bonus": 0.0})
    return {**s, "desc_kr": "\n".join(l for l in lines if l is not None), "cond": cond, "coins": cs}


def _capture(s, A, names, branch):
    """_ego_branch 가 skill_metrics 에 넘기는 입력 (조건 충족 위력·피해·가중치)."""
    calls = []
    orig = score.skill_metrics
    score.skill_metrics = _fake_metrics(calls)
    try:
        score._ego_branch(s, A, None, names, branch)
    finally:
        score.skill_metrics = orig
    coin_at = score.ego_text_mods(s, names, branch, A)[2]
    x = calls[1] if coin_at and len(calls) > 1 else calls[0]
    out = {k: float(x["cond"].get(k, 0.0)) for k in SKILL_STATS}
    out["weight"] = float(score.ego_weight_add(s))
    for i, c in enumerate(x["coins"], 1):
        out[f"c{i}pow"] = float(c.get("cond_power", 0.0))
        out[f"c{i}dmg"] = float(c.get("cond_dmg", c.get("dmg_bonus", 0.0)))
    return out


def _diff(a, b):
    return {k: round(a.get(k, 0.0) - b.get(k, 0.0), 4) for k in set(a) | set(b) if abs(a.get(k, 0.0) - b.get(k, 0.0)) > 1e-9}


def _groups(pieces):
    """[(머리 번호, [하위 번호])]: '-'·'·' 로 시작하는 줄은 바로 위 머리 줄의 묶음."""
    gs = []
    for i, t in enumerate(pieces):
        st = t.strip()
        if st and st[0] in "-·" and gs:
            gs[-1][1].append(i)
        else:
            gs.append((i, []))
    return gs


def best_branch(s, A, names):
    d = (s.get("desc_kr") or "") + "\n" + "\n".join(x for c in s.get("coins") or [] for x in c.get("desc_kr", []))
    if not (score.EGO_ONE_TG.search(d) or score.EGO_MULTI_TG.search(d)):
        return None
    m = score.ego_skill_metrics(s, A, None, names)
    return {"대상 1명": "single", "대상 여럿": "multi"}.get(m.get("tg_branch"))


ALT_SUB = re.compile(r"대신|해당 효과가\s*피해량\s*\+")   # 머리 줄 효과를 바꾸는 하위 줄 ('위 효과를 대신하여 …', '해당 효과가 피해량 +200%로 적용')


def mod_atoms(s, A, names, branch):
    """줄마다 엔진 위력·피해 몫: {('s', i) 또는 ('c', k, j, p): {열쇠: 값}}. 묶음(머리 줄 + '-' 하위 줄)마다 그 묶음만 넣고 빼서 잰다:
    머리 줄 = (머리 줄만) − (묶음 없음), 더하는 하위 줄 = (머리 줄 + 그 하위 줄) − (머리 줄만),
    바꾸는 하위 줄('대신', '해당 효과가 …로 적용') = (머리 줄 + 그 하위 줄) − (묶음 없음) = 그 갈래가 켜졌을 때 묶음 전체 값."""
    lines, coins = _shape(s)

    def cap(drop_lines=(), drop_coin=()):
        L = [None if i in drop_lines else l for i, l in enumerate(lines)]
        Cs = [[[None if (k, j, p) in drop_coin else x for p, x in enumerate(ent)] for j, ent in enumerate(ents)] for k, ents in enumerate(coins)]
        return _capture(_rebuild(s, L, Cs), A, names, branch)

    def nz(d):
        return {k: v for k, v in d.items() if abs(v) > 1e-9}

    out = {}
    for h, subs in _groups(lines):
        if not lines[h].strip() and not subs:
            continue
        none = cap(drop_lines=(h, *subs))
        honly = cap(drop_lines=tuple(subs)) if subs else None
        out[("s", h)] = nz(_diff(honly if subs else cap(), none))
        for i in subs:
            with_i = cap(drop_lines=tuple(x for x in subs if x != i))
            out[("s", i)] = nz(_diff(with_i, none if ALT_SUB.search(lines[i]) else honly))
    for k, ents in enumerate(coins):
        for j, ent in enumerate(ents):
            for h, subs in _groups(ent):
                grp = [(k, j, p) for p in [h, *subs]]
                none = cap(drop_coin=tuple(grp))
                honly = cap(drop_coin=tuple((k, j, p) for p in subs)) if subs else cap()
                out[("c", k, j, h)] = nz(_diff(honly, none))
                for p in subs:
                    with_p = cap(drop_coin=tuple((k, j, x) for x in subs if x != p))
                    out[("c", k, j, p)] = nz(_diff(with_p, none if ALT_SUB.search(ent[p]) else honly))
    return out


def excluded_why(line, s, A, names, branch):
    """엔진이 위력·피해에서 일부러 빼는 줄의 까닭 (없으면 '')."""
    if line in score.ego_superseded(s):
        return "상급 줄에 밀림"
    if line in score.ego_replaced(s, A, names):
        return "하위 줄이 대신함"
    h = line.split("\n")[0]
    if score.EGO_ALLY_TG.search(h):
        return "아군 대상 갈래"
    if not score.ego_in_branch(line, branch):
        return f"대상 수 갈래({branch}) 밖"
    if "합 패배" in line and parse_mods([line.replace("합 패배", "")]) != parse_mods([]):
        return "합 패배 줄 안 읽음"
    return ""


def buff_atoms(s, A):
    """엔진이 세는 데이터 상태이상 (score.ego_buffs 뒤, skill_metrics 가 세는 것만): [(자리, 키워드, 누구, 횟수?, 양, 배수, 까닭)]."""
    nohit = bool(score.NOHIT & set(s.get("skill_scripts") or []))
    p = score.head_chance(A["sp_high"])
    crit = A.get("crit_rate_other", 0.15)
    out = []
    for b in score.ego_buffs(s, A):
        if b["keyword"] not in MAIN_EN:
            continue
        if b["side"] != "enemy" and b["keyword"] not in ("Breath", "Charge"):
            continue
        sc = b.get("script") or ""
        f = p if "Head" in sc else (1 - p) if "Tail" in sc else crit if "Critical" in sc else 1.0
        why = "앞면" if "Head" in sc else "뒷면" if "Tail" in sc else "크리티컬" if "Critical" in sc else ""
        if nohit and b["side"] == "enemy":
            f, why = 0.0, "피해 없는 스킬"
        who = {"enemy": "tg", "self": "me"}.get(b["side"], "other")
        for cnt, v in ((False, b.get("potency") or 0), (True, b.get("count") or 0)):
            if v > 0:
                amt = v / f if f not in (0.0, 1.0) else v
                out.append((b.get("when") or "skill", MAIN_EN[b["keyword"]], who, cnt, round(amt, 3), f, why))
    return out


def attach_line(b, pool, attach):
    """데이터 상태이상 원자 하나를 붙일 설명문 줄. 키워드가 나오는 자리마다 점수: 위력/횟수가 맞음, 양이 바로 뒤, 주기·얻기 동사가 가까이,
    'N당'·'위력과' 같은 참조는 깎음. 줄 점수: 앞면/뒷면/크리티컬이 맞음, 이미 같은 원자가 붙은 줄은 깎음."""
    when, kr, who, cnt, amt, f, why = b
    occ = re.compile(r"\[?" + re.escape(kr) + r"(?!\s*(?:폭발|-|범람|증폭|역장|보호))\]?")
    best, bs = None, None
    for it in pool:
        t = it[2]
        top = None
        for m in occ.finditer(t):
            aft = t[m.end():m.end() + 24]
            c_ = bool(re.match(r"\s*(?:위력\s*)?(?:과|와)?\s*(?:\[[^\]]*\]\s*)?횟수", aft))
            sc = 2 if c_ == cnt else -2
            if re.match(r"\s*(?:위력\s*)?(?:횟수\s*)?(?:을|를)?\s*\(?\s*" + re.escape(f"{amt:g}") + r"(?![\d.])", aft):
                sc += 3
            if re.search(r"얻|부여|증가|획득", aft[:30]):
                sc += 2
            if re.match(r"[^,.]{0,12}(?:당|위력과|위력 \+|만큼 (?!\[))", aft) or re.match(r"\s*(?:이|가)\s*(?:있|없)", aft):
                sc -= 3
            top = sc if top is None else max(top, sc)
        if top is None:
            continue
        sc = top
        flav = "크리티컬" if why == "크리티컬" else "앞면" if why == "앞면" else "뒷면" if why == "뒷면" else ""
        if flav:
            sc += 3 if flav in t else 0
        elif re.search(r"크리티컬|앞면|뒷면", t):
            sc -= 1
        sc -= 4 * sum(1 for x in attach.get(it[0], []) if x[1] == kr and x[3] == cnt)
        if bs is None or sc > bs:
            best, bs = it, sc
    return best


SUP_ALLY = re.compile(r"^\[(.+?)\] ([\d.]+) x (\d+)명")
SUP_ENEMY = re.compile(r"^적 \[(.+?)\] ([\d.]+)")
SUP_RES = [(re.compile(r"^정신력 ([\d.]+) 회복 x (\d+)명"), "정신력"), (re.compile(r"^체력 ([\d.]+)% 회복 x (\d+)명"), "체력%"),
           (re.compile(r"^체력 회복량 \+([\d.]+)% x (\d+)명"), "체력%+"), (re.compile(r"^체력 ([\d.]+) 회복 x (\d+)명"), "체력"),
           (re.compile(r"^보호막 ([\d.]+)% x (\d+)명"), "보호막%")]
SUP_SELFHP = re.compile(r"^자신 최대 체력 ([\d.]+)% 소모")


def sup_atom(name):
    """egosup 근거 이름 -> 원자 (종류, 누구, 이름, 횟수?, 양, 받는 수) 와 배수 설명."""
    note = ""
    m = re.search(r" \(안 셈: ([^)]*)\)", name)
    if m:
        note = "x0 (" + m.group(1) + ")"
    m2 = re.search(r" \((앞면|뒷면|크리티컬)[^)]*\)|\(다음 턴에도\)", name)
    if m2:
        note = (note + " " if note else "") + m2.group(0).strip()
    m = SUP_ALLY.match(name)
    if m:
        return ("st", "ally", m.group(1), None, float(m.group(2)), int(m.group(3))), note
    m = SUP_ENEMY.match(name)
    if m:
        return ("st", "tg", m.group(1), None, float(m.group(2)), None), note
    for rx, key in SUP_RES:
        m = rx.match(name)
        if m:
            return ("res", "ally", key, None, float(m.group(1)), int(m.group(2))), note
    m = SUP_SELFHP.match(name)
    if m:
        return ("res", "me", "체력%-", None, float(m.group(1)), None), note
    return None, note


# ---------------------------------------------------------------- 비교

def _fmt_atom(a):
    kind, who, key, cnt, v, ex = a
    vs = f"{v:+g}" if kind == "mod" else f"{v:g}"
    if kind == "mod" and key in ("dmg",):
        vs = f"{v * 100:+g}%"
    s = f"{who} {key}{' 횟수' if cnt else ''} {vs}" if kind != "mod" else f"{key} {vs}"
    if kind == "mod" and ex:
        s += f" ({ex})"
    if ex and kind != "mod":
        s += f" x{ex}"
    return s


def fmt(atoms):
    return "; ".join(_fmt_atom(a) for a in atoms) if atoms else "-"


def _eq(x, y):
    return abs(x - y) <= 1e-4 * max(1.0, abs(x), abs(y))


def jatoms(recs, coin_line):
    """convert 결과(items) -> 원자. 코인 줄은 코인·최종·기본 위력을 'pow' 로 (엔진 코인 cond_power 와 같은 묶음)."""
    out = []
    for r in recs:
        for it in r.get("items") or []:
            if it["k"] == "st":
                out.append(("st", it["who"], it["kw"], bool(it["cnt"]), float(it["n"]), None))
            else:
                k = it["mod"]
                if coin_line and k in ("coin", "final", "base"):
                    k = "pow"
                per = None
                if it.get("per"):
                    src = ",".join(f'{x["who"]}:{x["kw"]}' for x in it["per"]["src"])
                    per = f'{it["step"]:g}/{it["per"]["n"]:g} {src}' + (" cap" if it.get("capped") else "")
                out.append(("mod", "me", k, None, round(it["v"], 4), per))
    return out


def eatoms_mods(d, coin_line):
    """엔진 위력·피해 차이 -> 원자. 스킬 줄의 코인 지정 피해(c{k}dmg)는 dmg, 코인 줄의 c{k}pow·c{k}dmg 는 pow·dmg."""
    out = []
    agg = collections.defaultdict(float)
    for k, v in d.items():
        m = re.fullmatch(r"c\d+(pow|dmg)", k)
        key = m.group(1) if m else k
        if not coin_line and key == "pow":
            key = "coinpow"
        agg[key] += v
    for k, v in sorted(agg.items()):
        if abs(v) > 1e-9:
            out.append(("mod", "me", k, None, round(v, 4), None))
    return out


def _agg(atoms):
    acc, order = {}, []
    for a in atoms:
        k = (a[0], a[1], a[2], a[3], a[5])
        if k not in acc:
            order.append(k)
            acc[k] = 0.0
        acc[k] += a[4]
    return [(k[0], k[1], k[2], k[3], round(acc[k], 4), k[4]) for k in order]


def compare_atoms(E, J, eng_per, passive=False, sup_on=True):
    """(같음?, 까닭 목록). 같은 원자를 지우고 남은 것 짝 짓기. 위력·피해는 열쇠마다 합친다 ('가중치 +1, … 추가로 가중치 +1' = +2)."""
    E, J = _agg(E), _agg(J)

    def same(a, b, ign=()):
        if a[0] != b[0]:
            return False
        if "who" not in ign and a[1] != b[1]:
            return False
        if "key" not in ign and a[2] != b[2]:
            return False
        if "cnt" not in ign and a[3] is not None and b[3] is not None and a[3] != b[3]:
            return False
        if "val" not in ign and not _eq(a[4], b[4]):
            return False
        if "who" not in ign and a[0] != "mod" and a[5] is not None and b[5] is not None and a[5] != b[5]:
            return False
        return True
    for ign in ((),):
        for a in list(E):
            b = next((b for b in J if same(a, b, ign)), None)
            if b is not None:
                E.remove(a)
                J.remove(b)
    if not E and not J:
        return True, []
    causes = []
    for ign, cause in ((("val",), "value differs"), (("who",), "receiver differs"), (("cnt",), "potency vs count"), (("key",), "keyword/stat differs")):
        for a in list(E):
            b = next((b for b in J if same(a, b, ign)), None)
            if b is not None:
                E.remove(a)
                J.remove(b)
                if cause == "value differs" and (eng_per or (a[0] == "mod" and (a[5] or b[5]))):
                    cause = "scaling (per N / cap) differs"
                causes.append(cause)
    for a in E:
        causes.append("JSON missed an item")
    for b in J:
        causes.append("engine missed an item" if modeled(b, passive, sup_on) else "by design (engine excludes / does not model)")
    return False, causes


def modeled(a, passive=False, sup_on=True):
    """엔진이 이런 원자를 셈에 넣는가 (아니면 JSON 에만 있는 것은 '모형 밖').
    위력·피해: 스킬·코인 줄만 (패시브는 안 셈). 적 주 키워드: 데이터 buffs. 자신: 호흡·충전만. 아군·주 키워드 밖의 적 디버프·아군 회복: egosup 표."""
    kind, who, key = a[0], a[1], a[2]
    eg = lambda tbl: key in tbl or any(key.endswith(x) for x in tbl)
    if kind == "mod":
        return not passive and key in ("coin", "final", "clash", "base", "dmg", "pow", "weight")
    if kind == "st":
        if who == "tg":
            return (key in MAIN_KR and not passive) or (sup_on and eg(ESUP.DEFAULT["enemy"]))
        if who == "me":
            return key in ("호흡", "충전") and not passive
        if who == "ally":
            return sup_on and eg(ESUP.DEFAULT["ally"])
        return False
    if kind == "res":
        return who == "ally" and sup_on
    return False


def _first(causes):
    for c in CAUSES:
        if c in causes:
            return c
    return ""


def rx_atoms(recs, coin_line):
    """느슨하게 읽은 JSON (rx) -> 원자."""
    out = []
    for r in recs:
        for x in r.get("rx") or []:
            kind, who, key, cnt, v, ex = x
            if kind == "mod":
                if coin_line and key in ("coin", "final", "base"):
                    key = "pow"
                out.append(("mod", who, key, None, float(v), ex))
            else:
                out.append((kind, who, key, bool(cnt) if kind == "st" else None, float(v), ex))
    return out


def judge(E, recs, coin_line, eng_has_cond, eng_per, by_design="", passive=False, sup_on=True):
    """한 줄의 판정. 돌려주는 값: (판정, 까닭, 까닭 목록, JSON 요약, 참고(relaxed) 요약과 판정)."""
    if not recs:
        return "line-not-matched", "", [], "-", ""
    bad = next((r["bad"] for r in recs if r.get("bad")), None)
    if bad:
        R = rx_atoms(recs, coin_line)
        if not R and not E:
            rv = "relaxed: both empty"
        else:
            ok, cs = compare_atoms(E, R, eng_per, passive, sup_on)
            if by_design and not E:
                cs = [CAUSES[-1] if c == "engine missed an item" else c for c in cs]
            rv = "relaxed: same" if ok else "relaxed: differ (" + ", ".join(collections.OrderedDict.fromkeys(cs)) + ")"
        return f"JSON-unusable({bad})", "", [], f"(못 씀: {bad})", (fmt(R) + " => " if R else "") + rv
    J = jatoms(recs, coin_line)
    js = fmt(J)
    jconds = [r.get("cond") for r in recs if r.get("cond")]
    if jconds:
        js += " | 조건: " + "; ".join(
            (f'{c["who"]} {c["kw"]}{" 횟수" if c["cnt"] else ""} {c["op"]} {c["n"]:g}' if "raw" not in c else f'raw "{c["raw"][:40]}"') for c in jconds)
    ok, causes = compare_atoms(E, J, eng_per, passive, sup_on)
    if not E and J:
        if by_design and all(c == "engine missed an item" for c in causes):
            causes = ["by design (engine excludes / does not model)"] * len(causes)
        return "engine-made-nothing-but-JSON-has-effect", _first(causes), causes, js, ""
    if ok:
        j_has = bool(jconds) or any(r.get("c") for r in recs)
        if E and j_has != eng_has_cond:
            return "differ-condition-only", "condition differs", ["condition differs"], js, ""
        return "same", "", [], js, ""
    return "differ-content", _first(causes), causes, js, ""


# ---------------------------------------------------------------- 줄 모으기와 짝 짓기

def _match(recs_at, key, used):
    """같은 자리의 기록에서 이 줄의 짝: 같은 열쇠 → 이어 붙여 같은 열쇠(한 줄을 여러 효과로 나눔) → 포함 관계. (기록들, 방식)."""
    cand = [i for i, r in recs_at if r["t"] == key and i not in used]
    if cand:
        # 같은 문장이 여러 번(시점만 다름)이면 한 줄에 하나
        return [cand[0]], "exact"
    free = [(i, r) for i, r in recs_at if i not in used and r["t"]]
    for a in range(len(free)):
        acc, ids = "", []
        for i, r in free[a:]:
            if not key.startswith(acc + r["t"]):
                break
            acc += r["t"]
            ids.append(i)
            if acc == key:
                return ids, "split"
    for i, r in free:
        if len(key) >= 6 and len(r["t"]) >= 6 and (key in r["t"] or r["t"] in key) and min(len(key), len(r["t"])) / max(len(key), len(r["t"])) >= 0.5:
            return [i], "fuzzy"
    return [], ""


def ego_rows(e, recs, A, C, names):
    """E.G.O 하나의 행 목록."""
    rows = []
    recs = list(enumerate(recs))
    used = set()
    by_place = collections.defaultdict(list)
    for i, r in recs:
        by_place[(r["w"], r["id"], r["coin"])].append((i, r))
    # egosup 근거 (각성 = 첫 스킬, 재사용, 패시브)
    sup = collections.defaultdict(list)   # (skill id 또는 'p', 원문 앞 120자) -> [(원자, 배수 설명, 값)]
    nxt = [x for x in (e.get("awakening_next") or []) if x]
    _, why = ESUP.ego_support(e, C, (1.0, 1.0), names)
    for name, v, t in why:
        tag = None
        if name.endswith(" (패시브)"):
            name, tag = name[:-6], "p"
        elif name.endswith(" (재사용)"):
            name, tag = name[:-6], nxt[0]["id"] if nxt else None
        else:
            tag = (e.get("awakening") or {}).get("id")
        at, note = sup_atom(name)
        if at:
            sup[(tag, t)].append((at, note, v))
    skills = [("각성", e.get("awakening")), ("침식", e.get("corrosion"))] + [("재사용", x) for x in nxt]
    for tag, s in skills:
        if not s:
            continue
        branch = best_branch(s, A, names)
        mods = mod_atoms(s, A, names, branch)
        buffs = buff_atoms(s, A)
        lines, coins = _shape(s)
        sup_on = tag != "침식"
        # 줄 목록: (자리 열쇠, 코인 번호 또는 None, 원문, 머리 줄)
        items = []
        head = ""
        for i, l in enumerate(lines):
            if not l.strip():
                head = ""
                continue
            if l.strip()[0] not in "-·":
                head = l
            items.append((("s", i), None, l, head if l.strip()[0] in "-·" else ""))
        for k, ents in enumerate(coins):
            for j, ent in enumerate(ents):
                hd = ""
                for p, piece in enumerate(ent):
                    if not piece.strip():
                        continue
                    if piece.strip()[0] not in "-·":
                        hd = piece
                    items.append((("c", k, j, p), k, piece, hd if piece.strip()[0] in "-·" else ""))
        # 데이터 상태이상 -> 줄
        attach = collections.defaultdict(list)
        orphans = []
        for b in buffs:
            when = b[0]
            k = int(when[4:]) - 1 if when.startswith("coin") and when[4:].isdigit() else None
            it = attach_line(b, [it for it in items if it[1] == k], attach) or attach_line(b, items, attach)
            if it:
                attach[it[0]].append(b)
            else:
                orphans.append(b)
        for key_, k, raw, head in items:
            coin_line = k is not None
            E, notes = [], []
            d = mods.get(key_, {})
            E += eatoms_mods(d, coin_line)
            g = score.EGO_SUB.search(raw)
            if g:   # '서브 타겟에게 가하는 피해량 -50%': 엔진은 광역 값(추가 대상 몫)에만 곱한다 (score.sub_target_mult)
                E.append(("mod", "me", "dmg", None, -float(g.group(1)) / 100, None))
                notes.append("서브 타겟 몫에만 (sub_target_mult)")
            sups = sup.get((s["id"], raw.strip()[:120]), []) if sup_on else []
            for when, kr, who, cnt, amt, f, bwhy in attach.get(key_, []):
                if who == "other":   # 데이터 대상 'other'(Custom·EveryAlly …): 줄에 아군이 나오면 아군, 아니면 자신
                    who = "ally" if "아군" in raw or (head and "아군" in head) else "me"
                if who == "ally" and any(at[1] == "ally" and at[2] == kr for at, _, _ in sups):
                    notes.append(f"{kr} 데이터 buff 도 자기 상태 점수에 셈")
                    continue
                E.append(("st", who, kr, cnt, float(amt), None))
                if f != 1.0:
                    notes.append(f"{kr} x{f:.2f}" + (f" ({bwhy})" if bwhy else ""))
            for at, note, v in sups:
                E.append(at)
                if note:
                    notes.append(f"{at[2]} {note}")
            ex = excluded_why(raw, s, A, names, branch) if not coin_line else (
                "아군 대상 갈래" if score.EGO_ALLY_TG.search(raw) else "" if score.ego_in_branch(raw, branch) else f"대상 수 갈래({branch}) 밖")
            if "합 패배" in raw and not ex and parse_mods([raw.replace("합 패배", "")]) != parse_mods([]):
                ex = "합 패배 줄 안 읽음"
            has_cond = bool(COND_RE.search(JF.TAG.sub("", raw) if raw else "")) or bool(head and COND_RE.search(head))
            econd = "제외: " + ex if ex else ("조건 충족 가정" if has_cond and A.get("ego_cond_all", True) else ("조건 있음" if has_cond else "없음"))
            if notes:
                econd += " | " + ", ".join(notes)
            by_design = ex   # 침식 스킬의 서포트를 안 세는 것은 modeled(sup_on=False) 가 가린다
            place = f"{tag}:{s['id']}:" + (f"coin{k + 1}" if coin_line else "skill")
            nk = JF.norm(raw)
            wk = ("s", s["id"], k)
            ids, how = _match(by_place.get(wk, []), nk, used)
            if not ids:   # 다른 자리 (스킬 줄 <-> 코인 줄)에 둔 경우
                for wk2, lst in by_place.items():
                    if wk2[0] == "s" and wk2[1] == s["id"] and wk2 != wk:
                        ids, how = _match(lst, nk, used)
                        if ids:
                            how = "other-place:" + how
                            break
            used.update(ids)
            mrecs = [dict(recs[i][1]) for i in ids]
            per = bool(PER_RE.search(raw)) or bool(head and PER_RE.search(head))
            if not mrecs and not E and TAG_ONLY.fullmatch(raw.strip()):
                v, cause, causes, js, rxs, how = "same", "", [], "-", "", "tag-only"
            else:
                v, cause, causes, js, rxs = judge(E, mrecs, coin_line, has_cond, per, by_design, False, sup_on)
            rows.append({"ego_id": e["id"], "ego": e["name_kr"], "sinner": e["sinner_kr"], "place": place, "raw": raw.strip(),
                         "key": nk, "engine": fmt(E), "engine_cond": econd, "json": js, "json_relaxed": rxs, "match": how or "-",
                         "verdict": v, "cause": cause, "causes": "; ".join(collections.OrderedDict.fromkeys(causes))})
        for when, kr, who, cnt, amt, f, bwhy in orphans:
            rows.append({"ego_id": e["id"], "ego": e["name_kr"], "sinner": e["sinner_kr"], "place": f"{tag}:{s['id']}:{when}",
                         "raw": f"(데이터 buff, 설명문 줄 없음) {kr}", "key": f"@buff:{kr}{'횟수' if cnt else ''}", "engine": fmt([("st", who, kr, cnt, amt, None)]),
                         "engine_cond": "", "json": "-", "json_relaxed": "", "match": "-", "verdict": "line-not-matched",
                         "cause": "JSON missed an item", "causes": "JSON missed an item"})
    # 패시브
    for p in e.get("passives") or []:
        lines = p["desc_kr"].split("\n")
        on = (p.get("min_uptie") or 1) <= C.get("uptie", 4)
        head = ""
        for l in lines:
            if not l.strip():
                head = ""
                continue
            if l.strip()[0] not in "-·":
                head = l
            E, notes = [], []
            if on:
                for at, note, v in sup.get(("p", l.strip()[:120]), []):
                    E.append(at)
                    if note:
                        notes.append(f"{at[2]} {note}")
            has_cond = bool(COND_RE.search(l)) or bool(l.strip()[0] in "-·" and head and COND_RE.search(head))
            econd = ("제외: 연결 5 패시브" if not on else ("조건 충족 가정" if has_cond else "없음")) + (" | " + ", ".join(notes) if notes else "")
            nk = JF.norm(l)
            ids, how = _match(by_place.get(("p", p["id"], None), []), nk, used)
            used.update(ids)
            mrecs = [dict(recs[i][1]) for i in ids]
            # 엔진은 E.G.O 패시브의 위력·피해량·자기 상태를 계산에 넣지 않는다 (서포트만): JSON 의 그런 효과는 '모형 밖'
            v, cause, causes, js, rxs = judge(E, mrecs, False, has_cond, bool(PER_RE.search(l)), "" if on else "연결 5 패시브", True, on)
            rows.append({"ego_id": e["id"], "ego": e["name_kr"], "sinner": e["sinner_kr"], "place": f"passive:{p['id']}", "raw": l.strip(),
                         "key": nk, "engine": fmt(E), "engine_cond": econd, "json": js, "json_relaxed": rxs, "match": how or "-",
                         "verdict": v, "cause": cause, "causes": "; ".join(collections.OrderedDict.fromkeys(causes))})
    # 엔진 줄과 짝이 없는 JSON 효과
    for i, r in recs:
        if i in used or not r["t"]:
            continue
        has = bool(r.get("items")) or bool(r.get("rx")) or bool(r.get("bad"))
        place = f"passive:{r['id']}" if r["w"] == "p" else f"json:{r['id']}:" + (f"coin{r['coin'] + 1}" if r["coin"] is not None else "skill")
        rows.append({"ego_id": e["id"], "ego": e["name_kr"], "sinner": e["sinner_kr"], "place": place, "raw": "(JSON 만) " + r["t"],
                     "key": "@json:" + r["t"], "engine": "-", "engine_cond": "", "json": fmt(jatoms([r], r["coin"] is not None)) if r.get("items") else
                     (f"(못 씀: {r['bad']})" if r.get("bad") else "-"), "json_relaxed": "", "match": "-",
                     "verdict": "line-not-matched", "cause": "", "causes": "" if not has else "JSON-only line"})
    return rows


def compare_all(T, A=None):
    A = A or assumptions()
    C = sup_cfg(A)
    names = id_names()
    with open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8") as f:
        egos = json.load(f)
    rows = []
    for e in egos:
        recs = T["egos"].get(str(e["id"]))
        if recs is None:
            rows.append({"ego_id": e["id"], "ego": e["name_kr"], "sinner": e["sinner_kr"], "place": "-", "raw": "(JSON 에 E.G.O 없음)", "key": "@missing",
                         "engine": "-", "engine_cond": "", "json": "-", "json_relaxed": "", "match": "-", "verdict": "line-not-matched", "cause": "", "causes": ""})
            continue
        rows += ego_rows(e, recs, A, C, names.get(e["sinner_kr"], ()))
    return rows


# ---------------------------------------------------------------- 출력

COLS = ("ego_id", "ego", "sinner", "place", "raw", "engine", "engine_cond", "json", "json_relaxed", "match", "verdict", "cause", "causes")


def vkey(v):
    return "JSON-unusable" if v.startswith("JSON-unusable") else v


def summary(rows):
    byv = collections.Counter(vkey(r["verdict"]) for r in rows)
    unus = collections.Counter(r["verdict"][len("JSON-unusable("):-1] for r in rows if r["verdict"].startswith("JSON-unusable"))
    byc = collections.Counter(r["cause"] for r in rows if r["cause"])
    allc = collections.Counter(c for r in rows for c in r["causes"].split("; ") if c)
    per = collections.Counter()
    for r in rows:
        if r["verdict"] in ("differ-content", "engine-made-nothing-but-JSON-has-effect") and r["cause"] != CAUSES[-1]:
            per[(r["ego_id"], r["ego"])] += 1
    match = collections.Counter(r["match"].split(":")[0] if r["match"] != "-" else "-" for r in rows)
    rel, relc = collections.Counter(), collections.Counter()
    for r in rows:
        m = re.search(r"relaxed: (same|both empty|differ) ?(?:\((.*)\))?$", r.get("json_relaxed") or "")
        if m:
            rel[m.group(1)] += 1
            for c in (m.group(2) or "").split(", "):
                if c:
                    relc[c] += 1
    return {"rows": len(rows), "by_verdict": dict(byv.most_common()), "json_unusable_reasons": dict(unus.most_common()),
            "by_cause": dict(byc.most_common()), "by_cause_all_items": dict(allc.most_common()), "match_kind": dict(match.most_common()),
            "json_unusable_relaxed": dict(rel.most_common()), "json_unusable_relaxed_causes": dict(relc.most_common()),
            "top_differing_ego": [{"id": k[0], "name": k[1], "lines": v} for k, v in per.most_common(20)]}


def snapshot(rows):
    """어긋난 줄마다 안정된 열쇠 (E.G.O id, 자리, jsonfx.norm 원문) + 판정 + 까닭, 그리고 판정 수."""
    out, seen = {}, collections.Counter()
    for r in rows:
        if r["verdict"] == "same":
            continue
        k = f'{r["ego_id"]}|{r["place"]}|{r["key"]}'
        seen[k] += 1
        if seen[k] > 1:
            k += f"#{seen[k]}"
        rel = (r.get("json_relaxed") or "").split("=> ")[-1] if r["verdict"].startswith("JSON-unusable") else ""
        out[k] = f'{r["verdict"]} / {r["cause"] or "-"}' + (f" / {rel}" if rel else "")
    return {"counts": {"rows": len(rows), **{v: sum(1 for r in rows if vkey(r["verdict"]) == v) for v in VERDICTS}}, "lines": dict(sorted(out.items()))}


def write_out(rows, out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "ego_lines.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(out, "ego_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary(rows), f, ensure_ascii=False, indent=1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", default=os.environ.get(ENV), help=f"Gemini E.G.O JSON (기본: 환경 변수 {ENV})")
    ap.add_argument("--table", help="Gemini 원본 대신 작은 표 (manual/json_effects/egos.json)")
    ap.add_argument("--out", help="ego_lines.csv, ego_summary.json 을 쓸 폴더")
    ap.add_argument("--snapshot", help="시험용 스냅숏 json 을 쓸 곳")
    ap.add_argument("--export-table", help="비교에 쓰는 것만 담은 작은 표를 쓸 곳")
    a = ap.parse_args(argv)
    if not a.table and not a.json:
        sys.exit(f"[effcmp_ego] Gemini E.G.O JSON 경로가 없음: --json <ego.json> 또는 환경 변수 {ENV} (아니면 --table)")
    T = load_json_side(a.json, a.table)
    if a.export_table:
        write_table(T, a.export_table)
        print(f"[effcmp_ego] 표 -> {a.export_table} ({os.path.getsize(a.export_table) // 1024} KB)")
    if not (a.out or a.snapshot):
        return
    rows = compare_all(T)
    if a.out:
        write_out(rows, a.out)
        print(f"[effcmp_ego] {len(rows)} 줄 -> {a.out}")
    if a.snapshot:
        os.makedirs(os.path.dirname(os.path.abspath(a.snapshot)), exist_ok=True)
        with open(a.snapshot, "w", encoding="utf-8") as f:
            json.dump(snapshot(rows), f, ensure_ascii=False, indent=0, sort_keys=True)
        print(f"[effcmp_ego] 스냅숏 -> {a.snapshot}")
    print(json.dumps(summary(rows)["by_verdict"], ensure_ascii=False))


if __name__ == "__main__":
    main()
