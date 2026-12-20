// Divulgazione · Banco del post: un post solo, con le slide grandi e le azioni sulla singola slide.
(() => {
const D = window.DIVULGA, p = D.post;
const { disegna, elencoSlide, esporta, pronto, NOMI_VISIVI } = window.Carosello;
const sez = document.querySelector(".banco");
const base = `/api/divulgazione/${D.sid}/${p.id}`;
const LARG = 290;

function attesa(f, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; }
async function segui(jid, box) {
  try { await seguiLavoro(jid, box || document.getElementById("k-av"), { suggerimento: "Puoi cambiare pagina: ti avviso quando ha finito." }); location.reload(); }
  catch (e) { toast(e.message, 6000); }
}

// ---------------------------------------------------------------- salvataggio automatico
let modifiche = {};
const salva = attesa(async () => {
  const m = modifiche; modifiche = {};
  try {
    const r = await api(base, m);
    const t = sez.querySelector(".d-da-copiare"); if (t) t.value = r.da_copiare;
  } catch (e) { toast(e.message, 5000); }
}, 800);
const salvaSubito = async () => {
  if (!Object.keys(modifiche).length) return;
  const m = modifiche; modifiche = {};
  try { await api(base, m); } catch (e) { toast(e.message, 5000); }
};
window.addEventListener("beforeunload", () => {
  if (Object.keys(modifiche).length) navigator.sendBeacon?.(base, new Blob([JSON.stringify(modifiche)], { type: "application/json" }));
});
const cambia = (campo, valore) => { modifiche[campo] = valore; salva(); ridisegna(); };

sez.querySelectorAll("[data-campo]").forEach(el => el.addEventListener("input", () => {
  const v = el.value, k = el.dataset.campo;
  if (k === "hashtag") { p.hashtag = v.split(/[\s,]+/).map(x => x.replace(/^#/, "")).filter(Boolean); cambia("hashtag", p.hashtag); }
  else { p[k] = v; cambia(k, v); }
  if (k === "gancio") sez.querySelector(".k-titolo").textContent = v || "Senza copertina";
}));
sez.querySelectorAll(".d-colore").forEach(b => b.addEventListener("click", () => {
  sez.querySelectorAll(".d-colore").forEach(x => x.classList.toggle("acceso", x === b));
  p.colore = b.dataset.colore;
  sez.style.setProperty("--d-colore", `var(--${p.colore})`); sez.style.setProperty("--d-tenue", `var(--${p.colore}-tenue)`);
  cambia("colore", p.colore);
}));
sez.querySelectorAll(".d-lay[data-layout]").forEach(b => b.addEventListener("click", () => {
  sez.querySelectorAll(".d-lay[data-layout]").forEach(x => x.classList.toggle("acceso", x === b));
  p.layout = b.dataset.layout; cambia("layout", p.layout);
}));
const scura = document.getElementById("k-scura");
if (scura) scura.addEventListener("change", () => { p.chiusura_scura = scura.checked; cambia("chiusura_scura", scura.checked); });

// ---------------------------------------------------------------- le slide, una per una
const voci = document.getElementById("k-voci");
const ridisegna = attesa(() => {
  if (!voci) return;
  const el = elencoSlide(p), scala = LARG * Math.min(2, window.devicePixelRatio || 1) / 1080;
  voci.querySelectorAll("canvas[data-n]").forEach(cv => {
    const n = +cv.dataset.n;
    if (el[n]) disegna(cv, p, el[n], n + 1, el.length, scala);
  });
}, 150);

function campiVoce(v, i) {
  if (v.tipo === "copertina") return `
    <label class="d-campo">Copertina<input type="text" data-k="gancio" value="${esc(p.gancio || "")}"></label>
    <label class="d-campo">Sottotitolo<textarea data-k="sottotitolo" rows="2">${esc(p.sottotitolo || "")}</textarea></label>
    <label class="d-campo">Simbolo in copertina<select data-k="simbolo">${Object.entries(Carosello.NOMI_SIMBOLI).map(([x, t]) => `<option value="${x}" ${x === (p.simbolo || "") ? "selected" : ""}>${t}</option>`).join("")}</select></label>`;
  if (v.tipo === "pratica") return `<label class="d-campo">Titolo della slide finale<select data-k="titolo_chiusura">${["In pratica", "In sintesi", "Da ricordare"].map(x => `<option value="${x === "In pratica" ? "" : x}" ${x === Carosello.chiusura(p) ? "selected" : ""}>${x}</option>`).join("")}</select></label>
    <label class="d-campo">${esc(Carosello.chiusura(p))}<textarea data-k="in_pratica" rows="3">${esc(p.in_pratica || "")}</textarea></label>
    <label class="d-campo">Simbolo<select data-k="simbolo_pratica">${Object.entries(Carosello.NOMI_SIMBOLI).map(([x, t]) => `<option value="${x}" ${x === (p.simbolo_pratica || "") ? "selected" : ""}>${t}</option>`).join("")}</select></label>`;
  if (v.tipo === "fonte") return `<div class="muto piccolo">La slide con ${p.tipo === "gruppo" ? "le fonti" : "la fonte"} la compone Postilla dai dati ${p.tipo === "gruppo" ? "degli articoli" : "dell'articolo"}: la citazione è sempre giusta.</div>`;
  const s = v.s, k = p.slide.indexOf(s), n = p.slide.length;
  return `
    <label class="d-campo">Titolo<input type="text" data-s="titolo" value="${esc(s.titolo)}" ${s.bloccata ? "readonly" : ""}></label>
    <label class="d-campo">Testo<textarea data-s="testo" rows="5" ${s.bloccata ? "readonly" : ""}>${esc(s.testo)}</textarea></label>
    <div class="muto piccolo">Per un elenco con i simboli: una voce per riga che comincia con ✓, ✗, →, ?, ! oppure :nome: (per esempio :casa: A casa…).</div>
    <label class="d-campo">Simbolo accanto al titolo<select data-s="simbolo" ${s.bloccata ? "disabled" : ""}>${Object.entries(Carosello.NOMI_SIMBOLI).map(([x, t]) => `<option value="${x}" ${x === (s.simbolo || "") ? "selected" : ""}>${t}</option>`).join("")}</select></label>
    <label class="d-campo">Disegno<select data-s="visivo" ${s.bloccata ? "disabled" : ""}>${Object.entries(NOMI_VISIVI).map(([x, t]) => `<option value="${x}" ${x === (s.visivo || "") ? "selected" : ""}>${t}</option>`).join("")}</select></label>
    <div class="k-attrezzi" data-k="${k}">
      <button type="button" data-m="riscrivi" ${s.bloccata ? "disabled" : ""}>✎ Riscrivi questa</button>
      <button type="button" data-m="blocca" class="${s.bloccata ? "acceso" : ""}" title="${s.bloccata ? "Sblocca" : "Blocca: Claude non la cambia"}">${s.bloccata ? "🔒 Bloccata" : "🔓 Blocca"}</button>
      <button type="button" data-m="su" ${k === 0 ? "disabled" : ""} aria-label="Sposta su" title="Sposta su">↑</button>
      <button type="button" data-m="giu" ${k === n - 1 ? "disabled" : ""} aria-label="Sposta giù" title="Sposta giù">↓</button>
      <button type="button" data-m="duplica" ${n >= 8 ? "disabled" : ""}>⧉ Duplica</button>
      <button type="button" data-m="ritaglio">✂ Ai ritagli</button>
      <button type="button" data-m="via" ${n < 2 ? "disabled" : ""} class="rosso">× Elimina</button>
    </div>
    <div class="k-riscrivi nascosto">
      <input type="text" placeholder="Cosa cambiare (facoltativo): per esempio più concreta, meno tecnica, un esempio a casa">
      <button type="button" class="btn piccolo primario" data-m="vai">Riscrivi</button>
    </div>
    <div class="avanzamento nascosto"></div>`;
}

function elencoVoci() {
  if (!voci) return;
  const el = elencoSlide(p);
  voci.innerHTML = el.map((v, n) => `
    <section class="riquadro k-voce ${v.s && v.s.bloccata ? "bloccata" : ""}" data-n="${n}">
      <div class="k-numero">${n + 1}</div>
      <canvas data-n="${n}" class="d-slide k-canvas" aria-label="Slide ${n + 1}"></canvas>
      <div class="k-campi">${campiVoce(v, n)}</div>
    </section>`).join("");
  const dopo = document.getElementById("k-dopo");
  if (dopo) dopo.innerHTML = `<option value="-1">all'inizio</option>` + p.slide.map((s, k) => `<option value="${k}" ${k === p.slide.length - 1 ? "selected" : ""}>dopo la slide ${k + 2}</option>`).join("");
  ridisegna();
}

if (voci) {
  voci.addEventListener("input", e => {
    const t = e.target;
    if (t.dataset.k) { if (t.tagName === "SELECT" && !t.value) delete p[t.dataset.k]; else p[t.dataset.k] = t.value; cambia(t.dataset.k, t.value); if (t.dataset.k === "gancio") sez.querySelector(".k-titolo").textContent = t.value; return; }
    if (!t.dataset.s) return;
    const s = elencoSlide(p)[+t.closest(".k-voce").dataset.n].s;
    if ((t.dataset.s === "visivo" || t.dataset.s === "simbolo") && !t.value) delete s[t.dataset.s]; else s[t.dataset.s] = t.value;
    cambia("slide", p.slide);
  });
  voci.addEventListener("click", async e => {
    const b = e.target.closest("button[data-m]"); if (!b) return;
    const voce = b.closest(".k-voce"), k = +voce.querySelector(".k-attrezzi").dataset.k, s = p.slide, m = b.dataset.m;
    if (m === "riscrivi") { const r = voce.querySelector(".k-riscrivi"); r.classList.toggle("nascosto"); r.querySelector("input").focus(); return; }
    if (m === "vai") {
      await salvaSubito();
      b.disabled = true;
      try { const r = await api(`/api/banco/${D.sid}/${p.id}/slide/${k}/riscrivi`, { richiesta: voce.querySelector(".k-riscrivi input").value }); await segui(r.lavoro, voce.querySelector(".avanzamento")); }
      catch (er) { toast(er.message, 6000); }
      b.disabled = false; return;
    }
    if (m === "ritaglio") {
      await salvaSubito();
      try { await api("/api/bozze/ritaglio", { settimana: D.sid, post: p.id, slide: k }); toast("Slide messa nei ritagli: la trovi nelle Bozze e qui sotto, in «Inserisci un ritaglio»", 4500); }
      catch (er) { toast(er.message, 5000); }
      return;
    }
    if (m === "blocca") { if (s[k].bloccata) delete s[k].bloccata; else s[k].bloccata = true; }
    else if (m === "su") [s[k - 1], s[k]] = [s[k], s[k - 1]];
    else if (m === "giu") [s[k + 1], s[k]] = [s[k], s[k + 1]];
    else if (m === "duplica") s.splice(k + 1, 0, { ...s[k], bloccata: undefined });
    else if (m === "via") { if (!confirm(`Tolgo la slide ${k + 2}?${s[k].bloccata ? " È bloccata." : ""} Puoi tornare indietro da «Versioni».`)) return; s.splice(k, 1); }
    s.forEach(x => { if (x.bloccata === undefined) delete x.bloccata; });
    elencoVoci(); cambia("slide", s);
  });
  voci.addEventListener("keydown", e => {
    if (e.key === "Enter" && e.target.closest(".k-riscrivi")) e.target.closest(".k-riscrivi").querySelector("[data-m='vai']").click();
  });
  document.getElementById("k-aggiungi").addEventListener("click", () => {
    if (p.slide.length >= 8) return toast("Al massimo 8 slide di testo");
    p.slide.push({ titolo: "Nuova slide", testo: "" }); elencoVoci(); cambia("slide", p.slide);
    voci.querySelector(`.k-voce[data-n="${p.slide.length}"] input`)?.select();
  });
  const ins = document.getElementById("k-inserisci");
  if (ins) ins.addEventListener("click", async () => {
    const rid = document.getElementById("k-ritaglio").value;
    if (!rid) return toast("Scegli prima un ritaglio");
    await salvaSubito();
    try { await api(`/api/banco/${D.sid}/${p.id}/ritaglio/${rid}`, { dopo: document.getElementById("k-dopo").value }); location.reload(); }
    catch (e) { toast(e.message, 5000); }
  });
  pronto.then(elencoVoci);
}

// ---------------------------------------------------------------- un pezzo di testo ai ritagli
let selezione = "";
document.addEventListener("selectionchange", () => {
  const a = document.activeElement;
  if (a && (a.tagName === "TEXTAREA" || a.tagName === "INPUT") && a.selectionEnd > a.selectionStart) selezione = a.value.slice(a.selectionStart, a.selectionEnd);
});
const btnTesto = document.getElementById("k-ritaglia-testo");
if (btnTesto) {
  btnTesto.addEventListener("pointerdown", e => e.preventDefault());   // la selezione non deve sparire
  btnTesto.addEventListener("click", async () => {
    if (!selezione.trim()) return toast("Seleziona prima un pezzo di testo in una slide o nella didascalia");
    try { await api("/api/bozze/ritaglio", { settimana: D.sid, post: p.id, testo: selezione }); toast("Messo nei ritagli", 3000); selezione = ""; }
    catch (e) { toast(e.message, 5000); }
  });
}

// ---------------------------------------------------------------- un'idea ancora da scrivere: dossier e scaletta
const boxArt = document.getElementById("k-articoli");
if (boxArt) {
  const urlIdea = `/api/redazione/${p.id}`;
  const salvaIdea = attesa(async corpo => { try { await api(`${urlIdea}/scaletta/salva`, corpo); } catch (e) { toast(e.message, 5000); } }, 600);
  window.Bozze.sceltaArticoli(boxArt, p.scelti || [], uids => salvaIdea({ uids }));
  sez.querySelectorAll("[data-idea]").forEach(el => el.addEventListener(el.tagName === "SELECT" || el.type === "checkbox" ? "change" : "input",
    () => salvaIdea({ [el.dataset.idea]: el.type === "checkbox" ? el.checked : el.value })));
  // la scaletta: una riga per slide
  const righe = document.getElementById("k-scaletta");
  const leggiScaletta = () => [...righe.querySelectorAll(".k-riga")].map(r => ({ titolo: r.querySelector("[data-r=titolo]").value,
    punti: r.querySelector("[data-r=punti]").value, visivo: r.querySelector("[data-r=visivo]").value, fonti: (r.dataset.fonti || "").split(",").filter(Boolean).map(Number) }));
  const salvaScaletta = attesa(async () => { try { await api(`${urlIdea}/scaletta/salva`, { scaletta: leggiScaletta() }); } catch (e) { toast(e.message, 5000); } }, 700);
  const riga = (x = {}) => {
    const d = document.createElement("div"); d.className = "k-riga"; d.dataset.fonti = (x.fonti || []).join(",");
    d.innerHTML = `<span class="k-riga-n"></span><div class="k-riga-campi">
      <input type="text" data-r="titolo" placeholder="Il punto della slide, come titolo" value="${esc(x.titolo || "")}">
      <textarea data-r="punti" rows="2" placeholder="Cosa dire">${esc(x.punti || "")}</textarea>
      <div class="k-riga-sotto"><select data-r="visivo">${Object.entries(NOMI_VISIVI).map(([k, t]) => `<option value="${k}" ${k === (x.visivo || "") ? "selected" : ""}>${t}</option>`).join("")}</select>
      ${(x.fonti || []).length ? `<span class="muto piccolo">fonti [${x.fonti.join(", ")}]</span>` : ""}
      <button type="button" class="btn piccolo leggero" data-r="su" title="Sposta su">↑</button><button type="button" class="btn piccolo leggero" data-r="giu" title="Sposta giù">↓</button>
      <button type="button" class="btn piccolo leggero rosso" data-r="via" title="Togli la slide">×</button></div></div>`;
    return d;
  };
  const numera = () => righe.querySelectorAll(".k-riga-n").forEach((n, i) => { n.textContent = i + 1; });
  if (righe) {
    (p.scaletta || []).forEach(x => righe.appendChild(riga(x))); numera();
    righe.addEventListener("input", salvaScaletta); righe.addEventListener("change", salvaScaletta);
    righe.addEventListener("click", e => {
      const b = e.target.closest("[data-r=su],[data-r=giu],[data-r=via]"); if (!b) return;
      const r = b.closest(".k-riga");
      if (b.dataset.r === "via") r.remove();
      else if (b.dataset.r === "su" && r.previousElementSibling) r.parentNode.insertBefore(r, r.previousElementSibling);
      else if (b.dataset.r === "giu" && r.nextElementSibling) r.parentNode.insertBefore(r.nextElementSibling, r);
      numera(); salvaScaletta();
    });
    const piu = document.getElementById("k-scaletta-piu");
    if (piu) piu.addEventListener("click", () => { righe.appendChild(riga()); numera(); righe.lastElementChild.querySelector("input").focus(); });
  }
  // togliere un punto del dossier
  sez.querySelectorAll(".k-dossier [data-via]").forEach(b => b.addEventListener("click", async () => {
    b.closest("li").remove();
    const resto = [...sez.querySelectorAll(".k-dossier li")].map(li => li.dataset.punto);
    try { await api(`${urlIdea}/scaletta/salva`, { dossier: resto }); } catch (e) { toast(e.message, 5000); }
  }));
  const lancia = async (btn, url) => {
    btn.disabled = true;
    await salvaSubito();
    try { const r = await api(url, {}); await segui(r.lavoro); } catch (er) { toast(er.message, 6000); }
    btn.disabled = false;
  };
  const bs = document.getElementById("k-scaletta-prepara");
  if (bs) bs.addEventListener("click", () => {
    if (p.scaletta && p.scaletta.length && !confirm("Claude rifà dossier e scaletta da capo: le tue correzioni alla scaletta si perdono. Procedo?")) return;
    lancia(bs, `${urlIdea}/scaletta`);
  });
  const bw = document.getElementById("k-scrivi");
  if (bw) bw.addEventListener("click", () => lancia(bw, `${urlIdea}/scrivi`));
}

// ---------------------------------------------------------------- versioni
sez.querySelectorAll("[data-versione]").forEach(b => b.addEventListener("click", async () => {
  if (!confirm("Torno a questa versione? Quella di adesso resta tra le versioni, puoi riprenderla.")) return;
  await salvaSubito();
  try { await api(`/api/banco/${D.sid}/${p.id}/versione/${b.dataset.versione}`, {}); location.reload(); } catch (e) { toast(e.message, 5000); }
}));

// ---------------------------------------------------------------- azioni sul post
sez.querySelectorAll("[data-azione]").forEach(el => el.addEventListener("click", async () => {
  const a = el.dataset.azione;
  if (a === "approva" || a === "pubblicato" || a === "bozza") {
    try { await api(base, { ...modifiche, stato: a === "approva" ? "approvato" : a }); modifiche = {}; location.reload(); } catch (e) { toast(e.message, 5000); }
  } else if (a === "copia") {
    await salvaSubito();
    copia(sez.querySelector(".d-da-copiare").value);
  } else if (a === "immagini") {
    esporta(sez, p, el);
  } else if (a === "programma") {
    await salvaSubito();
    window.Bozze.apriProgramma(p.id, p.gancio || p.appunto || "Idea", el);
  } else if (a === "sposta") {
    if (!confirm("Tolgo il post dal calendario? Torna nelle bozze così com'è.")) return;
    await salvaSubito();
    try { await api("/api/calendario/togli", { settimana: D.sid, post: p.id }); location.href = `/divulgazione/post/bozze/${p.id}`; } catch (e) { toast(e.message, 5000); }
  } else if (a === "variante") {
    await salvaSubito();
    try { const r = await api("/api/bozze/variante", { settimana: D.sid, post: p.id }); location.href = `/divulgazione/post/bozze/${r.post}`; } catch (e) { toast(e.message, 5000); }
  } else if (a === "modifica") {
    const richiesta = sez.querySelector(".d-richiesta").value.trim();
    if (!richiesta) return toast("Scrivi prima cosa cambiare");
    await salvaSubito();
    try { const r = await api(`${base}/modifica`, { richiesta }); await segui(r.lavoro); } catch (e) { toast(e.message, 6000); }
  } else if (a === "rifai") {
    if (!confirm("Claude riscrive il post da capo, rileggendo le fonti (le slide bloccate restano). Il testo di adesso resta tra le versioni. Procedo?")) return;
    await salvaSubito();
    try { const r = await api(`${base}/rifai`, { indicazioni: sez.querySelector(".d-richiesta").value.trim() || p.indicazioni || "" }); await segui(r.lavoro); }
    catch (e) { toast(e.message, 6000); }
  } else if (a === "togli") {
    if (!confirm("Metto il post nel cestino? Resta recuperabile per 30 giorni, dalle Bozze.")) return;
    try { await api(`${base}/togli`, {}); location.href = D.sid === "bozze" ? "/divulgazione/bozze" : "/divulgazione"; } catch (e) { toast(e.message, 5000); }
  }
}));
})();
