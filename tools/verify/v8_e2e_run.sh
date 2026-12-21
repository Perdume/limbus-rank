#!/bin/bash
# V8 끝까지 (2026-12-21): 효과 JSON 층을 끈(text)·켠(json) 두 벌로 전체 계산을 돌리고 data/ 를 맞댄다.
#   bash tools/verify/v8_e2e_run.sh [작업 폴더 (기본 /tmp/limbus_v8_e2e)]
# - 원본은 이 저장소의 sources/ 를 그대로 쓴다 (먼저 data/sources.json 커밋에 고정할 것).
# - build·gifts·첫 score 는 스위치와 무관이라 한 번만 돌리고 복사, sim → score → giftsim → score --feedback 은 두 벌 동시에.
# - 4코어: 앞 단계 약 1.5분 + 두 벌 동시 약 20분 (sim 9분, score 1.5분, giftsim, feedback). 32코어면 몇 분.
# - 끝나면 tools/verify/v8_e2e.py 로 비교 (출력 $LIMBUS_VERIFY_OUT/v8/e2e.md). 시험은 LIMBUS_V8_E2E=<작업 폴더> 로 test_v8_e2e.py.
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
W=${1:-/tmp/limbus_v8_e2e}
mkdir -p "$W"
export PYTHONHASHSEED=0
for m in text json; do
  rm -rf "$W/$m"; mkdir -p "$W/$m"
  (cd "$ROOT" && git archive HEAD) | tar -x -C "$W/$m"
  ln -sfn "$ROOT/sources" "$W/$m/sources"
done
step() { (cd "$W/$1" && LIMBUS_EFFECT_SOURCE=$1 python pipeline/$2 ${3:-}) >> "$W/$1.log" 2>&1 || { echo "$1 $2 실패 ($W/$1.log)"; return 1; }; }
for s in build.py gifts.py score.py; do step text $s; done
rm -rf "$W/json/data" "$W/json/viewer"; cp -a "$W/text/data" "$W/json/data"; cp -a "$W/text/viewer" "$W/json/viewer"
run() { for s in sim.py score.py giftsim.py; do step $1 $s || return 1; done; step $1 score.py --feedback; }
run text & P1=$!; run json & P2=$!
wait $P1; wait $P2
python "$ROOT/tools/verify/v8_e2e.py" "$W/text/data" "$W/json/data" --out "${LIMBUS_VERIFY_OUT:-/tmp/limbus_verify_out}/v8" > /dev/null
echo "완료: ${LIMBUS_VERIFY_OUT:-/tmp/limbus_verify_out}/v8/e2e.md"
