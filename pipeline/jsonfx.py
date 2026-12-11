"""효과 JSON 층 (시험, 2026-12-11 사용자 결정 "직접 고치고 엔진 이관 시험").

Gemini 가 만든 인격 효과 JSON (v7 을 규칙으로 고친 판, Drive limbus/json_v7_수정) 에서 엔진이 바로 쓸 수 있는 효과만 뽑아
manual/json_effects/identities.json 에 두고, 켜면 시뮬(sim.compile_identity)이 그 줄의 효과 내용을 설명문 정규식 대신 JSON 에서 읽는다.

    python pipeline/jsonfx.py build <Gemini identities.json>   # 표 다시 만들기
    LIMBUS_EFFECT_SOURCE=json python pipeline/sim.py           # 켜고 시뮬 (또는 config.json assumptions.effect_source = "json")

범위 (시험):
- 인격 스킬 줄·코인 줄·전투 패시브 줄. 서포트 패시브, E.G.O, 기프트는 아직 아니다.
- 바꾸는 것: 그 줄의 상태 부여·획득(누구에게, 무엇을, 얼마나, 위력/횟수)과 고정 위력·피해량 규칙, 그리고 JSON 이 구조로 적은 조건.
- 그대로 두는 것: 시점(흐름 단계, 앞면·크리티컬·합 승리 같은 발동 조건, 턴당 제한, 다음 턴)은 엔진이 원문에서 읽은 것.
- 한 줄의 JSON 효과가 하나라도 '바로 쓸 수 없음'(아래 BAD 칸, 계산식·비례, 아군 대상, 못 읽은 조건)이면 그 줄은 지금 엔진 그대로.
- 엔진이 그 줄에서 아무것도 만들지 않았으면 (모형 밖으로 뺀 줄) JSON 으로 새로 만들지 않는다. 엔진이 계산식·소모·전환 같은
  특수 처리를 한 줄도 그대로 둔다. 기본 키워드 부여가 게임 데이터(buffs)에 있으면 엔진처럼 JSON 부여도 뺀다.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "manual", "json_effects", "identities.json")

# 바로 쓸 수 없는 칸 (값이 있으면): 확률·지속·반복·앞 효과 바꾸기·직접 피해·자원·특수 처리·하위 효과
BAD = ("unparsed_numbers", "chance", "chance_formula", "duration_turns", "repeat", "replaces", "direct_damage", "resource_changes",
       "special_mechanics", "rule_flags", "restrictions", "treat_as")
PM = {"코인 위력": "coin", "최종 위력": "final", "스킬 위력": "final", "합 위력": "clash", "기본 위력": "base"}
OPS = {">=": "ge", ">": "gt", "<": "lt", "<=": "le", "==": "eq", "=": "eq"}
TAG = re.compile(r"^(?:\s*[-·]?\s*\[(?:[^\[\]]*(?:시|전|후)|합 패배|합 승리|[^\[\]]*적중[^\[\]]*)\]\s*)+")


def norm(t):
    """줄 맞추기 열쇠: 머리 '-', 시점 꼬리표('[적중시]' 등), 괄호·띄어쓰기·끝 문장부호를 뺀다."""
    t = re.sub(r"^\s*[-·]\s*", "", t or "")
    t = TAG.sub("", t)
    return re.sub(r"[\[\]\s]|[.,·:]+$", "", t)


def trig(t):
    """시점 꼬리표 맞추기 열쇠: '[크리티컬 적중 시]' 와 trigger '크리티컬 적중시' 를 같게."""
    return re.sub(r"[\[\]\s]", "", t or "")


def tag_of(raw):
    """원문 줄 머리의 시점 꼬리표 ('[적중시]' -> '적중시'), 없으면 ''."""
    m = TAG.match(re.sub(r"^\s*[-·]\s*", "", raw or ""))
    return trig(m.group(0)) if m else ""


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def convert(e):
    """Gemini 효과 하나 -> (items, cond, 이유). 쓸 수 없으면 items 는 None, 이유에 까닭."""
    for k in BAD:
        if e.get(k):
            return None, None, k
    items = []
    for a in e.get("status_actions") or []:
        act, kw, r = a.get("action"), (a.get("keyword") or "").strip(), a.get("receiver") or {}
        if act not in ("부여", "얻음", "증가"):
            return None, None, f"action:{act}"
        if not kw or not _num(a.get("value")) or a.get("value") <= 0 or float(a["value"]) != int(a["value"]):
            return None, None, "value"
        if a.get("unit") not in (None, "flat") or a.get("formula") or a.get("per") or a.get("sources"):
            return None, None, "scaling"
        side = r.get("side")
        if side not in ("enemy", "self") or (r.get("count") or 1) > 1 or r.get("pick"):
            return None, None, f"receiver:{side}"
        if a.get("stat") not in (None, "위력", "횟수"):
            return None, None, f"stat:{a.get('stat')}"
        items.append({"k": "st", "op": "give" if side == "enemy" else "gain", "who": "tg" if side == "enemy" else "me",
                      "kw": kw, "n": int(a["value"]), "cnt": a.get("stat") == "횟수"})
    for kind, m in [("power", m) for m in e.get("power_modifiers") or []] + [("damage", m) for m in e.get("damage_modifiers") or []]:
        k = PM.get(m.get("stat")) if kind == "power" else "dmg" if (m.get("stat") or "") in ("피해량", "가하는 피해량") else None
        if not k or m.get("mode") not in ("fixed", "scaling") or not _num(m.get("value")) or m.get("formula") \
                or (kind == "damage" and m.get("unit") not in (None, "percent")):
            return None, None, kind
        if (m.get("receiver") or {}).get("side", "self") not in ("self", None):
            return None, None, kind + "_receiver"
        sc = 1 / 100 if k == "dmg" else 1.0
        sg = -1 if m.get("direction") == "decrease" else 1
        it = {"k": "mod", "mod": k, "v": float(m["value"]) * sc * sg}
        if m["mode"] == "scaling":   # "대상의 [출혈] 3 당 합 위력 +1 (최대 2)": 엔진 규칙처럼 mod 는 최대치, 단계·당 수는 따로
            src = []
            pc = m.get("per_clause") or ""
            for x in m.get("sources") or []:
                who = {"self": "me", "target": "tg"}.get(x.get("who"))
                kp_ = pc.find((x.get("keyword") or "").strip()) if (x.get("keyword") or "").strip() else -1
                if who == "me" and kp_ >= 0 and re.search(r"소모(한|할)[^가-힣]*(?:\[[^\]]*\][,\s]*)*$", pc[:kp_].rstrip("[ ")):
                    # "소모한 [적안], [참회]당" = 이번 스킬에서 소모한 양, "이 코인 효과로 소모할 [가속탄] 1당" = 소모할 양 (엔진 조건 해석과 같은 표기)
                    who = "used" if re.search(r"소모한", pc[:kp_]) else "will"
                if who and (x.get("keyword") or "").strip():
                    src.append({"who": who, "kw": x["keyword"].strip(), "cnt": x.get("stat") == "횟수"})
                elif who == "tg" and x.get("metric") == "부정적인 효과":
                    src.append({"who": "tg", "kw": "@부정 효과", "cnt": False})
                else:
                    return None, None, kind + "_scaling_source"
            if not src or not _num(m.get("per")) or m.get("combine") not in (None, "sum") or (m.get("max_value") is not None and not _num(m.get("max_value"))):
                return None, None, kind + "_scaling"
            it.update({"step": float(m["value"]) * (1 if k != "dmg" else 1.0) * sg, "per": {"n": float(m["per"]), "src": src},
                       "capped": m.get("max_value") is not None})
            if m.get("max_value") is not None:
                it["v"] = float(m["max_value"]) * sc * sg
        items.append(it)
    if sum(1 for it in items if it.get("per")) > 1 or (any(it.get("per") for it in items) and sum(1 for it in items if it["k"] == "mod") > 1):
        return None, None, "scaling_mixed"   # 한 줄에 비례가 여럿이거나 고정과 섞임: 엔진의 '각각 최대' 처리 몫
    if not items:
        return None, None, "효과 없음"
    c = e.get("condition")
    cond = None
    if c:
        if c.get("subject") in ("self", "target") and (c.get("keyword") or "").strip() and OPS.get(c.get("operator")) and _num(c.get("value")) \
                and c.get("unit") in (None, "flat", "count") and not c.get("any") and not c.get("all"):
            cond = {"who": "me" if c["subject"] == "self" else "tg", "kw": c["keyword"].strip(), "cnt": c.get("stat") == "횟수",
                    "op": OPS[c["operator"]], "n": float(c["value"])}
        else:
            cond = {"raw": c.get("raw") or "?"}   # 구조로 못 적은 조건: 엔진이 원문에서 읽은 조건이 있을 때만 쓴다
    return items, cond, None


def own_text(e):
    """하위 효과(sub_effects, 원문의 '- …' 줄)의 문장을 뺀 머리 줄 문장."""
    d = e.get("description") or ""
    for se in e.get("sub_effects") or []:
        d = d.replace(se.get("description") or "", "")
    return d


def _walk(where, e):
    yield where, e
    for se in e.get("sub_effects") or []:   # 하위 줄도 같은 자리의 한 줄 (조건의 머리 줄은 엔진이 잇는다)
        yield from _walk(where, se)


def _effects(i):
    """(자리, 효과): 자리 = ('s', 스킬 id, 코인 0부터 또는 None) / ('p', 패시브 id, None)."""
    for s in i.get("skills") or []:
        for e in s.get("skill_effects") or []:
            yield from _walk(("s", s["id"], None), e)
        for c in s.get("coins") or []:
            for e in c.get("effects") or []:
                yield from _walk(("s", s["id"], int(c["index"]) - 1), e)
    for p in i.get("combat_passives") or []:
        for e in p.get("effects") or []:
            yield from _walk(("p", p["id"], None), e)


def build(src, out=PATH):
    G = json.load(open(src, encoding="utf-8"))
    meta = G.get("meta") or {}
    res = {}
    n_ok = n_bad = 0
    for i in G["identities"]:
        recs = []
        for (w, xid, coin), e in _effects(i):
            items, cond, why = convert(e)
            r = {"w": w, "id": xid, "coin": coin, "t": norm(own_text(e)), "tr": trig(e.get("trigger"))}
            if items is None:
                r["bad"] = why
                n_bad += 1
            else:
                r["d"] = e.get("description")
                r["items"] = items
                if cond:
                    r["cond"] = cond
                n_ok += 1
            recs.append(r)
        res[str(i["id"])] = recs
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write('{"meta": ' + json.dumps({"source": os.path.basename(src), "schema_version": meta.get("schema_version"),
                                          "ok": n_ok, "bad": n_bad}, ensure_ascii=False) + ',\n "identities": {\n')
        f.write(",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in sorted(res.items())))
        f.write("\n }\n}\n")
    print(f"[jsonfx] 인격 {len(res)}명, 바로 쓸 효과 {n_ok}, 못 쓸 효과 {n_bad} -> {os.path.relpath(out, ROOT)}")


_T = {}
STATS = {}   # 켠 실행의 줄 집계 (이유 -> 수), 보고용
LOG = []     # 바뀐 줄 (인격, 자리, 원문, 전, 후)
MISS = []    # JSON 에서 같은 줄을 못 찾은 원문 줄 (자리, 원문, 그 자리의 JSON 열쇠들)


def enabled():
    v = os.environ.get("LIMBUS_EFFECT_SOURCE")
    if v:
        return v == "json"
    try:
        return json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["assumptions"].get("effect_source", "text") == "json"
    except (OSError, KeyError, ValueError):
        return False


def table():
    if not _T:
        _T.update(json.load(open(PATH, encoding="utf-8"))["identities"]) if os.path.exists(PATH) else None
    return _T


def for_identity(iid):
    """{('s', 스킬 id, 코인) 또는 ('p', 패시브 id, None): {열쇠: [기록]}}."""
    out = {}
    for r in table().get(str(iid)) or []:
        out.setdefault((r["w"], r["id"], r["coin"]), {}).setdefault(r["t"], []).append(r)
    return out


def stat(why):
    STATS[why] = STATS.get(why, 0) + 1


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "build":
        build(sys.argv[2], *(sys.argv[3:4]))
    else:
        sys.exit(__doc__)
