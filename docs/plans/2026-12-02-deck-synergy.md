# 덱 시너지 점수 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 시너지 점수를 먼저 계산하고, 그 점수로 덱 편성을 고르고 순위를 매기며, 새 덱을 인격 점수(결속·소속 가중)에 한 번 반영한다.

**Architecture:** 순수 계산은 새 모듈 `pipeline/synergy.py`(죄악 확률, 패시브 값, 키워드 값, 팀 시너지, 편성 바꿔 보기). `sim.py` 가 인격별 키워드 의존도(`sim_need`)를 낸다. `score.py` 는 덱 후보 목록을 덱에 남기고, 끝에서 시너지로 편성을 고른 뒤 `data/deck_picks.json` 에 쓴다. `run.py` 가 score 를 `--feedback` 으로 한 번 더 돌려 그 편성으로 결속·소속 가중을 다시 계산한다.

**Tech Stack:** Python 3 표준 라이브러리, pytest(테스트만).

**Spec:** https://claude.ai/artifact/AtMizYfRUPmk6hhUJPdZ3o (덱 시너지 점수 설계, 2026-12-02 승인)

## Global Constraints
- 덱 7자리, 수감자당 1명, 짝 인격 2자리. 덱 종류 4가지와 후보 규칙은 그대로.
- 점수 단위 항목(게임 시너지 표, 설명문 지목, 전용 효과 공유): 1점당 0.03 (`deck.synergy.point_weight`).
- 피해 몫 항목(키워드 공급, 패시브 발동률): 인격별 v → log(1+v) × K ÷ 7. K = score_solo 를 log(sim_total)에 회귀한 기울기 (`deck.synergy.k` 가 있으면 그 값).
- 덱 시너지는 −0.5 ~ +0.8로 자른다.
- 바꿔 보기 최대 20바퀴, 정해진 순서, 동점이면 바꾸지 않음.
- 소속 한정 버프 크기는 지원 점수에만. 시너지는 받는 동료가 편성에 있는지만.
- 인격 점수 반영은 한 번만(반복 없음). 덱 편성은 2차 결과 그대로, 순위만 다시.

## Review Focus
- 죄악 스킬이 없는 덱(장수 0)·조건 없는 패시브: 발동률 1, 감점 0.
- 짝 인격(2자리)과 1자리 인격 바꾸기: 자리 수가 같을 때만 바꾼다.
- `sim.json` 이 없거나 `sim_need` 가 없는 첫 실행: 키워드 항목 0으로 계속 돌아야 한다.
- `deck_picks.json` 이 이전 실행에서 남아 있어도 `--feedback` 없이는 쓰지 않는다.
- 혼합 덱 바꾸기는 같은 소속 안에서만, 소속별 인원 제한 유지.

---

### Task 1: synergy.py 순수 계산
**Files:** Create `pipeline/synergy.py`, `tests/test_synergy.py`
**Interfaces (Produces):**
- `offer_prob(skills: list[dict]) -> dict[str, float]` 죄악별 한 턴에 낼 확률 (2장 비복원 추출, deck_count 장수)
- `resonance_prob(qs: list[float], n: int) -> float` P(X ≥ n), X ~ 포아송 이항
- `owned_rate(rate: float, n: int, turns: int = 8) -> float` = max(0, turns − (ceil(n/rate) − 1)) / turns, rate 0이면 0
- `passive_value(psv_dmg: float, psv_power: float, floor: float = 0.05) -> float`
- `passive_rate(cond: dict, team_q: list[dict]) -> float` (cond = 패시브 condition, 요구가 여럿이면 곱)
- `keyword_value(need: dict, supply: dict, ref: float, assumed: set) -> float`
- `improve(team, pools, objective, slots, sinners, max_pass=20) -> list` 자리별 같은 목록 후보로 바꿔 보기
- [ ] 테스트: offer_prob(S1 분노 3장, S2 색욕 2장, S3 분노 1장) → 분노 = 1 − C(2,2)/C(6,2) = 14/15, 색욕 = 1 − C(4,2)/C(6,2) = 0.6
- [ ] 테스트: resonance_prob([1,1,0.5], 3) == 0.5; resonance_prob([], 1) == 0
- [ ] 테스트: owned_rate(2.0, 3) == 7/8; owned_rate(0, 1) == 0; owned_rate(5, 3) == 1.0
- [ ] 테스트: passive_value(0, 0) == 0.05; passive_value(25, 0) == 0.2
- [ ] 테스트: keyword_value({"출혈": 0.4}, {"출혈": 1.5}, 3.0, {"출혈"}) == 0.4 × (0.5 − 1) = −0.2
- [ ] 테스트: improve 가 목표값이 오르는 후보로만 바꾸고, 수감자 중복·자리 수 다른 후보는 건너뛴다
- [ ] 구현, `python3 -m pytest tests/test_synergy.py -q` 통과

### Task 2: sim.py 키워드 의존도
**Files:** Modify `pipeline/sim.py`
- `run_identity(..., supply=None)`: supply 가 리스트면 team_kw 대신 사용
- `keyword_need(ident, row, defs, trials=60) -> dict` 5개 키워드(출혈 파열 진동 화상 침잠)마다 supply=[K] 와 supply=[] 의 직접 피해 차이 ÷ supply=[K] 직접 피해 (진동만 키워드 피해 차이도 포함), 0 미만은 0
- main 에서 `sim_need` 로 sim.json 에 저장 (짝 인격 평균 합치기 포함)
- [ ] 확인: 출혈 조건이 많은 인격(예: 라만차랜드 실장)의 need["출혈"] > 0, 키워드 무관 인격은 모두 0 근처

### Task 3: score.py 시너지 덱 고르기
**Files:** Modify `pipeline/score.py`, `config.json`
- make_deck 와 혼합 덱이 후보 목록을 덱에 남김: `_pools` = 자리별 후보 id 목록 규칙(핵심/보조/소속 그룹)
- 덱 점수 재계산 자리에서 SynergyContext 를 만들고(짝 점수, 전용 효과, 키워드 공급, 죄악 q, 패시브 조건과 값, K), 비-feedback 실행이면 improve 로 편성 고르기 → 겹침 합치기 → 순위 → `data/deck_picks.json`
- `--feedback` 실행: 덱 목록을 만든 직후 picks 의 편성과 team_score 로 바꾸고 순위를 다시 매긴 뒤(결속·소속 가중이 이걸 씀), 끝에서는 편성을 고정한 채 시너지와 순위만 계산
- synergy_items = [[이름, 값, 근거]]; 인격 행에 `partners`(상위 5), `passive_rate`({"cond","solo","deck"})
- 공개 파일에서 `_pools` 등 내부 키 제거
- [ ] 확인: 덱 시너지 평균·범위, 거미집·르누아르·출혈 덱 편성과 내역

### Task 4: run.py, 탐색기, README, 비교표
- run.py: build, gifts, score, sim, score, score --feedback, audit, craft, flow, guide
- viewer: 덱 상세 시너지 항목 표(이름, 값, 근거), 인격 상세 "잘 맞는 인격"·패시브 조건 발동률
- README 섹션, 메모리, 이전/새 덱 비교표 `sim/deck_synergy_compare.csv`, 재발행
