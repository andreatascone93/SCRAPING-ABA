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
