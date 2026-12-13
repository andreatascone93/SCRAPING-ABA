// Bibliografia come lista di controllo (Studio): stato di ogni lavoro citato e tasto per aggiungerlo.
(() => {
  const radice = document.getElementById("bib");
  const uid = radice.dataset.uid;
  const $ = id => document.getElementById(id);
  let dati = null, filtro = "tutte", inCorso = new Set();

  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  async function api(url, corpo, metodo = "POST") {
    const opz = { method: metodo, headers: {} };
    if (corpo !== undefined) { opz.body = JSON.stringify(corpo); opz.headers["Content-Type"] = "application/json"; }
    let r;
    try { r = await fetch(url, opz); } catch (e) { throw new Error("Non riesco a parlare con Postilla: forse l'app si è chiusa."); }
    let j = null;
    try { j = await r.json(); } catch (e) { /* vuota */ }
    if (!r.ok) throw new Error((j && (j.errore || j.detail)) || "Qualcosa non ha funzionato");
    return j;
  }

  let tAvviso;
  function avviso(testo, ms = 4200) {
    const a = $("avviso");
    $("avviso-t").textContent = testo;
    a.classList.add("su");
    clearTimeout(tAvviso);
    tAvviso = setTimeout(() => a.classList.remove("su"), ms);
  }

  // segue un lavoro lungo del server; `passo(stato)` a ogni giro
  async function segui(jid, passo) {
    for (;;) {
      const s = await api(`/api/lavori/${jid}`, undefined, "GET");
      passo(s);
      if (s.stato === "fatto") return s.risultato;
      if (s.stato === "errore") throw new Error(s.messaggio || "Qualcosa non ha funzionato");
      await new Promise(r => setTimeout(r, 900));
    }
  }

  function autori(v) {
    const a = v.autori || [];
    if (!a.length) return "";
    const cognome = n => String(n).trim().split(/\s+/).pop();
    if (a.length === 1) return String(a[0]);
    if (a.length === 2) return `${cognome(a[0])} e ${cognome(a[1])}`;
    return `${cognome(a[0])} et al.`;
  }

  const ICO = {
    piu: '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
    spunta: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
    doppia: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m2.5 12.5 4.5 4.5 9.5-9.5"/><path d="m11 16 1 1 9.5-9.5"/></svg>',
  };

  function stato(v) {
    if (!v.uid) return "manca";
    if (v.letto) return "letto";
    return v.ha_pdf ? "libreria" : "senzapdf";
  }

  function riga(v, i) {
    const st = stato(v);
    const segno = st === "letto" ? ICO.doppia : (st === "manca" ? "" : ICO.spunta);
    const riconosciuta = v.riconosciuta || v.uid;
    const titolo = v.titolo
      ? `<span class="b-tit">${esc(v.titolo)}</span>`
      : `<span class="b-grezzo">${esc(v.testo)}</span>`;
    const sotto = [autori(v), v.anno, v.rivista ? `<i>${esc(v.rivista)}</i>` : "", v.tipo ? esc(v.tipo) : ""].filter(Boolean).join(" · ");
    let etichette = "";
    if (st === "letto") etichette += '<span class="b-et et-letto">Letto</span>';
    if (st === "libreria") etichette += '<span class="b-et et-lib">In libreria</span>';
    if (st === "senzapdf") etichette += '<span class="b-et et-senza">Senza PDF</span>';
    if (v.da_studiare) etichette += '<span class="b-et et-studiare">Da studiare</span>';
    let azione = "";
    if (inCorso.has(i)) azione = '<span class="b-cerco"><span class="b-giro piccolo" aria-hidden="true"></span>Lo aggiungo…</span>';
    else if (v.uid && v.ha_pdf) azione = `<a class="btn b-apri" href="/studio/${v.uid}">Apri</a>`;
    else if (v.uid) azione = `<a class="btn b-apri" href="/articolo/${v.uid}">Scheda</a>`;
    else if (v.si_puo_aggiungere) azione = `<button type="button" class="btn primario b-agg" data-i="${i}">${ICO.piu}Aggiungi</button>`;
    else azione = '<span class="b-nonlo" title="Non sono riuscito a leggere il titolo di questa voce">Voce non riconosciuta</span>';
    const citazione = v.titolo && v.testo && riconosciuta ? `<details class="b-cit"><summary>Come è citato</summary>${esc(v.testo)}</details>` : "";
    return `<li class="b-voce s-${st}" data-i="${i}">
      <span class="b-check" aria-label="${st === "manca" ? "Non in libreria" : (st === "letto" ? "In libreria e letto" : "In libreria")}">${segno}</span>
      <div class="b-testo">${titolo}${sotto ? `<span class="b-sotto">${sotto}</span>` : ""}${etichette ? `<span class="b-ets">${etichette}</span>` : ""}${citazione}</div>
      <div class="b-az">${azione}</div>
    </li>`;
  }

  function passa(v) {
    if (filtro === "mancano") return !v.uid;
    if (filtro === "in_libreria") return !!v.uid;
    if (filtro === "letti") return v.letto;
    if (filtro === "senza_pdf") return v.uid && !v.ha_pdf;
    return true;
  }

  function disegna() {
    const c = dati.conta;
    document.querySelectorAll("[data-n]").forEach(b => { b.textContent = c[b.dataset.n] ?? 0; });
    document.querySelectorAll(".b-filtri button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.f === filtro)));
    const fonti = { crossref: "Elenco dei riferimenti depositato dalla rivista", pdf: "Letta dal PDF", "pdf+claude": "Letta dal PDF con l'aiuto di Claude" };
    $("b-fonte").textContent = fonti[dati.fonte] || "";
    const aggiungibili = dati.voci.map((v, i) => [v, i]).filter(([v, i]) => v.si_puo_aggiungere && !inCorso.has(i));
    $("b-tutti").hidden = aggiungibili.length < 2;
    $("b-tutti").innerHTML = `${ICO.piu}Aggiungi tutti quelli che mancano (${aggiungibili.length})`;
    const voci = dati.voci.map((v, i) => [v, i]).filter(([v]) => passa(v));
    $("b-lista").innerHTML = voci.map(([v, i]) => riga(v, i)).join("");
    const vuoto = $("b-vuoto");
    vuoto.hidden = voci.length > 0;
    vuoto.textContent = !dati.voci.length
      ? "Non ho trovato la bibliografia di questo articolo: né la rivista l'ha depositata, né riesco a leggerla nel PDF."
      : "Nessun articolo in questo gruppo.";
  }

  async function carica() {
    const d = await api(`/api/bibliografia/${uid}`, undefined, "GET");
    if (!d.pronta) {
      if (d.lavoro) return prepara(d.lavoro);          // la sto già leggendo (anche se avevi chiuso la pagina)
      $("b-attesa").hidden = true; $("b-pronta").hidden = true; $("b-inizia").hidden = false;
      return;
    }
    dati = d;
    $("b-attesa").hidden = true;
    $("b-pronta").hidden = false;
    disegna();
  }

  async function prepara(jid) {
    $("b-inizia").hidden = true;
    $("b-attesa").hidden = false;
    $("b-pronta").hidden = true;
    try {
      if (!jid) jid = (await api(`/api/bibliografia/${uid}/prepara`)).lavoro;
      await segui(jid, s => {
        $("b-msg").textContent = s.messaggio || "Leggo la bibliografia…";
        $("b-prog").style.width = `${Math.round((s.progresso || 0) * 100)}%`;
      });
      await carica();
    } catch (e) {
      $("b-msg").textContent = e.message;
      $("b-attesa").classList.add("errore");
    }
  }

  async function aggiungi(indici) {
    indici.forEach(i => inCorso.add(i));
    disegna();
    const box = $("b-lavoro");
    box.hidden = false;
    $("b-lavoro-t").textContent = indici.length > 1 ? `Aggiungo ${indici.length} articoli e cerco i PDF…` : "Lo aggiungo e cerco il PDF…";
    try {
      const { lavoro } = await api(`/api/bibliografia/${uid}/aggiungi`, { indici });
      const r = await segui(lavoro, s => { if (indici.length > 1 && s.messaggio) $("b-lavoro-t").textContent = s.messaggio; });
      const parti = [];
      if (r.scaricati) parti.push(r.scaricati === 1 ? "1 con il PDF" : `${r.scaricati} con il PDF`);
      if (r.senza_pdf) parti.push(r.senza_pdf === 1 ? "1 senza PDF (da procurare)" : `${r.senza_pdf} senza PDF (da procurare)`);
      if (r.errori) parti.push(`${r.errori} non riusciti`);
      avviso(parti.length ? `In libreria: ${parti.join(", ")}.` : "Fatto.");
    } catch (e) {
      avviso(e.message, 6000);
    } finally {
      indici.forEach(i => inCorso.delete(i));
      if (!inCorso.size) box.hidden = true;
      await carica();
    }
  }

  document.addEventListener("click", e => {
    const f = e.target.closest(".b-filtri button");
    if (f) { filtro = f.dataset.f; disegna(); return; }
    const b = e.target.closest(".b-agg");
    if (b) { aggiungi([Number(b.dataset.i)]); return; }
    if (e.target.closest("#b-tutti")) {
      const indici = dati.voci.map((v, i) => [v, i]).filter(([v, i]) => v.si_puo_aggiungere && !inCorso.has(i)).map(([, i]) => i);
      if (indici.length) aggiungi(indici);
      return;
    }
    if (e.target.closest("#b-leggi")) { prepara(); return; }
    if (e.target.closest("#b-rileggi")) {
      api(`/api/bibliografia/${uid}/prepara`).then(d => prepara(d.lavoro)).catch(err => avviso(err.message));
    }
  });

  carica().catch(e => { $("b-attesa").hidden = false; $("b-msg").textContent = e.message; });
})();
