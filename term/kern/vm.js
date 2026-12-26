/* vm.js - Alpine Linux mit eigenem Kern im Browser, in diesem Rahmen, gestartet von term/vm.js (startqemu).
 *
 * Anders als bei v86 und QEMU wird hier kein PC nachgerechnet: Der Linux-Kern selbst ist WebAssembly
 * (unkernel, github.com/pithings/unkernel), nur die Programme darin laufen auf einem nachgemachten ARM-Prozessor.
 * Er rechnet in einem eigenen Worker (rechner.js), damit die Seite fluessig bleibt. Hier sind nur Terminal,
 * Programmfenster (wland, github.com/pithings/wland) und das Hin und Her mit der Seite.
 *
 * Nach aussen dieselben Griffe wie der Rahmen der 64-Bit-VM (term/qemu/vm64.js): start, stop, fokus, tippe, netz. */
import { colors } from "../farben.js";
import { sprache, t } from "../sprache.js";

const el = id => document.getElementById(id), body = document.body;
let term, merker, arbeiter, aus = null, nr = 0;
const offen = new Map();                                   /* Nummer -> Antwort aus dem Worker */
const frag = (was, mehr = {}, weg = []) => new Promise((ok, bad) => { offen.set(++nr, [ok, bad]); arbeiter.postMessage({ a: was, nr, ...mehr }, weg); });

/* o: wie in qemu/vm64.js: { id, key, ram, mem, cpus, font, name, tz, voll, spiegel, say(text), title(text), zeile(text),
 *     alt(event), frame(rahmen), mac, kb (Tastatur), dateien(liste) (hereingezogen), gib(daten, name) (kommt heraus),
 *     ton() (sie macht den ersten Ton) } */
window.start = async o => {
	term = window.term = new Terminal({ cursorBlink: true, fontFamily: o.font, fontSize: 16, scrollback: 5000, theme: colors });
	const fit = new FitAddon.FitAddon(), passe = () => { if (el("t").clientWidth > 40) fit.fit(); };
	term.loadAddon(fit);
	term.loadAddon(merker = new SerializeAddon.SerializeAddon());
	term.open(el("t"));
	passe();
	new ResizeObserver(passe).observe(el("t"));
	term.onTitleChange(o.title);
	addEventListener("keydown", e => { if (e.altKey && !e.ctrlKey && o.alt(e)) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
	addEventListener("keyup", e => { if (e.key === "Alt") e.preventDefault(); }, true);   /* sonst klappt Firefox seine Menueleiste auf */

	/* Der Name des Workers ist die Sprache: localStorage gibt es dort nicht (sprache.js) */
	arbeiter = new Worker(new URL("rechner.js", import.meta.url), { type: "module", name: sprache });
	term.onData(s => arbeiter.postMessage({ a: "tipp", s }));
	term.onBinary(s => arbeiter.postMessage({ a: "tipp", s: Uint8Array.from(s, c => c.charCodeAt(0)) }));
	term.onResize(({ cols, rows }) => arbeiter.postMessage({ a: "groesse", cols, rows }));
	window.netz = b => arbeiter.postMessage({ a: "netz", b });
	const los = new Promise((ok, bad) => {
		arbeiter.onerror = e => bad(new Error(e.message || "Worker"));
		arbeiter.onmessage = ({ data: d }) => {
			if (d.a === "text") term.write(d.b, () => arbeiter.postMessage({ a: "gelesen", n: d.b.length }));
			else if (d.a === "netz") o.frame?.(d.b);
			else if (d.a === "ton") tonher(d.b, o);
			else if (d.a === "zeile") o.zeile(d.t);
			else if (d.a === "say") o.say(d.t);
			else if (d.a === "antwort") { const [gut, schlecht] = offen.get(d.nr) || []; offen.delete(d.nr); d.fehler ? schlecht?.(new Error(d.fehler)) : gut?.(d.wert); }
			else if (d.a === "fenster") fenster(d.port, o);
			else if (d.a === "gib") o.gib(d.b, d.name);
			else if (d.a === "da") ok();
			else if (d.a === "schirm") term.write(d.s);          /* aufgetaut: was vorher dastand */
			else if (d.a === "frage") term.write("", () => arbeiter.postMessage({ a: "antwort", wert: merker.serialize() }));
			else if (d.a === "fehler") bad(new Error(d.t));
		};
	});
	const { font, say, title, zeile, alt, frame, dateien, gib, kb, ton, ...rest } = o;
	arbeiter.postMessage({ a: "an", o: { ...rest, netz: !!frame, cols: term.cols, rows: term.rows } });
	await los;
	ablegen(o);
};
window.fokus = () => term?.focus();
window.tippe = s => term?.input(s, true);
/* Ausschalten: Linux faehrt herunter, dann kommt der Rest auf die Platte. Gibt die Groesse in MB. */
window.stop = () => aus ??= (async () => { if (!arbeiter) return 0; const mb = await frag("stop").catch(() => 0); arbeiter.terminate(); return mb; })();

/* ── Ton: Beim ersten bestellt die Seite sich den Spieler (o.ton), bis der so weit ist, liegt der Anfang hier (0,3 s).
 * window.ton(rein) nimmt ihn ab, window.ton(null) macht stumm ── */
let hoerer = null, anfang = [], gemeldet = false;
function tonher(b, o) {
	if (!gemeldet) { gemeldet = true; o.ton?.(); }
	if (hoerer) hoerer(b);
	else if (anfang) { anfang.push(b); while (anfang.reduce((n, x) => n + x.length, 0) > 57600) anfang.shift(); }
}
window.ton = rein => { hoerer = rein; if (rein) anfang?.forEach(rein); anfang = null; };

/* Einfrieren: Der Speicher kommt neben die Platte, danach steht sie. Gibt die MB davon. Geht es nicht, laeuft sie weiter (Fehler).
 * alle: Was die Grafikkarte benutzt, darf zugehen */
window.einfrieren = alle => frag("einfrieren", { alle });
/* Wie viele Programme mit Fenster offen sind: Die ueberstehen das Einfrieren nicht */
window.fensterzahl = () => wl?.windows?.().length || 0;

/* Alles auf die Platte bringen, die VM laeuft weiter (fuer "Sichern") */
window.sichere = () => frag("sichere");

/* ── Dateien: nimm legt eine ins Verzeichnis des Benutzers, "runterladen DATEI" in der VM gibt eine heraus ── */
window.nimm = (name, b) => frag("datei", { name, b });
function ablegen(o) {
	el("her").textContent = t("Hier loslassen: Die Datei kommt nach /home/user");
	addEventListener("dragover", e => { if (e.dataTransfer?.types.includes("Files")) { e.preventDefault(); body.classList.add("drueber"); } });
	addEventListener("dragleave", e => { if (!e.relatedTarget) body.classList.remove("drueber"); });
	addEventListener("drop", e => {
		body.classList.remove("drueber");
		if (!e.dataTransfer?.files.length || e.defaultPrevented) return;
		e.preventDefault();
		o.dateien([...e.dataTransfer.files]);
	});
}

/* ── Programme mit Fenster (Wayland). Das Relais in der VM meldet sich beim ersten Programm, dann laedt der
 * Fenster-Teil. Die Bilder liest er aus dem Speicher der VM. ── */
let wl = null, warten = [], wach = null;
const quelle = { [Symbol.asyncIterator]: () => ({ next: async () => { while (!warten.length) await new Promise(r => wach = r); return { value: warten.shift(), done: false }; } }), close() {} };
function strom(port) {
	let rein;
	const lesbar = new ReadableStream({ start: c => rein = c });
	port.onmessage = ({ data }) => { try { data ? rein.enqueue(data) : rein.close(); } catch { /* schon zu */ } };
	return { readable: lesbar, writable: new WritableStream({ write: b => port.postMessage(b), close: () => port.postMessage(null), abort: () => port.postMessage(null) }), close: () => port.postMessage(null) };
}
async function fenster(port, o) {
	warten.push(strom(port));
	wach?.();
	if (wl) return;
	wl = {};
	teilen();
	const [{ createWland, createStreamLink }, { KEYMAP_LAYOUTS, layoutKeymap }] = await Promise.all([import("./wland/client.js"), import("./wland/keymaps.js")]);
	const bekannt = new Set();
	const zeig = () => {
		const an = wl.windows().length > 0;
		if (an !== body.classList.contains("fenster")) { body.classList.toggle("fenster", an); if (!an) term.focus(); }
		/* Ein neues Fenster, das groesser ist als der Platz: gross machen, dann passt es genau */
		for (const f of wl.view.windows()) if (!bekannt.has(f.key)) { bekannt.add(f.key); setTimeout(() => {
			if (f.element.offsetWidth > el("f").clientWidth || f.element.offsetHeight > el("f").clientHeight) wl.windows().find(x => x.key === f.key)?.setMaximized(true);
		}, 100); }
	};
	wl = await createWland({
		container: el("f"), link: createStreamLink(quelle), onWindowsChange: () => wl.windows && zeig(), shortcuts: { keys: false, drag: true },
		keymap: layoutKeymap(KEYMAP_LAYOUTS[o.kb] ? o.kb : "us"),
		buffers: {
			open: async h => { await frag("bildauf", { id: h.id }); return h.id; },
			readv: async (id, lese) => { const teile = await frag("bild", { id, lese: lese.map(l => [l.offset, l.dst.length]) }); teile.forEach((b, i) => lese[i].dst.set(b)); },
			read: async (id, offset, dst) => { const [b] = await frag("bild", { id, lese: [[offset, dst.length]] }); dst.set(b); },
			close: id => arbeiter.postMessage({ a: "bildzu", id }),
		},
		/* OpenGL-Programme zeichnen auf der Grafikkarte (WebGL im Worker), ihr Bild kommt fertig von dort. Ohne Deckkraft: XR24, XB24 */
		gpu: {
			resolve: r => r.offset ? null : frag("glbild", { id: r.resource, wie: { width: r.width, height: r.height, opaque: r.format === 0x34325258 || r.format === 0x34324258, flipY: !!(r.flags & 1) } }).catch(() => null),
			release: b => b?.close?.(),
		},
	});
	window.wland = wl;
}
/* Die Trennlinie zwischen Shell und Fenstern */
function teilen() {
	const g = el("griff");
	g.onpointerdown = e => {
		g.setPointerCapture(e.pointerId);
		g.classList.add("zieht"); body.classList.add("zieht-gerade");
		g.onpointermove = z => {
			const hoch = getComputedStyle(body).flexDirection !== "row", teil = hoch ? z.clientY / innerHeight : 1 - z.clientX / innerWidth;
			body.style.setProperty("--teil", Math.round(Math.max(0.2, Math.min(0.85, teil)) * 100) + "%");
		};
		g.onpointerup = g.onpointercancel = () => { g.onpointermove = null; g.classList.remove("zieht"); body.classList.remove("zieht-gerade"); };
	};
}
