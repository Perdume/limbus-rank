"""점수에 반영되지 않은 효과를 인격별로 센다. score.py 다음에 실행한다.

설명문을 줄 단위로 훑어 계산식이 수치로 쓰지 않는 효과 종류를 분류한다.
출력: data/rankings/unmodeled_audit.csv, data/rankings/unmodeled_by_tier.csv, viewer/metrics.json 의 인격 행에 gap, gap_n 추가
"""
import csv
import json
import os
import re
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
SELF_BUFF = "공격 레벨 증가|공격 위력 증가|위력 증가|피해량 증가|합 위력 증가|수비 위력 증가|방어 레벨 증가|신속|참격 피해량 증가|관통 피해량 증가|타격 피해량 증가|참격 위력 증가|관통 위력 증가|타격 위력 증가"
DEBUFF = "속박|마비|취약|공격 레벨 감소|방어 레벨 감소|공격 위력 감소|수비 위력 감소|위력 감소|피해량 감소|받는 피해량 증가|내성 약화|무장 해제|침묵"
# (이름, 반영 정도, 정규식). 반영 정도: 없음 = 점수에 전혀 안 들어감, 일부 = 종류나 줄 수만 셈
CATS = [
    # 코인 재사용은 2026-12-02 부터 피해 계산·시뮬레이션에 들어간다 (pipeline/reuse.py). 남은 것은 처치 시 스킬 재사용
    ("스킬 재사용", "없음", r"스킬[^\n]{0,6}재사용(?!이 불가능|할 수 없)"),
    ("추가 공격 자동 발동", "일부", r"(일방 ?공격|'[^']+' ?(발동|사용)|‘[^’]+’ ?(을|를)? ?(발동|사용)|로 발동됨)"),
    ("스킬 변경·형태 전환", "일부", r"(스킬.{0,20}(로|으로) (변경|적용)|(로|으로) 변경됨|(로|으로) 적용됨)"),
    ("광역 공격(가중치)", "일부", r"가중치"),
    ("보호막·체력 회복", "없음", r"(보호막|체력.{0,20}회복)"),
    ("받는 피해 감소·보호", "없음", r"(\[보호\]|받는 .{0,20}피해량.{0,12}감소|피해량이 .{0,20}감소)"),
    ("자신·아군에게 거는 강화 상태", "일부", r"\[(" + SELF_BUFF + r")\]"),
    ("적 약화의 실제 수치", "일부", r"\[[^\]]*(" + DEBUFF + r")[^\]]*\]"),
    ("파괴 불가 코인", "일부", r"파괴 불가"),
    ("치명타", "일부", r"(치명타|크리티컬)"),
    ("정신력 회복·소모", "없음", r"정신력.{0,20}(회복|감소|증가|소모)"),
    ("공명 조건 효과", "없음", r"공명"),
    ("사망·부활·불사 효과", "없음", r"(사망|부활|체력이 1 미만으로 감소하지)"),
    ("흐트러짐 관련", "없음", r"흐트러짐"),
    ("속도·행동 순서", "없음", r"(속도|\[신속\]|\[속박\])"),
    ("진동 폭발·출혈 발동 등 상태 즉시 발동", "일부", r"(진동 폭발|1회 발동|\] 발동)"),
]
CATS = [(n, lv, re.compile(rx)) for n, lv, rx in CATS]


def lines_of(i):
    out = []
    for key, kind in (("passives", "전투 패시브"), ("support_passives", "서포트 패시브"), ("skills", "스킬"), ("extra_skills", "추가 스킬")):
        for x in i.get(key, []):
            for l in x.get("desc_kr", "").split("\n"):
                if l.strip():
                    out.append((kind, l.strip()))
            for c in x.get("coins", []):
                for l in c.get("desc_kr", []):
                    for l2 in l.split("\n"):
                        if l2.strip():
                            out.append((kind, l2.strip()))
    return out


def main():
    mp = os.path.join(ROOT, "viewer", "metrics.json")
    metrics = json.load(open(mp, encoding="utf-8"))
    idents = {i["id"]: i for i in json.load(open(os.path.join(D, "identities.json"), encoding="utf-8"))}
    texts = {i: " ".join(l for _, l in lines_of(x)) for i, x in idents.items()}
    tcount = Counter(t for t in set().union(*[set()]) ) if False else Counter(t for tx in texts.values() for t in set(re.findall(r"\[([^\]]+)\]", tx)))
    simp = os.path.join(D, "sim.json")
    cover = {o["id"]: o.get("sim_cover", {}) for o in json.load(open(simp, encoding="utf-8"))} if os.path.exists(simp) else {}
    rows = []
    for r in metrics["identities"]:
        ids = [int(p) for p in str(r.get("pair_ids") or r["id"]).split("/")]
        ls = [l for i in ids for l in lines_of(idents[i])]
        slots = len(ids)
        cnt = Counter()
        hit_lines = 0
        for kind, l in ls:
            hit = False
            for n, lv, rx in CATS:
                if rx.search(l):
                    cnt[n] += 1
                    hit = True
            hit_lines += hit
        own = sorted({t for i in ids for t in re.findall(r"\[([^\]]+)\]", texts[i]) if tcount[t] <= 10}, key=lambda t: (tcount[t], t))
        if own:
            cnt["고유 자원·전용 효과"] = len(own)
        # 세 번째 값: 시뮬레이터가 그 효과를 실행하면 턴당 피해 중 그 효과의 몫(sim.py coverage), 실행하지 않으면 None
        cv = cover.get(r["id"], {})
        lv = {n: l for n, l, _ in CATS}
        gap = sorted(((n, round(c / slots, 1), (cv[n]["d"] if cv.get(n, {}).get("used") else None), lv.get(n, "일부")) for n, c in cnt.items()), key=lambda x: -x[1])
        r["gap"] = gap
        r["gap_n"] = round(hit_lines / slots, 1)
        r["gap_share"] = round(hit_lines / max(1, len(ls)), 2)
        r["gap_own"] = own[:12]
        rows.append((r, cnt, len(ls) / slots, slots))
    json.dump(metrics, open(mp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    names = [n for n, _, _ in CATS] + ["고유 자원·전용 효과"]
    level = {n: lv for n, lv, _ in CATS}
    level["고유 자원·전용 효과"] = "일부"
    os.makedirs(os.path.join(D, "rankings"), exist_ok=True)
    with open(os.path.join(D, "rankings", "unmodeled_audit.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rank", "tier", "sinner", "title", "score", "effect_lines", "unmodeled_lines", "unmodeled_share"] + names + ["own_terms"])
        for r, cnt, n, slots in sorted(rows, key=lambda x: x[0]["rank_holistic"]):
            w.writerow([r["rank_holistic"], r["tier_holistic"], r["sinner"], r["title"], r["score_holistic"], round(n, 1), r["gap_n"], r["gap_share"]]
                       + [round(cnt[k] / slots, 1) for k in names] + [" / ".join(r["gap_own"])])
    with open(os.path.join(D, "rankings", "unmodeled_by_tier.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["category", "reflected", "S_avg", "A_avg", "B_avg", "C_avg", "D_avg", "S_have", "A_have", "B_have"])
        for k in names:
            g = {t: [cnt[k] / slots for r, cnt, n, slots in rows if r["tier_holistic"] == t] for t in "SABCD"}
            w.writerow([k, level[k]] + [round(sum(g[t]) / max(1, len(g[t])), 2) for t in "SABCD"] + [f"{sum(1 for v in g[t] if v > 0)}/{len(g[t])}" for t in "SAB"])
    print(f"[audit] 미반영 효과 집계: 인격 {len(rows)}개, 분류 {len(names)}종")


if __name__ == "__main__":
    main()
