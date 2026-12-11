"""Principal/Context/target entitlement resolved from existing Odoo
relationships -- no new Odoo field added, per CONTROL:
SS-SC09-SOLUTION-FIRST-NATIVE-INTEGRATION-V3 item 2 ("prefer existing
relationships over new Odoo fields").

Corrects a real modelling error carried in v1/v2 of this module: a
work-object slug like "WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001"
was treated as if it WERE the Context. Live schema reads this turn
(`execute_odoo(..., fields_get)`) and live data reads (`search_odoo`) show
these are two distinct, already-related models:

- `x_ss_context_master` -- the Context itself. Its own slug field is
  `x_context_id` (char), e.g. "CTX-SS" (id=1, "SynapSys Enterprise").
- `x_ss_work_object_register` -- a Work Object. Its slug field is
  `x_work_object_code` (char), e.g.
  "WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001" (id=111, confirmed
  live). It carries `x_context_id` (many2one -> x_ss_context_master):
  WO-NAVIGATOR-...-001's context is `[1, "CTX-SS"]`. It also carries
  `x_current_state_revision` (integer, confirmed live = 149, matching the
  independently-known canonical_state_revision for this Work Object) and
  `x_expected_return_ref` (char) -- the SAME fields `acceptance.py`'s
  `ExpectedIdentity` already modelled abstractly; this module is what
  would read them from the real row instead of a caller-supplied stub.
- `x_ss_route_capability_registry` (the resolver's own route registry)
  ALSO carries `x_context_id` (many2one -> x_ss_context_master, same
  model) and `x_target_system` (char) -- both already exist in schema.

Confirmed live, this turn: the real SC-09 carrier route
(`x_route_external_id = "RKm9SGtRU0elNB2B"`, the active production
workflow) has `x_context_id = [1, "CTX-SS"]` -- the SAME Context as
WO-NAVIGATOR-...-001. The context-entitlement check this module implements
would therefore correctly ADMIT that real route for that real Work Object
today, using only data that already exists.

Honest, counted finding, not glossed over: of 136 live routes, only 58
(43%) have `x_context_id` set and 82 (60%) have `x_target_system` set --
the relationship exists and is used, but is not universally populated.
A route with neither field set fails closed here (refused, not
permissive-by-missing-data) -- consistent with "fail closed when required
information is absent".

Also honest: no `principal_allowlist`-equivalent field exists anywhere in
this schema (checked `x_ss_route_capability_registry`, `x_service_catalogue`,
`x_ss_release`, `x_ss_work_object_register`). The closest EXISTING
relationship is n8n's own per-caller inbound credential pattern, already
demonstrated in production: `H1-CGPT-N8N-Inbound-Auth` (shared, used by
both the resolver and invocation-canary webhooks today) alongside a
SEPARATE, already-provisioned `X-D007-Systems-Integration` credential
(id `1CyWIBcnSix6TE8y`, created 2026-11-14) that exists in the same n8n
instance but is not yet bound to either workflow's webhook node. Binding a
distinct named credential per caller and reading which one authenticated a
given inbound call (n8n exposes this on the webhook item as
`$json.headers` plus the credential id the trigger resolved) is the
existing mechanism to reuse for principal identity -- not a new Odoo
field, and not a new concept, just not yet wired to these two specific
workflows. `PrincipalBinding` below models this as the resolver would
consume it; actually wiring the credential to the webhook node is listed
as an open item, not claimed as done.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .resolver import ExecutionRequest, RouteEntitlement


def _m2o_id(value: Any) -> Optional[int]:
    """Parse an Odoo search_read many2one value: [id, display_name] or
    False. Returns None for False/missing -- never 0, which would be a
    valid-looking id and collide with a falsy check downstream."""
    if isinstance(value, (list, tuple)) and len(value) >= 1 and value[0] is not None:
        return int(value[0])
    return None


@dataclass(frozen=True)
class WorkObjectRecord:
    work_object_code: str
    context_numeric_id: Optional[int]
    current_state_revision: Optional[int]
    expected_return_ref: Optional[str]
    owner_user_id: Optional[int]

    @classmethod
    def from_row(cls, row: dict) -> "WorkObjectRecord":
        return cls(
            work_object_code=str(row.get("x_work_object_code") or ""),
            context_numeric_id=_m2o_id(row.get("x_context_id")),
            current_state_revision=row.get("x_current_state_revision"),
            expected_return_ref=(str(row["x_expected_return_ref"]) if row.get("x_expected_return_ref") else None),
            owner_user_id=_m2o_id(row.get("x_owner_user_id")),
        )


@dataclass(frozen=True)
class PrincipalBinding:
    """Models the n8n-credential-per-caller identity this lane proposes
    reusing. `credential_id` is the id n8n reports as having authenticated
    the inbound webhook call (not a secret -- credential ids are already
    visible in workflow JSON, e.g. `H1-CGPT-N8N-Inbound-Auth` =
    `9gaq6IiZhQLiEJV7`, as plainly as any other node parameter)."""

    credential_id: str
    principal: str


def route_context_numeric_id(route_row: dict) -> Optional[int]:
    return _m2o_id(route_row.get("x_context_id"))


def route_target_system(route_row: dict) -> Optional[str]:
    value = route_row.get("x_target_system")
    return str(value) if value else None


def build_route_entitlement_from_odoo(
    route_row: dict,
    *,
    route_id: str,
    principal_allowlist: frozenset,
    capability_codes: frozenset,
) -> RouteEntitlement:
    """Builds a RouteEntitlement from a real x_ss_route_capability_registry
    search_read row. A route with an unset x_context_id or x_target_system
    gets an EMPTY allowlist for that dimension -- fails closed, does not
    default to permissive, exactly as a route with missing data should be
    treated given 43%/60% live population confirmed above."""
    context_numeric_id = route_context_numeric_id(route_row)
    target_system = route_target_system(route_row)
    return RouteEntitlement(
        route_id=route_id,
        principal_allowlist=principal_allowlist,
        context_allowlist=frozenset({str(context_numeric_id)}) if context_numeric_id is not None else frozenset(),
        operation_class=str(route_row.get("x_operation_class") or ""),
        authority_class=str(route_row.get("x_authority_class") or ""),
        allowed_targets=frozenset({target_system}) if target_system else frozenset(),
        capability_codes=capability_codes,
    )


def build_request_from_work_object(
    work_object: WorkObjectRecord,
    *,
    principal: str,
    operation: str,
    target: str,
    service_code: str,
    enforcement_class: str,
    authority_reference: Optional[str] = None,
) -> ExecutionRequest:
    """The request's context_id is the Work Object's OWN resolved Context
    numeric id (as a string, to match RouteEntitlement's string-keyed
    allowlist) -- not the work-object slug itself. This is the corrected
    relationship: entitlement is scoped by Context, a Work Object merely
    carries a reference to which Context it belongs to."""
    context_id = str(work_object.context_numeric_id) if work_object.context_numeric_id is not None else ""
    return ExecutionRequest(
        principal=principal,
        context_id=context_id,
        operation=operation,
        target=target,
        service_code=service_code,
        enforcement_class=enforcement_class,
        authority_reference=authority_reference,
    )
