#!/bin/bash
cd "$(dirname "$0")/../03-token-bucket" || exit 1
python3 -B ../tools/regress.py --root . --source src/token_bucket.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --allow-test-update "build run 2 (spec D-2 extended to time values): added test_d2_time_values_must_be_finite_reals; earlier in this build: test_d4_keyed_concurrent_acquire_and_evict_never_exceed_burst" \
 > loop/02-build/gates_run2.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run2.log
