# A* (`astar_zero`, `astar_informed`)

**Strategy.** Binary heap keyed by `(g + h, insertion counter)`; goal test on pop. Same g as UCS.

**Heuristics** (`common/heuristics.py`):
* `zero`: h = 0 ⇒ identical order to UCS (same tie rule) — tested sanity check.
* `informed`: Σ over unassigned sessions of the lexicographic minimum *whole* edge vector
  over values still compatible (no conflict) with the prefix; student gaps bounded by 0.
  If some unassigned session has no compatible value, h = **INF** (genuine sentinel, not 0);
  INF nodes stay in the heap with an infinite key — successors are never pruned
  (optional `astar_informed_prune` drops them; not in the main set).

**Guarantees.** Admissibility: each completion picks values from these relaxed domains;
lexicographic order is translation-invariant, the unpaid gap term is ≥ 0. Consistency: the
compatible domains only shrink along a fixed-order prefix and the selected session's minimum
is ≤ its edge cost (proof in the independent reviewer `verification/DESIGN-REVIEW.md`; exhaustive tiny checks
in `tests/test_costs_heuristics.py`). Tree search ⇒ goal popped is **OPTIMAL**; exhausted ⇒ UNSAT.

**Cost of h.** Each generated node runs compatibility checks for all future sessions
(`heuristic_constraint_checks`, `heuristic_evaluations` reported separately); A* informed
may expand fewer nodes but spend more time per node. If h is weak, A* informed behaves like
A* zero = UCS — a limitation of this heuristic, not of A* in general. Code: `astar.py`.
