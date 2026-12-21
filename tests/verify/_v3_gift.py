"""V3 기프트 변형 관계 도구 (2026-12-18).

- 가짜 기프트(장부 2 훅 'mods' 하나): 99901 은 피해량 +0 (아무 효과 없음), 99902 는 피해량 +20%p.
  GiftRun.begin 은 장부 2 기프트가 하나라도 있으면(self.H) 집중 전투 여부를 난수로 한 번 뽑는다. 그래서 비교는 늘
  '가짜 +0 을 넣은 묶음' 대 '같은 묶음 + 바꾼 기프트' 로 해 시작 난수 소비를 맞춘다.
- 단독 맥락(giftsim.solo_ctx): 인격 표의 기프트 시뮬과 같은 덱 속성·소속·팀 키워드 공급.
"""
import collections
import contextlib
import json
import re

import simenv

sim = simenv.sim
import giftfx as GF  # noqa: E402
import giftreg as GR  # noqa: E402

INERT, PLUS20 = 99901, 99902
# 단점 없는 기프트 고르기: 원문 모든 단계에 감소·비용·받는 피해·확률·무작위·처치 같은 말이 없는 것
BAD = re.compile(r"감소|-\s*\d|받는 피해량\s*\+|소모|잃|대신|확률|무작위|사망|처치|퇴각|체력이|정신력이|버림|고정|코스트|상점|하락|약화|봉인|불가|패배|흐트러짐 상태가")
_W = {}


def _fake(v):
    def reg(R, lv, g):
        def mods(s, o, turn):
            o["dmg"] += v
        return {"mods": mods}
    return reg


@contextlib.contextmanager
def fake_gifts():
    GR.REG[INERT], GR.REG[PLUS20] = _fake(0.0), _fake(0.2)
    try:
        yield
    finally:
        GR.REG.pop(INERT, None)
        GR.REG.pop(PLUS20, None)


def gs():
    """giftsim 모듈 (처음 한 번 load). load 는 sim 전역(팀 공급·NEVER)을 sim.json 값으로 다시 채운다 (simenv.setup 과 같은 값)."""
    if "gs" not in _W:
        import giftsim
        giftsim.load()
        _W["gs"] = giftsim
    return _W["gs"]


def clean_gifts():
    """시뮬에 효과가 있고(COVERED) 현재 등장하는 기프트 중 단점 없는 것: [(id, 이름, 마지막 단계 번호)]."""
    if "clean" not in _W:
        g = simenv.load("gifts.json")["gifts"]
        _W["clean"] = [(x["id"], x["name"], len(x["levels"]) - 1) for x in g
                       if x["current"] and x["id"] in GF.COVERED and not any(BAD.search(l) for l in x["levels"])]
    return _W["clean"]


def run_gift(iid, bundle, seed=None, trials=100, solo=True):
    """인격 하나를 기프트 묶음으로 보스전. solo=True 면 giftsim 단독 맥락(덱 속성 T, 소속, 팀 공급), 아니면 빈 맥락."""
    import _v3_meta as M
    x = M.ident(iid)
    if solo:
        T, ta, sup = gs().solo_ctx(iid)
    else:
        T, ta, sup = {}, {}, None
    G = GF.GiftRun(x, list(bundle), collections.Counter(T), slot=1, team_assoc=ta)
    if sup is not None:
        G.burn_w = 1 / (1 + 4 * sup.get("Combustion", 0)) if "Combustion" in sup else 1.0
        G.sup = set(sup)
    return M.run(x, seed=seed, trials=trials, gifts=G, **({"supply": dict(sup)} if sup is not None else {}))
