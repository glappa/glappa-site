/* glappa-search.js — Bilder-Dateiformat-Filter + Bedienung fuer SearXNG.
 *
 * Teil 1 (dieser Block): Dateiformat-Filter der Bildersuche.
 * Teil 2 (ganz unten):   Bedienung und Google-Aufbau der Ergebnisseite:
 *                        Ladebalken, Tastaturkuerzel ("/", j/k), Treffer-
 *                        Kopf (Symbol + Seitenname), Unterlinks derselben
 *                        Website, Videos-Block, Wissens-Box, "Aehnliche
 *                        Suchanfragen", Seitenwechsel "Glaaaappa" und der
 *                        Footer mit aufklappbarem "Info".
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
   * (client_settings): Kuerzel-Modus, "Treffer in neuem Tab" usw. */
  function clientSettings() {
    try {
      var s = document.querySelector("script[client_settings]");
      return JSON.parse(atob(s.getAttribute("client_settings"))) || {};
    } catch (e) { return {}; }
  }
  var CFG = clientSettings();
  function hotkeyMode() { return CFG.hotkeys || "default"; }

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

  /* ── Kleine Helfer ───────────────────────────────────────────────── */
  function el(tag, cls) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    return e;
  }
  function currentQuery() {
    var q = document.getElementById("q");
    return q ? q.value.trim() : "";
  }
  function currentCategory() {
    var b = document.querySelector("#categories button.category_button.selected");
    return b ? b.name.replace(/^category_/, "") : "general";
  }
  function currentPage() {
    var c = document.querySelector("#pagination .page_number_current");
    if (c) return parseInt(c.value, 10) || 1;
    return parseInt(new URLSearchParams(location.search).get("pageno"), 10) || 1;
  }
  /* GET-Adresse einer Suche mit den aktuellen Filtern (Sprache usw.). */
  function searchUrl(q, cat) {
    var p = new URLSearchParams();
    p.set("q", q);
    if (cat) p.set("categories", cat);
    ["language", "time_range", "safesearch"].forEach(function (n) {
      var f = document.getElementById(n);
      if (f && f.value) p.set(n, f.value);
    });
    return "/search?" + p.toString();
  }
  /* Links zu Treffern wie SearXNG selbst: ggf. neuer Tab, nie Referrer. */
  function resultLink(a, href) {
    a.href = href;
    a.rel = "noreferrer";
    if (CFG.results_on_new_tab) a.target = "_blank";
  }
  function onlyImages() {
    var r = document.getElementById("results");
    return !!(r && r.classList.contains("only_template_images"));
  }

  /* Kleiner Hinweis unter dem Seitenwechsel, welche Tasten es gibt. Ohne
   * Seitenwechsel (Einstellung "endlos scrollen") gibt es keinen Platz
   * dafuer — im Ergebnis-Raster wuerde er nach oben rutschen. */
  function addKeyHint() {
    if (document.getElementById("glappa-keyhint")) return;
    var pag = document.getElementById("pagination");
    if (!pag || onlyImages() || !document.querySelector("#urls article.result")) return;
    var hint = el("p");
    hint.id = "glappa-keyhint";
    hint.innerHTML = "Tastatur: <kbd>/</kbd> Suchfeld \u00b7 <kbd>j</kbd> <kbd>k</kbd> Treffer w\u00e4hlen \u00b7 " +
                     "<kbd>Enter</kbd> \u00f6ffnen \u00b7 <kbd>n</kbd> <kbd>p</kbd> Seite \u00b7 <kbd>h</kbd> alle K\u00fcrzel";
    pag.appendChild(hint);
  }

  /* ── Treffer-Kopf wie bei Google: Symbol + Seitenname ueber der URL ───
   * Der Name wird nur aus der Adresse abgeleitet (chefkoch.de -> Chefkoch),
   * SearXNG liefert keinen echten Seitennamen. Fuer bekannte Marken mit
   * eigener Schreibweise gibt es eine kleine Liste. */
  var KNOWN_NAMES = {
    youtube: "YouTube", google: "Google", github: "GitHub", ebay: "eBay",
    linkedin: "LinkedIn", tiktok: "TikTok", paypal: "PayPal",
    stackoverflow: "Stack Overflow", stackexchange: "Stack Exchange",
    askubuntu: "Ask Ubuntu", whatsapp: "WhatsApp", duckduckgo: "DuckDuckGo",
    imdb: "IMDb", heise: "heise online", "t-online": "t-online", web: "WEB.DE",
    spiegel: "DER SPIEGEL", sueddeutsche: "S\u00fcddeutsche Zeitung",
    tagesschau: "tagesschau.de", nytimes: "The New York Times",
    openstreetmap: "OpenStreetMap", reddit: "Reddit", wikipedia: "Wikipedia",
    wikimedia: "Wikimedia", microsoft: "Microsoft", apple: "Apple", amazon: "Amazon"
  };

  /* "Registrierbare" Domain: de.wikipedia.org -> wikipedia.org,
   * news.bbc.co.uk -> bbc.co.uk. Reicht fuer Namen und Gruppierung. */
  function domainParts(host) {
    var parts = host.toLowerCase().replace(/^(www\d*|m|mobile|amp)\./, "").split(".");
    var n = parts.length;
    var keep = 2;
    if (n >= 3 && parts[n - 1].length === 2 &&
        /^(co|com|org|net|gov|ac|edu|or|ne|gv)$/.test(parts[n - 2])) keep = 3;
    return { parts: parts, label: parts[Math.max(0, n - keep)], domain: parts.slice(-keep).join(".") };
  }

  function siteName(host) {
    var d = domainParts(host);
    if (d.parts.length < 2) return host;
    var tld = d.parts[d.parts.length - 1];
    /* Marken-Endungen: blog.youtube -> YouTube, about.google -> Google */
    if (Object.prototype.hasOwnProperty.call(KNOWN_NAMES, tld)) return KNOWN_NAMES[tld];
    var label = d.label;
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

      var label = el("span", "glappa-sitename");
      label.textContent = name;
      head.insertBefore(label, head.querySelector(".url_wrapper"));

      var fav = head.querySelector(".favicon");
      if (!fav) {
        fav = el("div", "favicon");
        letterIcon(fav, name);
        head.insertBefore(fav, head.firstChild);
        continue;
      }
      var img = fav.querySelector("img");
      if (!img) { letterIcon(fav, name); continue; }
      /* Symbol nicht ladbar -> Anfangsbuchstabe statt kaputtem Bild. Nur
       * per error-Event: "complete && naturalWidth 0" gilt bei noch nicht
       * geladenen lazy-Bildern je nach Browser ebenfalls. */
      (function (box, image, nm) {
        image.addEventListener("error", function () { letterIcon(box, nm); });
      })(fav, img, name);
    }
  }

  /* ── Weitere Treffer derselben Website einruecken (wie Google) ───────
   * Spaetere Treffer derselben Domain wandern als kompakte Unterlinks unter
   * den ersten (hoechstens 4), darunter "Weitere Ergebnisse von … »". */
  var MAX_SITELINKS = 4;
  function groupSitelinks() {
    var urls = document.getElementById("urls");
    /* Nur in "Alles": im Videos-Tab waere sonst alles unter youtube.com. */
    if (!urls || onlyImages() || currentCategory() !== "general") return;
    var arts = urls.querySelectorAll(":scope > article.result:not(.result-images)");
    var heads = {};
    for (var i = 0; i < arts.length; i++) {
      var art = arts[i];
      var a = art.querySelector("a.url_header");
      if (!a) continue;
      var dom;
      try { dom = domainParts(new URL(a.href).hostname).domain; } catch (e) { continue; }
      var state = art.getAttribute("data-glappa-group");
      if (state === "head") {
        if (!heads[dom]) heads[dom] = { el: art, n: art.querySelectorAll(".glappa-sitelink").length };
        continue;
      }
      if (state) continue;
      var head = heads[dom];
      if (!head) {
        heads[dom] = { el: art, n: 0 };
        art.setAttribute("data-glappa-group", "head");
        continue;
      }
      if (head.n >= MAX_SITELINKS) { art.setAttribute("data-glappa-group", "rest"); continue; }
      var box = head.el.querySelector(":scope > .glappa-sitelinks");
      if (!box) {
        box = el("div", "glappa-sitelinks");
        head.el.appendChild(box);
        var more = el("a", "glappa-moresite");
        more.href = searchUrl("site:" + dom + " " + currentQuery(), "general");
        more.textContent = "Weitere Ergebnisse von " + dom + " \u00bb";
        head.el.appendChild(more);
      }
      art.classList.add("glappa-sitelink");
      art.setAttribute("data-glappa-group", "link");
      box.appendChild(art);
      head.n++;
    }
  }

  /* ── Lange Trefferlisten kuerzen (Google zeigt ~10 pro Seite) ─────────
   * SearXNG mischt die Treffer aller Maschinen auf Seite 1 — oft 60-90.
   * Sichtbar bleiben die ersten 20 (Gruppen zaehlen einfach), der Rest
   * kommt mit "Weitere Ergebnisse anzeigen" oder beim Weiterblaettern per
   * Tastatur. So sind "Aehnliche Suchanfragen" und Seitenwechsel nah. */
  var VISIBLE = 20;
  function topResults() {
    var urls = document.getElementById("urls");
    return urls ? urls.querySelectorAll(":scope > article.result") : [];
  }
  function unfold() {
    document.querySelectorAll("#urls .glappa-folded").forEach(function (e) {
      e.classList.remove("glappa-folded");
    });
    var b = document.querySelector(".glappa-showmore");
    if (b) b.parentNode.removeChild(b);
  }
  function foldLongList() {
    if (onlyImages() || document.querySelector(".glappa-showmore")) return;
    /* SearXNG-Einstellung "endlos scrollen": dort gibt es keinen
     * Seitenwechsel, und Kuerzen wuerde nur stoeren. */
    if (!document.getElementById("pagination")) return;
    var tops = topResults();
    if (tops.length <= VISIBLE + 5) return;
    for (var i = VISIBLE; i < tops.length; i++) tops[i].classList.add("glappa-folded");
    var btn = el("button", "glappa-showmore");
    btn.type = "button";
    btn.textContent = "Weitere Ergebnisse anzeigen (" + (tops.length - VISIBLE) + ")";
    btn.addEventListener("click", unfold);
    tops[VISIBLE - 1].parentNode.insertBefore(btn, tops[VISIBLE - 1].nextSibling);
  }
  /* Tastatur (j / Pfeil rechts) am letzten sichtbaren Treffer: aufklappen,
   * damit die Auswahl nicht in versteckte Treffer laeuft. */
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "j" && ev.key !== "ArrowRight") return;
    if (typingIn(ev.target) || !document.querySelector(".glappa-folded")) return;
    var tops = topResults();
    var last = tops[VISIBLE - 1];
    var sel = document.querySelector("#urls .result[data-vim-selected]");
    if (last && sel && (sel === last || last.contains(sel))) unfold();
  }, true);

  /* ── Wissens-Box (Wikipedia/Wikidata) aufraeumen ────────────────────── */
  function tidyInfobox() {
    var box = document.querySelector("#infoboxes .infobox");
    if (!box || box.getAttribute("data-glappa")) return;
    box.setAttribute("data-glappa", "1");
    /* DuckDuckGos Sofort-Antwort ist meist derselbe Wikipedia-Text wie die
     * Wissens-Box — Google zeigt ihn auch nur einmal. */
    var ans = document.getElementById("answers");
    if (ans && ans.querySelector('a.answer-url[href*="wikipedia.org"]') &&
        ans.querySelectorAll(".answer").length === 1) {
      ans.classList.add("glappa-dupe");
    }
    box.querySelectorAll(".attributes dt").forEach(function (dt) {
      dt.textContent = dt.textContent.replace(/\s*:\s*$/, "");
    });
    /* Wikidata liefert manchmal Roh-Kennungen wie "P18" als Linktext. */
    box.querySelectorAll(".urls li").forEach(function (li) {
      if (/^P\d+$/.test(li.textContent.trim())) li.parentNode.removeChild(li);
    });
    var wp = null;
    box.querySelectorAll(".urls a").forEach(function (a) {
      if (!wp && /wikipedia\.org\//.test(a.href)) wp = a;
    });
    var text = box.querySelector(":scope > p");
    if (wp && text) {
      var src = el("p", "glappa-kp-source");
      src.appendChild(document.createTextNode("Quelle: "));
      var l = el("a");
      resultLink(l, wp.href);
      l.textContent = "Wikipedia";
      src.appendChild(l);
      text.parentNode.insertBefore(src, text.nextSibling);
    }
  }

  /* ── Videotreffer wie bei Google: eine Zeile "Quelle · Kanal · Datum" ─
   * statt "Autor: …", rohem Zeitstempel und "Aufrufe: …" untereinander. */
  function niceDate(t) {
    var m = (t || "").trim().match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return (t || "").trim();
    var d = new Date(+m[1], +m[2] - 1, +m[3]);
    var days = Math.floor((Date.now() - d.getTime()) / 86400000);
    if (days >= 0 && days < 1) return "heute";
    if (days >= 1 && days < 7) return "vor " + days + (days === 1 ? " Tag" : " Tagen");
    return m[3] + "." + m[2] + "." + m[1];
  }
  function tidyVideos() {
    document.querySelectorAll("#urls article.result-videos:not([data-glappa-v])").forEach(function (art) {
      art.setAttribute("data-glappa-v", "1");
      var inner = art.querySelector(".result_inner");
      var h3 = inner && inner.querySelector("h3");
      if (!h3) return;
      /* Zweispaltig (Bild links) nur, wenn es ueberhaupt ein Bild gibt. */
      if (inner.querySelector(":scope > a.thumbnail_link")) art.classList.add("glappa-vthumb");
      var bits = [];
      var head = inner.querySelector("a.url_header");
      if (head) {
        try { bits.push(siteName(new URL(head.href).hostname)); } catch (e) { /* egal */ }
      }
      var author = inner.querySelector(".result_author");
      if (author) bits.push(author.textContent.replace(/^[^:]*:\s*/, "").trim());
      var date = inner.querySelector("time.published_date");
      if (date && date.textContent.trim()) bits.push(niceDate(date.textContent));
      var views = inner.querySelector(".result_views");
      if (views) {
        var n = views.textContent.replace(/^[^:]*:\s*/, "").trim();
        if (n) bits.push(n + " Aufrufe");
      }
      [author, date, views, inner.querySelector(".result_length"), inner.querySelector(":scope > div.highlight")].forEach(function (x) {
        if (x) x.classList.add("glappa-hidden");
      });
      if (!bits.length) return;
      var meta = el("div", "glappa-vmeta");
      meta.textContent = bits.filter(Boolean).join(" \u00b7 ");
      h3.parentNode.insertBefore(meta, h3.nextSibling);
    });
  }

  /* Schmale Fenster: Wissens-Box wie bei Google mobil HINTER den ersten
   * Treffer statt ganz nach oben (sonst fuellt sie den ersten Bildschirm).
   * Breit wieder zurueck in die Seitenleiste. */
  function placeInfobox() {
    var box = document.getElementById("infoboxes");
    var sidebar = document.getElementById("sidebar");
    if (!box || !sidebar || !window.matchMedia) return;
    var mq = window.matchMedia("(max-width: 1179px)");
    var home = el("span");
    home.id = "glappa-infobox-home";
    home.hidden = true;
    box.parentNode.insertBefore(home, box);
    function apply() {
      var first = topResults()[0];
      if (mq.matches && first) {
        box.classList.add("glappa-inline");
        first.parentNode.insertBefore(box, first.nextSibling);
      } else if (box.classList.contains("glappa-inline")) {
        box.classList.remove("glappa-inline");
        home.parentNode.insertBefore(box, home);
      }
    }
    apply();
    if (mq.addEventListener) mq.addEventListener("change", apply);
  }

  /* ── "Videos"-Block mit Vorschaubildern (nur Seite 1, Kategorie Alles) ─
   * Holt die Video-Suche zur selben Anfrage als HTML von der eigenen
   * Instanz — die Vorschaubilder kommen dort schon ueber SearXNGs
   * Bild-Proxy (/image?…), der Browser fragt also keinen Dritten. */
  function fetchWithTimeout(url, ms) {
    var ctrl = window.AbortController ? new AbortController() : null;
    if (ctrl) setTimeout(function () { ctrl.abort(); }, ms);
    return fetch(url, { credentials: "same-origin", signal: ctrl ? ctrl.signal : undefined });
  }

  function videosBlock() {
    var urls = document.getElementById("urls");
    var q = currentQuery();
    if (!urls || !q || !window.fetch || !window.DOMParser) return;
    if (currentCategory() !== "general" || currentPage() > 1) return;
    if (document.getElementById("glappa-videos")) return;
    var tops = urls.querySelectorAll(":scope > article.result");
    if (tops.length < 3) return;

    fetchWithTimeout(searchUrl(q, "videos"), 9000).then(function (r) {
      return r.ok ? r.text() : "";
    }).then(function (html) {
      if (!html || document.getElementById("glappa-videos")) return;
      var doc = new DOMParser().parseFromString(html, "text/html");
      var items = [].slice.call(doc.querySelectorAll("#urls article.result")).filter(function (a) {
        var img = a.querySelector("img.thumbnail");
        return img && /^\/(image|image_proxy)\?/.test(img.getAttribute("src") || "") && a.querySelector("h3 a");
      }).slice(0, 3);
      if (items.length < 2) return;

      var sec = el("section", "glappa-videos");
      sec.id = "glappa-videos";
      var h = el("h2");
      h.textContent = "Videos";
      sec.appendChild(h);
      items.forEach(function (it) {
        var link = it.querySelector("h3 a");
        var a = el("a", "glappa-video");
        resultLink(a, link.getAttribute("href"));
        var thumb = el("span", "glappa-video-thumb");
        var img = el("img");
        img.src = it.querySelector("img.thumbnail").getAttribute("src");
        img.alt = "";
        img.loading = "lazy";
        thumb.appendChild(img);
        var len = it.querySelector(".thumbnail_length");
        if (len && len.textContent.trim()) {
          var l = el("span", "glappa-video-len");
          l.textContent = len.textContent.trim();
          thumb.appendChild(l);
        }
        var play = el("span", "glappa-video-play");
        play.textContent = "\u25b6";
        thumb.appendChild(play);
        a.appendChild(thumb);
        var txt = el("span", "glappa-video-text");
        var t = el("span", "glappa-video-title");
        t.textContent = link.textContent.trim();
        var meta = el("span", "glappa-video-meta");
        var host = "";
        try { host = new URL(link.getAttribute("href")).hostname; } catch (e) { /* egal */ }
        var bits = [];
        if (host) bits.push(siteName(host));
        var date = it.querySelector("time, .published_date");
        if (date && date.textContent.trim()) bits.push(date.textContent.trim());
        meta.textContent = bits.join(" \u00b7 ");
        txt.appendChild(t);
        txt.appendChild(meta);
        a.appendChild(txt);
        sec.appendChild(a);
      });
      var all = el("a", "glappa-videos-more");
      all.href = searchUrl(q, "videos");
      all.textContent = "Alle Videos \u203a";
      all.addEventListener("click", startLoading);
      sec.appendChild(all);

      var now = urls.querySelectorAll(":scope > article.result");
      var anchor = now[Math.min(1, now.length - 1)];
      anchor.parentNode.insertBefore(sec, anchor.nextSibling);
    }).catch(function () { /* kein Block, kein Problem */ });
  }

  /* ── "Aehnliche Suchanfragen" unten (wie Google) ─────────────────────
   * Quellen: SearXNGs eigene Vorschlaege (#suggestions) und die
   * Autovervollstaendigung der Instanz (/autocompleter, laeuft ueber den
   * Server — der Browser spricht keinen Dritten an). */
  var LUPE = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="M20 20l-4-4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';

  function relatedSearches() {
    var urls = document.getElementById("urls");
    var q = currentQuery();
    if (!urls || !q || document.getElementById("glappa-related") || document.getElementById("glappa-chips")) return;
    /* "Alles": Block unten wie Google. Bilder/Videos/News: Chips oben. */
    var asChips = onlyImages() || currentCategory() !== "general";
    var seen = {}, list = [];
    seen[q.toLowerCase()] = 1;
    function add(s) {
      s = (s || "").replace(/\s+/g, " ").trim();
      var k = s.toLowerCase();
      if (!s || seen[k]) return;
      seen[k] = 1;
      list.push(s);
    }
    document.querySelectorAll('#suggestions input[type="submit"]').forEach(function (x) { add(x.value); });
    function render() {
      if (!list.length || document.getElementById("glappa-related")) return;
      if (asChips) { renderChips(list, q); return; }
      var sec = el("section");
      sec.id = "glappa-related";
      var h = el("h2");
      h.textContent = "\u00c4hnliche Suchanfragen";
      sec.appendChild(h);
      var grid = el("div", "glappa-related-grid");
      var qWords = q.toLowerCase().split(/\s+/);
      list.slice(0, 8).forEach(function (s) {
        var a = el("a", "glappa-related-item");
        a.href = searchUrl(s, currentCategory());
        a.innerHTML = LUPE;
        var t = el("span");
        s.split(/(\s+)/).forEach(function (w) {
          if (!w) return;
          if (/^\s+$/.test(w) || qWords.indexOf(w.toLowerCase()) !== -1) {
            t.appendChild(document.createTextNode(w));
          } else {
            var b = el("b");
            b.textContent = w;
            t.appendChild(b);
          }
        });
        a.appendChild(t);
        a.addEventListener("click", startLoading);
        grid.appendChild(a);
      });
      sec.appendChild(grid);
      urls.appendChild(sec);
    }
    if (!window.fetch) { render(); return; }
    fetchWithTimeout("/autocompleter?q=" + encodeURIComponent(q), 5000).then(function (r) {
      return r.ok ? r.json() : null;
    }).then(function (j) {
      if (j && j[1] && j[1].forEach) j[1].forEach(add);
    }).catch(function () { /* nur die eigenen Vorschlaege */ }).then(render);
  }

  /* Vorschlags-Chips oben (Bilder, Videos, News …) wie bei Google. */
  function boldNew(s, q) {
    var t = el("span");
    var qWords = q.toLowerCase().split(/\s+/);
    s.split(/(\s+)/).forEach(function (w) {
      if (!w) return;
      if (/^\s+$/.test(w) || qWords.indexOf(w.toLowerCase()) !== -1) {
        t.appendChild(document.createTextNode(w));
      } else {
        var b = el("b");
        b.textContent = w;
        t.appendChild(b);
      }
    });
    return t;
  }
  function renderChips(list, q) {
    var results = document.getElementById("results");
    if (!results || document.getElementById("glappa-chips")) return;
    var row = el("nav", "glappa-chips");
    row.id = "glappa-chips";
    row.setAttribute("aria-label", "\u00c4hnliche Suchanfragen");
    list.slice(0, 10).forEach(function (s) {
      var a = el("a", "glappa-chip");
      a.href = searchUrl(s, currentCategory());
      a.appendChild(boldNew(s, q));
      a.addEventListener("click", startLoading);
      row.appendChild(a);
    });
    results.insertBefore(row, results.firstChild);
  }

  /* ── Bildersuche wie Google Bilder ────────────────────────────────────
   * Mosaik: Raster mit 4px-Zeilen, jede Kachel spannt so viele Zeilen wie
   * sie hoch ist. Das Seitenverhaeltnis kommt aus SearXNGs Aufloesungs-
   * angabe ("1000 x 667"), steht also VOR dem Laden fest — nichts springt.
   * Die DOM-Reihenfolge bleibt (Lesefolge und Detail-Navigation stimmen). */
  var IMG_ROW = 4, IMG_GAP = 16;
  function parseRes(t) {
    var m = (t || "").match(/(\d+)\s*[x\u00d7]\s*(\d+)/i);
    return m ? [parseInt(m[1], 10), parseInt(m[2], 10)] : null;
  }
  function prepImageCards() {
    document.querySelectorAll("#urls > article.result-images:not([data-glappa-img])").forEach(function (art) {
      art.setAttribute("data-glappa-img", "1");
      var a = art.querySelector(":scope > a");
      var img = a && a.querySelector("img.image_thumbnail");
      if (!img) return;
      var resEl = a.querySelector(".image_resolution");
      var res = parseRes(resEl && resEl.textContent);
      var ratio = res && res[1] ? res[0] / res[1] : 1;
      ratio = Math.max(0.55, Math.min(2.2, ratio));
      var box = el("span", "glappa-imgbox");
      box.style.aspectRatio = String(ratio);
      img.parentNode.insertBefore(box, img);
      box.appendChild(img);
      if (resEl) box.appendChild(resEl);
      var done = function () { box.classList.add("loaded"); };
      if (img.complete && img.naturalWidth) done();
      else {
        img.addEventListener("load", done);
        img.addEventListener("error", function () { box.classList.add("broken"); });
      }
      var src = a.querySelector(".source");
      if (src && !src.querySelector(".glappa-srcdot")) {
        var name = src.textContent.trim().replace(/^www\./, "");
        var d = el("span", "glappa-srcdot");
        d.textContent = (name.charAt(0) || "?").toUpperCase();
        src.insertBefore(d, src.firstChild);
      }
    });
  }
  function layoutMasonry() {
    if (!onlyImages()) return;
    document.querySelectorAll("#urls > article.result-images").forEach(function (art) {
      var a = art.querySelector(":scope > a");
      if (!a) return;
      var h = a.getBoundingClientRect().height;
      if (!h) return;   /* ausgefiltert (Dateiformat) */
      var v = "span " + Math.ceil((h + IMG_GAP) / IMG_ROW);
      /* nur bei Aenderung schreiben — sonst weckt sich der Observer selbst */
      if (art.style.gridRowEnd !== v) art.style.gridRowEnd = v;
    });
  }
  var masonryPending = false;
  function scheduleMasonry() {
    if (masonryPending) return;
    masonryPending = true;
    window.requestAnimationFrame(function () {
      masonryPending = false;
      prepImageCards();
      layoutMasonry();
    });
  }
  function imageGrid() {
    if (!onlyImages()) return;
    document.documentElement.classList.add("glappa-images");
    scheduleMasonry();
    window.addEventListener("resize", scheduleMasonry);
    /* Detailansicht macht das Raster schmaler -> Spalten aendern sich. */
    if (window.ResizeObserver && document.getElementById("urls")) {
      var lastW = 0;
      new ResizeObserver(function (entries) {
        var w = Math.round(entries[0].contentRect.width);
        if (w !== lastW) { lastW = w; scheduleMasonry(); }
      }).observe(document.getElementById("urls"));
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(scheduleMasonry);
    /* Dateiformat-Filter, Detailansicht & Co. veraendern Kacheln. */
    var urls = document.getElementById("urls");
    if (urls && window.MutationObserver) {
      new MutationObserver(scheduleMasonry).observe(urls, { childList: true, attributes: true, attributeFilter: ["style"], subtree: true });
    }
    imageAutoload();
  }

  /* Endlos nachladen wie Google Bilder: naht das Ende, holt die Seite die
   * naechste Ergebnisseite von der eigenen Instanz und haengt die Bilder an
   * (hoechstens 15 Seiten). Klappt es nicht, bleibt ein Knopf. */
  var MAX_AUTOPAGES = 15;
  function imageAutoload() {
    var pag = document.getElementById("pagination");
    var urls = document.getElementById("urls");
    if (!pag || !urls || !window.fetch || !window.DOMParser) return;
    if (!pag.querySelector("form.next_page")) return;
    pag.classList.add("glappa-autoload");
    var more = el("button", "glappa-loadmore");
    more.type = "button";
    more.textContent = "Mehr Bilder laden";
    pag.insertBefore(more, pag.firstChild);
    var busy = false, pages = 0, io = null;

    function finish(text) {
      more.textContent = text;
      more.disabled = true;
      if (io) io.disconnect();
    }
    function loadNext() {
      if (busy) return;
      var next = pag.querySelector("form.next_page");
      if (!next || pages >= MAX_AUTOPAGES) { finish("Ende der Bilder"); return; }
      busy = true;
      more.textContent = "Weitere Bilder werden geladen \u2026";
      more.classList.add("busy");
      var post = (next.getAttribute("method") || "get").toLowerCase() === "post";
      var req = post
        ? fetch(next.getAttribute("action") || "/search", { method: "POST", body: new FormData(next), credentials: "same-origin" })
        : fetch(formUrl(next), { credentials: "same-origin" });
      req.then(function (r) { return r.ok ? r.text() : ""; }).then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        var arts = doc.querySelectorAll("#urls > article.result-images");
        if (!arts.length) { finish("Ende der Bilder"); return; }
        var frag = document.createDocumentFragment();
        arts.forEach(function (a) { frag.appendChild(document.importNode(a, true)); });
        urls.appendChild(frag);
        var newNext = doc.querySelector("#pagination form.next_page");
        if (newNext) next.parentNode.replaceChild(document.importNode(newNext, true), next);
        else next.parentNode.removeChild(next);
        pages++;
        busy = false;
        more.classList.remove("busy");
        more.textContent = "Mehr Bilder laden";
        scheduleMasonry();
        /* Steht der Ausloeser noch im Bild, gleich weiter. */
        if (io) { io.unobserve(more); io.observe(more); }
      }).catch(function () {
        busy = false;
        more.classList.remove("busy");
        more.textContent = "Mehr Bilder laden";
      });
    }
    more.addEventListener("click", loadNext);
    if (window.IntersectionObserver) {
      io = new IntersectionObserver(function (entries) {
        if (entries[0] && entries[0].isIntersecting) loadNext();
      }, { rootMargin: "900px 0px" });
      io.observe(more);
    }
  }

  /* ── Scrollen mit der mittleren Maustaste ────────────────────────────
   * Wie Windows/Firefox-"Autoscroll", aber in jedem Browser (unter Linux
   * ist es im Firefox ab Werk aus): Mausrad-Taste druecken, Maus nach
   * oben/unten bewegen — die Seite scrollt selbst, je weiter weg, desto
   * schneller. Kurz klicken = bleibt an bis zum naechsten Klick/Esc;
   * gedrueckt halten = stoppt beim Loslassen. Auf Links bleibt die
   * mittlere Taste "in neuem Tab oeffnen". Beim Herunterscrollen klappt
   * die gekuerzte Liste auf; die Bildersuche laedt ohnehin nach. */
  var as = null;
  function autoscrollStop() {
    if (!as) return;
    window.cancelAnimationFrame(as.raf);
    if (as.mark && as.mark.parentNode) as.mark.parentNode.removeChild(as.mark);
    root.classList.remove("glappa-autoscroll", "glappa-as-up", "glappa-as-down");
    as = null;
  }
  function autoscrollTick(t) {
    if (!as) return;
    var dt = as.last ? Math.min(50, t - as.last) : 16;
    as.last = t;
    var dy = as.y - as.y0;
    var dead = 10;
    var dist = Math.abs(dy) - dead;
    root.classList.toggle("glappa-as-down", dy > dead);
    root.classList.toggle("glappa-as-up", dy < -dead);
    if (dist > 0) {
      /* sanfte Kurve: 40px Abstand ~ 90px/s, 200px ~ 1000px/s,
       * 400px ~ 2800px/s (etwa wie Firefox) */
      var speed = Math.pow(dist / 30, 1.5) * (dt / 16);
      as.acc += (dy > 0 ? 1 : -1) * speed;
      var step = as.acc | 0;
      if (step) {
        as.acc -= step;
        window.scrollBy({ top: step, left: 0, behavior: "instant" });
      }
      if (dy > 0) {
        var more = document.querySelector(".glappa-showmore");
        if (more && more.getBoundingClientRect().top < window.innerHeight * 1.5) unfold();
      }
    }
    as.raf = window.requestAnimationFrame(autoscrollTick);
  }
  function autoscrollStart(ev) {
    var mark = el("div", "glappa-as-mark");
    mark.setAttribute("aria-hidden", "true");
    mark.style.left = ev.clientX + "px";
    mark.style.top = ev.clientY + "px";
    document.body.appendChild(mark);
    as = { y0: ev.clientY, y: ev.clientY, t0: Date.now(), moved: false, sticky: false,
           acc: 0, last: 0, mark: mark, raf: 0 };
    root.classList.add("glappa-autoscroll");
    as.raf = window.requestAnimationFrame(autoscrollTick);
  }
  function pageScrollable() {
    return document.documentElement.scrollHeight > window.innerHeight + 4;
  }
  document.addEventListener("mousedown", function (ev) {
    if (as) {                       /* jeder Klick beendet es */
      ev.preventDefault();
      autoscrollStop();
      return;
    }
    if (ev.button !== 1 || ev.ctrlKey || ev.shiftKey || ev.altKey || ev.metaKey) return;
    var t = ev.target;
    if (t && t.closest && t.closest('a[href], input, textarea, select, button, [contenteditable="true"], .detail')) return;
    if (!pageScrollable()) return;
    ev.preventDefault();            /* sonst startet zusaetzlich das Browser-Autoscroll */
    autoscrollStart(ev);
  }, true);
  document.addEventListener("mousemove", function (ev) {
    if (!as) return;
    as.y = ev.clientY;
    if (Math.abs(ev.clientY - as.y0) > 6) as.moved = true;
  }, true);
  document.addEventListener("mouseup", function (ev) {
    if (!as || ev.button !== 1) return;
    ev.preventDefault();
    /* kurzer Klick ohne Bewegung -> bleibt an ("sticky") */
    if (!as.moved && Date.now() - as.t0 < 350) { as.sticky = true; return; }
    if (!as.sticky) autoscrollStop();
  }, true);
  /* Linux: mittlerer Klick fuegt sonst die Zwischenablage ein / oeffnet. */
  document.addEventListener("auxclick", function (ev) {
    if (ev.button === 1 && (as || root.classList.contains("glappa-autoscroll"))) ev.preventDefault();
  }, true);
  document.addEventListener("keydown", function (ev) { if (as) { if (ev.key === "Escape") ev.preventDefault(); autoscrollStop(); } }, true);
  window.addEventListener("wheel", autoscrollStop, { passive: true });
  window.addEventListener("blur", autoscrollStop);
  document.addEventListener("visibilitychange", autoscrollStop);

  /* ── Seitenwechsel "Glaaaaappa" (wie Gooooogle) ──────────────────────
   * Jede Seite ist ein "a" im Schriftzug, darunter die Zahl. Gebaut aus
   * SearXNGs eigenen Seiten-Formularen; die bleiben versteckt im DOM, damit
   * die Kuerzel n/p und das POST-Verfahren weiter funktionieren. */
  function formUrl(form) {
    var p = new URLSearchParams(new FormData(form));
    return (form.getAttribute("action") || "/search") + "?" + p.toString();
  }
  function pagerCol(tag, cls, ch, num, form) {
    var c = el(tag, "gp-col" + (cls ? " " + cls : ""));
    var a = el("span", "gp-ch");
    a.textContent = ch;
    c.appendChild(a);
    var n = el("span", "gp-num");
    n.textContent = num || "\u00a0";
    c.appendChild(n);
    if (form && tag === "a") {
      c.href = formUrl(form);
      c.addEventListener("click", function (ev) {
        startLoading();
        /* Wer in den Einstellungen POST gewaehlt hat, bekommt POST — die
         * Suchanfrage landet dann nicht in Adresszeile und Verlauf. */
        if ((form.getAttribute("method") || "get").toLowerCase() === "post") {
          ev.preventDefault();
          form.submit();
        }
      });
    }
    return c;
  }

  function buildPager() {
    var pag = document.getElementById("pagination");
    if (!pag || pag.querySelector(".glappa-pager") || onlyImages()) return;
    var nums = pag.querySelectorAll(".numbered_pagination form");
    if (!nums.length) return;
    var nav = el("div", "glappa-pager");
    nav.setAttribute("role", "navigation");
    nav.setAttribute("aria-label", "Seiten");
    var prev = pag.querySelector("form.previous_page");
    var next = pag.querySelector("form.next_page");
    if (prev) nav.appendChild(pagerCol("a", "gp-prev", "\u2039", "Zur\u00fcck", prev));
    nav.appendChild(pagerCol("span", "gp-g", "Gl", ""));
    var curIdx = 0, i;
    for (i = 0; i < nums.length; i++) {
      if (nums[i].querySelector(".page_number_current")) curIdx = i;
    }
    for (i = 0; i < nums.length; i++) {
      var label = (nums[i].querySelector('input[type="submit"], input[type="button"]') || {}).value || String(i + 1);
      /* gp-far: auf dem Handy nur die Seiten rund um die aktuelle zeigen */
      var far = Math.abs(i - curIdx) > 2 ? "gp-far" : "";
      nav.appendChild(i === curIdx ? pagerCol("span", "gp-current", "a", label)
                                   : pagerCol("a", far, "a", label, nums[i]));
    }
    nav.appendChild(pagerCol("span", "gp-end", "ppa", ""));
    if (next) nav.appendChild(pagerCol("a", "gp-next", "\u203a", "Weiter", next));
    pag.insertBefore(nav, pag.firstChild);
    pag.classList.add("glappa-pager-ready");
  }

  /* ── Footer wie bei Google: Region + Links, Kleingedrucktes unter "Info" ─ */
  function tidyFooter() {
    var footer = document.querySelector("footer");
    if (!footer || footer.querySelector(".glappa-footinfo")) return;
    if (!footer.firstElementChild) return;

    var aboutHref = "/info/de/about";
    var about = footer.querySelector('a[href*="/info/"]');
    if (about) aboutHref = about.getAttribute("href");

    var region = el("div", "glappa-foot-region");
    var lang = el("span", "glappa-foot-lang");
    var sel = document.getElementById("language");
    var hidden = document.querySelector('#search input[name="language"]');
    var opt = sel && sel.options[sel.selectedIndex];
    var langText = opt ? opt.textContent : (hidden && hidden.value ? "Sprache: " + hidden.value : "Alle Sprachen");
    lang.textContent = langText.replace(/[^\w\s\[\]().:,\u00c0-\u024f-]/g, "").replace(/\s+/g, " ").trim();
    region.appendChild(lang);
    var note = el("span", "glappa-foot-note");
    note.textContent = "Ergebnisse ohne Personalisierung \u2013 kein Tracking, kein Profil, keine Werbung";
    region.appendChild(note);

    var links = el("div", "glappa-foot-links");
    [["Einstellungen", "/preferences"], ["\u00dcber diese Suche", aboutHref],
     ["Glappa Home", "https://home.glappa.de"]].forEach(function (x) {
      var a = el("a");
      a.textContent = x[0];
      a.href = x[1];
      links.appendChild(a);
    });
    var details = el("details", "glappa-footinfo");
    var summary = el("summary");
    var link = el("span", "glappa-footlink");
    link.textContent = "Info";
    summary.appendChild(link);
    details.appendChild(summary);
    while (footer.firstChild) details.appendChild(footer.firstChild);
    links.appendChild(details);

    footer.appendChild(region);
    footer.appendChild(links);
  }

  /* Endlos-Scrollen (SearXNG-Einstellung): nachgeladene Treffer ebenfalls
   * mit Symbol/Namen versehen und gruppieren. */
  function watchResults() {
    var urls = document.getElementById("urls");
    if (!urls || !window.MutationObserver) return;
    var pending = false;
    new MutationObserver(function () {
      if (pending) return;
      pending = true;
      window.requestAnimationFrame(function () {
        pending = false;
        tidyVideos();
        decorateResults();
        groupSitelinks();
      });
    }).observe(urls, { childList: true });
  }

  function init() {
    tidyVideos();
    decorateResults();
    groupSitelinks();
    foldLongList();
    tidyInfobox();
    placeInfobox();
    imageGrid();
    buildPager();
    tidyFooter();
    addKeyHint();
    autofocusIndex();
    relatedSearches();
    videosBlock();
    watchResults();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
