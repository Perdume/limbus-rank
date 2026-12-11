"""로보토미 E.G.O::엄숙한 애도 이상: 시작 탄환 20 ([산나비·죽은나비] 각각 10), S3 4코인 '대상의 모든 [나비]만큼 우울 피해'."""
NOTE = ("패시브 '죽어가는나비를본다.' '전투 시작 시 [산나비·죽은나비]를 각각 10씩 보유함': 시뮬은 탄환을 한 수치로 세고 데이터 시작 버프 "
        "(stack 10)만 넣어 10 으로 시작했다. 첫 스킬 사용 때 최댓값 20 (정의 '위력 + 횟수의 최댓값 20', [재장전]과 같은 값)까지 채운다. "
        "S3 이상으로 장례는 이상이오 4코인 '[적중시] 대상의 모든 [나비]만큼 우울 피해 (산나비와 죽은나비의 합)': 공통 규칙이 읽지 않아 "
        "TEXT 로 지우고 여기서 대상 [나비] 위력 + 횟수만큼 직접 피해로 준다 (2026-12-07 이상 미반영 점검). "
        "넣지 않음: 탄환이 모자라면 남은 코인 취소·[재장전], 정신력에 따른 산나비·죽은나비 비율, 탄환을 얻으면 다음 턴 [신속] 2")
B, BF = "산나비·죽은나비", "나비"
FULL = 20
S3 = 1011003


# 2026-12-11 Gemini v6 대조 (이상): 패시브 '죽어가는나비를본다.'의 "[나비]를 부여할 때, 해당 코인에서 소모한 [산나비·죽은나비]에 따라 부여."
# (산나비·죽은나비 종류를 고르는 설명)를 공통 규칙이 공격 종료마다 [나비] 1 부여로 읽었다. 스킬 코인의 '(소모한 [산나비·죽은나비])만큼 [나비] 부여'가
# 실제 부여라 이 문단(머리 줄과 '- 산나비/죽은나비를 소모했으면' 두 줄)을 지운다.
BF_RULE = ("[나비]를 부여할 때, 해당 코인에서 소모한", "산나비를 소모했으면, 소모한 값만큼", "죽은나비를 소모했으면, 소모한 값만큼")


def TEXT(ident):
    for s in ident.get("skills", []):
        if s["id"] == S3 and len(s.get("coins") or ()) >= 4:
            s["coins"][3]["desc_kr"] = [x for x in s["coins"][3].get("desc_kr", ()) if "모든 [나비]만큼" not in x]
    for p in ident.get("passives", []):
        d = p.get("desc_kr", "")
        if any(k in d for k in BF_RULE):
            p["desc_kr"] = "\n".join(x for x in d.split("\n") if not any(k in x for k in BF_RULE))
    return ident


def setup(cx):
    cx.mem["full"] = False


def skill_use(cx, skill):
    if not cx.mem["full"]:
        cx.mem["full"] = True
        have = cx.me.get(B)
        if have < FULL:
            cx.me.add(B, FULL - have)


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S3 and i == 3:
        st = cx.tg.st.get(BF)
        return float(st[0] + st[1]) if st else 0.0
