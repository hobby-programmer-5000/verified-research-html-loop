"""Tests for src/p2.py against loop/01-research/spec.md (AC-n / D-n tags in names)."""
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from p2 import MultiQuantile, P2Quantile  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfib607 import lagged_fibonacci607  # noqa: E402


def ref_estimates(xs, p):
    """Independent transliteration of src-2 (Perfolizer, Classic init); estimate after each add."""
    q = [0.0] * 5
    n = [0] * 5
    ns = [0.0] * 5
    count = 0
    out = []

    def adjust(i):
        d = ns[i] - n[i]
        if (d >= 1 and n[i + 1] - n[i] > 1) or (d <= -1 and n[i - 1] - n[i] < -1):
            s = 1 if d > 0 else -1
            qs = q[i] + s / (n[i + 1] - n[i - 1]) * (
                (n[i] - n[i - 1] + s) * (q[i + 1] - q[i]) / (n[i + 1] - n[i])
                + (n[i + 1] - n[i] - s) * (q[i] - q[i - 1]) / (n[i] - n[i - 1]))
            if q[i - 1] < qs < q[i + 1]:
                q[i] = qs
            else:
                q[i] = q[i] + s * (q[i + s] - q[i]) / (n[i + s] - n[i])
            n[i] += s

    for x in xs:
        if count < 5:
            q[count] = x
            count += 1
            if count == 5:
                q.sort()
                n[:] = [0, 1, 2, 3, 4]
                ns[:] = [0, 2 * p, 4 * p, 2 + 2 * p, 4]
            head = sorted(q[:count])
            out.append(head[round((count - 1) * p)])
            continue
        if x < q[0]:
            q[0] = x; k = 0
        elif x < q[1]:
            k = 0
        elif x < q[2]:
            k = 1
        elif x < q[3]:
            k = 2
        elif x < q[4]:
            k = 3
        else:
            q[4] = x; k = 3
        for i in range(k + 1, 5):
            n[i] += 1
        ns[1] = count * p / 2
        ns[2] = count * p
        ns[3] = count * (1 + p) / 2
        ns[4] = count
        for i in (range(1, 4) if p >= 0.5 else range(3, 0, -1)):
            adjust(i)
        count += 1
        out.append(q[2])
    return out


def streams(seed):
    rng = random.Random(seed)
    return {
        "uniform": [rng.random() for _ in range(3000)],
        "lognormal": [rng.lognormvariate(0, 1.5) for _ in range(3000)],
        "ties": [float(rng.randint(0, 4)) for _ in range(3000)],
        "ascending": [float(i) for i in range(2000)],
        "descending": [float(-i) for i in range(2000)],
        "constant": [7.0] * 500,
        "negative_mixed": [rng.gauss(-3, 10) for _ in range(3000)],
    }


class TestP2(unittest.TestCase):
    PS = (0.01, 0.1, 0.25, 0.5, 0.75, 0.95, 0.99)

    def assertSameSequence(self, got, want, ctx):
        """Exact element-wise equality; reports the first mismatch instead of a slow full diff."""
        self.assertEqual(len(got), len(want), ctx)
        for i, (g, w) in enumerate(zip(got, want)):
            if g != w:
                self.fail(f"{ctx}: first mismatch at index {i}: got {g!r}, want {w!r}")

    def test_ac1_initialization_after_five(self):
        est = P2Quantile(0.95)
        for x in (5.0, 1.0, 4.0, 2.0, 3.0):
            est.add(x)
        heights, positions = est.markers()
        self.assertEqual(heights, (1.0, 2.0, 3.0, 4.0, 5.0))
        self.assertEqual(positions, (0, 1, 2, 3, 4))

    def test_ac2_extremes_are_min_and_max(self):
        for name, xs in streams(2).items():
            for p in (0.05, 0.5, 0.99):
                est = P2Quantile(p)
                for i, x in enumerate(xs, 1):
                    est.add(x)
                    if i >= 5:
                        h, _ = est.markers()
                        self.assertEqual((h[0], h[4]), (min(xs[:i]), max(xs[:i])), (name, p, i))

    def test_ac3_ac4_ac7_differential_vs_src2_reference(self):
        for seed in (1, 2, 3):
            for name, xs in streams(seed).items():
                for p in self.PS:
                    est = P2Quantile(p)
                    got = []
                    for x in xs:
                        est.add(x)
                        got.append(est.quantile())
                    self.assertSameSequence(got, ref_estimates(xs, p), (seed, name, p))

    def test_ac4_desired_positions_not_accumulated(self):
        # Over 200k steps an accumulating variant drifts; the recomputed one must match the reference exactly.
        rng = random.Random(9)
        xs = [rng.random() for _ in range(200_000)]
        est = P2Quantile(0.99)
        est.extend(xs)
        self.assertEqual(est.quantile(), ref_estimates(xs, 0.99)[-1])

    def test_ac5_small_n_exact_with_half_even_rounding(self):
        cases = [
            ([3.0], 0.5, 3.0),
            ([3.0, 1.0], 0.25, 1.0),          # round(0.25) = 0
            ([3.0, 1.0], 0.75, 3.0),          # round(0.75) = 1
            ([3.0, 1.0, 2.0], 0.25, 1.0),     # round(0.5) = 0 (half to even)
            ([3.0, 1.0, 2.0], 0.75, 3.0),     # round(1.5) = 2
            ([9.0, 7.0, 8.0, 6.0, 5.0], 0.5, 7.0),
            ([9.0, 7.0, 8.0, 6.0, 5.0], 0.99, 9.0),
        ]
        for xs, p, want in cases:
            est = P2Quantile(p)
            est.extend(xs)
            self.assertEqual(est.quantile(), want, (xs, p))
        est = P2Quantile(0.5)
        est.extend([1.0, 2.0, 3.0, 4.0, 5.0, 100.0])
        self.assertEqual(est.quantile(), est.markers()[0][2])

    def test_ac6_marker_invariants(self):
        for name, xs in streams(4).items():
            for p in (0.1, 0.5, 0.95, 0.99):
                est = P2Quantile(p)
                for i, x in enumerate(xs, 1):
                    est.add(x)
                    if i >= 5:
                        h, pos = est.markers()
                        self.assertTrue(all(h[j] <= h[j + 1] for j in range(4)), (name, p, i, h))
                        self.assertEqual(pos[0], 0)
                        self.assertEqual(pos[4], i - 1)
                        self.assertTrue(all(pos[j] < pos[j + 1] for j in range(4)), (name, p, i, pos))

    def test_ac8_accuracy_on_boost_test_stream(self):
        # src-3 stream: first 100,000 values of boost::lagged_fibonacci607 (default seed).
        xs = lagged_fibonacci607(100_000)
        self.assertEqual(xs[:3], [0.395621831304215, 0.794197046286591, 0.9830411063146585])
        s = sorted(xs)
        for p in (0.5, 0.95, 0.99):
            h = (len(s) - 1) * p
            lo = math.floor(h)
            exact = s[lo] + (h - lo) * (s[lo + 1] - s[lo])
            est = P2Quantile(p)
            est.extend(xs)
            q = est.quantile()
            self.assertLessEqual(abs(q - exact) / exact, 0.01, p)
            self.assertLessEqual(abs(q - p) / p, 0.01, p)

    def test_d1_multiquantile_equals_independent_estimators(self):
        xs = streams(5)["lognormal"]
        mq = MultiQuantile((0.95, 0.99))
        mq.extend(xs)
        singles = {}
        for p in (0.95, 0.99):
            e = P2Quantile(p)
            for x in xs:
                e.add(x)
            singles[p] = e.quantile()
        self.assertEqual(mq.quantiles(), singles)
        self.assertEqual(mq.count, len(xs))

    def test_d1_extend_equals_repeated_add(self):
        xs = streams(6)["negative_mixed"]
        a, b = P2Quantile(0.95), P2Quantile(0.95)
        a.extend(xs)
        for x in xs:
            b.add(x)
        self.assertEqual((a.quantile(), a.markers(), a.count), (b.quantile(), b.markers(), b.count))

    def test_d1_int_observations_accepted(self):
        est = P2Quantile(0.5)
        est.extend([1, 2, 3, 4, 5, 6, 7])
        self.assertIsInstance(est.quantile(), float)

    def test_d2_invalid_inputs(self):
        for bad_p in (0, 1, -0.1, 1.5, float("nan"), float("inf")):
            with self.assertRaises(ValueError, msg=repr(bad_p)):
                P2Quantile(bad_p)
        for bad_p in (True, "0.5", None):
            with self.assertRaises(TypeError, msg=repr(bad_p)):
                P2Quantile(bad_p)
        est = P2Quantile(0.5)
        with self.assertRaises(ValueError):
            est.quantile()
        for bad in (True, "1", None, [1.0]):
            with self.assertRaises(TypeError, msg=repr(bad)):
                est.add(bad)
        for bad in (float("nan"), float("inf"), float("-inf"), 10 ** 400):
            with self.assertRaises(ValueError, msg=repr(bad)):
                est.add(bad)
        self.assertEqual(est.count, 0)
        for bad_ps in ((), (0.5, 0.5), (0.5, 1.0)):
            with self.assertRaises(ValueError, msg=repr(bad_ps)):
                MultiQuantile(bad_ps)
        with self.assertRaises(ValueError):
            MultiQuantile((0.5,)).quantiles()

    def test_d2_extend_rejects_non_finite_on_every_path(self):
        # extend() has a list/tuple fast path and a generic path; both must validate (D-2),
        # and observations before the invalid one are kept.
        nan, inf = float("nan"), float("inf")
        for prefix in ([], [0.25], [0.25] * 7, [1, 0.25]):
            for bad in (nan, inf, -inf):
                for tail in ([], [0.5]):
                    for wrap in (list, tuple, iter):
                        for make in (lambda: P2Quantile(0.95), lambda: MultiQuantile((0.95,)),
                                     lambda: MultiQuantile((0.95, 0.99)), lambda: MultiQuantile((0.5, 0.95, 0.99))):
                            est = make()
                            with self.assertRaises(ValueError, msg=(prefix, bad, tail, wrap)):
                                est.extend(wrap(prefix + [bad] + tail))
                            self.assertEqual(est.count, len(prefix), (prefix, bad, tail, wrap))

    def test_d3_signed_zero_follows_src2_max_branch(self):
        # src-2: "else if (value < q[4]) k = 3; else { q[4] = value; k = 3; }" -> -0.0 replaces 0.0 as max.
        est = P2Quantile(0.95)
        for x in (0.0, 0.0, 0.0, 0.0, 0.0, -0.0):
            est.add(x)
        heights, _ = est.markers()
        self.assertEqual(math.copysign(1.0, heights[4]), -1.0)
        self.assertEqual(math.copysign(1.0, heights[0]), 1.0)

    def test_d3_extend_equals_add_bitwise(self):
        # extend() on a list/tuple of floats has its own loop; it must match add() by repr,
        # so the sign of zero counts. Chunks also start before and after the 5th observation.
        rng = random.Random(4378)
        for trial in range(60):
            pool = ([rng.lognormvariate(0, 1) for _ in range(50)], [0.0, -0.0, 1.0, -1.0], [0.0, -0.0, -1.0, -2.0])[trial % 3]
            xs = [rng.choice(pool) for _ in range(rng.randint(1, 400))]
            for p in (0.1, 0.5, 0.99):
                a, b = P2Quantile(p), P2Quantile(p)
                for x in xs:
                    a.add(x)
                cut = rng.randint(0, len(xs))
                b.extend(xs[:cut])
                b.extend(tuple(xs[cut:]))
                self.assertEqual(repr((a.count, a.markers(), a.quantile())),
                                 repr((b.count, b.markers(), b.quantile())), (trial, p))
            m1, m2 = MultiQuantile((0.95, 0.99)), MultiQuantile((0.95, 0.99))
            for x in xs:
                m1.add(x)
            m2.extend(xs)
            self.assertEqual(repr(m1.quantiles()), repr(m2.quantiles()), trial)

    def test_d4_constant_size_state(self):
        est = P2Quantile(0.99)
        self.assertFalse(hasattr(est, "__dict__"))
        est.extend(random.Random(7).random() for _ in range(50_000))
        for name in type(est).__slots__:
            v = getattr(est, name)
            if isinstance(v, (list, tuple)):
                self.assertLessEqual(len(v), 5, name)


if __name__ == "__main__":
    unittest.main()
