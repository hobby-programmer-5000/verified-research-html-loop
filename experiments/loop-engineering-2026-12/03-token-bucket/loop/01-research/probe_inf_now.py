"""Local probe: TokenBucket (build version, before the D-2 time-value rule) with now = inf twice."""
import importlib.util, sys
spec = importlib.util.spec_from_file_location("tb", sys.argv[1]); tb = importlib.util.module_from_spec(spec); spec.loader.exec_module(tb)
b = tb.TokenBucket(1.0, 3, clock=lambda: 0.0)
print("burst 3, rate 1: acquire 3 at now=inf ->", b.try_acquire(3, now=float("inf")), "tokens", b._tokens, "last", b._last)
print("then available(now=inf) ->", b.available(now=float("inf")), "(inf <= inf, no refill)")
print("a variant using now < last computes", b._tokens, "+ (inf - inf) * 1.0 =", b._tokens + (float("inf") - float("inf")) * 1.0, "-> min(3, nan) =", min(3.0, b._tokens + (float("inf") - float("inf")) * 1.0))
