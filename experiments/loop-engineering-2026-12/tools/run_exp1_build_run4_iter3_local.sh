#!/bin/bash
# Iteration 3 of build run 4 (after the last perf -> research back-edge, clean-room run 4 iteration 2): tests only.
# exp1 build run 4 iteration 2 (after the perf -> research back-edge for clean-room run 4: D-3 empty index, D-4 '-').
# Iteration 1 is run_exp1_build_run4_local.sh (gates_run4_iter3_local.log). src unchanged in iteration 2.
# exp1 build run 4 (new pipeline run after the B-6 clean-room review), local Windows.
# Fixes D-1(a) (a standalone U+1100..U+1112 in an item is found by the same char in the query) and pins the three
# test gaps B-6 found (re.escape removal, AC-4 upper bound U+1113, query NFC = spec D-5).
# Same gate arguments as run_exp1_build_run3_local.sh except the edge probe: edge_probe_run4.py follows the run-4
# internal contract (_search_naive gets the NFC query chars unmapped); edge_probe.py stays as the run-3 evidence.
# Usage: PY=/path/to/python3.13 bash tools/run_exp1_build_run4_local.sh   (writes loop/02-build/gates_run4_iter3_local.log)
cd "$(dirname "$0")/../01-hangul-chosung" || exit 1
PY="${PY:?set PY to a CPython 3.13 interpreter}"
"$PY" -B ../tools/regress.py --root . --source src/chosung.py --edge-probe loop/03-perf/edge_probe_run4.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --allow-test-update "build run4 iteration 3 (clean-room run 4 iteration 2): added test_d1b_block_bounds_for_every_choseong (first/last syllable of each block match, the neighbours outside do not; kills the block-bound mutants lo-1, hi-1, hi+1 by hand). Added only; no existing test changed; src unchanged." \
 > loop/02-build/gates_run4_iter3_local.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run4_iter3_local.log
touch loop/02-build/gates_run4_iter3_local.DONE
