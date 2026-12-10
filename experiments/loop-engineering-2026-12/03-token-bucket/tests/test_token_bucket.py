"""Tests for src/token_bucket.py against loop/01-research/spec.md (AC-n / D-n tags in names)."""
import math
import random
import sys
from fractions import Fraction
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from token_bucket import KeyedLimiter, TokenBucket  # noqa: E402


class FakeClock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


class OracleBucket:
    """Reference model written from spec.md (AC-1..AC-5, D-3); not shared with the implementation."""

    def __init__(self, rate, burst, now):
        self.rate, self.burst, self.tokens, self.last = rate, burst, burst, now

    def _at(self, now):
        if now <= self.last:
            return self.tokens
        return min(self.burst, self.tokens + (now - self.last) * self.rate)

    def try_acquire(self, n, now):
        tokens = self._at(now)
        if n <= self.burst and tokens >= n:
            self.tokens = tokens - n
            self.last = max(self.last, now)
            return True
        return False


def random_trace(rng, length, rate):
    t, out = 0.0, []
    for _ in range(length):
        t += rng.expovariate(rate * rng.choice((0.5, 2.0, 8.0)))
        if rng.random() < 0.03:
            t -= rng.random() * 0.5          # occasional clock step backwards (D-3)
        out.append((t, rng.choice((1, 1, 1, 2, 3, 0.5))))
    return out


class TestTokenBucket(unittest.TestCase):

    def assertConformant(self, granted, rate, burst):
        """AC-4: every window of granted events stays within burst + rate * span."""
        pref = [0.0]
        for _, n in granted:
            pref.append(pref[-1] + n)
        for i in range(len(granted)):
            for k in range(i, len(granted)):
                span = granted[k][0] - granted[i][0]
                if span < 0:
                    continue
                total = pref[k + 1] - pref[i]
                if total > burst + rate * span + 1e-9 * (1 + total):
                    self.fail(f"window {i}..{k}: {total} > {burst} + {rate}*{span}")

    def test_ac1_new_bucket_is_full(self):
        for rate, burst in ((1.0, 10), (0.5, 2.5), (1000.0, 1)):
            b = TokenBucket(rate, burst, clock=FakeClock(3.0))
            self.assertEqual(b.available(), burst)

    def test_ac2_refill_is_capped_linear(self):
        clock = FakeClock(0.0)
        b = TokenBucket(4.0, 10, clock=clock)
        self.assertTrue(b.try_acquire(10))
        for e in (0.0, 0.25, 1.0, 2.4, 2.5, 3.0, 100.0):
            self.assertAlmostEqual(b.available(now=e), min(10, 4.0 * e), places=12, msg=e)
        self.assertEqual(b.available(now=1e9), 10)

    def test_ac3_differential_vs_oracle(self):
        for seed in range(6):
            rng = random.Random(seed)
            rate, burst = rng.choice((1.0, 3.0, 50.0)), rng.choice((1, 2.5, 5, 20))
            b, o = TokenBucket(rate, burst, clock=FakeClock()), OracleBucket(rate, burst, 0.0)
            for t, n in random_trace(rng, 3000, rate):
                self.assertEqual(b.try_acquire(n, now=t), o.try_acquire(n, t), (seed, t, n))
                self.assertEqual(b.available(now=t), o._at(t), (seed, t))

    def test_ac3_refusal_changes_no_state(self):
        a = TokenBucket(2.0, 5, clock=FakeClock())
        c = TokenBucket(2.0, 5, clock=FakeClock())
        for x in (a, c):
            self.assertTrue(x.try_acquire(5, now=0.0))
        for t in (0.1, 0.2, 0.3, 0.7):
            self.assertFalse(a.try_acquire(3, now=t))   # refused; c sees nothing
        self.assertEqual(a.available(now=1.3), c.available(now=1.3))
        self.assertEqual(a.try_acquire(2, now=1.3), c.try_acquire(2, now=1.3))
        self.assertEqual(a.available(now=1.9), c.available(now=1.9))

    def test_ac4_conformance_property(self):
        for seed in range(4):
            rng = random.Random(100 + seed)
            rate, burst = rng.choice((2.0, 20.0)), rng.choice((1, 4, 10))
            b = TokenBucket(rate, burst, clock=FakeClock())
            # Under D-3 the bucket's timeline is the running maximum of the clock readings,
            # so AC-4 is measured on that effective time, not on raw (possibly backwards) readings.
            granted, effective = [], float("-inf")
            for t, n in random_trace(rng, 1500, rate):
                effective = max(effective, t)
                if b.try_acquire(n, now=t):
                    granted.append((effective, n))
            self.assertGreater(len(granted), 10)
            self.assertConformant(granted, rate, burst)

    def test_ac5_request_above_burst_always_refused(self):
        b = TokenBucket(1.0, 2.5, clock=FakeClock())
        self.assertFalse(b.try_acquire(3, now=0.0))
        self.assertFalse(b.try_acquire(2.5000001, now=1e6))
        self.assertTrue(b.try_acquire(2.5, now=1e6))

    def test_d1_clock_used_when_now_omitted(self):
        clock = FakeClock(0.0)
        b = TokenBucket(1.0, 1, clock=clock)
        self.assertTrue(b.try_acquire())
        self.assertFalse(b.try_acquire())
        clock.t = 1.0
        self.assertTrue(b.try_acquire())

    def test_d2_invalid_arguments(self):
        for bad in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError, msg=repr(bad)):
                TokenBucket(bad, 1)
            with self.assertRaises(ValueError, msg=repr(bad)):
                TokenBucket(1, bad)
        for bad in (True, "1", None):
            with self.assertRaises(TypeError, msg=repr(bad)):
                TokenBucket(bad, 1)
            with self.assertRaises(TypeError, msg=repr(bad)):
                TokenBucket(1, bad)
        b = TokenBucket(1, 1, clock=FakeClock())
        for bad in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError, msg=repr(bad)):
                b.try_acquire(bad)
        for bad in (True, "1"):
            with self.assertRaises(TypeError, msg=repr(bad)):
                b.try_acquire(bad)
        self.assertEqual(b.available(), 1)
        # Real numbers other than int/float take the general validation path.
        for bad in (Fraction(0), Fraction(-1, 2)):
            with self.assertRaises(ValueError, msg=repr(bad)):
                TokenBucket(bad, 1)
            with self.assertRaises(ValueError, msg=repr(bad)):
                b.try_acquire(bad)
        self.assertTrue(TokenBucket(Fraction(1, 2), Fraction(3, 2), clock=FakeClock()).try_acquire(Fraction(1, 2)))
        k = KeyedLimiter(1, 1, clock=FakeClock())
        with self.assertRaises(ValueError):
            k.try_acquire("a", 0)
        self.assertEqual(len(k), 0)

    def test_d2_time_values_must_be_finite_reals(self):
        inf, nan = float("inf"), float("nan")
        b = TokenBucket(1.0, 3, clock=FakeClock())
        k = KeyedLimiter(1.0, 3, clock=FakeClock())
        for bad, exc in ((inf, ValueError), (-inf, ValueError), (nan, ValueError), (True, TypeError), ("1", TypeError), ([0.0], TypeError)):
            with self.assertRaises(exc, msg=repr(bad)):
                b.try_acquire(1, now=bad)
            with self.assertRaises(exc, msg=repr(bad)):
                b.available(now=bad)
            with self.assertRaises(exc, msg=repr(bad)):
                k.try_acquire("x", 1, now=bad)
            with self.assertRaises(exc, msg=repr(bad)):
                k.evict_idle(now=bad)
            with self.assertRaises(exc, msg=repr(bad)):
                TokenBucket(1.0, 3, clock=lambda: bad)
            with self.assertRaises(exc, msg=repr(bad)):
                KeyedLimiter(1.0, 3, clock=lambda: bad).try_acquire("x")
        self.assertEqual(b.available(now=0.0), 3.0)   # rejected calls changed nothing
        self.assertEqual(len(k), 0)
        clock = FakeClock()
        c = TokenBucket(1.0, 3, clock=clock)
        clock.t = inf
        with self.assertRaises(ValueError):
            c.try_acquire(1)
        clock.t = 0.0
        self.assertTrue(c.try_acquire(3))
        self.assertEqual(TokenBucket(1.0, 3, clock=FakeClock()).available(now=5), 3.0)  # int accepted

    def test_d3_clock_backwards_no_double_credit(self):
        # Probe src-4 scenario: Go grants 5 extra here; this design grants none.
        b = TokenBucket(1.0, 10, clock=FakeClock())
        self.assertTrue(b.try_acquire(10, now=0.0))
        self.assertTrue(b.try_acquire(9, now=10.0))       # 1 token left at t=10
        self.assertTrue(b.try_acquire(1, now=5.0))        # clock stepped back; 0 elapsed
        self.assertFalse(b.try_acquire(1, now=10.0))      # no time passed since t=10
        self.assertEqual(b.available(now=10.0), 0)
        self.assertEqual(b.available(now=11.0), 1)

    def test_d4_thread_safety_conformance(self):
        old = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        try:
            rate, burst = 2000.0, 50
            b = TokenBucket(rate, burst)
            start = time.monotonic()
            counts = [0] * 8
            stop = start + 0.3

            def worker(idx):
                while time.monotonic() < stop:
                    if b.try_acquire(1):
                        counts[idx] += 1

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
            elapsed = time.monotonic() - start
        finally:
            sys.setswitchinterval(old)
        self.assertLessEqual(sum(counts), burst + rate * elapsed + 1e-6)
        self.assertGreater(sum(counts), burst)

    def test_d4_keyed_concurrent_acquire_and_evict_never_exceed_burst(self):
        # D-4 + D-5 under threads: with the clock frozen nothing refills, so each key may be
        # granted at most `burst` (= 1) times even while evict_idle runs concurrently.
        old = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        try:
            over = 0
            for r in range(40):
                k = KeyedLimiter(1.0, 1, clock=FakeClock())
                keys = [(r, i) for i in range(200)]
                got = dict.fromkeys(keys, 0)
                lock, done, bar = threading.Lock(), threading.Event(), threading.Barrier(5)

                def worker(seed):
                    order = keys[:]
                    random.Random(seed).shuffle(order)
                    bar.wait()
                    for key in order:
                        if k.try_acquire(key, 1, now=0.0):
                            with lock:
                                got[key] += 1

                def evictor():
                    bar.wait()
                    while not done.is_set():
                        k.evict_idle(now=0.0)

                ws = [threading.Thread(target=worker, args=(r * 10 + i,)) for i in range(4)]
                ev = threading.Thread(target=evictor)
                for th in ws + [ev]:
                    th.start()
                for th in ws:
                    th.join()
                done.set()
                ev.join()
                over += sum(1 for v in got.values() if v > 1)
                self.assertTrue(all(v >= 1 for v in got.values()))
        finally:
            sys.setswitchinterval(old)
        self.assertEqual(over, 0, "keys granted more than burst")

    def test_d5_keyed_matches_per_key_buckets(self):
        rng = random.Random(7)
        k = KeyedLimiter(3.0, 4, clock=FakeClock())
        oracles = {}
        t = 0.0
        for _ in range(5000):
            t += rng.expovariate(30.0)
            key, n = rng.randrange(40), rng.choice((1, 2))
            o = oracles.setdefault(key, OracleBucket(3.0, 4, t))
            self.assertEqual(k.try_acquire(key, n, now=t), o.try_acquire(n, t))

    def test_d5_eviction_is_unobservable(self):
        rng = random.Random(8)
        a, b = KeyedLimiter(5.0, 3, clock=FakeClock()), KeyedLimiter(5.0, 3, clock=FakeClock())
        t, evicted_any = 0.0, False
        for step in range(20000):
            t += rng.expovariate(200.0)
            key = rng.randrange(500)
            self.assertEqual(a.try_acquire(key, now=t), b.try_acquire(key, now=t), (step, key))
            if step % 500 == 0:
                before = len(a)
                a.evict_idle(now=t)
                evicted_any |= len(a) < before
        self.assertTrue(evicted_any)
        self.assertLess(len(a), len(b))

    def test_d5_recent_bucket_not_evicted(self):
        k = KeyedLimiter(1.0, 10, clock=FakeClock())
        self.assertTrue(k.try_acquire("hot", 10, now=0.0))
        k.evict_idle(now=9.9)                     # still refilling: at min(9.9, F=0) it holds 0 tokens
        self.assertEqual(len(k), 1)
        self.assertFalse(k.try_acquire("hot", 10, now=9.9))   # 9.9 < 10 tokens; refused, so F stays 0 (AC-3)
        k.evict_idle(now=10.0)                    # D-5 (run 4): judged at min(10, F=0), not yet full
        self.assertEqual(len(k), 1)
        self.assertTrue(k.try_acquire("other", 1, now=10.0))  # F = 10
        k.evict_idle(now=10.0)                    # "hot" full at 10: equivalent to a fresh bucket; "other" is not
        self.assertEqual(len(k), 1)
        self.assertTrue(k.try_acquire("hot", 10, now=10.0))

    # ---- run 4: B-6 clean-room findings (D-2 overflow, D-3 on the keyed path, D-5 with backward times) ----

    def test_d2_numbers_too_large_for_float_raise_value_error(self):
        huge = (10**400, -10**400, Fraction(10**400), Fraction(-10**400, 3))
        b = TokenBucket(1, 1, clock=FakeClock())
        k = KeyedLimiter(1, 1, clock=FakeClock())
        for bad in huge:
            calls = {
                "TokenBucket(rate)": lambda: TokenBucket(bad, 1),
                "TokenBucket(burst)": lambda: TokenBucket(1, bad),
                "KeyedLimiter(rate)": lambda: KeyedLimiter(bad, 1),
                "KeyedLimiter(burst)": lambda: KeyedLimiter(1, bad),
                "TokenBucket.try_acquire(n)": lambda: b.try_acquire(bad),
                "KeyedLimiter.try_acquire(n)": lambda: k.try_acquire("a", bad),
                "TokenBucket.try_acquire(now)": lambda: b.try_acquire(1, now=bad),
                "TokenBucket.available(now)": lambda: b.available(now=bad),
                "KeyedLimiter.try_acquire(now)": lambda: k.try_acquire("a", 1, now=bad),
                "KeyedLimiter.evict_idle(now)": lambda: k.evict_idle(now=bad),
                "TokenBucket(clock)": lambda: TokenBucket(1, 1, clock=lambda: bad),
                "KeyedLimiter(clock).try_acquire": lambda: KeyedLimiter(1, 1, clock=lambda: bad).try_acquire("x"),
            }
            for where, call in calls.items():
                with self.assertRaises(ValueError, msg=f"{where} {bad!r}"):
                    call()
        self.assertEqual(b.available(now=0.0), 1.0)   # rejected calls changed nothing
        self.assertEqual(len(k), 0)
        self.assertTrue(k.try_acquire("a", 1, now=0.0))  # the limiter's time F did not move to 10**400
        self.assertFalse(k.try_acquire("a", 1, now=0.5))
        self.assertTrue(TokenBucket(1, 2**1000, clock=FakeClock()).try_acquire(2**999, now=2**1000))  # large but finite

    def test_d3_keyed_limiter_time_is_limiter_wide_and_monotonic(self):
        # Probe src-4 scenario on the keyed (inlined) path: no double credit when now steps back.
        k = KeyedLimiter(1.0, 10, clock=FakeClock())
        self.assertTrue(k.try_acquire("c", 10, now=0.0))
        self.assertTrue(k.try_acquire("c", 9, now=10.0))      # 1 token left at t=10
        self.assertTrue(k.try_acquire("c", 1, now=5.0))       # decided at F = 10
        self.assertFalse(k.try_acquire("c", 1, now=10.0))     # no time passed since t=10
        # F is limiter-wide: a request of another key at t=20 moves every key's decisions to >= 20.
        self.assertTrue(k.try_acquire("a", 10, now=0.0))      # new key: full, decided at F = 10
        self.assertTrue(k.try_acquire("b", 1, now=20.0))      # F = 20
        self.assertTrue(k.try_acquire("a", 10, now=15.0))     # decided at 20: "a" refilled 10 s since t=10
        self.assertFalse(k.try_acquire("a", 1, now=17.0))     # decided at 20: 0 tokens left
        self.assertTrue(k.try_acquire("a", 1, now=21.0))

    def test_d3_keyed_matches_oracle_on_effective_time(self):
        rng = random.Random(1211)
        k = KeyedLimiter(2.0, 3, clock=FakeClock())
        oracles, t, floor = {}, 0.0, -math.inf
        for step in range(5000):
            r = rng.random()
            t = t - rng.random() * 2 if r < 0.2 else (t if r < 0.3 else t + rng.expovariate(4.0))
            key, n = rng.randrange(20), rng.choice((1, 2, 0.5, 3, 4))
            eff = max(t, floor)
            o = oracles.get(key) or OracleBucket(2.0, 3, eff)  # a new key's bucket is stored only on a grant
            granted = o.try_acquire(n, eff)
            if granted:                                          # D-3 (run 4 iteration 2): F moves only on grants
                floor = eff
                oracles[key] = o
            self.assertEqual(k.try_acquire(key, n, now=t), granted, (step, key, t, eff))

    def test_d5_eviction_is_unobservable_with_backward_times(self):
        # B-6 reproduction: rate 1, burst 10, evict_idle at a time no request has reached yet.
        a, b = KeyedLimiter(1.0, 10, clock=FakeClock()), KeyedLimiter(1.0, 10, clock=FakeClock())
        for lim in (a, b):
            self.assertTrue(lim.try_acquire("k", 10, now=0.0))
        a.evict_idle(now=10.0)
        self.assertEqual(a.try_acquire("k", 10, now=5.0), b.try_acquire("k", 10, now=5.0))
        self.assertFalse(b.try_acquire("k", 10, now=5.0))
        # Random traces with backward steps; a evicts at random times (ahead of, equal to or behind requests).
        rng = random.Random(20261211)
        evicted_any = False
        for case in range(30):
            rate, burst = rng.choice((0.5, 1.0, 5.0)), rng.choice((1, 3, 10))
            a, b = KeyedLimiter(rate, burst, clock=FakeClock()), KeyedLimiter(rate, burst, clock=FakeClock())
            t = 0.0
            for step in range(2000):
                r = rng.random()
                t = t - rng.random() * 5 * burst / rate if r < 0.1 else t + rng.expovariate(rate * 2)
                key, n = rng.randrange(15), rng.choice((1, 1, 2, burst))
                self.assertEqual(a.try_acquire(key, n, now=t), b.try_acquire(key, n, now=t), (case, step, key, t))
                if rng.random() < 0.05:
                    before = len(a)
                    a.evict_idle(now=t + rng.uniform(-2, 2) * burst / rate)
                    evicted_any |= len(a) < before
        self.assertTrue(evicted_any)

    # ---- run 4 iteration 2: clean-room run 4 findings (AC-3 vs D-3, V1, eviction and F test gaps, D-2 underflow) ----

    def test_ac3_keyed_refused_or_raising_call_changes_no_state(self):
        def pair():
            a, c = KeyedLimiter(1.0, 10, clock=FakeClock()), KeyedLimiter(1.0, 10, clock=FakeClock())
            for lim in (a, c):
                self.assertTrue(lim.try_acquire("a", 10, now=0.0))
            return a, c
        # V1: an unhashable key raises TypeError and must not move F.
        a, c = pair()
        with self.assertRaises(TypeError):
            a.try_acquire([], 1, now=100.0)
        self.assertEqual(a.try_acquire("a", 10, now=5.0), c.try_acquire("a", 10, now=5.0))
        self.assertFalse(c.try_acquire("a", 10, now=5.0))
        # A refused request (n > burst) for a new key stores no bucket and does not move F.
        a, c = pair()
        self.assertFalse(a.try_acquire("b", 11, now=1000.0))
        self.assertEqual(len(a), 1)
        self.assertFalse(a.try_acquire("a", 10, now=1.0))   # decided at t=1: 1 token, as in the control
        self.assertFalse(c.try_acquire("a", 10, now=1.0))
        # A refused request for an existing key at a late time does not move F either.
        a, c = pair()
        self.assertFalse(a.try_acquire("a", 20, now=1000.0))
        self.assertTrue(a.try_acquire("a", 3, now=3.0))     # 3 tokens at t=3
        self.assertFalse(a.try_acquire("a", 1, now=3.0))
        # Invalid arguments change nothing.
        a, c = pair()
        for bad in (0, -1, float("nan"), 10**400):
            with self.assertRaises(ValueError):
                a.try_acquire("z", bad, now=500.0)
        self.assertEqual(len(a), 1)
        self.assertTrue(a.try_acquire("a", 2, now=2.0))
        self.assertFalse(a.try_acquire("a", 1, now=2.0))

    def test_d5_eviction_judged_at_min_of_now_and_f(self):
        k = KeyedLimiter(1.0, 10, clock=FakeClock())
        self.assertTrue(k.try_acquire("a", 10, now=0.0))
        self.assertTrue(k.try_acquire("b", 1, now=10.0))    # F = 10; "a" is full at 10 but holds 5 at t=5
        self.assertEqual(k.evict_idle(now=5.0), 0)          # judged at min(5, 10) = 5
        self.assertEqual(len(k), 2)
        self.assertEqual(k.evict_idle(now=10.0), 1)         # judged at 10: "a" full, "b" holds 9
        self.assertEqual(len(k), 1)

    def test_d5_eviction_threshold_is_exact(self):
        k = KeyedLimiter(1.0, 10, clock=FakeClock())
        self.assertTrue(k.try_acquire("a", 10, now=0.0))
        self.assertTrue(k.try_acquire("b", 1, now=9.9999999999))
        self.assertEqual(k.evict_idle(now=9.9999999999), 0)  # "a" holds 9.9999999999 < 10
        self.assertFalse(k.try_acquire("a", 10, now=9.9999999999))

    def test_d3_keyed_negative_times_before_first_grant(self):
        # F starts at -inf: the first grants use their own (negative) times.
        k = KeyedLimiter(1.0, 10, clock=FakeClock(-100.0))
        self.assertTrue(k.try_acquire("a", 10, now=-100.0))
        self.assertTrue(k.try_acquire("a", 5, now=-95.0))    # 5 tokens refilled since t=-100
        self.assertFalse(k.try_acquire("a", 1, now=-95.0))
        self.assertTrue(k.try_acquire("b", 1))               # clock path at t=-100, decided at F=-95
        self.assertFalse(k.try_acquire("a", 1, now=-96.0))   # decided at F=-95: no time passed

    def test_d2_positive_value_that_rounds_to_zero_is_rejected(self):
        tiny = Fraction(1, 10**400)
        with self.assertRaises(ValueError):
            TokenBucket(tiny, 1)
        with self.assertRaises(ValueError):
            TokenBucket(1, 1, clock=FakeClock()).try_acquire(tiny)
        with self.assertRaises(ValueError):
            KeyedLimiter(1, 1, clock=FakeClock()).try_acquire("a", tiny)

    # ---- run 4 iteration 3: clean-room run 4 iteration 2 (default n, non-float reals, binary64 comparisons) ----

    def test_d1_keyed_default_n_is_one(self):
        k = KeyedLimiter(1.0, 2, clock=FakeClock())
        self.assertTrue(k.try_acquire("a", now=0.0))
        self.assertTrue(k.try_acquire("a", now=0.0))
        self.assertFalse(k.try_acquire("a", now=0.0))
        self.assertTrue(k.try_acquire("a", now=1.0))

    def test_d2_non_float_reals_accepted_as_times(self):
        b = TokenBucket(1, 3, clock=FakeClock())
        self.assertTrue(b.try_acquire(3, now=Fraction(1, 2)))
        self.assertEqual(b.available(now=Fraction(5, 2)), 2.0)
        k = KeyedLimiter(1, 3, clock=lambda: Fraction(1, 2))
        self.assertTrue(k.try_acquire("a", 3))
        self.assertFalse(k.try_acquire("a", 1, now=Fraction(5, 4)))
        self.assertTrue(k.try_acquire("a", 1, now=Fraction(3, 2)))
        self.assertEqual(k.evict_idle(now=Fraction(7, 2)), 0)

    def test_d2_float_subclass_values_take_the_checked_path(self):
        class F(float):
            pass
        for bad in (F("inf"), F("-inf"), F("nan")):
            for call in (lambda: TokenBucket(bad, 1), lambda: TokenBucket(1, bad), lambda: KeyedLimiter(bad, 1),
                         lambda: TokenBucket(1, 1, clock=FakeClock()).try_acquire(bad),
                         lambda: TokenBucket(1, 1, clock=FakeClock()).try_acquire(1, now=bad),
                         lambda: KeyedLimiter(1, 1, clock=FakeClock()).try_acquire("a", 1, now=bad),
                         lambda: KeyedLimiter(1, 1, clock=FakeClock()).evict_idle(now=bad)):
                with self.assertRaises(ValueError, msg=repr(bad)):
                    call()
        self.assertTrue(TokenBucket(F(2.0), F(2.0), clock=FakeClock()).try_acquire(F(2.0), now=F(0.5)))

    def test_ac5_comparisons_use_binary64_values(self):
        # D-2 (run 4 iteration 3): numbers are converted to binary64 first; 2**53 + 1 converts to 2**53.
        self.assertTrue(TokenBucket(1, 2**53, clock=FakeClock()).try_acquire(2**53 + 1, now=0.0))
        self.assertFalse(TokenBucket(1, 2**53, clock=FakeClock()).try_acquire(2**53 + 2, now=0.0))
        self.assertTrue(KeyedLimiter(1, 2**53, clock=FakeClock()).try_acquire("a", 2**53 + 1, now=0.0))

    def assertTokensInvariant(self, tokens, burst, where):
        """0 <= tokens <= burst and tokens is never -0.0 (the premise of the 4 equivalent-mutant declarations)."""
        self.assertTrue(0.0 <= tokens <= burst, f"{where}: tokens={tokens!r} burst={burst!r}")
        self.assertFalse(tokens == 0.0 and math.copysign(1.0, tokens) < 0, f"{where}: tokens is -0.0")

    def test_ac2_ac3_invariant_tokens_in_range_and_never_negative_zero(self):
        # B-4: after every operation, on random sequences rich in repeated timestamps, signed zeros, backward
        # jumps and magnitudes up to 1e15, for TokenBucket and the inlined KeyedLimiter path.
        rng = random.Random(20261210)
        for case in range(300):
            rate = rng.choice((1e-3, 0.1, 1.0, 3.0, 1e3, 1e6)) * rng.uniform(0.5, 2.0)
            burst = rng.choice((1e-3, 0.5, 1.0, 4.0, 1e3)) * rng.uniform(0.5, 2.0)
            scale = rng.choice((1.0, 1e3, 1e9, 1e15))
            start = rng.choice((0.0, -0.0, scale))
            b = TokenBucket(rate, burst, clock=FakeClock(start))
            k = KeyedLimiter(rate, burst, clock=FakeClock(start))
            t = start
            for step in range(200):
                r = rng.random()
                if r < 0.25:
                    pass                                   # same timestamp again
                elif r < 0.35:
                    t = rng.choice((0.0, -0.0))            # signed zeros
                elif r < 0.45:
                    t -= rng.random() * scale              # clock step backwards (D-3)
                else:
                    t += rng.expovariate(1.0) * rng.choice((1e-9, 1e-3, 1.0)) * scale / max(rate, 1e-300)
                n = rng.choice((burst, burst / 2, burst * 1.5, 1e-12, 1.0)) or 1.0
                where = f"case {case} step {step} rate={rate!r} burst={burst!r} t={t!r} n={n!r}"
                b.try_acquire(n, now=t)
                self.assertTokensInvariant(b._tokens, b.burst, "TokenBucket " + where)
                self.assertTokensInvariant(b.available(now=t), b.burst, "TokenBucket.available " + where)
                key = rng.randrange(3)
                k.try_acquire(key, n, now=t)
                if rng.random() < 0.05:
                    k.evict_idle(now=t)
                for kk, bucket in k._buckets.items():
                    self.assertTokensInvariant(bucket._tokens, k.burst, f"KeyedLimiter[{kk}] " + where)


if __name__ == "__main__":
    unittest.main()
