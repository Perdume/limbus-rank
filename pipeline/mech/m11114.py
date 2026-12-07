"""LCA 우제트 선봉 3팀 팀장 오티스: [셰우트의 균열] 최댓값 폭발, 패시브 '균열탄 소모 시 추가 부여' (2026-12-07 사용자 "일단 각자 나눠서 수정해봐")."""

NOTE = ("[셰우트의 균열] 정의: 특수 침잠, 최댓값 10, 수치 1당 나태·우울 스킬로 받는 피해 +1% (이 몫은 엔진의 대상 상태 '받는 피해' 규칙), "
        "최댓값에 닿으면 우울 취약 1 (턴당 1회), 자신의 침잠 위력만큼 우울 피해를 받은 후 소멸 (침잠 횟수 1 감소). "
        "최댓값 폭발이 빠져 있었다: 이 인격의 코인 적중 뒤 대상 균열이 10 이면 우울 취약 1, 침잠 위력만큼 키워드 피해, 침잠 횟수 1 감소, 균열 소멸. "
        "패시브 호루스의 셉터 '[우제트의 눈 [선봉]]이 있으면 기본 공격 스킬 적중 시 [셰우트의 균열] 1 (턴당 최대 15) - [LCA 균열탄]을 소모한 경우 "
        "소모한 만큼 추가 부여' 의 추가 부여가 빠져 있었다: S3 의 1·3코인(균열탄 2 소모)이 적중하면 2 더. "
        "우제트의 눈 정의(속도 +3, 적 첫 합 앞면 확률 절반)는 적 코인 판정을 스크립트가 못 바꿔 뺌")
CRACK = "셰우트의 균열"
EYE = "우제트의 눈 [선봉]"
S3 = 1111403
BASE = {1111401, 1111402, 1111403}


def setup(cx):
    cx.mem.update(vt=-1, extra_t=-1, extra=0)


def coin_hit(cx, skill, i, head, crit):
    me, tg = cx.me, cx.tg
    if skill["id"] == S3 and i in (0, 2) and me.get(EYE):
        if cx.mem["extra_t"] != cx.turn:
            cx.mem["extra_t"], cx.mem["extra"] = cx.turn, 0
        n = min(2, 15 - cx.mem["extra"])
        if n > 0:
            tg.add(CRACK, n)
            cx.mem["extra"] += n
    if skill["id"] in BASE and tg.get(CRACK) >= 10:
        if cx.mem["vt"] != cx.turn:
            cx.mem["vt"] = cx.turn
            tg.add("우울 취약", 1)
        cx.kw += tg.get("Sinking")   # 자신의 침잠 위력만큼 우울 피해
        tg.tick("Sinking")
        tg.st.pop(CRACK, None)
    return None
