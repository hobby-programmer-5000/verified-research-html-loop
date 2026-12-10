# Clean-room review: three modules vs. spec.md

Method: read spec.md, src, tests, patch and logs of each folder; ran the locked suites with the stated interpreter (all green: 15 / 16 / 16 tests); ran my own probes and 65 hand-written single-point mutants against copies of each folder (copies deleted afterwards, `src` and `tests` untouched). Probe scripts: `scratchpad/b6_work/probe.py`, `p1.py`, `mut.py`, `m1.json`..`m3.json`.
Not available to me: `bench/bench.py`, the baselines, `evidence_ledger.json`, `loop/02-build/verification.md`, `probe_equivalent_mutants.py`. Everything about the benchmark workload (100,000 names / 1,000,000 calls) is therefore taken on trust from the logs.

Line numbers: `src` = the file under `src/`; `tests` = the file under `tests/`.

---

## 01-hangul-chosung

### 1. Criteria vs tests

| Criterion | Test | Strength |
| :-- | :-- | :-- |
| AC-1 | `test_ac1_choseong_all_11172_syllables`, `..._non_syllables_...` (tests:85-91) | Strong. UCD-derived oracle, all 11,172, boundaries U+ABFF / U+D7A4 covered. |
| AC-2 | `test_ac2_...` (tests:93) | Strong. |
| AC-3 | `test_ac3_...` (tests:97) | Adequate (only U+3133, U+3140; the differential adds U+3133/3140 too). |
| AC-4 | `test_ac4_...` (tests:102) | **Weak at the upper edge.** Only ᄀ ᄂ ᄆ ᄒ are queried. U+1113 (first code point past the range) is never queried. Mutant `0 <= offset < L_COUNT` -> `<= L_COUNT` (src:38) **survives** (the mutated code would raise IndexError on a U+1113 query; the real code returns `[]`). The built-in mutation run did not generate it because it only mutates comparison chains it recognises. |
| AC-5 | `test_ac5_nfd_haystack_...` (tests:108) | OK for the haystack. NFC of the **query** (src:90) is untested: mutant that drops NFC on the query survives. The spec is silent, so this is an unpinned design choice. |
| D-1 | `test_d1_mixed_...` + differential | OK. |
| D-2 | `test_d2_...` x2 | OK. |
| D-3 | `test_d3_...` | OK. |
| D-4 | `test_d4_non_hangul_literal_case_sensitive` | **Weak for "symbols".** Only letters/digits are queried. Mutant removing `re.escape` from `_char_pattern` (src:53) **survives** all 15 tests. A query such as `a.b`, `(`, `[`, `\`, `+` is exactly where the regex-blob implementation could diverge from "compare as is". The real code is correct for these (checked, below); nothing guards it. |

Also surviving (not spec criteria): removal of the `isinstance(item, str)` check (a non-str still raises TypeError from `unicodedata.normalize`, so near-equivalent), removal of the `len(ch) != 1` check in `choseong`, and forcing the naive path for all queries (output-equivalent, perf only).

### 2. Does src meet spec?

No correctness defect found in what the spec states. Checked by reading and by a 30,000-query differential against the test file's own oracle over a metacharacter-rich alphabet (`. ^ $ * + ? { } [ ] \ | ( ) - # & ~`, tab, CR, VT, FF, NUL, lone surrogate U+D800, U+3133, U+3164, U+1113): 0 mismatches once U+1100..U+1112 are excluded. The blob/bisect logic is sound: classes never match the separator, and the separator is excluded from the fast path.

Confirmed code-vs-oracle disagreement (minor, spec ambiguity):
- `ChosungIndex(["ᄀ"]).search("ᄀ")` returns `[]` and `.search("ㄱ")` also `[]`. The tests' own `oracle_char_match` (tests:33-38) tests `q == t` **before** mapping the conjoining jamo, so the oracle says `["ᄀ"]` should match the query `"ᄀ"`. src maps the query character to the compatibility letter first (src:35-40, 90), so a standalone conjoining choseong in the haystack can never be found by any query. D-1(a) literally says `q == t` matches. AC-4 ("treated the same as the compatibility jamo") supports src. The test suite never contains a standalone U+1100..U+1112 in the haystack, so the divergence is unobserved. Rated doubt, not defect.

Other edge cases probed, all fine: empty haystack, empty query, NFD query (`"하늘"` decomposed finds `"강하늘"`), `a.b` vs `axb`, U+1113 query (returns `[]`, no exception), NUL, lone surrogates.

### 3. Mutants

18 generated, 18 killed, **0 declared equivalent**, so nothing to challenge. The generator's operator set (comparison, binop, bool constants only) leaves out `and/or`, `re.escape`, `0 <= x < N` chain bounds and normalisation calls; four of my hand mutants in those areas survived (listed above).

### 4. P-1 (A/B JSON)

- `min_speedup_met` true; median speedup 38.9x; `speedup_ci95` [35.695, 42.146]; target >= 2.0.
- Checksum parity true (`7470b80b...`), 7 runs per side, order `ABBAABBAABBAAB` (7 A, 7 B).
- The "95% CI" is not a 95% CI. 35.695 = A.p25 / B.p75 (241.798 / 6.774) and 42.146 = A.p75 / B.p25 (258.015 / 6.122); `B_median_ci95` equals B's p25/p75. That is an interquartile ratio. The conclusion survives the worst case (A.min / B.max = 236.8 / 6.815 = 34.7), so P-1 is met by a very wide margin; the label is wrong, the result is not.
- `cpu_pinned` is null. Workload size is not recorded in the JSON.

### 5. diff_this_round.patch

Spec: P-1 rewritten (user decision). Tests: SIGALRM watchdog replaced by a thread timer + `_thread.interrupt_main(SIGINT)` + `faulthandler` backstop. This strengthens Windows (the old watchdog was a no-op there because `signal.setitimer` is absent). No expected value changed. Minor: `signal.signal` in `setUp` raises ValueError if the suite is ever run from a non-main thread (e.g. some parallel runners). Nothing weakened.

### Verdict: CONCERNS
Confirmed defects: none in src. Test gaps: D-4 symbol/regex escaping and AC-4 upper bound are unpinned (mutants survive).

---

## 02-p2-quantile

### 1. Criteria vs tests

| Criterion | Test | Strength |
| :-- | :-- | :-- |
| AC-1 | `test_ac1_...` | OK (single stream). |
| AC-2 | `test_ac2_...` | Strong (7 streams x 3 p, every step). |
| AC-3, AC-4, AC-7 | `test_ac3_ac4_ac7_differential...` (3 seeds x 7 streams x 7 p, exact float equality per step), `test_ac7_fixed_ascending...`, `test_ac4_desired_positions_not_accumulated` | Strong. Both the `add` path and the `extend` fast path are pinned bit for bit. My mutants (n1 -=, n4 += 2, ns3 /3, ns2 off by one, +-1e-9 offsets on desired positions in both paths, `<=` in the min and max branches, non-strict parabolic test in both paths, `and`->`or` in the fast-path skip) were **all killed**. The reference in the tests is a transliteration of the same algorithm, but AC-6, AC-8 and the AC-4 offset mutants give independent checks. |
| AC-5 | `test_ac5_...` | Good: half-to-even cases at n = 2, 3, 5 and the n = 6 switch. Half-up and floor mutants killed. The last assertion (`quantile() == markers()[0][2]`) is tautological but harmless. |
| AC-6 | `test_ac6_...` | Good. |
| AC-8 | `test_ac8_...` | OK. Uses `extend` (fast path) only; the `add` path is covered by the differential. |
| D-1 | three `test_d1_...` | OK. |
| D-2 | `test_d2_...` x2 | Good: bool/str/None/list, nan/inf/-inf, `10**400` (OverflowError mapped to ValueError, mutant killed), invalid p, empty and duplicate ps, empty `quantile()`, partial `extend` keeps earlier items on list/tuple/iterator and 1-, 2-, 3-estimator `MultiQuantile`. |
| D-3 | `test_d3_signed_zero...`, `test_d3_extend_equals_add_bitwise` | Good (compares `repr`, so -0.0 counts). |
| D-4 | `test_d4_constant_size_state` | Adequate but loose: only checks slot lists are <= 5 long and no `__dict__`. The spec's "five desired positions" are not stored at all (they are recomputed), which is a harmless deviation from the wording. |

### 2. Does src meet spec?

No defect found. Checked: operation order of the parabolic/linear formula against the test reference (identical association), pre-increment `count` equals spec's n-1 (AC-4), `quantile()` boundary (`count <= 5`, index `round((count-1)*p)` never exceeds count-1 since p < 1), bool/NaN/inf/huge-int handling, `MultiQuantile.extend` fast path (independent estimators, cannot fail mid-way, so no partial state), generic path validates before any estimator is touched (counts stay equal), the fused `d1/d2/d3` pre-computation in `_extend_floats` (each d depends only on its own marker's position, so computing all first is exact), `-1 < d < 1` skip is equivalent to the `>=1 / <=-1` tests for non-NaN.
Spec-silent behaviours that are pinned by tests anyway: `MultiQuantile` rejects empty and duplicate `ps` (src:231-235). Not a violation; D-1 does not forbid it.

### 3. Declared-equivalent mutants (5)

| # | Mutant | Verdict |
| :-- | :-- | :-- |
| 4 | `_all_finite_floats`: `x - x` -> `x + x` | Plausibly equivalent in output: returns False for every non-zero float, so the list takes the generic path, which performs the same arithmetic. It is perf-only. |
| 6 | `_all_finite_floats` returns False always | Same: fast path dead, outputs identical. |
| 52 | `while self._count < 5` -> `<= 5` | Equivalent: one extra element goes through `_add_valid`, which is the unfused version of the same step. |
| 101, 103 | `x - x` -> `x + x` in the generic MultiQuantile loops | Equivalent: non-zero finite floats go through `_check_observation` which returns them unchanged; non-finite still raises. |

None looks like a real survivor. Note that #4/#6 together mean the whole `_extend_floats` path is "removable without output change"; only the A/B benchmark guards it. Deleting the fast path in my copy (`if False:` at src:137 and src:249) survives all tests, as expected for a pure optimisation.
Mutation generator limits: no AugAssign (`n[i] += 1`), no `and/or`, no constants; my hand mutants for those were all killed.

### 4. P-1

- `min_speedup_met` true; median speedup 2.367; `speedup_ci95` [2.243, 2.484]; checksum parity true; 7 runs per side, order `ABBAABBAABBAAB`.
- Same labelling problem as experiment 1: 2.243 = A.p25 / B.p75 (4.3762 / 1.9514), 2.484 = A.p75 / B.p25 (4.4628 / 1.7969). That is an interquartile ratio, not a 95% CI. Worst case A.min / B.max = 4.1977 / 1.9617 = 2.14, still >= 2.0, so the target holds, but with a thin margin (about 7%) compared with the other two experiments. `cpu_pinned` null.
- The A/B baseline (`bench/baseline_p2.py`) was itself edited this round (see 5). It cannot affect P-1 for p = 0.95/0.99 because both orders ascend for p >= 0.5, but the reference side of a benchmark moving in the same round as the spec deserves a note.

### 5. diff_this_round.patch

AC-7 changed from "3->1 for p < 0.5" to fixed 1->3 (user decision citing src-12 statistics I cannot verify). Reference in tests gets an `order` parameter (default ascending); a new test pins ascending for p < 0.5 and checks that the two orders actually differ (`differed > 0` aggregated over the 8 streams). The changed expectation has a spec reason; no test is weakened. The spec's own AC-7 label "ENTAILED" rests on a user decision rather than a source, which is disclosed in the row.

### Verdict: PASS
Confirmed defects: none. Doubts: "95% CI" label; 2.14 worst-case margin; baseline file edited in the same round.

---

## 03-token-bucket

### 1. Criteria vs tests

| Criterion | Test | Strength |
| :-- | :-- | :-- |
| AC-1 | `test_ac1_...` | OK. |
| AC-2 | `test_ac2_refill_is_capped_linear`, invariant test | OK; no-cap mutants killed in both classes. |
| AC-3 | differential vs oracle, refusal-no-state, invariant test | OK for `TokenBucket`. The oracle is written by the same author but the comparisons `>=`/`<=` mutants were killed. |
| AC-4 | `test_ac4_conformance_property` | OK (measured on effective time, which D-3 requires). |
| AC-5 | `test_ac5_...` | Fine. Dropping `n <= burst` from the grant condition survives, but that is genuinely redundant (tokens <= burst), so equivalent. |
| D-1 | `test_d1_clock_used_when_now_omitted` | `KeyedLimiter` with the default clock is not exercised (only FakeClock). Minor. |
| D-2 | `test_d2_invalid_arguments`, `test_d2_time_values_...` | Good coverage of nan/inf/bool/str/list/Fraction, **but no huge integer case** (see defect 1). |
| D-3 | `test_d3_clock_backwards_no_double_credit` | **Only `TokenBucket`.** Mutant "KeyedLimiter moves `_last` backwards on a grant" (src:124-125 -> unconditional `bucket._last = now`) **survives all 16 tests**. The inlined KeyedLimiter decision path has no test with a backwards `now`. The random invariant test does include backward steps for the keyed limiter but only checks 0 <= tokens <= burst, which a double credit does not break. |
| D-4 | `test_d4_thread_safety_conformance`, `test_d4_keyed_concurrent_...` | Dropping the bucket lock or the limiter lock in `try_acquire` is killed. Dropping the lock in `evict_idle` (src:132) **survives**. |
| D-5 | `test_d5_*` x3 | Monotonic times only; see defect 2. Adding the literal "idle >= burst/rate" condition to the eviction predicate also survives, so the wording of D-5 and the code are not distinguished by any test. |

Other survivors: `_trusted` initialises `_last` to 0.0 instead of `now` (src:73): output-equivalent for non-negative times because a fresh bucket is full; differs only for negative `now`, untested.

### 2. Does src meet spec?

**Confirmed defect 1 - D-2: huge integers raise OverflowError, not ValueError.** D-2: "rate, burst and n must be finite and > 0 (ValueError)"; times must be finite (ValueError). The int fast paths do `float(value)` unguarded (src:19 in `_positive`, src:34 in `_time`), and the general path does too (src:25, src:40).
Reproduced:
- `TokenBucket(10**400, 1)` -> `OverflowError: int too large to convert to float`
- `TokenBucket(1, 1, clock=lambda: 0.0).try_acquire(1, now=10**400)` -> OverflowError
- `...try_acquire(10**400)` -> OverflowError
- `...try_acquire(1, now=Fraction(10**400))` -> OverflowError
Experiment 2 handles the same case (`10**400` -> ValueError, tested); this module does not.

**Confirmed defect 2 - D-5: eviction changes a later decision when `now` is not monotonic.** D-5: "eviction must not change any later decision". D-3 explicitly supports clock readings earlier than the last update. `evict_idle` drops a bucket that is full *at the eviction time* (src:133); a bucket recreated later is full at *its* creation time, while the retained bucket's tokens depend on `now - last`.
Reproduced (rate 1.0, burst 10):
```
k.try_acquire("k", 10, now=0.0)   -> True      (tokens 0, last 0)
k.evict_idle(now=10.0)            -> 1 evicted
k.try_acquire("k", 10, now=5.0)   -> True      # with eviction
# an identical limiter that never evicted:       False (only 5 tokens at t=5)
```
Unreachable with `time.monotonic` alone, reachable through the public explicit-`now` API and mixing `evict_idle(now=...)` with clock-driven calls. `test_d5_eviction_is_unobservable` only uses non-decreasing times.

### 3. Doubts (not reproduced as violations of a testable criterion)

- D-5 wording: "drops only buckets idle for >= burst/rate". The code drops every bucket that is full at `now`, which includes buckets idle for less than burst/rate (e.g. a key whose first request was refused for n > burst: `k.try_acquire("a", 11, now=0.0)` then `k.evict_idle(now=0.0)` evicts it at idle 0 s; also a bucket that consumed 0.001 token at burst 10). Decision-preserving for monotonic time (the spec's stated rationale), but not the literal sentence. A float check at idle exactly burst/rate (20,000 random pairs) never failed to evict, so the other direction is fine.
- A refused first request for a new key still creates and stores a bucket (src:114-116): `len(limiter)` grows on refusals (n > burst), and unique keys with oversize n grow memory until `evict_idle` is called. AC-3 says failure "changes no state"; bucket token state is unchanged, `len()` is not.
- `KeyedLimiter.try_acquire` reads the clock before taking the lock (src:106). Harmless under D-3 (a stale `now` earns no credit) but means "decision order" and "clock order" can differ across threads.
- `test_d4_*` use the real clock and `sys.setswitchinterval(1e-6)`. The logs show the suite taking 181.6 s (3.10) and 281.9 s (3.12) in the build log, and 447.6 s / 674.5 s in the perf log, against 3-6 s on 3.13/3.14/3.13t. A 100x spread on identical code suggests heavy contention on those interpreters; the suite passes but has no per-test timeout, so it is a flakiness/CI-time risk. (My run on 3.13: 3.1 s.)

### 4. Declared-equivalent mutants (4)

#5 `now <= last` -> `<` (src:60), #14 same in the inlined path (src:118): at `now == last` the mutant computes `min(burst, tokens + 0.0)`; equivalent provided `0 <= tokens <= burst` and `tokens` is never -0.0. Plausible by reading: the only subtraction that produces zero is `tokens - n` with `tokens == n`, which yields +0.0. The new invariant test (tests:307) guards the premise over 300 random sequences with signed zeros and 1e15 magnitudes. Accepted.
#11, #20 `now > last` -> `>=` (src:83, 124): stores an equal value (possibly 0.0 vs -0.0 for `last`); `last` is only compared or subtracted, so no observable change. Accepted.
No real survivors among the declared set. The real weaknesses are the survivors the generator never produced (list above).

### 5. P-1

- `min_speedup_met` true; median speedup 3.733; `speedup_ci95` [3.629, 4.076]; checksum parity true; 7 runs per side, order `ABBAABBAABBAAB`.
- Same mislabel: 3.629 = A.p25 / B.p75 (3.6326 / 1.0011), not a 95% CI. Worst case A.min / B.max = 3.4802 / 1.0147 = 3.43, so the target (>= 2.0) holds with a comfortable margin. Workload (100,000 keys, 1,000,000 calls) not recorded in the JSON; `cpu_pinned` null.
- The speed-up comes from inlining the decision into `KeyedLimiter.try_acquire` (no bucket lock). That is exactly the code with the least test coverage for D-3 (see 1).

### 6. diff_this_round.patch

Spec P-1 replaced; one test added (the invariant test: tokens in [0, burst] and never -0.0, on 300 random sequences). Purely additive, nothing weakened. The test's premise supports the four equivalent-mutant declarations. Note: the test checks `b._tokens` and `bucket._tokens` (private state), so it pins the representation, not just behaviour.

### Verdict: FAIL (narrow)
Two confirmed spec violations (D-2 OverflowError; D-5 under non-monotonic times), plus unpinned D-3 for the keyed path and unpinned `evict_idle` locking.

---

## Summary

| Experiment | Confirmed defects | Doubts | Verdict |
| :-- | :-- | :-- | :-- |
| 01-hangul-chosung | none in src; test gaps: D-4 regex metacharacters unpinned (`re.escape` removal survives), AC-4 upper bound (U+1113) unpinned | standalone conjoining jamo in haystack never matches (oracle in tests says it should); "95% CI" is an IQR ratio (result still holds, 34.7x worst case) | CONCERNS |
| 02-p2-quantile | none | "95% CI" mislabel, worst-case speedup 2.14 vs target 2.0; baseline edited in same round; spec-silent duplicate/empty ps rejection | PASS |
| 03-token-bucket | (1) D-2: `10**400` as rate/burst/n/now raises OverflowError, not ValueError (src:19,25,34,40); (2) D-5: eviction changes a later decision when `now` goes backwards (repro above) | D-5 wording vs code; refusals create buckets; D-3 untested on keyed path (mutant survives); evict lock untested; 100x test-time spread on 3.10/3.12 | FAIL (narrow) |

---

## Orchestrator check of this review (2026-12-11, same machine, CPython 3.13.15)

Reviewer: fresh-context subagent on Claude Sonnet; inputs were only spec.md, src, tests, this round's diff and the raw gate logs (bundle outside the repo). The drafting model is Claude Opus, so the model family still overlaps (`judge_family_overlap` stays true); a non-Claude reviewer was not run.

| Finding | Re-run by the orchestrator | Verdict |
| :-- | :-- | :-- |
| 03 D-2: `10**400` as rate/burst/n/now raises OverflowError, spec says ValueError | `TokenBucket(10**400, 1)`, `TokenBucket(1, 10**400)`, `try_acquire(1, now=10**400)` → OverflowError | Confirmed spec violation (narrow: ints beyond float range) |
| 03 D-5: eviction changes a later decision when time goes backwards | rate 1, burst 10: acquire 10 at t=0, `evict_idle(now=10)` evicts 1, acquire 10 at t=5 → True; same limiter without eviction → False | Confirmed spec violation (D-5 says eviction must not change any later decision; interacts with D-3) |
| 01 doubt: `ChosungIndex(["ᄀ"]).search("ᄀ")` → `[]` | Reproduced `[]`; `ChosungIndex(["ㄱ"]).search("ᄀ")` → `[0]` | Confirmed deviation from D-1(a) (`q == t` must match); the query's U+1100 is mapped to ㄱ before the literal comparison |
| 01 test gaps (`re.escape` removal survives, AC-4 upper bound U+1113, query NFC) | Not re-run | Recorded as test gaps |
| P-1 "95% CI" is an IQR ratio, mislabelled | `tools/ab_interleaved.py:83`: `speedup_ci95` is a bootstrap CI of median(A)/median(B) over resampled run indices | Rejected: the CI is a bootstrap CI, not an IQR ratio |

None of the confirmed findings is fixed: every experiment's back-edge budget is spent (2/2), so reopening build would halt the ledger (exit 22). Fixing them needs a user decision.
