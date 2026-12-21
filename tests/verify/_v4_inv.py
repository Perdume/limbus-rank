"""V4 실행 중 불변식 계측 도우미 (2026-12-18, 검증 트랙 V4 "실행 중 불변식·퍼징").

파이프라인 코드를 고치지 않고 시뮬 한 번을 들여다본다:
  - sim.Unit 을 계측 하위 클래스로 바꿔 add·spend·tick·체력(hp)·정신력(sp) 바뀜마다 그 값을 검사한다.
    바꾼 줄(파일:줄 함수)을 호출 프레임에서 읽어 위반과 같이 남긴다.
  - sim.life_tick(턴 시작·스킬 사용·공격 뒤·턴 종료) 앞뒤로 두 유닛 장부 전체, 보스 흐트러짐 장부 B, 누적 합계를 훑는다
    (리스트를 직접 고치는 줄: 보호막·호흡·진동 감소 등은 이 훑기가 잡는다).
  - conds.value(조건 충족 0/1, 단계 수), sim.frac(규칙 충족 비율), 난수 choices·randint·choice 의 인자를 검사한다.
  - run_identity 결과 dict 를 결과 범위 불변식(check_result)으로 검사한다.
난수 흐름은 바꾸지 않는다 (random.Random 하위 클래스, 생성 함수는 그대로): 계측해도 결과가 data/sim.json 과 같아야 한다.
"""
import math
import os
import random
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import simenv  # noqa: E402

sim = simenv.sim
CD = sim.CD
BASE_UNIT = sim.Unit
RUN = sim.run_identity
RUN_CODE = RUN.__code__
# 계측 전 원본: install 을 되돌리지 않고 다시 불러도 (한 프로세스에서 v4_scan.main 여러 번) 감싸기가 겹치지 않게 늘 원본을 감싼다
ORIG = {"value": CD.value, "frac": sim.frac, "life_tick": sim.life_tick}
EPS = 1e-6
KWV = set(sim.KW.values())
GAME_MAX = 99


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) or isinstance(x, bool)


def _finite(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def _intlike(x):
    return isinstance(x, int) or (isinstance(x, float) and math.isfinite(x) and x == int(x))


def _where(fr):
    """호출 프레임 -> '파일:줄 함수'."""
    if fr is None:
        return "?"
    return f"{os.path.basename(fr.f_code.co_filename)}:{fr.f_lineno} {fr.f_code.co_name}"


class Collector:
    """위반 모음: (인격, 적, 종류, 위치) 별로 횟수와 첫 예시 (시행·턴·세부)."""

    def __init__(self, max_per_key=3):
        self.v = {}
        self.stack = []          # 실행 중인 run_identity 맥락 [(인격 id, 적)]
        self.max_per_key = max_per_key
        self.mono = {}           # 프레임 id -> 누적 합계 마지막 값 (줄면 안 되는 것)
        self.last_me = {}        # 프레임 id -> 그 실행의 마지막 me (시행 끝 검사)
        self.results = []        # (인격, 적, 결과 dict)
        self.n = defaultdict(int)   # 검사 횟수 (sweep, skill, strike): 계측이 실제로 돌았는지 보고서에
        self.ends = []           # 시행 끝 [(맥락, 체력, 사망, 최대 체력)]
        self.calls = 0

    def ctx(self):
        return self.stack[-1] if self.stack else (None, None)

    def add(self, kind, detail, where="?", fr=None, ctx=None):
        iid, en = ctx or self.ctx()
        t_ = turn = None
        if fr is not None:
            try:
                L = fr.f_locals
                t_, turn = L.get("t_"), L.get("turn")
            except Exception:
                pass
        k = (iid, en, kind, where)
        e = self.v.setdefault(k, {"n": 0, "ex": []})
        e["n"] += 1
        if len(e["ex"]) < self.max_per_key:
            e["ex"].append({"trial": t_, "turn": turn, "detail": detail})

    def kinds(self):
        out = defaultdict(int)
        for (iid, en, kind, where), e in self.v.items():
            out[kind] += e["n"]
        return dict(out)

    def by_kind(self, kind):
        return {k: e for k, e in self.v.items() if k[2] == kind}

    def table(self):
        """보고용 줄 목록."""
        rows = []
        for (iid, en, kind, where), e in sorted(self.v.items(), key=lambda kv: (str(kv[0][2]), str(kv[0][0]), str(kv[0][3]))):
            rows.append({"id": iid, "enemy": en, "kind": kind, "where": where, "n": e["n"], "ex": e["ex"]})
        return rows


COL = Collector()
NO_REVIVE = False   # 실험 스위치 (install(no_revive=True))


def _cap(u, k, cnt):
    return u.caps.get(k + "#횟수" if cnt else k, GAME_MAX)


def check_entry(u, k, v, where, fr, tag=""):
    """장부 한 칸 [위력, 횟수] 의 불변식."""
    if not isinstance(v, list) or len(v) != 2:
        COL.add("entry_shape", f"{k}={v!r}", where, fr)
        return
    p, c = v
    for nm, x in (("위력", p), ("횟수", c)):
        if not _finite(x):
            COL.add("nan_inf", f"{tag}{k} {nm}={x!r}", where, fr)
            return
    if p < -EPS or c < -EPS:
        COL.add("negative", f"{tag}{k}=[{p}, {c}]", where, fr)
    kw = k in KWV
    dual = k in u.dual or k == "Charge"
    if p > _cap(u, k, False) + EPS:
        COL.add("over_cap", f"{tag}{k} 위력 {p} > 상한 {_cap(u, k, False)}", where, fr)
    if (kw or dual) and c > _cap(u, k, True) + EPS:
        COL.add("over_cap", f"{tag}{k} 횟수 {c} > 상한 {_cap(u, k, True)}", where, fr)
    if kw and not tag:
        if not (_intlike(p) and _intlike(c)):
            COL.add("kw_nonint", f"{k}=[{p}, {c}]", where, fr)
        if k != "Charge" and (p > EPS) != (c > EPS):
            # 기본 키워드는 위력과 횟수가 같이 있어야 한다 (게임: 한쪽이 0 이면 상태가 사라짐. Unit.add 도 없던 상태는 1 로 채운다)
            COL.add("kw_half_zero", f"{k}=[{p}, {c}]", where, fr)
    if dual and not tag and not (_intlike(p) and _intlike(c)):
        COL.add("charge_nonint", f"{k}=[{p}, {c}]", where, fr)


class SState(dict):
    """me.state 계측: run_identity 가 스킬마다 "합 횟수" 를 0 으로, 코인 적중(strike)마다 "스킬 위력"·"_hit"(코인 피해) 를 넣는 것을 본다.
    - 턴마다 스킬은 하나 (손에서 하나만 꺼낸다), 스킬 한 번에 코인 번호마다 첫 적중은 하나, 재사용 적중은 그 코인 재사용 규칙 상한(Σn) 까지
    - 코인 번호는 스킬 코인 수 안, 코인 위력·코인 피해는 유한하고 피해는 음수가 아님
    (dict.update 는 이 __setitem__ 을 거치지 않는다: 그 값들은 sweep 이 본다)"""
    __slots__ = ("fr0", "ctx", "cur", "turns")

    def __setitem__(self, k, v):
        dict.__setitem__(self, k, v)
        if k == "합 횟수":
            if v == 0:
                cf = sys._getframe(1)
                if cf.f_code is RUN_CODE:
                    L = cf.f_locals
                    tk = (L.get("t_"), L.get("turn"))
                    COL.n["skill"] += 1
                    n = self.turns[tk] = self.turns.get(tk, 0) + 1
                    if n > 1:
                        COL.add("skill_per_turn", f"한 턴에 스킬 {n}번 (시행 {tk[0]} 턴 {tk[1]})", _where(cf), cf, self.ctx)
                    self.cur = {"sid": (L.get("s") or {}).get("id"), "first": {}, "re": {}}
        elif k == "스킬 위력":
            cf = sys._getframe(1)
            if cf.f_code.co_name != "strike":
                return
            COL.n["strike"] += 1
            L = cf.f_locals
            i, re_, s = L.get("i"), L.get("re_"), L.get("s")
            if not _finite(v):
                COL.add("coin_power", f"코인 위력 {v!r}", _where(cf), self.fr0, self.ctx)
            if s is None or i is None:
                return
            nc = len(s.get("coins") or ())
            if not (isinstance(i, int) and 0 <= i < nc):
                COL.add("coin_index", f"코인 번호 {i} (코인 {nc}개, 스킬 {s.get('id')})", _where(cf), self.fr0, self.ctx)
                return
            c = self.cur
            if c is None or c["sid"] not in (s.get("id"), None):
                c = self.cur = {"sid": s.get("id"), "first": {}, "re": {}}
            if not re_:
                n = c["first"][i] = c["first"].get(i, 0) + 1
                if n > 1:
                    COL.add("coin_twice", f"스킬 {s.get('id')} 코인 {i} 첫 적중이 {n}번", _where(cf), self.fr0, self.ctx)
            else:
                n = c["re"][i] = c["re"].get(i, 0) + 1
                ru = self.fr0.f_locals.get("ru") or ()
                cap = sum(r.get("n") or 0 for r in ru if r.get("coin") == i)
                if n > cap:
                    COL.add("reuse_over", f"스킬 {s.get('id')} 코인 {i} 재사용 {n}번 > 규칙 상한 {cap}", _where(cf), self.fr0, self.ctx)
        elif k == "_hit":
            if not _finite(v) or v < -EPS:
                COL.add("coin_dmg", f"코인 피해 {v!r}", _where(sys._getframe(1)), self.fr0, self.ctx)


class IUnit(BASE_UNIT):
    """계측 유닛: run_identity 안에서 만든 것만 검사한다 (만든 프레임 = run_identity)."""

    def __init__(self, caps, dual=(), is_tg=False):
        self.__dict__["_fr"] = None
        super().__init__(caps, dual, is_tg)
        f = sys._getframe(1)
        self.__dict__["_fr"] = f if f.f_code is RUN_CODE else None
        self.__dict__["_ctx"] = COL.ctx()
        if self.__dict__["_fr"] is not None and not is_tg:
            st = SState()
            st.fr0, st.ctx, st.cur, st.turns = f, self._ctx, None, {}
            self.__dict__["state"] = st

    # ── 체력 ──
    @property
    def hp(self):
        try:
            return self.__dict__["_hp"]
        except KeyError:
            raise AttributeError("hp") from None

    @hp.setter
    def hp(self, v):
        old = self.__dict__.get("_hp")
        if NO_REVIVE and old is not None and v > old and self.__dict__.get("dead") and sys._getframe(1).f_code.co_name != "lose_hp":
            # 실험: 사망한 유닛은 회복으로 체력이 오르지 않는다 (고친다면 어떻게 바뀌는지 재기). lose_hp 의 바닥 줄
            # (u.hp = max(min(before, floor), u.hp): 화상·체력 소모가 1 미만으로 못 내림)은 피해를 되돌리는 것이라 회복이 아니다
            v = old
        self.__dict__["_hp"] = v
        fr0 = self.__dict__.get("_fr")
        if fr0 is None:
            return
        cf = sys._getframe(1)
        w = _where(cf)
        if not _finite(v):
            COL.add("hp_nan", f"hp={v!r}", w, fr0, self._ctx)
            return
        hpmax = fr0.f_locals.get("HPMAX") or self.__dict__.get("hpmax")
        if hpmax and v > hpmax * self.hp_cap + EPS:
            COL.add("hp_over_max", f"hp {v:.3f} > 최대 {hpmax:.1f} x {self.hp_cap}", w, fr0, self._ctx)
        if cf.f_code.co_name == "lose_hp":
            b_ = cf.f_locals.get("before")
            if b_ is not None and v > b_ + EPS and not (v == 1.0 and self.__dict__.get("save") is not None):
                COL.add("damage_negative", f"lose_hp 가 체력을 올림 {b_:.3f} -> {v:.3f}", w, fr0, self._ctx)
        elif cf.f_code.co_name == "vital" and old is not None and v < old - EPS:
            COL.add("heal_negative", f"vital 회복이 체력을 내림 {old:.3f} -> {v:.3f}", w, fr0, self._ctx)
        elif old is not None and v > old + EPS and cf.f_code.co_name not in ("vital", "run_identity"):
            # 공통 회복(vital) 밖에서 체력이 오름: 회복 장부(sim_heal)·받는 회복 배율(heal_mult)·사망 여부를 거치지 않는다 (정보)
            COL.add("hp_raise_direct", f"{old:.2f} -> {v:.2f} (dead={self.__dict__.get('dead')})", w, fr0, self._ctx)
        if old is not None and old <= 0 < v and self.__dict__.get("dead"):
            COL.add("dead_revived", f"사망한 뒤 체력 {old:.2f} -> {v:.2f}", w, fr0, self._ctx)

    # ── 정신력 ──
    @property
    def sp(self):
        return self.__dict__.get("_sp", 0)

    @sp.setter
    def sp(self, v):
        self.__dict__["_sp"] = v
        fr0 = self.__dict__.get("_fr")
        if fr0 is None:
            return
        if not _finite(v):
            COL.add("sp_nan", f"sp={v!r}", _where(sys._getframe(1)), fr0, self._ctx)
        elif v < -45 - EPS or v > 45 + EPS:
            COL.add("sp_range", f"sp={v}", _where(sys._getframe(1)), fr0, self._ctx)

    # ── 장부 ──
    def add(self, k, pot=0, cnt=0, nxt=False):
        fr0 = self.__dict__.get("_fr")
        if fr0 is not None:
            cf = sys._getframe(1)
            for nm, x in (("pot", pot), ("cnt", cnt)):
                if not _finite(x):
                    COL.add("add_arg_nan", f"add({k}, {nm}={x!r})", _where(cf), fr0, self._ctx)
                elif (k in KWV or k in self.dual) and not _intlike(x):
                    COL.add("add_arg_nonint", f"add({k}, pot={pot}, cnt={cnt})", _where(cf), fr0, self._ctx)
        super().add(k, pot, cnt, nxt)
        if fr0 is not None:
            tgt = self.next if nxt else self.st
            if k in tgt:
                check_entry(self, k, tgt[k], _where(sys._getframe(1)), fr0, "다음 턴 " if nxt else "")

    def spend(self, k, n=None, count=False):
        fr0 = self.__dict__.get("_fr")
        if fr0 is not None and n is not None and (not _finite(n) or n < 0):
            COL.add("spend_arg", f"spend({k}, n={n!r})", _where(sys._getframe(1)), fr0, self._ctx)
        got = super().spend(k, n, count)
        if fr0 is not None:
            if not _finite(got) or got < 0:
                COL.add("spend_ret", f"spend({k}) -> {got!r}", _where(sys._getframe(1)), fr0, self._ctx)
            if k in self.st:
                check_entry(self, k, self.st[k], _where(sys._getframe(1)), fr0)
        return got

    def tick(self, k, n=1):
        super().tick(k, n)
        fr0 = self.__dict__.get("_fr")
        if fr0 is not None and k in self.st:
            check_entry(self, k, self.st[k], _where(sys._getframe(1)), fr0)


MONO = ("tot_dmg", "tot_kw", "taken", "healed", "tb_sum", "bleed_sum", "thr_sum", "stg_team", "stg_kw", "ally_sp", "ally_hp",
        "deaths", "my_stg", "boss_stg", "wins", "clashes", "panics", "reuses", "transforms")
FINITE = MONO + ("sp_sum", "surv")


def sweep(fr, when):
    """run_identity 프레임 하나의 전체 상태 훑기."""
    try:
        L = fr.f_locals
    except Exception:
        return
    me, tg, B = L.get("me"), L.get("tg"), L.get("B")
    turn = L.get("turn")
    COL.n["sweep"] += 1
    ctx = (me.__dict__.get("_ctx") if isinstance(me, IUnit) else None) or COL.ctx()
    w = f"sweep:{when}"
    for u, nm in ((me, "me"), (tg, "tg")):
        if not isinstance(u, BASE_UNIT):
            continue
        for k, v in list(u.st.items()):
            check_entry(u, k, v, w + f"({nm})", fr)
        for k, v in list(u.next.items()):
            check_entry(u, k, v, w + f"({nm})", fr, "다음 턴 ")
    if isinstance(me, IUnit) and "_hp" in me.__dict__ and turn is not None:
        thr0 = L.get("THR") or []
        if me.stg not in (0, 1, 2, 3):
            COL.add("stagger_state", f"me.stg={me.stg}", w, fr, ctx)
        if any(t not in thr0 for t in me.thr):
            COL.add("stagger_state", f"me.thr={me.thr} ⊄ {thr0}", w, fr, ctx)
        if me.stg and me.stg_until > turn + 1:
            COL.add("stagger_state", f"me.stg_until={me.stg_until} > turn+1={turn + 1}", w, fr, ctx)
        if me.stg and when in ("use", "after", "end") and me.stg_until < turn:
            COL.add("stagger_state", f"흐트러짐 기간 지남 stg={me.stg} until={me.stg_until} turn={turn}", w, fr, ctx)
        if when == "use" and me.stg:
            COL.add("stagger_act", f"흐트러진 채 스킬 사용 stg={me.stg}", w, fr, ctx)
        if not _finite(me.hp):
            COL.add("hp_nan", f"hp={me.hp}", w, fr, ctx)
        # 한 시행 안에서 되돌아가지 않는 것: 사망 표시, 터진 문턱 (문턱은 줄기만 한다)
        d_ = me.__dict__
        if d_.get("_was_dead") and not me.dead:
            COL.add("dead_flag_reset", "사망 표시가 시행 중에 풀림", w, fr, ctx)
        d_["_was_dead"] = bool(me.dead)
        prev_ = d_.get("_thr_prev")
        if prev_ is not None and not set(me.thr) <= prev_:
            COL.add("stagger_state", f"터진 문턱이 되살아남 {sorted(prev_)} -> {sorted(me.thr)}", w, fr, ctx)
        d_["_thr_prev"] = set(me.thr)
    # 상태 조건 값 (조건 해석기의 '@이름' 항이 읽는다): 유한, 체력 % 는 1~100, 공명 1 이상
    for u, nm in ((me, "me"), (tg, "tg")):
        if not isinstance(u, BASE_UNIT) or turn is None:
            continue
        for k_, x in list(u.state.items()):
            if isinstance(x, bool) or not isinstance(x, (int, float)):
                continue
            if not _finite(x):
                COL.add("state_nan", f"{nm}.state[{k_}]={x!r}", w, fr, ctx)
            elif k_ in ("체력%", "잃은 체력%") and not (-EPS <= x <= 100 + EPS):
                COL.add("state_range", f"{nm}.state[{k_}]={x}", w, fr, ctx)
            elif k_ in ("공명", "완전 공명") and x < 1:
                COL.add("state_range", f"{nm}.state[{k_}]={x}", w, fr, ctx)
            elif k_ in ("_tl", "먼저 치는 팀원", "이번 턴 피격", "빈 가중치", "합 횟수") and x < -EPS:
                COL.add("state_range", f"{nm}.state[{k_}]={x}", w, fr, ctx)
        # "부정 효과+" 는 메커니즘 스크립트가 상태로 안 셀 몫을 빼는 보정이라 음수일 수 있다 (m10207). 합친 부정 효과 수는 음수가 아니어야 한다
        if nm == "tg" and u.get("@부정 효과") < 0:
            COL.add("state_range", f"tg @부정 효과={u.get('@부정 효과')} < 0", w, fr, ctx)
    if isinstance(B, dict) and B and turn is not None:
        for k_ in ("lost", "raise", "tb", "sd"):
            x = B.get(k_, 0.0)
            if not _finite(x) or x < -EPS:
                COL.add("boss_state", f"B[{k_}]={x}", w, fr, ctx)
        if B.get("stg") not in (0, 1, 2, 3):
            COL.add("boss_state", f"B[stg]={B.get('stg')}", w, fr, ctx)
        if not isinstance(B.get("k"), int) or B["k"] < 1:
            COL.add("boss_state", f"B[k]={B.get('k')}", w, fr, ctx)
        if when == "end" and B.get("lost", 0.0) > 100 + EPS:
            COL.add("boss_overkill", f"보스 잃은 체력 {B['lost']:.1f}% > 100 (턴 {turn})", w, fr, ctx)   # 정보: 보스는 죽지 않는 모형
        if B.get("pend", 0) < 0:
            COL.add("boss_state", f"B[pend]={B.get('pend')}", w, fr, ctx)
        if B.get("stg") and B.get("until", -1) > turn + 1:
            COL.add("boss_state", f"B[until]={B['until']} > turn+1", w, fr, ctx)
        if B.get("stg") and when in ("use", "after", "end") and B.get("until", -1) < turn:
            COL.add("boss_state", f"흐트러짐 기간 지남 B[stg]={B['stg']} until={B['until']} turn={turn}", w, fr, ctx)
    # 누적 합계: 유한, 줄지 않음
    key_ = id(fr)
    last = COL.mono.setdefault(key_, {})
    for nm in FINITE:
        x = L.get(nm)
        if x is None:
            continue
        if not _finite(x):
            COL.add("acc_nan", f"{nm}={x!r}", w, fr, ctx)
            continue
        if nm in MONO:
            if nm in last and x < last[nm] - 1e-9:
                COL.add("acc_decrease", f"{nm} {last[nm]:.4f} -> {x:.4f}", w, fr, ctx)
            last[nm] = x
    if L.get("wins") is not None and L.get("clashes") is not None and L["wins"] > L["clashes"]:
        COL.add("acc_order", f"wins {L['wins']} > clashes {L['clashes']}", w, fr, ctx)
    # 시행 경계: 새 me 가 보이면 앞 시행의 me 를 마무리
    if isinstance(me, IUnit):
        prev = COL.last_me.get(key_)
        if prev is not None and prev is not me:
            end_trial(prev, ctx)
        COL.last_me[key_] = me


def end_trial(me, ctx):
    """시행 끝: 체력 0 이하인데 사망으로 안 센 경우, 사망했는데 체력이 0 위로 돌아온 경우 (sim_surv 가 '전투 끝 체력 / 최대' 라 생존으로 셈)."""
    hp = me.__dict__.get("_hp")
    if hp is None:
        return
    COL.ends.append((ctx, hp, bool(getattr(me, "dead", False)), me.__dict__.get("hpmax"), COL.calls))
    if hp <= 0 and not getattr(me, "dead", False):
        COL.add("dead_unflagged", f"시행 끝 체력 {hp:.2f} 인데 dead=False (save={getattr(me, 'save', None)})", "end_trial", None, ctx)
    if hp > 0 and getattr(me, "dead", False):
        COL.add("dead_end_positive", f"사망한 시행이 체력 {hp:.2f} 로 끝남 (생존 몫 +{hp / max(1.0, me.__dict__.get('hpmax', 1.0)):.3f})", "end_trial", None, ctx)


class CheckedRandom(random.Random):
    """난수 인자 검사 (생성은 그대로라 같은 씨앗이면 같은 흐름)."""

    def choices(self, population, weights=None, *, cum_weights=None, k=1):
        if weights is not None:
            ws = list(weights)
            if any(not _finite(x) or x < 0 for x in ws) or not sum(ws) > 0:
                COL.add("prob_weights", f"weights={ws[:8]}", _where(sys._getframe(1)))
        return super().choices(population, weights, cum_weights=cum_weights, k=k)

    def randint(self, a, b):
        if not (_intlike(a) and _intlike(b)) or a > b:
            COL.add("prob_randint", f"randint({a}, {b})", _where(sys._getframe(1)))
        return super().randint(a, b)

    def choice(self, seq):
        if not len(seq):
            COL.add("prob_choice", "빈 목록", _where(sys._getframe(1)))
        return super().choice(seq)


class _RandomShim:
    Random = CheckedRandom

    def __getattr__(self, n):
        return getattr(random, n)


def _wrap_value(orig):
    def value(spec, me, tg, spent=None):
        g, st = orig(spec, me, tg, spent)
        if not _finite(g) or g < 0 or g > 1:
            COL.add("cond_value", f"충족 정도 g={g}", _where(sys._getframe(1)))
        if st is not None and (not _intlike(st) or st < 0):
            COL.add("cond_value", f"단계 수 steps={st}", _where(sys._getframe(1)))
        return g, st
    return value


def _wrap_frac(orig):
    def frac(r, me, tg, spent=None):
        f = orig(r, me, tg, spent)
        if not _finite(f) or f < -EPS:
            COL.add("rule_frac", f"frac={f} line={r.get('line', '')[:60]}", _where(sys._getframe(1)))
        elif f > 1 + EPS and not sim.is_per(r):
            COL.add("rule_frac", f"문턱형 규칙 frac={f} > 1 line={r.get('line', '')[:60]}", _where(sys._getframe(1)))
        return f
    return frac


def _wrap_life(orig):
    def life_tick(life, u, when, skip=(), other=None, mskip=(), **kw):   # kw: sskip (2026-12-21 정적 정의 효과)
        fr = u.__dict__.get("_fr") if isinstance(u, IUnit) else None
        if fr is not None and u is fr.f_locals.get("me"):
            sweep(fr, when + "-")
        orig(life, u, when, skip, other, mskip, **kw)
        if fr is not None and u is fr.f_locals.get("me"):
            sweep(fr, when)
    return life_tick


def _wrap_run(orig, turns_of):
    def run_identity(ident, row, enemy, defs, turns=8, seed=0, trials=200, supply=None, never=None, gifts=None, block=None):
        COL.stack.append((ident.get("id"), enemy))
        COL.calls += 1
        try:
            o = orig(ident, row, enemy, defs, turns, seed, trials, supply, never, gifts, block)
        finally:
            COL.stack.pop()
            for k_ in list(COL.last_me):   # 끝난 실행의 마지막 시행
                end_trial(COL.last_me.pop(k_), (ident.get("id"), enemy))
            COL.mono.clear()
        if o is not None:
            for kind, d in check_result(o, turns, ident, gifts=gifts is not None):
                COL.add("result:" + kind, d, "run_identity 결과", None, (ident.get("id"), enemy))
            COL.results.append((ident.get("id"), enemy, o))
        return o
    return run_identity


def install(monkeypatch, no_revive=False):
    """계측을 건다 (pytest monkeypatch 로 테스트 끝에 되돌린다). 돌려주는 Collector 는 새로 비운 것.
    no_revive=True 는 실험: 사망한 유닛의 체력이 오르지 않게 해 '사망 뒤 회복' 을 고쳤을 때의 결과를 잰다."""
    global COL
    COL = Collector()
    monkeypatch.setattr(sys.modules[__name__], "NO_REVIVE", no_revive)
    monkeypatch.setattr(sim, "Unit", IUnit)
    monkeypatch.setattr(sim, "random", _RandomShim())
    monkeypatch.setattr(CD, "value", _wrap_value(ORIG["value"]))
    monkeypatch.setattr(sim, "frac", _wrap_frac(ORIG["frac"]))
    monkeypatch.setattr(sim, "life_tick", _wrap_life(ORIG["life_tick"]))
    monkeypatch.setattr(sim, "run_identity", _wrap_run(RUN, None))
    return COL


# ── 결과 dict 범위 불변식 ──
RESULT_KEYS = ("sim_dmg", "sim_kw", "sim_total", "sim_clash", "sim_unparsed", "sim_transform", "sim_panic", "sim_shared", "sim_reuse",
               "sim_curve", "sim_surv", "sim_dead", "sim_taken", "sim_heal", "sim_staggered", "sim_sp", "sim_ally_sp", "sim_ally_hp",
               "sim_stg_team", "sim_stg_kw", "sim_boss_stg", "sim_thr", "sim_tb", "sim_bleed", "sim_reuse_rate", "sim_never")


def thresholds(ident):
    return [t for t in (ident.get("stagger_thresholds") or []) if 0 < t < 100]


def check_result(o, turns=8, ident=None, gifts=False, tol=0.0):
    """run_identity 결과 한 줄의 불변식. [(종류, 세부)] (비면 통과). tol: 짝 인격 평균 행처럼 반올림이 겹친 행의 여유."""
    bad = []
    t2 = 0.015 + tol    # 소수 둘째 자리 반올림 셋이 겹친 여유

    def rng(k, lo=None, hi=None, none_ok=False):
        x = o.get(k)
        if x is None and none_ok:
            return
        if not _finite(x):
            bad.append(("nan_or_missing", f"{k}={x!r}"))
            return
        if lo is not None and x < lo - 1e-9:
            bad.append(("range", f"{k}={x} < {lo}"))
        if hi is not None and x > hi + 1e-9:
            bad.append(("range", f"{k}={x} > {hi}"))

    for k in RESULT_KEYS:
        if k not in o:
            bad.append(("missing", k))
    if bad:
        return bad
    for k in ("sim_dmg", "sim_kw", "sim_total", "sim_reuse", "sim_taken", "sim_heal", "sim_ally_sp", "sim_ally_hp", "sim_stg_team",
              "sim_stg_kw", "sim_thr", "sim_tb", "sim_bleed"):
        rng(k, 0.0)
    for k in ("sim_clash", "sim_clash_strong"):
        if k in o:
            rng(k, 0.0, 1.0, none_ok=True)
    for k in ("sim_unparsed", "sim_transform", "sim_panic", "sim_dead", "sim_shared"):
        rng(k, 0.0, 1.0)
    rng("sim_surv", -1.0, 1.0)
    rng("sim_sp", -45.0, 45.0)
    rng("sim_boss_stg", 0.0, 3 * turns)
    nthr = len(thresholds(ident)) if ident else None
    rng("sim_staggered", 0.0, nthr if nthr is not None else turns)
    if bad:
        return bad
    # 합계·부분의 관계 (README "새 시뮬 값", run_identity 끝의 dict)
    if abs(o["sim_total"] - (o["sim_dmg"] + o["sim_kw"])) > t2:
        bad.append(("sum", f"sim_total {o['sim_total']} != dmg {o['sim_dmg']} + kw {o['sim_kw']}"))
    if o["sim_tb"] > o["sim_kw"] + t2 or o["sim_bleed"] > o["sim_kw"] + t2 or o["sim_tb"] + o["sim_bleed"] > o["sim_kw"] + t2 + 0.005:
        bad.append(("part", f"진동 폭발 {o['sim_tb']} + 출혈 {o['sim_bleed']} > 키워드 {o['sim_kw']}"))
    if abs(o["sim_thr"] - (o["sim_total"] - o["sim_tb"])) > t2:
        bad.append(("thr", f"sim_thr {o['sim_thr']} != total {o['sim_total']} - tb {o['sim_tb']}"))
    if o["sim_stg_kw"] > o["sim_stg_team"] + t2:
        bad.append(("stg_kw", f"sim_stg_kw {o['sim_stg_kw']} > sim_stg_team {o['sim_stg_team']}"))
    if o["sim_dead"] == 0 and o["sim_surv"] <= 0:
        bad.append(("surv", f"사망 0 인데 생존 {o['sim_surv']} <= 0"))
    c = o["sim_curve"]
    if not isinstance(c, list) or len(c) != turns or any(not _finite(x) for x in c):
        bad.append(("curve", f"곡선 {c!r} (턴 {turns})"))
    else:
        if any(x < -1e-9 for x in c):
            bad.append(("curve", f"곡선에 음수 {c}"))
        if abs(sum(c) / turns - o["sim_total"]) > 0.011 + tol:
            bad.append(("curve", f"곡선 평균 {sum(c) / turns:.3f} != sim_total {o['sim_total']}"))
    for k, v in (o.get("sim_reuse_rate") or {}).items():
        if not _finite(v) or v < 0 or v > 1:
            bad.append(("reuse_rate", f"{k}={v}"))
    nv = o.get("sim_never") or []
    if not all(isinstance(x, str) for x in nv) or list(nv) != sorted(set(nv)):
        bad.append(("never", f"sim_never 정렬·중복 {nv[:3]}"))
    return bad


def check_committed_row(o, ident, pair=False):
    """data/sim.json 한 줄 (본 실행 결과 + 강한 적 합 승률 + 효과별 몫 + 키워드 의존도·키워드 값)."""
    bad = check_result(o, 8, None if pair else ident, tol=0.01 if pair else 0.0)
    for k, v in (o.get("sim_need") or {}).items():
        if not _finite(v) or v < 0 or v > 1:
            bad.append(("need", f"sim_need[{k}]={v}"))
    for k, v in (o.get("sim_cover") or {}).items():
        if not isinstance(v, dict) or not _finite(v.get("d")) or not _finite(v.get("c")) or abs(v["c"]) > 1 + 1e-9:
            bad.append(("cover", f"sim_cover[{k}]={v}"))
    for k in ("sim_kwv", "sim_kwv_off"):
        if k in o and (not _finite(o[k]) or o[k] < -1e-9):
            bad.append(("kwv", f"{k}={o.get(k)}"))
    if "sim_kwv" in o and not pair:
        full = o["sim_dmg"] + o["sim_kw"] - o["sim_tb"] + o["sim_stg_kw"]
        exp = max(0.0, full - o["sim_kwv_off"])
        if abs(exp - o["sim_kwv"]) > 0.035:
            bad.append(("kwv", f"sim_kwv {o['sim_kwv']} != max(0, 몫 {full:.2f} - 끈 몫 {o['sim_kwv_off']})"))
        if not [k for k in (ident.get("keywords_kr") or []) if k in sim.KW] and o["sim_kwv"] != 0:
            bad.append(("kwv", f"키워드 없는 인격인데 sim_kwv={o['sim_kwv']}"))
    return bad


# ── 기프트 (거울 던전) 맥락 만들기: giftsim.solo_ctx 와 같은 뜻의 단독 맥락을 giftsim.load() 없이 (sim 전역을 건드리지 않게) ──
_G = {}


def gift_world():
    if not _G:
        import json as _j
        import giftfx as GF
        import giftval as GVAL
        cfg = _j.load(open(os.path.join(simenv.ROOT, "config.json"), encoding="utf-8"))
        GV = GVAL.Bundler(simenv.D, cfg.get("deck", {}).get("gift", {}))
        _G.update(GF=GF, GV=GV, eff=sorted(GF.COVERED & {r["id"] for r in GV.rows}))
    return _G


def gift_run(ident, bundle, slot=None):
    """인격 하나 + 기프트 묶음 [(id, 단계)] -> (GiftRun, 팀 공급 dict). 키워드 속성 5명 몫, 자기 소속 5명 (단독 맥락)."""
    import collections
    W = gift_world()
    T = collections.Counter(W["GV"].deck_attr([ident["id"]]))
    for a in list(T):
        if T[a] and a in ("화상", "출혈", "진동", "파열", "침잠", "호흡", "충전", "파열호흡"):
            T[a] = 5
    ta = {a: 5 for a in (ident.get("associations_kr") or [])}
    G = W["GF"].GiftRun(ident, list(bundle), T, slot=slot, team_assoc=ta, info={"fixer_last": False})
    sup = {sim.KW[k]: 1.0 for k in (ident.get("keywords_kr") or []) if sim.KW.get(k) in sim.KW5}
    G.burn_w = 1.0
    G.sup = set(sup)
    return G, sup


# ── 문장 (퍼징 재료) ──
def text_lines(x):
    """인격·E.G.O 하나의 설명문 줄 (스킬·코인·패시브)."""
    sks = list(x.get("skills") or []) + list(x.get("extra_skills") or []) + list(x.get("defense_skills") or [])
    for k in ("awakening", "corrosion"):
        if x.get(k):
            sks.append(x[k])
    sks += list(x.get("awakening_next") or [])
    out = []
    for s in sks:
        out += (s.get("desc_kr") or "").split("\n")
        for c in s.get("coins") or []:
            for d in c.get("desc_kr") or []:
                out += d.split("\n")
    for p in list(x.get("passives") or []) + list(x.get("support_passives") or []):
        out += (p.get("desc_kr") or "").split("\n")
    return [l for l in out if l.strip()]


def all_lines(with_defs=True):
    """인격 + E.G.O (+ 버프 정의문) 의 서로 다른 설명문 줄."""
    L = {l for x in simenv.ids() + simenv.load("egos.json") for l in text_lines(x)}
    if with_defs:
        L |= {l for d in simenv.defs().values() for l in d.split("\n") if l.strip()}
    return sorted(L)


def ego_pseudo(e):
    """E.G.O 하나를 시뮬이 읽는 가짜 인격으로: 그 수감자의 LCB 수감자 인격 틀에 각성·침식(·재사용 각성) 스킬을 덱 1장씩, 패시브는 E.G.O 패시브."""
    import copy as _c
    base = next((i for i in simenv.ids() if i["sinner_id"] == e["sinner_id"] and i["title_kr"] == "LCB 수감자"), simenv.ids()[0])
    sks = [x for x in [e.get("awakening"), e.get("corrosion")] + list(e.get("awakening_next") or []) if x]
    j = _c.deepcopy(base)
    j["id"] = e["id"]
    j["skills"] = [dict(_c.deepcopy(s), deck_count=1, slot=f"S{k + 1}") for k, s in enumerate(sks)]
    j["extra_skills"] = []
    j["passives"] = [dict(p, desc_kr=p.get("desc_kr") or "") for p in (e.get("passives") or [])]
    j["init_buffs"], j["init_zero"] = [], []
    return j


KNOWN = {"dead_revived", "dead_end_positive", "hp_raise_direct"}   # 따로 xfail 로 기록한 발견 (사망 뒤 회복, 공통 회복 밖 체력 증가)
INFO = {"boss_overkill"}   # 위반이 아니라 정보 (보고서에 빈도만)


# 종류만으로는 안 되는 알려진 발견: (종류, 세부 문장 시작) — 보고서 v4.md F3·F4
KNOWN_DETAIL = (("over_cap", "Breath 횟수 100 > 상한 99"),          # giftreg.angel_cut (캐스크 스피리츠 9180·엔젤스 컷 9178) 이 횟수 상한 없이 +1
                ("zero_per_step", ""))                               # 퍼징: 'N당' 의 N 이 0 이면 conds.value 가 0 으로 나눔


def known_row(r, known=KNOWN):
    if r["kind"] in known or r["kind"] in INFO:
        return True
    return any(r["kind"] == k and all(e["detail"].startswith(d) for e in r["ex"]) for k, d in KNOWN_DETAIL)


def unexpected(col, known=KNOWN):
    """알려진 발견·정보를 뺀 위반 줄. col 은 Collector 또는 줄 목록."""
    rows = col.table() if hasattr(col, "table") else col
    return [r for r in rows if not known_row(r, known)]


# ── 퍼징: 진짜 설명문 줄을 섞어 만든 가짜 인격 (해석기·시뮬이 어떤 문장 조합에도 불변식을 지키는가) ──
FUZZ_NUMS = (0, 1, 2, 3, 5, 10, 15, 30, 50, 99, 150, 999)
_NUM_RE = __import__("re").compile(r"\d+")


def fuzz_ident(seed, pool=None, num_p=0.3):
    """씨앗 하나 -> 가짜 인격. 바탕은 무작위 인격 (데이터 buffs·코인 위력·체력은 그대로), 스킬·코인·패시브 설명문은 전체 줄 모음에서
    무작위로 뽑아 바꾼다. num_p 확률로 줄 안의 수를 극단값(0, 99, 150, 999 …)으로 바꿔 상한·음수 경계를 찌른다."""
    import copy as _c
    rnd = random.Random(seed)
    pool = pool or _fuzz_pool()
    base = rnd.choice(simenv.ids())
    j = _c.deepcopy(base)

    def line():
        l_ = rnd.choice(pool)
        if rnd.random() < num_p:
            l_ = _NUM_RE.sub(lambda m: str(rnd.choice(FUZZ_NUMS)), l_)
        return l_
    for s in j["skills"]:
        s["desc_kr"] = "\n".join(line() for _ in range(rnd.randint(0, 3)))
        for c in s.get("coins") or []:
            c["desc_kr"] = [line() for _ in range(rnd.randint(0, 2))]
    for p in j["passives"]:
        p["desc_kr"] = "\n".join(line() for _ in range(rnd.randint(1, 3)))
    return j


def _fuzz_pool():
    if "fuzz" not in _G:
        _G["fuzz"] = all_lines(with_defs=False)
    return _G["fuzz"]
