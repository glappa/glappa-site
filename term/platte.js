/* platte.js - die Platten der VMs und das Passwort darauf.
 *
 * Base      das Linux von glappa.de, nur lesbar. Liegt in Stuecken unter term/vm/base/,
 *           geholt wird ein Stueck, wenn es gebraucht wird, danach liegt es im Cache.
 *           Alle VMs teilen sich eine.
 * UserDisk  die Platte einer VM. Liegt in IndexedDB, geht also nie ins Netz. Mit Passwort
 *           ist jeder Block verschluesselt, die Wegwerf-VM hat sie nur im RAM.
 */
/* Hinweise fuer die Leiste. Setzt vm.js; platte.js kennt die Fensterverwaltung nicht, damit
 * es auch im Rahmen der 64-Bit-VM laeuft (qemu/vm64.js). */
import { t } from "./sprache.js";

export const melde = { note: () => {} };

export const DISK = 4096;                     /* MB Platte, belegt wird nur, was drin ist */
export const DIR = "term/vm/";
export const BS = 4096;

/* ── Passwort. Die Platte hat einen gewuerfelten Schluessel, das Passwort schliesst
 * nur ihn auf (wie bei LUKS). So laesst es sich aendern, ohne alles neu zu schreiben. ── */
const b64 = b => btoa(String.fromCharCode(...new Uint8Array(b))), unb64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
async function kek(password, salt) {
	const raw = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveKey"]);
	return crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt, iterations: 600000 }, raw, { name: "AES-KW", length: 256 }, false, ["wrapKey", "unwrapKey"]);
}
export async function wrap(password, k) {
	const salt = crypto.getRandomValues(new Uint8Array(16));
	return { salt: b64(salt), key: b64(await crypto.subtle.wrapKey("raw", k, await kek(password, salt), "AES-KW")) };
}
/* extractable: nur fuer das Aendern des Passworts noetig */
export const unwrap = async (password, c, extractable = false) =>
	crypto.subtle.unwrapKey("raw", unb64(c.key), await kek(password, unb64(c.salt)), "AES-KW", "AES-GCM", extractable, ["encrypt", "decrypt"]);
export const newkey = () => crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt", "decrypt"]);

/* ── Dateien holen: einmal laden, dann aus dem Cache (geht auch offline) ── */
let cache = null, version = "";
export async function grab(path, v = "?" + version) {   /* v: sonst mischt der HTTP-Cache alte und neue Fassungen */
	const url = path + v;
	let r = cache && await cache.match(url);
	if (!r) {
		r = await fetch(url);
		if (!r.ok) throw new Error(path + ": HTTP " + r.status);
		if (cache) await cache.put(url, r.clone()).catch(() => {});
	}
	return r.arrayBuffer();
}
let base = null;
export async function openbase() {
	let meta;
	try {
		const r = await fetch(DIR + "base.json", { cache: "no-cache" });
		meta = await r.json();
		localStorage.setItem("glappaVmBase", JSON.stringify(meta));
	} catch (e) {
		meta = JSON.parse(localStorage.getItem("glappaVmBase"));
		if (!meta) throw new Error(t("Das Linux lässt sich nicht laden. Bist du online?"));
	}
	try {
		version = meta.version;
		for (const k of await caches.keys()) if (k.startsWith("glappa-vm-")) await caches.delete(k);
		cache = await caches.open("glappa-vm");
		/* Was diese Fassung nicht mehr braucht, fliegt raus, der Rest bleibt liegen */
		const keep = new Set(meta.names.map(n => n + ".bin"));
		for (const r of await cache.keys()) if (!keep.has(r.url.split("/").pop()) && !r.url.endsWith("?" + version)) await cache.delete(r);
	} catch (e) { cache = null; }             /* privates Fenster: dann eben ohne */
	if (!base || base.meta.version !== meta.version) base = new Base(meta);
	return base;
}

/* ── Platten. v86 erwartet load/get/set und ein paar Nebenfunktionen. ── */
class Disk {
	load() { this.onload(); }
	get_and_cache(at, len, fn) { this.get(at, len, b => { this.first = b.slice(); fn(b); }); }
	get_from_cache(at, len) { return at === 0 && this.first ? this.first.subarray(0, len) : undefined; }
	get_buffer(fn) { fn(); }
	get_state() { return []; }
	set_state() {}
}

class Base extends Disk {
	constructor(meta) {
		super();
		this.byteLength = meta.size;
		this.meta = meta;
		this.got = new Map();
	}
	chunk(i) {
		if (!this.meta.names[i]) return null;
		if (!this.got.has(i)) {
			const p = grab(DIR + "base/" + this.meta.names[i] + ".bin", "").then(z =>
				new Response(new Blob([z]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer()
			).then(b => new Uint8Array(b));
			p.catch(() => this.got.delete(i));
			this.got.set(i, p);
		}
		return this.got.get(i);
	}
	async get(at, len, fn) {
		const out = new Uint8Array(len), n = this.meta.chunk;
		for (let p = at; p < at + len;) {
			const i = Math.floor(p / n), end = Math.min(at + len, (i + 1) * n);
			for (let data, wait = 1; ; wait = Math.min(wait * 2, 30)) {
				try { data = await this.chunk(i); if (data) out.set(data.subarray(p - i * n, end - i * n), p - at); if (wait > 1) melde.note(""); break; }
				catch (e) { melde.note(/404/.test(e.message) ? t("Es gibt eine neue Fassung, bitte F5") : t("Die VM wartet auf das Netz …")); await new Promise(r => setTimeout(r, wait * 1000)); }
			}
			p = end;
		}
		fn(out);
	}
	set(at, data, fn) { fn(); }               /* schreibgeschuetzt eingehaengt */
	async rest() { for (const i in this.meta.names) await this.chunk(i); }
}

export const done = r => new Promise((ok, bad) => {
	r.onsuccess = r.oncomplete = () => ok(r.result);
	r.onerror = r.onabort = () => bad(r.error);
});

/* Bloecke zu 4 KB, Schluessel ist die Blocknummer. Geschriebenes sammelt sich
 * in dirty und geht als EINE Transaktion raus; so bleibt die Reihenfolge der
 * Schreibvorgaenge erhalten, und das Journal von ext4 haelt, was es verspricht. */
export class UserDisk extends Disk {
	/* id: Kennung der VM. Die allererste hat keine, ihre Platte heisst von frueher nur glappa-vm. */
	static async open(id, mb = DISK, key = null, ram = false) {
		const d = new UserDisk();
		d.name = "glappa-vm" + (id && "-" + id);
		d.say = () => {};
		d.key = key;
		d.byteLength = mb * 1048576;
		d.dirty = new Map();
		d.saving = null;
		try {
			if (ram) throw 0;
			const o = indexedDB.open(d.name, 1);
			o.onupgradeneeded = () => { o.result.createObjectStore("disk"); o.result.createObjectStore("cd"); };
			d.db = await done(o);
			/* Nur nachsehen, ob schon etwas da ist. Alle Bloecke zu zaehlen dauert bei 600 MB eine Sekunde (zaehle) */
			d.count = (await done(d.store().getAllKeys(null, 1))).length;
			d.ungezaehlt = d.count > 0;
			d.eis = !!await done(d.store("readonly", "cd").count("eis"));
		} catch (e) { d.db = null; d.count = 0; d.ram = new Map(); }
		return d;
	}
	store(mode = "readonly", name = "disk") { return this.db.transaction(name, mode).objectStore(name); }
	/* Verschluesselt ist ein Block 28 Byte laenger: vorn 12 Byte Zufall, hinten 16 Byte Pruefwert.
	 * An der Laenge sieht man, ob er es ist. Die Blocknummer ist mit versiegelt. */
	async seal(i, v) {
		if (!this.key) return v;
		const iv = crypto.getRandomValues(new Uint8Array(12)), out = new Uint8Array(BS + 28);
		out.set(iv);
		out.set(new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: new Uint32Array([i]) }, this.key, v)), 12);
		return out;
	}
	async unseal(i, v) {
		if (v.length === BS) return v;
		return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: v.subarray(0, 12), additionalData: new Uint32Array([i]) }, this.key, v.subarray(12)));
	}
	/* [[Nummer, Block], …] in EINER Transaktion. Leere Bloecke fehlen einfach. */
	async write(blocks) {
		const put = await Promise.all(Array.from(blocks, async ([i, v]) => [i, v.some(x => x) && await this.seal(i, v)]));
		/* Ein eingefrorener Stand passt nur zu genau dieser Platte: Er geht mit dem ersten Schreiben, in derselben Transaktion */
		const x = this.db.transaction(this.eis ? ["disk", "cd"] : "disk", "readwrite"), s = x.objectStore("disk");
		if (this.eis) x.objectStore("cd").delete("eis");
		for (const [i, v] of put) if (v) s.put(v, i); else s.delete(i);
		await done(x);
		this.eis = false;
	}
	/* Was noch offen liegt, nachtraeglich verschluesseln. Darf abbrechen, der Rest kommt beim naechsten Start. */
	async sealall(show) {
		await this.eisweg();                  /* war noch ohne Passwort */
		const ks = await done(this.store().getAllKeys());
		for (let n = 0; n < ks.length; n += 512) {
			show(n / ks.length);
			const part = ks.slice(n, n + 512), vs = await done(this.store().getAll(IDBKeyRange.bound(part[0], part[part.length - 1])));
			await this.write(part.map((k, j) => [k, vs[j]]).filter(([, v]) => v.length === BS));
		}
	}
	/* ── Eingefroren (kern/rechner.js): der Speicher der VM, gepackt, in Stuecken, mit Passwort verschluesselt wie die Bloecke.
	 * Liegt neben der Platte und gilt, bis sich auf ihr etwas aendert. ── */
	async eisrein(strom) {
		const teile = [], r = strom.pipeThrough(new CompressionStream("gzip")).getReader();
		let n = 0, menge = [], voll = 0;
		const weg = async () => {
			if (!voll) return;
			let b = new Uint8Array(await new Blob(menge).arrayBuffer());
			menge = []; voll = 0;
			if (this.key) {
				const iv = crypto.getRandomValues(new Uint8Array(12)), z = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: new Uint32Array([0xE15, teile.length]) }, this.key, b));
				b = new Uint8Array(12 + z.length);
				b.set(iv);
				b.set(z, 12);
			}
			n += b.length;
			teile.push(b);
		};
		for (let e; !(e = await r.read()).done;) { menge.push(e.value); if ((voll += e.value.length) >= 4 << 20) await weg(); }
		await weg();
		const x = this.db.transaction("cd", "readwrite", { durability: "strict" });   /* erst fertig, wenn es wirklich liegt: danach ist der PC vielleicht aus */
		x.objectStore("cd").put({ zu: !!this.key, teile }, "eis");
		await done(x);
		this.eis = true;
		return n;
	}
	async eisraus() {
		const e = this.eis && await done(this.store("readonly", "cd").get("eis"));
		if (!e) return null;
		let i = 0;
		const roh = new ReadableStream({ pull: async to => {
			if (i === e.teile.length) return to.close();
			const b = e.teile[i];
			to.enqueue(e.zu ? new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: b.subarray(0, 12), additionalData: new Uint32Array([0xE15, i]) }, this.key, b.subarray(12))) : b);
			e.teile[i++] = null;
		} });
		return new Uint8Array(await new Response(roh.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
	}
	async eisweg() { if (this.eis) await done(this.store("readwrite", "cd").delete("eis")); this.eis = false; }
	async get(at, len, fn) {
		const a = Math.floor(at / BS), b = Math.ceil((at + len) / BS);
		const out = new Uint8Array((b - a) * BS);
		const put = (i, v) => out.set(v, (i - a) * BS);
		const miss = [];
		/* erst nachsehen, was noch nicht gespeichert ist, sonst ueberholt uns flush() */
		const fresh = [];
		for (let i = a; i < b; i++) {
			const v = this.dirty.get(i) || (this.saving && this.saving.get(i)) || (this.ram && this.ram.get(i));
			if (v) fresh.push([i, v.slice()]); else miss.push(i);
		}
		if (miss.length && this.db) {
			const s = this.store(), range = IDBKeyRange.bound(miss[0], miss[miss.length - 1]);
			const [ks, vs] = await Promise.all([done(s.getAllKeys(range)), done(s.getAll(range))]);
			(await Promise.all(vs.map((v, n) => this.unseal(ks[n], v)))).forEach((v, n) => put(ks[n], v));
		}
		for (const [i, v] of fresh) put(i, v);
		fn(out.subarray(at - a * BS, at - a * BS + len));
	}
	async set(at, data, fn) {
		const a = Math.floor(at / BS), b = Math.ceil((at + data.length) / BS);
		if (at % BS || data.length % BS) {    /* angeschnittene Bloecke erst lesen */
			const old = await new Promise(r => this.get(a * BS, (b - a) * BS, r));
			old.set(data, at - a * BS);
			data = old;
		}
		for (let i = a; i < b; i++) this.dirty.set(i, data.slice((i - a) * BS, (i - a + 1) * BS));
		this.flush();
		fn();
	}
	async flush() {
		if (this.saving) return this.busy;
		return this.busy = (async () => {
			while (this.dirty.size) {
				this.saving = this.dirty;
				this.dirty = new Map();
				clearTimeout(this.calm);
				if (!this.writing) { this.writing = true; this.show(); }
				if (this.db) {
					try { await this.write(this.saving); }
					catch (e) {               /* Browser-Speicher voll: nichts verwerfen, spaeter nochmal */
						this.full = true;
						for (const [i, v] of this.saving) if (!this.dirty.has(i)) this.dirty.set(i, v);
						this.show();
						await new Promise(r => setTimeout(r, 5000));
						continue;
					}
					this.full = false;
				} else for (const [i, v] of this.saving) this.ram.set(i, v);
			}
			this.saving = null;
			this.zaehlbald();
			/* Erst nach ein paar ruhigen Sekunden "gespeichert", sonst springt die Anzeige
			 * bei jedem Schreibschub hin und her (etwa waehrend eines Downloads) */
			clearTimeout(this.calm);
			this.calm = setTimeout(() => { this.writing = false; this.show(); }, 3000);
			this.show();
		})();
	}
	/* Wie viel belegt ist. Frueher geschah das nach jedem Schreibschub, und jeder Schreibschub der VM wartete darauf */
	async zaehle() {
		clearTimeout(this.zt);
		this.zt = 0;
		if (!this.db) return;
		this.count = await done(this.store().count());
		this.ungezaehlt = false;
		this.show();
	}
	zaehlbald() { if (this.db) this.zt ||= setTimeout(() => this.zaehle().catch(() => {}), 4000); }
	get mb() { return Math.max(1, Math.round(this.count * BS / 1048576)); }
	show() {
		this.say(this.full ? t("Browser-Speicher voll!") : !this.db ? t("wird nicht gespeichert")
			: ((this.ungezaehlt ? "" : this.mb + " MB") + (this.writing ? t(", speichert …") : this.key ? t(" verschlüsselt") : t(" gespeichert"))).replace(/^[, ]+/, ""));
	}
	close() { clearTimeout(this.zt); if (this.db) this.db.close(); this.db = null; }
	async wipe() {
		for (const n of ["disk", "cd"]) await done(this.store("readwrite", n).clear());
		this.close();
		indexedDB.deleteDatabase(this.name);
	}
}
