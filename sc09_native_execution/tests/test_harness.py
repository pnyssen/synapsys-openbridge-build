"""Exercises the native two-cycle acceptance harness against the real
confirmed-live Work Object / route row shapes."""

from __future__ import annotations

from sc09_native_execution.cycle import STATUS_CONSUMED
from sc09_native_execution.harness import run_two_cycle_acceptance_harness
from sc09_native_execution.tests.test_odoo_entitlement import SC09_ROUTE_ROW, WORK_OBJECT_ROW


def test_two_cycles_with_real_odoo_row_shapes_both_consume(tmp_path):
    results = run_two_cycle_acceptance_harness(
        work_object_row=WORK_OBJECT_ROW,
        route_row=SC09_ROUTE_ROW,
        route_id="RKm9SGtRU0elNB2B",
        principal="lane-D007",
        operation="controller_runtime",
        target="Governed runtime/projection",
        service_code="SC-09",
        enforcement_class="E1",
        claim_backend_root=tmp_path / "harness_claims",
    )
    assert len(results) == 2
    assert results[0].invocation_id != results[1].invocation_id
    assert all(r.status == STATUS_CONSUMED for r in results)


def test_harness_refuses_when_route_context_unpopulated(tmp_path):
    from sc09_native_execution.cycle import STATUS_REFUSED_AUTHORITY
    from sc09_native_execution.tests.test_odoo_entitlement import UNPOPULATED_ROUTE_ROW

    results = run_two_cycle_acceptance_harness(
        work_object_row=WORK_OBJECT_ROW,
        route_row=UNPOPULATED_ROUTE_ROW,
        route_id="unpopulated-route-1",
        principal="lane-D007",
        operation="controller_runtime",
        target="Governed runtime/projection",
        service_code="SC-09",
        enforcement_class="E1",
        claim_backend_root=tmp_path / "harness_claims_refused",
    )
    assert results[0].status == STATUS_REFUSED_AUTHORITY
