"""로보토미 E.G.O::엄숙한 애도 이상: 탄환 [산나비·죽은나비] 20발 (10/10), 특수 침잠 [나비] 정의 전체, S3 4코인 '대상의 모든 [나비]만큼 우울 피해'."""
import math
import random

NOTE = ("정의 (KR_BattleKeywords SinkingWhite·BulletLament·ReloadLament)를 스크립트가 맡는다. 2026-12-23 전에는 [나비]를 최대 15 짜리 수치 하나로만 쌓아 "
        "침잠 전환·피격 피해·정신력 회복·재장전 비용이 빠져 있었다. "
        "[나비]: 위력 = 산나비, 횟수 = 죽은나비 (각각 최대 15). 피격마다 공격자 정신력 (산나비/4) 회복 (최소 1), 죽은나비 1당 (침잠 위력/5) 우울 피해 (최대 30, 버림. "
        "정신력이 없는 대상은 절반: 시뮬 보스는 정신력 없는 적으로 봄). 턴 종료 시 죽은나비 0, 산나비만큼 침잠 부여, 산나비가 죽은나비로. "
        "피격 피해는 그 코인이 새로 주는 나비보다 먼저 센다 (가정). 팀원의 적중이 내는 몫(팀원 x 턴당 적중 코인 x 적중당 피해)은 팀 기여(cx.sup)로: "
        "먼저 치는 팀원은 턴 시작 장부로, 나중에 치는 팀원은 턴 종료 전환 직전 장부로. 팀원의 정신력 회복은 넣지 않음. "
        "[산나비·죽은나비]: 10/10 으로 시작, 소모는 두 종류를 무작위로, 얻을 때는 정신력 0 이상이면 산나비 30%·미만이면 70%. "
        "[재장전]: 정신력 ((30 - 보유)/2) 소모, 0 으로 만들고 20 을 다시 얻음 (종류마다 최소 1). S3 [공격 종료시], S2 완전 공명 4 이상. "
        "S2 [공격 종료시] 최대 공명 수만큼 (최대 6, 완전 공명이면 x2 최대 12) 얻음. "
        "넣지 않음: 탄환이 모자라면 남은 코인 취소·[재장전] (시뮬에서 코인의 0.8%), 탄환을 얻으면 다음 턴 [신속] 2")
B, BF = "산나비·죽은나비", "나비"
FULL, KIND_MAX = 20, 15
L2, L3 = 1011002, 1011003
OWNS = {B, BF}
SOURCES = {"me": {B}, "tg": {BF}}


# 2026-12-11 Gemini v6 대조 (이상): 패시브 '죽어가는나비를본다.'의 "[나비]를 부여할 때, 해당 코인에서 소모한 [산나비·죽은나비]에 따라 부여."
# (산나비·죽은나비 종류를 고르는 설명)를 공통 규칙이 공격 종료마다 [나비] 1 부여로 읽었다. 스킬 코인의 '(소모한 [산나비·죽은나비])만큼 [나비] 부여'가
# 실제 부여라 이 문단(머리 줄과 '- 산나비/죽은나비를 소모했으면' 두 줄)을 지운다.
BF_RULE = ("[나비]를 부여할 때, 해당 코인에서 소모한", "산나비를 소모했으면, 소모한 값만큼", "죽은나비를 소모했으면, 소모한 값만큼")


def TEXT(ident):
    for s in ident.get("skills", []):
        if s["id"] == L3 and len(s.get("coins") or ()) >= 4:
            s["coins"][3]["desc_kr"] = [x for x in s["coins"][3].get("desc_kr", ()) if "모든 [나비]만큼" not in x]
    for p in ident.get("passives", []):
        d = p.get("desc_kr", "")
        if any(k in d for k in BF_RULE):
            p["desc_kr"] = "\n".join(x for x in d.split("\n") if not any(k in x for k in BF_RULE))
    return ident


def _show(u, k, n):
    """장부에 합계만 적는다 (설명문 조건은 '모든 [나비]의 합', '보유한 [산나비·죽은나비]' 를 본다)."""
    if n:
        u.st[k] = [n, 1]
    else:
        u.st.pop(k, None)


def bullets(cx, living, departed):
    cx.mem["ammo"] = [living, departed]
    _show(cx.me, B, living + departed)


def butterfly(cx, living, departed):
    cx.mem["fly"] = [min(KIND_MAX, living), min(KIND_MAX, departed)]
    _show(cx.tg, BF, sum(cx.mem["fly"]))


def _gain(cx, n):
    p = 0.3 if cx.me.sp >= 0 else 0.7
    n = min(n, FULL - sum(cx.mem["ammo"]))
    w = sum(cx.mem["r"].random() < p for _ in range(n))
    bullets(cx, cx.mem["ammo"][0] + w, cx.mem["ammo"][1] + n - w)


def reload(cx):
    cx.me.sp = max(-45, cx.me.sp - (30 - sum(cx.mem["ammo"])) // 2)
    bullets(cx, 1, 1)
    _gain(cx, FULL - 2)


def setup(cx):
    m, me = cx.mem, cx.me
    m["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다
    m["used"] = [0, 0]
    bullets(cx, 10, 10)
    cx.tg.caps[BF] = 2 * KIND_MAX   # 장부의 위력 칸에 두 종류의 합을 적는다 (정의의 최댓값 15 는 종류마다: butterfly)
    butterfly(cx, 0, 0)
    spend0 = me.spend

    def spend(k, n=None, count=False):
        got = spend0(k, n, count)
        if k == B:   # 산나비와 죽은나비를 무작위로 소모
            left, m["used"] = m["ammo"], [0, 0]
            for _ in range(int(got)):
                j = 0 if m["r"].random() * sum(left) < left[0] else 1
                left[j] -= 1
                m["used"][j] += 1
        return got
    me.spend = spend


def _hit_dmg(cx):
    """나비가 붙은 대상이 한 번 맞을 때의 우울 피해."""
    return math.floor(min(30, cx.mem["fly"][1] * cx.tg.get("Sinking") / 5)) / 2


def turn_start(cx):
    cx.sup += cx.me.state["먼저 치는 팀원"] * cx.team["coins"] * _hit_dmg(cx)


def coin_hit(cx, skill, i, head, crit):
    m = cx.mem
    out = float(sum(m["fly"])) if skill["id"] == L3 and i == 3 else 0.0
    if sum(m["fly"]):
        cx.kw += _hit_dmg(cx)
        cx.me.sp = min(45, cx.me.sp + max(1, m["fly"][0] // 4))
    if sum(m["used"]):
        butterfly(cx, m["fly"][0] + m["used"][0], m["fly"][1] + m["used"][1])
        m["used"] = [0, 0]
    return out


def attack_end(cx, skill):
    st = cx.me.state
    if skill["id"] == L3 or (skill["id"] == L2 and st["완전 공명"] >= 4):
        reload(cx)
    elif skill["id"] == L2:
        _gain(cx, min(12, 2 * st["완전 공명"]) if st["완전 공명"] >= 2 and st["완전 공명"] >= st["공명"] else min(6, st["공명"]))


def turn_end(cx):
    cx.sup += (cx.team["n"] - cx.me.state["먼저 치는 팀원"]) * cx.team["coins"] * _hit_dmg(cx)
    w = cx.mem["fly"][0]
    if w:
        cx.tg.add("Sinking", w)
    butterfly(cx, 0, w)
