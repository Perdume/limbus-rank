"""흑수 - 사 그레고르: 대상의 [주살【독】] 장부 (정의 효과)와 패시브 '소모시켜 0 으로 만들었으면 [관통 피해량 증가]'."""
import re

NOTE = ("2026-12-07 그레고르 점검. [주살【독】] 정의: 기본값 5, 갱신되지 않음, 대상에게 크리티컬 피해를 받아 파열이 발동될 때 1 감소, "
        "버프 효과(스킬의 '[주살【독】] N 소모')로 감소할 때 [공격 레벨 감소] 1 또는 [방어 레벨 감소] 1 (턴당 최대 3회), 그때 수치가 0 이면 (파열 위력)만큼 피해. "
        "공통 규칙은 데이터 부여(BurstPoison 5)를 줄 때마다 쌓았고 (8번째 턴 평균 15), 스킬의 소모를 자기 장부에서 뺐으며, 정의 효과는 하나도 내지 않았다. "
        "패시브 '자신이 [주살【독】]을 소모시켜 수치를 0으로 만들었으면, 다음 턴에 [관통 피해량 증가] 1 얻음 (최대 2)' 은 '상시' 이벤트라 발동하지 않았다. "
        "스크립트가 대상 [주살【독】] 값을 직접 정한다 (코인 적중마다 장부를 덮어쓴다): 그 코인의 '[주살【독】] N 소모'(크리티컬 줄은 크리티컬일 때)를 먼저, "
        "'[주살【독】] 부여'는 없을 때만 5, 크리티컬이고 대상에 [파열]이 있으면 1 감소 (이때는 0 이 되어도 피해 없음). "
        "소모로 0 이 되면 대상 [파열] 위력만큼 피해(키워드 피해로 센다)와 다음 턴 [관통 피해량 증가] 1 (최대 2, 패시브 줄은 TEXT 로 뺀다). "
        "가정: 레벨 감소는 둘 중 하나를 반반으로 고르고 다음 턴이 아니라 이번 턴 효과로 준다 (정의에 시점이 없다)")
PS = "주살【독】"
SOURCES = {"tg": {PS}}
OWNS = {PS}   # 대상 값은 스크립트가 정한다: 엔진의 부여·대상 소모·정의 효과가 또 세지 않게
PSV_LINE = "자신이 [주살【독】]을 소모시켜 수치를 0으로 만들었으면, 다음 턴에 [관통 피해량 증가] 1 얻음 (최대 2)"
BASE, LVL_CAP, PIERCE_CAP = 5, 3, 2
_LINES = {}


def TEXT(ident):
    for p_ in ident["passives"]:
        p_["desc_kr"] = p_["desc_kr"].replace(PSV_LINE, "")


def _coin(skill, i):
    """코인 i 의 ([(소모량, 크리티컬 줄)], 부여 여부)."""
    k = (skill["id"], i)
    if k not in _LINES:
        ls = (skill["coins"][i].get("desc_kr") or ()) if i < len(skill.get("coins") or ()) else ()
        use = [(int(m.group(1)), "크리티컬" in l_) for l_ in ls for m in [re.search(r"\[주살【독】\]\s*(\d+)\s*소모", l_)] if m]
        give = any(re.search(r"\[주살【독】\]\s*부여", l_) for l_ in ls)
        _LINES[k] = (use, give)
    return _LINES[k]


def setup(cx):
    cx.mem.update(v=0, lvl=0)


def turn_start(cx):
    cx.mem["lvl"] = 0
    _sync(cx)


def _sync(cx):
    v = cx.mem["v"]
    if v > 0:
        cx.tg.st[PS] = [v, 1]
    else:
        cx.tg.st.pop(PS, None)


def coin_hit(cx, skill, i, head, crit):
    if cx.me.state.pop("주살【독】 부여", 0) and cx.mem["v"] <= 0:   # 기프트 뱀 비늘 목도리(9311): 이 스킬 사용 때 메인 타겟에게 [주살【독】]
        cx.mem["v"] = BASE
    t, m = cx.tg, cx.mem
    use, give = _coin(skill, i)
    for n, need_crit in use:
        if need_crit and not crit or m["v"] <= 0:
            continue
        m["v"] = max(0, m["v"] - n)
        if m["lvl"] < LVL_CAP:
            m["lvl"] += 1
            t.add("방어 레벨 감소" if cx.rnd.random() < 0.5 else "공격 레벨 감소", 1)
        if m["v"] == 0:
            cx.kw += t.get("Burst")
            cx.me.state["주살【독】 파열 피해"] = cx.me.state.get("주살【독】 파열 피해", 0.0) + t.get("Burst")   # 기프트 뱀 비늘 목도리(9311)가 읽음
            if cx.me.get("관통 피해량 증가", ) + cx.me.next.get("관통 피해량 증가", [0])[0] < PIERCE_CAP:
                cx.me.add("관통 피해량 증가", 1, nxt=True)
    if give and m["v"] <= 0:
        m["v"] = BASE
    if crit and t.get("Burst") and m["v"] > 0:
        m["v"] -= 1
    _sync(cx)
