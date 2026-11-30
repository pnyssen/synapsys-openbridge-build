/** @odoo-module **/
// SynapSys: suppress the Odoo "Oops" dialog for errors thrown by scripts that a browser injects into
// every page (Brave/Firefox for iOS reader mode, Chrome for iOS), which Odoo cannot tell apart from its
// own code because WebKit attributes them to the page URL. Only errors naming those injected globals
// are suppressed; they are still written to the console. All other errors reach Odoo's handlers unchanged.
import { registry } from "@web/core/registry";
import { UncaughtClientError } from "@web/core/errors/error_service";

export const BROWSER_INJECTED = /window\.__firefox__|__firefox__\.|__gCrWeb|__braveSearch|webkit\.messageHandlers\.(reader|brave)/;

export function isBrowserInjectedError(error, originalError) {
    if (!(error instanceof UncaughtClientError)) {
        return false;
    }
    const text = `${originalError?.message || ""}\n${originalError?.stack || ""}`;
    return BROWSER_INJECTED.test(text);
}

function ignoreBrowserInjectedErrors(env, error, originalError) {
    if (isBrowserInjectedError(error, originalError)) {
        console.warn("SynapSys: ignored an error from a browser-injected script:", originalError?.message);
        return true;
    }
    return false;
}

registry.category("error_handlers").add("synapsys_ignore_browser_injected", ignoreBrowserInjectedErrors, { sequence: 1 });
