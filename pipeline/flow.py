"""
인격을 전투 흐름 순서로 정리한 읽기 시트 (사용자 제안 2026-12-02 "인격을 플로우대로 한번 읽어봐").

한 인격의 패시브·스킬·코인·수비 효과와 고유 키워드 정의를 문장 단위로 쪼개서
  상시 → 턴 시작 → 전투 시작 → 스킬 사용 → 합 → 코인 적중 → 공격 종료 → 피격·수비 → 턴 종료
순서로 다시 늘어놓고, 고유 자원(키워드)마다 어디서 쌓이고 어디서 쓰이는지 장부를 붙인다.
사람이(또는 2단계 시뮬레이터 코드를 쓰는 사람이) 한 턴을 따라가며 읽을 수 있게 하는 것이 목적이다.
출력: data/flow/flow_sheets.md (전체), data/flow/<id>.md (인격별)
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHASES = ["상시", "턴 시작", "전투 시작", "스킬 사용", "합", "코인 적중", "공격 종료", "피격·수비", "턴 종료", "사망·처치"]
RULES = [  # (패턴, 단계) 먼저 맞는 것
    (r"전투 종료\s*시", "턴 종료"),   # "전투 종료시": 그 턴의 교전이 끝날 때 ("다음 턴에 …"가 뒤따라도 판정은 턴 끝)
    (r"턴 시작 시|턴 시작시|다음 턴 시작", "턴 시작"),
    (r"전투 시작시|전투 시작 시|스테이지 시작|첫 등장", "전투 시작"),
    (r"사용전|사용시|스킬 사용 시|공격 시작 전|공격 가중치", "스킬 사용"),
    (r"합 승리|합 패배|합 진행|합 위력|1대1 대결", "합"),
    (r"적중시|적중 시|적중한 대상|크리티컬|앞면|뒷면|재사용|피해량의", "코인 적중"),
    (r"공격 종료|스킬 종료|적 처치|처치 시|흐트러짐 상태가 되거나", "공격 종료"),
    (r"피격|회피|수비|반격|가드|받는 피해", "피격·수비"),
    (r"턴 종료", "턴 종료"),
    (r"사망|퇴각", "사망·처치"),
]
STD = {"출혈", "파열", "진동", "화상", "침잠", "호흡", "충전", "신속", "속박", "마비", "취약", "보호", "도발치", "진동 폭발",
       "공격 레벨 증가", "방어 레벨 증가", "공격 레벨 감소", "방어 레벨 감소", "피해량 증가", "합 위력 증가", "공격 위력 증가",
       "공격 위력 감소", "수비 위력 증가", "파괴 불가 코인", "적중시", "사용시", "전투 시작시", "공격 종료시", "합 승리시",
       "합 패배", "앞면 적중시", "크리티컬 적중 시", "사용전", "공격 시작 전", "적 처치 시", "재사용 적중시", "회피 성공시"}
GAIN = re.compile(r"(얻음|얻고|증가|부여|회복)")
USE = re.compile(r"(소모|감소|제거|초기화|소멸)")


def phase_of(text):
    # 자원 이름 안의 낱말("[합 위력 증가]", "[피격 반응]")로 단계를 정하지 않는다. "[적중시]"·"[사용전]" 같은 시점 태그는 남긴다
    text = re.sub(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", lambda m: m.group(0) if re.search(r"(?:시|전|후|패배)$", m.group(1).strip()) else "[]", text)
    lead = re.match(r"\s*-?\s*(\[[^\[\]]{1,14}(?:시|전|후|패배)\])", text)
    if lead:   # 줄 머리의 시점 꼬리표가 먼저 ("[사용시] 다음 턴 시작 시 …" 는 스킬 사용, 2026-12-07)
        for pat, ph in RULES:
            if re.search(pat, lead.group(1)):
                return ph
    for pat, ph in RULES:
        if re.search(pat, text):
            return ph
    return "상시"


def sheet(i, defs):
    ent = {p: [] for p in PHASES}
    src = []
    for p in i["passives"]:
        src += [(f"패시브 「{p['name_kr']}」", x) for x in re.split(r"\n| / ", p["desc_kr"]) if x.strip()]
    for p in i["support_passives"]:
        src += [(f"서포트 「{p['name_kr']}」", x) for x in re.split(r"\n| / ", p["desc_kr"]) if x.strip()]
    for s in i["skills"] + i["extra_skills"] + i["defense_skills"]:
        tag = f"{s.get('slot') or ('추가' if s in i['extra_skills'] else '수비')} 「{s['name_kr']}」"
        src += [(tag, x) for x in s["desc_kr"].split("\n") if x.strip()]
        for n, c in enumerate(s["coins"], 1):
            src += [(f"{tag} 코인{n}", x) for y in c["desc_kr"] for x in y.split("\n") if x.strip()]
    for who, text in src:
        ent[phase_of(text)].append(f"- **{who}** {text.strip()}")
    # 고유 자원 장부
    terms = {}
    for who, text in src:
        for t in re.findall(r"\[([^\]]+)\]", text):
            if t in STD:
                continue
            g = terms.setdefault(t, {"얻는 곳": [], "쓰는 곳": [], "조건": []})
            if USE.search(text):
                g["쓰는 곳"].append(who)
            elif GAIN.search(text):
                g["얻는 곳"].append(who)
            else:
                g["조건"].append(who)
    out = [f"## {i['sinner_kr']} / {i['title_kr']} (id {i['id']})", ""]
    for p in PHASES:
        if ent[p]:
            out += [f"### {p}", *ent[p], ""]
    if terms:
        out += ["### 고유 자원 장부"]
        for t, g in terms.items():
            f = lambda xs: ", ".join(dict.fromkeys(xs)) or "없음"
            out.append(f"- **[{t}]** 얻는 곳: {f(g['얻는 곳'])} · 쓰는 곳: {f(g['쓰는 곳'])} · 조건으로만 쓰임: {f(g['조건'])}")
            if t in defs:
                out.append(f"  - 정의: {defs[t]}")
        out.append("")
    return "\n".join(out)


def main():
    D = os.path.join(ROOT, "data")
    ids = json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))
    defs = {}
    kr = os.path.join(ROOT, "sources", "story-data", "kr")
    if os.path.isdir(kr):
        for f in sorted(os.listdir(kr), key=lambda f: (f != "KR_Bufs.json", f)):   # 본편 정의 먼저 (육성 모드판 같은 이름이 가리지 않게, sim.load_defs 와 같다)
            if f.startswith("KR_Bufs"):
                try:
                    for b in json.load(open(os.path.join(kr, f), encoding="utf-8-sig")).get("dataList", []):
                        if b.get("name") and b.get("desc"):
                            defs.setdefault(b["name"], re.sub(r"<[^>]+>", "", b["desc"]).replace("\n", " / "))
                except Exception:
                    pass
    rank = {}
    mp = os.path.join(D, "metrics.json")
    if os.path.exists(mp):
        rank = {r["id"]: r.get("rank_holistic", 999) for r in json.load(open(mp, encoding="utf-8"))["identities"]}
    os.makedirs(os.path.join(D, "flow"), exist_ok=True)
    allt = ["# 인격 전투 흐름 시트", "", "각 인격의 효과를 턴 흐름 순서로 늘어놓고, 고유 자원이 쌓이고 쓰이는 곳을 정리했습니다. 종합 판단 순위 순서입니다.", ""]
    for i in sorted(ids, key=lambda x: rank.get(x["id"], 999)):
        t = sheet(i, defs)
        open(os.path.join(D, "flow", f"{i['id']}.md"), "w", encoding="utf-8").write(t)
        allt += [t, ""]
    open(os.path.join(D, "flow", "flow_sheets.md"), "w", encoding="utf-8").write("\n".join(allt))
    print(f"[flow] 인격 {len(ids)}개 흐름 시트")


if __name__ == "__main__":
    main()
