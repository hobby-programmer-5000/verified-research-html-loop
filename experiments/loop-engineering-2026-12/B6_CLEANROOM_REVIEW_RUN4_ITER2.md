# Clean-room review, run 4 iteration 2

Scope: `01-hangul-chosung` and `03-token-bucket` in this bundle, final state (iteration 1 + iteration 2 patches applied).
Method: read spec, src, tests, logs, probes; ran suites on 3.13, 3.10, 3.14, 3.13t; wrote my own differential fuzzers
(oracles written from the spec, not from src); generated about 240 automatic AST mutants (compare/arith/bool/const/min-max/statement deletion)
plus about 25 hand mutants in scratch copies. The bundle itself was not modified. Scratch: `.../cleanroom_run4_iter2_work/`.

Not runnable / not checkable from the bundle: the static-gate tool, `bench/bench.py` and `bench/baseline_chosung.py` (absent), `evidence_ledger.json`,
`loop/02-build/verification.md` (cited by the equivalent-mutant notes), and the "user decision" statements in the specs. I could not re-run the exact A/B protocol
(I ran my own benchmark for token bucket only, see P-1).

---------------------------------------------------------------------

## Module 1: 01-hangul-chosung

### Criteria vs tests

| Criterion | Pinned by | Judgement |
| :-- | :-- | :-- |
| AC-1 11,172 syllables -> choseong | `test_ac1_choseong_all_11172_syllables`, `..._non_syllables_have_no_choseong` (U+ABFF, U+D7A4, jamo) | Pinned (function `choseong`). **Not** pinned for the search path: the regex class `[letter + syllable block]` is not checked at its block boundaries (see mutants M1-M3). |
| AC-2 19 letters in order | `test_ac2_...` | Pinned |
| AC-3 other compat jamo literal | `test_ac3_...` (only U+3133, U+3140) | Pinned for 2 of 30 letters; impl uses a 19-element set, so fine |
| AC-4 conjoining in query, upper bound | `test_ac4_conjoining...`, `test_ac4_range_upper_bound_u1113...` | Pinned (U+10FF, U+1113 literal; U+1112 maps) |
| AC-5 NFD haystack | `test_ac5_...` | Pinned |
| D-1(a)/(b) | `test_d1a_...` (both paths), `test_d1_mixed...` | Pinned |
| D-2 substring, multi hit | `test_d2_*` | Pinned |
| D-3 empty query / empty index | `test_d3_empty_query...`, `test_d3_empty_index...` (iter 2) | Pinned |
| D-4 case, metachar incl. `-` | `test_d4_*`, `test_d4_hyphen_is_literal` (iter 2) | Pinned |
| D-5 query NFC | `test_d5_query_is_nfc_normalized` | Pinned |
| P-2 hash equality | not a unit test (A/B JSON checksum) | see P-1 |

### Confirmed violations

None. My independent differential (30,000 random cases over an alphabet with U+AC00/U+D7A3/U+D7A4/U+ABFF, U+1100/1112/1113, NFD pieces, combining marks,
`\n \r \x00`, regex metacharacters, astral chars, lone surrogate, NFC-composing pairs; both search paths) found 0 mismatches against a spec-derived oracle.

### Doubts / spec quality

- D-1(a) says the query char is compared "as written", D-5 says the query is NFC-normalised first. A query `"가"` is composed to `가` before D-1(a) applies, so "as written" means "as written after NFC". The implementation does that; the spec text does not say so. Minor ambiguity.
- `choseong()` raises ValueError for len != 1. Not in spec, not tested (survivor on line 28 below).
- P-1 references `bench/baseline_chosung.py`, `evidence_ledger.json` which are not in the bundle; "src-n" labels cannot be checked.
- AC-3 test covers 2 of the 30 non-choseong compat letters. Fine for this implementation, thin as a spec test.

### Mutants (final src; full suite as kill criterion)

Real test gaps, survive the whole suite:

| ID | Mutation (src line 56) | Effect | Verdict |
| :-- | :-- | :-- | :-- |
| M1 | `chr(lo + N_COUNT - 1)` -> `chr(lo + N_COUNT - 2)` (auto mutant "const line 56") | the last syllable of every block (e.g. U+AE4B) no longer matches its choseong: 19 syllables; `ChosungIndex(["깋"]).search("ㄱ") == []` | **Real gap.** `edge_probe_run4.py` catches it (12 mismatches), the unittest suite does not. |
| M2 | `chr(lo + N_COUNT - 1)` -> `chr(lo + N_COUNT)` | query ㄱ also matches the first syllable of the next block (U+AE4C, ㄲ) | **Real gap**, not caught by suite or by the edge probe |
| M3 | `{chr(lo)}-` -> `{chr(lo - 1)}-` | query ㄲ also matches the last syllable of the previous block (U+AE4B, ㄱ) | **Real gap** |

AC-1's exhaustive loop pins `choseong()` only; the regex path computes its own range, and the random differentials use strides of 97/131/389 that rarely hit block ends.
Suggested pin: for all 11,172 syllables, `ChosungIndex([s]).search(choseong_letter)` matches and the other 18 letters do not.

Equivalent / not spec-relevant survivors (auto mutants, all checked by hand):

| Line | Mutation | Why equivalent or out of scope |
| :-- | :-- | :-- |
| 28 | `raise ValueError` in `choseong` deleted | behaviour not in the spec |
| 32 | `return None` -> `pass` | same result |
| 79 | `raise TypeError` for non-str item deleted | `unicodedata.normalize` raises TypeError anyway (message differs) |
| 94 | same for query | same |
| 99 | `return self._search_blob(q)` deleted | falls through to the naive path, same results, only slower (perf, P-1) |
| `_SEP` | `"\n"` -> `"\x00"` | same results on all inputs |

### Logs

- Build gate and perf re-gate logs: both show 22/22 tests, edge probe `mismatches=0`, 20/20 mutants killed, 0 declared equivalent, 3.10/3.12/3.14/3.13t OK.
  Test names in the loop_guard record match the current test file (22). I re-ran the suite on 3.13, 3.10, 3.14, 3.13t: all OK. I re-ran the edge probe: `trials=3000 mismatches=0`.
- The 20-mutant smoke test is a sample: it did not include the block-boundary mutants M1-M3 or the `0 <= x < N` range-check mutants. "100% kill rate" is a statement about that sample, not about the module.
- loop_guard record says `iteration: 9/10` with `max_iterations: 5` and still `VERIFIED_PASS`. The counter is evidently not the bound it claims to be.
- `diff_fingerprint` differs between the build log and the perf re-gate log (df7be... vs 3cfcf...) although tests/mutant counts are identical. I cannot tell from the bundle whether the source changed between gates or the fingerprint is relative to the previous iteration.

### P-1

`ab_p95_local_run4_iter2.json`: 7 runs per side, order ABBAABBAABBAAB, `speedup_ci95 = [34.839, 40.042]`, lower bound >= 2.0, `min_speedup_met: true`, `checksum_parity: true`
(one checksum recorded, not one per side, so parity cannot be re-derived). Even the worst pairing (A min 233.07 / B max 6.97) is 33x. Condition met with huge margin.
`cpu_pinned: null`. Not independently re-run (bench scripts absent). The CI bounds correspond to order statistics of the per-run values, not a bootstrap; irrelevant at this margin.

### Diffs

Iteration 1 replaced the AC-4 mapping step (per-char map before matching) by "map inside matcher" (spec reason: D-1(a)); no test removed. Iteration 2 only added two tests and spec text (empty index, `-`); no expectation changed.
No test weakened.

### Verdict: CONCERNS

No spec violation found; the gate is satisfied; but three boundary mutants in the regex block range survive the unit suite (M1-M3).

---------------------------------------------------------------------

## Module 3: 03-token-bucket

### Criteria vs tests

| Criterion | Pinned by | Judgement |
| :-- | :-- | :-- |
| AC-1 new bucket full | `test_ac1_new_bucket_is_full` | Pinned (TokenBucket); keyed path indirectly |
| AC-2 capped linear refill | `test_ac2_refill_is_capped_linear`, oracle diffs, invariant test | Pinned |
| AC-3 success/failure semantics | `test_ac3_differential_vs_oracle`, `test_ac3_refusal_changes_no_state`, `test_ac3_keyed_refused_or_raising_call_changes_no_state` (iter 2) | Pinned. Refusal-moves-F, refused-stores-bucket, raising-call-moves-F, ignore-F, evict-at-now mutants: all killed. |
| AC-4 window bound | `test_ac4_conformance_property` (1e-9 relative slack) | Pinned for TokenBucket on effective time; keyed only via oracle diffs |
| AC-5 n > burst refused | `test_ac5_...` | Pinned (float-representable values only, see V1) |
| D-1 API, defaults | `test_d1_clock_used_when_now_omitted` (TokenBucket) | **Keyed default `n=1` not pinned** (K1) |
| D-2 types / finite / overflow / underflow | `test_d2_*` (4 tests) | Pinned for the int/float fast path; **general (non int/float Real) path not pinned** (T1-T4) |
| D-3 TokenBucket | `test_d3_clock_backwards_no_double_credit` | Pinned |
| D-3 Keyed (F, grant-only) | `test_d3_keyed_*`, `test_ac3_keyed_*`, oracle test | Pinned |
| D-4 atomicity | `test_d4_thread_safety_conformance`, keyed concurrent + evict | Pinned (statistical; passes on 3.10/3.13t) |
| D-5 eviction | `test_d5_*` (6 tests) | Pinned: judged at min(now,F), exact threshold, unobservable |
| P-2 | parity probe | see Doubts |

### Confirmed violations

**V1 (low, float semantics vs AC-5/AC-3 as worded).** `n` and `burst` are compared after float conversion, so a request strictly larger than burst can be granted:

    b = TokenBucket(1, 2**53, clock=lambda: 0.0)
    b.try_acquire(2**53 + 1, now=0.0)        # actual True; AC-5 expects False (n > burst)
    KeyedLimiter(1, 1, clock=lambda: 0.0).try_acquire("a", Fraction(10**20+1, 10**20), now=0.0)   # actual True; expected False

The spec says time is float seconds but never says n/burst compare as floats; D-2 explicitly converts reals to float. Likely a spec gap rather than a code bug, but as written AC-5 is violated.

No other violation found. Specifically checked and clean:
- 3,000 fuzz sequences of KeyedLimiter with and without random `evict_idle` (rate/burst including 1.3312148809680089/6.4998, 5e-324, 1e300; times negative, 1e15, -1e300, Fractions; unhashable key `[1]`, None, tuple keys; n at burst*(1+-1e-7)): decisions and exceptions identical, 0 mismatches.
- Provided parity probe re-run: `checked=601443 mismatches=0` (same numbers as the log).
- Signed zeros, time going backwards across keys, refused requests, unhashable key, `now` = inf/nan/bool/str, float subclasses with inf/nan for rate, n, now, clock: all ValueError/TypeError as specified.

### Doubts / spec quality

- D-2 "non-numbers raise TypeError": `Decimal(1)` is a number but not `numbers.Real`, so it raises TypeError. Ambiguous wording.
- P-2 ("decision sequence identical to before, SHA-256") conflicts with the run-4 semantic changes (limiter-wide F, no bucket stored on refusal). The probe makes P-2 hold only after feeding the baseline `max(now, F)` (with the probe's own copy of F) and deleting the baseline's refused-new-key bucket. That is a transformed comparison, weaker evidence than the spec text suggests. The P-1 checksum matches because the bench trace is presumably monotone.
- AC-4 is stated in exact arithmetic; floating point can exceed the bound by ulps. Tests allow 1e-9 relative slack. Untestable as written.
- TokenBucket calls the clock while holding its non-reentrant lock: a clock callback that touches the same bucket deadlocks (reproduced). Not in spec.
- AC-3 + D-3 are now consistent (the iteration-1 contradiction is resolved): refused or raising calls change nothing, F moves only on grants. D-5 text matches the code.

### Mutants

Real gaps (survive the full suite):

| ID | Mutation | Effect | Verdict |
| :-- | :-- | :-- | :-- |
| T1 | `_time` general path: `return value` -> `pass` (auto, line 61), or returning a wrong value for 0.5 | `now=Fraction(1,2)` returns None / wrong value | **Real gap**: no test passes a valid non-int/float real as a time |
| T2 | `_time`: `if not math.isfinite(value)` -> `if math.isfinite(value)` (auto, line 59) | every finite non-int/float time raises | same gap |
| T3 | `_time`: delete the `raise` or `if False:` at the general-path isfinite check (auto line 60, hand) | `class F(float)` with `F('inf')` as `now` is accepted (`try_acquire` returns True); numpy float64 inf would behave the same | **Real gap**, this is D-2's original reason for existing |
| T4 | `_positive`: `not (math.isfinite(value) and value > 0)` -> `not (value > 0)` (hand) | `TokenBucket(F('inf'), 1)` accepted | **Real gap** |
| K1 | `KeyedLimiter.try_acquire(self, key, n=1, ...)` default 1 -> 2 (auto, line 130) | `k.try_acquire("a")` consumes 2 tokens | **Real gap**: the D-1 default is only tested for `TokenBucket` |

Equivalent (checked by hand): `__slots__` deletions (lines 67, 117); fast-path `or`->`and` in `_positive`/`_time` (lines 24, 45; only disables the optimisation); deleting the `raise` in the fast path (lines 31, 52; falls into the general path which raises the same ValueError);
deleting the initialisation line in `_trusted` (line 91; `_tokens`/`_last` are overwritten in the same call, `_lock` of keyed buckets is never used);
dropping `n <= burst` in the keyed grant test (tokens <= burst always); `max(self._time, now)` for `now` (now >= F); `burst - 0.0`; `bucket._tokens_at(now)` instead of the inlined formula.

Declared-equivalent mutants in the log (#5 line 78 `<=`->`<`, #11 line 101 `>`->`>=`, #14 line 139 `<`->`<=`): I agree all three are equivalent. At equality the operands are equal floats, differing at most in the sign of zero; tokens is never -0.0 (`x - x` is +0.0, burst > 0), and the sign of a stored time is only used in comparisons and subtractions where +0.0 and -0.0 behave the same. The cited proof file is not in the bundle but the argument holds independently.

Killed, relevant to this round (hand mutants): F moved before the grant check; bucket stored on refusal; `at = now`; initial F = 0.0; no clamp to F; evict on stored tokens instead of `_tokens_at(at)`; `n <= burst` dropped from TokenBucket.

### Logs

- Build gate and perf re-gate: 25/25 tests, parity probe `mismatches=0` (I re-ran: identical counts), mutant smoke 23 tested = 20 killed + 3 declared equivalent, test names match the current file. I re-ran the suite on 3.13, 3.10, 3.14, 3.13t: all OK (3.10 takes about 19-40 s).
- The smoke test is a sample of 23; it did not contain T1-T4 or K1. "100% kill rate" is not evidence about the whole module.
- Same loop_guard oddity as module 1 (`iteration: 10/11`, `max_iterations: 5`) and the same fingerprint change between build and re-gate logs.

### P-1

`ab_acquire_local_run4_iter2.json`: 7 runs per side, `speedup_median 3.753`, `speedup_ci95 [3.443, 3.777]`, lower bound >= 2.0, `checksum_parity: true` (single checksum recorded).
Even the worst pairing (A min 3.842 / B max 1.2313) is 3.12x. The bounds are not a symmetric CI around the median (upper 3.777 = A[0]/B[0]), so the "CI" is an order-statistic construction; harmless at this margin.
My independent run (1,000,000 `try_acquire` over 100,000 keys, monotone times, my own driver, not their bench): baseline 4.75 s / 5.05 s, optimized 1.49 s / 1.53 s (about 3.2x), identical decision SHA-256 prefix `4bc8bffc10cc`. P-1 supported.

### Diffs

- Iteration 1: `test_d5_recent_bucket_not_evicted` changed expectations (eviction judged at min(now, F)); spec reason: D-5 rewrite (B-6). No other removals.
- Iteration 2: the same test no longer has refused calls moving F (comment text changed, assertions kept); `test_d3_keyed_matches_oracle_on_effective_time` oracle changed so F moves only on grants and new-key buckets are created only on grants. Both follow the new D-3/AC-3 text. No assertion deleted, no tolerance loosened.
- Parity probe now removes the baseline's refused-new-key bucket and tracks F by grants only, per the spec change; documented in the probe header.

### Verdict: CONCERNS

Implementation matches the spec on everything I could construct except V1 (float rounding of n/burst, low severity, probably spec wording). The iteration-2 spec/code changes are correct and well pinned.
Test gaps remain for the general (non int/float) validation path (T1-T4) and for the keyed default `n` (K1).

---------------------------------------------------------------------

## Summary

| Module | Confirmed violations | Surviving non-equivalent mutants | Logs / P-1 | Verdict |
| :-- | :-- | :-- | :-- | :-- |
| 01-hangul-chosung | none | M1 (hi-1), M2 (hi+1), M3 (lo-1) on the regex block range | consistent; P-1 lower bound 34.8x (not re-run) | CONCERNS |
| 03-token-bucket | V1 (low): n/burst compared as floats, e.g. `n=2**53+1`, `burst=2**53` is granted | T1-T3 (general-path `_time`), T4 (general-path `_positive` isfinite), K1 (keyed default n) | consistent; P-1 lower bound 3.44x, own re-run 3.2x with equal checksum | CONCERNS |

---

## Orchestrator check of this review (2026-12-11, CPython 3.13.15)

Reviewer: fresh-context subagent on Claude Sonnet. Its inputs were spec.md, src, tests, the two run-4 diffs, the probes, the run-2 baseline, and the iteration-2 gate logs and A/B JSON. The first run-4 review was not given, to avoid anchoring.

| Finding | Re-run by the orchestrator | Verdict |
| :-- | :-- | :-- |
| 03 AC-5 beyond float precision | `TokenBucket(1, 2**53).try_acquire(2**53+1)` → True. `TokenBucket(1, 1).try_acquire(Fraction(10**17+1, 10**17))` → True | Confirmed. `n` and `burst` are compared after float conversion. Present since run 1; spec AC-5 does not state the precision |
| 01 M1 (block end −1) survives the suite | suite passes; `edge_probe_run4.py` catches it | Confirmed test gap (probe only) |
| 01 M2 (block end +1: ㄱ also matches 까) and M3 (block start −1) | suite passes, edge probe passes | Confirmed real test gaps. The regex class bounds have been unpinned since the run-1 optimization |
| 03 K1 (default `n=1` of `KeyedLimiter.try_acquire` → 2) | suite passes | Confirmed test gap |
| 03 T1–T4 (non-int/float reals on the success path; float subclasses with inf) | Not re-run | Recorded as test gaps |
| loop_guard `iteration` 10 against `max_iterations` 5 | `gates_run4_iter2_local.log`: iteration 10, max_iterations 5 | Confirmed. `loop_guard.json` was carried over across pipeline runs, so its counter is cumulative, and the record still passes. A tooling question, not a module defect |

Not fixed: all of the above. Both run-4 ledgers are COMPLETE with back-edge budget 1/2. A fix needs the last back-edge of each ledger and a user decision.
