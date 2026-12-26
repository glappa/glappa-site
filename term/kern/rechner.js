/* rechner.js - der Rechner hinter term/kern/vm.js: ein Worker, in dem der Linux-Kern (unkernel) laeuft.
 *
 * Platte: dieselbe Art wie bei allen VMs (platte.js: Bloecke zu 4 KB in IndexedDB, mit Passwort verschluesselt). Das System
 * selbst (alpine.erofs) ist nur lesbar, auf der Platte liegt, was sich davon unterscheidet, und /home.
 * Netz: rohe Rahmen an die Seite, die sie an dasselbe Netz haengt wie bei den anderen VMs (term/vm.js, net64). */
import { bundledBoot, createKernel, decodeSnapshot, encodeSnapshot, gunzipIfNeeded, loadKernelModule, readKwsparse } from "./unkernel/web.js";
import { UserDisk, BS } from "../platte.js";
import { t } from "../sprache.js";

const hier = name => new URL(name, import.meta.url), sende = (d, weg) => postMessage(d, weg), text = s => sende({ a: "text", b: s });
let vm, shell, kern, disk, groesse = { cols: 80, rows: 24 };
const vorher = [], bilder = new Map();                     /* getippt, bevor die Shell da war; offene Fensterbilder */

/* ── Die Platte der VM als Laufwerk fuer den Kern ── */
const RO = 1, FLUSH = 2, DISCARD = 4, NULLEN = 8;
function laufwerk(d) {
	const leer = new Uint8Array(BS);
	const weg = async (at, len) => {
		const a = Math.ceil(at / BS), b = Math.floor((at + len) / BS);
		if (b - a < 4096) { for (let i = a; i < b; i++) d.dirty.set(i, leer); if (b > a) d.flush(); return; }
		await d.flush();                                   /* viel auf einmal: erst alles schreiben, dann den Bereich loeschen */
		if (d.db) { const s = d.store("readwrite"); s.delete(IDBKeyRange.bound(a, b - 1)); await new Promise((ok, bad) => { s.transaction.oncomplete = ok; s.transaction.onerror = bad; }); }
		else for (const i of [...d.ram.keys()]) if (i >= a && i < b) d.ram.delete(i);
	};
	const teile = (views, tu) => { let at = 0; for (const v of views) { tu(v, at); at += v.length; } };
	return {
		size: d.byteLength, blockSize: BS, flags: FLUSH | DISCARD | NULLEN,
		read: async (off, views) => {
			const n = views.reduce((s, v) => s + v.length, 0), b = await new Promise(r => d.get(off, n, r));
			teile(views, (v, at) => v.set(b.subarray(at, at + v.length)));
		},
		write(off, views) {
			const b = new Uint8Array(views.reduce((s, v) => s + v.length, 0));
			teile(views, (v, at) => b.set(v, at));
			return new Promise(r => d.set(off, b, r));
		},
		flush: () => d.flush(), discard: weg, writeZeroes: weg,
		/* Fuers Einfrieren: welche Platte es ist. Ob sie sich seither geaendert hat, muss er nicht wissen, dann gibt es den Stand nicht mehr (platte.js write) */
		snapshotState: () => ({ name: d.name, identity: "glappa " + d.name, gen: 0 }),
		snapshotSeal() { return { state: this.snapshotState(), done: allesweg() }; },
	};
}
const allesweg = async () => { while (disk.saving || disk.dirty.size) await disk.flush(); };
/* Das System: ein nur lesbares Abbild, ganz im Speicher (4 MB). Kommt ein neues, passt ein eingefrorener Stand nicht mehr dazu */
const kennung = async b => btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.digest("SHA-256", b)))).slice(0, 22);
const abbild = (b, id) => ({ snapshotState: () => ({ name: "alpine.erofs", identity: "alpine " + id, gen: 0 }), snapshotSeal() { return { state: this.snapshotState(), done: Promise.resolve() }; }, size: b.length, readOnly: true, flags: RO, read(off, views) { for (const v of views) { v.set(b.subarray(off, off + v.length)); off += v.length; } }, write() { throw new Error("nur lesbar"); } });

/* gast.txt ist ein Shellskript, heisst aber nicht .sh: Die liefert der Apache nicht aus. no-cache: nachfragen, ob es neu ist */
const hole = async url => { const r = await fetch(url, { cache: "no-cache" }); if (!r.ok) throw new Error(url.pathname.split("/").pop() + ": HTTP " + r.status); return new Uint8Array(await r.arrayBuffer()); };

/* Ton: Linux hat eine Soundkarte (ALSA). Was sie spielt, geht roh (s16le, 48 kHz, stereo) an den Rahmen und von dort in term/ton.js.
 * Das meiste kommt schon so an (gast.txt, asound.conf), umgerechnet wird nur fuer Programme, die direkt an die Karte gehen. */
const RATE = 48000;
let ab = [0, 0, 0];                                        /* wo das letzte Stueck aufhoerte: Stelle zwischen zwei Toenen, links, rechts */
function cd(d, { rate, channels: k, format }) {
	const breit = format === 2 && new Int16Array(d.buffer, d.byteOffset, d.length >> 1), ton = breit ? i => breit[i] : i => d[i] - 128 << 8;
	const n = (breit ? breit.length : d.length) / k, je = rate / RATE, aus = new Int16Array(Math.ceil(n / je + 1) * 2);
	let [x, l, r] = ab, o = 0;
	for (let i = 0; i < n; i++, x--) {                    /* gerade Linie von einem Ton zum naechsten, auch ueber die Grenze der Stuecke */
		const nl = ton(i * k), nr = k > 1 ? ton(i * k + 1) : nl;
		for (; x < 1; x += je) { aus[o++] = l + (nl - l) * x; aus[o++] = r + (nr - r) * x; }
		l = nl; r = nr;
	}
	ab = [x, l, r];
	return new Uint8Array(aus.buffer, 0, o * 2).slice();
}
const ton = {
	rate: RATE,
	onState(z, was) { if (was === "prepare") ab = [0, 0, 0]; },
	onChunk({ data, format: f }) {
		const b = f.rate === RATE && f.channels === 2 && f.format === 2 ? data : cd(data, f);
		sende({ a: "ton", b }, [b.buffer]);
	},
};
/* o.hw: { gl (3D, sonst zeichnet alles der Prozessor), ton, zram (packt Speicher zusammen, wenn er knapp wird) } */
async function an(o) {
	const hw = o.hw || {};
	groesse = { cols: o.cols, rows: o.rows };
	const t0 = performance.now(), dateien = Promise.all([hole(hier("alpine.erofs")), hole(hier("wlandr")), hole(hier("gast.txt")), hole(hier("pakete/glappa.rsa.pub"))]);
	dateien.catch(() => {});
	disk = await UserDisk.open(o.id, o.disk, o.key, o.ram);
	disk.say = s => sende({ a: "say", t: s, mb: disk.db && !disk.ungezaehlt ? disk.mb : 0 });
	/* Eingefroren? Dann so weiter, wie sie war, auch mit ihren Kernen */
	let eis = null, schirm = "", warum = "";
	if (disk.eis) try { ({ eis, schirm } = auspacken(await disk.eisraus())); } catch (e) { warum = e.message; }
	const cpus = eis ? eis.cpus || 1 : o.cpus || 1;
	if (!eis) text(`\x1b[96mGLAPPA BIOS v1.337\x1b[0m  Alpine Linux (ARM64), ${o.mem} MB, ${cpus} ${cpus > 1 ? t("Kerne") : t("Kern")}\r\n`);
	const [modul, [system, relais, einrichten, schluessel]] = await Promise.all([loadKernelModule(hier("unkernel/unkernel.wasm.gz"), { smp: cpus > 1 }), dateien]);
	if (!disk.count) {                                     /* neue Platte: das leere Dateisystem aus dem Kern darauf */
		const leer = await readKwsparse(await gunzipIfNeeded(bundledBoot(modul).datadisk)), je = leer.blockSize / BS;
		leer.indices.forEach((b, i) => { const v = leer.block(i); for (let k = 0; k < je; k++) disk.dirty.set(b * je + k, v.slice(k * BS, (k + 1) * BS)); });
		await disk.flush();
	}
	disk.show();
	const netz = o.netz && { mac: Uint8Array.from(o.mac.split(":"), x => parseInt(x, 16)), attach(k) { kern = k; }, send(b) { const c = b.slice(); sende({ a: "netz", b: c }, [c.buffer]); } };
	const alpine = abbild(system, await kennung(system)), kernel = mehr => createKernel({
		kernel: modul, distro: alpine, disks: [laufwerk(disk)], memoryMiB: o.mem, cpus, shm: true, sound: hw.ton !== false && ton, ...(hw.gl !== false && { gl: true, gpu: true, vk: true }), ...(hw.zram && { zram: Math.min(1000, o.mem >> 1) }), ...(netz && { net: netz }),
		cmdline: "console=hvc0 rdinit=/init quiet kw.wayland=1",
		commands: { runterladen: herunter },
		log: s => console.debug("kern:", s), onDiskError: (i, e) => text(`\r\n\x1b[91m${t("Platte:")} ${e?.message || e}\x1b[0m\r\n`), ...mehr,
	});
	if (eis) try { vm = await kernel({ restore: eis }); } catch (e) { warum = e.message; eis = null; }
	if (warum) {                                           /* neuer Kern, andere Hardware: dann eben von vorn, die Platte stimmt ja */
		console.warn("Auftauen:", warum);
		text(`\x1b[93m${t("Der eingefrorene Stand passt nicht mehr, darum startet sie neu. Deine Dateien sind da.")}\x1b[0m\r\n`);
	}
	if (!eis) { await disk.eisweg(); vm = await kernel({}); }
	vm.exited.then(ende => { if (!stoppt && !friert) { text(`\r\n${ende.kind}\r\n`); sende({ a: "zeile", t: "aus" }); } });
	fensterhorchen();
	/* Name, Zeitzone, Pakete, Aussehen: jedes Mal frisch, damit Neues auch in alten VMs ankommt */
	const umgebung = { G_NAME: o.name, G_TZ: o.tz, G_VOLL: o.voll ? "1" : "", G_SPIEGEL: o.spiegel || "", G_NETZ: netz ? "1" : "", G_SPRACHE: self.name, G_SCHLUESSEL: new TextDecoder().decode(schluessel) };
	const einrichtung = async () => {
		await vm.exec("sh", ["-c", "mkdir -p /usr/lib/kw && cat > /usr/lib/kw/wlandr.neu && if cmp -s /usr/lib/kw/wlandr.neu /usr/lib/kw/wlandr; then rm /usr/lib/kw/wlandr.neu; else chmod 755 /usr/lib/kw/wlandr.neu; mv /usr/lib/kw/wlandr.neu /usr/lib/kw/wlandr; fi"], { user: "root", input: relais });
		const r = await vm.exec("sh", ["-s"], { user: "root", input: einrichten, env: umgebung });
		if (r.exitCode) console.warn("gast.txt:", r.exitCode, r.stderr);
	};
	if (eis) {
		sende({ a: "schirm", s: schirm });
		if (eis.ttys?.[0]) shell = await vm.attach(eis.ttys[0], { replay: false }).catch(e => console.warn("Shell:", e.message));
		eis = null;                                        /* der Kern hat seine eigene Kopie */
		/* Fenster gibt es keine mehr. Das alte Xwayland merkt das erst gleich und naehme ein eben gestartetes Programm mit in den Tod */
		await vm.exec("killall", ["-q", "-9", "Xwayland", "xwayland-satellite"], { user: "root" }).catch(() => {});
	} else await einrichtung();
	const alt = !!shell;
	if (alt) { shell.resize(groesse.cols, groesse.rows); einrichtung().catch(e => console.warn("gast.txt:", e.message)); }
	await neueshell(shell, "1");
	console.info(alt ? "Aufgetaut nach" : "Bereit nach", Math.round(performance.now() - t0), "ms,", vm.stats().cpus, "Kern(e)");
	sende({ a: "da" });
	werte();
}
/* Die Shell im Terminal. Ist sie zu, laeuft die VM weiter, solange noch Fenster offen sind (term/vm.js), und "wieder" macht eine neue */
async function neueshell(alte, erst = "") {
	const s = shell = alte || await vm.spawn(undefined, undefined, { ...groesse, env: { GLAPPA_ERST: erst }, detachable: true });
	ausgeben(s.output);
	for (const t of vorher.splice(0)) s.write(t);
	s.ended.catch(() => {}).then(() => { if (shell === s) shell = null; if (!friert && !stoppt) sende({ a: "zeile", t: "zu" }); });
}
/* ── Einfrieren: Der Kern haelt an, sein ganzer Speicher kommt neben die Platte (platte.js), dazu, was im Terminal steht.
 * Geht etwas schief, laeuft die VM einfach weiter. ── */
const LE = true;
function einpacken(schirm, bild) {
	const s = new TextEncoder().encode(schirm), kopf = new Uint8Array(4);
	new DataView(kopf.buffer).setUint32(0, s.length, LE);
	return new Blob([kopf, s, bild]).stream();
}
function auspacken(b) {
	const n = new DataView(b.buffer).getUint32(0, LE);
	return { schirm: new TextDecoder().decode(b.subarray(4, 4 + n)), eis: decodeSnapshot(b.subarray(4 + n)) };
}
/* Was die Grafikkarte offen hat, haelt darin Bilder, die nicht mit ins Eis koennen. Xwayland tut das auch ohne Fenster, sobald
 * einmal ein X11-Programm lief: Es geht immer zu und kommt mit dem naechsten von selbst wieder. Alles andere nur, wenn der
 * Besucher das Schliessen der Programme mit Fenster schon bestaetigt hat (alle). Zurueck kommt, wer sie behalten will. */
const loslassen = async (alle, hart) => (await vm.exec("sh", ["-c", `for p in /proc/[0-9]*; do
	ls -l $p/fd 2>/dev/null | grep -q /dev/dri/ && read -r n < $p/comm || continue
	case "$1:$n" in alle:*|:Xwayland|:xwayland-sat*) kill -$2 \${p#/proc/};; *) echo "$n";; esac
done; true`, "sh", alle ? "alle" : "", hart ? "KILL" : "TERM"], { user: "root" })).stdout.trim();
async function einfrieren({ alle } = {}) {
	friert = true;
	let mb = 0;
	/* Laedt gerade etwas von der Platte oder aus dem Netz, passt der Augenblick nicht: gleich nochmal */
	for (let n = 0; ; n++) try {
		await vm.snapshot({ commitTimeoutMs: 180000, commit: async bild => {
			for (let i = 0; i < 40 && (i < 3 || unterwegs); i++) await new Promise(r => setTimeout(r, 25));   /* was noch auf den Schirm soll */
			await allesweg();                               /* erst die Platte: Was danach noch geschrieben wuerde, verwirft das Bild */
			mb = await disk.eisrein(einpacken(await frag("schirm"), encodeSnapshot(bild)));
		} });
		break;
	} catch (e) {
		const karte = /holds them/.test(e.message);
		if (n < (karte ? 15 : 5) && (karte ? !await loslassen(alle, n > 9) : /in flight$|did not park/.test(e.message))) { await new Promise(r => setTimeout(r, 200)); continue; }
		friert = false;
		throw e;
	}
	gefroren = true;
	return Math.max(1, Math.round(mb / 1048576));
}
let friert = false, gefroren = false, frage = null;
const frag = was => new Promise(r => { frage = r; sende({ a: "frage", was }); });
/* Nur so viel hinausgeben, wie das Terminal schafft: sonst wirkt Strg+C bei einer Textflut erst nach Sekunden */
let unterwegs = 0, weiter;
async function ausgeben(strom) {
	for await (const b of strom) {
		unterwegs += b.length;
		sende({ a: "text", b });
		if (unterwegs > 262144) await new Promise(r => weiter = r);
	}
}
/* Die Zeile fuer die Leiste unter der Shell (term/vm.js stats) */
async function werte() {
	const p = await vm.spawn("sh", ["/etc/glappa/stat"], { pty: false, user: "root" }), de = new TextDecoder();
	p.stderr.cancel();
	let rest = "";
	for await (const b of p.stdout) { const z = (rest + de.decode(b, { stream: true })).split("\n"); rest = z.pop(); for (const l of z) sende({ a: "zeile", t: l }); }
}
/* In der VM: runterladen DATEI. Die Datei liest ein cat mit den Rechten dessen, der es aufruft */
async function herunter(c) {
	if (!c.args.length) return { exitCode: 2, stderr: "" };
	for (const f of c.args) {
		const pfad = f.startsWith("/") ? f : c.cwd + "/" + f, r = await vm.exec("cat", ["--", pfad], { user: String(c.uid), encoding: "buffer", maxBuffer: 2 ** 30 });
		if (r.exitCode) throw new Error(new TextDecoder().decode(r.stderr).trim());
		const b = new Uint8Array(r.stdout);
		sende({ a: "gib", name: pfad.split("/").pop(), b }, [b.buffer]);
	}
}

/* ── Programme mit Fenster: jede Verbindung des Relais wird ein Anschluss, die Seite macht Fenster daraus (fenster.js) ── */
async function fensterhorchen() {
	for await (const c of vm.vsock.listen(1023)) {
		const { port1, port2 } = new MessageChannel(), w = c.writable.getWriter();
		port1.onmessage = ({ data }) => data ? w.write(data).catch(() => {}) : c.close();
		sende({ a: "fenster", port: port2 }, [port2]);
		(async () => { try { for await (const b of c.readable) port1.postMessage(b); } catch { /* weg */ } port1.postMessage(null); })();
	}
}

let stoppt = false;
async function aus() {
	stoppt = true;
	const frist = (p, ms) => Promise.race([p, new Promise(r => setTimeout(r, ms))]);
	if (vm && !gefroren) {
		await frist(vm.exec("sync", [], { user: "root" }).catch(() => {}), 8000);
		vm.exec("poweroff", [], { user: "root" }).catch(() => {});
		await frist(vm.exited, 3000);
		try { vm.stop(); } catch { /* schon aus */ }
	}
	if (!disk) return 0;
	await allesweg();
	await disk.zaehle();
	const mb = disk.db ? disk.mb : 0;
	disk.close();
	return mb;
}

/* Ein Programm starten, wie aus der Shell heraus (sh -l: mit allem, was dort gilt). Gibt, was schiefging, wenn es gleich endet */
async function starte({ befehl }) {
	const p = await vm.spawn("sh", ["-lc", befehl], { pty: false, cwd: "/home/user" }), de = new TextDecoder();
	let sagt = "", geht;
	p.stdout.cancel();
	const ende = (async () => { for await (const b of p.stderr) if (sagt.length < 4000) sagt += de.decode(b, { stream: true }); })().catch(() => {}).then(() => p.ended).then(e => geht = e, () => {});
	await Promise.race([ende, new Promise(r => setTimeout(r, 90000))]);
	return geht ? { code: geht.exitCode ?? geht.code ?? 0, sagt: sagt.trim().split("\n").pop().slice(0, 200) } : {};
}

const tu = {
	stop: aus,
	starte,
	wieder: () => shell || neueshell(),
	liste: async ({ befehl }) => (await vm.exec("sh", ["-c", befehl])).stdout,
	einfrieren,
	sichere: async () => { await vm.exec("sync", [], { user: "root" }); await disk.flush(); },
	datei: async ({ name, b }) => { const r = await vm.exec("sh", ["-c", "cat > \"$1\"", "sh", "/home/user/" + name.replace(/[/\0]/g, "_")], { input: new Uint8Array(b) }); if (r.exitCode) throw new Error(r.stderr.trim()); },
	bildauf: async ({ id }) => { bilder.set(id, await vm.shm.openId(id)); },
	bild: async ({ id, lese }) => Promise.all(lese.map(([at, n]) => bilder.get(id).read(at, n))),
	/* Fenster, deren Programm auf der Grafikkarte zeichnet (OpenGL): Das Bild liegt dort schon, es kommt als ImageBitmap */
	glbild: async ({ id, wie }) => vm.gl?.gpu?.image(id, wie),
};
onmessage = async ({ data: d }) => {
	if (d.a === "an") return an(d.o).catch(e => sende({ a: "fehler", t: e?.message || String(e) }));
	if (d.a === "tipp") return shell ? shell.write(d.s) : vorher.push(d.s);
	if (d.a === "groesse") { groesse = { cols: d.cols, rows: d.rows }; return shell?.resize(d.cols, d.rows); }
	if (d.a === "gelesen") { unterwegs = Math.max(0, unterwegs - d.n); if (unterwegs < 65536) weiter?.(); return; }
	if (d.a === "netz") return kern?.receiveFrame(d.b);
	if (d.a === "antwort") return frage?.(d.wert);
	if (d.a === "bildzu") { bilder.get(d.id)?.close(); return bilder.delete(d.id); }
	try { let wert = await tu[d.a](d); if (d.a === "wieder") wert = null; sende({ a: "antwort", nr: d.nr, wert }, Array.isArray(wert) ? wert.map(b => b.buffer) : wert instanceof ImageBitmap ? [wert] : []); }
	catch (e) { sende({ a: "antwort", nr: d.nr, fehler: e?.message || String(e) }); }
};
