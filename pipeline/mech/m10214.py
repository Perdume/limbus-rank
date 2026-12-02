"""검지 수행자: 【쪽지】 파우스트: 검지 지령 (m10115 와 같고, [해금] 단계 없이 지령마다 [지령의 가호] 3)."""
from . import m10115 as _B

NOTE = ("턴 시작 시 조작 슬롯의 기본 공격 스킬(최대 2개)에 [지령 표식]: 시뮬은 한 턴에 스킬 하나라 쓰는 스킬에 늘 표식이 있다고 본다 (가정). "
        "보스 한 명이라 메인 타겟에 늘 [지령 대상] -> 지령 수행 시 정신력 8 회복, [지령의 가호] 3 (최대 9)")
SOURCES = {"me": {_B.MARK, _B.GRACE}}
OWNS = {_B.GRACE}
turn_start = _B.turn_start


def turn_end(cx):
    return _B.turn_end(cx, two_stage=False)
