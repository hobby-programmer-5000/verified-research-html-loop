#!/bin/bash
cd "$(dirname "$0")/../01-hangul-chosung" || exit 1
python3 -B ../tools/regress.py --root . --source src/chosung.py --edge-probe loop/03-perf/edge_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 > loop/02-build/gates_run2.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run2.log
