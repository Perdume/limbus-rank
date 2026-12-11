"""2026-12-11 Gemini 가정 검토 (인격 1~12, 점수화 A) 로 고친 공통 규칙.

- 출혈 피해도 보스 흐트러짐 문턱을 당긴다 (위키 Combat: 문턱 아래에서 맞으면 흐트러짐).
- 흐트러짐+·++ 는 처음 흐트러진 그 턴 안에서만 (게임 튜토리얼 tutorial_104_02, 위키 Stagger). 그 뒤 넘긴 문턱은 풀린 뒤 첫 피격에.
- 자신도 출혈·체력 소모로 내려간 문턱이 다음 피격에 터진다.
- 피해 기준 시뮬 값은 log 안에서 평균을 빼지 않는다 (직접 피해가 작은 인격이 0 으로 잘려 바닥에 묶이던 것).
- 가장 왼쪽 슬롯 = 자신의 슬롯 중 가장 왼쪽 (m11018, test_new_20261210 에서 확인).
"""
import inspect
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import sim  # noqa: E402
import score  # noqa: E402

IDS = {x["id"]: x for x in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}


def test_bleed_counts_toward_boss_threshold():
    # 문턱 피해 = 직접 피해 + 키워드 피해 - 진동 폭발 환산 (출혈 포함). 전에는 출혈을 뺐다
    o = sim.run_identity(IDS[10811], {}, "boss", sim.load_defs(), seed=10811, trials=20)
    assert o["sim_bleed"] > 0
    assert abs(o["sim_thr"] - (o["sim_dmg"] + o["sim_kw"] - o["sim_tb"])) < 0.05
    assert o["sim_stg_kw"] > 0   # 출혈이 당긴 흐트러짐은 키워드 몫


def test_stagger_level_only_in_first_turn():
    src = inspect.getsource(sim.run_identity)
    # 보스: 흐트러진 다음 턴에 넘긴 문턱은 단계를 올리지 않고 남아(pend) 풀린 뒤 첫 피격에 터진다
    assert 'if B["stg"] and B.get("t0") != turn:' in src and 'B["pend"] += n_' in src
    # 자신: 같은 규칙 (그 턴이 아니면 문턱을 지우지 않는다), 그리고 문턱 아래에서 맞으면 (이번 피해가 넘기지 않았어도) 흐트러짐
    assert 'if hit_ and (not u.stg or getattr(u, "stg_t0", None) == cx.turn):' in src
    assert "hit_ = [t for t in u.thr if p1_ <= t]" in src


def test_damage_log_not_clipped():
    src = inspect.getsource(score)
    assert 'math.log1p(max(0.0, o["sim_dmg"] * aoe + stg_hit(o)))' in src
    assert "stg_mu" not in src


def test_prob_reuse_not_variable_by_buff_script():
    # 약지 점묘파 스튜던트 오티스 '혈묘화'와 약지 점묘파 이상 '혈점묘화'는 같은 확률 재사용 문장: 둘 다 변동(0.5) 규칙이 아니다
    import reuse as RU
    for iid, nm in ((11109, "혈묘화"), (10109, "혈점묘화")):
        s = next(x for x in IDS[iid]["skills"] if x["name_kr"] == nm)
        r = [r for r in RU.parse_reuse(s) if r["kind"] == "prob"][0]
        assert not r["var"] and not r["cond"] and r["p0"] == 0.4
    s = next(x for x in IDS[10216]["skills"] + IDS[10216].get("extra_skills", []) if x["name_kr"] == "사출-정오")
    assert any(r["var"] for r in RU.parse_reuse(s))   # RerollCoinByValue 는 그대로 변동 규칙
