/* Build the first screen of /app/ on the build machine (server-built start, 26 Nov 2026).
   It runs the real app code in jsdom for each common entry URL (paid ads: no filter, kind, area),
   keeps the header, the filters and the first cards, and writes them to a JSON map.
   The page shows that markup at once; the app then starts and draws the same screen with all places.
   Usage: node prerender_app.cjs <full-app.html> <variants.json> <stats.json> <out.json> */
const fs = require('fs'), path = require('path');
const { JSDOM, VirtualConsole } = require(path.join(__dirname, '../tests/node_modules/jsdom'));
const [, , docPath, variantsPath, statsPath, outPath] = process.argv;
const doc = fs.readFileSync(docPath, 'utf8');
const variants = JSON.parse(fs.readFileSync(variantsPath, 'utf8'));
let stats = {};
try { stats = JSON.parse(fs.readFileSync(statsPath, 'utf8')); } catch (e) {}
const source = [...doc.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).find(s => s.includes('const DATA ='));
if (!source) throw new Error('app script not found');
const KEEP = 4; // cards kept per entry: the first screen on a phone shows one or two
const tick = async () => { for (let i = 0; i < 8; i++) await new Promise(r => setImmediate(r)); await new Promise(r => setTimeout(r, 20)); };

async function render(search) {
  const dom = new JSDOM(doc.replace(/<script[\s\S]*?<\/script>/g, ''), { url: 'https://hiflatmate.com/app/' + search, runScripts: 'outside-only', pretendToBeVisual: true, virtualConsole: new VirtualConsole() });
  const w = dom.window;
  w.ResizeObserver = class { observe() {} };
  w.IntersectionObserver = class { observe() {} disconnect() {} };
  w.scrollTo = () => {};
  w.requestIdleCallback = () => 0;
  w.hfJourney = { scan() {} };
  w.fetch = async p => ({ ok: true, json: async () => p === '/api/me' ? { user: null, closed: [], saved: [] } : p === '/api/stats' ? stats : {} });
  w.eval(source);
  await tick();
  const app = w.document.getElementById('app');
  let n = 0;
  app.querySelectorAll('[data-listing-card]').forEach(c => { if (++n > KEEP) c.remove(); });
  app.querySelectorAll('.sentinel').forEach(e => e.remove());
  // only the first slide of each card is seen before the app starts; the app draws the rest
  app.querySelectorAll('[data-listing-card] .track').forEach(tr => { [...tr.children].slice(1).forEach(c => c.remove()); });
  app.querySelectorAll('section.alternative-results').forEach(s => { if (!s.querySelector('[data-listing-card]')) s.remove(); });
  app.querySelectorAll('[data-done]').forEach(e => e.removeAttribute('data-done'));
  const html = app.innerHTML;
  w.close();
  return { html, cards: Math.min(n, KEEP) };
}

(async () => {
  const out = {};
  for (const v of variants) {
    const r = await render(v.search);
    if (!r.cards) continue; // an empty entry gains nothing: the app draws it
    out[v.key] = r.html;
  }
  fs.writeFileSync(outPath, JSON.stringify(out));
  console.log('prerendered', Object.keys(out).length, 'entries');
})().catch(e => { console.error(e); process.exit(1); });
