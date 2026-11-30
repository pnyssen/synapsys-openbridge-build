import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { Component, onWillStart, onWillDestroy, proxy, markup, useProps } from "@odoo/owl";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { useService } from "@web/core/utils/hooks";

export class SynapsysHome extends Component {
    static template = "synapsys.Home";
    setup() {
        this.state = proxy({ html: "" });
        onWillStart(async () => {
            this.state.html = markup(await rpc("/synapsys/home/data", {}));
        });
    }
}
registry.category("actions").add("synapsys_home", SynapsysHome);

export class SynapsysArchitectureMap extends Component {
    static template = "synapsys.ArchMap";
    setup() {
        this.state = proxy({ html: "" });
        this.lm = useService("synapsys_lens_mode");
        this.cur = { id: null, trail: "" };
        const off = this.lm.subscribe(() => this.load(this.cur.id, this.cur.trail));
        onWillDestroy(off);
        onWillStart(async () => {
            await this.load(null, "");
        });
    }
    async load(objectId, trail) {
        this.cur = { id: objectId, trail: trail };
        this.state.html = markup(await rpc("/synapsys/architecture/map/object", {
            object_id: objectId, trail: trail, mode: this.lm.mode, ov: this.lm.overrides }));
    }
    onClick(ev) {
        const ov = ev.target.closest("[data-ovel]");
        if (ov) {
            ev.preventDefault();
            this.lm.setOverride(ov.dataset.ovel, ov.dataset.ovmode);
            return;
        }
        const a = ev.target.closest("[data-obj]");
        if (!a) {
            return;
        }
        ev.preventDefault();
        this.load(a.dataset.obj, a.dataset.trail || "");
    }
    setMode(m) {
        this.lm.setMode(m);
    }
}
registry.category("actions").add("synapsys_architecture_map", SynapsysArchitectureMap);

export class SynapsysLenses extends Component {
    static template = "synapsys.Lenses";
    setup() {
        this.state = proxy({ html: "" });
        this.lm = useService("synapsys_lens_mode");
        this.cur = { level: 1, group: "", sec: "", scaffold: false };
        const off = this.lm.subscribe(() => this.load(this.cur.level, this.cur.group, this.cur.sec, this.cur.scaffold));
        onWillDestroy(off);
        onWillStart(async () => {
            await this.load(1, "", "");
        });
    }
    async load(level, group, sec, scaffold = false) {
        this.cur = { level: level, group: group, sec: sec, scaffold: scaffold };
        if (scaffold) {
            this.state.html = markup(await rpc("/synapsys/scaffold/view", { depth: this.lm.mode }));
            return;
        }
        this.state.html = markup(await rpc("/synapsys/lenses/data", {
            level: level, group: group, sec: sec, mode: this.lm.mode, ov: this.lm.overrides }));
    }
    setMode(m) {
        this.lm.setMode(m);
    }
    onClick(ev) {
        const ov = ev.target.closest("[data-ovel]");
        if (ov) {
            ev.preventDefault();
            this.lm.setOverride(ov.dataset.ovel, ov.dataset.ovmode);
            return;
        }
        const sc = ev.target.closest("[data-scaffold]");
        if (sc) {
            ev.preventDefault();
            this.load(1, "", "", true);
            return;
        }
        const a = ev.target.closest("[data-lv]");
        if (!a) {
            return;
        }
        ev.preventDefault();
        this.load(parseInt(a.dataset.lv, 10), a.dataset.g || "", a.dataset.s || "");
    }
}
registry.category("actions").add("synapsys_lenses", SynapsysLenses);

// Form / Flow / Evolve stage page (2026-11-30): one server-rendered page per stage; the small Detail tab at the top right is the shared lens mode.
export class SynapsysStage extends Component {
    static template = "synapsys.Stage";
    props = useProps({ ...standardActionServiceProps });
    setup() {
        this.state = proxy({ html: "" });
        this.lm = useService("synapsys_lens_mode");
        this.action = useService("action");
        // No component props: on live V20 they are undefined in setup (2026-11-30 15:15Z), and no live-proven SynapSys component reads
        // them. Each tag registers its own subclass with the stage and view fixed on the class.
        this.view = this.constructor.synapsysView === "architecture" ? "architecture" : "operate";
        this.stage = ["form", "flow", "evolve"].includes(this.constructor.synapsysStage) ? this.constructor.synapsysStage : "form";
        const off = this.lm.subscribe(() => this.load());
        onWillDestroy(off);
        onWillStart(async () => {
            await this.load();
        });
    }
    rootEl() {
        // No Owl ref hook here: the Owl shipped with live V20 does not export one (live Release 1 error, 2026-11-30 15:04Z).
        return document.querySelector(".o_action[data-synapsys-stage='" + this.stage + "'][data-synapsys-view='" + this.view + "']");
    }
    async load() {
        const el = this.rootEl();
        const hadFocus = !!(el && document.activeElement && el.contains(document.activeElement) && document.activeElement.closest("[data-control='detail']"));
        this.state.html = markup(await rpc("/synapsys/stage/page", { stage: this.stage, depth: this.lm.mode, view: this.view }));
        if (hadFocus) {
            // Keyboard users keep their place: focus returns to the pressed tab once the page is redrawn.
            setTimeout(() => {
                const r = this.rootEl();
                const b = r && r.querySelector("[data-control='detail'] [aria-pressed='true']");
                if (b) {
                    b.focus();
                }
            });
        }
    }
    onClick(ev) {
        const t = ev.target && ev.target.closest ? ev.target : null;
        const b = t ? t.closest("[data-control='detail'] [data-mode]") : null;
        if (b) {
            this.lm.setMode(b.dataset.mode);
            return;
        }
        const a = t ? t.closest("a[data-xmlid]") : null;
        if (a && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey && ev.button === 0) {
            // Open the operating screen inside the client (breadcrumbs kept); a modified click still opens the href in a new tab.
            ev.preventDefault();
            this.action.doAction(a.dataset.xmlid);
        }
    }
}
// synapsys_stage_<stage>: the operating page (records). synapsys_stage_def_<stage>: the stage's design, under Architecture (2026-11-30 15:04Z).
for (const st of ["form", "flow", "evolve"]) {
    registry.category("actions").add("synapsys_stage_" + st, class extends SynapsysStage {
        static synapsysStage = st;
        static synapsysView = "operate";
    });
    registry.category("actions").add("synapsys_stage_def_" + st, class extends SynapsysStage {
        static synapsysStage = st;
        static synapsysView = "architecture";
    });
}

// Architecture > noun: the noun's design only (definition, format, relationships), never its records (Phil, 2026-11-30 15:04Z).
// The screen id is fixed on the registered subclass (one tag per noun, no component props); the server checks that the noun's Architecture
// menu opens exactly the client action with this tag.
export class SynapsysArchNoun extends Component {
    static template = "synapsys.ArchNoun";
    setup() {
        this.state = proxy({ html: "" });
        this.lm = useService("synapsys_lens_mode");
        this.action = useService("action");
        this.screenId = typeof this.constructor.synapsysScreenId === "string" ? this.constructor.synapsysScreenId : "";
        const off = this.lm.subscribe(() => this.load());
        onWillDestroy(off);
        onWillStart(async () => {
            await this.load();
        });
    }
    async load() {
        let html = "";
        try {
            const res = await rpc("/synapsys/arch/noun", { screen_id: this.screenId, depth: this.lm.mode });
            if (res && res.result === "OK" && typeof res.html === "string") {
                html = res.html;
            }
        } catch (e) {
            html = "";
        }
        this.state.html = markup(html || "<p class='p-3 text-muted'>This design page is not available to you.</p>");
    }
    onClick(ev) {
        const t = ev.target && ev.target.closest ? ev.target : null;
        const b = t ? t.closest("[data-control='detail'] [data-mode]") : null;
        if (b) {
            this.lm.setMode(b.dataset.mode);
            return;
        }
        const a = t ? t.closest("a[data-xmlid]") : null;
        if (a && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey && ev.button === 0) {
            ev.preventDefault();
            this.action.doAction(a.dataset.xmlid);
        }
    }
}
// The 27 noun screens and the register screens, in step with separation.DESIGN (pinned by test). Tag: synapsys_arch_noun_<noun>, e.g. synapsys_arch_noun_service.
export const ARCH_NOUN_SCREENS = [
    "SCR.ASSET.NOUN",
    "SCR.BENEFIT.NOUN",
    "SCR.CANONICAL.NOUN",
    "SCR.CAPABILITY.NOUN",
    "SCR.CHAIN.NOUN",
    "SCR.CHANGE.NOUN",
    "SCR.CONTEXT.NOUN",
    "SCR.DOMAIN.NOUN",
    "SCR.FRACTAL.NOUN",
    "SCR.INDUSTRY.NOUN",
    "SCR.MARKET.NOUN",
    "SCR.MESH_BENEFIT_ASSET_LINKS.MENU",
    "SCR.METHOD.NOUN",
    "SCR.OFFERING.NOUN",
    "SCR.OUTCOME.NOUN",
    "SCR.PARTNER.NOUN",
    "SCR.PATTERN.NOUN",
    "SCR.PORTFOLIO.NOUN",
    "SCR.PRODUCT.NOUN",
    "SCR.PROGRAMME.NOUN",
    "SCR.PROJECT.NOUN",
    "SCR.PURPOSE.NOUN",
    "SCR.SERVICE.NOUN",
    "SCR.SHAPE.NOUN",
    "SCR.SIGNAL.NOUN",
    "SCR.STRATEGY.NOUN",
    "SCR.WORK.NOUN",
    "SCR.WORKFLOW.NOUN",
];
for (const sid of ARCH_NOUN_SCREENS) {
    registry.category("actions").add("synapsys_arch_noun_" + sid.split(".")[1].toLowerCase(), class extends SynapsysArchNoun {
        static synapsysScreenId = sid;
    });
}
