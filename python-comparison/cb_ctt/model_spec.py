from __future__ import annotations

from dataclasses import dataclass

from .models import CBCTTInstance


@dataclass
class TieredModelSpec:
    """Shared tiered binary variable index specification for CP-SAT and MILP."""

    instance: CBCTTInstance
    avail_periods: list[list[int]]  # course_idx -> list of available periods
    t_index: dict[tuple[int, int], int]  # (course_idx, period) -> idx
    x_index: dict[tuple[int, int, int], int]  # (course_idx, period, room_idx) -> idx
    conflict_cliques: list[list[int]]  # deduplicated maximal/natural cliques (teacher + curricula)


def build_model_spec(instance: CBCTTInstance) -> TieredModelSpec:
    """Construct compact variable maps and deduplicated conflict cliques."""
    unavail = set(instance.unavailable_pairs)
    avail_periods: list[list[int]] = []
    t_index: dict[tuple[int, int], int] = {}
    x_index: dict[tuple[int, int, int], int] = {}

    for c in instance.courses:
        c_periods: list[int] = []
        for p in range(instance.total_periods):
            if (c.idx, p) in unavail:
                continue
            c_periods.append(p)
            t_index[(c.idx, p)] = len(t_index)
            for r in instance.rooms:
                x_index[(c.idx, p, r.idx)] = len(x_index)
        avail_periods.append(c_periods)

    # Deduplicate teacher groups and curricula cliques
    clique_sets: list[set[int]] = []
    by_teacher: dict[int, set[int]] = {}
    for c in instance.courses:
        by_teacher.setdefault(c.teacher_idx, set()).add(c.idx)
    for grp in by_teacher.values():
        if len(grp) > 1:
            clique_sets.append(grp)
    for q in instance.curricula:
        if len(q.course_indices) > 1:
            clique_sets.append(set(q.course_indices))

    # Remove exact subsets to avoid redundant constraints in MILP/CP-SAT
    unique_cliques: list[list[int]] = []
    sorted_cliques = sorted(clique_sets, key=len, reverse=True)
    for clq in sorted_cliques:
        if not any(clq <= set(existing) for existing in unique_cliques):
            unique_cliques.append(sorted(clq))

    return TieredModelSpec(
        instance=instance,
        avail_periods=avail_periods,
        t_index=t_index,
        x_index=x_index,
        conflict_cliques=unique_cliques,
    )
