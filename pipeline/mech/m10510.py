"""남부 디에치 협회 4과 부장 뫼르소: [버림]으로 정해지는 [탐구한 지식], [지식 단련] 공급·감소, 패시브 '자율 학습 지시'."""
import json
import os
import random

import team as TM

NOTE = ("2026-12-07 뫼르소 점검에서 추가. 공통 규칙은 [버림]을 몰라 [탐구한 지식]이 시작값 1 에 머물고 (스킬 3 의 [지식 단련] 더하기만 돌았다), "
        "[지식 단련]은 스킬 1 합 승리로만 얻었다. "
        "[탐구한 지식] 정의: 마지막으로 버린 스킬의 등급 (기본값 1). [버림]: 명령 페이즈의 선택 가능한 스킬 중에서 제거 -> 홍루 스크립트(m10608)와 같은 손패 규칙: "
        "쓰는 스킬은 빠지고 슬롯에 남은 한 장만 버림 대상. 스킬 1 '[사용시] 등급이 가장 낮은 스킬 1개를 [버림]': 스킬 1 을 쓸 때 남은 장은 늘 스킬 1 -> 1. "
        "스킬 2 '가장 낮은 2개': 남은 한 장 (스킬 2 일 확률 P_S2_ALT2 = 3.3%, 나머지 스킬 1). 버림은 [사용시] 맨 앞이라 같은 스킬의 '([탐구한 지식] - 1)만큼' 이 버린 뒤 값을 읽는다. "
        "[지식 단련] 정의: [탐구한 지식] 2 이상에서 스킬을 버릴 때 한 턴짜리 [합 위력 증가] 1 (턴당 1회), 공격 스킬로 체력 피해를 받을 때마다 1 감소 "
        "(피격한 턴마다 1 로 근사), 흐트러지면 소멸. "
        "스킬 2 '[전투 시작시] 무작위 아군 둘과 자신에게 [탐구한 지식]만큼 [지식 단련] 부여' ('아군' 이 든 줄이라 공통 규칙이 버림): 스킬 2 를 쓰는 턴에 자신 몫만. "
        "스킬 3 '[공격 종료시] [탐구한 지식]이 4 이상이면 1로 초기화', 3코인 '[침잠] 위력과 횟수를 합하여 [탐구한 지식]만큼 무작위로 부여' (한 단위씩 반반). "
        "패시브 '자율 학습 지시': 자신을 제외한 아군이 스킬을 버릴 때마다 자신에게 [지식 단련] 1 (턴당 3회), 턴 종료 시 버린 아군 수만큼 다음 턴 관통·타격 피해량 증가 (최대 3). "
        "가정: 편성은 디에치 협회 덱 (다른 디에치 인격 이상 10108·홍루 10608·로쟈 10907, 소속 덱 가정과 같은 생각, m10608 과 같은 아군 모형). "
        "아군은 턴마다 덱 가중치로 두 장 중 하나를 쓰고, 쓴 스킬에 [사용시] 버림 스크립트가 있으면 버린다. "
        "넣지 않은 것: 버림으로 손패가 빨리 도는 이득(시뮬 손패는 스크립트가 못 건드림), 보호막(생존), 아군에게 주는 [지식 단련], 처치 시 3 으로 초기화")
KE, KT = "탐구한 지식", "지식 단련"
KT_MAX = 6
S1, S2, S3 = 1051001, 1051002, 1051003
P_S2_ALT2 = 0.033   # 손패 규칙(덱 S1 3·S2 2·S3 1, 두 장 중 높은 등급 사용)에서 S2 를 쓸 때 남은 장이 S2 인 비율 (m10608 과 같은 덱)
SOURCES = {"me": {KE, KT}}
_ALLY = []
_DROP = ("[전투 시작시] 무작위 아군 둘과 자신에게", "[공격 종료시] [탐구한 지식]이 4 이상이면", "[침잠] 위력과 [침잠] 횟수를 합하여",
         "자신을 제외한 아군이 스킬을 버릴 때마다", "턴 종료 시, 자신을 제외하고 스킬을 버린 아군의 수만큼")


def _cut(text):
    return "\n".join(l for l in text.split("\n") if not any(d in l for d in _DROP))


def TEXT(ident):
    for s in ident["skills"]:
        s["desc_kr"] = _cut(s["desc_kr"])
        for c in s.get("coins", []):
            c["desc_kr"] = [_cut(x) for x in c.get("desc_kr", [])]
    for p in ident.get("passives", []):
        p["desc_kr"] = _cut(p["desc_kr"])
    return ident


_LOADED = []   # 2026-12-12: 아군이 0명이어도 한 번만 읽게 (빈 _ALLY 로 매 턴 identities.json 을 다시 읽어 시뮬이 12초 걸렸다)


def _allies():
    if not _LOADED:
        _LOADED.append(1)
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
                ids = json.load(f)
        except (OSError, ValueError):
            ids = []
        me = next((i for i in ids if i["id"] == 10510), None)
        for i in ids:
            if not me or i["sinner_id"] == me["sinner_id"] or "DIECI" not in (i.get("associations") or ()):
                continue
            if not TM.keep(i["id"]):   # 2026-12-12: 소속 아군 가정 모드 (pipeline/team.py: 쓸만한 아군 = 종합 A 이상, 혼자 = 없음)
                continue
            sk = [s for s in i["skills"] if (s.get("deck_count") or 0) > 0]
            disc = {s["tier"] for s in sk if any(x.startswith("Discard") for x in s.get("skill_scripts") or ())}
            if disc:
                _ALLY.append(([s["tier"] for s in sk for _ in range(s["deck_count"])],
                              (i["speed_min"], max(i["speed_min"], i.get("speed_max") or i["speed_min"])), disc))
    return _ALLY


def _set(u, n):
    u.st[KE] = [n, 1]


def _train(cx, n=1):
    u = cx.me
    n = min(n, KT_MAX - u.get(KT))
    if n > 0:
        u.add(KT, n)


def _self_discard(cx, tier):
    u = cx.me
    if u.get(KT) and u.get(KE) >= 2 and not cx.mem["kt_clash"]:   # [지식 단련] 정의: [탐구한 지식] 2 이상에서 버릴 때 합 위력 증가 1 (턴당 1회)
        u.add("합 위력 증가", 1)
        cx.mem["kt_clash"] = True
    _set(u, tier)


def setup(cx):
    _allies()
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다
    cx.mem["late"] = 0


def turn_start(cx):
    u, m = cx.me, cx.mem
    r = m["r"]
    m["kt_clash"] = False
    m["pas"] = 0   # 패시브 [지식 단련] 1 (턴당 3회)
    if u.stg:   # [지식 단련] 정의: 흐트러지면 소멸
        u.st.pop(KT, None)
    m["ke0"] = u.get(KE)
    early, late = 0, 0
    sp = u.state.get("속도", 5)
    for deck, (lo, hi), disc in _ALLY:
        used = r.sample(deck, 2)[0] if len(deck) > 1 else deck[0]
        if used not in disc:
            continue
        a = r.randint(lo, hi)
        if a > sp or (a == sp and r.random() < 0.5):
            early += 1
        else:
            late += 1
    m["late"], m["n_disc"] = late, early + late
    for _ in range(early):   # 나보다 먼저 움직인 아군의 버림
        if m["pas"] < 3:
            _train(cx)
            m["pas"] += 1


def skill_use(cx, skill):
    u, m = cx.me, cx.mem
    sid = skill["id"]
    if sid == S2:
        _train(cx, m["ke0"])   # [전투 시작시] 자신에게 [탐구한 지식]만큼 [지식 단련]
        _self_discard(cx, 2 if m["r"].random() < P_S2_ALT2 else 1)
    elif sid == S1:
        _self_discard(cx, 1)


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S3 and i == 2:   # 3코인: [침잠] 위력과 횟수를 합하여 [탐구한 지식]만큼 무작위로
        k = cx.me.get(KE)
        p = sum(1 for _ in range(k) if cx.mem["r"].random() < 0.5)
        cx.tg.add("Sinking", p, k - p)


def attack_end(cx, skill):
    if skill["id"] == S3 and cx.me.get(KE) >= 4:
        _set(cx.me, 1)


def turn_end(cx):
    u, m = cx.me, cx.mem
    for _ in range(m.get("late", 0)):   # 나보다 늦게 움직인 아군의 버림
        if m["pas"] < 3:
            _train(cx)
            m["pas"] += 1
    if cx.hurt and u.get(KT):   # 공격 스킬로 체력 피해를 받으면 1 감소 (피격한 턴마다 1 로 근사)
        u.add(KT, -1)
    n = min(3, m.get("n_disc", 0))
    if n:   # 다음 턴에 관통·타격 피해량 증가
        u.add("관통 피해량 증가", n, nxt=True)
        u.add("타격 피해량 증가", n, nxt=True)
