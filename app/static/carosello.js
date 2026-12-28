// Il disegno dei caroselli per Instagram (1080×1350, la grafica di Postilla), usato dalla settimana, dalle bozze
// e dal banco del post. L'anteprima è disegnata con lo stesso codice delle immagini finali.
window.Carosello = (() => {
const D = { get profilo() { return (window.DIVULGA || {}).profilo || ""; } };
const W = 1080, H = 1350;
const INK = "#17151c";
const COLORI = {
  lilla: ["#cdbcff", "#efe9ff"], menta: ["#a6e8c8", "#e3f8ee"], pesca: ["#ffc9a6", "#fff0e5"],
  limone: ["#ffe57f", "#fff8d9"], cielo: ["#a9d4ff", "#e6f2ff"], rosa: ["#ffb3c8", "#ffe8ee"],
  corallo: ["#ff9d96", "#ffe5e2"],            // il rosso pastello (Natale 2026)
};
// Il «riempimento a matita»: tratteggio obliquo di un pastello un po' più carico, su fondo tenue o trasparente
const MATITA = { lilla: "#b9a6f5", menta: "#7fd6ad", pesca: "#ffb98c", limone: "#f2cd45", cielo: "#8fc3fb", rosa: "#ff9db8", corallo: "#f2766e" };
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
// Un paragrafo che comincia con un segno («✓ », «✗ », «→ », «? », «! », «:nome: ») diventa una voce d'elenco
// con il simbolo disegnato a matita al posto del segno.
const SEGNI = { "✓": "vero", "✔": "vero", "✗": "falso", "✘": "falso", "×": "falso", "→": "avanti", "?": "domanda", "!": "attenzione", "•": "punto_elenco", "-": "punto_elenco" };
function segnoDi(par) {
  const m = par.match(/^\s*:([a-z_]+):\s+/);
  if (m && ICONE.includes(m[1])) return [m[1], par.slice(m[0].length)];
  const k = par.trim()[0], dopo = par.trim().slice(1);
  if (SEGNI[k] && /^\s/.test(dopo)) return [SEGNI[k], dopo.trim()];
  return [null, par];
}
function righe(c, testo, larg) {
  const out = []; out.segni = [];
  const rientro = c.measureText("MMM").width * .8;
  for (const par0 of String(testo || "").split(/\n+/)) {
    const [segno, par] = segnoDi(par0);
    const l = segno ? larg - rientro : larg;
    const prima = out.length;
    let riga = "";
    for (const parola of par.split(/\s+/).filter(Boolean)) {
      const prova = riga ? riga + " " + parola : parola;
      if (riga && c.measureText(prova).width > l) {
        // niente parole brevi («i», «a», «di») sole a fine riga: vanno a capo con la parola dopo
        const m = riga.match(/^(.*\S)\s+(\S{1,2})$/);
        if (m) { out.push(m[1]); riga = m[2] + " " + parola; } else { out.push(riga); riga = parola; }
      } else riga = prova;
    }
    if (riga) out.push(riga);
    for (let i = prima; i < out.length; i++) out.segni[i] = segno ? { tipo: i === prima ? segno : null, rientro } : null;
  }
  return out;
}
// Il carattere più grande con cui il testo sta nel riquadro. Se non ci sta nemmeno col più piccolo, il testo viene
// troncato con «…» e TAGLIATO lo ricorda: il banco del post lo dice ad Andrea (prima succedeva in silenzio).
let TAGLIATO = false;
function adatta(c, testo, { peso, fam, max, min, larg, alt, interlinea }) {
  for (let px = max; px >= min; px -= 2) {
    font(c, peso, px, fam);
    const r = righe(c, testo, larg);
    if (r.length * px * interlinea <= alt && r.every((t, i) => c.measureText(t).width + (r.segni[i] ? r.segni[i].rientro : 0) <= larg)) return { px, r, peso, fam };
  }
  font(c, peso, min, fam);
  const r = righe(c, testo, larg), quante = Math.max(1, Math.floor(alt / (min * interlinea)));
  if (r.length > quante) { TAGLIATO = true; r.length = quante; r[quante - 1] = r[quante - 1].replace(/\s*\S*$/, "") + "…"; }
  return { px: min, r, peso, fam };
}
function scrivi(c, blocco, x, y, interlinea, colore = INK) {
  if (blocco.fam) font(c, blocco.peso, blocco.px, blocco.fam);
  c.fillStyle = colore; c.textBaseline = "top";
  const segni = blocco.r.segni || [];
  blocco.r.forEach((t, i) => {
    const sg = segni[i], yy = y + i * blocco.px * interlinea;
    if (sg && sg.tipo) {
      c.save(); icona(c, sg.tipo, x + sg.rientro * .4, yy + blocco.px * .56, blocco.px * .62, true); c.restore();
      if (blocco.fam) font(c, blocco.peso, blocco.px, blocco.fam);
      c.fillStyle = colore; c.textBaseline = "top";
    }
    c.fillText(t, x + (sg ? sg.rientro : 0), yy);
  });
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
  if (D.profilo) c.fillText("@" + D.profilo, layout(p) === "margini" ? 270 : 80, H - 66);    // niente numero di pagina: Instagram mostra già i pallini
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
// In copertina la rubrica sta accanto al profilo: se non c'entra (serie dal nome lungo) si rimpicciolisce.
// Se non c'entra nemmeno in piccolo resta il nome della serie con il suo numero («OPERANTI VERBALI · N°1»):
// prima la scritta veniva troncata proprio sul numero.
function rubricaInCopertina(c, p, x, y, opz) {
  let spazio = W - 80 - x;
  if (D.profilo) { font(c, 700, 30, F_TIT); spazio -= c.measureText("@" + D.profilo).width + 36; }
  const entra = (t, px) => { font(c, 700, px, F_TIT); return c.measureText(t).width <= spazio - 2 * px; };   // la stessa misura di pillola()
  const misura = t => { let px = opz.px || 28; while (px > 20 && !entra(t, px)) px--; return px; };
  let t = rubrica(p), px = misura(t);
  if (!entra(t, px) && t.includes(" · ") && p.numero) {
    const corta = t.slice(t.indexOf(" · ") + 3), pxCorta = misura(corta);
    if (entra(corta, pxCorta)) { t = corta; px = pxCorta; }
  }
  return pillola(c, t, x, y, { ...opz, px, maxLarg: spazio });
}
const LAYOUT = ["riquadro", "quaderno", "poster", "matita", "quadretti", "margini", "grafico", "taccuino", "schedario", "appunto", "rivista"];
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
    carta(c, p.fondo_pieno ? (copertina ? col[0] : col[1]) : null);     // «fondo_pieno»: la carta prende il colore del post
  } else if (l === "quadretti") {
    quadretti(c, col);
  } else if (l === "margini") {
    carta(c); margine(c, col);
  } else if (l === "grafico") {
    carta(c); if (!copertina) asse(c, p);
  } else if (l === "taccuino") {
    taccuino(c, col);
  } else if (l === "schedario") {
    schedario(c, col, copertina);
  } else if (l === "appunto") {
    appunto(c, col);
  } else if (l === "rivista") {
    rivista(c, col, copertina);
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

// In basso sulla copertina: la rivista e l'anno, o quanti studi
function fonteInCopertina(p) {
  const a = p.articolo || {};
  return p.tipo === "gruppo" ? [(p.articoli || []).length ? `${p.articoli.length} studi` : "", a.anno].filter(Boolean).join(" · ")
    : [a.rivista, a.anno].filter(Boolean).join(" · ");
}
function copertina(c, p, col, tot) {
  const l = layout(p);
  sfondo(c, p, col, true);
  const evid = p.colore === "limone" ? COLORI.rosa[0] : COLORI.limone[0];
  const fonte = p.etichetta_copertina || fonteInCopertina(p);      // «etichetta_copertina»: una scritta al posto di rivista e anno
  const basso = () => {
    if (fonte) pillola(c, fonte, l === "margini" ? 270 : 80, H - 150, { px: 26, peso: 600, fam: F_TXT, maxLarg: 640 });
    if (!p.solo_copertina) pillola(c, "→", W - 80, H - 150, { px: 28, fondo: INK, colore: "#fff", destra: true });
  };

  if (l === "poster") {
    rubricaInCopertina(c, p, 80, 70, { px: 28, fondo: INK, colore: "#fff" });
    testa(c, p);
    const s = p.sottotitolo ? adatta(c, p.sottotitolo, { peso: 600, fam: F_TXT, max: 40, min: 30, larg: W - 160, alt: 200, interlinea: 1.3 }) : null;
    const hs = s ? s.r.length * s.px * 1.3 + 60 : 0;
    const g = adatta(c, p.gancio, { peso: 800, fam: F_TIT, max: 150, min: 76, larg: W - 160, alt: 760 - hs, interlinea: 1.0 });
    const hg = g.r.length * g.px;
    let y = H - 210 - hs - hg;
    if (p.simbolo) icona(c, p.simbolo, W - 160, 300, 74);
    y = scrivi(c, g, 80, y, 1.0);
    c.fillStyle = INK; c.fillRect(80, y + 18, 200, 14);
    if (s) scrivi(c, s, 80, y + 60, 1.3);
    basso();
    return;
  }
  if (l === "rivista") {
    rubricaInCopertina(c, p, 80, 70, { px: 26, fondo: "#fff" });
    testa(c, p);
    const s = p.sottotitolo ? adatta(c, p.sottotitolo, { peso: 500, fam: F_TXT, max: 42, min: 30, larg: W - 160, alt: 220, interlinea: 1.36 }) : null;
    const g = adatta(c, p.gancio, { peso: 800, fam: F_TIT, max: 136, min: 70, larg: W - 160, alt: 640, interlinea: 1.0 });
    let y = 300;
    if (p.simbolo) { icona(c, p.simbolo, W - 150, 250, 62); }
    y = scrivi(c, g, 80, y, 1.0);
    c.fillStyle = matita(c, nomeColore(col[0]), false); c.fillRect(80, y + 26, 260, 22);
    c.fillStyle = INK; c.fillRect(80, y + 48, 260, 5);
    if (s) scrivi(c, s, 80, y + 100, 1.36, "#2b2833");
    basso();
    return;
  }
  if (A_MANO.includes(l)) {
    const x0 = xSinistra(l);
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
    const vig = l !== "grafico" && VIGNETTE[p.disegno];
    const conSimbolo = !!p.simbolo && l !== "grafico";
    const g = adatta(c, p.gancio, { peso: 800, fam: F_TIT, max: l === "margini" ? 104 : 118, min: 62, larg: W - x0 - 90 - (conSimbolo ? 150 : 0),
      alt: l === "grafico" ? 330 : vig ? 340 : 600, interlinea: 1.06 });
    // con la vignetta il titolo sale, per darle più spazio (non nello schedario: finirebbe sulla riga rossa della scheda)
    let y = l === "grafico" ? 220 : vig && l !== "schedario" ? 205 : 250;
    if (l === "quadretti") rettMosso(c, x0 - 30, y - 34, W - x0 - 30, g.r.length * g.px * 1.06 + 68, { fondo: "#fff", bordo: 7 });
    evidenzia(c, g, x0, y, 1.06, evid, true);
    if (conSimbolo) icona(c, p.simbolo, W - 160, y + 60, 64);
    y = scrivi(c, g, x0, y, 1.06);
    if (p.sottotitolo) {
      const s = adatta(c, p.sottotitolo, { peso: 500, fam: F_TXT, max: vig ? 38 : 42, min: 30, larg: W - x0 - 90, alt: l === "grafico" ? 110 : vig ? 150 : 240, interlinea: 1.36 });
      const ys = l === "grafico" ? y + 40 : vig ? y + 50 : Math.min(y + 70, H - 250 - s.r.length * s.px * 1.36);
      scrivi(c, s, x0, ys, 1.36, "#2b2833");
      y = ys + s.r.length * s.px * 1.36;
    }
    if (vig) vignetta(c, p.disegno, x0, y + 30, W - x0 - 80, H - 185 - y - 30, p);
    basso();
    return;
  }
  // riquadro e quaderno
  rubricaInCopertina(c, p, l === "quaderno" ? 100 : 80, 70, { px: 28, fondo: l === "quaderno" ? col[0] : "#fff" });
  testa(c, p);
  const x0 = l === "quaderno" ? 100 : 80;
  const vig = VIGNETTE[p.disegno];
  const g = adatta(c, p.gancio, { peso: 800, fam: F_TIT, max: 118, min: 66, larg: W - x0 - 80 - (p.simbolo ? 150 : 0), alt: vig ? 340 : 600, interlinea: 1.06 });
  let y = 250;
  if (p.simbolo) icona(c, p.simbolo, W - 150, y + 60, 64);
  evidenzia(c, g, x0, y, 1.06, evid, l === "quaderno");
  y = scrivi(c, g, x0, y, 1.06);
  if (p.sottotitolo) {
    if (l === "quaderno") {
      const s = adatta(c, p.sottotitolo, { peso: 500, fam: F_TXT, max: vig ? 38 : 44, min: 30, larg: W - x0 - 80, alt: vig ? 150 : 260, interlinea: 1.36 });
      const ys = vig ? y + 44 : Math.min(y + 60, H - 240 - s.r.length * s.px * 1.36);
      scrivi(c, s, x0, ys, 1.36, "#2b2833");
      y = ys + s.r.length * s.px * 1.36;
    } else {
      const s = adatta(c, p.sottotitolo, { peso: 600, fam: F_TXT, max: 42, min: 32, larg: W - 160 - 80, alt: 220, interlinea: 1.32 });
      const h = s.r.length * s.px * 1.32 + 72;
      const ys = Math.min(y + 56, H - 260 - h);
      scatola(c, 80, ys, W - 160, h, { r: 32 });
      scrivi(c, s, 120, ys + 36, 1.32);
      y = ys + h + 14;
    }
  }
  if (vig) vignetta(c, p.disegno, x0, y + 30, W - x0 - 80, H - 185 - y - 30, p);
  basso();
}


// ---------------------------------------------------------------- vignette di copertina
// Un disegno ironico sotto il titolo (campo «disegno» del post), a matita come il resto: contorno a inchiostro,
// riempimenti a tratteggio pastello. Ogni vignetta è disegnata in un riquadro ideale (900×480, salvo QUADRO_VIGNETTA) e poi adattata.
const VIGNETTE = { babbo_fuga: babboInFuga, pacco_maglione: paccoMaglione, bolle_sguardo: bolleSguardo, ordine_pizza: ordinePizza,
  qui_prende: quiPrende, da_gennaio: daGennaio, torno_subito: tornoSubito };
const QUADRO_VIGNETTA = { bolle_sguardo: [900, 640], ordine_pizza: [900, 430], qui_prende: [900, 440], da_gennaio: [900, 446],
  torno_subito: [900, 446] };          // chi ha bisogno di un riquadro diverso da 900×480
function vignetta(c, tipo, x, y, w, h, p) {
  if (!VIGNETTE[tipo] || h < 200) return;
  const [qw, qh] = QUADRO_VIGNETTA[tipo] || [900, 480], k = Math.min(w / qw, h / qh);
  c.save();
  c.translate(x + (w - qw * k) / 2, y + (h - qh * k) / 2); c.scale(k, k);
  c.lineCap = "round"; c.lineJoin = "round";
  VIGNETTE[tipo](c, p);
  c.restore();
}
// La vignetta di un post fuori dalla sua copertina: la storia «Vignetta» di verticale.js la mette in grande. Sta nel
// riquadro dato, al centro, con le linee di terra dritte, uguale a ogni disegno. Restituisce il riquadro che occupa
// (null se il post non ha una vignetta); con «misura» lo calcola soltanto, senza disegnare.
function vignettaDi(c, p, x, y, w, h, misura = false) {
  const tipo = p && p.disegno;
  if (!VIGNETTE[tipo]) return null;
  const [qw, qh] = QUADRO_VIGNETTA[tipo] || [900, 480], k = Math.min(w / qw, h / qh);
  const dove = { x: x + (w - qw * k) / 2, y: y + (h - qh * k) / 2, w: qw * k, h: qh * k };
  if (misura) return dove;
  const mosso = MOSSO;
  MOSSO = false;
  c.save();
  c.translate(dove.x, dove.y); c.scale(k, k);
  c.lineCap = "round"; c.lineJoin = "round";
  try { VIGNETTE[tipo](c, p); } finally { c.restore(); MOSSO = mosso; }
  return dove;
}
// Una forma chiusa: riempimento (tinta piena o tratteggio) e contorno a inchiostro
function sagoma(c, traccia, fondo, spessore = 6) {
  c.beginPath(); traccia();
  if (fondo) { c.fillStyle = fondo; c.fill(); }
  if (spessore) { c.lineWidth = spessore; c.strokeStyle = INK; c.stroke(); }
}
// Un arto: una linea spessa col suo contorno
function arto(c, punti, larg, fondo) {
  const via = () => {            // una curva che passa morbida per i punti, senza spigoli
    c.beginPath(); c.moveTo(...punti[0]);
    for (let i = 1; i < punti.length - 1; i++) {
      const [x, y] = punti[i], [x1, y1] = punti[i + 1], ultimo = i === punti.length - 2;
      c.quadraticCurveTo(x, y, ultimo ? x1 : (x + x1) / 2, ultimo ? y1 : (y + y1) / 2);
    }
    if (punti.length === 2) c.lineTo(...punti[1]);
  };
  via(); c.lineWidth = larg + 12; c.strokeStyle = INK; c.stroke();
  via(); c.lineWidth = larg; c.strokeStyle = "#fffdf8"; c.stroke();
  via(); c.strokeStyle = fondo; c.stroke();
}
function pacchetto(c, x, y, lato, gradi, tinta, nastro = "limone") {
  c.save(); c.translate(x, y); c.rotate(gradi * Math.PI / 180);
  sagoma(c, () => tracciatoIn(c, -lato / 2, -lato / 2, lato, lato, lato * .2), matita(c, tinta), 5);
  c.save(); c.beginPath(); tracciatoIn(c, -lato / 2, -lato / 2, lato, lato, lato * .2); c.clip();
  c.fillStyle = COLORI[nastro][0]; c.fillRect(-lato * .11, -lato / 2, lato * .22, lato);
  c.lineWidth = 4; c.strokeStyle = INK; c.strokeRect(-lato * .11, -lato / 2 - 4, lato * .22, lato + 8);
  c.restore();
  sagoma(c, () => { c.ellipse(-lato * .17, -lato / 2 - lato * .12, lato * .17, lato * .11, -.5, 0, 7); }, COLORI[nastro][0], 4);
  sagoma(c, () => { c.ellipse(lato * .17, -lato / 2 - lato * .12, lato * .17, lato * .11, .5, 0, 7); }, COLORI[nastro][0], 4);
  c.restore();
}
function trattini(c, linee, spessore = 5) {
  c.lineWidth = spessore; c.strokeStyle = INK;
  linee.forEach(([x0, y0, x1, y1]) => { c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke(); });
}
// Una linea curva (o più) a inchiostro
function curve(c, linee, spessore = 5) {
  c.lineWidth = spessore; c.strokeStyle = INK;
  linee.forEach(([x0, y0, xc, yc, x1, y1]) => { c.beginPath(); c.moveTo(x0, y0); c.quadraticCurveTo(xc, yc, x1, y1); c.stroke(); });
}
// Un tracciato costruito dentro uno spostamento e una rotazione, ma dipinto fuori: così il tratteggio ha sempre
// la stessa direzione e il contorno lo stesso spessore, comunque sia girato il pezzo.
const posa = (c, x, y, rad, f, k = 1) => () => { c.save(); c.translate(x, y); c.rotate(rad); c.scale(k, k); f(); c.restore(); };
// Più forme fuse in una sagoma sola (un guanto col suo dito, un fumetto con la sua coda): prima tutti i contorni,
// poi tutti i riempimenti, così dentro non restano segni.
function unione(c, forme, fondo, spessore = 5) {
  c.lineWidth = spessore * 2; c.strokeStyle = INK;
  forme.forEach(f => { c.beginPath(); f(); c.stroke(); });
  c.fillStyle = fondo;
  forme.forEach(f => { c.beginPath(); f(); c.fill(); });
}
// Uno stivale visto di lato, col risvolto di pelliccia: la caviglia è in (x, y), la punta guarda a destra
function stivale(c, x, y, gradi, k = 1) {
  const a = gradi * Math.PI / 180;
  sagoma(c, posa(c, x, y, a, () => {
    c.moveTo(-17, -12); c.lineTo(17, -12); c.lineTo(18, 10); c.bezierCurveTo(36, 10, 60, 16, 62, 32);
    c.bezierCurveTo(63, 41, 58, 44, 50, 44); c.lineTo(-15, 44); c.bezierCurveTo(-21, 44, -23, 40, -22, 34); c.closePath();
  }, k), INK, 5);
  sagoma(c, posa(c, x, y, a, () => tracciatoIn(c, -23, -24, 46, 19, 9), k), "#fffdf8", 5);
}
// Una mano col guanto: palmo, pollice e polsino in una sagoma sola; «dito» alza l'indice.
// Il polso è in (x, y) e la mano punta in su; «lato» dice da che parte sta il pollice, «scala» la rimpicciolisce.
function guanto(c, x, y, gradi, tinta, { dito = false, lato = 1, scala = 1 } = {}) {
  const dentro = f => posa(c, x, y, gradi * Math.PI / 180, f, scala);
  const forme = [dentro(() => tracciatoIn(c, -20, -46, 40, 44, 18)), dentro(() => c.ellipse(20 * lato, -20, 9, 14, .35 * lato, 0, 7))];
  if (dito) forme.push(dentro(() => tracciatoIn(c, -9 - 7 * lato, -92, 17, 62, 8.5)));
  unione(c, forme, matita(c, tinta), 5);
  sagoma(c, dentro(() => tracciatoIn(c, -22, -8, 44, 18, 9)), "#fffdf8", 5);
}
// Babbo Natale che se la fila in punta di piedi: di profilo, ricurvo, il sacco dei regali in spalla, la casa
// alle spalle e l'indice sul naso («shh» in un fumetto). Rifatto il 23/12 su indicazioni di Andrea: mani e
// stivali veri, il sacco che sia un sacco (legato in cima, con gli angoli in fondo) e non una palla.
function babboInFuga(c) {
  const rosso = matita(c, "corallo"), juta = matita(c, "pesca"), bianco = "#fffdf8";
  // la strada: una linea dritta, tratteggiata
  c.setLineDash([16, 16]); c.lineWidth = 5; c.strokeStyle = INK;
  c.beginPath(); c.moveTo(30, 450); c.lineTo(870, 450); c.stroke(); c.setLineDash([]);
  // la casa che si lascia alle spalle: una finestra accesa
  sagoma(c, () => c.rect(52, 302, 96, 146), bianco, 6);
  sagoma(c, () => { c.moveTo(36, 306); c.lineTo(100, 252); c.lineTo(164, 306); c.closePath(); }, matita(c, "lilla"), 6);
  sagoma(c, () => c.rect(78, 332, 44, 44), matita(c, "limone"), 5);
  trattini(c, [[100, 332, 100, 376], [78, 354, 122, 354]], 4);
  // il regalo perso per strada
  pacchetto(c, 246, 416, 54, -20, "lilla");

  // le gambe: quella dietro in punta di piedi, quella davanti alzata nel passo felpato
  arto(c, [[532, 300], [506, 352], [500, 382]], 32, rosso);
  stivale(c, 498, 390, 34, .85);
  arto(c, [[588, 316], [662, 330], [664, 370]], 32, rosso);
  stivale(c, 664, 380, 18, .85);

  c.save(); c.translate(0, -24);          // dal busto in su: più in alto, per lasciare spazio alle gambe
  // il sacco: i regali che spuntano, la bocca arricciata sopra il legaccio, il corpo con gli angoli in fondo
  const nelSacco = f => posa(c, 424, 216, .22, f);
  pacchetto(c, 430, 72, 58, 2, "menta");
  pacchetto(c, 484, 80, 52, 22, "cielo", "rosa");
  sagoma(c, nelSacco(() => {
    c.moveTo(-38, -84); c.bezierCurveTo(-46, -100, -60, -116, -62, -132); c.bezierCurveTo(-46, -124, -38, -138, -24, -129);
    c.bezierCurveTo(-14, -140, -4, -127, 6, -135); c.bezierCurveTo(18, -142, 26, -127, 38, -133);
    c.bezierCurveTo(46, -138, 56, -129, 62, -132); c.bezierCurveTo(60, -116, 46, -100, 38, -84); c.closePath();
  }), juta, 6);
  sagoma(c, nelSacco(() => {
    c.moveTo(-38, -86); c.bezierCurveTo(-62, -58, -94, -22, -96, 36); c.bezierCurveTo(-97, 70, -106, 100, -104, 128);
    c.bezierCurveTo(-84, 120, -60, 132, -30, 129); c.bezierCurveTo(0, 126, 30, 135, 60, 129);
    c.bezierCurveTo(80, 124, 92, 122, 104, 128); c.bezierCurveTo(106, 100, 97, 70, 96, 36);
    c.bezierCurveTo(94, -22, 62, -58, 38, -86); c.closePath();
  }), juta, 7);
  c.beginPath(); nelSacco(() => { c.moveTo(-40, -86); c.quadraticCurveTo(0, -76, 40, -86); })();
  c.lineWidth = 15; c.strokeStyle = INK; c.stroke(); c.lineWidth = 6; c.strokeStyle = COLORI.limone[0]; c.stroke();
  c.beginPath(); nelSacco(() => {
    c.moveTo(-20, -66); c.quadraticCurveTo(-30, -44, -26, -22); c.moveTo(2, -64); c.quadraticCurveTo(0, -44, 6, -28);
    c.moveTo(24, -66); c.quadraticCurveTo(36, -50, 38, -32); c.moveTo(-84, 96); c.quadraticCurveTo(-70, 104, -62, 118);
  })(); c.lineWidth = 4; c.strokeStyle = INK; c.stroke();
  sagoma(c, posa(c, 372, 250, .34, () => tracciatoIn(c, -22, -19, 44, 38, 7)), matita(c, "limone"), 4);
  c.beginPath(); posa(c, 372, 250, .34, () => { [[-22, -8, -30, -8], [-22, 8, -30, 8], [22, -8, 30, -8], [22, 8, 30, 8], [-8, -19, -8, -27], [8, 19, 8, 27]].forEach(([x0, y0, x1, y1]) => { c.moveTo(x0, y0); c.lineTo(x1, y1); }); })();
  c.lineWidth = 3.5; c.stroke();

  // il cappotto, piegato in avanti, con la cintura e l'orlo di pelliccia
  const cappotto = () => {
    c.moveTo(592, 196); c.bezierCurveTo(530, 204, 476, 256, 474, 312); c.lineTo(630, 364);
    c.bezierCurveTo(678, 332, 682, 262, 646, 218); c.bezierCurveTo(632, 204, 612, 196, 592, 196); c.closePath();
  };
  sagoma(c, cappotto, rosso, 7);
  c.save(); c.beginPath(); cappotto(); c.clip();
  c.beginPath(); c.moveTo(452, 251); c.lineTo(694, 333); c.lineWidth = 24; c.strokeStyle = INK; c.stroke();
  c.restore();
  sagoma(c, posa(c, 636, 314, .33, () => tracciatoIn(c, -17, -19, 34, 38, 8)), COLORI.limone[0], 5);
  sagoma(c, posa(c, 552, 338, .322, () => tracciatoIn(c, -84, -16, 168, 32, 16)), bianco, 6);
  // la corda del sacco, che passa sopra la spalla
  c.beginPath(); c.moveTo(482, 138); c.quadraticCurveTo(566, 126, 616, 192);
  c.lineWidth = 13; c.strokeStyle = INK; c.stroke(); c.lineWidth = 5; c.strokeStyle = COLORI.limone[0]; c.stroke();
  // il braccio, che sale verso il viso
  arto(c, [[604, 242], [700, 318], [729, 228]], 25, rosso);
  // la testa di profilo, protesa in avanti: faccia, barba, baffo, naso, occhio
  c.save(); c.translate(6, -6);
  sagoma(c, () => c.arc(648, 146, 52, 0, 7), COLORI.pesca[1], 6);
  sagoma(c, () => {
    c.moveTo(598, 136); c.bezierCurveTo(588, 184, 606, 230, 650, 232); c.bezierCurveTo(690, 234, 714, 210, 706, 176);
    c.bezierCurveTo(690, 184, 668, 182, 652, 174); c.bezierCurveTo(630, 166, 612, 152, 598, 136); c.closePath();
  }, bianco, 6);
  sagoma(c, () => c.ellipse(680, 180, 27, 12, .22, 0, 7), bianco, 5);
  sagoma(c, () => c.arc(704, 160, 13, 0, 7), COLORI.corallo[0], 5);
  // l'espressione da «shh»: l'occhio sgranato che sbircia verso casa, il sopracciglio alzato, la bocca a «o»
  sagoma(c, () => c.ellipse(675, 152, 11.5, 13.5, 0, 0, 7), "#fff", 4);
  c.fillStyle = INK; c.beginPath(); c.arc(669.5, 154, 6, 0, 7); c.fill();
  sagoma(c, () => c.ellipse(679, 130, 15, 6.5, -.34, 0, 7), bianco, 4);
  c.fillStyle = INK; c.beginPath(); c.ellipse(696, 205, 5, 6, 0, 0, 7); c.fill();
  // il cappello, con la punta che ricade dietro
  c.translate(0, -8);
  sagoma(c, () => {
    c.moveTo(702, 108); c.bezierCurveTo(704, 60, 670, 34, 628, 36); c.bezierCurveTo(578, 38, 542, 62, 534, 106);
    c.bezierCurveTo(542, 116, 556, 114, 562, 104); c.bezierCurveTo(570, 86, 584, 82, 592, 90); c.lineTo(590, 114); c.closePath();
  }, rosso, 6);
  sagoma(c, () => c.arc(542, 114, 19, 0, 7), bianco, 5);
  sagoma(c, posa(c, 648, 106, .02, () => tracciatoIn(c, -62, -16, 124, 32, 16)), bianco, 6);
  c.restore();
  // l'indice sul naso: una mano piccola, che lascia vedere il viso e non supera gli stivali
  guanto(c, 729, 221, -3, "menta", { dito: true, lato: 1, scala: .7 });
  // «shh», in un fumetto
  unione(c, [() => c.ellipse(812, 84, 72, 42, 0, 0, 7), () => { c.moveTo(772, 108); c.lineTo(756, 150); c.lineTo(802, 120); c.closePath(); }], bianco, 5);
  font(c, 800, 42, F_TIT); c.fillStyle = INK; c.textBaseline = "alphabetic"; c.textAlign = "center";
  c.fillText("shh…", 812, 98); c.textAlign = "left";
  c.restore();
}
function tracciatoIn(c, x, y, w, h, r) {
  c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}
// Il maglione con le renne, nel riquadro delle vignette (il colletto è a x 450, y 70; l'orlo a y 350). Lo usano la
// copertina e la vignetta animata dei reel (verticale.js), che spegne e accende le lucine e il naso.
function maglioneRenne(c, { luci = [], naso = true } = {}) {
  const verde = matita(c, "menta");
  sagoma(c, () => { c.moveTo(352, 96); c.lineTo(214, 236); c.lineTo(268, 286); c.lineTo(352, 206); c.closePath(); }, verde, 7);
  sagoma(c, () => { c.moveTo(548, 96); c.lineTo(686, 236); c.lineTo(632, 286); c.lineTo(548, 206); c.closePath(); }, verde, 7);
  sagoma(c, () => { c.moveTo(214, 236); c.lineTo(268, 286); c.lineTo(250, 304); c.lineTo(196, 254); c.closePath(); }, COLORI.limone[0], 6);
  sagoma(c, () => { c.moveTo(686, 236); c.lineTo(632, 286); c.lineTo(650, 304); c.lineTo(704, 254); c.closePath(); }, COLORI.limone[0], 6);
  sagoma(c, () => {
    c.moveTo(340, 84); c.lineTo(404, 70); c.bezierCurveTo(424, 104, 476, 104, 496, 70); c.lineTo(560, 84);
    c.lineTo(566, 350); c.lineTo(334, 350); c.closePath();
  }, verde, 7);
  sagoma(c, () => { c.moveTo(404, 70); c.bezierCurveTo(424, 104, 476, 104, 496, 70); c.bezierCurveTo(478, 84, 422, 84, 404, 70); c.closePath(); }, COLORI.limone[0], 5);
  // la greca a zig zag, in un colore che non c'entra
  c.save(); c.beginPath(); c.rect(338, 100, 226, 250); c.clip();
  [[118, "corallo"], [296, "lilla"]].forEach(([y, t]) => {
    c.beginPath(); c.moveTo(330, y + 18);
    for (let x = 330, su = true; x <= 580; x += 21, su = !su) c.lineTo(x, y + (su ? 0 : 18));
    c.lineWidth = 13; c.strokeStyle = INK; c.stroke(); c.lineWidth = 7; c.strokeStyle = COLORI[t][0]; c.stroke();
  });
  c.restore();
  // la renna: corna, orecchie, muso, occhi storti e il naso che si accende
  c.lineWidth = 6; c.strokeStyle = INK;
  [[-1, 418], [1, 482]].forEach(([d, x]) => {
    c.beginPath(); c.moveTo(x, 176); c.lineTo(x + d * 22, 142); c.moveTo(x + d * 8, 164); c.lineTo(x + d * 34, 160);
    c.moveTo(x + d * 15, 152); c.lineTo(x + d * 4, 134); c.stroke();
  });
  sagoma(c, () => c.ellipse(404, 196, 18, 10, -.5, 0, 7), matita(c, "pesca"), 5);
  sagoma(c, () => c.ellipse(496, 196, 18, 10, .5, 0, 7), matita(c, "pesca"), 5);
  sagoma(c, () => c.ellipse(450, 226, 44, 52, 0, 0, 7), matita(c, "pesca"), 6);
  [[434, 210, 2], [466, 208, -3]].forEach(([x, y, dx]) => {
    sagoma(c, () => c.arc(x, y, 11, 0, 7), "#fff", 4);
    c.fillStyle = INK; c.beginPath(); c.arc(x + dx + (x < 450 ? 3 : -3), y + 2, 4.5, 0, 7); c.fill();
  });
  sagoma(c, () => c.arc(450, 244, 19, 0, 7), naso ? COLORI.corallo[0] : matita(c, "corallo"), 5);
  if (naso) { c.fillStyle = "#fff"; c.beginPath(); c.arc(443, 237, 5, 0, 7); c.fill(); }
  trattini(c, [[450, 268, 450, 276]], 4);
  c.lineWidth = 4; c.beginPath(); c.arc(450, 266, 14, .5, 2.64); c.stroke();
  [[418, 262], [486, 300], [398, 300], [510, 250]].forEach(([x, y], i) => sagoma(c, () => c.arc(x, y, 7, 0, 7), luci[i] === false ? "#fffdf8" : COLORI[["limone", "cielo", "rosa", "lilla"][i]][0], 3));
}
// Lo scatolo aperto con dentro il regalo sbagliato: il maglione con le renne
function paccoMaglione(c, p) {
  const tinta = COLORI[p.colore] ? p.colore : "rosa", bianco = "#fffdf8";
  // il coperchio, appoggiato dietro
  c.save(); c.translate(690, 330); c.rotate(.42);
  sagoma(c, () => c.rect(-150, -34, 300, 68), matita(c, tinta), 7);
  c.fillStyle = COLORI.limone[0]; c.fillRect(-24, -34, 48, 68); c.lineWidth = 5; c.strokeStyle = INK; c.strokeRect(-24, -34, 48, 68);
  c.restore();
  // la carta velina che esce dallo scatolo
  sagoma(c, () => {
    c.moveTo(226, 330); [[262, 268], [300, 312], [340, 262], [384, 306], [450, 270], [516, 306], [560, 262], [600, 312], [638, 268], [674, 330]].forEach(([x, y]) => c.lineTo(x, y));
    c.closePath();
  }, bianco, 5);
  maglioneRenne(c);
  // lo scatolo davanti, con il nastro e il biglietto
  sagoma(c, () => c.rect(226, 330, 448, 138), matita(c, tinta), 7);
  c.fillStyle = COLORI.limone[0]; c.fillRect(420, 330, 60, 138); c.lineWidth = 5; c.strokeStyle = INK; c.strokeRect(420, 330, 60, 138);
  c.save(); c.translate(118, 392); c.rotate(-.14);
  trattini(c, [[96, -30, 122, -50]], 4);
  sagoma(c, () => tracciatoIn(c, -104, -44, 208, 88, 12), bianco, 5);
  font(c, 700, 26, F_TIT); c.fillStyle = INK; c.textBaseline = "alphabetic"; c.textAlign = "center";
  c.fillText("con affetto,", 0, -4); c.fillText("la zia", 0, 26); c.textAlign = "left";
  c.restore();
  // le lineette dello sgomento
  trattini(c, [[724, 96, 752, 70], [740, 136, 778, 126], [736, 176, 770, 186]], 6);
  font(c, 800, 76, F_TIT); c.fillStyle = INK; c.fillText("?!", 792, 120);
}

// Etichetta della rubrica in alto: l'unico numero di pagina è quello in basso a destra
function etichettaAlto(c, p, col) {
  const l = layout(p);
  if (A_MANO.includes(l)) return pillola(c, rubrica(p), xSinistra(l), 64,
    { px: 26, fondo: l === "quadretti" ? "#fff" : col[1] });
  if (l === "poster") pillola(c, rubrica(p), 80, 64, { px: 26, fondo: INK, colore: "#fff" });
  else pillola(c, rubrica(p), l === "quaderno" ? 100 : 80, 64, { px: 26, fondo: l === "riquadro" || l === "rivista" ? "#fff" : col[0] });
}

// Bambino e adulta che giocano con le bolle di sapone, e lo sguardo che si incontra (un tratteggio lilla con una
// stellina): la copertina del post sul contatto oculare. Le figure hanno le proporzioni di quella dei reel (testa
// grande appoggiata sul busto, braccia a tubo). Riquadro 900×640.
function vgViso(c, e, adulto) {
  const carta = "#fffdf8", tra = (a, b, k) => a + (b - a) * k;
  c.lineJoin = "round"; c.lineCap = "round"; c.strokeStyle = INK;
  const capelli = e.capelli !== false;                 // false: li copre un cappello (il pizzaiolo)
  if (adulto && capelli) sagoma(c, () => c.arc(34, -132, 40, 0, 7), matita(c, "pesca"), 6);          // la crocchia
  [-1, 1].forEach(d => sagoma(c, () => c.ellipse(d * 108, 8, 17, 27, 0, 0, 7), carta, 6));
  sagoma(c, () => c.ellipse(0, 0, 108, 118, 0, 0, 7), carta, 7);
  c.lineWidth = 6; c.beginPath();
  if (!capelli) { /* niente */ }
  else if (adulto) { c.moveTo(-96, -52); c.quadraticCurveTo(-40, -70, 10, -112); c.quadraticCurveTo(50, -74, 100, -44); }
  else { c.moveTo(-40, -110); c.quadraticCurveTo(-14, -152, 16, -124); c.moveTo(-8, -116); c.quadraticCurveTo(22, -160, 50, -118); }
  c.stroke();
  const oy = -18, r = 17, st = e.stretto || 0;
  [-1, 1].forEach(d => {
    const x = d * 42;
    const occhio = () => { c.beginPath(); c.arc(x, oy, r, Math.PI, 0); c.quadraticCurveTo(x + r, oy + r * tra(.55, .1, st), x + r * .6, oy + r * tra(.8, .34, st));
      c.quadraticCurveTo(x, oy + r * tra(1.2, 0, st), x - r * .6, oy + r * tra(.8, .34, st)); c.quadraticCurveTo(x - r, oy + r * tra(.55, .1, st), x - r, oy); c.closePath(); };
    occhio(); c.fillStyle = "#fff"; c.fill();
    c.save(); occhio(); c.clip(); c.beginPath(); c.arc(x + e.guarda[0], oy + e.guarda[1], 7.5, 0, 7); c.fillStyle = INK; c.fill(); c.restore();
    occhio(); c.lineWidth = 5; c.stroke();
    c.lineWidth = 7; c.beginPath(); c.moveTo(x + d * 25, oy - e.ciglia); c.quadraticCurveTo(x, oy - e.ciglia - 5, x - d * 21, oy - e.ciglia); c.stroke();
  });
  if (e.ride) {
    const bocca = () => { c.beginPath(); c.moveTo(-36, 42); c.quadraticCurveTo(0, 50, 36, 42); c.bezierCurveTo(32, 100, -32, 100, -36, 42); c.closePath(); };
    bocca(); c.fillStyle = INK; c.fill();
    c.save(); bocca(); c.clip(); c.beginPath(); c.ellipse(0, 92, 20, 13, 0, 0, 7); c.fillStyle = COLORI.rosa[0]; c.fill(); c.restore();
    bocca(); c.lineWidth = 6; c.stroke();
  } else if (e.bocca !== false) { c.lineWidth = 6; c.beginPath(); c.moveTo(-27, 46); c.quadraticCurveTo(0, 72, 27, 46); c.stroke(); }
}
// p = { x, y: centro della testa; k: scala; adulto; maglia; e: viso; mani: [sinistra, destra], ognuna { x, y: il polso;
// g: gradi della mano; h: lunghezza dell'avambraccio; fuori } oppure null (appoggiata sul piano) }. Disegna busto e
// braccia, e restituisce chi disegna le mani e la testa, da chiamare dopo gli oggetti.
function vgPersona(c, p, terra) {
  const carta = "#fffdf8", gl = (terra - p.y) / p.k, u = g => [Math.sin(g * Math.PI / 180), -Math.cos(g * Math.PI / 180)];
  const mani = [-1, 1].map((d, j) => {
    const m = p.mani && p.mani[j];
    if (!m) return { x: d * 236, y: gl - 78, g: 180 - d * 5, ex: d * 268, ey: Math.max(232, gl - 256) };
    const x = (m.x - p.x) / p.k, y = (m.y - p.y) / p.k, v = u(m.g), h = m.h || 120;
    return { x, y, g: m.g, ex: x - v[0] * h + d * (m.fuori || 0), ey: y - v[1] * h };
  });
  const dentro = f => { c.save(); c.translate(p.x, p.y); c.scale(p.k, p.k); f(); c.restore(); };
  dentro(() => {
    c.lineJoin = "round"; c.lineCap = "round";
    c.save(); c.beginPath(); c.rect(-200, 100, 400, gl - 100); c.clip();
    c.beginPath(); tracciatoIn(c, -152, 150, 304, gl - 50, 78); c.fillStyle = carta; c.fill();
    if (p.maglia) { c.fillStyle = matita(c, p.maglia); c.fill(); }
    c.lineWidth = 7; c.strokeStyle = INK; c.stroke(); c.restore();
    trattini(c, [[-42, 154, 0, 198], [0, 198, 42, 154]], 6);
    if (p.adulto) {                                      // il cartellino al collo
      trattini(c, [[-34, 164, -8, 262], [34, 164, 8, 262]], 4);
      sagoma(c, () => tracciatoIn(c, -34, 258, 68, 84, 10), matita(c, "lilla"), 5);
      trattini(c, [[-16, 300, 16, 300], [-16, 318, 8, 318]], 4);
    }
    mani.forEach((m, j) => {                             // il braccio: un tubo a contorni dalla spalla al polso
      const d = j ? 1 : -1, v = u(m.g);
      const via = () => { c.beginPath(); c.moveTo(d * 118, 180); c.quadraticCurveTo(m.ex, m.ey, m.x - v[0] * 8, m.y - v[1] * 8); };
      via(); c.lineWidth = 42; c.strokeStyle = INK; c.stroke(); via(); c.lineWidth = 29; c.strokeStyle = carta; c.stroke();
    });
  });
  return {
    mano: j => dentro(() => {                            // una mano a manopola, palmo e pollice in una sagoma sola
      const m = mani[j], lato = (Math.cos(m.g * Math.PI / 180) > 0 ? -1 : 1) * (j ? 1 : -1);
      c.save(); c.translate(m.x, m.y); c.rotate(m.g * Math.PI / 180);
      unione(c, [() => c.ellipse(lato * 25, -30, 10, 18, lato * .45, 0, 7), () => tracciatoIn(c, -25, -62, 50, 66, 21)], carta, 6.5);
      c.restore();
    }),
    testa: () => dentro(() => { c.scale(1.18, 1.18); vgViso(c, p.e, p.adulto); }),
    occhio: d => [p.x + p.k * 1.18 * d * 42, p.y + p.k * 1.18 * -18],
  };
}
function vgBolla(c, x, y, r, tinta) {
  c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = "rgba(255,255,255,.75)"; c.fill();
  c.save(); c.globalAlpha *= .8; c.fillStyle = matita(c, tinta, false); c.fill(); c.restore();
  c.lineWidth = Math.max(3.5, r * .11); c.strokeStyle = INK; c.stroke();
  c.lineWidth = Math.max(3, r * .1); c.strokeStyle = "#fff"; c.beginPath(); c.arc(x, y, r * .62, Math.PI * 1.08, Math.PI * 1.42); c.stroke();
}
function bolleSguardo(c) {
  const TERRA = 1150;
  c.save(); c.scale(.927, .927); c.translate(-34, -462);
  const b = vgPersona(c, { x: 286, y: 790, k: .7, maglia: "menta", e: { guarda: [10, -6], ciglia: 54, stretto: .5, ride: true },
    mani: [{ x: 112, y: 770, g: -8, h: 130 }, null] }, TERRA);
  const a = vgPersona(c, { x: 772, y: 640, k: .82, adulto: true, e: { guarda: [-10, 6], ciglia: 42 },
    mani: [{ x: 580, y: 980, g: -14, h: 46, fuori: 26 }, null] }, TERRA);
  linea(c, [[70, TERRA], [1010, TERRA]], 6);
  // il flacone sul piano e la bacchetta nella mano dell'adulta
  sagoma(c, () => tracciatoIn(c, 760, TERRA - 102, 68, 104, 16), matita(c, "cielo"), 6);
  sagoma(c, () => tracciatoIn(c, 770, TERRA - 132, 48, 32, 8), matita(c, "limone"), 6);
  c.save(); c.translate(580, 940); c.rotate(-.2); c.lineCap = "round";
  [[15, INK], [6, MATITA.rosa]].forEach(([sp, col]) => {
    c.lineWidth = sp; c.strokeStyle = col;
    c.beginPath(); c.moveTo(0, 26); c.lineTo(0, -92); c.stroke(); c.beginPath(); c.arc(0, -132, 40, 0, 7); c.stroke();
  });
  c.restore();
  b.mano(1); a.mano(0); a.mano(1); b.testa(); a.testa();
  // lo sguardo, da occhio a occhio
  const A = b.occhio(1), B = a.occhio(-1); A[0] += 22; B[0] -= 24;
  c.save(); c.setLineDash([16, 15]); c.lineCap = "round"; c.lineWidth = 8; c.strokeStyle = MATITA.lilla;
  c.beginPath(); c.moveTo(...A); c.lineTo(...B); c.stroke(); c.restore();
  [[452, 716, 40, "cielo"], [372, 632, 28, "rosa"], [498, 598, 46, "lilla"], [226, 668, 30, "limone"], [596, 640, 30, "menta"],
    [96, 690, 36, "cielo"], [56, 820, 22, "rosa"]].forEach(q => vgBolla(c, ...q));
  b.mano(0);
  // la stellina, dove gli sguardi si incontrano
  c.save(); c.translate((A[0] + B[0]) / 2, (A[1] + B[1]) / 2); c.rotate(.3);
  sagoma(c, () => { for (let i = 0; i < 8; i++) { const g = i * Math.PI / 4, q = i % 2 ? 13 : 34; c.lineTo(Math.cos(g) * q, Math.sin(g) * q); } c.closePath(); }, COLORI.limone[0], 5);
  c.restore();
  c.restore();
}

// In pizzeria: chi ordina e il pizzaiolo che porge la margherita sulla pala. È la copertina del N°1 della serie
// «Operanti verbali» («Una margherita, grazie»): la conseguenza arriva attraverso un'altra persona. Le figure sono
// quelle di bolleSguardo (vgPersona). Riquadro 900×430.
function vgMargherita(c, x, y, rx, ry) {
  sagoma(c, () => c.ellipse(x, y, rx, ry, 0, 0, 7), matita(c, "pesca"), 6);                       // il cornicione
  sagoma(c, () => c.ellipse(x, y - ry * .03, rx * .8, ry * .72, 0, 0, 7), matita(c, "corallo"), 4);   // il pomodoro
  [[-.46, -.12, .2], [.1, -.36, .17], [.44, .1, .2], [-.12, .3, .19]].forEach(([dx, dy, r]) =>     // la mozzarella
    sagoma(c, () => c.ellipse(x + dx * rx, y + dy * ry, r * rx, r * ry * 1.25, 0, 0, 7), "#fffdf8", 3.5));
  [[-.14, -.08, -.5], [.24, .34, .6], [.56, -.2, .3]].forEach(([dx, dy, g]) =>                     // il basilico
    sagoma(c, posa(c, x + dx * rx, y + dy * ry, g, () => c.ellipse(0, 0, rx * .1, ry * .17, 0, 0, 7)), COLORI.menta[0], 3));
}
function ordinePizza(c) {
  const TERRA = 418, carta = "#fffdf8";
  const cl = vgPersona(c, { x: 166, y: 204, k: .5, maglia: "cielo", e: { guarda: [10, 0], ciglia: 52, ride: true },
    mani: [null, { x: 306, y: 244, g: 22, h: 84 }] }, TERRA);
  const pz = vgPersona(c, { x: 722, y: 196, k: .55, e: { guarda: [-10, 4], ciglia: 44, capelli: false, bocca: false },
    mani: [{ x: 606, y: 330, g: -86, h: 64 }, null] }, TERRA);
  linea(c, [[30, TERRA], [870, TERRA]], 6);
  // la giacca del pizzaiolo: due file di bottoni
  [-1, 1].forEach(d => [0, 1, 2].forEach(i => sagoma(c, () => c.arc(722 + d * 20, 318 + i * 34, 5.5, 0, 7), INK, 0)));
  // la pala con la margherita, e il fumo
  [[18, INK], [8, COLORI.limone[0]]].forEach(([sp, col]) => { c.lineWidth = sp; c.strokeStyle = col; c.beginPath(); c.moveTo(644, 334); c.lineTo(520, 326); c.stroke(); });
  sagoma(c, () => c.ellipse(432, 328, 134, 52, 0, 0, 7), matita(c, "limone"), 6);
  vgMargherita(c, 432, 319, 108, 39);
  c.lineWidth = 4.5; c.strokeStyle = INK;                   // il fumo: tre riccioli
  [[388, 258, -1], [432, 250, 1], [476, 258, -1]].forEach(([x, y, d]) => { c.beginPath(); c.moveTo(x, y); c.bezierCurveTo(x + d * 16, y - 14, x - d * 16, y - 26, x, y - 40); c.stroke(); });
  // il fumetto di chi ordina, con dentro lo spicchio
  unione(c, [() => tracciatoIn(c, 262, 28, 168, 110, 30), () => { c.moveTo(286, 130); c.lineTo(250, 170); c.lineTo(324, 134); c.closePath(); }], carta, 5.5);
  sagoma(c, () => { c.moveTo(310, 60); c.quadraticCurveTo(346, 46, 382, 60); c.lineTo(346, 122); c.closePath(); }, matita(c, "corallo"), 4.5);
  c.lineWidth = 11; c.strokeStyle = INK; c.beginPath(); c.moveTo(310, 60); c.quadraticCurveTo(346, 46, 382, 60); c.stroke();
  c.lineWidth = 5; c.strokeStyle = MATITA.pesca; c.beginPath(); c.moveTo(310, 60); c.quadraticCurveTo(346, 46, 382, 60); c.stroke();
  [[334, 76], [356, 84], [346, 102]].forEach(([x, y]) => sagoma(c, () => c.arc(x, y, 5.5, 0, 7), carta, 3));
  cl.mano(1); pz.mano(0); pz.mano(1); cl.mano(0); cl.testa(); pz.testa();
  // il cappello e i baffi del pizzaiolo, nelle misure della testa
  c.save(); c.translate(722, 196); c.scale(.55 * 1.18, .55 * 1.18);
  unione(c, [() => c.arc(-58, -176, 48, 0, 7), () => c.arc(0, -200, 58, 0, 7), () => c.arc(58, -176, 48, 0, 7), () => c.rect(-80, -170, 160, 60)], carta, 6);
  sagoma(c, () => tracciatoIn(c, -90, -132, 180, 46, 12), carta, 6.5);
  c.lineWidth = 15; c.strokeStyle = INK; c.lineCap = "round";
  [-1, 1].forEach(d => { c.beginPath(); c.moveTo(d * 5, 34); c.quadraticCurveTo(d * 30, 46, d * 54, 24); c.stroke(); });
  c.restore();
}

// «Qui prende!»: affacciato alla finestra, il braccio fuori e in alto, il telefono che finalmente ha campo. È un
// comportamento nuovo, nato per tentativi, e resta perché lì il telefono prende. La figura è quella di bolleSguardo
// (vgPersona), da adulto: i capelli con la riga e la tazzina sul davanzale. Riquadro 900×440.
function vgTacche(c, x, y, piene, k = 1) {       // le quattro tacche del segnale, da (x, y) in basso a sinistra
  [0, 1, 2, 3].forEach(i => sagoma(c, () => tracciatoIn(c, x + i * 17 * k, y - (14 + i * 11) * k, 12 * k, (14 + i * 11) * k, 3 * k), piene ? COLORI.menta[0] : "#fffdf8", 4));
}
function quiPrende(c) {
  const carta = "#fffdf8", FONDO = 430, PIANO = 330, X = 600, Y = 168, K = .5;
  const riquadro = () => tracciatoIn(c, 8, 10, 884, FONDO - 10, 30);
  c.beginPath(); riquadro(); c.fillStyle = carta; c.fill();
  c.save(); c.beginPath(); riquadro(); c.clip();
  // il muro: qualche mattone
  trattini(c, [[52, 236, 118, 236], [206, 284, 276, 284], [92, 348, 168, 348], [286, 392, 352, 392], [776, 250, 846, 250], [806, 322, 866, 322], [748, 392, 800, 392]], 4);
  // la finestra: il vano in ombra, le tende, il telaio
  const vano = () => c.rect(420, 40, 280, PIANO - 40);
  sagoma(c, vano, matita(c, "lilla"), 0);
  c.save(); c.beginPath(); vano(); c.clip();
  sagoma(c, () => { c.moveTo(416, 36); c.lineTo(540, 36); c.quadraticCurveTo(520, 110, 416, 146); c.closePath(); }, matita(c, "rosa"), 5);
  sagoma(c, () => { c.moveTo(704, 36); c.lineTo(580, 36); c.quadraticCurveTo(600, 110, 704, 146); c.closePath(); }, matita(c, "rosa"), 5);
  c.restore();
  sagoma(c, vano, null, 7);
  // chi telefona: una mano sul davanzale, l'altra fuori dalla finestra col telefono
  const chi = vgPersona(c, { x: X, y: Y, k: K, maglia: "menta", e: { guarda: [8, -8], ciglia: 42, ride: true, capelli: false },
    mani: [null, { x: 750, y: 126, g: 12, h: 96 }] }, PIANO);
  sagoma(c, () => tracciatoIn(c, 398, PIANO, 324, 28, 10), carta, 6.5);          // il davanzale
  // la tazzina, col suo fumo
  c.lineWidth = 5; c.strokeStyle = INK; c.beginPath(); c.arc(434, 308, 11, Math.PI * .5, Math.PI * 1.5); c.stroke();
  sagoma(c, () => tracciatoIn(c, 434, 288, 36, 42, 7), carta, 5);
  c.fillStyle = COLORI.corallo[0]; c.fillRect(436.5, 300, 31, 10); trattini(c, [[436, 300, 468, 300], [436, 310, 468, 310]], 3.5);
  c.lineWidth = 4; c.strokeStyle = INK;
  [[444, -1], [460, 1]].forEach(([x, d]) => { c.beginPath(); c.moveTo(x, 278); c.bezierCurveTo(x + d * 9, 270, x - d * 9, 262, x, 252); c.stroke(); });
  // il telefono, con le tacche piene e la stellina
  c.save(); c.translate(758, 70); c.rotate(.2);
  sagoma(c, () => tracciatoIn(c, -27, -50, 54, 100, 12), INK, 0);
  sagoma(c, () => tracciatoIn(c, -20, -40, 40, 72, 6), matita(c, "cielo"), 0);
  c.restore();
  chi.mano(1); chi.mano(0); chi.testa();
  // i capelli da adulto: una calotta con la riga da una parte
  c.save(); c.translate(X, Y); c.scale(K * 1.18, K * 1.18);
  sagoma(c, () => { c.ellipse(0, -4, 116, 126, 0, Math.PI * 1.11, Math.PI * 1.89); c.lineTo(100, -48); c.quadraticCurveTo(34, -84, -36, -96);
    c.quadraticCurveTo(-66, -84, -100, -48); c.closePath(); }, matita(c, "pesca"), 9);
  c.restore();
  vgTacche(c, 806, 98, true, 1.1);
  c.save(); c.translate(852, 128); c.rotate(.3);
  sagoma(c, () => { for (let i = 0; i < 8; i++) { const g = i * Math.PI / 4, q = i % 2 ? 9 : 23; c.lineTo(Math.cos(g) * q, Math.sin(g) * q); } c.closePath(); }, COLORI.limone[0], 4.5);
  c.restore();
  // il fumetto
  unione(c, [() => tracciatoIn(c, 30, 52, 344, 112, 40), () => { c.moveTo(326, 148); c.lineTo(514, 208); c.lineTo(366, 112); c.closePath(); }], carta, 5.5);
  font(c, 800, 52, F_TIT); c.fillStyle = INK; c.textBaseline = "middle"; c.textAlign = "center";
  c.fillText("Qui prende!", 202, 110); c.textAlign = "left"; c.textBaseline = "alphabetic";
  c.restore();
  c.beginPath(); riquadro(); c.lineWidth = 6.5; c.strokeStyle = INK; c.stroke();
}

// «Da gennaio, palestra»: il 31 dicembre sul divano, la fetta di panettone in mano, il calendario fermo sul 31 e la
// borsa della palestra con la ragnatela tra i manici. È la copertina del post di Capodanno sull'autocontrollo: la
// conseguenza piccola e immediata (il panettone) in mano, quella grande e ritardata per terra. La figura è quella di quiPrende
// (vgPersona, da adulto). Riquadro 900×446.
function vgCanditi(c, punti, r = 5) {     // uvetta e canditi: puntini pieni
  punti.forEach(([x, y], i) => sagoma(c, () => c.arc(x, y, r, 0, 7), i % 2 ? COLORI.corallo[0] : INK, 0));
}
function vgPanettone(c, x, y, k) {        // il panettone intero, con la base in (x, y): il pirottino a pieghe e la cupola
  sagoma(c, () => { c.moveTo(x - 50 * k, y - 46 * k); c.bezierCurveTo(x - 66 * k, y - 120 * k, x + 66 * k, y - 120 * k, x + 50 * k, y - 46 * k); c.closePath(); }, matita(c, "pesca"), 5.5);
  vgCanditi(c, [[x - 22 * k, y - 70 * k], [x + 4 * k, y - 86 * k], [x + 26 * k, y - 66 * k]], 4.5 * k);
  sagoma(c, () => { c.moveTo(x - 46 * k, y); c.lineTo(x - 52 * k, y - 50 * k); c.lineTo(x + 52 * k, y - 50 * k); c.lineTo(x + 46 * k, y); c.closePath(); }, matita(c, "limone"), 5.5);
  trattini(c, [-26, 0, 26].map(d => [x + d * k, y - 6, x + d * 1.1 * k, y - 46 * k]), 3.5);
}
function daGennaio(c) {
  const carta = "#fffdf8", TERRA = 432, SEDUTA = 322, X = 400, Y = 152, K = .5, tela = matita(c, "lilla");
  linea(c, [[30, TERRA], [870, TERRA]], 6);
  // il calendario al muro, fermo sul 31
  c.save(); c.translate(740, 112); c.rotate(.05);
  trattini(c, [[0, -96, 0, -74]], 4); sagoma(c, () => c.arc(0, -98, 6, 0, 7), INK, 0);
  sagoma(c, () => tracciatoIn(c, -68, -76, 136, 156, 12), carta, 6);
  c.save(); c.beginPath(); tracciatoIn(c, -68, -76, 136, 156, 12); c.clip();
  c.fillStyle = COLORI.corallo[0]; c.fillRect(-68, -76, 136, 46); trattini(c, [[-68, -30, 68, -30]], 5); c.restore();
  sagoma(c, () => tracciatoIn(c, -68, -76, 136, 156, 12), null, 6);
  c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
  font(c, 800, 21, F_TIT); c.fillText("DICEMBRE", 0, -52);
  font(c, 800, 88, F_TIT); c.fillText("31", 0, 28);
  c.textAlign = "left"; c.textBaseline = "alphabetic";
  c.restore();
  // il divano: prima lo schienale, poi chi ci sta seduto, poi cuscino e braccioli
  [[218, 0], [556, 0]].forEach(([x]) => sagoma(c, () => c.rect(x, TERRA - 26, 26, 24), INK, 0));
  sagoma(c, () => tracciatoIn(c, 196, 176, 408, 220, 44), tela, 7);
  const chi = vgPersona(c, { x: X, y: Y, k: K, maglia: "menta", e: { guarda: [9, -3], ciglia: 44, ride: true, capelli: false },
    mani: [null, { x: 536, y: 250, g: 20, h: 84 }] }, SEDUTA);
  sagoma(c, () => tracciatoIn(c, 232, SEDUTA, 336, 88, 20), tela, 7);
  [164, 548].forEach(x => sagoma(c, () => tracciatoIn(c, x, 262, 88, 148, 34), tela, 7));
  // le gambe del pigiama che scendono dal cuscino, e le pantofole
  [356, 444].forEach(x => { arto(c, [[x, 330], [x, 404]], 30, matita(c, "menta")); sagoma(c, () => tracciatoIn(c, x - 24, 398, 62, 32, 15), matita(c, "corallo"), 5.5); });
  // la fetta di panettone: la mollica coi canditi, la crosta in cima e un morso
  c.save(); c.translate(556, 184); c.rotate(.22); c.scale(1.22, 1.22);
  sagoma(c, () => { c.moveTo(-27, 46); c.lineTo(-25, -22); c.lineTo(22, -22); c.arc(32, -2, 16, Math.PI * 1.36, Math.PI * .72, true); c.lineTo(27, 46); c.closePath(); }, matita(c, "limone"), 5.5);
  sagoma(c, () => { c.moveTo(-29, -20); c.bezierCurveTo(-34, -62, 34, -62, 25, -20); c.closePath(); }, matita(c, "pesca"), 5.5);
  vgCanditi(c, [[-10, -2], [6, 16], [-12, 26]], 4.5);
  c.restore();
  chi.mano(1); chi.mano(0); chi.testa();
  c.save(); c.translate(X, Y); c.scale(K * 1.18, K * 1.18);       // i capelli da adulto, come in quiPrende
  sagoma(c, () => { c.ellipse(0, -4, 116, 126, 0, Math.PI * 1.11, Math.PI * 1.89); c.lineTo(100, -48); c.quadraticCurveTo(34, -84, -36, -96);
    c.quadraticCurveTo(-66, -84, -100, -48); c.closePath(); }, matita(c, "pesca"), 9);
  c.restore();
  // il tavolino col panettone
  trattini(c, [[84, 372, 84, TERRA], [60, TERRA, 108, TERRA]], 7);
  sagoma(c, () => tracciatoIn(c, 22, 352, 124, 20, 9), carta, 6);
  sagoma(c, () => c.ellipse(84, 350, 56, 9, 0, 0, 7), carta, 5);
  vgPanettone(c, 84, 346, .92);
  // la borsa della palestra: tra i manici, la ragnatela
  const mx = 752, my = 352, mr = 50;
  c.lineWidth = 3; c.strokeStyle = INK;
  [200, 232, 270, 308, 340].forEach(g => { const a = g * Math.PI / 180; c.beginPath(); c.moveTo(mx, my); c.lineTo(mx + Math.cos(a) * mr, my + Math.sin(a) * mr); c.stroke(); });
  [.36, .68].forEach(q => { c.beginPath();
    [200, 232, 270, 308, 340].forEach((g, i, t) => { const a = g * Math.PI / 180, x = mx + Math.cos(a) * mr * q, y = my + Math.sin(a) * mr * q;
      if (!i) c.moveTo(x, y); else { const b = (g + t[i - 1]) / 2 * Math.PI / 180; c.quadraticCurveTo(mx + Math.cos(b) * mr * q * .8, my + Math.sin(b) * mr * q * .8, x, y); } });
    c.stroke(); });
  [[16, INK], [7, COLORI.limone[0]]].forEach(([sp, col]) => { c.lineWidth = sp; c.strokeStyle = col; c.beginPath(); c.arc(mx, my, mr, Math.PI * 1.04, Math.PI * 1.96); c.stroke(); });
  sagoma(c, () => tracciatoIn(c, 646, 346, 212, 86, 36), matita(c, "cielo"), 7);
  trattini(c, [[676, 366, 828, 366]], 4);
  sagoma(c, () => tracciatoIn(c, 684, 378, 136, 38, 8), carta, 4.5);
  font(c, 800, 23, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
  c.fillText("PALESTRA", 752, 398); c.textAlign = "left"; c.textBaseline = "alphabetic";
}

// «Torno subito»: un'adulta si alza dalla scrivania, il portatile aperto con una mail nuova, la tazza accanto, e indica la
// porta socchiusa della cucina. È la copertina del primo carosello-gioco sulle funzioni: lo stesso gesto, tre funzioni
// possibili, e la scena le lascia aperte tutte (la mail, la porta, la tazza). La figura è quella di quiPrende
// (vgPersona, da adulto), coperta dalla scrivania dalla vita in giù. Riquadro 900×446.
function tornoSubito(c) {
  const carta = "#fffdf8", TERRA = 432, PIANO = 300, X = 452, Y = 168, K = .5;
  linea(c, [[30, TERRA], [870, TERRA]], 6);
  // la porta della cucina, socchiusa: il vano in ombra, l'anta aperta verso dentro, il cartello
  sagoma(c, () => c.rect(700, 92, 150, TERRA - 92), matita(c, "lilla"), 0);
  sagoma(c, () => { c.moveTo(700, 92); c.lineTo(796, 112); c.lineTo(796, TERRA - 10); c.lineTo(700, TERRA); c.closePath(); }, carta, 6);
  sagoma(c, () => c.arc(782, 272, 7, 0, 7), INK, 0);
  sagoma(c, () => c.rect(700, 92, 150, TERRA - 92), null, 7);
  trattini(c, [[688, 84, 862, 84]], 7);
  c.save(); c.translate(748, 176); c.rotate(.06);
  sagoma(c, () => tracciatoIn(c, -40, -22, 80, 44, 8), matita(c, "limone"), 4.5);
  font(c, 800, 17, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
  c.fillText("CUCINA", 0, 1); c.textAlign = "left"; c.textBaseline = "alphabetic";
  c.restore();
  // chi si alza: una mano indica la porta
  const chi = vgPersona(c, { x: X, y: Y, k: K, maglia: "corallo", e: { guarda: [10, -4], ciglia: 42, ride: true, capelli: false },
    mani: [null, { x: 636, y: 150, g: 62, h: 104 }] }, PIANO + 20);
  // la scrivania, davanti: il piano e il fianco fino a terra
  sagoma(c, () => tracciatoIn(c, 196, PIANO, 456, 26, 8), carta, 6.5);
  sagoma(c, () => c.rect(214, PIANO + 26, 420, TERRA - PIANO - 26), matita(c, "pesca"), 6.5);
  sagoma(c, () => tracciatoIn(c, 470, PIANO + 44, 140, 56, 6), carta, 5);                // il cassetto, con la maniglia
  trattini(c, [[516, PIANO + 72, 564, PIANO + 72]], 7);
  // il portatile: lo schermo con la mail nuova e il pallino rosso
  sagoma(c, () => { c.moveTo(214, PIANO); c.lineTo(366, PIANO); c.lineTo(382, PIANO - 10); c.lineTo(198, PIANO - 10); c.closePath(); }, carta, 5);
  sagoma(c, () => tracciatoIn(c, 212, PIANO - 112, 156, 100, 10), INK, 0);
  sagoma(c, () => tracciatoIn(c, 222, PIANO - 102, 136, 80, 5), matita(c, "cielo"), 0);
  sagoma(c, () => tracciatoIn(c, 262, PIANO - 82, 56, 38, 4), carta, 4.5);
  c.lineWidth = 4; c.strokeStyle = INK; c.beginPath(); c.moveTo(264, PIANO - 80); c.lineTo(290, PIANO - 60); c.lineTo(316, PIANO - 80); c.stroke();
  sagoma(c, () => c.arc(318, PIANO - 82, 13, 0, 7), COLORI.corallo[0], 4);
  font(c, 800, 18, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
  c.fillText("1", 318, PIANO - 81); c.textAlign = "left"; c.textBaseline = "alphabetic";
  // la tazza, col suo fumo
  c.lineWidth = 5; c.strokeStyle = INK; c.beginPath(); c.arc(606, PIANO - 22, 12, -Math.PI * .5, Math.PI * .5); c.stroke();
  sagoma(c, () => tracciatoIn(c, 562, PIANO - 46, 40, 46, 8), matita(c, "menta"), 5);
  c.lineWidth = 4;
  [[574, -1], [590, 1]].forEach(([x, d]) => { c.beginPath(); c.moveTo(x, PIANO - 56); c.bezierCurveTo(x + d * 9, PIANO - 64, x - d * 9, PIANO - 72, x, PIANO - 82); c.stroke(); });
  chi.mano(1); chi.testa();
  c.save(); c.translate(X, Y); c.scale(K * 1.18, K * 1.18);       // i capelli da adulto, come in quiPrende
  sagoma(c, () => { c.ellipse(0, -4, 116, 126, 0, Math.PI * 1.11, Math.PI * 1.89); c.lineTo(100, -48); c.quadraticCurveTo(34, -84, -36, -96);
    c.quadraticCurveTo(-66, -84, -100, -48); c.closePath(); }, matita(c, "pesca"), 9);
  c.restore();
  // il fumetto
  unione(c, [() => tracciatoIn(c, 24, 26, 330, 104, 40), () => { c.moveTo(300, 118); c.lineTo(374, 166); c.lineTo(338, 100); c.closePath(); }], carta, 5.5);
  font(c, 800, 48, F_TIT); c.fillStyle = INK; c.textBaseline = "middle"; c.textAlign = "center";
  c.fillText("Torno subito!", 189, 79); c.textAlign = "left"; c.textBaseline = "alphabetic";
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
function carta(c, tinta) {
  c.fillStyle = tinta || "#fffdf8"; c.fillRect(0, 0, W, H);
  c.fillStyle = "rgba(60,40,20,.045)";
  for (let i = 0; i < 900; i++) c.fillRect(caso() * W, caso() * H, 1.6 + caso() * 1.6, 1.6 + caso() * 1.6);
}
// I layout disegnati a mano (bordi mossi, niente ombre piene)
const A_MANO = ["matita", "quadretti", "margini", "grafico", "taccuino", "schedario", "appunto"];
// Dove comincia il testo a sinistra, per ogni impaginazione a mano
function xSinistra(l) { return { margini: 270, grafico: 150, taccuino: 110, schedario: 110, appunto: 120 }[l] || 90; }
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
  mantenimento: { fasi: [[1.4, 1, 1.6, 1.2], [3, 4.6, 5.8, 6.8, 7.4], [7.2, 7.5, 7.1]], nomi: ["Baseline", "Intervento", "Follow-up"] },
  barre: { speciale: true }, scalini: { speciale: true }, tendenza: { speciale: true },
};
const SCHEMI = ["abc", "contingenza4", "selezione", "ciclo", "confronto", "passi", "bilancia",
  "catena", "rispondente", "matrice", "scala_aiuti", "albero", "venn", "linea_tempo"];
const ICONE = ["vero", "falso", "domanda", "attenzione", "idea", "fumetto", "orecchio", "occhio", "mano", "stella",
  "cronometro", "lente", "libro", "persone", "cuore", "bersaglio",
  "avanti", "su", "giu", "calendario", "matita", "chiave", "puzzle", "ingranaggio", "casa", "scuola", "fulmine",
  "documento", "campanella", "stop", "semaforo", "pianta", "checklist", "clessidra", "dado", "ponte", "bandiera",
  "megafono", "pollice", "palla", "mela", "grafico_mini", "punto_elenco"];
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
  libro: "Simbolo: libro", persone: "Simbolo: due persone", cuore: "Simbolo: cuore", bersaglio: "Simbolo: bersaglio",
  mantenimento: "Grafico: mantenimento (follow-up)", barre: "Grafico: barre prima e dopo", scalini: "Grafico: rapporto fisso (pausa e corsa)",
  tendenza: "Grafico: linea di tendenza",
  catena: "Schema: catena di comportamenti", rispondente: "Schema: condizionamento rispondente", matrice: "Schema: rinforzo e punizione",
  scala_aiuti: "Schema: gerarchia degli aiuti", albero: "Schema: decisione sì/no", venn: "Schema: due insiemi", linea_tempo: "Schema: linea del tempo",
  avanti: "Simbolo: freccia avanti", su: "Simbolo: freccia su", giu: "Simbolo: freccia giù", calendario: "Simbolo: calendario",
  matita: "Simbolo: matita", chiave: "Simbolo: chiave", puzzle: "Simbolo: puzzle", ingranaggio: "Simbolo: ingranaggio",
  casa: "Simbolo: casa", scuola: "Simbolo: scuola", fulmine: "Simbolo: fulmine", documento: "Simbolo: documento",
  campanella: "Simbolo: campanella", stop: "Simbolo: stop", semaforo: "Simbolo: semaforo", pianta: "Simbolo: pianta",
  checklist: "Simbolo: lista di controllo", clessidra: "Simbolo: clessidra", dado: "Simbolo: dado", ponte: "Simbolo: ponte",
  bandiera: "Simbolo: bandiera", megafono: "Simbolo: megafono", pollice: "Simbolo: pollice su", palla: "Simbolo: palla",
  mela: "Simbolo: mela", grafico_mini: "Simbolo: piccolo grafico" };
const NOMI_SIMBOLI = Object.fromEntries([["", "Nessun simbolo"], ...ICONE.filter(k => k !== "punto_elenco").map(k => [k, (NOMI_VISIVI[k] || k).replace("Simbolo: ", "")])]);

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
    } else if (tipo === "barre") {
      const v = [[2.2, "Prima"], [7.4, "Dopo"]], bw = pw * .2;
      v.forEach(([q, nome], i) => {
        const bx = px + pw * (.22 + i * .38), top = yv(q);
        rettMosso(c, bx, top, bw, py + ph - top, { fondo: matita(c, i ? nomeColore(col[0]) : "cielo"), bordo: 5 });
        scritta(c, nome, bx + bw / 2, py + ph + 34, { px: 24 });
      });
    } else if (tipo === "scalini") {
      const pts = []; let v = .2, xx = px + 20; const giri = 5, lx = (pw - 40) / giri;
      for (let k = 0; k < giri; k++) {
        pts.push([xx, yv(v)]); xx += lx * .3; pts.push([xx, yv(v)]);     // pausa dopo il rinforzo
        xx += lx * .7; v += 1.5; pts.push([xx, yv(v)]);                 // corsa fino al rapporto
      }
      linea(c, pts, 6);
      for (let k = 1; k <= giri; k++) { const [xa, ya] = pts[k * 3 - 1]; linea(c, [[xa - 10, ya - 22], [xa + 10, ya - 2]], 4); }
      font(c, 600, 21, F_TXT); c.fillStyle = "#6b6676"; c.save(); c.translate(px - 24, py + ph / 2); c.rotate(-Math.PI / 2);
      c.textAlign = "center"; c.fillText("risposte cumulative", 0, 0); c.restore(); c.textAlign = "left";
    } else if (tipo === "tendenza") {
      const v = [1.6, 2.6, 2.1, 3.4, 3.1, 4.4, 4.1, 5.3, 5.2, 6.3];
      tratteggio(c, xs(0, v.length) - 10, yv(1.5), xs(v.length - 1, v.length) + 20, yv(6.7));
      v.forEach((q, i) => punto(c, xs(i, v.length), yv(q), col[0], 10));
      scritta(c, "linea di tendenza", px + pw - 130, yv(6.7) - 26, { px: 22, peso: 600 });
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
  } else if (tipo === "catena") {
    const n = 4, bw = (w - 200) / n, xs = i => x + 70 + i * (bw + 20) + bw / 2;
    for (let i = 0; i < n; i++) {
      casella(xs(i), cy - 30, bw - 20, 100, String(i + 1), ["Prende", "Apre", "Versa", "Chiude"][i], i === n - 1 ? "menta" : nome);
      if (i < n - 1) { c.beginPath(); c.ellipse(xs(i) + bw / 2 + 0, cy - 30, 22, 12, 0, 0, 7); c.lineWidth = 5; c.strokeStyle = INK; c.stroke(); }
    }
    font(c, 600, 22, F_TXT); c.fillStyle = "#3c3846"; c.textBaseline = "alphabetic"; c.fillText("ogni anello fa da segnale per il successivo", x + 70, y + h - 30);
  } else if (tipo === "rispondente") {
    const righeR = [["SN", "nessuna risposta", "cielo", null], ["SN + SI", "RI", "cielo", nome], ["SC", "RC", nome, "menta"]];
    righeR.forEach(([a, b, t1, t2], i) => {
      const yy = y + 70 + i * (h - 110) / 3 + 20;
      casella(x + w * .26, yy, w * .3, 64, a, null, t1);
      freccia(c, x + w * .43, yy, x + w * .56, yy, { spessore: 4 });
      if (t2) casella(x + w * .72, yy, w * .24, 64, b, null, t2);
      else { font(c, 600, 24, F_TXT); c.fillStyle = "#3c3846"; c.textBaseline = "middle"; c.fillText(b, x + w * .6, yy); }
    });
  } else if (tipo === "matrice") {
    const gx = x + 210, gy = y + 80, cw = (w - 260) / 2, ch = (h - 120) / 2;
    [["Rinforzo +", "menta"], ["Punizione +", "rosa"], ["Rinforzo −", "menta"], ["Punizione −", "rosa"]].forEach(([t, tinta], i) => {
      const bx = gx + (i % 2) * cw, by = gy + Math.floor(i / 2) * ch;
      rettMosso(c, bx + 6, by + 6, cw - 12, ch - 12, { fondo: matita(c, tinta), bordo: 5 });
      font(c, 800, 30, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(t, bx + cw / 2, by + ch / 2); c.textAlign = "left";
    });
    font(c, 700, 22, F_TIT); c.fillStyle = INK; c.textBaseline = "middle"; c.textAlign = "center";
    c.fillText("aumenta", gx + cw / 2, gy - 26); c.fillText("diminuisce", gx + cw * 1.5, gy - 26);
    c.textAlign = "right"; c.fillText("si aggiunge", gx - 20, gy + ch / 2); c.fillText("si toglie", gx - 20, gy + ch * 1.5); c.textAlign = "left";
  } else if (tipo === "scala_aiuti") {
    const n = 5, nomi = ["Fisico", "Modello", "Gestuale", "Verbale", "Da solo"], sw = (w - 160) / n;
    for (let i = 0; i < n; i++) {
      const bh = (h - 120) * (n - i) / n, bx = x + 80 + i * sw, by = y + h - 50 - bh;
      rettMosso(c, bx, by, sw - 14, bh, { fondo: matita(c, i === n - 1 ? "menta" : nome), bordo: 5 });
      font(c, 700, 22, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "bottom"; c.fillText(nomi[i], bx + (sw - 14) / 2, by - 8); c.textAlign = "left";
    }
  } else if (tipo === "albero") {
    const rx = x + w / 2, ry = y + 80;
    casella(rx, ry, 200, 70, "?", null, nome);
    [[-1, "Sì", "menta"], [1, "No", "rosa"]].forEach(([d, t, tinta]) => {
      const bx = rx + d * w * .26, by = y + h - 90;
      linea(c, [[rx, ry + 35], [bx, by - 40]], 5);
      scritta(c, t, (rx + bx) / 2 + d * 30, (ry + by) / 2, { px: 26 });
      casella(bx, by, 220, 80, d < 0 ? "A" : "B", null, tinta);
    });
  } else if (tipo === "venn") {
    const r = Math.min(h * .38, w * .2);
    c.save(); c.globalAlpha = .75;
    c.beginPath(); c.arc(x + w / 2 - r * .55, cy, r, 0, 7); c.fillStyle = matita(c, "cielo"); c.fill();
    c.beginPath(); c.arc(x + w / 2 + r * .55, cy, r, 0, 7); c.fillStyle = matita(c, nome); c.fill(); c.restore();
    c.lineWidth = 5; c.strokeStyle = INK;
    mossa(c, Array.from({ length: 25 }, (_, i) => [x + w / 2 - r * .55 + r * Math.cos(i / 24 * 7), cy + r * Math.sin(i / 24 * 7)]), { amp: 2, passo: 30 }); c.stroke();
    mossa(c, Array.from({ length: 25 }, (_, i) => [x + w / 2 + r * .55 + r * Math.cos(i / 24 * 7), cy + r * Math.sin(i / 24 * 7)]), { amp: 2, passo: 30 }); c.stroke();
    scritta(c, "A", x + w / 2 - r * 1.05, cy + 12, { px: 40, peso: 800 }); scritta(c, "B", x + w / 2 + r * 1.05, cy + 12, { px: 40, peso: 800 });
    scritta(c, "A e B", x + w / 2, cy + 10, { px: 26 });
  } else if (tipo === "linea_tempo") {
    const yy = cy + 10;
    freccia(c, x + 60, yy, x + w - 60, yy);
    const tappe = ["Valutazione", "Obiettivi", "Intervento", "Verifica"];
    tappe.forEach((t, i) => {
      const xx = x + 120 + i * (w - 260) / (tappe.length - 1);
      punto(c, xx, yy, matita(c, i === tappe.length - 1 ? "menta" : nome), 22);
      font(c, 700, 22, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = i % 2 ? "top" : "bottom";
      c.fillText(t, xx, i % 2 ? yy + 40 : yy - 40); c.textAlign = "left";
    });
  }
}

function icona(c, tipo, cx, cy, r, piccolo = false) {
  const tinta = { vero: "menta", falso: "rosa", cuore: "rosa", stella: "limone", orecchio: "pesca", fumetto: "cielo",
    occhio: "cielo", lente: "lilla", libro: "lilla", persone: "pesca", bersaglio: "rosa", mano: "pesca", cronometro: "menta",
    avanti: "cielo", su: "menta", giu: "rosa", calendario: "cielo", matita: "limone", chiave: "limone", puzzle: "lilla",
    ingranaggio: "cielo", casa: "pesca", scuola: "pesca", fulmine: "limone", documento: "lilla", campanella: "limone",
    stop: "rosa", semaforo: "menta", pianta: "menta", checklist: "menta", clessidra: "pesca", dado: "lilla", ponte: "cielo",
    bandiera: "rosa", megafono: "pesca", pollice: "menta", palla: "cielo", mela: "rosa", grafico_mini: "lilla",
    punto_elenco: "lilla" }[tipo] || "limone";
  const fondo = matita(c, tinta);
  if (tipo === "punto_elenco") r *= .55;
  if (!MOSSO && !piccolo) { c.beginPath(); c.arc(cx + 8, cy + 8, r, 0, 7); c.fillStyle = INK; c.fill(); }
  c.beginPath(); c.arc(cx, cy, r, 0, 7); c.fillStyle = fondo; c.fill(); c.lineWidth = Math.max(2.5, Math.min(5, r * .09)); c.strokeStyle = INK; c.stroke();
  if (tipo === "punto_elenco") return;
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
  } else if (!nuovaIcona(c, tipo, cx, cy, R)) {
    font(c, 800, r * 1.25, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(tipo === "domanda" ? "?" : "!", cx, cy + r * .06); c.textAlign = "left";
  }
}
// I simboli aggiunti il 20/12 (Andrea: «aumenta soprattutto i simboli»). Disegnati dentro il cerchio di raggio R.
function nuovaIcona(c, tipo, cx, cy, R) {
  const L = (pts, chiudi = false) => { c.beginPath(); pts.forEach(([a, b], i) => i ? c.lineTo(cx + R * a, cy + R * b) : c.moveTo(cx + R * a, cy + R * b)); if (chiudi) c.closePath(); };
  const bianco = () => { c.fillStyle = "#fff"; c.fill(); };
  c.lineWidth = R * .1; c.strokeStyle = INK; c.lineCap = "round"; c.lineJoin = "round";
  const frecciaPunta = (x0, y0, x1, y1) => {
    L([[x0, y0], [x1, y1]]); c.stroke();
    const a = Math.atan2(y1 - y0, x1 - x0), l = .26;
    L([[x1 - l * Math.cos(a - .6), y1 - l * Math.sin(a - .6)], [x1, y1], [x1 - l * Math.cos(a + .6), y1 - l * Math.sin(a + .6)]]); c.stroke();
  };
  switch (tipo) {
    case "avanti": c.lineWidth = R * .14; frecciaPunta(-.42, 0, .42, 0); break;
    case "su": c.lineWidth = R * .14; frecciaPunta(-.36, .32, .34, -.34); break;
    case "giu": c.lineWidth = R * .14; frecciaPunta(-.36, -.32, .34, .34); break;
    case "calendario":
      L([[-.46, -.32], [.46, -.32], [.46, .44], [-.46, .44]], true); bianco(); c.stroke();
      L([[-.46, -.12], [.46, -.12]]); c.stroke();
      L([[-.22, -.46], [-.22, -.24]]); c.stroke(); L([[.22, -.46], [.22, -.24]]); c.stroke();
      c.fillStyle = INK; [[-.24, .06], [0, .06], [.24, .06], [-.24, .26], [0, .26]].forEach(([a, b]) => { c.beginPath(); c.arc(cx + R * a, cy + R * b, R * .05, 0, 7); c.fill(); });
      break;
    case "matita":
      L([[-.4, .4], [-.3, .14], [.24, -.4], [.4, -.24], [-.14, .3]], true); bianco(); c.stroke();
      L([[-.3, .14], [-.14, .3]]); c.stroke(); L([[.12, -.28], [.28, -.12]]); c.stroke(); break;
    case "chiave":
      c.beginPath(); c.arc(cx - R * .22, cy, R * .2, 0, 7); bianco(); c.stroke();
      L([[-.02, 0], [.48, 0]]); c.stroke(); L([[.3, 0], [.3, .18]]); c.stroke(); L([[.44, 0], [.44, .14]]); c.stroke(); break;
    case "puzzle":
      L([[-.36, -.3], [-.08, -.3]]); c.arc(cx, cy - R * .34, R * .1, Math.PI, 0); L([]);
      c.beginPath(); c.moveTo(cx - R * .36, cy - R * .3); c.lineTo(cx - R * .1, cy - R * .3); c.arc(cx, cy - R * .32, R * .11, Math.PI, 0);
      c.lineTo(cx + R * .36, cy - R * .3); c.lineTo(cx + R * .36, cy - R * .08); c.arc(cx + R * .38, cy, R * .11, -Math.PI / 2, Math.PI / 2);
      c.lineTo(cx + R * .36, cy + R * .36); c.lineTo(cx - R * .36, cy + R * .36); c.closePath(); bianco(); c.stroke(); break;
    case "ingranaggio":
      c.beginPath();
      for (let i = 0; i < 16; i++) { const a = i * Math.PI / 8, rr = i % 2 ? R * .32 : R * .46; const a2 = a + Math.PI / 8;
        c.lineTo(cx + rr * Math.cos(a), cy + rr * Math.sin(a)); c.lineTo(cx + rr * Math.cos(a2), cy + rr * Math.sin(a2)); }
      c.closePath(); bianco(); c.stroke(); c.beginPath(); c.arc(cx, cy, R * .13, 0, 7); c.stroke(); break;
    case "casa":
      L([[-.4, -.02], [0, -.42], [.4, -.02], [.3, -.02], [.3, .4], [-.3, .4], [-.3, -.02]], true); bianco(); c.stroke();
      L([[-.08, .4], [-.08, .14], [.1, .14], [.1, .4]]); c.stroke(); break;
    case "scuola":
      L([[-.46, -.12], [0, -.42], [.46, -.12]], true); bianco(); c.stroke();
      L([[-.4, -.12], [.4, -.12], [.4, .4], [-.4, .4]], true); bianco(); c.stroke();
      [-.22, 0, .22].forEach(a => { L([[a, -.02], [a, .3]]); c.stroke(); }); break;
    case "fulmine":
      L([[.08, -.48], [-.3, .06], [-.02, .06], [-.12, .48], [.3, -.08], [.02, -.08]], true); bianco(); c.stroke(); break;
    case "documento":
      L([[-.3, -.44], [.14, -.44], [.32, -.26], [.32, .44], [-.3, .44]], true); bianco(); c.stroke();
      L([[.14, -.44], [.14, -.26], [.32, -.26]]); c.stroke();
      [-.06, .1, .26].forEach(b => { L([[-.16, b], [.18, b]]); c.stroke(); }); break;
    case "campanella":
      c.beginPath(); c.moveTo(cx - R * .38, cy + R * .24); c.quadraticCurveTo(cx - R * .26, cy + R * .1, cx - R * .26, cy - R * .1);
      c.arc(cx, cy - R * .1, R * .26, Math.PI, 0); c.quadraticCurveTo(cx + R * .26, cy + R * .1, cx + R * .38, cy + R * .24); c.closePath(); bianco(); c.stroke();
      c.beginPath(); c.arc(cx, cy + R * .34, R * .08, 0, 7); c.stroke(); L([[0, -.36], [0, -.44]]); c.stroke(); break;
    case "stop":
      c.beginPath(); for (let i = 0; i < 8; i++) { const a = Math.PI / 8 + i * Math.PI / 4; c.lineTo(cx + R * .46 * Math.cos(a), cy + R * .46 * Math.sin(a)); }
      c.closePath(); bianco(); c.stroke(); c.lineWidth = R * .14; L([[-.22, 0], [.22, 0]]); c.stroke(); break;
    case "semaforo":
      L([[-.2, -.48], [.2, -.48], [.2, .48], [-.2, .48]], true); bianco(); c.stroke();
      [-.28, 0, .28].forEach((b, i) => { c.beginPath(); c.arc(cx, cy + R * b, R * .1, 0, 7); if (i === 2) { c.fillStyle = INK; c.fill(); } c.stroke(); }); break;
    case "pianta":
      L([[-.24, .12], [.24, .12], [.16, .46], [-.16, .46]], true); bianco(); c.stroke();
      L([[0, .12], [0, -.3]]); c.stroke();
      c.beginPath(); c.moveTo(cx, cy - R * .1); c.quadraticCurveTo(cx - R * .44, cy - R * .14, cx - R * .36, cy - R * .44); c.quadraticCurveTo(cx - R * .06, cy - R * .34, cx, cy - R * .1); bianco(); c.stroke();
      c.beginPath(); c.moveTo(cx, cy - R * .22); c.quadraticCurveTo(cx + R * .4, cy - R * .26, cx + R * .34, cy - R * .5); c.quadraticCurveTo(cx + R * .06, cy - R * .44, cx, cy - R * .22); bianco(); c.stroke(); break;
    case "checklist":
      [-.28, 0, .28].forEach((b, i) => {
        L([[-.42, b - .1], [-.22, b - .1], [-.22, b + .1], [-.42, b + .1]], true); bianco(); c.stroke();
        if (i < 2) { L([[-.38, b], [-.32, b + .06], [-.24, b - .08]]); c.stroke(); }
        L([[-.08, b], [.42, b]]); c.stroke();
      }); break;
    case "clessidra":
      L([[-.3, -.44], [.3, -.44]]); c.stroke(); L([[-.3, .44], [.3, .44]]); c.stroke();
      L([[-.24, -.44], [.24, -.44], [0, 0], [.24, .44], [-.24, .44], [0, 0]], true); bianco(); c.stroke();
      L([[-.12, .34], [.12, .34], [0, .16]], true); c.fillStyle = INK; c.fill(); break;
    case "dado":
      c.beginPath(); tracciato(c, cx - R * .4, cy - R * .4, R * .8, R * .8, R * .14); bianco(); c.stroke();
      c.fillStyle = INK; [[-.2, -.2], [.2, .2], [0, 0], [.2, -.2], [-.2, .2]].forEach(([a, b]) => { c.beginPath(); c.arc(cx + R * a, cy + R * b, R * .065, 0, 7); c.fill(); }); break;
    case "ponte":
      L([[-.5, -.06], [.5, -.06]]); c.stroke();
      c.beginPath(); c.moveTo(cx - R * .4, cy + R * .34); c.quadraticCurveTo(cx, cy - R * .4, cx + R * .4, cy + R * .34); c.stroke();
      [-.24, 0, .24].forEach(a => { L([[a, -.06], [a, a ? .1 : -.02]]); c.stroke(); });
      L([[-.5, .34], [.5, .34]]); c.stroke(); break;
    case "bandiera":
      L([[-.3, .46], [-.3, -.46]]); c.stroke();
      c.beginPath(); c.moveTo(cx - R * .3, cy - R * .42); c.quadraticCurveTo(cx, cy - R * .54, cx + R * .38, cy - R * .38);
      c.lineTo(cx + R * .38, cy - R * .02); c.quadraticCurveTo(cx, cy - R * .16, cx - R * .3, cy - R * .04); c.closePath(); bianco(); c.stroke(); break;
    case "megafono":
      L([[-.4, -.1], [-.18, -.1], [.36, -.4], [.36, .4], [-.18, .1], [-.4, .1]], true); bianco(); c.stroke();
      L([[-.16, .1], [-.08, .36], [.04, .34], [0, .16]]); c.stroke(); break;
    case "pollice":
      L([[-.38, -.02], [-.18, -.02], [-.18, .4], [-.38, .4]], true); bianco(); c.stroke();
      c.beginPath(); c.moveTo(cx - R * .18, cy - R * .02); c.lineTo(cx - R * .02, cy - R * .2); c.lineTo(cx + R * .02, cy - R * .46);
      c.quadraticCurveTo(cx + R * .18, cy - R * .46, cx + R * .14, cy - R * .1); c.lineTo(cx + R * .38, cy - R * .1);
      c.quadraticCurveTo(cx + R * .48, cy + R * .1, cx + R * .34, cy + R * .4); c.lineTo(cx - R * .18, cy + R * .4); c.closePath(); bianco(); c.stroke(); break;
    case "palla":
      c.beginPath(); c.arc(cx, cy, R * .42, 0, 7); bianco(); c.stroke();
      c.beginPath(); c.moveTo(cx - R * .42, cy); c.quadraticCurveTo(cx, cy - R * .26, cx + R * .42, cy); c.stroke();
      c.beginPath(); c.moveTo(cx, cy - R * .42); c.quadraticCurveTo(cx + R * .22, cy, cx, cy + R * .42); c.stroke(); break;
    case "mela":
      c.beginPath(); c.moveTo(cx, cy - R * .2);
      c.bezierCurveTo(cx - R * .5, cy - R * .46, cx - R * .62, cy + R * .3, cx - R * .1, cy + R * .44);
      c.quadraticCurveTo(cx, cy + R * .4, cx + R * .1, cy + R * .44);
      c.bezierCurveTo(cx + R * .62, cy + R * .3, cx + R * .5, cy - R * .46, cx, cy - R * .2); bianco(); c.stroke();
      L([[0, -.2], [.04, -.42]]); c.stroke();
      c.beginPath(); c.moveTo(cx + R * .04, cy - R * .34); c.quadraticCurveTo(cx + R * .3, cy - R * .5, cx + R * .34, cy - R * .32); c.quadraticCurveTo(cx + R * .16, cy - R * .24, cx + R * .04, cy - R * .34); c.stroke(); break;
    case "grafico_mini":
      L([[-.4, -.42], [-.4, .36], [.44, .36]]); c.stroke();
      c.lineWidth = R * .08; L([[-.28, .2], [-.12, .1], [.04, .14], [.18, -.1], [.34, -.28]]); c.stroke();
      c.fillStyle = "#fff"; [[-.28, .2], [-.12, .1], [.04, .14], [.18, -.1], [.34, -.28]].forEach(([a, b]) => { c.beginPath(); c.arc(cx + R * a, cy + R * b, R * .06, 0, 7); c.fill(); c.stroke(); }); break;
    default: return false;
  }
  return true;
}

function visivoGrande(c, tipo, x, y, w, h, col, fondo) {
  if (SCHEMI.includes(tipo)) schema(c, tipo, x, y, w, h, col, fondo);
  else grafico(c, tipo, x, y, w, h, col, fondo);
}

// Titolo, testo e disegno di una slide in un'area (x, y, w, fino a «fondo»)
function blocchi(c, s, { w, y, fondo, maxT, minT, interT, dopoT, pesoB = 500, maxB, minB, interB }) {
  const ico = ICONE.includes(s.simbolo) || ICONE.includes(s.visivo), graf = GRANDE(s.visivo);
  const t = adatta(c, s.titolo || "", { peso: 800, fam: F_TIT, max: maxT, min: minT, larg: w - (ico ? 170 : 0), alt: 300, interlinea: interT });
  const ht = Math.max(t.r.length * t.px * interT, ico ? 130 : 0);
  const hs = altScelte(s);
  const yb = y + ht + dopoT, hv = (graf ? ALT_GRAFICO + 40 : 0) + (hs ? hs + STACCO_SCELTE : 0);
  const b = adatta(c, s.testo || "", { peso: pesoB, fam: F_TXT, max: maxB, min: minB, larg: w, alt: fondo - RISERVA - yb - hv, interlinea: interB });
  return { t, b, ico, graf, yb, hb: b.r.length * b.px * interB, ht, hs, fondo };
}
function disegnaBlocchi(c, s, k, x, y, w, col, { interT, interB, coloreB = "#2b2833", fondoGrafico = "#fff", evid = null, tutte = true }) {
  if (evid) evidenzia(c, k.t, x, y, interT, evid, tutte);
  scrivi(c, k.t, x, y, interT);
  if (k.ico) icona(c, ICONE.includes(s.simbolo) ? s.simbolo : s.visivo, x + w - 62, y + 58, 60);
  const fine = scrivi(c, k.b, x, k.yb, interB, coloreB);
  if (k.graf) visivoGrande(c, s.visivo, x, fine + 40, w, ALT_GRAFICO, col, fondoGrafico);
  // i riquadri delle risposte stanno in fondo alla slide, sempre alla stessa altezza: sfogliando dalla scena alla
  // soluzione non si spostano, e si vede solo accendersi quello giusto
  if (k.hs) disegnaScelte(c, s, x, Math.max(fine + (k.graf ? ALT_GRAFICO + 40 : 0) + 24, k.fondo - RISERVA - k.hs), w, col);
}

// ---------------------------------------------------------------- carosello-gioco: i riquadri delle risposte
// Una slide con `scelte` mostra i riquadri tra cui scegliere, con la lettera; con `giusta` (la slide della soluzione)
// quello giusto è riempito a matita e spuntato, gli altri sbiaditi.
const ALT_SCELTA = 104, TRA_SCELTE = 18, STACCO_SCELTE = 30;
function scelteDi(s) { return Array.isArray(s.scelte) ? s.scelte.filter(x => String(x || "").trim()).slice(0, 6) : []; }
function colonneScelte(v) { return v.length === 2 || v.length >= 4 || v.every(x => String(x).length <= 14) ? 2 : 1; }
function altScelte(s) {
  const v = scelteDi(s); if (v.length < 2) return 0;
  const righe_ = Math.ceil(v.length / colonneScelte(v));
  return righe_ * ALT_SCELTA + (righe_ - 1) * TRA_SCELTE;
}
function disegnaScelte(c, s, x, y, w, col) {
  const v = scelteDi(s), col_ = colonneScelte(v), lw = (w - (col_ - 1) * TRA_SCELTE) / col_;
  const giusta = Number.isInteger(s.giusta) && s.giusta >= 0 && s.giusta < v.length ? s.giusta : -1;
  const nome = nomeColore(col[0]);
  v.forEach((testo, i) => {
    const cx = x + (i % col_) * (lw + TRA_SCELTE), cy = y + Math.floor(i / col_) * (ALT_SCELTA + TRA_SCELTE);
    const si = i === giusta, spenta = giusta >= 0 && !si;
    c.save();
    if (spenta) c.globalAlpha = .38;
    if (MOSSO) rettMosso(c, cx, cy, lw, ALT_SCELTA, { fondo: si ? matita(c, nome) : "#fff", bordo: si ? 7 : 5, amp: 2.5 });
    else {
      tracciato(c, cx, cy, lw, ALT_SCELTA, 22); c.fillStyle = si ? col[0] : "#fff"; c.fill();
      c.lineWidth = si ? 7 : 5; c.strokeStyle = INK; c.stroke();
    }
    // la lettera nel cerchio, oppure la spunta sulla risposta giusta
    const r = 27, ox = cx + 24 + r, oy = cy + ALT_SCELTA / 2;
    if (si) icona(c, "vero", ox, oy, r + 4, true);
    else {
      c.beginPath(); c.arc(ox, oy, r, 0, 7); c.fillStyle = col[1] || "#fff"; c.fill(); c.lineWidth = 4; c.strokeStyle = INK; c.stroke();
      font(c, 800, 32, F_TIT); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle";
      c.fillText("ABCDEF"[i], ox, oy + 2); c.textAlign = "left";
    }
    const lt = lw - (24 + 2 * r + 18) - 20;
    let px = 38; font(c, si ? 800 : 700, px, F_TIT);
    let r2 = null;
    while (c.measureText(testo).width > lt && px > 32) { px -= 2; font(c, si ? 800 : 700, px, F_TIT); }
    if (c.measureText(testo).width > lt && /\s/.test(testo)) {          // non entra in una riga: due righe, senza rimpicciolire ancora
      const parole = String(testo).split(/\s+/); let a = "";
      while (parole.length > 1 && c.measureText((a ? a + " " : "") + parole[0]).width <= lt) a = (a ? a + " " : "") + parole.shift();
      r2 = [a || parole.shift(), parole.join(" ")];
    }
    c.fillStyle = INK; c.textAlign = "left"; c.textBaseline = "middle";
    const tx = cx + 24 + 2 * r + 18;
    if (r2) { c.fillText(r2[0], tx, oy - px * .56, lt); c.fillText(r2[1], tx, oy + px * .56, lt); }
    else c.fillText(testo, tx, oy + 2, lt);
    c.restore();
  });
  c.textBaseline = "alphabetic";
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
// «Taccuino a spirale»: un foglio bianco sulla carta, con gli anelli in alto
function taccuino(c, col) {
  carta(c);
  rettMosso(c, 60, 150, W - 120, H - 260, { fondo: "#fff", bordo: 5 });
  c.fillStyle = "rgba(143,195,251,.35)";
  for (let y = 300; y < H - 140; y += 62) c.fillRect(64, y, W - 128, 2);
  for (let x = 110; x < W - 90; x += 64) {
    c.beginPath(); c.arc(x, 182, 9, 0, 7); c.fillStyle = "#e9e4da"; c.fill(); c.lineWidth = 3; c.strokeStyle = INK; c.stroke();
    c.lineWidth = 6; c.strokeStyle = "#4a4652"; c.lineCap = "round";
    c.beginPath(); c.moveTo(x - 2, 182); c.bezierCurveTo(x - 16, 150, x + 2, 128, x + 14, 140); c.stroke();
  }
}
// «Scheda d'archivio»: una scheda bibliografica con la linea rossa in alto e le righe azzurre
function schedario(c, col, copertina) {
  c.fillStyle = "#f4ecdc"; c.fillRect(0, 0, W, H);
  c.fillStyle = "rgba(90,60,20,.05)";
  for (let i = 0; i < 700; i++) c.fillRect(caso() * W, caso() * H, 2, 2);
  rettMosso(c, 60, 150, W - 120, H - 270, { fondo: "#fffefa", bordo: 5 });
  c.fillStyle = "#e8505b"; c.fillRect(64, copertina ? 230 : 196, W - 128, 4);
  c.fillStyle = "rgba(143,195,251,.55)";
  for (let y = (copertina ? 230 : 196) + 64; y < H - 140; y += 58) c.fillRect(64, y, W - 128, 2);
  c.fillStyle = matita(c, nomeColore(col[0])); c.beginPath(); c.arc(W - 120, 196, 18, 0, 7); c.fill();
  c.lineWidth = 4; c.strokeStyle = INK; c.stroke();
}
// «Foglio appuntato»: un foglio fissato con due strisce di nastro a matita
function appunto(c, col) {
  carta(c);
  c.save(); ruota(c, W / 2, H / 2, -.8);
  rettMosso(c, 74, 150, W - 148, H - 270, { fondo: "#fff", bordo: 5 });
  c.restore();
  const nastro = (cx, cy, a) => {
    c.save(); ruota(c, cx, cy, a);
    c.globalAlpha = .85; c.fillStyle = matita(c, nomeColore(col[0])); c.fillRect(cx - 95, cy - 26, 190, 52);
    c.globalAlpha = 1; c.lineWidth = 2.5; c.strokeStyle = "rgba(23,21,28,.55)";
    mossa(c, [[cx - 95, cy - 26], [cx + 95, cy - 26], [cx + 95, cy + 26], [cx - 95, cy + 26]], { chiuso: true, amp: 2 }); c.stroke();
    c.restore();
  };
  nastro(150, 160, -28); nastro(W - 150, 160, 26);
}
// «Rivista»: impaginazione editoriale, filetti doppi in alto e in basso, molto bianco
function rivista(c, col, copertina) {
  c.fillStyle = "#fffefb"; c.fillRect(0, 0, W, H);
  c.fillStyle = INK; c.fillRect(80, 150, W - 160, 8); c.fillRect(80, 166, W - 160, 2);
  if (!copertina) c.fillRect(80, H - 120, W - 160, 2);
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
  // matita, taccuino, schedario, appunto: il foglio cambia, il contenuto è lo stesso
  const area = { taccuino: [120, 240, H - 190], schedario: [110, 226, H - 190], appunto: [130, 236, H - 190] }[l] || [90, 200, H - 170];
  const [x, y0, fondo] = area, w = W - 2 * x;
  const k = blocchi(c, s, { w, y: y0, fondo, maxT: l === "matita" ? 80 : 72, minT: 46, interT: 1.08, dopoT: l === "schedario" ? 90 : 80, maxB: 48, minB: 30, interB: 1.48 });
  disegnaBlocchi(c, s, k, x, y0, w, col, { interT: 1.08, interB: 1.48, evid: l === "schedario" ? null : evid, tutte: true, fondoGrafico: "#fffdf8" });
  if (l === "matita" || l === "appunto") {
    c.strokeStyle = MATITA[nomeColore(col[0])]; c.lineWidth = 7; c.lineCap = "round";
    mossa(c, [[x, y0 + k.ht + 34], [x + 220, y0 + k.ht + 30]], { amp: 3, passo: 30 }); c.stroke();
  }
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
  } else if (l === "rivista") {
    const x = 80, w = W - 160;
    const k = blocchi(c, s, { w, y: 220, fondo: H - 170, maxT: 84, minT: 50, interT: 1.04, dopoT: 90, maxB: 46, minB: 30, interB: 1.55 });
    disegnaBlocchi(c, s, k, x, 220, w, col, { interT: 1.04, interB: 1.55, fondoGrafico: "#fffefb" });
    c.fillStyle = matita(c, nomeColore(col[0]), false); c.fillRect(x, 220 + k.ht + 30, 180, 16);
    c.fillStyle = INK; c.fillRect(x, 220 + k.ht + 46, 180, 4);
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
function chiusura(p) { return ["In sintesi", "Da ricordare"].includes(p.titolo_chiusura) ? p.titolo_chiusura : "In pratica"; }
function scura(p) { return typeof p.chiusura_scura === "boolean" ? p.chiusura_scura : layout(p) === "poster"; }
// La pillola «Salvala per ripassare» in fondo alla slide di chiusura (Andrea, 27-28/12/2026: i primi dati di
// Metricool davano zero salvataggi). C'è sempre, tranne se il post ha pillola_salva: false. Il testo della slide
// si stringe di RISERVA pixel per lasciarle il posto.
let RISERVA = 0;
const SALVA = "Salvala per ripassare", ALT_SALVA = 82, RISERVA_SALVA = 130;
const conSalva = p => p.pillola_salva !== false && !!p.in_pratica;
function pillolaSalva(c, chiaro) {
  font(c, 800, 34, F_TIT);
  const h = ALT_SALVA, w = c.measureText(SALVA).width + 160, x = (W - w) / 2, y = H - 168 - h;
  if (MOSSO) rettMosso(c, x, y, w, h, { fondo: "#ffe57f", bordo: 5, amp: 2.4 });
  else scatola(c, x, y, w, h, { fondo: "#ffe57f", r: h / 2, ombra: chiaro ? 0 : 7, bordo: 5 });
  const bx = x + 42, by = y + 20, bw = 30, bh = 42;       // il segnalibro, come l'icona «salva» di Instagram
  c.beginPath(); c.moveTo(bx, by); c.lineTo(bx + bw, by); c.lineTo(bx + bw, by + bh); c.lineTo(bx + bw / 2, by + bh - 12);
  c.lineTo(bx, by + bh); c.closePath();
  c.fillStyle = "#fff"; c.fill(); c.lineWidth = 4.5; c.lineJoin = "round"; c.strokeStyle = INK; c.stroke();
  font(c, 800, 34, F_TIT); c.fillStyle = INK; c.textBaseline = "middle"; c.fillText(SALVA, bx + bw + 26, y + h / 2 + 2);
  c.textBaseline = "alphabetic";
}
function pratica(c, p, col, n, tot) {
  const salva = conSalva(p);
  RISERVA = salva ? RISERVA_SALVA : 0;
  try { praticaSola(c, p, col, n, tot); } finally { RISERVA = 0; }
  if (salva) pillolaSalva(c, scura(p));
}
function praticaSola(c, p, col, n, tot) {
  const l = layout(p);
  const simb = ICONE.includes(p.simbolo_pratica) ? p.simbolo_pratica : "idea";
  if (!scura(p) && (l === "quaderno" || l === "rivista" || A_MANO.includes(l))) return contenuto(c, p, col, { titolo: chiusura(p), testo: p.in_pratica, simbolo: simb }, n, tot);
  if (scura(p)) {
    c.fillStyle = INK; c.fillRect(0, 0, W, H);
    pillola(c, chiusura(p).toUpperCase(), 80, 64, { px: 28, fondo: col[0] });
    const t = adatta(c, p.in_pratica || "", { peso: 800, fam: F_TIT, max: 92, min: RISERVA ? 40 : 50, larg: W - 160, alt: 900 - RISERVA, interlinea: 1.12 });
    const yt = Math.max(260, (H - RISERVA - t.r.length * t.px * 1.12) / 2);
    icona(c, simb, 80 + 56, yt - 100, 56, true);
    scrivi(c, t, 80, yt, 1.12, "#fff");
    return piede(c, p, n, tot, "#fff");
  }
  c.fillStyle = col[0]; c.fillRect(0, 0, W, H);
  pillola(c, chiusura(p).toUpperCase(), 80, 64, { fondo: INK, colore: "#fff", px: 28 });
  const x = 80, w = W - 160, pad = 70;
  const t = adatta(c, p.in_pratica || "", { peso: 700, fam: F_TIT, max: 80, min: RISERVA ? 36 : 46, larg: w - 2 * pad, alt: 820 - RISERVA, interlinea: 1.18 });
  const h = t.r.length * t.px * 1.18 + 2 * pad, y = Math.max(200, (H - RISERVA - h) / 2 - 20);
  riquadro(c, x, y, w, h, { r: 40, ombra: 16 });
  icona(c, simb, x + w - 20, y - 10, 54);
  scrivi(c, t, x + pad, y + pad, 1.18);
  piede(c, p, n, tot);
}

function citazione(a) {
  const autori = a.autori || [];
  const chi = autori.length > 3 ? autori.slice(0, 3).join(", ") + " et al." : autori.join(", ");
  return [chi, a.anno ? `(${a.anno})` : "", a.titolo, a.rivista].filter(Boolean).map(x => String(x).replace(/\.$/, "")).join(". ") + ".";
}

// Il cognome come si scrive in una citazione, con la sua particella minuscola: «degli Espinosa», «van Houten»
function cognomeCitato(nome) {
  nome = String(nome || "").trim();
  if (nome.includes(",")) return nome.split(",")[0].trim();      // «Rossi, Mario»
  const parti = nome.split(/\s+/).filter(Boolean);
  let k = parti.length - 1;
  while (k > 0 && parti[k - 1].length <= 5 && /^\p{Ll}+$/u.test(parti[k - 1])) k--;
  return parti.slice(Math.max(k, 0)).join(" ");
}

function breve(a) {
  const cognomi = (a.autori || []).map(cognomeCitato).filter(Boolean);
  const chi = cognomi.length > 2 ? cognomi[0] + " et al." : cognomi.join(" e ");
  return [chi + (a.anno ? ` (${a.anno})` : ""), a.rivista].filter(Boolean).join(", ");
}

function fonti(c, p, col, n, tot) {
  sfondo(c, p, col);
  if (!(p.articoli || []).length) { invito(c, p, col, 300); return piede(c, p, n, tot); }
  const pf = pillola(c, "LE FONTI", 80, 64, { px: 28, fondo: layout(p) === "riquadro" ? "#fff" : col[0] });
  icona(c, "libro", 80 + pf.w + 50, 64 + pf.h / 2, 34, true);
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

// Il riquadro in fondo alla slide delle fonti. Con la pillola «Salvala per ripassare» non c'è: ad Andrea l'invito
// ai commenti non piaceva (28/12) e la chiusura è la slide da salvare. Resta solo se la slide sarebbe vuota.
function invito(c, p, col, yMin, daSolo = false) {         // daSolo: nella slide non c'è altro, e sta a metà pagina
  if (conSalva(p) && !daSolo) return;
  const x = 80, w = W - 160, pad = 64;
  const inv = adatta(c, conSalva(p) ? "Salva il post per ripassarlo." : "Il confronto continua nei commenti.", { peso: 800, fam: F_TIT, max: 60, min: 40, larg: w - 2 * pad, alt: 200, interlinea: 1.1 });
  const hi = inv.r.length * inv.px * 1.1 + 2 * pad + (D.profilo ? 100 : 0);
  const yi = daSolo ? Math.round((H - hi) / 2) - 30 : Math.min(Math.max(yMin, 720), H - 150 - hi);
  riquadro(c, x, yi, w, hi, { fondo: col[0], r: 40, ombra: 16 });
  icona(c, "fumetto", x + w - 20, yi - 6, 50);
  const yf = scrivi(c, inv, x + pad, yi + pad, 1.1);
  if (D.profilo) pillola(c, "@" + D.profilo, x + pad, yf + 40, { px: 30, fondo: INK, colore: "#fff" });
}

function fonte(c, p, col, n, tot) {
  if (p.tipo === "gruppo") return fonti(c, p, col, n, tot);
  sfondo(c, p, col);
  if (!((p.articolo || {}).titolo || ((p.articolo || {}).autori || []).length)) { invito(c, p, col, 300, true); return piede(c, p, n, tot); }   // un post nato da zero non ha una fonte da mostrare
  const pf = pillola(c, "LA FONTE", 80, 64, { px: 28, fondo: layout(p) === "riquadro" ? "#fff" : col[0] });
  icona(c, "libro", 80 + pf.w + 50, 64 + pf.h / 2, 34, true);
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

// ---------------------------------------------------------------- le foto di «Con te presente»
// Un post può avere, in copertina e nelle schede, una foto di Andrea (p.foto.posti: presenza_foto.py). La foto arriva
// dal server già con la resa di colore del profilo; qui si inquadra e si impagina, in due modi: «piena» (a tutta
// slide, con il testo su un cartellino di carta) e «riquadro» (in una finestra dal bordo a matita, con il testo
// sotto). Finché la foto non è caricata la slide esce disegnata com'era, e si rifà da sola quando arriva.
const FOTO = new Map();          // indirizzo → { img, stato: "carico" | "ok" | "errore", attese }
const ULTIMO = new WeakMap();    // canvas → l'ultimo disegno chiesto: è quello che si rifà quando arriva la foto
const FOTO_TENUTE = 24;
const tra01 = v => Math.min(1, Math.max(0, +v || 0));
function fotoUrl(p, f, lato = 0) {
  const a = p.foto || {}, q = new URLSearchParams({ resa: a.resa || "carta", forza: a.forza ?? .7, ev: a.ev || 0, calore: a.calore || 0 });
  if (a.resa === "pastello") q.set("colore", p.colore || "lilla");
  if (lato) q.set("lato", lato);
  return `/api/fotopost/foto/${f.id}.jpg?${q}`;
}
function chiaveFoto(voce) { return voce.tipo === "copertina" ? "copertina" : voce.tipo === "contenuto" ? (voce.s || {}).id || "" : ""; }
function fotoDi(p, voce) { const k = chiaveFoto(voce), f = k && ((p.foto || {}).posti || {})[k]; return f && f.id ? f : null; }
function conFoto(p) { return Object.values((p.foto || {}).posti || {}).some(f => f && f.id); }
function prendiFoto(url, quando) {
  let v = FOTO.get(url);
  if (v) { FOTO.delete(url); FOTO.set(url, v); }            // usata adesso: resta tra le ultime
  else {
    v = { img: new Image(), stato: "carico", attese: [] };
    FOTO.set(url, v);
    const fine = stato => () => { v.stato = stato; v.attese.splice(0).forEach(g => g()); };
    v.img.onload = fine("ok");
    v.img.onerror = () => { fine("errore")(); setTimeout(() => { if (FOTO.get(url) === v) FOTO.delete(url); }, 5000); };   // la rete può essere caduta un attimo: più tardi si riprova
    v.img.src = url;
    for (const k of FOTO.keys()) { if (FOTO.size <= FOTO_TENUTE) break; if (FOTO.get(k).stato !== "carico") FOTO.delete(k); }
  }
  if (v.stato === "carico" && quando) v.attese.push(quando);
  return v.stato === "ok" ? v.img : null;
}
// Tutte le foto del post pronte da disegnare (o mancate): si aspetta prima di esportare le immagini.
// Con `solo` (un posto: "copertina" o l'id di una scheda) si aspetta soltanto la foto di quel posto.
function caricaFoto(p, attesa = 20000, solo = "") {
  let voci = [];
  try { voci = elencoSlide(p).filter(v => !solo || chiaveFoto(v) === solo).map(v => fotoDi(p, v)).filter(Boolean); } catch (e) { /* un post ancora senza schede */ }
  return Promise.all(voci.map(f => new Promise(ok => {
    const url = fotoUrl(p, f);
    if (prendiFoto(url, ok) || FOTO.get(url).stato !== "carico") ok();
    setTimeout(ok, attesa);
  })));
}
// La foto riempie il rettangolo. Di quello che avanza, x e y dicono quanto resta fuori a sinistra e in alto
// (0,5 = al centro); zoom ingrandisce.
let RETT = null;                 // dov'è finita la foto nell'ultima slide disegnata: serve a chi la sposta col dito
function mettiFoto(c, im, f, x, y, w, h) {
  RETT = { x, y, w, h, larg: im.naturalWidth, alt: im.naturalHeight };
  const k = Math.max(w / im.naturalWidth, h / im.naturalHeight) * Math.max(1, +f.zoom || 1);
  const lw = w / k, lh = h / k;
  c.imageSmoothingEnabled = true; c.imageSmoothingQuality = "high";      // la foto è più grande della slide: rimpicciolita male fa le scalette
  c.drawImage(im, (im.naturalWidth - lw) * tra01(f.x ?? .5), (im.naturalHeight - lh) * tra01(f.y ?? .35), lw, lh, x, y, w, h);
}
function finestraFoto(c, im, f, x, y, w, h) {
  const seme = SEME;
  const sagoma = () => { if (MOSSO) mossa(c, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], { chiuso: true, amp: 4 }); else tracciato(c, x, y, w, h, 36); };
  if (!MOSSO) { tracciato(c, x + 14, y + 14, w, h, 36); c.fillStyle = INK; c.fill(); }
  c.save(); sagoma(); c.clip(); mettiFoto(c, im, f, x - 8, y - 8, w + 16, h + 16); c.restore();
  SEME = seme; sagoma();                                  // lo stesso bordo mosso del ritaglio
  c.lineWidth = MOSSO ? 7 : 6; c.strokeStyle = INK; c.lineJoin = "round"; c.lineCap = "round"; c.stroke();
}
function cartellino(c, x, y, w, h) {
  if (MOSSO) rettMosso(c, x, y, w, h, { fondo: "#fffdf8", bordo: 7, amp: 4 });
  else scatola(c, x, y, w, h, { fondo: "#fffdf8", r: 36, ombra: 14, bordo: 6 });
}
function copertinaFoto(c, p, col, f, im) {
  const evid = p.colore === "limone" ? COLORI.rosa[0] : COLORI.limone[0], fonte = fonteInCopertina(p), l = layout(p);
  const basso = x => {
    if (fonte) pillola(c, fonte, x, H - 150, { px: 26, peso: 600, fam: F_TXT, maxLarg: 640, fondo: "#fffdf8" });
    if (!p.solo_copertina) pillola(c, "→", W - Math.min(x, 80), H - 150, { px: 28, fondo: INK, colore: "#fff", destra: true });
  };
  const sotto = fonte || !p.solo_copertina;              // in basso c'è qualcosa: il titolo si ferma prima
  if (f.posa === "riquadro") {
    sfondo(c, p, col, true);
    const x = l === "margini" ? 270 : l === "quaderno" ? 100 : 80, w = W - x - 80;
    rubricaInCopertina(c, p, x, 70, { px: 26, fondo: "#fff" });
    testa(c, p);
    const s = p.sottotitolo ? adatta(c, p.sottotitolo, { peso: 500, fam: F_TXT, max: 38, min: 28, larg: w, alt: 110, interlinea: 1.3 }) : null;
    const g = adatta(c, p.gancio || "", { peso: 800, fam: F_TIT, max: 88, min: 50, larg: w, alt: 290, interlinea: 1.04 });
    const hg = p.gancio ? g.r.length * g.px * 1.04 : 0, hs = s ? s.r.length * s.px * 1.3 + 26 : 0;
    const yt = H - (sotto ? 196 : 96) - hs - hg;
    finestraFoto(c, im, f, x, 170, w, yt - 46 - 170);
    if (hg) { evidenzia(c, g, x, yt, 1.04, evid, false); scrivi(c, g, x, yt, 1.04); }
    if (s) scrivi(c, s, x, yt + hg + 26, 1.3, "#2b2833");
    return basso(x);
  }
  mettiFoto(c, im, f, 0, 0, W, H);
  const x = 56, w = W - 112, pad = 46;
  const s = p.sottotitolo ? adatta(c, p.sottotitolo, { peso: 500, fam: F_TXT, max: 38, min: 28, larg: w - 2 * pad, alt: 120, interlinea: 1.3 }) : null;
  const g = adatta(c, p.gancio || "", { peso: 800, fam: F_TIT, max: 84, min: 50, larg: w - 2 * pad, alt: 270, interlinea: 1.04 });
  const hg = p.gancio ? g.r.length * g.px * 1.04 : 0, hs = s ? s.r.length * s.px * 1.3 + (hg ? 24 : 0) : 0, h = hg + hs + 2 * pad;
  if (hg || hs) {
    const y = f.cartellino === "alto" ? 150 : H - (sotto ? 190 : 76) - h;
    cartellino(c, x, y, w, h);
    if (hg) { evidenzia(c, g, x + pad, y + pad, 1.04, evid, false); scrivi(c, g, x + pad, y + pad, 1.04); }
    if (s) scrivi(c, s, x + pad, y + pad + hg + (hg ? 24 : 0), 1.3, "#2b2833");
  }
  const spazio = W - 2 * x - (D.profilo ? 300 : 0);
  pillola(c, rubrica(p), x, 56, { px: 24, fondo: "#fffdf8", maxLarg: spazio });
  if (D.profilo) pillola(c, "@" + D.profilo, W - x, 56, { px: 24, fondo: "#fffdf8", destra: true });
  basso(x);
}
function contenutoFoto(c, p, col, s, f, im, n, tot) {
  const l = layout(p), nudo = { ...s, visivo: "", simbolo: "" };      // la foto prende il posto del disegno
  if (f.posa === "piena") {
    mettiFoto(c, im, f, 0, 0, W, H);
    const x = 56, w = W - 112, pad = 44;
    pillola(c, rubrica(p), x, 56, { px: 24, fondo: "#fffdf8", maxLarg: W - 2 * x });
    const t = adatta(c, s.titolo || "", { peso: 800, fam: F_TIT, max: 60, min: 40, larg: w - 2 * pad, alt: 200, interlinea: 1.08 });
    const ht = s.titolo ? t.r.length * t.px * 1.08 : 0;
    const b = adatta(c, s.testo || "", { peso: 500, fam: F_TXT, max: 40, min: 28, larg: w - 2 * pad, alt: 540 - ht, interlinea: 1.4 });
    const hb = s.testo ? b.r.length * b.px * 1.4 : 0, stacco = ht && hb ? 22 : 0, h = ht + stacco + hb + 2 * pad;
    if (!ht && !hb) return;
    const y = f.cartellino === "alto" ? 150 : H - 70 - h;
    cartellino(c, x, y, w, h);
    if (ht) scrivi(c, t, x + pad, y + pad, 1.08);
    if (hb) scrivi(c, b, x + pad, y + pad + ht + stacco, 1.4, "#2b2833");
    return;
  }
  const x = { margini: 270, quaderno: 100, grafico: 170, taccuino: 110, schedario: 110, appunto: 120 }[l] || 80, w = W - x - 80, y0 = 176;
  let k, hf;
  for (hf of [560, 480, 400, 320]) {                      // la finestra più alta che lascia entrare tutto il testo
    TAGLIATO = false;
    k = blocchi(c, nudo, { w, y: y0 + hf + 48, fondo: l === "grafico" ? H - 270 : H - 150, maxT: 60, minT: 42, interT: 1.08, dopoT: 30, maxB: 42, minB: 28, interB: 1.42 });
    if (!TAGLIATO) break;
  }
  if (l === "quaderno") sfondo(c, p, col, false, { passo: k.b.px * 1.42, inizio: k.yb + k.b.px * 1.2 }); else sfondo(c, p, col);
  etichettaAlto(c, p, col);
  finestraFoto(c, im, f, x, y0, w, hf);
  disegnaBlocchi(c, nudo, k, x, y0 + hf + 48, w, col, { interT: 1.08, interB: 1.42, coloreB: l === "poster" ? INK : "#2b2833" });
  piede(c, p, n, tot);
}

function elencoSlide(p) {
  if (p.solo_copertina) return [{ tipo: "copertina" }];   // il post singolo di «Con te presente»: il contenuto sta nella didascalia
  return [{ tipo: "copertina" }, ...(p.slide || []).map(s => ({ tipo: "contenuto", s })), { tipo: "pratica" }, { tipo: "fonte" }]
    .filter(x => x.tipo !== "pratica" || p.in_pratica);
}

function disegna(canvas, p, voce, n, tot, scala) {
  const f = fotoDi(p, voce);
  let im = null, inArrivo = false;
  if (f) {
    const gettone = {}, url = fotoUrl(p, f);
    ULTIMO.set(canvas, gettone);
    im = prendiFoto(url, () => { if (ULTIMO.get(canvas) === gettone) disegna(canvas, p, voce, n, tot, scala); });
    inArrivo = !im && FOTO.get(url).stato === "carico";
  } else ULTIMO.delete(canvas);
  canvas.width = Math.round(W * scala); canvas.height = Math.round(H * scala);
  const c = canvas.getContext("2d");
  c.setTransform(scala, 0, 0, scala, 0, 0);
  const col = COLORI[p.colore] || COLORI.lilla;
  MOSSO = A_MANO.includes(layout(p));
  SENZA_MARGINE = voce.tipo === "fonte";
  semina((p.id || "") + n);
  TAGLIATO = false; RETT = null;
  if (voce.tipo === "copertina") { if (im) copertinaFoto(c, p, col, f, im); else copertina(c, p, col, tot); }
  else if (voce.tipo === "contenuto") { if (im) contenutoFoto(c, p, col, voce.s, f, im, n, tot); else contenuto(c, p, col, voce.s, n, tot); }
  else if (voce.tipo === "pratica") pratica(c, p, col, n, tot);
  else fonte(c, p, col, n, tot);
  // tagliato: il testo non entra nella slide ed è stato troncato; in_arrivo: la foto non è ancora caricata
  return { tagliato: TAGLIATO, foto: !!im, in_arrivo: inArrivo, rett: RETT };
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

// `tipo` "image/jpeg" serve per Metricool (Instagram vuole JPEG); negli altri casi restano PNG.
async function immagini(p, tipo = "image/png") {
  await caricaFoto(p);
  const voci = elencoSlide(p), out = [], est = tipo === "image/jpeg" ? "jpg" : "png";
  for (let i = 0; i < voci.length; i++) {
    const cv = document.createElement("canvas");
    disegna(cv, p, voci[i], i + 1, voci.length, 1);
    const blob = await new Promise(ok => cv.toBlob(ok, tipo, 0.92));
    out.push(new File([blob], `slide-${String(i + 1).padStart(2, "0")}.${est}`, { type: tipo }));
  }
  return out;
}

// ---------------------------------------------------------------- immagini: condividi o salva sul Mac
async function esporta(sez, p, tasto) {
  const box = sez.querySelector(".d-esporta");
  tasto.disabled = true;
  let files;
  try { files = await immagini(p, conFoto(p) ? "image/jpeg" : "image/png"); } finally { tasto.disabled = false; }   // una foto in PNG pesa troppo
  const urls = files.map(f => URL.createObjectURL(f));
  const condividi = navigator.canShare && navigator.canShare({ files });
  box.classList.remove("nascosto");
  box.innerHTML = `
    <div class="d-esporta-testa"><b>${files.length === 1 ? "L'immagine è pronta" : files.length + " immagini pronte"}</b> · 1080×1350, il formato verticale di Instagram</div>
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
// …e le foto dei post della pagina, se ne hanno (al massimo quattro secondi: poi arrivano da sole)
const primeFoto = () => {
  const post = [].concat((window.DIVULGA || {}).post || []).filter(x => x && conFoto(x)).slice(0, 40);
  return Promise.race([Promise.all(post.map(x => caricaFoto(x, 4000))), new Promise(ok => setTimeout(ok, 4000))]);
};
const pronto = Promise.all([...[600, 700, 800].map(w => document.fonts.load(`${w} 40px Bricolage`)), primeFoto()]).catch(() => {});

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

return { W, H, chiusura, disegna, elencoSlide, anteprima, immagini, esporta, pronto, NOMI_VISIVI, NOMI_SIMBOLI, LAYOUT, disegnaVisivo, VIGNETTE, vignettaDi,
  caricaFoto, fotoUrl, conFoto, chiaveFoto,           // le foto di «Con te presente» (presenza_foto.js)
  COLORI, MATITA, GRAFICI, F_TIT, F_TXT, matita,       // la tavolozza e la matita servono anche a reel e storie (verticale.js)
  PEZZI: { sagoma, tracciatoIn, maglioneRenne } };     // i pezzi delle vignette che i reel animano
})();
