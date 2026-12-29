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
 *  - Ist er doch einmal leer: Stille und neu anpuffern (sonst knackt es im Takt jedes einzelnen fehlenden Pakets). Damit es
 *    dabei nicht knackt, spielt er das Letzte leiser werdend rueckwaerts (ausklang). Kommt das mitten im Ton vor, puffert er
 *    ab da etwas mehr.
 *  - Wie viel wirklich noetig ist, sieht er selbst: tief ist der niedrigste Stand der letzten Sekunden. Blieb dabei immer mehr
 *    uebrig als RUHE, war der Rest nur Verzoegerung, und das Soll sinkt Stueck fuer Stueck. Nach einem Aussetzer laesst er sich
 *    damit laenger Zeit, und er merkt sich, wie viel da gefehlt hat (boden, hoechstens vorlauf). Setzt er oefter aus, vergisst
 *    er es immer langsamer (vergiss): sonst sinkt er alle halbe Minute wieder so weit, dass es knackt.
 *  - Laeuft er zu voll (der Tab war gedrosselt, viel kam auf einmal), geht es vorn weiter, lieber ein kurzer Sprung als ein
 *    Ton, der dauerhaft hinterherhinkt.
 */
const LANG = 1 << 17, MASKE = LANG - 1;      /* so viele Rahmen fasst der Ring, 2,7 s */
const RUHE = 0.015, FENSTER = 2;             /* Sekunden: diese Reserve bleibt, so lange wird jeweils beobachtet */
const TIEFST = 0.03, AUSKLANG = 0.015;       /* Sekunden: weniger als das puffert er nie, so lange klingt ein Aussetzer aus */
const NAH = 0.025, SINKT = 0.003;            /* Sekunden: bis hier zieht der Regler sacht. Um so viel schneller spielt er, waehrend das Soll sinkt */
class GlappaPcmPlayer extends AudioWorkletProcessor {
  constructor(o) {
    super();
    this.L = new Float32Array(LANG);
    this.R = new Float32Array(LANG);
    this.w = 1;                              /* so viele Rahmen kamen an */
    this.r = 1;                              /* bis hier ist es gespielt, auch zwischen zwei Rahmen */
    this.soll = this.ziel = this.grund = Math.round(sampleRate * o.processorOptions.vorlauf);
    this.an = false;
    this.stand = this.soll;                  /* Fuellstand, geglaettet */
    this.drift = 0;                          /* um so viel schneller (1 = doppelt) als hier kommt der Ton an */
    this.leer = -1;                          /* wann er zuletzt leer war */
    this.boden = Math.min(this.grund, Math.round(sampleRate * TIEFST));       /* tiefer sinkt das Soll nicht */
    this.vergiss = 0.02;                     /* um so viel sinkt boden je Fenster */
    this.fehlte = 0;                         /* so lange kam beim letzten Aussetzer nichts, Sekunden */
    this.tief = Infinity;
    this.ab = 0;                             /* ab wann wieder beobachtet wird */
    this.blende = 1;
    this.ende = 0;                           /* bis hier hatte er etwas, als er leer lief, und so viele Rahmen ist das her */
    this.seit = Infinity;
    /* Entweder kommt der Ton ueber ton.js, oder { weg } nennt eine Leitung, die daran vorbeifuehrt (ton-leitung.js) */
    const nimm = this.port.onmessage = ({ data: a }) => {
      if (a?.weg) { a.weg.onmessage = nimm; return; }
      if (!a?.length) return;
      const { L, R } = this;
      let w = this.w;
      if (!this.an && !this.fehlte && this.leer >= 0) this.fehlte = currentTime - this.leer;
      for (let i = 0; i + 1 < a.length; i += 2, w++) { L[w & MASKE] = a[i]; R[w & MASKE] = a[i + 1]; }
      this.w = w;
      if (w - this.r > Math.min(this.soll + sampleRate * 0.12, LANG / 2)) this.r = w - this.soll;
    };
  }

  process(inputs, outputs) {
    const out = outputs[0], A = out[0], B = out[1] || out[0], n = A.length, { L, R } = this;
    if (!this.an) {
      if (this.w - this.r < this.soll) { this.ausklang(A, B, 0, n); return true; }      /* danach ist die Ausgabe still */
      if (this.leer >= 0 && currentTime - this.leer < 0.3) {
        this.boden = Math.min(Math.max(this.boden, this.soll + (this.fehlte + 0.004) * sampleRate), this.grund);
        this.vergiss *= 0.4;
        this.soll = this.ziel = Math.min(Math.max(this.soll * 1.4, this.boden), this.grund * 3);
        this.ab = currentTime + 8;
      } else this.ab = currentTime + 1;
      this.tief = Infinity;
      this.an = true;
      this.stand = this.soll;
      this.blende = 0;
    }
    /* Braucht es wirklich so viel Vorrat? */
    if (currentTime >= this.ab) {
      this.tief = Math.min(this.tief, this.w - this.r);
      if (currentTime >= this.ab + FENSTER) {
        this.ziel = Math.max(this.boden, this.soll - Math.max(0, this.tief - RUHE * sampleRate) * 0.5);
        this.boden = Math.max(Math.min(this.grund, sampleRate * TIEFST), this.boden * (1 - this.vergiss));
        this.tief = Infinity;
        this.ab = currentTime;
      }
    }
    /* Regler: der Abstand zum Soll (Sekunden) stellt das Tempo sofort (zug) und auf Dauer (drift). Das Sofortige muss ueberwiegen, auch bei
     * grossem Abstand: sonst schaukelt es sich auf, wenn der Browser stockt, der Ton eiert und der Puffer laeuft davon leer.
     * Tempo ist auch Tonhoehe. Bei einem reinen Piepen (die Bombe in CS2) hoert man schon ein Prozent: Darum zieht er nur sacht, solange der Abstand
     * klein ist (NAH), und das Soll sinkt gemaechlich statt auf einen Schlag. */
    const zeit = n / sampleRate;
    if (this.soll > this.ziel) this.soll = Math.max(this.ziel, this.soll - SINKT * n);
    this.stand += (this.w - this.r - this.stand) * Math.min(1, zeit / 0.25);
    const weg = (this.stand - this.soll) / sampleRate;
    const fern = Math.max(0, Math.abs(weg) - NAH), zug = Math.sign(weg) * (0.15 * Math.min(Math.abs(weg), NAH) + 1.6 * fern);
    this.drift = Math.max(-0.08, Math.min(0.08, this.drift + zug * zeit * (fern ? 0.3 : 0.037)));
    const tempo = 1 + this.drift + Math.max(-0.04, Math.min(0.04, zug));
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
    if (i < n) { this.ende = this.w - 1; this.seit = 0; this.ausklang(A, B, i, n); this.an = false; this.leer = currentTime; this.fehlte = 0; }
    return true;
  }
  ausklang(A, B, i, n) {
    for (const lang = AUSKLANG * sampleRate; i < n; i++, this.seit++) {
      const g = this.seit < lang ? (1 - this.seit / lang) ** 2 : 0, k = this.ende - this.seit & MASKE;
      A[i] = g && this.L[k] * g;
      B[i] = g && this.R[k] * g;
    }
  }
}

registerProcessor('glappa-pcm-player', GlappaPcmPlayer);
