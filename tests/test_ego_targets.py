"""E.G.O 대상별 피해 (2026-12-11 상위 E.G.O 원문 대조, 사용자 "파도의 만가도 다시 체크해봐" 뒤 이어서).
메인 타겟 전용 보너스, 머리 줄을 바꾸는 하위 줄, 코인마다 무작위 대상 하나, 서브 타겟만 맞는 코인, 아군 대상 보너스."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import score  # noqa: E402

EGOS = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "data", "egos.json"), encoding="utf-8"))}
CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
A = CFG["assumptions"]
OFF = {**A, "ego_cond_all": False}
NAMES = {f'{i["title_kr"]} {i["sinner_kr"]}' for i in json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))}
EXTRA = A.get("aoe_value", 0.3) * 2   # 가중치 3 이상: 추가 대상 몫 0.6


def awk(i):
    return EGOS[i]["awakening"]


def test_replacing_sub_line_drops_the_head_value():
    # 착영휘도: '… 메인 타겟에게 가하는 피해량 +100%' / '- 검계 우두머리 뫼르소면, 해당 효과가 피해량 +200%로 적용'
    # 하위 줄은 머리 줄을 바꾼다 (+300% 가 아니라 +200%). 인격 전용 줄을 안 세면 머리 줄 +100% 그대로.
    s = awk(20509)
    assert score.ego_replaced(s, A, NAMES) == ["이번 전투에서 [추모주]를 얻었으면, 메인 타겟에게 가하는 피해량 +100%"]
    assert score.ego_replaced(s, OFF, NAMES) == []
    assert abs(score.ego_main_bonus(s, A, NAMES)[0] - 2.0) < 1e-9
    assert abs(score.ego_main_bonus(s, OFF, NAMES)[0] - 1.0) < 1e-9


def test_main_target_bonus_is_not_in_the_extra_target_share():
    # 착영휘도 가중치 3: 메인 타겟은 1 + 0.3 + 2.0 = 3.3배, 추가 대상 몫(0.6)은 메인 타겟 보너스 없이 1.3배
    m = score.ego_skill_metrics(awk(20509), A, None, NAMES)
    assert m["atk_weight_cond"] == 3
    assert abs(m["dmg_total_cond"] - m["dmg_cond"] * (1 + EXTRA * 1.3 / 3.3)) < 1e-6
    off = score.ego_skill_metrics(awk(20509), OFF, None, NAMES)
    assert off["dmg_cond"] < m["dmg_cond"]


def test_random_single_target_coins_get_no_aoe_value():
    # 엄숙한 애도 (이상 [광역 난사], 그레고르 '코인을 굴릴 때, 공격 대상 중에 하나를 무작위로 선택해 공격'):
    # 코인 하나가 대상 하나만 치므로 대상이 늘어도 총 피해는 같다
    for i in (20109, 21207):
        s = awk(i)
        assert score.ego_random_target(s)
        m = score.ego_skill_metrics(s, A, None, ())
        assert m["atk_weight_cond"] == 3 and m["dmg_cond"] > 0
        for tag in ("sp45", "sp0", "cond"):
            assert abs(m[f"dmg_total_{tag}"] - m[f"dmg_{tag}"]) < 1e-9
    assert not score.ego_random_target(awk(20810))


def test_ally_target_bonus_is_not_enemy_damage():
    # 흉탄 이상 1번 코인 '메인 타겟이 아군이면, [찢어진 추억]당 피해량 +15% (최대 105%)': 아군을 쏠 때만 붙는다
    _, coins, _, _ = score.ego_text_mods(awk(20107), (), None, A)
    assert abs(coins[0][1] + 1.05) < 1e-9
    m = score.ego_skill_metrics(awk(20107), A, None, ())
    c1 = awk(20107)["coins"][0]
    assert c1["cond_dmg"] == 1.05   # 입력은 그대로


def test_sub_target_only_coin_counts_only_in_the_extra_share():
    # 흉탄 이상: 1번 코인은 메인 타겟만, 2번 코인은 서브 타겟만 맞는다. 한 대상(메인) 피해 = 1번 코인,
    # 총 피해 = 1번 코인 + 추가 대상 몫(0.6) x 2번 코인
    m = score.ego_skill_metrics(awk(20107), A, None, ())
    assert m["dmg_sub_cond"] > 0
    assert abs(m["dmg_cond"] - m["dmg_main_cond"]) < 1e-9
    assert abs(m["dmg_total_cond"] - (m["dmg_main_cond"] + EXTRA * m["dmg_sub_cond"])) < 1e-6
    assert abs(m["dmg_total_sp45"] - (m["dmg_main_sp45"] + EXTRA * m["dmg_sub_sp45"])) < 1e-6


def test_plain_and_single_target_skills_keep_their_totals():
    # 파도의 만가: 대상 1명 갈래 그대로 (광역 1배). 삼천대세계: 대상 여럿 갈래, 한 대상 피해 x 1.6
    m = score.ego_skill_metrics(awk(20810), A, None, ())
    assert m["tg_branch"] == "대상 1명" and abs(m["dmg_total_cond"] - m["dmg_cond"]) < 1e-9
    m = score.ego_skill_metrics(awk(20409), A, None, ())
    assert m["tg_branch"] == "대상 여럿" and abs(m["dmg_total_cond"] - m["dmg_cond"] * score.aoe_mult(7, A)) < 1e-6
    # 구멍 뫼르소: 1번 코인(메인 타겟만)의 '처음 사용한 코인이면' 보너스는 재사용 4번에도 붙는다 (2026-12-11 사용자 확인)
    s = awk(20510)
    m = score.ego_skill_metrics(s, A, None, ())
    assert m["reuse_cond"] == 4.0
    assert abs(m["dmg_main_cond"] - 5 * 2.0 * 14.85) < 1e-6
