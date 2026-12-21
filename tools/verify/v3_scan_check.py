"""V3 전체 명단 훑기(v3_scan.py) 결과 판정 (2026-12-18).

v3_scan 의 JSON 줄(씨앗 = 인격 id, 시행 200, 기준과 바꾼 입력 한 번씩)을 관계마다 판정한다.
- 'same' 관계(칭호 이름, 패시브 순서)는 값이 하나도 달라지면 안 된다.
- 단조 관계는 씨앗 1개로 상대 2% (합 승률은 0.02) 넘게 거꾸로 간 인격을 의심으로 모으고, 의심만 씨앗 6개 짝 비교(_v3_meta.paired)로 다시 재서
  평균 차이가 짝 표준오차 3배·상대 2% 를 모두 넘으면 확인으로 친다. 확인은 프로세스 여러 개로 (fork).
- 'dist' 관계(스킬 목록 순서)는 덱 분포가 같으므로 전체 명단 평균 상대 차이가 0 근처인지와 5% 넘게 갈린 인격 수만 본다.
사용: python tools/verify/v3_scan_check.py /tmp/limbus_verify_out/v3_scan_*.jsonl [--procs 4] [--out /tmp/limbus_verify_out/v3_scan_check.json]
"""
import argparse
import copy
import json
import multiprocessing as mp
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
sys.path.insert(0, os.path.join(ROOT, "tools", "verify"))
import simenv  # noqa: E402

simenv.setup()
import _v3_meta as M  # noqa: E402
import v3_scan as SC  # noqa: E402

# 관계: (종류, [(결과 키, 나빠지는 쪽)], 뜻)
RULES = {
    "ebase": ("mono", [("sim_clash", "higher"), ("sim_taken", "lower")], "보스 기본 위력 +2: 합 승률이 오르지 않고 받는 피해가 줄지 않는다"),
    "rename": ("same", [], "칭호 이름만 바꿈: 결과 똑같음"),
    "revpsv": ("same", [], "패시브 순서 뒤집기: 결과 똑같음"),
    "revsk": ("dist", [("sim_total", None)], "스킬 목록 뒤집기: 덱 분포가 같아 평균이 같음"),
    "sup0": ("mono", [("sim_kw", "higher")], "팀 키워드 공급 없음: 키워드 피해가 늘지 않는다"),
    "sup2": ("mono", [("sim_kw", "lower")], "팀 키워드 공급 2배: 키워드 피해가 줄지 않는다"),
    "psv": ("mono", [("sim_dmg", "lower")], "패시브 피해량 +20%p: 직접 피해가 줄지 않는다"),
    "spd3": ("mono", [("sim_dmg", "lower")], "속도 +3: 직접 피해가 줄지 않는다 (발견 V3-3)"),
    "noally": ("mono", [("sim_total", "higher")], "팀원이 주는 자기 버프 없음: 합계가 늘지 않는다"),
    "noneg": ("mono", [("sim_total", "higher")], "팀원이 거는 다른 부정 효과 없음: 합계가 늘지 않는다"),
    "blkother": ("mono", [("sim_total", "higher")], "자기 키워드가 아닌 키워드 끄기: 합계가 늘지 않는다 (자기 손해 키워드는 예외)"),
}


def _bad(b, a, worse, key):
    if b is None or a is None:
        return False
    d = (b - a) if worse == "lower" else (a - b)
    floor = 0.02 if key == "sim_clash" else max(0.02 * abs(b), 0.1)
    return d > floor


def _confirm(job):
    iid, rel, key, worse = job
    x1, patch, kw = SC.REL[rel](M.ident(iid))
    row = kw.pop("row", None)
    alt = dict(kw)
    if row is not None:
        alt["row"] = row
    st = M.paired(iid, make=(lambda _x, x1=x1: copy.deepcopy(x1)), patch=patch, key=key, k=6, trials=200, alt_kw=alt)
    ok = M.violates(st, worse, kz=3.0, rel=0.02, absf=0.02 if key == "sim_clash" else 0.1)
    return {"id": iid, "rel": rel, "key": key, "confirmed": ok, "line": M.fmt(iid, st), "diff": st["diff"], "rel_diff": st["rel"],
            "se": st["se"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--procs", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--out", default="/tmp/limbus_verify_out/v3_scan_check.json")
    a = ap.parse_args()
    recs = [json.loads(l) for f in a.files for l in open(f, encoding="utf-8") if l.strip()]
    out, jobs = {}, []
    for rel, (kind, keys, what) in RULES.items():
        rs = [r for r in recs if rel in r and r[rel]]
        o = {"what": what, "n": len(rs)}
        if kind == "same":
            o["differ"] = [r["id"] for r in rs if r[rel] != {k: v for k, v in r["base"].items() if k in r[rel]}]
        elif kind == "dist":
            k = keys[0][0]
            d = [(r[rel][k] - r["base"][k]) / max(1e-9, abs(r["base"][k])) for r in rs if r["base"][k]]
            o.update(mean_rel=round(statistics.mean(d), 4), se=round(statistics.stdev(d) / len(d) ** 0.5, 4), over5=sum(1 for x in d if abs(x) > 0.05))
        else:
            for key, worse in keys:
                sus = [r["id"] for r in rs if _bad(r["base"][key], r[rel][key], worse, key)]
                o[f"suspect_{key}"] = sus
                jobs += [(i, rel, key, worse) for i in sus]
        out[rel] = o
    with mp.get_context("fork").Pool(a.procs) as pool:
        conf = pool.map(_confirm, jobs, chunksize=1)
    for c in conf:
        o = out[c["rel"]]
        o.setdefault(f"confirmed_{c['key']}", [])
        if c["confirmed"]:
            o[f"confirmed_{c['key']}"].append(c["line"])
    json.dump({"rules": out, "confirm": conf}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for rel, o in out.items():
        print(rel, o["what"], "| 인격", o["n"], "|", {k: (len(v) if isinstance(v, list) else v) for k, v in o.items() if k not in ("what", "n")})


if __name__ == "__main__":
    main()
