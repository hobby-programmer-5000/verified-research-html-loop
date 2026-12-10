# 로컬 인계: Loop Engineering 실험 3종 (2026-12)

이 폴더는 클라우드 세션에서 돌린 실험 세 개(한글 초성 검색, P² 스트리밍 분위수, 토큰 버킷)의 코드, 테스트, 단계별 증거입니다. 세 실험 모두 research → build → perf 세 단계가 `VERIFIED_PASS`입니다(`.loop-engineering/state.json`, back-edge 예산 2개 중 1개 사용).
다음 작업은 로컬 컴퓨터에서 합니다. 먼저 **2절의 로컬 빌드와 재검증**으로 클라우드 결과가 로컬에서도 재현되는지 확인하고, 그다음 **3절의 남은 문제**를 처리합니다.

규칙: 커밋과 푸시는 사용자가 요청할 때만 합니다. 작업 브랜치는 세 저장소 모두 `claude/three-repos-skill-build-sjgsjj`입니다.

## 0. 준비물

| 도구 | 용도 | 없을 때 |
| :-- | :-- | :-- |
| Python 3.13 (기본), `uv` | 테스트, 게이트, probe. `uv python install 3.10 3.12 3.14 3.13t`로 교차 버전 인터프리터 설치 | 교차 버전 단계가 실패로 기록됨(`LOOP_PYTHONS`로 범위를 줄일 수 있음) |
| git, `diff`, `pdftotext`(poppler) | 원문 재생성 | 해당 파일만 `FETCH-FAIL` |
| g++ 13+, Boost 1.83 헤더 | 실험 2 Boost 대조 probe | 실험 2 src-6 재현 불가 |
| Go 1.22+ | 실험 3 실제 x/time/rate probe (모듈 `golang.org/x/time v0.16.0`) | 실험 3 src-5 재현 불가 |
| JDK 17+ | 실험 3 실제 Guava 33.3.1 probe | 실험 3 src-6 재현 불가 |
| `taskset`(Linux) | A/B 측정 CPU 고정 | macOS/Windows에서는 고정 없이 측정하며 경고 출력, 결과에 `cpu_pinned: null` |

## 1. 받기와 스킬 설치

```bash
B=claude/three-repos-skill-build-sjgsjj
for r in verified-research-html-loop sandbox-build-verify-loop perf-debug-engineering; do
  git clone -b $B https://github.com/hobby-programmer-5000/$r.git || git clone https://github.com/hobby-programmer-5000/$r.git
done
mkdir -p ~/.claude/skills
cp -r verified-research-html-loop/.claude/skills/* sandbox-build-verify-loop/.claude/skills/* perf-debug-engineering/.claude/skills/* ~/.claude/skills/
```

perf-debug-engineering는 이번에 바뀐 것이 없어 작업 브랜치가 없을 수 있습니다. 그 경우 위 명령이 main을 받습니다.
스킬 폴더가 `~/.claude/skills`가 아니면 `export LOOP_SKILLS=<경로>`를 지정합니다.

## 2. 로컬 빌드와 재검증 (이 순서로)

작업 폴더: `verified-research-html-loop/experiments/loop-engineering-2026-12` (아래에서 `X`).

1. **원문 받기:** `python3 tools/fetch_sources.py` → `32/32 files match the manifest`가 기대값입니다(클라우드에서 2026-12-09에 확인). 재배포하지 않는 사본(논문 스캔, 블로그 글, Unicode 본문, 업스트림 소스, Guava jar)을 받거나 다시 만들고 SHA-256을 대조합니다. `SHA-DIFF`가 나면 3절 C-3을 봅니다.
2. **Gate A (원장):** 각 실험의 `loop/01-research`에서
   `python3 -X utf8 -B ~/.claude/skills/verified-research-html-loop/scripts/verify_evidence_ledger.py --ledger evidence_ledger.json --check-excerpts --check-live --cache-file ledger_cache.json --json brief.html`
   기대값: 오류 0, 발췌문 찾음 38/38(실험 1), 67/67(실험 2), 48/48(실험 3).
3. **외부 구현 probe 다시 빌드:**
   - 실험 2: `cd 02-p2-quantile/loop/01-research/boost_probe && g++ -O0 -ffp-contract=off -std=c++17 -o boost_probe boost_probe.cpp`, 이어서 `cd .. && python3 -B probe_boost_crosscheck.py` → `probe_boost_output.txt`와 비교.
   - 실험 3: `cd 03-token-bucket/loop/01-research && python3 -B probe_go_crosscheck.py` → `probe_go_output.txt`와 비교(go_probe의 go.mod가 v0.16.0을 고정).
   - 실험 3: `cd guava_probe && J=../../../tools/toolchains/guava.jar && javac -cp $J -d out com/google/common/util/concurrent/GuavaProbe.java && java -cp $J:out com.google.common.util.concurrent.GuavaProbe` → `probe_guava_output.txt`와 비교(Windows는 `:` 대신 `;`).
4. **단계 게이트 전체:** `tools/run_*.sh`가 클라우드에서 실행한 그대로의 명령입니다(경로만 상대경로로 바꿈). 실험마다 perf 단계 스크립트를 실행합니다.
   - 실험 1: `bash tools/run_exp1_perf_run3.sh`
   - 실험 2: `bash tools/run_exp2_perf_run3.sh`
   - 실험 3: `bash tools/run_exp3_perf_iter2.sh`, A/B는 `tools/run_exp3_perf.sh` 후반부
   각 `regression.log` 끝에 `OVERALL PASS`가 나와야 합니다. `run_exp2_perf_run3.sh`와 `run_exp3_perf.sh`는 `taskset`/`pgrep`을 쓰므로 Linux 전용입니다. 다른 OS에서는 그 줄을 빼고 `regress.py`와 `ab_interleaved.py`를 직접 실행합니다. 10분 넘게 걸리는 실행은 분리된 프로세스로 돌리고 로그로 끝을 확인합니다.
5. **결과 비교:** 로컬 수치는 클라우드 기록과 다른 표로 남깁니다. 같은 파일을 덮어쓰지 않습니다. 판정은 D-1 규칙(속도 향상 CI 하한 ≥ 2.0)입니다. 옛 절대 목표는 참고로만 적습니다. 클라우드 기록은 아래와 같습니다.

| 실험 | 지표 | 클라우드 값 | 속도 향상 (95% CI) | 옛 절대 목표 | 체크섬 |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | 검색 p95 | 4.647 ms (CI 4.441–4.898) | 28.6배 (27.1–30.1) | ≤ 20 ms | 7470b80b… |
| 2 | 100만 건 수집 | 0.910 s (CI 0.885–0.934) | 2.41배 (2.31–2.54) | ≤ 1.0 s | 2b83842c… |
| 3 | 100만 호출 | 0.709 s (CI 0.694–0.788) | 3.19배 (2.87–3.28) | ≤ 1.0 s | 998d40c0… |

## 3. 남은 문제

우선순위: D(확정 결정 적용)와 함께, A(스킬 버그) → B(실험 결과의 빈틈) → C(환경 한계). research를 다시 여는 항목은 실험당 back-edge 하나로 묶어서 처리합니다(남은 예산 1). 묶을 항목: 실험 1은 D-1과 C-3, 실험 2는 D-1, B-1, B-2, C-3, 실험 3은 D-1과 C-3입니다.

### D. 확정된 결정 (사용자, 2026-12-09)

| # | 결정 | 적용 방법 |
| :-- | :-- | :-- |
| D-1 | 성능 목표 P-1을 절대값(20 ms, 1.0 s)에서 **기준 구현 대비 배수**로 바꿉니다. 세 실험 모두 **속도 향상 95% CI 하한 ≥ 2.0배**입니다. 외부 출처는 없고 사용자 결정이 근거입니다. | research back-edge 안에서 각 `spec.md`의 P-1을 아래 문장으로 바꾸고, perf 단계를 `ab_interleaved.py --min-speedup 2.0`으로 다시 판정합니다. `tools/run_exp1_perf_run3.sh`, `run_exp2_perf_run3.sh`, `run_exp3_perf.sh`는 이미 `--min-speedup 2.0`을 씁니다. |

새 P-1 문장(기준 = 빌드 단계 산출물을 `bench/`에 고정한 사본):

- 실험 1: `P-1: 100,000개 이름에서 질의 p95가 bench/baseline_chosung.py 대비 2배 이상 빠르다: 교차 A/B 7회씩, 속도 향상 95% CI 하한 ≥ 2.0. 사용자 결정(2026-12-09), 외부 출처 없음.`
- 실험 2: `P-1: MultiQuantile((0.95, 0.99))에 1,000,000건을 넣는 시간이 bench/baseline_p2.py 대비 2배 이상 빠르다: 같은 판정 규칙. 사용자 결정(2026-12-09), 외부 출처 없음.`
- 실험 3: `P-1: 100,000개 키에 KeyedLimiter.try_acquire 1,000,000회가 bench/baseline_run2_token_bucket.py 대비 2배 이상 빠르다: 같은 판정 규칙. 사용자 결정(2026-12-09), 외부 출처 없음.`

클라우드 측정값을 이 규칙에 대 보면 세 실험 모두 통과합니다(속도 향상 CI 하한: 27.1배, 2.31배, 2.87배). 실험 2는 여유가 0.31배뿐이라, 로컬 하드웨어에서는 떨어질 수 있습니다.

### A. 스킬 쪽

| # | 문제 | 재현 / 근거 | 해야 할 일 |
| :-- | :-- | :-- | :-- |
| A-1 | `loop_guard.py`가 원장에 프로젝트 경로를 **절대경로**로 저장합니다. 프로젝트를 옮기면 잠긴 테스트를 찾지 못해 `TEST_TAMPERING_DETECTED`(exit 13)로 오판합니다. | 클라우드에서 원장의 root를 없는 경로로 바꾸고 `record` → exit 13 재현. 이 패키지의 `tools/regress.py`는 `--root .`를 넘겨 우회합니다. | sandbox-build-verify-loop: root를 state 파일 기준 상대경로로 저장하거나, 경로가 없으면 tampering 대신 명확한 오류를 내도록 수정하고 테스트를 추가합니다. |
| A-2 | `--check-live`가 github.com blob 페이지의 403(사이트 쪽 차단)을 일반 경고로만 냅니다. unicode.org의 슬래시 없는 URL은 http로 301되고, web.archive.org는 시간 초과라 Wayback 분류가 돌지 않았습니다. | 세 실험의 Gate A 경고 | verified-research-html-loop: 403 "봇 차단"을 별도 분류로 두고 raw 사본 URL로 대체 확인, https→http 다운그레이드 경고, Wayback 미도달을 "미확인"으로 표기합니다. |
| A-3 | probe 5개가 소스 텍스트를 `exec()`로 실행해 변형을 만들어서 `run_static_gates.py --strict-security`가 exit 3입니다. | `probe_adjust_order.py`, `probe_boost_crosscheck.py`, `probe_equivalent_mutants.py` ×2 | 임시 파일 + `importlib` 로딩으로 바꾸고 출력이 그대로인지 확인합니다. |

### B. 실험 결과의 빈틈

| # | 실험 | 문제 | 해야 할 일 |
| :-- | :-- | :-- | :-- |
| B-1 | 2 | AC-7: 고전 초기화에서도 p < 0.5이면 보정 순서가 추정값을 바꿉니다(18,000개 중 12,050개, n = 2000은 전부, src-11). **어느 순서가 더 정확한지는 미판정**이고, 근거 글(src-10)은 적응형 초기화만 다룹니다. | 분포×n×p(< 0.5) 시뮬레이션으로 정확한 Type 7 분위수 대비 오차를 비교하는 probe를 추가하고, 결과에 따라 AC-7 근거를 보강하거나 D-항목(설계 결정)으로 옮깁니다. research back-edge가 필요합니다. |
| B-2 | 2 | AC-4: 논문(src-4)과 Boost는 목표 위치를 증분 누적하고, 빌드는 재계산합니다. 차이는 100만 단계에서 위치 7.8e-6, 로그정규 p99 추정값 4.2e-3으로만 측정했습니다. | 긴 스트림과 여러 분포에서 두 방식의 정확도를 비교해 선택 근거를 수치로 남깁니다(B-1과 같은 back-edge로 묶음). |
| B-3 | 1 | 무한 루프 변이를 실패로 바꾸는 테스트 워치독이 `SIGALRM`(POSIX 전용)입니다. **Windows에서는 건너뛰므로** 그 변이가 다시 스위트를 멈춥니다. | `faulthandler.dump_traceback_later(20, exit=True)`처럼 Windows에서도 동작하는 방식으로 바꾸고, 변이 #14(`starts[i + 1]` → `starts[i - 1]`)로 다시 확인합니다(`--allow-test-update`). |
| B-4 | 3 | 등가 선언한 뮤턴트 4개(#5, #11, #14, #20)의 근거가 무작위 probe(6만 시퀀스, 차이 0)입니다. 증명이 아닙니다. | 불변식 `0 ≤ tokens ≤ burst`, tokens ≠ −0.0을 속성 테스트로 고정하거나 짧은 증명을 `verification.md`에 적습니다. |
| B-5 | 3 | 스레드 안전성 근거는 4코어에서 돌린 확률적 stress(40,000키 중 0)뿐입니다. | 로컬 다코어에서 `tools/race_probe_keyed2.py`를 3.13t로 더 많은 스레드와 라운드로 돌립니다. 원래 경합 버전(빌드 run 1 이전)이 여전히 잡히는지도 함께 확인합니다. |
| B-6 | 전체 | Gate D(의미 검토)를 초안을 쓴 것과 같은 모델이 했습니다(`judge_family_overlap: true`). 파이프라인 끝의 clean-room 읽기 전용 검토도 하지 않았습니다. | 새 컨텍스트(가능하면 다른 모델)에 spec.md, 최종 diff, 원본 게이트 로그만 주고 검토시킵니다. |

### C. 환경 한계

| # | 문제 | 해야 할 일 |
| :-- | :-- | :-- |
| C-1 | 성능 목표 P-1(20 ms, 1.0 s)에 출처가 없었습니다. | 결정됨: D-1(기준 대비 2배, CI 하한). 적용은 research back-edge에서 합니다. |
| C-2 | 측정은 클라우드 컨테이너(4 CPU, CPython 3.13) 한 곳뿐이고, 실험 3 A/B는 일부 시간 다른 작업과 겹쳤습니다. | 로컬의 조용한 상태에서 세 실험 A/B를 다시 재고, 하드웨어·OS·Python 버전을 함께 기록합니다. |
| C-3 | 원장 URL 대부분이 main/master 브랜치 raw URL이라 시간이 지나면 내용이 바뀝니다. | `tools/sources_manifest.json`의 `git_blob_sha1`로 `git log --all --find-object=<id> -- <path>`를 돌려 커밋을 찾고, 원장 URL을 커밋 고정 URL로 바꿉니다. 원장이 바뀌므로 research back-edge에 포함합니다. |
| C-4 | github.com blob 링크 403, dl.acm.org 403, web.archive.org 시간 초과(클라우드 기준) | 로컬 네트워크에서 `--check-live`를 다시 돌리고, 가능하면 ACM 출판본과 저자 스캔본(src-4)이 같은지 대조합니다. |

## 4. 파일 지도

- `0N-*/src`, `tests`, `bench`: 구현, 잠긴 테스트, 벤치마크 하니스
- `0N-*/loop/01-research`: `evidence_ledger.json`, `brief.html`, `spec.md`, probe 스크립트와 출력, `gates*.log`
- `0N-*/loop/02-build/verification.md`, `0N-*/loop/03-perf/bench.json`: 단계 인계 문서
- `0N-*/.loop-engineering/`: 단계 원장(`loop_state.py status --markdown`)과 loop_guard 원장
- `0N-*/loop.run1/`, `.loop-engineering.run1/`: 1차 실행 기록
- `tools/`: `regress.py`(전체 재게이트), `ab_interleaved.py`(교차 A/B + 부트스트랩 CI), 경합 probe, `fetch_sources.py`와 `sources_manifest.json`, 실행 스크립트
- `HANDOFF.md`: 네트워크 항목 처리 기록, `RESUME.md`: 클라우드 세션 마지막 상태
