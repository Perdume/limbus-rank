"""어금니 보트 센터 해결사 싱클레어: S3 1코인 진동 넘기기·자기 진동 폭발 타격, 패시브 진동 부여 +1 (2026-12-07 인격별 점검)."""
NOTE = ("S3 '도박수' 1코인: '자신의 진동 횟수가 10 이상이면, 진동 횟수를 전부 소모하여 대상에게 동일한 값의 진동 횟수 부여'는 소모만 읽히고 "
        "대상 부여가 빠졌다. '10 미만이면, 진동 10을 얻고, 자신에게 진동 폭발 발생 / 대상에게 진동 폭발 피해만큼 타격 피해를 입힘'은 대상의 진동 폭발로 "
        "읽히고 타격 피해 줄은 빠졌다. TEXT 로 이 코인 줄을 빼고 스크립트가 원문대로 한다 (자신의 진동 폭발 피해 = 자신의 진동 위력, 그만큼 직접 피해; "
        "자기 흐트러짐 손상은 범위 밖). 패시브 '불안정한 출력' 첫 줄 '자신의 진동 횟수가 10 이상일 때 공격 적중 시 앞면이 나온 경우, 코인 효과로 적에게 "
        "부여하는 진동과 진동 횟수 +1'은 읽히지 않았다. 앞면 적중에 대상 [진동]이 늘었으면 위력·횟수 +1. 둘째 줄(체력이 가장 높은 아군)은 팀 효과")
VIB = "Vibration"
S3 = 1100703


def TEXT(ident):
    for s_ in ident["skills"]:
        if s_["id"] == S3:
            s_["coins"][0]["desc_kr"] = []
    for p in ident["passives"]:
        p["desc_kr"] = "\n".join(l_ for l_ in p["desc_kr"].split("\n") if not l_.startswith("자신의 진동 횟수가 10 이상일 때"))
    return ident


def _tv(cx):
    v = cx.tg.st.get(VIB)
    return (v[0], v[1]) if v else (0, 0)


def skill_use(cx, skill):
    cx.mem["snap"] = _tv(cx)


def coin_hit(cx, skill, i, head, crit):
    me, tg = cx.me, cx.tg
    x = 0.0
    if skill["id"] == S3 and i == 0:
        c = me.get(VIB, True)
        if c >= 10:
            me.spend(VIB)
            tg.add(VIB, 0, c)
        else:
            me.add(VIB, 10)
            x = float(me.get(VIB))   # 자신에게 진동 폭발: 그 피해(진동 위력)만큼 대상에게 타격 피해
    p0, c0 = cx.mem.get("snap", (0, 0))
    p1, c1 = _tv(cx)
    if head and me.get(VIB, True) >= 10 and (p1 > p0 or c1 > c0):
        tg.add(VIB, 1, 1)
    cx.mem["snap"] = _tv(cx)
    return x
