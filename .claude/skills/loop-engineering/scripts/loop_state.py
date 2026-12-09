#!/usr/bin/env python3
"""Loop Engineering stage ledger: enforces research -> build -> perf ordering.

Deterministic, stdlib-only (Python 3.10+) state machine for the three-stage
Loop Engineering pipeline:

    1. research  -> verified-research-html-loop
    2. build     -> sandbox-build-verify-loop
    3. perf      -> perf-debug-engineering

It never runs the stage skills itself. It records what each stage produced,
refuses out-of-order starts, requires on-disk evidence for every pass, caps
back-edges (re-opening an earlier stage), and forces a build re-gate after any
performance change so speedups cannot silently break correctness.

Exit codes:
    0  ok (status: every stage VERIFIED_PASS or SKIPPED)
    1  status: pipeline incomplete
    2  status: pipeline halted or blocked
    3  status: complete, but at least one stage is PARTIAL_VERIFIED
    4  bad arguments or missing/corrupt state file
    20 ORDER_VIOLATION        upstream stage not passed, or stage not startable
    21 MISSING_EVIDENCE       artifact/regression evidence absent on disk
    22 BACKEDGE_BUDGET        back-edge budget exhausted (pipeline halted)
    23 INVALID_TRANSITION     transition not allowed from the current status
    24 STALE_EVIDENCE         an artifact was last modified before the stage was started
                              (work done outside the ledger); pass --allow-preexisting REASON
                              to accept deliberately reused evidence, which is recorded
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

STAGES = ("research", "build", "perf")
SKILLS = {
    "research": "verified-research-html-loop",
    "build": "sandbox-build-verify-loop",
    "perf": "perf-debug-engineering",
}
SKIPPABLE = {"research", "perf"}
PASSING = {"VERIFIED_PASS", "PARTIAL_VERIFIED", "SKIPPED"}
FAILING = {"BLOCKED_SPEC_CONFLICT", "HALTED_LOOP_BUDGET"}
FINISH_STATUSES = ("VERIFIED_PASS", "PARTIAL_VERIFIED", "BLOCKED_SPEC_CONFLICT", "HALTED_LOOP_BUDGET")
DEFAULT_STATE = os.path.join(".loop-engineering", "state.json")

EXIT_OK, EXIT_INCOMPLETE, EXIT_FAILED, EXIT_PARTIAL, EXIT_ARGS = 0, 1, 2, 3, 4
EXIT_ORDER, EXIT_EVIDENCE, EXIT_BACKEDGE, EXIT_TRANSITION, EXIT_STALE = 20, 21, 22, 23, 24
# Filesystem timestamps can be coarser than the wall clock; allow this much slack.
MTIME_SLACK_S = 2.0


class LoopError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _rel(path: str) -> str:
    """Store paths relative to cwd when possible so reports never leak home paths."""
    p = Path(path).resolve()
    try:
        return p.relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            state = json.load(fh)
    except FileNotFoundError:
        raise LoopError(EXIT_ARGS, f"state file not found: {path} (run `init` first)")
    except json.JSONDecodeError as exc:
        raise LoopError(EXIT_ARGS, f"state file is not valid JSON: {exc}")
    if set(state.get("stages", {})) != set(STAGES):
        raise LoopError(EXIT_ARGS, "state file has an unexpected stage set")
    return state


def save(path: str, state: dict) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".state-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(state, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def _event(state: dict, kind: str, stage: str, **extra) -> None:
    state["history"].append({"utc": _now(), "event": kind, "stage": stage, **extra})


def _stage(name: str) -> str:
    if name not in STAGES:
        raise LoopError(EXIT_ARGS, f"unknown stage {name!r}; expected one of {', '.join(STAGES)}")
    return name


def _require_existing(paths: list[str], what: str) -> list[str]:
    missing = [p for p in paths if not Path(p).exists()]
    if missing:
        raise LoopError(EXIT_EVIDENCE, f"MISSING_EVIDENCE: {what} not found on disk: {', '.join(missing)}")
    return [_rel(p) for p in paths]


def _newest_mtime(path: str) -> float:
    p = Path(path)
    if p.is_dir():
        times = [f.stat().st_mtime for f in p.rglob("*") if f.is_file()]
        return max(times, default=p.stat().st_mtime)
    return p.stat().st_mtime


def _stale(paths: list[str], started_epoch: float | None) -> list[str]:
    """Artifacts whose newest content predates the stage start: produced outside the ledger."""
    if started_epoch is None:  # ledgers written by an older version carry no start time
        return []
    return [p for p in paths if _newest_mtime(p) < started_epoch - MTIME_SLACK_S]


def cmd_init(args) -> int:
    if os.path.exists(args.state) and not args.force:
        raise LoopError(EXIT_ARGS, f"state already exists: {args.state} (use --force to reset)")
    if args.max_backedges < 0:
        raise LoopError(EXIT_ARGS, "--max-backedges must be >= 0")
    state = {
        "schema": "loop-engineering/state@1",
        "created_utc": _now(),
        "goal": args.goal or "",
        "max_backedges": args.max_backedges,
        "backedges": 0,
        "stages": {
            s: {"skill": SKILLS[s], "status": "PENDING", "artifacts": [], "note": "", "runs": 0}
            for s in STAGES
        },
        "history": [],
    }
    save(args.state, state)
    print(f"initialized {args.state}: research -> build -> perf (max back-edges {args.max_backedges})")
    return EXIT_OK


def cmd_start(args) -> int:
    state = load(args.state)
    stage = _stage(args.stage)
    idx = STAGES.index(stage)
    blockers = [s for s in STAGES[:idx] if state["stages"][s]["status"] not in PASSING]
    if blockers:
        detail = ", ".join(f"{s}={state['stages'][s]['status']}" for s in blockers)
        raise LoopError(EXIT_ORDER, f"ORDER_VIOLATION: cannot start {stage}; upstream not passed ({detail})")
    current = state["stages"][stage]["status"]
    if current not in {"PENDING", "REOPENED", "NEEDS_REVERIFY"}:
        raise LoopError(EXIT_TRANSITION, f"INVALID_TRANSITION: {stage} is {current}; only PENDING/REOPENED/NEEDS_REVERIFY can start")
    st = state["stages"][stage]
    st["status"] = "IN_PROGRESS"
    st["runs"] += 1
    st["started_epoch"] = time.time()
    _event(state, "start", stage, run=st["runs"])
    save(args.state, state)
    print(f"{stage}: IN_PROGRESS (run {st['runs']}) -> invoke skill `{SKILLS[stage]}`")
    return EXIT_OK


def cmd_finish(args) -> int:
    state = load(args.state)
    stage = _stage(args.stage)
    st = state["stages"][stage]
    if st["status"] != "IN_PROGRESS":
        raise LoopError(EXIT_TRANSITION, f"INVALID_TRANSITION: {stage} is {st['status']}; run `start` first")
    status = args.status
    artifacts: list[str] = []
    if status in {"VERIFIED_PASS", "PARTIAL_VERIFIED"}:
        if not args.artifact:
            raise LoopError(EXIT_EVIDENCE, f"MISSING_EVIDENCE: {status} requires at least one --artifact")
        artifacts = _require_existing(args.artifact, "artifact")
        if stage == "perf":
            if not args.regression_evidence:
                raise LoopError(
                    EXIT_EVIDENCE,
                    "MISSING_EVIDENCE: perf pass requires --regression-evidence (build gates + locked tests re-run after the optimization)",
                )
            artifacts += _require_existing([args.regression_evidence], "regression evidence")
        if status == "PARTIAL_VERIFIED" and not args.note:
            raise LoopError(EXIT_ARGS, "PARTIAL_VERIFIED requires --note naming what remains unverified")
        evidence = list(args.artifact) + ([args.regression_evidence] if args.regression_evidence else [])
        stale = _stale(evidence, st.get("started_epoch"))
        if stale and not args.allow_preexisting:
            raise LoopError(
                EXIT_STALE,
                f"STALE_EVIDENCE: {stage} was started after these were last modified: {', '.join(stale)}. "
                "Re-produce them inside this stage, or pass --allow-preexisting REASON for deliberately reused evidence.",
            )
        if stale:
            st["preexisting_evidence"] = {"paths": [_rel(p) for p in stale], "reason": args.allow_preexisting}
    elif args.artifact:
        artifacts = [_rel(p) for p in args.artifact]
    if status in FAILING and not args.note:
        raise LoopError(EXIT_ARGS, f"{status} requires --note with the failing evidence")
    st.update(status=status, artifacts=artifacts, note=args.note or "")
    _event(state, "finish", stage, status=status, **({"preexisting": args.allow_preexisting} if st.get("preexisting_evidence") else {}))
    save(args.state, state)
    print(f"{stage}: {status}")
    return EXIT_OK


def cmd_skip(args) -> int:
    state = load(args.state)
    stage = _stage(args.stage)
    if stage not in SKIPPABLE:
        raise LoopError(EXIT_TRANSITION, f"INVALID_TRANSITION: {stage} cannot be skipped (only {', '.join(sorted(SKIPPABLE))})")
    st = state["stages"][stage]
    if st["status"] not in {"PENDING", "REOPENED", "NEEDS_REVERIFY"}:
        raise LoopError(EXIT_TRANSITION, f"INVALID_TRANSITION: {stage} is {st['status']}; cannot skip")
    idx = STAGES.index(stage)
    blockers = [s for s in STAGES[:idx] if state["stages"][s]["status"] not in PASSING]
    if blockers:
        raise LoopError(EXIT_ORDER, f"ORDER_VIOLATION: cannot skip {stage} before {', '.join(blockers)} passes")
    st.update(status="SKIPPED", note=args.reason, artifacts=[])
    _event(state, "skip", stage, reason=args.reason)
    save(args.state, state)
    print(f"{stage}: SKIPPED ({args.reason})")
    return EXIT_OK


def cmd_backedge(args) -> int:
    state = load(args.state)
    src, dst = _stage(args.from_stage), _stage(args.to_stage)
    if STAGES.index(dst) >= STAGES.index(src):
        raise LoopError(EXIT_ARGS, "a back-edge must point to an earlier stage")
    if state["stages"][src]["status"] == "SKIPPED" or state["stages"][dst]["status"] == "PENDING":
        raise LoopError(EXIT_TRANSITION, f"INVALID_TRANSITION: {src} -> {dst} back-edge needs both stages to have run")
    if state["backedges"] >= state["max_backedges"]:
        state["stages"][src].update(status="HALTED_LOOP_BUDGET", note=f"back-edge budget exhausted: {args.reason}")
        _event(state, "halt", src, reason="BACKEDGE_BUDGET", detail=args.reason)
        save(args.state, state)
        raise LoopError(EXIT_BACKEDGE, f"BACKEDGE_BUDGET: {state['backedges']}/{state['max_backedges']} used; pipeline halted")
    state["backedges"] += 1
    state["stages"][dst].update(status="REOPENED", note=args.reason)
    for later in STAGES[STAGES.index(dst) + 1:]:
        if later == src or state["stages"][later]["status"] not in {"PENDING", "SKIPPED"}:
            state["stages"][later]["status"] = "NEEDS_REVERIFY"
    _event(state, "backedge", src, to=dst, reason=args.reason)
    save(args.state, state)
    print(f"back-edge {src} -> {dst} ({state['backedges']}/{state['max_backedges']}): {args.reason}")
    return EXIT_OK


def _overall(state: dict) -> int:
    statuses = [state["stages"][s]["status"] for s in STAGES]
    if any(s in FAILING for s in statuses):
        return EXIT_FAILED
    if all(s in PASSING for s in statuses):
        return EXIT_PARTIAL if "PARTIAL_VERIFIED" in statuses else EXIT_OK
    return EXIT_INCOMPLETE


def _markdown(state: dict) -> str:
    verdict = {
        EXIT_OK: "COMPLETE",
        EXIT_PARTIAL: "COMPLETE_WITH_PARTIAL",
        EXIT_INCOMPLETE: "INCOMPLETE",
        EXIT_FAILED: "HALTED",
    }[_overall(state)]
    lines = [
        f"## Loop Engineering status: {verdict}",
        "",
        f"Goal: {state.get('goal') or '(not set)'}  ",
        f"Back-edges used: {state['backedges']}/{state['max_backedges']}",
        "",
        "| # | Stage | Skill | Status | Runs | Evidence | Note |",
        "| :-: | :--- | :--- | :--- | :-: | :--- | :--- |",
    ]
    for i, s in enumerate(STAGES, 1):
        st = state["stages"][s]
        ev = "<br>".join(f"`{a}`" for a in st["artifacts"]) or "-"
        note = st["note"] or "-"
        if st.get("preexisting_evidence"):
            pe = st["preexisting_evidence"]
            note += f" (reused pre-existing evidence: {', '.join(pe['paths'])}; reason: {pe['reason']})"
        note = note.replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {i} | {s} | `{st['skill']}` | {st['status']} | {st['runs']} | {ev} | {note} |")
    return "\n".join(lines) + "\n"


def cmd_status(args) -> int:
    state = load(args.state)
    code = _overall(state)
    if args.json:
        print(json.dumps({"exit_code": code, **state}, indent=2, ensure_ascii=False))
    elif args.markdown:
        sys.stdout.write(_markdown(state))
    else:
        for i, s in enumerate(STAGES, 1):
            st = state["stages"][s]
            print(f"{i}. {s:<8} {st['status']:<22} {st['skill']}")
        print(f"back-edges {state['backedges']}/{state['max_backedges']} -> exit {code}")
    return code


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--state", default=DEFAULT_STATE, help=f"state file (default {DEFAULT_STATE})")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="create a fresh pipeline ledger")
    s.add_argument("--goal", help="one-line goal of the whole loop")
    s.add_argument("--max-backedges", type=int, default=2)
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("start", help="mark a stage IN_PROGRESS (enforces order)")
    s.add_argument("--stage", required=True)
    s.set_defaults(fn=cmd_start)

    s = sub.add_parser("finish", help="record a stage's terminal status and evidence")
    s.add_argument("--stage", required=True)
    s.add_argument("--status", required=True, choices=FINISH_STATUSES)
    s.add_argument("--artifact", action="append", default=[], help="evidence path (repeatable)")
    s.add_argument("--regression-evidence", help="perf only: log of build gates/tests re-run after optimizing")
    s.add_argument("--note")
    s.add_argument(
        "--allow-preexisting", metavar="REASON",
        help="accept evidence last modified before `start` (recorded with the reason)",
    )
    s.set_defaults(fn=cmd_finish)

    s = sub.add_parser("skip", help="skip research or perf with a stated reason")
    s.add_argument("--stage", required=True)
    s.add_argument("--reason", required=True)
    s.set_defaults(fn=cmd_skip)

    s = sub.add_parser("backedge", help="re-open an earlier stage (budgeted)")
    s.add_argument("--from", dest="from_stage", required=True)
    s.add_argument("--to", dest="to_stage", required=True)
    s.add_argument("--reason", required=True)
    s.set_defaults(fn=cmd_backedge)

    s = sub.add_parser("status", help="print pipeline status; exit 0 complete / 3 complete with partial / 1 incomplete / 2 halted")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_true")
    g.add_argument("--markdown", action="store_true")
    s.set_defaults(fn=cmd_status)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except LoopError as exc:
        print(exc, file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    sys.exit(main())
