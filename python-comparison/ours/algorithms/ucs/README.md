# UCS — Uniform-Cost Search (`ucs`; sanity variant `ucs_unit`)

**Strategy.** Binary heap keyed by `(g, insertion counter)`; goal test on pop.

**Cost g.** Exact lexicographic vector (int / `Fraction.from_float`): fresh `(utility,)`,
repair `(moved_retained, change_cost, utility)`. Edge = `w_late·late + w_pref·pref` of the
assigned session (+ move indicator and 3·day+2·period+1·room change cost in repair); the
student-gap term `w_gap·gaps` is charged once on the completing edge (non-negative), so all
edges are ≥ 0 and the path cost of a goal equals the objective (`path_cost_matches_objective`).

**Guarantees.** Finite tree (unique paths, no reopening), non-negative edges, goal test on
pop ⇒ the first goal popped minimises the exact objective: **OPTIMAL** if found within the
budget; exhausted heap ⇒ UNSAT. Resource stops give TIMEOUT/MEMORY_LIMIT without proof.

**`ucs_unit`** (optional, not in the main set): g = depth. All goals have equal depth, so
it orders like BFS; it is a sanity check and never reported as quality-optimal.

**Limits.** Many partial schedules share equal or near-equal g (zero-cost values, deferred
gaps), so the frontier can grow like BFS. Code: `ucs.py`.
