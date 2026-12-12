# Perf stage: verify_html_gates.py, limits-2026-12 (AC-L9-7)

**Status: optimized and regression-verified. The final A/B is not run here** (it is left to the orchestrator, after OpenCode is idle). Indicative fresh-process runs (3 each, alternating) put the optimized gate *below* HEAD on the attribute-heavy L9 page: median 0.275 s vs 0.346 s (ratio 0.79; the bound is 1.20). Without attributes it is 0.273 s vs 11.8 s.

Branch `claude/limits-2026-12`, no commit, push, stash, reset or branch switch. Changed: `scripts/verify_html_gates.py` (+183 / -13 lines vs the stage-2 version; the `.claude/skills/verified-research-html-loop/scripts/` copy is byte-identical, LF). Added: `tests/test_limits_2026_12_perf.py` (16 tests, all tagged AC-L9-7). No existing test was touched. `experiments/loop-engineering-2026-12/` was not touched.

## Baseline (Stage 1)

- Correctness oracle: the locked stage-2 suite (126 tests) and `gate_stage2_snapshot.py`, a copy of the working-tree gate taken before the first edit (sha256 60217bbc...). `gate_head_snapshot.py` is `git show HEAD:scripts/verify_html_gates.py` (sha256 46ae4c81...).
- Indicative in-process audit time, one run each (`perf_indicative_baseline.txt`): HEAD 0.356 s with attrs and 12.76 s without; stage 2 2.85 s with attrs and 2.34 s without. The machine was quieter than during the stage-2 bench (11.05 s), but the ratio is the same (8x).
- Profile of stage 2 with attrs (`perf_profile_stage2_attrs.txt`, cProfile, 6.63 s total):

| Function | calls | tottime | cumulative (share of total) |
| :--- | ---: | ---: | ---: |
| `_node_style_candidates` | 14,280 | 0.84 s | 5.92 s (89%) |
| `_selector_match` | 623,340 | 0.82 s | 4.80 s (72%) |
| `_match_from` | 659,153 | 0.56 s | 3.62 s (55%) |
| `_match_from_uncached` | 578,353 | 0.70 s | 3.00 s (45%) |
| `_match_compound` | 578,353 | 0.48 s | 1.63 s (25%) |
| `_match_pseudo` | 46,200 | 0.47 s | 1.07 s (16%) |
| `_match_ancestor` | 502,000 | 0.45 s | 0.69 s (10%) |

  Regime: pure CPU, interpreter-bound work: 2,040 SVG nodes × 300 rules, each pair matched once (the per-node memo already prevents repeats). The fix has to remove pairs, not make each pair cheaper.
- HEAD for comparison (`perf_profile_head_attrs.txt`): with attributes on every label, HEAD returned early and matched almost nothing. Its 0.36 s is close to the floor for parse + walk + contrast, so the 20% bound left about 0.07 s for all rule matching.

## Iterations (Stage 4; one change each; timings are indicative single in-process runs)

| # | Hypothesis | Edit | with attrs | without attrs |
| :--- | :--- | :--- | ---: | ---: |
| 0 | (stage 2) | | 2.85 s | 2.34 s |
| 1 | Most (node, rule) pairs fail on a tag/id/class that the subject or a proper ancestor lacks. `_match_compound` tests those before anything three-valued, so such a pair is exactly `False`. | Per-rule-list index (`_RuleIndex`), bucketed by one required key. Per-node key sets (`_node_keys`: own keys, union of proper-ancestor keys). `_node_style_candidates` loops only over selectors that pass the key test, in the original order. | 0.75 s | 0.79 s |
| 2 | The remaining 214k matches are the 100 `:is()`/`:where()` rules: their left compound has no own key, but the pseudo is `False` unless one argument's rightmost compound keys are present. | "Any of" key groups from `:is`/`:where`/`:matches`/`-webkit-any` arguments, used in the filter and as buckets when rarer than a plain key. | 0.43 s | 0.52 s |
| 3 | What's left is overhead: bucket collection ran once per property (7× per node), built `("a", key)` tuples and ran empty generators. | Collect a node's candidate selectors once for all properties and cache them on the node (`_node_rule_entries`). Filter per property with a live `prop in decls`, which is the original loop's own test. Two plain bucket dicts. | 0.31–0.37 s (HEAD 0.40–0.42 s in the same session) | 0.28 s |

Stopped after 3 of 5 iterations: the target was met. Final profile (`perf_profile_final_attrs.txt`): `_node_style_candidates` is 0.27 s of 0.98 s under cProfile (28%, was 89%), and `_selector_match` runs 5,000 times (was 623,340). The rest is the SVG walk, color parsing and the HTML parser, which HEAD also pays.

### Why the result cannot change (design argument; the tests below check it)

- A selector is left out only when `_selector_match` would return exactly `False`:
  - the subject lacks a tag, id or class of the rightmost compound; or
  - the union of proper-ancestor keys lacks a key of some compound whose right-hand combinator is `>` or ` ` (such a compound always lands on a proper ancestor; compounds left of `+`/`~` add nothing); or
  - the element (or the ancestors) has none of the rightmost keys of any argument of an `:is()`-type pseudo.

  An argument that cannot be parsed, or has no key, drops the group. `:not()` and `:has()` add nothing.
- The surviving selectors keep their rule-then-selector order, so `>=` ties, `maybe` order and alternatives are as before. Declarations, `!important` and values are read live from the rule's dict, not from the index.
- Cache safety:
  - The index cache is keyed by `id(list)`; it holds the list, checks identity plus a `tuple(list)` snapshot, and keeps at most 8 lists.
  - The per-node cache holds the index object, so the id cannot be reused while cached.
  - Like the existing `match_memo`, the caches assume the parsed tree is not edited after the first query.
  - Ancestor key sets are shared when a parent adds no key. Above 256 keys a node keeps `None` and only the subject filter applies (bounded memory; the walk is iterative).

## Verification (Stage 5) — `regression_run1.log` (ends `OVERALL PASS`)

| Step | Result |
| :--- | :--- |
| 1. Static gate `--strict-security` (gate + new test file) | PASS, 0 errors (`static_gate_perf_run2.log`) |
| 2. Full suite, Python 3.15 / 3.10, run one at a time | 142 tests OK / 142 tests OK (`suite_py315_perf_run2.log` 75 s, `suite_py310_perf_run2.log` 109 s). Before the 4 edge tests were added: 138 OK on both (`*_run1.log`). |
| 3. CI copy check | all 4 identical |
| 4. Verdict parity, stage-2 snapshot vs optimized | `regress_corpus.py`: 6 tracked files, 0 differ; `--disk C:/Users/ckstn/gemini-skills`: 274 files, 0 differ. Stricter extra check (`perf_full_report_parity.py`): the **whole report** (every error/warning with message and line) is identical on the 274 files + the bench page with and without attrs (276 pages, 0 differ; both bench pages exit 0, 0 errors, 0 warnings). |
| 5. Chrome parity | 28 cases, 0 mismatches (`parity_perf_run1.txt`, pages in `parity_perf_run1/`) |
| 6. Mutant smoke | 12 functions (`_compound_keys, _compound_groups, _has_keys, _node_keys, _selector_keys, _pick_buckets, _RuleIndex.__init__, _rule_index, _node_rule_entries, _candidate_rules, _node_style_candidates, _Node.__init__`), every site, `--extended-operators`. Wrapper `perf_mutant_changed.py` (like `vrh/mutant_changed.py`, plus `Class.method` names). Run 2: 107 mutants, 73 killed. Four tests were added for the killable survivors (class `TestRulePrefilterEdges` and two bucket-choice cases). Run 3 (the 34 survivors, same source): 11 killed. **Total 84 of 107 killed; 23 survivors, all equivalent (below).** Run 1 never started (the detached `bash` was WSL bash and could not `cd` to a `C:/` path); `detached/mutants_run1.log`. |
| 7. loop_guard | `new-run --reason "perf stage limits-2026-12 (AC-L9-7)"` gave run 2. `record` with 11 passed checks gave `VERIFIED_PASS`, exit 0, no regressions, no tampered tests. `--allow-test-update` was **not** needed: the new test file is not in the locked set, and no locked file changed. (So the ledger does not lock the new file; a later stage that wants it locked has to re-init or update.) A copy of the ledger before this run is in `loop_guard_vrh_before_perf.json`. |
| 8. `regate.py` | Not practical here. It mutates up to 1,000 of the file's ~1,750 sites and runs `unittest discover` (75–110 s per clean run) for each mutant, so many hours to days. Its default cross-version interpreters (3.12, 3.14, 3.13t) are not set up on this machine either. Steps 1–7 cover the same gates, with mutants scoped to the changed functions. |

### Surviving mutants, argued equivalent

| Ids | Line | Mutant | Why no input can tell it apart |
| :--- | :--- | :--- | :--- |
| 1250 | `_node_keys`: `p_own <= p_anc` | `<` | Only differs when `p_own == p_anc`; then `p_anc \| p_own` is an equal set (a new object), so filtering is the same. |
| 1282 | `_pick_buckets`: plain-key flag `1` | `2` | Only its order against the group flag `0` matters, and `2 > 0` like `1 > 0`. |
| 1287 | `_pick_buckets`: group flag `0` | `-1` | `-1 < 1` like `0 < 1`. |
| 1316–1324 | `_node_style_candidates`: attribute key `(0, (0, 0, 0), 0)` | specificity and order ±1, tier `-1` | Unchanged stage-2 line. Same mutants and argument as stage-2 ids 1233–1241 (`02-build/verification_vrh.md`): the attribute competes only with higher tiers. Tier `0 -> 1` is killed (id 1315). |
| 1325, 1329–1336 | style-attribute key | important tier `4 -> 5`; specificity and order ±1 | Unchanged stage-2 line; stage-2 ids 1242, 1246–1253. |
| 1343 | `key >= best_key` | `>` | Unchanged; stage-2 id 1260 (two rules never have equal keys). |
| 1344 | `key > best_key` (alternatives) | `>=` | Unchanged; stage-2 id 1261. |

## New tests (`tests/test_limits_2026_12_perf.py`, all AC-L9-7)

- `TestRulePrefilter`:
  - differential check against the stage-2 loop (copied verbatim as `_reference_candidates`), every node × 7 properties × light rules and dark-merged rules;
  - a page with `:is/:where/:matches/:has/:not`, `*`, attribute selectors, `:nth-child`, `+`/`~`, unparseable selectors, `::before`, escaped class, an id with a space, `var()`, `!important` ties and a dark `@media` merge;
  - spot checks that pin the cases the page exercises;
  - exhaustive soundness: no selector with a non-`False` match is left out, and order is kept;
  - pruning efficacy for 11 prunable and 19 non-prunable selectors;
  - key extraction for sibling combinators, whole-id and escaped-class keys, rule-list and declaration edits, one node with two rule lists, the cache bound, the 256-key cap, set sharing, and bucket choice.
- `TestRulePrefilterEdges`: a selector needing exactly the node's own keys, the cap boundary at exactly 256 keys, the cache holding exactly 8 lists, and the per-node cache being reused.

## Final A/B command for the orchestrator (5 runs, alternating, fresh process per run)

From `C:/Users/ckstn/gemini-skills/verified-research-html-loop`, with OpenCode idle, run these one after the other:

```
python -X utf8 -B experiments/limits-2026-12/loop/02-build/vrh/bench_l9.py experiments/limits-2026-12/loop/03-perf/gate_head_snapshot.py scripts/verify_html_gates.py 5 > experiments/limits-2026-12/loop/03-perf/bench_l9_final_ab_attrs.json
python -X utf8 -B experiments/limits-2026-12/loop/02-build/vrh/bench_l9.py experiments/limits-2026-12/loop/03-perf/gate_head_snapshot.py scripts/verify_html_gates.py 5 --no-attrs > experiments/limits-2026-12/loop/03-perf/bench_l9_final_ab_noattrs.json
```

`gate_head_snapshot.py` is byte-identical to `git show HEAD:scripts/verify_html_gates.py`. Pass when `ratio_after_over_before` ≤ 1.20 on the attrs run, and `exit_errors_warnings` is equal for before and after. Indicative 3-run results already saved: `perf_indicative_final_attrs.json` (0.346 → 0.275 s, ratio 0.79), `perf_indicative_final_noattrs.json` (11.80 → 0.273 s, ratio 0.023), `perf_indicative_stage2_vs_final_attrs.json` (stage 2 2.35 → 0.27 s).

## Not verified / caveats

- The final 5-run A/B (left to the orchestrator). All timings above are indicative, taken while other processes ran. The child times only `audit_html_file`, not interpreter start-up.
- The bench page yields no errors or warnings, so its parity check is weak on its own. The 274-file disk corpus and the differential unit test carry the verdict evidence.
- Speed is not guaranteed on pages where most selectors have no tag/id/class at all (e.g. many `*`, `[attr]` or `:not()` rules). Those selectors are still matched for every element, as before; that is correct, just not faster.
- WSL/Linux runs and a clean-room review are not part of this stage.
