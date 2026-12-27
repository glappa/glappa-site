/* glappa-text.js — Text aus einem Bild lesen, komplett im Browser.
 *
 * Wird erst geladen, wenn jemand "Text lesen" drueckt (glappa-bild.js). Das
 * Bild bleibt auf dem Geraet: Tesseract laeuft hier als WebAssembly, die
 * Dateien dazu (rund 6 MB, einmalig) liegen unter /glappa-ocr/.
 *
 * Warum nicht der Text, den Yandex bei der Bildersuche mitliefert: zu einem
 * Screenshot mit 26 Textstellen kamen dort nur 8 heil an, und eine Pruef-
 * summe hatte falsche Ziffern, ohne jeden Hinweis (Stand 2026-12-27).
 *
 * glappaText(bild, melden) -> Promise auf Zeilen. Eine Zeile ist eine Liste
 * aus [Wort, unsicher], grosse Luecken stehen als ["\t", 0] dazwischen.
 */
(function () {
  "use strict";
  if (window.glappaText) return;

  var ORT = location.origin + "/glappa-ocr/7.0.0/";
  var PIXEL = 9e6;           /* so gross wird das Bild fuer Tesseract */
  var KACHEL = 16, RAND = 24; /* Raster fuer den Hintergrund, in Bildpunkten */
  var UNSICHER = 75, MUELL = 60;       /* Sicherheit in Prozent */

  var geladen = null;
  function laden() {
    return geladen = geladen || new Promise(function (ok, fehler) {
      var s = document.createElement("script");
      s.src = ORT + "tesseract.min.js";
      s.onload = function () { ok(window.Tesseract); };
      s.onerror = function () { geladen = null; s.remove(); fehler(new Error("Die Texterkennung konnte nicht geladen werden.")); };
      document.head.appendChild(s);
    });
  }

  function flaeche(img, b, h) {
    var c = document.createElement("canvas");
    c.width = b;
    c.height = h;
    var g = c.getContext("2d", { willReadFrequently: true });
    g.fillStyle = "#fff";
    g.fillRect(0, 0, b, h);
    g.imageSmoothingQuality = "high";
    g.drawImage(img, 0, 0, b, h);
    return g;
  }
  function grau(p, i) { return (p[i] * 77 + p[i + 1] * 150 + p[i + 2] * 29) >> 8; }

  /* Screenshots mischen helle Schrift auf dunkel und dunkle auf hell, dazu
   * kleine 13-px-Schrift. Darum: vergroessern und jeden Punkt durch seinen
   * Abstand zum Hintergrund ringsum ersetzen. Uebrig bleibt immer dunkle
   * Schrift auf Weiss. Hintergrund = Median je Kachel (mit Umgebung). */
  function aufbereiten(img) {
    var b = img.naturalWidth || 800, h = img.naturalHeight || 800;
    var f = Math.max(0.2, Math.min(3, Math.sqrt(PIXEL / (b * h))));
    var kb = Math.max(1, Math.round(b * Math.min(1, f))), kh = Math.max(1, Math.round(h * Math.min(1, f)));
    var klein = flaeche(img, kb, kh);
    var p = klein.getImageData(0, 0, kb, kh).data;
    var sp = Math.ceil(kb / KACHEL), ze = Math.ceil(kh / KACHEL);
    var grund = new Float32Array(sp * ze), zaehler = new Uint32Array(256);
    for (var zy = 0; zy < ze; zy++) {
      for (var zx = 0; zx < sp; zx++) {
        zaehler.fill(0);
        var x0 = Math.max(0, zx * KACHEL - RAND), x1 = Math.min(kb, (zx + 1) * KACHEL + RAND);
        var y0 = Math.max(0, zy * KACHEL - RAND), y1 = Math.min(kh, (zy + 1) * KACHEL + RAND);
        for (var y = y0; y < y1; y++) for (var x = x0; x < x1; x++) zaehler[grau(p, (y * kb + x) * 4)]++;
        var halb = (x1 - x0) * (y1 - y0) / 2, summe = 0, w = 0;
        while ((summe += zaehler[w]) < halb) w++;
        grund[zy * sp + zx] = w;
      }
    }
    var v = Math.max(1, f);
    var gb = Math.round(kb * v), gh = Math.round(kh * v);
    var gross = v > 1 ? flaeche(img, gb, gh) : klein;
    var bild = gross.getImageData(0, 0, gb, gh), q = bild.data;
    for (var j = 0; j < gh; j++) {
      var fy = Math.max(0, Math.min(ze - 1, j / v / KACHEL - 0.5)), iy = Math.min(fy | 0, Math.max(0, ze - 2)), ty = fy - iy;
      var a = iy * sp, u = Math.min(iy + 1, ze - 1) * sp;
      for (var i = 0; i < gb; i++) {
        var fx = Math.max(0, Math.min(sp - 1, i / v / KACHEL - 0.5)), ix = Math.min(fx | 0, Math.max(0, sp - 2)), tx = fx - ix, r = Math.min(ix + 1, sp - 1);
        var hg = (grund[a + ix] * (1 - tx) + grund[a + r] * tx) * (1 - ty) + (grund[u + ix] * (1 - tx) + grund[u + r] * tx) * ty;
        var o = (j * gb + i) * 4;
        q[o] = q[o + 1] = q[o + 2] = Math.max(0, 255 - 1.1 * Math.abs(grau(q, o) - hg));
      }
    }
    gross.putImageData(bild, 0, 0);
    return gross.canvas;
  }

  /* Tesseract liefert lose Textstuecke. Was auf gleicher Hoehe steht, wird
   * eine Zeile; grosse Luecken werden Tabulatoren (passt so auch in Excel). */
  function ordnen(daten) {
    var stuecke = [];
    (daten.blocks || []).forEach(function (b) {
      b.paragraphs.forEach(function (a) {
        a.lines.forEach(function (l) {
          var worte = l.words.filter(function (w) { return w.text.trim(); });
          var zeichen = 0, gut = 0;
          worte.forEach(function (w) { zeichen += w.text.length; gut += w.text.length * w.confidence; });
          if (!zeichen) return;
          /* Lange Codes sind schwer zu lesen, aber kein Muell: markieren
           * statt weglassen, auch wenn sie in Stuecke zerfallen sind. */
          var ganz = worte.map(function (w) { return w.text; }).join("");
          var code = /^[\w.-]{16,}$/.test(ganz) && ganz.replace(/\D/g, "").length > 5;
          var hoehen = worte.map(function (w) { return w.bbox.y1 - w.bbox.y0; }).sort(function (x, y) { return x - y; });
          stuecke.push({ zeichen: zeichen, sicher: code ? 100 : gut / zeichen, worte: worte, x0: worte[0].bbox.x0, x1: worte[worte.length - 1].bbox.x1,
            m: (l.bbox.y0 + l.bbox.y1) / 2, h: hoehen[hoehen.length >> 1] });
        });
      });
    });
    /* Symbole, angeschnittene Zeilen und vor allem Fotos werden zu Buchstaben-
     * salat. In einem Foto ist das die Mehrheit: dann zaehlt nur, was lang
     * und deutlich ist (ein Schild, eine Bildunterschrift). */
    var salat = stuecke.filter(function (s) { return s.sicher < MUELL; }).length;
    var foto = salat > 0.3 * stuecke.length;
    stuecke = stuecke.filter(function (s) {
      return foto ? s.zeichen > 3 && s.sicher >= 80 : s.sicher >= (s.zeichen < 3 ? UNSICHER : MUELL);
    });
    stuecke.sort(function (x, y) { return x.m - y.m; });
    var zeilen = [];
    stuecke.forEach(function (s) {
      var z = zeilen[zeilen.length - 1];
      if (z && Math.abs(s.m - z.m) < 0.6 * Math.min(s.h, z.h)) z.teile.push(s);
      else zeilen.push({ m: s.m, h: s.h, teile: [s] });
    });
    return zeilen.map(function (z) {
      var aus = [], ende = null;
      z.teile.sort(function (x, y) { return x.x0 - y.x0; }).forEach(function (s) {
        if (ende !== null && s.x0 - ende > 1.2 * z.h) aus.push(["\t", 0]);
        s.worte.forEach(function (w) { aus.push([w.text.replace(/[\u2018\u2019]/g, "'"), w.confidence < UNSICHER ? 1 : 0]); });
        ende = s.x1;
      });
      return aus;
    });
  }

  /* Zweiter Blick auf unsichere Woerter (lange Codes, Pruefsummen): einzeln
   * in zwei anderen Groessen lesen und die sicherste Lesart behalten. */
  function nachlesen(arbeiter, leinwand, daten) {
    var offen = [];
    (daten.blocks || []).forEach(function (b) {
      b.paragraphs.forEach(function (a) {
        a.lines.forEach(function (l) {
          l.words.forEach(function (w) { if (w.confidence < UNSICHER && w.text.length > 5) offen.push(w); });
        });
      });
    });
    offen = offen.sort(function (x, y) { return y.text.length - x.text.length; }).slice(0, 8);
    var kette = arbeiter.setParameters({ tessedit_pageseg_mode: "7" });
    offen.forEach(function (w) {
      [0.8, 1.3].forEach(function (f) {
        kette = kette.then(function () {
          var k = w.bbox, rand = 14, b = k.x1 - k.x0 + 2 * rand, h = k.y1 - k.y0 + 2 * rand;
          var c = document.createElement("canvas");
          c.width = Math.round(b * f);
          c.height = Math.round(h * f);
          var g = c.getContext("2d");
          g.fillStyle = "#fff";
          g.fillRect(0, 0, c.width, c.height);
          g.imageSmoothingQuality = "high";
          g.drawImage(leinwand, k.x0 - rand, k.y0 - rand, b, h, 0, 0, c.width, c.height);
          return arbeiter.recognize(c, {}, { text: true, blocks: false });
        }).then(function (r) {
          var neu = r.data.text.trim();
          if (neu && !/\s/.test(neu) && r.data.confidence > w.confidence) { w.text = neu; w.confidence = r.data.confidence; }
        });
      });
    });
    return kette.then(function () { return daten; });
  }

  function oeffnen(bild) {
    return new Promise(function (ok, fehler) {
      var adresse = typeof bild === "string" ? bild : URL.createObjectURL(bild);
      var img = new Image();
      img.onload = function () { ok(img); };
      img.onerror = function () { fehler(new Error("Das Bild lässt sich nicht öffnen.")); };
      img.src = adresse;
    });
  }

  window.glappaText = function (bild, melden) {
    var arbeiter = null, leinwand;
    melden("Texterkennung wird geladen …");
    return Promise.all([laden(), oeffnen(bild)]).then(function (r) {
      leinwand = aufbereiten(r[1]);
      if (typeof bild !== "string") URL.revokeObjectURL(r[1].src);
      return new Promise(function (ok, fehler) {
        r[0].createWorker(["deu", "eng"], 1, {
          workerPath: ORT + "worker.min.js", workerBlobURL: false,
          corePath: ORT + "tesseract-core-simd-lstm.wasm.js",
          langPath: ORT.slice(0, -1), cacheMethod: "none",     /* liegt im HTTP-Cache */
          errorHandler: fehler,      /* fehlt eine Sprachdatei, kommt das NUR hier an */
          logger: function (m) {
            if (m.status === "recognizing text") melden("Text wird gelesen … " + Math.round(m.progress * 100) + " %");
          }
        }).then(ok, fehler);
      }).then(function (w) {
        arbeiter = w;
        /* 11 = "verstreuter Text": findet auch Knoepfe, Reiter, Etiketten. */
        return w.setParameters({ tessedit_pageseg_mode: "11", debug_file: "/dev/null" });
      }).then(function () { return arbeiter.recognize(leinwand, {}, { text: false, blocks: true }); })
        .then(function (r) { return nachlesen(arbeiter, leinwand, r.data); });
    }).then(function (daten) {
      arbeiter.terminate();
      return ordnen(daten);
    }, function (e) {
      if (arbeiter) arbeiter.terminate();
      throw e instanceof Error ? e : new Error("Die Texterkennung konnte nicht geladen werden.");
    });
  };
})();
