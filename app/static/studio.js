// ABA Libreria · Studio: il PDF a schermo intero, i segni della Pencil e il taccuino di testo accanto (note per pagina).
// I segni li disegna questo dispositivo (iPad o Mac): al Mac arrivano solo i salvataggi, in sottofondo.
// Formato dei dati: vedi app/studio.py.
import * as pdfjs from '/static/pdfjs/pdf.min.js';

pdfjs.GlobalWorkerOptions.workerSrc = '/static/pdfjs/pdf.worker.min.js';
const OPZ_PDF = { standardFontDataUrl: '/static/pdfjs/standard_fonts/', wasmUrl: '/static/pdfjs/wasm/', iccUrl: '/static/pdfjs/iccs/', enableXfa: false };

const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const R = $('#studio');
const UID = R.dataset.uid, HA_IT = R.dataset.haIt === '1';
const VERSIONI = { or: R.dataset.vOr || '', it: R.dataset.vIt || '' };
const FW = 600, FSEG = 780;             // foglio: larghezza logica e altezza di un "pezzo" (Allunga ne aggiunge uno)
const PEN = ['#1d1d1f', '#1f4fbf', '#c62828', '#1b7a4a'];
// evidenziatore: i pastelli del tema (limone, menta, rosa, cielo), stesi "a moltiplica" così il testo resta nero
const HL = ['#ffe57f', '#a6e8c8', '#ffb3c8', '#a9d4ff'], HL_PASTELLI = new Set(HL);
const NOMI_PEN = ['nero', 'blu', 'rosso', 'verde'], NOMI_HL = ['giallo', 'menta', 'rosa', 'azzurro'];
// post-it: un pastello a caso tra quelli del tema
const COLORI_POSTIT = ['#ffe57f', '#a6e8c8', '#ffc9a6', '#ffb3c8', '#cdbcff', '#a9d4ff'];
const PSZ = [1.1, 1.9, 3.2], HSZ = [9, 13, 18];
const ZMAX = 3, MAX_LUNGHEZZA = 8;
const MAX_AREA = 8e6;                   // pixel per tela: oltre, Safari sull'iPad può smettere di disegnare
const PREF = 'aba-studio-pref';

const stage = $('#stage'), pw = $('#pw'), boxPdf = $('#pdf'), sheet = $('#sheet'), paper = $('#paper'), shb = $('#shb');

/* ---------- preferenze di questo dispositivo (valgono per tutti gli articoli) ---------- */
const P = Object.assign({ tool: 'pen', col: { pen: 0, hl: 0 }, size: { pen: 1, hl: 1 }, dito: false, sw: 0, affianca: false, foglio: false },
  (() => { try { return JSON.parse(localStorage.getItem(PREF) || '{}') || {}; } catch (e) { return {}; } })());
const salvaPref = () => {
  try { localStorage.setItem(PREF, JSON.stringify(P)); } catch (e) { /* niente spazio: pazienza */ }
};
if (P.tool === 'ast') P.tool = 'pen';             // l'asterisco vale per un tocco solo

/* ---------- stato ---------- */
let D = { superfici: {}, fogli: {}, ultima: null, postit: {} };   // gli appunti di questo articolo
let sporchi = new Set();                              // cosa non è ancora arrivato al Mac: 's|chiave', 'f|pagina', 'n|postit', 'u'
let pagina = 0, ver = 'or', npag = 0, dim = { w: 612, h: 792 };
const docs = { or: null, it: null };
const vista = { z: 1, x: 0, y: 0, w: 0, h: 0 };
let pronto = false;

class Scaduto extends Error {}
class SenzaRete extends Error {}

/* ---------- avvisi ---------- */
let avvisoT = 0;
function avviso(msg, ms = 3500, azione) {
  $('#avviso-t').textContent = msg;
  const b = $('#avviso-b');
  if (azione) { b.hidden = false; b.textContent = azione[0]; b.onclick = () => { $('#avviso').classList.remove('su'); azione[1](); }; } else b.hidden = true;
  $('#avviso').classList.add('su');
  clearTimeout(avvisoT); avvisoT = setTimeout(() => $('#avviso').classList.remove('su'), ms);
}
function messaggio(titolo, testo, opz = {}) {
  const m = $('#messaggio'); m.replaceChildren();
  const b = document.createElement('b');
  if (opz.rotella) { const r = document.createElement('span'); r.className = 'rotella'; b.append(r); }
  b.append(titolo); m.append(b);
  if (testo) { const p = document.createElement('p'); p.textContent = testo; m.append(p); }
  for (const [nome, fn, primario] of opz.azioni || []) {
    const x = document.createElement(typeof fn === 'string' ? 'a' : 'button');
    x.className = 'btn' + (primario ? ' primario' : ''); x.textContent = nome; x.style.margin = '0 4px';
    if (typeof fn === 'string') x.href = fn; else { x.type = 'button'; x.onclick = fn; }
    m.append(x);
  }
  m.hidden = false;
}
const nascondiMessaggio = () => { $('#messaggio').hidden = true; };

/* ---------- registro: cosa succede su questo dispositivo, scritto nel registro del Mac (logs/studio.log) ---------- */
let nDiag = 0;
function diag(evento, dati = {}) {
  if (nDiag++ > 80) return;
  try {
    fetch('/api/studio/registro', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin', keepalive: true,
      body: JSON.stringify({ evento, uid: UID, ms: Math.round(performance.now()), ...dati }) }).catch(() => {});
  } catch (e) { /* niente */ }
}
window.addEventListener('error', e => diag('errore', { msg: String(e.message || e.error || '?'), dove: `${(e.filename || '').split('/').pop()}:${e.lineno || 0}:${e.colno || 0}` }));
window.addEventListener('unhandledrejection', e => diag('errore', { msg: 'promessa: ' + String(e.reason && (e.reason.stack || e.reason.message) || e.reason).slice(0, 500) }));

/* ---------- inchiostro ---------- */
const DPR = () => Math.min(2, window.devicePixelRatio || 1);
const densita = (w, h) => Math.max(0.5, Math.min(DPR(), Math.sqrt(MAX_AREA / Math.max(1, w * h))));
function superficie(el, chiave, LW) { return { el, base: document.createElement('canvas'), LW, chiave, k: 1, d: 1, w: 0, h: 0 }; }
const sPag = superficie($('#c-pag'), () => `p:${ver}:${pagina}`, 612);
const sFog = superficie($('#c-fog'), () => `s:${pagina}`, FW);
let vivo = null, gomma = null, rafId = 0, ultimaPenna = -1e9;
let undo = [], redo = [];
const tratti = k => (D.superfici[k] && D.superfici[k].tratti) || [];
function imposta(k, lista) { D.superfici[k] = { t: Date.now(), tratti: lista }; cambiato('s|' + k); }

function dimensiona(sf, w, h) {
  const d = densita(w, h), W = Math.max(1, Math.round(w * d)), H = Math.max(1, Math.round(h * d));
  sf.k = w / sf.LW; sf.d = W / Math.max(1, w); sf.w = w; sf.h = h;
  sf.el.style.width = w + 'px'; sf.el.style.height = h + 'px';
  if (sf.el.width !== W || sf.el.height !== H) { sf.el.width = W; sf.el.height = H; sf.base.width = W; sf.base.height = H; }
  disegnaBase(sf);
}
const rgba = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; };
const spessore = p => 0.55 + 0.9 * p;
function tratto(ctx, s, extra) {
  const p = extra && extra.length ? s.p.concat(extra) : s.p;
  if (!p.length) return;
  if (s.t === 'hl') {
    ctx.strokeStyle = HL_PASTELLI.has(s.c) ? rgba(s.c, 0.92) : rgba(s.c, 0.42); ctx.lineWidth = s.w; ctx.lineCap = 'butt'; ctx.lineJoin = 'round';
    ctx.beginPath(); ctx.moveTo(p[0][0], p[0][1]);
    if (p.length === 1) ctx.lineTo(p[0][0] + 0.5, p[0][1]);
    for (let i = 1; i < p.length; i++) ctx.lineTo(p[i][0], p[i][1]);
    ctx.stroke(); return;
  }
  ctx.strokeStyle = s.c; ctx.fillStyle = s.c; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  if (p.length < 3) {
    ctx.beginPath(); ctx.arc(p[0][0], p[0][1], s.w * spessore(p[0][2]) / 2, 0, 7); ctx.fill();
    if (p.length === 2) { ctx.beginPath(); ctx.moveTo(p[0][0], p[0][1]); ctx.lineTo(p[1][0], p[1][1]); ctx.lineWidth = s.w * spessore(p[1][2]); ctx.stroke(); }
    return;
  }
  let m = p[0];
  for (let i = 1; i < p.length - 1; i++) {
    const a = p[i], b = p[i + 1], m1 = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    ctx.beginPath(); ctx.moveTo(m[0], m[1]); ctx.quadraticCurveTo(a[0], a[1], m1[0], m1[1]);
    ctx.lineWidth = s.w * spessore(a[2]); ctx.stroke(); m = m1;
  }
  const l = p[p.length - 1];
  ctx.beginPath(); ctx.moveTo(m[0], m[1]); ctx.lineTo(l[0], l[1]); ctx.lineWidth = s.w * spessore(l[2]); ctx.stroke();
}
function disegnaBase(sf) {
  const c = sf.base.getContext('2d');
  c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, sf.base.width, sf.base.height);
  c.setTransform(sf.k * sf.d, 0, 0, sf.k * sf.d, 0, 0);
  const lista = tratti(sf.chiave());
  lista.forEach(s => { if (s.t === 'hl') tratto(c, s); });       // l'evidenziatore sta sotto la penna
  lista.forEach(s => { if (s.t !== 'hl') tratto(c, s); });
  mostra(sf);
}
function mostra(sf) {
  const c = sf.el.getContext('2d');
  c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, sf.el.width, sf.el.height); c.drawImage(sf.base, 0, 0);
  if (vivo && vivo.sf === sf) { c.setTransform(sf.k * sf.d, 0, 0, sf.k * sf.d, 0, 0); tratto(c, vivo.s, vivo.prev); }
}
const pianifica = sf => { if (!rafId) rafId = requestAnimationFrame(() => { rafId = 0; mostra(sf); }); };
// Sul Mac il trackpad e il mouse sfogliano e spostano la pagina; scrive la Pencil,
// oppure anche il mouse se è attivo «scrive anche il dito».
const puoScrivere = e => e.pointerType === 'pen' || (P.tool === 'ast' && e.pointerType === 'mouse' && e.button === 0) || (e.pointerType === 'mouse' && e.button === 0 && P.dito)
  || (e.pointerType === 'touch' && P.dito && tocchi.size <= 1);
// Sull'iPad la Pencil arriva in modo affidabile dagli eventi "touch" (touchType 'stylus', con la forza):
// gli eventi "pointer" della Pencil a volte si perdono (per esempio con Scribble attivo) e il tratto resta a metà.
const STILO_TOUCH = typeof Touch !== 'undefined' && 'touchType' in Touch.prototype;
const pressione = e => e.pointerType === 'pen' ? Math.max(0.12, Math.min(1, e.pressure || 0.5)) : 0.5;
function coord(sf, x, y, pr) {
  const r = sf.el.getBoundingClientRect();
  return [Math.round((x - r.left) / sf.k * 10) / 10, Math.round((y - r.top) / sf.k * 10) / 10, Math.round(pr * 100) / 100];
}
function distSeg(p, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy;
  let t = l ? ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l : 0; t = Math.max(0, Math.min(1, t));
  return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy);
}
function cancellaA(sf, q) {
  const key = gomma.key, lista = tratti(key), raggio = 8 / Math.max(0.3, sf.k);
  const via = lista.filter(s => s.p.some((a, i) => distSeg(q, a, s.p[Math.min(i + 1, s.p.length - 1)]) < raggio + s.w / 2));
  if (!via.length) return;
  imposta(key, lista.filter(s => !via.includes(s)));
  gomma.via.push(...via); disegnaBase(sf); segni();
}
function interrompiTratto() { if (vivo) { const sf = vivo.sf; vivo = null; mostra(sf); } }
// Le tre fasi di un tratto, uguali per Pencil (pointer o touch), mouse e dito. `id` distingue i contatti.
function inizia(sf, id, tipo, x, y, pr) {
  if (vivo || gomma) termina(vivo ? vivo.id : gomma.id);        // un tratto rimasto aperto (fine persa): lo chiudo
  chiudiPop(); chiudiTavolozza(); nascondiCita();
  if (P.tool === 'ast') { if (sf === sPag) nuovoAsterisco(coord(sf, x, y, pr)); return; }
  if (P.tool === 'er') { gomma = { sf, id, key: sf.chiave(), via: [] }; cancellaA(sf, coord(sf, x, y, pr)); return; }
  const hl = P.tool === 'hl';
  vivo = { sf, id, tipo, prev: null, s: { t: hl ? 'hl' : 'pen', c: hl ? HL[P.col.hl] : PEN[P.col.pen], w: hl ? HSZ[P.size.hl] : PSZ[P.size.pen], p: [coord(sf, x, y, pr)] } };
  pianifica(sf);
}
function continua(id, punti, previsti) {
  if (vivo && vivo.id === id) {
    const sf = vivo.sf, p = vivo.s.p;
    for (const [x, y, pr] of punti) { const q = coord(sf, x, y, pr), u = p[p.length - 1]; if (!u || Math.hypot(q[0] - u[0], q[1] - u[1]) > 0.35) p.push(q); }
    vivo.prev = vivo.s.t === 'pen' && previsti ? previsti.map(([x, y, pr]) => coord(sf, x, y, pr)) : null;
    pianifica(sf);
  } else if (gomma && gomma.id === id) for (const [x, y, pr] of punti) cancellaA(gomma.sf, coord(gomma.sf, x, y, pr));
}
let nTratti = 0;
function termina(id) {
  if (vivo && vivo.id === id) {
    const { sf, s } = vivo, key = sf.chiave(); vivo = null;
    if (s.p.length) { imposta(key, tratti(key).concat([s])); azione({ key, add: [s], via: [] }); }
    disegnaBase(sf); segni();
    if (s.t === 'hl' && sf === sPag && s.p.length > 1) mostraCita(s, true);
    if (nTratti++ < 6) { const pr = s.p.map(q => q[2]); diag('tratto', { via: id.slice(0, 2), punti: s.p.length, dove: key, pmin: Math.min(...pr), pmax: Math.max(...pr) }); }
  } else if (gomma && gomma.id === id) {
    if (gomma.via.length) azione({ key: gomma.key, add: [], via: gomma.via });
    gomma = null;
  }
}
let nPenna = 0;
function collegaInchiostro(sf, el) {
  el.addEventListener('pointerdown', e => {
    if (e.pointerType === 'pen') {
      ultimaPenna = performance.now();
      if (nPenna++ < 4) diag('penna', { via: 'pointer', touch: STILO_TOUCH, pronto, dove: el.id, strumento: P.tool, aperto: !!(vivo || gomma) });
      if (STILO_TOUCH) return;                                    // sull'iPad ci pensano gli eventi touch, qui sotto
    }
    if (!pronto || !puoScrivere(e)) return;                       // il dito (di solito) sfoglia: ci pensano i gesti
    e.preventDefault();
    try { el.setPointerCapture(e.pointerId); } catch (x) { /* già catturato */ }
    inizia(sf, 'p' + e.pointerId, e.pointerType, e.clientX, e.clientY, pressione(e));
  });
  el.addEventListener('pointermove', e => {
    if (e.pointerType === 'pen') ultimaPenna = performance.now();
    const id = 'p' + e.pointerId;
    if (!(vivo && vivo.id === id) && !(gomma && gomma.id === id)) return;
    const lista = e.getCoalescedEvents ? e.getCoalescedEvents() : [];
    const pred = e.getPredictedEvents ? e.getPredictedEvents().slice(0, 2) : [];
    continua(id, (lista.length ? lista : [e]).map(ev => [ev.clientX, ev.clientY, pressione(ev)]), pred.map(ev => [ev.clientX, ev.clientY, pressione(ev)]));
  });
  const fine = e => { if (e.pointerType === 'pen') ultimaPenna = performance.now(); termina('p' + e.pointerId); };
  for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) el.addEventListener(t, fine);
  // Pencil sull'iPad: eventi touch. Bloccarli serve anche contro Scribble, che altrimenti "mangia" pezzi di tratto.
  const stilo = l => [...l].filter(t => t.touchType === 'stylus');
  el.addEventListener('touchstart', e => {
    const s = stilo(e.changedTouches);
    if (!s.length) return;
    e.preventDefault(); ultimaPenna = performance.now();
    if (nPenna++ < 4) diag('penna', { via: 'touch', pronto, dove: el.id, strumento: P.tool, aperto: !!(vivo || gomma), forza: s[0].force });
    if (!STILO_TOUCH || !pronto) return;
    const t = s[0];
    inizia(sf, 't' + t.identifier, 'pen', t.clientX, t.clientY, Math.max(0.12, Math.min(1, t.force || 0.5)));
  }, { passive: false });
  el.addEventListener('touchmove', e => {
    const s = stilo(e.changedTouches);
    if (s.length || sf === sPag || P.dito) e.preventDefault();   // il dito sul foglio, invece, lo fa scorrere
    if (!s.length) return;
    ultimaPenna = performance.now();
    if (STILO_TOUCH) for (const t of s) continua('t' + t.identifier, [[t.clientX, t.clientY, Math.max(0.12, Math.min(1, t.force || 0.5))]], null);
  }, { passive: false });
  const fineT = e => { for (const t of stilo(e.changedTouches)) { ultimaPenna = performance.now(); termina('t' + t.identifier); } };
  el.addEventListener('touchend', fineT); el.addEventListener('touchcancel', fineT);
}
// Se la fine di un tratto arriva altrove (fuori dalla tela), il tratto si chiude lo stesso.
window.addEventListener('pointerup', e => termina('p' + e.pointerId));
window.addEventListener('pointercancel', e => termina('p' + e.pointerId));
function azione(a) { undo.push(a); if (undo.length > 300) undo.shift(); redo = []; }
function applica(a, inverti) {
  const togli = inverti ? a.add : a.via, metti = inverti ? a.via : a.add;
  imposta(a.key, tratti(a.key).filter(s => !togli.includes(s)).concat(metti));
  const [tipo, v, n] = a.key.split(':');
  if (tipo === 'n') { const q = D.postit[v]; if (q && !q.via && q.pagina !== pagina) vaiA(q.pagina); else ridisegnaNote(v); }
  else if (tipo === 'p' && (v !== ver || +n !== pagina)) { if (v !== ver) versione(v, +n); else vaiA(+n); }
  else if (tipo === 's' && +v !== pagina) vaiA(+v);
  else { disegnaBase(sPag); disegnaBase(sFog); }
  segni();
}
function annulla() { const a = undo.pop(); if (a) { applica(a, true); redo.push(a); } else avviso('Niente da annullare'); }
function ripeti() { const a = redo.pop(); if (a) { applica(a, false); undo.push(a); } }
$('#annulla').onclick = annulla;
$('#ripeti').onclick = ripeti;

/* ---------- strumenti: un tasto unico (la tavolozza si apre al tocco e si richiude dopo la scelta) ---------- */
const ICO_TOOL = { pen: '[data-tool=pen] svg', hl: '[data-tool=hl] svg', er: '[data-tool=er] svg' };
let toolPrima = 'pen';                                   // lo strumento a cui si torna dopo aver messo un asterisco
function disegnaColori() {
  const hl = P.tool === 'hl', lista = hl ? HL : PEN, nomi = hl ? NOMI_HL : NOMI_PEN, att = P.col[hl ? 'hl' : 'pen'];
  const spento = P.tool === 'er' || P.tool === 'ast';
  $('#colori').innerHTML = lista.map((c, i) => `<button type="button" class="tb sw" data-col="${i}" aria-label="Colore ${nomi[i]}" aria-pressed="${i === att}" style="--c:${c}"${spento ? ' disabled' : ''}><i></i></button>`).join('');
  $$('[data-sz]').forEach(b => { b.setAttribute('aria-pressed', String(+b.dataset.sz === P.size[hl ? 'hl' : 'pen'])); b.disabled = spento; });
  $$('[data-tool]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tool === P.tool)));
  // il tasto unico mostra lo strumento e il colore in uso
  const t = P.tool === 'ast' ? toolPrima : P.tool, ico = $('#pop-tavolozza ' + ICO_TOOL[t]);
  $('#t-ico').innerHTML = ico ? ico.outerHTML : '';
  const col = t === 'er' ? 'transparent' : t === 'hl' ? HL[P.col.hl] : PEN[P.col.pen];
  $('#t-col').style.background = col; $('#t-col').hidden = t === 'er';
  $('#tavolozza').classList.toggle('in-uso', P.tool !== 'ast');
}
function scegliTool(t) {
  if (t === 'ast') { if (P.tool === 'ast') { P.tool = toolPrima; } else { toolPrima = P.tool; P.tool = 'ast'; avviso('Tocca il testo con la penna dove vuoi l\'asterisco', 2500); } }
  else P.tool = t;
  disegnaColori(); salvaPref();
}
$$('[data-tool]').forEach(b => b.onclick = () => { scegliTool(b.dataset.tool); if (b.dataset.tool === 'er') chiudiTavolozza(); });
$('#colori').addEventListener('click', e => { const b = e.target.closest('[data-col]'); if (!b) return; P.col[P.tool === 'hl' ? 'hl' : 'pen'] = +b.dataset.col; disegnaColori(); salvaPref(); chiudiTavolozza(); });
$$('[data-sz]').forEach(b => b.onclick = () => { P.size[P.tool === 'hl' ? 'hl' : 'pen'] = +b.dataset.sz; disegnaColori(); salvaPref(); chiudiTavolozza(); });
function chiudiTavolozza() { const p = $('#pop-tavolozza'); if (p && !p.hidden) { p.hidden = true; $('#tavolozza').setAttribute('aria-expanded', 'false'); } }
$('#tavolozza').onclick = () => {
  if (!$('#pop-tavolozza').hidden) { chiudiTavolozza(); return; }
  if (P.tool === 'ast') { P.tool = toolPrima; disegnaColori(); }
  apriPop('#pop-tavolozza', $('#tavolozza'));
  const p = $('#pop-tavolozza'), r = $('#tavolozza').getBoundingClientRect();
  p.style.left = Math.max(12, Math.min(innerWidth - p.offsetWidth - 12, r.left - 8)) + 'px';
  $('#tavolozza').setAttribute('aria-expanded', 'true');
};

/* ---------- asterischi e post-it ---------- */
// Un asterisco messo con la penna sulla pagina apre un post-it accanto al PDF, alla sua altezza:
// a sinistra se l'asterisco è nella metà sinistra, a destra altrimenti. Uno solo aperto per volta;
// gli altri restano infilati sotto il PDF, con un pezzetto in vista. Con l'iPad in verticale il post-it
// aperto occupa l'ultimo terzo dello schermo e il PDF si può far scorrere sopra.
const PEEK = 20, PW0 = 270, PH0 = 240, TESTA = 34;
let aperto = null;
const nodi = new Map();                                  // id -> { ast, el, cv, sf }
const SVG_AST = () => $('.tb.ast svg').outerHTML;
const postitDi = n => Object.entries(D.postit || {}).filter(([, v]) => !v.via && v.pagina === n).sort((a, b) => a[1].y - b[1].y);
const quantiPostit = () => Object.values(D.postit || {}).filter(v => !v.via).length;
const inVerticale = () => stage.clientWidth < stage.clientHeight;
const altezzaBasso = H => Math.round(Math.max(180, Math.min(H * 0.7, (P.pb || 1 / 3) * H)));
const pannelloBasso = () => !!aperto && inVerticale();
function nuovoAsterisco(q) {
  const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  const gia = postitDi(pagina).map(([, v]) => v.c), scelte = COLORI_POSTIT.filter(c => c !== gia[gia.length - 1]);
  D.postit[id] = { pagina, x: q[0], y: q[1], c: scelte[Math.floor(Math.random() * scelte.length)], w: PW0, h: PH0, t: Date.now() };
  cambiato('n|' + id);
  P.tool = toolPrima; disegnaColori(); salvaPref();
  aperto = null; impagina();                            // nasce chiuso, sotto il PDF...
  requestAnimationFrame(() => requestAnimationFrame(() => apriPostit(id)));   // ...e poi scivola fuori
  segni();
}
function apriPostit(id) {
  aperto = id;
  const v = D.postit[id];
  if (inVerticale() && v) {                               // porto l'asterisco sopra il pannello
    const m = misure(), s = vista.w / dim.w, libero = m.H - altezzaBasso(m.H);
    vista.y = libero * 0.38 - v.y * s;
  }
  impagina();
}
function chiudiPostit() { if (!aperto) return; aperto = null; impagina(); }
function tocca(el, fn) {                                 // un tocco con dito, mouse o Pencil (la Pencil arriva come touch)
  let g = null, ultimo = 0;
  const fai = e => { const t = performance.now(); if (t - ultimo < 350) return; ultimo = t; fn(e); };
  el.addEventListener('pointerdown', e => { if (e.pointerType === 'pen' && STILO_TOUCH) return; e.stopPropagation(); g = { x: e.clientX, y: e.clientY }; });
  el.addEventListener('pointerup', e => { if (!g) return; const ok = Math.hypot(e.clientX - g.x, e.clientY - g.y) < 12; g = null; if (ok) fai(e); });
  el.addEventListener('touchstart', e => { const t = [...e.changedTouches].find(t => t.touchType === 'stylus'); if (!t) return; e.preventDefault(); e.stopPropagation(); g = { x: t.clientX, y: t.clientY }; ultimaPenna = performance.now(); }, { passive: false });
  el.addEventListener('touchend', e => { const t = [...e.changedTouches].find(t => t.touchType === 'stylus'); if (!t || !g) return; const ok = Math.hypot(t.clientX - g.x, t.clientY - g.y) < 12; g = null; if (ok) fai(e); });
  el.addEventListener('click', e => { if (e.detail === 0) fai(e); });   // tastiera
}
function trascinaDa(el, inizio, muovi, fine) {           // trascinamento con dito, mouse o Pencil
  let g = null;
  const su = (x, y) => { g = { x, y, dati: inizio() }; R.classList.add('trascina'); };
  const va = (x, y) => { if (g) muovi(g.dati, x - g.x, y - g.y); };
  const giu = () => { if (g) { R.classList.remove('trascina'); fine(g.dati); g = null; } };
  el.addEventListener('pointerdown', e => { if (e.pointerType === 'pen' && STILO_TOUCH) return; e.preventDefault(); e.stopPropagation(); try { el.setPointerCapture(e.pointerId); } catch (x) { /* */ } su(e.clientX, e.clientY); });
  el.addEventListener('pointermove', e => { if (!(e.pointerType === 'pen' && STILO_TOUCH)) va(e.clientX, e.clientY); });
  el.addEventListener('pointerup', giu); el.addEventListener('pointercancel', giu);
  el.addEventListener('touchstart', e => { const t = [...e.changedTouches].find(t => t.touchType === 'stylus'); if (!t) return; e.preventDefault(); e.stopPropagation(); su(t.clientX, t.clientY); }, { passive: false });
  el.addEventListener('touchmove', e => { const t = [...e.changedTouches].find(t => t.touchType === 'stylus'); if (t) { e.preventDefault(); va(t.clientX, t.clientY); } }, { passive: false });
  el.addEventListener('touchend', e => { if ([...e.changedTouches].some(t => t.touchType === 'stylus')) giu(); });
}
function creaNodo(id) {
  const ast = document.createElement('button');
  ast.type = 'button'; ast.className = 'asterisco'; ast.innerHTML = SVG_AST();
  ast.setAttribute('aria-label', 'Asterisco: apri o nascondi il suo post-it');
  tocca(ast, () => { if (aperto === id) chiudiPostit(); else apriPostit(id); });
  const el = document.createElement('div');
  el.className = 'postit';
  el.innerHTML = `<div class="pi-testa"><span class="pi-ast">${SVG_AST()}</span><span class="pi-tit">Post-it</span>
    <button type="button" class="pi-via" aria-label="Elimina il post-it e il suo asterisco"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M5 7l1 13h12l1-13M9 7V4h6v3"/></svg></button>
    <button type="button" class="pi-chiudi" aria-label="Nascondi il post-it sotto il PDF"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button></div>
    <div class="pi-carta"><canvas aria-label="Scrivi sul post-it"></canvas></div>
    <button type="button" class="pi-angolo" aria-label="Trascina per ingrandire o rimpicciolire il post-it"><i></i></button>
    <button type="button" class="pi-velo" aria-label="Apri il post-it"></button>`;
  const cv = el.querySelector('canvas'), sf = superficie(cv, () => 'n:' + id, PW0);
  collegaInchiostro(sf, cv);
  tocca(el.querySelector('.pi-velo'), () => apriPostit(id));
  tocca(el.querySelector('.pi-chiudi'), () => chiudiPostit());
  tocca(el.querySelector('.pi-via'), () => eliminaPostit(id));
  trascinaDa(el.querySelector('.pi-angolo'), () => {
    const v = D.postit[id], r = el.getBoundingClientRect(), st = stage.getBoundingClientRect();
    return { w: r.width, h: r.height, left: r.left - st.left, top: r.top - st.top, basso: el.classList.contains('basso'), H: st.height, W: st.width };
  }, (g, dx, dy) => {
    if (g.basso) { P.pb = Math.max(0.2, Math.min(0.7, (g.h - dy) / g.H)); impagina(); return; }
    const sx = el.classList.contains('sx');            // a sinistra l'angolo è in basso a sinistra: cresce verso l'esterno
    g.nw = Math.max(170, Math.min(sx ? g.left + g.w - 6 : g.W - g.left - 6, g.w + (sx ? -dx : dx))); g.nh = Math.max(150, Math.min(g.H - g.top - 6, g.h + dy));
    el.style.left = (sx ? g.left + g.w - g.nw : g.left) + 'px'; el.style.width = g.nw + 'px'; el.style.height = g.nh + 'px';
    dimensionaNota(id, g.nw, g.nh);
  }, g => {
    if (g.basso) { salvaPref(); return; }
    if (g.nw) { Object.assign(D.postit[id], { w: Math.round(g.nw), h: Math.round(g.nh), t: Date.now() }); cambiato('n|' + id); }
    posizionaPostit();
  });
  $('#asterischi').appendChild(ast); $('#postit-strato').appendChild(el);
  const n = { ast, el, cv, sf, w: 0, h: 0 };
  nodi.set(id, n);
  return n;
}
function dimensionaNota(id, w, h) {
  const n = nodi.get(id); if (!n) return;
  const cw = Math.max(10, Math.round(w - 5)), ch = Math.max(10, Math.round(h - TESTA - 5));
  if (n.w === cw && n.h === ch) return;
  n.w = cw; n.h = ch; n.sf.LW = cw;                        // 1 unità = 1 pixel del post-it: ingrandire dà più spazio, non scrittura più grande
  dimensiona(n.sf, cw, ch);
}
function ridisegnaNote(id) { const n = nodi.get(id); if (n) disegnaBase(n.sf); }
function eliminaPostit(id) {
  const prima = D.postit[id]; if (!prima) return;
  D.postit[id] = { via: true, t: Date.now() }; cambiato('n|' + id);
  if (aperto === id) aperto = null;
  impagina(); segni();
  avviso('Post-it eliminato', 6000, ['Annulla', () => { D.postit[id] = Object.assign({}, prima, { t: Date.now() }); cambiato('n|' + id); apriPostit(id); segni(); }]);
}
function posizionaPostit(m = misure()) {
  if (pagina < 0) return;
  const lista = postitDi(pagina), qui = new Set(lista.map(([id]) => id));
  for (const [id, n] of nodi) if (!qui.has(id)) { n.ast.remove(); n.el.remove(); nodi.delete(id); }
  if (aperto && !qui.has(aperto)) aperto = null;
  const s = vista.w / dim.w, destra = m.aperto ? m.W - m.fw : m.W;
  for (const [id, v] of lista) {
    const n = nodi.get(id) || creaNodo(id), sx = v.x < dim.w / 2, ap = id === aperto, el = n.el;
    n.ast.style.left = (v.x / dim.w * 100) + '%'; n.ast.style.top = (v.y / dim.h * 100) + '%';
    n.ast.classList.toggle('attivo', ap);
    n.ast.style.setProperty('--c-ast', v.c); el.querySelector('.pi-ast').style.setProperty('--c-ast', v.c);
    el.style.setProperty('--c', v.c);
    el.classList.toggle('aperto', ap); el.classList.toggle('sx', sx); el.classList.toggle('dx', !sx);
    el.classList.toggle('basso', ap && m.basso > 0);
    el.querySelector('.pi-tit').textContent = `Post-it · pagina ${v.pagina + 1}`;
    let left, top, w, h, sopra = ap;
    if (ap && m.basso) { w = m.W - 16; h = m.basso - 8; left = 8; top = m.H - m.basso; }
    else {
      w = Math.min(v.w, destra - 12); h = Math.min(v.h, m.H - 16);
      top = Math.max(8, Math.min(m.H - h - 8, vista.y + v.y * s - 26));
      if (ap) left = sx ? Math.max(6, vista.x - w - 14) : Math.min(destra - w - 6, vista.x + vista.w + 14);
      // chiuso: infilato sotto il PDF, sporge solo un pezzetto verso l'esterno.
      // Se il PDF arriva al bordo dello schermo resta una linguetta sul bordo, sopra il PDF.
      else if (sx) { left = vista.x - PEEK; if (left < 0) { left = 0; w = PEEK + 4; sopra = true; } }
      else { left = vista.x + vista.w + PEEK - w; if (vista.x + vista.w + PEEK > destra) { left = destra - PEEK - 4; w = PEEK + 4; sopra = true; } }
    }
    el.classList.toggle('sopra', sopra && !ap);
    el.style.left = left + 'px'; el.style.top = top + 'px'; el.style.width = w + 'px'; el.style.height = h + 'px';
    dimensionaNota(id, w, h);
  }
  // quelli più in basso sopra quelli più in alto; l'aperto sopra a tutti
  // L'aperto esce da sotto il PDF: resta sotto mentre scivola fuori e sale sopra a tutti solo alla fine.
  // Chiudendolo torna subito sotto, così rientra sotto il PDF.
  lista.forEach(([id], i) => {
    const n = nodi.get(id), ap = id === aperto, z = n.el.classList.contains('sopra') ? 4 : 1;
    if (ap && !n.su) {
      clearTimeout(n.suT); n.el.style.zIndex = n.el.classList.contains('basso') ? 8 : 1;
      n.suT = setTimeout(() => { if (aperto === id) { n.el.style.zIndex = 8; n.su = true; } }, R.classList.contains('trascina') ? 0 : 360);
    } else if (!ap) { clearTimeout(n.suT); n.su = false; n.el.style.zIndex = z; }
  });
}
/* ---------- impaginazione: pagina, ingrandimento, foglio ---------- */
let animT = 0;
function senzaAnimazione() { R.classList.add('trascina'); clearTimeout(animT); animT = setTimeout(() => R.classList.remove('trascina'), 140); }
function larghezzaFoglio(W) { const def = W < 700 ? 0.88 : 0.44; return Math.min(W * 0.94, Math.max(Math.min(300, W * 0.9), (P.sw || def) * W)); }
function misure() {
  const W = stage.clientWidth, H = stage.clientHeight, pad = W < 700 ? 10 : 22, fw = larghezzaFoglio(W), aperto = !!P.foglio;
  const spazio = aperto && P.affianca ? W - fw : W;
  const s0 = Math.max(0.05, Math.min((spazio - pad * 2) / dim.w, (H - pad * 2) / dim.h));
  const basso = pannelloBasso() ? altezzaBasso(H) : 0;   // iPad in verticale: il post-it aperto copre l'ultimo terzo
  return { W, H, pad, fw, aperto, s0, basso };
}
function posizioneBase(m) {
  let x = (m.W - vista.w) / 2;
  if (m.aperto) { const resto = m.W - m.fw; x = vista.w + m.pad * 2 <= resto ? (resto - vista.w) / 2 : m.pad; }
  return { x, y: Math.max(m.pad, (m.H - vista.h) / 2) };
}
function limita(m = misure()) {
  const H = m.H - m.basso;                              // con il post-it in basso, la pagina scorre nello spazio sopra
  if (vista.z <= 1.001 && !m.basso) { Object.assign(vista, posizioneBase(m)); return; }
  if (vista.z <= 1.001) {
    vista.x = posizioneBase(m).x;
    vista.y = vista.h + m.pad * 2 <= H ? (H - vista.h) / 2 : Math.min(m.pad, Math.max(H - vista.h - m.pad, vista.y));
    return;
  }
  const destra = m.aperto ? m.W - m.fw : m.W;          // ingrandito: si può portare ogni parte della pagina accanto al foglio
  if (vista.w + m.pad * 2 <= destra) vista.x = (destra - vista.w) / 2;
  else vista.x = Math.min(m.pad, Math.max(destra - vista.w - m.pad, vista.x));
  if (vista.h + m.pad * 2 <= H) vista.y = (H - vista.h) / 2;
  else vista.y = Math.min(m.pad, Math.max(H - vista.h - m.pad, vista.y));
}
const posiziona = () => { pw.style.transform = `translate(${vista.x}px,${vista.y}px)`; posizionaPostit(); posizionaCita(); };
function impagina(cima) {
  const m = misure(); if (!m.W || !m.H || pagina < 0) return;
  vista.w = dim.w * m.s0 * vista.z; vista.h = dim.h * m.s0 * vista.z;
  if (cima && vista.z > 1.001) vista.y = m.pad;
  limita(m);
  pw.style.width = vista.w + 'px'; pw.style.height = vista.h + 'px'; posiziona();
  dimensiona(sPag, vista.w, vista.h);
  sheet.style.width = m.fw + 'px';
  sheet.classList.toggle('aperto', m.aperto);
  const l = $('#linguetta'); l.style.opacity = m.aperto ? 0 : 1; l.style.pointerEvents = m.aperto ? 'none' : '';
  const larga = paper.clientWidth || m.fw - 1;
  const alto = Math.max(larga * FSEG / FW * foglioDi(pagina).lunghezza, shb.clientHeight - 104);
  paper.style.height = alto + 'px';
  dimensiona(sFog, larga, alto);
  carta();
  posizionaPostit(m);
  $('#zoom').textContent = Math.round(vista.z * 100) + '%';
  rendiPresto();
}
new ResizeObserver(() => { if (pronto) impagina(); }).observe(stage);

let zoomVoluto = null;
function zoomIntorno(z, cx, cy) {
  z = Math.max(1, Math.min(ZMAX, z));
  const r = stage.getBoundingClientRect(), px = cx - r.left, py = cy - r.top, f = z / vista.z;
  vista.x = px - (px - vista.x) * f; vista.y = py - (py - vista.y) * f; vista.z = z;
  senzaAnimazione(); impagina();
}
function zoomCentro(z) { const r = stage.getBoundingClientRect(); zoomIntorno(z, r.left + r.width / 2, r.top + r.height / 2); }
$('#zoom-piu').onclick = () => zoomCentro(vista.z * 1.25);
$('#zoom-meno').onclick = () => zoomCentro(vista.z / 1.25);
$('#zoom').onclick = () => { vista.z = 1; impagina(); };

/* ---------- disegno del PDF (pdf.js) ---------- */
const tele = new Map();                 // pagine già disegnate, per sfogliare senza attese
let rendT = 0, seqRend = 0, compito = null;
const rendiPresto = () => { clearTimeout(rendT); rendT = setTimeout(rendi, 30); };
function butta(cv) { if (cv && cv !== (gemella && gemella.cv) && ![...tele.values()].includes(cv)) { try { cv.width = cv.height = 0; } catch (e) { /* tela passata al worker */ } } }
// La stessa pagina nell'altra lingua, già disegnata alla stessa misura: il tasto Originale/Italiano la scambia subito.
let gemella = null;
const altra = v => (v === 'it' ? 'or' : 'it');
const chiaveTela = (v, n, w, d) => `${v}:${n}:${w}:${d.toFixed(2)}`;
async function preparaGemella(v, n, w, d) {
  const a = altra(v);
  if (!HA_IT || !docs[a] || v !== ver || n !== pagina || n >= docs[a].numPages) return;
  const chiave = chiaveTela(a, n, w, d);
  if (gemella && gemella.chiave === chiave) return;
  if (compito) { setTimeout(() => preparaGemella(v, n, w, d), 200); return; }
  let cv;
  try { cv = await disegnaPdf(a, n, w, d); } catch (e) { return; }
  if (!cv) return;
  if (v !== ver || n !== pagina || Math.round(vista.w) !== w) { try { cv.width = cv.height = 0; } catch (e) { /* */ } return; }
  const vecchia = gemella;
  gemella = { chiave, cv };
  if (vecchia && vecchia.cv !== boxPdf.firstChild) butta(vecchia.cv);
}
async function disegnaPdf(v, n, w, d) {
  const pg = await docs[v].getPage(n + 1);
  const vp1 = pg.getViewport({ scale: 1 });
  const vp = pg.getViewport({ scale: (w / vp1.width) * d });
  const cv = document.createElement('canvas');
  cv.width = Math.round(vp.width); cv.height = Math.round(vp.height);
  const t = pg.render({ canvas: cv, viewport: vp });
  compito = t;
  try { await t.promise; return cv; }
  catch (e) { if (e && e.name === 'RenderingCancelledException') return null; throw e; }
  finally { if (compito === t) compito = null; }
}
async function rendi() {
  const v = ver, n = pagina, w = Math.round(vista.w), h = Math.round(vista.h);
  if (!docs[v] || n < 0 || w < 2) return;
  const d = densita(w, h), chiave = `${v}:${n}:${w}:${d.toFixed(2)}`, seq = ++seqRend;
  let cv = tele.get(chiave);
  if (!cv) {
    if (compito) { compito.cancel(); compito = null; }
    try { cv = await disegnaPdf(v, n, w, d); }
    catch (e) { diag('pagina-errore', { msg: String(e && e.message || e).slice(0, 300) }); if (seq === seqRend) messaggio('Non riesco a disegnare questa pagina', String(e && e.message || e)); return; }
    if (!cv) return;
    if (vista.z <= 1.001) { tele.set(chiave, cv); while (tele.size > 4) { const k = tele.keys().next().value, x = tele.get(k); tele.delete(k); if (boxPdf.firstChild !== x) butta(x); } }
  } else { tele.delete(chiave); tele.set(chiave, cv); }
  if (seq !== seqRend || v !== ver || n !== pagina) { butta(cv); return; }
  const vecchia = boxPdf.firstChild;
  if (vecchia !== cv) { boxPdf.replaceChildren(cv); butta(vecchia); }
  if (HA_IT) setTimeout(() => preparaGemella(v, n, w, d), 60);
  if (vista.z <= 1.001 && n + 1 < npag) setTimeout(() => prepara(v, n + 1, w, d), 400);
}
async function prepara(v, n, w, d) {
  if (compito || v !== ver || !docs[v]) return;
  const chiave = `${v}:${n}:${w}:${d.toFixed(2)}`;
  if (tele.has(chiave)) return;
  try { const cv = await disegnaPdf(v, n, w, d); if (cv) { tele.set(chiave, cv); while (tele.size > 4) { const k = tele.keys().next().value, x = tele.get(k); tele.delete(k); if (boxPdf.firstChild !== x) butta(x); } } }
  catch (e) { /* la disegno quando serve */ }
}

async function apriPdf(v, { zitto = false } = {}) {
  const base = v === 'it' ? `/studio/file/${encodeURIComponent(UID)}/italiano.pdf` : `/file/${encodeURIComponent(UID)}.pdf`;
  const url = VERSIONI[v] ? `${base}?v=${encodeURIComponent(VERSIONI[v])}` : base;
  let r;
  try { r = await fetch(url, { credentials: 'same-origin' }); } catch (e) { throw new SenzaRete(); }
  const tipo = (r.headers.get('content-type') || '').toLowerCase();
  if (r.status === 401 || r.status === 403 || (r.ok && !tipo.includes('pdf'))) throw new Scaduto();
  if (!r.ok) throw new Error(r.status === 404 ? 'Sul Mac non trovo più questo PDF.' : `Il Mac ha risposto con un errore (${r.status}).`);
  const totale = +(r.headers.get('content-length') || 0), inizio = performance.now();
  let data;
  if (r.body && r.body.getReader && totale > 1.5e6) {             // PDF grandi: si vede quanto manca
    const parti = [], lettore = r.body.getReader(), mb = n => (n / 1048576).toLocaleString('it-IT', { maximumFractionDigits: 1 });
    let preso = 0, ultimo = 0;
    for (;;) {
      const { done, value } = await lettore.read();
      if (done) break;
      parti.push(value); preso += value.length;
      if (!zitto && performance.now() - ultimo > 250) { ultimo = performance.now(); messaggio(`Scarico il PDF dal Mac: ${mb(preso)} di ${mb(totale)} MB`, 'La prima volta può volerci un po\'; poi resta su questo dispositivo e si apre subito.', { rotella: true }); }
    }
    data = new Uint8Array(preso); let o = 0; for (const x of parti) { data.set(x, o); o += x.length; }
  } else data = new Uint8Array(await r.arrayBuffer());
  const byte = data.length, ms_scarico = Math.round(performance.now() - inizio);     // pdf.js poi si prende i dati
  const doc = await pdfjs.getDocument({ data, ...OPZ_PDF }).promise;
  diag('pdf', { versione: v, byte, ms_scarico, pagine: doc.numPages });
  return doc;
}
function erroreApertura(e) {
  diag('pdf-errore', { tipo: e && e.constructor && e.constructor.name, msg: String(e && e.message || e).slice(0, 300) });
  if (e instanceof SenzaRete) messaggio('Il Mac non è raggiungibile', 'Questo PDF non è ancora salvato su questo dispositivo. Riprova quando il Mac è acceso e collegato.', { azioni: [['Riprova', () => location.reload(), true], ['Torna allo Studio', '/studio']] });
  else if (e instanceof Scaduto) messaggio('Accesso scaduto', 'Ricarica la pagina: potrebbe chiederti di entrare di nuovo.', { azioni: [['Ricarica', () => location.reload(), true]] });
  else messaggio('Non riesco ad aprire il PDF', String(e && e.message || e), { azioni: [['Riprova', () => location.reload(), true], ['Torna allo Studio', '/studio']] });
}

/* ---------- pagine e versioni ---------- */
let seqPag = 0;
async function vaiA(n, forza) {
  if (!docs[ver]) return;
  n = Math.max(0, Math.min(npag - 1, n));
  if (n === pagina && !forza) return;
  const seq = ++seqPag;
  const pg = await docs[ver].getPage(n + 1);
  if (seq !== seqPag) return;
  const vp = pg.getViewport({ scale: 1 });
  interrompiTratto(); gomma = null;
  const cambia = n !== pagina;
  pagina = n; dim = { w: vp.width, h: vp.height }; sPag.LW = vp.width; nascondiCita();
  if (cambia) {
    shb.scrollTop = 0; aperto = null;
    pw.classList.add('cambia'); setTimeout(() => pw.classList.remove('cambia'), 160);
    const vecchia = boxPdf.firstChild; boxPdf.replaceChildren(); butta(vecchia);
  }
  impagina(cambia);
  testi(); segni(); ricordaUltima();
}
let avvisatoVersione = false;
// Originale <-> italiano: stessa pagina, stesso ingrandimento, stesso punto. Se la gemella è pronta, al tocco.
function scambioIstantaneo(v) {
  const w = Math.round(vista.w), h = Math.round(vista.h);
  if (!gemella || !docs[v] || pagina >= docs[v].numPages || w < 2) return false;
  const d = densita(w, h);
  if (gemella.chiave !== chiaveTela(v, pagina, w, d)) return false;
  interrompiTratto(); gomma = null;
  const ora = boxPdf.firstChild, chiaveOra = chiaveTela(ver, pagina, w, d);
  ver = v; npag = docs[v].numPages; seqRend++;
  boxPdf.replaceChildren(gemella.cv);
  gemella = ora ? { chiave: chiaveOra, cv: ora } : null;    // e la pagina di prima diventa la gemella: si torna indietro al tocco
  disegnaBase(sPag);                                          // i segni sul PDF sono di ciascuna versione
  testi(); segni(); ricordaUltima();
  return true;
}
async function versione(v, n = pagina) {
  if (v === 'it' && !HA_IT) return;
  if (v === ver && n === pagina) return;
  if (!avvisatoVersione) { avvisatoVersione = true; avviso(v === 'it' ? 'Versione italiana: i segni sul PDF sono suoi, il foglio a destra è lo stesso.' : 'Versione originale', 3800); }
  if (n === pagina && scambioIstantaneo(v)) { diag('versione', { a: v, subito: true }); return; }
  if (!docs[v]) {
    messaggio('Apro la versione italiana…', '', { rotella: true });
    try { docs[v] = await apriPdf(v); }
    catch (e) {
      nascondiMessaggio();
      avviso(e instanceof SenzaRete ? 'La versione italiana non è salvata qui e il Mac non è raggiungibile.' : e instanceof Scaduto ? 'Accesso scaduto: ricarica la pagina.' : 'Non riesco ad aprire la versione italiana.', 6000);
      return;
    }
    nascondiMessaggio();
  }
  diag('versione', { a: v, subito: false });
  ver = v; npag = docs[v].numPages;
  await vaiA(Math.min(n, npag - 1), true);
}
const scambia = () => versione(altra(ver));
if (HA_IT) {
  $('#v-or').onclick = () => versione('or');
  $('#v-it').onclick = () => versione('it');
  $('#v-scambia').onclick = scambia;
}
function testi() {
  $('#l-pag').textContent = `Pagina ${pagina + 1} di ${npag}` + (HA_IT ? ` · ${ver === 'it' ? 'italiano' : 'originale'}` : '');
  $('#vai').textContent = `${pagina + 1} / ${npag}`;
  $('#vai').setAttribute('aria-label', `Pagina ${pagina + 1} di ${npag}: scegli un'altra pagina`);
  tacPagina();
  $('#prec').disabled = pagina <= 0; $('#succ').disabled = pagina >= npag - 1;
  if (HA_IT) {
    $('#v-or').setAttribute('aria-pressed', String(ver === 'or')); $('#v-it').setAttribute('aria-pressed', String(ver === 'it'));
    const b = $('#v-scambia');
    b.textContent = ver === 'it' ? 'EN' : 'IT';
    b.setAttribute('aria-label', ver === 'it' ? 'Passa all\'originale (stesso punto)' : 'Passa all\'italiano (stesso punto)');
    b.title = b.getAttribute('aria-label') + ' · tasto T';
  }
}
function pagineConSegni() {
  const s = new Set();
  for (const [k, v] of Object.entries(D.superfici)) if (v && v.tratti && v.tratti.length && !k.startsWith('n:')) s.add(+k.split(':').pop());
  for (const v of Object.values(D.postit || {})) if (!v.via) s.add(v.pagina);
  return s;
}
function segni() {
  const tot = pagineConSegni().size, np = quantiPostit();
  $('#conta').textContent = (tot ? `Appunti su ${tot} ${tot === 1 ? 'pagina' : 'pagine'}` : np ? '' : 'Ancora nessun appunto') + (np ? `${tot ? ' · ' : ''}${np} post-it` : '');
  $('#sc-mano').hidden = !pagineConFoglio().length;
  $('#ling-d').hidden = !(tratti('s:' + pagina).length || noteDiPagina(pagina).length);
}
function ricordaUltima() {
  focusPagina();
  const u = D.ultima;
  if (u && u.pagina === pagina && u.versione === ver) return;
  D.ultima = { pagina, versione: ver, t: Date.now() }; cambiato('u');
}
$('#prec').onclick = () => vaiA(pagina - 1);
$('#succ').onclick = () => vaiA(pagina + 1);
$('#vai').onclick = () => {
  if (!$('#pop-pagine').hidden) { chiudiPop(); return; }
  const con = pagineConSegni();
  $('#griglia-pagine').innerHTML = Array.from({ length: npag }, (_, n) => `<button type="button" data-pg="${n}"${n === pagina ? ' aria-current="page"' : ''} aria-label="Pagina ${n + 1}${con.has(n) ? ', con appunti' : ''}">${n + 1}${con.has(n) ? '<span class="d"></span>' : ''}</button>`).join('');
  apriPop('#pop-pagine', $('#vai'), true);
};
$('#griglia-pagine').addEventListener('click', e => { const b = e.target.closest('[data-pg]'); if (b) { chiudiPop(); vaiA(+b.dataset.pg); } });

/* ---------- foglio a destra ---------- */
const foglioDi = n => Object.assign({ carta: 'bianco', lunghezza: 1 }, D.fogli[String(n)] || {});
function cambiaFoglio(campi) { D.fogli[String(pagina)] = Object.assign(foglioDi(pagina), campi, { t: Date.now() }); cambiato('f|' + pagina); }
function carta() {
  const tipo = foglioDi(pagina).carta, k = sFog.k, st = paper.style;
  st.backgroundImage = tipo === 'righe' ? 'linear-gradient(#cfdbe8 1px,transparent 1px)'
    : tipo === 'quad' ? 'linear-gradient(#dbe3ea 1px,transparent 1px),linear-gradient(90deg,#dbe3ea 1px,transparent 1px)'
    : tipo === 'punti' ? 'radial-gradient(circle,#b8c0c8 1.1px,transparent 1.5px)' : 'none';
  const passo = (tipo === 'righe' ? 30 : 20) * k;
  st.backgroundSize = tipo === 'righe' ? `100% ${passo}px` : `${passo}px ${passo}px`;
  st.backgroundPosition = tipo === 'righe' ? `0 ${44 * k}px` : '0 0';
  $$('[data-carta]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.carta === tipo)));
}
$$('[data-carta]').forEach(b => b.onclick = () => { cambiaFoglio({ carta: b.dataset.carta }); carta(); });
function foglio(aperto) {
  P.foglio = aperto; salvaPref();
  $('#foglio').setAttribute('aria-pressed', String(aperto)); sheet.inert = !aperto;
  impagina();
}
$('#foglio').onclick = () => foglio(!P.foglio);
$('#chiudi').onclick = () => foglio(false);
$('#affianca').onclick = () => { P.affianca = !P.affianca; salvaPref(); $('#affianca').setAttribute('aria-pressed', String(P.affianca)); impagina(); };
(() => { // linguetta: tocco o scorrimento verso sinistra
  const l = $('#linguetta'); let g = null;
  l.addEventListener('pointerdown', e => { g = { x: e.clientX }; try { l.setPointerCapture(e.pointerId); } catch (x) { /* */ } });
  l.addEventListener('pointerup', () => { if (g) foglio(true); g = null; });
  l.addEventListener('pointercancel', () => { g = null; });
})();
(() => { // maniglia: tocco = chiudi, trascina = larghezza, spinta veloce a destra = chiudi
  const m = $('#grip'); let g = null;
  m.addEventListener('pointerdown', e => { g = { x: e.clientX, mosso: false, t: performance.now() }; try { m.setPointerCapture(e.pointerId); } catch (x) { /* */ } });
  m.addEventListener('pointermove', e => {
    if (!g) return;
    if (!g.mosso && Math.abs(e.clientX - g.x) > 6) { g.mosso = true; R.classList.add('trascina'); }
    if (g.mosso) { const r = stage.getBoundingClientRect(); P.sw = Math.max(0.15, Math.min(0.94, (r.right - e.clientX) / r.width)); impagina(); }
  });
  const fine = e => {
    if (!g) return; R.classList.remove('trascina');
    const veloce = e.clientX - g.x > 60 && performance.now() - g.t < 260;
    if (!g.mosso || veloce || P.sw < 0.22) { if (P.sw < 0.22 || veloce) P.sw = 0; foglio(false); } else salvaPref();
    g = null;
  };
  m.addEventListener('pointerup', fine);
  m.addEventListener('pointercancel', () => { g = null; R.classList.remove('trascina'); });
})();
(() => { // scorrimento verso destra sul titolo del foglio
  const h = $('#sh-head'); let g = null;
  h.addEventListener('pointerdown', e => { if (e.target.closest('button')) return; g = { x: e.clientX, y: e.clientY }; });
  h.addEventListener('pointerup', e => { if (g && e.clientX - g.x > 70 && Math.abs(e.clientY - g.y) < 60) foglio(false); g = null; });
})();

/* ---------- gesti con le dita: sfogliare, ingrandire, spostare, schermo intero ---------- */
const tocchi = new Map();
let gesto = null, pizzico = null;
const pennaVicina = () => (vivo && vivo.tipo === 'pen') || performance.now() - ultimaPenna < 700;
// Il mouse o il trackpad del Mac fanno come un dito: trascinare sposta la pagina ingrandita o sfoglia.
const comeDito = e => e.pointerType === 'touch' || (e.pointerType === 'mouse' && e.button === 0 && !puoScrivere(e));
stage.addEventListener('pointerdown', e => {
  if (e.pointerType === 'pen') { ultimaPenna = performance.now(); return; }
  if (!comeDito(e) || pennaVicina()) return;                        // mentre scrivi, il palmo non fa niente
  if (e.target.closest('button, a, .mini-mazzo, .sh-head, .sh-foot, .postit, .tac, .cita-pop')) return;
  tocchi.set(e.pointerId, { x: e.clientX, y: e.clientY });
  const nelFoglio = !!e.target.closest('#sheet');
  if (tocchi.size === 2 && !nelFoglio) { avviaPizzico(); return; }
  if (tocchi.size !== 1 || (P.dito && e.target.closest('canvas'))) { gesto = null; return; }   // col dito si scrive: niente gesti a un dito
  if (nelFoglio) { gesto = { id: e.pointerId, x: e.clientX, y: e.clientY, t: performance.now(), dove: 'foglio' }; return; }
  const r = stage.getBoundingClientRect();
  gesto = { id: e.pointerId, x: e.clientX, y: e.clientY, t: performance.now(), dove: 'pagina', bordo: e.clientX > r.right - 36 && !P.foglio, vx: vista.x, vy: vista.y, mosso: false, mouse: e.pointerType === 'mouse' };
}, true);
window.addEventListener('pointermove', e => {
  if (e.pointerType === 'pen') { ultimaPenna = performance.now(); return; }
  const t = tocchi.get(e.pointerId); if (!t) return;
  t.x = e.clientX; t.y = e.clientY;
  if (pizzico) { muoviPizzico(); return; }
  const scorre = gesto && gesto.dove === 'pagina' && vista.z <= 1.001 && pannelloBasso();   // in verticale col post-it: su e giù
  if (gesto && gesto.id === e.pointerId && gesto.dove === 'pagina' && (vista.z > 1.001 || scorre)) {
    const dx = e.clientX - gesto.x, dy = e.clientY - gesto.y;
    if (!gesto.mosso && (scorre ? Math.abs(dy) > 6 && Math.abs(dy) > Math.abs(dx) : Math.hypot(dx, dy) > 6)) { gesto.mosso = true; R.classList.add('trascina'); }
    if (gesto.mosso) { vista.x = gesto.vx + dx; vista.y = gesto.vy + dy; limita(); posiziona(); }
  }
}, { passive: true });
function alzato(e) {
  if (!tocchi.has(e.pointerId)) return;
  tocchi.delete(e.pointerId);
  if (pizzico) { if (tocchi.size < 2) finePizzico(); gesto = null; return; }
  const g = gesto; if (!g || g.id !== e.pointerId) return;
  gesto = null; R.classList.remove('trascina');
  if (e.type === 'pointercancel' || g.mosso || pennaVicina()) return;
  const dx = e.clientX - g.x, dy = e.clientY - g.y, dt = performance.now() - g.t;
  if (g.dove === 'foglio') { if (dx > 80 && Math.abs(dy) < 50) foglio(false); return; }
  if (Math.abs(dx) < 10 && Math.abs(dy) < 10 && dt < 300) { if (chiudiPop()) return; if (g.dove === 'pagina' && citaAlTocco(e.clientX, e.clientY)) return; if (!g.mouse) R.classList.toggle('immersivo'); return; }
  if (g.bordo && dx < -40 && Math.abs(dx) > Math.abs(dy)) { foglio(true); return; }
  if (vista.z <= 1.001 && Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.2) vaiA(pagina + (dx < 0 ? 1 : -1));
}
window.addEventListener('pointerup', alzato);
window.addEventListener('pointercancel', alzato);
function avviaPizzico() {
  if (vivo && vivo.tipo === 'touch') interrompiTratto();       // il primo dito stava scrivendo: era un pizzico
  const [a, b] = [...tocchi.values()], r = stage.getBoundingClientRect();
  gesto = null; R.classList.add('trascina');
  pizzico = { d0: Math.hypot(a.x - b.x, a.y - b.y) || 1, mx0: (a.x + b.x) / 2 - r.left, my0: (a.y + b.y) / 2 - r.top,
    z0: vista.z, x0: vista.x, y0: vista.y, z: vista.z, x: vista.x, y: vista.y, mx: 0, my: 0 };
  pizzico.mx = pizzico.mx0; pizzico.my = pizzico.my0;
}
function muoviPizzico() {
  const [a, b] = [...tocchi.values()]; if (!b) return;
  const r = stage.getBoundingClientRect(), p = pizzico;
  p.mx = (a.x + b.x) / 2 - r.left; p.my = (a.y + b.y) / 2 - r.top;
  p.z = Math.max(0.75, Math.min(ZMAX * 1.15, p.z0 * Math.hypot(a.x - b.x, a.y - b.y) / p.d0));
  const f = p.z / p.z0;
  p.x = p.mx - (p.mx0 - p.x0) * f; p.y = p.my - (p.my0 - p.y0) * f;
  pw.style.transform = `translate(${p.x}px,${p.y}px) scale(${f})`;
}
function finePizzico() {
  const p = pizzico; pizzico = null;
  const z = Math.max(1, Math.min(ZMAX, p.z)), f = z / p.z;
  vista.x = p.mx - (p.mx - p.x) * f; vista.y = p.my - (p.my - p.y) * f; vista.z = z;
  impagina();
  requestAnimationFrame(() => requestAnimationFrame(() => R.classList.remove('trascina')));
}
// Mouse e trackpad del Mac: rotella = scorre o sfoglia, pizzico (o ⌘ + rotella) = ingrandisce
let rotAcc = 0, rotBlocco = 0, rotZoom = null;
stage.addEventListener('wheel', e => {
  if (e.target.closest('#sheet') || !pronto) return;
  e.preventDefault();
  if (e.ctrlKey || e.metaKey) {
    if (!rotZoom) { rotZoom = { z: vista.z, x: e.clientX, y: e.clientY }; requestAnimationFrame(() => { const q = rotZoom; rotZoom = null; zoomIntorno(q.z, q.x, q.y); }); }
    rotZoom.z *= Math.exp(-e.deltaY * 0.01); rotZoom.x = e.clientX; rotZoom.y = e.clientY;
    return;
  }
  if (vista.z > 1.001) { senzaAnimazione(); vista.x -= e.deltaX; vista.y -= e.deltaY; limita(); posiziona(); return; }
  const ora = performance.now(); if (ora < rotBlocco) return;
  rotAcc += Math.abs(e.deltaY) > Math.abs(e.deltaX) ? e.deltaY : e.deltaX;
  if (Math.abs(rotAcc) > 60) { vaiA(pagina + Math.sign(rotAcc)); rotAcc = 0; rotBlocco = ora + 380; }
}, { passive: false });
let nRotella = 0;
stage.addEventListener('wheel', e => { if (nRotella++ < 3) diag('rotella', { dx: e.deltaX, dy: e.deltaY, modo: e.deltaMode, ctrl: e.ctrlKey, pronto, foglio: !!e.target.closest('#sheet') }); }, { passive: true, capture: true });
// Safari sul Mac: allargare due dita sul trackpad arriva come «gesture», non come rotella
let gestoMac = null;
stage.addEventListener('gesturestart', e => { e.preventDefault(); gestoMac = { z: vista.z }; diag('pizzico', { scala: e.scale }); });
stage.addEventListener('gesturechange', e => {
  e.preventDefault(); if (!gestoMac || !pronto) return;
  const z = gestoMac.z * e.scale, x = e.clientX, y = e.clientY;
  if (!rotZoom) requestAnimationFrame(() => { const q = rotZoom; rotZoom = null; if (q) zoomIntorno(q.z, q.x, q.y); });
  rotZoom = { z, x, y };
});
stage.addEventListener('gestureend', e => { e.preventDefault(); gestoMac = null; });
collegaInchiostro(sPag, $('#c-pag'));
// il vecchio foglio a mano (s:N) si guarda soltanto: niente inchiostro qui

/* ---------- menu e finestrelle ---------- */
function apriPop(id, ancora, sopra) {
  chiudiPop();
  const p = $(id), r = ancora.getBoundingClientRect(), W = window.innerWidth;
  p.hidden = false;
  const w = p.offsetWidth, h = p.offsetHeight;
  p.style.left = Math.max(12, Math.min(W - w - 12, sopra ? r.left + r.width / 2 - w / 2 : r.right - w)) + 'px';
  p.style.top = (sopra ? Math.max(12, r.top - h - 8) : r.bottom + 8) + 'px';
}
function chiudiPop() { let c = false; $$('.pop').forEach(p => { if (!p.hidden) { p.hidden = true; c = true; } }); return c; }
document.addEventListener('pointerdown', e => { if (!e.target.closest('.pop, #altro, #vai, #tavolozza')) { chiudiPop(); $('#tavolozza').setAttribute('aria-expanded', 'false'); } });
$('#altro').onclick = () => { if ($('#pop-menu').hidden) apriPop('#pop-menu', $('#altro')); else chiudiPop(); };
function tocco() { $('#c-fog').style.touchAction = P.dito ? 'none' : ''; shb.style.touchAction = P.dito ? 'none' : ''; }
$('#dito').onchange = e => {
  P.dito = e.target.checked; salvaPref(); tocco();
  avviso(P.dito ? 'Ora scrive anche il dito. Per sfogliare usa le frecce in basso; due dita ingrandiscono.' : 'Il dito torna a sfogliare; scrive solo la Pencil.', 4500);
};
$('#m-pulisci').onclick = () => {
  const chiavi = [`p:${ver}:${pagina}`].filter(k => tratti(k).length);
  chiavi.forEach(k => { azione({ key: k, add: [], via: tratti(k).slice() }); imposta(k, []); });
  disegnaBase(sPag); disegnaBase(sFog); segni(); chiudiPop();
  avviso(chiavi.length ? 'Segni di questa pagina cancellati' : 'Questa pagina non ha segni', 5000, chiavi.length ? ['Annulla', () => chiavi.forEach(annulla)] : null);
};
document.addEventListener('keydown', e => {
  if (e.target.closest('input, select, textarea')) { if (e.key === 'Escape') e.target.blur(); return; }
  if (!$('#f-velo').hidden) return;                    // pausa o riepilogo della lettura aperti
  const mod = e.metaKey || e.ctrlKey;
  if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); if (e.shiftKey) ripeti(); else annulla(); return; }
  if (mod) return;
  if (e.key === 'ArrowRight' || e.key === 'PageDown') vaiA(pagina + 1);
  else if (e.key === 'ArrowLeft' || e.key === 'PageUp') vaiA(pagina - 1);
  else if ((e.key === 't' || e.key === 'T') && HA_IT) scambia();
  else if (e.key === 'Escape') { if (!chiudiPop()) { if (aperto) chiudiPostit(); else if (R.classList.contains('immersivo')) R.classList.remove('immersivo'); else if (P.foglio) foglio(false); } }
});

/* ---------- salvataggio: subito su questo dispositivo, poi sul Mac ---------- */
const IDB = 'aba-studio', NEGOZIO = 'appunti';
let dbp = null;
/* L'archivio del browser (IndexedDB) nella finestra del Mac a volte non risponde più, senza errori: aspettarlo
   lasciava il lettore fermo su «Apro il PDF…». Ora ogni operazione ha un tempo massimo; scaduto, vado avanti con
   gli appunti del Mac (che sono comunque la copia vera) e lo segno nel registro. */
const IDB_MAX_MS = 2500;
function conTempo(p, ms, cosa) {
  let t;
  return Promise.race([p, new Promise((_, ko) => { t = setTimeout(() => ko(new Error(cosa + ' scaduto')), ms); })]).finally(() => clearTimeout(t));
}
let idbLento = false;
function db() {
  if (!dbp) {
    try { if (indexedDB.databases) indexedDB.databases().catch(() => {}); } catch (e) { /* sveglia l'archivio di WebKit */ }
    dbp = conTempo(new Promise((ok, ko) => {
      const r = indexedDB.open(IDB, 1);
      r.onupgradeneeded = () => r.result.createObjectStore(NEGOZIO);
      r.onsuccess = () => ok(r.result); r.onerror = () => ko(r.error); r.onblocked = () => ko(new Error('archivio bloccato'));
    }), IDB_MAX_MS, 'apertura archivio');
    dbp.catch(e => { dbp = null; if (!idbLento) { idbLento = true; diag('archivio', { errore: String(e && e.message || e) }); } });
  }
  return dbp;
}
async function idb(valore) {
  const d = await db();
  return conTempo(new Promise((ok, ko) => {
    const tx = d.transaction(NEGOZIO, valore === undefined ? 'readonly' : 'readwrite'), st = tx.objectStore(NEGOZIO);
    const r = valore === undefined ? st.get(UID) : st.put(valore, UID);
    tx.oncomplete = () => ok(r.result); tx.onerror = () => ko(tx.error); tx.onabort = () => ko(tx.error);
  }), IDB_MAX_MS, 'archivio');
}
let localeT = 0, inviaT = 0, riprovaT = 0, inviando = false, statoOra = '';
async function salvaLocale() {
  clearTimeout(localeT);
  try { await idb({ dati: D, sporchi: [...sporchi], quando: Date.now() }); return true; } catch (e) { return false; }
}
function cambiato(k) {
  sporchi.add(k);
  clearTimeout(localeT); localeT = setTimeout(salvaLocale, 300);
  clearTimeout(inviaT); inviaT = setTimeout(invia, 1200);
  if (statoOra !== 'locale' && statoOra !== 'scaduto') stato('salvo');
}
function stato(tipo, extra) {
  statoOra = tipo;
  const el = $('#salvato');
  const T = { salvo: 'Salvo…', salvato: 'Salvato sul Mac', locale: 'Mac non raggiungibile: salvato qui, lo passo appena torna',
    scaduto: 'Accesso scaduto: ricarica la pagina per salvare sul Mac', errore: 'Non riesco a salvare sul Mac' + (extra ? `: ${extra}` : '') };
  el.textContent = T[tipo] || '';
  el.className = 'st-salvato' + (tipo === 'locale' || tipo === 'scaduto' ? ' attenzione' : tipo === 'errore' ? ' errore' : '');
}
const tempoDi = k => { const [g, id] = k.split('|'); return g === 's' ? D.superfici[id] && D.superfici[id].t : g === 'f' ? D.fogli[id] && D.fogli[id].t : g === 'n' ? D.postit[id] && D.postit[id].t : D.ultima && D.ultima.t; };
function pacchetto(chiavi) {
  const corpo = { superfici: {}, fogli: {}, postit: {} };
  for (const k of chiavi) {
    const [g, id] = k.split('|');
    if (g === 's' && D.superfici[id]) corpo.superfici[id] = D.superfici[id];
    else if (g === 'f' && D.fogli[id]) corpo.fogli[id] = D.fogli[id];
    else if (g === 'n' && D.postit[id]) corpo.postit[id] = D.postit[id];
    else if (k === 'u' && D.ultima) corpo.ultima = D.ultima;
  }
  return corpo;
}
async function invia() {
  clearTimeout(inviaT);
  if (inviando || !sporchi.size) return;
  inviando = true;
  const chiavi = [...sporchi], tempi = Object.fromEntries(chiavi.map(k => [k, tempoDi(k)]));
  const corpo = JSON.stringify(pacchetto(chiavi));
  let ok = false;
  try {
    const r = await fetch(`/api/studio/${encodeURIComponent(UID)}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: corpo,
      credentials: 'same-origin', redirect: 'manual', keepalive: corpo.length < 60000 });
    if (r.type === 'opaqueredirect' || r.status === 401 || r.status === 403) throw new Scaduto();
    if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.errore || `errore ${r.status}`); }
    for (const k of chiavi) if (tempoDi(k) === tempi[k]) sporchi.delete(k);
    ok = true;
    if (!sporchi.size) stato('salvato');
  } catch (e) {
    if (e instanceof Scaduto) { if (statoOra !== 'scaduto') avviso('Accesso al Mac scaduto. I segni restano qui; ricarica la pagina per salvarli sul Mac.', 9000, ['Ricarica', () => location.reload()]); stato('scaduto'); }
    else if (e instanceof TypeError) stato('locale');            // niente rete
    else stato('errore', e.message);
    diag('salva-errore', { tipo: e && e.constructor && e.constructor.name, msg: String(e && e.message || e).slice(0, 200) });
  } finally { inviando = false; }
  await salvaLocale();
  clearTimeout(riprovaT);
  if (sporchi.size) riprovaT = setTimeout(invia, ok ? 300 : 20000);
}
async function prendi() {
  const ctrl = new AbortController(), t = setTimeout(() => ctrl.abort(), 8000);
  try {
    const r = await fetch(`/api/studio/${encodeURIComponent(UID)}`, { credentials: 'same-origin', redirect: 'manual', signal: ctrl.signal, cache: 'no-store' });
    if (r.type === 'opaqueredirect' || r.status === 401 || r.status === 403) throw new Scaduto();
    if (!r.ok) throw new Error(`errore ${r.status}`);
    return await r.json();
  } finally { clearTimeout(t); }
}
// Prende dal Mac quello che è cambiato altrove; quello scritto qui e non ancora salvato resta.
function unisciDalMac(s) {
  let cambiati = false;
  D.postit = D.postit || {};
  for (const [g, pre] of [['superfici', 's|'], ['fogli', 'f|'], ['postit', 'n|']]) {
    for (const [k, v] of Object.entries(s[g] || {})) {
      if (sporchi.has(pre + k)) { const l = D[g][k]; if (l && v.t > l.t) { D[g][k] = v; sporchi.delete(pre + k); cambiati = true; } continue; }
      const l = D[g][k]; if (!l || v.t > (l.t || 0)) { D[g][k] = v; cambiati = true; }
    }
  }
  if (s.ultima && !sporchi.has('u') && (!D.ultima || s.ultima.t > D.ultima.t)) D.ultima = s.ultima;
  return cambiati;
}
async function caricaAppunti() {
  let locale = null;
  try { locale = await idb(); } catch (e) { /* niente archivio locale (navigazione privata?) */ }
  if (locale && locale.dati) { D = Object.assign({ superfici: {}, fogli: {}, ultima: null, postit: {} }, locale.dati); sporchi = new Set(locale.sporchi || []); }
  try {
    const s = await prendi();
    if (!locale) D = { superfici: s.superfici || {}, fogli: s.fogli || {}, ultima: s.ultima || null, postit: s.postit || {} };
    else {
      // quello che il Mac conosce già vale come salvato; il resto locale aspetta di essere inviato
      const daInviare = new Set(sporchi);
      for (const g of ['superfici', 'fogli', 'postit']) for (const k of Object.keys(D[g])) if (!(s[g] || {})[k] && !daInviare.has({ superfici: 's|', fogli: 'f|', postit: 'n|' }[g] + k)) delete D[g][k];
      unisciDalMac(s);
    }
    stato(sporchi.size ? 'salvo' : 'salvato');
    if (sporchi.size) setTimeout(invia, 500);
  } catch (e) {
    if (e instanceof Scaduto) stato('scaduto'); else stato('locale');
    if (!locale) avviso('Non riesco a leggere gli appunti dal Mac: quelli che scrivi ora restano qui e li passo appena torna.', 7000);
  }
}
async function aggiornaDalMac() {
  if (!pronto) return;
  let s; try { s = await prendi(); } catch (e) { return; }
  if (unisciDalMac(s)) { undo = []; redo = []; disegnaBase(sPag); impagina(); for (const id of nodi.keys()) ridisegnaNote(id); segni(); salvaLocale(); }
}
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden') { salvaLocale(); invia(); tSalvaLocale(); tInvia(); }
  else { invia(); aggiornaDalMac(); tInvia(); tAggiorna(); }
});
window.addEventListener('pagehide', () => { salvaLocale(); invia(); tSalvaLocale(); tInvia(); });
window.addEventListener('online', () => { invia(); tInvia(); });

/* ---------- modalità Focus: Avvia lettura, Pausa, Termina (dati in app/lettura.py) ---------- */
// La sessione vive su questo dispositivo (localStorage) e va intera al Mac a ogni cambiamento.
const LS_F = 'aba-lettura:' + UID, MAX_ABBANDONO = 12 * 3600e3;
let F = null, fInviaT = 0, fRiprovaT = 0, fTick = 0, fAvvisoFine = false, fAvvisoCompleto = false;
let COP = null;                                        // pagine già lette di questo articolo (tutte le letture finite)
const daCompletare = () => !!(COP && COP.letture && !COP.completo && COP.mancanti.length);
function intervalli(pagine) {                          // [4,5,6,9] -> 'pagine 5–7 e 10'
  const p = [...pagine].sort((a, b) => a - b); if (!p.length) return '';
  const pezzi = []; let da = p[0];
  p.forEach((a, i) => { const b = p[i + 1]; if (b !== a + 1) { pezzi.push(da === a ? `${da + 1}` : `${da + 1}–${a + 1}`); da = b; } });
  return (p.length === 1 ? 'pagina ' : 'pagine ') + (pezzi.length === 1 ? pezzi[0] : pezzi.slice(0, -1).join(', ') + ' e ' + pezzi[pezzi.length - 1]);
}
const leManca = m => (m.length === 1 ? 'Ti manca la ' : 'Ti mancano le ') + intervalli(m);
async function fCopertura() {
  try { const r = await fetch(`/api/lettura/copertura/${encodeURIComponent(UID)}`, { credentials: 'same-origin', cache: 'no-store' }); if (r.ok) COP = await r.json(); } catch (e) { /* senza rete: come un articolo nuovo */ }
  fEtichetta();
}
function fEtichetta() {
  const b = $('#f-avvia'), comp = daCompletare();
  $('#f-avvia-t').textContent = comp ? 'Completa lettura' : 'Avvia lettura';
  b.title = comp ? `${leManca(COP.mancanti)}: parto dalla prima` : 'Misura il tempo di lettura, le pause e le parole al minuto';
}
const viste = s => new Set(s.pagine_viste && s.pagine_viste.length ? s.pagine_viste : Array.from({ length: s.pagina_max - s.pagina_inizio + 1 }, (_, i) => s.pagina_inizio + i));
const contate = {};                                    // parole per pagina, per versione: { or: Promise<{pp, tot, bib}> }
const ora = () => Date.now();
const fPausaAperta = () => F && F.pause.length && F.pause[F.pause.length - 1].a == null ? F.pause[F.pause.length - 1] : null;
function fMisure(s = F, adesso = ora()) {
  const fine = s.fine || adesso, totale = Math.max(0, fine - s.inizio) / 1000;
  const pause = s.pause.filter(p => p.da < fine), durate = pause.map(p => Math.max(0, Math.min(p.a || fine, fine) - p.da) / 1000);
  const inPausa = durate.reduce((a, b) => a + b, 0), lettura = Math.max(0, totale - inPausa);
  let diFila = 0, da = s.inizio;
  for (const p of [...pause].sort((a, b) => a.da - b.da)) { diFila = Math.max(diFila, (p.da - da) / 1000); da = p.a || fine; }
  diFila = Math.max(diFila, (fine - da) / 1000);
  const ppm = s.parole && lettura >= 120 ? Math.round(s.parole / (lettura / 60)) : null;
  return { totale, lettura, inPausa, interruzioni: pause.length, diFila, ppm: ppm && ppm <= 900 ? ppm : null };
}
const orologio = sec => { sec = Math.max(0, Math.floor(sec)); const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60; return (h ? `${h}:${String(m).padStart(2, '0')}` : `${m}`) + `:${String(s).padStart(2, '0')}`; };
const durataUmana = sec => { sec = Math.round(sec); if (sec < 60) return `${sec} s`; if (sec < 3600) return `${Math.round(sec / 60)} min`; return `${Math.floor(sec / 3600)} h ${String(Math.floor(sec % 3600 / 60)).padStart(2, '0')} min`; };
const num = n => n == null ? '–' : Number(n).toLocaleString('it-IT');

// Le parole del PDF, pagina per pagina, senza la bibliografia (da «References» o «Bibliografia» in poi).
const RE_BIB = /^(references|reference list|bibliography|literature cited|works cited|riferimenti( bibliografici)?|bibliografia)\s*:?$/i;
const RE_PAROLA = /\p{L}[\p{L}\p{N}'’-]*/gu;
// La lingua del testo: conto le parole più frequenti dell'inglese e dell'italiano.
const SPIA_EN = new Set('the of and to in is that for with was were are this by from as be have which'.split(' '));
const SPIA_IT = new Set('il di che la per con del della non sono una gli le dei delle nel nella questo come anche più'.split(' '));
function contaParole(v) {
  if (!docs[v]) return Promise.resolve(null);
  if (!contate[v]) contate[v] = (async () => {
    const doc = docs[v], n = doc.numPages, pp = [], spie = { n: 0, en: 0, it: 0 };
    let bib = null;
    for (let i = 0; i < n; i++) {
      const tc = await (await doc.getPage(i + 1)).getTextContent();
      let parole = 0;
      for (const it of tc.items) {
        if (spie.n < 4000) for (const w of ((it.str || '').toLowerCase().match(RE_PAROLA) || [])) { spie.n++; if (SPIA_EN.has(w)) spie.en++; else if (SPIA_IT.has(w)) spie.it++; }
        const t = (it.str || '').trim();
        if (!t) continue;
        if (bib === null && i >= Math.floor(n * 0.4) && RE_BIB.test(t)) { bib = i; break; }
        parole += (t.match(RE_PAROLA) || []).length;
      }
      pp.push(parole);
      if (bib !== null) { while (pp.length < n) pp.push(0); break; }
      if (i % 3 === 2) await new Promise(r => setTimeout(r, 0));          // non bloccare la pagina
    }
    const lingua = spie.en + spie.it < 20 ? null : spie.en > spie.it * 1.5 ? 'en' : spie.it > spie.en * 1.5 ? 'it' : null;
    return { pp, tot: pp.reduce((a, b) => a + b, 0), bib, lingua };
  })().catch(() => null);
  return contate[v];
}

function fSalvaQui() { try { if (F) localStorage.setItem(LS_F, JSON.stringify(F)); else localStorage.removeItem(LS_F); } catch (e) { /* */ } }
function fCambiato(subito) {
  F.t = ora(); fSalvaQui();
  clearTimeout(fInviaT); fInviaT = setTimeout(fInvia, subito ? 0 : 800);
}
async function fInvia() {
  clearTimeout(fInviaT); clearTimeout(fRiprovaT);
  if (!F) return;
  const corpo = JSON.stringify(F), t = F.t, id = F.id;
  try {
    const r = await fetch('/api/lettura', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: corpo, credentials: 'same-origin', keepalive: true });
    if (!r.ok) { const j = await r.json().catch(() => ({})); diag('lettura-errore', { stato: r.status, msg: j.errore || '' }); if (r.status === 400) return; throw new Error(); }
    if (F && F.id === id && F.t === t) { F.inviata = t; fSalvaQui(); }
  } catch (e) { fRiprovaT = setTimeout(fInvia, 20000); }
}

function fMostra() {
  const attiva = F && F.stato !== 'finita';
  $('#f-avvia').hidden = !!attiva; $('#f-crono').hidden = !attiva;
  if (attiva) $('#f-tempo').textContent = orologio(fMisure().lettura);
  clearInterval(fTick);
  if (attiva) fTick = setInterval(() => {
    if (!F || F.stato === 'finita') return;
    $('#f-tempo').textContent = orologio(fMisure().lettura);
    if (F.stato === 'lettura') { F.sec[ver] = (F.sec[ver] || 0) + 1; F.ultimo = ora(); if (F.sec[ver] % 15 === 0) fSalvaQui(); }
    else { const p = fPausaAperta(); if (p) $('#fv-pausa').textContent = orologio((ora() - p.da) / 1000); }
  }, 1000);
}
function fVelo(html) {
  const v = $('#f-velo');
  if (!html) { v.hidden = true; v.querySelector('.fcarta').replaceChildren(); return; }
  v.querySelector('.fcarta').innerHTML = html; v.hidden = false;
}
async function avviaLettura() {
  if (F && F.stato !== 'finita') return;
  const comp = daCompletare();
  if (comp && !COP.mancanti.includes(pagina)) await vaiA(COP.mancanti[0]);     // si parte dalla prima pagina che manca
  F = { id: `l-${ora()}-${Math.random().toString(36).slice(2, 6)}`, uid: UID, versione: ver, t: ora(), inizio: ora(), fine: null, stato: 'lettura',
    pause: [], pagina_inizio: pagina, pagina_max: pagina, pagine_viste: [pagina], npag, finito: false, parole: null, parole_doc: null,
    completa: comp, sec: {}, ultimo: ora() };
  fAvvisoFine = false; fAvvisoCompleto = false; fCambiato(true); fMostra();
  avviso(comp ? `Completa lettura: ${leManca(COP.mancanti).toLowerCase()}. Buona concentrazione!`
    : pagina > 0 ? `Lettura avviata da pagina ${pagina + 1}. Buona concentrazione!` : 'Lettura avviata. Buona concentrazione!', comp ? 5000 : 3000);
  diag('lettura', { fase: 'avvio', versione: ver, pagina });
  setTimeout(() => contaParole(ver), 1500);
}
function pausaLettura(motivo = 'pausa') {
  if (!F || F.stato !== 'lettura') return;
  F.pause.push({ da: ora(), a: null, motivo }); F.stato = 'pausa'; fCambiato(motivo === 'uscita');
  fVeloPausa();
}
function fVeloPausa() {
  const p = fPausaAperta(); if (!p) return;
  const n = F.pause.length, m = fMisure();
  fVelo(`<div class="sopra">${p.motivo === 'uscita' ? 'Sei uscito dalla lettura' : 'Lettura in pausa'}</div>
    <h2>Interruzione n. ${n}</h2>
    <div class="grande" id="fv-pausa">${orologio((ora() - p.da) / 1000)}</div>
    <p>Finora hai letto per ${durataUmana(m.lettura)}. Il tempo di pausa non conta come lettura.</p>
    <div class="azioni"><button type="button" class="btn primario" id="fv-riprendi">Riprendi la lettura</button>
    <button type="button" class="btn" id="fv-termina">Termina qui</button></div>`);
  $('#fv-riprendi').onclick = riprendiLettura; $('#fv-termina').onclick = terminaLettura;
}
function riprendiLettura() {
  const p = fPausaAperta(); if (!F || !p) return;
  p.a = ora(); F.stato = 'lettura'; F.ultimo = ora(); fCambiato(); fVelo(null);
  diag('lettura', { fase: 'ripresa', pausa_s: Math.round((p.a - p.da) / 1000) });
}
async function chiudiSessione(automatico) {
  // Se finisci durante una pausa, quella pausa non è un'interruzione: è la fine della lettura.
  const p = fPausaAperta();
  if (p) { F.pause.pop(); F.fine = p.da; } else F.fine = F.fine || ora();
  F.stato = 'finita'; F.chiusa = automatico ? 'automatico' : 'io';
  const v = (F.sec.it || 0) > (F.sec.or || 0) && docs.it ? 'it' : (F.sec.or || 0) || !docs.it ? 'or' : F.versione;
  F.versione = v;
  const c = await contaParole(v), qui = viste(F);
  if (c && c.tot) { F.parole = [...qui].reduce((a, n) => a + (c.pp[n] || 0), 0); F.parole_doc = c.tot; }
  // fin dove serve leggere: fino alla bibliografia (la sua pagina conta se prima del titolo c'è ancora testo)
  F.ultima_utile = c && c.bib != null ? Math.max(0, (c.pp[c.bib] || 0) > 40 ? c.bib : c.bib - 1) : F.npag - 1;
  const ultima = Math.min(F.ultima_utile, COP && COP.letture ? COP.ultima : F.ultima_utile);
  const lette = new Set([...(COP && COP.lette || []), ...qui]);
  F.mancanti = Array.from({ length: ultima + 1 }, (_, i) => i).filter(i => !lette.has(i));
  F.finito = !F.mancanti.length;
  F.lingua = (c && c.lingua) || (v === 'it' ? 'it' : 'en');
  fCambiato(true);
}
async function terminaLettura() {
  if (!F || F.stato === 'finita') return;
  clearInterval(fTick);
  fVelo('<div class="sopra">Fine della lettura</div><h2>Conto le parole…</h2><p><span class="rotella"></span></p>');
  await chiudiSessione(false);
  const s = F, m = fMisure(s);
  diag('lettura', { fase: 'fine', lettura_s: Math.round(m.lettura), pause: m.interruzioni, parole: s.parole, ppm: m.ppm });
  const pagine = viste(s).size;
  fVelo(`<div class="sopra">Lettura finita · in ${s.lingua === 'it' ? 'italiano' : 'inglese'}</div>
    <h2>${durataUmana(m.lettura)} di lettura</h2>
    <div class="fdati">
      <div><b>${m.ppm ? num(m.ppm) : '–'}</b><span>parole al minuto</span></div>
      <div><b>${num(s.parole)}</b><span>parole lette${s.parole_doc && s.parole !== s.parole_doc ? ` su ${num(s.parole_doc)}` : ''}</span></div>
      <div><b>${m.interruzioni}</b><span>${m.interruzioni === 1 ? 'interruzione' : 'interruzioni'}${m.interruzioni ? ` · ${durataUmana(m.inPausa)} in tutto` : ''}</span></div>
      <div><b>${durataUmana(m.diFila)}</b><span>il tratto più lungo senza fermarti</span></div>
      <div class="pieno"><b>${pagine} ${pagine === 1 ? 'pagina' : 'pagine'}</b><span>${s.completa && s.finito ? 'Articolo completato: ora risulta letto per intero'
        : s.finito ? 'tutto l\'articolo (la bibliografia non conta)' : `${leManca(s.mancanti)}: le ritrovi in «Da completare» e col tasto Completa lettura`}</span></div>
    </div>
    ${!s.parole ? '<p>Questo PDF non ha testo leggibile (forse è una scansione): il tempo è salvato, le parole al minuto no.</p>' : !m.ppm && m.lettura < 120 ? '<p>Le parole al minuto si calcolano sulle letture di almeno 2 minuti.</p>' : ''}
    <label class="finito"><input type="checkbox" id="fv-finito"${s.finito ? ' checked' : ''}> Ho finito l'articolo</label>
    <div class="azioni"><button type="button" class="btn primario" id="fv-ok">Fatto</button>
      <a class="btn" href="/studio/dati">Vedi tutti i tuoi dati di lettura</a>
      <button type="button" class="btn leggero" id="fv-scarta">Non contarla: l'ho avviata per sbaglio</button></div>`);
  $('#fv-finito').onchange = e => { F.finito = e.target.checked; fCambiato(true); };
  const aggiornaCopertura = () => {               // le pagine di questa lettura ora contano come lette
    const lette = new Set([...(COP && COP.lette || []), ...viste(s)]);
    COP = { ...(COP || {}), letture: ((COP && COP.letture) || 0) + 1, lette: [...lette], ultima: s.ultima_utile, mancanti: s.finito ? [] : s.mancanti, completo: !!s.finito };
    fEtichetta();
  };
  $('#fv-ok').onclick = () => { aggiornaCopertura(); fVelo(null); F = null; fSalvaQui(); fMostra(); };
  $('#fv-scarta').onclick = () => { F.stato = 'scartata'; fCambiato(true); fVelo(null); F = null; fSalvaQui(); fMostra(); avviso('Lettura scartata', 2500); };
  fMostra();
}
function focusPagina() {
  if (!F || F.stato === 'finita' || pagina < 0) return;
  if (npag) F.npag = Math.max(F.npag || 0, npag);
  F.pagine_viste = F.pagine_viste || [...viste(F)];
  if (!F.pagine_viste.includes(pagina)) {
    F.pagine_viste.push(pagina); fCambiato();
    if (F.completa && COP && !fAvvisoCompleto && COP.mancanti.every(n => F.pagine_viste.includes(n))) {
      fAvvisoCompleto = true; fAvvisoFine = true;
      avviso('Hai aperto tutte le pagine che mancavano. Quando hai finito di leggerle tocca Termina.', 7000, ['Termina', terminaLettura]);
    }
  }
  if (pagina > F.pagina_max) {
    F.pagina_max = pagina; fCambiato();
    if (pagina >= npag - 1 && !fAvvisoFine) { fAvvisoFine = true; avviso('Ultima pagina. Quando hai finito tocca Termina.', 6000, ['Termina', terminaLettura]); }
  }
}
// Uscire dall'app (o chiudere l'iPad) durante la lettura conta come interruzione.
document.addEventListener('visibilitychange', () => {
  if (!F) return;
  if (document.visibilityState === 'hidden') { if (F.stato === 'lettura') pausaLettura('uscita'); fSalvaQui(); fInvia(); }
  else if (F.stato === 'pausa') fVeloPausa();
});
window.addEventListener('pagehide', () => { if (F && F.stato === 'lettura') pausaLettura('uscita'); fSalvaQui(); });
// Al ritorno sull'articolo: una lettura lasciata a metà riprende (in pausa); dopo 12 ore si chiude da sola.
async function fRipristina() {
  let s = null;
  try { s = JSON.parse(localStorage.getItem(LS_F) || 'null'); } catch (e) { s = null; }
  if (!s || s.uid !== UID) return;
  F = s; F.sec = F.sec || {}; F.pagine_viste = F.pagine_viste || [...viste(F)];
  if (F.stato === 'finita') { if (F.inviata !== F.t) fInvia(); F = null; fSalvaQui(); return; }
  if (F.stato === 'lettura') { F.pause.push({ da: F.ultimo || F.t, a: null, motivo: 'uscita' }); F.stato = 'pausa'; }
  const p = fPausaAperta();
  if (p && ora() - p.da > MAX_ABBANDONO) {
    await chiudiSessione(true);
    avviso(`La lettura lasciata a metà (${durataUmana(fMisure().lettura)}) è stata chiusa e salvata nei tuoi dati.`, 7000);
    F = null; fSalvaQui(); fMostra(); return;
  }
  fCambiato(); fMostra(); fVeloPausa();
}
$('#f-avvia').onclick = avviaLettura;
$('#f-pausa').onclick = () => pausaLettura('pausa');
$('#f-fine').onclick = terminaLettura;
$('#f-velo').addEventListener('pointerdown', e => e.stopPropagation());

/* ---------- taccuino: note di testo per articolo (dati in app/taccuino.py) ---------- */
// Si scrive con la tastiera o con la Pencil: nei campi di testo l'iPad trasforma la scrittura a mano in testo (Scribble).
// Per questo il pannello NON ha i gestori touch/pointer delle tele, che con la Pencil fanno preventDefault.
const TIPI = { idea: 'Idea per un post', dubbio: 'Dubbio', pratica: 'Esempio dalla pratica', collegamento: 'Collegamento', definizione: 'Definizione' };
const RE_HASH = /(^|[^\p{L}\p{N}_&/])#([\p{L}][\p{L}\p{N}_-]{1,48})/gu;
const tacLista = $('#tac-lista'), tacTesto = $('#tac-testo');
let TN = {}, tSporchi = new Set(), TARG = [], tPronto = false;
let tBozza = { tipo: '', citazione: null };           // la nota che si sta scrivendo in basso
let tModifica = null;                                 // id della nota aperta per la modifica
let tInviaT = 0, tRiprovaT = 0, tInviando = false;
const LS_BOZZA = 'aba-taccuino-bozza:' + UID;
const esc = x => String(x == null ? '' : x).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const noteVive = () => Object.entries(TN).filter(([, n]) => n && !n.via);
const noteDiPagina = n => noteVive().filter(([, v]) => v.pagina === n);
const nuovoId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
const hashtagDi = t => [...String(t || '').matchAll(RE_HASH)].map(m => m[2].replace(/[_-]/g, ' '));
const conHashtag = t => esc(t).replace(/(^|[^\p{L}\p{N}_&/])#([\p{L}][\p{L}\p{N}_-]{1,48})/gu, '$1<span class="h">#$2</span>');
function quando(t) {
  const s = (Date.now() - t) / 1000;
  if (s < 90) return 'adesso';
  if (s < 3600) return `${Math.round(s / 60)} min fa`;
  const d = new Date(t), oggi = new Date();
  if (d.toDateString() === oggi.toDateString()) return d.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });
  return d.toLocaleDateString('it-IT', { day: 'numeric', month: 'short' });
}

/* le schede del pannello: Note | Foglio a mano (sola lettura, solo se ce n'è almeno uno) */
const pagineConFoglio = () => Object.entries(D.superfici).filter(([k, v]) => k.startsWith('s:') && v && v.tratti && v.tratti.length).map(([k]) => +k.slice(2)).sort((a, b) => a - b);
function scheda(quale) {
  const mano = quale === 'mano' && pagineConFoglio().length > 0;
  P.scheda = mano ? 'mano' : 'note'; salvaPref();
  $('#sc-note').setAttribute('aria-selected', String(!mano)); $('#sc-mano').setAttribute('aria-selected', String(mano));
  $('#tac').hidden = mano; shb.hidden = !mano;
  if (mano) { impagina(); infoMano(); }
}
$('#sc-note').onclick = () => scheda('note');
$('#sc-mano').onclick = () => scheda('mano');
function infoMano() {
  const pp = pagineConFoglio(), qui = pp.includes(pagina);
  $('#sc-mano').hidden = !pp.length;
  if (!pp.length && P.scheda === 'mano') scheda('note');
  $('#paper').hidden = !qui;
  $('#mano-info').textContent = qui ? 'Il foglio a mano di questa pagina, in sola lettura. Le note nuove vanno nel taccuino.'
    : 'Su questa pagina non c\'è un foglio a mano.';
  $('#mano-pagine').innerHTML = pp.length ? 'Fogli a mano alle pagine ' + pp.map(n => `<button type="button" class="n-pag" data-vai="${n}"${n === pagina ? ' aria-current="page"' : ''}>${n + 1}</button>`).join(' ') : '';
}
$('#mano-pagine').addEventListener('click', e => { const b = e.target.closest('[data-vai]'); if (b) vaiA(+b.dataset.vai); });

/* disegno delle note */
function chipTipo(n) {
  if (n.tipo && TIPI[n.tipo]) return `<span class="n-tipo t-${n.tipo}">${TIPI[n.tipo]}</span>`;
  return n.citazione ? '<span class="n-tipo t-cit">Citazione</span>' : '';
}
function cartaNota(id, n) {
  if (id === tModifica) return editorNota(id, n);
  const hs = hashtagDi(n.testo).map(h => `<span class="n-hash">#${esc(h)}</span>`).join('');
  return `<article class="nota${n.pagina === pagina ? ' qui' : ''}" data-id="${id}" tabindex="0" aria-label="Nota a pagina ${n.pagina + 1}: tocca per modificarla">
    <div class="n-cap"><button type="button" class="n-pag" data-vai="${n.pagina}" aria-label="Vai a pagina ${n.pagina + 1}">p. ${n.pagina + 1}</button>${chipTipo(n)}${hs}<span class="n-ora">${quando(n.creata || n.t)}</span></div>
    ${n.citazione ? `<blockquote>«${esc(n.citazione.testo)}»</blockquote>` : ''}
    ${n.testo ? `<div class="n-testo">${conHashtag(n.testo)}</div>` : ''}
  </article>`;
}
function bottoniTipo(attivo) {
  return Object.entries(TIPI).map(([k, v]) => `<button type="button" class="tt t-${k}" data-tipo="${k}" aria-pressed="${k === attivo}">${v}</button>`).join('');
}
function editorNota(id, n) {
  return `<article class="nota modifica" data-id="${id}">
    <div class="n-cap"><button type="button" class="n-pag" data-vai="${n.pagina}">p. ${n.pagina + 1}</button><span class="n-ora">in modifica</span></div>
    ${n.citazione ? `<blockquote>«${esc(n.citazione.testo)}»</blockquote>` : ''}
    <textarea class="n-edit" rows="3" aria-label="Testo della nota" autocapitalize="sentences">${esc(n.testo)}</textarea>
    <div class="tac-tipi">${bottoniTipo(n.tipo)}</div>
    <div class="tac-piede"><button type="button" class="btn n-elimina">Elimina</button><button type="button" class="btn primario n-fatto">Fatto</button></div>
  </article>`;
}
function ordinate() {
  return noteVive().sort(([, a], [, b]) => (a.pagina - b.pagina) || ((a.creata || a.t) - (b.creata || b.t)));
}
function disegnaTaccuino() {
  const tutte = ordinate();
  $('#tac-n').textContent = tutte.length ? ` · ${tutte.length}` : '';
  const hs = new Map();
  for (const [, n] of tutte) for (const h of hashtagDi(n.testo)) if (!TARG.some(a => a.toLowerCase() === h.toLowerCase())) hs.set(h.toLowerCase(), h);
  $('#tac-arg').innerHTML = (TARG.length || hs.size) ? '<span class="et">Argomenti</span>' + TARG.map(a => `<a class="arg" href="/studio/taccuino?argomento=${encodeURIComponent(a)}">${esc(a)}</a>`).join('')
    + [...hs.values()].map(h => `<a class="arg h" href="/studio/taccuino?argomento=${encodeURIComponent(h)}">#${esc(h)}</a>`).join('') : '';
  tacLista.innerHTML = tutte.length ? tutte.map(([id, n]) => cartaNota(id, n)).join('')
    : `<div class="tac-vuoto"><b>Ancora nessuna nota su questo articolo</b><span>Scrivi qui sotto: ogni nota ricorda la pagina su cui sei. Per citare un passaggio, evidenzialo e tocca «Cita nel taccuino».</span></div>`;
  const ed = tacLista.querySelector('.n-edit');
  if (ed) { ed.focus({ preventScroll: true }); ed.setSelectionRange(ed.value.length, ed.value.length); ed.closest('.nota').scrollIntoView({ block: 'nearest' }); }
  segni();
}
function tacPagina() {
  $('#tac-dove').innerHTML = `Sarà segnata a p. ${(tBozza.citazione ? tBozza.citazione.pagina : pagina) + 1} · scrivi <b>#argomento</b> per legarla a un tema`;
  if (!tModifica) {
    tacLista.querySelectorAll('.nota').forEach(el => { const n = TN[el.dataset.id]; el.classList.toggle('qui', !!n && n.pagina === pagina); });
    const prima = tacLista.querySelector('.nota.qui');
    if (prima && P.foglio && document.activeElement !== tacTesto) prima.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }
  if (P.scheda === 'mano') infoMano();
}

/* la nota nuova, in basso */
function disegnaBozza() {
  $('#tac-tipi').innerHTML = bottoniTipo(tBozza.tipo);
  const c = tBozza.citazione;
  $('#tac-cit').hidden = !c;
  $('#tac-cit-t').textContent = c ? `«${c.testo}» (p. ${c.pagina + 1})` : '';
  tacPagina();
  tacAttivo();
}
function salvaBozza() {
  try { localStorage.setItem(LS_BOZZA, JSON.stringify({ testo: tacTesto.value, ...tBozza })); } catch (e) { /* */ }
}
$('#tac-tipi').addEventListener('click', e => {
  const b = e.target.closest('[data-tipo]'); if (!b) return;
  tBozza.tipo = tBozza.tipo === b.dataset.tipo ? '' : b.dataset.tipo; disegnaBozza(); salvaBozza();
});
$('#tac-cit-via').onclick = () => { tBozza.citazione = null; disegnaBozza(); salvaBozza(); };
tacTesto.addEventListener('input', () => { salvaBozza(); allungaCampo(tacTesto); });
// i tipi di nota compaiono quando si scrive: a riposo il taccuino lascia più spazio alle note
const tacAttivo = () => $('#tac-scrivi').classList.toggle('attivo', document.activeElement === tacTesto || !!tacTesto.value.trim() || !!tBozza.citazione || !!tBozza.tipo);
$('#tac-scrivi').addEventListener('focusin', tacAttivo);
$('#tac-scrivi').addEventListener('focusout', () => setTimeout(tacAttivo, 150));
tacTesto.addEventListener('input', tacAttivo);
tacTesto.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); aggiungiNota(); } });
function allungaCampo(t) { t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight + 2, Math.max(120, sheet.clientHeight * 0.45)) + 'px'; }
$('#tac-salva').onclick = () => aggiungiNota();
function aggiungiNota() {
  const testo = tacTesto.value.trim(), c = tBozza.citazione;
  if (!testo && !c) { avviso('Scrivi qualcosa nella nota (o cita un passaggio evidenziato)'); tacTesto.focus(); return; }
  const id = nuovoId(), ora = Date.now();
  TN[id] = { testo, pagina: c ? c.pagina : pagina, tipo: tBozza.tipo, citazione: c ? { testo: c.testo, versione: c.versione } : null, creata: ora, t: ora };
  tCambiato(id);
  tacTesto.value = ''; tacTesto.style.height = ''; tBozza = { tipo: '', citazione: null };
  try { localStorage.removeItem(LS_BOZZA); } catch (e) { /* */ }
  disegnaBozza(); disegnaTaccuino();
  const el = tacLista.querySelector(`[data-id="${id}"]`); if (el) { el.classList.add('nuova'); el.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }
}

/* toccare una nota: vai alla pagina, oppure aprila per modificarla */
tacLista.addEventListener('click', e => {
  const v = e.target.closest('[data-vai]');
  if (v) { e.stopPropagation(); vaiA(+v.dataset.vai); return; }
  const art = e.target.closest('.nota'); if (!art) return;
  const id = art.dataset.id;
  if (art.classList.contains('modifica')) {
    const tb = e.target.closest('[data-tipo]');
    if (tb) { const n = TN[id]; n.tipo = n.tipo === tb.dataset.tipo ? '' : tb.dataset.tipo; n.t = Date.now(); tCambiato(id); art.querySelectorAll('[data-tipo]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tipo === n.tipo))); return; }
    if (e.target.closest('.n-fatto')) { chiudiModifica(); return; }
    if (e.target.closest('.n-elimina')) { eliminaNota(id); return; }
    return;
  }
  if (window.getSelection && String(window.getSelection()).length) return;   // stava selezionando del testo
  if (tModifica) chiudiModifica(true);
  tModifica = id; disegnaTaccuino();
});
tacLista.addEventListener('keydown', e => { const a = e.target.closest('.nota:not(.modifica)'); if (a && e.key === 'Enter') a.click(); });
tacLista.addEventListener('input', e => {
  if (!e.target.classList.contains('n-edit')) return;
  const n = TN[tModifica]; if (!n) return;
  n.testo = e.target.value; n.t = Date.now(); tCambiato(tModifica); allungaCampo(e.target);
});
function chiudiModifica(zitto) {
  const id = tModifica; tModifica = null;
  const n = TN[id];
  if (n && !n.via && !n.testo.trim() && !n.citazione) { eliminaNota(id); return; }   // svuotata: è come eliminarla
  if (!zitto) disegnaTaccuino();
}
function eliminaNota(id) {
  const prima = TN[id]; if (!prima) return;
  TN[id] = { via: true, t: Date.now() }; tCambiato(id);
  tModifica = null; disegnaTaccuino();
  avviso('Nota eliminata', 6000, ['Annulla', () => { TN[id] = Object.assign({}, prima, { t: Date.now() }); tCambiato(id); disegnaTaccuino(); }]);
}

/* «Cita»: il testo sotto un passaggio evidenziato (pdf.js dà le parole con la loro posizione) */
let citaOra = null;                                   // { tratto, x, y } in punti PDF
function trattiHl() { return tratti(`p:${ver}:${pagina}`).filter(s => s.t === 'hl'); }
function vicinoA(q, s, extra = 0) {
  const p = s.p;
  for (let i = 0; i < p.length; i++) if (distSeg(q, p[i], p[Math.min(i + 1, p.length - 1)]) < s.w / 2 + extra) return true;
  return false;
}
function bordi(s) {
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (const [x, y] of s.p) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  return { x0: x0 - s.w / 2, y0: y0 - s.w / 2, x1: x1 + s.w / 2, y1: y1 + s.w / 2 };
}
// Un passaggio su più righe sono spesso più tratti: prendo anche quelli dello stesso colore attaccati sopra e sotto.
function passaggio(s0) {
  const tutti = trattiHl().filter(s => s.c === s0.c), dentro = new Set([s0]);
  let b = bordi(s0), cresce = true;
  while (cresce) {
    cresce = false;
    for (const s of tutti) {
      if (dentro.has(s)) continue;
      const c = bordi(s), gap = Math.max(c.y0 - b.y1, b.y0 - c.y1), sopra = Math.min(c.x1, b.x1 + 40) - Math.max(c.x0, b.x0 - 40);
      if (gap < s.w * 0.9 && sopra > 0) { dentro.add(s); b = { x0: Math.min(b.x0, c.x0), y0: Math.min(b.y0, c.y0), x1: Math.max(b.x1, c.x1), y1: Math.max(b.y1, c.y1) }; cresce = true; }
    }
  }
  return [...dentro];
}
async function testoSotto(strokes) {
  const pg = await docs[ver].getPage(pagina + 1), vp = pg.getViewport({ scale: 1 }), tc = await pg.getTextContent();
  const parole = [];
  for (const it of tc.items) {
    if (!it.str || !it.str.trim()) { if (it.hasEOL && parole.length) parole[parole.length - 1].fine = true; continue; }
    const m = pdfjs.Util.transform(vp.transform, it.transform), h = Math.hypot(m[2], m[3]) || 10;
    if (Math.abs(m[1]) > Math.abs(m[0]) * 0.2) continue;               // testo ruotato: lo salto
    const w = it.width * vp.scale, L = it.str.length, y = m[5] - h * 0.32;
    let i = 0;
    for (const pz of it.str.split(/(\s+)/)) {
      if (pz && !/^\s+$/.test(pz)) {
        const cx = m[4] + w * (i + pz.length / 2) / L;
        if (strokes.some(s => vicinoA([cx, y], s, h * 0.3))) parole.push({ t: pz, fine: false });
        else if (parole.length) parole[parole.length - 1].stacco = true;
      }
      i += pz.length;
    }
    if (it.hasEOL && parole.length) parole[parole.length - 1].fine = true;
  }
  let out = '';
  parole.forEach((p, i) => {
    const prima = parole[i - 1];
    if (!prima) out = p.t;
    else if (prima.fine && /[\p{L}]-$/u.test(prima.t) && /^\p{Ll}/u.test(p.t)) out = out.slice(0, -1) + p.t;   // parola spezzata a fine riga
    else out += (prima.stacco ? ' … ' : ' ') + p.t;
  });
  return out.replace(/\s+/g, ' ').trim();
}
function posizionaCita() {
  const el = $('#cita-pop'); if (!citaOra || el.hidden) return;
  const k = vista.w / dim.w;
  const x = vista.x + citaOra.x * k, y = vista.y + citaOra.y * k;
  const w = el.offsetWidth || 190, W = stage.clientWidth;
  el.style.left = Math.max(8, Math.min(W - w - 8, x - w / 2)) + 'px';
  el.style.top = Math.max(8, y - 54) + 'px';
}
let citaT = 0;
function mostraCita(s, breve) {
  const b = bordi(s);
  citaOra = { tratto: s, x: (b.x0 + b.x1) / 2, y: b.y0 };
  const el = $('#cita-pop'); el.hidden = false; posizionaCita();
  clearTimeout(citaT); if (breve) citaT = setTimeout(nascondiCita, 6000);
}
function nascondiCita() { clearTimeout(citaT); citaOra = null; const el = $('#cita-pop'); if (el) el.hidden = true; }
function citaAlTocco(cx, cy) {
  const r = sPag.el.getBoundingClientRect(); if (!r.width) return false;
  const q = [(cx - r.left) / sPag.k, (cy - r.top) / sPag.k];
  const s = trattiHl().reverse().find(s => vicinoA(q, s, 4));
  if (!s) { if (citaOra) { nascondiCita(); return true; } return false; }
  mostraCita(s, false); return true;
}
stage.addEventListener('pointerdown', e => { if (citaOra && !e.target.closest('.cita-pop') && e.pointerType !== 'pen') nascondiCita(); }, true);
$('#cita-b').onclick = async () => {
  if (!citaOra) return;
  const s = citaOra.tratto, v = ver, n = pagina; nascondiCita();
  let testo = '';
  try { testo = await testoSotto(passaggio(s)); } catch (e) { diag('cita-errore', { msg: String(e && e.message || e).slice(0, 200) }); }
  if (!testo) { avviso('Sotto questo evidenziato non trovo testo da copiare (forse è una figura o una pagina scansionata). Scrivi la nota a mano.', 7000); }
  else tBozza.citazione = { testo: testo.slice(0, 3900), versione: v, pagina: n };
  if (!P.foglio) foglio(true);
  scheda('note'); disegnaBozza(); salvaBozza();
  setTimeout(() => { tacTesto.focus({ preventScroll: true }); $('#tac-scrivi').scrollIntoView({ block: 'nearest' }); }, 60);
};

/* salvataggio: subito su questo dispositivo, poi sul Mac (come i segni) */
const tChiave = UID + '|taccuino';
async function tIdb(valore) {
  const d = await db();
  return conTempo(new Promise((ok, ko) => {
    const tx = d.transaction(NEGOZIO, valore === undefined ? 'readonly' : 'readwrite'), st = tx.objectStore(NEGOZIO);
    const r = valore === undefined ? st.get(tChiave) : st.put(valore, tChiave);
    tx.oncomplete = () => ok(r.result); tx.onerror = () => ko(tx.error); tx.onabort = () => ko(tx.error);
  }), IDB_MAX_MS, 'archivio');
}
let tLocaleT = 0;
async function tSalvaLocale() { clearTimeout(tLocaleT); try { await tIdb({ note: TN, sporchi: [...tSporchi], quando: Date.now() }); } catch (e) { /* */ } }
function tCambiato(id) {
  tSporchi.add(id);
  clearTimeout(tLocaleT); tLocaleT = setTimeout(tSalvaLocale, 300);
  clearTimeout(tInviaT); tInviaT = setTimeout(tInvia, 900);
  if (statoOra !== 'locale' && statoOra !== 'scaduto') stato('salvo');
}
async function tInvia() {
  clearTimeout(tInviaT);
  if (tInviando || !tSporchi.size || !tPronto) return;
  tInviando = true;
  const ids = [...tSporchi], tempi = Object.fromEntries(ids.map(k => [k, TN[k] && TN[k].t]));
  const corpo = JSON.stringify({ note: Object.fromEntries(ids.filter(k => TN[k]).map(k => [k, TN[k]])) });
  let ok = false;
  try {
    const r = await fetch(`/api/taccuino/${encodeURIComponent(UID)}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: corpo,
      credentials: 'same-origin', redirect: 'manual', keepalive: corpo.length < 60000 });
    if (r.type === 'opaqueredirect' || r.status === 401 || r.status === 403) throw new Scaduto();
    if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.errore || `errore ${r.status}`); }
    for (const k of ids) if ((TN[k] && TN[k].t) === tempi[k]) tSporchi.delete(k);
    ok = true;
    if (!tSporchi.size && !sporchi.size) stato('salvato');
  } catch (e) {
    if (e instanceof Scaduto) stato('scaduto');
    else if (e instanceof TypeError) stato('locale');
    else stato('errore', e.message);
    diag('taccuino-errore', { msg: String(e && e.message || e).slice(0, 200) });
  } finally { tInviando = false; }
  await tSalvaLocale();
  clearTimeout(tRiprovaT);
  if (tSporchi.size) tRiprovaT = setTimeout(tInvia, ok ? 300 : 20000);
}
async function tPrendi() {
  const ctrl = new AbortController(), t = setTimeout(() => ctrl.abort(), 8000);
  try {
    const r = await fetch(`/api/taccuino/${encodeURIComponent(UID)}`, { credentials: 'same-origin', redirect: 'manual', signal: ctrl.signal, cache: 'no-store' });
    if (r.type === 'opaqueredirect' || !r.ok) throw new Error(`errore ${r.status}`);
    return await r.json();
  } finally { clearTimeout(t); }
}
function tUnisci(s) {
  let cambiate = false;
  for (const [k, v] of Object.entries(s.note || {})) {
    const l = TN[k];
    if (!l || v.t > (l.t || 0)) { if (k === tModifica) continue; TN[k] = v; tSporchi.delete(k); cambiate = true; }
  }
  if (Array.isArray(s.argomenti)) TARG = s.argomenti;
  return cambiate;
}
async function tCarica() {
  try { const b = JSON.parse(localStorage.getItem(LS_BOZZA) || 'null'); if (b) { tacTesto.value = b.testo || ''; tBozza = { tipo: b.tipo || '', citazione: b.citazione || null }; } } catch (e) { /* */ }
  disegnaBozza();
  try { const l = await tIdb(); if (l && l.note) { TN = l.note; tSporchi = new Set(l.sporchi || []); } } catch (e) { /* niente archivio locale */ }
  try { tUnisci(await tPrendi()); } catch (e) { /* senza rete: restano le note di qui */ }
  tPronto = true;
  disegnaTaccuino();
  if (tSporchi.size) setTimeout(tInvia, 500);
}
async function tAggiorna() {
  if (!tPronto || document.activeElement && document.activeElement.closest && document.activeElement.closest('.tac')) return;
  try { if (tUnisci(await tPrendi())) { disegnaTaccuino(); tSalvaLocale(); } } catch (e) { /* */ }
}

/* ---------- avvio ---------- */
function registraOperaio() {
  if (!window.__sulMac && 'serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => { /* WebView del Mac: niente copie senza rete */ });
}
async function avvia() {
  disegnaColori(); tocco();
  $('#dito').checked = !!P.dito;
  $('#foglio').setAttribute('aria-pressed', String(!!P.foglio)); sheet.inert = !P.foglio;
  $('#affianca').setAttribute('aria-pressed', String(!!P.affianca));
  messaggio('Apro il PDF…', '', { rotella: true });
  diag('avvio', { schermo: `${innerWidth}x${innerHeight}@${devicePixelRatio}`, home: navigator.standalone === true, operaio: !!(navigator.serviceWorker && navigator.serviceWorker.controller),
    stilo_touch: STILO_TOUCH, coalesced: typeof PointerEvent !== 'undefined' && 'getCoalescedEvents' in PointerEvent.prototype, tocchi: navigator.maxTouchPoints, rete: navigator.onLine });
  registraOperaio();
  try { if (navigator.storage && navigator.storage.persist) navigator.storage.persist(); } catch (e) { /* */ }
  // se qualcosa resta appeso, nel registro resta scritto dove (prima finiva tutto su «Apro il PDF…» senza tracce)
  const fasi = { appunti: 'in corso', pdf: 'in corso', pagina: 'attesa' };
  const sentinella = setTimeout(() => { if (!pronto || fasi.pagina !== 'fatta') diag('bloccato', { ...fasi, secondi: 12 }); }, 12000);
  tCarica();
  const [, pdf] = await Promise.allSettled([caricaAppunti().finally(() => { fasi.appunti = 'fatta'; }),
                                            apriPdf('or').finally(() => { fasi.pdf = 'fatta'; })]);
  if (pdf.status === 'rejected') { erroreApertura(pdf.reason); return; }
  docs.or = pdf.value;
  const u = D.ultima || {};
  let v = location.hash === '#it' ? 'it' : location.hash === '#or' ? 'or' : (u.versione || 'or');
  if (v === 'it' && HA_IT) { try { docs.it = await apriPdf('it'); } catch (e) { v = 'or'; avviso('Non riesco ad aprire la versione italiana: apro l\'originale.', 5000); } }
  else v = 'or';
  ver = v; npag = docs[v].numPages;
  pagina = -1; pronto = true;
  fasi.pagina = 'in corso';
  const pChiesta = +new URLSearchParams(location.search).get('pagina') || 0;   // dalla pagina Taccuino: «p. 4»
  await vaiA(Math.max(0, Math.min(npag - 1, pChiesta ? pChiesta - 1 : +u.pagina || 0)), true);
  fasi.pagina = 'fatta'; clearTimeout(sentinella);
  infoMano(); if (P.scheda === 'mano') scheda('mano');
  nascondiMessaggio();
  fRipristina();
  fCopertura().then(() => {
    if (new URLSearchParams(location.search).get('completa') !== '1' || !daCompletare() || (F && F.stato !== 'finita')) return;
    vaiA(COP.mancanti[0]);
    avviso(`${leManca(COP.mancanti)}. Tocca «Completa lettura» quando inizi.`, 7000, ['Completa lettura', avviaLettura]);
  });
  if (HA_IT && !docs[altra(ver)]) {            // l'altra versione, in sottofondo: così il tasto IT/EN è immediato
    const a = altra(ver);
    apriPdf(a, { zitto: true }).then(doc => { if (!docs[a]) docs[a] = doc; rendiPresto(); }).catch(() => { /* la apro quando serve */ });
  }
  try {
    if (!localStorage.getItem('aba-studio-visto')) {
      localStorage.setItem('aba-studio-visto', '1');
      setTimeout(() => avviso('Scrivi con la Pencil (o col mouse). Il taccuino si apre con la linguetta a destra.', 6000), 500);
    }
  } catch (e) { /* */ }
}
avvia();
