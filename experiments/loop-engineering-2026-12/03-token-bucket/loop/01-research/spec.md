# Spec: token bucket rate limiter (experiment 3)

Sources: `evidence_ledger.json` (src-1 Go x/time/rate, src-2 Linux TBF, src-3 Guava, src-4 local probe, src-5 real Go x/time/rate v0.16.0, src-6 real Guava 33.3.1, src-7 Guava 33.3.1 source, src-8 RFC 2697, src-9 RFC 2698). Time is float seconds from an injectable monotonic clock.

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
- D-2: `rate`, `burst` and `n` must be finite and > 0 (ValueError); `bool` and non-numbers raise TypeError. A time value (`now` argument or clock reading) must be a finite real number: ValueError for nan and ±inf, TypeError for `bool` and non-numbers. Added in research run 2 after the build found that `now = inf` twice in a row computes inf − inf = nan (back-edge 1).
- D-3: When the clock reads earlier than the last update, no time is credited and the last-update time is not moved back. This deviates on purpose from src-1, where the transliteration (src-4) and the real library v0.16.0 (src-5) both credit the same interval twice (5 extra grants).
- D-4: `try_acquire` is atomic under concurrent threads: with T threads hammering one bucket, total granted stays ≤ burst + rate·elapsed (AC-4 under concurrency).
- D-5: `KeyedLimiter.evict_idle` drops only buckets idle for ≥ burst/rate seconds. By AC-1 and AC-2 such a bucket is full, the same as a fresh one, so eviction must not change any later decision.

## Performance targets (stage 3)

- P-1: 1,000,000 `KeyedLimiter.try_acquire` calls over 100,000 keys with explicit `now` in ≤ 1.0 s on this container (CPython 3.13). Assumption, not sourced.
- P-2: the decision sequence after optimization is identical to before (SHA-256).
