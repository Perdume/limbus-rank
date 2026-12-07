"""북부 제뱌찌 협회 3과 싱클레어: [딜리버리 캐리어 - 싱클레어] 정의 효과 (2026-12-07 인격별 점검)."""
NOTE = ("[딜리버리 캐리어 - 싱클레어] 정의는 공통 규칙이 한 줄도 읽지 않았다 (자기 수치 증가·문턱 효과 꼴). 스크립트가 모두 맡는다 (SOURCES 라 "
        "엔진이 정의를 새로 읽게 되어도 건너뛴다): 턴 시작 시 3 얻음. 20 이상이면 [합 위력 증가] 1, [타격 피해량 증가] 1 (스킬을 쓰는 동안 "
        "장부에 넣었다가 공격 종료에 뺀다). 30 이상이면 스킬 사용 시 최대 체력의 (수치/3)% 체력 피해와 (수치/3) 정신력 피해, 턴 종료 시 "
        "(수치/2)% 체력 피해와 (수치/2) 정신력 피해 (스크립트가 체력을 직접 깎아 흐트러짐 문턱은 넘기지 않고, 체력 1 아래로 내리지 않는다). "
        "퇴각 (가정): 수비 스킬 '자, 잠깐 정비 좀 할게요...!'(15 이상)로 퇴각하면 [전략적 휴식 복지 모드], 복귀 시 패시브 '다음에는 제대로 배달할게요'로 "
        "수치가 절반 (전투당 1회, 올림). 30 이상 자해를 피하려 한 번은 그렇게 쓴다고 보고, 턴 시작에 30 이상이면 절반으로 줄인다 (퇴각 턴의 행동 손실은 "
        "무시). 두 번째로 30 에 닿으면 자해를 그대로 받는다. 같은 시드로 비교: 퇴각 없음 54.1, 전투당 1회 71.6 (채택), 30 마다 퇴각 68.1 (S3 의 수치 비례 "
        "피해량을 잃어 오히려 낮음), 자해 없음 82.3. "
        "10 이상 속도 +1 은 시뮬이 속도를 고르지 않아 범위 밖. "
        "S3 1·2코인의 데이터 부여에 '[딜리버리 캐리어] 10 당 [파열] 횟수 +1', '8 당 [파열] +1'의 한 단계 몫이 고정 부여로 또 들어 있어 "
        "설명문 계산식 이벤트와 겹쳤다. TEXT 가 그 두 데이터 부여를 뺀다")
DC = "딜리버리 캐리어 - 싱클레어"
SOURCES = {"me": {DC}}
S3 = 1101103
GAIN, LV20, LV30 = 3, 20, 30


def TEXT(ident):
    for s_ in ident["skills"]:
        if s_["id"] != S3:
            continue
        seen, keep = set(), []
        for b in s_["buffs"]:
            k_ = (b["keyword"], b["when"], bool(b["potency"]), bool(b["count"]))
            if b["keyword"] == "Burst" and b["when"] in ("coin1", "coin2") and k_ in seen:
                continue   # 같은 코인의 두 번째 고정 [파열] 부여 = 계산식의 한 단계 몫 (설명문 '(…//10)만큼'·'(…//8)만큼' 이벤트가 낸다)
            seen.add(k_)
            keep.append(b)
        s_["buffs"] = keep
    return ident


def setup(cx):
    cx.mem["lv"] = 0
    cx.mem["ret"] = False


def turn_start(cx):
    n = cx.me.get(DC)
    if n >= LV30 and not cx.mem["ret"]:   # 퇴각 뒤 복귀: 절반 (올림), 전투당 1회
        cx.mem["ret"] = True
        cx.me.spend(DC, n - (n + 1) // 2)
    cx.me.add(DC, GAIN)


def _hurt(cx, n, div):
    me = cx.me
    me.hp = max(1.0, me.hp - cx.hpmax * (n // div) / 100)
    me.sp = max(-45, me.sp - n // div)


def skill_use(cx, skill):
    n = cx.me.get(DC)
    if n >= LV30:
        _hurt(cx, n, 3)
    if n >= LV20:
        cx.me.add("합 위력 증가", 1)
        cx.me.add("타격 피해량 증가", 1)
        cx.mem["lv"] = 1


def _off(cx):
    if cx.mem["lv"]:
        cx.me.spend("합 위력 증가", 1)
        cx.me.spend("타격 피해량 증가", 1)
        cx.mem["lv"] = 0


def attack_end(cx, skill):
    _off(cx)


def turn_end(cx):
    _off(cx)   # 합에서 져 공격 종료가 없었던 턴
    n = cx.me.get(DC)
    if n >= LV30:
        _hurt(cx, n, 2)
