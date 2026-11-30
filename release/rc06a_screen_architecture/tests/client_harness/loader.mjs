// Node module hook: maps the Odoo / Owl bare imports to the stubs in stubs.mjs. Nothing else is resolved specially.
const STUB = new URL("./stubs.mjs", import.meta.url).href;
export async function resolve(spec, ctx, next) {
    if (spec === "@odoo/owl" || spec.startsWith("@web/")) {
        return { url: STUB + "?m=" + encodeURIComponent(spec), shortCircuit: true };
    }
    if (spec.startsWith("./") && !/\.m?js$/.test(spec)) {
        return next(spec + ".js", ctx);                      // Odoo resolves extensionless relative imports; Node does not
    }
    return next(spec, ctx);
}
