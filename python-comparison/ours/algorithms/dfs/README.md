# DFS — Depth-First Search (`dfs`)

**Strategy.** LIFO stack. On expansion all conflict-free children of the next session are
generated and pushed in **reverse** value order, so the first domain value is popped first.
Goal test on pop.

**Relation to the current code.** Over the same fixed variable/value order, the goal DFS
returns is exactly the first schedule of `core.solve(problem, 'baseline')` (plain recursive
backtracking) — this is tested, not an artificial difference. Disclosed differences:
DFS stores siblings on an explicit stack and generates all of them when a node is expanded,
so `attempted_assignments`/`constraint_checks` are ≥ the recursive solver's lazy counts.

**Cost / heuristic.** None for ordering; result evaluated with the shared objective.

**Guarantees.** Complete on the finite tree (exhausted stack ⇒ UNSAT). First solution is
**FEASIBLE** only; no utility/moves optimality claim. Memory O(b·d) nodes.

**Run.** configuration `dfs`. Code: `dfs.py`.
