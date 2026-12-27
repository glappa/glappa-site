/* glappa-text.js — Text im Bild lesen und direkt auf dem Bild markieren.
 *
 * Wird erst geladen, wenn jemand "Text lesen" drueckt (glappa-bild.js).
 *   glappaText.lesen(bild, melden, schrift) -> Promise auf { v, ratio, schriften, stuecke }
 *   glappaText.buehne(src, text, uebersetzen) -> Element: Bild mit Text darueber
 *   glappaText.alles(text)                  -> der ganze Text, Spalten per Tabulator
 *
 * Gelesen wird im Browser (glappa-text-worker.js, PP-OCRv5): das Bild bleibt
 * auf dem Geraet. Die Dateien dazu (rund 16 MB, einmalig) liegen unter
 * /glappa-ocr/, fremde Schriften kommen bei Bedarf dazu. Tesseract war vorher
 * drin und ist an Schrift auf Fotos gescheitert; Yandex liest Screenshots zu
 * schlecht (Stand 2026-12-27).
 *
 * Ein Stueck ist eine Textzeile im Bild: Mitte x/y, Breite b, Hoehe h (alles
 * in Bildbreiten), Winkel w, reihe = Zeilennummer im ganzen Bild, worte =
 * [Text, unsicher, von, bis] mit von/bis als Anteil der Stueckbreite.
 */
(function () {
  "use strict";
  if (window.glappaText) return;

  var SEITE = 1280;            /* so gross sucht das Modell nach Text */
  var SCHRIFT = "Arial, Helvetica, sans-serif";
  var MAC = /Mac|iPhone|iPad/.test(navigator.platform || "");

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }

  /* ── Lesen ───────────────────────────────────────────────────────── */
  function Arbeiter() {
    var w = new Worker("/glappa-text-worker.js", { type: "module" }), nr = 0, offen = {};
    function alleAbsagen() {
      Object.keys(offen).forEach(function (k) { offen[k][1](new Error("Die Texterkennung konnte nicht geladen werden.")); });
      offen = {};
    }
    w.onmessage = function (ev) {
      var o = offen[ev.data.nr];
      delete offen[ev.data.nr];
      if (!o) return;
      if (ev.data.fehler) { console.warn("Texterkennung:", ev.data.fehler); o[1](new Error("Die Texterkennung konnte nicht geladen werden.")); } else o[0](ev.data.wert);
    };
    w.onerror = alleAbsagen;
    this.tu = function (auftrag) {
      return new Promise(function (ok, fehler) {
        auftrag.nr = ++nr;
        offen[nr] = [ok, fehler];
        w.postMessage(auftrag);
      });
    };
    this.ende = function () { w.terminate(); };
  }

  function pixel(bild) {
    return new Promise(function (ok, fehler) {
      var adresse = typeof bild === "string" ? bild : URL.createObjectURL(bild);
      var img = new Image();
      img.onload = function () {
        var b = img.naturalWidth || 800, h = img.naturalHeight || 800, f = Math.min(1, Math.sqrt(12e6 / (b * h)));
        var c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(b * f));
        c.height = Math.max(1, Math.round(h * f));
        var g = c.getContext("2d", { willReadFrequently: true });
        g.fillStyle = "#fff";
        g.fillRect(0, 0, c.width, c.height);
        g.imageSmoothingQuality = "high";
        g.drawImage(img, 0, 0, c.width, c.height);
        if (typeof bild !== "string") URL.revokeObjectURL(adresse);
        ok(g.getImageData(0, 0, c.width, c.height));
      };
      img.onerror = function () { fehler(new Error("Das Bild lässt sich nicht öffnen.")); };
      img.src = adresse;
    });
  }

  /* Fremde Schriften, in der Reihenfolge, in der sie probiert werden. */
  var SCHRIFTEN = {
    kyrillisch: /[\u0400-\u052f]/,
    ostasiatisch: /[\u3040-\u30ff\u3400-\u9fff]/,
    koreanisch: /[\uac00-\ud7af]/,
    arabisch: /[\u0600-\u06ff]/,
    thai: /[\u0e00-\u0e7f]/,
    indisch: /[\u0900-\u097f]/,
    griechisch: /[\u0370-\u03ff\u1f00-\u1fff]/
  };
  /* Buchstaben, die lateinisch genauso aussehen: "KACCA" steht auch auf Russisch da. */
  var GLEICH = {
    kyrillisch: ["ABCEHKMOPTXYaceopxy", "\u0410\u0412\u0421\u0415\u041d\u041a\u041c\u041e\u0420\u0422\u0425\u0423\u0430\u0441\u0435\u043e\u0440\u0445\u0443"],
    griechisch: ["ABEHIKMNOPTXYZov", "\u0391\u0392\u0395\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a7\u03a5\u0396\u03bf\u03bd"]
  };
  function ohneLuecken(z) { return z.zeichen.filter(function (x) { return x[0] !== " "; }); }
  /* Wie viel der Zeile blieb leer (in Zeilenhoehen)? Zaehlt nur Stellen, an
   * denen mehr als ein Buchstabe fehlt. */
  function loch(z) {
    var l = z.kasten.b / z.kasten.h, vor = -0.5, summe = 0;
    ohneLuecken(z).map(function (x) { return x[1] * l; }).sort(function (a, b) { return a - b; }).concat(l + 0.5).forEach(function (m) {
      if (m - vor > 1.8) summe += m - vor - 1;
      vor = m;
    });
    return summe;
  }
  /* Wie gut passt das Gelesene zur Zeile? Das falsche Netz laesst die Zeile
   * fast leer oder ist unsicher, das richtige liest ueber 0,9. */
  function guete(z, schrift) {
    var c = ohneLuecken(z), l = z.kasten.b / z.kasten.h;
    var sicher = c.reduce(function (s, x) { return s + x[2]; }, 0) / (c.length || 1);
    return sicher * Math.min(1, c.length / l / (schrift === "arabisch" ? 0.6 : 1), Math.max(0, 1 - loch(z) / l));      /* Arabisch zieht Buchstaben gern lang */
  }
  function treffer(z, schrift) { return z.zeichen.filter(function (x) { return SCHRIFTEN[schrift].test(x[0]); }).length; }
  function anteil(z, schrift) { return treffer(z, schrift) / (ohneLuecken(z).length || 1); }
  /* Lateinisch gelesen, aber da steht wohl etwas anderes */
  function fremd(z) { return guete(z) < 0.75 || loch(z) > 1.5 || anteil(z, "griechisch") > 0.3; }
  function passt(neu, alt, schrift) {
    var g = guete(neu, schrift);
    if (GLEICH[schrift]) return g > 0.8 && g > guete(alt) && anteil(neu, schrift) >= 0.5;       /* findet leicht irgendwo ein paar aehnliche Buchstaben */
    return g > 0.7 && g > guete(alt) - 0.05 && (anteil(neu, schrift) >= 0.3 || (treffer(neu, schrift) > 1 && loch(neu) < loch(alt)));
  }
  /* Einzelne Woerter einer russischen oder griechischen Zeile kommen manchmal
   * in lateinischen Zeichen: gleich aussehende zurueckverwandeln. */
  function angleichen(z, schrift) {
    var g = GLEICH[schrift], wort = [];
    if (!g || anteil(z, schrift) < 0.5) return z;
    z.zeichen.concat([[" "]]).forEach(function (c) {
      if (c[0] !== " ") { if (/\p{L}/u.test(c[0])) wort.push(c); return; }
      if (wort.every(function (x) { return g[0].indexOf(x[0]) >= 0; })) wort.forEach(function (x) { x[0] = g[1][g[0].indexOf(x[0])]; });
      wort = [];
    });
    return z;
  }

  /* Vietnamesisch ist lateinisch, aber Buchstaben wie \u1ea5 oder \u1ee3 kennt das
   * lateinische Netz nicht und laesst sie weg: "KH\u00d4NG PH\u1eacN S\u1ef0" wird zu "KHNG PHN S".
   * Verdaechtig sind also mehrere Silben ohne Selbstlaut. */
  var VIET = /[\u01a0\u01a1\u01af\u01b0\u1ea0-\u1ef9]/, SILBE = /^(ngh?|nh|kh|ph|th|tr|ch|gh|[bcd\u0111ghklmnprstvx])(ng|nh|ch|[cmnpt])$/i;
  function vietVerdacht(zeilen) {
    var text = zeilen.filter(function (z) { return !z.schrift && !fremd(z); }).map(function (z) { return z.zeichen.map(function (x) { return x[0]; }).join(""); }).join(" ");
    var worte = text.match(/[\p{L}\d]+/gu) || [], silben = worte.filter(function (w) { return SILBE.test(w); }).length;
    return VIET.test(text) || (silben > 1 && silben > 0.15 * worte.length);
  }

  /* wunsch: "" = selbst erkennen, "latein", "vietnamesisch" oder ein Name aus SCHRIFTEN */
  function lesen(bild, melden, wunsch) {
    var alle = [], daten;
    function neu() { var a = new Arbeiter(); alle.push(a); return a; }
    function ende() { alle.forEach(function (a) { a.ende(); }); }

    /* Lange Zeilen kosten am meisten: die zuerst, auf mehrere Kerne verteilt.
     * Die Antwort hat dieselbe Reihenfolge wie die Kaesten. */
    function laenge(k) { return Math.max(k.b / k.h, k.h / k.b); }
    function zeilenLesen(kaesten, schrift) {
      var folge = kaesten.map(function (k, i) { return i; }).sort(function (a, b) { return laenge(kaesten[b]) - laenge(kaesten[a]); });
      var arbeit = kaesten.reduce(function (s, k) { return s + laenge(k); }, 0);
      var kerne = Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 2) >> 1, Math.ceil(arbeit / 150)));
      var fertig = 0, naechster = 0, zeilen = [], laeufe = [];
      function weiter(a) {
        if (naechster >= folge.length) return Promise.resolve();
        var i = folge[naechster++];
        return a.tu({ art: "lesen", kasten: kaesten[i], schrift: schrift }).then(function (z) {
          zeilen[i] = angleichen(z, schrift);
          melden("Text wird gelesen … " + Math.round(++fertig / kaesten.length * 100) + " %");
          return weiter(a);
        });
      }
      for (var i = 0; i < kerne; i++) laeufe.push(alle[i] ? weiter(alle[i]) : neu().tu({ art: "bereit", bild: daten, schrift: schrift }).then(weiter.bind(null, alle[i])));
      return Promise.all(laeufe).then(function () { return zeilen; });
    }

    /* Jede Zeile kann eine andere Schrift haben: was lateinisch (fast) leer
     * bleibt, geht der Reihe nach an die anderen Netze. Kann eines davon eine
     * der deutlichen Zeilen lesen, bekommt es alle offenen. Danach fangen die
     * uebrigen Zeilen von vorn an, bis keine mehr zugeordnet werden kann. */
    function fremdeSchriften(zeilen) {
      var gefunden = [], liste = wunsch ? [wunsch] : Object.keys(SCHRIFTEN), stelle = 0;
      var offen = zeilen.filter(wunsch ? function (z) { return guete(z) < 0.9 || fremd(z); } : fremd);
      if (offen.some(function (z) { return anteil(z, "griechisch") > 0.3; })) liste.sort(function (a, b) { return (b === "griechisch") - (a === "griechisch"); });
      /* Kurze Flecken sind oft Symbole. Fuer sie allein lohnt das Laden nur, wenn sonst nichts zu lesen ist. */
      var kurz = wunsch ? 0 : offen.length === zeilen.length && !offen.some(function (z) { return laenge(z.kasten) >= 1.5; }) ? 0.7 : 1.5;
      function deutlich(z) { return wunsch || (z.kasten.p >= 0.9 && laenge(z.kasten) >= kurz); }
      function ersetzen(alt, neu, name) {
        neu.schrift = name;
        zeilen[zeilen.indexOf(alt)] = neu;
        offen = offen.filter(function (z) { return z !== alt; });
      }
      function versuch() {
        var name = liste[stelle++];
        if (!name) return zeilen;
        var probe = offen.filter(function (z) { return deutlich(z) && !(z.probiert && z.probiert[name]); })
          .sort(function (a, b) { return laenge(b.kasten) - laenge(a.kasten); }).slice(0, 8);
        if (!probe.length) return versuch();
        if (!gefunden.length) melden("Andere Schrift erkannt, die passende Erkennung wird geladen …");
        function lies(name) {
          return Promise.all(probe.map(function (z) {
            (z.probiert = z.probiert || {})[name] = true;
            return alle[0].tu({ art: "lesen", kasten: z.kasten, schrift: name });
          })).then(function (l) {
            return l.reduce(function (s, z, i) { return s + (passt(z, probe[i], name) ? guete(z, name) : 0); }, 0);
          });
        }
        return lies(name).then(function (wert) {
          if (!wert) return versuch();
          /* Russische und griechische GROSSBUCHSTABEN sehen sich aehnlich, da entscheidet der Vergleich. */
          var andere = !GLEICH[name] || wunsch || gefunden.length ? "" : name === "griechisch" ? "kyrillisch" : "griechisch";
          if (!andere || wert > 0.97 * probe.length) return annehmen(name);
          return lies(andere).then(function (w) { return annehmen(w > wert ? andere : name); });
        });
      }
      function annehmen(name) {
        gefunden.push(name);
        stelle = 0;
        var alt = offen.slice();
        return zeilenLesen(alt.map(function (z) { return z.kasten; }), name).then(function (neue) {
          neue.forEach(function (z, i) {
            (alt[i].probiert = alt[i].probiert || {})[name] = true;
            if (passt(z, alt[i], name)) ersetzen(alt[i], z, name);
          });
          return gleiche(name);
        }).then(versuch);
      }
      /* Zeilen aus (fast) gleich aussehenden Buchstaben klaeren sich erst, wenn die Schrift bekannt ist. */
      function gleiche(name) {
        if (!GLEICH[name]) return null;
        var alt = zeilen.filter(function (z) {
          var b = z.zeichen.filter(function (x) { return /\p{L}/u.test(x[0]); });
          return !z.schrift && b.length > 1 && (guete(z) < 0.93 || b.every(function (x) { return GLEICH[name][0].indexOf(x[0]) >= 0; }));
        });
        return zeilenLesen(alt.map(function (z) { return z.kasten; }), name).then(function (neue) {
          neue.forEach(function (z, i) { if (guete(z) > 0.8 && anteil(z, name) > 0.5) ersetzen(alt[i], z, name); });
        });
      }
      return Promise.resolve(versuch());
    }

    /* Nur Zeilen mit solchen Buchstaben uebernehmen: Zahlen liest das andere Netz besser. */
    function vietnamesisch(zeilen) {
      var alt = zeilen.filter(function (z) { return !z.schrift && ohneLuecken(z).length > 1; });
      melden("Vietnamesisch erkannt, die passende Erkennung wird geladen …");
      return zeilenLesen(alt.map(function (z) { return z.kasten; }), "vietnamesisch").then(function (neue) {
        neue.forEach(function (z, i) {
          if (guete(z) < 0.7 || ohneLuecken(z).length < ohneLuecken(alt[i]).length || !z.zeichen.some(function (x) { return VIET.test(x[0]); })) return;
          z.schrift = "vietnamesisch";
          zeilen[zeilen.indexOf(alt[i])] = z;
        });
        return zeilen;
      });
    }

    melden("Texterkennung wird geladen …");
    var erster = neu();
    return Promise.all([pixel(bild), erster.tu({ art: "bereit", schrift: "" })]).then(function (r) {
      daten = r[0];
      melden("Text wird gesucht …");
      return erster.tu({ art: "finden", bild: daten, faktor: Math.min(3, SEITE / Math.max(daten.width, daten.height)) });
    }).then(function (kaesten) {
      return zeilenLesen(kaesten, "");
    }).then(function (zeilen) {
      return SCHRIFTEN[wunsch] || !wunsch ? fremdeSchriften(zeilen) : zeilen;
    }).then(function (zeilen) {
      return wunsch === "vietnamesisch" || (!wunsch && vietVerdacht(zeilen)) ? vietnamesisch(zeilen) : zeilen;
    }).then(function (zeilen) {
      ende();
      var text = ordnen(zeilen, daten.width, daten.height);
      text.schriften = zeilen.map(function (z) { return z.schrift || (fremd(z) ? "" : "latein"); }).concat(wunsch || [])
        .filter(function (s, i, l) { return s && l.indexOf(s) === i; });
      return text;
    }, function (e) { ende(); throw e; });
  }

  /* Zeichen -> Worte. Ein Wort reicht bis zum Anfang des naechsten, damit
   * die Markierung keine Loecher hat. */
  function worteAus(z) {
    var schritte = [], i;
    for (i = 1; i < z.length; i++) schritte.push(Math.abs(z[i][1] - z[i - 1][1]));
    schritte.sort(function (a, b) { return a - b; });
    var halb = Math.min(0.5, (schritte[schritte.length >> 1] || 0.6) * 0.6), worte = [], w = null;
    z.forEach(function (c) {
      if (c[0] === " ") { w = null; return; }
      if (!w) worte.push(w = { t: "", p: 1, a: 1, e: 0 });
      w.t += c[0];
      w.p = Math.min(w.p, c[2]);
      w.a = Math.min(w.a, Math.max(0, c[1] - halb));
      w.e = Math.max(w.e, Math.min(1, c[1] + halb));
    });
    worte.slice().sort(function (x, y) { return x.a - y.a; }).forEach(function (x, n, l) { if (l[n + 1]) x.e = l[n + 1].a; });
    return worte.map(function (x) { return [x.t, x.p < 0.6 ? 1 : 0, rund(x.a), rund(x.e)]; });
  }
  function rund(x) { return Math.round(x * 1e4) / 1e4; }

  function ordnen(zeilen, breite, hoehe) {
    var stuecke = [];
    zeilen.forEach(function (z) {
      var c = z.zeichen.filter(function (x) { return x[0] !== " "; });
      var sicher = c.reduce(function (s, x) { return s + x[2]; }, 0) / (c.length || 1);
      /* Symbole und Muster werden zu einzelnen, unsicheren Zeichen. */
      if (!c.length || sicher < (c.length < 3 ? 0.9 : 0.6)) return;
      var k = z.kasten;
      stuecke.push({ x: rund(k.mx / breite), y: rund(k.my / breite), b: rund(k.b / breite), h: rund(k.h / breite), w: rund(k.w), worte: worteAus(z.zeichen) });
      if (c.filter(function (x) { return /[\u0590-\u08ff]/.test(x[0]); }).length > c.length / 2) stuecke[stuecke.length - 1].links = 1;     /* nach links geschrieben */
    });
    reihen(stuecke);
    stuecke.sort(inReihen);
    return { v: 3, ratio: breite / hoehe, stuecke: bloecke(stuecke) };
  }
  /* reihe: was auf gleicher Hoehe steht (fuer Tabellen). */
  function reihen(stuecke) {
    var reihe = -1, vor = null;
    stuecke.slice().sort(function (p, q) { return p.y - q.y; }).forEach(function (s) {
      if (!vor || Math.abs(s.y - vor.y) > 0.5 * Math.min(s.h, vor.h)) { reihe++; vor = s; }
      s.reihe = reihe;
    });
  }
  /* Lesereihenfolge: erst der ganze Block (Schild, Absatz, Spalte), dann der
   * naechste. So markiert man ein Schild, ohne den Text daneben mitzunehmen. */
  function bloecke(stuecke) {
    var vater = stuecke.map(function (s, i) { return i; });
    function wurzel(i) { while (vater[i] !== i) i = vater[i]; return i; }
    stuecke.forEach(function (p, i) {
      stuecke.forEach(function (q, j) {
        if (j <= i || Math.abs(p.w - q.w) > 0.15) return;
        var h = Math.min(p.h, q.h), c = Math.cos(p.w), s = Math.sin(p.w), dx = q.x - p.x, dy = q.y - p.y;
        var laengs = Math.abs(dx * c + dy * s) - (p.b + q.b) / 2, quer = Math.abs(dy * c - dx * s) - (p.h + q.h) / 2;
        if (Math.max(p.h, q.h) > 1.7 * h) return;
        if (laengs < -0.3 * Math.min(p.b, q.b) ? quer < 0.9 * h : quer < -0.5 * h && laengs < 1.2 * h) vater[wurzel(j)] = wurzel(i);
      });
    });
    var erste = {};
    stuecke.forEach(function (s, i) { var r = wurzel(i); s.block = r; if (!(r in erste)) erste[r] = i; });
    return stuecke.slice().sort(function (p, q) { return erste[p.block] - erste[q.block] || inReihen(p, q); });
  }
  function inReihen(p, q) { return p.reihe - q.reihe || (p.links && q.links ? q.x - p.x : p.x - q.x); }

  /* Teile [{ s: Stueck, t: Text }] -> Text; nebeneinander = Tabulator. */
  function zusammen(teile) {
    var aus = "", vor = null;
    teile.forEach(function (x) {
      if (vor && vor !== x.s) {
        aus = aus.replace(/ $/, "");
        var luecke = Math.abs(x.s.x - vor.x) - (x.s.b + vor.b) / 2;
        aus += x.s.absatz !== undefined && x.s.absatz === vor.absatz ? (x.s.eng ? "" : " ") : x.s.reihe !== vor.reihe ? "\n" : luecke > vor.h ? "\t" : " ";
      }
      aus += x.t;
      vor = x.s;
    });
    return aus.replace(/ $/, "");
  }
  function zeile(s) { return s.worte.map(function (w) { return w[0]; }).join(s.eng ? "" : " "); }
  function nachReihen(p, q) { return inReihen(p.s, q.s); }
  function alles(text) {
    if (text.absaetze) return text.absaetze.join("\n");      /* uebersetzt */
    return zusammen(text.stuecke.map(function (s) {
      return { s: s, t: zeile(s) };
    }).sort(nachReihen));
  }

  /* ── Bild mit Text darueber ──────────────────────────────────────── */
  var messer = document.createElement("canvas").getContext("2d");
  messer.font = "100px " + SCHRIFT;

  /* uebersetzen: optional, Text -> Promise auf die Uebersetzung. Dann hat das
   * kleine Menue an der Auswahl auch diesen Knopf. */
  function lage(s) {
    return "left:" + (s.x - s.b / 2) * 100 + "cqw;top:" + (s.y - s.h / 2) * 100 + "cqw;width:" + s.b * 100 + "cqw;height:" + s.h * 100 + "cqw;transform:rotate(" + s.w + "rad)";
  }
  function buehne(src, text, uebersetzen) {
    var huelle = el("div", "gb-buehne"), flaeche = el("div", "gb-flaeche"), img = el("img");
    huelle.style.setProperty("--r", text ? text.ratio : 1.5);
    huelle.tabIndex = -1;
    img.alt = "Dein Bild";
    img.draggable = false;
    img.onload = function () {
      huelle.style.setProperty("--r", img.naturalWidth / img.naturalHeight);
      huelle.style.setProperty("--nb", img.naturalWidth + "px");
    };
    img.src = src;
    flaeche.appendChild(img);
    huelle.appendChild(flaeche);
    if (!text || !text.stuecke.length) return huelle;

    /* Jedes Wort ist echter, durchsichtiger Text genau ueber seiner Stelle:
     * darum gehen Strg+C und Rechtsklick wie auf jeder Seite. Alle Masse in
     * cqw (Anteil der Bildbreite), so passt es bei jeder Groesse. */
    var ebene = el("div", "gb-ebene" + (text.decken ? " gb-uebersetzt" : "")), worte = [];
    (text.decken || []).forEach(function (d) {
      var z = el("div", "gb-decke");
      z.style.cssText = lage(d) + ";background:" + d.grund;
      ebene.appendChild(z);
    });
    text.stuecke.forEach(function (s) {
      var z = el("div", "gb-stueck");
      z.style.cssText = lage(s) + (s.farbe ? ";--gb-schriftfarbe:" + s.farbe : "");
      s.worte.forEach(function (w, i) {
        var t = w[0] + (i + 1 < s.worte.length && !s.eng ? " " : ""), e = el("span", "gb-wort" + (w[1] ? " gb-wackelig" : ""), t);
        var soll = (w[3] - w[2]) * s.b, ist = messer.measureText(t).width / 100 * s.h * 0.8;
        e.style.cssText = "left:" + w[2] * 100 + "%;font-size:" + s.h * 80 + "cqw;line-height:" + s.h * 100 + "cqw;transform:scaleX(" + soll / (ist || 1) + ")";
        e.dir = "auto";
        z.appendChild(e);
        worte.push({ e: e, k: e.firstChild, s: s, w: w, t: t, links: /[\u0590-\u08ff]/.test(t) });
      });
      ebene.appendChild(z);
    });
    flaeche.appendChild(ebene);

    var rahmen = el("div", "gb-rahmen"), blase = el("div", "gb-blase"), stellen = false;
    ["ol", "or", "ul", "ur"].forEach(function (x) { var g = el("i", "gb-ecke gb-" + x); g.dataset.ecke = x; rahmen.appendChild(g); });
    rahmen.hidden = blase.hidden = true;
    flaeche.appendChild(rahmen);
    huelle.appendChild(blase);

    /* ── Auswahl ── */
    function markiert() {
      var sel = getSelection(), teile = [];
      for (var r = 0; r < sel.rangeCount; r++) {
        var b = sel.getRangeAt(r);
        if (b.collapsed || !b.intersectsNode(ebene)) continue;
        worte.forEach(function (w) {
          if (!b.intersectsNode(w.k) || w.e.classList.contains("gb-aussen")) return;
          var a = b.startContainer === w.k ? b.startOffset : 0, z = b.endContainer === w.k ? b.endOffset : w.t.length;
          if (z > a) teile.push({ s: w.s, t: w.t.slice(a, z) });
        });
      }
      return zusammen(rahmen.hidden ? teile : teile.sort(nachReihen));
    }
    function waehlen(a, ao, z, zo) { getSelection().setBaseAndExtent(a.k, ao, z.k, zo); }
    function leeren() {
      if (markiert()) getSelection().removeAllRanges();
      rahmenWeg();
      blase.hidden = true;
    }
    function rahmenWeg() {
      rahmen.hidden = true;
      worte.forEach(function (w) { w.e.classList.remove("gb-aussen"); });
    }
    function alleWaehlen() { rahmenWeg(); waehlen(worte[0], 0, worte[worte.length - 1], worte[worte.length - 1].t.length); blaseZeigen(); }

    /* Punkt im Bild (in Bildbreiten) -> naechstes Wort, Zeichen und Abstand */
    function punkt(ev) {
      var r = flaeche.getBoundingClientRect();
      return { x: (ev.clientX - r.left) / r.width, y: (ev.clientY - r.top) / r.width, r: r };
    }
    function treffer(p) {
      var best = null;
      worte.forEach(function (w) {
        var s = w.s, c = Math.cos(s.w), si = Math.sin(s.w), dx = p.x - s.x, dy = p.y - s.y;
        var u = dx * c + dy * si + s.b / 2, v = dy * c - dx * si, a = w.w[2] * s.b, z = w.w[3] * s.b;
        var quer = Math.max(0, Math.abs(v) - s.h / 2), laengs = Math.max(0, a - u, u - z), d = quer * 3 + laengs;
        if (!best || d < best.d) best = { w: w, d: d, ab: Math.hypot(quer, laengs), o: Math.max(0, Math.min(w.t.length, Math.round((w.links ? z - u : u - a) / (z - a) * w.t.length))) };
      });
      return best;
    }

    var zug = null, eigen = false;
    /* Sonst legt der Browser gleich danach seine eigene Auswahl darueber. */
    flaeche.addEventListener("mousedown", function (ev) { if (eigen && ev.button === 0) ev.preventDefault(); });
    flaeche.addEventListener("pointerdown", function (ev) {
      if (ev.button !== 0) return;                     /* Rechtsklick laesst die Auswahl stehen */
      eigen = false;
      var finger = ev.pointerType === "touch", ecke = ev.target.dataset && ev.target.dataset.ecke;
      if (finger && !stellen && !ecke) return;         /* Finger: scrollen und langes Druecken wie ueblich */
      eigen = true;
      huelle.focus({ preventScroll: true });
      flaeche.setPointerCapture(ev.pointerId);
      blase.hidden = true;
      var p = punkt(ev), t = treffer(p);
      if (ecke) {
        var k = rahmen.kante;
        zug = { rahmen: true, x: ecke[1] === "l" ? k.x1 : k.x0, y: ecke[0] === "o" ? k.y1 : k.y0, weit: true };
      } else if (!stellen && t.ab * p.r.width < 5) {
        rahmenWeg();
        zug = { von: t };
        if (klicks(ev) === 2) waehlen(t.w, 0, t.w, t.w.t.replace(/ $/, "").length);
        else if (klicks.zahl > 2) { var z = worte.filter(function (w) { return w.s === t.w.s; }); waehlen(z[0], 0, z[z.length - 1], z[z.length - 1].t.length); } else waehlen(t.w, t.o, t.w, t.o);
        zug.fest = klicks.zahl > 1;
      } else {
        leeren();
        zug = { rahmen: true, x: p.x, y: p.y };
      }
    });
    function klicks(ev) {
      var l = klicks.letzter;
      klicks.zahl = l && ev.timeStamp - l.t < 450 && Math.hypot(ev.clientX - l.x, ev.clientY - l.y) < 5 ? klicks.zahl + 1 : 1;
      klicks.letzter = { t: ev.timeStamp, x: ev.clientX, y: ev.clientY };
      return klicks.zahl;
    }
    flaeche.addEventListener("pointermove", function (ev) {
      var p = punkt(ev);
      if (!zug) {
        flaeche.style.cursor = ev.target.dataset && ev.target.dataset.ecke ? "" : !stellen && treffer(p).ab * p.r.width < 5 ? "text" : "crosshair";
        return;
      }
      if (!zug.rahmen) {
        if (zug.fest) return;
        var t = treffer(p);
        waehlen(zug.von.w, zug.von.o, t.w, t.o);
        return;
      }
      if (!zug.weit && Math.hypot(p.x - zug.x, p.y - zug.y) * p.r.width < 6) return;
      zug.weit = true;
      var hoch = p.r.height / p.r.width, x = Math.max(0, Math.min(1, p.x)), y = Math.max(0, Math.min(hoch, p.y));
      rahmenSetzen({ x0: Math.min(x, zug.x), x1: Math.max(x, zug.x), y0: Math.min(y, zug.y), y1: Math.max(y, zug.y) });
    });
    function los() {
      if (!zug) return;
      var z = zug;
      zug = null;
      if (z.rahmen && !z.weit) return;                 /* nur geklickt: Auswahl ist schon leer */
      blaseZeigen();
    }
    flaeche.addEventListener("pointerup", los);
    flaeche.addEventListener("pointercancel", los);

    /* Rahmen: alles darin ist markiert, alles andere nimmt nicht teil. */
    function rahmenSetzen(k) {
      rahmen.kante = k;
      rahmen.hidden = false;
      rahmen.style.cssText = "left:" + k.x0 * 100 + "cqw;top:" + k.y0 * 100 + "cqw;width:" + (k.x1 - k.x0) * 100 + "cqw;height:" + (k.y1 - k.y0) * 100 + "cqw";
      var drin = worte.filter(function (w) {
        var m = ((w.w[2] + w.w[3]) / 2 - 0.5) * w.s.b, x = w.s.x + m * Math.cos(w.s.w), y = w.s.y + m * Math.sin(w.s.w);
        var ja = x > k.x0 && x < k.x1 && y > k.y0 && y < k.y1;
        w.e.classList.toggle("gb-aussen", !ja);
        return ja;
      });
      if (drin.length) waehlen(drin[0], 0, drin[drin.length - 1], drin[drin.length - 1].t.length);
      else getSelection().removeAllRanges();
    }

    /* ── Kleines Menue an der Auswahl ── */
    function blaseZeigen() {
      var t = markiert();
      blase.textContent = "";
      blase.className = "gb-blase";
      blase.hidden = !t && rahmen.hidden;
      if (blase.hidden) return;
      if (t) {
        blase.appendChild(kopierKnopf(t));
        var suche = el("a", "", "Suchen");
        suche.href = "/search?q=" + encodeURIComponent(t.replace(/\s+/g, " ").slice(0, 300));
        blase.appendChild(suche);
        if (uebersetzen) {
          var ueb = el("button", "", "Übersetzen");
          ueb.type = "button";
          ueb.addEventListener("click", function () { stelleUebersetzen(t); });
          blase.appendChild(ueb);
        }
      } else blase.appendChild(el("span", "", "Hier ist kein lesbarer Text"));
      blaseSetzen();
    }
    function kopierKnopf(t) {
      var kopie = el("button", "", "Kopieren");
      kopie.type = "button";
      kopie.addEventListener("click", function () {
        function fertig(ok) { kopie.textContent = ok ? "Kopiert" : "Jetzt " + (MAC ? "⌘C" : "Strg+C"); }
        if (navigator.clipboard) navigator.clipboard.writeText(t).then(function () { fertig(true); }, function () { fertig(false); });
        else fertig(document.execCommand("copy"));
      });
      return kopie;
    }
    function stelleUebersetzen(t) {
      var stand = el("p", "", "Übersetzer wird geladen …"), lauf = blase.lauf = {};
      blase.textContent = "";
      blase.className = "gb-blase gb-blase-text";
      blase.appendChild(stand);
      blaseSetzen();
      function gilt() { return blase.lauf === lauf && stand.isConnected; }
      uebersetzen(t, function (m) { if (gilt()) { stand.textContent = m; blaseSetzen(); } }).then(function (u) {
        if (!gilt()) return;
        stand.textContent = u;
        blase.appendChild(kopierKnopf(u));
        blaseSetzen();
      }, function (e) { if (gilt()) { stand.textContent = e.message; blaseSetzen(); } });
    }
    function blaseSetzen() {
      var a = flaeche.getBoundingClientRect(), r = rahmen.hidden ? getSelection().getRangeAt(0).getBoundingClientRect() : rahmen.getBoundingClientRect();
      var b = blase.offsetWidth, h = blase.offsetHeight, oben = r.top - a.top - h - 10;
      if (oben + a.top < 4) oben = Math.max(6, Math.min(r.bottom - a.top + 10, a.height - h - 6));
      blase.style.left = Math.max(0, Math.min(a.width - b, (r.left + r.right) / 2 - a.left - b / 2)) + "px";
      blase.style.top = oben + "px";
    }
    blase.addEventListener("pointerdown", function (ev) { ev.preventDefault(); });
    blase.addEventListener("mousedown", function (ev) { ev.preventDefault(); });      /* Auswahl behalten */

    huelle.addEventListener("copy", function (ev) {
      var t = markiert();
      if (!t) return;
      ev.clipboardData.setData("text/plain", t);
      ev.preventDefault();
    });
    huelle.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") leeren();
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "a") { ev.preventDefault(); alleWaehlen(); }
    });
    /* Klick irgendwo anders loest die Auswahl auf: dann auch Rahmen und Menue. */
    document.addEventListener("pointerdown", function (ev) {
      if (!huelle.isConnected) return;
      if (!huelle.contains(ev.target) && ev.button === 0 && !(ev.target.closest && ev.target.closest(".gb-stellen"))) leeren();
    });

    /* Finger: per Knopf umschalten, dann zieht der Finger einen Rahmen. */
    huelle.stellen = function (an) {
      stellen = an;
      flaeche.classList.toggle("gb-stellen-an", an);
      if (!an) leeren();
    };
    return huelle;
  }

  window.glappaText = { lesen: lesen, buehne: buehne, alles: alles, zeile: zeile, reihen: reihen, SCHRIFT: SCHRIFT };
})();
