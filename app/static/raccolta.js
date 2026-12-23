// Divulgazione · Reel: tutti i reel in un posto solo (pagina divulgazione_reel.html; i dati li prepara ricava.raccolta()).
// Le copertine dei reel ricavati dai post le disegna il motore dei reel (verticale.js) dal copione: sono sempre
// quelle di adesso, anche quando il video non è ancora stato esportato. Dove un copione non c'è (un reel con te
// presente, o un reel rimasto con il solo video) la pagina mette la copertina salvata accanto al video. «Guarda»
// apre il video esportato; se non c'è, fa girare il reel dal copione con i suoi suoni (suoni.js). Qui non si
// corregge niente: per correggere un reel si apre la sua pagina.
(() => {
const D = window.RACCOLTA, V = window.Verticale, S = window.Suoni;
if (!D) return;
const voci = D.voci || [];
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const secondi = s => (+s || 0).toLocaleString("it-IT", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " s";
const orologio = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const peso = b => (b > 1e6 ? (b / 1e6).toFixed(1).replace(".", ",") + " MB" : Math.round(b / 1e3) + " kB");
const quando = il => (il && il.length >= 16 ? `il ${il.slice(8, 10)}/${il.slice(5, 7)} alle ${il.slice(11, 16)}` : "");
const ICONA = { play: '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="m7 4 13 8-13 8Z"/></svg>',
                pausa: '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5v14M15 5v14"/></svg>' };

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

// ------------------------------------------------------------------ il disegno: contesto, copertina, misura
// La testata viene dal post e si può riscrivere nel reel: come nella pagina del reel (ricava.js)
const contesto = x => ({ colore: x.colore,
  pillola: x.reel && x.reel.pillola != null ? x.reel.pillola : (x.testata || {}).pillola,
  serie: x.reel && x.reel.serie != null ? x.reel.serie : (x.testata || {}).serie });
// La copertina, con la stessa regola della pagina del reel (copertinaDi in ricava.js: le due vanno cambiate insieme):
// quella scelta a mano, altrimenti un momento fermo della prima scena. Di un'apertura: il titolo scritto, il testo
// sotto finito (la matita se n'è andata) e, se c'è un conto, prima che parta; di un'altra scena: quando è scritta tutta
function copertinaDi(r) {
  const tm = V.tempi(r), q = tm.scene[0];
  if (r.copertina != null) return Math.min(r.copertina, Math.max(0, tm.durata - .05));
  if (!q) return 0;
  const m = q.m, tutto = Math.max(0, q.d - m.uscita - .05);
  if (r.scene[0].tipo !== "apertura" || !m.titolo) return tutto;
  const c = Math.max(m.titolo.vis + 1.2, m.testo ? m.testo.vis + .9 : 0);
  return Math.min(m.conto ? Math.min(c, m.conto.t0 - .02) : c, tutto);
}
const scalaDi = cv => Math.min(1, (cv.clientWidth || 220) * Math.min(2, window.devicePixelRatio || 1) / V.W);
const dalCopione = x => x.tipo === "post" && !!x.reel && !!V;

function copertine() {
  $$("#rc-griglia .rc-voce").forEach(el => {
    const x = voci[+el.dataset.i], cv = $("canvas", el);
    if (!x || !cv || !dalCopione(x)) return;
    try {
      V.disegnaReel(cv, x.reel, copertinaDi(x.reel), contesto(x), scalaDi(cv));
      $(".rc-durata", el).textContent = secondi(V.durata(x.reel));
    } catch (e) { console.warn("Copertina del reel non disegnata:", x.titolo, e); }
  });
}

// ------------------------------------------------------------------ quali reel si vedono
function filtra(quale) {
  let visti = 0;
  $$("#rc-griglia .rc-voce").forEach(el => {
    const si = quale === "tutti" || (quale === "video") === (el.dataset.video === "1");
    el.hidden = !si;
    if (si) visti++;
  });
  $$("#rc-filtri button").forEach(b => { const acceso = b.dataset.filtro === quale; b.classList.toggle("acceso", acceso); b.setAttribute("aria-pressed", acceso); });
  $("#rc-nessuno").classList.toggle("nascosto", visti > 0);
}

// ------------------------------------------------------------------ il reel che gira dal copione
// Come l'anteprima della pagina del reel: le immagini seguono l'orologio dei suoni, e alla fine si ricomincia.
function anteprima(x, cv, comandi, tocco) {
  const r = x.reel, o = contesto(x), d = V.durata(r);
  let t = 0, gira = false, ultimo = 0, vivo = true;
  const play = h("button", { type: "button", class: "btn piccolo rc-g-play" });
  const barra = h("input", { type: "range", min: 0, max: d.toFixed(2), step: .01, value: 0, "aria-label": "Posizione nel reel" });
  const ora = h("span", { class: "rc-g-ora" });
  comandi.replaceChildren(play, barra, ora);
  const segna = () => {
    play.innerHTML = gira ? ICONA.pausa : ICONA.play;
    play.setAttribute("aria-label", gira ? "Ferma il reel" : "Fai partire il reel");
    tocco.setAttribute("aria-label", gira ? "Ferma il reel" : "Fai partire il reel");
  };
  const disegna = () => {
    V.disegnaReel(cv, r, t, o, scalaDi(cv));
    ora.textContent = `${orologio(t)} / ${orologio(d)}`;
    if (document.activeElement !== barra || gira) barra.value = t.toFixed(2);
  };
  // i suoni partono dal punto in cui è il reel; vanno chiesti dentro un tocco, altrimenti il browser li tiene fermi
  const suona = () => { if (!S) return; if (r.suoni === false || !S.pronto()) return S.ferma(); S.suona(V.suoni(r, o), () => t); };
  function passo(adesso) {
    if (!gira || !vivo) return;
    t += Math.min(.1, (adesso - ultimo) / 1000); ultimo = adesso;
    const audio = S ? S.orologio() : null;
    if (audio != null) t = Math.abs(audio - t) > .05 ? audio : t + (audio - t) * .1;
    if (t >= d) { t = 0; suona(); }
    disegna();
    requestAnimationFrame(passo);
  }
  const avvia = () => {
    if (gira || !vivo) return;
    if (t >= d - .05) t = 0;
    gira = true; ultimo = performance.now(); segna(); suona(); requestAnimationFrame(passo);
  };
  const ferma = () => { gira = false; if (S) S.ferma(); segna(); };
  const cambia = () => (gira ? ferma() : avvia());
  play.addEventListener("click", cambia);
  tocco.addEventListener("click", cambia);
  barra.addEventListener("input", () => { ferma(); t = Math.max(0, Math.min(+barra.value || 0, d)); disegna(); });
  segna(); disegna();
  return { avvia, ferma, chiudi: () => { vivo = false; ferma(); }, stato: () => ({ t, gira, durata: d }) };
}

// ------------------------------------------------------------------ «Guarda»: il reel in grande
let aperto = null;                                   // quello che si sta guardando: serve alle prove e a non aprirne due
function guarda(x) {
  const haVideo = !!(x.video && x.guarda), haCopione = dalCopione(x);
  if (!haVideo && !haCopione) { location.href = x.link; return; }
  if (aperto) aperto.spegni();
  const src = haVideo ? `${x.guarda}?v=${encodeURIComponent(x.video.il || "")}` : "";
  // la copertina salvata accanto al video tiene il riquadro finché il video non parte (Safari, senza, lo lascia vuoto)
  const ferma = haVideo && x.copertina ? `${x.copertina}?v=${encodeURIComponent(x.video.il || "")}` : null;
  const schermo = h("div", { class: "rc-g-schermo" }), comandi = h("div", { class: "rc-g-comandi" });
  let giro = null, modo = "";
  const fermaTutto = () => {
    if (giro) { giro.chiudi(); giro = null; }
    const v = $("video", schermo);
    if (v) { v.pause(); v.removeAttribute("src"); v.load(); }
  };
  // Tra il video esportato e il copione si sceglie solo quando non dicono più la stessa cosa
  const scelte = haVideo && haCopione && x.video.superato ? h("div", { class: "k-viste rc-g-scelte", role: "group", "aria-label": "Che cosa guardare" },
    h("button", { type: "button", "data-modo": "video", text: "Video esportato", onclick: () => mostra("video") }),
    h("button", { type: "button", "data-modo": "copione", text: "Copione di adesso", onclick: () => mostra("copione") })) : null;
  function mostra(quale) {
    fermaTutto();
    modo = quale;
    if (quale === "video") {
      const v = h("video", { src, poster: ferma, controls: true, playsinline: true, loop: true });
      schermo.replaceChildren(v);
      comandi.replaceChildren();
      // con l'audio parte dentro questo tocco; se il browser non vuole, parte muto e l'audio si riaccende dai comandi.
      // Parte da play(), non dall'attributo autoplay: è da play() che le prove dal vivo lo zittiscono
      v.play().catch(() => { v.muted = true; v.play().catch(() => {}); });
    } else {
      const cv = h("canvas", { width: 540, height: 960 }), tocco = h("button", { type: "button", class: "rc-g-tocco" });
      schermo.replaceChildren(cv, tocco);
      giro = anteprima(x, cv, comandi, tocco);
      giro.avvia();
    }
    if (scelte) $$("button", scelte).forEach(b => { const acceso = b.dataset.modo === quale; b.classList.toggle("acceso", acceso); b.setAttribute("aria-pressed", acceso); });
  }

  // Per mandarlo a Instagram con la sua didascalia («Condividi») si passa dalla pagina del reel: qui si guarda e si ritrova
  const apriCartella = async () => {
    try { await api(x.tipo === "post" ? `/api/ricava/${x.sid}/${x.pid}/apri` : `/api/presente/${x.id}/apri`, { cosa: "video" }); }
    catch (e) { toast(e.message, 5000); }
  };

  const v = x.video;
  const racconto = haVideo
    ? `Video salvato ${quando(v.il)}`.trim() + (v.durata ? ` · ${secondi(v.durata)}` : "") + (v.peso ? ` · ${peso(v.peso)}` : "") + (x.tipo === "post" ? (v.suoni ? " · con i suoni" : " · muto") : "")
    : "Non ancora esportato: qui gira dal copione, com'è adesso. Il video si esporta dalla pagina del reel.";
  const mc = x.metricool;
  const suMetricool = !mc ? "" : mc.stato === "programmato" && mc.quando ? `In programma su Metricool: esce ${mc.quando}.`
    : mc.stato === "pubblicato" && mc.quando ? `Pubblicato da Metricool ${mc.quando}.` : mc.nome + ".";
  const dialogo = h("dialog", { class: "dialogo rc-dialogo", "aria-label": `Reel: ${x.titolo}`, style: `--d-colore: var(--${x.colore}); --d-tenue: var(--${x.colore}-tenue)` },
    h("button", { type: "button", class: "rc-g-chiudi", "aria-label": "Chiudi", title: "Chiudi", text: "✕", onclick: () => dialogo.close() }),
    h("div", { class: "rc-g" },
      h("div", { class: "rc-g-telefono" }, schermo, comandi),
      h("div", { class: "rc-g-info" },
        h("div", { class: "rc-tipo", text: x.tipo === "post" ? (contesto(x).pillola || "Dal post") : "Con te presente" }),
        h("h3", { text: x.titolo }),
        h("div", { class: "muto piccolo", text: x.tipo === "post" ? [x.dove, x.reel ? `${x.reel.scene.length} ${x.reel.scene.length === 1 ? "scena" : "scene"}` : ""].filter(Boolean).join(" · ") : x.cosa }),
        scelte,
        h("p", { class: "rc-g-racconto", text: racconto }),
        suMetricool ? h("p", { class: "rc-g-racconto rc-g-mc", text: suMetricool }) : null,
        haVideo && v.superato ? h("div", { class: "rc-g-nota", text: (x.tipo === "post" ? "Il copione" : "Il montaggio") + " è cambiato dopo questa esportazione: per il video aggiornato va esportato di nuovo." }) : null,
        h("div", { class: "rc-g-tasti" },
          h("a", { class: "btn primario", href: x.link, text: haVideo && !v.superato ? "Apri il reel" : "Apri il reel per esportarlo" }),
          haVideo && window.__sulMac ? h("button", { type: "button", class: "btn", text: "Apri la cartella", onclick: apriCartella }) : null,
          haVideo && !window.__sulMac ? h("a", { class: "btn leggero", href: src + "&scarica=1", download: "", text: "Scarica" }) : null))));
  document.body.appendChild(dialogo);
  // Si spegne una volta sola: quando si chiude, e prima di aprirne un altro (i suoni fermati dopo fermerebbero quelli nuovi)
  let spento = false;
  const spegni = () => {
    if (spento) return;
    spento = true; fermaTutto(); dialogo.remove();
    if (aperto && aperto.dialogo === dialogo) aperto = null;
  };
  dialogo.addEventListener("click", ev => {                     // un tocco fuori dal riquadro lo chiude
    const q = dialogo.getBoundingClientRect();
    if (ev.target === dialogo && (ev.clientX < q.left || ev.clientX > q.right || ev.clientY < q.top || ev.clientY > q.bottom)) dialogo.close();
  });
  dialogo.addEventListener("close", spegni);
  dialogo.showModal();
  aperto = { dialogo, voce: x, modo: () => modo, giro: () => giro, spegni };
  mostra(haVideo ? "video" : "copione");
}

// ------------------------------------------------------------------ si parte
const griglia = $("#rc-griglia");
if (griglia) {
  griglia.addEventListener("click", ev => {
    const b = ev.target.closest("[data-guarda]"), el = b && b.closest(".rc-voce");
    if (el && voci[+el.dataset.i]) guarda(voci[+el.dataset.i]);
  });
  $$("#rc-filtri button").forEach(b => b.addEventListener("click", () => filtra(b.dataset.filtro)));
  // una copertina salvata che non arriva (il file tolto a mano mentre la pagina è aperta) si toglie: sotto resta la carta
  $$("img.rc-copertina", griglia).forEach(im => {
    const via = () => im.remove();
    if (im.complete && !im.naturalWidth) via(); else im.addEventListener("error", via, { once: true });
  });
  if (V) V.pronto.then(copertine);
  // le registrazioni dei suoni servono solo dove un reel può girare dal copione
  if (S && voci.some(x => dalCopione(x) && (!x.video || x.video.superato))) S.carica(D.suoni);
}
window.Raccolta = { guarda, aperto: () => aperto, copertinaDi };
})();
