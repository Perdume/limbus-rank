"""V8 두 해석기 대조 공용: 같은 원문 줄을 엔진(설명문 정규식)과 Gemini 효과 JSON 이 각각 어떻게 읽었는지 줄마다 맞댄다.

- 엔진 쪽: 효과 JSON 층을 켜되 sim.json_override 를 '기록만' 하는 것으로 바꿔 돌린다. 그러면 엔진이 원문 줄마다 만든
  이벤트·규칙에 원문 줄 꼬리표(_jraw)만 붙고 내용은 설명문 모드 그대로다 (test_v8_lines 가 같음을 확인).
- JSON 쪽: Gemini 원본(v7 수정본, 프로젝트 파일 limbus-audit/gemini-text/fix7/out/identities.json)을 jsonfx 처럼 줄 열쇠(norm·시점)로
  맞추되, jsonfx 가 '바로 못 씀'으로 버린 줄도 status_actions·power_modifiers·condition 에 단순한 값이 있으면 맞댄다.
- 원본이 없으면 저장소의 manual/json_effects/identities.json (jsonfx 가 뽑은 바로 쓸 효과만) 으로 좁혀 맞댄다.
"""
import contextlib
import copy
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import jsonfx as JF  # noqa: E402
import sim  # noqa: E402

GEMINI_DIR = os.environ.get("LIMBUS_GEMINI_DIR", "/mnt/project-files/limbus-audit/gemini-text/fix7/out")
_G = {}

PM = {"코인 위력": "coin", "최종 위력": "final", "스킬 위력": "final", "합 위력": "clash", "기본 위력": "base"}
OPS = {">=": "ge", ">": "gt", "<": "lt", "<=": "le", "==": "eq", "=": "eq"}


def gemini(name="identities.json"):
    """Gemini 원본 (읽기만). 없으면 None."""
    if name not in _G:
        p = os.path.join(GEMINI_DIR, name)
        _G[name] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
    return _G[name]


def gemini_by_id():
    g = gemini()
    if g is None:
        return None
    if "_by" not in _G:
        _G["_by"] = {int(i["id"]): i for i in g["identities"]}
    return _G["_by"]


@contextlib.contextmanager
def tag_only():
    """효과 JSON 층의 줄 꼬리표만 붙이고 바꾸지는 않게: 엔진 읽기를 줄마다 기록한다."""
    cap = []
    orig = sim.json_override
    old_env = os.environ.get("LIMBUS_EFFECT_SOURCE")

    def rec(jx, rules, events, defs, buffs=None, passive=False):
        cap.append({"rules": copy.deepcopy(rules), "events": copy.deepcopy(events), "buffs": buffs, "passive": passive})
        return 0.0, 0.0, 0.0, 0.0
    os.environ["LIMBUS_EFFECT_SOURCE"] = "json"
    sim.json_override = rec
    try:
        yield cap
    finally:
        sim.json_override = orig
        if old_env is None:
            os.environ.pop("LIMBUS_EFFECT_SOURCE", None)
        else:
            os.environ["LIMBUS_EFFECT_SOURCE"] = old_env


@contextlib.contextmanager
def effect_source(v):
    """LIMBUS_EFFECT_SOURCE 를 잠시 v 로 (jsonfx.enabled() 는 compile_identity 마다 환경 변수를 읽는다)."""
    old = os.environ.get("LIMBUS_EFFECT_SOURCE")
    os.environ["LIMBUS_EFFECT_SOURCE"] = v
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("LIMBUS_EFFECT_SOURCE", None)
        else:
            os.environ["LIMBUS_EFFECT_SOURCE"] = old


def engine_lines(ident, defs):
    """{(자리, 원문 줄): {"evs": [...], "rules": [...], "buffs": 스킬 buffs 또는 None}} — json_override 가 보는 그대로의 엔진 읽기."""
    with tag_only() as cap:
        out = sim.compile_identity(ident, defs)
    lines = {}
    for c in cap:
        for kind, lst in (("evs", c["events"]), ("rules", c["rules"])):
            for x in lst:
                t = x.get("_jraw")
                if t is None:
                    continue
                t = (tuple(t[0]), t[1])
                d = lines.setdefault(t, {"evs": [], "rules": [], "buffs": c["buffs"]})
                d[kind].append(x)
    return lines, out


JSON_KEYS = ("_jraw", "_nocond", "json", "jstep", "jcapped")


def strip_tags(o, extra=()):
    """맞대기용 사본: 효과 JSON 층 꼬리표(_jraw·_nocond, extra 로 json·jstep·jcapped 와 값이 None 인 칸)와 파서·함수 객체를 뺀다
    (객체는 주소가 달라 이름만). json_override 는 새 이벤트에 "spec": None 을 적지 않는다 (e.get 으로 읽어 같은 뜻)."""
    if isinstance(o, dict):
        return {str(k): strip_tags(v, extra) for k, v in o.items() if k not in ("_jraw", "_nocond") + tuple(extra) and not (extra and v is None)}
    if isinstance(o, (list, tuple)):
        return [strip_tags(v, extra) for v in o]
    if isinstance(o, (set, frozenset)):
        return sorted(json.dumps(strip_tags(v, extra), sort_keys=True, ensure_ascii=False) for v in o)
    if isinstance(o, float):
        return round(o, 6)
    if o is None or isinstance(o, (bool, int, str)):
        return o
    return "<" + type(o).__name__ + ">"


def compiled_sig(out, extra=()):
    """compile_identity 결과 (스킬, 패시브 이벤트, …) 의 비교용 문자열."""
    return json.dumps(strip_tags(list(out), extra), sort_keys=True, ensure_ascii=False)


def json_recs(gi):
    """Gemini 인격 하나 -> {자리: {줄 열쇠: [(시점 열쇠, 효과)]}} (jsonfx.build 와 같은 열쇠)."""
    out = {}
    for (w, xid, coin), e in JF._effects(gi):
        out.setdefault((w, xid, coin), {}).setdefault(JF.norm(JF.own_text(e)), []).append((JF.trig(e.get("trigger")), e))
    return out


def match(recs_at, raw):
    """원문 줄 하나에 맞는 JSON 효과들 (jsonfx 와 같게: 열쇠가 같고, 시점이 둘 이상이면 원문 꼬리표와 같은 것)."""
    rs = (recs_at or {}).get(JF.norm(raw)) or []
    if len({t for t, _ in rs}) > 1:
        rs = [x for x in rs if x[0] == JF.tag_of(raw)]
    return [e for _, e in rs]


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def j_status(e):
    """JSON 효과의 단순 부여·획득 [(who, 자원, n, 횟수?)] 와 단순하지 않은 동작 수."""
    simple, other = [], 0
    for a in e.get("status_actions") or []:
        act, kw, r = a.get("action"), (a.get("keyword") or "").strip(), a.get("receiver") or {}
        side = r.get("side")
        if act in ("부여", "얻음", "증가") and kw and _num(a.get("value")) and a["value"] > 0 and float(a["value"]) == int(a["value"]) \
                and a.get("unit") in (None, "flat") and not a.get("formula") and not a.get("per") and not a.get("sources") \
                and side in ("enemy", "self") and (r.get("count") or 1) <= 1 and not r.get("pick") and a.get("stat") in (None, "위력", "횟수"):
            simple.append(("tg" if side == "enemy" else "me", sim.key(kw), int(a["value"]), a.get("stat") == "횟수"))
        else:
            other += 1
    return simple, other


def e_status(evs):
    return [(e["who"], e["res"], e["n"], bool(e.get("cnt"))) for e in evs if e["op"] in ("gain", "give") and _num(e.get("n"))]


def j_mods(e):
    """JSON 고정 위력·피해 수정 {종류: 값} (비례는 따로), 단순하지 않은 수."""
    fixed, per, other = {}, [], 0
    for kind, m in [("power", m) for m in e.get("power_modifiers") or []] + [("damage", m) for m in e.get("damage_modifiers") or []]:
        k = PM.get(m.get("stat")) if kind == "power" else "dmg" if (m.get("stat") or "") in ("피해량", "가하는 피해량") else None
        if not k or not _num(m.get("value")) or m.get("formula") or (m.get("receiver") or {}).get("side", "self") not in ("self", None) \
                or (kind == "damage" and m.get("unit") not in (None, "percent")):
            other += 1
            continue
        sg = -1 if m.get("direction") == "decrease" else 1
        sc = 1 / 100 if k == "dmg" else 1.0
        if m.get("mode") == "fixed":
            fixed[k] = round(fixed.get(k, 0.0) + float(m["value"]) * sc * sg, 4)
        elif m.get("mode") == "scaling" and _num(m.get("per")):
            per.append({"mod": k, "step": round(float(m["value"]) * sc * sg, 4), "per": float(m["per"]),
                        "max": None if m.get("max_value") is None else round(float(m["max_value"]) * sc * sg, 4),
                        "src": [((x.get("who") or "?"), (x.get("keyword") or x.get("metric") or "?").strip(), x.get("stat") == "횟수")
                                for x in m.get("sources") or []]})
        else:
            other += 1
    return fixed, per, other


def e_mods(rules):
    """엔진 규칙의 위력·피해 수정: 고정 {종류: 합}, 비례 [(종류, 최대, 당 n)]."""
    fixed, per = {}, []
    for r in rules:
        m = r.get("mod") or {}
        pr = (r.get("spec") or {}).get("per") or (r["gate"] if r.get("gate") and r["gate"][4] in ("당", "마다") else None)
        for k, v in m.items():
            if not v:
                continue
            if pr:
                n_ = pr[3]
                per.append({"mod": k, "max": round(v, 4), "per": float(n_), "line": r.get("line")})
            else:
                fixed[k] = round(fixed.get(k, 0.0) + v, 4)
    return fixed, per


def j_cond(e):
    c = e.get("condition")
    if not c:
        return None
    if c.get("subject") in ("self", "target") and (c.get("keyword") or "").strip() and OPS.get(c.get("operator")) and _num(c.get("value")) \
            and c.get("unit") in (None, "flat", "count") and not c.get("any") and not c.get("all"):
        return ("me" if c["subject"] == "self" else "tg", sim.key(c["keyword"].strip()), c.get("stat") == "횟수", OPS[c["operator"]], float(c["value"]))
    return {"raw": c.get("raw")}


def e_conds(xs):
    """엔진 조건 (who, 자원, 횟수?, op, n) 목록 — 항이 하나인 문턱만."""
    out = []
    for x in xs:
        for g in (x.get("spec") or {}).get("gates") or ():
            if g[2] == "any":   # 갈래 중 하나 ("[A]가 3 이상이거나 [B]가 …"): 문턱 하나로 맞대지 않는다
                out.append(("any", tuple(t[1] for t in g[0]), None, "any", 0.0))
            elif len(g[0]) == 1:
                t = g[0][0]
                out.append((t[0], t[1], bool(t[2]), g[2], float(g[3])))
            else:
                out.append(("multi", tuple(t[1] for t in g[0]), None, g[2], float(g[3])))
        if x.get("gate") and x["gate"][4] not in ("당", "마다"):
            g = x["gate"]
            out.append((g[0], g[1], bool(g[2]), "lt" if g[4] == "미만" else "ge", float(g[3])))
    return out


def same_cond(a, b):
    """'1 이상' 과 '0 초과', '있으면'(has 1) 은 같은 뜻."""
    def nrm(c):
        who, res, cnt, op, n = c
        if op == "gt" and float(n).is_integer():
            op, n = "ge", n + 1
        if op == "has":
            op = "ge"
        if op == "le" and float(n).is_integer():
            op, n = "lt", n + 1
        return (who, res, cnt, op, n)
    return nrm(a) == nrm(b)


def diff_status(es, js):
    """두 목록의 차이를 갈래로: 부여량 / 대상 / 위력·횟수 / 엔진에만 / JSON 에만."""
    es, js = list(es), list(js)
    for x in list(es):
        if x in js:
            es.remove(x)
            js.remove(x)
    out = []
    for kind, same in (("부여량", lambda a, b: a[0] == b[0] and a[1] == b[1] and a[3] == b[3]),
                       ("대상", lambda a, b: a[1] == b[1] and a[2] == b[2] and a[3] == b[3]),
                       ("위력·횟수", lambda a, b: a[0] == b[0] and a[1] == b[1])):
        for x in list(es):
            y = next((y for y in js if same(x, y)), None)
            if y:
                out.append((kind, x, y))
                es.remove(x)
                js.remove(y)
    out += [("엔진에만", x, None) for x in es] + [("JSON 에만", None, y) for y in js]
    return out


# 조건 이름: JSON 은 상태 값을 이름으로, 엔진은 '@' 값으로 적는다 (같은 뜻)
J_COND_NAME = {"속도": "@속도", "정신력": "@정신력", "개수": "@부정 효과", "체력": "@체력%"}
# 위력·피해 수치를 맞대지 않는 JSON 칸: 그 줄은 JSON 이 수치를 다른 칸(직접 피해·계산식·특수 처리)에 적었다
MOD_SKIP = ("direct_damage", "unparsed_numbers", "special_mechanics", "resource_changes", "replaces", "chance", "chance_formula", "repeat")


def data_cover(x, buffs, coin):
    """데이터 부여(buffs)가 같은 시점에 그 자원을 주는가: None(아님) / 'same'(같은 양) / 'diff'(양 다름)."""
    w_ = "skill" if coin is None else f"coin{coin + 1}"
    hit = None
    for b in buffs or ():
        if b["when"] != w_ and coin is not None:
            continue
        if sim.key(sim.ID2NAME.get(b["keyword"], b["keyword"])) != x[1] and b["keyword"] != x[1]:
            continue
        v = b["count"] if x[3] else b["potency"]
        if not v:
            continue
        if v == x[2] or v < 0:   # -1: 계산식 자리표시
            return "same"
        hit = "diff"
    return hit


def compare_identity(ident, defs, gi, lines=None):
    """인격 하나: 엔진이 효과를 만든 원문 줄마다 JSON 과 맞댄 결과 목록. diffs = [(갈래, 엔진, JSON)]."""
    if lines is None:
        lines, _ = engine_lines(ident, defs)
    jr = json_recs(gi) if gi else {}
    rows = []
    for (wkey, raw), d in lines.items():
        es = match(jr.get(wkey), raw)
        row = {"id": ident["id"], "where": list(wkey), "raw": raw, "matched": bool(es), "diffs": [], "notes": [],
               "bad": sorted({k for e in es for k in JF.BAD if e.get(k)})}
        rows.append(row)
        if not es:
            continue
        jst, jother, jfix, jper, jmo, jcs = [], 0, {}, [], 0, []
        for e in es:
            s_, o_ = j_status(e)
            jst += s_
            jother += o_
            f_, p_, m_ = j_mods(e)
            for k, v in f_.items():
                jfix[k] = round(jfix.get(k, 0.0) + v, 4)
            jper += p_
            jmo += m_
            c_ = j_cond(e)
            if c_:
                jcs.append(c_)
        est = e_status(d["evs"])
        special = any(e["op"] not in ("gain", "give") or set(e) - sim.JF_EV_KEYS for e in d["evs"]) \
            or any(set(r) - sim.JF_RULE_KEYS for r in d["rules"])
        for k, a, b in diff_status(est, jst):
            if k == "JSON 에만":
                cov = data_cover(b, d.get("buffs"), wkey[2])
                if cov == "same":
                    continue   # 데이터 부여가 같은 양을 맡음: 시뮬 결과는 같다
                if cov == "diff":
                    row["notes"].append(("데이터 부여량이 JSON 과 다름", None, b))
                    continue
                if jother:
                    row["notes"].append(("JSON 에만 (JSON 에 단순하지 않은 동작도 있음)", a, b))
                    continue
                if special:
                    row["notes"].append(("JSON 에만 (엔진 특수 처리 줄)", a, b))
                    continue
            if k == "엔진에만" and jother:
                row["notes"].append(("엔진에만 (JSON 은 단순하지 않은 동작)", a, b))
                continue
            row["diffs"].append(("상태:" + k, a, b))
        efix, eper = e_mods(d["rules"])
        if not row["bad"] or not set(row["bad"]) & set(MOD_SKIP):
            if jmo == 0 and not jper and not eper and not special:
                for k in sorted(set(efix) | set(jfix)):
                    if abs(efix.get(k, 0.0) - jfix.get(k, 0.0)) > 1e-6:
                        row["diffs"].append(("위력:" + k, efix.get(k), jfix.get(k)))
            if jper and eper and len(jper) == 1 and len(eper) == 1:
                a, b = eper[0], jper[0]
                if a["per"] != b["per"]:
                    row["diffs"].append(("비례:당 수", a["per"], b["per"]))
                if b["max"] is not None and abs(a["max"] - b["max"]) > 1e-6 and a["mod"] == b["mod"]:
                    row["diffs"].append(("비례:최대", a["max"], b["max"]))
            elif eper and not jper and jfix and not jmo:
                row["diffs"].append(("비례:엔진은 비례, JSON 은 고정", eper, jfix))
            elif jper and not eper and efix and not special:
                row["diffs"].append(("비례:JSON 은 비례, 엔진은 고정", efix, jper))
        ecs = e_conds(d["evs"] + d["rules"])
        for jc in jcs:
            if not isinstance(jc, tuple):
                continue
            jc = (jc[0], J_COND_NAME.get(jc[1], jc[1]), jc[2], jc[3], jc[4])
            if not ecs:
                continue
            if any(isinstance(ec[2], bool) and same_cond(ec, jc) for ec in ecs):
                continue
            if any(ec[0] in ("used", "will") and same_cond(("me",) + tuple(ec[1:]), jc) for ec in ecs if isinstance(ec[2], bool)):
                row["notes"].append(("조건: JSON 은 '소모한 양'을 보유량으로 적음 (JSON 표기 한계)", ecs, jc))
                continue
            if any(ec[0] in ("any", "multi") for ec in ecs):
                row["notes"].append(("조건: 엔진은 여러 항·갈래", ecs, jc))
                continue
            row["diffs"].append(("조건", ecs, jc))
        row.update(est=est, jst=jst, efix=efix, jfix=jfix, ecs=ecs, jcs=jcs)
    return rows


# 엔진이 일부러 모형 밖으로 빼는 줄 (sim.SKIP_WORDS 와 그 밖의 보스 한 명 모형 밖 상황)
OUT_OF_MODEL = tuple(sim.SKIP_WORDS) + ("복귀", "서브 타겟", "2명 이상", "수비 스킬", "수비스킬", "버려지", "앙갚음", "[연]", "광신도",
                                        "조작 패널", "부여한 아군", "대상이 아군", "흑운회 소속", "피격 시", "피격시", "공격자가 없거나",
                                        "해당 슬롯", "도발치", "전투에 오트쿠튀르", "아군 오트쿠튀르")


def json_only(ident, defs, gi, lines=None):
    """엔진이 그 자리(스킬·코인·패시브)에서 같은 자원·같은 수정 종류를 하나도 만들지 않았는데 JSON 은 단순 부여·위력 수정을 적은 줄.
    엔진의 원문 줄은 메커니즘 스크립트가 고쳐 쓸 수 있어(text_ident) 줄 문장이 아니라 자리·내용으로 맞댄다.
    out_of_model=True 는 엔진이 일부러 빼는 상황(처치·사망·아군·대기 등)의 줄."""
    if lines is None:
        lines, _ = engine_lines(ident, defs)
    have = {}
    for (wk, raw), d in lines.items():
        h = have.setdefault(wk, {"st": set(), "mod": set()})
        h["st"] |= {(x[0], x[1]) for x in e_status(d["evs"])} | {(e["who"], e["res"]) for e in d["evs"]}
        h["mod"] |= {k for r in d["rules"] for k, v in (r.get("mod") or {}).items() if v}
    allsk = {s["id"]: s for s in ident["skills"] + ident["extra_skills"]}
    M = sim.MX.get(ident["id"])
    msrc = ""
    if M is not None and getattr(M, "__file__", None):
        msrc = open(M.__file__, encoding="utf-8").read()
    t2 = sim.text_ident(ident)
    rew = JF.norm("".join(sim.text_ident(ident) is not ident and
                          ([p["desc_kr"] for p in t2["passives"]] + [s["desc_kr"] + "".join(x for c in s["coins"] for x in c["desc_kr"])
                                                                   for s in t2["skills"] + t2["extra_skills"]]) or []))
    out = []
    for (w, xid, coin), e in JF._effects(gi):
        if w == "s" and xid not in allsk:
            continue   # 수비 스킬 등 엔진이 효과를 읽지 않는 자리
        st, other = j_status(e)
        fx, pr, mo = j_mods(e)
        if not (st or fx) or any(e.get(k) for k in JF.BAD):
            continue
        sk = allsk.get(xid) if w == "s" else None
        st = [x for x in st if not data_cover(x, (sk or {}).get("buffs"), coin)]
        h = have.get((w, xid, coin), {"st": set(), "mod": set()})
        hs = have.get((w, xid, None), {"st": set(), "mod": set()}) if coin is not None else {"st": set(), "mod": set()}
        miss_st = [x for x in st if (x[0], x[1]) not in h["st"] | hs["st"]]
        miss_fx = {k: v for k, v in fx.items() if k not in h["mod"] | hs["mod"]}
        if not miss_st and not miss_fx:
            continue
        txt = (e.get("description") or "") + " " + ((e.get("condition") or {}).get("raw") or "") + " " + (e.get("trigger") or "")
        # 원문에서 그 줄과 머리 줄("사망 시, … 아래 효과", "[연] : …")을 찾아 함께 본다
        if w == "p":
            p = next((p for p in ident["passives"] if p["id"] == xid), None)
            pl = ((p or {}).get("desc_kr") or "").split("\n")
        elif coin is None:
            pl = (sk or {}).get("desc_kr", "").split("\n")
        else:
            cs_ = (sk or {}).get("coins") or []
            pl = [l for d_ in (cs_[coin]["desc_kr"] if coin < len(cs_) else []) for l in d_.split("\n")]
        k_ = next((k for k, l in enumerate(pl) if (e.get("description") or "")[:12] in l), None)
        if k_ is not None:
            txt += " " + pl[k_]
            for l in reversed(pl[:k_ + 1]):
                txt += " " + l
                if l.strip() and not re.match(r"\s*[-·]", l):
                    break
        # 메커니즘 스크립트(pipeline/mech/m<id>.py)가 맡는 줄: TEXT 가 그 줄을 지웠거나 스크립트가 그 자원 이름을 다룬다
        nt = JF.norm(JF.own_text(e))
        mech = "지움" if (rew and nt and nt not in rew) else \
            "다룸" if msrc and any((sim.KR_KW.get(x[1], x[1]) in msrc) for x in miss_st) or (msrc and miss_fx and not miss_st) else None
        out.append({"id": ident["id"], "where": [w, xid, coin], "desc": e.get("description"), "trigger": e.get("trigger"),
                    "jst": miss_st, "jfix": miss_fx, "cond": (e.get("condition") or {}).get("raw"),
                    "out_of_model": any(t in txt for t in OUT_OF_MODEL), "mech": mech})
    return out


def final_by_line(out):
    """compile_identity 결과(꼬리표가 붙은 실행)에서 원문 줄마다 최종 이벤트·규칙 (후처리 뒤)."""
    skills, pev = out[0], out[1]
    d = {}
    prules = next(iter(skills.values()))["prules"] if skills else []
    for lst in [C["events"] for C in skills.values()] + [C["rules"] for C in skills.values()] + [pev, prules]:
        for x in lst:
            t = x.get("_jraw")
            if t is not None:
                d.setdefault((tuple(t[0]), t[1]), []).append(x)
    return d


def line_changes(ident, defs):
    """효과 JSON 층을 켰을 때 최종 컴파일 결과가 바뀐 원문 줄: [(자리, 원문, 엔진 것, JSON 층 것)].
    엔진 것은 꼬리표만 붙인 실행(설명문 모드와 같음), JSON 층 것은 LIMBUS_EFFECT_SOURCE=json 실행."""
    with tag_only():
        a = sim.compile_identity(ident, defs)
    with effect_source("json"):
        b = sim.compile_identity(ident, defs)
    A, B = final_by_line(a), final_by_line(b)
    out = []
    for k in sorted(set(A) | set(B), key=str):
        x = strip_tags(sorted(A.get(k, []), key=lambda v: json.dumps(strip_tags(v, JSON_KEYS), sort_keys=True, default=str)), JSON_KEYS)
        y = strip_tags(sorted(B.get(k, []), key=lambda v: json.dumps(strip_tags(v, JSON_KEYS), sort_keys=True, default=str)), JSON_KEYS)
        if json.dumps(x, sort_keys=True) != json.dumps(y, sort_keys=True):
            out.append((k[0], k[1], x, y))
    return out
