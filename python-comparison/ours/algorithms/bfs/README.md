# BFS — Breadth-First Search (`bfs`)

**Strategy.** FIFO queue (`collections.deque`). Root `()`; expanding a node at depth k
appends, in domain value order (day, start period, room), every value of session k+1
that is unary-valid (shared `core.domain`) and has no `core.conflict` with the prefix.
Goal test **on generation** (AIMA BFS): the first complete child generated is returned.

**Cost / heuristic.** None used for ordering. The returned schedule is evaluated with the
shared objective (fresh `(utility,)`, repair `(moved, change_cost, utility)`).

**Guarantees.** Complete on the finite tree: an empty queue proves UNSAT. Every goal is at
depth n (number of sessions), so "shallowest goal" carries no information about utility or
moves: the result is **FEASIBLE**, never OPTIMAL.

**Limits.** The queue holds almost a whole tree level: memory grows as the product of
domain sizes, so BFS is expected to hit TIMEOUT/MEMORY_LIMIT on medium/hard sets; those
outcomes are kept in the results, not dropped.

**Run.** `solve(problem, 'bfs', task_type, previous, time_limit=T, memory_limit_mb=M)` or
configuration `bfs` in a run manifest. Code: `bfs.py`; engine `common/search_engine.py`.
