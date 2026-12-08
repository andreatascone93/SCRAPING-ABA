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
  catch (e) { throw new Error("Non riesco a parlare con ABA Libreria: forse l'app si è chiusa. Riaprila e riprova."); }
  let corpo = null;
  try { corpo = await r.json(); } catch (e) { /* risposta vuota */ }
  if (!r.ok) {
    const err = new Error((corpo && (corpo.errore || corpo.detail)) || "Qualcosa non ha funzionato");
    if (corpo && corpo.dettaglio) err.dettaglio = corpo.dettaglio;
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
    const fine = () => { box.classList.add("nascosto"); segnaNotificato(id); setTimeout(controllaAttivita, 150); };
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
const ATTIVITA = { timer: null, avviata: false };
const TIPI_AVVISO = ["riassunto", "traduzione", "scheda", "domanda"];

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
    <div class="azioni-n">${link}<a class="btn piccolo leggero" href="/elaborazioni#registro">Registro</a></div></div>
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

function tinta(t) { // stessa idea del server: colore stabile per un tag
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
