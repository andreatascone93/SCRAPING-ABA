// Tasto «Taccuino sull'iPad»: compare solo nella finestra dell'app sul Mac e solo quando
// l'iPad è collegato come secondo schermo (Sidecar). Apre lo Studio a tutto schermo sull'iPad:
// da un articolo apre quell'articolo, altrimenti lo scaffale dello Studio.
(function () {
  const ICONA = '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="3" width="16" height="18" rx="2.5"/><path d="M10 18h4"/><path d="m14.5 6.5 3 3-6 6H8.5v-3Z"/></svg>';
  const CSS = `.sidecar-tasto[hidden]{display:none!important}
#sidecar-msg{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);z-index:9999;background:#22201c;color:#fff;padding:10px 16px;border-radius:12px;font-size:14px;max-width:560px;box-shadow:0 8px 28px rgba(0,0,0,.18);transition:opacity .3s;opacity:0;pointer-events:none}
#sidecar-msg.errore{background:#8a2b1f}`;
  let api = null, stato = { collegato: false };
  const tasti = [];

  function crea(classe, testo, dove, prima) {
    if (!dove) return;
    const b = document.createElement(dove.tagName === 'NAV' ? 'a' : 'button');
    if (b.tagName === 'BUTTON') b.type = 'button'; else b.href = '#';
    b.className = classe + ' sidecar-tasto'; b.hidden = true;
    b.innerHTML = ICONA + '<span>' + testo + '</span>';
    b.title = "Apri il taccuino sullo schermo dell'iPad";
    b.addEventListener('click', ev => { ev.preventDefault(); apri(); });
    dove.insertBefore(b, prima || null); tasti.push(b);
  }

  async function apri() {
    try {
      const r = await api.apri_su_ipad(location.pathname);
      messaggio(r && r.messaggio ? r.messaggio : 'Aperto sull\'iPad', r && !r.ok);
    } catch (x) { messaggio('Non riesco ad aprire il taccuino sull\'iPad', true); }
  }

  function messaggio(t, errore) {
    if (typeof window.toast === 'function') return window.toast(t, errore ? 6000 : 2800);
    let el = document.getElementById('sidecar-msg');
    if (!el) { el = document.createElement('div'); el.id = 'sidecar-msg'; document.body.appendChild(el); }
    el.textContent = t; el.className = errore ? 'errore' : ''; el.style.opacity = 1;
    clearTimeout(el._t); el._t = setTimeout(() => { el.style.opacity = 0; }, errore ? 6000 : 2500);
  }

  async function aggiorna() {
    try { stato = await api.ipad(); } catch (x) { stato = { collegato: false }; }
    if (stato.qui === 'ipad') { tasti.forEach(b => b.remove()); return; }   // siamo già sull'iPad
    tasti.forEach(b => { b.hidden = !stato.collegato; });
  }

  function avvia() {
    if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.ipad) return;
    api = window.pywebview.api;
    const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    // nel menu a sinistra dell'app
    const nav = document.querySelector('.laterale nav.nav');
    if (nav) crea('', 'Taccuino sull\'iPad', nav, nav.querySelector('a[href="/importa"]'));
    // nella scheda di un articolo, accanto a «Studia»
    const studia = document.querySelector('.azioni a[href^="/studio/"]');
    if (studia) crea('btn', 'Studia sull\'iPad', studia.parentNode, studia.nextSibling);
    // nello Studio, nella barra in alto
    const altro = document.querySelector('#bar #altro');
    if (altro) crea('sbtn', 'Sull\'iPad', altro.parentNode, altro);
    aggiorna(); setInterval(aggiorna, 3000);
  }

  if (window.pywebview && window.pywebview.api) avvia();
  else window.addEventListener('pywebviewready', avvia, { once: true });
})();
