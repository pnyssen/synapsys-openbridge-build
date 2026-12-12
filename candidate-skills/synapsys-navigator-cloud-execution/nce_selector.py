"""Dynamic, capability-typed resource selection with re-selection and motion.

A Resource advertises what it can actually do (capabilities, entitled
Contexts, permitted operations, tested config digest, health, cost, FFE fit).
Selection never invents a resource and never widens rights: a fallback is
only chosen among resources that independently satisfy every hard filter.
"""
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Mapping, Optional, Tuple

FFE = ("form", "flow", "evolve")


@dataclass(frozen=True)
class Resource:
    resource_id: str
    cluster: str                     # nyssen | synapsys | odoo | other
    actor_id: str                    # identity that performs effects (never an acceptor)
    capabilities: FrozenSet[str]
    contexts: FrozenSet[str]         # entitled Contexts
    ops: FrozenSet[str]              # permitted operations
    config_digest: str               # equivalent current rights-cleared config
    ffe: Tuple[float, float, float]  # fit for form, flow, evolve (0..1)
    cost_nano: int = 0
    health: float = 1.0              # 0..1 from observation
    available: bool = True
    max_concurrency: int = 1         # singleFlight until concurrency proved


@dataclass(frozen=True)
class Demand:
    context_id: str
    capability: str
    config_digest: str
    profile: Tuple[float, float, float] = (1.0, 1.0, 0.0)
    required_ops: FrozenSet[str] = frozenset()
    exclude_ids: FrozenSet[str] = frozenset()
    max_cost_nano: int = 10**12
    min_health: float = 0.3
    learned: Mapping[str, float] = field(default_factory=dict)  # resource_id -> accepted-quality in [0,1] (Evolve)


@dataclass
class Selection:
    resource: Optional[Resource]
    score: float
    reason: str
    rejected: Dict[str, str] = field(default_factory=dict)


def _fit(profile, ffe) -> float:
    total = sum(profile) or 1.0
    return sum(p * f for p, f in zip(profile, ffe)) / total


def rank(demand: Demand, resources: List[Resource]):
    """Return (ordered eligible Resources, rejected{id: reason}, scores{id: score})."""
    rejected: Dict[str, str] = {}
    scored = []
    for r in resources:
        if r.resource_id in demand.exclude_ids:
            rejected[r.resource_id] = "EXCLUDED"
        elif not r.available:
            rejected[r.resource_id] = "UNAVAILABLE"
        elif demand.capability not in r.capabilities:
            rejected[r.resource_id] = "NO_CAPABILITY"
        elif demand.context_id not in r.contexts:
            rejected[r.resource_id] = "NOT_ENTITLED_FOR_CONTEXT"
        elif not demand.required_ops <= r.ops:
            rejected[r.resource_id] = "OPERATION_NOT_PERMITTED"
        elif r.config_digest != demand.config_digest:
            rejected[r.resource_id] = "CONFIG_DIGEST_MISMATCH"
        elif r.health < demand.min_health:
            rejected[r.resource_id] = "UNHEALTHY"
        elif r.cost_nano > demand.max_cost_nano:
            rejected[r.resource_id] = "OVER_COST_CAP"
        else:
            cost_term = 1.0 - min(1.0, r.cost_nano / max(1, demand.max_cost_nano))
            q = demand.learned.get(r.resource_id, 0.5)  # neutral prior: no evidence, no preference
            score = round(0.5 * _fit(demand.profile, r.ffe) + 0.25 * r.health + 0.1 * cost_term + 0.15 * q, 6)
            scored.append((-score, r.resource_id, r, score))
    scored.sort(key=lambda x: (x[0], x[1]))  # deterministic tie-break by id
    return [x[2] for x in scored], rejected, {x[1]: x[3] for x in scored}


def select(demand: Demand, resources: List[Resource]) -> Selection:
    ordered, rejected, scores = rank(demand, resources)
    if not ordered:
        return Selection(None, 0.0, "NO_ELIGIBLE_RESOURCE", rejected)
    best = ordered[0]
    for r in ordered[1:]:
        rejected[r.resource_id] = f"OUTSCORED({scores[r.resource_id]})"
    return Selection(best, scores[best.resource_id], f"SELECTED score={scores[best.resource_id]}", rejected)


def plan_motion(demand: Demand, incumbent_id: Optional[str], resources: List[Resource], margin: float = 0.05):
    """Per-node tri-directional movement.

    neutral  : incumbent still eligible and not beaten by > margin -> keep (preserve healthy elements)
    backward : incumbent no longer eligible -> fall back to best eligible alternative
    forward  : a candidate beats the healthy incumbent by > margin -> advance
    hold     : nothing eligible (local hold; never invented)
    """
    best = select(demand, resources)
    if best.resource is None:
        return "hold", None, best
    if incumbent_id is None:
        return "forward", best.resource, best
    inc = select(Demand(**{**demand.__dict__, "exclude_ids": frozenset(r.resource_id for r in resources if r.resource_id != incumbent_id)}), resources)
    if inc.resource is None:
        return "backward", best.resource, best
    if best.resource.resource_id != incumbent_id and best.score - inc.score > margin:
        return "forward", best.resource, best
    return "neutral", inc.resource, inc
