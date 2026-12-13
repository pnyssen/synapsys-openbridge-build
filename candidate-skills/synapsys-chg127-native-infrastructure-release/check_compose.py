#!/usr/bin/env python3
"""Isolation + resource lint for the specimen Compose template (v2, after D009 HOLD). Closed allowlist over the rendered file;
for the effective config, D007 must also lint `docker compose config` output with this same tool. Lint success != isolation:
actual egress/refusal and quota tests on the target remain required."""
import math, re, sys
import check_binding as CB
try:
    import yaml
except ImportError:
    sys.exit("PyYAML required")

SERVICE_ALLOWED = {"image","networks","cpus","mem_limit","memswap_limit","pids_limit","cap_drop","security_opt","volumes","environment","read_only","user","command","healthcheck","restart"}
NET_ALLOWED = {"internal"}
VOL_ALLOWED = set()          # named volumes: no driver, driver_opts, external, name
TOP_ALLOWED = {"name","services","networks","volumes","x-specimen"}
UNITS = {"b":1,"k":1024,"m":1024**2,"g":1024**3}
DEFAULT_CAPS = {"cpus": 1.0, "mem_gib": 1.5, "pids": 768}
ROLES = {"odoo-specimen", "db-specimen"}   # exact service identities; anything else is refused
NEEDS_MAIL_CRON = {"odoo-specimen"}

def mem_bytes(v):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([bkmg])?", str(v).lower().strip())
    return float(m.group(1)) * UNITS[m.group(2) or "b"] if m else None

def lint(doc, caps=None, expected=None):
    """expected = {"project": str, "images": {service: "sha256:<64hex>"}} from the FROZEN binding; without it identity is unverified (error)."""
    caps = caps or DEFAULT_CAPS; errs = []
    if not expected: errs.append("exact project and image identities not supplied (pass frozen binding values)")
    elif doc.get("name") != expected.get("project"): errs.append("project name differs from frozen binding")
    for k in doc:
        if k not in TOP_ALLOWED: errs.append(f"top-level key not allowed: {k}")
    n = str(doc.get("name", ""))
    if not n or "<" in n or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{5,62}", n): errs.append("project name unbound or invalid")
    nets = doc.get("networks") or {}
    if not nets: errs.append("no networks declared")
    for k, v in nets.items():
        v = v or {}
        if v.get("internal") is not True: errs.append(f"network {k}: must be internal:true")
        for x in v:
            if x not in NET_ALLOWED: errs.append(f"network {k}: key not allowed: {x} (external/driver/ipam denied)")
    vols = doc.get("volumes") or {}
    for k, v in vols.items():
        for x in (v or {}):
            errs.append(f"volume {k}: key not allowed: {x} (driver_opts/external/driver denied)")
    sp = doc.get("x-specimen") or {}
    q = sp.get("disk_quota_gib"); qm = sp.get("quota_enforced_by")
    if not CB.num(q, 0, CB.MAX["disk_gib"], True): errs.append("x-specimen.disk_quota_gib must be finite, > 0 and within the envelope")
    if qm not in CB.QUOTA_MECHANISMS: errs.append("x-specimen.quota_enforced_by must be a recognised bound mechanism (compose cannot enforce a disk quota)")
    for k in sp:
        if k not in ("disk_quota_gib", "quota_enforced_by"): errs.append(f"x-specimen key not allowed: {k}")
    tot_cpu = tot_mem = 0.0; tot_pids = 0
    svcs = doc.get("services") or {}
    if not svcs: errs.append("no services")
    if set(svcs) != ROLES: errs.append(f"services must be exactly {sorted(ROLES)}; got {sorted(svcs)}")
    for s, d in svcs.items():
        if expected and s in (expected.get("images") or {}):
            if not str(d.get("image", "")).endswith("@" + expected["images"][s]): errs.append(f"{s}: image differs from frozen binding digest")
        elif expected and s in ROLES: errs.append(f"{s}: no frozen image digest in binding")
        for k in d:
            if k not in SERVICE_ALLOWED: errs.append(f"{s}: key not allowed: {k}")
        if not re.search(r"@sha256:[0-9a-f]{64}$", str(d.get("image", ""))): errs.append(f"{s}: image not digest-pinned (placeholder or tag)")
        for ns in d.get("networks") or []:
            if ns not in nets: errs.append(f"{s}: undeclared network {ns}")
        if not d.get("networks"): errs.append(f"{s}: must join the internal network explicitly")
        c = d.get("cpus"); m = mem_bytes(d.get("mem_limit", "")); ms = mem_bytes(d.get("memswap_limit", ""))
        if not CB.num(c, 0, lo_open=True): errs.append(f"{s}: cpus must be finite and > 0")
        else: tot_cpu += c
        if not m or m <= 0: errs.append(f"{s}: mem_limit must be > 0")
        else: tot_mem += m
        if not ms or (m and ms != m): errs.append(f"{s}: memswap_limit must equal mem_limit (no swap)")
        p = d.get("pids_limit")
        if isinstance(p, bool) or not isinstance(p, int) or p <= 0: errs.append(f"{s}: pids_limit must be a positive integer")
        else: tot_pids += p
        if d.get("cap_drop") != ["ALL"]: errs.append(f"{s}: cap_drop must be [ALL]")
        if "no-new-privileges:true" not in (d.get("security_opt") or []): errs.append(f"{s}: no-new-privileges required")
        for v in d.get("volumes") or []:
            src = str(v).split(":")[0]
            if src not in vols: errs.append(f"{s}: volume {v} is not a declared named volume (bind/host mounts denied)")
        env = d.get("environment") or {}
        if isinstance(env, list): env = dict(e.split("=", 1) for e in env)
        if s in NEEDS_MAIL_CRON:
            if env.get("MAIL_DISABLED") != "1": errs.append(f"{s}: mail not disabled")
            if env.get("CRON_DISABLED") != "1": errs.append(f"{s}: cron not neutralised")
    if tot_pids > caps["pids"]: errs.append(f"aggregate pids {tot_pids} > cap {caps['pids']}")
    if tot_cpu > caps["cpus"] + 1e-9: errs.append(f"aggregate cpus {tot_cpu} > cap {caps['cpus']}")
    if tot_mem > caps["mem_gib"] * UNITS["g"] + 1: errs.append(f"aggregate mem {tot_mem/UNITS['g']:.2f} GiB > cap {caps['mem_gib']} GiB")
    return errs

if __name__ == "__main__":
    import json
    b = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None
    exp = None
    if b:
        f = b["fields"]; exp = {"project": (f["compose_project_name"].get("value")), "images": (f["image_digests"].get("value") or {})}
    e = lint(yaml.safe_load(open(sys.argv[1])), expected=exp)
    print("\n".join(e) or "OK (lint only; not proof of isolation)"); sys.exit(1 if e else 0)
