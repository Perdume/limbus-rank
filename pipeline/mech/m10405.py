"""W사 3등급 정리 요원 료슈: S3 '차.마.공.절'의 두 갈래 [사용시] 와 '마지막 코인의 피해량' 코인 줄."""
NOTE = ("S3 '차.마.공.절' [사용시] 두 갈래: [충전] 횟수 7 이상 15 미만이면 전부 소모하고 체력을 소모해 코인 위력 +5, "
        "15 이상이면 15 소모해 코인 위력 +5 (데이터 스크립트도 한 스킬에 둘 중 하나). 공통 규칙은 머리 줄 '7 이상, 15 미만이면,' 아래 "
        "'체력을 소모하여 코인 위력 +5' 줄에 조건을 붙이지 못해 늘 +5, 15 소모 줄과 겹쳐 최대 +10 이었다. "
        "TEXT 로 세 줄(7~15 전부 소모 / 15 이상 15 소모 / 7 이상이면 코인 위력 +5)로 고쳐 쓴다. 위력 줄은 '소모' 가 들어 있어 소모 전 장부로 판정한다. "
        "코인 1~3 '[앞면 적중시] 마지막 코인의 피해량 +10%' (데이터 LastCoinDmgUpOnSucceedAttackHead): 공통 규칙은 셋 다 마지막 코인의 앞면으로 "
        "판정했다. TEXT 로 지우고 코인 1~3 이 앞면으로 적중할 때마다 마지막 코인 피해량 +10% 를 쌓는다 "
        "(마지막 코인 치기 직전 [피해량 증가] 로 넣고 치고 나면 뺀다). "
        "[충전] 횟수 15 이상 갈래는 시뮬(스킬 3 을 뽑으면 바로 씀)에서 한 번도 안 채워져 REAL 로 둔다 (절반으로 돌리면 15 소모 줄이 반쯤 아무 때나 나간다). "
        "가정: 체력 소모량 '최대 체력의 3 x (15 - 소모한 [충전] 횟수)%' 는 넣지 않는다 (공통 규칙이 원래도 넣지 않았다)")
S3 = 1040503
REAL = {"e|1040503|스킬 사용|Charge|[사용시] [충전] 횟수가 15 이상이면, [충전] 횟수를 15 소모"}
OLD = ("[사용시] 충전 횟수가 7 이상, 15 미만이면,\n보유한 충전 횟수를 전부 소모하고,\n"
       "최대 체력의 3 x (15 - 소모한 충전 횟수)%만큼 체력을 소모하여 코인 위력 +5\n[사용시] 충전 횟수를 15 소모하여 코인 위력 +5")
NEW = ("[사용시] 충전 횟수가 7 이상, 15 미만이면, 보유한 충전 횟수를 전부 소모\n"
       "[사용시] 충전 횟수가 15 이상이면, 충전 횟수를 15 소모\n"
       "[사용시] 충전 횟수가 7 이상이면, 최대 체력의 3 x (15 - 소모한 충전 횟수)%만큼 체력을 소모하여 코인 위력 +5")
LAST = {0: 1, 1: 1, 2: 1}   # 코인 번호(0부터) -> 앞면 적중 시 마지막 코인 [피해량 증가] (1 = 10%)
UP = "피해량 증가"


def TEXT(ident):
    for s in ident["skills"]:
        if s["id"] != S3:
            continue
        s["desc_kr"] = s["desc_kr"].replace(OLD, NEW)
        for i in LAST:
            s["coins"][i]["desc_kr"] = [x for x in s["coins"][i]["desc_kr"] if "마지막 코인의 피해량" not in x]
    return ident


def _drop(cx):
    n = cx.mem.pop("up", 0)
    if n:
        cx.me.add(UP, -n)


def turn_start(cx):
    cx.mem["last"] = 0


def coin_hit(cx, skill, i, head, crit):
    if skill["id"] != S3:
        return
    last = len(skill["coins"]) - 1
    if i in LAST and head:
        cx.mem["last"] = cx.mem.get("last", 0) + LAST[i]
    if i == last - 1 and cx.mem.get("last"):   # 마지막 코인 직전: 그 코인 피해에만
        cx.me.add(UP, cx.mem["last"])
        cx.mem["up"] = cx.mem["last"]
    elif i == last:
        _drop(cx)


def turn_end(cx):
    _drop(cx)
