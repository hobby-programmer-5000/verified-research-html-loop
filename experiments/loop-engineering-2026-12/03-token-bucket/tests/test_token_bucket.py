"""Tests for src/token_bucket.py against loop/01-research/spec.md (AC-n / D-n tags in names)."""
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
        k.evict_idle(now=9.9)                     # still refilling: 9.9 < 10 tokens
        self.assertEqual(len(k), 1)
        self.assertFalse(k.try_acquire("hot", 10, now=9.9))
        k.evict_idle(now=10.0)                    # full again: equivalent to a fresh bucket
        self.assertEqual(len(k), 0)


if __name__ == "__main__":
    unittest.main()
