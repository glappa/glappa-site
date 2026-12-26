/* vm64.js - Linux 64 Bit: QEMU als WebAssembly (github.com/ktock/qemu-wasm) in diesem Rahmen,
 * gestartet von term/vm.js. Ein eigener Rahmen, weil sich QEMU samt seinen Threads nur so ganz
 * abschalten laesst: Rahmen weg, alles weg.
 *
 * Die Platte ist dieselbe Art wie bei den 32-Bit-VMs (platte.js: 4-KB-Bloecke in IndexedDB, mit
 * Passwort verschluesselt). Sie liegt hier aber ganz im Speicher, denn QEMU liest synchron und
 * IndexedDB antwortet erst spaeter. Geschrieben wird sofort in den Speicher, auf die Platte im
 * Hintergrund. Die Konsole ist die serielle Leitung der VM (ttyS0), xterm-pty verbindet sie.
 *
 * Netz: Die Netzwerkkarte der VM haengt an einem Socket (-netdev socket). Den macht Emscripten im
 * Browser zu einem WebSocket, und der landet hier in der Leitung: Rahmen fuer Rahmen, je 4 Byte
 * Laenge davor. Die rohen Rahmen gehen an die Seite, die sie mit demselben Netz verbindet wie die
 * 32-Bit-VMs (term/vm.js, net64). */
import { UserDisk, BS, done } from "../platte.js";
import { colors } from "../farben.js";

const ROM = ["bios-256k.bin", "vgabios-stdvga.bin", "kvmvapic.bin", "linuxboot_dma.bin"];
const NETZ = "ws://127.0.0.1:9/";
const here = name => new URL(name, import.meta.url).href;
let term, disk, mod, size = 0, off = false, leitung = null;
const blocks = new Map();

/* Was QEMU als WebSocket aufmacht. raus(rahmen) bekommt jeden Rahmen, den die VM sendet. */
function verlege(raus) {
	const Echt = window.WebSocket;
	let rest = new Uint8Array(0);
	class Leitung {
		constructor(url, p) {
			if (url !== NETZ) return new Echt(url, p);
			Object.assign(this, { url, readyState: 0, binaryType: "arraybuffer", bufferedAmount: 0 });
			leitung = this;
			setTimeout(() => { this.readyState = 1; this.onopen?.(); });
		}
		send(d) {
			const b = new Uint8Array(rest.length + d.byteLength), v = new DataView(b.buffer);
			b.set(rest);
			b.set(new Uint8Array(d), rest.length);
			let at = 0;
			for (let n; b.length - at >= 4 && b.length - at - 4 >= (n = v.getUint32(at)); at += 4 + n) raus(b.slice(at + 4, at + 4 + n));
			rest = b.slice(at);
		}
		close() { this.readyState = 3; }
	}
	Object.assign(Leitung.prototype, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
	window.WebSocket = Leitung;
}
/* Ein Rahmen aus dem Netz fuer die VM */
window.netz = r => {
	if (!leitung || leitung.readyState !== 1 || off) return;
	const b = new Uint8Array(4 + r.length);
	new DataView(b.buffer).setUint32(0, r.length);
	b.set(r, 4);
	leitung.onmessage?.({ data: b.buffer });
};

async function hole(url) {
	const r = await fetch(url);
	if (!r.ok) throw new Error(url.split("/").pop() + ": HTTP " + r.status);
	return new Uint8Array(await r.arrayBuffer());
}
const zeige = text => term.write("\r\x1b[K" + text);

/* Fuer "Sichern", waehrend sie laeuft: was sie schon geschrieben hat, kommt auf die Platte */
window.sichere = () => disk?.flush();

/* Die Platte fuer QEMU: eine Datei /platte, deren Lesen und Schreiben hier landet */
function lies(stream, buffer, offset, length, position) {
	const end = Math.min(position + length, size);
	for (let p = position; p < end;) {
		const i = Math.floor(p / BS), o = p % BS, n = Math.min(BS - o, end - p), b = blocks.get(i), at = offset + p - position;
		if (b) buffer.set(b.subarray(o, o + n), at); else buffer.fill(0, at, at + n);
		p += n;
	}
	return Math.max(0, end - position);
}
function schreib(stream, buffer, offset, length, position) {
	if (off) return length;                   /* wird gerade abgeschaltet: nichts mehr annehmen */
	for (let p = position; p < position + length;) {
		const i = Math.floor(p / BS), o = p % BS, n = Math.min(BS - o, position + length - p), at = offset + p - position;
		let b = blocks.get(i);
		if (!b) blocks.set(i, b = new Uint8Array(BS));
		b.set(buffer.subarray(at, at + n), o);
		disk.dirty.set(i, b.slice());
		p += n;
	}
	disk.flush();
	return length;
}

/* o: { id, key, ram, mem, cpus, font, cmdline, say(text), title(text), zeile(text), alt(event) -> von der Seite genommen,
 *      frame(rahmen) und mac: das Netz, fehlt frame, hat die VM keins } */
window.start = async o => {
	const el = document.getElementById("t");
	term = new Terminal({ cursorBlink: true, fontFamily: o.font, fontSize: 16, scrollback: 5000, theme: colors });
	const fit = new FitAddon.FitAddon();
	term.loadAddon(fit);
	term.open(el);
	fit.fit();
	new ResizeObserver(() => fit.fit()).observe(el);
	term.onTitleChange(o.title);
	/* Was die VM der Seite sagt (Werte fuer die Anzeige, exit), kommt als Steuerzeichen mit: glappa-linux64 stat, login */
	term.parser.registerOscHandler(7771, t => { o.zeile(t); return true; });
	/* Alt-Tasten (Alt+1 bis 9, Alt+P ...) gehoeren der Fensterverwaltung der Seite */
	addEventListener("keydown", e => { if (e.altKey && !e.ctrlKey && o.alt(e)) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
	addEventListener("keyup", e => { if (e.key === "Alt") e.preventDefault(); }, true);   /* sonst klappt Firefox seine Menueleiste auf */
	const { master, slave } = openpty();
	term.loadAddon(master);
	const cpus = o.cpus || 1;
	term.write(`\x1b[96mGLAPPA BIOS v1.337\x1b[0m  Alpine Linux (x86_64) in QEMU, Speicher ${o.mem} MB, ${cpus} ${cpus > 1 ? "Kerne" : "Kern"}\r\n`);

	disk = await UserDisk.open(o.id, undefined, o.key, o.ram);
	disk.say = s => o.say(s, disk.db && !disk.ungezaehlt ? disk.mb : 0);
	size = disk.byteLength;
	if (disk.db) {
		const ks = await done(disk.store().getAllKeys());
		for (let n = 0; n < ks.length; n += 512) {
			zeige(`Lade die Platte … ${Math.round(n / ks.length * 100)} %`);
			const part = ks.slice(n, n + 512), vs = await done(disk.store().getAll(IDBKeyRange.bound(part[0], part[part.length - 1])));
			(await Promise.all(vs.map((v, j) => disk.unseal(part[j], v)))).forEach((v, j) => blocks.set(part[j], v));
		}
		disk.show();
	}
	zeige("Lade QEMU …");
	const [kernel, initrd, ...rom] = await Promise.all([here("../vm64/kernel.bin"), here("../vm64/initrd.bin"), ...ROM.map(here)].map(hole));
	const { default: init } = await import("./out.js");
	zeige("");
	if (o.frame) verlege(o.frame);
	const nic = o.frame ? ["-netdev", "socket,id=netz,connect=" + NETZ.slice(5, -1), "-device", `virtio-net-pci,netdev=netz,mac=${o.mac},romfile=`] : ["-nic", "none"];
	/* Uebersetzter Code (TCG) so viel wie moeglich, aber QEMU hat insgesamt nur 2300 MB (TOTAL_MEMORY im
	 * Bau). Mehrere Kerne: jeder rechnet in einem eigenen Thread (MTTCG), wie im Beispiel von qemu-wasm. */
	const tb = Math.max(128, Math.min(512, 2300 - o.mem - 400)), smp = cpus > 1 ? ["-smp", cpus + ",sockets=" + cpus] : [];
	mod = await init({
		arguments: ["-M", "pc", "-m", o.mem + "M", "-accel", `tcg,tb-size=${tb}${cpus > 1 ? ",thread=multi" : ""}`, ...smp, "-display", "none", "-vga", "none",
			"-serial", "stdio", "-monitor", "none", ...nic, "-L", "/rom",
			"-kernel", "/pack/kernel", "-initrd", "/pack/initrd",
			"-append", `console=ttyS0 quiet ${o.cmdline} glappa.groesse=${term.cols}x${term.rows}`,
			"-drive", "id=platte,file=/platte,format=raw,if=none,cache=unsafe", "-device", "virtio-blk-pci,drive=platte"],
		pty: slave,
		websocket: { url: NETZ },
		printErr: t => console.warn("qemu:", t),
		locateFile: here,
		mainScriptUrlOrBlob: here("out.js"),
		preRun: [m => {
			const FS = m.FS;
			FS.mkdir("/pack");
			FS.mkdir("/rom");
			FS.writeFile("/pack/kernel", kernel);
			FS.writeFile("/pack/initrd", initrd);
			ROM.forEach((n, i) => FS.writeFile("/rom/" + n, rom[i]));
			FS.writeFile("/platte", new Uint8Array(0));
			const node = FS.lookupPath("/platte").node;
			node.usedBytes = size;
			node.stream_ops = { ...node.stream_ops, read: lies, write: schreib };
		}],
	});
	/* aus dem Beispiel von qemu-wasm: sonst wartet poll() auf die Tastatur, obwohl nichts kommt */
	const poll = mod.TTY.stream_ops.poll;
	mod.TTY.stream_ops.poll = (stream, timeout) => slave.readable ? poll.call(mod.TTY.stream_ops, stream, timeout) : (slave.writable ? 4 : 0);
};
window.fokus = () => term && term.focus();
/* Wie getippt, fuer die Knoepfe des Helfers */
window.tippe = s => term && term.input(s, true);
/* Abschalten: QEMU nimmt nichts mehr an, was noch fehlt, kommt auf die Platte. Gibt die Groesse in MB. */
window.stop = async () => {
	off = true;
	if (!disk) return 0;
	while (disk.saving || disk.dirty.size) await disk.flush();
	await disk.zaehle();
	const mb = disk.db ? disk.mb : 0;
	disk.close();
	return mb;
};
