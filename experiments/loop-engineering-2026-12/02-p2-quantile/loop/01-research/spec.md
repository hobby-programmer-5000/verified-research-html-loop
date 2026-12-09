# Spec: P² streaming quantile estimator (experiment 2)

Sources: `evidence_ledger.json` (src-1 Boost, src-2 Perfolizer, src-3 Boost test, src-4 paper (author-hosted scan, Box 1), src-5 local probe, src-6 compiled Boost 1.83 cross-check, src-7 lagged_fibonacci607 port check, src-8..src-10 blog posts by the author of src-2, src-11 adjusting-order probe). Research run 2 (2026-12-09): src-4 body read; src-8..src-11 added; AC-7 relabelled.
Index convention below: 0-based marker index i = 0..4; `n` = number of observations including the one being added.

## Acceptance criteria

| ID | Testable statement | Sources | Label |
| :-- | :-- | :-- | :-- |
| AC-1 | After the 5th observation, heights are the 5 observations sorted, positions are 0,1,2,3,4 | src-1, src-2, src-4 | ENTAILED |
| AC-2 | Heights q0 and q4 always equal the minimum and maximum of all observations | src-1, src-2 | ENTAILED |
| AC-3 | Marker i (1..3) moves only when (d ≥ 1 and n[i+1]−n[i] > 1) or (d ≤ −1 and n[i−1]−n[i] < −1); it takes the parabolic value if strictly between its neighbours, else the linear one; its position moves by sign(d) | src-1, src-2, src-4, src-5, src-6 | ENTAILED |
| AC-4 | Desired positions are recomputed from the count: (0, (n−1)p/2, (n−1)p, (n−1)(1+p)/2, n−1), not accumulated | src-2, src-5, src-8 | ENTAILED (conflict with src-1 and src-4, which accumulate increments, disclosed) |
| AC-5 | With n ≤ 5 observations the result is the sorted sample at index round((n−1)p) (round half to even); with n > 5 it is marker 2's height | src-2 | ENTAILED (conflict with src-1 disclosed) |
| AC-6 | Invariants after every observation: q0 ≤ q1 ≤ q2 ≤ q3 ≤ q4 and 0 = n0 < n1 < n2 < n3 < n4 = count−1 | src-2 (follows from AC-3) | ENTAILED |
| AC-7 | Markers 1..3 are adjusted in order 1→3 when p ≥ 0.5, 3→1 when p < 0.5 | src-2, src-10, src-11 | ENTAILED as src-2's behaviour (conflict with src-1 and src-4, ascending always, disclosed; src-11: the order changes estimates for p < 0.5 under classic initialization too; which order is more accurate there is not established; no effect on p95/p99) |
| AC-8 | On the src-3 stream (first 100,000 values of boost::lagged_fibonacci607, default seed; Python port in `lfib607.py`, bit-identical to Boost per src-7), relative error is ≤ 1% both vs the exact sample quantile (type 7) and vs the true p, for p = 0.5, 0.95, 0.99 | src-3, src-6, src-7 | ENTAILED |

## Design decisions (not from sources)

- D-1: API `P2Quantile(p)` with `add(x)`, `extend(iterable)`, `quantile()`, `count`; `MultiQuantile(ps)` holding one independent `P2Quantile` per p, `quantiles()` returning `{p: estimate}`.
- D-2: `p` must satisfy 0 < p < 1 (ValueError). Observations must be real numbers (`bool` and non-numbers raise TypeError) and finite (ValueError). `quantile()` with no observations raises ValueError.
- D-3: Results must equal, float for float, a reference transliteration of src-2's Classic strategy, so the build uses src-2's operation order.
- D-4: State is constant size: five heights, five positions, five desired positions, independent of n.

## Performance targets (stage 3)

- P-1: ingest 1,000,000 observations into `MultiQuantile((0.95, 0.99))` in ≤ 1.0 s on this container (CPython 3.13). Assumption, not sourced.
- P-2: estimates after optimization equal the pre-optimization estimates bit for bit on the benchmark stream (SHA-256 of `repr` output).
