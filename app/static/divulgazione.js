// Divulgazione: anteprima e immagini dei caroselli per Instagram (1080×1350, la grafica di Postilla).
// L'anteprima è disegnata con lo stesso codice delle immagini finali: quello che vedi è quello che scarichi.
(() => {
const D = window.DIVULGA;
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
  scatola(c, x, y, w, h, { fondo, r: h / 2, ombra: 6, bordo: 5 });
  c.fillStyle = colore; c.textBaseline = "middle"; c.fillText(t, x + px * 0.8, y + h / 2 + 1);
  return { w, h };
}
function piede(c, p, n, tot, colore = INK) {
  font(c, 700, 30, F_TIT); c.fillStyle = colore; c.textBaseline = "alphabetic";
  if (D.profilo) c.fillText("@" + D.profilo, 80, H - 70);    // niente numero di pagina: Instagram mostra già i pallini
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
function layout(p) { return p.layout === "scheda" ? "postit" : ["riquadro", "quaderno", "poster", "postit"].includes(p.layout) ? p.layout : "riquadro"; }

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
  } else if (l === "postit") {
    c.fillStyle = "#fff"; c.fillRect(0, 0, W, H);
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
    if (fonte) pillola(c, fonte, 80, H - 150, { px: 26, peso: 600, fam: F_TXT, maxLarg: 640 });
    pillola(c, "→", W - 80, H - 150, { px: 28, fondo: INK, colore: "#fff", destra: true });
  };

  if (l === "poster") {
    pillola(c, rubrica(p), 80, 70, { px: 28, fondo: INK, colore: "#fff" });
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
  if (l === "postit") {
    pillola(c, rubrica(p), 80, 70, { px: 28, fondo: col[0] });
    testa(c, p);
    const w = W - 220, pad = 70;
    const g = adatta(c, p.gancio, { peso: 800, fam: F_TIT, max: 108, min: 62, larg: w - 2 * pad, alt: 560, interlinea: 1.06 });
    const h = Math.max(520, g.r.length * g.px * 1.06 + 2 * pad + 40);
    postit(c, 110, 230, w, h, col[0], -2);
    c.save(); ruota(c, 110 + w / 2, 230 + h / 2, -2);
    scrivi(c, g, 110 + pad, 230 + pad + 20, 1.06); c.restore();
    if (p.sottotitolo) {
      const s = adatta(c, p.sottotitolo, { peso: 500, fam: F_TXT, max: 42, min: 30, larg: W - 160, alt: H - 230 - h - 280, interlinea: 1.34 });
      scrivi(c, s, 80, 230 + h + 80, 1.34, "#2b2833");
    }
    basso();
    return;
  }
  // riquadro e quaderno
  pillola(c, rubrica(p), l === "quaderno" ? 100 : 80, 70, { px: 28, fondo: l === "quaderno" ? col[0] : "#fff" });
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
  if (l === "poster") pillola(c, rubrica(p), 80, 64, { px: 26, fondo: INK, colore: "#fff" });
  else pillola(c, rubrica(p), l === "quaderno" ? 100 : 80, 64, { px: 26, fondo: l === "riquadro" ? "#fff" : col[0] });
}

// ---------------------------------------------------------------- disegni: grafici a fasi e simboli
// I grafici sono stilizzati e dicono «Andamento illustrativo»: non sono i dati dello studio.
const GRAFICI = {
  calo: { fasi: [[7.4, 8.2, 7.6, 8.6, 8], [6.2, 4.6, 3.5, 2.4, 1.8, 1.2, 0.9]], nomi: ["Baseline", "Intervento"] },
  aumento: { fasi: [[1.2, .7, 1.5, 1, 1.3], [2.6, 3.9, 5, 6.2, 7, 7.7, 8.1]], nomi: ["Baseline", "Intervento"] },
  alternanza: { fasi: [[7.5, 8.1, 7.6], [4, 2.6, 1.8], [6.6, 7.5, 7.9], [3, 1.7, 1.1]], nomi: ["A", "B", "A", "B"] },
};
const ICONE = ["vero", "falso", "domanda", "attenzione", "idea"];
const ALT_GRAFICO = 380;
const NOMI_VISIVI = { "": "Nessun disegno", calo: "Grafico: un comportamento cala", aumento: "Grafico: un'abilità aumenta",
  alternanza: "Grafico ABAB", vero: "Simbolo: vero ✓", falso: "Simbolo: falso ✗", domanda: "Simbolo: domanda ?",
  attenzione: "Simbolo: attenzione !", idea: "Simbolo: idea" };

function ruota(c, cx, cy, gradi) { c.translate(cx, cy); c.rotate(gradi * Math.PI / 180); c.translate(-cx, -cy); }
// Un post-it della tavolozza, un po' storto, col nastro adesivo
function postit(c, x, y, w, h, fondo, gradi) {
  c.save(); ruota(c, x + w / 2, y + h / 2, gradi);
  scatola(c, x, y, w, h, { fondo: matita(c, nomeColore(fondo)), r: 14, ombra: 16, bordo: 5 });
  c.translate(x + w / 2, y + 4); c.rotate(3 * Math.PI / 180);
  c.fillStyle = "rgba(255,255,255,.75)"; c.fillRect(-95, -28, 190, 52);
  c.lineWidth = 3; c.strokeStyle = INK; c.strokeRect(-95, -28, 190, 52);
  c.restore();
}

function grafico(c, tipo, x, y, w, h, col, fondo = "#fff") {
  const g = GRAFICI[tipo];
  scatola(c, x, y, w, h, { fondo, r: 28, ombra: 10, bordo: 5 });
  const px = x + 64, py = y + 74, pw = w - 110, ph = h - 140;
  c.lineCap = "round"; c.lineJoin = "round";
  c.lineWidth = 5; c.strokeStyle = INK;
  c.beginPath(); c.moveTo(px, py - 14); c.lineTo(px, py + ph); c.lineTo(px + pw, py + ph); c.stroke();
  const n = g.fasi.reduce((t, f) => t + f.length, 0) + g.fasi.length - 1, passo = pw / (n + 1);
  const yv = v => py + ph - v / 9 * ph;
  let k = 1;
  g.fasi.forEach((f, j) => {
    const x0 = px + passo * k;
    font(c, 700, 24, F_TIT); c.fillStyle = INK; c.textBaseline = "alphabetic"; c.textAlign = "center";
    c.fillText(g.nomi[j], x0 + passo * (f.length - 1) / 2, py - 24); c.textAlign = "left";
    c.lineWidth = 5; c.strokeStyle = INK; c.beginPath();
    f.forEach((v, i) => { const xx = x0 + passo * i; i ? c.lineTo(xx, yv(v)) : c.moveTo(xx, yv(v)); }); c.stroke();
    f.forEach((v, i) => { c.beginPath(); c.arc(x0 + passo * i, yv(v), 11, 0, 7); c.fillStyle = col[0]; c.fill(); c.lineWidth = 4; c.stroke(); });
    k += f.length;
    if (j < g.fasi.length - 1) {          // linea di cambio fase, tratteggiata
      c.setLineDash([14, 12]); c.lineWidth = 4; c.beginPath(); c.moveTo(px + passo * k, py - 10); c.lineTo(px + passo * k, py + ph); c.stroke(); c.setLineDash([]);
      k += 1;
    }
  });
  font(c, 500, 21, F_TXT); c.fillStyle = "#6b6676"; c.textBaseline = "alphabetic";
  const nota = "Andamento illustrativo"; c.fillText(nota, x + w - 30 - c.measureText(nota).width, y + h - 22);
}

function icona(c, tipo, cx, cy, r) {
  const fondo = matita(c, tipo === "vero" ? "menta" : tipo === "falso" ? "rosa" : "limone");
  c.beginPath(); c.arc(cx + 8, cy + 8, r, 0, 7); c.fillStyle = INK; c.fill();
  c.beginPath(); c.arc(cx, cy, r, 0, 7); c.fillStyle = fondo; c.fill(); c.lineWidth = 5; c.strokeStyle = INK; c.stroke();
  c.lineWidth = r * .17; c.lineCap = "round"; c.lineJoin = "round"; c.beginPath();
  if (tipo === "vero") { c.moveTo(cx - r * .42, cy + r * .02); c.lineTo(cx - r * .1, cy + r * .34); c.lineTo(cx + r * .44, cy - r * .3); c.stroke(); }
  else if (tipo === "falso") { c.moveTo(cx - r * .34, cy - r * .34); c.lineTo(cx + r * .34, cy + r * .34); c.moveTo(cx + r * .34, cy - r * .34); c.lineTo(cx - r * .34, cy + r * .34); c.stroke(); }
  else if (tipo === "idea") {
    c.lineWidth = r * .11;
    c.arc(cx, cy - r * .14, r * .36, Math.PI * .78, Math.PI * .22); c.lineTo(cx + r * .16, cy + r * .3); c.lineTo(cx - r * .16, cy + r * .3); c.closePath(); c.stroke();
    c.beginPath(); c.moveTo(cx - r * .14, cy + r * .46); c.lineTo(cx + r * .14, cy + r * .46); c.stroke();
  } else {
    font(c, 800, r * 1.25, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(tipo === "domanda" ? "?" : "!", cx, cy + r * .06); c.textAlign = "left";
  }
}

// Titolo, testo e disegno di una slide in un'area (x, y, w, fino a «fondo»)
function blocchi(c, s, { w, y, fondo, maxT, minT, interT, dopoT, pesoB = 500, maxB, minB, interB }) {
  const ico = ICONE.includes(s.visivo), graf = !!GRAFICI[s.visivo];
  const t = adatta(c, s.titolo || "", { peso: 800, fam: F_TIT, max: maxT, min: minT, larg: w - (ico ? 170 : 0), alt: 300, interlinea: interT });
  const ht = Math.max(t.r.length * t.px * interT, ico ? 130 : 0);
  const yb = y + ht + dopoT, hv = graf ? ALT_GRAFICO + 40 : 0;
  const b = adatta(c, s.testo || "", { peso: pesoB, fam: F_TXT, max: maxB, min: minB, larg: w, alt: fondo - yb - hv, interlinea: interB });
  return { t, b, ico, graf, yb, hb: b.r.length * b.px * interB, ht };
}
function disegnaBlocchi(c, s, k, x, y, w, col, { interT, interB, coloreB = "#2b2833", fondoGrafico = "#fff", evid = null }) {
  if (evid) evidenzia(c, k.t, x, y, interT, evid, true);
  scrivi(c, k.t, x, y, interT);
  if (k.ico) icona(c, s.visivo, x + w - 62, y + 58, 60);
  const fine = scrivi(c, k.b, x, k.yb, interB, coloreB);
  if (k.graf) grafico(c, s.visivo, x, fine + 40, w, ALT_GRAFICO, col, fondoGrafico);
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
  } else if (l === "postit") {
    const x = 80, w = W - 160, pad = 60;
    const t = adatta(c, s.titolo || "", { peso: 800, fam: F_TIT, max: 80, min: 52, larg: w - (ICONE.includes(s.visivo) ? 170 : 0), alt: 280, interlinea: 1.08 });
    evidenzia(c, t, x, 170, 1.08, p.colore === "limone" ? COLORI.rosa[0] : COLORI.limone[0], false);
    scrivi(c, t, x, 170, 1.08);
    if (ICONE.includes(s.visivo)) icona(c, s.visivo, x + w - 62, 170 + 58, 60);
    const yp = 170 + Math.max(t.r.length * t.px * 1.08, ICONE.includes(s.visivo) ? 130 : 0) + 70;
    const wp = W - 220, graf = !!GRAFICI[s.visivo], hv = graf ? ALT_GRAFICO + 40 : 0;
    const b = adatta(c, s.testo || "", { peso: 500, fam: F_TXT, max: 50, min: 32, larg: wp - 2 * pad, alt: H - 180 - yp - 2 * pad - hv, interlinea: 1.42 });
    const hp = Math.max(360, b.r.length * b.px * 1.42 + 2 * pad + hv + 10);
    postit(c, 110, yp, wp, hp, col[0], -1.2);
    c.save(); ruota(c, 110 + wp / 2, yp + hp / 2, -1.2);
    const fine = scrivi(c, b, 110 + pad, yp + pad + 10, 1.42);
    if (graf) grafico(c, s.visivo, 110 + pad - 20, fine + 40, wp - 2 * pad + 40, ALT_GRAFICO, col);
    c.restore();
  } else {
    const x = 80, y = 170, w = W - 160, h = H - 170 - 150, pad = 70;
    scatola(c, x, y, w, h, { r: 40, ombra: 16 });
    const k = blocchi(c, s, { w: w - 2 * pad, y: y + pad, fondo: y + h - pad, maxT: 76, minT: 50, interT: 1.08, dopoT: 86, maxB: 56, minB: 32, interB: 1.4 });
    disegnaBlocchi(c, s, k, x + pad, y + pad, w - 2 * pad, col, { interT: 1.08, interB: 1.4, fondoGrafico: col[1] });
    c.fillStyle = col[0]; tracciato(c, x + pad, y + pad + k.ht + 26, 150, 16, 8); c.fill(); c.lineWidth = 4; c.strokeStyle = INK; c.stroke();
  }
  piede(c, p, n, tot);
}

function pratica(c, p, col, n, tot) {
  const l = layout(p);
  if (l === "quaderno" || l === "postit") return contenuto(c, p, col, { titolo: "In pratica", testo: p.in_pratica }, n, tot);
  if (l === "poster") {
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
  scatola(c, x, y, w, h, { r: 40, ombra: 16 });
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
  scatola(c, x, 200, w, h, { r: 36 });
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
  scatola(c, x, yi, w, hi, { fondo: col[0], r: 40, ombra: 16 });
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
  scatola(c, x, 200, w, h, { r: 36 });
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
  if (voce.tipo === "copertina") copertina(c, p, col, tot);
  else if (voce.tipo === "contenuto") contenuto(c, p, col, voce.s, n, tot);
  else if (voce.tipo === "pratica") pratica(c, p, col, n, tot);
  else fonte(c, p, col, n, tot);
}

// ---------------------------------------------------------------- anteprima
const LARG_ANTEPRIMA = 250;
function anteprima(box, p) {
  const voci = elencoSlide(p), scala = LARG_ANTEPRIMA * Math.min(2, window.devicePixelRatio || 1) / W;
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

// ---------------------------------------------------------------- pagina
async function segui(jid, box) {
  try { await seguiLavoro(jid, box, { suggerimento: "Puoi cambiare pagina: ti avviso quando ha finito." }); location.reload(); }
  catch (e) { toast(e.message, 6000); }
}

const btnPrepara = document.getElementById("d-prepara");
if (btnPrepara) btnPrepara.addEventListener("click", async () => {
  if (btnPrepara.dataset.rifai && !confirm("Claude riscrive tutte le bozze di questa settimana (i post approvati restano) e le tue modifiche alle bozze andranno perse. Procedo?")) return;
  if (btnPrepara.dataset.solo && !confirm("Claude scrive tutti i post ancora vuoti, scegliendo da solo articoli e temi (le indicazioni scritte nei riquadri non contano). Procedo?")) return;
  btnPrepara.disabled = true;
  try { const r = await api("/api/divulgazione/prepara", { settimana: D.sid, solo_da_scrivere: !!btnPrepara.dataset.solo }); await segui(r.lavoro, document.getElementById("d-av")); }
  catch (e) { toast(e.message, 6000); }
  btnPrepara.disabled = false;
});
const btnImposta = document.getElementById("d-imposta");
if (btnImposta) btnImposta.addEventListener("click", async () => {
  btnImposta.disabled = true;
  try { await api("/api/divulgazione/imposta", { settimana: D.sid }); location.reload(); }
  catch (e) { toast(e.message, 6000); btnImposta.disabled = false; }
});
if (D.lavoro) segui(D.lavoro, document.getElementById("d-av"));

// ---------------------------------------------------------------- piano editoriale
function opzioniArgomento(scelto, conAuto) {
  const g = D.gruppi, o = [];
  o.push(conAuto ? `<option value="">Lo sceglie Claude tra i tuoi interessi</option>` : `<option value="">Scegli un argomento…</option>`);
  const gruppo = (titolo, tipo, voci) => voci.length ? `<optgroup label="${esc(titolo)}">` + voci.map(v => {
    const val = `${tipo}|${v.valore}`;
    return `<option value="${esc(val)}" ${val === scelto ? "selected" : ""}>${v.interesse ? "★ " : ""}${esc(v.nome)} (${v.n})</option>`;
  }).join("") + "</optgroup>" : "";
  o.push(gruppo("Raccolte", "tag", g.tag), gruppo("Temi che segui", "tema", g.tema), gruppo("Ricerche con l'agente", "ricerca", g.ricerca));
  if (scelto && !o.join("").includes(`value="${esc(scelto)}"`)) o.push(`<option value="${esc(scelto)}" selected>${esc(scelto.split("|").pop())}</option>`);
  return o.join("");
}

// Editor delle voci di una settimana (piano fisso o una settimana del calendario). Una voce può essere una serie.
function editorVoci(box, voci, aggiungi) {
  const valTipo = v => v.tipo === "serie" ? `serie:${v.serie}` : v.tipo;
  const disegna = () => {
    box.innerHTML = voci.map((v, i) => `
    <div class="d-piano-riga" data-i="${i}">
      <span class="d-slide-num">${i + 1}</span>
      <select data-k="giorno" aria-label="Giorno">${D.giorni.map((g, k) => `<option value="${k}" ${k === v.giorno ? "selected" : ""}>${g[0].toUpperCase() + g.slice(1)}</option>`).join("")}</select>
      <select data-k="tipo" aria-label="Tipo di post">
        <optgroup label="Formati">${Object.entries(D.tipi).map(([k, t]) => `<option value="${k}" ${k === valTipo(v) ? "selected" : ""}>${t}</option>`).join("")}</optgroup>
        ${D.serie.length ? `<optgroup label="Le tue serie (episodio successivo)">${D.serie.map(x => `<option value="serie:${x.id}" ${`serie:${x.id}` === valTipo(v) ? "selected" : ""}>Serie · ${esc(x.nome)}</option>`).join("")}</optgroup>` : ""}
      </select>
      ${v.tipo === "serie" ? `<span class="d-piano-vuoto muto piccolo">${esc(D.nomi_rubriche[(D.serie.find(x => x.id === v.serie) || {}).rubrica] || "")}</span>`
        : D.fonti[v.tipo] === "gruppo" ? `<select data-k="argomento" aria-label="Argomento">${opzioniArgomento(v.argomento, true)}</select>`
        : ["tema", "procedura"].includes(D.fonti[v.tipo]) ? `<input type="text" data-k="argomento" value="${esc(v.argomento || "")}" placeholder="Tema (vuoto: lo sceglie Claude)" aria-label="Tema">`
        : `<span class="d-piano-vuoto"></span>`}
      <button type="button" class="d-piano-via" title="Togli" aria-label="Togli" ${voci.length < 2 ? "disabled" : ""}>×</button>
    </div>`).join("");
  };
  disegna();
  box.addEventListener("input", e => {
    if (e.target.tagName !== "INPUT") return;
    voci[+e.target.closest(".d-piano-riga").dataset.i].argomento = e.target.value;
  });
  box.addEventListener("change", e => {
    if (e.target.tagName === "INPUT") return;
    const r = e.target.closest(".d-piano-riga"); if (!r) return;
    const v = voci[+r.dataset.i], k = e.target.dataset.k;
    if (k === "giorno") v.giorno = +e.target.value;
    else if (k === "tipo") {
      const [t, id] = e.target.value.split(":");
      v.tipo = t; v.argomento = ""; if (t === "serie") v.serie = id; else delete v.serie;
      disegna();
    } else v[k] = e.target.value;
  });
  box.addEventListener("click", e => {
    if (!e.target.closest(".d-piano-via")) return;
    voci.splice(+e.target.closest(".d-piano-riga").dataset.i, 1); disegna();
  });
  if (aggiungi) aggiungi.addEventListener("click", () => {
    if (voci.length >= 7) return toast("Al massimo 7 post a settimana");
    const liberi = [0, 1, 2, 3, 4, 5, 6].filter(g => !voci.some(v => v.giorno === g));
    voci.push({ giorno: liberi[0] ?? 0, tipo: "singolo", argomento: "" }); disegna();
  });
  return voci;
}
const piano = editorVoci(document.getElementById("p-piano"), D.piano.map(v => ({ ...v })), document.getElementById("p-piano-aggiungi"));

// ---------------------------------------------------------------- linea editoriale: serie
const STATI_EP = { pubblicato: "pubblicato", approvato: "approvato", bozza: "bozza", da_scrivere: "in calendario" };
function schedaSerie(x) {
  const el = document.createElement("details");
  el.className = "d-serie";
  if (!x.id) el.open = true;
  const n = (x.episodi || []).length, fatti = (x.stati || []).filter(Boolean).length;
  el.innerHTML = `
    <summary><b>${esc(x.nome || "Nuova serie")}</b>${x.id ? ` <span class="muto">· ${esc(x.formato || D.nomi_rubriche[x.rubrica] || "")} · ${n} episodi${fatti ? `, ${fatti} già in calendario o scritti` : ""}${x.pubblicati ? `, ${x.pubblicati} pubblicati` : ""}</span>` : ""}</summary>
    <div class="d-serie-testa">
      <input type="text" class="s-nome" value="${esc(x.nome || "")}" placeholder="Nome della serie (per esempio Operanti verbali)" aria-label="Nome della serie">
      <select class="s-formato" aria-label="Formato">${D.formati.map(k => `<option value="${k}" ${k === x.rubrica ? "selected" : ""}>${esc(D.nomi_rubriche[k])}</option>`).join("")}</select>
    </div>
    <input type="text" class="s-desc" value="${esc(x.descrizione || "")}" placeholder="Di cosa parla, in una frase (facoltativo: aiuta Claude)" aria-label="Descrizione">
    <div class="d-serie-corpo">
      <label class="d-campo">Episodi, uno per riga, in ordine
        <textarea class="s-episodi" rows="6" placeholder="Mand (richiesta)&#10;Tatto (tact)&#10;Ecoico&#10;Intraverbale">${esc((x.episodi || []).join("\n"))}</textarea></label>
      <div class="d-serie-stato">${(x.episodi || []).length ? (x.episodi || []).map((e, i) => `<div><span class="d-ep-n">${i + 1}</span> ${esc(e)}${x.stati && x.stati[i] ? ` <span class="badge b-neutro">${STATI_EP[x.stati[i]] || x.stati[i]}</span>` : ""}</div>`).join("") : `<span class="muto piccolo">Ancora nessun episodio: scrivili tu o falli proporre a Claude.</span>`}</div>
    </div>
    <div class="d-serie-tasti">
      <button type="button" class="btn piccolo primario s-salva">${'Salva la serie'}</button>
      <button type="button" class="btn piccolo s-proponi">Fai proporre gli episodi a Claude</button>
      ${x.id ? `<button type="button" class="btn piccolo leggero rosso s-elimina">Elimina</button>` : ""}
    </div>
    <div class="avanzamento nascosto s-av"></div>`;
  const dati = () => ({ id: x.id || "", nome: el.querySelector(".s-nome").value, rubrica: el.querySelector(".s-formato").value,
    descrizione: el.querySelector(".s-desc").value, episodi: el.querySelector(".s-episodi").value.split("\n") });
  el.querySelector(".s-salva").addEventListener("click", async () => {
    try { await api("/api/divulgazione/serie", dati()); location.href = `/divulgazione?s=${D.sid}&linea=1`; } catch (e) { toast(e.message, 5000); }
  });
  el.querySelector(".s-proponi").addEventListener("click", async () => {
    const d = dati();
    if (!d.nome.trim()) return toast("Scrivi prima il nome della serie");
    const b = el.querySelector(".s-proponi"); b.disabled = true;
    try {
      const r = await api("/api/divulgazione/serie-proponi", d);
      const esito = await seguiLavoro(r.lavoro, el.querySelector(".s-av"));
      const ris = esito;
      if (ris && ris.episodi) {
        el.querySelector(".s-episodi").value = ris.episodi.join("\n");
        if (ris.descrizione && !el.querySelector(".s-desc").value) el.querySelector(".s-desc").value = ris.descrizione;
        toast("Episodi proposti: correggili come vuoi, poi «Salva la serie»", 6000);
      }
    } catch (e) { toast(e.message, 6000); }
    b.disabled = false;
  });
  const elim = el.querySelector(".s-elimina");
  if (elim) elim.addEventListener("click", async () => {
    if (!confirm(`Elimino la serie «${x.nome}»? I post già scritti restano; la serie sparisce dal piano e dal calendario.`)) return;
    try { await api(`/api/divulgazione/serie/${x.id}/elimina`, {}); location.href = `/divulgazione?s=${D.sid}&linea=1`; } catch (e) { toast(e.message, 5000); }
  });
  return el;
}
const boxSerie = document.getElementById("l-serie");
D.serie.forEach(x => boxSerie.appendChild(schedaSerie(x)));
document.getElementById("l-serie-nuova").addEventListener("click", e => {
  const el = schedaSerie({ rubrica: "glossario", episodi: [] });
  boxSerie.appendChild(el); el.querySelector(".s-nome").focus(); e.target.hidden = true;
});

// ---------------------------------------------------------------- linea editoriale: calendario
const boxCal = document.getElementById("l-calendario");
boxCal.innerHTML = D.calendario.map((w, k) => `
  <div class="d-sett ${w.personalizzata ? "personalizzata" : ""}" data-k="${k}">
    <div class="d-sett-testa">
      <a href="/divulgazione?s=${w.id}" class="d-sett-nome">${esc(w.etichetta)}</a>
      ${w.preparata ? `<span class="badge b-pdf">Preparata</span>` : w.personalizzata ? `<span class="badge d-rubrica">Settimana su misura</span>` : `<span class="badge b-neutro">Piano fisso</span>`}
      <span class="d-spazio"></span>
      ${w.preparata ? "" : `<button type="button" class="btn piccolo leggero c-modifica">Cambia questa settimana</button>`}
      ${w.personalizzata && !w.preparata ? `<button type="button" class="btn piccolo leggero c-fisso">Torna al piano fisso</button>` : ""}
    </div>
    <ul class="d-sett-voci">${w.voci.map(v => `<li><b>${esc(v.quando)}</b> ${esc(v.testo)}</li>`).join("")}</ul>
    <div class="d-sett-editor" hidden></div>
  </div>`).join("");
boxCal.addEventListener("click", async e => {
  const w = e.target.closest(".d-sett"); if (!w) return;
  const sett = D.calendario[+w.dataset.k];
  if (e.target.closest(".c-fisso")) {
    try { await api("/api/divulgazione/calendario", { settimana: sett.id, piano: null }); location.href = `/divulgazione?s=${D.sid}&linea=1`; } catch (er) { toast(er.message, 5000); }
  } else if (e.target.closest(".c-modifica")) {
    const ed = w.querySelector(".d-sett-editor");
    if (!ed.hidden) { ed.hidden = true; return; }
    ed.hidden = false;
    ed.innerHTML = `<div class="d-piano"></div>
      <div class="d-serie-tasti"><button type="button" class="btn piccolo leggero c-agg">+ Aggiungi un post</button>
      <button type="button" class="btn piccolo primario c-salva">Salva questa settimana</button></div>`;
    const voci = editorVoci(ed.querySelector(".d-piano"), sett.piano.map(v => ({ ...v })), ed.querySelector(".c-agg"));
    ed.querySelector(".c-salva").addEventListener("click", async () => {
      try { await api("/api/divulgazione/calendario", { settimana: sett.id, piano: voci }); location.href = `/divulgazione?s=${D.sid}&linea=1`; }
      catch (er) { toast(er.message, 5000); }
    });
  }
});

document.getElementById("p-salva").addEventListener("click", async () => {
  try {
    await api("/api/divulgazione/preferenze", { profilo: document.getElementById("p-profilo").value,
      pubblico: document.getElementById("p-pubblico").value, auto: document.getElementById("p-auto").checked, piano });
    toast("Piano salvato: vale dalla prossima preparazione"); setTimeout(() => location.reload(), 900);
  } catch (e) { toast(e.message, 5000); }
});

const btnMaster = document.getElementById("p-master");
if (btnMaster) btnMaster.addEventListener("click", async () => {
  try { await api("/api/divulgazione/master/apri", {}); toast("Cartella aperta nel Finder: mettici le slide e ricarica la pagina", 5000); }
  catch (e) { toast(window.__sulMac === false ? "La cartella si apre solo dal Mac" : e.message, 5000); }
});

// ---------------------------------------------------------------- post in più: argomento
const selArg = document.querySelector("#d-nuovo .d-argomento");
selArg.innerHTML = opzioniArgomento("", false);
const btnArg = document.getElementById("g-crea");
btnArg.addEventListener("click", async () => {
  const v = selArg.value;
  if (!v) return toast("Scegli prima un argomento");
  const [tipo, ...resto] = v.split("|");
  btnArg.disabled = true;
  try { const r = await api("/api/divulgazione/gruppo", { settimana: D.sid, tipo, valore: resto.join("|") }); await segui(r.lavoro, document.getElementById("d-av")); }
  catch (err) { toast(err.message, 6000); }
  btnArg.disabled = false;
});

// ---------------------------------------------------------------- post in più: una rubrica
const selRub = document.querySelector("#d-nuovo .d-rubrica-sel"), argRub = document.querySelector("#d-nuovo .d-rubrica-arg");
const btnRub = document.getElementById("r-crea");
const temaRub = () => { argRub.hidden = !selRub.selectedOptions[0]?.dataset.tema; };
selRub.addEventListener("change", temaRub); temaRub();
btnRub.addEventListener("click", async () => {
  btnRub.disabled = true;
  try {
    const r = await api("/api/divulgazione/rubrica", { settimana: D.sid, rubrica: selRub.value, argomento: argRub.hidden ? "" : argRub.value });
    await segui(r.lavoro, document.getElementById("d-av"));
  } catch (err) { toast(err.message, 6000); }
  btnRub.disabled = false;
});

// ---------------------------------------------------------------- articoli che scegli tu
function sceglitore(box) {
  const scelti = new Map();
  box.innerHTML = `
    <input type="search" class="d-cerca" placeholder="Cerca per titolo, autore, rivista…" aria-label="Cerca nella libreria">
    <div class="d-scelti"></div>
    <div class="d-risultati" role="list"></div>
    <div class="d-scegli-tasti"><button type="button" class="btn primario d-scrivi" disabled>${'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M5.6 18.4l2.8-2.8M15.6 8.4l2.8-2.8"/></svg>'}Scrivi il post</button>
      <span class="muto piccolo d-scegli-nota">Spunta uno o più articoli.</span></div>`;
  const input = box.querySelector(".d-cerca"), ris = box.querySelector(".d-risultati"), chip = box.querySelector(".d-scelti");
  const btn = box.querySelector(".d-scrivi"), nota = box.querySelector(".d-scegli-nota");
  const aggiorna = () => {
    chip.innerHTML = [...scelti.values()].map(a => `<span class="chip-filtro acceso" data-uid="${a.uid}">${esc(a.titolo.slice(0, 60))}${a.titolo.length > 60 ? "…" : ""} <b aria-hidden="true">×</b></span>`).join("");
    btn.disabled = !scelti.size;
    nota.textContent = !scelti.size ? "Spunta uno o più articoli." : scelti.size === 1 ? "Un articolo: Claude lo racconta da solo, col testo completo se c'è il PDF."
      : `${scelti.size} articoli: Claude scrive una sintesi con le fonti numerate.`;
    ris.querySelectorAll("input").forEach(x => { x.checked = scelti.has(x.value); });
  };
  let ultimo = 0;
  const cerca = attesa(async () => {
    const n = ++ultimo;
    try {
      const r = await api(`/api/divulgazione/articoli?q=${encodeURIComponent(input.value)}`, undefined, "GET");
      if (n !== ultimo) return;
      ris.innerHTML = r.articoli.length ? r.articoli.map(a => `
        <label class="d-risultato ${a.leggibile ? "" : "muto"}" role="listitem">
          <input type="checkbox" value="${a.uid}" ${a.leggibile ? "" : "disabled"}>
          <span><b>${esc(a.titolo)}</b><br><span class="piccolo muto">${esc([a.autori, a.anno, a.rivista].filter(Boolean).join(" · "))}${a.riassunto ? " · con riassunto" : ""}${a.leggibile ? "" : " · senza PDF né abstract"}</span></span>
        </label>`).join("") : `<div class="muto piccolo">Nessun articolo trovato.</div>`;
      ris._dati = Object.fromEntries(r.articoli.map(a => [a.uid, a]));
      aggiorna();
    } catch (e) { toast(e.message, 5000); }
  }, 250);
  input.addEventListener("input", cerca);
  ris.addEventListener("change", e => {
    const a = ris._dati[e.target.value]; if (!a) return;
    if (e.target.checked) scelti.set(a.uid, a); else scelti.delete(a.uid);
    aggiorna();
  });
  chip.addEventListener("click", e => { const c = e.target.closest("[data-uid]"); if (c) { scelti.delete(c.dataset.uid); aggiorna(); } });
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    const av = box.closest(".d-post")?.querySelector(".d-av-post") || document.getElementById("d-av");
    const ind = box.closest(".d-post")?.querySelector(".d-slot-indicazioni")?.value || "";
    try { const r = await api("/api/divulgazione/scelti", { settimana: D.sid, uids: [...scelti.keys()], sostituisci: box.dataset.sostituisci || "", indicazioni: ind }); await segui(r.lavoro, av); }
    catch (e) { toast(e.message, 6000); }
    btn.disabled = false;
  });
  cerca();
}
document.querySelectorAll(".d-scegli").forEach(sceglitore);

// ---------------------------------------------------------------- un post vuoto del piano: lo scrive Claude
document.querySelectorAll(".d-vuoto").forEach(sez => {
  const arg = sez.querySelector(".d-slot-argomento");
  if (arg) arg.innerHTML = opzioniArgomento(sez.dataset.argomento, true);
  const btn = sez.querySelector(".d-slot-scrivi");
  btn.addEventListener("click", async () => {
    const corpo = { indicazioni: sez.querySelector(".d-slot-indicazioni").value };
    const cand = sez.querySelector(".d-slot-candidato"), tema = sez.querySelector(".d-slot-tema");
    if (cand) corpo.candidato = cand.value;
    if (arg) corpo.argomento = arg.value;
    if (tema) corpo.tema = tema.value;
    btn.disabled = true;
    try { const r = await api(`/api/divulgazione/${D.sid}/${sez.dataset.pid}/scrivi`, corpo); await segui(r.lavoro, sez.querySelector(".d-av-post")); }
    catch (e) { toast(e.message, 6000); }
    btn.disabled = false;
  });
});

function attesa(f, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; }

function avviaPost(sez, p) {
  const car = sez.querySelector(".d-carosello"), elenco = sez.querySelector(".d-slide-elenco");
  const ridisegna = attesa(() => anteprima(car, p), 200);
  let modifiche = {};
  const salva = attesa(async () => {
    const m = modifiche; modifiche = {};
    try { const r = await api(`/api/divulgazione/${D.sid}/${p.id}`, m); sez.querySelector(".d-da-copiare").value = r.da_copiare; }
    catch (e) { toast(e.message, 5000); }
  }, 800);
  const cambia = (campo, valore) => { modifiche[campo] = valore; salva(); ridisegna(); };
  const salvaSubito = async () => {         // prima di «Chiedi la modifica»: Claude deve vedere le correzioni a mano
    if (!Object.keys(modifiche).length) return;
    const m = modifiche; modifiche = {};
    try { await api(`/api/divulgazione/${D.sid}/${p.id}`, m); } catch (e) { toast(e.message, 5000); }
  };

  sez.querySelectorAll("[data-campo]").forEach(el => el.addEventListener("input", () => {
    const v = el.value;
    if (el.dataset.campo === "hashtag") { p.hashtag = v.split(/[\s,]+/).map(x => x.replace(/^#/, "")).filter(Boolean); cambia("hashtag", p.hashtag); }
    else { p[el.dataset.campo] = v; cambia(el.dataset.campo, v); }
  }));
  sez.querySelectorAll(".d-colore").forEach(b => b.addEventListener("click", () => {
    sez.querySelectorAll(".d-colore").forEach(x => x.classList.toggle("acceso", x === b));
    p.colore = b.dataset.colore;
    sez.style.setProperty("--d-colore", `var(--${p.colore})`); sez.style.setProperty("--d-tenue", `var(--${p.colore}-tenue)`);
    cambia("colore", p.colore);
  }));

  sez.querySelectorAll(".d-lay").forEach(b => b.addEventListener("click", () => {
    sez.querySelectorAll(".d-lay").forEach(x => x.classList.toggle("acceso", x === b));
    p.layout = b.dataset.layout; cambia("layout", p.layout);
  }));

  function elencoSlideEditor() {
    elenco.innerHTML = p.slide.map((s, i) => `
      <div class="d-slide-voce" data-i="${i}">
        <div class="d-slide-num">${i + 2}</div>
        <div class="d-slide-campi">
          <input type="text" data-s="titolo" value="${esc(s.titolo)}" aria-label="Titolo della slide ${i + 2}">
          <textarea data-s="testo" rows="3" aria-label="Testo della slide ${i + 2}">${esc(s.testo)}</textarea>
          <select data-s="visivo" aria-label="Disegno della slide ${i + 2}">${Object.entries(NOMI_VISIVI).map(([k, t]) => `<option value="${k}" ${k === (s.visivo || "") ? "selected" : ""}>${t}</option>`).join("")}</select>
        </div>
        <div class="d-slide-tasti">
          <button type="button" data-m="su" ${i === 0 ? "disabled" : ""} title="Sposta su" aria-label="Sposta su">↑</button>
          <button type="button" data-m="giu" ${i === p.slide.length - 1 ? "disabled" : ""} title="Sposta giù" aria-label="Sposta giù">↓</button>
          <button type="button" data-m="via" ${p.slide.length < 2 ? "disabled" : ""} title="Togli la slide" aria-label="Togli la slide">×</button>
        </div>
      </div>`).join("");
  }
  elencoSlideEditor();
  elenco.addEventListener("input", e => {
    const v = e.target.closest(".d-slide-voce"); if (!v || !e.target.dataset.s) return;
    const sl = p.slide[+v.dataset.i];
    if (e.target.dataset.s === "visivo" && !e.target.value) delete sl.visivo; else sl[e.target.dataset.s] = e.target.value;
    cambia("slide", p.slide);
  });
  elenco.addEventListener("click", e => {
    const b = e.target.closest("button[data-m]"); if (!b) return;
    const i = +b.closest(".d-slide-voce").dataset.i, s = p.slide;
    if (b.dataset.m === "su") [s[i - 1], s[i]] = [s[i], s[i - 1]];
    else if (b.dataset.m === "giu") [s[i + 1], s[i]] = [s[i], s[i + 1]];
    else s.splice(i, 1);
    elencoSlideEditor(); cambia("slide", s);
  });
  sez.querySelector(".d-aggiungi").addEventListener("click", () => {
    if (p.slide.length >= 8) return toast("Al massimo 8 slide di testo");
    p.slide.push({ titolo: "Nuova slide", testo: "" }); elencoSlideEditor(); cambia("slide", p.slide);
    elenco.querySelector(".d-slide-voce:last-child input").select();
  });

  const avPost = sez.querySelector(".d-av-post");
  const lavoroPost = async (url, corpo) => {
    try { const r = await api(url, corpo); await segui(r.lavoro, avPost); } catch (e) { toast(e.message, 6000); }
  };
  sez.querySelectorAll("[data-azione]").forEach(el => el.addEventListener(el.tagName === "SELECT" ? "change" : "click", async () => {
    const a = el.dataset.azione;
    if (a === "approva" || a === "pubblicato" || a === "bozza") {
      const stato = a === "approva" ? "approvato" : a;
      try { await api(`/api/divulgazione/${D.sid}/${p.id}`, { ...modifiche, stato }); location.reload(); } catch (e) { toast(e.message, 5000); }
    } else if (a === "copia") {
      copia(sez.querySelector(".d-da-copiare").value);
    } else if (a === "immagini") {
      esporta(sez, p, el);
    } else if (a === "modifica") {
      const richiesta = sez.querySelector(".d-richiesta").value.trim();
      if (!richiesta) return toast("Scrivi prima cosa cambiare");
      await salvaSubito();
      lavoroPost(`/api/divulgazione/${D.sid}/${p.id}/modifica`, { richiesta });
    } else if (a === "rifai") {
      if (confirm("Claude riscrive slide e didascalia di questo post da capo, rileggendo le fonti. Le tue modifiche andranno perse. Procedo?"))
        lavoroPost(`/api/divulgazione/${D.sid}/${p.id}/rifai`, { indicazioni: sez.querySelector(".d-richiesta").value.trim() });
    } else if (a === "cambia" && el.value !== "") {
      if (confirm("Claude scrive un nuovo post sull'articolo scelto, al posto di questo. Procedo?"))
        lavoroPost(`/api/divulgazione/${D.sid}/${p.id}/rifai`, { candidato: +el.value });
      el.value = "";
    } else if (a === "blog") {
      el.closest("details").removeAttribute("open");
      const box = sez.querySelector(".d-av-post");
      try {
        const r = await api("/api/blog/da-post", { settimana: D.sid, post: p.id });
        const esito = await seguiLavoro(r.lavoro, box, { suggerimento: "Puoi cambiare pagina: ti avviso quando ha finito." });
        location.href = `/blog/${esito.articolo}`;
      } catch (e) { toast(e.message, 6000); }
    } else if (a === "togli") {
      if (!confirm("Tolgo questo post dalla settimana? L'articolo torna tra quelli da scegliere.")) return;
      try { await api(`/api/divulgazione/${D.sid}/${p.id}/togli`, {}); location.reload(); } catch (e) { toast(e.message, 5000); }
    }
  }));
  anteprima(car, p);
}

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
    try { const r = await api(`/api/divulgazione/${D.sid}/${p.id}/immagini`, fd); toast("Salvate: si apre il Finder", 4000); box.querySelector(".muto").textContent = r.cartella; }
    catch (e) { toast(e.message, 5000); }
    bm.disabled = false;
  };
}

// Il carattere dei titoli deve essere caricato prima di disegnare
Promise.all([600, 700, 800].map(w => document.fonts.load(`${w} 40px Bricolage`))).catch(() => {}).then(() => {
  document.querySelectorAll(".d-post:not(.d-attesa)").forEach(sez => {
    const p = D.post.find(x => x.id === sez.dataset.pid);
    if (p) avviaPost(sez, p);
  });
});
})();
