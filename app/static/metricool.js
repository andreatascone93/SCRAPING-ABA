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
      <p class="muto piccolo">Per arrivare a Metricool le slide partono da questo Mac, a un indirizzo che conosce solo Metricool e che resta aperto solo per l'invio. Se dal Mac non si riesce, passano da un sito di passaggio. Poi Metricool usa le sue copie.</p>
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
    const esito = await seguiLavoro(l.lavoro, barra(), { suggerimento: "Ci vogliono uno o due minuti." });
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

// ------------------------------------------------------------------ reel e storie (pagina «Reel e storie»)
// Hanno una data loro, scelta qui: il reel parte dal video già esportato, le storie le disegna la pagina.
function quando(titolo, testo, r, extra = "") {
  return new Promise(ok => {
    const domani = new Date(Date.now() + 864e5).toISOString().slice(0, 10), oggi = new Date().toISOString().slice(0, 10);
    const d = riquadro(`<form method="dialog">
      <h3>${esc(titolo)}</h3>
      <p>${testo}</p>
      ${extra}
      <div class="mc-quando">
        <div class="campo"><label for="mc-giorno">Giorno</label><input type="date" id="mc-giorno" min="${oggi}" value="${esc(r.giorno_post && r.giorno_post >= oggi ? r.giorno_post : domani)}" required></div>
        <div class="campo"><label for="mc-ora">Ora di uscita</label><input type="time" id="mc-ora" step="300" value="${esc(r.ora_post || "")}" required></div>
      </div>
      <p class="muto piccolo">Per arrivare a Metricool i file partono da questo Mac, a un indirizzo che conosce solo Metricool e che resta aperto solo per l'invio. Se dal Mac non si riesce, passano da un sito di passaggio. Poi Metricool usa le sue copie.</p>
      <div class="piede-dialogo">
        <button class="btn leggero" value="annulla" type="submit" formnovalidate>Annulla</button>
        <button class="btn primario" value="ok" type="submit">Programma</button></div></form>`);
    d.addEventListener("close", () => ok(d.returnValue === "ok" ? { giorno: d.querySelector("#mc-giorno").value, ora: d.querySelector("#mc-ora").value,
      scelte: [...d.querySelectorAll('[name="mc-storia"]:checked')].map(x => x.value), daSolo: !d.querySelector("#mc-da-solo") || d.querySelector("#mc-da-solo").checked } : null));
  });
}

function ricava() {
  const box = document.getElementById("mc-ricava");
  if (!box) return;
  const sid = box.dataset.mcSid, pid = box.dataset.mcPid, base = `/api/metricool/${sid}/${pid}`;
  const av = () => { let b = document.getElementById("mc-av"); if (!b) { b = document.createElement("div"); b.id = "mc-av"; b.className = "avanzamento nascosto mc-av"; box.after(b); } return b; };
  const segno = st => st ? `<span class="badge mc-stato" data-mc-stato="${esc(st.stato === "superato" ? "da_aggiornare" : st.stato)}">${esc(st.nome)}</span>` : "";
  const tasto = (azione, testo, classe = "", altro = "") => `<button type="button" class="btn piccolo ${classe}" data-mc-r="${azione}" ${altro}>${esc(testo)}</button>`;
  const dopo = st => (st.link && st.stato !== "pubblicato" ? `<a class="btn piccolo leggero" href="${esc(st.link)}" target="_blank" rel="noopener">Apri in Metricool</a>` : "")
    + (st.stato === "pubblicato" && st.pubblico ? `<a class="btn piccolo leggero" href="${esc(st.pubblico)}" target="_blank" rel="noopener">Vedi su Instagram</a>` : "");
  let R = null;

  async function carica() {
    try { R = await api(base + "/altri", undefined, "GET"); } catch (e) { return; }
    box.classList.toggle("nascosto", !R.collegato);
    if (!R.collegato) return;
    const st = R.reel.stato, vivo = st && ["programmato", "superato"].includes(st.stato);
    let reel;
    if (!R.approvato) reel = `<span class="mc-testo">Per mandare reel e storie a Metricool il post va prima approvato.</span>`;
    else if (!R.reel.video && !st) reel = `<span class="mc-testo">Reel: quando il video è esportato, da qui si manda a Metricool.</span>`;
    else reel = `<b>Reel</b>${segno(st)}<span class="mc-testo">${
        !st ? (R.reel.vecchio ? "Il video salvato è di un copione precedente: conviene esportarlo di nuovo prima di mandarlo." : "Il video è pronto.")
        : st.stato === "programmato" ? `Esce ${esc(st.a_parole)}: lo pubblica Metricool da solo.`
        : st.stato === "superato" ? `Il video è stato esportato di nuovo dopo l'invio: su Metricool c'è quello di prima (esce ${esc(st.a_parole)}).`
        : st.stato === "pubblicato" ? `Uscito ${esc(st.a_parole)}.`
        : st.stato === "fermo" ? "Su Metricool è una bozza: non esce."
        : st.stato === "errore" ? `Metricool non è riuscito a pubblicarlo${st.errore ? ` (${esc(st.errore)})` : ""}.` : "Su Metricool non c'è più."}</span>
      <span class="mc-tasti">${R.reel.video && (!st || st.stato !== "programmato") && (!st || st.stato !== "pubblicato") ? tasto("reel", !st ? "Manda il reel a Metricool" : st.stato === "superato" ? "Aggiorna su Metricool" : "Manda di nuovo", "primario") : ""}
        ${vivo ? tasto("ferma", "Ferma su Metricool", "leggero", `data-cosa="reel"`) : ""}${st ? dopo(st) : ""}
        ${st && st.stato !== "pubblicato" ? `<button type="button" class="mc-piccolo" data-mc-r="dimentica" data-cosa="reel">Scollega da Metricool</button>` : ""}</span>`;
    const nomi = window.RicavaStorie ? window.RicavaStorie.elenco() : [];
    const mandate = nomi.filter(n => R.storie[n.id]);
    const storie = !R.approvato ? "" : `<div class="mc-ricava-riga"><b>Storie</b><span class="mc-testo">${
        !nomi.length ? "Quando ci sono delle storie, da qui si mandano a Metricool." : mandate.length ? "" : `${nomi.length} ${nomi.length === 1 ? "storia pronta" : "storie pronte"}.`}
        ${mandate.map(n => { const s = R.storie[n.id], viva = ["programmato", "superato"].includes(s.stato);
          return `<span class="mc-storia">${esc(n.nome)} ${segno(s)} <span class="muto">${esc(s.a_parole)}${s.da_solo ? "" : " · con notifica"}</span>${viva ? ` <button type="button" class="mc-piccolo" data-mc-r="ferma" data-cosa="storia:${esc(n.id)}">ferma</button>` : ""}</span>`; }).join("")}</span>
      <span class="mc-tasti">${nomi.length ? tasto("storie", "Manda le storie a Metricool…", mandate.length ? "" : "primario") : ""}</span></div>`;
    box.innerHTML = `<span class="mc-marchio">Metricool</span><div class="mc-ricava-righe"><div class="mc-ricava-riga">${reel}</div>${storie}</div>`;
  }

  async function segui(l) {
    const esito = await seguiLavoro(l.lavoro, av(), { suggerimento: "Ci vogliono uno o due minuti." });
    toast((esito && esito.messaggio) || "Programmato su Metricool", 6000);
  }
  async function mandaReel(b) {
    const q = await quando("Mando il reel a Metricool", `<b>${esc(R.titolo || "Reel")}</b><br>Il video${R.reel.durata ? ` di ${Math.round(R.reel.durata)} secondi` : ""}, con la copertina e la didascalia del post, su Instagram${R.instagram ? ` <b>@${esc(R.instagram)}</b>` : ""}. Lo pubblica Metricool da solo, anche a Mac spento.`, R);
    if (!q) return;
    b.disabled = true;
    try { await segui(await api(base + "/reel/manda", { giorno: q.giorno, ora: q.ora })); } catch (e) { toast(e.message, 9000); }
    carica();
  }
  async function mandaStorie(b) {
    const S = window.RicavaStorie, nomi = S.elenco();
    const elenco = `<div class="mc-scelte">${nomi.map(n => { const s = R.storie[n.id], gia = s && ["programmato", "pubblicato"].includes(s.stato);
      return `<label class="spunta"><input type="checkbox" name="mc-storia" value="${esc(n.id)}" ${gia ? "" : "checked"}><span>${esc(n.nome)}${s ? ` <span class="muto piccolo">(${esc(s.nome.toLowerCase())})</span>` : ""}</span></label>`; }).join("")}</div>
      <label class="spunta"><input type="checkbox" id="mc-da-solo" checked><span>Le pubblica Metricool da solo <span class="muto piccolo">(senza la spunta ti manda una notifica sul telefono e le pubblichi tu: serve per aggiungere sondaggi o link)</span></span></label>`;
    const q = await quando("Mando le storie a Metricool", `Ogni storia scelta esce su Instagram${R.instagram ? ` <b>@${esc(R.instagram)}</b>` : ""} come una storia a sé, a un minuto l'una dall'altra a partire dall'ora scelta. Al massimo 6 per volta.`, R, elenco);
    if (!q) return;
    const scelte = q.scelte, daSolo = q.daSolo;
    if (!scelte.length) return toast("Nessuna storia scelta");
    b.disabled = true;
    try {
      await S.salva();
      const fd = new FormData();
      for (const id of scelte) { fd.append("id", id); fd.append("storia", new File([await S.jpeg(id)], `storia-${id}.jpg`, { type: "image/jpeg" })); }
      fd.append("giorno", q.giorno); fd.append("ora", q.ora); fd.append("da_solo", daSolo ? "1" : "0");
      await segui(await api(base + "/storie/manda", fd));
    } catch (e) { toast(e.message, 9000); }
    carica();
  }
  box.addEventListener("click", async e => {
    const b = e.target.closest("[data-mc-r]");
    if (!b || !R) return;
    const a = b.dataset.mcR, cosa = b.dataset.cosa;
    if (a === "reel") return mandaReel(b);
    if (a === "storie") return mandaStorie(b);
    if (a === "ferma" && !confirm("Lo fermo su Metricool? Là diventa una bozza e non esce.")) return;
    if (a === "dimentica" && !confirm("Postilla dimentica l'invio, senza toccare niente su Metricool. Se là è ancora in programma, uscirà lo stesso. Procedo?")) return;
    b.disabled = true;
    try { const r = await api(`${base}/altro/${a}`, { cosa }); if (r && r.messaggio) toast(r.messaggio, 4000); } catch (er) { toast(er.message, 8000); }
    carica();
  });
  // lo stato si rilegge quando la pagina cambia qualcosa che conta: video esportato, storie aggiunte o tolte
  let giro = null;
  new MutationObserver(() => { clearTimeout(giro); giro = setTimeout(carica, 600); })
    .observe(document.querySelector("#v-video") || box, { childList: true });
  const elenco = document.querySelector("#v-st-elenco");
  if (elenco) new MutationObserver(() => { clearTimeout(giro); giro = setTimeout(carica, 600); }).observe(elenco, { childList: true });
  carica();
  api("/api/metricool/controlla", {}).then(r => { if (r && r.cambiati) carica(); }).catch(() => {});
}
ricava();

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
