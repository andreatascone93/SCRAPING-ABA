// Divulgazione · Con te presente: i contenuti in cui c'è Andrea (pagine divulgazione_presente*.html).
// La pagina dell'elenco sceglie che cosa creare e da dove partire. La pagina del reel ha tre tempi: lo script
// (scene e battute, scritte da Claude e corrette a mano), il girato (i video scelti, ascoltati e montati dal
// server) e il montaggio (tagli, grafiche, colore, esportazione). L'anteprima nel telefono disegna il video e sopra
// le grafiche con lo stesso codice che poi fa i fotogrammi del video finito (parlato.js).
(() => {
const D = window.PRESENTE;
const $ = (s, dove = document) => dove.querySelector(s), $$ = (s, dove = document) => [...dove.querySelectorAll(s)];
const virgola = (n, d = 1) => Number(n).toFixed(d).replace(".", ",");
const minuti = s => { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
const nuovoId = usati => { for (;;) { const k = Math.floor(Math.random() * 0xffffff).toString(16).padStart(6, "0"); if (!usati.has(k)) { usati.add(k); return k; } } };
const cresce = ta => { ta.style.height = "auto"; ta.style.height = ta.scrollHeight + 2 + "px"; };
const barra = (box, f, testo) => {
  box.classList.remove("nascosto");
  if (!box.firstChild) box.innerHTML = `<div class="barra"><div></div></div><div class="msg-riga"><span class="msg"></span><span class="tempo"></span></div>`;
  $(".barra div", box).style.width = Math.max(3, f * 100) + "%"; $(".msg", box).textContent = testo;
};

if ($("#p-crea")) elenco(); else if ($("#p-pagina")) reel();

// ================================================================== l'elenco: che cosa creare, da dove partire
function elenco() {
  const S = { tipo: "reel", origine: "nuovo", colore: "lilla" };
  const C = D.contenuti;
  const quanti = n => n ? (n === 1 ? "1 contenuto" : n + " contenuti") : "Ancora nessuno";
  $("#p-n-pubblicati").textContent = quanti(C.pubblicati.length); $("#p-n-bozze").textContent = quanti(C.bozze.length);
  $('[data-origine="pubblicati"]').disabled = !C.pubblicati.length; $('[data-origine="bozze"]').disabled = !C.bozze.length;
  const aggiorna = () => {
    $$("#p-tipo button").forEach(b => { const si = b.dataset.tipo === S.tipo; b.classList.toggle("acceso", si); b.setAttribute("aria-checked", si); });
    $$("#p-origine button").forEach(b => { const si = b.dataset.origine === S.origine; b.classList.toggle("acceso", si); b.setAttribute("aria-checked", si); });
    $$("#p-colore button").forEach(b => b.classList.toggle("acceso", b.dataset.colore === S.colore));
    const daPost = S.origine !== "nuovo";
    $("#p-da-post").classList.toggle("nascosto", !daPost); $("#p-da-zero").classList.toggle("nascosto", daPost);
    // da un post singolo non si ricava un carosello: non ha schede
    const adatti = daPost ? C[S.origine].filter(p => S.tipo !== "carosello" || !p.singolo) : [];
    if (daPost) $("#p-post").innerHTML = adatti.map(p => `<option value="${esc(p.sid)}|${esc(p.pid)}">${esc(p.titolo)} · ${esc(p.rubrica || "")} · ${esc(p.dove)}</option>`).join("");
    const video = S.tipo === "reel" || S.tipo === "mani", foto = !video;
    $("#p-rubrica-campo").classList.toggle("nascosto", !foto);
    $("#p-crea-dice").textContent = S.tipo === "reel" ? "Fai scrivere lo script a Claude" : S.tipo === "mani" ? "Fai scrivere script e disegno a Claude" : S.tipo === "singolo" ? "Fai scrivere il post a Claude"
      : daPost ? "Fai scrivere la scaletta delle foto a Claude" : "Fai scrivere il carosello a Claude";
    $("#p-crea-vuoto").textContent = foto ? "Vado avanti senza Claude" : "Lo scrivo io";
    $("#p-crea-vuoto").title = foto ? "Si apre la pagina del post: i testi e le foto si mettono a mano" : "Si apre lo script vuoto: le scene e le battute si scrivono a mano";
    $("#p-crea-nota").textContent = S.tipo === "reel" ? ""
      : S.tipo === "mani" ? "Claude scrive che cosa dire e, scena per scena, che cosa disegnare. Poi registri la voce con il microfono e riprendi le mani: Postilla le mette a tempo."
      : S.tipo === "singolo" ? "Claude scrive il titolo e la didascalia e dice che foto farti. Il post nasce nelle bozze."
      : S.origine === "bozze" ? "Le foto entrano in quella bozza: il testo resta com'è, e le foto si possono sempre togliere."
      : S.origine === "pubblicati" ? "Nasce una copia nelle bozze: il post pubblicato non si tocca."
      : "Claude scrive il carosello e dice che foto farti. Per partire dagli articoli della libreria, con le fonti, conviene scriverlo con «Nuovo contenuto» e poi tornare qui scegliendo «Da una bozza».";
    $("#p-crea").disabled = $("#p-crea-vuoto").disabled = daPost && !adatti.length;
  };
  $("#p-tipo").addEventListener("click", e => { const b = e.target.closest("button"); if (b) { S.tipo = b.dataset.tipo; aggiorna(); } });
  $("#p-origine").addEventListener("click", e => { const b = e.target.closest("button"); if (b && !b.disabled) { S.origine = b.dataset.origine; aggiorna(); } });
  $("#p-colore").addEventListener("click", e => { const b = e.target.closest("button"); if (b) { S.colore = b.dataset.colore; aggiorna(); } });
  const crea = async scrivi => {
    let origine;
    if (S.origine === "nuovo") {
      origine = { tipo: "nuovo", argomento: $("#p-argomento").value.trim(), note: $("#p-note").value.trim(), colore: S.colore, rubrica: $("#p-rubrica").value };
      if (origine.argomento.length < 3) { toast("Scrivi l'argomento, anche in poche parole."); $("#p-argomento").focus(); return; }
    } else { const [sid, pid] = $("#p-post").value.split("|"); origine = { tipo: "post", sid, pid }; }
    $("#p-crea").disabled = $("#p-crea-vuoto").disabled = true;
    let vai = "";
    try {
      const r = await api("/api/presente/crea", { tipo: S.tipo, origine, scrivi });
      vai = r.vai || "/divulgazione/presente/" + r.id;       // i post con le foto hanno la loro pagina
      if (r.lavoro) await seguiLavoro(r.lavoro, $("#p-av"), { suggerimento: "Claude ragiona prima di scrivere: può volerci più di un minuto. Quello che scrive si rivede e si corregge nella pagina che si apre." });
      location.href = vai;
    } catch (e) {
      toast(e.message, 7000);
      if (vai) setTimeout(() => { location.href = vai; }, 2500);     // il contenuto c'è: a Claude si può richiedere da lì
      else $("#p-crea").disabled = $("#p-crea-vuoto").disabled = false;
    }
  };
  $("#p-crea").addEventListener("click", () => crea(true));
  $("#p-crea-vuoto").addEventListener("click", () => crea(false));
  const el = $("#p-elenco");
  if (el) el.addEventListener("click", async e => {
    const b = e.target.closest("[data-butta]");
    if (!b || !confirm("Butto via questo contenuto? Script e montaggio si perdono; i video girati restano dove sono.")) return;
    try { await api(`/api/presente/${b.dataset.butta}/elimina`, {}); b.closest(".p-voce").remove(); } catch (err) { toast(err.message, 5000); }
  });
  aggiorna();
}

// ================================================================== la pagina del reel
function reel() {
const P = window.Parlato, T = D.tipi, FPS = D.limiti.fps;
let pr = D.pr, copione = pr.copione;
const MANI = pr.formato === "mani";
let pianoOra = null, pianoVideo = null, R = null, vista = "script", pannello = "tagli";
const video = $("#p-video"), tela = $("#p-tela");
const O = { t: 0, va: false, ultimo: 0, fermaA: null, chiave: "", scena: -1 };
const NOMI_TEMPO = { script: "Script da rivedere", girato: "Girato da montare", montato: "Montaggio da rivedere", pronto: "Reel pronto" };
const NOMI_VOCI = { elenco: "Le voci, una per riga", catena: "I riquadri della catena, in ordine", confronto: "Le righe: sinistra, destra, sinistra, destra…", matrice: "Le quattro caselle" };

// ---------------------------------------------------------------- il salvataggio
let inSospeso = null, timerSalva = null, salvando = Promise.resolve();
function daSalvare(dati) {
  inSospeso = inSospeso || {};
  for (const [k, v] of Object.entries(dati)) inSospeso[k] = (k === "battute" || k === "aspetto" || k === "inquadrature") ? { ...(inSospeso[k] || {}), ...v } : v;
  clearTimeout(timerSalva); timerSalva = setTimeout(salvaOra, 700);
  $("#p-salvato").textContent = "…";
}
function salvaOra() {
  clearTimeout(timerSalva);
  if (!inSospeso) return salvando;
  const dati = inSospeso; inSospeso = null;
  salvando = salvando.then(() => api(`/api/presente/${pr.id}/salva`, dati)).then(r => { accogli(r); $("#p-salvato").textContent = "Salvato"; })
    .catch(e => { $("#p-salvato").textContent = "Non salvato"; toast(e.message, 5000); });
  return salvando;
}
function accogli(r) { pr = r; pr.copione = copione; intestazione(); }       // lo script che conta è quello nella pagina
window.addEventListener("beforeunload", () => { if (inSospeso) navigator.sendBeacon(`/api/presente/${pr.id}/salva`, new Blob([JSON.stringify(inSospeso)], { type: "application/json" })); });

function misura() {
  const bb = copione.scene.flatMap(s => s.battute).filter(b => b.testo.trim());
  const parole = bb.reduce((n, b) => n + b.testo.trim().split(/\s+/).length, 0);
  return { battute: bb.length, parole, secondi: Math.round(parole / D.limiti.parole_al_secondo + .35 * bb.length) };
}
function intestazione() {
  const m = misura(), t = $("#p-tempo");
  t.dataset.tempo = pr.tempo; t.textContent = NOMI_TEMPO[pr.tempo] || "";
  $("#p-misura").textContent = m.battute ? `${m.battute} battute · ${m.parole} parole · circa ${m.secondi} secondi` : "Script da scrivere";
  $("#p-titolo").textContent = pr.titolo || "Reel";
  $("#p-chiedi-dice").textContent = m.battute ? "Riscrivi lo script" : "Fai scrivere lo script a Claude";
  $("#p-prima").classList.toggle("nascosto", !pr.c_e_prima);
  const risposta = $("#p-risposta"); risposta.textContent = pr.risposta || ""; risposta.classList.toggle("nascosto", !pr.risposta);
  $("#p-pagina").style.setProperty("--d-colore", `var(--${pr.colore})`); $("#p-pagina").style.setProperty("--d-tenue", `var(--${pr.colore}-tenue)`);
}

// ---------------------------------------------------------------- la regia e l'anteprima
// Finché il video non è montato i tempi sono stimati dal testo (le parole al ritmo di chi parla con calma)
function pianoStimato() {
  let t = 0; const battute = [];
  for (const s of copione.scene) for (const b of s.battute) {
    const parole = b.testo.trim().split(/\s+/).filter(Boolean);
    if (!parole.length) continue;
    const o0 = t, pp = parole.map(w => { const d = (w.length + 1) / 15.5, p = { w, t: +t.toFixed(3), d: +d.toFixed(3) }; t += d; return p; });
    battute.push({ id: b.id, o0, o1: t, parole: pp, testo: b.testo }); t += .3;
  }
  return { battute, durata: Math.max(.5, t + .2), fotogrammi: Math.round((t + .2) * FPS) };
}
let _sagoma = null;
function sagoma() {                      // al posto del video, finché non c'è: una figura a mezzo busto
  if (_sagoma) return _sagoma;
  const t = document.createElement("canvas"); t.width = 540; t.height = 960;
  const c = t.getContext("2d"), g = c.createLinearGradient(0, 0, 0, 960);
  if (MANI) {                            // «mani e voce»: un tavolo, il foglio e una mano con il pennarello
    c.fillStyle = "#cfc6b6"; c.fillRect(0, 0, 540, 960);
    c.fillStyle = "#fffdf8"; c.strokeStyle = "#b9b0a0"; c.lineWidth = 2; c.fillRect(34, 60, 472, 800); c.strokeRect(34, 60, 472, 800);
    c.strokeStyle = "#d9d2c5"; c.lineWidth = 5; c.lineCap = "round";
    for (const [x0, y0, x1] of [[90, 300, 330], [90, 350, 400], [90, 400, 290]]) { c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y0); c.stroke(); }
    c.fillStyle = "#958e82"; c.beginPath(); c.moveTo(540, 960); c.lineTo(350, 960); c.quadraticCurveTo(318, 760, 372, 610);
    c.quadraticCurveTo(392, 560, 430, 566); c.quadraticCurveTo(470, 580, 540, 650); c.closePath(); c.fill();
    c.strokeStyle = "#5b5549"; c.lineWidth = 16; c.beginPath(); c.moveTo(430, 650); c.lineTo(322, 452); c.stroke();
    c.strokeStyle = "#17151c"; c.lineWidth = 7; c.beginPath(); c.moveTo(322, 452); c.lineTo(313, 436); c.stroke();
    return (_sagoma = t);
  }
  g.addColorStop(0, "#dcd7ce"); g.addColorStop(1, "#c3bdb2"); c.fillStyle = g; c.fillRect(0, 0, 540, 960);
  c.fillStyle = "#958e82"; c.beginPath(); c.arc(270, 392, 104, 0, 7); c.fill();
  c.beginPath(); c.moveTo(48, 960); c.quadraticCurveTo(62, 588, 270, 570); c.quadraticCurveTo(478, 588, 492, 960); c.closePath(); c.fill();
  return (_sagoma = t);
}
const vero = () => vista === "montaggio" && !!pianoVideo;
const perRegia = () => ({ copione, colore: pr.colore, sottotitoli: pr.sottotitoli, testata: pr.testata, fonti: pr.fonti, fuoco: pr.fuoco, alto: pr.alto,
  formato: pr.formato, animata: pr.animata, segno_veloce: !pr.mani || pr.mani.segno !== false });
function rifaiRegia() {
  R = P.regia(perRegia(), vero() ? pianoVideo : pianoStimato(), { profilo: D.profilo });
  O.t = Math.min(O.t, R.durata); O.chiave = ""; O.scena = -1;
  const cur = $("#p-cursore"); cur.max = Math.max(.1, R.durata).toFixed(2);
  $("#p-scene-barra").innerHTML = R.scene.map((s, i) => `<button type="button" data-vai="${s.t0.toFixed(2)}" style="flex:${Math.max(.3, s.t1 - s.t0).toFixed(2)}" title="${esc(T[s.tipo].nome)}">${copione.scene.findIndex(x => x.id === s.id) + 1}</button>`).join("");
  $$(".v-quanto").forEach(q => { const s = R.scene.find(x => x.id === q.closest("[data-scena]").dataset.scena); q.textContent = s ? "≈ " + virgola(s.t1 - s.t0, 0) + " s" : "senza battute"; });
  $$(".p-quando").forEach(q => { const s = R.scene.find(x => x.id === q.closest("[data-scena]").dataset.scena); q.textContent = s && s.passi[+q.dataset.quando] != null ? virgola(s.passi[+q.dataset.quando]) + " s" : ""; });
}
function disegna() {
  if (!R) return;
  const scala = Math.min(1, Math.max(.2, tela.clientWidth * (window.devicePixelRatio || 1) / P.W));
  const k = [O.t.toFixed(3), scala.toFixed(3), $("#p-zone").checked, vero() ? video.readyState + "|" + video.currentTime.toFixed(3) : "s"].join("|");
  if (k === O.chiave) return;
  O.chiave = k;
  P.anteprima(tela, R, O.t, vero() ? video : sagoma(), scala, { guide: $("#p-zone").checked });
  $("#p-cursore").value = O.t; $("#p-orologio").textContent = minuti(O.t) + " / " + minuti(R.durata);
  const s = P.scenaA(R, O.t), n = s ? s.n : -1;
  if (n !== O.scena) {
    O.scena = n;
    $$("#p-scene-barra button").forEach((b, i) => b.classList.toggle("acceso", i === n));
    $$(".v-scena").forEach(a => a.classList.toggle("in-scena", !!s && a.dataset.scena === s.id));
  }
  if (vista === "montaggio") { const b = (pianoVideo ? pianoVideo.battute : []).find(b => O.t >= b.o0 && O.t < b.o1); $$(".p-taglio").forEach(x => x.classList.toggle("adesso", !!b && x.dataset.b === b.id)); }
}
function giro(adesso) {
  requestAnimationFrame(giro);
  if (O.va && R) {
    if (vero()) { O.t = video.currentTime; if (video.ended || O.t >= R.durata - .03) ferma(); }
    else { O.t += (adesso - O.ultimo) / 1000; if (O.t >= R.durata) { O.t = R.durata; ferma(); } }
    if (O.fermaA != null && O.t >= O.fermaA) ferma();
  }
  O.ultimo = adesso;
  disegna();
}
const ICO = { play: '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l12-7.5Z"/></svg>', pausa: '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14"/></svg>' };
function tasto() { $("#p-play").innerHTML = O.va ? ICO.pausa : ICO.play; $("#p-play").setAttribute("aria-label", O.va ? "Ferma l'anteprima" : "Avvia l'anteprima"); }
function ferma() { O.va = false; O.fermaA = null; if (!video.paused) video.pause(); tasto(); }
function parti() {
  if (!R || R.durata <= 0) return;
  if (O.t >= R.durata - .05) vai(0);
  O.va = true; O.ultimo = performance.now();
  if (vero()) video.play().catch(() => { O.va = false; tasto(); });
  tasto();
}
function vai(t) {
  O.t = Math.max(0, Math.min(R ? R.durata : 0, t)); O.chiave = "";
  if (vero()) { try { video.currentTime = O.t; } catch (e) { /* non ancora caricato */ } }
}
$("#p-play").addEventListener("click", () => O.va ? ferma() : parti());
$("#p-tocco").addEventListener("click", () => O.va ? ferma() : parti());
$("#p-cursore").addEventListener("input", e => { ferma(); vai(+e.target.value); });
$("#p-scene-barra").addEventListener("click", e => { const b = e.target.closest("[data-vai]"); if (b) { ferma(); vai(+b.dataset.vai + .01); } });
$("#p-zone").addEventListener("change", () => { O.chiave = ""; });
["seeked", "loadeddata", "canplay"].forEach(ev => video.addEventListener(ev, () => { O.chiave = ""; }));
window.addEventListener("resize", () => { O.chiave = ""; });

// ---------------------------------------------------------------- le scene: lo script e le grafiche
function campo(s, k, nome, max) {
  const v = s[k] || "";
  return `<label class="v-campo"><span class="v-nome"><span>${esc(nome)}</span><span class="v-conta ${v.length > max ? "troppo" : ""}">${v.length}/${max}</span></span>
    <input type="text" data-campo="${k}" data-max="${max}" value="${esc(v)}" maxlength="${Math.max(40, max * 2)}"></label>`;
}
function coppia(s, k, nomi, max) {
  const v = s[k] || ["", ""];
  return `<div class="p-due">${[0, 1].map(i => `<label class="v-campo"><span class="v-nome"><span>${nomi[i]}</span></span>
    <input type="text" data-coppia="${k}:${i}" value="${esc(v[i] || "")}" maxlength="${Math.max(40, max * 2)}"></label>`).join("")}</div>`;
}
function schedaScena(s, i, modo) {
  const t = T[s.tipo];
  let h = `<article class="v-scena" data-scena="${s.id}"><header><button type="button" class="v-num" data-vai-scena title="Guarda questa scena nell'anteprima">${i + 1}</button>
    <select class="v-tipo" data-tipo aria-label="Che cosa si vede in questa scena">${D.ordine.tipi.map(k => `<option value="${k}" ${k === s.tipo ? "selected" : ""}>${esc(T[k].nome)}</option>`).join("")}</select>
    <span class="v-quanto" data-quanto></span><span class="d-spazio"></span>
    ${modo === "script" ? `<button type="button" class="v-b" data-su title="Sposta su" aria-label="Sposta su">↑</button><button type="button" class="v-b" data-giu title="Sposta giù" aria-label="Sposta giù">↓</button><button type="button" class="v-b" data-via title="Togli la scena" aria-label="Togli la scena">✕</button>` : ""}
    </header><div class="muto piccolo v-cosa">${esc(t.cosa)}</div><div class="v-campi">`;
  for (const [k, nome, max] of t.campi) h += campo(s, k, nome, max);
  if (t.righe) h += coppia(s, "righe", ["Riga in alto", "Riga in basso"], t.righe);
  if (t.colonne) h += coppia(s, "colonne", ["Colonna di sinistra", "Colonna di destra"], t.colonne);
  if (t.grafico) h += `<label class="v-campo v-corto"><span class="v-nome"><span>Andamento</span></span><select data-grafico>${D.ordine.grafici.map(k => `<option value="${k}" ${k === s.grafico ? "selected" : ""}>${esc(D.grafici[k])}</option>`).join("")}</select></label>`;
  if (t.voci) {
    const [minimo, massimo, lung] = t.voci, voci = s.voci || [], due = s.tipo === "confronto" || s.tipo === "matrice";
    h += `<div class="v-campo"><span class="v-nome"><span>${NOMI_VOCI[s.tipo]}</span></span><div class="p-voci ${due ? "p-due" : ""}">` + voci.map((v, k) => `<div class="p-voce-riga">
      <input type="text" data-voce="${k}" value="${esc(v)}" maxlength="${Math.max(40, lung * 2)}" aria-label="Voce ${k + 1}">${modo === "grafiche"
        ? `<button type="button" class="v-b" data-ritocco-voce="${k}:-0.2" title="Falla comparire prima">◂</button><span class="p-quando" data-quando="${k}"></span><button type="button" class="v-b" data-ritocco-voce="${k}:0.2" title="Falla comparire dopo">▸</button>`
        : (voci.length > minimo ? `<button type="button" class="v-b" data-via-voce="${k}" title="Togli la voce" aria-label="Togli la voce">✕</button>` : "")}</div>`).join("") + `</div>
      ${modo === "script" && voci.length < massimo ? `<button type="button" class="btn piccolo leggero" data-piu-voce>+ Voce</button>` : ""}</div>`;
  }
  h += "</div>";
  if (modo === "script") {
    const prima = copione.scene.slice(0, i).reduce((n, x) => n + x.battute.length, 0);
    h += `<div class="p-battute"><span class="v-nome"><span>Cosa dici</span></span>` + s.battute.map((b, k) => `<div class="p-battuta"><span>${prima + k + 1}</span>
      <textarea data-battuta="${b.id}" rows="1" maxlength="${D.limiti.battuta}" placeholder="La frase da dire">${esc(b.testo)}</textarea>
      <button type="button" class="v-b" data-via-battuta="${b.id}" title="Togli la battuta" aria-label="Togli la battuta">✕</button></div>`).join("") + `
      <button type="button" class="btn piccolo leggero" data-piu-battuta>+ Battuta</button></div>`;
  }
  return h + "</article>";
}
function sistema(s) {                    // i campi che servono al tipo della scena, quando lo si cambia
  const t = T[s.tipo];
  if (t.voci) { s.voci = (s.voci || []).slice(0, t.voci[1]); while (s.voci.length < t.voci[0]) s.voci.push(""); } else delete s.voci;
  for (const k of ["righe", "colonne"]) if (t[k]) s[k] = [(s[k] || [])[0] || "", (s[k] || [])[1] || ""]; else delete s[k];
  if (t.grafico) s.grafico = s.grafico || "aumento"; else delete s.grafico;
  delete s.ritocchi;
}
function disegnaScene() {
  const usati = () => new Set(copione.scene.flatMap(s => [s.id, ...s.battute.map(b => b.id)]));
  copione.scene.forEach(s => { if (!s.id) s.id = nuovoId(usati()); if (T[s.tipo].voci && !s.voci) sistema(s); });
  $("#p-scene").innerHTML = copione.scene.map((s, i) => schedaScena(s, i, "script")).join("")
    || `<div class="v-nota">Lo script è vuoto. Si può chiedere a Claude qui sopra, oppure aggiungere le scene a mano qui sotto.</div>`;
  $("#p-grafiche").innerHTML = copione.scene.map((s, i) => schedaScena(s, i, "grafiche")).join("");
  $$(".p-battuta textarea").forEach(cresce);
  $("#p-nuova-cosa").textContent = T[$("#p-nuova-tipo").value].cosa;
  rifaiRegia(); intestazione();
}
function cambiato() { daSalvare({ copione }); rifaiRegia(); intestazione(); }
function ascoltaScene(box) {
  const scena = e => copione.scene.find(s => s.id === e.target.closest("[data-scena]")?.dataset.scena);
  box.addEventListener("input", e => {
    const s = scena(e), x = e.target;
    if (!s) return;
    if (x.dataset.campo) { s[x.dataset.campo] = x.value; const c = x.closest(".v-campo").querySelector(".v-conta"); c.textContent = x.value.length + "/" + x.dataset.max; c.classList.toggle("troppo", x.value.length > +x.dataset.max); }
    else if (x.dataset.voce) s.voci[+x.dataset.voce] = x.value;
    else if (x.dataset.coppia) { const [k, i] = x.dataset.coppia.split(":"); s[k][+i] = x.value; }
    else if (x.dataset.battuta) { s.battute.find(b => b.id === x.dataset.battuta).testo = x.value; cresce(x); }
    else return;
    // l'altra copia della stessa scena (script e grafiche) resta allineata
    $$(`[data-scena="${s.id}"] input`).forEach(y => { if (y !== x && ((x.dataset.campo && y.dataset.campo === x.dataset.campo) || (x.dataset.voce && y.dataset.voce === x.dataset.voce) || (x.dataset.coppia && y.dataset.coppia === x.dataset.coppia))) y.value = x.value; });
    cambiato();
  });
  box.addEventListener("change", e => {
    const s = scena(e), x = e.target;
    if (!s) return;
    if (x.dataset.tipo !== undefined) { s.tipo = x.value; sistema(s); disegnaScene(); cambiato(); }
    else if (x.dataset.grafico !== undefined) { s.grafico = x.value; disegnaScene(); cambiato(); }
  });
  box.addEventListener("click", e => {
    const s = scena(e), b = e.target.closest("button");
    if (!s || !b) return;
    const i = copione.scene.indexOf(s), d = b.dataset;
    if (d.vaiScena !== undefined) { const r = R.scene.find(x => x.id === s.id); if (r) { ferma(); vai(r.t0 + .01); } return; }
    if (d.su !== undefined && i > 0) copione.scene.splice(i - 1, 0, copione.scene.splice(i, 1)[0]);
    else if (d.giu !== undefined && i < copione.scene.length - 1) copione.scene.splice(i + 1, 0, copione.scene.splice(i, 1)[0]);
    else if (d.via !== undefined) { if (s.battute.some(x => x.testo.trim()) && !confirm("Tolgo questa scena con le sue battute?")) return; copione.scene.splice(i, 1); }
    else if (d.piuVoce !== undefined) s.voci.push("");
    else if (d.viaVoce !== undefined) { s.voci.splice(+d.viaVoce, 1); delete s.ritocchi; }
    else if (d.piuBattuta !== undefined) {
      if (misura().battute >= D.limiti.battute) return toast(`Al massimo ${D.limiti.battute} battute: un reel più lungo conviene dividerlo in due.`, 5000);
      s.battute.push({ id: nuovoId(new Set(copione.scene.flatMap(x => x.battute.map(y => y.id)))), testo: "" });
    }
    else if (d.viaBattuta) s.battute = s.battute.filter(x => x.id !== d.viaBattuta);
    else if (d.ritoccoVoce) {
      const [k, passo] = d.ritoccoVoce.split(":").map(Number);
      s.ritocchi = (s.voci || []).map((_, q) => +((s.ritocchi || [])[q] || 0));
      s.ritocchi[k] = Math.max(-4, Math.min(4, +(s.ritocchi[k] + passo).toFixed(2)));
      cambiato();
      const r = R.scene.find(x => x.id === s.id); if (r) { ferma(); vai(Math.max(r.t0, r.passi[k] - .4)); }
      return;
    } else return;
    disegnaScene(); cambiato();
    if (d.piuBattuta !== undefined) { const ta = $$(`#p-scene [data-scena="${s.id}"] .p-battuta textarea`).pop(); if (ta) ta.focus(); }
  });
}
ascoltaScene($("#p-scene")); ascoltaScene($("#p-grafiche"));
$("#p-nuova-tipo").addEventListener("change", e => { $("#p-nuova-cosa").textContent = T[e.target.value].cosa; });
$("#p-nuova").addEventListener("click", () => {
  if (copione.scene.length >= D.limiti.scene) return toast(`Al massimo ${D.limiti.scene} scene.`);
  const usati = new Set(copione.scene.flatMap(s => [s.id, ...s.battute.map(b => b.id)]));
  const s = { id: nuovoId(usati), tipo: $("#p-nuova-tipo").value, battute: [{ id: nuovoId(usati), testo: "" }] };
  sistema(s);
  const fine = copione.scene.findIndex(x => x.tipo === "chiusura");             // la chiusura resta in fondo
  copione.scene.splice(fine >= 0 && s.tipo !== "chiusura" ? fine : copione.scene.length, 0, s);
  disegnaScene(); cambiato();
  const a = $(`#p-scene [data-scena="${s.id}"]`); if (a) { a.scrollIntoView({ block: "center", behavior: "smooth" }); (a.querySelector("input, textarea") || a).focus({ preventScroll: true }); }
});

// ---------------------------------------------------------------- Claude
async function ricarica() { accogli(await api(`/api/presente/${pr.id}`, undefined, "GET")); }
$("#p-chiedi").addEventListener("click", async () => {
  const b = $("#p-chiedi");
  if (misura().battute && !confirm("Claude riscrive lo script tenendo conto delle indicazioni. Quello di adesso resta da parte: si riprende con «Torna alla versione di prima». Procedo?")) return;
  b.disabled = true;
  try {
    await salvaOra();
    const r = await api(`/api/presente/${pr.id}/copione/chiedi`, { richiesta: $("#p-richiesta").value });
    await seguiLavoro(r.lavoro, $("#p-chiedi-av"), { suggerimento: "Claude ragiona prima di scrivere: può volerci più di un minuto." });
    const nuovo = await api(`/api/presente/${pr.id}`, undefined, "GET");
    copione = nuovo.copione; accogli(nuovo); $("#p-richiesta").value = ""; disegnaScene(); toast("Script pronto da rivedere");
  } catch (e) { toast(e.message, 7000); }
  b.disabled = false;
});
$("#p-prima").addEventListener("click", async () => {
  try { await salvaOra(); const nuovo = await api(`/api/presente/${pr.id}/copione/torna`, {}); copione = nuovo.copione; accogli(nuovo); disegnaScene(); toast("Tornato allo script di prima"); }
  catch (e) { toast(e.message, 5000); }
});
const testoScript = () => copione.scene.map((s, i) => s.battute.filter(b => b.testo.trim()).map(b => b.testo.trim()).join("\n")).filter(Boolean).join("\n\n");
$("#p-copia-script").addEventListener("click", () => copia(testoScript()));
$("#p-registrato").addEventListener("click", () => {
  if (!misura().battute) return toast("Prima serve lo script: almeno una battuta da dire.");
  mostraVista("girato");
});

// ---------------------------------------------------------------- il gobbo
const G = { va: false, ultimo: 0, y: 0 };
function gobbo(apri) {
  const velo = $("#p-gobbo-velo");
  velo.classList.toggle("nascosto", !apri); G.va = false;
  if (!apri) return;
  ferma();
  $("#p-gobbo-testo").innerHTML = copione.scene.map((s, i) => s.battute.some(b => b.testo.trim())
    ? `<div class="p-gobbo-scena">Scena ${i + 1} · ${esc(T[s.tipo].nome)}</div>` + s.battute.filter(b => b.testo.trim()).map(b => `<p>${esc(b.testo)}</p>`).join("") : "").join("");
  $("#p-gobbo-testo").style.fontSize = $("#p-gobbo-corpo").value + "px"; $("#p-gobbo-testo").scrollTop = G.y = 0;
  $("#p-gobbo-via span").textContent = "Parti";
  const passo = adesso => {
    if (velo.classList.contains("nascosto")) return;
    requestAnimationFrame(passo);
    const box = $("#p-gobbo-testo");
    if (G.va) { G.y += +$("#p-gobbo-passo").value * (adesso - G.ultimo) / 1000; box.scrollTop = G.y; if (box.scrollTop + box.clientHeight >= box.scrollHeight - 2) gobboVia(false); }
    else G.y = box.scrollTop;                          // fermo: si scorre a mano, e da lì riparte
    G.ultimo = adesso;
  };
  requestAnimationFrame(passo);
}
function gobboVia(si) { G.va = si; $("#p-gobbo-via span").textContent = si ? "Ferma" : "Parti"; }
$("#p-gobbo").addEventListener("click", () => misura().battute ? gobbo(true) : toast("Lo script è ancora vuoto."));
$("#p-gobbo-chiudi").addEventListener("click", () => gobbo(false));
$("#p-gobbo-via").addEventListener("click", () => gobboVia(!G.va));
$("#p-gobbo-testo").addEventListener("click", () => gobboVia(!G.va));
$("#p-gobbo-corpo").addEventListener("input", e => { $("#p-gobbo-testo").style.fontSize = e.target.value + "px"; });
document.addEventListener("keydown", e => {
  if ($("#p-gobbo-velo").classList.contains("nascosto")) return;
  if (e.key === "Escape") gobbo(false);
  else if (e.key === " ") { e.preventDefault(); gobboVia(!G.va); }
});

// ---------------------------------------------------------------- la guida al disegno («mani e voce»)
// Scena per scena: che cosa fanno le mani, il modello dello schema da copiare, che cosa si sente intanto e per quanto.
const COSA_SCRIVERE = {
  elenco: s => (s.voci || []).filter(Boolean).map((v, k) => `${k + 1}. ${v}`),
  catena: s => (s.voci || []).filter(Boolean).map((v, k) => (k ? "→ " : "") + v),
  confronto: s => [...(s.colonne || []).filter(Boolean).map(v => "In cima: " + v), ...(s.voci || []).filter(Boolean).map((v, k) => (k % 2 ? "a destra: " : "a sinistra: ") + v)],
  matrice: s => [...(s.colonne || []).filter(Boolean).map(v => "Colonna: " + v), ...(s.righe || []).filter(Boolean).map(v => "Riga: " + v), ...(s.voci || []).filter(Boolean).map((v, k) => `Casella ${k + 1}: ${v}`)],
  grafico: s => [s.titolo ? "Titolo: " + s.titolo : "", "Due assi e la linea, come nel modello"].filter(Boolean),
};
function guida(apri) {
  const velo = $("#p-guida-velo");
  if (!velo) return;
  if (velo.parentElement !== document.body) document.body.appendChild(velo);     // figlia della pagina intera: così si stampa da sola
  velo.style.setProperty("--d-colore", `var(--${pr.colore})`); velo.style.setProperty("--d-tenue", `var(--${pr.colore}-tenue)`);
  velo.classList.toggle("nascosto", !apri); document.body.classList.toggle("p-stampa-guida", apri);
  if (!apri) return;
  ferma(); rifaiRegia();
  $("#p-guida-titolo").textContent = pr.titolo || "Reel";
  let scritte = 0;
  const box = $("#p-guida-scene");
  box.innerHTML = copione.scene.map((s, i) => {
    const r = R.scene.find(x => x.id === s.id), sec = r ? r.t1 - r.t0 : 0, righe = (COSA_SCRIVERE[s.tipo] || (() => []))(s);
    scritte += righe.join(" ").split(/\s+/).filter(Boolean).length;
    const voce = s.battute.filter(b => b.testo.trim()).map(b => `<p>${esc(b.testo)}</p>`).join("");
    return `<article class="p-guida-scena" data-scena="${s.id}">
      <header><span class="v-num">${i + 1}</span><b>${esc(T[s.tipo].nome)}</b><span class="d-spazio"></span>
        <span class="muto">${sec ? `la voce dura circa ${virgola(sec, 0)} s` + (sec < 4 && righe.length ? " · poco per scrivere: va bene, il video accelera" : "") : "senza battute"}</span></header>
      <div class="p-guida-griglia">
        <div><div class="p-guida-mano">${s.mano ? esc(s.mano) : `<span class="muto">Manca l'indicazione per le mani: scrivila nella scena, in «Che cosa fanno le mani».</span>`}</div>
          ${righe.length ? `<div class="etichetta">Da scrivere, in quest'ordine</div><ol class="p-guida-voci">${righe.map(x => `<li>${esc(x)}</li>`).join("")}</ol>` : ""}
          ${s.tipo === "apertura" && s.titolo ? `<div class="muto piccolo">Sopra il foglio Postilla mette il cartellino «${esc(s.titolo)}»: non va riscritto a mano.</div>` : ""}
          ${s.tipo === "chiusura" && s.testo ? `<div class="muto piccolo">Sopra il foglio Postilla mette il cartellino «${esc(s.testo)}» con le fonti.</div>` : ""}
          ${voce ? `<div class="etichetta">Intanto si sente</div><div class="p-guida-voce">${voce}</div>` : ""}</div>
        <div class="p-guida-modello">${P.modello ? `<canvas data-modello="${i}"></canvas><span class="muto piccolo">Il modello da copiare</span>` : ""}</div>
      </div></article>`;
  }).join("") + `<div class="v-nota">In tutto sul foglio vanno circa <b>${scritte} parole</b>${scritte > 24 ? ": sono tante per un foglio che si deve leggere su un telefono. Conviene accorciare le voci." : "."} Il video delle mani può durare quanto serve: nel montaggio viene accelerato per finire con la voce.</div>`;
  $$("[data-modello]", box).forEach(cv => { if (!P.modello(cv, copione.scene[+cv.dataset.modello], pr.colore, .42)) cv.parentElement.remove(); });
}
if ($("#p-guida")) {
  $("#p-guida").addEventListener("click", () => misura().battute ? guida(true) : toast("Lo script è ancora vuoto."));
  $("#p-guida-chiudi").addEventListener("click", () => guida(false));
  $("#p-guida-stampa").addEventListener("click", () => window.print());
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("#p-guida-velo").classList.contains("nascosto")) guida(false); });
}

// ---------------------------------------------------------------- il girato
function disegnaGirato() {
  const mac = window.__sulMac !== false;
  $("#p-scegli").classList.toggle("nascosto", !mac);
  $("#p-carica-tasto").classList.toggle("leggero", mac);
  $("#p-carica-dice").textContent = mac ? "Oppure caricali da qui" : MANI ? "Carica voce e video" : "Carica i video";
  $("#p-scegli-nota").textContent = mac ? "Scelti dal Mac restano dove sono: Postilla li legge senza copiarli." : "I video vengono copiati sul Mac dove gira Postilla.";
  if (MANI) return disegnaGiratoMani();
  $("#p-clip").innerHTML = pr.clip.map(c => `<div class="p-clip-riga ${c.c_e ? "" : "manca"}">
    ${c.c_e ? `<img src="/api/presente/${pr.id}/clip/${c.id}/fotogramma?t=${Math.min(1, c.durata / 2).toFixed(2)}&resa=naturale" alt="" loading="lazy">` : ""}
    <div><b>${esc(c.nome)}</b><span class="muto piccolo">${durata(c.durata)} · ${c.larghezza}×${c.altezza} · ${Math.round(c.fps)} fotogrammi al secondo${c.hdr ? " · HDR" : ""} · ${
      c.c_e ? (c.analizzata ? `ascoltato, ${c.parole} parole` : "da ascoltare") : "non lo trovo più: è stato spostato o cancellato"}</span></div>
    <button type="button" class="v-b" data-togli="${c.id}" title="Togli questo video dal reel (il file resta dov'è)" aria-label="Togli il video">✕</button></div>`).join("");
  statoVoce();
}
function statoVoce() {
  const v = pr.voce, scelta = `<select id="p-voce-modello" aria-label="Riconoscimento della voce">${v.modelli.map(m => `<option value="${m.id}" ${m.id === v.modello ? "selected" : ""}>${esc(m.etichetta)} · ${virgola(m.peso)} GB${m.scaricato ? "" : ", da scaricare"}</option>`).join("")}</select>`;
  $("#p-voce").innerHTML = !v.installato ? "Su questo computer manca il riconoscimento della voce: arriva con l'aggiornamento di Postilla, che poi va chiusa e riaperta."
    : `Riconoscimento della voce: ${scelta} ${v.scaricato ? "Lavora tutto sul Mac: audio e video non escono da qui." : `La prima volta va scaricato (${virgola(v.peso)} GB, una volta sola): serve la rete e qualche minuto. Poi lavora tutto sul Mac, senza mandare fuori né audio né video.`}`;
  const mani = pr.clip.filter(c => c.ruolo !== "voce" && c.c_e), voci = pr.clip.filter(c => c.ruolo === "voce" && c.c_e);
  const manca = !MANI ? "" : !mani.length ? (voci.length ? "" : "Prima indica la registrazione della voce.")
    : !voci.length && !mani.some(c => c.audio) ? "Manca la voce: aggiungi la registrazione audio." : "";
  const pronto = pr.clip.some(c => c.c_e) && D.ffmpeg && v.installato && misura().battute > 0 && !manca;
  $("#p-monta").disabled = !pronto;
  $("#p-monta-dice").textContent = pr.montaggio.base ? "Ascolta e rimonta" : "Monta il video";
  $("#p-monta-nota").textContent = !D.ffmpeg ? "Su questo computer manca ffmpeg, il programma che monta il video: arriva con l'aggiornamento di Postilla." : !pr.clip.length ? (MANI ? "Prima indica la registrazione della voce." : "Prima indica i video.")
    : manca || (MANI && voci.length && !mani.length ? "Basta la voce: il foglio e la mano che scrive li disegna Postilla. Con un tuo video delle mani uso quello."
      : MANI && !voci.length ? "Senza una registrazione a parte prendo la voce dal video: va bene se parli mentre scrivi." : "");
}
// «Mani e voce»: sopra la voce, sotto i video delle mani; di ognuno si dice da dove a dove usarlo e per quali scene
function disegnaGiratoMani() {
  const voci = pr.clip.filter(c => c.ruolo === "voce"), mani = pr.clip.filter(c => c.ruolo !== "voce");
  const conVoce = copione.scene.map((s, i) => ({ s, i })).filter(x => x.s.battute.some(b => b.testo.trim()));
  const tratti = (pianoOra && pianoOra.mani) || [];
  const scelta = (c, k) => `<select data-mani-scena="${k}" aria-label="${k ? "Fino alla scena" : "Dalla scena"}"><option value="">${k ? "…" : "da sé"}</option>${conVoce.map(x =>
    `<option value="${x.s.id}" ${(c.scene || [])[k] === x.s.id ? "selected" : ""}>${x.i + 1} · ${esc(T[x.s.tipo].nome)}</option>`).join("")}</select>`;
  const togli = c => `<button type="button" class="v-b" data-togli="${c.id}" title="Togli questo file dal reel (resta dov'è)" aria-label="Togli il file">✕</button>`;
  $("#p-clip").innerHTML = `<div class="p-gruppo">La voce</div>` + (voci.map(c => `<div class="p-clip-riga p-clip-voce ${c.c_e ? "" : "manca"}">
      <span class="p-onda" aria-hidden="true">♪</span><div><b>${esc(c.nome)}</b><span class="muto piccolo">${durata(c.durata)} · ${
      c.c_e ? (c.analizzata ? `ascoltata, ${c.parole} parole` : "da ascoltare") : "non la trovo più: è stata spostata o cancellata"}</span></div>${togli(c)}</div>`).join("")
      || `<div class="muto piccolo p-clip-niente">${mani.some(c => c.audio) ? "Nessuna registrazione a parte: prendo la voce dai video qui sotto." : "Ancora nessuna registrazione: wav, m4a o mp3 dal tuo registratore."}</div>`)
    + `<div class="p-gruppo">Le mani</div>` + (mani.map(c => {
      const usi = tratti.filter(g => g.clip === c.id), fine = c.a > (c.da || 0) ? c.a : c.durata;
      const dice = !pr.voce_a_parte ? (c.analizzata ? `ascoltato, ${c.parole} parole` : c.audio ? "da ascoltare" : "senza audio")
        : usi.length ? usi.map(g => `scene ${g.scene.map(id => copione.scene.findIndex(x => x.id === id) + 1).join(", ")}: ${g.passo > 1.05 ? "scorre " + virgola(g.passo) + " volte più veloce" : "al naturale"}${g.fermo > .3 ? `, poi fermo ${virgola(g.fermo)} s` : ""}`).join(" · ")
        : pianoOra && pianoOra.battute && pianoOra.battute.length ? "non usato: tutte le scene hanno già il loro video" : "";
      return `<div class="p-clip-riga p-clip-mani ${c.c_e ? "" : "manca"}" data-clip="${c.id}">
      ${c.c_e ? `<img src="/api/presente/${pr.id}/clip/${c.id}/fotogramma?t=${Math.max(0, Math.min(fine - .3, c.durata - .3)).toFixed(2)}&resa=naturale" alt="" loading="lazy">` : ""}
      <div><b>${esc(c.nome)}</b><span class="muto piccolo">${durata(c.durata)} · ${c.larghezza}×${c.altezza}${c.hdr ? " · HDR" : ""}${c.c_e ? "" : " · non lo trovo più: è stato spostato o cancellato"}</span>
        ${pr.voce_a_parte ? `<div class="p-mani-riga"><label>Per le scene ${scelta(c, 0)}</label><label>fino a ${scelta(c, 1)}</label>
          <label title="Da che secondo del video cominciare (per togliere la mano che entra)">Parte da <input type="number" data-mani-t="da" min="0" max="${c.durata.toFixed(1)}" step="0.5" value="${c.da || 0}"> s</label>
          <label title="A che secondo del video fermarsi (per togliere la mano che esce)">finisce a <input type="number" data-mani-t="a" min="0" max="${c.durata.toFixed(1)}" step="0.5" value="${(c.a > (c.da || 0) ? c.a : c.durata).toFixed(1)}"> s</label></div>` : ""}
        ${dice ? `<span class="muto piccolo p-mani-uso">${esc(dice)}</span>` : ""}</div>${togli(c)}</div>`; }).join("")
      || `<div class="muto piccolo p-clip-niente">Nessun video: il foglio e la mano che scrive li disegna Postilla. Se preferisci le tue mani, aggiungi qui il foglio ripreso dall'alto, meglio un video per scena.</div>`);
  statoVoce();
}
$("#p-clip").addEventListener("change", async e => {
  const riga = e.target.closest("[data-clip]");
  if (!MANI || !riga) return;
  const sc = $$("[data-mani-scena]", riga).map(x => x.value), tt = Object.fromEntries($$("[data-mani-t]", riga).map(x => [x.dataset.maniT, +x.value]));
  if (sc[0] && !sc[1]) sc[1] = sc[0];
  daSalvare({ mani_video: { [riga.dataset.clip]: { ...tt, scene: sc[0] ? sc : null } } });
  await salvaOra();
  try { if (pr.clip.some(c => c.analizzata)) await caricaPiano(); } catch (err) { toast(err.message, 5000); }
  disegnaGirato();
});
async function conClip(f, attesa) {
  if (attesa) $("#p-scegli-nota").textContent = attesa;
  try { accogli(await f()); } catch (e) { toast(e.message, 7000); }
  disegnaGirato();
}
$("#p-scegli").addEventListener("click", () => conClip(() => api(`/api/presente/${pr.id}/clip/scegli`, {}), MANI ? "Si è aperta la finestra del Mac: scegli la registrazione della voce e i video delle mani…" : "Si è aperta la finestra del Mac per scegliere i video…"));
$("#p-clip").addEventListener("click", e => { const b = e.target.closest("[data-togli]"); if (b) conClip(() => api(`/api/presente/${pr.id}/clip/${b.dataset.togli}/togli`, {})); });
function carica(file, quanti, k) {       // un video dal browser: va su a pezzi, con l'avanzamento
  return new Promise((ok, ko) => {
    const x = new XMLHttpRequest();
    x.open("PUT", `/api/presente/${pr.id}/clip/carica?nome=${encodeURIComponent(file.name)}`);
    x.upload.onprogress = e => barra($("#p-carica-av"), (k + (e.lengthComputable ? e.loaded / e.total : 0)) / quanti, `Carico «${file.name}»…`);
    x.onload = () => { let r = null; try { r = JSON.parse(x.responseText); } catch (e) { /* risposta non leggibile */ } x.status < 300 && r ? ok(r) : ko(new Error((r && r.errore) || "Il caricamento non è riuscito")); };
    x.onerror = () => ko(new Error("Il caricamento si è interrotto: riprova."));
    x.send(file);
  });
}
async function caricaTutti(files) {
  files = [...files].filter(f => /^video\//.test(f.type) || /\.(mov|mp4|m4v|mkv|webm|avi)$/i.test(f.name)
    || (MANI && (/^audio\//.test(f.type) || /\.(wav|m4a|mp3|aac|flac|aiff?|caf|ogg|opus)$/i.test(f.name))));
  if (!files.length) return toast(MANI ? "Qui vanno la registrazione della voce (wav, m4a, mp3) e i video delle mani (mp4, mov)." : "Qui vanno i video: mp4, mov, m4v, mkv.");
  for (let k = 0; k < files.length; k++) {
    try { accogli(await carica(files[k], files.length, k)); } catch (e) { toast(e.message, 7000); break; }
    disegnaGirato();
  }
  $("#p-carica-av").classList.add("nascosto");
}
$("#p-carica").addEventListener("change", e => { caricaTutti(e.target.files); e.target.value = ""; });
const zona = $(".p-girato");
["dragenter", "dragover"].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.add("sopra"); }));
["dragleave", "drop"].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.remove("sopra"); }));
zona.addEventListener("drop", e => caricaTutti(e.dataTransfer.files));
$("#p-voce").addEventListener("change", async e => {
  if (e.target.id !== "p-voce-modello") return;
  try { pr.voce = await api("/api/presente/voce", { modello: e.target.value }); } catch (err) { toast(err.message, 5000); }
  disegnaGirato();
});
$("#p-monta").addEventListener("click", async () => {
  const b = $("#p-monta"), esito = $("#p-esito-girato");
  b.disabled = true; esito.classList.add("nascosto"); esito.classList.remove("non-riuscito"); ferma();
  try {
    await salvaOra();
    const r = await api(`/api/presente/${pr.id}/prepara`, {});
    const fatto = await seguiLavoro(r.lavoro, $("#p-monta-av"), { suggerimento: MANI ? "Postilla ascolta la voce, ritrova le battute dello script e ci stende sotto i video delle mani. Il tempo dipende da quanto sono lunghi: si può restare qui o fare altro."
      : "Postilla ascolta la voce, ritrova le battute dello script e monta. Il tempo dipende da quanto è lungo il girato: si può restare qui o fare altro." });
    esito.innerHTML = `<b>Ritrovate ${fatto.trovate} battute su ${fatto.battute}.</b>` + (fatto.mancanti.length
      ? ` Queste non le ho sentite:<ul>${fatto.mancanti.map(x => `<li>${esc(x)}</li>`).join("")}</ul>Si possono registrare da sole e aggiungere ${MANI ? "la registrazione" : "il video"}: il resto resta com'è.` : " Il video è montato.")
      + (fatto.trovate ? "" : " Controlla che i video siano quelli giusti e che si senta la voce.");
    esito.classList.remove("nascosto");
    await caricaPiano();
    if (pr.montaggio.base) mostraVista("montaggio");
  } catch (e) {   // resta scritto: un lavoro lungo può finire male quando nessuno sta guardando
    toast(e.message, 9000);
    esito.innerHTML = `<b>Il montaggio non è riuscito.</b> ${esc(e.message)}`;
    esito.classList.add("non-riuscito"); esito.classList.remove("nascosto");
    await ricarica().catch(() => {});
  }
  disegnaGirato();
});

// ---------------------------------------------------------------- il montaggio
async function caricaPiano() {
  const r = await api(`/api/presente/${pr.id}/piano`, undefined, "GET");
  pianoOra = r; accogli(r.pr);
  const base = pr.montaggio.base;
  if (base) {
    // il video montato va con i tempi delle sue parole: se i tagli sono cambiati dopo, valgono quelli di allora
    pianoVideo = r.da_rimontare ? { battute: base.battute || [], durata: base.durata, fotogrammi: base.fotogrammi, veloci: base.veloci || [] }
      : { battute: r.battute, durata: r.durata, fotogrammi: r.fotogrammi, veloci: r.veloci || [] };
    const src = `/api/presente/${pr.id}/montato.mp4?v=${base.impronta}`;
    if (video.dataset.src !== src) { video.dataset.src = src; video.src = src; video.load(); }
  } else pianoVideo = null;
  disegnaMontaggio(); rifaiRegia();
}
const segno = v => (v > 0 ? "+" : "") + virgola(v || 0) + " s";
const pari = s => String(s || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
function disegnaMontaggio() {
  const base = pr.montaggio.base, st = pr.montaggio.battute || {};
  $("#p-senza-montato").classList.toggle("nascosto", !!base);
  $("#p-pannelli").classList.toggle("nascosto", !base);
  $$(".p-pannello").forEach(x => x.classList.toggle("nascosto", !base || x.dataset.pannello !== pannello));
  $$("#p-pannelli button").forEach(b => b.classList.toggle("acceso", b.dataset.pannello === pannello));
  const rimonta = !!(pianoOra && pianoOra.da_rimontare && base);
  $("#p-rimonta").classList.toggle("nascosto", !rimonta);
  if (!base) return;
  // i tagli
  if (MANI) {
    const m = pr.mani || {};
    $("#p-mani-pause").classList.toggle("nascosto", pr.voce_a_parte);
    $("#p-pause").value = m.pause || "veloci"; $("#p-passo").value = m.passo || 3; $("#p-passo-dice").textContent = "× " + virgola(m.passo || 3);
    $("#p-passo").closest("label").classList.toggle("nascosto", m.pause === "tagliate");
    const fatto = $("#p-mani-fatto"), tratti = (pianoOra || {}).mani || [];
    fatto.classList.toggle("nascosto", !pr.voce_a_parte);
    fatto.textContent = pr.animata ? "Qui si taglia la voce. Il foglio e la mano che scrive li disegna Postilla, sui tempi delle parole: per cambiare che cosa scrive si cambiano titolo, parola chiave e voci delle scene, e si rimonta."
      : pr.voce_a_parte ? "Qui si taglia la voce. Le mani seguono: " + (tratti.map(g => `scene ${g.scene.map(id => copione.scene.findIndex(x => x.id === id) + 1).join(", ")} ${g.passo > 1.05 ? "× " + virgola(g.passo) : "al naturale"}`).join(" · ") || "nessun video") + ". Quale video va con quali scene si sceglie in «2 · Girato»." : "";
    if ($("#p-segno-veloce")) $("#p-segno-veloce").checked = m.segno !== false;
    if ($("#p-intera")) { $("#p-intera").checked = !!m.intera; $("#p-intera").closest("label").classList.toggle("nascosto", !!pr.animata); }
  }
  const nel = Object.fromEntries(((pianoOra || {}).battute || []).map(b => [b.id, b])), nomi = Object.fromEntries(pr.clip.map(c => [c.id, c.nome]));
  let h = "", n = 0;
  copione.scene.forEach((s, i) => {
    if (!s.battute.length) return;
    h += `<div class="p-gruppo">Scena ${i + 1} · ${esc(T[s.tipo].nome)}</div>`;
    for (const b of s.battute) {
      n++;
      const x = st[b.id] || {}, prese = x.prese || [];
      if (!prese.length) { h += `<div class="p-taglio manca" data-b="${b.id}"><span class="v-num">${n}</span><div><div>${esc(b.testo)}</div><div class="p-scritto">Non l'ho ritrovata nel girato. Si può registrare da sola e aggiungere il video in «2 · Girato».</div></div></div>`; continue; }
      const k = Math.max(0, Math.min(prese.length - 1, x.scelta ?? 0)), p = prese[k], spenta = x.attiva === false, sentito = p.parole.map(q => q.w).join(" ");
      h += `<div class="p-taglio ${spenta ? "spento" : ""}" data-b="${b.id}">
        <button type="button" class="btn piccolo v-play" data-senti title="Guarda questa battuta nell'anteprima" aria-label="Guarda questa battuta" ${nel[b.id] ? "" : "disabled"}>${ICO.play}</button>
        <div><textarea class="p-detto" data-detto rows="1" maxlength="640" title="Il testo dei sottotitoli di questa battuta: si corregge qui" aria-label="Sottotitoli della battuta ${n}">${esc(x.detto || sentito)}</textarea>
          ${pari(x.detto || sentito) !== pari(b.testo) ? `<div class="p-scritto">Nello script: ${esc(b.testo)}</div>` : ""}
          <div class="p-taglio-riga">
            ${prese.length > 1 ? `<button type="button" class="v-b" data-presa="-1" title="La ripresa di prima" ${k ? "" : "disabled"}>◂</button><span>ripresa ${k + 1} di ${prese.length}</span><button type="button" class="v-b" data-presa="1" title="La ripresa dopo" ${k < prese.length - 1 ? "" : "disabled"}>▸</button><span class="p-sep"></span>` : ""}
            <span title="Quanto tenere prima della prima parola">prima</span><button type="button" class="v-b" data-ritocco="inizio:-0.1" aria-label="Stringi l'inizio">−</button><output>${segno(x.inizio)}</output><button type="button" class="v-b" data-ritocco="inizio:0.1" aria-label="Allarga l'inizio">+</button>
            <span class="p-sep"></span><span title="Quanto tenere dopo l'ultima parola">dopo</span><button type="button" class="v-b" data-ritocco="fine:-0.1" aria-label="Stringi la fine">−</button><output>${segno(x.fine)}</output><button type="button" class="v-b" data-ritocco="fine:0.1" aria-label="Allarga la fine">+</button>
            <span class="p-sep"></span><label class="spunta"><input type="checkbox" data-attiva ${spenta ? "" : "checked"}><span>nel video</span></label>
            <span class="d-spazio"></span><span class="muto">${esc(nomi[p.clip] || "")}${p.completa ? "" : " · detta a metà"}</span>
          </div></div></div>`;
    }
  });
  $("#p-tagli").innerHTML = h; $$(".p-detto").forEach(cresce);
  const avanzi = pr.montaggio.avanzi || [];
  $("#p-avanzi").classList.toggle("nascosto", !avanzi.length);
  $("#p-avanzi-elenco").innerHTML = avanzi.map(a => `<div class="p-avanzo"><span class="muto">${esc(nomi[a.clip] || "")} · ${minuti(a.t0)}</span> ${esc(a.testo)}</div>`).join("");
  // le grafiche
  $$("#p-colori button").forEach(b => b.classList.toggle("acceso", b.dataset.colore === pr.colore));
  $("#p-sottotitoli").checked = pr.sottotitoli !== false; $("#p-fuoco").value = pr.fuoco ?? .45; $("#p-alto").value = pr.alto || 0;
  // il colore
  // i pezzi che si vedono: quelli del girato, o in «mani e voce» con la voce a parte i tratti dei video delle mani
  const visti = pr.voce_a_parte ? ((pianoOra || {}).mani || []) : ((pianoOra || {}).unita || []);
  const a = pr.aspetto, u = visti[visti.length > 1 ? 1 : 0], c = u ? u.clip : (pr.clip.find(x => x.ruolo !== "voce") || {}).id, t = u ? (pr.voce_a_parte ? Math.max(u.t0, u.t1 - .5) : u.t0 + Math.min(1.5, (u.t1 - u.t0) / 2)) : 1;
  const chiave = [c, t.toFixed(2), a.forza, a.ev, a.calore].join("|"), rese = $("#p-rese");
  if (rese.dataset.chiave !== chiave && c) {
    rese.dataset.chiave = chiave;
    rese.innerHTML = D.ordine.rese.map(k => [k, D.rese[k]]).map(([k, nome]) => `<button type="button" data-resa="${k}"><img src="/api/presente/${pr.id}/clip/${c}/fotogramma?t=${t.toFixed(2)}&resa=${k}&forza=${a.forza}&ev=${a.ev}&calore=${a.calore}" alt="" loading="lazy">${esc(nome)}</button>`).join("");
  }
  $$("#p-rese button").forEach(b => b.classList.toggle("acceso", b.dataset.resa === a.resa));
  $("#p-forza").value = a.forza; $("#p-ev").value = a.ev; $("#p-calore").value = a.calore; $("#p-uniforma").checked = a.uniforma !== false;
  // l'inquadratura, video per video (solo quelli che sono nel montaggio)
  const usati = [...new Set(visti.map(x => x.clip))], inq = $("#p-inquadrature");
  if (inq.dataset.clip !== usati.join()) {
    inq.dataset.clip = usati.join();
    inq.innerHTML = usati.map(cid => { const q = pr.clip.find(x => x.id === cid) || {}, i = q.inquadratura || { x: .5, y: .5, zoom: 1 }, un = visti.find(x => x.clip === cid);
      return `<div class="p-inq" data-inq="${cid}" data-t="${(pr.voce_a_parte ? Math.max(un.t0, un.t1 - .5) : un.t0 + Math.min(1.5, (un.t1 - un.t0) / 2)).toFixed(2)}"><img alt="" loading="lazy"><div><b>${esc(q.nome || "")}</b>
        <label>Ingrandisci <input type="range" data-k="zoom" min="1" max="2" step="0.02" value="${i.zoom}"></label>
        <label>Sposta ↔ <input type="range" data-k="x" min="0" max="1" step="0.01" value="${i.x}"></label>
        <label>Sposta ↕ <input type="range" data-k="y" min="0" max="1" step="0.01" value="${i.y}"></label></div></div>`; }).join("");
    $$(".p-inq").forEach(provino);
  }
  // l'esportazione
  if (document.activeElement !== $("#p-didascalia")) $("#p-didascalia").value = pr.didascalia || "";
  disegnaEsporta();
}
const copertinaT = () => pr.copertina ?? Math.min(1.3, Math.max(0, (pianoVideo ? pianoVideo.durata : 0) - .2));
function disegnaEsporta() {
  const rimonta = !!(pianoOra && pianoOra.da_rimontare), v = pr.video;
  $("#p-copertina-dice").textContent = `al secondo ${virgola(copertinaT())}${pr.copertina == null ? " (automatica: il titolo già scritto)" : ""}`;
  $("#p-copertina-auto").classList.toggle("nascosto", pr.copertina == null);
  $("#p-esporta").disabled = E.inCorso || rimonta || !pianoVideo || !D.ffmpeg;
  $("#p-esporta-nota").textContent = rimonta ? "Prima va rimontato: tagli o colore sono cambiati." : E.inCorso ? "" : "Niente va su Instagram da solo: il video resta sul Mac, pronto da pubblicare.";
  const box = $("#p-finito");
  box.classList.toggle("nascosto", !v);
  if (v && box.dataset.fatto !== v.quando + v.vecchio) {
    box.dataset.fatto = v.quando + v.vecchio;
    box.innerHTML = `<div><b>Reel pronto</b> · ${durata(v.durata)} · ${virgola((v.peso || 0) / 1e6)} MB${v.vecchio ? ` · <span class="v-avviso">è di un montaggio precedente: va esportato di nuovo</span>` : ""}</div>
      <div class="v-guarda"><video controls playsinline preload="metadata" poster="/api/presente/${pr.id}/reel-copertina.jpg?v=${encodeURIComponent(v.quando)}" src="/api/presente/${pr.id}/reel.mp4?v=${encodeURIComponent(v.quando)}"></video></div>
      <div class="muto piccolo">Nella cartella «${esc(v.cartella)}», con la copertina e la didascalia da incollare.</div>
      <div class="k-tasti">${window.__sulMac !== false ? `<button type="button" class="btn piccolo" data-apri>Mostra nel Finder</button>` : ""}
        <a class="btn piccolo" href="/api/presente/${pr.id}/reel.mp4?scarica=1" download>Scarica il video</a>
        <button type="button" class="btn piccolo leggero" data-copia-didascalia>Copia la didascalia</button></div>`;
  }
}
$("#p-pannelli").addEventListener("click", e => { const b = e.target.closest("[data-pannello]"); if (b) { pannello = b.dataset.pannello; disegnaMontaggio(); } });
async function taglio(bid, dati) {      // una scelta sul montaggio: si salva, e il piano dice se c'è da rimontare
  daSalvare({ battute: { [bid]: dati } });
  await salvaOra();
  try { await caricaPiano(); } catch (e) { toast(e.message, 5000); }
}
$("#p-tagli").addEventListener("click", e => {
  const riga = e.target.closest(".p-taglio"), b = e.target.closest("button");
  if (!riga || !b) return;
  const bid = riga.dataset.b, x = (pr.montaggio.battute || {})[bid] || {};
  if (b.dataset.senti !== undefined) {
    const q = (pianoVideo ? pianoVideo.battute : []).find(y => y.id === bid);
    if (!q) return toast("Questa battuta non è nel video montato: va rimontato.");
    ferma(); vai(q.o0 + .01); parti(); O.fermaA = q.o1;
  } else if (b.dataset.presa) taglio(bid, { scelta: Math.max(0, Math.min((x.prese || []).length - 1, (x.scelta ?? 0) + +b.dataset.presa)), detto: "" });
  else if (b.dataset.ritocco) { const [k, passo] = b.dataset.ritocco.split(":"); taglio(bid, { [k]: +((+x[k] || 0) + +passo).toFixed(2) }); }
});
$("#p-tagli").addEventListener("change", e => {
  const riga = e.target.closest(".p-taglio");
  if (!riga) return;
  if (e.target.dataset.attiva !== undefined) taglio(riga.dataset.b, { attiva: e.target.checked });
  else if (e.target.dataset.detto !== undefined) taglio(riga.dataset.b, { detto: e.target.value.trim() });
});
$("#p-tagli").addEventListener("input", e => { if (e.target.dataset.detto !== undefined) cresce(e.target); });
async function rimonta() {
  const b = $("#p-rimonta-ora");
  b.disabled = true; ferma();
  try {
    await salvaOra();
    const r = await api(`/api/presente/${pr.id}/monta`, {});
    await seguiLavoro(r.lavoro, $("#p-rimonta-av"), { suggerimento: "Si rifanno solo i pezzi cambiati: di solito è questione di poco." });
    await caricaPiano(); toast("Rimontato");
  } catch (e) { toast(e.message, 9000); }
  b.disabled = false;
}
$("#p-rimonta-ora").addEventListener("click", rimonta);
// le grafiche: si vedono subito, senza rimontare
$("#p-colori").addEventListener("click", e => { const b = e.target.closest("[data-colore]"); if (!b) return; pr.colore = b.dataset.colore; daSalvare({ colore: pr.colore }); intestazione(); rifaiRegia(); disegnaMontaggio(); });
$("#p-sottotitoli").addEventListener("change", e => { pr.sottotitoli = e.target.checked; daSalvare({ sottotitoli: pr.sottotitoli }); rifaiRegia(); });
$("#p-fuoco").addEventListener("input", e => {
  pr.fuoco = +e.target.value; daSalvare({ fuoco: pr.fuoco }); rifaiRegia();
  const s = R.scene.find(x => x.pagina); if (s && !(O.t > s.t0 + .6 && O.t < s.t1)) { ferma(); vai(Math.min(s.t1 - .05, s.t0 + 1)); }      // per vederlo, si va su una scena con il riquadro
});
$("#p-alto").addEventListener("input", e => {
  pr.alto = +e.target.value; daSalvare({ alto: pr.alto }); rifaiRegia();
  const conCartellino = x => !x.pagina && (x.tipo !== "volto" || x.scritta);
  const ora = P.scenaA(R, O.t), s = ora && conCartellino(ora) ? ora : R.scene.find(conCartellino);
  if (s && s !== ora) { ferma(); vai(Math.min(s.t1 - .05, (s.tScritta ?? s.t0) + 1.2)); }                                          // per vederlo, si va dove c'è un cartellino
});
// «mani e voce»: pause, velocità, inquadratura intera cambiano il montato; il segno «veloce» solo le grafiche
async function scelteMani(dati, rimonta = true) {
  pr.mani = { ...(pr.mani || {}), ...dati }; daSalvare({ mani: dati });
  if (!rimonta) { rifaiRegia(); return; }
  await salvaOra();
  try { await caricaPiano(); } catch (e) { toast(e.message, 5000); }
}
if (MANI) {
  $("#p-pause").addEventListener("change", e => scelteMani({ pause: e.target.value }));
  $("#p-passo").addEventListener("input", e => { $("#p-passo-dice").textContent = "× " + virgola(+e.target.value); });
  $("#p-passo").addEventListener("change", e => scelteMani({ passo: +e.target.value }));
  $("#p-segno-veloce").addEventListener("change", e => scelteMani({ segno: e.target.checked }, false));
  $("#p-intera").addEventListener("change", e => { $("#p-inquadrature").dataset.clip = ""; scelteMani({ intera: e.target.checked }); });
}
// il colore: cambia i fotogrammi, quindi poi si rimonta
async function aspetto(dati) {
  pr.aspetto = { ...pr.aspetto, ...dati }; daSalvare({ aspetto: dati });
  await salvaOra();
  try { await caricaPiano(); } catch (e) { toast(e.message, 5000); }
}
function provino(riga) {              // il fotogramma con l'inquadratura che dicono i cursori
  const v = Object.fromEntries($$("input", riga).map(i => [i.dataset.k, +i.value]));
  $("img", riga).src = `/api/presente/${pr.id}/clip/${riga.dataset.inq}/fotogramma?t=${riga.dataset.t}&ix=${v.x}&iy=${v.y}&iz=${v.zoom}`;
  return v;
}
$("#p-inquadrature").addEventListener("change", async e => {
  const riga = e.target.closest(".p-inq");
  if (!riga) return;
  daSalvare({ inquadrature: { [riga.dataset.inq]: provino(riga) } });
  await salvaOra();
  try { await caricaPiano(); } catch (err) { toast(err.message, 5000); }
});
$("#p-rese").addEventListener("click", e => { const b = e.target.closest("[data-resa]"); if (b) aspetto({ resa: b.dataset.resa }); });
for (const k of ["forza", "ev", "calore"]) $("#p-" + k).addEventListener("change", e => aspetto({ [k]: +e.target.value }));
$("#p-uniforma").addEventListener("change", e => aspetto({ uniforma: e.target.checked }));

// ---------------------------------------------------------------- l'esportazione
const E = { inCorso: false, ferma: false };
$("#p-didascalia").addEventListener("input", e => { pr.didascalia = e.target.value; daSalvare({ didascalia: e.target.value }); });
$("#p-copertina").addEventListener("click", () => { pr.copertina = +O.t.toFixed(2); daSalvare({ copertina: pr.copertina }); disegnaEsporta(); });
$("#p-copertina-auto").addEventListener("click", () => { pr.copertina = null; daSalvare({ copertina: null }); disegnaEsporta(); });
$("#p-copertina-vai").addEventListener("click", () => { ferma(); vai(copertinaT()); });
$("#p-finito").addEventListener("click", async e => {
  if (e.target.closest("[data-apri]")) { try { await api(`/api/presente/${pr.id}/apri`, {}); } catch (err) { toast(err.message, 5000); } }
  else if (e.target.closest("[data-copia-didascalia]")) copia(pr.didascalia || "");
});
$("#p-esporta-ferma").addEventListener("click", () => { E.ferma = true; });
$("#p-esporta").addEventListener("click", async () => {
  if (E.inCorso || !pianoVideo) return;
  const av = $("#p-esporta-av");
  E.inCorso = true; E.ferma = false; ferma(); disegnaEsporta(); $("#p-esporta-ferma").classList.remove("nascosto");
  let eid = null;
  try {
    await salvaOra(); await P.pronto;
    const Rv = P.regia(perRegia(), pianoVideo, { profilo: D.profilo });
    const n = Rv.fotogrammi;
    eid = (await api(`/api/presente/${pr.id}/video/inizia`, { geometria: P.chiavi(Rv), fotogrammi: n })).id;
    // le grafiche, un fotogramma alla volta: quelli uguali al precedente non si ridisegnano, si ripetono
    const foglio = document.createElement("canvas");
    let lotto = [], ripeti = [], peso = 0, ultima = null, ultimo = null;
    const manda = async () => {
      if (!lotto.length) return;
      const fd = new FormData();
      lotto.forEach(b => fd.append("f", b, "f.png")); fd.append("ripeti", JSON.stringify(ripeti));
      lotto = []; ripeti = []; peso = 0;
      await api(`/api/presente/video/${eid}/fotogrammi`, fd);
    };
    for (let i = 0; i < n; i++) {
      if (E.ferma) throw new Error("Esportazione fermata.");
      const firma = P.fotogramma(foglio, Rv, i / FPS);
      if (firma !== ultima || !ultimo) { ultimo = await new Promise(ok => foglio.toBlob(ok, "image/png")); ultima = firma; lotto.push(ultimo); ripeti.push(1); peso += ultimo.size; }
      else if (ripeti.length) ripeti[ripeti.length - 1]++;
      else { lotto.push(ultimo); ripeti.push(1); peso += ultimo.size; }
      if (lotto.length >= 20 || peso > 6e6 || ripeti[ripeti.length - 1] >= 240) await manda();
      if (i % 15 === 0) { barra(av, .9 * i / n, `Disegno le grafiche: ${minuti(i / FPS)} di ${minuti(n / FPS)}…`); await new Promise(ok => setTimeout(ok)); }
    }
    await manda();
    const r = await api(`/api/presente/video/${eid}/chiudi`, { copertina: copertinaT() });
    eid = null; av.innerHTML = "";
    await seguiLavoro(r.lavoro, av, { suggerimento: "ffmpeg unisce video e grafiche." });
    await ricarica(); toast("Reel pronto");
  } catch (e) {
    if (eid) api(`/api/presente/video/${eid}/annulla`, {}).catch(() => {});
    av.classList.add("nascosto"); av.innerHTML = ""; toast(e.message, 9000);
  }
  E.inCorso = false; $("#p-esporta-ferma").classList.add("nascosto"); disegnaEsporta();
});

// ---------------------------------------------------------------- le tre viste
function mostraVista(v) {
  vista = v; ferma();
  $$(".p-vista").forEach(x => x.classList.toggle("nascosto", x.dataset.vista !== v));
  $$(".k-viste [data-vista]").forEach(b => { const si = b.dataset.vista === v; b.classList.toggle("acceso", si); b.setAttribute("aria-selected", si); });
  const finto = !vero();
  $("#p-in-vista").classList.toggle("nascosto", !finto); $("#p-in-vista").textContent = "Anteprima delle grafiche";
  $("#p-sotto-telefono").textContent = finto ? (MANI ? "I tempi qui sono stimati dallo script, e al posto del video c'è un foglio finto: il video vero arriva dopo il montaggio. Si vedono i cartellini e i sottotitoli che Postilla mette sopra."
      : "I tempi qui sono stimati dallo script, e al posto del video c'è una sagoma: il video vero arriva dopo il montaggio.")
    : "Il video montato con le grafiche sopra, com'è adesso. Quello che si vede qui è quello che esce.";
  if (v === "girato") disegnaGirato();
  if (v === "montaggio") disegnaMontaggio();
  rifaiRegia(); vai(v === "montaggio" ? O.t : 0);
  history.replaceState(null, "", "#" + v);
}
$$(".k-viste [data-vista]").forEach(b => b.addEventListener("click", () => mostraVista(b.dataset.vista)));

// ---------------------------------------------------------------- si parte
(async () => {
  await P.pronto;
  requestAnimationFrame(giro);
  disegnaScene(); tasto();
  if (pr.clip.length) { try { await caricaPiano(); } catch (e) { toast(e.message, 5000); } }
  const chiesta = location.hash.slice(1);
  mostraVista(["script", "girato", "montaggio"].includes(chiesta) ? chiesta : { script: "script", girato: "girato", montato: "montaggio", pronto: "montaggio" }[pr.tempo] || "script");
  if (pr.tempo === "pronto" && vista === "montaggio") { pannello = "esporta"; disegnaMontaggio(); }
})();
}
})();
