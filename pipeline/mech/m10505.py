"""장미스패너 공방 해결사 뫼르소: 패시브 '만성 피로' 첫 줄 '대상의 진동이 5 이상이면 대상의 합 위력 -1'."""
NOTE = ("2026-12-07 뫼르소 점검에서 추가. 패시브 '만성 피로' 첫 줄은 괄호 없는 [진동] 이름이라 공통 규칙이 읽지 못했다. "
        "-> 스킬 사용 시 대상의 [진동]이 5 이상이면 한 턴짜리 [합 위력 증가] 1 (상대 합 위력 -1 과 합 결과가 같다. 적의 피해는 줄이지 않음). "
        "TEXT 로 그 줄을 지워 공통 규칙이 나중에 읽게 되어도 두 번 세지 않게 한다. 둘째 줄(흐트러짐 해제 시 체력 회복)은 넣지 않음")


def TEXT(ident):
    for p in ident.get("passives", []):
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if not l.startswith("대상의 진동 이 5 이상이면 대상의 합 위력 -1"))
    return ident


def skill_use(cx, skill):
    if cx.tg.get("Vibration") >= 5:
        cx.me.add("합 위력 증가", 1)
