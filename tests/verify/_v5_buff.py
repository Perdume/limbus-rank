"""V5 버프 정의 대조: 인격이 실제로 가리키는 버프 id(원본 한국어 문구의 [영문 id], 스킬 부여 데이터, 시작 버프)마다
정적 버프 데이터(static-data/buff, utf-8-sig)의 최댓값·턴 종료 능력과 시뮬 엔진이 그 이름에 쓰는 규칙을 견준다.

- 원본 쪽(오라클)은 _v5_raw 가 읽는다. 엔진 쪽은 sim.load_defs()·compile_identity()·def_life()·one_turn()·DECAY_RE 를 그대로 부른다
  (엔진이 무엇을 하는지 보려는 것이므로 엔진 함수를 쓰는 것이 맞다). 2026-12-21 부터 엔진은 인격마다 정의문 사전을 바꿔 쓰므로
  (sim.ident_defs: 그 인격이 가리키는 버프 id 의 정의문, run_identity 가 부름) 인격 하나의 엔진 사실도 그 사전으로 잰다.
- 데이터의 설명문은 [영문 id] 가 한국어 이름으로 바뀌어 id 를 잃는다. 그래서 원본 KR 문구에서 id 를 다시 뽑는다.
- 메커니즘 스크립트(pipeline/mech/mNNNNN.py)의 OWNS·SOURCES 에 든 자원은 스크립트 몫이라 턴 종료·최댓값 대조에서 뺀다.
"""
import re
from functools import lru_cache

import _v5_raw as R
import _v5_cmp as C

REF = re.compile(r"\[([A-Za-z0-9_]+)\]")


def _sim():
    import simenv
    return simenv.sim, simenv.defs()


def raw_refs(i):
    """인격 하나가 가리키는 원본 버프 id 들: 스킬·코인·패시브 원문(동기화 U)의 [id] + 스킬 부여 데이터 + 시작 버프."""
    U, _ = R.uptie()
    KRS, KRP = R.loc("kr", "Skills*")[0], R.loc("kr", "Passive*")[0]
    out = set()
    for s in C.all_identity_skills(i):
        raw = R.skills().get(s["id"])
        tid = R.skill_text_id(raw) if raw else None
        it = R.loc_text(KRS.get(tid if tid is not None else s["id"]), U)
        out |= set(REF.findall(it.get("desc") or ""))
        for cl in it.get("coinlist") or []:
            for x in cl.get("coindescs") or []:
                out |= set(REF.findall(x.get("desc") or ""))
        out |= {b["keyword"] for b in s["buffs"]}
    for p in i["passives"]:
        out |= set(REF.findall(KRP.get(p["id"], {}).get("desc") or ""))
    out |= {b["buff"] for b in i["init_buffs"]} | set(i["init_zero"])
    return out


@lru_cache(None)
def names():
    return R.kr_buff_names()


def engine_def_text(desc):
    """엔진 load_defs 와 같은 정의문 꼴 (태그 제거, 줄바꿈 -> ' / ')."""
    return re.sub(r"<[^>]+>", "", desc).replace("\n", " / ")


def _segs(t):
    """정의문 비교용: ' / ' 항목 집합, 공백·문장부호·머리 기호 무시 (항목 순서·띄어쓰기만 다른 판은 같은 정의)."""
    return {re.sub(r"[\s,.·\-]", "", x) for x in (t or "").split(" / ")} - {""}


def same_def(a, b):
    return _segs(a) == _segs(b) or (_segs(a) <= _segs(b) and len(_segs(b) - _segs(a)) <= 1 and all("{" in x for x in _segs(b) - _segs(a)))


def static_facts(bid):
    b = R.buffs()[bid]
    ab = [(a.get("ability") or "", a.get("value")) for a in b.get("list") or []]
    get = lambda name: next((v for a, v in ab if a == name), None)
    return {
        "cls": b.get("buffClass"), "max": b.get("maxStack"),
        "vol": b.get("buffClass") == "VolatileBuff",
        "gone_end": any(a in ("LoseAllStackOnRoundEnd", "LoseAllStackOnBattleEnd", "DestroyOnRoundEnd") for a, _ in ab),
        "lose_turn": get("LoseTurnOnRoundEnd"), "lose_stack": get("LoseStackOnRoundEnd"),
        "lose_ratio": get("LoseStackOnRoundEndByRatio"),
    }


@lru_cache(None)
def _script_res(iid):
    sim, _ = _sim()
    M = sim.MX.get(iid)
    if not M:
        return frozenset()
    s = set(getattr(M, "OWNS", ()) or ())
    for v in (getattr(M, "SOURCES", {}) or {}).values():
        s |= set(v)
    return frozenset(s)


@lru_cache(None)
def table():
    """[(인격 id, 버프 id, 이름, 원본 사실, 엔진 사실)] — 인격이 가리키고 정적·KR 정의가 모두 있는 버프만."""
    sim, defs0 = _sim()
    kwv = set(sim.KW.values())
    out = []
    for i in C.ids():
        defs = sim.ident_defs(i, defs0) if hasattr(sim, "ident_defs") else defs0   # 엔진이 이 인격에 쓰는 정의문 사전
        life = sim.def_life(defs)
        ot = sim.one_turn(defs)
        decay = {sim.key(n) for n, t in defs.items() if sim.DECAY_RE.search(t)}
        _c, _p, caps, _s, _b, _fx, dual = sim.compile_identity(i, defs)
        mres = _script_res(i["id"])
        for bid in sorted(raw_refs(i)):
            if bid not in names() or bid not in R.buffs():
                continue
            nm, desc = names()[bid]
            k = sim.key(nm)
            ends = (life.get(k) or {}).get("end", [])
            dec_ok = k not in dual and k != "Charge" and k not in kwv and not k.startswith("진동 - ")
            eng = {
                "known": nm in defs, "def_same": same_def(engine_def_text(desc), defs.get(nm)), "def": defs.get(nm),
                "one_turn": k in ot, "gone": any(a[0] == "gone" for a in ends),
                "dec": next((a[1] for a in ends if a[0] == "dec"), None) if dec_ok else None,
                "ratio": next((a[1] for a in ends if a[0] == "ratio"), None) if dec_ok else None,
                "cnt": (k in decay and (k in dual or k == "Charge")) or k in ("Combustion", "Vibration", "Breath") or k.startswith("진동 - "),
                "cap": caps.get(k), "script": nm in mres or k in mres,
            }
            out.append((i["id"], bid, nm, static_facts(bid), eng))
    return out


def mismatch_def():
    """엔진이 이 인격의 버프 이름에 다른 버프(같은 이름의 적·이벤트판)의 정의문을 쓰는 경우."""
    return sorted({(iid, bid, nm) for iid, bid, nm, s, e in table() if e["known"] and not e["def_same"]})


def mismatch_vanish():
    """원본은 턴 종료에 사라지는 버프(VolatileBuff·LoseAllStack…End)인데 엔진은 남겨 두는 경우."""
    return sorted({(iid, bid, nm, s["cls"]) for iid, bid, nm, s, e in table()
                   if e["known"] and not e["script"] and (s["vol"] or s["gone_end"]) and not (e["one_turn"] or e["gone"])})


def mismatch_lose_stack():
    """원본 LoseStackOnRoundEnd(N)·ByRatio 인데 엔진이 턴 종료에 수치를 줄이지 않는 경우."""
    return sorted({(iid, bid, nm, s["lose_stack"] if s["lose_stack"] is not None else f"x{s['lose_ratio']}") for iid, bid, nm, s, e in table()
                   if e["known"] and not e["script"] and (s["lose_stack"] is not None or s["lose_ratio"] is not None)
                   and not (e["one_turn"] or e["gone"] or (s["lose_stack"] is not None and e["dec"] == s["lose_stack"])
                            or (s["lose_ratio"] is not None and e["ratio"] == s["lose_ratio"]))})


def mismatch_lose_turn():
    """원본 LoseTurnOnRoundEnd(N) 인데 엔진이 턴 종료에 횟수를 줄이지도, 버프를 지우지도 않는 경우."""
    return sorted({(iid, bid, nm, s["lose_turn"]) for iid, bid, nm, s, e in table()
                   if e["known"] and not e["script"] and s["lose_turn"] is not None
                   and not (e["cnt"] or e["one_turn"] or e["gone"] or e["dec"])})


STD10 = re.compile(r"(취약|피해량 증가|피해량 감소|보호)$")   # 엔진 std_bonus·받는 피해가 min(수치, 10) 으로 쓰는 공용 한 턴 버프
TEXT_MAX = re.compile(r"(?:^|/)\s*-?\s*(?:최댓값|최대값|최대치)\s*[:：]?\s*(\d+)\s*(?=/|$)")   # 정의문 한 항목 전체가 "최댓값 N"


def _staged(nm, defs):
    return any(f"{nm} {r}" in defs for r in ("II", "III", "IV"))


def cap_rows():
    """[(분류, 인격, 버프 id, 이름, 정적 maxStack, 정의문 최댓값, 엔진 상한)] — 정적 maxStack 이 있는 버프만.
    분류: ok / source(정의문과 정적 값이 서로 다름: 원본 안 불일치) / engine(정의문=정적인데 엔진 상한이 다름) / missing(정의문에 없고 정적에만 있어 엔진 상한 없음).
    공용 10 상한 버프(취약·보호·피해량 증가 류)와 단계 자원(X II·X III 가 있는 이름, 엔진은 마지막 단계 상한)은 뺀다."""
    _, defs = _sim()
    out = set()
    for iid, bid, nm, st, e in table():
        if not e["known"] or e["script"] or not e["def_same"] or st["max"] is None or STD10.search(nm) or _staged(nm, defs):
            continue
        m = TEXT_MAX.search(engine_def_text(names()[bid][1]))
        tmax = int(m.group(1)) if m else None
        eng = e["cap"]
        if tmax is not None and tmax != st["max"]:
            kind = "source"
        elif eng == st["max"] or (eng is None and st["max"] == 1):
            kind = "ok"   # 최댓값 1 표식은 엔진이 상한 없이도 1 만 준다 (얻는 양이 1)
        elif tmax is None and eng is None:
            kind = "missing"
        else:
            kind = "engine"
        out.add((kind, iid, bid, nm, st["max"], tmax, eng))
    return sorted(out)


def mismatch_cap(kind="engine"):
    return [r[1:] for r in cap_rows() if r[0] == kind]


@lru_cache(None)
def _script_text(iid):
    sim, _ = _sim()
    M = sim.MX.get(iid)
    if not M or not getattr(M, "__file__", None):
        return ""
    with open(M.__file__, encoding="utf-8") as f:
        return f.read()


def mismatch_round_give():
    """정적 GiveBuffOnRoundStart/End 가 다른 버프 Y 를 주는데(자기 자신 증가는 SELF_TICK 몫) 엔진 def_life 의 같은 때(start/end)에
    Y 를 얻는 항목이 없는 경우. 메커니즘 스크립트 소스에 이름이 나오는 자원은 스크립트 몫일 수 있어 뺀다 (보수적)."""
    sim, defs0 = _sim()
    by = {i["id"]: i for i in C.ids()}
    out, seen = set(), set()
    for iid, bid, nm, st, e in table():
        defs = sim.ident_defs(by[iid], defs0) if hasattr(sim, "ident_defs") else defs0
        life = sim.def_life(defs)
        if not e["known"] or e["script"] or not e["def_same"] or nm in _script_text(iid) or (iid, bid) in seen:
            continue
        seen.add((iid, bid))
        k = sim.key(nm)
        for a in R.buffs()[bid].get("list") or []:
            ab = a.get("ability") or ""
            if ab not in ("GiveBuffOnRoundEnd", "GiveBuffOnRoundStart"):
                continue
            bd = a.get("buffData") or {}
            y = bd.get("buffKeyword")
            if not y or y == bid:
                continue
            when = "end" if ab.endswith("End") else "start"
            yk = sim.key(names().get(y, (y,))[0])
            if not any(g[0] == "gain" and g[1] == yk for g in (life.get(k) or {}).get(when, [])):
                out.add((iid, bid, nm, when, names().get(y, (y,))[0]))
    return sorted(out)


def mismatch_extra_vanish():
    """반대 방향: 엔진은 턴 종료에 지우는데(one_turn·정의문 '소멸') 정적 데이터에는 소멸·감소 능력이 하나도 없는 경우."""
    return sorted({(iid, bid, nm, s["cls"]) for iid, bid, nm, s, e in table()
                   if e["known"] and not e["script"] and e["def_same"] and (e["one_turn"] or e["gone"])
                   and not (s["vol"] or s["gone_end"] or s["lose_stack"] is not None or s["lose_turn"] is not None or s["lose_ratio"] is not None)})
