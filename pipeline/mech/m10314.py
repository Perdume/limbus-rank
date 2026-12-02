"""검지 대행자 - 개화 E.G.O::대행 돈키호테: 검지 지령 (m10115 와 같고, 해금 II 뒤에도 지령마다 [지령의 가호] 3)."""
from . import m10115 as _B

NOTE = _B.NOTE.replace("[해금 - II]부터는 이번 턴에 [대행 [헤르메스]]가 9가 되었을 때만 [지령의 가호] 3 (정신력 4 회복). ", "")
SOURCES = _B.SOURCES
OWNS = _B.OWNS
turn_start = _B.turn_start


def turn_end(cx):
    return _B.turn_end(cx, two_stage=False)
