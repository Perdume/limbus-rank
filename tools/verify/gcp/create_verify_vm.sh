#!/bin/bash
# 검증 묶음을 GCP 스팟 VM(32코어)에서 돌린다 (2026-12-18). Cloud Shell 에서:
#   git clone -b claude/project-thread-o7hs72 https://github.com/Perdume/limbus-rank && cd limbus-rank
#   bash tools/verify/gcp/create_verify_vm.sh
# 바꿀 값 (환경 변수): REF(브랜치·커밋, 기본 지금 브랜치), EXTRA(검증 뒤 덧붙일 명령), TYPES, ZONES, PROCS, MAX_HOURS, PROJECT, BUCKET
# 끝나면 gs://<버킷>/runs/verify-<RUN>/verify-result-<RUN>.tgz, VM 은 스스로 지워진다.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
PROJECT=${PROJECT:-$(gcloud config get-value project 2>/dev/null)}
[ -n "$PROJECT" ] || { echo "프로젝트가 없습니다: gcloud config set project <프로젝트 ID>"; exit 1; }
BUCKET=${BUCKET:-gs://$PROJECT-limbus-run}
REPO=${REPO:-https://github.com/Perdume/limbus-rank}
REF=${REF:-$(git -C "$HERE" rev-parse --abbrev-ref HEAD 2>/dev/null || echo main)}
TYPES=${TYPES:-"t2d-standard-32 c2d-highcpu-32 n2d-highcpu-32"}
ZONES=${ZONES:-"us-west1-a us-west1-b us-west1-c us-central1-a us-central1-b us-central1-c us-central1-f us-east1-b us-east1-c us-east1-d"}
PROCS=${PROCS:-}
MAX_HOURS=${MAX_HOURS:-2}
EXTRA=${EXTRA:-}
SHA=$(git ls-remote "$REPO" "$REF" | head -1 | cut -f1); [ -n "$SHA" ] || SHA=$REF
RUN=$(date -u +%Y%m%d-%H%M%S)
GS="$BUCKET/runs/verify-$RUN"
gcloud services enable compute.googleapis.com storage.googleapis.com --project "$PROJECT"
gcloud storage buckets describe "$BUCKET" >/dev/null 2>&1 || gcloud storage buckets create "$BUCKET" --project "$PROJECT" --location=US --uniform-bucket-level-access
PNUM=$(gcloud projects describe "$PROJECT" --format="value(projectNumber)")
gcloud storage buckets add-iam-policy-binding "$BUCKET" --member="serviceAccount:$PNUM-compute@developer.gserviceaccount.com" \
  --role=roles/storage.objectAdmin >/dev/null 2>&1 || echo "경고: 버킷 권한을 못 줬음"
META=$(mktemp); printf '%s' "$EXTRA" > "$META"
echo "검증 $RUN: $REPO @ ${SHA:0:10}, 최대 ${MAX_HOURS}시간, 버킷 $BUCKET"
made=""
for T in $TYPES; do
  for Z in $ZONES; do
    echo "만들기 시도: $T @ $Z"
    if gcloud compute instances create "limbus-verify-$RUN" --project "$PROJECT" --zone "$Z" --machine-type "$T" \
        --provisioning-model=SPOT --instance-termination-action=STOP --max-run-duration="${MAX_HOURS}h" \
        --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud --boot-disk-size=20GB --boot-disk-type=pd-balanced \
        --scopes=cloud-platform \
        --metadata="limbus-repo=$REPO,limbus-ref=$SHA,limbus-run=$RUN,limbus-bucket=$BUCKET,limbus-procs=$PROCS" \
        --metadata-from-file=startup-script="$HERE/startup_verify.sh",limbus-extra="$META" >/dev/null 2>/tmp/limbus-verify-err; then
      made="$Z"; echo "만듦: limbus-verify-$RUN ($T, $Z)"; break 2
    fi
    echo "  실패: $(tail -1 /tmp/limbus-verify-err)"
  done
done
[ -n "$made" ] || { echo "모든 기종·영역에서 실패 (할당량 CPUS·T2D_CPUS 를 확인하세요)"; exit 1; }
echo "지켜보는 중 (Ctrl+C 로 그만 봐도 VM 은 계속 돎). 로그: gcloud storage cat $GS/run.log"
t_end=$(( $(date +%s) + MAX_HOURS * 3600 + 900 ))
while [ "$(date +%s)" -lt "$t_end" ]; do
  if gcloud storage cat "$GS/DONE" >/dev/null 2>&1; then
    echo; echo "끝 (pytest rc=$(gcloud storage cat "$GS/DONE")). 결과 받기:"
    echo "  gcloud storage cp $GS/verify-result-$RUN.tgz . && cloudshell download verify-result-$RUN.tgz"
    gcloud storage cat "$GS/pytest.log" | tail -5
    exit 0
  fi
  s=$(gcloud compute instances describe "limbus-verify-$RUN" --zone "$made" --format="value(status)" 2>/dev/null || echo 없음)
  printf "\r[%s] VM %s      " "$(date +%H:%M:%S)" "$s"
  if [ "$s" = "TERMINATED" ] || [ "$s" = "STOPPED" ]; then
    echo; echo "스팟 중단: 다시 켬 (검증은 처음부터 다시 돎)"
    gcloud compute instances start "limbus-verify-$RUN" --zone "$made" --quiet || echo "다시 켜기 실패: 잠시 뒤 다시 시도"
  fi
  sleep 30
done
echo; echo "시간 초과. gcloud compute instances delete limbus-verify-$RUN --zone $made --quiet"
