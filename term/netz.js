/* netz.js - die VM ans lokale Netz haengen.
 *
 * Eine Webseite darf selbst nicht lauschen und keine rohen Verbindungen aufbauen. Das
 * erledigt ein kleines Programm auf dem PC (tools/vmnetz.py), mit dem diese Datei ueber
 * EINEN WebSocket spricht. Laeuft es, kommt die VM mit TCP ueberall hin (https, ssh, git),
 * und jeder Port, auf dem in ihr jemand lauscht, ist unter der Adresse des PCs offen.
 * Laeuft es nicht, bleibt alles beim Netz ueber den Browser (fixnet in vm.js).
 *
 * Rahmen: 1 Byte Art, 4 Byte Nummer der Verbindung, Daten. Ungerade Nummern kommen aus der VM.
 */
import { apps } from "./wm.js";
import { t } from "./sprache.js";

const OPEN = 1, DATA = 2, ACK = 3, CLOSE = 4, LISTEN = 5, SHUT = 6;
const local = /^(localhost|127\.0\.0\.1)$/.test(location.hostname);
const base = local ? location.origin + "/netz" : "http://localhost:8087/netz";
/* Auf der echten Seite nur auf Wunsch fragen: der Browser will dafuer eine Erlaubnis vom Besucher */
const wanted = () => localStorage.getItem("glappaNetz") ?? (local ? "1" : "0");

/* Den DNS-Anschluss des Emulators auf das Hilfsprogramm umbiegen (er kennt nur https-Server) */
const DNS = "vm.invalid", real = window.fetch;
window.fetch = (url, opt) => String(url).startsWith(`https://${DNS}/`) ? real(base + "/dns", { method: "POST", body: opt.body }) : real(url, opt);

/* Anschluss suchen. null: es gibt keinen, dann geht es ueber den Browser.
 * say bekommt den Text fuer die Leiste, tell die Zeile fuer das Kommando netz in der VM. */
export async function plug(say, tell = () => {}) {
	if (wanted() !== "1") return null;
	const info = await real(base + "/info", { signal: AbortSignal.timeout(1500) }).then(r => r.ok ? r.json() : null).catch(() => null);
	if (!info) return null;
	const ws = new WebSocket(base.replace(/^http/, "ws") + "/tcp");
	ws.binaryType = "arraybuffer";
	if (!await new Promise(r => { ws.onopen = () => r(true); ws.onerror = () => r(false); })) return null;

	const conns = new Map();                  /* Nummer -> { conn, got, acked } */
	let net, next = 1;
	const send = (kind, id, data = new Uint8Array()) => {
		if (ws.readyState !== 1) return;
		const f = new Uint8Array(5 + data.length);
		f[0] = kind;
		new DataView(f.buffer).setUint32(1, id, true);
		f.set(data, 5);
		ws.send(f);
	};
	const u32 = n => new Uint8Array(new Uint32Array([n]).buffer);
	const add = (id, conn) => {
		const c = { conn, got: 0, acked: 0 };
		conns.set(id, c);
		conn.on("data", d => send(DATA, id, d));
		conn.on("shutdown", () => send(SHUT, id));
		conn.on("close", () => { if (conns.delete(id)) send(CLOSE, id); });
		return c;
	};
	/* Erst wenn die VM abgenommen hat, darf mehr kommen, sonst laeuft der Speicher voll */
	const timer = setInterval(() => {
		for (const [id, c] of conns) {
			const taken = c.got - c.conn.send_buffer.length;
			if (taken - c.acked > 32768 || taken > c.acked && taken === c.got) { send(ACK, id, u32(taken - c.acked)); c.acked = taken; }
		}
	}, 20);

	ws.onmessage = e => {
		if (typeof e.data === "string") {     /* Antwort auf LISTEN: welcher Port der VM liegt draussen wo */
			const { ip, ports } = JSON.parse(e.data), list = Object.entries(ports);
			tell([ip, ...list.map(p => p.join(":"))].join(" "));
			return say(t("Netz:") + " " + ip + (list.length ? " Port " + list.map(p => p[1]).join(", ") : ""));
		}
		const f = new Uint8Array(e.data), id = new DataView(e.data).getUint32(1, true), data = f.subarray(5), c = conns.get(id);
		if (f[0] === OPEN) {                  /* jemand im Netz klopft bei der VM an */
			const conn = net.connect(data[0] | data[1] << 8), wait = [], k = add(id, conn);
			k.write = d => wait.push(d);
			conn.on("connect", () => { k.write = null; for (const d of wait) conn.write(d); if (k.end) conn.close(); });
		} else if (!c) return;
		else if (f[0] === DATA) { c.got += data.length; c.write ? c.write(data.slice()) : c.conn.write(data.slice()); }
		else if (f[0] === CLOSE) { if (c.write) c.end = true; else c.conn.close(); if (data[0]) conns.delete(id); }
	};
	const lost = () => { clearInterval(timer); say(""); for (const c of conns.values()) c.conn.close(); conns.clear(); };
	ws.onclose = () => { lost(); say(t("Netz: getrennt")); };

	return {
		device: { dns_method: "doh", doh_server: DNS },
		attach(adapter) {
			net = adapter;
			/* Jede neue TCP-Verbindung der VM. Port 80 hat der Emulator da schon selbst angenommen. */
			net.on_tcp_connection = (conn, packet) => {
				const id = next, host = new TextEncoder().encode(packet.ipv4.dest.join("."));
				next += 2;
				add(id, conn);
				if (conn.state !== "established") conn.accept();
				send(OPEN, id, new Uint8Array([conn.sport & 255, conn.sport >> 8, ...host]));
			};
			send(LISTEN, 0);
		},
		ports(list) { send(LISTEN, 0, new Uint8Array(new Uint16Array(list).buffer)); },
		close() { ws.onclose = null; lost(); ws.close(); },
	};
}

apps["vm-netz"] = async () => {
	const on = wanted() === "1" && await real(base + "/info", { signal: AbortSignal.timeout(1500) }).then(r => r.ok).catch(() => false);
	if (on) {
		if (!confirm(t("Deine VM hängt am lokalen Netz. Andere Geräte erreichen die Dienste, die in ihr laufen. Abschalten?"))) return;
		localStorage.setItem("glappaNetz", "0");
	} else {
		localStorage.setItem("glappaNetz", "1");
		const ok = await real(base + "/info").then(r => r.ok).catch(() => false);
		if (!ok) return alert(t("Dafür muss auf deinem PC ein kleines Programm laufen, eine Webseite allein darf das nicht:\n\n"
			+ "1. vmnetz.py und vmturbo.py herunterladen: github.com/glappa/glappa-site, Ordner tools\n2. Starten: python vmnetz.py\n3. VM aus- und wieder einschalten\n\nMit QEMU auf dem PC gibt es dann auch die schnellen VMs (Neue VM)."));
	}
	alert(t("Gilt ab dem nächsten Einschalten der VM (Menü: vm-aus, dann Alt+1)."));
};
