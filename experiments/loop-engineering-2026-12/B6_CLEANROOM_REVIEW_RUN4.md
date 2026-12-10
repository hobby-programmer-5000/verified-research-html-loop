# Clean-room review, run 4

Scope: `01-hangul-chosung` and `03-token-bucket` as bundled, plus `diff_run4.patch`. Everything was run from the bundle (read-only) or from copies in `cleanroom_run4_work/`.
Interpreters: CPython 3.13 (main), plus 3.10, 3.14 and 3.13t for the suites. 3.12 was not run.

What I re-ran myself:
- Both suites on 3.13, 3.10, 3.14 and 3.13t: 20/20 OK each time.
- Both shipped probes on 3.13: `edge_probe_run4.py` gave `mismatches=0`. `parity_probe_run4.py` gave `checked=601441 mismatches=0`.
- My own differential fuzzers (4000 random corpora for module 1, about 300 limiter traces for module 3) and about 40 hand-made mutants.

What I could not run or check:
- The A/B benchmark itself. `bench/bench.py`, `bench/baseline_chosung.py` and the workload generators are not in the bundle. I only read the JSON.
- The gate tools: static gate, `loop_guard`, mutant smoke tool, leak scan. I only read their logs.
- `evidence_ledger.json` and the src-n sources.
- Whether the shipped src is byte-identical to what the gates ran. The `diff_fingerprint` values differ between the build-gate and perf-regate logs (different iterations). The mutant line numbers and test names match the bundled src.
- Python 3.12 (not run).

---

## Module 1: hangul-chosung

### Criteria vs tests

| Criterion | Pinned by | Judgement |
| :-- | :-- | :-- |
| AC-1 (11,172 syllables) | `test_ac1_choseong_all_11172_syllables`, `..._non_syllables_have_no_choseong` | Pinned. The oracle comes from NFD and NFKD, not from the module. U+ABFF, U+D7A4 and the jamo are checked as None. |
| AC-2 (19 letters, order) | `test_ac2_...` | Pinned. |
| AC-3 (ㄳ, ㅀ literal) | `test_ac3_...` and the differential tests (alphabet contains ㄳ) | Pinned. Only 2 letters are checked explicitly; the others are covered by the oracle. |
| AC-4 (U+1100..1112 in query) | `test_ac4_conjoining_...`, `test_ac4_range_upper_bound_u1113_is_literal`, `test_d1a_...`, the differential tests | Pinned on both bounds (U+1100 and U+1112 match, U+10FF and U+1113 are literal). I killed `0<offset`, `<=L_COUNT` and `<18`. |
| AC-5 (item NFC) | `test_ac5_nfd_haystack_is_normalized` | Pinned (mutant "no item NFC" is killed). |
| D-1(a) (q == t as written) | `test_d1a_standalone_conjoining_choseong_item_matches_itself` (blob and naive paths) | Pinned, including the asymmetry (query ㄱ does not match item U+1100). |
| D-1(b) | `test_d1_mixed...`, `test_d2_...` | Pinned. |
| D-2 | `test_d2_*` | Pinned (including "advance past each hit"). |
| D-3 (empty query) | `test_d3_empty_query_matches_all_in_order` | Partly pinned. An empty haystack is not tested (see the mutant gap below). |
| D-4 (literal, metacharacters, U+1113) | `test_d4_*`, differential with metacharacters | Pinned. |
| D-5 (query NFC) | `test_d5_query_is_nfc_normalized` | Pinned (mutant "no query NFC" is killed). |
| P-2 | not a unit test; the A/B checksum parity | See P-1 below. |

### Confirmed violations

None.
- I wrote an independent oracle: lead consonant via NFD, query-side AC-4, D-1(a), NFC on both sides.
- It covers the boundary code points of all 19 syllable blocks (lo-1, lo, lo+587, lo+588), U+10FE..U+1114, U+3130..U+3150, U+D7A3/U+D7A4, NFD pieces, `\n \r \x00 - ] ^ \\ . * [ ( ) { } | $`, an astral emoji, and a lone surrogate.
- 4000 corpora x 5 queries gave 0 mismatches on 3.13, 3.10, 3.14 and 3.13t.
- AC-1 exhaustive: 0 differences.
- Long inputs: a 20,000-character query against a 50,000-character item ran in 0.67 s and gave no error.
- Spot checks:
  - `ChosungIndex(["ᄀ"]).search("ᄀ") == [0]`
  - `ChosungIndex(["ㄱ"]).search("ᄀ") == [0]`
  - `ChosungIndex(["ᄀ"]).search("ㄱ") == []`, as D-1 now states.

### Doubts (spec quality)

1. AC-4 says a conjoining choseong in the query is "treated with the same meaning" as the compatibility letter. D-1(a) now makes it a strict superset. Query `ᄀ` matches U+1100 items and query `ㄱ` does not. The D-1 note states this, but AC-4's wording ("same meaning") and D-1 still read as conflicting. AC-4 should say "also matches".
2. D-1(a) says "as written". D-5 NFC-normalizes the query first. A query such as `ᄀ`+`ᅡ` becomes the syllable 가 and no longer contains a "written" U+1100. Not contradictory, but the order (NFC, then as written) is not spelled out. The test `test_d5` covers it only via a pure syllable.
3. D-4's metacharacter list omits `-`. `-` is the one extra metacharacter inside a character class. The code and the differential tests handle it, but the list is not exhaustive.
4. The spec text carries process history ("run 4 made this explicit", "B-6 ... reproduced"). That is not testable content and will go stale.
5. P-1 has no workload definition in the spec; "100,000 names" has no length/character distribution. It lives only in the missing bench script.

### Mutants (hand-applied, run-4 code first)

20 single-point mutants against the full suite:

| # | Mutant | Result |
| :-- | :-- | :-- |
| 0 | `own = re.escape(q)` always (drop the `letter != q` guard) | SURVIVED, equivalent: the class just lists the same character twice. |
| 1 | `own = ""` always | killed |
| 2 | drop `letter == t` in `_char_matches` | killed (d1a naive path) |
| 3 | drop `q == t` in `_char_matches` | killed |
| 4 | `0 <= offset <= L_COUNT` | killed (U+1113) |
| 5 | `0 < offset` | killed |
| 6 | `offset < 18` | killed |
| 7 | `0 < index` | killed |
| 8 | `index <= S_COUNT` | killed |
| 9 | always use the blob path | killed |
| 10 | always use the naive path | SURVIVED, functionally equivalent: only slower. P-1 is the only guard. |
| 11 | no query NFC | killed |
| 12 | no item NFC | killed |
| 13 | `pos = m.end()` | killed |
| 14 | `bisect_left` | killed |
| 15 | `i + 1 > n` | killed |
| 16 | `_SEP = "\x00"` | SURVIVED, equivalent: any character no query char can match works (queries containing it take the naive path). |
| 17 | delete the empty-query shortcut | SURVIVED. REAL GAP, small: `ChosungIndex([]).search("")` then returns `[-1]` instead of `[]`. For a non-empty haystack the result is the same. No test searches the empty index. |
| 18 | no `re.escape` on literals | killed |
| 19 | block width `N_COUNT-1` | killed |

Notes on the gate's own mutant run (20/20 killed, 0 declared equivalent):
- The line numbers match the bundled src.
- The tool does not generate mutants for chained comparisons (lines 30 and 38, the `0 <= x < N` bounds) or for `not in` (line 98). I covered them by hand (#4 through #9), so the 100% kill rate overstates coverage of the boundary code. Not a test gap, but a harness blind spot.

### P-1

`ab_p95_local_run4.json`:
- Order `ABBAABBAABBAAB`, 7 runs per side.
- A median 289.762 ms, B median 6.71 ms, speedup median 43.18.
- Speedup CI95 [40.473, 46.264]; the lower bound is >= 2.0.
- `checksum_parity: true`; a single checksum is reported, so I cannot see the A side and B side separately.
- Cross-check: the CI lower bound is about A/B_p75 (`284.231/7.043` is 40.4). Even the crudest bound, min(A)/max(B) = 282.647/7.663 = 36.9, is far above 2.0. P-1 is supported with a wide margin.
- Not checkable: what the bench measures (100,000 names, which queries, p95 over what), whether `--warmup-ms 500` and `cpu_pinned: null` are fair, and the CI method. The bench scripts are not in the bundle.

### Diff

- No test removed or weakened. In `test_chosung.py` only two oracle lines were added, both by spec: the AC-4 match with the compat letter, and NFC on the query (D-5). Five tests were added.
- Every changed expectation has a spec reason: D-1(a), D-4 and D-5 text added in run 4.
- Src change is small and consistent with D-1(a): the AC-4 mapping moved from `search()` into the per-character matchers.

### Verdict module 1: PASS

No violations found. Small test gap: empty haystack with empty query (mutant 17).

---

## Module 3: token-bucket

### Criteria vs tests

| Criterion | Pinned by | Judgement |
| :-- | :-- | :-- |
| AC-1 | `test_ac1_...` (3 parameter sets) | Pinned. |
| AC-2 | `test_ac2_refill_is_capped_linear`, oracle differential, the invariant test | Pinned. |
| AC-3 | `test_ac3_differential_vs_oracle`, `test_ac3_refusal_changes_no_state` (TokenBucket only) | Pinned for TokenBucket. For KeyedLimiter, "failure changes no state" is not pinned and, as implemented, not true (see D-3 below). |
| AC-4 | `test_ac4_conformance_property` | Pinned only on effective time with span >= 0 (see doubt 2). |
| AC-5 | `test_ac5_...` | Pinned. |
| D-1 | `test_d1_clock_used_when_now_omitted`, other tests use the API | Pinned for TokenBucket. The `now=None` path of KeyedLimiter is only used with a frozen FakeClock. |
| D-2 | `test_d2_invalid_arguments`, `..._time_values...`, `..._numbers_too_large...` | Pinned broadly. The new test covers 12 call sites x 4 values, and checks that rejected calls change nothing, F included, but only for the overflow and nan cases, not for key errors. |
| D-3 | `test_d3_clock_backwards_no_double_credit`, `test_d3_keyed_limiter_time_is_limiter_wide_and_monotonic`, `test_d3_keyed_matches_oracle_on_effective_time` | Pinned for monotone F and for decisions. Negative time values are not pinned (mutant F-init = 0 survives). |
| D-4 | `test_d4_thread_safety_conformance`, `test_d4_keyed_concurrent_acquire_and_evict_never_exceed_burst` | Pinned (the "evict without lock" mutant is killed). I also ran 8 threads on one key plus a concurrent evictor, 5 x 0.4 s: granted never exceeded burst + rate*elapsed (worst margin -2). |
| D-5 | `test_d5_eviction_is_unobservable`, `..._with_backward_times`, `test_d5_recent_bucket_not_evicted` | Unobservability is pinned. "Drops exactly the buckets full at min(now, F)" is NOT pinned in both directions (two mutants survive). |
| P-2 | parity probe | See diff and doubts. |

### Confirmed violations

**V1. A failed `try_acquire` (unhashable key) advances the limiter time F. Regression introduced in run 4.**

Minimal repro (3.13, `src/token_bucket.py`):
```python
L = KeyedLimiter(1.0, 10, clock=lambda: 0.0); ctrl = KeyedLimiter(1.0, 10, clock=lambda: 0.0)
for x in (L, ctrl): x.try_acquire("a", 10, now=0.0)
try: L.try_acquire([], 1, now=100.0)      # TypeError: unhashable type: 'list'
except TypeError: pass
L.try_acquire("a", 10, now=5.0)           # actual: True   (decided at F=100)
ctrl.try_acquire("a", 10, now=5.0)        # expected: False (only 5 tokens at t=5)
```
- Cause: `self._time = now` runs before `self._buckets.get(key)`, which raises for an unhashable key (or a key whose `__hash__` or `__eq__` raises).
- The baseline (`bench/baseline_run2_token_bucket.py`) gives False/False for the same sequence.
- Spec basis: D-3 defines F as the latest time "any `try_acquire` call has used", and a call that raised did not decide anything. The repo's own convention is "rejected calls changed nothing" (D-2 tests). It is not covered by any AC-n, so I classify it as a D-3/D-2 violation of low severity (needs a caller bug to trigger). Fix: do the dict lookup (or `hash(key)`) before touching F, or move F's update after the lookup.
- Neither the tests nor the parity probe exercise a raising key, so it is invisible to every gate.

No other violation found. I also checked:
- A model-based fuzz of about 300 traces x 600 steps. The model had effective time max(now, F), applied to refused calls too, no eviction, and random `evict_idle` calls at times before, equal to and after F. Decisions: 0 mismatches. Evicted key set versus "exactly the buckets full at min(now, F)": 0 mismatches over about 38,600 evictions.
- Signed zeros, times of +-1e308, rate 1e300, int subclasses (accepted), Decimal (TypeError), `n = 5e-324` (accepted).
- Concurrency, as described above.

### Doubts (spec quality, items from this round's diff)

1. **AC-3 vs D-3 (contradiction).** AC-3: "failure changes no state". D-3 says F moves on every `try_acquire`, including refused ones and `n > burst`. Repro: `L = KeyedLimiter(1,10)`; `a` takes 10 at t=0; `try_acquire("b", 100, now=1000)` is refused (AC-5) but F=1000 and a bucket for "b" is created (len 2); then `try_acquire("a", 10, now=1)` is granted (effective time 1000). A bucket-per-key reading of AC-3 would refuse it. The implementation follows D-3 literally, so I do not count it as a code violation, but one request that is refused anyway can refill every key. The spec should say that F is exempt from AC-3, and say whether creating a bucket on a refused request is intended (it was already so in the baseline).
2. **AC-4 vs backward times on `TokenBucket`.** D-3's effective-time clause (AC-2 to AC-4 hold on effective time) is written only for KeyedLimiter. For `TokenBucket`, literal AC-4 fails: `TokenBucket(1.0, 10)`, `try_acquire(5, now=10)` and `try_acquire(5, now=5)` are both granted, so 10 <= 10 + 1*(5-10) = 5 is false. The test avoids this by using running-max time and skipping span < 0. The effective time of a `TokenBucket` (its own `_last`) should be stated in D-3.
3. **D-5 last sentence is false in floating point.** "A bucket idle for >= burst/rate before min(now, F) is always full." Counterexample: rate = 1.3312148809680089, burst = 6.499846975600415, take the whole burst at t=0, then at t = burst/rate: tokens = 6.4998469756004145 < burst, so the bucket is not evicted (`evict_idle` returns 0, len stays 2). Eviction itself is correct (it judges real tokens), and 9,079 of 200,000 random pairs show it. The sentence is untestable as stated; weaken it to "idle for long enough".
4. **D-2 overflow rule has no underflow counterpart.** `Fraction(1, 10**400)` as `n` is positive and finite but raises `ValueError` ("got 0.0"). A rate or burst of that size is the same. Probably fine, but the "finite and > 0" wording and the "never OverflowError" clause leave it open.
5. **D-5 consequence in the spec: eviction cannot free anything newer than F.** With the default clock, `evict_idle()` judges at min(clock, F); once traffic stops, buckets used in the last burst/rate before F are kept until the next request. Intended (documented), but memory is no longer reclaimed "by idleness" alone.
6. **P-2 text ("identical to before (SHA-256)") no longer holds literally.** The parity probe feeds the baseline the effective time it computes itself (its own copy of F, via `keyed_time_raised_to_F` and `evict_at_F`) and maps baseline `OverflowError` to `ValueError`. So P-2 is now "identical modulo the run-4 semantic changes", and the oracle for those changes is the probe's own copy of the same rule. The probe cannot catch a misreading of D-3 that it shares with the implementation (e.g. V1, which it misses).
7. D-3's "latest time any `try_acquire` call has used" does not say whether a call that raised counts (V1).

### Mutants (hand-applied)

22 single-point mutants against the full suite; the 4 that survived:

| # | Mutant | Result |
| :-- | :-- | :-- |
| 3 | `at = self._time` (judge fullness at F even when `now < F`) | SURVIVED. REAL GAP. Violates D-5 "exactly the buckets full at min(now, F)" (it evicts more and returns a larger count), while staying unobservable for decisions. Every eviction test either compares decisions only or uses `now >= F`. A test asserting `evict_idle(now=<F)` count/len would kill it. |
| 6 | `self._time = 0.0` initially instead of `-inf` | SURVIVED. REAL GAP. First requests at negative times are clamped to 0, so a limiter fed negative times (any clock with an arbitrary origin) skips refill. The tests start their traces at t >= 0 (the oracle test drifts to negative only after the first call, and never discriminates). A test with all-negative times kills it. |
| 9 | `_trusted(..., self._time, ...)` instead of `now` | SURVIVED, equivalent: after the if/else, `now == self._time` always. |
| 10 | drop `n <= burst and` in the keyed path | SURVIVED, equivalent: `tokens = min(burst, ...)` is never above burst, so `tokens >= n` already implies `n <= burst`. |
| 19 | evict condition `>= burst` weakened to `>= burst*0.9999999` | SURVIVED. REAL GAP, boundary: a bucket just below full gets evicted early and, if `n` is near `burst`, gives a wrong grant later. The `>=`->`>` mutant is killed, but the lower boundary is not pinned. A test with tokens = burst - 1e-9 and n = burst kills it. |
| 20 | reject rate or burst >= 1e308 | SURVIVED, arbitrary; the spec has no upper bound, not a gap. |

Killed (relevant to this round): F never advances (2 variants), no clamp, evict at `now`, evict at `max`, drop `_last` update, drop cap, evict moves F, evict without lock, 4 overflow-handler variants, evict ignores refill, evict without `_time(now)`.

The gate's declared-equivalent mutants (3 of 23; 20 killed):
- #5 `_tokens_at` `<=`->`<`: equivalent, since `now == last` adds `0.0` (or `-0.0`) and `0 <= tokens <= burst` with tokens never `-0.0` (the invariant test checks this).
- #11 `now > last`->`>=`: equivalent, since a stored equal value differs only in the sign of zero and `_last` is read only in comparisons and `now - last`.
- #14 `now < F`->`<=`: equivalent for the same reason.
- I agree with all three. I also checked the signed-zero paths: `-0.0 - 0.0` times a positive finite rate gives `-0.0`, and `tokens + (-0.0)` leaves `tokens` unchanged when tokens is `+0.0`.
- Mutant-tool blind spots: `min()` / `max()` calls, plain assignments and `except` bodies are not mutated. I covered them by hand (#1 to #8, #13 to #19 above).

### P-1

`ab_acquire_local_run4.json`:
- Metric `s_median`, 7 runs per side, order `ABBAABBAABBAAB`.
- A median 4.3241 s, B median 1.1744 s, speedup median 3.682.
- Reported CI95 [3.472, 3.721]; the lower bound is >= 2.0.
- `checksum_parity: true`.
- The reported CI is not a plain order-statistic CI (the upper end equals A_median / 1.1662, a middle B value), and I could not reproduce the method. A conservative bound (A_p25 / B_p75 = 3.137; min(A)/max(B) = 2.94) is still above 2.0, so the target holds regardless.
- Not checkable: the workload (100,000 keys x 1,000,000 acquires), `--repeats 3`, and whether the checksum covers decisions with backward `now` values. The checksum is a single value for both sides.
- The B side includes the F bookkeeping added this round, and still has a 3.7x margin.

### Diff

- Removed test lines: 4, all in `test_d5_recent_bucket_not_evicted`. The old final assertions (eviction at t=10 empties the bucket) contradict the new D-5, which the user decided on 2026-12-11. The replacement still asserts positive eviction (after `other` at t=10, `evict_idle(10)` drops exactly `hot`). That is a legitimate change with a spec reason, not a weakening.
- Added: 4 tests (`d2_numbers_too_large`, `d3_keyed...` x2, `d5_eviction_...backward_times`) and 2 probes. The earlier-style tests are intact.
- Spec change for D-5 replaces "idle >= burst/rate" with "full at min(now, F)". That shrinks what `evict_idle` can free (doubt 5), by the user's decision.
- The code simplification in `KeyedLimiter.try_acquire` (always `bucket._last = now`, no `now <= last` branch) rests on `now >= F >= bucket._last`; I found no sequence that breaks it, except via V1, which does not break the invariant, only F's meaning.

### Verdict module 3: CONCERNS

- One confirmed low-severity violation (V1).
- Two spec contradictions or ambiguities (AC-3 vs D-3, AC-4 on TokenBucket).
- Three real mutation gaps in code changed this round (mutants 3, 6, 19).

---

## Logs

- Both gate logs: 20/20 tests OK, static gates PASS, probes mismatch 0, leak scan 0, cross-version runs OK on 3.10, 3.12, 3.14 and 3.13t. I reproduced 3.10, 3.13, 3.14 and 3.13t myself; 3.12 not run.
- Mutant counts: module 1 reports 20/20 killed. Module 3 reports 23 tested, 20 killed, 3 declared equivalent, with kill rate 100%. Consistent with the bundled src line numbers. I confirm the 3 equivalents; the tool's counts are right but it does not mutate chained compares, `not in`, `min/max` calls or assignments (see above).
- Build gate versus perf re-gate: identical except the iteration number, `diff_fingerprint`, the wording of one equivalent-mutant note and `ab_exit=0`. The fingerprint changes mean the tree changed between the two runs. I cannot tell whether src or only docs changed.
- `loop_guard` for module 3 reports `behavioral_signature` as new (`e050c0461678`), consistent with run-4 semantic changes.

## Summary

| Module | Confirmed violations | Spec problems | Test gaps (real) | P-1 | Verdict |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 01 hangul-chosung | 0 | AC-4 "same meaning" vs D-1(a) superset; D-4 list omits `-`; process notes inside spec | empty index + empty query (mutant 17) | CI lower 40.5 >= 2.0, parity true (bench not in bundle) | PASS |
| 03 token-bucket | V1: raising call (unhashable key) advances F | AC-3 vs D-3 (refused calls move F and create buckets); AC-4 on TokenBucket with backward times; D-5 float claim; P-2 now relative to the probe's own F; underflow of `n` | evict at F instead of min(now, F); F init 0 (negative times); eviction threshold tolerance | CI lower 3.47 >= 2.0, parity true (bench not in bundle) | CONCERNS |

---

## Orchestrator check of this review (2026-12-11, same machine, CPython 3.13.15)

Reviewer: fresh-context subagent on Claude Sonnet. Its only inputs were spec.md, src, tests, this round's diff (`diff_run4.patch`), the two run-4 probes, the run-2 baseline, and the raw build/perf gate logs and A/B JSON (bundle outside the repo). The drafting model is Claude Opus, so `judge_family_overlap` stays true.

| Finding | Re-run by the orchestrator | Verdict |
| :-- | :-- | :-- |
| 03 V1: a call that raises (unhashable key) has already advanced F | grant "a" 10 at t=0; `try_acquire([], 1, now=100)` → TypeError; then `try_acquire("a", 10, now=5)` → True, control limiter → False | Confirmed defect introduced in run 4 (F is updated before the dict lookup) |
| 03 AC-3 vs D-3: a refused request moves F and stores a new bucket | grant "a" 10 at t=0; `try_acquire("b", 11, now=1000)` → False, `len` 2; then `try_acquire("a", 10, now=1)` → True | Confirmed: AC-3 ("failure changes no state") and D-3 as written in run 4 contradict each other |
| 03 D-5 last sentence ("idle ≥ burst/rate ⇒ full") is false in floating point | rate 1.3312148809680089, burst 6.499846975600415: tokens at t = burst/rate = 6.4998469756004145 < burst | Confirmed: spec wording error (the code judges real tokens, which is correct) |
| 03 test gaps: evict at F instead of min(now, F); F initialised to 0; eviction threshold tolerance | Not re-run | Recorded as test gaps |
| 01 test gap: empty index + empty query (mutant deleting the shortcut) | Not re-run | Recorded as a test gap |
| "bundled src may differ from what the gates ran" (diff_fingerprint differs) | `cmp`: src of both experiments is byte-identical in the repo, the perf work copy and the review bundle | Rejected: the fingerprint covers the whole tree (logs written between the two gate runs) |

Not fixed in run 4 yet: every finding above. Fixing V1 and the AC-3/D-3 contradiction needs a user decision on the semantics, and a back-edge in this run's ledger (budget 0/2 used).
