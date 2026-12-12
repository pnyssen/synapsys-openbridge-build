#!/usr/bin/env python3
"""Offline lint of the isolated Compose template against scope section B. Stdlib + PyYAML if present."""
import sys, re
try:
    import yaml
except ImportError:
    sys.exit("PyYAML required")

def lint(doc):
    errs = []
    if not doc.get("name") or "<" in str(doc.get("name")): errs.append("project name unbound")
    nets = doc.get("networks") or {}
    if not nets or not all((n or {}).get("internal") is True for n in nets.values()):
        errs.append("every network must be internal:true (no external traffic)")
    for s, d in (doc.get("services") or {}).items():
        if d.get("ports"): errs.append(f"{s}: published ports")
        if d.get("network_mode") in ("host",): errs.append(f"{s}: host network")
        if d.get("privileged"): errs.append(f"{s}: privileged")
        if not re.search(r"@sha256:[0-9a-f]{64}$", d.get("image", "")): errs.append(f"{s}: image not digest-pinned (placeholder or tag)")
        for k in ("cpus", "mem_limit", "memswap_limit"):
            if k not in d: errs.append(f"{s}: missing {k}")
        for v in d.get("volumes") or []:
            src = str(v).split(":")[0]
            if src.startswith(("/", ".", "~")) or "docker.sock" in str(v):
                errs.append(f"{s}: host/bind mount {v}")
            elif src not in (doc.get("volumes") or {}):
                errs.append(f"{s}: undeclared volume {src}")
        env = d.get("environment") or {}
        if isinstance(env, list): env = dict(e.split("=", 1) for e in env)
        if env.get("MAIL_DISABLED") != "1" and "db" not in s: errs.append(f"{s}: mail not disabled")
        if env.get("CRON_DISABLED") != "1" and "db" not in s: errs.append(f"{s}: cron not neutralised")
    return errs

if __name__ == "__main__":
    e = lint(yaml.safe_load(open(sys.argv[1])))
    print("\n".join(e) or "OK"); sys.exit(1 if e else 0)
