# Greedy Best-First Search (`greedy_informed`)

**Strategy.** Binary heap keyed by `(h, insertion counter)`; **g is never used for
ordering** (carried only to report the goal's cost). Goal test on pop. All generated
alternatives stay in the frontier, so the search backtracks through it — this is not a
constructive one-pass greedy (that would be a separate, sixth method).

**Heuristic.** `informed` (same as A*, see `common/heuristics.py`), INF nodes kept with an
infinite key. `greedy_zero` (optional) degenerates to FIFO order and is labelled so.

**Guarantees.** Complete on the finite tree (exhausted ⇒ UNSAT). First goal is
**FEASIBLE** only — never claimed optimal. h favours deep, low-remaining-cost prefixes, so it
tends to dive like DFS but in heuristic order.

**Run.** configuration `greedy_informed`. Code: `greedy.py`.
