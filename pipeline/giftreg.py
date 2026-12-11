"""거울 던전 기프트 효과 장부 2 (2026-12-04 사용자 "아직 전체를 조사한건 아닐텐데"): giftfx.py 가 직접 넣은 61개 밖의 기프트.

REG[기프트 id](R, lv, g) -> {훅 이름: 함수}. R 은 giftfx.GiftRun (인격 하나, 덱 하나, 시행 하나).
훅 (GiftRun 이 부르는 자리):
  begin()                       시행 시작
  start(turn) -> kw             턴 시작 (속도가 정해진 뒤). 돌려준 값은 키워드 피해
  use(s)                        스킬 사용
  mods(s, o, turn)              위력·레벨·피해량 (o: coin/final/base/clash/dmg/lvl)
  post(s, rounds, left) -> (피해량, 레벨)   합이 끝나고 공격하기 전 ("합 승리 시 피해량", "일방 공격 시"). rounds 0 = 일방 공격
  clash(won, rounds) -> kw      합 뒤 (R.left = 남은 코인 수)
  coin(s, i) -> 피해량           코인별 피해량
  static(s) -> 내성 몫           정적 배율의 내성 몫 (위키 Damage Formula: 더하기)
  crit(s) -> 치명타 몫           치명타 피해량 증가
  hit(s, i, head, crit, d) -> (직접 피해, 키워드 피해)
  aend(s) -> kw                 공격 종료
  send(s) -> kw                 스킬 종료 (모든 aend 뒤, 한 잔 더! 의 돌려받기)
  end(turn) -> kw               턴 종료 (화상 발동 전)
  add(k, pot, cnt, s, reps) -> (pot, cnt)   스킬 효과(팀원 공급 포함)로 대상에게 거는 상태 가로채기. s None = 팀원
  madd(k, pot, cnt) -> (pot, cnt)           스킬 효과로 자신이 얻는 자원 ([호흡]·[충전])
  tick(k, n) -> True 면 기본 감소 대신 처리함
  burn(pot) -> 추가 피해          대상 [화상] 발동
  tburst() -> kw                진동 폭발
  amp() -> kw                   대상 [진폭 변환]·[진폭 얽힘] (스킬 효과든 기프트 효과든, GiftRun.on_amp)
셈 규칙 (giftfx 와 같음): 덱 전체에 한 번 생기는 피해는 출전 인원 몫(R.share = 1/7), 대상에게 걸리는 상태는 팀 전체가 건 것으로(대상은 하나),
"무작위 아군 하나"는 1/7 확률, "편성 N번 전용"은 편성 순서(R.slot). 적 처치·사망·퇴각, 회복·보호막·방어, E.G.O 스킬·자원, 상점·재화는 SKIP.
"""
import math
import re

from giftval import SPECIAL_ST, sdesc

REG = {}
SKIP = {}
OWNERS = {}   # 기프트 id -> 그 기프트가 이름으로 짚는 인격 id (data/gifts.json identities)


def owners(g):
    if not OWNERS:
        import json
        import os
        f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "gifts.json")
        OWNERS.update({x["id"]: set(x.get("identities") or []) for x in json.load(open(f, encoding="utf-8"))["gifts"]})
        OWNERS.setdefault(0, set())
    return OWNERS.get(g, set())


def owners_title(i):
    """인격 id -> 칭호 (data/identities.json): 편성 id 로 짝을 찾는 기프트 (비어있는 검좌대)."""
    if not TITLES:
        import json
        import os
        f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "identities.json")
        TITLES.update({x["id"]: x.get("title_kr") or "" for x in json.load(open(f, encoding="utf-8"))})
        TITLES.setdefault(0, "")
    return TITLES.get(i)


TITLES = {}


def reg(*gids):
    def deco(f):
        for g in gids:
            REG[g] = f
        return f
    return deco


def skip(reason, *gids):
    for g in gids:
        SKIP[g] = reason


# ── 피해와 무관하거나 시뮬 밖 ──
skip("재화·상점·보상", 9040, 9078, 9079, 9080, 9185, 9186, 9187, 9188, 9189, 9190, 9191, 9799)
skip("E.G.O 자원·E.G.O 스킬", 9002, 9006, 9021, 9037, 9058, 9068, 9105, 9110, 9116, 9121, 9126, 9131, 9136, 9153, 9207, 9266, 9439, 9712)
skip("회복·보호막·방어", 9004, 9017, 9028, 9039, 9071, 9076, 9077, 9118, 9133, 9192, 9209, 9232, 9284, 9707, 9733, 9737, 9739, 9754,
     9756, 9777, 9794, 9801, 9808, 9810, 9822, 9824, 9226, 9840)
skip("적 처치·사망·퇴각·대기 해제", 9012, 9030, 9087, 9111, 9154, 9181, 9236, 9273, 9438, 9758, 9769, 9779, 9787, 9811, 9432)
skip("저주·변하는 기프트", 9227, 9229, 9231, 9294)   # 기사의 긍지 9295 는 볼품없는 긍지가 바뀐 뒤의 좋은 기프트라 아래 장부에 (2026-12-07 범용 점검)
skip("적 여럿 조건 (시뮬은 보스 하나)", 9173)
skip("회복·보호막·방어", 9269)
# 2026-12-07 범용 점검: 거짓 광배 9752 [참선], 묵시적 계약 갱신 9766 [의뢰 대상], 꼬미의 작은 선물 9830 [배고픔]·[비상용 사탕],
# 아직 따뜻한 커피 9241 은 효과 정의가 원본 데이터(KR_Bufs*.json)에 있어 장부로 옮겼다
skip("시뮬에 없는 고유 효과", 9250, 9297, 9805, 9814, 9781)   # 범작 9223 은 2026-12-07 출혈 점검에서 장부로 옮김


# ── 공통 ──
def at(s):
    return s.get("atk_type_kr")


def sin(s):
    return s.get("sin_kr")


def nc(s):
    return max(1, len(s["coins"]))


def addc(s):
    return s["coins"][0]["op"] == "ADD"


def basic(s):
    return s.get("skill_type", "SKILL") == "SKILL"


def slot(s):
    return s.get("slot") or ""


def pw(o, s, coin_v, sub_v):
    """더하기 코인 스킬은 코인 위력 +coin_v, 빼기 코인 스킬은 기본 위력 +(sub_v/코인 수) (최소 1, 버림)."""
    if addc(s):
        o["coin"] += coin_v
    else:
        o["base"] += max(1, sub_v // nc(s))


def cnt_kw(s, kr):
    """스킬이 그 상태의 '횟수'를 다룸 (부여·증가·소모)."""
    return bool(re.search(kr + r"\W{0,2}\s?횟수", sdesc(s)))


def consumes(s, kr):
    return bool(re.search(kr + r"\W{0,2}\s?횟수[^\n.]{0,15}소모|소모[^\n.]{0,8}" + kr, sdesc(s)))


def n_type(R, t):
    """인격이 가진 그 공격 유형의 기본 공격 스킬 수 (같은 스킬은 하나)."""
    return sum(1 for s in R.ident["skills"] if basic(s) and s.get("def_type") == "ATTACK" and at(s) == t)


def heads_e(R):
    return 0.5 + R.me.sp / 100   # 코인 앞면 확률 (sim.heads_p 와 같은 식, 근사)


def broken(R):
    """원문 "흐트러짐, 사기저하, 패닉 상태" (2026-12-11 Gemini 대조: 흐트러짐만 봤다). 사기저하·패닉은 대상 정신력 -25 이하 (파란 별조각·미적 감각과 같은 가정)."""
    return bool(R.tg.state.get("흐트러짐")) or R.tsp() <= -25


def first_turn(turn):
    return turn == 0


KWS = ("화상", "출혈", "진동", "파열", "침잠")
# 특수 출혈 (키워드 사전 "- 특수 출혈"): 시뮬은 [못]·[홍매화]·[바늘못]을 한국어 이름으로, 데이터 버프는 원본 id 로 건다
SP_BL = {"못", "홍매화", "바늘못", "박제 상태", "NailPersonality", "RedApricotBlossom", "NiddlePinAlly", "NiddlePinnedAlly"}


def bleed_app(k, pot, cnt):
    """원문 "[출혈] 위력 또는 특수 출혈을 부여할 때" (2026-12-11 Gemini 대조: 출혈성 쇼크·치사랑·조각난 칼날·녹슨 커터 나이프가 [못] 같은 특수 출혈을 빼고 봤다)."""
    return (k == "Laceration" and pot > 0) or (k in SP_BL and (pot > 0 or cnt > 0))
AMP_SK = re.compile(r"\[진동 - [^\[\]]+\]\s*(?:으)?로\s*\[진폭 (?:변환|얽힘)\]")   # 스킬이 거는 진폭 변환·얽힘 (sim.AMP_RE 와 같은 줄)


def amp_skill(s):
    return bool(AMP_SK.search(sdesc(s)))


OWN_VIB = re.compile(r"자신(?:의|이)?\s*(?:보유한\s*)?\[진동\]\s*횟수[^\n.]{0,15}소모")
KWK = {"화상": "Combustion", "출혈": "Laceration", "진동": "Vibration", "파열": "Burst", "침잠": "Sinking"}


# ══ 범용 ══
@reg(9007)
def g9007(R, lv, g):   # 주홍 나방떼: 턴 시작, 직전 턴 처음 피해 준 공격 스킬 피해 절반 고정 피해 (팀 한 번 -> 몫)
    def start(turn):
        v = R.v.get("prev_dmg", 0.0)
        R.v["prev_dmg"] = 0.0
        return 0.5 * v * R.share if turn else 0.0

    def aend(s):
        R.v["prev_dmg"] = R.v.get("prev_dmg", 0.0) or R.k.get("dealt", 0.0)
    return {"start": start, "aend": aend}


@reg(9010)
def g9010(R, lv, g):   # 블러디 가젯: 무작위 아군 1 (++ 2) [피해량 증가] 2, 색욕 보유 아군 먼저 +1/+2
    k = 2 if lv == 2 else 1
    nl = R.T.get("죄악:색욕", 0)
    if R.ia.get("죄악:색욕"):
        p, v = min(1.0, k / max(1, nl)), 2 + (1, 2, 2)[lv]
    else:
        p, v = max(0, k - nl) / max(1, 7 - nl), 2

    def start(turn):
        if R.rnd.random() < p:
            R.me.add("피해량 증가", v)
    return {"start": start}


@reg(9011)
def g9011(R, lv, g):   # 여우비: 나태 완전 공명을 일으키거나 가중치 2 이상 스킬을 쓰면 전투 시작 아군 전체 스킬 위력 +2
    # 2026-12-07 범용 점검: 내 스킬이 아니면 60% (가정) 대신, 팀원이 이번 턴 가중치 2 이상 스킬을 쓸 확률(스킬 덱 비율, 팀원 합)과
    # 나태 공명 확률(R.resp). 가중치 2 이상 공격 스킬은 데이터에 7개(인격 6명)뿐이라 대개 공명 쪽이다
    p = 1 - (1 - R.resp("나태")) * math.exp(-R.mates("가중치2비율"))

    def mods(s, o, turn):
        if (s.get("atk_weight") or 1) >= 2 or R.t.setdefault("w2", R.rnd.random() < p):
            o["final"] += 2
    return {"mods": mods}


@reg(9014)
def g9014(R, lv, g):   # 녹슨 기념 주화: 턴에 처음 쓰인 아군 단일 코인 공격 스킬을 한 번 더
    # 내가 처음일 확률 = 팀원마다 (이번 턴 단일 코인 스킬을 내 앞에서 쓰지 않을 확률) 의 곱: 단일 코인 스킬 덱 비율 x 먼저 칠 확률 0.5 (가정).
    # 전에는 1/(단일 코인 스킬이 있는 인격 수) 라 팀원이 그 턴에 단일 코인 스킬을 안 쓰는 경우가 빠져 낮았다 (2026-12-07 범용 점검)
    p = math.exp(-0.5 * R.mates("단일코인비율"))

    def mods(s, o, turn):
        if nc(s) == 1 and R.rnd.random() < p:
            o["dmg"] += 1.0
    return {"mods": mods}


@reg(9022)
def g9022(R, lv, g):   # 환상통: 가중치 1 스킬 피해량 +15%. 우울 완전 공명이면 [공격 레벨 증가] 2
    p = R.resp("우울")

    def mods(s, o, turn):
        if (s.get("atk_weight") or 1) == 1:
            o["dmg"] += 0.15
        if R.t.setdefault("res", R.rnd.random() < p):
            o["lvl"] += 2
    return {"mods": mods}


@reg(9025)
def g9025(R, lv, g):   # 잿빛 코트: 가중치 2 이상 스킬 적중 피해량 +20%
    def mods(s, o, turn):
        if (s.get("atk_weight") or 1) >= 2:
            o["dmg"] += 0.2
    return {"mods": mods}


@reg(9026)
def g9026(R, lv, g):   # 대기만성형 타투: 단일 코인 또는 오만 스킬 적중(코인마다) -> 다음 턴 [공격 레벨 증가] 2 (최대 5). [방어 레벨 증가] 는 방어
    def hit(s, i, head, crit, d):
        if len(s["coins"]) == 1 or sin(s) == "오만":
            R.next_cap("공격 레벨 증가", 2, 5)
            R.next_cap("방어 레벨 증가", 2, 5)   # 방어는 시뮬 밖이지만 뱀 허물이 공격 레벨로 바꾼다 (2026-12-11)
    return {"hit": hit}


@reg(9035)
def g9035(R, lv, g):   # 저주 인형: 턴 시작 적 전체 질투 피해 3/4/5 (팀 한 번 -> 몫), 체력 33/50% 미만이면 [위력 감소]
    def start(turn):
        if R.tg.state.get("체력%", 100) < (33, 50, 50)[lv]:
            R.raw("공격 위력 감소", (1, 1, 2)[lv])
        return (3, 4, 5)[lv] * R.share
    return {"start": start}


@reg(9038)
def g9038(R, lv, g):   # 환상 사냥: 집중 전투 입장 시 아군 전체 [피해량 증가] 2
    def start(turn):
        if turn == 0 and R.v["focus"]:
            R.me.add("피해량 증가", 2)
    return {"start": start}


@reg(9085)
def g9085(R, lv, g):   # 비밀 유지 서약서: 무작위 아군 하나 피해량 +10%, 적중마다 +10% (최대 40%) x 1/7.
    # 효과가 풀리면 쌓인 피해량째 다음 아군에게 넘어가므로 첫 턴(10 -> 40, 평균 25%) 뒤로는 40% (2026-12-07 범용 점검)
    def mods(s, o, turn):
        o["dmg"] += (0.25 if turn == 0 else 0.4) * R.share
    return {"mods": mods}


@reg(9208)
def g9208(R, lv, g):   # 인연 얽힘: 완전 공명 7 이상이면 이번 턴 최종 위력 +5 (전투당 1회)
    # 출전 7명이 모두 같은 죄악 스킬을 낸 턴 (2026-12-11 공명 확률: 전에는 시뮬 본체 공명 단계가 6 까지라 한 번도 안 켜짐)
    p = max(R.resp(x, 7) for x in ("분노", "색욕", "나태", "탐식", "우울", "오만", "질투"))

    def mods(s, o, turn):
        if not R.v.get(g) and R.t.setdefault(("res", g), R.rnd.random() < p):
            R.v[g] = 1
            o["final"] += 5
    return {"mods": mods}


@reg(9219)
def g9219(R, lv, g):   # 만능 도구: 같은 공격 유형 적중 12/9/6회마다 그 유형 물리 내성 +0.1 (최대 0.3). 팀 적중은 턴당 7명 x 2.5코인을 유형 비율로
    thr = (12, 9, 6)[lv]
    tot = sum(R.T.get(t, 0) for t in ("참격", "관통", "타격")) or 1   # 덱에서 그 유형이 주력(공격 스킬 2개 이상)인 인격 수

    def static(s):
        hits = R.turn * 7 * 2.5 * R.T.get(at(s) or "", 0) / tot
        return min(0.3, 0.1 * int(hits // thr))
    return {"static": static}


@reg(9225)
def g9225(R, lv, g):   # 거미줄: 수비 스킬을 쓴 다음 턴 스킬 3 피해량 +10/15/20% (수비 스킬은 턴의 30%, 가정)
    def mods(s, o, turn):
        if slot(s) == "S3":
            o["dmg"] += (0.1, 0.15, 0.2)[lv] * 0.3
    return {"mods": mods}


@reg(9249, 9431)
def g9249(R, lv, g):   # 바이올린 (편성 5·6번): 합 승리·스킬 사용 [공격 레벨 증가] 1, 타격 +10%, 합 승리 피해량 +(합 횟수 x 6)% (최대 30%)
    ok = R.slot in (5, 6)
    hp_ok = lambda: g == 9249 or R.me.state.get("체력%", 100) <= (45, 65, 65)[lv]

    def mods(s, o, turn):
        if not ok:
            return
        if g == 9249:
            o["lvl"] += 1
            if at(s) == "타격":
                o["dmg"] += 0.1
        elif R.me.state.get("체력%", 100) <= (20, 40, 40)[lv]:
            o["lvl"] += 1

    def post(s, rounds, left):
        if not ok or not rounds or not left:
            return None
        if g == 9249:
            return (min(0.3, 0.06 * rounds), 1) if hp_ok() else None
        # 부서진 바이올린 (2026-12-11 Gemini 대조): "5합 이상 합 승리 피해량 +(합 횟수 x2/x3)%" 는 체력 조건 없는 따로 문단 (+·++),
        # 합 승리 [공격 레벨 증가] 1 은 체력 45/65% 이하일 때, 20/40% 이하면 "효과를 대신하여" 스킬 사용 시 (mods) 라 합 승리 몫은 없음
        low = R.me.state.get("체력%", 100) <= (20, 40, 40)[lv]
        d = min((0, 0.2, 0.3)[lv], (0, 0.02, 0.03)[lv] * rounds) if rounds >= 5 else 0
        return d, (1 if hp_ok() and not low else 0)
    return {"mods": mods, "post": post}


@reg(9276)
def g9276(R, lv, g):   # 백자연적 (편성 1번): 다음 턴 [신속] 2, 적보다 빠르면 속도 차이당 피해량 +3% (최대 30%)
    if R.slot != 1:
        return {}

    def mods(s, o, turn):
        o["dmg"] += min(0.3, 0.03 * max(0, R.spd_diff()))

    def end(turn):
        R.me.add("신속", 2, nxt=True)
    return {"mods": mods, "end": end}


@reg(9285)
def g9285(R, lv, g):   # 탄산 음료: 스스로 회복을 시도한 다음 턴 피해량 +10%, [공격 레벨 증가] (회복량/10, 최대 6): 회복 20 가정
    if not R.heal:
        return {}

    def mods(s, o, turn):
        if turn:
            o["dmg"] += 0.1
            o["lvl"] += 2
    return {"mods": mods}


EMU_WIN = 0.55   # 롤모델: 팀원이 한 턴에 기본 공격 스킬로 합에서 이길 확률 (가정)


@reg(9292)
def g9292(R, lv, g):   # 롤모델: 해결사 2인 이상. 편성 순서가 가장 느린 해결사가 [본받는 자세], 해결사 2명당 턴 시작 아군 해결사 정신력 2
    # 2026-12-07 범용 점검: [본받는 자세] 정의(KR_Bufs-walpu10 Emulation)대로 쌓고(자기 합 승리 2, 기본 공격 적중 1,
    # 팀원 기본 공격 합 승리 2 / 같은 소속이면 4, 최대 30) 10·20 문턱(합 위력·코인 위력 +1)을 넣었다.
    # '서로 다른 소속 3인 이상' 효과는 해결사 소속이 세 갈래 이상일 때만 (전에는 같은 소속 3인이 아니면 다 줬다)
    nf = R.T.get("해결사", 0)
    if nf < 2:
        return {}
    h = {}
    if R.ia.get("해결사"):
        def start0(turn):
            R.me.sp = min(45, R.me.sp + 2 * (nf // 2))
        h["start"] = start0
    if not R.info.get("fixer_last"):
        return h
    same = R.T.get("해결사같은소속", 0) >= 3
    diff = R.T.get("해결사소속수", 0) >= 3
    m = min(6, max([R.ta.get(a, 0) for a in R.assoc] or [1]) - 1)   # 같은 소속 팀원 수
    team_gain = EMU_WIN * (2 * (6 - m) + 4 * m)

    def emu(v):
        R.v["emu"] = min(30, R.v.get("emu", 0) + v)

    def start(turn):
        if R.ia.get("해결사"):
            R.me.sp = min(45, R.me.sp + 2 * (nf // 2))
        if turn:
            emu(team_gain)   # 지난 턴 팀원 합 승리 몫

    def clash(won, rounds):
        if won and rounds:
            emu(2)

    def mods(s, o, turn):
        if not basic(s):
            return
        e = R.v.get("emu", 0)
        o["dmg"] += min(0.3, 0.01 * e)
        if e >= 10:
            o["clash"] += 1
        if e >= 20 and s["coins"][0]["op"] == "ADD":
            o["coin"] += 1
        if same:
            o["dmg"] += min(0.15, 0.03 * nf)
        if diff and R.q((g, "pw"), 2):
            o["final"] += 1

    def hit(s, i, head, crit, d):
        if basic(s):
            emu(1)
            if diff and R.q(g, 2):
                R.raw("취약", 1)
    return {"start": start, "clash": clash, "mods": mods, "hit": hit}


@reg(9241)
def g9241(R, lv, g):   # 아직 따뜻한 커피 [편성 1번 전용]: 공격 스킬을 쓴 턴 종료 정신력 5, 그 뒤 정신력 최대이고 로보토미(L사) 소속이면 다음 턴 [더하기 코인 강화] 1
    # 2026-12-07 범용 점검: '고유 효과'로 빠져 있었다. 영문 원문은 '최대 체력'이라 다르지만 한국어 원문(정신력)대로
    if R.slot != 1:
        return {}

    def use(s):
        if s.get("def_type") == "ATTACK":
            R.t[g] = 1

    def end(turn):
        if R.t.get(g):
            R.me.sp = min(45, R.me.sp + 5)
            if R.me.sp >= 45 and "L사" in R.assoc:
                R.me.add("더하기 코인 강화", 1, nxt=True)
    return {"use": use, "end": end}


@reg(9295)
def g9295(R, lv, g):   # 기사의 긍지 [편성 1번 전용]: 볼품없는 긍지(저주 9294)가 전투 6승 뒤 바뀌는 기프트. 모든 흐트러짐 구간 제거, [절망을 넘어선 자]:
    # 턴 시작 [공격 위력 증가] 1 ([보호] 2 는 방어), 합 승리 정신력 5 (턴당 2회), 기본 스킬 종료 시 그 스킬이 준 피해의 10% 오만 피해 (KR_Bufs-walpu10 BeyondDespair).
    # 2026-12-07 범용 점검: 저주로 분류해 빠져 있었다. 저주 기간(6승 전)은 다른 저주처럼 셈에 없다
    if R.slot != 1:
        return {}

    def begin():
        R.me.thr = []

    def start(turn):
        R.me.add("공격 위력 증가", 1)

    def clash(won, rounds):
        if won and rounds and R.q(g, 2):
            R.me.sp = min(45, R.me.sp + 5)

    def aend(s):
        return 0.1 * R.k.get("dealt", 0.0) if basic(s) else 0.0
    return {"begin": begin, "start": start, "clash": clash, "aend": aend}


@reg(9302)
def g9302(R, lv, g):   # 서리 온도 [빼기 코인 스킬을 2개 이상 보유한 인격 전용]: 턴 시작 정신력 -15 (-40 아래로는 안 내림),
    # 스킬 3 공격 전 같은 속성 E.G.O 자원 최대 5 소모 -> (소모 x 10)% (3개 쓴다고, 가정).
    # 2026-12-07 범용 점검: 스킬 3 피해 증가도 전용 효과 머리말 아래 (영문 원문 같음). 전에는 모든 인격에 줬다
    if sum(1 for s in R.ident["skills"] if s.get("coins") and any(c.get("op") == "SUB" for c in s["coins"])) < 2:
        return {}

    def start(turn):
        if R.me.sp > -40:
            R.me.sp = max(-40, R.me.sp - 15)

    def mods(s, o, turn):
        if slot(s) == "S3":
            o["dmg"] += 0.3
    return {"start": start, "mods": mods}


@reg(9414)
def g9414(R, lv, g):   # 핏빛 갈기: 분노·색욕 스킬 보유. 이번 턴 피격 없음 -> 다음 턴 [신속] 2, 피격 -> 다음 턴 [속박] 2, 합 위력 +2
    if not (R.ia.get("죄악:분노") or R.ia.get("죄악:색욕")):
        return {}

    def clash(won, rounds):
        if rounds and not won:
            R.t["hurt"] = 1

    def end(turn):
        # "이번 턴에 공격 스킬로 적에게 피해를 받았다면": 합 패배만이 아니라 일방 공격·흐트러진 턴 피격도 (턴 시작보다 체력이 줄었는가,
        # 절경과 같은 판정. 2026-12-11 Gemini 대조)
        if R.t.get("hurt") or getattr(R.me, "hp", 0) < R.t.get("hp0", getattr(R.me, "hp", 0)):
            R.me.add("속박", 2, nxt=True)
            R.v["9414"] = 1
        else:
            R.me.add("신속", 2, nxt=True)

    def mods(s, o, turn):
        if R.v.pop("9414", 0):
            o["clash"] += 2
    return {"clash": clash, "end": end, "mods": mods}


@reg(9419)
def g9419(R, lv, g):   # 생강꽃 가지: 스킬 1·2·3 을 모두 한 번씩 쓸 때마다 턴 시작 [신속] 1, [기본 위력 증가] 1 (최대 3)
    def use(s):
        u = R.v.setdefault("9419u", set())
        u.add(slot(s))
        if {"S1", "S2", "S3"} <= u:
            u.clear()
            R.v["9419n"] = min(3, R.v.get("9419n", 0) + 1)

    def start(turn):   # "다음 턴에 효과 발동": 모은 횟수는 다음 턴 시작부터 (2026-12-11 Gemini 대조: 같은 턴 스킬이 바로 받았다)
        R.v["9419"] = R.v.get("9419n", 0)
        R.me.state["속도"] = R.me.state.get("속도", 0) + R.v["9419"]

    def mods(s, o, turn):
        o["base"] += R.v.get("9419", 0)
    return {"use": use, "start": start, "mods": mods}


@reg(9420)
def g9420(R, lv, g):   # 만화경: 같은 소속 인격 수 -1 만큼 [공격 레벨 증가] (최대 4), 기술해방연합 합 위력 +1
    k = min(4, max([R.ta.get(a, 0) - 1 for a in R.assoc] or [0]))

    def mods(s, o, turn):
        o["lvl"] += k
        if "기술해방연합" in R.assoc:
            o["clash"] += 1
    return {"mods": mods}


@reg(9423)
def g9423(R, lv, g):   # 깨진 안경: 나보다 빠른 적과 합 위력 +1, 승리 시 다음 턴 [공격 레벨 증가] 2 (최대 4)
    def mods(s, o, turn):
        if R.spd_diff() < 0:
            o["clash"] += 1
            R.k["slow"] = 1

    def clash(won, rounds):
        if won and rounds and R.k.get("slow"):
            R.next_cap("공격 레벨 증가", 2, 4)
    return {"mods": mods, "clash": clash}


@reg(9427)
def g9427(R, lv, g):   # 마을을 지킬 작살 (편성 6번): 체력 30/40/50% 미만이면 다음 턴 [공격 위력 증가] 1
    if R.slot != 6:
        return {}

    def mods(s, o, turn):
        if R.me.state.get("체력%", 100) < (30, 40, 50)[lv]:
            o["final"] += 1
    return {"mods": mods}


@reg(9433)
def g9433(R, lv, g):   # 치프 버틀러의 비급서: 가장 느린 적에게 2~6턴 [속박] 5, 합 승리 시 속도 차이 절반 공격 레벨 (최대 3)
    def start(turn):
        if 1 <= turn <= 5:
            R.tg.state["속도"] = R.tg.state.get("속도", 0) - 5

    def post(s, rounds, left):
        d = R.spd_diff()
        if rounds and d > 0:
            R.me.sp = min(45, R.me.sp + d)
            return 0.0, min(3, d // 2)
        return None
    return {"start": start, "post": post}


@reg(9435)
def g9435(R, lv, g):   # 버틀러식 포박술: 체력 비율 가장 높은 아군 (1/7) 이 흐트러진 적에게 피해량 +7.5/10/12.5%
    # 2026-12-11 Gemini 대조: "흐트러짐 단계에 따라 피해량 +7.5%" 는 단계마다 (전에는 1단계 값만), "이전 턴에 흐트러짐에서 회복한 적에게 [속박]" 빠져 있었음
    def mods(s, o, turn):
        if R.tg.state.get("흐트러짐"):
            o["dmg"] += (0.075, 0.1, 0.125)[lv] * max(1, (R.boss or {}).get("stg", 1)) * R.share

    def start(turn):
        st = bool(R.tg.state.get("흐트러짐"))
        if R.v.get("9435p") and not st:
            R.tg.state["속도"] = R.tg.state.get("속도", 0) - (1, 2, 3)[lv]
        R.v["9435p"] = st
    return {"mods": mods, "start": start}


@reg(9703)
def g9703(R, lv, g):   # 탱고 닭양념장: 대상보다 빠르면 합 위력 +(속도/3) (최대 3)
    def mods(s, o, turn):
        if R.spd_diff() > 0:
            o["clash"] += min(3, R.me.state.get("속도", 0) // 3)
    return {"mods": mods}


@reg(9705)
def g9705(R, lv, g):   # 날카로운 실과 바늘: 매 턴 처음 피해를 준 스킬의 (피해량/2) 고정 피해: 내가 이번 턴 가장 먼저 공격할 때
    def aend(s):
        if not R.t.get(g) and not R.tg.state.get("이번 턴 피격"):
            R.t[g] = 1
            return R.k.get("dealt", 0.0) / 2
        return 0.0
    return {"aend": aend}


@reg(9723)
def g9723(R, lv, g):   # 경고장: 턴 종료 가장 빠른 적 다음 턴 [속박] 1 (진동이면 2), [속박] 대상 피해량 +(5 + 속박 x 2.5)% (최대 15%)
    def end(turn):
        R.raw("속박", 2 if R.tg.get("Vibration") else 1, nxt=True)

    def mods(s, o, turn):
        b = R.tg.get("속박")
        if b:
            o["dmg"] += min(0.15, 0.05 + 0.025 * b)
    return {"end": end, "mods": mods}


@reg(9727)
def g9727(R, lv, g):   # 선불 시간 영수증: 나보다 2 이상 빠른 적에게 피해량 +(5 + 차이 x 2.5)% (최대 15%), 피해 주면 다음 턴 [속박] 2, [위력 감소] 1
    def mods(s, o, turn):
        d = -R.spd_diff()
        if d >= 2:
            o["dmg"] += min(0.15, 0.05 + 0.025 * d)
            R.t[g] = 1

    def end(turn):
        if R.t.get(g):
            R.raw("속박", 2, nxt=True)
            R.raw("공격 위력 감소", 1, nxt=True)
    return {"mods": mods, "end": end}


@reg(9732)
def g9732(R, lv, g):   # 일반석 할인 바우처: 속도 5 이하 가장 느린 아군 다음 턴 [신속] 1
    def end(turn):
        if R.me.state.get("속도", 9) <= 5 and R.slowest():
            R.me.add("신속", 1, nxt=True)
    return {"end": end}


@reg(9748)
def g9748(R, lv, g):   # 고초: 합 승리 시 합 횟수만큼 정신력 (최대 3), 정신력 45 에서 회복하면 다음 턴 [공격 레벨 증가] 합 횟수 절반 (최대 3)
    def clash(won, rounds):
        if won and rounds:
            if R.me.sp >= 45:
                R.next_cap("공격 레벨 증가", min(3, rounds // 2), 3)
            R.me.sp = min(45, R.me.sp + min(3, rounds))
    return {"clash": clash}


@reg(9749)
def g9749(R, lv, g):   # 가시나무 관: 정신력 가장 낮은 아군 (1/7) 정신력 8, 최대였으면 합 위력 +1
    def start(turn):
        if R.rnd.random() < R.share:
            if R.me.sp >= 45:
                R.t[g] = 1
            R.me.sp = min(45, R.me.sp + 8)

    def mods(s, o, turn):
        if R.t.get(g):
            o["clash"] += 1
    return {"start": start, "mods": mods}


@reg(9751)
def g9751(R, lv, g):   # 뱀 허물: 턴 시작 모든 아군 [방어 레벨 증가] 2/4/4, 각 아군이 (자신의 [방어 레벨 증가] / 4/3/2) 만큼 공격 레벨 (최대 10)
    # 2026-12-07 범용 점검: 기프트가 준 몫만이 아니라 자신이 가진 [방어 레벨 증가] 전부 (스킬·팀원 공급·다른 기프트 포함)
    give, div = (2, 4, 4)[lv], (4, 3, 2)[lv]

    def mods(s, o, turn):
        o["lvl"] += min(10, (R.me.get("방어 레벨 증가") + give) // div)
    return {"mods": mods}


@reg(9752)
def g9752(R, lv, g):   # 거짓 광배: 공격 적중마다 [참선] 1/1/2 (스킬당 2/3/3회), 이번 턴 적 스킬에 피격당한 상태면 +1. [참선] 1당 피해량 +1% (최대 108, 사라지지 않음)
    # 2026-12-07 범용 점검: [참선](KR_Bufs Zazen) 정의가 원본에 있는데 '고유 효과'로 빠져 있었다.
    # 내 공격 전에 그 턴 적 스킬에 맞았을 확률 50% (가정: 시뮬은 적의 일방 공격을 내 스킬 뒤에 두어 그대로 읽으면 거의 0)
    per, cap = ((1, 2), (1, 3), (2, 3))[lv]

    def start(turn):
        R.t[g] = R.rnd.random() < 0.5

    def use(s):
        R.k[g] = 0

    def hit(s, i, head, crit, d):
        if R.k.get(g, 0) < cap:
            R.k[g] = R.k.get(g, 0) + 1
            R.v[g] = min(108, R.v.get(g, 0) + per + (1 if R.t.get(g) else 0))

    def mods(s, o, turn):
        o["dmg"] += R.v.get(g, 0) * 0.01
    return {"start": start, "use": use, "hit": hit, "mods": mods}


@reg(9753)
def g9753(R, lv, g):   # 메트로놈: 홀수 턴 [피해량 증가] 1 (++ [공격 레벨 증가] 1)
    def start(turn):
        if turn % 2 == 0:
            R.me.add("피해량 증가", 1)
            if lv == 2:
                R.me.add("공격 레벨 증가", 1)
        elif lv >= 1:   # 짝수 턴 [방어 레벨 증가] 1: 뱀 허물이 공격 레벨로 바꾼다 (2026-12-11)
            R.me.add("방어 레벨 증가", 1)
    return {"start": start}


@reg(9755)
def g9755(R, lv, g):   # 경멸의 시선의 경멸 (편성 6번, ++ 1·6번): 나를 노린 적 공격 스킬당 피해량 +10% (보스 스킬이 아군 7명 중 나를 노릴 기댓값 0.5, 가정)
    if R.slot not in ((6,), (6,), (1, 6))[lv]:
        return {}

    def mods(s, o, turn):
        o["dmg"] += 0.05
    return {"mods": mods}


@reg(9757)
def g9757(R, lv, g):   # 대양전 접지 플러그: 피격당하면 공격자 다음 턴 [마비] 1 (보스는 매 턴 누군가를 친다)
    p = R.resp("질투", 5) if lv >= 1 else 0.0   # 질투 완전 공명 5 이상

    def end(turn):
        R.raw("마비", 1, nxt=True)

    def start(turn):   # + 이상 "전투 시작 시 질투 완전 공명 5 이상이면, 모든 적에게 [마비] 1" (2026-12-11 Gemini 대조: 빠져 있었음, 공명 확률 가정)
        if p and R.rnd.random() < p:
            R.raw("마비", 1)
    return {"end": end, "start": start}


@reg(9760, 9761)
def g9760(R, lv, g):   # 불 꺼진 촛대·그림자 괴물: 흐트러진 적이 있으면 턴 시작 적 전체 [공격 레벨 감소] 또는 [방어 레벨 감소] (3회), 적중 시도
    v = 1 if g == 9760 else 2

    def start(turn):
        # 턴 시작 부여는 흐트러진 적마다 한 번 (턴당 최대 3회): 보스 하나면 1회, [공격 레벨 감소] 또는 [방어 레벨 감소] 반반.
        # 전에는 3번 굴려 평균 1.5 였다 (2026-12-07 범용 점검)
        if broken(R) and R.rnd.random() < 0.5:
            R.raw("방어 레벨 감소", v)

    def hit(s, i, head, crit, d):
        if broken(R) and R.q(g, 3) and R.rnd.random() < 0.5 * R.share * 3:
            R.raw("방어 레벨 감소", 1)

    def madd(k, pot, cnt):   # 그림자 괴물 (편성 1·2·7번): 스킬로 얻는 [진동] 횟수 +1 (흐트러짐·사기저하·패닉이면 +2)
        if g == 9761 and R.slot in (1, 2, 7) and k == "Vibration" and cnt > 0:
            cnt += 2 if broken(R) else 1
        return pot, cnt
    return {"start": start, "hit": hit, "madd": madd}


@reg(9759)
def g9759(R, lv, g):   # 불 꺼진 랜턴 (편성 7번): 스킬로 얻는 [진동] 횟수 +1 (흐트러짐이면 +2)
    if R.slot != 7:
        return {}

    def madd(k, pot, cnt):
        if k == "Vibration" and cnt > 0:
            cnt += 2 if broken(R) else 1
        return pot, cnt
    return {"madd": madd}


@reg(9762, 9764)
def g9762(R, lv, g):   # 포장용 상자·선물: 아군 스킬 적중마다 무작위 상태 위력 1 (턴당 3회, 팀 몫 3/7)
    k = 1 if g == 9762 else 2

    def hit(s, i, head, crit, d):
        if R.qs(g, 3 * R.share):
            for kw in R.rnd.sample(("Combustion", "Laceration", "Vibration", "Burst", "Sinking"), k):
                R.raw(kw, 1, 0)

    def mods(s, o, turn):
        if g == 9764:   # 무작위 죄악 피해량 증가 2가지 1씩 (7가지 중) + 아군 둘에게 다음 턴 무작위 버프 (공격 레벨 1/5)
            o["dmg"] += 2 * 0.1 / 7 * 2
            o["lvl"] += 3 * 2 / 7 / 5
    return {"hit": hit, "mods": mods}


@reg(9763)
def g9763(R, lv, g):   # 포장용 끈: 아군 무작위 죄악 피해량 증가 1, 적 무작위 죄악 취약 1 (7가지 중)
    def mods(s, o, turn):
        o["dmg"] += 0.1 / 7 * 2
    return {"mods": mods}


@reg(9766)
def g9766(R, lv, g):   # 묵시적 계약 갱신: 생존한 [의뢰 대상]이 없으면 아군이 처음 공격하는 적에게 [의뢰 대상] (참격·관통·타격 중 1.5 이하인 내성 +0.2, KR_Bufs RequestedTarget).
    # 보스는 하나라 첫 공격부터 끝까지 붙는다. 처치 보상은 시뮬 밖. 2026-12-07 범용 점검: '고유 효과'로 빠져 있었다
    def static(s):
        return 0.2
    return {"static": static}


@reg(9780)
def g9780(R, lv, g):   # 고위험 작전용 장비: 림버스 컴퍼니 스킬 2 레벨 +2 피해 +20%, 스킬 3 레벨 +3 피해 +40%. 대기 인원 림버스 컴퍼니 수만큼 무작위 아군 [공격 레벨 증가] 2
    n_sb = R.bench_assoc("림버스 컴퍼니")   # 대기 인원 림버스 컴퍼니 수 (덱 맥락은 실제 대기, 2026-12-11)

    def mods(s, o, turn):
        if "림버스 컴퍼니" in R.assoc:
            if slot(s) == "S2":
                o["lvl"] += 2
                o["dmg"] += 0.2
            if slot(s) == "S3":
                o["lvl"] += 3
                o["dmg"] += 0.4
        o["lvl"] += 2 * n_sb / 7
    return {"mods": mods}


@reg(9797)
def g9797(R, lv, g):   # 깨어질 화포: 턴 시작 [화력] 2, 둘째 턴부터 1씩 더 (8번까지): 수치당 피해량 +10% (최대 10). [연약] 은 받는 피해 (방어)
    # [화력](GiftCannon)은 한 턴짜리(VolatileBuff)라 그 턴에 얻은 값만: 20, 30, … 90%. 전에는 쌓아서 넷째 턴부터 100% 로 셈 (2026-12-07 범용 점검)
    def mods(s, o, turn):
        o["dmg"] += min(10, 2 + min(8, turn)) * 0.1
    return {"mods": mods}


@reg(9813)
def g9813(R, lv, g):   # 긴급 부여형 수사관 배지 [편성 3 / 2·3 / 1·2·3번 전용]: T사 직원은 대상 [시간 유예] 가 있으면 피해량 +10/12.5/15%
    # (체력 0 버티기와 그 뒤 [공격 위력 증가] 는 사망 조건이라 시뮬 밖). 편성 검사는 2026-12-07 범용 점검
    if R.slot not in ((3,), (2, 3), (1, 2, 3))[lv]:
        return {}

    def mods(s, o, turn):
        if "T사" in R.assoc and R.tg.get("시간 유예"):
            o["dmg"] += (0.1, 0.125, 0.15)[lv]
    return {"mods": mods}


@reg(9826)
def g9826(R, lv, g):   # 소흥주 (편성 2 / 2·4 / 2·4·6번): 잃은 체력 1%당 기본 스킬 피해량 +1% (최대 10%)
    if R.slot not in ((2,), (2, 4), (2, 4, 6))[lv]:
        return {}

    def mods(s, o, turn):
        if basic(s):
            o["dmg"] += min(0.1, R.me.state.get("잃은 체력%", 0) / 100)
    return {"mods": mods}



@reg(9830)
def g9830(R, lv, g):   # 꼬미의 작은 선물: 첫 턴 [비상용 사탕] 3, 지난 턴 사탕을 안 먹었으면 턴 시작 [배고픔] 1 (KR_Bufs_Mirror6).
    # [비상용 사탕]: 턴 종료 체력 60% 미만이면 체력 30%·정신력 15 회복, 사탕 1·배고픔 1 감소. [배고픔] (최대 3): 턴 종료 다음 턴 스택만큼
    # [공격 레벨 증가] 2, [피해량 증가] 1, 3 이면 턴 종료 체력 5% 감소. 사탕을 다 먹으면 주는 [빛나는 포만감]은 생존이라 시뮬 밖.
    # 2026-12-07 범용 점검: '고유 효과'로 빠져 있었다
    def begin():
        R.v[g] = {"candy": 3, "hunger": 0, "ate": True, "hpmax": R.me.hp}

    def start(turn):
        c = R.v[g]
        if turn and not c["ate"]:
            c["hunger"] = min(3, c["hunger"] + 1)
        c["ate"] = False

    def end(turn):
        c = R.v[g]
        hm = c["hpmax"]
        if c["candy"] and R.me.hp < 0.6 * hm:
            R.me.hp = min(hm, R.me.hp + 0.3 * hm)
            R.me.sp = min(45, R.me.sp + 15)
            c["candy"] -= 1
            c["hunger"] = max(0, c["hunger"] - 1)
            c["ate"] = True
        h = c["hunger"]
        if h:
            R.me.add("공격 레벨 증가", 2 * h, nxt=True)
            R.me.add("피해량 증가", h, nxt=True)
        if h >= 3:
            R.me.hp = max(1.0, R.me.hp - 0.05 * hm)
    return {"begin": begin, "start": start, "end": end}

# ══ 화상 ══
# 2026-12-07 화상 기프트 점검 (limbus-audit/gifts/burn.md) 반영: 일점타격 코인마다·[주민등록 마이크로칩], 진혼 팀원 부여 +1·빼기 코인 최종 위력,
# 울화통 팀 턴당 한도, 불빛꽃 분노 완전 공명, 먼지에서 먼지로 + 단계, 편광 음수 정신력, 로열 젤리 [페로몬], 홍염살 스킬 단위,
# 날개 모양 양초 [새벽맞이] 기본 위력·[전투 감각]·싱클레어 정신력, 점화 장갑 위력·횟수 둘 다, 재점화 플러그 팀원 횟수, 잔불 조건 없음, 혈염도 흑수 - 유 체력.
BURN = ("Combustion",) + SPECIAL_ST["화상"]


def burned(R):
    """대상이 [화상] 또는 특수 화상에 걸려 있음."""
    return any(R.tg.get(k) for k in BURN)


@reg(9001)
def g9001(R, lv, g):   # 지옥나비의 꿈: 화상 걸린 적에게 스킬로 [화상] 부여 시 [화상] 3/4/5 더. 분노 완전 공명이면 전투 시작 [화상] 5/6/8
    p = R.resp("분노", 2 if lv == 2 else 3)   # 기본·+ 분노 완전 공명, ++ 분노 공명 (2026-12-11 공명 확률, 전에는 ++ 를 1.3배로)

    def add(k, pot, cnt, s, reps):
        if k in BURN and pot > 0 and burned(R):
            R.raw("Combustion", (3, 4, 5)[lv] * reps, 0)
        return pot, cnt

    def start(turn):
        if R.rnd.random() < p:
            R.raw("Combustion", (5, 6, 8)[lv], 0)
    return {"add": add, "start": start}


@reg(9003)
def g9003(R, lv, g):   # 재에서 재로: 전투 시작 화상 걸린 적 (++ 모든 적) [화상] 2/2/3
    def start(turn):
        if lv == 2 or R.tg.get("Combustion"):
            R.raw("Combustion", (2, 2, 3)[lv], 0)
    return {"start": start}


@reg(9034)
def g9034(R, lv, g):   # 일점타격논리회로: 화상 부여 또는 질투 스킬 적중 시 (코인마다, 사용자 규칙 "적중 시는 코인마다") 코인 수 절반 (올림) [화상] 더.
    # 적중 시 대상 [화상] 위력이 99면 [주민등록 마이크로칩] 1 (적당 1회, 턴당 3회. 정의: 최댓값 2, 분노·질투 속성으로 피격 시 받는 피해량 +10%, 턴 종료 1 감소).
    # 대상은 하나라 팀원이 먼저 쳐도 걸리고, 턴당 1 이 걸려 턴 종료에 1 감소하므로 그 턴만: 대상 화상 99 이상인 턴의 분노·질투 스킬 +10%
    def hit(s, i, head, crit, d):
        if R.tag(s, "화상위력") or sin(s) == "질투":   # "[화상] 위력 또는 특수 화상을 부여하는 스킬" (2026-12-11: 횟수만 거는 스킬도 받았다)
            R.raw("Combustion", math.ceil(nc(s) / 2), 0)

    def mods(s, o, turn):
        if sin(s) in ("분노", "질투") and R.tg.get("Combustion") >= 99:
            o["dmg"] += 0.1
    return {"hit": hit, "mods": mods}


@reg(9053)
def g9053(R, lv, g):   # 먼지에서 먼지로: 웨이브 첫 턴 [화상] 5/6/8, 횟수 3. 나태 완전 공명(++ 공명)이면 전투 시작 [화상] 3/4/4, 횟수 2/2/3
    p = R.resp("나태", 2 if lv == 2 else 3)   # 기본·+ 나태 완전 공명, ++ 나태 공명

    def start(turn):
        if turn == 0:
            R.raw("Combustion", (5, 6, 8)[lv], 3)
        if R.rnd.random() < p:
            R.raw("Combustion", (3, 4, 4)[lv], (2, 2, 3)[lv])
    return {"start": start}


@reg(9088)
def g9088(R, lv, g):   # 진혼 (화상 5인): 첫 턴 [화상] 횟수 6, 위력 15. 화상 스킬 최종 +1, 코인 +1 (빼기 기본 +4/n), 화상 부여 +1/+1 (팀원 포함), 합 승리 (남은 코인 + 1) [화상]
    if not R.n5("화상부여"):
        return {}

    def start(turn):
        if turn == 0:
            R.raw("Combustion", 15, 6)

    def mods(s, o, turn):   # "더하기 코인 스킬의 최종 위력 +1, 코인 위력 +1 … 빼기 코인 스킬일 경우, 코인 위력 대신 기본 위력": 최종 위력 +1 은 둘 다
        if R.tag(s, "화상"):
            o["final"] += 1
            pw(o, s, 1, 4)

    def add(k, pot, cnt, s, reps):   # 화상 위력·횟수 부여값 +1: 팀원 공급(s None)은 팀원 reps 명이 한 번씩 건 것
        if k == "Combustion":
            r = 1 if s is not None else reps
            pot, cnt = pot + (r if pot else 0), cnt + (r if cnt else 0)
        return pot, cnt

    def clash(won, rounds):
        if won and rounds and R.cur is not None and R.tag(R.cur, "화상"):
            R.raw("Combustion", R.left + 1, 0)
    return {"start": start, "mods": mods, "add": add, "clash": clash}


@reg(9101, 9157)
def g9101(R, lv, g):   # 융해된 파라핀·요리 비법 전서: 화상 스킬 합 승리 (남은 코인/2 (+1 / +1)) [화상]. 요리 비법 전서 (화상 5인) 화상 스킬 최종 위력 +1
    if g == 9157 and not R.n5("화상부여"):
        return {}

    def clash(won, rounds):
        if won and rounds and R.cur is not None and R.tag(R.cur, "화상"):
            n = R.left // 2 + 1 if g == 9157 else (R.left // 2, R.left // 2 + 1, R.left + 1)[lv]
            if n:
                R.raw("Combustion", n, 0)

    def mods(s, o, turn):
        if g == 9157 and R.tag(s, "화상"):
            o["final"] += 1
    return {"clash": clash, "mods": mods}


@reg(9102)
def g9102(R, lv, g):   # 편광: 정신력이 대상보다 30/25/15 높으면 화상 스킬 피해량 +7.5/12.5/20% (적 정신력 추정치)
    def mods(s, o, turn):   # 보스는 정신력이 있는 적이라 추정치가 음수면 그대로 (원문 0 처리는 정신력이 없는 적만)
        if R.tag(s, "화상") and R.me.sp - R.tsp() >= (30, 25, 15)[lv]:
            o["dmg"] += (0.075, 0.125, 0.2)[lv]
    return {"mods": mods}


@reg(9103)
def g9103(R, lv, g):   # 울화통: 화상 걸린 적에게 스킬로 화상 부여 -> 다음 턴 [신속] 1 (이미 신속이면 [신속] 1/2/2, [공격 레벨 증가] 2, ++ [피해량 증가] 2)
    # (스킬 당 1회, 턴 당 최대 2/3/3회): 턴당 한도는 기프트 하나의 한도라 화상을 거는 팀원 수로 나눈 확률로 이 인격이 받는다
    p = min(1.0, (2, 3, 3)[lv] / max(1, R.T.get("화상부여", 0)))

    def add(k, pot, cnt, s, reps):
        if k in BURN and s is not None and burned(R) and not R.k.get(g):
            R.k[g] = 1
            if R.v.get((g, "t")) == R.turn:
                return pot, cnt
            R.v[(g, "t")] = R.turn
            if R.rnd.random() >= p:
                return pot, cnt
            if R.me.get("신속"):
                R.me.add("신속", 1 if lv == 0 else 2, nxt=True)
                R.me.add("공격 레벨 증가", 2, nxt=True)
                if lv == 2:
                    R.me.add("피해량 증가", 2, nxt=True)
            else:
                R.me.add("신속", 1, nxt=True)
        return pot, cnt
    return {"add": add}


@reg(9104)
def g9104(R, lv, g):   # 불빛꽃: 분노 공명 3 이상이면 화상 스킬 합 위력 +1 (분노 완전 공명 3 또는 분노 공명 6 이면 +2). 편성 1·2번: 대상 체력% <= 대상 [화상] 이면 화상 공격 +50%
    # 2026-12-11 공명 확률 (Gemini 검토 22번): 분노 스킬 3개를 내면 이어 붙여 완전 공명 3 을 만들 수 있어 (연결 순서는 고름, 가정) +2.
    # 전에는 분노 공명 확률(출전 비율 x 0.8)로 +1, 이 스킬이 분노이고 시뮬 본체 공명 단계(죄악 무관)가 높으면 +2
    p = R.resp("분노", 3)

    def mods(s, o, turn):
        if R.tag(s, "화상"):
            if R.t.setdefault(("res", g), R.rnd.random() < p):
                o["clash"] += 2
            if R.slot in (1, 2) and R.tg.state.get("체력%", 100) <= R.tg.get("Combustion"):
                o["dmg"] += 0.5
    return {"mods": mods}


@reg(9155)
def g9155(R, lv, g):   # 만 년 동안 끓는 솥: 화상 스킬 합 위력 +1
    def mods(s, o, turn):
        if R.tag(s, "화상"):
            o["clash"] += 1
    return {"mods": mods}


@reg(9156, 9158)
def g9156(R, lv, g):   # 만년 화롯불·훔쳐온 불꽃: 턴 종료 [화상] 횟수 3 이상 적의 [화상] 1회 더 발동 (대상 한 번 -> 화상 몫). 훔쳐온 불꽃 (화상 5인) 적중 시 대상 화상 횟수 3 이상이면 1회 발동 (스킬당 1회)
    if g == 9158 and not R.n5("화상부여"):
        return {}

    def end(turn):
        if R.tg.get("Combustion", True) >= 3:
            return R.burn_once(R.burn_w)
        return 0.0

    def hit(s, i, head, crit, d):
        if g == 9158 and R.tg.get("Combustion", True) >= 3 and not R.k.get(g):
            R.k[g] = 1
            return 0.0, R.burn_once(1.0)
        return None
    return {"end": end, "hit": hit}


@reg(9215)
def g9215(R, lv, g):   # 붉은색 넥타이: 화상 스킬 3 합 위력 +2, 피해량 +30%
    def mods(s, o, turn):
        if R.tag(s, "화상") and slot(s) == "S3":
            o["clash"] += 2
            o["dmg"] += 0.3
    return {"mods": mods}


@reg(9216)
def g9216(R, lv, g):   # 제식 복장 - 리우 협회 (화상 5인)
    if not R.n5("화상부여"):
        return {}
    riu = "리우 협회" in R.assoc
    same = {a: min(0.2, 0.05 * (R.ta.get(a, 0) + R.bench_assoc(a))) for a in R.assoc}   # 대기 인원 포함 (2026-12-11: 덱 맥락은 실제 대기)

    def mods(s, o, turn):
        if riu and basic(s):
            pw(o, s, 2, 8)
        if R.tag(s, "화상"):
            extra = max(same.values() or [0])
            if slot(s) == "S3":
                pw(o, s, 1, 4)
                o["dmg"] += 0.3 + extra
            else:
                o["dmg"] += 0.2

    def end(turn):   # "턴 종료 시 정신력이 가장 낮은 아군 2명의 정신력 8 회복 (0 이하면 +5)": 2/7 (2026-12-11 Gemini 대조: 빠져 있었음)
        if R.rnd.random() < 2 / 7:
            R.me.sp = min(45, R.me.sp + 8 + (5 if R.me.sp <= 0 else 0))
    return {"mods": mods, "end": end}


PHEROMONE_HITS = 2   # [페로몬] 도발치 +10 인 편성 6번을 보스가 턴마다 치는 코인 수 (가정)


@reg(9240)
def g9240(R, lv, g):   # 로열 젤리 퍼퓸 (편성 6번): [페로몬 표식] 대상은 [화상] 3당 받는 피해 +1% (최대 20%), 턴마다 자신에게 가장 많이 피해 준 적 (보스)
    # 스테이지 시작 [페로몬] (정의 QueenBeepheromone: 도발치 10 증가, 피격 시 대상에게 화상 3 부여): 대상은 하나라 모든 인격 시뮬의 보스에
    def mods(s, o, turn):
        if turn:
            o["dmg"] += min(0.2, R.tg.get("Combustion") / 300)

    def start(turn):
        R.raw("Combustion", 3 * PHEROMONE_HITS, 0)
    return {"mods": mods, "start": start}


@reg(9243)
def g9243(R, lv, g):   # 시험 추출 홍염살: 화상 공격 스킬 피해량 +10%, 자신의 화상 횟수를 증가하는 스킬이면 합 위력 +1, 잃은 체력 2%당 +1% (최대 15%)
    def self_cnt(s):   # 그 스킬이 자신의 [화상] 횟수를 올림 (스킬 단위, 전에는 자해 화상 스킬이 하나라도 있는 인격의 화상 스킬 전부)
        return any(b["keyword"] == "Combustion" and b["side"] == "self" and b.get("count") for b in s.get("buffs", [])) \
            or bool(re.search(r"자신[^\n.]{0,6}\[?화상\]?\s?횟수[^\n.]{0,8}(증가|얻)", sdesc(s)))

    def mods(s, o, turn):
        if R.tag(s, "화상"):
            o["dmg"] += 0.1 + min(0.15, R.me.state.get("잃은 체력%", 0) / 200)
            if self_cnt(s):
                o["clash"] += 1
    return {"mods": mods}


@reg(9282)
def g9282(R, lv, g):   # 날개 모양 양초 (새벽 사무소 3인): 첫 턴 아군 [새벽맞이] 2 (화상 기본 스킬 +10%, 분노 +15%, 합 +1, 새벽 사무소는 대신 기본 위력 +1).
    # 새벽 사무소 기본 스킬 적중 [화상] 2, [진동] 2 (스킬당 1회). 새벽 사무소 해결사 싱클레어 전투 시작 정신력 10 (밀랍날개 정신력 조건 25 는 엔진에 상태 없음).
    # 새벽 사무소 해결사 파우스트 [전투 감각] 1 (정의 Firstlight: 속도 +2, 기본 스킬 화상 위력·횟수 부여 +1, '사출' +5%, '사출-정오'·'정오의 해체' +10%)
    if R.ta.get("새벽 사무소", 0) * 12 / 7 < 3:
        return {}
    dawn = "새벽 사무소" in R.assoc
    sinclair = dawn and R.ident.get("sinner_kr") == "싱클레어" and "해결사" in (R.ident.get("title_kr") or "")
    faust = dawn and R.ident.get("sinner_kr") == "파우스트" and "해결사" in (R.ident.get("title_kr") or "")

    def mods(s, o, turn):
        if turn <= 1 and basic(s) and R.tag(s, "화상"):
            o["dmg"] += 0.15 if sin(s) == "분노" else 0.1
            if dawn:
                o["base"] += 1
            else:
                o["clash"] += 1
        if faust:
            nm = s.get("name_kr") or ""
            o["dmg"] += 0.05 if nm == "사출" else 0.1 if nm in ("사출-정오", "정오의 해체") else 0.0

    def start(turn):
        if sinclair:
            R.me.sp = min(45, R.me.sp + 10)
        if faust:
            R.me.state["속도"] = R.me.state.get("속도", 0) + 2

    def add(k, pot, cnt, s, reps):
        if faust and k == "Combustion" and s is not None and basic(s):
            pot, cnt = pot + (1 if pot else 0), cnt + (1 if cnt else 0)
        return pot, cnt

    def hit(s, i, head, crit, d):
        if dawn and basic(s) and not R.k.get(g):
            R.k[g] = 1
            R.raw("Combustion", 2, 0)
            R.raw("Vibration", 2, 0)
    return {"mods": mods, "hit": hit, "start": start, "add": add}


@reg(9701, 9702)
def g9701(R, lv, g):   # 뜨거운 육즙 다리살·목이 뻑뻑 가슴살: 스킬로 [화상]/[파열] 부여 시 횟수 3 (팀 전체 턴당 3회)
    kw = "Combustion" if g == 9701 else "Burst"

    def add(k, pot, cnt, s, reps):
        if k == kw:   # 팀원 공급(reps 명이 한 번씩 건 것)도 한 번마다 턴당 3회에서 씀
            cnt += 3 * sum(1 for _ in range(reps) if R.q(g, 3))
        return pot, cnt
    return {"add": add}


@reg(9772, 9773)
def g9772(R, lv, g):   # 점화 장갑·가시 전투화: 화상/파열 기본 공격 스킬 레벨 +(편성 수, 최대 3) (+2 if 3장). 합 승리 시 위력 2 (2회) / 횟수 +2·+3. 전투화: 대상에 [파열]이 없으면 위력 부여 대신 횟수 (최대 4, 턴당 2회)
    kr, en = ("화상", "Combustion") if g == 9772 else ("파열", "Burst")

    def mods(s, o, turn):
        if basic(s) and R.tag(s, kr):
            dc = s.get("deck_count", 1)
            o["lvl"] += min(3, dc) + (2 if dc >= 3 else 0)

    def clash(won, rounds):
        s = R.cur
        if not (won and rounds and s is not None and basic(s) and R.tag(s, kr)):
            return
        bs = [b for b in s.get("buffs", []) if b["keyword"].startswith(en) and b["side"] in ("enemy", "other")]
        # 화상: "[화상] 횟수를 부여하는" 은 skill_tags 화상횟수 (2026-12-11 Gemini 대조: cnt_kw 는 조건·감소의 '화상 횟수' 도 셌다)
        has_c = R.tag(s, "화상횟수") if g == 9772 else (any(b.get("count") for b in bs) or cnt_kw(s, kr))
        if has_c and R.q((g, 1), 3 if g == 9772 else 2):
            R.raw(en, 0, 2 if g == 9772 else 3)
        # 점화 장갑: 위력(또는 특수 화상)을 거는 스킬은 위력 2 도 (위력·횟수를 같이 거는 스킬은 둘 다. 전에는 횟수 스킬이면 위력을 못 받음)
        has_p = R.tag(s, "화상위력") if g == 9772 else (any(b.get("potency") for b in bs) or not has_c)
        if g == 9772 and has_p and R.q(g, 2):
            R.raw(en, 2, 0)

    def add(k, pot, cnt, s, reps):
        if k == "Burst" and s is not None and pot > 0 and not R.tg.get("Burst") and R.q((g, 2), 2):
            pot, cnt = 0, cnt + min(4, pot)
        return pot, cnt
    out = {"mods": mods, "clash": clash}
    if g == 9773:
        out["add"] = add
    return out


@reg(9774)
def g9774(R, lv, g):   # 재점화 플러그: 화상 횟수 기본 공격 스킬 피해량 +20%, 횟수 부여 +1, 화상 대상 적중 [방어 레벨 감소] 1 (2회). 모든 기본 스킬이 화상이면 생존 턴만큼 [공격 레벨 증가] (최대 5)
    allb = all(R.tag(s, "화상") for s in R.ident["skills"] if basic(s) and s.get("def_type") == "ATTACK")

    def mods(s, o, turn):
        if basic(s) and R.tag(s, "화상횟수"):   # "[화상] 횟수를 부여하는 기본 공격 스킬" (2026-12-11: cnt_kw 는 조건·감소 줄도 셌다)
            o["dmg"] += 0.2
        if allb:
            o["lvl"] += min(5, turn)

    def add(k, pot, cnt, s, reps):   # 횟수 부여 +1: 팀원 공급(s None)은 팀원 reps 명의 기본 공격 스킬이 한 번씩 건 것
        if k == "Combustion" and cnt > 0 and (s is None or basic(s)):
            cnt += 1 if s is not None else reps
        return pot, cnt

    def hit(s, i, head, crit, d):
        if basic(s) and R.tag(s, "화상횟수") and R.tg.get("Combustion") and R.q(g, 2):
            R.raw("방어 레벨 감소", 1)
    return {"mods": mods, "add": add, "hit": hit}


@reg(9776)
def g9776(R, lv, g):   # 잔불: 턴 시작 [화상] 횟수 1~2, 화상 스킬 5회 적중마다 [화상] 1회 발동 (적당 턴당 2회, 팀 화상 인원 x 2.5 적중)
    n = min(2, int(R.T.get("화상부여", 0) * 2.5 // 5))

    def start(turn):   # 원문에 조건 없음 (전에는 대상에 화상이 있을 때만): 없던 화상이면 위력 1 로 생긴다 (sim.Unit.add)
        R.raw("Combustion", 0, R.rnd.choice((1, 2)))

    def end(turn):
        kw = 0.0
        for _ in range(n):
            if R.tg.get("Combustion"):
                kw += R.burn_once(R.burn_w)
        return kw
    return {"start": start, "end": end}


@reg(9819)
def g9819(R, lv, g):   # 혈염도: 자해 화상 기본 스킬 인격이 첫 턴 자신 [화상] 5, 정신력 8.
    # 흑수 - 유 인격: 최대 체력 상한 49% 고정, 받는 피해량·받는 회복량 50% 감소. 시뮬 체력(sim lose_hp)은 그대로 두고 (유효 체력 0.49/0.5 ≈ 같음)
    # 체력 조건 값만 실제 체력으로: 실제 비율 = 0.49 − 0.5 x 잃은 비율 = 0.5 x 시뮬 체력% − 1 ("체력 50% 미만" 코인 재사용·파괴 불가, 잃은 체력 비례 효과)
    you = "흑수 - 유" in R.assoc
    burn = R.ia.get("자해화상")
    if not (you or burn):
        return {}

    def start(turn):
        if burn and turn == 0:
            R.me.add("Combustion", 5)
            R.me.sp = min(45, R.me.sp + 8)
        if you:
            hp = max(1.0, 0.5 * R.me.state.get("체력%", 100) - 1)
            R.me.state.update({"체력%": hp, "잃은 체력%": 100 - hp})
    return {"start": start}


# ══ 출혈 ══
@reg(9005)
def g9005(R, lv, g):   # 상처붙이: [출혈] 위력·특수 출혈 부여 스킬 (+분노) 적중 시 [출혈] 4/5/5 (++ 횟수 1). 횟수만 거는 스킬은 아님
    def hit(s, i, head, crit, d):
        if R.tag(s, "출혈위력") or (lv and sin(s) == "분노"):
            R.raw("Laceration", (4, 5, 5)[lv], 1 if lv == 2 else 0)
    return {"hit": hit}


@reg(9008)
def g9008(R, lv, g):   # 늘어붙은 쇠말뚝: 단일 코인 스킬 적중 [출혈] 1 (출혈 중이면 3), 다음 턴까지 [방어 레벨 감소] 2
    def hit(s, i, head, crit, d):
        if nc(s) == 1:
            R.raw("Laceration", 3 if R.tg.get("Laceration") else 1, 0)
            R.raw("방어 레벨 감소", 2)
            R.raw("방어 레벨 감소", 2, nxt=True)
    return {"hit": hit}


@reg(9020)
def g9020(R, lv, g):   # 흰 목화: 턴 시작 흐트러진 적을 풀고 [출혈] (8/10/12 + 흐트러짐 단계 x 4/5/6), ++ 이번·다음 턴 [방어 레벨 감소] 같은 수 (적당 전투 1회)
    def start(turn):   # 보스 흐트러짐 장부(sim B: stg 단계 1~3)를 풀어서, 흐트러짐 피해 배율과 보스 공격 쉼을 잃는 대가가 셈에 든다
        B = R.boss
        stg = (B.get("stg") or 0) if B is not None else (1 if R.tg.state.get("흐트러짐") else 0)
        if stg and not R.v.get(g):
            R.v[g] = 1
            if B is not None:
                B["stg"], B["until"] = 0, -1
            R.tg.state["흐트러짐"] = 0
            v = (8, 10, 12)[lv] + (4, 5, 6)[lv] * stg
            R.raw("Laceration", v, 0)
            if lv == 2:
                R.raw("방어 레벨 감소", v)
                R.raw("방어 레벨 감소", v, nxt=True)
    return {"start": start}


@reg(9029)
def g9029(R, lv, g):   # 작고 나쁠 인형: 출혈 걸린 적에게 피해량 +10% (오만 보유 +20%)
    v = 0.2 if R.ia.get("죄악:오만") else 0.1

    def start(turn):   # "전투 시작 단계에서 [출혈] 또는 특수 출혈에 걸린 적": 턴 시작 값 (2026-12-11)
        R.t["bl0"] = bool(R.tg.get("Laceration") or any(R.tg.get(k) for k in SP_BL))

    def mods(s, o, turn):
        if R.t.get("bl0"):
            o["dmg"] += v
    return {"mods": mods, "start": start}


@reg(9013, 9089)
def g9089(R, lv, g):   # 부적 묶음 (파열)·녹슨 입마개 (출혈): 적중 피해 12 이상 (++ 1 이상) -> 2/3/3 (참격 4/5/5, ++ 횟수 1)
    kw = "Burst" if g == 9013 else "Laceration"

    def hit(s, i, head, crit, d):
        if d >= (12, 12, 1)[lv]:
            sl = at(s) == "참격"
            R.raw(kw, (4, 5, 5)[lv] if sl else (2, 3, 3)[lv], 1 if (sl and lv == 2) else 0)
    return {"hit": hit}


@reg(9090)
def g9090(R, lv, g):   # 피안개 (출혈 5인): 스킬로 거는 [출혈] 위력·횟수 2배. 편성 1번 출혈 더하기 스킬 코인 +2 피해 +100%. 출혈 더하기 스킬 코인 +1 피해 +30%
    if not R.n5("출혈부여"):
        return {}

    def add(k, pot, cnt, s, reps):
        if k == "Laceration":
            pot, cnt = pot * 2, cnt * 2
        return pot, cnt

    def mods(s, o, turn):
        if R.tag(s, "출혈"):
            pw(o, s, 1, 4)
            o["dmg"] += 0.3
            if R.slot == 1:
                pw(o, s, 2, 8)
                o["dmg"] += 1.0
    return {"add": add, "mods": mods}


@reg(9106)
def g9106(R, lv, g):   # 억류된 찬송: 전투 시작 모든 적이 출혈이면 다음 턴 [신속] 1 (+[피해량 증가] 1, ++ 신속 2 피해량 1 레벨 2)
    def start(turn):
        if R.tg.get("Laceration"):
            R.me.add("신속", 2 if lv == 2 else 1, nxt=True)
            if lv:
                R.me.add("피해량 증가", 1, nxt=True)
            if lv == 2:
                R.me.add("공격 레벨 증가", 2, nxt=True)
    return {"start": start}


@reg(9107)
def g9107(R, lv, g):   # 옭아맨 타래: 가장 빠른 아군 1/2/3 의 출혈 스킬 피해량 +12.5/15/20%
    def mods(s, o, turn):
        if R.tag(s, "출혈") and R.speed_rank() <= lv + 1:
            o["dmg"] += (0.125, 0.15, 0.2)[lv]
    return {"mods": mods}


@reg(9108)
def g9108(R, lv, g):   # 경외심 (편성 1·2 / 1~3번): 출혈 스킬, 대상 출혈 횟수 7/5/3 이상이면 +10/15/20%
    if R.slot not in ((1, 2), (1, 2, 3), (1, 2, 3))[lv]:
        return {}

    def mods(s, o, turn):
        if R.tag(s, "출혈") and R.tg.get("Laceration", True) >= (7, 5, 3)[lv]:
            o["dmg"] += (0.1, 0.15, 0.2)[lv]
    return {"mods": mods}


@reg(9109)
def g9109(R, lv, g):   # 안식처: 출혈 스킬 합 승리 (남은 코인/2) 횟수 (코인 2 이하 스킬은 남은 코인 + 3), 다음 턴 그만큼 [공격 레벨 증가]
    def clash(won, rounds):
        s = R.cur
        if won and rounds and s is not None and R.tag(s, "출혈"):
            n = R.left + 3 if nc(s) <= 2 else R.left // 2
            if n:
                R.raw("Laceration", 0, n)
                R.me.add("공격 레벨 증가", n, nxt=True)
    return {"clash": clash}


@reg(9159)
def g9159(R, lv, g):   # 밀라르카: 출혈 스킬 합 위력 +1
    def mods(s, o, turn):
        if R.tag(s, "출혈"):
            o["clash"] += 1
    return {"mods": mods}


@reg(9160, 9162)
def g9160(R, lv, g):   # 찢어진 피주머니 (턴당 3회, 팀 몫 3/7)·출혈성 쇼크 (출혈 5인, 아군당 턴 1회): 합 승리 시 대상 [출혈] 1회 발동
    if g == 9162 and not R.n5("출혈부여"):
        return {}

    def clash(won, rounds):
        if won and rounds and R.tg.get("Laceration") and (g == 9162 and R.q(g, 1) or g == 9160 and R.rnd.random() < 3 * R.share):
            return R.bleed_once()
        return 0.0
    out = {"clash": clash}
    if g == 9162:
        def add(k, pot, cnt, s, reps):
            if bleed_app(k, pot, cnt):   # "[출혈] 위력 또는 특수 출혈을 부여할 때" ([못] 포함, 2026-12-11)
                R.raw("Laceration", 3 * reps, reps)
            return pot, cnt

        def mods(s, o, turn):
            if R.tg.get("Laceration"):
                o["lvl"] += 2   # 모든 적이 출혈이면 방어 레벨 2 감소

        def end(turn):   # 턴 종료 ([출혈] 발동 횟수 x 2) 다음 턴 [방어 레벨 감소] (최대 20): 팀 전체 발동 = 내 발동 x 7
            n = R.t.get("bleeds", 0) * 7
            if n:
                R.raw("방어 레벨 감소", min(20, 2 * n), nxt=True)
        out.update(add=add, mods=mods, end=end)
    return out


@reg(9161)
def g9161(R, lv, g):   # 치성 (출혈 5인): 가장 빠른 아군 출혈 더하기 스킬 코인 +1 피해 +50%, 출혈 스킬 최종 위력 +1
    if not R.n5("출혈부여"):
        return {}

    def mods(s, o, turn):
        if R.tag(s, "출혈"):
            o["final"] += 1
            if R.speed_rank() == 1:
                pw(o, s, 1, 4)
                o["dmg"] += 0.5
    return {"mods": mods}


@reg(9206)
def g9206(R, lv, g):   # 혈향도래: 출혈 스킬로 출혈 걸린 적과 합 위력 +1 (출혈 5인: +1, +10%. 10인 (편성): +2, +15%)
    # 2026-12-11 Gemini 대조: "합을 진행할 때" 라 피해량은 합을 한 공격에만 (post), 흐트러진 보스에게 하는 일방 공격은 빼고, 인원은 편성 12명 실제 수
    f = R.formed("출혈부여")

    def ok(s):
        return R.tag(s, "출혈") and (R.tg.get("Laceration") or any(R.tg.get(k) for k in SP_BL))

    def mods(s, o, turn):
        if ok(s) and s.get("can_clash", True) and not R.tg.state.get("흐트러짐"):
            o["clash"] += 2 if f >= 10 else 1

    def post(s, rounds, left):
        if rounds and ok(s):
            return (0.15 if f >= 10 else 0.1 if f >= 5 else 0.0), 0
        return None
    return {"mods": mods, "post": post}


@reg(9213, 9440)
def g9213(R, lv, g):   # 미니어처 대관람차·퍼레이드의 가면: 혈귀 (라만차랜드) 아군 기본 스킬 코인 +1, 대관람차는 ([누적 소모 혈찬]/10)% 피해량
    if "라만차랜드" not in R.assoc:
        return {}

    def mods(s, o, turn):
        if basic(s):
            if addc(s):   # "기본 스킬 코인 위력 +1" (빼기 코인 줄 없음, 2026-12-11)
                o["coin"] += 1
            if g == 9213:
                o["dmg"] += R.me.get("누적 소모 혈찬") / 1000
    return {"mods": mods}


@reg(9221)
def g9221(R, lv, g):   # 열선 무기: 질투 스킬 적중 시 [출혈] 횟수 (없으면 [화상] 횟수) 1 (턴당 3회). 반격 스킬은 시뮬 밖
    def hit(s, i, head, crit, d):
        if sin(s) == "질투" and R.q(g, 3):
            R.raw("Laceration" if R.tg.get("Laceration") or not R.tg.get("Combustion") else "Combustion", 0, 1)

    def tick(k, n):   # 적 [출혈] 횟수가 1 아래로 떨어질 때 [화상] 횟수 2 이상이면 [화상] 횟수 대신 감소 (턴당 3회)
        if k == "Laceration" and R.tg.get("Laceration") and R.tg.get("Laceration", True) - n < 1 \
                and R.tg.get("Combustion", True) >= 2 and R.q((g, "tick"), 3):
            R.tg.tick("Combustion", n)
            return True
        return False
    return {"hit": hit, "tick": tick}


@reg(9222)
def g9222(R, lv, g):   # 새하얀 캔버스·수작: 출혈 15 이상 적에게 더하기 코인 스킬 적중 시 정신력 3 (부정 효과 3개 이상 6), 인격별 턴 1회
    def hit(s, i, head, crit, d):
        if addc(s) and R.tg.get("Laceration") >= 15 and R.q(g, 1):
            R.me.sp = min(45, R.me.sp + (6 if R.tg.get("@부정 효과") >= 3 else 3))
    return {"hit": hit}


@reg(9223, 9224)
def g9224(R, lv, g):
    """범작·수작: 약지 인격이 [영감]을 얻고, [영감] 약지 인격의 공격 적중 -> 대상 [탐구 대상], 한 번 더 -> [그림 재료].
    정의: [영감] = [그림 재료] 대상 공격 시 피해량 +10%, [그림 재료] = [출혈]이 있으면 색욕 받는 피해량 +10%.
    범작은 색욕·참격 스킬만, 다음 턴에 부여. 수작은 공격 스킬, 바로. 둘 다 들면 수작 하나로 (같은 버프).
    자신이 약지가 아니거나 다른 약지 팀원이 있으면 팀원이 건다고 보고 수작 둘째 턴, 범작 셋째 턴부터 있다고 (가정).
    처치 조건([훌륭한 미감], [더하기 코인 강화])은 시뮬 밖. 수작의 정신력 줄은 g9222"""
    out = g9222(R, lv, g) if g == 9224 else {}
    if R.ta.get("약지", 0) < 1 or (g == 9223 and 9224 in R.lv):
        return out
    ring = "약지" in R.assoc
    mates = R.ta.get("약지", 0) - (1 if ring else 0) >= 1
    late = 1 if g == 9224 else 2

    def start(turn):
        if (mates or not ring) and turn >= late:
            R.v["그림"] = 1
        p = R.v.pop((g, "pend"), 0)
        if p:
            R.v["그림" if R.v.get("탐구") else "탐구"] = 1

    def hit(s, i, head, crit, d):
        if not ring or R.v.get("그림"):
            return
        if g == 9224:
            R.v["그림" if R.v.get("탐구") else "탐구"] = 1
        elif sin(s) == "색욕" or at(s) == "참격":
            R.v[(g, "pend")] = 1

    def mods(s, o, turn):
        if R.v.get("그림"):
            if ring:
                o["dmg"] += 0.1
            if sin(s) == "색욕" and R.tg.get("Laceration"):
                o["dmg"] += 0.1
    out = dict(out)
    out.update(start=start, mods=mods)
    if "hit" in out:
        h0 = out["hit"]

        def hit2(s, i, head, crit, d):
            h0(s, i, head, crit, d)
            hit(s, i, head, crit, d)
        out["hit"] = hit2
    else:
        out["hit"] = hit
    return out


@reg(9234, 9233)
def g9234(R, lv, g):   # 부리 모양 목걸이 (출혈)·노이즈 섞인 무전기 (침잠): [탄환] 스킬 사용 시 다음 턴 [신속] 1 + [공격 위력 증가] 1 / [공격 레벨 증가] 2, 그 키워드 스킬이면 피해량 +(20/코인 수)%
    kr = "출혈" if g == 9234 else "침잠"

    def mods(s, o, turn):
        if "탄환" in sdesc(s):
            if R.q(g, 1):
                R.me.add("신속", 1, nxt=True)
                R.me.add("공격 위력 증가" if g == 9234 else "공격 레벨 증가", 1 if g == 9234 else 2, nxt=True)
            if R.tag(s, kr):
                o["dmg"] += 0.2 / nc(s)
    return {"mods": mods}


@reg(9237)
def g9237(R, lv, g):   # 워킹 베이스 (편성 3 / 3·4번): 턴 시작 [텐션 업] 1 (분노·색욕 +5%), 적중 25% (출혈·화상 스킬 50/75/100%) 로 1 더 (최대 3)
    hold = ((3,), (3, 4), (3, 4))[lv]
    if R.slot not in hold:
        # 보유자의 적중이 자신과 무작위 아군 1명 (++ 2명)에게도 [텐션 업] 1: 보유자 턴당 적중 3회, 확률 절반쯤, 아군 6명 중,
        # 턴 중간에 받아 절반만 쓴다고 본 기대값 (가정). 텐션 업은 턴 종료 소멸
        e = min(3.0, len(hold) * 3 * 0.5 * (2 if lv == 2 else 1) / 6 * 0.5)

        def coin_m(s, i):
            return 0.05 * e if sin(s) in ("분노", "색욕") else 0.0
        return {"coin": coin_m}

    def start(turn):
        R.t["tension"] = 1

    def hit(s, i, head, crit, d):
        p = (0.5, 0.75, 1.0)[lv] if (R.tag(s, "출혈") or R.tag(s, "화상")) else 0.25
        if R.rnd.random() < p:
            R.t["tension"] = min(3, R.t.get("tension", 0) + 1)

    def coin(s, i):
        return 0.05 * R.t.get("tension", 0) if sin(s) in ("분노", "색욕") else 0.0
    return {"start": start, "hit": hit, "coin": coin}


@reg(9262, 9263, 9264, 9268)
def g9262(R, lv, g):   # 약지 기프트: 약지 인격 피해량 +10% (수작 +20%), 공격 종료·기본 스킬 적중 물리 내성 약화 1 (턴 2회)
    if "약지" not in R.assoc or (g in (9263, 9264) and R.ta.get("약지", 0) < 2):
        return {}
    dmg = 0.2 if g in (9263, 9264) else 0.1
    who = {9263: "신체파", 9264: "야수파"}.get(g)
    typ = {9263: "참격", 9264: "타격"}.get(g)

    def mods(s, o, turn):
        o["dmg"] += dmg
        if g == 9268 and R.tg.get("Laceration") and R.rnd.random() < 1 / max(1, R.ta.get("약지", 1)) / 7:   # ([출혈]을 보유한 적 수)명 (2026-12-11)
            o["dmg"] += 0.1

    def aend(s):
        if g == 9262 and R.q(g, 2):
            R.t[("rw", g)] = R.t.get(("rw", g), 0) + R.rnd.choice((1, 0, 0))   # 무작위 물리 내성 하나 (내 유형 1/3)

    def hit(s, i, head, crit, d):
        if who and who in R.assoc and basic(s) and not R.k.get(g) and R.q(g, 2):
            R.k[g] = 1
            R.t[("rt", g)] = R.t.get(("rt", g), 0) + 1

    def static(s):   # 기프트마다 자기가 건 내성 약화만 (같은 묶음의 약지 기프트끼리 두 번 세지 않게)
        return 0.1 * (R.t.get(("rw", g), 0) + (R.t.get(("rt", g), 0) if at(s) == typ else 0))
    out = {"mods": mods, "aend": aend, "hit": hit, "static": static}
    if who and who in R.assoc:
        # 턴 시작 모든 적 [출혈] 위력 합 99 이상이면 [육체미]/[야성미] 1 (턴 종료 소멸): 출혈 20 이상 적에게 기본 스킬 코인 위력 +1, 피해량 +20%.
        # [야성미]: 공격 시작 시 대상 정신력 15 이하 또는 [침잠] 20 이상이면 다음 턴 [타격 위력 증가] 1 (턴당 1회).
        # [육체미]의 특수 충전 소모 줄은 신체파 인격에 특수 충전 소모 스킬이 없어 뺀다
        def start(turn):
            if R.tg.get("Laceration") >= 99:
                R.t[("미", g)] = 1

        def mods2(s, o, turn):
            mods(s, o, turn)
            if R.t.get(("미", g)) and basic(s):
                if R.tg.get("Laceration") >= 20:
                    if addc(s):
                        o["coin"] += 1
                    o["dmg"] += 0.2
                if g == 9264 and (R.tsp() <= 15 or R.tg.get("Sinking") >= 20) and R.q((g, "야"), 1):
                    R.me.add("타격 위력 증가", 1, nxt=True)
        out.update(start=start, mods=mods2)
    return out


@reg(9275, 9413)
def g9275(R, lv, g):   # N사 고정팀 가방·못과 망치의 책: 출혈 스킬 적중 (합 승리) 시 [못] 1 (1~2). [못]: 턴 시작 출혈 1, 횟수 +수치. N사 광신도 [광신] 1
    def hit(s, i, head, crit, d):
        if g == 9275 and R.tag(s, "출혈") and not R.k.get(g):
            R.k[g] = 1
            R.raw("못", 1)

    def clash(won, rounds):
        if g == 9413 and won and rounds and R.cur is not None and R.tag(R.cur, "출혈"):
            R.raw("못", R.rnd.choice((1, 2)))

    # [못] 정의 (턴 시작 출혈 1·횟수 +수치, 턴 종료 절반)는 giftfx 본체 (NAIL_GIFTS) 가 대상에 한 번 건다

    def mods(s, o, turn):   # 못과 망치의 책: N사 광신도 턴 시작 [광신] 1 (못이 있는 대상 최종 위력 +1). 완전함과 같이 들면 완전함 몫
        if g == 9413 and "N사 광신도" in R.assoc and R.tg.get("못"):   # 완전함과 같이 들어도 겹침 (같은 효과 조합 기프트는 겹친다, 사용자 규칙. 2026-12-11)
            o["final"] += 1
    return {"hit": hit, "clash": clash, "mods": mods}


@reg(9404)
def g9404(R, lv, g):   # 갇힌 구더기: 색욕·탐식 공격 적중 [구더기] 2 (출혈 스킬 3): 턴 종료 수치만큼 탐식 피해, 출혈 횟수 +1, 1 감소
    def hit(s, i, head, crit, d):
        if sin(s) in ("색욕", "탐식") and basic(s):
            R.t["mag"] = R.t.get("mag", 0) + (3 if R.tag(s, "출혈") else 2)

    def end(turn):
        m = R.v.get("mag", 0) + R.t.get("mag", 0)
        kw = m
        if m:
            R.raw("Laceration", 0, 1)
        R.v["mag"] = max(0, m - 1)
        return kw
    return {"hit": hit, "end": end}


@reg(9415)
def g9415(R, lv, g):   # 불결함: 출혈 스킬로 출혈 걸린 적 공격 피해량 +15% (체력 33% 이하 +25%)
    def mods(s, o, turn):
        if R.tag(s, "출혈") and R.tg.get("Laceration"):
            o["dmg"] += 0.25 if R.tg.state.get("체력%", 100) <= 33 else 0.15
    return {"mods": mods}


@reg(9437, 9804)
def g9437(R, lv, g):   # 라만차랜드 자유이용권 (출혈+파열 10 이상, 스킬당 2회)·물 속의 달 ([파열] 5 이상, 스킬당 3회): 적중 시 [호흡] 1, 횟수 1
    def hit(s, i, head, crit, d):
        ok = R.tg.get("Laceration") + R.tg.get("Burst") >= 10 if g == 9437 else R.tg.get("Burst") >= 5
        if ok and R.k.get(g, 0) < (2 if g == 9437 else 3):
            R.k[g] = R.k.get(g, 0) + 1
            R.me.add("Breath", 1, 1)
    out = {"hit": hit}
    if g == 9804:
        # "[파열], [호흡]을 부여하거나 획득하는 공격 스킬을 보유한 인격이 편성된 수": 둘 다 가진 인격도 한 명 (전에는 파열 수 + 호흡 수로 12명을 넘었다)
        f = R.form("파열호흡")

        def crit(s):
            return (0.1 + 0.03 * f) if R.tg.get("Burst") >= 20 else 0.0
        out["crit"] = crit
    return out


@reg(9714)
def g9714(R, lv, g):   # 조각난 칼날: 전투 중 처음 출혈 부여에 횟수 2 더 (흑운회: 효과가 강화되어 대신 처음 피해에 [출혈] 4, 횟수 4)
    if "흑운회" in R.assoc:
        def hit(s, i, head, crit, d):
            if not R.v.get((g, 1)):
                R.v[(g, 1)] = 1
                R.raw("Laceration", 4, 4)
        return {"hit": hit}

    def add(k, pot, cnt, s, reps):
        if bleed_app(k, pot, cnt) and s is not None and not R.v.get(g):   # 특수 출혈 포함 (2026-12-11)
            R.v[g] = 1
            if k == "Laceration":
                cnt += 2
            else:
                R.raw("Laceration", 0, 2)
        return pot, cnt
    return {"add": add}


@reg(9744)
def g9744(R, lv, g):   # 치사랑: 기본 스킬로 출혈 부여마다 횟수 2 (팀 턴당 3회), 대상 출혈 횟수당 피해량 +1% (최대 20%)
    def add(k, pot, cnt, s, reps):
        if bleed_app(k, pot, cnt) and (s is None or basic(s)) and R.q(g, 3):   # 특수 출혈 포함 (2026-12-11)
            if k == "Laceration":
                cnt += 2
            else:
                R.raw("Laceration", 0, 2 * (reps if s is None else 1))
        return pot, cnt

    def mods(s, o, turn):
        o["dmg"] += min(0.2, R.tg.get("Laceration", True) / 100)
    return {"add": add, "mods": mods}


@reg(9795)
def g9795(R, lv, g):   # 떨어진 한 방울 (혈찬 3인): 대상 [출혈] 30 이상이면 15 로 줄이고 그만큼 [혈찬], 10 당 혈찬 인격 다음 턴 위력 +1 피해량 +1 (최대 4)
    if R.T.get("혈찬소모", 0) < 3:
        return {}

    def start(turn):
        p = R.tg.get("Laceration")
        if p >= 30:
            R.tg.st["Laceration"][0] = 15
            red = p - 15
            R.me.add("혈찬", red)
            if R.ia.get("혈찬소모"):
                R.me.add("공격 위력 증가", min(4, red // 10), nxt=True)
                R.me.add("피해량 증가", min(4, red // 10), nxt=True)
    return {"start": start}


@reg(9798)
def g9798(R, lv, g):
    """탐하는 가시: 스테이지 시작 [혈찬] 100. 턴 시작 [출혈]이 있는 적에게 [탐식극] 2 (모든 적이면 4, 보스 하나라 4).
    정의 [탐식극] (최대 9): 턴 종료 색욕 공명 수만큼 [출혈] 횟수 증가 (최대 5), 1 감소.
    지닌 채로 [출혈] 위력이 99 를 넘게 부여되면 넘친 만큼 [혈찬], 다음 턴 그만큼 [방어 레벨 감소] (최대 5).
    색욕 공명 수: 출전 인원 손패로 뽑음 (GiftRun.res_count)"""
    def start(turn):
        if turn == 0:
            R.me.add("혈찬", 100)
        if R.tg.get("Laceration"):
            R.v["thorn"] = min(9, R.v.get("thorn", 0) + 4)
        dl = R.v.pop(("thorn_dl", turn), 0)
        if dl:
            R.raw("방어 레벨 감소", dl)

    def add(k, pot, cnt, s, reps):   # 부여 가로채기 안이라 대상 next 를 바로 건드리지 않고 다음 턴 시작에 건다 (턴 시작 next 적용 중일 수 있음)
        if k == "Laceration" and pot > 0 and R.v.get("thorn"):
            over = R.tg.get("Laceration") + pot - 99
            if over > 0:
                if R.ia.get("혈찬소모"):
                    R.me.add("혈찬", over)
                key = ("thorn_dl", R.turn + 1)
                R.v[key] = min(5, R.v.get(key, 0) + over)
        return pot, cnt

    def end(turn):
        if R.v.get("thorn"):
            n = R.res_count("색욕")   # 턴 종료 색욕 공명 수 (2026-12-11 공명 확률: 전에는 공명 확률로 2, 같은 확률로 1 더)
            if n and R.tg.get("Laceration"):
                R.raw("Laceration", 0, min(5, n))
            R.v["thorn"] -= 1
        return 0.0
    return {"start": start, "add": add, "end": end}


@reg(9842)
def g9842(R, lv, g):   # 피로 된 살점: 혈찬 인격 편성 수 N: 첫 턴 [혈찬] N x 20 (최대 100), [출혈] 3/3. 적이 받는 출혈 피해 +N x 5% (최대 20%)
    n = R.form("혈찬소모")
    if n < 1:   # 편성 0명이어도 첫 턴 [출혈] 3, 횟수 3 은 준다
        def start0(turn):
            if turn == 0:
                R.raw("Laceration", 3, 3)
        return {"start": start0}

    def begin():
        R.bleed_m += min(0.2, 0.05 * n)

    def start(turn):
        if turn == 0:
            R.me.add("혈찬", min(100, int(n * 20)))
            R.raw("Laceration", 3, 3)
    return {"begin": begin, "start": start}


@reg(9843)
def g9843(R, lv, g):   # 경혈식 글레이브: 모든 아군 [주조된 경혈] (N-2, 최대 3): 출혈 걸린 적과 합 위력 +1, 턴 종료 1 감소
    n = min(3, int(R.form("혈찬소모")) - 2)
    if n <= 0:
        return {}

    def mods(s, o, turn):
        if turn < n and R.tg.get("Laceration"):
            o["clash"] += 1
    return {"mods": mods}


# ══ 진동 ══
@reg(9015)
def g9015(R, lv, g):   # 고혈: 흐트러진 적에게 +10/12.5/15% (진동 스킬·나태 +20/25/30%)
    def mods(s, o, turn):
        if R.tg.state.get("흐트러짐"):
            big = R.tag(s, "진동") or R.tag(s, "진동폭발") or amp_skill(s) or sin(s) == "나태"
            o["dmg"] += ((0.2, 0.25, 0.3) if big else (0.1, 0.125, 0.15))[lv]
    return {"mods": mods}


@reg(9016)
def g9016(R, lv, g):   # 초록빛 결실: 흐트러지지 않은 적에게 탐식 스킬 적중 또는 스킬로 [진동] 위력 부여 시 [진동] 4/6/8
    v = (4, 6, 8)[lv]

    def add(k, pot, cnt, s, reps):
        if k == "Vibration" and pot > 0 and not R.tg.state.get("흐트러짐"):
            R.raw("Vibration", v * reps, 0)
        return pot, cnt

    def hit(s, i, head, crit, d):
        if sin(s) == "탐식" and not R.tg.state.get("흐트러짐"):   # 적중 시는 코인마다 (사용자 규칙, 2026-12-11: 스킬당 1회였음)
            R.raw("Vibration", v, 0)
    return {"add": add, "hit": hit}


@reg(9031)
def g9031(R, lv, g):   # 닉시 다이버전스: 첫 턴 [진동] 4/4/5, 횟수 같은 수. 질투 스킬 적중 [진동] 2/2/3
    def start(turn):
        if turn == 0:
            v = (4, 4, 5)[lv]
            R.raw("Vibration", v, v)

    def hit(s, i, head, crit, d):
        if sin(s) == "질투":
            R.raw("Vibration", (2, 2, 3)[lv], 0)
    return {"start": start, "hit": hit}


@reg(9044)
def g9044(R, lv, g):   # 진동형 팔찌: 적중 시 다음 턴 [진동] 1 (++ 2), 분노 2/3/4
    def hit(s, i, head, crit, d):
        R.raw("Vibration", (2, 3, 4)[lv] if sin(s) == "분노" else (1, 1, 2)[lv], 0, nxt=True)
    return {"hit": hit}


@reg(9086)
def g9086(R, lv, g):   # 잔향: 턴 종료 [진동] 10/8/5 이상 다음 턴 [속박] 2 (+ 방어 레벨 감소 2/3), 20/15/10 이상 [마비] 1 (+ 방어 레벨 감소 2/4)
    def end(turn):
        v = R.tg.get("Vibration")
        if v >= (10, 8, 5)[lv]:
            R.raw("속박", 2, nxt=True)
            big = v >= (20, 15, 10)[lv]
            if big:
                R.raw("마비", 1, nxt=True)
            dd = ((0, 0), (2, 2), (3, 4))[lv][1 if big else 0]
            if dd:
                R.raw("방어 레벨 감소", dd, nxt=True)
    return {"end": end}


@reg(9091, 9092)
def g9091(R, lv, g):   # 진실의 종·연성진동 (진동 5인): 공격 스킬로 진동 폭발 -> [취약] 1 (+ 다음 턴, ++ 2) / 연성진동 [진동] 5, [취약] 2 이번·다음 턴 (스킬당 1회). 연성진동 첫 턴 [진동] 5/5
    if g == 9092 and not R.n5("진동부여"):
        return {}

    def tburst():
        # "(공격 스킬을 사용하여 진동 폭발 부여 시, 스킬 당 최대 1회)": 스킬 중 폭발은 스킬당 1회, 턴 종료 폭우 같은 폭발은 제한 없음
        if R.in_skill:
            if R.k.get(g):
                return 0.0
            R.k[g] = 1
        if g == 9092:   # 이번 턴과 다음 턴 [진동] 위력 5, [취약] 2
            R.raw("Vibration", 5, 0)
            R.raw("Vibration", 5, 0, nxt=True)
            R.raw("취약", 2)
            R.raw("취약", 2, nxt=True)
        else:
            v = 2 if lv == 2 else 1
            R.raw("취약", v)
            if lv:
                R.raw("취약", v, nxt=True)
        return 0.0

    def start(turn):
        if g == 9092 and turn == 0:
            R.raw("Vibration", 5, 5)

    def amp():   # 연성진동: [진폭 변환]·[진폭 얽힘] 시 [취약] 1 (턴당 3회)
        if g == 9092 and R.q((g, "amp"), 3):
            R.raw("취약", 1)
        return 0.0

    def end(turn):
        # 연성진동: 이번 턴 대상에게 진동 폭발 3회 -> 다음 턴 시작 강제 흐트러짐 + 현재 체력 66%·33% 흐트러짐 구간 (전투당 1회, GiftRun.boss_turn).
        # 대상은 하나라 팀원의 폭발도 센다: 진동 폭발 스킬을 가진 팀원은 턴마다 한 번 폭발한다고 (가정)
        if g == 9092 and not R.v.get((g, "force")):
            mates = max(0, R.T.get("진동폭발", 0) - (1 if R.ia.get("진동폭발") else 0))
            if R.burst_turn + mates >= 3:
                R.v[(g, "force")] = 1
                R.force_stg = turn + 1
        return 0.0
    return {"tburst": tburst, "start": start, "amp": amp, "end": end}


@reg(9112)
def g9112(R, lv, g):   # 극독성 외피: 진동 스킬 합 승리 (남은 코인/2 / 남은 코인 (++ 횟수 절반)) [진동]
    def clash(won, rounds):
        if won and rounds and R.cur is not None and R.tag(R.cur, "진동"):
            p = R.left // 2 if lv == 0 else R.left
            if p:
                R.raw("Vibration", p, R.left // 2 if lv == 2 else 0)
    return {"clash": clash}


@reg(9113)
def g9113(R, lv, g):   # 시큼한 주향 (편성 1·2 / 1~3): 진동 스킬 레벨 +2/2/3, 진동이고 흐트러진 대상 피해량 +(단계 x 7.5/10/12.5)% (진동 스킬 x2)
    if R.slot not in ((1, 2), (1, 2, 3), (1, 2, 3))[lv]:
        return {}

    def mods(s, o, turn):
        v = R.tag(s, "진동")
        if v:
            o["lvl"] += (2, 2, 3)[lv]
        if R.tg.get("Vibration") and R.tg.state.get("흐트러짐"):   # +(흐트러짐 단계 x 7.5)% (2026-12-11: 단계를 안 곱했다)
            o["dmg"] += (0.075, 0.1, 0.125)[lv] * (2 if v else 1) * max(1, (R.boss or {}).get("stg", 1))
    return {"mods": mods}


@reg(9114, 9434)
def g9114(R, lv, g):   # 거울 촉각 공감각·손거울: 진동 스킬로 적을 흐트러뜨리면 다음 턴 대상 [진동] 위력 x1.5 (단일 대상) / x2. 손거울: 2턴부터 [속박] 5, [방어 레벨 감소] 3
    m = 1.5 if g == 9114 else 2.0

    def mul():
        v = R.tg.st.get("Vibration")
        if v:
            v[0] = min(R.tg.caps.get("Vibration", 99), int(v[0] * m))

    def start(turn):
        st = R.tg.state.get("흐트러짐", 0)
        if R.v.pop(("stg_mul", g), 0):
            mul()
        if st and not R.v.get(("stg_prev", g)) and R.T.get("진동부여", 0):
            # "흐트러뜨릴 경우 다음 턴에": 지난 턴 종료에 흐트러졌으면 (until == 이번 턴) 이번 턴이 '다음 턴', 이번 턴 시작에 흐트러졌으면 다음 턴
            # (2026-12-11 Gemini 대조: 늘 한 턴 늦었다)
            if (R.boss or {}).get("until", turn + 1) <= turn:
                mul()
            else:
                R.v[("stg_mul", g)] = 1
        R.v[("stg_prev", g)] = st
        if g == 9434 and turn >= 1:
            R.tg.state["속도"] = R.tg.state.get("속도", 0) - 5
            R.raw("방어 레벨 감소", 3)
    return {"start": start}


@reg(9115)
def g9115(R, lv, g):   # 톱니바퀴 태엽 (편성 1·2): 진동 스킬 합 위력 +1, 진동 대상에게 진동 스킬 피해량 +(진동 위력 + 5)% (오만: 위력+횟수+5)
    if R.slot not in (1, 2):
        return {}

    def mods(s, o, turn):
        if R.tag(s, "진동"):
            o["clash"] += 1
            if R.tg.get("Vibration"):
                o["dmg"] += (R.tg.get("Vibration") + (R.tg.get("Vibration", True) if sin(s) == "오만" else 0) + 5) / 100
    return {"mods": mods}


@reg(9163, 9166, 9167)
def g9163(R, lv, g):   # 보석 진동자·진원점·무진팔방종: 자신의 [진동] 횟수를 소모한 스킬로 합 승리, 대상 진동 없으면 대상 횟수 2/3 (나태 공명 3). 진원점·무진: 턴 시작 합 위력 +(자신 진동 횟수/5) (최대 3)
    if g in (9166, 9167) and not R.n5("진동부여"):
        return {}

    def clash(won, rounds):
        s = R.cur
        if not (won and rounds and s is not None):
            return
        own = consumes(s, "진동")
        # 무진팔방종: 진동을 거는·자신의 진동 횟수를 소모하는 스킬로 합 승리 -> 남은 코인만큼 대상 [진동] 위력, 자신의 [진동] 횟수 증가 (스킬당 최대 3),
        # 대상에게 진동이 없으면 대상 횟수 3. 보석 진동자·진원점은 자신의 진동 횟수를 소모한 스킬만
        hit = (R.tag(s, "진동") or own) if g == 9167 else own
        had = R.tg.get("Vibration")   # "대상에게 [진동]이 없으면": 남은 코인만큼 위력을 걸기 전 (2026-12-11 Gemini 대조: 건 뒤에 봐서 늘 있음)
        if g == 9167 and hit and R.left:
            R.raw("Vibration", R.left, 0)
            R.me.add("Vibration", 0, min(3, R.left))
        if hit and not had:
            # 보석 진동자 "해당 공격 스킬을 포함하여 나태 공명 3 이상": 이 스킬이 나태이고 나태 스킬을 낸 팀원 2명 이상 (2026-12-11 공명 확률)
            R.raw("Vibration", 0, 3 if (g != 9163 or R.rnd.random() < R.resp("나태", 3, s)) else 2)

    def start(turn):   # "턴 시작 시 합 위력이 (자신의 [진동] 횟수/5)만큼": 턴 시작 값 (2026-12-11)
        R.t["vib0"] = R.me.get("Vibration", True)

    def mods(s, o, turn):
        if g in (9166, 9167):
            o["clash"] += min(3, (1 if g == 9167 else 0) + R.t.get("vib0", 0) // 5)
        # 무진팔방종 "스킬의 피해량 +(자신이 소모한 [진동] 횟수 + 적이 보유한 [진동] 위력 + 5)% (E.G.O 스킬 제외, 최대 50%)": 스킬 제한 없음
        if g == 9167 and basic(s):
            used = R.spent.get("Vibration", 0) if consumes(s, "진동") and isinstance(R.spent.get("Vibration", 0), (int, float)) else 0
            o["dmg"] += min(0.5, (used + R.tg.get("Vibration") + 5) / 100)
    return {"clash": clash, "mods": mods, "start": start}


@reg(9164)
def g9164(R, lv, g):   # 흔들리는 술통: 턴 시작 자신 [진동] 횟수 8 이상이면 합 위력 +1
    def start(turn):   # "턴 시작 시 자신의 [진동] 횟수가 8 이상이면": 턴 시작 값 (2026-12-11: [사용시] 소모 뒤 값을 봤다)
        R.t["vib0"] = R.me.get("Vibration", True)

    def mods(s, o, turn):
        if R.t.get("vib0", 0) >= 8:
            o["clash"] += 1
    return {"mods": mods, "start": start}


@reg(9165)
def g9165(R, lv, g):   # 감합된 톱니바퀴 (진동 5인): 진폭 변환·얽힘 시 [취약] 1 (턴 1회)
    if not R.n5("진동부여"):
        return {}

    def amp():   # 실제로 진폭 변환·얽힘이 걸릴 때 (스킬 설명에 '진폭' 만 있어도 켜지던 것을 고침). 폭발 6회 흐트러짐 구간은 넣지 않음 (조합 재료)
        if R.q(g, 1):
            R.raw("취약", 1)
        return 0.0
    return {"amp": amp}


@reg(9214)
def g9214(R, lv, g):   # 달궈진 망치: 대상 [진동 - 작열] 이 있으면 기본 스킬 적중 [화상] 1 (3회), 작열 15 이상이면 화상 횟수 1 (2회)
    def hit(s, i, head, crit, d):
        if basic(s) and "진동 - 작열" in R.tg.st:
            if R.k.get(g, 0) < 3:
                R.k[g] = R.k.get(g, 0) + 1
                R.raw("Combustion", 1, 0)
            if R.tg.get("진동 - 작열") >= 15 and R.k.get((g, 1), 0) < 2:
                R.k[(g, 1)] = R.k.get((g, 1), 0) + 1
                R.raw("Combustion", 0, 1)

    def tburst():   # [화상] 3당 진동 폭발로 인한 흐트러짐 손상 +1% (최대 15%)
        if "진동 - 작열" in R.tg.st:
            R.tb_add += R.tg.get("Vibration") * min(0.15, R.tg.get("Combustion") // 3 / 100)
        return 0.0
    return {"hit": hit, "tburst": tburst}


@reg(9254)
def g9254(R, lv, g):   # 한 잔 더!: 진동·충전 횟수를 소모하는 기본 스킬 +20%, 소모한 횟수 절반 돌려받음
    def mods(s, o, turn):
        if basic(s) and (R.tag(s, "충전소모") or consumes(s, "진동")):
            o["dmg"] += 0.2

    def send(s):
        # 소모한 횟수의 절반 돌려받음 (최소 1, 특수 충전 포함: 그 인격의 충전 자원 R.CH). [진동]은 자신의 진동 횟수를 소모한 스킬만
        # (sim 의 소모 장부는 대상 진동 횟수 소모도 같은 이름으로 적어서, 자신에게 돌려주면 없던 자기 진동 횟수가 생겼다)
        # 원문 "스킬 종료 시": 다른 기프트의 "공격 종료 시"(aend, 하츠 파워드 쥬얼의 남은 횟수 전부 소모 등) 뒤에 돌려받는다 (2026-12-11)
        if basic(s):
            u = R.used_charge()
            if u > 0:
                R.me.add(R.CH, 0, max(1, int(u) // 2))
            u = R.spent.get("Vibration", 0)
            if isinstance(u, (int, float)) and u > 0 and OWN_VIB.search(sdesc(s)):
                R.me.add("Vibration", 0, max(1, int(u) // 2))
        return 0.0
    return {"mods": mods, "send": send}


@reg(9255)
def g9255(R, lv, g):   # 박수 짝짝!: 진동 기본 스킬 합 승리 시 무작위 특수 진동으로 진폭 얽힘 (턴 1회)
    def clash(won, rounds):
        s = R.cur
        if won and rounds and s is not None and basic(s) and (R.tag(s, "진동") or amp_skill(s)) and R.q(g, 1) and R.tg.get("Vibration"):
            # 특수 진동의 효과(반향·과다출혈·붕괴·사슬)는 엔진 공통 (인격 스킬이 거는 특수 진동도 효과 없음). 여기서는 표식과 진폭 얽힘 반응 기프트만
            R.raw("진동 - " + R.rnd.choice(("작열", "과다출혈", "반향", "붕괴", "사슬")), 1)
            if "진폭 얽힘" not in R.tg.st:
                R.raw("진폭 얽힘", 1)
            return R.on_amp()
        return 0.0
    return {"clash": clash}


@reg(9298)
def g9298(R, lv, g):   # 검은색 트리코른: 합마다 [진동] 2 (스킬당 3회), 기본 공격 크리티컬이면 진동 폭발, 횟수 1 감소 (스킬당 1회)
    def clash(won, rounds):
        for _ in range(min(3, rounds)):
            R.raw("Vibration", 2, 0)

    def hit(s, i, head, crit, d):
        if crit and basic(s) and R.tg.get("Vibration") and not R.k.get(g):
            R.k[g] = 1
            kw = R.tg.get("Vibration") * 0.5 + R.burst_ev()   # "[진동 폭발]. 대상의 [진동] 횟수 1 감소": 폭발 먼저 (2026-12-11)
            if R.tg.get("Vibration"):
                R.tg.st["Vibration"][1] -= 1
                if R.tg.st["Vibration"][1] <= 0:
                    del R.tg.st["Vibration"]
            return 0.0, kw
        return None

    def crit(s):   # 적이 [진폭 변환] 상태면 크리티컬 피해량 +10% ([진동 - 중첩] 1당 +5% 는 정의가 데이터에 없어 넣지 않음)
        return 0.1 if basic(s) and "진폭 변환" in R.tg.st else 0.0
    return {"clash": clash, "hit": hit, "crit": crit}


@reg(9299)
def g9299(R, lv, g):   # 신체 적응용 장치: [진동 - 붕괴] 대상 진동 폭발 시 (감소한 방어 레벨)% 나태 피해 (최대 15%)
    def tburst():
        if "진동 - 붕괴" in R.tg.st:
            return R.tg.get("Vibration") * 0.5 * min(0.15, R.tg.get("방어 레벨 감소") / 100)
        return 0.0
    return {"tburst": tburst}


@reg(9407, 9408)
def g9407(R, lv, g):   # 오더메이드 (편성 3번)·귀신 들린 신발 (편성 2번): 턴 시작 [피해량 증가] 1, [위력 증가] 1
    if R.slot != (3 if g == 9407 else 2):
        return {}

    def begin():   # 오더메이드: 스테이지 시작 시 [진동] 횟수 3 획득
        if g == 9407:
            R.me.add("Vibration", 0, 3)

    def start(turn):
        R.me.add("피해량 증가", 1)
        R.me.add("공격 위력 증가", 1)
        if g == 9408 and turn == 0:   # 귀신 들린 신발: 스테이지 시작 시 자신 [침잠] 횟수 3 (자신 [침잠]은 시뮬이 셈)
            R.me.add("Sinking", 0, 3)
    return {"begin": begin, "start": start}


@reg(9706)
def g9706(R, lv, g):   # 기름때 찌든 스패너: 타격 +10%, 타격 마지막 코인 적중 [진동] 2 (턴 1회)
    def mods(s, o, turn):
        if at(s) == "타격":
            o["dmg"] += 0.1

    def hit(s, i, head, crit, d):
        if at(s) == "타격" and i == len(s["coins"]) - 1 and R.q(g, 1):
            R.raw("Vibration", 2, 0)
    return {"mods": mods, "hit": hit}


@reg(9721)
def g9721(R, lv, g):   # 은빛 시계 케이스: 진동 공격 스킬 피해량 +10%, 이번 턴 처음 진동 폭발이면 다음 턴 [진동] 횟수 2
    def on(s):   # [진동] 위력·횟수 또는 특수 진동을 부여하는 공격 스킬 (진동 폭발만 있는 스킬은 아님)
        return s is not None and basic(s) and (R.tag(s, "진동") or amp_skill(s))

    def mods(s, o, turn):
        if on(s):
            o["dmg"] += 0.1

    def tburst():   # 그 스킬로 이번 턴 처음 진동 폭발 -> 다음 턴 [진동] 횟수 2 (턴 종료 폭우 같은 기프트 폭발 제외)
        if R.skill_burst() and on(R.cur) and R.q(g, 1):
            R.raw("Vibration", 0, 2, nxt=True)
        return 0.0
    return {"mods": mods, "tburst": tburst}


@reg(9722)
def g9722(R, lv, g):   # 빛바랜 시계 케이스: 나보다 빠른 적과 합 위력 +1, 피해 시 다음 턴 [진동] 3, 횟수 2 (턴 1회)
    def mods(s, o, turn):
        if R.spd_diff() < 0:
            o["clash"] += 1

    def hit(s, i, head, crit, d):
        if R.spd_diff() < 0 and R.q(g, 1):
            R.raw("Vibration", 3, 2, nxt=True)
    return {"mods": mods, "hit": hit}


@reg(9724, 9725)
def g9724(R, lv, g):   # 에칭·녹슨 시계침: 첫 턴 (9 - 적 속도, 최소 3) [진동] (녹슨: 횟수 절반 올림). 에칭: 진동 12 이상 대상 피해량 +10%
    def start(turn):
        if turn == 0:
            p = max(3, 9 - R.tg.state.get("속도", 6))
            R.raw("Vibration", p, math.ceil(p / 2) if g == 9725 else 0)

    def mods(s, o, turn):
        if g == 9724 and R.tg.get("Vibration") >= 12:
            o["dmg"] += 0.1
    return {"start": start, "mods": mods}


@reg(9726)
def g9726(R, lv, g):   # 낙수의 잔: 진동 인격 합 승리 [진동] 2/2 (팀 턴 2회), 유로지비 3/3 (3회). 공격 레벨 높은 적과 합 위력 +2, 승리 피해량 +20% (보스는 레벨이 높다)
    if not R.ia.get("진동부여"):
        return {}
    yu = "유로지비" in R.assoc

    def clash(won, rounds):
        if won and rounds and R.rnd.random() < (3 if yu else 2) / max(1, R.T.get("진동부여", 1)):
            v = 3 if yu else 2
            R.raw("Vibration", v, v)

    def mods(s, o, turn):
        o["clash"] += 2

    def post(s, rounds, left):
        return (0.2, 0) if rounds and left else None
    return {"clash": clash, "mods": mods, "post": post}


@reg(9730)
def g9730(R, lv, g):   # 회중시계 타입 Y (진동 5인): 진동 인격 스킬 3 코인 +2 (빼기 기본 +8/n), +25%. 유로지비: 코인 +2 더, +(25 + 대상 진동 위력·횟수, 최대 100)%, 턴 시작 자신 진동 횟수 3
    if not (R.n5("진동부여") and R.ia.get("진동부여")):
        return {}
    yu = "유로지비" in R.assoc

    def mods(s, o, turn):
        if slot(s) == "S3":
            pw(o, s, 2, 8)   # 유로지비 "효과가 강화되어 스킬 3의 코인 위력 +2": 같은 +2 (2026-12-11 Gemini 대조: +2 를 또 더했다. 장부의 다른 '강화되어' 와 같이 대체)
            if yu:
                o["dmg"] += min(1.0, (25 + R.tg.get("Vibration") + R.tg.get("Vibration", True)) / 100)
            else:
                o["dmg"] += 0.25

    def start(turn):
        if yu:
            R.me.add("Vibration", 0, 3)
    return {"mods": mods, "start": start}


@reg(9812)
def g9812(R, lv, g):   # 엇낀 시간: 진폭 변환·얽힘 시 진동 폭발 (인격 턴 1/2/3회)
    def amp():   # 실제로 걸릴 때마다 (기프트가 거는 박수 짝짝!·예지안 포함. 전에는 스킬 설명에 '진폭' 이 있으면 공격 끝에 한 번)
        if R.tg.get("Vibration") and R.q(g, lv + 1):
            return R.tg.get("Vibration") * 0.5 + R.burst_ev()
        return 0.0
    return {"amp": amp}


@reg(9816)
def g9816(R, lv, g):   # 초정밀 시간 가속 장치 (편성 1번, 진동 기본 스킬 인격): [초정밀 시간 가속] 5 (턴 종료 1 감소, 1 은 유지): 속도, 기본 위력 +수치, 피해량 +수치 x 10%
    if R.slot != 1 or not (R.ia.get("진동부여") or R.ia.get("진동폭발")):
        return {}

    def start(turn):
        R.me.state["속도"] = R.me.state.get("속도", 0) + max(1, 5 - turn)

    def mods(s, o, turn):
        v = max(1, 5 - turn)
        if R.tag(s, "진동") or R.tag(s, "진동폭발"):
            o["base"] += v
            o["dmg"] += 0.1 * v

    def tburst():   # 정의 "적에게 진동 폭발로 가하는 흐트러짐 손상 (수치 x 10)% 증가" (2026-12-11 Gemini 대조: 빠져 있었음). 자기 스킬 폭발만
        if R.skill_burst():
            R.tb_add += R.tg.get("Vibration") * 0.1 * max(1, 5 - R.turn)
        return 0.0
    return {"start": start, "mods": mods, "tburst": tburst}


@reg(9820)
def g9820(R, lv, g):   # 흑철마갑: 방어 레벨이 가장 높은 아군 하나 (1/7) 보호막 -> 합 승리 시 (속도/2) [진동], 다음 턴 [신속] 2
    # 2026-12-11 Gemini 대조: 보호막을 받는 아군은 "흑수-오 소속 인격을 우선으로 지정" (출전하면 그 인격이 매 턴), 스킬로 보호막을 가진 인격도 "보호막을 보유한 아군"
    oh = R.ta.get("흑수 - 오", 0)
    p = ((1 / oh) if "흑수 - 오" in R.assoc else 0.0) if oh else R.share

    def clash(won, rounds):
        if won and rounds and R.q(g, 1) and (R.me.get("보호막") or R.rnd.random() < p):
            R.raw("Vibration", R.me.state.get("속도", 0) // 2, 0)
            R.me.add("신속", 2, nxt=True)
    return {"clash": clash}


# ══ 파열 ══
@reg(9018)
def g9018(R, lv, g):   # 장미 면류관: 턴 시작 무작위 적 [파열] 4. 탐식 완전 공명이면 [파열] 2/3/4
    p = R.resp("탐식")

    def start(turn):
        R.raw("Burst", 4, 0)
        if R.rnd.random() < p:
            R.raw("Burst", (2, 3, 4)[lv], 0)
    return {"start": start}


@reg(9047)
def g9047(R, lv, g):   # 가시 올가미: 턴 종료 모든 적에게 (적 속도 +0/1/2) [파열]. 색욕 완전 공명이면 [파열] 3/4/5, 횟수 3/3/4
    p = R.resp("색욕")

    def end(turn):
        R.raw("Burst", max(0, R.tg.state.get("속도", 0)) + lv, 0)

    def start(turn):
        if R.rnd.random() < p:
            R.raw("Burst", (3, 4, 5)[lv], (3, 3, 4)[lv])
    return {"end": end, "start": start}


@reg(9064, 9054)
def g9064(R, lv, g):   # 부서진 리볼버 (파열 2)·녹아내린 시계태엽 (침잠 3): 그 상태인 적의 방어 레벨 이번 턴 감소
    kw, v = ("Burst", 2) if g == 9064 else ("Sinking", 3)

    def start(turn):
        if R.tg.get(kw):
            R.raw("방어 레벨 감소", v)
    return {"start": start}


@reg(9093)
def g9093(R, lv, g):   # 형광색 램프: 턴 종료 (파열 적 수 + 1/3/3) 번 무작위 아군에게 [피해량 증가] 1 또는 [신속] 1 (++ 둘 다)
    def end(turn):
        n = (1 if R.tg.get("Burst") else 0) + (1, 3, 3)[lv]
        for _ in range(n):
            if R.rnd.random() < R.share:
                if lv == 2 or R.rnd.random() < 0.5:
                    R.me.add("피해량 증가", 1, nxt=True)
                if lv == 2 or R.rnd.random() < 0.5:
                    R.me.add("신속", 1, nxt=True)
    return {"end": end}


@reg(9094)
def g9094(R, lv, g):   # 황홀경 (파열 5인): 적중 [파열] 5 (파열 스킬 +3, 횟수 +1 스킬당 1회). 파열 횟수가 다하면 위력 10 소모로 대신. 대상 횟수 3 미만이면 횟수 부여 +1 (전투 3회)
    if not R.n5("파열부여", "파열"):
        return {}

    def hit(s, i, head, crit, d):
        R.raw("Burst", 5, 0)
        if R.tag(s, "파열") and not R.k.get(g):
            R.k[g] = 1
            R.raw("Burst", 3, 1)

    def tick(k, n):   # 가시오랏줄과 같이 들면 감소 한 번을 한 기프트만 막는다 (2026-12-11: 둘 다 위력을 뺐다)
        return R.keep_count(k, n, "Burst", 10)

    def add(k, pot, cnt, s, reps):
        if k == "Burst" and cnt > 0 and R.tg.get("Burst", True) < 3 and R.v.get(g, 0) < 3:
            R.v[g] = R.v.get(g, 0) + 1
            cnt += 1
        return pot, cnt
    return {"hit": hit, "tick": tick, "add": add}


@reg(9169)
def g9169(R, lv, g):   # 가시오랏줄 (파열 5인): 파열 횟수가 다하면 위력 20 소모로 대신. 대상 횟수 1이면 횟수 부여 +1 (전투 2회)
    if not R.n5("파열부여", "파열"):
        return {}

    def tick(k, n):
        return R.keep_count(k, n, "Burst", 20)

    def add(k, pot, cnt, s, reps):
        if k == "Burst" and cnt > 0 and R.tg.get("Burst", True) == 1 and R.v.get(g, 0) < 2:
            R.v[g] = R.v.get(g, 0) + 1
            cnt += 1
        return pot, cnt
    return {"tick": tick, "add": add}


@reg(9117)
def g9117(R, lv, g):   # 유연 화약 (편성 1·2 / 1~3): 파열 공격 스킬 쓴 턴 다음 턴 [신속] 1 (++ 1~2), 속도 6/5/4 이상이면 파열 스킬 +12.5/15/20%
    if R.slot not in ((1, 2), (1, 2, 3), (1, 2, 3))[lv]:
        return {}

    def mods(s, o, turn):
        if R.tag(s, "파열"):
            R.me.add("신속", R.rnd.choice((1, 2)) if lv == 2 else 1, nxt=True)
            if R.me.state.get("속도", 0) >= (6, 5, 4)[lv]:
                o["dmg"] += (0.125, 0.15, 0.2)[lv]
    return {"mods": mods}


@reg(9119, 9248, 9424)
def g9119(R, lv, g):   # 해진 우산·생강꽃 편지·부치지 못한 편지: 파열 공격 스킬 합 승리 시 [파열] (인격 턴 1회). 편지: 느린 적과 합이면 최종 +1, +25%
    slots = {9119: ((1, 2), (1, 2, 3), (1, 2, 3))[lv], 9248: (1, 2, 3), 9424: (1, 2)}[g]
    if R.slot not in slots:
        return {}

    def clash(won, rounds):
        s = R.cur
        if won and rounds and s is not None and R.tag(s, "파열") and R.q(g, 1):
            if g == 9119:
                has = R.tg.get("Burst")
                R.raw("Burst", ((0, 2, 4) if has else (3, 4, 6))[lv], (2, 2, 2) [lv] if has else (2, 2, 3)[lv])
            else:
                R.raw("Burst", 5, 3)

    def mods(s, o, turn):   # "자신보다 속도가 낮은 적과 합을 진행할 때": 흐트러진 보스는 합 없이 일방 공격이라 뺌 (2026-12-11 Gemini 대조), 피해량은 합을 한 공격에만 (post)
        if g != 9119 and s.get("can_clash", True) and not R.tg.state.get("흐트러짐") and R.spd_diff() > 0:
            o["final"] += 1

    def post(s, rounds, left):
        if g != 9119 and rounds and R.spd_diff() > 0:
            return 0.25, 0
        return None

    def use(s):   # 생강꽃 편지: 스킬 1·2·3 처음 쓸 때마다 매 턴 [신속] 1, [기본 위력 증가] 1 (최대 3)
        if g == 9248:
            u = R.v.setdefault("9248u", set())
            if slot(s) not in u:
                u.add(slot(s))

    def start(turn):   # "이번 전투동안 턴 시작 시 [신속] 1, [기본 위력 증가] 1": 턴 시작에 모인 수 (2026-12-11: 처음 쓴 그 스킬이 바로 받았다)
        if g == 9248:
            R.t["9248n"] = len(R.v.get("9248u", ()))
            R.me.state["속도"] = R.me.state.get("속도", 0) + R.t["9248n"]
    out = {"clash": clash, "mods": mods, "use": use, "start": start, "post": post}
    if g == 9248:
        def mods2(s, o, turn):
            mods(s, o, turn)
            o["base"] += R.t.get("9248n", 0)
        out["mods"] = mods2
    return out


@reg(9168, 9170)
def g9168(R, lv, g):   # 종말의 파편·기괴한 석상 (파열 5인): 대상 [파열] 15 미만이면 위력 부여 +1/+2. 석상: 파열을 못 거는 스킬 코인 +1 (빼기 기본 +4/n)
    if g == 9170 and not R.n5("파열부여", "파열"):
        return {}
    v = 1 if g == 9168 else 2

    def add(k, pot, cnt, s, reps):
        if k == "Burst" and pot > 0 and R.tg.get("Burst") < 15:
            pot += v * reps
        return pot, cnt

    def mods(s, o, turn):
        if g == 9170 and not R.tag(s, "파열"):
            pw(o, s, 1, 4)
    return {"add": add, "mods": mods}


@reg(9244)
def g9244(R, lv, g):   # 시험 추출 초롱: 파열 공격 스킬 +10%, 잃은 체력 20% 이상 합 위력 +1 ([도발치] 몫은 뺌)
    def mods(s, o, turn):
        if R.tag(s, "파열"):
            o["dmg"] += 0.1
            if R.me.state.get("잃은 체력%", 0) >= 20:
                o["clash"] += 1
    return {"mods": mods}


@reg(9271, 9272)
def g9271(R, lv, g):   # 흑수환 묘·암약: 흑수 - 묘 첫 1/3턴 속도 최소 10, [각력【묘】] 있으면 기본 스킬 합 +1 +10% (암약: 수치당). 암약: 빠르면 파열 부여 +(차이/3), 흑수 - 묘면 다음 턴 [신속] 2, 참격 +10% x (차이/3)
    # 2026-12-07 파열 점검: 원문에서 흑수 - 묘 소속을 짚는 줄은 속도 최솟값(첫 등장)과 턴 종료 [신속] 2 뿐. [각력【묘】]는 가진 인격만,
    # 암약의 "빠르면 [파열] 추가 부여"·"빠르거나 일방 공격이면 참격 피해량" 은 누구나 (전에는 기프트 전체를 흑수 - 묘 인격만 받음).
    myo = "흑수 - 묘" in R.assoc
    if g == 9271 and not myo:
        return {}   # 흑수환 - 묘: 속도 최솟값(흑수 - 묘)과 [각력【묘】](흑수 - 묘만 가짐) 뿐

    def start(turn):
        if not myo:
            return
        if turn < (1 if g == 9271 else 3):
            R.me.state["속도"] = max(10, R.me.state.get("속도", 0))
        if g == 9272:
            R.me.add("신속", 2, nxt=True)

    def mods(s, o, turn):
        kk = R.me.get("각력【묘】")
        if kk and basic(s):
            m = kk if g == 9272 else 1
            o["clash"] += m
            o["dmg"] += 0.1 * m
        if g == 9272 and at(s) == "참격":
            o["dmg"] += min(0.3, 0.1 * (max(0, R.spd_diff()) // 3))

    def add(k, pot, cnt, s, reps):
        if g == 9272 and k == "Burst" and s is not None:
            e = min(3, max(0, R.spd_diff()) // 3)
            pot, cnt = pot + (e if pot else 0), cnt + (e if cnt else 0)
        return pot, cnt
    return {"start": start, "mods": mods, "add": add}


@reg(9403)
def g9403(R, lv, g):   # 흑단 브로치: 첫 턴 [파열] 2/2, 3턴 동안 턴 종료 다음 턴 [속박] 2
    def start(turn):
        if turn == 0:
            R.raw("Burst", 2, 2)

    def end(turn):
        if turn < 3:
            R.raw("속박", 2, nxt=True)
    return {"start": start, "end": end}


@reg(9708)
def g9708(R, lv, g):   # 크랲게 뇌수 담금주: 파열 스킬로 파열 대상 공격 피해량 +(파열 횟수 x 1.25)% (최대 50)
    def mods(s, o, turn):
        if R.tag(s, "파열") and R.tg.get("Burst"):
            o["dmg"] += min(0.5, R.tg.get("Burst", True) * 0.0125)
    return {"mods": mods}


@reg(9775)
def g9775(R, lv, g):   # 강화제 Mk.4: 파열 기본 스킬, 대상 [파열] 15 이하에 마지막 코인 적중 횟수 3 (인격 턴 1회). 파열 횟수 기본 스킬 합 +1, +20%
    def mods(s, o, turn):
        if basic(s) and R.tag(s, "파열") and cnt_kw(s, "파열"):
            o["clash"] += 1
            o["dmg"] += 0.2

    def hit(s, i, head, crit, d):
        if basic(s) and R.tag(s, "파열") and i == len(s["coins"]) - 1 and R.tg.get("Burst") <= 15 and R.q(g, 1):
            R.raw("Burst", 0, 3)
    return {"mods": mods, "hit": hit}


@reg(9788)
def g9788(R, lv, g):   # 묘각: 대상보다 빠르면 스킬로 거는 [파열] 위력·횟수 +(속도 차/3) (최대 3)
    def add(k, pot, cnt, s, reps):
        if k == "Burst" and s is not None:
            e = min(3, max(0, R.spd_diff()) // 3)
            pot, cnt = pot + (e if pot else 0), cnt + (e if cnt else 0)
        return pot, cnt
    return {"add": add}


P_JS_TEAM = 0.30   # 팀원(흑수 - 묘)이 건 [주살【신속】]이 스킬 쓰는 때 대상에 있을 확률 (흑수 - 묘 필두 파우스트 10212 시뮬에서 잰 자기 대상 보유 비율, 가정)


def team_jusal(R):
    """대상에 팀원이 건 [주살【신속】]이 있을 확률: 자기 말고 흑수 - 묘 출전 인원이 있으면 P_JS_TEAM, 없으면 0.
    인격 시뮬은 대상이 따로라 팀원이 건 [주살【신속】]을 모른다 (2026-12-07 파열 점검). [주살【신속】]을 거는 인격 = 흑수 - 묘 셋.
    기댓값으로 더한다 (난수를 뽑으면 시뮬 난수 흐름이 바뀌어 다른 효과까지 흔들림)."""
    return P_JS_TEAM if R.ta.get("흑수 - 묘", 0) > (1 if "흑수 - 묘" in R.assoc else 0) else 0.0


@reg(9790, 9793)
def g9790(R, lv, g):   # 새겨넣어진 괴문자·이전칠자 (파열 5인): 파열 대상과 합 위력 +(파열/20) (최대 2), [주살【신속】] 대상 (괴문자: 파열/15 최대 3, 이전칠자: 코인 +(파열/10) 최대 2)
    if g == 9793 and not R.n5("파열부여", "파열"):
        return {}
    pt = team_jusal(R)

    def mods(s, o, turn):
        b = R.tg.get("Burst")
        if not b or not s.get("can_clash", True) or R.tg.state.get("흐트러짐"):   # "합을 할 때": 흐트러진 보스는 합 없음 (2026-12-11)
            return
        p = 1.0 if "주살【신속】" in R.tg.st else pt
        if p:
            if g == 9790:
                o["clash"] += p * min(3, b // 15)
            elif addc(s):
                o["coin"] += p * min(2, b // 10)
        if p < 1:
            o["clash"] += (1 - p) * min(2, b // 20)
    return {"mods": mods}


@reg(9803)
def g9803(R, lv, g):   # 거울 속의 꽃: 매 턴 [파열] 3, 횟수 1. 편성 6인 이상: 파열 피해가 나면 [호흡] 횟수 1 (스킬당 3), 10인 이상: 크리티컬이면 파열 횟수 1
    f = R.formed("파열호흡")   # [파열]·[호흡]을 부여·획득하는 인격 수 (둘 다인 인격은 한 번). 편성 12명 실제 수 (2026-12-11, 단독 맥락은 출전 비율)

    def start(turn):
        R.raw("Burst", 3, 1)

    def hit(s, i, head, crit, d):
        if f >= 6 and R.tg.get("Burst") and R.k.get(g, 0) < 3:
            R.k[g] = R.k.get(g, 0) + 1
            R.me.add("Breath", 0, 1)
        if f >= 10 and crit and R.k.get((g, 1), 0) < 3:
            R.k[(g, 1)] = R.k.get((g, 1), 0) + 1
            R.raw("Burst", 0, 1)
    return {"start": start, "hit": hit}


@reg(9823, 9825)
def g9823(R, lv, g):   # 덕목 - 용·절차탁마 (편성 6번): 파열 공격 스킬 합 승리 다음 턴 [공격 레벨 증가] 2/3
    # "가주 후보 소속이면" (기프트가 짚는 인격, gifts.json identities): 용은 자기 [공격 레벨 증가] 3 더,
    # 절차탁마는 자신을 포함한 모든 아군 다음 턴 [신속] 1, [공격 레벨 증가] 3 ([보호] 는 방어라 뺌).
    # 팀원 쪽은 R.info["aura"][g] = 편성 6번 가주 후보가 턴마다 이 효과를 일으키는 비율 (giftsim 이 그 인격 시뮬에서 잼)
    own = R.owns(g)
    # 절차탁마 [가주 후보 이스마엘 인격 전용 효과] "기본 스킬 코인 적중 시 [화상], [출혈], [진동], [침잠] 중 랜덤 1종의 횟수 2 증가 (턴당 스킬 2회)":
    # 편성 번호와 상관없이 (2026-12-11 Gemini 대조: 빠져 있었음). 대상에 그 상태가 있을 때만 횟수가 는다. '적격 - 시' 는 대기 해제 턴 스킬이라 시뮬 밖
    ish = g == 9825 and R.ident.get("id") == 10812

    def ihit(s, i, head, crit, d):
        if basic(s) and (R.k.get((g, "i")) or R.q((g, "i"), 2)):
            R.k[(g, "i")] = 1
            k = R.rnd.choice(("Combustion", "Laceration", "Vibration", "Sinking"))
            if R.tg.get(k):
                R.raw(k, 0, 2)
    if R.slot != 6:
        p = (R.info.get("aura") or {}).get(g)
        out = {"hit": ihit} if ish else {}
        if not p:
            return out

        def end(turn):   # 기대값으로 (시뮬 난수를 건드리지 않게)
            R.me.add("공격 레벨 증가", 3 * p, nxt=True)
            R.me.add("신속", p, nxt=True)
        out["end"] = end
        return out

    def clash(won, rounds):
        if won and rounds and R.cur is not None and R.tag(R.cur, "파열") and R.q(g, 1):
            R.me.add("공격 레벨 증가", (2 if g == 9823 else 3) + (3 if own else 0), nxt=True)
            if own and g == 9825:
                R.me.add("신속", 1, nxt=True)
                R.fired[g] += 1
    return {"clash": clash, "hit": ihit} if ish else {"clash": clash}


# ══ 침잠 ══
@reg(9041)
def g9041(R, lv, g):   # 적색 지령: 스킬로 침잠 부여마다 다음 턴 공격 레벨 +1 (최대 3/4/4) (우울·분노 보유: +2, 최대 4/5/6; ++ 기본 +2)
    big = R.ia.get("죄악:우울") or R.ia.get("죄악:분노")
    step = (2 if big else 1) if lv < 2 else (3 if big else 2)
    cap = ((4, 5, 6) if big else (3, 4, 4))[lv]

    def add(k, pot, cnt, s, reps):
        if k == "Sinking" and s is not None:
            R.next_cap("공격 레벨 증가", step, cap)
        return pot, cnt
    return {"add": add}


@reg(9049, 9176)
def g9049(R, lv, g):   # 가시밭길·덮칠 파도 (침잠 5인): 침잠 스킬 적중 피해 -> 턴 종료 [침잠] 3/3/4 (파도 4), 횟수 2/2/3 (3) (적당 턴 1회). 우울·색욕 완전 공명이면 [침잠] 2/2/3 (3), 횟수 3
    if g == 9176 and not R.n5("침잠부여", "침잠부여2"):
        return {}
    nres = 2 if (lv and g == 9049) else 3   # 가시밭길 +·++ 는 "우울 또는 색욕 공명", 기본·덮칠 파도는 완전 공명
    p = max(R.resp("우울", nres), R.resp("색욕", nres))
    # 가시밭길은 "[침잠] 위력 또는 특수 침잠을 부여하는 스킬" (횟수만 거는 스킬 빠짐), 덮칠 파도는 횟수 포함 (2026-12-07 침잠 기프트 점검)
    tag = "침잠위력" if g == 9049 else "침잠"
    # "동일한 적에게는 턴 당 1회": 대상 하나에 팀 누구의 적중이든 한 번. 침잠 스킬을 가진 팀원이 있으면 매 턴 그 팀원이 친다고 본다
    mates = max(R.T.get("침잠부여", 0), R.T.get("침잠부여2", 0)) - (1 if (R.ia.get("침잠부여") or R.ia.get("침잠부여2")) else 0) >= 1

    def hit(s, i, head, crit, d):
        if R.tag(s, tag) and d > 0:
            R.t[g] = 1

    def end(turn):
        if R.t.get(g) or mates:
            R.raw("Sinking", 4 if g == 9176 else (3, 3, 4)[lv], 3 if g == 9176 else (2, 2, 3)[lv])

    def start(turn):
        if R.rnd.random() < p:
            R.raw("Sinking", 3 if g == 9176 else (2, 2, 3)[lv], 3)
    out = {"hit": hit, "end": end, "start": start}
    if g == 9176:   # 덮칠 파도: 기본 공격 종료 대상 침잠 10 이상이면 정신력 +(침잠/10) (최대 5), [방어 레벨 감소] (침잠/10, 최대 5). 침잠 스킬 코인 +1 (빼기 기본 +4/n). 정신력 -45 적 수만큼 레벨 (침잠 30 이상을 그 신호로)
        def aend(s):
            if basic(s) and R.tg.get("Sinking") >= 10 and R.q(g, 1):
                v = min(5, R.tg.get("Sinking") // 10)
                R.me.sp = min(45, R.me.sp + v)
                R.raw("방어 레벨 감소", v)
            return 0.0

        def mods(s, o, turn):
            if R.tag(s, "침잠"):
                pw(o, s, 1, 4)
            if R.tsp() <= -45:
                o["lvl"] += 1
        out.update(aend=aend, mods=mods)
        # 재료 머나먼 별의 효과 (정신력 5 / 횟수 3) 와 [역류] (2026-12-07 침잠 기프트 점검: 둘 다 빠져 있었음)
        out = _merge(out, _farstar(R, g, 5, 3), _wave(R, g))
    return out


def _merge(*hs):
    """같은 기프트의 훅 묶음 여럿을 하나로: hit 은 (직접, 키워드) 를 더하고, 나머지는 돌려준 값(키워드 피해)을 더한다."""
    out = {}
    for h in hs:
        for k, f in h.items():
            out.setdefault(k, []).append(f)

    def comb(k, fs):
        if len(fs) == 1:
            return fs[0]
        if k == "hit":
            return lambda *a: _pair_sum(*(f(*a) for f in fs))
        return lambda *a: sum((f(*a) or 0.0) for f in fs)
    return {k: comb(k, fs) for k, fs in out.items()}


def _farstar(R, g, sp, cnt):
    """머나먼 별 (덮칠 파도에도 같은 문장, 수치만 다름).
    턴 시작 정신력이 45 가 아니면: [침잠]을 부여하거나 얻는 기본 공격 스킬 적중이 대상 [침잠]을 발동시킬 때마다 턴 종료 시 정신력 sp (인격 턴 2회).
    45 면 효과가 바뀌어: 기본 공격 스킬(침잠 스킬이 아니어도) 적중이 [침잠]을 발동시킬 때마다 대상 [침잠] 횟수 cnt (인격 턴 2회).
    (전에는 정신력을 적중 때 바로 올리고, 45 쪽도 침잠 스킬만 셌다)"""
    def start(turn):
        R.t[(g, "full")] = R.me.sp >= 45

    def hit(s, i, head, crit, d):
        if not (basic(s) and R.tg.get("Sinking")):
            return None
        if R.t.get((g, "full")):
            if R.q((g, "cnt"), 2):
                R.raw("Sinking", 0, cnt)
        elif R.tag(s, "침잠") and R.q((g, "sp"), 2):
            R.t[(g, "spv")] = R.t.get((g, "spv"), 0) + sp
        return None

    def end(turn):
        v = R.t.pop((g, "spv"), 0)
        if v:
            R.me.sp = min(45, R.me.sp + v)
        return 0.0
    return {"start": start, "hit": hit, "end": end}


def _wave(R, g):
    """[역류] (덮칠 파도: 턴 시작 무작위 적 하나에게 1, 보스 하나라 그 적에게). 정의: 최댓값 3, 피격 시 수치만큼 [침잠] 위력을 얻음,
    턴 종료 시 정신력 -30 이하면 (침잠 위력 x 수치) 우울 피해 (다른 대상 둘에게 옮기는 몫은 보스 하나라 없음).
    피격은 자기 적중과 팀원 적중 (팀원 6명이 턴마다 giftfx.MATE_HITS 번, 턴 종료에 한꺼번에) 모두. 턴 종료 피해는 대상에 한 번이라 출전 몫."""
    import giftfx as GF

    def start(turn):
        R.v["wave"] = min(3, R.v.get("wave", 0) + 1)

    def hit(s, i, head, crit, d):
        w = R.v.get("wave", 0)
        if w:
            R.raw("Sinking", w, 0)
        return None

    def end(turn):
        w = R.v.get("wave", 0)
        if not w:
            return 0.0
        R.raw("Sinking", int(round(w * GF.MATE_HITS * (round(1 / R.share) - 1))), 0)
        return R.tg.get("Sinking") * w * R.share if R.tsp() <= -30 else 0.0
    return {"start": start, "hit": hit, "end": end}


@reg(9061)
def g9061(R, lv, g):   # 유골 부스러기: 침잠 적에게 피해량 +12.5% (우울 보유 +20%)
    v = 0.2 if R.ia.get("죄악:우울") else 0.125

    def mods(s, o, turn):
        if R.tg.get("Sinking"):
            o["dmg"] += v
    return {"mods": mods}


@reg(9074)
def g9074(R, lv, g):   # 머리 없는 초상화: 전투 시작 정신력 0 미만 적에게 [침잠] 2/3/4 (++ 횟수 1). 질투 스킬마다 다음 턴 [침잠] 1/2/3
    def start(turn):
        if R.tsp() < 0:
            R.raw("Sinking", (2, 3, 4)[lv], 1 if lv == 2 else 0)

    def use(s):
        if sin(s) == "질투":
            R.raw("Sinking", (1, 2, 3)[lv], 0, nxt=True)
    return {"start": start, "use": use}


@reg(9095)
def g9095(R, lv, g):   # 고장난 나침반: 첫 턴 [침잠] 횟수 (5/10/10 + 적 수 x 3/3/4)
    def start(turn):
        if turn == 0:
            R.raw("Sinking", 0, (5, 10, 10)[lv] + (3, 3, 4)[lv])
    return {"start": start}


@reg(9096, 9174)
def g9096(R, lv, g):   # 검은 악보·뒤엉킨 뼛조각 (침잠 5인): 턴 시작 직전 턴 소모한 침잠 횟수 1/2 (1/3) 회복, 기본 적중 (침잠/10) 우울 피해. 악보: 적중 [침잠] 5, 대상 정신력에 따라 피해량
    if not R.n5("침잠부여", "침잠부여2"):
        return {}

    def tick(k, n):
        # 팀 전체 적중이 소모한 몫 = 자기 적중 소모 x 7 (end). 팀원 몫 감소(_mates_cut)는 그 x 7 에 이미 들어 있어 빼고 센다
        # (전에는 팀원 몫 감소까지 세고 x 7 해서 두 번 셌다, 2026-12-07 침잠 기프트 점검)
        if k == "Sinking" and R.tg.get("Sinking") and not R.in_mcut:
            R.t[("sk_used", g)] = R.t.get(("sk_used", g), 0) + n
        return False

    def start(turn):
        u = R.v.pop(("sk_used", g), 0)
        if u and R.tg.get("Sinking"):
            R.raw("Sinking", 0, u // (2 if g == 9096 else 3))

    def end(turn):
        R.v[("sk_used", g)] = R.t.get(("sk_used", g), 0) * round(1 / R.share)   # 팀 전체 적중이 소모한 몫 (내 소모 x 출전 인원)
        return 0.0

    def hit(s, i, head, crit, d):
        kw = 0.0
        # 뼛조각은 "해당 효과는 턴 당 10회": 팀 전체 10회 중 이 인격 몫 (R.qs)
        if basic(s) and R.tg.get("Sinking") and (g == 9096 or (R.tsp() < 0 and R.qs((g, "bone"), 10 * R.share))):
            kw = max(1, R.tg.get("Sinking") // 10)
        if g == 9096:
            R.raw("Sinking", 5, 0)
        return 0.0, kw

    def mods(s, o, turn):
        if g == 9096:
            t = R.tsp()
            o["dmg"] += 0.5 if t <= -45 else max(0, -t) / 100
    return {"tick": tick, "start": start, "end": end, "hit": hit, "mods": mods}


@reg(9122)
def g9122(R, lv, g):   # 고목 함정: 침잠 공격 스킬 +5/7.5/10%, 코인 2 이하면 합 +1, +10/12.5/15%
    def mods(s, o, turn):
        if R.tag(s, "침잠"):
            if nc(s) <= 2:
                o["clash"] += 1
                o["dmg"] += (0.1, 0.125, 0.15)[lv]
            else:
                o["dmg"] += (0.05, 0.075, 0.1)[lv]
    return {"mods": mods}


@reg(9123)
def g9123(R, lv, g):   # 넝마: 침잠 인격 합 승리 정신력 +5/6/7 (턴 1회), 최대면 +7.5/10/12.5%. 빼기 코인 스킬은 정신력 -15 로 내리고 그만큼 (+0/5/10)% (이미 낮으면 15/20/25%)
    if not (R.ia.get("침잠부여") or R.ia.get("침잠부여2")):
        return {}

    def mods(s, o, turn):
        if not addc(s) and basic(s):
            if R.me.sp >= -15:
                o["dmg"] += (R.me.sp + 15 + (0, 5, 10)[lv]) / 100
                R.me.sp = -15
            else:
                o["dmg"] += (0.15, 0.2, 0.25)[lv]
        elif R.me.sp >= 45:
            o["dmg"] += (0.075, 0.1, 0.125)[lv]

    def clash(won, rounds):
        if won and rounds and R.q(g, 1):
            R.me.sp = min(45, R.me.sp + (5, 6, 7)[lv])
    return {"mods": mods, "clash": clash}


@reg(9124)
def g9124(R, lv, g):   # 장엄 (편성 1·2 / 1~3): 침잠 위력+횟수 10/8/5 이상 대상에 침잠 공격 피해 -> 공격 종료 [침잠] 2/3/3, 횟수 2/2/3 (인격 턴 2회)
    if R.slot not in ((1, 2), (1, 2, 3), (1, 2, 3))[lv]:
        return {}

    def hit(s, i, head, crit, d):   # "피해를 입힐 경우": 이 스킬이 대상에게 피해를 줬는가
        if d > 0 and R.tg.get("Sinking") + R.tg.get("Sinking", True) >= (10, 8, 5)[lv]:
            R.k[g] = 1

    def aend(s):
        # 집중 전투는 효과가 바뀜: [침잠] 4/5/5, 횟수 2/2/3, 인격 턴 1회 (2026-12-07 침잠 기프트 점검: 빠져 있었음)
        if R.tag(s, "침잠") and R.k.get(g) and R.q(g, 1 if R.v["focus"] else 2):
            R.raw("Sinking", ((4, 5, 5) if R.v["focus"] else (2, 3, 3))[lv], (2, 2, 3)[lv])
        return 0.0
    return {"hit": hit, "aend": aend}


@reg(9125)
def g9125(R, lv, g):   # 머나먼 별: 침잠 기본 스킬 적중이 침잠을 발동하면 턴 종료 정신력 3 (턴 2회). 턴 시작 정신력 45 면 대신 기본 공격 스킬 적중이 침잠을 발동할 때 [침잠] 횟수 2 (턴 2회)
    return _farstar(R, g, 3, 2)


@reg(9172, 9175)
def g9172(R, lv, g):   # 칸타빌레·서지 글로브 (침잠 5인): 기본 공격 스킬, 대상 침잠 5 이상이면 정신력 +(침잠/10) (최대 3/5). 서지: 정신력 -45 적 수만큼 다음 턴 [공격 레벨 증가] (최대 3)
    if g == 9175 and not R.n5("침잠부여", "침잠부여2"):
        return {}

    def use(s):
        if basic(s) and R.tg.get("Sinking") >= 5:
            R.me.sp = min(45, R.me.sp + min(3 if g == 9172 else 5, R.tg.get("Sinking") // 10))

    def end(turn):
        if g == 9175 and R.tsp() <= -45:
            R.me.add("공격 레벨 증가", 1, nxt=True)
    return {"use": use, "end": end}


@reg(9217)
def g9217(R, lv, g):   # 누군가의 단말기 (검지): 턴 종료 [카르마]% 피해를 입은 검지 인격 다음 턴 (카르마/5) [위력 증가] (최대 2)
    if "검지" not in R.assoc:
        return {}

    def mods(s, o, turn):
        o["final"] += min(2, R.me.get("카르마") // 5)
    return {"mods": mods}


@reg(9238, 9239)
def g9238(R, lv, g):   # 분홍 꽃잎·꽃잎다발: 침잠 스킬 적중 [분홍 꽃잎] 1/2 (+침잠 5당 1, 최대 4): 우울 피해 +1%/수치 (최대 15%), 10당 피격 침잠 횟수 1 (턴 2), 턴 종료 1 감소
    def hit(s, i, head, crit, d):
        if R.tag(s, "침잠"):
            R.v["petal"] = min(30, R.v.get("petal", 0) + (1 if g == 9238 else 2) + min(4, R.tg.get("Sinking") // 5))
        if R.v.get("petal", 0) >= 10 and R.q(g, 2):   # [분홍 꽃잎] 정의: 수치 10당 피격 시 [침잠] 횟수 1 (턴당 2회, 어느 스킬로 맞든)
            R.raw("Sinking", 0, R.v["petal"] // 10)
        if R.tag(s, "침잠"):
            if g == 9239 and R.v["petal"] >= 10 and R.q((g, 1), 3):
                R.raw("Vibration", 2, 0)
        if g == 9239 and at(s) == "관통" and R.q((g, 2), 2):
            R.me.add("신속", 1, nxt=True)
            R.me.add("관통 피해량 증가", 1, nxt=True)

    def coin(s, i):
        return min(0.15, R.v.get("petal", 0) / 100) if sin(s) == "우울" else 0.0

    def tburst():   # [분홍 꽃잎] 정의: 진동 폭발 시 ([침잠] 위력 + 꽃잎 수치)/5 우울 피해
        v = R.v.get("petal", 0)
        return (R.tg.get("Sinking") + v) / 5 if v else 0.0

    def end(turn):
        R.v["petal"] = max(0, R.v.get("petal", 0) - 1)
        if g == 9239:
            t = R.tg.get("Sinking") + R.tg.get("Vibration")
            if t >= 5:
                R.raw("속박", 2, nxt=True)
                R.raw("방어 레벨 감소", 4 if t >= 10 else 3, nxt=True)
                if t >= 10:
                    R.raw("마비", 1, nxt=True)
            if R.v.get("petal"):
                R.me.add("공격 위력 증가", 1, nxt=True)
    return {"hit": hit, "coin": coin, "end": end, "tburst": tburst}


@reg(9261)
def g9261(R, lv, g):   # 작품: 야성: 정신력 15 이하 또는 침잠 35 이상 적에게 타격 +20%, 출혈·우울 타격 적중 다음 턴 [공격 위력 증가] 1 (턴 1회)
    def mods(s, o, turn):
        if at(s) == "타격":
            if R.tsp() <= 15 or R.tg.get("Sinking") >= 35:
                o["dmg"] += 0.2
            if (R.tag(s, "출혈") or sin(s) == "우울") and R.q(g, 1):
                R.me.add("공격 위력 증가", 1, nxt=True)
    return {"mods": mods}


@reg(9301, 9436)
def g9301(R, lv, g):   # 폭풍이 치는 언덕·굴절 유리관: 정신력 -45 대상 적중 시 [침잠] 위력 우울 피해. 집중 전투: 침잠 위력+횟수 10 이상이면 (침잠/2) (턴 첫 침잠 스킬은 침잠 전부) (스킬당 1회)
    def hit(s, i, head, crit, d):
        kw = 0.0
        if R.tsp() <= -45:
            kw += R.tg.get("Sinking")
        if R.v["focus"] and R.tg.get("Sinking") + R.tg.get("Sinking", True) >= 10 and not R.k.get(g):
            R.k[g] = 1
            if R.tag(s, "침잠") and not R.t.get(g) and not R.tg.state.get("이번 턴 피격"):
                R.t[g] = 1
                kw += R.tg.get("Sinking")
            else:
                kw += R.tg.get("Sinking") / 2
        return 0.0, kw
    out = {"hit": hit}
    if g != 9301:
        return out
    # ── 폭풍이 치는 언덕 [와일드헌트 히스클리프 전용 효과] (2026-12-07 침잠 기프트 점검: 전부 빠져 있었음) ──
    # [우레] (정의: 최댓값 3, 수치 1당 코인 위력 +1, 적에게 가하는 기본 스킬 피해량 +15%): 히스클리프가 턴 시작에 [듀라한]을 새로 얻을 때마다
    # 워더링하이츠·에드가 가문 소속 인격(히스클리프 자신 포함)에게 1 (전투 중 인격당 3회). 히스클리프 시뮬은 실제로 얻은 횟수,
    # 팀원 시뮬은 히스클리프가 출전하면 (와일드헌트 소속 1명 이상) 첫 턴 1, 그 뒤 턴마다 0.25 (가정: 히스클리프 단독 시뮬에서
    # [듀라한]이 사라졌다가 다시 얻는 빈도. 정신력 -25 이하이거나 '비탄하고, 애탄하며, 파탄하라'를 쓴 턴 종료에 사라진다)
    hc = R.owns(g)
    storm = bool(R.assoc & {"워더링하이츠", "에드가 가문"}) and (hc or R.ta.get("와일드헌트", 0) >= 1)
    if not (hc or storm):
        return out
    WAIL = "비탄하고, 애탄하며, 파탄하라"

    def thunder():
        return min(3, R.v.get("storm", 0)) if hc else min(3.0, 1 + 0.25 * R.turn)

    def start(turn):
        if hc and not R.me.get("듀라한"):   # 턴 시작 [듀라한]이 없으면 1 ([관] 5 이상 2, 10 이상 3)
            c = R.me.get("관")
            R.me.add("듀라한", 3 if c >= 10 else 2 if c >= 5 else 1)
            R.v["storm"] = R.v.get("storm", 0) + 1

    def madd(k, pot, cnt):
        if hc and k == "관":   # [관]을 획득할 때 2배
            return pot * 2, cnt * 2
        return None

    def mods(s, o, turn):
        u = thunder() if storm else 0
        if u:
            if addc(s):
                o["coin"] += u
            if basic(s):
                o["dmg"] += 0.15 * u
        if hc and s.get("name_kr") == WAIL and not R.k.get((g, "sp")):
            # 사용시 정신력 감소 15 -> 30, 이 스킬과 기프트로는 -40 미만으로 내려가지 않음
            R.k[(g, "sp")] = 1
            R.t[(g, "wail")] = 1
            R.me.sp = max(min(R.me.sp, -40), R.me.sp - 15)

    def end(turn):
        # [듀라한]이 사라지는 때 (시뮬이 읽지 못함): '비탄하고, 애탄하며, 파탄하라'의 "[턴 종료 시] [듀라한] 제거",
        # 정의문 "턴 종료 시 … 자신의 정신력이 -25 이하면 제거". 사라지면 다음 턴 시작에 이 기프트로 다시 얻고 [우레]를 준다
        if R.t.get((g, "wail")) or R.me.sp <= -25:
            R.me.st.pop("듀라한", None)
        return 0.0

    def hit2(s, i, head, crit, d):
        if hc and s.get("name_kr") == WAIL and i == nc(s) - 1 and R.tg.get("Sinking") >= 20:   # 마지막 코인 적중, 적 [침잠] 20 이상: 그 코인 피해 100% 우울 피해
            return 0.0, d
        return None
    out["mods"] = mods
    if hc:
        out.update(start=start, madd=madd, end=end, hit=lambda *a: _pair_sum(hit(*a), hit2(*a)))
    return out


def _pair_sum(*rs):
    """hit 훅 결과 (직접 피해, 키워드 피해) 여럿을 더한다 (None 은 없음)."""
    rs = [r for r in rs if r]
    return (sum(r[0] for r in rs), sum(r[1] for r in rs)) if rs else None


@reg(9409)
def g9409(R, lv, g):   # 얼어붙은 아우성: 가장 느린 아군이 합 승리 또는 피격 시 [침잠] 3
    def clash(won, rounds):
        if rounds and R.slowest():
            R.raw("Sinking", 3, 0)

    def end(turn):   # 내가 가장 느린 인격이 아닌 턴: 그 팀원이 합 승리·피격으로 거는 [침잠] (턴당 1.5회, 가정. 2026-12-11 Gemini 대조: 팀원 몫이 빠져 있었음)
        if not R.slowest():
            R.raw("Sinking", 3 + (3 if R.rnd.random() < 0.5 else 0), 0)
    return {"clash": clash, "end": end}


@reg(9410)
def g9410(R, lv, g):   # 서릿발 발자국: 첫 턴 적 [침잠] 4, 횟수 8. 침잠 적 합 위력 -2, 아군에게 합 지면 [침잠] 2, 피해를 주면 [침잠] 3 (보스는 매 턴 누군가를 친다)
    def start(turn):
        if turn == 0:
            R.raw("Sinking", 4, 8)
            R.me.add("Sinking", 0, 3)   # 아군 전체가 [침잠] 횟수 3 (자신 [침잠]은 시뮬이 셈)

    def mods(s, o, turn):
        if R.tg.get("Sinking"):
            o["clash"] += 2

    def clash(won, rounds):
        if won and rounds and R.tg.get("Sinking"):
            R.raw("Sinking", 2, 0)

    def end(turn):   # "아군 인격에게 피해를 입힐 경우 [침잠] 위력 3": 보스 적중마다 (BOSS_HITS, 선택 받지 못한 자와 같은 가정. 2026-12-11: 턴당 1회였다)
        if R.tg.get("Sinking"):
            R.raw("Sinking", 3 * BOSS_HITS, 0)
    return {"start": start, "mods": mods, "clash": clash, "end": end}


@reg(9746)
def g9746(R, lv, g):   # 정신 오염 가속 가스: 침잠 공격 스킬로 합 뒤 적중 시 합 횟수만큼 [침잠] (최대 3, 팀 턴 3회 -> 몫)
    # 2026-12-11 Gemini 대조: "적중시" 는 코인마다, "턴 당 3회" 는 팀 전체. 전에는 스킬당 1회를 확률 3/(침잠 인원)로 걸고 팀원 몫이 없었다.
    # 내 코인 적중이 먼저 쓰고, 남은 횟수는 침잠을 거는 팀원이 합 뒤 적중으로 쓴다고 (팀원 합 횟수 2, 가정) 턴 종료에 대상에게
    mates = max(0, R.T.get("침잠부여", 0) - (1 if R.ia.get("침잠부여") else 0))

    def hit(s, i, head, crit, d):
        r = R.k.get("rounds", 0)
        if R.tag(s, "침잠") and r and R.q(g, 3):
            R.raw("Sinking", min(3, r), 0)

    def end(turn):
        left = 3 - R.qc.get(g, 0)
        if mates and left > 0:
            R.raw("Sinking", 2 * left, 0)
    return {"hit": hit, "end": end}


@reg(9747)
def g9747(R, lv, g):   # 흘러내린 엔케팔린: 적 침잠 횟수 감소 시 (침잠 위력 + 공명 x 2 (최대 12))% 확률로 횟수 1 증가 (우울·질투 공명이면 +1 더), 턴 3회
    def tick(k, n):
        # 턴 당 3회는 발동(성공) 횟수, 최대 공명이 우울·질투 공명이면 횟수 +1 (2026-12-07 침잠 기프트 점검: 시도마다 횟수를 썼고 +1 이 없었음)
        if k == "Sinking" and R.tg.get("Sinking") and R.qc.get(g, 0) < 3:
            if R.rnd.random() < min(1.0, (R.tg.get("Sinking") + min(12, 2 * R.me.state.get("공명", 1))) / 100):
                R.q(g, 3)
                R.raw("Sinking", 0, 1 + (1 if R.rnd.random() < max(R.resp("우울", 2), R.resp("질투", 2)) else 0))   # 최대 공명이 우울·질투 공명
        return False
    return {"tick": tick}


@reg(9750)
def g9750(R, lv, g):   # 안식: 대상 침잠이면 이 스킬의 앞면 수 x 2% (최대 16%)
    def mods(s, o, turn):
        if R.tg.get("Sinking"):
            o["dmg"] += min(0.16, 0.02 * nc(s) * max(0.0, min(1.0, heads_e(R))))
    return {"mods": mods}


BOSS_HITS = 4   # 보스가 한 턴에 아군을 적중시키는 횟수 (가정, 선택 받지 못한 자·서릿발 발자국)


@reg(9806)
def g9806(R, lv, g):   # 선택 받지 못한 자: 아군이 피격당할 때마다 공격자에게 [침잠] 3 (보스 적중 턴당 4회, 가정)
    def end(turn):
        R.raw("Sinking", 3 * BOSS_HITS, 0)
    return {"end": end}


@reg(9807)
def g9807(R, lv, g):   # 눈물로 벼려낸 검: 대상 정신력 -20 이하면 적중 시 [침잠] 우울 피해 (스킬당 1회), 관통이면 (침잠 횟수/2) 더
    def hit(s, i, head, crit, d):
        if R.tsp() <= -20 and not R.k.get(g):
            R.k[g] = 1
            return 0.0, R.tg.get("Sinking") + (R.tg.get("Sinking", True) / 2 if at(s) == "관통" else 0)
        return None
    return {"hit": hit}


@reg(9817)
def g9817(R, lv, g):   # 파란 별조각: 사기저하·패닉 적 (정신력 없는 적은 침잠 25/15/10 이상) 최종 위력 -1/2/3, 침잠 스킬 피해 다음 턴 [방어 레벨 감소] 2/3/3 (턴 2/2/3회)
    # 2026-12-11 Gemini 대조: [방어 레벨 감소] "턴당 최대 2/2/3회" 는 대상 기준이라 침잠을 거는 팀원 여럿이 채운다 (전에는 내 스킬 하나 몫만)
    def on(s=None):
        return R.tsp() <= -25 or R.tg.get("Sinking") >= (25, 15, 10)[lv]

    def mods(s, o, turn):
        if on():
            o["clash"] += (1, 2, 3)[lv]

    def end(turn):
        k = R.T.get("침잠부여", 0)
        if k and on():
            R.raw("방어 레벨 감소", (2, 3, 3)[lv] * min((2, 2, 3)[lv], k), nxt=True)
    return {"mods": mods, "end": end}


# ══ 호흡 ══
@reg(9046)
def g9046(R, lv, g):   # 물부리: 턴 시작 [호흡] 상태면 [위력 증가] 1 (횟수 5 이상 2)
    def start(turn):
        if R.me.get("Breath"):
            R.me.add("공격 위력 증가", 2 if R.me.get("Breath", True) >= 5 else 1)
    return {"start": start}


@reg(9051, 9073, 9180)
def g9051(R, lv, g):   # 돌무덤 (스킬로 얻는 호흡 위력 x1.5/x2)·엔도르핀 키트 (얻을 때마다 +1/2/3 위력·횟수, 질투 +2/3/4)·캐스크 스피리츠 (호흡 5인: +2/+2, 합 20 미만 +3/+3)
    if g == 9180 and not R.n5("호흡획득"):
        return {}

    def madd(k, pot, cnt):
        if k != "Breath" or pot <= 0:
            return pot, cnt
        if g == 9051:
            pot = int(pot * (2 if lv == 2 else 1.5))
        elif g == 9073:
            v = ((2, 3, 4) if R.cur is not None and sin(R.cur) == "질투" else (1, 2, 3))[lv]
            pot, cnt = pot + v, cnt + v
        else:
            v = 3 if R.me.get("Breath") + R.me.get("Breath", True) < 20 else 2
            pot, cnt = pot + v, cnt + v
        return pot, cnt
    out = {"madd": madd}
    if g == 9180:   # 캐스크: 엔젤스 컷 + 데블스 셰어 (신속 2, 공격 레벨 1, 피해량 1)
        def end(turn):
            angel_cut(R)
            devil_share(R, (2, 1, 1))
            # "전투 종료 시, 자신의 [호흡] 위력이 40을 초과하면, [호흡] 위력을 15 소모하여 자신의 모든 스킬 슬롯에서 등급이 가장 낮은
            # 스킬 1개를 [버림] (캐릭터 당, 턴 당 1회)": 매 턴 전투가 끝날 때 (턴 당 1회). 시뮬은 손에 남은 한 장을 버리고 새로 뽑는다 (take_drop)
            v = R.me.st.get("Breath")
            if v and v[0] > 40:
                v[0] -= 15
                R.drop_low = True
        out["end"] = end
    return out


def angel_cut(R):
    v = R.me.st.get("Breath")
    if v and v[0] > 20:
        v[0] -= 1
        v[1] += 1


def devil_share(R, buf):
    """턴 종료 호흡 위력·횟수가 가장 높은 아군 둘에게 다음 턴 버프 (호흡 인격 중 내가 그일 확률 2/호흡 인격 수)."""
    if not R.ia.get("호흡획득"):
        return
    if R.rnd.random() < min(1.0, 2 / max(1, R.T.get("호흡획득", 1))):
        hs, lvl, dmg = buf
        R.me.add("신속", hs, nxt=True)
        if lvl:
            R.me.add("공격 레벨 증가", lvl, nxt=True)
        if dmg:
            R.me.add("피해량 증가", dmg, nxt=True)


@reg(9056)
def g9056(R, lv, g):   # 네잎클로버: 호흡 상태 아군 치명타 -> 다음 턴 [호흡] 5, 횟수 2 (탐식 7/3), 턴 1회
    # "(턴 당 1회 발동)" 은 명경지수의 "인격 별로 턴 당 1회" 와 달리 팀 전체 1회: 그 턴 처음 치명타를 낸 호흡 아군 하나 -> 호흡 인격 수로 나눈 몫
    p = 1 / max(1, R.T.get("호흡획득", 1))

    def hit(s, i, head, crit, d):
        if crit and R.q(g, 1) and R.rnd.random() < p:
            gl = sin(s) == "탐식"
            R.me.add("Breath", 7 if gl else 5, 3 if gl else 2, nxt=True)
    return {"hit": hit}


@reg(9063, 9179)
def g9063(R, lv, g):   # 추억의 펜던트·추억 (호흡 5인): 전투 시작 무작위 아군 1 (++ 2) [호흡] 3/4/4 (우울 보유 +횟수 2/3/3), 호흡 횟수 얻는 인격 먼저
    if g == 9179 and not R.n5("호흡획득"):
        return {}
    lv_ = 0 if g == 9179 else lv
    k = 2 if lv_ == 2 else 1
    p = min(1.0, k / max(1, R.T.get("호흡획득", 1))) if R.ia.get("호흡획득") else 0.0

    def start(turn):
        if R.rnd.random() < p:
            R.me.add("Breath", (3, 4, 4)[lv_], (2, 3, 3)[lv_] if R.ia.get("죄악:우울") else 0)

    def mods(s, o, turn):   # 추억: 호흡 인격 스킬 3 코인 +1 (빼기 기본 +4/n)
        if g == 9179 and R.ia.get("호흡획득") and slot(s) == "S3":
            pw(o, s, 1, 4)
    return {"start": start, "mods": mods}


@reg(9066)
def g9066(R, lv, g):   # 네뷸라이저: 첫 턴 [호흡] 4/5/5, 횟수 4/4/5. 오만 완전 공명이면 전투 시작 2/3/3, 2/2/3
    p = R.resp("오만", 2 if lv == 2 else 3)   # 기본·+ 오만 완전 공명, ++ 오만 공명

    def start(turn):
        if turn == 0:
            R.me.add("Breath", (4, 5, 5)[lv], (4, 4, 5)[lv])
        if R.rnd.random() < p:
            R.me.add("Breath", (2, 3, 3)[lv], (2, 2, 3)[lv])
    return {"start": start}


@reg(9097)
def g9097(R, lv, g):   # 장식된 편자: 턴 시작 호흡 없는 무작위 아군 1/1/2 에 [호흡] 2/3/3. 모든 아군이 호흡이면 모든 아군 횟수 1/2/3
    # "모든 아군이 [호흡] 상태": 호흡 인격 6명 이상이면 늘, 아니어도 털방울 모자·기쁜 봉제인형(공격한 아군 모두 다음 턴 호흡 위력)을 들면 2턴째부터
    every = R.L(9709) is not None or R.L(9765) is not None

    def start(turn):
        allb = R.T.get("호흡획득", 0) >= 6 or (every and turn >= 1)
        if allb and R.me.get("Breath"):
            R.me.add("Breath", 0, (1, 2, 3)[lv])
        elif not R.me.get("Breath") and R.rnd.random() < (1, 1, 2)[lv] / max(1, 7 - R.T.get("호흡획득", 0)):
            R.me.add("Breath", (2, 3, 3)[lv], 0)
    return {"start": start}


@reg(9127)
def g9127(R, lv, g):   # 데블스 셰어: 호흡 위력·횟수 1위 아군에게 다음 턴 [신속] 1 (+ 레벨 1, ++ 피해량 1), 색욕 보유 2배
    m = 2 if R.ia.get("죄악:색욕") else 1

    def end(turn):
        devil_share(R, (m, m * (1 if lv else 0), m * (1 if lv == 2 else 0)))
    return {"end": end}


@reg(9128)
def g9128(R, lv, g):   # 녹빛 겉날개: 첫 턴 (++ 매 턴) 가장 빠른 아군 [호흡] 3/4/4, 횟수 2/4/4 (질투 보유 4/5/5, 3/5/5)
    j = R.ia.get("죄악:질투")

    def start(turn):
        if (turn == 0 or lv == 2) and R.speed_rank() == 1:
            R.me.add("Breath", ((4, 5, 5) if j else (3, 4, 4))[lv], ((3, 5, 5) if j else (2, 4, 4))[lv])
    return {"start": start}


@reg(9129)
def g9129(R, lv, g):   # 낡은 목각 인형 (편성 1·2 / 1~3): 치명타마다 다음 턴 [방어 레벨 감소] 1 (인격 턴 3/4/6회)
    front = ((1, 2), (1, 2, 3), (1, 2, 3))[lv]
    cap = (3, 4, 6)[lv]
    # 대상은 하나라 앞자리 팀원이 건 [방어 레벨 감소] 도 출전 전원이 받는다: 앞자리 팀원 1명당 턴마다 min(상한, 2.5)
    # (치명타 코인 2.5 개 = 호흡 덱 스킬 평균 코인 수 x 치명타 거의 100%, 가정). 자기 몫은 아래 hit 에서 실제 치명타로
    mates = len(front) - (1 if R.slot in front else 0)

    def start(turn):
        if turn and mates:
            R.raw("방어 레벨 감소", round(mates * min(cap, 2.5)))
    out = {"start": start}
    if R.slot in front:
        def hit(s, i, head, crit, d):
            if crit and R.q(g, cap):
                R.raw("방어 레벨 감소", 1, nxt=True)
        out["hit"] = hit
    return out


@reg(9130)
def g9130(R, lv, g):   # 미련 (편성 1·2): 호흡 위력+횟수 10/20/40 이상이면 합 +1/+1/+2, [피해량 증가] 1/3/3
    if R.slot not in (1, 2):
        return {}

    def start(turn):
        b = R.me.get("Breath") + R.me.get("Breath", True)
        if b >= 10:
            R.t[g] = 2 if b >= 40 else 1
            R.me.add("피해량 증가", 3 if b >= 20 else 1)

    def mods(s, o, turn):
        o["clash"] += R.t.get(g, 0)
    return {"start": start, "mods": mods}


@reg(9177)
def g9177(R, lv, g):   # 어느 날의 기억: 스킬로 호흡을 얻는 인격의 스킬 3 최종 위력 +2
    if not R.ia.get("호흡획득"):
        return {}

    def mods(s, o, turn):
        if slot(s) == "S3":
            o["final"] += 2
    return {"mods": mods}


@reg(9178)
def g9178(R, lv, g):   # 엔젤스 컷: 턴 종료 호흡 위력 20 초과면 1 을 횟수 1 로
    def end(turn):
        angel_cut(R)
    return {"end": end}


@reg(9212, 9428)
def g9212(R, lv, g):   # 모든 악의 끝 (피쿼드호 3인)·고래의 심장: 출혈 대상 적중 [호흡] (횟수 2 또는 위력 3 / 위력 1) 인격 턴 3회, 치명타 80/50% 다음 턴 [관통 위력 증가] 1 (2회). 피쿼드호는 [더하기 코인 강화] 1
    if g == 9212 and R.ta.get("피쿼드호", 0) * 12 / 7 < 3:
        return {}

    def hit(s, i, head, crit, d):
        if R.tg.get("Laceration") and R.q(g, 3):
            if g == 9212:
                if R.rnd.random() < 0.5:
                    R.me.add("Breath", 0, 2)
                else:
                    R.me.add("Breath", 3, 0)
            else:
                R.me.add("Breath", 1, 0)
        if crit and R.q((g, 1), 2) and R.rnd.random() < (0.8 if g == 9212 else 0.5):
            R.me.add("관통 위력 증가", 1, nxt=True)
            if g == 9212 and "피쿼드호" in R.assoc and R.q((g, 2), 1):
                R.me.add("더하기 코인 강화", 1, nxt=True)
        # "기본 스킬로 크리티컬 앞면 적중 시 해당 코인으로 부여하는 부정적인 효과의 수치가 1 증가 (턴당 1회)":
        # 그 스킬이 거는 상태 중 대상에 이미 있는 것 하나에 위력 1 (코인별 부여 대상은 시뮬이 따로 들고 있지 않아 스킬 단위로)
        if crit and head and basic(s) and R.q((g, 3), 1):
            for kr in KWS:
                k = KWK[kr]
                if R.tag(s, kr) and R.tg.get(k):
                    R.raw(k, 1, 0)
                    break
    return {"hit": hit}


@reg(9218)
def g9218(R, lv, g):   # 지령의 보살핌: 지난 턴 침잠을 걸었으면 턴 시작 [호흡] 3 또는 횟수 2, 3회 이상이면 다음부터 크리티컬 피해 +30%
    def add(k, pot, cnt, s, reps):
        if k == "Sinking" and s is not None:
            R.v["sk_did"] = 1
        return pot, cnt

    def start(turn):
        if R.v.pop("sk_did", 0):
            if R.rnd.random() < 0.5:
                R.me.add("Breath", 3, 0)
            else:
                R.me.add("Breath", 0, 2)
            R.v["sk_n"] = R.v.get("sk_n", 0) + 1
            if R.v["sk_n"] == 3:   # "이번 전투 동안 해당 효과로 [호흡]을 누적 3회 이상 얻었으면, 다음 턴 부터"
                R.v["sk_on"] = turn + 1

    def crit(s):
        return 0.3 if R.turn >= R.v.get("sk_on", 99) else 0.0
    return {"add": add, "start": start, "crit": crit}


@reg(9274)
def g9274(R, lv, g):   # 오랏줄: 치명타 다음 턴 [속박] 1 (팀 턴 2), [속박] 대상 적중 [호흡] 1 (인격 턴 2), 모든 적이 속박이면 턴 시작 모든 아군 [호흡] 3
    # [속박] 은 대상 하나에 팀 전체가 턴당 2회 건다: 이 기프트를 드는 호흡 덱은 팀이 매 턴 치명타를 2번은 낸다고 보고 (가정)
    # 2턴째부터 대상에 늘 [속박] 2 (전에는 이 인격 치명타가 2/7 확률로 걸 때만이라 다른 팀원이 건 속박을 못 봤다)
    def hit(s, i, head, crit, d):
        if R.tg.get("속박") and R.q(g, 2):
            R.me.add("Breath", 1, 0)

    def start(turn):
        if turn:
            R.raw("속박", 2)
        if R.tg.get("속박"):
            R.me.add("Breath", 3, 0)
    return {"hit": hit, "start": start}


@reg(9429, 9430)
def g9429(R, lv, g):   # 작살 의족·앞을 비추는 가스등: 턴 종료 호흡 합 1위 아군 다음 턴 [신속] 2, 레벨 2/3, 피해량 2/3. 가스등: 첫 턴 모든 아군 [호흡] 5/5, 피쿼드호 스킬 위력 +2
    def end(turn):
        if R.ia.get("호흡획득") and R.rnd.random() < 1 / max(1, R.T.get("호흡획득", 1)):
            v = 2 if g == 9429 else 3
            R.me.add("신속", 2, nxt=True)
            R.me.add("공격 레벨 증가", v, nxt=True)
            R.me.add("피해량 증가", v, nxt=True)

    def start(turn):
        if g == 9430 and turn == 0:
            R.me.add("Breath", 5, 5)
        if "피쿼드호" in R.assoc:
            R.me.state["속도"] = R.me.state.get("속도", 0) + (1 if g == 9429 else 2) / 2   # 최대 속도 +1/+2 = 평균 +0.5/+1 (2026-12-11: //2 라 작살 의족은 0)

    def mods(s, o, turn):
        if g == 9430 and "피쿼드호" in R.assoc:
            o["final"] += 2
    return {"end": end, "start": start, "mods": mods}


@reg(9709, 9765)
def g9709(R, lv, g):   # 털방울 모자·기쁜 봉제인형: 턴 종료 피해 준 공격 스킬 수만큼 다음 턴 [호흡] 1/2 (집중 전투 3/4). 봉제인형: 정신력 절댓값 % 피해량, 턴 시작 체력 가장 낮은 아군 [호흡] 2/2
    v = (1, 3) if g == 9709 else (2, 4)

    def end(turn):   # "피해를 입힌 공격 스킬 수에 비례" (2026-12-11: 피해를 안 준 턴에도 줬다)
        if R.t.get("dealt_turn", 0) > 0:
            R.me.add("Breath", v[1] if R.v["focus"] else v[0], 0, nxt=True)
    out = {"end": end}
    if g == 9765:
        def mods(s, o, turn):
            o["dmg"] += abs(R.me.sp) / 100

        def start(turn):
            if R.rnd.random() < R.share:
                R.me.add("Breath", 2, 2)
        out.update(mods=mods, start=start)
    return out


@reg(9710)
def g9710(R, lv, g):   # 거대한 선물 보따리: 턴 시작 체력 가장 낮은 아군 [호흡] 2, 횟수 2
    def start(turn):
        if R.rnd.random() < R.share:
            R.me.add("Breath", 2, 2)
    return {"start": start}


@reg(9715, 9718, 9784)
def g9715(R, lv, g):   # 부서진 칼날 (호흡/3, 검계 /2)·부동 (검계 3인: 검계 호흡 전부)·탁마 (검계 3인: 호흡/2): 치명타 피해 때 추가 오만 피해
    if g in (9718, 9784) and R.ta.get("검계", 0) < 3:
        return {}
    gk = "검계" in R.assoc
    div = {9715: 2 if gk else 3, 9718: 1, 9784: 2}[g]
    if g != 9715 and not gk:
        div = 0

    def hit(s, i, head, crit, d):
        if crit and div:
            return R.me.get("Breath") / div, 0.0
        return None
    out = {"hit": hit}
    if g in (9718, 9784):   # 턴 시작 [참격 위력 증가] 2, 참격 (탁마: 모든) 피해량 +35%. 탁마: 검계 턴 종료 호흡 30 이상이면 10 소모, 다음 턴 [참격 피해량 증가] 2
        def start(turn):
            R.me.add("참격 위력 증가", 2)

        def mods(s, o, turn):
            if g == 9784 or at(s) == "참격":
                o["dmg"] += 0.35

        def end(turn):
            if g == 9784 and gk and R.me.get("Breath") >= 30:
                R.me.st["Breath"][0] -= 10
                R.me.add("참격 피해량 증가", 2, nxt=True)
        out.update(start=start, mods=mods, end=end)
    return out


@reg(9770)
def g9770(R, lv, g):   # 톱니 파편: [호흡] 이 있으면 처음 적중 코인 피해량 +10%, 그 코인 크리티컬 피해 +20%
    def coin(s, i):
        if R.me.get("Breath") and i == len(s["coins"]) - R.left:
            R.k["first_coin"] = 1
            return 0.1
        R.k["first_coin"] = 0
        return 0.0

    def crit(s):
        return 0.2 if R.k.get("first_coin") else 0.0
    return {"coin": coin, "crit": crit}


@reg(9771)
def g9771(R, lv, g):   # 근접 전술 교본: [탄환] 을 얻으면 이번·다음 턴 스킬 3 +50% (탄환 인격, 턴 절반), [탄환] 소모 스킬 [호흡] 3, 횟수 1
    if not R.ia.get("탄환"):
        return {}

    def mods(s, o, turn):
        if slot(s) == "S3":
            o["dmg"] += 0.25
        if R.tag(s, "탄환"):
            R.me.add("Breath", 3, 1)

    def aend(s):
        # "[탄환]을 소모할 수 있는 스킬에서 소모하지 않을 경우, 이번 턴과 다음 턴에 [공격 위력 증가] 1 (턴 당 1회)": 이번 턴 스킬은 끝났으니 다음 턴
        if R.tag(s, "탄환") and not any("탄" in str(k) and v for k, v in (R.spent or {}).items()) and R.q(g, 1):
            R.me.add("공격 위력 증가", 1, nxt=True)
    return {"mods": mods, "aend": aend}


@reg(9796)
def g9796(R, lv, g):   # 애달픈 날숨 (편성 5번): 호흡 인격 5인 이상 (편성) 크리티컬 피해 +60% (+20% / 1인), 호흡 50 이상이면 한 번 앞면 고정·+80%
    f = R.formed("호흡획득")   # 편성 인원 포함: 덱 맥락은 실제 12명 (2026-12-11 Gemini 대조: 출전 비율로 짐작했다)
    if R.slot != 5:
        return {}
    base = 0.6 + 0.2 * (f - 5) if f >= 5 else 0.0

    def post(s, rounds, left):   # "합 승리 또는 일방 공격시" (2026-12-11: 스킬 사용 때 바로 써서 합에서 져도 전투당 1회를 써 버렸다)
        # 첫 문단은 인원 조건 없음: 호흡 위력+횟수 50 이상이면 그 스킬 (전투 당 1회, E.G.O 제외) 코인 앞면 고정(빼기 코인은 뒷면)과 치명타 피해 +80%
        # (전에는 +80% 를 첫 치명타 코인 하나에만, 앞면 고정 없이, 호흡 인격 5인 미만이면 이 문단도 꺼졌다)
        if basic(s) and not R.v.get(g) and R.me.get("Breath") + R.me.get("Breath", True) >= 50:
            R.v[g] = 1
            R.k["head_fix"] = 1
        return None

    def crit(s):
        return base + (0.8 if R.k.get("head_fix") else 0.0)
    return {"post": post, "crit": crit}


# ══ 충전 ══
# 2026-12-07 충전 기프트 점검 (사용자 "에고기프트 도 스레드 쪼개서 확인해봐", 고치기 결정): 기프트의 [충전]은 R.CH
# (특수 충전을 쓰는 인격은 그 자원: 원문 "특수 충전을 포함", 자원 정의 "충전 위력 및 횟수를 증가, 감소시키는 효과를 동일하게 적용받음").
# [충전 역장]: (역장 x 3, W사 x 5) 보호막, 턴 종료 시 역장 수치만큼 충전 횟수를 얻고 사라짐 (정의) -> 그 턴 끝에 충전 횟수로 (barrier).
def barrier(R, n):
    """[충전 역장] n: 이번 턴 끝에 충전 횟수 n (보호막은 시뮬 밖)."""
    R.v["barrier"] = R.v.get("barrier", 0) + n


def barrier_end(R):
    n = R.v.pop("barrier", 0)
    if n:
        R.me.add(R.CH, 0, n)


def chg_ident(R):
    """[충전 인격] (정의: 충전·특수 충전을 부여하거나 얻거나 소모하는 기본 공격 스킬을 보유한 인격)."""
    return bool(R.ia.get("충전획득") or R.ia.get("충전소모"))


@reg(9043)
def g9043(R, lv, g):   # 사원증: 충전 스킬을 쓰거나 분노 (완전) 공명이면 다음 턴 모든 아군 [충전] 횟수 3/3/4 (턴 1회)
    on = R.T.get("충전획득", 0) >= 2   # 충전 얻는 팀원이 둘 이상이면 매 턴 누군가 쓴다 (가정)
    p = R.resp("분노", 2 if lv else 3)   # 기본 분노 완전 공명, +·++ 분노 공명

    def use(s):
        if R.tag(s, "충전획득"):
            R.v[g] = R.turn

    def end(turn):
        if on or R.v.get(g) == turn or R.rnd.random() < p:
            R.me.add(R.CH, 0, (3, 3, 4)[lv], nxt=True)
    return {"use": use, "end": end}


@reg(9052)
def g9052(R, lv, g):   # 휴대용 전지 소켓: 턴 시작 무작위 아군 2/2/3 (충전 얻는 인격 먼저) [충전] 횟수 2/3/3. 나태 (완전) 공명이면 무작위 1명 3/3/5
    k = (2, 2, 3)[lv]
    nch = R.T.get("충전획득", 0)
    p = min(1.0, k / max(1, nch)) if R.ia.get("충전획득") else max(0, k - nch) / max(1, 7 - nch)
    pr = R.resp("나태", 2 if lv else 3)   # 기본 나태 완전 공명, +·++ 나태 공명

    def start(turn):
        if R.rnd.random() < p:
            R.me.add(R.CH, 0, (2, 3, 3)[lv])
        if R.rnd.random() < pr / 7:
            R.me.add(R.CH, 0, (3, 3, 5)[lv])
    return {"start": start}


@reg(9057)
def g9057(R, lv, g):   # 야간투시경: [충전] 횟수 15 이상이면 3 소모하고 이번 턴 공격 레벨 +5
    def start(turn):
        v = R.me.st.get(R.CH)
        if v and v[1] >= 15:
            v[1] -= 3
            R.me.add("공격 레벨 증가", 5)
    return {"start": start}


@reg(9062)
def g9062(R, lv, g):   # 이력서: 턴 종료 충전 횟수 7 이상이면 다음 턴 [신속] 1/2/3 (우울 보유 2/3/4 + [위력 증가] 1)
    gl = R.ia.get("죄악:우울")

    def end(turn):
        if R.me.get(R.CH, True) >= 7:
            R.me.add("신속", ((2, 3, 4) if gl else (1, 2, 3))[lv], nxt=True)
            if gl:
                R.me.add("공격 위력 증가", 1, nxt=True)
    return {"end": end}


@reg(9072)
def g9072(R, lv, g):   # 피뢰침: 첫 턴 모든 아군 [충전] 횟수 3/4/5 (질투 보유 2명 이상 5/6/7)
    big = R.T.get("죄악:질투", 0) >= 2

    def start(turn):
        if turn == 0:
            R.me.add(R.CH, 0, ((5, 6, 7) if big else (3, 4, 5))[lv])
    return {"start": start}


@reg(9099)
def g9099(R, lv, g):   # 물리 간섭 보호장: 웨이브 첫 턴 시작 모든 아군 [충전 역장] 3/5/7 (턴 종료 충전 횟수, 보호막은 시뮬 밖)
    def start(turn):
        if turn == 0:
            barrier(R, (3, 5, 7)[lv])

    def end(turn):
        barrier_end(R)
    return {"start": start, "end": end}


@reg(9100)
def g9100(R, lv, g):   # 제 1종 영구기관 (충전 5인): 역장 7 (웨이브당 1회), [피해량 증가] (충전 횟수/5 + 1, 최대 9), 누적 소모 횟수/4 공격 레벨 (최대 10), 10 소모마다 충전 위력 1 (5회), 충전 위력 2 당 [공격 위력 증가] 1 (최대 3)
    if not R.n5("충전획득"):
        return {}

    def start(turn):
        if turn == 0:
            barrier(R, 7)
        R.me.add("피해량 증가", min(9, math.ceil(R.me.get(R.CH, True) / 5 + 1)))
        R.me.add("공격 위력 증가", min(3, R.me.get(R.CH) // 2))
        R.v[("lvl", g)] = min(10, R.v.get(("ch_used", g), 0) // 4)   # 턴 시작 시 그때까지 누적 소모로

    def mods(s, o, turn):
        o["lvl"] += R.v.get(("lvl", g), 0)

    def aend(s):
        u = R.used_charge()
        if u:
            before = R.v.get(("ch_used", g), 0)
            R.v[("ch_used", g)] = before + u
            n = min(5, R.v[("ch_used", g)] // 10) - min(5, before // 10)
            if n > 0:
                R.me.add(R.CH, n, 0)
        return 0.0

    def end(turn):
        barrier_end(R)
    return {"start": start, "mods": mods, "aend": aend, "end": end}


@reg(9132)
def g9132(R, lv, g):   # 무정전 전원장치: 턴 종료 충전 횟수 3/4/5 미만이면 다음 턴 시작 횟수 3/3/4, 아니면 다음 턴 [피해량 증가] 1/1/2
    def end(turn):
        if R.me.get(R.CH, True) < (3, 4, 5)[lv]:
            R.me.add(R.CH, 0, (3, 3, 4)[lv], nxt=True)
        else:
            R.me.add("피해량 증가", (1, 1, 2)[lv], nxt=True)
    return {"end": end}


@reg(9183)
def g9183(R, lv, g):   # 인슐레이터 (충전 5인): 턴 시작 충전 횟수 3 미만이면 횟수 3, 아니면 [피해량 증가] 1
    if not R.n5("충전획득"):
        return {}

    def start(turn):
        if R.me.get(R.CH, True) < 3:
            R.me.add(R.CH, 0, 3)
        else:
            R.me.add("피해량 증가", 1)
    return {"start": start}


@reg(9134)
def g9134(R, lv, g):   # 순찰용 손전등 (편성 1·2 / 1~3): 그 자리 인격 턴 시작 [충전 역장] 2/3/4. 충전 인격이면 역장일 때 스킬 1 합 +1, 피해량 +10/15/25%
    if R.slot not in ((1, 2), (1, 2, 3), (1, 2, 3))[lv]:
        return {}
    ch = chg_ident(R)

    def start(turn):
        barrier(R, (2, 3, 4)[lv])

    def mods(s, o, turn):
        if ch and slot(s) == "S1":
            o["clash"] += 1
            o["dmg"] += (0.1, 0.15, 0.25)[lv]

    def end(turn):
        barrier_end(R)
    return {"start": start, "mods": mods, "end": end}


@reg(9135)
def g9135(R, lv, g):   # 모조발전기 (편성 1·2): 충전 횟수 10 이상이면 충전 스킬 3 코인 +1 (빼기 기본 +4/n), 기본 위력 5 미만 +25%, 이상 코인 +1 더
    if R.slot not in (1, 2):
        return {}

    def mods(s, o, turn):
        if slot(s) == "S3" and (R.tag(s, "충전획득") or R.tag(s, "충전소모")) and R.me.get(R.CH, True) >= 10:
            pw(o, s, 1, 4)
            if s.get("base_power", 0) < 5:
                o["dmg"] += 0.25
            else:
                pw(o, s, 1, 4)
    return {"mods": mods}


@reg(9182)
def g9182(R, lv, g):   # 1B 타입 팔각 볼트 (충전 5인): 턴 시작 [피해량 증가] (충전 횟수/10 올림, 최대 2), 턴 종료 역장 없으면 역장 1, 20 소모마다 충전 위력 1 (2회)
    if not R.n5("충전획득"):
        return {}

    def start(turn):
        R.me.add("피해량 증가", min(2, math.ceil(R.me.get(R.CH, True) / 10)))

    def end(turn):   # 턴 종료에 얻은 역장 1 은 다음 턴 종료에 충전 횟수 1
        if R.v.get(("b1", g)):
            R.me.add(R.CH, 0, 1)
        R.v[("b1", g)] = 1

    def aend(s):   # "20 소모할 때 [충전] 위력 1 (특수 충전은 적용되지 않음)": 특수 충전 인격은 없음
        u = R.used_charge() if R.CH == "Charge" else 0
        if u:
            before = R.v.get(("ch_used", g), 0)
            R.v[("ch_used", g)] = before + u
            n = min(2, R.v[("ch_used", g)] // 20) - min(2, before // 20)
            if n > 0:
                R.me.add(R.CH, n, 0)
        return 0.0
    return {"start": start, "end": end, "aend": aend}


@reg(9184)
def g9184(R, lv, g):   # 제 5종 영구기관 (충전 5인): 횟수 3 미만이면 5, 5 이상이면 속도 +2, [공격 위력 증가] 1, [피해량 증가] 2. [자가 공진 회로]. 충전 스킬 3 다음 턴 추가
    if not R.n5("충전획득"):
        return {}
    nch = R.T.get("충전획득", 0)

    def start(turn):
        c = R.me.get(R.CH, True)
        if c < 3:
            R.me.add(R.CH, 0, 5)
        elif c >= 5:
            R.me.state["속도"] = R.me.state.get("속도", 0) + 2
            R.me.add("공격 위력 증가", 1)
            R.me.add("피해량 증가", 2)

    def coin(s, i):   # [자가 공진 회로]: 스킬 적중 피해량 +(아군 충전 횟수 총합/3)% (팀 총합 = 내 횟수 x 충전 얻는 인원, 근사)
        return R.me.get(R.CH, True) * nch / 3 / 100

    def mods(s, o, turn):   # [자가 공진 회로]: 아군 누적 소모 100당 모든 아군 [공격 레벨 증가] 1 (팀 누적 = 내 누적 x 충전 얻는 인원, 근사)
        o["lvl"] += int(R.v.get(("ch_used", g), 0) * nch / 100)

    def aend(s):
        R.v[("ch_used", g)] = R.v.get(("ch_used", g), 0) + R.used_charge()
        # 자신의 [충전] 횟수를 소모하거나 얻는 스킬 3 공격 종료 시 [충전](위력) 3 이상이면 스킬 3 1개를 다음 턴 스킬 목록에 추가 (턴당 1회)
        if slot(s) == "S3" and (R.tag(s, "충전획득") or R.tag(s, "충전소모")) and R.me.get(R.CH) >= 3 and R.v.get(("s3", g)) != R.turn:
            R.v[("s3", g)] = R.turn
            R.card_next = "S3"
        return 0.0
    return {"start": start, "coin": coin, "mods": mods, "aend": aend}


@reg(9245)
def g9245(R, lv, g):   # 변형 추출 AEDD: 충전 횟수를 상한 넘게 얻으면 다음 턴 넘은 2 당 [공격 레벨 증가] 1 (최대 2, 충전 기본 스킬 인격 6)
    cap_ = 6 if chg_ident(R) else 2

    def start(turn):
        R.v[g] = [0, 0]   # 이번 턴 넘친 양 합, 이미 준 [공격 레벨 증가]

    def madd(k, pot, cnt):
        # "이번 턴에 … 초과해서 얻으면, 다음 턴에 초과한 수치 2당": 턴 동안 넘친 양을 더해 2당 1 (2026-12-11 Gemini 대조: 얻을 때마다 따로 2당이라 1씩 넘치면 0)
        if k in (R.CH, "Charge") and cnt > 0:
            over = min(cnt, R.me.get(k, True) + cnt - R.me.caps.get(k + "#횟수", 20))
            if over > 0:
                v = R.v.setdefault(g, [0, 0])
                v[0] += over
                d = min(cap_, v[0] // 2) - v[1]
                if d > 0:
                    v[1] += d
                    R.next_cap("공격 레벨 증가", d, cap_)
        return pot, cnt
    return {"start": start, "madd": madd}


@reg(9260)
def g9260(R, lv, g):   # 작품: 약동: 한 턴에 기본 스킬로 충전 횟수 10 이상 소모하면 다음 턴 기본 스킬 +20%
    def aend(s):
        if basic(s) and R.used_charge() >= 10:
            R.v[g] = R.turn + 1   # 다음 턴 번호 (전에는 표시값 1 이 턴 번호 1 과 겹쳐 첫 턴 발동이 두 턴 갔다)
        return 0.0

    def mods(s, o, turn):
        if R.v.get(g) == turn and basic(s):
            o["dmg"] += 0.2
    return {"aend": aend, "mods": mods}


@reg(9287)
def g9287(R, lv, g):   # 르누아르 메리 제인: 보호막이 가장 많은 인격의 공격 적중 시 보호막 50% 나태 피해 (스킬당 2회, 최대 100). [충전 인격]은 100%, 3회
    # 보호막이 가장 많은 인격: 손전등 역장(편성 1~3번)이 같으면 편성 순서 -> 편성 1번 (가정). 보호막 = 역장 x 3 (W사 x 5) + 자기 [보호막]
    if R.slot != 1:
        return {}
    ch = chg_ident(R)
    w = 5 if "W사" in R.assoc else 3
    b9134 = R.L(9134)

    def hit(s, i, head, crit, d):
        n = R.k.get(g, 0)
        if n >= (3 if ch else 2):
            return None
        R.k[g] = n + 1
        sh = w * (((2, 3, 4)[b9134] if b9134 is not None else 0) + (7 if R.turn == 0 and R.L(9100) is not None and R.n5("충전획득") else 0)
                  + ((3, 5, 7)[R.L(9099)] if R.turn == 0 and R.L(9099) is not None else 0)) + R.me.get("보호막")
        return float(min(100, int(sh * (1.0 if ch else 0.5)))), 0.0
    return {"hit": hit}


@reg(9288)
def g9288(R, lv, g):   # 바느질의 왕의 시침핀: 적에게 [바느질의 왕 표식]: 시지프에게 받는 피해 +20%, 턴 종료 다음 턴 [속박] 1, 받은 피해 5% 고정 피해 (몫)
    def mods(s, o, turn):
        if "시지프" in R.assoc:
            o["dmg"] += 0.2

    def end(turn):
        R.raw("속박", 1, nxt=True)
        return R.t.get("dealt_turn", 0.0) * 0.05
    return {"mods": mods, "end": end}


@reg(9289)
def g9289(R, lv, g):   # 연골 (시지프): 충전 소모 스킬 +(충전 위력 x 2)% (최대 10%), 소모한 턴 다음 턴 [신속] 1, 느린 대상 합 +1 (시지프 최종 +1)
    def mods(s, o, turn):
        if R.tag(s, "충전소모"):
            o["dmg"] += min(0.1, R.me.get(R.CH) * 0.02)
            R.me.add("신속", 1, nxt=True)
        if R.spd_diff() > 0:
            o["final" if "시지프" in R.assoc else "clash"] += 1
    return {"mods": mods}


@reg(9290)
def g9290(R, lv, g):   # 담요: 수비 스킬을 낀 인격 (30%, 가정) 이 충전 인격이면 다음 턴 [공격 레벨 증가] 2, 시지프면 [위력 증가] 1
    def end(turn):
        if R.rnd.random() < 0.3:
            if chg_ident(R):
                R.me.add("공격 레벨 증가", 2, nxt=True)
            if "시지프" in R.assoc:
                R.me.add("공격 위력 증가", 1, nxt=True)
    return {"end": end}


@reg(9291)
def g9291(R, lv, g):   # 꽃가위 (편성 1번): 시지프·충전 인격 기본 스킬 마지막 코인 적중 시 그 코인 피해의 5/10/15% 참격 피해 (스킬당 1회)
    if R.slot != 1 or not ("시지프" in R.assoc or chg_ident(R)):
        return {}

    def hit(s, i, head, crit, d):
        if basic(s) and i == len(s["coins"]) - 1 and not R.k.get(g):
            R.k[g] = 1
            return d * (0.05, 0.1, 0.15)[lv], 0.0
        return None
    return {"hit": hit}


def w_dim(R):
    """C형 정리 요원 장비: 기본 스킬로 [차원 균열]을 부여하는 W사 밖 인격 1명을 W사로 취급 (편성 순서가 가장 빠른 사람: 그런 인격이 덱에 하나라고 봄)."""
    return "W사" not in R.assoc and any(basic(s) and "차원 균열" in sdesc(s) for s in R.ident["skills"] if s.get("def_type") == "ATTACK")


@reg(9734, 9735, 9841)
def g9734(R, lv, g):   # E식 차원 단검·휴대용 역장 배터리·C형 정리 요원 장비 (W사): 충전 스킬 1 합 +1/+2/+3, 피해량. 사용 시 충전 횟수 2/4·역장 1
    wsa = "W사" in R.assoc or (g == 9841 and w_dim(R))
    nw = R.ta.get("W사", 0) + (1 if wsa and "W사" not in R.assoc else 0)
    w2 = "W사 2등급" in R.name

    def start(turn):
        if g == 9841 and wsa:
            if w2:
                R.me.add("더하기 코인 강화", 1)   # W사 2등급 직원 [더하기 코인 강화] 1

    def mods(s, o, turn):
        ch = R.tag(s, "충전획득") or (g == 9841 and R.tag(s, "충전소모"))
        if slot(s) == "S1" and ch:
            o["clash"] += {9734: 1, 9735: 2, 9841: 3}[g]
            o["dmg"] += {9734: 0.125 if nc(s) == 1 else 0.05, 9735: 0, 9841: 0.15}[g]
            if g != 9734 and R.q(g, 1):
                R.me.add(R.CH, 0, 2 if g == 9735 else 4)
                barrier(R, 1)
        if g == 9841:
            if R.tag(s, "충전소모"):
                o["dmg"] += R.form("충전인격") / 100   # 충전 얻거나 소모하는 스킬 보유 인격 편성 수 %
                if wsa and s.get("def_type") == "ATTACK":
                    o["dmg"] += 0.05 * min(2, nw // 3)   # [부하] (W사 인원/3, 최대 2): 충전 소모 공격 스킬 W사 +5%/1
            if wsa:
                if slot(s) == "S2":
                    o["clash"] += 3
                    o["dmg"] += 0.15
                if slot(s) == "S3":
                    o["dmg"] += nw * 0.0625

    def end(turn):
        barrier_end(R)
    return {"start": start, "mods": mods, "end": end}


@reg(9736)
def g9736(R, lv, g):   # 생체 발전형 배터리: 충전 보유 아군 합 횟수만큼 공격 레벨 (최대 6), 턴 종료 충전 10 이상 [신속] 1, 18 이상 [공격 레벨 증가] 3
    def post(s, rounds, left):
        if R.me.get(R.CH, True) and rounds:
            return 0.0, min(6, rounds)
        return None

    def end(turn):
        c = R.me.get(R.CH, True)
        if c >= 10:
            R.me.add("신속", 1, nxt=True)
        if c >= 18:
            R.me.add("공격 레벨 증가", 3, nxt=True)
    return {"post": post, "end": end}


@reg(9738)
def g9738(R, lv, g):   # 의체관절 서보모터: 아군이 충전 얻는 기본 공격 스킬을 쓴 횟수만큼 다음 턴 [신속]·충전 횟수 (최대 2). 멀티크랙은 충전 얻거나 쓸 때 횟수 1 더 (최대 2)
    # "아군이 … 기본 공격 스킬을 사용한 횟수만큼" (영문 "the number of … base Attack Skills they used this turn"): 그 아군 자신이 쓴 횟수.
    # 2026-12-11 Gemini 대조: 전에는 팀의 충전 인격 수(min 2)를 모든 인격이 매 턴 받았다 (충전을 안 쓰는 인격도)
    def start(turn):
        n = R.v.pop(g, 0)
        if turn and n:
            R.me.add("신속", min(2, n))
            R.me.add(R.CH, 0, min(2, n))

    def use(s):
        if basic(s) and R.tag(s, "충전획득"):
            R.v[g] = R.v.get(g, 0) + 1
        if "멀티크랙 사무소" in R.assoc and basic(s) and (R.tag(s, "충전획득") or R.tag(s, "충전소모")):
            R.me.add(R.CH, 0, 1)
    return {"start": start, "use": use}


@reg(9742, 9743)
def g9742(R, lv, g):   # 영구동력 서보모터·하츠 파워드 쥬얼 (충전 5인): 충전 소모 더하기 기본 스킬 코인 +1, +(소모 x 4)% (최대 40%, 코인마다 그때까지 소모)
    if not R.n5("충전획득"):
        return {}

    def mods(s, o, turn):
        if basic(s) and R.tag(s, "충전소모"):
            pw(o, s, 1, 4)
        if g == 9742 and basic(s) and R.me.get(R.CH, True):
            o["clash"] += 1
            o["lvl"] += min(6, 2 * R.v.get("w9742", 0))

    def coin(s, i):
        if basic(s) and R.tag(s, "충전소모"):
            return min(0.4, 0.04 * R.used_charge())
        return 0.0

    def clash(won, rounds):
        if g == 9742 and won and rounds and R.me.get(R.CH, True):
            R.v["w9742"] = R.v.get("w9742", 0) + 1

    def aend(s):   # 쥬얼: 충전 15 이상에서 충전 소모 스킬 3 -> 남은 횟수 전부 소모, 입힌 피해 x (소모 x 7.5)% (최대 75%)
        if g == 9743 and slot(s) == "S3" and R.tag(s, "충전소모"):
            v = R.me.st.get(R.CH)
            if v and v[1] + R.used_charge() >= 15 and v[1]:
                n = v[1]
                v[1] = 0
                return R.k.get("dealt", 0.0) * min(0.75, 0.075 * n)
        return 0.0

    def begin():
        if g == 9743:   # "[충전] 횟수 최대치 +5": 특수 충전 최댓값(20)은 그대로 (원문에 특수 충전 포함이 없음)
            R.me.caps["Charge#횟수"] = R.me.caps.get("Charge#횟수", 20) + 5
    return {"mods": mods, "coin": coin, "clash": clash, "aend": aend, "begin": begin}


@reg(9745)
def g9745(R, lv, g):   # 어긋난 트랜지스터: 기본 공격 스킬 소모 충전 절반 더 소모, 소모 1당 +2% (최대 20%, 코인마다 그때까지 소모)
    def coin(s, i):
        if basic(s) and R.tag(s, "충전소모"):
            return min(0.2, 0.02 * R.used_charge() * 1.5)
        return 0.0

    def aend(s):
        u = R.used_charge()
        v = R.me.st.get(R.CH)
        if basic(s) and u and v:
            v[1] = max(0, v[1] - u // 2)
        return 0.0
    return {"coin": coin, "aend": aend}


@reg(9802)
def g9802(R, lv, g):   # 전격부: 충전 소모 스킬 적중 [파열] 1 (스킬 3회). 파열·충전 인격 편성 6인 이상 파열 피해 시 충전 횟수 1, 8인 이상 파열 횟수 1
    f = R.form("파열충전")   # 파열이나 충전을 부여·획득하는 인격 수 (둘 다인 인격은 한 번, 전에는 파열 + 충전 인원으로 두 번 셈)

    def hit(s, i, head, crit, d):
        if R.tag(s, "충전소모") and R.k.get(g, 0) < 3:
            R.k[g] = R.k.get(g, 0) + 1
            R.raw("Burst", 1, 0)
            if f >= 8:
                R.raw("Burst", 0, 1)
        if f >= 6 and R.tg.get("Burst") and R.k.get((g, 1), 0) < 3:
            R.k[(g, 1)] = R.k.get((g, 1), 0) + 1
            R.me.add(R.CH, 0, 1)
    return {"hit": hit}


@reg(9809)
def g9809(R, lv, g):   # 다한 쓸모, 맺힌 증오: 공격 스킬로 충전 횟수 소모하면 다음 턴 (소모/2) [공격 레벨 증가] (최대 10). 정신력이 줄면 다음 턴 [공격 위력 증가] 1
    def start(turn):
        R.v[("sp", g)] = R.me.sp

    def aend(s):
        u = R.used_charge()
        if u >= 2:
            R.next_cap("공격 레벨 증가", u // 2, 10)
        return 0.0

    def end(turn):
        if R.me.sp < R.v.get(("sp", g), R.me.sp):
            R.me.add("공격 위력 증가", 1, nxt=True)   # [취약] 1 은 받는 피해라 시뮬 밖
    return {"start": start, "aend": aend, "end": end}


@reg(9818)
def g9818(R, lv, g):   # 남겨진 차원 건틀릿: 충전 소모 스킬로 피해 -> 이번 턴 그 적의 가장 낮은 물리 내성 +0.1 (턴 1/1/2회), + 질투 (++ 우울) 내성 약화
    # 대상은 하나라 먼저 친 팀원이 건 것도 이 인격이 받는다: 충전 소모 팀원마다 이 인격보다 먼저 칠 확률 절반 (가정).
    # 내 스킬로 걸면 그 스킬의 남은 코인부터. 가장 낮은 물리 내성 하나라 내 공격 유형과 맞을 확률 1/3 (적 물리 내성이 모두 같음)
    cap_ = 2 if lv == 2 else 1
    mates = max(0, R.T.get("충전소모", 0) - (1 if R.ia.get("충전소모") else 0))

    def start(turn):
        R.t["phys"] = min(cap_, sum(1 for _ in range(mates) if R.rnd.random() < 0.5))

    def hit(s, i, head, crit, d):
        if R.tag(s, "충전소모") and d > 0 and not R.k.get(g) and R.t.get("phys", 0) < cap_:
            R.k[g] = 1
            R.t["phys"] = R.t.get("phys", 0) + 1
        return None

    def static(s):
        r = 0.1 * R.t.get("phys", 0) / 3
        if lv and R.t.get("phys") and (sin(s) == "질투" or (lv == 2 and sin(s) == "우울")):
            r += 0.1 * R.t.get("phys", 0)   # 내성 약화 1 은 발동마다 (++ 턴당 2회, 2026-12-11)
        return r
    return {"start": start, "hit": hit, "static": static}


# ══ 공격 유형 ══
def slash_res(R):
    """시뮬 적의 참격 내성: 보통 1.0 (달의 기억이면 취약 1.5), 붉은 색술·본국검보 "적의 참격 내성이 1.5 이하인 경우, 참격 내성 +0.3" 을 든 만큼."""
    r = 1.5 if R.L(9083) is not None else 1.0
    for g in (9716, 9280):
        if R.L(g) is not None and r <= 1.5:
            r += 0.3
    return r


def slash_weak(R):
    """닳고 닳은 숫돌·본국검보 "참격 내성이 약점(내성 1.0 초과, 흐트러짐 제외)인 적 공격 시, 참격 피해량 +(5+대상의 참격 내성 x10)% (최대 25%)".
    2026-12-07 참격 기프트 점검: 빠져 있었음. 본국검보 자신의 +0.3 이 보통 적을 1.3 (약점) 으로 만들어 늘 켜진다: +18%, 달의 기억과 같이 1.8 이면 +23%."""
    if R.tg.state.get("흐트러짐"):
        return 0.0
    r = slash_res(R)
    return min(0.25, 0.05 + 0.1 * r) if r > 1.0 else 0.0


@reg(9716, 9768, 9265, 9280)
def g9716(R, lv, g):   # 붉은 색술·평등·중지식 너클·본국검보: 그 유형 내성 1.5 이하면 +0.3
    t = {9716: "참격", 9768: "관통", 9265: "타격", 9280: "참격"}[g]

    def static(s):   # "적의 참격 내성이 1.5 이하인 경우": 붉은 색술·본국검보를 같이 들면 두 번째는 1.3 -> 1.6 (달의 기억과면 1.8 이라 안 붙음). slash_res 와 같은 셈 (2026-12-11)
        if at(s) != t:
            return 0.0
        if t != "참격":
            return 0.3
        r = 1.5 if R.L(9083) is not None else 1.0
        for x in (9716, 9280):
            if R.L(x) is not None and r <= 1.5:
                if x == g:
                    return 0.3
                r += 0.3
        return 0.0
    out = {"static": static}
    if g == 9280:   # 본국검보: 참격 레벨 +2, 약점 적 참격 +(5+내성x10)%, [호흡] 1당 참격 +1.5% (최대 30%), [본국검 - 격법 전수]
        # [본국검 - 격법 전수] (정의: 더하기 코인 위력 +1, 크리티컬 피해량 +15%, 턴 종료 시 소멸) 는 인격에 붙는 버프라 그 턴의 모든 스킬에
        # (2026-12-07 참격 기프트 점검: 전에는 분노·오만 스킬에만). 받는 인격: 검계로 취급하는 S사 인격 매 턴 (GiftRun.bonguk_s),
        # 검계 3인 이상이면 분노·오만 스킬을 장착한 검계 인격 (전투 시작 = 매 턴 전투 시작)
        # 2026-12-11 Gemini 대조: "분노, 오만 스킬을 장착한" (영문 equipped) = 그 턴 조작 패널에 넣은 스킬. 시뮬 인격은 한 턴 스킬 하나라 그 스킬이 분노·오만일 때
        # (전에는 분노·오만 공격 스킬을 '가진' 검계 인격이면 매 턴)
        g3 = R.ta.get("검계", 0) >= 3 and "검계" in R.assoc

        def gyeok(s):
            return R.bonguk_s or (g3 and sin(s) in ("분노", "오만"))

        def mods(s, o, turn):
            if at(s) == "참격":
                o["lvl"] += 2
                o["dmg"] += min(0.3, 0.015 * R.me.get("Breath")) + slash_weak(R)
            if gyeok(s) and addc(s):
                o["coin"] += 1

        def crit(s):
            return 0.15 if gyeok(s) else 0.0
        out.update(mods=mods, crit=crit)
    return out


@reg(9032)
def g9032(R, lv, g):   # 꿈을 꾸는 전기양: 질투 완전 공명이면 모든 아군 [공격 레벨 증가] 2
    p = R.resp("질투")

    def start(turn):
        if R.rnd.random() < p:
            R.me.add("공격 레벨 증가", 2)
    return {"start": start}


@reg(9137)
def g9137(R, lv, g):   # 수술용 메스 (편성 4 / 4·5번): 턴 종료 다음 턴 참격 공격 스킬 수 (+1) 만큼 [신속]
    if R.slot not in ((4,), (4,), (4, 5))[lv]:
        return {}
    k = n_type(R, "참격")
    n = k + (1 if lv else 0) if k else 0   # "참격 공격 스킬을 보유한 인격이": 참격 공격 스킬이 없으면 +1 도 없음 (2026-12-07 참격 기프트 점검)

    def end(turn):
        if n:
            R.me.add("신속", n, nxt=True)
    return {"end": end}


@reg(9138)
def g9138(R, lv, g):   # 위장된 화평 (편성 5 / 5·6번): 적과 속도 차이 3/3/2 이상이면 참격 +15/20/20%
    if R.slot not in ((5,), (5,), (5, 6))[lv]:
        return {}

    def mods(s, o, turn):
        if at(s) == "참격" and abs(R.spd_diff()) >= (3, 3, 2)[lv]:
            o["dmg"] += (0.15, 0.2, 0.2)[lv]
    return {"mods": mods}


@reg(9139)
def g9139(R, lv, g):   # 재단용 가위 (편성 6 / 4·6번): 코인 2 이하 참격 스킬 합 +1, +10/15/20% (단일 20/25/30%)
    if R.slot not in ((6,), (4, 6), (4, 6))[lv]:
        return {}

    def mods(s, o, turn):
        if at(s) == "참격" and nc(s) <= 2 and basic(s):
            o["clash"] += 1
            o["dmg"] += ((0.2, 0.25, 0.3) if nc(s) == 1 else (0.1, 0.15, 0.2))[lv]
    return {"mods": mods}


@reg(9140)
def g9140(R, lv, g):   # 결의: 참격 스킬 2개 이상 인격 첫 턴 합 +2, 다음부터 [신속] 1/2/2, 합 +2 (++ 최종 +1, 속도 7 이상 참격 +10%). 시 협회 참격 위력 1, 참격 피해량 1/2/3
    two = n_type(R, "참격") >= 2
    si = "시 협회" in R.assoc

    def begin():
        # 시 협회: "유지 또는 회복 가능한 최대 체력의 상한선이 75/50/49%로 고정되는 대신 받는 피해량과 자신이 받는 회복량이 50/75/75% 감소
        # (전투 진입 시 발동)" (2026-12-07 참격 기프트 점검: 생존이라 빼 두었는데, 시 협회 5과 인격의 '체력 50% 미만' 조건을 켜는 효과라 넣음)
        if si and hasattr(R.me, "hpmax"):
            R.me.hp_cap = (0.75, 0.5, 0.49)[lv]
            R.me.taken_mult = R.me.heal_mult = (0.5, 0.25, 0.25)[lv]
            R.me.hp = min(R.me.hp, R.me.hp_cap * R.me.hpmax)

    def start(turn):
        if two and turn:
            R.me.state["속도"] = R.me.state.get("속도", 0) + (1, 2, 2)[lv]
        if si:   # 매 턴 시작 참격 위력 증가 1 (세 단계 모두 1, 전에는 + 단계만 2), 참격 피해량 증가 1/2/3
            R.me.add("참격 위력 증가", 1)
            R.me.add("참격 피해량 증가", (1, 2, 3)[lv])

    def mods(s, o, turn):
        if not two:
            return
        if turn == 0 or lv < 2:
            o["clash"] += 2
        else:
            o["final"] += 1
            if at(s) == "참격" and R.me.state.get("속도", 0) >= 7:
                o["dmg"] += 0.1
    return {"begin": begin, "start": start, "mods": mods}


@reg(9141, 9146, 9151)
def g9141(R, lv, g):   # 선고의 순간 (참격)·벼려진 가지 (관통)·굳게 쥔 상 (타격) (편성 3·4 (+5, +6)번): 합 승리/일방 공격 피해량
    t = {9141: "참격", 9146: "관통", 9151: "타격"}[g]
    if R.slot not in ((3, 4), (3, 4, 5), (3, 4, 5, 6))[lv]:
        return {}

    def mods(s, o, turn):
        if g == 9146 and s.get("can_clash", True):
            o["clash"] += 1

    def post(s, rounds, left):
        if at(s) != t or not left:
            return None
        if g == 9141:
            return ((0.125 if lv == 2 else 0.1) if not rounds else ((0.5 if lv == 2 else 0.4) / left)), 0
        if g == 9146:
            return ((0.125 if lv == 2 else 0.1) if not rounds else (0.25 if lv == 2 else 0.2)), 0
        if rounds:
            return ((0.5, 0.25, 0.125) if lv == 2 else (0.4, 0.2, 0.1))[0 if left >= 4 else 1 if left >= 3 else 2] if left >= 2 else 0, 0
        return None
    return {"mods": mods, "post": post}


@reg(9142, 9147, 9152)
def g9142(R, lv, g):   # 잘려나간·구멍난·바스라진 기억 (편성 1·2번): 그 유형 기본 위력 +2, 더하기 코인 +1 (빼기 코인 -1 = 덜 뺌), 합 승리 +30/15/20%, 적중 추가 피해량
    t = {9142: "참격", 9147: "관통", 9152: "타격"}[g]
    if R.slot not in (1, 2):
        return {}

    def mods(s, o, turn):
        if at(s) == t:
            o["base"] += 2
            if addc(s):
                o["coin"] += 1
            else:
                o["base"] += max(1, nc(s) // 2)   # 빼기 코인 위력 -1: 앞면 코인마다 1 덜 뺌 (반이 앞면)
            if g == 9142 and basic(s):
                o["dmg"] += min(0.2, 0.05 * (R.me.state.get("잃은 체력%", 0) // 5))   # 잃은 체력 5%당 +5% (2026-12-11: 연속값이었다)
            if g == 9147 and basic(s):
                o["dmg"] += min(0.35, 0.025 * max(0, R.spd_diff()))
            if g == 9152 and basic(s):
                o["dmg"] += max(0.1, 0.3 / nc(s))

    def post(s, rounds, left):
        if at(s) == t and rounds and left:
            return {9142: 0.3, 9147: 0.15, 9152: 0.2}[g], 0
        return None
    return {"mods": mods, "post": post}


@reg(9193, 9197, 9201)
def g9193(R, lv, g):   # 닳고 닳은 숫돌·고탄성강 신발·차원분리수거함 (편성 3번): 그 유형 레벨 +(그 유형 기본 공격 스킬 수, 최대 3)
    t = {9193: "참격", 9197: "관통", 9201: "타격"}[g]
    if R.slot != 3:
        return {}
    n = min(3, n_type(R, t))

    def mods(s, o, turn):
        if at(s) == t:
            o["lvl"] += n
            if g == 9193:   # 닳고 닳은 숫돌: 약점 적 참격 피해량 (slash_weak, 2026-12-07 참격 기프트 점검)
                o["dmg"] += slash_weak(R)
            if g == 9197 and R.me.get("신속") >= 3:
                o["dmg"] += min(0.25, 0.1 + 0.03 * R.me.get("신속"))
            if g == 9201 and R.ia.get("버림"):
                o["dmg"] += 0.2 * 0.5
    return {"mods": mods}


@reg(9194, 9202)
def g9194(R, lv, g):   # 짧은 케인 소드 (세븐 협회, 참격)·포켓 암기 노트 (디에치 협회, 타격): 그 유형 기본 공격 합 승리 다음 턴 [방어 레벨 감소] 2 (협회는 모든 유형, 디에치 +1)
    t, a = ("참격", "세븐 협회") if g == 9194 else ("타격", "디에치 협회")
    mine = a in R.assoc
    seven = g == 9194 and mine
    weak, cdown = set(), set()   # 짧은 케인 소드 세븐 협회: 대상에게 [약점 분석]·[합 위력 감소] 1 이 걸린 턴

    def clash(won, rounds):
        s = R.cur
        if won and rounds and s is not None and basic(s) and (at(s) == t or mine) and R.q(g, 1):
            R.raw("방어 레벨 감소", 3 if (g == 9202 and mine) else 2, nxt=True)
            if seven and lv >= 1:   # "세븐 협회 소속 인격은 … 약점 분석 (++ 약점 분석, 합 위력 감소 1) 추가로 부여" (다음 턴, 2026-12-07 참격 기프트 점검)
                weak.add(R.turn + 1)
                if lv == 2:
                    cdown.add(R.turn + 1)

    def mods(s, o, turn):
        if seven and (turn == 0 or lv == 2 or (lv == 1 and turn % 2 == 0)):
            o["clash"] += min(2, (R.ta.get(a, 0) - 1) // 2)
        if seven and turn in cdown:   # 대상 [합 위력 감소] 1 = 이 인격의 합에서 적 합 위력 -1 (시뮬 적 합 위력은 공용 디버프를 읽지 않아 여기서)
            o["clash"] += 1
        if g == 9202 and mine and R.ia.get("버림"):
            o["lvl"] += min(3 + lv, 2 + lv) * 0.5

    def static(s):
        """[약점 분석]: 공격 유형 내성 중 '견딤'·'보통'(1.0 이하)인 것 하나를 무작위로 +0.2. 시뮬 적은 보통이라 그 유형일 확률 몫,
        달의 기억(모두 취약)이면 고를 것이 없어 0, 붉은 색술·본국검보로 참격 내성이 1.0 을 넘으면 참격은 빠짐."""
        if not seven or R.turn not in weak:
            return 0.0
        base = 1.5 if R.L(9083) is not None else 1.0
        cand = [x for x, r in (("참격", slash_res(R)), ("관통", base), ("타격", base)) if r <= 1.0]
        return 0.2 / len(cand) if at(s) in cand else 0.0

    def post(s, rounds, left):
        # ++ "합 승리 시 해당 스킬의 피해량 +20%" 는 세븐 협회 문단 안의 효과 (2026-12-07 참격 기프트 점검: 전에는 모든 인격의 모든 스킬)
        if seven and lv == 2 and rounds and left:
            return 0.2, 0
        return None
    return {"clash": clash, "mods": mods, "static": static, "post": post}


@reg(9195)
def g9195(R, lv, g):   # 구름무늬 호리병: 참격 스킬 1 합 +1 (흑운회: 참격 (+ 색욕 / ++ 모든) 기본 공격). 흑운회 턴 시작 [위력 증가] 1, 출혈 거는 기본 스킬 적중마다 [호흡] 1 (턴 4/6/8)
    hk = "흑운회" in R.assoc

    def mods(s, o, turn):
        if hk:
            if basic(s) and (at(s) == "참격" or (lv >= 1 and sin(s) == "색욕") or lv == 2):
                o["clash"] += 1
            o["final"] += 1
        elif at(s) == "참격" and slot(s) == "S1":
            o["clash"] += 1

    def add(k, pot, cnt, s, reps):   # "기본 공격 스킬을 사용하여 적중 시 출혈 위력, 출혈 횟수를 부여할 때마다" (2026-12-11: 출혈 스킬 코인마다 줬다)
        if hk and s is not None and basic(s) and k == "Laceration" and (pot or cnt) and R.q(g, (4, 6, 8)[lv]):
            R.me.add("Breath", R.rnd.choice((1, 2)) if lv == 2 else 1, 0)
        return pot, cnt
    return {"mods": mods, "add": add}


@reg(9277)
def g9277(R, lv, g):   # 창포검: 피격 안 한 턴 다음 턴 [참격 피해량 증가] 1, 피격 시 [호흡] 4, [크리티컬 피해량 증가] 1 (검계 2배)
    m = 2 if "검계" in R.assoc else 1

    def clash(won, rounds):
        if rounds and not won and not R.t.get(g):
            R.t[g] = 1   # 이번 턴 피격 (합 패배)
            R.me.add("Breath", 4 * m, 0)
            R.v["crit_up"] = (R.turn, m)

    def end(turn):
        if not R.t.get(g):
            R.me.add("참격 피해량 증가", m, nxt=True)

    def crit(s):
        c = R.v.get("crit_up")
        return 0.1 * c[1] if c and R.turn - c[0] <= 1 else 0.0
    return {"clash": clash, "end": end, "crit": crit}


@reg(9278)
def g9278(R, lv, g):   # 바스라진 목제 형구: 참격 적중 다음 턴 [방어 레벨 감소] 1 (스킬 2회), 빠르면 속도 차이당 기본 공격 +3% (최대 12%, 속박 대상 2배)
    def hit(s, i, head, crit, d):
        if at(s) == "참격" and R.k.get(g, 0) < 2:
            R.k[g] = R.k.get(g, 0) + 1
            R.raw("방어 레벨 감소", 1, nxt=True)

    def mods(s, o, turn):
        if basic(s):
            m = 2 if R.tg.get("속박") else 1
            o["dmg"] += min(0.12 * m, 0.03 * m * max(0, R.spd_diff()))
    return {"hit": hit, "mods": mods}


@reg(9279)
def g9279(R, lv, g):   # 민무늬 코등이: [호흡] 1당 참격 +1% (최대 15%)
    def mods(s, o, turn):
        if at(s) == "참격":
            o["dmg"] += min(0.15, R.me.get("Breath") / 100)
    return {"mods": mods}


@reg(9713, 9782)
def g9713(R, lv, g):   # 녹슨 칼자루 (참격 위력 1, 검계·흑운회 2)·낡은 칼자루 (색욕 위력 1, 검계·흑운회 2 + 참격 위력 1)
    big = "검계" in R.assoc or "흑운회" in R.assoc

    def start(turn):
        if g == 9713:
            R.me.add("참격 위력 증가", 2 if big else 1)
        else:
            R.t["lust"] = 2 if big else 1
            if big:
                R.me.add("참격 위력 증가", 1)

    def mods(s, o, turn):
        if g == 9782 and sin(s) == "색욕":
            o["final"] += R.t.get("lust", 0)
    return {"start": start, "mods": mods}


@reg(9791)
def g9791(R, lv, g):   # 그림자 삿갓 (흑수 - 묘): 다음 턴 [신속] 2, 빠르거나 일방 공격이면 (속도 차/3) x 10% 참격 (최대 30%)
    myo = "흑수 - 묘" in R.assoc   # 소속 조건은 턴 종료 [신속] 2 줄만 (2026-12-11 Gemini 대조: 기프트 전체를 흑수 - 묘만 받았다. 암약 9272 와 같은 오독)

    def end(turn):
        if myo:
            R.me.add("신속", 2, nxt=True)

    def mods(s, o, turn):
        if at(s) == "참격":
            o["dmg"] += min(0.3, 0.1 * (max(0, R.spd_diff()) // 3))
    return {"end": end, "mods": mods}


@reg(9821)
def g9821(R, lv, g):   # 마음을 닫는 붉은 천 (편성 1번): 다른 아군 일방 공격 적중마다 다음 턴 [공격 레벨 증가] 1 (턴 6, 보스전 일방 공격 2명꼴, 가정)
    out = {}
    if R.slot == 1:
        def end(turn):
            R.me.add("공격 레벨 증가", 2, nxt=True)
        out["end"] = end
    if R.ident.get("id") == 10613:
        # [홍원 군주 홍루 전용 효과] (편성 번호와 상관없이, 2026-12-11 Gemini 대조: 빠져 있었음): 기본 스킬 코인 위력 +1, 기본 위력 +2,
        # [모든 흑수의 주인] 3당 기본 스킬 최종 위력 +1 (최대 3), 이번 턴 흑수 소속 인격이 쓴 스킬 수만큼 다음 턴 공격 레벨 (최대 7):
        # 흑수 팀원은 턴마다 스킬 하나씩 (출전 흑수 인원, 자신 포함)
        hs = sum(v for a, v in R.ta.items() if a.startswith("흑수"))

        def mods(s, o, turn):
            if basic(s):
                if addc(s):
                    o["coin"] += 1
                o["base"] += 2
                o["final"] += min(3, R.me.get("모든 흑수의 주인") // 3)
            if turn:
                o["lvl"] += min(7, hs)
        out["mods"] = mods
    return out


@reg(9019)
def g9019(R, lv, g):   # 끈적거리는 진액: 관통·탐식 적중 [방어 레벨 감소] 2
    # [방어 레벨 감소]는 그 턴 동안 (VolatileBuff, 정적 데이터 maxStack 없음) 대상에게 남아 같은 턴 뒤에 치는 아군 모두가 받는다.
    # 2026-12-07 관통 기프트 점검: 자기 코인 적중 몫만 세던 것을, 이번 턴 나보다 먼저 친 팀원의 관통·탐식 적중 몫도 스킬 사용 때 건다.
    # 팀원 한 명 몫 = 적중 코인 MATE_HITS (2.3) x 그 팀원 기본 공격 스킬 중 관통·탐식 비율 (덱 속성 관통탐식몫, 장수 가중) x 2.
    # 먼저 친 팀원 수 = 시뮬의 "빠른 팀원" (sim 팀원 TEAM_N 명 중) 을 출전 팀원 수로 늘린 값. 단독 맥락은 팀원 몫 0
    import giftfx as GF
    mates = GF.TEAM_N - 1
    p = max(0.0, R.T.get("관통탐식몫", 0) - R.ia.get("관통탐식몫", 0)) / max(1, mates)

    def use(s):
        if p <= 0:
            return
        n_sim = R.me.state.get("빠른 팀원", 0) + R.me.state.get("느린 팀원", 0)
        x = 2 * GF.MATE_HITS * p * R.me.state.get("빠른 팀원", 0) * mates / max(1, n_sim)
        k = int(x) + (1 if R.rnd.random() < x - int(x) else 0)
        if k:
            R.raw("방어 레벨 감소", k)

    def hit(s, i, head, crit, d):
        if at(s) == "관통" or sin(s) == "탐식":
            R.raw("방어 레벨 감소", 2)
    return {"use": use, "hit": hit}


@reg(9143, 9210)
def g9143(R, lv, g):   # 목공용 대못 (관통 피해량)·연육 망치 (합 위력 증가, 타격 2개) (편성 4 / 4·5번): 그 유형 공격 스킬 2개 이상이면 턴 시작 1/2/2
    t = "관통" if g == 9143 else "타격"
    if R.slot not in ((4,), (4,), (4, 5))[lv] or n_type(R, t) < 2:
        return {}

    def start(turn):
        R.me.add("관통 피해량 증가" if g == 9143 else "합 위력 증가", (1, 2, 2)[lv])
    return {"start": start}


@reg(9144)
def g9144(R, lv, g):   # 축복이었던 (편성 6 / 5·6번): 관통 적중 다음 턴 [신속] 1, [관통 피해량 증가] 1 (턴 1/1/2회)
    if R.slot not in ((6,), (5, 6), (5, 6))[lv]:
        return {}

    def hit(s, i, head, crit, d):
        # 적중은 코인마다 (사용자 규칙): ++ 의 "인격 별로 턴 당 2회"는 한 스킬의 두 코인으로도 채운다 (2026-12-07, 전에는 스킬당 1회)
        if at(s) == "관통" and R.q(g, 2 if lv == 2 else 1):
            R.me.add("신속", 1, nxt=True)
            R.me.add("관통 피해량 증가", 1, nxt=True)
    return {"hit": hit}


def refill(R, g, n):
    """"[탄환]을 전부 소모하였다면 다음 턴 시작 시, [탄환] n 얻음 (인격 별로 전투당 1회)": 턴 시작 훅."""
    def start(turn):
        have = R.me.get("탄환")
        if have > 0:
            R.v[(g, "had")] = True
        elif R.v.get((g, "had")) and not R.v.get((g, "refill")):
            R.v[(g, "refill")] = True
            R.me.add("탄환", n)
    return start


@reg(9145)
def g9145(R, lv, g):   # 찢어진 밴돌리어: 관통 공격 합 +1 (+5/10%), [탄환] 소모 스킬 +(40/50/60 / 코인 수)%, 탄환을 다 쓰면 다음 턴 [탄환] 2 (전투당 1회)
    def mods(s, o, turn):
        if at(s) == "관통":
            o["clash"] += 1
            o["dmg"] += (0, 0.05, 0.1)[lv]
        if R.tag(s, "탄환"):
            o["dmg"] += (0.4, 0.5, 0.6)[lv] / nc(s)
    return {"mods": mods, "start": refill(R, g, 2)}


MARKS = ("결투 선포", "점혈", "집중 공격")   # 섕크 협회 인격이 대상에게 거는 표식 (시뮬 대상 장부 이름 "결투 선포 - 돈키호테" 등)


def own_mark(R):
    """대상이 이 인격이 건 결투 선포·점혈·집중 공격을 가졌는가 (인격 시뮬이라 대상의 표식은 모두 자기 것)."""
    return any(k.startswith(MARKS) and R.tg.get(k) for k in list(R.tg.st))


@reg(9198)
def g9198(R, lv, g):   # 증명의 깃털: 관통 기본 공격 합 승리 뒤 적중 다음 턴 [속박] 1 (인격 턴 1), 섕크 협회 다음 턴 [신속] 1, 표식 대상 [호흡] 위력 2/4/4
    shank = "섕크 협회" in R.assoc

    def clash(won, rounds):
        s = R.cur
        R.k[g] = bool(won and rounds)
        if won and rounds and s is not None and basic(s) and at(s) == "관통" and R.q(g, 1):
            R.raw("속박", 1, nxt=True)
            if shank and lv < 2:
                R.me.add("신속", 1, nxt=True)

    def hit(s, i, head, crit, d):
        # 2026-12-07 관통 기프트 점검: "섕크 협회 소속 인격이 각 자신이 부여하는 결투 선포, 점혈 또는 집중 공격을 보유한 적에게 기본 공격 스킬을 사용하여
        # 합 승리 후 적중 시, 호흡 위력 2/4/4 얻음 (인격 별로 턴 당 1/1/2회)" 가 빠져 있었음
        if shank and R.k.get(g) and basic(s) and own_mark(R) and R.q((g, "호흡"), 2 if lv == 2 else 1):
            R.me.add("Breath", (2, 4, 4)[lv], 0)
        if shank and lv == 2 and R.k.get(g) and basic(s) and at(s) == "관통" and R.q((g, "신속"), 2):   # ++ 신속 1 (인격 턴당 2회): 합 승리 후 적중마다 (2026-12-11)
            R.me.add("신속", 1, nxt=True)
    return {"clash": clash, "hit": hit}


@reg(9235)
def g9235(R, lv, g):   # 데스페라도: [탄환] 인격 편성 수 2 이상 [탄환] 스킬 다음 턴 [신속] 2, [공격 레벨 증가] 4. 5 이상 탄환 인격 합 +1, +10%, 탄환 스킬 +(100/코인 수)%. 8 이상 [데스페라도]
    f = R.formed("탄환")   # 편성 인원 포함: 덱 맥락은 실제 12명 (2026-12-11)
    if f < 2:
        return {}
    if not R.ia.get("탄환"):   # 탄환 인격이 아니어도 [데스페라도] 관통 피해(덱 전체 한 번)의 출전 몫은 받는다 (2026-12-11 Gemini 대조)
        if f < 8:
            return {}
        n_b = R.T.get("탄환", 0)

        def end0(turn):
            return min(30, 3 * n_b * 1.5) * f * R.share   # 탄환 인격 출전 수 x 평균 중첩 1.5 (가정)
        return {"end": end0}

    def mods(s, o, turn):
        if "탄환" in sdesc(s) and R.q(g, 1):
            R.me.add("신속", 2, nxt=True)
            R.me.add("공격 레벨 증가", 4, nxt=True)
        if R.tag(s, "탄환"):   # "이전 턴에 [탄환]을 소모하지 않았으면": 소모 스킬만 (2026-12-11: 얻기만 하는 스킬도 소모로 셌다)
            R.v[(g, "used")] = turn
        if f >= 5:
            o["clash"] += 1
            o["dmg"] += 0.1
            if "탄환" in sdesc(s):
                o["dmg"] += 1.0 / nc(s)
        if f >= 8 and basic(s):
            # [데스페라도] (턴 시작 1, 이전 턴에 [탄환]을 안 썼으면 1 더, 최대 2): 1당 합 위력 +1·기본 위력 +1, 2면 더하기 코인 +1 / 빼기 코인 −1
            k = R.v.get((g, "stack"), 1)
            o["clash"] += k
            o["base"] += k
            if k >= 2:
                pw(o, s, 1, max(1, nc(s) // 2) * nc(s))   # 빼기 코인은 앞면 절반만큼 덜 뺌 (구멍난 기억과 같은 셈)
    out = {"mods": mods}
    if f >= 5:
        st5 = refill(R, g, 4)   # [탄환]을 전부 소모했으면 다음 턴 시작 시 [탄환] 4 (전투당 1회)

        def start(turn):
            st5(turn)
            R.v[(g, "stack")] = 1 if (turn and R.v.get((g, "used")) == turn - 1) else 2 if turn else 1
            return 0.0
        out["start"] = start
    if f >= 8:
        def end(turn):
            # 전투 종료 시 무작위 적 1명에게 (아군 [데스페라도] 합 x 3, 최대 30) 관통 피해, (편성된 수 − 1) 번 반복: 덱 전체 한 번 -> 출전 몫.
            # 아군 [데스페라도] 합 = 출전한 탄환 인격 수 x 이 인격의 이번 턴 중첩 (팀원도 같다고 봄. 2026-12-11: 대기 포함 편성 수로 셌다). 시뮬 적은 보스 하나
            return min(30, 3 * R.T.get("탄환", 1) * R.v.get((g, "stack"), 1)) * f * R.share
        out["end"] = end
    return out


@reg(9293)
def g9293(R, lv, g):   # 정성껏 나눈 약재: [연] 스킬 피해량 +10% (+2% 씩, 최대 10% 더), [피해량 증가] 1 (최대 2), 새벽·쐐기 [공격 위력 증가] 1 (최대 2)
    if not R.ia.get("연"):
        return {}
    dw = "새벽 사무소" in R.assoc or "쐐기 사무소" in R.assoc

    def mods(s, o, turn):
        if "[연]" in sdesc(s):
            n = R.v[g] = min(5, R.v.get(g, 0) + 1)
            # [피해량 증가]·[공격 위력 증가]는 한 턴짜리 (VolatileBuff): [연] 스킬을 쓸 때마다 1 (한 턴에 [연] 스킬 둘이면 최대 2).
            # 2026-12-07 관통 기프트 점검: 전에는 쓴 횟수를 누적해 두 번째부터 +20%·최종 위력 +2 를 상시로 셈
            o["dmg"] += 0.1 + 0.02 * n + 0.1
            if dw:
                o["final"] += 1
    return {"mods": mods}


@reg(9300)
def g9300(R, lv, g):   # 부러진 창날: 관통 기본 크리티컬이면 [박힌 창날] (다른 대상의 관통 기본 크리티컬 피해 +15%, [연] +20%) -> 팀 몫
    def coin(s, i):
        if at(s) == "관통" and basic(s) and R.T.get("관통", 0) >= 2:
            # [박힌 창날] (KR_Bufs EmbeddedSpearhead): 크리티컬 피격 +15%, '연' 효과가 있는 스킬이면 +20% 더 (2026-12-07 [연] 몫 추가)
            return (0.15 + (0.2 if "[연]" in sdesc(s) else 0.0)) * min(1.0, R.me.get("Breath") * 0.05) * 0.5
        return 0.0
    return {"coin": coin}


@reg(9767)
def g9767(R, lv, g):   # 흑염 파이프 (편성 1번): 매 턴 [공격 위력 증가] 2, 방어 레벨 감소 대상이면 공격 전 [호흡] 5. 오만 관통 +(50/코인 수)%
    # 원문 머리 "[1번 편성 전용 효과]" 가 기프트 전체에 걸린다 (2026-12-07 관통 기프트 점검: 오만 관통 피해량 줄이 모든 편성 번호에 붙어 있었음)
    if R.slot != 1:
        return {}

    def mods(s, o, turn):
        o["final"] += 2
        if R.tg.get("방어 레벨 감소") and R.q(g, 1):
            R.me.add("Breath", 5, 0)
        if sin(s) == "오만" and at(s) == "관통":
            o["dmg"] += 0.5 / nc(s)
    return {"mods": mods}


@reg(9027)
def g9027(R, lv, g):   # 가장 낮은 별: 정신력 0 미만 아군 피해량 +10/15/25%
    def mods(s, o, turn):
        if R.me.sp < 0:
            o["dmg"] += (0.1, 0.15, 0.25)[lv]
    return {"mods": mods}


@reg(9148)
def g9148(R, lv, g):   # 동티 (편성 6 / 6 / 4·6번): 타격 합 승리 (+ 사용) 다음 턴 [신속] 1 (최대 2), ++ [타격 피해량 증가] 1. 피해를 못 준 턴은 [신속] 3, ++ 피해량 증가 2
    if R.slot not in ((6,), (6,), (4, 6))[lv]:
        return {}

    def mods(s, o, turn):
        if lv and at(s) == "타격":
            R.t[g] = 1
            R.me.add("신속", 1, nxt=True)
            if lv == 2:
                R.me.add("타격 피해량 증가", 1, nxt=True)

    def clash(won, rounds):
        if not lv and won and rounds and R.cur is not None and at(R.cur) == "타격":
            R.t[g] = 1
            R.me.add("신속", 1, nxt=True)

    def end(turn):
        # "턴 종료 시, 이번 턴에 적에게 피해를 주지 못했다면 효과가 강화되어 다음 턴에 [신속] 3 (++ [타격 피해량 증가] 2) 얻음" (2026-12-07 타격 점검):
        # 합에서 져 코인이 다 깨졌거나 패닉·흐트러짐으로 행동하지 못한 턴. 위에서 이미 받은 1 은 강화된 값으로 바뀌는 것이라 모자란 만큼만 더한다
        if not R.t.get("dealt_turn"):
            done = R.t.get(g, 0)
            R.me.add("신속", 3 - done, nxt=True)
            if lv == 2:
                R.me.add("타격 피해량 증가", 2 - done, nxt=True)
    return {"mods": mods, "clash": clash, "end": end}


@reg(9149)
def g9149(R, lv, g):   # 압박 붕대 (편성 5 / 5·6번): 타격 적중마다 3 (3~5, 5~7) 타격 피해
    if R.slot not in ((5,), (5, 6), (5, 6))[lv]:
        return {}

    # "3만큼 타격 피해를 추가로 입힘": 타격 피해라 대상의 타격 내성을 받는다고 본다 (2026-12-07 타격 점검, 가정). 시뮬의 적은 내성 보통 1.0,
    # 달의 기억은 물리 내성을 취약 1.5 로, 중지식 너클은 타격 내성 +0.3. 속성(죄악) 내성은 공격 스킬 피해에만 붙는다고 보고 넣지 않는다
    res = 1.0 + (0.5 if R.L(9083) is not None else 0.0) + (0.3 if R.L(9265) is not None else 0.0)

    def hit(s, i, head, crit, d):
        if at(s) == "타격":
            return 0.0, (3, 4, 6)[lv] * res
        return None
    return {"hit": hit}


@reg(9150)
def g9150(R, lv, g):   # 시간 굴레: 타격 스킬 보유 [공격 레벨 증가] 1/2/2 (++ [타격 피해량 증가] 1), 2개 이상 레벨 1/2/2·피해량 1/1/2, 빼기 타격 2개 이상 레벨 2/3/3·피해량 2/2/3
    nb = n_type(R, "타격")
    nsub = sum(1 for s in R.ident["skills"] if basic(s) and at(s) == "타격" and s["coins"] and not addc(s))

    def start(turn):
        if not nb:
            return
        if nsub >= 2:
            R.me.add("공격 레벨 증가", (2, 3, 3)[lv])
            R.me.add("타격 피해량 증가", (2, 2, 3)[lv])   # + 단계는 2 (2026-12-07 타격 점검: 전에는 3)
        elif nb >= 2:
            R.me.add("공격 레벨 증가", (1, 2, 2)[lv])
            R.me.add("타격 피해량 증가", (1, 1, 2)[lv])   # + 단계는 1 (전에는 2)
        else:
            R.me.add("공격 레벨 증가", (1, 2, 2)[lv])
            if lv == 2:
                R.me.add("타격 피해량 증가", 1)
    return {"start": start}


@reg(9203)
def g9203(R, lv, g):   # 차원지각변환체: 타격 스킬 1·2 레벨 +(코인 수 - 1, 최대 2) (버림 스킬: 코인 수, 최대 4). 버림을 쓴 다음 턴 [피해량 증가] 1, 레벨 +등급 (턴 절반, 가정)
    atk = [x for x in R.ident["skills"] if basic(x) and x.get("def_type") == "ATTACK"]
    t_share = n_type(R, "타격") / max(1, len({x.get("slot") for x in atk}))

    def mods(s, o, turn):
        if at(s) == "타격" and slot(s) in ("S1", "S2"):
            o["lvl"] += min(4, nc(s)) if re.search(r"버림", sdesc(s)) else min(2, nc(s) - 1)
        if R.ia.get("버림") and turn and R.rnd.random() < 0.5:
            o["dmg"] += 0.1
            o["lvl"] += 2
            if at(s) == "타격":   # "타격 유형 스킬을 버렸다면 타격 피해량 증가 1 추가": 버린 스킬이 타격일 확률 = 기본 공격 중 타격 비율 (2026-12-07)
                o["dmg"] += 0.1 * t_share
    return {"mods": mods}


@reg(9220)
def g9220(R, lv, g):   # 도둑맞은 해결사 잡지: 턴 시작 [타격 위력 증가] 1, 질투 완전 공명이면 [타격 피해량 증가] 1. 중지 4인 이상 첫 턴 적에게 [앙갚음 대상]
    p = R.resp("질투")

    def start(turn):
        R.me.add("타격 위력 증가", 1)
        if R.rnd.random() < p:
            R.me.add("타격 피해량 증가", 1)
        if turn == 0 and R.ta.get("중지", 0) >= 4:
            R.raw("앙갚음 대상", 1)
    return {"start": start}


@reg(9270)
def g9270(R, lv, g):   # 작. 형. 등장: 아군 피격 시 공격자 [출혈] 횟수 4, 피격 아군 [공격 레벨 증가] 3 (스킬당). 중지 기본 스킬 기본 위력 +1, +(30/60/90 / 코인 수)%
    nm = R.ta.get("중지", 0)
    # "전투 시작 시 반격 스킬을 장착한 아군이 이번 턴에 반격 스킬을 사용하지 못했으면, 턴 종료 시 다음 턴에 [더하기 코인 강화] 1, [빼기 코인 약화] 1":
    # 시뮬은 수비 스킬을 쓰지 않으므로 반격 수비 스킬을 가진 인격은 매 턴 받는다 (2026-12-07 타격 점검. giftfx.mods 가 두 버프를 읽음)
    # "반격 스킬을 장착한 아군" (영문 equipped a Counter Skill at Combat Start) = 그 턴 슬롯에 반격을 넣은 아군. 2026-12-11 Gemini 대조: 전에는 반격 수비 스킬을
    # 가진 인격이면 매 턴 받았다. 시뮬 인격은 매 턴 공격 스킬만 넣으므로 (giftfx.DEF_EQUIP) 없음
    counter = False

    def end(turn):
        R.raw("Laceration", 0, 4 * 3)   # 보스 스킬 세 개가 아군을 친다 (가정)
        if counter:
            R.me.add("더하기 코인 강화", 1, nxt=True)
            R.me.add("빼기 코인 약화", 1, nxt=True)

    def mods(s, o, turn):
        o["lvl"] += 3 * 0.4   # 이번 턴 공격 전에 피격당했을 확률 (가정)
        if "중지" in R.assoc and basic(s):
            o["base"] += 2 if nm >= 5 else 1
            o["dmg"] += (0.9 if nm >= 5 else 0.6 if nm >= 3 else 0.3) / nc(s)
    return {"end": end, "mods": mods}


@reg(9202)
def g9202(R, lv, g):   # 포켓 암기 노트: 짧은 케인 소드와 같은 장부(g9194, 자기 합 승리) 위에 팀원 몫 (위 @reg(9194, 9202) 를 이 함수가 덮어씀)
    """2026-12-07 타격 점검: [방어 레벨 감소]는 대상(보스 하나)에 걸리므로 다른 팀원이 타격 기본 공격으로 합을 이겨 건 감소도 이 인격이 받는다.
    전에는 이 인격이 직접 이긴 다음 턴에만 받아 타격이 아닌 인격은 0 이었다. "동일한 적에게 중첩 불가": 자기 몫과 팀 몫 중 큰 값 하나.
    다음 턴에 거는 팀원: 타격 스킬 2개 이상 인격(2), 디에치 협회 인격(모든 유형, 3). 팀원 한 명이 지난 턴 그렇게 이겼을 확률 Q (가정)."""
    out = dict(g9194(R, lv, g))
    Q = 0.5
    mine = "디에치 협회" in R.assoc
    mt = max(0, R.T.get("타격", 0) - (1 if R.ia.get("타격") else 0))
    md = max(0, R.ta.get("디에치 협회", 0) - (1 if mine else 0))
    p3, p2 = 1 - (1 - Q) ** md, 1 - (1 - Q) ** mt
    clash0 = out["clash"]

    def clash(won, rounds):
        before = R.qc.get(g, 0)
        clash0(won, rounds)
        if R.qc.get(g, 0) > before:   # 자기 몫이 다음 턴에 걸림
            R.v["own9202"] = (R.turn + 1, 3 if mine else 2)

    def start(turn):
        # 팀 몫은 기댓값으로 (난수를 쓰지 않아 다른 효과의 난수 흐름을 바꾸지 않음): E[max(자기 몫, 팀 몫)] − 자기 몫
        if not turn:
            return
        own = R.v.get("own9202", (None, 0))
        own = own[1] if own[0] == turn else 0
        ev = p3 * max(own, 3) + (1 - p3) * p2 * max(own, 2) + (1 - p3) * (1 - p2) * own
        if ev > own:
            R.raw("방어 레벨 감소", ev - own)
    out.update(clash=clash, start=start)
    return out


@reg(9786, 9792)
def g9786(R, lv, g):   # 강화 문신 - 중지·영속하는 인연 사슬 (중지 2인): 타격 합 +1 (기본 +1), 중지 코인 +1, [앙갚음 대상] 이면 +10/30%. 인연 사슬: 의리 사슬 + 중지 속도 +1
    if g == 9792 and R.ta.get("중지", 0) < 2:
        return {}
    mid = "중지" in R.assoc

    def mods(s, o, turn):
        if at(s) != "타격":
            return
        o["clash" if g == 9786 else "base"] += 1
        if mid:
            if addc(s):
                o["coin"] += 1
            if R.tg.get("앙갚음 대상"):
                o["dmg"] += 0.1 if g == 9786 else 0.3
    out = {"mods": mods}
    if g == 9792:
        chain = g9789(R, lv, 9789)

        def mods2(s, o, turn):
            mods(s, o, turn)
            chain["mods"](s, o, turn)

        def start(turn):
            if mid:
                R.me.state["속도"] = R.me.state.get("속도", 0) + 1
        out = {"mods": mods2, "start": start}
    return out


@reg(9789)
def g9789(R, lv, g):   # 의리 사슬: 같은 소속 인격이 피격되면 같은 소속 타격 +5% (최대 15%), 중지는 [공격 레벨 증가] 1, 타격 +10% (최대 3, 30%). 턴에 아군 피격 3회 x 소속 비율, 공격 전이 절반
    a = max(R.assoc, key=lambda z: R.ta.get(z, 0)) if R.assoc else None
    hits = 3 * R.ta.get(a, 0) / 7 * 0.5 if a else 0
    mid = "중지" in R.assoc

    def mods(s, o, turn):
        if not a or R.ta.get(a, 0) < 2:
            return
        if mid:
            o["lvl"] += min(3, hits)   # [공격 레벨 증가] 는 모든 스킬에 (2026-12-07 타격 점검: 전에는 타격 스킬만)
        if at(s) != "타격":
            return
        o["dmg"] += min(0.3, 0.1 * hits) if mid else min(0.15, 0.05 * hits)
    return {"mods": mods}


# ── 2026-12-10 패치 새 거울 던전 기프트 (12/11, 연심 저장소 게임 데이터로 넣음, 사람 확인 전) ──
skip("합 중 잃은 코인 수 (시뮬은 합에서 잃은 코인별 위력 보정을 따로 안 셈)", 9304)   # 아동용 가위


@reg(9303)
def g9303(R, lv, g):   # 역린: 매화첨 [편성 1번 전용]: 스테이지 첫 시작 [매화첨] 1, 잃은 체력 1%당 피해량 +1%. 홍원 군주 홍루가 1번이면 턴마다 [역린],
    # [역린] 인격이 맞은 턴 모든 아군 최종 위력 +2·피해량 +20%. 맞는 시점이 턴 중간이라 그 턴 공격의 절반만 받는다고 봄 (최종 위력 +1, 피해량 +10%).
    # 2026-12-11 Gemini 대조: [매화첨] 정의 (턴 시작 [공격 레벨 증가] 6, 가장 왼쪽 기본 공격 스킬 파괴 불가 코인, 버티기 발동 때 소멸)가 빠져 있었음
    # (버티기·보호막·[방어 레벨 감소] 6 은 시뮬 밖). 홍원 군주는 H사 5명 대신 편성에 홍원 군주 홍루(10613)가 있는가로 (1번에 둔다고 봄),
    # [역린] 보유 인격 자신의 "최종 위력 +1" 도 더함
    HONG = 10613
    rev = HONG in R.formed_ids()
    me1 = R.slot == 1

    def mods(s, o, turn):
        if me1:
            o["dmg"] += R.me.state.get("잃은 체력%", 0) / 100
            o["lvl"] += 6
            if R.ident.get("id") == HONG:
                o["final"] += 1
        if rev:
            o["final"] += 1
            o["dmg"] += 0.1

    def unb(s):   # [매화첨] 가장 왼쪽 기본 공격 스킬: 손패 왼쪽은 한 턴 처음 쓰는 스킬로 (가정)
        if me1 and basic(s) and s.get("def_type", "ATTACK") == "ATTACK" and not R.t.get("9303u"):
            R.t["9303u"] = 1
            return set(range(len(s["coins"])))
        return set()
    return {"mods": mods, "unb": unb}


@reg(9305)
def g9305(R, lv, g):   # 비어있는 검좌대: 편성 거미집 5명 이상이면 아군 참격 피해량 +20%, 거미집 인격 S1 합 위력 +1·S2 기본 위력 +1·
    # S3 코인 위력 +(3/코인 수, 최소 1). 같은 손가락 제자·아비 짝(S3 강화)과 거미집의 검 료슈 혼자 남음은 팀원 id 를 몰라 뺌
    on = R.ta.get("거미집", 0) + R.bench_assoc("거미집") >= 5   # "편성 인원을 기준으로 함" (출전 + 대기, 2026-12-11)
    own = on and "거미집" in R.assoc
    # 2026-12-11 Gemini 대조: 제자·아비 짝 효과를 편성 id 로 (giftsim info formed). 칭호 "거미집 <손가락> 제자/아비"
    tt = R.ident.get("title_kr") or ""
    m = re.match(r"거미집 (\S+) (제자|아비)", tt)
    pair = 0.0
    if own and m:
        want = "거미집 %s %s" % (m.group(1), "아비" if m.group(2) == "제자" else "제자")
        if any((owners_title(j) or "").startswith(want) for j in R.formed_ids()):
            pair = 1.0 if m.group(2) == "제자" else 2.0
    ryoshu = own and R.ident.get("id") == 10415

    def mods(s, o, turn):
        if not on:
            return
        if at(s) == "참격":
            o["dmg"] += 0.2
        if own and basic(s):
            if slot(s) == "S1":
                o["clash"] += 1
            elif slot(s) == "S2":
                o["base"] += 1
            elif slot(s) == "S3":
                pw(o, s, max(1, 3 // nc(s)), 3)   # "코인 위력 +(3/코인 수)": 빼기 코인 스킬은 기본 위력으로 (다른 기프트와 같은 규칙)
                if pair == 1.0:   # 제자: 같은 손가락 아비가 편성되어 있으면 스킬 3 최종 위력 +2, 피해량 +20%
                    o["final"] += 2
                    o["dmg"] += 0.2
                elif pair == 2.0:   # 아비: 같은 손가락 제자가 편성되어 있으면 스킬 3 피해량 +40%
                    o["dmg"] += 0.4

    def hit(s, i, head, crit, d):   # 거미집의 검 료슈 '공간참 - 잔'의 마지막 코인 적중 시 최종 피해량의 40% 참격 피해 (생존 아군 없음 조건은 시뮬 밖)
        if ryoshu and i == len(s["coins"]) - 1 and "공간참 - 잔" in (s.get("name_kr") or ""):
            return 0.4 * d, 0.0
        return None
    return {"mods": mods, "hit": hit}


@reg(9306)
def g9306(R, lv, g):   # 순환식무작위보상장치: 턴 시작 (턴 수 + 층 수)만큼 [순환] (최대 15회), 하나마다 무작위 죄악 피해량 +10%.
    # 층 수는 3(가정), 일곱 죄악에 고르게 퍼진다고 보고 죄악당 (누적 순환 / 7) x 10%: 첫 턴 4, 둘째 9, 셋째부터 15
    FLOOR = 3

    def mods(s, o, turn):
        n = min(15, sum(k + 1 + FLOOR for k in range(turn + 1)))
        o["dmg"] += n / 7 * 0.1
    return {"mods": mods}


@reg(9307)
def g9307(R, lv, g):   # 분홍 꽃잎을 휘날리던 환상체의 알: 편성 1번이 적중하면 대상에게 [분홍빛 꽃의 잔향] (턴당 1회, 대상에 없을 때),
    # 그 대상에게 1번의 기본 공격 최종 위력 +1·피해량 +10%. 보스 하나라 첫 적중 뒤로는 계속 걸려 있다고 봄 (첫 턴은 절반).
    # 잔향 대상이 받는 침잠·진동 폭발 피해 증가(키워드 정의)와 처치 시 탐식 피해는 시뮬 밖
    def mods(s, o, turn):
        if R.slot == 1 and basic(s):
            k = 0.5 if turn == 0 else 1.0
            o["final"] += 1 * k
            o["dmg"] += 0.1 * k
    return {"mods": mods}


# ── 2026-12-10 패치 '절차탁춘 BokGak'(복각 테마팩) 전용 9308~9312, 하드 전용 9313 (12/11, 연심 저장소 게임 데이터로 넣음, 사람 확인 전) ──
def s3_like(R):
    """스킬 3 과 그 강화 스킬 ("강화 스킬 포함"): S3 설명의 '‘X’로 발동됨' 이 가리키는 추가 스킬 (이름 뒤 [한자] 는 뗀다)."""
    if "s3" not in R.v:
        s3 = [s for s in R.ident["skills"] if slot(s) == "S3"]
        txt = " ".join(s.get("desc_kr") or "" for s in s3)
        ids = {s["id"] for s in s3}
        for e in R.ident.get("extra_skills", []):
            nm = re.split(r"\s*\[", e.get("name_kr") or "")[0].strip()
            if nm and "‘" + nm in txt:
                ids.add(e["id"])
        R.v["s3"] = ids
    return R.v["s3"]


def leader(R):
    """'필두 소속' 인격: 데이터에 '필두' 소속이 없어 인격 이름에 '필두'가 든 흑수 인격 (흑수 - 오·유·묘·사 필두 넷, 가정)."""
    return "필두" in (R.ident.get("title_kr") or "") and any(a.startswith("흑수") for a in R.assoc)


def crit_up_next(R, key, n):
    """다음 턴 [크리티컬 피해량 증가] n (정의: 한 턴 동안 크리티컬 피해량 수치당 +10%). 같은 턴에 여러 번이면 더한다."""
    t, v = R.v.get(key, (None, 0))
    R.v[key] = (R.turn + 1, (v if t == R.turn + 1 else 0) + n)


def crit_up_now(R, key):
    t, v = R.v.get(key, (None, 0))
    return 0.1 * v if t == R.turn else 0.0


@reg(9308)
def g9308(R, lv, g):   # 용 문양 놀이패: 메인 타겟보다 빠르면 속도 차이당 피해량 +10% (최대 30%).
    # H사 전용: H사 5명 이상(출전)이면 스킬 3(강화 포함) 피해량 +(50/코인 수)%, 오만 스킬이면 +20% 더.
    # 흑수 전용: 필두 인격 기본 스킬 코인 위력 +1. '[몰아침]만큼 기본 위력' 은 [몰아침]을 홍원 군주 홍루(팀원)가 주므로 뺌 (팀원 id 모름)
    h = "H사" in R.assoc and R.ta.get("H사", 0) >= 5
    lead = leader(R)

    def mods(s, o, turn):
        d = R.spd_diff()
        if d > 0:
            o["dmg"] += min(0.3, 0.1 * d)
        if h and s["id"] in s3_like(R):
            o["dmg"] += 0.5 / nc(s) + (0.2 if sin(s) == "오만" else 0.0)
        if lead and basic(s):
            o["coin"] += 1
    return {"mods": mods}


@reg(9309)
def g9309(R, lv, g):   # 붉은 부채: 부정적인 효과 6개 이상인 적에게 피해량 +20% (대상 상태 수 + 팀원이 건 다른 효과, sim '@부정 효과').
    # 가주 후보 이스마엘 전용: 그 적에게 기본 스킬 최종 위력 +(8/코인 수) (최소 1), '적춘' 공격 시작 전 대상 [파열] 20 이상이면 마지막 코인 적중 때
    # 그 코인 피해만큼 질투 피해. [시[始]] 2배·[대[待]]·'적격 - 시[始]' 먼저 쓰기는 팀원 일방 공격 수와 스크립트(m10812) 장부가 필요해 뺌, 흐트러짐 풀기는 방어
    own = R.owns(g)
    JC = 1081203   # 적춘

    def mods(s, o, turn):
        if R.tg.get("@부정 효과") >= 6:
            o["dmg"] += 0.2
            if own and basic(s):
                o["final"] += max(1, 8 // nc(s))

    def use(s):
        if own and s["id"] == JC:
            R.t["jc"] = R.tg.get("Burst") >= 20

    def hit(s, i, head, crit, d):
        if own and s["id"] == JC and i == nc(s) - 1 and R.t.get("jc"):
            return d, 0.0
        return None
    return {"mods": mods, "use": use, "hit": hit}


@reg(9310)
def g9310(R, lv, g):   # 검은 면갑: 흐트러졌을 때 물리 내성 0.5·H사 회복은 방어라 뺌.
    # 흑수 - 오 필두 이상 전용: 턴 시작 [적진 주파] 3 (최댓값 5, 스크립트 m10114 장부), 대상보다 빠르면 '선봉주파'·'흑풍마각월참' 코인 위력 +2
    if not R.owns(g):
        return {}
    names = ("선봉주파", "흑풍마각월참")

    def start(turn):
        n = min(3, 5 - R.me.get("적진 주파"))
        if n > 0:
            R.me.add("적진 주파", n)

    def mods(s, o, turn):
        if R.spd_diff() > 0 and (s.get("name_kr") or "").startswith(names):
            o["coin"] += 2
    return {"start": start, "mods": mods}


PS_GIFT = {1091203, 1121203, 1051603, 1051605}   # 흑수 - 사 로쟈 '절명사난', 그레고르 '절사완철', 뫼르소 '절사교살'·'패사절명사난'
PS_LEDGER = {11212, 10516}   # [주살【독】] 값을 스크립트 장부로 정하는 인격 (기프트가 준 표식은 장부가 받아 감, '주살【독】 부여' 상태)


@reg(9311)
def g9311(R, lv, g):   # 뱀 비늘 목도리: 공격 종료 때 대상에 주살 표식이 있으면 (턴당 2회) 대상 [파열] 횟수 +3, 자신 [호흡] 5·횟수 +2.
    # [주살【독】] 0 때의 (파열 위력) 피해(스크립트 m10516·m11212 가 '주살【독】 파열 피해'에 쌓음)만큼 질투 피해 더 (해석 가정).
    # 흑수 - 사 전용: 턴 시작 [사완]당 [크리티컬 피해량 증가] 1, 위 네 스킬 사용 때 메인 타겟에게 [주살【독】], [주살【독】] 대상에게 스킬 3 (강화 포함)
    # 최종 위력 +(5/코인 수) (최소 1). 팀원(흑수 - 묘)이 건 [주살【신속】]은 이 인격 시뮬 대상에 없어서 셈하지 않음
    snake = "흑수 - 사" in R.assoc

    def has_mark():
        return any(k.startswith("주살") for k, v in R.tg.st.items() if v and (v[0] or v[1]))

    def start(turn):
        if snake:
            R.v[(g, "cd")] = (turn, R.me.get("사완"))

    def use(s):
        if snake and s["id"] in PS_GIFT:
            if R.ident.get("id") in PS_LEDGER:
                R.me.state["주살【독】 부여"] = 1
            elif not R.tg.get("주살【독】"):
                R.tg.st["주살【독】"] = [5, 1]

    def mods(s, o, turn):
        if snake and s["id"] in s3_like(R) and (R.tg.get("주살【독】") or (s["id"] in PS_GIFT)):
            o["final"] += max(1, 5 // nc(s))

    def crit(s):
        return crit_up_now(R, (g, "cd"))

    def aend(s):
        if has_mark() and R.q(g, 2):
            R.raw("Burst", 0, 3)
            R.me.add("Breath", 5, 2)
        return 0.0

    def end(turn):
        tot = R.me.state.get("주살【독】 파열 피해", 0.0)
        d, R.v[(g, "bp")] = tot - R.v.get((g, "bp"), 0.0), tot
        return d
    return {"start": start, "use": use, "mods": mods, "crit": crit, "aend": aend, "end": end}


@reg(9312)
def g9312(R, lv, g):   # 맑은 술병: [호흡] 획득 공격 스킬이 있는 인격이 크리티컬 적중하면 다음 턴 [크리티컬 피해량 증가] 1 (파열 스킬이면 2, 턴당 1회).
    # 취수야객 싱클레어 전용: 첫 등장 때 [정신 각성[취기]] 1, [파열] 15 이상인 적에게 기본 공격 스킬 최종 위력 +(8/코인 수) (최소 1).
    # [한 모금(眞)] 4 이상 받는 피해 -20% 는 방어
    breath = bool(R.ia.get("호흡획득"))
    own = R.owns(g)

    def start(turn):
        if own and turn == 0 and not R.me.get("정신 각성[취기]"):
            R.me.st["정신 각성[취기]"] = [1, 0]

    def hit(s, i, head, crit, d):
        if breath and crit and R.q(g, 1):
            crit_up_next(R, (g, "cd"), 2 if R.tag(s, "파열") else 1)
        return None

    def crit(s):
        return crit_up_now(R, (g, "cd"))

    def mods(s, o, turn):
        if own and basic(s) and R.tg.get("Burst") >= 15:
            o["final"] += max(1, 8 // nc(s))
    out = {"hit": hit, "crit": crit, "mods": mods}
    if own:
        out["start"] = start
    return out


@reg(9313)
def g9313(R, lv, g):   # 세븐 협회 뱃지 (하드 전용): 합 시작 때 적 [파열] 40/60/80 이상이면 그 적 합 위력 -1/2/3.
    # 세븐 협회 전용: 대신 20/30/40 이상 -3/4/5, 출전 세븐 협회 2/3/4명 이상이면 기본 공격 스킬에 2: 내성 취약인 적에게 피해량 +70%
    # (시뮬 적 내성은 보통, 달의 기억이 있으면 취약), 3: 대상 [파열] 7 이상 최종 위력 +2, 4: [파열] 횟수 7 이상 코인 위력 +2
    seven = "세븐 협회" in R.assoc
    n7 = R.ta.get("세븐 협회", 0) if seven else 0
    steps = ((20, 3), (30, 4), (40, 5)) if seven else ((40, 1), (60, 2), (80, 3))

    def mods(s, o, turn):
        b = R.tg.get("Burst")
        o["clash"] += max([v for t, v in steps if b >= t] or [0])
        if n7 >= 2 and basic(s):
            if R.res > 0:
                o["dmg"] += 0.7
            if n7 >= 3 and b >= 7:
                o["final"] += 2
            if n7 >= 4 and R.tg.get("Burst", True) >= 7:
                o["coin"] += 2
    return {"mods": mods}
