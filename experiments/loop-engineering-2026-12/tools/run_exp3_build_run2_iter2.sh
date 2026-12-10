#!/bin/bash
# exp3 build run 2, iteration 2: declare the two survivors equivalent (probe loop/02-build/probe_equivalent_mutants.py)
cd "$(dirname "$0")/../03-token-bucket" || exit 1
P="probe_equivalent_mutants.py: 60000 sequences, 0 differing public results; control mutant tokens>=n -> > differs in 50652"
python3 -B ../tools/regress.py --root . --source src/token_bucket.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --equivalent "1=now<=last -> now<last: at now==last (finite, D-2 rejects inf) the mutant returns min(burst, tokens+0.0) == tokens since 0 <= tokens <= burst and tokens is never -0.0; $P" \
 --equivalent "7=now>last -> now>=last: at now==last it assigns an equal value (only 0.0 vs -0.0 can differ, which no later subtraction can observe); $P" \
 > loop/02-build/gates_run2_iter2.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run2_iter2.log
