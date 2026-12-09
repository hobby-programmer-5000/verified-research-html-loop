"""Denser KeyedLimiter acquire/evict race probe: frozen clock, burst 1, many fresh keys per round."""
import sys, threading, importlib.util, random, time
spec = importlib.util.spec_from_file_location("tb", sys.argv[1]); tb = importlib.util.module_from_spec(spec); spec.loader.exec_module(tb)
rounds, K, T = int(sys.argv[2]), 200, 4
sys.setswitchinterval(1e-6)
bad_keys = 0; t0 = time.perf_counter()
for r in range(rounds):
    k = tb.KeyedLimiter(1.0, 1, clock=lambda: 0.0)
    keys = [(r, i) for i in range(K)]
    got = {key: 0 for key in keys}; lock = threading.Lock(); done = threading.Event()
    bar = threading.Barrier(T + 1)
    def worker(seed):
        order = keys[:]; random.Random(seed).shuffle(order); bar.wait()
        for key in order:
            if k.try_acquire(key, 1, now=0.0):
                with lock: got[key] += 1
    def evictor():
        bar.wait()
        while not done.is_set(): k.evict_idle(now=0.0)
    ws = [threading.Thread(target=worker, args=(r * 10 + i,)) for i in range(T)]; ev = threading.Thread(target=evictor)
    for t in ws + [ev]: t.start()
    for t in ws: t.join()
    done.set(); ev.join()
    bad_keys += sum(1 for v in got.values() if v > 1)
print(f"{sys.version.split()[0]} GIL={getattr(sys,'_is_gil_enabled',lambda:True)()} rounds={rounds} keys={rounds*K} keys_over_burst={bad_keys} seconds={time.perf_counter()-t0:.1f}")
