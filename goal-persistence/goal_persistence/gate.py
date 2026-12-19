"""Operational gate. The invariant is OPERATIONAL only when all ten acceptance tests carry
native-observed evidence plus D007 release and independent D009 assurance. Offline-fixture
results can never open this gate."""
TEN = ["AT01", "AT02", "AT03", "AT04", "AT05", "AT06", "AT07", "AT08", "AT09", "AT10"]
NATIVE_FIELDS = ("runtime_version", "execution_id", "readback_sha256", "state_identity")


def operational_status(results, d007_release_ref=None, d009_return_ref=None):
    missing, offline_only = [], []
    for t in TEN:
        r = results.get(t) or {}
        nat = r.get("native_observed")
        if isinstance(nat, dict) and nat.get("status") == "PASS" and all(nat.get(f) for f in NATIVE_FIELDS):
            continue
        (offline_only if r.get("offline_fixture") == "PASS" else missing).append(t)
    ok = not missing and not offline_only
    reasons = []
    if missing or offline_only:
        reasons.append("native-observed evidence absent for: " + ",".join(missing + offline_only))
    if not d007_release_ref:
        reasons.append("no D007 release reference")
    if not d009_return_ref:
        reasons.append("no independent D009 return reference")
    return {"operational": ok and bool(d007_release_ref) and bool(d009_return_ref),
            "reasons": reasons, "offline_only": offline_only, "not_run_or_failed": missing}
