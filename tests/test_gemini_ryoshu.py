"""Gemini v6 대조로 찾은 료슈 인격 오독 고침 (2026-12-11): 패시브 계산식 피해량, '20을 초과하는' 단계, 진동 폭발 흐트러짐 피해량."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import conds as CD  # noqa: E402
import sim  # noqa: E402


class U:
    def __init__(self, d):
        self.d = d

    def get(self, k, count=False):
        return self.d.get((k, count), 0)


def _have_data():
    return os.path.exists(os.path.join(ROOT, "data", "identities.json")) and \
        os.path.isdir(os.path.join(ROOT, "sources", "story-data", "kr"))


def _compile(i):
    xs = {x["id"]: x for x in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}
    return sim.compile_identity(sim.text_ident(xs[i]), sim.load_defs())


def test_offset_before_noun():
    # "자신의 20을 초과하는 [호흡] 위력 1당": 20 을 넘긴 몫만 (전엔 0 부터 셌다)
    P = CD.Parser([], [])
    s = P.parse("자신의 20을 초과하는 [호흡] 위력 1당 크리티컬 확률 +1% (최대 10%)")
    assert s["per"][4] == 20.0
    assert CD.value(s, U({("Breath", False): 30}), U({}), {}) == (1.0, 10)


def test_tburst_regexes():
    m = sim.TBM_RE.search("적에게 [진동 폭발] 시, [진동 폭발]의 흐트러짐 피해량 +15%")
    assert m and m.group(1) == "15"
    x = sim.TBX_RE.search("[충전] 횟수를 전부 소모하여 (소모한 [충전] 횟수 X 5)% 만큼 [진동 폭발]의 흐트러짐 피해량이 증가함 (최대 50%)")
    assert x and x.group(1) == "소모한 [충전] 횟수 X 5" and x.group(2) == "50"


def test_passive_formula_damage_rules():
    if not _have_data():
        return
    sk, *_ = _compile(10416)   # 르누아르: 스킬 1·2 는 (보존 x 2)% 최대 10%, 스킬 3(원 킥 자리) 은 x 4 최대 20%
    pr = [r for r in next(iter(sk.values()))["prules"] if r.get("xdmg")]
    assert sorted((tuple(sorted(r["slots"])), r["mod"]["dmg"]) for r in pr) == [((1, 2), 0.1), ((3,), 0.2)]
    sk, *_ = _compile(10414)   # 잔향: 흐트러진 대상에게 +(대상의 [잔향])% 는 기본 공격 스킬 줄로
    r = [r for r in sk[1041401]["rules"] if r.get("xdmg") == "대상의 [잔향]"]
    assert r and r[0]["xspec"]["gates"][0][0] == [("tg", "@흐트러짐", False)]


def test_tburst_stagger_bonus_parsed():
    if not _have_data():
        return
    sk, *_ = _compile(10416)
    t = next(iter(sk.values()))["tbm"]
    assert [(x["pct"], x["instead"]) for x in t] == [(0.15, False), (0.3, True)]
    assert t[1]["spec"]["gates"][0][2:4] == ("ge", 12.0)
    sk, *_ = _compile(10905)
    assert [(x["pct"], x["cost"]) for x in next(iter(sk.values()))["tbm"]] == [(0.4, ("Charge", 3, True))]
    sk, *_ = _compile(10505)   # 코인 줄의 식: 소모 전 [충전] 횟수 x 5 (최대 50)
    e = [e for e in sk[1050503]["events"] if e.get("tbx")][0]
    u = sim.Unit({})
    u.add("Charge", 0, 6)
    assert e["tbx"][2].expr_value(e["tbx"][0], u, sim.Unit({}), {}) == 30
