"""인격별 메커니즘 스크립트 (2026-12-02 사용자 지시 "메커니즘을 스크립트로 따로 짜").

공통 규칙(sim.py 의 설명문 해석)으로 읽지 못하는 그 인격만의 메커니즘을 mech/m<인격 id>.py 에 짠다.
공통 규칙이 먼저 돌고, 스크립트는 남는 몫만 더한다. 모듈에 둘 수 있는 것 (모두 선택):

  NOTE      한 줄 설명 (README·검토용)
  SOURCES   {"me": {자원, ...}, "tg": {...}}: 스크립트가 장부에 넣는 자원. 이 자원을 보는 조건을 '해석 못 함'으로 돌리지 않게 한다
  OWNS      {자원, ...}: 스크립트가 값을 직접 정하는 자원. 설명문의 획득·부여 이벤트에서 뺀다
  USED      {자원, ...}: "소모한 [X]" 값을 스크립트가 정하는 자원. skill_use 에서 cx.spent[X] = 값 으로 넣는다
  REAL      {조건 키, ...}: 모형이 자원을 다 넣어도 8턴 안에 못 채우는 조건. '한 번도 안 채워짐'이어도 절반으로 돌리지 않는다
  GIFT_TAGS {스킬 id: {태그, ...}}: 기프트 조건용 스킬 태그(giftfx.skill_tags)에 더할 것. 원문이 스킬 밖(패시브)에서 그 스킬을 '…하는 스킬로 취급'할 때
  TEXT(ident)                       설명문 고쳐 쓰기 (사본을 받아 제자리에서 바꾸거나 고친 사본을 돌려준다). 원문 꼴이 그 인격 하나뿐이라 공통 규칙으로 읽지 않을 때
  setup(cx)                         시행(8턴 전투) 시작
  turn_start(cx)                    턴 시작 (팀 공급·정의 효과 뒤, 이벤트 앞)
  pick(cx, skill)                   이번 턴 쓸 스킬을 정한 뒤 (손패·'…로 발동' 강화형 뒤): 바꿔 쓸 스킬(cx.byid 의 스킬)을 돌려주면 그 스킬로 (None 이면 그대로, 2026-12-12)
  skill_use(cx, skill)              스킬 사용 시 (합 전)
  coin_hit(cx, skill, i, head, crit)  코인 i 적중 뒤
  attack_end(cx, skill)             공격 종료
  turn_end(cx)                      턴 종료 (키워드 발동·감소 앞)

훅은 피해 수를 돌려주면 그 턴 직접 피해에 더한다 (None 이면 0). cx 는 Ctx: me, tg (sim.Unit), rnd, turn, mem (시행마다 비는 dict),
won (이번 턴 합 승리 여부), kw (키워드 피해로 더할 몫, 훅이 cx.kw += x 로 쓴다),
spent (이번 스킬 소모 장부 {자원: 양}, skill_use 때 비어 있고 규칙 판정이 "소모한 [X]" 로 읽는다),
hurt (이번 턴 피격 여부), hpmax (최대 체력; 현재 체력은 me.hp, 2026-12-07 체력 장부),
hand (skill_use 때 손에 남은 스킬 목록), discard(card) ([버림]: 그 스킬을 손에서 빼 다음 턴에 새로 뽑게 함, 2026-12-11).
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
        self.spent = {}
        self.hurt = False     # 이번 턴에 적 코인에 맞았는가 (2026-12-07 체력 장부)
        self.hpmax = 100.0    # 최대 체력 (자신 체력은 me.hp)
        self.hand = []        # skill_use 때 손에 남은 스킬 (쓴 스킬은 빠짐, 2026-12-11)
        self.discard = lambda card: None   # [버림]: 손에 남은 스킬을 패널에서 뺌, 이번 덱 순환에서 빠짐 (sim 이 채움)
        self.byid = {}        # 스킬 id -> 스킬 (pick 훅용, sim 이 채움)
        self.xlog = None      # 강화·추가 스킬 사용 기록 [(스킬, 턴)] (sim 이 채움, extra_hit.hit 이 더함, 2026-12-12)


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
