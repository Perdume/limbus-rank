"""갈고리 사무소 해결사 홍루: S3 '광란' 코인 1 '[앞면 적중시] 대상의 출혈 1당 정신력 1 회복 (최대 10)'."""
import copy

NOTE = ("S3 코인 1 '[앞면 적중시] 대상의 출혈 1당 정신력 1 회복 (최대 10)': 문장 앞의 '대상의'를 보고 공통 규칙이 대상의 정신력 회복으로 읽어 버렸다 "
        "(2026-12-07 점검; 정신력을 회복하는 쪽은 자신). TEXT 가 줄을 빼고 스크립트가 앞면 적중 때 자신의 정신력을 대상 [출혈] 위력만큼(최대 10, 정신력 상한 45) 올린다")
S3 = 1060703
LINE = "[앞면 적중시] 대상의 출혈 1당 정신력 1 회복 (최대 10)"


def TEXT(ident):
    j = copy.deepcopy(ident)
    for s in j["skills"]:
        if s["id"] == S3:
            s["coins"][0]["desc_kr"] = [x for x in s["coins"][0]["desc_kr"] if x.strip() != LINE]
    return j


def coin_hit(cx, skill, i, head, crit):
    if skill.get("id") == S3 and i == 0 and head:
        cx.me.sp = min(45, cx.me.sp + min(10, cx.tg.get("Laceration")))
