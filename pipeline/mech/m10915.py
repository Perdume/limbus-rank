"""약지 야수파 도슨트 로쟈: 패시브 '야수파 - 야성적인 색채' [강렬한 색채] 부여 조건·단계와 [강렬한 색채] 정의."""
import random

NOTE = ("2026-12-07 로쟈 미반영 점검. 패시브 '전투 종료 시 [찢긴 색채 [루주]], [찢긴 색채 [블뢰]], [과감한 터치]를 전부 보유한 적에게 다음 턴에 "
        "[강렬한 색채] 1 부여' 를 공통 규칙은 대상 조건 없이 매 턴 줬고, '각각 3/6/9 이상이면 대신 2/3/4 (적은 쪽 기준)' 는 버렸다. "
        "TEXT 로 두 줄을 지우고 여기서 판정한다 (턴 종료 훅은 정의의 턴 종료 감소 전에 돈다). "
        "[강렬한 색채] 정의 (OWNS 라 엔진이 정의를 따로 읽지 않음): 약지·야수파 공격자에게 받는 피해량 +(수치 x 5)% -> TEXT 로 패시브 줄 "
        "'대상의 [강렬한 색채] 1당 피해량 +5% (최대 20%)' 를 더함. 전투 시작 시 수치만큼 [출혈]·[침잠] 위력·횟수 중 무작위 1씩. "
        "전투 종료 시 소멸하고 [루주]·[블뢰] 절반 (소수점 버림)")
X, RG, BL, TOUCH = "강렬한 색채", "찢긴 색채 [루주]", "찢긴 색채 [블뢰]", "과감한 터치"
SOURCES = {"tg": {X}}
OWNS = {X}
PASSIVE = "야수파 - 야성적인 색채"
OLD1 = "전투 종료 시 [찢긴 색채 [루주]], [찢긴 색채 [블뢰]], [과감한 터치]를 전부 보유한 적에게 다음 턴에 [강렬한 색채] 1 부여"
OLD2 = "- 대상이 보유한 [찢긴 색채 [루주]], [찢긴 색채 [블뢰]]가 각각 3/6/9 이상이면"
DEF_LINE = f"대상의 [{X}] 1당 피해량 +5% (최대 20%)"


def TEXT(ident):
    for p in ident.get("passives", []):
        if p.get("name_kr") == PASSIVE:
            ls = [x for x in p["desc_kr"].split("\n") if not (x.startswith(OLD1) or x.startswith(OLD2))]
            p["desc_kr"] = "\n".join(ls + [DEF_LINE])
    return ident


def setup(cx):
    cx.mem["r"] = random.Random(hash(cx.rnd.getstate()[1]))   # 공용 난수를 흔들지 않게 따로 굴린다
    cx.mem["next"] = 0


def turn_start(cx):
    n = cx.mem.pop("next", 0)
    cx.mem["next"] = 0
    if not n:
        return
    tg = cx.tg
    tg.st[X] = [min(4, n), 1]
    for _ in range(min(4, n)):
        k = cx.mem["r"].randrange(4)
        tg.add("Laceration" if k in (0, 2) else "Sinking", 1 if k < 2 else 0, 1 if k >= 2 else 0)


def turn_end(cx):
    tg = cx.tg
    r_, b_ = tg.get(RG), tg.get(BL)
    if r_ and b_ and tg.get(TOUCH):
        lo = min(r_, b_)
        cx.mem["next"] = 4 if lo >= 9 else 3 if lo >= 6 else 2 if lo >= 3 else 1
    if tg.st.pop(X, None):
        for k in (RG, BL):
            v = tg.st.get(k)
            if v:
                v[0] //= 2
                if v[0] <= 0:
                    tg.st.pop(k, None)
