// Il disegno dei caroselli per Instagram (1080×1350, la grafica di Postilla), usato dalla settimana, dalle bozze
// e dal banco del post. L'anteprima è disegnata con lo stesso codice delle immagini finali.
window.Carosello = (() => {
const D = { get profilo() { return (window.DIVULGA || {}).profilo || ""; } };
const W = 1080, H = 1350;
const INK = "#17151c";
const COLORI = {
  lilla: ["#cdbcff", "#efe9ff"], menta: ["#a6e8c8", "#e3f8ee"], pesca: ["#ffc9a6", "#fff0e5"],
  limone: ["#ffe57f", "#fff8d9"], cielo: ["#a9d4ff", "#e6f2ff"], rosa: ["#ffb3c8", "#ffe8ee"],
};
// Il «riempimento a matita»: tratteggio obliquo di un pastello un po' più carico, su fondo tenue o trasparente
const MATITA = { lilla: "#b9a6f5", menta: "#7fd6ad", pesca: "#ffb98c", limone: "#f2cd45", cielo: "#8fc3fb", rosa: "#ff9db8" };
const nomeColore = hex => Object.keys(COLORI).find(k => COLORI[k][0] === hex || COLORI[k][1] === hex) || "lilla";
const _matite = {};
function matita(c, nome, conFondo = true) {
  const k = nome + conFondo;
  if (!_matite[k]) {
    const t = document.createElement("canvas"); t.width = t.height = 18;
    const x = t.getContext("2d");
    if (conFondo) { x.fillStyle = COLORI[nome][1]; x.fillRect(0, 0, 18, 18); }
    x.strokeStyle = MATITA[nome]; x.lineWidth = conFondo ? 4.5 : 6; x.lineCap = "round";
    x.beginPath(); x.moveTo(-2, 5); x.lineTo(20, 5); x.stroke();
    _matite[k] = t;
  }
  const pat = c.createPattern(_matite[k], "repeat");
  try { pat.setTransform(new DOMMatrix().rotate(-35)); } catch (e) { /* vecchi browser: tratteggio dritto */ }
  return pat;
}
const F_TIT = 'Bricolage, "Helvetica Neue", Arial, sans-serif';
const F_TXT = '-apple-system, "SF Pro Text", system-ui, "Helvetica Neue", Arial, sans-serif';

// ---------------------------------------------------------------- disegno
function tracciato(c, x, y, w, h, r) {
  c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}
function scatola(c, x, y, w, h, { fondo = "#fff", r = 36, ombra = 14, bordo = 6 } = {}) {
  if (ombra) { tracciato(c, x + ombra, y + ombra, w, h, r); c.fillStyle = INK; c.fill(); }
  tracciato(c, x, y, w, h, r); c.fillStyle = fondo; c.fill();
  if (bordo) { c.lineWidth = bordo; c.strokeStyle = INK; c.stroke(); }
}
function font(c, peso, px, fam) { c.font = `${peso} ${px}px ${fam}`; }
function righe(c, testo, larg) {
  const out = [];
  for (const par of String(testo || "").split(/\n+/)) {
    let riga = "";
    for (const parola of par.split(/\s+/).filter(Boolean)) {
      const prova = riga ? riga + " " + parola : parola;
      if (riga && c.measureText(prova).width > larg) {
        // niente parole brevi («i», «a», «di») sole a fine riga: vanno a capo con la parola dopo
        const m = riga.match(/^(.*\S)\s+(\S{1,2})$/);
        if (m) { out.push(m[1]); riga = m[2] + " " + parola; } else { out.push(riga); riga = parola; }
      } else riga = prova;
    }
    if (riga) out.push(riga);
  }
  return out;
}
// Il carattere più grande con cui il testo sta nel riquadro
function adatta(c, testo, { peso, fam, max, min, larg, alt, interlinea }) {
  for (let px = max; px >= min; px -= 2) {
    font(c, peso, px, fam);
    const r = righe(c, testo, larg);
    if (r.length * px * interlinea <= alt && r.every(t => c.measureText(t).width <= larg)) return { px, r, peso, fam };
  }
  font(c, peso, min, fam);
  const r = righe(c, testo, larg), quante = Math.max(1, Math.floor(alt / (min * interlinea)));
  if (r.length > quante) { r.length = quante; r[quante - 1] = r[quante - 1].replace(/\s*\S*$/, "") + "…"; }
  return { px: min, r, peso, fam };
}
function scrivi(c, blocco, x, y, interlinea, colore = INK) {
  if (blocco.fam) font(c, blocco.peso, blocco.px, blocco.fam);
  c.fillStyle = colore; c.textBaseline = "top";
  blocco.r.forEach((t, i) => c.fillText(t, x, y + i * blocco.px * interlinea));
  return y + blocco.r.length * blocco.px * interlinea;
}
function pillola(c, testo, x, y, { fondo = "#fff", colore = INK, px = 30, peso = 700, fam = F_TIT, destra = false, maxLarg = 900 } = {}) {
  font(c, peso, px, fam);
  let t = testo;
  while (c.measureText(t).width > maxLarg - 2 * px && t.length > 4) t = t.slice(0, -2).trimEnd() + "…";
  const w = c.measureText(t).width + px * 1.6, h = px * 1.9;
  if (destra) x -= w;
  if (MOSSO) rettMosso(c, x, y, w, h, { fondo, bordo: 4, amp: 2.4 });
  else scatola(c, x, y, w, h, { fondo, r: h / 2, ombra: 6, bordo: 5 });
  c.fillStyle = colore; c.textBaseline = "middle"; c.fillText(t, x + px * 0.8, y + h / 2 + 1);
  return { w, h };
}
function piede(c, p, n, tot, colore = INK) {
  font(c, 700, 30, F_TIT); c.fillStyle = colore; c.textBaseline = "alphabetic";
  if (D.profilo) c.fillText("@" + D.profilo, layout(p) === "margini" ? 270 : 80, H - 70);    // niente numero di pagina: Instagram mostra già i pallini
}
function testa(c, p) {
  if (!D.profilo) return;
  font(c, 700, 30, F_TIT); c.fillStyle = INK; c.textBaseline = "alphabetic";
  const t = "@" + D.profilo; c.fillText(t, W - 80 - c.measureText(t).width, 112);
}
// La rubrica con il suo numero: «GLOSSARIO ABA · N°3»
function rubrica(p) {
  return ((p.rubrica_nome || "Dalla letteratura") + (p.numero ? ` · N°${p.numero}` : "")).toUpperCase();
}
// In copertina la rubrica sta accanto al profilo: se non c'entra (serie dal nome lungo) si rimpicciolisce
function rubricaInCopertina(c, p, x, y, opz) {
  let spazio = W - 80 - x;
  if (D.profilo) { font(c, 700, 30, F_TIT); spazio -= c.measureText("@" + D.profilo).width + 36; }
  const t = rubrica(p);
  let px = opz.px || 28;
  for (; px > 19; px--) { font(c, 700, px, F_TIT); if (c.measureText(t).width + px * 1.6 <= spazio) break; }
  return pillola(c, t, x, y, { ...opz, px, maxLarg: spazio });
}
const LAYOUT = ["riquadro", "quaderno", "poster", "matita", "quadretti", "margini", "grafico"];
// «postit» e «scheda» non ci sono più (ad Andrea il post-it non piaceva, 20/12): diventano «matita»
function layout(p) { const l = { postit: "matita", scheda: "matita" }[p.layout] || p.layout; return LAYOUT.includes(l) ? l : "riquadro"; }

// Sfondo della pagina secondo l'impaginazione
function sfondo(c, p, col, copertina = false, { passo = 64, inizio = 230 } = {}) {
  const l = layout(p);
  if (l === "quaderno") {
    c.fillStyle = "#fffdf6"; c.fillRect(0, 0, W, H);
    c.fillStyle = matita(c, nomeColore(col[0])); c.fillRect(0, 0, 36, H);
    c.lineWidth = 3; c.strokeStyle = col[0];
    let y0 = inizio; while (y0 - passo > 150) y0 -= passo;
    for (let y = y0; y < H - 110; y += passo) { c.beginPath(); c.moveTo(36, y); c.lineTo(W, y); c.stroke(); }
    c.lineWidth = 4; c.strokeStyle = INK; c.beginPath(); c.moveTo(36, 0); c.lineTo(36, H); c.stroke();
  } else if (l === "poster") {
    c.fillStyle = col[0]; c.fillRect(0, 0, W, H);
    c.fillStyle = INK; c.fillRect(0, H - 24, W, 24);
  } else if (l === "matita") {
    carta(c);
  } else if (l === "quadretti") {
    quadretti(c, col);
  } else if (l === "margini") {
    carta(c); margine(c, col);
  } else if (l === "grafico") {
    carta(c); if (!copertina) asse(c, p);
  } else {
    c.fillStyle = copertina ? col[0] : col[1]; c.fillRect(0, 0, W, H);
  }
}
// Evidenziatore sotto ogni riga (o solo sotto l'ultima)
function evidenzia(c, blocco, x, y, interlinea, colore, tutte) {
  font(c, 800, blocco.px, F_TIT); c.fillStyle = matita(c, nomeColore(colore), false);
  blocco.r.forEach((t, i) => {
    if (!tutte && i < blocco.r.length - 1) return;
    tracciato(c, x - 14, y + i * blocco.px * interlinea + blocco.px * .42, c.measureText(t).width + 30, blocco.px * .62, 10); c.fill();
  });
}

function copertina(c, p, col, tot) {
  const l = layout(p);
  sfondo(c, p, col, true);
  const evid = p.colore === "limone" ? COLORI.rosa[0] : COLORI.limone[0];
  const fonte = p.tipo === "gruppo" ? [(p.articoli || []).length ? `${p.articoli.length} studi` : "", p.articolo.anno].filter(Boolean).join(" · ")
    : [p.articolo.rivista, p.articolo.anno].filter(Boolean).join(" · ");
  const basso = () => {
    if (fonte) pillola(c, fonte, l === "margini" ? 270 : 80, H - 150, { px: 26, peso: 600, fam: F_TXT, maxLarg: 640 });
    pillola(c, "→", W - 80, H - 150, { px: 28, fondo: INK, colore: "#fff", destra: true });
  };

  if (l === "poster") {
    rubricaInCopertina(c, p, 80, 70, { px: 28, fondo: INK, colore: "#fff" });
    testa(c, p);
    const s = p.sottotitolo ? adatta(c, p.sottotitolo, { peso: 600, fam: F_TXT, max: 40, min: 30, larg: W - 160, alt: 200, interlinea: 1.3 }) : null;
    const hs = s ? s.r.length * s.px * 1.3 + 60 : 0;
    const g = adatta(c, p.gancio, { peso: 800, fam: F_TIT, max: 150, min: 76, larg: W - 160, alt: 760 - hs, interlinea: 1.0 });
    const hg = g.r.length * g.px;
    let y = H - 210 - hs - hg;
    y = scrivi(c, g, 80, y, 1.0);
    c.fillStyle = INK; c.fillRect(80, y + 18, 200, 14);
    if (s) scrivi(c, s, 80, y + 60, 1.3);
    basso();
    return;
  }
  if (A_MANO.includes(l)) {
    const x0 = l === "margini" ? 270 : l === "grafico" ? 150 : 90;
    rubricaInCopertina(c, p, x0, 70, { px: 26, fondo: l === "quadretti" ? "#fff" : col[1] });
    testa(c, p);
    if (l === "grafico") {          // dietro il titolo, un andamento a fasi stilizzato
      const yb = H - 300;
      linea(c, [[110, 220], [110, yb], [W - 70, yb]], 7);
      const pts = [[170, yb - 50], [250, yb - 66], [330, yb - 46], [410, yb - 60], [560, yb - 120], [660, yb - 170], [760, yb - 205], [860, yb - 228], [960, yb - 240]];
      tratteggio(c, 485, yb - 290, 485, yb);
      linea(c, pts.slice(0, 4), 6); linea(c, pts.slice(4), 6);
      pts.forEach(([xx, yy]) => punto(c, xx, yy, matita(c, nomeColore(col[0])), 15));
    }
    if (l === "margini") asterisco(c, 112, 300, 48, col);
    const g = adatta(c, p.gancio, { peso: 800, fam: F_TIT, max: l === "margini" ? 104 : 118, min: 62, larg: W - x0 - 90,
      alt: l === "grafico" ? 330 : 600, interlinea: 1.06 });
    let y = l === "grafico" ? 220 : 250;
    if (l === "quadretti") rettMosso(c, x0 - 30, y - 34, W - x0 - 30, g.r.length * g.px * 1.06 + 68, { fondo: "#fff", bordo: 7 });
    evidenzia(c, g, x0, y, 1.06, evid, true);
    y = scrivi(c, g, x0, y, 1.06);
    if (p.sottotitolo) {
      const s = adatta(c, p.sottotitolo, { peso: 500, fam: F_TXT, max: 42, min: 30, larg: W - x0 - 90, alt: l === "grafico" ? 110 : 240, interlinea: 1.36 });
      scrivi(c, s, x0, l === "grafico" ? y + 40 : Math.min(y + 70, H - 250 - s.r.length * s.px * 1.36), 1.36, "#2b2833");
    }
    basso();
    return;
  }
  // riquadro e quaderno
  rubricaInCopertina(c, p, l === "quaderno" ? 100 : 80, 70, { px: 28, fondo: l === "quaderno" ? col[0] : "#fff" });
  testa(c, p);
  const x0 = l === "quaderno" ? 100 : 80;
  const g = adatta(c, p.gancio, { peso: 800, fam: F_TIT, max: 118, min: 66, larg: W - x0 - 80, alt: 600, interlinea: 1.06 });
  let y = 250;
  evidenzia(c, g, x0, y, 1.06, evid, l === "quaderno");
  y = scrivi(c, g, x0, y, 1.06);
  if (p.sottotitolo) {
    if (l === "quaderno") {
      const s = adatta(c, p.sottotitolo, { peso: 500, fam: F_TXT, max: 44, min: 32, larg: W - x0 - 80, alt: 260, interlinea: 1.36 });
      scrivi(c, s, x0, Math.min(y + 60, H - 240 - s.r.length * s.px * 1.36), 1.36, "#2b2833");
    } else {
      const s = adatta(c, p.sottotitolo, { peso: 600, fam: F_TXT, max: 42, min: 32, larg: W - 160 - 80, alt: 220, interlinea: 1.32 });
      const h = s.r.length * s.px * 1.32 + 72;
      const ys = Math.min(y + 56, H - 260 - h);
      scatola(c, 80, ys, W - 160, h, { r: 32 });
      scrivi(c, s, 120, ys + 36, 1.32);
    }
  }
  basso();
}

// Etichetta della rubrica in alto: l'unico numero di pagina è quello in basso a destra
function etichettaAlto(c, p, col) {
  const l = layout(p);
  if (A_MANO.includes(l)) return pillola(c, rubrica(p), l === "margini" ? 270 : l === "grafico" ? 150 : 90, 64,
    { px: 26, fondo: l === "quadretti" ? "#fff" : col[1] });
  if (l === "poster") pillola(c, rubrica(p), 80, 64, { px: 26, fondo: INK, colore: "#fff" });
  else pillola(c, rubrica(p), l === "quaderno" ? 100 : 80, 64, { px: 26, fondo: l === "riquadro" ? "#fff" : col[0] });
}

// ---------------------------------------------------------------- tratto a mano
// Linee «mosse»: ogni segmento è spezzato e spostato di poco, sempre uguale per lo stesso post (seme fisso),
// così l'anteprima e l'immagine finale coincidono. Stile «a matita» chiesto da Andrea (14/12 e 20/12).
let SEME = 1;
function caso() { SEME = (SEME * 1103515245 + 12345) & 0x7fffffff; return SEME / 0x7fffffff; }
function semina(testo) { let h = 7; for (const ch of String(testo || "")) h = (h * 31 + ch.charCodeAt(0)) & 0x7fffffff; SEME = h || 7; }
function mossa(c, punti, { chiuso = false, amp = 3.2, passo = 46 } = {}) {
  const pts = chiuso ? [...punti, punti[0]] : punti;
  c.beginPath();
  pts.forEach(([x, y], i) => {
    if (!i) { c.moveTo(x + (caso() - .5) * amp, y + (caso() - .5) * amp); return; }
    const [x0, y0] = pts[i - 1], n = Math.max(1, Math.round(Math.hypot(x - x0, y - y0) / passo));
    for (let k = 1; k <= n; k++) {
      const t = k / n, j = k === n ? .6 : 1;
      c.lineTo(x0 + (x - x0) * t + (caso() - .5) * amp * j, y0 + (y - y0) * t + (caso() - .5) * amp * j);
    }
  });
  if (chiuso) c.closePath();
}
function rettMosso(c, x, y, w, h, { fondo = null, bordo = 6, amp = 4 } = {}) {
  if (fondo) { mossa(c, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], { chiuso: true, amp }); c.fillStyle = fondo; c.fill(); }
  if (bordo) {
    c.lineWidth = bordo; c.strokeStyle = INK; c.lineJoin = "round"; c.lineCap = "round";
    mossa(c, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], { chiuso: true, amp }); c.stroke();
  }
}
function freccia(c, x0, y0, x1, y1, { spessore = 5 } = {}) {
  c.lineWidth = spessore; c.strokeStyle = INK; c.lineCap = "round"; c.lineJoin = "round";
  mossa(c, [[x0, y0], [x1, y1]], { amp: 2.4, passo: 30 }); c.stroke();
  const a = Math.atan2(y1 - y0, x1 - x0), l = 20;
  c.beginPath(); c.moveTo(x1 - l * Math.cos(a - .5), y1 - l * Math.sin(a - .5)); c.lineTo(x1, y1);
  c.lineTo(x1 - l * Math.cos(a + .5), y1 - l * Math.sin(a + .5)); c.stroke();
}
// Carta: fondo caldo con una grana leggera
function carta(c) {
  c.fillStyle = "#fffdf8"; c.fillRect(0, 0, W, H);
  c.fillStyle = "rgba(60,40,20,.045)";
  for (let i = 0; i < 900; i++) c.fillRect(caso() * W, caso() * H, 1.6 + caso() * 1.6, 1.6 + caso() * 1.6);
}
// I layout disegnati a mano (bordi mossi, niente ombre piene)
const A_MANO = ["matita", "quadretti", "margini", "grafico"];
let MOSSO = false;
// Un riquadro: col tratto mosso nei layout a mano, con l'ombra piena negli altri
function riquadro(c, x, y, w, h, { fondo = "#fff", r = 36, ombra = 14, bordo = 6 } = {}) {
  if (MOSSO) return rettMosso(c, x, y, w, h, { fondo, bordo: Math.max(4, bordo) });
  scatola(c, x, y, w, h, { fondo, r, ombra, bordo });
}

// ---------------------------------------------------------------- disegni: grafici, schemi e simboli
// I grafici sono stilizzati e dicono «Andamento illustrativo»: non sono i dati dello studio.
const GRAFICI = {
  calo: { fasi: [[7.4, 8.2, 7.6, 8.6, 8], [6.2, 4.6, 3.5, 2.4, 1.8, 1.2, 0.9]], nomi: ["Baseline", "Intervento"] },
  aumento: { fasi: [[1.2, .7, 1.5, 1, 1.3], [2.6, 3.9, 5, 6.2, 7, 7.7, 8.1]], nomi: ["Baseline", "Intervento"] },
  alternanza: { fasi: [[7.5, 8.1, 7.6], [4, 2.6, 1.8], [6.6, 7.5, 7.9], [3, 1.7, 1.1]], nomi: ["A", "B", "A", "B"] },
  burst: { fasi: [[5, 5.6, 5.1, 5.5], [8.3, 8.8, 6.8, 4.6, 2.9, 1.6, .9]], nomi: ["Baseline", "Estinzione"] },
  criterio_variabile: { fasi: [[1, 1.4, 1.1], [2.9, 3.2, 3.1], [5, 5.3, 5.1], [7.1, 7.3, 7.2]], nomi: ["BL", "C1", "C2", "C3"], criteri: [null, 3, 5, 7] },
  variabilita: { fasi: [[2, 7.6, 3.4, 8.2, 1.6, 6.4], [5.4, 4.6, 5.2, 4.9, 5.1, 4.8]], nomi: ["Prima", "Dopo"], senzaLinea: true },
  trattamenti_alternati: { speciale: true }, linee_multiple: { speciale: true }, cumulativo: { speciale: true },
  smerlo: { speciale: true }, gradiente: { speciale: true },
};
const SCHEMI = ["abc", "contingenza4", "selezione", "ciclo", "confronto", "passi", "bilancia"];
const ICONE = ["vero", "falso", "domanda", "attenzione", "idea", "fumetto", "orecchio", "occhio", "mano", "stella",
  "cronometro", "lente", "libro", "persone", "cuore", "bersaglio"];
const GRANDE = v => !!GRAFICI[v] || SCHEMI.includes(v);
const ALT_GRAFICO = 380;
const NOMI_VISIVI = { "": "Nessun disegno",
  calo: "Grafico: un comportamento cala", aumento: "Grafico: un'abilità aumenta", alternanza: "Grafico ABAB",
  linee_multiple: "Grafico: linee di base multiple", trattamenti_alternati: "Grafico: trattamenti alternati",
  burst: "Grafico: esplosione da estinzione", criterio_variabile: "Grafico: criterio variabile",
  cumulativo: "Grafico: registro cumulativo", smerlo: "Grafico: intervallo fisso (smerlo)", variabilita: "Grafico: variabilità",
  gradiente: "Grafico: gradiente di generalizzazione",
  abc: "Schema: A → B → C", contingenza4: "Schema: contingenza a quattro termini", selezione: "Schema: selezione per conseguenze",
  ciclo: "Schema: ciclo", confronto: "Schema: confronto", passi: "Schema: passi in ordine", bilancia: "Schema: bilancia",
  vero: "Simbolo: vero ✓", falso: "Simbolo: falso ✗", domanda: "Simbolo: domanda ?", attenzione: "Simbolo: attenzione !",
  idea: "Simbolo: idea", fumetto: "Simbolo: fumetto", orecchio: "Simbolo: orecchio", occhio: "Simbolo: occhio",
  mano: "Simbolo: mano", stella: "Simbolo: stella", cronometro: "Simbolo: cronometro", lente: "Simbolo: lente",
  libro: "Simbolo: libro", persone: "Simbolo: due persone", cuore: "Simbolo: cuore", bersaglio: "Simbolo: bersaglio" };

function ruota(c, cx, cy, gradi) { c.translate(cx, cy); c.rotate(gradi * Math.PI / 180); c.translate(-cx, -cy); }

function linea(c, pts, spessore = 5) {
  c.lineWidth = spessore; c.strokeStyle = INK; c.lineCap = "round"; c.lineJoin = "round";
  if (MOSSO) mossa(c, pts, { amp: 2, passo: 40 });
  else { c.beginPath(); pts.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); }
  c.stroke();
}
function punto(c, x, y, fondo, r = 11) {
  c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = fondo; c.fill(); c.lineWidth = 4; c.strokeStyle = INK; c.stroke();
}
function scritta(c, testo, x, y, { px = 24, peso = 700, centro = true, colore = INK } = {}) {
  font(c, peso, px, F_TIT); c.fillStyle = colore; c.textBaseline = "alphabetic"; c.textAlign = centro ? "center" : "left";
  c.fillText(testo, x, y); c.textAlign = "left";
}
function tratteggio(c, x0, y0, x1, y1) {
  c.setLineDash([14, 12]); c.lineWidth = 4; c.strokeStyle = INK; c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke(); c.setLineDash([]);
}
function notaIllustrativa(c, x, y, w, h) {
  font(c, 500, 21, F_TXT); c.fillStyle = "#6b6676"; c.textBaseline = "alphabetic";
  const nota = "Andamento illustrativo"; c.fillText(nota, x + w - 30 - c.measureText(nota).width, y + h - 22);
}

function grafico(c, tipo, x, y, w, h, col, fondo = "#fff") {
  const g = GRAFICI[tipo];
  riquadro(c, x, y, w, h, { fondo, r: 28, ombra: 10, bordo: 5 });
  const px = x + 64, py = y + 74, pw = w - 110, ph = h - 140;
  c.lineCap = "round"; c.lineJoin = "round";
  if (tipo === "linee_multiple") return lineeMultiple(c, x, y, w, h, col);
  linea(c, [[px, py - 14], [px, py + ph], [px + pw, py + ph]]);
  const yv = v => py + ph - v / 9 * ph;
  if (g.speciale) {
    const xs = (i, n) => px + 30 + (pw - 50) * i / (n - 1);
    if (tipo === "trattamenti_alternati") {
      const a = [3, 3.6, 3.1, 3.8, 3.3, 3.5, 3.4], b = [3.8, 5.2, 6.2, 6.9, 7.6, 7.9, 8.2];
      [[a, "#fff", "A"], [b, col[0], "B"]].forEach(([v, f, nome]) => {
        linea(c, v.map((q, i) => [xs(i, v.length), yv(q)]), 4);
        v.forEach((q, i) => punto(c, xs(i, v.length), yv(q), f, 10));
        scritta(c, nome, xs(v.length - 1, v.length) + 30, yv(v[v.length - 1]) + 8, { px: 26 });
      });
    } else if (tipo === "cumulativo" || tipo === "smerlo") {
      const pts = [];
      if (tipo === "cumulativo") {
        let v = 0; const pend = [.15, .2, .35, .7, .9, .9, .4, .1, .1, .6, .85, .9];
        pend.forEach((s, i) => { pts.push([xs(i, pend.length), yv(v)]); v += s; });
      } else {
        const giri = 4, tratti = 6;
        for (let k = 0; k < giri; k++) for (let i = 0; i <= tratti; i++) {
          const t = i / tratti, v = 1.6 * k + 1.6 * t * t * t + .2;
          pts.push([px + 20 + (pw - 40) * (k + t) / giri, yv(v)]);
        }
      }
      linea(c, pts, 6);
      if (tipo === "smerlo") for (let k = 1; k <= 4; k++) {          // il rinforzo: tacca in cima a ogni smerlo
        const xx = px + 20 + (pw - 40) * k / 4, yy = yv(1.6 * k + .2);
        linea(c, [[xx - 10, yy - 22], [xx + 10, yy - 2]], 4);
      }
      font(c, 600, 21, F_TXT); c.fillStyle = "#6b6676"; c.save(); c.translate(px - 24, py + ph / 2); c.rotate(-Math.PI / 2);
      c.textAlign = "center"; c.fillText("risposte cumulative", 0, 0); c.restore(); c.textAlign = "left";
    } else if (tipo === "gradiente") {
      const n = 9, picco = 4;
      const v = i => .7 + 7.6 * Math.exp(-((i - picco) ** 2) / 3.2);
      linea(c, Array.from({ length: n }, (_, i) => [xs(i, n), yv(v(i))]), 5);
      for (let i = 0; i < n; i++) punto(c, xs(i, n), yv(v(i)), i === picco ? col[0] : "#fff", 10);
      tratteggio(c, xs(picco, n), py - 6, xs(picco, n), py + ph);
      scritta(c, "S+", xs(picco, n), py - 22, { px: 26 });
    }
    return notaIllustrativa(c, x, y, w, h);
  }
  const n = g.fasi.reduce((t, f) => t + f.length, 0) + g.fasi.length - 1, passo = pw / (n + 1);
  let k = 1;
  g.fasi.forEach((f, j) => {
    const x0 = px + passo * k;
    scritta(c, g.nomi[j], x0 + passo * (f.length - 1) / 2, py - 24);
    if (g.criteri && g.criteri[j] != null) { c.setLineDash([6, 8]); c.lineWidth = 3; c.strokeStyle = col[0] === "#ffe57f" ? "#d9b800" : INK;
      c.beginPath(); c.moveTo(x0 - passo * .4, yv(g.criteri[j])); c.lineTo(x0 + passo * (f.length - .6), yv(g.criteri[j])); c.stroke(); c.setLineDash([]); }
    if (!g.senzaLinea) linea(c, f.map((v, i) => [x0 + passo * i, yv(v)]));
    f.forEach((v, i) => punto(c, x0 + passo * i, yv(v), col[0]));
    k += f.length;
    if (j < g.fasi.length - 1) { tratteggio(c, px + passo * k, py - 10, px + passo * k, py + ph); k += 1; }
  });
  notaIllustrativa(c, x, y, w, h);
}

function lineeMultiple(c, x, y, w, h, col) {
  const px = x + 64, pw = w - 110, top = y + 34, alt = (h - 90) / 3;
  const inizi = [3, 5, 7], n = 12, passo = (pw - 30) / n;
  let precedente = null;
  inizi.forEach((ini, r) => {
    const py = top + r * alt, ph = alt - 18, yv = v => py + ph - v / 9 * ph;
    linea(c, [[px, py], [px, py + ph], [px + pw, py + ph]], 4);
    const vals = Array.from({ length: n }, (_, i) => i < ini ? 1.4 + (i % 2) * .6 : Math.min(8, 3 + (i - ini) * 1.5));
    linea(c, vals.slice(0, ini).map((v, i) => [px + 20 + passo * i, yv(v)]), 4);
    linea(c, vals.slice(ini).map((v, i) => [px + 20 + passo * (i + ini), yv(v)]), 4);
    vals.forEach((v, i) => punto(c, px + 20 + passo * i, yv(v), i < ini ? "#fff" : col[0], 8));
    const xl = px + 20 + passo * (ini - .5);
    c.setLineDash([10, 9]); c.lineWidth = 3.5; c.strokeStyle = INK; c.beginPath();
    if (precedente) { c.moveTo(precedente, py - 18); c.lineTo(xl, py - 18); c.moveTo(xl, py - 18); } else c.moveTo(xl, py - 6);
    c.lineTo(xl, py + ph); c.stroke(); c.setLineDash([]);
    precedente = xl;
  });
  font(c, 500, 21, F_TXT); c.fillStyle = "#6b6676"; const nota = "Andamento illustrativo";
  c.fillText(nota, x + w - 30 - c.measureText(nota).width, y + h - 14);
}

// Schemi: riquadri e frecce a mano, con il riempimento a matita
function schema(c, tipo, x, y, w, h, col, fondo = "#fff") {
  riquadro(c, x, y, w, h, { fondo, r: 28, ombra: 10, bordo: 5 });
  const nome = nomeColore(col[0]), cy = y + h / 2;
  const casella = (cx, cy2, bw, bh, testo, sotto, tinta = nome) => {
    rettMosso(c, cx - bw / 2, cy2 - bh / 2, bw, bh, { fondo: matita(c, tinta), bordo: 5 });
    font(c, 800, Math.min(54, bh * .5), F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(testo, cx, cy2 + 2); c.textAlign = "left";
    if (sotto) { font(c, 600, 22, F_TXT); c.fillStyle = "#3c3846"; c.textAlign = "center"; c.textBaseline = "top"; c.fillText(sotto, cx, cy2 + bh / 2 + 14); c.textAlign = "left"; }
  };
  if (tipo === "abc") {
    const xs = [x + w * .2, x + w * .5, x + w * .8], bw = w * .19;
    ["A", "B", "C"].forEach((t, i) => casella(xs[i], cy - 20, bw, 120, t, ["Antecedente", "Comportamento", "Conseguenza"][i], ["cielo", nome, "menta"][i]));
    freccia(c, xs[0] + bw / 2 + 10, cy - 20, xs[1] - bw / 2 - 12, cy - 20); freccia(c, xs[1] + bw / 2 + 10, cy - 20, xs[2] - bw / 2 - 12, cy - 20);
  } else if (tipo === "contingenza4") {
    const xs = [x + w * .14, x + w * .38, x + w * .62, x + w * .86], bw = w * .16;
    ["MO", "SD", "R", "SR"].forEach((t, i) => casella(xs[i], cy - 20, bw, 110, t, ["motivazione", "occasione", "risposta", "conseguenza"][i], ["pesca", "cielo", nome, "menta"][i]));
    for (let i = 0; i < 3; i++) freccia(c, xs[i] + bw / 2 + 8, cy - 20, xs[i + 1] - bw / 2 - 10, cy - 20, { spessore: 4 });
  } else if (tipo === "selezione") {
    const x0 = x + 90, y0 = cy + 10, punte = [-.36, -.18, 0, .18, .36];
    punte.forEach((d, i) => {
      const x1 = x + w * .45, y1 = y0 + d * h * .85;
      linea(c, [[x0, y0], [x1, y1]], 4);
      if (i === 1 || i === 3) { linea(c, [[x1, y1], [x + w - 110, y1 - d * 40]], 5); punto(c, x + w - 100, y1 - d * 40, matita(c, nome), 16); }
      else { linea(c, [[x1 - 12, y1 - 12], [x1 + 12, y1 + 12]], 4); linea(c, [[x1 + 12, y1 - 12], [x1 - 12, y1 + 12]], 4); }
    });
    punto(c, x0, y0, "#fff", 14);
    font(c, 600, 22, F_TXT); c.fillStyle = "#3c3846"; c.textBaseline = "alphabetic";
    c.fillText("varianti", x0 - 30, y + h - 30); c.fillText("selezionate", x + w - 200, y + h - 30);
  } else if (tipo === "ciclo") {
    const r = Math.min(w, h) * .32, cx = x + w / 2;
    [0, 1, 2].forEach(i => {
      const a0 = -Math.PI / 2 + i * 2 * Math.PI / 3, a1 = a0 + 2 * Math.PI / 3;
      const pts = []; for (let t = .18; t <= .82; t += .08) { const a = a0 + (a1 - a0) * t; pts.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]); }
      linea(c, pts.slice(0, -1), 5); const [xa, ya] = pts[pts.length - 2], [xb, yb] = pts[pts.length - 1]; freccia(c, xa, ya, xb, yb);
      punto(c, cx + r * Math.cos(a0), cy + r * Math.sin(a0), matita(c, ["cielo", nome, "menta"][i]), 34);
      font(c, 800, 34, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
      c.fillText(String(i + 1), cx + r * Math.cos(a0), cy + r * Math.sin(a0) + 2); c.textAlign = "left";
    });
  } else if (tipo === "confronto") {
    const bw = w * .34, bh = h - 120;
    rettMosso(c, x + w * .1, y + 60, bw, bh, { fondo: matita(c, "cielo"), bordo: 5 });
    rettMosso(c, x + w * .56, y + 60, bw, bh, { fondo: matita(c, nome), bordo: 5 });
    scritta(c, "≠", x + w * .5, cy + 24, { px: 80, peso: 800 });
    [0, 1, 2].forEach(i => { linea(c, [[x + w * .14, y + 110 + i * 60], [x + w * .1 + bw - 40, y + 110 + i * 60]], 4); linea(c, [[x + w * .6, y + 110 + i * 60], [x + w * .56 + bw - 40, y + 110 + i * 60]], 4); });
  } else if (tipo === "passi") {
    const sw = (w - 160) / 3, sh = (h - 110) / 3;
    [0, 1, 2].forEach(i => {
      const bx = x + 80 + i * sw, by = y + h - 50 - (i + 1) * sh;
      rettMosso(c, bx, by, sw - 16, (i + 1) * sh, { fondo: matita(c, ["cielo", nome, "menta"][i]), bordo: 5 });
      font(c, 800, 52, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "top"; c.fillText(String(i + 1), bx + (sw - 16) / 2, by + 16); c.textAlign = "left";
    });
  } else if (tipo === "bilancia") {
    const cx = x + w / 2, top = y + 70, giu = y + h - 60, incl = 18;
    linea(c, [[cx, top], [cx, giu]], 6); linea(c, [[cx - 90, giu], [cx + 90, giu]], 6);
    linea(c, [[cx - w * .3, top + 30 + incl], [cx + w * .3, top + 30 - incl]], 6);
    [[-1, incl], [1, -incl]].forEach(([s, d], i) => {
      const bx = cx + s * w * .3, by = top + 30 + d;
      linea(c, [[bx, by], [bx - 60, by + 120]], 3); linea(c, [[bx, by], [bx + 60, by + 120]], 3);
      c.beginPath(); c.moveTo(bx - 80, by + 120); c.quadraticCurveTo(bx, by + 175, bx + 80, by + 120); c.closePath();
      c.fillStyle = matita(c, i ? "menta" : nome); c.fill(); c.lineWidth = 5; c.strokeStyle = INK; c.stroke();
    });
    punto(c, cx, top, INK, 10);
  }
}

function icona(c, tipo, cx, cy, r) {
  const tinta = { vero: "menta", falso: "rosa", cuore: "rosa", stella: "limone", orecchio: "pesca", fumetto: "cielo",
    occhio: "cielo", lente: "lilla", libro: "lilla", persone: "pesca", bersaglio: "rosa", mano: "pesca", cronometro: "menta" }[tipo] || "limone";
  const fondo = matita(c, tinta);
  if (!MOSSO) { c.beginPath(); c.arc(cx + 8, cy + 8, r, 0, 7); c.fillStyle = INK; c.fill(); }
  c.beginPath(); c.arc(cx, cy, r, 0, 7); c.fillStyle = fondo; c.fill(); c.lineWidth = 5; c.strokeStyle = INK; c.stroke();
  c.lineWidth = r * .14; c.lineCap = "round"; c.lineJoin = "round"; c.strokeStyle = INK; c.beginPath();
  const R = r;
  if (tipo === "vero") { c.lineWidth = r * .17; c.moveTo(cx - R * .42, cy + R * .02); c.lineTo(cx - R * .1, cy + R * .34); c.lineTo(cx + R * .44, cy - R * .3); c.stroke(); }
  else if (tipo === "falso") { c.lineWidth = r * .17; c.moveTo(cx - R * .34, cy - R * .34); c.lineTo(cx + R * .34, cy + R * .34); c.moveTo(cx + R * .34, cy - R * .34); c.lineTo(cx - R * .34, cy + R * .34); c.stroke(); }
  else if (tipo === "idea") {
    c.lineWidth = r * .11;
    c.arc(cx, cy - R * .14, R * .36, Math.PI * .78, Math.PI * .22); c.lineTo(cx + R * .16, cy + R * .3); c.lineTo(cx - R * .16, cy + R * .3); c.closePath(); c.stroke();
    c.beginPath(); c.moveTo(cx - R * .14, cy + R * .46); c.lineTo(cx + R * .14, cy + R * .46); c.stroke();
  } else if (tipo === "fumetto") {
    c.lineWidth = r * .1; c.ellipse(cx, cy - R * .08, R * .5, R * .34, 0, 0, 7); c.stroke();
    c.beginPath(); c.moveTo(cx - R * .22, cy + R * .2); c.lineTo(cx - R * .34, cy + R * .48); c.lineTo(cx - R * .02, cy + R * .25); c.stroke();
    c.beginPath(); [-.2, 0, .2].forEach(d => { c.moveTo(cx + R * d, cy - R * .08); c.arc(cx + R * d, cy - R * .08, R * .03, 0, 7); }); c.stroke();
  } else if (tipo === "orecchio") {
    c.lineWidth = r * .11; c.arc(cx, cy - R * .1, R * .34, Math.PI * 1.05, Math.PI * .35); c.quadraticCurveTo(cx - R * .02, cy + R * .3, cx - R * .1, cy + R * .48); c.stroke();
    c.beginPath(); c.arc(cx + R * .02, cy - R * .08, R * .14, Math.PI * 1.1, Math.PI * .4); c.stroke();
  } else if (tipo === "occhio") {
    c.lineWidth = r * .1; c.moveTo(cx - R * .56, cy); c.quadraticCurveTo(cx, cy - R * .56, cx + R * .56, cy); c.quadraticCurveTo(cx, cy + R * .56, cx - R * .56, cy); c.stroke();
    c.beginPath(); c.arc(cx, cy, R * .17, 0, 7); c.fillStyle = INK; c.fill();
  } else if (tipo === "mano") {
    c.lineWidth = r * .09;
    c.moveTo(cx - R * .3, cy + R * .48); c.lineTo(cx - R * .34, cy - R * .02);
    [-.26, -.09, .08, .25].forEach((d, i) => { const top = cy - R * (.5 - Math.abs(i - 1.5) * .06); c.moveTo(cx + R * d, cy); c.lineTo(cx + R * d, top); });
    c.moveTo(cx + R * .34, cy - R * .1); c.lineTo(cx + R * .44, cy + R * .06); c.lineTo(cx + R * .3, cy + R * .48);
    c.moveTo(cx - R * .34, cy); c.lineTo(cx + R * .34, cy); c.stroke();
  } else if (tipo === "stella") {
    c.lineWidth = r * .09;
    for (let i = 0; i <= 10; i++) { const a = -Math.PI / 2 + i * Math.PI / 5, rr = i % 2 ? R * .24 : R * .56; const xx = cx + rr * Math.cos(a), yy = cy + rr * Math.sin(a); i ? c.lineTo(xx, yy) : c.moveTo(xx, yy); }
    c.closePath(); c.fillStyle = "#fff"; c.fill(); c.stroke();
  } else if (tipo === "cronometro") {
    c.lineWidth = r * .1; c.arc(cx, cy + R * .06, R * .42, 0, 7); c.stroke();
    c.beginPath(); c.moveTo(cx, cy - R * .36); c.lineTo(cx, cy - R * .52); c.moveTo(cx - R * .12, cy - R * .54); c.lineTo(cx + R * .12, cy - R * .54);
    c.moveTo(cx, cy + R * .06); c.lineTo(cx + R * .2, cy - R * .14); c.stroke();
  } else if (tipo === "lente") {
    c.lineWidth = r * .11; c.arc(cx - R * .1, cy - R * .1, R * .3, 0, 7); c.stroke();
    c.beginPath(); c.lineWidth = r * .16; c.moveTo(cx + R * .12, cy + R * .12); c.lineTo(cx + R * .44, cy + R * .44); c.stroke();
  } else if (tipo === "libro") {
    c.lineWidth = r * .09;
    c.moveTo(cx, cy - R * .32); c.quadraticCurveTo(cx - R * .28, cy - R * .44, cx - R * .54, cy - R * .32); c.lineTo(cx - R * .54, cy + R * .34);
    c.quadraticCurveTo(cx - R * .28, cy + R * .22, cx, cy + R * .34); c.quadraticCurveTo(cx + R * .28, cy + R * .22, cx + R * .54, cy + R * .34);
    c.lineTo(cx + R * .54, cy - R * .32); c.quadraticCurveTo(cx + R * .28, cy - R * .44, cx, cy - R * .32); c.lineTo(cx, cy + R * .34); c.stroke();
  } else if (tipo === "persone") {
    c.lineWidth = r * .09;
    [[-.24, 1], [.26, .86]].forEach(([d, s]) => {
      const hx = cx + R * d; c.moveTo(hx + R * .14 * s, cy - R * .2); c.arc(hx, cy - R * .2, R * .14 * s, 0, 7);
      c.moveTo(hx - R * .26 * s, cy + R * .44); c.quadraticCurveTo(hx, cy - R * .12, hx + R * .26 * s, cy + R * .44);
    });
    c.stroke();
  } else if (tipo === "cuore") {
    c.lineWidth = r * .1;
    c.moveTo(cx, cy + R * .42); c.bezierCurveTo(cx - R * .7, cy - R * .02, cx - R * .3, cy - R * .62, cx, cy - R * .22);
    c.bezierCurveTo(cx + R * .3, cy - R * .62, cx + R * .7, cy - R * .02, cx, cy + R * .42); c.fillStyle = "#fff"; c.fill(); c.stroke();
  } else if (tipo === "bersaglio") {
    c.lineWidth = r * .08; [.5, .32, .14].forEach(k => { c.moveTo(cx + R * k, cy); c.arc(cx, cy, R * k, 0, 7); }); c.stroke();
    c.beginPath(); c.arc(cx, cy, R * .06, 0, 7); c.fillStyle = INK; c.fill();
  } else {
    font(c, 800, r * 1.25, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(tipo === "domanda" ? "?" : "!", cx, cy + r * .06); c.textAlign = "left";
  }
}

function visivoGrande(c, tipo, x, y, w, h, col, fondo) {
  if (SCHEMI.includes(tipo)) schema(c, tipo, x, y, w, h, col, fondo);
  else grafico(c, tipo, x, y, w, h, col, fondo);
}

// Titolo, testo e disegno di una slide in un'area (x, y, w, fino a «fondo»)
function blocchi(c, s, { w, y, fondo, maxT, minT, interT, dopoT, pesoB = 500, maxB, minB, interB }) {
  const ico = ICONE.includes(s.visivo), graf = GRANDE(s.visivo);
  const t = adatta(c, s.titolo || "", { peso: 800, fam: F_TIT, max: maxT, min: minT, larg: w - (ico ? 170 : 0), alt: 300, interlinea: interT });
  const ht = Math.max(t.r.length * t.px * interT, ico ? 130 : 0);
  const yb = y + ht + dopoT, hv = graf ? ALT_GRAFICO + 40 : 0;
  const b = adatta(c, s.testo || "", { peso: pesoB, fam: F_TXT, max: maxB, min: minB, larg: w, alt: fondo - yb - hv, interlinea: interB });
  return { t, b, ico, graf, yb, hb: b.r.length * b.px * interB, ht };
}
function disegnaBlocchi(c, s, k, x, y, w, col, { interT, interB, coloreB = "#2b2833", fondoGrafico = "#fff", evid = null, tutte = true }) {
  if (evid) evidenzia(c, k.t, x, y, interT, evid, tutte);
  scrivi(c, k.t, x, y, interT);
  if (k.ico) icona(c, s.visivo, x + w - 62, y + 58, 60);
  const fine = scrivi(c, k.b, x, k.yb, interB, coloreB);
  if (k.graf) visivoGrande(c, s.visivo, x, fine + 40, w, ALT_GRAFICO, col, fondoGrafico);
}

// ---------------------------------------------------------------- impaginazioni a mano
function asse(c, p) {      // «Asse del grafico»: la slide è il piano di un grafico a soggetto singolo
  c.lineCap = "round";
  linea(c, [[110, 168], [110, H - 200], [W - 70, H - 200]], 7);
  for (let yy = 260; yy < H - 220; yy += 110) linea(c, [[96, yy], [110, yy]], 4);
  for (let xx = 220; xx < W - 80; xx += 120) linea(c, [[xx, H - 200], [xx, H - 186]], 4);
}
let SENZA_MARGINE = false;     // le slide delle fonti usano tutta la larghezza
function margine(c, col) { // «Nota a margine»: colonna a sinistra con la banda a matita
  if (SENZA_MARGINE) return;
  c.fillStyle = matita(c, nomeColore(col[0]), false); c.fillRect(196, 0, 26, H);
  linea(c, [[222, 0], [222, H]], 4);
}
function asterisco(c, cx, cy, r, col) {
  c.lineCap = "round"; c.lineWidth = r * .26; c.strokeStyle = MATITA[nomeColore(col[0])];
  for (let i = 0; i < 3; i++) { const a = i * Math.PI / 3 + .2; c.beginPath(); c.moveTo(cx - r * Math.cos(a), cy - r * Math.sin(a)); c.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a)); c.stroke(); }
  c.lineWidth = r * .12; c.strokeStyle = INK;
  for (let i = 0; i < 3; i++) { const a = i * Math.PI / 3 + .2; mossa(c, [[cx - r * Math.cos(a), cy - r * Math.sin(a)], [cx + r * Math.cos(a), cy + r * Math.sin(a)]], { amp: 2, passo: 20 }); c.stroke(); }
}
function quadretti(c, col) {
  carta(c);
  c.lineWidth = 2; c.strokeStyle = "rgba(143,195,251,.45)";
  for (let x = 0; x <= W; x += 45) { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H); c.stroke(); }
  for (let y = 0; y <= H; y += 45) { c.beginPath(); c.moveTo(0, y); c.lineTo(W, y); c.stroke(); }
}
// Il contenuto di una slide nei layout a mano
function contenutoAMano(c, p, col, s, l) {
  const evid = p.colore === "limone" ? COLORI.rosa[0] : COLORI.limone[0];
  if (l === "quadretti") {
    const x = 90, w = W - 180;
    const k = blocchi(c, s, { w: w - 80, y: 210, fondo: H - 170, maxT: 74, minT: 48, interT: 1.08, dopoT: 90, maxB: 50, minB: 32, interB: 1.45 });
    rettMosso(c, x, 175, w, k.ht + 70, { fondo: "#fff", bordo: 6 });
    disegnaBlocchi(c, s, { ...k, yb: k.yb }, x + 40, 210, w - 80, col, { interT: 1.08, interB: 1.45, fondoGrafico: "#fff" });
    return;
  }
  if (l === "margini") {
    const x = 270, w = W - 350;
    const k = blocchi(c, s, { w, y: 190, fondo: H - 170, maxT: 74, minT: 46, interT: 1.08, dopoT: 70, maxB: 48, minB: 30, interB: 1.5 });
    asterisco(c, 112, 190 + 46, 40, col);
    disegnaBlocchi(c, s, k, x, 190, w, col, { interT: 1.08, interB: 1.5, fondoGrafico: "#fffdf8" });
    linea(c, [[x, 190 + k.ht + 30], [x + 160, 190 + k.ht + 26]], 5);
    return;
  }
  if (l === "grafico") {
    const x = 170, w = W - 260;
    const k = blocchi(c, s, { w, y: 210, fondo: H - 250, maxT: 72, minT: 46, interT: 1.08, dopoT: 70, maxB: 46, minB: 30, interB: 1.45 });
    disegnaBlocchi(c, s, k, x, 210, w, col, { interT: 1.08, interB: 1.45, evid, tutte: false, fondoGrafico: "#fffdf8" });
    return;
  }
  // matita
  const x = 90, w = W - 180;
  const k = blocchi(c, s, { w, y: 200, fondo: H - 170, maxT: 80, minT: 50, interT: 1.08, dopoT: 80, maxB: 50, minB: 32, interB: 1.48 });
  disegnaBlocchi(c, s, k, x, 200, w, col, { interT: 1.08, interB: 1.48, evid, tutte: true, fondoGrafico: "#fffdf8" });
  c.strokeStyle = MATITA[nomeColore(col[0])]; c.lineWidth = 7; c.lineCap = "round";
  mossa(c, [[x, 200 + k.ht + 34], [x + 220, 200 + k.ht + 30]], { amp: 3, passo: 30 }); c.stroke();
}

function contenuto(c, p, col, s, n, tot) {
  const l = layout(p);
  if (l === "quaderno") {
    // il testo poggia sulle righe del quaderno
    const x = 100, w = W - 180;
    const k = blocchi(c, s, { w, y: 200, fondo: H - 170, maxT: 80, minT: 52, interT: 1.1, dopoT: 50, maxB: 50, minB: 32, interB: 1.5 });
    sfondo(c, p, col, false, { passo: k.b.px * 1.5, inizio: k.yb + k.b.px * 1.2 });
    etichettaAlto(c, p, col);
    disegnaBlocchi(c, s, k, x, 200, w, col, { interT: 1.1, interB: 1.5, evid: col[0] });
    return piede(c, p, n, tot);
  }
  sfondo(c, p, col);
  etichettaAlto(c, p, col);
  if (l === "poster") {
    const x = 80, w = W - 160;
    const k = blocchi(c, s, { w, y: 190, fondo: H - 170, maxT: 104, minT: 60, interT: 1.02, dopoT: 90, maxB: 52, minB: 32, interB: 1.4 });
    disegnaBlocchi(c, s, k, x, 190, w, col, { interT: 1.02, interB: 1.4, coloreB: INK });
    c.fillStyle = INK; c.fillRect(x, 190 + k.ht + 34, 200, 14);
  } else if (A_MANO.includes(l)) {
    contenutoAMano(c, p, col, s, l);
  } else {
    const x = 80, y = 170, w = W - 160, h = H - 170 - 150, pad = 70;
    scatola(c, x, y, w, h, { r: 40, ombra: 16 });
    const k = blocchi(c, s, { w: w - 2 * pad, y: y + pad, fondo: y + h - pad, maxT: 76, minT: 50, interT: 1.08, dopoT: 86, maxB: 56, minB: 32, interB: 1.4 });
    disegnaBlocchi(c, s, k, x + pad, y + pad, w - 2 * pad, col, { interT: 1.08, interB: 1.4, fondoGrafico: col[1] });
    c.fillStyle = col[0]; tracciato(c, x + pad, y + pad + k.ht + 26, 150, 16, 8); c.fill(); c.lineWidth = 4; c.strokeStyle = INK; c.stroke();
  }
  piede(c, p, n, tot);
}

// La slide «In pratica». Su fondo scuro solo se il carosello lo chiede (chiusura_scura): prima era sempre scura
// nel layout Poster, e Andrea non capiva perché (20/12). Senza la scelta salvata vale la vecchia regola.
function scura(p) { return typeof p.chiusura_scura === "boolean" ? p.chiusura_scura : layout(p) === "poster"; }
function pratica(c, p, col, n, tot) {
  const l = layout(p);
  if (!scura(p) && (l === "quaderno" || A_MANO.includes(l))) return contenuto(c, p, col, { titolo: "In pratica", testo: p.in_pratica }, n, tot);
  if (scura(p)) {
    c.fillStyle = INK; c.fillRect(0, 0, W, H);
    pillola(c, "IN PRATICA", 80, 64, { px: 28, fondo: col[0] });
    const t = adatta(c, p.in_pratica || "", { peso: 800, fam: F_TIT, max: 92, min: 50, larg: W - 160, alt: 900, interlinea: 1.12 });
    scrivi(c, t, 80, Math.max(200, (H - t.r.length * t.px * 1.12) / 2), 1.12, "#fff");
    return piede(c, p, n, tot, "#fff");
  }
  c.fillStyle = col[0]; c.fillRect(0, 0, W, H);
  pillola(c, "IN PRATICA", 80, 64, { fondo: INK, colore: "#fff", px: 28 });
  const x = 80, w = W - 160, pad = 70;
  const t = adatta(c, p.in_pratica || "", { peso: 700, fam: F_TIT, max: 80, min: 46, larg: w - 2 * pad, alt: 820, interlinea: 1.18 });
  const h = t.r.length * t.px * 1.18 + 2 * pad, y = Math.max(200, (H - h) / 2 - 20);
  riquadro(c, x, y, w, h, { r: 40, ombra: 16 });
  scrivi(c, t, x + pad, y + pad, 1.18);
  piede(c, p, n, tot);
}

function citazione(a) {
  const autori = a.autori || [];
  const chi = autori.length > 3 ? autori.slice(0, 3).join(", ") + " et al." : autori.join(", ");
  return [chi, a.anno ? `(${a.anno})` : "", a.titolo, a.rivista].filter(Boolean).map(x => String(x).replace(/\.$/, "")).join(". ") + ".";
}

function breve(a) {
  const cognomi = (a.autori || []).map(x => x.trim().split(/\s+/).pop()).filter(Boolean);
  const chi = cognomi.length > 2 ? cognomi[0] + " et al." : cognomi.join(" e ");
  return [chi + (a.anno ? ` (${a.anno})` : ""), a.rivista].filter(Boolean).join(", ");
}

function fonti(c, p, col, n, tot) {
  sfondo(c, p, col);
  if (!(p.articoli || []).length) { invito(c, p, col, 300); return piede(c, p, n, tot); }
  pillola(c, "LE FONTI", 80, 64, { px: 28, fondo: layout(p) === "riquadro" ? "#fff" : col[0] });
  const x = 80, w = W - 160, pad = 56, arts = p.articoli || [];
  const altInvito = D.profilo ? 250 : 170, alt = H - 200 - 150 - altInvito - 60 - 2 * pad;
  // stesso corpo per tutte le voci: il più grande con cui stanno tutte
  let px = 34, blocchi;
  for (; px >= 22; px -= 2) {
    font(c, 500, px, F_TXT);
    blocchi = arts.map(a => righe(c, breve(a), w - 2 * pad - px * 2.2));
    if (blocchi.reduce((s, b) => s + b.length * px * 1.3 + px * 0.6, 0) <= alt) break;
  }
  const h = blocchi.reduce((s, b) => s + b.length * px * 1.3 + px * 0.6, 0) + 2 * pad - px * 0.6;
  riquadro(c, x, 200, w, h, { r: 36 });
  let y = 200 + pad;
  blocchi.forEach((b, i) => {
    font(c, 800, px, F_TIT); c.fillStyle = INK; c.textBaseline = "top"; c.fillText(`[${i + 1}]`, x + pad, y);
    font(c, 500, px, F_TXT);
    b.forEach((t, j) => c.fillText(t, x + pad + px * 2.2, y + j * px * 1.3));
    y += b.length * px * 1.3 + px * 0.6;
  });
  font(c, 600, 24, F_TXT); c.fillStyle = "#5b5666"; c.fillText("Titoli completi e DOI nella didascalia", x + 4, 200 + h + 30);
  invito(c, p, col, 200 + h + 90);
  piede(c, p, n, tot);
}

function invito(c, p, col, yMin) {
  const x = 80, w = W - 160, pad = 64;
  const inv = adatta(c, "Il confronto continua nei commenti.", { peso: 800, fam: F_TIT, max: 60, min: 40, larg: w - 2 * pad, alt: 200, interlinea: 1.1 });
  const hi = inv.r.length * inv.px * 1.1 + 2 * pad + (D.profilo ? 100 : 0);
  const yi = Math.min(Math.max(yMin, 720), H - 150 - hi);
  riquadro(c, x, yi, w, hi, { fondo: col[0], r: 40, ombra: 16 });
  const yf = scrivi(c, inv, x + pad, yi + pad, 1.1);
  if (D.profilo) pillola(c, "@" + D.profilo, x + pad, yf + 40, { px: 30, fondo: INK, colore: "#fff" });
}

function fonte(c, p, col, n, tot) {
  if (p.tipo === "gruppo") return fonti(c, p, col, n, tot);
  sfondo(c, p, col);
  pillola(c, "LA FONTE", 80, 64, { px: 28, fondo: layout(p) === "riquadro" ? "#fff" : col[0] });
  const x = 80, w = W - 160, pad = 64;
  const cit = adatta(c, citazione(p.articolo), { peso: 500, fam: F_TXT, max: 40, min: 28, larg: w - 2 * pad, alt: 420, interlinea: 1.38 });
  const doi = p.articolo.doi ? "doi.org/" + p.articolo.doi : "";
  const h = cit.r.length * cit.px * 1.38 + (doi ? 70 : 0) + 2 * pad;
  riquadro(c, x, 200, w, h, { r: 36 });
  let y = scrivi(c, cit, x + pad, 200 + pad, 1.38);
  if (doi) { font(c, 700, 30, F_TXT); c.fillStyle = "#5b5666"; c.textBaseline = "top"; c.fillText(doi, x + pad, y + 26); }
  invito(c, p, col, 200 + h + 70);
  piede(c, p, n, tot);
}

function elencoSlide(p) {
  return [{ tipo: "copertina" }, ...p.slide.map(s => ({ tipo: "contenuto", s })), { tipo: "pratica" }, { tipo: "fonte" }]
    .filter(x => x.tipo !== "pratica" || p.in_pratica);
}

function disegna(canvas, p, voce, n, tot, scala) {
  canvas.width = Math.round(W * scala); canvas.height = Math.round(H * scala);
  const c = canvas.getContext("2d");
  c.setTransform(scala, 0, 0, scala, 0, 0);
  const col = COLORI[p.colore] || COLORI.lilla;
  MOSSO = A_MANO.includes(layout(p));
  SENZA_MARGINE = voce.tipo === "fonte";
  semina((p.id || "") + n);
  if (voce.tipo === "copertina") copertina(c, p, col, tot);
  else if (voce.tipo === "contenuto") contenuto(c, p, col, voce.s, n, tot);
  else if (voce.tipo === "pratica") pratica(c, p, col, n, tot);
  else fonte(c, p, col, n, tot);
}

// ---------------------------------------------------------------- anteprima
const LARG_ANTEPRIMA = 250;
function anteprima(box, p, larg = LARG_ANTEPRIMA) {
  const voci = elencoSlide(p), scala = larg * Math.min(2, window.devicePixelRatio || 1) / W;
  box.innerHTML = "";
  voci.forEach((v, i) => {
    const cv = document.createElement("canvas");
    cv.className = "d-slide"; cv.setAttribute("aria-label", `Slide ${i + 1}`);
    disegna(cv, p, v, i + 1, voci.length, scala);
    box.appendChild(cv);
  });
}

async function immagini(p) {
  const voci = elencoSlide(p), out = [];
  for (let i = 0; i < voci.length; i++) {
    const cv = document.createElement("canvas");
    disegna(cv, p, voci[i], i + 1, voci.length, 1);
    const blob = await new Promise(ok => cv.toBlob(ok, "image/png"));
    out.push(new File([blob], `slide-${String(i + 1).padStart(2, "0")}.png`, { type: "image/png" }));
  }
  return out;
}

// ---------------------------------------------------------------- immagini: condividi o salva sul Mac
async function esporta(sez, p, tasto) {
  const box = sez.querySelector(".d-esporta");
  tasto.disabled = true;
  let files;
  try { files = await immagini(p); } finally { tasto.disabled = false; }
  const urls = files.map(f => URL.createObjectURL(f));
  const condividi = navigator.canShare && navigator.canShare({ files });
  box.classList.remove("nascosto");
  box.innerHTML = `
    <div class="d-esporta-testa"><b>${files.length} immagini pronte</b> · 1080×1350, il formato verticale di Instagram</div>
    <div class="d-esporta-tasti">
      ${condividi ? `<button type="button" class="btn primario" data-e="condividi">Condividi (Instagram, Foto…)</button>` : ""}
      ${window.__sulMac ? `<button type="button" class="btn primario" data-e="mac">Salva nella cartella Divulgazione</button>` : ""}
      <button type="button" class="btn leggero" data-e="chiudi">Chiudi</button>
    </div>
    <div class="muto piccolo">${condividi ? "Condividi copia anche la didascalia: su Instagram incollala nel testo del post. " : ""}${window.__sulMac ? "Dal Finder puoi mandarle al telefono con AirDrop. " : ""}Oppure tocca un'immagine per scaricarla.</div>
    <div class="d-esporta-miniature">${urls.map((u, i) => `<a href="${u}" download="${files[i].name}" title="Scarica ${files[i].name}"><img src="${u}" alt="Slide ${i + 1}"></a>`).join("")}</div>`;
  box.querySelector('[data-e="chiudi"]').onclick = () => { box.classList.add("nascosto"); box.innerHTML = ""; urls.forEach(u => URL.revokeObjectURL(u)); };
  const bc = box.querySelector('[data-e="condividi"]');
  if (bc) bc.onclick = async () => {
    try { navigator.clipboard.writeText(sez.querySelector(".d-da-copiare").value).catch(() => {}); } catch (e) { /* */ }
    try { await navigator.share({ files }); } catch (e) { if (e.name !== "AbortError") toast("Condivisione non riuscita: " + e.message, 5000); }
  };
  const bm = box.querySelector('[data-e="mac"]');
  if (bm) bm.onclick = async () => {
    const fd = new FormData(); files.forEach(f => fd.append("slide", f));
    bm.disabled = true;
    try { const r = await api(`/api/divulgazione/${(window.DIVULGA || {}).sid}/${p.id}/immagini`, fd); toast("Salvate: si apre il Finder", 4000); box.querySelector(".muto").textContent = r.cartella; }
    catch (e) { toast(e.message, 5000); }
    bm.disabled = false;
  };
}

// Il carattere dei titoli deve essere caricato prima di disegnare
const pronto = Promise.all([600, 700, 800].map(w => document.fonts.load(`${w} 40px Bricolage`))).catch(() => {});

// Un disegno del catalogo da solo, per la pagina delle impostazioni
function disegnaVisivo(canvas, tipo, colore = "lilla") {
  const larg = canvas.width, scala = Math.min(2, window.devicePixelRatio || 1);
  const alt = canvas.height;
  canvas.style.width = larg + "px"; canvas.style.height = alt + "px";
  canvas.width = larg * scala; canvas.height = alt * scala;
  const c = canvas.getContext("2d"), col = COLORI[colore] || COLORI.lilla;
  MOSSO = true; semina(tipo);
  if (GRANDE(tipo)) {
    const k = larg / 900 * scala;
    c.setTransform(k, 0, 0, k, 0, (alt * scala - ALT_GRAFICO * k) / 2);
    visivoGrande(c, tipo, 0, 0, 900, ALT_GRAFICO, col, "#fffdf8");
  } else {
    const k = alt / 150 * scala;
    c.setTransform(k, 0, 0, k, larg * scala / 2, alt * scala / 2);
    icona(c, tipo, 0, 0, 62);
  }
}

return { W, H, disegna, elencoSlide, anteprima, immagini, esporta, pronto, NOMI_VISIVI, LAYOUT, disegnaVisivo };
})();
