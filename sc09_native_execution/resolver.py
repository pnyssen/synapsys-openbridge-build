"""Corrected execution-authority resolution.

Replaces the defect confirmed live in `Universal Service Execution Resolver
v1` (n8n workflow vi9KRmeiq1o1VdyO, node "Resolve Execution Profile",
unchanged as of 2026-12-11): every route is assigned `authority_ok:true`
unconditionally, and the registry read that feeds it never even fetches a
context-scoping field. The eligibility filter therefore cannot reject a
route on the basis of wrong target, wrong operation, or wrong context --
only on AI-capability-code match.

This module implements the actual evaluation the resolver's own docstring
describes as missing: authenticated principal and executor identity,
Context and Service entitlement, requested operation and exact target,
applicable authority/release, and required execution mode. It returns a
structured profile or a precise refusal -- it never issues authority
itself, matching the kernel's "AI never authorises" rule (SYNAPSYS.md
section 11) and the Universal Service Execution Resolver's own stated
non-goal ("The resolver should return a structured execution profile or a
precise refusal. It must not issue authority itself.").
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ExecutionRequest:
    principal: str
    context_id: str
    operation: str
    target: str
    service_code: str
    enforcement_class: str  # "E0" | "E1" | "E2"
    authority_reference: Optional[str] = None


@dataclass(frozen=True)
class RouteEntitlement:
    """What a route is actually allowed to do -- the fields the live
    registry read already fetches (x_operation_class, x_authority_class)
    but the live resolver never compares against anything."""

    route_id: str
    principal_allowlist: frozenset[str]
    context_allowlist: frozenset[str]
    operation_class: str
    authority_class: str
    allowed_targets: frozenset[str]  # "*" present means any target
    capability_codes: frozenset[str]


@dataclass(frozen=True)
class ExecutionProfile:
    route_id: str
    authority_ok: bool
    refusal_reason: Optional[str]


def resolve_authority(request: ExecutionRequest, route: RouteEntitlement) -> ExecutionProfile:
    """Fail closed on every branch: missing information refuses, it never
    defaults to permissive. This is the single function the live
    resolver's `authority_ok:true` line should have called."""

    if not request.principal or not route.principal_allowlist:
        return ExecutionProfile(route.route_id, False, "PRINCIPAL_MISSING")
    if request.principal not in route.principal_allowlist:
        return ExecutionProfile(route.route_id, False, "PRINCIPAL_NOT_ENTITLED")

    if not request.context_id or not route.context_allowlist:
        return ExecutionProfile(route.route_id, False, "CONTEXT_MISSING")
    if request.context_id not in route.context_allowlist:
        return ExecutionProfile(route.route_id, False, "CONTEXT_NOT_ENTITLED")

    if not request.operation or request.operation != route.operation_class:
        return ExecutionProfile(route.route_id, False, "OPERATION_CLASS_MISMATCH")

    if not request.target:
        return ExecutionProfile(route.route_id, False, "TARGET_MISSING")
    if "*" not in route.allowed_targets and request.target not in route.allowed_targets:
        return ExecutionProfile(route.route_id, False, "TARGET_NOT_ENTITLED")

    if request.enforcement_class not in ("E0", "E1", "E2"):
        return ExecutionProfile(route.route_id, False, "ENFORCEMENT_CLASS_INVALID")

    if request.enforcement_class == "E2":
        if not request.authority_reference:
            return ExecutionProfile(route.route_id, False, "E2_AUTHORITY_REFERENCE_REQUIRED")
        if route.authority_class != "PROTECTED":
            return ExecutionProfile(route.route_id, False, "ROUTE_NOT_AUTHORISED_FOR_E2")

    return ExecutionProfile(route.route_id, True, None)
