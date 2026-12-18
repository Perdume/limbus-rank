"""V5 원본 독립 재추출 대조 — 한국어·영문 문구 (2026-12-18 검증 V5).

story-data kr(KR_Skills*·KR_Passive*·KR_Personalities*·KR_BattleKeywords*·KR_SkillTag*)와 openlethe en 문구를 독립 판독기로 읽고,
README 의 태그 규칙(서식 태그만 지움, <H사>·<혈귀> 같은 꺾쇠 이름은 글자, [영문 키] -> [한국어 이름], [TabExplain] 지움)을 따로 구현해
data/identities.json 의 이름·설명·코인 설명이 글자 하나까지 같은지 본다.
"""
import re

import _v5_cmp as C
import _v5_raw as R

U = R.uptie()[0]


def _fmt(rows, n=8):
    return "\n".join(repr(r)[:400] for r in rows[:n]) + (f"\n... 외 {len(rows) - n}건" if len(rows) > n else "")


def test_스킬_이름_설명_코인설명():
    """모든 인격 스킬(덱·추가·수비)의 한국어/영문 이름, 설명, 코인별 설명. 숨김 사본은 textID 스킬의 문구."""
    rows = [r for i in C.ids() for s in C.all_identity_skills(i) for r in C.skill_text_rows(i["id"], s, U)]
    assert rows == [], _fmt(rows)


def test_패시브_이름_설명():
    """전투·서포트 패시브의 한국어/영문 이름과 설명."""
    rows = [r for i in C.ids() for r in C.passive_text_rows(i)]
    assert rows == [], _fmt(rows)


def test_인격_이름():
    """인격 이름(title)은 공백만 하나로 줄인 원문. 서식 태그는 data 에 그대로 둔다 (README: 탐색기가 그림)."""
    bad = []
    for i in C.ids():
        kr = R.loc("kr", "Personalities*")[0].get(i["id"], {})
        en = R.loc("en", "Personalities*")[0].get(i["id"], {})
        if R.ws(kr.get("title")) != i["title_kr"] or R.ws(en.get("title")) != i["title_en"]:
            bad.append((i["id"], kr.get("title"), i["title_kr"]))
    assert bad == []


def test_소속_한국어_이름():
    """소속(associationList)의 한국어 이름: KR_AssociationName 'associationName_<키>' → 없으면 KR_UnitKeyword 'UnitKeyword_<키>' → L_CORP 는 'L사'.
    서식 태그(예: 가씨 가문의 <color><s>)는 지우지 않는다."""
    an = {k.replace("associationName_", ""): v.get("content") or v.get("name") for k, v in R.loc("kr", "AssociationName*")[0].items()
          if isinstance(k, str)}
    uk = {k[len("UnitKeyword_"):]: v.get("content") or v.get("name") for k, v in R.loc("kr", "UnitKeyword*")[0].items()
          if isinstance(k, str) and k.startswith("UnitKeyword_") and (v.get("content") or v.get("name"))}
    bad = []
    for i in C.ids():
        exp = [an.get(a) or uk.get(a) or ("L사" if a == "L_CORP" else a) for a in i["associations"]]
        if exp != i["associations_kr"]:
            bad.append((i["id"], exp, i["associations_kr"]))
    assert bad == [], _fmt(bad)


def test_문구에_번역_안된_영문_키가_없다():
    """data 의 한국어 설명에 [영문 키] 가 남아 있지 않다 (남으면 화면에 id 가 보이고 시뮬이 정의를 이름으로 못 찾는다)."""
    ref = re.compile(r"\[([A-Za-z0-9_]+)\]")
    left = []
    for i in C.ids():
        for s in C.all_identity_skills(i):
            for t in [s["desc_kr"]] + [x for c in s["coins"] for x in c["desc_kr"]]:
                left += [(i["id"], s["id"], m) for m in ref.findall(t)]
        for p in i["passives"] + i["support_passives"]:
            left += [(i["id"], p["id"], m) for m in ref.findall(p["desc_kr"])]
    assert left == [], left[:10]


def test_서식_태그가_설명에_남지_않았다():
    """설명문(desc_kr)에는 Unity 서식 태그가 남지 않고, 한글 꺾쇠 이름(<혈귀>, <H사> 등)은 남는다.
    예외: 키워드 이름 자체에 든 태그(README 예: [중지 - 원한 문신 [<s>큰 누님</s>]])는 치환 뒤에 들어오므로 남는다."""
    tagged = sorted({"[" + n + "]" for n in R.kw_kr().values() if "<" in n}, key=len, reverse=True)
    tags, kept = [], 0
    for i in C.ids():
        for s in C.all_identity_skills(i):
            for t in [s["desc_kr"]] + [x for c in s["coins"] for x in c["desc_kr"]]:
                for n in tagged:
                    t = t.replace(n, "")
                tags += [(i["id"], s["id"], m.group(0)) for m in R.ASCII_TAG.finditer(t)]
                kept += len(re.findall(r"<[가-힣][^<>]*>", t))
    assert tags == [], tags[:10]
    assert kept > 0   # 원문의 <혈귀>·<라만차랜드> 등이 지워지지 않았다


def test_키워드_이름이_버프_정의_이름과_같다():
    """data 문구의 [이름] 은 KR_BattleKeywords 이름이고, 시뮬은 같은 이름으로 KR_Bufs 정의를 찾는다.
    인격이 가리키는 모든 버프 id 에서 두 파일의 이름이 같아야 정의를 찾을 수 있다."""
    import _v5_buff as V
    kw, bn = R.kw_kr(), R.kr_buff_names()
    bad = sorted({(i["id"], x, kw[x], bn[x][0]) for i in C.ids() for x in V.raw_refs(i)
                  if x in kw and x in bn and kw[x].strip() != bn[x][0].strip()})
    assert bad == [], bad[:10]


def test_원본_JSON_후행_쉼표_파일():
    """원본 중 표준 JSON 이 아닌 파일(후행 쉼표)은 알려진 것뿐이다 (build 와 이 판독기 모두 고쳐 읽음). 늘면 알린다."""
    for sub in ("personality", "skill", "passive", "personality-passive", "ego", "buff"):
        R.static(sub, "personalityID" if sub == "personality-passive" else "id")
    fixed = sorted(set(f.replace("\\", "/").split("/")[-1] for f in R.FIXED_FILES))
    assert fixed == ["personality-skin-skill-03.json"], fixed


def test_keywords_json_이름():
    """data/keywords.json 의 한국어 이름은 KR_BattleKeywords(없으면 KR_SkillTag) 이름이다."""
    kw = R.kw_kr()
    bad = [(k, v["kr"], kw.get(k, k)) for k, v in R.data("keywords.json").items() if v["kr"] != kw.get(k, k)]
    assert bad == [], bad[:10]
