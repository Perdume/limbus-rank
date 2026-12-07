"""새벽 사무소 대표 그레고르: [새벽불] (정의의 적중 시 획득·화상 부여량 증가)."""
import re

NOTE = ("[새벽불] 정의: 최댓값 30, 턴당 최대 20 획득, 기본 공격 스킬 적중 시 (1 + 대상의 화상 위력 / 3)만큼 증가 (최대 3), "
        "10 이상이면 기본 스킬로 부여하는 화상 위력 +1, 20 이상이면 화상 횟수 +1. 공통 규칙은 정의문의 획득 줄을 읽지 않아 "
        "'[새벽불]이 20 이상이면' 줄들이 한 번도 채워지지 않았다. -> 코인 적중마다 정의대로 더하고 (턴당 20, 최대 30), "
        "화상 위력·횟수를 주는 코인이 적중하면 문턱에 따라 대상 [화상] 위력·횟수 +1 (소수점은 버림). "
        "패시브 '[새벽맞이]가 있을 때 적중시 [새벽불] 2'는 공통 규칙 이벤트가 그대로 낸다 (턴당 20 상한은 이 스크립트 몫에만 건다). "
        "턴 시작 시 수치 5당 자신의 [화상] 1, 그 뒤 10당 자신의 [화상] 횟수 1 ('자신과 대상이 보유한 [화상] 위력' 줄과 '새벽녘'의 자기 화상 문턱이 읽는다). "
        "자기 [화상]은 턴 종료에 횟수 1 감소 (공통 규칙은 자기 화상을 줄이지 않는다), 자기 화상 피해는 넣지 않는다 (패시브가 절반으로 줄이고 체력은 시뮬 밖). "
        "30 이면 S3 가 '새벽녘'으로 바뀌는 것은 공통 규칙의 [사용전] 변환이 낸다. "
        "2026-12-07 그레고르 점검: (1) S3 '- [새벽불]이 20 이상이면, [새벽맞이] 1 추가 부여' 는 주어가 없어 공통 규칙이 대상(적)에게 줬다 -> "
        "머리 줄과 같은 '다음 턴에 모든 아군에게' 로 고쳐 쓴다 (TEXT, 자신 몫). "
        "(2) [진동 - 작열]로 [진폭 변환]된 뒤의 진동 폭발: (진동 위력 + 화상 위력)/2 만큼 피해(키워드 피해로 센다)와 대상 [화상] 횟수 1 감소. "
        "변환된 진동은 대상 [진동]이 사라질 때까지 작열로 본다. 진동 폭발은 코인 줄의 '[진동 폭발]'과 S2 의 추가된 코인(기본 코인 수 넘는 코인 번호) 적중으로 센다. "
        "(3) S1·S2 '[새벽불]이 20 이상이면, 스킬의 N코인이 [파괴 불가 코인]으로 1개 추가됨': 공통 규칙에 코인 추가가 없어 한 번도 치지 않았다 -> "
        "사용 때 [새벽불] 20 이상이면 합에서 이긴 뒤 마지막 코인 다음에 그 코인 사본(위력 4)을 한 번 더 던져 친다. "
        "피해는 마지막 코인 피해 x (마지막 위력 + 앞면이면 4) / 마지막 위력 (같은 배율), 적중 효과는 사본 코인 줄 (S1 화상 1, S2 화상·진동 횟수 1, "
        "S2 는 진동 폭발과 진동 횟수 1 감소, 작열이면 위 (2)). 한계: 추가 코인이 합 위력에 더하는 몫과 합에서 졌을 때 파괴 불가로 치는 것은 넣지 않았다 (훅 밖)")
F, CAP, TURN_CAP = "새벽불", 30, 20
# 패시브 '[도주 장치] 부여'는 다른 인격(새벽 사무소 해결사 싱클레어)의 체력 조건이고 [도주 장치]는 생존·이탈 효과라 피해와 무관.
# 시뮬은 그 아군 체력을 보지 않으므로 '한 번도 안 채워짐'을 절반으로 돌리지 않는다
REAL = {"e|p|턴 시작|도주 장치|- 턴 시작 시 새벽 사무소 해결사 싱클레어의 체력이 50% 미만이면, [도주 장치] 부여 (전투당 1회)"}
SOURCES = {"me": {F}}
_GIVES = {}
S1, S2, S3 = 1121601, 1121602, 1121603
ADDED = {S1: 1, S2: 2}   # 추가되는 코인이 복사하는 원래 코인 (0부터)
EXTRA_OLD = "- [새벽불]이 20 이상이면, [새벽맞이] 1 추가 부여"
EXTRA_NEW = "- [새벽불]이 20 이상이면, 다음 턴에 모든 아군에게 [새벽맞이] 1 부여"
_BURSTS = {}


ADD_LINES = ("[사용시] [새벽불]이 20 이상이면, 스킬의 2코인이 [파괴 불가 코인]으로 1개 추가됨",
             "[사용시] [새벽불]이 20 이상이면, 다음 효과가 적용됨\n- 스킬의 3코인이 [파괴 불가 코인]으로 1개 추가됨\n- 추가된 코인의 적중 시 [진동 폭발]. [진동] 횟수 1 감소")


def TEXT(ident):
    for s_ in ident["skills"]:
        if s_["id"] == S3:
            s_["desc_kr"] = s_["desc_kr"].replace(EXTRA_OLD, EXTRA_NEW)
        if s_["id"] in ADDED:   # 코인 추가는 이 스크립트가 낸다 (공통 규칙이 '적중 시' 줄을 다시 읽지 않게 뺀다)
            for l_ in ADD_LINES:
                s_["desc_kr"] = s_["desc_kr"].replace(l_, "").strip("\n")


def _bursts(skill, i):
    """코인 i 의 진동 폭발 수와 [진동 - 작열] 진폭 변환 여부 (설명문에서 한 번만 센다)."""
    k = (skill["id"], i)
    if k not in _BURSTS:
        if i < len(skill.get("coins") or ()):
            ls = skill["coins"][i].get("desc_kr") or ()
            _BURSTS[k] = (sum(1 for l_ in ls if "진동 폭발" in l_), any("작열" in l_ and "진폭 변환" in l_ for l_ in ls))
        else:   # 추가된 코인: S2 '추가된 코인의 적중 시 [진동 폭발]'
            _BURSTS[k] = (1 if skill["id"] == S2 else 0, False)
    return _BURSTS[k]


def _gives(skill, i):
    k = (skill["id"], i)
    if k not in _GIVES:
        n_ = len(skill.get("coins") or ())
        j = i if i < n_ else ADDED.get(skill["id"], n_)   # 추가된 코인: 복사한 코인 줄
        d = " ".join(skill["coins"][j].get("desc_kr") or ()) if j < n_ else ""
        _GIVES[k] = (bool(re.search(r"\[화상\]\s*\d+\s*부여", d)), bool(re.search(r"\[화상\]\s*횟수\s*\d+\s*증가", d)))
    return _GIVES[k]


def turn_start(cx):
    cx.mem["got"] = 0
    if not cx.tg.get("Vibration"):
        cx.mem["scorch"] = False
    cx.mem["vibp"] = cx.tg.get("Vibration")
    u = cx.me
    have = u.get(F)
    if have >= 5:
        u.add("Combustion", have // 5, 0 if u.get("Combustion", True) else 1)
    if have >= 10:
        u.add("Combustion", 0, have // 10)


def turn_end(cx):
    cx.me.tick("Combustion")


def skill_use(cx, skill):
    cx.mem["add"] = skill["id"] in ADDED and cx.me.get(F) >= 20


def attack_end(cx, skill):
    """추가된 파괴 불가 코인 한 번: 마지막 코인 다음에 던져 친다."""
    if not cx.mem.pop("add", False) or not cx.mem.get("lp"):
        return 0.0
    u, t = cx.me, cx.tg
    j = ADDED[skill["id"]]
    head = cx.rnd.random() < max(0.05, min(0.95, 0.5 + u.sp / 100))
    power = cx.mem["lp"] + (skill["coins"][j]["power"] if head else 0)
    d = cx.mem["ld"] * max(0, power) / cx.mem["lp"]
    for l_ in skill["coins"][j].get("desc_kr") or ():   # 사본 코인의 단순 부여 줄
        for m in re.finditer(r"\[(화상|진동)\]\s*(?:(횟수)\s*)?(\d+)\s*(부여|증가)", l_):
            k_ = "Combustion" if m.group(1) == "화상" else "Vibration"
            if m.group(2):
                t.add(k_, 0, int(m.group(3)))
            else:
                t.add(k_, int(m.group(3)))
    d += coin_hit(cx, skill, len(skill["coins"]), head, False) or 0.0
    if skill["id"] == S2:   # '추가된 코인의 적중 시 [진동 폭발]. [진동] 횟수 1 감소' (작열 폭발은 coin_hit 가 냈다)
        t.tick("Vibration")
    return d


def coin_hit(cx, skill, i, head, crit):
    u, t = cx.me, cx.tg
    if i < len(skill.get("coins") or ()):   # 추가 코인 피해 배율용: 마지막으로 친 코인의 위력과 피해
        cx.mem["lp"], cx.mem["ld"] = u.state.get("스킬 위력", 0), u.state.get("_hit", 0.0)
    pot, cnt = _gives(skill, i)
    have = u.get(F)
    if pot and have >= 10:
        t.add("Combustion", 1)
    if cnt and have >= 20:
        t.add("Combustion", 0, 1)
    n = min(3, 1 + t.get("Combustion") // 3, TURN_CAP - cx.mem.get("got", 0), CAP - have)
    if n > 0:
        u.add(F, n)
        cx.mem["got"] = cx.mem.get("got", 0) + n
    nb, conv = _bursts(skill, i)
    if conv:
        cx.mem["scorch"] = True
    if nb and cx.mem.get("scorch") and (t.get("Vibration") or cx.mem.get("vibp")):
        for _ in range(nb):   # [진동 - 작열] 진동 폭발: (진동 위력 + 화상 위력)/2 피해, 화상 횟수 1 감소
            cx.kw += (max(t.get("Vibration"), cx.mem.get("vibp", 0)) + t.get("Combustion")) / 2
            t.tick("Combustion")
    cx.mem["vibp"] = t.get("Vibration")
