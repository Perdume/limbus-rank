"""원본 static-data + 현지화 텍스트를 정규화된 데이터셋으로 변환한다.

출력: data/identities.json, data/egos.json, data/keywords.json
사용: python pipeline/build.py
"""
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SIN_KR = {"CRIMSON": "분노", "SCARLET": "색욕", "AMBER": "나태", "SHAMROCK": "탐식",
          "AZURE": "우울", "INDIGO": "오만", "VIOLET": "질투", "WHITE": "백", "BLACK": "흑",
          "NEUTRAL": "무속성", "NONE": "없음"}
ATK_KR = {"SLASH": "참격", "PENETRATE": "관통", "HIT": "타격", "NONE": "없음"}
DEF_KR = {"ATTACK": "공격", "GUARD": "방어", "EVADE": "회피", "COUNTER": "반격", "NON_ACTION": "행동 없음"}
RANK_LABEL = {1: "0", 2: "00", 3: "000"}
SINNER_EN = {1: "Yi Sang", 2: "Faust", 3: "Don Quixote", 4: "Ryoshu", 5: "Meursault", 6: "Hong Lu",
             7: "Heathcliff", 8: "Ishmael", 9: "Rodion", 10: "Sinclair", 11: "Outis", 12: "Gregor"}
MAIN_STATUS = ["Combustion", "Laceration", "Vibration", "Burst", "Sinking", "Breath", "Charge"]


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 원본 일부 파일에 있는 후행 쉼표를 제거하고 다시 시도
        return json.loads(re.sub(r",(\s*[\]}])", r"\1", text))


def load_static(base, pattern):
    out = []
    for f in sorted(glob.glob(os.path.join(base, pattern))):
        out += load_json(f).get("list", [])
    return out


def load_loc(base, prefix, pattern):
    """현지화 파일 여러 개를 id -> 항목 dict 로 합친다."""
    out = {}
    for f in sorted(glob.glob(os.path.join(base, prefix + pattern))):
        try:
            for item in load_json(f).get("dataList", []):
                if "id" in item:
                    out.setdefault(item["id"], item)
        except (json.JSONDecodeError, AttributeError):
            print(f"[build] 경고: 현지화 파일 파싱 실패 {os.path.basename(f)}")
    return out


# 게임 서식 태그만 지운다. 소속 표기 <H사>·<E.G.O> 같은 꺾쇠 글자는 태그가 아니라 남긴다
# (2026-12-10: 전에는 꺾쇠 안이 영문자로 시작하면 다 지워서 "<H사> 소속 아군"이 "소속 아군"이 됐다)
TAG_RE = re.compile(r"<\s*/?\s*(?:style|color|colour|size|s|u|b|i|sup|sub|br|sprite|link|font|align|alpha|cspace|mspace|voffset|"
                    r"nobr|noparse|lowercase|uppercase|smallcaps|indent|line-height|margin|mark|pos|width|rotate|gradient|material|"
                    r"strikethrough|strike|space)(?=[\s=>/])[^<>]*>", re.I)


def clean_text(s, kw):
    """<style> 태그 제거, [Keyword] 를 한글 키워드명으로 치환."""
    if not s:
        return ""
    s = TAG_RE.sub("", s).replace("[TabExplain]", "")
    return re.sub(r"\[([A-Za-z0-9_]+)\]", lambda m: f"[{kw.get(m.group(1), m.group(1))}]", s).strip()


def resolve_levels(skill_data, upto):
    merged = {}
    for d in sorted(skill_data, key=lambda x: x.get("gaksungLevel", 1)):
        if d.get("gaksungLevel", 1) <= upto:
            # 상위 동기화 단계가 빈 coinList 등을 두면 '변경 없음'이므로 이전 값 유지
            merged.update({k: v for k, v in d.items() if v not in (None, [], {})})
    return merged


def loc_level(loc_item, upto):
    best = None
    for lv in (loc_item or {}).get("levelList", []):
        if lv.get("level", 1) <= upto and (best is None or lv.get("level", 1) >= best.get("level", 1)):
            best = lv
    return best or {}


def extract_buffs(scripts, when_default):
    out = []
    for a in scripts or []:
        b = a.get("buffData") or {}
        name = a.get("scriptName", "")
        if not b.get("buffKeyword") or "GiveBuff" not in name:
            continue
        tgt = b.get("target") or ""
        side = "self" if tgt.startswith("Self") else ("enemy" if "Target" in tgt or tgt in ("Main", "MainTarget") else "other")
        out.append({"keyword": b["buffKeyword"], "side": side, "target": tgt,
                    "potency": b.get("stack", 0) or 0, "count": b.get("turn", 0) or 0,
                    "next_turn": bool(b.get("activeRound")), "script": name, "when": when_default})
    return out


MOD_RE = re.compile(r"(크리티컬 |받는 |대상의 )?(코인의? |최종 |합 |기본 |스킬 )?(위력|피해량)\s*([+-])\s*(\d+(?:\.\d+)?)\s*(%?)(?:[^()\n]{0,12}\(최대\s*([+-]?\s*\d+(?:\.\d+)?)\s*%?\))?")
# 부호 없이 쓴 "피해량이 6% 증가"·"피해량 1% 증가" -> "피해량 +6%" (MOD_RE 와 시뮬 규칙이 같은 꼴로 읽게)
UNSIGNED_RE = re.compile(r"피해량(?:이|가)?\s*(\d+(?:\.\d+)?)\s*%\s*(증가|감소)")


def norm_mod(line):
    return UNSIGNED_RE.sub(lambda m: f"피해량 {'+' if m.group(2) == '증가' else '-'}{m.group(1)}%", line)


MOD_KEY = {"코인": "coin", "코인의": "coin", "최종": "final", "스킬": "final", "합": "clash", "기본": "base"}


def parse_mods(lines):
    """설명문에서 조건부 위력/피해량 증가를 읽는다. 조건을 모두 채웠다고 보고 최대치를 더한다."""
    out = {"coin": 0.0, "final": 0.0, "clash": 0.0, "base": 0.0, "dmg": 0.0}
    for line in lines:
        if "대신" in line or "합 패배" in line:
            continue
        for m in MOD_RE.finditer(norm_mod(line)):
            excl, label, kind, sign, num, pct, cap = m.groups()
            if excl or sign == "-":
                continue
            val = abs(float(cap.replace(" ", ""))) if cap else float(num)
            if kind == "피해량":
                if pct:
                    out["dmg"] += val / 100
            elif not pct and label and label.strip() in MOD_KEY:
                out[MOD_KEY[label.strip()]] += val
    return out


# 다른 스킬이 소모한 자원을 세는 줄: "소모한 [X] 1당 피해량 +11% (최대 44%)" 인데 이 스킬은 [X] 를 소모하지 않으면
# 조건 충족 최대치에 넣지 않는다 (2026-12-12 사용자 "시협회 파우스트 다시 봐바 생각보다 높게 책정된거같은데").
# 동부 시 협회 3과 파우스트 S2·S3 의 [화살 - 시]는 수비 스킬을 쓴 다음 턴의 섬궁만 쏘아 소모하므로 4발(+44%)은 사실상 닿지 않는다.
# 실제로 쏜 수는 시뮬 스크립트 m10213 이 센다. 같은 스킬이 소모하는 줄("[충전] 횟수를 전부 소모하고, 소모한 [충전] 7당")은 그대로.
SPENT_BY_OTHER = re.compile(r"소모한\s*\[([^\[\]]+)\]")


def own_spend_only(lines, coin_lines=()):
    text = lines + list(coin_lines)
    def spends(x):
        return any(f"[{x}]" in l and re.search(r"소모(?!한)", l) for l in text)
    return [l for l in lines if not any(not spends(x) for x in SPENT_BY_OTHER.findall(l))]


def min_uptie(require):
    for r in require or []:
        m = re.match(r"CheckAwakenLevel(\d)", r)
        if m:
            return int(m.group(1))
    return 1


def build_skill(raw, loc_kr, loc_en, upto, kw):
    d = resolve_levels(raw["skillData"], upto)
    if not d:
        return None
    # 반격용 사본처럼 화면에 따로 안 나오는 스킬은 textID 로 다른 스킬의 이름·설명을 함께 쓴다
    # (거미집 중지 아비 오티스 1111510 = 원한 스탬핑, 2026-12-02 사용자 지적 "스킬 2개 누락")
    tid = raw.get("textID") if raw.get("textID") in loc_kr or raw.get("textID") in loc_en else None
    kr = loc_level(loc_kr.get(tid or raw["id"]), upto)
    en = loc_level(loc_en.get(tid or raw["id"]), upto)
    coins, buffs, all_kw = [], [], set()
    buffs += extract_buffs(d.get("abilityScriptList"), "skill")
    kr_coins = kr.get("coinlist") or []
    for i, c in enumerate(d.get("coinList") or []):
        scripts = [a.get("scriptName", "") for a in c.get("abilityScriptList") or []]
        dmg_bonus = 0.0
        for s in scripts:
            m = re.fullmatch(r"AttackDmgUpByRatio(\d+)", s)
            if m:
                dmg_bonus += int(m.group(1)) / 100
        descs = [clean_text(x.get("desc"), kw) for x in (kr_coins[i].get("coindescs") or [])] if i < len(kr_coins) else []
        cm = parse_mods([x for x in descs if not re.match(r"\s*\[재사용", x)])   # [재사용 적중시] 피해 증가는 재사용 코인에만 (pipeline/reuse.py)
        coins.append({"op": c.get("operatorType", "ADD"), "power": c.get("scale", 0),
                      "cond_power": cm["coin"] + cm["final"] + cm["base"], "cond_dmg": max(cm["dmg"], dmg_bonus),
                      "unbreakable": "SuperCoin" in scripts, "dmg_bonus": dmg_bonus,
                      "scripts": scripts, "desc_kr": [x for x in descs if x]})
        buffs += extract_buffs(c.get("abilityScriptList"), f"coin{i + 1}")
    for a in (d.get("abilityScriptList") or []) + [x for c in d.get("coinList") or [] for x in c.get("abilityScriptList") or []]:
        k = (a.get("buffData") or {}).get("buffKeyword")
        if k:
            all_kw.add(k)
    return {
        "id": raw["id"], "name_kr": kr.get("name", ""), "name_en": en.get("name", ""),
        "text_id": tid, "hidden_ui": bool(raw.get("isHiddenForUI")),
        "skill_type": raw.get("skillType", ""), "tier": raw.get("skillTier"),
        "min_uptie": min_uptie(raw.get("requireIDList")),
        "sin": d.get("attributeType", "NONE"), "sin_kr": SIN_KR.get(d.get("attributeType", "NONE"), d.get("attributeType")),
        "atk_type": d.get("atkType", "NONE"), "atk_type_kr": ATK_KR.get(d.get("atkType", "NONE"), d.get("atkType")),
        "def_type": d.get("defType", ""), "def_type_kr": DEF_KR.get(d.get("defType", ""), d.get("defType")),
        "base_power": d.get("defaultValue", 0), "coins": coins, "coin_count": len(coins),
        "offense_correction": d.get("skillLevelCorrection", 0), "atk_weight": d.get("targetNum", 1),
        "sp_cost": d.get("mpUsage", 0), "can_clash": d.get("canDuel", True),
        "skill_scripts": [a.get("scriptName", "") for a in d.get("abilityScriptList") or []],
        "cond": parse_mods(own_spend_only(clean_text(kr.get("desc"), kw).split("\n"), [x for c in coins for x in c["desc_kr"]])),
        "buffs": buffs, "keywords": sorted(all_kw),
        "keywords_kr": sorted({kw.get(k, k) for k in all_kw}),
        "desc_kr": clean_text(kr.get("desc"), kw), "desc_en": clean_text(en.get("desc"), {}),
    }


def build_passive(pid, static_passive, loc_kr, loc_en, kw):
    sp = static_passive.get(pid, {})
    kr, en = loc_kr.get(pid, {}), loc_en.get(pid, {})
    cond = None
    for key, kind in (("attributeResonanceCondition", "resonance"), ("attributeStockCondition", "owned")):
        if sp.get(key):
            cond = {"kind": kind, "kind_kr": "공명" if kind == "resonance" else "보유",
                    "req": [{"sin": c["type"], "sin_kr": SIN_KR.get(c["type"], c["type"]), "num": c["value"]} for c in sp[key]]}
    return {"id": pid, "name_kr": kr.get("name", ""), "name_en": en.get("name", ""),
            "condition": cond, "min_uptie": min_uptie(sp.get("requireIDList")),
            "desc_kr": clean_text(kr.get("desc"), kw), "desc_en": clean_text(en.get("desc"), {})}


def main():
    cfg = load_json(os.path.join(ROOT, "config.json"))
    A = cfg["assumptions"]
    st = os.path.join(ROOT, cfg["sources"]["static"]["dir"], cfg["sources"]["static"]["static_path"])
    en_dir = os.path.join(ROOT, cfg["sources"]["static"]["dir"], cfg["sources"]["static"]["en_path"])
    kr_dir = os.path.join(ROOT, cfg["sources"]["localize_kr"]["dir"], cfg["sources"]["localize_kr"]["kr_path"])

    personalities = load_static(st, "personality/personality-*.json")
    egos = load_static(st, "ego/ego-*.json")
    skills = {s["id"]: s for s in load_static(st, "skill/personality-skill-*.json") + load_static(st, "skill/ego-skill-*.json")
              + load_static(st, "skill/common-skill.json") + load_static(st, "skill/personality-skin-skill-*.json")}
    static_passive = {p["id"]: p for p in load_static(st, "passive/passive*.json")}
    pp = {p["personalityID"]: p for p in load_static(st, "personality-passive/*.json")}
    seasons = {s["seasonId"]: s for s in load_static(st, "season-info/*.json")}
    # 원본에 아직 없는 새 인격은 manual/static/*.json 에 원본과 같은 꼴로 손으로 넣은 수치를 쓴다 (2026-12-10 패치 인격).
    # 원본에 같은 id 가 생기면 원본이 이기므로, 원본이 올라온 뒤에는 이 파일이 저절로 안 쓰인다.
    manual = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "manual", "static", "*.json"))):
        for k, v in load_json(f).items():
            if isinstance(v, list):
                manual.setdefault(k, []).extend(v)
    have_p = {p["id"] for p in personalities}
    for p in manual.get("personality", []):
        if p["id"] not in have_p:
            personalities.append(dict(p, manual=True))
    have_e = {e["id"] for e in egos}
    for e in manual.get("ego", []):
        if e["id"] not in have_e:
            egos.append(dict(e, manual=True))
    for s in manual.get("skill", []):
        skills.setdefault(s["id"], s)
    for s in manual.get("passive", []):
        static_passive.setdefault(s["id"], s)
    for s in manual.get("personality-passive", []):
        pp.setdefault(s["personalityID"], s)

    kw = {k: v.get("name", k) for k, v in load_loc(kr_dir, "KR_", "BattleKeywords*.json").items()}
    for k, v in load_loc(kr_dir, "KR_", "SkillTag*.json").items():
        kw.setdefault(k, (v.get("name") or k).strip("[]"))
    kw_en = {k: v.get("name", k) for k, v in load_loc(en_dir, "EN_", "BattleKeywords*.json").items()}
    L = {
        "p_kr": load_loc(kr_dir, "KR_", "Personalities*.json"), "p_en": load_loc(en_dir, "EN_", "Personalities*.json"),
        "e_kr": load_loc(kr_dir, "KR_", "Egos*.json"), "e_en": load_loc(en_dir, "EN_", "Egos*.json"),
        "s_kr": load_loc(kr_dir, "KR_", "Skills*.json"), "s_en": load_loc(en_dir, "EN_", "Skills*.json"),
        "pa_kr": load_loc(kr_dir, "KR_", "Passive*.json"), "pa_en": load_loc(en_dir, "EN_", "Passive*.json"),
        "assoc": load_loc(kr_dir, "KR_", "AssociationName*.json"),
    }
    assoc = {k.replace("associationName_", ""): v.get("content") or v.get("name") for k, v in L["assoc"].items()}
    for k, v in load_loc(kr_dir, "KR_", "UnitKeyword*.json").items():
        if isinstance(k, str) and k.startswith("UnitKeyword_") and (v.get("content") or v.get("name")):
            assoc.setdefault(k[len("UnitKeyword_"):], v.get("content") or v.get("name"))
    assoc.setdefault("L_CORP", "L사")
    sinner_kr = {}
    for p in personalities:
        nm = L["p_kr"].get(p["id"], {}).get("name")
        if nm:
            sinner_kr.setdefault(p["characterId"], nm)

    U = A["uptie"]
    warnings = []
    out_ids = []
    for p in personalities:
        pid = p["id"]
        kr, en = L["p_kr"].get(pid, {}), L["p_en"].get(pid, {})
        if not kr and not en:
            warnings.append(f"identity {pid}: 현지화 텍스트 없음 (제외)")
            continue
        slots, extra = [], []
        for a in p.get("attributeList", []):
            raw = skills.get(a["skillId"])
            if not raw:
                warnings.append(f"identity {pid}: skill {a['skillId']} 원본 없음")
                continue
            sk = build_skill(raw, L["s_kr"], L["s_en"], U, kw)
            if not sk:
                continue
            sk["deck_count"] = a.get("number", 0)
            (slots if a.get("number", 0) > 0 else extra).append(sk)
        slots.sort(key=lambda s: -s["deck_count"])
        for i, s in enumerate(slots):
            s["slot"] = f"S{i + 1}"
        for s in extra:
            s["slot"] = "추가"
        defense = []
        for sid in p.get("defenseSkillIDList", []):
            raw = skills.get(sid)
            if raw:
                sk = build_skill(raw, L["s_kr"], L["s_en"], U, kw)
                if sk:
                    sk["slot"], sk["deck_count"] = "수비", 0
                    defense.append(sk)
        ps = pp.get(pid, {})

        def pick(lst):
            best = []
            for e in lst or []:
                if e.get("level", 1) <= U:
                    best = e.get("passiveIDList", [])
            return best
        battle = [build_passive(x, static_passive, L["pa_kr"], L["pa_en"], kw) for x in pick(ps.get("battlePassiveList"))]
        support = [build_passive(x, static_passive, L["pa_kr"], L["pa_en"], kw) for x in pick(ps.get("supporterPassiveList"))]
        res = {r["type"]: r["value"] for r in p.get("resistInfo", {}).get("atkResistList", [])}
        init_buffs = []   # 전투를 이 버프를 가지고 시작 (initBuffList, 동기화 단계별: 특수 탄환·[보존] 등)
        init_zero = []    # 수치 0 으로 붙은 채 시작하는 버프 (정의가 0 에서 안 사라지는 계수기: [시[始]], [집중【저격】] 등, 2026-12-07)
        for e in p.get("initBuffList") or []:
            if e.get("level", 1) <= U:
                init_buffs = [{"buff": b["buff"], "stack": b.get("stack", 0) or 0, "turn": b.get("turn", 0) or 0}
                              for b in e.get("list", []) if (b.get("stack") or b.get("turn"))]
                init_zero = [b["buff"] for b in e.get("list", []) if not (b.get("stack") or b.get("turn"))]
        # 정신력 증감 조건 (mentalConditionInfo, 인격마다 다름: 합 승리·합 패배·처치·아군 사망, 2026-12-07 Gemini 가정 검증)
        mental = {}
        for side in ("add", "min"):
            for e in (p.get("mentalConditionInfo") or {}).get(side) or []:
                if e.get("level", 1) <= U:
                    mental[side] = [c["conditionID"] for c in e.get("conditionIDList", [])]
        season = p.get("season")
        hp = p.get("hp", {})
        idx = min(U, len(p.get("minSpeedList", [1]))) - 1
        d = str(p.get("updatedDate", ""))
        out_ids.append({
            "id": pid, "sinner_id": p["characterId"], "sinner_kr": sinner_kr.get(p["characterId"], ""),
            "sinner_en": SINNER_EN.get(p["characterId"], ""),
            "title_kr": " ".join((kr.get("title") or "").split()), "title_en": " ".join((en.get("title") or "").split()),
            "rarity": p.get("rank"), "rarity_label": RANK_LABEL.get(p.get("rank"), str(p.get("rank"))),
            "season": season, "is_walpurgis": bool(p.get("walpurgisType")) or (season or 0) >= 9000,
            "season_end": (seasons.get(season) or {}).get("endDate", ""),
            "updated_date": f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 else "",
            "hp_base": hp.get("defaultStat", 0), "hp_per_level": hp.get("incrementByLevel", 0),
            "def_correction": p.get("defCorrection", 0),
            "speed_min": p.get("minSpeedList", [0])[idx], "speed_max": p.get("maxSpeedList", [0])[idx],
            "stagger_thresholds": p.get("breakSection", {}).get("sectionList", []),
            "resist": {"SLASH": res.get("SLASH", 1), "PENETRATE": res.get("PENETRATE", 1), "HIT": res.get("HIT", 1)},
            "keywords": p.get("skillKeywordList", []),
            "keywords_kr": [kw.get(k, k) for k in p.get("skillKeywordList", [])],
            "associations": p.get("associationList", []),
            "associations_kr": [assoc.get(a, a) for a in p.get("associationList", [])],
            "unit_keywords": p.get("unitKeywordList", []),
            "skills": slots, "extra_skills": extra, "defense_skills": defense,
            "passives": battle, "support_passives": support, "init_buffs": init_buffs, "init_zero": init_zero,
            "mental": mental,
            **({"manual": True} if p.get("manual") else {}),   # 수치를 manual/static 에서 손으로 넣은 인격 (공식 원본 대기)
        })

    T = A["threadspin"]
    out_egos = []
    for e in egos:
        eid = e["id"]
        kr, en = L["e_kr"].get(eid, {}), L["e_en"].get(eid, {})
        if (not kr and not en) or e.get("hidden") or not e.get("requirementList"):
            warnings.append(f"ego {eid}: 비공개/현지화 없음 (제외)")
            continue

        def sk(sid, slot):
            raw = skills.get(sid)
            if not raw:
                return None
            s = build_skill(raw, L["s_kr"], L["s_en"], T, kw)
            if s:
                s["slot"] = slot
            return s
        cost = {c["attributeType"]: c["num"] for c in e.get("requirementList", [])}
        d = str(e.get("updatedDate", ""))
        out_egos.append({
            "id": eid, "sinner_id": e["characterId"], "sinner_kr": sinner_kr.get(e["characterId"], ""),
            "sinner_en": SINNER_EN.get(e["characterId"], ""),
            "name_kr": " ".join((kr.get("name") or "").split()), "name_en": " ".join((en.get("name") or "").split()),
            "grade": e.get("egoType"), "season": e.get("season"),
            "is_walpurgis": bool(e.get("walpurgisType")) or (e.get("season") or 0) >= 9000,
            "updated_date": f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 else "",
            "cost": cost, "cost_kr": {SIN_KR.get(k, k): v for k, v in cost.items()}, "cost_total": sum(cost.values()),
            "resist": {r["type"]: r["value"] for r in e.get("attributeResistList", [])},
            "awakening": sk(e.get("awakeningSkillId"), "각성"),
            "corrosion": sk(e.get("corrosionSkillId"), "침식") if e.get("corrosionSkillId") else None,
            # 재사용 E.G.O: 처음 쓴 뒤 다시 쓰면 다른 각성 스킬로 바뀐다 (additionalList; 홍루 오혈읍루 시→종, 그레고르 눈부시지 않은 영광 유수→광휘, 파우스트 구멍)
            "awakening_next": [x for x in (sk(a.get("awakeningSkillId"), "각성 재사용") for lv in e.get("additionalList") or [] for a in lv.get("additionalList") or [])
                               if x and x["id"] != e.get("awakeningSkillId")],
            "passives": [build_passive(x, static_passive, L["pa_kr"], L["pa_en"], kw) for x in e.get("awakeningPassiveList", [])],
            **({"manual": True} if e.get("manual") else {}),   # 수치를 manual/static 에서 손으로 넣은 E.G.O (공식 원본 대기)
        })

    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)

    def dump(name, obj):
        with open(os.path.join(ROOT, "data", name), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    dump("identities.json", out_ids)
    dump("egos.json", out_egos)
    used = {k for i in out_ids for s in i["skills"] + i["extra_skills"] + i["defense_skills"] for k in s["keywords"]}
    used |= {k for e in out_egos for s in (e["awakening"], e["corrosion"]) if s for k in s["keywords"]}
    dump("keywords.json", {k: {"kr": kw.get(k, k), "en": kw_en.get(k, k)} for k in sorted(used)})
    dump("build_warnings.json", warnings)
    print(f"[build] 인격 {len(out_ids)}개, E.G.O {len(out_egos)}개, 키워드 {len(used)}개, 경고 {len(warnings)}건")


if __name__ == "__main__":
    main()
