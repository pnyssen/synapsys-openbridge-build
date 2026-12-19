"""Known failure mechanisms and their deterministic recovery action."""
import re
TRANSIENT = "SESSION_TERMINATED"; NOTFOUND = "NOT_FOUND"; ROOT = "WRONG_ROOT_PREFIX"
REFUSED = "REFUSED_EXTENSION"; HASH = "HASH_MISMATCH"; BYTES = "BYTE_COUNT_MISMATCH"
RATE = "RATE_LIMITED"; SEARCH_LAG = "SEARCH_LAG"; UNCLASSIFIED = "UNCLASSIFIED"
PERMISSION = "PERMISSION_DENIED"; TRANSPORT_STATE = "TRANSPORT_STATE"

RECOVERY = {
    TRANSIENT: "retry_same_route_once_then_alternate_route",
    NOTFOUND: "list_parent_then_decide",
    ROOT: "toggle_root_prefix",
    REFUSED: "route_to_sp_v2_read_bytes_or_txt_companion",
    HASH: "reread_once_then_fail_with_both_hashes",
    BYTES: "reread_once_then_fail_with_both_counts",
    RATE: "bounded_backoff_retry",
    SEARCH_LAG: "use_exact_path_or_parent_listing",
    UNCLASSIFIED: "alternate_route_then_escalate_with_raw_error",
    PERMISSION: "change_route_no_retry",
    TRANSPORT_STATE: "serialise_calls_then_retry_once",
}
_RULES = [
    (TRANSIENT, r"session terminated|session (expired|closed)|connection (reset|closed)"),
    (PERMISSION, r"\b40[13]\b|forbidden|permission denied|unauthori[sz]ed"),
    (TRANSPORT_STATE, r"^\s*(idle|request-sent)\s*$|request-sent"),
    (RATE, r"\b429\b|\b503\b|throttl|too many requests|rate limit"),
    (REFUSED, r"refus|unsupported (file|extension|type)|not allowed.*extension"),
    (NOTFOUND, r"\b404\b|not ?found|does not exist|itemNotFound|NOT_RETRIEVED"),
]
def classify(error: str) -> str:
    for name, pat in _RULES:
        if re.search(pat, error or "", re.I):
            return name
    return UNCLASSIFIED
