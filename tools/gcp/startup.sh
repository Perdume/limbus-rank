#!/bin/bash
# GCP VM 시작 스크립트 (2026-12-11, 32코어 준비). create_vm.sh 가 메타데이터 startup-script 로 넣는다.
# VM 이 켜질 때마다(스팟 중단 뒤 다시 켤 때도) 돈다:
#   1) 파이썬 3.12+·git·gcloud·검증용 pytest 확인  2) 저장소를 고정 커밋으로 받기 (메타데이터 limbus-code 가 있으면 버킷의 코드 묶음)
#   3) 버킷에 멈춘 실행 기록이 있으면 받아서 이어 가기  4) run.py 실행 (1분마다 진행 기록을 버킷에 올림)
#   5) 결과 묶음을 버킷에 올림  6) 성공이면 VM 스스로 지움, 실패면 끔
# 2026-12-22: 스레드가 깃 푸시 없이 돌리는 길(tools/gcp/remote_run.sh)이 limbus-code 로 작업 트리 묶음을 넘긴다.
# 로그: VM 의 /var/log/limbus-run.log, 버킷 runs/<RUN>/ 아래 run.log
set -u
LOG=/var/log/limbus-run.log
exec >>"$LOG" 2>&1
export PATH="$PATH:/snap/bin:/usr/local/bin:/root/.local/bin"
echo "===== $(date -u +%FT%TZ) 시작 ($(nproc)코어, 메모리 $(free -g | awk '/Mem:/{print $2}')GB)"

md() { curl -sf -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/$1"; }
REF=$(md attributes/limbus-ref || echo main)
RUN=$(md attributes/limbus-run || hostname)
BUCKET=$(md attributes/limbus-bucket || true)
PROCS=$(md attributes/limbus-procs || nproc)
TX=$(md attributes/limbus-trials-x || echo 1)
EXTRA=$(md attributes/limbus-args || true)
REPO=$(md attributes/limbus-repo || echo https://github.com/Perdume/limbus-rank)
CODE=$(md attributes/limbus-code || true)
ZONE=$(md zone | awk -F/ '{print $NF}')
NAME=$(md name || hostname)
PROCS=${PROCS:-$(nproc)}
TX=${TX:-1}
GS="${BUCKET%/}/runs/$RUN"
W=/opt/limbus
up() { [ -n "$BUCKET" ] && gcloud storage cp -q "$@" ; }

# 1) 도구
command -v git >/dev/null || { apt-get update -qq && apt-get install -y -qq git; }
command -v gcloud >/dev/null || snap install google-cloud-cli --classic
PY=python3
if ! $PY -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
  echo "python3 가 3.12 미만: uv 로 3.13 설치"
  curl -LsSf https://astral.sh/uv/install.sh | sh && /root/.local/bin/uv python install 3.13 && PY=$(/root/.local/bin/uv python find 3.13)
fi
$PY --version
# 실행 끝 빠른 검증(python -m pytest tests)에 필요한 것 (우분투 24.04 꾸러미, 약 1분)
if ! $PY -c 'import pytest, xdist, hypothesis, numpy' 2>/dev/null; then
  apt-get update -qq && apt-get install -y -qq python3-pytest python3-pytest-xdist python3-hypothesis python3-numpy >/dev/null || echo "검증 꾸러미 설치 실패 (실행 기록에 pytest 없음으로 남음)"
fi

# 2) 코드 (고정 커밋)
if [ -n "$CODE" ]; then
  if [ ! -f "$W/run.py" ]; then
    mkdir -p "$W" && gcloud storage cp -q "$CODE" /tmp/code.tgz && tar xzf /tmp/code.tgz -C "$W" || { echo "코드 묶음 받기 실패"; up "$LOG" "$GS/run.log"; shutdown -h now; exit 1; }
  fi
  cd "$W"
  echo "코드 묶음 $CODE ($(cat sources/code_info.json 2>/dev/null))"
else
  if [ ! -d "$W/.git" ]; then
    git clone -q "$REPO" "$W" && git -C "$W" checkout -q "$REF" || { echo "저장소 받기 실패"; up "$LOG" "$GS/run.log"; shutdown -h now; exit 1; }
  fi
  cd "$W"
  echo "코드 $(git rev-parse --short HEAD)"
fi

# 3) 멈춘 실행 이어 가기: 이 VM 디스크에 있거나(다시 켠 경우), 버킷에 있음(새 VM)
RESUME=""
if [ ! -f sources/run_state/state.json ] && [ -n "$BUCKET" ] && gcloud storage ls "$GS/run_state/state.json" >/dev/null 2>&1; then
  mkdir -p sources && gcloud storage cp -r -q "$GS/run_state" sources/ && echo "버킷에서 진행 기록 받음"
fi
if [ -f sources/run_state/state.json ]; then
  if grep -q '"finished"' sources/run_state/state.json; then
    echo "이미 끝난 실행: 결과만 다시 올림"; RESUME=done
  else
    RESUME="--resume"; $PY tools/gcp/pin_sources.py || { up "$LOG" "$GS/run.log"; shutdown -h now; exit 1; }
  fi
fi

# 4) 실행 (1분마다 진행 기록을 버킷으로: VM 이 통째로 사라져도 새 VM 이 이어 감)
if [ -n "$BUCKET" ]; then
  ( while sleep 60; do gcloud storage rsync -r -q --delete-unmatched-destination-objects sources/run_state "$GS/run_state" 2>/dev/null; up "$LOG" "$GS/run.log" 2>/dev/null; done ) &
  SYNC=$!
fi
rc=0
if [ "$RESUME" != "done" ]; then
  # shellcheck disable=SC2086
  $PY run.py --procs "$PROCS" --trials-x "$TX" $RESUME $EXTRA; rc=$?
fi
[ -n "${SYNC:-}" ] && kill "$SYNC" 2>/dev/null
echo "===== $(date -u +%FT%TZ) run.py 끝 rc=$rc"
if [ "$rc" -eq 130 ] || [ "$rc" -eq 143 ]; then
  # 스팟 중단(끄라는 신호): 끝난 단계까지의 기록만 서둘러 올리고 나감. 다시 켜지거나 새 VM 이 --resume 으로 이어 감
  [ -n "$BUCKET" ] && gcloud storage rsync -r -q sources/run_state "$GS/run_state"; up "$LOG" "$GS/run.log"
  exit 0
fi

# 5) 결과 묶음 (실패해도 로그·진행 기록은 올림)
OUT=/tmp/limbus-result-$RUN.tgz
tar czf "$OUT" data viewer/*.json sources/run_state/state.json sources/run_state/report.json sources/run_state/cpu.csv \
  sources/run_state/tests.log sources/run_state/changes.json "$LOG" 2>/dev/null
[ -f data/run_manifest.json ] && up data/run_manifest.json "$GS/run_manifest.json"
if [ -n "$BUCKET" ]; then
  gcloud storage rsync -r -q --delete-unmatched-destination-objects sources/run_state "$GS/run_state"
  up "$OUT" "$GS/" && up "$LOG" "$GS/run.log"
  echo "$rc" > /tmp/DONE && up /tmp/DONE "$GS/DONE"
  echo "결과: $GS/$(basename "$OUT")"
fi

# 6) 정리: 성공이면 VM 을 지움(디스크 비용도 없음), 실패면 끄기만 (디스크 남김: 고친 뒤 다시 켜면 --resume)
if [ "$rc" -eq 0 ] && [ -n "$BUCKET" ]; then
  gcloud compute instances delete "$NAME" --zone "$ZONE" --quiet || shutdown -h now
else
  shutdown -h now
fi
