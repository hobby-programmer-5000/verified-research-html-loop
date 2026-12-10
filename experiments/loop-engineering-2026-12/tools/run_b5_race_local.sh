#!/bin/bash
# B-5: KeyedLimiter acquire/evict race probe on a local multi-core machine, more threads and rounds than the cloud
# (4 workers, 200 rounds), for the current source and for the run-1 racy version (bench/baseline_token_bucket.py,
# bucket consumed outside the limiter lock). Usage: PY=<3.13> PYT=<3.13t> bash tools/run_b5_race_local.sh
cd "$(dirname "$0")/../03-token-bucket" || exit 1
OUT=loop/03-perf/race_probe_b5_local.txt
{
  echo "# B-5 $(date -Is); $("$PY" -c 'import os,platform;print(platform.processor(), "logical CPUs", os.cpu_count())')"
  echo "# columns: version GIL threads(workers+1 evictor) rounds keys keys_over_burst seconds"
  for impl in src/token_bucket.py bench/baseline_token_bucket.py; do
    for T in 4 11; do
      R=1000; [ "$impl" = bench/baseline_token_bucket.py ] && R=200
      echo "## $impl threads=$T rounds=$R"
      "$PY"  -B ../tools/race_probe_keyed2.py "$impl" "$R" "$T"
      "$PYT" -B ../tools/race_probe_keyed2.py "$impl" "$R" "$T"
    done
  done
  echo "# end $(date -Is)"
} > "$OUT" 2>&1
touch loop/03-perf/race_probe_b5_local.DONE
