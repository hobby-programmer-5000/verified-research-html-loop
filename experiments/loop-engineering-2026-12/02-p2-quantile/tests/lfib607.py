"""Python port of boost::random::lagged_fibonacci607 with its default seed (Boost 1.83):
lagged_fibonacci_01_engine<double, 48, 607, 273>, seeded from minstd_rand0(331) via
generator_seed_seq and seed_array_real<48> (two 32-bit words per state element)."""

LONG_LAG, SHORT_LAG, W = 607, 273, 48


def lagged_fibonacci607(n, seed=331):
    m = 2147483647
    s = seed % m or 1
    words = []
    for _ in range(2 * LONG_LAG):
        s = (16807 * s) % m
        words.append(s)
    divisor = 1.0 / 2.0 ** W
    x = []
    for j in range(LONG_LAG):
        val = 0.0
        mult = divisor
        val += words[2 * j] * mult
        mult *= 4294967296.0
        val += (words[2 * j + 1] & 0xFFFF) * mult
        x.append(val)
    out, i = [], LONG_LAG
    while len(out) < n:
        if i >= LONG_LAG:
            for j in range(SHORT_LAG):
                t = x[j] + x[j + (LONG_LAG - SHORT_LAG)]
                x[j] = t - 1.0 if t >= 1.0 else t
            for j in range(SHORT_LAG, LONG_LAG):
                t = x[j] + x[j - SHORT_LAG]
                x[j] = t - 1.0 if t >= 1.0 else t
            i = 0
        out.append(x[i]); i += 1
    return out


if __name__ == "__main__":  # self-check needs loop/01-research/boost_probe
    import subprocess, hashlib
    n = 1_000_000
    ref = [float.fromhex(t) for t in subprocess.run(["boost_probe/boost_probe", "rng", str(n)], capture_output=True, text=True, check=True).stdout.split()]
    got = lagged_fibonacci607(n)
    mism = sum(1 for a, b in zip(ref, got) if a != b)
    h = lambda xs: hashlib.sha256("".join(v.hex() for v in xs).encode()).hexdigest()
    print(f"lagged_fibonacci607 port vs compiled Boost 1.83: {n} samples, bit mismatches {mism}")
    print(f"sha256(hex of first 100000) boost {h(ref[:100000])} port {h(got[:100000])}")
