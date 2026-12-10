#!/bin/bash
# exp3 perf iteration 2: same gate, survivors declared equivalent (loop/03-perf/probe_equivalent_mutants.py)
cd "$(dirname "$0")/../03-token-bucket" || exit 1
P="loop/03-perf/probe_equivalent_mutants.py: 60000 sequences, 0 differing public results; controls tokens>=n -> > differ in 37398 (TokenBucket) and 50430 (inlined KeyedLimiter path)"
A="at now==last (finite: D-2 rejects inf) the mutant returns min(burst, tokens+0.0) == tokens since 0 <= tokens <= burst and tokens is never -0.0"
B="at now==last it stores an equal value (0.0 vs -0.0 only, unobservable by later subtraction)"
taskset -c 0-2 python3 -B ../tools/regress.py --root . --source src/token_bucket.py --edge-probe loop/03-perf/parity_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --equivalent "5=TokenBucket._tokens_at now<=last -> <: $A; $P" \
 --equivalent "11=TokenBucket.try_acquire now>last -> >=: $B; $P" \
 --equivalent "14=KeyedLimiter inlined now<=last -> <: $A; $P" \
 --equivalent "20=KeyedLimiter inlined now>last -> >=: $B; $P" \
 > loop/03-perf/regression.log 2>&1
echo "regress_exit=$?" >> loop/03-perf/regression.log
