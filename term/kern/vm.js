/* vm.js - Alpine Linux mit eigenem Kern im Browser, in diesem Rahmen, gestartet von term/vm.js (startqemu).
 *
 * Anders als bei v86 und QEMU wird hier kein PC nachgerechnet: Der Linux-Kern selbst ist WebAssembly
 * (unkernel, github.com/pithings/unkernel), nur die Programme darin laufen auf einem nachgemachten ARM-Prozessor.
 * Er rechnet in einem eigenen Worker (rechner.js), damit die Seite fluessig bleibt. Hier sind nur Terminal und das Hin und
 * Her mit der Seite. Programme mit Fenster zeigt die Seite selbst, jedes in seinem eigenen (fenster.js).
 *
 * Nach aussen dieselben Griffe wie der Rahmen der 64-Bit-VM (term/qemu/vm64.js): start, stop, fokus, tippe, netz. */
import { colors } from "../farben.js";
import { sprache, t } from "../sprache.js";

const el = id => document.getElementById(id), body = document.body;
let term, merker, arbeiter, aus = null, nr = 0;
const offen = new Map();                                   /* Nummer -> Antwort aus dem Worker */
const frag = (was, mehr = {}, weg = []) => new Promise((ok, bad) => { offen.set(++nr, [ok, bad]); arbeiter.postMessage({ a: was, nr, ...mehr }, weg); });

/* o: wie in qemu/vm64.js: { id, key, ram, mem, cpus, font, name, tz, voll, spiegel, say(text, belegte MB), title(text), zeile(text),
 *     alt(event), frame(rahmen), mac, kb (Tastatur), dateien(liste) (hereingezogen), gib(daten, name) (kommt heraus),
 *     ton() (sie macht den ersten Ton), fenster(port) (ein Programm mit Fenster), hw (was sie haben soll, siehe rechner.js) } */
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
			else if (d.a === "say") o.say(d.t, d.mb);
			else if (d.a === "antwort") { const [gut, schlecht] = offen.get(d.nr) || []; offen.delete(d.nr); d.fehler ? schlecht?.(new Error(d.fehler)) : gut?.(d.wert); }
			else if (d.a === "fenster") o.fenster(d.port);
			else if (d.a === "gib") o.gib(d.b, d.name);
			else if (d.a === "da") ok();
			else if (d.a === "schirm") term.write(d.s);          /* aufgetaut: was vorher dastand */
			else if (d.a === "frage") term.write("", () => arbeiter.postMessage({ a: "antwort", wert: merker.serialize() }));
			else if (d.a === "fehler") bad(new Error(d.t));
		};
	});
	const { font, say, title, zeile, alt, frame, dateien, gib, ton, fenster, ...rest } = o;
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

/* ── Fuer die Seite: Programme starten (Alt+P) und was fenster.js von einem Fenster braucht, naemlich sein Bild. Das liegt im
 * Speicher der VM, das von OpenGL-Programmen auf der Grafikkarte ── */
window.wieder = () => frag("wieder");                      /* eine neue Shell, die alte ist zu */
window.liste = befehl => frag("liste", { befehl });
window.starte = befehl => frag("starte", { befehl });
window.bilder = {
	auf: id => frag("bildauf", { id }),
	lies: (id, lese) => frag("bild", { id, lese }),
	zu: id => arbeiter.postMessage({ a: "bildzu", id }),
	gl: (id, wie) => frag("glbild", { id, wie }),
};
