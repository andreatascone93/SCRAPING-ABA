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
      if (riga && c.measureText(prova).width > larg) { out.push(riga); riga = parola; } else riga = prova;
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
    if (r.length * px * interlinea <= alt) return { px, r };
  }
  font(c, peso, min, fam);
  const r = righe(c, testo, larg), quante = Math.max(1, Math.floor(alt / (min * interlinea)));
  if (r.length > quante) { r.length = quante; r[quante - 1] = r[quante - 1].replace(/\s*\S*$/, "") + "…"; }
  return { px: min, r };
}
function scrivi(c, blocco, x, y, interlinea, colore = INK) {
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
function piede(c, p, n, tot, scuro = false) {
  font(c, 700, 30, F_TIT); c.fillStyle = INK; c.textBaseline = "alphabetic";
  if (D.profilo) c.fillText("@" + D.profilo, 80, H - 70);
  const t = `${n} / ${tot}`; c.fillText(t, W - 80 - c.measureText(t).width, H - 70);
}
function testa(c, p) {
  if (!D.profilo) return;
  font(c, 700, 30, F_TIT); c.fillStyle = INK; c.textBaseline = "alphabetic";
  const t = "@" + D.profilo; c.fillText(t, W - 80 - c.measureText(t).width, 112);
}

function copertina(c, p, col, tot) {
  c.fillStyle = col[0]; c.fillRect(0, 0, W, H);
  pillola(c, p.tipo === "gruppo" ? "COSA DICE LA RICERCA" : p.articolo.fonte === "letto" ? "HO LETTO PER TE" : "NUOVO STUDIO", 80, 70, { px: 28 });
  testa(c, p);
  const g = adatta(c, p.gancio, { peso: 800, fam: F_TIT, max: 118, min: 66, larg: W - 160, alt: 600, interlinea: 1.06 });
  let y = 250;
  // evidenziatore sotto l'ultima riga del titolo (la «postilla»)
  font(c, 800, g.px, F_TIT);
  const ultima = g.r[g.r.length - 1] || "", yu = y + (g.r.length - 1) * g.px * 1.06;
  c.fillStyle = p.colore === "limone" ? "#fff" : COLORI.limone[0];
  tracciato(c, 66, yu + g.px * .42, c.measureText(ultima).width + 30, g.px * .62, 10); c.fill();
  y = scrivi(c, g, 80, y, 1.06);
  if (p.sottotitolo) {
    font(c, 600, 40, F_TXT);
    const s = adatta(c, p.sottotitolo, { peso: 600, fam: F_TXT, max: 42, min: 32, larg: W - 160 - 80, alt: 220, interlinea: 1.32 });
    const h = s.r.length * s.px * 1.32 + 72;
    const ys = Math.min(y + 56, H - 260 - h);
    scatola(c, 80, ys, W - 160, h, { r: 32 });
    scrivi(c, s, 120, ys + 36, 1.32);
  }
  const fonte = p.tipo === "gruppo" ? [`${(p.articoli || []).length} studi a confronto`, p.articolo.anno].filter(Boolean).join(" · ")
    : [p.articolo.rivista, p.articolo.anno].filter(Boolean).join(" · ");
  if (fonte) pillola(c, fonte, 80, H - 150, { px: 26, peso: 600, fam: F_TXT, maxLarg: 640 });
  pillola(c, "Scorri  →", W - 80, H - 150, { px: 28, fondo: INK, colore: "#fff", destra: true });
}

function contenuto(c, p, col, s, k, n, tot) {
  c.fillStyle = col[1]; c.fillRect(0, 0, W, H);
  // numero della slide
  scatola(c, 80, 64, 76, 76, { fondo: col[0], r: 38, ombra: 6, bordo: 5 });
  font(c, 800, 38, F_TIT); c.fillStyle = INK; c.textBaseline = "middle"; c.textAlign = "center";
  c.fillText(String(k), 118, 104); c.textAlign = "left";
  testa(c, p);
  const x = 80, y = 190, w = W - 160, h = 1010, pad = 70;
  scatola(c, x, y, w, h, { r: 40, ombra: 16 });
  const t = adatta(c, s.titolo || "", { peso: 800, fam: F_TIT, max: 76, min: 50, larg: w - 2 * pad, alt: 260, interlinea: 1.08 });
  let yy = scrivi(c, t, x + pad, y + pad, 1.08);
  c.fillStyle = col[0]; tracciato(c, x + pad, yy + 26, 150, 16, 8); c.fill(); c.lineWidth = 4; c.strokeStyle = INK; c.stroke();
  yy += 86;
  // numero grande in trasparenza, in basso a destra nel riquadro
  font(c, 800, 300, F_TIT); c.fillStyle = col[0]; c.textBaseline = "alphabetic"; c.globalAlpha = .55;
  const num = String(k).padStart(2, "0"); c.fillText(num, x + w - pad + 20 - c.measureText(num).width, y + h - 34); c.globalAlpha = 1;
  const b = adatta(c, s.testo || "", { peso: 500, fam: F_TXT, max: 58, min: 34, larg: w - 2 * pad, alt: y + h - 250 - yy, interlinea: 1.4 });
  scrivi(c, b, x + pad, yy, 1.4, "#2b2833");
  piede(c, p, n, tot);
}

function pratica(c, p, col, n, tot) {
  c.fillStyle = col[0]; c.fillRect(0, 0, W, H);
  testa(c, p);
  pillola(c, "IN PRATICA", 80, 70, { fondo: INK, colore: "#fff", px: 28 });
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
  c.fillStyle = col[1]; c.fillRect(0, 0, W, H);
  testa(c, p);
  pillola(c, "LE FONTI", 80, 70, { px: 28 });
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
  const inv = adatta(c, "Ti è stato utile? Salvalo e mandalo a chi lavora con te.", { peso: 800, fam: F_TIT, max: 60, min: 40, larg: w - 2 * pad, alt: 200, interlinea: 1.1 });
  const hi = inv.r.length * inv.px * 1.1 + 2 * pad + (D.profilo ? 100 : 0);
  const yi = Math.min(Math.max(yMin, 720), H - 150 - hi);
  scatola(c, x, yi, w, hi, { fondo: col[0], r: 40, ombra: 16 });
  const yf = scrivi(c, inv, x + pad, yi + pad, 1.1);
  if (D.profilo) pillola(c, "Segui @" + D.profilo, x + pad, yf + 40, { px: 30, fondo: INK, colore: "#fff" });
}

function fonte(c, p, col, n, tot) {
  if (p.tipo === "gruppo") return fonti(c, p, col, n, tot);
  c.fillStyle = col[1]; c.fillRect(0, 0, W, H);
  testa(c, p);
  pillola(c, "LA FONTE", 80, 70, { px: 28 });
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
  return [{ tipo: "copertina" }, ...p.slide.map((s, i) => ({ tipo: "contenuto", s, k: i + 1 })), { tipo: "pratica" }, { tipo: "fonte" }]
    .filter(x => x.tipo !== "pratica" || p.in_pratica);
}

function disegna(canvas, p, voce, n, tot, scala) {
  canvas.width = Math.round(W * scala); canvas.height = Math.round(H * scala);
  const c = canvas.getContext("2d");
  c.setTransform(scala, 0, 0, scala, 0, 0);
  const col = COLORI[p.colore] || COLORI.lilla;
  if (voce.tipo === "copertina") copertina(c, p, col, tot);
  else if (voce.tipo === "contenuto") contenuto(c, p, col, voce.s, voce.k, n, tot);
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
  if (btnPrepara.dataset.rifai && !confirm("Claude riscrive le bozze di questa settimana (i post approvati restano). Procedo?")) return;
  btnPrepara.disabled = true;
  try { const r = await api("/api/divulgazione/prepara", { settimana: D.sid }); await segui(r.lavoro, document.getElementById("d-av")); }
  catch (e) { toast(e.message, 6000); }
  btnPrepara.disabled = false;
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

const piano = D.piano.map(v => ({ ...v }));
const boxPiano = document.getElementById("p-piano");
function disegnaPiano() {
  boxPiano.innerHTML = piano.map((v, i) => `
    <div class="d-piano-riga" data-i="${i}">
      <span class="d-slide-num">${i + 1}</span>
      <select data-k="giorno" aria-label="Giorno">${D.giorni.map((g, k) => `<option value="${k}" ${k === v.giorno ? "selected" : ""}>${g[0].toUpperCase() + g.slice(1)}</option>`).join("")}</select>
      <select data-k="tipo" aria-label="Tipo di post">${Object.entries(D.tipi).map(([k, t]) => `<option value="${k}" ${k === v.tipo ? "selected" : ""}>${t}</option>`).join("")}</select>
      ${v.tipo === "argomento" ? `<select data-k="argomento" aria-label="Argomento">${opzioniArgomento(v.argomento, true)}</select>` : `<span class="d-piano-vuoto"></span>`}
      <button type="button" class="d-piano-via" title="Togli dal piano" aria-label="Togli dal piano" ${piano.length < 2 ? "disabled" : ""}>×</button>
    </div>`).join("");
}
disegnaPiano();
boxPiano.addEventListener("change", e => {
  const r = e.target.closest(".d-piano-riga"); if (!r) return;
  const v = piano[+r.dataset.i], k = e.target.dataset.k;
  v[k] = k === "giorno" ? +e.target.value : e.target.value;
  if (k === "tipo") { v.argomento = ""; disegnaPiano(); }
});
boxPiano.addEventListener("click", e => {
  if (!e.target.closest(".d-piano-via")) return;
  piano.splice(+e.target.closest(".d-piano-riga").dataset.i, 1); disegnaPiano();
});
document.getElementById("p-piano-aggiungi").addEventListener("click", () => {
  if (piano.length >= 7) return toast("Al massimo 7 post a settimana");
  const liberi = [0, 1, 2, 3, 4, 5, 6].filter(g => !piano.some(v => v.giorno === g));
  piano.push({ giorno: liberi[0] ?? 0, tipo: "singolo", argomento: "" }); disegnaPiano();
});

document.getElementById("p-salva").addEventListener("click", async () => {
  try {
    await api("/api/divulgazione/preferenze", { profilo: document.getElementById("p-profilo").value,
      pubblico: document.getElementById("p-pubblico").value, auto: document.getElementById("p-auto").checked, piano });
    toast("Piano salvato: vale dalla prossima preparazione"); setTimeout(() => location.reload(), 900);
  } catch (e) { toast(e.message, 5000); }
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
    try { const r = await api("/api/divulgazione/scelti", { settimana: D.sid, uids: [...scelti.keys()], sostituisci: box.dataset.sostituisci || "" }); await segui(r.lavoro, av); }
    catch (e) { toast(e.message, 6000); }
    btn.disabled = false;
  });
  cerca();
}
document.querySelectorAll(".d-scegli").forEach(sceglitore);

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

  function elencoSlideEditor() {
    elenco.innerHTML = p.slide.map((s, i) => `
      <div class="d-slide-voce" data-i="${i}">
        <div class="d-slide-num">${i + 2}</div>
        <div class="d-slide-campi">
          <input type="text" data-s="titolo" value="${esc(s.titolo)}" aria-label="Titolo della slide ${i + 2}">
          <textarea data-s="testo" rows="3" aria-label="Testo della slide ${i + 2}">${esc(s.testo)}</textarea>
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
    p.slide[+v.dataset.i][e.target.dataset.s] = e.target.value; cambia("slide", p.slide);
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
    } else if (a === "rifai") {
      if (confirm("Claude riscrive slide e didascalia di questo post. Le tue modifiche andranno perse. Procedo?"))
        lavoroPost(`/api/divulgazione/${D.sid}/${p.id}/rifai`, {});
    } else if (a === "cambia" && el.value !== "") {
      if (confirm("Claude scrive un nuovo post sull'articolo scelto, al posto di questo. Procedo?"))
        lavoroPost(`/api/divulgazione/${D.sid}/${p.id}/rifai`, { candidato: +el.value });
      el.value = "";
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
