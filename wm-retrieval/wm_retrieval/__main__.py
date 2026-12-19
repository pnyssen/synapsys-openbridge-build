import sys, json, argparse
from . import events, measures, resolver
def main(argv=None):
    ap = argparse.ArgumentParser(prog="wm_retrieval")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report"); r.add_argument("log"); r.add_argument("--include-recorded", action="store_true")
    v = sub.add_parser("verify"); v.add_argument("result_json"); v.add_argument("--bytes", type=int); v.add_argument("--sha256")
    a = ap.parse_args(argv)
    if a.cmd == "report":
        g = ("OBSERVED", "RECORDED") if a.include_recorded else ("OBSERVED",)
        print(json.dumps(measures.compute(events.load(a.log), grades=g), indent=2))
    else:
        print(json.dumps(resolver.verify_mcp_result(json.load(open(a.result_json)), a.bytes, a.sha256), indent=2))
main()
