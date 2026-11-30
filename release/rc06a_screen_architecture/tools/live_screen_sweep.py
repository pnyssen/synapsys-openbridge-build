"""Per-screen headless sweep of the SynapSys V20 menus, for the release lane to run on SCRATCH (never on live without a D007 release).

Original failures this exists to catch (2026-11-30): "useRef is not a function" (Canonical, Portfolio, 15:04Z) and
"this.props.action undefined" (Flow > Services, 15:15Z). Both were client errors raised while a screen opened; neither showed in offline tests.

What it does, read-only: signs in once, then for every SynapSys menu that opens an action (built from the addon's own view XML, not a hand list)
it opens /odoo/action-<xmlid>, waits for the action to settle, and records:
  - every uncaught page error and console error, and any Odoo error dialog ("Oops" / o_error_dialog);
  - a per-kind content check:
      design   (Architecture > noun)        design page present, no "Records" section, no record list, not the "not available" fallback
      stagedef (Architecture > X definition) stage page with view=architecture and a definition slot, and no record links
      stage    (Form / Flow / Evolve page)   stage page with view=operate and no definition / readings / sources slot
      records  (operating window action)     a list / kanban / form view and NO design panel over it
      lens     (Navigator OBA / UIQ / KDA)   a list view with the lens filter facet on
      other                                  opens with no error
It clicks nothing, writes nothing and creates nothing. Credentials come from the environment and are never printed or written.

  python tools/live_screen_sweep.py --plan                      # offline: print the screen plan as JSON (no browser, no network)
  SWEEP_URL=https://scratch... SWEEP_DB=... SWEEP_LOGIN=... SWEEP_PASSWORD=... python tools/live_screen_sweep.py --out sweep.json
  SWEEP_URL=... SWEEP_SESSION_ID=<session cookie minted for the run> python tools/live_screen_sweep.py --out sweep.json   # no password
Exit code 0 only if every screen passes. Needs Playwright with Chromium."""
import argparse, json, os, sys, time
import xml.etree.ElementTree as ET

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
VIEWS = os.path.join(ROOT, "addon", "synapsys", "views")
FILES = ("synapsys_views.xml", "synapsys_screens.xml", "synapsys_menus.xml", "synapsys_enable_peers.xml")   # manifest load order
NAV_LENSES = {"action_nav_oba": "Value (OBA)", "action_nav_uiq": "Prioritisation (UIQ)", "action_nav_kda": "Approvals (KDA)"}   # facet on


def _load():
    menus, recs = {}, {}
    for f in FILES:
        r = ET.parse(os.path.join(VIEWS, f)).getroot()
        for m in r.iter("menuitem"):
            menus[m.get("id")] = {"name": m.get("name"), "parent": m.get("parent"), "seq": int(m.get("sequence", "10")), "action": m.get("action")}
        for x in r.iter("record"):
            model, flds = recs.get(x.get("id"), (x.get("model"), {}))
            for fl in x.findall("field"):
                flds[fl.get("name")] = fl.get("ref") or fl.get("eval") or (fl.text or "")
            recs[x.get("id")] = (model, flds)
    return menus, recs


def _path(menus, k):
    out = []
    while k:
        out.append(menus[k]["name"] if k in menus else k)
        k = menus.get(k, {}).get("parent")
    return " > ".join(reversed(out))


def plan():
    menus, recs = _load()
    under, todo = set(), ["menu_root"]
    while todo:
        k = todo.pop(); under.add(k); todo += [c for c, v in menus.items() if v["parent"] == k]
    out = []
    for k in sorted(under):
        a = menus.get(k, {}).get("action")
        if not a:
            continue
        xid = a if "." in a else "synapsys." + a
        model, f = recs.get(a.split(".", 1)[-1], (None, {})) if xid.startswith("synapsys.") else (None, {})
        tag = f.get("tag", "")
        if model == "ir.actions.client" and tag.startswith("synapsys_arch_noun_"):
            kind = "design"
        elif model == "ir.actions.client" and tag.startswith("synapsys_stage_def_"):
            kind = "stagedef"
        elif model == "ir.actions.client" and tag.startswith("synapsys_stage_"):
            kind = "stage"
        elif a in NAV_LENSES:
            kind = "lens"
        elif model == "ir.actions.act_window" and (a.startswith("action_op_") or not _path(menus, k).startswith("SynapSys > Architecture")):
            kind = "records"
        else:
            kind = "other"
        out.append({"menu": "synapsys." + k, "path": _path(menus, k), "action": xid, "kind": kind, "tag": tag, "facet": NAV_LENSES.get(a, "")})
    return sorted(out, key=lambda s: s["path"])


CHECK_JS = r"""(arg) => {
  const kind = arg.kind;
  const q = (s) => document.querySelector(s);
  const err = q('.o_error_dialog, .o_dialog .modal-title');
  const dlg = err ? (err.closest('.modal') || err).innerText.slice(0, 300) : '';
  if (dlg && /oops|error|traceback/i.test(dlg)) return {ok: false, why: 'error dialog: ' + dlg};
  const has = (s) => !!q(s);
  const views = '.o_list_view, .o_kanban_view, .o_form_view, .o_pivot_view, .o_graph_view';
  if (kind === 'design') {
    const d = q('[data-synapsys-arch-noun]');
    if (!d) return {ok: false, why: 'no design page'};
    if (/not available to you/.test(d.innerText)) return {ok: false, why: 'design page refused (fallback text)'};
    if (d.querySelector('[data-slot="records"]') || has(views)) return {ok: false, why: 'records shown on the design page'};
    return {ok: d.innerText.trim().length > 40, why: 'design page text length ' + d.innerText.trim().length};
  }
  if (kind === 'stagedef' || kind === 'stage') {
    const v = kind === 'stage' ? 'operate' : 'architecture';
    const p = q('[data-page="stage"][data-view="' + v + '"]');
    if (!p) return {ok: false, why: 'no stage page with view=' + v};
    const design = p.querySelector('[data-slot="definition"], [data-slot="readings"], [data-slot="sources"]');
    if (kind === 'stage' && design) return {ok: false, why: 'design content on the operating page'};
    if (kind === 'stagedef' && !p.querySelector('[data-slot="definition"]')) return {ok: false, why: 'no definition on the design page'};
    if (kind === 'stagedef' && p.querySelector('a[data-xmlid]')) return {ok: false, why: 'record links on the design page'};
    return {ok: true, why: ''};
  }
  if (kind === 'records' || kind === 'lens') {
    if (!has(views)) return {ok: false, why: 'no record view'};
    if (has('.syn-enable-panel')) return {ok: false, why: 'design panel shown over operating records'};
    if (kind === 'lens') {
      const facets = [...document.querySelectorAll('.o_searchview_facet')].map((e) => e.innerText).join(' | ');
      return {ok: !!arg.facet && facets.includes(arg.facet), why: 'want facet ' + arg.facet + '; facets: ' + facets};
    }
    return {ok: true, why: ''};
  }
  return {ok: has('.o_action_manager .o_action, .o_action_manager > *'), why: ''};
}"""


def sweep(screens, out_path, settle_ms):
    from playwright.sync_api import sync_playwright
    url, db = os.environ["SWEEP_URL"].rstrip("/"), os.environ.get("SWEEP_DB", "")
    results = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})
        errs = []
        page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)[:300]))
        page.on("console", lambda m: errs.append("console: " + m.text[:300]) if m.type == "error" else None)
        sid = os.environ.get("SWEEP_SESSION_ID", "")
        if sid:                                                   # a session minted for this run (approved by the Steward); never printed
            page.context.add_cookies([{"name": "session_id", "value": sid, "url": url}])
            page.goto(url + "/odoo", wait_until="networkidle", timeout=60000)
            if "/web/login" in page.url:
                raise SystemExit("SWEEP_SESSION_ID was not accepted (redirected to login)")
        else:
            page.goto(url + "/web/login" + ("?db=" + db if db else ""))
            page.fill("input[name=login]", os.environ["SWEEP_LOGIN"]); page.fill("input[name=password]", os.environ["SWEEP_PASSWORD"])
            page.click("button[type=submit]"); page.wait_for_url("**/odoo**", timeout=60000)
        for s in screens:
            errs.clear()
            t0 = time.time()
            try:
                page.goto(url + "/odoo/action-" + s["action"], wait_until="networkidle", timeout=60000)
                page.wait_for_timeout(settle_ms)
                chk = page.evaluate(CHECK_JS, {"kind": s["kind"], "facet": s["facet"]})
            except Exception as e:                                # a timeout or navigation failure is a fail, never a skip
                chk = {"ok": False, "why": "navigation: " + str(e)[:200]}
            bad = [e for e in errs if "favicon" not in e]
            results.append(dict(s, ok=bool(chk["ok"]) and not bad, check=chk["why"], errors=bad, ms=int((time.time() - t0) * 1000)))
            print(("PASS " if results[-1]["ok"] else "FAIL ") + s["path"] + ("" if results[-1]["ok"] else "  " + (chk["why"] or "; ".join(bad))[:200]))
        b.close()
    summary = {"screens": len(results), "passed": sum(r["ok"] for r in results), "failed": [r["path"] for r in results if not r["ok"]],
               "by_kind": {k: sum(1 for r in results if r["kind"] == k) for k in sorted({r["kind"] for r in results})}, "results": results}
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=1)
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true", help="print the screen plan only (offline)")
    ap.add_argument("--out", help="write the JSON result here")
    ap.add_argument("--only", help="run only screens whose path contains this text")
    ap.add_argument("--settle-ms", type=int, default=1500)
    a = ap.parse_args(argv)
    screens = plan()
    if a.only:
        screens = [s for s in screens if a.only.lower() in s["path"].lower()]
    if a.plan:
        print(json.dumps(screens, indent=1)); return 0
    s = sweep(screens, a.out, a.settle_ms)
    print("%d/%d screens pass" % (s["passed"], s["screens"]))
    return 0 if not s["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
