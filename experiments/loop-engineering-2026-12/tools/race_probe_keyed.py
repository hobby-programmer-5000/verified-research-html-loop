import sys, threading, importlib.util
spec = importlib.util.spec_from_file_location("tb", sys.argv[1]); tb = importlib.util.module_from_spec(spec); spec.loader.exec_module(tb)
sys.setswitchinterval(1e-6)
rounds, T = int(sys.argv[2]), 4
k = tb.KeyedLimiter(1.0, 1, clock=lambda: 0.0)
over = 0
for r in range(rounds):
    key = ("k", r)
    bar = threading.Barrier(T + 1)
    got = [0] * T
    def worker(i):
        bar.wait()
        for _ in range(3):
            if k.try_acquire(key, 1, now=0.0):
                got[i] += 1
    def evictor():
        bar.wait()
        for _ in range(20):
            k.evict_idle(now=0.0)
    ths = [threading.Thread(target=worker, args=(i,)) for i in range(T)] + [threading.Thread(target=evictor)]
    for t in ths: t.start()
    for t in ths: t.join()
    if sum(got) > 1: over += 1
print(f"{sys.version.split()[0]} GIL={getattr(sys,'_is_gil_enabled',lambda:True)()} rounds={rounds} rounds_with_more_than_burst_grants={over}")
