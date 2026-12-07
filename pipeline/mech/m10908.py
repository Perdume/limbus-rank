"""남부 리우 협회 4과 부장 로쟈: S3 4코인 '대상의 [화상] 위력만큼 분노 속성 피해 (최대 30)'."""
NOTE = ("S3 일점돌파 4코인 '[적중시] 대상의 [화상] 위력만큼 분노 속성 피해를 줌.(최대 30) 대상의 [화상] 횟수 2 감소': "
        "공통 규칙은 뒤의 횟수 감소만 읽었다. TEXT 로 피해 문장을 지우고 여기서 직접 피해로 준다 (2026-12-07 로쟈 미반영 점검, "
        "남부 리우 협회 3과 이상 m10112 와 같은 꼴). [화상] 위력은 3코인 적중 뒤 값 (4코인 적중 이벤트가 횟수를 먼저 깎아 "
        "[화상]이 사라질 수 있어서), 3코인이 없으면 스킬 사용 때 값")
S3 = 1090803
OLD = "[적중시] 대상의 [화상] 위력만큼 분노 속성 피해를 줌.(최대 30) 대상의 [화상] 횟수 2 감소"
NEW = "[적중시] 대상의 [화상] 횟수 2 감소"
CAP = 30


def TEXT(ident):
    for s in ident.get("skills", []):
        if s["id"] == S3 and len(s.get("coins") or ()) >= 4:
            s["coins"][3]["desc_kr"] = [NEW if x == OLD else x for x in s["coins"][3].get("desc_kr", ())]
    return ident


def skill_use(cx, skill):
    if skill["id"] == S3:
        cx.mem["b"] = cx.tg.get("Combustion")


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] != S3:
        return
    if i < 3:
        cx.mem["b"] = cx.tg.get("Combustion")
    elif i == 3:
        return float(min(CAP, cx.mem.get("b", 0)))
