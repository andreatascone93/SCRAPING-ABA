// Divulgazione · Metricool (22/12/2026): mandare un post approvato e con una data a Metricool, che lo pubblica
// su Instagram all'ora scelta. Le slide le disegna questa pagina (carosello.js) e le passa a Postilla in JPEG.
// Niente parte da solo: ogni invio passa dal riquadro di conferma qui sotto.
window.Metricool = (() => {
const profilo = () => (window.DIVULGA || {}).profilo || "";

function riquadro(html) {
  const d = document.createElement("dialog");
  d.className = "dialogo largo mc-dialogo";
  d.innerHTML = html;
  document.body.appendChild(d);
  d.showModal();
  d.addEventListener("close", () => d.remove());
  return d;
}

// Il riquadro di conferma: cosa esce, quando, e l'ora (che si può ancora scegliere o cambiare).
function conferma(r, n) {
  return new Promise(ok => {
    const d = riquadro(`<form method="dialog">
      <h3>${r.gia ? "Aggiorno il post su Metricool" : "Mando il post a Metricool"}</h3>
      <p><b>${esc(r.post.gancio || "Senza titolo")}</b></p>
      <p>${n} slide con la didascalia, su Instagram${r.instagram ? ` <b>@${esc(r.instagram)}</b>` : ""}. Esce <b>${esc(r.giorno)}</b> all'ora scelta qui sotto: lo pubblica Metricool da solo, anche a Mac spento.</p>
      <div class="campo mc-ora"><label for="mc-ora">Ora di uscita</label><input type="time" id="mc-ora" step="300" value="${esc(r.ora)}" required></div>
      <p class="muto piccolo">Per arrivare a Metricool le slide passano da un sito di passaggio, dove restano un'ora a un indirizzo che conosce solo Metricool. Poi Metricool usa le sue copie.</p>
      <div class="piede-dialogo">
        <button class="btn leggero" value="annulla" type="submit" formnovalidate>Annulla</button>
        <button class="btn primario" value="ok" type="submit">${r.gia ? "Aggiorna" : "Programma"}</button></div></form>`);
    d.addEventListener("close", () => ok(d.returnValue === "ok" ? d.querySelector("#mc-ora").value : null));
  });
}

function barra() {
  let b = document.getElementById("mc-av");
  if (!b) {
    b = document.createElement("div");
    b.id = "mc-av"; b.className = "avanzamento nascosto mc-av";
    (document.querySelector(".mc-riga") || document.querySelector(".dv-schede") || document.body).after(b);
  }
  return b;
}

async function manda(sid, pid, tasto, prima) {
  if (tasto) tasto.disabled = true;
  try {
    if (prima) await prima();
    const r = await api(`/api/metricool/${sid}/${pid}/prima`, {});
    await window.Carosello.pronto;
    const n = window.Carosello.elencoSlide(r.post).length;
    const ora = await conferma(r, n);
    if (!ora) return;
    const files = await window.Carosello.immagini(r.post, "image/jpeg");
    const fd = new FormData();
    files.forEach(f => fd.append("slide", f));
    fd.append("ora", ora);
    const l = await api(`/api/metricool/${sid}/${pid}/manda`, fd);
    const esito = await seguiLavoro(l.lavoro, barra(), { suggerimento: "Ci vuole meno di un minuto." });
    toast((esito && esito.messaggio) || "Programmato su Metricool", 5000);
    setTimeout(() => location.reload(), 1200);
  } catch (e) { toast(e.message, 8000); }
  finally { if (tasto) tasto.disabled = false; }
}

async function semplice(url, messaggio, tasto) {
  if (tasto) tasto.disabled = true;
  try { const r = await api(url, {}); toast((r && r.messaggio) || messaggio, 4000); setTimeout(() => location.reload(), 900); }
  catch (e) { toast(e.message, 8000); if (tasto) tasto.disabled = false; }
}
const ferma = (sid, pid, tasto) => {
  if (!confirm("Fermo il post su Metricool? Là diventa una bozza e non esce. In Postilla resta com'è.")) return;
  return semplice(`/api/metricool/${sid}/${pid}/ferma`, "Fermato su Metricool", tasto);
};
const sposta = (sid, pid, tasto) => semplice(`/api/metricool/${sid}/${pid}/sposta`, "Spostato anche su Metricool", tasto);
const dimentica = (sid, pid, tasto) => {
  if (!confirm("Postilla dimentica che questo post è stato mandato a Metricool, senza toccare niente là. Se su Metricool è ancora in programma, uscirà lo stesso. Procedo?")) return;
  return semplice(`/api/metricool/${sid}/${pid}/dimentica`, "Scollegato da Metricool", tasto);
};

// Ogni tanto chiedo a Metricool se i post mandati sono usciti: così diventano «Pubblicato» da soli.
async function controlla() {
  try { const r = await api("/api/metricool/controlla", {}); if (r && r.cambiati) location.reload(); } catch (e) { /* non è urgente */ }
}

// La riga «Metricool» nel banco del post
document.addEventListener("click", e => {
  const b = e.target.closest("[data-mc]");
  if (!b) return;
  const riga = b.closest("[data-mc-sid]");
  if (!riga) return;
  const sid = riga.dataset.mcSid, pid = riga.dataset.mcPid, prima = window.Metricool.primaDiMandare;
  if (b.dataset.mc === "manda") manda(sid, pid, b, prima);
  else if (b.dataset.mc === "ferma") ferma(sid, pid, b);
  else if (b.dataset.mc === "sposta") sposta(sid, pid, b);
  else if (b.dataset.mc === "dimentica") dimentica(sid, pid, b);
});

// La parte «Metricool» delle impostazioni della Divulgazione
function impostazioni() {
  const box = document.getElementById("mc-impostazioni");
  if (!box) return;
  const su = (id, fn) => { const el = document.getElementById(id); if (el) el.addEventListener("click", () => fn(el)); };
  su("mc-collega", async el => {
    el.disabled = true;
    try {
      await api("/api/metricool/collega", {});
      box.querySelector(".mc-attesa").classList.remove("nascosto");
      const giro = setInterval(async () => {
        try { const s = await api("/api/metricool/stato", undefined, "GET"); if (s.collegato || s.da_scegliere) { clearInterval(giro); location.reload(); } }
        catch (er) { /* riprovo al prossimo giro */ }
      }, 2500);
    } catch (e) { toast(e.message, 8000); el.disabled = false; }
  });
  su("mc-scollega", async el => {
    if (!confirm("Scollego Metricool da Postilla? I post già programmati su Metricool restano in programma.")) return;
    try { await api("/api/metricool/scollega", {}); location.reload(); } catch (e) { toast(e.message, 6000); }
  });
  su("mc-prova", async el => {
    el.disabled = true;
    try { const s = await api("/api/metricool/prova", {}); toast(s.collegato ? `Funziona: profilo @${s.instagram}` : "Collegato, ma scegli il profilo", 5000); setTimeout(() => location.reload(), 1200); }
    catch (e) { toast(e.message, 8000); el.disabled = false; }
  });
  box.querySelectorAll("[data-mc-marca]").forEach(b => b.addEventListener("click", async () => {
    try { await api("/api/metricool/marca", { id: b.dataset.mcMarca }); location.reload(); } catch (e) { toast(e.message, 6000); }
  }));
}
impostazioni();

return { manda, ferma, sposta, dimentica, controlla, primaDiMandare: null };
})();
