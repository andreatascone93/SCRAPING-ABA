// Divulgazione · Calendario: i post programmati, mese per mese (20/12/2026).
// Trascinare un post su un giorno lo sposta; trascinare un post «pronto» delle bozze lo programma.
// Sull'iPad, dove trascinare è scomodo, le stesse azioni sono nel menu ⋯ e in «Scegli la data».
(() => {
const D = window.DIVULGA || {};
const griglia = document.getElementById("cal-griglia");
const pop = document.getElementById("cal-pop");

// miniature delle copertine dei post pronti
window.Carosello.pronto.then(() => document.querySelectorAll(".cal-pronto").forEach(el => {
  const p = (D.pronti || []).find(x => x.id === el.dataset.pid), cv = el.querySelector("canvas");
  if (!p || !cv) return;
  const voci = window.Carosello.elencoSlide(p);
  window.Carosello.disegna(cv, p, voci[0], 1, voci.length, 72 * Math.min(2, window.devicePixelRatio || 1) / 1080);
}));

async function esegui(url, corpo, messaggio) {
  try {
    const r = await api(url, corpo), mc = r && r.metricool;       // se il post è su Metricool, dico com'è andata anche là
    toast(mc ? mc.messaggio : messaggio, mc ? (mc.ok ? 4000 : 9000) : 2500);
    setTimeout(() => location.reload(), mc ? (mc.ok ? 1500 : 4000) : 400);
  }
  catch (e) { toast(e.message, 6000); }
}
const sposta = (el, data, ora) => esegui("/api/calendario/sposta",
  { settimana: el.dataset.sid, post: el.dataset.pid, data, ...(ora !== undefined ? { ora } : {}) }, "Spostato");
const metti = (pid, data, ora = "") => esegui("/api/calendario/metti", { post: pid, data, ora }, "Messo in calendario");

// ---------------------------------------------------------------- trascinare
let trascinato = null;
document.addEventListener("dragstart", e => {
  const el = e.target.closest(".cal-post, .cal-pronto");
  if (!el) return;
  trascinato = el;
  el.classList.add("trascina");
  e.dataTransfer.effectAllowed = "move";
  try { e.dataTransfer.setData("text/plain", el.dataset.pid); } catch (er) { /* */ }
});
document.addEventListener("dragend", () => {
  if (trascinato) trascinato.classList.remove("trascina");
  trascinato = null;
  document.querySelectorAll(".cal-giorno.sopra").forEach(x => x.classList.remove("sopra"));
});
if (griglia) {
  griglia.addEventListener("dragover", e => {
    const g = e.target.closest(".cal-giorno");
    if (!g || !trascinato) return;
    e.preventDefault();
    griglia.querySelectorAll(".cal-giorno.sopra").forEach(x => x !== g && x.classList.remove("sopra"));
    g.classList.add("sopra");
  });
  griglia.addEventListener("drop", e => {
    const g = e.target.closest(".cal-giorno");
    if (!g || !trascinato) return;
    e.preventDefault();
    const el = trascinato;
    if (el.classList.contains("cal-pronto")) metti(el.dataset.pid, g.dataset.data);
    else if (el.closest(".cal-giorno") !== g) sposta(el, g.dataset.data);
  });
}

// ---------------------------------------------------------------- riquadro data e ora
function apriData(titolo, { data = "", ora = "", vicino = null, tasti }) {
  pop.querySelector("#cal-pop-titolo").textContent = titolo;
  pop.querySelector("#cal-pop-data").value = data || new Date().toISOString().slice(0, 10);
  pop.querySelector("#cal-pop-ora").value = ora || "";
  const box = pop.querySelector("#cal-pop-tasti");
  box.innerHTML = "";
  tasti.forEach(([testo, fn, classe]) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "btn piccolo " + (classe || ""); b.textContent = testo;
    b.onclick = () => fn(pop.querySelector("#cal-pop-data").value, pop.querySelector("#cal-pop-ora").value);
    box.appendChild(b);
  });
  pop.classList.remove("nascosto");
  const r = vicino ? vicino.getBoundingClientRect() : null, larg = Math.min(340, window.innerWidth - 24);
  pop.style.width = larg + "px";
  pop.style.left = Math.max(12, Math.min(window.innerWidth - larg - 12, r ? r.left : (window.innerWidth - larg) / 2)) + "px";
  pop.style.top = Math.max(12, Math.min(window.innerHeight - 260, r ? r.bottom + 8 : 140)) + "px";
  pop.querySelector("#cal-pop-data").focus();
}
pop.querySelector(".b-pop-chiudi").addEventListener("click", () => pop.classList.add("nascosto"));

document.querySelectorAll(".cal-scegli").forEach(b => b.addEventListener("click", () => {
  const el = b.closest(".cal-pronto");
  apriData(`Quando esce «${el.querySelector("b").textContent.slice(0, 40)}»?`, {
    vicino: b, tasti: [["Metti in calendario", (d, o) => d ? metti(el.dataset.pid, d, o) : toast("Scegli il giorno"), "primario"]] });
}));

// ---------------------------------------------------------------- menu ⋯ di un post
let menu = null;
function chiudiMenu() { if (menu) { menu.remove(); menu = null; } }
document.addEventListener("click", e => {
  const b = e.target.closest(".cal-menu-btn");
  if (!b) { if (menu && !e.target.closest(".cal-menu")) chiudiMenu(); return; }
  e.preventDefault();
  chiudiMenu();
  const el = b.closest(".cal-post"), stato = el.dataset.stato, vuoto = el.classList.contains("vuoto");
  const voci = [];
  if (!vuoto) voci.push(["Apri nel banco", () => { location.href = `/divulgazione/post/${el.dataset.sid}/${el.dataset.pid}`; }]);
  if (stato !== "pubblicato") voci.push(["Cambia giorno o ora…", () => {
    const g = el.closest(".cal-giorno");
    apriData("Sposta il post", { data: g ? g.dataset.data : "", ora: el.dataset.ora, vicino: b,
      tasti: [["Sposta", (d, o) => d ? sposta(el, d, o) : toast("Scegli il giorno"), "primario"]] });
  }]);
  const mc = el.dataset.mc || "", M = window.Metricool;
  if (D.metricool && M && stato === "approvato" && el.closest(".cal-giorno")) {
    if (!mc || ["fermo", "errore", "sparito"].includes(mc)) voci.push([mc ? "Manda di nuovo a Metricool…" : "Manda a Metricool…", () => M.manda(el.dataset.sid, el.dataset.pid)]);
    if (mc === "da_aggiornare") voci.push(["Aggiorna su Metricool…", () => M.manda(el.dataset.sid, el.dataset.pid)]);
    if (mc === "data_diversa") voci.push(["Sposta anche su Metricool", () => M.sposta(el.dataset.sid, el.dataset.pid)]);
  }
  if (D.metricool && M && ["programmato", "da_aggiornare", "data_diversa", "da_fermare"].includes(mc)) voci.push(["Ferma su Metricool", () => M.ferma(el.dataset.sid, el.dataset.pid)]);
  if (stato === "approvato") voci.push(["Segna come pubblicato", () => esegui("/api/calendario/pubblicato", { settimana: el.dataset.sid, post: el.dataset.pid, pubblicato: true }, "Segnato come pubblicato")]);
  if (stato === "pubblicato") voci.push(["Segna come non pubblicato", () => esegui("/api/calendario/pubblicato", { settimana: el.dataset.sid, post: el.dataset.pid, pubblicato: false }, "Di nuovo da pubblicare")]);
  if (stato !== "pubblicato") voci.push([vuoto ? "Togli questo riquadro vuoto" : "Togli dal calendario (torna nelle bozze)", () => {
    if (!vuoto && !confirm("Tolgo il post dal calendario? Torna nelle bozze così com'è.")) return;
    esegui("/api/calendario/togli", { settimana: el.dataset.sid, post: el.dataset.pid }, vuoto ? "Tolto" : "Tornato nelle bozze");
  }, "rosso"]);
  menu = document.createElement("div");
  menu.className = "d-menu cal-menu";
  voci.forEach(([t, fn, cl]) => { const x = document.createElement("button"); x.type = "button"; x.textContent = t; if (cl) x.className = cl; x.onclick = () => { chiudiMenu(); fn(); }; menu.appendChild(x); });
  document.body.appendChild(menu);
  const r = b.getBoundingClientRect();
  menu.style.left = Math.max(8, Math.min(window.innerWidth - 260, r.left - 200)) + "px";
  menu.style.top = (r.bottom + window.scrollY + 4) + "px";
});
document.addEventListener("keydown", e => { if (e.key === "Escape") { chiudiMenu(); pop.classList.add("nascosto"); } });
if (D.metricool && window.Metricool) window.Metricool.controlla();
// un riquadro vuoto del vecchio piano non ha un banco da aprire
document.querySelectorAll(".cal-post.vuoto .cal-post-link").forEach(a => a.addEventListener("click", e => e.preventDefault()));
})();
