"""N사 중간 망치 로쟈: '파티의 생존한 N사 광신도 수당 피해량 +5%' (철의 단죄)."""
import json
import os

NOTE = ("'N사 광신도'는 N사 소속 인격 (N사 큰 망치·중간 망치·작은 망치, N사 E.G.O 인격). "
        "가정: 팀원이 주는 자기 버프와 같은 덱 맥락 (주 키워드 덱과 소속 덱 중 가장 큰 쪽)으로 N사 소속 덱을 보고, "
        "자신과 다른 수감자의 N사 인격이 모두 출전해 살아 있다고 본다 (데이터의 N사 인격 수감자 수, 지금 6명 = 자신 포함). "
        "TEXT 로 '자신의 [N사 광신도] 1당 피해량 +5%'로 고쳐 쓰고 전투 시작에 그 수를 장부에 둔다")
X = "N사 광신도"
SOURCES = {"me": {X}}


def _count():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "identities.json"), encoding="utf-8") as f:
            ids = json.load(f)
    except (OSError, ValueError):
        return 1
    return len({i["sinner_id"] for i in ids if i.get("title_kr", "").startswith("N사")}) or 1


N = _count()


def TEXT(ident):
    for s_ in ident["skills"]:
        s_["desc_kr"] = s_["desc_kr"].replace("파티의 생존한 N사 광신도 수당 피해량 +5%", f"자신의 [{X}] 1당 피해량 +5%")


def setup(cx):
    cx.me.st[X] = [N, 1]
