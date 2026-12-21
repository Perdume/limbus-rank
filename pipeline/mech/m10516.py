"""흑수 - 사 필두 뫼르소 (2026-12-10 패치): 대상의 [주살【독】] 장부와 [패사암야[伯巳暗夜]] (15 이상이면 S3 가 '패사절명사난')."""
import re

NOTE = ("2026-12-10 새 인격. 수치는 공식 원본 openlethe 83f5838 (12/21 까지는 손 입력 manual/static/20261210.json). "
        "[주살【독】] 정의: 기본값 5, 갱신되지 않음, 대상에게 크리티컬 피해를 받아 파열이 발동될 때 1 감소, "
        "버프 효과로 감소할 때 [공격 레벨 감소] 1 또는 [방어 레벨 감소] 1 (턴당 최대 3회), 그때 수치가 0 이면 (파열 위력)만큼 피해. "
        "스킬 줄: '[주살【독】] 부여'(없을 때만 5), '대상의 [주살【독】] 1 감소'(크리티컬 줄은 크리티컬일 때). 장부는 흑수 - 사 그레고르(m11212)와 같은 꼴. "
        "패시브 '자신을 포함한 아군이 대상의 [주살【독】]을 감소시킨 만큼 [패사암야] 얻음'과 '전투 종료시 자신의 [호흡] 횟수만큼 [패사암야] 얻음 (최대 3)'은 "
        "스크립트가 낸다 (공통 규칙은 앞 줄을 못 읽음). 가정: 정의의 크리티컬 파열 발동 감소도 '감소시킨 만큼'에 든다 (아군이 감소시킨 것), "
        "팀원이 줄이는 몫은 없다 (흑수 - 사 팀원 공급 모형 없음). [패사암야] 정의 '턴당 최대 10까지 얻을 수 있음', 최댓값 20. "
        "S3 의 '[패사암야]가 15 이상이면 패사절명사난'과 패사절명사난의 '[공격 종료시] [패사암야] 15 소모'는 공통 규칙이 읽는다.")
PS, HEAT = "주살【독】", "패사암야[伯巳暗夜]"
SOURCES = {"tg": {PS}, "me": {HEAT}}
OWNS = {PS, HEAT}
PSV_LINES = ("자신을 포함한 아군이 대상의 [주살【독】]을 감소시킨 만큼 [패사암야[伯巳暗夜]] 얻음",
             "전투 종료시 자신의 [호흡] 횟수만큼 [패사암야[伯巳暗夜]] 얻음 (최대 3)")
BASE, LVL_CAP, HEAT_TURN, HEAT_MAX = 5, 3, 10, 20
_LINES = {}


def TEXT(ident):
    for p_ in ident["passives"]:
        for l_ in PSV_LINES:
            p_["desc_kr"] = p_["desc_kr"].replace(l_, "")


def _coin(skill, i):
    """코인 i 의 줄: [('cut'|'give', 크리티컬 줄)] 원문 순서대로."""
    k = (skill["id"], i)
    if k not in _LINES:
        ls = (skill["coins"][i].get("desc_kr") or ()) if i < len(skill.get("coins") or ()) else ()
        out = []
        for l_ in ls:
            crit = "크리티컬" in l_
            if re.search(r"\[주살【독】\]\s*\d+\s*감소", l_):
                out.append(("cut", crit))
            elif re.search(r"\[주살【독】\]\s*부여", l_):
                out.append(("give", crit))
        _LINES[k] = out
    return _LINES[k]


def setup(cx):
    cx.mem.update(v=0, lvl=0, heat_turn=0)


def turn_start(cx):
    cx.mem["lvl"] = 0
    cx.mem["heat_turn"] = 0
    _sync(cx)


def _sync(cx):
    v = cx.mem["v"]
    if v > 0:
        cx.tg.st[PS] = [v, 1]
    else:
        cx.tg.st.pop(PS, None)


def _heat(cx, n):
    m = cx.mem
    n = max(0, min(n, HEAT_TURN - m["heat_turn"], HEAT_MAX - cx.me.get(HEAT)))
    if n:
        m["heat_turn"] += n
        cx.me.add(HEAT, n)


def _cut(cx, by_buff):
    """[주살【독】] 1 감소. by_buff: 스킬 효과로 줄임 (정의의 레벨 감소·0 이면 파열 위력만큼 피해)."""
    t, m = cx.tg, cx.mem
    if m["v"] <= 0:
        return
    m["v"] -= 1
    _heat(cx, 1)
    if by_buff:
        if m["lvl"] < LVL_CAP:
            m["lvl"] += 1
            t.add("방어 레벨 감소" if cx.rnd.random() < 0.5 else "공격 레벨 감소", 1)
        if m["v"] == 0:
            cx.kw += t.get("Burst")
            cx.me.state["주살【독】 파열 피해"] = cx.me.state.get("주살【독】 파열 피해", 0.0) + t.get("Burst")   # 기프트 뱀 비늘 목도리(9311)가 읽음


def coin_hit(cx, skill, i, head, crit):
    if cx.me.state.pop("주살【독】 부여", 0) and cx.mem["v"] <= 0:   # 기프트 뱀 비늘 목도리(9311): 이 스킬 사용 때 메인 타겟에게 [주살【독】]
        cx.mem["v"] = BASE
    for kind, need_crit in _coin(skill, i):
        if need_crit and not crit:
            continue
        if kind == "give":
            if cx.mem["v"] <= 0:
                cx.mem["v"] = BASE
        else:
            _cut(cx, True)
    if crit and cx.tg.get("Burst"):   # 정의: 크리티컬 피해로 파열이 발동될 때 1 감소
        _cut(cx, False)
    _sync(cx)


def turn_end(cx):
    _heat(cx, min(3, cx.me.get("Breath", True)))
