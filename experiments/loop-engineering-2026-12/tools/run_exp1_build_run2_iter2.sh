#!/bin/bash
# exp1 build run 2, iteration 2: watchdog in TestSpec.setUp + multi-hit test (mutant #14 hung the suite -> TIMEOUT)
cd "$(dirname "$0")/../01-hangul-chosung" || exit 1
python3 -B ../tools/regress.py --root . --source src/chosung.py --edge-probe loop/03-perf/edge_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --allow-test-update "build run2 iter2: per-test SIGALRM watchdog (20 s) so a non-terminating search fails instead of hanging; test_d2_multi_hit_search_advances_past_each_hit" \
 > loop/02-build/gates_run2_iter2.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run2_iter2.log
