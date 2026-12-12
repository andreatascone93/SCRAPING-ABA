// ABA Libreria · operaio dello Studio (service worker), servito come /sw.js.
// Serve a studiare anche quando il Mac non è raggiungibile:
//  - i PDF aperti nello Studio restano su questo dispositivo (gli ultimi MAX_PDF);
//  - le pagine dello Studio e i file dell'app si prendono dal Mac quando c'è, altrimenti dalla copia.
// Gli appunti non passano di qui: li salva il lettore (IndexedDB) e li manda al Mac appena può.
const STATICI = 'aba-statici-1', PAGINE = 'aba-pagine-1', PDF = 'aba-pdf-1';
const MAX_PDF = 60;
const ATTESA = 5000;                     // oltre, il Mac è considerato irraggiungibile
const BASE = ['/static/style.css', '/static/studio.css', '/static/studio.js', '/static/app.js', '/static/fuori.css',
  '/static/icona.png', '/static/pdfjs/pdf.min.js', '/static/pdfjs/pdf.worker.min.js'];
let giuFino = 0;                         // dopo un'attesa andata a vuoto, per un po' si va dritti alle copie

self.addEventListener('install', e => {
  e.waitUntil((async () => {
    const c = await caches.open(STATICI);
    await Promise.all(BASE.map(u => fetch(u).then(r => r.ok ? c.put(u, r) : null).catch(() => null)));
    const p = await caches.open(PAGINE);
    await fetch('/studio', { credentials: 'same-origin' }).then(r => (r.ok && !r.redirected ? p.put('/studio', r) : null)).catch(() => null);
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

function conAttesa(promessa, ms) {
  return new Promise((ok, ko) => {
    const t = setTimeout(() => { giuFino = Date.now() + 30000; ko(new Error('attesa')); }, ms);
    promessa.then(r => { clearTimeout(t); giuFino = 0; ok(r); }, err => { clearTimeout(t); ko(err); });
  });
}

// Prima il Mac, poi la copia. `chiave` è il percorso senza ?v=…, così la copia vale anche dopo un aggiornamento.
async function primaRete(req, nome, chiave, navigazione) {
  const c = await caches.open(nome);
  if (Date.now() < giuFino) {
    const v = await c.match(chiave);
    if (v) { fetch(req).then(r => { giuFino = 0; if (buona(r)) c.put(chiave, r); }).catch(() => null); return v; }
  }
  try {
    const r = await conAttesa(fetch(req), ATTESA);
    if (buona(r)) await c.put(chiave, r.clone());
    return r;
  } catch (err) {
    const v = await c.match(chiave);
    if (v) return v;
    if (navigazione) return senzaRete();
    return Response.error();
  }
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
    })());
  }
  return r;
}

async function primaCopia(e, nome, chiave) {
  const c = await caches.open(nome);
  const v = await c.match(chiave);
  const rete = fetch(e.request).then(r => { if (buona(r)) return c.put(chiave, r.clone()).then(() => r); return r; });
  if (v) { e.waitUntil(rete.catch(() => null)); return v; }
  return rete.catch(() => Response.error());
}

function senzaRete() {
  const html = `<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mac non raggiungibile</title><body style="font:16px/1.5 -apple-system,sans-serif;max-width:34em;margin:12vh auto;padding:0 20px;color:#1f2422">
<h1 style="font:600 26px ui-serif,Georgia,serif">Il Mac non è raggiungibile</h1>
<p>Questa pagina non è salvata su questo dispositivo. Nello Studio trovi i PDF che hai già aperto: quelli si possono leggere e annotare anche così.</p>
<p><a href="/studio" style="color:#2f7d6d;font-weight:600">Vai allo Studio</a> · <a href="javascript:location.reload()" style="color:#2f7d6d">Riprova</a></p></body></html>`;
  return new Response(html, { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } });
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  const p = url.pathname;
  if (p.startsWith('/static/')) { e.respondWith(primaRete(req, STATICI, p, false)); return; }
  if (req.mode === 'navigate' && (p === '/studio' || p.startsWith('/studio/'))) { e.respondWith(primaRete(req, PAGINE, p, true)); return; }
  // solo i PDF che chiede il lettore (fetch); quelli aperti in una finestra o nella scheda dell'articolo restano normali
  if (req.destination === '' && (/^\/file\/[^/]+\.pdf$/.test(p) || /^\/studio\/file\/[^/]+\/italiano\.pdf$/.test(p))) { e.respondWith(pdf(e, url)); return; }
  if (p.startsWith('/studio/miniatura/')) e.respondWith(primaCopia(e, PAGINE, p));
});
