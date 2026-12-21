"""V5 원본 독립 재추출 대조 — 시뮬이 쓰는 버프 정의 vs 정적 버프 데이터 (2026-12-18 검증 V5).

인격마다 그 인격이 실제로 가리키는 버프 id(원본 KR 문구의 [영문 id] + 스킬 부여 데이터 + 시작 버프, 7대 키워드만이 아니라 전부)에 대해
- 정의문: 시뮬 sim.load_defs() 가 그 이름에 쓰는 정의가 그 id 의 정의인지 (같은 이름의 적·이벤트판 정의를 쓰지 않는지)
- 턴 종료: 정적 buffClass VolatileBuff·LoseAllStack…End(소멸), LoseStackOnRoundEnd(수치 감소), LoseTurnOnRoundEnd(횟수 감소)를
  엔진 규칙(one_turn·def_life·DECAY_RE·7대 키워드 처리)이 같은 꼴로 하는지
- 최댓값: 정적 maxStack 과 엔진 상한(정의문 '최댓값 N')
을 견준다. 메커니즘 스크립트가 OWNS·SOURCES 로 맡은 자원은 뺀다. 판정 표: tools/verify/v5_diff.py, 영향: tools/verify/v5_impact.py.
"""
import pytest

import _v5_buff as V

# 발견 (보고서 /tmp/limbus_verify/reports/v5.md (d)): 시뮬 영향은 tools/verify/v5_impact.py 로 잰 값 (보스전 trials 200).
# 2026-12-21 엔진을 고쳐 아래 발견은 모두 풀렸다 (각 테스트 docstring). 목록은 '새 어긋남 없음' 테스트의 허용 범위로 남긴다.
DEF_EFFECT = {   # 효과 수치가 다른 정의를 쓰는 경우
    (10110, "ReloadLament", "재장전"),
    (10115, "UnlockBuffAlly_1", "해금 - I"), (10115, "UnlockBuffAlly_2", "해금 - II"), (10115, "UnlockBuffAlly_3", "해금 - III"),
    (10314, "UnlockBuffAlly_1", "해금 - I"), (10314, "UnlockBuffAlly_2", "해금 - II"), (10314, "UnlockBuffAlly_3", "해금 - III"),
    (10314, "Blandishment", "당연한 믿음"),
    (11215, "SelfChargeAlly", "자가 충전"),
}
DEF_TEXT_ONLY = {   # 설명 글만 다르고 수치 효과가 없는 표식 (영향 없음)
    (10115, "IndexPrescript_Base_2nd", "지령"), (10314, "IndexPrescript_Base_2nd", "지령"), (10314, "IndexPrescriptDon_2", "지령[단말기] III"),
}
VANISH = {
    (10113, "BoseProjektil", "찢어진 추억", "VolatileBuff"), (10412, "BoseProjektil", "찢어진 추억", "VolatileBuff"),
    (10310, "SwirlingBloodPersonality", "일렁임【혈귀】", "VolatileBuff"), (10712, "BlackCloudBlade", "흑운도", "VolatileBuff"),
    (10815, "AengduNewArmIshmael", "도깨비팔", "VolatileBuff"),
}
LOSE_STACK = {
    (10304, "NailPersonality", "못", "x0.5"), (10704, "NailPersonality", "못", "x0.5"),
    (10613, "HeishouAttack", "뜻에 따라, 베겠습니다.", 1), (10617, "NoirBindArmorAlly", "르누아르 우스티드 원단 코트", 1),
    (11215, "SelfChargeAlly", "자가 충전", 5),
}
CAP_ENGINE = {
    (10111, "GlowingLantern", "미끼 요정", 5, 5, None),
    (10115, "IndexPrescriptYi_0", "지령[단말기] I", 1, None, 3), (10115, "IndexPrescriptYi_1", "지령[단말기] II", 1, None, 6),
    (10115, "IndexPrescriptYi_2", "지령[단말기] III", 1, None, 9),
    (10214, "IndexPrescriptFaust_0", "지령[쪽지] I", 1, None, 3), (10214, "IndexPrescriptFaust_1", "지령[쪽지] II", 1, None, 6),
    (10214, "IndexPrescriptFaust_2", "지령[쪽지] III", 1, None, 9),
    (10314, "IndexPrescriptDon_0", "지령[단말기] I", 1, None, 3), (10314, "IndexPrescriptDon_1", "지령[단말기] II", 1, None, 6),
}


def test_대조_범위():
    """대조가 헛돌지 않게: 인격이 가리키는 (인격, 버프 id) 1000쌍 이상, 서로 다른 버프 300개 이상을 견준다."""
    t = V.table()
    assert len(t) >= 1000 and len({r[1] for r in t}) >= 300, (len(t), len({r[1] for r in t}))


def test_가리키는_버프는_모두_정적_정의와_시뮬_정의가_있다():
    """인격 문구·데이터가 가리키는 버프 id 는 모두 정적 버프 데이터와 KR_Bufs 에 있고, 그 이름을 시뮬 정의 사전이 안다."""
    import _v5_raw as R
    from _v5_cmp import ids
    kw_tags = set(R.loc("kr", "SkillTag*")[0])
    miss = sorted({(i["id"], x) for i in ids() for x in V.raw_refs(i) if x not in kw_tags and x not in V.names()})
    assert miss == [], miss[:20]
    assert all(e["known"] for *_x, e in V.table())


def test_정의_선택_새_어긋남_없음():
    """시뮬이 같은 이름의 다른 버프 정의를 쓰는 경우가 알려진 것(아래, 2026-12-21 고침) 밖으로 늘지 않는다."""
    assert set(V.mismatch_def()) <= DEF_EFFECT | DEF_TEXT_ONLY, sorted(set(V.mismatch_def()) - DEF_EFFECT - DEF_TEXT_ONLY)


def test_정의_선택_인격이_가리키는_정의():
    """2026-12-21 고침: sim.ident_defs 가 인격이 가리키는 버프 id(스킬 부여 데이터 > 스킬 원문 > 패시브 원문·시작 버프)의 정의문을 그 인격에 쓴다.
    고치기 전 발견: sim.load_defs 는 스킬 부여 데이터의 id 만 정의를 고르고 설명문만 가리키는 id 는 이름 첫 정의를 써서, 10115 거미집 검지 아비 이상·10314 검지 대행자 돈키호테 [해금 - I/II/III] 에 적판(UnlockBuff_*)
    '공격 레벨 +N, 정신력 15/30/45' 를, 10314 [당연한 믿음] 에 적판 '공격 레벨 +3'(인격판 +2)을, 11215 [자가 충전]·10110 [재장전] 에 다른 판 정의를 쓴다 (10115 -4.4%, 10314 -2.5% 과대)"""
    assert [r for r in V.mismatch_def() if r in DEF_EFFECT] == []


def test_턴종료_소멸_새_어긋남_없음():
    assert set(V.mismatch_vanish()) <= VANISH, sorted(set(V.mismatch_vanish()) - VANISH)


def test_턴종료_소멸_정적_VolatileBuff():
    """2026-12-21 고침: sim.is_volatile 이 정의문을 가져온 버프 id 의 buffClass 를 본다 (같은 이름이 모두 Volatile 일 필요 없음). LIFE_GONE 이 '제거됨' 도 읽는다.
    고치기 전 발견: sim.VOLATILE 은 같은 이름 버프가 모두 VolatileBuff 일 때만 한 턴짜리로 봐서, 적판과 이름이 같은 [찢어진 추억](10113 N사 E.G.O::흉탄 이상 -9.4%, 10412)·[흑운도](10712 흑운회 와카슈 히스클리프
    -3.9%)·[도깨비팔](10815)·[일렁임【혈귀】](10310, 정의 '턴 종료시 제거됨' 도 못 읽음)이 턴 종료에 사라지지 않는다"""
    assert V.mismatch_vanish() == []


def test_턴종료_수치감소_새_어긋남_없음():
    assert set(V.mismatch_lose_stack()) <= LOSE_STACK, sorted(set(V.mismatch_lose_stack()) - LOSE_STACK)


def test_턴종료_수치감소_정적_LoseStackOnRoundEnd():
    """2026-12-21 고침: sim.static_life 가 정적 LoseStackOnRoundEnd 를 dec 로, ByRatio 를 ratio(소수점 버림)로 더한다.
    고치기 전 발견: 정적 LoseStackOnRoundEnd(ByRatio) 인데 엔진이 턴 종료에 줄이지 않음 — [못](10304 N사 중간 망치 돈키호테·10704 N사 작은 망치 히스클리프: 턴 시작 출혈·턴 종료 절반이 없어 +3.5%·+2.5% 과소,
    10204·10504·10904 는 스크립트가 처리), [르누아르 우스티드 원단 코트](10617, '(수치 x 5)만큼 보호막 얻고 수치 1 감소' 를 def_life 가 괄호 때문에 건너뜀), [뜻에 따라, 베겠습니다.](10613), [자가 충전](11215,
    정의 선택 탓)"""
    assert V.mismatch_lose_stack() == []


def test_턴종료_횟수감소_정적_LoseTurnOnRoundEnd():
    """정적 LoseTurnOnRoundEnd 버프(충전·특수 충전 [보존]·[맥동]·[생체 재료]·[표류 관성], 화상·진동·특수 진동 등)는 엔진도 턴 종료에
    횟수를 줄이거나(DECAY_RE + 위력/횟수 따로 세는 자원, 7대 키워드 처리, 특수 진동은 [진동]에 묶임) 지운다. 어긋남 없음."""
    assert V.mismatch_lose_turn() == []


def test_상한_새_어긋남_없음():
    assert set(V.mismatch_cap("engine")) <= CAP_ENGINE, sorted(set(V.mismatch_cap("engine")) - CAP_ENGINE)
    assert [r for r in V.cap_rows() if r[0] == "source"] == [("source", 10613, "HeishouSupportProtect", "호위", 3, 1, 1)]


def test_상한_정의문_해석이_정적_maxStack_과_같다():
    """2026-12-21 고침: sim.def_caps: '- 최댓값 5' 항목도 읽고, 다른 자원 이름 바로 뒤의 '최댓값: N' 은 건너뛰고, 정의문에 없으면 정적 maxStack.
    고치기 전 발견: 엔진 상한 해석(CAP_DEF_RE)이 [미끼 요정](10111) '- 최댓값 5'(쌍점 없음)를 놓치고, [지령[단말기]/[쪽지] I~III](10115·10214·10314) 은 다른 대상의 '지령의 가호 최댓값: 3/6/9' 를 상한으로 읽음
    (정적 maxStack 1). 시뮬 값 영향 없음"""
    assert V.mismatch_cap("engine") == []


def test_정적_maxStack_을_시뮬이_넘지_않는다(env):
    """정의문에 최댓값이 없고 정적 maxStack 만 있는 자원을 보스전으로 짧게 굴려 시뮬 최대 수치가 정적 maxStack 이하인지.
    2026-12-21 고침: sim.def_caps: 정의문에 최댓값이 없으면 정적 maxStack (기본 상한 99 미만일 때).
    고치기 전 발견: 정의문에 최댓값이 없고 정적 maxStack 에만 있는 자원은 엔진 상한이 없어 넘친다 — [주살【독】](10912 흑수 - 사 로쟈, 정적 5 → 시뮬 최대 30), [포박 [홍루]](10615 S사 추노꾼 홍루, 정적 3 → 7). 시뮬 값 영향
    0~+0.9%"""
    sim = env.sim
    seen = {}
    o_add = sim.Unit.add

    def add2(u, k, pot=0, cnt=0, nxt=False):
        o_add(u, k, pot, cnt, nxt)
        v = (u.next if nxt else u.st).get(k)
        if v:
            seen[k] = max(seen.get(k, 0), v[0])
    over = []
    keep = dict(sim.NEVER)
    sim.Unit.add = add2
    try:
        # 정의문에 최댓값이 없고 정적 maxStack 만 있는 자원 (고치기 전 분류 missing: 엔진 상한 없음). 최댓값 1 표식은 얻는 양이 1 이라 뺀다
        for _k, iid, bid, nm, smax, _t, _e in [r for r in V.cap_rows() if r[5] is None and r[4] > 1]:
            seen.clear()
            sim.NEVER.pop(iid, None)
            sim.run_identity(env.by_id()[iid], env.rows().get(iid, {}), "boss", env.defs(), seed=iid, trials=20)
            got = seen.get(sim.key(nm))
            if got is not None and got > smax:
                over.append((iid, bid, nm, smax, got))
    finally:
        sim.Unit.add = o_add
        sim.NEVER.clear()
        sim.NEVER.update(keep)
    assert over == [], over


ROUND_GIVE = {
    (10304, "NailPersonality", "못", "start", "출혈"),
    (10316, "WedgeMarkGreen", "쐐기 - 싱클레어", "end", "진동"),
    (10613, "HeishouDeathCount", "사중구활[死中求活]", "start", "공격 레벨 증가"),
    (11016, "BoneNailSinclair", "라브젝트(l'abject)", "start", "출혈"),
    (11017, "WedgeMarkGreen", "쐐기 - 싱클레어", "end", "진동"),
    (11017, "WedgeMarkYellow", "쐐기 - 돈키호테", "end", "진동"),
}


def test_턴시작_종료_부여_새_어긋남_없음():
    assert set(V.mismatch_round_give()) <= ROUND_GIVE, sorted(set(V.mismatch_round_give()) - ROUND_GIVE)


def test_턴시작_종료_부여_정적과_같다():
    """2026-12-21 고침: sim.static_life 가 정적 GiveBuffOnRoundStart/End·GiveBuffOnRSPerStack 이 주는 다른 자원을 더한다 (-1 은 보유 수치만큼).
    고치기 전 발견: 정적 GiveBuffOnRoundStart/End 효과를 def_life 가 못 읽음 — '자신의 진동/출혈 횟수 1 증가'(쐐기 표식 10316·11017, [라브젝트] 11016: '자신의' 머리말), '턴 시작시 아래 효과 적용 / · 수치 1
    당 공격 레벨 증가'([사중구활] 10613: 아래 항목 꼴), [못] 턴 시작 출혈(10304). 지금 시뮬에선 그 자원이 안 쌓이거나 피해와 무관해 영향 0 (잠재)"""
    assert V.mismatch_round_give() == []


def test_자기_계수기_SELF_TICK_정적과_같다():
    """sim.SELF_TICK (정적 GiveBuffOnRoundStart/End 가 자기 자신을 주는 계수기)이 정적 버프 데이터 전체에서 독립으로 뽑은 표와 같다."""
    import _v5_raw as R
    sim, _ = V._sim()
    exp, kr = {}, R.kr_buff_names()
    for bid, b in R.buffs().items():
        if bid not in kr:
            continue
        for a in b.get("list") or []:
            bd = a.get("buffData") or {}
            if a.get("ability") in ("GiveBuffOnRoundStart", "GiveBuffOnRoundEnd") and bd.get("buffKeyword") == bid and bd.get("target") == "Self":
                exp.setdefault(bid, []).append(("start" if a["ability"].endswith("Start") else "end", (bd.get("stack") or 0) * (a.get("value") or 1)))
    assert {k: sorted(v) for k, v in sim.SELF_TICK.items()} == {k: sorted(v) for k, v in exp.items()}


def test_엔진이_지우는_버프는_정적에서도_사라지거나_준다():
    """반대 방향 대조: 엔진이 턴 종료에 지우는 버프(VOLATILE·'이번 턴 동안'·정의문 '턴 종료 시 소멸')는 정적 데이터에서도
    VolatileBuff 이거나 턴 종료 소멸·감소 능력을 가진다 (엔진이 오래 가는 버프를 일찍 지우지 않는다)."""
    assert V.mismatch_extra_vanish() == []


@pytest.mark.slow
def test_발견_영향_재기(outdir):
    """[slow] tools/verify/v5_impact.py 를 따로 띄워 발견마다 원본대로 고친 정의로 보스전 sim_total 을 다시 잰다 (trials 200).
    바꾸기 전 값이 커밋된 data/sim.json 과 같아야 측정의 기준이 맞다. 표는 LIMBUS_VERIFY_OUT/v5_impact.txt."""
    import json
    import os
    import re
    import subprocess
    import sys
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    r = subprocess.run([sys.executable, os.path.join(root, "tools", "verify", "v5_impact.py"), "200"], capture_output=True, text=True, timeout=1200)
    assert r.returncode == 0, r.stderr[-2000:]
    open(os.path.join(outdir, "v5_impact.txt"), "w", encoding="utf-8").write(r.stdout)
    sj = {o["id"]: o for o in json.load(open(os.path.join(root, "data", "sim.json"), encoding="utf-8"))}
    rows = re.findall(r"^(\d+) .*?sim_total ([\d.]+) -> ([\d.]+)", r.stdout, re.M)
    assert len(rows) >= 15
    # 짝 인격(10316/11017)은 sim.json 에 한 행(합친 값)이라 기준 비교에서 뺀다
    pair = {int(x) for o in sj.values() for x in str(o.get("sim_pair") or o.get("pair_ids") or "").replace("/", " ").split() if x.isdigit()}
    pair |= {10316, 11017}
    rows = [r for r in rows if int(r[0]) not in pair]
    assert [(int(i), float(a)) for i, a, _ in rows] == [(int(i), sj[int(i)]["sim_total"]) for i, _a, _ in rows]
