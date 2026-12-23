"""거울 던전 기프트를 시뮬레이터에 넣어 인격별·덱별로 기프트 있음/없음 피해를 잰다 (2026-12-04 사용자
"인격, 조합별로 기프트 영향을 판정해서 점수, 평균딜, 최종딜 등등으로 내도록", "인격마다. 조합마다, 소속마다 전부 다른법이니 / 방식은 알아서 결정해").

덱: deck_picks.json 의 덱마다 출전 7명을 그 덱의 기프트 묶음을 들고 / 없이 돌린다 (같은 난수 씨앗).
    묶음 (2026-12-04 사용자 "편성으로 덱을 구성했을때 이 덱이 얼마나 강할지 보여주는 척도", "거울던전 기준으로 했을때 기프트 점수랑 개수, 티어에
    제한을 두지말아봐"): 칸 수·개수·등급·시작 기프트 제한 없이, 시뮬에 효과가 있는 현재 기프트 중 덱에 맞는 것 전부를 ++ 로 (all_in).
    2026-12-07 사용자 결정 "스킬 교체 + 덱 키워드 묶음": 덱에 맞는 것 = 덱 키워드(fams) 기프트 + 범용·참격·관통·타격 (ALWAYS).
    그 전(12-04~12-07)에는 키워드를 가리지 않아 43개 덱이 모두 같은 266개를 들었고, 덱 기프트 몫의 3분의 1(중앙)이 그 덱이 쓰지 않는 키워드에서 왔다.
    인격은 거울 던전 상점 스킬 교체를 한 번 한 스킬 덱으로 돈다 (sim.py 가 고른 교체, data/md_swap.json, sim.md_ident).
    2026-12-04 사용자 "거울던전에서 상태가 99가 되어도 그 대미지는 주된 대미지가 아니야 / 오히려 기프트를 이용해서 딜을 넣는게 더 유용할테지":
    덱 키워드가 아닌 키워드 기프트도 전부 넣는다 (예전에는 뺐음). 빼던 까닭(그 키워드를 거는 인원이 없는 덱도 기프트만으로 대상 상태가 99)은
    인격 시뮬이 대상 [파열]·[침잠]·[출혈] 횟수를 자기 타격으로만 줄인 탓이라 giftfx.SHARED 로 고쳤다 (다른 팀원도 같이 줄임).
    fams = 덱 키워드 = deck_picks keys + 그 키워드를 거는 출전 인원 3명 이상.
    조합 결과와 그 재료는 같이 들 수 없어 (게임 규칙) 결과를 들고 재료를 뺀다 (재료가 가장 적게 겹치는 조합법 하나, "다음 중 N개" 조합도).
    이 덱에서 효과가 꺼지는 조합 결과(화상 5인 조건 등, 출전 인원 누구에게도 장부 효과가 안 걸림)는 들지 않고 재료를 그대로 든다 (2026-12-07).
    기프트 효과는 giftfx.GiftRun: 인격의 스킬·소속, 덱의 팀원 속성·소속 인원, 편성 1·2번 전용 효과를 따진다.
    팀 키워드 공급도 덱 맥락으로: 자기 키워드는 같은 키워드 팀원 수 / 4 배, 적중마다 터지는 [파열]·[침잠]은 팀원이 걸면 자기 키워드가 아니어도 (진동은 진동 폭발을 쓰는 인격만).
    턴 종료 [화상] 발동은 대상에 한 번이라 (자신 + 화상 팀원) 수로 나눈 몫만 (기본 시뮬 sim.json 은 인격마다 전부 셈).
편성 순서 (2026-12-04 사용자 "최적의 출전 순서를 정해야돼 / 에고 기프트에서는 출전 순서에 따른 영향도 줄테니까"): 편성 N번 전용 기프트
    (1번 백자연적·피안개, 1·2번 톱니바퀴 태엽, 5·6번 바이올린, 7번 불 꺼진 랜턴 …)와 롤모델(편성 순서가 가장 느린 해결사)이 있으므로,
    맥락·묶음마다 출전 자리 x 편성 번호 1~7 (x 가장 느린 해결사인가) 8턴 피해를 SEARCH_TRIALS 회로 재고, 7자리 순열 전부 중
    합이 가장 큰 순서를 고른다 (best_order). 범용만 묶음도 따로 고른다. 그 순서로 TRIALS 회 다시 돌린 값이 결과.
인격: 덱과 상관없는 단독 맥락 (solo_ctx, 2026-12-07): 자기 키워드 기프트 + 범용·공격 유형, 키워드 속성과 자기 소속은 5명 몫, 같은 키워드 팀원 4명 공급.
범용 기프트만 (현재 범용 기프트 중 시뮬에 효과가 있는 것 전부 ++) 든 경우도 같은 맥락으로 돌려 기준값 c0 를 잡는다.
출력 data/gift_sim.json. 점수 반영은 score.py (K = 덱 시너지에서 쓰는 log 시뮬 피해 -> 인격 점수 기울기):
  인격 거울 던전 점수 = 종합 점수 + 스킬 교체 몫 + mirror_gift_share x K x (ln 기프트 배율 − c0) (score.mirror_points, 2026-12-23)
  덱 기프트 지원 = gift_weight x K x (출전 평균 ln 기프트 배율 − c0)
기프트 배율 = (기프트 있음 8턴 피해 x (1 + 보스 체력 비율 고정 피해 / 0.9)) / 기프트 없음 8턴 피해.
  보스는 8턴에 체력 90% 를 잃는다고 보므로(sim_state.boss_hp_end) 최대 체력 x% 고정 피해 = 팀 8턴 피해의 x/0.9.
"""
import collections
import hashlib
import itertools
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim as S  # noqa: E402
import giftval as GVAL  # noqa: E402
import giftfx as GF  # noqa: E402
import giftreg as GR  # noqa: E402
import par as PAR  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
S5 = ("Laceration", "Burst", "Vibration", "Combustion", "Sinking")
ATTR = {"Laceration": ("출혈부여",), "Burst": ("파열부여", "파열"), "Vibration": ("진동부여",), "Combustion": ("화상부여",), "Sinking": ("침잠부여", "침잠부여2")}
TRIALS = 200
SEARCH_TRIALS = 60   # 편성 순서 찾기용 시행 수 (자리마다 같은 난수 씨앗이라 자리끼리 비교는 덜 흔들림)
# 편성 자리 인격이 팀원에게 주는 효과: 기프트 id -> 편성 번호. 그 기프트가 짚는 인격(gifts.json identities)이 그 번호에 서면
# 팀원 피해가 달라지므로 순서 찾기에서 따로 잰다 (2026-12-04 사용자 "가주 후보 … 6번에 있어야 특별 에고기프트를 받을텐데":
# 절차탁마는 6번 가주 후보가 파열 스킬로 합 승리하면 모든 아군 다음 턴 [공격 레벨 증가] 3, [신속] 1)
AURA = {9825: 6}
W = {}
# 키워드 기프트 묶음 -> 그 키워드를 거는 인격 속성 (giftval.ident_attr). 덱 keys 에 없어도 출전 인원 3명 이상이 걸면 덱에 맞는 것으로
FAM = {"출혈": ("출혈부여",), "화상": ("화상부여",), "진동": ("진동부여",), "파열": ("파열부여", "파열"), "침잠": ("침잠부여", "침잠부여2"),
       "충전": ("충전획득", "충전소모"), "호흡": ("호흡획득",)}
ALWAYS = ("범용", "참격", "관통", "타격")
# 묶음에 넣지 않는 기프트: 효과가 덱 피해를 깎아 거울 던전 덱에서 고르지 않는 것 (2026-12-07 출혈 기프트 수정).
# 흰 목화는 흐트러진 적을 풀어 주는 대신 [출혈]을 주는데, 흐트러짐 피해 배율·보스 공격 쉼(PR #5)을 잃어 출혈 기프트를 드는 덱 19개의 8턴 피해가 4.4~7.6% 준다 (시행 1000회)
AVOID = {9020: "흰 목화: 흐트러진 적을 풀어 흐트러짐 피해를 잃음"}
FAM_MIN = 3


def load():
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    W["idx"] = {x["id"]: x for x in json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))}
    W["rows"] = {r["id"]: r for r in json.load(open(os.path.join(D, "metrics.json"), encoding="utf-8"))["identities"]}
    W["defs"] = S.load_defs()
    S.TEAM_KW_SUPPLY_BY.clear()
    S.TEAM_KW_SUPPLY_BY.update({k: tuple(v) for k, v in json.load(open(os.path.join(D, "sim_team_supply.json"), encoding="utf-8")).items()})
    S.TEAM_NEG_BY.clear()
    S.TEAM_NEG_BY.update(json.load(open(os.path.join(D, "sim_team_neg.json"), encoding="utf-8")))
    S.ALLY_SUP.clear()
    S.ALLY_SUP.update({int(k): v for k, v in json.load(open(os.path.join(D, "sim_ally_supply.json"), encoding="utf-8")).items()})
    S.NEVER.clear()
    for o in json.load(open(os.path.join(D, "sim.json"), encoding="utf-8")):
        if o.get("sim_never"):
            S.NEVER[o["id"]] = set(o["sim_never"])
    W["GV"] = GVAL.Bundler(D, cfg.get("deck", {}).get("gift", {}))
    W["decks"] = json.load(open(os.path.join(D, "deck_picks.json"), encoding="utf-8"))
    GV = W["GV"]
    W["kw"] = {r["id"]: r["keyword"] for r in GV.rows}
    W["name"] = {r["id"]: r["name"] for r in GV.rows}
    W["eff"] = sorted(GF.COVERED & set(W["kw"]))   # 시뮬에 효과가 있는 현재 기프트
    gj = {g["id"]: g for g in json.load(open(os.path.join(D, "gifts.json"), encoding="utf-8"))["gifts"] if g["current"]}
    W["mix"] = {g: [(n, set(nms)) for n, nms in x["recipe_mixed"]] for g, x in gj.items() if x.get("recipe_mixed")}   # "다음 중 N개" 조합
    W["mds"] = S.load_md_swap(D)   # 거울 던전 스킬 교체 (인격 id -> 스킬 덱 장수)
    W["dead"] = {}
    W["sup_ctx"] = {}   # 맥락 -> 팀 키워드 공급 (단독 맥락만)


def families(keys, T):
    """덱에 맞는 키워드 기프트 묶음: 덱 키워드 + 그 키워드를 거는 출전 인원이 FAM_MIN 명 이상인 키워드."""
    return sorted((set(keys or ()) & set(FAM)) | {f for f, at in FAM.items() if max(T.get(a, 0) for a in at) >= FAM_MIN})


def live(g, team, T, ta, held=()):
    """조합 결과 g 가 이 덱에서 효과가 있는가: 출전 인원 중 한 명이라도 장부 효과가 걸리면 참.
    장부 2(giftreg) 기프트는 덱 조건(5인·소속 3인 등)이 안 맞으면 훅을 하나도 내지 않는다. 장부 1(giftfx) 은 on[g] 가 거짓이면 꺼짐.
    편성 번호 조건으로 꺼질 수도 있어 번호 없이 꺼지면 1~7번을 다 본다.
    본국검보(9280)를 같이 들면 S사 인격 하나를 검계로 세므로 (giftfx.GiftRun.bonguk_s) 검계 3인 조건을 그것까지 넣어 본다."""
    bun = [[g, 2]] + ([[9280, 2]] if 9280 in held and g != 9280 else [])
    if g in GF.ENCODED:
        for i in team:
            for p in parts(i):
                G = GF.GiftRun(W["idx"][p], bun, collections.Counter(T), team_assoc=ta)
                if G.on.get(g, True):
                    return True
        return False
    if g not in GR.REG:
        return True
    for i in team:
        for p in parts(i):
            for sl in (None, 1, 2, 3, 4, 5, 6, 7):
                G = GF.GiftRun(W["idx"][p], bun, collections.Counter(T), slot=sl, team_assoc=ta, info={"fixer_last": False})
                if any(G.H.get(nm) for nm in GR.REG[g](G, 2, g) or {}):
                    return True
    return False


def resolve(ids, team=None, T=None, ta=None, log=None):
    """조합 결과와 재료를 같이 들 수 없다 (giftval.Bundler.ok 와 같은 규칙: 조합법마다 재료가 하나라도 있으면 안 됨).
    결과를 들고, 지금 든 재료가 가장 적게 겹치는 조합법 하나의 재료를 뺀다. 재료가 다시 조합 결과인 경우를 위해 깊은 조합부터.
    2026-12-07: team(덱 맥락)을 주면 이 덱에서 효과가 꺼지는 조합 결과는 들지 않고 재료를 남긴다 (live, 화상 점검 "꺼진 5인 조합 결과가 재료를 뺌").
    "다음 중 N개" 조합(달의 기억: 조각 7개 중 2개 + 기억 3개 중 3개)도 결과를 들면 재료를 뺀다: 묶음 밖 재료(시뮬 효과 없음 등)를 먼저 썼다고 보고
    모자란 만큼만 든 재료에서 (관통·타격 점검 "구멍난 기억·달의 기억 같이 듦")."""
    GV = W["GV"]
    nm, idn = W["name"], {v: k for k, v in W["name"].items()}
    held = set(ids)
    if team is not None:
        for r in sorted(r for r in held if r in GV.recipe or r in W["mix"]):
            if not live(r, team, T, ta, held):
                held.discard(r)
                if log is not None:
                    log.append(r)

    def depth(r, seen=()):
        if r not in GV.recipe or r in seen:
            return 0
        return 1 + max((depth(idn[n], seen + (r,)) for rc in GV.recipe[r] for n in rc if n in idn), default=0)
    for r in sorted((r for r in held if r in GV.recipe), key=lambda r: -depth(r)):
        if r not in held:
            continue
        hn = {nm[g] for g in held}
        if all(rc & hn for rc in GV.recipe[r]):
            rc = min(GV.recipe[r], key=lambda rc: (len(rc & hn), sorted(rc)))
            held -= {idn[n] for n in rc if n in idn}
    for r in sorted(r for r in held if r in W["mix"]):
        for n, names in W["mix"][r]:
            have = sorted(idn[x] for x in names if x in idn and idn[x] in held)
            need = max(0, n - (len(names) - len(have)))
            held -= set(have[:need])
    return sorted(held)


def all_in(fams=None, team=None, T=None, ta=None, log=None):
    """제한 없는 묶음 [[id, 2], ...]: 덱 키워드(fams) + 범용·참격·관통·타격 기프트 중 시뮬에 효과가 있는 것 전부 ++ (개수·등급 제한 없음).
    단계 2 는 '가장 높은 단계': 강화 단계가 없는 기프트(원본 upgradeDataList 가 기본 하나, 4등급 조합 결과·5등급 등)는 장부가 단계 값을 고르지 않아 기본 효과
    (2026-12-11 Gemini 검토 20번, tests/test_gift_md_gemini.py).
    fams 가 None 이면 모든 키워드 (2026-12-04~12-07 규칙, 비교용). team 을 주면 이 덱에서 꺼지는 조합 결과는 빼고 재료를 남긴다.
    AVOID(덱 피해를 깎는 기프트)는 넣지 않는다."""
    ok = set(ALWAYS) | (set(FAM) if fams is None else set(fams))
    return [[g, 2] for g in resolve((g for g in W["eff"] if W["kw"][g] in ok and g not in AVOID), team, T, ta, log)]


def parts(i):
    return [int(p) for p in str(W["rows"].get(i, {}).get("pair_ids") or i).split("/")]


def supply_for(i, team):
    """덱 맥락 팀 키워드 공급 {키워드: 배율}."""
    IA = W["GV"].IA
    x = W["idx"][i]
    own = {S.KW[k] for k in (x.get("keywords_kr") or []) if S.KW.get(k) in S5}
    out = {}
    for k in S5:
        mates = min(6, sum(1 for j in team if j != i and any(IA.get(j, {}).get(a) for a in ATTR[k])))
        if not mates:
            continue
        if k in own or k in ("Burst", "Sinking") or (k == "Vibration" and IA.get(i, {}).get("진동폭발")):
            out[k] = round(mates / 4, 3)
    return out


KW_ATTRS = {a for at in FAM.values() for a in at}


def hand_avg():
    """죄악마다 인격 하나의 손패(2장)에 그 죄악 공격 스킬이 있을 확률의 전체 인격 평균 (없는 인격은 0)."""
    if "hand_avg" not in W:
        IA = W["GV"].IA
        tot = collections.Counter()
        for a in IA.values():
            for k in a:
                if k.startswith(GVAL.HAND):
                    tot[k.split(":")[1]] += float(k.rsplit(":", 1)[1])
        W["hand_avg"] = {sn: v / max(1, len(IA)) for sn, v in sorted(tot.items())}
    return W["hand_avg"]


def solo_ctx(i):
    """단독 맥락 (T, ta, sup): 키워드 속성(FAM)은 5명 몫(자기 키워드 덱 가정, 기본 시뮬의 같은 키워드 팀원 4명과 같은 뜻), 자기 소속도 5명
    (인격 기본 점수가 소속 의존 줄을 충족으로 세고 덱에서만 할인하는 것과 같은 뜻, score.py dep_score), 그 밖의 덱 속성은 자기 하나.
    팀 키워드 공급은 같은 키워드 팀원 4명 (supply_for 의 4/4 = 1배)."""
    T = collections.Counter(W["GV"].deck_attr(parts(i)))
    # 곁다리 키워드(스킬 덱 절반이 안 되는 스킬에만 붙은 계열, giftval.side_fams)는 자기 키워드 덱이 아니라 5명 몫으로 늘리지 않는다 (2026-12-12 LCCB 료슈)
    side = set().union(*[GVAL.side_fams(W["idx"][p], FAM) for p in parts(i)])
    keep = {a for f, at in FAM.items() if f not in side for a in at}
    for a in (KW_ATTRS & keep) | {"파열호흡"}:   # 파열호흡: 물 속의 달 인원 셈 (파열 또는 호흡 인격, giftval.ident_attr)
        if T.get(a):
            T[a] = 5
    # 공명 조건 (2026-12-11 Gemini 검토 22번, GiftRun.resp): 팀원 손패 죄악은 덱마다 달라 단독 맥락은 평균 인격 팀원 (TEAM_N - 자기 자리) 명으로 본다.
    # 공명은 같은 죄악 스킬 2개 이상, 완전 공명은 3개 이상이라 자기 하나로는 켜지지 않는다
    for sn, q in hand_avg().items():
        T[f"{GVAL.HAND}{sn}:{q:.3f}"] += GF.TEAM_N - len(parts(i))
    IA = W["GV"].IA
    own = {S.KW[k] for k in (W["idx"][i].get("keywords_kr") or []) if S.KW.get(k) in S5}
    side_en = {S.KW[f] for f in side if S.KW.get(f) in S5}
    sup = {k: 1.0 for k in S5 if any(IA.get(i, {}).get(a) for a in ATTR[k]) and k not in side_en
           and (k in own or k in ("Burst", "Sinking") or (k == "Vibration" and IA.get(i, {}).get("진동폭발")))}
    return dict(T), {a: 5 for a in team_assoc(parts(i))}, sup


def formed(d, T):
    """덱 맥락 T 에 편성 12명(출전 + 대기) 키워드 속성 수를 GF.FORMED 머리로 더한다: "대기 인원 포함" 조건 (먹장구름 6인·10인, GiftRun.formed).
    없으면 GiftRun 이 출전 비율로 늘려 본다 (단독 맥락)."""
    if d.get("bench"):
        A = W["GV"].deck_attr(list(d["team"]) + list(d["bench"]))
        T.update({GF.FORMED + a: A.get(a, 0) for a in KW_ATTRS | {"파열호흡"}})   # 파열호흡: 거울 속의 꽃·물 속의 달 (2026-12-11)
    return T


def deck_info(d):
    """덱 맥락의 편성 사실 (GiftRun.info): 대기 5명 소속 수 ("대기 인원에 … 소속이 4명 이상", "대기 인원 포함"), 편성 12명 id
    (역린: 매화첨 홍원 군주, 비어있는 검좌대 같은 손가락 아비·제자). 2026-12-11 기프트 Gemini 대조: 전에는 출전 비율로 짐작하거나 뺐다."""
    bench = list(d.get("bench") or [])
    return {"bench_assoc": team_assoc(bench), "formed": sorted(set(d["team"]) | set(bench))}


def seats(team):
    """출전 자리: 인격 하나가 한 자리, 짝 인격(두 수감자)은 두 자리 (i, 0), (i, 1)."""
    out = []
    for i in team:
        n = len(parts(i))
        out += [i] if n == 1 else [(i, k) for k in range(n)]
    return out


def entry(seat):
    return seat[0] if isinstance(seat, tuple) else seat


def is_fixer(i):
    return bool(W["GV"].IA.get(i, {}).get("해결사"))


def entry_slots(seat_slot):
    """{자리: 편성 번호} -> {출전 인격: 번호 (짝 인격은 [번호, 번호])}."""
    out = {}
    for st, n in seat_slot.items():
        if isinstance(st, tuple):
            out.setdefault(st[0], [None] * len(parts(st[0])))[st[1]] = n
        else:
            out[st] = n
    return out


def best_order(team, f, fa=None, hold=None):
    """편성 순서 고르기 (2026-12-04 사용자 "최적의 출전 순서를 정해야돼 / 에고 기프트에서는 출전 순서에 따른 영향도 줄테니까").
    f[(자리, 번호, 가장 느린 해결사인가)] = 그 자리 인격의 8턴 피해. 자리마다 효과는 자기 번호와 '편성 순서가 가장 느린 해결사'(롤모델)만
    따지므로 팀 피해 = 자리별 피해의 합이고, 7자리 순열 5040개를 모두 보고 합이 가장 큰 순서를 고른다 (같으면 원래 순서).
    hold = (자리, 번호): 그 자리 인격이 그 번호에 서면 팀원에게 효과(AURA)를 주고, 그때 팀원 피해는 fa (같은 열쇠)."""
    import itertools
    st = seats(team)
    fx = [i for i in team if is_fixer(i)]
    multi = len(fx) >= 2
    best, arg = None, None
    for perm in itertools.permutations(range(1, len(st) + 1)):
        sl = dict(zip(st, perm))
        last = None
        if multi:
            es = entry_slots(sl)
            last = max(fx, key=lambda i: max(es[i]) if isinstance(es[i], list) else es[i])
        on = hold is not None and sl.get(hold[0]) == hold[1]
        v = sum((fa if on and x != hold[0] else f).get((x, sl[x], multi and entry(x) == last), 0.0) for x in st)
        if best is None or v > best + 1e-9:
            best, arg = v, sl
    return arg


def fixer_last(team, slots):
    """편성 순서가 가장 느린 해결사 (롤모델). slots: {출전 인격: 번호 (짝 인격은 [번호, ...])}."""
    fx = [j for j in team if is_fixer(j)]
    key = lambda j: max(slots[j]) if isinstance(slots.get(j), list) else slots.get(j, 0)
    return max(fx, key=key) if len(fx) >= 2 else None


def team_assoc(team):
    return dict(collections.Counter(a for j in team for a in (W["idx"][j].get("associations_kr") or [])))




def job(args):
    """(자리, 묶음 또는 None, T, 편성 번호, 소속 인원, 공급, 맥락 사실[, 시행 수]) -> 시뮬 결과 (짝 인격은 평균).
    자리는 인격 id 또는 (짝 인격 id, 몇 번째) 하나, 짝 인격 id 에 번호가 [번호, 번호] 면 수감자마다 자기 번호."""
    i, bundle, T, slot, ta, sup, info = args[:7]
    trials = args[7] if len(args) > 7 else TRIALS
    rid = entry(i)
    ps = [parts(rid)[i[1]]] if isinstance(i, tuple) else parts(rid)
    outs, fired = [], collections.Counter()
    for k, p in enumerate(ps):
        x = S.md_ident(W["idx"][p], W["mds"].get(p))   # 거울 던전 스킬 교체 1회 (sim.py, data/md_swap.json)
        sl = slot[k] if isinstance(slot, (list, tuple)) else slot
        # 기프트 없음도 빈 묶음 GiftRun 으로 돌린다: 정적 배율·화상 몫 셈이 기프트 있음과 같게
        G = GF.GiftRun(x, bundle or [], collections.Counter(T), slot=sl, team_assoc=ta, info=info)
        G.burn_w = 1 / (1 + 4 * sup.get("Combustion", 0)) if "Combustion" in sup else 1.0
        G.sup = set(sup)
        r = S.run_identity(x, W["rows"].get(rid, {}), "boss", W["defs"], seed=p, trials=trials, supply=dict(sup), gifts=G)
        if r:
            outs.append((r, G.hp_frac))
            fired.update({g: v / (S.scaled(trials) * len(r["sim_curve"])) for g, v in G.fired.items()})
    if not outs:
        return None
    n = len(outs)
    curve = [sum(o[0]["sim_curve"][t] for o in outs) / n for t in range(len(outs[0][0]["sim_curve"]))]
    return {"avg": sum(o[0]["sim_total"] for o in outs) / n, "kw": sum(o[0]["sim_kw"] for o in outs) / n,
            "curve": curve, "hp_frac": outs[0][1], "clash": sum((o[0]["sim_clash"] or 0) for o in outs) / n,
            "fired": {g: v / n for g, v in fired.items()}}   # 턴마다 팀원 효과가 일어난 비율


def run_jobs(name, keys, jobs):
    """job 을 프로세스 여러 개로 (par.pmap). 지난 실행에서 오래 걸린 작업부터 나눠 주고(순서만, 값은 같음),
    fork 가 없는 곳(윈도우)은 작업자마다 load() 로 같은 입력을 다시 읽어 spawn 으로 돈다."""
    hk = [hashlib.md5(k.encode("utf-8")).hexdigest()[:16] for k in keys]
    costs = PAR.load_cost("giftsim_" + name)
    tm = []
    out = PAR.pmap(job, [jobs[k] for k in keys], cost=[costs.get(h, 0.0) for h in hk] if costs else None, init=load, times=tm)
    PAR.save_cost("giftsim_" + name, dict(zip(hk, tm)))
    return out


def key_of(a):
    i, bundle, T, slot, ta, sup, info = a[:7]
    return json.dumps([i, a[7] if len(a) > 7 else TRIALS, bundle, sorted(T.items()) if bundle is not None else None, slot if bundle is not None else None,
                       sorted(ta.items()) if bundle is not None else None, sorted(sup.items()), sorted(info.items()) if bundle is not None else None],
                      ensure_ascii=False)


def main():
    load()
    GV, rows, decks = W["GV"], W["rows"], W["decks"]
    miss = GF.coverage(W["kw"])
    if miss:
        print("[giftsim] 장부에 없는 현재 기프트 (효과도 시뮬 밖 사유도 없음):", miss)
    floor = [[g, 2] for g in resolve(g for g in W["eff"] if W["kw"][g] == "범용")]
    ctx = {}    # 맥락 이름 -> (team, bundle, T, None, ta, fams); 편성 순서는 아래 best_order 로 정해 slots 에
    dinfo = {}  # 맥락 이름 -> 덱 편성 사실 (deck_info)
    for d in decks:
        T = formed(d, dict(GV.deck_attr(d["team"], (d.get("ego") or {}).get("loadout"))))
        fm = families(d.get("keys"), T)
        ta = team_assoc(d["team"])
        lg = W["dead"].setdefault("deck:" + d["key"], [])
        b = all_in(fm, d["team"], T, ta, lg)
        ctx["deck:" + d["key"]] = (d["team"], b, T, None, ta, fm)
        dinfo["deck:" + d["key"]] = deck_info(d)
    # 인격의 맥락 (2026-12-07 사용자 "인격표는 혼자서 체급을 측정하는 지표로써 보면 될거같애 / 덱은 얼마나 인격들이 시너지는 내는가 정도로만"):
    # 덱과 상관없는 단독 맥락 (solo). 전에는 그 인격이 출전하는 거울 1위 덱(없으면 바꿔 넣은 덱)에서 재서 인격 기프트 몫의 56% 가 어느 덱이냐로 갈렸다.
    home = {}
    for i in rows:
        if i not in W["idx"]:
            continue
        T, ta, sup = solo_ctx(i)
        fm = families(None, T)
        nm = f"solo:{i}"
        b = all_in(fm, [i], T, ta, W["dead"].setdefault(nm, []))
        ctx[nm] = ([i], b, T, None, ta, fm)
        W["sup_ctx"][nm] = sup
        home[i] = (nm, "단독 (자기 키워드 덱 가정: 자기 키워드 기프트 + 범용·공격 유형, 같은 키워드 팀원 4명 공급, 자기 소속 5명, 편성 번호 1~7 평균)")
    # 편성 순서: 맥락마다 묶음(전부, 범용만)별로 자리 x 번호(x 가장 느린 해결사인가) 8턴 피해를 SEARCH_TRIALS 로 재고 합이 가장 큰 순서
    # 작업자 수는 par.procs() (LIMBUS_PROCS > SIM_PROCS > CPU 수). 2026-12-11 전에는 8 개 상한이라 32코어에서도 8 개만 돌았다.
    sjobs, sidx = {}, collections.defaultdict(dict)
    for c, (team, b, T, _, ta, fm) in ctx.items():
        fx = [j for j in team if is_fixer(j)]
        multi = len(fx) >= 2
        st_ = seats(team)
        solo = c.startswith("solo:")
        for gift, bun in (("deck", b), ("floor", floor)):
            for st in st_:
                e = entry(st)
                sup = W["sup_ctx"][c] if solo else supply_for(e, team)
                for n in range(1, (7 if solo else len(st_)) + 1):
                    for fl in ((False, True) if multi and e in fx else (False,)):
                        a = (st, bun, T, n, ta, sup, {"fixer_last": fl, **dinfo.get(c, {})}, SEARCH_TRIALS)
                        k = key_of(a)
                        sjobs[k] = a
                        sidx[(c, gift)][(st, n, fl)] = k
    sk = list(sjobs)
    print(f"[giftsim] 편성 순서 찾기 {len(sk)}건 (맥락 {len(ctx)}개 x 묶음 2 x 자리 x 번호, 시행 {S.scaled(SEARCH_TRIALS)}회)")
    sres = dict(zip(sk, run_jobs("search", sk, sjobs)))

    def v8(r):
        return sum(r["curve"]) * (1 + r["hp_frac"] / 0.9) if r else 0.0
    # 팀원에게 효과를 주는 자리(AURA): 그 인격이 그 번호일 때 일으키는 비율을 위 찾기 시뮬에서 재고, 팀원을 그 효과를 받는 채로 다시 잰다
    hold, ajobs, aidx = {}, {}, collections.defaultdict(dict)
    for c, (team, b, T, _, ta, fm) in ctx.items():
        if not c.startswith("deck:"):
            continue
        bid = {g for g, _ in b}
        for g, n6 in AURA.items():
            hs = [st for st in seats(team) if g in bid and not isinstance(st, tuple) and st in GR.owners(g)]
            r = sres.get(sidx[(c, "deck")].get((hs[0], n6, False))) if hs else None
            p = round(r["fired"].get(g, 0.0), 3) if r else 0.0
            if p <= 0 or (c, "deck") in hold:
                continue
            hold[(c, "deck")] = (hs[0], n6, {g: p})
            fx = [j for j in team if is_fixer(j)]
            st_ = seats(team)
            for st in st_:
                if st == hs[0]:
                    continue
                for n in range(1, len(st_) + 1):
                    for fl in ((False, True) if len(fx) >= 2 and entry(st) in fx else (False,)):
                        a = (st, b, T, n, ta, supply_for(entry(st), team), {"fixer_last": fl, "aura": {g: p}, **dinfo.get(c, {})}, SEARCH_TRIALS)
                        k = key_of(a)
                        ajobs[k] = a
                        aidx[(c, "deck")][(st, n, fl)] = k
    if ajobs:
        ak = list(ajobs)
        print(f"[giftsim] 팀원에게 효과를 주는 자리 {len(hold)}개 맥락: 팀원 다시 재기 {len(ak)}건")
        sres.update(zip(ak, run_jobs("aura", ak, ajobs)))
    slots = {cg: entry_slots(best_order(ctx[cg[0]][0], {sf: v8(sres[k]) for sf, k in m.items()},
                                        {sf: v8(sres[k]) for sf, k in aidx[cg].items()}, hold[cg][:2] if cg in hold else None))
             for cg, m in sidx.items() if not cg[0].startswith("solo:")}
    for cg, m in sidx.items():   # 단독 맥락: 자리마다 가장 좋은 편성 번호 (짝 인격은 서로 다른 번호 둘)
        if cg[0].startswith("solo:"):
            st_ = seats(ctx[cg[0]][0])
            best_ = max(itertools.permutations(range(1, 8), len(st_)), key=lambda ns: (sum(v8(sres[m[(x, n, False)]]) for x, n in zip(st_, ns)), [-n for n in ns]))
            slots[cg] = entry_slots(dict(zip(st_, best_)))
    gain_ord = {}   # 정한 순서가 원래(편성 목록) 순서보다 나은 몫 (전부 묶음, 찾기 시행 기준)
    for c, (team, *_r) in ctx.items():
        if c.startswith("deck:"):
            st_ = seats(team)
            m = sidx[(c, "deck")]
            fx = [j for j in team if is_fixer(j)]
            o_sl = entry_slots(dict(zip(st_, range(1, len(st_) + 1))))
            def tot(sl):
                last = fixer_last(team, sl)
                es = {x: (sl[entry(x)][x[1]] if isinstance(x, tuple) else sl[x]) for x in st_}
                h = hold.get((c, "deck"))
                on = h is not None and es.get(h[0]) == h[1]
                return sum(v8(sres[(aidx[(c, "deck")] if on and x != h[0] else m)[(x, es[x], len(fx) >= 2 and entry(x) == last)]]) for x in st_)
            gain_ord[c] = tot(slots[(c, "deck")]) / max(1e-9, tot(o_sl)) - 1
    go = list(gain_ord.values())
    print(f"[giftsim] 정한 편성 순서가 목록 순서보다 덱 8턴 피해 평균 +{100 * sum(go) / max(1, len(go)):.1f}% (최대 +{100 * max(go or [0]):.1f}%)")
    jobs = {}

    def need(i, c, gift):
        team, b, T, _, ta, _f = ctx[c]
        sl = slots[(c, "floor" if gift == "floor" else "deck")]
        sup = W["sup_ctx"].get(c) or supply_for(i, team)
        info = {"fixer_last": fixer_last(team, sl) == i, **dinfo.get(c, {})}
        h = hold.get((c, "deck")) if gift == "deck" else None
        if h and sl.get(h[0]) == h[1] and i != h[0]:
            info["aura"] = h[2]
        a = (i, b if gift == "deck" else floor if gift == "floor" else None, T, sl.get(i), ta, sup, info)   # sl: 위에서 고른 순서
        k = key_of(a)
        jobs[k] = a
        return k
    plan_d = {c: {i: (need(i, c, None), need(i, c, "deck"), need(i, c, "floor")) for i in ctx[c][0]} for c in ctx if c.startswith("deck:")}
    plan_i = {i: (need(i, c, None), need(i, c, "deck"), need(i, c, "floor")) for i, (c, _) in home.items()}
    ks = list(jobs)
    print(f"[giftsim] 시뮬 {len(ks)}건 (덱 {len(plan_d)}개, 인격 {len(plan_i)}명, 시행 {S.scaled(TRIALS)}회 x 8턴)")
    res = dict(zip(ks, run_jobs("final", ks, jobs)))

    def pack(kb, kg, mult=1.0):
        b, g = res[kb], res[kg]
        if not b or not g or b["avg"] <= 0:
            return None
        hp = (g["hp_frac"] / 0.9 + 1) * mult - 1   # mult: 편성 자리 평균 보정 (아래 slot_avg, 인격 표만)
        b8, g8 = sum(b["curve"]), sum(g["curve"]) * (1 + hp)
        return {"base_avg": round(b["avg"], 2), "gift_avg": round(g["avg"] * (1 + hp), 2),
                "base_last": round(b["curve"][-1], 2), "gift_last": round(g["curve"][-1] * (1 + hp), 2),
                "base_8": round(b8, 1), "gift_8": round(g8, 1), "gain": round(g8 / b8 - 1, 3), "lg": round(math.log(g8 / b8), 4),
                "hp_share": round(hp, 3), "kw_share_base": round(b["kw"] / b["avg"], 3) if b["avg"] else 0,
                "kw_share_gift": round(g["kw"] / g["avg"], 3) if g["avg"] else 0,
                "curve_base": [round(v, 1) for v in b["curve"]], "curve_gift": [round(v * (1 + hp), 1) for v in g["curve"]]}
    def slot_avg(i, c, gift):
        """인격 표의 기프트 몫은 편성 자리 7개 평균 (2026-12-07): 덱이 정한 자리 하나로 재면 1번 자리 전용 효과([초아광축전] 등)를
        누가 받았는지에 따라 인격 순위가 크게 오르내린다. 찾기 시뮬(SEARCH_TRIALS)의 자리별 8턴 피해로 평균 / 정한 자리 비율을 구해 곱한다.
        덱 점수(out_d)는 정한 순서 그대로."""
        m = sidx[(c, gift)]
        if c.startswith("solo:"):   # 단독 맥락: 편성 번호 1~7 전부 (짝 인격은 서로 다른 번호 둘의 모든 순서) 평균 / 고른 번호
            st_ = seats(ctx[c][0])
            pick = {x: (slots[(c, gift)][entry(x)][x[1]] if isinstance(x, tuple) else slots[(c, gift)][x]) for x in st_}
            tot = lambda ns: sum(v8(sres[m[(x, n, False)]]) for x, n in zip(st_, ns))
            vs = [tot(ns) for ns in itertools.permutations(range(1, 8), len(st_))]
            v0 = tot([pick[x] for x in st_])
            return (sum(vs) / len(vs)) / v0 if vs and v0 > 0 else 1.0
        n0 = slots[(c, gift)].get(i)
        if not isinstance(n0, int):
            return 1.0
        fl = info_fl(i, c, gift)
        vs = [v8(sres[m[(i, n, fl)]]) for n in range(1, len(seats(ctx[c][0])) + 1) if (i, n, fl) in m]
        v0 = v8(sres[m[(i, n0, fl)]]) if (i, n0, fl) in m else 0.0
        return (sum(vs) / len(vs)) / v0 if vs and v0 > 0 else 1.0

    def info_fl(i, c, gift):
        team = ctx[c][0]
        fx = [j for j in team if is_fixer(j)]
        return len(fx) >= 2 and fixer_last(team, slots[(c, gift)]) == i

    out_i = {}
    for i, (kb, kg, kf) in plan_i.items():
        c_ = home[i][0]
        sa, sf = slot_avg(i, c_, "deck"), slot_avg(i, c_, "floor")
        p = pack(kb, kg, sa)
        f = pack(kb, kf, sf)
        if not p:
            continue
        p["floor_gain"] = f["gain"] if f else None
        p["floor_lg"] = f["lg"] if f else None
        p["ctx"], p["ctx_note"] = "단독", home[i][1]
        p["fams"] = ctx[home[i][0]][5]
        p["slot"] = slots[(home[i][0], "deck")].get(i)
        p["slot_avg_x"], p["slot_avg_x_floor"] = round(sa, 3), round(sf, 3)
        out_i[i] = p
    c0 = sum(v["floor_lg"] for v in out_i.values() if v.get("floor_lg") is not None) / max(1, sum(1 for v in out_i.values() if v.get("floor_lg") is not None))
    out_d = {}
    for c, mem in plan_d.items():
        ms = []
        for i, (kb, kg, kf) in mem.items():
            p = pack(kb, kg)
            f = pack(kb, kf)
            if p and f:
                ms.append({"id": i, **{k: p[k] for k in ("base_avg", "gift_avg", "base_8", "gift_8", "gain", "lg", "base_last", "gift_last")},
                           "floor_avg": f["gift_avg"], "floor_8": f["gift_8"], "floor_last": f["gift_last"], "floor_lg": f["lg"],
                           "slot": slots[(c, "deck")].get(i)})
        if not ms:
            continue
        team, b, *_, fm = ctx[c]
        tb, tg_ = sum(m["base_8"] for m in ms), sum(m["gift_8"] for m in ms)
        sl = slots[(c, "deck")]
        order = [e for _, e in sorted((n, e) for e, v in sl.items() for n in (v if isinstance(v, list) else [v]))]
        out_d[c[5:]] = {"team": team, "bundle": [g for g, _ in b], "fams": fm, "members": ms, "dead": W["dead"].get(c, []),
                        "order": order, "order_gain": round(gain_ord.get(c, 0.0), 4),
                        "aura": ({"id": hold[(c, "deck")][0], "slot": hold[(c, "deck")][1], "gift": next(iter(hold[(c, "deck")][2])),
                                  "rate": next(iter(hold[(c, "deck")][2].values())),
                                  "on": sl.get(hold[(c, "deck")][0]) == hold[(c, "deck")][1]} if (c, "deck") in hold else None),
                        "team_base_avg": round(sum(m["base_avg"] for m in ms), 1), "team_gift_avg": round(sum(m["gift_avg"] for m in ms), 1),
                        "team_base_last": round(sum(m["base_last"] for m in ms), 1), "team_gift_last": round(sum(m["gift_last"] for m in ms), 1),
                        "team_base_8": round(tb, 1), "team_gift_8": round(tg_, 1), "gain": round(tg_ / tb - 1, 3),
                        "mean_lg": round(sum(m["lg"] for m in ms) / len(ms), 4),
                        # 범용 기프트만 든 경우 (키워드·공격 유형 기프트가 더하는 몫을 보이려고)
                        "team_floor_avg": round(sum(m["floor_avg"] for m in ms), 1), "team_floor_8": round(sum(m["floor_8"] for m in ms), 1),
                        "team_floor_last": round(sum(m["floor_last"] for m in ms), 1),
                        "mean_lg_floor": round(sum(m["floor_lg"] for m in ms) / len(ms), 4)}
    json.dump({"c0": round(c0, 4), "trials": S.scaled(TRIALS), "floor": [g for g, _ in floor], "rule": "deck_kw",
               "n_effect": len(W["eff"]), "n_current": len(W["kw"]), "skip": {str(g): GF.SKIP[g] for g in sorted(GF.SKIP) if g in W["kw"]},
               "avoid": {str(g): r for g, r in AVOID.items()},
               "identities": {str(k): v for k, v in out_i.items()}, "decks": out_d},
              open(os.path.join(D, "gift_sim.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    gs = sorted(v["gain"] for v in out_i.values())
    print(f"[giftsim] 인격 {len(out_i)}명: 기프트 배율 중앙 x{1 + gs[len(gs) // 2]:.2f} (범위 x{1 + gs[0]:.2f} ~ x{1 + gs[-1]:.2f}), 범용만 기준 c0 = x{math.exp(c0):.2f}")
    dg = sorted(out_d.items(), key=lambda kv: -kv[1]["mean_lg"])
    print("[giftsim] 덱 기프트 배율 상위:", ", ".join(f"{k} x{math.exp(v['mean_lg']):.2f}" for k, v in dg[:6]), "/ 하위:",
          ", ".join(f"{k} x{math.exp(v['mean_lg']):.2f}" for k, v in dg[-4:]))


if __name__ == "__main__":
    main()
