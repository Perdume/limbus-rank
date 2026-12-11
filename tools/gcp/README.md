# GCP 32코어 스팟 VM 으로 전체 계산 돌리기

2026-12-11 준비. 계획과 대비표 전체는 프로젝트 문서에 있고, 여기는 명령만 모았다.

## 한 번에 (Cloud Shell)

1. [console.cloud.google.com](https://console.cloud.google.com) 오른쪽 위 `>_` (Cloud Shell 활성화).
2. 아래를 붙여 넣는다.

```bash
git clone https://github.com/Perdume/limbus-rank && cd limbus-rank
bash tools/gcp/create_vm.sh
```

스크립트가 하는 일: API 켜기, 버킷 `gs://<프로젝트>-limbus-run` 만들기, 할당량 미리 보기, `main` 최신 커밋을 고정해 스팟 VM 만들기
(t2d-standard-32 부터, 자리가 없으면 다른 영역·기종), 30초마다 진행 보기, 스팟 중단이면 다시 켜거나 다른 영역에 새로 만들어 이어 가기.
끝나면 결과 받는 명령을 보여 준다. 성공하면 VM 은 스스로 지워진다.

| 바꿀 값 | 기본 | 예 |
|---|---|---|
| `TRIALS_X` | 1 (지금과 같은 결과) | `TRIALS_X=4` 시뮬 시행 수 4배 |
| `REF` | `main` | 브랜치 이름이나 커밋 |
| `TYPES` | `t2d-standard-32 c2d-highcpu-32 n2d-highcpu-32 c3d-highcpu-30` | |
| `ZONES` | 미국·유럽·싱가포르 영역 13곳 | |
| `MAX_HOURS` | 3 | VM 이 이 시간 뒤 멈춤 (비용 상한) |
| `PROCS` | VM 의 CPU 수 | |
| `EXTRA_ARGS` | 없음 | `--no-craft-sync` |

```bash
TRIALS_X=4 MAX_HOURS=4 bash tools/gcp/create_vm.sh     # 무거운 계산
bash tools/gcp/create_vm.sh --watch 20261212-031500    # 창을 닫았다가 다시 지켜보기
```

## 결과

`gs://<프로젝트>-limbus-run/runs/<RUN_ID>/limbus-result-<RUN_ID>.tgz` 안에 `data/`, `viewer/*.json`, 단계별 시간·코어 사용률
(`sources/run_state/report.json`, `cpu.csv`), VM 로그. Cloud Shell 에서

```bash
gcloud storage cp gs://<프로젝트>-limbus-run/runs/<RUN_ID>/limbus-result-<RUN_ID>.tgz . && cloudshell download limbus-result-<RUN_ID>.tgz
```

받은 파일을 Claude 프로젝트에 올리면 같은 커밋의 4코어 결과와 대조(`python tools/compare_data.py`)한 뒤 커밋한다.

## 다 끝난 뒤 남는 것 지우기

```bash
gcloud compute instances list                              # limbus-run-* 이 남아 있으면
gcloud compute instances delete limbus-run-<RUN_ID> --zone <영역> --quiet
gcloud storage rm -r gs://<프로젝트>-limbus-run           # 버킷째 (30일 지나면 안의 파일은 저절로 지워짐)
```

## 집 컴퓨터 (4코어)

```bash
python run.py --no-fetch            # 작업자 수 = CPU 수
python run.py --resume              # 멈춘 곳부터
```

윈도우는 fork 가 없어 sim·giftsim 이 spawn 으로 돈다 (작업자마다 입력을 다시 읽어 시작이 몇 초 느림, 값은 같음).
score·craft 의 병렬 구간은 윈도우에서 한 줄로 돈다 (지금까지와 같음).
