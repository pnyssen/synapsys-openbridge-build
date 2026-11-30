// Runs every registered SynapSys client action and main component the way the action manager would: construct with an env (no props),
// call setup(), await onWillStart. Prints one JSON report. Usage: node --import ./register.mjs run.mjs <static/src dir>
import path from "node:path";
import { pathToFileURL } from "node:url";
const src = process.argv[2];
const G = globalThis.__syn = globalThis.__syn || { reg: {}, hooks: [], rpcs: [], services: {} };
globalThis.window = { localStorage: { getItem: () => null, setItem: () => {} } };
globalThis.document = { querySelector: () => null, activeElement: null };
const lm = { mode: "enable", overrides: "", subscribe: () => () => {}, setMode() {}, setOverride() {} };
G.services = { action: { doAction() {}, currentController: { action: { type: "ir.actions.act_window", id: 7 } } }, synapsys_lens_mode: lm };
G.rpcReply = (route) => route === "/synapsys/arch/noun" ? { result: "OK", html: "<p>design</p>" } : "<p>page</p>";
const files = ["lens_mode.js", "home.js", "enable_panel.js", "master/master.js"];
const report = { loaded: [], actions: {}, main: {}, errors: [] };
for (const f of files) {
    try { await import(pathToFileURL(path.join(src, f)).href); report.loaded.push(f); }
    catch (e) { report.errors.push(["import " + f, String(e && e.message || e)]); }
}
async function mount(kind, key, C) {
    G.hooks = []; G.rpcs = [];
    try {
        const c = new C({ bus: {} });
        c.setup();
        for (const [h, f] of G.hooks) { if (h === "willStart") { await f(); } }
        if (typeof c.refresh === "function") { await c.refresh(); }
        report[kind][key] = { ok: true, rpcs: G.rpcs, html: c.state && c.state.html && c.state.html.__markup };
    } catch (e) {
        report[kind][key] = { ok: false, error: String(e && e.message || e) };
    }
}
for (const [k, C] of (G.reg.actions || new Map())) { await mount("actions", k, C); }
for (const [k, v] of (G.reg.main_components || new Map())) { await mount("main", k, v.Component); }
process.stdout.write(JSON.stringify(report));
