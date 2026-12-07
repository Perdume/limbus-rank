"""거미집 엄지 제자 히스클리프: 대상의 [결투 고조] (패시브 '듀엘로 디스페라토')."""
NOTE = ("패시브 '듀엘로 디스페라토': 적에게 기본 스킬 종료 시 메인 타겟에 [결투 고조] 1, 그 스킬로 합을 했으면 대신 2 부여 "
        "(정의: 턴당 최대 3까지 얻음, 최댓값 5, 턴 종료에 줄지 않음). 시뮬은 한 턴에 스킬 하나, 합 가능 스킬은 늘 합을 하므로 턴마다 2. "
        "가정: 합에서 져도 기본 스킬 종료는 일어나 2 부여 (공격 종료 이벤트와 달리 스킬 종료 기준). "
        "가정: '세치오나투라 디 체르보'도 기본 스킬(스킬 3이 바뀐 것)이고, 그 [공격 종료시] '[결투 고조] 전부 소모'가 먼저 돈 뒤 패시브가 부여한다. "
        "가정: 거미집 엄지 아비 로쟈 미편성 (패시브 '필사의 분전'의 '팔레르모 스파다' 추가 일방 공격과 그 [결투 고조] 1은 넣지 않음). "
        "[완성되어가는 교본]은 설명문대로 체르보 공격 종료 시 1 얻음 (보스는 죽지 않아 사망 갈래 없음). "
        "TEXT: 패시브 '자신의 [완성되어가는 교본]과 메인 타겟 적의 [결투 고조] 수치 합에 따라' 아래 '- 수치 1당'·'- N : …' 줄을 "
        "두 수치 합의 문턱 줄로 고쳐 쓴다 (공통 규칙은 '- 1 : 합 위력 +1' 같은 줄을 조건 없이 늘 붙였다). "
        "사망 시 '거미집의 검 료슈 인격이 아래 효과 얻음' 패시브는 다른 인격 몫이라 지운다 (머리 줄이 쉼표로 끝나 사망 제외가 안 걸렸다). "
        "2026-12-07 히스클리프 점검: [완성되어가는 교본] 정의 '기본 스킬의 피해량 +(10 + (수치 x 5))%'가 장부에 효과가 없어 얻어도 0 이었다. "
        "교본이 있으면 S1·S2·S3·체르보 코인 피해에 그만큼 더한다. "
        "S3 '[사용시] 대상의 [결투 고조] 수치에 따라 … 1 : [진동] 위력 부여값 +1, 2 : [진동] 횟수 부여값 +1, 3 : [화상] 위력 부여값 +1, 4 : [화상] 횟수 부여값 +1'은 "
        "공통 규칙이 읽지 못했다. 사용 때 [결투 고조]로 S3 코인 1(화상)·코인 2(진동) 적중 부여에 1씩 더한다. "
        "[진동 - 작열] 정의 '진동 폭발 시 (진동 위력과 화상 위력의 합/2)만큼 분노 피해를 입고 화상 횟수 1 감소'도 효과가 없었다. "
        "S2 코인 3·S3 코인 3·체르보 코인 4의 진동 폭발마다 대상이 [진동 - 작열]이면 (진동 위력 + 화상 위력) / 2 를 키워드 피해로 넣고 화상 횟수 1 감소. "
        "폭발 횟수는 설명문의 줄(조건 포함)과 그 코인 전 진동 횟수로 다시 센다. 체르보 코인 4 '[교본] 1당 이 코인의 위력 +1'(코인 줄 위력)과 "
        "패시브 받는 피해량 -3%는 엔진 공통 원인 몫이라 넣지 않았다")
D = "결투 고조"
SUM = "자신의 [완성되어가는 교본]과 대상의 [결투 고조]의 합"


def TEXT(ident):
    import re
    keep = []
    for p_ in ident["passives"]:
        t = p_["desc_kr"]
        if "거미집의 검 료슈 인격이 아래 효과 얻음" in t:
            continue
        if "수치 합에 따라 다음 효과 전부 얻음" in t:
            t = t.replace("- 수치 1당, 기본 스킬로 가하는 피해량", SUM + " 1당, 기본 스킬로 가하는 피해량")
            t = re.sub(r"^-\s*(\d+)\s*:\s*", lambda m_: f"{SUM}이 {m_.group(1)} 이상이면, ", t, flags=re.M)
            t = re.sub(r"^자신의 \[완성되어가는 교본\]과 메인 타겟 적의 \[결투 고조\] 수치 합에 따라 다음 효과 전부 얻음\n", "", t)
        p_["desc_kr"] = t
        keep.append(p_)
    ident["passives"] = keep
SOURCES = {"tg": {D}}
# 설명문 파서가 만든 패시브 부여 이벤트는 "[결투 고조] 1 부여. 해당 대상과 합을 했으면," 을 '[결투 고조] 1당' 으로 잘못 읽어
# 부여량 = 1 x (대상 [결투 고조]) = 0 으로 한 번도 안 준다. 그 이벤트를 빼고 스크립트가 준다 (체르보의 '전부 소모'는 그대로)
OWNS = {D}
TURN_CAP = 3


MAN = "완성되어가는 교본"
IGN = "진동 - 작열"
S2, S3, CERVO = 1071602, 1071603, 1071606
BASIC = (1071601, S2, S3, CERVO)


def turn_start(cx):
    cx.mem["sk"] = None
    cx.mem["got"] = 0


def skill_use(cx, skill):
    cx.mem["sk"] = skill
    cx.mem["duel0"] = cx.tg.get(D)
    cx.mem["vc"] = cx.tg.get("Vibration", True) if cx.tg.get("Vibration") else 0


def _bursts(cx, skill, i):
    """이 코인의 진동 폭발 이벤트: [(폭발 수, 횟수 감소), …] (설명문 순서)."""
    man, duel = cx.me.get(MAN), cx.tg.get(D)
    if skill["id"] == S2 and i == 2:
        return [(1, 1)] if (man or duel) else []
    if skill["id"] == S3 and i == 2:
        return [(1, 1)] + ([(2, 2)] if (man or duel >= 3) else [])
    if skill["id"] == CERVO and i == 3:
        return [(3, 3)]
    return []


def coin_hit(cx, skill, i, head, crit):
    d = 0.0
    man = cx.me.get(MAN)
    if man and skill["id"] in BASIC:
        d += (cx.me.state.get("_hit") or 0) * (0.10 + 0.05 * man)
    if skill["id"] == S3:   # [사용시] [결투 고조] 수치에 따른 부여값 +1
        g = cx.mem.get("duel0", 0)
        if i == 0 and g >= 3:
            cx.tg.add("Combustion", 1, 1 if g >= 4 else 0)
        elif i == 1 and g >= 1:
            cx.tg.add("Vibration", 1, 1 if g >= 2 else 0)
    c = cx.mem.get("vc", 0)
    for n, dec in _bursts(cx, skill, i):
        if c <= 0:
            break
        if IGN in cx.tg.st:
            for _ in range(n):
                cx.kw += (cx.tg.get("Vibration") + cx.tg.get("Combustion")) / 2
                if cx.tg.get("Combustion"):
                    cx.tg.spend("Combustion", 1, True)
        c -= dec
    cx.mem["vc"] = cx.tg.get("Vibration", True) if cx.tg.get("Vibration") else 0
    return d


def turn_end(cx):
    s = cx.mem.get("sk")
    if not s or s.get("def_type") != "ATTACK":
        return
    n = 2 if s.get("can_clash") else 1   # 시뮬은 합 가능 스킬이면 늘 합을 한다
    n = min(n, TURN_CAP - cx.mem.get("got", 0))
    if n > 0:
        cx.tg.add(D, n)   # 최댓값 5 는 Unit 상한이 자른다
        cx.mem["got"] = cx.mem.get("got", 0) + n
