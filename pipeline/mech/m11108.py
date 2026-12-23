"""워더링하이츠 치프 버틀러 오티스: 패시브 '마님의 소리가...!' 의 [저택의 메아리] 조건·정신력 최대 조건, S3 C4 우울 피해,
[저택의 메아리] 정의의 침잠 횟수 +1 (2026-12-07 사용자 "일단 각자 나눠서 수정해봐")."""
from mech import mansion as W

NOTE = ("패시브 '- [저택의 메아리]가 있는 대상에게 가하는 피해량 +30%' 는 조건을 못 읽어 늘 +30% 였다: TEXT 로 "
        "'대상에게 [저택의 메아리]가 있으면' 꼴로 바꿔 대상 장부로 판정. "
        "'모든 코인이 남은 상태로 합 승리 시 정신력 10 회복. 정신력이 이미 최대라면, 다음 턴에 [공격 레벨 증가] 3' 은 조건이 버려져 "
        "합 승리마다 공격 레벨 3 이었다: 정신력 회복 줄과 '자신의 정신력이 45 이상이면' 공격 레벨 줄로 나눔 "
        "('모든 코인이 남은 상태'는 시뮬이 합 진행 중 코인 손실을 판정에 넘기지 않아 정신력 줄의 절반 처리를 그대로 둠). "
        "S3 C4 '[저택의 메아리]가 있으면 대상의 [침잠] 위력만큼 우울 속성 피해 (최대 30)' 는 빠져 있었다: coin_hit 에서 직접 피해로. "
        "[저택의 메아리] 정의 '침잠 위력·횟수가 부여될 때 50% 확률로 침잠 횟수 1 증가'는 이 인격의 침잠 부여(코인 데이터, 합 승리 횟수 증가)마다 반반, 팀원의 침잠 부여는 mansion.py (2026-12-23). "
        "정신력 없는 대상 앞면 -10%, 패닉 유형 변경은 적 코인 판정을 스크립트가 못 바꿔 뺌")
ECHO = "저택의 메아리"
S2, S3 = 1110802, 1110803
_OLD_ECHO = "- [저택의 메아리]가 있는 대상에게 가하는 피해량 +30%"
_NEW_ECHO = "- 대상에게 [저택의 메아리]가 있으면, 피해량 +30%"
_OLD_SP = "- 모든 코인이 남은 상태로 합 승리 시 정신력 10 회복. 정신력이 이미 최대라면, 다음 턴에 [공격 레벨 증가] 3 얻음 (턴 당 2회)"
_NEW_SP = ["- 모든 코인이 남은 상태면, 합 승리 시 정신력 10 회복 (턴 당 2회)",
           "- 자신의 정신력이 45 이상이면, 합 승리 시 다음 턴에 [공격 레벨 증가] 3 얻음 (턴 당 2회)"]


def TEXT(ident):
    for p in ident.get("passives") or ():
        out = []
        for l in p["desc_kr"].split("\n"):
            if l.strip() == _OLD_ECHO:
                out.append(_NEW_ECHO)
            elif l.strip() == _OLD_SP:
                out += _NEW_SP
            else:
                out.append(l)
        p["desc_kr"] = "\n".join(out)
    for s in ident.get("skills") or ():
        if s["id"] == S3 and s.get("coins"):
            c = s["coins"][-1]
            c["desc_kr"] = [l for l in c["desc_kr"] if "[침잠] 위력만큼 우울 속성 피해" not in l]
    return ident


def setup(cx):
    W.setup(cx)
    cx.mem["sk"] = -1


turn_start, turn_end = W.turn_start, W.turn_end


def coin_hit(cx, skill, i, head, crit):
    tg, d = cx.tg, 0.0
    if tg.get(ECHO):
        n = sum(1 for b in skill.get("buffs") or () if b["keyword"] == "Sinking" and b["when"] == f"coin{i + 1}")
        if i == 0 and cx.won:   # 합 승리 시 [침잠] 횟수 증가 (스킬 단위 데이터)
            n += sum(1 for b in skill.get("buffs") or () if b["keyword"] == "Sinking" and b["when"] == "skill" and "WinDuel" in b["script"])
        for _ in range(n):
            if cx.rnd.random() < 0.5:
                tg.add("Sinking", 0, 1)
        if skill["id"] == S3 and i == len(skill.get("coins") or ()) - 1:
            d += min(30, tg.get("Sinking"))   # 대상의 [침잠] 위력만큼 우울 속성 피해 (최대 30)
    return d
