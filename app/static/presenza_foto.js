// Divulgazione · Con te presente: il post singolo e il carosello con le foto (pagina divulgazione_presente_foto.html).
// Il post è un post di Postilla come gli altri: qui si decide quali immagini diventano foto, quali foto, come sono
// inquadrate e impaginate, e con che resa. Le slide le disegna carosello.js, lo stesso codice che poi fa le immagini
// da pubblicare: quello che si vede nella pagina è quello che esce.
(() => {
const C = window.Carosello, D = window.DIVULGA;
const $ = (s, dove = document) => dove.querySelector(s), $$ = (s, dove = document) => [...dove.querySelectorAll(s)];
const virgola = (n, d = 1) => Number(n).toFixed(d).replace(".", ",");
const tra = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
let S = D.foto, P = D.post;
let sel = 0, ultima = null, timer = null, timerTesti = null, daSalvare = false, occupato = false, scrivoIo = false;
const base = `/api/fotopost/${D.sid}/${P.id}`, singolo = S.tipo === "singolo", mac = window.__sulMac !== false;
const tela = $("#f-tela");

const voci = () => C.elencoSlide(P);
const posti = () => { P.foto = P.foto || {}; P.foto.posti = P.foto.posti || {}; return P.foto.posti; };
const validi = () => voci().map(v => C.chiaveFoto(v)).filter(Boolean);
function nomePosto(k, corto = false) {
  if (k === "copertina") return singolo ? "L'immagine" : "Copertina";
  const i = (P.slide || []).findIndex(s => s.id === k);
  if (i < 0) return "";
  const t = (P.slide[i].titolo || "").trim();
  return `Scheda ${i + 1}` + (t && !corto ? ` · ${t}` : "");
}
const barra = (box, f, testo) => {
  box.classList.remove("nascosto");
  if (!box.firstChild) box.innerHTML = `<div class="barra"><div></div></div><div class="msg-riga"><span class="msg"></span><span class="tempo"></span></div>`;
  $(".barra div", box).style.width = Math.max(3, f * 100) + "%"; $(".msg", box).textContent = testo;
};

// ------------------------------------------------------------------ salvare
function segna(testo) { $("#f-salvato").textContent = testo; }
function daMandare() { const f = P.foto || {}; return { posti: posti(), scaletta: S.scaletta, resa: f.resa, forza: f.forza, ev: f.ev, calore: f.calore }; }
function cambiato() { daSalvare = true; segna("Salvo…"); clearTimeout(timer); timer = setTimeout(salvaOra, 600); }
async function salvaOra() {
  clearTimeout(timer);
  if (!daSalvare) return;
  daSalvare = false;
  try {
    const r = await api(base + "/salva", daMandare());
    S.da_copiare = r.da_copiare; segna("Salvato");
  } catch (e) { daSalvare = true; segna("Non salvato"); toast(e.message, 6000); }
}
function accogli(r) {            // lo stato intero, dopo un'operazione che lo cambia sul server (foto nuove, Claude)
  S = { ...S, ...r };
  P = r.post; D.post = P;
  sel = tra(sel, 0, voci().length - 1);
  tutto();
}
async function ricarica() { accogli(await api(base, undefined, "GET")); }

// ------------------------------------------------------------------ le slide
function scala(larg) { return larg * Math.min(2, window.devicePixelRatio || 1) / C.W; }
function grande() {
  const v = voci()[sel];
  ultima = C.disegna(tela, P, v, sel + 1, voci().length, scala(Math.max(280, tela.parentNode.clientWidth)));
  $("#f-attesa").classList.toggle("nascosto", !ultima.in_arrivo);
  tela.classList.toggle("si-sposta", !!ultima.rett);
  if (ultima.in_arrivo) { const quale = sel; C.caricaFoto(P, 20000, C.chiaveFoto(v)).then(() => { if (quale === sel) grande(); }); }
}
function striscia() {
  const box = $("#f-striscia"), tutte = voci();
  box.classList.toggle("nascosto", tutte.length < 2);
  box.innerHTML = "";
  tutte.forEach((v, i) => {
    const b = document.createElement("button"), cv = document.createElement("canvas"), k = C.chiaveFoto(v);
    b.type = "button"; b.setAttribute("role", "option"); b.setAttribute("aria-selected", i === sel); b.classList.toggle("acceso", i === sel);
    b.title = k ? nomePosto(k) : v.tipo === "pratica" ? "La chiusura" : "Le fonti";
    C.disegna(cv, P, v, i + 1, tutte.length, scala(62));
    b.appendChild(cv);
    if (k && posti()[k]) { const s = document.createElement("span"); s.className = "f-segno"; s.title = "Con una tua foto"; b.appendChild(s); }
    b.addEventListener("click", () => { sel = i; striscia(); grande(); comandi(); scaletta(); });
    box.appendChild(b);
  });
}
function comandi() {
  const box = $("#f-comandi"), k = C.chiaveFoto(voci()[sel]), f = k && posti()[k];
  if (!k) { box.innerHTML = `<p class="muto piccolo">In questa scheda le foto non vanno: è quella ${voci()[sel].tipo === "pratica" ? "di chiusura" : "delle fonti"}.</p>`; return; }
  if (!f) {
    box.innerHTML = `<p class="muto piccolo">${S.rullino.length ? `Qui non c'è una foto. Tocca una foto del rullino per metterla ${k === "copertina" ? "in copertina" : "in questa scheda"}.` : "Qui non c'è ancora una foto: le foto si portano dentro dal riquadro «Foto fatte»."}</p>`;
    return;
  }
  const scelta = (nome, opzioni, ora) => `<div class="f-scelta" data-scelta="${nome}" role="radiogroup">${opzioni.map(([v, t]) => `<button type="button" role="radio" data-v="${v}" aria-checked="${v === ora}" class="${v === ora ? "acceso" : ""}">${t}</button>`).join("")}</div>`;
  box.innerHTML = `
    <div class="f-riga"><b>Impaginazione</b>${scelta("posa", [["piena", "Foto piena"], ["riquadro", "Nel riquadro"]], f.posa)}</div>
    ${f.posa === "piena" ? `<div class="f-riga"><b>Il testo</b>${scelta("cartellino", [["basso", "In basso"], ["alto", "In alto"]], f.cartellino)}</div>` : ""}
    <div class="f-riga"><b>Ingrandimento</b><input type="range" id="f-zoom" min="1" max="3" step="0.02" value="${f.zoom || 1}" aria-label="Ingrandimento"></div>
    <div class="f-riga"><span class="muto piccolo">La foto si sposta trascinandola nell'anteprima.</span>
      <button type="button" class="btn piccolo leggero" id="f-via-da-qui">Togli la foto da qui</button></div>`;
  $$("[data-scelta]", box).forEach(g => g.addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    f[g.dataset.scelta] = b.dataset.v; cambiato(); grande(); striscia(); comandi();
  }));
  $("#f-zoom").addEventListener("input", e => { f.zoom = +e.target.value; cambiato(); grande(); });
  $("#f-zoom").addEventListener("change", striscia);
  $("#f-via-da-qui").addEventListener("click", () => { delete posti()[k]; cambiato(); tutto(); });
}

// spostare la foto con il dito o con il mouse
let presa = null;
tela.addEventListener("pointerdown", e => {
  const k = C.chiaveFoto(voci()[sel]), f = k && posti()[k];
  if (!f || !ultima || !ultima.rett) return;
  presa = { x: e.clientX, y: e.clientY, fx: f.x ?? .5, fy: f.y ?? .35, f };
  tela.setPointerCapture(e.pointerId); e.preventDefault();
});
tela.addEventListener("pointermove", e => {
  if (!presa || !ultima || !ultima.rett) return;
  const r = ultima.rett, f = presa.f, unita = C.W / tela.clientWidth;
  const k = Math.max(r.w / r.larg, r.h / r.alt) * Math.max(1, +f.zoom || 1);
  const avanzoX = r.larg - r.w / k, avanzoY = r.alt - r.h / k;
  if (avanzoX > 1) f.x = tra(presa.fx - (e.clientX - presa.x) * unita / k / avanzoX, 0, 1);
  if (avanzoY > 1) f.y = tra(presa.fy - (e.clientY - presa.y) * unita / k / avanzoY, 0, 1);
  grande();
});
const lascia = () => { if (!presa) return; presa = null; cambiato(); striscia(); };
tela.addEventListener("pointerup", lascia); tela.addEventListener("pointercancel", lascia);

// ------------------------------------------------------------------ i testi (post singolo) e Claude
function testi() {
  const daScrivere = S.da_scrivere && !scrivoIo;
  $("#f-scrivi").classList.toggle("nascosto", !daScrivere);
  const box = $("#f-testi");
  if (box) {
    box.classList.toggle("nascosto", daScrivere);
    if (!box.contains(document.activeElement)) {
      $("#f-gancio").value = P.gancio || ""; $("#f-sottotitolo").value = P.sottotitolo || "";
      $("#f-didascalia").value = P.didascalia || ""; $("#f-hashtag").value = (P.hashtag || []).join(" ");
    }
    $("#f-testi-prima").classList.toggle("nascosto", !S.con_prima);
  }
  $("#f-titolo").textContent = P.gancio || P.appunto || "Post";
  $("#f-chiedi-dice").textContent = S.scaletta.length ? "Riscrivi la scaletta" : "Fai scrivere la scaletta a Claude";
  $("#f-richiesta").classList.toggle("nascosto", !S.scaletta.length);
  $("#f-chiedi-scaletta").classList.toggle("nascosto", S.da_scrivere);
}
async function salvaTesti() {
  clearTimeout(timerTesti);
  const d = { gancio: $("#f-gancio").value, sottotitolo: $("#f-sottotitolo").value, didascalia: $("#f-didascalia").value, hashtag: $("#f-hashtag").value };
  if (S.da_scrivere && d.gancio.trim()) d.stato = "bozza";
  try {
    const r = await api(`/api/divulgazione/${D.sid}/${P.id}`, d);
    S.da_copiare = r.da_copiare; S.stato = r.stato;
    if (d.stato) { S.da_scrivere = false; await ricarica(); }
    segna("Salvato");
  } catch (e) { segna("Non salvato"); toast(e.message, 6000); }
}
if ($("#f-testi")) {
  $("#f-testi").addEventListener("input", e => {
    if (!e.target.matches("#f-gancio, #f-sottotitolo, #f-didascalia, #f-hashtag")) return;
    P.gancio = $("#f-gancio").value.trim(); P.sottotitolo = $("#f-sottotitolo").value.trim();
    $("#f-titolo").textContent = P.gancio || P.appunto || "Post";
    segna("Salvo…"); clearTimeout(timerTesti); timerTesti = setTimeout(salvaTesti, 700);
    grande();
  });
  $("#f-riscrivi-testi").addEventListener("click", () => {
    const r = $("#f-richiesta-testi").value.trim();
    if (!r) { toast("Scrivi che cosa cambiare."); $("#f-richiesta-testi").focus(); return; }
    chiedi(r).then(ok => { if (ok) $("#f-richiesta-testi").value = ""; });
  });
  $("#f-testi-prima").addEventListener("click", async () => {
    try { accogli(await api(base + "/testi-di-prima", {})); toast("Rimessi i testi di prima"); } catch (e) { toast(e.message, 6000); }
  });
  if ($("#f-scrivi-io")) $("#f-scrivi-io").addEventListener("click", () => { scrivoIo = true; testi(); $("#f-gancio").focus(); });
}
async function chiedi(richiesta = "") {
  if (occupato) return false;
  occupato = true;
  const tasti = $$("#f-chiedi, #f-scrivi-claude, #f-riscrivi-testi");
  tasti.forEach(b => { b.disabled = true; });
  let ok = false;
  try {
    clearTimeout(timerTesti); await salvaOra();
    const r = await api(base + "/chiedi", { richiesta });
    $("#f-av").scrollIntoView({ block: "nearest" });
    await seguiLavoro(r.lavoro, $("#f-av"), { suggerimento: "Claude ragiona prima di scrivere: può volerci più di un minuto." });
    scrivoIo = false;
    await ricarica();
    ok = true;
  } catch (e) { toast(e.message, 8000); }
  tasti.forEach(b => { b.disabled = false; });
  occupato = false;
  return ok;
}
$("#f-scrivi-claude").addEventListener("click", () => chiedi());
$("#f-chiedi").addEventListener("click", () => chiedi($("#f-richiesta").value.trim()).then(ok => { if (ok) $("#f-richiesta").value = ""; }));

// ------------------------------------------------------------------ la scaletta delle foto
function scaletta() {
  // ogni posto con una foto compare nell'elenco, anche se Claude non l'aveva previsto
  const ordine = validi();
  Object.keys(posti()).forEach(k => { if (!S.scaletta.some(v => v.posto === k) && ordine.includes(k)) S.scaletta.push({ posto: k, cosa: "" }); });
  S.scaletta = S.scaletta.filter(v => ordine.includes(v.posto)).sort((a, b) => ordine.indexOf(a.posto) - ordine.indexOf(b.posto));
  const adesso = C.chiaveFoto(voci()[sel]);
  $("#f-risposta").classList.toggle("nascosto", !S.risposta); $("#f-risposta").textContent = S.risposta || "";
  const box = $("#f-voci");
  if (!S.scaletta.length) {
    box.innerHTML = `<p class="muto">${S.da_scrivere ? "La scaletta arriva insieme ai testi." : "Ancora nessuna foto in programma. Claude può dire quali servono e dove vanno; oppure porta dentro le foto che hai e mettile dove vuoi."}</p>`;
  } else {
    box.innerHTML = S.scaletta.map(v => {
      const f = posti()[v.posto];
      return `<div class="f-voce ${v.posto === adesso ? "adesso" : ""}" data-posto="${esc(v.posto)}">
        <button type="button" class="f-mini ${f ? "piena" : ""}" data-vai title="Guarda questa slide" ${f ? `style="background-image:url('${C.fotoUrl(P, f, 640)}')"` : ""} aria-label="Guarda ${esc(nomePosto(v.posto, true))}"></button>
        <div><b>${esc(nomePosto(v.posto))}</b>
          <textarea rows="2" maxlength="${S.max_cosa}" placeholder="Che foto serve qui: inquadratura, gesto, sfondo…" aria-label="La foto per ${esc(nomePosto(v.posto, true))}">${esc(v.cosa || "")}</textarea>
          <span class="muto piccolo">${f ? "Foto messa" : "Foto da fare"}</span></div>
        <button type="button" class="v-b" data-via title="Qui niente foto: la slide resta disegnata" aria-label="Togli dalla scaletta">✕</button></div>`;
    }).join("");
  }
  const liberi = ordine.filter(k => !S.scaletta.some(v => v.posto === k));
  $("#f-aggiungi").classList.toggle("nascosto", !liberi.length || S.da_scrivere);
  $("#f-altro-posto").innerHTML = `<option value="">Scegli…</option>` + liberi.map(k => `<option value="${esc(k)}">${esc(nomePosto(k))}</option>`).join("");
}
$("#f-voci").addEventListener("input", e => {
  const riga = e.target.closest(".f-voce"); if (!riga || e.target.tagName !== "TEXTAREA") return;
  const v = S.scaletta.find(x => x.posto === riga.dataset.posto); if (v) { v.cosa = e.target.value; cambiato(); }
});
$("#f-voci").addEventListener("click", e => {
  const riga = e.target.closest(".f-voce"); if (!riga) return;
  const k = riga.dataset.posto;
  if (e.target.closest("[data-via]")) { S.scaletta = S.scaletta.filter(v => v.posto !== k); delete posti()[k]; cambiato(); tutto(); return; }
  if (e.target.closest("[data-vai]")) { sel = Math.max(0, voci().findIndex(v => C.chiaveFoto(v) === k)); striscia(); grande(); comandi(); scaletta(); tela.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
});
$("#f-altro-posto").addEventListener("change", e => {
  const k = e.target.value; if (!k) return;
  S.scaletta.push({ posto: k, cosa: "" }); sel = Math.max(0, voci().findIndex(v => C.chiaveFoto(v) === k));
  cambiato(); tutto();
});

// ------------------------------------------------------------------ il rullino
function rullino() {
  const box = $("#f-rullino"), usi = {};
  Object.entries(posti()).forEach(([k, f]) => { (usi[f.id] = usi[f.id] || []).push(nomePosto(k, true)); });
  box.innerHTML = S.rullino.map(x => `<div class="f-foto ${usi[x.id] ? "usata" : ""}" data-id="${x.id}">
      <button type="button" class="f-metti" style="background-image:url('${C.fotoUrl(P, x, 640)}')" title="Metti questa foto nella slide che stai guardando" aria-label="Metti «${esc(x.nome)}» nella slide scelta"></button>
      <span class="f-dove" title="${esc(x.nome)}">${usi[x.id] ? esc(usi[x.id].join(", ")) : "Non usata"}</span>
      <button type="button" class="f-via" title="Togli dal rullino" aria-label="Togli «${esc(x.nome)}» dal rullino">✕</button></div>`).join("");
  $("#f-scegli").classList.toggle("nascosto", !mac);
  $("#f-carica-tasto").classList.toggle("primario", !mac);
  $("#f-carica-nota").textContent = S.rullino.length ? (S.rullino.length === 1 ? "1 foto nel rullino" : `${S.rullino.length} foto nel rullino`) : (mac ? "Anche trascinandole qui dal Finder." : "");
}
$("#f-rullino").addEventListener("click", async e => {
  const riga = e.target.closest(".f-foto"); if (!riga) return;
  const id = riga.dataset.id;
  if (e.target.closest(".f-via")) {
    const usata = Object.values(posti()).some(f => f.id === id);
    if (usata && !confirm("Questa foto è in una slide: la tolgo anche da lì?")) return;
    try { await salvaOra(); accogli(await api(`${base}/foto/${id}/togli`, {})); } catch (err) { toast(err.message, 6000); }
    return;
  }
  const k = C.chiaveFoto(voci()[sel]);
  if (!k) return toast("Scegli prima la copertina o una scheda: in questa le foto non vanno.");
  const prima = posti()[k] || {};
  posti()[k] = { id, x: .5, y: .35, zoom: 1, posa: prima.posa || (k === "copertina" ? "piena" : "riquadro"), cartellino: prima.cartellino || "basso" };
  cambiato(); tutto();
});
function carica(file, quanti, k) {
  return new Promise((ok, ko) => {
    const x = new XMLHttpRequest();
    x.open("PUT", `${base}/carica?nome=${encodeURIComponent(file.name || "foto.jpg")}`);
    x.upload.onprogress = e => barra($("#f-carica-av"), (k + (e.lengthComputable ? e.loaded / e.total : 0)) / quanti, `Carico «${file.name}»…`);
    x.onload = () => { let r = null; try { r = JSON.parse(x.responseText); } catch (e) { /* risposta non leggibile */ } x.status < 300 && r ? ok(r) : ko(new Error((r && r.errore) || "Il caricamento non è riuscito")); };
    x.onerror = () => ko(new Error("Il caricamento si è interrotto: riprova."));
    x.send(file);
  });
}
async function caricaTutte(files) {
  files = [...files].filter(f => /^image\//.test(f.type) || /\.(jpe?g|png|heic|heif|webp|avif|tiff?|bmp)$/i.test(f.name));
  if (!files.length) return toast("Qui vanno le foto: jpg, heic, png.");
  await salvaOra();
  const sbagli = [];
  for (let k = 0; k < files.length; k++) {
    try { accogli(await carica(files[k], files.length, k)); } catch (e) { sbagli.push(e.message); }
  }
  $("#f-carica-av").classList.add("nascosto");
  if (sbagli.length) toast(sbagli.join(" "), 9000);
}
$("#f-carica").addEventListener("change", e => { caricaTutte(e.target.files); e.target.value = ""; });
$("#f-scegli").addEventListener("click", async e => {
  const b = e.currentTarget; b.disabled = true;
  $("#f-carica-nota").textContent = "Si è aperta la finestra del Mac per scegliere le foto…";
  try {
    await salvaOra();
    const r = await api(base + "/scegli", {});
    accogli(r);
    if ((r.avvisi || []).length) toast(r.avvisi.join(" "), 9000);
  } catch (err) { toast(err.message, 7000); }
  b.disabled = false; rullino();
});
const zona = $("#f-rullino-sez");
zona.addEventListener("dragover", e => { if ([...(e.dataTransfer || {}).types || []].includes("Files")) { e.preventDefault(); zona.classList.add("sopra"); } });
zona.addEventListener("dragleave", e => { if (!zona.contains(e.relatedTarget)) zona.classList.remove("sopra"); });
zona.addEventListener("drop", e => { e.preventDefault(); zona.classList.remove("sopra"); caricaTutte(e.dataTransfer.files); });

// ------------------------------------------------------------------ la resa
function resa() {
  const f = P.foto || {}, ora = f.resa || "carta";
  $("#f-rese").innerHTML = S.ordine_rese.map(k => `<button type="button" role="radio" data-resa="${k}" aria-checked="${k === ora}" class="${k === ora ? "acceso" : ""}">${esc(S.rese[k])}</button>`).join("");
  const forza = f.forza ?? .7, ev = f.ev || 0, calore = f.calore || 0;
  $("#f-forza").value = forza; $("#f-ev").value = ev; $("#f-calore").value = calore;
  $("#f-forza").disabled = ora === "naturale";
  $("#f-forza-dice").textContent = ora === "naturale" ? "" : Math.round(forza * 100) + "%";
  $("#f-ev-dice").textContent = (ev > 0 ? "+" : "") + virgola(ev); $("#f-calore-dice").textContent = (calore > 0 ? "+" : "") + virgola(calore);
}
function cambiaResa(k, v) {
  P.foto = P.foto || { posti: {} };
  P.foto[k] = v; resa(); cambiato();
  grande(); C.caricaFoto(P).then(() => { striscia(); scaletta(); rullino(); });
}
$("#f-rese").addEventListener("click", e => { const b = e.target.closest("button"); if (b) cambiaResa("resa", b.dataset.resa); });
[["#f-forza", "forza"], ["#f-ev", "ev"], ["#f-calore", "calore"]].forEach(([q, k]) => {
  $(q).addEventListener("input", e => { (P.foto = P.foto || { posti: {} })[k] = +e.target.value; resa(); });      // il numero mentre si trascina…
  $(q).addEventListener("change", e => cambiaResa(k, +e.target.value));                                              // …le foto quando si lascia
});

// ------------------------------------------------------------------ l'uscita
function uscita() {
  const st = $("#f-stato"), nomi = { idea: "Da scrivere", bozza: "Da rivedere", approvato: "Approvato", pubblicato: "Pubblicato" };
  st.textContent = S.da_scrivere ? "Da scrivere" : nomi[S.stato] || S.stato_nome || "";
  st.dataset.stato = S.stato || "";
  const b = $("#f-approva"), quante = voci().length;
  b.classList.toggle("nascosto", S.da_scrivere || S.stato === "pubblicato");
  b.textContent = S.stato === "approvato" ? "Torna da rivedere" : "Approva";
  b.classList.toggle("primario", S.stato !== "approvato"); b.classList.toggle("leggero", S.stato === "approvato");
  $("#f-immagini-dice").textContent = quante === 1 ? "Immagine" : `Immagini (${quante})`;
  $("#f-immagini").disabled = $("#f-copia").disabled = S.da_scrivere;
  $(".d-da-copiare").value = S.da_copiare || "";
  const senza = validi().filter(k => S.scaletta.some(v => v.posto === k) && !posti()[k]).length;
  $("#f-uscita-nota").textContent = S.da_scrivere ? "Prima servono i testi."
    : senza ? (senza === 1 ? "Manca ancora una foto della scaletta: quella slide per ora esce disegnata." : `Mancano ancora ${senza} foto della scaletta: quelle slide per ora escono disegnate.`)
    : S.stato === "approvato" ? (D.sid === "bozze" ? "Approvato: dalle bozze si mette in calendario, e dal calendario va su Metricool." : "Approvato e in calendario: da lì va su Metricool.")
    : "Le immagini escono come le vedi qui. Una volta approvato, il post si mette in calendario dalle bozze.";
}
$("#f-approva").addEventListener("click", async e => {
  const b = e.currentTarget; b.disabled = true;
  try {
    clearTimeout(timerTesti); await salvaOra();
    await api(`/api/divulgazione/${D.sid}/${P.id}`, { stato: S.stato === "approvato" ? "bozza" : "approvato" });
    await ricarica();
  } catch (err) { toast(err.message, 6000); }
  b.disabled = false;
});
$("#f-immagini").addEventListener("click", async e => { await salvaOra(); C.esporta($("#f-uscita"), P, e.currentTarget); });
$("#f-copia").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(S.da_copiare || ""); toast("Didascalia copiata"); } catch (e) { toast(singolo ? "Non riesco a copiare da qui: la didascalia è qui sopra, nel riquadro dei testi." : "Non riesco a copiare da qui: la didascalia è nel banco del post.", 5000); }
});

function tutto() { testi(); striscia(); grande(); comandi(); scaletta(); rullino(); resa(); uscita(); }
window.addEventListener("resize", grande);
window.addEventListener("pagehide", () => { if (daSalvare) navigator.sendBeacon && navigator.sendBeacon(base + "/salva", new Blob([JSON.stringify(daMandare())], { type: "application/json" })); });
C.pronto.then(tutto);
})();
