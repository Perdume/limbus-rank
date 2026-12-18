#!/bin/bash
# V7 잡음·민감도 전체 실행 (2026-12-18 검증). 저장소 최상위에서, 원본(sources/)을 data/sources.json 커밋으로 맞춘 뒤 돌린다.
# 코어를 다 쓰는 무거운 계산이라 GCP 32코어 VM 용. 시간은 4코어 실측에서 잰 코어·초로 어림 (32코어, 괄호 안은 4코어).
#   PROCS=32 bash tools/verify/v7_full.sh            # 결과 V7_OUT (기본 /tmp/limbus_verify/v7)
#   STEPS="seeds ci" bash tools/verify/v7_full.sh    # 일부만
# 앞서 돌린 seeds_all_K3.json 이 V7_OUT 에 있으면 그 씨앗 3개는 다시 안 돌린다 (--reuse, 결정적).
set -euo pipefail
cd "$(dirname "$0")/../.."
P=${PROCS:-$(nproc)}
export V7_OUT=${V7_OUT:-/tmp/limbus_verify/v7}
export V7_PROP_PROCS=${V7_PROP_PROCS:-$P}
SEEDS=${SEEDS:-20}
STEPS=${STEPS:-"seeds trials score sim ci"}
mkdir -p "$V7_OUT"
has() { case " $STEPS " in *" $1 "*) return 0;; *) return 1;; esac; }
reuse() { [ -f "$V7_OUT/$1" ] && echo "--reuse $1" || true; }
t0=$(date +%s)
log() { echo "[v7_full] $(( $(date +%s) - t0 ))s $*"; }

# 1) 씨앗 SEEDS 개 (시행 200 = 지금 설정): 시뮬 약 370 코어·초 x 새 씨앗 수 + 전파 씨앗마다 약 15초
#    20개: 약 4분 + 전파 1분 (4코어 약 27분)
if has seeds; then
  log "씨앗 $SEEDS 개"
  # shellcheck disable=SC2046
  python3 tools/verify/v7_seeds.py --ids all --seeds "$SEEDS" --trials 200 --procs "$P" --propagate $(reuse seeds_all_K3.json) --tag "all_K$SEEDS"
fi

# 2) 시행 수 4배 (run.py --trials-x 4 에 해당, 시행 800): 생산 씨앗 포함 5벌 x 4 = 약 7400 코어·초 -> 약 4분 (4코어 약 31분)
if has trials; then
  log "시행 800, 씨앗 5벌"
  python3 tools/verify/v7_seeds.py --ids all --seeds 4 --trials 800 --procs "$P" --propagate --tag all_T800
fi

# 3) score 가정값 26개 ±25% 하나씩 + 함께 바꾼 LHS 40개: 92번 x 약 15초 -> 약 1분 (4코어 약 6분)
if has score; then
  log "score 가정값"
  python3 tools/verify/v7_assume.py score --procs "$P" --lhs 40
fi

# 4) 시뮬 가정값 12개 ±25% + 전투 턴 6·10·12: 27벌, 한 벌 약 600 코어·초(팀 공급 다시 재기 포함) -> 32코어면 한꺼번에 약 10분 (4코어 약 70분)
if has sim; then
  log "시뮬 가정값 전부"
  python3 tools/verify/v7_assume.py sim --ids all --procs "$P" --propagate --params all --turns 6,10,12 --tag all_full
fi

# 5) 순위 90% 구간·등급 유지 확률 (몇 초)
if has ci; then
  for t in "all_K$SEEDS" all_T800 all_K3; do
    [ -f "$V7_OUT/noise_prop_$t.json" ] && python3 tools/verify/v7_ci.py --tag "$t"
  done
fi
log "끝, 결과 $V7_OUT"
