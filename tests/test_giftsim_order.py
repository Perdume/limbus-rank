"""편성 순서 고르기 (pipeline/giftsim.best_order), 2026-12-04 사용자 "최적의 출전 순서를 정해야돼"."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
import giftsim as GS  # noqa: E402


def _w(ia=None, rows=None):
    GS.W.clear()
    GS.W["rows"] = rows or {}
    GS.W["GV"] = type("GV", (), {"IA": ia or {}})()


def test_slot_gift_user_takes_that_slot():
    _w()
    team = [1, 2, 3]
    f = {(i, n, False): 1.0 for i in team for n in (1, 2, 3)}
    f[(3, 1, False)] = 5.0   # 3 은 1번 자리 전용 기프트를 받을 때 훨씬 셈
    f[(1, 3, False)] = 2.0
    sl = GS.best_order(team, f)
    assert sl[3] == 1 and sl[1] == 3


def test_role_model_goes_to_slowest_fixer():
    _w(ia={1: {"해결사": 1}, 2: {"해결사": 1}})
    team = [1, 2, 3]
    f = {(i, n, fl): 1.0 for i in team for n in (1, 2, 3) for fl in (False, True)}
    for n in (1, 2, 3):
        f[(2, n, True)] = 4.0   # 2 가 편성 순서가 가장 느린 해결사면 롤모델을 받음
    sl = GS.best_order(team, f)
    assert sl[2] > sl[1]
    assert GS.fixer_last(team, GS.entry_slots(sl)) == 2


def test_pair_identity_takes_two_seats():
    _w(rows={9: {"pair_ids": "91/92"}})
    team = [9, 1]
    assert GS.seats(team) == [(9, 0), (9, 1), 1]
    f = {(x, n, False): 1.0 for x in GS.seats(team) for n in (1, 2, 3)}
    f[(1, 2, False)] = 3.0
    es = GS.entry_slots(GS.best_order(team, f))
    assert es[1] == 2 and sorted(es[9]) == [1, 3]


def test_team_buff_holder_takes_its_slot():
    """편성 자리 인격이 팀원에게 주는 효과 (AURA): 그 인격이 그 번호일 때 팀원 피해는 fa."""
    _w()
    team = [1, 2, 3]
    f = {(i, n, False): 1.0 for i in team for n in (1, 2, 3)}
    f[(2, 2, False)] = 1.2   # 2 는 2번 자리를 조금 더 좋아함
    fa = {(i, n, False): 1.3 for i in team for n in (1, 2, 3)}   # 1 이 2번이면 팀원 각각 +0.3
    sl = GS.best_order(team, f, fa, (1, 2))
    assert sl[1] == 2
    assert GS.best_order(team, f)[2] == 2
