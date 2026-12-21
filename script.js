// ---------- Sounds ----------
const welcomeSound = new Audio('/mp3/welcome.mp3');
const mailSound = new Audio('/mp3/yougotmail.mp3');

function bindSound(el, sound) {
  if (!el) return;
  el.addEventListener('click', () => {
    sound.currentTime = 0;
    sound.play().catch(() => {});
  });
}
bindSound(document.getElementById('welcomeImg'), welcomeSound);
bindSound(document.getElementById('mailImg'), mailSound);

// ---------- Copyright-Jahr ----------
const yearEl = document.getElementById('year');
if (yearEl) yearEl.textContent = new Date().getFullYear();

// ---------- Besucherzaehler (server-side, file-persistent) ----------
// app.py speichert pro Visitor-ID (Cookie + IP/UA-Hash Fallback) genau einmal.
// F5 zaehlt nicht hoch, derselbe Browser bleibt gleiche ID.
//
// Endpoint laeuft jetzt unter https://search.glappa.de/api/counter/ (Standard-
// Port 443 via Apache reverse_proxy). Vorher war's home.glappa.de:8080 direkt
// — Port 8080 wird in Mobilfunk / Office-WLAN oft geblockt, daher der Wechsel.
(function () {
  const el = document.getElementById('visitorCounter');
  if (!el) return;

  // Bestimme Counter-Endpoint je nach Umgebung.
  // home/search.glappa.de: SAME-ORIGIN via Apache-Proxy (/api/counter) →
  //   kein CORS, First-Party-Cookie, bombensicher.
  // Webhoster glappa.de (kein Backend): cross-origin zur VPS (CORS-Allowlist).
  const h = location.hostname;
  const isLocal = (h === 'localhost' || h === '127.0.0.1'
                   || h.startsWith('192.168.') || h.startsWith('10.'));
  let base;
  if (isLocal) {
    base = `${location.protocol}//${h}:8080/counter`;
  } else if (h === 'home.glappa.de' || h === 'search.glappa.de') {
    base = '/api/counter';                       // same-origin
  } else {
    base = 'https://home.glappa.de/api/counter'; // glappa.de → cross-origin
  }
  const site = (location.pathname.split('/').filter(Boolean).slice(-1)[0] || 'index')
                 .replace(/\.html$/, '');

  fetch(`${base}/visit?site=${encodeURIComponent(site)}`, {
    method: 'POST', credentials: 'include',
  })
    .then(r => r.json())
    .then(d => { el.textContent = String(d.count || 0).padStart(7, '0'); })
    .catch((err) => {
      console.warn('[counter] POST failed, trying GET fallback:', err);
      // GET-Fallback ohne Cookie — zeigt zumindest die aktuelle Zahl an,
      // auch wenn third-party-cookies geblockt sind.
      fetch(`${base}/visits?site=${encodeURIComponent(site)}`)
        .then(r => r.json())
        .then(d => { el.textContent = String(d.count || 0).padStart(7, '0'); })
        .catch(() => { el.textContent = '0000000'; });
    });
})();

// ---------- Zentrale Navigation (Single Source of Truth) ----------
// Nav-Eintraege NUR HIER pflegen. Beim Laden wird der Inhalt JEDER
// <nav class="nav"> (auf allen Seiten) hiermit ueberschrieben — inkl.
// korrekter relativer Pfade je nach Verzeichnistiefe und automatischer
// "current"-Markierung der aktuellen Seite. Die hartkodierte Nav in den
// HTML-Dateien bleibt als No-JS-Fallback erhalten.
(function () {
  // href ist root-relativ (von der Seitenwurzel). external:true => absolute
  // URL in neuem Tab. Reihenfolge = Anzeige-Reihenfolge.
  const NAV_ITEMS = [
    { label: '← Glappa',     href: 'index.html' },
    { label: 'Terminal',          href: 'terminal.html' },
    { label: 'Video',             href: 'page1.html' },
    { label: 'Bounce',            href: 'bounce.html' },
    { label: 'Home',              href: 'home/index.html' },
    { label: 'Search',            href: 'https://search.glappa.de/', external: true },
    { label: 'SUPER Secret Page', href: 'secret/pilzskip.html' },
  ];

  const navs = document.querySelectorAll('nav.nav, [data-glappa-nav]');
  if (!navs.length) return;

  // Aktuelle Seite als root-relativen Pfad + Verzeichnistiefe bestimmen.
  const path      = location.pathname;
  const segs      = path.split('/').filter(Boolean);
  const endsSlash = path.endsWith('/');
  const depth     = endsSlash ? segs.length : Math.max(0, segs.length - 1);
  const prefix    = '../'.repeat(depth);
  let current     = segs.join('/');
  if (endsSlash || current === '') current = (current ? current + '/' : '') + 'index.html';

  navs.forEach(nav => {
    // Kern-Eintraege + optionale seitenspezifische Extras (data-nav-extra,
    // Format: "Label::href|Label2::href2", href ebenfalls root-relativ).
    const items = NAV_ITEMS.slice();
    const extra = nav.getAttribute('data-nav-extra');
    if (extra) {
      extra.split('|').forEach(pair => {
        const idx = pair.indexOf('::');
        if (idx > 0) items.push({ label: pair.slice(0, idx).trim(), href: pair.slice(idx + 2).trim() });
      });
    }

    nav.innerHTML = items.map(item => {
      const a = document.createElement('a');
      a.href = item.external ? item.href : prefix + item.href;
      a.innerHTML = item.label;
      if (item.external) { a.target = '_blank'; a.rel = 'noopener'; }
      if (!item.external && item.href === current) a.className = 'current';
      return a.outerHTML;
    }).join('<span class="sep">|</span>');
  });
})();

// ---------- Random Marquee-Sprueche (dynamic, refresh per cycle) ----------
(function () {
  const SAYINGS = [
    // Retro / Web 1.0
    '★ WELCOME 2 THE WEB ★', '★ AOL KEYWORD: GLAPPA ★',
    '★ BEST VIEWED IN NETSCAPE 4 ★', '★ POWERED BY DIAL-UP ★',
    '★ MY OTHER SITE IS A MYSPACE ★', '★ Y2K SURVIVAL KIT INSIDE ★',
    '★ HAMSTERDANCE 4EVER ★', '★ SIGN MY GUESTBOOK ★',
    '★ DO NOT DEFLECT MAGNETIC TAPE ★', '★ UNDER CONSTRUCTION ★',
    '★ BEST VIEWED IN 800x600 ★', '★ POWERED BY ANGELFIRE ★',
    '★ THIS PAGE LOADED IN 47 SECONDS ★', '★ U R VISITOR #1337 ★',

    // Meme klassiker
    '★ ALL UR BASE R BELONG 2 US ★', '★ HACK THE PLANET ★',
    '★ MORE COWBELL ★', '★ THE CAKE IS A LIE ★',
    '★ I CAN HAS CHEEZBURGER? ★', '★ NO STEP ON SNEK ★',
    '★ DRINK YOUR OVALTINE ★', '★ POG CHAMP ★',
    '★ THIS IS FINE ★', '★ AND I OOP ★',
    '★ SUSSY BAKA ★', '★ GIGACHAD APPROVED ★',
    '★ SKIBIDI TOILET ★', '★ FANUM TAX ★',

    // Glappa-Flavor
    '★ GREETZ 2 ALL MY HOMIES ★', '★ THANX 4 VISITING ★',
    '★ HONK IF U LOVE GIFS ★', '★ ARE WE COOL YET ★',
    '★ FIRST RULE: DONT TALK ABOUT GLAPPA ★', '★ GLAPPA APPROVED ★',
    '★ TOUCH GRASS LATER ★', '★ INSERT COIN 2 CONTINUE ★',
    '★ THIS IS NOT A DRILL ★', '★ MADE WITH 100% RECYCLED PIXELS ★',
    '★ GLAPPA: ITS LIT ★',

    // Kaomoji & ASCII
    '( ͡° ͜ʖ ͡°) RAISE UR DONGERS ( ͡° ͜ʖ ͡°)',
    'ʕ•ᴥ•ʔ KUMA SAYS HI ʕ•ᴥ•ʔ',
    '¯\\_(ツ)_/¯ SHRUG IT OFF',
    '(╯°□°)╯︵ ┻━┻ FLIP IT', '┬─┬ ノ( ゜-゜ノ) PUT IT BACK',
    '( •_•) ( •_•)>⌐■-■ (⌐■_■) DEAL WITH IT',
    '(づ｡◕‿‿◕｡)づ HUGS FROM GLAPPA',
    '(◕‿◕✿) HAVE A NICE DAY',
    'ಠ_ಠ ARE U STILL THERE', 'ʘ‿ʘ HIIII',
    '≧◉◡◉≦ KAWAII MODE', '( •̀ᴗ•́ )و SUCCESS',
    '٩(◕‿◕)۶ YAYYY', '(ㆆ_ㆆ) SUSPICIOUS',
    '(╬ ಠ益ಠ) RAGE QUIT', 'ᕦ(ò_óˇ)ᕤ STRONK',
    '(҂◡_◡)  ᕤ NO BRAINS', '(˵ ͡° ͜ʖ ͡°˵) YOU KNOW',
    'd(⌐□_□)b VIBIN',

    // Geek / Code
    '404: COOLNESS NOT FOUND', 'HTTP 200 OK / VIBES ACCEPTED',
    'sudo rm -rf /world', 'CTRL+ALT+CHILL',
    '01001000 01001001 :)', 'cd / && rm -rf monday',
    'while(coffee--) { code(); }', 'git push --force --to-prod',
    'CSS IS NOT TURING COMPLETE BUT IT TRIES',
    'THERE ARE 10 TYPES OF PEOPLE', '> select cool from glappa;',
    'STACK OVERFLOW: NOT TODAY', '127.0.0.1 - HOME SWEET HOME',
    'PING glappa.de 64 bytes of fun',

    // ASCII / Glitch
    '▀▄▀▄ LOADING... PLEASE WAIT ▄▀▄▀',
    '▓▒░ ENTER THE VOID ░▒▓',
    '[█████████████░░░] 87%',
    '[▓▓▓▓▓░░░░░░░░░░] 33% FUN',
    '╔═══╗ ERROR ╔═══╗',
    '░░░ GLITCH IN THE MATRIX ░░░',
    '▌║█║▌ BUFFER OVERFLOW ▌║█║▌',
    '╳╳╳ FATAL EXCEPTION ╳╳╳',
    '◢◤ DANGER ◢◤ DANGER ◢◤',

    // Y2K / 2000s vibes
    '♫ DANCING IN THE SERVER ROOM ♪',
    '♪ DIAL-UP MODEM NOISES ♪',
    'WARNING: HIGH RADNESS DETECTED',
    'THE INTERNET IS A SERIES OF TUBES',
    'NEW: ANIMATED CURSORS!', 'GET YOUR FREE IPOD!',
    'YOU HAVE WON $1,000,000', 'BONZI BUDDY MISSES YOU',
    'PLEASE INSERT FLOPPY DISK #2',
    'ASL? 25/M/INTERNET', 'BRB MOM CALLING',
    'TRRRRR-DRRRRRR-EEEEEE (modem)',

    // Random absurdity
    'BANANAS HAVE NO BONES', 'EVERY CAT IS A LIQUID',
    'COWS ARE SECRETLY VOTING', 'THE MOON IS A HOLOGRAM',
    'PIGEONS ARE GOVERNMENT DRONES', 'HOT POCKETS = COLD CENTERS',
    'WHY IS THE SKY ALWAYS BLUE WHEN U LOOK UP',
    '★ DRINK MORE WATER ★', '★ DID U FEED THE CAT ★',
    '★ STRETCH YOUR SHOULDERS ★', '★ U R DOING GREAT ★',
  ];

  function pickN(arr, n) {
    const pool = arr.slice();
    const out = [];
    while (out.length < n && pool.length) {
      out.push(pool.splice(Math.floor(Math.random() * pool.length), 1)[0]);
    }
    return out;
  }
  function freshText() {
    return pickN(SAYINGS, 4).join('   ✦   ') + '   ';
  }

  document.querySelectorAll('.marquee span').forEach(span => {
    span.textContent = freshText();
    const dur = 22 + Math.random() * 16;  // 22-38s per loop
    span.style.animation = 'scroll-left ' + dur.toFixed(1) + 's linear infinite';
    // Nach jedem Scroll-Durchlauf neuen Text setzen -> es kommen
    // staendig neue Spruche durch
    span.addEventListener('animationiteration', () => {
      span.textContent = freshText();
    });
  });
})();

// ---------- Laufschriften ein- und ausblenden ----------
// Rechtsklick auf eine: ein kleines Menue mit zwei Haken, oben und unten zeigen. Gilt auf allen Seiten (localStorage).
// Ohne eigene Wahl sind sie da, ausser eine Seite sagt <html data-laufschrift="aus"> (das Terminal): dort sind sie
// erst aus, und man schaltet sie im Fenster "Aussehen" ein (window.glappaLaufschrift). Dort bleibt von einer
// ausgeblendeten nichts stehen; auf den anderen Seiten ein duenner Streifen, ein Rechtsklick darauf holt sie zurueck.
// Das Terminal merkt sich seine Wahl getrennt: was man dort aus- oder einschaltet, gilt nur dort, die anderen Seiten
// teilen sich ihre eigene. (Bis Ende 2026 hiess die gemeinsame "glappaLaufschrift", die behaelt jetzt das Terminal,
// damit dort alles bleibt, wie es war; die anderen Seiten fangen mit "glappaLaufschriftSeiten" frisch an.)
// Der Platz, den sie im Body freihielt, wird um ihre Hoehe kleiner, --mq-frei sagt, um wie viel.
(function () {
  const html = document.documentElement, still = html.dataset.laufschrift === 'aus';
  const KEY = still ? 'glappaLaufschrift' : 'glappaLaufschriftSeiten';
  const STREIFEN = still ? 0 : 6;
  const leisten = { oben: document.querySelector('.marquee--top'), unten: document.querySelector('.marquee--bottom') };
  if (!leisten.oben && !leisten.unten) return;
  let wahl = {};
  try { wahl = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { wahl = {}; }
  const weg = s => wahl[s] ?? still;
  // Sprache wie im Terminal (term/sprache.js): gewaehlt, sonst die des Browsers
  const en = (localStorage.getItem('glappaSprache') || (/^de\b/i.test(navigator.language || 'de') ? 'de' : 'en')) === 'en';
  const T = en ? { titel: 'Marquee', oben: 'show top', unten: 'show bottom', zurueck: 'Right-click: show the marquee again' }
    : { titel: 'Laufschrift', oben: 'oben zeigen', unten: 'unten zeigen', zurueck: 'Rechtsklick: Laufschrift wieder einblenden' };

  const stil = document.createElement('style');
  stil.textContent = `
    .marquee.mq-aus { padding: 0; height: ${STREIFEN}px; opacity: .5; cursor: context-menu; }
    .marquee.mq-aus span { visibility: hidden; }
    html.mq-aus-oben body.wmfull #wm { top: ${STREIFEN}px; }
    html.mq-aus-unten body.wmfull #wm { bottom: ${STREIFEN}px; }
    html[data-laufschrift] body:not(.wmfull, .wmpc) #wm { height: max(440px, calc(100vh - 150px + var(--mq-frei, 0px))); }  /* 150px wie in term/term.css */
    .mq-menue { position: fixed; z-index: 10000; min-width: 210px; padding: 8px 12px; background: #000;
      border: 2px solid var(--neon-pink, #ff00ff); box-shadow: 0 0 14px var(--neon-pink, #ff00ff);
      color: var(--neon-cyan, #00ffff); font-family: inherit; font-size: 14px; font-weight: bold; line-height: 1.7; }
    .mq-menue b { display: block; color: var(--neon-yellow, #ffff00); letter-spacing: 1px; }
    .mq-menue label { display: block; cursor: pointer; white-space: nowrap; }
    .mq-menue input { accent-color: var(--neon-pink, #ff00ff); margin-right: 8px; }`;
  document.head.appendChild(stil);

  // Body-Abstand der Seite (ohne unser Zutun) merken, je Seite
  const rand = { oben: 'paddingTop', unten: 'paddingBottom' };
  function anwenden() {
    let frei = 0;
    for (const s of ['oben', 'unten']) {
      const el = leisten[s];
      if (!el) continue;
      const aus = weg(s);
      document.body.style[rand[s]] = '';
      el.classList.remove('mq-aus');
      el.hidden = false;
      const p = parseFloat(getComputedStyle(document.body)[rand[s]]) || 0, h = el.offsetHeight;
      if (still) el.hidden = aus; else el.classList.toggle('mq-aus', aus);
      html.classList.toggle('mq-aus-' + s, aus);
      el.title = aus && !still ? T.zurueck : '';
      if (aus) { const neu = Math.max(0, p - h + STREIFEN); document.body.style[rand[s]] = neu + 'px'; frei += p - neu; }
    }
    html.style.setProperty('--mq-frei', frei + 'px');
    window.dispatchEvent(new Event('resize'));   // Seiten, die ihre Groesse ausrechnen, sollen es merken
  }
  // an: true zeigen, false ausblenden, null wie vorgegeben
  function setz(s, an) {
    if (an === null) delete wahl[s]; else wahl[s] = !an;
    try { localStorage.setItem(KEY, JSON.stringify(wahl)); } catch (e) { /* privat: gilt nur auf dieser Seite */ }
    anwenden();
    window.dispatchEvent(new Event('glappalaufschrift'));
  }
  window.glappaLaufschrift = { an: s => !!leisten[s] && !weg(s), setz };

  let menue = null;
  function zu() {
    if (!menue) return;
    menue.remove();
    menue = null;
    removeEventListener('pointerdown', ausserhalb, true);
    removeEventListener('keydown', taste, true);
  }
  const ausserhalb = e => { if (menue && !menue.contains(e.target)) zu(); };
  const taste = e => { if (e.key === 'Escape') zu(); };
  function oeffne(x, y) {
    zu();
    menue = document.createElement('div');
    menue.className = 'mq-menue';
    menue.setAttribute('role', 'menu');
    const titel = document.createElement('b');
    titel.textContent = T.titel;
    menue.appendChild(titel);
    for (const s of ['oben', 'unten']) {
      if (!leisten[s]) continue;
      const l = document.createElement('label'), h = document.createElement('input');
      h.type = 'checkbox';
      h.checked = !weg(s);
      h.onchange = () => setz(s, h.checked);
      l.append(h, T[s]);
      menue.appendChild(l);
    }
    document.body.appendChild(menue);
    const r = menue.getBoundingClientRect();
    menue.style.left = Math.max(4, Math.min(x, innerWidth - r.width - 4)) + 'px';
    menue.style.top = Math.max(4, Math.min(y, innerHeight - r.height - 4)) + 'px';
    menue.querySelector('input')?.focus();
    addEventListener('pointerdown', ausserhalb, true);
    addEventListener('keydown', taste, true);
  }
  for (const el of Object.values(leisten)) {
    if (!el) continue;
    el.addEventListener('contextmenu', e => { e.preventDefault(); e.stopPropagation(); oeffne(e.clientX, e.clientY); });
  }
  if (still || weg('oben') || weg('unten')) anwenden();
})();

// ---------- Glitzer/Trippy-Trail am Cursor ----------
(function () {
  const chars  = ['✨','⭐','✧','★','✦','✸','·','💫'];
  const colors = ['#ff00ff','#00ffff','#00ff00','#ffff00','#ff66cc','#66ffcc','#ff8800'];
  let last = 0;
  window.addEventListener('mousemove', (e) => {
    const now = Date.now();
    if (now - last < 50) return; // throttle, sonst zu viele DOM nodes
    last = now;
    const s = document.createElement('span');
    s.className = 'sparkle';
    s.textContent = chars[Math.floor(Math.random() * chars.length)];
    s.style.left = e.clientX + 'px';
    s.style.top  = e.clientY + 'px';
    s.style.color = colors[Math.floor(Math.random() * colors.length)];
    s.style.fontSize = (10 + Math.random() * 14) + 'px';
    document.body.appendChild(s);
    setTimeout(() => s.remove(), 900);
  }, { passive: true });
})();

// ---------- Konami-Code Easter Egg (nur Sound, keine Bewegung) ----------
(function () {
  const seq = ['ArrowUp','ArrowUp','ArrowDown','ArrowDown','ArrowLeft','ArrowRight','ArrowLeft','ArrowRight','b','a'];
  let pos = 0;
  window.addEventListener('keydown', (e) => {
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    pos = (key === seq[pos]) ? pos + 1 : 0;
    if (pos === seq.length) {
      pos = 0;
      welcomeSound.currentTime = 0;
      welcomeSound.play().catch(() => {});
    }
  });
})();
