"""거미집의 검 료슈: [얽힘] 최솟값·최댓값, 패시브 '필연쇄' 선공, S3 공격 종료 [검흔[잔상]], [지혜성도]와 '공간참 - 연'·'공간참 - 잔'."""
import team as TM

from .extra_hit import hit, trigger

NOTE = ("[얽힘] (정적 데이터 SojiRyoshuEchoPast, maxStack 4): 정의 '최댓값 : {0} ({1} 증가)', 패시브 '재회' '[얽힘] 0 얻음, 편성된 거미집 소속 아군 인격"
        "(자신 포함) 3명당 [얽힘]의 최솟값, 최댓값이 1 증가 (최대 3)'. 기본 최솟값 0, 최댓값 1 로 본다 (3단계 다 오르면 4 = maxStack). "
        "공통 규칙은 상한을 몰라 '[잔영] 대상 기본 공격 시 [얽힘] 1 (턴당 1회)'로 8턴에 8 까지 쌓았다. "
        "스크립트가 [얽힘]을 맡는다 (OWNS): 시작 값 = 최솟값, [잔영] 있는 대상에게 기본 공격 스킬을 쓰면 턴당 1 (최댓값까지), "
        "'공간참 - 잔' 공격 종료 시 최솟값·최댓값 +1 (전투당 2회, maxStack 4) 하고 최솟값으로 초기화. "
        "가정: 거미집 덱으로 출전, 편성된 거미집 소속 인격 6명(자신 포함) -> 최솟값 2, 최댓값 3. 아군 사망 없음. "
        "패시브 '시공간 잔상 분열' 필연쇄: 턴 시작에 보스에게 [잔영]이 붙으므로 매 턴 기본 공격 스킬 전 '필연쇄'(데이터 기본 위력·코인)로 일방 공격 "
        "(합 없음, 크리티컬 피해량 +30%, [사용시] [호흡] 횟수 1, 적중 [검흔[잔상]] 2 + [얽힘](최대 4), [화상] 발동, 크리티컬 [참격 취약] 1). "
        "공통 규칙은 패시브가 부르는 추가 공격을 돌리지 않았다. 가정: 필연쇄 '[공격 종료시] 대상의 [잔영] 소멸'은 넣지 않는다 "
        "(뒤따르는 기본 스킬의 [잔영] 효과는 전투 시작 때 메인 타겟을 정할 때 정해진다고 본다). "
        "S3 '[공격 종료시] 적중 대상에게 [검흔[잔상]]을 ([얽힘] + 10)만큼 부여' (데이터 부여는 자리표시 -1 이라 시뮬이 건너뛰었다). "
        "[지혜성도] (정적 데이터 PhantomIncisionTotalID: 최댓값 70, 턴당 25): 자신이 부여한 [검흔[잔상]] 총합. 대상 [검흔[잔상]] 부여를 세어 쌓는다. "
        "패시브 '지혜성': [지혜성도] 50 이상이면 그 턴 끝에 '공간참 - 연'(합 불가, 데이터 위력, [사용시] [호흡] 5, [신(心) - 지혜성], 1코인 [화상] 5·[출혈] 2, "
        "2코인 [화상] 발동) 발동 (전투당 1회), 그 뒤 턴 종료 때 [지혜성도] 50 이상이면 다음 턴 기본 스킬이 '공간참 - 잔'으로 바뀐다 "
        "(TEXT 로 기본 스킬 셋에 '[사용전] 자신의 [공간참 변경]이 1 이상이면 공간참 - 잔으로 발동됨' 을 붙이고 표식은 스크립트가 준다). "
        "'공간참 - 잔'의 [지혜성도] 50 소모는 설명문 그대로. "
        "아군 사망 조건 문단(재회의 '거미집 소속 아군 인격이 사망한 상태면' 아래, 슬롯 증가, '사망한 아군 3명당 [잔영] 추가')은 TEXT 로 지운다. "
        "[검흔[잔상]]·[잔영]의 받는 피해량과 크리티컬 피해량 줄은 엔진 공통 수정 몫")
ENT, ZAN, MARK, WIS, SWAP = "얽힘", "잔영", "검흔[잔상]", "지혜성도", "공간참 변경"
SHIN = "신(心) - 지혜성[地慧星]"
BURN, BLEED, BREATH = "Combustion", "Laceration", "Breath"
S1, S2, S3, PIL, YEON, JAN = 1041501, 1041502, 1041503, 1041506, 1041508, 1041507
BASE = {S1, S2, S3, JAN}            # 기본 공격 스킬 (공간참 - 잔은 바뀐 기본 스킬)
# 가정: 편성된 거미집 소속 인격 수 (자신 포함). 2026-12-12 전에는 거미집 덱 6명. 이제 소속 아군 가정 모드로 (pipeline/team.py:
# 쓸만한 아군 = 거미집 인격이 종합 A 이상인 다른 수감자, 최대 5명. 혼자 = 자신 1명 -> 단계 0)
SPIDER = 1 + TM.allies(10415, "거미집", 5)
STEP = min(3, SPIDER // 3)
ENT_MIN0, ENT_MAX0, ENT_HARD = 0 + STEP, 1 + STEP, 4
JAN_UP = 2                          # '공간참 - 잔' 최솟값·최댓값 증가 전투당 횟수
WIS_MAX, WIS_TURN, WIS_NEED = 70, 25, 50
PIL_CRIT = 0.3
OWNS = {ENT}
SOURCES = {"me": {ENT, WIS, SWAP}}
REAL = set()
_SK = {}                            # 스킬 id -> (기본 위력, [코인 위력], 공격 레벨 보정)
SWAP_LINE = "[사용전] 자신의 [공간참 변경]이 1 이상이면, ‘공간참 - 잔 [空間斬 - 殘]’으로 발동됨"
S3_END = "[공격 종료시] 이 스킬의 적중 대상에게 [검흔[잔상]]을 (자신의 [얽힘] + 10)만큼 무작위로 나눠서 부여"
DROP_FROM = "거미집 소속 아군 인격이 사망한 상태면, 아래 효과 적용"
DROP_LINES = ("전투에 첫 등장 시, [얽힘] 0", "[얽힘]의 최솟값, 최댓값이 1 증가 (최대 3)", "사망한 아군 거미집 소속 인격 3명당",
              "대기 해제 또는 복귀할 인격이 없으면", "이 효과로 인해 해당 전투의 최대 슬롯 수를", "일부 콘텐츠의 슬롯 증가 제한",
              "· [얽힘] 1 얻음 (턴당 1회)")


def TEXT(ident):
    for s in ident["skills"] + ident.get("extra_skills", []):
        _SK[s["id"]] = (s["base_power"], [c["power"] for c in s["coins"]], s.get("offense_correction") or 0)
        if s["id"] in (S1, S2, S3):
            d = "\n".join(x for x in s["desc_kr"].split("\n") if x.strip() != S3_END)
            s["desc_kr"] = SWAP_LINE + "\n" + d
    for p in ident["passives"]:
        out, skip = [], False
        for x in p["desc_kr"].split("\n"):
            if DROP_FROM in x:
                skip = True   # 이 문단 끝(빈 줄)까지
                continue
            if skip:
                if not x.strip():
                    skip = False
                continue
            if any(k in x for k in DROP_LINES):
                continue
            out.append(x)
        p["desc_kr"] = "\n".join(out)
    return ident


def _set_ent(cx, v):
    v = max(cx.mem["lo"], min(cx.mem["hi"], v))
    if v:
        cx.me.st[ENT] = [v, 1]
    else:
        cx.me.st.pop(ENT, None)


def setup(cx):
    cx.mem.update(lo=ENT_MIN0, hi=ENT_MAX0, up=0, yeon=False, wis_turn=0)
    _set_ent(cx, ENT_MIN0)
    tg, me = cx.tg, cx.me
    o_add = tg.add

    def add(k, pot=0, cnt=0, nxt=False):
        if k == MARK and pot > 0:   # 자신이 부여한 [검흔[잔상]] -> [지혜성도] (턴당 25, 최댓값 70)
            g = min(pot, WIS_TURN - cx.mem["wis_turn"], WIS_MAX - me.get(WIS))
            if g > 0:
                cx.mem["wis_turn"] += g
                me.add(WIS, g)
        return o_add(k, pot, cnt, nxt)
    tg.add = add


def turn_start(cx):
    cx.mem["wis_turn"] = 0
    cx.mem["ent_turn"] = False
    cx.mem["pil_turn"] = False
    cx.me.st.pop(SWAP, None) if cx.mem.pop("swap_used", False) else None


def _pilyeon(cx):
    """'필연쇄' 일방 공격."""
    b, cs, lv = _SK.get(PIL, (10, [4], 0))
    cx.me.add(BREATH, 0, 1)   # [사용시] 자신의 [호흡] 횟수 1 증가

    def on_coin(i, head, crit):
        cx.tg.add(MARK, 2 + min(4, cx.me.get(ENT)))
        trigger(cx, BURN)
        if crit:
            cx.tg.add("참격 취약", 1)
    return hit(cx, b, cs, lvl=lv, crit_dmg=PIL_CRIT, on_coin=on_coin)


def skill_use(cx, skill):
    sid = skill["id"]
    if sid not in BASE or not cx.tg.get(ZAN):
        return None
    if sid == JAN:
        cx.mem["swap_used"] = True
    if not cx.mem["ent_turn"]:
        cx.mem["ent_turn"] = True
        _set_ent(cx, cx.me.get(ENT) + 1)
    if not cx.mem["pil_turn"]:
        cx.mem["pil_turn"] = True
        return _pilyeon(cx)
    return None


def attack_end(cx, skill):
    sid = skill["id"]
    if sid == S3:
        cx.tg.add(MARK, cx.me.get(ENT) + 10)
    elif sid == JAN:
        if cx.mem["up"] < JAN_UP:
            cx.mem["up"] += 1
            cx.mem["lo"] = min(ENT_HARD, cx.mem["lo"] + 1)
            cx.mem["hi"] = min(ENT_HARD, cx.mem["hi"] + 1)
        _set_ent(cx, cx.mem["lo"])


def _yeon(cx):
    """'공간참 - 연' 일방 공격 (턴의 마지막 순서, 전투당 1회)."""
    b, cs, lv = _SK.get(YEON, (14, [3, 3], 0))
    cx.me.add(BREATH, 5)
    cx.me.add(SHIN, 1)

    def on_coin(i, head, crit):
        if i == 0:
            cx.tg.add(BURN, 5)
            cx.tg.add(BLEED, 2)
        elif i == 1:
            trigger(cx, BURN)
    return hit(cx, b, cs, lvl=lv, on_coin=on_coin)


def turn_end(cx):
    d = 0.0
    if not cx.mem["yeon"] and cx.me.get(WIS) >= WIS_NEED:
        cx.mem["yeon"] = True
        d = _yeon(cx)
    if cx.mem["yeon"] and cx.me.get(WIS) >= WIS_NEED:
        cx.me.add(SWAP, 1, 0, True)   # 다음 턴 기본 스킬 하나를 '공간참 - 잔'으로
    return d
