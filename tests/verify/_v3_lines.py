"""V3 줄 지우기 관계용 줄 고르기 (2026-12-18).

순수한 이득 줄: 피해량·코인 위력·최종 위력·기본 위력·합 위력 '+N' 이 있고, 비용·부여·얻음·아군·받는 피해·감소·다른 효과 연결이 없는 줄.
지우면 시뮬 결과(턴당 피해, 합 승률)가 늘면 안 된다 (조건이 붙어도 조건이 맞을 때 이득일 뿐이다).
"""
import copy
import re

import simenv

sim = simenv.sim
POS = re.compile(r"(코인 위력|최종 위력|기본 위력|스킬 위력|피해량|합 위력)\s*\+\s*\d+(\.\d+)?%?")
BAD = re.compile(r"받는|아군|감소|소모|대신|-\s*\d|부여|얻|잃|회복|E\.G\.O|에고|변경|발동|재사용|체력|정신력|아래|위 효과|다음 턴|팀|흐트러|사망|처치|"
                 r"크리티컬|치명타|파티|합 패배|패배")
_C = {}


def lines_of(x):
    """편성 공격 스킬(설명·코인)과 전투 패시브의 줄."""
    for s in x["skills"]:
        if s.get("deck_count", 0) > 0 and s["def_type"] == "ATTACK":
            yield from (l.strip() for l in s["desc_kr"].split("\n"))
            for c in s["coins"]:
                for d in c["desc_kr"]:
                    yield from (l.strip() for l in d.split("\n"))
    for p in x["passives"]:
        yield from (l.strip() for l in p["desc_kr"].split("\n"))


def positive_lines():
    """인격 id -> 순수한 이득 줄 목록 (같은 글은 한 번)."""
    if not _C:
        for iid, x in simenv.by_id().items():
            seen = []
            for l in lines_of(x):
                if l and POS.search(l) and not BAD.search(l) and l not in seen:
                    seen.append(l)
            if seen:
                _C[iid] = seen
    return _C


def strip_one(x, line):
    """그 글과 똑같은 줄만 지운 사본 (sim.strip_lines)."""
    return sim.strip_lines(copy.deepcopy(x), lambda l: l == line)


def _psv_sums(x):
    """시뮬이 스스로 판정하는 전투 패시브 규칙(prules)의 피해량 합·위력 합 (run_identity 가 metrics 행 psv_dmg/psv_power 에서 빼는 값)."""
    comp = sim.compile_identity(x, simenv.defs())[0]
    pr = next(iter(comp.values()))["prules"] if comp else []
    d = sum(r["mod"]["dmg"] for r in pr if not r.get("crit") and r.get("psv_x", True))
    p = sum(r["mod"]["coin"] * 2.5 + r["mod"]["final"] + r["mod"]["clash"] + r["mod"]["base"] for r in pr if "⟨en⟩" not in r["line"])
    return d, p


def keep_residual_row(x_full, x_cut, row):
    """줄을 지운 사본용 metrics 행: run_identity 의 '계산식 패시브 나머지'(max(0, psv_dmg - 시뮬 패시브 규칙 합), psv_power 도 같게)가
    원래 인격과 같도록 psv_dmg·psv_power 를 고친다. 이걸 안 하면 시뮬이 판정하던 패시브 줄을 지울 때 계산식 몫이 조건 없는 상수로 되살아난다
    (발견 V3-2: sim.coverage_one 도 같은 행을 그대로 쓴다)."""
    df, pf = _psv_sums(x_full)
    dc, pc = _psv_sums(x_cut)
    rd = max(0.0, (row.get("psv_dmg") or 0) / 100 - df)
    rp = max(0.0, (row.get("psv_power") or 0) - pf)
    return {**row, "psv_dmg": 100 * (rd + dc), "psv_power": rp + pc}


def cover_residual(iid, texts, tcount, trials=60):
    """sim.coverage_one 과 같은 분류·씨앗으로, 지운 사본의 행만 keep_residual_row 로 고쳐 다시 잰 몫 d.
    패시브 규칙 합이 안 바뀌는 분류(고쳐도 같은 값)는 건너뛴다. [(분류, 커밋된 d, 고친 d)]."""
    import audit
    x = simenv.by_id()[iid]
    row = simenv.rows().get(iid, {})
    own = {t for t in re.findall(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", texts[iid]) if tcount.get(t, 0) <= 10}
    cats = [(n, rx.search) for n, _, rx in audit.CATS]
    if own:
        cats.append(("고유 자원·전용 효과", lambda l, own=own: any(f"[{t}]" in l for t in own)))
    com = (simenv.committed_sim().get(iid) or {}).get("sim_cover") or {}
    s0 = _psv_sums(x)
    out, full = [], None
    for n, hit in cats:
        if n not in com or not com[n]["used"]:
            continue
        y = sim.strip_lines(x, lambda l, hit=hit: bool(hit(l)))
        if _psv_sums(y) == s0:
            continue
        if full is None:
            full = sim.run_identity(x, row, "boss", simenv.defs(), seed=iid, trials=trials)
        ab = sim.run_identity(y, keep_residual_row(x, y, row), "boss", simenv.defs(), seed=iid, trials=trials)
        out.append((n, com[n]["d"], round((full["sim_total"] - ab["sim_total"]) / max(full["sim_total"], 0.01), 3)))
    return out
