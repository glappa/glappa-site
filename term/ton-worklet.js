/* ton-worklet.js — AudioWorklet-Prozessor fuer den Ton der VMs.
 *
 * Gegenstueck zu ton.js. Bekommt vom Hauptthread fertige Float32Arrays (interleaved stereo, 48 kHz) per
 * port.postMessage und spielt sie ab. Eigene Datei statt Blob-URL: audioWorklet.addModule() laedt ein echtes
 * same-origin-Skript in JEDEM Browser zuverlaessig, Blob-/Data-URLs waren dafuer historisch je nach Browser wackelig.
 *
 * Der Puffer soll immer etwa gleich voll sein (vorlauf): so faengt er Schwankungen ab, und der Ton haengt nicht nach.
 *  - Die Uhr der VM und die der Soundkarte hier laufen nie genau gleich schnell. In WSL ging die der VM sogar auf Dauer
 *    4 % nach, da war der Puffer alle anderthalb Sekunden leer, und der Ton setzte aus. Darum spielt er so schnell, wie es
 *    ankommt: tempo folgt dem Fuellstand, langsam genug, dass man es nicht hoert.
 *  - Ist er doch einmal leer: Stille und neu anpuffern (sonst knackt es im Takt jedes einzelnen fehlenden Pakets). Kommt das
 *    mitten im Ton vor, puffert er ab da etwas mehr.
 *  - Laeuft er zu voll (das Fuenffache: der Tab war gedrosselt, viel kam auf einmal), geht es vorn weiter, lieber ein kurzer
 *    Sprung als ein Ton, der dauerhaft hinterherhinkt.
 */
const LANG = 1 << 17, MASKE = LANG - 1;      /* so viele Rahmen fasst der Ring, 2,7 s */
class GlappaPcmPlayer extends AudioWorkletProcessor {
  constructor(o) {
    super();
    this.L = new Float32Array(LANG);
    this.R = new Float32Array(LANG);
    this.w = 1;                              /* so viele Rahmen kamen an */
    this.r = 1;                              /* bis hier ist es gespielt, auch zwischen zwei Rahmen */
    this.soll = this.grund = Math.round(sampleRate * o.processorOptions.vorlauf);
    this.an = false;
    this.stand = this.soll;                  /* Fuellstand, geglaettet */
    this.drift = 0;                          /* um so viel schneller (1 = doppelt) als hier kommt der Ton an */
    this.leer = -1;                          /* wann er zuletzt leer war */
    this.blende = 1;
    this.port.onmessage = ({ data: a }) => {
      if (!a?.length) return;
      const { L, R } = this;
      let w = this.w;
      for (let i = 0; i + 1 < a.length; i += 2, w++) { L[w & MASKE] = a[i]; R[w & MASKE] = a[i + 1]; }
      this.w = w;
      if (w - this.r > Math.min(this.soll * 5, LANG / 2)) this.r = w - this.soll;
    };
  }

  process(inputs, outputs) {
    const out = outputs[0], A = out[0], B = out[1] || out[0], n = A.length, { L, R } = this;
    if (!this.an) {
      if (this.w - this.r < this.soll) return true;      /* die Ausgabe ist schon still */
      if (this.leer >= 0 && currentTime - this.leer < 0.3) this.soll = Math.min(this.soll * 1.4, this.grund * 3);
      this.an = true;
      this.stand = this.soll;
      this.blende = 0;
    }
    /* Regler: der Abstand zum Soll (Sekunden) stellt das Tempo sofort ein wenig und auf Dauer (drift) */
    const zeit = n / sampleRate;
    this.stand += (this.w - this.r - this.stand) * Math.min(1, zeit / 0.25);
    const weg = (this.stand - this.soll) / sampleRate;
    this.drift = Math.max(-0.08, Math.min(0.08, this.drift + weg * zeit * 1.2));
    const tempo = 1 + this.drift + Math.max(-0.012, Math.min(0.012, weg * 1.6));
    let r = this.r, i = 0;
    for (; i < n; i++) {
      const k = Math.floor(r);
      if (k + 2 >= this.w) break;
      const f = r - k, a = k - 1 & MASKE, b = k & MASKE, c = k + 1 & MASKE, d = k + 2 & MASKE;
      /* zwischen vier Rahmen (Catmull-Rom): klingt auch bei anderem Tempo sauber */
      const s = (x, y, z, u) => y + 0.5 * f * (z - x + f * (2 * x - 5 * y + 4 * z - u + f * (3 * (y - z) + u - x)));
      A[i] = s(L[a], L[b], L[c], L[d]);
      B[i] = s(R[a], R[b], R[c], R[d]);
      if (this.blende < 1) { A[i] *= this.blende; if (B !== A) B[i] *= this.blende; this.blende += 1 / 64; }
      r += tempo;
    }
    this.r = r;
    if (i < n) { for (; i < n; i++) A[i] = B[i] = 0; this.an = false; this.leer = currentTime; }
    return true;
  }
}

registerProcessor('glappa-pcm-player', GlappaPcmPlayer);
