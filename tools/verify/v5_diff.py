"""V5 원본 독립 재추출 대조 결과를 한 번에 찍는다 (테스트와 같은 판독기 tests/verify/_v5_raw.py·_v5_cmp.py).

사용: python tools/verify/v5_diff.py [--all]   (기본은 항목별 처음 15건)
"""
import collections
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests", "verify"))
import _v5_cmp as C  # noqa: E402
import _v5_raw as R  # noqa: E402


def show(title, rows, n):
    by = collections.Counter(r[1] for r in rows)
    print(f"== {title}: {len(rows)}건 {dict(by)}")
    for r in rows[:n]:
        print("   ", r)


def main():
    n = 10 ** 9 if "--all" in sys.argv else 15
    t = time.time()
    U, T = R.uptie()
    I = C.ids()
    show("인격 목록", [(x, "data 에 없음", None, None) for x in sorted(set(C.expected_identity_ids()) - {i["id"] for i in I})]
         + [(x, "원본에 없음", None, None) for x in sorted({i["id"] for i in I} - set(C.expected_identity_ids()))], n)
    show("인격 기본 수치", [r for i in I for r in C.identity_rows(i)], n)
    show("스킬 슬롯", [r for i in I for r in C.identity_slots(i)], n)
    show("스킬 수치", [r for i in I for s in C.all_identity_skills(i) for r in C.skill_rows(i["id"], s, U)], n)
    show("스킬 문구", [r for i in I for s in C.all_identity_skills(i) for r in C.skill_text_rows(i["id"], s, U)], n)
    show("패시브", [r for i in I for r in C.passive_rows(i)], n)
    show("패시브 문구", [r for i in I for r in C.passive_text_rows(i)], n)
    E = C.egos()
    show("E.G.O 목록", [(x, "data 에 없음", None, None) for x in sorted(set(C.expected_ego_ids()) - {e["id"] for e in E})]
         + [(x, "원본에 없음", None, None) for x in sorted({e["id"] for e in E} - set(C.expected_ego_ids()))], n)
    show("E.G.O", [r for e in E for r in C.ego_rows(e)], n)
    show("E.G.O 스킬 문구", [r for e in E for s in [e["awakening"], e["corrosion"]] + e["awakening_next"] if s for r in C.skill_text_rows(e["id"], s, T)], n)
    sys.path.insert(0, os.path.join(ROOT, "pipeline"))
    import _v5_buff as V
    show("버프 정의 선택 (엔진이 같은 이름 다른 버프 정의를 씀)", V.mismatch_def(), n)
    show("턴 종료 소멸 (정적 VolatileBuff 인데 엔진이 남김)", V.mismatch_vanish(), n)
    show("턴 종료 수치 감소 (정적 LoseStackOnRoundEnd)", V.mismatch_lose_stack(), n)
    show("턴 종료 횟수 감소 (정적 LoseTurnOnRoundEnd)", V.mismatch_lose_turn(), n)
    show("턴 시작·종료 부여 (정적 GiveBuffOnRoundStart/End)", V.mismatch_round_give(), n)
    show("상한 (분류 engine/missing/source)", [r for r in V.cap_rows() if r[0] != "ok"], n)
    print("후행 쉼표 고친 파일:", R.FIXED_FILES)
    print(f"({time.time() - t:.1f}s)")


if __name__ == "__main__":
    main()
