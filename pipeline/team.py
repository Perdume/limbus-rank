"""소속 아군 가정 (2026-12-12 사용자 "혼자 기준이랑 쓸만한 아군 기준 따로 잡아서 점수 보는게 맞겠지 탭 나눠봐").

설명문에는 같은 소속 아군이 있어야 켜지는 효과가 많다 (약지 아군이 [조망]을 줄여 '폐장'이 나옴, 흑수 아군과 [존명] 연계, 'X 소속 인격이 N명 이상이면' ...).
2026-12-12 전에는 그 소속 인격이 있는 수감자를 다 모은 편성(소속 덱)을 가정했다 (사용자 "거미집 약지 아비가 체감성능은 그리 쎄진 않을텐데").
이제 인격 순위를 두 기준으로 따로 매긴다. 모드는 환경 변수 LIMBUS_TEAM (sim.py·score.py 의 --team 이 정함):

  usable (기본, 탐색기 '쓸만한 아군 기준'): 같은 소속 인격이 있는 다른 수감자 중, 그 소속 인격이 종합 A 티어 이상인 수감자만 아군으로 센다
          (스크립트·공통 규칙의 소속 덱 인원이 상한). 티어는 그때 data/metrics.json 에 있는 값 (run.py 에서는 이번 실행 첫 score.py, 시뮬 전).
  solo   (탐색기 '혼자 기준'): 소속 아군 없음 (E.G.O 순위가 소속 한정 효과를 안 세는 것과 같은 규칙).
  full   (2026-12-12 전 가정): 그 소속 인격이 있는 다른 수감자 모두.

팀원이 대상에게 쌓아 주는 키워드·팀원이 주는 자기 버프·팀원이 거는 다른 부정 효과(아군 보정)도 2026-12-12 부터 이 소속 아군으로만 잰다
(사용자 "아군 보정을 소속을 기준으로 재측정하는게 맞을거같애", sim.measure_assoc, 최대 config team_kw_mates 명). 전에는 같은 주 키워드 인격 4명(키워드 덱)이라 혼자 기준에도 남았다.
기프트 시뮬과 덱 시너지의 키워드 의존도는 여전히 키워드 덱 표(sim_team_supply.json 등)를 쓴다.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOOD = ("S", "A")
MODES = ("usable", "solo", "full")
_C = {}


def mode():
    m = os.environ.get("LIMBUS_TEAM", "usable")
    return m if m in MODES else "usable"


def set_from_argv(argv):
    """'--team <모드>' 가 있으면 환경 변수로 둔다 (작업자 프로세스도 물려받음). 정한 모드를 돌려준다."""
    if "--team" in argv:
        k = argv.index("--team")
        if k + 1 < len(argv) and argv[k + 1] in MODES:
            os.environ["LIMBUS_TEAM"] = argv[k + 1]
    return mode()


def _data():
    if "ids" not in _C:
        D = os.path.join(ROOT, "data")
        try:
            ids = json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))
        except (OSError, ValueError):
            ids = []
        try:
            rows = json.load(open(os.path.join(D, "metrics.json"), encoding="utf-8"))["identities"]
        except (OSError, ValueError, KeyError):
            rows = []
        tier = {r["id"]: r.get("tier_holistic") for r in rows}
        # 짝 인격(쐐기 사무소 해결사 돈키호테·싱클레어)은 점수 행이 하나(앞 id)라 다른 쪽 id 는 행이 없다: 같은 이름의 짝 행 티어를 물려준다
        pair = {r["title"]: r.get("tier_holistic") for r in rows if "·" in (r.get("sinner") or "")}
        for i in ids:
            if i["id"] not in tier and i.get("title_kr") in pair:
                tier[i["id"]] = pair[i["title_kr"]]
        _C["ids"] = ids
        _C["sinner"] = {i["id"]: i["sinner_id"] for i in ids}
        # 티어를 모르면 (data/metrics.json 없음) 모두 쓸만하다고 본다 = 예전 가정
        _C["good"] = {i["id"] for i in ids if tier.get(i["id"]) in GOOD} if tier else {i["id"] for i in ids}
    return _C


def _match(match):
    if callable(match):
        return match
    return lambda i: any(a == match or a.split(" - ")[0] == match for a in i.get("associations_kr") or ())


def keep(iid):
    """인격 iid 를 소속 아군으로 쓸 수 있는가 (이 모드에서)."""
    m = mode()
    if m == "full":
        return True
    if m == "solo":
        return False
    return iid in _data()["good"]


def have(me, match):
    """인격 me 를 뺀, 그 소속(이름, '흑수' 같은 계열, 또는 인격 -> bool 함수) 아군이 될 수 있는 다른 수감자 수 (상한 없음)."""
    if mode() == "solo":
        return 0
    c = _data()
    f = _match(match)
    me_s = c["sinner"].get(me)
    return len({i["sinner_id"] for i in c["ids"] if i["sinner_id"] != me_s and f(i) and keep(i["id"])})


def allies(me, match, full):
    """인격 me 를 뺀 같은 소속 아군 수. full = 스크립트·규칙의 소속 덱 가정 인원 (full 모드는 그대로)."""
    m = mode()
    if m == "full":
        return full
    if m == "solo":
        return 0
    return min(full, have(me, match))


def assoc_n(assoc, me, full_n):
    """'X 소속 인격이 N명 이상이면' 의 인원 (자신 포함). full_n = 그 소속 인격이 있는 수감자 수 (예전 ASSOC_N)."""
    return 1 + allies(me, assoc, max(0, full_n - 1))


def suffix():
    """모드별 출력 이름 꼬리: usable 은 '' (기본 파일), 나머지는 '_solo' 처럼."""
    return "" if mode() == "usable" else "_" + mode()
