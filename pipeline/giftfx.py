"""거울 던전 기프트 효과를 전투 시뮬레이터(sim.py) 안에서 돌린다 (2026-12-04 사용자 "인격, 조합별로 기프트 영향을 판정해서 점수, 평균딜, 최종딜").

GiftRun 하나 = 인격 하나가 덱 하나에서 그 덱의 기프트 묶음(giftval.py)을 들고 싸우는 경우.
기프트마다 효과는 인격(스킬 속성·코인 수·키워드·죄악), 덱(T: 팀원 속성 합, 소속 인원), 편성 순서(1번·2번 전용)로 달라진다.
sim.run_identity(..., gifts=GiftRun) 가 아래 자리에서 부른다:
  begin(me, tg, rnd)        시행 시작: 자원 상한, 대상 상태 부여 가로채기 (스킬 효과로 거는 출혈·파열·화상에 붙는 기프트)
  turn_start(turn)          턴 시작: 상태 공급(폭우·쾌감·목화 …), 속도, 다음 턴 버프. 돌려준 값은 키워드 피해
  skill_use(s)              스킬 사용 시점 (부여 가로채기가 어느 스킬인지 알게)
  mods(s, turn, spent)      스킬 위력·레벨·피해량 (coin/final/base/clash/dmg/lvl)
  after_clash(won, rounds)  합이 끝난 뒤
  static(s, crit), crit_force(s), coin_dmg(s, i)   정적 배율(내성·치명타), 치명타 고정, 코인별 피해량 %
  coin_hit(s, i, head, crit, d)  코인 적중 뒤 (직접 피해, 키워드 피해)
  attack_end(s)             공격 종료 (키워드 피해)
  on_tburst()               진동 폭발이 일어남
  on_amp()                  대상이 [진폭 변환]·[진폭 얽힘] 됨 (스킬 효과로 거는 것: sim 의 표식 줄, 기프트가 거는 것: 그 기프트가 부름)
  take_tb()                 턴 종료에 sim 이 가져가는 기프트 진동 폭발의 흐트러짐 손상 (진동 위력, 보스 흐트러짐 문턱을 올림)
  boss_turn(B, turn)        턴 시작 보스 흐트러짐 판정 뒤: 기프트의 강제 흐트러짐·흐트러짐 구간 추가 (연성진동)
  turn_end(turn)            턴 종료, 화상 발동 전 (키워드 피해)
  on_burn(pot)              대상 [화상] 발동 (추가 피해)
덱 전체에 한 번 일어나는 기프트 피해(턴 종료 탐식 피해, 턴 종료 진동 폭발 등)는 출전 인원 몫(1/7)만 그 인격 피해로 센다.
턴 종료 [화상] 발동(과 달궈진 놋쇠 추가 피해)은 화상을 거는 사람 수(자신 + 화상 팀원)로 나눈 몫만 센다 (burn_w, 기프트 없음 비교에도 같게).
보스 체력 비율 고정 피해(카르밀라, 특별 계약)는 시뮬 밖에서 hp_frac 로 (giftsim.py).
방어·회복·보호막·코스트·E.G.O 자원 효과는 넣지 않는다 (notes).
2026-12-04 사용자 "아직 전체를 조사한건 아닐텐데": 나머지 기프트는 giftreg.py 장부 (REG 훅, SKIP 사유). 여기 ENCODED 에 없는 기프트는
GiftRun 이 장부의 훅을 같은 자리에서 부른다 (self.H). 현재 등장 기프트는 모두 ENCODED, REG, SKIP 중 하나 (coverage()).
"""
import json
import math
import re
from collections import defaultdict

import giftreg as GR
import mech as MX
from giftval import BL, CH, CHRE, HAND, SPECIAL_ST, ident_attr, sdesc
from synergy import resonance_prob

ST = {"화상": "Combustion", "진동": "Vibration", "파열": "Burst", "침잠": "Sinking", "출혈": "Laceration"}
# 특수 상태: 기프트 원문 "[화상] 위력, 횟수 또는 특수 화상을 부여하는 스킬"의 특수 화상 (giftval.SPECIAL_ST, 정의문 "- 특수 화상": [흑염]).
# 2026-12-07 화상 기프트 점검: 흑염만 거는 스킬(마탄 오티스 S3)이 화상 스킬 조건 기프트를 못 받았다
SPECIAL = SPECIAL_ST
TEAM_N = 7
# "대기 인원 포함" 조건용: giftsim 이 덱 맥락 T 에 편성 12명(출전 7 + 대기 5) 속성 수를 이 머리를 붙여 넣는다 (GiftRun.formed)
FORMED = "편성:"
# 2026-12-04 사용자 "거울던전에서 상태가 99가 되어도 그 대미지는 주된 대미지가 아니야 / 오히려 기프트를 이용해서 딜을 넣는게 더 유용할테지":
# 대상은 하나라, 맞을 때 줄어드는 [파열]·[침잠] 횟수와 적 코인마다 줄어드는 [출혈] 횟수는 출전 7명이 같이 줄인다.
# 인격 시뮬은 자기 타격만 세서, 기프트가 대상에 한 번 건 상태(턴 시작 쾌감 파열 등)를 7명이 각자 다 쓰는 셈이 되어
# 그 키워드를 거는 인원이 없는 덱도 기프트만으로 상태가 99까지 쌓였다. 그래서 다른 팀원의 소모를 이 인격 시뮬에서도 줄인다:
# 그 상태의 팀 공급이 이 시뮬에 들어 있으면(giftsim supply) 거는 팀원의 소모는 순공급에 이미 들어 있으니 거지 않는 팀원 몫만,
# 공급이 없으면 팀원 6명 몫 전부. 팀원 한 명이 턴마다 줄이는 양: 적중 코인 MATE_HITS (기프트 없음 시뮬 평균 2.3),
# 적 코인 출혈 발동 MATE_BLEED (보스 한 슬롯 코인 3, 가정). 이 인격이 팀원 중 몇 번째로 치는지는 턴마다 무작위
# (앞 팀원 몫은 이 인격 스킬 사용 전, 나머지는 턴 종료 효과 전).
MATE_HITS = 2.3
# 한 턴에 팀이 조작 패널에 장착(슬롯에 넣음)한 수비·반격 스킬 수 (앙갚음 장부 : 번외, 작. 형. 등장의 '장착'): 시뮬 인격은 매 턴 공격 스킬만 쓴다
DEF_EQUIP = 0
# 자신에게 걸린 부정 효과로 세는 것 (튿어진 소매 기술해방연합): 다섯 상태와 공용 디버프
NEG_SELF = ("Combustion", "Laceration", "Vibration", "Burst", "Sinking", "취약", "속박", "마비", "공격 위력 감소", "공격 레벨 감소", "방어 레벨 감소", "피해량 감소")
MATE_BLEED = 3
SHARED = {"Burst": (("파열부여", "파열"), MATE_HITS), "Sinking": (("침잠부여", "침잠부여2"), MATE_HITS), "Laceration": (("출혈부여",), MATE_BLEED)}
# 효과를 넣은 기프트 (묶음에 이 밖의 기프트가 들면 giftsim 이 이름을 알린다)
ENCODED = {9083, 9800, 9256, 9228, 9257, 9258, 9259, 9055, 9060, 9230, 9082, 9036, 9251, 9050, 9042, 9045, 9075, 9267, 9065, 9033, 9120, 9070,
           9009, 9828, 9829, 9296, 9171, 9731, 9211, 9740, 9704, 9084, 9728, 9253, 9827, 9059, 9069, 9024, 9778, 9067, 9741, 9048, 9204, 9283,
           9286, 9023, 9200, 9729, 9783, 9717, 9785, 9098, 9199, 9081, 9246, 9252, 9416, 9196, 9719, 9720, 9711}
COVERED = ENCODED | set(GR.REG)   # 시뮬에 효과가 있는 기프트
SKIP = GR.SKIP                    # 시뮬 밖 (사유)


BLEED_POT = r"\[?출혈\]?\s*(?:위력\s*(?:을|를)?\s*)?\d+\s*(?:을|를)?\s*(?:부여|증가)|\[?출혈\]?\s*위력[^\n.]{0,12}(?:부여|증가|얻)"
BURN_POT = r"\[화상\]\s*(?:위력\s*(?:을|를)?\s*)?\d+\s*(?:을|를)?\s*(?:추가로\s*)?(?:부여|증가)|\[화상\]\s*위력[^\n.]{0,12}(?:부여|증가)"
BURN_CNT = r"\[화상\][^\n.\[]{0,10}횟수\s*(?:\+\s*)?\d+\s*(?:을|를)?\s*(?:추가로\s*)?(?:부여|증가)"
# [못] (특수 출혈, 정의: 턴 시작 시 출혈 1, 출혈 횟수 +수치. 턴 종료 시 수치 절반, 버림)을 다루는 기프트: 이 중 하나라도 들면 대상 [못]을 정의대로 굴린다
NAIL_GIFTS = (9252, 9275, 9413, 9416)


def coverage(ids):
    """ids 중 ENCODED·REG·SKIP 어디에도 없는 기프트 (빠짐)."""
    return sorted(set(ids) - COVERED - set(SKIP))


def skill_tags(s):
    """스킬 하나가 거는·얻는·쓰는 것 (기프트 조건용)."""
    d, kk = sdesc(s), set(s.get("keywords_kr") or [])
    bk = [(b["keyword"], b["side"]) for b in s.get("buffs", [])]
    t = set()
    for kr, en in ST.items():
        if any((k.startswith(en) or k in SPECIAL.get(kr, ())) and sd in ("enemy", "other") for k, sd in bk) \
                or (kr in kk and re.search(kr + r"\W{0,3}[^\n.]{0,12}(부여|증가)", d)):
            t.add(kr)
    # "[화상] 위력 또는 특수 화상을 부여하는 스킬"·"[화상] 횟수를 부여하는 스킬" (2026-12-11 Gemini 대조: 작열우모·일점타격논리회로·점화 장갑·
    # 재점화 플러그가 화상 스킬 전부나 설명문 어디든 '화상 횟수'(조건·감소 포함)로 봤다. 출혈위력·침잠위력 태그와 같은 꼴)
    if "화상" in t:
        bb = [b for b in s.get("buffs", []) if b["side"] in ("enemy", "other")]
        if any((b["keyword"] == "Combustion" and b.get("potency")) or b["keyword"] in SPECIAL.get("화상", ()) for b in bb) \
                or re.search(BURN_POT, d):
            t.add("화상위력")
        if any(b["keyword"] == "Combustion" and b.get("count") for b in bb) or re.search(BURN_CNT, d):
            t.add("화상횟수")
    if any(k in BL and sd == "enemy" for k, sd in bk):
        t.add("출혈")
    # "[출혈] 위력 또는 특수 출혈을 부여하는 스킬" (횟수만 거는 스킬은 아님): 특수 출혈 키워드, 또는 설명문 "[출혈] N 부여"·"[출혈] 위력"
    # (2026-12-07 출혈 기프트 점검: 상처붙이 조건)
    if any(k in BL and k != "Laceration" and sd == "enemy" for k, sd in bk) or re.search(BLEED_POT, d):
        t.add("출혈위력")
    if any(k in CH and sd in ("self", "ally") for k, sd in bk):
        t.add("충전획득")
    if re.search(CHRE, d):
        t.add("충전소모")
    if any(k == "Breath" for k, _ in bk) or re.search(r"호흡[^\n.]{0,20}(얻|증가|부여)", d):
        t.add("호흡")
    if re.search(r"탄환[^\n.]{0,12}소모|소모[^\n.]{0,6}탄환", d):
        t.add("탄환")
    if re.search(r"진동\W{0,2}\s?폭발", d):
        t.add("진동폭발")
    # "[침잠] 위력 또는 특수 침잠을 부여하는 스킬" (가시밭길·덮칠 파도): 횟수만 거는 스킬은 빠진다 (2026-12-07 침잠 기프트 점검)
    if "침잠" in t and (any(b["keyword"].startswith("Sinking") and b["side"] in ("enemy", "other") and (b.get("potency") or b["keyword"] != "Sinking")
                             for b in s.get("buffs", []))
                        or re.search(r"\[침잠\]\s*(?:위력\s*)?\d+\s*(?:을|를)?\s*(?:추가로\s*)?부여|\[침잠\]\s*위력[^\n.]{0,12}(?:부여|증가)|\[[^\]]*침잠[^\]]*\]\s*\d*\s*부여", d)):
        t.add("침잠위력")
    return t


def per_coin(n, coins):
    return max(1, n // max(1, coins))


class GiftRun:
    def __init__(self, ident, bundle, T, slot=None, team_n=TEAM_N, team_assoc=None, info=None):
        """bundle: [(기프트 id, 단계 0/1/2)], T: 덱 속성 합 (giftval.Bundler.deck_attr), slot: 편성 순서 (1부터, 1·2번 전용 효과).
        team_assoc: 출전 인원의 소속 -> 인원 수. info: 덱 맥락 사실 (fixer_last: 편성 순서가 가장 느린 해결사)."""
        self.ident = ident
        self.ia = ident_attr(ident)
        self._res = {}   # 공명 확률 캐시 (resp): T 는 GiftRun 하나 동안 그대로
        self.assoc = set(ident.get("associations_kr") or [])
        self.name = (ident.get("title_kr") or "") + " " + (ident.get("sinner_kr") or "")
        self.T = T
        self.ta = team_assoc or {}
        self.lv = {g: l for g, l in bundle}
        # 본국검보 "검계 소속 인격을 제외한 편성 순서가 가장 빠른 S사 소속 인격 1인을 검계 소속으로 취급하고, 매 턴 [본국검 - 격법 전수] 부여"
        # (2026-12-07 참격 기프트 점검: 빠져 있었음). 검계 인원 조건(3인 이상)과 검계 전용 효과 모두. S사 인격은 지금 S사 추노꾼 홍루 하나뿐이라
        # 출전 S사가 있으면 그 한 명으로 본다 (S사 인격이 둘 이상 나오면 편성 순서로 한 명만 골라야 함). 격법 전수는 giftreg g9716 이 bonguk_s 로
        self.bonguk_s = False
        if 9280 in self.lv and self.ta.get("S사", 0) >= 1:
            self.ta = dict(self.ta)
            self.ta["검계"] = self.ta.get("검계", 0) + 1
            if "S사" in self.assoc and "검계" not in self.assoc:
                self.assoc.add("검계")
                self.bonguk_s = True
        self.slot = slot
        self.share = 1.0 / team_n
        # 턴 종료 [화상] 발동은 대상 하나에 한 번이라, 화상을 같이 거는 팀원이 있으면 그 수로 나눈 몫만 이 인격 피해로 (giftsim 이 정함)
        self.burn_w = 1.0
        # 충전 기프트가 읽고 쓰는 자원 (2026-12-07 충전 기프트 점검): [보존]·[맥동]·[생체 재료]·[표류 관성]·[사랑/증오] 처럼
        # "충전 위력 및 횟수를 증가, 감소시키는 효과를 동일하게 적용받음" 특수 충전을 쓰는 인격은 그 자원 (sim 이 set_charge 로 알림).
        # 기프트 원문은 "특수 충전을 포함" 이라 공급·조건·소모 셈 모두 그 자원으로 한다
        self.CH = "Charge"
        self.card_next = None   # 다음 턴 스킬 목록에 더할 스킬 슬롯 (제 5종 영구기관: "S3")
        self.drop_low = False   # 턴 종료에 손에 남은 가장 낮은 스킬 1개 버림 (캐스크 스피리츠)
        # 기쁜 봉제인형 "모든 스킬이 빼기 코인인 아군의 경우에는 턴 시작 시 [마비] 5 얻음": 코인 5개 값 0 (빼기 코인은 앞면이어도 위력이 안 깎임)
        # 슬픈 봉제인형 9711 도 같은 줄 "모든 스킬이 빼기 코인 스킬인 아군의 경우에는 턴 시작 시 [마비] 3 얻음" (2026-12-11 Gemini 대조: 빠져 있었음).
        # [마비] 정의 "한 턴 동안 수치만큼 코인 위력이 0으로 고정": 코인 수가 수치보다 많으면 그 비율만큼 (평균)
        all_sub = bool(ident["skills"] and all(c["op"] != "ADD" for s in ident["skills"] for c in s.get("coins", [])))
        self.para_sub = max((5 if self.lv.get(9765) is not None else 0), (3 if self.lv.get(9711) is not None else 0)) if all_sub else 0
        self.cho = None         # [초아광축전] 수치 (begin 에서)
        self.tla_lvl = 0        # 튿어진 소매 기술해방연합 턴 시작 [공격 레벨 증가] (turn_start 에서)
        self.sup = None       # 이 시뮬에 들어간 팀 키워드 공급 (giftsim): SHARED 소모를 누구 몫까지 셀지
        self.mate_cut = {}
        self.mate_pre = False
        self.tags = {s["id"]: skill_tags(s) for s in ident["skills"] + ident.get("extra_skills", [])}
        # 메커니즘 스크립트가 더하는 스킬 태그 (mech GIFT_TAGS): 패시브가 스킬을 "…하는 스킬로 취급"하는 것 (2026-12-11 르누아르 브랜드 매니저 돈키호테:
        # "[약속된 못]을 부여하는 스킬이 [충전] 횟수를 소모하는 스킬로 취급됨" -> S2·S3 충전소모)
        for sid, extra in (getattr(MX.get(ident.get("id")), "GIFT_TAGS", None) or {}).items():
            if sid in self.tags:
                self.tags[sid] = set(self.tags[sid]) | set(extra)
        self.has_add = any(c["op"] == "ADD" for s in ident["skills"] for c in s.get("coins", []))
        self.sins = {s.get("sin_kr") for s in ident["skills"] if s.get("def_type") == "ATTACK"}
        atk = [s for s in ident["skills"] if s.get("def_type") == "ATTACK" and s.get("deck_count", 0) > 0]
        self.all_type = {t for t in ("참격", "관통", "타격") if atk and all(s.get("atk_type_kr") == t for s in atk)}
        # 달의 기억: 물리·속성 내성이 모두 취약(x1.5). 정적 배율에 (1.5 − 1) 씩 더한다 (위키 Damage Formula: 내성 몫과 치명타 몫은 더하기).
        # 시뮬의 적은 내성 보통(0)으로 본다
        self.res = 1.0 if self.L(9083) is not None else 0.0
        self.mult = 1 + self.res   # 치명타 아닐 때 직접 피해 배율 (다른 기프트 피해 환산용)
        self.hp_frac = 0.0
        self.unb = set()   # 지금 스킬의 파괴 불가 코인 번호 (sim 이 넣음)
        if self.L(9036) is not None:   # 카르밀라: 집중 전투가 아닌 전투 입장 시 최대 체력 20/25/30% (거울 던전 전투의 절반을 그런 전투로, 가정)
            self.hp_frac += (0.2, 0.25, 0.3)[self.L(9036)] * 0.5
        if self.L(9067) is not None:   # 특별 계약: 전투당 첫 흐트러짐에 최대 체력 33% (전투마다 한 번 흐트러뜨린다고, 가정)
            self.hp_frac += 0.33
        self.on = {}
        for g, need in ((9171, ("파열부여", "파열")), (9731, ("진동부여",)), (9728, ("진동부여",)), (9729, ("진동부여",)),
                        (9740, ("충전획득",)), (9741, ("충전획득",)), (9098, ("호흡획득",))):
            if self.L(g) is not None:   # "…을 보유한 인격이 5인 이상이면 발동"
                self.on[g] = max(T.get(k, 0) for k in need) >= 5
        for g, a in ((9783, "흑운회"), (9717, "흑운회"), (9785, "흑운회"), (9719, "검계"), (9720, "검계"), (9283, "엄지"), (9829, "중지")):
            if self.L(g) is not None:   # "… 소속 인격이 3인 이상일 때 발동 (출격 인원 기준)"
                self.on[g] = self.ta.get(a, 0) >= 3
        if self.L(9211) is not None:   # 먹장구름 6인·10인: "대기 인원 포함" (편성 12명)
            self.on[9211] = self.formed("침잠부여", "침잠부여2")
        self.notes = []
        self.fired = defaultdict(int)   # 팀원에게 주는 효과가 일어난 횟수 (기프트 id -> 시행 전체 합, giftsim 이 팀원 시뮬에 넘김)
        # ── 장부 2 (giftreg) ──
        self.info = info or {}
        self.nail = any(g in self.lv for g in NAIL_GIFTS)
        self.boss = None   # sim.run_identity 가 넘기는 보스 흐트러짐 장부 (stg 단계, until): 흰 목화가 흐트러짐을 푼다
        self.note = None   # sim.run_identity 의 소모 장부 (note_spend): 기프트가 더 소모한 공용 자원도 [누적 소모 X]에 든다
        txt = " ".join(sdesc(s) for s in ident["skills"]) + json.dumps(ident.get("passives", []), ensure_ascii=False)
        self.heal = bool(re.search(r"체력[^\n.]{0,15}회복", txt))
        # 남겨진 신탁 [검지 소속 전용]: 처음 등장할 때 [지령의 가호] 6, [해금]을 얻는 인격은 [해금 - II] 더 (begin).
        # 그 자원을 설명문에 쓰는 인격은 시뮬이 정의문(3당 공격 레벨 +1, 해금 - II 공격 레벨 +2)을 읽으니 자원만 주고, 아니면 공격 레벨 +2 를 직접
        # [지령 대상]: 검지 지령 인격 패시브가 턴 시작마다 무작위 적(보스 하나)에게 건다. 시뮬이 그 패시브 줄을 못 읽는 인격(10314·10214)도 있어
        # 기프트의 "[지령 대상]을 보유한 적에게 피해량 +50%" 는 자기 패시브가 거는 인격이면 늘 켠다
        self.oracle = None
        if self.L(9257) is not None and "검지" in self.assoc:
            self.oracle = ("지령의 가호" in txt, "해금" in txt, bool(re.search(r"\[지령 대상\]\s*부여", txt)))
        self.me = self.tg = self.rnd = self.cur = None
        self.guard = False
        self.v, self.t, self.k, self.qc, self.qb = {}, {}, {}, {}, {}
        self.turn, self.left, self.spent, self.bleed_m, self.in_skill = 0, 0, {}, 0.0, False
        self.H = defaultdict(list)
        for g, l in bundle:
            if g in GR.REG and g not in ENCODED:
                for nm, f in (GR.REG[g](self, l, g) or {}).items():
                    self.H[nm].append(f)

    # ── 장부 2 훅 부르기: 훅 안에서 거는 상태는 가로채기를 거치지 않는다 (guard) ──
    def _each(self, nm, *a):
        fs = self.H.get(nm)
        if not fs:
            return ()
        g0, self.guard = self.guard, True
        try:
            return [f(*a) for f in fs]
        finally:
            self.guard = g0

    def _sum(self, nm, *a):
        return sum(r or 0.0 for r in self._each(nm, *a))

    # ── 장부 2 도우미 ──
    def q(self, key, n):
        """턴당 n 회까지 (부를 때마다 하나 씀)."""
        c = self.qc.get(key, 0)
        if c < n:
            self.qc[key] = c + 1
            return True
        return False

    def qs(self, key, frac):
        """팀 전체 턴당 횟수 중 이 인격 몫(frac 회, 소수는 확률)."""
        b = self.qb.setdefault(key, frac)
        if b >= 1:
            self.qb[key] = b - 1
            return True
        if b > 0:
            self.qb[key] = 0
            return self.rnd.random() < b
        return False

    def hand_qs(self, sin, me=True):
        """출전 인원마다 이번 턴 손패에 그 죄악 공격 스킬이 있을 확률 목록 (덱 속성 T 의 giftval.HAND 열쇠). me=False 면 자신 몫을 뺀다."""
        qs = []
        own = {k for k in self.ia if k.startswith(HAND + sin + ":")}
        for k, n in self.T.items():
            if k.startswith(HAND + sin + ":"):
                qs += [float(k.rsplit(":", 1)[1])] * max(0, int(n) - (0 if me or k not in own else 1))
        return qs

    def resp(self, sin, n=3, s=None):
        """그 죄악 공명이 이번 턴 n 이상일 확률 (2026-12-11 Gemini 검토 22번). 게임 설명: 같은 속성 스킬 2개 이상 = 공명,
        3개 이상 연속으로 연결 = 완전 공명 (KR_TutorialDesc). 연결 순서는 고를 수 있어 같은 속성 n 개를 내면 완전 공명 n 으로 본다.
        "완전 공명을 발동" = n 3 (기본값), "공명을 발동" = n 2, "공명 N 이상"·"완전 공명 N 이상" = N.
        출전 인원마다 손패 2장에 그 죄악 스킬이 있을 확률로 n 명 이상일 확률 (포아송 이항, 덱 시너지 패시브 공명 조건 synergy.resonance_prob 와 같은 식).
        낼 수 있으면 공명을 만든다고 본다. s 를 주면 "해당 공격 스킬을 포함하여": 이 스킬이 그 죄악이고 다른 팀원이 n - 1 명 이상.
        전에는 그 죄악 공격 스킬을 가진 출전 인원 비율 x 0.8 이라 한두 명만 가져도 11~23% 였다 (완전 공명은 3명이 있어야 함)."""
        if s is not None:
            if s.get("sin_kr") != sin:
                return 0.0
            key = (sin, n, "own")
            if key not in self._res:
                self._res[key] = resonance_prob(self.hand_qs(sin, me=False), n - 1)
            return self._res[key]
        key = (sin, n)
        if key not in self._res:
            self._res[key] = resonance_prob(self.hand_qs(sin), n)
        return self._res[key]

    def res_count(self, sin):
        """이번 턴 그 죄악 공명 수 하나를 뽑는다 (2 미만이면 공명이 아니라 0): "색욕 공명 수만큼"·"질투 공명 수 만큼"."""
        u, c = self.rnd.random(), 0.0
        qs = self.hand_qs(sin)
        for k in range(len(qs), 1, -1):
            c = self.resp(sin, k)
            if u < c:
                return k
        return 0

    def n5(self, *attrs):
        """"…을 보유한 인격이 5인 이상" (덱 출전 인원 기준)."""
        return max(self.T.get(a, 0) for a in attrs) >= 5

    def mates(self, attr):
        """팀원(자신 제외) 그 덱 속성의 합 (giftval.ident_attr 비율 속성: 가중치2비율, 단일코인비율 …)."""
        return max(0.0, self.T.get(attr, 0) - self.ia.get(attr, 0))

    def form(self, attr):
        """편성 12명(출전 7 + 대기 5) 기준 그 속성 인원: 출전 비율로 늘린 값."""
        return self.T.get(attr, 0) * 12 / TEAM_N

    def formed(self, *attrs):
        """"대기 인원 포함" 그 속성 인원 (여럿이면 가장 큰 것): 덱 맥락은 giftsim 이 T 에 넣은 실제 편성 12명 수 ("편성:" 열쇠),
        없으면 (단독 맥락) 출전 비율로 늘린 값 (form). 2026-12-07 침잠 기프트 점검: 먹장구름이 출전 7명만 셌음."""
        return max(self.T[FORMED + a] if FORMED + a in self.T else self.form(a) for a in attrs)

    def next_cap(self, k, v, cap):
        x = self.me.next.setdefault(k, [0, 0])
        x[0] = max(x[0], min(cap, x[0] + v))

    def spd_diff(self):
        return self.me.state.get("속도", 0) - self.tg.state.get("속도", 0)

    def bench_assoc(self, a):
        """대기 인원 중 그 소속 인원: 덱 맥락은 giftsim 이 넘긴 실제 대기 5명 (info bench_assoc), 없으면 (단독 맥락) 출전 비율로 5 x 출전 수 / 7."""
        b = self.info.get("bench_assoc")
        return b.get(a, 0) if b is not None else 5 * self.ta.get(a, 0) / TEAM_N

    def formed_ids(self):
        """편성된 인격 id (출전 + 대기, giftsim info). 단독 맥락은 자신만."""
        return set(self.info.get("formed") or [self.ident.get("id")])

    def unb_extra(self, s):
        """sim.run_identity 가 파괴 불가 코인(unb_set)을 정할 때 부름: 기프트가 파괴 불가로 바꾸는 코인 번호.
        중지의 규율 "중지 소속 인격이 질투 속성 기본 스킬을 사용할 때 [파괴 불가 코인]으로 변경" (중지 3인 이상, 2026-12-11 Gemini 대조: 빠져 있었음)."""
        n = len(s.get("coins") or [])
        if self.on.get(9829) and "중지" in self.assoc and s.get("sin_kr") == "질투" and s.get("skill_type", "SKILL") == "SKILL":
            return set(range(n))
        out = set()
        for f in self.H.get("unb", ()):
            out |= f(s) or set()
        return out

    def speed_rank(self):
        return self.me.state.get("빠른 팀원", 0) + 1

    def slowest(self):
        return self.me.state.get("느린 팀원", 1) == 0

    def tsp(self):
        """대상 정신력 (시뮬에 없음): 10 에서 턴마다 5, 대상 [침잠] 위력마다 1.5 내려간다고 (가정)."""
        return max(-45, 10 - 5 * self.turn - 1.5 * self.tg.get("Sinking"))

    def burn_once(self, w):
        p = self.tg.get("Combustion")
        if not p:
            return 0.0
        kw = (p + self.on_burn(p)) * w
        self.tg.tick("Combustion")
        return kw

    def bleed_once(self):
        p = self.tg.get("Laceration")
        if not p:
            return 0.0
        self.tg.tick("Laceration")
        return p + self.on_bleed(p)

    def burst_ev(self):
        """기프트 효과로 일어난 진동 폭발 한 번의 기프트 몫 (진동 피해 자체는 부른 쪽이 센다).
        흐트러짐 손상 = 대상 진동 위력 (KR_BattleKeywords): sim 의 진동 폭발 줄과 같이 보스 흐트러짐 문턱을 올린다 (take_tb).
        덱 전체에 한 번 일어나는 폭발(폭우)도 흐트러짐은 보스 하나의 상태라 몫으로 나누지 않는다 (피해만 부른 쪽이 몫으로)."""
        self.tb_add += self.tg.get("Vibration")
        g0, self._gb = self._gb, True
        try:
            self.on_tburst()
            return self.tburst_dmg()
        finally:
            self._gb = g0

    def skill_burst(self):
        """지금 진동 폭발이 이 인격의 스킬 효과로 일어남 ("자신의 스킬 효과로 진동 폭발", "아군이 스킬로 진동 폭발")."""
        return self.in_skill and not self._gb

    def take_tb(self):
        """sim.run_identity 가 턴 종료 보스 흐트러짐 진행 직전에 부름: 이번 턴 기프트 진동 폭발의 흐트러짐 손상."""
        x, self.tb_add = self.tb_add, 0.0
        return x

    def on_amp(self):
        """대상이 [진폭 변환]·[진폭 얽힘] 됨 (2026-12-07 진동 기프트 점검: 스킬 설명에 '진폭' 이 있을 때만 보던 것을 실제로 걸릴 때로).
        sim 은 스킬의 "[진동 - X]로 [진폭 변환]" 줄이 걸 때마다, 기프트(박수 짝짝!, 불완전한 예지안)는 걸 때 부른다. 키워드 피해를 돌려준다."""
        tg = self.tg
        if not tg.get("Vibration"):
            return 0.0
        kw = 0.0
        # 회중시계 L: 진동을 거는 아군이 공격 스킬로 진폭 변환·얽힘 -> 변환되는 [진동] 위력·횟수 1.5배, 다음 턴 [방어 레벨 감소] 5 (턴당 1회)
        if self.on.get(9728) and self.ia.get("진동부여") and self.in_skill and self.q(9728, 1):
            v = tg.st["Vibration"]
            v[0] = min(tg.caps.get("Vibration", 99), int(v[0] * 1.5))
            v[1] = min(tg.caps.get("Vibration#횟수", 99), int(v[1] * 1.5))
            self.def_stack += 5
        kw += self._sum("amp")
        return kw

    def boss_turn(self, B, turn):
        """sim.run_identity 가 턴 시작 보스 흐트러짐 판정 뒤에 부름. 연성진동: 지난 턴 대상에게 진동 폭발 3회 -> 이 턴 시작에
        보스를 흐트러뜨리고 현재 체력 기준 66%·33% 에 흐트러짐 구간 추가 (B["extra"], 잃은 체력 %). 흐트러뜨렸으면 True."""
        if self.force_stg != turn:
            return False
        self.force_stg = None
        hp = max(1.0, 100 - B["lost"])
        B.setdefault("extra", []).extend((100 - 0.66 * hp, 100 - 0.33 * hp))
        return True

    def keep_count(self, k, n, key, cost):
        """"[X] 횟수가 다하면 위력 cost 를 소모해 횟수를 유지": 처리했으면 True."""
        if k != key:
            return False
        v = self.tg.st.get(key)
        if v and v[1] - n <= 0 and v[0] > cost:
            v[0] -= cost
            return True
        return False

    def set_charge(self, alias):
        """sim.run_identity 가 부름: 이 인격의 특수 충전 (없으면 [충전])."""
        self.CH = alias or "Charge"

    def take_drop(self):
        """sim.run_identity 가 턴 종료 뒤 부름: 참이면 손에 남은 스킬 중 등급이 가장 낮은 1개를 버린다 ([버림]: 패널에서 빠지고 새로 뽑음)."""
        d, self.drop_low = self.drop_low, False
        return d

    def force_head(self, s):
        """sim.run_identity 가 공격 코인을 던지기 전에 부름: True/False 면 앞면/뒷면 고정, None 이면 던짐 (애달픈 날숨)."""
        if self.k.get("head_fix"):
            return s["coins"][0]["op"] == "ADD"   # 빼기 코인은 뒷면 (원문 "마이너스 코인일 경우 뒷면")
        return None

    def take_card(self, base_sk):
        """sim.run_identity 가 손패를 채운 뒤 부름: 이번 턴 스킬 목록에 더할 스킬 (없으면 None)."""
        if not self.card_next:
            return None
        sl, self.card_next = self.card_next, None
        return next((s for s in base_sk if s.get("slot") == sl), None)

    def used_charge(self):
        """이번 스킬로 소모한 [충전] 횟수 (특수 충전 포함). 코인 적중 때 소모한 것도 그때까지 든다."""
        t = 0
        for k in {self.CH, "Charge"}:
            x = self.spent.get(k, 0)
            t += x if isinstance(x, (int, float)) else 0
        return t

    def on_bleed(self, pot):
        """대상 [출혈] 발동 한 번: 추가 피해 (적이 받는 출혈 피해 증가)."""
        self.t["bleeds"] = self.t.get("bleeds", 0) + 1
        if self.L(9162) is not None and self.n5("출혈부여"):
            # 출혈성 쇼크 "적이 [출혈] 피해로 흐트러질 수 있으며": 출혈 피해도 흐트러짐 손상으로 (시뮬은 출혈을 문턱에서 뺀다. 2026-12-11 Gemini 대조: 빠져 있었음)
            self.tb_add += pot
        return pot * self.bleed_m

    def post_clash(self, s, rounds, left):
        """합이 끝나고 공격하기 전 (피해량, 공격 레벨). rounds 0 = 일방 공격."""
        d = lv = 0.0
        for r in self._each("post", s, rounds, left):
            if r:
                d += r[0]
                lv += r[1]
        me, tg = self.me, self.tg
        # 회중시계 P: 진동을 거는 아군이 자신보다 속도가 2 이상 높은 적과 합을 진행할 때 피해량 +(대상 진동 위력, 최대 50)%
        if rounds and self.on.get(9731) and self.ia.get("진동부여") and tg.state.get("속도", 0) - me.state.get("속도", 0) >= 2:
            d += min(50, tg.get("Vibration")) / 100
        return d, lv

    def L(self, g):
        return self.lv.get(g)

    def tag(self, s, t):
        return t in self.tags.get(s["id"], ())

    def owns(self, g):
        """기프트가 이름으로 짚는 인격인가 ("가주 후보 소속이면" 등, gifts.json identities)."""
        return self.ident.get("id") in GR.owners(g)

    def in_assoc(self, a):
        return a in self.assoc

    # ── 시행 ──
    def begin(self, me, tg, rnd):
        self.me, self.tg, self.rnd = me, tg, rnd
        self.cur = None
        self.v = {"focus": rnd.random() < 0.5} if self.H else {"focus": False}   # 집중 전투 (거울 던전 전투의 절반, 가정)
        self.t, self.k, self.qc, self.qb = {}, {}, {}, {}
        self.turn, self.left, self.spent, self.bleed_m, self.in_skill = 0, 0, {}, 0.0, False
        self.src = None       # "team": 팀원 공급 (부여 가로채기에서 팀원 스킬로 셈)
        self.in_mcut = False
        self.apps = 1
        self.guard = False
        self.first_burn = self.L(9267) is not None
        self.prev_add = False
        self.lvl_next = 0.0   # 다음 턴 공격 레벨 증가
        self.envy_turn = None   # 중지의 규율: 중지 인격이 질투 기본 스킬을 마지막으로 쓴 턴
        self.lvl_now = 0.0
        self.def_next = 0.0   # 다음 턴 대상 방어 레벨 감소
        self.def_now = 0.0
        self.dmg_next = 0.0   # 다음 턴 피해량 증가 (%)
        self.dmg_now = 0.0
        self.haste_next = 0
        self.statue = False   # 오래된 조각상 효과를 받는 아군인가
        self.burst_turn = 0
        self.burst_skill = 0
        self.crit_turn = False
        self.poise_next = False
        self.charge_uses = 0
        self.stg_seen = False
        self.vuln_next = 0.0
        self.vuln_now = 0.0
        self.burn_win = False
        self.first_hit = False
        self.capo = 0
        self.dealt = 0.0
        self.tb_add = 0.0       # 기프트가 일으킨 진동 폭발의 흐트러짐 손상 (take_tb 로 sim 이 가져감)
        self._gb = False        # 지금 진동 폭발이 기프트 효과로 일어남 (스킬 효과 폭발과 가르기)
        self.def_stack = 0.0    # 다음 턴 대상 방어 레벨 감소 (쌓이는 것: 녹아내린 눈알, 회중시계 L)
        self.force_stg = None   # 이 턴 시작에 보스를 강제로 흐트러뜨림 (연성진동)
        self.faith = 0        # 기프트가 준 이번 턴 [광신] (완전함·못과 망치)
        self.n_res = False    # 이전 턴 색욕 공명 3 이상 (완전함 [피해량 증가] 3 조건, 확률)
        me.caps = dict(me.caps)
        tg.caps = dict(tg.caps)
        CH = self.CH
        self.cho = None   # [초아광축전] 수치 (충전식 장갑 1번 편성)
        if self.L(9075) is not None:
            # 충전식 장갑 "[충전] 횟수 최대치 +10": 특수 충전 최댓값(20)은 그대로 (원문에 특수 충전 포함이 없음)
            me.caps["Charge#횟수"] = me.caps.get("Charge#횟수", 20) + 10
            if self.slot == 1:   # [초아광축전] 1/10/20: 충전 횟수 최대치 +10 (정의: "이 버프의 효과는 특수 충전에도 적용됨")
                self.cho = (1, 10, 20)[self.L(9075)]
                me.caps[CH + "#횟수"] = me.caps.get(CH + "#횟수", 20) + 10
        cap_b = (30 if self.L(9251) is not None else 0) + ((11, 21, 21)[self.L(9267)] if self.L(9267) is not None else 0)
        if cap_b:
            tg.caps["Combustion"] = tg.caps.get("Combustion", 99) + cap_b
        raw = tg.add

        def add(k, pot=0, cnt=0, nxt=False):
            if self.guard:
                return raw(k, pot, cnt, nxt)
            self.guard = True
            try:
                self.on_add(raw, k, pot, cnt, nxt)
            finally:
                self.guard = False
        tg.add = add
        self.raw = raw
        if self.H.get("madd"):   # 스킬 효과로 자신이 얻는 자원
            mraw = me.add

            def madd(k, pot=0, cnt=0, nxt=False):
                if not self.guard and self.in_skill:
                    self.guard = True
                    try:
                        for f in self.H["madd"]:
                            r = f(k, pot, cnt)
                            if r:
                                pot, cnt = r
                    finally:
                        self.guard = False
                return mraw(k, pot, cnt, nxt)
            me.add = madd
        if self.H.get("tick"):   # 대상 상태 횟수 감소
            traw = tg.tick

            def tick(k, n=1):
                if not self.guard:
                    self.guard = True
                    try:
                        # 감소를 막는 기프트(황홀경·가시오랏줄 "횟수 대신 위력 소모")가 막으면 그 뒤 훅은 감소를 보지 않는다
                        # (2026-12-11 Gemini 대조: 둘 다 들면 감소 한 번에 위력 30 을 뺐다)
                        done = []
                        for f in self.H["tick"]:
                            done.append(f(k, n))
                            if done[-1]:
                                break
                    finally:
                        self.guard = False
                    if any(done):
                        return None
                return traw(k, n)
            tg.tick = tick
        if self.L(9075) is not None:   # 충전식 장갑: 스테이지 시작 시 [충전] 횟수
            me.add(CH, 0, (5, 6, 8)[self.L(9075)])
        if self.L(9252) is not None:   # 못과 망치: 스테이지 시작 시 모든 적에게 [못] 2
            self.raw("못", 2)
        if self.L(9253) is not None:   # 회전 목마: 라만차랜드 인격별 자원 15
            for nm, res, n in (("실장 돈키호테", "경혈", 15), ("공주 로쟈", "피어나는 가시", 15), ("신부 그레고르", "피로 물든 손", 15),
                               ("이발사 오티스", "핏빛 가위날", 15), ("왕자 뫼르소", "경혈 갑주", 3)):
                if nm in self.name and "라만차랜드" in self.name:
                    me.add(res, n)
        if self.oracle:
            me.add("지령의 가호", 6)
            if self.oracle[1]:
                me.add("해금 - II", 1)
                me.add("해금", 2)
        self._each("begin")

    def on_add(self, raw, k, pot, cnt, nxt):
        """스킬 효과로 대상에게 거는 상태에 붙는 기프트. 팀원 공급(src team)은 팀원 apps 명이 한 번씩 건 것으로 센다."""
        s = self.cur if self.src is None else None
        reps = self.apps if self.src == "team" else 1
        tg = self.tg
        for f in self.H.get("add", ()):
            r = f(k, pot, cnt, s, reps)
            if r:
                pot, cnt = r
        if k == "못" and s is not None and self.L(9416) is not None and "N사 광신도" in self.assoc and (pot or cnt):
            pot, cnt = (pot + 1, cnt) if pot else (pot, cnt + 1)   # 완전함: N사 광신도 공격 스킬의 [못] 부여량 +1
        if self.L(9259) is not None and "약지" in self.assoc and s is not None and k in ST.values() and tg.get("@부정 효과") >= 6:
            pot, cnt = pot + (1 if pot else 0), cnt + (1 if cnt else 0)
        if k == "Laceration" and (pot > 0 or cnt > 0) or GR.bleed_app(k, pot, cnt):
            if k == "Laceration" and pot > 0 and self.L(9042) is not None:   # 연기와 철조망: 스킬로 거는 [출혈] 위력 2배 (++ 2.5배)
                pot = int(pot * (2.5 if self.L(9042) == 2 else 2))
            if (k == "Laceration" and self.on.get(9783) and "흑운회" in self.assoc and s is not None
                    and s.get("skill_type", "SKILL") == "SKILL" and s.get("def_type", "ATTACK") == "ATTACK"):
                # 절경 "흑운회 기본 공격 스킬의 [출혈] 위력 부여량 +1, [출혈] 횟수 부여량 +1": 거는 쪽에만 각각 (2026-12-11 Gemini 대조:
                # 전에는 위력을 거는 줄에만, 횟수 +1 을 위력 줄에도 붙였다)
                pot, cnt = pot + (1 if pot else 0), cnt + (1 if cnt else 0)
            raw(k, pot, cnt, nxt)
            # 녹슨 커터 나이프 "[출혈] 위력 또는 특수 출혈을 부여할 때마다" ([못] 포함, 2026-12-11)
            if GR.bleed_app(k, pot, cnt) and self.L(9048) is not None and not (self.L(9048) == 0 and tg.state.get("흐트러짐")):
                lv = self.L(9048)
                p2, c2 = ((3, 2) if lv == 2 else (3, 1)) if (s is not None and s.get("sin_kr") == "색욕") else ((1, 1), (2, 1), (3, 1))[lv]
                raw("Laceration", p2 * reps, c2 * reps)
            return
        if k == "Burst" and (pot > 0 or cnt > 0):
            low = tg.get("Burst") < 15   # 파탄 "대상의 [파열] 위력이 15 미만이면": 거는 때 (전에는 건 뒤에 봄)
            raw(k, pot, cnt, nxt)
            if self.L(9023) is not None and pot > 0:
                lv = self.L(9023)
                p2, c2 = (3, 2) if (lv == 2 and s is not None and s.get("sin_kr") == "우울") else ((1, 1), (2, 1), (3, 1))[lv]
                raw(k, p2 * reps, c2 * reps)
            if self.on.get(9171):   # 파탄: 부여할 때마다 [파열] 위력 2, 횟수 1, 위력 15 미만이면 위력 부여 시 위력 2 더
                raw(k, (2 + (2 if low and pot > 0 else 0)) * reps, reps)
            return
        if k == "Combustion" and pot > 0 and self.first_burn:   # 달궈진 놋쇠: 전투 중 처음 거는 [화상] 위력 3배
            self.first_burn = False
            pot *= 3
        raw(k, pot, cnt, nxt)

    def turn_start(self, turn):
        me, tg, rnd = self.me, self.tg, self.rnd
        kw = 0.0
        self.cur = None
        self.turn, self.t, self.qc, self.qb, self.in_skill = turn, {}, {}, {}, False
        if self.L(9199) is not None and "기술해방연합" in self.assoc:
            # 튿어진 소매 기술해방연합: 턴 시작 시 자신이 보유한 부정 효과 수 (최대 3) / 수 + 1 (최대 4) / 가장 높은 수치 + 1 (최대 5) 만큼 [공격 레벨 증가].
            # 2026-12-07 관통 기프트 점검: 전에는 1/2/2 고정 (자기 침잠 6 을 얻는 여우비도 2, 부정 효과가 없는 출렁임·홍적도 2)
            neg = [me.get(k) for k in NEG_SELF if me.get(k)]
            lv_ = self.L(9199)
            self.tla_lvl = (min(3, len(neg)), min(4, len(neg) + 1), min(5, max(neg, default=0) + 1))[lv_]
        self.lvl_now, self.lvl_next = self.lvl_next, 0.0
        self.def_now, self.def_next = self.def_next, 0.0
        self.dmg_now, self.dmg_next = self.dmg_next, 0.0
        self.vuln_now, self.vuln_next = self.vuln_next, 0.0
        self.def_now += self.def_stack
        self.def_stack = 0.0
        self.burst_turn = 0
        self.crit_turn = False
        self.first_hit = False
        self.burn_win = False
        self.capo = 0
        self.dealt = 0.0
        if self.haste_next:
            me.state["속도"] += self.haste_next
            self.haste_next = 0
        if self.L(9230) is not None:   # 황금빛 시간: 아군 속도 +3, 적중 시 다음 턴 속박 1 (턴당 4회: 팀 적중이 4회는 넘는다고 보고 2턴째부터 -4)
            me.state["속도"] += 3
            if turn:
                tg.state["속도"] -= 4
        if self.L(9042) is not None and tg.get("Laceration"):
            tg.state["속도"] -= (2, 3, 3)[self.L(9042)]
        if self.L(9084) is not None and not self.statue and rnd.random() < 1 / max(1, TEAM_N - turn):
            # 오래된 조각상: 턴마다 아직 효과를 받지 않은 아군 중 가장 빠른 하나를 지정해 다음 턴 [신속] 5. 지정된 아군은 효과를 계속 받는다.
            # 누가 가장 빠른지는 턴마다 바뀌므로 남은 아군 중 고르게 (t 턴까지 (t+1)/7 이 받음). 2026-12-07 범용 점검: 전에는 7턴에 한 번 그 턴 [신속] 5
            self.statue = True
            self.haste_next = max(self.haste_next, 5)
        if self.L(9081) is not None and self.prev_add:   # 믿음: 더하기 코인 스킬을 쓰면 다음 턴 정신력 최대
            me.sp = 45
        if self.L(9075) is not None:
            me.add(self.CH, 0, (2, 3, 4)[self.L(9075)])
            if self.cho is not None:
                # [초아광축전] "아군이 충전 위력이나 횟수를 얻을 때, 자신의 충전 횟수 1 증가": 장갑으로 매 턴 얻는 다른 아군 6명 + 충전을 얻는 팀원 스킬
                me.add(self.CH, 0, TEAM_N - 1 + max(0, self.T.get("충전획득", 0) - (1 if self.ia.get("충전획득") else 0)))
        if self.L(9069) is not None:   # 손목 보호대: 턴 시작 시 [충전] 횟수 5/3/1 이상이면 [피해량 증가] 1/1/2 (오만 공격 스킬 +1)
            if me.get(self.CH, True) >= (5, 3, 1)[self.L(9069)]:
                me.add("피해량 증가", (1, 1, 2)[self.L(9069)] + (1 if "오만" in self.sins else 0))
        if self.poise_next:   # 복주머니: 치명타 다음 턴 모든 아군 [호흡] 7, 7
            me.add("Breath", 7, 7)
            self.poise_next = False
        if self.on.get(9098) and self.ia.get("호흡획득") and rnd.random() < 1 / max(1, self.T.get("호흡획득", 1)):
            # 복주머니 마지막 문단 (추억 몫): 전투 시작 시 무작위 아군 하나 [호흡] 위력 3 (호흡 인격 먼저), 우울 공격 스킬 보유면 횟수 2 도
            me.add("Breath", 3, 2 if self.ia.get("죄악:우울") else 0)
        if self.L(9055) is not None:   # 폭우
            lv = self.L(9055)
            self.raw("Vibration", (0, 3, 5)[lv] + (turn + 1) * 2, (2, 3, 3)[lv])
        if self.L(9060) is not None:   # 쾌감
            self.raw("Burst", (3, 4, 6)[self.L(9060)], 3)
        if self.L(9050) is not None and turn == 0:   # 붉게 물든 목화
            lv = self.L(9050)
            self.raw("Laceration", (1, 2, 4)[lv], (15, 15, 20)[lv])
        if self.L(9050) is not None and tg.get("Laceration"):
            p = tg.get("Laceration")
            self.def_now += min(10 if self.L(9050) < 2 else 15, p // (2 if self.L(9050) == 2 else 3))
        if self.on.get(9171) and tg.get("Burst"):
            self.def_now += min(6, 3 + tg.get("Burst") // 2)
        if self.L(9009) is not None and tg.get("Combustion") >= 20:   # 작열우모: [화상] 위력 20 이상이면 2배
            v = tg.st.get("Combustion")
            v[0] = min(tg.caps.get("Combustion", 99), int(v[0] * (2.5 if self.L(9009) == 2 else 2)))
        if turn == 0 and self.on.get(9728):
            self.raw("Vibration", max(6, 12 - tg.state.get("속도", 6)), 0)
        if turn == 0 and self.on.get(9729):
            p = max(6, 12 - tg.state.get("속도", 6))
            self.raw("Vibration", p, math.ceil(p / 2))
        if self.nail and tg.get("못"):   # [못] 정의: 턴 시작 시 [출혈] 1, [출혈] 횟수 +수치 (대상 하나에 한 번)
            self.raw("Laceration", 1, tg.get("못"))
        nsa = "N사 광신도" in self.assoc
        # [광신] (정의: 이번 턴 동안 [못]이 있는 대상 공격 시 최종 위력 +수치). 완전함·못과 망치의 책: N사 광신도 턴 시작 [광신] 1.
        # 못과 망치: N사 광신도가 [광신]을 얻으면 모든 N사 광신도도 같은 만큼 (턴당 1회, 본인 포함, 색욕 완전 공명이면 3배):
        # 턴 시작 [광신] 1 이 그 턴 처음 얻는 [광신]이라 한 번 더 1 (색욕 완전 공명이면 3). 기프트 밖 [광신]은 시뮬 본체 몫이라 공유에 넣지 않는다.
        # 색욕 완전 공명·색욕 공명 3 이상은 resp (다른 기프트와 같은 (완전) 공명 확률 가정)
        self.faith = 0
        if nsa and (self.L(9416) is not None or self.L(9413) is not None):
            self.faith = 1 if self.L(9416) is not None else 0   # 못과 망치의 책의 [광신] 1 은 장부(giftreg g9275)가 센다
            if self.L(9252) is not None:
                self.faith += 3 if rnd.random() < self.resp("색욕") else 1
        # 완전함 [피해량 증가] 3: 정신력이 최대이거나 이전 턴에 색욕 공명을 3 이상
        self.n_res = bool(turn) and self.L(9416) is not None and nsa and rnd.random() < self.resp("색욕")
        self.t["hp0"] = getattr(me, "hp", 0)   # 절경: 이번 턴 피해를 받았는가 (턴 종료에 비교)
        kw += self._sum("start", turn)
        self._mates_plan()
        return kw

    def _mates_plan(self):
        """이번 턴 다른 팀원이 대상 [파열]·[침잠]·[출혈] 횟수를 줄이는 양 (SHARED): (이 인격 공격 전, 후)."""
        self.mate_cut, self.mate_pre = {}, False
        u = self.rnd.random()
        for k, (attrs, per) in SHARED.items():
            on = max(self.T.get(a, 0) for a in attrs) - (1 if any(self.ia.get(a) for a in attrs) else 0)
            n = TEAM_N - 1 - (max(0, on) if self.sup is None or k in self.sup else 0)
            if n > 0:
                self.mate_cut[k] = (n * per * u, n * per * (1 - u))

    def _mates_cut(self, part):
        self.in_mcut = True   # tick 훅이 팀원 몫 감소를 가려 보게 (검은 악보·뒤엉킨 뼛조각: 자기 소모 x 7 로 팀 소모를 셈)
        try:
            for k, v in self.mate_cut.items():
                x = v[part]
                n = int(x) + (1 if self.rnd.random() < x - int(x) else 0)
                if n and self.tg.get(k):
                    self.tg.tick(k, n)
        finally:
            self.in_mcut = False

    def skill_use(self, s):
        if not self.mate_pre:
            self.mate_pre = True
            self._mates_cut(0)
        self.cur = s
        self.burst_skill = 0
        self.prev_add = s["coins"][0]["op"] == "ADD"
        self.k = {"dealt": 0.0, "rounds": 0}
        self.in_skill = True
        self._each("use", s)

    def mods(self, s, turn, spent):
        """이 스킬에 붙는 기프트 위력·레벨·피해량."""
        me, tg = self.me, self.tg
        self.spent = spent
        o = {"coin": 0.0, "final": 0.0, "base": 0.0, "clash": 0.0, "dmg": 0.0, "lvl": 0.0}
        n = len(s["coins"])
        addc = s["coins"][0]["op"] == "ADD"
        at, sin, slot = s.get("atk_type_kr"), s.get("sin_kr"), s.get("slot") or ""
        basic = s.get("skill_type", "SKILL") == "SKILL"

        def pw(v, sub_key="final"):   # "+(v/코인 수)": 더하기 코인은 코인 위력, 빼기 코인은 최종(또는 기본) 위력
            if addc:
                o["coin"] += per_coin(v, n)
            else:
                o[sub_key] += per_coin(v, n)
        o["lvl"] += self.lvl_now + self.def_now
        o["dmg"] += self.dmg_now / 100 + self.vuln_now
        L = self.L
        for g in (9256, 9257, 9258, 9259):
            if L(g) is not None:
                pw(8)
        if L(9711) is not None:
            o["dmg"] += abs(me.sp) / 1.5 / 100   # 슬픈 봉제인형: 정신력 절댓값/1.5 %
        if L(9800) is not None:
            o["lvl"] += 5   # 보유 코스트 500당 1 (부를 들면 코스트가 쌓인다: 2500, 가정)
        if L(9082) is not None:
            o["lvl"] += (5, 7, 10)[L(9082)]
        if L(9228) is not None:
            o["dmg"] += 0.25
        if L(9256) is not None and self.slot == 1 and tg.state.get("흐트러짐"):
            o["dmg"] += 0.3
        if L(9257) is not None:
            o["clash"] += min(5, (tg.get("Sinking") + me.get("Breath")) // 30)
            if "검지" in self.assoc and (tg.get("지령 대상") or (self.oracle and self.oracle[2])):
                o["dmg"] += 0.5
            if self.oracle and not self.oracle[0]:   # [지령의 가호] 6 = 공격 레벨 +2 (정의문을 읽지 않는 인격)
                o["lvl"] += 2
        if L(9258) is not None and "중지" in self.assoc:
            # "전투 시작시, 장착한 수비 스킬 수만큼 … 공격 레벨이 증가 (최대 12)" (영문 "Defense Skills equipped"): 장착 = 그 턴 조작 패널 슬롯에
            # 넣은 스킬. 2026-12-11 Gemini 대조: 전에는 '가진 수비 스킬'로 읽어 출전 7명 = 7 (중지 인격 매 턴 공격 레벨 +7, 질투 기본 +40%).
            # 시뮬 인격은 매 턴 공격 스킬만 넣으므로 DEF_EQUIP (0)
            o["lvl"] += min(12, DEF_EQUIP)
            if DEF_EQUIP >= 6 and sin == "질투" and basic:
                o["dmg"] += 0.3 + min(0.6, 0.1 * (DEF_EQUIP - 6))
        if L(9259) is not None and "약지" in self.assoc and basic:
            ng = tg.get("@부정 효과")
            o["clash"] += 2 if ng >= 2 else 0
            o["dmg"] += (0.15 if ng >= 4 else 0) + (0.35 if ng >= 8 else 0)
            o["base"] += 2 if ng >= 7 else 0
        if L(9230) is not None and me.state.get("속도", 0) - tg.state.get("속도", 0) >= 4:
            o["final"] += 2
        if L(9251) is not None and tg.get("Combustion"):
            o["lvl"] += min(8, tg.get("Combustion") // 10)
        if L(9267) is not None and (self.tag(s, "화상")):
            o["dmg"] += (0.2, 0.25, 0.3)[L(9267)]
        if L(9065) is not None:
            # 미적 감각: 기본 단계는 정신력 감소로 사기저하·패닉인 적 (정신력 -25 이하로 본다, 파란 별조각과 같은 가정), + 이상은 정신력 0 미만.
            # 대상 정신력은 tsp 가정 (전에는 절반의 턴으로 고정). 침잠 스킬 +10% 는 "추가로" 라 같은 조건에서만 (전에는 늘)
            t_ = self.tsp()
            if (t_ <= -25) if L(9065) == 0 else (t_ < 0):
                o["dmg"] += (0.35, 0.4, 0.5)[L(9065)]
                if self.tag(s, "침잠"):
                    o["dmg"] += 0.1
        if L(9120) is not None and self.slot in (1, 2) and self.tag(s, "파열") and basic:
            if n == 1:
                o["clash"] += 2; o["lvl"] += 2; o["dmg"] += 0.4
            else:
                o["clash"] += 1; o["lvl"] += 2; o["dmg"] += 0.15
        if L(9829) is not None and at == "타격" and basic and addc:
            o["coin"] += 2 if "중지" in self.assoc else 1
        if L(9829) is not None:
            if turn:
                o["lvl"] += 6   # 아군 피격 시 다음 턴 모든 아군 [공격 레벨 증가] 2 (턴당 3회: 보스전이면 매 턴 채운다)
            if self.on.get(9829):
                # "전투 시작 시 질투 공명 수 만큼 [공격 위력 증가] 1 (최대 3)": 턴마다 출전 인원 손패로 질투 공명 수를 뽑는다 (2026-12-11 공명 확률, 전에는 평균 1 가정)
                o["final"] += self.t.setdefault("envy_res", min(3, self.res_count("질투")))
                # "중지 소속 인격이 질투 속성 기본 스킬을 사용할 때 … 이번 턴과 다음 턴에 [타격 피해량 증가] 2 얻음": 질투 기본 스킬을 쓴 턴과
                # 그 다음 턴의 타격 스킬에만 (2026-12-07 타격 점검: 전에는 질투 스킬을 가진 중지 인격이면 늘 +20%)
                if "중지" in self.assoc:
                    if sin == "질투" and basic:
                        self.envy_turn = turn
                    if at == "타격" and self.envy_turn is not None and turn - self.envy_turn <= 1:
                        o["dmg"] += 0.2
        if L(9296) is not None:
            if at == "관통" and self.tag(s, "침잠") and basic:
                o["final"] += 1
        if L(9211) is not None and tg.get("Sinking") + tg.get("Sinking", True) >= 30 and self.tag(s, "침잠") and basic:
            o["final"] += 1
            if self.on[9211] >= 6:   # 편성 12명 중 침잠 공격 스킬 인격 6인 이상: +20%, 대상 정신력 -45 면 +10% 더
                o["dmg"] += 0.2 + (0.1 if self.tsp() <= -45 else 0.0)
            if self.on[9211] >= 10:   # 10인 이상: 더하기 코인 스킬 코인 위력 +1, 빼기 코인 스킬 기본 위력 +(4/코인 수) (최소 1)
                if addc:
                    o["coin"] += 1
                else:
                    o["base"] += per_coin(4, n)
        if self.on.get(9171) and self.tag(s, "파열"):
            if addc:
                o["coin"] += 1
            else:
                o["base"] += per_coin(4, n)
        if any(self.on.get(g) for g in (9731, 9728, 9729)) and slot == "S3" and self.ia.get("진동부여"):
            k = sum(1 for g in (9731, 9728, 9729) if self.on.get(g))
            for _ in range(k):
                if addc:
                    o["coin"] += 2
                else:
                    o["base"] += per_coin(8, n)
            o["dmg"] += 0.25 * k
        if self.on.get(9731):
            # "턴 시작 시, 속도가 제일 느린 아군 셋이 느린 순으로 [공격 레벨 증가] 5, 3, 2": 시뮬이 턴마다 정한 나보다 느린 팀원 수로
            # (2026-12-11 Gemini 대조: 전에는 모두 10/7)
            r_ = me.state.get("느린 팀원", 3)
            o["lvl"] += (5, 3, 2)[r_] if r_ < 3 else 0
            if self.ia.get("진동부여") and tg.state.get("속도", 0) - me.state.get("속도", 0) >= 2:
                o["clash"] += 2   # 피해량 +(진동 위력, 최대 50)% 는 "합을 진행할 때"라 합을 한 공격에만 (post_clash)
        if self.on.get(9729) and self.ia.get("진동부여") and me.state.get("속도", 0) - tg.state.get("속도", 0) >= 2:
            o["dmg"] += min(25, tg.get("Vibration")) / 100
        for g in (9740, 9741):   # 피해량 +(소모 x 4)% 는 코인마다 그때까지 소모한 양으로 (coin_dmg)
            if self.on.get(g) and self.tag(s, "충전소모") and basic:
                if addc:
                    o["coin"] += 1
                else:
                    o["base"] += per_coin(4, n)
        # 자율 작동식 관절: 멀티크랙 소속이 보유한 [충전](위력) 5 이상이면 기본 공격 코인 위력 +1
        if self.on.get(9740) and "멀티크랙 사무소" in self.assoc and me.get(self.CH) >= 5 and basic and addc:
            o["coin"] += 1
        if self.on.get(9741) and me.get(self.CH, True) and basic:
            o["clash"] += 2
        if self.cho:   # [초아광축전] 10당 자신의 스킬 피해량 +10%
            o["dmg"] += (self.cho // 10) * 0.1
        if L(9828) is not None and self.slot == 1:
            # "분노 공명을 4 이상 발동하였다면 … 분노 속성 스킬": 이 분노 스킬 + 분노 스킬을 낸 팀원 3명 이상 (2026-12-11 공명 확률, 전에는 시뮬 본체 공명 단계)
            if sin == "분노" and addc and self.t.setdefault(("res4", 9828), self.rnd.random() < self.resp("분노", 4, s)):
                o["coin"] += 2
        if L(9283) is not None and self.on.get(9283):
            thumb = "엄지" in self.assoc
            if thumb:   # 엄지 소속: 턴 시작 [더하기 코인 강화] 1, [피해량 증가] 2, 엄지 1명당 [공격 레벨 증가] 1 (최대 4)
                if addc:
                    o["coin"] += 1
                o["dmg"] += 0.2
                o["lvl"] += min(4, self.ta.get("엄지", 0))
            # 대상 [진동 - 작열] 1당 피해량 +1% (최대 20%): 주어가 없어 모든 아군. 탄환 소모 스킬 +1%, 엄지 소속 +1% 더 (각 최대 20%)
            ig = min(20, tg.get("진동 - 작열"))
            o["dmg"] += ig * (1 + (1 if self.tag(s, "탄환") else 0) + (1 if thumb else 0)) / 100
        for g, t, a in ((9204, "타격", "중지"), (9200, "관통", "섕크 협회"), (9196, "참격", "츠바이 협회")):
            if L(g) is None:
                continue
            if at == t and basic:
                o["clash"] += 2
            o["lvl"] += min(3, max(0, self.T.get(t, 0) - (1 if self.ia.get(t) else 0)))
            if t in self.all_type and at == t:
                o["dmg"] += 0.2
            if a in self.assoc:
                if g == 9204 and at == "타격":
                    o["final"] += 1
                if g == 9200 and at == "관통":
                    o["final"] += 1
                    o["dmg"] += 0.2
                if g == 9196:
                    o["final"] += 2 + (1 if at == "참격" else 0)
        if self.on.get(9783):
            o["final"] += (2 if sin == "색욕" else 0) + (1 if at == "참격" else 0)
            if "흑운회" in self.assoc and basic:
                if addc:
                    o["coin"] += per_coin(4, n)
                o["dmg"] += 0.8 / n
        if self.on.get(9717):
            if at == "참격":
                o["final"] += 2
                o["dmg"] += 0.35
        if self.on.get(9785) and "흑운회" in self.assoc:
            if at == "참격":
                o["dmg"] += 0.2
            o["lvl"] += min(5, int(me.state.get("잃은 체력%", 0) // 10))
        for g in (9719, 9720):
            if self.on.get(g) and at == "참격":
                o["dmg"] += 0.5
        if self.on.get(9720) and "검계" in self.assoc and slot == "S1" and addc:
            o["coin"] += 3 if n == 1 else 1
        if self.on.get(9098) and slot == "S3" and self.ia.get("호흡획득"):
            o["final"] += 3
            if addc:
                o["coin"] += per_coin(12, n)
            else:
                o["final"] += per_coin(12, n)
            o["dmg"] += 0.5 / n
        if L(9253) is not None and "실장 돈키호테" in self.name and "라만차랜드" in self.name and basic:
            # "자신을 제외한 라만차랜드 소속 인격 1명당 … (최대 4, 대기 인원 포함)": 출전 + 대기 (2026-12-11 Gemini 대조: 전에는 출전만)
            k = min(4, max(0, self.ta.get("라만차랜드", 0) + self.bench_assoc("라만차랜드") - 1))
            o["final"] += k
            o["dmg"] += 0.3 * k
        if L(9827) is not None:
            # 출혈 스킬 공격 종료 체력 회복 -> 다음 턴 [공격 위력 증가] 1 (최대 2): attack_end 에서 공용 버프로 (2026-12-07 출혈 기프트 점검)
            if self.T.get("혈찬소모", 0) >= 2:
                o["lvl"] += min(5, turn)   # [공용 누적 소모 혈찬] 50당 1 (턴마다 50쯤 쓴다고, 가정)
            if "라만차랜드" in self.assoc:
                o["lvl"] += min(3, me.get("누적 소모 혈찬") // 30)
        if L(9246) is not None:
            if "림버스 컴퍼니" in self.assoc:
                o["clash"] += min(2, self.ta.get("림버스 컴퍼니", 0) // 3)
            if "LCE" in self.assoc:   # (전투에 참여한 E.G.O 장비를 입은 인격 수 x 10)% (2026-12-07 범용 점검: 전에는 LCE 소속 수). LCE 인격은 모두 E.G.O 장비
                o["dmg"] += min(0.3, 0.1 * max(self.T.get("E.G.O장비", 0), self.ta.get("LCE", 0)))
        if L(9778) is not None and self.bench_assoc("림버스 컴퍼니") >= 4:
            # "대기 인원에 림버스 컴퍼니 소속 인격이 4명 이상이면, 턴 시작 시 무작위 아군 둘이 [공격 레벨 증가] 2" (2026-12-11 Gemini 대조: 빠져 있었음)
            o["lvl"] += 2 * 2 / TEAM_N
        if L(9778) is not None and "림버스 컴퍼니" in self.assoc:
            if slot == "S2":
                o["lvl"] += 1; o["dmg"] += 0.15
            if slot == "S3":
                o["lvl"] += 2; o["dmg"] += 0.3
        if L(9252) is not None and "N사 광신도" in self.assoc and basic:
            o["base"] += 3
            if tg.get("못"):   # [못]이 있는 대상에게 기본 스킬 피해량 +100% (스테이지 시작 [못] 2, begin)
                o["dmg"] += 1.0
        if L(9416) is not None and "N사 광신도" in self.assoc:
            o["dmg"] += 0.25 + (0.3 if (me.sp >= 45 or self.n_res) else 0)
            o["final"] += 2
            if addc:
                o["coin"] += 1
            elif s["coins"]:   # "빼기 코인 위력 -1" (2026-12-11 Gemini 대조: 빠져 있었음). 시뮬은 빼기 코인 위력을 양수 크기로 든다
                o["coin"] -= min(1, min(c["power"] for c in s["coins"]))
        if self.faith and tg.get("못"):   # 기프트가 준 [광신] (turn_start)
            o["final"] += self.faith
        if L(9199) is not None and basic:
            lv = L(9199)
            tli = "기술해방연합" in self.assoc
            ok = (at == "관통" and slot == "S2") or (tli and (at == "관통" or (lv >= 1 and sin == "탐식") or lv == 2))
            if ok:
                o["lvl"] += 2
                if n <= 2:
                    o["clash"] += 2 // n
            if tli:   # 턴 시작 [공격 레벨 증가]: turn_start 에서 자신의 부정 효과로 정한 값 (tla_lvl)
                o["lvl"] += self.tla_lvl
                o["clash"] += 1 if lv == 2 else 0
        if L(9084) is not None and self.statue and me.state.get("속도", 0) >= 10:   # 효과를 받는 아군만 (영문 'the ally gains')
            o["lvl"] += min(5, max(0, me.state.get("속도", 0) - tg.state.get("속도", 0)) // 2)
        # [더하기 코인 강화]는 시뮬 본체(sim.std_bonus)가 읽는다 (2026-12-07 부터). 2026-12-11 Gemini 대조: 여기서 또 더해 코인 위력 +2 였다
        if not addc and me.get("빼기 코인 약화") and s["coins"]:
            # [빼기 코인 약화] "이번 턴 동안 빼기 코인 위력 -N": 앞면 빼기 코인이 N 덜 뺀다. 시뮬은 빼기 코인 위력을 양수 크기로 들고 있어
            # 코인 위력에서 N 을 뺀다 (크기가 0 아래로 가지 않게, 2026-12-07 작. 형. 등장)
            o["coin"] -= min(me.get("빼기 코인 약화"), min(c["power"] for c in s["coins"]))
        self._each("mods", s, o, turn)
        if self.para_sub and s.get("coins"):   # 기쁜 봉제인형 [마비] 5·슬픈 봉제인형 [마비] 3: 코인 값 0 (다른 코인 위력 증가도 0 으로 고정)
            f = min(1.0, self.para_sub / len(s["coins"]))
            o["coin"] = o["coin"] * (1 - f) - s["coins"][0]["power"] * f
        return o

    def after_clash(self, won, rounds):
        """합 뒤: 예지안 1번 (매 합 진동·화상 2, 승리 시 진동 폭발), 불타는 운명 (승리 시 [화상] 1회 발동), 과충전 (승리 +3 / 패배 -6)."""
        tg, me = self.tg, self.me
        kw = 0.0
        self.k["rounds"] = rounds
        self.k["won"] = bool(won and rounds)
        if self.L(9256) is not None and self.slot == 1 and rounds:
            for _ in range(min(10, rounds)):
                self.raw("Vibration", 2, 0)
                self.raw("Combustion", 2, 0)
            if won and tg.get("Vibration"):
                # 합 승리: 메인 타겟을 [진동 - 작열]로 [진폭 변환] (상납된 시가·달궈진 망치의 작열 조건, 엇낀 시간·회중시계 L 의 진폭 조건),
                # 그 뒤 [진동 폭발], 대상 [진동] 횟수 1 감소. [순간의 예지]는 정의가 데이터에 없어 넣지 않음
                for m in ("진폭 변환", "진동 - 작열"):
                    if m not in tg.st:
                        self.raw(m, 1)
                kw += self.on_amp()
                if tg.get("Vibration"):
                    kw += tg.get("Vibration") * 0.5 + self.burst_ev()
                    tg.tick("Vibration")
        if won and self.L(9251) is not None and tg.get("Combustion") and not self.burn_win:
            self.burn_win = True
            kw += tg.get("Combustion") + self.on_burn(tg.get("Combustion"))
            tg.tick("Combustion")
        if self.on.get(9741) and rounds and me.get(self.CH, True):
            if won:
                me.add(self.CH, 0, 3)
            else:
                v = me.st.get(self.CH)
                if v:
                    v[1] = max(0, v[1] - 6)
        if self.on.get(9741) and won and self.cur is not None and self.cur.get("sin_kr") == "질투" and tg.get("질투 취약") < 3:
            self.raw("질투 취약", 1)
        s = self.cur
        if (self.L(9252) is not None and "N사 광신도" in self.assoc and rounds and tg.get("못") and s is not None
                and s.get("skill_type", "SKILL") == "SKILL" and not self.k.get(9252)):
            self.k[9252] = 1   # 못과 망치: [못]이 있는 대상과 기본 스킬로 합 진행 시 [출혈] 3 (스킬당 1회)
            self.raw("Laceration", 3, 0)
        if self.L(9416) is not None and won and rounds and s is not None and self.tag(s, "출혈"):
            self.raw("못", self.rnd.choice((2, 3)))   # 완전함: 출혈 스킬로 합 승리 시 [못] 2~3 (아군 누구나)
        kw += self._sum("clash", won, rounds)
        return kw

    # ── 코인 적중 ──
    def static(self, s, crit):
        """정적 배율 = 1 + 내성 몫 + 치명타 몫. 치명타 몫 0.2 (명경지수 0.7/1.0/1.5, 해진 삿갓 검계는 치명타 배율 x1.5)."""
        c = 0.0
        if crit:
            m = 1.2 if self.L(9070) is None else (1.7, 2.0, 2.5)[self.L(9070)]
            if self.on.get(9719) and "검계" in self.assoc:
                # 해진 삿갓 "치명타로 가하는 피해량이 1.5배 증가": 사용자 확인 규칙(2026-12-03) 'N배 증가'는 1.2배에 더함 -> 2.7배 (명경지수 ++ 와 같이면 4.0배)
                m += 1.5
            c = m - 1 + self._sum("crit", s)
        if self.cho and not self.tg.state.get("흐트러짐"):   # [초아광축전] 20당 자신의 공격에 한해 적의 모든 내성 +0.1 (최대 0.5, 흐트러짐 제외)
            c += min(0.5, (self.cho // 20) * 0.1)
        return 1 + self.res + self._sum("static", s) + c

    def crit_force(self, s):
        return bool(self.on.get(9719) and "검계" in self.assoc and self.me.get("Breath"))

    def coin_dmg(self, s, i):
        c = s["coins"][i]
        n = len(s["coins"])
        o = 0.0
        # 파괴 불가 코인: 데이터 표시뿐 아니라 시뮬이 설명문·정의·기프트로 바꾼 코인도 (sim 이 그 스킬의 unb_set 을 self.unb 에 넣음)
        # (2026-12-11 Gemini 대조: 남겨진 신탁·떼구름이 데이터 표시만 봤다)
        if c.get("unbreakable") or i in self.unb:
            if self.L(9257) is not None:
                o += 0.25
            if self.on.get(9785) and s.get("skill_type", "SKILL") == "SKILL":
                o += (0.8 if "흑운회" in self.assoc else 0.4) / n
        if s.get("skill_type", "SKILL") == "SKILL" and self.tag(s, "충전소모"):
            # 자율 작동식 관절·과충전된 배터리: 피해량 +(이 스킬로 소모한 [충전] 횟수 x 4)% (최대 40%).
            # 코인 적중 때 소모하는 인격(W사 2등급, 장미스패너 …)도 그 코인까지 소모한 양으로 (전에는 [사용시] 소모만)
            k = sum(1 for g in (9740, 9741) if self.on.get(g))
            if k:
                o += k * min(0.4, 0.04 * self.used_charge())
        o += self._sum("coin", s, i)
        return o

    def coin_hit(self, s, i, head, crit, d):
        """코인 적중 뒤. (직접 피해, 키워드 피해)."""
        me, tg = self.me, self.tg
        dd = kw = 0.0
        self.dealt += d
        self.k["dealt"] = self.k.get("dealt", 0.0) + d
        self.t["dealt_turn"] = self.t.get("dealt_turn", 0.0) + d
        if crit and not self.crit_turn:
            self.crit_turn = True
            if self.L(9070) is not None:
                self.lvl_next += (10, 12, 15)[self.L(9070)]
            if self.on.get(9098):
                self.poise_next = True
        if self.L(9033) is not None:
            self.raw("Burst", 5 if s.get("sin_kr") == "질투" else 3, 0)
        if self.L(9059) is not None and d > 0:
            self.raw("Sinking", 5 if s.get("sin_kr") == "탐식" else 3, 0)
        if self.L(9009) is not None and (self.tag(s, "화상위력") or s.get("sin_kr") == "색욕"):   # "[화상] 위력 또는 특수 화상을 부여하는 스킬"
            self.raw("Combustion", (3, 4, 4)[self.L(9009)], 0)
        if self.on.get(9717) and "흑운회" in self.assoc and not self.first_hit:
            self.raw("Laceration", 4, 4)
        self.first_hit = True
        if self.on.get(9729) and self.ia.get("진동부여") and me.state.get("속도", 0) - tg.state.get("속도", 0) >= 2 and tg.get("방어 레벨 감소") < 6:
            self.raw("방어 레벨 감소", 2)
        if self.L(9256) is not None and self.slot == 1 and crit and self.burst_skill < 2 and tg.get("Vibration"):
            kw += tg.get("Vibration") * 0.5 + self.burst_ev()
            tg.tick("Vibration")
            self.burst_skill += 1
        if self.L(9828) is not None and self.slot == 1 and self.tag(s, "탄환"):
            # 카포를 위하여 (편성 1번, 탄환 소모 스킬): 다음 턴 [신속] 3 (턴당 1회), 적중 시 진동 폭발·[진동] 횟수 1 소모 (턴당 2회),
            # 합 승리 후 적중 시 [화상]과 [진동]이 같이 있으면 위력 합만큼 분노 피해 (턴당 2회), 분노 공명 4 이상이면 적중 피해량 +30% (횟수 제한 없음)
            self.haste_next = max(self.haste_next, 3)
            if self.capo < 2 and tg.get("Vibration"):
                self.capo += 1
                kw += tg.get("Vibration") * 0.5 + self.burst_ev()
                tg.tick("Vibration")
            if self.k.get("won") and self.t.get("capo_d", 0) < 2 and tg.get("Combustion") and tg.get("Vibration"):
                self.t["capo_d"] = self.t.get("capo_d", 0) + 1
                dd += (tg.get("Combustion") + tg.get("Vibration")) * self.mult
            # 분노 공명 4 이상 (2026-12-11 공명 확률): 이 스킬이 분노면 그 스킬 포함, 아니면 분노 스킬을 낸 팀원 4명 이상
            p4 = self.resp("분노", 4, s) if s.get("sin_kr") == "분노" else self.resp("분노", 4)
            if self.t.setdefault(("res4", 9828), self.rnd.random() < p4):
                dd += d * 0.3
        if self.L(9296) is not None and self.cur is not None and not self.k.get("grief") and self.tsp() <= -20:
            # 대상 정신력 -20 이하 (tsp 가정, 전에는 절반의 확률). 스킬당 1회 (전에는 스킬 id 로 막아 같은 스킬을 잇달아 쓰면 두 번째부터 빠졌다)
            self.k["grief"] = 1
            kw += tg.get("Sinking") + (tg.get("Sinking", True) / 2 if s.get("atk_type_kr") == "관통" else 0)
        if (self.L(9296) is not None and self.owns(9296) and i == len(s["coins"]) - 1 and s.get("skill_type", "SKILL") == "SKILL"
                and (s.get("atk_weight") or 1) == 1):
            # 비통이 맺힌 검 [눈물로 벼려낸 검 로쟈 전용]: [깊은 눈물]을 소모한 기본 스킬의 마지막 코인 적중 -> 최종 피해량의 (소모량)% 오만 피해
            u = self.spent.get("깊은 눈물", 0)
            if isinstance(u, (int, float)) and u > 0:
                kw += d * u / 100
        if self.L(9200) is not None and "섕크 협회" in self.assoc and s.get("skill_type", "SKILL") == "SKILL" and d > 0 and GR.own_mark(self) \
                and self.q((9200, "표식"), 1):
            # 듀엘교본 3권: 섕크 협회 인격이 자신이 부여한 결투 선포·점혈·집중 공격을 보유한 적에게 기본 스킬로 피해를 주면
            # 다음 턴 [관통 피해량 증가] 2, [신속] 1 (인격 턴당 1회). 2026-12-07 관통 기프트 점검에서 추가
            me.add("관통 피해량 증가", 2, nxt=True)
            me.add("신속", 1, nxt=True)
        for r in self._each("hit", s, i, head, crit, d):
            if r:
                dd += r[0]
                kw += r[1]
        return dd, kw

    def attack_end(self, s):
        tg = self.tg
        kw = 0.0
        if self.cho is not None:
            # [초아광축전]: 자신의 스킬로 충전 횟수를 소모하면 소모량만큼 추가 소모 (부족하면 있는 만큼), 소모한 만큼 수치 증가 (최대 100)
            u = self.used_charge()
            if u:
                v = self.me.st.get(self.CH)
                extra = min(u, v[1]) if v else 0
                if extra:
                    v[1] -= extra
                    self.spent[self.CH] = self.spent.get(self.CH, 0) + extra
                self.cho = min(100, self.cho + u + extra)
        if self.on.get(9740) and self.tag(s, "충전소모") and s.get("skill_type", "SKILL") == "SKILL":
            self.charge_uses += 1
        if self.L(9704) is not None and self.dealt > 0:   # 실과 바늘: 매 턴 처음 피해를 준 스킬 (팀 중 누가 먼저든 비슷한 피해로 보고 이 스킬로)
            if not getattr(self, "_needle", False):
                self._needle = True
                self.raw("Laceration", int(self.dealt / 3), 0)   # 원문 (피해량/3): 내성 배율로 나누지 않는다
        me = self.me
        if (self.L(9827) is not None and self.dealt > 0 and self.tag(s, "출혈") and self.t.get(9827, 0) < 2
                and (me.state.get("체력%", 100) < 100 or getattr(me, "hp", 0) < self.t.get("hp0", 0))):
            # 가족의 원망: 출혈 스킬 공격 종료 시 체력 회복 (피해의 30%, 최대 20). 회복했으면 다음 턴 [공격 위력 증가] 1 (턴당 최대 2)
            self.t[9827] = self.t.get(9827, 0) + 1
            me.add("공격 위력 증가", 1, nxt=True)
        if self.L(9253) is not None:   # 회전 목마 모형: [혈찬] 소모 스킬은 소모한 만큼 공격 종료 시 더 소모 (있는 만큼)
            x = self.spent.get("혈찬", 0)
            x = min(int(x), me.get("혈찬")) if isinstance(x, (int, float)) else 0
            if x > 0:
                me.spend("혈찬", x)
                if self.note is not None:
                    self.note("혈찬", x)   # sim 의 소모 장부 ([누적 소모 혈찬], 패시브 "누적으로 N 소모할 때마다")
        kw += self._sum("aend", s)
        # '스킬 종료 시' 효과는 '공격 종료 시' 효과(aend) 뒤에 (2026-12-11 사용자 "로쟈 순록팀·장미스패너 뫼르소 수치 원인 찾아봐"):
        # 전에는 기프트 id 순서로 한 줄에 돌아 한 잔 더!(9254) 가 돌려준 [충전] 횟수를 하츠 파워드 쥬얼(9743) 이
        # '공격 종료 시 남은 횟수'로 다시 소모해, 마지막 코인에서 횟수를 전부 소모하는 장미스패너 뫼르소가 +75% 고정 피해를 받았다
        kw += self._sum("send", s)
        self.dealt = 0.0
        self.in_skill = False
        return kw

    def on_tburst(self):
        me = self.me
        self.burst_turn += 1
        if self.L(9024) is not None and self.t.get("eye", 0) < 3:   # 녹아내린 눈알: 폭발마다 다음 턴 [방어 레벨 감소] 5 (턴당 3회, 쌓임)
            self.t["eye"] = self.t.get("eye", 0) + 1
            self.def_stack += 5
        sb = self.skill_burst()
        # 상납된 시가 (엄지 3인): "자신의 스킬 효과로 [진동 폭발]이 발동되었다면 다음 턴 [공격 레벨 증가] 2 (턴당 3회)" (주어가 없어 모든 아군, 기프트 폭발 제외)
        if self.L(9283) is not None and self.on.get(9283) and sb and self.t.get("cigar", 0) < 3:
            self.t["cigar"] = self.t.get("cigar", 0) + 1
            self.lvl_next += 2
        # 르누아르 메종 슬랙스: 아군이 스킬로 진동 폭발 시 폭발마다 다음 턴 [공격 레벨 증가] (자신의 [충전] 위력 / 3) (턴당 최대 5, 특수 충전 포함)
        if self.L(9286) is not None and sb:
            v = min(me.get(self.CH) // 3, 5 - self.t.get("slacks_lv", 0))
            if v > 0:
                self.t["slacks_lv"] = self.t.get("slacks_lv", 0) + v
                self.lvl_next += v

    def tburst_dmg(self):
        """진동 폭발 때 기프트가 더 주는 직접 피해 (르누아르 메종 슬랙스)."""
        me = self.me
        x = self._sum("tburst")
        # 르누아르 메종 슬랙스: [충전] 위력 2 이상인 아군이 진동 폭발 시 (충전 위력 x 횟수) 질투 피해 (스킬당 2회, 1회 최대 100), 2번 주었으면
        # 다음 턴 대상 [속박] 3. [충전] 은 그 인격의 특수 충전 ([보존]·[맥동] …, self.CH). 턴 종료 폭우 같은 아군 아닌 폭발은 제외
        if self.L(9286) is not None and self.in_skill and me.get(self.CH) >= 2 and self.k.get("slacks", 0) < 2:
            self.k["slacks"] = self.k.get("slacks", 0) + 1
            x += min(100, me.get(self.CH) * me.get(self.CH, True))
            if self.k["slacks"] == 2:
                self.raw("속박", 3, nxt=True)
        return x

    def turn_end(self, turn):
        tg = self.tg
        kw = 0.0
        if not self.mate_pre:
            self._mates_cut(0)
        self._mates_cut(1)
        self._needle = False
        self._slacks = 0
        if self.nail:   # [못] 정의: 턴 종료 시 수치가 절반으로 감소 (소수점 버림): 1 이면 사라짐
            v = tg.st.get("못")
            if v:
                v[0] //= 2
                if not v[0]:
                    tg.st.pop("못", None)
        if self.on.get(9783) and "흑운회" in self.assoc and getattr(self.me, "hp", 0) < self.t.get("hp0", 0):
            self.me.add("신속", 2, nxt=True)   # 절경: 이번 턴 적에게 피해를 받은 흑운회 인격 다음 턴 [신속] 2
        if self.L(9055) is not None:   # 폭우: 턴 종료 [진동 폭발] (++ 2회): 덱 전체에 한 번 -> 출전 인원 몫
            for _ in range(2 if self.L(9055) == 2 else 1):
                if tg.get("Vibration"):
                    kw += (tg.get("Vibration") * 0.5 + self.burst_ev()) * self.share
        if self.L(9060) is not None and tg.get("Burst"):   # 쾌감: (파열 위력 x 횟수(최대 5/7/10)) 탐식 피해
            kw += tg.get("Burst") * min(tg.get("Burst", True), (5, 7, 10)[self.L(9060)]) * self.share
        if self.L(9045) is not None and tg.get("Combustion"):   # 불꽃의 편린
            lv = self.L(9045)
            n = min(tg.get("Combustion", True) // 2, (5, 7, 10)[lv])
            if n:
                kw += tg.get("Combustion") * n * self.share
                tg.tick("Combustion", n)
                self.def_next = max(self.def_next, min(n, (3, 5, 8)[lv]))
        if self.on.get(9098) and not self.poise_next and self.rnd.random() < 0.5:
            self.poise_next = True   # 복주머니: 다른 [호흡] 아군의 치명타 (턴 절반, 가정)
        if self.on.get(9740) and self.me.get(self.CH, True) and self.charge_uses:
            # 자율 작동식 관절: 이번 전투 충전 소모 기본 공격 횟수만큼 다음 턴 [신속] (최대 2), [피해량 증가] (최대 3)
            # (예전에는 스킬 위력 때 +10%/회 를 한 번 더 더해 두 번 셌다)
            self.me.add("신속", min(2, self.charge_uses), nxt=True)
            self.me.add("피해량 증가", min(3, self.charge_uses), nxt=True)
        if self.L(9067) is not None and not self.stg_seen and tg.state.get("흐트러짐"):
            self.stg_seen = True
            self.vuln_next = 0.2
        kw += self._sum("end", turn)
        self.in_skill = False
        return kw

    def on_burn(self, pot):
        """대상 [화상] 발동: 달궈진 놋쇠 ([화상] 위력 x 1/1/1.5 분노 피해)."""
        x = self._sum("burn", pot) if pot else 0.0
        if self.L(9267) is not None and pot:
            x += pot * (1.5 if self.L(9267) == 2 else 1.0)
        return x

    def pool_income(self, inc):
        """[혈찬] 생산 배율: 회전 목마, 가족의 원망 각 2배."""
        m = 1
        for g in (9253, 9827):
            if self.L(g) is not None:
                m *= 2
        return inc * (m - 1)
