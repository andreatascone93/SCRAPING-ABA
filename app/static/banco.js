// Divulgazione · Banco del post (rifatto il 22/12/2026).
// Il post è fatto di schede con un id stabile. Ogni cambiamento è piccolo: scrivere in una scheda, dividerla,
// unirla alla successiva, spostarla, aggiungerne una in un punto preciso. Claude non riscrive il post: risponde
// e propone le stesse operazioni, da accettare o scartare una per una (vedi app/schede.py).
(() => {
const D = window.DIVULGA, p = D.post;
const { disegna, elencoSlide, esporta, pronto, NOMI_VISIVI, NOMI_SIMBOLI } = window.Carosello;
const sez = document.querySelector(".banco");
const base = `/api/divulgazione/${D.sid}/${p.id}`, banco = `/api/banco/${D.sid}/${p.id}`;
const MAX = D.max_schede || 17;
const $ = id => document.getElementById(id);
const DPR = Math.min(2, window.devicePixelRatio || 1);

function attesa(f, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; }
const nuovoId = () => Math.random().toString(36).slice(2, 8).padEnd(6, "0");
const quanteParole = t => (String(t || "").trim().match(/\S+/g) || []).length;
const corto = (t, n = 46) => { t = String(t || "").trim(); return t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t; };
async function segui(jid, box) {
  try { await seguiLavoro(jid, box || $("k-av"), { suggerimento: "Puoi cambiare pagina: ti avviso quando ha finito." }); location.reload(); }
  catch (e) { toast(e.message, 6000); }
}

// ---------------------------------------------------------------- salvataggio automatico
let modifiche = {}, inCorso = null;
const dico = t => { const el = $("k-salvato"); if (el) el.textContent = t; };
async function manda() {
  if (!Object.keys(modifiche).length) return;
  const m = modifiche; modifiche = {};
  dico("Salvo…");
  try {
    const r = await api(base, m);
    const t = sez.querySelector(".d-da-copiare"); if (t && r) t.value = r.da_copiare;
    dico(Object.keys(modifiche).length ? "…" : "Salvato");
  } catch (e) { modifiche = { ...m, ...modifiche }; dico("Non salvato"); toast(e.message, 5000); }
}
const salva = attesa(() => { inCorso = manda(); }, 800);
const salvaSubito = async () => { if (inCorso) await inCorso; await manda(); };
window.addEventListener("beforeunload", () => {
  if (Object.keys(modifiche).length) navigator.sendBeacon?.(base, new Blob([JSON.stringify(modifiche)], { type: "application/json" }));
});
const cambia = (campo, valore) => { modifiche[campo] = valore; dico("…"); salva(); };

// ---------------------------------------------------------------- annulla
// Prima di ogni cambiamento metto da parte il testo del post: «Annulla» lo rimette e lo salva.
const CAMPI = ["gancio", "sottotitolo", "slide", "in_pratica", "titolo_chiusura", "didascalia", "hashtag", "simbolo", "simbolo_pratica"];
const pila = [];
const istantanea = () => JSON.stringify(CAMPI.map(k => p[k] === undefined ? null : p[k]));
function ricorda(s) {
  s = s || istantanea();
  if (pila[pila.length - 1] !== s) { pila.push(s); if (pila.length > 80) pila.shift(); }
  const b = $("k-annulla"); if (b) b.disabled = !pila.length;
}
function rimetti(s) {
  JSON.parse(s).forEach((v, i) => {
    const k = CAMPI[i];
    if (v === null) delete p[k]; else p[k] = v;
    modifiche[k] = v === null ? (k === "hashtag" ? [] : "") : v;
  });
  dico("…"); salva(); tutto();
  sez.querySelectorAll("[data-campo]").forEach(el => {
    if (el.dataset.campo === "hashtag") el.value = (p.hashtag || []).map(h => "#" + h).join(" ");
    else if (el.dataset.campo in p || CAMPI.includes(el.dataset.campo)) el.value = p[el.dataset.campo] || "";
  });
}
function annulla() {
  const adesso = istantanea();
  let s;
  do { s = pila.pop(); } while (s !== undefined && s === adesso);
  $("k-annulla").disabled = !pila.length;
  if (s === undefined) return toast("Niente da annullare");
  rimetti(s);
  toast("Annullato");
}
// una sola istantanea per ogni «giro» di scrittura in un campo: quando si entra nel campo e si comincia a scrivere
let primaDelCampo = null;
sez.addEventListener("focusin", e => { if (e.target.matches("input[type=text], textarea")) primaDelCampo = istantanea(); });
sez.addEventListener("input", e => { if (primaDelCampo && e.target.matches("[data-s], [data-k], [data-campo]")) { ricorda(primaDelCampo); primaDelCampo = null; } }, true);

// ---------------------------------------------------------------- campi fuori dalle schede (didascalia, note, aspetto)
sez.querySelectorAll("[data-campo]").forEach(el => el.addEventListener("input", () => {
  const v = el.value, k = el.dataset.campo;
  if (k === "hashtag") { p.hashtag = v.split(/[\s,]+/).map(x => x.replace(/^#/, "")).filter(Boolean); cambia("hashtag", p.hashtag); }
  else { p[k] = v; cambia(k, v); }
}));
sez.querySelectorAll(".d-colore").forEach(b => b.addEventListener("click", () => {
  sez.querySelectorAll(".d-colore").forEach(x => x.classList.toggle("acceso", x === b));
  p.colore = b.dataset.colore;
  sez.style.setProperty("--d-colore", `var(--${p.colore})`); sez.style.setProperty("--d-tenue", `var(--${p.colore}-tenue)`);
  cambia("colore", p.colore); ridisegna(); impaginazioni();
}));
const scura = $("k-scura");
if (scura) scura.addEventListener("change", () => { p.chiusura_scura = scura.checked; cambia("chiusura_scura", scura.checked); ridisegna(); });
const pillSalva = $("k-salva");
if (pillSalva) pillSalva.addEventListener("change", () => { p.pillola_salva = pillSalva.checked; cambia("pillola_salva", pillSalva.checked); ridisegna(); });

function impaginazioni() {
  const box = $("k-impaginazioni"); if (!box) return;
  const nomi = JSON.parse(box.dataset.nomi || "{}");
  box.innerHTML = (D.layout || []).map(l => `<button type="button" role="radio" class="k-imp ${l === p.layout ? "acceso" : ""}" data-layout="${l}" title="${esc(nomi[l] || l)}">
    <canvas width="1" height="1"></canvas><span>${esc(nomi[l] || l)}</span></button>`).join("");
  box.querySelectorAll(".k-imp").forEach(b => {
    disegna(b.querySelector("canvas"), { ...p, layout: b.dataset.layout }, { tipo: "copertina" }, 1, elencoSlide(p).length, 84 * DPR / 1080);
    b.addEventListener("click", () => { p.layout = b.dataset.layout; cambia("layout", p.layout); ridisegna(); box.querySelectorAll(".k-imp").forEach(x => x.classList.toggle("acceso", x === b)); });
  });
}

// ---------------------------------------------------------------- le voci del carosello
const voci = $("k-voci");
const cursori = {};          // dove era il cursore nel testo di ogni scheda: «Dividi» taglia lì
let ambito = "";             // la scheda su cui si sta parlando con Claude ("" = tutto il post)
const tagliate = new Set();  // le schede il cui testo non entra nella slide

function elenco() {
  const out = [{ tipo: "copertina", chiave: "copertina" }, ...p.slide.map(s => ({ tipo: "contenuto", s, chiave: s.id })),
    { tipo: "pratica", chiave: "chiusura", vuota: !p.in_pratica }, { tipo: "fonte", chiave: "fonte" }];
  let n = 0;
  out.forEach(v => { v.n = v.vuota ? null : n++; });
  out.tot = n;
  return out;
}
const scheda = id => p.slide.find(s => s.id === id);
const indice = id => p.slide.findIndex(s => s.id === id);

function pittura(cv, v, tot, larg) {
  if (v.n === null) return { tagliato: false };
  return disegna(cv, p, v.tipo === "contenuto" ? { tipo: "contenuto", s: v.s } : { tipo: v.tipo }, v.n + 1, tot, larg * DPR / 1080) || { tagliato: false };
}

function ridisegnaUna(chiave) {
  const el = elenco(), v = el.find(x => x.chiave === chiave); if (!v) return;
  let tagliato = false;
  sez.querySelectorAll(`canvas[data-chiave="${chiave}"]`).forEach(cv => { tagliato = pittura(cv, v, el.tot, +cv.dataset.larg).tagliato || tagliato; });
  if (v.tipo === "contenuto") { if (tagliato) tagliate.add(chiave); else tagliate.delete(chiave); }
  segni(chiave);
}
const ridisegna = attesa(() => { elenco().forEach(v => ridisegnaUna(v.chiave)); conta(); }, 120);
const ridisegnaPresto = attesa(ch => { ridisegnaUna(ch); conta(); }, 160);

// gli avvisi sulla scheda: testo che non entra, scheda ancora da scrivere, proposta di Claude in attesa
function segni(chiave) {
  const s = scheda(chiave), box = voci && voci.querySelector(`.k-voce[data-chiave="${chiave}"]`);
  const fuori = tagliate.has(chiave), vuota = s && !(s.testo || "").trim();
  if (box) {
    box.classList.toggle("vuota", !!vuota);
    box.classList.toggle("fuori", fuori);
    const av = box.querySelector(".k-avviso");
    if (av) { av.classList.toggle("nascosto", !fuori); }
    const par = box.querySelector(".k-parole");
    if (par && s) {
      const n = quanteParole(s.testo);
      par.textContent = vuota ? "ancora da scrivere" : n > 75 && !fuori ? `${n} parole: slide fitta` : `${n} parole`;
      par.classList.toggle("tante", !vuota && n > 75);
    }
  }
  const mini = sez.querySelector(`.k-mini[data-chiave="${chiave}"]`);
  if (mini) { mini.classList.toggle("fuori", fuori); mini.classList.toggle("vuota", !!vuota); }
}
function conta() {
  const el = $("k-conta"); if (!el) return;
  const vuote = p.slide.filter(s => !(s.testo || "").trim()).length, tot = elenco().tot;
  el.innerHTML = [`${p.slide.length} ${p.slide.length === 1 ? "scheda" : "schede"} · ${tot} immagini su 20`,
    vuote ? `<b class="k-segno vuoto">${vuote} da scrivere</b>` : "",
    tagliate.size ? `<b class="k-segno fuori">${tagliate.size} con il testo che non entra</b>` : ""].filter(Boolean).join(" · ");
  if (document.activeElement !== $("c-testo")) composizione();      // le richieste rapide seguono lo stato del post
}

function sceltaVisivo(s, quale, bloccata) {
  const v = s[quale] || "", nomi = quale === "simbolo" ? NOMI_SIMBOLI : NOMI_VISIVI;
  const nome = v ? (nomi[v] || v).replace(/^Simbolo: /, "") : "nessuno";
  return `<button type="button" class="k-scelta" data-m="${quale}" ${bloccata ? "disabled" : ""}>${quale === "simbolo" ? "Simbolo" : "Disegno"}: <b>${esc(nome)}</b> ▾</button>`;
}

// Carosello-gioco: i riquadri delle risposte di una scheda. Sulla scena ci sono solo i riquadri; sulla soluzione
// (la slide dopo) si sceglie quello giusto, che esce segnato.
const opzioniGiusta = s => `<option value="">Nessuna: è la scena, la soluzione sta nella slide dopo</option>`
  + (s.scelte || []).map((x, i) => `<option value="${i}" ${s.giusta === i ? "selected" : ""}>${"ABCDEF"[i]} · ${esc(x)}</option>`).join("");
function risposte(s, b) {
  if (!Array.isArray(s.scelte)) return "";
  return `<div class="k-risposte"><div class="k-risposte-riga">
      <label>Risposte tra cui scegliere, una per riga<textarea data-s="scelte" rows="${Math.max(2, s.scelte.length)}" ${b ? "readonly" : ""}>${esc(s.scelte.join("\n"))}</textarea></label>
      <label>Risposta giusta<select data-s="giusta" ${b ? "disabled" : ""}>${opzioniGiusta(s)}</select></label>
    </div><div><button type="button" class="k-scelta" data-m="via-risposte" ${b ? "disabled" : ""}>× Togli i riquadri da questa scheda</button></div></div>`;
}

function campiVoce(v) {
  if (v.tipo === "copertina") return `
    <div class="k-tipo">Copertina</div>
    <textarea class="k-in-titolo" rows="1" data-k="gancio" placeholder="Il titolo di copertina">${esc(p.gancio || "")}</textarea>
    <textarea data-k="sottotitolo" rows="2" placeholder="Sottotitolo: cosa si capisce leggendo il carosello">${esc(p.sottotitolo || "")}</textarea>
    <div class="k-sotto-testo">${sceltaVisivo(p, "simbolo")}</div>
    <div class="k-attrezzi"><button type="button" class="k-claude" data-m="claude-su" data-su="Sulla copertina: ">✦ Chiedi a Claude</button></div>`;
  if (v.tipo === "pratica") return `
    <div class="k-tipo">Chiusura · <select data-k="titolo_chiusura" aria-label="Titolo della slide finale">${["In pratica", "In sintesi", "Da ricordare"].map(x => `<option value="${x === "In pratica" ? "" : x}" ${x === Carosello.chiusura(p) ? "selected" : ""}>${x}</option>`).join("")}</select></div>
    <textarea data-k="in_pratica" rows="3" placeholder="Il testo dell'ultima slide: la sintesi, o cosa portarsi via">${esc(p.in_pratica || "")}</textarea>
    <div class="k-sotto-testo">${sceltaVisivo({ simbolo: p.simbolo_pratica }, "simbolo").replace('data-m="simbolo"', 'data-m="simbolo_pratica"')}</div>
    <div class="k-attrezzi"><button type="button" class="k-claude" data-m="claude-su" data-su="Sulla slide di chiusura: ">✦ Chiedi a Claude</button></div>`;
  if (v.tipo === "fonte") return `<div class="k-tipo">${p.tipo === "gruppo" ? "Fonti" : "Fonte"}</div><div class="muto piccolo">Questa slide la compone Postilla dai dati ${p.tipo === "gruppo" ? "degli articoli" : "dell'articolo"}: la citazione è sempre giusta. Le fonti si vedono e si aggiungono in «Materiale».</div>`;
  const s = v.s, k = indice(s.id), n = p.slide.length, b = !!s.bloccata;
  return `
    <label class="k-nota ${s.nota ? "" : "nascosto"}"><span>Cosa deve dire</span><textarea data-s="nota" rows="1" placeholder="La riga della scaletta: cosa deve dire questa scheda" ${b ? "readonly" : ""}>${esc(s.nota || "")}</textarea></label>
    <textarea class="k-in-titolo" rows="1" data-s="titolo" placeholder="Titolo: una frase che dice il punto" ${b ? "readonly" : ""}>${esc(s.titolo || "")}</textarea>
    <textarea data-s="testo" rows="5" placeholder="Il testo della scheda. Per un elenco: una voce per riga che comincia con ✓ ✗ → ? ! oppure :nome:" ${b ? "readonly" : ""}>${esc(s.testo || "")}</textarea>
    ${risposte(s, b)}
    <div class="k-avviso nascosto">Il testo non entra nella slide e viene troncato. <button type="button" data-m="dividi">Dividi la scheda</button> <button type="button" data-m="claude-rapido" data-su="Accorcia il testo perché entri nella slide, senza perdere il punto.">✦ Falla accorciare</button></div>
    <div class="k-sotto-testo"><span class="k-parole muto piccolo"></span>${sceltaVisivo(s, "simbolo", b)}${sceltaVisivo(s, "visivo", b)}
      <button type="button" class="k-scelta ${s.nota ? "nascosto" : ""}" data-m="nota" ${b ? "disabled" : ""}>+ nota</button>
      <button type="button" class="k-scelta ${Array.isArray(s.scelte) ? "nascosto" : ""}" data-m="risposte" ${b ? "disabled" : ""} title="Carosello-gioco: i riquadri delle risposte tra cui scegliere, in fondo alla slide">+ risposte</button></div>
    <div class="k-attrezzi">
      <button type="button" class="k-claude" data-m="claude" ${b ? "disabled" : ""}>✦ Chiedi a Claude</button>
      <button type="button" data-m="dividi" ${b ? "disabled" : ""} title="Taglia la scheda in due nel punto in cui è il cursore (o a metà)">Dividi</button>
      <button type="button" data-m="unisci" ${b || k === n - 1 ? "disabled" : ""} title="Unisce questa scheda alla successiva">Unisci alla successiva</button>
      <button type="button" data-m="duplica" ${n >= MAX ? "disabled" : ""}>Duplica</button>
      <button type="button" data-m="su" ${k === 0 ? "disabled" : ""} aria-label="Sposta su" title="Sposta su">↑</button>
      <button type="button" data-m="giu" ${k === n - 1 ? "disabled" : ""} aria-label="Sposta giù" title="Sposta giù">↓</button>
      <button type="button" data-m="blocca" class="${b ? "acceso" : ""}" title="${b ? "Sblocca" : "Blocca: Claude non la cambia"}">${b ? "🔒 Bloccata" : "🔓 Blocca"}</button>
      <button type="button" data-m="ritaglio" title="Metti una copia nei ritagli, per usarla in un altro post">✂ Ai ritagli</button>
      <button type="button" data-m="via" ${n < 2 ? "disabled" : ""} class="rosso">× Elimina</button>
    </div>`;
}

const tra = dopo => `<div class="k-tra" data-dopo="${dopo}"><button type="button" data-m="aggiungi" ${p.slide.length >= MAX ? "disabled" : ""}>＋ Aggiungi una scheda qui</button></div>`;

function elencoVoci() {
  if (!voci) return;
  const el = elenco();
  voci.innerHTML = el.map(v => `
    <section class="riquadro k-voce k-${v.tipo} ${v.s && v.s.bloccata ? "bloccata" : ""} ${ambito && ambito === v.chiave ? "scelta" : ""}" data-chiave="${v.chiave}" id="voce-${v.chiave}">
      <div class="k-numero">${v.n === null ? "–" : v.n + 1}</div>
      <div class="k-anteprima">${v.n === null ? `<div class="k-senza">La slide di chiusura compare quando ne scrivi il testo.</div>`
        : `<canvas data-chiave="${v.chiave}" data-larg="250" class="d-slide k-canvas" aria-label="Slide ${v.n + 1}"></canvas>`}
        <button type="button" class="k-proposta nascosto" data-m="vedi-proposta">✦ Claude propone una modifica</button></div>
      <div class="k-campi">${campiVoce(v)}</div>
    </section>${v.tipo === "copertina" ? tra("inizio") : v.tipo === "contenuto" ? tra(v.chiave) : ""}`).join("");
  voci.querySelectorAll("textarea").forEach(cresci);
  const dopo = $("k-dopo");
  if (dopo) dopo.innerHTML = `<option value="-1">all'inizio</option>` + p.slide.map((s, k) => `<option value="${k}" ${k === p.slide.length - 1 ? "selected" : ""}>dopo «${esc(corto(s.titolo || "scheda " + (k + 1), 30))}»</option>`).join("");
}
function cresci(t) { t.style.height = "auto"; t.style.height = Math.max(t.scrollHeight + 4, t.dataset.s === "testo" ? 120 : 0) + "px"; }

// ---------------------------------------------------------------- il nastro: tutte le slide in fila
const nastro = $("k-nastro");
function nastroDisegna() {
  if (!nastro) return;
  const el = elenco();
  nastro.innerHTML = el.filter(v => v.n !== null).map(v => `
    <button type="button" class="k-mini ${v.tipo === "contenuto" ? "mobile" : ""} ${ambito && ambito === v.chiave ? "scelta" : ""}" data-chiave="${v.chiave}" title="${esc(v.tipo === "contenuto" ? (v.s.titolo || "Scheda senza titolo") : v.tipo === "copertina" ? "Copertina" : v.tipo === "pratica" ? "Chiusura" : "Fonti")}">
      <canvas data-chiave="${v.chiave}" data-larg="76"></canvas><span>${v.n + 1}</span></button>`).join("")
    + `<button type="button" class="k-mini k-mini-piu" data-m="aggiungi-fondo" title="Aggiungi una scheda in fondo" ${p.slide.length >= MAX ? "disabled" : ""}>＋</button>`;
}
if (nastro) {
  nastro.addEventListener("click", e => {
    if (nastro.dataset.trascinato) { delete nastro.dataset.trascinato; return; }
    if (e.target.closest("[data-m='aggiungi-fondo']")) return aggiungi(p.slide.length);
    const m = e.target.closest(".k-mini[data-chiave]"); if (!m) return;
    vista("schede");
    const box = $("voce-" + m.dataset.chiave);
    if (box) { box.scrollIntoView({ behavior: "smooth", block: "center" }); box.classList.add("lampo"); setTimeout(() => box.classList.remove("lampo"), 900); }
  });
}

// Trascinare per riordinare: le righe si scambiano mentre il puntatore le attraversa; alla fine leggo l'ordine.
function trascina(contenitore, selettore, presa, orizzontale, soloMouse) {
  let mossa = null;
  contenitore.addEventListener("pointerdown", e => {
    const h = e.target.closest(presa); if (!h || (soloMouse && e.pointerType !== "mouse") || e.button > 0) return;
    const riga = h.closest(selettore); if (!riga) return;
    mossa = { riga, x: e.clientX, y: e.clientY, partita: false, id: e.pointerId };
  });
  contenitore.addEventListener("pointermove", e => {
    if (!mossa || e.pointerId !== mossa.id) return;
    if (!mossa.partita) {
      if (Math.hypot(e.clientX - mossa.x, e.clientY - mossa.y) < 6) return;
      mossa.partita = true; mossa.riga.classList.add("in-mano");
      try { contenitore.setPointerCapture(e.pointerId); } catch (er) { /* non tutti i puntatori si lasciano catturare */ }
    }
    e.preventDefault();
    const altre = [...contenitore.querySelectorAll(selettore)].filter(r => r !== mossa.riga);
    for (const r of altre) {
      const q = r.getBoundingClientRect(), meta = orizzontale ? q.left + q.width / 2 : q.top + q.height / 2, pos = orizzontale ? e.clientX : e.clientY;
      const prima = mossa.riga.compareDocumentPosition(r) & Node.DOCUMENT_POSITION_FOLLOWING;   // r viene dopo la riga in mano
      if (prima && pos > meta) r.after(mossa.riga);
      else if (!prima && pos < meta) r.before(mossa.riga);
    }
  });
  const fine = e => {
    if (!mossa || e.pointerId !== mossa.id) return;
    const m = mossa; mossa = null;
    m.riga.classList.remove("in-mano");
    if (!m.partita) return;
    contenitore.dataset.trascinato = "1"; setTimeout(() => { delete contenitore.dataset.trascinato; }, 50);
    const ordine = [...contenitore.querySelectorAll(selettore)].map(r => r.dataset.chiave).filter(id => scheda(id));
    if (ordine.join() === p.slide.map(s => s.id).join()) return;
    ricorda();
    p.slide = ordine.map(scheda);
    cambia("slide", p.slide); tutto();
  };
  contenitore.addEventListener("pointerup", fine);
  contenitore.addEventListener("pointercancel", fine);
}
if (nastro) trascina(nastro, ".k-mini.mobile", ".k-mini.mobile", true, true);

// ---------------------------------------------------------------- le operazioni a mano sulle schede
function dopoCambio(idDaMostrare, fuoco) {
  cambia("slide", p.slide); tutto();
  if (!idDaMostrare) return;
  const box = $("voce-" + idDaMostrare);
  if (box) { box.scrollIntoView({ behavior: "smooth", block: "center" }); if (fuoco) box.querySelector(fuoco)?.focus({ preventScroll: true }); }
}
function aggiungi(k, dati) {
  if (p.slide.length >= MAX) return toast(`Al massimo ${MAX} schede: con copertina, chiusura e fonti sono le 20 immagini che Instagram accetta`, 5000);
  ricorda();
  const s = { id: nuovoId(), titolo: "", testo: "", ...(dati || {}) };
  p.slide.splice(k, 0, s);
  vista("schede"); dopoCambio(s.id, "[data-s=titolo]");
}
// il punto più vicino alla metà dove finisce una frase o una riga
function meta(t) {
  const punti = []; const re = /[.!?…»]\s+|\n+/g; let m;
  while ((m = re.exec(t))) punti.push(m.index + m[0].length);
  if (!punti.length) return -1;
  return punti.reduce((a, b) => Math.abs(b - t.length / 2) < Math.abs(a - t.length / 2) ? b : a);
}
function dividi(id) {
  const k = indice(id), s = p.slide[k], t = s.testo || "";
  if (p.slide.length >= MAX) return toast(`Il post ha già ${MAX} schede`);
  const c = cursori[id];
  const taglio = c > 0 && c < t.length ? c : meta(t);
  const a = taglio > 0 ? t.slice(0, taglio).trim() : "", b = taglio > 0 ? t.slice(taglio).trim() : "";
  if (!a || !b) return toast("Per dividere, metti il cursore nel testo nel punto in cui tagliare, poi tocca «Dividi»", 5000);
  ricorda();
  s.testo = a;
  const nuova = { id: nuovoId(), titolo: "", testo: b };
  p.slide.splice(k + 1, 0, nuova);
  delete cursori[id];
  dopoCambio(nuova.id, "[data-s=titolo]");
  toast("Scheda divisa in due: alla seconda manca il titolo");
}
function unisci(id) {
  const k = indice(id), a = p.slide[k], b = p.slide[k + 1];
  if (!b) return;
  if (b.bloccata) return toast("La scheda successiva è bloccata: sbloccala per unirle");
  ricorda();
  a.testo = [a.testo, b.testo].filter(x => (x || "").trim()).join("\n");
  if (!a.titolo) a.titolo = b.titolo || "";
  if (b.nota) a.nota = [a.nota, b.nota].filter(Boolean).join(" ");
  if (!a.visivo && b.visivo) a.visivo = b.visivo;
  p.slide.splice(k + 1, 1);
  if (ambito === b.id) ambito = "";
  dopoCambio(a.id);
}

if (voci) {
  voci.addEventListener("keydown", e => {
    if (e.key !== "Enter" || !e.target.classList.contains("k-in-titolo")) return;
    e.preventDefault();                      // il titolo non va a capo: Invio porta al testo
    e.target.closest(".k-campi").querySelector("[data-s=testo], [data-k=sottotitolo]")?.focus();
  });
  voci.addEventListener("input", e => {
    const t = e.target;
    if (t.classList.contains("k-in-titolo") && t.value.includes("\n")) t.value = t.value.replace(/\s*\n+\s*/g, " ");
    if (t.tagName === "TEXTAREA") cresci(t);
    if (t.dataset.k) {
      if (t.tagName === "SELECT" && !t.value) delete p[t.dataset.k]; else p[t.dataset.k] = t.value;
      cambia(t.dataset.k, t.value);
      if (t.dataset.k === "gancio") sez.querySelector(".k-titolo").textContent = t.value || "Senza copertina";
      if (t.dataset.k === "in_pratica" || t.dataset.k === "titolo_chiusura") { const era = !!voci.querySelector(".k-pratica .k-senza"); if (era === !!p.in_pratica || t.dataset.k === "titolo_chiusura") { ridisegna(); if (era && p.in_pratica) { rifaiChiusura(); } } }
      ridisegnaPresto(t.closest(".k-voce").dataset.chiave);
      if (t.dataset.k === "gancio" || t.dataset.k === "sottotitolo") attesa(impaginazioni, 600)();
      return;
    }
    if (!t.dataset.s) return;
    const id = t.closest(".k-voce").dataset.chiave, s = scheda(id); if (!s) return;
    if (t.dataset.s === "scelte" || t.dataset.s === "giusta") {      // i riquadri del carosello-gioco
      if (t.dataset.s === "scelte") {
        s.scelte = t.value.split(/\n/).map(x => x.trim().slice(0, 34)).filter(Boolean).slice(0, 6);
        if (!(s.giusta < s.scelte.length)) delete s.giusta;
        const sel = t.closest(".k-risposte").querySelector("[data-s=giusta]"); if (sel) sel.innerHTML = opzioniGiusta(s);
      } else if (t.value === "") delete s.giusta; else s.giusta = +t.value;
      cambia("slide", p.slide);
      return ridisegnaPresto(id);
    }
    if (t.value) s[t.dataset.s] = t.value; else if (t.dataset.s === "nota") delete s.nota; else s[t.dataset.s] = "";
    cambia("slide", p.slide);
    ridisegnaPresto(id);
    if (t.dataset.s !== "testo") aggiornaRigaScaletta(id);
  });
  // la slide di chiusura compare (e sparisce) quando il suo testo c'è o non c'è: rifaccio l'elenco senza perdere il cursore
  function rifaiChiusura() {
    const a = document.activeElement, pos = a && a.selectionStart;
    tutto();
    const t = voci.querySelector("[data-k=in_pratica]"); if (t) { t.focus(); try { t.setSelectionRange(pos, pos); } catch (er) { /* niente */ } }
  }
  const segnaCursore = e => { const t = e.target; if (t.dataset && t.dataset.s === "testo") cursori[t.closest(".k-voce").dataset.chiave] = t.selectionStart; };
  ["keyup", "click", "focusout", "select"].forEach(ev => voci.addEventListener(ev, segnaCursore));

  voci.addEventListener("click", async e => {
    const b = e.target.closest("button[data-m]"); if (!b) return;
    const m = b.dataset.m, zona = b.closest(".k-tra");
    if (m === "aggiungi") return aggiungi(zona.dataset.dopo === "inizio" ? 0 : indice(zona.dataset.dopo) + 1);
    const voce = b.closest(".k-voce"), id = voce.dataset.chiave, k = indice(id), s = p.slide;
    if (m === "claude-su") return parla("", b.dataset.su);
    if (m === "vedi-proposta") { linguetta("claude"); const pr = sez.querySelector(`.c-prop[data-su~="${id}"]`); if (pr) pr.scrollIntoView({ behavior: "smooth", block: "center" }); return; }
    if (m === "simbolo" || m === "visivo" || m === "simbolo_pratica") return apriCatalogo(b, id, m);
    if (m === "claude") return parla(id);
    if (m === "claude-rapido") { parla(id); return chiedi(b.dataset.su, "rapido"); }
    if (m === "nota") { const n = voce.querySelector(".k-nota"); n.classList.remove("nascosto"); b.classList.add("nascosto"); n.querySelector("textarea").focus(); return; }
    if (m === "dividi") return dividi(id);
    if (m === "unisci") return unisci(id);
    if (m === "ritaglio") {
      await salvaSubito();
      try { await api("/api/bozze/ritaglio", { settimana: D.sid, post: p.id, slide: k }); toast("Scheda messa nei ritagli: la ritrovi nelle Bozze e in «Materiale»", 4500); }
      catch (er) { toast(er.message, 5000); }
      return;
    }
    ricorda();
    if (m === "blocca") { if (s[k].bloccata) delete s[k].bloccata; else s[k].bloccata = true; }
    else if (m === "risposte") {             // riprende i riquadri della scheda più vicina che li ha già
      const vicina = [...s.slice(0, k).reverse(), ...s.slice(k + 1)].find(x => Array.isArray(x.scelte) && x.scelte.length > 1);
      s[k].scelte = vicina ? [...vicina.scelte] : ["Prima risposta", "Seconda risposta"];
    }
    else if (m === "via-risposte") { delete s[k].scelte; delete s[k].giusta; }
    else if (m === "su") [s[k - 1], s[k]] = [s[k], s[k - 1]];
    else if (m === "giu") [s[k + 1], s[k]] = [s[k], s[k + 1]];
    else if (m === "duplica") { const c = { ...s[k], id: nuovoId() }; delete c.bloccata; s.splice(k + 1, 0, c); }
    else if (m === "via") { s.splice(k, 1); if (ambito === id) ambito = ""; toast("Scheda tolta. Per riaverla: «Annulla»", 4000); }
    dopoCambio(m === "via" || m === "blocca" ? null : m === "duplica" ? s[k + 1].id : id);
  });
}

// ---------------------------------------------------------------- simboli e disegni scelti a vista
let cat = null;
function chiudiCatalogo() { if (cat) { cat.remove(); cat = null; } }
document.addEventListener("pointerdown", e => { if (cat && !e.target.closest(".k-catalogo") && !e.target.closest(".k-scelta")) chiudiCatalogo(); });
function apriCatalogo(bottone, id, quale) {
  chiudiCatalogo();
  const simboli = quale !== "visivo";
  const voci_ = (D.catalogo || []).filter(v => simboli ? v.tipo === "simbolo" : v.tipo !== "simbolo");
  const s = scheda(id), campo = quale === "simbolo_pratica" ? "simbolo_pratica" : quale, dove = s || p;
  cat = document.createElement("div");
  cat.className = "k-catalogo " + (simboli ? "simboli" : "disegni");
  cat.innerHTML = `<button type="button" class="k-cat-voce k-cat-nessuno ${dove[campo] ? "" : "acceso"}" data-v="">Nessuno</button>`
    + voci_.map(v => `<button type="button" class="k-cat-voce ${dove[campo] === v.id ? "acceso" : ""}" data-v="${v.id}" title="${esc(v.nome)}"><canvas width="${simboli ? 54 : 150}" height="${simboli ? 54 : 66}"></canvas>${simboli ? "" : `<span>${esc(v.nome)}</span>`}</button>`).join("");
  bottone.closest(".k-campi").appendChild(cat);
  cat.querySelectorAll("canvas").forEach(cv => Carosello.disegnaVisivo(cv, cv.parentNode.dataset.v, p.colore));
  cat.addEventListener("click", e => {
    const b = e.target.closest("[data-v]"); if (!b) return;
    ricorda();
    if (b.dataset.v) dove[campo] = b.dataset.v; else delete dove[campo];
    if (s) cambia("slide", p.slide); else cambia(campo, b.dataset.v);
    chiudiCatalogo();
    const chiave = s ? id : quale === "simbolo_pratica" ? "chiusura" : "copertina";
    const box = $("voce-" + chiave);
    if (box) { box.querySelector(".k-campi").innerHTML = campiVoce(elenco().find(v => v.chiave === chiave)); box.querySelectorAll("textarea").forEach(cresci); }
    ridisegnaUna(chiave);
  });
}

// ---------------------------------------------------------------- la scaletta: il post in righe
const scal = $("k-scal");
function percorsoDi() {
  const st = Object.entries(D.percorsi.strutture).find(([k, v]) => v.nome === p.struttura || k === p.struttura);
  return st ? { chiave: st[0], ...st[1] } : null;
}
function scaletta() {
  if (!scal || scal.classList.contains("nascosto")) return;
  const st = percorsoDi(), vuote = p.slide.filter(s => !(s.testo || "").trim()).length;
  scal.innerHTML = `
    <div class="riquadro s-testa">
      <div><b>La scaletta</b> è il post visto dall'alto: una riga per scheda, con il titolo e la nota di cosa deve dire. Trascina dalla maniglia per riordinare.
        ${st ? `<div class="muto piccolo">Percorso: ${esc(p.obiettivo || "")} · «${esc(st.nome)}». ${esc(st.attenzione)}</div>` : `<div class="muto piccolo">Nessun percorso scelto: si sceglie in «Materiale».</div>`}</div>
      <div class="s-tasti">
        <button type="button" class="btn piccolo" data-chiedi="${p.slide.some(s => (s.testo || "").trim()) ? "Guarda la scaletta di questo post: l'ordine regge? Manca un passaggio o ce n'è uno di troppo? Proponi solo gli spostamenti e le aggiunte che servono." : "Proponimi la scaletta di questo post: una scheda per passaggio, con il titolo e la nota di cosa deve dire, senza scrivere ancora i testi."}" data-passo="approfondito">✦ ${p.slide.some(s => (s.testo || "").trim()) ? "Fai controllare la scaletta" : "Fatti proporre la scaletta"}</button>
        ${vuote ? `<button type="button" class="btn piccolo" data-chiedi="Scrivi le schede vuote seguendo la nota di ciascuna e il materiale. Non toccare le schede già scritte." data-passo="approfondito">✦ Fai scrivere le ${vuote} schede vuote</button>` : ""}
        ${st ? `<button type="button" class="btn piccolo leggero" id="s-scheletro">Aggiungi le schede dello scheletro</button>` : ""}
      </div>
    </div>
    <div class="s-riga s-fissa"><span class="s-presa"></span><span class="s-n">1</span><div class="s-campi"><input type="text" data-k="gancio" value="${esc(p.gancio || "")}" placeholder="Copertina"><div class="muto piccolo">Copertina${st ? " · " + esc(st.copertina) : ""}</div></div></div>
    <div id="s-righe">${p.slide.map((s, k) => `
      <div class="s-riga ${(s.testo || "").trim() ? "" : "vuota"} ${s.bloccata ? "bloccata" : ""}" data-chiave="${s.id}">
        <span class="s-presa" title="Trascina per spostare" aria-label="Trascina per spostare">⠿</span><span class="s-n">${k + 2}</span>
        <div class="s-campi"><input type="text" data-s="titolo" value="${esc(s.titolo || "")}" placeholder="Titolo della scheda" ${s.bloccata ? "readonly" : ""}>
          <textarea data-s="nota" rows="1" placeholder="Cosa deve dire questa scheda" ${s.bloccata ? "readonly" : ""}>${esc(s.nota || "")}</textarea></div>
        <span class="s-stato muto piccolo">${s.bloccata ? "🔒 " : ""}${(s.testo || "").trim() ? quanteParole(s.testo) + " parole" : "da scrivere"}</span>
        <button type="button" class="btn piccolo leggero" data-m="apri" title="Apri la scheda">Apri</button>
        <button type="button" class="btn piccolo leggero" data-m="piu" title="Aggiungi una riga qui sotto" ${p.slide.length >= MAX ? "disabled" : ""}>＋</button>
        <button type="button" class="btn piccolo leggero rosso" data-m="via" title="Togli la scheda" ${p.slide.length < 2 ? "disabled" : ""}>×</button>
      </div>`).join("")}</div>
    <div class="s-riga s-fissa"><span class="s-presa"></span><span class="s-n">${p.in_pratica ? p.slide.length + 2 : "–"}</span><div class="s-campi"><div><b>${esc(Carosello.chiusura(p))}</b> ${esc(corto(p.in_pratica || "ancora da scrivere", 110))}</div><div class="muto piccolo">Chiusura</div></div></div>`;
  scal.querySelectorAll("textarea").forEach(cresci);
}
function aggiornaRigaScaletta() { /* la scaletta si ridisegna quando la si apre */ }
if (scal) {
  scal.addEventListener("input", e => {
    const t = e.target;
    if (t.tagName === "TEXTAREA") cresci(t);
    if (t.dataset.k === "gancio") { p.gancio = t.value; cambia("gancio", t.value); sez.querySelector(".k-titolo").textContent = t.value || "Senza copertina"; return; }
    const r = t.closest(".s-riga[data-chiave]"), s = r && scheda(r.dataset.chiave); if (!s || !t.dataset.s) return;
    if (t.value) s[t.dataset.s] = t.value; else if (t.dataset.s === "nota") delete s.nota; else s.titolo = "";
    cambia("slide", p.slide);
  });
  scal.addEventListener("click", e => {
    if (e.target.closest("#s-scheletro")) {
      const st = percorsoDi(), posto = MAX - p.slide.length;
      if (!st) return;
      if (posto < 1) return toast(`Il post ha già ${MAX} schede`);
      const soloVuota = p.slide.length === 1 && !(p.slide[0].testo || "").trim() && !(p.slide[0].titolo || "").trim();
      ricorda();
      const nuove = st.schede.slice(0, posto + (soloVuota ? 1 : 0)).map(n => ({ id: nuovoId(), titolo: "", testo: "", nota: n }));
      p.slide = soloVuota ? nuove : [...p.slide, ...nuove];
      if (!p.in_pratica && st.chiusura !== "In pratica") { p.titolo_chiusura = st.chiusura; cambia("titolo_chiusura", st.chiusura); }
      cambia("slide", p.slide); tutto();
      return toast(`${nuove.length} schede aggiunte dallo scheletro «${st.nome}»`, 4000);
    }
    const b = e.target.closest("button[data-m]"); if (!b) return;
    const id = b.closest(".s-riga").dataset.chiave, k = indice(id);
    if (b.dataset.m === "apri") { vista("schede"); const box = $("voce-" + id); if (box) { box.scrollIntoView({ block: "center" }); box.querySelector("[data-s=testo]")?.focus({ preventScroll: true }); } return; }
    ricorda();
    if (b.dataset.m === "piu") { const s = { id: nuovoId(), titolo: "", testo: "" }; p.slide.splice(k + 1, 0, s); cambia("slide", p.slide); tutto(); scal.querySelector(`.s-riga[data-chiave="${s.id}"] input`)?.focus(); return; }
    if (b.dataset.m === "via") { p.slide.splice(k, 1); if (ambito === id) ambito = ""; cambia("slide", p.slide); tutto(); toast("Scheda tolta. Per riaverla: «Annulla»", 4000); }
  });
  trascina(scal, ".s-riga[data-chiave]", ".s-presa", false, false);
}
function vista(quale) {
  if (!scal) return;
  sez.querySelectorAll("[data-vista]").forEach(b => b.classList.toggle("acceso", b.dataset.vista === quale));
  voci.classList.toggle("nascosto", quale !== "schede");
  scal.classList.toggle("nascosto", quale !== "scaletta");
  if (quale === "scaletta") scaletta(); else { voci.querySelectorAll("textarea").forEach(cresci); ridisegna(); }
  composizione();
}
sez.querySelectorAll("[data-vista]").forEach(b => b.addEventListener("click", () => { if (b.dataset.vista === "schede") elencoVoci(); vista(b.dataset.vista); }));

// ---------------------------------------------------------------- il pannello a fianco
function linguetta(quale) {
  sez.querySelectorAll("[data-linguetta]").forEach(b => b.classList.toggle("acceso", b.dataset.linguetta === quale));
  sez.querySelectorAll("[data-pannello]").forEach(x => x.classList.toggle("nascosto", x.dataset.pannello !== quale));
  const f = $("k-fianco"); if (f) f.classList.add("aperto");
  if (quale === "aspetto") impaginazioni();
  if (quale === "claude") { const filo = $("c-filo"); if (filo) filo.scrollTop = filo.scrollHeight; }
}
sez.querySelectorAll("[data-linguetta]").forEach(b => b.addEventListener("click", () => linguetta(b.dataset.linguetta)));
if ($("k-apri-fianco")) $("k-apri-fianco").addEventListener("click", () => $("k-fianco").classList.add("aperto"));
if ($("k-chiudi-fianco")) $("k-chiudi-fianco").addEventListener("click", () => $("k-fianco").classList.remove("aperto"));

// ---------------------------------------------------------------- Claude: la conversazione e le proposte
let passo = "", inAttesa = null;       // inAttesa: { richiesta, testo, inizio } mentre Claude risponde
const RAPIDE_POST = () => [
  p.slide.every(s => !(s.testo || "").trim()) ? ["Proponi la scaletta", "Proponimi la scaletta di questo post: una scheda per passaggio, con il titolo e la nota di cosa deve dire, senza scrivere ancora i testi."] : null,
  p.slide.some(s => !(s.testo || "").trim()) ? ["Scrivi le schede vuote", "Scrivi le schede vuote seguendo la nota di ciascuna e il materiale. Non toccare le schede già scritte."] : null,
  tagliate.size ? ["Accorcia quelle che non entrano", "Alcune schede hanno un testo troppo lungo per la slide (oltre 75 parole circa): accorciale o dividile, senza perdere contenuto."] : null,
  ["Cosa non funziona?", "Rileggi il carosello da lettore: cosa non funziona? Dimmi i due o tre punti più deboli e proponi come sistemarli."],
  ["Una cosa per scheda", "Controlla che ogni scheda dica una cosa sola: dove ce ne sono due, proponi di dividerla."],
  ["Il filo regge?", "L'ordine delle schede regge? Se un passaggio arriva troppo presto o troppo tardi, proponi come riordinare."],
].filter(Boolean);
const RAPIDE_SCHEDA = s => [
  !(s.testo || "").trim() ? ["Scrivila", s.nota ? "Scrivi questa scheda seguendo la sua nota." : "Scrivi questa scheda: deve legare la precedente alla successiva."] : null,
  ["Più chiara", "Rendila più chiara e scorrevole, senza cambiarne il contenuto."],
  ["Più corta", "Accorciala: stesso punto, meno parole."],
  ["Un esempio", "Aggiungi un esempio concreto, in una scheda nuova subito dopo questa."],
  ["Dividila", "Questa scheda dice troppe cose: dividila in due."],
  ["È chiara?", "Questa scheda è chiara per chi conosce le basi? Cosa cambieresti?"],
].filter(Boolean);

function parla(id, inizio) {
  ambito = id || "";
  linguetta("claude");
  sez.querySelectorAll(".k-voce, .k-mini").forEach(x => x.classList.toggle("scelta", !!ambito && x.dataset.chiave === ambito));
  composizione();
  const t = $("c-testo");
  if (inizio && !t.value) t.value = inizio;
  t.focus(); t.setSelectionRange(t.value.length, t.value.length);
}
function composizione() {
  const a = $("c-ambito"), r = $("c-rapide"); if (!a) return;
  const s = scheda(ambito);
  if (ambito && !s) ambito = "";
  a.innerHTML = s ? `Su: <b>scheda ${indice(ambito) + 2}</b> «${esc(corto(s.titolo || s.nota || "senza titolo", 38))}» <button type="button" id="c-tutto" title="Torna a tutto il post">× tutto il post</button>`
    : `Su: <b>tutto il post</b>`;
  const attese = ((p.proposta || {}).operazioni || []).some(o => o.stato === "attesa");     // con proposte da decidere, più spazio per leggerle
  r.innerHTML = attese ? "" : (s ? RAPIDE_SCHEDA(s) : RAPIDE_POST()).map(([nome, testo]) => `<button type="button" class="c-rapida" data-chiedi="${esc(testo)}">${esc(nome)}</button>`).join("");
  const tt = $("c-tutto"); if (tt) tt.addEventListener("click", () => parla(""));
}

// le differenze tra il testo di prima e quello proposto, parola per parola
function differenze(a, b) {
  a = String(a || ""); b = String(b || "");
  if (!a) return `<ins>${esc(b)}</ins>`;
  const A = a.match(/\s+|[^\s]+/g) || [], B = b.match(/\s+|[^\s]+/g) || [], n = A.length, m = B.length;
  const due = () => `<div class="c-prima"><del>${esc(a)}</del></div><div class="c-dopo"><ins>${esc(b)}</ins></div>`;
  if (n * m > 250000) return due();
  const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = A[i] === B[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  if (L[0][0] < Math.max(n, m) * 0.45) return due();          // testi troppo diversi: meglio prima e dopo, interi
  const out = []; let i = 0, j = 0;
  const metti = (t, s) => { const u = out[out.length - 1]; if (u && u[0] === t) u[1] += s; else out.push([t, s]); };
  while (i < n && j < m) { if (A[i] === B[j]) { metti("=", A[i]); i++; j++; } else if (L[i + 1][j] >= L[i][j + 1]) metti("-", A[i++]); else metti("+", B[j++]); }
  while (i < n) metti("-", A[i++]);
  while (j < m) metti("+", B[j++]);
  return out.map(([t, s]) => t === "=" ? esc(s) : t === "-" ? `<del>${esc(s)}</del>` : `<ins>${esc(s)}</ins>`).join("");
}
const nomeScheda = id => { const k = indice(id), s = p.slide[k]; return s ? `la scheda ${k + 2} «${esc(corto(s.titolo || s.nota || "senza titolo", 40))}»` : "una scheda che non c'è più"; };
const nomeVisivo = v => v ? esc((NOMI_VISIVI[v] || v).replace(/^Simbolo: /, "")) : "nessuno";
function corpoScheda(x) {
  return `${x.titolo ? `<div class="c-titolo"><ins>${esc(x.titolo)}</ins></div>` : ""}${x.testo ? `<div class="c-testo"><ins>${esc(x.testo)}</ins></div>` : ""}
    ${x.nota ? `<div class="c-nota">Da scrivere: ${esc(x.nota)}</div>` : ""}${x.visivo ? `<div class="c-extra">Disegno: ${nomeVisivo(x.visivo)}</div>` : ""}${x.simbolo ? `<div class="c-extra">Simbolo: ${nomeVisivo(x.simbolo)}</div>` : ""}`;
}
function proposta(op) {
  const s = scheda(op.scheda);
  let cosa = "", corpo = "", su = [op.scheda].filter(Boolean);
  if (op.tipo === "riscrivi") {
    cosa = `${s && !(s.testo || "").trim() ? "Scrive" : "Riscrive"} ${nomeScheda(op.scheda)}`;
    corpo = (("titolo" in op) ? `<div class="c-titolo">${differenze(s && s.titolo, op.titolo)}</div>` : "")
      + (("testo" in op) ? `<div class="c-testo">${differenze(s && s.testo, op.testo)}</div>` : "")
      + (("nota" in op) ? `<div class="c-nota">Nota: ${differenze(s && s.nota, op.nota)}</div>` : "")
      + (("visivo" in op) ? `<div class="c-extra">Disegno: ${nomeVisivo(s && s.visivo)} → <b>${nomeVisivo(op.visivo)}</b></div>` : "")
      + (("simbolo" in op) ? `<div class="c-extra">Simbolo: ${nomeVisivo(s && s.simbolo)} → <b>${nomeVisivo(op.simbolo)}</b></div>` : "");
  } else if (op.tipo === "aggiungi") {
    cosa = "Aggiunge una scheda " + (op.dopo === "inizio" ? "all'inizio" : op.dopo === "fine" || !scheda(op.dopo) ? "in fondo" : "dopo " + nomeScheda(op.dopo));
    corpo = corpoScheda(op); su = [op.dopo];
  } else if (op.tipo === "dividi") {
    cosa = `Divide in ${op.parti.length} ${nomeScheda(op.scheda)}`;
    corpo = op.parti.map((x, k) => `<div class="c-parte"><span class="c-n">${k + 1}</span><div>${corpoScheda(x)}</div></div>`).join("");
  } else if (op.tipo === "unisci") {
    cosa = "Unisce " + op.schede.map(nomeScheda).join(" e "); su = op.schede;
    corpo = corpoScheda(op);
  } else if (op.tipo === "sposta") {
    cosa = `Sposta ${nomeScheda(op.scheda)} ` + (op.dopo === "inizio" ? "all'inizio" : op.dopo === "fine" ? "in fondo" : "dopo " + nomeScheda(op.dopo));
  } else if (op.tipo === "elimina") {
    cosa = `Toglie ${nomeScheda(op.scheda)}`;
    corpo = s ? `<div class="c-testo"><del>${esc(s.testo || s.titolo || "")}</del></div>` : "";
  } else if (op.tipo === "ordine") {
    cosa = "Cambia l'ordine delle schede"; su = [];
    corpo = `<ol class="c-ordine">${op.schede.map(id => `<li>${esc(corto((scheda(id) || {}).titolo || (scheda(id) || {}).nota || "scheda nuova", 60))}</li>`).join("")}</ol>`;
  } else if (op.tipo === "copertina") {
    cosa = "Cambia la copertina"; su = ["copertina"];
    corpo = (op.gancio ? `<div class="c-titolo">${differenze(p.gancio, op.gancio)}</div>` : "") + (op.sottotitolo ? `<div class="c-testo">${differenze(p.sottotitolo, op.sottotitolo)}</div>` : "")
      + (op.idea ? `<div class="c-nota">Idea centrale: ${esc(op.idea)}</div>` : "") + (("simbolo" in op) ? `<div class="c-extra">Simbolo: <b>${nomeVisivo(op.simbolo)}</b></div>` : "");
  } else if (op.tipo === "chiusura") {
    cosa = "Cambia la chiusura"; su = ["chiusura"];
    corpo = (op.titolo_chiusura ? `<div class="c-extra">Titolo: ${esc(Carosello.chiusura(p))} → <b>${esc(op.titolo_chiusura)}</b></div>` : "") + (op.in_pratica ? `<div class="c-testo">${differenze(p.in_pratica, op.in_pratica)}</div>` : "");
  } else if (op.tipo === "didascalia") {
    cosa = "Cambia la didascalia"; su = [];
    corpo = (op.didascalia ? `<div class="c-testo">${differenze(p.didascalia, op.didascalia)}</div>` : "") + (op.hashtag ? `<div class="c-extra">Hashtag: <b>${op.hashtag.map(h => "#" + esc(h)).join(" ")}</b></div>` : "");
  }
  const esiti = { accettata: "Accettata", scartata: "Scartata", saltata: "Non applicata: " + esc(op.motivo || "") };
  return `<div class="c-prop ${op.stato}" data-n="${op.n}" data-su="${su.join(" ")}">
    <div class="c-cosa">${cosa}</div>${op.stato === "attesa" ? corpo : ""}
    ${op.stato === "attesa" ? `<div class="c-tasti"><button type="button" class="btn piccolo primario" data-decidi="si">Accetta</button><button type="button" class="btn piccolo" data-decidi="no">Scarta</button>${su.length && su[0] !== "inizio" && su[0] !== "fine" ? `<button type="button" class="btn piccolo leggero" data-vai="${su[0]}">Mostra la scheda</button>` : ""}</div>`
      : `<div class="c-esito">${esiti[op.stato] || ""}</div>`}</div>`;
}

function filo() {
  const box = $("c-filo"); if (!box) return;
  const conv = p.conversazione || [], ops = (p.proposta || {}).operazioni || [], attese = ops.filter(o => o.stato === "attesa");
  let html = conv.length || inAttesa ? "" : `<div class="c-vuoto">Qui si lavora al post insieme a Claude. Chiedi una modifica, un parere, una scheda nuova in un punto preciso. Claude risponde e <b>propone</b>: ogni proposta mostra il prima e il dopo, e la accetti o la scarti. Non cambia niente da solo, e le schede col lucchetto non le tocca.<br><br>Per lavorare su una scheda sola usa «✦ Chiedi a Claude» sulla scheda. Si ricorda di cosa vi siete detti su questo post.</div>`;
  conv.forEach((t, i) => {
    const ultimo = i === conv.length - 1;
    if (t.chi === "andrea") html += `<div class="c-msg c-andrea">${t.ambito && scheda(t.ambito) ? `<span class="c-su">scheda ${indice(t.ambito) + 2}</span>` : ""}${esc(t.testo)}</div>`;
    else html += `<div class="c-msg c-claude">${esc(t.testo)}${t.proposte && !(ultimo && ops.length) ? `<div class="c-esito">${t.proposte} ${t.proposte === 1 ? "proposta" : "proposte"}: ${t.accettate || 0} accettate, ${t.scartate || 0} scartate</div>` : ""}</div>`;
  });
  if (ops.length && !inAttesa) {
    html += `<div class="c-proposte">${ops.map(proposta).join("")}</div>`;
    if (attese.length > 1) html += `<div class="c-tutte"><button type="button" class="btn piccolo primario" data-decidi-tutte="si">Accetta tutte (${attese.length})</button><button type="button" class="btn piccolo" data-decidi-tutte="no">Scarta tutte</button></div>`;
  }
  if (inAttesa) html += `<div class="c-msg c-andrea">${esc(inAttesa.richiesta)}</div><div class="c-msg c-claude c-scrive"><span class="c-attesa">${esc(inAttesa.testo || "Claude legge il post…")}</span><div class="c-tempo muto piccolo">${inAttesa.secondi ? durata(inAttesa.secondi) : ""}</div></div>`;
  if (inAttesa && inAttesa.errore) html += "";
  if (conv.length && !inAttesa) html += `<button type="button" class="c-dimentica" id="c-dimentica" title="Claude dimentica gli scambi fatti finora su questo post">Ricomincia la conversazione</button>`;
  box.innerHTML = html;
  box.scrollTop = box.scrollHeight;
  // sulle schede: il segno che c'è una proposta in attesa
  const con = new Set(attese.flatMap(o => [o.scheda, ...(o.schede || []), o.tipo === "aggiungi" ? o.dopo : null, o.tipo === "copertina" ? "copertina" : null, o.tipo === "chiusura" ? "chiusura" : null]).filter(Boolean));
  sez.querySelectorAll(".k-voce").forEach(v => v.querySelector(".k-proposta")?.classList.toggle("nascosto", !con.has(v.dataset.chiave)));
  $("c-manda").disabled = !!inAttesa;
}

async function attendi(jid, suStato) {
  if (typeof LAVORI_SEGUITI !== "undefined") LAVORI_SEGUITI.add(jid);
  let falliti = 0;
  for (;;) {
    let s;
    try { s = await api(`/api/lavori/${jid}`, undefined, "GET"); falliti = 0; }
    catch (e) { if (++falliti >= 4) throw e; await new Promise(r => setTimeout(r, 1500)); continue; }
    suStato(s);
    if (s.stato === "fatto") return s.risultato;
    if (s.stato === "errore") { const e = new Error(s.messaggio); e.dettaglio = s.dettaglio || ""; throw e; }
    await new Promise(r => setTimeout(r, 450));
  }
}
function prendi(nuovo) {            // dal server prendo solo ciò che Claude e le decisioni cambiano
  for (const k of ["conversazione", "proposta"]) { if (nuovo[k] === undefined) delete p[k]; else p[k] = nuovo[k]; }
}
async function chiedi(richiesta, conPasso) {
  richiesta = (richiesta || "").trim();
  if (!richiesta) return toast("Scrivi prima cosa chiedere");
  if (inAttesa) return toast("Claude sta ancora rispondendo");
  linguetta("claude");
  inAttesa = { richiesta, testo: "", secondi: 0 };
  filo();
  try {
    await salvaSubito();
    const r = await api(`${banco}/chiedi`, { richiesta, ambito, passo: conPasso || passo });
    await attendi(r.lavoro, s => { inAttesa.testo = s.messaggio === "Inizio…" ? "" : s.messaggio; inAttesa.secondi = s.trascorsi; const a = sez.querySelector(".c-attesa"), t = sez.querySelector(".c-tempo"); if (a) { a.textContent = inAttesa.testo || "Claude legge il post…"; t.textContent = s.trascorsi >= 2 ? durata(s.trascorsi) : ""; $("c-filo").scrollTop = $("c-filo").scrollHeight; } else filo(); });
    const d = await api(banco, undefined, "GET");
    prendi(d.post);
    inAttesa = null;
    if ($("c-testo").value.trim() === richiesta) $("c-testo").value = "";
    filo(); composizione();
    if (typeof controllaAttivita === "function") setTimeout(controllaAttivita, 200);
    if (typeof caricaConsumi === "function") setTimeout(() => caricaConsumi(false), 500);
  } catch (e) {
    inAttesa = null;
    filo();
    const box = $("c-filo");
    box.insertAdjacentHTML("beforeend", `<div class="c-msg c-andrea">${esc(richiesta)}</div><div class="c-msg c-errore">${esc(e.message)} <button type="button" class="btn piccolo" id="c-riprova">Riprova</button></div>`);
    box.scrollTop = box.scrollHeight;
    $("c-riprova").addEventListener("click", () => chiedi(richiesta, conPasso));
  }
}
async function decidi(quali, accetta) {
  await salvaSubito();
  if (accetta) ricorda();
  try {
    const r = await api(`${banco}/proposte`, { quali, accetta });
    const n = r.post;
    if (accetta) {
      for (const k of CAMPI) { if (n[k] === undefined) delete p[k]; else p[k] = n[k]; }
      p.stato = n.stato;
      sez.querySelectorAll("[data-campo=didascalia]").forEach(el => { el.value = p.didascalia || ""; });
      sez.querySelectorAll("[data-campo=hashtag]").forEach(el => { el.value = (p.hashtag || []).map(h => "#" + h).join(" "); });
      const t = sez.querySelector(".d-da-copiare"); if (t) t.value = n.da_copiare;
      sez.querySelector(".k-titolo").textContent = p.gancio || "Senza copertina";
    }
    prendi(n);
    tutto();
    if (r.saltate && r.saltate.length) toast("Una proposta non si poteva più applicare: " + r.saltate[0], 6000);
  } catch (e) { toast(e.message, 6000); }
}
const fianco = $("k-fianco");
if (fianco) {
  fianco.addEventListener("click", e => {
    const pr = e.target.closest(".c-prop"), d = e.target.closest("[data-decidi]"), dt = e.target.closest("[data-decidi-tutte]"), vai = e.target.closest("[data-vai]");
    if (d && pr) return decidi([pr.dataset.n], d.dataset.decidi === "si");
    if (dt) return decidi("tutte", dt.dataset.decidiTutte === "si");
    if (vai) { vista("schede"); if (window.matchMedia("(max-width: 1279px)").matches) fianco.classList.remove("aperto"); const box = $("voce-" + vai.dataset.vai); if (box) { box.scrollIntoView({ behavior: "smooth", block: "center" }); box.classList.add("lampo"); setTimeout(() => box.classList.remove("lampo"), 900); } return; }
    if (e.target.closest("#c-dimentica")) {
      if (!confirm("Claude dimentica gli scambi fatti finora su questo post, e le proposte in attesa si scartano. Il testo del post non cambia. Procedo?")) return;
      return api(`${banco}/conversazione/dimentica`, {}).then(() => { delete p.conversazione; delete p.proposta; filo(); composizione(); }).catch(er => toast(er.message, 5000));
    }
    const pa = e.target.closest("[data-passo]");
    if (pa && pa.closest(".c-passo")) { passo = pa.dataset.passo; fianco.querySelectorAll(".c-passo [data-passo]").forEach(x => x.classList.toggle("acceso", x === pa)); }
  });
  $("c-manda").addEventListener("click", () => chiedi($("c-testo").value));
  $("c-testo").addEventListener("input", e => { e.target.style.height = "auto"; e.target.style.height = Math.min(180, e.target.scrollHeight + 4) + "px"; });
  $("c-testo").addEventListener("keydown", e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); chiedi($("c-testo").value); } });
}
// i tasti «chiedi a Claude» sparsi per la pagina (rapide, scaletta, didascalia)
sez.addEventListener("click", e => {
  const b = e.target.closest("[data-chiedi]"); if (!b) return;
  if (!b.closest(".c-rapide")) { ambito = ""; composizione(); }
  chiedi(b.dataset.chiedi, b.dataset.passo || "");
});

// ---------------------------------------------------------------- materiale: percorso, fonti, argomenti seguiti
const idea = p.stato === "idea";
function percorso() {
  const box = $("k-percorso"); if (!box) return;
  const P = D.percorsi, st = percorsoDi();
  const ob = st ? P.obiettivi.find(o => o.strutture.includes(st.chiave)) : P.obiettivi.find(o => o.nome === p.obiettivo);
  box.innerHTML = `<div class="k-obiettivi">${P.obiettivi.map(o => `<button type="button" class="k-ob ${ob && ob.id === o.id ? "acceso" : ""}" data-ob="${o.id}" title="${esc(o.descrizione)}">${esc(o.nome)}</button>`).join("")}</div>
    ${ob ? `<div class="k-strutture">${ob.strutture.map(k => `<button type="button" class="k-st ${st && st.chiave === k ? "acceso" : ""}" data-st="${k}"><b>${esc(P.strutture[k].nome)}</b><span>${esc(P.strutture[k].quando)}</span></button>`).join("")}</div>` : `<div class="muto piccolo">Scegli cosa deve fare il post: l'obiettivo suggerisce le strutture adatte.</div>`}
    ${st ? `<details class="k-scheletro"><summary>Lo scheletro di «${esc(st.nome)}» · ${st.schede.length} schede</summary><ol>${st.schede.map(x => `<li>${esc(x)}</li>`).join("")}</ol><div class="muto piccolo">Chiusura: «${esc(st.chiusura)}». ${esc(st.attenzione)}</div></details>` : ""}`;
}
const salvaPercorso = async () => {
  try {
    if (idea) await api(`/api/redazione/${p.id}/scaletta/salva`, { struttura: p.struttura || "", obiettivo: p.obiettivo_id || "" });
    else { cambia("obiettivo", p.obiettivo || ""); cambia("struttura", p.struttura || ""); }
  } catch (e) { toast(e.message, 5000); }
};
if ($("k-percorso")) $("k-percorso").addEventListener("click", e => {
  const o = e.target.closest("[data-ob]"), s = e.target.closest("[data-st]");
  if (o) { const ob = D.percorsi.obiettivi.find(x => x.id === o.dataset.ob); p.obiettivo = ob.nome; p.obiettivo_id = ob.id; if (!ob.strutture.includes((percorsoDi() || {}).chiave)) delete p.struttura; }
  else if (s) { p.struttura = D.percorsi.strutture[s.dataset.st].nome; p.obiettivo_id = ""; }
  else return;
  percorso(); salvaPercorso(); if (!idea) scaletta();
});

function fonti() {
  const box = $("k-fonti-elenco"); if (!box) return;
  const arts = p.tipo === "gruppo" ? (p.articoli || []) : [];
  const link = a => a.uid ? `<a href="/articolo/${a.uid}">${esc(a.titolo)}</a>` : a.doi ? `<a href="https://doi.org/${esc(a.doi)}" target="_blank" rel="noopener">${esc(a.titolo)}</a>` : esc(a.titolo);
  box.innerHTML = p.tipo === "gruppo"
    ? (arts.length ? `<ol class="k-elenco">${arts.map(a => `<li>${link(a)} <span class="muto">· ${esc(a.breve || "")}</span></li>`).join("")}</ol>` : `<div class="muto piccolo">Ancora nessuna fonte: aggiungila qui sotto, oppure controlla bene il testo.</div>`)
    : `<div class="k-citazione">${p.articolo && p.articolo.uid ? `<a href="/articolo/${p.articolo.uid}">${esc(p.citazione || "")}</a>` : esc(p.citazione || "")}</div>`;
}
function segue() {
  const box = $("k-segue"); if (!box) return;
  box.innerHTML = (p.segue || []).map(a => `<span class="chip-filtro acceso" data-arg="${esc(a)}">${esc(a)} <b aria-hidden="true">×</b></span>`).join("")
    + `<input type="text" list="k-argomenti" id="k-segue-nuovo" placeholder="${(p.segue || []).length ? "Un altro argomento…" : "Per esempio «estinzione»: scegli un tag della libreria"}" aria-label="Argomento da seguire">
       <datalist id="k-argomenti">${(D.argomenti || []).map(a => `<option value="${esc(a)}">`).join("")}</datalist>`;
  const nuovi = $("k-nuovi"), n = p.nuovi || [];
  nuovi.innerHTML = n.length ? `<div class="k-nuovi"><b>${n.length === 1 ? "Un articolo nuovo" : n.length + " articoli nuovi"} su questi argomenti</b>
    ${n.map(a => `<div class="k-nuovo" data-uid="${a.uid}"><div><a href="/articolo/${a.uid}">${esc(a.titolo)}</a><div class="muto piccolo">${esc(a.breve)}${a.aggiunto ? " · in libreria dal " + a.aggiunto.split("-").reverse().join("/") : ""}${a.riassunto ? " · con riassunto" : ""}</div></div>
      <div class="k-nuovo-tasti"><button type="button" class="btn piccolo" data-fonte="si">Aggiungi alle fonti</button><button type="button" class="btn piccolo leggero" data-fonte="no">Non serve</button></div></div>`).join("")}</div>` : "";
  const pal = $("k-pallino"); if (pal) { pal.classList.toggle("nascosto", !n.length); pal.textContent = n.length || ""; }
}
async function seguiArgomenti(lista) {
  try { const r = await api(`${banco}/segui`, { argomenti: lista }); p.segue = r.segue; p.nuovi = r.nuovi; segue(); }
  catch (e) { toast(e.message, 5000); }
}
if ($("k-segue")) {
  $("k-segue").addEventListener("click", e => { const c = e.target.closest("[data-arg]"); if (c) seguiArgomenti((p.segue || []).filter(a => a !== c.dataset.arg)); });
  $("k-segue").addEventListener("change", e => { if (e.target.id === "k-segue-nuovo" && e.target.value.trim()) seguiArgomenti([...(p.segue || []), e.target.value.trim()]); });
  $("k-nuovi").addEventListener("click", async e => {
    const b = e.target.closest("[data-fonte]"); if (!b) return;
    await aggiungiFonte(b.closest("[data-uid]").dataset.uid, b.dataset.fonte === "si");
  });
}
async function aggiungiFonte(uid, aggiungi_) {
  try {
    await salvaSubito();
    const r = await api(`${banco}/fonte`, { uid, aggiungi: aggiungi_ });
    if (idea) return location.reload();
    for (const k of ["articoli", "articolo", "tipo", "gruppo", "uids", "nuovi", "citazione", "visti"]) if (r.post[k] !== undefined) p[k] = r.post[k];
    fonti(); segue(); ridisegna();
    if (aggiungi_) toast(`Aggiunto alle fonti: nel testo si cita con [${(p.articoli || []).length}]`, 4500);
  } catch (e) { toast(e.message, 5000); }
}
if ($("k-cerca-fonte")) window.Bozze.sceltaArticoli($("k-cerca-fonte"), [], uids => { if (uids.length) aggiungiFonte(uids[uids.length - 1], true); });

// ---------------------------------------------------------------- ritagli
const ins = $("k-inserisci");
if (ins) ins.addEventListener("click", async () => {
  const rid = $("k-ritaglio").value;
  if (!rid) return toast("Scegli prima un ritaglio");
  await salvaSubito();
  try { await api(`${banco}/ritaglio/${rid}`, { dopo: $("k-dopo").value }); location.reload(); }
  catch (e) { toast(e.message, 5000); }
});
let selezione = "";
document.addEventListener("selectionchange", () => {
  const a = document.activeElement;
  if (a && (a.tagName === "TEXTAREA" || a.tagName === "INPUT") && a.selectionEnd > a.selectionStart) selezione = a.value.slice(a.selectionStart, a.selectionEnd);
});
const btnTesto = $("k-ritaglia-testo");
if (btnTesto) {
  btnTesto.addEventListener("pointerdown", e => e.preventDefault());   // la selezione non deve sparire
  btnTesto.addEventListener("click", async () => {
    if (!selezione.trim()) return toast("Seleziona prima un pezzo di testo in una scheda o nella didascalia");
    try { await api("/api/bozze/ritaglio", { settimana: D.sid, post: p.id, testo: selezione }); toast("Messo nei ritagli", 3000); selezione = ""; }
    catch (e) { toast(e.message, 5000); }
  });
}

// ---------------------------------------------------------------- tutto insieme
function tutto() {
  if (idea) return;
  elencoVoci(); nastroDisegna(); elenco().forEach(v => ridisegnaUna(v.chiave)); conta(); scaletta(); filo(); composizione();
  const st = $("k-stato");
  if (st && p.stato === "bozza") st.textContent = p.slide.some(s => !(s.testo || "").trim()) ? "In costruzione" : "Da rivedere";
}
if (!idea && voci) {
  $("k-annulla").addEventListener("click", annulla);
  document.addEventListener("keydown", e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z" && !e.shiftKey && !e.target.closest("input, textarea, select")) { e.preventDefault(); annulla(); }
  });
  percorso(); fonti(); segue();
  pronto.then(() => { tutto(); if ((p.proposta || {}).operazioni) linguetta("claude"); });
  window.addEventListener("resize", attesa(() => voci.querySelectorAll("textarea").forEach(cresci), 200));
}

// ---------------------------------------------------------------- uno spunto ancora da scrivere: dossier e scaletta
const boxArt = $("k-articoli");
if (boxArt) {
  const urlIdea = `/api/redazione/${p.id}`;
  const salvaIdea = attesa(async corpo => { try { await api(`${urlIdea}/scaletta/salva`, corpo); } catch (e) { toast(e.message, 5000); } }, 600);
  window.Bozze.sceltaArticoli(boxArt, p.scelti || [], uids => salvaIdea({ uids }));
  sez.querySelectorAll("[data-idea]").forEach(el => el.addEventListener(el.tagName === "SELECT" || el.type === "checkbox" ? "change" : "input",
    () => salvaIdea({ [el.dataset.idea]: el.type === "checkbox" ? el.checked : el.value })));
  percorso(); segue();
  // la scaletta: una riga per slide
  const righe = $("k-scaletta");
  const leggiScaletta = () => [...righe.querySelectorAll(".k-riga")].map(r => ({ titolo: r.querySelector("[data-r=titolo]").value,
    punti: r.querySelector("[data-r=punti]").value, visivo: r.querySelector("[data-r=visivo]").value, fonti: (r.dataset.fonti || "").split(",").filter(Boolean).map(Number) }));
  const salvaScaletta = attesa(async () => { try { await api(`${urlIdea}/scaletta/salva`, { scaletta: leggiScaletta() }); } catch (e) { toast(e.message, 5000); } }, 700);
  const riga = (x = {}) => {
    const d = document.createElement("div"); d.className = "k-riga"; d.dataset.fonti = (x.fonti || []).join(",");
    d.innerHTML = `<span class="k-riga-n"></span><div class="k-riga-campi">
      <input type="text" data-r="titolo" placeholder="Il punto della slide, come titolo" value="${esc(x.titolo || "")}">
      <textarea data-r="punti" rows="2" placeholder="Cosa dire">${esc(x.punti || "")}</textarea>
      <div class="k-riga-sotto"><select data-r="visivo">${Object.entries(NOMI_VISIVI).map(([k, t]) => `<option value="${k}" ${k === (x.visivo || "") ? "selected" : ""}>${t}</option>`).join("")}</select>
      ${(x.fonti || []).length ? `<span class="muto piccolo">fonti [${x.fonti.join(", ")}]</span>` : ""}
      <button type="button" class="btn piccolo leggero" data-r="su" title="Sposta su">↑</button><button type="button" class="btn piccolo leggero" data-r="giu" title="Sposta giù">↓</button>
      <button type="button" class="btn piccolo leggero rosso" data-r="via" title="Togli la slide">×</button></div></div>`;
    return d;
  };
  const numera = () => righe.querySelectorAll(".k-riga-n").forEach((n, i) => { n.textContent = i + 1; });
  if (righe) {
    (p.scaletta || []).forEach(x => righe.appendChild(riga(x))); numera();
    righe.addEventListener("input", salvaScaletta); righe.addEventListener("change", salvaScaletta);
    righe.addEventListener("click", e => {
      const b = e.target.closest("[data-r=su],[data-r=giu],[data-r=via]"); if (!b) return;
      const r = b.closest(".k-riga");
      if (b.dataset.r === "via") r.remove();
      else if (b.dataset.r === "su" && r.previousElementSibling) r.parentNode.insertBefore(r, r.previousElementSibling);
      else if (b.dataset.r === "giu" && r.nextElementSibling) r.parentNode.insertBefore(r.nextElementSibling, r);
      numera(); salvaScaletta();
    });
    const piu = $("k-scaletta-piu");
    if (piu) piu.addEventListener("click", () => { righe.appendChild(riga()); numera(); righe.lastElementChild.querySelector("input").focus(); });
  }
  // togliere un punto del dossier
  sez.querySelectorAll(".k-dossier [data-via]").forEach(b => b.addEventListener("click", async () => {
    b.closest("li").remove();
    const resto = [...sez.querySelectorAll(".k-dossier li")].map(li => li.dataset.punto);
    try { await api(`${urlIdea}/scaletta/salva`, { dossier: resto }); } catch (e) { toast(e.message, 5000); }
  }));
  const lancia = async (btn, url) => {
    btn.disabled = true;
    await salvaSubito();
    try { const r = await api(url, {}); await segui(r.lavoro); } catch (er) { toast(er.message, 6000); }
    btn.disabled = false;
  };
  const bs = $("k-scaletta-prepara");
  if (bs) bs.addEventListener("click", () => {
    if (p.scaletta && p.scaletta.length && !confirm("Claude rifà dossier e scaletta da capo: le tue correzioni alla scaletta si perdono. Procedo?")) return;
    lancia(bs, `${urlIdea}/scaletta`);
  });
  const bw = $("k-scrivi");
  if (bw) bw.addEventListener("click", () => lancia(bw, `${urlIdea}/scrivi`));
  const bi = $("k-scrivo-io");
  if (bi) bi.addEventListener("click", async () => {
    bi.disabled = true;
    try { await salvaSubito(); if (righe) await api(`${urlIdea}/scaletta/salva`, { scaletta: leggiScaletta() }); await api(`${urlIdea}/scrivo-io`, { struttura: p.struttura || "" }); location.reload(); }
    catch (e) { toast(e.message, 6000); bi.disabled = false; }
  });
}

// ---------------------------------------------------------------- versioni
sez.querySelectorAll("[data-versione]").forEach(b => b.addEventListener("click", async () => {
  if (!confirm("Torno a questa versione? Quella di adesso resta tra le versioni, puoi riprenderla.")) return;
  await salvaSubito();
  try { await api(`${banco}/versione/${b.dataset.versione}`, {}); location.reload(); } catch (e) { toast(e.message, 5000); }
}));

if (window.Metricool) window.Metricool.primaDiMandare = () => salvaSubito();   // a Metricool va il testo com'è adesso
// «Ricava reel» e «Ricava storie» aprono un'altra pagina: prima si salva, così là arriva il testo com'è adesso
sez.querySelectorAll("a[data-vai]").forEach(a => a.addEventListener("click", async ev => {
  ev.preventDefault();
  try { await salvaSubito(); } catch (e) { /* si va lo stesso: al massimo là c'è il testo dell'ultimo salvataggio */ }
  location.href = a.href;
}));
// ---------------------------------------------------------------- azioni sul post
sez.querySelectorAll("[data-azione]").forEach(el => el.addEventListener("click", async () => {
  const a = el.dataset.azione;
  if (a === "approva" || a === "pubblicato" || a === "bozza") {
    if (a === "approva" && p.stato === "bozza") {
      const vuote = p.slide.filter(s => !(s.testo || "").trim()).length;
      const dubbi = [vuote ? `${vuote} ${vuote === 1 ? "scheda è ancora vuota" : "schede sono ancora vuote"}` : "", tagliate.size ? `in ${tagliate.size} ${tagliate.size === 1 ? "scheda" : "schede"} il testo non entra nella slide` : "",
        (p.proposta || {}).operazioni && p.proposta.operazioni.some(o => o.stato === "attesa") ? "ci sono proposte di Claude in attesa" : ""].filter(Boolean);
      if (dubbi.length && !confirm(`Prima di approvare: ${dubbi.join("; ")}. Approvo lo stesso?`)) return;
    }
    try { await salvaSubito(); await api(base, { stato: a === "approva" ? "approvato" : a }); location.reload(); } catch (e) { toast(e.message, 5000); }
  } else if (a === "copia") {
    await salvaSubito();
    copia(sez.querySelector(".d-da-copiare").value);
  } else if (a === "immagini") {
    esporta(sez, p, el);
  } else if (a === "programma") {
    await salvaSubito();
    window.Bozze.apriProgramma(p.id, p.gancio || p.appunto || "Idea", el);
  } else if (a === "sposta") {
    if (!confirm("Tolgo il post dal calendario? Torna nelle bozze così com'è.")) return;
    await salvaSubito();
    try { await api("/api/calendario/togli", { settimana: D.sid, post: p.id }); location.href = `/divulgazione/post/bozze/${p.id}`; } catch (e) { toast(e.message, 5000); }
  } else if (a === "variante") {
    await salvaSubito();
    try { const r = await api("/api/bozze/variante", { settimana: D.sid, post: p.id }); location.href = `/divulgazione/post/bozze/${r.post}`; } catch (e) { toast(e.message, 5000); }
  } else if (a === "rifai") {
    if (!confirm("Claude riscrive il post da capo, rileggendo le fonti (le schede bloccate restano). Il testo di adesso resta tra le versioni. Procedo?")) return;
    await salvaSubito();
    try { const r = await api(`${base}/rifai`, { indicazioni: p.indicazioni || "" }); await segui(r.lavoro); }
    catch (e) { toast(e.message, 6000); }
  } else if (a === "togli") {
    if (!confirm("Metto il post nel cestino? Resta recuperabile per 30 giorni, dalle Bozze.")) return;
    try { await api(`${base}/togli`, {}); location.href = D.sid === "bozze" ? "/divulgazione/bozze" : "/divulgazione"; } catch (e) { toast(e.message, 5000); }
  }
}));
})();
