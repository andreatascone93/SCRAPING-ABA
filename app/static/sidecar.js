// Foglio degli appunti sganciato sull'iPad (iPad collegato come secondo schermo del Mac, Sidecar).
// Solo nello Studio, nella finestra dell'app sul Mac e solo con l'iPad collegato compare il tasto
// «Foglio sull'iPad»: il PDF resta sul Mac, sull'iPad va solo il foglio, che segue la pagina che leggi.
// Senza premerlo, il foglio resta agganciato accanto al PDF come sempre.
(function () {
  const CSS = `.sidecar-tasto[hidden]{display:none!important}
#sidecar-msg{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);z-index:9999;background:#22201c;color:#fff;padding:10px 16px;border-radius:12px;font-size:14px;max-width:560px;box-shadow:0 8px 28px rgba(0,0,0,.18);transition:opacity .3s;opacity:0;pointer-events:none}
#sidecar-msg.errore{background:#8a2b1f}
.reader.solo-foglio .pw,.reader.solo-foglio #linguetta,.reader.solo-foglio #v-scambia,.reader.solo-foglio .grip,.reader.solo-foglio #affianca,
.reader.solo-foglio #chiudi,.reader.solo-foglio #foglio,.reader.solo-foglio .focus,.reader.solo-foglio .seg,.reader.solo-foglio #indietro,
.reader.solo-foglio .pages,.reader.solo-foglio .hint,.reader.solo-foglio #altro{display:none!important}
.reader.solo-foglio .sheet{transform:none!important;border-left:0;box-shadow:none;transition:none}
.reader.sganciato .sheet,.reader.sganciato #linguetta,.reader.sganciato #foglio{display:none!important}`;
  const ICONA = '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="3" width="16" height="18" rx="2.5"/><path d="M10 18h4"/><path d="m14.5 6.5 3 3-6 6H8.5v-3Z"/></svg>';
  const X = '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  let api = null, tasto = null;

  function messaggio(t, errore) {
    let el = document.getElementById('sidecar-msg');
    if (!el) { el = document.createElement('div'); el.id = 'sidecar-msg'; document.body.appendChild(el); }
    el.textContent = t; el.className = errore ? 'errore' : ''; el.style.opacity = 1;
    clearTimeout(el._t); el._t = setTimeout(() => { el.style.opacity = 0; }, errore ? 6000 : 2500);
  }

  // Finestra del Mac: un tasto nella barra dello Studio, che sgancia o riaggancia il foglio.
  function tastoMac(stato) {
    const altro = document.querySelector('#bar #altro');
    if (!altro) return;
    if (!tasto) {
      tasto = document.createElement('button');
      tasto.type = 'button'; tasto.className = 'sbtn sidecar-tasto';
      tasto.addEventListener('click', async () => {
        try {
          const r = tasto.dataset.aperto === '1' ? await api.chiudi_ipad() : await api.apri_su_ipad(location.pathname);
          if (r && r.messaggio) messaggio(r.messaggio, !r.ok);
          setTimeout(aggiorna, 400);
        } catch (x) { messaggio("Non riesco a raggiungere l'iPad", true); }
      });
      altro.parentNode.insertBefore(tasto, altro);
    }
    const aperto = !!stato.aperto;
    tasto.hidden = !stato.collegato && !aperto;
    tasto.dataset.aperto = aperto ? '1' : '0';
    tasto.title = aperto ? 'Riporta il foglio degli appunti accanto al PDF' : "Sposta il foglio degli appunti sull'iPad; il PDF resta qui";
    tasto.innerHTML = aperto ? X + '<span>Riaggancia il foglio</span>' : ICONA + "<span>Foglio sull'iPad</span>";
    if (typeof window.__sganciato === 'function') window.__sganciato(aperto);
  }

  // Finestra sull'iPad: solo il foglio, e un tasto per riportarlo sul Mac.
  function tastoIpad() {
    if (document.getElementById('taccuino-chiudi')) return;
    const b = document.createElement('button');
    b.type = 'button'; b.id = 'taccuino-chiudi'; b.className = 'sbtn';
    b.innerHTML = X + '<span>Riporta sul Mac</span>';
    b.addEventListener('click', () => api.chiudi_ipad());
    const bar = document.querySelector('#bar');
    if (bar) bar.appendChild(b); else document.body.appendChild(b);
  }

  async function aggiorna() {
    let stato;
    try { stato = await api.ipad(); } catch (x) { return; }
    if (stato.qui === 'ipad') tastoIpad(); else tastoMac(stato);
  }

  function avvia() {
    if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.ipad) return;
    if (!document.querySelector('#studio.reader')) return;           // solo nel lettore dello Studio
    api = window.pywebview.api;
    aggiorna(); setTimeout(aggiorna, 900); setInterval(aggiorna, 3000);
  }

  const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
  if (window.pywebview && window.pywebview.api) avvia();
  else window.addEventListener('pywebviewready', avvia, { once: true });
})();
