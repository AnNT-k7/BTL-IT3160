"""Course baselines sharing unary domains, exact objectives and cooperative budgets.

Complete search: generate-and-test, MRV/degree/FC (+ LCV), MAC with AC-3.
Incomplete search: hill climbing, annealing, beam, GA and min-conflicts.
No feasibility solver is used to seed the local methods.
"""
from collections import deque
from itertools import product
import math
import random

from common.budget import Budget, SearchMemoryLimit, SearchTimeout
from common.objectives import ObjectiveModel, add, objective_upper_bounds
from common.result_schema import status_from
from timetable_ai.core import conflict, build_domains

COMPLETE = ('generate_and_test', 'csp_mrv_fc', 'csp_mrv_fc_lcv', 'csp_mac', 'csp_mac_lcv')
LOCAL = ('hill_climbing', 'simulated_annealing', 'local_beam', 'genetic_algorithm', 'min_conflicts')
NAMES = COMPLETE + LOCAL


def positive_int(options, name, default):
    value = options.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f'{name} must be a positive integer')
    return value


def candidate_pairs(sessions, values):
    """Yield every pair (i, j), j < i, that could conflict; order is immaterial.

    Conflicts need overlapping periods: pairs on different days (or, when every
    session lasts one period, in different periods) are skipped without a check.
    """
    unit_duration = all(s.duration == 1 for s in sessions)
    buckets = {}
    for i, slot in enumerate(values):
        bucket = buckets.setdefault((slot.day, slot.period if unit_duration else None), [])
        for j in bucket:
            yield i, j
        bucket.append(i)


def run(problem, algorithm, task_type, previous, time_limit, memory_limit_mb, change_costs, options):
    # Import here to avoid the api -> extended -> api cycle.
    from common.api import finish_solution
    options = dict(options or {})
    seed = options.get('seed', 0)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError('seed must be an integer')
    max_steps = positive_int(options, 'max_steps', 10000)
    restarts = positive_int(options, 'restarts', 10)
    width = positive_int(options, 'beam_width', 10)
    population_size = positive_int(options, 'population_size', 30)
    temperature = options.get('initial_temperature', 1.0)
    cooling = options.get('cooling_rate', 0.995)
    mutation_rate = options.get('mutation_rate', 0.1)
    for name, value in (('initial_temperature', temperature), ('cooling_rate', cooling),
                        ('mutation_rate', mutation_rate)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f'{name} must be finite numeric')
    if temperature <= 0 or not 0 < cooling <= 1 or not 0 <= mutation_rate <= 1:
        raise ValueError('invalid temperature, cooling_rate or mutation_rate')
    rng = random.Random(seed)
    budget = Budget(time_limit, memory_limit_mb, options.get('memory_check_every', 256))
    model = ObjectiveModel(problem, task_type, previous, change_costs)
    sessions = list(problem.sessions)
    n = len(sessions)
    metrics = dict(attempted_assignments=0, constraint_checks=0, heuristic_constraint_checks=0,
                   heuristic_evaluations=0, expanded_nodes=0, generated_nodes=0, backtracks=0,
                   max_frontier_size=0, max_depth=0, local_moves=0)
    best = None
    best_value = None
    first_time = None
    termination = 'local_search_finished'
    proven_unsat = False
    domains = []

    def clash(i, a, j, b, heuristic=False):
        budget.check()
        metrics['heuristic_constraint_checks' if heuristic else 'constraint_checks'] += 1
        return conflict(sessions[i], a, sessions[j], b)

    def assignment(values):
        return {s.session_id: value for s, value in zip(sessions, values)}

    def record(values, key):
        nonlocal best, best_value, first_time
        if key[0] == 0 and (best_value is None or key[1:] < best_value):
            best, best_value = assignment(values), key[1:]
            if first_time is None:
                first_time = budget.elapsed()
            if options.get('stop_first'):  # python-comparison: tight profile stops at the first schedule
                raise SearchTimeout

    def evaluate(values):
        """Conflict count first, then the SAME exact lexicographic objective.

        Unary restrictions (including locks) hold even for infeasible individuals.
        Use additive components directly: core.score rejects conflicting schedules.
        """
        budget.check()
        metrics['heuristic_evaluations'] += 1
        if not algorithm.startswith('csp_'):
            metrics['generated_nodes'] += 1
        violations = sum(clash(i, values[i], j, values[j]) for i, j in candidate_pairs(sessions, values))
        cost = model.zero
        for session, slot in zip(sessions, values):
            budget.check()
            cost = add(cost, model.edge_cost(session, slot))
        cost = add(cost, model.final_cost(sessions, list(values)))
        key = (violations, *cost)
        record(values, key)
        return key

    def random_state():
        budget.check()
        return tuple(rng.choice(d) for d in domains)

    def neighbours(values):
        for i in range(n):
            for slot in domains[i]:
                budget.check()
                if slot != values[i]:
                    metrics['attempted_assignments'] += 1
                    yield values[:i] + (slot,) + values[i + 1:]
        for i in range(n):
            for j in range(i):
                budget.check()
                if values[i] != values[j] and values[j] in domains[i] and values[i] in domains[j]:
                    candidate = list(values)
                    candidate[i], candidate[j] = candidate[j], candidate[i]
                    metrics['attempted_assignments'] += 1
                    yield tuple(candidate)

    def ac3(ds):
        queue = deque((i, j) for i in range(n) for j in range(n) if i != j)
        while queue:
            budget.check()
            i, j = queue.popleft()
            revised = [a for a in ds[i] if any(not clash(i, a, j, b, True) for b in ds[j])]
            if len(revised) != len(ds[i]):
                ds[i] = revised
                if not revised:
                    return False
                queue.extend((k, i) for k in range(n) if k != i and k != j)
        return True

    def csp(ds, placed):
        budget.check()
        metrics['max_depth'] = max(metrics['max_depth'], len(placed))
        if len(placed) == n:
            evaluate(tuple(placed[i] for i in range(n)))
            return True
        metrics['expanded_nodes'] += 1
        pending = [i for i in range(n) if i not in placed]
        i = min(pending, key=lambda i: (len(ds[i]), -len(neighbors[i].intersection(pending)), i))
        values = ds[i]
        if algorithm.endswith('_lcv'):
            def impact(a):
                return sum(clash(i, a, j, b, True) for j in pending if j != i for b in ds[j])
            values = sorted(values, key=impact)
        for a in values:
            budget.check()
            metrics['attempted_assignments'] += 1
            if any(clash(i, a, j, b) for j, b in placed.items()):
                continue
            child = list(ds)
            child[i] = [a]
            viable = True
            for j in pending:
                if j != i:
                    child[j] = [b for b in ds[j] if not clash(i, a, j, b)]
                    if not child[j]:
                        viable = False
                        break
            if viable and ('mac' not in algorithm or ac3(child)):
                metrics['generated_nodes'] += 1
                if csp(child, {**placed, i: a}):
                    return True
        metrics['backtracks'] += 1
        return False

    try:
        budget.check()
        domains = build_domains(problem, sessions, budget.deadline)
        budget.check()
        if any(not d for d in domains):
            proven_unsat, termination = True, 'exhausted'
        elif algorithm == 'generate_and_test':
            # Deliberately NO partial constraint pruning: generate complete tuples, then test.
            for values in product(*domains):
                budget.check()
                metrics['attempted_assignments'] += n
                if evaluate(values)[0] == 0:
                    termination = 'goal'
                    break
            else:
                proven_unsat, termination = True, 'exhausted'
        elif algorithm in COMPLETE:
            metrics['generated_nodes'] = 1  # root, then children accepted after propagation
            # Degree graph includes all possible binary conflicts, not only teacher/group edges.
            rooms = [{a.room_id for a in d} for d in domains]
            neighbors = {}
            for i in range(n):
                budget.check()
                neighbors[i] = {j for j in range(n) if i != j and (
                    sessions[i].teacher_id == sessions[j].teacher_id or
                    sessions[i].group_id == sessions[j].group_id or
                    not set(sessions[i].curriculum_ids).isdisjoint(sessions[j].curriculum_ids) or
                    bool(rooms[i] & rooms[j]))}
            found = ('mac' not in algorithm or ac3(domains)) and csp(domains, {})
            proven_unsat = not found
            termination = 'goal' if found else 'exhausted'
        elif algorithm == 'local_beam':
            beam = [(evaluate(v), v) for v in dict.fromkeys(random_state() for _ in range(width))]
            metrics['max_frontier_size'] = width
            for _ in range(max_steps):
                budget.check()
                def candidates():
                    for key, v in beam:
                        yield key, v  # elitism; ties retain the earlier candidate
                        for child in neighbours(v):
                            yield evaluate(child), child
                # Retain only width DISTINCT states without materialising the neighbourhood.
                selected = {}
                for key, v in candidates():
                    if v in selected:
                        continue
                    if len(selected) < width:
                        selected[v] = key
                    else:
                        worst = max(selected, key=selected.get)
                        if key < selected[worst]:
                            del selected[worst]
                            selected[v] = key
                new_beam = [(key, v) for v, key in selected.items()]
                if {v for _, v in new_beam} == {v for _, v in beam}:
                    break
                beam = new_beam
                metrics['local_moves'] += 1
        elif algorithm == 'genetic_algorithm':
            population = [(evaluate(v), v) for v in (random_state() for _ in range(population_size))]
            metrics['max_frontier_size'] = population_size
            def tournament():
                return min(rng.choices(population, k=3), key=lambda item: item[0])[1]
            for _ in range(max_steps):
                budget.check()
                offspring = [min(population, key=lambda item: item[0])]
                while len(offspring) < population_size:
                    a, b = tournament(), tournament()
                    cut = rng.randrange(n + 1)
                    child = list(a[:cut] + b[cut:])
                    for i in range(n):
                        budget.check()
                        if rng.random() < mutation_rate:
                            child[i] = rng.choice(domains[i])
                    child = tuple(child)
                    metrics['attempted_assignments'] += n
                    offspring.append((evaluate(child), child))
                population = offspring
                metrics['local_moves'] += 1
        else:
            upper = objective_upper_bounds(problem, change_costs)
            scales = [max(1, n * (n - 1) // 2)]
            if task_type == 'repair':
                scales.extend([max(1, n), max(1, upper['change_cost'])])
            scales.append(max(1, upper['utility']))
            mutable = [i for i in range(n) if len(domains[i]) > 1]
            for _ in range(restarts):
                current = random_state()
                key = evaluate(current)
                for step in range(max_steps):
                    budget.check()
                    if not mutable:
                        break
                    if algorithm == 'hill_climbing':
                        moved = False
                        for child in neighbours(current):
                            candidate_key = evaluate(child)
                            if candidate_key < key:
                                current, key, moved = child, candidate_key, True
                                break
                        if not moved:
                            break
                    elif algorithm == 'min_conflicts':
                        # Select a conflicted variable, then a minimum-conflict value;
                        # objective breaks ties, random choice breaks remaining ties.
                        conflicted = [i for i in mutable if any(
                            clash(i, current[i], j, current[j]) for j in range(n) if j != i)]
                        i = rng.choice(conflicted or mutable)
                        ranked = []
                        for a in domains[i]:
                            budget.check()
                            child = current[:i] + (a,) + current[i + 1:]
                            metrics['attempted_assignments'] += 1
                            ranked.append((evaluate(child), child))
                        minimum = min(k for k, _ in ranked)
                        key, current = rng.choice([(k, v) for k, v in ranked if k == minimum])
                    else:  # simulated annealing: random single-variable proposal
                        i = rng.choice(mutable)
                        a = rng.choice(domains[i])
                        child = current[:i] + (a,) + current[i + 1:]
                        metrics['attempted_assignments'] += 1
                        candidate_key = evaluate(child)
                        # First differing normalized component controls uphill acceptance.
                        # Exact lexicographic comparison ALWAYS controls incumbent selection.
                        delta = next((float(y - x) / scale for x, y, scale in
                                      zip(key, candidate_key, scales) if x != y), 0.0)
                        temp = max(1e-12, temperature * cooling ** step)
                        if delta <= 0 or rng.random() < math.exp(-delta / temp):
                            current, key = child, candidate_key
                    metrics['local_moves'] += 1
    except (SearchTimeout, TimeoutError):
        termination = 'time_limit'
    except (SearchMemoryLimit, MemoryError):
        termination = 'memory_limit'
    found = best is not None
    if algorithm in COMPLETE:
        # Recursive CSP and Cartesian generation do not maintain an explicit frontier.
        metrics['max_frontier_size'] = None
    if algorithm in LOCAL:
        # These tree-search quantities have no equivalent for complete-state local methods.
        for field in ('expanded_nodes', 'backtracks', 'max_depth'):
            metrics[field] = None
        if algorithm not in ('local_beam', 'genetic_algorithm'):
            metrics['max_frontier_size'] = None
    result = dict(algorithm=algorithm, configuration=algorithm, heuristic=None, task_type=task_type,
                  seed=seed if algorithm in LOCAL else None, solution_found=found,
                  optimality_proven=False, infeasibility_proven=proven_unsat,
                  status=status_from(found, False, proven_unsat, termination),
                  termination_reason=termination, time_to_first_solution=first_time,
                  search_wall_time=budget.elapsed(), time_limit=time_limit, memory_limit_mb=memory_limit_mb,
                  uses_mrv=algorithm.startswith('csp_'), uses_degree=algorithm.startswith('csp_'),
                  uses_forward_checking=algorithm.startswith('csp_'), uses_lcv=algorithm.endswith('_lcv'),
                  uses_ac3='mac' in algorithm, **metrics,
                  soft_memory_checked=budget.max_rss_seen is not None,
                  soft_memory_max_rss_seen=budget.max_rss_seen, soft_memory_metric=budget.rss_kind,
                  search_options=dict(options),
                  notes='Complete feasibility search; first solution only.' if algorithm in COMPLETE else
                  'Incomplete local search; no infeasibility or global optimality proof. No solver warm start.')
    return finish_solution(result, problem, best, task_type, previous, change_costs)
