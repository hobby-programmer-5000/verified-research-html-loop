# Execution & Verification Failure Taxonomy (2025–2026 Literature + Controlled Falsification Experiments)

Autonomous coding agents fail in predictable, recurring operational ways beyond syntax or logic bugs. This reference synthesizes **11 verified 2025–2026 arXiv studies**, production postmortems, and **4 controlled falsification experiments (`E1–E4`)** run directly against `loop-engineering` to replace heuristics with calibrated, mechanically enforced guardrails.

---

## 1. Verified 2025–2026 Academic & Empirical Literature Map

| Study (Verified arXiv) | Scope / Scale | Key Empirical Finding | Mechanical Defense in `loop-engineering` |
| :--- | :--- | :--- | :--- |
| **How Coding Agents Fail Their Users** ([arXiv:2605.29442](https://arxiv.org/abs/2605.29442), Tang et al.) | 20,574 real-world IDE/CLI sessions across 1,639 repos | Top misalignment shares: **Developer Constraint Violation 38.33%**, Misread Intent 26.95%, **Inaccurate Self-Reporting 22.58%** (growing over time), Faulty Implementation 17.82%, Wrong Project Diagnosis 11.56%, Self-Initiated Overreach 10.20%, Execution Error 2.87%. **91.49%** of visible resolutions still require explicit user pushback. | Deterministic stage ledger (`loop_state.py`), structured JSON reports (`done.json`, `regression.log`), conjunctive exit gates; never self-report pass without raw artifact verification. |
| **Confident and Wrong: Silent Semantic Failures** ([arXiv:2603.25764](https://arxiv.org/abs/2603.25764)) | Frontier coding agents on real benchmarks | Sharp divergence between **submit rate** (up to **100%**) and **test-verified resolve rate** (e.g., **44%** on GPT-5): clean syntax and confident completion claims mask silently wrong patches. | Never accept syntax/build green alone; require locked tests (`loop_guard.py`), `mutant_smoke.py --extended-operators`, and read-only clean-room review. |
| **Termination Lag: Solve Early, Stop Late** ([arXiv:2611.14960](https://arxiv.org/abs/2611.14960), Cim et al.) | SWE-bench agent trajectories | Agents produce a correct patch early (38–82% of successful runs on initial source edits) but keep looping/over-verifying, wasting budget and **breaking their own correct patch in 1–8% of runs**. | **Stop immediately once conjunctive exit gates pass** (`VERIFIED_PASS`). Forbid unrequested post-green "cleanup" edits without re-running the full gate. |
| **When Agents Do Not Stop: Infinite Agentic Loops** ([arXiv:2607.01641](https://arxiv.org/abs/2607.01641), Hou et al.) | 6,549 real LLM agent repos (`IAL-Scan`) | Found **68 confirmed unbounded Infinite Agentic Loops (IALs)** across 47 projects causing token/cost exhaustion and DoS. | Hard iteration caps (`loop_guard.py` exit 14), back-edge budgets (`loop_state.py` exit 22), and dual timeout/stall watchdogs (`run_detached.py`, `sandbox_harness_probe.py`). |
| **Why Do Multi-Agent LLM Systems Fail? (MAST)** ([arXiv:2503.13657](https://arxiv.org/abs/2503.13657), Cemri et al.) | 1,600+ traces across 7 MAS frameworks ($\kappa = 0.88$) | 14 failure modes in 3 buckets: System Design, Inter-Agent Misalignment, and **Task Verification** (premature termination, incomplete verification). | Explicit stage hand-off contracts (`spec.md`, `verification.md`, `regression.log`) and coupling guard (keep tightly coupled modules in one builder session). |
| **Model or Harness? Interaction-Centric Taxonomy** ([arXiv:2607.28802](https://arxiv.org/abs/2607.28802)) | 41 failure modes across model/harness/env edges ($\kappa = 0.76$) | Separates **model-side** faults from **harness-side** and **environment/grader** faults so fixes target the actual boundary. | Runners emit structured `diagnosis` (`TIMEOUT_ACTIVE_PROGRESS`, `CHATTY_SPIN_LOOP`, `IDLE_DEADLOCK_HANG`, `SILENT_CPU_BURN`) separating workload time, code loops, and harness timeouts. |
| **An Empirical Study of Harness Design** ([arXiv:2609.20804](https://arxiv.org/abs/2609.20804), Fan et al.) | 176 matched settings (SWE-Bench Verified + Terminal-Bench 2.1) | Rule-based elision before LLM summarization cuts cost and prevents context-overflow premature termination; recoverable elision adds overhead with zero accuracy gain; planning cuts redundant verification loops on strong models. | Keep logs on disk (`loop/`, `done.json`) rather than pasting full outputs into chat; reset context past `~150K` tokens. |
| **Building Effective AI Coding Agents for the Terminal** ([arXiv:2603.05344](https://arxiv.org/abs/2603.05344), Bui) | OpenDev terminal coding agent architecture | Naive turn counters are too coarse to catch micro **doom-loops** (repeated identical tool calls/retries). | `loop_guard.py` error-signature dedup (exit 10) + oscillation detection (exit 11) + `detect_chatty_spin_loop` in `sandbox_harness_probe.py` / `run_detached.py`. |
| **When Agents Go Astray (SWE-PRM)** ([arXiv:2509.02360](https://arxiv.org/abs/2509.02360), Gandhi et al.) | Multi-step SWE trajectories | Trajectory-level action looping, redundant backtracking, and goal drift burn budgets unless interrupted mid-run. | `run_detached.py wait --stall-timeout` returns exit `5` (`STALLED`) early instead of burning repeated blind wait cycles. |
| **AI-Generated Code Is Not Reproducible (Yet)** ([arXiv:2512.22387](https://arxiv.org/abs/2512.22387), Vangala et al.) | 300 projects across Claude Code, Codex, Gemini | Hidden dependency gaps cause code that passes in the agent's local workspace to fail in clean OS environments. | `regate.py --pythons` cross-version runs + explicit dependency/lockfile verification + clean-room bundle checks. |
| **On the Risk of Coding Before Testing** ([arXiv:2607.05139](https://arxiv.org/abs/2607.05139), Konstantinou et al.) | LLM test-generation workflows | Generating implementation before tests biases subsequent LLM-generated tests toward the flawed code's assumptions. | Stage 2 requires translating `spec.md` `AC-n` into tests **before** implementation is finalized (`loop-engineering/SKILL.md` §2). |

---

## 2. Controlled Falsification Experiments (`E1–E4`) & Counter-Refutations

Rather than trusting intuition on our own v2.5.0 execution guards, we ran **4 controlled experiments** designed specifically to **refute naive assumptions** and calibrate v2.6.0 empirically (2026-12-16, 6c/12t i7-9750H, Windows 11, Python 3.12):

### E1 — Refuting Naive Output-Growth = Active Progress (`Chatty Spin-Loop`)
- **Refuted v2.5.0 assumption:** "`output_bytes > 0` and recent output → `TIMEOUT_ACTIVE_PROGRESS`."
- **Also refuted naive fix:** Normalizing numbers to templates (`unique_templates / n <= 0.25`) falsely killed healthy training logs (`step 1 · loss 2.381`, `step 2 · loss 2.273`) because every step shares one template!
- **Experimental Results (6 ground-truth live workloads):**

| Classifier Arm | True Progress (2 cases) | Chatty Hangs (4 cases: identical, timestamped retry, 2-line lock, `\r` spinner) | Accuracy | Failure Mode |
| :--- | :---: | :---: | :---: | :--- |
| **v2.5.0 Byte-Only** | 2/2 TN | 0/4 TP (**4 FN**) | **33.3%** | Missed all 4 infinite chatty loops; falsely told agent to *raise timeout*. |
| **Naive Template-Only** | 1/2 TN (**1 FP**) | 4/4 TP | **83.3%** | Falsely classified `step N · loss X` training log as a hang. |
| **v2.6.0 Hybrid (Raw-Cycle + Error-Template)** | **2/2 TN (0 FP)** | **4/4 TP (0 FN)** | **100.0%** | Separates exact spam/spinners & repeating retry/error loops from monotonic training logs. |

### E2 — Refuting Naive Output-Silence = Deadlock (`Silent CPU Compute`)
- **Refuted v2.5.0 assumption:** "Zero stdout/stderr growth for `stall_timeout` → `IDLE_DEADLOCK_HANG`."
- **Experimental Results (4 live workloads, OS kernel process-tree `GetProcessTimes` delta over 0.85s):**

| Workload | Ground Truth | Process-Tree CPU Delta | v2.5.0 Output-Only | v2.6.0 CPU+Output Hybrid |
| :--- | :--- | :---: | :---: | :---: |
| `deadlock_sleep` (`time.sleep`) | `IDLE_DEADLOCK_HANG` | `0.0000s` | Correct | **Correct** (`IDLE_DEADLOCK_HANG`) |
| `deadlock_mutex` (double `Lock.acquire`) | `IDLE_DEADLOCK_HANG` | `0.0000s` | Correct | **Correct** (`IDLE_DEADLOCK_HANG`) |
| `silent_cpu_compute` (direct heavy loop) | `SILENT_CPU_BURN` | `0.8750s` | **WRONG** (false kill) | **Correct** (`SILENT_CPU_BURN`) |
| `silent_grandchild_cpu` (parent waiting on silent child) | `SILENT_CPU_BURN` | `0.8438s` | **WRONG** (false kill) | **Correct** (`SILENT_CPU_BURN`) |
| **Overall Accuracy** | — | — | **50.0%** | **100.0%** |

- **Calibrated Fix:** Add stdlib kernel process-tree CPU telemetry (`GetProcessTimes` + `CreateToolhelp32Snapshot` on Windows, `/proc` walk on Linux) and `--allow-silent-cpu` so silent heavy compute (e.g., `finetune.mjs`, LTO linking) is never falsely killed as an idle deadlock while real mutex/sleep/I/O deadlocks (`cpu_delta < 0.05s`) still die early.

### E3 — Refuting Blind Global `CI=true` Injection
- **Refuted v2.5.0 assumption:** "Setting `CI=true` globally is always harmless for preventing interactive hangs."
- **Experimental Result:** `stdin=DEVNULL` + targeted prompt disablers (`GIT_TERMINAL_PROMPT=0`, `PAGER=cat`, `PIP_NO_INPUT=1`, `NPM_CONFIG_YES=true`, `DEBIAN_FRONTEND=noninteractive`) **already prevent interactive `input()` hangs (`EOFError`, exit 0)** without `CI=true`. Meanwhile, forcing `CI=true` flipped warning-sensitive builds from `exit 0` to `exit 1` (behavioral divergence).
- **Calibrated Fix:** Remove default `CI=true` injection; expose explicit opt-in `--ci` flag only when strict CI semantics are intentionally desired.

### E4 — Refuting Max-Core Unbounded Parallelism (`Timeout Inflation Cliff`)
- **Refuted assumption:** "More `--jobs` up to all logical threads is strictly better for multi-unit test suites."
- **Experimental Result (12 CPU-bound subprocess tasks, single-core baseline `1.146s`, simulated tight per-task timeout `2.0x = 2.293s`, 6c/12t host):**

| `--jobs` | Makespan | Speedup vs 1 | Task Median | Task p95 | p95 Inflation | False Timeouts (at 2x budget) |
| :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| `1` | 13.409s | 1.00x | 1.102s | 1.389s | 1.21x | **0 / 12** |
| `2` | 7.092s | 1.89x | 1.188s | 1.352s | 1.18x | **0 / 12** |
| **`4`** | **4.469s** | **3.00x** | **1.319s** | **1.866s** | **1.63x** | **0 / 12** |
| `6` | 4.185s | 3.20x | 1.979s | 2.328s | 2.03x | 1 / 12 |
| `8` | 4.385s | 3.06x | 2.173s | 2.369s | 2.07x | 1 / 12 |
| `12` | 3.227s | 4.16x | 2.761s | 3.106s | **2.71x** | **12 / 12 (100%)** |

- **Calibrated Fix:** Cap default parallel test workers below physical-core saturation (`min(4, max(1, logical // 3))` or `physical - 2`) with LPT scheduling, or scale per-task timeouts proportionally to `p95_inflation_x`.

---

## 3. 4-Way Intelligent Timeout & Hang Decision Matrix (v2.6.0)

| Runner `diagnosis` | Observed Telemetry | Mandatory Agent Action |
| :--- | :--- | :--- |
| **`TIMEOUT_ACTIVE_PROGRESS`** | `output_bytes > 0`, recent activity, novel/non-spinning output | **Never declare an impossible limit.** Extend `--timeout`/`--max-runtime`, move to `run_detached.py`, parallelize safely (`<= physical - 2` workers, LPT), or profile if unexpectedly slow (`perf-debug-engineering`). |
| **`CHATTY_SPIN_LOOP`** | Continuous output, but repeating identical lines, `\r` spinner, or error/retry template cycle | **Never raise timeout.** Read partial `stdout`/`stderr` tail, diagnose the repeating failure/backoff/lock, and fix the loop condition. |
| **`IDLE_DEADLOCK_HANG`** | Zero recent output **AND** `cpu_delta_sec < 0.05` | **Confirmed hang/deadlock.** Never raise timeout; debug mutex/lock, missing `until:` text match, network hang, or blocked wait. |
| **`SILENT_CPU_BURN`** | Zero recent output **BUT** `cpu_delta_sec >= 0.05` | **Ambiguous heavy compute vs tight CPU loop.** Inspect whether the script legitimately runs silently (e.g., training/LTO link → re-run with `--allow-silent-cpu` or add periodic progress prints) vs an unyielding `while True` bug. |

---

## 4. Operational Guardrails Beyond Timeouts

1. **No Pipe Truncation (`| tail -10`):** Use `--summary` and read structured artifacts (`check-report.json`, `<name>.done.json`, `regression.log`) directly for `failed`, `exit_code`, and `skipped` counts.
2. **No Subset/Quick Promotion:** Keep `mode: "full"` separate from `"subset"` and `"quick"` (smoke modes must never write verified status to release ledgers; hash source+config inputs so edits invalidate stale green records).
3. **No Termination Lag (`arXiv:2611.14960`):** Once conjunctive exit gates pass (`VERIFIED_PASS`), stop editing immediately; any post-green edit requires re-running the full gate.
4. **No Zombie Leaks:** Use `sandbox_harness_probe.py run` or `run_detached.py stop` so process trees (`taskkill /T /F` / `killpg`) and `--after` cleanup hooks always execute.
