// I suoni dei reel (dal 22/12/2026). Ogni gesto del reel ha il suo suono, registrato dal vero: i tasti di una
// macchina da scrivere quando un titolo si batte, la matita sul foglio quando una frase si scrive, il ticchettio
// di una sveglia nei conti alla rovescia, la pagina di carta quando si passa alla scena dopo.
// Quali suoni e in che istante lo dice verticale.js (Verticale.suoni). Qui si caricano le registrazioni
// (static/suoni/, di pubblico dominio: vedi CREDITI.md), si suonano nell'anteprima e si monta la traccia audio
// del video, che il server unisce ai fotogrammi. Niente effetti: solo volume, lato e dissolvenze.
window.Suoni = (() => {
const SR = 48000;
// Quanto pesa ogni famiglia nel missaggio (le registrazioni sono già a un livello comune per famiglia)
const VOLUME = { tasto: .9, spazio: .9, campanello: .9, penna: 1, tratto: .9, evidenziatore: 1, pagina: 1, tic: .9, tac: .9, scarta: 1, urlo: .9 };
// Suoni continui: se ne suona un pezzo lungo quanto il gesto (gli altri sono colpi singoli, sempre interi)
const STRISCE = new Set(["penna", "tratto", "evidenziatore"]);
const AureaFrazione = .618034;

let banco = null, caricamento = null;
// Carica e decodifica le registrazioni: { famiglia: [indirizzi] }. Non ha bisogno di un gesto di chi usa la pagina.
function carica(elenco) {
  if (caricamento) return caricamento;
  const Fuori = window.OfflineAudioContext || window.webkitOfflineAudioContext;
  if (!Fuori || !elenco || !Object.keys(elenco).length) return (caricamento = Promise.resolve(null));
  const dec = new Fuori(1, 1, SR);
  caricamento = (async () => {
    const b = {};
    await Promise.all(Object.entries(elenco).map(async ([famiglia, indirizzi]) => {
      const fatti = await Promise.all(indirizzi.map(async u => {
        try {
          const r = await fetch(u);
          if (!r.ok) throw new Error("risposta " + r.status);
          return await dec.decodeAudioData(await r.arrayBuffer());
        } catch (e) { console.warn("Suono non caricato:", u, e.message); return null; }
      }));
      b[famiglia] = fatti.filter(Boolean);
    }));
    banco = Object.values(b).some(x => x.length) ? b : null;
    return banco;
  })();
  return caricamento;
}
const pronto = () => !!banco;
const famiglie = () => (banco ? Object.fromEntries(Object.entries(banco).map(([k, v]) => [k, v.length])) : {});

// La catena d'uscita, uguale nell'anteprima e nel video: una curva che arrotonda i rari picchi troppo alti (due
// colpi caduti nello stesso istante) invece di tosarli. Fino a GINOCCHIO il suono passa com'è; oltre si piega e
// non supera mai TETTO (circa 1 dB sotto il massimo: è il margine che serve alla compressione del video).
const GINOCCHIO = .7, TETTO = .89;
function catena(ctx) {
  const ingresso = ctx.createGain(), curva = ctx.createWaveShaper(), n = 2049, c = new Float32Array(n);
  ingresso.gain.value = .5;                                  // la curva vede il segnale a metà: copre fino a due volte il massimo
  for (let i = 0; i < n; i++) {
    const x = (i / (n - 1) * 2 - 1) * 2, a = Math.abs(x);
    c[i] = Math.sign(x) * (a <= GINOCCHIO ? a : GINOCCHIO + (TETTO - GINOCCHIO) * Math.tanh((a - GINOCCHIO) / (TETTO - GINOCCHIO)));
  }
  curva.curve = c;
  ingresso.connect(curva); curva.connect(ctx.destination);
  return ingresso;
}
// Mette in programma un suono: q = { s, t, d, g, p, v }, «quando» è l'istante del contesto in cui cade q.t,
// «salta» i secondi del suono già passati (l'anteprima ripresa a metà).
function metti(ctx, uscita, q, quando, salta = 0) {
  const lista = banco && banco[q.s];
  if (!lista || !lista.length) return null;
  const v = Math.abs(Math.round(q.v || 0)), buf = lista[v % lista.length];
  const src = ctx.createBufferSource(), vol = ctx.createGain(), g = (VOLUME[q.s] ?? .8) * (q.g ?? 1);
  src.buffer = buf;
  let fine;
  if (STRISCE.has(q.s)) {
    const d = Math.max(.12, q.d || .4) - salta;
    if (d <= .03) return null;
    const entra = Math.min(.03, d / 4), esce = Math.min(.09, d / 3);
    src.loop = true;
    vol.gain.setValueAtTime(0, quando);
    vol.gain.linearRampToValueAtTime(g, quando + entra);
    vol.gain.setValueAtTime(g, quando + d - esce);
    vol.gain.linearRampToValueAtTime(0, quando + d);
    src.start(quando, (v * AureaFrazione % 1 * buf.duration + salta) % buf.duration);     // ogni volta da un punto diverso
    fine = quando + d + .02;
    src.stop(fine);
  } else {
    if (salta >= buf.duration - .02) return null;
    src.playbackRate.value = 1 + ((v % 9) - 4) * .006;       // un filo più acuto o più grave: due colpi non sono mai identici
    if (salta > 0) { vol.gain.setValueAtTime(0, quando); vol.gain.linearRampToValueAtTime(g, quando + .015); }
    else vol.gain.value = g;
    src.start(quando, salta);
    fine = quando + buf.duration - salta;
  }
  src.connect(vol);
  if (ctx.createStereoPanner && q.p) { const lato = ctx.createStereoPanner(); lato.pan.value = Math.max(-1, Math.min(1, q.p)); vol.connect(lato); lato.connect(uscita); }
  else vol.connect(uscita);
  return { src, vol, fine };
}

// ---------------------------------------------------------------- la traccia audio del video
function wav(buf) {
  const n = buf.length, canali = Math.min(2, buf.numberOfChannels), dati = new DataView(new ArrayBuffer(44 + n * canali * 2));
  const scrivi = (o, s) => { for (let i = 0; i < s.length; i++) dati.setUint8(o + i, s.charCodeAt(i)); };
  scrivi(0, "RIFF"); dati.setUint32(4, 36 + n * canali * 2, true); scrivi(8, "WAVEfmt ");
  dati.setUint32(16, 16, true); dati.setUint16(20, 1, true); dati.setUint16(22, canali, true);
  dati.setUint32(24, buf.sampleRate, true); dati.setUint32(28, buf.sampleRate * canali * 2, true);
  dati.setUint16(32, canali * 2, true); dati.setUint16(34, 16, true); scrivi(36, "data"); dati.setUint32(40, n * canali * 2, true);
  const ch = []; for (let c = 0; c < canali; c++) ch.push(buf.getChannelData(c));
  let picco = 0;
  for (let c = 0; c < canali; c++) for (let i = 0; i < n; i++) { const a = Math.abs(ch[c][i]); if (a > picco) picco = a; }
  const k = picco > .97 ? .97 / picco : 1;                   // per sicurezza: mai oltre il massimo
  let o = 44;
  for (let i = 0; i < n; i++) for (let c = 0; c < canali; c++) { dati.setInt16(o, Math.round(Math.max(-1, Math.min(1, ch[c][i] * k)) * 32767), true); o += 2; }
  return { blob: new Blob([dati], { type: "audio/wav" }), picco };
}
// Monta tutti i suoni in una traccia lunga quanto il video. Restituisce { blob (WAV a 16 bit), picco, suoni } o null.
async function traccia(suoni, durata) {
  await caricamento;
  const Fuori = window.OfflineAudioContext || window.webkitOfflineAudioContext;
  if (!banco || !Fuori || !(durata > 0)) return null;
  const ctx = new Fuori(2, Math.ceil(durata * SR), SR), uscita = catena(ctx);
  let messi = 0;
  (suoni || []).forEach(q => { if (q.t < durata && metti(ctx, uscita, q, Math.max(0, q.t))) messi++; });
  if (!messi) return null;
  return { ...wav(await ctx.startRendering()), suoni: messi };
}

// ---------------------------------------------------------------- l'anteprima
let vivo = null, inCorso = [], giro = 0, t0ctx = null, t0reel = 0;
function contesto() {
  if (vivo) return vivo;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  try { if (navigator.audioSession) navigator.audioSession.type = "playback"; } catch (e) { /* solo su Safari: suona anche con il tasto silenzioso */ }
  const ctx = new Ctx({ latencyHint: "interactive" });
  vivo = { ctx, uscita: catena(ctx) };
  return vivo;
}
// Fa partire i suoni dal secondo del reel che «daDove()» dice in quel momento. Va chiamata dentro il gesto (il tocco
// su ▶): fuori da un gesto il browser può tenere fermo l'audio, e allora l'anteprima gira muta.
function suona(suoni, daDove) {
  ferma();
  const c = banco && contesto();
  if (!c) return;
  const mio = ++giro, { ctx, uscita } = c;
  const parti = () => {
    if (mio !== giro || ctx.state !== "running") return;
    const da = daDove(), ora = ctx.currentTime + .06;
    t0ctx = ora; t0reel = da;
    (suoni || []).forEach(q => { const n = metti(ctx, uscita, q, ora + Math.max(0, q.t - da), Math.max(0, da - q.t)); if (n) inCorso.push(n); });
  };
  if (ctx.state === "running") parti(); else ctx.resume().then(parti).catch(() => {});
}
function ferma() {
  giro++; t0ctx = null;
  if (!vivo) return;
  const ora = vivo.ctx.currentTime;
  inCorso.forEach(({ src, vol, fine }) => {
    try {
      if (fine > ora) { vol.gain.cancelScheduledValues(ora); vol.gain.setValueAtTime(vol.gain.value, ora); vol.gain.linearRampToValueAtTime(0, ora + .03); src.stop(ora + .04); }
    } catch (e) { /* già finito */ }
  });
  inCorso = [];
}
// Il secondo del reel che si sta sentendo adesso nell'anteprima (null se non sta suonando). Tra il momento in cui
// il browser manda il suono e quello in cui esce dalle casse passa un attimo (con le cuffie senza fili anche due
// decimi di secondo): l'immagine lo aspetta.
function orologio() {
  if (!vivo || t0ctx == null || vivo.ctx.state !== "running") return null;
  const ritardo = Math.min(.4, (vivo.ctx.baseLatency || 0) + (vivo.ctx.outputLatency || 0));
  return t0reel + Math.max(0, vivo.ctx.currentTime - ritardo - t0ctx);
}
// Fa sentire un suono solo (per provarlo)
function prova(famiglia, variante = 0) {
  const c = banco && contesto();
  if (!c) return;
  const fai = () => { const n = metti(c.ctx, c.uscita, { s: famiglia, t: 0, d: 1.2, g: 1, p: 0, v: variante }, c.ctx.currentTime + .03); if (n) inCorso.push(n); };
  if (c.ctx.state === "running") fai(); else c.ctx.resume().then(fai).catch(() => {});
}

return { carica, pronto, famiglie, traccia, suona, ferma, orologio, prova, VOLUME };
})();
