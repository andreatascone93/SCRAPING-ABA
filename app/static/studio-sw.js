// ABA Libreria · operaio dello Studio (service worker), servito come /sw.js.
// Serve a studiare anche quando il Mac non è raggiungibile, senza mai rallentare quando il Mac c'è:
//  - i file dell'app si prendono dalla copia, subito, e la copia si aggiorna in sottofondo;
//  - le pagine dello Studio dal Mac; dalla copia solo se il Mac non risponde;
//  - i PDF aperti nello Studio restano su questo dispositivo (gli ultimi MAX_PDF).
// Una risposta lenta del Mac non è mai trattata come "Mac spento": si aspetta. Gli appunti non passano di qui.
const STATICI = 'aba-statici-3', PAGINE = 'aba-pagine-3', PDF = 'aba-pdf-1';
const MAX_PDF = 60;
const BASE = ['/static/pdfjs/pdf.min.js', '/static/pdfjs/pdf.worker.min.js'];

self.addEventListener('install', e => {
  e.waitUntil((async () => {
    const c = await caches.open(STATICI);
    await Promise.all(BASE.map(u => fetch(u).then(r => (buona(r) ? c.put(u, r) : null)).catch(() => null)));
    const p = await caches.open(PAGINE);                  // lo scaffale, per ritrovarlo anche senza rete
    try {
      const r = await fetch('/studio', { credentials: 'same-origin' });
      if (buona(r)) {
        await p.put('/studio', r.clone());
        // e i file che lo scaffale usa (stili, app.js…), con la loro versione: senza rete deve funzionare uguale
        const usati = [...new Set([...(await r.text()).matchAll(/(?:href|src)="(\/static\/[^"]+)"/g)].map(m => m[1]))];
        await Promise.all(usati.map(u => fetch(u).then(x => (buona(x) ? c.put(u, x) : null)).catch(() => null)));
      }
    } catch (x) { /* senza rete: ci riprovo alla prossima installazione */ }
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', e => {
  e.waitUntil((async () => {
    const tieni = new Set([STATICI, PAGINE, PDF]);
    for (const k of await caches.keys()) if (k.startsWith('aba-') && !tieni.has(k)) await caches.delete(k);
    await self.clients.claim();
  })());
});

const buona = r => r && r.ok && r.type === 'basic' && !r.redirected;

// File dell'app: subito dalla copia, e in sottofondo si chiede al Mac se sono cambiati (costa poco: il Mac
// risponde "uguale" grazie all'ETag). Senza copia si aspetta il Mac, per quanto ci metta.
async function statico(e, url) {
  const c = await caches.open(STATICI);
  const chiave = url.pathname + url.search;
  const v = await c.match(chiave);
  const rete = fetch(e.request).then(async r => {
    if (buona(r)) {
      await c.put(chiave, r.clone());
      for (const k of await c.keys()) { const ku = new URL(k.url); if (ku.pathname === url.pathname && ku.pathname + ku.search !== chiave) await c.delete(k); }
    }
    return r;
  });
  if (v) { e.waitUntil(rete.catch(() => null)); return v; }
  try { return await rete; }
  catch (err) { return (await c.match(url.pathname, { ignoreSearch: true })) || Response.error(); }   // un'altra versione è meglio di niente
}

// Pagine dello Studio: dal Mac. Se c'è una copia e il Mac tarda più di 8 s, la copia; senza copia si aspetta.
async function navigazione(e, url) {
  const c = await caches.open(PAGINE);
  const v = await c.match(url.pathname);
  const rete = fetch(e.request).then(async r => { if (buona(r)) await c.put(url.pathname, r.clone()); return r; });
  if (!v) {
    try { return await rete; } catch (err) { return senzaRete(); }
  }
  e.waitUntil(rete.catch(() => null));
  const attesa = new Promise(ok => setTimeout(() => ok(null), 8000));
  try {
    const r = await Promise.race([rete, attesa]);
    return r || v;
  } catch (err) { return v; }
}

// PDF: prima la copia. L'indirizzo porta la versione del file (?v=…): se il PDF sul Mac cambia, cambia anche lui.
async function pdf(e, url) {
  const c = await caches.open(PDF);
  const v = await c.match(url.href);
  if (v) return v;
  const r = await fetch(e.request);
  if (buona(r) && (r.headers.get('content-type') || '').includes('pdf')) {
    e.waitUntil((async () => {
      await c.put(url.href, r.clone());
      for (const k of await c.keys()) {               // le versioni vecchie dello stesso PDF non servono più
        const ku = new URL(k.url);
        if (ku.pathname === url.pathname && ku.href !== url.href) await c.delete(k);
      }
      const tutte = await c.keys();
      for (const k of tutte.slice(0, Math.max(0, tutte.length - MAX_PDF))) await c.delete(k);
    })().catch(() => null));
  }
  return r;
}

async function miniatura(e, url) {
  const c = await caches.open(PAGINE);
  const v = await c.match(url.pathname);
  if (v) return v;
  const r = await fetch(e.request);
  if (buona(r)) e.waitUntil(c.put(url.pathname, r.clone()).catch(() => null));
  return r;
}

function senzaRete() {
  const html = `<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mac non raggiungibile</title><body style="font:16px/1.5 -apple-system,sans-serif;max-width:34em;margin:12vh auto;padding:0 20px;color:#1f2422">
<h1 style="font:600 26px ui-serif,Georgia,serif">Il Mac non è raggiungibile</h1>
<p>Questa pagina non è salvata su questo dispositivo. Controlla che il Mac sia acceso e che Tailscale sia attivo sull'iPad.</p>
<p><a href="/studio" style="color:#2f7d6d;font-weight:600">Vai allo Studio</a> · <a href="javascript:location.reload()" style="color:#2f7d6d">Riprova</a></p></body></html>`;
  return new Response(html, { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } });
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  const p = url.pathname;
  if (p.startsWith('/static/')) { e.respondWith(statico(e, url)); return; }
  if (req.mode === 'navigate' && (p === '/studio' || p.startsWith('/studio/'))) { e.respondWith(navigazione(e, url)); return; }
  // solo i PDF che chiede il lettore (fetch); quelli aperti in una finestra o nella scheda dell'articolo restano normali
  if (req.destination === '' && (/^\/file\/[^/]+\.pdf$/.test(p) || /^\/studio\/file\/[^/]+\/italiano\.pdf$/.test(p))) { e.respondWith(pdf(e, url)); return; }
  if (p.startsWith('/studio/miniatura/')) e.respondWith(miniatura(e, url));
});
