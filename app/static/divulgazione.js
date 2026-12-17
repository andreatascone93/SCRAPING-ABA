// Divulgazione: la settimana del piano editoriale. Il disegno delle slide è in carosello.js.
(() => {
const D = window.DIVULGA;
const { anteprima, esporta, NOMI_VISIVI } = window.Carosello;

// ---------------------------------------------------------------- pagina
async function segui(jid, box) {
  try { await seguiLavoro(jid, box, { suggerimento: "Puoi cambiare pagina: ti avviso quando ha finito." }); location.reload(); }
  catch (e) { toast(e.message, 6000); }
}

const btnPrepara = document.getElementById("d-prepara");
if (btnPrepara) btnPrepara.addEventListener("click", async () => {
  if (btnPrepara.dataset.rifai && !confirm("Claude riscrive tutte le bozze di questa settimana (i post approvati restano) e le tue modifiche alle bozze andranno perse. Procedo?")) return;
  if (btnPrepara.dataset.solo && !confirm("Claude scrive tutti i post ancora vuoti, scegliendo da solo articoli e temi (le indicazioni scritte nei riquadri non contano). Procedo?")) return;
  btnPrepara.disabled = true;
  try { const r = await api("/api/divulgazione/prepara", { settimana: D.sid, solo_da_scrivere: !!btnPrepara.dataset.solo }); await segui(r.lavoro, document.getElementById("d-av")); }
  catch (e) { toast(e.message, 6000); }
  btnPrepara.disabled = false;
});
const btnImposta = document.getElementById("d-imposta");
if (btnImposta) btnImposta.addEventListener("click", async () => {
  btnImposta.disabled = true;
  try { await api("/api/divulgazione/imposta", { settimana: D.sid }); location.reload(); }
  catch (e) { toast(e.message, 6000); btnImposta.disabled = false; }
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

// Editor delle voci di una settimana (piano fisso o una settimana del calendario). Una voce può essere una serie.
function editorVoci(box, voci, aggiungi) {
  const valTipo = v => v.tipo === "serie" ? `serie:${v.serie}` : v.tipo;
  const disegna = () => {
    box.innerHTML = voci.map((v, i) => `
    <div class="d-piano-riga" data-i="${i}">
      <span class="d-slide-num">${i + 1}</span>
      <select data-k="giorno" aria-label="Giorno">${D.giorni.map((g, k) => `<option value="${k}" ${k === v.giorno ? "selected" : ""}>${g[0].toUpperCase() + g.slice(1)}</option>`).join("")}</select>
      <select data-k="tipo" aria-label="Tipo di post">
        <optgroup label="Formati">${Object.entries(D.tipi).map(([k, t]) => `<option value="${k}" ${k === valTipo(v) ? "selected" : ""}>${t}</option>`).join("")}</optgroup>
        ${D.serie.length ? `<optgroup label="Le tue serie (episodio successivo)">${D.serie.map(x => `<option value="serie:${x.id}" ${`serie:${x.id}` === valTipo(v) ? "selected" : ""}>Serie · ${esc(x.nome)}</option>`).join("")}</optgroup>` : ""}
      </select>
      ${v.tipo === "serie" ? `<span class="d-piano-vuoto muto piccolo">${esc(D.nomi_rubriche[(D.serie.find(x => x.id === v.serie) || {}).rubrica] || "")}</span>`
        : D.fonti[v.tipo] === "gruppo" ? `<select data-k="argomento" aria-label="Argomento">${opzioniArgomento(v.argomento, true)}</select>`
        : ["tema", "procedura"].includes(D.fonti[v.tipo]) ? `<input type="text" data-k="argomento" value="${esc(v.argomento || "")}" placeholder="Tema (vuoto: lo sceglie Claude)" aria-label="Tema">`
        : `<span class="d-piano-vuoto"></span>`}
      <button type="button" class="d-piano-via" title="Togli" aria-label="Togli" ${voci.length < 2 ? "disabled" : ""}>×</button>
    </div>`).join("");
  };
  disegna();
  box.addEventListener("input", e => {
    if (e.target.tagName !== "INPUT") return;
    voci[+e.target.closest(".d-piano-riga").dataset.i].argomento = e.target.value;
  });
  box.addEventListener("change", e => {
    if (e.target.tagName === "INPUT") return;
    const r = e.target.closest(".d-piano-riga"); if (!r) return;
    const v = voci[+r.dataset.i], k = e.target.dataset.k;
    if (k === "giorno") v.giorno = +e.target.value;
    else if (k === "tipo") {
      const [t, id] = e.target.value.split(":");
      v.tipo = t; v.argomento = ""; if (t === "serie") v.serie = id; else delete v.serie;
      disegna();
    } else v[k] = e.target.value;
  });
  box.addEventListener("click", e => {
    if (!e.target.closest(".d-piano-via")) return;
    voci.splice(+e.target.closest(".d-piano-riga").dataset.i, 1); disegna();
  });
  if (aggiungi) aggiungi.addEventListener("click", () => {
    if (voci.length >= 7) return toast("Al massimo 7 post a settimana");
    const liberi = [0, 1, 2, 3, 4, 5, 6].filter(g => !voci.some(v => v.giorno === g));
    voci.push({ giorno: liberi[0] ?? 0, tipo: "singolo", argomento: "" }); disegna();
  });
  return voci;
}
const piano = editorVoci(document.getElementById("p-piano"), D.piano.map(v => ({ ...v })), document.getElementById("p-piano-aggiungi"));

// ---------------------------------------------------------------- linea editoriale: serie
const STATI_EP = { pubblicato: "pubblicato", approvato: "approvato", bozza: "bozza", da_scrivere: "in calendario" };
function schedaSerie(x) {
  const el = document.createElement("details");
  el.className = "d-serie";
  if (!x.id) el.open = true;
  const n = (x.episodi || []).length, fatti = (x.stati || []).filter(Boolean).length;
  el.innerHTML = `
    <summary><b>${esc(x.nome || "Nuova serie")}</b>${x.id ? ` <span class="muto">· ${esc(x.formato || D.nomi_rubriche[x.rubrica] || "")} · ${n} episodi${fatti ? `, ${fatti} già in calendario o scritti` : ""}${x.pubblicati ? `, ${x.pubblicati} pubblicati` : ""}</span>` : ""}</summary>
    <div class="d-serie-testa">
      <input type="text" class="s-nome" value="${esc(x.nome || "")}" placeholder="Nome della serie (per esempio Operanti verbali)" aria-label="Nome della serie">
      <select class="s-formato" aria-label="Formato">${D.formati.map(k => `<option value="${k}" ${k === x.rubrica ? "selected" : ""}>${esc(D.nomi_rubriche[k])}</option>`).join("")}</select>
    </div>
    <input type="text" class="s-desc" value="${esc(x.descrizione || "")}" placeholder="Di cosa parla, in una frase (facoltativo: aiuta Claude)" aria-label="Descrizione">
    <div class="d-serie-corpo">
      <label class="d-campo">Episodi, uno per riga, in ordine
        <textarea class="s-episodi" rows="6" placeholder="Mand (richiesta)&#10;Tatto (tact)&#10;Ecoico&#10;Intraverbale">${esc((x.episodi || []).join("\n"))}</textarea></label>
      <div class="d-serie-stato">${(x.episodi || []).length ? (x.episodi || []).map((e, i) => `<div><span class="d-ep-n">${i + 1}</span> ${esc(e)}${x.stati && x.stati[i] ? ` <span class="badge b-neutro">${STATI_EP[x.stati[i]] || x.stati[i]}</span>` : ""}</div>`).join("") : `<span class="muto piccolo">Ancora nessun episodio: scrivili tu o falli proporre a Claude.</span>`}</div>
    </div>
    <div class="d-serie-tasti">
      <button type="button" class="btn piccolo primario s-salva">${'Salva la serie'}</button>
      <button type="button" class="btn piccolo s-proponi">Fai proporre gli episodi a Claude</button>
      ${x.id ? `<button type="button" class="btn piccolo leggero rosso s-elimina">Elimina</button>` : ""}
    </div>
    <div class="avanzamento nascosto s-av"></div>`;
  const dati = () => ({ id: x.id || "", nome: el.querySelector(".s-nome").value, rubrica: el.querySelector(".s-formato").value,
    descrizione: el.querySelector(".s-desc").value, episodi: el.querySelector(".s-episodi").value.split("\n") });
  el.querySelector(".s-salva").addEventListener("click", async () => {
    try { await api("/api/divulgazione/serie", dati()); location.href = `/divulgazione?s=${D.sid}&linea=1`; } catch (e) { toast(e.message, 5000); }
  });
  el.querySelector(".s-proponi").addEventListener("click", async () => {
    const d = dati();
    if (!d.nome.trim()) return toast("Scrivi prima il nome della serie");
    const b = el.querySelector(".s-proponi"); b.disabled = true;
    try {
      const r = await api("/api/divulgazione/serie-proponi", d);
      const esito = await seguiLavoro(r.lavoro, el.querySelector(".s-av"));
      const ris = esito;
      if (ris && ris.episodi) {
        el.querySelector(".s-episodi").value = ris.episodi.join("\n");
        if (ris.descrizione && !el.querySelector(".s-desc").value) el.querySelector(".s-desc").value = ris.descrizione;
        toast("Episodi proposti: correggili come vuoi, poi «Salva la serie»", 6000);
      }
    } catch (e) { toast(e.message, 6000); }
    b.disabled = false;
  });
  const elim = el.querySelector(".s-elimina");
  if (elim) elim.addEventListener("click", async () => {
    if (!confirm(`Elimino la serie «${x.nome}»? I post già scritti restano; la serie sparisce dal piano e dal calendario.`)) return;
    try { await api(`/api/divulgazione/serie/${x.id}/elimina`, {}); location.href = `/divulgazione?s=${D.sid}&linea=1`; } catch (e) { toast(e.message, 5000); }
  });
  return el;
}
const boxSerie = document.getElementById("l-serie");
D.serie.forEach(x => boxSerie.appendChild(schedaSerie(x)));
document.getElementById("l-serie-nuova").addEventListener("click", e => {
  const el = schedaSerie({ rubrica: "glossario", episodi: [] });
  boxSerie.appendChild(el); el.querySelector(".s-nome").focus(); e.target.hidden = true;
});

// ---------------------------------------------------------------- linea editoriale: calendario
const boxCal = document.getElementById("l-calendario");
boxCal.innerHTML = D.calendario.map((w, k) => `
  <div class="d-sett ${w.personalizzata ? "personalizzata" : ""}" data-k="${k}">
    <div class="d-sett-testa">
      <a href="/divulgazione?s=${w.id}" class="d-sett-nome">${esc(w.etichetta)}</a>
      ${w.preparata ? `<span class="badge b-pdf">Preparata</span>` : w.personalizzata ? `<span class="badge d-rubrica">Settimana su misura</span>` : `<span class="badge b-neutro">Piano fisso</span>`}
      <span class="d-spazio"></span>
      ${w.preparata ? "" : `<button type="button" class="btn piccolo leggero c-modifica">Cambia questa settimana</button>`}
      ${w.personalizzata && !w.preparata ? `<button type="button" class="btn piccolo leggero c-fisso">Torna al piano fisso</button>` : ""}
    </div>
    <ul class="d-sett-voci">${w.voci.map(v => `<li><b>${esc(v.quando)}</b> ${esc(v.testo)}</li>`).join("")}</ul>
    <div class="d-sett-editor" hidden></div>
  </div>`).join("");
boxCal.addEventListener("click", async e => {
  const w = e.target.closest(".d-sett"); if (!w) return;
  const sett = D.calendario[+w.dataset.k];
  if (e.target.closest(".c-fisso")) {
    try { await api("/api/divulgazione/calendario", { settimana: sett.id, piano: null }); location.href = `/divulgazione?s=${D.sid}&linea=1`; } catch (er) { toast(er.message, 5000); }
  } else if (e.target.closest(".c-modifica")) {
    const ed = w.querySelector(".d-sett-editor");
    if (!ed.hidden) { ed.hidden = true; return; }
    ed.hidden = false;
    ed.innerHTML = `<div class="d-piano"></div>
      <div class="d-serie-tasti"><button type="button" class="btn piccolo leggero c-agg">+ Aggiungi un post</button>
      <button type="button" class="btn piccolo primario c-salva">Salva questa settimana</button></div>`;
    const voci = editorVoci(ed.querySelector(".d-piano"), sett.piano.map(v => ({ ...v })), ed.querySelector(".c-agg"));
    ed.querySelector(".c-salva").addEventListener("click", async () => {
      try { await api("/api/divulgazione/calendario", { settimana: sett.id, piano: voci }); location.href = `/divulgazione?s=${D.sid}&linea=1`; }
      catch (er) { toast(er.message, 5000); }
    });
  }
});

document.getElementById("p-salva").addEventListener("click", async () => {
  try {
    await api("/api/divulgazione/preferenze", { profilo: document.getElementById("p-profilo").value,
      pubblico: document.getElementById("p-pubblico").value, auto: document.getElementById("p-auto").checked, piano });
    toast("Piano salvato: vale dalla prossima preparazione"); setTimeout(() => location.reload(), 900);
  } catch (e) { toast(e.message, 5000); }
});

const btnMaster = document.getElementById("p-master");
if (btnMaster) btnMaster.addEventListener("click", async () => {
  try { await api("/api/divulgazione/master/apri", {}); toast("Cartella aperta nel Finder: mettici le slide e ricarica la pagina", 5000); }
  catch (e) { toast(window.__sulMac === false ? "La cartella si apre solo dal Mac" : e.message, 5000); }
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

// ---------------------------------------------------------------- post in più: una rubrica
const selRub = document.querySelector("#d-nuovo .d-rubrica-sel"), argRub = document.querySelector("#d-nuovo .d-rubrica-arg");
const btnRub = document.getElementById("r-crea");
const temaRub = () => { argRub.hidden = !selRub.selectedOptions[0]?.dataset.tema; };
selRub.addEventListener("change", temaRub); temaRub();
btnRub.addEventListener("click", async () => {
  btnRub.disabled = true;
  try {
    const r = await api("/api/divulgazione/rubrica", { settimana: D.sid, rubrica: selRub.value, argomento: argRub.hidden ? "" : argRub.value });
    await segui(r.lavoro, document.getElementById("d-av"));
  } catch (err) { toast(err.message, 6000); }
  btnRub.disabled = false;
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
    const ind = box.closest(".d-post")?.querySelector(".d-slot-indicazioni")?.value || "";
    try { const r = await api("/api/divulgazione/scelti", { settimana: D.sid, uids: [...scelti.keys()], sostituisci: box.dataset.sostituisci || "", indicazioni: ind }); await segui(r.lavoro, av); }
    catch (e) { toast(e.message, 6000); }
    btn.disabled = false;
  });
  cerca();
}
document.querySelectorAll(".d-scegli").forEach(sceglitore);

// ---------------------------------------------------------------- un posto vuoto del piano: una delle bozze
document.querySelectorAll(".d-usa-bozza").forEach(box => {
  const sel = box.querySelector("select"), btn = box.querySelector("button");
  btn.addEventListener("click", async () => {
    if (!sel.value) return toast("Scegli prima una bozza");
    btn.disabled = true;
    try { await api("/api/bozze/programma", { post: sel.value, settimana: D.sid, al_posto_di: box.dataset.pid }); location.reload(); }
    catch (e) { toast(e.message, 5000); btn.disabled = false; }
  });
});

// ---------------------------------------------------------------- un post vuoto del piano: lo scrive Claude
document.querySelectorAll(".d-vuoto").forEach(sez => {
  const arg = sez.querySelector(".d-slot-argomento");
  if (arg) arg.innerHTML = opzioniArgomento(sez.dataset.argomento, true);
  const btn = sez.querySelector(".d-slot-scrivi");
  btn.addEventListener("click", async () => {
    const corpo = { indicazioni: sez.querySelector(".d-slot-indicazioni").value };
    const cand = sez.querySelector(".d-slot-candidato"), tema = sez.querySelector(".d-slot-tema");
    if (cand) corpo.candidato = cand.value;
    if (arg) corpo.argomento = arg.value;
    if (tema) corpo.tema = tema.value;
    btn.disabled = true;
    try { const r = await api(`/api/divulgazione/${D.sid}/${sez.dataset.pid}/scrivi`, corpo); await segui(r.lavoro, sez.querySelector(".d-av-post")); }
    catch (e) { toast(e.message, 6000); }
    btn.disabled = false;
  });
});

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
  const salvaSubito = async () => {         // prima di «Chiedi la modifica»: Claude deve vedere le correzioni a mano
    if (!Object.keys(modifiche).length) return;
    const m = modifiche; modifiche = {};
    try { await api(`/api/divulgazione/${D.sid}/${p.id}`, m); } catch (e) { toast(e.message, 5000); }
  };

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

  sez.querySelectorAll(".d-lay").forEach(b => b.addEventListener("click", () => {
    sez.querySelectorAll(".d-lay").forEach(x => x.classList.toggle("acceso", x === b));
    p.layout = b.dataset.layout; cambia("layout", p.layout);
  }));

  function elencoSlideEditor() {
    elenco.innerHTML = p.slide.map((s, i) => `
      <div class="d-slide-voce" data-i="${i}">
        <div class="d-slide-num">${i + 2}</div>
        <div class="d-slide-campi">
          <input type="text" data-s="titolo" value="${esc(s.titolo)}" aria-label="Titolo della slide ${i + 2}">
          <textarea data-s="testo" rows="3" aria-label="Testo della slide ${i + 2}">${esc(s.testo)}</textarea>
          <select data-s="visivo" aria-label="Disegno della slide ${i + 2}">${Object.entries(NOMI_VISIVI).map(([k, t]) => `<option value="${k}" ${k === (s.visivo || "") ? "selected" : ""}>${t}</option>`).join("")}</select>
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
    const sl = p.slide[+v.dataset.i];
    if (e.target.dataset.s === "visivo" && !e.target.value) delete sl.visivo; else sl[e.target.dataset.s] = e.target.value;
    cambia("slide", p.slide);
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
    } else if (a === "modifica") {
      const richiesta = sez.querySelector(".d-richiesta").value.trim();
      if (!richiesta) return toast("Scrivi prima cosa cambiare");
      await salvaSubito();
      lavoroPost(`/api/divulgazione/${D.sid}/${p.id}/modifica`, { richiesta });
    } else if (a === "rifai") {
      if (confirm("Claude riscrive slide e didascalia di questo post da capo, rileggendo le fonti. Le tue modifiche andranno perse. Procedo?"))
        lavoroPost(`/api/divulgazione/${D.sid}/${p.id}/rifai`, { indicazioni: sez.querySelector(".d-richiesta").value.trim() });
    } else if (a === "cambia" && el.value !== "") {
      if (confirm("Claude scrive un nuovo post sull'articolo scelto, al posto di questo. Procedo?"))
        lavoroPost(`/api/divulgazione/${D.sid}/${p.id}/rifai`, { candidato: +el.value });
      el.value = "";
    } else if (a === "blog") {
      el.closest("details").removeAttribute("open");
      const box = sez.querySelector(".d-av-post");
      try {
        const r = await api("/api/blog/da-post", { settimana: D.sid, post: p.id });
        const esito = await seguiLavoro(r.lavoro, box, { suggerimento: "Puoi cambiare pagina: ti avviso quando ha finito." });
        location.href = `/blog/${esito.articolo}`;
      } catch (e) { toast(e.message, 6000); }
    } else if (a === "togli") {
      if (!confirm("Tolgo questo post dalla settimana? Resta nel cestino delle bozze per 30 giorni; l'articolo torna tra quelli da scegliere.")) return;
      try { await api(`/api/divulgazione/${D.sid}/${p.id}/togli`, {}); location.reload(); } catch (e) { toast(e.message, 5000); }
    } else if (a === "sposta") {
      if (!confirm("Sposto questo post nelle bozze? Lo ritrovi lì com'è adesso; in questa settimana, al suo posto, torna il riquadro vuoto del piano.")) return;
      await salvaSubito();
      try { await api("/api/bozze/sposta", { settimana: D.sid, post: p.id }); location.reload(); } catch (e) { toast(e.message, 5000); }
    } else if (a === "variante") {
      await salvaSubito();
      try { const r = await api("/api/bozze/variante", { settimana: D.sid, post: p.id }); location.href = `/divulgazione/post/bozze/${r.post}`; }
      catch (e) { toast(e.message, 5000); }
    } else if (a === "banco") {
      await salvaSubito();
      location.href = `/divulgazione/post/${D.sid}/${p.id}`;
    }
  }));
  anteprima(car, p);
}

window.Carosello.pronto.then(() => {
  document.querySelectorAll(".d-post:not(.d-attesa)").forEach(sez => {
    const p = D.post.find(x => x.id === sez.dataset.pid);
    if (p) avviaPost(sez, p);
  });
});
})();
