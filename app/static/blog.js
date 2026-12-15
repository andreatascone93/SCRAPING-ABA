// Blog «Variabile indipendente»: elenco, impostazioni del sito, pubblicazione, editor dell'articolo.
(() => {
const $ = (s, el = document) => el.querySelector(s);

// ------------------------------------------------------------ pagina del blog
const stato = $("#b-cf");
async function controllaCloudflare() {
  if (!stato) return;
  try {
    const s = await api("/api/blog/cloudflare", undefined, "GET");
    const collega = $("#b-collega");
    if (s.collegato) { stato.textContent = "Cloudflare collegato" + (s.account ? ` (${s.account})` : ""); collega.classList.add("nascosto"); }
    else {
      stato.textContent = s.node ? "Cloudflare non è ancora collegato." : "Per pubblicare serve collegare Cloudflare (una volta sola).";
      collega.classList.remove("nascosto");
    }
  } catch (e) { stato.textContent = ""; }
}
controllaCloudflare();

const collega = $("#b-collega");
if (collega) collega.addEventListener("click", async () => {
  try {
    await api("/api/blog/collega", {});
    toast("Si è aperta una finestra del Terminale: segui le istruzioni, poi torna qui.", 7000);
    let giri = 0;
    const t = setInterval(async () => { await controllaCloudflare(); if (++giri > 20 || collega.classList.contains("nascosto")) clearInterval(t); }, 15000);
  } catch (e) { toast(e.message, 6000); }
});

const pubblica = $("#b-pubblica");
if (pubblica) pubblica.addEventListener("click", async () => {
  if (!confirm("Pubblico il sito con gli articoli approvati? Sarà visibile a tutti.")) return;
  pubblica.disabled = true;
  try {
    const r = await api("/api/blog/pubblica", {});
    const esito = await seguiLavoro(r.lavoro, $("#b-av"));
    toast(`Pubblicato: ${esito.indirizzo}`, 6000);
    setTimeout(() => location.reload(), 1200);
  } catch (e) { toast(e.message, 8000); pubblica.disabled = false; controllaCloudflare(); }
});

const salvaPref = $("#bp-salva");
if (salvaPref) salvaPref.addEventListener("click", async () => {
  const v = id => ($("#" + id) || {}).value;
  const dati = { nome: v("bp-nome"), descrizione: v("bp-descrizione"), autore: v("bp-autore"), ruolo: v("bp-ruolo"),
                 ordine: v("bp-ordine"), piva: v("bp-piva"), email: v("bp-email"), chi_sono: v("bp-chi") };
  if (!$("#bp-progetto").disabled) dati.progetto = v("bp-progetto");
  try { await api("/api/blog/preferenze", dati); toast("Impostazioni salvate"); setTimeout(() => location.reload(), 600); }
  catch (e) { toast(e.message, 6000); }
});

// ------------------------------------------------------------ editor dell'articolo
const ed = $(".b-editor");
if (!ed) return;
const aid = ed.dataset.id;
const salvato = $("#b-salvato");
function conta() {
  const t = $('[data-campo="testo"]').value, n = (t.match(/[\p{L}\p{N}_]+/gu) || []).length;
  $('[data-per="testo"]').textContent = `${n} parole · ${Math.max(1, Math.round(n / 220))} min`;
  const d = $('[data-campo="descrizione"]').value.length;
  $('[data-per="descrizione"]').textContent = `${d}/155`;
}
conta();
async function salva(dati) {
  salvato.textContent = "Salvo…";
  try { await api(`/api/blog/${aid}`, dati); salvato.textContent = "Salvato."; return true; }
  catch (e) { salvato.textContent = e.message; toast(e.message, 6000); return false; }
}
const attese = {};
ed.querySelectorAll("[data-campo]").forEach(el => el.addEventListener("input", () => {
  conta();
  if (el.dataset.campo === "titolo") $("#b-titolo-vista").textContent = el.value;
  clearTimeout(attese[el.dataset.campo]);
  attese[el.dataset.campo] = setTimeout(() => salva({ [el.dataset.campo]: el.value }), 900);
}));
function tutto() {
  const d = {};
  ed.querySelectorAll("[data-campo]").forEach(el => { d[el.dataset.campo] = el.value; });
  Object.values(attese).forEach(clearTimeout);
  return d;
}
ed.querySelectorAll("button[data-stato]").forEach(b => b.addEventListener("click", async () => {
  if (await salva({ ...tutto(), stato: b.dataset.stato })) location.reload();
}));
$("#b-vedi").addEventListener("click", () => salva(tutto()));
$("#b-rifai").addEventListener("click", async () => {
  if (!confirm("Claude riscrive l'articolo da capo: le tue correzioni andranno perse. Procedo?")) return;
  try {
    const r = await api(`/api/blog/${aid}/rifai`, {});
    await seguiLavoro(r.lavoro, $("#b-av"), { suggerimento: "Puoi cambiare pagina: ti avviso quando ha finito." });
    location.reload();
  } catch (e) { toast(e.message, 6000); }
});
$("#b-togli").addEventListener("click", async () => {
  if (!confirm("Elimino questo articolo? Se è già online, sparirà dal sito alla prossima pubblicazione.")) return;
  try { await api(`/api/blog/${aid}/togli`, {}); location.href = "/blog"; } catch (e) { toast(e.message, 6000); }
});
})();
