"""피쿼드호 작살잡이 히스클리프: S2 크리티컬 [출혈] 횟수 증가, S3 체력 조건 [출혈] 부여."""
NOTE = ("S2 '작살박이' 코인 2 '[크리티컬 적중 시] 대상의 출혈 위력의 1/3만큼 대상의 출혈 횟수 증가 (최대 10)': 공통 규칙이 읽지 못해 효과 0 이었다. "
        "TEXT 로 그 줄을 지우고, 코인 적중 때 크리티컬이면 대상 [출혈] 횟수를 위력 // 3 (최대 10)만큼 올린다. "
        "S3 '매듭 끊기' 코인 1·2 '[적중시] 자신의 체력이 최대 체력의 75%/50% 미만이면 출혈 1 부여': 데이터 버프(…IfSelfHpRatioLessThan75/50)의 조건을 "
        "공통 규칙이 문장 꼴('최대 체력의 N% 미만')로 못 읽어 늘 절반(0.5)으로 넣었다. TEXT 로 '자신의 체력이 N% 미만이면' 꼴로 고쳐 써서 "
        "체력 장부(@체력%)로 판정한다. S3 코인 4 크리티컬 피해량 +50%와 패시브 '자신을 포함한 아군이 피격당할 때마다 공격 레벨 증가'는 "
        "엔진 공통 원인(크리티컬 피해량, 패시브 '아군' 머리 줄) 몫이라 여기서 넣지 않는다")
S2 = 1070702
CRIT_LINE = "[크리티컬 적중 시] 대상의 출혈 위력의 1/3만큼 대상의 출혈 횟수 증가 (최대 10)"
HP_OLD = ("자신의 체력이 최대 체력의 75% 미만이면", "자신의 체력이 최대 체력의 50% 미만이면")
HP_NEW = ("자신의 체력이 75% 미만이면", "자신의 체력이 50% 미만이면")
CAP = 10


def TEXT(ident):
    for s in ident["skills"]:
        for c in s["coins"]:
            out = []
            for d in c["desc_kr"]:
                if s["id"] == S2 and d.strip() == CRIT_LINE:
                    continue
                for a, b in zip(HP_OLD, HP_NEW):
                    d = d.replace(a, b)
                out.append(d)
            c["desc_kr"] = out
    return ident


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S2 and i == 1 and crit:
        n = min(CAP, cx.tg.get("Laceration") // 3)
        if n > 0:
            cx.tg.add("Laceration", 0, n)
