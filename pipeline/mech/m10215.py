"""거미집 약지 제자 파우스트: [작품명: 파시아] 획득, [구속 해제 - 창작 몰입] 스킬 교체·정의, 파시아 단계 효과 (2026-12-07 파우스트 점검)."""

NOTE = ("패시브 '소중한 작품 파시아'의 '[생체 재료] 위력이 2 이상이 되면 [작품명: 파시아] 얻음'은 상시 줄이라 시뮬이 한 번도 안 돌려 "
        "파시아도, 그 턴 종료에 얻는 [구속 해제 - 창작 몰입]도 없었다. 스킬 뒤에 [생체 재료] 위력이 2 이상이면 파시아 1 을 준다. "
        "[구속 해제 - 창작 몰입] 정의 (KR_Bufs SilverOpportunity): 속도 최솟값·최댓값 +2, 기본 스킬이 교체됨 (S1/S2/S3 -> 해방판 추가 스킬 1021505/06/07), "
        "자신보다 속도가 낮은 적에게 기본 공격 스킬 피해량 +10%. 교체는 기본 스킬마다 '[사용전] 자신에게 [구속 해제 - 창작 몰입]이 있으면 '…'으로 발동' "
        "줄을 더해 공통 변환 규칙으로 (해방판 S1 이름이 S1 과 같아 '(해방)'을 붙여 구분), 속도는 턴 시작에 +2, 피해량 +10% 는 해방판 스킬에 "
        "'자신의 속도가 대상보다 높으면, 피해량 +10%' 줄로. [아이언 메이든]은 해방 때 소멸. "
        "[작품명: 파시아] 정의 (FasciaPersonality, 생체 재료 위력 단계): 1~ 기본 위력 +1, 2~ 적에게 출혈이 있으면 피해량 +10%, "
        "3~ 출혈 위력·횟수 부여 값 +1, 4~ 기본 위력 +1. 파시아는 위력 2 에서 얻으므로 1·2 단계는 '[생체 재료]가 2 이상이면' 줄로 (출혈 유무 조건은 "
        "팀 출혈 공급이 늘 있다고 보고 뺌), 4 단계도 줄로, 3 단계는 출혈 주는 코인마다 +1 을 여기서. 합 가능 반격 스킬 몫은 시뮬이 수비를 안 써 넣지 않는다. "
        "옛 kit_review·운용법의 파시아 정의는 flow.py 가 읽은 이벤트판이라 틀렸다")
FASCIA, FREE, MAIDEN, BODY = "작품명: 파시아", "구속 해제 - 창작 몰입", "아이언 메이든", "생체 재료"
SOURCES = {"me": {FASCIA}}
OWNS = {FASCIA}
SWAP = {1021501: "도축 - 갈비뼈 (해방)", 1021502: "파시아 식사 시간이네요", 1021503: "억압당한 육체의 해방"}
FREE_SK = {1021505, 1021506, 1021507}
TIER = ["자신의 [생체 재료]가 2 이상이면, 기본 위력 +1", "자신의 [생체 재료]가 2 이상이면, 피해량 +10%",
        "자신의 [생체 재료]가 4 이상이면, 기본 위력 +1"]
FAST = "자신의 속도가 대상보다 높으면, 피해량 +10%"
# 출혈을 주는 코인 (스킬 id, 코인 번호 0부터): 위력이면 "pot", 횟수면 "cnt"
BLEED = {(1021501, 0): "cnt", (1021502, 0): "cnt", (1021503, 0): "pot", (1021503, 3): "cnt",
         (1021505, 0): "cnt", (1021506, 0): "cnt", (1021507, 0): "pot", (1021507, 3): "cnt"}


def TEXT(ident):
    for grp in ("skills", "extra_skills"):
        for s_ in ident.get(grp) or []:
            sid, add = s_["id"], []
            if sid in SWAP:
                add.append(f"[사용전] 자신에게 [{FREE}]이 있으면, '{SWAP[sid]}'으로 발동")
            if sid == 1021505:
                s_["name_kr"] = SWAP[1021501]
            if sid in FREE_SK:   # 파시아는 얻은 그 턴 끝에 해방으로 이어져 단계 효과는 해방판 기본 스킬에서만 쓰인다
                add += TIER + [FAST]
            if add:
                s_["desc_kr"] = "\n".join(add + [s_["desc_kr"]]).strip()


def turn_start(cx):
    if cx.me.get(FREE):
        cx.me.state["속도"] = cx.me.state.get("속도", 0) + 2


def _fascia(cx):
    if not cx.me.get(FASCIA) and cx.me.get(BODY) >= 2:
        cx.me.add(FASCIA, 1)


def coin_hit(cx, skill, i, head, crit):
    k = BLEED.get((skill.get("id"), i))
    if k and cx.me.get(FASCIA) and cx.me.get(BODY) >= 3:
        cx.tg.add("Laceration", 1 if k == "pot" else 0, 1 if k == "cnt" else 0)
    _fascia(cx)
    return 0.0


def attack_end(cx, skill):
    _fascia(cx)
    return 0.0


def turn_end(cx):
    _fascia(cx)
    if cx.me.get(FREE):
        cx.me.st.pop(MAIDEN, None)
