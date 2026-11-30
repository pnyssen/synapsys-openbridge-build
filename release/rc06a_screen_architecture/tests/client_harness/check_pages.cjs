// Evaluates the sweep's in-page check (passed as a function source) against a list of {html, kind} cases in real Chromium. Reads JSON on stdin.
const { chromium } = require("playwright");
(async () => {
    const inp = JSON.parse(require("fs").readFileSync(0, "utf8"));
    const b = await chromium.launch(); const page = await b.newPage(); const out = [];
    for (const c of inp.cases) {
        await page.setContent("<html><body><div class='o_action_manager'>" + c.html + "</div></body></html>");
        out.push(await page.evaluate(`(${inp.fn})(${JSON.stringify(c.kind)})`));
    }
    await b.close(); process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e)); process.exit(2); });
