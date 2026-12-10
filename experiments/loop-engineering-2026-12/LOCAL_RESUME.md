# 로컬 재검증 이어가기 메모 (2026-12-10 09:40 KST 기준)

5시간 사용 한도 96%에서 멈춘 상태다. 로컬 측정은 세션과 분리된 프로세스로 계속 돈다. 기준 문서는 `LOCAL_HANDOFF.md`이고, 이 메모는 프롬프트 순서 3단계(로컬 빌드와 재검증)의 진행 상태만 적는다.

## 먼저 읽을 것 (순서대로)
1. `LOCAL_HANDOFF.md` 2절, 3절 첫 문단
2. 이 메모
3. `~/loop-local-run/run.log` (tail로 보기)

## 끝난 것
- 환경: Windows 10, i7-9750H 6코어/12스레드, AC 전원. uv로 Python 3.13.15, 3.10.21, 3.13t를 설치했다(3.12와 3.14는 원래 있었음). Boost 1.83 헤더는 `~/toolchains/boost_1_83_0`에 있고 SHA-256 c0685b68…로 확인했다. poppler 24.02.0은 `~/toolchains/poppler-24.02`(conda)에 있다.
- 저장소: 세 저장소 모두 `claude/three-repos-skill-build-sjgsjj` 브랜치에 있고, 작성자는 저장소별 noreply로 설정했다. `core.autocrlf=false`와 `core.eol=lf`를 저장소별로 두고 다시 체크아웃했다. Windows의 autocrlf가 .txt/.log/.html을 CRLF로 바꿔 원장 snapshot 해시가 깨졌기 때문이다.
- 스킬 4개(loop-engineering, verified-research-html-loop, sandbox-build-verify-loop, perf-debug-engineering)를 `~/.claude/skills`에 설치했다.
- 원문 받기: 31/32. `psqr.txt`(-layout)만 6바이트 다르다(58,286 대 58,280). 원장·probe·스크립트 어디에서도 쓰지 않으므로 게이트 영향은 없다. 클라우드 사본이 없어 정확한 원인은 미확정이다. `psqr_flow.txt`는 poppler 24.02.0과 `-eol unix`로 만들면 일치한다. 그래서 `tools/fetch_sources.py`에 `-eol unix`를 추가했다(미커밋).
  - 다시 돌릴 때: `PATH="$HOME/toolchains/poppler-24.02/Library/bin:$PATH"`
- Gate A: 세 실험 모두 PASS, 오류 0, 경고 0. 발췌문 38/38, 67/67, 48/48. 결과는 `*/loop/01-research/gateA_local.json`에 있다. 진단 기록은 `gateA_local_crlf.json`(CRLF 때), `gateA_local_poppler26.json`(poppler 버전 차이 때)이다.
- probe 재빌드: Boost, Go, Guava 출력이 클라우드와 바이트 단위로 같다(`probe_*_output_local.txt`). Linux 경로를 바꿔 주는 실행기 `win_probe_run.py`는 세션 scratchpad에만 있다. 필요하면 다시 만든다. Guava는 java 출력에서 CR을 제거하고 비교했다. 인계 문서의 jar 경로는 `../../../../tools/toolchains/guava.jar`가 맞다(한 단계 누락).

## 돌고 있는 것 (다시 하는 단계가 아니라 확인만)
- `tools/run_local_windows.sh`(새 파일, 미커밋)가 `~/loop-local-run`의 사본에서 regress 3개를 병렬로 돌린다. 그다음 고성능 전원 구성표(7d478a03…)로 바꾸고 A/B 3개를 하나씩 돌린 뒤 균형 조정(381b4222…)으로 되돌린다.
- 끝나면 `~/loop-local-run/DONE`이 생기고, `*_local*` 결과가 원래 폴더의 `0N-*/loop/03-perf/`로 복사된다.
- 1차 실행(09:15)은 Windows 업데이트가 09:24에 PC를 다시 시작하는 바람에 죽었다(이벤트 1074, TrustedInstaller, "업그레이드(계획됨)"). 실험 1만 끝까지 갔다(OVERALL PASS, mutant 18개 중 17 잡음, #14가 TIMEOUT, 원인 B-3). 그 폴더는 `~/loop-local-run.aborted-by-wu-reboot-0924`에 남겼다. 전원 구성표는 바뀌기 전이었다.
- 2차 실행(16:02)에서 regress 세 개가 모두 OVERALL PASS였다(16:14). 변이 결과는 실험 2가 105/100/5, 실험 3이 24/20/4로 클라우드와 같다. 실험 1은 #14가 TIMEOUT이다(B-3). 교차 버전 4개는 모두 통과했다.
- 첫 A/B(16:14)는 `ab_interleaved.py`의 `shlex.split`이 Windows 임시 경로의 `\`를 지워 세 개 모두 실행 오류가 났다. 경로를 `/`로 넣도록 고친 뒤 `ONLY_AB=1`로 A/B만 다시 돌렸다(16:16~16:28).
- A/B 결과는 다음과 같다. 실험 1은 37.9배(CI 33.1–42.5)로 통과, 실험 3은 4.35배(CI 2.20–5.09)로 통과했다. 실험 2는 2.64배(CI **1.994**–2.765)로 D-1을 실패했다. IQR이 33/49%로, 클라우드의 5%보다 훨씬 크다.
- 진단: 클럭은 기본의 107~144%로 발열 저하가 아니었다. bench는 1스레드(약 8%)인데 전체 CPU 사용률이 22~76%까지 간헐적으로 치솟았다. 가장 느린 회차가 그 구간과 겹친다. 조용한 순간의 점유는 Antigravity 3.3%, Defender 2.3%, Claude 앱 1.9%였다. 결론은 같은 노트북의 다른 앱이 만든 간헐적 부하이고, 코드 차이는 아니다(체크섬 일치, 중앙값 2.64배 ≥ 클라우드 2.41배).
- 사용자 결정에 따라 Antigravity와 브라우저를 닫고 A/B를 다시 쟀다(16:42~16:55). 이전 결과는 `ab_*_local_noisy.*`로 남겼다. **세 실험 모두 D-1을 통과했다.**
  - 실험 1: 45.5배 (CI 36.4–55.6), IQR 26/20%
  - 실험 2: 2.35배 (CI **2.14**–2.66), IQR 11/14%
  - 실험 3: 3.54배 (CI 3.04–3.96), IQR 29/28%
  - 체크섬은 세 실험 모두 클라우드와 같다. IQR은 여전히 클라우드(3~13%)보다 크다. CPU 고정이 없는 노트북이고 Defender가 돌고 있기 때문이다. 실험 2의 여유는 0.14배다.
- 3단계 완료. 사용자 확인을 받은 뒤 4단계(D·A → B → C)로 간다.

## 확인 명령
```bash
cat ~/loop-local-run/run.log; ls ~/loop-local-run/DONE
for e in 01-hangul-chosung 02-p2-quantile 03-token-bucket; do grep -E '_exit=|^OVERALL|"status"' ~/loop-local-run/loop-engineering-2026-12/$e/loop/03-perf/regression_local.log; done
powercfg /getactivescheme   # PowerShell에서. 끝났으면 균형 조정이어야 함
```
비교표: `~/toolchains/loop-local/compare_ab.py`는 `ab_p95_run3/ab_ingest_run3/ab_acquire.json`과 `*_local.json`을 나란히 표로 만든다. 없으면 다시 만든다.

## 다음 단계
1. DONE을 확인한다. 프로세스가 죽었으면 run.log와 각 regression_local.log 끝을 보고 원인을 찾은 뒤 다시 실행한다.
2. regress 결과(mutant 수, 교차 버전 3.10/3.12/3.14/3.13t)와 A/B를 클라우드 값과 비교한다. D-1 판정은 속도 향상 CI 하한 ≥ 2.0이다. 클라우드와 다르면 원인을 찾기 전에는 넘어가지 않는다.
3. 사용자에게 3단계 보고를 하고 확인을 기다린다(4단계는 그 뒤).

Done = 세 실험의 regression_local.log에 OVERALL PASS가 있고, ab_*_local.json의 D-1 판정이 있으며, 클라우드 대 로컬 비교표가 사용자에게 보고된 상태.

## 4단계 진행 (2026-12-10 17:10 KST 기준, 미커밋)

사용자가 3단계 결과를 확인했고 4단계를 지시했다. 순서는 D·A → B → C이다. back-edge는 `perf → research`로 실험당 한 번만 건다. D-1이 "성능 목표에 출처가 없었다"는 경우라 SKILL.md 4절에 해당한다. 다시 열린 research에는 D-1과 C-3(실험 2는 B-1과 B-2도)을 넣고, 이어지는 build에는 B-3(실험 1)과 B-4(실험 3)를 넣는다.

- **A-1 완료**(sandbox-build-verify-loop): `loop_guard.py`가 이제 root를 원장 파일 기준 상대경로로 저장한다(`root_relative_to_state`). root가 디스크에 없으면 exit 4 `ROOT_NOT_FOUND`를 낸다(예전에는 exit 13 오판).
  - 테스트 `test_moved_project_keeps_lock_and_missing_root_is_not_tampering`를 추가했다. 고치기 전 코드에서는 실패한다.
  - SKILL.md에 exit 4 설명을 추가했다. 루트 사본과 `.claude/skills` 사본을 함께 고쳤고, 설치본도 갱신했다.
  - CI 검사 결과: 동기화 일치, strict 게이트 PASS, 테스트 16개 OK, mutant smoke PASS(1/3, 기준 ≥1).
- **A-2 완료**(verified-research-html-loop `verify_evidence_ledger.py`): 새 분류는 다음과 같다.
  - 401/403/429 → `live_url_bot_blocked`. github blob 링크는 raw로 다시 시도해 열리면 `live_url_bot_blocked_raw_ok`
  - https→http 리다이렉트 → `live_url_https_downgrade`
  - 404인데 Wayback에 닿지 못함 → `live_url_dead_wayback_unverified`(경고). CDX가 응답했는데 기록이 없으면 예전처럼 오류
  - 테스트 추가(옛 코드에서는 실패), SKILL.md에 설명 추가, 사본 동기화, 설치본 갱신을 했다. CI 검사는 테스트 18개 OK, 문서 게이트 exit 0이다.
- **A-3 완료**(실험 파일): probe 4개(실험 2 research의 `probe_adjust_order.py`·`probe_boost_crosscheck.py`, 실험 3 build·perf의 `probe_equivalent_mutants.py`)에서 `exec()`를 임시 파일 + `importlib`의 `_load_module`로 바꿨다.
  - 네 probe 모두 바꾸기 전과 출력이 바이트 단위로 같다. 기준 출력은 `~/a3_baseline/`에 있다.
  - strict 게이트가 exit 3에서 0이 됐다.
  - 실험 3 build probe 출력은 커밋본과 대조군 수치만 다르다(37398 대 50652). 패치 전에도 그랬고, 현재 src가 perf 단계 버전이기 때문이다.
- Windows에서 probe를 돌릴 때는 Linux 경로 실행기가 필요하다: `~/toolchains/loop-local/win_probe_run.py`(subprocess argv0와 /usr/include 경로를 바꿔 줌). 사라졌으면 다시 만든다.

### 남은 4단계 작업 순서
1. B-1·B-2 probe(실험 2): 분포×n×p(<0.5) 시뮬레이션. 보정 순서 3→1 대 1→3, 목표 위치 증분 누적 대 재계산을 정확한 Type 7 분위수와 비교한다.
2. C-3: `tools/sources_manifest.json`의 git_blob_sha1로 커밋을 찾아 원장 URL을 커밋 고정 URL로 바꿀 목록을 만든다(세 실험).
3. 실험마다 `loop_state.py backedge --from perf --to research`를 건다. research에서는 spec P-1을 D-1 문장으로 바꾸고, C-3 URL과 B-1·B-2 근거를 넣은 뒤 Gate A를 돌리고 finish한다. build에서는 B-3·B-4 테스트를 바꾸고(`--allow-test-update`) 게이트를 돌리고 finish한다. perf에서는 `tools/run_local_windows.sh`를 실행하고(사본, regress와 A/B) finish한다.
   - 클라우드 증거 파일은 덮어쓰지 않는다. 새 산출물은 `*_local`이나 `run3`처럼 새 이름을 쓴다.
4. B-5(3.13t 경합 probe), C-2(이미 측정됨), C-4(로컬 --check-live 경고 0, ACM 대조)를 처리한다. 그다음 B-6 clean-room 서브에이전트, 최종 보고, 커밋 목록 순이다.

### B-1·B-2와 C-3 준비 결과 (17:35)
- C-3: `tools/c3_pinned_urls.json`(새 파일, 레코드 28개). 커밋 고정 18개와 Wayback 원본 스냅숏 5개를 sha256으로 확인했고, 이미 불변인 것이 5개다. 미해결은 0이다. Perfolizer는 기본 브랜치가 main으로 바뀌었고 공백 수정본이 있어서, 기록된 blob이 있는 커밋 53232bd7에 고정했다. psqr.htm은 `note` 안의 URL이다.
- B-1·B-2: `02-p2-quantile/loop/01-research/probe_accuracy_order_positions.py`와 `_output.txt`(새 파일, 결정적, sha 83873087…).
  - B-1: p<0.5, 고전 초기화에서는 논문·Boost의 1→3 순서가 더 정확하다. 평균 |err|가 0.0850 대 0.0905(3→1)이고, 1→3이 48.3%, 3→1이 40.3%, 동률 11.4%로 이긴다. 차이는 n=20과 pareto(1.2)에서 크다.
  - B-2: 누적과 재계산은 실질적인 차이가 없다(평균 |err| 차 0.003%). 부동소수점 반올림 수준이다.
  - 현재 빌드(`src/p2.py`)는 src-2(Perfolizer)의 3→1을 따른다. 바꿀지 사용자 결정을 기다리는 중이다.
- **사용자 결정 D-2(2026-12-10 17:40): 실험 2의 보정 순서를 논문·Boost의 1→3으로 바꾼다.** 근거는 B-1 probe다.
  - research: spec AC-7을 "p 상관없이 1→3"(src-1, src-4, B-1 probe)으로 바꾼다.
  - build: `src/p2.py`의 순서를 바꾸고, AC-7 테스트를 이유와 함께 `--allow-test-update`로 바꾼다.
  - perf: 다시 측정한다.

### 분리 실행 예시 (PowerShell)
```powershell
$env:PY = 'C:/Users/ckstn/AppData/Roaming/uv/python/cpython-3.13-windows-x86_64-none/python.exe'
$env:WORK = 'C:/Users/ckstn/loop-local-run'
# A/B만 다시 할 때: $env:ONLY_AB = '1'   (전체 실행이면 이 줄을 빼고, 남아 있으면 Remove-Item Env:ONLY_AB)
$env:BEFORE_AB = 'powershell -NoProfile -Command "powercfg /setactive 7d478a03-eb82-4019-95d1-0ec4b7cad757"'
$env:AFTER_AB  = 'powershell -NoProfile -Command "powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e"'
Start-Process -FilePath 'C:\Program Files\Git\bin\bash.exe' -ArgumentList '-c','"bash /c/Users/ckstn/gemini-skills/verified-research-html-loop/experiments/loop-engineering-2026-12/tools/run_local_windows.sh"' -WindowStyle Hidden
```
끝 확인: `~/loop-local-run/DONE`이 생기거나 python.exe가 사라지는 것. 이 PC의 `bash`는 WSL이므로 Git Bash 경로를 직접 쓴다. A/B 중에는 다른 앱(Antigravity, 브라우저)을 닫는다.
결과는 사본의 `*_local*`가 원래 폴더로 복사된다. 다음 실행에서 덮어쓰지 않도록, 새 run 전에 기존 `*_local.*`의 이름을 바꿔 보존한다(예: `_local_run3pre`).

## 4단계 back-edge 진행 (2026-12-10 21:20 KST, 미커밋)

세 실험 모두 `perf → research` back-edge를 걸었다(예산 2/2 사용, 더는 못 건다).
- 공통: `tools/apply_c3_pins.py`(새)로 C-3 고정 URL을 원장·brief에 적용했다(`--manifest`로 `sources_manifest.json`도). research 게이트는 `tools/run_research_gates.sh`(새)로 돌리고 `gates_run3*.log`로 남긴다.
- A-2 후속(verified-research-html-loop): live 검사가 끝 `/`를 뗀 정규화 URL로 요청해 unicode.org가 http로 301 → `live_url_https_downgrade` 오경고. 원장에 적힌 URL로 요청하도록 고치고 테스트 추가(고치기 전 실패 확인), 사본 3곳 동기화, CI 단계 통과(테스트 19개).
- 실험 1: research VERIFIED_PASS(`gates_run3_iter2.log`, live 경고 0). build VERIFIED_PASS: B-3 워치독을 타이머 스레드 + `_thread.interrupt_main` + faulthandler 백스톱으로 바꿈(`tools/run_exp1_build_run3_local.sh`, `gates_run3_local.log`, mutant 18/18, #14 KILLED). perf는 start만 함.
- 실험 2: research VERIFIED_PASS(src-12 = B-1·B-2 probe, 재실행 바이트 동일, AC-7 = 1→3, AC-4 유지, live 경고 0). build 진행 중: `src/p2.py`와 `bench/baseline_p2.py`의 순서를 1→3으로(기준선도 바꾼 이유: parity_probe가 p<0.5도 비교), 테스트 reference에 order 인자 + `test_ac7_fixed_ascending_order_for_p_below_half`. 변이 번호가 하나씩 줄어 등가 선언은 4, 6, 52, 99, 101, 103(`tools/run_exp2_build_run3_local.sh`).
- 실험 3: research VERIFIED_PASS. build 진행 중: B-4 속성 테스트 `test_ac2_ac3_invariant_tokens_in_range_and_never_negative_zero`(불변식 위반 변이 2개로 검출 확인), `tools/run_exp3_build_run3_local.sh`.
- perf는 세 실험을 한 번에: `TAG=local_run3`로 `tools/run_local_windows.sh`(TAG 인자 추가, 실험 2 등가 번호 갱신). A/B 전에 다른 앱을 닫아야 한다.
- B-5 준비: `tools/race_probe_keyed2.py`에 스레드 수·키 수 선택 인자 추가(기본값 그대로). 경합 버전은 `03-token-bucket/bench/baseline_token_bucket.py`.

## 대기 상태 (2026-12-10 21:40 KST, 미커밋) — 이 절이 최신이다

사용자 지시로 perf A/B를 실행하지 않고 멈췄다("바쁘게 할 작업이 있어서 대기"). 앱(Antigravity, Slimjet 브라우저, OpenCode)이 열려 있어 A/B가 흔들리기 때문이다. **perf는 사용자가 다시 지시할 때만 실행한다.**

### 단계 원장 (`loop_state.py status`, 실험 폴더에서)
| 실험 | back-edge | research | build | perf |
| :-- | :-: | :-- | :-- | :-- |
| 01-hangul-chosung | 2/2 | VERIFIED_PASS (run 3) | VERIFIED_PASS (run 3) | IN_PROGRESS (run 3, start만 함) |
| 02-p2-quantile | 2/2 | VERIFIED_PASS (run 3) | VERIFIED_PASS (run 3) | NEEDS_REVERIFY (start 안 함) |
| 03-token-bucket | 2/2 | VERIFIED_PASS (run 3) | VERIFIED_PASS (run 3) | IN_PROGRESS (start만 함) |
back-edge 예산을 다 썼다. perf가 실패하면 back-edge를 더 걸 수 없으니(exit 22) 원인을 보고하고 사용자 결정을 받는다.

### 끝난 항목과 증거
- research run 3: 세 실험 `loop/01-research/gates_run3*.log`(실험 1은 `gates_run3_iter2.log`가 최종), `*_gateA.json`. live 경고 0, 발췌문 38/38, 73/73, 48/48.
- D-1: 세 `spec.md`의 P-1을 새 문장으로 바꿈. D-2: 실험 2 AC-7 = 1→3, `src/p2.py`와 `bench/baseline_p2.py` 순서 변경.
- C-3: `tools/c3_pinned_urls.json` → `tools/apply_c3_pins.py`로 원장·brief·`tools/sources_manifest.json`에 적용.
- B-1·B-2: 실험 2 원장 src-12. 재실행 출력 `probe_accuracy_order_positions_output_run3.txt`가 원래 출력과 바이트 동일(sha 83873087…).
- B-3: 실험 1 `tests/test_chosung.py` 워치독, `loop/02-build/gates_run3_local.log`(mutant 18/18, #14 KILLED), `verification.md` build run 3 절.
- B-4: 실험 3 증명(`loop/02-build/verification.md` build run 3 절)과 속성 테스트, `gates_run3_local.log`(24 tested/20 killed/4 equivalent).
- 실험 2 build: `loop/02-build/gates_run3_local.log`(104/99/5, 등가 번호 4, 6, 52, 99, 101, 103; #99는 선언했지만 KILLED, 클라우드 run 2의 #100과 같음), `verification.md` build run 3 절.
- A-2 후속: verify_evidence_ledger.py live 검사가 원장에 적힌 URL로 요청(끝 `/` 유지). 테스트 `test_live_check_requests_the_url_as_written_with_its_trailing_slash`, CI 단계 통과(19 tests).
- **B-5 완료**: `03-token-bucket/loop/03-perf/race_probe_b5_local.txt`(i7-9750H, 논리 CPU 12). 현재 src는 3.13/3.13t × 작업 스레드 4/11, 1000라운드씩 모두 0/200,000. 원래 경합 버전(`bench/baseline_token_bucket.py`)은 200라운드에서 61, 31(3.13t), 86, 16(3.13t)/40,000으로 모두 잡힘. 실행: `PY=<3.13> PYT=<3.13t> bash tools/run_b5_race_local.sh`.
- C-4: 로컬 `--check-live`는 세 실험 모두 경고 0(github blob 고정 URL, Wayback, DOI 포함). ACM 출판본과 저자 스캔본 대조는 **미실행**: dl.acm.org 요청이 이 세션의 권한 검사에서 거부됨(우회하지 않음).
- C-2: 하드웨어·OS·Python 기록은 perf 실행 때 `run.log`에 남는다(남은 일).

### 남은 일 (순서대로)
1. 사용자에게 앱을 닫았는지 확인한다(Antigravity, Slimjet, OpenCode). 열려 있으면 실행하지 않는다.
2. 실험 2만 perf `start`(실험 1·3은 이미 IN_PROGRESS):
   `cd 02-p2-quantile && "$PY" -X utf8 -B ~/.claude/skills/loop-engineering/scripts/loop_state.py start --stage perf`
3. perf 분리 실행(PowerShell, 약 25분). `ONLY_AB`가 남아 있으면 지운다. `TAG=local_run3`라 이전 `*_local.*`는 덮어쓰지 않는다.
   ```powershell
   $env:PY = 'C:/Users/ckstn/AppData/Roaming/uv/python/cpython-3.13-windows-x86_64-none/python.exe'
   $env:WORK = 'C:/Users/ckstn/loop-local-run'
   $env:TAG = 'local_run3'
   Remove-Item Env:ONLY_AB -ErrorAction SilentlyContinue
   $env:BEFORE_AB = 'powershell -NoProfile -Command "powercfg /setactive 7d478a03-eb82-4019-95d1-0ec4b7cad757"'
   $env:AFTER_AB  = 'powershell -NoProfile -Command "powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e"'
   Start-Process -FilePath 'C:\Program Files\Git\bin\bash.exe' -ArgumentList '-c','"bash /c/Users/ckstn/gemini-skills/verified-research-html-loop/experiments/loop-engineering-2026-12/tools/run_local_windows.sh"' -WindowStyle Hidden
   ```
   끝 확인: `~/loop-local-run/DONE` 또는 python.exe가 사라짐. 그다음 `powercfg /getactivescheme`가 균형 조정인지 본다.
4. 확인: 각 `0N-*/loop/03-perf/regression_local_run3.log`에 `OVERALL PASS`, mutant 수(실험 1 18/18, 실험 2 104/99/5, 실험 3 24/20/4), `ab_*_local_run3.json`의 D-1 판정(속도 향상 CI 하한 ≥ 2.0)과 체크섬(클라우드 7470b80b…, 2b83842c…, 998d40c0…).
5. 실험마다 `finish --stage perf --status VERIFIED_PASS --artifact loop/03-perf/ab_<p95|ingest|acquire>_local_run3.json --regression-evidence loop/03-perf/regression_local_run3.log --note "..."`(실험 1 p95, 실험 2 ingest, 실험 3 acquire). 클라우드 `bench.json`은 perf start 전 파일이라 인용하지 않는다(인용하면 exit 24 STALE_EVIDENCE).
6. B-6 clean-room 검토: 새 컨텍스트 서브에이전트(가능하면 다른 모델)에 세 `spec.md`, 최종 코드(`src/`, `tests/`, 이번 `git diff`), 원본 게이트 로그(`gates_run3_local.log`, `regression_local_run3.log`)만 준다.
7. 보고: 항목별 처리함/일부/못 함 + 증거 경로, 로컬(local_run3) 대 클라우드 수치 표(`~/toolchains/loop-local/compare_ab.py`), 커밋 후보 목록. 커밋은 사용자 지시 뒤에만.

Done = 세 실험 `loop_state.py status`가 COMPLETE(research·build·perf 모두 VERIFIED_PASS), B-5·C-2·C-4·B-6 결과가 증거 파일과 함께 보고되고, 커밋 후보 목록이 사용자에게 제시된 상태.

## 완료 상태 (2026-12-11 03:10 KST, 미커밋) — 이 절이 최신이다

- 사용자가 앱을 닫고 진행을 지시해 perf를 `TAG=local_run3`로 돌렸다(02:24–02:54). 세 실험 `loop_state.py status` = COMPLETE(research·build·perf 모두 VERIFIED_PASS, back-edge 2/2).
  - 실험 1: 38.9배(CI 35.7–42.2), 실험 2: 2.37배(CI 2.24–2.48), 실험 3: 3.73배(CI 3.63–4.08). 체크섬 세 개 모두 클라우드와 같음. mutant 18/18, 104/99/5, 24/20/4. 증거: `0N-*/loop/03-perf/ab_*_local_run3.json`, `regression_local_run3.log`. 실행 기록 `~/loop-local-run/run.log`(이전 것은 `run_before_local_run3.log`).
- B-6: `B6_CLEANROOM_REVIEW.md`(Sonnet 새 컨텍스트, 확인 결과 표 포함). 확인된 결함 3개는 **고치지 않음**(back-edge 예산 소진, 사용자 결정 필요):
  1. 실험 3 D-2: 10**400 → OverflowError(스펙은 ValueError).
  2. 실험 3 D-5: 시간이 뒤로 가면 evict가 이후 결정을 바꿈(evict(10) 뒤 t=5에서 True, evict 없으면 False).
  3. 실험 1 D-1(a): 항목 U+1100을 query U+1100으로 찾지 못함.
  - 그 밖에 실험 1 테스트 빈틈(re.escape, U+1113, query NFC). 리뷰어의 "CI가 IQR 비"라는 주장은 틀림(부트스트랩).
- 다음: 사용자에게 커밋 범위와 결함 처리 방식(새 파이프라인 run으로 고칠지, 기록만 할지)을 묻는다.

## 새 파이프라인 run 4: B-6 결함 수정 (2026-12-11 03:50 KST, 미커밋) — 이 절이 최신이다

사용자 지시: "새 run으로 고쳐". 대상은 실험 1·3이다. 실험 2는 건드리지 않는다.
- 이전 원장 보존: `0N-*/.loop-engineering.run2/`(COMPLETE, back-edge 2/2). `.loop-engineering/state.json`은 새 원장이다(`init --force`). `loop_guard.json`(잠긴 테스트 oracle)은 이어서 쓴다.
- **사용자 결정 D-5(2026-12-11)**: 리미터 단조 시각. KeyedLimiter는 try_acquire가 쓴 가장 늦은 시각 F를 기억하고, 결정은 max(now, F)로 한다. evict_idle(now)는 min(now, F)에서 가득 찬 버킷만 지우고, F를 움직이지 않는다. 다른 선택지(키별 tombstone, spec 문장만 수정)는 고르지 않았다.
- research: 실험 1 spec D-1(a)(AC-4 대응 전 query 문자 그대로 비교)·D-4(메타문자, U+1113)·새 D-5(query NFC). 실험 3 spec D-2(float 범위 초과 → ValueError)·D-3(리미터 시각 F)·D-5. 게이트 `loop/01-research/gates_run4_local.log`: live 경고 0, 발췌문 38/38, 48/48. VERIFIED_PASS.
- build: 결함 테스트를 먼저 넣고 고치기 전 실패를 확인했다(실험 1 3개, 실험 3 5개). `tools/run_exp{1,3}_build_run4_local.sh` → `loop/02-build/gates_run4_local.log` OVERALL PASS. 실험 1은 테스트 20개, mutant 20/20. 실험 3은 테스트 20개, mutant 23/20/등가 3(#5, #11, #14). VERIFIED_PASS. 설명은 각 `verification.md`의 "Build run 4" 절.
  - 새 edge probe: 실험 1 `loop/03-perf/edge_probe_run4.py`(내부 계약 변경), 실험 3 `loop/03-perf/parity_probe_run4.py`(기준선에 실효 시각을 넣어 비교, 불일치 0). 예전 probe는 run 3 증거로 남겼다. 예전 `parity_probe.py`는 의도한 변경 때문에 이제 불일치가 난다.
  - 체크섬: bench 워크로드가 바뀌지 않았다(실험 1 7470b80b…, 실험 3 998d40c0…, src와 기준선 같음).
- perf: `tools/run_local_windows_run4.sh`, `TAG=local_run4`(03:49 시작). 사용자가 OpenCode(opencode-cli, opencode-pty)가 켜진 채로 실행을 지시했다. 이전 `run.log`는 `~/loop-local-run/run_local_run3.log`로 보존했다.
  - 끝 확인: `~/loop-local-run/DONE` 또는 bash/python 종료. 그다음 `powercfg /getactivescheme`가 균형 조정인지 본다.
  - finish(실험마다): `finish --stage perf --status VERIFIED_PASS --artifact loop/03-perf/ab_<p95|acquire>_local_run4.json --regression-evidence loop/03-perf/regression_local_run4.log`
- 남은 일: perf finish → clean-room 재검토(새 컨텍스트 서브에이전트, spec.md + 이번 run diff + 게이트 로그만) → 이 절 갱신 → 커밋 후보 목록 제시.

### run 4 결과 (2026-12-11 04:20 KST, 미커밋)
- 두 실험의 새 원장이 COMPLETE다(research·build·perf VERIFIED_PASS, back-edge 0/2).
  - perf `local_run4`(OpenCode가 켜진 채로): 실험 1은 43.18배, CI [40.47, 46.26]. 실험 3은 3.68배, CI [3.47, 3.72]. 체크섬은 7470b80b…, 998d40c0…로 같다. regress는 OVERALL PASS이고 mutant는 실험 1 20/20, 실험 3 23/20/3이다. 전원 구성표는 균형 조정으로 돌아왔다.
- 새 clean-room 검토: `B6_CLEANROOM_REVIEW_RUN4.md`(Sonnet, 확인 결과 표 포함). 실험 1 PASS, 실험 3 CONCERNS. 재현으로 확인한 것:
  - V1: 예외가 나는 호출(해시 불가 키)도 F를 움직인다(run 4에서 생긴 결함).
  - AC-3 대 D-3: 거부된 요청이 F를 움직이고 버킷을 만든다.
  - D-5 끝 문장: float에서 거짓이다.
  - 테스트 빈틈: 실험 3은 evict를 F에서 판정하는 변이, F 초기값 0, 임계 허용오차. 실험 1은 빈 인덱스와 빈 query.
- 다음: 위 항목을 run 4 안에서 back-edge로 고칠지, 기록만 할지 사용자 결정을 받는다.

### run 4 반복 2 (2026-12-11 04:26 KST, 미커밋)
- 사용자 결정(2026-12-11):
  - 실험 3은 "F는 허용된 요청에서만 움직인다. 거부되거나 예외가 난 호출은 아무것도 바꾸지 않는다(AC-3)"로 고친다.
  - 실험 1은 빈 인덱스 테스트와 D-4의 `-`를 같이 고친다.
- 두 원장에 `perf → research` back-edge를 1/2 사용했다.
- research iter2: `gates_run4_iter2_local.log` PASS.
- build iter2: `tools/run_exp{1,3}_build_run4_iter2_local.sh` → `gates_run4_iter2_local.log` OVERALL PASS.
  - 실험 1: 테스트 22개, mutant 20/20.
  - 실험 3: 테스트 25개, mutant 23/20/등가 3. probe는 `parity_probe_run4_iter2.py`, 불일치 0.
  - 검토에서 살아남은 변이 4개와 iter1 동작 변이 3개를 손으로 넣었고, 모두 잡힌다.
- perf iter2: `tools/run_local_windows_run4_iter2.sh`, `TAG=local_run4_iter2`, 04:25 시작. Slimjet은 사용자가 닫았고 OpenCode는 켜져 있다. 이전 run.log는 `~/loop-local-run/run_local_run4.log`로 보존했다.
  - finish: `--artifact loop/03-perf/ab_<p95|acquire>_local_run4_iter2.json --regression-evidence loop/03-perf/regression_local_run4_iter2.log`
- 남은 일: perf finish → 커밋 후보 제시. 두 번째 clean-room은 하지 않았다. 해야 하면 사용자 결정에 따른다.
- **perf iter2 완료(04:35)**: 두 원장이 COMPLETE이고 back-edge는 1/2다.
  - 실험 1: 37.49배, CI [34.84, 40.04], 체크섬 7470b80b….
  - 실험 3: 3.75배, CI [3.44, 3.78], 체크섬 998d40c0….
  - regress는 OVERALL PASS다. 전원 구성표는 균형 조정으로 돌아왔다.
- 남은 일: 커밋 후보를 제시하고 사용자 지시를 기다린다.

### 두 번째 clean-room (2026-12-11 05:00 KST)
- 사용자 지시("검토 한 번 더")로 iter2를 검토했다: `B6_CLEANROOM_REVIEW_RUN4_ITER2.md`(Sonnet, 확인 결과 표 포함). 판정은 두 모듈 모두 CONCERNS다. iter2의 변경(F는 허용된 요청에서만 움직임) 자체는 맞다고 봤다.
- 재현으로 확인한 것:
  - 실험 3 AC-5: n이 float 정밀도를 넘으면 burst보다 커도 허용된다(2**53+1). run 1부터 있던 문제다.
  - 실험 1: 정규식 블록 경계 변이 M1·M2·M3이 suite에서 살아남는다(M2·M3은 probe도 통과).
  - 실험 3: 기본값 n=1 변이(K1)가 살아남는다.
  - loop_guard 반복 10/최대 5: 원장을 run 사이에 이어 쓴 탓이다.
- 고치지 않았다. 고치려면 각 원장의 마지막 back-edge(2/2)를 써야 하고 사용자 결정이 필요하다.

### run 4 반복 3 계획 (2026-12-11 05:05 KST, 사용자 지시 "back-edge로 고침")
- 두 원장에 `perf → research` back-edge를 건다(2/2, 마지막 예산).
- spec:
  - 실험 3 D-2: 수는 binary64 float로 바뀐 뒤 AC-1~AC-5가 비교된다. 예: 2**53+1은 burst 2**53과 같다. 코드는 바꾸지 않는다.
  - 실험 1: 바꿀 것이 없다(테스트 빈틈만).
- 테스트:
  - 실험 1: 블록 경계(각 초성의 첫 음절·끝 음절, 이웃 블록의 끝·첫 음절). 변이 M1·M2·M3이 잡혀야 한다.
  - 실험 3: KeyedLimiter 기본 n=1(K1), Fraction 시각이 정상 처리되는 경로(T1·T2), inf·nan을 담은 float 하위 클래스를 rate/burst/n/now에 넣으면 ValueError(T3·T4), AC-5 binary64.
- 로그와 스크립트 이름은 `*_iter3`로 한다. perf `TAG=local_run4_iter3`이고, 시작 전에 앱을 확인한다.

### run 4 반복 3 완료 (2026-12-11 05:11 KST, 미커밋) — 이 절이 최신이다
- 두 원장 COMPLETE(back-edge 2/2, 더는 못 건다).
  - 실험 1: 테스트 23개, mutant 20/20, 39.31배(CI 37.01–40.22).
  - 실험 3: 테스트 29개, mutant 23/20/3, 3.78배(CI 3.70–3.92).
  - 체크섬은 7470b80b…, 998d40c0…로 같다. 측정 중 OpenCode가 켜져 있었고, 전원 구성표는 균형 조정으로 돌아왔다.
- 반복 3에서 고친 것:
  - spec: 실험 3 D-2(binary64 비교), 실험 1 D-1(b)(블록 경계).
  - 테스트: 실험 1 블록 경계 1개, 실험 3 4개.
  - src는 바꾸지 않았다. 두 번째 검토에서 재현한 변이 7개가 모두 잡힌다.
- 반복 3 이후에는 clean-room 검토를 하지 않았다. loop_guard 반복 횟수가 누적되는 문제(10 > 5)는 도구 쪽 문제로 남겼다.
- 다음: 사용자에게 커밋 범위를 묻는다. 커밋·푸시는 지시가 있을 때만 한다.

### 커밋 (2026-12-11, 사용자 지시 "커밋해줘")
- `b8dca11`, 브랜치 `claude/three-repos-skill-build-sjgsjj`, 푸시하지 않았다.
- 범위: 실험 1·3 전체(같은 파일에 섞인 run 3 산출물 포함), tools의 run 3·run 4 스크립트, ab_interleaved/race_probe_keyed2, 검토서 3개, `.gitignore`.
- 커밋하지 않은 것: 실험 2, 저장소 루트의 SKILL.md·scripts·tests·.claude, sources 관련 tools(fetch_sources.py, sources_manifest.json, apply_c3_pins.py, c3_pinned_urls.json), run_exp2_build_run3_local.sh.
- 이 메모 갱신 자체는 커밋 뒤에 쓴 것이라 커밋되지 않았다.

### 스킬 개선 반영 (2026-12-11 06:10 KST, 사용자 지시 "스킬 개선에 반영", 미커밋)
- **sandbox-build-verify-loop**
  - `mutant_smoke.py --extended-operators`: 정수 상수 ±1 변이와 `not` 제거 변이를 추가했다. 결과에 `operators`, `mutation_sites_total`, `mutation_sites_pool`이 나온다.
  - `loop_guard.py new-run --reason`: 반복 횟수를 run마다 다시 센다. 테스트 잠금과 이미 통과한 검사는 그대로 유지한다. 상한을 넘긴 기록은 통과해도 경고를 낸다.
  - 테스트 18개 OK, SKILL.md에 기재했다.
- **perf-debug-engineering**
  - `bench_guard.py --interleave --min-speedup-ci X`: A/B를 교차로 실행하고, 짝지은 bootstrap으로 구한 속도 향상 CI 하한을 게이트로 쓴다.
  - 테스트 7개 OK, SKILL.md에 기재했다.
- **loop-engineering** (v1.1.0)
  - `scripts/regate.py`: 3단계 재게이트. 확장 변이로 모든 후보 자리를 시험하고, 선언하지 않은 생존 변이나 시간 초과가 있으면 FAIL이다.
  - `scripts/run_detached.py`: start/wait/status, DONE 파일, before/after 명령.
  - SKILL.md에 clean-room 절차, 새 run 시작 절차, 장기 실행 안내를 추가했다.
- **시험 결과**
  - 3회차 이전 테스트에서 확장 변이가 clean-room이 찾은 빈틈 7개 중 4개(M1·M2·K1·T3)를 자동으로 잡았다.
  - 최종 상태 regate: 실험 3은 PASS(35/35, 등가 3개). 실험 1은 FAIL이다. #31 `offset=0→-1`(L83)과 #38 `pos=0→-1`(L106)이 살아남았고, #41·#49는 시간 초과다. 등가인지 테스트 빈틈인지는 아직 판정하지 않았다. 원장 back-edge를 다 써서, 고치려면 새 run이 필요하다.
- **사본과 설치본**: 리포 사본(.claude/skills/...)과 `~/.claude/skills`를 같은 내용으로 맞췄다. 설치본 백업은 스크래치의 `installed_backup_2026-12-11/`에 있다. 세 리포 모두 커밋하지 않았다.

### 실험 1 run 5 (2026-12-11 06:30 KST, 사용자 지시 "run 5 진행해", 미커밋)
- 원장: run 4는 `.loop-engineering.run4/`에 보존하고, 새 원장을 열었다. 지금 COMPLETE이며 back-edge 0/2를 썼다. loop_guard에는 처음으로 `new-run`을 썼다.
- spec·src·테스트는 바꾸지 않았다.
  - 생존 변이 #31(`offset=0→-1`)과 #38(`pos=0→-1`)은 등가로 판정했다. 증명은 E-31·E-38이고, 2만 개 차분 비교에서 불일치가 0이었다.
  - 시간 초과 #41·#49는 감시 타이머가 잡는 변이다. 테스트마다 20초씩 걸리는 탓에 제한 시간을 넘었던 것이다.
  - 그래서 스킬의 `regate.py` 변이 실행에 `-f`를 넣었다(미커밋, 설치본에는 반영함).
- 게이트:
  - research(`gates_run5_local.log`): PASS
  - build·perf regate(`gates_run5_local.log`, `regression_local_run5.log`): OVERALL PASS. 확장 변이 45/45 중 43개를 잡았고 2개는 등가, 시간 초과는 0이다.
  - A/B: 41.54배, CI [37.44, 43.08]. 체크섬 7470b80b로 같다.
- A/B 첫 시도(`ab_p95_local_run5.log`)는 측정 전에 실패했다. 인터프리터 경로를 백슬래시 형태로 준 탓이다. 로그는 증거로 남겼다.
