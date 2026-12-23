"""2026-12-23 거울 던전 인격 점수 (사용자 카드 "둘 다 시험 계산": 바탕을 종합 점수로 바꾸고 기프트 몫을 4분의 1로).
점수 = 종합 점수 + K x ln(상점 스킬 교체 이득) + 기프트 몫 비중 x K x (ln 기프트 배율 − c0). 기대값은 손으로 계산했다."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import score  # noqa: E402


def test_mirror_points_add_up_from_overall_score():
    """종합 1.2, 스킬 교체로 시뮬 피해 +10%, 기프트 ln 배율이 평균보다 2 높은 인격, K = 0.8, 비중 1/4:
    교체 0.8 x ln 1.1 = 0.0762 → 0.076, 기프트 0.25 x 0.8 x 2 = 0.4, 합 1.676."""
    got = score.mirror_points({"score_holistic": 1.2, "md_swap_gain": 0.1}, lg=5.3, c0=3.3, k=0.8, share=0.25)
    assert got == {"md_swap_pts": 0.076, "gift_pts_id": 0.4, "score_mirror_gift": 1.676}


def test_mirror_points_without_swap_or_gift_edge_equal_overall_score():
    """교체가 없고 기프트 배율이 평균이면 거울 던전 점수는 종합 점수 그대로다."""
    got = score.mirror_points({"score_holistic": -0.35, "md_swap_gain": 0.0}, lg=3.3, c0=3.3, k=0.8, share=0.25)
    assert got == {"md_swap_pts": 0.0, "gift_pts_id": 0.0, "score_mirror_gift": -0.35}


def test_gift_share_is_a_quarter():
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    assert cfg["assumptions"]["mirror_gift_share"] == pytest.approx(0.25)
