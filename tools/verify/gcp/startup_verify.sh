#!/bin/bash
# 검증 묶음(tests/verify, 느린 검증 포함)을 GCP VM 에서 돌리는 시작 스크립트 (2026-12-18).
# create_verify_vm.sh 가 메타데이터 startup-script 로 넣는다. VM 이 켜질 때마다(스팟 중단 뒤 다시 켤 때도) 처음부터 돈다
# (검증은 읽기만 하므로 다시 돌려도 같은 결과).
#   1) 도구(git, 파이썬 3.12+, pytest·pytest-xdist·hypothesis·numpy)  2) 저장소를 고정 커밋으로
#   3) 원본 받기 + data/sources.json 커밋에 고정  4) pytest -n <코어> (LIMBUS_VERIFY_FULL=1)  5) 덧붙인 명령(EXTRA, 예: 잡음·민감도 전체 실행)
#   6) 결과 묶음을 버킷에  7) VM 스스로 지움
set -u
LOG=/var/log/limbus-verify.log
exec >>"$LOG" 2>&1
export PATH="$PATH:/snap/bin:/usr/local/bin"
echo "===== $(date -u +%FT%TZ) 시작 ($(nproc)코어, 메모리 $(free -g | awk '/Mem:/{print $2}')GB)"
md() { curl -sf -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/$1"; }
REF=$(md attributes/limbus-ref || echo main)
RUN=$(md attributes/limbus-run || hostname)
BUCKET=$(md attributes/limbus-bucket || true)
PROCS=$(md attributes/limbus-procs || true); PROCS=${PROCS:-$(nproc)}
EXTRA=$(md attributes/limbus-extra || true)
REPO=$(md attributes/limbus-repo || echo https://github.com/Perdume/limbus-rank)
ZONE=$(md zone | awk -F/ '{print $NF}')
NAME=$(md name || hostname)
GS="${BUCKET%/}/runs/verify-$RUN"
W=/opt/limbus
OUT=/opt/verify-out
up() { [ -n "$BUCKET" ] && gcloud storage cp -q "$@" ; }

# 1) 도구
command -v git >/dev/null || { apt-get update -qq && apt-get install -y -qq git; }
command -v gcloud >/dev/null || snap install google-cloud-cli --classic
apt-get install -y -qq python3-venv >/dev/null 2>&1 || { apt-get update -qq && apt-get install -y -qq python3-venv; }
[ -x /opt/venv/bin/python ] || python3 -m venv /opt/venv
PY=/opt/venv/bin/python
$PY -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "파이썬 3.12 미만"; up "$LOG" "$GS/run.log"; shutdown -h now; exit 1; }
$PY -m pip install -q pytest pytest-xdist hypothesis numpy
$PY --version

# 2) 코드
rm -rf "$W" "$OUT"; mkdir -p "$OUT"
git clone -q "$REPO" "$W" && git -C "$W" checkout -q "$REF" || { echo "저장소 받기 실패"; up "$LOG" "$GS/run.log"; shutdown -h now; exit 1; }
cd "$W"; echo "코드 $(git rev-parse --short HEAD)"

# 3) 원본: 받은 뒤 data/sources.json 의 커밋으로 되돌림 (데이터를 만든 그 원본)
$PY pipeline/fetch.py && git checkout -q data/sources.json
$PY - <<'PYEOF' || { echo "원본 고정 실패"; up "$LOG" "$GS/run.log"; shutdown -h now; exit 1; }
import json, subprocess
c = json.load(open("data/sources.json", encoding="utf-8"))
cfg = json.load(open("config.json", encoding="utf-8"))["sources"]
for key, conf in (("static", cfg["static"]), ("localize_kr", cfg["localize_kr"])):
    d, sha = conf["dir"], c[key]["commit"]
    if subprocess.run(["git", "-C", d, "cat-file", "-t", sha], capture_output=True).returncode:
        subprocess.run(["git", "-C", d, "fetch", "-q", "--depth", "50", "origin", sha], check=True)
    subprocess.run(["git", "-C", d, "checkout", "-q", sha], check=True)
    print("원본 고정", d, sha[:8])
PYEOF

# 4) 검증 묶음 (1분마다 로그를 버킷에)
[ -n "$BUCKET" ] && ( while sleep 60; do up "$LOG" "$GS/run.log" 2>/dev/null; up "$OUT/pytest.log" "$GS/pytest.log" 2>/dev/null; done ) & SYNC=$!
export LIMBUS_VERIFY_FULL=1 LIMBUS_VERIFY_OUT="$OUT/tables" LIMBUS_VERIFY_CACHE=/opt/verify-cache SIM_PROCS=1 LIMBUS_PROCS=1 PYTHONHASHSEED=0
T0=$(date +%s)
$PY -m pytest -n "$PROCS" -p no:cacheprovider tests --durations=60 -rfEX --junitxml="$OUT/junit.xml" > "$OUT/pytest.log" 2>&1; rc=$?
echo "pytest rc=$rc $(( $(date +%s) - T0 ))초"; tail -3 "$OUT/pytest.log"

# 5) 덧붙인 명령 (작업자 수 제한 없이)
if [ -n "$EXTRA" ]; then
  unset SIM_PROCS LIMBUS_PROCS
  T0=$(date +%s); echo "덧붙인 명령: $EXTRA"
  bash -c "$EXTRA" > "$OUT/extra.log" 2>&1; echo "덧붙인 명령 rc=$? $(( $(date +%s) - T0 ))초"
fi
[ -n "${SYNC:-}" ] && kill "$SYNC" 2>/dev/null

# 6) 결과 묶음
cp "$LOG" "$OUT/"; [ -d /tmp/limbus_verify ] && cp -r /tmp/limbus_verify "$OUT/limbus_verify"
TGZ=/tmp/verify-result-$RUN.tgz
tar czf "$TGZ" -C /opt verify-out
if [ -n "$BUCKET" ]; then
  up "$TGZ" "$GS/" && up "$LOG" "$GS/run.log" && up "$OUT/pytest.log" "$GS/pytest.log"
  echo "$rc" > /tmp/DONE && up /tmp/DONE "$GS/DONE"
  echo "결과: $GS/$(basename "$TGZ")"
fi

# 7) 정리: VM 지움 (실패해도 결과·로그는 버킷에 있음)
gcloud compute instances delete "$NAME" --zone "$ZONE" --quiet || shutdown -h now
