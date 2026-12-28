// Le grafiche del reel parlato («Con te presente»), 1080×1920, con la stessa matita dei caroselli e dei reel disegnati.
// Sotto c'è il video girato e già montato; sopra, quello che disegna questo file: i sottotitoli a tempo con la voce,
// il titolo, la parola chiave, gli schemi che si costruiscono mentre Andrea li spiega, la chiusura. Quando la scena
// è uno schema la pagina diventa di carta e il volto si ritira in un riquadro in basso.
//   regia(pr, piano)   → i tempi di tutto, ricavati dalle parole dette (piano = /api/presente/<id>/piano)
//   disegna(c, R, t)   → le grafiche al secondo t, su un contesto 1080×1920 trasparente; rende la «firma»
//   anteprima(...)     → il video e le grafiche insieme, nella pagina
//   chiavi(R)          → dove sta il video nel tempo: gli stessi punti li riceve ffmpeg per il video finito
//   modello(canvas, s) → lo schema di una scena tutto intero, su un foglio: il modello da copiare a mano
// «Mani e voce» (pr.formato = "mani"): sotto non c'è il volto ma il foglio con le mani che scrivono. Lo schema lo
// disegna Andrea, quindi la pagina non diventa mai di carta: restano i sottotitoli, i cartellini di apertura,
// parola chiave e chiusura, e un piccolo segno quando il video scorre accelerato.
window.Parlato = (() => {
const V = window.Verticale, A = window.VerticaleAttrezzi, C = window.Carosello;
const { COLORI, F_TIT, F_TXT, matita } = C;
const { clamp, ease, dolce, mossa, tondo, linea, rett, freccia, carta, componi, scrivi, adatta, scritta, grafico, datiGrafico,
  tempiGrafico, tela, zone, INK, TESTO, GRIGIO } = A;
const W = V.W, H = V.H, FPS = 30;
const CARTA = "#fffdf8";
const PIENO = { x: 0, y: 0, w: W, h: H };
// Quando la pagina è dello schema: lo schema in alto, sotto una riga di sottotitoli, in basso il volto in un riquadro
// largo (finisce dove cominciano i comandi di Instagram)
const FINESTRA = { x: 240, y: 1026, w: 600, h: 440 };    // mostra circa il 40% dell'altezza del video: ci sta un viso ripreso da vicino
const PAGINA = { x: 70, y: 246, w: 940, y1: 884 };
const RIGA_SOTTO = 955;                                  // il centro dei sottotitoli sulla pagina
const ALTO_Y = 250, SOTTO_Y = 1190;                      // i cartellini sul volto: da sotto i comandi di Instagram a sopra i sottotitoli
const FUOCO = .45;                                       // a che altezza dell'inquadratura sta il viso, se non si dice altro
const CAMBIO = .5;                                       // quanto dura il passaggio tra volto pieno e pagina
const MAX_CARTA = 26;                                    // caratteri di un sottotitolo
const CON_PAGINA = { elenco: 1, catena: 1, confronto: 1, matrice: 1, grafico: 1 };
const morbido = u => { u = clamp(u); return u * u * (3 - 2 * u); };   // la stessa curva che usa ffmpeg (montaggio.espressione)
const norma = s => String(s || "").toLowerCase().normalize("NFD").replace(/[^\p{L}\p{N}]/gu, "").replace(/\p{M}/gu, "");

// ---------------------------------------------------------------- la firma del fotogramma
let FIRMA = [];
const S = v => { FIRMA.push(Math.round(v * 1000)); return v; };
const entra = (t, t0, d = .4) => S(ease((t - t0) / d));          // 0 → 1 da t0 in d secondi
const corre = (t, t0, d) => S(clamp((t - t0) / d));              // lineare

// ---------------------------------------------------------------- la regia
function sottotitoli(battute) {
  const carte = [];
  for (const b of battute) {
    let cur = null;
    b.parole.forEach((p, i) => {
      const prima = b.parole[i - 1];
      const pausa = prima && p.t - (prima.t + prima.d) > .45;
      const resto = b.parole.slice(i).reduce((n, q) => n + q.w.length + 1, 0);
      const lungo = cur && cur.testo.length + 1 + p.w.length > MAX_CARTA && !(resto <= 9 && cur.testo.length + resto <= MAX_CARTA + 9);
      const dopoSegno = cur && prima && /[,;:.!?…]$/.test(prima.w) && cur.testo.length >= 10 && resto > 9;
      if (!cur || pausa || lungo || dopoSegno) { cur = { t0: p.t, parole: [], testo: "", battuta: b.id }; carte.push(cur); }
      cur.parole.push(p); cur.testo += (cur.testo ? " " : "") + p.w;
    });
  }
  carte.forEach((k, i) => {
    const ult = k.parole[k.parole.length - 1], fine = ult.t + ult.d, dopo = carte[i + 1];
    k.t1 = dopo && dopo.t0 - fine < .6 ? dopo.t0 : fine + .35;
  });
  return carte;
}
// Quando compare ogni voce di uno schema: quando Andrea la nomina. Tra le parole dette nella scena si cercano quelle
// «piene» della voce: prima quelle che sono solo sue («negativo» in «rinforzo negativo»), poi le altre. La voce entra
// dove comincia la nomina: «il comportamento aumenta» entra su «comportamento», non su «aumenta».
// Le letture sono due. In fila: ogni voce dopo quella di prima, così una parola detta di passaggio prima dell'elenco
// non inganna. Libera: ognuna dove viene nominata la prima volta, anche fuori ordine. Vale quella in fila, a meno che
// la libera non ritrovi più voci: succede quando a voce l'ordine è un altro. Le voci mai nominate vanno tra le vicine.
function passi(s) {
  const voci = s.voci || [];
  const dette = s.parole.map(p => ({ n: norma(p.w), t: p.t }));
  const uguale = (a, b) => a === b || (a.length >= 5 && b.length >= 5 && a.slice(0, 5) === b.slice(0, 5));
  const chiavi = voci.map(v => String(v).split(/\s+/).map(norma).filter(x => x.length >= 4));
  const sue = chiavi.map((ch, k) => ch.filter(x => !chiavi.some((altre, q) => q !== k && altre.some(y => uguale(y, x)))));
  const eDi = (lista, i) => lista.some(ch => uguale(ch, dette[i].n));
  const inizio = (k, i, minimo) => {        // da dove comincia la nomina che arriva alla parola i (le particelle si saltano)
    let j = i;
    for (let q = i - 1; q >= minimo && dette[i].t - dette[q].t < 2; q--) {
      if (dette[q].n.length < 4) continue;
      if (!eDi(chiavi[k], q)) break;
      j = q;
    }
    return j;
  };
  const lettura = inFila => {
    const tempi = voci.map(() => null), prese = new Set(); let dopo = -1;
    const cerca = lista => lista.length ? dette.findIndex((p, i) => i > dopo && !prese.has(i) && eDi(lista, i)) : -1;
    const prendi = (k, i) => {
      const j = inizio(k, i, dopo + 1);
      for (let q = j; q <= i; q++) prese.add(q);
      tempi[k] = dette[j].t - .1;
      if (inFila) dopo = i;
    };
    if (inFila) voci.forEach((v, k) => { let i = cerca(sue[k]); if (i < 0) i = cerca(chiavi[k]); if (i >= 0) prendi(k, i); });
    else for (const liste of [sue, chiavi]) voci.forEach((v, k) => { if (tempi[k] !== null) return; const i = cerca(liste[k]); if (i >= 0) prendi(k, i); });
    return tempi;
  };
  const fila = lettura(true), libera = lettura(false), quante = l => l.filter(t => t !== null).length;
  const tempi = quante(libera) > quante(fila) ? libera : fila;
  const out = [];
  voci.forEach((v, k) => {
    let t = tempi[k];
    if (t === null) {                                         // mai nominata: tra la voce di prima e la prossima nominata
      const a = k ? out[k - 1] : s.t0 + .2;
      let q = k; while (q < voci.length && tempi[q] === null) q++;
      const vuote = q - k, b = q < voci.length && tempi[q] > a ? tempi[q] : null;
      t = b !== null ? a + (b - a) / (vuote + 1) : a + Math.max(.5, (s.t1 - .8 - a) / (vuote + (k ? 1 : .5)));
    }
    t += +((s.ritocchi || [])[k]) || 0;                       // il ritocco fatto a mano nella revisione
    out.push(Math.min(Math.max(t, s.t0 + .25), Math.max(s.t0 + .25, s.t1 - .4)));
  });
  return out;
}
function postoVideo(R, fuoco) {            // dove mettere il video 1080×1920 perché copra il rettangolo R
  if (R === PIENO) return { ...PIENO };
  const m = 6, k = Math.max((R.w + 2 * m) / W, (R.h + 2 * m) / H), w = W * k, h = H * k;
  const y = Math.min(R.y - m, Math.max(R.y + R.h + m - h, R.y + R.h / 2 - fuoco * h));
  return { x: R.x + R.w / 2 - w / 2, y, w, h };
}
function regia(pr, piano, opz = {}) {
  const perId = Object.fromEntries((piano.battute || []).map(b => [b.id, b]));
  const durata = piano.durata || 0, fuoco = clamp(pr.fuoco ?? FUOCO, .15, .85), mani = pr.formato === "mani";
  const scene = [];
  for (const s of (pr.copione || {}).scene || []) {
    const bb = (s.battute || []).map(b => perId[b.id]).filter(Boolean);
    // con la mano animata titolo, parola chiave e frase finale li scrive la mano sul foglio: niente cartellino doppio
    if (bb.length) scene.push({ ...s, ...(mani && pr.animata ? { titolo: "", occhiello: "", scritta: "", testo: "" } : {}), bb, t0: bb[0].o0, parole: bb.flatMap(b => b.parole), pagina: !mani && !!CON_PAGINA[s.tipo] });
  }
  scene.forEach((s, i) => { s.t1 = i + 1 < scene.length ? scene[i + 1].t0 : durata; s.n = i; });
  if (scene.length) scene[0].t0 = 0;
  scene.forEach(s => { s.passi = passi(s); });
  // la scritta di una scena «volto» entra quando viene detta
  scene.forEach(s => {
    if (s.tipo !== "volto" || !s.scritta) return;
    const chiavi = s.scritta.split(/\s+/).map(norma).filter(x => x.length >= 4);
    const p = s.parole.find(p => chiavi.some(ch => ch === norma(p.w)));
    s.tScritta = Math.min(p ? p.t - .1 : s.t0 + .4, Math.max(s.t0, s.t1 - 1));
  });
  // il riquadro del volto nel tempo: pieno o in finestra, con un passaggio morbido a ogni cambio di scena
  const finestre = [], video = [];
  const metti = (t, pag) => {
    const R = pag ? FINESTRA : PIENO;
    finestre.push({ t, ...R, pag: pag ? 1 : 0 }); video.push({ t, ...postoVideo(R, fuoco) });
  };
  metti(0, scene.length ? scene[0].pagina : false);
  scene.forEach((s, i) => {
    if (!i || s.pagina === scene[i - 1].pagina) return;
    const fine = Math.min(s.t0 + CAMBIO, Math.max(s.t0 + .1, s.t1 - .05));
    metti(s.t0, scene[i - 1].pagina); metti(fine, s.pagina);
  });
  return { scene, carte: pr.sottotitoli === false ? [] : sottotitoli(piano.battute || []), finestre, video, durata,
    fotogrammi: piano.fotogrammi || Math.round(durata * FPS), colore: COLORI[pr.colore] ? pr.colore : "lilla",
    alto: clamp(+pr.alto || 0), testata: pr.testata || "", fonti: pr.fonti || "", profilo: opz.profilo || "",
    mani, veloci: mani && pr.segno_veloce !== false ? (piano.veloci || []).filter(v => v.o1 - v.o0 >= .4 && v.passo >= 1.25) : [] };
}
// Il valore di un campo nel tempo: fermo tra un punto e l'altro, morbido nei passaggi. È la stessa somma che
// ffmpeg calcola per spostare il video, così l'anteprima e il video finito coincidono.
function valore(chiavi, campo, t) {
  let v = chiavi[0][campo];
  for (let i = 1; i < chiavi.length; i++) {
    const a = chiavi[i - 1], b = chiavi[i], d = b[campo] - a[campo], dt = b.t - a.t;
    if (Math.abs(d) < .01) continue;
    v += d * (dt < .5 / FPS ? (t >= b.t ? 1 : 0) : morbido((t - a.t) / dt));
  }
  return v;
}
const rettangolo = (chiavi, t) => ({ x: valore(chiavi, "x", t), y: valore(chiavi, "y", t), w: valore(chiavi, "w", t), h: valore(chiavi, "h", t) });
const chiavi = R => R.video.map(k => ({ t: +k.t.toFixed(4), x: +k.x.toFixed(2), y: +k.y.toFixed(2), w: +k.w.toFixed(2), h: +k.h.toFixed(2) }));
const scenaA = (R, t) => R.scene.find(s => t < s.t1) || R.scene[R.scene.length - 1] || null;

// ---------------------------------------------------------------- pezzi
const _composti = new Map();
function blocco(c, chiave, testo, opz, adattato = false) {
  const k = chiave + "|" + testo + "|" + JSON.stringify(opz);
  if (!_composti.has(k)) {
    if (_composti.size > 600) _composti.clear();
    _composti.set(k, adattato ? adatta(c, testo, opz) : componi(c, testo, opz));
  }
  return _composti.get(k);
}
// Un cartellino di carta con il bordo a matita: il fondo delle scritte che stanno sopra il video
function cartellino(c, x, y, w, h, a, chiave) {
  if (a <= 0) return;
  c.save(); c.globalAlpha *= clamp(a * 1.5);
  rett(c, x, y, w, h, { fondo: CARTA, bordo: 0, chiave }); c.restore();
  rett(c, x, y, w, h, { bordo: 5, a, chiave });
}
function sottotitolo(c, R, t, pag) {
  const i = R.carte.findIndex(k => t >= k.t0 - .04 && t < k.t1);
  if (i < 0) return;
  const k = R.carte[i], prima = R.carte[i - 1];
  let j = -1;
  k.parole.forEach((p, q) => { if (t >= p.t - .04) j = q; });
  S(i * 100 + j);
  // se la carta di prima è appena finita il cartellino resta dov'è: cambia solo il testo
  const a = prima && k.t0 - prima.t1 < .05 ? 1 : entra(t, k.t0 - .04, .14);
  const segnato = k.parole.map((p, q) => q === j ? "[[" + p.w + "]]" : p.w).join(" ");
  const sulVolto = clamp(1 - pag * 2.2), sullaPagina = clamp((pag - .45) / .4);
  if (sullaPagina > 0) {
    const b = blocco(c, "sp", segnato, { px: 54, peso: 800, fam: F_TIT, larg: 900, inter: 1.12, bilancia: true });
    scrivi(c, b, W / 2 - b.box / 2, RIGA_SOTTO - b.alt / 2, { a: a * sullaPagina, ev: 1, tinta: R.colore, centro: true, salita: 0 });
  }
  if (sulVolto > 0) {
    const b = blocco(c, "sv", segnato, { px: 60, peso: 800, fam: F_TIT, larg: 780, inter: 1.12, bilancia: true });
    const w = b.larg + 76, h = b.alt + 50, x = 500 - w / 2, y = Math.min(1300 - h / 2, 1452 - h);
    c.save(); c.globalAlpha *= sulVolto;
    cartellino(c, x, y, w, h, a, "sott");
    scrivi(c, b, 500 - b.box / 2, y + 25, { a, ev: 1, tinta: R.colore, centro: true, salita: 0 });
    c.restore();
  }
}
// Il titolo, la parola chiave e la chiusura: cartellini sopra il volto a tutto schermo. Di serie stanno in alto, dove
// chi si riprende lascia l'aria sopra la testa; con `alto` scendono, fino a fermarsi appena sopra i sottotitoli.
function inAlto(c, R, t, s, visibile) {
  const esce = 1 - corre(t, s.t1 - .25, .25) * (R.scene[s.n + 1] ? 1 : 0);
  const a0 = Math.min(visibile, esce);
  if (a0 <= 0) return;
  const posto = h => ALTO_Y + R.alto * Math.max(0, SOTTO_Y - h - ALTO_Y);
  c.save(); c.globalAlpha *= a0;
  if (s.tipo === "apertura" && (s.titolo || s.occhiello)) {
    const a = entra(t, s.t0 + .05, .45), occ = (s.occhiello || R.testata || "").toUpperCase();
    const b = s.titolo ? blocco(c, "tit", s.titolo, { max: 76, min: 46, larg: 860, righe: 3, inter: 1.08, bilancia: true }, true) : { alt: 0 };
    const h = 44 + (occ ? 58 : 0) + b.alt + 40, y0 = posto(h);
    cartellino(c, 64, y0, 952, h, a, "apertura");
    if (occ) scritta(c, occ, 110, y0 + 44 + 30, { px: 30, peso: 700, centro: false, colore: GRIGIO, a: entra(t, s.t0 + .25, .35) });
    if (s.titolo) scrivi(c, b, 110, y0 + 44 + (occ ? 58 : 0), { a: entra(t, s.t0 + .3, .45), tinta: R.colore });
  } else if (s.tipo === "volto" && s.scritta) {
    const a = entra(t, s.tScritta, .35);
    const b = blocco(c, "scr", "[[" + s.scritta + "]]", { max: 66, min: 40, larg: 820, righe: 2, inter: 1.1 }, true);
    const h = b.alt + 56, y0 = posto(h);
    cartellino(c, 64, y0, b.larg + 92, h, a, "scritta");
    scrivi(c, b, 110, y0 + 28, { a, ev: dolce(corre(t, s.tScritta + .25, .5)), tinta: R.colore });
  } else if (s.tipo === "chiusura" && (s.testo || R.fonti)) {
    const a = entra(t, s.t0 + .15, .45);
    const b = s.testo ? blocco(c, "chi", s.testo, { max: 70, min: 44, larg: 860, righe: 3, inter: 1.08, bilancia: true }, true) : { alt: 0 };
    const fonti = R.fonti ? blocco(c, "fon", R.fonti, { px: 30, peso: 600, fam: F_TXT, larg: 860, inter: 1.3, fonti: true }) : null;
    const firma = [R.testata, R.profilo ? "@" + R.profilo : ""].filter(Boolean).join("  ·  ");
    const h = 44 + b.alt + (fonti ? 30 + fonti.alt : 0) + (firma ? 56 : 0) + 40, y0 = posto(h);
    cartellino(c, 64, y0, 952, h, a, "chiusura");
    let y = y0 + 44;
    if (s.testo) { scrivi(c, b, 110, y, { a: entra(t, s.t0 + .35, .45), tinta: R.colore }); y += b.alt; }
    if (fonti) { y += 30; scrivi(c, fonti, 110, y, { a: entra(t, s.t0 + .7, .4), colore: GRIGIO }); y += fonti.alt; }
    if (firma) scritta(c, firma, 110, y + 46, { px: 28, peso: 700, centro: false, colore: INK, a: entra(t, s.t0 + .9, .4) });
  }
  c.restore();
}

// «Mani e voce»: quando il video delle mani scorre più veloce del vero lo si dice, con un cartellino piccolo in alto
// a destra (sotto i comandi di Instagram non si leggerebbe)
function veloce(c, R, t) {
  const v = R.veloci.find(v => t >= v.o0 && t < v.o1);
  if (!v) return;
  const a = Math.min(entra(t, v.o0, .2), 1 - corre(t, v.o1 - .2, .2));
  if (a <= 0) return;
  const testo = "» ×" + (v.passo >= 9.5 ? Math.round(v.passo) : String(Math.round(v.passo * 2) / 2).replace(".", ","));
  S(Math.round(v.passo * 2));
  const w = 60 + testo.length * 25, x = W - 64 - w, y = 150;
  cartellino(c, x, y, w, 70, a, "veloce");
  scritta(c, testo, x + w / 2, y + 48, { px: 36, peso: 800, colore: INK, a });
}

// ---------------------------------------------------------------- gli schemi sulla pagina
// Ogni schema misura prima quanto è alto tutto intero (titolo compreso) e si mette un po' sopra il centro del suo
// spazio: il posto di ogni voce non cambia mentre le voci compaiono.
function testa(c, s) {
  if (!s.titolo) return { b: null, alt: 0 };
  const b = blocco(c, "tp", s.titolo, { max: 60, min: 40, larg: PAGINA.w - 20, righe: 2, inter: 1.08, bilancia: true }, true);
  return { b, alt: b.alt + 40 };
}
function posa(c, s, t, tinta, T, alto) {          // scrive il titolo e rende la y da cui parte il resto
  const y = PAGINA.y + Math.max(0, (PAGINA.y1 - PAGINA.y - T.alt - alto) * .42);
  if (T.b) scrivi(c, T.b, PAGINA.x, y, { a: entra(t, s.t0 + .3, .4), tinta });
  return y + T.alt;
}
// Lo schema vuoto, a matita leggera, c'è dall'inizio della scena: si vede subito quante voci sono, e ognuna si
// ripassa e si riempie quando viene nominata
const LEGGERA = .2;
function elenco(c, s, t, tinta) {
  const T = testa(c, s), spazio = PAGINA.y1 - PAGINA.y - T.alt, voci = s.voci || [];
  let px = voci.length <= 3 ? 58 : 52, blocchi, riga, salto, alto;
  for (; px >= 32; px -= 2) {
    riga = px * 1.46; salto = px * .6;
    blocchi = voci.map((v, k) => blocco(c, "el" + k, v, { px, peso: 700, fam: F_TIT, larg: PAGINA.w - riga - 34, inter: 1.14 }));
    alto = blocchi.reduce((n, b) => n + Math.max(b.alt, riga) + salto, -salto);
    if (alto <= spazio) break;
  }
  const r = riga / 2, vuoto = dolce(corre(t, s.t0 + .3, .5));
  let y = posa(c, s, t, tinta, T, alto);
  blocchi.forEach((b, k) => {
    const a = entra(t, s.passi[k], .4), h = Math.max(b.alt, riga), cy = y + h / 2;
    if (vuoto > 0 && a < 1) {
      c.save(); c.globalAlpha *= LEGGERA * vuoto; c.lineWidth = 4.5; c.strokeStyle = INK; c.beginPath(); c.arc(PAGINA.x + r, cy, r - 2, 0, 7); c.stroke();
      scritta(c, String(k + 1), PAGINA.x + r, cy + px * .29, { px: px * .8, peso: 800 }); c.restore();
    }
    if (a > 0) {
      c.save(); c.globalAlpha *= clamp(a * 1.6); c.beginPath(); c.arc(PAGINA.x + r, cy, r - 2, 0, 7); c.fillStyle = matita(c, tinta); c.fill(); c.restore();
      c.lineWidth = 4.5; c.strokeStyle = INK; c.lineCap = "round"; c.beginPath(); c.arc(PAGINA.x + r, cy, r - 2, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * clamp(a * 1.4)); c.stroke();
      scritta(c, String(k + 1), PAGINA.x + r, cy + px * .29, { px: px * .8, peso: 800, a });
      scrivi(c, b, PAGINA.x + riga + 34, cy - b.alt / 2, { a, tinta });
    }
    y += h + salto;
  });
}
function catena(c, s, t, tinta) {
  const T = testa(c, s), spazio = PAGINA.y1 - PAGINA.y - T.alt, voci = s.voci || [], n = voci.length || 1;
  const salto = clamp(spazio * .09, 38, 60), h = clamp((spazio - (n - 1) * salto) / n, 70, n <= 3 ? 150 : 132), w = 720, x = W / 2 - w / 2;
  const vuoto = dolce(corre(t, s.t0 + .3, .5));
  let y = posa(c, s, t, tinta, T, n * h + (n - 1) * salto);
  voci.forEach((v, k) => {
    const a = entra(t, s.passi[k], .45);
    // la freccia arriva quando ci sono tutti e due i riquadri che unisce
    const af = k ? corre(t, Math.max(s.passi[k] - .3, s.passi[k - 1] + .1), .35) : 0;
    if (vuoto > 0 && (a < 1 || (k && af < 1))) {
      c.save(); c.globalAlpha *= LEGGERA * vuoto;
      if (a < 1) rett(c, x, y, w, h, { bordo: 5, chiave: "cat" + k });
      if (k && af < 1) freccia(c, W / 2, y - salto + 8, W / 2, y - 10, { chiave: "cat" + k, punta: 18 });
      c.restore();
    }
    if (k) freccia(c, W / 2, y - salto + 8, W / 2, y - 10, { a: af, chiave: "cat" + k, punta: 18 });
    if (a > 0) {
      rett(c, x, y, w, h, { fondo: matita(c, tinta), bordo: 5, a, chiave: "cat" + k });
      const b = blocco(c, "ca" + k, v, { max: Math.min(60, h * .46), min: 26, larg: w - 64, righe: 2, inter: 1.08, bilancia: true }, true);
      scrivi(c, b, x + 32, y + h / 2 - b.alt / 2, { a: clamp(a * 1.3), centro: true, salita: 10 });
    }
    y += h + salto;
  });
}
function confronto(c, s, t, tinta) {
  const T = testa(c, s), col = s.colonne || ["", ""], voci = s.voci || [], capi = col[0] || col[1] ? 104 : 0;
  const spazio = PAGINA.y1 - PAGINA.y - T.alt - capi - 20, lc = 440, xs = [PAGINA.x, PAGINA.x + PAGINA.w - lc];
  let blocchi, salto, alto;
  const altezza = r => Math.max(blocchi[r].alt, (blocchi[r + 1] || { alt: 0 }).alt);
  const prova = px => {
    salto = px * .8;
    blocchi = voci.map((v, k) => blocco(c, "cv" + k, v, { px, peso: 600, fam: F_TXT, larg: lc - 10, inter: 1.24, bilancia: true }));
    alto = -salto;
    for (let r = 0; r < blocchi.length; r += 2) alto += altezza(r) + salto;
    return blocchi.reduce((n, b) => n + b.righe.length, 0);
  };
  // il corpo più grande che ci sta; sopra quello di base solo se non manda a capo più di prima
  const righeBase = prova(44);
  for (let px = 56; px >= 28; px -= 4) { const righe = prova(px); if (alto <= spazio && (px <= 44 || righe <= righeBase)) break; }
  const y0 = posa(c, s, t, tinta, T, capi + 20 + Math.max(alto, 60)), yv = y0 + capi, a0 = entra(t, s.t0 + .35, .4);
  col.forEach((nome, k) => {
    if (!nome) return;
    const b = blocco(c, "cc" + k, "[[" + nome + "]]", { max: 64, min: 34, larg: lc, righe: 1 }, true);
    scrivi(c, b, xs[k], y0, { a: a0, ev: dolce(corre(t, s.t0 + .6 + k * .15, .5)), tinta });
  });
  linea(c, [[W / 2, yv - 4], [W / 2, yv + 20 + Math.max(alto, 60) + 10]], { spessore: 4, a: dolce(corre(t, s.t0 + .4, .6)), chiave: "cfr" });
  let y = yv + 20;
  for (let r = 0; r < blocchi.length; r += 2) {
    [0, 1].forEach(k => { const b = blocchi[r + k]; if (b) scrivi(c, b, xs[k], y, { a: entra(t, s.passi[r + k], .4), colore: TESTO, tinta }); });
    y += altezza(r) + salto;
  }
}
function matrice(c, s, t, tinta) {
  const T = testa(c, s), col = s.colonne || ["", ""], rig = s.righe || ["", ""], voci = s.voci || [];
  const lr = 176, gap = 14, lw = (PAGINA.w - lr - gap) / 2, lh = Math.min(250, (PAGINA.y1 - PAGINA.y - T.alt - 70 - gap) / 2);
  const y0 = posa(c, s, t, tinta, T, 70 + 2 * lh + gap), yc = y0 + 70, a0 = entra(t, s.t0 + .35, .4);
  col.forEach((nome, k) => {
    if (!nome) return;
    const b = blocco(c, "mc" + k, nome, { max: 44, min: 28, larg: lw - 10, righe: 1 }, true);
    scrivi(c, b, PAGINA.x + lr + k * (lw + gap) + 5, y0 + 4, { a: a0, centro: true });
  });
  rig.forEach((nome, k) => {
    if (!nome) return;
    const b = blocco(c, "mr" + k, nome, { max: 42, min: 26, larg: lr - 16, righe: 2, inter: 1.06 }, true);
    scrivi(c, b, PAGINA.x, yc + k * (lh + gap) + lh / 2 - b.alt / 2, { a: a0 });
  });
  voci.slice(0, 4).forEach((v, k) => {
    const x = PAGINA.x + lr + (k % 2) * (lw + gap), y = yc + Math.floor(k / 2) * (lh + gap), a = entra(t, s.passi[k], .45);
    rett(c, x, y, lw, lh, { bordo: 4, a: dolce(corre(t, s.t0 + .4 + k * .08, .5)), chiave: "mx" + k });
    if (a <= 0) return;
    c.save(); c.globalAlpha *= clamp(a * 1.4); rett(c, x, y, lw, lh, { fondo: matita(c, tinta), bordo: 0, chiave: "mx" + k }); c.restore();
    rett(c, x, y, lw, lh, { bordo: 4, chiave: "mx" + k });
    const b = blocco(c, "mv" + k, v, { max: 44, min: 28, larg: lw - 44, righe: 4, inter: 1.1, bilancia: true }, true);
    scrivi(c, b, x + 22, y + lh / 2 - b.alt / 2, { a, centro: true, salita: 10 });
  });
}
function andamento(c, s, t, tinta) {
  const T = testa(c, s), alto = Math.min(560, PAGINA.y1 - PAGINA.y - T.alt), y0 = posa(c, s, t, tinta, T, alto);
  const g = datiGrafico(s), tutto = tempiGrafico(g.fasi).tutto, tempo = Math.max(1.5, s.t1 - s.t0 - 1.1), tg = (t - s.t0 - .35) * Math.max(1, tutto / tempo);
  S(clamp(tg / tutto));
  if (tg > 0) grafico(c, PAGINA.x + 16, y0, PAGINA.w - 32, alto, tg, { ...g, tinta, chiave: "par" + s.id });
}
const SCHEMI = { elenco, catena, confronto, matrice, grafico: andamento };

// Il contorno del riquadro del volto mentre si sposta: il tratto è quello del riquadro fermo (calcolato una volta),
// portato sul rettangolo di adesso; il «mosso» cresce con la pagina, così a tutto schermo il bordo è dritto
function contorno(F, pag) {
  const q = FINESTRA, angoli = [[q.x, q.y], [q.x + q.w, q.y], [q.x + q.w, q.y + q.h], [q.x, q.y + q.h]];
  const mosso = mossa(angoli, { chiuso: true, amp: 3.2, chiave: "finestra" }), dritto = mossa(angoli, { chiuso: true, amp: 0, chiave: "finestra" });
  const k = clamp(pag * 1.4);
  return dritto.map(([x, y], i) => [F.x + (x - q.x) / q.w * F.w + (mosso[i][0] - x) * k, F.y + (y - q.y) / q.h * F.h + (mosso[i][1] - y) * k]);
}

// ---------------------------------------------------------------- il fotogramma
// Disegna le grafiche al secondo t su un contesto 1080×1920 (sopra quello che c'è già: il video nell'anteprima,
// niente nell'esportazione). Rende la firma: due fotogrammi con la stessa firma sono identici.
function disegna(c, R, t) {
  FIRMA = []; A.azzera();
  const s = scenaA(R, t);
  if (!s) return "vuoto";
  FIRMA.push(s.n);
  const pag = S(valore(R.finestre, "pag", t)), F = rettangolo(R.finestre, t);
  if (pag > .001) {
    // la carta, con il buco da cui si vede il volto: lo stesso contorno mosso che poi viene ripassato a matita
    const pts = contorno(F, pag);
    const percorso = () => { c.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) c.lineTo(pts[i][0], pts[i][1]); c.closePath(); };
    c.save(); c.beginPath(); c.rect(0, 0, W, H); percorso(); c.clip("evenodd"); carta(c); c.restore();
    c.save(); c.globalAlpha *= clamp(pag * 1.5); c.lineWidth = 6; c.strokeStyle = INK; c.lineJoin = "round";
    c.beginPath(); percorso(); c.stroke(); c.restore();
  }
  // lo schema della scena (e, mentre la pagina cambia, quello della scena prima che se ne va)
  const sullaPagina = clamp((pag - .55) / .45);
  if (s.pagina && sullaPagina > 0) {
    const prima = R.scene[s.n - 1], cambia = prima && prima.pagina ? corre(t, s.t0, .3) : 1;
    c.save(); c.globalAlpha *= sullaPagina * cambia * (1 - (R.scene[s.n + 1] ? corre(t, s.t1 - .2, .2) : 0));
    SCHEMI[s.tipo](c, s, t, R.colore); c.restore();
  }
  if (!s.pagina) inAlto(c, R, t, s, clamp(1 - pag * 2.5));
  if (R.veloci.length) veloce(c, R, t);
  sottotitolo(c, R, t, pag);
  return FIRMA.join(",");
}
// L'anteprima nella pagina: il video al suo posto, poi le grafiche; con `guide` le zone che Instagram copre
function anteprima(canvas, R, t, video, scala, { guide = false } = {}) {
  const c = tela(canvas, scala);
  c.fillStyle = CARTA; c.fillRect(0, 0, W, H);
  if (video && (video.readyState === undefined || video.readyState >= 2) && R.video.length) {     // un video, o un'immagine ferma al suo posto
    const g = rettangolo(R.video, t);
    try { c.drawImage(video, g.x, g.y, g.w, g.h); } catch (e) { /* il video non è ancora leggibile */ }
  }
  const firma = disegna(c, R, t);
  if (guide) zone(c, "reel");
  return firma;
}
// Lo schema di una scena com'è alla fine, su un foglio bianco: in «mani e voce» è il modello da copiare a mano.
// Rende false se la scena non ha uno schema (apertura, scrivi e parla, chiusura).
function modello(canvas, s, colore, scala = .5) {
  if (!SCHEMI[s.tipo]) return false;
  const y0 = PAGINA.y - 40, alto = PAGINA.y1 + 60 - y0;        // il foglio comincia e finisce con lo schema
  canvas.width = Math.round(W * scala); canvas.height = Math.round(alto * scala);
  const c = canvas.getContext("2d");
  FIRMA = []; A.azzera();
  c.setTransform(scala, 0, 0, scala, 0, -y0 * scala); c.globalAlpha = 1; c.textAlign = "left"; c.setLineDash([]);
  c.fillStyle = CARTA; c.fillRect(0, 0, W, H);
  SCHEMI[s.tipo](c, { ...s, t0: 0, t1: 1000, passi: (s.voci || []).map(() => 0), parole: [] }, 900, COLORI[colore] ? colore : "lilla");
  return true;
}
function fotogramma(canvas, R, t) {
  const c = tela(canvas, 1);
  c.clearRect(0, 0, W, H);
  return disegna(c, R, t);
}

return { W, H, FPS, regia, disegna, anteprima, fotogramma, chiavi, modello, scenaA, sottotitoli, passi, valore, pronto: V.pronto, FINESTRA, PAGINA };
})();
