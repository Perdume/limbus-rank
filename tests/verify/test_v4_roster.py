"""V4 실행 중 불변식 ③: 전체 명단 (slow, LIMBUS_VERIFY_FULL=1 일 때만).

tools/verify/v4_scan.py 를 실행 경로마다 돌려 알려진 발견(_v4_inv.KNOWN)·정보(INFO) 밖의 위반이 없는지 본다.
결과 표는 LIMBUS_VERIFY_OUT/v4_<경로>.json. 코어는 LIMBUS_PROCS (기본 전부).
  main  본 실행 그대로 (sim._main_one: 보스·강한 적 200회, 효과별 몫, 키워드 의존도, 키워드 값)
  swap  거울 던전 스킬 교체 1회 셋
  gift  기프트 단독 맥락 (자기 키워드 묶음 / 범용만, 편성 번호 1·4·7, 60회)
  deck  기프트 덱 맥락 (덱마다 출전 자리 전부, 60회)
  ego   E.G.O 118개 가짜 인격 (60회)
  fuzz  무작위 설명문 줄 조합 3000개 (극단값 수 포함, 10회씩)
4코어 컨테이너에서 전부 약 15분, 32코어 약 2분.
"""
import os
import sys

import pytest

import _v4_inv as V

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools", "verify"))


def _scan(mode, outdir, **kw):
    import v4_scan
    args = ["--modes", mode, "--out", os.path.join(outdir, f"v4_{mode}.json")]
    for k, v in kw.items():
        args += [f"--{k}", str(v)]
    return v4_scan.main(args)


@pytest.mark.slow
@pytest.mark.parametrize("mode,kw", [("main", {}), ("swap", {}), ("gift", {"trials": 60}), ("deck", {"trials": 60}),
                                     ("ego", {"trials": 60}), ("fuzz", {"fuzz": 3000})])
def test_roster_invariants(env, outdir, mode, kw):
    rep = _scan(mode, outdir, **kw)
    st = rep["stats"][mode]
    assert st["jobs"] > 0 and st.get("strike", 0) > 0   # 계측이 실제로 돌았다
    bad = [r for r in rep["rows"] if r["kind"] not in V.KNOWN and r["kind"] not in V.INFO]
    assert bad == [], bad[:5]
