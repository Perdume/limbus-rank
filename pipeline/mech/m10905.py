"""장미스패너 공방 대표 로쟈: S2 2코인 '재사용 시마다 부여 [진동] +2, 2회 재사용 시 진동 폭발', 패시브 '진동 폭발 시 다음 턴 신속·타격 피해량 증가'."""
NOTE = ("2026-12-07 로쟈 미반영 점검에서 더한 것. "
        "(1) S2 진동압착 2코인 '재사용 시마다 부여하는 진동 + 2', '이 코인이 2회 재사용된 경우, 진동 부여 후 진동 폭발': 공통 규칙은 +2 를 "
        "읽지 못했고, 폭발은 조건을 못 읽어 말없이 절반으로 냈다. 이번 스킬에서 이 코인이 앞서 적중한 횟수를 [진동압착 재사용] 장부로 두고 "
        "(스킬 사용 때 0, 2코인 적중마다 +1), TEXT 로 '자신의 [진동압착 재사용] 1당 진동 2 부여'와 "
        "'[진동압착 재사용]이 2 이상이면, 진동 폭발'로 고쳐 쓴다. +2 는 재사용마다 쌓인다고 본다 (1회 재사용 4, 2회 재사용 6, 가정). "
        "(2) 패시브 '[진동 폭발] 발동 시 다음 턴에 신속 1, 타격 피해량 증가 1을 얻음': 공통 규칙이 '발동 시 … 을 얻음' 꼴을 읽지 못해 "
        "'[진동 폭발] 시 다음 턴에 [신속] 1, [타격 피해량 증가] 1 얻음'으로 고쳐 쓴다")
S2 = 1090502
X = "진동압착 재사용"
SOURCES = {"me": {X}}
C2_OLD = ("재사용 시마다 부여하는 진동 + 2", "이 코인이 2회 재사용된 경우, 진동 부여 후 진동 폭발")
C2_NEW = (f"[적중시] 자신의 [{X}] 1당 진동 2 부여", f"[적중시] 자신의 [{X}]이 2 이상이면, 진동 폭발")
PSV_OLD = "[진동 폭발] 발동 시 다음 턴에 신속 1, 타격 피해량 증가 1을 얻음"
PSV_NEW = "[진동 폭발] 시 다음 턴에 [신속] 1, [타격 피해량 증가] 1 얻음"


def TEXT(ident):
    for s in ident.get("skills", []):
        if s["id"] == S2 and len(s.get("coins") or ()) >= 2:
            out = []
            for x in s["coins"][1].get("desc_kr", ()):
                for a, b in zip(C2_OLD, C2_NEW):
                    x = x.replace(a, b)
                out.append(x)
            s["coins"][1]["desc_kr"] = out
    for p in ident.get("passives", []):
        if PSV_OLD in (p.get("desc_kr") or ""):
            p["desc_kr"] = p["desc_kr"].replace(PSV_OLD, PSV_NEW)
    return ident


def skill_use(cx, skill):
    cx.me.st.pop(X, None)


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S2 and i == 1:
        v = cx.me.st.setdefault(X, [0, 1])
        v[0] += 1


def turn_end(cx):
    cx.me.st.pop(X, None)
