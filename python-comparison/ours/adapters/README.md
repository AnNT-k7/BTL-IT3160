# Current-method adapters (`current_method.py`)

Wrap the project's existing solver **unchanged** (`du_an_xep_thoi_khoa_bieu/timetable_ai`):

| configuration | call | components (verified in code) | tasks |
|---|---|---|---|
| `current_feasibility` | `core.solve(p, 'enhanced', T)` | recursive backtracking, MRV, degree tie-break, forward checking; first feasible | fresh (repair = evaluation comparator; ignores previous) |
| `current_with_local_improvement` | above + `core.improve_schedule(p, A, time_limit=T-core_elapsed)` | + deterministic first-improvement single moves/swaps, max 10 passes | fresh only |
| `current_repair` | `repair.repair_schedule(p, previous, T)` | lexicographic B&B, MRV on viable domains, compatibility filtering, look-ahead bounds, old-slot-first values, local fixed-subset incumbent phases, complete global phase | repair only |
| `current_feasibility_baseline` (optional) | `core.solve(p, 'baseline', T)` | plain backtracking | fresh |
| `current_bnb_empty_previous` (optional) | `repair_schedule(p, {}, T)` | B&B used as a utility optimiser (derived use) | fresh |

Mapping: core `nodes`/`value_attempts` → `attempted_assignments` (NOT expanded nodes);
native `accepted_assignments`, `constraint_checks` (include FC/viability filtering checks),
`backtracks`; expanded/generated/frontier = `None` (N/A). Local improvement records
`first_schedule`, `first_schedule_score`, `improved_score`, `local_moves`,
`improvement_wall_time`, `improvement_budget`; whole time counts in `search_wall_time`.

`current_repair` OPTIMAL requires `optimal=True` from repair_schedule **and**
`numeric_exactness_ok` (integer non-negative weights/costs, all totals < 2**53), because
core compares float totals; otherwise FEASIBLE with `native_optimal_flag` kept. A timeout
with an incumbent is FEASIBLE / `time_limit`. The cooperative memory limit cannot act inside
core; only the runner's hard watchdog applies, and a killed process loses the internal incumbent.
