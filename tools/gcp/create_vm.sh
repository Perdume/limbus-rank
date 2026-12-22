#!/bin/bash
# GCP 스팟 VM 하나로 limbus-rank 전체 계산을 돌린다 (2026-12-11, 32코어 준비). Cloud Shell(브라우저)에서:
#   git clone https://github.com/Perdume/limbus-rank && cd limbus-rank
#   bash tools/gcp/create_vm.sh                 # 기본: t2d-standard-32 스팟, main 최신 커밋, 시행 수 x1
#   TRIALS_X=4 bash tools/gcp/create_vm.sh      # 무거운 계산 (시뮬 시행 수 4배)
#   bash tools/gcp/create_vm.sh --watch RUN_ID  # 이미 만든 실행 지켜보기 (중단되면 다시 켜거나 다른 영역에 새로 만들어 이어 감)
# 바꿀 수 있는 값 (환경 변수): PROJECT, BUCKET, REF(브랜치·커밋), TYPES, ZONES, PROCS, TRIALS_X, MAX_HOURS, EXTRA_ARGS
# 끝나면: 결과 묶음 gs://<버킷>/runs/<RUN_ID>/limbus-result-<RUN_ID>.tgz, VM 은 성공 시 스스로 지워짐.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
PROJECT=${PROJECT:-$(gcloud config get-value project 2>/dev/null)}
[ -n "$PROJECT" ] || { echo "프로젝트가 없습니다: gcloud config set project <프로젝트 ID>"; exit 1; }
BUCKET=${BUCKET:-gs://$PROJECT-limbus-run}
REPO=${REPO:-https://github.com/Perdume/limbus-rank}
REF=${REF:-main}
# 32 물리 코어: T2D 는 vCPU 하나가 물리 코어 하나 (SMT 없음). 나머지는 vCPU 2개가 코어 1개라 실제로는 16코어 급
TYPES=${TYPES:-"t2d-standard-32 c2d-highcpu-32 n2d-highcpu-32 c3d-highcpu-30"}
ZONES=${ZONES:-"us-central1-a us-central1-b us-central1-c us-central1-f us-east1-b us-east1-c us-east1-d us-west1-a us-west1-b europe-west4-a europe-west4-b asia-southeast1-a asia-southeast1-b"}
PROCS=${PROCS:-}
TRIALS_X=${TRIALS_X:-1}
MAX_HOURS=${MAX_HOURS:-3}
EXTRA_ARGS=${EXTRA_ARGS:-}

watch_run() {
  local RUN=$1 GS="$BUCKET/runs/$1" t_end=$(( $(date +%s) + MAX_HOURS * 3600 + 1800 ))
  echo "지켜보는 중: $GS (Ctrl+C 로 그만 봐도 VM 은 계속 돎)"
  while [ "$(date +%s)" -lt "$t_end" ]; do
    if gcloud storage cat "$GS/DONE" >/dev/null 2>&1; then
      local rc; rc=$(gcloud storage cat "$GS/DONE")
      echo; echo "끝 (rc=$rc). 결과 받기:"
      echo "  gcloud storage cp $GS/limbus-result-$RUN.tgz . && cloudshell download limbus-result-$RUN.tgz"
      [ "$rc" = "0" ] || echo "실패: 로그 gcloud storage cat $GS/run.log | tail -50  (VM 은 꺼진 채 남음: 지우기 아래)"
      gcloud compute instances list --filter="name~^limbus-run-$RUN" --format="table(name,zone.basename(),status)" 2>/dev/null
      echo "남은 VM 지우기: gcloud compute instances delete limbus-run-$RUN --zone <영역> --quiet"
      return 0
    fi
    local line; line=$(gcloud compute instances list --filter="name=limbus-run-$RUN" --format="value(zone.basename(),status)" 2>/dev/null | head -1)
    local z=${line%%[[:space:]]*} s=${line##*[[:space:]]}
    local prog; prog=$(gcloud storage cat "$GS/run_state/state.json" 2>/dev/null | python3 -c 'import json,sys
try:
    s = json.load(sys.stdin); d, n = s["done"] + 1, len(s.get("plan") or s["steps"]); print(f"{d}/{n} 단계 끝")
except Exception: print("시작 전")' 2>/dev/null || echo "?")
    printf "\r[%s] VM %s %s, %s      " "$(date +%H:%M:%S)" "${z:-없음}" "${s:-없음}" "$prog"
    if [ "$s" = "TERMINATED" ] || [ "$s" = "STOPPED" ]; then
      echo; echo "VM 이 멈춤(스팟 중단 또는 실패). 다시 켜 봄"
      gcloud compute instances start "limbus-run-$RUN" --zone "$z" --quiet || {
        echo "같은 영역 자리가 없음: 지우고 다른 영역에 새로 만들어 버킷의 진행 기록으로 이어 감"
        gcloud compute instances delete "limbus-run-$RUN" --zone "$z" --quiet || true
        create "$RUN" || { echo "새로 만들기 실패"; return 1; }
      }
    elif [ -z "$line" ]; then
      echo; echo "VM 이 없음(중단 때 지워짐). 다른 영역에 새로 만들어 이어 감"
      create "$RUN" || { echo "새로 만들기 실패"; return 1; }
    fi
    sleep 30
  done
  echo; echo "시간 초과 (MAX_HOURS=$MAX_HOURS). VM 상태를 확인하고 지워 주세요."
}

create() {
  local RUN=$1 err
  for T in $TYPES; do
    for Z in $ZONES; do
      echo "만들기 시도: $T @ $Z"
      if err=$(gcloud compute instances create "limbus-run-$RUN" --project "$PROJECT" --zone "$Z" --machine-type "$T" \
          --provisioning-model=SPOT --instance-termination-action=STOP --max-run-duration="${MAX_HOURS}h" \
          --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud --boot-disk-size=20GB --boot-disk-type=pd-balanced \
          --scopes=cloud-platform \
          --metadata="limbus-repo=$REPO,limbus-ref=$SHA,limbus-run=$RUN,limbus-bucket=$BUCKET,limbus-procs=${PROCS},limbus-trials-x=$TRIALS_X,limbus-args=$EXTRA_ARGS" \
          --metadata-from-file=startup-script="$HERE/startup.sh" 2>&1); then
        echo "만듦: limbus-run-$RUN ($T, $Z)"
        return 0
      fi
      case "$err" in
        *QUOTA*|*quota*) echo "  할당량 부족: $(echo "$err" | grep -io 'quota[^.]*' | head -1)";;
        *RESOURCE_POOL_EXHAUSTED*|*does\ not\ have\ enough\ resources*|*not\ available*|*unsupported*|*Invalid\ value\ for\ field*) echo "  자리 없음/이 영역에 없는 기종";;
        *) echo "  실패: $(echo "$err" | tail -2)";;
      esac
    done
  done
  echo "모든 기종·영역에서 실패. 할당량(IAM 및 관리자 > 할당량, CPUS·T2D_CPUS·PREEMPTIBLE_CPUS)과 무료 체험 8코어 제한을 확인하세요."
  return 1
}

if [ "${1:-}" = "--watch" ]; then
  SHA=$(gcloud compute instances describe "limbus-run-$2" --format="value(metadata.items.limbus-ref)" --zone "$(gcloud compute instances list --filter="name=limbus-run-$2" --format="value(zone.basename())" | head -1)" 2>/dev/null || echo "$REF")
  watch_run "$2"
  exit $?
fi

gcloud services enable compute.googleapis.com storage.googleapis.com --project "$PROJECT"
gcloud storage buckets describe "$BUCKET" >/dev/null 2>&1 || gcloud storage buckets create "$BUCKET" --project "$PROJECT" --location=US --uniform-bucket-level-access
# 결과 묶음만 남기고 진행 기록 등은 30일 뒤 자동 삭제 (버킷 비용 0 에 가깝게)
printf '{"rule":[{"action":{"type":"Delete"},"condition":{"age":30}}]}' > /tmp/limbus-lifecycle.json
gcloud storage buckets update "$BUCKET" --lifecycle-file=/tmp/limbus-lifecycle.json >/dev/null 2>&1 || true
# VM 의 기본 서비스 계정이 버킷에 결과를 쓸 수 있게 (프로젝트 기본 권한이 꺼져 있어도)
PNUM=$(gcloud projects describe "$PROJECT" --format="value(projectNumber)")
gcloud storage buckets add-iam-policy-binding "$BUCKET" --member="serviceAccount:$PNUM-compute@developer.gserviceaccount.com" \
  --role=roles/storage.objectAdmin >/dev/null 2>&1 || echo "경고: 버킷 권한을 못 줬음 (결과 올리기가 실패하면 SSH 로 /opt/limbus 에서 받기)"
# 할당량 미리 보기: 32 미만이면 만들기가 실패함 (IAM 및 관리자 > 할당량에서 늘리기 요청, 무료 체험 계정은 8코어가 한도)
python3 - "$PROJECT" "${ZONES%%-[a-z] *}" <<'PYEOF' || true
import json, subprocess, sys
proj, zone = sys.argv[1], sys.argv[2]
region = zone.rsplit("-", 1)[0] if zone.count("-") >= 2 else zone
def q(cmd):
    try:
        return {x["metric"]: x for x in json.loads(subprocess.run(cmd, capture_output=True, text=True).stdout or "{}").get("quotas", [])}
    except ValueError:
        return {}
g = q(["gcloud", "compute", "project-info", "describe", "--project", proj, "--format=json"])
r = q(["gcloud", "compute", "regions", "describe", region, "--project", proj, "--format=json"])
for name, src in (("CPUS_ALL_REGIONS", g), ("CPUS", r), ("T2D_CPUS", r), ("PREEMPTIBLE_CPUS", r)):
    x = src.get(name)
    if x:
        lim = x["limit"]
        print(f"할당량 {name} ({'전체' if src is g else region}): {x['usage']:.0f}/{lim:.0f}" + ("  <- 32 미만: 늘리기 요청 필요" if lim < 32 and name != "PREEMPTIBLE_CPUS" else ""))
PYEOF
SHA=$(git ls-remote "$REPO" "$REF" | head -1 | cut -f1)
[ -n "$SHA" ] || SHA=$REF   # 커밋 해시를 직접 준 경우
RUN=$(date -u +%Y%m%d-%H%M%S)
echo "실행 $RUN: $REPO @ ${SHA:0:10}, 시행 수 x$TRIALS_X, 최대 ${MAX_HOURS}시간, 버킷 $BUCKET"
create "$RUN"
echo "진행 로그: gcloud compute ssh limbus-run-$RUN --zone <영역> -- sudo tail -f /var/log/limbus-run.log  (또는 버킷 runs/$RUN/run.log, 1분마다 갱신)"
watch_run "$RUN"
