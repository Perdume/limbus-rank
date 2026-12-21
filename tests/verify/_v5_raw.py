"""V5 원본 독립 재추출: build.py·gifts.py·sim.py 를 import 하지 않고 원본 파일을 직접 읽는 작은 판독기.

검증의 기준(오라클)이므로 파이프라인 코드와 일부러 다르게 짰다.
- 정적 데이터는 하위 폴더의 *모든* 파일을 읽는다 (build 는 personality-skill-* 처럼 파일 이름 패턴을 고른다).
  그래서 같은 id 가 다른 파일에 다른 내용으로 있으면 여기서 드러난다 (`dups`).
- 동기화 단계는 "단계 <= U 인 항목 중 가장 높은 단계"를 고른다 (build 는 목록 순서상 마지막 항목).
- 스킬 단계 병합은 키마다 "값이 비지 않은 가장 높은 단계"를 쓴다. 빈 coinList([])는 '변경 없음'
  (10616 동부 섕크 협회 3과 홍루 1061602·1061604 의 동기화 4 항목이 coinList [] 이고, 코인 없는 공격 스킬은 없다).
- 한국어 문구는 story-data 의 같은 종류 파일 전부를 id 로 모으고, 한 id 가 여러 파일에 다른 내용으로 있으면 기록한다.
- 서식 태그는 Unity TextMeshPro 서식 태그 이름(목록은 Unity 문서, build 의 목록과 따로 적음)만 지운다. <H사>·<혈귀>·<Bloodfiend> 같은 꺾쇠는 글자.
  [Keyword] 는 KR_BattleKeywords → KR_SkillTag 순으로 한국어 이름을 찾아 [이름] 으로 바꾼다. [TabExplain] 은 지운다.
"""
import glob
import json
import os
import re
from collections import defaultdict
from functools import lru_cache

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 다른 원본 판(예: 최신 openlethe·story-data)을 같은 판독기로 읽을 때 LIMBUS_V5_SOURCES=<openlethe·story-data 가 든 폴더>.
# LIMBUS_V5_NO_MANUAL=1 이면 manual/static 손 입력을 섞지 않는다 (공식 원본만). tools/verify/v5_drift.py 가 쓴다.
SRC = os.environ.get("LIMBUS_V5_SOURCES") or os.path.join(ROOT, "sources")
ST = os.path.join(SRC, "openlethe", "src", "OpenLethe.Resources", "StaticData", "static-data")
EN = os.path.join(SRC, "openlethe", "src", "OpenLethe.Resources", "Localize", "en")
KR = os.path.join(SRC, "story-data", "kr")
MANUAL = os.path.join(ROOT, "manual", "static")
NO_MANUAL = os.environ.get("LIMBUS_V5_NO_MANUAL") == "1"
DATA = os.path.join(ROOT, "data")

FIXED_FILES = []   # 후행 쉼표를 지워야 읽힌 원본 파일


def read(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    text = raw.decode("utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 문자열 밖의 ", ]" / ", }" 만 지운다 (문자열 안 쉼표는 건드리지 않게 토큰 단위로)
        out, i, n, ins = [], 0, len(text), False
        while i < n:
            ch = text[i]
            if ins:
                out.append(ch)
                if ch == "\\":
                    out.append(text[i + 1])
                    i += 2
                    continue
                if ch == '"':
                    ins = False
            elif ch == '"':
                ins = True
                out.append(ch)
            elif ch == ",":
                j = i + 1
                while j < n and text[j] in " \t\r\n":
                    j += 1
                if j < n and text[j] in "]}":
                    i += 1
                    continue
                out.append(ch)
            else:
                out.append(ch)
            i += 1
        FIXED_FILES.append(os.path.relpath(path, ROOT))
        return json.loads("".join(out))


def data(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


@lru_cache(None)
def uptie():
    a = read(os.path.join(ROOT, "config.json"))["assumptions"]
    return a["uptie"], a["threadspin"]


def _items(d):
    if isinstance(d, dict):
        return d.get("list") or []
    return d if isinstance(d, list) else []


@lru_cache(None)
def static(sub, key="id"):
    """하위 폴더 전부: id -> 항목. 반환 (by_id, dups) — dups: 다른 내용으로 두 번 이상 나온 id -> [파일]."""
    by, where, dups = {}, defaultdict(list), {}
    for f in sorted(glob.glob(os.path.join(ST, sub, "*.json"))):
        for it in _items(read(f)):
            k = it.get(key)
            if k is None:
                continue
            where[k].append(os.path.basename(f))
            if k in by and json.dumps(by[k], sort_keys=True) != json.dumps(it, sort_keys=True):
                dups[k] = where[k]
            by.setdefault(k, it)
    return by, dups


@lru_cache(None)
def manual():
    """manual/static/*.json: 종류 -> [(파일, 항목)]."""
    out = defaultdict(list)
    if NO_MANUAL:
        return {}
    for f in sorted(glob.glob(os.path.join(MANUAL, "*.json"))):
        for k, v in read(f).items():
            if isinstance(v, list):
                out[k] += [(os.path.basename(f), x) for x in v]
    return dict(out)


def _with_manual(sub, kind, key="id"):
    by, _ = static(sub, key)
    out = dict(by)
    for _f, x in manual().get(kind, []):
        if isinstance(x, dict):
            out.setdefault(x[key], dict(x, _manual=True))
    return out


@lru_cache(None)
def personalities():
    return _with_manual("personality", "personality")


@lru_cache(None)
def skills():
    return _with_manual("skill", "skill")


@lru_cache(None)
def passives():
    return _with_manual("passive", "passive")


@lru_cache(None)
def personality_passives():
    return _with_manual("personality-passive", "personality-passive", "personalityID")


@lru_cache(None)
def egos():
    return _with_manual("ego", "ego")


@lru_cache(None)
def buffs():
    return static("buff")[0]


@lru_cache(None)
def loc(lang, pattern):
    """현지화: id -> 항목 (pattern 은 'Skills*' 처럼 접두어 뒤). 반환 (by_id, dups)."""
    base, pre = (KR, "KR_") if lang == "kr" else (EN, "EN_")
    by, where, dups = {}, defaultdict(list), {}
    for f in sorted(glob.glob(os.path.join(base, pre + pattern + ".json"))):
        try:
            lst = read(f).get("dataList") or []
        except (ValueError, AttributeError):
            continue
        for it in lst:
            if not isinstance(it, dict) or "id" not in it:
                continue
            k = it["id"]
            where[k].append(os.path.basename(f))
            if k in by and json.dumps(by[k], sort_keys=True, ensure_ascii=False) != json.dumps(it, sort_keys=True, ensure_ascii=False):
                dups[k] = where[k]
            by.setdefault(k, it)
    return by, dups


@lru_cache(None)
def kw_kr():
    out = {}
    for k, v in loc("kr", "BattleKeywords*")[0].items():
        out[k] = v.get("name", k)
    for k, v in loc("kr", "SkillTag*")[0].items():
        if k not in out:
            out[k] = (v.get("name") or k).strip("[]")
    return out


# Unity TextMeshPro 서식 태그 이름 (Unity 문서의 Rich Text 태그 목록). 영문 꺾쇠라도 이 이름이 아니면(<Bloodfiend>, <La Manchaland>) 글자다
TMP_TAGS = ("align", "allcaps", "alpha", "b", "br", "color", "cspace", "font", "font-weight", "gradient", "i", "indent", "line-height",
            "line-indent", "link", "lowercase", "margin", "mark", "mspace", "nobr", "noparse", "page", "pos", "rotate", "s", "size",
            "smallcaps", "space", "sprite", "strikethrough", "style", "sub", "sup", "u", "uppercase", "voffset", "width")
ASCII_TAG = re.compile(r"<\s*/?\s*(?:" + "|".join(sorted((re.escape(t) for t in TMP_TAGS), key=len, reverse=True)) + r")(?=[\s=>/])[^<>]*>", re.I)
KW_REF = re.compile(r"\[([A-Za-z0-9_]+)\]")


def clean(s, kw=None):
    """게임 서식 태그 지우기 + [영문키] -> [한국어 이름]."""
    if not s:
        return ""
    s = ASCII_TAG.sub("", s)
    s = s.replace("[TabExplain]", "")
    if kw is not None:
        s = KW_REF.sub(lambda m: "[" + kw.get(m.group(1), m.group(1)) + "]", s)
    return s.strip()


def ws(s):
    return " ".join((s or "").split())


def level_merge(skill_data, upto):
    """단계 <= upto 를 단계 순으로 겹친다. 값이 None·빈 목록·빈 dict 면 '변경 없음'."""
    out = {}
    for d in sorted(skill_data or [], key=lambda x: x.get("gaksungLevel", 1)):
        if d.get("gaksungLevel", 1) > upto:
            continue
        for k, v in d.items():
            if v is None or v == [] or v == {}:
                continue
            out[k] = v
    return out


def level_pick(entries, upto, field="level"):
    """단계 <= upto 중 가장 높은 단계 항목 (없으면 None)."""
    best = None
    for e in entries or []:
        lv = e.get(field, 1)
        if lv <= upto and (best is None or lv >= best.get(field, 1)):
            best = e
    return best


def loc_text(item, upto):
    """현지화 levelList 에서 단계 <= upto 중 가장 높은 단계."""
    return level_pick((item or {}).get("levelList"), upto) or {}


def awaken_req(require):
    for r in require or []:
        m = re.fullmatch(r"CheckAwakenLevel(\d+)", r)
        if m:
            return int(m.group(1))
    return 1


def has_loc(pid, kind):
    return pid in loc("kr", kind)[0] or pid in loc("en", kind)[0]


def skill_text_id(raw):
    """README: 화면에 따로 안 나오는 사본(isHiddenForUI)은 textID 스킬의 이름·설명을 쓴다. 현지화가 있는 textID 만."""
    t = raw.get("textID")
    if t is not None and (t in loc("kr", "Skills*")[0] or t in loc("en", "Skills*")[0]):
        return t
    return None


def expect_skill(raw, upto):
    """원본 스킬 하나를 동기화 upto 기준 기대값으로."""
    d = level_merge(raw.get("skillData"), upto)
    coins = []
    for c in d.get("coinList") or []:
        names = [a.get("scriptName", "") for a in c.get("abilityScriptList") or []]
        coins.append({"op": c.get("operatorType", "ADD"), "power": c.get("scale", 0), "unbreakable": "SuperCoin" in names, "scripts": names})
    give = []
    for where, lst in [("skill", d.get("abilityScriptList"))] + [(f"coin{i + 1}", c.get("abilityScriptList")) for i, c in enumerate(d.get("coinList") or [])]:
        for a in lst or []:
            b = a.get("buffData") or {}
            if b.get("buffKeyword") and "GiveBuff" in a.get("scriptName", ""):
                give.append((where, b["buffKeyword"], b.get("target") or "", b.get("stack") or 0, b.get("turn") or 0, bool(b.get("activeRound"))))
    tid = skill_text_id(raw)
    kr = loc_text(loc("kr", "Skills*")[0].get(tid if tid is not None else raw["id"]), upto)
    en = loc_text(loc("en", "Skills*")[0].get(tid if tid is not None else raw["id"]), upto)
    return {
        "id": raw["id"], "skill_type": raw.get("skillType", ""), "tier": raw.get("skillTier"),
        "min_uptie": awaken_req(raw.get("requireIDList")), "hidden_ui": bool(raw.get("isHiddenForUI")), "text_id": tid,
        "sin": d.get("attributeType", "NONE"), "atk_type": d.get("atkType", "NONE"), "def_type": d.get("defType", ""),
        "base_power": d.get("defaultValue", 0), "offense_correction": d.get("skillLevelCorrection", 0),
        "atk_weight": d.get("targetNum", 1), "sp_cost": d.get("mpUsage", 0), "can_clash": d.get("canDuel", True),
        "coin_count": len(coins), "coins": coins, "give": give,
        "name_kr": kr.get("name", ""), "name_en": en.get("name", ""),
        "desc_kr": clean(kr.get("desc"), kw_kr()), "desc_en": clean(en.get("desc"), {}),
        "coin_desc_kr": [[y for y in (clean(x.get("desc"), kw_kr()) for x in (cl.get("coindescs") or [])) if y]
                         for cl in (kr.get("coinlist") or [])],
    }


def expect_passive(pid):
    sp = passives().get(pid, {})
    res, own = sp.get("attributeResonanceCondition"), sp.get("attributeStockCondition")
    cond = None
    if res or own:
        kind, req = ("owned", own) if own else ("resonance", res)
        cond = {"kind": kind, "req": [(c["type"], c["value"]) for c in req]}
    kr = loc("kr", "Passive*")[0].get(pid, {})
    en = loc("en", "Passive*")[0].get(pid, {})
    return {"id": pid, "cond": cond, "both": bool(res and own), "min_uptie": awaken_req(sp.get("requireIDList")),
            "name_kr": kr.get("name", ""), "name_en": en.get("name", ""),
            "desc_kr": clean(kr.get("desc"), kw_kr()), "desc_en": clean(en.get("desc"), {}), "in_static": pid in passives()}


@lru_cache(None)
def kr_buff_names():
    """KR_Bufs*: 버프 id -> (이름, 설명). 같은 id 가 여럿이면 본편 KR_Bufs.json 먼저."""
    out = {}
    files = sorted(glob.glob(os.path.join(KR, "KR_Bufs*.json")), key=lambda f: (os.path.basename(f) != "KR_Bufs.json", f))
    for f in files:
        try:
            lst = read(f).get("dataList") or []
        except (ValueError, AttributeError):
            continue
        for b in lst:
            if isinstance(b, dict) and b.get("id") and (b.get("name") or "").strip():
                out.setdefault(b["id"], ((b.get("name") or "").strip(), b.get("desc") or ""))
    return out
