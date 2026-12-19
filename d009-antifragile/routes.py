"""Additional authorised evidence routes. None weakens authentication: a carrier with no credential is
'unavailable', never anonymous. Every route returns bytes only; identity is enforced by Transport."""
import base64, json, os, subprocess
from evidence_transport import Route, RouteError, _r

def sp_exact_bytes(read_fn):
    """Working Memory exact-byte retrieval. read_fn(wm_path) -> dict shaped like sp_read_bytes
    ({bytes, sha256, content_base64}). In a Claude session read_fn wraps the sp_read_bytes MCP call."""
    def fetch(pin):
        if not pin.wm_path: raise RouteError("no wm_path for pin","missing")
        try: resp = read_fn(pin.wm_path)
        except RouteError: raise
        except Exception as e: raise RouteError(str(e), "connector")
        try:
            b = base64.b64decode(resp["content_base64"], validate=True)
        except Exception as e: raise RouteError("bad base64 in response","integrity")
        if len(b) != resp.get("bytes"): raise RouteError("response self-inconsistent: bytes","integrity")
        return b
    return Route("wm_exact_bytes", fetch, weight=0)

def sp_response_dir(directory):
    """read_fn that reads sp_read_bytes responses dropped as <dir>/<basename>.sp.json (file-drop carrier)."""
    def rd(wm_path):
        p = os.path.join(directory, os.path.basename(wm_path)+".sp.json")
        if not os.path.exists(p): raise RouteError("no response dropped for "+wm_path, "missing")
        return json.loads(_r(p))
    return rd

def carrier(cmd_argv, token_env, name="authenticated_carrier", timeout=120):
    """Existing authenticated carrier as an external command: argv with {path} {name} {ref} placeholders.
    Unavailable (skipped) unless the credential env var is present; the credential is passed through env only."""
    def avail(): return bool(os.environ.get(token_env))
    def fetch(pin):
        argv = [a.format(path=pin.path or pin.wm_path, name=pin.name, ref=pin.ref) for a in cmd_argv]
        r = subprocess.run(argv, capture_output=True, timeout=timeout, env=dict(os.environ))
        if r.returncode: raise RouteError(r.stderr.decode(errors="replace")[:200], "connector")
        return r.stdout
    return Route(name, fetch, available=avail, weight=2)
