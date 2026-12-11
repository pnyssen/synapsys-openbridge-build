# SC-09 V5 isolated installation and rollback

The two versioned JSON files contain the exported node parameters, JavaScript, connections and settings. Both are inactive and omit credential references, runtime state and pinned data. The resolver was active at source. These files are rollback candidates for the isolated installation.

| Workflow | Source version | Install candidate | Restore |
|---|---|---|---|
| invocation-canary | v7, 6593c323-3fa5-4e66-a2ee-fb239826a71c | canary-candidate.json | canary-v7.json |
| Universal Service Execution Resolver | v28, b7a4f171-0408-489a-9fba-1ef70040cbfe | resolver-candidate.json | resolver-v28.json |

Run from this directory with Python 3, Node.js 24 and a disposable n8n 2.13.4 installation.

    python build.py
    SC09_N8N=/absolute/path/to/n8n python runtime_fixture.py

The harness starts a fresh loopback n8n instance and SQLite database. It imports the original pair, the candidate pair, then the rollback pair. Each phase runs through n8n's test webhook listener. The fixture substitutes an ephemeral Ed25519 keypair, a synthetic resolver header, and loopback Graph and Odoo responses. Explicit empty pin data is required for the test listener in this runtime. No workflow is activated. Rollback checks the re-exported nodes, connections, settings and inactive flag against the initial imported pair, then executes both restored workflows. The fixture does not restore claim storage by deleting real claims.

The canary retains the exported verifier's Ed25519 and caller / Work Object / workflow / action entitlement checks. Its subsequent claim is scoped to the verified read-only invocation. Its successful response retains the verified identity. The resolver uses its own webhook credential and lacks an established per-route principal grant in the inspected sources. Its candidate refuses route admission even when all fixture capability checks pass. The recovered canary grant has no resolver scope.

Production installation is held. The target resolver needs an authoritative route-specific principal grant. Credential references and runtime state would require separate authorised preservation for a live rollback. Graph audience, effective permissions, conflict behaviour and content redirection require provider evidence. The local transport fixture supplies these responses and exercises n8n's handling of them.
