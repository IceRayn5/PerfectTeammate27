"""
slot_distribution.py

Standalone Slot Roster tier-entitlement distribution engine.

This module deliberately does NOT know anything about player scores or PuLP.
It converts:

    Tournament Slot Tier Limits
    + roster-group capacities
    + allocation weights
    + optional manual minimums

into a concrete whole-number distribution grid.

Important semantics:
- A tier cell represents ownership of that tier-or-lower entitlement.
- The lowest active tier is the baseline.
- Allocation weights describe priority for BETTER-THAN-BASELINE entitlements.
- No permanent numeric "tier values" are used.
- Manual entries are minimums, not locks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Mapping, Optional, Tuple

import pulp


TIERS: Tuple[str, ...] = (
    "Perfect",
    "Diamond",
    "Gold",
    "Silver",
    "Bronze",
    "Iron",
)

GROUPS: Tuple[str, ...] = (
    "Lineup",
    "SP",
    "RP",
    "Bench",
)

DEFAULT_WEIGHTS: Dict[str, int] = {
    "Lineup": 50,
    "SP": 30,
    "RP": 20,
    "Bench": 0,
}


class DistributionError(ValueError):
    """Raised when a legal distribution cannot be constructed."""


@dataclass(frozen=True)
class DistributionResult:
    grid: Dict[str, Dict[str, int]]
    active_tiers: Tuple[str, ...]
    baseline_tier: str
    capacities: Dict[str, int]
    weights: Dict[str, float]
    effective_allocation: Dict[str, float]

    @property
    def row_totals(self) -> Dict[str, int]:
        return {
            group: sum(self.grid[group].values())
            for group in GROUPS
        }

    @property
    def column_totals(self) -> Dict[str, int]:
        return {
            tier: sum(self.grid[group][tier] for group in GROUPS)
            for tier in self.active_tiers
        }


def derive_group_capacities(
    *,
    roster_size: int,
    num_pitchers: int,
    min_sp: int,
    use_dh: bool,
) -> Dict[str, int]:
    """
    Derive the exact optimizer-role counts used by the current Slot builder.

    "Min SP" means that many pitchers must occupy the SP-scored role.
    Additional starter-capable cards may still occupy RP/general-pitcher roles.
    """
    lineup = 9 if use_dh else 8
    sp = int(min_sp)
    rp = int(num_pitchers) - sp
    bench = int(roster_size) - int(num_pitchers) - lineup

    capacities = {
        "Lineup": lineup,
        "SP": sp,
        "RP": rp,
        "Bench": bench,
    }

    if roster_size < 0:
        raise DistributionError("Roster size cannot be negative.")
    if num_pitchers < 0:
        raise DistributionError("Pitcher count cannot be negative.")
    if sp < 0:
        raise DistributionError("Min SP cannot be negative.")
    if rp < 0:
        raise DistributionError(
            "Min SP cannot exceed the total pitcher count."
        )
    if bench < 0:
        raise DistributionError(
            "Roster settings leave a negative bench count."
        )
    if sum(capacities.values()) != roster_size:
        raise DistributionError(
            "Derived roster-group capacities do not equal roster size."
        )

    return capacities


def _clean_tier_limits(
    tier_limits: Mapping[str, int],
) -> Dict[str, int]:
    cleaned: Dict[str, int] = {}

    for tier in TIERS:
        try:
            value = int(tier_limits.get(tier, 0))
        except (TypeError, ValueError) as exc:
            raise DistributionError(
                f"{tier} slot limit must be a whole number."
            ) from exc

        if value < 0:
            raise DistributionError(
                f"{tier} slot limit cannot be negative."
            )

        cleaned[tier] = value

    return cleaned


def _clean_capacities(
    capacities: Mapping[str, int],
) -> Dict[str, int]:
    cleaned: Dict[str, int] = {}

    for group in GROUPS:
        try:
            value = int(capacities.get(group, 0))
        except (TypeError, ValueError) as exc:
            raise DistributionError(
                f"{group} capacity must be a whole number."
            ) from exc

        if value < 0:
            raise DistributionError(
                f"{group} capacity cannot be negative."
            )

        cleaned[group] = value

    return cleaned


def _normalize_weights(
    weights: Mapping[str, float],
) -> Dict[str, float]:
    cleaned: Dict[str, float] = {}

    for group in GROUPS:
        try:
            value = float(weights.get(group, 0))
        except (TypeError, ValueError) as exc:
            raise DistributionError(
                f"{group} weight must be numeric."
            ) from exc

        cleaned[group] = max(value, 0.0)

    total = sum(cleaned.values())

    if total <= 0:
        cleaned = {group: 1.0 for group in GROUPS}
        total = float(len(GROUPS))

    return {
        group: cleaned[group] / total
        for group in GROUPS
    }


def _active_tiers(
    tier_limits: Mapping[str, int],
) -> Tuple[str, ...]:
    return tuple(
        tier for tier in TIERS
        if int(tier_limits.get(tier, 0)) > 0
    )


def _empty_grid(
    active_tiers: Tuple[str, ...],
) -> Dict[str, Dict[str, int]]:
    return {
        group: {tier: 0 for tier in active_tiers}
        for group in GROUPS
    }


def _clean_minimums(
    minimums: Optional[Mapping[str, Mapping[str, int]]],
    active_tiers: Tuple[str, ...],
) -> Dict[str, Dict[str, int]]:
    out = _empty_grid(active_tiers)

    if not minimums:
        return out

    for group in GROUPS:
        group_values = minimums.get(group, {})

        for tier in active_tiers:
            raw = group_values.get(tier, 0)

            try:
                value = int(raw)
            except (TypeError, ValueError) as exc:
                raise DistributionError(
                    f"{group} / {tier} minimum must be a whole number."
                ) from exc

            if value < 0:
                raise DistributionError(
                    f"{group} / {tier} minimum cannot be negative."
                )

            out[group][tier] = value

    return out


def _validate_minimums(
    minimums: Mapping[str, Mapping[str, int]],
    tier_limits: Mapping[str, int],
    capacities: Mapping[str, int],
    active_tiers: Tuple[str, ...],
) -> None:
    for tier in active_tiers:
        used = sum(minimums[group][tier] for group in GROUPS)
        allowed = int(tier_limits[tier])

        if used > allowed:
            raise DistributionError(
                f"{tier} is over-allocated by manual minimums: "
                f"{used} assigned, {allowed} available."
            )

    for group in GROUPS:
        used = sum(minimums[group][tier] for tier in active_tiers)
        allowed = int(capacities[group])

        if used > allowed:
            raise DistributionError(
                f"{group} is over capacity from manual minimums: "
                f"{used} assigned, {allowed} available."
            )


def _weighted_choice(
    *,
    eligible_groups: Tuple[str, ...],
    weights: Mapping[str, float],
    premium_assigned: Mapping[str, int],
    premium_capacity: Mapping[str, int],
    ordinal: int,
    singleton_tier: bool,
) -> str:
    """
    Pick one group deterministically for the next better-than-baseline slot.

    The choice uses a running weighted-deficit calculation. Capacity pressure
    is included so that when a preferred group fills, remaining opportunity
    naturally redistributes.

    A tier containing exactly one entitlement gets a small deterministic
    priority head-start. This prevents a run of one-off premium tiers from
    mechanically bouncing Lineup -> SP -> RP just because each new entitlement
    changes the running fractional deficit. It still uses the same weights and
    capacity rules; it does not assign a numeric value to the tier.

    No numeric value is attached to the tier itself. Tiers are simply processed
    from better to worse.
    """
    best_group = eligible_groups[0]
    best_key = None

    total_weight = sum(weights[g] for g in eligible_groups)

    if total_weight <= 0:
        total_weight = float(len(eligible_groups))
        local_weights = {g: 1.0 for g in eligible_groups}
    else:
        local_weights = {
            g: weights[g] / total_weight
            for g in eligible_groups
        }

    for priority_index, group in enumerate(GROUPS):
        if group not in eligible_groups:
            continue

        # Scarce one-off tiers should honor the priority ordering a little
        # more strongly than a normal multi-slot tier. The head-start affects
        # only the running allocation calculation; it is not a tier value.
        startup_credit = 3 if singleton_tier else 0

        expected_so_far = (
            local_weights[group]
            * (ordinal + startup_credit)
        )
        deficit = expected_so_far - premium_assigned[group]

        remaining_need = (
            premium_capacity[group] - premium_assigned[group]
        )

        # Primary: running weighted deficit.
        # Secondary: remaining legal need.
        # Final tie-break: stable group order Lineup > SP > RP > Bench.
        key = (
            deficit,
            remaining_need,
            -priority_index,
        )

        if best_key is None or key > best_key:
            best_key = key
            best_group = group

    return best_group


def generate_distribution(
    *,
    tier_limits: Mapping[str, int],
    capacities: Mapping[str, int],
    weights: Mapping[str, float] = DEFAULT_WEIGHTS,
    minimums: Optional[Mapping[str, Mapping[str, int]]] = None,
) -> DistributionResult:
    """
    Generate a complete legal distribution.

    minimums:
        Optional manual cell values. Each supplied value means "at least this
        many". The allocator may add more to that cell, but never subtracts
        from it.

    Raises DistributionError if the tournament definition, roster structure,
    or manual minimums make completion impossible.
    """
    limits = _clean_tier_limits(tier_limits)
    caps = _clean_capacities(capacities)

    roster_size = sum(limits.values())

    if roster_size != sum(caps.values()):
        raise DistributionError(
            "Slot Tier Limits and roster-group capacities must total "
            "the same roster size."
        )

    active = _active_tiers(limits)

    if not active:
        raise DistributionError(
            "At least one Slot Tier Limit must be greater than zero."
        )

    if len(active) == 1:
        raise DistributionError(
            "A single-tier tournament does not need Slot Roster allocation. "
            "Use the Regular Roster Builder instead."
        )

    baseline = active[-1]
    normalized_weights = _normalize_weights(weights)
    grid = _clean_minimums(minimums, active)

    _validate_minimums(
        grid,
        limits,
        caps,
        active,
    )

    remaining_col = {
        tier: limits[tier] - sum(grid[group][tier] for group in GROUPS)
        for tier in active
    }

    remaining_row = {
        group: caps[group] - sum(grid[group][tier] for tier in active)
        for group in GROUPS
    }

    # Better-than-baseline capacity remaining after manual commitments.
    better_tiers = tuple(tier for tier in active if tier != baseline)

    premium_assigned = {
        group: sum(grid[group][tier] for tier in better_tiers)
        for group in GROUPS
    }

    # A group's premium capacity is its row capacity minus any baseline minimum.
    premium_capacity = {
        group: caps[group] - grid[group][baseline]
        for group in GROUPS
    }

    # Process BETTER tiers first. This is the heart of the model.
    ordinal = sum(premium_assigned.values())

    for tier in better_tiers:
        for _ in range(remaining_col[tier]):
            eligible = tuple(
                group for group in GROUPS
                if remaining_row[group] > 0
                and premium_assigned[group] < premium_capacity[group]
            )

            if not eligible:
                raise DistributionError(
                    f"No legal group capacity remains for the {tier} slots."
                )

            ordinal += 1

            chosen = _weighted_choice(
                eligible_groups=eligible,
                weights=normalized_weights,
                premium_assigned=premium_assigned,
                premium_capacity=premium_capacity,
                ordinal=ordinal,
                singleton_tier=(limits[tier] == 1),
            )

            grid[chosen][tier] += 1
            remaining_row[chosen] -= 1
            premium_assigned[chosen] += 1

    # The baseline is not "worth zero"; it simply fills whatever legal row
    # capacity remains after better-than-baseline opportunities are assigned.
    baseline_remaining = remaining_col[baseline]

    for group in GROUPS:
        need = remaining_row[group]

        if need > baseline_remaining:
            need = baseline_remaining

        grid[group][baseline] += need
        remaining_row[group] -= need
        baseline_remaining -= need

    if baseline_remaining != 0:
        raise DistributionError(
            f"{baseline_remaining} {baseline} baseline slots could not be assigned."
        )

    if any(value != 0 for value in remaining_row.values()):
        details = ", ".join(
            f"{group}: {value}"
            for group, value in remaining_row.items()
            if value
        )
        raise DistributionError(
            "Distribution did not fill every roster-group capacity: "
            + details
        )

    # Final defensive validation.
    for tier in active:
        actual = sum(grid[group][tier] for group in GROUPS)
        if actual != limits[tier]:
            raise DistributionError(
                f"{tier} total is {actual}; expected {limits[tier]}."
            )

    for group in GROUPS:
        actual = sum(grid[group][tier] for tier in active)
        if actual != caps[group]:
            raise DistributionError(
                f"{group} total is {actual}; expected {caps[group]}."
            )

    total_better = sum(
        grid[group][tier]
        for group in GROUPS
        for tier in better_tiers
    )

    if total_better > 0:
        effective = {
            group: (
                sum(grid[group][tier] for tier in better_tiers)
                / total_better
            )
            for group in GROUPS
        }
    else:
        effective = {group: 0.0 for group in GROUPS}

    return DistributionResult(
        grid=grid,
        active_tiers=active,
        baseline_tier=baseline,
        capacities=caps,
        weights=normalized_weights,
        effective_allocation=effective,
    )



def make_grid_legal(
    *,
    grid: Mapping[str, Mapping[str, int]],
    tier_limits: Mapping[str, int],
    capacities: Mapping[str, int],
    weights: Mapping[str, float] = DEFAULT_WEIGHTS,
    edited_cells: Optional[set[tuple[str, str]]] = None,
) -> DistributionResult:
    """
    Rebalance an edited grid into the nearest legal distribution.

    Semantics:
    - Cells explicitly edited by the user are preserved EXACTLY.
    - Unedited cells may increase or decrease.
    - Tournament tier totals and roster-group capacities remain hard law.
    - Primary objective: change as few total cell units as possible.
    - Secondary objective: among equally small repairs, stay close to the
      current weight-generated recommendation.

    If the user's edited cells are mutually impossible, raise DistributionError
    and leave the UI unchanged.
    """
    limits = _clean_tier_limits(tier_limits)
    caps = _clean_capacities(capacities)

    if sum(limits.values()) != sum(caps.values()):
        raise DistributionError(
            "Slot Tier Limits and roster-group capacities must total "
            "the same roster size."
        )

    active = _active_tiers(limits)

    if len(active) < 2:
        raise DistributionError(
            "A single-tier tournament should use the Regular Roster Builder."
        )

    current = _empty_grid(active)

    for group in GROUPS:
        source = grid.get(group, {})

        for tier in active:
            raw = source.get(tier, 0)

            try:
                value = int(raw)
            except (TypeError, ValueError) as exc:
                raise DistributionError(
                    f"{group} / {tier} must be a whole number."
                ) from exc

            if value < 0:
                raise DistributionError(
                    f"{group} / {tier} cannot be negative."
                )

            current[group][tier] = value

    locked = set(edited_cells or set())

    for group, tier in locked:
        if group not in GROUPS or tier not in active:
            continue

        value = current[group][tier]

        if value > caps[group]:
            raise DistributionError(
                f"{group} / {tier} is set to {value}, but {group} has "
                f"only {caps[group]} total roster spots."
            )

        if value > limits[tier]:
            raise DistributionError(
                f"{group} / {tier} is set to {value}, but the tournament "
                f"has only {limits[tier]} {tier} entitlements."
            )

    # Fast edited-cell feasibility checks.
    for group in GROUPS:
        locked_total = sum(
            current[group][tier]
            for tier in active
            if (group, tier) in locked
        )

        if locked_total > caps[group]:
            raise DistributionError(
                f"Your edited {group} cells total {locked_total}, but "
                f"{group} has only {caps[group]} roster spots."
            )

    for tier in active:
        locked_total = sum(
            current[group][tier]
            for group in GROUPS
            if (group, tier) in locked
        )

        if locked_total > limits[tier]:
            raise DistributionError(
                f"Your edited {tier} cells total {locked_total}, but "
                f"the tournament provides only {limits[tier]}."
            )

    recommended = generate_distribution(
        tier_limits=limits,
        capacities=caps,
        weights=weights,
    ).grid

    problem = pulp.LpProblem(
        "MakeSlotDistributionLegal",
        pulp.LpMinimize,
    )

    cell = {
        (group, tier): pulp.LpVariable(
            f"cell_{group}_{tier}",
            lowBound=0,
            cat=pulp.LpInteger,
        )
        for group in GROUPS
        for tier in active
    }

    # Hard row totals.
    for group in GROUPS:
        problem += (
            pulp.lpSum(
                cell[(group, tier)]
                for tier in active
            )
            == caps[group]
        )

    # Hard column totals.
    for tier in active:
        problem += (
            pulp.lpSum(
                cell[(group, tier)]
                for group in GROUPS
            )
            == limits[tier]
        )

    # User-edited cells are exact requested targets.
    for group, tier in locked:
        if group in GROUPS and tier in active:
            problem += (
                cell[(group, tier)]
                == current[group][tier]
            )

    # Absolute distance from the user's current grid.
    current_dev = {}

    for group in GROUPS:
        for tier in active:
            plus = pulp.LpVariable(
                f"cur_plus_{group}_{tier}",
                lowBound=0,
            )
            minus = pulp.LpVariable(
                f"cur_minus_{group}_{tier}",
                lowBound=0,
            )

            problem += (
                cell[(group, tier)]
                - current[group][tier]
                == plus - minus
            )

            current_dev[(group, tier)] = plus + minus

    total_current_change = pulp.lpSum(
        current_dev.values()
    )

    # First pass: make the smallest possible repair.
    problem.setObjective(
        total_current_change
    )

    solver = pulp.PULP_CBC_CMD(
        msg=False
    )

    status = problem.solve(
        solver
    )

    if pulp.LpStatus[status] != "Optimal":
        raise DistributionError(
            "Those edited cells cannot be completed into a legal grid. "
            "Change one or more edited cells and try again."
        )

    minimum_change = float(
        pulp.value(
            total_current_change
        )
        or 0.0
    )

    problem += (
        total_current_change
        <= minimum_change + 1e-6
    ), "MinimumGridRepair"

    # Second pass: among equally small repairs, stay near the current
    # weight-generated recommendation.
    recommended_dev = []

    for group in GROUPS:
        for tier in active:
            plus = pulp.LpVariable(
                f"rec_plus_{group}_{tier}",
                lowBound=0,
            )
            minus = pulp.LpVariable(
                f"rec_minus_{group}_{tier}",
                lowBound=0,
            )

            problem += (
                cell[(group, tier)]
                - int(recommended[group][tier])
                == plus - minus
            )

            recommended_dev.append(
                plus + minus
            )

    problem.setObjective(
        pulp.lpSum(
            recommended_dev
        )
    )

    status = problem.solve(
        solver
    )

    if pulp.LpStatus[status] != "Optimal":
        raise DistributionError(
            "The grid could not be repaired."
        )

    repaired = {
        group: {
            tier: int(
                round(
                    float(
                        pulp.value(
                            cell[(group, tier)]
                        )
                        or 0.0
                    )
                )
            )
            for tier in active
        }
        for group in GROUPS
    }

    better_tiers = tuple(
        tier
        for tier in active
        if tier != active[-1]
    )

    total_better = sum(
        repaired[group][tier]
        for group in GROUPS
        for tier in better_tiers
    )

    effective = {
        group: (
            sum(
                repaired[group][tier]
                for tier in better_tiers
            )
            / total_better
            if total_better > 0
            else 0.0
        )
        for group in GROUPS
    }

    return DistributionResult(
        grid=repaired,
        active_tiers=active,
        baseline_tier=active[-1],
        capacities=caps,
        weights=_normalize_weights(weights),
        effective_allocation=effective,
    )


def validate_distribution(
    *,
    grid: Mapping[str, Mapping[str, int]],
    tier_limits: Mapping[str, int],
    capacities: Mapping[str, int],
) -> Tuple[bool, Tuple[str, ...]]:
    """
    Validate a completed user-edited distribution grid.

    This performs only grid/tournament/roster-structure validation.
    Player-pool feasibility remains the optimizer's job.
    """
    errors = []

    try:
        limits = _clean_tier_limits(tier_limits)
        caps = _clean_capacities(capacities)
    except DistributionError as exc:
        return False, (str(exc),)

    active = _active_tiers(limits)

    if len(active) == 1:
        return False, (
            "A single-tier tournament should use the Regular Roster Builder.",
        )

    parsed = _empty_grid(active)

    for group in GROUPS:
        values = grid.get(group, {})

        for tier in active:
            raw = values.get(tier, 0)

            try:
                value = int(raw)
            except (TypeError, ValueError):
                errors.append(
                    f"{group} / {tier} must be a whole number."
                )
                continue

            if value < 0:
                errors.append(
                    f"{group} / {tier} cannot be negative."
                )
                continue

            parsed[group][tier] = value

    for tier in active:
        actual = sum(parsed[group][tier] for group in GROUPS)
        expected = limits[tier]

        if actual != expected:
            direction = "over" if actual > expected else "under"
            errors.append(
                f"{tier} column is {direction}-allocated: "
                f"{actual} assigned, {expected} required."
            )

    for group in GROUPS:
        actual = sum(parsed[group][tier] for tier in active)
        expected = caps[group]

        if actual != expected:
            direction = "over" if actual > expected else "under"
            errors.append(
                f"{group} row is {direction}-allocated: "
                f"{actual} assigned, {expected} required."
            )

    return not errors, tuple(errors)