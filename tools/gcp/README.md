# GCP 32코어 스팟 VM 으로 전체 계산 돌리기

2026-12-11 준비. 계획과 대비표 전체는 프로젝트 문서에 있고, 여기는 명령만 모았다.

## Claude 스레드에서 (2026-12-22)

깃 푸시 없이 지금 작업 트리(커밋 안 한 고침, data/ 시작 상태 포함)로 돌린다. 프로젝트 클라우드 환경 변수 `GCP_SA_KEY`
(서비스 계정 JSON 키를 base64 한 줄로, 역할: Compute 인스턴스 관리자 v1·서비스 계정 사용자·저장소 객체 관리자)가 있으면 그걸로 로그인한다.

```bash
bash tools/gcp/remote_run.sh                 # 만들기 -> 기다리기 -> 결과 받기 (data/, viewer/*.json, sources/run_state/ 를 바꿔 끼움)
bash tools/gcp/remote_run.sh start           # 도구 호출 한 번이 10분을 못 넘는 곳: 만들기만 (RUN=<id>)
bash tools/gcp/remote_run.sh wait <RUN>      # 9분씩 기다림 (끝 0, 아직 2, 실패 1: 실패한 VM 은 지움)
bash tools/gcp/remote_run.sh fetch <RUN>     # 결과 받기 + 실행 기록 요약 + 게시 확인
```

VM 은 `t2d-standard-32` 스팟(us-west1 먼저, 자리가 없으면 다른 영역·기종), 우분투 24.04 기본 파이썬 3.12, 검증용 pytest 꾸러미를 깐다.
스팟 중단이면 `wait` 가 VM 을 다시 만들어 버킷의 진행 기록으로 이어 간다. 버킷 `runs/<RUN>/` 에 코드 묶음, 진행 기록, 로그, 결과 묶음, 실행 기록.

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
