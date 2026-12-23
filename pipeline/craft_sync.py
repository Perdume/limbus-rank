"""도상구축: 동기화 1~4단계별 인격 점수 (2026-12-04 사용자 요청 "도상구축 계산하도록 해봐").

도상구축은 인격을 동기화 1단계로 받아 조각으로 4단계까지 올리는 모드라서, 동기화 4단계 점수 하나로는 초반 강함을 못 본다.
원본에는 스킬(gaksungLevel)·패시브(level)·시작 버프가 동기화 단계별로 따로 있으므로, 계산 전체(build -> score -> sim -> score)를
동기화 1·2·3단계로 한 번씩 더 돌린다 (sources/craft_sync/u<N>/ 작업 폴더, 셋을 동시에).

점수 맞추기: score.py 의 종합 판단은 모든 단계가 표준화(z)라서, 단계마다 따로 돌리면 "그 단계 인격들 사이 순위"만 남고
4단계보다 얼마나 약한지는 사라진다. 그래서 4단계 실행에서 각 표준화의 평균·표준편차를 재 두고, 1~3단계 원시 지표를
같은 평균·표준편차로 다시 합쳐 4단계와 같은 눈금의 점수를 만든다 (score.py 의 종합 판단 식을 그대로 옮김).
4단계 값으로 되짚어 공식 점수와 같은지 확인하고, 어긋나면 경고한다 (score.py 식이 바뀌었다는 뜻).

직접 읽은 보정(manual/kit_review.jsonl)은 4단계 원문을 읽고 매긴 값이라, 그 단계에 있는 설명문 줄 비율(숫자 뺀 줄 기준)만큼만 넣는다 (가정).
덱 결속(c_cohesion)은 편성 관계라 4단계 값을 그대로 쓴다 (2026-12-11 부터 종합 판단 가중치에 없어 점수에는 안 들어감).
2026-12-11 main 합치기 때 score.py 식에 맞춤: 시뮬 피해에 직접 피해가 당긴 흐트러짐 몫, 시뮬 키워드는 키워드 값(sim_kwv), 생존 보정 자리는 시뮬 생존과 섞은 값.

사용: python pipeline/craft_sync.py          (1~3단계 실행 후 data/craft_sync.json)
      python pipeline/craft_sync.py --reuse  (작업 폴더의 지난 실행 결과로 점수만 다시)
"""
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys

from score import support_points

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
WORK = os.path.join(ROOT, "sources", "craft_sync")
STEPS = [["build.py"], ["score.py"], ["sim.py"], ["score.py"], ["score.py", "--feedback"]]

# score.py 종합 판단의 기준 구성 (combine 가중치). score.py 를 고치면 여기도 맞출 것: 4단계 되짚기 검사가 어긋남을 알려 준다.
PARTS = {
    "c_damage": {"rot_dmg_psv": 0.6, "burst_log": 0.25, "rot_dmg_sp45": 0.15},
    "c_clash": {"rot_clash_eff_cond": 0.35, "rot_clash_eff_sp45": 0.2, "rot_clash_eff_sp0": 0.15, "rot_max_power_psv": 0.15, "psv_power": 0.15},
    "c_keyword": {"kw_main": 0.45, "status_total": 0.25, "rot_status_dmg": 0.15, "kw_use": 0.15},
    "c_support": {"sup_passive_ally": 0.3, "sup_support_ally": 0.15, "sup_skill_ally": 0.2, "sup_debuffs": 0.15, "sup_polar": 0.2},
}
ADJ = {"c_damage": "adj_dmg", "c_clash": "adj_clash", "c_keyword": "adj_kw", "c_support": "adj_sup"}
SIMK = {"c_damage": "dmg", "c_keyword": "kw", "c_clash": "clash", "c_support": "sup"}
KWS = ["화상", "출혈", "진동", "파열", "침잠", "호흡", "충전"]


def link_dir(src, dst):
    """원본 폴더를 작업 폴더에 잇는다. 윈도우는 관리자 권한 없이 심볼릭 링크를 못 만들 수 있어 정션(mklink /J), 그것도 안 되면 복사 (2026-12-11)."""
    try:
        os.symlink(src, dst, target_is_directory=True)
        return
    except OSError:
        if os.name != "nt":
            raise
    if subprocess.run(["cmd", "/c", "mklink", "/J", dst, src], capture_output=True).returncode != 0:
        shutil.copytree(src, dst)


def run_uptie(u):
    """작업 폴더 u<N> 에 코드·설정·입력을 복사하고 동기화 u 단계로 계산 전체를 돌린다 (Popen 반환)."""
    w = os.path.join(WORK, f"u{u}")
    if os.path.isdir(w):
        shutil.rmtree(w)
    os.makedirs(os.path.join(w, "sources"))
    for d in ("pipeline", "manual", "data", "viewer"):
        shutil.copytree(os.path.join(ROOT, d), os.path.join(w, d), ignore=shutil.ignore_patterns("__pycache__", "flow"))
    for s in ("openlethe", "story-data"):
        link_dir(os.path.join(ROOT, "sources", s), os.path.join(w, "sources", s))
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    cfg["assumptions"]["uptie"] = u
    json.dump(cfg, open(os.path.join(w, "config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    script = " && ".join(f'"{sys.executable}" pipeline/{" ".join(s)}' for s in STEPS)
    # LIMBUS_SIM_LIGHT=1: 이 실행이 안 쓰는 시뮬 계산(미반영 집계, 거울 던전 스킬 교체)을 건너뜀 (2026-12-22, 124 -> 89초 @32코어, 결과 같음)
    return subprocess.Popen(script, shell=True, cwd=w, stdout=open(os.path.join(w, "log.txt"), "w"), stderr=subprocess.STDOUT,
                            env=dict(os.environ, LIMBUS_SIM_LIGHT="1"))


def load_run(base):
    m = json.load(open(os.path.join(base, "data", "metrics.json"), encoding="utf-8"))["identities"]
    sim = {o["id"]: o for o in json.load(open(os.path.join(base, "data", "sim.json"), encoding="utf-8"))}
    ids = {i["id"]: i for i in json.load(open(os.path.join(base, "data", "identities.json"), encoding="utf-8"))}
    return {r["id"]: r for r in m}, sim, ids


def norm_lines(i):
    """설명문 줄(스킬·코인·패시브·서포트 패시브)을 숫자를 지운 꼴로. 동기화 단계 사이에 수치만 바뀐 줄은 같은 줄로 본다."""
    out = set()
    sk = i.get("skills", []) + i.get("extra_skills", []) + i.get("defense_skills", [])
    txt = [s.get("desc_kr", "") for s in sk] + [d for s in sk for c in s.get("coins", []) for d in c.get("desc_kr", [])]
    txt += [p.get("desc_kr", "") for p in i.get("passives", []) + i.get("support_passives", [])]
    for t in txt:
        for l in str(t).split("\n"):
            l = re.sub(r"[\d.+\-%]+", "#", re.sub(r"\s+", "", l))
            if len(l) > 3:
                out.add(l)
    return out


class Scale:
    """4단계 실행의 표준화 눈금을 재 두고(fit), 같은 눈금으로 다른 단계 행을 점수로 바꾼다(score)."""

    def __init__(self, cfg):
        self.w = cfg["presets"]["holistic"]["weights"]
        A = cfg.get("assumptions", {})
        self.sim_w = A.get("sim_weight", 0.4)
        self.aoe = A.get("aoe_value", 0.3)
        self.surv_w = A.get("surv_adj_weight", 0.2)
        self.st = {}

    @staticmethod
    def _ms(vals):
        vals = [v for v in vals if v is not None]
        mu = sum(vals) / len(vals)
        return mu, (math.sqrt(sum((x - mu) ** 2 for x in vals) / len(vals)) or 1.0)

    def _z(self, key, v, fit, pop):
        if fit:
            self.st[key] = self._ms(pop)
        mu, sd = self.st[key]
        return 0.0 if v is None else (v - mu) / sd

    def simv(self, r, o, k):
        """score.py simv 와 같은 식 (직접 피해 + 직접 피해가 당긴 흐트러짐 팀 몫, 키워드 값 sim_kwv, 시뮬 생존, 팀 기여 sim_sup)."""
        if k == "dmg":
            aoe = 1 + self.aoe * min(max((r.get("aoe_ratio") or 1) - 1, 0), 2)
            stg_hit = (o.get("sim_stg_team") or 0.0) - (o.get("sim_stg_kw") or 0.0)
            return math.log1p(max(0.0, o["sim_dmg"] * aoe + stg_hit))
        if k == "kw":
            if "sim_kwv" in o:
                return math.log1p(max(0.0, o["sim_kwv"]))
            return math.log1p(max(0.0, o["sim_kw"] - (o.get("sim_tb") or 0.0)))
        if k in ("surv", "sup"):
            return o.get("sim_" + k)
        return ((o["sim_clash"] or 0) + (o["sim_clash_strong"] or 0)) / 2

    def simw(self, o):
        return self.sim_w * (1 - (o.get("sim_unparsed") or 0)) * (0.5 if o.get("sim_shared") else 1)

    def run(self, rows, sim, fit, adj_f=None, coh=None):
        """rows: {id: metrics 행}. 반환 {id: {c_*, holistic}}. fit=True 면 이 행들로 눈금을 잰다(4단계)."""
        ids = list(rows)
        R = {i: dict(rows[i]) for i in ids}
        for i in ids:
            R[i]["burst_log"] = math.log1p(R[i].get("burst_dmg_psv") or 0)
            kws = [k for k in KWS if k in str(R[i].get("keywords", "")).split("/")]
            zs = [max(-1.0, min(2.0, self._z("st_" + k, R[i].get("st_" + k), False, None))) for k in kws] if not fit else None
            R[i]["_kws"], R[i]["_zs"] = kws, zs
        if fit:
            for k in KWS:
                self._z("st_" + k, None, True, [R[i].get("st_" + k) for i in ids])
            for i in ids:
                R[i]["_zs"] = [max(-1.0, min(2.0, self._z("st_" + k, R[i].get("st_" + k), False, None))) for k in R[i]["_kws"]]
        for i in ids:
            R[i]["kw_main"] = max(R[i]["_zs"] or [-1.0])
        out = {i: {} for i in ids}
        for c, parts in PARTS.items():
            if fit:
                for k in parts:
                    self._z(k, None, True, [R[i].get(k) for i in ids])
            raw = {i: sum(w * self._z(k, R[i].get(k), False, None) for k, w in parts.items()) for i in ids}
            if fit:
                self._z("raw_" + c, None, True, list(raw.values()))
            for i in ids:
                v = min(self._z("raw_" + c, raw[i], False, None), 2.5)
                v += (R[i].get(ADJ[c]) or 0.0) * (adj_f.get(i, 1.0) if adj_f else 1.0)
                out[i][c] = v
            if c in SIMK:
                k = SIMK[c]
                sv = {i: v for i, v in ((i, self.simv(R[i], sim[i], k)) for i in ids if i in sim) if v is not None}
                if not sv:   # 팀 기여를 재기 전에 만든 sim.json
                    continue
                if fit:
                    self.st["sim_" + k] = (statistics.mean(sv.values()), statistics.pstdev(sv.values()) or 1)
                mu, sd = self.st["sim_" + k]
                for i, x in sv.items():
                    z = max(-2.5, min(2.5, (x - mu) / sd))
                    w = self.simw(sim[i])
                    out[i][c] = support_points(out[i][c], z, w) if k == "sup" else (1 - w) * out[i][c] + w * z
        # 생존 보정 자리 = (1 - 시뮬 비중) x 직접 읽은 생존 보정 + 시뮬 비중 x 시뮬 생존 z (score.py surv_mix, 2026-12-07)
        sv = {i: self.simv(R[i], sim[i], "surv") for i in ids if i in sim and sim[i].get("sim_surv") is not None}
        if fit and sv:
            self.st["sim_surv"] = (statistics.mean(sv.values()), statistics.pstdev(sv.values()) or 1)
        for i in ids:
            adj = (R[i].get("adj_surv") or 0.0) * (adj_f.get(i, 1.0) if adj_f else 1.0)
            if i in sv and "sim_surv" in self.st:
                mu, sd = self.st["sim_surv"]
                w = self.simw(sim[i])
                adj = (1 - w) * adj + w * max(-2.5, min(2.5, (sv[i] - mu) / sd))
            out[i]["_surv"] = adj
        for i in ids:
            out[i]["c_cohesion"] = (coh or rows)[i].get("c_cohesion", 0.0) if coh is None or i in coh else 0.0
            out[i]["c_support"] = max(out[i]["c_support"], 0.0)
        tot = sum(self.w.values())
        for c in self.w:
            if fit:
                self._z("fin_" + c, None, True, [out[i][c] for i in ids])
        hw = {c: w for c, w in self.w.items() if c != "c_cohesion"}   # score.py score_solo: 덱 결속을 뺀 인격 점수 (덱 점수의 기본)
        for i in ids:
            surv = self.surv_w * out[i]["_surv"]
            h = sum(w * self._z("fin_" + c, out[i][c], False, None) for c, w in self.w.items()) / tot
            out[i]["holistic"] = h + surv + (R[i].get("team_adj") or 0.0)   # 소속 아군 할인 (score.py, 그 단계 실행의 값). 덱 바탕 solo 는 실제 편성으로 따로 덜므로 뺀 채로
            out[i]["solo"] = sum(w * self._z("fin_" + c, out[i][c], False, None) for c, w in hw.items()) / sum(hw.values()) + surv
        return out


def main():
    reuse = "--reuse" in sys.argv
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    ups = [1, 2, 3]
    if not reuse:
        os.makedirs(WORK, exist_ok=True)
        procs = {u: run_uptie(u) for u in ups}
        for u, p in procs.items():
            if p.wait() != 0:
                sys.exit(f"[craft_sync] 동기화 {u}단계 계산 실패: {os.path.join(WORK, f'u{u}', 'log.txt')}")
    rows4, sim4, ids4 = load_run(ROOT)
    S = Scale(cfg)
    s4 = S.run(rows4, sim4, fit=True)
    err = max(abs(s4[i]["holistic"] - rows4[i]["score_holistic"]) for i in rows4)
    if err > 0.01:
        print(f"[craft_sync] 경고: 4단계 되짚기 오차 {err:.3f} (score.py 종합 판단 식이 바뀌었으면 PARTS 를 맞출 것)")
    lines4 = {i: norm_lines(x) for i, x in ids4.items()}
    out = {i: {"s4": round(rows4[i]["score_holistic"], 4), "solo4": round(s4[i]["solo"], 4)} for i in rows4}
    for u in ups:
        rows_u, sim_u, ids_u = load_run(os.path.join(WORK, f"u{u}"))
        cov = {}
        for i in rows4:
            # 짝 인격(쐐기)은 두 인격 줄을 합친 비율
            members = [i] + [int(p) for p in str(rows4[i].get("pair_ids") or "").split("/") if p]
            a = set().union(*(lines4.get(m, set()) for m in members))
            b = set().union(*(norm_lines(ids_u[m]) for m in members if m in ids_u))
            cov[i] = len(a & b) / len(a) if a else 1.0
        su = S.run({i: rows_u[i] for i in rows4 if i in rows_u}, sim_u, fit=False, adj_f=cov, coh=rows4)
        for i in rows4:
            if i in su:
                out[i][f"s{u}"] = round(su[i]["holistic"], 4)
                out[i][f"solo{u}"] = round(su[i]["solo"], 4)
                out[i][f"text{u}"] = round(cov[i], 3)
                for c in ("c_damage", "c_clash", "c_keyword", "c_support"):
                    out[i][f"{c[2:]}{u}"] = round(su[i][c], 3)
        for c in ("c_damage", "c_clash", "c_keyword", "c_support"):
            for i in rows4:
                out[i][f"{c[2:]}4"] = round(s4[i][c], 3)
    meta = {"check_err": round(err, 4), "note": "s1~s4: 동기화 단계별 종합 판단 (4단계 눈금). textN: 그 단계 설명문 줄 비율 (직접 읽은 보정에 곱함)"}
    for u in ups + [4]:
        v = [o[f"s{u}"] for o in out.values() if f"s{u}" in o]
        meta[f"mean_s{u}"] = round(sum(v) / len(v), 4)
    json.dump({"meta": meta, "identities": {str(k): v for k, v in out.items()}},
              open(os.path.join(D, "craft_sync.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"[craft_sync] 동기화 단계별 종합 판단 평균: " + ", ".join(f"{u}단계 {meta[f'mean_s{u}']:+.3f}" for u in ups + [4])
          + f" (4단계 되짚기 오차 {err:.4f})")


if __name__ == "__main__":
    main()
