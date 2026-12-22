// Divulgazione · Nuovo contenuto: un post o una serie, con le scelte di Andrea (20/12/2026).
(() => {
const $ = id => document.getElementById(id);
const form = $("nv-form");
if (!form) return;
let tipo = "post", layout = "", colore = "";

// un post o una serie
form.querySelectorAll("[data-tipo]").forEach(b => b.addEventListener("click", () => {
  tipo = b.dataset.tipo;
  form.querySelectorAll("[data-tipo]").forEach(x => x.classList.toggle("acceso", x === b));
  form.querySelectorAll(".solo-post").forEach(x => x.classList.toggle("nascosto", tipo !== "post"));
  form.querySelectorAll(".solo-serie").forEach(x => x.classList.toggle("nascosto", tipo !== "serie"));
  // una serie si fa solo nei formati a tema
  document.querySelectorAll("#n-rubrica option").forEach(o => { o.disabled = tipo === "serie" && !o.dataset.serie; });
  const sel = $("n-rubrica");
  if (sel.selectedOptions[0].disabled) sel.value = [...sel.options].find(o => !o.disabled).value;
  descrivi(); anteprime();
}));

const descrivi = () => { const o = $("n-rubrica").selectedOptions[0]; $("n-rubrica-desc").textContent = o ? o.title : ""; };
$("n-rubrica").addEventListener("change", () => { descrivi(); anteprime(); });
descrivi();

form.querySelectorAll(".nv-layout [data-layout]").forEach(b => b.addEventListener("click", () => {
  layout = b.dataset.layout;
  form.querySelectorAll(".nv-layout [data-layout]").forEach(x => { x.classList.toggle("acceso", x === b); x.setAttribute("aria-pressed", x === b); });
  anteprime();
}));
form.querySelector('.nv-layout [data-layout=""]').classList.add("acceso");
form.querySelectorAll(".d-colori [data-colore]").forEach(b => b.addEventListener("click", () => {
  colore = b.dataset.colore;
  form.querySelectorAll(".d-colori [data-colore]").forEach(x => x.classList.toggle("acceso", x === b));
  anteprime();
}));
$("n-scura").addEventListener("change", anteprime);
$("n-argomento").addEventListener("input", () => { clearTimeout(anteprime.t); anteprime.t = setTimeout(anteprime, 400); });

// tre slide di prova con la grafica scelta
const LAYOUT_RUBRICA = (window.DIVULGA && window.DIVULGA.layout_rubriche) || {};
function anteprime() {
  const box = $("nv-anteprime");
  if (!box || !window.Carosello) return;
  const rub = $("n-rubrica");
  const p = {
    id: "prova", colore: colore || "lilla", layout: layout || LAYOUT_RUBRICA[rub.value] || "riquadro",
    rubrica_nome: rub.selectedOptions[0].textContent, numero: 1, chiusura_scura: $("n-scura").checked,
    gancio: $("n-argomento").value.trim() || $("n-nome").value.trim() || "Il titolo della copertina",
    sottotitolo: "Così appare il sottotitolo, sotto il gancio.",
    slide: [{ titolo: "Un titolo che dice il punto della slide", testo: "Il testo spiega e motiva il titolo in due o tre frasi complete, con il dettaglio che serve.", visivo: "aumento" }],
    in_pratica: "La conclusione operativa, in una o due frasi.",
    articolo: { titolo: "", autori: [], anno: 2020, rivista: "Rivista" }, articoli: [], tipo: "",
  };
  const voci = window.Carosello.elencoSlide(p).slice(0, 3);
  box.innerHTML = "";
  window.Carosello.pronto.then(() => voci.forEach((v, i) => {
    const cv = document.createElement("canvas");
    cv.className = "d-slide";
    window.Carosello.disegna(cv, p, v, i + 1, voci.length, 150 * Math.min(2, window.devicePixelRatio || 1) / 1080);
    box.appendChild(cv);
  }));
}
anteprime();

// le fonti
const uids = window.Bozze.sceltaArticoli($("n-articoli"), []);

// il percorso: l'obiettivo suggerisce le strutture, la struttura dà lo scheletro delle schede
const P = (window.DIVULGA || {}).percorsi;
let obiettivo = "", struttura = "";
function percorso() {
  const box = $("n-percorso");
  if (!box || !P) return;
  const ob = P.obiettivi.find(o => o.id === obiettivo), st = P.strutture[struttura];
  box.innerHTML = `<div class="k-obiettivi">${P.obiettivi.map(o => `<button type="button" class="k-ob ${o.id === obiettivo ? "acceso" : ""}" data-ob="${o.id}" title="${esc(o.descrizione)}">${esc(o.nome)}</button>`).join("")}</div>
    ${ob ? `<div class="muto piccolo nv-sotto">${esc(ob.descrizione)}</div><div class="k-strutture">${ob.strutture.map(k => `<button type="button" class="k-st ${k === struttura ? "acceso" : ""}" data-st="${k}"><b>${esc(P.strutture[k].nome)}</b><span>${esc(P.strutture[k].quando)}</span></button>`).join("")}</div>` : ""}
    ${st ? `<details class="k-scheletro" open><summary>Lo scheletro di «${esc(st.nome)}» · ${st.schede.length} schede</summary>
      <div class="muto piccolo">Copertina: ${esc(st.copertina)}</div><ol>${st.schede.map(x => `<li>${esc(x)}</li>`).join("")}</ol>
      <div class="muto piccolo">Chiusura: «${esc(st.chiusura)}». ${esc(st.attenzione)}</div></details>` : ""}`;
}
if ($("n-percorso")) {
  $("n-percorso").addEventListener("click", e => {
    const o = e.target.closest("[data-ob]"), t = e.target.closest("[data-st]");
    if (o) { obiettivo = obiettivo === o.dataset.ob ? "" : o.dataset.ob; struttura = ""; }
    else if (t) struttura = struttura === t.dataset.st ? "" : t.dataset.st;
    else return;
    percorso();
  });
  percorso();
}

// gli argomenti che lo spunto segue (tag della libreria)
let segue = [];
function argomenti() {
  const box = $("n-segue"); if (!box) return;
  box.innerHTML = segue.map(a => `<span class="chip-filtro acceso" data-arg="${esc(a)}">${esc(a)} <b aria-hidden="true">×</b></span>`).join("")
    + `<input type="text" list="n-argomenti" id="n-segue-nuovo" placeholder="${segue.length ? "Un altro argomento…" : "Scegli un tag della libreria, per esempio «estinzione»"}" aria-label="Argomento da seguire">
       <datalist id="n-argomenti">${((window.DIVULGA || {}).argomenti || []).map(a => `<option value="${esc(a)}">`).join("")}</datalist>`;
}
if ($("n-segue")) {
  $("n-segue").addEventListener("click", e => { const c = e.target.closest("[data-arg]"); if (c) { segue = segue.filter(a => a !== c.dataset.arg); argomenti(); } });
  $("n-segue").addEventListener("change", e => {
    const v = e.target.id === "n-segue-nuovo" ? e.target.value.trim() : "";
    if (v && !segue.includes(v) && segue.length < 6) { segue.push(v); argomenti(); $("n-segue-nuovo").focus(); }
  });
  argomenti();
}

// episodio di una serie dalla colonna a destra
document.querySelectorAll(".nv-episodio").forEach(b => b.addEventListener("click", () => {
  form.querySelector('[data-tipo="post"]').click();
  if ($("n-serie")) $("n-serie").value = b.dataset.serie;
  $("n-argomento").focus();
}));

function scelte() {
  return {
    rubrica: $("n-rubrica").value, argomento: $("n-argomento").value, appunto: $("n-appunto").value,
    indicazioni: $("n-indicazioni").value, annotazioni: $("n-annotazioni").value, uids: uids(),
    usa_note: $("n-note").checked, n_slide: +$("n-slide").value, serie: $("n-serie") ? $("n-serie").value : "",
    grafica: { ...(layout ? { layout } : {}), ...(colore ? { colore } : {}), chiusura_scura: $("n-scura").checked },
    ...(colore ? { colore } : {}),
    obiettivo, struttura, segue,
  };
}

form.querySelectorAll("[data-subito]").forEach(b => b.addEventListener("click", async () => {
  const tasti = form.querySelectorAll(".nv-tasti button");
  tasti.forEach(x => { x.disabled = true; });
  try {
    const r = await api("/api/redazione/post", { ...scelte(), subito: b.dataset.subito });
    if (r.lavoro) await seguiLavoro(r.lavoro, $("n-av"), { suggerimento: "Puoi cambiare pagina: ti avviso quando ha finito." });
    location.href = `/divulgazione/post/bozze/${r.post}`;
  } catch (e) { toast(e.message, 7000); tasti.forEach(x => { x.disabled = false; }); }
}));

$("n-crea-serie").addEventListener("click", async () => {
  const b = $("n-crea-serie");
  b.disabled = true;
  try {
    const r = await api("/api/redazione/serie", { ...scelte(), nome: $("n-nome").value, descrizione: $("n-appunto").value,
      episodi: $("n-episodi").value, quanti: +$("n-quanti").value });
    await seguiLavoro(r.lavoro, $("n-av"), { suggerimento: "Se gli episodi li propone Claude ci vuole un minuto o due." });
    location.href = "/divulgazione/bozze";
  } catch (e) { toast(e.message, 7000); b.disabled = false; }
});
})();
