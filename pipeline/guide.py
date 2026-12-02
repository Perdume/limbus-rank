"""
인격 운용법 (사용자 요청 2026-12-02 "이 인격은 어떻게 사용하는지도 간단히 적어놔").

전투 흐름 시트(pipeline/flow.py)의 고유 자원 장부와 조건문, 직접 읽은 기록(manual/kit_review.jsonl),
덱 순위(viewer/metrics.json 의 decks)를 묶어 인격마다 몇 줄짜리 운용법을 만든다.
  1. 핵심: 직접 읽은 기록의 요약
  2. 자원 순환: 자기 고유 자원을 어디서 쌓고 어디서 쓰는지, 최대치
  3. 강화 전환: [사용전] 조건을 채우면 바뀌는 스킬
  4. 준비: 대상·자신의 키워드 문턱 (예: 대상 출혈 6 이상이면 위력 증가)
  5. 걸어 두는 효과: 적에게 거는 고유 디버프
  6. 덱: 이 인격이 핵심으로 들어가는 상위 덱
  7. 주의: 정신력·체력 소모, 아군 공격, 특정 소속 동료가 있어야 하는 효과
출력: data/guides.json ({id: [줄, ...]})
"""
import collections
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow  # noqa: E402
import sim   # noqa: E402

KW7 = set(sim.KW)
TAGS = flow.STD | {"합 가능 반격", "합 가능 가드", "합 불가능", "파괴되지 않고 적중시", "턴 종료 시", "뒷면 적중시", "공격 종료시", "스킬 종료시"}
UNBR = None   # 괄호 없이 적힌 고유 자원 이름(예: "탄환 7개", "부적 1을 얻음")을 [ ]로 감싸는 정규식, main()에서 만든다
SLOT_ORDER = {"S1": 0, "S2": 1, "S3": 2, "추가": 3, "수비": 4, "패시브": 5, "서포트": 6}


def unbracket(defs):
    names = [n for n in defs if len(n) >= 2 and n not in TAGS and n not in KW7 and not defs[n].startswith("이번 턴 동안")
             and re.fullmatch(r"[가-힣A-Za-z0-9 :·'\-]+", n)]
    alt = "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
    return re.compile(rf"(?<![\[가-힣])({alt})(?= ?\d| 이 있| 이 \d| 횟수| 를 \d|을 \d)")


def sources(i):
    src = _sources(i)
    return [(w, UNBR.sub(r"[\1]", t)) for w, t in src] if UNBR else src


def _sources(i):
    src = []
    for p in i["passives"]:
        src += [("패시브", x) for x in re.split(r"\n| / ", p["desc_kr"]) if x.strip()]
    for s in i["skills"]:
        tag = s.get("slot") or "S?"
        src += [(tag, x) for x in s["desc_kr"].split("\n") if x.strip()]
        src += [(tag, x) for c in s["coins"] for y in c["desc_kr"] for x in y.split("\n") if x.strip()]
    for s in i["extra_skills"]:
        src += [("추가", x) for x in s["desc_kr"].split("\n") + [x for c in s["coins"] for y in c["desc_kr"] for x in y.split("\n")] if x.strip()]
    for s in i["defense_skills"]:
        src += [("수비", x) for x in s["desc_kr"].split("\n") + [x for c in s["coins"] for y in c["desc_kr"] for x in y.split("\n")] if x.strip()]
    return src


def join_slots(xs):
    xs = sorted(set(xs), key=lambda x: SLOT_ORDER.get(x, 9))
    return "·".join(xs)


def first_clause(d, n=60):
    seg = [x.strip(" -•·") for x in re.split(r" / ", d) if x.strip(" -•·") and not re.match(r"^(최댓값|최대값|최대|기본값|소속 인격 전용|특수 )", x.strip(" -•·"))]
    seg = [re.sub(r"\{\d\}", "N", re.sub(r"\{\d\}0(?=%)", "(N×10)", x)) for x in seg if "동일하게 적용" not in x and "얻을 수 있음" not in x and "최댓값" not in x]
    good = [x for x in seg if re.search(r"위력|피해량|레벨|속도|신속|보호막|회복|합", x)]
    t = (good or seg or [""])[0]
    return t[:n] + ("…" if len(t) > n else "")


def guide(i, defs, note, decks_of, ident_name):
    src = sources(i)
    lines = []
    if note and not note.startswith("직접 읽음"):
        lines.append(f"핵심: {note}")
    # 자기 고유 자원
    gain, use, cond = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    debuff = collections.defaultdict(list)
    for who, t in src:
        for m in re.finditer(r"\[([^\]]+)\]", t):
            r = m.group(1)
            if r in TAGS or r in KW7 or r not in defs or defs[r].startswith("이번 턴 동안"):
                continue   # 기본 키워드와 한 턴짜리 공용 버프는 자원이 아님
            after = t[m.end():m.end() + 25]
            before = t[max(0, m.start() - 12):m.start()]
            selfish = any(w in t for w in ("자신과", "자신에게", "본인을 포함", "자신을 포함", "자신 포함"))
            if re.search(r"소모|전부 제거|감소", after) and "대상" not in before:
                use[r].append(who)
            elif re.search(r"\d+\s*(?:을|를)?\s*(?:추가로 )?(?:얻|획득)|횟수 \d+ 증가", after) and "대상" not in before:
                gain[r].append(who)
            elif re.search(r"\d+\s*(?:을|를)?\s*(?:추가로 )?부여", after):
                if selfish:
                    gain[r].append(who)
                elif "아군" not in t and "인격에게" not in t and "공유" not in defs.get(r, ""):
                    debuff[r].append(who)
            else:
                cond[r].append(who)
    caps = {}
    for r in set(gain) | set(use) | set(cond):
        m = sim.CAP_DEF_RE.search(defs.get(r, ""))
        if m:
            caps[r] = int(m.group(1) or m.group(2))
    shown = 0
    for r in sorted(gain, key=lambda r: -len(gain[r])):
        if "공유" in defs.get(r, ""):
            continue
        if shown >= 3:
            break
        g = join_slots(gain[r])
        u = join_slots(use[r] + cond[r])
        cap = f"(최대 {caps[r]})" if r in caps and caps[r] < 999 else ""
        eff = first_clause(defs.get(r, ""))
        txt = f"[{r}]{cap}: {g}로 쌓고" + (f" {u}에서 쓴다" if u else " 보유하는 동안 효과를 본다")
        if eff and len(eff) > 4:
            txt += f". 효과: {eff}"
        lines.append(txt)
        shown += 1
    shared = [r for r in set(gain) | set(use) | set(cond) if "공유" in defs.get(r, "")]
    if shared:
        lines.append(f"[{'], ['.join(shared)}]는 아군 전체가 함께 쌓는 공용 자원이다. 같은 계열 덱에서 써야 제 성능이 난다.")
    # 강화 전환
    for who, t in src:
        m = sim.TRANSFORM_RE.search(t)
        if m:
            c = m.group(1).strip().rstrip(",")
            c = c if re.search(r"(면|있으면)$", c) else c + "이면"
            lines.append(f"{who}는 {c} '{m.group(2)}'(으)로 바뀐다. 조건을 맞춘 턴에 쓰는 것이 핵심이다.")
    # 준비 조건: 대상·자신 키워드 문턱
    th = collections.Counter()
    for who, t in src:
        for m in sim.COND_RE.finditer(t):
            w, r, cnt, n, kind = m.groups()
            if r in KW7:
                th[("대상" if w != "자신" else "자신", r, "횟수" if cnt else "", int(n) if n else 1, kind)] += 1
    tgt = [k for k, _ in th.most_common() if k[0] == "대상"][:2]
    own = [k for k, _ in th.most_common() if k[0] == "자신"][:2]
    if tgt:
        parts = [f"[{r}]{(' ' + c) if c else ''} {n}{'당' if kind in ('당', '마다') else ' 이상'}" for _, r, c, n, kind in tgt]
        lines.append(f"준비: 대상에게 {', '.join(parts)}을 먼저 쌓아 두면 위력·피해가 오른다.")
    if own:
        parts = [f"[{r}]{(' ' + c) if c else ''} {n}{'당' if kind in ('당', '마다') else ' 이상'}" for _, r, c, n, kind in own]
        lines.append(f"자기 자원: 자신의 {', '.join(parts)}을 기준으로 강해진다. 쌓는 스킬을 먼저 돌린다.")
    # 걸어 두는 디버프
    NEG = r"받는 피해량|합 위력 -|위력 감소|레벨 -|레벨 감소|피해를 받|피해를 입|취약|속도 .*-"
    db = [r for r in debuff if r not in gain and re.search(NEG, defs.get(r, ""))][:2]
    for r in db:
        lines.append(f"적에게 [{r}]를 건다({join_slots(debuff[r])}). {first_clause(defs.get(r, ''))}")
    if len(lines) <= (1 if note and not note.startswith("직접 읽음") else 0):
        kws = "·".join(i.get("keywords_kr") or [])
        lines.append("단순한 구성: 쌓아 두고 쓰는 고유 자원이 없어 S1~S3를 그대로 돌린다. " + (f"주 키워드는 {kws}이다." if kws else "주 키워드가 없다."))
    # 덱
    dk = decks_of.get(i["id"])
    if dk:
        lines.append(f"추천 덱: {', '.join(dk[:2])}")
    # 아군 강화용 스킬: [피아식별불가] + "공격이 적중하지 않음" 은 아군에게 쏴서 버프만 주는 스킬이다 (피해 없음). 아군 공격 경고와 구분한다.
    buff_sk = []
    for s in i["skills"] + i["extra_skills"] + i["defense_skills"]:
        st = s["desc_kr"] + "\n" + "\n".join(x for c in s["coins"] for y in c["desc_kr"] for x in y.split("\n"))
        if "피아식별불가" in st and "공격이 적중하지 않음" in st:
            eff = [l.strip(" -") for l in st.split("\n") if re.search(r"부여|증가|얻음", l) and "대상" in l or "아군이면" in l]
            buff_sk.append(s["name_kr"])
            lines.append(f"'{s['name_kr']}'는 아군에게 쏘는 강화 스킬이다(피해 없음, 적에게도 쓸 수 있음)"
                         + (f": {' '.join(eff)[:90]}" if eff else "."))
    # 주의
    warn = []
    txt = "\n".join(t for _, t in src if not (buff_sk and "피아식별불가" in t))
    if re.search(r"(?<!대상의 )(?<!아군의 )정신력(?:을|이)?\s*\d+\s*(?:감소|소모)", txt):
        warn.append("정신력을 깎는 효과가 있다")
    if re.search(r"(?:자신의|최대 체력의 [^ ]+%만큼) ?체력(?:을)? ?(?:\d+|[^ ]*)? ?(?:소모|감소)|체력을 소모", txt):
        warn.append("체력을 소모한다")
    if re.search(r"(?<!적이 )(?<!자신이나 )(?<!적에게 )아군을 공격(?!한 대상|하여|한 적)", txt) or "아군 우선 지정" in txt or re.search(r"피아식별불가\]?.{0,12}(광역|상태가)|피아식별 없이|\[피아식별불가\]\. 스킬", txt):
        warn.append("아군을 공격할 수 있다")
    named = sorted(set(m.group(1) for m in re.finditer(r"(?:전투 인원에|파티에|생존한) ((?:[^ ]+ ){0,2}[^ ]+?)(?:가|이) (?:\d+명 이상 )?(?:있|자신)", txt)))
    if named:
        warn.append(f"함께 있어야 켜지는 효과가 있다 ({', '.join(named[:2])})")
    if warn:
        lines.append("주의: " + ", ".join(warn) + ".")
    return lines


def main():
    D = os.path.join(ROOT, "data")
    ids = json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))
    defs = sim.load_defs()
    global UNBR
    UNBR = unbracket(defs)
    notes = {}
    kp = os.path.join(ROOT, "manual", "kit_review.jsonl")
    if os.path.exists(kp):
        notes = {o["id"]: o.get("note", "") for o in (json.loads(l) for l in open(kp, encoding="utf-8") if l.strip())}
    decks_of = collections.defaultdict(list)
    vm = os.path.join(ROOT, "viewer", "metrics.json")
    if os.path.exists(vm):
        for d in sorted(json.load(open(vm, encoding="utf-8")).get("decks", []), key=lambda d: d.get("rank", 999)):
            for m in d.get("members", [])[:7]:
                if len(decks_of[m["id"]]) < 2:
                    decks_of[m["id"]].append(f"{d['key']} ({d['rank']}위)")
    out = {i["id"]: guide(i, defs, notes.get(i["id"], ""), decks_of, i["title_kr"]) for i in ids}
    json.dump(out, open(os.path.join(D, "guides.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    # 탐색기용 묶음: 운용법 + 시뮬레이션 결과 + 흐름 시트
    simp = os.path.join(D, "sim.json")
    simd = {}
    if os.path.exists(simp):
        S = json.load(open(simp, encoding="utf-8"))
        order = sorted(S, key=lambda x: -x["sim_total"])
        for n, x in enumerate(order, 1):
            simd[x["id"]] = {"total": x["sim_total"], "dmg": x["sim_dmg"], "kw": x["sim_kw"], "clash": x["sim_clash"],
                             "clash_strong": x["sim_clash_strong"], "unparsed": x["sim_unparsed"], "panic": x.get("sim_panic", 0), "pair": x.get("sim_pair"),
                             "rank": n, "n": len(order)}
    flows = {}
    for i in ids:
        fp = os.path.join(D, "flow", f"{i['id']}.md")
        if os.path.exists(fp):
            flows[i["id"]] = open(fp, encoding="utf-8").read().split("\n", 1)[1]
    json.dump({"guides": out, "sim": simd, "flow": flows}, open(os.path.join(ROOT, "viewer", "guides.json"), "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    print(f"[guide] 인격 {len(out)}개 운용법")


if __name__ == "__main__":
    main()
