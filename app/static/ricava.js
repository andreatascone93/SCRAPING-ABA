// Divulgazione · Reel e storie ricavati da un post: anteprima che si muove, copione a scene, storie, esportazione.
// Il disegno è in verticale.js (window.Verticale), i suoni in suoni.js (window.Suoni); i tipi di scena e i loro campi
// arrivano dal server (app/ricava.py), così i moduli qui sotto si costruiscono da soli. Niente parte da solo: tutto
// resta sul post finché non si esporta.
(() => {
const D = window.DIVULGA, V = window.Verticale, S = window.Suoni, p = D.post;
if (!D || !V || !S || !p) return;
const base = `/api/ricava/${D.sid}/${p.id}`;
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const copiaDi = x => JSON.parse(JSON.stringify(x));
const nuovoId = () => Math.random().toString(36).slice(2, 10).padEnd(8, "0");
const secondi = s => s.toLocaleString("it-IT", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " s";
const orologio = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const pausa = () => new Promise(ok => setTimeout(ok));
const jpeg = cv => new Promise(ok => cv.toBlob(ok, "image/jpeg", .92));
const LIM = D.limiti;

let reel = D.reel ? copiaDi(D.reel) : null;          // il copione (null: ancora niente)
let storie = copiaDi(D.storie || []);
let proposta = D.proposta || null, storieProposta = D.storie_proposta || null;
let video = D.video || null, haPrima = !!D.prima;
let inVista = "mio";                                  // quale copione gira nell'anteprima: "mio" o "proposta"
let t = 0, gira = false, zone = false;

function h(tag, attr = {}, ...figli) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attr)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const f of figli.flat()) if (f != null && f !== false) el.append(f);
  return el;
}
const riempi = (el, ...figli) => { el.replaceChildren(...figli.flat().filter(f => f != null && f !== false)); return el; };
const tasto = (testo, titolo, suClick, classe = "v-b") => h("button", { type: "button", class: classe, title: titolo, "aria-label": titolo, text: testo, onclick: suClick });
function alta(ta) { ta.style.height = "auto"; ta.style.height = (ta.scrollHeight + 2) + "px"; }

// Il contesto del disegno: colore e testata vengono dal post, la testata si può riscrivere nel reel
const contesto = r => ({ colore: p.colore, post: p,
  pillola: r && r.pillola != null ? r.pillola : D.testata.pillola, serie: r && r.serie != null ? r.serie : D.testata.serie });
const RESA = ["scrittura", "pagina", "suoni"];                 // come si vede e si sente il reel: vale per tutto il copione
const resaDi = r => Object.fromEntries(RESA.map(k => [k, r && r[k] != null ? r[k] : D.resa[k]]));
const comeReel = pr => ({ formato: pr.formato, ritmo: (reel || {}).ritmo || D.ritmo, ...resaDi(reel), scene: pr.scene });
const inScena = () => (inVista === "proposta" && proposta ? comeReel(proposta) : reel);
const nomeScena = s => (D.tipi[s.tipo] || {}).nome || s.tipo;
// La frase che fa riconoscere una scena in un elenco
function fraseDi(s) {
  const voci = (s.voci || []).map(x => x.testo || x).filter(Boolean).join(" · ");
  const nomi = (s.blocchi || s.coppie || []).map(x => x.nome).filter(Boolean).join(" · ");
  return V.nudo(s.titolo || s.parola || s.da || s.domanda || s.termine || s.definizione || s.citazione
    || (s.tipo === "coppie" ? s.testo : "") || voci || nomi || s.testo || s.occhiello || "").split("\n")[0];
}

// ------------------------------------------------------------------ salvare, annullare
const sporco = { reel: false, storie: false, prima: false };
let timer = null, inCorso = null;
const passato = [];
const dice = testo => { $("#v-salvato").textContent = testo; };
function salva(cosa) { sporco[cosa] = true; dice("Modifiche da salvare…"); clearTimeout(timer); timer = setTimeout(manda, 800); }
async function manda() {
  clearTimeout(timer);
  while (inCorso) await inCorso;
  if (!sporco.reel && !sporco.storie) return;
  const cosa = { ...sporco };
  sporco.reel = sporco.storie = sporco.prima = false;
  inCorso = (async () => {
    try {
      let r = null;
      if (cosa.reel) r = reel ? await api(base + "/reel/salva", { reel, tieni_prima: cosa.prima }) : await api(base + "/reel/togli", {});
      if (cosa.storie) r = await api(base + "/storie/salva", { storie });
      if (r) {
        const com_era = JSON.stringify([video && video.il, video && video.superato]);
        video = r.video; haPrima = r.prima;
        if (JSON.stringify([video && video.il, video && video.superato]) !== com_era) aggiornaVideo();   // se non cambia, chi lo sta guardando non viene interrotto
        aggiornaPartenza();
      }
      if (!sporco.reel && !sporco.storie) dice("Salvato");
    } catch (e) {
      sporco.reel = sporco.reel || cosa.reel; sporco.storie = sporco.storie || cosa.storie; sporco.prima = sporco.prima || cosa.prima;
      dice("Non salvato: " + e.message);
    }
  })();
  await inCorso; inCorso = null;
}
window.addEventListener("beforeunload", () => {
  const manda_ = (url, dati) => navigator.sendBeacon(url, new Blob([JSON.stringify(dati)], { type: "application/json" }));
  if (sporco.reel && reel) manda_(base + "/reel/salva", { reel, tieni_prima: sporco.prima });
  if (sporco.storie) manda_(base + "/storie/salva", { storie });
  if (timerDida) manda_(base + "/reel/didascalia", { testo: $("#v-dida").value.trim() === dida.dal_carosello.trim() ? "" : $("#v-dida").value });
});
// Prima di una modifica di struttura (o di cominciare a scrivere in un campo) si mette da parte com'era
function ricorda() {
  const ora = JSON.stringify({ reel, storie });
  if (passato[passato.length - 1] !== ora) { passato.push(ora); if (passato.length > 60) passato.shift(); }
  $("#v-annulla").disabled = false;
}
function annulla() {
  const ora = JSON.stringify({ reel, storie });
  let s;
  do { s = passato.pop(); } while (s !== undefined && s === ora);
  $("#v-annulla").disabled = !passato.length;
  if (s === undefined) return;
  ({ reel, storie } = JSON.parse(s));
  sporco.reel = sporco.storie = true; salva("reel");
  inVista = "mio"; tuttoIlReel(); disegnaStorie();
}

// ------------------------------------------------------------------ l'anteprima che si muove
const tela = $("#v-tela");
const scalaTela = () => Math.min(1, (tela.clientWidth || 300) * Math.min(2, window.devicePixelRatio || 1) / V.W);
let ultimo = 0;
function disegna() {
  const r = inScena() || { scene: [] }, d = V.durata(r);
  t = Math.max(0, Math.min(t, d));
  const esito = V.disegnaReel(tela, r, t, contesto(r), scalaTela(), { zone });
  $("#v-orologio").textContent = `${orologio(t)} / ${orologio(d)}`;
  const cur = $("#v-tempo");
  if (document.activeElement !== cur || gira) cur.value = t.toFixed(2);
  $$("#v-scene-barra button").forEach((b, i) => b.classList.toggle("acceso", i === esito.scena));
  if (inVista === "mio") $$("#v-scene .v-scena").forEach((el, i) => el.classList.toggle("in-scena", i === esito.scena));
}
function passo(ora) {
  if (!gira) return;
  const d = V.durata(inScena() || { scene: [] });
  t += Math.min(.1, (ora - ultimo) / 1000); ultimo = ora;
  const audio = S.orologio();                          // se i suoni stanno andando, le immagini restano al loro passo
  if (audio != null) t = Math.abs(audio - t) > .05 ? audio : t + (audio - t) * .1;
  if (t >= d) { t = 0; suonaDaQui(); }                 // ricomincia da capo, come fa Instagram
  disegna();
  requestAnimationFrame(passo);
}
// I suoni dell'anteprima, dal punto in cui è il reel (solo dentro un tocco: il browser altrimenti li tiene fermi)
function suonaDaQui() {
  const r = inScena();
  if (!r || r.suoni === false || !S.pronto()) return S.ferma();
  S.suona(V.suoni(r, contesto(r)), () => t);
}
function segnaPlay() {
  $("#v-play").innerHTML = gira ? '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14"/></svg>'
    : '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="m7 4 13 8-13 8Z"/></svg>';
  $("#v-play").setAttribute("aria-label", gira ? "Ferma l'anteprima" : "Avvia l'anteprima");
}
function avvia() {
  const r = inScena();
  if (!r || !r.scene.length || gira) return;
  if (t >= V.durata(r) - .05) t = 0;
  gira = true; ultimo = performance.now(); segnaPlay(); suonaDaQui(); requestAnimationFrame(passo);
}
function ferma() { gira = false; S.ferma(); segnaPlay(); }
// Fa rivedere (e risentire) la scena in cui è l'anteprima, dall'inizio; «coda» parte poco prima della sua fine
function rivedi(coda) {
  const r = inScena();
  if (!r || !r.scene.length) return;
  const q = V.tempi(r).scene[V.scenaA(r, t)];
  ferma(); t = coda ? Math.max(q.inizio, q.inizio + q.d - q.m.uscita - 1.2) : q.inizio + .001; avvia();
}
// Il momento di una scena in cui tutto è scritto e fermo: è quello che si guarda mentre la si corregge
function fermoDi(r, i) { const q = V.tempi(r).scene[i]; return q ? q.inizio + Math.max(0, q.d - q.m.uscita - .02) : 0; }
function fermoSu(id) {
  const i = reel ? reel.scene.findIndex(s => s.id === id) : -1;
  if (i < 0) return disegna();
  ferma(); mostra("mio"); t = fermoDi(reel, i); disegna();
}
function mostra(quale) {
  if (inVista === quale) return;
  inVista = quale;
  $("#v-in-vista").classList.toggle("nascosto", quale !== "proposta");
  $("#v-scene").classList.toggle("in-ombra", quale === "proposta");
  aggiornaBarra(); disegnaProposta();
}
function aggiornaBarra() {
  const r = inScena(), barra = $("#v-scene-barra");
  barra.replaceChildren();
  $("#v-tempo").max = r && r.scene.length ? V.durata(r).toFixed(2) : "1";
  if (!r || !r.scene.length) return;
  V.tempi(r).scene.forEach((q, i) => barra.append(h("button", { type: "button", style: `flex: ${q.d.toFixed(2)} 1 0`, text: String(i + 1),
    title: `${nomeScena(r.scene[i])} · ${secondi(q.d)}`, onclick: () => { ferma(); t = q.inizio + .001; avvia(); } })));
}

// ------------------------------------------------------------------ i campi (costruiti dallo schema del server)
const vuoto = v => v === "" || v == null || v === false || (Array.isArray(v) && !v.length);
const metti = (dove, k, v) => { if (vuoto(v)) delete dove[k]; else dove[k] = v; };
function evidenzia(ta) {
  let a = ta.selectionStart, b = ta.selectionEnd; const v = ta.value;
  if (a === b) return toast("Prima si selezionano le parole, poi si tocca «Evidenzia».", 3500);
  while (a < b && /\s/.test(v[a])) a++;
  while (b > a && /\s/.test(v[b - 1])) b--;
  const scelto = v.slice(a, b);
  let nuovo;
  if (/\[\[|\]\]/.test(scelto)) nuovo = v.slice(0, a) + scelto.replace(/\[\[|\]\]/g, "") + v.slice(b);                 // già evidenziato: si toglie
  else if (v.slice(a - 2, a) === "[[" && v.slice(b, b + 2) === "]]") nuovo = v.slice(0, a - 2) + scelto + v.slice(b + 2);
  else nuovo = v.slice(0, a) + "[[" + scelto + "]]" + v.slice(b);
  ta.value = nuovo;
  ta.dispatchEvent(new Event("input", { bubbles: true }));
  ta.focus();
}
function campo(c, dove, suCambio) {
  const val = dove[c.k];
  if (c.tipo === "scelta") {
    const sel = h("select", { "aria-label": c.nome }, Object.entries(c.opzioni).map(([k, n]) => h("option", { value: k, text: n })));
    sel.value = val != null ? val : (c.base || "");
    sel.addEventListener("change", () => { ricorda(); metti(dove, c.k, sel.value); suCambio(true); });
    return h("label", { class: "v-campo v-corto" }, h("span", { class: "v-nome", text: c.nome }), sel);
  }
  if (c.tipo === "si_no") {
    const box = h("input", { type: "checkbox" }); box.checked = !!val;
    box.addEventListener("change", () => { ricorda(); metti(dove, c.k, box.checked); suCambio(true); });
    return h("label", { class: "spunta v-spunta" }, box, h("span", { text: c.nome }));
  }
  if (c.tipo === "righe") return campoRighe(c, dove, suCambio);
  const voci = c.tipo === "voci";
  const ta = h("textarea", { rows: voci ? Math.min(c.quante || 4, 4) : c.tipo === "testo" ? 2 : 1, "aria-label": c.nome, class: c.tipo === "riga" ? "v-una" : "" });
  ta.value = voci ? (val || []).join("\n") : (val || "");
  if (c.vuoto) ta.placeholder = c.vuoto;             // quello che si vede nel disegno se il campo resta vuoto
  const conta = h("span", { class: "v-conta" });
  const righeDi = () => ta.value.split("\n").map(x => x.trim()).filter(Boolean);
  const aggiorna = () => {
    if (voci) {
      const righe = righeDi(), lunga = righe.some(x => V.nudo(x).length > c.max);
      conta.textContent = righe.length ? `${righe.length} su ${c.quante}` + (lunga ? ` · una supera i ${c.max} caratteri` : "") : "";
      conta.classList.toggle("troppo", righe.length > c.quante || lunga);
    } else {
      const n = V.nudo(ta.value).length;
      conta.textContent = n ? `${n} / ${c.max}` : "";
      conta.classList.toggle("troppo", n > c.max);
    }
    alta(ta);
  };
  ta.addEventListener("focus", ricorda);
  ta.addEventListener("input", () => {
    if (c.tipo === "riga" && /\n/.test(ta.value)) ta.value = ta.value.replace(/\n+/g, " ");
    metti(dove, c.k, voci ? righeDi().slice(0, c.quante) : ta.value);
    aggiorna(); suCambio(false);
  });
  ta._aggiorna = aggiorna;
  const nome = h("span", { class: "v-nome" }, h("span", { text: c.nome }), conta,
    c.ev && h("button", { type: "button", class: "v-ev", text: "Evidenzia", title: "Seleziona le parole da far risaltare, poi tocca qui: escono con l'evidenziatore",
      onpointerdown: ev => ev.preventDefault(), onclick: () => evidenzia(ta) }));
  return h("div", { class: "v-campo" + (c.serve ? " serve" : "") }, nome, ta);
}
function campoRighe(c, dove, suCambio) {
  const box = h("div", { class: "v-righe" });
  const ridisegna = () => {
    const righe = dove[c.k] || [];
    box.replaceChildren(h("div", { class: "v-nome", text: `${c.nome} · al massimo ${c.quante}` }));
    righe.forEach((riga, i) => box.append(h("div", { class: "v-riga-multi v-riga-" + c.k },
      c.sotto.map(s => campo(s, riga, suCambio)),
      tasto("×", "Togli questa riga", () => { ricorda(); righe.splice(i, 1); metti(dove, c.k, righe); ridisegna(); suCambio(true); }))));
    if (righe.length < c.quante) box.append(h("button", { type: "button", class: "btn piccolo leggero", text: "+ Aggiungi una riga", onclick: () => {
      ricorda(); (dove[c.k] = dove[c.k] || []).push({}); ridisegna(); suCambio(true);
      const ultima = $$(".v-riga-multi", box).pop(); if (ultima) $("textarea", ultima).focus();
    } }));
    $$("textarea", box).forEach(x => x._aggiorna && x._aggiorna());
  };
  ridisegna();
  return box;
}
// «se»: il campo si vede solo con quella scelta; «senza»: si vede con tutte le altre (anche quando la scelta non è ancora fatta).
// La scelta può essere una sola o una lista
const unaDi = (v, x) => (Array.isArray(v) ? v.includes(x) : v === x);
const visibile = (c, dove) => (!c.se || Object.entries(c.se).every(([k, v]) => unaDi(v, dove[k] || "") || (!dove[k] && k === "lato" && v === "fronte")))
  && (!c.senza || Object.entries(c.senza).every(([k, v]) => !unaDi(v, dove[k] || "")));
const assesta = dentro => $$("textarea", dentro).forEach(x => (x._aggiorna ? x._aggiorna() : alta(x)));

// ------------------------------------------------------------------ il copione: le scene
function cambiaTipo(s, tipo) {
  const prima = { ...s };
  for (const k of Object.keys(s)) if (k !== "id") delete s[k];
  s.tipo = tipo;
  for (const c of D.tipi[tipo].campi) {
    const v = prima[c.k];
    if (vuoto(v)) continue;
    if ((c.tipo === "riga" || c.tipo === "testo") && typeof v === "string") s[c.k] = c.tipo === "riga" ? v.replace(/\n+/g, " ") : v;
    else if (c.tipo === "scelta" && typeof v === "string" && v in c.opzioni) s[c.k] = v;
    else if (c.tipo === "voci" && Array.isArray(v) && v.every(x => typeof x === "string")) s[c.k] = v;
  }
}
function schedaScena(s, i) {
  const tipo = D.tipi[s.tipo] || D.tipi.testo;
  const sel = h("select", { class: "v-tipo", "aria-label": "Tipo di scena" }, Object.entries(D.tipi).map(([k, x]) => h("option", { value: k, text: x.nome })));
  sel.value = s.tipo;
  sel.addEventListener("change", () => { ricorda(); cambiaTipo(s, sel.value); disegnaScene(); cambiato(s.id); });
  const sec = h("input", { type: "number", class: "v-sec", min: LIM.durata[0], max: LIM.durata[1], step: "0.5", inputmode: "decimal", "aria-label": "Durata della scena in secondi" });
  if (s.durata) sec.value = s.durata;
  const segnaDurata = () => { auto.classList.toggle("nascosto", !s.durata); const c = auto.previousElementSibling; if (c) c.classList.toggle("nascosto", !!s.durata); };
  const auto = tasto("Torna alla durata calcolata", "La durata torna quella calcolata dal testo", () => { ricorda(); delete s.durata; sec.value = ""; segnaDurata(); cambiato(s.id); }, "btn piccolo leggero" + (s.durata ? "" : " nascosto"));
  sec.addEventListener("focus", ricorda);
  sec.addEventListener("input", () => {
    const n = parseFloat(String(sec.value).replace(",", "."));
    if (n >= LIM.durata[0] && n <= LIM.durata[1]) s.durata = Math.round(n * 10) / 10; else delete s.durata;
    segnaDurata();
    cambiato(s.id);
  });
  const scrive = h("select", { class: "v-scrive", "aria-label": "Come compaiono le scritte di questa scena" },
    h("option", { value: "", text: "come nel resto del reel" }), Object.entries(D.scritture).map(([k, x]) => h("option", { value: k, text: x.nome.toLowerCase() })));
  scrive.value = s.scrittura || "";
  scrive.addEventListener("change", () => { ricorda(); metti(s, "scrittura", scrive.value); salva("reel"); aggiornaTempi(); mostra("mio"); t = V.tempi(reel).scene[i].inizio + .001; ferma(); avvia(); });
  const sposta = d => { const j = i + d; if (j < 0 || j >= reel.scene.length) return; ricorda(); reel.scene.splice(j, 0, reel.scene.splice(i, 1)[0]); disegnaScene(); cambiato(s.id); };
  const condizionati = tipo.campi.some(c => c.se || c.senza);     // la scelta della scenetta cambia i campi che si vedono
  const suCambio = struttura => { if (struttura && condizionati) disegnaScene(); cambiato(s.id, struttura); };
  return h("article", { class: "v-scena", "data-id": s.id },
    h("header", {},
      h("span", { class: "v-num", text: String(i + 1) }), sel,
      h("span", { class: "v-quanto", title: "Quanto dura questa scena" }),
      h("span", { class: "d-spazio" }),
      tasto("▶", "Guarda questa scena", () => { mostra("mio"); ferma(); t = V.tempi(reel).scene[i].inizio + .001; avvia(); }),
      tasto("↑", "Sposta prima", () => sposta(-1)), tasto("↓", "Sposta dopo", () => sposta(1)),
      tasto("⧉", "Duplica la scena", () => { ricorda(); reel.scene.splice(i + 1, 0, { ...copiaDi(s), id: nuovoId() }); disegnaScene(); cambiato(); }),
      tasto("×", "Togli la scena", () => { ricorda(); reel.scene.splice(i, 1); disegnaScene(); cambiato(); toast("Scena tolta. Con «Annulla» torna.", 3500); })),
    h("div", { class: "v-cosa muto piccolo", text: tipo.cosa }),
    h("div", { class: "v-campi" }, tipo.campi.filter(c => visibile(c, s)).map(c => campo(c, s, suCambio))),
    h("footer", {},
      h("label", { class: "v-durata-scena" }, h("span", { text: "Durata" }), sec, h("span", { text: "secondi" })),
      h("span", { class: "v-calcolata muto piccolo" + (s.durata ? " nascosto" : ""), text: "calcolata dal testo: si può scrivere a mano" }), auto,
      h("label", { class: "v-durata-scena v-scrive-scena" }, h("span", { text: "Scritte" }), scrive),
      h("span", { class: "v-avviso nascosto", text: "Il testo non entra nella pagina: va accorciato." })));
}
function disegnaScene() {
  const box = $("#v-scene");
  box.replaceChildren(...(reel ? reel.scene.map(schedaScena) : []));
  assesta(box);
  const pieno = !!(reel && reel.scene.length);
  $("#v-aggiungi").classList.toggle("nascosto", !reel);
  $("#v-testata").classList.toggle("nascosto", !reel);
  box.classList.toggle("vuoto", !pieno);
  aggiornaTempi();
}
let giroTempi = null;
function cambiato(id, struttura) {
  salva("reel");
  if (id) fermoSu(id); else { disegna(); if (gira) suonaDaQui(); }      // i tempi sono cambiati: i suoni ripartono da qui
  clearTimeout(giroTempi);
  if (struttura === false) giroTempi = setTimeout(aggiornaTempi, 150);       // mentre si scrive: un attimo dopo
  else aggiornaTempi();
}
const NOMI_RITMO = [[.73, "molto serrato"], [.93, "serrato"], [1.08, "disteso"], [1.28, "lento"], [9, "molto lento"]];
function aggiornaTempi() {
  aggiornaBarra();
  const el = $("#v-durata"), note = $("#v-durata-note"), pieno = !!(reel && reel.scene.length);
  $("#v-esporta").disabled = !pieno || !D.ffmpeg;
  $("#v-copertina").disabled = $("#v-copertina-vai").disabled = $("#v-ritmo").disabled = !pieno;
  $("#v-ritmo").value = (reel || {}).ritmo || D.ritmo;
  $("#v-ritmo-dice").textContent = NOMI_RITMO.find(x => +$("#v-ritmo").value < x[0])[1];
  $$(".v-ritmo-capi button[data-ritmo]").forEach(b => b.classList.toggle("acceso", Math.abs(+b.dataset.ritmo - +$("#v-ritmo").value) < .001));
  const resa = resaDi(reel);
  $$("#v-scritture button").forEach(b => { b.disabled = !pieno; b.classList.toggle("acceso", b.dataset.scrittura === resa.scrittura); });
  $("#v-scrittura-cosa").textContent = (D.scritture[resa.scrittura] || {}).cosa || "";
  $("#v-pagina").checked = !!resa.pagina; $("#v-suoni").checked = resa.suoni !== false;
  $("#v-pagina").disabled = $("#v-suoni").disabled = !pieno;
  if (!pieno) { el.textContent = ""; note.replaceChildren(); $("#v-copertina-dice").textContent = ""; $("#v-copertina-auto").classList.add("nascosto"); aggiornaCopertina(); return disegna(); }
  const tm = V.tempi(reel), esiti = V.controlla(reel, contesto(reel));
  $$("#v-scene .v-scena").forEach((sc, i) => {
    const q = tm.scene[i]; if (!q) return;
    $(".v-quanto", sc).textContent = secondi(q.d);
    $(".v-sec", sc).placeholder = q.d.toFixed(1).replace(".", ",");
    $(".v-avviso", sc).classList.toggle("nascosto", !esiti[i].tagliato);
    sc.classList.toggle("tagliata", esiti[i].tagliato);
  });
  const d = tm.durata, tagliate = esiti.filter(x => x.tagliato).length;
  riempi(el, h("b", { text: secondi(d) }), ` · ${reel.scene.length} ${reel.scene.length === 1 ? "scena" : "scene"}`);
  riempi(note,
    d > LIM.secondi ? h("div", { class: "v-avviso", text: `Oltre ${LIM.secondi} secondi il video non si esporta: va tolta qualche scena.` })
      : d > 40 ? h("div", { class: "v-nota", text: "Sopra i 40 secondi conviene togliere una scena o accorciare le frasi." }) : null,
    tagliate ? h("div", { class: "v-avviso", text: tagliate === 1 ? "In una scena il testo non entra nella pagina." : `In ${tagliate} scene il testo non entra nella pagina.` }) : null);
  $("#v-copertina-dice").textContent = `al secondo ${copertinaDi(reel).toFixed(1).replace(".", ",")}` + (reel.copertina == null ? " · scelta da Postilla" : " · scelta a mano");
  $("#v-copertina-auto").classList.toggle("nascosto", reel.copertina == null);
  aggiornaCopertina();
  disegna();
}
// La copertina: se non è scelta, un momento fermo della prima scena, senza niente che si sta scrivendo. Se è
// un'apertura: il titolo scritto e il testo sotto finito (la matita resta sul foglio per 0,22 s dopo l'ultima
// lettera, e nella copertina copriva una parola), prima che parta il conto. Se il reel comincia con un'altra scena:
// quando è scritta tutta. La stessa regola è in raccolta.js: le due vanno cambiate insieme
function copertinaDi(r) {
  const tm = V.tempi(r), q = tm.scene[0];
  if (r.copertina != null) return Math.min(r.copertina, Math.max(0, tm.durata - .05));
  if (!q) return 0;
  const m = q.m, tutto = Math.max(0, q.d - m.uscita - .05);
  if (r.scene[0].tipo !== "apertura" || !m.titolo) return tutto;
  const c = Math.max(m.titolo.vis + 1.2, m.testo ? m.testo.vis + .9 : 0);
  return Math.min(m.conto ? Math.min(c, m.conto.t0 - .02) : c, tutto);
}

// ------------------------------------------------------------------ la copertina: fotogramma, carosello, immagine
// La copertina che va a Instagram è sempre un'immagine 1080x1920 fatta qui (reel-copertina.jpg accanto al video).
// Un fotogramma del reel (copertinaDi qui sopra), oppure la copertina del carosello al centro della pagina, oppure
// un'immagine di Andrea, già ritagliata in verticale quando l'ha scelta (sta nei dati di Postilla). Cambiata dopo
// l'esportazione, si rifà solo l'immagine: il video resta quello.
let copertinaMia = D.copertina_mia || "", imMia = null;
const daDi = r => (r && r.copertina_da) || "";
const apri = src => new Promise((ok, ko) => { const im = new Image(); im.onload = () => ok(im); im.onerror = () => ko(new Error("Questa immagine non si apre: prova con una foto JPEG o PNG.")); im.src = src; });
async function disegnaCopertina(cv) {
  cv.width = V.W; cv.height = V.H;
  const c = cv.getContext("2d"), da = daDi(reel);
  if (da === "mia" && copertinaMia) {
    if (!imMia || imMia.dataset.src !== copertinaMia) { imMia = await apri(copertinaMia); imMia.dataset.src = copertinaMia; }
    c.drawImage(imMia, 0, 0, V.W, V.H);
  } else if (da === "carosello") {
    const C = window.Carosello;
    await C.caricaFoto(p, 20000, "copertina");
    const cc = document.createElement("canvas");
    C.disegna(cc, p, { tipo: "copertina" }, 1, C.elencoSlide(p).length, 1);
    window.VerticaleAttrezzi.carta(c);
    const alt = V.W * cc.height / cc.width;
    c.drawImage(cc, 0, (V.H - alt) / 2, V.W, alt);
  } else {
    V.disegnaReel(cv, reel, copertinaDi(reel), contesto(reel), 1);
  }
  return cv;
}
const telaCopertina = document.createElement("canvas");
const copertinaJpeg = async () => jpeg(await disegnaCopertina(telaCopertina));
let timerCop = null, chiaveCop;
const chiaveDi = () => JSON.stringify([daDi(reel), daDi(reel) ? null : reel && copertinaDi(reel), daDi(reel) === "mia" ? copertinaMia : null]);
function aggiornaCopertina() {
  const da = daDi(reel), pieno = !!(reel && reel.scene.length);
  $$("#v-cop-da button").forEach(b => { b.disabled = !pieno; b.classList.toggle("acceso", b.dataset.da === da); });
  $("#v-cop-fotogramma").classList.toggle("nascosto", !!da);
  $("#v-cop-mia").classList.toggle("nascosto", da !== "mia");
  $("#v-cop-scegli").textContent = copertinaMia ? "Cambia immagine…" : "Scegli un'immagine…";
  if (da) $("#v-copertina-dice").textContent = da === "carosello" ? "la copertina del carosello" : copertinaMia ? "un'immagine tua" : "manca l'immagine";
  clearTimeout(timerCop);
  timerCop = setTimeout(async () => {
    const mini = $("#v-cop-tela");
    if (!pieno) { mini.getContext("2d").clearRect(0, 0, mini.width, mini.height); return; }
    try {
      const cv = await disegnaCopertina(telaCopertina), c = mini.getContext("2d");
      mini.width = 360; mini.height = 640;
      c.drawImage(cv, 0, 0, mini.width, mini.height);
      const k = mini.width / V.W, y = (V.H - V.W * 4 / 3) / 2 * k;        // il ritaglio 3:4 della griglia del profilo
      c.save(); c.setLineDash([10, 8]); c.lineWidth = 3; c.strokeStyle = "rgba(23,21,28,.8)";
      c.strokeRect(1.5, y, mini.width - 3, V.W * 4 / 3 * k); c.restore();
      // già esportato: si rifà subito reel-copertina.jpg, così video e Metricool hanno quella scelta qui
      const chiave = chiaveDi();
      if (chiaveCop === undefined) chiaveCop = chiave;                    // all'apertura della pagina non si riscrive niente
      if (chiave !== chiaveCop && video && video.file && !video.superato) {
        const fd = new FormData(); fd.append("copertina", await jpeg(cv), "copertina.jpg");
        await api(base + "/reel/copertina", fd);
        chiaveCop = chiave;
        toast("Copertina aggiornata accanto al video.", 2500);
      }
    } catch (e) { toast(e.message, 5000); }
  }, 350);
}
// L'immagine scelta: ritagliata qui in 1080x1920 (riempie la pagina, centrata) e salvata nei dati di Postilla
async function scegliMia(file) {
  if (!file || !reel) return;
  const url = URL.createObjectURL(file);
  try {
    const im = await apri(url), cv = document.createElement("canvas");
    cv.width = V.W; cv.height = V.H;
    const k = Math.max(V.W / im.naturalWidth, V.H / im.naturalHeight), w = im.naturalWidth * k, hh = im.naturalHeight * k;
    cv.getContext("2d").drawImage(im, (V.W - w) / 2, (V.H - hh) / 2, w, hh);
    const fd = new FormData(); fd.append("copertina", await jpeg(cv), "copertina.jpg");
    copertinaMia = (await api(base + "/reel/copertina/mia", fd)).copertina_mia;
    ricorda(); reel.copertina_da = "mia"; cambiato();
  } catch (e) { toast(e.message, 6000); }
  finally { URL.revokeObjectURL(url); $("#v-cop-file").value = ""; }
}

// ------------------------------------------------------------------ la didascalia del reel
let dida = D.didascalia || { testo: "", dal_carosello: "", in_uso: "", scritta: false, massimo: 2200 };
let didaPrima = null, timerDida = null, didaInCorso = null;
function contaDida() {
  const n = [...$("#v-dida").value.trim()].length, troppo = n > dida.massimo;
  $("#v-dida-dice").textContent = (dida.scritta ? "scritta per il reel" : "quella del carosello") + ` · ${n.toLocaleString("it-IT")} caratteri su ${dida.massimo.toLocaleString("it-IT")}`;
  $("#v-dida-dice").classList.toggle("v-troppo", troppo);
}
function mostraDida(forza) {
  const ta = $("#v-dida");
  if (forza || document.activeElement !== ta) { ta.value = dida.in_uso; alta(ta); }
  $(".d-da-copiare").value = dida.in_uso;
  $("#v-dida-prima").classList.toggle("nascosto", didaPrima == null);
  $("#v-dida-carosello").disabled = !dida.scritta;
  contaDida();
}
async function salvaDida(testo) {
  clearTimeout(timerDida); timerDida = null;
  const t = testo.trim() === dida.dal_carosello.trim() ? "" : testo;     // uguale a quella del carosello: resta legata al carosello
  didaInCorso = (async () => {
    try { dida = await api(base + "/reel/didascalia", { testo: t }); dice("Salvato"); mostraDida(); }
    catch (e) { dice("Didascalia non salvata: " + e.message); }
  })();
  await didaInCorso; didaInCorso = null;
}
async function chiediDida() {
  const b = $("#v-dida-chiedi");
  b.disabled = true;
  try {
    if (timerDida) await salvaDida($("#v-dida").value);
    const prima = $("#v-dida").value;
    const { lavoro } = await api(base + "/reel/didascalia/chiedi", { richiesta: $("#v-dida-richiesta").value });
    const r = await seguiLavoro(lavoro, $("#v-dida-av"), { suggerimento: "La didascalia di Claude prende il posto di questa; con «Rimetti quella di prima» torna com'era." });
    didaPrima = prima; dida = r; $("#v-dida-richiesta").value = "";
    mostraDida(true);
  } catch (e) { toast(e.message, 7000); }
  b.disabled = false;
}

function tuttoIlReel() { aggiornaPartenza(); disegnaProposta(); disegnaScene(); aggiornaTestata(); aggiornaVideo(); }
function aggiornaTestata() {
  const o = contesto(reel);
  $("#v-pillola").value = o.pillola || ""; $("#v-serie").value = o.serie || "";
}

// ------------------------------------------------------------------ partire: scheletro, Claude, proposta
function aggiornaPartenza() {
  const pieno = !!(reel && reel.scene.length), stretto = pieno || !!proposta;   // con una proposta in attesa, la proposta viene prima
  $("#v-partenza").classList.toggle("compatta", stretto);
  $("#v-partenza-dice").classList.toggle("nascosto", stretto);
  $("#v-chiedi span").textContent = stretto ? "Chiedi a Claude" : "Fai scrivere il copione a Claude";
  $("#v-richiesta").placeholder = pieno ? "Chiedi a Claude di riscrivere il copione: «più corto», «togli il grafico», «parti dall'esempio»…"
    : proposta ? "Chiedi a Claude un'altra proposta: «più corta», «niente grafico», «parti dall'esempio»…"
      : "Per esempio: «parti dall'esempio del semaforo», «niente grafico», «al massimo quattro scene»";
  $("#v-scheletro").textContent = stretto ? "Scheletro dal post" : "Scheletro dal post, senza Claude";
  $("#v-prima").classList.toggle("nascosto", !haPrima);
  $("#v-vuoto").classList.toggle("nascosto", !!reel);
  const f = D.formati[$("#v-formato").value];
  $("#v-formato-cosa").textContent = f ? f.cosa : "";
}
async function scheletro() {
  const b = $("#v-scheletro");
  if (reel && reel.scene.length && !confirm("Lo scheletro prende il posto del copione di adesso. Quello di adesso resta da parte: si riprende con «Torna al copione di prima».")) return;
  b.disabled = true;
  try {
    await manda();
    const r = await api(base + "/reel/scheletro", { formato: $("#v-formato").value });
    ricorda();
    const ritmo = (reel || {}).ritmo, resa = reel ? resaDi(reel) : {};
    sporco.prima = !!(reel && reel.scene.length);
    reel = { ...r.reel, ...resa }; if (ritmo) reel.ritmo = ritmo;
    mostra("mio"); t = 0; tuttoIlReel(); salva("reel");
    toast("Scheletro pronto: sono le frasi del carosello, da accorciare scena per scena.", 5000);
  } catch (e) { toast(e.message, 6000); }
  b.disabled = false;
}
async function chiedi() {
  const b = $("#v-chiedi");
  b.disabled = true;
  try {
    await manda();
    const { lavoro } = await api(base + "/reel/chiedi", { formato: $("#v-formato").value, richiesta: $("#v-richiesta").value });
    await seguiLavoro(lavoro, $("#v-av"), { suggerimento: "Per un copione Claude ragiona anche più di un minuto prima di scrivere la prima riga. Il copione di adesso non viene toccato: il suo arriva come proposta, da guardare nell'anteprima." });
    const s = await api(base, undefined, "GET");
    proposta = s.proposta; $("#v-richiesta").value = "";
    aggiornaPartenza(); disegnaProposta();
    if (proposta) { ferma(); mostra("proposta"); t = 0; avvia(); $("#v-proposta").scrollIntoView({ behavior: "smooth", block: "nearest" }); }
  } catch (e) { toast(e.message, 7000); }
  b.disabled = false;
}
async function decidi(azione, scena) {
  try {
    await manda();
    const r = await api(base + "/reel/proposta", { azione, scena: scena || "" });
    if (azione !== "scarta") ricorda();
    reel = r.reel ? copiaDi(r.reel) : reel; proposta = r.proposta; haPrima = r.prima; video = r.video;
    if (!proposta || azione === "usa") { inVista = "proposta"; mostra("mio"); }
    if (azione === "usa") t = 0;
    tuttoIlReel();
    if (azione === "usa") toast(haPrima ? "Copione sostituito. Quello di prima resta da parte." : "Copione pronto: ora si corregge scena per scena.", 4500);
  } catch (e) { toast(e.message, 6000); }
}
function disegnaProposta() {
  const box = $("#v-proposta");
  box.classList.toggle("nascosto", !proposta);
  if (!proposta) return;
  const r = comeReel(proposta), tm = V.tempi(r), guardo = inVista === "proposta", ho = !!(reel && reel.scene.length);
  riempi(box,
    h("div", { class: "v-prop-testa" }, h("b", { text: "✦ Proposta di Claude" }),
      h("span", { class: "muto piccolo", text: ` ${(D.formati[proposta.formato] || {}).nome || ""} · ${proposta.scene.length} scene · ${secondi(tm.durata)}` })),
    proposta.richiesta ? h("div", { class: "muto piccolo", text: `Richiesta: «${proposta.richiesta}»` }) : null,
    h("p", { class: "v-prop-dice", text: proposta.risposta }),
    h("div", { class: "k-tasti" },
      ho || !guardo ? h("button", { type: "button", class: "btn piccolo", text: guardo ? "Torna a vedere il mio copione" : "▶ Guardala nell'anteprima",
        onclick: () => { ferma(); if (guardo) { mostra("mio"); disegna(); } else { mostra("proposta"); t = 0; avvia(); } } }) : null,
      h("button", { type: "button", class: "btn piccolo primario", text: ho ? "Usala al posto del mio copione" : "Usa questo copione", onclick: () => decidi("usa") }),
      h("button", { type: "button", class: "btn piccolo leggero", text: "Scarta tutto", onclick: () => decidi("scarta") })),
    h("ol", { class: "v-prop-scene" }, proposta.scene.map((s, i) => h("li", {},
      h("div", {}, h("b", { text: nomeScena(s) }), h("span", { class: "muto", text: ` · ${secondi(tm.scene[i].d)}` }), h("div", { class: "v-prop-frase", text: fraseDi(s) })),
      ho ? h("button", { type: "button", class: "btn piccolo leggero", text: "Aggiungi al mio", title: "Questa scena entra nel copione di adesso, prima della chiusura", onclick: () => decidi("aggiungi", s.id) }) : null,
      tasto("×", "Scarta questa scena", () => decidi("scarta", s.id))))));
}

// ------------------------------------------------------------------ esportare il video
let fermato = false;
function barraAv(box, frazione, testo, conStop) {
  box.classList.remove("nascosto");
  if (!$(".barra", box)) {
    box.innerHTML = '<div class="barra"><div></div></div><div class="msg-riga"><span class="msg"></span></div>';
    if (conStop) $(".msg-riga", box).append(h("button", { type: "button", class: "btn piccolo leggero", text: "Interrompi", onclick: () => { fermato = true; } }));
  }
  $(".barra div", box).style.width = Math.max(3, frazione * 100) + "%";
  $(".msg", box).textContent = testo;
}
async function esportaVideo() {
  if (!reel || !reel.scene.length) return;
  const b = $("#v-esporta"), box = $("#v-esporta-av");
  b.disabled = true; fermato = false; box.innerHTML = "";
  try {
    await manda();
    await V.pronto;
    const copione = copiaDi(reel), o = contesto(copione), fps = LIM.fps, tm = V.tempi(copione), n = Math.ceil(tm.durata * fps);
    if (tm.durata > LIM.secondi) throw new Error(`Il reel dura più di ${LIM.secondi} secondi: va accorciato prima di esportarlo.`);
    ferma(); mostra("mio");
    let audio = null;                                  // la traccia dei suoni, montata qui e unita al video dal server
    const lista = copione.suoni === false ? [] : V.suoni(copione, o);
    if (lista.length) {
      barraAv(box, .01, "Preparo i suoni…", true); await pausa();
      await S.carica(D.suoni);
      audio = await S.traccia(lista, tm.durata).catch(() => null);
      if (!audio) toast("I suoni non si sono caricati: questo video esce muto.", 6000);
    }
    const { id } = await api(base + "/reel/video/inizia", {});
    let lotto = [], peso = 0, corrente = null, firma = null;
    const spedisci = async () => {
      if (!lotto.length) return;
      const fd = new FormData();
      lotto.forEach((x, i) => fd.append("f", x.blob, `${i}.jpg`));
      fd.append("ripeti", JSON.stringify(lotto.map(x => x.n)));
      lotto = []; peso = 0;
      await api(`/api/ricava/video/${id}/fotogrammi`, fd);
    };
    for (let i = 0; i < n; i++) {
      if (fermato) throw new Error("Esportazione interrotta.");
      const r = V.disegnaReel(V.piena(), copione, i / fps, o, 1);
      if (corrente && r.firma === firma) corrente.n++;                       // fotogramma uguale al precedente: non si rimanda
      else {
        if (corrente) { lotto.push(corrente); peso += corrente.blob.size; if (lotto.length >= 24 || peso > 6e6) await spedisci(); }
        corrente = { blob: await jpeg(V.piena()), n: 1 }; firma = r.firma;
      }
      if (i % 6 === 0) { barraAv(box, .75 * i / n, `Disegno il video: secondo ${Math.floor(i / fps) + 1} di ${Math.ceil(tm.durata)}`, true); await pausa(); }
    }
    lotto.push(corrente); await spedisci();
    if (audio) { const fa = new FormData(); fa.append("audio", audio.blob, "suoni.wav"); await api(`/api/ricava/video/${id}/audio`, fa); }
    const fd = new FormData(); fd.append("copertina", await copertinaJpeg(), "copertina.jpg");
    chiaveCop = chiaveDi();
    const { lavoro } = await api(`/api/ricava/video/${id}/chiudi`, fd);
    box.innerHTML = "";
    const esito = await seguiLavoro(lavoro, box);
    video = (await api(base, undefined, "GET")).video;
    aggiornaVideo();
    $("#v-video").scrollIntoView({ behavior: "smooth", block: "center" });
    toast("Video pronto.", 3500);
  } catch (e) { box.classList.add("nascosto"); toast(e.message, 7000); }
  disegna();
  b.disabled = !D.ffmpeg;
}
let fileVideo = null;
async function caricaVideo() {
  if (fileVideo && fileVideo.il === video.il) return fileVideo.file;
  const r = await fetch(`${base}/reel/video?v=${encodeURIComponent(video.il)}`);
  if (!r.ok) throw new Error("Non trovo più il video: va esportato di nuovo.");
  const nome = (p.gancio || "reel").replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "").slice(0, 40) || "reel";
  fileVideo = { il: video.il, file: new File([await r.blob()], nome + ".mp4", { type: "video/mp4" }) };
  return fileVideo.file;
}
function aggiornaVideo() {
  const box = $("#v-video");
  box.classList.toggle("nascosto", !video || !video.file);
  if (!video || !video.file) return;
  const peso = video.peso > 1e6 ? (video.peso / 1e6).toFixed(1).replace(".", ",") + " MB" : Math.round(video.peso / 1e3) + " kB";
  const src = `${base}/reel/video?v=${encodeURIComponent(video.il)}`, guarda = h("div", { class: "v-guarda nascosto" });
  const puoCondividere = !!navigator.canShare && !window.__sulMac;
  riempi(box,
    h("div", {}, h("b", { text: "Video salvato" }), ` il ${video.il.slice(8, 10)}/${video.il.slice(5, 7)} alle ${video.il.slice(11, 16)} · ${secondi(video.durata)} · ${peso} · ${video.suoni ? "con i suoni" : "muto"}`),
    video.superato ? h("div", { class: "v-nota", text: "Il copione è cambiato dopo questa esportazione: per il video aggiornato va esportato di nuovo." }) : null,
    h("div", { class: "k-tasti" },
      h("button", { type: "button", class: "btn piccolo", text: "Guarda il video", onclick: () => {
        if (guarda.classList.toggle("nascosto")) return guarda.replaceChildren();
        const v = h("video", { src, controls: true, playsinline: true, loop: true });
        guarda.replaceChildren(v);
        ferma();
        // con i suoni parte dentro questo tocco; se il browser non vuole (o il video è muto) parte senza audio
        const muto = () => { v.muted = true; v.play().catch(() => {}); };
        if (video.suoni) v.play().catch(muto); else muto();
      } }),
      window.__sulMac ? h("button", { type: "button", class: "btn piccolo", text: "Apri la cartella", onclick: async () => { try { await api(base + "/apri", { cosa: "video" }); } catch (e) { toast(e.message, 5000); } } }) : null,
      puoCondividere ? h("button", { type: "button", class: "btn piccolo primario", text: "Condividi (Instagram, Foto…)", onclick: async ev => {
        const b = ev.currentTarget;
        b.disabled = true;
        try {
          const file = await caricaVideo();
          try { navigator.clipboard.writeText($(".d-da-copiare").value).catch(() => {}); } catch (e) { /* senza appunti si condivide lo stesso */ }
          await navigator.share({ files: [file] });
        } catch (e) { if (e.name === "NotAllowedError") toast("Il video è pronto: tocca di nuovo «Condividi».", 4000); else if (e.name !== "AbortError") toast("Condivisione non riuscita: " + e.message, 5000); }
        b.disabled = false;
      } }) : null,
      window.__sulMac ? null : h("a", { class: "btn piccolo leggero", href: src + "&scarica=1", download: "", text: "Scarica" })),   // sul Mac c'è la cartella
    h("div", { class: "muto piccolo", text: "Nella cartella Divulgazione del post, accanto alle slide: reel.mp4, reel-copertina.jpg e reel-didascalia.txt." + (video.cartella ? " " + video.cartella : "") }),
    guarda);
  if (puoCondividere) caricaVideo().catch(() => {});      // già in memoria quando si tocca «Condividi»
}

// ------------------------------------------------------------------ le storie
const ridisegni = [];
const nomeStoria = s => ((D.formati_storia[s.formato] || {}).nome || s.formato) + (s.formato === "scheda" ? (s.lato === "retro" ? " · retro" : " · fronte") : "");
function telaStoria(s, larg) {
  const cv = h("canvas", { class: "v-st-canvas", style: `width:${larg}px;height:${Math.round(larg * 16 / 9)}px` });
  const scala = larg * Math.min(2, window.devicePixelRatio || 1) / V.W;
  return { cv, disegna: () => V.disegnaStoria(cv, s, contesto(null), scala, { zone }) };
}
function schedaStoria(s, i) {
  const f = D.formati_storia[s.formato];
  const { cv, disegna: dis } = telaStoria(s, 210);
  const avviso = h("div", { class: "v-avviso nascosto" });
  const ridisegna = () => {
    const r = dis();
    avviso.textContent = r.senza_vignetta ? "Questo post non ha una vignetta in copertina: la storia esce con il solo testo."
      : "Il testo non entra nella pagina: va accorciato.";
    avviso.classList.toggle("nascosto", !r.tagliato && !r.senza_vignetta);
  };
  ridisegni.push(ridisegna);
  const suCambio = struttura => { salva("storie"); if (struttura && f.campi.some(c => c.se)) return disegnaStorie(); ridisegna(); };
  const colore = h("select", { "aria-label": "Colore della storia", class: "v-st-colore" }, h("option", { value: "", text: "Colore del post" }),
    Object.keys(window.Carosello.COLORI).map(k => h("option", { value: k, text: k[0].toUpperCase() + k.slice(1) })));
  colore.value = s.colore || "";
  colore.addEventListener("change", () => { ricorda(); metti(s, "colore", colore.value); salva("storie"); ridisegna(); });
  const sposta = d => { const j = i + d; if (j < 0 || j >= storie.length) return; ricorda(); storie.splice(j, 0, storie.splice(i, 1)[0]); salva("storie"); disegnaStorie(); };
  return h("article", { class: "v-storia", "data-id": s.id },
    h("div", { class: "v-st-tela" }, cv, h("div", { class: "muto piccolo", text: `Storia ${i + 1}` })),
    h("div", { class: "v-st-campi" },
      h("header", {}, h("b", { text: nomeStoria(s) }), h("span", { class: "d-spazio" }), colore,
        tasto("↑", "Sposta prima", () => sposta(-1)), tasto("↓", "Sposta dopo", () => sposta(1)),
        tasto("×", "Togli la storia", () => { ricorda(); storie.splice(i, 1); salva("storie"); disegnaStorie(); toast("Storia tolta. Con «Annulla» torna.", 3500); })),
      h("div", { class: "v-cosa muto piccolo", text: f.cosa }),
      h("div", { class: "v-campi" }, f.campi.filter(c => visibile(c, s)).map(c => campo(c, s, suCambio))),
      avviso));
}
function disegnaStorie() {
  const box = $("#v-st-elenco");
  ridisegni.length = 0;
  box.replaceChildren(...storie.map(schedaStoria));
  assesta(box);
  ridisegni.forEach(f => f());
  $("#v-n-storie").textContent = storie.length ? ` · ${storie.length}` : "";
  $("#v-st-esporta").disabled = !storie.length;
  $("#v-st-nuove").replaceChildren(h("span", { class: "etichetta", text: "Aggiungi" }),
    ...D.gruppi_storia.filter(([k]) => (D.modelli_storie[k] || []).length).map(([k, nome]) => h("button", { type: "button", class: "btn piccolo", text: "+ " + nome, onclick: () => {
      const nuove = copiaDi(D.modelli_storie[k] || []).map(x => ({ ...x, id: nuovoId() }));
      if (storie.length + nuove.length > LIM.storie) return toast(`Per un post si tengono al massimo ${LIM.storie} storie.`, 4000);
      ricorda(); storie.push(...nuove); salva("storie"); disegnaStorie();
      const prima = $(`.v-storia[data-id="${nuove[0].id}"]`); if (prima) prima.scrollIntoView({ behavior: "smooth", block: "center" });
    } })));
  disegnaStorieProposte();
}
async function chiediStorie() {
  const b = $("#v-st-chiedi");
  b.disabled = true;
  try {
    await manda();
    const { lavoro } = await api(base + "/storie/chiedi", { quali: D.storie_claude, richiesta: $("#v-st-richiesta").value });
    await seguiLavoro(lavoro, $("#v-st-av"), { suggerimento: "Le storie di Claude arrivano come proposta: si tengono o si scartano una per una." });
    storieProposta = (await api(base, undefined, "GET")).storie_proposta; $("#v-st-richiesta").value = "";
    disegnaStorieProposte();
    if (storieProposta) $("#v-st-proposta").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (e) { toast(e.message, 7000); }
  b.disabled = false;
}
async function decidiStorie(azione, storia) {
  try {
    await manda();
    const r = await api(base + "/storie/proposta", { azione, storia: storia || "" });
    if (azione.startsWith("tieni")) ricorda();
    storie = copiaDi(r.storie); storieProposta = r.storie_proposta;
    disegnaStorie();
  } catch (e) { toast(e.message, 6000); }
}
function disegnaStorieProposte() {
  const box = $("#v-st-proposta");
  box.classList.toggle("nascosto", !storieProposta);
  if (!storieProposta) return;
  riempi(box,
    h("div", { class: "v-prop-testa" }, h("b", { text: "✦ Proposta di Claude" }), h("span", { class: "muto piccolo", text: ` ${storieProposta.storie.length} storie` })),
    h("p", { class: "v-prop-dice", text: storieProposta.risposta }),
    h("div", { class: "k-tasti" },
      h("button", { type: "button", class: "btn piccolo primario", text: "Tienile tutte", onclick: () => decidiStorie("tieni_tutte") }),
      h("button", { type: "button", class: "btn piccolo leggero", text: "Scarta tutto", onclick: () => decidiStorie("scarta_tutte") })),
    h("div", { class: "v-st-proposte" }, storieProposta.storie.map(s => {
      const { cv, disegna: dis } = telaStoria(s, 150);
      ridisegni.push(dis); dis();
      return h("div", { class: "v-st-prop" }, cv, h("div", { class: "piccolo", text: nomeStoria(s) }),
        h("div", { class: "k-tasti" }, h("button", { type: "button", class: "btn piccolo", text: "Tieni", onclick: () => decidiStorie("tieni", s.id) }),
          tasto("×", "Scarta questa storia", () => decidiStorie("scarta", s.id))));
    })));
}
async function esportaStorie() {
  const b = $("#v-st-esporta"), box = $("#v-st-esporta-box");
  b.disabled = true;
  let files = [];
  try {
    await manda(); await V.pronto; await window.Carosello.caricaFoto(p, 20000, "copertina");       // la copertina di «Nuovo post» può avere una foto
    for (const [i, s] of storie.entries()) files.push(new File([await V.immagineStoria(s, contesto(null))], `storia-${String(i + 1).padStart(2, "0")}.png`, { type: "image/png" }));
  } catch (e) { toast(e.message, 6000); b.disabled = false; return; }
  b.disabled = false;
  const urls = files.map(f => URL.createObjectURL(f)), condividi = !!navigator.canShare && navigator.canShare({ files });
  const chiudi = () => { box.classList.add("nascosto"); box.replaceChildren(); urls.forEach(u => URL.revokeObjectURL(u)); };
  const dove = h("div", { class: "muto piccolo", text: (condividi ? "Da «Condividi» si mandano a Instagram o a Foto. " : "") + (window.__sulMac ? "Dal Finder si mandano al telefono con AirDrop. " : "") + "Oppure si tocca un'immagine per scaricarla." });
  box.classList.remove("nascosto");
  riempi(box,
    h("div", { class: "d-esporta-testa" }, h("b", { text: `${files.length} ${files.length === 1 ? "storia pronta" : "storie pronte"}` }), " · 1080×1920, il formato verticale delle storie"),
    h("div", { class: "d-esporta-tasti" },
      condividi ? h("button", { type: "button", class: "btn primario", text: "Condividi (Instagram, Foto…)", onclick: async () => {
        try { await navigator.share({ files }); } catch (e) { if (e.name !== "AbortError") toast("Condivisione non riuscita: " + e.message, 5000); } } }) : null,
      window.__sulMac ? h("button", { type: "button", class: "btn primario", text: "Salva nella cartella Divulgazione", onclick: async ev => {
        const fd = new FormData(), qui = ev.currentTarget; files.forEach(f => fd.append("storia", f));
        qui.disabled = true;
        try { const r = await api(base + "/storie/immagini", fd); dove.textContent = r.cartella; await api(base + "/apri", {}); toast("Salvate: si apre il Finder", 4000); }
        catch (e) { toast(e.message, 5000); }
        qui.disabled = false;
      } }) : null,
      h("button", { type: "button", class: "btn leggero", text: "Chiudi", onclick: chiudi })),
    dove,
    h("div", { class: "d-esporta-miniature v-st-miniature" }, urls.map((u, i) => h("a", { href: u, download: files[i].name, title: "Scarica " + files[i].name }, h("img", { src: u, alt: `Storia ${i + 1}` })))));
  box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// Per «Manda a Metricool» (metricool.js): le storie com'è adesso la pagina, e la loro immagine in JPEG
window.RicavaStorie = { elenco: () => storie.map((s, i) => ({ id: s.id, nome: `Storia ${i + 1} · ${nomeStoria(s)}` })),
  salva: () => manda(),
  jpeg: async id => { await V.pronto; await window.Carosello.caricaFoto(p, 20000, "copertina");      // come quando si esporta: «Nuovo post» non parte senza la foto della copertina
    return V.immagineStoria(storie.find(s => s.id === id), contesto(null), "image/jpeg"); } };

// ------------------------------------------------------------------ la pagina
function scheda(quale) {
  $$("[data-scheda]").forEach(b => b.classList.toggle("acceso", b.dataset.scheda === quale));
  $("#v-reel").classList.toggle("nascosto", quale !== "reel");
  $("#v-storie").classList.toggle("nascosto", quale !== "storie");
  $("#v-esporta").classList.toggle("nascosto", quale !== "reel");
  if (quale === "storie") { ferma(); assesta($("#v-storie")); ridisegni.forEach(f => f()); }
  else { assesta($("#v-reel")); disegna(); }
  history.replaceState(null, "", quale === "storie" ? "#storie" : location.pathname + location.search);
}
function collega() {
  $$("[data-scheda]").forEach(b => b.addEventListener("click", () => scheda(b.dataset.scheda)));
  $("#v-annulla").addEventListener("click", annulla);
  $("#v-zone").addEventListener("change", ev => { zone = ev.target.checked; disegna(); ridisegni.forEach(f => f()); });
  $("#v-play").addEventListener("click", () => (gira ? ferma() : avvia()));
  $("#v-tocco").addEventListener("click", () => (gira ? ferma() : avvia()));
  $("#v-tempo").addEventListener("input", ev => { ferma(); t = +ev.target.value; disegna(); });
  $("#v-ritmo").addEventListener("focus", ricorda);
  $("#v-ritmo").addEventListener("pointerdown", ricorda);
  $("#v-ritmo").addEventListener("input", ev => {
    if (!reel) return;
    const r = inScena(), i = V.scenaA(r, t), q0 = V.tempi(r).scene[i], dentro = q0 ? (t - q0.inizio) / q0.d : 0;
    reel.ritmo = +ev.target.value;
    const q1 = V.tempi(inScena()).scene[i]; if (q1) t = q1.inizio + dentro * q1.d;      // l'anteprima resta sullo stesso punto della scena
    cambiato();
  });
  // solo i tasti del ritmo: anche quelli delle scritte stanno in un .v-ritmo-capi, e senza [data-ritmo] toccarne uno
  // toglieva il ritmo al copione (l'anteprima e il video andavano al ritmo 1, il cursore restava dov'era)
  $$(".v-ritmo-capi button[data-ritmo]").forEach(b => b.addEventListener("click", () => { if (!reel) return; ricorda(); reel.ritmo = +b.dataset.ritmo; cambiato(); }));
  // Scritte, pagina e suoni: dopo la scelta la scena in corso riparte, così si vede e si sente subito che cosa cambia
  $$("#v-scritture button").forEach(b => b.addEventListener("click", () => { if (!reel) return; ricorda(); mostra("mio"); reel.scrittura = b.dataset.scrittura; cambiato(); rivedi(); }));
  $("#v-pagina").addEventListener("change", ev => { if (!reel) return; ricorda(); mostra("mio"); reel.pagina = ev.target.checked; cambiato(); rivedi(true); });
  $("#v-suoni").addEventListener("change", ev => { if (!reel) return; ricorda(); mostra("mio"); reel.suoni = ev.target.checked; cambiato(); if (reel.suoni) rivedi(); else S.ferma(); });
  $("#v-copertina").addEventListener("click", () => { if (!reel) return; ricorda(); mostra("mio"); reel.copertina = Math.round(t * 100) / 100; cambiato(); toast("Copertina: questo fotogramma.", 2500); });
  $("#v-copertina-vai").addEventListener("click", () => { if (!reel) return; ferma(); mostra("mio"); t = copertinaDi(reel); disegna(); });
  $("#v-copertina-auto").addEventListener("click", () => { if (!reel) return; ricorda(); delete reel.copertina; cambiato(); });
  $$("#v-cop-da button").forEach(b => b.addEventListener("click", () => {
    if (!reel) return;
    if (b.dataset.da === "mia" && !copertinaMia) return $("#v-cop-file").click();      // prima si sceglie l'immagine
    if (daDi(reel) === b.dataset.da) return;
    ricorda(); mostra("mio");
    if (b.dataset.da) reel.copertina_da = b.dataset.da; else delete reel.copertina_da;
    cambiato();
  }));
  $("#v-cop-scegli").addEventListener("click", () => $("#v-cop-file").click());
  $("#v-cop-file").addEventListener("change", ev => scegliMia(ev.target.files[0]));
  $("#v-dida").addEventListener("input", ev => {
    alta(ev.target); contaDida(); dice("Modifiche da salvare…");
    clearTimeout(timerDida); timerDida = setTimeout(() => salvaDida(ev.target.value), 800);
  });
  $("#v-dida").addEventListener("blur", ev => { if (timerDida) salvaDida(ev.target.value); });
  $("#v-dida-chiedi").addEventListener("click", chiediDida);
  $("#v-dida-copia").addEventListener("click", () => copia($("#v-dida").value));
  $("#v-dida-carosello").addEventListener("click", async () => { didaPrima = $("#v-dida").value; await salvaDida(""); mostraDida(true); });
  $("#v-dida-prima").addEventListener("click", async () => { const t = didaPrima; didaPrima = null; await salvaDida(t || ""); mostraDida(true); });
  $("#v-esporta").addEventListener("click", esportaVideo);
  $("#v-formato").addEventListener("change", aggiornaPartenza);
  $("#v-scheletro").addEventListener("click", scheletro);
  $("#v-chiedi").addEventListener("click", chiedi);
  $("#v-vuoto").addEventListener("click", () => {
    ricorda();
    reel = { formato: "libero", ritmo: D.ritmo, ...D.resa, scene: [{ id: nuovoId(), tipo: "apertura" }, { id: nuovoId(), tipo: "chiusura", ...D.chiusura }] };
    mostra("mio"); t = 0; tuttoIlReel(); salva("reel");
    const primo = $("#v-scene textarea"); if (primo) primo.focus();
  });
  $("#v-prima").addEventListener("click", async () => {
    try { await manda(); const r = await api(base + "/reel/annulla", {}); reel = copiaDi(r.reel); haPrima = r.prima; video = r.video; mostra("mio"); t = 0; tuttoIlReel(); toast("Ripreso il copione di prima. Quello sostituito resta da parte.", 4500); }
    catch (e) { toast(e.message, 5000); }
  });
  $("#v-nuova-tipo").addEventListener("change", () => { $("#v-nuova-cosa").textContent = D.tipi[$("#v-nuova-tipo").value].cosa; });
  $("#v-nuova-cosa").textContent = D.tipi[$("#v-nuova-tipo").value].cosa;
  $("#v-nuova").addEventListener("click", () => {
    if (!reel) return;
    if (reel.scene.length >= LIM.scene) return toast(`Un reel ha al massimo ${LIM.scene} scene.`, 4000);
    ricorda();
    const s = { id: nuovoId(), tipo: $("#v-nuova-tipo").value }, n = reel.scene.length;
    const dove = n && reel.scene[n - 1].tipo === "chiusura" && s.tipo !== "chiusura" ? n - 1 : n;      // prima della chiusura
    reel.scene.splice(dove, 0, s);
    mostra("mio"); disegnaScene(); cambiato(s.id);
    const el = $(`.v-scena[data-id="${s.id}"]`);
    if (el) { el.scrollIntoView({ behavior: "smooth", block: "center" }); const primo = $("textarea", el); if (primo) primo.focus({ preventScroll: true }); }
  });
  for (const [id, k] of [["#v-pillola", "pillola"], ["#v-serie", "serie"]]) {
    $(id).addEventListener("focus", ricorda);
    $(id).addEventListener("input", ev => { if (!reel) return; reel[k] = ev.target.value; cambiato(); });
  }
  $("#v-testata-post").addEventListener("click", () => { if (!reel) return; ricorda(); delete reel.pillola; delete reel.serie; aggiornaTestata(); cambiato(); });
  $("#v-butta").addEventListener("click", async () => {
    if (!reel || !confirm("Il copione viene tolto da questo post. Resta da parte: si riprende con «Torna al copione di prima».")) return;
    try { await manda(); const r = await api(base + "/reel/togli", {}); reel = null; haPrima = r.prima; video = r.video; passato.length = 0; $("#v-annulla").disabled = true; t = 0; ferma(); tuttoIlReel(); }
    catch (e) { toast(e.message, 5000); }
  });
  $("#v-st-chiedi").addEventListener("click", chiediStorie);
  $("#v-st-esporta").addEventListener("click", esportaStorie);
  // Mentre si corregge una scena, l'anteprima si ferma su quella
  $("#v-scene").addEventListener("focusin", ev => { const sc = ev.target.closest(".v-scena"); if (sc && inVista === "mio") fermoSu(sc.dataset.id); });
  window.addEventListener("resize", () => { disegna(); assesta(document); });
}

S.carica(D.suoni);                                    // le registrazioni si caricano mentre si guarda la pagina
V.pronto.then(() => {
  collega();
  tuttoIlReel(); disegnaStorie(); segnaPlay(); mostraDida(true);
  window.Carosello.caricaFoto(p, 20000, "copertina").then(() => ridisegni.forEach(f => f()));       // la foto della copertina arriva dopo: le storie si rifanno
  scheda(location.hash === "#storie" ? "storie" : "reel");
  if (proposta && !(reel && reel.scene.length)) mostra("proposta");
  disegna();
});
})();
