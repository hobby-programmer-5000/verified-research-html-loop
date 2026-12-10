#!/bin/bash
# exp1 build run 3 (after the D-1/C-3 research back-edge), local Windows: B-3, cross-platform test watchdog.
# Same gate arguments as run_exp1_build_run2_iter2.sh; PY instead of python3 (Store alias on Windows).
# Usage: PY=/path/to/python3.13 bash tools/run_exp1_build_run3_local.sh   (writes loop/02-build/gates_run3_local.log)
cd "$(dirname "$0")/../01-hangul-chosung" || exit 1
PY="${PY:?set PY to a CPython 3.13 interpreter}"
"$PY" -B ../tools/regress.py --root . --source src/chosung.py --edge-probe loop/03-perf/edge_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --allow-test-update "build run3 (B-3): the per-test watchdog used SIGALRM, which Windows lacks, so mutant #14 (starts[i + 1] -> starts[i - 1]) hung the suite there. Now a timer thread + _thread.interrupt_main(SIGINT) raises TimeoutError in the test on every OS, with faulthandler.dump_traceback_later(2x, exit=True) as a backstop. Same 20 s limit; no assertion changed." \
 > loop/02-build/gates_run3_local.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run3_local.log
touch loop/02-build/gates_run3_local.DONE
