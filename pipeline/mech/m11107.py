"""로보토미 E.G.O:: 마탄 오티스: [흑염](방어 레벨 감소, 턴 종료 피해), [마탄] 증가·초기화·정신력 감소, 패시브 사수의 파이프
(2026-12-07 사용자 "일단 각자 나눠서 수정해봐")."""

NOTE = ("[흑염] 정적 데이터 DarkFlame: VolatileBuff, 최댓값 7, DefAdderByStack -1 (수치만큼 대상 방어 레벨 감소), "
        "턴 종료 시 (흑염 x 대상의 화상 위력)만큼 오만 속성 피해 후 소멸. 시뮬은 대상 쪽 고유 상태 정의를 읽지 않아 둘 다 빠져 있었다: "
        "방어 레벨 감소는 자신의 스킬을 쓰는 동안 대상 [방어 레벨 감소]에 흑염 수치를 얹어(공통 std_bonus 가 공격 레벨처럼 읽음) 넣고, "
        "턴 종료 피해는 키워드 피해로 더한다 (팀원의 피해가 늘어나는 몫은 팀 기여 sim.team_taken 이 센다, 2026-12-23). "
        "[마탄]: S3 [공격 시작 전] 1 증가 + ([마탄]-1)x5 정신력 감소, [공격 종료시] 7 이면 0. S2 C1 [마탄] 4 미만이면 1 증가하고 "
        "다음 턴에 [마탄]만큼 [흑염] (공통 규칙은 [마탄] 증가를 못 읽어 S2 로는 늘지 않았다). "
        "[마탄] 정의의 'S3 기본 위력 +{0}, 코인 위력 +{1}' 값은 정적 데이터에 없고(BuffClassFreischutzShotCount 코드 안) 위키에도 수치가 없어 넣지 않음 "
        "(직접 읽은 보정 dmg 에 있음). 정신력 10 이하 50% 피아식별 없음, 공격 가중치 = [마탄]은 단일 대상 모형이라 뺌. "
        "패시브 사수의 파이프(대상 방어 레벨 4 이상 감소면 공격 전 대상 [화상]만큼 [호흡], 턴당 최대 20)는 '상시' 줄이라 시뮬이 안 돌렸다: "
        "TEXT 로 지우고 skill_use 에서 넣는다")
OWNS = {"마탄"}
SOURCES = {"me": {"마탄"}}
DF = "흑염"
S2, S3 = 1110702, 1110703
_PIPE = "메인 공격 대상의 방어 레벨이 4 이상 감소된 상태면"


def TEXT(ident):
    for s in ident.get("skills") or ():
        if s["id"] == S2 and s.get("coins"):
            c = s["coins"][0]
            c["desc_kr"] = [l for l in c["desc_kr"] if "[마탄]이 4 미만이면" not in l]
    for p in ident.get("passives") or ():
        p["desc_kr"] = "\n".join(l for l in p["desc_kr"].split("\n") if _PIPE not in l)
    return ident


def _bullet(cx, n):
    cx.me.st.pop("마탄", None)
    cx.mem["mb"] = max(0, min(7, n))
    if cx.mem["mb"]:
        cx.me.add("마탄", cx.mem["mb"])


def setup(cx):
    cx.mem.update(mb=0, df=0, breath=0, bt=-1)


def skill_use(cx, skill):
    me, tg = cx.me, cx.tg
    if skill["id"] == S3:   # [공격 시작 전] 마탄 1 증가, (마탄 - 1) x 5 정신력 감소
        _bullet(cx, cx.mem["mb"] + 1)
        me.sp = max(-45, me.sp - (cx.mem["mb"] - 1) * 5)
    n = min(7, tg.get(DF))
    cx.mem["df"] = cx.own_def = n
    if n:
        tg.add("방어 레벨 감소", n)
    if cx.mem["bt"] != cx.turn:
        cx.mem["bt"], cx.mem["breath"] = cx.turn, 0
    if tg.get("방어 레벨 감소") >= 4 and cx.mem["breath"] < 20:   # 사수의 파이프
        b = min(20 - cx.mem["breath"], tg.get("Combustion"))
        if b > 0:
            me.add("Breath", b)
            cx.mem["breath"] += b


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] == S2 and i == 0 and cx.mem["mb"] < 4:   # 마탄 4 미만이면 1 증가하고 다음 턴에 마탄만큼 흑염
        _bullet(cx, cx.mem["mb"] + 1)
        cx.tg.add(DF, cx.mem["mb"], 0, True)
    return None


def attack_end(cx, skill):
    if cx.mem["df"]:
        cx.tg.add("방어 레벨 감소", -cx.mem["df"])
        cx.mem["df"] = cx.own_def = 0
    if skill["id"] == S3 and cx.mem["mb"] >= 7:
        _bullet(cx, 0)
    return None


def turn_end(cx):
    n = min(7, cx.tg.get(DF))
    if n:
        cx.kw += n * cx.tg.get("Combustion")   # 턴 종료 시 (흑염 x 대상의 화상)만큼 오만 속성 피해, 그리고 소멸
        cx.tg.st.pop(DF, None)
    return None
