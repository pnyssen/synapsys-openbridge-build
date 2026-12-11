"""Run standalone with SC09_N8N pointing at a disposable n8n 2.13.4 executable."""

import http.server
import json
import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path

from build import HERE, build, read

WO = "WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001"
SIGN = """
const c=require('crypto'),{privateKey,publicKey}=c.generateKeyPairSync('ed25519');
const now=Date.now(), payload='isolated SC09 test';
const record={caller:'lane-D007',expires_utc:new Date(now+850000).toISOString(),invocation_id:c.randomUUID(),issued_utc:new Date(now-1000).toISOString(),payload_sha256:c.createHash('sha256').update(payload).digest('hex'),scope:{action:'canary_read',workflow_id:'invocation-canary'},work_object:process.argv[1]};
function sign(r){return {payload,envelope:{record:r,sig_b64:c.sign(null,Buffer.from(JSON.stringify(r)),privateKey).toString('base64')}};}
const wrong={...record,caller:'fixture-unentitled'};
console.log(JSON.stringify({pem:publicKey.export({format:'pem',type:'spki'}),body:sign(record),denied:sign(wrong),fresh:sign({...record,invocation_id:c.randomUUID()})}));
"""


class Stub(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

    def do_PUT(self):
        claim = self.body()
        if self.server.claim:
            return self.reply(409, {"error": "conflict"})
        self.server.claim = claim
        self.reply(201, {"id": "item1", "name": claim["invocation_id"] + ".json"})

    def do_GET(self):
        assert self.path == "/items/item1/content"
        self.reply(
            200,
            {**self.server.claim, "attempt": "different"}
            if self.server.bad_readback
            else self.server.claim,
        )

    def do_POST(self):
        args = self.body()["params"]["args"]
        model = args[3]
        if model == "x_ss_work_object_register":
            row = {"x_work_object_code": WO, "x_context_id": [1, "Fixture"]}
        elif model == "x_service_catalogue":
            assert args[5][0][0][2] == "SC-09"
            row = {
                "id": 12,
                "x_service_code": "SC-09",
                "x_service_status": "active",
                "x_validation_status": "validated",
                "x_processability_state": "structured",
                "x_execution_input_contract": "fixture",
                "x_execution_outcome_schema": "fixture",
                "x_return_acceptance_schema": "fixture",
            }
        else:
            assert model == "x_ss_route_capability_registry"
            row = {
                "id": 3,
                "x_context_id": [1, "Fixture"],
                "x_target_system": "fixture",
                "x_operation_class": "read",
                "x_service_catalogue_id": [12, "SC-09"],
                "x_active": True,
                "x_route_state": "active",
                "x_definition_verification_state": "verified",
                "x_evidence_reference": "fixture",
                "x_stop_hold_boundary": "stop",
                "x_last_verified_at": "2026-01-01",
                "x_capability_summary": '[CAPABILITY_CONTRACT_V1]{"codes":[],"authority_ref":"fixture","evidence_ref":"fixture"}[/CAPABILITY_CONTRACT_V1]',
            }
        self.reply(200, {"result": [row]})


def fixture(w, origin, signed):
    w["pinData"] = {}
    for n in w["nodes"]:
        p = n["parameters"]
        if n["name"] == "Verify Invocation":
            p["jsCode"], count = re.subn(
                r'pubkeyPem: "-----BEGIN PUBLIC KEY-----.*?-----END PUBLIC KEY-----\\n"',
                lambda m: "pubkeyPem: " + json.dumps(signed["pem"]),
                p["jsCode"],
            )
            assert count == 1
        elif n["name"] == "Service Resolve Webhook":
            n["credentials"] = {
                "httpHeaderAuth": {
                    "id": "fixtureHeaderAuth",
                    "name": "Fixture Header Auth",
                }
            }
        elif n["type"] == "n8n-nodes-base.httpRequest":
            if "graph.microsoft.com" in p["url"]:
                p["url"] = re.sub(
                    r"https://graph.microsoft.com/v1.0/drives/[^/]+", origin, p["url"]
                )
                p.pop("authentication", None)
                p.pop("nodeCredentialType", None)
            else:
                p["url"] = origin + "/rpc"
                p["jsonBody"] = p["jsonBody"].replace(
                    "$env.ODOO_JSONRPC_KEY", "'fixture'"
                )
            assert p["url"].lstrip("=").startswith(origin + "/")
    return w


def main():
    import http.cookiejar
    import secrets
    import signal
    import socket
    import time
    import urllib.error
    import urllib.request
    from shutil import which

    cli = os.environ.get("SC09_N8N") or which("n8n")
    assert cli
    with (
        tempfile.TemporaryDirectory() as tmp,
        http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stub) as stub,
    ):
        stub.claim = None
        stub.bad_readback = False
        threading.Thread(target=stub.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{stub.server_port}"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        local = f"http://127.0.0.1:{port}"
        password = secrets.token_hex(15) + "Aa2"
        header = secrets.token_hex(24)
        env = {
            "HOME": tmp,
            "PATH": os.environ["PATH"],
            "N8N_USER_FOLDER": tmp,
            "N8N_LISTEN_ADDRESS": "127.0.0.1",
            "N8N_HOST": "127.0.0.1",
            "N8N_PORT": str(port),
            "N8N_SECURE_COOKIE": "false",
            "N8N_DIAGNOSTICS_ENABLED": "false",
            "N8N_VERSION_NOTIFICATIONS_ENABLED": "false",
            "N8N_TEMPLATES_ENABLED": "false",
            "NODE_FUNCTION_ALLOW_BUILTIN": "crypto",
            "N8N_PERSONALIZATION_ENABLED": "false",
        }

        def cmd(*args):
            r = subprocess.run(
                [cli, *args],
                check=False,
                env=env,
                capture_output=True,
                text=True,
                timeout=100,
            )
            if r.returncode:
                raise RuntimeError((r.stdout + r.stderr)[-1600:])

        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )

        def request(path, body=None, headers=None):
            req = urllib.request.Request(
                local + path,
                None if body is None else json.dumps(body).encode(),
                {"Content-Type": "application/json", **(headers or {})},
            )
            try:
                with opener.open(req, timeout=35) as res:
                    return res.status, json.loads(res.read() or "null")
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode()[:500]

        creds = Path(tmp) / "credential.json"
        creds.write_text(
            json.dumps(
                [
                    {
                        "id": "fixtureHeaderAuth",
                        "name": "Fixture Header Auth",
                        "type": "httpHeaderAuth",
                        "data": {"name": "X-Fixture", "value": header},
                    }
                ]
            )
        )
        cmd("import:credentials", "--input=" + str(creds))
        signed = json.loads(subprocess.check_output(["node", "-e", SIGN, WO]))
        snapshots = {}
        for phase in ("baseline", "candidate", "rollback"):
            pair = [
                fixture(
                    build(kind)
                    if phase == "candidate"
                    else read(HERE / (version + ".json")),
                    origin,
                    signed,
                )
                for kind, version in (
                    ("canary", "canary-v7"),
                    ("resolver", "resolver-v28"),
                )
            ]
            source = Path(tmp) / "pair.json"
            source.write_text(json.dumps(pair))
            cmd("import:workflow", "--input=" + str(source))
            for w in pair:
                out = Path(tmp) / "out.json"
                cmd("export:workflow", "--id=" + w["id"], "--output=" + str(out))
                saved = read(out)[0]
                snap = {
                    k: saved[k] for k in ("nodes", "connections", "settings", "active")
                }
                assert not saved["active"]
                if phase == "baseline":
                    snapshots[w["id"]] = snap
                if phase == "rollback":
                    assert snap == snapshots[w["id"]]
            with open(Path(tmp) / "server.log", "w+") as log:
                proc = subprocess.Popen(
                    [cli, "start"],
                    env=env,
                    stdout=log,
                    stderr=log,
                    start_new_session=True,
                )
                try:
                    for i in range(100):
                        try:
                            if request("/healthz/readiness")[0] == 200:
                                break
                        except OSError:
                            pass
                        time.sleep(0.3)
                    else:
                        raise RuntimeError("Local server failed readiness check")
                    if phase == "baseline":
                        status, data = request(
                            "/rest/owner/setup",
                            {
                                "email": "fixture@example.invalid",
                                "password": password,
                                "firstName": "Test",
                                "lastName": "Owner",
                            },
                        )
                        assert status == 200, (status, data)

                    def invoke(w, body, auth=None):
                        trigger = w["nodes"][0]
                        s, d = request(
                            "/rest/workflows/" + w["id"] + "/run",
                            {"triggerToStartFrom": {"name": trigger["name"]}},
                        )
                        assert s == 200 and d["data"].get("waitingForWebhook"), (s, d)
                        return request(
                            "/webhook-test/" + trigger["parameters"]["path"], body, auth
                        )

                    if phase == "candidate":
                        invalid = json.loads(json.dumps(signed["body"]))
                        invalid["envelope"]["sig_b64"] = "AAAA"
                        for body in (invalid, signed["denied"], {}):
                            s, d = invoke(pair[0], body)
                            assert stub.claim is None and s == 500, (s, d)
                        print(
                            "candidate malformed, invalid signature and signed unentitled caller: zero claims",
                            flush=True,
                        )
                    s, d = invoke(
                        pair[0],
                        signed["fresh"] if phase == "rollback" else signed["body"],
                    )
                    assert s == 200, (s, d)
                    if phase == "candidate":
                        assert (
                            d["verified"]
                            and d["identity"]["caller"] == "lane-D007"
                            and d["admitted"]
                            and stub.claim["invocation_id"]
                            == signed["body"]["envelope"]["record"]["invocation_id"]
                        )
                    elif phase == "rollback":
                        assert d["verified"] and not d.get("admitted"), d
                    else:
                        assert d["verified"], d
                    print(phase, "canary", d, flush=True)
                    if phase == "candidate":
                        s, d = invoke(pair[0], signed["body"])
                        assert s == 500, (s, d)
                        stub.claim = None
                        stub.bad_readback = True
                        s, d = invoke(pair[0], signed["fresh"])
                        assert (
                            s == 500
                            and stub.claim["invocation_id"]
                            == signed["fresh"]["envelope"]["record"]["invocation_id"]
                        ), (s, d)
                        stub.bad_readback = False
                        print(
                            "candidate conflict and mismatched readback: admission refused",
                            flush=True,
                        )
                    s, d = invoke(
                        pair[1],
                        {
                            "service_code": "SC-09",
                            "work_object_id": WO,
                            "target": "fixture",
                            "operation": "read",
                            "enforcement_class": "E0",
                        },
                        {"X-Fixture": header},
                    )
                    assert s == 200, (s, d)
                    if isinstance(d, list):
                        d = d[0]
                    assert (
                        d["service"]["code"] == "SC-09"
                        and d["capability_verified_route_count"] == 1
                    )
                    assert d["eligible_provider_count"] == (
                        0 if phase == "candidate" else 1
                    )
                    print(
                        phase,
                        "resolver eligible",
                        d["eligible_provider_count"],
                        flush=True,
                    )
                except Exception:
                    time.sleep(1)
                    log.flush()
                    log.seek(0)
                    print(log.read()[-2500:])
                    import sqlite3

                    db = sqlite3.connect(str(Path(tmp) / ".n8n" / "database.sqlite"))
                    for row in db.execute(
                        "SELECT data FROM execution_data ORDER BY executionId DESC LIMIT 1"
                    ):
                        details = json.loads(row[0])
                        print(
                            [
                                x[:350]
                                for x in details
                                if isinstance(x, str)
                                and any(
                                    t in x.lower()
                                    for t in (
                                        "error",
                                        "credential",
                                        "not found",
                                        "fail",
                                        "denied",
                                        "undefined",
                                    )
                                )
                            ][-20:],
                            flush=True,
                        )
                    raise
                finally:
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait(timeout=30)
        stub.shutdown()


if __name__ == "__main__":
    main()
