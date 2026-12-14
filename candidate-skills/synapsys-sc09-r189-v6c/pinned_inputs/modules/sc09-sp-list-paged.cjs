'use strict';
// SC09 v7 delta 2: bounded, fail-closed pagination for SharePoint file listings (replaces the "refuse anything paged" stop).
// getPage(url) -> {status, text}. Follows @odata.nextLink / odata.nextLink / d.__next, same origin only, bounded pages and names.
async function listAllPages(getPage, opts) {
  const o = opts || {}; const maxPages = Number.isInteger(o.maxPages) ? o.maxPages : 20, maxNames = Number.isInteger(o.maxNames) ? o.maxNames : 20000;
  if (typeof o.firstUrl !== 'string' || !o.firstUrl) throw new Error('IO_LIST_NO_URL');
  const origin = new URL(o.firstUrl).origin; const names = []; const seen = new Set(); const visited = new Set(); let url = o.firstUrl, pages = 0;
  while (url) {
    if (visited.has(url)) throw new Error('IO_LIST_LOOP'); visited.add(url);
    if (++pages > maxPages) throw new Error('IO_LIST_PAGE_LIMIT');
    const r = await getPage(url); if (!r || r.status !== 200) throw new Error('IO_LIST_' + (r && r.status));
    let page; try { page = JSON.parse(r.text); } catch { throw new Error('IO_LIST_INVALID'); }
    const arr = page && Array.isArray(page.value) ? page.value : page && page.d && Array.isArray(page.d.results) ? page.d.results : null;
    if (!arr) throw new Error('IO_LIST_INVALID');
    for (const f of arr) { const n = f && f.Name; if (typeof n !== 'string' || !n || seen.has(n)) throw new Error('IO_LIST_INVALID'); seen.add(n); names.push(n); if (names.length > maxNames) throw new Error('IO_LIST_TOO_LARGE'); }
    const nx = page['@odata.nextLink'] !== undefined ? page['@odata.nextLink'] : page['odata.nextLink'] !== undefined ? page['odata.nextLink'] : page.d && page.d.__next !== undefined ? page.d.__next : null;
    if (nx === null) { url = null; } else {
      if (typeof nx !== 'string' || !nx) throw new Error('IO_LIST_INVALID');
      let u; try { u = new URL(nx, url); } catch { throw new Error('IO_LIST_INVALID'); }
      if (u.origin !== origin) throw new Error('IO_LIST_NEXT_ORIGIN'); url = u.href;
    }
  }
  return names;
}
module.exports = { listAllPages };
