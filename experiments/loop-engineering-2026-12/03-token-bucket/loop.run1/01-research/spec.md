# Spec: token bucket rate limiter (experiment 3)

Sources: `evidence_ledger.json` (src-1 Go x/time/rate, src-2 Linux TBF, src-3 Guava, src-4 local probe). Time is float seconds from an injectable monotonic clock.

## Acceptance criteria

| ID | Testable statement | Sources | Label |
| :-- | :-- | :-- | :-- |
| AC-1 | A new bucket holds `burst` tokens | src-1, src-2 | ENTAILED (src-3 differs, disclosed) |
| AC-2 | Tokens after elapsed time e ≥ 0 are min(burst, tokens + rate·e) | src-1, src-2 | ENTAILED |
| AC-3 | `try_acquire(n)` succeeds iff n ≤ burst and available tokens ≥ n; success subtracts n; failure changes no state | src-1 | ENTAILED |
| AC-4 | For granted requests i ≤ k: n_i + … + n_k ≤ burst + rate·(t_k − t_i) | src-2, src-4 | ENTAILED |
| AC-5 | A request with n > burst is always refused | src-1 | ENTAILED |

## Design decisions

- D-1: API `TokenBucket(rate, burst, *, clock=time.monotonic)` with `try_acquire(n=1, now=None) -> bool` and `available(now=None) -> float`; `KeyedLimiter(rate, burst, *, clock=time.monotonic)` with one bucket per key, `try_acquire(key, n=1, now=None)`, `evict_idle(now=None)` and `len()`.
- D-2: `rate`, `burst` and `n` must be finite and > 0 (ValueError); `bool` and non-numbers raise TypeError.
- D-3: When the clock reads earlier than the last update, no time is credited and the last-update time is not moved back. This deviates on purpose from src-1, where the probe (src-4) shows the same interval credited twice.
- D-4: `try_acquire` is atomic under concurrent threads: with T threads hammering one bucket, total granted stays ≤ burst + rate·elapsed (AC-4 under concurrency).
- D-5: `KeyedLimiter.evict_idle` drops only buckets idle for ≥ burst/rate seconds. By AC-1 and AC-2 such a bucket is full, the same as a fresh one, so eviction must not change any later decision.

## Performance targets (stage 3)

- P-1: 1,000,000 `KeyedLimiter.try_acquire` calls over 100,000 keys with explicit `now` in ≤ 1.0 s on this container (CPython 3.13). Assumption, not sourced.
- P-2: the decision sequence after optimization is identical to before (SHA-256).
