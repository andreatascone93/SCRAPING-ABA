// Divulgazione · Bozze: i post senza data. Qui anche il riquadro «Programma» e la scelta degli articoli,
// usati pure dal banco del post (banco.js).
window.Bozze = (() => {
const D = window.DIVULGA;
const { disegna, elencoSlide, pronto } = window.Carosello;

// ---------------------------------------------------------------- articoli della libreria (idee)
function sceltaArticoli(box, iniziali, cambia) {
  const scelti = new Map((iniziali || []).map(a => [a.uid, a]));
  box.innerHTML = `
    <div class="d-scelti"></div>
    <input type="search" class="d-cerca" placeholder="Cerca per titolo, autore, rivista…" aria-label="Cerca nella libreria">
    <div class="d-risultati" role="list"></div>`;
  const input = box.querySelector(".d-cerca"), ris = box.querySelector(".d-risultati"), chip = box.querySelector(".d-scelti");
  const aggiorna = avvisa => {
    chip.innerHTML = [...scelti.values()].map(a => `<span class="chip-filtro acceso" data-uid="${a.uid}">${esc(a.titolo.slice(0, 60))}${a.titolo.length > 60 ? "…" : ""} <b aria-hidden="true">×</b></span>`).join("");
    ris.querySelectorAll("input").forEach(x => { x.checked = scelti.has(x.value); });
    if (avvisa && cambia) cambia([...scelti.keys()]);
  };
  let ultimo = 0, timer;
  const cerca = async () => {
    const n = ++ultimo;
    try {
      const r = await api(`/api/divulgazione/articoli?q=${encodeURIComponent(input.value)}`, undefined, "GET");
      if (n !== ultimo) return;
      ris.innerHTML = r.articoli.length ? r.articoli.slice(0, 12).map(a => `
        <label class="d-risultato ${a.leggibile ? "" : "muto"}" role="listitem">
          <input type="checkbox" value="${a.uid}" ${a.leggibile ? "" : "disabled"}>
          <span><b>${esc(a.titolo)}</b><br><span class="piccolo muto">${esc([a.autori, a.anno, a.rivista].filter(Boolean).join(" · "))}${a.leggibile ? "" : " · senza PDF né abstract"}</span></span>
        </label>`).join("") : `<div class="muto piccolo">Nessun articolo trovato.</div>`;
      ris._dati = Object.fromEntries(r.articoli.map(a => [a.uid, a]));
      aggiorna(false);
    } catch (e) { toast(e.message, 5000); }
  };
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(cerca, 250); });
  ris.addEventListener("change", e => {
    const a = ris._dati[e.target.value]; if (!a) return;
    if (e.target.checked) scelti.set(a.uid, a); else scelti.delete(a.uid);
    aggiorna(true);
  });
  chip.addEventListener("click", e => { const c = e.target.closest("[data-uid]"); if (c) { scelti.delete(c.dataset.uid); aggiorna(true); } });
  aggiorna(false);
  input.addEventListener("focus", () => { if (!ris.children.length) cerca(); }, { once: true });
  return () => [...scelti.keys()];
}

// ---------------------------------------------------------------- «Metti in calendario»: giorno e ora di uscita
const pop = document.getElementById("b-pop");
let daProgrammare = null;
function apriProgramma(pid, titolo, vicino) {
  daProgrammare = pid;
  pop.querySelector("#b-pop-titolo").textContent = `Quando esce «${(titolo || "").slice(0, 44)}»?`;
  pop.classList.remove("nascosto");
  const r = vicino ? vicino.getBoundingClientRect() : null;
  const larg = Math.min(340, window.innerWidth - 24);
  pop.style.width = larg + "px";
  pop.style.left = Math.max(12, Math.min(window.innerWidth - larg - 12, r ? r.left : (window.innerWidth - larg) / 2)) + "px";
  pop.style.top = Math.max(12, Math.min(window.innerHeight - 280, r ? r.bottom + 8 : 120)) + "px";
  const d = pop.querySelector("#b-pop-data");
  if (!d.value) { const t = new Date(); t.setDate(t.getDate() + 1); d.value = t.toISOString().slice(0, 10); }
  d.focus();
}
if (pop) {
  pop.querySelector(".b-pop-chiudi").addEventListener("click", () => pop.classList.add("nascosto"));
  pop.querySelector("#b-pop-metti").addEventListener("click", async e => {
    const data = pop.querySelector("#b-pop-data").value;
    if (!data) return toast("Scegli il giorno");
    e.target.disabled = true;
    try {
      const r = await api("/api/calendario/metti", { post: daProgrammare, data, ora: pop.querySelector("#b-pop-ora").value });
      toast("Messo in calendario", 2500);
      setTimeout(() => { location.href = `/divulgazione?m=${r.data.slice(0, 7)}`; }, 400);
    } catch (er) { toast(er.message, 6000); e.target.disabled = false; }
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") pop.classList.add("nascosto"); });
}

// ---------------------------------------------------------------- la pagina delle bozze
const griglia = document.getElementById("b-griglia");
if (griglia) {
  const schede = [...griglia.querySelectorAll(".b-scheda")];
  pronto.then(() => schede.forEach(el => {
    const cv = el.querySelector("canvas"), p = D.post.find(x => x.id === el.dataset.pid);
    if (!cv || !p) return;
    const voci = elencoSlide(p);
    disegna(cv, p, voci[0], 1, voci.length, 216 * Math.min(2, window.devicePixelRatio || 1) / 1080);
  }));

  // filtri
  const filtro = { stato: "", rubrica: "", serie: "", testo: "" };
  const applica = () => {
    let n = 0;
    schede.forEach(el => {
      const ok = (!filtro.stato || (filtro.stato === "nuovi" ? !!el.dataset.nuovi : el.dataset.stato === filtro.stato)) && (!filtro.rubrica || el.dataset.rubrica === filtro.rubrica)
        && (!filtro.serie || el.dataset.serie === filtro.serie) && (!filtro.testo || el.dataset.testo.includes(filtro.testo));
      el.hidden = !ok; n += ok;
    });
    document.getElementById("b-nessuna").classList.toggle("nascosto", n > 0);
  };
  document.querySelectorAll(".b-filtri [data-stato]").forEach(b => b.addEventListener("click", () => {
    document.querySelectorAll(".b-filtri [data-stato]").forEach(x => x.classList.toggle("acceso", x === b));
    filtro.stato = b.dataset.stato; applica();
  }));
  [["f-rubrica", "rubrica"], ["f-serie", "serie"]].forEach(([id, k]) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("change", () => { filtro[k] = el.value; applica(); });
  });
  const cerca = document.getElementById("f-cerca");
  if (cerca) cerca.addEventListener("input", () => { filtro.testo = cerca.value.trim().toLowerCase(); applica(); });

  // azioni sulle schede
  griglia.addEventListener("click", async e => {
    const el = e.target.closest(".b-scheda"); if (!el) return;
    const pid = el.dataset.pid;
    if (e.target.closest(".b-programma")) return apriProgramma(pid, el.querySelector(".b-titolo").textContent, e.target.closest(".b-programma"));
    const az = e.target.closest("[data-azione]"); if (!az) return;
    if (az.dataset.azione === "variante") {
      try { const r = await api("/api/bozze/variante", { settimana: "bozze", post: pid }); location.href = `/divulgazione/post/bozze/${r.post}`; }
      catch (er) { toast(er.message, 5000); }
    } else if (az.dataset.azione === "togli") {
      if (!confirm("Metto questa bozza nel cestino? Puoi rimetterla nelle bozze per 30 giorni.")) return;
      try { await api(`/api/divulgazione/bozze/${pid}/togli`, {}); location.reload(); } catch (er) { toast(er.message, 5000); }
    }
  });
}

// ritagli e cestino
document.querySelectorAll(".b-rit-via").forEach(b => b.addEventListener("click", async () => {
  const el = b.closest("[data-rid]");
  try { await api(`/api/bozze/ritaglio/${el.dataset.rid}/togli`, {}); el.remove(); } catch (e) { toast(e.message, 5000); }
}));
document.querySelectorAll(".b-ripristina").forEach(b => b.addEventListener("click", async () => {
  b.disabled = true;
  try { await api("/api/bozze/ripristina", { post: b.closest("[data-pid]").dataset.pid }); location.reload(); }
  catch (e) { toast(e.message, 5000); b.disabled = false; }
}));

// nuova idea
const boxArt = document.getElementById("i-articoli");
if (boxArt) {
  const uids = sceltaArticoli(boxArt, []);
  const salva = async scrivi => {
    const corpo = { appunto: document.getElementById("i-appunto").value, rubrica: document.getElementById("i-rubrica").value,
      argomento: document.getElementById("i-argomento").value, indicazioni: document.getElementById("i-indicazioni").value, uids: uids() };
    try {
      const r = await api("/api/bozze/idea", corpo);
      if (!scrivi) return location.reload();
      const l = await api(`/api/divulgazione/bozze/${r.post}/scrivi`, {});
      await seguiLavoro(l.lavoro, document.getElementById("i-av"), { suggerimento: "Puoi cambiare pagina: ti avviso quando ha finito." });
      location.href = `/divulgazione/post/bozze/${r.post}`;
    } catch (e) { toast(e.message, 6000); }
  };
  document.getElementById("i-salva").addEventListener("click", () => salva(false));
  document.getElementById("i-scrivi").addEventListener("click", () => salva(true));
}

return { apriProgramma, sceltaArticoli };
})();
