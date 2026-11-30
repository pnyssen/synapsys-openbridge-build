// Stub Odoo 20 / Owl surface, deliberately as strict as live V20 (2026-11-30):
//  - Component has NO props: reading this.props throws (live: "this.props.action" undefined, 15:15Z).
//  - Owl exports only the live-proven names; useRef is NOT exported (live: "useRef is not a function", 15:04Z).
// An import of any other Owl name fails at link time, exactly as a missing export would on live.
const G = globalThis.__syn = globalThis.__syn || { reg: {}, hooks: [], rpcs: [], services: {} };
export class Component {
    constructor(env) { this.env = env; }
    get props() { throw new Error("this.props read in setup (undefined on live V20)"); }
}
export function onWillStart(f) { G.hooks.push(["willStart", f]); }
export function onWillDestroy(f) { G.hooks.push(["willDestroy", f]); }
export function proxy(o) { return o; }
export function markup(s) { return { __markup: String(s) }; }
export const registry = {
    category(name) {
        const c = (G.reg[name] = G.reg[name] || new Map());
        return { add(k, v) { if (c.has(k)) { throw new Error("duplicate registry key " + name + "/" + k); } c.set(k, v); return this; },
                 get(k) { return c.get(k); }, getAll() { return [...c.values()]; } };
    },
};
export async function rpc(route, params) { G.rpcs.push([route, params]); return G.rpcReply ? G.rpcReply(route, params) : "<p>ok</p>"; }
export function useService(name) {
    if (!(name in G.services)) { throw new Error("unknown service " + name); }
    return G.services[name];
}
export function useBus() {}
export function patch() {}
export class Dropdown {}
export class UncaughtClientError extends Error {}
