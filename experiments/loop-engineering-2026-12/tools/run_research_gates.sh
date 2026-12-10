#!/bin/bash
# Research Gates A-C for one experiment, as the cloud run did (gates.log), written to a new log so the cloud log stays.
# Usage: PY=/path/to/python3.13 bash tools/run_research_gates.sh <experiment-dir> <log-name> [cache-name]
#   e.g. bash tools/run_research_gates.sh 01-hangul-chosung gates_run3.log ledger_cache_run3.json
# Gate A runs with --check-live (network); the cache file is a new name so the cloud cache stays untouched.
set -u
PY="${PY:-python3}"
SK="${LOOP_SKILLS:-$HOME/.claude/skills}/verified-research-html-loop/scripts"
EXP="$1"; LOG="$2"; CACHE="${3:-ledger_cache_local.json}"
cd "$(dirname "$0")/../$EXP/loop/01-research" || exit 1
{
  echo "# research gates $(date -Is) ($EXP, $("$PY" -c 'import sys;print(sys.version.split()[0])'))"
  echo "### Gate A (with --check-live)"
  "$PY" -X utf8 -B "$SK/verify_evidence_ledger.py" --ledger evidence_ledger.json --check-excerpts --check-live \
    --cache-file "$CACHE" brief.html
  echo "gateA_exit=$?"
  "$PY" -X utf8 -B "$SK/verify_evidence_ledger.py" --ledger evidence_ledger.json --check-excerpts --check-live \
    --cache-file "$CACHE" --json brief.html > "${LOG%.log}_gateA.json"
  echo "gateA_json_exit=$? (${LOG%.log}_gateA.json)"
  echo "### Gate B"
  for f in brief.html spec.md evidence_ledger.json; do
    "$PY" -X utf8 -B "$SK/verify_report_gates.py" "$f"
    echo "gateB_exit[$f]=$?"
  done
  echo "### Gate C"
  "$PY" -X utf8 -B "$SK/verify_html_gates.py" --level aaa brief.html
  echo "gateC_exit=$?"
} > "$LOG" 2>&1
grep -E "_exit|^\[" "$LOG"
