# 네트워크 인계: 상태 (2026-12-09 갱신)

처음 작성할 때는 이 컨테이너에서 unicode.org, doi.org, dl.acm.org, api.crossref.org, rfc-editor.org, datatracker.ietf.org, github.com(웹)에 접속할 수 없었습니다.
그 뒤 사용자가 환경의 네트워크 설정을 "전체"로 바꿨습니다. 그래서 아래 H-1부터 H-4까지와 `--check-live`는 다른 환경으로 넘기지 않고 **이 세션에서 처리했습니다**.

## 1. 원문 확인 (모두 해결)

| # | 실험 | 대상 | 처리 결과 |
| :-- | :-- | :-- | :-- |
| H-1 | 1 한글 초성 | Unicode Standard 3.12 본문 | Unicode 18.0.0 core spec ch.3을 src-5로 원장에 추가했습니다(본문 HTML과 태그를 제거한 사본, "LIndex = SIndex div NCount"와 SBase…SCount 상수 문구를 verbatim 인용). 실험 1은 perf→research back-edge 뒤 research·build·perf를 모두 다시 통과했습니다. |
| H-2 | 2 P² | Jain & Chlamtac (1985) 본문 | dl.acm.org는 403을 돌려주므로, 1저자 사이트의 스캔 PDF(www.cse.wustl.edu/~jain/papers/ftp/psqr.pdf)를 읽었습니다. Box 1(p.1079)은 OCR 결과를 페이지 이미지와 직접 대조했습니다. src-4를 metadata-only에서 본문 인용으로 올렸고, AC-1·AC-3·AC-4 근거에 추가했습니다. 논문은 목표 위치를 증분 누적("To reduce CPU overhead")하고 보정 순서는 항상 2→4라서, 둘 다 빌드가 따르는 src-2와의 충돌로 공개했습니다. |
| H-3 | 2 P² | A. Akinshin 블로그 글 3개 | 반올림 문제(src-8), 초기화 전략(src-9), 보정 순서(src-10)를 추가했습니다. AC-7은 PARTIALLY_SUPPORTED에서 ENTAILED(src-2의 동작으로서)로 바꿨습니다. 로컬 probe src-11에서는 고전 초기화에서도 p<0.5이면 보정 순서가 추정값을 바꿨습니다(18,000개 중 12,050개). 글은 적응형 초기화만 근거로 들기 때문에 이 차이도 공개했습니다. 어느 순서가 더 정확한지는 판단하지 않았습니다. |
| H-4 | 3 토큰 버킷 | RFC 2697, RFC 2698 | 둘 다 src-8, src-9(Tier 1)로 원장에 추가하고 AC-1~AC-3 근거에 넣었습니다. RFC는 토큰을 정수 단위로 채우는데 이 구현은 연속값으로 채운다는 차이는 공개했습니다. 색상 표시 규칙은 여전히 범위 밖입니다. |

## 2. 링크·DOI 실시간 검사 (`--check-live`): 세 실험 모두 실행

| 실험 | 결과 |
| :-- | :-- |
| 1 | Gate A PASS. 경고: github.com blob 3개 403, unicode.org URL 하나가 status 0 |
| 2 | Gate A PASS (URL 7개, DOI 1개 확인). 경고: github.com blob 3개 403 |
| 3 | Gate A PASS (URL 6개, DOI 2개 확인). 경고: github.com blob 3개 403 |

## 3. 이 환경에서도 남는 것

- **github.com/…/blob/… 웹 페이지**: 사이트 쪽에서 이 클라이언트에 403을 돌려줍니다(프록시 문제 아님). 내용은 같은 경로의 raw 사본 SHA-256으로 고정돼 있습니다(원장 `sha256`, `local_copy`). 브라우저에서 열리는지 한 번 확인하면 끝입니다.
- **dl.acm.org**: 403. 논문 본문은 저자 사이트 사본으로 대신했습니다. 출판사 판과 스캔본이 같은지는 확인하지 않았습니다.
- **web.archive.org**: 연결 시간이 초과돼서, Gate A의 Wayback 링크 부패 분류는 404/410 URL이 없어 실행되지 않았습니다.
- **unicode.org**: 끝 슬래시 없는 URL은 301로 평문 http로 넘어가고, 프록시가 이것을 처리하지 못합니다. 원장에는 슬래시를 붙인 URL을 기록했습니다.
- 성능 목표 P-1(실험 1: p95 ≤ 20 ms, 실험 2·3: 100만 건 ≤ 1.0 s)은 사용자가 정한 가정입니다. 측정은 이 컨테이너(4 CPU, CPython 3.13) 한 곳에서만 했습니다.

## 4. 원장 규칙

새 근거를 추가하면 그 실험의 research 단계가 바뀝니다. `loop_state.py backedge --from <stage> --to research --reason "..."`로 다시 열고, 이후 단계를 순서대로 다시 통과시켜야 합니다(시작 이전 근거는 exit 24로 거부됨). 세 실험 모두 back-edge 예산 2개 중 1개를 썼습니다.
