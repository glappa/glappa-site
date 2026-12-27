/* glappa-bild.js — "Mit Bild suchen" fuer search.glappa.de (wie Google Bilder).
 *
 * Kamera-Knopf in der Suchleiste. Ein Bild kommt herein per
 *   - Strg+V irgendwo auf der Seite (Screenshot aus dem Snipping Tool)
 *   - Ziehen und Loslassen irgendwo auf der Seite
 *   - Datei auswaehlen, "Aus Zwischenablage" oder Bildlink im Feld
 *
 * Ablauf: Das Bild wird HIER im Browser verkleinert und neu als JPEG
 * gespeichert (dabei fallen Aufnahmedaten wie GPS weg), dann geht es an
 * /api/bildsuche/suche (home/bildsuche.py). Die Treffer erscheinen auf
 * derselben Seite. Bild und Treffer liegen im sessionStorage dieses Tabs,
 * damit Neu laden und der Zurueck-Knopf ohne neue Suche funktionieren.
 *
 * "Text lesen" legt den Text markierbar uebers Bild (glappa-text.js, laeuft
 * ganz im Browser), "Uebersetzen" ersetzt ihn dort (glappa-ueb.js, ebenso). Mit dem Haken "Nur Text lesen" entfaellt die Suche, das Bild
 * verlaesst das Geraet dann gar nicht.
 *
 * Wird wie glappa-search.js per Apache/nginx vor </body> injiziert, das
 * Aussehen steht in glappa-bild.css. Vanilla-JS, idempotent.
 */
(function () {
  "use strict";

  var API = "/api/bildsuche/";
  var PARAM = "bildsuche";
  var SPEICHER = "glappa_bild_";
  var KANTE = 1000;          /* laengste Bildkante beim Hochladen */
  var ERSTE_SEITEN = 8;

  var root = document.documentElement;
  var box = document.querySelector("#search .search_box");
  var main = document.querySelector("main");
  if (!box || !main || document.getElementById("glappa-bild-knopf")) return;

  var KAMERA = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M3 8V6a3 3 0 0 1 3-3h2M16 3h2a3 3 0 0 1 3 3v2M21 16v2a3 3 0 0 1-3 3h-2M8 21H6a3 3 0 0 1-3-3v-2"/><circle cx="12" cy="12" r="4"/></svg>';
  var MAC = /Mac|iPhone|iPad/.test(navigator.platform || "");

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  function knopf(cls, text, fn) {
    var b = el("button", cls, text);
    b.type = "button";              /* sitzt teils im Suchformular */
    b.addEventListener("click", fn);
    return b;
  }
  function aussen(cls, href) {
    var a = el("a", cls);
    a.href = /^https?:\/\//i.test(href) ? href : "#";
    a.rel = "noreferrer noopener";
    a.target = "_blank";
    return a;
  }

  /* ── Bild vorbereiten ────────────────────────────────────────────── */
  function verkleinern(datei) {
    return new Promise(function (ok, fehler) {
      var adresse = URL.createObjectURL(datei);
      var img = new Image();
      img.onload = function () {
        URL.revokeObjectURL(adresse);
        var b = img.naturalWidth || 800, h = img.naturalHeight || 800;
        var f = Math.min(1, KANTE / Math.max(b, h));
        var c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(b * f));
        c.height = Math.max(1, Math.round(h * f));
        var g = c.getContext("2d");
        g.fillStyle = "#fff";       /* durchsichtige PNGs: Weiss statt Schwarz */
        g.fillRect(0, 0, c.width, c.height);
        g.imageSmoothingQuality = "high";
        g.drawImage(img, 0, 0, c.width, c.height);
        ok(c.toDataURL("image/jpeg", 0.88));
      };
      img.onerror = function () {
        URL.revokeObjectURL(adresse);
        fehler(new Error("Dieses Bildformat kann dein Browser nicht öffnen. Nimm JPG, PNG oder WebP."));
      };
      img.src = adresse;
    });
  }
  function alsBlob(dataUrl) {
    var roh = atob(dataUrl.split(",")[1]);
    var bytes = new Uint8Array(roh.length);
    for (var i = 0; i < roh.length; i++) bytes[i] = roh.charCodeAt(i);
    return new Blob([bytes], { type: "image/jpeg" });
  }

  /* ── Merken (nur dieser Tab, hoechstens 5 Suchen) ─────────────────── */
  function merken(s) {
    try {
      var alte = Object.keys(sessionStorage).filter(function (k) { return k.indexOf(SPEICHER) === 0 && k !== SPEICHER + s.id; }).sort();
      while (alte.length >= 5) sessionStorage.removeItem(alte.shift());
      sessionStorage.setItem(SPEICHER + s.id, JSON.stringify(s));
    } catch (e) { /* voll oder gesperrt: dann eben ohne Merken */ }
  }
  function erinnern(id) {
    try { return JSON.parse(sessionStorage.getItem(SPEICHER + id)); } catch (e) { return null; }
  }

  /* ── Suchen ──────────────────────────────────────────────────────── */
  var laufend = null;               /* AbortController der aktuellen Suche */

  function starten(s, datei) {
    s.id = Date.now().toString(36);
    if (originalAdresse) URL.revokeObjectURL(originalAdresse);
    original = datei || null;
    originalAdresse = datei ? URL.createObjectURL(datei) : "";
    originalId = s.id;
    feldZu();
    merken(s);
    history.pushState({ glappaBild: s.id }, "", "/?" + PARAM + "=" + s.id);
    if (s.nurText) { abbrechen(); zeigen(s); } else abfragen(s);
  }
  function abbrechen() {
    if (laufend) laufend.abort();
    laufend = null;
  }
  function abfragen(s) {
    abbrechen();
    var ab = laufend = new AbortController();
    zeigen(s, "laden");
    var anfrage = s.bild
      ? { headers: { "Content-Type": "image/jpeg" }, body: alsBlob(s.bild) }
      : { headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: s.link }) };
    anfrage.method = "POST";
    anfrage.signal = ab.signal;
    fetch(API + "suche", anfrage).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) {
        if (!r.ok || !d.seiten) throw new Error(d.error || "Die Bildersuche antwortet gerade nicht.");
        return d;
      });
    }).then(function (d) {
      if (ab !== laufend) return;
      s.treffer = d;
      merken(s);
      zeigen(s);
    }).catch(function (e) {
      if (ab !== laufend || e.name === "AbortError") return;
      zeigen(s, "fehler", e instanceof TypeError ? "Keine Verbindung zum Server." : e.message);
    });
  }
  function mitDatei(datei) {
    var nurText = !feld.hidden && haken.checked;
    verkleinern(datei).then(function (bild) {
      starten({ bild: bild, nurText: nurText }, datei);
    }, function (e) {
      feldAuf();
      melden(e.message);
    });
  }
  function mitLink(link) {
    link = link.trim();
    if (!/^https?:\/\/[^\s.]+\.\S+$/i.test(link)) { melden("Das ist kein Bildlink. Er muss mit https:// anfangen."); return; }
    if (haken.checked) { melden("Für „Nur Text lesen“ füg das Bild selbst ein, nicht den Link."); return; }
    starten({ link: link });
  }

  /* ── Eingabefeld unter der Suchleiste ────────────────────────────── */
  var auf = knopf("", "", function () { if (feld.hidden) feldAuf(); else feldZu(); });
  auf.id = "glappa-bild-knopf";
  /* Handy (Dunkel/Hell): SearXNG klappt die Suchleiste bei Fokus ueber die
   * ganze Seite. Kaeme der Fokus schon beim Druecken, spraenge der Knopf
   * unter dem Finger weg und der Tipp ginge ins Leere. */
  auf.addEventListener("mousedown", function (ev) { ev.preventDefault(); });
  auf.innerHTML = KAMERA;
  auf.title = "Mit Bild suchen (Screenshot einfach mit " + (MAC ? "⌘V" : "Strg+V") + " einfügen)";
  auf.setAttribute("aria-label", "Mit Bild suchen");
  auf.setAttribute("aria-expanded", "false");
  box.insertBefore(auf, document.getElementById("send_search"));

  /* Eingaben hier haben absichtlich KEIN name-Attribut: das Feld liegt im
   * Suchformular und darf nichts an SearXNG mitschicken. */
  var feld = el("div");
  feld.id = "glappa-bild-feld";
  feld.hidden = true;
  feld.setAttribute("role", "group");
  feld.setAttribute("aria-label", "Mit Bild suchen");

  var datei = el("input");
  datei.type = "file";
  datei.accept = "image/*";
  datei.hidden = true;
  datei.addEventListener("change", function () {
    if (datei.files[0]) mitDatei(datei.files[0]);
    datei.value = "";
  });

  var kopf = el("div", "gb-kopf");
  kopf.appendChild(el("strong", "", "Mit Bild suchen"));
  var zu = knopf("gb-zu", "×", function () { feldZu(); auf.focus(); });
  zu.setAttribute("aria-label", "Schließen");
  kopf.appendChild(zu);

  var ablage = el("div", "gb-ablage");
  var satz = el("p", "gb-satz");
  satz.innerHTML = MAC ? "Screenshot mit <kbd>⌘</kbd> <kbd>V</kbd> einfügen" : "Screenshot mit <kbd>Strg</kbd> <kbd>V</kbd> einfügen";
  ablage.appendChild(satz);
  ablage.appendChild(el("p", "gb-leise", "oder ein Bild hierher ziehen"));
  var reihe = el("div", "gb-reihe");
  if (navigator.clipboard && navigator.clipboard.read) {
    reihe.appendChild(knopf("gb-knopf gb-haupt-knopf", "Aus Zwischenablage", ausZwischenablage));
  }
  reihe.appendChild(knopf("gb-knopf", "Datei auswählen", function () { datei.click(); }));
  ablage.appendChild(reihe);

  var hakenZeile = el("label", "gb-haken");
  var haken = el("input");
  haken.type = "checkbox";
  hakenZeile.appendChild(haken);
  hakenZeile.appendChild(el("span", "", "Nur Text lesen, nicht suchen (das Bild bleibt auf deinem Gerät)"));

  var linkReihe = el("div", "gb-reihe gb-link");
  var linkFeld = el("input");
  linkFeld.type = "url";
  linkFeld.placeholder = "Bildlink einfügen";
  linkFeld.setAttribute("aria-label", "Bildlink");
  linkFeld.addEventListener("keydown", function (ev) {
    if (ev.key !== "Enter") return;
    ev.preventDefault();            /* sonst schickt Enter die Textsuche ab */
    mitLink(linkFeld.value);
  });
  linkReihe.appendChild(linkFeld);
  linkReihe.appendChild(knopf("gb-knopf", "Suchen", function () { mitLink(linkFeld.value); }));

  var meldung = el("p", "gb-meldung");
  meldung.setAttribute("role", "alert");
  function melden(t) { meldung.textContent = t || ""; }

  [kopf, ablage, hakenZeile, linkReihe, meldung,
   el("p", "gb-leise", "Zum Suchen geht das Bild verkleinert an Yandex. Glappa speichert es nicht. Text lesen und übersetzen läuft auf deinem Gerät."),
   datei].forEach(function (x) { feld.appendChild(x); });
  box.appendChild(feld);

  function feldAuf() {
    melden("");
    feld.hidden = false;
    root.classList.add("glappa-bild-feld-auf");
    auf.setAttribute("aria-expanded", "true");
    /* Fokus aus dem Textfeld nehmen: schliesst die Vorschlagsliste. */
    var erster = reihe.querySelector("button");
    if (erster) erster.focus({ preventScroll: true });
  }
  function feldZu() {
    feld.hidden = true;
    root.classList.remove("glappa-bild-feld-auf");
    auf.setAttribute("aria-expanded", "false");
    linkFeld.value = "";
    haken.checked = false;
  }
  document.addEventListener("pointerdown", function (ev) {
    if (!feld.hidden && !feld.contains(ev.target) && !auf.contains(ev.target)) feldZu();
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && !feld.hidden) { feldZu(); auf.focus(); }
  });

  function ausZwischenablage() {
    navigator.clipboard.read().then(function (dinge) {
      for (var i = 0; i < dinge.length; i++) {
        var typ = dinge[i].types.filter(function (t) { return /^image\//.test(t); })[0];
        if (typ) return dinge[i].getType(typ).then(mitDatei);
      }
      melden("In der Zwischenablage ist kein Bild.");
    }).catch(function () {
      melden("Der Browser gibt die Zwischenablage nicht frei. Drück stattdessen " + (MAC ? "⌘V." : "Strg+V."));
    });
  }

  /* ── Einfuegen und Ziehen, ueberall auf der Seite ─────────────────── */
  function erstesBild(liste) {
    for (var i = 0; liste && i < liste.length; i++) {
      if (/^image\//.test(liste[i].type)) return liste[i];
    }
    return null;
  }
  document.addEventListener("paste", function (ev) {
    var d = ev.clipboardData;
    var bild = d && erstesBild(d.files);
    if (!bild) return;
    /* Word & Co. legen zu kopiertem TEXT auch ein Bild davon ab. Im
     * Textfeld ist dann der Text gemeint. */
    if (/^(INPUT|TEXTAREA)$/.test(ev.target.tagName || "") && d.getData("text/plain")) return;
    ev.preventDefault();
    mitDatei(bild);
  });

  var schleier = el("div", "", "Bild hier loslassen");
  schleier.id = "glappa-bild-schleier";
  schleier.hidden = true;
  document.body.appendChild(schleier);
  function hatDatei(ev) {
    return ev.dataTransfer && [].indexOf.call(ev.dataTransfer.types, "Files") > -1;
  }
  document.addEventListener("dragover", function (ev) {
    if (!hatDatei(ev)) return;
    ev.preventDefault();            /* sonst oeffnet der Browser die Datei */
    ev.dataTransfer.dropEffect = "copy";
    schleier.hidden = false;
  });
  document.addEventListener("dragleave", function (ev) {
    if (!ev.relatedTarget) schleier.hidden = true;     /* Fenster verlassen */
  });
  document.addEventListener("drop", function (ev) {
    schleier.hidden = true;
    if (!hatDatei(ev)) return;
    ev.preventDefault();
    var bild = erstesBild(ev.dataTransfer.files);
    if (bild) { mitDatei(bild); return; }
    feldAuf();
    melden("Das ist kein Bild.");
  });

  /* ── Dasselbe Bild bei Google Lens ───────────────────────────────────
   * Per Bildlink statt Upload: einen Upload von fremder Seite verknuepft
   * Google nicht mit dem Besucher ("Bild nicht gefunden"). Der Link zeigt
   * auf die Fassung, die nach der Suche ohnehin bei Yandex liegt. */
  function lensLink(s) {
    var cbir = s.treffer && s.treffer.cbir;
    var bild = s.link || (cbir && "https://avatars.mds.yandex.net/get-images-cbir/" + cbir + "/orig");
    return bild ? "https://lens.google.com/uploadbyurl?url=" + encodeURIComponent(bild) : "";
  }

  /* ── Text im Bild ────────────────────────────────────────────────── */
  var original = null, originalId = "", originalAdresse = "";   /* volle Aufloesung, nur im Speicher */
  var lesung = null;                      /* { id, kasten } des letzten Lesens */

  function skriptLaden(name, meldung) {
    return new Promise(function (ok, fehler) {
      var s = el("script");
      s.src = "/" + name;
      s.onload = ok;
      s.onerror = function () { s.remove(); fehler(new Error(meldung)); };
      document.head.appendChild(s);
    });
  }
  function textLaden() {
    return window.glappaText ? Promise.resolve() : skriptLaden("glappa-text.js", "Die Texterkennung konnte nicht geladen werden.");
  }
  function uebLaden() {
    return window.glappaUeb ? Promise.resolve() : skriptLaden("glappa-ueb.js", "Der Übersetzer konnte nicht geladen werden.");
  }
  /* o: { schrift, von } von Hand gewaehlt, { uebersetzen } gleich danach uebersetzen */
  function lesen(s, o) {
    o = o || {};
    var kasten = el("section", "gb-abschnitt gb-lesen");
    lesung = { id: s.id, kasten: kasten };
    var stand = el("p", "gb-status", "Texterkennung wird geladen …");
    kasten.appendChild(el("h2", "", "Text im Bild"));
    kasten.appendChild(stand);
    if (ansicht && ansichtId === s.id) zeigenOhneNeu(s);
    textLaden().then(function () {
      var vorab = window.glappaText.buehne(bildAdresse(s), null);
      vorab.classList.add("gb-sucht");
      kasten.appendChild(vorab);
      return window.glappaText.lesen(originalId === s.id && original || bildAdresse(s), function (t) { stand.textContent = t; }, o.schrift);
    }).then(function (text) {
      s.text = text;
      text.von = o.von || "";
      var gemerkt = erinnern(s.id) || s;    /* evtl. sind die Treffer inzwischen da */
      gemerkt.text = text;
      merken(gemerkt);
      textFuellen(kasten, s, o.uebersetzen);
    }).catch(function (e) {
      var vorab = kasten.querySelector(".gb-buehne");
      if (vorab) vorab.remove();
      stand.textContent = e.message;
      kasten.appendChild(knopf("gb-knopf", "Nochmal versuchen", function () { lesen(s, o); }));
    });
  }
  /* Das schaerfste Bild, das da ist: nach dem Neuladen nur noch das kleine. */
  function bildAdresse(s) {
    return originalId === s.id && originalAdresse || s.bild || API + "vorschau?gross=1&cbir=" + encodeURIComponent(s.treffer.cbir);
  }
  function auswahl(beschriftung, paare, wert, fn) {
    var l = el("label", "gb-auswahl", beschriftung + " "), w = el("select");
    paare.forEach(function (p) { var o = el("option", "", p[1]); o.value = p[0]; w.appendChild(o); });
    w.value = wert;
    w.addEventListener("change", function () { fn(w.value); });
    l.appendChild(w);
    return l;
  }
  function textFuellen(kasten, s, gleichUebersetzen) {
    var text = s.text, G = window.glappaText, finger = window.matchMedia("(pointer: coarse)").matches;
    kasten.textContent = "";
    var kopf = el("div", "gb-textkopf"), knoepfe = el("div", "gb-reihe");
    kopf.appendChild(el("h2", "", "Text im Bild"));
    kopf.appendChild(knoepfe);
    kasten.appendChild(kopf);

    /* ── Sprache im Bild ──
     * Wird erkannt. Falls das nicht stimmt: von Hand waehlen, bei anderer
     * Schrift wird das Bild damit neu gelesen. */
    var ueb = null, von = text.von || "", leer = !text.stuecke.length;
    var sprachen = el("div", "gb-sprachen");
    var sprache = auswahl("Sprache im Bild:", [["", leer ? "Automatisch" : "wird erkannt …"]], "", function (wert) {
      var netz = wert && window.glappaUeb.schrift(wert);
      if (wert && text.schriften.indexOf(netz) < 0) { lesen(s, { schrift: netz, von: wert, uebersetzen: !!ueb }); return; }
      von = text.von = wert;
      var gemerkt = erinnern(s.id) || s;
      gemerkt.text = text;
      merken(gemerkt);
      if (ueb) uebersetzen();
    });
    var bekannt = [];
    function erkannt(codes) {
      bekannt = codes;
      var namen = codes.slice(0, 3).map(window.glappaUeb ? window.glappaUeb.name : String), mehr = codes.length - namen.length;
      sprache.querySelector("option").textContent = codes.length ? namen.join(" + ") + (mehr ? " + " + mehr + " weitere" : "") + " (erkannt)" : "Automatisch";
    }
    sprachen.appendChild(sprache);
    uebLaden().then(function () { return Promise.all([window.glappaUeb.sprachen(), leer ? [] : window.glappaUeb.erkennen(text)]); }).then(function (r) {
      var w = sprache.querySelector("select");
      r[0].von.forEach(function (p) { var o = el("option", "", p[1]); o.value = p[0]; w.appendChild(o); });
      w.value = von;
      erkannt(r[1]);
    }).catch(function () { erkannt([]); });
    if (leer) {
      kasten.appendChild(el("p", "", "In diesem Bild ist kein lesbarer Text."));
      kasten.appendChild(sprachen);
      return;
    }

    /* ── Uebersetzen ── */
    var zeigtUeb = false, lauf = 0, nach = "de", ziel = null, stand = el("p", "gb-status");
    try { nach = localStorage.getItem("glappa_ziel") || "de"; } catch (e) { /* gesperrt */ }
    stand.hidden = true;
    stand.setAttribute("role", "status");
    var ueKnopf = knopf("gb-knopf gb-ueb-knopf", "Übersetzen", function () {
      if (zeigtUeb) { zeigtUeb = false; zeigen(); } else if (ueb) { zeigtUeb = true; zeigen(); } else uebersetzen();
    });
    function uebersetzen() {
      var ich = ++lauf;
      ueKnopf.disabled = true;
      stand.hidden = false;
      stand.textContent = "Übersetzer wird geladen …";
      uebLaden().then(function () {
        return Promise.all([
          window.glappaUeb.bild(bildAdresse(s), text, von, nach, function (m) { if (ich === lauf) stand.textContent = m; }),
          window.glappaUeb.sprachen()
        ]);
      }).then(function (r) {
        if (ich !== lauf) return;
        ueb = r[0];
        zeigtUeb = !ueb.gleich;
        ueKnopf.disabled = false;
        stand.hidden = !ueb.gleich && !ueb.fehlt.length;
        stand.textContent = ueb.fehlt.length ? "Nicht übersetzt: " + ueb.fehlt.map(window.glappaUeb.name).join(", ") + ". Der Übersetzer dafür fehlt oder ließ sich nicht laden." :
          ueb.von.length === 1 && ueb.von[0] === ueb.nach ? "Der Text ist schon auf " + window.glappaUeb.name(ueb.nach) + "." : "Hier gibt es nichts zu übersetzen.";
        if (!ziel) sprachen.appendChild(ziel = auswahl("Übersetzen nach:", r[1].nach, nach, function (w) {
          nach = w;
          try { localStorage.setItem("glappa_ziel", w); } catch (e) { /* gesperrt */ }
          uebersetzen();
        }));
        zeigen();
      }).catch(function (e) {
        if (ich !== lauf) return;
        ueKnopf.disabled = false;
        stand.textContent = e.message;
      });
    }
    function stelleUebersetzen(t, melden) {
      return uebLaden().then(function () { return window.glappaUeb.stelle(t, von, bekannt, nach, melden); });
    }

    /* ── Bild mit Text, Original oder Uebersetzung ── */
    var buehne = null, stelle = null;
    function sichtbar() { return zeigtUeb ? ueb.text : text; }
    function zeigen() {
      var neu = G.buehne(bildAdresse(s), sichtbar(), zeigtUeb ? null : stelleUebersetzen);
      if (buehne) buehne.replaceWith(neu);
      buehne = neu;
      if (stelle) buehne.stellen(stelle.getAttribute("aria-pressed") === "true");
      feld.textContent = G.alles(sichtbar());
      ueKnopf.textContent = zeigtUeb ? "Original zeigen" : "Übersetzen";
    }
    if (finger) {
      stelle = knopf("gb-knopf gb-stellen", "Stelle auswählen", function () {
        var an = stelle.getAttribute("aria-pressed") !== "true";
        stelle.setAttribute("aria-pressed", an);
        buehne.stellen(an);
      });
      stelle.setAttribute("aria-pressed", "false");
      knoepfe.appendChild(stelle);
    }
    var kopieren = knopf("gb-knopf gb-haupt-knopf", "Alles kopieren", function () {
      function fertig(ok) {
        kopieren.textContent = ok ? "Kopiert" : "Markiert, jetzt " + (MAC ? "⌘C" : "Strg+C");
        setTimeout(function () { kopieren.textContent = "Alles kopieren"; }, 2500);
      }
      function vonHand() { liste.open = true; feld.focus(); getSelection().selectAllChildren(feld); fertig(false); }
      if (!navigator.clipboard) { vonHand(); return; }
      navigator.clipboard.writeText(G.alles(sichtbar())).then(function () { fertig(true); }, vonHand);
    });
    kopieren.setAttribute("aria-live", "polite");
    knoepfe.appendChild(ueKnopf);
    knoepfe.appendChild(kopieren);
    kasten.appendChild(sprachen);
    kasten.appendChild(stand);

    /* Derselbe Text noch einmal als Liste, fuer kleine Bildschirme. */
    var liste = el("details", "gb-liste"), feld = el("div", "gb-gelesen");
    liste.open = finger;
    liste.appendChild(el("summary", "", "Als Text anzeigen"));
    feld.tabIndex = 0;
    feld.setAttribute("role", "textbox");
    feld.setAttribute("aria-readonly", "true");
    feld.setAttribute("aria-multiline", "true");
    feld.setAttribute("aria-label", "Text im Bild");
    /* Als reiner Text kopieren, und Strg+A meint den Text, nicht die Seite. */
    feld.addEventListener("copy", function (ev) {
      ev.clipboardData.setData("text/plain", String(getSelection()));
      ev.preventDefault();
    });
    feld.addEventListener("keydown", function (ev) {
      if (!(ev.ctrlKey || ev.metaKey) || ev.key.toLowerCase() !== "a") return;
      ev.preventDefault();
      getSelection().selectAllChildren(feld);
    });
    liste.appendChild(feld);
    zeigen();
    kasten.appendChild(buehne);
    kasten.appendChild(el("p", "gb-leise", finger
      ? "Text gedrückt halten zum Markieren, oder „Stelle auswählen“ und mit dem Finger einen Rahmen ziehen."
      : "Text mit der Maus markieren oder einen Rahmen um eine Stelle ziehen, dann " + (MAC ? "⌘C" : "Strg+C") + " oder Rechtsklick und Kopieren."));
    if (buehne.querySelector(".gb-wackelig")) kasten.appendChild(el("p", "gb-leise", "Gepunktet unterstrichene Wörter sind unsicher gelesen."));
    kasten.appendChild(liste);
    if (gleichUebersetzen) uebersetzen();
  }
  function textKasten(s) {
    if (lesung && lesung.id === s.id) return lesung.kasten;
    if (!s.text || s.text.v !== 3) return null;       /* noch vom alten Leser, der nur eine Schrift je Bild kannte */
    var kasten = el("section", "gb-abschnitt gb-lesen");
    lesung = { id: s.id, kasten: kasten };
    textLaden().then(function () { textFuellen(kasten, s); }, function (e) { kasten.appendChild(el("p", "", e.message)); });
    return kasten;
  }
  /* Den Textkasten in die offene Ansicht setzen, ohne sie neu zu bauen. */
  function zeigenOhneNeu(s) {
    ansicht.querySelectorAll(".gb-lesen, .gb-lesen-knopf").forEach(function (e) { e.remove(); });
    var haupt = ansicht.querySelector(".gb-haupt");
    haupt.insertBefore(textKasten(s), haupt.firstChild);
  }

  /* ── Ergebnisansicht ─────────────────────────────────────────────── */
  var ansicht = null, ansichtId = "";

  function vorschau(id) { return API + "vorschau?id=" + encodeURIComponent(id); }
  function masse(x) { return x.b && x.h ? x.b + " × " + x.h : ""; }

  function bildchen(src, alt) {
    var i = el("img");
    i.loading = "lazy";
    i.decoding = "async";
    i.alt = alt || "";
    i.addEventListener("error", function () { i.classList.add("gb-kaputt"); });
    i.src = src;
    return i;
  }
  function seitenZeile(x) {
    var a = aussen("gb-seite", x.url);
    var rahmen = el("span", "gb-seite-bild");
    if (x.vorschau) rahmen.appendChild(bildchen(vorschau(x.vorschau)));
    a.appendChild(rahmen);
    var t = el("span", "gb-seite-text");
    t.appendChild(el("span", "gb-domain", x.domain + (masse(x) ? " · " + masse(x) : "")));
    t.appendChild(el("span", "gb-titel", x.titel));
    if (x.text) t.appendChild(el("span", "gb-text", x.text));
    a.appendChild(t);
    return a;
  }
  function kachel(x) {
    var v = Math.max(0.5, Math.min(2.4, x.b && x.h ? x.b / x.h : 1));
    var a = aussen("gb-kachel", x.url);
    a.style.setProperty("--v", v);
    a.title = x.titel;
    a.appendChild(bildchen(vorschau(x.vorschau), x.titel));
    a.appendChild(el("span", "gb-domain", x.domain));
    return a;
  }
  function abschnitt(haupt, titel) {
    var s = el("section", "gb-abschnitt");
    s.appendChild(el("h2", "", titel));
    haupt.appendChild(s);
    return s;
  }

  function trefferBauen(haupt, t) {
    if (!t.seiten.length && !t.aehnlich.length) {
      haupt.appendChild(el("p", "gb-status", t.cbir ? "Zu diesem Bild gibt es keine Treffer. Versuch einen engeren Ausschnitt oder Google Lens."
        : "Unter diesem Link ließ sich kein Bild abrufen. Kopier das Bild selbst und füg es ein."));
      return;
    }
    if (t.begriffe.length) {
      var chips = el("div", "gb-reihe gb-begriffe");
      t.begriffe.forEach(function (b) {
        var a = el("a", "gb-knopf", b);
        a.href = "/search?q=" + encodeURIComponent(b);
        chips.appendChild(a);
      });
      haupt.appendChild(chips);
    }
    if (t.seiten.length) {
      /* Yandex liefert auch zu nie veroeffentlichten Bildern (eigener
       * Screenshot) Seiten, dann aber nur aehnliche. Andere Groessen gibt es
       * nur, wenn es genau dieses Bild im Netz gefunden hat. */
      var s = abschnitt(haupt, t.groessen.length ? "Seiten mit diesem Bild" : "Seiten mit ähnlichen Bildern");
      var liste = el("div", "gb-seiten");
      t.seiten.slice(0, ERSTE_SEITEN).forEach(function (x) { liste.appendChild(seitenZeile(x)); });
      s.appendChild(liste);
      var rest = t.seiten.slice(ERSTE_SEITEN);
      if (rest.length) {
        var mehr = knopf("gb-knopf gb-mehr", rest.length + " weitere anzeigen", function () {
          rest.forEach(function (x) { liste.appendChild(seitenZeile(x)); });
          mehr.remove();
          liste.children[ERSTE_SEITEN].focus();
        });
        s.appendChild(mehr);
      }
    }
    if (t.aehnlich.length) {
      var ae = abschnitt(haupt, "Ähnliche Bilder");
      var gitter = el("div", "gb-gitter");
      t.aehnlich.forEach(function (x) { gitter.appendChild(kachel(x)); });
      ae.appendChild(gitter);
    }
  }

  /* Aus demselben Grund: solange die Suchleiste den Fokus hat, verdeckt sie
   * auf dem Handy die Ansicht. */
  function fokusWeg() {
    if (ansicht && feld.hidden && box.contains(document.activeElement)) document.activeElement.blur();
  }
  function zeigen(s, zustand, text) {
    schliessen();
    root.classList.add("glappa-bild-an");
    ansicht = el("div");
    ansicht.id = "glappa-bild";
    ansichtId = s.id;

    var links = el("aside", "gb-links");
    var quelle = s.bild || (s.treffer && s.treffer.cbir ? API + "vorschau?cbir=" + encodeURIComponent(s.treffer.cbir) : "");
    if (quelle) {
      var gross = el("img", "gb-original");
      gross.alt = "Dein Bild";
      gross.src = quelle;
      gross.addEventListener("click", function () { if (!textKasten(s)) lesen(s); });
      links.appendChild(gross);
      if (!textKasten(s) && !s.nurText) {
        links.appendChild(knopf("gb-knopf gb-haupt-knopf gb-lesen-knopf", "Text lesen", function () { lesen(s); }));
        links.appendChild(knopf("gb-knopf gb-haupt-knopf gb-lesen-knopf", "Übersetzen", function () { lesen(s, { uebersetzen: true }); }));
      }
    } else {
      links.appendChild(el("p", "gb-leise gb-linktext", s.link));
    }
    links.appendChild(knopf("gb-knopf", "Anderes Bild", function () { window.scrollTo({ top: 0, behavior: "instant" }); feldAuf(); }));
    if (lensLink(s)) {
      var lens = aussen("gb-knopf", lensLink(s));
      lens.textContent = "Bei Google Lens suchen";
      links.appendChild(lens);
    }
    if (s.treffer && s.treffer.groessen.length) {
      links.appendChild(el("p", "gb-leise", "Andere Größen"));
      var g = el("div", "gb-groessen");
      s.treffer.groessen.forEach(function (x) {
        var a = aussen("", x.url);
        a.textContent = masse(x);
        g.appendChild(a);
      });
      links.appendChild(g);
    }
    ansicht.appendChild(links);

    var haupt = el("div", "gb-haupt");
    haupt.setAttribute("aria-live", "polite");
    if (textKasten(s)) haupt.appendChild(textKasten(s));
    if (s.nurText) {
      haupt.appendChild(knopf("gb-knopf", "Auch ähnliche Bilder suchen", function () {
        s.nurText = false;
        merken(s);
        abfragen(s);
      }));
    } else if (zustand === "laden") {
      ansicht.classList.add("gb-laedt");
      haupt.appendChild(el("p", "gb-status", "Suche läuft …"));
    } else if (zustand === "fehler") {
      haupt.appendChild(el("p", "gb-status", text));
      var wege = el("div", "gb-reihe gb-wege");
      wege.appendChild(knopf("gb-knopf", "Nochmal versuchen", function () { abfragen(s); }));
      var google = aussen("gb-knopf", "https://images.google.com/");
      google.textContent = "Google Bilder öffnen";
      wege.appendChild(google);
      haupt.appendChild(wege);
    } else {
      trefferBauen(haupt, s.treffer);
    }
    ansicht.appendChild(haupt);
    main.appendChild(ansicht);
    fokusWeg();
    if (s.nurText && !textKasten(s)) lesen(s);
  }
  function schliessen() {
    if (ansicht) ansicht.remove();
    ansicht = null;
    root.classList.remove("glappa-bild-an");
  }

  /* Adresse -> Ansicht: beim Laden, bei Zurueck und bei Vorwaerts. */
  function ausAdresse() {
    var id = new URLSearchParams(location.search).get(PARAM);
    var s = id && erinnern(id);
    if (s && !s.treffer && !s.nurText) { abfragen(s); return; }
    abbrechen();
    if (s) zeigen(s); else schliessen();
  }
  window.addEventListener("popstate", ausAdresse);
  if (location.search.indexOf(PARAM + "=") > -1) {
    ausAdresse();
    window.addEventListener("load", function () { setTimeout(fokusWeg, 0); });   /* nach dem autofocus von SearXNG */
  }
})();
