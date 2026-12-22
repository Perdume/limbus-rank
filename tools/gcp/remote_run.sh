#!/bin/bash
# 지금 작업 트리로 GCP 32코어 스팟 VM 전체 재계산을 돌리고 결과를 이 작업 트리로 받는다 (2026-12-22, 사용자 "복잡한 계산은 gcp 맡겨").
# 깃 푸시 없이: 작업 트리(커밋 안 한 고침과 data/ 시작 상태 포함, sources/ 빼고)를 묶어 버킷에 올리고, VM 은 그 묶음으로 run.py 를 돈다.
# Claude 스레드(클라우드 컨테이너)에서도, gcloud 로그인된 셸(Cloud Shell 등)에서도 된다.
#   bash tools/gcp/remote_run.sh                # 만들기 -> 끝날 때까지 기다리기 -> 결과 받기 (보통 VM 포함 10~15분)
#   bash tools/gcp/remote_run.sh start          # 만들기만 (마지막 줄에 RUN=<id>)
#   bash tools/gcp/remote_run.sh wait <RUN>     # 끝날 때까지 기다림 (WAIT_MIN 분까지, 기본 9: 도구 호출 한 번이 10분을 못 넘는 곳용). 끝 0, 아직 2, 실패 1
#   bash tools/gcp/remote_run.sh fetch <RUN>    # 결과 묶음을 받아 data/, viewer/*.json, sources/run_state/ 를 바꿔 끼움
#   bash tools/gcp/remote_run.sh status <RUN>
# 인증: 환경 변수 GCP_SA_KEY (서비스 계정 JSON 키를 base64 한 줄로) 가 있으면 그걸로 따로 로그인한다 (키 값은 화면에 안 냄).
#       없으면 지금 gcloud 로그인을 쓴다.
# 바꿀 값 (환경 변수): PROJECT BUCKET TYPES ZONES PROCS TRIALS_X MAX_HOURS EXTRA_ARGS(run.py 인자) WAIT_MIN KEEP_FAILED(1 이면 실패한 VM 을 안 지움)
# 비용: t2d-standard-32 스팟 한 번(전체 재계산 + 수렴 확인 + 검증) 약 ₩100~200. VM 은 끝나면 스스로 지워지고, 실패하면 wait 가 지운다.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)

if [ -n "${GCP_SA_KEY:-}" ]; then
  # 컨테이너에 있는 가짜 접근 토큰 변수가 서비스 계정 로그인을 가리므로 뺀다
  unset CLOUDSDK_AUTH_ACCESS_TOKEN
  export CLOUDSDK_CONFIG=${CLOUDSDK_CONFIG:-$HOME/.gcp/cfg}
  mkdir -p "$HOME/.gcp" "$CLOUDSDK_CONFIG"
  KEY=$HOME/.gcp/sa.json
  if [ ! -s "$KEY" ]; then (umask 077; printf '%s' "$GCP_SA_KEY" | base64 -d > "$KEY"); fi
  if ! gcloud auth list --filter=status:ACTIVE --format='value(account)' 2>/dev/null | grep -q .; then
    gcloud auth activate-service-account --key-file "$KEY" --quiet >/dev/null 2>&1 || { echo "GCP_SA_KEY 로 로그인 실패"; exit 1; }
  fi
  PROJECT=${PROJECT:-$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["project_id"])' "$KEY")}
fi
PROJECT=${PROJECT:-$(gcloud config get-value project 2>/dev/null)}
[ -n "$PROJECT" ] || { echo "프로젝트가 없습니다: PROJECT=<프로젝트 ID> 또는 gcloud config set project"; exit 1; }
BUCKET=${BUCKET:-gs://$PROJECT-limbus-run}
# 32 물리 코어: T2D 는 vCPU 하나가 물리 코어 하나. us-west1 을 먼저 (2026-12-22 이 프로젝트 지역 CPU 할당량 32 가 있는 곳)
TYPES=${TYPES:-"t2d-standard-32 c2d-highcpu-32 n2d-highcpu-32"}
ZONES=${ZONES:-"us-west1-a us-west1-b us-west1-c us-central1-a us-central1-b us-central1-c us-central1-f us-east1-b us-east1-c us-east1-d"}
PROCS=${PROCS:-}
TRIALS_X=${TRIALS_X:-1}
MAX_HOURS=${MAX_HOURS:-2}
EXTRA_ARGS=${EXTRA_ARGS:-}
WAIT_MIN=${WAIT_MIN:-9}
g() { gcloud --project "$PROJECT" "$@"; }

pack() {
  # 작업 트리의 추적 파일 + 무시 안 된 새 파일 (지운 파일·sources/·_site/ 빼고) + 코드 정보(sources/code_info.json)
  python3 - "$ROOT" "$1" <<'PYEOF'
import io, json, os, subprocess, sys, tarfile
root, out = sys.argv[1:3]
raw = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=root, capture_output=True, check=True).stdout
fs = sorted({f.decode() for f in raw.split(b"\0") if f})
fs = [f for f in fs if os.path.isfile(os.path.join(root, f)) and not f.startswith(("sources/", "_site/"))]
sys.path.insert(0, os.path.join(root, "pipeline"))
import runinfo
info = runinfo.code_info(root)
with tarfile.open(out, "w:gz") as t:
    for f in fs:
        t.add(os.path.join(root, f), f)
    b = json.dumps(info, ensure_ascii=False).encode()
    ti = tarfile.TarInfo("sources/code_info.json")
    ti.size = len(b)
    t.addfile(ti, io.BytesIO(b))
print(f"코드 묶음: 파일 {len(fs)}개, 커밋 {(info['commit'] or '?')[:10]}, 커밋 안 된 코드 {len(info['uncommitted'] or [])}개, code_hash {info['code_hash']}")
PYEOF
}

create() {
  local RUN=$1 err acct
  local SA=()
  acct=$(gcloud config get-value account 2>/dev/null || true)
  case "$acct" in *gserviceaccount.com) SA=(--service-account="$acct");; esac   # VM 이 버킷에 쓰고 스스로 지우는 데 같은 계정을 씀
  for T in $TYPES; do
    for Z in $ZONES; do
      if err=$(g compute instances create "limbus-run-$RUN" --zone "$Z" --machine-type "$T" \
          --provisioning-model=SPOT --instance-termination-action=STOP --max-run-duration="${MAX_HOURS}h" \
          --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud --boot-disk-size=20GB --boot-disk-type=pd-balanced \
          --scopes=cloud-platform "${SA[@]}" --labels=limbus-run="$RUN" \
          --metadata="limbus-code=$BUCKET/runs/$RUN/code.tgz,limbus-run=$RUN,limbus-bucket=$BUCKET,limbus-procs=${PROCS},limbus-trials-x=$TRIALS_X,limbus-args=$EXTRA_ARGS" \
          --metadata-from-file=startup-script="$HERE/startup.sh" 2>&1); then
        echo "VM 만듦: limbus-run-$RUN ($T, $Z)"
        return 0
      fi
      case "$err" in
        *QUOTA*|*quota*) echo "  $T @ $Z: 할당량 부족";;
        *RESOURCE_POOL_EXHAUSTED*|*STOCKOUT*|*does\ not\ have\ enough\ resources*|*not\ available*|*unsupported*|*Invalid\ value\ for\ field*|*does\ not\ exist*) echo "  $T @ $Z: 자리 없음/없는 기종";;
        *) echo "  $T @ $Z: 실패 $(echo "$err" | tail -1)";;
      esac
    done
  done
  echo "모든 기종·영역에서 실패 (할당량: IAM 및 관리자 > 할당량, CPUS·CPUS_ALL_REGIONS)"
  return 1
}

vm_line() { g compute instances list --filter="name=limbus-run-$1" --format="value(zone.basename(),status)" 2>/dev/null | head -1; }

status() {
  local RUN=$1 GS="$BUCKET/runs/$1" line prog
  line=$(vm_line "$RUN")
  prog=$(gcloud storage cat "$GS/run_state/state.json" 2>/dev/null | python3 -c 'import json,sys
try:
    s = json.load(sys.stdin)
    p, d, n = s.get("plan") or s["steps"], s["done"] + 1, s.get("pass", 1)
    print(f"{d}/{len(p)} 단계 끝, {n}번째 차례" + (" (수렴 확인 중)" if s.get("check_pending") else ""))
except Exception:
    print("시작 전")' 2>/dev/null || echo "시작 전")
  echo "[$(date +%H:%M:%S)] VM ${line:-없음}, $prog"
}

wait_run() {
  local RUN=$1 GS="$BUCKET/runs/$1" t_end=$(( $(date +%s) + WAIT_MIN * 60 )) line z s rc
  while [ "$(date +%s)" -lt "$t_end" ]; do
    if rc=$(gcloud storage cat "$GS/DONE" 2>/dev/null); then
      echo "끝 (run.py rc=$rc)"
      if [ "$rc" != "0" ]; then
        gcloud storage cat "$GS/run.log" 2>/dev/null | tail -30
        line=$(vm_line "$RUN"); z=${line%%[[:space:]]*}
        if [ -n "$line" ] && [ "${KEEP_FAILED:-0}" != "1" ]; then g compute instances delete "limbus-run-$RUN" --zone "$z" --quiet >/dev/null 2>&1 && echo "실패한 VM 지움"; fi
        return 1
      fi
      return 0
    fi
    line=$(vm_line "$RUN"); z=${line%%[[:space:]]*}; s=${line##*[[:space:]]}
    status "$RUN"
    if [ "$s" = "TERMINATED" ] || [ "$s" = "STOPPED" ]; then
      echo "VM 이 멈춤 (스팟 중단). 지우고 다시 만들어 버킷의 진행 기록으로 이어 감"
      g compute instances delete "limbus-run-$RUN" --zone "$z" --quiet >/dev/null 2>&1 || true
      create "$RUN" || return 1
    elif [ -z "$line" ]; then
      echo "VM 이 없음 (끝 표시 없이 사라짐). 다시 만들어 이어 감"
      create "$RUN" || return 1
    fi
    sleep 30
  done
  echo "아직 안 끝남: bash tools/gcp/remote_run.sh wait $RUN"
  return 2
}

fetch_run() {
  local RUN=$1 GS="$BUCKET/runs/$1" tmp
  tmp=$(mktemp -d)
  gcloud storage cp -q "$GS/limbus-result-$RUN.tgz" "$tmp/r.tgz"
  mkdir "$tmp/x" && tar xzf "$tmp/r.tgz" -C "$tmp/x"
  [ -f "$tmp/x/data/run_manifest.json" ] || { echo "결과에 실행 기록이 없음 (실패한 실행?): $tmp/x"; return 1; }
  rm -rf "$ROOT/data" && cp -a "$tmp/x/data" "$ROOT/data"
  cp -a "$tmp/x/viewer/." "$ROOT/viewer/"
  mkdir -p "$ROOT/sources/run_state" && cp -a "$tmp/x/sources/run_state/." "$ROOT/sources/run_state/"
  [ -f "$tmp/x/var/log/limbus-run.log" ] && cp "$tmp/x/var/log/limbus-run.log" "$ROOT/sources/run_state/vm.log"
  rm -rf "$tmp"
  python3 - "$ROOT" <<'PYEOF'
import json, os, sys
root = sys.argv[1]
sys.path.insert(0, os.path.join(root, "pipeline"))
import runinfo
m = runinfo.load(root)
c = m["checks"]
conv, t = c.get("converged") or {}, c.get("tests") or {}
print(f"결과 받음: {m['finished']} 끝, {m['total_sec']:.0f}초, CPU {m['env']['cpus']}개, 원본 {m['source_mode']}")
print(f"  수렴: {'됨' if conv.get('ok') else '안 됨'} ({conv.get('passes')}번째 차례), 빠른 검증: {t.get('summary') or t.get('skipped')}")
ci = (m.get("changes") or {}).get("identities") or {}
print(f"  시작 대비 인격 종합 순위 바뀐 {ci.get('moved')}/{ci.get('count')}명 (평균 {ci.get('mean_abs')}칸, 등급 {ci.get('tier_changed')}명)")
bad = runinfo.check(root)
print("  게시 확인: " + ("통과" if not bad else "막힘: " + " / ".join(bad)))
PYEOF
}

start_run() {
  local RUN tgz
  RUN=$(date -u +%Y%m%d-%H%M%S)
  tgz=$(mktemp --suffix=.tgz)
  pack "$tgz"
  gcloud storage cp -q "$tgz" "$BUCKET/runs/$RUN/code.tgz"
  rm -f "$tgz"
  echo "실행 $RUN: 버킷 $BUCKET/runs/$RUN, 시행 수 x$TRIALS_X, 최대 ${MAX_HOURS}시간"
  create "$RUN" || { gcloud storage rm -q "$BUCKET/runs/$RUN/code.tgz" >/dev/null 2>&1 || true; return 1; }
  echo "RUN=$RUN"
}

case "${1:-all}" in
  start) start_run ;;
  wait) wait_run "$2" ;;
  fetch) fetch_run "$2" ;;
  status) status "$2" ;;
  all)
    out=$(start_run | tee /dev/stderr)
    RUN=$(echo "$out" | sed -n 's/^RUN=//p' | tail -1)
    [ -n "$RUN" ] || exit 1
    WAIT_MIN=$(( MAX_HOURS * 60 + 10 )) wait_run "$RUN" && fetch_run "$RUN"
    ;;
  *) sed -n '2,13p' "$0"; exit 1 ;;
esac
