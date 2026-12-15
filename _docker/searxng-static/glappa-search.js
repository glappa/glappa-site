/* glappa-search.js — Bilder-Dateiformat-Filter + Bedienung fuer SearXNG.
 *
 * Teil 1 (dieser Block): Dateiformat-Filter der Bildersuche.
 * Teil 2 (ganz unten):   Ladebalken waehrend der Suche, Tastaturkuerzel
 *                        ("/" Suchfeld, j/k Treffer), Tastatur-Hinweis,
 *                        Treffer-Kopf wie bei Google (Symbol + Seitenname)
 *                        und der aufklappbare "Info"-Link im Footer.
 *
 * Wird (wie glappa-style.css) per Apache mod_substitute in jede HTML-Response
 * von search.glappa.de injiziert: <script defer src='/glappa-search.js'> direkt
 * vor </body>. Liegt auf dem VPS unter /var/www/search-static/glappa-search.js
 * und ist erreichbar als https://search.glappa.de/glappa-search.js.
 *
 * Warum client-seitig?  Unsere SearXNG laeuft als unveraenderter Docker-Container
 * (kein Fork) — die gesamte Glappa-Anpassung passiert per Injection. Einen
 * "Dateiformat"-Filter, der zuverlaessig ueber ALLE Bild-Engines hinweg
 * funktioniert, gibt es in SearXNG nicht. Darum filtern wir hier die bereits
 * gerenderten Bild-Ergebnisse direkt im Browser: jedes Bild-Ergebnis traegt im
 * aeusseren <a href="..."> die echte Vollbild-URL (result.img_src) inkl. Datei-
 * Endung — daraus leiten wir das Format ab.
 *
 * Feature: Dropdown "Dateiformat" in der Filterzeile der Bilder-Suche. Auswahl:
 * Alle Formate (Default) + jedes gaengige Bildformat einzeln (inkl. GIF). Die
 * Wahl bleibt per localStorage ueber Seitenwechsel/Paginierung erhalten.
 *
 * Vanilla-JS, keine Abhaengigkeiten. Idempotent (mehrfaches Laden schadet nicht).
 */
(function () {
  "use strict";

  var LS_KEY = "glappa_img_format";
  var SELECT_ID = "glappa-format-select";

  /* Auswahl: value = kanonisches Format, label = Anzeige.
   * "Alle Formate" zeigt alles, jeder andere Eintrag filtert hart auf genau
   * dieses Format. Reihenfolge: Alle, GIF (extra gewuenscht), dann der Rest. */
  var OPTIONS = [
    { val: "all",  label: "★ Alle Formate" },
    { val: "gif",  label: "GIF" },
    { val: "jpg",  label: "JPG / JPEG" },
    { val: "png",  label: "PNG" },
    { val: "webp", label: "WebP" },
    { val: "svg",  label: "SVG" },
    { val: "bmp",  label: "BMP" },
    { val: "tiff", label: "TIFF" },
    { val: "ico",  label: "ICO" },
    { val: "avif", label: "AVIF" },
    { val: "heic", label: "HEIC / HEIF" }
  ];

  /* Bekannte Bild-Endungen -> kanonisches Format. Endungen, die hier NICHT
   * auftauchen (z.B. .php, .aspx einer dynamisch generierten Bild-URL), werden
   * NICHT als Format gewertet -> wir probieren dann die naechste Quelle. */
  var EXT_MAP = {
    gif: "gif",
    jpg: "jpg", jpeg: "jpg", jpe: "jpg", jfif: "jpg", pjpeg: "jpg",
    png: "png", apng: "png",
    webp: "webp",
    svg: "svg", svgz: "svg",
    bmp: "bmp", dib: "bmp",
    tif: "tiff", tiff: "tiff",
    ico: "ico",
    avif: "avif",
    heic: "heic", heif: "heic"
  };

  function savedFormat() {
    try {
      var v = window.localStorage.getItem(LS_KEY);
      // nur gueltige Werte akzeptieren
      for (var i = 0; i < OPTIONS.length; i++) {
        if (OPTIONS[i].val === v) return v;
      }
    } catch (e) { /* localStorage evtl. blockiert */ }
    return "all";
  }

  function storeFormat(v) {
    try { window.localStorage.setItem(LS_KEY, v); } catch (e) { /* ignore */ }
  }

  /* Filter NUR zeigen, wenn echte Bild-Ergebnisse gerendert sind — d.h. der
   * Nutzer hat wirklich auf "Bilder" gesucht. SearXNG rendert Bild-Treffer
   * immer als <article class="result-images">. Auf der Startseite (Index) und
   * bei Nicht-Bild-Kategorien gibt es diese Elemente nicht -> kein Filter. */
  function hasImageResults() {
    return !!document.querySelector("article.result-images");
  }

  /* Eine evtl. ueber SearXNGs image_proxy verpackte URL auspacken
   * (/image_proxy?url=<encoded-echte-url>&...) -> echte Ziel-URL. */
  function unwrapProxy(u) {
    if (!u) return u;
    if (/image_proxy/i.test(u)) {
      var m = u.match(/[?&]url=([^&]+)/i);
      if (m) {
        try { return decodeURIComponent(m[1]); } catch (e) { /* ignore */ }
      }
    }
    return u;
  }

  /* Datei-Endung aus einer URL ziehen -> kanonisches Format oder null. */
  function formatFromUrl(u) {
    if (!u || u === "#") return null;
    u = unwrapProxy(u);
    // Query + Hash fuer die Endungs-Erkennung am Pfad-Ende abschneiden
    var path = u.split("#")[0].split("?")[0];
    var m = path.match(/\.([a-z0-9]{2,5})$/i);
    if (m) {
      var f = EXT_MAP[m[1].toLowerCase()];
      if (f) return f;
    }
    // Fallback: Format-Hint im Query-String (?fm=webp, &format=jpg, &f=png)
    var q = u.toLowerCase();
    var qm = q.match(/[?&](?:fm|format|f|type|ext)=([a-z0-9]{2,5})/);
    if (qm && EXT_MAP[qm[1]]) return EXT_MAP[qm[1]];
    return null;
  }

  /* Format aus dem "Image formats:"-Label / Detail-Text ableiten. */
  function formatFromText(article) {
    var el = article.querySelector(".result-format, .result-images-labels");
    var t = (el ? el.textContent : "").toLowerCase();
    if (!t) return null;
    if (/\bgif\b/.test(t)) return "gif";
    if (/\bjpe?g\b|\bjfif\b/.test(t)) return "jpg";
    if (/\bpng\b/.test(t)) return "png";
    if (/\bwebp\b/.test(t)) return "webp";
    if (/\bsvg\b/.test(t)) return "svg";
    if (/\bbmp\b/.test(t)) return "bmp";
    if (/\btiff?\b/.test(t)) return "tiff";
    if (/\bico\b/.test(t)) return "ico";
    if (/\bavif\b/.test(t)) return "avif";
    if (/\bhei[cf]\b/.test(t)) return "heic";
    return null;
  }

  /* Format eines Bild-Ergebnisses bestimmen (gecached pro Article). */
  function detectFormat(article) {
    if (article.dataset.glappaFmt) {
      return article.dataset.glappaFmt === "?" ? null : article.dataset.glappaFmt;
    }

    var fmt = null;
    var urls = [];
    var i, el;

    // Reihenfolge wichtig: aeusseres <a> = result.img_src (echte Vollbild-URL),
    // danach die Detail-Quelle, zuletzt Thumbnails (proxied).
    var anchors = article.querySelectorAll("a[href]");
    for (i = 0; i < anchors.length; i++) urls.push(anchors[i].getAttribute("href"));
    var imgs = article.querySelectorAll("img");
    for (i = 0; i < imgs.length; i++) {
      urls.push(imgs[i].getAttribute("src"));
      urls.push(imgs[i].getAttribute("data-src"));
    }

    for (i = 0; i < urls.length; i++) {
      fmt = formatFromUrl(urls[i]);
      if (fmt) break;
    }
    if (!fmt) fmt = formatFromText(article);

    article.dataset.glappaFmt = fmt || "?";
    return fmt;
  }

  function shortLabel(val) {
    for (var i = 0; i < OPTIONS.length; i++) {
      if (OPTIONS[i].val === val) return OPTIONS[i].label.replace(/^★\s*/, "");
    }
    return val;
  }

  /* Filter auf alle Bild-Ergebnisse anwenden + Zaehler aktualisieren.
   * WICHTIG: display per setProperty(..., "important") setzen — die Theme-
   * Regel fuer die Kacheln ist `display: inline-block !important`, ein einfaches
   * style.display = "none" wuerde dagegen verlieren. */
  function applyFilter() {
    var sel = savedFormat();
    var articles = document.querySelectorAll("article.result-images");
    var total = articles.length;
    var shown = 0;

    for (var i = 0; i < articles.length; i++) {
      var art = articles[i];
      var show = true;
      if (sel !== "all") show = (detectFormat(art) === sel);

      if (show) {
        art.style.removeProperty("display");
        art.removeAttribute("data-glappa-hidden");
        shown++;
      } else {
        art.style.setProperty("display", "none", "important");
        art.setAttribute("data-glappa-hidden", "1");
      }
    }

    updateCount(sel, shown, total);
  }

  function updateCount(sel, shown, total) {
    var badge = document.querySelector(".glappa-format-count");
    if (!badge) return;
    if (sel === "all" || total === 0) {
      badge.textContent = "";
    } else {
      badge.textContent = "nur " + shortLabel(sel) + ": " + shown + "/" + total;
    }
  }

  /* Dropdown bauen (einmalig) und in die Filterzeile haengen. */
  function buildDropdown() {
    if (document.getElementById(SELECT_ID)) return document.getElementById(SELECT_ID).closest(".glappa-format-filter");

    var filters = document.querySelector(".search_filters");
    if (!filters) {
      // Fallback: eine Filterzeile im Such-Formular anlegen
      var form = document.getElementById("search");
      if (!form) return null;
      filters = document.createElement("div");
      filters.className = "search_filters";
      form.appendChild(filters);
    }

    var wrap = document.createElement("div");
    wrap.className = "glappa-format-filter";

    var label = document.createElement("label");
    label.className = "glappa-format-label";
    label.setAttribute("for", SELECT_ID);
    label.textContent = "Dateiformat:";

    // KEIN name -> wird nicht mit dem Formular an SearXNG gesendet (reiner
    // Client-Filter). KEINE Theme-IDs (#language etc.) -> kein Auto-Submit.
    var select = document.createElement("select");
    select.id = SELECT_ID;
    select.setAttribute("aria-label", "Dateiformat der Bilder");

    var cur = savedFormat();
    for (var i = 0; i < OPTIONS.length; i++) {
      var opt = document.createElement("option");
      opt.value = OPTIONS[i].val;
      opt.textContent = OPTIONS[i].label;
      if (OPTIONS[i].val === cur) opt.selected = true;
      select.appendChild(opt);
    }

    select.addEventListener("change", function () {
      storeFormat(select.value);
      applyFilter();
    });

    var count = document.createElement("span");
    count.className = "glappa-format-count";

    label.appendChild(select);
    wrap.appendChild(label);
    wrap.appendChild(count);

    // Vorne einsortieren, damit "Dateiformat" links der anderen Filter steht.
    filters.insertBefore(wrap, filters.firstChild);
    return wrap;
  }

  /* Dropdown bauen + Filter anwenden — aber NUR auf der Bilder-Ergebnisseite. */
  function ensureUI() {
    if (!hasImageResults()) return;
    if (!buildDropdown()) return;
    applyFilter();
  }

  var rafPending = false;
  function scheduleEnsure() {
    if (rafPending) return;
    rafPending = true;
    window.requestAnimationFrame(function () {
      rafPending = false;
      ensureUI();
    });
  }

  function init() {
    ensureUI();

    // Sicherheitsnetz: falls die Ergebnisliste asynchron (nach-)gerendert wird,
    // erneut pruefen/anwenden. Beobachtet werden NUR die Ergebnis-Container —
    // die Filterzeile (wo das Dropdown sitzt) liegt ausserhalb, daher keine
    // Selbst-Ausloese-Schleife. childList meldet keine Attribut-Aenderungen,
    // applyFilter setzt nur Styles/data-* -> kein Retrigger.
    var target = document.getElementById("results") || document.getElementById("urls");
    if (target && window.MutationObserver) {
      var mo = new MutationObserver(function (mutations) {
        for (var m = 0; m < mutations.length; m++) {
          if (mutations[m].addedNodes && mutations[m].addedNodes.length) {
            scheduleEnsure();
            return;
          }
        }
      });
      mo.observe(target, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();

/* ── Teil 2: Bedienung ─────────────────────────────────────────────────
 * Alles rein zusaetzlich: faellt ein Teil weg (anderes SearXNG-DOM), bleibt
 * die Suche voll benutzbar. Vanilla-JS, idempotent.
 */
(function () {
  "use strict";

  var root = document.documentElement;

  /* SearXNG legt seine Einstellungen base64-kodiert an das Core-Script
   * (client_settings). Daraus lesen wir nur den Kuerzel-Modus. */
  function hotkeyMode() {
    try {
      var s = document.querySelector("script[client_settings]");
      var cfg = JSON.parse(atob(s.getAttribute("client_settings")));
      return cfg.hotkeys || "default";
    } catch (e) { return "default"; }
  }

  /* ── Ladebalken ──────────────────────────────────────────────────────
   * Eine Metasuche braucht 1-3 Sekunden. Bis die neue Seite da ist, laeuft
   * oben ein Neon-Balken und die Lupe pulsiert (CSS: html.glappa-loading). */
  var loadingTimer = null;
  function startLoading() {
    if (!document.getElementById("glappa-progress") && document.body) {
      var bar = document.createElement("div");
      bar.id = "glappa-progress";
      bar.setAttribute("aria-hidden", "true");
      document.body.appendChild(bar);
    }
    root.classList.add("glappa-loading");
    clearTimeout(loadingTimer);
    /* Sicherheitsnetz: falls die Navigation abbricht, nicht ewig laden. */
    loadingTimer = setTimeout(stopLoading, 20000);
  }
  function stopLoading() {
    clearTimeout(loadingTimer);
    root.classList.remove("glappa-loading");
  }

  document.addEventListener("submit", function (ev) {
    var form = ev.target;
    if (!form || !form.getAttribute) return;
    if (!/\/search\b/.test(form.getAttribute("action") || "")) return;
    /* Ergebnisse herunterladen (json/csv/rss) laedt keine neue Seite. */
    if (form.querySelector('input[name="format"]')) return;
    /* KEIN defaultPrevented-Check: SearXNG faengt das Absenden des
     * Suchformulars selbst ab (preventDefault) und schickt es danach per
     * form.submit() neu ab — geladen wird also trotzdem. */
    startLoading();
  });
  /* Filter (Sprache, Zeitraum, Sichere Suche) schicken bei Aenderung per
   * form.submit() ab — auch das ohne submit-Event. */
  document.addEventListener("change", function (ev) {
    var id = ev.target && ev.target.id;
    if (id === "language" || id === "time_range" || id === "safesearch") startLoading();
  });
  /* Klick auf einen Vorschlag: SearXNG ruft form.submit() direkt auf, dabei
   * feuert kein submit-Event. */
  document.addEventListener("mousedown", function (ev) {
    var li = ev.target && ev.target.closest && ev.target.closest(".autocomplete li");
    if (li && !li.classList.contains("no-item-found")) startLoading();
  });
  /* Zurueck-Button (bfcache): eingefrorene Seite ohne Ladezustand zeigen. */
  window.addEventListener("pageshow", stopLoading);


  /* ── Tastatur ───────────────────────────────────────────────────────
   * SearXNG bringt schon mit: i = Suchfeld, ←/→ = Treffer, o/t = oeffnen,
   * n/p = Seite, h = Hilfe, Esc = Fokus weg. Dazu kommen:
   *   /    Suchfeld (wie bei Google/GitHub), Text markiert
   *   j/k  naechster/vorheriger Treffer (im vim-Modus macht SearXNG das selbst)
   */
  var vimMode = hotkeyMode() === "vim";

  function typingIn(el) {
    if (!el || !el.tagName) return false;
    var t = el.tagName.toLowerCase();
    return t === "input" || t === "textarea" || t === "select" || el.isContentEditable;
  }

  document.addEventListener("keydown", function (ev) {
    if (ev.ctrlKey || ev.altKey || ev.metaKey || ev.defaultPrevented) return;
    if (typingIn(ev.target)) return;
    var q = document.getElementById("q");

    if (ev.key === "/" && q) {
      ev.preventDefault();
      q.focus();
      q.select();
      return;
    }
    if (!vimMode && !ev.shiftKey && (ev.key === "j" || ev.key === "k")) {
      if (!document.querySelector("#urls .result")) return;
      ev.preventDefault();
      /* An SearXNGs eigene Trefferauswahl weiterreichen (gleiches Ziel-
       * Element, damit dessen body/a/button-Pruefung greift). */
      ev.target.dispatchEvent(new KeyboardEvent("keydown", {
        key: ev.key === "j" ? "ArrowRight" : "ArrowLeft",
        bubbles: true,
        cancelable: true
      }));
    }
  });

  /* Startseite: am Rechner gleich lostippen koennen (am Handy nicht, sonst
   * springt sofort die Bildschirmtastatur auf). */
  function autofocusIndex() {
    if (!document.body.classList.contains("index_endpoint")) return;
    if (!window.matchMedia || !window.matchMedia("(pointer: fine)").matches) return;
    var q = document.getElementById("q");
    if (q && (document.activeElement === document.body || !document.activeElement)) q.focus();
  }

  /* Kleiner Hinweis unter dem Seitenwechsel, welche Tasten es gibt. */
  function addKeyHint() {
    if (document.getElementById("glappa-keyhint")) return;
    var results = document.getElementById("results");
    if (!results || !document.querySelector("#urls article.result")) return;
    if (results.classList.contains("only_template_images")) return;
    var hint = document.createElement("p");
    hint.id = "glappa-keyhint";
    hint.innerHTML = "Tastatur: <kbd>/</kbd> Suchfeld · <kbd>j</kbd> <kbd>k</kbd> Treffer w\u00e4hlen · " +
                     "<kbd>Enter</kbd> \u00f6ffnen · <kbd>n</kbd> <kbd>p</kbd> Seite · <kbd>h</kbd> alle K\u00fcrzel";
    /* Als letzte Zeile in den Seitenwechsel — dort steht er in allen drei
     * Designs unter den Seitenknoepfen (im Ergebnis-Raster selbst wuerde er
     * sich in die erste freie Zelle, also nach oben, sortieren). */
    (document.getElementById("pagination") || results).appendChild(hint);
  }

  /* ── Treffer-Kopf wie bei Google: Symbol + Seitenname ueber der URL ───
   * Der Name wird nur aus der Adresse abgeleitet (chefkoch.de -> Chefkoch),
   * SearXNG liefert keinen echten Seitennamen. Fuer bekannte Marken mit
   * eigener Schreibweise gibt es eine kleine Liste. */
  var KNOWN_NAMES = {
    youtube: "YouTube", github: "GitHub", ebay: "eBay", linkedin: "LinkedIn",
    tiktok: "TikTok", paypal: "PayPal", stackoverflow: "Stack Overflow",
    stackexchange: "Stack Exchange", askubuntu: "Ask Ubuntu", whatsapp: "WhatsApp",
    duckduckgo: "DuckDuckGo", imdb: "IMDb", heise: "heise online",
    "t-online": "t-online", web: "WEB.DE", spiegel: "DER SPIEGEL",
    sueddeutsche: "S\u00fcddeutsche Zeitung", tagesschau: "tagesschau.de",
    nytimes: "The New York Times", openstreetmap: "OpenStreetMap",
    reddit: "Reddit", wikipedia: "Wikipedia"
  };

  function siteName(host) {
    var parts = host.toLowerCase().replace(/^(www\d*|m|mobile|amp)\./, "").split(".");
    var n = parts.length;
    if (n < 2) return host;
    var idx = n - 2;
    /* zweistufige Endungen wie co.uk, com.au, or.at */
    if (n >= 3 && parts[n - 1].length === 2 &&
        /^(co|com|org|net|gov|ac|edu|or|ne|gv)$/.test(parts[n - 2])) idx = n - 3;
    var label = parts[idx];
    if (Object.prototype.hasOwnProperty.call(KNOWN_NAMES, label)) return KNOWN_NAMES[label];
    if (label.length <= 3) return label.toUpperCase();          /* ard, swr, bbc */
    return label.split("-").map(function (w) {
      return w.charAt(0).toUpperCase() + w.slice(1);
    }).join(" ");
  }

  function letterIcon(box, name) {
    box.textContent = (name || "?").charAt(0).toUpperCase();
    box.classList.add("glappa-letter");
  }

  function decorateResults() {
    var heads = document.querySelectorAll("#urls article.result:not(.result-images) a.url_header");
    for (var i = 0; i < heads.length; i++) {
      var head = heads[i];
      if (head.querySelector(".glappa-sitename")) continue;
      var host;
      try { host = new URL(head.href).hostname; } catch (e) { continue; }
      if (!host) continue;
      var name = siteName(host);

      var label = document.createElement("span");
      label.className = "glappa-sitename";
      label.textContent = name;
      head.insertBefore(label, head.querySelector(".url_wrapper"));

      var fav = head.querySelector(".favicon");
      if (!fav) {
        fav = document.createElement("div");
        fav.className = "favicon";
        letterIcon(fav, name);
        head.insertBefore(fav, head.firstChild);
        continue;
      }
      var img = fav.querySelector("img");
      if (!img) { letterIcon(fav, name); continue; }
      /* Symbol nicht ladbar -> Anfangsbuchstabe statt kaputtem Bild. */
      (function (box, image, nm) {
        image.addEventListener("error", function () { letterIcon(box, nm); });
        if (image.complete && image.naturalWidth === 0 && image.getAttribute("src")) letterIcon(box, nm);
      })(fav, img, name);
    }
  }

  /* ── Footer: eine Zeile + "Info" zum Aufklappen ──────────────────────
   * Der SearXNG-Text (Version, Quellcode, Bugtracker, Instanzen) wandert in
   * ein <details>; sichtbar bleibt nur "★ glappa search · ohne Tracking · Info". */
  function tidyFooter() {
    var footer = document.querySelector("footer");
    if (!footer || footer.querySelector(".glappa-footinfo")) return;
    if (!footer.firstElementChild) return;

    var details = document.createElement("details");
    details.className = "glappa-footinfo";
    var summary = document.createElement("summary");
    var brand = document.createElement("span");
    brand.className = "glappa-footbrand";
    brand.textContent = "\u2605 glappa search \u00b7 ohne Tracking \u00b7 ";
    var link = document.createElement("span");
    link.className = "glappa-footlink";
    link.textContent = "Info";
    summary.appendChild(brand);
    summary.appendChild(link);
    details.appendChild(summary);
    while (footer.firstChild) details.appendChild(footer.firstChild);
    footer.appendChild(details);
  }

  function init() {
    decorateResults();
    tidyFooter();
    addKeyHint();
    autofocusIndex();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
