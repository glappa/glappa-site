/* glappa-ueb.js — Uebersetzen fuer die Bildersuche.
 *
 * Wird geladen, sobald Text gelesen ist: fuer die Sprache darin. Die grossen
 * Modelle kommen erst, wenn jemand "Uebersetzen" drueckt.
 *   glappaUeb.sprachen()                       -> Promise auf { von, nach }: [Kuerzel, Name]
 *   glappaUeb.erkennen(text)                   -> Promise auf die Kuerzel, die haeufigste Sprache zuerst
 *   glappaUeb.schrift(kuerzel)                 -> Name des Lesenetzes in glappa-text.js
 *   glappaUeb.stelle(text, von, bekannt, nach, melden) -> Promise auf die Uebersetzung
 *   glappaUeb.bild(src, text, von, nach, melden)
 *        -> Promise auf { von, nach, gleich, fehlt, text }; text passt in
 *           glappaText.buehne und liegt dort, wo im Bild das Original steht.
 *
 * Jeder Absatz hat seine eigene Sprache. von: "" = erkennen, sonst gilt das
 * Kuerzel fuer alles in dieser Schrift. bekannt: die Sprachen im ganzen Bild.
 *
 * Gerechnet wird in glappa-ueb-worker.js, alles auf dem Geraet. Die Modelle
 * (je Richtung rund 25 MB, einmalig) kommen von Mozilla ueber /glappa-ueb/.
 */
(function () {
  "use strict";
  if (window.glappaUeb) return;

  var arbeiter = null, nr = 0, offen = {}, ruhe = 0, PANNE = "Der Übersetzer konnte nicht geladen werden.";
  function absagen(text) {
    Object.keys(offen).forEach(function (k) { offen[k].fehler(new Error(text)); });
    offen = {};
    if (arbeiter) arbeiter.terminate();
    arbeiter = null;
  }
  function starten() {
    arbeiter = new Worker("/glappa-ueb-worker.js");
    arbeiter.onerror = function () { absagen(PANNE); };
    arbeiter.onmessage = function (ev) {
      var d = ev.data, o = offen[d.nr];
      if (!o) return;
      if (d.stand) { if (o.melden) o.melden(d.stand); return; }
      if (d.kaputt && !o.nochmal) { o.nochmal = true; neustart(); return; }
      delete offen[d.nr];
      if (d.fehler) {
        console.warn("Übersetzer:", d.fehler);
        o.fehler(new Error(/^Diese Sprachen/.test(d.fehler) ? d.fehler : PANNE));
      } else o.ok(d.wert);
      if (d.kaputt) neustart();
      /* Die Modelle belegen einige hundert MB: nach zwei Minuten freigeben. */
      clearTimeout(ruhe);
      ruhe = setTimeout(function () { if (!Object.keys(offen).length) absagen(""); }, 120000);
    };
  }
  /* Der Uebersetzer ist abgestuerzt: frisch starten und alles Offene noch einmal
   * hineingeben. Die Modelle liegen dann schon im Speicher des Browsers. */
  function neustart() {
    arbeiter.terminate();
    starten();
    Object.keys(offen).forEach(function (k) { arbeiter.postMessage(offen[k].auftrag); });
  }
  function tu(auftrag, melden) {
    if (!arbeiter) starten();
    return new Promise(function (ok, fehler) {
      auftrag.nr = ++nr;
      offen[nr] = { ok: ok, fehler: fehler, melden: melden, auftrag: auftrag };
      arbeiter.postMessage(auftrag);
    });
  }

  var namen = null;
  function name(code) {
    if (code === "hbs") return "Kroatisch, Serbisch, Bosnisch";
    try { namen = namen || new Intl.DisplayNames(["de"], { type: "language" }); return namen.of(code.replace("_", "-")); } catch (e) { return code; }
  }
  /* Welches Lesenetz gehoert zur Sprache? "" = die Schrift kann keins lesen. */
  var LESER = { Latn: "latein", Grek: "griechisch", Cyrl: "kyrillisch", Hans: "ostasiatisch", Hant: "ostasiatisch", Jpan: "ostasiatisch", Kore: "koreanisch", Arab: "arabisch", Thai: "thai", Deva: "indisch" };
  function schrift(code) {
    if (code === "hbs") return "latein";
    if (code === "vi") return "vietnamesisch";
    try { return LESER[new Intl.Locale(code.replace("_", "-")).maximize().script] || ""; } catch (e) { return "latein"; }
  }
  function erkennen(text) { return tu({ art: "sprache", texte: absatzTexte(absaetze(text)) }); }
  function sprachen() {
    return tu({ art: "liste" }).then(function (paare) {
      function sammeln(re) {
        var l = [["en", name("en")]];
        paare.forEach(function (p) { var m = re.exec(p); if (m && !/^(nn|no)$/.test(m[1])) l.push([m[1], name(m[1])]); });
        return l.sort(function (a, b) { return a[1].localeCompare(b[1], "de"); });
      }
      return { von: sammeln(/^(\w+)-en$/).filter(function (p) { return schrift(p[0]); }), nach: sammeln(/^en-(\w+)$/) };
    });
  }

  function stelle(text, von, bekannt, nach, melden) {
    /* Mit Tabulator ist es eine Tabelle: jedes Feld fuer sich. */
    var trenner = /\t/.test(text) ? /([\t\n])/ : null;
    var teile = trenner ? text.split(trenner) : [text.replace(/(\p{Ll})-\n(?=\p{Ll})/gu, "$1").replace(/\n/g, " ")];
    return tu({ art: "uebersetzen", texte: teile, von: von, bekannt: bekannt, nach: nach }, melden).then(function (r) { return r.texte.join(""); });
  }

  /* ── Zeilen zu Absaetzen ─────────────────────────────────────────── */
  var OHNE_LUECKE = /[\u3040-\u30ff\u3400-\u9fff\u0e00-\u0e7f]/;
  function kleben(a, b) {
    if (/\p{Ll}-$/u.test(a) && /^\p{Ll}/u.test(b)) return a.slice(0, -1) + b;
    return a + (OHNE_LUECKE.test(a.slice(-1)) && OHNE_LUECKE.test(b.charAt(0)) ? "" : " ") + b;
  }
  /* Welche Schrift? -1 = nur Zahlen und Zeichen, das passt zu allem. Pinyin
   * (chinesisch in lateinischen Buchstaben) steht oft zwischen englischen Zeilen. */
  var ARTEN = [/[\u3040-\u30ff\u3400-\u9fff]/, /[\uac00-\ud7af]/, /[\u0400-\u052f]/, /[\u0370-\u03ff\u1f00-\u1fff]/, /[\u0590-\u05ff]/, /[\u0600-\u06ff]/, /[\u0e00-\u0e7f]/, /[\u0900-\u097f]/, /[ǎǐǒǔǚ]/i, /\p{L}/u];
  function art(t) { return ARTEN.findIndex(function (re) { return re.test(t); }); }
  function zweierlei(a, b) {
    a = art(a);
    b = art(b);
    return a >= 0 && b >= 0 && a !== b;
  }
  function absaetze(text) {
    var rand = {}, aus = [];
    var ganz = text.stuecke.map(window.glappaText.zeile).join(" "), deutsch = /\b(und|nicht|für|ist|das)\b/i.test(ganz);
    /* Ein Block hat einen Winkel, den seiner laengsten Zeile: kurze Woerter
     * messen sich ungenau. Bis 2 Grad gilt als gerade. */
    var lang = {};
    text.stuecke.forEach(function (s) { if (!lang[s.block] || s.b > lang[s.block].b) lang[s.block] = s; });
    var teile = text.stuecke.map(function (s) {
      var w = lang[s.block].w;
      if (Math.abs(w) < 0.035 || (lang[s.block].b < 4 * s.h && Math.abs(w) < 0.09)) w = 0;
      var c = Math.cos(w), i = Math.sin(w), u = s.x * c + s.y * i;
      var p = { s: s, w: w, t: window.glappaText.zeile(s), a: u - s.b / 2, e: u + s.b / 2, v: s.y * c - s.x * i, h: s.h };
      p.rand = s.block + "/" + art(p.t);        /* chinesische Zeilen sind neben englischen nicht "zu kurz" */
      rand[p.rand] = Math.max(rand[p.rand] === undefined ? -9 : rand[p.rand], p.e);
      return p;
    });
    teile.forEach(function (p) {
      var weit = 2;
      for (var i = aus.length - 1; i >= 0; i--) {
        var ab = aus[i], z = ab.zeilen[ab.zeilen.length - 1], h = Math.min(z.h, p.h);
        if (ab.block !== p.s.block) continue;
        if (zweierlei(z.t, p.t)) {       /* zweisprachige Schilder: jede Sprache fuer sich */
          if (p.v - z.v > 0.5 * h && p.a < z.e && p.e > z.a) weit = 1.5;        /* steht dazwischen */
          continue;
        }
        var luecke = p.s.links ? z.a - p.e : p.a - z.e;
        if (Math.abs(p.v - z.v) < 0.4 * h && luecke > -0.6 * h && luecke < (p.s.links ? 0.9 : 0.35) * h) {     /* dieselbe Zeile */
          z.t = kleben(z.t, p.t);
          z.a = Math.min(z.a, p.a);
          z.e = Math.max(z.e, p.e);
          ab.stuecke.push(p);
          return;
        }
        if (p.v > z.v && p.a < z.e && p.e > z.a) {
          if (p.v - z.v > weit * h || Math.max(z.h, p.h) > (/^\p{Lu}/u.test(p.t) && /\p{Ll}/u.test(z.t + p.t) ? 1.4 : 1.7) * h || !geht(z, p, rand[ab.stuecke[0].rand], deutsch)) break;       /* nicht ueber eine Zeile hinweg */
          ab.zeilen.push({ t: p.t, a: p.a, e: p.e, v: p.v, h: p.h });
          ab.stuecke.push(p);
          return;
        }
      }
      aus.push({ block: p.s.block, w: p.w, stuecke: [p], zeilen: [{ t: p.t, a: p.a, e: p.e, v: p.v, h: p.h }] });
    });
    return aus;
  }
  /* Geht der Satz in der naechsten Zeile weiter? Klein geschrieben: ja. Gross:
   * nein, ausser im Deutschen und auf SCHILDERN, wo das nichts sagt. Dort und
   * in Schriften ohne Grossbuchstaben zaehlt, ob die Zeile wirklich voll war. */
  var WARNWORT = /^[\s!⚠]*(caution|warning|danger|attention|notice|achtung|vorsicht|warnung|gefahr|hinweis|atenci[oó]n|aviso|peligro|cuidado|attenzione|avviso|pericolo|aten[cç][aã]o|perigo|let op|gevaar|uwaga|pozor|d[iİ]kkat|внимание|осторожно|опасно|увага|обережно|προσοχ[ηή]|κ[ιί]νδυνος|تحذير|انتبه|إنتبه|خطر|危险|危險|警告|注意|当心|위험|경고|주의|do not enter|no entry|keep out|no trespassing|注意安全|小心地滑|小心路滑|小心碰头|当心触电|当心坠落|禁止吸烟|禁止入内|禁止入內|禁止停车|禁止通行|请勿吸烟|请勿入内)[\s!:.]*$/i;
  var NEUER_SATZ = /^((do not|please|prohibido|vietato|interdit|défense)(?!\p{L})|ممنوع|禁止|请勿|請勿|小心)/iu;
  function geht(z, p, rand, deutsch) {
    if (/[.!?:。！？।]["”“»)]?$|(ください|下さい|です|ます|ません|でした|ました|禁止)$/.test(z.t) || /^([•▪●*–-]\s|\d+[.)]\s)/.test(p.t)) return false;
    if (/^\S*[\d_-]\S*$/.test(p.t) && !(/ /.test(z.t) && /^\p{L}+-\p{Ll}+[.,!?]?$/u.test(p.t))) return false;            /* Datei, Etikett, Zahl: steht fuer sich */
    if ((WARNWORT.test(z.t) && !/^(au|aux|à|al|alla|con|com|of|to|voor|in|on|or|and|the|this|when|without|unless|except|beyond)(?!\p{L})/iu.test(p.t)) || WARNWORT.test(p.t) || NEUER_SATZ.test(p.t)) return false;
    if (/^\p{Ll}|^I\b/u.test(p.t) || /[,，、]$|[者品人]以外$|[\u3040-\u30ff\u3400-\u9fff][のをはがにへ的]$/.test(z.t)) return true;       /* so hoert im Japanischen und Chinesischen kein Satz auf */
    if (nurHan(z.t, p.t) && !/^[\u3041-\u3096]/.test(p.t) || nurHan(p.t, z.t)) return false;       /* Japanisch, darunter dasselbe auf Chinesisch */
    if (/\p{Ll}$/u.test(z.t) && z.t.split(" ").length > 2 && /^\S+( \S+)?[.!?]$/.test(p.t)) return true;       /* "I don't speak" + "Mandarin." */
    var schild = !/\p{Ll}/u.test(z.t + p.t), ohne = !/\p{Lu}|\p{Ll}/u.test(z.t + p.t);
    if (!ohne && !schild && !deutsch) return false;
    if (schild && !ohne && mittig(z, p)) return true;
    if (ohne && mittig(z, p) && !/ /.test(p.t) && p.e - p.a < 0.55 * (z.e - z.a) && z.e - z.a > 3 * p.h) return true;       /* das letzte Wort eines Satzes */
    if (ohne && z.e - z.a < 6 * p.h) return false;
    var wort = OHNE_LUECKE.test(p.t) ? p.h : (p.e - p.a) * p.t.split(" ")[0].length / p.t.length;
    return rand - z.e < Math.min(wort + 0.5 * p.h, 0.25 * (rand - z.a));
  }
  function nurHan(a, b) { return !/[\u3041-\u30fa]/.test(a) && (a.match(/[\u3400-\u9fff]/g) || []).length > 3 && /[\u3041-\u30fa]/.test(b); }
  function mittig(z, p) {
    return Math.abs(z.a + z.e - p.a - p.e) / 2 < 0.4 * p.h && Math.abs(z.a - p.a) > 0.4 * p.h;
  }

  /* ── Farben aus dem Bild ─────────────────────────────────────────── */
  function pixel(src) {
    return new Promise(function (ok, fehler) {
      var img = new Image();
      img.onload = function () {
        var f = Math.min(1, 1400 / Math.max(img.naturalWidth, img.naturalHeight)), c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(img.naturalWidth * f));
        c.height = Math.max(1, Math.round(img.naturalHeight * f));
        var g = c.getContext("2d", { willReadFrequently: true });
        g.fillStyle = "#fff";
        g.fillRect(0, 0, c.width, c.height);
        g.drawImage(img, 0, 0, c.width, c.height);
        ok(g.getImageData(0, 0, c.width, c.height));
      };
      img.onerror = function () { fehler(new Error("Das Bild lässt sich nicht öffnen.")); };
      img.src = src;
    });
  }
  function hell(f) {
    var l = f.map(function (x) { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); });
    return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2];
  }
  function kontrast(a, b) { a = hell(a); b = hell(b); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); }
  function farben(d, stuecke) {
    var saum = [], innen = [];
    function lies(s, u, v, ziel) {
      var c = Math.cos(s.w), i = Math.sin(s.w), x = Math.round((s.x + u * c - v * i) * d.width), y = Math.round((s.y + u * i + v * c) * d.width);
      if (x < 0 || y < 0 || x >= d.width || y >= d.height) return;
      var n = (y * d.width + x) * 4;
      ziel.push([d.data[n], d.data[n + 1], d.data[n + 2]]);
    }
    stuecke.forEach(function (p) {
      var s = p.s, schritt = Math.max(1 / d.width, s.b / 160), hoch = Math.max(1 / d.width, s.h / 24);
      for (var u = -s.b / 2; u <= s.b / 2; u += schritt) {
        lies(s, u, -s.h * 0.47, saum);
        lies(s, u, s.h * 0.47, saum);
        for (var v = -s.h * 0.35; v <= s.h * 0.35; v += hoch) lies(s, u, v, innen);
      }
    });
    if (!saum.length || !innen.length) return { grund: "#fff", farbe: "#111" };
    var grund = [0, 1, 2].map(function (k) { return saum.map(function (f) { return f[k]; }).sort(function (a, b) { return a - b; })[saum.length >> 1]; });
    function weg(f) { return Math.abs(f[0] - grund[0]) + Math.abs(f[1] - grund[1]) + Math.abs(f[2] - grund[2]); }
    innen.sort(function (a, b) { return weg(b) - weg(a); });
    var tinte = innen.slice(0, Math.max(1, innen.length * 0.08 | 0));
    var farbe = [0, 1, 2].map(function (k) { return Math.round(tinte.reduce(function (s, f) { return s + f[k]; }, 0) / tinte.length); });
    if (kontrast(grund, farbe) < 3.5) farbe = kontrast(grund, [17, 17, 17]) > kontrast(grund, [255, 255, 255]) ? [17, 17, 17] : [255, 255, 255];
    return { grund: "rgb(" + grund + ")", farbe: "rgb(" + farbe + ")" };
  }

  /* ── Uebersetzung an die Stelle des Originals setzen ─────────────── */
  var messer = document.createElement("canvas").getContext("2d");
  function breite(t) { return messer.measureText(t).width / 100 * 0.8; }      /* bei Zeilenhoehe 1, Schrift ist 0,8 davon */

  function woerter(t, nach) {
    if (!OHNE_LUECKE.test(t)) return { l: t.split(/\s+/), eng: false };
    if (!window.Intl || !Intl.Segmenter) return { l: Array.from(t), eng: true };
    var l = [];
    Array.from(new Intl.Segmenter(nach.replace("_", "-"), { granularity: "word" }).segment(t)).forEach(function (x) {
      if (l.length && /^[\p{P}\s]+$/u.test(x.segment)) l[l.length - 1] += x.segment; else l.push(x.segment);
    });
    return { l: l, eng: true };
  }
  function umbrechen(l, luecke, platz) {
    var zeilen = [], z = null;
    l.forEach(function (w) {
      var b = breite(w);
      if (!z || z.b + luecke + b > platz) zeilen.push(z = { l: [], b: -luecke });
      z.l.push([w, z.b + luecke, z.b + luecke + b]);
      z.b += luecke + b;
    });
    return zeilen;
  }
  /* Groesste Schrift, mit der der Text in b x h passt */
  function einpassen(l, luecke, b, h, hoechstens) {
    for (var g = hoechstens; ; g *= 0.95) {
      var z = umbrechen(l, luecke, b / g);
      if (g < hoechstens * 0.3 || (z.length * g <= h * 1.02 && z.every(function (x) { return x.b * g <= b; }))) return { g: g, zeilen: z };
    }
  }

  function setzen(text, uebersetzt, liste, d, nach) {
    messer.font = "100px " + window.glappaText.SCHRIFT;
    var hoch = 1 / text.ratio, stuecke = [], decken = [], rtl = /^(ar|fa|he|ur|ug)$/.test(nach);
    liste.forEach(function (ab, nr) {
      if (uebersetzt[nr] === ab.t) { ab.stuecke.forEach(function (p) { stuecke.push(Object.assign({}, p.s, { farbe: "transparent" })); }); return; }
      var z = ab.zeilen, c = Math.cos(ab.w), i = Math.sin(ab.w), w = woerter(uebersetzt[nr], nach), luecke = w.eng ? 0 : breite(" ");
      var a = Math.min.apply(0, z.map(function (x) { return x.a; })), e = Math.max.apply(0, z.map(function (x) { return x.e; }));
      var o = Math.min.apply(0, z.map(function (x) { return x.v - x.h / 2; })), u = Math.max.apply(0, z.map(function (x) { return x.v + x.h / 2; }));
      var h = z.map(function (x) { return x.h; }).sort()[z.length >> 1], mitte = z.length > 1 && z.slice(1).every(function (x, n) { return mittig(z[n], x) || Math.abs(z[n].a - x.a) < 0.4 * h && Math.abs(z[n].e - x.e) < 0.4 * h; });
      function frei(a2, e2) {
        var ecken = [[a2, o], [e2, o], [a2, u], [e2, u]].map(function (p) { return [p[0] * c - p[1] * i, p[0] * i + p[1] * c]; });
        if (ecken.some(function (p) { return p[0] < 0 || p[0] > 1 || p[1] < 0 || p[1] > hoch; })) return false;
        return text.stuecke.every(function (s) {
          if (ab.stuecke.some(function (p) { return p.s === s; })) return true;
          var su = s.x * c + s.y * i, sv = s.y * c - s.x * i, q = 0.4 * s.h;
          return su + s.b / 2 < a2 || su - s.b / 2 - q > e2 || sv + q < o || sv - q > u;
        });
      }
      /* Deutsch ist meist laenger: erst Platz daneben nutzen, dann kleiner schreiben. */
      var best = null, B = e - a;
      [1, 1.2, 1.45, 1.8, 2.3, 3].some(function (f) {
        var mehr = B * (f - 1), a2 = mitte ? a - mehr / 2 : rtl ? a - mehr : a, e2 = mitte ? e + mehr / 2 : rtl ? e : e + mehr;
        if (f > 1 && !frei(a2, e2)) return true;
        var p = einpassen(w.l, luecke, e2 - a2, u - o, h);
        if (!best || p.g > best.p.g * 1.05) best = { p: p, a: a2, e: e2 };
        return best.p.g > 0.92 * h;
      });
      var g = best.p.g, zeilen = best.p.zeilen, f = farben(d, ab.stuecke), oben = (o + u) / 2 - zeilen.length * g / 2;
      function lage(uu, vv, b, hh) { return { x: uu * c - vv * i, y: uu * i + vv * c, b: b, h: hh, w: ab.w }; }
      ab.stuecke.forEach(function (p) { decken.push(Object.assign({}, lage((p.a + p.e) / 2, p.v, p.e - p.a, p.h), { grund: f.grund })); });
      var breit = Math.max.apply(0, zeilen.map(function (x) { return x.b * g; }));
      var links = mitte ? (best.a + best.e) / 2 - breit / 2 : rtl ? best.e - breit : best.a;
      decken.push(Object.assign(lage(links + breit / 2, (o + u) / 2, breit + 0.25 * g, Math.max(u - o, zeilen.length * g)), { grund: f.grund }));
      zeilen.forEach(function (x, n) {
        var b = x.b * g, l = mitte ? (best.a + best.e) / 2 - b / 2 : rtl ? best.e - b : best.a;
        var s = lage(l + b / 2, oben + (n + 0.5) * g, b, g);
        s.worte = x.l.map(function (y, k) {
          var bis = x.l[k + 1] ? x.l[k + 1][1] : y[2];          /* samt Leerzeichen dahinter */
          return rtl ? [y[0], 0, 1 - bis / x.b, 1 - y[1] / x.b] : [y[0], 0, y[1] / x.b, bis / x.b];
        });
        s.eng = w.eng;
        s.absatz = nr;            /* beim Kopieren wieder ein Satz */
        s.farbe = f.farbe;
        stuecke.push(s);
      });
    });
    window.glappaText.reihen(stuecke);
    return { v: 2, ratio: text.ratio, stuecke: stuecke, decken: decken };
  }

  function absatzTexte(liste) {
    return liste.map(function (ab) { return ab.t = ab.zeilen.map(function (z) { return z.t; }).reduce(kleben); });
  }
  function bild(src, text, von, nach, melden) {
    var liste = absaetze(text), texte = absatzTexte(liste);
    return Promise.all([pixel(src), tu({ art: "uebersetzen", texte: texte, von: von, nach: nach }, melden)]).then(function (r) {
      var fertig = { von: r[1].von, nach: nach, fehlt: r[1].fehlt, gleich: r[1].texte.every(function (t, i) { return t === texte[i]; }) };
      fertig.text = setzen(text, r[1].texte, liste, r[0], nach);
      /* Zum Kopieren in der Reihenfolge des Bildes, was nebeneinander steht mit Tabulator */
      var zeilen = [], vor = null;
      liste.map(function (ab, i) { return { t: r[1].texte[i], reihe: ab.stuecke[0].s.reihe, x: ab.stuecke[0].s.x }; })
        .sort(function (p, q) { return p.reihe - q.reihe || p.x - q.x; })
        .forEach(function (p) { if (vor && vor.reihe === p.reihe) zeilen[zeilen.length - 1] += "\t" + p.t; else zeilen.push(p.t); vor = p; });
      fertig.text.absaetze = zeilen;
      return fertig;
    });
  }

  window.glappaUeb = { sprachen: sprachen, erkennen: erkennen, schrift: schrift, stelle: stelle, bild: bild, name: name };
})();
