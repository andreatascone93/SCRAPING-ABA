// ABA Libreria — piccole funzioni condivise (nessuna libreria esterna)

function toast(testo, ms = 2800) {
  const t = document.getElementById("toast");
  t.textContent = testo;
  t.classList.add("visibile");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.remove("visibile"), ms);
}

async function api(url, dati, metodo = "POST") {
  const opz = { method: metodo, headers: {} };
  if (dati instanceof FormData) opz.body = dati;
  else if (dati !== undefined) { opz.body = JSON.stringify(dati); opz.headers["Content-Type"] = "application/json"; }
  let r;
  try { r = await fetch(url, opz); }
  catch (e) { throw new Error("Non riesco a parlare con Postilla: forse l'app si è chiusa. Riaprila e riprova."); }
  let corpo = null;
  try { corpo = await r.json(); } catch (e) { /* risposta vuota */ }
  if (!r.ok) {
    const err = new Error((corpo && (corpo.errore || corpo.detail)) || "Qualcosa non ha funzionato");
    if (corpo && corpo.dettaglio) err.dettaglio = corpo.dettaglio;
    if (corpo && corpo.link) err.link = corpo.link;
    throw err;
  }
  return corpo;
}

// "1 min 05 s" a partire dai secondi
function durata(sec) {
  sec = Math.max(0, Math.round(sec || 0));
  const m = Math.floor(sec / 60);
  return m ? `${m} min ${String(sec % 60).padStart(2, "0")} s` : `${sec} s`;
}

// Lavori seguiti da questa pagina: il loro esito lo mostra la pagina, non serve un avviso
const LAVORI_SEGUITI = new Set();

// Segue un lavoro lungo e aggiorna una barra di avanzamento (con il tempo trascorso)
function seguiLavoro(id, box, { indeterminato = false, suggerimento = "" } = {}) {
  LAVORI_SEGUITI.add(id);
  box.classList.remove("nascosto");
  box.innerHTML = `<div class="barra ${indeterminato ? "indeterminata" : ""}"><div></div></div>
    <div class="msg-riga"><span class="msg">Inizio…</span><span class="tempo"></span></div>
    ${suggerimento ? `<div class="suggerimento">${esc(suggerimento)}</div>` : ""}`;
  const barra = box.querySelector(".barra div"), msg = box.querySelector(".msg"), tempo = box.querySelector(".tempo");
  let primo = true, falliti = 0;
  return new Promise((ok, ko) => {
    const fine = () => { box.classList.add("nascosto"); segnaNotificato(id); setTimeout(controllaAttivita, 150); setTimeout(() => caricaConsumi(false), 400); };
    const giro = async () => {
      let s;
      try { s = await api(`/api/lavori/${id}`, undefined, "GET"); falliti = 0; }
      catch (e) {   // un intoppo di rete passeggero non deve far sparire tutto
        if (++falliti < 4 && !/non c'è più/.test(e.message)) return setTimeout(giro, 1500);
        fine(); return ko(e);
      }
      barra.style.width = Math.max(4, s.progresso * 100) + "%";
      msg.textContent = s.messaggio || "";
      tempo.textContent = s.trascorsi >= 2 ? durata(s.trascorsi) : "";
      if (primo && s.ia) { primo = false; controllaAttivita(); }
      if (s.stato === "fatto") { fine(); return ok(s.risultato); }
      if (s.stato === "errore") {
        fine();
        const err = new Error(s.messaggio); err.dettaglio = s.dettaglio || "";
        return ko(err);
      }
      setTimeout(giro, 800);
    };
    giro();
  });
}

// ---------------------------------------------------------------------------
// Attività dell'agente: indicatore nella barra laterale e avvisi quando un lavoro finisce
// ---------------------------------------------------------------------------
const ATTIVITA = { timer: null, avviata: false, attivi: 0 };
const TIPI_AVVISO = ["riassunto", "traduzione", "traduzione_pdf", "scheda", "domanda", "bibliografia", "bibliografia_aggiungi", "divulgazione"];

function notificati() {
  try { return JSON.parse(localStorage.getItem("aba_notificati") || "[]"); } catch (e) { return []; }
}
function segnaNotificato(id) {
  const l = notificati().filter(x => x !== id);
  l.push(id);
  try { localStorage.setItem("aba_notificati", JSON.stringify(l.slice(-200))); } catch (e) { /* niente */ }
}

function disegnaIndicatore(inCorso) {
  const el = document.getElementById("ia-indicatore");
  if (!el) return;
  if (!inCorso.length) { el.classList.add("nascosto"); return; }
  const v = inCorso[0];
  el.classList.remove("nascosto");
  el.querySelector(".testo").innerHTML = inCorso.length > 1
    ? `<b>${esc(v.motore || "Claude")} sta lavorando</b><small>${inCorso.length} richieste in corso</small>`
    : `<b>${esc(v.motore || "Claude")} sta lavorando</b><small>${esc(v.etichetta)}${v.trascorsi ? " · " + durata(v.trascorsi) : ""}</small>`;
  el.title = inCorso.map(x => `${x.etichetta}${x.titolo ? " – " + x.titolo : ""}: ${x.messaggio || ""}`).join("\n");
}

async function controllaAttivita() {
  clearTimeout(ATTIVITA.timer);
  let d;
  try { d = await api("/api/ia/attivita?n=15", undefined, "GET"); }
  catch (e) { ATTIVITA.timer = setTimeout(controllaAttivita, 15000); return; }
  disegnaIndicatore(d.in_corso);
  if (ATTIVITA.attivi && !d.in_corso.length) caricaConsumi(false);   // Claude ha appena finito: consumi freschi
  ATTIVITA.attivi = d.in_corso.length;
  const gia = new Set(notificati()), ora = Date.now();
  for (const v of d.voci) {
    if (!TIPI_AVVISO.includes(v.tipo) || !v.fine || gia.has(v.id) || LAVORI_SEGUITI.has(v.id)) continue;
    if (!["fatto", "errore"].includes(v.stato) || ora - Date.parse(v.fine) > 15 * 60 * 1000) continue;
    avviso(v);
    segnaNotificato(v.id);
  }
  if (d.in_corso.length) ATTIVITA.timer = setTimeout(controllaAttivita, 3000);
}

function avviaAttivita(inCorso) {
  ATTIVITA.attivi = (inCorso || []).length;
  disegnaIndicatore(inCorso || []);
  controllaAttivita();
}

// Avviso in basso a destra: i successi spariscono da soli, gli errori restano finché non li chiudi
function avviso(v) {
  const box = document.getElementById("notifiche");
  if (!box) return;
  const ok = v.stato === "fatto";
  const n = document.createElement("div");
  n.className = "notifica " + (ok ? "ok" : "ko");
  n.setAttribute("role", ok ? "status" : "alert");
  const titolo = ok ? (v.messaggio || "Fatto") : `${v.etichetta}: non riuscito`;
  const link = ok && v.link ? `<a class="btn piccolo primario" href="${esc(v.link)}">Apri</a>`
    : (v.uid ? `<a class="btn piccolo" href="/articolo/${esc(v.uid)}#attivita">Vai all'articolo</a>` : "");
  n.innerHTML = `<div class="icona-n"><svg class="ico" viewBox="0 0 24 24">${ok ? '<path d="m5 12.5 4.5 4.5L19 7.5"/>' : '<path d="M12 3 2 20h20Z"/><path d="M12 10v4M12 17.5v.01"/>'}</svg></div>
    <div class="corpo"><b>${esc(titolo)}</b>${v.titolo ? `<div class="sotto">${esc(v.titolo)}</div>` : ""}
    ${!ok && v.messaggio ? `<div class="errore-n">${esc(v.messaggio)}</div>` : ""}
    <div class="azioni-n">${link}<a class="btn piccolo leggero" href="/agente#registro">Registro</a></div></div>
    <button type="button" class="chiudi" aria-label="Chiudi">×</button>`;
  n.querySelector(".chiudi").onclick = () => n.remove();
  box.appendChild(n);
  if (ok) setTimeout(() => n.remove(), 20000);
}

// Finestra di dialogo semplice (sostituisce prompt(), che nella finestra dell'app non è disponibile)
function chiedi(titolo, etichetta, valore = "") {
  return new Promise(ok => {
    const d = document.createElement("dialog");
    d.className = "dialogo";
    d.innerHTML = `<form method="dialog"><h3>${titolo}</h3>
      <div class="campo" style="margin:14px 0 18px"><label>${etichetta}</label><input type="text" value="${valore.replace(/"/g, "&quot;")}" autofocus></div>
      <div style="display:flex;gap:8px;justify-content:flex-end">
        <button class="btn leggero" value="annulla" type="submit">Annulla</button>
        <button class="btn primario" value="ok" type="submit">Conferma</button></div></form>`;
    document.body.appendChild(d);
    d.showModal();
    d.addEventListener("close", () => {
      const v = d.querySelector("input").value.trim();
      ok(d.returnValue === "ok" && v ? v : null);
      d.remove();
    });
  });
}

async function nuovaRaccolta() {
  const nome = await chiedi("Nuova raccolta", "Nome della raccolta (es. Stereotipia vocale)");
  if (!nome) return;
  const r = await api("/api/raccolte", { nome });
  location.href = "/libreria?raccolta=" + encodeURIComponent(r.nome);
}

// Zona di trascinamento per file PDF
function zonaPdf(zona, input, quandoFile) {
  zona.addEventListener("click", () => input.click());
  zona.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } });
  ["dragenter", "dragover"].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.add("sopra"); }));
  ["dragleave", "drop"].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.remove("sopra"); }));
  zona.addEventListener("drop", e => {
    const f = [...e.dataTransfer.files].filter(x => x.name.toLowerCase().endsWith(".pdf"));
    if (!f.length) return toast("Trascina file PDF");
    quandoFile(f);
  });
  input.addEventListener("change", () => { if (input.files.length) quandoFile([...input.files]); input.value = ""; });
}
// Evita che un file lasciato fuori dalla zona apra il PDF al posto dell'app
["dragover", "drop"].forEach(ev => window.addEventListener(ev, e => e.preventDefault()));

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function tinta(t) { // stessa idea del server: colore stabile per un tag (quelli dell'elenco: colore della famiglia)
  const f = (window.TINTE_TAG || {})[t.toLowerCase()]; if (f !== undefined) return f;
  let h = 0; for (const c of t.toLowerCase()) h = (h * 31 + c.charCodeAt(0)) % 360; return h;
}

// Editor di tag in linea: chip con ×, Invio o virgola per aggiungere
function editorTag(box, iniziali, suggeriti, quandoCambia) {
  let tags = [...iniziali];
  const input = document.createElement("input");
  input.placeholder = "Aggiungi un tag e premi Invio";
  const idLista = "sugg-" + Math.random().toString(36).slice(2);
  input.setAttribute("list", idLista);
  const dl = document.createElement("datalist"); dl.id = idLista;
  dl.innerHTML = suggeriti.map(s => `<option value="${esc(s)}">`).join("");
  const disegna = () => {
    box.querySelectorAll(".chip").forEach(c => c.remove());
    tags.forEach((t, i) => {
      const c = document.createElement("span");
      c.className = "chip"; c.style.setProperty("--h", tinta(t));
      c.innerHTML = `${esc(t)}<button type="button" aria-label="Togli ${esc(t)}">×</button>`;
      c.querySelector("button").onclick = () => { tags.splice(i, 1); disegna(); quandoCambia(tags); };
      box.insertBefore(c, input);
    });
  };
  const aggiungi = () => {
    const v = input.value.replace(/,$/, "").trim();
    if (v && !tags.some(t => t.toLowerCase() === v.toLowerCase())) { tags.push(v); disegna(); quandoCambia(tags); }
    input.value = "";
  };
  input.addEventListener("keydown", e => {
    if (e.key === "Enter" || e.key === ",") { e.preventDefault(); aggiungi(); }
    else if (e.key === "Backspace" && !input.value && tags.length) { tags.pop(); disegna(); quandoCambia(tags); }
  });
  input.addEventListener("change", () => { if (suggeriti.includes(input.value)) aggiungi(); });
  input.addEventListener("blur", () => { if (input.value.trim()) aggiungi(); });
  box.append(input, dl);
  box.addEventListener("click", e => { if (e.target === box) input.focus(); });
  disegna();
  return { valori: () => tags };
}

async function copia(testo) {
  try { await navigator.clipboard.writeText(testo); toast("Copiato"); }
  catch (e) { // finestra dell'app senza permesso negli appunti: ripiego
    const t = document.createElement("textarea"); t.value = testo; document.body.appendChild(t); t.select();
    document.execCommand("copy"); t.remove(); toast("Copiato");
  }
}

// Markdown essenziale per le risposte al volo (titoli, grassetto, corsivo, elenchi, paragrafi)
function mdSemplice(t) {
  const linee = esc(t).split("\n"); let html = "", lista = null;
  const inline = s => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*(.+?)\*/g, "<i>$1</i>");
  const chiudi = () => { if (lista) { html += `</${lista}>`; lista = null; } };
  for (const l of linee) {
    let m;
    if ((m = l.match(/^#{1,4}\s+(.*)/))) { chiudi(); html += `<h3>${inline(m[1])}</h3>`; }
    else if ((m = l.match(/^\s*[-*•]\s+(.*)/))) { if (lista !== "ul") { chiudi(); html += "<ul>"; lista = "ul"; } html += `<li>${inline(m[1])}</li>`; }
    else if ((m = l.match(/^\s*\d+[.)]\s+(.*)/))) { if (lista !== "ol") { chiudi(); html += "<ol>"; lista = "ol"; } html += `<li>${inline(m[1])}</li>`; }
    else if (!l.trim()) { chiudi(); }
    else { chiudi(); html += `<p>${inline(l)}</p>`; }
  }
  chiudi(); return html;
}

// ---------------------------------------------------------------------------
// Consumi del piano Claude: barra sempre in basso (sessione di 5 ore e settimana)
// I numeri li dà Claude Code a ogni risposta (vedi app/consumi.py): percentuale usata e orario di azzeramento.
// ---------------------------------------------------------------------------
const CONSUMI = { dati: null, giro: null, manuale: false };
const GIORNI_SETT = ["domenica", "lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato"];
const ICO_ATTENZIONE = '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 2 20h20Z"/><path d="M12 10v4M12 17.5v.01"/></svg>';

function oraBreve(d) { return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); }

// "oggi alle 18:30", "domani alle 09:00", "giovedì alle 09:00", "il 21/12 alle 09:00"
function quandoSara(sec, breve = false) {
  const d = new Date(sec * 1000), oggi = new Date();
  const giorni = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(oggi.getFullYear(), oggi.getMonth(), oggi.getDate())) / 86400000);
  if (giorni <= 0) return (breve ? "" : "oggi ") + "alle " + oraBreve(d);
  if (giorni === 1) return "domani alle " + oraBreve(d);
  if (giorni < 7) return (breve ? GIORNI_SETT[d.getDay()].slice(0, 3) : GIORNI_SETT[d.getDay()]) + " alle " + oraBreve(d);
  return `il ${d.getDate()}/${d.getMonth() + 1} alle ${oraBreve(d)}`;
}

// "tra 2 h 10 min", "tra 45 min", "tra 3 giorni e 4 h"
function traQuanto(sec) {
  const s = Math.max(0, Math.round(sec - Date.now() / 1000));
  if (s < 60) return "tra meno di un minuto";
  const g = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  if (g) return `tra ${g} ${g === 1 ? "giorno" : "giorni"}${h ? ` e ${h} h` : ""}`;
  if (h) return `tra ${h} h${m ? ` ${String(m).padStart(2, "0")} min` : ""}`;
  return `tra ${m} min`;
}

// "adesso", "3 min fa", "2 h fa", "ieri alle 20:04"
function faQuanto(sec) {
  const s = Math.max(0, Math.round(Date.now() / 1000 - sec));
  if (s < 90) return "adesso";
  if (s < 3600) return `${Math.round(s / 60)} min fa`;
  if (s < 6 * 3600) return `${Math.floor(s / 3600)} h fa`;
  const d = new Date(sec * 1000), oggi = new Date();
  if (d.toDateString() === oggi.toDateString()) return "oggi alle " + oraBreve(d);
  return (Math.round((oggi - d) / 86400000) <= 1 ? "ieri" : `il ${d.getDate()}/${d.getMonth() + 1}`) + " alle " + oraBreve(d);
}

function scadenzaConsumi(f, breve) {
  if (f.azzerata) return "riparte da zero al prossimo utilizzo";
  if (!f.azzera) return "";
  return (f.livello === "pieno" ? "riparte " : "si azzera ") + quandoSara(f.azzera, breve);
}

function misuraConsumi(f) {
  const nota = scadenzaConsumi(f, true);
  if (f.usato === null) {
    return `<div class="misura liv-ignoto" title="${esc(f.nome)}: non ancora letto${nota ? ". " + esc(nota[0].toUpperCase() + nota.slice(1)) : ""}">
      <span class="misura-nome">${esc(f.nome)}</span><span class="misura-traccia"></span>
      <span class="misura-valore">${nota ? esc(nota) : "non ancora letto"}</span></div>`;
  }
  const pieno = f.livello === "pieno", avviso = ["attenzione", "critico", "pieno"].includes(f.livello);
  const parole = pieno ? "limite raggiunto" : f.livello === "critico" ? "quasi finito" : f.livello === "attenzione" ? "oltre i tre quarti" : "";
  const titolo = `${f.nome}: ${f.usato}% usato, resta il ${f.resta}%${parole ? " (" + parole + ")" : ""}`
    + (f.azzera ? `. Si azzera ${quandoSara(f.azzera)} (${traQuanto(f.azzera)})` : f.azzerata ? ". Il periodo è finito: riparte da zero al prossimo utilizzo" : "");
  return `<div class="misura liv-${f.livello}" title="${esc(titolo)}">
    <span class="misura-nome">${esc(f.nome)}</span>
    <span class="misura-traccia" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${f.usato}"
          aria-label="${esc(f.nome)}: ${f.usato}% usato${parole ? ", " + parole : ""}"><span style="width:${f.usato}%"></span></span>
    <span class="misura-valore">${avviso ? ICO_ATTENZIONE : ""}${pieno ? "<b>Limite raggiunto</b>" : `<b>${f.usato}%</b> usato`}</span>
    ${nota ? `<span class="misura-azzera">${esc(nota)}</span>` : ""}</div>`;
}

function erroreConsumi(e, lungo = false) {
  if (!e) return "";
  if (e.tipo === "non_collegato") return lungo ? "Claude non è collegato (o l'accesso è scaduto): per leggere i consumi vai in Impostazioni e premi “Collega Claude”." : "Claude non è collegato";
  if (e.tipo === "senza_dati") return lungo ? e.messaggio : "Claude Code non comunica i consumi";
  if (e.tipo === "tempo") return lungo ? "Claude non ha risposto in tempo: riprovo più tardi da solo." : "Claude non ha risposto";
  return lungo ? e.messaggio : "Lettura non riuscita";
}

function disegnaConsumi() {
  const d = CONSUMI.dati, box = document.getElementById("consumi-misure");
  if (!d || !box) return;
  const principali = d.finestre.filter(f => f.id === "five_hour" || f.id === "seven_day");
  let html;
  if (d.letto === null) {
    if (d.in_aggiornamento) html = `<span class="consumi-msg"><span class="rotella-piccola"></span>Leggo i consumi del tuo piano…</span>`;
    else if (d.errore) html = `<span class="consumi-msg avviso-c">${ICO_ATTENZIONE}${esc(erroreConsumi(d.errore))}</span>`
      + (d.errore.tipo === "non_collegato" ? `<a class="consumi-link" href="/impostazioni#ia">Collega Claude</a>` : `<button type="button" class="consumi-link" onclick="apriConsumi(true)">Perché?</button>`);
    else html = `<span class="consumi-msg">Consumi del piano non ancora letti</span><button type="button" class="consumi-link" onclick="aggiornaConsumi(true)">Leggi ora</button>`;
  } else {
    html = principali.map(misuraConsumi).join("");
    if (d.extra_in_uso) html += `<span class="consumi-msg avviso-c" title="Hai finito la quota del piano e stai usando il consumo extra a pagamento. Per non farti spendere, la barra non si aggiorna da sola finché il periodo non si azzera.">${ICO_ATTENZIONE}Consumo extra in uso</span>`;
    else if (d.errore) html += `<span class="consumi-msg avviso-c" title="${esc(erroreConsumi(d.errore, true))}">${ICO_ATTENZIONE}${esc(erroreConsumi(d.errore))}</span>`;
  }
  box.innerHTML = html;
  const eta = document.getElementById("consumi-eta");
  eta.textContent = d.in_aggiornamento ? "aggiorno…" : d.letto === null ? "" : "aggiornato " + faQuanto(d.letto);
  eta.title = d.letto === null ? "" : "Ultima lettura: " + new Date(d.letto * 1000).toLocaleString("it-IT", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
  document.getElementById("consumi-aggiorna").classList.toggle("gira", !!d.in_aggiornamento);
  if (!document.getElementById("consumi-dettagli").classList.contains("nascosto")) disegnaDettagliConsumi();
}

function disegnaDettagliConsumi() {
  const d = CONSUMI.dati, box = document.getElementById("consumi-dettagli");
  const righe = d.finestre.map(f => {
    if (f.usato === null) return `<div class="dett liv-ignoto"><div class="dett-riga"><b>${esc(f.nome)}</b><span>non ancora letto</span></div><div class="misura-traccia"></div></div>`;
    const quando = f.azzerata ? "Il periodo è finito: riparte da zero al prossimo utilizzo."
      : f.azzera ? `${f.livello === "pieno" ? "Riparte" : "Si azzera"} ${quandoSara(f.azzera)} (${traQuanto(f.azzera)}).` : "";
    return `<div class="dett liv-${f.livello}"><div class="dett-riga"><b>${esc(f.nome)}</b>
      <span>${f.livello === "pieno" ? ICO_ATTENZIONE + "<b>limite raggiunto</b>" : `${["attenzione", "critico"].includes(f.livello) ? ICO_ATTENZIONE : ""}<b>${f.usato}%</b> usato · resta il ${f.resta}%`}</span></div>
      <div class="misura-traccia"><span style="width:${f.usato}%"></span></div>${quando ? `<small>${esc(quando)}</small>` : ""}</div>`;
  }).join("");
  const stato = d.letto === null ? (d.in_aggiornamento ? "Sto leggendo i consumi…" : "Non li ho ancora letti.")
    : `Ultima lettura: ${faQuanto(d.letto)}.`;
  const come = d.automatico
    ? `La barra si aggiorna ogni volta che l'app usa Claude e, se l'ultima lettura ha più di ${d.ogni_minuti} minuti, chiedendo a Claude una sola parola (consumo minimo).`
    : "L'aggiornamento automatico è spento: la barra si aggiorna quando l'app usa Claude o quando premi “Aggiorna adesso”.";
  box.innerHTML = `<button type="button" class="chiudi" aria-label="Chiudi" onclick="apriConsumi(false)">×</button>
    <h3>Consumi del tuo piano Claude</h3>
    ${d.errore ? `<div class="avviso giallo">${ICO_ATTENZIONE}<div>${esc(erroreConsumi(d.errore, true))}</div></div>` : ""}
    ${d.extra_in_uso ? `<div class="avviso giallo">${ICO_ATTENZIONE}<div>Hai finito la quota del piano e stai usando il <b>consumo extra a pagamento</b>. Per non farti spendere, la barra non si aggiorna da sola finché il periodo non si azzera.</div></div>` : ""}
    ${righe}
    <p class="consumi-nota">Sono le stesse percentuali che vedi in claude.ai, in Impostazioni → Utilizzo: contano tutto quello che fai con Claude (chat, Claude Code e questa app). Claude comunica la percentuale usata e quando si azzera, non il numero di token.</p>
    <p class="consumi-nota">${esc(stato)} ${esc(come)}</p>
    <div class="azioni-c"><button type="button" class="btn piccolo primario" onclick="aggiornaConsumi(true)" ${d.in_aggiornamento ? "disabled" : ""}>${d.in_aggiornamento ? "Aggiorno…" : "Aggiorna adesso"}</button>
      <a class="btn piccolo leggero" href="/impostazioni#ia">Impostazioni</a></div>`;
}

function apriConsumi(apri) {
  const box = document.getElementById("consumi-dettagli"), b = document.getElementById("consumi-apri");
  const mostra = apri === undefined ? box.classList.contains("nascosto") : apri;
  box.classList.toggle("nascosto", !mostra);
  b.setAttribute("aria-expanded", mostra ? "true" : "false");
  if (mostra) disegnaDettagliConsumi();
}

async function caricaConsumi(daSolo = true) {
  let d;
  try { d = await api("/api/consumi", undefined, "GET"); } catch (e) { return; }
  const finito = CONSUMI.dati && CONSUMI.dati.in_aggiornamento && !d.in_aggiornamento;
  CONSUMI.dati = d;
  disegnaConsumi();
  clearTimeout(CONSUMI.giro);
  if (d.in_aggiornamento) { CONSUMI.giro = setTimeout(() => caricaConsumi(false), 1500); return; }
  if (finito && CONSUMI.manuale) { CONSUMI.manuale = false; toast(d.errore ? erroreConsumi(d.errore, true) : "Consumi aggiornati", d.errore ? 7000 : 2200); }
  if (daSolo && d.da_aggiornare && document.visibilityState === "visible") aggiornaConsumi(false);
}

// forza = chiesto a mano. Da solo parte solo se l'ultima lettura è vecchia e l'app è in primo piano.
async function aggiornaConsumi(forza) {
  if (forza) CONSUMI.manuale = true;
  try { CONSUMI.dati = await api("/api/consumi/aggiorna", { forza: !!forza }); }
  catch (e) { if (forza) toast(e.message, 5000); return; }
  disegnaConsumi();
  clearTimeout(CONSUMI.giro);
  if (CONSUMI.dati.in_aggiornamento) CONSUMI.giro = setTimeout(() => caricaConsumi(false), 1500);
  else if (forza) { CONSUMI.manuale = false; toast("Ho appena letto i consumi: riprova tra qualche secondo"); }
}

function avviaConsumi(iniziale) {
  if (!document.getElementById("consumi")) return;
  CONSUMI.dati = iniziale;
  disegnaConsumi();
  document.getElementById("consumi-apri").onclick = () => apriConsumi();
  document.getElementById("consumi-aggiorna").onclick = () => aggiornaConsumi(true);
  document.addEventListener("keydown", e => { if (e.key === "Escape") apriConsumi(false); });
  document.addEventListener("click", e => {
    if (!e.target.closest("#consumi-dettagli, #consumi")) apriConsumi(false);
  });
  if (iniziale.in_aggiornamento) CONSUMI.giro = setTimeout(() => caricaConsumi(false), 1500);
  else if (iniziale.da_aggiornare && document.visibilityState === "visible") aggiornaConsumi(false);
  setInterval(disegnaConsumi, 30000);                 // "3 min fa" e "tra 2 h" scorrono da soli
  setInterval(() => caricaConsumi(true), 60000);      // rilegge lo stato; a Claude chiede solo se la lettura è vecchia
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") caricaConsumi(true); });
}

// --------------------------------------------------------------------------- //
// Lista «Da studiare»: il segnalibro su schede, pagina articolo e ricerca
// --------------------------------------------------------------------------- //
async function segnaDaStudiare(uid, si) {
  const r = await api("/api/da-studiare", { uid, si });
  document.querySelectorAll(`[data-studiare="${CSS.escape(uid)}"]`).forEach(b => {
    b.setAttribute("aria-pressed", String(r.da_studiare));
    b.title = r.da_studiare ? "Togli da «Da studiare»" : "Metti in «Da studiare»";
  });
  return r;
}

document.addEventListener("click", async e => {
  const b = e.target.closest("button[data-studiare]");  // solo il segnalibro: anche le copertine dello Studio hanno data-studiare
  if (!b) return;
  e.preventDefault(); e.stopPropagation();
  if (b.disabled) return;
  const si = b.getAttribute("aria-pressed") !== "true";
  b.disabled = true;
  try {
    await segnaDaStudiare(b.dataset.studiare, si);
    b.classList.remove("scatta"); void b.offsetWidth; if (si) b.classList.add("scatta");
    toast(si ? "Aggiunto a «Da studiare»" : "Tolto da «Da studiare»");
    document.dispatchEvent(new CustomEvent("da-studiare", { detail: { uid: b.dataset.studiare, si } }));
  } catch (err) { toast(err.message, 5000); }
  b.disabled = false;
}, true);

// Raccolte nella barra a sinistra: ricordo quali famiglie hai chiuso
document.querySelectorAll(".laterale details[data-famiglia]").forEach(d => {
  const k = "famiglia-" + d.dataset.famiglia, v = localStorage.getItem(k);
  if (v !== null) d.open = v === "1";
  if (d.querySelector("a.attivo")) d.open = true;
  d.addEventListener("toggle", () => localStorage.setItem(k, d.open ? "1" : "0"));
});
