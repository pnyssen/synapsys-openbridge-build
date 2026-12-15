# Additive scoped resolver adapted to the LIVE n8n_mcp.py helpers (source 82304e51...a813).
# Insert once, before the module's main/_configure_http_kwargs section. Adds one tool, one profile entry; changes nothing else.
# Reuses live _ss_webhook_auth_headers (exact path + profile-enabled checks), _request(send_api_key=False, redact_response=True), _secret_values.
_RESOLVER_PATH = 'synapsys-universal-service-execution-resolver-v2'
_RESOLVER_PROFILE = 'service_resolver_read'
_RESOLVER_BINDINGS_ENV = 'N8N_SERVICE_RESOLVER_READ_BINDINGS'
_SS_WEBHOOK_PROFILES = {**_SS_WEBHOOK_PROFILES, _RESOLVER_PROFILE: ("N8N_WEBHOOK_AUTH_SERVICE_RESOLVER_READ_", frozenset({_RESOLVER_PATH}))}


def _resolver_unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('RESOLVER_DUPLICATE_CONFIG_KEY')
        out[key] = value
    return out


def _resolver_read_body(binding_id):
    if not isinstance(binding_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', binding_id):
        raise ValueError('RESOLVER_BINDING_INVALID')
    try:
        raw = os.environ.get(_RESOLVER_BINDINGS_ENV, '')
        if not raw or len(raw) > 65536:
            raise ValueError()
        bindings = json.loads(raw, object_pairs_hook=_resolver_unique_object)
        if not isinstance(bindings, dict):
            raise ValueError()
        b = bindings[binding_id]
    except (ValueError, KeyError, TypeError):
        raise ValueError('RESOLVER_BINDING_UNAVAILABLE') from None
    required = {'service_code', 'context_id', 'expected_method_id', 'work_object_id', 'goal_anchor', 'critical_path_stage', 'expected_outcome', 'authority_reference'}
    if not isinstance(b, dict) or set(b) != required:
        raise ValueError('RESOLVER_BINDING_INVALID')
    for k in ('context_id', 'expected_method_id'):
        if type(b[k]) is not int or b[k] <= 0:
            raise ValueError('RESOLVER_BINDING_INVALID')
    for k in required - {'context_id', 'expected_method_id'}:
        if not isinstance(b[k], str) or not b[k].strip() or len(b[k]) > 2048 or any(c in b[k] for c in '\r\n\0'):
            raise ValueError('RESOLVER_BINDING_INVALID')
    return {**b, 'enforcement_class': 'E1', 'effect_class': 'read_only', 'evidence_ceiling': 'READ_ONLY_DIAGNOSTIC'}


@mcp.tool()
def resolve_service_diagnostic(binding_id: str) -> dict:
    """Resolve one server-registered read-only Service demand. No dispatch.

    Diagnostic only, never release authority. Requires the D007 exact release and
    the host-held service_resolver_read profile; this function grants neither.
    """
    body = _resolver_read_body(binding_id)
    if any(v in binding_id for v in _secret_values()):
        raise ValueError('RESOLVER_BINDING_INVALID')
    headers = _ss_webhook_auth_headers(_RESOLVER_PROFILE, _RESOLVER_PATH)
    result = _request('POST', f'/webhook/{_RESOLVER_PATH}', body, headers=headers, redact_response=True, send_api_key=False)
    if not isinstance(result, dict):
        raise ValueError('RESOLVER_RESULT_INVALID')
    if ('dispatch_permitted' in result and result['dispatch_permitted'] is not False) or ('diagnostic_only' in result and result['diagnostic_only'] is not True):
        raise ValueError('RESOLVER_RESULT_SCOPE_CONTRADICTION')
    service, gate = result.get('service'), result.get('context_gate')
    status = result.get('status')
    if not isinstance(service, dict) or service.get('code') != body['service_code'] or not isinstance(gate, dict):
        raise ValueError('RESOLVER_RESULT_IDENTITY_INVALID')
    if type(gate.get('context_id')) is not int or gate['context_id'] != body['context_id'] or not isinstance(gate.get('faults'), list):
        raise ValueError('RESOLVER_RESULT_CONTEXT_INVALID')
    # Response consistency (Codex D009 defect 2): the backend may only claim a read-only diagnostic whose state, hold reason and effect agree.
    if 'effect_class' in result and result['effect_class'] != 'read_only':
        raise ValueError('RESOLVER_RESULT_EFFECT_INVALID')
    if status == 'EXECUTION_PROFILE_RESOLVED':
        if result.get('next_state') != 'READY_FOR_COMMON_GATE' or result.get('hold_reason') is not None:
            raise ValueError('RESOLVER_RESULT_STATE_INCONSISTENT')
        if gate.get('faults') or gate.get('activation_status') != 'active' or gate.get('method_state') != 'BOUND' or type(gate.get('activation_id')) is not int or gate['activation_id'] <= 0 or type(gate.get('effective_method_id')) is not int or gate['effective_method_id'] != body['expected_method_id']:
            raise ValueError('RESOLVER_RESULT_BINDING_INVALID')
    elif status == 'SERVICE_CONTEXT_GATE_HOLD':
        if not gate['faults'] or result.get('next_state') != 'HELD' or not isinstance(result.get('hold_reason'), str) or not result['hold_reason'].strip():
            raise ValueError('RESOLVER_RESULT_HOLD_INVALID')
    else:
        raise ValueError('RESOLVER_RESULT_STATUS_INVALID')
    return {'diagnostic_only': True, 'dispatch_permitted': False, 'result': result}
