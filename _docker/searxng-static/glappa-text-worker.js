/* glappa-text-worker.js — Rechenarbeit fuer glappa-text.js (Modul-Worker).
 *
 * PP-OCRv5 in zwei Schritten: "finden" liefert die Kaesten der Textzeilen
 * (auch schraeg), "lesen" entziffert einen Kasten nach dem anderen. Die
 * Netze laufen mit ONNX Runtime als WebAssembly, das Bild bleibt hier.
 */
import * as ort from "/glappa-ocr/ppocr5-1/ort.js";

const ORT = "/glappa-ocr/ppocr5-1/";
ort.env.wasm.numThreads = 1;            /* mehr braeuchte Isolations-Header; dafuer mehrere Worker */
ort.env.wasm.wasmPaths = { wasm: new URL(ORT + "ort.wasm", location.origin).href };

const SCHWELLE = 0.3, KASTEN = 0.6, WEITEN = 1.5;         /* Vorgaben des Modells */
const MITTEL = [0.485, 0.456, 0.406], STREU = [0.229, 0.224, 0.225];

async function holen(name) {
  const r = await fetch(name[0] === "/" ? name : ORT + name);
  if (!r.ok) throw new Error(name + " fehlt");
  return r;
}
async function netz(name) {
  return ort.InferenceSession.create(new Uint8Array(await (await holen(name)).arrayBuffer()), { logSeverityLevel: 3 });
}
/* PP-OCR kennt die vietnamesischen Buchstaben nicht, dafuer gibt es ein Netz von
 * EasyOCR: 64 Punkte hoch, nur Graustufen, Werte noch ohne Softmax. */
const VIET = "-vietnamesisch";
/* Je Schrift ein eigenes Lesenetz: "" ist das lateinische, sonst "-thai" usw. */
const einmal = {};
const finder = () => einmal.finder ||= netz("finden.onnx");
const datei = (art, schrift, endung) => schrift === VIET ? "/glappa-ocr/easyocr-1/" + art + endung : art + schrift + endung;
const leser = (schrift) => einmal["l" + schrift] ||= netz(datei("lesen", schrift, ".onnx"));
const zeichensatz = (schrift) => einmal["z" + schrift] ||= holen(datei("zeichen", schrift, ".json")).then((r) => r.json());

/* Zielflaeche zb x zh fuellen: Zielpunkt (x, y) liegt im Bild bei
 * p + x * u + y * v. Bei Verkleinerung mitteln n x n Punkte. */
function abtasten(bild, zb, zh, p, u, v, setze) {
  const q = bild.data, qb = bild.width, qh = bild.height;
  const n = Math.max(1, Math.min(4, Math.round(Math.max(Math.hypot(u[0], u[1]), Math.hypot(v[0], v[1])))));
  for (let y = 0; y < zh; y++) {
    for (let x = 0; x < zb; x++) {
      let r = 0, g = 0, b = 0;
      for (let j = 0; j < n; j++) {
        for (let i = 0; i < n; i++) {
          const X = x + (i + 0.5) / n, Y = y + (j + 0.5) / n;
          const fx = Math.max(0, Math.min(qb - 1, p[0] + X * u[0] + Y * v[0] - 0.5));
          const fy = Math.max(0, Math.min(qh - 1, p[1] + X * u[1] + Y * v[1] - 0.5));
          const x0 = fx | 0, y0 = fy | 0, tx = fx - x0, ty = fy - y0;
          const a = (y0 * qb + x0) * 4, c = x0 < qb - 1 ? a + 4 : a, d = y0 < qh - 1 ? a + qb * 4 : a, e = d + c - a;
          const wa = (1 - tx) * (1 - ty), wc = tx * (1 - ty), wd = (1 - tx) * ty, we = tx * ty;
          r += q[a] * wa + q[c] * wc + q[d] * wd + q[e] * we;
          g += q[a + 1] * wa + q[c + 1] * wc + q[d + 1] * wd + q[e + 1] * we;
          b += q[a + 2] * wa + q[c + 2] * wc + q[d + 2] * wd + q[e + 2] * we;
        }
      }
      setze(y * zb + x, r / n / n, g / n / n, b / n / n);
    }
  }
}

function huelle(p) {
  p.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const halb = (l) => {
    const h = [];
    for (const q of l) {
      while (h.length > 1) {
        const a = h[h.length - 2], b = h[h.length - 1];
        if ((b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0]) > 0) break;
        h.pop();
      }
      h.push(q);
    }
    h.pop();
    return h;
  };
  return halb(p).concat(halb(p.slice().reverse()));
}
/* Kleinstes Rechteck um die Punkte: Mitte, Breite, Hoehe, Winkel (hoechstens 45 Grad). */
function rechteck(punkte) {
  const h = huelle(punkte);
  let best = null;
  h.forEach((a, i) => {
    const b = h[(i + 1) % h.length];
    let w = Math.atan2(b[1] - a[1], b[0] - a[0]);
    while (w > Math.PI / 4) w -= Math.PI / 2;
    while (w <= -Math.PI / 4) w += Math.PI / 2;
    const c = Math.cos(w), s = Math.sin(w);
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    for (const p of h) {
      const x = p[0] * c + p[1] * s, y = p[1] * c - p[0] * s;
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    const f = (x1 - x0) * (y1 - y0);
    if (best && f >= best.f - 1e-6) return;
    const mx = (x0 + x1) / 2, my = (y0 + y1) / 2;
    best = { f, w, b: x1 - x0, h: y1 - y0, mx: mx * c - my * s, my: mx * s + my * c };
  });
  return best;
}

async function finden(bild, faktor, nochmal) {
  const s = await finder();
  const b = Math.max(32, Math.round(bild.width * faktor / 32) * 32), h = Math.max(32, Math.round(bild.height * faktor / 32) * 32);
  const n = b * h, d = new Float32Array(3 * n), sx = bild.width / b, sy = bild.height / h;
  abtasten(bild, b, h, [0, 0], [sx, 0], [0, sy], (i, r, g, bl) => {
    d[i] = (bl / 255 - MITTEL[0]) / STREU[0];
    d[n + i] = (g / 255 - MITTEL[1]) / STREU[1];
    d[2 * n + i] = (r / 255 - MITTEL[2]) / STREU[2];
  });
  const k = (await s.run({ [s.inputNames[0]]: new ort.Tensor("float32", d, [1, 3, h, b]) }))[s.outputNames[0]].data;
  const gesehen = new Uint8Array(n), stapel = new Int32Array(n), kaesten = [];
  for (let i = 0; i < n; i++) {
    if (gesehen[i] || k[i] < SCHWELLE) continue;
    let t = 0, summe = 0, zahl = 0;
    const rand = [];
    stapel[t++] = i;
    gesehen[i] = 1;
    while (t) {
      const p = stapel[--t], x = p % b, y = p / b | 0;
      let innen = true;
      summe += k[p];
      zahl++;
      for (let dy = -1; dy < 2; dy++) {
        for (let dx = -1; dx < 2; dx++) {
          const nx = x + dx, ny = y + dy, q = ny * b + nx;
          if (nx < 0 || ny < 0 || nx >= b || ny >= h || k[q] < SCHWELLE) { innen = false; continue; }
          if (!gesehen[q]) { gesehen[q] = 1; stapel[t++] = q; }
        }
      }
      if (!innen) rand.push([x, y], [x + 1, y], [x, y + 1], [x + 1, y + 1]);
    }
    if (zahl < 12) continue;
    const r = rechteck(rand);
    if (Math.min(r.b, r.h) < 3) continue;
    const zu = r.b * r.h * WEITEN / (2 * (r.b + r.h));       /* das Modell findet nur den Kern der Zeile */
    const kasten = { mx: r.mx * sx, my: r.my * sy, w: r.w, b: (r.b + 2 * zu) * sx, h: (r.h + 2 * zu) * sy };
    /* Ein Kasten, der grossteils leer ist, sind mehrere verschmolzene
     * Zeilen (schraeges Schild): gerade drehen und dort nochmal suchen. */
    if (nochmal && zahl < 0.7 * r.b * r.h && Math.min(r.b, r.h) > 40) {
      const innen = await gerade(bild, kasten);
      if (innen.length) { kaesten.push(...innen); continue; }
    }
    kasten.p = summe / zahl;
    if (kasten.p >= KASTEN) kaesten.push(kasten);
  }
  return nochmal ? verbinden(einmalig(kaesten)) : kaesten;
}
/* Aus benachbarten Flecken kommt dieselbe Zeile mehrfach: die laengste gilt. */
function einmalig(kaesten) {
  const aus = [];
  for (const k of kaesten.sort((a, b) => b.b * b.h - a.b * a.h)) {
    const c = Math.cos(k.w), s = Math.sin(k.w);
    const doppelt = aus.some((a) => {
      const dx = a.mx - k.mx, dy = a.my - k.my, laengs = Math.abs(dx * c + dy * s), quer = Math.abs(dy * c - dx * s);
      if (k.h < 0.4 * a.h && quer < 0.55 * a.h && laengs < a.b / 2) return true;       /* Punkt oder Zeichen der Zeile selbst */
      return quer < 0.45 * Math.max(a.h, k.h) && laengs < a.b / 2 && k.h < 1.6 * a.h;
    });
    if (!doppelt) aus.push(k);
  }
  return aus;
}
/* Manche Zeilen kommen Wort fuer Wort. Liegt nur ein Wortabstand dazwischen, ist
 * es eine Zeile: am Stueck liest das Netz kurze Woerter viel sicherer. */
function verbinden(kaesten) {
  const aus = kaesten.slice();
  for (let i = 0; i < aus.length; i++) {
    for (let j = 0; j < aus.length; j++) {
      const a = aus[i], b = aus[j];
      if (i === j || Math.abs(a.w - b.w) > 0.12 || a.b < b.b) continue;
      const c = Math.cos(a.w), s = Math.sin(a.w), dx = b.mx - a.mx, dy = b.my - a.my, u = dx * c + dy * s, v = dy * c - dx * s;
      const luecke = Math.abs(u) - (a.b + b.b) / 2, hoch = Math.max(a.h, b.h);
      if (Math.abs(v) > 0.3 * hoch || Math.min(a.h, b.h) < 0.6 * hoch || luecke > 0.3 * hoch || luecke < -0.7 * hoch) continue;
      const u0 = Math.min(-a.b / 2, u - b.b / 2), u1 = Math.max(a.b / 2, u + b.b / 2), v0 = Math.min(-a.h / 2, v - b.h / 2), v1 = Math.max(a.h / 2, v + b.h / 2);
      const mu = (u0 + u1) / 2, mv = (v0 + v1) / 2;
      aus[i] = { mx: a.mx + mu * c - mv * s, my: a.my + mu * s + mv * c, w: a.w, b: u1 - u0, h: v1 - v0, p: Math.max(a.p, b.p) };
      aus.splice(j, 1);
      i = -1;                                                /* die neue Zeile kann weitere Nachbarn haben */
      break;
    }
  }
  return aus;
}
async function gerade(bild, k) {
  const f = 800 / Math.max(k.b, k.h), b = Math.round(k.b * f), h = Math.round(k.h * f), c = Math.cos(k.w), s = Math.sin(k.w);
  const teil = { width: b, height: h, data: new Uint8ClampedArray(b * h * 4) };
  const ecke = [k.mx - k.b / 2 * c + k.h / 2 * s, k.my - k.b / 2 * s - k.h / 2 * c];
  abtasten(bild, b, h, ecke, [c / f, s / f], [-s / f, c / f], (i, r, g, bl) => {
    teil.data[i * 4] = r;
    teil.data[i * 4 + 1] = g;
    teil.data[i * 4 + 2] = bl;
  });
  return (await finden(teil, 1, false)).map((q) => ({
    mx: ecke[0] + (q.mx * c - q.my * s) / f, my: ecke[1] + (q.mx * s + q.my * c) / f, w: k.w + q.w, b: q.b / f, h: q.h / f, p: q.p
  }));
}

/* Eine Zeile lesen -> { kasten, zeichen: [[Zeichen, Mitte 0..1, Sicherheit]] } */
async function lesen(bild, k, schrift) {
  const s = await leser(schrift), satz = await zeichensatz(schrift);
  if (k.h > 1.6 * k.b && k.h > 30) k = { mx: k.mx, my: k.my, b: k.h, h: k.b, w: k.w - Math.PI / 2, p: k.p };    /* hochkant */
  const grau = schrift === VIET, zh = grau ? 64 : 48, zb = Math.max(zh, Math.min(3200, Math.ceil(k.b / k.h * zh / 8) * 8)), n = zb * zh, d = new Float32Array(grau ? n : 3 * n);
  const c = Math.cos(k.w), si = Math.sin(k.w), fx = k.b / zb, fy = k.h / zh;
  abtasten(bild, zb, zh, [k.mx - k.b / 2 * c + k.h / 2 * si, k.my - k.b / 2 * si - k.h / 2 * c], [c * fx, si * fx], [-si * fy, c * fy], (i, r, g, b) => {
    if (grau) { d[i] = (0.299 * r + 0.587 * g + 0.114 * b) / 127.5 - 1; return; }
    d[i] = b / 127.5 - 1;
    d[n + i] = g / 127.5 - 1;
    d[2 * n + i] = r / 127.5 - 1;
  });
  const a = (await s.run({ [s.inputNames[0]]: new ort.Tensor("float32", d, [1, grau ? 1 : 3, zh, zb]) }))[s.outputNames[0]];
  const T = a.dims[1], K = a.dims[2], v = a.data, aus = [];
  let vor = 0;
  for (let t = 0; t < T; t++) {
    let m = 0, mv = -1;
    for (let j = 0; j < K; j++) if (v[t * K + j] > mv) { mv = v[t * K + j]; m = j; }
    if (grau && m && mv > 0) { let summe = 0; for (let j = 0; j < K; j++) summe += Math.exp(v[t * K + j] - mv); mv = 1 / summe; }
    if (m && m !== vor) aus.push({ z: m > satz.length ? " " : satz[m - 1], t0: t, t1: t, p: mv });
    else if (m) { const l = aus[aus.length - 1]; l.t1 = t; l.p = Math.max(l.p, mv); }
    vor = m;
  }
  /* Den Gedankenstrich kennt das Modell nicht, es laesst an der Stelle eine
   * Luecke ("8:00  18:30"). Ist dort Farbe, war es einer. */
  const zeichen = [];
  if (grau) return { kasten: k, zeichen: aus.map((x) => [x.z, (x.t0 + x.t1 + 1) / 2 / T, x.p]) };
  aus.forEach((x, i) => {
    zeichen.push([x.z, (x.t0 + x.t1 + 1) / 2 / T, x.p]);
    const y = aus[i + 1];
    if (x.z !== " " || !y || y.z !== " ") return;
    let hell = -9, dunkel = 9;
    for (let px = Math.round((x.t1 + 0.5) * zb / T); px < (y.t0 + 0.5) * zb / T; px++) {
      for (let py = 18; py < 36; py++) { const w = d[n + py * zb + px]; hell = Math.max(hell, w); dunkel = Math.min(dunkel, w); }
    }
    if (hell - dunkel > 0.5) zeichen.push(["\u2013", (x.t1 + y.t0 + 1) / 2 / T, 0.5]);
  });
  return { kasten: k, zeichen: schrift === "-arabisch" ? leserichtung(zeichen) : zeichen };
}
/* Arabisch kommt von links nach rechts aus dem Netz: umdrehen, nur Zahlen
 * und lateinische Woerter darin bleiben, wie sie sind. */
function leserichtung(z) {
  z.reverse();
  for (const m of z.map((x) => x[0]).join("").matchAll(/[A-Za-z0-9](?:[\w .,:/%+-]*[A-Za-z0-9])?/g)) {
    z.splice(m.index, m[0].length, ...z.slice(m.index, m.index + m[0].length).reverse());
  }
  return z;
}

let bild = null, reihe = Promise.resolve();
self.onmessage = (ev) => {
  const a = ev.data, schrift = a.schrift ? "-" + a.schrift : "";
  if (a.bild) bild = a.bild;
  reihe = reihe.then(async () => {
    if (a.art === "finden") return finden(bild, a.faktor, true);
    if (a.art === "lesen") return lesen(bild, a.kasten, schrift);
    return leser(schrift).then(() => null);                         /* "bereit": Netz schon mal laden */
  }).then((wert) => self.postMessage({ nr: a.nr, wert }), (e) => self.postMessage({ nr: a.nr, fehler: String(e && e.message || e) }));
};
