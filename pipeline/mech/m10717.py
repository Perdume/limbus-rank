"""오트쿠튀르:: 르루주 바느질의 왕 히스클리프: [바늘이] 3 이면 자동 스킬 '더블니들', [바늘못] 감소 효과, 바늘이 수치만큼 바늘못."""
from . import m10715 as _X

NOTE = ("패시브 '핸드메이드' 마지막 줄 '자신의 [바늘이]가 3일 때 자신의 공격 스킬 종료시, 무작위 적에게 더블니들 스킬 사용': 공통 규칙에 없던 자동 스킬. "
        "[바늘이]는 턴 종료마다 1 (패시브, 최댓값 3) 이라 4·7 턴에 나간다. 공격 종료 때 추가 스킬을 일방으로 한 번 굴린다 "
        "(피해는 이번 전투 S1·S2 코인의 위력당 피해로 환산, 가정: 레벨·피해량 보정이 같다. [사용시] [바늘이]를 모두 소모하므로 [바늘이] 공격 레벨 몫만큼 조금 높게 잡힌다). "
        "스킬 효과: [사용시] [바늘이] 전부 소모, 다음 턴 자신에게 [관통 피해량 증가] 1 (아군 2명 몫은 모형 밖), 코인 적중마다 [맥동] 횟수 1, [바늘못] 2, 최대 체력 8% 회복. "
        "[바늘못] 정의 '수치가 감소할 때 감소량 1당 보유자의 출혈 위력 1 증가, 색욕 피해 3': 턴 종료 감소(1)와 S3 의 '[바늘못] 5 소모'에 대상 [출혈] 위력과 고정 피해 3 을 낸다 "
        "(공통 정의 해석은 대상 보유 상태의 이 꼴을 읽지 않는다). [박제 상태]와 싱클레어 [라브젝트]는 모형 밖. "
        "S1 코인3·S2 코인4 '[적중시] 자신의 [바늘이] 수치만큼 [바늘못] 부여': 공통 규칙이 읽지 못했고 데이터 부여는 위력 0 자리표시라 0 이었다. "
        "TEXT 로 그 줄을 지우고 코인 적중 때 스크립트가 준다. 고치의 울음소리(르루주 싱클레어 아군 필요)는 넣지 않는다")
PIN = "바늘못"
NEEDLE = "바늘이"
AUTO = 1071705
S3 = 1071703
LINE = "[적중시] 자신의 [바늘이] 수치만큼 [바늘못] 부여"
PIN_CAP = 10
_BY = {}   # (스킬 id, 코인 번호): 바늘이 수치만큼 바늘못을 주는 코인


def TEXT(ident):
    for s in ident["skills"]:
        for ci, c in enumerate(s["coins"]):
            if LINE in c["desc_kr"]:
                c["desc_kr"] = [d for d in c["desc_kr"] if d != LINE]
                _BY[(s["id"], ci)] = True
    return ident


def _pin_drop(cx, n):
    """대상 [바늘못]이 n 줄 때: 대상 [출혈] 위력 n, 색욕 고정 피해 3n."""
    if n <= 0:
        return 0.0
    cx.tg.add("Laceration", n)
    return 3.0 * n


def skill_use(cx, skill):
    cx.mem["pin"] = cx.tg.get(PIN)


def coin_hit(cx, skill, i, head, crit):
    d = 0.0
    if skill["id"] not in (S3, AUTO):   # 환산 배율은 S1·S2 코인으로 (S3 는 맥동 소모 피해량·가중치 보너스가 커서 뺀다)
        _X.note_mult(cx, skill)
    if skill["id"] == S3 and i == 2:   # [바늘못] 3 부여 뒤 5 이상이면 5 소모 (설명문 이벤트): 줄어든 만큼
        d += _pin_drop(cx, min(PIN_CAP, cx.mem.get("pin", 0) + 3) - cx.tg.get(PIN))
    if (skill["id"], i) in _BY and cx.me.get(NEEDLE):
        cx.tg.add(PIN, cx.me.get(NEEDLE))
    cx.mem["pin"] = cx.tg.get(PIN)
    return d


def _auto_hit(cx, i, head):
    cx.me.add("맥동", 0, 1)
    cx.tg.add(PIN, 2)
    cx.me.hp = min(cx.hpmax, cx.me.hp + 0.08 * cx.hpmax)


def attack_end(cx, skill):
    if skill.get("def_type") != "ATTACK" or cx.me.get(NEEDLE) < 3 or not cx.mem.get("mult"):
        return 0.0
    cx.me.spend(NEEDLE)
    cx.me.add("관통 피해량 증가", 1, nxt=True)
    d = _X.one_sided(cx, _X.skill_of(AUTO), cx.mem["mult"], on_hit=_auto_hit)
    cx.mem["pin"] = cx.tg.get(PIN)
    return d


def turn_end(cx):
    return _pin_drop(cx, 1 if cx.tg.get(PIN) > 0 else 0)   # 턴 종료 감소 1 (정의, 장부 감소는 본체가 뒤에 한다)
