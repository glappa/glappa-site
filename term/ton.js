/* ton.js - die Lautsprecher dieser Seite: hier kommt an, was die VMs abspielen, jede mit eigener Lautstaerke.
 *
 * Eine Quelle ist eine VM. Ihr Ton kommt roh (s16le, 48 kHz, stereo), von der Server-VM ueber einen WebSocket
 * (server.js), von den schnellen VMs auf der Leitung ihres Bildschirms (turbo.js). Roh, weil es dann keinen
 * Umwandler braucht, und bei Stille kommt nichts. Ist eine VM stumm, wird ihr Ton gar nicht erst bestellt.
 *
 * Browser geben Ton erst frei, wenn man auf der Seite etwas geklickt oder getippt hat. Bis dahin ist der Zustand
 * "gesperrt". Aendert sich etwas, kommt das Ereignis "glappaton" (das Symbol in der Leiste, symbole.js). */
const KEY = "glappaTon", RATE = 48000;
const merk = { laut: 1, stumm: false, vms: {}, ...JSON.parse(localStorage.getItem(KEY) || "{}") };
export const quellen = new Map();             /* id -> Quelle */
let ctx = null, haupt = null, worklet = null;
const sag = () => dispatchEvent(new Event("glappaton"));
const kurve = v => v * v;                     /* so fuehlt sich der Regler gleichmaessig an */

function geraet() {
	if (ctx) return worklet;
	ctx = new AudioContext({ sampleRate: RATE, latencyHint: "interactive" });
	haupt = ctx.createGain();
	haupt.connect(ctx.destination);
	ctx.onstatechange = () => { for (const q of quellen.values()) q.stell(); sag(); };
	worklet = ctx.audioWorklet.addModule("term/ton-worklet.js");
	const frei = () => ctx.resume().catch(() => {});
	for (const e of ["pointerdown", "keydown"]) addEventListener(e, () => ctx.state !== "running" && frei(), true);
	frei();
	stell();
	return worklet;
}
/* Regler und Schalter anwenden, merken, weitersagen */
function stell() {
	localStorage.setItem(KEY, JSON.stringify(merk));
	if (ctx) haupt.gain.setTargetAtTime(merk.stumm ? 0 : kurve(merk.laut), ctx.currentTime, 0.02);
	for (const q of quellen.values()) q.stell();
	sag();
}
export const laut = { get wert() { return merk.laut; }, set wert(v) { merk.laut = v; merk.stumm = false; stell(); },
	get stumm() { return merk.stumm; }, set stumm(v) { merk.stumm = v; stell(); } };

/* id, name: die VM. weg: { an(rein, spieler, lebt), aus() } bestellt ihren Ton ab und an, rein(bytes) nimmt ihn. Wer die Stuecke selbst zum
 * spieler (Port von ton-worklet.js) bringt, sagt nur ab und zu lebt(). vorlauf: wie viele
 * Sekunden gepuffert werden, vom Server mehr als vom eigenen PC */
export function quelle(id, name, weg, vorlauf) {
	quellen.get(id)?.zu();
	let node = null, gain = null, rest = null, zuletzt = 0, an = false, spielte = false;
	const e = merk.vms[id] ||= { laut: 1, stumm: false };
	const lebt = () => { zuletzt = performance.now(); if (!spielte) { spielte = true; sag(); } };
	const rein = bytes => {
		if (!node || ctx.state !== "running") return;
		lebt();
		if (rest) { const b = new Uint8Array(rest.length + bytes.length); b.set(rest); b.set(bytes, rest.length); bytes = b; }
		const n = bytes.length & ~3;              /* ein Stueck kann mitten in einem Ton enden (2 Kanaele x 16 Bit) */
		rest = n < bytes.length ? bytes.slice(n) : null;
		const i16 = new Int16Array(bytes.slice(0, n).buffer), f32 = Float32Array.from(i16, v => v / 32768);
		if (n) node.port.postMessage(f32, [f32.buffer]);
	};
	const q = { name, get laut() { return e.laut; }, set laut(v) { e.laut = v; e.stumm = false; stell(); }, get stumm() { return e.stumm; }, set stumm(v) { e.stumm = v; stell(); },
		get spielt() { return performance.now() - zuletzt < 600; },
		stell() {
			if (gain) gain.gain.setTargetAtTime(kurve(e.laut), ctx.currentTime, 0.02);
			const soll = !!node && !e.stumm && !merk.stumm && ctx.state === "running";      /* vorher spielt der Browser nichts, es wuerde sich nur stauen */
			if (soll !== an) { an = soll; rest = null; soll ? weg.an(rein, node.port, lebt) : weg.aus(); }
		},
		zu() { if (an) weg.aus(); an = false; node?.disconnect(); node = null; clearInterval(takt); if (quellen.get(id) === q) quellen.delete(id); sag(); } };
	const takt = setInterval(() => { if (spielte && !q.spielt) { spielte = false; sag(); } }, 400);
	quellen.set(id, q);
	geraet().then(() => {
		if (quellen.get(id) !== q) return;
		node = new AudioWorkletNode(ctx, "glappa-pcm-player", { numberOfInputs: 0, outputChannelCount: [2], processorOptions: { vorlauf } });
		gain = ctx.createGain();
		node.connect(gain).connect(haupt);
		q.stell();
	}).catch(e => console.error("Ton:", e));
	sag();
	return q;
}
/* Eine VM, die ihren Ton selbst abspielt (v86). regler(v): so laut, 0 bis 1 */
export function fremd(id, name, regler) {
	const e = merk.vms[id] ||= { laut: 1, stumm: false };
	const q = { name, fremd: true, get laut() { return e.laut; }, set laut(v) { e.laut = v; e.stumm = false; stell(); }, get stumm() { return e.stumm; }, set stumm(v) { e.stumm = v; stell(); },
		spielt: false, stell: () => regler(e.stumm || merk.stumm ? 0 : kurve(e.laut) * kurve(merk.laut)), zu() { quellen.delete(id); sag(); } };
	quellen.set(id, q);
	q.stell();
	sag();
	return q;
}
/* Fuer das Symbol: leer (keine VM mit Ton), gesperrt, stumm, sonst wie laut (1 bis 3) */
export const zustand = () => !quellen.size ? "leer" : ctx?.state !== "running" && [...quellen.values()].some(q => !q.fremd) ? "gesperrt" : merk.stumm || !merk.laut || [...quellen.values()].every(q => q.stumm) ? "stumm" : Math.ceil(merk.laut * 3);
export const spielt = () => [...quellen.values()].some(q => q.spielt);
