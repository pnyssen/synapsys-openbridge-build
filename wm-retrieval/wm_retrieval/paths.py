"""Path resolution. Root-relative form proven by D007 at 2026-12-19T11:21Z."""
ROOT_PREFIX = "SynapSys-Control/11_WORKING_MEMORY/"
REFUSED_EXT = (".zip", ".tgz")  # refused by the Microsoft read_resource route (2026-12-19)

def to_relative(path: str) -> str:
    p = path.strip().replace("\\", "/").lstrip("/")
    while p.startswith(ROOT_PREFIX):
        p = p[len(ROOT_PREFIX):]
    return p

def to_prefixed(path: str) -> str:
    return ROOT_PREFIX + to_relative(path)

def split(path: str):
    rel = to_relative(path)
    parent, _, name = rel.rpartition("/")
    return parent, name

def ms_route_refuses(path: str) -> bool:
    name = split(path)[1].lower()
    return name.endswith(REFUSED_EXT) or "." not in name

def candidates(path: str):
    """Ordered (route, path) attempts. Relative form first (proven), prefixed second."""
    rel, pre = to_relative(path), to_prefixed(path)
    out = [("sp_v2.read_bytes", rel), ("sp_v2.read_bytes", pre)]
    if not ms_route_refuses(path):
        out.append(("ms.read_resource", rel))
    return out
