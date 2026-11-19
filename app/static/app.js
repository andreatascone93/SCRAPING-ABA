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
  const r = await fetch(url, opz);
  let corpo = null;
  try { corpo = await r.json(); } catch (e) { /* risposta vuota */ }
  if (!r.ok) throw new Error((corpo && (corpo.errore || corpo.detail)) || "Qualcosa non ha funzionato");
  return corpo;
}

// Segue un lavoro lungo e aggiorna una barra di avanzamento
function seguiLavoro(id, box, { indeterminato = false } = {}) {
  box.classList.remove("nascosto");
  box.innerHTML = `<div class="barra ${indeterminato ? "indeterminata" : ""}"><div></div></div><div class="msg">Inizio…</div>`;
  const barra = box.querySelector(".barra div"), msg = box.querySelector(".msg");
  return new Promise((ok, ko) => {
    const giro = async () => {
      try {
        const s = await api(`/api/lavori/${id}`, undefined, "GET");
        barra.style.width = Math.max(4, s.progresso * 100) + "%";
        msg.textContent = s.messaggio || "";
        if (s.stato === "fatto") { box.classList.add("nascosto"); return ok(s.risultato); }
        if (s.stato === "errore") { box.classList.add("nascosto"); return ko(new Error(s.messaggio)); }
        setTimeout(giro, 600);
      } catch (e) { box.classList.add("nascosto"); ko(e); }
    };
    giro();
  });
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
