"""인격별 메커니즘 스크립트 (2026-12-02 사용자 지시 "메커니즘을 스크립트로 따로 짜").

공통 규칙(sim.py 의 설명문 해석)으로 읽지 못하는 그 인격만의 메커니즘을 mech/m<인격 id>.py 에 짠다.
공통 규칙이 먼저 돌고, 스크립트는 남는 몫만 더한다. 모듈에 둘 수 있는 것 (모두 선택):

  NOTE      한 줄 설명 (README·검토용)
  SOURCES   {"me": {자원, ...}, "tg": {...}}: 스크립트가 장부에 넣는 자원. 이 자원을 보는 조건을 '해석 못 함'으로 돌리지 않게 한다
  OWNS      {자원, ...}: 스크립트가 값을 직접 정하는 자원. 설명문의 획득·부여 이벤트에서 뺀다
  setup(cx)                         시행(8턴 전투) 시작
  turn_start(cx)                    턴 시작 (팀 공급·정의 효과 뒤, 이벤트 앞)
  skill_use(cx, skill)              스킬 사용 시 (합 전)
  coin_hit(cx, skill, i, head, crit)  코인 i 적중 뒤
  attack_end(cx, skill)             공격 종료
  turn_end(cx)                      턴 종료 (키워드 발동·감소 앞)

훅은 피해 수를 돌려주면 그 턴 직접 피해에 더한다 (None 이면 0). cx 는 Ctx: me, tg (sim.Unit), rnd, turn, mem (시행마다 비는 dict),
won (이번 턴 합 승리 여부), kw (키워드 피해로 더할 몫, 훅이 cx.kw += x 로 쓴다).
"""
import importlib
import os
import re

_DIR = os.path.dirname(os.path.abspath(__file__))


class Ctx:
    def __init__(self, me, tg, rnd):
        self.me, self.tg, self.rnd = me, tg, rnd
        self.turn = 0
        self.mem = {}
        self.won = False
        self.kw = 0.0


def load():
    out = {}
    for f in sorted(os.listdir(_DIR)):
        m = re.match(r"m(\d+)\.py$", f)
        if m:
            out[int(m.group(1))] = importlib.import_module(f"mech.m{m.group(1)}")
    return out


MECHS = load()


def get(ident_id):
    return MECHS.get(ident_id)
