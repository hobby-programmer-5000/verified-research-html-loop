"""Probe: transliterations of Boost (src-1) and Perfolizer-Classic (src-2) P².

Prints (1) whether the two parabolic formulas agree, (2) max divergence between
incremented (Boost) vs recomputed (Perfolizer) desired positions, (3) relative
error vs exact sample quantile for uniform and lognormal streams, n=100000.
"""
import bisect, math, random

def boost_p2(xs, p):
    h = sorted(xs[:5]); n = [1.0, 2, 3, 4, 5]
    nd = [1.0, 1 + 2 * p, 1 + 4 * p, 3 + 2 * p, 5.0]; dn = [0.0, p / 2, p, (1 + p) / 2, 1.0]
    for x in xs[5:]:
        if x < h[0]: h[0] = x; k = 1
        elif h[4] <= x: h[4] = x; k = 4
        else: k = bisect.bisect_right(h, x)
        for i in range(k, 5): n[i] += 1
        for i in range(5): nd[i] += dn[i]
        for i in range(1, 4):
            d = nd[i] - n[i]; dp = n[i + 1] - n[i]; dm = n[i - 1] - n[i]
            hp = (h[i + 1] - h[i]) / dp; hm = (h[i - 1] - h[i]) / dm
            if (d >= 1 and dp > 1) or (d <= -1 and dm < -1):
                s = 1 if d > 0 else -1
                c = h[i] + s / (dp - dm) * ((s - dm) * hp + (dp - s) * hm)
                if h[i - 1] < c < h[i + 1]: h[i] = c
                else: h[i] += hp if s > 0 else -hm
                n[i] += s
    return h[2]

def perfolizer_classic(xs, p):
    q = sorted(xs[:5]); n = [0, 1, 2, 3, 4]; ns = [0, 2 * p, 4 * p, 2 + 2 * p, 4]; cnt = 5
    for x in xs[5:]:
        if x < q[0]: q[0] = x; k = 0
        elif x < q[1]: k = 0
        elif x < q[2]: k = 1
        elif x < q[3]: k = 2
        elif x < q[4]: k = 3
        else: q[4] = x; k = 3
        for i in range(k + 1, 5): n[i] += 1
        ns[1] = cnt * p / 2; ns[2] = cnt * p; ns[3] = cnt * (1 + p) / 2; ns[4] = cnt
        order = range(1, 4) if p >= 0.5 else range(3, 0, -1)
        for i in order:
            d = ns[i] - n[i]
            if (d >= 1 and n[i + 1] - n[i] > 1) or (d <= -1 and n[i - 1] - n[i] < -1):
                s = 1 if d > 0 else -1
                qs = q[i] + s / (n[i + 1] - n[i - 1]) * ((n[i] - n[i - 1] + s) * (q[i + 1] - q[i]) / (n[i + 1] - n[i])
                                                        + (n[i + 1] - n[i] - s) * (q[i] - q[i - 1]) / (n[i] - n[i - 1]))
                q[i] = qs if q[i - 1] < qs < q[i + 1] else q[i] + s * (q[i + s] - q[i]) / (n[i + s] - n[i])
                n[i] += s
        cnt += 1
    return q[2]

def exact(xs, p):  # linear-interpolation sample quantile (Hyndman-Fan type 7)
    s = sorted(xs); h = (len(s) - 1) * p; lo = math.floor(h)
    return s[lo] + (h - lo) * (s[min(lo + 1, len(s) - 1)] - s[lo])

rng = random.Random(1985)
streams = {"uniform": [rng.random() for _ in range(100_000)],
           "lognormal(0,1)": [rng.lognormvariate(0, 1) for _ in range(100_000)]}
print("n_per_stream 100000 seed 1985")
for name, xs in streams.items():
    for p in (0.5, 0.95, 0.99):
        b, f, e = boost_p2(xs, p), perfolizer_classic(xs, p), exact(xs, p)
        print(f"{name} p={p} exact={e:.6f} boost={b:.6f} perfolizer={f:.6f} "
              f"relerr_boost={abs(b-e)/e*100:.3f}% relerr_perf={abs(f-e)/e*100:.3f}% boost_vs_perf_absdiff={abs(b-f):.3e}")
# drift of incremented desired positions after 1e6 steps
p = 0.99; nd = 1 + 4 * p
for _ in range(1_000_000 - 5): nd += p
print(f"desired_pos_drift p=0.99 steps=999995 incremented={nd!r} recomputed={(1_000_000 - 1) * p + 1!r} absdiff={abs(nd - ((1_000_000 - 1) * p + 1)):.3e}")
