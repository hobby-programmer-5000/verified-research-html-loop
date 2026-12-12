"""B4: L7 calls a receiver "noncuda" (GPU-BENCH-01 stays) on evidence that does not prove it:
 (a) an instance of a local class with no bases and no own synchronize(), e.g. a proxy that forwards to a CUDA stream
     through __getattr__ (vacuous "all bases are non-CUDA");
 (b) a class-body alias `synchronize = cuda_sync` (only `def synchronize` counts as an own method, so the class falls
     back to the vacuous base rule);
 (c) `self.synchronize = lambda: None` in ONE class makes every `self.synchronize()` in the file non-CUDA, even in a
     subclass of torch.cuda.Stream (receivers are matched by ast.dump text, not by scope).
Each file really synchronizes CUDA before reading the clock; each is reported GPU-BENCH-01 HIGH (false positive).
Control: the same files without the L7 proof (a plain unknown receiver) are cleared.

Run: python -X utf8 -B b4_l7_noncuda_proof_false_positives.py   (temp dir only)
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

CUR = Path(os.environ.get("PERF_CURRENT", Path(__file__).resolve().parent.parent / "current"))
SCAN = CUR / "skills/perf-debug-engineering/scripts/leak_pattern_scan.py"
HEAD = ("import time\nimport torch\n"
        "torch.backends.cuda.matmul.allow_tf32 = False\n")
CASES = {
    "a_getattr_proxy": HEAD + (
        "class StreamProxy:\n"
        "    def __init__(self, inner):\n        self._inner = inner\n"
        "    def __getattr__(self, name):\n        return getattr(self._inner, name)\n"
        "def bench(x, s_factory):\n"
        "    s = StreamProxy(s_factory())\n"
        "    t0 = time.perf_counter(); y = x.cuda() @ x.cuda(); s.synchronize()\n"
        "    return time.perf_counter() - t0\n"),
    "b_class_body_alias": HEAD + (
        "from gpu_utils import cuda_sync\n"
        "class Sync:\n    synchronize = staticmethod(cuda_sync)\n"
        "def bench(x):\n"
        "    s = Sync()\n"
        "    t0 = time.perf_counter(); y = x.cuda() @ x.cuda(); s.synchronize()\n"
        "    return time.perf_counter() - t0\n"),
    "c_self_patch_other_class": HEAD + (
        "class Dummy:\n    def __init__(self):\n        self.synchronize = lambda: None\n"
        "class Timed(torch.cuda.Stream):\n"
        "    def run(self, x):\n"
        "        t0 = time.perf_counter(); y = x.cuda() @ x.cuda(); self.synchronize()\n"
        "        return time.perf_counter() - t0\n"),
}
CONTROL = HEAD + ("def bench(x, s):\n"
                  "    t0 = time.perf_counter(); y = x.cuda() @ x.cuda(); s.synchronize()\n"
                  "    return time.perf_counter() - t0\n")


def rules(src):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "b.py"
        p.write_text(src, encoding="utf-8")
        out = subprocess.run([sys.executable, "-B", str(SCAN), str(p), "--json"], capture_output=True, text=True)
        return sorted(f["rule"] for f in json.loads(out.stdout)["findings"])


ctrl = rules(CONTROL)
print("control (parameter receiver):", ctrl)
hits = 0
for name, src in CASES.items():
    r = rules(src)
    hits += "GPU-BENCH-01" in r
    print(f"{name:28s}:", r)
print("REPRODUCED" if hits == len(CASES) and "GPU-BENCH-01" not in ctrl else f"PARTIAL {hits}/{len(CASES)}")
