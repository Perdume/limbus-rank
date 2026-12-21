"""두 해석기 대조 — E.G.O 기프트 (거울 던전): 우리 장부(giftreg REG/SKIP + giftfx ENCODED) vs Gemini 효과 JSON (v7 수정본).

    python tools/verify/v8_gift_lines.py --json <ego_gifts.json> --out <dir>          # gift_lines.csv, gift_summary.json
    python tools/verify/v8_gift_lines.py --json ... --export-table manual/json_effects/gifts.json --snapshot tests/verify/_v8_gift_lines_snapshot.json
    python tools/verify/v8_gift_lines.py --table manual/json_effects/gifts.json --out <dir>   # 원본 JSON 없이 (시험용 압축표)

--json 기본값: 환경 변수 LIMBUS_GEMINI_GIFTS.

장부 쪽 신호 (코드라 자동으로 읽을 수 있는 것만):
- 상태: REG (giftreg 함수) / ENCODED (giftfx 안에 직접) / SKIP (사유) / 없음.
- 코드 조각: 기프트 id 가 들어간 가장 안쪽 문장 (giftreg.py·giftfx.py·giftsim.py·sim.py·giftval.py, ast). giftreg 는 @reg(...) 가 붙은 함수 전체,
  `if self.L(9xxx) ...:` 는 조건과 본문 (elif/else 는 뺌).
- 그 조각의 문자열 상수 (상태 이름·o["dmg"] 같은 열쇠·죄악·공격 유형), 숫자 상수, `.add(...)`/`raw(...)` 가 누구에게 무엇을 거는지,
  그리고 단계 값: 단계 변수(lv, R.L(g), self.L(9xxx))와 상수만으로 된 가장 큰 식을 lv = 0/1/2 로 계산한 값 (`(1, 2, 2)[lv]`, `2 if lv == 2 else 1`, `1 + lv` …).
JSON 쪽: 효과 줄마다 status_actions / power_modifiers / damage_modifiers 의 (이름, 받는 쪽, 값), 조건, unparsed_numbers, jsonfx.convert 의 '바로 못 씀' 이유.

판정 (줄마다): same / differ / JSON-unusable(이유) / registry-skips(사유) / registry-missing / not-comparable
differ 원인: value differs, receiver differs, keyword differs, stage/upgrade differs, registry missed an item, JSON missed an item, condition differs.
basis: exact = 모든 항목이 정확한 문자열·숫자 상수로 맞음, heuristic = 별칭(o["dmg"] 등)·배율(0.2 = 20%)·분기 추정으로 맞춤.
자동 대조라 differ 는 '후보' 다: 원문을 읽고 확인할 것.
"""
import argparse
import ast
import copy
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
TABLE = os.path.join(ROOT, "manual", "json_effects", "gifts.json")
SNAP = os.path.join(ROOT, "tests", "verify", "_v8_gift_lines_snapshot.json")
STG = ("base", "plus", "plus_plus")
CODE_FILES = ("giftreg.py", "giftfx.py", "giftsim.py", "sim.py", "giftval.py")
EN = {"Combustion": "화상", "Laceration": "출혈", "Vibration": "진동", "Burst": "파열", "Sinking": "침잠", "Breath": "호흡", "Charge": "충전"}
KR_EN = {v: k for k, v in EN.items()}
ATK = ("참격", "관통", "타격")
SINS = ("분노", "색욕", "나태", "탐식", "우울", "오만", "질투")
CAUSES = ("keyword differs", "registry missed an item", "JSON missed an item", "receiver differs", "value differs",
          "stage/upgrade differs", "condition differs")
# 시뮬 밖 (방어·회복·보호막·E.G.O 자원): giftreg 머리 주석 "회복·보호막·방어, E.G.O 스킬·자원 … 은 SKIP" 과 같은 범위
OUT_KW = ("보호", "방어 레벨 증가", "수비 위력 증가", "체력 회복", "충전 역장", "E.G.O 자원", "정신력", "받는 피해량 감소", "비상용 역장 배터리",
          "트라우마 방지장")
OUT_DM = ("받는 피해량",)
# JSON 이름 -> 코드에서 같은 것으로 보는 열쇠 (o["…"], 훅 이름, 속성 이름)
ALIAS = {
    "공격 레벨 증가": ("lvl",), "공격 레벨": ("lvl",), "공격 레벨 감소": ("lvl",), "방어 레벨 감소": ("def_",), "피해량 증가": ("dmg",),
    "취약": ("vuln",), "신속": ("haste", "속도"), "속박": ("속도",), "충전": ("CH",), "합 위력": ("clash",), "코인 위력": ("coin",),
    "기본 위력": ("base",), "최종 위력": ("final",), "스킬 위력": ("final", "coin", "base"), "합 최종 위력": ("clash", "final"),
    "크리티컬 피해량": ("crit",), "크리티컬 피해량 증가": ("crit",), "위력 증가": ("final", "coin", "clash", "base"),
    "공격 위력 증가": ("final", "coin"), "합 위력 증가": ("clash",),
    # 장부가 상태를 이름 대신 내부 열쇠로 굴리는 것 (손으로 맞춤, heuristic)
    "마비": ("para",), "분홍 꽃잎": ("petal",), "탐식극(貪食棘)": ("thorn",), "구더기": ("mag",), "텐션 업": ("tension",),
    "비상용 사탕": ("candy",), "배고픔": ("hunger",), "물리 내성 약화": ("phys",), "페로몬": ("PHEROMONE",), "페로몬 표식": ("PHEROMONE",),
}
# 자신이 얻는 해로운 상태 (받는 피해만 늘림): 시뮬은 주는 피해만 셈
SELF_NEG = ("취약", "연약", "질투 취약", "피해량 감소", "공격 레벨 감소", "방어 레벨 감소")
SAFE = {"min": min, "max": max, "int": int, "abs": abs, "round": round, "float": float}
# 시뮬(보스 하나, 사망·처치·증원·보호막·아군 흐트러짐 없음) 밖 조건: 그 줄은 not-comparable (giftreg SKIP "적 처치·사망·퇴각", "회복·보호막·방어" 와 같은 범위)
OOS = r"사망|처치|증원|보호막|퇴각|대기 해제|아군 중 흐트러진|자신이 흐트러짐|흐트러짐 상태가 되었을 때"
ACT_RE = r"[^.\n\[]{0,20}?(?:부여|얻|증가)(?!하는|시키는|는|한|했|하였|된|되는|시킨|하지)"


# ══ JSON 쪽: 압축표 ══
def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def claims(e):
    """효과 하나의 비교 항목: k st(상태)/pw(위력)/dm(피해량), n 이름, a 행동·방향, s 받는 쪽, v 값, m 최대값, c 위력/횟수."""
    out = []
    for a0 in e.get("status_actions") or []:
        alts = a0.get("choice") or [a0]   # "A 또는 B": choice 의 갈래마다 (o = 갈래)
        for a in alts:
            out.append({"k": "st", "n": (a.get("keyword") or "").strip(), "a": a.get("action"), "s": (a.get("receiver") or {}).get("side"),
                        "v": a.get("value"), "m": a.get("max_value"), "c": a.get("stat"), "o": 1 if a0.get("choice") else None})
    for k, lst in (("pw", e.get("power_modifiers")), ("dm", e.get("damage_modifiers"))):
        for m in lst or []:
            out.append({"k": k, "n": (m.get("stat") or "").strip(), "a": m.get("direction"), "s": (m.get("receiver") or {}).get("side"),
                        "v": m.get("value"), "m": m.get("max_value")})
    return [{a: b for a, b in c.items() if b is not None} for c in out]


def _walk(path, e):
    yield path, e
    for j, se in enumerate(e.get("sub_effects") or []):
        yield from _walk(f"{path}.s{j}", se)


def _brackets(t):
    """원문 줄의 [상태] 이름들과, 그중 뒤에 '부여/얻음/증가' (관형 '…하는' 빼고) 가 오는 것."""
    lk, ak = [], []
    for m in re.finditer(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", t or ""):
        k = _key(m.group(1))
        if k and k not in lk:
            lk.append(k)
        if k and re.match(ACT_RE, t[m.end():]) and k not in ak:
            ak.append(k)
    return lk, ak


def compact(full, texts=False):
    """Gemini ego_gifts.json -> 비교에 쓰는 것만 (현재 거울 던전 기프트). texts: 원문·조건 원문도 (CSV 용, 압축표엔 안 씀)."""
    import jsonfx
    gifts = {}
    n_line = 0
    for x in full["gifts"]:
        if not x.get("in_current_mirror_dungeon"):
            continue
        ef = x.get("effects") or {}
        fx = []
        for st in STG:
            for bi, b in enumerate(ef.get(st) or []):
                for ei, e0 in enumerate(b.get("effects") or []):
                    for path, e in _walk(f"{bi}.{ei}", e0):
                        _, _, why = jsonfx.convert(e)
                        c = e.get("condition") or {}
                        d = jsonfx.own_text(e).strip()
                        lk, ak = _brackets(d)
                        r = {"st": st, "p": path, "cl": claims(e)}
                        if lk:
                            r["lk"] = lk
                        if ak:
                            r["ak"] = ak
                        if why:
                            r["r"] = why
                        if e.get("unparsed_numbers"):
                            r["u"] = 1
                        raw = c.get("raw") or ""
                        cc = {a: c.get(a) for a in ("keyword", "operator", "value") if c.get(a) is not None}
                        if cc.get("keyword"):
                            cc["keyword"] = _key(cc["keyword"])
                            if "[" + cc["keyword"] in re.sub(r"\s+(?=\])", "", raw):
                                cc["b"] = 1   # 조건 키워드가 원문에 [괄호] 로 있음 (상태 이름)
                        w = [x_ for x_ in ATK + SINS if x_ in raw]
                        if w:
                            cc["w"] = w
                        if cc:
                            r["c"] = cc
                        m = re.search(OOS, d)
                        if m:
                            r["oos"] = m.group(0)
                        if texts:
                            r["d"], r["craw"] = d, raw
                        fx.append(r)
                        n_line += 1
        gifts[str(x["id"])] = {"name": x.get("name"), "theme": x.get("keyword"), "tier": x.get("tier"),
                               "stages": sum(1 for s_ in STG if ef.get(s_)), "fx": fx}
    meta = {k: full.get("meta", {}).get(k) for k in ("schema_version", "compiled_date", "text_source", "basis")}
    meta.update({"gifts": len(gifts), "lines": n_line})
    return {"meta": meta, "gifts": gifts}


def strip_texts(tab):
    return {"meta": tab["meta"], "gifts": {g: dict(v, fx=[{k: x for k, x in r.items() if k not in ("d", "craw")} for r in v["fx"]])
                                           for g, v in tab["gifts"].items()}}


def write_table(tab, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"meta": ' + json.dumps(tab["meta"], ensure_ascii=False) + ',\n "gifts": {\n')
        f.write(",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'))}"
                           for k, v in sorted(tab["gifts"].items())))
        f.write("\n }\n}\n")


# ══ 장부 쪽: 코드 조각 읽기 ══
def _gid(v):
    return isinstance(v, int) and not isinstance(v, bool) and 9001 <= v <= 9999


def _pure_ids(stmt):
    """skip(...) 줄, ENCODED = {...} 같은 id 목록: 효과 정보가 없어 뺀다."""
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and getattr(stmt.value.func, "id", None) == "skip":
        return True
    if isinstance(stmt, ast.Assign) and isinstance(stmt.value, (ast.Set, ast.Tuple, ast.List)):
        return all(isinstance(e, ast.Constant) and _gid(e.value) for e in stmt.value.elts)
    return False


GENERIC_ATTR = {"v", "t", "k", "qc", "qb", "on", "lv", "me", "tg", "rnd", "cur", "guard", "notes", "fired", "H", "hp_frac", "res", "mult",
                "raw", "src", "ta", "assoc", "T", "ia", "ident", "tags", "info", "slot", "share", "turn", "left", "spent", "in_skill"}


def _comments(src):
    """줄 번호 -> 주석 (tokenize: 문자열 안의 '#' 은 빼고)."""
    import io
    import tokenize
    out = {}
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT:
            out[tok.start[0]] = tok.string.lstrip("# ")
    return out


def _span(nodes):
    lo = min(getattr(n, "lineno", 10 ** 9) for n in nodes)
    hi = max(getattr(n, "end_lineno", 0) or 0 for n in nodes)
    return lo, hi


def _index():
    """기프트 id -> [조각]: id 가 든 가장 안쪽 문장 + 바깥 if 조건들 (문자열·이름만 쓰는 맥락) + 그 줄들의 주석.
    giftfx 는 그 조각이 정한 self.속성 (self.oracle, self.para_sub …) 을 조건으로 쓰는 다른 if 도 (값 흐름 한 단계)."""
    idx = defaultdict(list)
    for fn in CODE_FILES:
        src = open(os.path.join(ROOT, "pipeline", fn), encoding="utf-8").read()
        tree = ast.parse(src)
        cmt = _comments(src)

        def piece(nodes, ctx):
            lo, hi = _span(nodes)
            return {"fn": fn, "nodes": nodes, "ctx": ctx, "cm": " / ".join(cmt[i] for i in range(lo, hi + 1) if i in cmt)}

        def visit(node, stack, field, hits):
            for f, v in ast.iter_fields(node):
                for ch in (v if isinstance(v, list) else [v]):
                    if not isinstance(ch, ast.AST):
                        continue
                    if isinstance(ch, ast.stmt):
                        visit(ch, stack + [(ch, f)], None, hits)
                    else:
                        if isinstance(ch, ast.Constant) and _gid(ch.value):
                            hits.append((ch.value, stack, field or f))
                        visit(ch, stack, field or f, hits)
        hits = []
        visit(tree, [], None, hits)
        seen = set()
        for g, stack, field in hits:
            if not stack:
                continue
            stmt = stack[-1][0]
            if _pure_ids(stmt) or (g, id(stmt)) in seen:
                continue
            seen.add((g, id(stmt)))
            if isinstance(stmt, (ast.If, ast.While)) and field == "test":
                nodes = [stmt.test] + stmt.body
            else:
                nodes = [stmt]
            ctx = []
            # 바깥 if 조건 (본문 안에 있을 때): 'if k == "Burst" ...' 같은 맥락
            for (a, f), (b, fb) in zip(stack[:-1], stack[1:]):
                if isinstance(a, (ast.If, ast.While)) and fb == "body" and a.test not in ctx:
                    ctx.append(a.test)
            fd = [a for a, _ in stack[:-1] if isinstance(a, ast.FunctionDef)]
            if fd:   # 둘러싼 함수 이름 (on_tburst, coin_dmg …)
                ctx.append(ast.Name(id=fd[-1].name, ctx=ast.Load()))
            # 'k = sum(1 for g in (9740, 9741) ...)' 처럼 이름 하나를 정하는 문장이면 같은 블록에서 그 이름을 쓰는 뒤 문장까지
            if isinstance(stmt, (ast.Assign, ast.AugAssign)) and len(stack) >= 2:
                tg_ = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                nm = {t.id for t in tg_ if isinstance(t, ast.Name)}
                body = getattr(stack[-2][0], stack[-1][1], None)
                if nm and isinstance(body, list) and stmt in body:
                    for nx in body[body.index(stmt) + 1:]:
                        if any(isinstance(x, ast.Name) and x.id in nm and isinstance(x.ctx, ast.Load) for x in ast.walk(nx)):
                            nodes = nodes + [nx]
            idx[g].append(piece(nodes, ctx))
        if fn == "giftfx.py":
            ifs = [n for n in ast.walk(tree) if isinstance(n, ast.If)]
            for g in [g for g in idx if any(p["fn"] == fn for p in idx[g])]:
                attrs = set()
                for p in idx[g]:
                    if p["fn"] != fn:
                        continue
                    for nd in p["nodes"]:
                        for n in ast.walk(nd):
                            if isinstance(n, (ast.Assign, ast.AugAssign)):
                                for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                                        attrs.add(t.attr)
                attrs -= GENERIC_ATTR
                if not attrs:
                    continue
                for n in ifs:
                    used = {x.attr for x in ast.walk(n.test) if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == "self"}
                    has_id = any(isinstance(x, ast.Constant) and _gid(x.value) for x in ast.walk(n.test))
                    if used & attrs and not has_id:
                        idx[g].append(piece([n.test] + n.body, []))
    return idx


def _helpers():
    """giftreg 모듈 함수 중 장부 함수가 아닌 것 (devil_share, barrier …): 부르는 기프트의 문자열·부여 맥락에 더한다."""
    import giftreg as GR
    tree = ast.parse(open(os.path.join(ROOT, "pipeline", "giftreg.py"), encoding="utf-8").read())
    handlers = {f.__name__ for f in GR.REG.values()}
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name not in handlers}


class _Stage(ast.NodeTransformer):
    """단계 변수(lv, R.L(g), self.L(이 id), self.lv.get(이 id)) -> _lv. 단계 변수로 한 번만 정한 지역 이름(k = 2 if lv == 2 else 1)은 그 식으로 바꿔 넣는다."""

    def __init__(self, gid, names, inline=None):
        self.gid, self.names, self.hit, self.cmp = gid, set(names), False, False
        self.inline = inline or {}

    def _is(self, n):
        if isinstance(n, ast.Name) and n.id in self.names:
            return True
        if isinstance(n, ast.Call) and n.args and len(n.args) == 1:
            a = n.args[0]
            same = (isinstance(a, ast.Constant) and a.value == self.gid) or (isinstance(a, ast.Name) and a.id == "g")
            f = n.func
            if same and ((isinstance(f, ast.Attribute) and (f.attr == "L" or (f.attr == "get" and getattr(f.value, "attr", None) == "lv")))
                         or (isinstance(f, ast.Name) and f.id == "L")):
                return True
        return False

    def visit(self, node):
        if isinstance(node, ast.expr) and self._is(node):
            self.hit = True
            return ast.copy_location(ast.Name(id="_lv", ctx=ast.Load()), node)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in self.inline:
            self.hit = True
            return copy.deepcopy(self.inline[node.id])
        node = self.generic_visit(node)
        if isinstance(node, ast.Compare) and any(isinstance(x, ast.Name) and x.id == "_lv" for x in [node.left] + node.comparators):
            self.cmp = True
        return node


def _inline_map(gid, nodes, names):
    """조각 안에서 단계 변수를 쓰는 식으로 한 번만 정한 이름 -> 바꾼 식."""
    cnt, val = Counter(), {}
    for nd in nodes:
        for n in ast.walk(nd):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                cnt[n.targets[0].id] += 1
                val[n.targets[0].id] = n.value
    out = {}
    for nm, v in val.items():
        if cnt[nm] != 1 or nm in names:
            continue
        t = _Stage(gid, names, out)
        v2 = t.visit(copy.deepcopy(v))
        if t.hit and any(_closed(x) and any(isinstance(y, ast.Name) and y.id == "_lv" for y in ast.walk(x)) for x in _variants(v2)):
            out[nm] = v2
    return out


def _variants(e, cap=16):
    """단계 변수 밖의 이름을 조건으로 쓰는 a if 조건 else b 는 두 갈래로 (우울 보유면 (2, 3, 4), 아니면 (1, 2, 3))."""
    for n in ast.walk(e):
        if isinstance(n, ast.IfExp) and not _closed(n.test):
            out = []
            for side in ("body", "orelse"):
                class Pick(ast.NodeTransformer):
                    done = False

                    def visit_IfExp(self, x):
                        if not Pick.done and ast.dump(x) == ast.dump(n):
                            Pick.done = True
                            return self.visit(getattr(x, side))
                        return self.generic_visit(x)
                out += _variants(Pick().visit(copy.deepcopy(e)), cap)
                if len(out) >= cap:
                    break
            return out[:cap]
    return [e]


def _closed(e):
    for n in ast.walk(e):
        if isinstance(n, ast.Name) and n.id != "_lv" and n.id not in SAFE:
            return False
        if isinstance(n, (ast.Attribute, ast.Call)) and not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in SAFE):
            return False
    return True


def _evaluable(e):
    has_lv = has_num = False
    for n in ast.walk(e):
        if isinstance(n, ast.Name):
            if n.id == "_lv":
                has_lv = True
            elif n.id not in SAFE:
                return False
        elif isinstance(n, (ast.Attribute, ast.Lambda, ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp, ast.NamedExpr, ast.Starred)):
            return False
        elif isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id in SAFE):
            return False
        elif isinstance(n, ast.Constant) and _num(n.value):
            has_num = True
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            return False
    return has_lv and has_num


def _flat(v):
    if _num(v):
        return [float(v)]
    if isinstance(v, (tuple, list)) and all(_num(x) for x in v):
        return [float(x) for x in v]
    return None


def _stage_vals(tree):
    """단계 변수와 상수만으로 된 가장 큰 식 -> 단계별 값 열 [(v0, v1, v2)]."""
    out = []

    def ev(n):
        code = compile(ast.Expression(body=n), "<stage>", "eval")
        res = []
        for lv in range(3):
            try:
                res.append(_flat(eval(code, {"__builtins__": SAFE}, {"_lv": lv})))
            except Exception:
                res.append(None)
        width = max((len(r) for r in res if r), default=0)
        for j in range(width):
            seq = tuple(r[j] if r and len(r) > j else None for r in res)
            if any(v is not None for v in seq):
                out.append(seq)

    def rec(n):
        if isinstance(n, ast.expr) and any(isinstance(x, ast.Name) and x.id == "_lv" for x in ast.walk(n)):
            vs = [v for v in _variants(n) if _evaluable(v)]
            if vs:
                for v in vs:
                    ev(v)
                return
        for ch in ast.iter_child_nodes(n):
            rec(ch)
    rec(tree)
    return out


def _recv(func):
    """.add/.raw 호출이 거는 쪽: me (자신) / tg (대상)."""
    if isinstance(func, ast.Name) and func.id == "raw":
        return "tg"
    if not isinstance(func, ast.Attribute):
        return None
    if func.attr == "raw":
        return "tg"
    if func.attr == "add":
        v = func.value
        nm = v.attr if isinstance(v, ast.Attribute) else v.id if isinstance(v, ast.Name) else None
        return {"me": "me", "tg": "tg"}.get(nm)
    return None


def _scan(nd, fn, acc, nums=True):
    """노드 하나에서 문자열·이름·숫자·부여·훅."""
    for n in ast.walk(nd):
        if isinstance(n, ast.Constant):
            if isinstance(n.value, str):
                acc["strs"].add(n.value)
            elif nums and _num(n.value) and not _gid(n.value):
                acc["nums"].add(float(n.value))
        elif isinstance(n, ast.Attribute):
            acc["idents"].add(n.attr)
        elif isinstance(n, ast.Name):
            acc["idents"].add(n.id)
        elif isinstance(n, ast.Call):
            who = _recv(n.func)
            if who and n.args:
                a = n.args[0]
                k = a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else \
                    "Charge" if (isinstance(a, ast.Attribute) and a.attr == "CH") or (isinstance(a, ast.Name) and a.id == "CH") else None
                if k:
                    acc["adds"].append((who, EN.get(k, k)))
            if isinstance(n.func, ast.Name):
                acc["calls"].add(n.func.id)
        elif isinstance(n, ast.Return) and isinstance(n.value, ast.Dict) and fn == "giftreg.py":
            acc["hooks"] |= {k.value for k in n.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}


def _argvals(a):
    """.add 인자 하나 -> 단계별 값 집합 [set, set, set] (단계 변수와 상수만이면), 아니면 None (변수에 달림)."""
    if a is None:
        return [{0.0}, {0.0}, {0.0}]
    vs = _variants(a)
    if not all(_closed(v) for v in vs):
        return None
    out = [set(), set(), set()]
    for v in vs:
        code = compile(ast.Expression(body=v), "<arg>", "eval")
        for lv in range(3):
            try:
                x = eval(code, {"__builtins__": SAFE}, {"_lv": lv})
            except Exception:
                continue
            if _num(x):
                out[lv].add(float(x))
    return out


def _calls(nd, acc):
    """상태를 거는 호출 (.add/raw) 의 위력·횟수 인자 값: 키워드 -> [{"pot": 단계별 값|None, "cnt": …}]."""
    for n in ast.walk(nd):
        if isinstance(n, ast.Call) and _recv(n.func) and n.args:
            a = n.args[0]
            k = a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else \
                "Charge" if (isinstance(a, ast.Attribute) and a.attr == "CH") or (isinstance(a, ast.Name) and a.id == "CH") else None
            if not k:
                continue
            kw = {x.arg: x.value for x in n.keywords}
            pot = n.args[1] if len(n.args) > 1 else kw.get("pot")
            cnt = n.args[2] if len(n.args) > 2 else kw.get("cnt")
            acc["addv"][EN.get(k, k)].append({"pot": _argvals(pot), "cnt": _argvals(cnt)})


def analyze(gid, pieces, helpers=None):
    """코드 조각들 -> 문자열·이름·숫자·단계 값·상태 부여."""
    acc = {"strs": set(), "idents": set(), "nums": set(), "adds": [], "hooks": set(), "calls": set(), "addv": defaultdict(list)}
    seqs = []
    uses_stage = stage_cmp = False
    src_lines = 0
    cms = []
    for pc in pieces:
        fn, nodes, ctx = pc["fn"], pc["nodes"], pc["ctx"]
        if pc["cm"]:
            cms.append(pc["cm"])
        names = {"lv"} if fn == "giftreg.py" else set()
        for nd in nodes:
            for n in ast.walk(nd):
                if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    v = n.value
                    if isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) and v.func.attr == "L" and v.args \
                            and isinstance(v.args[0], ast.Constant) and v.args[0].value == gid:
                        names.add(n.targets[0].id)
        inline = _inline_map(gid, nodes, names)
        for nd in nodes:
            src_lines += (getattr(nd, "end_lineno", 0) or 0) - (getattr(nd, "lineno", 0) or 0) + 1
            t = _Stage(gid, names, inline)
            nd2 = t.visit(copy.deepcopy(nd))
            uses_stage |= t.hit
            stage_cmp |= t.cmp
            seqs += _stage_vals(nd2)
            _calls(nd2, acc)
            _scan(nd, fn, acc)
        for c in ctx:
            _scan(c, fn, acc, nums=False)
    # 부르는 giftreg 도우미 (한 단계): 문자열·부여만
    for h in sorted(acc["calls"] & set(helpers or {})):
        _scan(helpers[h], "helper", acc, nums=False)
    nums = acc["nums"]
    for sq in seqs:
        nums |= {v for v in sq if v is not None}
    return {"strs": acc["strs"], "idents": acc["idents"], "nums": nums, "seqs": sorted(set(seqs), key=str), "adds": acc["adds"],
            "hooks": acc["hooks"], "uses_stage": uses_stage, "stage_cmp": stage_cmp, "lines": src_lines,
            "files": sorted({pc["fn"] for pc in pieces}), "comments": " / ".join(cms), "addv": dict(acc["addv"])}


def registry(ids):
    """기프트 id -> 장부 정보 (지금 저장소 코드)."""
    import giftfx as F
    import giftreg as GR
    idx = _index()
    helpers = _helpers()
    shared = defaultdict(list)
    for g, f in GR.REG.items():
        shared[f.__name__].append(g)
    out = {}
    for g in ids:
        if g in F.ENCODED:
            st, fn = "ENCODED", "giftfx"
        elif g in GR.REG:
            st, fn = "REG", GR.REG[g].__name__
        elif g in GR.SKIP:
            out[g] = {"status": "SKIP", "reason": GR.SKIP[g]}
            continue
        else:
            out[g] = {"status": "ABSENT"}
            continue
        a = analyze(g, idx.get(g, []), helpers)
        a.update({"status": st, "fn": fn, "shared": sorted(x for x in shared.get(fn, []) if x != g) if st == "REG" else []})
        out[g] = a
    return out


# ══ 대조 ══
def _key(k):
    """'[출혈]' -> '출혈', '[정신 각성[취기]]' -> '정신 각성[취기]' (바깥 괄호만), '공격 레벨 감소 ' -> 띄어쓰기 정리."""
    k = re.sub(r"\s+", " ", (k or "").strip())
    if k.startswith("[") and k.endswith("]") and k.count("[") == k.count("]"):
        k = k[1:-1].strip()
    return k


EXCL = ("시뮬 밖", "뺌", "빠짐", "안 셈", "넣지 않", "무시", "안 넣", "제외")


def kw_hit(name, R, act=None):
    """JSON 이름이 장부에 있나 -> (있음, 정확, 어디서: code/alias/comment/comment-out/none).
    comment: 코드엔 이름이 없고 그 조각의 주석에만 (장부는 [참선]·[매화첨] 같은 고유 상태를 이름 대신 정의대로 굴리고 주석에 이름을 적는다).
    comment-out: 주석이 그 이름을 '시뮬 밖·뺌' 이라고 함."""
    k = _key(name)
    if not k:
        return True, True, "code"
    ks = {k, KR_EN.get(k, k)}
    strs = R["strs"]
    if ks & strs or any(k == w for _, w in R["adds"]):
        return True, True, "code"
    if any(x in s for x in ks for s in strs):
        return True, False, "code"
    al = set(ALIAS.get(k, ()))
    if k.endswith("피해량 증가") or k.endswith("피해량"):
        al |= {"dmg", "coin", "static", "crit", "post"}
    if k.endswith("위력 증가") or k.endswith("위력 감소"):
        al |= {"final", "coin", "clash", "base"}
    if k.endswith("레벨 증가") or k.endswith("레벨 감소"):
        al |= {"lvl", "def_"}
    if k.endswith("내성 약화"):
        al |= {"static", "phys"}
    if act == "폭발":
        al |= {"tburst", "폭발"}
    if any(any(a in s for s in strs) or any(a in i for i in R["idents"]) for a in al):
        return True, False, "alias"
    segs = [x for x in re.split(r" / |[.;]\s", R.get("comments") or "") if k in x]
    if segs:
        if any(any(e in x for e in EXCL) for x in segs):
            return False, False, "comment-out"
        return True, False, "comment"
    return False, False, "none"


def val_hit(v, nums):
    """값 v 가 코드 숫자에 있나 -> (있음, 정확). 0.2 = 20%, 1.2 = +20%, 0.8 = -20% 도 (heuristic)."""
    if not _num(v):
        return True, True
    v = abs(float(v))
    if any(abs(c - v) < 1e-6 for c in nums):
        return True, True
    for c in nums:
        c = abs(c)
        if abs(c * 100 - v) < 1e-4 or (c > 1 and abs((c - 1) * 100 - v) < 1e-4) or (0 < c < 1 and abs((1 - c) * 100 - v) < 1e-4):
            return True, False
    return False, False


def seq_hit(vals, seqs):
    for s in seqs:
        ok = True
        for i, v in enumerate(vals):
            if v is None:
                continue
            if i >= len(s) or s[i] is None or not val_hit(v, {s[i]})[0]:
                ok = False
                break
        if ok:
            return True
    return False


def _prop(vals, seqs):
    """장부 단계 값이 JSON 단계 값에 일정 비율을 곱한 것 (거미줄 0.3 x 10/15/20%) -> 그 열."""
    for sq in seqs:
        pr = [(v, x) for v, x in zip(vals, sq) if v is not None and x is not None and v]
        if len(pr) >= 2:
            ratios = {round(x / v, 6) for v, x in pr}
            if len(ratios) == 1 and 0 < next(iter(ratios)) and next(iter(ratios)) not in (1.0, 0.01, 100.0):
                return tuple(x for _, x in pr)
    return None


def out_of_model(c):
    """시뮬 밖 항목 (방어·회복·보호, 자신이 얻는 해로운 상태, 적의 공격 레벨 감소 = 받는 피해만 줄임)."""
    n = _key(c.get("n"))
    if c["k"] == "st" and c.get("a") == "얻음" and c.get("s") in ("self", "ally", "all_allies") and n in SELF_NEG:
        return True
    if c["k"] == "st" and n == "공격 레벨 감소" and c.get("s") in ("enemy", "all_enemies"):
        return True
    if c["k"] == "dm" and any(n.startswith(x) for x in OUT_DM):
        return True
    if c["k"] == "pw" and n in ("방어 레벨",):
        return True
    return any(n.startswith(x) for x in OUT_KW) or n in ("방어 레벨 증가",)


def _jsum(r):
    parts = []
    for c in r["cl"]:
        v = c.get("v")
        parts.append(f"{c['k']}:{c.get('n')}{'(' + c['c'] + ')' if c.get('c') and c['c'] != '위력' else ''}"
                     f" {c.get('a') or ''} {v if v is not None else '?'}{'/max ' + str(c['m']) if c.get('m') is not None else ''} -> {c.get('s')}")
    s = "; ".join(parts) or "(구조화 항목 없음)"
    if r.get("craw"):
        s += f" | 조건: {r['craw']}"
    if r.get("r"):
        s += f" | 엔진: {r['r']}"
    if r.get("u"):
        s += " | unparsed_numbers"
    return s


def _rsum(R):
    if R["status"] == "SKIP":
        return f"SKIP: {R['reason']}"
    if R["status"] == "ABSENT":
        return "없음"
    adds = sorted({f"{w}->{who}" for who, w in R["adds"]})
    seqs = [tuple(int(v) if v is not None and v == int(v) else v for v in s) for s in R["seqs"]][:6]
    sh = f" (공유 {','.join(map(str, R['shared']))})" if R["shared"] else ""
    hk = f" 훅 {','.join(sorted(R['hooks']))}" if R["hooks"] else ""
    return (f"{R['status']} {R['fn']}{sh}{hk} | 거는 것 {', '.join(adds) or '-'} | 단계 값 {seqs or '-'}"
            f" | {'/'.join(R['files'])} {R['lines']}줄")


def judge(G, r, R, group, extra_code):
    """비교할 수 있는 줄 하나 -> (원인들, 메모들, 정확)."""
    cl = [c for c in r["cl"] if not out_of_model(c)]
    causes, notes, exact = [], [], True
    for c in cl:
        n = _key(c.get("n"))
        hit, ex, how = kw_hit(n, R, c.get("a"))
        exact &= ex
        if how == "comment":
            notes.append(f"[{n}] 코드엔 이름 없고 장부 주석에 있음 (정의대로 굴린 것으로 봄, heuristic)")
        if not hit:
            swap = sorted(w for w in extra_code if w in r.get("lk", []) and w != n)
            if swap and c["k"] == "st":
                causes.append("keyword differs")
                notes.append(f"[{n}] 장부에 없음, 장부는 같은 줄의 {swap} 를 검 (heuristic)")
            else:
                causes.append("registry missed an item")
                notes.append(f"{c['k']}:[{n}] 장부에 없음" + (" (장부 주석: 시뮬 밖·뺌)" if how == "comment-out" else ""))
            continue
        if c["k"] == "st" and c.get("a") in ("부여", "얻음", "증가"):
            whos = {who for who, w in R["adds"] if w == n}
            side = c.get("s")
            if whos == {"me"} and side in ("enemy", "all_enemies"):
                causes.append("receiver differs")
                notes.append(f"[{n}] JSON 적에게, 장부는 자신(me.add)")
            elif whos == {"tg"} and side in ("self", "ally", "all_allies"):
                causes.append("receiver differs")
                notes.append(f"[{n}] JSON {side}, 장부는 대상(tg/raw)")
        if how == "comment":
            continue   # 이름이 주석에만 있으면 숫자는 정의 쪽이라 대지 않는다
        vals = group[c["_g"]]
        si = STG.index(r["st"])
        v = vals[si]
        calls = R.get("addv", {}).get(n) if c["k"] == "st" and c.get("a") in ("부여", "얻음", "증가") else None
        fld = "cnt" if c.get("c") == "횟수" else "pot"
        if calls and _num(v) and all(x[fld] is not None for x in calls):
            got = set().union(*(x[fld][si] for x in calls)) - {0.0}
            if got and float(v) not in got:
                causes.append("value differs")
                notes.append(f"[{n}]{'(횟수)' if fld == 'cnt' else ''} JSON {v}, 장부 .add 값 {sorted(int(x) if x == int(x) else x for x in got)}"
                             f"{' (단계 ' + r['st'] + ')' if G['stages'] > 1 else ''}")
            continue   # .add 인자로 정확히 댐 (단계 포함)
        vh, vex = val_hit(v, R["nums"])
        if not vh and c.get("m") is not None:
            vh, vex = val_hit(c["m"], R["nums"])
        exact &= vex
        if not vh:
            causes.append("value differs")
            notes.append(f"{c['k']}:[{n}] 값 {v}{' (최대 ' + str(c['m']) + ')' if c.get('m') is not None else ''} 이 장부 숫자에 없음")
            continue
        have = [x for x in vals[:G["stages"]] if x is not None]
        if len(set(have)) > 1 and r["st"] != "base":
            if seq_hit(vals[:G["stages"]], R["seqs"]):
                pass
            elif not R["uses_stage"]:
                causes.append("stage/upgrade differs")
                notes.append(f"[{n}] 단계별 {vals[:G['stages']]} 인데 장부는 단계를 안 봄")
            elif all(val_hit(x, R["nums"])[0] for x in have) and R["stage_cmp"]:
                exact = False
                notes.append(f"[{n}] 단계 값 {vals[:G['stages']]} 은 분기(lv ==)로 맞춘 것으로 봄 (heuristic)")
            elif _prop(vals[:G["stages"]], R["seqs"]):
                causes.append("value differs")
                notes.append(f"[{n}] 단계별 {vals[:G['stages']]}, 장부는 같은 비율로 줄인 {_prop(vals[:G['stages']], R['seqs'])} (기댓값 근사로 보임)")
            else:
                causes.append("stage/upgrade differs")
                notes.append(f"[{n}] 단계별 {vals[:G['stages']]}, 장부 단계 값 {[tuple(x) for x in R['seqs'][:4]]}")
    cnd = r.get("c") or {}
    miss = [w for w in cnd.get("w", []) if not any(w in s_ for s_ in R["strs"])]
    ck = cnd.get("keyword")
    if ck and cnd.get("b"):
        if not kw_hit(ck, R)[0]:
            miss.append(f"[{ck}]")
        elif _num(cnd.get("value")) and cnd["value"] not in (0, 1) and not val_hit(cnd["value"], R["nums"])[0] \
                and kw_hit(ck, R)[2] != "comment":
            miss.append(f"[{ck}] {cnd.get('operator', '')} {cnd['value']}")
    if miss:
        causes.append("condition differs")
        notes.append(f"조건 {miss} 장부에 없음 (heuristic)")
    for w in sorted(extra_code):
        if w in r.get("ak", []):
            causes.append("JSON missed an item")
            notes.append(f"[{w}] 원문·장부에 있고 JSON 항목엔 없음")
    return [x for x in CAUSES if x in causes], notes, exact


def compare(tab, reg=None):
    """압축표 + 장부 -> 줄 목록."""
    gifts = tab["gifts"]
    ids = sorted(int(g) for g in gifts)
    reg = reg if reg is not None else registry(ids)
    rows = []
    for g in ids:
        G, R = gifts[str(g)], reg[g]
        fx = [dict(r, cl=[dict(c) for c in r["cl"]]) for r in G["fx"]]
        # 단계 맞춤: (자리, 종류, 이름, 위력/횟수, 같은 이름 순번) -> 단계별 값
        group = defaultdict(lambda: [None, None, None])
        for r in fx:
            si = STG.index(r["st"])
            seen = Counter()
            for c in r["cl"]:
                kk = (r["p"], c["k"], c.get("n"), c.get("c"), seen[(c["k"], c.get("n"), c.get("c"))])
                seen[(c["k"], c.get("n"), c.get("c"))] += 1
                group[kk][si] = c.get("m") if c.get("m") is not None and c.get("v") is None else c.get("v")
                c["_g"] = kk
        json_kws = {_key(c.get("n")) for r in fx for c in r["cl"]}
        code_kws = {w for _, w in R.get("adds", [])}
        extra_code = {w for w in code_kws if w not in json_kws and not any(w in j or j in w for j in json_kws if j)}
        for r in fx:
            row = {"gift_id": g, "name": G["name"], "theme": G["theme"], "tier": G["tier"], "stage": r["st"], "line": r["p"],
                   "key": f"{g}:{r['st']}:{r['p']}", "raw_text": r.get("d", ""), "registry": _rsum(R), "json": _jsum(r),
                   "verdict": "", "cause": "", "causes": "", "basis": "", "note": ""}
            rows.append(row)
            if R["status"] == "SKIP":
                row["verdict"] = f"registry-skips({R['reason']})"
                continue
            if R["status"] == "ABSENT":
                row["verdict"] = "registry-missing"
                continue
            cl = [c for c in r["cl"] if not out_of_model(c)]
            if r.get("u"):
                row["verdict"] = "JSON-unusable(unparsed_numbers)"
                if cl and not r.get("oos"):
                    uc, nt, _ = judge(G, r, R, group, extra_code)
                    row["note"] = "참고 (unparsed 무시하고 대면): " + (("differ: " + "; ".join(uc) + " / " + " / ".join(nt)) if uc else "same")
                continue
            if r.get("oos"):
                row["verdict"], row["note"] = "not-comparable", f"시뮬 밖 조건: {r['oos']}"
                continue
            if not cl:
                if r["cl"]:
                    row["verdict"], row["note"] = "not-comparable", "시뮬 밖 항목만 (방어·회복·보호·자신의 해로운 상태 등)"
                elif r.get("r") and r["r"] != "효과 없음":
                    row["verdict"] = f"JSON-unusable({r['r']})"
                else:
                    row["verdict"], row["note"] = "not-comparable", "JSON 에 구조화 항목 없음"
                continue
            uc, notes, exact = judge(G, r, R, group, extra_code)
            row["verdict"] = "differ" if uc else "same"
            row["cause"] = uc[0] if uc else ""
            row["causes"] = "; ".join(uc)
            row["basis"] = "exact" if exact and not uc else "heuristic"
            row["note"] = " / ".join(notes)
    return rows


def _vclass(v):
    return v.split("(")[0]


def summary(rows, meta):
    byv = Counter(_vclass(r["verdict"]) for r in rows)
    byv_full = Counter(r["verdict"] for r in rows)
    byc = Counter(r["cause"] for r in rows if r["cause"])
    byc_all = Counter(c for r in rows for c in r["causes"].split("; ") if c)
    theme = defaultdict(Counter)
    for r in rows:
        theme[r["theme"] or "-"][_vclass(r["verdict"])] += 1
    per = defaultdict(lambda: {"differ": 0, "lines": 0, "causes": Counter()})
    for r in rows:
        p = per[r["gift_id"]]
        p.update(name=r["name"], theme=r["theme"])
        p["lines"] += 1
        if r["verdict"] == "differ":
            p["differ"] += 1
            for c in r["causes"].split("; "):
                p["causes"][c] += 1
    worst = sorted(per.items(), key=lambda kv: (-kv[1]["differ"], kv[0]))[:30]
    return {"meta": meta, "gifts": len(per), "lines": len(rows), "by_verdict": dict(byv.most_common()),
            "by_verdict_detail": dict(byv_full.most_common()), "by_cause": dict(byc.most_common()), "by_cause_all": dict(byc_all.most_common()),
            "basis_same": dict(Counter(r["basis"] for r in rows if r["verdict"] == "same")),
            "unparsed_would_differ": dict(Counter(r["note"].split("differ: ")[1].split(" / ")[0] for r in rows
                                                  if r["verdict"].startswith("JSON-unusable(unparsed") and "differ: " in r["note"])),
            "by_theme": {k: dict(v) for k, v in sorted(theme.items())},
            "worst_gifts": [{"id": g, "name": p["name"], "theme": p["theme"], "differ_lines": p["differ"], "lines": p["lines"],
                             "causes": dict(p["causes"])} for g, p in worst if p["differ"]]}


def snapshot(rows):
    return {"totals": {"lines": len(rows), "by_verdict": dict(sorted(Counter(r["verdict"] for r in rows).items())),
                       "by_cause": dict(sorted(Counter(r["cause"] for r in rows if r["cause"]).items()))},
            "lines": {r["key"]: f"{r['verdict']} | {r['causes'] or _would(r)}" for r in rows
                      if r["verdict"] in ("differ", "registry-missing") or _would(r)}}


def _would(r):
    """unparsed 줄을 대 보면 어긋나는 원인 ('참고' 메모) -> 'would: …', 아니면 ''."""
    if r["verdict"].startswith("JSON-unusable(unparsed") and "differ: " in r["note"]:
        return "would: " + r["note"].split("differ: ")[1].split(" / ")[0]
    return ""


COLS = ("gift_id", "name", "theme", "tier", "stage", "line", "raw_text", "registry", "json", "verdict", "cause", "causes", "basis", "note")


def write_out(rows, summ, out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "gift_lines.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    json.dump(summ, open(os.path.join(out, "gift_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", default=os.environ.get("LIMBUS_GEMINI_GIFTS"), help="Gemini ego_gifts.json (기본: $LIMBUS_GEMINI_GIFTS)")
    ap.add_argument("--table", help="압축표 (manual/json_effects/gifts.json) 로 대조 (--json 대신)")
    ap.add_argument("--out", help="gift_lines.csv, gift_summary.json 쓸 폴더")
    ap.add_argument("--export-table", help="압축표 쓰기 (시험용)")
    ap.add_argument("--snapshot", help="스냅숏 쓰기 (tests/verify/_v8_gift_lines_snapshot.json)")
    a = ap.parse_args(argv)
    if a.table:
        tab = json.load(open(a.table, encoding="utf-8"))
    else:
        if not a.json:
            sys.exit("[effcmp_gift] Gemini ego_gifts.json 경로가 없음: --json <path> 또는 환경 변수 LIMBUS_GEMINI_GIFTS "
                     "(예: /mnt/project-files/limbus-audit/gemini-text/fix7/out/ego_gifts.json), 아니면 --table manual/json_effects/gifts.json")
        if not os.path.exists(a.json):
            sys.exit(f"[effcmp_gift] 파일 없음: {a.json}")
        tab = compact(json.load(open(a.json, encoding="utf-8")), texts=True)
        tab["meta"]["source"] = os.path.basename(a.json)
        # 압축표를 한 번 JSON 으로 왕복시켜 시험(압축표에서 다시 만듦)과 같은 입력이 되게
        tab = json.loads(json.dumps(tab, ensure_ascii=False))
    if a.export_table:
        write_table(strip_texts(tab), a.export_table)
        print(f"[effcmp_gift] 압축표 -> {a.export_table} ({os.path.getsize(a.export_table) // 1024} KB)")
    rows = compare(tab)
    summ = summary(rows, tab["meta"])
    if a.out:
        write_out(rows, summ, a.out)
        print(f"[effcmp_gift] {len(rows)}줄 -> {a.out}")
    if a.snapshot:
        os.makedirs(os.path.dirname(os.path.abspath(a.snapshot)), exist_ok=True)
        json.dump(snapshot(rows), open(a.snapshot, "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=True)
        print(f"[effcmp_gift] 스냅숏 -> {a.snapshot}")
    print("판정", summ["by_verdict"])
    print("원인", summ["by_cause"])
    return rows, summ


if __name__ == "__main__":
    main()
