"""로보토미 E.G.O::잔향・외로움 료슈: [꽃잎]·[잔향] 정의, '황홀한 종말'·'멈추지 않는 이야기'·흐트러진 대상 '탕. 탕.' 추가 공격, '[침잠]만큼 우울 피해'."""
from .extra_hit import hit

NOTE = ("패시브 '시들지 않는 꽃' '적에게 부여되는 [잔향]만큼 [꽃잎] 얻음': 공통 규칙은 '상시' 로 읽어 한 번도 안 냈다. 대상 [잔향] 부여를 세어 [꽃잎]을 준다. "
        "[꽃잎] 정의 '턴당 최대 15까지 얻을 수 있음'을 모든 [꽃잎] 획득에 건다 (최댓값 30, '10당 공격 레벨 +1' 은 공통 규칙). "
        "'자신의 공격 스킬 종료시 [꽃잎] 30 이상이면 황홀한 종말 발동': 공통 규칙은 패시브가 부르는 추가 공격을 돌리지 않았다. "
        "공격 종료 훅이 '황홀한 종말'(데이터 위력, 합 불가, 공격 가중치 3 이 대상 수보다 높은 만큼 피해량 +30%, [사용시] 대상 [잔향] 5당 최종 위력 +1 (최대 6), "
        "1코인 [잔향] 5·[침잠] 3·[진동] 3, 진동 폭발, 대상 [침잠]만큼 우울 피해)으로 일방 공격하고 [꽃잎]을 지운다. "
        "패시브 '채워지지 않는 공허' '자신의 공격 종료시 [탄환 - 고독]이 0이면 멈추지 않는 이야기로 일방공격하고 정신력 10 소모하여 [재장전]': "
        "공통 규칙은 재장전만 절반으로 넣었다. 공격 종료 훅이 '멈추지 않는 이야기'(1코인 [침잠] 횟수 1, 2·3코인 [진동] 2, 코인마다 다음 턴 [고독] 2, "
        "이미 [고독]이 있으면 대신 진동 폭발)로 치고 정신력 10 을 쓰고 탄환 6 으로 채운다. "
        "'[탄환 - 고독]이 1 이상일 때 자신 또는 아군의 공격 종료시 적이 흐트러짐 상태면 탕. 탕.으로 일방공격 (턴당 1회)': 턴 시작에 보스가 흐트러져 있으면 "
        "턴 끝에 '탕. 탕.'(탄환 2, 1코인 [침잠] 횟수 2, 2코인 [진동] 3)으로 친다 (흐트러진 보스 받는 피해 x2 가정). "
        "S3 3코인·황홀한 종말 '대상의 [침잠]만큼 우울 피해': 공통 규칙이 읽지 못해 TEXT 로 지우고 키워드 피해로 더한다. "
        "[잔향] 정의: 대상이 [침잠] 피해를 받으면 1 증가, 30 이 되면 [진동] 2 를 얻고 진동 폭발, 자신의 [침잠]만큼 우울 피해, [잔향] 소멸, 그 턴 동안 [잔향]을 얻을 수 없음. "
        "추가 공격은 extra_hit 근사(합 없음, 기프트·흐트러짐 내성 배율 없음). 진동 폭발의 흐트러짐 문턱 올림은 스크립트 공격에선 넣지 않는다. "
        "'흐트러진 대상에게 피해량 +([잔향])%' 는 TEXT 로 기본 공격 스킬 줄에 옮김 (2026-12-11). [고독] 정의 효과(턴 종료 [침잠] 횟수 2 증가)는 넣지 않는다")
PET, ECHO, AMMO, LONE = "꽃잎", "잔향", "탄환 - 고독", "고독"
SINK, VIB = "Sinking", "Vibration"
S1, S3, STORY, END = 1041401, 1041403, 1041405, 1041406
PET_TURN, PET_FULL, ECHO_MAX, AMMO_MAX = 15, 30, 30, 6
SINK_DMG = "대상의 [침잠]만큼 우울 피해"
DROP = ("적에게 부여되는 [잔향]만큼 [꽃잎] 얻음", "자신의 [꽃잎]이 30 이상이면, [잔향]이 가장 높은 대상에게",
        "[탄환 - 고독]이 1 이상일 때, 자신 또는 아군의 공격 종료시", "-40미만이거나 흐트러짐 상태면 '탕. 탕.'",
        "자신의 공격 종료시 [탄환 - 고독]이 0이면")
SOURCES = {"me": {PET}}
# 패시브 '흐트러진 대상에게 가하는 피해량 +(대상의 [잔향])%' (2026-12-11 Gemini 대조): 엔진 공통 몫으로 남겼으나 아무도 읽지 않아 0 이었다.
# 엔진 패시브 계산식 규칙은 '흐트러진 대상에게' 를 조건으로 못 읽어 넣지 않으므로, 기본 공격 스킬 줄로 옮겨 조건 판정이 되는 꼴로 쓴다.
STG_OLD = "흐트러진 대상에게 가하는 피해량 +(대상의 [잔향])%"
STG_NEW = "대상이 흐트러짐 상태면, 피해량 +(대상의 [잔향])%"
BASE_ATK = {1041401, 1041402, 1041403}
_SK = {}


def TEXT(ident):
    for s in ident["skills"] + ident.get("extra_skills", []):
        _SK[s["id"]] = (s["base_power"], [c["power"] for c in s["coins"]], s.get("offense_correction") or 0, s.get("atk_weight") or 1)
        for c in s["coins"]:
            c["desc_kr"] = [x for x in c["desc_kr"] if SINK_DMG not in x]
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(x for x in p["desc_kr"].split("\n") if not any(d in x for d in DROP) and x.strip() != STG_OLD)
    for s in ident["skills"]:
        if s["id"] in BASE_ATK and STG_NEW not in s["desc_kr"]:
            s["desc_kr"] = (s["desc_kr"] + "\n" if s["desc_kr"] else "") + STG_NEW
    return ident


def setup(cx):
    me, tg = cx.me, cx.tg
    o_me, o_tg = me.add, tg.add
    cx.mem.update(pet=0, echo_block=False, tangtang=False)

    def me_add(k, pot=0, cnt=0, nxt=False):
        if k == PET and pot > 0 and not nxt:   # 턴당 최대 15
            pot = min(pot, PET_TURN - cx.mem["pet"])
            if pot <= 0:
                return None
            cx.mem["pet"] += pot
        return o_me(k, pot, cnt, nxt)

    def tg_add(k, pot=0, cnt=0, nxt=False):
        if k == ECHO and pot > 0:
            if cx.mem["echo_block"]:
                return None
            r = o_tg(k, pot, cnt, nxt)
            me.add(PET, pot)   # 적에게 부여되는 [잔향]만큼 [꽃잎]
            _echo_full(cx)
            return r
        return o_tg(k, pot, cnt, nxt)
    me.add, tg.add = me_add, tg_add


def _echo_full(cx):
    tg = cx.tg
    if tg.get(ECHO) >= ECHO_MAX:   # 최대면 진동 2, 진동 폭발, 자신의 [침잠]만큼 우울 피해, 잔향 소멸, 이번 턴 못 얻음
        tg.add(VIB, 2)
        cx.me.add(PET, 2)   # 패시브: 진동 폭발 발생 시 꽃잎 2
        cx.kw += tg.get(SINK)
        tg.st.pop(ECHO, None)
        cx.mem["echo_block"] = True


def _sink(cx):
    """스크립트 공격의 [침잠] 피해 뒤: 꽃잎 1 (패시브), [잔향] 1 (정의)."""
    cx.me.add(PET, 1)
    if not cx.mem["echo_block"]:
        v = cx.tg.st.setdefault(ECHO, [0, 1])
        v[0] = min(ECHO_MAX, v[0] + 1)
        _echo_full(cx)


def turn_start(cx):
    cx.mem.update(pet=0, echo_block=False, tangtang=False, stg=bool(cx.tg.state.get("흐트러짐")))


def coin_hit(cx, skill, i, head, crit):
    tg = cx.tg
    if skill["id"] == S3 and i == 2:
        cx.kw += tg.get(SINK)   # 대상의 [침잠]만큼 우울 피해
    if tg.get(SINK) and not cx.mem["echo_block"]:   # 곧 [침잠] 피해 -> [잔향] 1
        v = tg.st.setdefault(ECHO, [0, 1])
        v[0] = min(ECHO_MAX, v[0] + 1)
        _echo_full(cx)
    return None


def _ending(cx):
    b, cs, lv, w = _SK.get(END, (12, [7], 5, 3))
    fin = min(6, cx.tg.get(ECHO) // 5)

    def on_coin(i, head, crit):
        tg = cx.tg
        tg.add(ECHO, 5)
        tg.add(SINK, 3)
        tg.add(VIB, 3)
        cx.kw += tg.get(SINK)
    d = hit(cx, b, cs, atk="관통", lvl=lv, dmg=0.3 * max(0, w - 1), final=fin, on_coin=on_coin, on_sink=lambda: _sink(cx))
    cx.me.st.pop(PET, None)
    return d


def _story(cx):
    b, cs, lv, w = _SK.get(STORY, (9, [1, 1, 1], 3, 3))

    def on_coin(i, head, crit):
        tg = cx.tg
        if i == 0:
            tg.add(SINK, 0, 1)
        else:
            tg.add(VIB, 2)
        if tg.get(LONE) or tg.next.get(LONE):   # 이미 [고독]이 있으면 대신 진동 폭발
            cx.me.add(PET, 2)
            if tg.get(VIB):
                tg.tick(VIB)
        else:
            tg.add(LONE, 2, 0, True)
    d = hit(cx, b, cs, atk="관통", lvl=lv, on_coin=on_coin, on_sink=lambda: _sink(cx))
    cx.me.sp -= 10
    cx.me.st[AMMO] = [AMMO_MAX, 1]
    return d


def _tangtang(cx):
    b, cs, lv, w = _SK.get(S1, (4, [4, 4], 2, 1))

    def on_coin(i, head, crit):
        tg = cx.tg
        if cx.me.get(AMMO):
            cx.me.spend(AMMO, 1)
        if i == 0:
            tg.add(SINK, 0, 2)
        else:
            tg.add(VIB, 3)
    return hit(cx, b, cs, atk="관통", lvl=lv, on_coin=on_coin, mul=2.0, on_sink=lambda: _sink(cx))


def attack_end(cx, skill):
    if skill["id"] in (STORY, END):
        return None
    d = 0.0
    if cx.me.get(PET) >= PET_FULL:
        d += _ending(cx)
    if not cx.me.get(AMMO):
        d += _story(cx)
    return d


def turn_end(cx):
    if cx.mem["stg"] and not cx.mem["tangtang"] and cx.me.get(AMMO) >= 1:
        cx.mem["tangtang"] = True
        return _tangtang(cx)
    return None
