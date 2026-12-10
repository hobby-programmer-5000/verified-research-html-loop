# Spec: token bucket rate limiter (experiment 3)

Sources: `evidence_ledger.json` (src-1 Go x/time/rate, src-2 Linux TBF, src-3 Guava, src-4 local probe, src-5 real Go x/time/rate v0.16.0, src-6 real Guava 33.3.1, src-7 Guava 33.3.1 source, src-8 RFC 2697, src-9 RFC 2698). Time is float seconds from an injectable monotonic clock. Research run 3 (2026-12-10, back-edge): P-1 replaced by the user's relative target; URLs of src-1..src-3 pinned to commits (C-3).

## Acceptance criteria

| ID | Testable statement | Sources | Label |
| :-- | :-- | :-- | :-- |
| AC-1 | A new bucket holds `burst` tokens | src-1, src-2, src-8, src-9 | ENTAILED (src-3 differs, disclosed; confirmed on the real Guava jar, src-6) |
| AC-2 | Tokens after elapsed time e ≥ 0 are min(burst, tokens + rate·e) | src-1, src-2, src-8 | ENTAILED (src-8 refills in whole tokens CIR times per second; continuous here, disclosed) |
| AC-3 | `try_acquire(n)` succeeds iff n ≤ burst and available tokens ≥ n; success subtracts n; failure changes no state | src-1, src-8 | ENTAILED |
| AC-4 | For granted requests i ≤ k: n_i + … + n_k ≤ burst + rate·(t_k − t_i) | src-2, src-4, src-5 | ENTAILED |
| AC-5 | A request with n > burst is always refused | src-1 | ENTAILED |

## Design decisions

- D-1: API `TokenBucket(rate, burst, *, clock=time.monotonic)` with `try_acquire(n=1, now=None) -> bool` and `available(now=None) -> float`; `KeyedLimiter(rate, burst, *, clock=time.monotonic)` with one bucket per key, `try_acquire(key, n=1, now=None)`, `evict_idle(now=None)` and `len()`.
- D-2: `rate`, `burst` and `n` must be finite and > 0 (ValueError); `bool` and non-numbers raise TypeError. A time value (`now` argument or clock reading) must be a finite real number: ValueError for nan and ±inf, TypeError for `bool` and non-numbers. Added in research run 2 after the build found that `now = inf` twice in a row computes inf − inf = nan (back-edge 1). A number too large to convert to a float (e.g. the int `10**400` or `Fraction(10**400)`) counts as not finite and also raises ValueError, never OverflowError (run 4, B-6 clean-room review). A positive real that rounds to 0.0 as a float (e.g. `Fraction(1, 10**400)`) is not > 0 and raises ValueError (run 4 iteration 2, clean-room run 4). Every accepted number is converted to a binary64 float first. AC-1 to AC-5 and all arithmetic apply to the converted values. A request whose `n` exceeds `burst` only beyond float precision compares as equal and is decided as such: `n = 2**53 + 1` with `burst = 2**53` is granted from a full bucket. Run 4 iteration 3 stated this after clean-room run 4 iteration 2. The behaviour has been the same since run 1.
- D-3: When the clock reads earlier than the last update, no time is credited and the last-update time is not moved back. This deviates on purpose from src-1, where the transliteration (src-4) and the real library v0.16.0 (src-5) both credit the same interval twice (5 extra grants).
  - `KeyedLimiter` keeps one limiter-wide monotonic time F, the effective time of the latest **granted** request (−∞ before the first grant). Every decision uses the effective time max(now, F). A request whose `now` is earlier than F is decided at F, for every key, so the limiter's time never runs backwards. AC-2 to AC-4 hold on effective time. User decision (2026-12-11, run 4). It fixes the D-5 violation the B-6 clean-room review reproduced.
  - Per AC-3, a refused request changes no state: it moves neither F nor any bucket, and it stores no bucket for a new key. A call that raises (invalid argument, unhashable key) also changes nothing. `evict_idle` never moves F. User decision (2026-12-11, run 4 iteration 2). The run-4 clean-room review reproduced two problems with the first version: a refused request at t=1000 moved F, and a call that raised TypeError for an unhashable key had already moved F.
- D-4: `try_acquire` is atomic under concurrent threads: with T threads hammering one bucket, total granted stays ≤ burst + rate·elapsed (AC-4 under concurrency).
- D-5: `KeyedLimiter.evict_idle(now)` drops exactly the buckets that are full at min(now, F). Because F never decreases, such a bucket is full at every later effective time and therefore behaves like a fresh one (AC-1, AC-2). So eviction must not change any later decision, also when explicit `now` values go backwards. Fullness is judged on the computed tokens, not on idle time. In floating point, a bucket idle for exactly burst/rate seconds can hold slightly less than `burst` (clean-room run 4: rate 1.3312148809680089, burst 6.499846975600415). Such a bucket is kept until it computes as full.
  - Run 4 (user decision 2026-12-11) replaced the earlier rule "drops only buckets idle for ≥ burst/rate seconds". That rule evicted at `now` itself. With rate 1 and burst 10: acquire 10 at t=0, `evict_idle(now=10)`, then acquire 10 at t=5 was granted. The same limiter without eviction refused it (B-6). Consequence: time seen only by `evict_idle` frees nothing until a request has reached it. For example, after acquire at t=0, `evict_idle(now=10)` keeps the bucket until some request is granted at a time ≥ 10.

## Performance targets (stage 3)

- P-1: 100,000개 키에 KeyedLimiter.try_acquire 1,000,000회가 bench/baseline_run2_token_bucket.py 대비 2배 이상 빠르다: 교차 A/B 7회씩, 속도 향상 95% CI 하한 ≥ 2.0. 사용자 결정(2026-12-09), 외부 출처 없음.
  - Replaced in research run 3 (back-edge): the earlier P-1 (≤ 1.0 s on the cloud container) was an unsourced absolute number; it stays as a reference value only.
- P-2: the decision sequence after optimization is identical to before (SHA-256).
