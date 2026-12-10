#!/bin/bash
cd "$(dirname "$0")/../03-token-bucket" || exit 1
python3 -B ../tools/regress.py --root . --source src/token_bucket.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 > loop/02-build/gates_iter2.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_iter2.log
