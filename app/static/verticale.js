// Reel e storie verticali (1080×1920) per Instagram, con la stessa matita dei caroselli (carosello.js).
// Un reel è una lista di scene fatte di dati (un tipo e pochi campi di testo): come si disegnano e quando entra
// ogni scritta lo decide questo file. I tempi li calcola la «regia» dal testo: ogni scritta resta ferma il tempo
// che serve a leggerla. L'anteprima della pagina e i fotogrammi del video sono disegnati con lo stesso codice.
// Nei testi «[[parole]]» vuol dire: con l'evidenziatore a matita sotto.
window.Verticale = (() => {
const C = window.Carosello;
const { COLORI, MATITA, GRAFICI, F_TIT, F_TXT, matita } = C;
const W = 1080, H = 1920;
const INK = "#17151c", TESTO = "#2b2833", GRIGIO = "#6b6676";
// Le zone che Instagram copre con i suoi comandi (indicative): il testo sta tra queste
const ZONE = { reel: { alto: 220, basso: 450, lato: 150, latoDa: 1000 }, storia: { alto: 250, basso: 280 } };

const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const ease = x => 1 - Math.pow(1 - clamp(x), 3);
const dolce = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
// Ogni valore che dipende dal tempo passa di qui: se da un fotogramma all'altro la «firma» non cambia, il disegno
// è identico e nell'esportazione il fotogramma si ripete senza ridisegnarlo.
let FIRMA = [], TAGLIATO = false;
const segna = v => { FIRMA.push(Math.round(v * 1e4)); return v; };
const P = (t, t0, d = .4) => segna(d > 0 ? ease((t - t0) / d) : (t >= t0 ? 1 : 0));   // entrata: 0 → 1 da t0 in d secondi
const L = (t, t0, d) => segna(d > 0 ? clamp((t - t0) / d) : (t >= t0 ? 1 : 0));       // avanzamento lineare
const E = (t, b) => b ? P(t, b.t0, b.entra) : 0;                                       // l'entrata di una battuta
const EV = (t, b, dopo = .2, d = .65) => {                                             // l'evidenziatore, a scritta ferma
  if (!b) return 0;
  if (REG) b._ev = { t: b.vis + dopo, d };
  return dolce(L(t, b.vis + dopo, d));
};
const PI = (t, b, d = .5) => b ? P(t, b.t0, Math.min(d, b.entra || d)) : 0;             // un segno che entra con la battuta, ma col suo tempo

// ---------------------------------------------------------------- caso con seme fisso
function seme(s) { let h = 7; for (const ch of String(s)) h = (h * 31 + ch.charCodeAt(0)) & 0x7fffffff; return h || 7; }
function gen(s) { let S = s; return () => { S = (S * 1103515245 + 12345) & 0x7fffffff; return S / 0x7fffffff; }; }

// ---------------------------------------------------------------- tratto a mano
const _mosse = new Map();
// Una spezzata «mossa», calcolata una volta sola per chiave: lo stesso tratto in ogni fotogramma
function mossa(punti, { chiuso = false, amp = 3.2, passo = 46, chiave = "" } = {}) {
  const k = chiave + "|" + punti.map(p => p.map(v => Math.round(v * 10) / 10).join(",")).join(";") + chiuso + amp + passo;
  if (_mosse.has(k)) return _mosse.get(k);
  if (_mosse.size > 4000) _mosse.clear();
  const r = gen(seme(k)), pts = chiuso ? [...punti, punti[0]] : punti, out = [];
  pts.forEach(([x, y], i) => {
    if (!i) { out.push([x + (r() - .5) * amp, y + (r() - .5) * amp]); return; }
    const [x0, y0] = pts[i - 1], n = Math.max(1, Math.round(Math.hypot(x - x0, y - y0) / passo));
    for (let q = 1; q <= n; q++) {
      const t = q / n, j = q === n ? .6 : 1;
      out.push([x0 + (x - x0) * t + (r() - .5) * amp * j, y0 + (y - y0) * t + (r() - .5) * amp * j]);
    }
  });
  if (chiuso) out[out.length - 1] = out[0].slice();
  _mosse.set(k, out); return out;
}
// Il percorso fino a una frazione della sua lunghezza (il tratto «che si disegna»); restituisce la punta
function traccia(c, pts, fr = 1) {
  c.beginPath();
  if (fr <= 0 || pts.length < 2) return null;
  let punta = pts[pts.length - 1];
  const lung = []; let tot = 0;
  for (let i = 1; i < pts.length; i++) { const l = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); lung.push(l); tot += l; }
  let resto = tot * Math.min(1, fr);
  c.moveTo(pts[0][0], pts[0][1]);
  for (let i = 1; i < pts.length; i++) {
    const l = lung[i - 1];
    if (resto >= l - 1e-6) { c.lineTo(pts[i][0], pts[i][1]); resto -= l; }
    else { const t = resto / l; punta = [pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * t, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * t]; c.lineTo(punta[0], punta[1]); break; }
  }
  return punta;
}
function tondo(c, x, y, w, h, r) {
  c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}
// La matita che disegna: la punta sta in (x, y), il fusto sale verso destra
function penna(c, x, y, tinta = "menta", a = 1) {
  if (a <= 0) return;
  c.save(); c.globalAlpha *= clamp(a); c.translate(x, y); c.rotate(38 * Math.PI / 180); c.scale(.86, .86);
  c.lineJoin = "round"; c.lineCap = "round"; c.strokeStyle = INK; c.lineWidth = 4;
  c.beginPath(); c.moveTo(0, 0); c.lineTo(-15, -40); c.lineTo(15, -40); c.closePath(); c.fillStyle = "#fff6e3"; c.fill(); c.stroke();
  c.beginPath(); c.moveTo(0, 0); c.lineTo(-5.5, -14); c.lineTo(5.5, -14); c.closePath(); c.fillStyle = INK; c.fill();
  c.beginPath(); c.rect(-15, -176, 30, 136); c.fillStyle = matita(c, tinta); c.fill(); c.stroke();
  c.beginPath(); c.moveTo(-5, -176); c.lineTo(-5, -40); c.moveTo(5, -176); c.lineTo(5, -40); c.lineWidth = 2; c.strokeStyle = "rgba(23,21,28,.35)"; c.stroke();
  c.lineWidth = 4; c.strokeStyle = INK;
  c.beginPath(); c.rect(-15, -190, 30, 14); c.fillStyle = "#e9e4da"; c.fill(); c.stroke();
  tondo(c, -15, -216, 30, 26, 9); c.fillStyle = matita(c, "rosa"); c.fill(); c.stroke();
  c.restore();
}
function linea(c, punti, { spessore = 5, a = 1, amp = 2, passo = 40, colore = INK, chiave = "" } = {}) {
  if (a <= 0) return;
  c.lineWidth = spessore; c.strokeStyle = colore; c.lineCap = "round"; c.lineJoin = "round";
  traccia(c, mossa(punti, { amp, passo, chiave }), a); c.stroke();
}
function rett(c, x, y, w, h, { fondo = null, bordo = 5, amp = 3.2, a = 1, chiave = "" } = {}) {
  if (a <= 0) return;
  const pts = mossa([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], { chiuso: true, amp, chiave });
  if (fondo) { c.save(); c.globalAlpha *= clamp(a * 1.6); traccia(c, pts, 1); c.closePath(); c.fillStyle = fondo; c.fill(); c.restore(); }
  if (bordo) {
    c.lineWidth = bordo; c.strokeStyle = INK; c.lineJoin = "round"; c.lineCap = "round";
    traccia(c, pts, a); if (a >= 1) c.closePath(); c.stroke();
  }
}
function freccia(c, x0, y0, x1, y1, { spessore = 5, a = 1, chiave = "", punta = 22 } = {}) {
  if (a <= 0) return;
  c.lineWidth = spessore; c.strokeStyle = INK; c.lineCap = "round"; c.lineJoin = "round";
  traccia(c, mossa([[x0, y0], [x1, y1]], { amp: 2.4, passo: 30, chiave }), clamp(a / .75)); c.stroke();
  if (a > .75) {
    const k = (a - .75) / .25, ang = Math.atan2(y1 - y0, x1 - x0), l = punta * k;
    c.beginPath(); c.moveTo(x1 - l * Math.cos(ang - .5), y1 - l * Math.sin(ang - .5)); c.lineTo(x1, y1);
    c.lineTo(x1 - l * Math.cos(ang + .5), y1 - l * Math.sin(ang + .5)); c.stroke();
  }
}

// ---------------------------------------------------------------- carta
const _carte = {};
function carta(c, fondo = "#fffdf8", grana = "rgba(60,40,20,.045)") {
  const k = fondo + grana;
  if (!_carte[k]) {
    const t = document.createElement("canvas"); t.width = W; t.height = H;
    const x = t.getContext("2d"), r = gen(20261222);
    x.fillStyle = fondo; x.fillRect(0, 0, W, H);
    x.fillStyle = grana;
    for (let i = 0; i < 1280; i++) x.fillRect(r() * W, r() * H, 1.6 + r() * 1.6, 1.6 + r() * 1.6);
    _carte[k] = t;
  }
  c.drawImage(_carte[k], 0, 0, W, H);
}

// ---------------------------------------------------------------- testo con evidenziatore
// Tiene insieme quello che non va spezzato tra due righe: le parole evidenziate (se sono poche), l'anno tra
// parentesi con il suo autore. Lo spazio che non spezza è \u00a0.
function lega(t) {
  return String(t ?? "")
    .replace(/\[\[([^\]]{1,20})\]\]/g, (m, d) => d.trim().split(/\s+/).length <= 4 ? "[[" + d.trim().replace(/\s+/g, "\u00a0") + "]]" : m)
    .replace(/ (\(\d{4}[a-z]?\))/g, "\u00a0$1");
}
// Le fonti: ogni riferimento resta intero, si va a capo solo dopo il punto mediano
function legaFonti(t) {
  return String(t ?? "").split(/\s*[·;]\s*/).map(r => r.trim()).filter(Boolean)
    .map(r => r.length <= 46 ? r.replace(/\s+/g, "\u00a0") : r).join("\u00a0· ");
}
const nudo = s => String(s ?? "").replace(/\[\[|\]\]/g, "").replace(/\s+/g, " ").trim();
function spezza(testo) {
  const par = [];
  for (const p of String(testo).split("\n")) {
    const parole = []; let ev = false, cur = [], buf = "", unita = false;
    const versa = () => { if (buf) { cur.push({ t: buf, ev }); buf = ""; } };
    const chiudi = () => { if (cur.length) { parole.push({ seg: cur, lega: unita }); cur = []; } };
    for (let i = 0; i < p.length;) {
      if (p.startsWith("[[", i)) { versa(); ev = true; i += 2; continue; }
      if (p.startsWith("]]", i)) { versa(); ev = false; i += 2; continue; }
      const ch = p[i++];
      if (ch === " ") { versa(); chiudi(); unita = ev; } else buf += ch;        // lo spazio che non spezza resta nella parola
    }
    versa(); chiudi();
    if (parole.length) par.push(parole);
  }
  return par;
}
// Parole che non si lasciano sole a fine riga: vanno a capo con quella che segue
const ATONE = new Set("non per con tra fra del dei nel nei sul sui dal dai una uno gli che".split(" "));
const corta = p => { const w = p.txt.replace(/[^\p{L}\p{N}]/gu, "").toLowerCase(); return w.length <= 2 || ATONE.has(w); };
const finisceMale = righe => righe.slice(0, -1).some(r => r.length > 1 && corta(r[r.length - 1]));
function aCapo(parole, larg, spazio) {
  const righe = []; let riga = [], w = 0;
  for (const p of parole) {
    const nuova = riga.length ? w + spazio + p.w : p.w;
    if (riga.length && nuova > larg) {
      // «i», «a», «di», «un»: le parole brevi rimaste a fine riga vanno a capo con la parola dopo (anche due di fila)
      const giu = []; let wg = p.w;
      while (riga.length - giu.length > 1 && corta(riga[riga.length - 1 - giu.length]) && wg + spazio + riga[riga.length - 1 - giu.length].w <= larg) {
        const q = riga[riga.length - 1 - giu.length]; giu.unshift(q); wg += spazio + q.w;
      }
      righe.push(riga.slice(0, riga.length - giu.length)); riga = [...giu, p]; w = wg;
    } else { riga.push(p); w = nuova; }
  }
  if (riga.length) righe.push(riga);
  return righe;
}
function componi(c, testo, { px, peso = 800, fam = F_TIT, larg, inter = 1.12, bilancia = false, dopoPar = .45, fonti = false } = {}) {
  const fnt = `${peso} ${px}px ${fam}`;
  c.font = fnt;
  const spazio = c.measureText(" ").width;
  const righe = [];
  spezza(fonti ? legaFonti(testo) : lega(testo)).forEach((parole, ip) => {
    parole.forEach(p => {
      p.txt = p.seg.map(s => s.t).join(""); p.w = c.measureText(p.txt).width;
      let fin = ""; p.seg.forEach(s => { s.x = c.measureText(fin).width; fin += s.t; s.w = c.measureText(fin).width - s.x; });
    });
    let r = aCapo(parole, larg, spazio);
    if (bilancia && r.length > 1) {
      let lo = Math.max(...parole.map(p => p.w)), hi = larg;
      for (let i = 0; i < 14; i++) { const m = (lo + hi) / 2; if (aCapo(parole, m, spazio).length <= r.length) hi = m; else lo = m; }
      const n = r.length; r = aCapo(parole, hi, spazio);
      // la larghezza più stretta può lasciare un «non» o un «di» a fine riga: si allarga finché non succede più
      for (let w = hi; finisceMale(r) && w < larg;) { w = Math.min(larg, w + px * .4); const q = aCapo(parole, w, spazio); if (q.length <= n && !finisceMale(q)) { r = q; break; } }
    }
    r.forEach((riga, i) => {
      let x = 0; riga.forEach(p => { p.x = x; x += p.w + spazio; });
      righe.push({ parole: riga, w: x - spazio, par: ip, primaDiPar: i === 0 && ip > 0 });
    });
  });
  let y = 0;
  righe.forEach(r => { if (r.primaDiPar) y += px * inter * dopoPar; r.y = y; y += px * inter; });
  return { righe, px, inter, font: fnt, alt: righe.length ? y - px * (inter - 1) * .5 : 0, larg: Math.max(0, ...righe.map(r => r.w)), box: larg };
}
// Scrive il blocco. a = entrata (0-1: comparsa e salita), ev = quanto è passato l'evidenziatore (0-1),
// k = quante unità sono già scritte (per le scritte a macchina e a penna; senza, il blocco è intero)
function scrivi(c, b, x, y, { a = 1, ev = 1, colore = INK, centro = false, tinta = "menta", salita = 18, barrato = 0, k = null } = {}) {
  if (a <= 0) return y + b.alt;
  c.save(); c.globalAlpha *= clamp(a); c.translate(0, (1 - a) * salita);
  c.font = b.font; c.textBaseline = "top"; c.textAlign = "left";
  const bande = [];
  b.righe.forEach(r => {
    const x0 = centro ? x + (b.box - r.w) / 2 : x;
    let aperta = null;
    r.parole.forEach(p => p.seg.forEach((s, is) => {
      if (!s.ev) { aperta = null; return; }
      const sx = x0 + p.x + s.x;
      if (aperta && (is > 0 || p.lega)) aperta.x1 = sx + s.w;
      else { aperta = { x0: sx, x1: sx + s.w, y: y + r.y }; bande.push(aperta); }
    }));
    r.x0 = x0;
  });
  if (ev > 0 && bande.length) {
    c.fillStyle = matita(c, tinta, false);
    bande.forEach((q, i) => {
      const f = dolce(clamp(ev * bande.length - i));
      if (f <= 0) return;
      c.save(); c.beginPath(); c.rect(q.x0 - 16, q.y, (q.x1 - q.x0 + 32) * f, b.px * 1.3); c.clip();
      tondo(c, q.x0 - 14, q.y + b.px * .42, q.x1 - q.x0 + 28, b.px * .62, 10); c.fill(); c.restore();
    });
  }
  c.fillStyle = colore;
  if (k == null) b.righe.forEach(r => r.parole.forEach(p => c.fillText(p.txt, r.x0 + p.x, y + r.y)));
  else {
    // fino all'unità k: le parole finite per intero, di quella in corso le lettere già scritte (l'ultima, a penna, a metà)
    let u0 = 0; b.punta = null;
    scritte: for (const r of b.righe) for (const p of r.parole) {
      const n = p.txt.length, q = k - u0, px = r.x0 + p.x, py = y + r.y;
      if (q <= 0) break scritte;
      if (q >= n) { c.fillText(p.txt, px, py); b.punta = [px + p.w, py + b.px * .8]; }
      else {
        const i = Math.floor(q), fr = q - i, wPrima = i ? c.measureText(p.txt.slice(0, i)).width : 0;
        const wCar = c.measureText(p.txt.slice(0, i + 1)).width - wPrima;
        if (fr > 0) {                               // la lettera in corso si scopre da sinistra, come il tratto che avanza
          c.save(); c.beginPath(); c.rect(px - b.px, py - b.px * .4, b.px + wPrima + wCar * fr, b.px * 1.9); c.clip();
          c.fillText(p.txt.slice(0, i + 1), px, py); c.restore();
        } else if (i) c.fillText(p.txt.slice(0, i), px, py);
        b.punta = [px + wPrima + wCar * fr, py + b.px * (.8 - .3 * Math.sin(Math.PI * fr))];     // la punta sale e scende a ogni lettera
      }
      u0 += n + 1;
    }
  }
  if (barrato > 0) b.righe.forEach((r, i) => {
    const f = clamp(barrato * b.righe.length - i);
    linea(c, [[r.x0 - 10, y + r.y + b.px * .6], [r.x0 + r.w + 10, y + r.y + b.px * .56]], { spessore: Math.max(5, b.px * .07), a: dolce(f), amp: 3, passo: 60, chiave: "barra" + i });
  });
  c.restore();
  return y + b.alt;
}
// Il corpo più grande con cui il testo sta nella larghezza e nel numero di righe
function adatta(c, t, { max, min = 40, larg, righe = 3, ...o }) {
  for (let px = Math.round(max); px >= min; px -= 2) {
    const b = componi(c, t, { ...o, px, larg });
    if (b.righe.length <= righe && b.larg <= larg + .5) return b;
  }
  const b = componi(c, t, { ...o, px: min, larg });
  if (b.larg > larg + .5) TAGLIATO = true;          // una parola più larga della pagina
  return b;
}
function testo(c, t, x, y, o = {}) { return scrivi(c, componi(c, t, o), x, y, o); }

// Impila le voci ({ alt, prima, dis(y) }) tra y0 e y1 (al centro, o dall'alto). «costruisci(k)» dà le voci con i corpi
// moltiplicati per k: se la pila non entra si riprova più in piccolo. Le posizioni non dipendono dal tempo.
const SCALE = [1, .92, .84, .76, .68];
function pila(costruisci, { y0 = 540, y1 = 1400, centro = true } = {}) {
  let voci, tot;
  for (const k of SCALE) {
    voci = costruisci(k).filter(Boolean);
    tot = voci.reduce((s, v, i) => s + v.alt + (i ? (v.prima ?? 60) * k : 0), 0);
    voci.k = k;
    if (tot <= y1 - y0 + 1) break;
  }
  if (tot > y1 - y0 + 1) TAGLIATO = true;
  let y = y0 + (centro ? Math.max(0, (y1 - y0 - tot) / 2) : 0);
  voci.forEach((v, i) => { if (i) y += (v.prima ?? 60) * voci.k; v.dis(y); y += v.alt; });
  return y;
}

// ---------------------------------------------------------------- pezzi
const X = 96, LG = 860, ICX = 896, ICY = 446, ICR = 58, Y_OCC = 424;
const corpo = (px = 58, extra = {}) => ({ px, peso: 500, fam: F_TXT, larg: LG, inter: 1.3, colore: TESTO, bilancia: true, ...extra });
// Una voce di testo per la pila: con «max» il corpo si adatta (titoli), altrimenti è fisso (testo corrente)
const T = (c, str, comp, dis = {}, prima) => {
  const b = comp.max ? adatta(c, str, { larg: LG, bilancia: true, inter: 1.08, righe: 3, ...comp }) : componi(c, str, { larg: LG, ...comp });
  return { alt: b.alt, prima, b, dis: y => scriviB(c, b, comp.x ?? X, y, { colore: comp.colore, ...dis }) };
};
function pillola(c, t, x, y, { fondo = "#fff", px = 30, a = 1, maxLarg = 888 } = {}) {
  let p = px;
  for (; p > 18; p--) { c.font = `700 ${p}px ${F_TIT}`; if (c.measureText(t).width + p * 1.6 <= maxLarg) break; }
  c.font = `700 ${p}px ${F_TIT}`;
  const w = c.measureText(t).width + p * 1.6, h = p * 1.9;
  rett(c, x, y, w, h, { fondo, bordo: 4, amp: 2.4, a, chiave: "pill" + t });
  c.save(); c.globalAlpha *= clamp(a * 2); c.fillStyle = INK; c.textBaseline = "middle"; c.textAlign = "left"; c.fillText(t, x + p * .8, y + h / 2 + 1); c.restore();
  return { w, h };
}
// Occhiello: un tratto di matita e una scritta piccola in maiuscolo
function occhiello(c, t, x, y, { a = 1, tinta = "menta", px = 36 } = {}) {
  if (a <= 0 || !t) return;
  c.save(); c.globalAlpha *= clamp(a); c.translate(0, (1 - a) * 12);
  c.save(); c.beginPath(); c.rect(x, y, 54 * dolce(a), px * 1.2); c.clip();
  c.fillStyle = matita(c, tinta, false); tondo(c, x, y + px * .2, 54, px * .62, 8); c.fill(); c.restore();
  let p = px; const scritta = String(t).toUpperCase();
  for (; p > 22; p--) { c.font = `700 ${p}px ${F_TIT}`; if (c.measureText(scritta).width <= 700) break; }
  c.font = `700 ${p}px ${F_TIT}`; c.fillStyle = GRIGIO; c.textBaseline = "top"; c.textAlign = "left"; c.fillText(scritta, x + 72, y + (px - p) / 2);
  c.restore();
}
const TINTE = { vero: "menta", falso: "rosa", domanda: "limone", attenzione: "limone", su: "menta", giu: "rosa", piu: "menta", meno: "menta" };
const _segni = new Map();
function segnoDi(segno, px) {
  const pronto = !document.fonts || document.fonts.check(`800 ${px}px Bricolage`), chiave = segno + "|" + px + "|" + pronto;
  let k = _segni.get(chiave);
  if (!k) {
    k = document.createElement("canvas"); k.width = k.height = px * 4;
    const q = k.getContext("2d"); q.scale(2, 2);
    q.font = `800 ${px}px ${F_TIT}`; q.fillStyle = INK; q.textAlign = "center"; q.textBaseline = "middle"; q.fillText(segno, px, px);
    _segni.set(chiave, k);
  }
  return k;
}
function icona(c, tipo, cx, cy, r, a = 1, tinta) {
  if (a <= 0 || !tipo) return;
  c.save(); c.globalAlpha *= clamp(a * 1.6);
  c.beginPath(); c.arc(cx, cy, r, 0, 7); c.fillStyle = matita(c, tinta || TINTE[tipo] || "limone"); c.fill(); c.restore();
  c.lineWidth = Math.max(2.5, Math.min(5, r * .09)); c.strokeStyle = INK; c.lineCap = "round"; c.lineJoin = "round";
  c.beginPath(); c.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * clamp(a * 1.4)); c.stroke();
  const g = clamp((a - .35) / .65);
  if (g <= 0) return;
  c.lineWidth = r * .17;
  const seg = (pts, f) => { if (f > 0) { traccia(c, pts, f); c.stroke(); } };
  if (tipo === "vero") seg([[cx - r * .42, cy + r * .02], [cx - r * .1, cy + r * .34], [cx + r * .44, cy - r * .3]], g);
  else if (tipo === "falso") {
    seg([[cx - r * .34, cy - r * .34], [cx + r * .34, cy + r * .34]], clamp(g * 2));
    seg([[cx + r * .34, cy - r * .34], [cx - r * .34, cy + r * .34]], clamp(g * 2 - 1));
  } else if (tipo === "su") {
    seg([[cx, cy + r * .44], [cx, cy - r * .42]], clamp(g * 1.6));
    seg([[cx - r * .32, cy - r * .1], [cx, cy - r * .44], [cx + r * .32, cy - r * .1]], clamp(g * 2.2 - 1.2));
  } else if (tipo === "giu") {
    seg([[cx, cy - r * .44], [cx, cy + r * .42]], clamp(g * 1.6));
    seg([[cx - r * .32, cy + r * .1], [cx, cy + r * .44], [cx + r * .32, cy + r * .1]], clamp(g * 2.2 - 1.2));
  } else if (tipo === "piu") {
    seg([[cx - r * .4, cy], [cx + r * .4, cy]], clamp(g * 2)); seg([[cx, cy - r * .4], [cx, cy + r * .4]], clamp(g * 2 - 1));
  } else if (tipo === "meno") seg([[cx - r * .4, cy], [cx + r * .4, cy]], g);
  else if (tipo === "punto") { c.beginPath(); c.arc(cx, cy, r * .22 * g, 0, 7); c.fillStyle = INK; c.fill(); }
  else {
    const segno = tipo === "domanda" ? "?" : tipo === "attenzione" ? "!" : String(tipo);
    // la cifra si scrive su una tela piccola a parte e poi si incolla: nel WebKit, durante l'esportazione del video,
    // fillText dentro il cerchio a tratteggio non lasciava niente sulla tela grande
    const px = Math.round(r * 1.25), k = segnoDi(segno, px);
    c.save(); c.globalAlpha *= g; c.drawImage(k, cx - px, cy + r * .06 - px, px * 2, px * 2); c.restore();
  }
}
function asterisco(c, cx, cy, r, tinta, a = 1) {
  if (a <= 0) return;
  c.save(); c.globalAlpha *= clamp(a); c.lineCap = "round";
  for (let i = 0; i < 3; i++) {
    const g = i * Math.PI / 3 + .2, p = [[cx - r * Math.cos(g), cy - r * Math.sin(g)], [cx + r * Math.cos(g), cy + r * Math.sin(g)]];
    c.lineWidth = r * .26; c.strokeStyle = MATITA[tinta]; c.beginPath(); c.moveTo(...p[0]); c.lineTo(...p[1]); c.stroke();
    linea(c, p, { spessore: r * .12, amp: 2, passo: 20, chiave: "ast" + i });
  }
  c.restore();
}
function scritta(c, t, x, y, { px = 26, peso = 700, fam = F_TIT, centro = true, colore = INK, a = 1 } = {}) {
  if (a <= 0) return;
  c.save(); c.globalAlpha *= clamp(a); c.font = `${peso} ${px}px ${fam}`; c.fillStyle = colore; c.textBaseline = "alphabetic";
  c.textAlign = centro ? "center" : "left"; c.fillText(t, x, y); c.restore();
}
// Il conto alla rovescia: un cerchio che si chiude in tre secondi veri, e un piccolo battito a conto finito
function anello(c, t, b, y, frase) {
  const a = E(t, b), giro = L(t, b.vis, 3), cx = X + 62, cy = y + 62, r = 56;
  for (let i = 0; REG && i <= 6; i++) suona("conto" + i, i % 2 ? "tac" : "tic", b.vis + i * .5, { g: i === 6 ? 1 : i % 2 ? .8 : .85, v: i >> 1 });
  if (a <= 0) return;
  const batte = 1 + .07 * Math.sin(Math.PI * L(t, b.vis + 3, .32));
  c.save(); c.globalAlpha *= a; c.translate(0, (1 - a) * 14);
  c.translate(cx, cy); c.scale(batte, batte); c.translate(-cx, -cy);
  c.lineCap = "round"; c.lineWidth = 6; c.strokeStyle = "rgba(23,21,28,.14)"; c.beginPath(); c.arc(cx, cy, r, 0, 7); c.stroke();
  if (giro > 0) {
    c.lineWidth = 12; c.strokeStyle = MATITA.limone; c.beginPath(); c.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * giro); c.stroke();
    c.lineWidth = 4; c.strokeStyle = INK; c.beginPath(); c.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * giro); c.stroke();
  }
  c.font = `800 60px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
  c.fillText(String(Math.max(1, 3 - Math.floor(giro * 3 - 1e-6))), cx, cy + 4); c.textAlign = "left";
  c.restore();
  const bt = adatta(c, frase, { ...corpo(54), max: 54, min: 36, larg: 700, righe: 2, bilancia: false });
  scrivi(c, bt, X + 160, y + 62 - bt.alt / 2, { a, colore: TESTO });
}

// ---------------------------------------------------------------- il grafico che si disegna
// Come «grafico()» dei caroselli (fasi su scala 0-9, cambio di fase tratteggiato, nota «Andamento illustrativo»),
// ma con il tempo: tg = secondi da quando il grafico comincia.
const PASSO_PUNTO = .27;
function datiGrafico(s) {
  const g = GRAFICI[s.grafico] && GRAFICI[s.grafico].fasi ? GRAFICI[s.grafico] : GRAFICI.aumento;
  const nomi = g.nomi.map((n, i) => (s.nomi && String(s.nomi[i] || "").trim()) || n);
  return { fasi: g.fasi, nomi };
}
function tempiGrafico(fasi) {             // quando finisce ogni fase, e quando finisce tutto il disegno
  let t0 = 1.05; const fine = [];
  fasi.forEach((f, j) => { t0 += f.length * PASSO_PUNTO + .15; fine.push(t0); if (j < fasi.length - 1) t0 += .75; });
  return { fine, tutto: t0 };
}
function grafico(c, x, y, w, h, tg, { fasi, nomi, tinta = "menta", asseY = "", asseX = "", chiave = "g", da = null } = {}) {
  const col = COLORI[tinta] || COLORI.menta, tutto = tempiGrafico(fasi).tutto;
  if (REG && da != null) {                                 // gli stessi tempi del disegno qui sotto
    suona(chiave + "assi", "tratto", da + .1, { d: .85, g: .7 });
    let q = 1.05;
    fasi.forEach((f, j) => {
      suona(chiave + "f" + j, "penna", da + q, { d: Math.max(.25, (f.length - 1) * PASSO_PUNTO), g: .75, v: 31 * (j + 1) });
      q += f.length * PASSO_PUNTO + .15;
      if (j < fasi.length - 1) { suona(chiave + "c" + j, "tratto", da + q, { d: .45, g: .6, v: j + 7 }); q += .75; }
    });
  }
  segna(clamp(tg / tutto));
  rett(c, x, y, w, h, { fondo: "#fff", bordo: 5, a: ease(tg / .7), chiave });
  const px = x + 104, py = y + 104, pw = w - 160, ph = h - 214;
  const yv = v => py + ph - v / 9 * ph;
  let punta = null, aPenna = 0;
  const tocca = (pt, f) => { if (pt && f > 0 && f < 1) { punta = pt; aPenna = clamp(f * 9) * clamp((1 - f) * 9); } };
  { const f = dolce(clamp((tg - .25) / .7)); c.lineWidth = 5; c.strokeStyle = INK; c.lineCap = "round"; c.lineJoin = "round";
    const pt = traccia(c, mossa([[px, py - 16], [px, py + ph], [px + pw, py + ph]], { amp: 2, passo: 40, chiave: chiave + "assi" }), f); if (f > 0) c.stroke(); tocca(pt, f); }
  const aTesti = ease((tg - .8) / .5);
  if (asseY) { c.save(); c.globalAlpha *= aTesti; c.translate(px - 40, py + ph / 2); c.rotate(-Math.PI / 2); c.font = `600 31px ${F_TXT}`; c.fillStyle = GRIGIO; c.textAlign = "center"; c.textBaseline = "alphabetic"; c.fillText(asseY, 0, 0); c.restore(); }
  if (asseX) scritta(c, asseX, px + pw / 2, py + ph + 56, { px: 31, peso: 600, fam: F_TXT, colore: GRIGIO, a: aTesti });
  const n = fasi.reduce((t, f) => t + f.length, 0) + fasi.length - 1, passo = pw / (n + 1);
  let k = 1, t0 = 1.05;
  fasi.forEach((f, j) => {
    const x0 = px + passo * k, spazio = passo * (f.length + .6);
    let pn = 34; c.font = `700 ${pn}px ${F_TIT}`;
    while (pn > 20 && c.measureText(nomi[j]).width > spazio) { pn -= 2; c.font = `700 ${pn}px ${F_TIT}`; }
    scritta(c, nomi[j], x0 + passo * (f.length - 1) / 2, py - 36, { px: pn, a: ease((tg - t0 + .1) / .4) });
    const pts = f.map((v, i) => [x0 + passo * i, yv(v)]);
    const fatti = (tg - t0) / PASSO_PUNTO;                       // quanti punti sono già comparsi (con la frazione)
    if (fatti > 0 && pts.length > 1) {
      c.lineWidth = 5; c.strokeStyle = INK; c.lineCap = "round"; c.lineJoin = "round";
      const m = mossa(pts, { amp: 2, passo: 40, chiave: chiave + "f" + j });
      const fr = clamp((fatti - .15) / (pts.length - 1)); const pt = traccia(c, m, fr); c.stroke(); tocca(pt, fr);
    }
    pts.forEach(([qx, qy], i) => {
      const s = ease((fatti - i + .35) / .5);
      if (s <= 0) return;
      c.beginPath(); c.arc(qx, qy, 14 * (.4 + .6 * s), 0, 7); c.fillStyle = col[0]; c.fill(); c.lineWidth = 4; c.strokeStyle = INK; c.stroke();
    });
    k += f.length; t0 += f.length * PASSO_PUNTO + .15;
    if (j < fasi.length - 1) {
      const xl = px + passo * k, a = dolce(clamp((tg - t0) / .5));
      if (a > 0) { c.save(); c.beginPath(); c.rect(xl - 10, py - 14, 20, (ph + 14) * a); c.clip(); c.setLineDash([14, 12]); c.lineWidth = 4; c.strokeStyle = INK; c.beginPath(); c.moveTo(xl, py - 10); c.lineTo(xl, py + ph); c.stroke(); c.setLineDash([]); c.restore(); }
      k += 1; t0 += .75;
    }
  });
  c.save(); c.globalAlpha *= aTesti; c.font = `500 26px ${F_TXT}`; c.fillStyle = GRIGIO; c.textBaseline = "alphabetic"; c.textAlign = "left";
  const nota = "Andamento illustrativo"; c.fillText(nota, x + w - 30 - c.measureText(nota).width, y + h - 24); c.restore();
  if (punta) penna(c, punta[0], punta[1], tinta, aPenna);
}

// ---------------------------------------------------------------- le scritte che si scrivono, e i loro suoni
// Una scritta compare tutta insieme («intera»), battuta a macchina (un carattere alla volta) o scritta a penna
// (la matita la percorre). Con «mista» i titoli sono a macchina e il testo corrente a penna. Le «unità» di un
// blocco sono i suoi caratteri nell'ordine di lettura, con uno spazio tra una parola e l'altra.
const SCRITTURE = ["mista", "macchina", "penna", "intera"];
const VEL = { macchina: { titolo: 16, corpo: 22 }, penna: { titolo: 18, corpo: 24 } };     // caratteri al secondo, a ritmo 1
function modoDi(scrittura, b) {
  if (!b.ruolo || !b.testo || !nudo(b.testo)) return null;
  const m = scrittura === "mista" ? (b.ruolo === "titolo" ? "macchina" : "penna") : scrittura;
  return m === "macchina" || m === "penna" ? m : null;
}
const durataScrittura = (testo, modo, ruolo, ritmo) => clamp(nudo(testo).length * ritmo / VEL[modo][ruolo === "titolo" ? "titolo" : "corpo"], .35, 6);
const unita = b => (b.unita = b.unita || b.righe.flatMap(r => r.parole.map(p => p.txt)).join(" "));
const vuota = ch => ch === " " || ch === "\u00a0";
// Quando compare ogni unità, in «d» secondi. A macchina l'unità i compare a o[i] (chi batte rallenta dopo una virgola,
// dopo un punto, a inizio parola); a penna l'unità i si scrive tra o[i] e o[i+1] (tra due parole la penna si alza).
const _orari = new Map();
function orari(u, modo, d) {
  const k = modo + d.toFixed(3) + u;
  let o = _orari.get(k);
  if (o) return o;
  if (_orari.size > 500) _orari.clear();
  const r = gen(seme(k)), n = u.length, w = [];
  for (let i = 0; i < n; i++) {
    const ch = u[i], prima = i ? u[i - 1] : "";
    if (modo === "macchina") {
      let x = vuota(ch) ? 1 : 1 + (r() - .5) * .5;
      if (vuota(prima)) x += .35; else if (prima && ",;:".includes(prima)) x += .9; else if (prima && ".!?…".includes(prima)) x += 1.5;
      w.push(x);
    } else w.push(vuota(ch) ? (prima && ".!?…,;:".includes(prima) ? 1.1 : .6) : 1 + (r() - .5) * .25);
  }
  const tot = w.reduce((a, b) => a + b, 0) || 1;
  o = new Float64Array(n + 1);
  let s = 0;
  for (let i = 0; i < n; i++) { if (modo === "macchina") { s += w[i]; o[i] = s / tot * d; } else { o[i] = s / tot * d; s += w[i]; } }
  o[n] = d;
  _orari.set(k, o); return o;
}
// Quante unità sono scritte dopo «tau» secondi (a penna con la frazione dell'ultima)
function quante(o, modo, tau) {
  const n = o.length - 1;
  let lo = 0, hi = n;
  while (lo < hi) { const m = (lo + hi) >> 1; if (o[m] <= tau) lo = m + 1; else hi = m; }
  if (modo === "macchina") return lo;
  const i = lo - 1;
  return i < 0 ? 0 : i >= n ? n : i + (tau - o[i]) / Math.max(1e-6, o[i + 1] - o[i]);
}
// I suoni: mentre una scena viene disegnata «per l'ascolto» (REG acceso), ogni gesto dichiara il suo suono con
// l'istante in cui cade nella scena. { s: famiglia, t, d: durata (per i suoni continui), g: volume, p: lato, v: variante }
let REG = null, PENNE = [];
const suona = (chiave, s, t, altro = {}) => { if (REG) REG.set(chiave, { s, t, g: 1, p: 0, v: 0, ...altro }); };
function suonaScrittura(u, o, modo, bat) {
  const n = u.length, r = gen(seme("s" + modo + u));
  if (modo === "macchina") {
    let ultimo = -1;
    for (let i = 0; i < n; i++) {
      const t = bat.t0 + o[i], g = .8 + r() * .35, p = (r() - .5) * .5, v = Math.floor(r() * 997);
      if (t - ultimo < .07) continue;                        // non ogni lettera ha il suo colpo: più fitti di così i tasti diventano un ronzio
      ultimo = t;
      suona(`${bat.id}|${i}`, vuota(u[i]) ? "spazio" : "tasto", t, { g: vuota(u[i]) ? g * .85 : g, p, v });
    }
  } else suona(bat.id + "|penna", "penna", bat.t0, { d: o[n], g: .9 + r() * .2, p: (r() - .5) * .3, v: Math.floor(r() * 997) });
}
// Quante passate di evidenziatore ha un blocco (una per ogni tratto continuo di parole evidenziate su una riga)
function fasce(b) {
  if (b.fasce != null) return b.fasce;
  let n = 0;
  b.righe.forEach(r => { let aperta = false; r.parole.forEach(p => p.seg.forEach((s, is) => {
    if (!s.ev) { aperta = false; return; }
    if (!(aperta && (is > 0 || p.lega))) n++;
    aperta = true;
  })); });
  return (b.fasce = n);
}
// Le opzioni di «scrivi» per una battuta: quanto è entrata, e la battuta stessa (se si scrive, serve il tempo)
const B = (t, b) => ({ a: E(t, b), bat: b, t });
// Scrive un blocco come vuole la sua battuta: intero (compare e sale), a macchina o a penna
function scriviB(c, b, x, y, o = {}) {
  const bat = o.bat, modo = bat && bat.scrive;
  if (REG && bat && bat._ev) for (let i = 0, n = fasce(b); i < n; i++) suona(`${bat.id}|ev${i}`, "evidenziatore", bat._ev.t + bat._ev.d * i / n, { d: Math.max(.3, bat._ev.d / n), g: .9, v: i + seme(bat.id) });
  if (!modo) return scrivi(c, b, x, y, o);
  const u = unita(b), or = orari(u, modo, bat.entra), tau = o.t - bat.t0;
  if (REG) suonaScrittura(u, or, modo, bat);
  if (tau <= 0) return y + b.alt;
  const k = tau >= bat.entra ? u.length : quante(or, modo, tau);
  segna(k / 100);
  const fine = scrivi(c, b, x, y, { ...o, a: o.sfuma ?? 1, k });
  // la matita segue la scrittura; a scritta finita si alza e se ne va
  if (modo === "penna" && b.punta && tau < bat.entra + .22) {
    const via = clamp((tau - bat.entra) / .22);
    PENNE.push([b.punta[0] + via * 26, b.punta[1] - via * 34, o.tinta || "menta", clamp(tau / .12) * (1 - via) * (o.sfuma ?? 1)]);
    segna(via);
  }
  return fine;
}

// ---------------------------------------------------------------- la regia: i tempi dal testo
// Una scritta resta ferma almeno il tempo che serve a leggerla: 17 caratteri al secondo, il limite dei sottotitoli
// italiani per adulti, con un minimo per le scritte brevissime. Ogni «battuta» entra quando la precedente è quasi
// letta, non a intervalli fissi. «ritmo» allunga o accorcia letture e pause (1 = disteso, 0.8 = serrato); i gesti
// (un conto alla rovescia, un tratto che si disegna) durano sempre uguale.
//   battuta: { id, testo | lettura, entra = .4, gesto = 0, anticipo = .85, pausa = 0, con: id, dopo = 0 | dopoVis, conta, ruolo }
//   («con» attacca la battuta a un'altra: «dopo» secondi dal suo inizio, o «dopoVis» da quando è tutta in vista)
//   risultato: { id: { t0, entra, vis, lett, fine }, …, d, uscita }
//   Una battuta con un «ruolo» ("titolo" o "corpo") può anche scriversi sotto gli occhi, a macchina o a penna
//   (vedi «le scritte che si scrivono»): allora la sua entrata dura quanto la scrittura, e siccome la si legge
//   mentre compare, da ferma le resta solo il tempo di lettura che la scrittura non ha già coperto.
const CPS = 17, LETTURA_MIN = .7, USCITA = .3, USCITA_PAGINA = .7;
const leggi = s => Math.max(LETTURA_MIN, nudo(s).length / CPS);
function regia(battute, { ritmo = 1, da = .1, coda = .5, uscita = USCITA, subito = false, scrittura = "intera" } = {}) {
  const m = {}; let t = subito ? 0 : da, somma = 0, primo = null, fine = 0;
  battute.filter(Boolean).forEach((b, i) => {
    const scrive = subito && !i ? null : modoDi(scrittura, b);
    const entra = subito && !i ? 0 : scrive ? durataScrittura(b.testo, scrive, b.ruolo, ritmo) : b.entra ?? .4, gesto = b.gesto || 0;
    let lett = (b.lettura ?? (b.testo ? leggi(b.testo) : 0)) * ritmo;
    if (scrive) lett = Math.max(.3, lett - entra + .25);
    const t0 = b.con && m[b.con] ? (b.dopoVis != null ? m[b.con].vis + b.dopoVis : m[b.con].t0 + (b.dopo || 0)) : t + (b.pausa || 0) * ritmo, vis = t0 + entra;
    m[b.id] = { id: b.id, t0, entra, vis, lett, fine: vis + Math.max(gesto, lett), scrive };
    if (!b.con) t = vis + Math.max(gesto, lett * (b.anticipo ?? .85));
    if (!b.con || b.conta) somma += Math.max(gesto, lett) + (scrive ? entra : 0);
    if (primo == null) primo = scrive ? t0 : vis;
    fine = Math.max(fine, m[b.id].fine);
  });
  m.uscita = uscita;
  m.d = Math.max(fine, (primo || 0) + somma) + coda * ritmo + uscita;     // tutta la scena si legge almeno una volta
  return m;
}

// ---------------------------------------------------------------- i tipi di scena
// Ogni tipo dichiara le sue battute (per la regia) e come si disegna con i tempi m che la regia gli restituisce.
const occ = s => s.occhiello && { id: "occhiello", testo: s.occhiello, entra: .35, anticipo: .3 };
const paragrafi = (t, n = 3) => String(t || "").split(/\n+/).map(x => x.trim()).filter(Boolean).slice(0, n);
const voci = (s, n = 4) => (Array.isArray(s.voci) ? s.voci : paragrafi(s.voci, n)).map(v => String(v || "").trim()).filter(Boolean).slice(0, n);
const TINTA_SEGNO = { su: "menta", vero: "menta", piu: "menta", giu: "rosa", falso: "rosa", meno: "rosa" };
function segnoElenco(c, tipo, i, cx, cy, r, a) {
  if (tipo === "numero") icona(c, String(i + 1), cx, cy, r, a, "limone");
  else if (tipo === "punto") icona(c, "punto", cx, cy, r * .62, a, "limone");
  else icona(c, tipo || "falso", cx, cy, r, a);
}

const TIPI = {
  // Il titolo che apre il reel: nel primo fotogramma è già scritto (è anche la copertina)
  apertura: {
    battute: (s, o) => [[
      { id: "titolo", testo: s.titolo, ruolo: "titolo" },
      s.testo && { id: "testo", testo: s.testo, ruolo: "corpo" },
      s.conto && { id: "conto", testo: s.conto_testo || "Tre secondi per pensarci.", gesto: 3 },
    ], { coda: s.conto ? .45 : .5 }],
    disegna(c, s, t, m, o) {
      icona(c, s.simbolo, ICX, ICY, ICR, o.prima ? 1 : PI(t, m.titolo));
      if (s.simbolo && !o.prima) suona("segno", "tratto", m.titolo.t0, { d: .4, g: .7 });
      pila(k => [
        T(c, s.titolo || "", { max: 124 * k }, { ...B(t, m.titolo), ev: EV(t, m.titolo, o.prima ? .45 : .2, .7), tinta: o.tinta }),
        s.testo && T(c, s.testo, corpo(64 * k), { ...B(t, m.testo), tinta: o.tinta }, 76),
        s.conto && { alt: 124, prima: 110, dis: y => anello(c, t, m.conto, y, s.conto_testo || "Tre secondi per pensarci.") },
      ]);
    },
  },
  // La risposta secca a una domanda: una parola grande, poi il perché
  risposta: {
    battute: s => [[
      s.parola && { id: "parola", testo: s.parola, entra: .3, ruolo: "titolo" },
      s.titolo && { id: "titolo", testo: s.titolo, ruolo: "titolo" },
      s.testo && { id: "testo", testo: s.testo, ruolo: "corpo" },
      s.simbolo && { id: "segno", con: s.parola ? "parola" : s.titolo ? "titolo" : "testo", dopo: .05, entra: .5 },
    ], { da: .05 }],
    disegna(c, s, t, m, o) {
      icona(c, s.simbolo, ICX, ICY, ICR, E(t, m.segno));
      if (m.segno) suona("segno", "tratto", m.segno.t0, { d: .45, g: .7 });
      pila(k => [
        s.parola && T(c, s.parola, { max: 240 * k, min: 90, righe: 1, x: X - 8, inter: 1, bilancia: false }, { ...B(t, m.parola), tinta: o.tinta }),
        s.titolo && T(c, s.titolo, { max: 92 * k }, { ...B(t, m.titolo), ev: EV(t, m.titolo), tinta: o.tinta }, 44),
        s.testo && T(c, s.testo, corpo(64 * k), { ...B(t, m.testo), ev: EV(t, m.testo), tinta: o.tinta }, 72),
      ]);
    },
  },
  // Un'affermazione e, sotto, una o più righe che la spiegano
  testo: {
    battute: s => [[
      occ(s),
      s.titolo && { id: "titolo", testo: s.titolo, ruolo: "titolo" },
      ...paragrafi(s.testo).map((p, i) => ({ id: "p" + i, testo: p, ruolo: "corpo" })),
      s.simbolo && { id: "segno", con: s.titolo ? "titolo" : "p0", dopo: .05, entra: .6 },
    ], { da: .05 }],
    disegna(c, s, t, m, o) {
      occhiello(c, s.occhiello, X, Y_OCC, { a: E(t, m.occhiello), tinta: o.tinta });
      icona(c, s.simbolo, ICX, ICY, ICR, E(t, m.segno));
      if (m.segno) suona("segno", "tratto", m.segno.t0, { d: .45, g: .7 });
      pila(k => [
        s.titolo && T(c, s.titolo, { max: 112 * k, righe: 4 }, { ...B(t, m.titolo), ev: EV(t, m.titolo), tinta: o.tinta }),
        ...paragrafi(s.testo).map((p, i) => T(c, p, corpo(64 * k), { ...B(t, m["p" + i]), ev: EV(t, m["p" + i]), tinta: o.tinta }, i ? 30 : 76)),
      ]);
    },
  },
  // Un elenco breve (esempi, non-esempi, passi) e la frase che lo chiude
  elenco: {
    battute: s => [[
      occ(s),
      ...voci(s).map((v, i) => ({ id: "v" + i, testo: v, anticipo: .6, ruolo: "titolo" })),
      s.testo && { id: "testo", testo: s.testo, pausa: .25, ruolo: "corpo" },
    ], { da: .05 }],
    disegna(c, s, t, m, o) {
      occhiello(c, s.occhiello, X, Y_OCC, { a: E(t, m.occhiello), tinta: o.tinta });
      pila(k => [
        ...voci(s).map((v, i) => {
          const b = componi(c, v, { px: 78 * k, peso: 700, larg: 720, inter: 1.1 }), bat = m["v" + i];
          return { alt: Math.max(b.alt, 100 * k), prima: i ? 52 : 0, dis: y => {
            segnoElenco(c, s.segno, i, X + 50, y + 48 * k, 46 * k, PI(t, bat, .4)); suona("s" + i, "tratto", bat.t0, { d: .3, g: .6, v: i });
            scriviB(c, b, X + 134, y + 2, { ...B(t, bat), tinta: o.tinta });
          } };
        }),
        s.testo && T(c, s.testo, corpo(64 * k), { ...B(t, m.testo), ev: EV(t, m.testo), tinta: o.tinta }, 96),
      ]);
    },
  },
  // Due o tre righe «nome → che cosa vuol dire», dopo una o due frasi
  coppie: {
    battute: s => [[
      occ(s),
      ...paragrafi(s.testo, 2).map((p, i) => ({ id: "p" + i, testo: p, ruolo: "corpo" })),
      ...(s.coppie || []).slice(0, 3).map((q, i) => ({ id: "c" + i, testo: `${q.nome || ""} ${q.cosa || ""}`, anticipo: .7, pausa: i ? 0 : .15 })),
    ], { da: .05 }],
    disegna(c, s, t, m, o) {
      occhiello(c, s.occhiello, X, Y_OCC, { a: E(t, m.occhiello), tinta: o.tinta });
      const riga = (yy, q, i, a, k) => {
        if (a <= 0) return;
        let pn = 68 * k, pc = 62 * k, wn, wc;
        for (;;) {                                 // la riga intera deve stare nella pagina
          c.font = `800 ${pn}px ${F_TIT}`; wn = c.measureText(q.nome || "").width;
          c.font = `500 ${pc}px ${F_TXT}`; wc = c.measureText(q.cosa || "").width;
          if (130 + wn + 152 + wc <= LG || pn < 40) break;
          pn *= .94; pc *= .94;
        }
        if (130 + wn + 152 + wc > LG + 1) TAGLIATO = true;
        icona(c, q.segno || "punto", X + 50, yy + 50 * k, 48 * k, a, q.segno ? "menta" : "limone");
        c.save(); c.globalAlpha *= clamp(a); c.translate(0, (1 - a) * 14); c.textAlign = "left"; c.textBaseline = "top";
        c.font = `800 ${pn}px ${F_TIT}`; c.fillStyle = INK; c.fillText(q.nome || "", X + 130, yy + 8);
        freccia(c, X + 130 + wn + 28, yy + 54 * k, X + 130 + wn + 124, yy + 54 * k, { a: clamp(a * 1.2), chiave: "cp" + i });
        c.font = `500 ${pc}px ${F_TXT}`; c.fillStyle = TESTO; c.fillText(q.cosa || "", X + 130 + wn + 152, yy + 12);
        c.restore();
      };
      pila(k => [
        ...paragrafi(s.testo, 2).map((p, i) => T(c, p, corpo(66 * k, i ? { peso: 600, colore: INK } : {}), { ...B(t, m["p" + i]), ev: EV(t, m["p" + i]), tinta: o.tinta }, 60)),
        ...(s.coppie || []).slice(0, 3).map((q, i) => ({ alt: 100 * k, prima: i ? 44 : 100, dis: y => { suona("c" + i, "tratto", m["c" + i].t0 + .05, { d: .35, g: .65, v: i }); riga(y, q, i, E(t, m["c" + i]), k); } })),
      ]);
    },
  },
  // Due o tre blocchi messi a confronto (un nome grande e che cosa fa), e la frase che chiude
  confronto: {
    battute: s => [[
      occ(s),
      ...(s.blocchi || []).slice(0, 3).flatMap((b, i) => [
        nudo(b.nome) && { id: "n" + i, testo: b.nome, ruolo: "titolo", anticipo: .5 },
        { id: "b" + i, testo: b.testo || "", ruolo: "corpo" },
      ]),
      s.testo && { id: "testo", testo: s.testo, pausa: .2, ruolo: "corpo" },
    ], { da: .05 }],
    disegna(c, s, t, m, o) {
      occhiello(c, s.occhiello, X, Y_OCC, { a: E(t, m.occhiello), tinta: o.tinta });
      pila(k => [
        ...(s.blocchi || []).slice(0, 3).map((q, i) => {
          const bn = adatta(c, q.nome || "", { max: 96 * k, min: 44, larg: 720, righe: 1, bilancia: false });
          const b = componi(c, q.testo || "", corpo(60 * k, { larg: 720 })), bNome = m["n" + i], bTesto = m["b" + i], primo = bNome || bTesto;
          return { alt: bn.px * 1.3 + b.alt, prima: i ? 70 : 0, dis: y => {
            icona(c, q.segno || "punto", X + 58, y + 60 * k, 56 * k, PI(t, primo, .4)); suona("s" + i, "tratto", primo.t0, { d: .3, g: .6, v: i });
            if (bNome) scriviB(c, bn, X + 150, y, { ...B(t, bNome), tinta: o.tinta });
            scriviB(c, b, X + 150, y + bn.px * 1.3, { colore: TESTO, ...B(t, bTesto), ev: EV(t, bTesto, .3, .6), tinta: TINTA_SEGNO[q.segno] || o.tinta });
          } };
        }),
        s.testo && T(c, s.testo, corpo(60 * k, { peso: 600, colore: INK }), { ...B(t, m.testo), ev: EV(t, m.testo), tinta: o.tinta }, 96),
      ]);
    },
  },
  // Un grafico a soggetto singolo che si disegna punto per punto, con una o due note sotto
  grafico: {
    battute: s => {
      const g = datiGrafico(s), tg = tempiGrafico(g.fasi);
      return [[
        occ(s),
        s.titolo && { id: "titolo", testo: s.titolo, anticipo: .5, ruolo: "titolo" },
        { id: "grafico", entra: .7, gesto: tg.tutto - .4 },
        s.nota && { id: "nota", con: "grafico", dopo: tg.fine[0] + .2, testo: s.nota, ruolo: "corpo" },
        s.testo && { id: "testo", testo: s.testo, ruolo: "corpo" },
      ], { da: .05 }];
    },
    disegna(c, s, t, m, o) {
      occhiello(c, s.occhiello, X, Y_OCC, { a: E(t, m.occhiello), tinta: o.tinta });
      if (s.titolo) { const b = adatta(c, s.titolo, { max: 78, larg: LG, righe: 2, bilancia: true }); scriviB(c, b, X, 494, { ...B(t, m.titolo), tinta: o.tinta }); }
      const g = datiGrafico(s);
      grafico(c, X, 700, 832, 520, t - m.grafico.t0, { ...g, asseY: s.asse_y || "", asseX: s.asse_x || "", tinta: o.tinta, chiave: "gr" + (s.grafico || ""), da: m.grafico.t0 });
      const sotto = (str, bat, sfuma, ev) => {                 // sfuma: la nota se ne va quando arriva la frase finale
        const a = E(t, bat) * sfuma;
        if (!str || !bat || (a <= 0 && !REG)) return;
        const b = adatta(c, str, { ...corpo(56), max: 56, min: 40, larg: 834, righe: 3, inter: 1.28 });
        if (a > 0 && 1264 + b.alt > H - ZONE.reel.basso + 8) TAGLIATO = true;
        scriviB(c, b, X, 1264, { ...B(t, bat), a, sfuma, ev, colore: TESTO, tinta: o.tinta });
      };
      sotto(s.nota, m.nota, m.testo ? 1 - dolce(L(t, m.testo.t0 - .35, .35)) : 1, EV(t, m.nota));
      sotto(s.testo, m.testo, 1, EV(t, m.testo, .3, .8));
    },
  },
  // Una formulazione barrata e, sotto la freccia, quella giusta
  trasforma: {
    battute: s => [[
      occ(s),
      { id: "da", testo: s.da, ruolo: "titolo" },
      { id: "barra", entra: 0, gesto: .5 },
      { id: "freccia", entra: .5 },
      { id: "a", con: "freccia", dopo: .3, testo: s.a, ruolo: "titolo" },
      s.simbolo && { id: "segno", con: "a", dopoVis: .6, entra: .6 },
    ], { da: .05 }],
    disegna(c, s, t, m, o) {
      occhiello(c, s.occhiello, X, Y_OCC, { a: E(t, m.occhiello), tinta: o.tinta });
      icona(c, s.simbolo, ICX, ICY, ICR, E(t, m.segno));
      suona("barra", "tratto", m.barra.t0, { d: .5, g: .9 }); suona("freccia", "tratto", m.freccia.t0, { d: .4, g: .7, v: 3 });
      if (m.segno) suona("segno", "tratto", m.segno.t0, { d: .45, g: .7, v: 5 });
      pila(k => [
        T(c, s.da || "", { max: 96 * k, righe: 2, colore: GRIGIO }, { ...B(t, m.da), barrato: L(t, m.barra.t0, .5), tinta: o.tinta }),
        { alt: 150 * k, prima: 36, dis: y => freccia(c, X + 64, y, X + 64, y + 150 * k, { a: E(t, m.freccia), spessore: 7, punta: 30, chiave: "giu" }) },
        T(c, s.a || "", { max: 96 * k, righe: 4, inter: 1.1 }, { ...B(t, m.a), ev: EV(t, m.a, .25, .7), tinta: o.tinta }, 50),
      ]);
    },
  },
  // Il rimando al carosello e le fonti
  chiusura: {
    battute: s => [[
      { id: "titolo", testo: s.titolo, ruolo: "titolo" },
      s.fonti && { id: "fonti", con: "titolo", dopoVis: .5, lettura: 1, conta: true },
    ], { coda: .4 }],
    disegna(c, s, t, m, o) {
      if (m.titolo.scrive === "macchina") suona("fine", "campanello", m.titolo.vis + .12, { g: .8 });     // il campanello di fine riga chiude il reel
      pila(k => [
        T(c, s.titolo || "", { max: 96 * k, righe: 4, inter: 1.1 }, { ...B(t, m.titolo), ev: EV(t, m.titolo, .3, .7), tinta: o.tinta }),
        s.fonti && T(c, s.fonti, corpo(40 * k, { colore: GRIGIO, inter: 1.36, fonti: true }), { a: E(t, m.fonti) }, 84),
      ]);
    },
  },
};

// ---------------------------------------------------------------- le vignette animate
// Una scenetta che si muove al posto di una scritta (dal 24/12/2026, per un reel di Natale): una
// figura a soli contorni apre il pacco, resta di sasso, urla, e poi dice la frase di cortesia a viso tirato, guardando
// chi ascolta (un uditorio immaginario: per questo è tratteggiato). Come tutto il resto è una funzione del tempo della
// scena: lo stesso fotogramma esce uguale nell'anteprima e nel video. I gesti durano sempre uguale, non seguono il ritmo.
const { sagoma, tracciatoIn, maglioneRenne } = C.PEZZI;
const FOGLIO = "#fffdf8";
const tra = (a, b, k) => a + (b - a) * k;
const rimbalzo = x => { x = clamp(x); return 1 + 2.70158 * Math.pow(x - 1, 3) + 1.70158 * Math.pow(x - 1, 2); };    // arriva, va un filo oltre, torna
const fase = (ts, da, d) => clamp((ts - da) / d);
// Un braccio: un tubo a contorni dalla spalla (sx, sy) al polso (hx, hy), che piega verso il gomito (ex, ey)
function braccio(c, sx, sy, hx, hy, ex, ey) {
  const via = () => { c.beginPath(); c.moveTo(sx, sy); c.quadraticCurveTo(ex, ey, hx, hy); };
  c.lineCap = "round";
  via(); c.lineWidth = 42; c.strokeStyle = INK; c.stroke();
  via(); c.lineWidth = 29; c.strokeStyle = FOGLIO; c.stroke();
}
// Una mano a manopola (palmo e pollice in una sagoma sola): il polso è in (x, y), «lato» dice da che parte sta il pollice
function mano(c, x, y, gradi, lato, k = 1) {
  c.save(); c.translate(x, y); c.rotate(gradi * Math.PI / 180); c.scale(k, k);
  const forme = [() => c.ellipse(lato * 25, -30, 10, 18, lato * .45, 0, 7), () => tracciatoIn(c, -25, -62, 50, 66, 21)];
  c.lineJoin = "round"; c.lineWidth = 13; c.strokeStyle = INK;
  forme.forEach(f => { c.beginPath(); f(); c.stroke(); });
  c.fillStyle = FOGLIO; forme.forEach(f => { c.beginPath(); f(); c.fill(); });
  c.restore();
}
// Il viso. e = { occhi, pupilla: raggi; guarda: [dx, dy]; chiusi: strizzati; stretto: la palpebra di sotto che sale;
// ciglia: quanto stanno alte; piega: > 0 l'estremo interno sale (in ansia), < 0 scende; bocca: sorriso | o | urlo | linea |
// tirata; apre: 0-1; goccia: 0-1; dx, dy, gira (gradi), k: la testa che si sposta, si inclina, si gonfia;
// ciuffo: false per chi ha già i suoi capelli (la figura di «Qui prende!») }
function viso(c, cx, cy, e) {
  c.save(); c.translate(cx + (e.dx || 0), cy + (e.dy || 0)); c.rotate((e.gira || 0) * Math.PI / 180); c.scale(e.k || 1, e.k || 1);
  c.lineJoin = "round"; c.lineCap = "round"; c.strokeStyle = INK;
  [-1, 1].forEach(d => { c.beginPath(); c.ellipse(d * 108, 8, 17, 27, 0, 0, 7); c.fillStyle = FOGLIO; c.fill(); c.lineWidth = 6; c.stroke(); });
  c.beginPath(); c.ellipse(0, 0, 108, 118, 0, 0, 7); c.fillStyle = FOGLIO; c.fill(); c.lineWidth = 7; c.stroke();
  if (e.ciuffo !== false) { c.lineWidth = 6; c.beginPath(); c.moveTo(-40, -110); c.quadraticCurveTo(-14, -152, 16, -124); c.moveTo(-8, -116); c.quadraticCurveTo(22, -160, 50, -118); c.stroke(); }
  const oy = -18, ox = 42;
  [-1, 1].forEach(d => {
    const x = d * ox;
    if (e.chiusi) {                                   // strizzati: > <
      c.lineWidth = 7; c.beginPath(); c.moveTo(x + d * 16, oy - 17); c.lineTo(x - d * 13, oy); c.lineTo(x + d * 16, oy + 17); c.stroke();
    } else if (e.batte) {                             // un battito di ciglia
      c.lineWidth = 6; c.beginPath(); c.moveTo(x - e.occhi, oy + 2); c.quadraticCurveTo(x, oy + e.occhi * .7, x + e.occhi, oy + 2); c.stroke();
    } else {
      const r = e.occhi, st = e.stretto || 0;          // stretto: la guancia sale e schiaccia l'occhio da sotto
      const occhio = () => { c.beginPath(); c.arc(x, oy, r, Math.PI, 0); c.quadraticCurveTo(x + r, oy + r * tra(.55, .1, st), x + r * .6, oy + r * tra(.8, .34, st));
        c.quadraticCurveTo(x, oy + r * tra(1.2, .0, st), x - r * .6, oy + r * tra(.8, .34, st)); c.quadraticCurveTo(x - r, oy + r * tra(.55, .1, st), x - r, oy); c.closePath(); };
      occhio(); c.fillStyle = "#fff"; c.fill();
      c.save(); occhio(); c.clip(); c.beginPath(); c.arc(x + e.guarda[0], oy + e.guarda[1], e.pupilla, 0, 7); c.fillStyle = INK; c.fill(); c.restore();
      occhio(); c.lineWidth = 5; c.stroke();
      if (st > .5) { c.lineWidth = 4; c.beginPath(); c.moveTo(x - r * .8, oy + r * .9); c.quadraticCurveTo(x, oy + r * .62, x + r * .8, oy + r * .9); c.stroke(); }
    }
    const sy = oy - e.ciglia - (e.storto || 0) * (d < 0 ? 15 : -6), p = e.piega || 0;      // storto: un sopracciglio su, l'altro giù
    c.lineWidth = 7; c.beginPath(); c.moveTo(x + d * 25, sy + p * 9); c.quadraticCurveTo(x, sy - 5 - Math.abs(p) * 2, x - d * 21, sy - p * 15); c.stroke();
  });
  const a = e.apre == null ? 1 : e.apre;
  if (e.bocca === "sorriso") { c.lineWidth = 6; c.beginPath(); c.moveTo(-27, 46); c.quadraticCurveTo(0, 46 + 26 * a, 27, 46); c.stroke(); }
  else if (e.bocca === "linea") { c.lineWidth = 6; c.beginPath(); c.moveTo(-22, 56); c.quadraticCurveTo(0, 52, 22, 57); c.stroke(); }
  else if (e.bocca === "giu") { c.lineWidth = 6; c.beginPath(); c.moveTo(-25, 64); c.quadraticCurveTo(0, 64 - 24 * a, 25, 64); c.stroke(); }
  else if (e.bocca === "ride") {                       // il sorriso aperto
    const bocca = () => { c.beginPath(); c.moveTo(-36, 42); c.quadraticCurveTo(0, 50, 36, 42); c.bezierCurveTo(32, 42 + 58 * a, -32, 42 + 58 * a, -36, 42); c.closePath(); };
    bocca(); c.fillStyle = INK; c.fill();
    c.save(); bocca(); c.clip(); c.beginPath(); c.ellipse(0, 46 + 46 * a, 20, 13, 0, 0, 7); c.fillStyle = COLORI.rosa[0]; c.fill(); c.restore();
    bocca(); c.lineWidth = 6; c.stroke();
  }
  else if (e.bocca === "o") { c.beginPath(); c.ellipse(0, 58, 13 * (.5 + .5 * a), 18 * a, 0, 0, 7); c.fillStyle = INK; c.fill(); }
  else if (e.bocca === "urlo") {
    const bocca = () => { c.beginPath(); c.ellipse(0, 60, 40 * (.6 + .4 * a), 50 * a, 0, 0, 7); };
    bocca(); c.fillStyle = INK; c.fill();
    c.save(); bocca(); c.clip(); c.beginPath(); c.ellipse(0, 60 + 44 * a, 28, 22, 0, 0, 7); c.fillStyle = COLORI.rosa[0]; c.fill(); c.restore();
    bocca(); c.lineWidth = 6; c.stroke();
  } else if (e.bocca === "tirata") {
    const w = 104 * (.55 + .45 * a), h = 36, tr = e.trema || 0;
    c.beginPath(); tracciatoIn(c, -w / 2 + tr, 40, w, h, 15); c.fillStyle = "#fff"; c.fill(); c.lineWidth = 6; c.stroke();
    c.lineWidth = 4; c.beginPath(); c.moveTo(-w / 2 + 6 + tr, 58); c.lineTo(w / 2 - 6 + tr, 58);
    [-.5, -.25, 0, .25, .5].forEach(q => { c.moveTo(q * (w - 22) + tr, 42); c.lineTo(q * (w - 22) + tr, 74); });
    c.stroke();
    c.lineWidth = 5; [-1, 1].forEach(d => { c.beginPath(); c.moveTo(d * (w / 2 + 12), 38); c.quadraticCurveTo(d * (w / 2 + 24), 58, d * (w / 2 + 12), 78); c.stroke(); });
  }
  if (e.goccia > 0) {                                  // la goccia di sudore sulla tempia
    const g = e.goccia, gx = 84, gy = -64 + 30 * g;
    c.save(); c.globalAlpha *= clamp(g * 3) * clamp((1 - g) * 6 + .0);
    c.beginPath(); c.moveTo(gx, gy - 20); c.bezierCurveTo(gx + 15, gy, gx + 12, gy + 15, gx, gy + 15); c.bezierCurveTo(gx - 12, gy + 15, gx - 15, gy, gx, gy - 20);
    c.fillStyle = COLORI.cielo[0]; c.fill(); c.lineWidth = 4; c.stroke(); c.restore();
  }
  c.restore();
}
// Chi ascolta: una sagoma tratteggiata che si affaccia da destra, con il suo nome sopra
// «neutra»: senza la crocchia e gli occhiali della zia, per chi ascolta in una scenetta qualsiasi
function uditorio(c, a, nome, neutra) {
  if (a <= 0) return;
  const x = 962, y = 806;
  c.save(); c.globalAlpha *= clamp(a); c.translate((1 - ease(a)) * 70, 0);
  c.lineCap = "round"; c.lineJoin = "round"; c.strokeStyle = GRIGIO; c.fillStyle = FOGLIO;
  c.setLineDash([13, 11]); c.lineWidth = 5;
  c.beginPath(); c.moveTo(x - 108, y + 232); c.bezierCurveTo(x - 104, y + 126, x - 60, y + 96, x - 6, y + 88); c.bezierCurveTo(x + 50, y + 92, x + 96, y + 104, x + 118, y + 150); c.stroke();
  if (!neutra) { c.beginPath(); c.arc(x + 20, y - 92, 31, 0, 7); c.fill(); c.stroke(); }
  c.beginPath(); c.arc(x, y, 76, 0, 7); c.fill(); c.stroke();
  c.setLineDash([]); c.lineWidth = 4;
  if (neutra) {
    c.fillStyle = GRIGIO; [[-36, -8], [6, -8]].forEach(([dx, dy]) => { c.beginPath(); c.arc(x + dx, y + dy, 7, 0, 7); c.fill(); });
    c.beginPath(); c.moveTo(x - 36, y + 30); c.quadraticCurveTo(x - 15, y + 46, x + 6, y + 30); c.stroke();
  } else {
    [[-40, -6], [12, -6]].forEach(([dx, dy]) => { c.beginPath(); c.arc(x + dx, y + dy, 19, 0, 7); c.stroke(); });
    c.beginPath(); c.moveTo(x - 21, y - 8); c.lineTo(x - 7, y - 8); c.moveTo(x - 36, y + 34); c.quadraticCurveTo(x - 14, y + 50, x + 8, y + 34); c.stroke();
  }
  c.restore();
  if (nome) scritta(c, nome, x - 2, y - (neutra ? 112 : 148), { px: 34, colore: GRIGIO, a: clamp(a * 1.5 - .5) });
}
// Un fumetto che spunta dal basso verso l'alto, con la coda che arriva a (px, py)
function fumetto(c, x, y, w, h, px, py, a, pensa) {
  if (a <= 0) return;
  const k = .55 + .45 * rimbalzo(a);
  c.save(); c.globalAlpha *= clamp(a * 2.5); c.translate(px, py); c.scale(k, k); c.translate(-px, -py);
  const forme = [() => tracciatoIn(c, x, y, w, h, 46), () => { c.moveTo(px - 64, y + h - 10); c.lineTo(px, py); c.lineTo(px - 4, y + h - 10); c.closePath(); }];
  if (pensa) forme.splice(1, 1, () => c.arc(px - 44, y + h + 24, 17, 0, 7), () => c.arc(px - 16, py - 6, 10, 0, 7));     // un pensiero: due bolle al posto della coda
  c.lineJoin = "round"; c.lineWidth = 14; c.strokeStyle = INK;
  forme.forEach(f => { c.beginPath(); f(); c.stroke(); });
  c.fillStyle = "#fff"; forme.forEach(f => { c.beginPath(); f(); c.fill(); });
  c.restore();
}
// L'urlo: uno scoppio a punte che trema, con la scritta dentro
function scoppio(c, cx, cy, rx, ry, testo, a, ts) {
  if (a <= 0) return;
  const n = 15, k = (.45 + .55 * rimbalzo(a)) * (1 + .025 * Math.sin(ts * 46));
  c.save(); c.globalAlpha *= clamp(a * 3); c.translate(cx, cy); c.scale(k, k); c.rotate(.02 * Math.sin(ts * 31));
  c.beginPath();
  for (let i = 0; i < n * 2; i++) {
    const g = i / (n * 2) * Math.PI * 2 - Math.PI / 2, r = i % 2 ? .7 : 1 + .09 * Math.sin(i * 2.3);
    const x = Math.cos(g) * rx * r, y = Math.sin(g) * ry * r;
    if (i) c.lineTo(x, y); else c.moveTo(x, y);
  }
  c.closePath(); c.fillStyle = matita(c, "limone"); c.fill(); c.lineJoin = "round"; c.lineWidth = 7; c.strokeStyle = INK; c.stroke();
  let px = 112; c.font = `800 ${px}px ${F_TIT}`;
  while (px > 48 && c.measureText(testo).width > rx * 1.12) { px -= 4; c.font = `800 ${px}px ${F_TIT}`; }
  c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
  c.fillText(testo, Math.sin(ts * 57) * 4, 6 + Math.cos(ts * 49) * 3);
  c.restore(); c.textAlign = "left";
}
// I tempi della scenetta del regalo (secondi dall'inizio del gesto): le mani smuovono il coperchio, lo alzano, lo
// lanciano dietro; frugano nella velina e tirano su il maglione; la faccia di sasso, in silenzio; l'urlo, sei-sette
// decimi dopo; chi ascolta si affaccia, il viso si tira, il fumetto con la frase. I tempi seguono le due registrazioni
// della carta (vedi «scarta» in static/suoni/CREDITI.md): la seconda finisce di colpo a 2,32 s dal suo inizio, ed è lì
// che cade la faccia di sasso.
const RG = { carta: .2, smuovi: .4, alza: 1.2, via: 1.9, pesca: 2.2, su: 2.7, sasso: 3.52, urlo: 4.17, urloD: 1.12, zia: 5.4, tirato: 5.7, fumetto: 6, frase: 6.25 };
const Y_TAVOLO = 1416, Y_BORDO = 1225, CX = 540, CY_TESTA = 792, K_TESTA = 1.18;
function scenettaRegalo(c, s, t, m, o) {
  const t0 = m.scena.t0, ts = t - t0, tinta = o.tinta, bat = m.frase;
  const fineFrase = bat.t0 + bat.entra;
  // la firma del fotogramma: finché qualcosa si muove ogni fotogramma è diverso; poi contano solo lucine e tremito
  if (t < fineFrase + .1) segna(t); else segna(Math.floor(ts * 12));
  if (REG) {
    // la carta del pacco: due registrazioni della stessa famiglia (v sceglie quale, senza cambiarne l'altezza)
    suona("carta1", "scarta", t0 + RG.carta, { v: 4 });
    suona("carta2", "scarta", t0 + RG.alza, { v: 13 });
    suona("urlo", "urlo", t0 + RG.urlo, { v: 4 });
    suona("zia", "tratto", t0 + RG.zia, { d: .4, g: .55, v: 5 });
  }
  occhiello(c, s.occhiello, X, Y_OCC, { a: E(t, m.occhiello) * (1 - fase(ts, RG.urlo - .1, .2)), tinta });
  const inUrlo = ts >= RG.urlo && ts < RG.urlo + RG.urloD;
  const scossa = inUrlo ? Math.sin(ts * 82) * 5 * clamp((RG.urlo + RG.urloD - ts) * 5) : 0;
  const tremito = ts >= RG.tirato ? Math.sin(Math.floor(ts * 12) * 2.4) * 1.6 : 0;
  // il coperchio: fermo, smosso, alzato, poi vola a posarsi dietro lo scatolo
  const kSm = fase(ts, RG.smuovi, RG.alza - RG.smuovi), kAl = dolce(fase(ts, RG.alza, RG.via - RG.alza)), kVia = dolce(fase(ts, RG.via, .5));
  const cop = { x: tra(CX, 800, kVia), y: tra(1195 - 110 * kAl, 1326, kVia) - Math.sin(Math.PI * kVia) * 90,
    g: tra(Math.sin(kSm * Math.PI * 5) * .04 * (1 - kAl), .42, kVia) };
  // il maglione: quanto è ancora giù nello scatolo
  const kSu = rimbalzo(fase(ts, RG.su, .75)), giu = 270 * (1 - kSu), fuori = ts >= RG.su;
  // le mani: ai capi del coperchio, poi a frugare nello scatolo, poi sulle spalle del maglione. { x, y: il polso; g: gradi; ex, ey: il gomito }
  const tiene = ts < RG.via, kPe = dolce(fase(ts, RG.via, RG.pesca - RG.via)), fruga = ts >= RG.pesca && !fuori ? Math.sin((ts - RG.pesca) * 34) : 0;
  const mani = [-1, 1].map(d => {
    if (fuori) return { x: CX + d * 104 + scossa, y: 1016 + giu, g: d * 8, ex: CX + d * tra(236, 188, kSu), ey: tra(1118, 1150, kSu) };
    const lx = CX + d * 240, ly = cop.y + 46 + d * 236 * Math.sin(cop.g);                     // il capo del coperchio
    if (tiene) return { x: lx, y: ly, g: d * -16, ex: CX + d * tra(250, 282, kAl), ey: tra(1122, 1062, kAl) };
    return { x: tra(lx, CX + d * 96, kPe) + fruga * 7 * d, y: tra(ly, 1300, kPe) + fruga * 5, g: tra(d * -16, d * 8, kPe), ex: CX + d * tra(282, 236, kPe) + fruga * 4, ey: tra(1062, 1118, kPe) };
  });
  linea(c, [[108, Y_TAVOLO], [972, Y_TAVOLO]], { spessore: 6, chiave: "tavolo" });
  // il busto e il collo
  c.lineJoin = "round"; c.lineCap = "round";
  sagoma(c, () => tracciatoIn(c, 388, 944, 304, 470, 78), FOGLIO, 7);
  c.lineWidth = 6; c.strokeStyle = INK; c.beginPath(); c.moveTo(498, 948); c.lineTo(540, 992); c.lineTo(582, 948); c.stroke();
  // il coperchio (prima in mano, poi posato dietro lo scatolo)
  const coperchio = () => {
    c.save(); c.translate(cop.x, cop.y); c.rotate(cop.g);
    sagoma(c, () => c.rect(-228, -30, 456, 60), matita(c, tinta), 7);
    c.fillStyle = COLORI.limone[0]; c.fillRect(-30, -30, 60, 60); c.lineWidth = 5; c.strokeStyle = INK; c.strokeRect(-30, -30, 60, 60);
    [-1, 1].forEach(d => sagoma(c, () => c.ellipse(d * 36, -50, 36, 20, d * .5, 0, 7), COLORI.limone[0], 5));
    sagoma(c, () => c.arc(0, -38, 14, 0, 7), COLORI.limone[0], 5);
    c.restore();
  };
  if (kVia >= .5) coperchio();
  [-1, 1].forEach((d, i) => braccio(c, CX + d * 118, 972, mani[i].x, mani[i].y - 8, mani[i].ex, mani[i].ey));
  // la carta velina, che si apre quando il coperchio se ne va e fruscia mentre le mani frugano
  if (kVia > 0) {
    const v = ease(kVia);
    sagoma(c, () => {
      c.moveTo(338, Y_BORDO + 6);
      [[372, 62], [410, 20], [446, 66], [486, 26], [540, 58], [594, 26], [634, 66], [670, 20], [708, 62]].forEach(([x, h], i) => c.lineTo(x + fruga * (i % 2 ? 5 : -4), Y_BORDO + 6 - h * v * (1 + fruga * (i % 3 - 1) * .16)));
      c.lineTo(742, Y_BORDO + 6); c.closePath();
    }, FOGLIO, 5);
  }
  // il maglione che sale (quello che è ancora sotto il bordo non si vede)
  if (fuori) {
    c.save(); c.beginPath(); c.rect(0, 0, W, Y_BORDO + 2); c.clip();
    c.translate(CX - 450 + scossa, 915 + giu);
    const passo = Math.floor(ts * 3.2);
    segna(passo);
    maglioneRenne(c, { luci: [0, 1, 2, 3].map(i => (passo + i) % 2 === 0), naso: passo % 2 === 0 });
    c.restore();
  }
  const disegnaMani = () => mani.forEach((p, i) => mano(c, p.x, p.y, p.g, i ? -1 : 1));
  if (!tiene) disegnaMani();
  // lo scatolo, il nastro, il biglietto
  sagoma(c, () => c.rect(330, Y_BORDO, 420, Y_TAVOLO - Y_BORDO - 2), matita(c, tinta), 7);
  c.fillStyle = COLORI.limone[0]; c.fillRect(510, Y_BORDO, 60, Y_TAVOLO - Y_BORDO - 2); c.lineWidth = 5; c.strokeStyle = INK; c.strokeRect(510, Y_BORDO, 60, Y_TAVOLO - Y_BORDO - 2);
  c.lineWidth = 4; c.beginPath(); c.moveTo(306, 1290); c.lineTo(330, 1268); c.stroke();
  c.save(); c.translate(204, 1326); c.rotate(-.14);
  sagoma(c, () => tracciatoIn(c, -106, -46, 212, 92, 13), FOGLIO, 5);
  c.font = `700 28px ${F_TIT}`; c.fillStyle = INK; c.textBaseline = "alphabetic"; c.textAlign = "center";
  c.fillText("con affetto,", 0, -4); c.fillText(s.uditorio || "la zia", 0, 28); c.textAlign = "left";
  c.restore();
  if (kVia < .5) coperchio();
  if (tiene) disegnaMani();
  // chi ascolta, e il viso
  const kZia = fase(ts, RG.zia, .45);
  uditorio(c, kZia, s.uditorio || "la zia");
  let e;
  if (ts < RG.sasso) e = { occhi: 17, pupilla: 7, guarda: [0, tra(5, 9, kPe)], ciglia: tra(40, 47, kSu), bocca: "sorriso", apre: tra(.7, 1, kSm), dy: -5 * Math.sin(Math.PI * kAl) };
  else if (ts < RG.urlo) { const k = rimbalzo(fase(ts, RG.sasso, .22)); e = { occhi: tra(17, 29, k), pupilla: tra(7, 4.5, k), guarda: [0, 7], ciglia: tra(46, 70, k), bocca: "o", apre: k, dy: -9 * k }; }
  else if (inUrlo) { const k = rimbalzo(fase(ts, RG.urlo, .16)); e = { chiusi: true, ciglia: 34, piega: -1, bocca: "urlo", apre: k, dx: scossa, dy: -14, k: 1 + .05 * k }; }
  else if (ts < RG.tirato) { const k = ease(fase(ts, RG.zia, .3)); e = { occhi: 23, pupilla: 6, guarda: [13 * k, 2 - 2 * k], ciglia: 56, piega: .4, bocca: "linea" }; }
  else {
    const k = rimbalzo(fase(ts, RG.tirato, .25));
    e = { occhi: 22, pupilla: 6.5, guarda: [13, -3], stretto: k, ciglia: 49, piega: 1, bocca: "tirata", apre: k, trema: tremito, gira: 3.5 * k, dx: tremito * .4,
      goccia: fase(ts, RG.tirato + .15, 1.5) };
  }
  viso(c, CX, CY_TESTA, { ...e, k: (e.k || 1) * K_TESTA });
  // lo sgomento: lineette e «?!»
  const kSa = fase(ts, RG.sasso, .2) * (1 - fase(ts, RG.urlo - .08, .12));
  if (kSa > 0) {
    c.save(); c.globalAlpha *= kSa;
    c.lineWidth = 6; c.strokeStyle = INK; c.lineCap = "round";
    [[366, 690, 330, 662], [352, 742, 308, 738], [366, 794, 328, 816]].forEach(([x0, y0, x1, y1]) => { c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke(); });
    c.font = `800 98px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "left"; c.textBaseline = "alphabetic"; c.fillText("?!", 706, 726 - 10 * rimbalzo(kSa));
    c.restore();
  }
  // l'urlo, poi il fumetto con la frase
  const kUr = fase(ts, RG.urlo, .16) * (1 - fase(ts, RG.urlo + RG.urloD - .1, .14));
  scoppio(c, CX, 514, 404, 100, s.urlo || "AAAH!", kUr, ts);
  const kFu = fase(ts, RG.fumetto, .3), F = { x: 150, y: 410, w: 780, h: 176 };
  fumetto(c, F.x, F.y, F.w, F.h, 640, 646, kFu);
  if (kFu > 0 || REG) {
    const b = adatta(c, s.frase || "", { max: 72, min: 38, larg: F.w - 90, righe: 2, bilancia: true, inter: 1.08 });
    scriviB(c, b, F.x + 45, F.y + (F.h - b.alt) / 2 + 2, { ...B(t, bat), centro: true, salita: 0 });
  }
}
// ---------------------------------------------------------------- la scenetta da comporre
// La stessa lingua della scenetta del regalo, a pezzi che si combinano: la figura a soli contorni dietro il tavolo,
// un oggetto che fa il suo gesto con il suo suono vero, chi ascolta (tratteggiato) e da uno a quattro momenti in
// fila: un fumetto, la nuvoletta di un pensiero, un urlo, un silenzio con il suo segno. L'ultimo momento resta.
const ESPRESSIONI = {
  sereno: { occhi: 17, pupilla: 7, guarda: [0, 4], ciglia: 42, bocca: "sorriso", apre: .8 },
  contento: { occhi: 17, pupilla: 7.5, guarda: [0, 2], ciglia: 54, stretto: .5, bocca: "ride", apre: 1, dy: -6 },
  curioso: { occhi: 20, pupilla: 7, guarda: [0, 6], ciglia: 57, piega: .15, bocca: "o", apre: .42 },
  sorpreso: { occhi: 29, pupilla: 4.5, guarda: [0, 7], ciglia: 70, bocca: "o", apre: 1, dy: -9 },
  perplesso: { occhi: 20, pupilla: 6, guarda: [5, -2], ciglia: 50, storto: 1, bocca: "linea", gira: -4 },
  pensoso: { occhi: 18, pupilla: 7, guarda: [8, -9], ciglia: 52, piega: .2, bocca: "linea" },
  tirato: { occhi: 22, pupilla: 6.5, guarda: [13, -3], stretto: 1, ciglia: 49, piega: 1, bocca: "tirata", apre: 1, gira: 3.5 },
  triste: { occhi: 18, pupilla: 7, guarda: [0, 9], ciglia: 47, piega: 1, bocca: "giu", apre: 1, dy: 5 },
  arrabbiato: { occhi: 17, pupilla: 7, guarda: [0, 2], ciglia: 30, piega: -1, bocca: "giu", apre: .7 },
  urla: { chiusi: true, occhi: 17, pupilla: 7, guarda: [0, 0], ciglia: 34, piega: -1, bocca: "urlo", apre: 1, dy: -14, k: 1.05 },
  dopo: { occhi: 23, pupilla: 6, guarda: [0, 2], ciglia: 56, piega: .4, bocca: "linea" },              // dopo un urlo, prima di ricomporsi
};
const VISO_NUM = ["occhi", "pupilla", "ciglia", "piega", "stretto", "storto", "dy", "gira"];
// Da un'espressione all'altra: i numeri scivolano, la bocca si chiude e riapre nella forma nuova
function mescola(a, b, k) {
  if (k <= 0) return a;
  const e = { guarda: [tra(a.guarda[0], b.guarda[0], k), tra(a.guarda[1], b.guarda[1], k)], k: tra(a.k || 1, b.k || 1, k) };
  VISO_NUM.forEach(q => { e[q] = tra(a[q] || 0, b[q] || 0, k); });
  const prima = k < .4, x = prima ? a : b;
  e.bocca = x.bocca; e.chiusi = x.chiusi; e.apre = (x.apre ?? 1) * (prima ? 1 - k / .4 : Math.min(1.12, (k - .4) / .6));
  return e;
}
// Le pose delle mani (d: -1 la sinistra di chi guarda, 1 la destra): { x, y: il polso; g: gradi; ex, ey: il gomito }
const POSE = {
  riposo: d => ({ x: CX + d * 250, y: 1338, g: 180 - d * 5, ex: CX + d * 280, ey: 1160 }),              // le mani sul tavolo
  guance: d => ({ x: CX + d * 150, y: 918, g: d * -12, ex: CX + d * 262, ey: 1096 }),                   // le mani sul viso, per l'urlo
  parla: d => d > 0 ? { x: CX + 272, y: 1108, g: 24, ex: CX + 312, ey: 1250 } : null,                    // una mano accompagna le parole, l'altra resta dov'è
};
const lineette = (c, righe, sp = 5, colore = GRIGIO) => { c.lineWidth = sp; c.strokeStyle = colore; c.lineCap = "round"; righe.forEach(([x0, y0, x1, y1]) => { c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke(); }); };
// Gli oggetti sul tavolo. gesto: quanto dura il loro numero all'inizio; suoni: che cosa si sente, e quando; mani:
// dove stanno le mani finché nessun momento le sposta; disegna: l'oggetto al secondo ts della scena
const OGGETTI = {
  "": { gesto: .45 },
  // un libro aperto: una pagina gira
  libro: {
    gesto: 1.35, suoni: t0 => suona("og", "pagina", t0 + .42, { v: 2 }),
    disegna(c, ts, tinta) {
      const y = 1404, w = 204, h = 104;
      const pagina = (x, su) => () => { c.moveTo(CX, y - h + 2); c.quadraticCurveTo((CX + x) / 2, y - h - 34 - su, x, y - h - 6 - su * .55); c.lineTo(x, y - 12 - su * .55); c.quadraticCurveTo((CX + x) / 2, y - 40 - su, CX, y - 4); c.closePath(); };
      sagoma(c, () => tracciatoIn(c, CX - w - 16, y - h + 4, 2 * w + 32, h + 2, 10), matita(c, tinta), 7);
      [-1, 1].forEach(d => {
        sagoma(c, pagina(CX + d * w, 0), "#fff", 6);
        lineette(c, [0, 1, 2].map(i => [CX + d * 36, y - h + 26 + i * 24, CX + d * (w - 30), y - h + 12 + i * 24]), 4, "#c9c5d1");
      });
      const k = fase(ts, .38, .62);
      if (k > 0 && k < 1) { const a = Math.PI * dolce(k); sagoma(c, pagina(CX + Math.cos(a) * w, Math.sin(a) * 76), "#fff", 6); }
    },
  },
  // un foglio: la matita ci scrive tre righe
  foglio: {
    gesto: 1.55, suoni: t0 => suona("og", "penna", t0 + .25, { d: 1.1, v: 3 }),
    punta(ts) { const k = fase(ts, .25, 1.1) * 3, riga = Math.min(2, Math.floor(k)), q = k >= 3 ? 1 : k - riga; return [CX - 112 + 196 * q + Math.sin(ts * 40) * 3 * (k < 3), 1340 + riga * 23 + Math.sin(ts * 31) * 2 * (k < 3)]; },
    mani(d, ts) { if (d < 0) return POSE.riposo(d); const [x, y] = OGGETTI.foglio.punta(ts); return { x: x + 58, y: y - 96, g: 206, ex: CX + 300, ey: 1140 }; },
    disegna(c, ts, tinta) {
      sagoma(c, () => { c.moveTo(CX - 152, 1314); c.lineTo(CX + 152, 1314); c.lineTo(CX + 186, 1408); c.lineTo(CX - 186, 1408); c.closePath(); }, "#fff", 6);
      const k = fase(ts, .25, 1.1) * 3;
      lineette(c, [0, 1, 2].filter(i => k > i).map(i => [CX - 112, 1340 + i * 23, CX - 112 + 196 * clamp(k - i), 1340 + i * 23]), 5, COLORI[tinta] ? COLORI[tinta][2] || INK : INK);
    },
    sopra(c, ts) {                                       // la matita, tra le dita
      const [x, y] = OGGETTI.foglio.punta(ts);
      c.save(); c.translate(x, y); c.rotate(.5);
      sagoma(c, () => { c.moveTo(0, 0); c.lineTo(-9, -22); c.lineTo(9, -22); c.closePath(); }, "#fff", 4);
      sagoma(c, () => c.rect(-9, -112, 18, 90), COLORI.limone[0], 4);
      c.restore();
    },
  },
  // una sveglia: ticchetta tre volte, poi suona
  sveglia: {
    gesto: 2.45, suoni: t0 => { [0, 1, 2].forEach(i => suona("og" + i, i % 2 ? "tac" : "tic", t0 + .3 + i * .5, { v: i })); suona("ogd", "campanello", t0 + 1.8, {}); },
    disegna(c, ts, tinta) {
      const suona_ = fase(ts, 1.8, .06) * (1 - fase(ts, 2.3, .2)), passo = Math.min(3, Math.floor(Math.max(0, ts - .3) / .5 + 1) * (ts >= .3));
      c.save(); c.translate(CX + suona_ * Math.sin(ts * 74) * 6, 1304); c.rotate(suona_ * Math.sin(ts * 74) * .03);
      lineette(c, [[-44, 64, -62, 108], [44, 64, 62, 108]], 9, INK);
      [-1, 1].forEach(d => sagoma(c, () => c.ellipse(d * 58, -76, 34, 24, d * .62, Math.PI, 0), COLORI.limone[0], 6));
      lineette(c, [[0, -84, 0, -106]], 7, INK); sagoma(c, () => c.arc(0, -112, 10, 0, 7), INK, 0);
      sagoma(c, () => c.arc(0, 0, 86, 0, 7), matita(c, tinta), 7);
      sagoma(c, () => c.arc(0, 0, 64, 0, 7), "#fff", 5);
      lineette(c, [0, 1, 2, 3].map(i => { const a = i * Math.PI / 2; return [Math.sin(a) * 50, -Math.cos(a) * 50, Math.sin(a) * 58, -Math.cos(a) * 58]; }), 5, INK);
      lineette(c, [[0, 0, 0, -42], [0, 0, 26, 14]], 7, INK);
      const a = passo * Math.PI / 30 * 5 - .5; lineette(c, [[0, 0, Math.sin(a) * 50, -Math.cos(a) * 50]], 3.5, COLORI.rosa[2] || INK);
      sagoma(c, () => c.arc(0, 0, 6, 0, 7), INK, 0);
      c.restore();
      if (suona_ > 0) { c.save(); c.globalAlpha *= suona_; lineette(c, [[CX - 150, 1196, CX - 184, 1172], [CX - 170, 1240, CX - 212, 1232], [CX + 150, 1196, CX + 184, 1172], [CX + 170, 1240, CX + 212, 1232]], 6, INK); c.restore(); }
    },
  },
  // un telefono appoggiato: arriva una notifica
  telefono: {
    gesto: 1.4, suoni: t0 => suona("og", "campanello", t0 + .5, {}),
    disegna(c, ts, tinta) {
      const k = fase(ts, .5, .06) * (1 - fase(ts, 1.05, .2)), kN = rimbalzo(fase(ts, .5, .3));
      c.save(); c.translate(CX, 1410); c.rotate(-.09 + k * Math.sin(ts * 78) * .045);
      sagoma(c, () => tracciatoIn(c, -70, -232, 140, 230, 24), "#fff", 7);
      sagoma(c, () => tracciatoIn(c, -54, -206, 108, 168, 8), matita(c, tinta), 4);
      lineette(c, [[-18, -20, 18, -20]], 6, INK);
      if (kN > 0) {
        c.save(); c.translate(62, -226); c.scale(kN, kN);
        sagoma(c, () => c.arc(0, 0, 30, 0, 7), COLORI.rosa[0], 6);
        c.font = `800 38px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText("1", 0, 3); c.textAlign = "left";
        c.restore();
      }
      c.restore();
      if (k > 0) { c.save(); c.globalAlpha *= k; lineette(c, [[CX - 104, 1250, CX - 132, 1236], [CX - 108, 1300, CX - 142, 1300], [CX + 96, 1300, CX + 130, 1300], [CX + 92, 1350, CX + 122, 1364]], 6, INK); c.restore(); }
    },
  },
  // un pacco chiuso: le mani lo smuovono, la carta fruscia
  pacco: {
    gesto: 1.3, suoni: t0 => suona("og", "scarta", t0 + .15, { v: 4 }),
    gira: ts => Math.sin(fase(ts, .3, .85) * Math.PI * 5) * .04 * (1 - fase(ts, 1.05, .15)),
    mani(d, ts) { return { x: CX + d * 240, y: 1241 + d * 236 * Math.sin(OGGETTI.pacco.gira(ts)), g: d * -16, ex: CX + d * 252, ey: 1122 }; },
    disegna(c, ts, tinta) {
      sagoma(c, () => c.rect(330, Y_BORDO, 420, Y_TAVOLO - Y_BORDO - 2), matita(c, tinta), 7);
      c.fillStyle = COLORI.limone[0]; c.fillRect(510, Y_BORDO, 60, Y_TAVOLO - Y_BORDO - 2); c.lineWidth = 5; c.strokeStyle = INK; c.strokeRect(510, Y_BORDO, 60, Y_TAVOLO - Y_BORDO - 2);
      c.save(); c.translate(CX, 1195); c.rotate(OGGETTI.pacco.gira(ts));
      sagoma(c, () => c.rect(-228, -30, 456, 60), matita(c, tinta), 7);
      c.fillStyle = COLORI.limone[0]; c.fillRect(-30, -30, 60, 60); c.lineWidth = 5; c.strokeStyle = INK; c.strokeRect(-30, -30, 60, 60);
      [-1, 1].forEach(d => sagoma(c, () => c.ellipse(d * 36, -50, 36, 20, d * .5, 0, 7), COLORI.limone[0], 5));
      sagoma(c, () => c.arc(0, -38, 14, 0, 7), COLORI.limone[0], 5);
      c.restore();
    },
  },
};
const URLO_D = 1.12, COME = ["dice", "pensa", "urla", "tace"], VISO_DI = { dice: "sereno", pensa: "pensoso", urla: "urla", tace: "sorpreso" };
const momentiDi = s => (Array.isArray(s.momenti) ? s.momenti : []).filter(x => x && String(x.testo || "").trim())
  .map(x => ({ ...x, testo: String(x.testo).trim(), come: COME.includes(x.come) ? x.come : "dice", altro: x.chi === "altro" && x.come !== "urla" && x.come !== "tace" })).slice(0, 4);
// chi ascolta e non parla arriva un attimo prima dell'ultima frase, come la zia del regalo
// il gesto d'apertura: quello dell'oggetto, e comunque il tempo di leggere l'occhiello prima che il fumetto lo copra
const gestoScenetta = s => Math.max((OGGETTI[s.oggetto] || OGGETTI[""]).gesto, s.occhiello ? 1.3 : 0);
const arrivaAllaFine = (s, mom) => !!(s.uditorio && mom.length && !mom.some(x => x.altro) && ["dice", "pensa"].includes(mom[mom.length - 1].come));
function scenetta(c, s, t, m, o) {
  const t0 = m.scena.t0, ts = t - t0, tinta = o.tinta, og = OGGETTI[s.oggetto] || OGGETTI[""];
  const mom = momentiDi(s).map((x, i) => ({ ...x, b: m["m" + i] })).filter(x => x.b);
  mom.forEach(x => { x.parole = x.come === "dice" || x.come === "pensa"; x.da = x.parole ? x.b.t0 - .25 : x.b.t0; });
  const ultimo = mom[mom.length - 1], primoAltro = mom.find(x => x.altro), allaFine = arrivaAllaFine(s, mom);
  const tZia = primoAltro ? Math.max(t0 + .05, primoAltro.da - .6) : allaFine ? ultimo.da - .45 : null;
  const fermo = ultimo ? (ultimo.parole ? ultimo.b.vis : ultimo.b.fine) + .4 : t0 + gestoScenetta(s) + .4;
  const batte = (ts + 1.7) % 3.2 > 3.08;
  if (t < fermo) segna(t); else { segna(Math.floor(ts * 12)); segna(batte ? 1 : 0); }
  if (REG) {
    if (og.suoni) og.suoni(t0);
    if (tZia != null) suona("zia", "tratto", tZia, { d: .4, g: .55, v: 5 });
    mom.forEach((x, i) => { if (x.come === "urla") suona("u" + i, "urlo", x.b.t0, { v: 4 }); else if (x.parole) suona("f" + i, "tratto", x.da, { d: .3, g: .5, v: 6 + i }); });
  }
  occhiello(c, s.occhiello, X, Y_OCC, { a: E(t, m.occhiello) * (mom.length ? 1 - fase(t, mom[0].da - .3, .2) : 1), tinta });
  // il viso e le mani: uno stato per momento, e si scivola dall'uno all'altro
  const urlo = mom.find(x => x.come === "urla" && t >= x.b.t0 && t < x.b.t0 + URLO_D);
  const scossa = urlo ? Math.sin(ts * 82) * 5 * clamp((urlo.b.t0 + URLO_D - t) * 5) : 0;
  const kZia = tZia == null ? 0 : fase(t, tZia, .45);
  const verso = e => (kZia > 0 ? { ...e, guarda: [tra(e.guarda[0], 13, .85), tra(e.guarda[1], -1, .6)] } : e);
  const stati = [{ t: t0 - 9, e: s.oggetto ? { ...ESPRESSIONI.sereno, guarda: [0, 9] } : ESPRESSIONI.sereno, posa: null }];
  mom.forEach(x => {
    const nome = x.come === "urla" ? "urla" : ESPRESSIONI[x.viso] && x.viso !== "urla" && x.viso !== "dopo" ? x.viso : x.altro ? "curioso" : VISO_DI[x.come];
    stati.push({ t: x.da, e: x.come === "urla" || x.come === "tace" ? ESPRESSIONI[nome] : verso(ESPRESSIONI[nome]), posa: x.come === "urla" ? "guance" : x.come === "dice" && !x.altro ? "parla" : null, tirato: nome === "tirato" });
    if (x.come === "urla") stati.push({ t: x.b.t0 + URLO_D, e: ESPRESSIONI.dopo, posa: null });
  });
  let i = 0; while (i + 1 < stati.length && t >= stati[i + 1].t) i++;
  const ora = stati[i], prima = stati[Math.max(0, i - 1)], kE = i ? rimbalzo(fase(t, ora.t, .24)) : 1;
  const e = { ...mescola(prima.e, ora.e, kE) };
  if (ora.tirato) { const k = fase(t, ora.t, .25); e.trema = k >= 1 ? Math.sin(Math.floor(ts * 12) * 2.4) * 1.6 : 0; e.dx = e.trema * .4; e.goccia = fase(t, ora.t + .15, 1.5); }
  if (urlo) e.dx = scossa;
  if (batte && !e.chiusi) e.batte = true;
  const posa = (q, d) => (q.posa && POSE[q.posa](d)) || (og.mani ? og.mani(d, ts) : POSE.riposo(d));
  const kP = i ? dolce(fase(t, ora.t, .3)) : 1;
  const mani = [-1, 1].map(d => { const a = posa(prima, d), b = posa(ora, d), p = {}; ["x", "y", "g", "ex", "ey"].forEach(q => { p[q] = tra(a[q], b[q], kP); }); p.x += p.y < 1000 ? scossa : 0; return p; });
  linea(c, [[108, Y_TAVOLO], [972, Y_TAVOLO]], { spessore: 6, chiave: "tavolo" });
  c.lineJoin = "round"; c.lineCap = "round";
  sagoma(c, () => tracciatoIn(c, 388, 944, 304, 470, 78), FOGLIO, 7);
  c.lineWidth = 6; c.strokeStyle = INK; c.beginPath(); c.moveTo(498, 948); c.lineTo(540, 992); c.lineTo(582, 948); c.stroke();
  [-1, 1].forEach((d, j) => braccio(c, CX + d * 118, 972, mani[j].x, mani[j].y - 8, mani[j].ex, mani[j].ey));
  if (og.disegna) og.disegna(c, ts, tinta);
  const disegnaMani = su => mani.forEach((p, j) => { if ((p.y < 1000) === su) mano(c, p.x, p.y, p.g, (Math.cos(p.g * Math.PI / 180) > 0 ? -1 : 1) * (j ? 1 : -1)); });
  if (og.sopra) og.sopra(c, ts);
  disegnaMani(false);
  uditorio(c, kZia, s.uditorio || "", true);
  viso(c, CX, CY_TESTA, { ...e, k: (e.k || 1) * K_TESTA });
  disegnaMani(true);
  // i momenti: il segno di un silenzio, lo scoppio di un urlo, il fumetto o la nuvoletta con le parole
  const F = { x: 150, y: 410, w: 780, h: 176 };
  mom.forEach((x, j) => {
    // un silenzio è la reazione a quello che è appena stato detto: il fumetto di prima resta, e il segno resta fino al momento dopo
    const b = x.b, poi = mom[j + 1], poiParla = mom.slice(j + 1).find(y => y.come !== "tace");
    if (x.come === "tace") {
      const k = fase(t, b.t0, .2) * (poi ? 1 - fase(t, poi.da - .1, .12) : 1);
      if (k <= 0) return;
      c.save(); c.globalAlpha *= k;
      lineette(c, [[366, 690, 330, 662], [352, 742, 308, 738], [366, 794, 328, 816]], 6, INK);
      c.font = `800 98px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "left"; c.textBaseline = "alphabetic"; c.fillText(x.testo.slice(0, 3), 698, 748 - 10 * rimbalzo(k));
      c.restore();
    } else if (x.come === "urla") {
      scoppio(c, CX, 514, 404, 100, x.testo, fase(t, b.t0, .16) * (1 - fase(t, b.t0 + URLO_D - .1, .14)), ts);
    } else {
      const kIn = fase(t, x.da, .3), kVia = poiParla ? 1 - fase(t, poiParla.da - .14, .12) : 1;
      if (!REG && kIn * kVia <= 0) return;
      c.save(); c.globalAlpha *= kVia;
      fumetto(c, F.x, F.y, F.w, F.h, x.altro ? 828 : 640, x.altro ? 640 : 646, kIn, x.come === "pensa");
      const bl = adatta(c, x.testo, { max: 72, min: 34, larg: F.w - 90, righe: 2, bilancia: true, inter: 1.08 });
      scriviB(c, bl, F.x + 45, F.y + (F.h - bl.alt) / 2 + 2, { ...B(t, b), centro: true, salita: 0 });
      c.restore();
    }
  });
}
// ---------------------------------------------------------------- «Qui prende!»: i tre passi del selezionismo
// La vignetta di copertina del N°2 dei Principi che si muove (dal 29/12/2026). In una casa nuova il telefono non
// prende: chi telefona prova in corridoio, sul balcone, in cucina (la variazione); alla finestra le tacche si
// riempiono (la selezione); il giorno dopo va dritto alla finestra (la ritenzione). Sopra il riquadro c'è il passo
// con la sua riga, sotto il registro dei tentativi con il loro esito. La figura è quella della copertina
// (Carosello.PEZZI.vgPersona) con il viso dei reel. I gesti durano sempre uguale; le scritte seguono il ritmo.
const { vgPersona } = C.PEZZI;
const QP_PASSI = [["Variazione", "Compaiono risposte diverse."], ["Selezione", "Le conseguenze ne selezionano alcune."],
  ["Ritenzione", "Quelle selezionate si conservano."]];
// i passi come sono scritti nella scena (s.passi: [{ nome, riga }]); quello che manca resta quello di serie
const qpPassi = (s, base = QP_PASSI) => base.map(([nome, riga], i) => { const x = (Array.isArray(s.passi) ? s.passi : [])[i] || {};
  return [String(x.nome || "").trim() || nome, String(x.riga || "").trim() || riga]; });
// il riquadro (x, y, w, h nella pagina) e la figura dentro il riquadro (fx, fy: il centro della testa; k: la scala)
const QPG = { x: 96, y: 630, w: 888, h: 690, fx: 430, fy: 318, k: .7 };
// Le tappe: p = il luogo; da = quando il suo riquadro comincia a entrare; su = quando il telefono si alza; esito =
// quando si vede se prende; dopo = il giorno dopo. I tre passi cominciano a scriversi a QP.passi; ciglia = quando
// la figura batte le ciglia (mai mentre guarda l'esito).
const QP = { scorre: .4, fine: 10, passi: [1.9, 5.1, 8], ciglia: [1.45, 2.7, 6.4, 9.6],
  tappe: [{ p: 0, da: 0, su: .5, esito: .9 }, { p: 1, da: 1.3, su: 1.72, esito: 2.12 }, { p: 2, da: 2.55, su: 2.97, esito: 3.37 },
    { p: 3, da: 3.8, su: 4.22, esito: 4.62 }, { p: 0, da: 7.4, dopo: true }, { p: 3, da: 8, su: 8.4, esito: 8.75, dopo: true }] };
const qpNuvola = (c, x, y, k) => {
  const forme = [() => c.ellipse(x - 54 * k, y + 8 * k, 44 * k, 30 * k, 0, 0, 7), () => c.ellipse(x, y - 14 * k, 56 * k, 42 * k, 0, 0, 7),
    () => c.ellipse(x + 58 * k, y + 6 * k, 46 * k, 32 * k, 0, 0, 7), () => tracciatoIn(c, x - 96 * k, y + 2 * k, 196 * k, 38 * k, 19 * k)];
  c.lineWidth = 11; c.strokeStyle = INK; forme.forEach(f => { c.beginPath(); f(); c.stroke(); });
  c.fillStyle = matita(c, "cielo"); forme.forEach(f => { c.beginPath(); f(); c.fill(); });
};
// I quattro luoghi. nome: come sta scritto nel registro; mano: quale mano tiene il telefono (0 la sinistra di chi guarda);
// posa: dove arriva quella mano quando lo alza (in unità della figura, dal centro della testa: ux, uy; g: gradi; h:
// l'avambraccio); guarda: dove vanno gli occhi; terra: il piano che taglia il busto; appoggia: l'altra mano sta su quel
// piano; libera: dove sta l'altra mano se un piano non c'è; dietro e davanti: che cosa si disegna prima e dopo la figura
const QP_LUOGHI = [
  { nome: "corridoio", mano: 1, posa: { ux: 226, uy: 30, g: 14, h: 150 }, guarda: [11, 0], terra: 900,
    libera: { x: 430 - 172 * .7, y: 318 + 400 * .7, g: 180, h: 170, fuori: 4 },
    dietro(c) {
      sagoma(c, () => c.rect(52, 84, 196, 640), matita(c, "lilla"), 6);                    // la porta, con le sue specchiature
      sagoma(c, () => tracciatoIn(c, 84, 120, 132, 196, 8), null, 4); sagoma(c, () => tracciatoIn(c, 84, 396, 132, 330, 8), null, 4);
      sagoma(c, () => c.arc(224, 356, 11, 0, 7), COLORI.limone[0], 5);
      lineette(c, [[248, 648, 900, 648]], 5, INK);                                           // il battiscopa
      c.save(); c.translate(716, 112); c.rotate(.03);                                        // un quadro alla parete
      sagoma(c, () => c.rect(-96, -68, 192, 136), "#fff", 6);
      c.save(); c.beginPath(); c.rect(-80, -52, 160, 104); c.clip();
      sagoma(c, () => { c.moveTo(-90, 60); c.quadraticCurveTo(-44, -34, 8, 28); c.quadraticCurveTo(40, -8, 90, 34); c.lineTo(90, 60); c.closePath(); }, matita(c, "menta"), 4);
      sagoma(c, () => c.arc(46, -24, 14, 0, 7), COLORI.limone[0], 4);
      c.restore();
      sagoma(c, () => c.rect(-80, -52, 160, 104), null, 4);
      c.restore();
    } },
  { nome: "balcone", mano: 1, posa: { ux: 262, uy: -168, g: 22, h: 176 }, guarda: [9, -9], terra: 900,
    libera: { x: 430 - 236 * .7, y: 548 - 78 * .7, g: 185, h: 178, fuori: 18 },
    dietro(c) {
      qpNuvola(c, 160, 112, 1); qpNuvola(c, 770, 400, .78);
      // il palazzo di fronte, con l'antenna sul tetto
      sagoma(c, () => { c.moveTo(-10, 560); c.lineTo(-10, 392); c.lineTo(112, 318); c.lineTo(234, 392); c.lineTo(234, 560); c.closePath(); }, FOGLIO, 5);
      [[40, 424], [136, 424]].forEach(([x, y]) => sagoma(c, () => c.rect(x, y, 56, 64), matita(c, "lilla"), 4));
      lineette(c, [[176, 356, 176, 286], [152, 300, 200, 300], [160, 318, 192, 318]], 5, INK);
    },
    davanti(c) {
      for (let x = 34; x < 888; x += 63) lineette(c, [[x, 566, x, 700]], 7, INK);         // la ringhiera
      sagoma(c, () => tracciatoIn(c, -20, 548, 928, 24, 12), FOGLIO, 6);
      // la fioriera appesa alla ringhiera
      [[84, 478, -.5], [124, 458, -.15], [166, 452, .2], [206, 470, .55], [146, 486, 0]].forEach(([x, y, g]) =>
        sagoma(c, () => c.ellipse(x, y, 17, 40, g, 0, 7), matita(c, "menta"), 5));
      sagoma(c, () => tracciatoIn(c, 54, 506, 196, 76, 12), matita(c, "corallo"), 6);
    } },
  { nome: "cucina", mano: 0, posa: { ux: -256, uy: -128, g: -20, h: 170 }, guarda: [-9, -8], terra: 560, appoggia: true,
    dietro(c) {
      lineette(c, [[0, 412, 888, 412], [0, 486, 888, 486], ...[...Array(13)].map((q, i) => [i * 74, 412, i * 74, 560])], 3, "rgba(23,21,28,.16)");   // le piastrelle
      lineette(c, [[470, 0, 470, 50]], 5, INK);                                              // la lampada
      sagoma(c, () => { c.moveTo(448, 50); c.lineTo(492, 50); c.lineTo(536, 110); c.lineTo(404, 110); c.closePath(); }, matita(c, "limone"), 6);
      // la mensola: la moka, un barattolo, una tazza
      lineette(c, [[626, 276, 626, 304], [824, 276, 824, 304]], 6, INK);
      sagoma(c, () => tracciatoIn(c, 590, 258, 270, 20, 9), FOGLIO, 6);
      c.lineWidth = 6; c.strokeStyle = INK; c.beginPath(); c.moveTo(670, 176); c.quadraticCurveTo(704, 182, 668, 210); c.stroke();
      sagoma(c, () => { c.moveTo(612, 258); c.lineTo(668, 258); c.lineTo(658, 210); c.lineTo(622, 210); c.closePath(); }, "#fff", 5);
      sagoma(c, () => { c.moveTo(622, 210); c.lineTo(658, 210); c.lineTo(670, 160); c.lineTo(604, 156); c.closePath(); }, "#fff", 5);
      sagoma(c, () => c.arc(640, 150, 7, 0, 7), INK, 0);
      sagoma(c, () => tracciatoIn(c, 710, 196, 50, 62, 8), matita(c, "lilla"), 5); sagoma(c, () => tracciatoIn(c, 705, 184, 60, 16, 6), "#fff", 5);
      c.lineWidth = 5; c.beginPath(); c.arc(834, 240, 11, -Math.PI * .5, Math.PI * .5); c.stroke();
      sagoma(c, () => tracciatoIn(c, 790, 222, 44, 36, 8), matita(c, "corallo"), 5);
    },
    davanti(c) {
      sagoma(c, () => c.rect(-10, 590, 908, 200), matita(c, "pesca"), 6);                   // gli sportelli sotto il piano
      lineette(c, [[296, 590, 296, 700], [592, 590, 592, 700]], 5, INK);
      [252, 340, 636].forEach(x => sagoma(c, () => c.arc(x, 636, 9, 0, 7), "#fff", 4));
      sagoma(c, () => tracciatoIn(c, -20, 560, 928, 34, 10), FOGLIO, 6);                     // il piano
      lineette(c, [[676, 500, 646, 500], [776, 500, 806, 500]], 7, INK);                     // una pentola
      sagoma(c, () => tracciatoIn(c, 670, 488, 112, 72, 12), matita(c, "cielo"), 6);
      sagoma(c, () => tracciatoIn(c, 662, 474, 128, 18, 9), "#fff", 5); sagoma(c, () => c.arc(726, 468, 8, 0, 7), INK, 0);
    } },
  { nome: "finestra", mano: 1, posa: { ux: 300, uy: -84, g: 12, h: 192 }, guarda: [9, -8], terra: 545, appoggia: true, prende: true,
    dietro(c) {
      // il muro (qualche mattone), il vano in ombra, le tende, il telaio
      lineette(c, [[36, 268, 108, 268], [78, 400, 146, 400], [28, 532, 98, 532], [640, 440, 722, 440], [752, 536, 834, 536], [650, 632, 732, 632],
        [212, 644, 292, 644], [430, 664, 512, 664], [56, 660, 120, 660], [792, 664, 860, 664]], 5, INK);
      const vano = () => c.rect(178, 139, 392, 406);
      sagoma(c, vano, matita(c, "lilla"), 0);
      c.save(); c.beginPath(); vano(); c.clip();
      sagoma(c, () => { c.moveTo(172, 133); c.lineTo(346, 133); c.quadraticCurveTo(318, 237, 172, 287); c.closePath(); }, matita(c, "rosa"), 6);
      sagoma(c, () => { c.moveTo(576, 133); c.lineTo(402, 133); c.quadraticCurveTo(430, 237, 576, 287); c.closePath(); }, matita(c, "rosa"), 6);
      c.restore();
      sagoma(c, vano, null, 8);
    },
    davanti(c) {
      sagoma(c, () => tracciatoIn(c, 147, 545, 454, 39, 14), FOGLIO, 7);                     // il davanzale
      c.lineWidth = 6; c.strokeStyle = INK; c.beginPath(); c.arc(186, 514, 15, Math.PI * .5, Math.PI * 1.5); c.stroke();     // la tazzina, col suo fumo
      sagoma(c, () => tracciatoIn(c, 186, 486, 50, 59, 10), FOGLIO, 6);
      c.fillStyle = COLORI.corallo[0]; c.fillRect(189, 503, 44, 14); lineette(c, [[187, 503, 235, 503], [187, 517, 235, 517]], 4, INK);
      c.lineWidth = 5; c.strokeStyle = INK;
      [[200, -1], [222, 1]].forEach(([x, d]) => { c.beginPath(); c.moveTo(x, 472); c.bezierCurveTo(x + d * 12, 461, x - d * 12, 450, x, 436); c.stroke(); });
    } },
];
// Le tacche del segnale, da (x, y) in basso a sinistra: «piene» dice quante (anche a metà: la tacca si riempie dal basso)
function qpTacche(c, x, y, k, piene) {
  for (let i = 0; i < 4; i++) {
    const h = (14 + i * 11) * k, q = clamp(piene - i), forma = () => tracciatoIn(c, x + i * 17 * k, y - h, 12 * k, h, 3 * k);
    sagoma(c, forma, FOGLIO, 5);
    if (q > 0) { c.save(); c.beginPath(); c.rect(x + i * 17 * k - 6, y - h * q, 12 * k + 12, h * q + 6); c.clip(); sagoma(c, forma, COLORI.menta[0], 5); c.restore(); }
  }
}
// Una tappa nel riquadro, al secondo ts della scena (una tappa già passata resta com'era quando è uscita)
// i capelli da adulto, come in copertina: una calotta con la riga da una parte
function qpCapelli(c, x, y, e, k, tinta = "pesca") {
  c.save(); c.translate(x + (e.dx || 0), y + (e.dy || 0)); c.rotate((e.gira || 0) * Math.PI / 180); c.scale((e.k || 1) * k * 1.18, (e.k || 1) * k * 1.18);
  sagoma(c, () => { c.ellipse(0, -4, 116, 126, 0, Math.PI * 1.11, Math.PI * 1.89); c.lineTo(100, -48); c.quadraticCurveTo(34, -84, -36, -96);
    c.quadraticCurveTo(-66, -84, -100, -48); c.closePath(); }, matita(c, tinta), 9);
  c.restore();
}
// La testa di queste figure (vgPersona) resta appoggiata al busto, alla distanza della copertina: l'espressione cambia
// il viso ma non lo alza né lo abbassa (dy e dx valgono per la figura intera dei reel, che ha il suo collo)
const qpFerma = e => ({ ...e, dx: 0, dy: 0 });
// o.ciglia: quando batte le ciglia (di serie QP.ciglia); o.fumetto: false per non scrivere «Qui prende!»
function qpQuadro(c, q, ts, o = {}) {
  const G = QPG, P = QP_LUOGHI[q.p], d = P.mano ? 1 : -1, batte = (o.ciglia || QP.ciglia).some(x => ts >= x && ts < x + .12);
  const kSu = q.su == null ? 0 : rimbalzo(fase(ts, q.su, .42)), giu = { ux: d * 190, uy: 258, g: d * 36, h: 118 };
  const attiva = { x: G.fx + tra(giu.ux, P.posa.ux, kSu) * G.k, y: G.fy + tra(giu.uy, P.posa.uy, kSu) * G.k, g: tra(giu.g, P.posa.g, kSu), h: tra(giu.h, P.posa.h, kSu) };
  const mani = [null, null]; mani[P.mano] = attiva; if (P.libera) mani[1 - P.mano] = P.libera;
  c.fillStyle = FOGLIO; c.fillRect(0, 0, G.w, G.h);
  c.lineJoin = "round"; c.lineCap = "round";
  P.dietro(c);
  const chi = vgPersona(c, { x: G.fx, y: G.fy, k: G.k, maglia: "menta", e: {}, mani }, P.terra);
  if (P.davanti) P.davanti(c);
  // il telefono nella mano che lo tiene; il tracciato segue la mano, il tratteggio dello schermo no
  const rad = attiva.g * Math.PI / 180, inMano = f => () => { c.save(); c.translate(attiva.x, attiva.y); c.rotate(rad); c.scale(G.k, G.k); f(); c.restore(); };
  sagoma(c, inMano(() => tracciatoIn(c, -62, -213, 108, 200, 24)), INK, 0);
  sagoma(c, inMano(() => tracciatoIn(c, -48, -193, 80, 144, 12)), matita(c, "cielo"), 0);
  chi.mano(P.mano); if (P.appoggia || P.libera) chi.mano(1 - P.mano);
  // il viso: guarda il telefono, lo segue quando sale, e reagisce all'esito
  const visoDi = (nome, guarda, altro = {}) => ({ ...ESPRESSIONI[nome], ciglia: Math.min(ESPRESSIONI[nome].ciglia, 46), guarda, ...altro });
  const stati = [{ t: -9, e: q.su == null ? visoDi("sereno", [10, 2]) : visoDi("sereno", [d * 8, 9]) }];
  if (q.su != null) stati.push({ t: q.su, e: visoDi(q.dopo ? "sereno" : "curioso", P.guarda) });
  if (q.esito != null && !P.prende) stati.push({ t: q.esito + .05, e: visoDi("perplesso", P.guarda, { gira: -4 * d }) });
  if (q.esito != null && P.prende) {
    if (!q.dopo) stati.push({ t: q.esito + .2, e: visoDi("sorpreso", P.guarda, { dy: -4 }) });
    stati.push({ t: q.esito + (q.dopo ? .05 : .62), e: visoDi("contento", P.guarda) });
  }
  let i = 0; while (i + 1 < stati.length && ts >= stati[i + 1].t) i++;
  const e = qpFerma(mescola(stati[Math.max(0, i - 1)].e, stati[i].e, i ? rimbalzo(fase(ts, stati[i].t, .24)) : 1));
  if (batte && !e.chiusi) e.batte = true;
  viso(c, G.fx, G.fy, { ...e, k: (e.k || 1) * G.k * 1.18, ciuffo: false });
  qpCapelli(c, G.fx, G.fy, e, G.k);
  // le tacche accanto al telefono: vuote (con la croce), o che si riempiono (con la stellina)
  if (q.su == null) return;
  const aT = fase(ts, q.su + .26, .18), kT = 2.2 * G.k, largT = 63 * kT;
  if (aT <= 0) return;
  const cx = attiva.x + (-8 * Math.cos(rad) + 113 * Math.sin(rad)) * G.k, cy = attiva.y + (-8 * Math.sin(rad) - 113 * Math.cos(rad)) * G.k;
  const dopoEsito = ts - q.esito, trema = !P.prende && dopoEsito >= 0 ? Math.sin(dopoEsito * 60) * 5 * (1 - fase(dopoEsito, 0, .35)) : 0;
  const bx = (d > 0 ? cx + 96 * G.k : cx - 96 * G.k - largT) + trema, by = cy + 56 * G.k;
  c.save(); c.globalAlpha *= aT;
  qpTacche(c, bx, by, kT, !P.prende ? 0 : q.dopo ? 4 * fase(dopoEsito, 0, .14) : clamp(dopoEsito / .15, 0, 4));
  c.restore();
  if (!P.prende) icona(c, "falso", d > 0 ? bx + largT + 34 : bx + 10, d > 0 ? by - 47 * kT + 18 : by - 47 * kT + 4, 25, fase(dopoEsito, 0, .3));
  else {
    const kSt = fase(dopoEsito, q.dopo ? .12 : .6, .3);
    if (kSt > 0) {
      c.save(); c.translate(cx + 188 * G.k, cy + 116 * G.k); c.rotate(.3); c.scale(rimbalzo(kSt), rimbalzo(kSt));
      sagoma(c, () => { for (let j = 0; j < 8; j++) { const g = j * Math.PI / 4, r = j % 2 ? 13 : 33; c.lineTo(Math.cos(g) * r, Math.sin(g) * r); } c.closePath(); }, COLORI.limone[0], 5);
      c.restore();
    }
    // il fumetto, il primo giorno
    const kFu = q.dopo || o.fumetto === false ? 0 : fase(dopoEsito, .8, .3);
    if (kFu > 0) {
      const F = { x: 22, y: 16, w: 356, h: 104, px: 362, py: 240 }, k = .55 + .45 * rimbalzo(kFu);
      fumetto(c, F.x, F.y, F.w, F.h, F.px, F.py, kFu);
      c.save(); c.globalAlpha *= clamp(kFu * 2.5); c.translate(F.px, F.py); c.scale(k, k); c.translate(-F.px, -F.py);
      c.font = `800 54px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText("Qui prende!", F.x + F.w / 2, F.y + F.h / 2 + 3);
      c.restore(); c.textAlign = "left";
    }
  }
}
function scenettaQuiPrende(c, s, t, m, o) {
  const t0 = m.scena.t0, ts = t - t0, tinta = o.tinta, G = QPG, T = QP.tappe;
  if (ts < QP.fine) segna(t); else segna(Math.floor(ts * 12));
  let v = 0; while (v + 1 < T.length && ts >= T[v + 1].da) v++;
  const giornoDopo = T.findIndex(q => q.dopo), ultima = T[T.length - 1];
  if (REG) {
    T.forEach((q, i) => {
      if (i) suona("qs" + i, "tratto", t0 + q.da, { d: .4, g: .5, v: i + 2 });                    // il riquadro che scorre
      if (q.esito == null) return;
      if (!QP_LUOGHI[q.p].prende) { suona("qn" + i, "tac", t0 + q.esito, { g: .9, v: i }); suona("qr" + i, "tratto", t0 + q.esito + .05, { d: .3, g: .5, v: i }); }
      else if (q.dopo) suona("qc" + i, "campanello", t0 + q.esito + .1, { g: .75, v: 1 });
      else { [0, 1, 2, 3].forEach(j => suona("qt" + j, j % 2 ? "tac" : "tic", t0 + q.esito + j * .15, { g: .7 + j * .1, v: j })); suona("qc" + i, "campanello", t0 + q.esito + .6, {}); }
    });
    suona("qd", "tratto", t0 + T[giornoDopo].da + .12, { d: .35, g: .6, v: 9 });
    suona("qe", "evidenziatore", t0 + ultima.esito + .25, { d: .5, g: .9, v: 3 });
  }
  // in alto: l'occhiello, poi il passo (il numero, il nome battuto a macchina) e la sua riga
  occhiello(c, s.occhiello, X, Y_OCC, { a: E(t, m.occhiello) * (1 - fase(ts, QP.passi[0] - .35, .25)), tinta });
  qpPassi(s).forEach(([nome, riga], i) => {
    const bn = m["p" + i], br = m["d" + i], poi = m["p" + (i + 1)], via = poi ? 1 - fase(t, poi.t0 - .32, .22) : 1;
    if (!REG && (via <= 0 || t < bn.t0)) return;
    c.save(); c.globalAlpha *= via; icona(c, String(i + 1), X + 50, 462, 48, PI(t, bn, .4), "limone"); c.restore();
    scriviB(c, adatta(c, nome, { max: 98, min: 60, larg: 720, righe: 1, bilancia: false }), X + 128, 406, { ...B(t, bn), a: E(t, bn) * via, sfuma: via, tinta });
    scriviB(c, adatta(c, riga, { ...corpo(52), max: 52, min: 36, larg: LG, righe: 1, bilancia: false }), X, 540, { ...B(t, br), a: E(t, br) * via, sfuma: via, colore: TESTO, tinta });
  });
  // il riquadro: la tappa di adesso e, mentre scorre, quella di prima che se ne va a sinistra
  const kS = v ? dolce(fase(ts, T[v].da, QP.scorre)) : 1, riquadro = () => tracciatoIn(c, 0, 0, G.w, G.h, 34);
  c.save(); c.translate(G.x, G.y);
  c.save(); c.beginPath(); riquadro(); c.clip();
  if (kS < 1) { c.save(); c.translate(-G.w * kS, 0); qpQuadro(c, T[v - 1], ts); c.restore(); }
  c.save(); c.translate(G.w * (1 - kS), 0); qpQuadro(c, T[v], ts);
  if (kS < 1) lineette(c, [[0, -10, 0, G.h + 10]], 7, INK);
  c.restore();
  // «Il giorno dopo»: la didascalia sta ferma mentre i riquadri scorrono
  const kD = fase(ts, T[giornoDopo].da + .1, .3);
  if (kD > 0) {
    c.save(); c.translate(284, 22); c.rotate(-.02); c.scale(.6 + .4 * rimbalzo(kD), .6 + .4 * rimbalzo(kD)); c.globalAlpha *= clamp(kD * 3);
    c.font = `700 40px ${F_TIT}`; const w = c.measureText("Il giorno dopo").width + 48;
    sagoma(c, () => c.rect(0, 0, w, 66), matita(c, "limone"), 6);
    c.fillStyle = INK; c.textAlign = "left"; c.textBaseline = "middle"; c.fillText("Il giorno dopo", 24, 35);
    c.restore();
  }
  c.restore();
  c.beginPath(); riquadro(); c.lineWidth = 7; c.strokeStyle = INK; c.lineJoin = "round"; c.stroke();
  c.restore();
  // il registro dei tentativi: il nome del luogo quando ci si arriva, il segno quando si vede l'esito
  const yR = G.y + G.h + 58, passoR = 222;
  T.slice(0, giornoDopo).forEach((q, i) => {
    const P = QP_LUOGHI[q.p], x0 = X + i * passoR, aN = fase(ts, q.da + (i ? QP.scorre * .6 : .2), .3);
    if (aN <= 0) return;
    const resta = P.prende ? 1 : 1 - .68 * fase(ts, ultima.da, .4);                                // il giorno dopo i tentativi andati a vuoto sbiadiscono
    c.save(); c.globalAlpha *= aN * resta;
    let px = 32; c.font = `700 ${px}px ${F_TIT}`;
    while (px > 22 && c.measureText(P.nome).width > passoR - 64) { px--; c.font = `700 ${px}px ${F_TIT}`; }
    if (P.prende) {                                                                                // e quello selezionato si evidenzia
      const kE = dolce(fase(ts, ultima.esito + .25, .5)), w = c.measureText(P.nome).width;
      if (kE > 0) { c.save(); c.beginPath(); c.rect(x0 + 48, yR - 30, (w + 24) * kE, 60); c.clip(); c.fillStyle = matita(c, "menta", false); tondo(c, x0 + 50, yR - 6, w + 18, 24, 9); c.fill(); c.restore(); }
    }
    c.fillStyle = INK; c.textAlign = "left"; c.textBaseline = "middle"; c.fillText(P.nome, x0 + 58, yR + 2);
    const kEs = fase(ts, q.esito + (P.prende ? .6 : 0), .35);                                      // il sì arriva a tacche piene, con la stellina
    if (kEs <= 0) { c.setLineDash([7, 8]); c.lineWidth = 4; c.strokeStyle = GRIGIO; c.beginPath(); c.arc(x0 + 24, yR, 22, 0, 7); c.stroke(); c.setLineDash([]); }
    else icona(c, P.prende ? "vero" : "falso", x0 + 24, yR, 23, kEs);
    c.restore();
  });
}
// ---------------------------------------------------------------- le tre fonti, a schermo diviso
// Dal 29/12/2026, per il reel del N°2 dei Principi: da dove arriva una risposta nuova. Due atti in una scena sola.
// Primo: «Selezionismo comportamentale», con lo schemino che mette accanto la specie e l'individuo lungo i tre passi.
// Secondo: i nomi dei passi salgono in una riga (dove si accende il passo in corso) e sotto restano tre fasce, una per
// fonte di variabilità (estinzione, imitazione, regole). Si riproducono una alla volta: quella in onda si apre ed è a
// colori, le altre restano strette e in grigio; ognuna fa tutta la strada (variazione, selezione, ritenzione). Alla
// fine tornano tutte a colori, con la frase che chiude e le fonti.
// Il numero si può anche spezzare in due scene (campo «parte»), per cominciare il reel dalle scenette e chiuderlo con
// la domanda e lo schemino: così, quando il reel riparte da capo, la fine porta di nuovo all'inizio. «scenette» è il
// solo secondo atto e comincia con la prima fascia già in onda (niente titolo che si scrive: il primo fotogramma è
// già una scena); «schema» è il solo primo atto, che resta fermo alla fine, con le fonti in fondo.
const TF_PARTI = ["scenette", "schema"];
const tfParte = s => TF_PARTI.includes(s.parte) ? s.parte : "";
const TF_TITOLI = ["[[Selezionismo]] comportamentale", "La stessa logica dell'evoluzione:", "Tre fonti di variabilità",
  "Senza variazione non c'è niente da selezionare."];
// i tre passi: il nome e la riga che lo spiega mentre è acceso
const TF_PASSI = [["Variazione", "Compare una risposta nuova."], ["Selezione", "Contatta il rinforzo: è selezionata."],
  ["Ritenzione", "Si mantiene: la volta dopo si riparte da lì."]];
// lo schemino: che cosa vuol dire ogni passo per una specie e per un individuo
const TF_SCHEMA = { colonne: ["In una specie", "In un individuo"],
  celle: [["le caratteristiche", "le risposte"], ["dall'ambiente", "dalle conseguenze"], ["nelle generazioni", "nel repertorio"]] };
// nome della fonte, che cosa vuol dire, il cartellino della finestra all'inizio e la volta dopo
const TF_FONTI = [["Estinzione", "senza rinforzo, la risposta varia", "casa nuova", "il giorno dopo"],
  ["Imitazione", "si riproduce ciò che fa un modello", "", "la volta dopo"],
  ["Regole", "un'istruzione descrive che cosa fare", "", "la volta dopo"]];
// Le misure. In alto, nel secondo atto: il titolo (grande in tY; quando la prima fascia va in onda si fa piccolo, in eY,
// rimpicciolito di eK), la riga dei passi (alla pari in pY, alta pH; con una fascia in onda sale in qY, alta qH: il
// passo in corso è largo e scritto in grande, gli altri restano un numero, largo qMin) e la riga che lo spiega (rY).
// Le fasce vanno da y0 a y1. Ogni fascia ha una testata (alta tr) e sotto la finestra: aperta è alta ap, stretta quel
// che resta, alla pari un terzo (alla fine un filo meno, per le fonti). La scena è disegnata nelle misure del riquadro
// di «Qui prende!» (888 × 690) e centrata: aperta è in scala s e si vede da su in giù (ai lati se ne perde un filo);
// stretta è in scala sStretta e si vede solo la striscia dei visi (da suStretta); a metà strada, alla fine, le teste
// con le spalle. sY e sP: le righe dello schemino
const TFG = { x: 96, w: 834, tY: 366, eY: 362, eK: .6, pY: 452, pH: 60, qY: 412, qH: 92, qMin: 92, rY: 538, y0: 574, y1: 1470, tr: 60, gap: 14,
  s: 1, su: 54, sStretta: .8, suStretta: 307, ap: 500, sY: 772, sP: 222 };
TFG.finestre = TFG.y1 - TFG.y0 - 3 * TFG.tr - 2 * TFG.gap;
TFG.pari = TFG.finestre / 3; TFG.stretta = (TFG.finestre - TFG.ap) / 2; TFG.fine = TFG.pari - 14;
// I tempi, in secondi dall'inizio della scena. schema: quando compaiono la riga, le colonne e le tre righe; atto2: quando
// i passi salgono in alto ed entrano le fasce; piccolo: quando il titolo si fa piccolo e la riga dei passi grande. Per
// ogni fascia: a quando comincia (si apre nei apre secondi prima), sel quando incontra il rinforzo, rit quando passa
// alla volta dopo, b quando finisce. insieme: quando tornano tutte a colori. boccone e pezzi: dentro la variazione,
// quando chi imita prende il boccone e quando vanno a posto i primi due pezzi del mobile
const TF = { schema: { riga: 1.9, colonne: 2.3, righe: [2.8, 3.6, 4.4] }, atto2: 6, apre: .35, scorre: .35, boccone: 1.7, pezzi: [1.45, 2.2],
  fasce: [8, 13.8, 19.6].map(a => ({ a, sel: a + 3, rit: a + 4.1, b: a + 5.4 })),
  ciglia: [9.4, 10.5, 11.8, 12.4, 14.75, 16.05, 18.05, 19.8, 21.3, 23.1, 23.8] };
TF.piccolo = TF.fasce[0].a - TF.apre - .15; TF.insieme = TF.fasce[2].b; TF.fine = TF.insieme + 2;
// le tappe del telefono, come in QP.tappe: corridoio e balcone non prendono, la finestra sì; il giorno dopo, subito lì
TF.tel = (({ a, sel, rit }) => [{ p: 0, da: -9, su: a + .25, esito: a + .65 }, { p: 1, da: a + 1.15, su: a + 1.5, esito: a + 1.9 },
  { p: 3, da: a + 2.3, su: a + 2.62, esito: sel }, { p: 3, da: rit, su: rit + .38, esito: rit + .72, dopo: true }])(TF.fasce[0]);
const tfViso = (nome, guarda, altro = {}) => ({ ...ESPRESSIONI[nome], ciglia: Math.min(ESPRESSIONI[nome].ciglia, 46), guarda, ...altro });
// il viso lungo una fila di stati [{ t, e }]: da uno all'altro in un quarto di secondo
function tfVisoA(stati, ts, batte) {
  let i = 0; while (i + 1 < stati.length && ts >= stati[i + 1].t) i++;
  const e = qpFerma(mescola(stati[Math.max(0, i - 1)].e, stati[i].e, i ? rimbalzo(fase(ts, stati[i].t, .24)) : 1));
  if (batte && !e.chiusi) e.batte = true;
  return e;
}
const tfTesta = (c, x, y, k, e, capelli) => { viso(c, x, y, { ...e, k: (e.k || 1) * k * 1.18, ciuffo: false }); qpCapelli(c, x, y, e, k, capelli); };
// una posa (dove sta la mano, e la punta di quello che tiene) lungo una fila di chiavi [t, posa, durata]
const tfPosa = (a, b, k) => Object.fromEntries(Object.keys(b).map(q => [q, tra(a[q], b[q], k)]));
function tfLungo(chiavi, ts) {
  let p = chiavi[0][1];
  for (let i = 1; i < chiavi.length; i++) { const [t, q, d = .3] = chiavi[i], k = dolce(fase(ts, t, d)); if (k <= 0) break; p = tfPosa(p, q, k); }
  return p;
}
const tfStella = (c, x, y, k) => {
  if (k <= 0) return;
  c.save(); c.translate(x, y); c.rotate(.3); c.scale(rimbalzo(k), rimbalzo(k));
  sagoma(c, () => { for (let j = 0; j < 8; j++) { const g = j * Math.PI / 4, r = j % 2 ? 13 : 33; c.lineTo(Math.cos(g) * r, Math.sin(g) * r); } c.closePath(); }, COLORI.limone[0], 5);
  c.restore();
};
// un rotolino: il riso fuori, il ripieno dentro
const tfBoccone = (c, x, y, k = 1) => { sagoma(c, () => tracciatoIn(c, x - 25 * k, y - 20 * k, 50 * k, 40 * k, 15 * k), "#fff", 6); sagoma(c, () => c.arc(x, y, 9 * k, 0, 7), COLORI.corallo[0], 4); };
// le bacchette: dal palmo della mano (che sta un po' oltre il polso m.x, m.y, lungo l'avambraccio) alla punta m.px, m.py
function tfBacchette(c, m, k, boccone) {
  const g = m.g * Math.PI / 180, x = m.x + Math.sin(g) * 30 * k, y = m.y - Math.cos(g) * 30 * k;
  const dx = m.px - x, dy = m.py - y, l = Math.hypot(dx, dy) || 1, ux = dx / l, uy = dy / l;
  [[-8, -3], [8, 3]].forEach(([a, b]) => [[12, INK], [5, FOGLIO]].forEach(([sp, col]) =>
    lineette(c, [[x - ux * 52 - uy * a, y - uy * 52 + ux * a, m.px - uy * b, m.py + ux * b]], sp, col)));
  if (boccone) tfBoccone(c, m.px, m.py);
}
// La finestra del telefono: le tappe di «Qui prende!», senza il fumetto
function tfTelefono(c, ts) {
  const T = TF.tel, o = { ciglia: TF.ciglia, fumetto: false };
  let v = 0; while (v + 1 < T.length && ts >= T[v + 1].da) v++;
  const kS = v ? dolce(fase(ts, T[v].da, TF.scorre)) : 1;
  if (kS < 1) { c.save(); c.translate(-QPG.w * kS, 0); qpQuadro(c, T[v - 1], ts, o); c.restore(); }
  c.save(); c.translate(QPG.w * (1 - kS), 0); qpQuadro(c, T[v], ts, o);
  if (kS < 1) lineette(c, [[0, -10, 0, QPG.h + 10]], 7, INK);
  c.restore();
}
// Una finestra con due riquadri: la prima volta e, da rit, la volta dopo (che entra da destra)
function tfDueVolte(c, ts, f, disegna) {
  const kS = dolce(fase(ts, f.rit, TF.scorre));
  if (kS < 1) { c.save(); c.translate(-QPG.w * kS, 0); disegna(c, ts, false); c.restore(); }
  if (kS <= 0) return;
  c.save(); c.translate(QPG.w * (1 - kS), 0); disegna(c, ts, true);
  if (kS < 1) lineette(c, [[0, -10, 0, QPG.h + 10]], 7, INK);
  c.restore();
}
// L'imitazione: a tavola, le bacchette mai usate. Chi le sa usare porta un boccone alla bocca; chi impara guarda,
// rifà il gesto e (alla selezione) il boccone arriva. La volta dopo è da solo e fa subito così. Le bacchette e le
// mani che le tengono si disegnano dopo i visi: passano davanti alla faccia, non dietro.
function tfImita(c, ts, dopo) {
  const { a: tE, sel: tS, rit: tR } = TF.fasce[1], T = 520, batte = TF.ciglia.some(x => ts >= x + .45 && ts < x + .57);
  c.fillStyle = FOGLIO; c.fillRect(0, 0, QPG.w, QPG.h); c.lineJoin = "round"; c.lineCap = "round";
  lineette(c, [[444, 0, 444, 128]], 5, INK);                                                 // la lampada sopra il tavolo
  sagoma(c, () => { c.moveTo(420, 128); c.lineTo(468, 128); c.lineTo(516, 192); c.lineTo(372, 192); c.closePath(); }, matita(c, "limone"), 6);
  // la mano del modello: dal piatto alla bocca, con il boccone in punta
  const mod = tfPosa({ x: 388, y: 492, g: -52, h: 112, px: 446, py: 512 }, { x: 352, y: 412, g: -28, h: 124, px: 264, py: 354 }, dolce(fase(ts, tE + .15, .6)));
  // la mano di chi impara: ferma, al piatto, a mezz'aria, alla bocca
  const L = [{ x: 486, y: 498, g: 50, h: 116, px: 436, py: 526 }, { x: 500, y: 482, g: 52, h: 116, px: 450, py: 514 },
    { x: 522, y: 458, g: 44, h: 120, px: 568, py: 446 }, { x: 542, y: 404, g: 30, h: 126, px: 618, py: 368 }];
  const lui = dopo ? tfLungo([[0, L[0]], [tR + .25, L[1], .22], [tR + .55, L[3], .36]], ts)
    : tfLungo([[0, L[0]], [tE + TF.boccone - .35, L[1], .3], [tE + TF.boccone + .1, L[2], .5], [tS, L[3], .3]], ts);
  const preso = ts >= (dopo ? tR + .5 : tE + TF.boccone), mangiato = ts >= (dopo ? tR + 1 : tS + .36);
  const modello = dopo ? null : vgPersona(c, { x: 236, y: 312, k: .62, maglia: "cielo", e: {}, mani: [{ x: 96, y: 498, g: 14, h: 110 }, mod] }, T);
  const chi = vgPersona(c, { x: 640, y: 318, k: .7, maglia: "menta", e: {}, mani: [lui, { x: 798, y: 500, g: -14, h: 112 }] }, T);
  sagoma(c, () => tracciatoIn(c, -20, T, 928, 120, 12), FOGLIO, 6);                         // il tavolo, il piatto, i bocconi rimasti
  sagoma(c, () => c.ellipse(446, T + 18, 108, 13, 0, 0, 7), "#fff", 6);
  [[400, T + 2], [492, T + 2], [446, T - 2]].slice(0, preso ? 2 : 3).forEach(([x, y]) => tfBoccone(c, x, y, .8));
  if (modello) tfTesta(c, 236, 312, .62, tfVisoA([{ t: -9, e: tfViso("sereno", [8, 7]) }, { t: tE + .9, e: tfViso("contento", [10, 1]) }], ts, false), "corallo");
  const visi = dopo ? [{ t: -9, e: tfViso("sereno", [-8, 8]) }, { t: tR + 1, e: tfViso("contento", [0, 2]) }]
    : [{ t: -9, e: tfViso("perplesso", [-7, 8]) }, { t: tE + .3, e: tfViso("curioso", [-13, -1]) }, { t: tE + TF.boccone - .4, e: tfViso("pensoso", [-9, 9]) },
      { t: tE + TF.boccone + .3, e: tfViso("curioso", [-9, 5]) }, { t: tS + .4, e: tfViso("contento", [-4, 2]) }];
  tfTesta(c, 640, 318, .7, tfVisoA(visi, ts, batte), "pesca");
  if (modello) { tfBacchette(c, mod, .62, ts < tE + .95); modello.mano(0); modello.mano(1); }
  tfBacchette(c, lui, .7, preso && !mangiato); chi.mano(0); chi.mano(1);
  tfStella(c, 792, 252, fase(ts, dopo ? tR + 1.05 : tS + .5, .3));
}
// Le regole: un mobile da montare con il foglio delle istruzioni in mano. «Mai fatto prima!», poi un passo alla
// volta; l'ultimo pezzo va a posto alla selezione. La volta dopo il foglio resta a terra e il mobile sale subito.
function tfRegole(c, ts, dopo) {
  const { a: tE, sel: tS, rit: tR } = TF.fasce[2], batte = TF.ciglia.some(x => ts >= x + .9 && ts < x + 1.02);
  const quando = dopo ? [tR + .3, tR + .55, tR + .8] : [tE + TF.pezzi[0], tE + TF.pezzi[1], tS + .1];     // quando va a posto ogni pezzo
  const [k1, k2, k3] = quando.map(t => fase(ts, t, .3)), fatti = quando.filter(t => ts >= t).length;
  const x0 = 574, w = 256, y1 = 544, alto = 296, legno = () => matita(c, "pesca");
  c.fillStyle = FOGLIO; c.fillRect(0, 0, QPG.w, QPG.h); c.lineJoin = "round"; c.lineCap = "round";
  lineette(c, [[0, y1, 888, y1]], 5, INK);                                                   // il pavimento
  for (let i = 0; i < 3 - fatti; i++) sagoma(c, () => tracciatoIn(c, x0 + 30 + i * 8, y1 - 24 - 22 * (i + 1), w - 60, 20, 5), legno(), 5);   // i pezzi ancora a terra
  if (k1 > 0) {                                                                              // i fianchi e il fondo
    const h = alto * rimbalzo(k1);
    [x0, x0 + w - 22].forEach(x => sagoma(c, () => c.rect(x, y1 - h, 22, h), legno(), 6));
    sagoma(c, () => c.rect(x0, y1 - 22, w, 22), legno(), 6);
  }
  if (k2 > 0) sagoma(c, () => c.rect(x0 + 22, y1 - 22 - (alto - 44) * .5 * rimbalzo(k2), w - 44, 20), legno(), 6);      // il ripiano sale al suo posto
  if (k3 > 0) sagoma(c, () => c.rect(x0 - 8, y1 - alto - 22 - 44 * (1 - rimbalzo(k3)), w + 16, 22), legno(), 6);        // il piano di sopra cala
  // la mano sinistra tiene il foglio (la volta dopo penzola), la destra dà un colpetto a ogni pezzo
  const colpo = quando.reduce((a, t) => a + Math.sin(Math.PI * fase(ts, t - .16, .36)), 0);
  const sx = dopo ? { x: 300 - 172 * .7, y: 318 + 400 * .7, g: 180, h: 170, fuori: 4 } : { x: 142, y: 432, g: -6, h: 128 };
  const chi = vgPersona(c, { x: 300, y: 318, k: .7, maglia: "menta", e: {}, mani: [sx, { x: 484 + 30 * colpo, y: 464 - 16 * colpo, g: 74, h: 132 }] }, 900);
  if (dopo) { c.save(); c.translate(94, y1 - 18); c.rotate(-.04); sagoma(c, () => tracciatoIn(c, -68, -16, 136, 32, 6), "#fff", 5); lineette(c, [[-44, 0, 44, 0]], 4, GRIGIO); c.restore(); }
  else {                                                                                     // il foglio: tre passi, quello che sta leggendo è evidenziato
    c.save(); c.translate(142, 428); c.rotate(-.06);
    sagoma(c, () => tracciatoIn(c, -84, -212, 168, 212, 10), "#fff", 6);
    quando.forEach((t, i) => {
      const y = -176 + i * 58, legge = ts >= t - .5 && (i === 2 || ts < quando[i + 1] - .5);
      if (legge) { c.fillStyle = matita(c, "limone", false); c.fillRect(-74, y - 23, 148, 46); }
      sagoma(c, () => c.arc(-50, y, 16, 0, 7), ts >= t ? COLORI.menta[0] : "#fff", 4);
      c.font = `800 21px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(String(i + 1), -50, y + 1);
      lineette(c, [[-22, y - 8, 60, y - 8], [-22, y + 8, 34, y + 8]], 4, GRIGIO);
    });
    c.restore(); c.textAlign = "left";
  }
  chi.mano(0); chi.mano(1);
  const visi = dopo ? [{ t: -9, e: tfViso("sereno", [11, 5]) }, { t: quando[2] + .2, e: tfViso("contento", [9, 0]) }]
    : [{ t: -9, e: tfViso("perplesso", [10, 8]) }, { t: tE + .9, e: tfViso("pensoso", [-12, 2]) }, { t: quando[0] - .02, e: tfViso("curioso", [12, 4]) },
      { t: quando[0] + .3, e: tfViso("pensoso", [-12, 2]) }, { t: quando[1] - .02, e: tfViso("curioso", [12, 3]) }, { t: quando[1] + .3, e: tfViso("pensoso", [-12, 2]) },
      { t: quando[2] - .02, e: tfViso("sorpreso", [12, 0]) }, { t: quando[2] + .4, e: tfViso("contento", [9, 0]) }];
  tfTesta(c, 300, 318, .7, tfVisoA(visi, ts, batte), "pesca");
  tfStella(c, 528, 254, fase(ts, quando[2] + (dopo ? .26 : .4), .3));
  const kF = dopo ? 0 : fase(ts, tE + .08, .25) * (1 - fase(ts, tE + TF.pezzi[0] - .1, .2));     // «Mai fatto prima!»: così si capisce che è un comportamento nuovo
  if (kF > 0) {
    const F = { x: 176, y: 100, w: 508, h: 98, px: 398, py: 262 }, k = .55 + .45 * rimbalzo(kF);
    fumetto(c, F.x, F.y, F.w, F.h, F.px, F.py, kF);
    c.save(); c.globalAlpha *= clamp(kF * 2.5); c.translate(F.px, F.py); c.scale(k, k); c.translate(-F.px, -F.py);
    c.font = `800 52px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText("Mai fatto prima!", F.x + F.w / 2, F.y + F.h / 2 + 3);
    c.restore(); c.textAlign = "left";
  }
}
// Quanto è alta la finestra di ogni fascia al secondo ts: alla pari, poi si apre quella in onda, alla fine di nuovo alla pari
function tfAltezze(ts) {
  const G = TFG;
  let h = [G.pari, G.pari, G.pari];
  const verso = (a, t, d) => { const k = dolce(fase(ts, t, d)); if (k > 0) h = h.map((v, i) => tra(v, a[i], k)); };
  TF.fasce.forEach((f, j) => verso([0, 1, 2].map(i => (i === j ? G.ap : G.stretta)), f.a - TF.apre, TF.apre));
  verso([G.fine, G.fine, G.fine], TF.insieme, TF.apre + .1);
  return h;
}
// Quanto è acceso ogni passo al secondo ts (da 0 a 1): è quello della fascia in onda, e da uno all'altro si passa in
// tre decimi di secondo. L'ultimo passo di una fascia resta acceso finché non si apre la fascia dopo
function tfAccesi(ts) {
  const acc = [0, 0, 0], q = .3;
  TF.fasce.forEach((f, j) => {
    const poi = TF.fasce[j + 1] ? TF.fasce[j + 1].a - TF.apre : TF.insieme;
    [[f.a - TF.apre, f.sel], [f.sel, f.rit], [f.rit, poi]].forEach(([da, fino], i) => { acc[i] = Math.max(acc[i], fase(ts, da, q) * (1 - fase(ts, fino, q))); });
  });
  return acc;
}
// Una fascia: la testata (il segno, il nome della fonte, che cosa vuol dire) e la finestra con la sua scena, ferma
// finché non tocca a lei e dopo che ha finito. col: quanto è a colori (0 grigia, 1 in onda)
function tfFascia(c, ts, j, y, h, col) {
  const G = TFG, f = TF.fasce[j], [nome, cosa, prima, poi] = TF_FONTI[j], tb = clamp(ts, f.a, f.b), H = G.tr + h;
  const cornice = () => { c.beginPath(); tracciatoIn(c, G.x, y, G.w, H, 24); };
  const kA = clamp((h - G.stretta) / (G.ap - G.stretta)), sc = tra(G.sStretta, G.s, kA), su = tra(G.suStretta, G.su, Math.pow(kA, .74));
  c.save(); cornice(); c.clip();
  c.fillStyle = FOGLIO; c.fillRect(G.x, y, G.w, H);
  c.save(); c.translate(G.x, y + G.tr); c.beginPath(); c.rect(0, 0, G.w, h); c.clip(); c.scale(sc, sc); c.translate(-(QPG.w - G.w / sc) / 2, -su);
  if (j === 0) tfTelefono(c, tb); else tfDueVolte(c, tb, f, j === 1 ? tfImita : tfRegole);
  c.restore();
  // il cartellino nell'angolo della finestra (solo quando è aperta): dove siamo, e poi «la volta dopo»
  const cartellino = (testo, k) => {
    if (k <= 0 || !testo) return;
    c.save(); c.translate(G.x + 18, y + G.tr + 16); c.rotate(-.02); c.scale(.6 + .4 * rimbalzo(k), .6 + .4 * rimbalzo(k)); c.globalAlpha *= clamp(k * 3);
    c.font = `700 34px ${F_TIT}`; const w = c.measureText(testo).width + 38;
    sagoma(c, () => c.rect(0, 0, w, 58), matita(c, "limone"), 5);
    c.fillStyle = INK; c.textAlign = "left"; c.textBaseline = "middle"; c.fillText(testo, 19, 30); c.restore();
  };
  cartellino(prima, kA * fase(ts, f.a + .05, .25) * (1 - fase(ts, f.a + 1.15, .2)));
  cartellino(poi, fase(tb, f.rit + .1, .25) * (1 - fase(ts, Math.min(f.b, TF.insieme - .05), .25)));
  // la testata
  c.fillStyle = FOGLIO; c.fillRect(G.x, y, G.w, G.tr);
  lineette(c, [[G.x, y + G.tr, G.x + G.w, y + G.tr]], 4, INK);
  const kV = fase(ts, f.sel + .3, .35), cy = y + G.tr / 2 + 1;
  if (kV <= 0) { c.setLineDash([6, 7]); c.lineWidth = 4; c.strokeStyle = GRIGIO; c.beginPath(); c.arc(G.x + 42, cy, 18, 0, 7); c.stroke(); c.setLineDash([]); }
  else icona(c, "vero", G.x + 42, cy, 20, kV);
  c.font = `800 42px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "left"; c.textBaseline = "middle"; c.fillText(nome, G.x + 76, cy + 1);
  const xC = G.x + 76 + c.measureText(nome).width + 22;
  let px = 30; c.font = `500 ${px}px ${F_TXT}`;
  while (px > 20 && xC + c.measureText(cosa).width > G.x + G.w - 22) c.font = `500 ${--px}px ${F_TXT}`;
  c.fillStyle = TESTO; c.fillText(cosa, xC, cy + 3);
  // in grigio finché non tocca a lei: via il colore, e un velo di carta sopra
  if (col < 1) {
    c.globalAlpha *= 1 - col; c.globalCompositeOperation = "saturation";
    const toglie = c.globalCompositeOperation === "saturation";          // un browser che non conosce questa fusione la ignora: allora solo il velo
    if (toglie) { c.fillStyle = "#808080"; c.fillRect(G.x, y, G.w, H); }
    c.globalCompositeOperation = "source-over"; c.globalAlpha *= toglie ? .5 : .72; c.fillStyle = FOGLIO; c.fillRect(G.x, y, G.w, H);
  }
  c.restore();
  const g = Math.round(tra(0xa6, 0x17, col));
  cornice(); c.lineWidth = 6; c.lineJoin = "round"; c.strokeStyle = `rgb(${g},${g - 2},${g + 5})`; c.stroke();
}
function scenettaTreFonti(c, s, t, m, o) {
  // Le scenette da sole cominciano dal secondo in cui la prima fascia è in onda; lo schemino da solo si ferma un attimo
  // prima del secondo atto, e lì resta
  const parte = tfParte(s), scenette = parte === "scenette", schema = parte === "schema";
  const t0 = m.scena.t0 - (scenette ? TF.fasce[0].a : 0), ts = schema ? Math.min(t - t0, TF.atto2 - .01) : t - t0;
  const tinta = o.tinta, G = TFG, passi = qpPassi(s, TF_PASSI);
  if (ts < TF.fine) segna(t); else segna(Math.floor(ts * 12));
  if (REG) {
    const su = (k, nome, quando, altro) => { if (quando >= m.scena.t0 - .001) suona(k, nome, quando, altro); };   // niente suoni di prima che la scena cominci
    if (!scenette) {
      su("fk", "tratto", t0 + TF.schema.colonne, { d: .35, g: .4, v: 0 });
      TF.schema.righe.forEach((x, i) => su("fq" + i, "tic", t0 + x, { g: .7, v: i }));                           // le righe dello schemino
    }
    if (!parte) su("fa", "tratto", t0 + TF.atto2, { d: .45, g: .5, v: 1 });                                      // i passi salgono in alto
    if (!schema) {
      TF.fasce.forEach((f, j) => {
        su("fe" + j, "tratto", Math.max(t0 + f.a - TF.apre, m.scena.t0), { d: .35, g: .5, v: j + 2 });          // la fascia che si apre (nelle scenette da sole la prima è già aperta: il fruscio è quello dell'entrata)
        su("fs" + j, "campanello", t0 + f.sel + .06, { g: j ? .7 : .85, v: j });                                 // il rinforzo
        su("fr" + j, "tratto", t0 + f.rit, { d: .3, g: .4, v: j + 6 });                                          // la volta dopo
      });
      TF.tel.forEach((q, i) => {
        if (q.da > 0 && !q.dopo) su("ft" + i, "tratto", t0 + q.da, { d: .3, g: .35, v: i + 9 });
        if (!QP_LUOGHI[q.p].prende) su("fn" + i, "tac", t0 + q.esito, { g: .8, v: i });
      });
      su("fb", "tic", t0 + TF.fasce[1].a + TF.boccone, { g: .7, v: 1 });                                         // il boccone preso
      TF.pezzi.forEach((x, i) => su("fm" + i, "tac", t0 + TF.fasce[2].a + x, { g: .8, v: i + 2 }));              // i pezzi del mobile
      su("fz", "tic", t0 + TF.insieme, { g: .7, v: 3 });
    }
  }
  // le scenette da sole entrano tutte insieme, già disegnate, salendo di un filo in un quarto di secondo (senza
  // sfumare: dove due forme si coprono, sfumandole una alla volta si vedrebbe quella sotto). Così anche quando il
  // reel riparte da capo: lo schemino esce salendo, le scenette arrivano da sotto
  if (scenette && t < m.scena.t0) return;
  const entra = scenette ? dolce(clamp((t - m.scena.t0) / .25)) : 1;
  c.save(); c.translate(0, (1 - entra) * 22);
  try { tfDisegna(c, s, t, m, { ts, tinta, G, passi, scenette, schema }); } finally { c.restore(); }
}
function tfDisegna(c, s, t, m, { ts, tinta, G, passi, scenette, schema }) {
  const via = 1 - fase(ts, TF.atto2, .25), kM = dolce(fase(ts, TF.atto2, .45)), tutti = fase(ts, TF.insieme, .3);
  // La riga dei passi. Alla pari finché nessuna fascia è in onda (e alla fine); con una fascia in onda (kG) il passo
  // in corso si allarga e si scrive in grande, gli altri si stringono al solo numero
  const kB = dolce(fase(ts, TF.piccolo, .35)), kG = kB * (1 - tutti), acc = tfAccesi(ts), somma = acc[0] + acc[1] + acc[2];
  const libero = G.w - 2 * G.gap - 3 * G.qMin, resto = Math.max(0, 1 - somma) / 3;
  const larghi = acc.map(a => tra((G.w - 2 * G.gap) / 3, G.qMin + libero * (a / Math.max(1, somma) + resto), kG));
  const qy = tra(G.pY, G.qY, kB), qh = tra(G.pH, G.qH, kB), acceso = somma > 0 ? acc.indexOf(Math.max(...acc)) : -1;
  // primo atto: il titolo, la riga, lo schemino
  if (!scenette && (via > 0 || REG)) {
    const bt = m.t0, aR = fase(ts, TF.schema.riga, .3) * via;
    scriviB(c, adatta(c, TF_TITOLI[0], { max: 96, min: 60, larg: LG, righe: 2 }), X, G.tY, { ...B(t, bt), a: E(t, bt) * via, ev: EV(t, bt), sfuma: via, tinta });
    if (aR > 0) { c.save(); c.globalAlpha *= aR; c.font = `500 46px ${F_TXT}`; c.fillStyle = TESTO; c.textAlign = "left"; c.textBaseline = "middle"; c.fillText(TF_TITOLI[1], X, 632); c.restore(); }
    const wCol = (G.w - 26) / 2;
    TF_SCHEMA.colonne.forEach((nome, k) => {                                                  // le due colonne: la specie, l'individuo
      const a = fase(ts, TF.schema.colonne + k * .14, .3) * via;
      if (a <= 0) return;
      c.save(); c.globalAlpha *= a; c.translate(0, (1 - dolce(a)) * 14);
      c.font = `800 36px ${F_TIT}`; c.textAlign = "left"; c.textBaseline = "middle";
      const x = G.x + k * (wCol + 26), w = c.measureText(nome).width + 44;
      sagoma(c, () => tracciatoIn(c, x, 690, w, 60, 30), k ? matita(c, tinta) : "#fff", 5);
      c.fillStyle = INK; c.fillText(nome, x + 22, 721); c.restore();
    });
    TF_SCHEMA.celle.forEach((riga, i) => riga.forEach((testo, k) => {                         // che cosa vuol dire quel passo per l'una e per l'altro
      const a = fase(ts, TF.schema.righe[i] + .1 + k * .16, .3) * via;
      if (a <= 0) return;
      const x = G.x + k * (wCol + 26), y = G.sY + i * G.sP + 74;
      c.save(); c.globalAlpha *= a; c.translate((1 - dolce(a)) * -18, 0);
      sagoma(c, () => tracciatoIn(c, x, y, wCol, 116, 20), k ? matita(c, tinta) : "#fff", 5);
      let px = 44; c.font = `${k ? 700 : 500} ${px}px ${F_TXT}`;
      while (px > 26 && c.measureText(testo).width > wCol - 44) c.font = `${k ? 700 : 500} ${--px}px ${F_TXT}`;
      c.fillStyle = INK; c.textAlign = "left"; c.textBaseline = "middle"; c.fillText(testo, x + 22, y + 60); c.restore();
    }));
  }
  // i tre passi: nello schemino uno sotto l'altro, poi in riga in alto
  let xQ = G.x;
  passi.forEach(([nome], i) => {
    const w = larghi[i], xC = xQ, aR = fase(ts, TF.schema.righe[i], .3);
    xQ += w + G.gap;
    if (aR <= 0) return;
    const yT = G.sY + i * G.sP, on = Math.max(acc[i], tutti), grande = acc[i] * kG, nomeA = 1 - kG * (1 - acc[i]);
    const rQ = tra(tra(19, 23, kB), 32, grande), cxQ = tra(xC + w / 2, xC + 18 + rQ, nomeA);
    let pxQ = Math.round(tra(tra(32, 36, kB), 70, grande)); c.font = `800 ${pxQ}px ${F_TIT}`;
    while (pxQ > 22 && c.measureText(nome).width > w - 2 * rQ - 48) c.font = `800 ${--pxQ}px ${F_TIT}`;
    const cx = tra(X + 32, cxQ, kM), cy = tra(yT + 32, qy + qh / 2, kM), r = tra(32, rQ, kM), px = tra(56, pxQ, kM);
    c.save(); c.globalAlpha *= clamp(aR * 2);
    if (kM > 0) {                                                                            // la casella del passo, nella riga in alto
      c.save(); c.globalAlpha *= kM;
      c.beginPath(); tracciatoIn(c, xC, qy, w, qh, tra(18, 24, kB)); c.fillStyle = "#fff"; c.fill();
      if (on > 0) { c.save(); c.globalAlpha *= on; c.fillStyle = matita(c, "limone"); c.fill(); c.restore(); }
      c.lineWidth = tra(5, 6, kB); c.strokeStyle = on > .5 ? INK : "#b4b0bc"; c.stroke(); c.restore();
    }
    const spento = kM * (1 - on);                                                            // in alto, i passi non in corso stanno in grigio
    c.save(); c.globalAlpha *= 1 - .55 * spento; icona(c, String(i + 1), cx, cy, r, aR, "limone"); c.restore();
    const aN = tra(1, clamp(nomeA * 3 - 2), kM);                                             // il nome di un passo non in corso se ne va prima che la casella si stringa
    if (aN > 0) {
      c.save(); c.globalAlpha *= aN;
      if (kM >= 1) { c.beginPath(); c.rect(xC, qy, w, qh); c.clip(); }
      c.font = `800 ${px}px ${F_TIT}`; c.fillStyle = spento > .5 ? GRIGIO : INK; c.textAlign = "left"; c.textBaseline = "middle";
      c.fillText(nome, tra(X + 80, cxQ + rQ + 12, kM), cy + 2);
      c.restore();
    }
    c.restore();
  });
  const leFonti = a => {                                                                       // in fondo, a cose fatte, le fonti
    if (!s.fonti || a <= 0) return;
    let px = 27; c.font = `500 ${px}px ${F_TXT}`;
    while (px > 18 && c.measureText(s.fonti).width > G.w) c.font = `500 ${--px}px ${F_TXT}`;     // una riga sola: se è lunga, più piccola
    c.save(); c.globalAlpha *= a; c.fillStyle = GRIGIO; c.textAlign = "left"; c.textBaseline = "middle"; c.fillText(s.fonti, X, G.y1 - 14); c.restore();
  };
  if (schema) return leFonti(fase(ts, TF.schema.righe[2] + .9, .4));
  if (ts < TF.atto2 && !REG) return;
  // secondo atto: il titolo (grande, poi piccolo sopra la riga dei passi), la riga che spiega il passo in corso (alla
  // fine la frase che chiude) e le tre fasce
  const b2 = m.t1, kT = tra(1, G.eK, kB), unaRiga = (testo, peso, colore, a) => {
    if (a <= 0) return;
    let px = 42; c.font = `${peso} ${px}px ${F_TXT}`;
    while (px > 28 && c.measureText(testo).width > LG) c.font = `${peso} ${--px}px ${F_TXT}`;
    c.save(); c.globalAlpha *= a; c.fillStyle = colore; c.textAlign = "left"; c.textBaseline = "middle"; c.fillText(testo, G.x, G.rY); c.restore();
  };
  c.save(); c.translate(X, tra(G.tY, G.eY, kB)); c.scale(kT, kT); c.translate(-X, -G.tY);
  scriviB(c, adatta(c, TF_TITOLI[2], { max: 66, min: 46, larg: LG, righe: 1, bilancia: false }), X, G.tY, b2 ? { ...B(t, b2), a: E(t, b2), tinta } : { a: 1, tinta });
  c.restore();
  if (acceso >= 0) unaRiga(passi[acceso][1], 500, TESTO, clamp(acc[acceso] * 2 - 1) * kB * (1 - tutti));
  unaRiga(TF_TITOLI[3], 700, INK, fase(ts, TF.insieme + .15, .3));
  const aB = fase(ts, TF.atto2 + .2, .3), alte = tfAltezze(ts);
  if (aB > 0) {
    c.save(); c.globalAlpha *= clamp(aB * 2); c.translate(0, (1 - dolce(aB)) * 26);
    let y = G.y0;
    TF.fasce.forEach((f, j) => {
      const resta = f.b >= TF.insieme ? 1 : 1 - fase(ts, f.b, TF.apre);                      // l'ultima non torna grigia: da lì sono tutte a colori
      tfFascia(c, ts, j, y, alte[j], Math.max(fase(ts, f.a - TF.apre, TF.apre) * resta, fase(ts, TF.insieme, .4)));
      y += G.tr + alte[j] + G.gap;
    });
    c.restore();
  }
  leFonti(fase(ts, TF.insieme + .5, .4));
}
// ---------------------------------------------------------------- «Da gennaio, palestra»: la scena che cambia
// La copertina del post di Capodanno sulla counterselection che si muove (dal 30/12/2026). Una scena sola: il divano,
// il panettone, la borsa con la ragnatela. Prima l'iscrizione (un addebito che arriva comunque: nessuno si muove), poi
// nell'ambiente entra un pezzo per ogni variabile indipendente: la mensola con la quota che cresce, il barattolo con
// la somma da perdere, l'uditorio. Sono tratteggiati finché nessuna conseguenza è stata contattata. Alla fine il divano
// resta vuoto, la borsa non c'è più, e a ogni allenamento segnato sul calendario le conseguenze si colorano.
const { trattini: vgTrattini, arto: vgArto, vgPanettone, vgCanditi } = C.PEZZI;
const CS_PASSI = [["«Da gennaio, palestra»", "L'iscrizione: un addebito che arriva comunque."],
  ["Una quota che cresce", "Più allenamenti di fila, più costa interrompere."],
  ["Una somma da perdere", "Vale se la cifra ha valore per chi la perde."],
  ["Un uditorio", "Persone la cui approvazione ha valore (MO)."],
  ["Counterselection", "Modificare oggi l'ambiente che seleziona il comportamento di domani."],
  ["Contingenze sociali rilevanti", "La counterselection può essere più efficace se le coinvolge."]];
const CS_FONTI = "Donahoe e Palmer (2004) · Batchelder et al. (2023) · Patel et al. (2016) · Fournier e Andrade (2024)";
const CSG = { x: 60, y: 520, w: 888, h: 770, dy: 262, k: 960 / 888 };      // il riquadro è disegnato a 888×770 e poi ingrandito; sotto, la riga che lo descrive
// i tempi, in secondi: cal = il calendario passa a gennaio; add = compare l'addebito; v = quando entra ogni variabile;
// salto = il giorno saltato (una moneta lascia il barattolo); via = la figura si alza e prende la borsa; scorre = il divano
// esce a sinistra e da destra entra la strada (lunga CS.strada); arrivo = la palestra; dentro = si passa all'interno, sul
// tappeto; segni = gli allenamenti sul calendario
const CS = { cal: 1, add: 2, v: [4.4, 8.4, 12.6], salto: 10, via: 16.6, scorre: 17.6, arrivo: 21, dentro: 22.3, segni: [21.3, 23.7, 24.5], fine: 28.2,
  strada: 1900, ciglia: [3.1, 6.2, 7.9, 11.6, 14.9, 16.2, 19, 20.5, 25.6] };
CS.passi = [.15, CS.v[0], CS.v[1], CS.v[2], CS.via + .2, CS.dentro + .4];
function csMonete(c, x, y, n, pieno, k = 1) {                      // una pila di n monete con la base in (x, y)
  for (let i = 0; i < n; i++) {
    const yy = y - i * 15 * k;
    c.save();
    if (!pieno) c.setLineDash([9, 8]);
    sagoma(c, () => { c.moveTo(x - 30 * k, yy - 14 * k); c.lineTo(x - 30 * k, yy); c.ellipse(x, yy, 30 * k, 9 * k, 0, Math.PI, 0, true); c.lineTo(x + 30 * k, yy - 14 * k); c.closePath(); }, pieno ? matita(c, "limone") : FOGLIO, pieno ? 5 : 4);
    sagoma(c, () => c.ellipse(x, yy - 14 * k, 30 * k, 9 * k, 0, 0, 7), pieno ? COLORI.limone[0] : FOGLIO, pieno ? 5 : 4);
    c.restore();
  }
}
function csCalendario(c, ts) {
  const giorni = [[-9, "DICEMBRE", "31", ""], [CS.cal, "GENNAIO", "7", ""], [CS.salto, "GENNAIO", "8", "falso"],
    [CS.segni[0], "GENNAIO", "9", "vero"], [CS.segni[1], "GENNAIO", "11", "vero"], [CS.segni[2], "GENNAIO", "13", "vero"]];
  let i = 0; while (i + 1 < giorni.length && ts >= giorni[i + 1][0]) i++;
  const [t0, mese, n, segno] = giorni[i], k = i ? fase(ts, t0, .3) : 1;
  c.save(); c.translate(752, 166); c.rotate(.05); c.scale(1.08, 1.08);
  vgTrattini(c, [[0, -96, 0, -74]], 4); sagoma(c, () => c.arc(0, -98, 6, 0, 7), INK, 0);
  c.save(); c.translate(0, -76); c.scale(1, .25 + .75 * rimbalzo(k)); c.translate(0, 76);        // il foglio nuovo cala dall'alto
  sagoma(c, () => tracciatoIn(c, -68, -76, 136, 156, 12), FOGLIO, 6);
  c.save(); c.beginPath(); tracciatoIn(c, -68, -76, 136, 156, 12); c.clip();
  c.fillStyle = COLORI[mese === "DICEMBRE" ? "corallo" : "menta"][0]; c.fillRect(-68, -76, 136, 46); vgTrattini(c, [[-68, -30, 68, -30]], 5); c.restore();
  sagoma(c, () => tracciatoIn(c, -68, -76, 136, 156, 12), null, 6);
  c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
  c.font = `800 21px ${F_TIT}`; c.fillText(mese, 0, -52);
  c.font = `800 88px ${F_TIT}`; c.fillText(n, 0, 28);
  c.restore();
  if (segno) icona(c, segno, 62, 76, 34, fase(ts, t0 + .22, .3));
  c.restore(); c.textAlign = "left"; c.textBaseline = "alphabetic";
}
function csTesta(c, x, y, r, ts, quando, guarda, contento) {      // una persona dell'uditorio: testa tratteggiata, poi a colori
  const k = fase(ts, quando, .3); if (k <= 0) return;
  c.save(); c.translate(x, y); c.scale(rimbalzo(k), rimbalzo(k)); c.globalAlpha *= clamp(k * 3);
  c.save(); if (!contento) c.setLineDash([11, 9]);
  sagoma(c, () => tracciatoIn(c, -r * 1.05, r * .86, r * 2.1, r * 1.2, r * .5), contento ? matita(c, "lilla") : FOGLIO, 5);
  sagoma(c, () => c.arc(0, 0, r, 0, 7), FOGLIO, 5); c.restore();
  [-1, 1].forEach(d => sagoma(c, () => c.arc(d * r * .36 + guarda[0], -r * .08 + guarda[1], 5.5, 0, 7), INK, 0));
  c.lineWidth = 5; c.strokeStyle = INK; c.lineCap = "round"; c.beginPath();
  if (contento) { c.moveTo(-r * .34, r * .34); c.quadraticCurveTo(0, r * .66, r * .34, r * .34); } else { c.moveTo(-r * .22, r * .44); c.lineTo(r * .22, r * .44); }
  c.stroke(); c.restore();
}
function scenettaCounterselection(c, s, t, m, o) {
  const t0 = m.scena.t0, ts = t - t0, tinta = o.tinta, G = CSG, DY = G.dy;
  if (ts < CS.fine) segna(t); else segna(Math.floor(ts * 12));
  const fatti = CS.segni.filter(x => ts >= x).length;
  if (REG) {
    suona("cs0", "tratto", t0 + CS.cal, { d: .3, g: .6, v: 1 }); suona("cs1", "tac", t0 + CS.add, { g: .8, v: 1 }); suona("cs2", "tic", t0 + CS.add + .7, { g: .7, v: 2 });
    CS.v.forEach((x, i) => { suona("csv" + i, "tratto", t0 + x + .3, { d: .4, g: .6, v: i + 3 }); [0, 1, 2].forEach(j => suona("csp" + i + j, j % 2 ? "tac" : "tic", t0 + x + .55 + j * .35, { g: .7, v: j })); });
    suona("css", "tac", t0 + CS.salto + .1, { g: .9, v: 5 }); suona("csm", "tic", t0 + CS.salto + .55, { g: .8, v: 6 });
    suona("csa", "tratto", t0 + CS.via, { d: .5, g: .7, v: 7 }); suona("csb", "tac", t0 + CS.via + .9, { g: .8, v: 8 });
    for (let j = 0; j < 9; j++) suona("csw" + j, j % 2 ? "tac" : "tic", t0 + CS.scorre + .5 + j * .33, { g: .45, v: j });
    CS.segni.forEach((x, i) => suona("csc" + i, "campanello", t0 + x + .15, { g: .7 + i * .1, v: i }));
    suona("cse", "evidenziatore", t0 + CS.segni[2] + .7, { d: .5, g: .9, v: 3 });
  }
  // in alto: il passo (per le tre variabili con il numero) e la sua riga
  CS_PASSI.forEach(([nome, riga], i) => {
    const bn = m["p" + i], br = m["d" + i], poi = m["p" + (i + 1)], va = poi ? 1 - fase(t, poi.t0 - .32, .22) : 1, num = i >= 1 && i <= 3;
    if (!REG && (va <= 0 || t < bn.t0)) return;
    if (num) { c.save(); c.globalAlpha *= va; icona(c, String(i), G.x + 40, 449, 40, fase(t, bn.t0, .4), "limone"); c.restore(); }
    scriviB(c, adatta(c, nome, i ? { max: 60, min: 60, larg: LG, righe: 1, bilancia: false } : { max: 92, min: 54, larg: LG, righe: 1, bilancia: false }), G.x + (num ? 100 : 0), i ? 423 : 406, { ...B(t, bn), a: E(t, bn) * va, sfuma: va, tinta });   // tutti i titoli alla stessa misura
    scriviB(c, adatta(c, riga, { ...corpo(48), max: 48, min: 32, larg: G.w * G.k, righe: 2, bilancia: true }), G.x, G.y + G.h * G.k + 84, { ...B(t, br), a: E(t, br) * va, sfuma: va, colore: TESTO, tinta });
  });
  const riquadro = () => tracciatoIn(c, 0, 0, G.w, G.h, 34);
  c.save(); c.translate(G.x, G.y); c.scale(G.k, G.k);
  c.save(); c.beginPath(); riquadro(); c.clip();
  c.fillStyle = FOGLIO; c.fillRect(0, 0, G.w, G.h); c.lineJoin = "round"; c.lineCap = "round";
  c.translate(-6, 0);
  csCalendario(c, ts);
  // l'addebito: un cartellino al muro, e la moneta che se ne va comunque
  const kA = fase(ts, CS.add, .3);
  if (kA > 0) {
    c.save(); c.translate(178, 86); c.rotate(-.03); c.scale(rimbalzo(kA), rimbalzo(kA)); c.globalAlpha *= clamp(kA * 3) * (1 - .55 * fase(ts, CS.v[0] - .2, .4));
    sagoma(c, () => tracciatoIn(c, -138, -44, 276, 88, 12), FOGLIO, 5);
    c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; c.font = `800 25px ${F_TIT}`; c.fillText("ABBONAMENTO", 0, -14);
    c.font = `600 23px ${F_TXT}`; c.fillStyle = GRIGIO; c.fillText("addebito ogni mese", 0, 18);
    c.restore(); c.textAlign = "left"; c.textBaseline = "alphabetic";
    const kM = fase(ts, CS.add + .6, .9);
    if (kM > 0 && kM < 1) { c.save(); c.globalAlpha *= 1 - kM * kM; csMonete(c, 300 - 150 * kM, 120 - 150 * dolce(kM), 1, true, .8); c.restore(); }
  }
  // 1. la mensola con la quota che cresce
  const k1 = fase(ts, CS.v[0] + .3, .35);
  if (k1 > 0) {
    c.save(); c.globalAlpha *= clamp(k1 * 2);
    lineette(c, [[40, 292, 40 + 270 * dolce(k1), 292]], 7, INK);
    [0, 1, 2].forEach(j => {
      const kp = fase(ts, CS.v[0] + .55 + j * .35, .3); if (kp <= 0) return;
      c.save(); c.translate(88 + j * 88, 286); c.scale(1, rimbalzo(kp)); csMonete(c, 0, 0, j + 1, fatti > j && fase(ts, CS.segni[j] + .15, .01) > 0); c.restore();
      c.font = `700 24px ${F_TIT}`; c.fillStyle = GRIGIO; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText((j + 1) + "°", 88 + j * 88, 318);
    });
    c.restore(); c.textAlign = "left"; c.textBaseline = "alphabetic";
  }
  // 3. l'uditorio: tre persone che guardano
  [0, 1, 2].forEach(j => csTesta(c, 384 + j * 92, 132 + (j % 2 ? -24 : 0), 36, ts, CS.v[2] + .45 + j * .3, ts >= CS.via ? [0, 3] : [-3 + (1 - j) * 3, 6], fatti > j));
  [0, 1, 2].forEach(j => tfStella(c, 414 + j * 92, 92 + (j % 2 ? -24 : 0), fase(ts, CS.segni[j] + .25, .3) * .8));
  const kF = fase(ts, CS.v[2] + 1.5, .25) * (1 - fase(ts, CS.v[2] + 3.9, .25));
  if (kF > 0) {
    const F = { x: 322, y: 232, w: 330, h: 70, px: 500, py: 206 };
    fumetto(c, F.x, F.y, F.w, F.h, F.px, F.py, kF);
    c.save(); c.globalAlpha *= clamp(kF * 2.5); c.font = `800 36px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText("Com'è andata?", F.x + F.w / 2, F.y + F.h / 2 + 2); c.restore(); c.textAlign = "left"; c.textBaseline = "alphabetic";
  }
  // la scena della copertina, più in basso. Finché sta seduta, la figura è dietro il cuscino; da CS.via si alza, prende
  // la borsa e cammina sul posto mentre il mondo scorre verso sinistra: via il divano, poi la strada, infine la palestra
  c.save(); c.translate(0, DY);
  const TERRA = 432, SEDUTA = 322, FX = 400, K = .5, tela = matita(c, "lilla");
  const alza = dolce(fase(ts, CS.via, .6)), inPiedi = ts >= CS.via, presa = dolce(fase(ts, CS.via + .5, .45));
  const sc = CS.strada * dolce(fase(ts, CS.scorre, CS.arrivo - CS.scorre)), passo = sc / 62, fermo = sc <= 0 || sc >= CS.strada;
  const FY = 152 - 44 * alza - (fermo ? 0 : 5 * Math.abs(Math.sin(passo)));
  const fetta = () => {
    sagoma(c, () => { c.moveTo(-27, 46); c.lineTo(-25, -22); c.lineTo(22, -22); c.arc(32, -2, 16, Math.PI * 1.36, Math.PI * .72, true); c.lineTo(27, 46); c.closePath(); }, matita(c, "limone"), 5.5);
    sagoma(c, () => { c.moveTo(-29, -20); c.bezierCurveTo(-34, -62, 34, -62, 25, -20); c.closePath(); }, matita(c, "pesca"), 5.5);
    vgCanditi(c, [[-10, -2], [6, 16], [-12, 26]], 4.5);
  };
  const sg = { sereno: [9, -3], su1: [-13, -9], giu: [-13, 8], su3: [3, -12], borsa: [13, 8], avanti: [13, 1] };
  const visi = [{ t: -9, e: tfViso("contento", sg.sereno) }, { t: CS.v[0] + .5, e: tfViso("curioso", sg.su1) }, { t: CS.v[0] + 3.2, e: tfViso("sereno", sg.sereno) },
    { t: CS.v[1] + .5, e: tfViso("curioso", sg.giu) }, { t: CS.salto + .3, e: tfViso("tirato", sg.giu) }, { t: CS.v[2] + .5, e: tfViso("sorpreso", sg.su3) },
    { t: CS.v[2] + 2, e: tfViso("perplesso", sg.su3) }, { t: CS.v[2] + 3.4, e: tfViso("pensoso", sg.borsa) }, { t: CS.via - .2, e: tfViso("sereno", sg.borsa) },
    { t: CS.scorre, e: tfViso("sereno", sg.avanti) }, { t: CS.arrivo - .1, e: tfViso("contento", sg.avanti) }];
  const testa = () => tfTesta(c, FX, FY, K, tfVisoA(visi, ts, CS.ciglia.some(x => ts >= x && ts < x + .12)), "pesca");
  const borsa = (ragnatela) => {                                   // la borsa, disegnata attorno al suo centro (752, 389)
    const mx = 752, my = 352, mr = 50, gradi = [200, 232, 270, 308, 340];
    if (ragnatela > 0) {
      c.save(); c.globalAlpha *= ragnatela; c.lineWidth = 3; c.strokeStyle = INK;
      gradi.forEach(g => { const a = g * Math.PI / 180; c.beginPath(); c.moveTo(mx, my); c.lineTo(mx + Math.cos(a) * mr, my + Math.sin(a) * mr); c.stroke(); });
      [.36, .68].forEach(q => { c.beginPath();
        gradi.forEach((g, i, tt) => { const a = g * Math.PI / 180, x = mx + Math.cos(a) * mr * q, y = my + Math.sin(a) * mr * q;
          if (!i) c.moveTo(x, y); else { const b = (g + tt[i - 1]) / 2 * Math.PI / 180; c.quadraticCurveTo(mx + Math.cos(b) * mr * q * .8, my + Math.sin(b) * mr * q * .8, x, y); } });
        c.stroke(); });
      c.restore();
    }
    [[16, INK], [7, COLORI.limone[0]]].forEach(([sp, col]) => { c.lineWidth = sp; c.strokeStyle = col; c.beginPath(); c.arc(mx, my, mr, Math.PI * 1.04, Math.PI * 1.96); c.stroke(); });
    sagoma(c, () => tracciatoIn(c, 646, 346, 212, 86, 36), matita(c, "cielo"), 7);
    vgTrattini(c, [[676, 366, 828, 366]], 4);
    sagoma(c, () => tracciatoIn(c, 684, 378, 136, 38, 8), FOGLIO, 4.5);
    c.font = `800 23px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText("PALESTRA", 752, 398);
    c.textAlign = "left"; c.textBaseline = "alphabetic";
  };
  const kD = dolce(fase(ts, CS.dentro, .6));
  c.save(); c.translate(-900 * kD, 0);
  if (kD < 1) {
  // la strada: spunta da destra sotto i piedi, con la mezzeria che scorre
  const kS = fase(ts, CS.scorre, .7);
  if (kS > 0) {
    const x0 = 880 * (1 - dolce(kS));
    c.save(); c.beginPath(); c.rect(x0, TERRA, 900, 90); c.clip();
    c.fillStyle = "#d8d5df"; c.fillRect(0, TERRA, 900, 90);
    c.setLineDash([52, 38]); c.lineDashOffset = sc; lineette(c, [[-20, TERRA + 38, 920, TERRA + 38]], 8, "#fff"); c.setLineDash([]);
    lineette(c, [[x0, TERRA + 3, x0, TERRA + 90]], 6, INK);
    c.restore();
  }
  lineette(c, [[30, TERRA, 870, TERRA]], 6, INK);
  // quello che scorre: il divano col tavolino e il panettone, poi un lampione, un albero e la palestra
  c.save(); c.translate(-sc, 0);
  if (sc < 1000) {
    [218, 556].forEach(x => sagoma(c, () => c.rect(x, TERRA - 26, 26, 24), INK, 0));
    sagoma(c, () => tracciatoIn(c, 196, 176, 408, 220, 44), tela, 7);
    if (!inPiedi) {
      const chi = vgPersona(c, { x: FX, y: FY, k: K, maglia: "menta", e: {}, mani: [null, { x: 536, y: 250, g: 20, h: 84 }] }, SEDUTA);
      sagoma(c, () => tracciatoIn(c, 232, SEDUTA, 336, 88, 20), tela, 7);
      [164, 548].forEach(x => sagoma(c, () => tracciatoIn(c, x, 262, 88, 148, 34), tela, 7));
      [356, 444].forEach(x => { vgArto(c, [[x, 330], [x, 404]], 30, matita(c, "menta")); sagoma(c, () => tracciatoIn(c, x - 24, 398, 62, 32, 15), matita(c, "corallo"), 5.5); });
      c.save(); c.translate(556, 184); c.rotate(.22); c.scale(1.22, 1.22); fetta(); c.restore();
      chi.mano(1); chi.mano(0); testa();
    } else {
      sagoma(c, () => tracciatoIn(c, 232, SEDUTA, 336, 88, 20), tela, 7);
      [164, 548].forEach(x => sagoma(c, () => tracciatoIn(c, x, 262, 88, 148, 34), tela, 7));
      const kf = dolce(fase(ts, CS.via, .45));                                                 // la fetta resta sul divano
      c.save(); c.translate(tra(556, 500, kf), tra(184, 300, kf)); c.rotate(tra(.22, 1.25, kf)); c.scale(tra(1.22, .95, kf), tra(1.22, .95, kf)); fetta(); c.restore();
    }
    vgTrattini(c, [[84, 372, 84, TERRA], [60, TERRA, 108, TERRA]], 7);
    sagoma(c, () => tracciatoIn(c, 22, 352, 124, 20, 9), FOGLIO, 6);
    sagoma(c, () => c.ellipse(84, 350, 56, 9, 0, 0, 7), FOGLIO, 5);
    vgPanettone(c, 84, 346, .92);
    // 2. il barattolo con la somma da perdere, sul bracciolo: al giorno saltato una moneta se ne va
    const k2 = fase(ts, CS.v[1] + .4, .3);
    if (k2 > 0) {
      const perse = ts >= CS.salto + .45 ? 1 : 0, kM = fase(ts, CS.salto + .45, .9);
      c.save(); c.translate(208, 262); c.scale(rimbalzo(k2), rimbalzo(k2)); c.globalAlpha *= clamp(k2 * 3);
      csMonete(c, 0, -8, 4 - perse, true, .78);
      c.save(); c.globalAlpha *= .9; sagoma(c, () => tracciatoIn(c, -40, -104, 80, 104, 14), null, 6); c.restore();
      lineette(c, [[-46, -104, 46, -104]], 8, INK);
      c.restore();
      if (kM > 0 && kM < 1) { c.save(); c.globalAlpha *= 1 - kM * kM; csMonete(c, 208 - 190 * kM, 140 - 120 * Math.sin(Math.PI * kM * .8), 1, true, .78); c.restore(); }
      const kT = fase(ts, CS.salto + .5, .3) * (1 - fase(ts, CS.salto + 2.2, .3));
      if (kT > 0) { c.save(); c.globalAlpha *= kT; c.translate(118, 196 - 30 * fase(ts, CS.salto + .5, 1.6)); sagoma(c, () => c.arc(0, 0, 26, 0, 7), COLORI.corallo[0], 5); lineette(c, [[-12, 0, 12, 0]], 6, INK); c.restore(); }
    }
    if (presa <= 0) borsa(1);
  }
  if (sc > 0) {
    const lx = 1080;                                                                           // il lampione
    lineette(c, [[lx, TERRA, lx, 150], [lx, 150, lx + 54, 150]], 8, INK); sagoma(c, () => tracciatoIn(c, lx + 30, 150, 52, 24, 10), COLORI.limone[0], 5);
    const ax = 1420;                                                                           // l'albero
    sagoma(c, () => c.rect(ax - 12, 300, 24, TERRA - 300), matita(c, "pesca"), 6);
    sagoma(c, () => c.ellipse(ax, 236, 88, 96, 0, 0, 7), matita(c, "menta"), 7);
    const px = CS.strada + 540;                                                                // la palestra: la porta resta a destra della figura
    sagoma(c, () => c.rect(px, 110, 420, TERRA - 110), matita(c, "cielo"), 7);
    sagoma(c, () => c.rect(px - 16, 92, 452, 26), INK, 0);
    sagoma(c, () => tracciatoIn(c, px + 36, 138, 300, 70, 12), FOGLIO, 6);
    c.font = `800 44px ${F_TIT}`; c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText("PALESTRA", px + 186, 175); c.textAlign = "left"; c.textBaseline = "alphabetic";
    sagoma(c, () => tracciatoIn(c, px + 28, 240, 150, 108, 10), FOGLIO, 6);                    // la vetrina col manubrio
    lineette(c, [[px + 66, 294, px + 140, 294]], 9, INK);
    [px + 58, px + 148].forEach(x => sagoma(c, () => tracciatoIn(c, x - 12, 268, 24, 52, 8), COLORI.corallo[0], 5));
    sagoma(c, () => tracciatoIn(c, px + 212, 232, 116, TERRA - 232 + 12, 10), FOGLIO, 7);     // la porta
    sagoma(c, () => c.arc(px + 232, 340, 7, 0, 7), INK, 0);
  }
  c.restore();
  // la figura in piedi: si alza, prende la borsa, cammina sul posto
  if (inPiedi) {
    const osc = fermo ? 0 : Math.sin(passo), anca = FY + 172;
    [-1, 1].forEach(d => {
      const x = FX + d * tra(44, 30, alza), dx = d * osc * 26, su = fermo ? 0 : Math.max(0, d * Math.cos(passo)) * 12;
      vgArto(c, [[x, tra(330, anca, alza)], [x + dx * .5, tra(367, anca + 62, alza) - su * .5], [x + dx, 404 - su]], 30, matita(c, "menta"));
      sagoma(c, () => tracciatoIn(c, x + dx - 24, 398 - su, 62, 32, 15), matita(c, "corallo"), 5.5);
    });
    const mx = FX + 92 + osc * 9, my = FY + tra(98, 196, alza);
    const chi = vgPersona(c, { x: FX, y: FY, k: K, maglia: "menta", e: {},
      mani: [{ x: FX - 92 - osc * 9, y: FY + tra(170, 196, alza), g: 180, h: 62 }, { x: mx, y: my, g: tra(20, 180, alza), h: tra(84, 62, alza) }] }, FY + 180);
    lineette(c, [[FX - 73, FY + 180, FX + 73, FY + 180]], 3.5, INK);                             // l'orlo della maglia
    if (presa > 0) {                                                                           // la borsa sale alla mano e ci resta appesa
      const bk = tra(1, .56, presa), bx = tra(752, mx, presa), by = tra(389, my + 62, presa);
      c.save(); c.translate(bx, by); c.scale(bk, bk); c.translate(-752, -389); borsa(1 - fase(ts, CS.via + .5, .3)); c.restore();
    }
    chi.mano(0); chi.mano(1); testa();
    tfStella(c, FX + 96, FY - 96, fase(ts, CS.arrivo + .1, .3));
  }
  }
  c.restore();
  // dentro la palestra: il tappeto visto di fronte, la figura che corre, la borsa per terra
  if (kD > 0) {
    c.save(); c.translate(900 * (1 - kD), 0);
    const corsa = (ts - CS.dentro) * 9.5, o2 = Math.sin(corsa), RY = 96 - 7 * Math.abs(Math.cos(corsa));
    lineette(c, [[30, TERRA, 870, TERRA]], 6, INK);
    sagoma(c, () => tracciatoIn(c, 600, 250, 230, 22, 8), matita(c, "pesca"), 6);                   // la rastrelliera coi manubri
    lineette(c, [[624, 272, 624, TERRA], [806, 272, 806, TERRA]], 7, INK);
    [640, 716].forEach(x => { lineette(c, [[x + 14, 232, x + 60, 232]], 8, INK); [x + 8, x + 66].forEach(q => sagoma(c, () => tracciatoIn(c, q - 10, 214, 20, 36, 7), COLORI.corallo[0], 5)); });
    c.save(); c.translate(120, 389); c.scale(.8, .8); c.translate(-752, -389); borsa(0); c.restore();
    sagoma(c, () => { c.moveTo(292, TERRA + 44); c.lineTo(318, 366); c.lineTo(482, 366); c.lineTo(508, TERRA + 44); c.closePath(); }, "#d8d5df", 7);      // il nastro
    c.save(); c.beginPath(); c.moveTo(292, TERRA + 44); c.lineTo(318, 366); c.lineTo(482, 366); c.lineTo(508, TERRA + 44); c.closePath(); c.clip();
    for (let j = 0; j < 5; j++) { const q = ((j + (corsa / 6.28) % 1) / 5), y = 366 + (TERRA + 44 - 366) * q * q; lineette(c, [[280, y, 520, y]], 5, "#fff"); }
    c.restore();
    [-1, 1].forEach(d => { lineette(c, [[400 + d * 118, TERRA + 30, 400 + d * 132, 238]], 9, INK); sagoma(c, () => tracciatoIn(c, 400 + d * 132 - 13, 214, 26, 46, 10), COLORI.cielo[0], 5); });
    [-1, 1].forEach(d => {
      const su = Math.max(0, d * o2) * 46, x = 400 + d * 30;
      vgArto(c, [[x, RY + 172], [x + d * su * .22, RY + 236 - su * .55], [x, 404 - su]], 30, matita(c, "menta"));
      sagoma(c, () => tracciatoIn(c, x - 24, 398 - su, 62, 32, 15), matita(c, "corallo"), 5.5);
    });
    const chi = vgPersona(c, { x: FX, y: RY, k: K, maglia: "menta", e: {},
      mani: [{ x: FX - 132, y: 236, g: 6, h: 58, fuori: -6 }, { x: FX + 132, y: 236, g: -6, h: 58, fuori: 6 }] }, RY + 180);   // le mani ferme sulle impugnature
    lineette(c, [[FX - 73, RY + 180, FX + 73, RY + 180]], 3.5, INK);
    chi.mano(0); chi.mano(1);
    tfTesta(c, FX, RY, K, { ...tfViso("contento", [0, 2]), batte: CS.ciglia.some(x => ts >= x && ts < x + .12) }, "pesca");
    [[-1, 0], [1, .5]].forEach(([d, f]) => { const q = ((corsa / 9 + f) % 1); c.save(); c.globalAlpha *= 1 - q; sagoma(c, () => c.ellipse(FX + d * (86 + 30 * q), RY - 40 + 50 * q, 6, 10, d * .5, 0, 7), COLORI.cielo[0], 4); c.restore(); });   // le gocce
    c.restore();
  }
  c.restore();
  c.restore();
  c.beginPath(); riquadro(); c.lineWidth = 7; c.strokeStyle = INK; c.lineJoin = "round"; c.stroke();
  c.restore();
  const kFo = fase(ts, CS.segni[2] + .8, .4);
  if (kFo > 0) { c.save(); c.globalAlpha *= kFo; let px = 25; c.font = `600 ${px}px ${F_TXT}`; const f = String(s.fonti || "").trim() || CS_FONTI;
    while (px > 16 && c.measureText(f).width > G.w * G.k - 20) { px--; c.font = `600 ${px}px ${F_TXT}`; }
    c.fillStyle = GRIGIO; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(f, W / 2, G.y + G.h * G.k + 36); c.restore(); c.textAlign = "left"; c.textBaseline = "alphabetic"; }
}
// ---------------------------------------------------------------- i numeri su misura
// Un numero fatto per un solo post sta in un file a parte, dati/divulgazione/numeri/<id del post>.js (dal 31/12/2026):
// lo serve /api/numeri.js e si registra da sé con Verticale.numero(nome, { … }), insieme alla vignetta di copertina
// (Carosello.registraVignetta). La cornice è quella della counterselection: in alto il passo, con il numero nel cerchio se
// è un passo numerato; al centro il riquadro grande, dove il file disegna la sua scena; sotto, la riga che descrive quello
// che si vede; alla fine le fonti in piccolo. I testi stanno nella scena del copione (s.passi, s.fonti), quelli che
// mancano sono nel file. def = {
//   fine: quanto dura la scena, in secondi; coda: quanto resta ferma (di serie .5);
//   passi: [{ nome, riga, da, numero }]   da = quando comincia a scriversi; numero = la cifra nel cerchio, se c'è
//   fonti, fontiDa: la riga delle fonti e quando compare;
//   suoni(suono, A): i suoni, suono(chiave, famiglia, secondo, { d, g, v })
//   disegna(c, ts, A): la scena al secondo ts, dentro un riquadro di 888×770 (A = gli attrezzi, più s, o, passi) }
const SU_MISURA = {};
const suMisura = nome => (Object.prototype.hasOwnProperty.call(SU_MISURA, nome) ? SU_MISURA[nome] : null);
function numero(nome, def) { if (def && typeof def.disegna === "function" && def.fine > 0 && !NUMERI_DI_SERIE.has(nome)) { SU_MISURA[nome] = def; _tempi = { k: null, v: null }; _suoni = { k: null, v: null }; } }
const NUMERI_DI_SERIE = new Set(["scena", "regalo", "qui_prende", "tre_fonti", "counterselection"]);
const passiSuMisura = (s, def) => (def.passi || []).map((p, i) => { const x = (Array.isArray(s.passi) ? s.passi : [])[i] || {};
  return { ...p, nome: String(x.nome || "").trim() || p.nome || "", riga: String(x.riga || "").trim() || p.riga || "" }; }).filter(p => p.nome || p.riga);
const battuteSuMisura = (s, def) => [[
  { id: "scena", entra: 0, gesto: def.fine },
  ...passiSuMisura(s, def).flatMap((p, i) => [
    { id: "p" + i, con: "scena", dopo: p.da || 0, testo: p.nome || " ", ruolo: "titolo" },
    p.riga && { id: "d" + i, con: "p" + i, dopoVis: .12, testo: p.riga, ruolo: "corpo" }]),
], { da: .05, coda: def.coda ?? .5 }];
function scenettaSuMisura(c, s, t, m, o, def) {
  const t0 = m.scena.t0, ts = t - t0, tinta = o.tinta, G = CSG, passi = passiSuMisura(s, def);
  const A = { ...ATTREZZI, s, o, t, m, passi, tinta };
  if (ts < def.fine) segna(t); else segna(Math.floor(ts * 12));
  if (REG && def.suoni) def.suoni((chiave, famiglia, quando, altro) => suona("sm" + chiave, famiglia, t0 + quando, altro), A);
  // in alto: il passo, tutti alla stessa misura (il primo, se non è numerato, è il gancio: più grande); sotto il riquadro la sua riga
  passi.forEach(({ nome, riga, numero: cifra }, i) => {
    const bn = m["p" + i], br = m["d" + i], poi = m["p" + (i + 1)], va = poi ? 1 - fase(t, poi.t0 - .32, .22) : 1;
    if (!bn || (!REG && (va <= 0 || t < bn.t0))) return;
    const num = cifra != null && cifra !== "", gancio = !i && !num;
    if (num) { c.save(); c.globalAlpha *= va; icona(c, String(cifra), G.x + 40, 449, 40, fase(t, bn.t0, .4), "limone"); c.restore(); }
    scriviB(c, adatta(c, nome, gancio ? { max: 92, min: 54, larg: 900, righe: 1, bilancia: false } : { max: 60, min: 60, larg: num ? 830 : 930, righe: 1, bilancia: false }),
      G.x + (num ? 100 : 0), gancio ? 406 : 423, { ...B(t, bn), a: E(t, bn) * va, sfuma: va, tinta });
    if (br) scriviB(c, adatta(c, riga, { ...corpo(48), max: 48, min: 32, larg: G.w * G.k, righe: 2, bilancia: true }), G.x, G.y + G.h * G.k + 84, { ...B(t, br), a: E(t, br) * va, sfuma: va, colore: TESTO, tinta });
  });
  const riquadro = () => tracciatoIn(c, 0, 0, G.w, G.h, 34);
  c.save(); c.translate(G.x, G.y); c.scale(G.k, G.k);
  c.save(); c.beginPath(); riquadro(); c.clip();
  c.fillStyle = FOGLIO; c.fillRect(0, 0, G.w, G.h); c.lineJoin = "round"; c.lineCap = "round";
  c.save(); try { def.disegna(c, ts, A); } finally { c.restore(); }
  c.restore();
  c.setLineDash([]); c.globalAlpha = 1;
  c.beginPath(); riquadro(); c.lineWidth = 7; c.strokeStyle = INK; c.lineJoin = "round"; c.stroke();
  c.restore(); c.textAlign = "left"; c.textBaseline = "alphabetic";
  const f = String(s.fonti || "").trim() || def.fonti || "", kF = f ? fase(ts, def.fontiDa ?? Math.max(0, def.fine - 3), .4) : 0;
  if (kF > 0) {
    c.save(); c.globalAlpha *= kF; let px = 25; c.font = `600 ${px}px ${F_TXT}`;
    while (px > 16 && c.measureText(f).width > G.w * G.k - 20) { px--; c.font = `600 ${px}px ${F_TXT}`; }
    c.fillStyle = GRIGIO; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(f, W / 2, G.y + G.h * G.k + 36); c.restore(); c.textAlign = "left"; c.textBaseline = "alphabetic";
  }
}
// Gli attrezzi con cui un numero su misura disegna: gli stessi delle scenette fatte in questo file
const ATTREZZI = { W, H, INK, TESTO, GRIGIO, FOGLIO, COLORI, MATITA, F_TIT, F_TXT, clamp, ease, dolce, tra, rimbalzo, fase, segna, matita,
  sagoma, tracciatoIn, lineette, trattini: vgTrattini, arto: vgArto, vgPersona, icona, fumetto, scoppio, viso, mano, braccio, asterisco, freccia, linea, rett,
  ESPRESSIONI, tfViso, tfVisoA, tfTesta, tfStella, tfPosa, tfLungo, tfBoccone, qpCapelli, qpNuvola, csTesta, csMonete, grafico, componi, scrivi, adatta, scritta,
  PEZZI: C.PEZZI };
// gesto: quanto dura la scenetta prima della frase; frase: quando comincia a scriversi; coda: quanto resta ferma alla fine
const ANIMAZIONI = { regalo: { gesto: RG.frase, frase: RG.frase, coda: .9, disegna: scenettaRegalo } };
// Una vignetta animata: l'occhiello, il gesto (che dura sempre uguale) e le parole, che si scrivono. «regalo» e
// «qui_prende» sono numeri fatti apposta; tutte le altre si compongono con un oggetto e i momenti
TIPI.vignetta = {
  battute: s => {
    if (suMisura(s.animazione)) return battuteSuMisura(s, suMisura(s.animazione));
    if (s.animazione === "regalo") {
      const a = ANIMAZIONI.regalo;
      return [[
        { id: "scena", entra: 0, gesto: a.gesto },
        s.occhiello && { id: "occhiello", con: "scena", dopo: 0, testo: s.occhiello, entra: .35 },
        { id: "frase", con: "scena", dopo: a.frase, testo: s.frase || "", ruolo: "titolo" },
      ], { da: .05, coda: a.coda }];
    }
    if (s.animazione === "qui_prende") {
      return [[
        { id: "scena", entra: 0, gesto: QP.fine },
        s.occhiello && { id: "occhiello", con: "scena", dopo: 0, testo: s.occhiello, entra: .35 },
        ...qpPassi(s).flatMap(([nome, riga], i) => [
          { id: "p" + i, con: "scena", dopo: QP.passi[i], testo: nome, ruolo: "titolo" },
          { id: "d" + i, con: "p" + i, dopoVis: .12, testo: riga, ruolo: "corpo" }]),
      ], { da: .05, coda: .5 }];
    }
    if (s.animazione === "counterselection") {
      return [[
        { id: "scena", entra: 0, gesto: CS.fine },
        ...CS_PASSI.flatMap(([nome, riga], i) => [
          { id: "p" + i, con: "scena", dopo: CS.passi[i], testo: nome, ruolo: "titolo" },
          { id: "d" + i, con: "p" + i, dopoVis: .12, testo: riga, ruolo: "corpo" }]),
      ], { da: .05, coda: .5 }];
    }
    if (s.animazione === "tre_fonti") {
      const parte = tfParte(s);
      if (parte === "scenette") return [[{ id: "scena", entra: 0, gesto: TF.fine - TF.fasce[0].a }], { da: .05, coda: .3 }];
      if (parte === "schema") return [[
        { id: "scena", entra: 0, gesto: TF.atto2 },
        { id: "t0", con: "scena", dopo: .05, testo: TF_TITOLI[0], ruolo: "titolo" },
      ], { da: .05, coda: .5 }];
      return [[
        { id: "scena", entra: 0, gesto: TF.fine },
        { id: "t0", con: "scena", dopo: .05, testo: TF_TITOLI[0], ruolo: "titolo" },
        { id: "t1", con: "scena", dopo: TF.atto2 + .25, testo: TF_TITOLI[2], ruolo: "titolo" },
      ], { da: .05, coda: .6 }];
    }
    const mom = momentiDi(s), allaFine = arrivaAllaFine(s, mom);
    return [[
      { id: "scena", entra: 0, gesto: gestoScenetta(s) },
      s.occhiello && { id: "occhiello", con: "scena", dopo: 0, testo: s.occhiello, entra: .35 },
      ...mom.map((x, i) => x.come === "urla" ? { id: "m" + i, entra: .16, gesto: URLO_D }
        : x.come === "tace" ? { id: "m" + i, entra: .2, gesto: .65 }
        : { id: "m" + i, testo: x.testo, ruolo: "titolo", pausa: allaFine && i === mom.length - 1 ? .8 : .34 }),
    ], { da: .05, coda: .9 }];
  },
  disegna(c, s, t, m, o) {
    if (suMisura(s.animazione)) return scenettaSuMisura(c, s, t, m, o, suMisura(s.animazione));
    ({ regalo: scenettaRegalo, qui_prende: scenettaQuiPrende, tre_fonti: scenettaTreFonti, counterselection: scenettaCounterselection }[s.animazione] || scenetta)(c, s, t, m, o);
  },
};

// ---------------------------------------------------------------- il reel
// contesto «o»: { colore, pillola, serie } (dal post, o scritti a mano nel reel)
const DURATA_MIN = 1.5, DURATA_MAX = 30;
const scritturaDi = (reel, s) => SCRITTURE.includes(s.scrittura) ? s.scrittura : SCRITTURE.includes(reel.scrittura) ? reel.scrittura : "intera";
function tempiScena(s, i, n, ritmo, reel = {}) {
  const tipo = TIPI[s.tipo] || TIPI.testo, prima = i === 0, ultima = i === n - 1;
  const [battute, opz] = tipo.battute(s, { prima, ultima });
  const fai = r => regia(battute, { ...opz, ritmo: r, subito: prima, uscita: ultima ? .4 : reel.pagina ? USCITA_PAGINA : USCITA, scrittura: scritturaDi(reel, s) });
  let m = fai(ritmo);
  const voluta = +s.durata;
  if (voluta >= DURATA_MIN) {                      // durata scelta a mano: si cerca il ritmo che la dà
    let lo = .05, hi = 8;
    if (fai(lo).d >= voluta) m = fai(lo);
    else if (fai(hi).d <= voluta) m = fai(hi);
    else { for (let k = 0; k < 28; k++) { const r = (lo + hi) / 2; if (fai(r).d < voluta) lo = r; else hi = r; } m = fai(hi); }
    if (m.d < voluta) m.d = voluta;
  }
  return m;
}
let _tempi = { k: null, v: null };
function tempi(reel) {
  const scene = (reel && reel.scene) || [], ritmo = clamp(+reel.ritmo || 1, .5, 1.6);
  const k = [ritmo, reel.scrittura, !!reel.pagina] + JSON.stringify(scene);
  if (_tempi.k === k) return _tempi.v;
  let t0 = 0;
  const v = { k, scene: scene.map((s, i) => { const m = tempiScena(s, i, scene.length, ritmo, reel), q = { inizio: t0, d: m.d, m }; t0 += m.d; return q; }) };
  v.durata = t0;
  _tempi = { k, v };
  return v;
}
const durata = reel => tempi(reel).durata;
function scenaA(reel, t) {
  const sc = tempi(reel).scene;
  for (let i = 0; i < sc.length; i++) if (t < sc[i].inizio + sc[i].d) return i;
  return sc.length - 1;
}
function tela(canvas, scala) {
  const w = Math.round(W * scala), h = Math.round(H * scala);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  const c = canvas.getContext("2d");
  c.setTransform(scala, 0, 0, scala, 0, 0); c.globalAlpha = 1; c.textAlign = "left"; c.setLineDash([]);
  return c;
}
function testata(c, o, col, y = 286, X0 = X) {
  if (!o.pillola) return;
  const pil = pillola(c, String(o.pillola).toUpperCase(), X0, y, { fondo: col[1], px: 32, maxLarg: o.serie ? 520 : 888 });
  if (o.serie) {
    let p = 30; const s = String(o.serie).toUpperCase();
    for (; p > 18; p--) { c.font = `700 ${p}px ${F_TIT}`; if (X0 + pil.w + 26 + c.measureText(s).width <= W - X0) break; }
    scritta(c, s, X0 + pil.w + 26, y + pil.h / 2 + p * .36, { px: p, centro: false, colore: GRIGIO });
  }
}
function zone(c, tipo) {
  const z = ZONE[tipo];
  c.save(); c.fillStyle = "rgba(230,40,60,.16)";
  c.fillRect(0, 0, W, z.alto); c.fillRect(0, H - z.basso, W, z.basso);
  if (z.lato) c.fillRect(W - z.lato, z.latoDa, z.lato, H - z.basso - z.latoDa);
  c.strokeStyle = "rgba(30,90,220,.6)"; c.lineWidth = 3; c.setLineDash([16, 12]); c.strokeRect(0, 240, W, 1440); c.restore();   // il ritaglio 3:4 della griglia
  c.setLineDash([]);
}
// ---------------------------------------------------------------- la pagina che gira
// Il foglio si piega lungo una retta che lo attraversa dall'angolo in basso a destra fino a quello in alto a
// sinistra: la parte oltre la piega si ribalta (se ne vede il retro) e scopre la pagina che viene.
const ANTICIPO_PAGINA = .05;                      // il fruscio comincia un attimo prima che l'angolo si alzi (nelle registrazioni il grosso cade a 0,45 s)
function taglia(poli, nx, ny, d, lato) {          // la parte del poligono con n·p ≤ d (lato 1) o ≥ d (lato -1)
  const out = [];
  poli.forEach((a, i) => {
    const b = poli[(i + 1) % poli.length], da = lato * (nx * a[0] + ny * a[1] - d), db = lato * (nx * b[0] + ny * b[1] - d);
    if (da <= 0) out.push(a);
    if ((da < 0 && db > 0) || (da > 0 && db < 0)) { const k = da / (da - db); out.push([a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k]); }
  });
  return out;
}
function giraPagina(c, foglio, x) {
  const f = Math.pow(clamp(x), 1.5);                                   // l'angolo si alza piano, poi il foglio vola via
  const ang = (42 - 24 * f) * Math.PI / 180, nx = Math.cos(ang), ny = Math.sin(ang);
  const d = (nx * W + ny * H) * (1 - f) - 36 * f;
  const pagina = [[0, 0], [W, 0], [W, H], [0, H]], ferma = taglia(pagina, nx, ny, d, 1), alzata = taglia(pagina, nx, ny, d, -1);
  const via = poli => { c.beginPath(); poli.forEach(([px, py], i) => i ? c.lineTo(px, py) : c.moveTo(px, py)); c.closePath(); };
  if (ferma.length > 2) { c.save(); via(ferma); c.clip(); c.drawImage(foglio, 0, 0, W, H); c.restore(); }
  if (alzata.length < 3) return;
  const sc = c.getTransform().a, p0 = [nx * d, ny * d], prof = Math.max(1, ...alzata.map(([px, py]) => nx * px + ny * py - d));
  // l'ombra che il foglio alzato lascia sulla pagina scoperta
  c.save(); via(alzata); c.clip();
  let g = c.createLinearGradient(p0[0], p0[1], p0[0] + nx * 170, p0[1] + ny * 170);
  g.addColorStop(0, "rgba(23,21,28,.22)"); g.addColorStop(1, "rgba(23,21,28,0)");
  c.fillStyle = g; c.fillRect(0, 0, W, H); c.restore();
  // il lembo ribaltato: il retro del foglio, più chiaro dove curva
  const lembo = alzata.map(([px, py]) => { const k = 2 * (nx * px + ny * py - d); return [px - k * nx, py - k * ny]; });
  g = c.createLinearGradient(p0[0], p0[1], p0[0] - nx * prof, p0[1] - ny * prof);
  g.addColorStop(0, "#d8cebd"); g.addColorStop(Math.min(.3, 26 / prof), "#fffefa"); g.addColorStop(Math.min(.6, 150 / prof), "#f3ecdf"); g.addColorStop(1, "#ebe2d2");
  c.save(); c.shadowColor = "rgba(23,21,28,.30)"; c.shadowBlur = 46 * sc; c.shadowOffsetX = 12 * sc; c.shadowOffsetY = 18 * sc;
  via(lembo); c.fillStyle = g; c.fill(); c.restore();
  c.save(); via(lembo); c.lineWidth = 4; c.lineJoin = "round"; c.strokeStyle = "rgba(23,21,28,.7)"; c.stroke(); c.restore();
}
// La scena i al suo secondo tl, con la matita sopra le scritte che sta scrivendo
function disegnaScena(c, reel, tm, i, tl, o, col) {
  const s = reel.scene[i];
  PENNE = [];
  (TIPI[s.tipo] || TIPI.testo).disegna(c, s, tl, tm.scene[i].m, { tinta: COLORI[o.colore] ? o.colore : "lilla", col, prima: i === 0, ultima: i === tm.scene.length - 1 });
  PENNE.forEach(([x, y, tinta, a]) => penna(c, x, y, tinta, a));
  PENNE = [];
}
let _foglio = null;
// Disegna il reel al secondo t. Restituisce la scena, se un testo non entra e la firma del fotogramma.
function disegnaReel(canvas, reel, t, o = {}, scala = 1, opz = {}) {
  const c = tela(canvas, scala), col = COLORI[o.colore] || COLORI.lilla, tm = tempi(reel);
  FIRMA = []; TAGLIATO = false;
  // il fondo della pagina: la carta, oppure il colore del post come nel carosello (chiaro: le slide; pieno: la copertina)
  const fondo = reel.fondo === "pieno" ? col[0] : reel.fondo === "chiaro" ? col[1] : undefined;
  const xT = (reel.scene || []).some(x => x.animazione === "counterselection" || suMisura(x.animazione)) ? CSG.x : X;      // la testata a filo del riquadro più largo
  carta(c, fondo);
  testata(c, o, col, 286, xT);
  const i = scenaA(reel, t), q = tm.scene[i];
  if (q) {
    const tl = clamp(t - q.inizio, 0, q.d), m = q.m, esce = L(tl, q.d - m.uscita, m.uscita);
    if (reel.pagina && i < tm.scene.length - 1) {
      // tra una scena e l'altra il foglio gira: sotto c'è già la pagina che viene (carta e testata), sopra il foglio
      // di questa scena, ridisegnato a parte e poi piegato
      if (esce <= 0) disegnaScena(c, reel, tm, i, tl, o, col);
      else {
        _foglio = _foglio || document.createElement("canvas");
        const cf = tela(_foglio, scala);
        carta(cf, fondo); testata(cf, o, col, 286, xT); disegnaScena(cf, reel, tm, i, tl, o, col);
        giraPagina(c, _foglio, esce);
      }
    } else if (esce <= 0) disegnaScena(c, reel, tm, i, tl, o, col);
    else {
      // la scena che esce si disegna a parte e sfuma tutta insieme: sfumando un tratto alla volta, dove due forme si
      // coprono (in una vignetta: il braccio davanti al busto) si vedrebbe quella sotto
      const u = 1 - dolce(esce);
      _foglio = _foglio || document.createElement("canvas");
      const cf = tela(_foglio, scala);
      cf.save(); cf.setTransform(1, 0, 0, 1, 0, 0); cf.clearRect(0, 0, _foglio.width, _foglio.height); cf.restore();
      disegnaScena(cf, reel, tm, i, tl, o, col);
      c.save(); c.globalAlpha = u; c.translate(0, -(1 - u) * 16); c.drawImage(_foglio, 0, 0, W, H); c.restore();
    }
  }
  if (opz.zone) zone(c, "reel");
  return { scena: i, tagliato: TAGLIATO, firma: i + ":" + FIRMA.join(",") };
}
// Per ogni scena: quanto dura e se il testo non entra (misurata a scena ferma, con tutto in vista)
let _prova = null;
function controlla(reel, o = {}) {
  _prova = _prova || document.createElement("canvas");
  return tempi(reel).scene.map(q => {
    const r = disegnaReel(_prova, reel, q.inizio + Math.max(0, q.d - q.m.uscita - .02), o, .25);
    return { inizio: q.inizio, d: q.d, tagliato: r.tagliato };
  });
}

// I suoni del reel, in ordine: [{ s: famiglia, t: secondo, d: durata (i suoni continui), g: volume, p: lato, v: variante }].
// Ogni scena viene disegnata una volta «per l'ascolto», con tutto in vista: i gesti dichiarano il loro suono.
let _suoni = { k: null, v: null };
function suoni(reel, o = {}) {
  const tm = tempi(reel);
  if (_suoni.k === tm.k) return _suoni.v;
  _prova = _prova || document.createElement("canvas");
  const out = [];
  tm.scene.forEach((q, i) => {
    REG = new Map();
    try { disegnaReel(_prova, reel, q.inizio + Math.max(0, q.d - q.m.uscita - .02), o, .25); }
    finally { const reg = REG; REG = null; reg.forEach(v => out.push({ ...v, t: Math.max(0, v.t + q.inizio) })); }
    if (reel.pagina && i < tm.scene.length - 1) out.push({ s: "pagina", t: Math.max(0, q.inizio + q.d - q.m.uscita - ANTICIPO_PAGINA), g: 1, p: 0, v: i });
  });
  out.sort((a, b) => a.t - b.t);
  _suoni = { k: tm.k, v: out };
  return out;
}

// ---------------------------------------------------------------- le storie (ferme)
const _copertine = new Map();
function copertinaDi(p) {
  const k = JSON.stringify([p.id, p.gancio, p.sottotitolo, p.colore, p.layout, p.simbolo, p.rubrica_nome, p.numero, p.chiusura_scura, p.foto || null,
    p.disegno || "", !!p.fondo_pieno, p.etichetta_copertina || ""]);
  if (!_copertine.has(k)) {
    if (_copertine.size > 12) _copertine.clear();
    const cv = document.createElement("canvas");
    const r = C.disegna(cv, p, { tipo: "copertina" }, 1, C.elencoSlide(p).length, 1);
    if (r && r.in_arrivo) return cv;       // la foto della copertina sta ancora arrivando: questa non si tiene da parte
    _copertine.set(k, cv);
  }
  return _copertine.get(k);
}
const Y_STORIA = 300, FONDO_STORIA = H - ZONE.storia.basso;
let SENZA_VIGNETTA = false;                 // la storia «Vignetta» di un post che non ha (più) una vignetta in copertina
const STORIE = {
  // La vignetta della copertina in grande: sopra il titolo, sotto una riga (un annuncio, o la domanda di un richiamo).
  // Il disegno è quello del carosello (Carosello.vignettaDi): se il post non ne ha una resta il testo, e la pagina lo dice.
  vignetta(c, s, o) {
    carta(c);
    pillola(c, (s.etichetta || "Nuovo sul profilo").toUpperCase(), X, Y_STORIA, { fondo: o.col[1], px: 32 });
    const larg = W - 2 * X, q = o.post ? C.vignettaDi(c, o.post, 0, 0, larg, 640, true) : null;
    if (!q) SENZA_VIGNETTA = true;
    pila(k => {
      const alt = q ? q.h * Math.min(1, k / .84) : 0;   // se il testo è lungo si stringono le scritte; il disegno solo dopo, e di poco
      return [
        s.titolo && T(c, s.titolo, { max: 100 * k, min: 44, righe: 3 }, { tinta: o.tinta }),
        q && { alt, prima: 70, dis: y => C.vignettaDi(c, o.post, X, y, larg, alt) },
        s.testo && T(c, s.testo, corpo(56 * k), { tinta: o.tinta }, 70),
        s.nota && T(c, s.nota, corpo(44 * k, { colore: GRIGIO }), {}, 28),
      ];
    }, { y0: 440, y1: FONDO_STORIA, centro: true });
  },
  // La copertina vera del carosello, appuntata sulla carta con due pezzi di nastro
  nuovo(c, s, o) {
    carta(c);
    pillola(c, (s.etichetta || "Nuovo sul profilo").toUpperCase(), X, Y_STORIA, { fondo: o.col[1], px: 32 });
    const w = 700, h = w * C.H / C.W, x = (W - w) / 2, y = 452;
    c.save(); c.translate(W / 2, y + h / 2); c.rotate(-1.6 * Math.PI / 180); c.translate(-W / 2, -(y + h / 2));
    c.fillStyle = "rgba(23,21,28,.10)"; c.fillRect(x + 12, y + 14, w, h);
    if (o.post) c.drawImage(copertinaDi(o.post), x, y, w, h); else { c.fillStyle = "#fff"; c.fillRect(x, y, w, h); }
    rett(c, x, y, w, h, { bordo: 5, amp: 3, chiave: "cop" });
    const nastro = (cx, cy, g) => {
      c.save(); c.translate(cx, cy); c.rotate(g * Math.PI / 180);
      c.globalAlpha = .88; c.fillStyle = matita(c, o.tinta); c.fillRect(-100, -27, 200, 54);
      c.globalAlpha = 1; c.lineWidth = 2.5; c.strokeStyle = "rgba(23,21,28,.55)";
      traccia(c, mossa([[-100, -27], [100, -27], [100, 27], [-100, 27]], { chiuso: true, amp: 2, chiave: "nastro" + g })); c.stroke();
      c.restore();
    };
    nastro(x + 40, y + 6, -30); nastro(x + w - 40, y + 6, 28);
    c.restore();
    const y0 = y + h + 70;
    pila(k => [
      s.testo && T(c, s.testo, { max: 64 * k, min: 36, righe: 2 }, { tinta: o.tinta }),
      s.nota && T(c, s.nota, corpo(44 * k, { colore: GRIGIO }), {}, 26),
    ], { y0, y1: FONDO_STORIA, centro: false });
  },
  // «Richiamo»: una domanda sul post di qualche giorno prima; la risposta è la storia dopo
  domanda(c, s, o) {
    carta(c);
    pillola(c, (s.etichetta || "Richiamo").toUpperCase(), X, Y_STORIA, { fondo: o.col[1], px: 32 });
    icona(c, "domanda", ICX, 470, 56, 1);
    const fondo = s.rimando ? 1470 : FONDO_STORIA;
    pila(k => [
      s.premessa && T(c, s.premessa, { px: 78 * k, larg: LG, inter: 1.1, dopoPar: .4 }, {}),
      T(c, s.domanda || "", { px: 104 * k, larg: LG, inter: 1.1, dopoPar: .08 }, { tinta: o.tinta }, 90),
    ], { y0: 580, y1: fondo, centro: false });
    if (s.rimando) {
      freccia(c, X, 1548, X + 110, 1548, { spessore: 6, chiave: "avanti" });
      testo(c, s.rimando, X + 140, 1516, corpo(50, { colore: GRIGIO, larg: 700 }));
    }
  },
  risposta(c, s, o) {
    carta(c);
    pillola(c, (s.etichetta || "Richiamo").toUpperCase(), X, Y_STORIA, { fondo: o.col[1], px: 32 });
    icona(c, s.simbolo || "vero", ICX, 470, 56, 1);
    pila(k => [
      T(c, s.titolo || "", { max: 100 * k, righe: 3 }, { tinta: o.tinta }),
      ...(s.voci || []).slice(0, 3).map((v, i) => {
        const b = componi(c, v.testo || "", corpo(58 * k));
        return { alt: (v.etichetta ? 66 * k : 0) + b.alt, prima: i ? 64 : 90, dis: y => {
          if (v.etichetta) occhiello(c, v.etichetta, X, y, { tinta: o.tinta, px: 34 * k });
          scrivi(c, b, X, y + (v.etichetta ? 66 * k : 0), { colore: TESTO, tinta: o.tinta });
        } };
      }),
      s.nota && T(c, s.nota, corpo(44 * k, { colore: GRIGIO }), {}, 84),
    ], { y0: 580, y1: FONDO_STORIA, centro: false });
  },
  // Una nota a margine su un passo che si sta leggendo
  postilla(c, s, o) {
    carta(c);
    pillola(c, (s.etichetta || "Postilla · dalle letture").toUpperCase(), X, Y_STORIA, { fondo: o.col[1], px: 32 });
    pila(k => {
      const b = componi(c, s.citazione || "", { px: 62 * k, peso: 600, fam: F_TIT, larg: 790, inter: 1.24 });
      const bf = s.fonte ? componi(c, s.fonte, corpo(36 * k, { colore: GRIGIO, larg: 770 })) : null;
      const altCit = b.alt + (bf ? 34 + bf.alt : 0) + 30;
      const bn = componi(c, s.nota || "", { px: 68 * k, peso: 800, larg: 760, bilancia: true, inter: 1.12 });
      const bfi = s.firma ? componi(c, s.firma, corpo(40 * k, { colore: GRIGIO, larg: 760 })) : null;
      return [
        { alt: altCit, dis: y => {
          c.fillStyle = matita(c, o.tinta, false); c.fillRect(X, y - 14, 26, altCit + 14);
          linea(c, [[X + 26, y - 14], [X + 26, y + altCit]], { spessore: 4, chiave: "margine" });
          scrivi(c, b, X + 76, y, { tinta: o.tinta });
          if (bf) scrivi(c, bf, X + 76, y + b.alt + 34, { colore: GRIGIO });
        } },
        s.nota && { alt: bn.alt + (bfi ? 30 + bfi.alt : 0), prima: 110, dis: y => {
          asterisco(c, X + 34, y + 44 * k, 34 * k, o.tinta);
          scrivi(c, bn, X + 104, y, { tinta: o.tinta });
          if (bfi) scrivi(c, bfi, X + 104, y + bn.alt + 30, { colore: GRIGIO });
        } },
      ];
    }, { y0: 470, y1: FONDO_STORIA, centro: false });
  },
  // Fronte o retro di una scheda del glossario
  scheda(c, s, o) {
    const r = gen(4242), retro = s.lato === "retro";
    c.fillStyle = "#f4ecdc"; c.fillRect(0, 0, W, H);
    c.fillStyle = "rgba(90,60,20,.05)"; for (let i = 0; i < 1000; i++) c.fillRect(r() * W, r() * H, 2, 2);
    pillola(c, (s.etichetta || "Schede del glossario").toUpperCase(), X, Y_STORIA, { fondo: "#fffefa", px: 32 });
    const x = 70, y = 560, w = W - 140, h = 700;
    c.save(); c.translate(W / 2, y + h / 2); c.rotate((retro ? .7 : -.9) * Math.PI / 180); c.translate(-W / 2, -(y + h / 2));
    rett(c, x, y, w, h, { fondo: "#fffefa", bordo: 5, chiave: "scheda" + retro });
    c.fillStyle = "#e8505b"; c.fillRect(x + 4, y + 96, w - 8, 4);
    c.fillStyle = "rgba(143,195,251,.55)"; for (let yy = y + 96 + 66; yy < y + h - 30; yy += 62) c.fillRect(x + 4, yy, w - 8, 2);
    c.beginPath(); c.arc(x + w - 62, y + 50, 19, 0, 7); c.fillStyle = matita(c, o.tinta); c.fill(); c.lineWidth = 4; c.strokeStyle = INK; c.stroke();
    scritta(c, retro ? "RETRO" : "FRONTE", x + 44, y + 66, { px: 30, centro: false, colore: GRIGIO });
    if (!retro) {
      const b = adatta(c, s.termine ? `[[${nudo(s.termine)}]]` : "", { max: 132, min: 56, larg: w - 120, righe: 2 });
      scrivi(c, b, x + 60, y + 330 - b.alt / 2, { tinta: o.tinta, centro: true });
      if (s.domanda) scritta(c, s.domanda, W / 2, y + 540, { px: 46, peso: 500, fam: F_TXT, colore: GRIGIO });
    } else {
      pila(k => [
        T(c, s.definizione || "", { px: 64 * k, peso: 800, larg: w - 112, inter: 1.16, x: x + 56 }, { tinta: o.tinta }),
        s.esempio && T(c, s.esempio, { ...corpo(48 * k, { larg: w - 112 }), x: x + 56 }, {}, 44),
      ], { y0: y + 150, y1: y + h - 40, centro: false });
    }
    c.restore();
    if (s.nota) {
      if (!retro) { freccia(c, X, 1420, X + 110, 1420, { spessore: 6, chiave: "retro" }); testo(c, s.nota, X + 140, 1388, corpo(50, { colore: GRIGIO, larg: 700 })); }
      else testo(c, s.nota, X, 1380, corpo(46, { colore: GRIGIO }));
    }
  },
};
function disegnaStoria(canvas, s, o = {}, scala = 1, opz = {}) {
  const c = tela(canvas, scala), nome = COLORI[s.colore] ? s.colore : COLORI[o.colore] ? o.colore : "lilla";
  FIRMA = []; TAGLIATO = false; SENZA_VIGNETTA = false;
  (STORIE[s.formato] || STORIE.domanda)(c, s, { ...o, tinta: nome, col: COLORI[nome] });
  if (opz.zone) zone(c, "storia");
  return { tagliato: TAGLIATO, senza_vignetta: SENZA_VIGNETTA };
}

// ---------------------------------------------------------------- immagini
let _piena = null;
const piena = () => (_piena = _piena || document.createElement("canvas"));
const blob = (cv, tipo, q) => new Promise(ok => cv.toBlob(ok, tipo, q));
async function fotogramma(reel, t, o, tipo = "image/jpeg", q = .92) {
  const r = disegnaReel(piena(), reel, t, o, 1);
  return { ...r, blob: await blob(piena(), tipo, q) };
}
async function immagineStoria(s, o, tipo = "image/png", q = .92) {
  const cv = document.createElement("canvas");
  disegnaStoria(cv, s, o, 1);
  return blob(cv, tipo, q);
}
// Gli attrezzi del disegno, per chi disegna altro con la stessa matita (parlato.js: le grafiche sopra il video girato).
// «azzera» svuota la firma del fotogramma, che qui dentro si riempie a ogni disegno.
window.VerticaleAttrezzi = { clamp, ease, dolce, mossa, tondo, linea, rett, freccia, carta, componi, scrivi, adatta, scritta,
  grafico, datiGrafico, tempiGrafico, tela, zone, INK, TESTO, GRIGIO, azzera: () => { FIRMA = []; TAGLIATO = false; } };

const pronto = C.pronto;
return { W, H, ZONE, CPS, SCRITTURE, numero, suMisura: nome => !!suMisura(nome), A: ATTREZZI, tempi, durata, scenaA, disegnaReel, disegnaStoria, controlla, suoni, fotogramma, immagineStoria, piena, nudo, leggi, regia, pronto };
})();
