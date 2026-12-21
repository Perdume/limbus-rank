"""V2 손계산 기준 ⑤ (차이 검증): 실제 인격의 덱 스킬 모양으로 sim 의 합과 정확한 합 계산을 맞대기.

인격의 덱 스킬 3개(등급 1·2·3, 3·2·1장)를 설명문·부여 없이 그대로 옮긴 합성 인격을 정신력 45 고정, 보스 흐트러짐 끔으로 돌린다.
이때 sim 합 승률은 "턴마다 그 스킬을 쓸 확률(덱 순환 정확 열거) x 그 스킬의 정확한 보스 합 승률" 의 평균과 같아야 한다.

같은 표(<outdir>/v2_real_identity_clash.tsv)에 실제 값도 나란히 남긴다:
- sim.json sim_clash (설명문 효과·정신력 변화·보스 흐트러짐이 다 들어간 엔진 값),
- metrics.json rot_clash_win_sp45 (score.py: 24개 패널 상대, 앞면 95%, 3:2:1 가중) — 두 모형이 다른 이유를 보고서 v2 에 나눠 적는다.
"""
import pytest

import _v2_oracle as O

USAGE = None


def _usage():
    global USAGE
    if USAGE is None:
        USAGE = O.deck_usage({1: 3, 2: 2, 3: 1})
    return USAGE


def _deck(i):
    return [s for s in i["skills"] if s.get("deck_count", 0) > 0 and s["coins"] and s["def_type"] == "ATTACK"]


def _signed(s):
    return [c["power"] if c["op"] == "ADD" else -c["power"] for c in s["coins"]]


def _expected(i, p=0.95, weights=None):
    """덱 순환 8턴 사용 확률(또는 주어진 등급 가중)로 평균한 정확한 보스 합 승률 (합을 하는 스킬만)."""
    num = den = 0.0
    for s in _deck(i):
        if not s["can_clash"]:
            continue
        oc = s["offense_correction"] or 0   # 공격 레벨 차 합 위력 (3 차이마다 1, 높은 쪽만; 표준 보스 레벨 = 인격 레벨, 적 보정 0)
        w, _, _ = O.clash(s["base_power"] + (oc // 3 if oc > 0 else 0), _signed(s), p, 5 + ((-oc) // 3 if oc < 0 else 0), 3, 3)
        u = weights[s["tier"]] if weights else sum(t[s["tier"]] for t in _usage())
        num += u * sum(w.values())
        den += u
    return num / den


def _stripped(i, trials, seed):
    sk = [O.skill(s["base_power"], _signed(s), tier=s["tier"], deck=s["deck_count"], sid=k, can_clash=s["can_clash"],
                  oc=s["offense_correction"]) for k, s in enumerate(_deck(i))]
    with O.ctl(hooks=O.pin_sp(45)):
        return O.run(O.ident(sk), trials, seed=seed)["sim_clash"]


def _check(i, trials):
    cw = _expected(i)
    got = _stripped(i, trials, seed=i["id"])
    return cw, got, abs(got - cw) <= O.tol(cw * (1 - cw), trials * 8, 3)


@pytest.mark.parametrize("iid", [10101, 10705, 10917])
def test_stripped_identity_clash_matches_exact(env, iid):
    """LCB 이상(1코인 스킬), 진창다지기 인격 10705(빼기 코인), 수선실 로쟈 10917(합 불가 S1): 맨 스킬 합 승률 = 정확한 값."""
    cw, got, ok = _check(env.by_id()[iid], 500)
    assert ok, (iid, got, cw)


@pytest.mark.slow
def test_all_identities_stripped_clash(env, outdir):
    """199명 전부: 맨 스킬 합 승률이 정확한 값과 표준오차 안. 표에 sim.json·score 값을 나란히 남긴다."""
    cs, rows, bad = env.committed_sim(), [], []
    met = env.rows()
    for i in env.ids():
        cw, got, ok = _check(i, 400)
        cw321 = _expected(i, weights={1: 3, 2: 2, 3: 1})
        sj = (cs.get(i["id"]) or {}).get("sim_clash")
        mr = met.get(i["id"], {})
        rows.append((i["id"], i["sinner_kr"], i["title_kr"], round(cw, 4), got, round(cw321, 4), sj, mr.get("rot_clash_win_sp45"), mr.get("rot_clash_win_sp0")))
        if not ok:
            bad.append(rows[-1])
    with open(f"{outdir}/v2_real_identity_clash.tsv", "w", encoding="utf-8") as f:
        f.write("id\t수감자\t인격\t정확_보스45_덱순환\t시뮬_맨스킬\t정확_보스45_321\tsim.json_sim_clash\tscore_rot_clash_win_sp45\tscore_rot_clash_win_sp0\n")
        for r in rows:
            f.write("\t".join(map(str, r)) + "\n")
    assert not bad, bad[:5]
