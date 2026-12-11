"""LCCB 대리 이스마엘: 괄호 없는 '탄환 1 소모'와 탄환이 없을 때 공격 취소 (2026-12-11 Gemini 대조).

탄환 도우미(bullet_*)는 토끼팀 히스클리프(m10703)의 것을 쓴다."""
from . import m10703 as _B

NOTE = ("S2 '진동탄' 2·3코인과 S3 '제압' 2·3·4코인의 '탄환 1 소모. [적중시] …'(대괄호 없음, 효과와 한 줄)를 공통 규칙이 읽지 못해 "
        "[탄환]이 줄지 않았다 (데이터 시작값 13 이 끝까지 그대로). TEXT 로 '[탄환] 1 소모'와 나머지 줄로 나눈다 (m10703 과 같은 꼴). "
        "[탄환] 정의 '탄환이 없는 경우 스킬이 취소됨': 탄환을 소모하는 코인을 탄환 없이 굴리면 그 코인부터 공격이 취소된다고 본다 (m10703 가정과 같음). "
        "탄환 다시 채우기(재장전)는 이 인격 설명에 없어 시뮬 8턴 안에서는 13 발뿐이다")
_COINS = {}


def TEXT(ident):
    for s in ident["skills"] + ident["extra_skills"]:
        for c in s["coins"]:
            out = []
            for d in c["desc_kr"]:
                m = _B.BARE.match(d)
                if m:
                    out.append(f"[탄환] {m.group(1)} 소모")
                    rest = d[m.end():].strip()
                    if rest:
                        out.append(rest)
                else:
                    out.append(d)
            c["desc_kr"] = out
        _COINS[s["id"]] = _B.bullet_coins(s)
    return ident


def skill_use(cx, skill):
    _B.bullet_skill_use(cx, skill)


def coin_hit(cx, skill, i, head, crit):
    return _B.bullet_coin_hit(cx, skill, i, _COINS.get(skill["id"], ()))
