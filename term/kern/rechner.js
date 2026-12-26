/* rechner.js - der Rechner hinter term/kern/vm.js: ein Worker, in dem der Linux-Kern (unkernel) laeuft.
 *
 * Platte: dieselbe Art wie bei allen VMs (platte.js: Bloecke zu 4 KB in IndexedDB, mit Passwort verschluesselt). Das System
 * selbst (alpine.erofs) ist nur lesbar, auf der Platte liegt, was sich davon unterscheidet, und /home.
 * Netz: rohe Rahmen an die Seite, die sie an dasselbe Netz haengt wie bei den anderen VMs (term/vm.js, net64). */
import { bundledBoot, createKernel, gunzipIfNeeded, loadKernelModule, readKwsparse } from "./unkernel/web.js";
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
	};
}
/* Das System: ein nur lesbares Abbild, ganz im Speicher (4 MB) */
const abbild = b => ({ size: b.length, readOnly: true, flags: RO, read(off, views) { for (const v of views) { v.set(b.subarray(off, off + v.length)); off += v.length; } }, write() { throw new Error("nur lesbar"); } });

/* gast.txt ist ein Shellskript, heisst aber nicht .sh: Die liefert der Apache nicht aus. no-cache: nachfragen, ob es neu ist */
const hole = async url => { const r = await fetch(url, { cache: "no-cache" }); if (!r.ok) throw new Error(url.pathname.split("/").pop() + ": HTTP " + r.status); return new Uint8Array(await r.arrayBuffer()); };

async function an(o) {
	groesse = { cols: o.cols, rows: o.rows };
	const cpus = o.cpus || 1, t0 = performance.now();
	text(`\x1b[96mGLAPPA BIOS v1.337\x1b[0m  Alpine Linux (ARM64), ${o.mem} MB, ${cpus} ${cpus > 1 ? t("Kerne") : t("Kern")}\r\n`);
	const [modul, system, relais, einrichten] = await Promise.all([
		loadKernelModule(hier("unkernel/unkernel.wasm.gz"), { smp: cpus > 1 }), hole(hier("alpine.erofs")), hole(hier("wlandr")), hole(hier("gast.txt")),
		UserDisk.open(o.id, o.disk, o.key, o.ram).then(d => { disk = d; d.say = s => sende({ a: "say", t: s }); })]);
	if (!disk.count) {                                     /* neue Platte: das leere Dateisystem aus dem Kern darauf */
		const leer = await readKwsparse(await gunzipIfNeeded(bundledBoot(modul).datadisk)), je = leer.blockSize / BS;
		leer.indices.forEach((b, i) => { const v = leer.block(i); for (let k = 0; k < je; k++) disk.dirty.set(b * je + k, v.slice(k * BS, (k + 1) * BS)); });
		await disk.flush();
	}
	disk.show();
	const netz = o.netz && { mac: Uint8Array.from(o.mac.split(":"), x => parseInt(x, 16)), attach(k) { kern = k; }, send(b) { const c = b.slice(); sende({ a: "netz", b: c }, [c.buffer]); } };
	vm = await createKernel({
		kernel: modul, distro: abbild(system), disks: [laufwerk(disk)], memoryMiB: o.mem, cpus, shm: true, ...(netz && { net: netz }),
		cmdline: "console=hvc0 rdinit=/init quiet kw.wayland=1",
		commands: { runterladen: herunter },
		log: s => console.debug("kern:", s), onDiskError: (i, e) => text(`\r\n\x1b[91m${t("Platte:")} ${e?.message || e}\x1b[0m\r\n`),
	});
	vm.exited.then(ende => { if (!stoppt) { text(`\r\n${ende.kind}\r\n`); sende({ a: "zeile", t: "zu" }); } });
	fensterhorchen();
	/* Name, Zeitzone, Pakete, Aussehen: jedes Mal frisch, damit Neues auch in alten VMs ankommt */
	const umgebung = { G_NAME: o.name, G_TZ: o.tz, G_VOLL: o.voll ? "1" : "", G_SPIEGEL: o.spiegel || "", G_NETZ: netz ? "1" : "", G_SPRACHE: self.name };
	await vm.exec("sh", ["-c", "mkdir -p /usr/lib/kw && cat > /usr/lib/kw/wlandr.neu && if cmp -s /usr/lib/kw/wlandr.neu /usr/lib/kw/wlandr; then rm /usr/lib/kw/wlandr.neu; else chmod 755 /usr/lib/kw/wlandr.neu; mv /usr/lib/kw/wlandr.neu /usr/lib/kw/wlandr; fi"], { user: "root", input: relais });
	const r = await vm.exec("sh", ["-s"], { user: "root", input: einrichten, env: umgebung });
	if (r.exitCode) console.warn("gast.txt:", r.exitCode, r.stderr);
	shell = await vm.spawn(undefined, undefined, { ...groesse, env: { GLAPPA_ERST: "1" } });
	ausgeben(shell.output);
	for (const s of vorher.splice(0)) shell.write(s);
	shell.ended.catch(() => {}).then(() => sende({ a: "zeile", t: "zu" }));
	console.info("Bereit nach", Math.round(performance.now() - t0), "ms,", vm.stats().cpus, "Kern(e)");
	sende({ a: "da" });
	werte();
}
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

/* ── Programme mit Fenster: jede Verbindung des Relais wird ein Anschluss zum Rahmen ── */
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
	if (vm) {
		await frist(vm.exec("sync", [], { user: "root" }).catch(() => {}), 8000);
		vm.exec("poweroff", [], { user: "root" }).catch(() => {});
		await frist(vm.exited, 3000);
		try { vm.stop(); } catch { /* schon aus */ }
	}
	if (!disk) return 0;
	while (disk.saving || disk.dirty.size) await disk.flush();
	await disk.zaehle();
	const mb = disk.db ? disk.mb : 0;
	disk.close();
	return mb;
}

const tu = {
	stop: aus,
	sichere: async () => { await vm.exec("sync", [], { user: "root" }); await disk.flush(); },
	datei: async ({ name, b }) => { const r = await vm.exec("sh", ["-c", "cat > \"$1\"", "sh", "/home/user/" + name.replace(/[/\0]/g, "_")], { input: new Uint8Array(b) }); if (r.exitCode) throw new Error(r.stderr.trim()); },
	bildauf: async ({ id }) => { bilder.set(id, await vm.shm.openId(id)); },
	bild: async ({ id, lese }) => Promise.all(lese.map(([at, n]) => bilder.get(id).read(at, n))),
};
onmessage = async ({ data: d }) => {
	if (d.a === "an") return an(d.o).catch(e => sende({ a: "fehler", t: e?.message || String(e) }));
	if (d.a === "tipp") return shell ? shell.write(d.s) : vorher.push(d.s);
	if (d.a === "groesse") { groesse = { cols: d.cols, rows: d.rows }; return shell?.resize(d.cols, d.rows); }
	if (d.a === "gelesen") { unterwegs = Math.max(0, unterwegs - d.n); if (unterwegs < 65536) weiter?.(); return; }
	if (d.a === "netz") return kern?.receiveFrame(d.b);
	if (d.a === "bildzu") { bilder.get(d.id)?.close(); return bilder.delete(d.id); }
	try { const wert = await tu[d.a](d); sende({ a: "antwort", nr: d.nr, wert }, Array.isArray(wert) ? wert.map(b => b.buffer) : []); }
	catch (e) { sende({ a: "antwort", nr: d.nr, fehler: e?.message || String(e) }); }
};
