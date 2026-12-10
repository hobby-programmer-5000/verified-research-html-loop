#!/bin/bash
# exp1 build run 4 (new pipeline run after the B-6 clean-room review), local Windows.
# Fixes D-1(a) (a standalone U+1100..U+1112 in an item is found by the same char in the query) and pins the three
# test gaps B-6 found (re.escape removal, AC-4 upper bound U+1113, query NFC = spec D-5).
# Same gate arguments as run_exp1_build_run3_local.sh except the edge probe: edge_probe_run4.py follows the run-4
# internal contract (_search_naive gets the NFC query chars unmapped); edge_probe.py stays as the run-3 evidence.
# Usage: PY=/path/to/python3.13 bash tools/run_exp1_build_run4_local.sh   (writes loop/02-build/gates_run4_local.log)
cd "$(dirname "$0")/../01-hangul-chosung" || exit 1
PY="${PY:?set PY to a CPython 3.13 interpreter}"
"$PY" -B ../tools/regress.py --root . --source src/chosung.py --edge-probe loop/03-perf/edge_probe_run4.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --allow-test-update "build run4 (B-6): (1) oracle_char_match now also returns True when a conjoining choseong query char, mapped to its compat letter, equals the item char: AC-4 gives it the meaning of the compat letter, which matches itself by D-1(a); the old oracle said query U+1100 does not match item ㄱ, which src always did (no existing test had that pair). (2) oracle_search NFC-normalizes the query (new spec D-5); all existing oracle queries are already NFC, so no existing expectation changes. (3) Added tests: test_d1a_standalone_conjoining_choseong_item_matches_itself (the B-6 defect, failed before the fix), test_ac4_range_upper_bound_u1113_is_literal, test_d4_regex_metacharacters_are_literal, test_d5_query_is_nfc_normalized, test_differential_conjoining_metachar_newline_alphabet_vs_oracle. No assertion removed or weakened." \
 > loop/02-build/gates_run4_local.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run4_local.log
touch loop/02-build/gates_run4_local.DONE
