"""전체 파이프라인 실행: 원본 갱신 -> 정규화 -> 지표와 순위 계산.

사용: python run.py            (원본을 최신으로 갱신한 뒤 전부 다시 계산)
      python run.py --no-fetch (내려받은 원본 그대로 다시 계산)
      python run.py --no-craft-sync (도상구축 동기화 1~3단계 재계산을 건너뛰고 지난 data/craft_sync.json 을 씀. 약 7분 절약)
"""
import subprocess
import sys
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
# score.py 를 sim.py 뒤에 한 번 더: 시뮬레이션 값을 점수에 섞고, 덱 시너지로 편성을 고른다(data/deck_picks.json).
# 그다음 --feedback 으로 한 번 더: 그 편성의 순위로 인격의 결속·소속 가중을 다시 계산한다 (편성은 그대로, 순위만 다시).
steps = [["fetch.py"], ["build.py"], ["gifts.py"], ["score.py"], ["sim.py"], ["score.py"], ["score.py", "--feedback"],
         ["audit.py"], ["craft_sync.py"], ["craft.py"], ["flow.py"], ["guide.py"]]
# craft_sync.py: 동기화 1~3단계로 build -> score -> sim -> score 를 따로 돌려 도상구축 단계별 점수를 만든다 (craft.py 가 씀).
if "--no-fetch" in sys.argv:
    steps.remove(["fetch.py"])
if "--no-craft-sync" in sys.argv:
    steps.remove(["craft_sync.py"])
for s in steps:
    r = subprocess.run([sys.executable, os.path.join(ROOT, "pipeline", s[0]), *s[1:]])
    if r.returncode != 0:
        sys.exit(f"{' '.join(s)} 단계에서 중단되었습니다.")
print("완료. 결과는 data/ 와 viewer/ 에 있습니다.")
