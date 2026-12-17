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
// In copertina la rubrica sta accanto al profilo: se non c'entra (serie dal nome lungo) si rimpicciolisce
function rubricaInCopertina(c, p, x, y, opz) {
  let spazio = W - 80 - x;
  if (D.profilo) { font(c, 700, 30, F_TIT); spazio -= c.measureText("@" + D.profilo).width + 36; }
  const t = rubrica(p);
  let px = opz.px || 28;
  for (; px > 19; px--) { font(c, 700, px, F_TIT); if (c.measureText(t).width + px * 1.6 <= spazio) break; }
  return pillola(c, t, x, y, { ...opz, px, maxLarg: spazio });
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
  if (l === "postit") {
    rubricaInCopertina(c, p, 80, 70, { px: 28, fondo: col[0] });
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

return { W, H, disegna, elencoSlide, anteprima, immagini, esporta, pronto, NOMI_VISIVI };
})();
