/* vm.js - deine Rechner: echte PCs, die in diesem Browser laufen (v86).
 *
 * Man kann mehrere haben und mehrere zugleich einschalten. Ihre Uebersicht ist ein Fenster,
 * dort hat jede laufende VM einen Reiter mit ihrer Shell. Ihr Bildschirm bekommt einen
 * eigenen Tag ab 3, oben in der Leiste stehen dann ihr Name und ihr Bild.
 *
 * Die Platten (platte.js):
 *   sda  das Glappa-Linux, nur lesbar, alle teilen es sich
 *   sdb  die Platte der VM. Das Glappa-Linux legt sie ueber sda (overlayfs), eine neue
 *        Fassung laesst eigene Dateien deshalb in Ruhe. Ubuntu und Debian (nur noch alte VMs)
 *        liegen ganz auf sdb, sie leihen sich Kernel und Startskripte (_docker/glappa-linux/).
 *   Bei "Eigenes System" gibt es kein sda, dort startet v86 wie ein leerer PC.
 *
 * Verbindungen: hvc0 ist die Shell, ttyS0 der Draht zu /etc/glappa/ctl, 9p der
 * Austausch-Ordner, der VGA-Schirm der Desktop, das Netz steckt in netz.js.
 *
 * v86 kann nur 32 Bit. Linux 64 Bit (engine: "qemu") laeuft deshalb in QEMU als WebAssembly,
 * in einem eigenen Rahmen (qemu/vm64.html): nur Shell, ohne Desktop, ohne ctl. Alpine Linux (engine: "kern")
 * rechnet gar keinen PC nach: Dort ist der Linux-Kern selbst WebAssembly (kern/vm.html, kern/README.md).
 */
import { TITEL, rahmen, reste, platz, rein, kante, klebt } from "./rahmen.js";
import { sel, alspc, raus, apps, anordnen, anordnung, aussehen, istgross, gleichgross, manage, unmanage, raise, focus, settitle, changed, seen, view, leer, lupe, status, nametag, freetag, popmenu, spawn, hinweis, programme } from "./wm.js";
import { plug } from "./netz.js";
import { st, load } from "./st.js";
import { BS, DISK, DIR, UserDisk, openbase, grab, done, wrap, unwrap, newkey, melde } from "./platte.js";
import { logo, pc, look, guess, bits, sheet as LOGOS } from "./bilder.js";
import * as turbo from "./turbo.js";
import * as ssh from "./ssh.js";
import * as server from "./server.js";
import { fremd, quelle } from "./ton.js";
import { oeffnen as schluessel } from "./schluessel.js";
import "./fang.js";                       /* Strg+W, Strg+T ... und im Vollbild Alt+Tab an die VM (Hilfsprogramm) */
import { t as T, wort, ort } from "./sprache.js";   /* T: hier heissen viele lokale Werte t */

const systems = {
	/* mem: MB Arbeitsspeicher. root: Archiv, das beim ersten Start auf die Platte kommt.
	 * dwm: hat das dwm aus dem Glappa-Linux, dessen Tags hier oben die Desktops 2 bis 8 sind.
	 * weg: steht nicht mehr bei "Neue VM", vorhandene VMs laufen aber weiter. */
	glappa: { name: "Glappa-Linux (32-Bit)", mem: 256, dwm: true, text: "Klein und flott, in ein paar Sekunden da.", merkmal: ["Desktop"] },
	wegwerf: { name: "Wegwerf-VM", logo: "bombe", text: "Linux zum Ausprobieren: Tab zu, alles weg. Zum Surfen nimm „Privat surfen“.", merkmal: ["speichert nichts"] },
	alpine: { name: "Alpine Linux", logo: "alpine", mem: 1024, cpus: 4, engine: "kern", text: "Ein aktuelles 64-Bit-Linux, dessen Kern selbst im Browser läuft. Programme kommen mit apk, auch solche mit Fenster, sogar Firefox und 3D-Spiele. Einfrieren und später genau dort weitermachen geht auch.", merkmal: ["in 1 Sekunde da", "Programmfenster", "Ton und 3D", "ARM64"] },
	linux64: { name: "Alpine Linux (64-Bit)", logo: "alpine", mem: 512, engine: "qemu", weg: true, text: "Alpine in QEMU, mit einem x86-Prozessor. Neu gibt es nur noch das schnelle Alpine Linux.", merkmal: ["nur Shell"] },
	ubuntu: { name: "Ubuntu 18.04", mem: 512, weg: true, text: "Ein ganzes Ubuntu mit apt. Es ist das letzte für 32 Bit, neuere laufen im Browser nicht. Einrichten dauert ein paar Minuten.",
		root: "ubuntu-base/releases/18.04/release/ubuntu-base-18.04.5-base-i386.tar.gz",
		sha: "63c02ec569ddbbafd293bf1cbef139c601b130055aa0f244033e6bdf71ae8bd5" },
	debian: { name: "Debian 12", mem: 512, weg: true, text: "Wie Ubuntu mit apt, aber mit neueren Programmen. Einrichten dauert ein paar Minuten.",
		root: "https://raw.githubusercontent.com/debuerreotype/docker-debian-artifacts/5f9bbfae3e0dd9e478af5c146a5fab5ccf4b44dc/bookworm/slim/oci/blobs/rootfs.tar.gz",
		sha: "1cde02d171534450b668912ef8ef66ab259bfca33204cf933a2860bfd06fe63b" },
	eigenes: { name: "Eigenes System …", logo: "cd", mem: 512, text: "Ein ISO oder Image von dir: Arch, Fedora, NixOS, Windows, FreeDOS, Haiku …", merkmal: ["64 Bit", "32 Bit"] },
	/* Schnell: echtes QEMU auf dem PC des Besuchers (turbo.js, tools/vmturbo.py). 64 Bit, mit Desktop,
	 * echten Kernen und Firefox. quelle: welches Abbild das Hilfsprogramm holt, laden: wie gross es
	 * ungefaehr ist, iso: so faengt sein Name an (liegt es schon auf dem PC, steht das auf der Karte). */
	glappa64: { name: "Glappa-Linux (64-Bit)", logo: "glappa", engine: "turbo", basis: "glappa64", text: "Unser eigenes Linux mit dwm. Privatsphäre ab Werk: Firefox mit uBlock Origin, verschlüsseltes DNS, Tor auf Knopfdruck.", merkmal: ["in 10 Sekunden da", "Desktop", "Firefox", "Tor"] },
	/* Ihr System ist nur lesbar und bei jedem Start frisch (_docker/glappa-privat). fluechtig ist die Vorgabe: alles liegt
	 * in ihrem Arbeitsspeicher. Beim Einrichten geht auch: Dateien und Lesezeichen bleiben, auf einer verschluesselten Platte. */
	privat64: { name: "Privat surfen", logo: "bombe", engine: "turbo", basis: "privat64", fluechtig: true, mem: 4096, cpus: 4, text: "Anonymes Linux mit dem Tor Browser, alles geht nur über Tor. Beim Ausschalten ist alles weg, oder deine Dateien bleiben verschlüsselt liegen. Das suchst du dir aus.", merkmal: ["Tor Browser", "ohne Spuren", "auch mit Speicher"] },
	/* Mini-XP gibt es seit dem 27.12.2026 nicht mehr: neue VMs davon lassen sich nicht anlegen. Wer noch eine hat, behaelt sie und kommt an
	 * seine Dateien. minixp war die selbst gebaute Fassung. */
	minixpfrei: { name: "Mini-XP", logo: "huegel", engine: "turbo", weg: true, basis: "minixpfrei", mem: 3072, cpus: 4 },
	minixp: { name: "Mini-XP", logo: "huegel", engine: "turbo", weg: true, basis: "minixp", mem: 3072, cpus: 4 },
	mint: { name: "Linux Mint", logo: "mint", engine: "turbo", quelle: "mint", laden: "3 GB", iso: "linuxmint-", text: "Bedient sich wie Windows, mit Firefox und Office. Gut für den Anfang." },
	ubuntu64: { name: "Ubuntu", logo: "ubuntu", engine: "turbo", quelle: "ubuntu", laden: "6,5 GB", iso: "ubuntu-", text: "Das bekannteste Linux, mit Firefox und Langzeit-Pflege (LTS)." },
	debian64: { name: "Debian", logo: "debian", engine: "turbo", quelle: "debian", laden: "3,9 GB", iso: "debian-live-", text: "Grundsolide und schlank, mit Xfce-Desktop und Firefox." },
	/* Windows 10 und 11 (Profil windows in vmturbo.py): wie eine gute VM im Virtual Machine Manager, mit TPM 2.0, Secure Boot,
	 * Hyper-V-Optimierungen und virtio. Das ISO laedt jeder selbst bei Microsoft, die Treiber-CD holt das Hilfsprogramm. */
	win64: { name: "Windows", logo: "windows", engine: "turbo", mem: 8192, text: "Windows 10 oder 11 von deinem ISO, mit TPM 2.0, Secure Boot und schnellen Treibern. Auf Linux auch mit eigener Grafikkarte und festen Kernen.", merkmal: ["Spiele-VM", "GPU-Passthrough", "CPU-Pinning"] },
	/* Die Analyse-VM (wie any.run, vmturbo.py analyse_los): Windows 11 Enterprise Evaluation von Microsoft, richtet sich ganz allein
	 * ein (Sysmon, Process Monitor, Agent) und ist dann eine Vorlage: jede Datei laeuft in einer eigenen Wegwerf-VM, die aus dem
	 * sauberen Stand startet und nach dem Beenden geloescht ist (vmturbo.py vorlage_*). Getarnt wie ein gewoehnlicher PC
	 * (vmturbo.py tarnung), Netz normal ueber den PC (Tor laesst sich zuschalten) */
	winanalyse: { name: "Windows-Analyse", logo: "windows", engine: "turbo", quelle: "windows-eval", analyse: true, mem: 16384, cpus: 8,
		text: "Wie any.run: ein Windows 11, das für Programme wie ein gewöhnlicher PC aussieht und sich ganz allein einrichtet. Gib ihm eine Datei: eine frische VM startet in Sekunden, die Datei läuft darin, und du siehst alles, was sie tut, so lange du willst: Prozesse, Dateien, Registry, Netz, jeden Aufruf, und ob sie nach einer VM gesucht hat. Nach dem Beenden ist die VM gelöscht, der Bericht bleibt.",
		merkmal: ["Sandbox", "Bericht", "getarnt"] },
	iso64: { name: "Eigenes System …", logo: "cd", engine: "turbo" },
	/* Eine VM aus dem Virtual Machine Manager (libvirt): sie bleibt dort, libvirt betreibt sie weiter, mit allem, was sie hat
	 * (durchgereichte Karten und Geraete, Pinning, Hugepages, Hooks). Das Hilfsprogramm sagt ihm nur, was es tun soll (vmturbo.py lv_*). */
	libvirt: { name: "Aus dem Virtual Machine Manager", logo: "windows", engine: "turbo", weg: true, text: "Eine VM, die du schon im Virtual Machine Manager hast, mit allen Platten, Grafikkarte und festen Kernen. Sie bleibt auch dort.", merkmal: ["libvirt", "übernehmen"] },
	/* Die eine auf dem Glappa-Server (server.js). Anlegen kann man sie nicht, sie kommt ueber die Secret Page dazu. */
	server: { name: "Server-VM", logo: "ubuntu", engine: "server", weg: true },
};
/* Name, Text und Merkmale in der gewaehlten Sprache (sprache.js), auch gleich nach dem Umschalten */
for (const s of Object.values(systems)) for (const k of ["name", "text", "merkmal"]) if (s[k]) {
	const de = s[k];
	Object.defineProperty(s, k, { enumerable: true, get: () => Array.isArray(de) ? de.map(wort) : k === "text" ? T(de) : wort(de) });
}
const KB = { de: "de", fr: "fr", es: "es", it: "it", pl: "pl", pt: "pt", nl: "us", en: "us" };
const ZONE = { Berlin: "de", Vienna: "de", Busingen: "de", Zurich: "ch", Paris: "fr", Madrid: "es", Rome: "it", Warsaw: "pl", Lisbon: "pt" };
/* Welche Tastatur hat der Mensch? Chromium sagt, was auf den Tasten steht. Firefox nicht, da verraet es die erste
 * Taste, auf der Y, Z, Q oder Ö steht (gemerkt in glappaTastatur). Bis dahin die Sprachen des Browsers, die erste,
 * die nicht Englisch ist, sonst die Zeitzone: viele haben den Browser auf Englisch und trotzdem QWERTZ. */
let belegung = null, gelernt = localStorage.glappaTastatur || null;
navigator.keyboard?.getLayoutMap?.().then(m => {
	const hat = (taste, z) => m.get(taste) === z;
	belegung = hat("KeyY", "z") ? "de" : hat("KeyQ", "a") ? "fr" : hat("Semicolon", "ñ") ? "es" : hat("Semicolon", "ò") ? "it"
		: hat("Semicolon", "ç") ? "pt" : hat("Semicolon", ";") ? "us" : null;
}).catch(() => {});
const sprache = () => navigator.languages.map(l => KB[l.slice(0, 2)]).find(k => k && k !== "us");
const tastatur = () => belegung || gelernt || sprache() || ZONE[Intl.DateTimeFormat().resolvedOptions().timeZone?.replace("Europe/", "")] || "us";
const TASTEN = { KeyY: { z: "de", y: "-" }, KeyZ: { y: "de" }, KeyQ: { a: "fr" }, Semicolon: { "ö": "de", "ñ": "es", "ò": "it", "ç": "pt", m: "fr" } };
addEventListener("keydown", e => {
	let k = !belegung && !e.ctrlKey && !e.altKey && !e.metaKey && TASTEN[e.code]?.[e.key.toLowerCase()];
	if (!k || k === "de" && tastatur() === "ch") return;
	if (k === "-") { if (!["de", "ch"].includes(tastatur())) return; k = sprache() !== "de" && sprache() || "us"; }   /* Y, wo bei QWERTZ das Z ist */
	const war = tastatur();
	if (k !== gelernt) localStorage.glappaTastatur = gelernt = k;
	if (tastatur() !== war) for (const m of on.values()) tasten(m);
}, true);
/* Laeuft die VM schon (oder mit einer anderen Tastatur), stellt ihr X sie jetzt um */
function tasten(m) { if (m.welt?.tastatur) return m.welt.tastatur(m.c.kb || tastatur()); if (m.draht && m.eins && !fern(m.c) && m.kb !== tastatur()) { m.kb = tastatur(); ctl(m, "prog setxkbmap " + m.kb); } }
turbo.frag();                                 /* frueh fragen, ob das Hilfsprogramm da ist: schnelle VMs */
melde.note = text => status("note", text);

/* ── Welche VMs gibt es? ──
 * c: { id, name, os, disk }, mit Passwort dazu { salt, key }, und offen: true, solange noch
 * nicht alle Bloecke verschluesselt sind. logo oder bild: das Icon. mb: zuletzt belegt.
 * fluechtig: true ist die Wegwerf-VM, sie steht nur in all und nirgends im Speicher.
 * Geschrieben wird immer nur der eine Eintrag: ein zweiter Tab hat vielleicht auch gerade
 * eine VM angelegt, und ohne ihren Schluessel waere deren Platte verloren. */
const LIST = "glappaVms", LAST = "glappaVmZuletzt";
const on = new Map();                         /* id -> laufende Maschine m */
const keys = new Map();                       /* id -> Schluessel der Platte, nur solange sie laeuft */
const geheimnisse = new Map();                /* id -> Passwort der Platte einer schnellen VM, nur im Speicher dieser Seite */
const erstkonto = new Map();                  /* id -> Benutzer fuer Glappa-Linux (64-Bit), bis zu ihrem ersten Start */
const laden = new Map();                      /* id -> Schnappschuss mit Arbeitsspeicher, mit dem sie beim naechsten Start weitermacht */
/* Seit Dezember 2026 steht im Namen, wie viele Bit: so weiss man gleich, was die 64 heisst */
const NEUNAME = { glappa: [/^Glappa-Linux( \d+)?$/, "Glappa-Linux (32-Bit)"], glappa64: [/^Glappa-Linux 64( \d+)?$/, "Glappa-Linux (64-Bit)"], linux64: [/^Linux 64 Bit( \d+)?$/, "Alpine Linux (64-Bit)"], alpine: [/^Alpine Linux \(sofort da\)( \d+)?$/, "Alpine Linux"] };
const umbenannt = c => { const [alt, neu] = NEUNAME[c.os] || []; return alt?.test(c.name) ? { ...c, name: c.name.replace(alt, neu + "$1") } : c; };
const stored = () => JSON.parse(localStorage.getItem(LIST) || "[]").map(umbenannt);
let all = [], curid = localStorage.getItem(LAST);
function refresh() { all = [...stored().map(c => on.has(c.id) ? on.get(c.id).c : c), ...all.filter(c => c.fluechtig)]; }
function write(list) { localStorage.setItem(LIST, JSON.stringify(list)); refresh(); }
function keep(c) {
	if (c.fluechtig) { if (!all.includes(c)) all.push(c); return; }
	const list = stored(), i = list.findIndex(x => x.id === c.id);
	list[i < 0 ? list.length : i] = c;
	write(list);
}
function forget(c) { all = all.filter(x => x !== c); if (!c.fluechtig) write(stored().filter(x => x.id !== c.id)); }
/* Bis Dezember 2026 gab es nur eine VM. Sie behaelt ihre Platte und hat deshalb die leere Kennung. */
const before = localStorage.getItem("glappaVm");
if (before) {
	const c = JSON.parse(before);
	if (systems[c.os] && !stored().some(x => x.id === "")) keep({ id: "", name: systems[c.os].name.replace(" …", ""), ...(c.os === "eigenes" && { logo: "cd" }), ...c });
	localStorage.removeItem("glappaVm");
}
/* Die Server-VM steht dabei, sobald ihr Passwort auf der Secret Page einmal eingegeben ist, bis man sich abmeldet */
function mitserver() {
	const da = stored().find(x => x.os === "server");
	if (server.frei() && !da) keep({ id: "server", name: "Server-VM", os: "server", logo: "ubuntu" });
	else if (!server.frei() && da) write(stored().filter(x => x !== da && x.os !== "server"));
	else refresh();
}
mitserver();
addEventListener("storage", e => { if (e.key === LIST || e.key === "glappaServer") { mitserver(); serverapps(); draw(); leer.fill(); } });

const newid = () => Date.now().toString(36);
const newname = n => { for (let i = 1; ; i++) { const x = i > 1 ? n + " " + i : n; if (!all.some(c => c.name === x)) return x; } };
/* Das Hilfsprogramm fragen. Liegen auf dem PC VMs, die hier noch fehlen (in einem anderen Browser angelegt oder unter
 * einer anderen Adresse dieser Seite), stehen sie ab dann auch hier. */
const KARTE = ["name", "os", "disk", "mem", "cpus", "logo", "iso", "diskette", "xp", "bit", "verschluesselt", "ports", "gpu", "hw", "notiz", "libvirt", "ssh", "internet", "tor", "edition", "ablage", "tasten", "schirm"];
const lv = c => c.os === "libvirt";           /* aus dem Virtual Machine Manager: libvirt betreibt sie */
async function pcfrag() {
	const i = await turbo.frag();
	let neu = false;
	for (const [id, k] of Object.entries(i?.karten || {})) {
		if (all.some(c => c.id === id) || systems[k.os]?.engine !== "turbo") continue;
		const c = { id };
		for (const n of KARTE) if (k[n] !== undefined) c[n] = k[n];
		keep({ ...c, name: newname(String(k.name || systems[k.os].name).slice(0, 30)) });
		neu = true;
	}
	/* Von selbst hierher gekommen (lv_alle), und im Virtual Machine Manager gibt es sie nicht mehr */
	if (i?.karten && i.libvirt) for (const c of all.filter(c => lv(c) && c.libvirt?.auto && !i.karten[c.id] && !on.has(c.id))) { forget(c); neu = true; }
	if (neu) { draw(); leer.fill(); }
	neuessystem(i);
	return i;
}
/* Privat surfen laeuft noch mit dem alten System, waehrend das Hilfsprogramm ein neueres geholt hat (es kommt im Hintergrund): einmal sagen */
const gesagt = new Set();
function neuessystem(i) {
	for (const [id, l] of Object.entries(i?.laufen || {})) {
		const c = all.find(x => x.id === id), m = on.get(id), da = c && i.basen?.[systems[c.os]?.basis];
		if (!m?.ready || !privat(c) || !l.stand || !da || l.stand === da || gesagt.has(id + da)) continue;
		gesagt.add(id + da);
		hinweis(T`Für „${c.name}“ liegt jetzt ein neueres System bereit. Einmal aus- und wieder einschalten, dann ist es drin.`, [T("Jetzt neu starten"), async () => { const at = m.home; await stop(m); open(c, at); }]);
	}
}
/* Um welche VM es gerade geht: die zuletzt benutzte, sonst die einzige */
const cur = () => all.find(c => c.id === curid) || (all.length === 1 ? all[0] : null);
const live = () => { const c = cur(); return c && on.get(c.id); };
function setcur(c) {
	if (curid !== c.id) { curid = c.id; if (!c.fluechtig) localStorage.setItem(LAST, c.id); }
	bar();
}
function bar() {
	const m = live();
	status("vm", m && m.text ? m.c.name + ": " + m.text : "");
	status("netz", m && m.netz || "");
}
function say(m, text) {
	m.text = text;
	if (live() === m) bar();
	const z = win && win.list.querySelector(`[data-id="${m.c.id}"] .zustand`);
	if (z) zahlen(m.c);
}
const turbine = c => systems[c.os].engine === "turbo";
const imrahmen = c => ["qemu", "kern"].includes(systems[c.os].engine);   /* rechnet im Browser in einem eigenen Rahmen */
const fern = c => c.os === "server";
const kern = c => systems[c.os]?.engine === "kern";   /* Alpine Linux: laesst sich einfrieren, c.eis: so liegt sie da */
const wirt = c => fern(c) ? server : turbo;   /* wo Bild, Draht und Dateien herkommen */
const privat = c => c.os === "privat64";      /* nur ueber Tor, nimmt und gibt nichts */
const kiosk = c => privat(c) && c.fluechtig;  /* dazu: nur der Tor Browser, ist er zu, geht sie aus */
/* Welche Hardware eine schnelle VM bekommt (vmturbo.py): neue Linux virtio, Windows 10/11 (win64) virtio mit TPM, Secure Boot
 * und Treiber-CD, aeltere Windows-VMs SATA und e1000 (so wurden sie installiert, dabei bleibt es), alles mit 32 Bit einen alten PC mit IDE.
 * Windows XP und Server 2003 mit 64 Bit (c.xp) auch: auf dem Q35 bleibt ihr Setup mit STOP 0xA5 stehen, SATA und USB 3 kennen sie nicht */
const profil = c => lv(c) ? "libvirt" : c.os === "win64" || c.os === "winanalyse" ? "windows" : c.bit === 32 ? "alt" : c.xp ? "alt64" : (c.logo || systems[c.os].logo) === "windows" ? "kompatibel" : "linux";
/* Windows, das noch nichts von TPM und Secure Boot weiss: das bleibt beim Eigenen System */
const ALTWIN = /xp|vista|win(dows)?[ _.-]?(7|8(?!\d)|nt)|(^|\D)200[038](\D|$)/i;
/* Zwischenablage. Eine VM ohne spice-vdagent kennt keine gemeinsame, altes Windows (XP, 98 ...) hat nie eines: dort ist sie von Haus aus
 * eine Einbahnstrasse, Strg+V tippt den Text vom PC hinein, und heraus kommt nichts (turbo.js ablage). c.ablage: "einweg" oder
 * "gemeinsam", c.tasten: die Tastatur, die das System in der VM eingestellt hat. XP mit 64 Bit gibt es nur auf Englisch */
const winvm = c => !!c.xp || (c.logo || systems[c.os].logo) === "windows";
const einwegan = c => turbine(c) && !fern(c) && !systems[c.os].analyse && (c.ablage || (["alt", "alt64"].includes(profil(c)) && winvm(c) ? "einweg" : "")) === "einweg";
const vmtasten = c => c.tasten || (!c.xp && tastatur() === "de" ? "de" : "us");
/* XP und Server 2003, dem Namen nach. Sicher sagt es das Hilfsprogramm, das in die ISO hineinsieht (info.xp: { Datei: 32 oder 64 }) */
const XPWIN = /windows.?xp|win.?xp|(^|[^a-z])xp([^a-z]|$)|(^|\D)2003(\D|$)/i;
/* Was das Hilfsprogramm dem Profil "kompatibel" dafuer anders bauen soll (c.hw geht vor) */
const XPHW = { chip: "pc", bus: "ide", usb: "ehci", soundkarte: "ac97" };   /* ehci: USB 2, sonst meldet sich die Maus nur 125-mal je Sekunde */
/* Eine VM, auf der noch nichts installiert ist und in der eine XP-CD liegt: ab jetzt der passende PC. Ist schon etwas drauf, bleibt ihre Hardware */
function xpmerken(c, i) {
	if (c.os !== "iso64" || c.xp || !c.iso || i.laufen?.[c.id] || i.platten?.[c.id] > 64) return;
	const bit = i.xp ? i.xp[c.iso] : XPWIN.test(c.iso) && (c.logo === "windows") && (c.bit || 64);
	if (!bit || bit === 32 && c.bit === 32) return;
	c.bit = bit;
	if (bit === 64) c.xp = true;
	keep(c);
}
const state = c => {
	const m = on.get(c.id), x = m?.mess;
	if (m) return (m.eis ? T("eingefroren") : T("an")) + (m.home != null ? " · Desktop " + (m.home + 1) : m.welt?.zahl?.() ? fensterzahl(m.welt.zahl()) : T(" · nur Shell")) + (m.zu ? T(" · Shell zu") : "") + (x && !m.eis ? " · " + dauer(x.seit) : "");
	if (fern(c)) return T("aus") + (server.jetzt?.an ? T(" (läuft noch)") : "") + T(" · auf dem Server · 🔒");
	return (c.eis ? T("eingefroren") : T("aus")) + (turbine(c) && turbo.jetzt?.laufen?.[c.id] ? T(" (läuft noch)") : lv(c) ? " · libvirt" : turbine(c) ? T(" · auf deinem PC") : T(" · im Browser")) + (c.key || c.verschluesselt ? " · 🔒" : "");
};
const fensterzahl = n => n > 1 ? T` · ${n} Fenster` : T(" · 1 Fenster");
let torfrage = 0;
/* Fuer die Symbole in der Leiste (symbole.js): die VMs, die laufen, zuerst die, die man gerade ansieht */
export function laufende() {
	const da = m => (sel === m.desk ? 4 : 0) + (m.desk?.tags & seen() ? 2 : 0) + (m.c.id === curid ? 1 : 0);
	return [...on.values()].filter(m => m.ready).sort((a, b) => da(b) - da(a)).map(m => {
		const { c } = m, t = Object.fromEntries((m.werte || "").split("|").map(z => z.trim()).filter(Boolean).map(z => [z.split(" ")[0], z])), x = m.mess, nur = k => t[k]?.slice(k.length + 1), pcnetz = turbine(c);
		const nz = x?.netz;                   /* Datenverkehr, gezaehlt vom Hilfsprogramm (vmturbo.py zaehlen) */
		/* Die Server-VM: Tor (Vorgabe) oder direkt, das waehlt man, und es weiss nur shellgate. Ihre eigene Statuszeile sagt
		 * immer "Tor an" (shellvm/root/etc/glappa/draht), darum zaehlt bei ihr t.Tor nicht. */
		const sertor = fern(c) && server.jetzt?.tor !== false;
		/* Glappa-Linux (64-Bit) schaltet selbst zwischen Tor und direkt (torweg), sobald seine Grundplatte das kann: dann hat es
		 * beim Verbinden gesagt, was gilt (m.torweg). Die anderen schnellen VMs ueber ihren Tor-Router (st: wie weit Tor dort ist) */
		const tw = typeof m.torweg === "boolean", st = torhelfer(c) ? turbo.jetzt?.laufen?.[c.id]?.tor : undefined, ht = st != null;
		if (ht && st >= 0 && st < 100 && Date.now() - torfrage > 2000) { torfrage = Date.now(); turbo.frag(); }   /* bis Tor verbunden ist, oefter nachsehen */
		return { id: c.id, name: c.name, logo: () => logo(c), netz: !m.netzaus, tor: privat(c) || (fern(c) ? sertor : tw ? m.torweg : torhelfer(c) ? ht : !!t.Tor), verkehr: nz ? nz.ab_s + nz.auf_s : 0,
			ueber: fern(c) ? "server" : "pc",
			weg: privat(c) ? T("nur über Tor") : fern(c) ? (sertor ? T("über Tor (anonym)") : T("direkt über den Glappa-Server (WAN, nicht anonym)"))
				: tw && m.torweg || ht ? T("über deinen PC, alles über Tor (anonym)") + (st < 0 ? T(" · der Tor-Router ist gestört") : ht && st < 100 ? T` · Tor verbindet … ${st} %` : "")
				: pcnetz || m.lan ? T("über deinen PC") + (m.netz ? ", " + m.netz.replace(T("Netz: "), "") : "") : T("über den Browser, nur Webseiten"),
			werte: { cpu: nur("CPU") || x && x.cpu + " %", ram: nur("RAM") || x && `${zahl(x.ram / 1024, 1)}/${zahl((c.mem || ram(c)) / 1024, 1)} GB`,
				netz: nz ? `↓ ${tempo(nz.ab_s)} · ↑ ${tempo(nz.auf_s)}` : t["↓"], summe: nz ? T`seit dem Start ↓ ${menge(nz.ab)} · ↑ ${menge(nz.auf)}` : t["Σ"], platte: nur(T("Platte")) },
			bearbeiten: hier(() => edit(c)), ports: pcnetz && !privat(c) ? hier(() => edit(c)) : undefined,
			async schalte(an) {
				try { if (pcnetz || fern(c)) await wirt(c).netz(c.id, an); } catch (e) { return e.message; }
				m.netzaus = !an;
			},
			/* Tor oder direkt: die Server-VM ueber den Glappa-Server, alle schnellen VMs ueber deinen PC (torschalte). Privat surfen
			 * ist immer Tor */
			waehle: fern(c) ? async tor => { try { await server.weg(c.id, tor); } catch (e) { return e.message; } }
				: tw || torhelfer(c) && (turbo.jetzt?.werkzeuge || 0) >= 13 ? tor => torschalte(c, tor) : undefined };
	});
}
/* ── Tor oder direkt (WAN), fuer jede VM, die es kann. Wer es macht, haengt an der VM:
 *  - Server-VM: shellgate (server.weg). Privat surfen: immer Tor.
 *  - Glappa-Linux (64-Bit): in ihr selbst (/etc/glappa/torweg ueber den Draht), m.torweg sagt, was gilt.
 *  - jede andere schnelle VM (Mint, Ubuntu, Debian, Windows, eigene ISOs): ihr eigener Tor-Router, den das Hilfsprogramm daneben
 *    startet (vmturbo.py torweg_an). Die VM braucht dafuer nichts, sie merkt nicht einmal das Umschalten.
 *  - VMs im Browser und aus dem Virtual Machine Manager: nicht (vor ihnen steht kein Filter des Hilfsprogramms).
 * c.tor merkt sich die Wahl je VM: sie gilt beim Start und sofort, wenn die VM laeuft. ── */
const torselbst = c => c.os === "glappa64";
const istxp = os => os === "minixp" || os === "minixpfrei";
const torhelfer = c => turbine(c) && !privat(c) && !lv(c) && !torselbst(c);
const torist = c => {
	const m = on.get(c.id);
	if (torselbst(c) && typeof m?.torweg === "boolean") return m.torweg;
	if (torhelfer(c) && m && turbo.jetzt?.laufen?.[c.id]) return turbo.jetzt.laufen[c.id].tor != null;
	return !!c.tor;
};
/* Umschalten: liefert nichts, wenn es geklappt hat (oder die VM aus ist: dann beim naechsten Start), sonst was schiefging */
async function torschalte(c, an) {
	const m = on.get(c.id);
	c.tor = an;
	keep(c);
	if (!m?.ready) return "";
	if (torselbst(c)) return typeof m.torweg === "boolean" ? torweg(m, an) : T("Das kann diese VM erst nach dem nächsten Start (mit der neuen Grundplatte).");
	if ((turbo.jetzt?.werkzeuge || 0) < 13) return T("Dafür braucht es die neue Fassung des Hilfsprogramms (Neue VM, dort steht, wie).");
	if (an && !turbo.jetzt?.torweg) { try { if (!await turbo.hole("torweg", () => {}, () => false)) return T("Der Tor-Router ließ sich nicht laden."); } catch (e) { return e.message; } }
	const r = await turbo.schick("tor", { id: c.id, an });
	await turbo.frag();
	return r.fehler || "";
}
/* Glappa-Linux (64-Bit): die ganze VM ueber Tor oder direkt (/etc/glappa/torweg in der VM, ueber den Draht). Wartet auf ihre
 * Antwort ("torweg an|aus|fehler"), liefert nichts, wenn es geklappt hat, sonst was schiefging. */
function torweg(m, an) {
	return new Promise(ok => {
		const zeit = setTimeout(() => { m.torwarte = null; ok(T("Die VM hat nicht geantwortet. Läuft sie noch?")); }, 20000);
		m.torwarte = r => { clearTimeout(zeit); ok(r === (an ? "an" : "aus") ? "" : T("Umschalten ging in der VM nicht.")); };
		ctl(m, "torweg " + (an ? "an" : "aus"));
	});
}
/* Datenverkehr lesbar: Tempo in Bit je Sekunde (wie bei Internetanschluessen) mit Bytes je Sekunde dahinter, Mengen in Bytes */
const tempo = b => { const bit = b * 8, [n, e] = bit >= 1e9 ? [bit / 1e9, "Gbit/s"] : bit >= 1e6 ? [bit / 1e6, "Mbit/s"] : bit >= 1e3 ? [bit / 1e3, "kbit/s"] : [bit, "bit/s"];
	return zahl(n, n >= 100 || e === "bit/s" ? 0 : 1) + " " + e + (b >= 1000 ? ` (${menge(b)}/s)` : ""); };
const menge = b => { const [n, e] = b >= 1e9 ? [b / 1e9, "GB"] : b >= 1e6 ? [b / 1e6, "MB"] : b >= 1e3 ? [b / 1e3, "kB"] : [b, "Bytes"]; return zahl(n, n >= 100 || e === "Bytes" ? 0 : 1) + " " + e; };
/* VM im Browser: ihr Netzwerkkabel. Ist es gezogen (Symbol "Internet"), kommt nichts mehr aus ihr heraus. */
function kabel(m, net) { const raus = net.send; net.send = function (d) { if (!m.netzaus) return raus.call(this, d); }; }
/* Was in ihr steckt, auf einen Blick: Kerne, Arbeitsspeicher, Platte. Ist sie an, steht davor, was sie gerade davon
 * braucht (m.mess, von messen() oder aus der VM selbst, stats()). */
function daten(c) {
	const m = on.get(c.id), x = m?.mess, i = turbo.jetzt?.kerne ? turbo.jetzt : null, t = turbine(c), f = fern(c) && (server.jetzt || {});
	const k = f ? f.cpus : t ? c.cpus || i && turbo.kerne(i) : kerne(c), r = f ? f.mem : t ? c.mem || i && turbo.speicher(i) : ram(c), p = t ? i?.platten?.[c.id] : m?.disk?.db ? m.disk.mb : c.mb;
	return [["CPU", !k ? "–" : x ? T`${x.cpu} % von ${k} ${k > 1 ? T("Kernen") : T("Kern")}` : k + (k > 1 ? T(" Kerne") : T(" Kern"))],
		["RAM", !r ? "–" : x ? (r >= 1024 ? zahl(Math.min(x.ram, r) / 1024, 1) : x.ram) + " von " + mb(r) : mb(r)],
		lv(c) ? ["Platten", c.disk ? mb(c.disk) : "–"] : [T("Daten"), c.fluechtig ? T("nichts bleibt") : p === undefined ? "–" : mb(p) + (f ? "" : T(" von ") + mb(c.disk || 65536))]];
}
/* Nur die Zahlen einer Karte, ohne die Uebersicht neu zu bauen */
function zahlen(c) {
	const r = win?.list.querySelector(`[data-id="${c.id}"]`);
	if (!r) return;
	r.querySelector(".zustand").textContent = state(c);
	r.querySelector(".daten").replaceChildren(...daten(c).flatMap(([k, v]) => [make("dt", "", k), make("dd", "", v)]));
}

/* ── Fenster "vm" (Rechtsklick auf den Hintergrund: VM-Uebersicht): oben die Reiter, darunter die
 * Uebersicht, eine Shell oder ein Blatt. Zu ist es nur unsichtbar, die Shells darin leben weiter. ── */
let win = null, page = null;                  /* page: Kennung der VM, BLATT, oder null fuer die Uebersicht */
const BLATT = Symbol();
const make = (tag, cls, ...kids) => { const e = document.createElement(tag); e.className = cls; e.append(...kids); return e; };
const button = (text, fn, cls = "") => Object.assign(make("button", cls, text), { type: "button", onclick: fn });

function bau() {
	if (win) return;
	const tabs = make("div", "reiter"), body = make("div", "seite"), list = make("div", "vms"), sheet = make("div", "blatt");
	tabs.setAttribute("role", "tablist");
	win = { name: "vm", title: T("Übersicht"), el: make("div", "win vmwin", tabs, body), tabs, body, list, sheet, offen: false,
		focus() {
			const m = on.get(page);
			if (m && m.term && !m.error && !m.locked) return m.term.focus();
			const e = [...body.children].find(x => !x.hidden);
			if (e && !e.contains(document.activeElement)) (e.querySelector("input:not(details:not([open]) *)") || e.querySelector("button"))?.focus();
		},
		options: () => { const c = all.find(c => c.id === page); return [...(c ? menu(c) : [[T("Neue VM"), choose]]), [T("Fenster schließen"), () => win.weg()]]; },
		kill() { const m = on.get(page); if (m) stop(m); else if (page === BLATT) show(null); else win.weg(); },
		weg() { win.offen = false; unmanage(win); win.tags = 0; watch(); },
		on: () => watch(), off: () => watch() };     /* wm ruft das, wenn der Tag sichtbar wird oder verschwindet */
	body.append(list, sheet, ...[...on.values()].filter(m => !fast(m)).map(m => m.el));
	win.el.hidden = true;
	document.getElementById("screen").append(win.el);
	show(page, true);
}
/* Eine schnelle VM hat hier keine Seite, ihr Bildschirm ist ein eigenes Fenster (makefast) */
const fast = m => turbine(m.c) || fern(m.c);
/* id: welche Seite. quiet: nicht oeffnen und nicht hinspringen */
function show(id, quiet) {
	const ziel = on.get(id);
	if (ziel && fast(ziel)) {
		if (win) show(null, true);
		setcur(ziel.c);
		if (quiet) return true;
		view(1 << ziel.home);
		if (ziel.desk?.el.client === ziel.desk) raise(ziel.desk);   /* aus der Uebersicht geoeffnet: vor die Uebersicht, nicht dahinter */
		return;
	}
	page = id;
	bau();
	const m = on.get(id);
	if (m) setcur(m.c);
	if (m && m.zu) { m.zu = false; m.term?.write("\x1bc"); if (m.q) { m.shell = true; m.q.wieder(); } else ctl(m, "auf"); }   /* Reiter wieder auf: neu anmelden */
	win.list.hidden = id !== null;
	win.sheet.hidden = id !== BLATT;
	for (const x of on.values()) if (!fast(x)) x.el.hidden = x !== m;
	draw();
	settitle(win, m ? m.title || m.c.name : id === BLATT ? T("Neue VM") : T("Übersicht"));
	if (!quiet && !win.offen) { win.offen = true; manage(win); }
	else if (!quiet) raise(win);
	watch();
}
function draw() {
	if (!win) return;
	const tab = (id, fn, ...kids) => {
		const b = button("", fn, "tab" + (page === id ? " on" : ""));
		b.setAttribute("role", "tab");
		b.setAttribute("aria-selected", page === id);
		b.append(...kids);
		return b;
	};
	const m = on.get(page);
	win.tabs.replaceChildren(
		tab(null, () => show(null), T("Übersicht")),
		...[...on.values()].filter(x => !x.zu).map(x => {
			const b = tab(x.c.id, () => show(x.c.id), logo(x.c), x.c.name);
			if (fast(x)) b.title = T`Zum Desktop ${x.home + 1}`;
			b.oncontextmenu = e => { e.preventDefault(); popmenu(x.c.name, menu(x.c), e); };
			return b;
		}),
		Object.assign(tab(BLATT, choose, "+"), { title: T("Neue VM") }),
		...(m && m.home != null ? [Object.assign(button(T("Bildschirm ▸ ") + (m.home + 1), () => view(1 << m.home), "zum"), { title: T`Bildschirm von „${m.c.name}“ (Alt+${m.home + 1})` })] : []));
	if (page !== null) return;
	const at = document.activeElement?.closest?.(".rechner")?.dataset.id;
	win.list.replaceChildren(make("h3", "", T("MEINE RECHNER")),
		make("div", "regal", ...all.map(card1), plus()),
		make("p", "", T("Klick auf einen Rechner schaltet ihn ein. Es können mehrere zugleich laufen. Er geht auf dem Desktop auf, auf dem du gerade bist, seine Fenster kannst du oben in der Leiste auf andere ziehen. Diese Übersicht ist ein Fenster wie jedes andere: zu und wieder auf geht sie mit Rechtsklick auf den Hintergrund.")));
	if (at !== undefined) win.list.querySelector(`[data-id="${at}"] button`)?.focus();
	for (const c of all) zahlen(c);
	/* Was die schnellen haben und wie gross sie sind, weiss das Hilfsprogramm */
	if (Date.now() - (draw.gefragt || 0) > 4000) { draw.gefragt = Date.now(); pcfrag().then(() => all.forEach(zahlen)); }
	if (all.some(c => fern(c) && !on.has(c.id)) && Date.now() - (draw.fern || 0) > 4000) { draw.fern = Date.now(); server.frag().then(() => all.forEach(zahlen)); }
	for (const c of all) if (c.mb === undefined && !on.has(c.id) && !c.fluechtig && !turbine(c) && !fern(c)) size(c);
}
async function size(c) { c.mb = 0; const d = await UserDisk.open(c.id); if (d.db) { await d.zaehle(); c.mb = d.mb; } d.close(); if (page === null) draw(); }
function card1(c) {
	const m = on.get(c.id), b = button("", () => systems[c.os].analyse ? analysekarte(c) : open(c), "oeffnen");
	if (systems[c.os].analyse) {              /* eine Datei auf die Karte: gleich das Blatt damit */
		b.ondragover = e => { if (e.dataTransfer?.types?.includes("Files")) { e.preventDefault(); b.classList.add("ueber"); } };
		b.ondragleave = () => b.classList.remove("ueber");
		b.ondrop = e => { e.preventDefault(); b.classList.remove("ueber"); if (e.dataTransfer.files[0]) analysieren(c, e.dataTransfer.files[0]); };
	}
	b.append(pc(c, m), make("b", "", c.name), make("small", "zustand"), make("dl", "daten"));
	const r = make("div", "rechner" + (m ? " an" : ""), b,
		Object.assign(button("⏻", () => m ? stop(m) : open(c), "power"), { title: m ? T("Ausschalten") : c.eis ? T("Auftauen") : T("Einschalten"), ariaLabel: (m ? T("Ausschalten: ") : c.eis ? T("Auftauen: ") : T("Einschalten: ")) + c.name }),
		Object.assign(button("⋮", e => popmenu(c.name, menu(c), e), "mehr"), { title: T("Bearbeiten, umbenennen, sichern, löschen …"), ariaLabel: T("Mehr zu ") + c.name }));
	if (m && kern(c) && !c.fluechtig) r.append(Object.assign(button("❄", () => vereise(m), "frost"), { title: T("Einfrieren: anhalten und speichern. Beim nächsten Einschalten geht es genau dort weiter"), ariaLabel: T("Einfrieren: ") + c.name }));
	r.dataset.id = c.id;
	r.oncontextmenu = e => { e.preventDefault(); popmenu(c.name, menu(c), e); };
	return r;
}
function plus() {
	const b = button("", choose, "oeffnen");
	b.append(pc({ logo: "neu" }, true), make("b", "", T("Neue VM")), make("small", "zustand", T("Linux, Windows 98, dein ISO …")));
	return make("div", "rechner neu", b);
}
function menu(c) {
	const m = on.get(c.id), cd = c.os === "eigenes", t = turbine(c) && !fern(c), bleibt = t && !privat(c) && !c.fluechtig && !lv(c);
	return [
		[m ? T("Öffnen") : c.eis ? T("Auftauen") : T("Einschalten"), () => open(c)],
		...(!m && c.eis ? [[T("Neu starten statt auftauen"), () => auftauweg(c)]] : []),
		...(systems[c.os].analyse ? [[T("Datei oder Link analysieren …"), () => analysieren(c)], [T("Berichte …"), () => berichte(c)]] : []),
		...(c.edition === "pro" && m ? [[T("Windows-Lizenz …"), () => lizenzblatt(m)]] : []),
		...(systems[c.os].analyse ? [[T("Windows neu einrichten …"), () => neueinrichten(c)]] : []),
		...(imrahmen(c) || lv(c) && m && !m.rfb ? [] : [[m ? T("Als PC benutzen (Vollbild)") : T("Als PC starten (Vollbild)"), () => pcmodus(c)]]),
		...(m?.rfb?.mausfangen ? [[T("Maus einfangen (für Spiele)"), () => { view(1 << m.home); m.rfb.mausfangen(); }]] : []),
		[T("Bearbeiten …"), () => edit(c)],
		...(m && m.home != null ? [[T`Bildschirm zeigen (${m.home + 1})`, () => view(1 << m.home)]] : []),
		...(m ? [[T("Ausschalten"), () => stop(m)]] : []),
		...(m && kern(c) && !c.fluechtig ? [[T("Einfrieren"), () => vereise(m)]] : []),
		...(hatcd(c) ? [[hatdisk(c) ? T("CD und Diskette …") : T("CD-Laufwerk …"), () => cdblatt(c)], ...(!m && c.iso ? [[T("Einmal von der CD starten"), () => { voncd.add(c.id); open(c); }]] : [])] : []),
		...(m && nimmt(m) ? [[T("Dateien hineingeben …"), () => waehle1(m)]] : []),
		...(m?.ton ? [[m.ton.stumm ? T("Ton an") : T("Ton aus"), () => m.ton.stumm = !m.ton.stumm]] : []),
		...(bleibt ? [[T("Schnappschüsse …"), () => editfast(c, "Schnappschüsse")]] : []),
		...(bleibt && !m ? [[T("Klonen"), () => klonen(c)]] : []),
		[T("Umbenennen …"), () => rename(c)],
		...(c.fluechtig ? [] : fern(c) ? [[T("Hier abmelden"), () => abmelden(c)]] : lv(c) ? [[T("Aus der Übersicht entfernen …"), () => remove(c)]] : systems[c.os].engine === "turbo" ? [[T("Löschen …"), () => remove(c)]] : [
			...(crypto.subtle ? [[c.key ? T("Passwort ändern …") : T("Mit Passwort verschlüsseln …"), () => passwd(c)]] : []),
			[T("Sichern …"), () => backup(c)],
			...(cd ? [[T("CD oder Diskette einlegen …"), () => insert("", c)], [T("CD auswerfen"), () => eject(c)]] : []),
			[T("Löschen …"), () => remove(c)]]),
		...(m && t && (m.rfb || lv(c) && m.ready) ? [[T("Werkzeuge")],
			[m.eis ? T("Auftauen") : T("Einfrieren"), () => frieren(m)],
			...(m.rfb ? [[T("Text eintippen …"), () => tippen(m)]] : []),
			...(!systems[c.os].basis && !systems[c.os].analyse && !privat(c) && !["kompatibel", "alt64", "libvirt"].includes(profil(c)) && !xpschirm(c) ? [[T("Bildschirm mitwachsen lassen …"), () => mitwachsen(m)]] : []),
			...(turbo.jetzt?.laufen?.[c.id]?.bruecke && !turbo.fern() ? [[T("Direkt auf den Bildschirm (ohne Browser)"), async () => {
				const r = await turbo.schick("direkt", { id: c.id });
				hinweis(r?.ok ? T("Windows XP läuft jetzt direkt auf dem Bildschirm. Strg+Alt drücken und loslassen bringt dich hierher zurück.") : r?.fehler ? T(r.fehler) : T("Das ging nicht."));
			}]] : []),
			...(xpschirm(c) ? [[T("Auflösung …"), () => aufloesung(m)]] : []),
			...(privat(c) ? [] : [[T("Bildschirmfoto"), () => fotografieren(m)], [T("Strg+Alt+Entf senden"), () => werkzeug(m, "cad", T("Strg+Alt+Entf ist angekommen."))],
				[T("Neu starten (Reset)"), () => confirm(T`„${c.name}“ sofort neu starten, ohne Herunterfahren? Was nicht gespeichert ist, ist weg.`) && werkzeug(m, "reset", T("Neu gestartet."))]]),
			[T("Sofort ausschalten"), () => confirm(T`„${c.name}“ sofort ausschalten, wie Stecker ziehen? Was nicht gespeichert ist, ist weg.`) && (m.hart = true, halt(m))]] : []),
	];
}
function rename(c) {
	const i = Object.assign(make("input", ""), { value: c.name, maxLength: 30, ariaLabel: T("Neuer Name") });
	const go = () => { if (setname(c, i.value)) show(on.has(c.id) ? c.id : null); };
	i.onkeydown = e => { if (e.key === "Enter") go(); };
	sheet(T("UMBENENNEN"), T`Wie soll „${c.name}“ heißen? In der Shell steht der Name dann auch im Prompt, nach dem nächsten Einschalten.`,
		make("p", "", i), button(T("Umbenennen"), go), button(T("Zurück"), () => show(null), "leise"));
	i.select();
}
function setname(c, name) {
	const n = name.trim().slice(0, 30), m = on.get(c.id);
	if (!n) return false;
	if (m && m.title === c.name) m.title = n;
	c.name = n;
	keep(c);
	if (m && m.home != null) { beschrifte(); m.desk.title = n; }
	bar();
	return true;
}
/* VM aufmachen: einschalten, wenn noetig, und hinspringen */
function open(c, at) {
	if (!on.has(c.id) && !zugestimmt()) return zustimmen(() => open(c, at));
	if (turbine(c) && !fern(c) && !turbo.jetzt) turbo.wecken();   /* das Hilfsprogramm laeuft nicht: starten lassen, solange der Klick frisch ist */
	if (!on.has(c.id)) herholen();            /* eine Shell im Browser ist ein Reiter in diesem Fenster */
	const m = start(c, at);
	setcur(c);
	m.vorn = Date.now();                      /* man hat sie gerade selbst geoeffnet: ihr Bildschirm kommt nach vorn, sobald er da ist (opendesk) */
	if (c.os === "eigenes") view(1 << m.home); else show(c.id);
	if (later && c.os !== "eigenes") { enter(m, later, ""); later = ""; }
	return m;
}
/* Aus dem Menue gerufen, kommt das Fenster dorthin, wo man gerade ist */
function herholen() { if (win?.offen && !(win.tags & seen())) { win.tags = seen(); changed(); } }   /* ohne changed bliebe es unsichtbar, bis man die Anordnung wechselt */
const hier = fn => (...a) => { herholen(); return fn(...a); };
/* Der Desktop, den man gerade ansieht. Alles, was man startet, VM oder Programm, geht hier auf. */
const jetzt = () => Math.log2(seen() & -seen());
apps["vm-übersicht"] = apps["vm"] = hier(() => show(null));
apps["vm-neu"] = hier(() => choose());
/* Kommandos im Menue (Alt+P) gelten der VM, um die es gerade geht */
const cmd = (name, fn) => apps[name] = hier(() => { const c = cur(); return c ? fn(c) : show(null); });
cmd("vm-passwort", c => passwd(c));
cmd("vm-sichern", c => c.fluechtig ? note(T("Eine Wegwerf-VM lässt sich nicht sichern")) : backup(c));
cmd("vm-löschen", c => remove(c));
cmd("vm-aus", c => on.has(c.id) && stop(on.get(c.id)));
cmd("vm-umbenennen", c => rename(c));
cmd("vm-bearbeiten", c => edit(c));
cmd("vm-cd", c => hatcd(c) ? cdblatt(c) : insert("", c.os === "eigenes" ? c : null));
cmd("vm-cd-raus", c => hatcd(c) ? einlegen1(c, "cd", "") : c.os === "eigenes" && eject(c));
/* Werkzeuge der schnellen VMs */
const schnelle = (fn, aus) => c => { const m = on.get(c.id); return turbine(c) && !fern(c) && (aus || m?.rfb) ? fn(c, m) : note(turbine(c) ? T("Dafür muss sie laufen.") : T("Das geht nur bei VMs auf deinem PC.")); };
const frieren1 = schnelle((c, m) => frieren(m));
cmd("vm-einfrieren", c => !kern(c) ? frieren1(c) : c.fluechtig ? note(T("Eine Wegwerf-VM lässt sich nicht einfrieren")) : on.has(c.id) ? vereise(on.get(c.id)) : note(T("Dafür muss sie laufen.")));
cmd("vm-tippen", schnelle((c, m) => tippen(m)));
cmd("vm-foto", schnelle((c, m) => fotografieren(m)));
/* Die Analyse-VM: die gerade gemeinte, sonst die erste, die laeuft */
apps["vm-analysieren"] = hier(() => {
	const c = cur(), a = c && systems[c.os].analyse ? c : all.find(c => systems[c.os].analyse);
	return a ? analysieren(a) : note(T("Dafür braucht es die Windows-Analyse-VM (Neue VM → Windows-Analyse)."));
});
cmd("vm-schnappschüsse", schnelle(c => editfast(c, "Schnappschüsse"), true));
cmd("vm-klonen", schnelle(c => klonen(c), true));

/* ── Leistung je VM (Bearbeiten …) ──
 * mem: MB Arbeitsspeicher. cpus: Kerne, nur QEMU (jeder rechnet in einem eigenen Thread, MTTCG).
 * anteil: Rechenzeit in Prozent, nur v86. Alle v86-VMs rechnen im selben Thread der Seite, mit
 * weniger Rechenzeit laesst eine VM den anderen und der Seite mehr uebrig. */
/* v86 bleibt mit 2 GB schon im BIOS haengen (getestet), 1,5 GB starten. Wer mehr eingestellt hat, bekommt das Hoechste, was geht. */
const RAM32 = [128, 256, 512, 1024, 1536], RAM64 = [256, 512, 1024, 1536], RAMKERN = [256, 512, 1024, 1536, 2048, 3072, 4096];
const ramwahl = os => systems[os].engine === "kern" ? RAMKERN : systems[os].engine ? RAM64 : RAM32;
const ram = c => Math.min(c.mem || systems[c.os].mem || 256, ramwahl(c.os).at(-1));
const KANN = "Suspending" in WebAssembly;       /* was der eigene Kern braucht (JSPI): Chrome und Edge 137, Firefox 153, Safari 27 */
/* QEMU im Browser bringt mit mehr als 4 Kernen nichts mehr, der eigene Kern von Alpine nimmt bis zu 16. Einer bleibt der Seite */
const maxkerne = os => Math.max(1, Math.min(systems[os]?.engine === "kern" ? 16 : 4, (navigator.hardwareConcurrency || 2) - 1));
const kerne = c => systems[c.os].engine ? Math.min(c.cpus || 1, maxkerne(c.os)) : 1;
/* Nach jedem Rechenschub von v86 entsprechend lange Pause. Liest anteil jedes Mal neu, gilt also sofort. */
function rechenzeit(m) {
	const g = m.emu?.v86;
	if (!g || g.glappaZeit) return;
	const tick = g.do_tick, gib = g.yield;
	let pause = 0;
	g.do_tick = function () {
		const t = performance.now(), p = (m.c.anteil || 100) / 100;
		tick.call(this);
		pause = p < 1 ? (performance.now() - t) * (1 / p - 1) : 0;
	};
	g.yield = function (t, n) { const d = pause; pause = 0; gib.call(this, Math.max(t, d), n); };
	g.glappaZeit = true;
}
/* Wo die Platte auf dem Rechner liegt: im Profilordner des Browsers. Den genauen Pfad verraet
 * der Browser keiner Seite, also der uebliche, je nach Browser und System. */
function ordner() {
	const ua = navigator.userAgent, o = location.origin, win = /Windows/.test(ua), mac = /Mac OS X/.test(ua) && !/Mobile/.test(ua);
	if (/Android|iPhone|iPad/.test(ua)) return T("im Speicher des Browsers auf diesem Gerät");
	const pfad = (s, ...teile) => (s + teile.join("/")).replace(/\//g, win ? "\\" : "/");
	if (/Firefox\//.test(ua))
		return pfad(win ? "%APPDATA%/Mozilla/Firefox/Profiles/<Profil>/" : mac ? "~/Library/Application Support/Firefox/Profiles/<Profil>/" : "~/.mozilla/firefox/<Profil>/",
			"storage", "default", o.replace("://", "+++").replace(/:(\d+)$/, "+$1"), "idb");
	const edge = /Edg\//.test(ua);
	return pfad(win ? (edge ? "%LOCALAPPDATA%/Microsoft/Edge/User Data/Default/" : "%LOCALAPPDATA%/Google/Chrome/User Data/Default/")
		: mac ? (edge ? "~/Library/Application Support/Microsoft Edge/Default/" : "~/Library/Application Support/Google/Chrome/Default/")
		: (edge ? "~/.config/microsoft-edge/Default/" : "~/.config/google-chrome/Default/"),
		"IndexedDB", o.replace("://", "_").replace(/:(\d+)$/, "_$1") + ".indexeddb.leveldb");
}
const mb = n => n >= 1024 ? zahl(n / 1024, n % 1024 ? 1 : 0) + " GB" : n + " MB";
/* Alles ueber eine VM auf einem Blatt, wie die Einstellungen bei VMware: Name, Hardware, Netz, Ort */
/* Bearbeiten fuer die Server-VM: wie viel sie hoechstens bekommt, bestimmt der Server */
async function editfern(c) {
	const m = on.get(c.id), i = await server.frag();
	if (!i) return sheet(T("BEARBEITEN"), T("Der Glappa-Server antwortet nicht, oder deine Anmeldung ist abgelaufen. Schalte die VM ein, dann siehst du, woran es liegt."), button(T("Einschalten"), () => open(c)), button(T("Zurück"), () => show(null), "leise"));
	const wahl = (max, schritt, jetzt, text, label) => {
		const s = Object.assign(make("select", ""), { ariaLabel: label });
		for (const v of new Set([...Array.from({ length: max / schritt }, (_, k) => (k + 1) * schritt), jetzt])) s.append(Object.assign(make("option", "", text(v)), { value: v, selected: v === jetzt }));
		return s;
	};
	const klein = t => make("small", "", t), name = Object.assign(make("input", ""), { value: c.name, maxLength: 30, ariaLabel: T("Name der VM") }), [bildwahl, bildchen] = logowahl(c);
	const mem = wahl(i.maxmem, 512, i.mem, mb, T("Arbeitsspeicher")), cpus = wahl(i.maxcpus, 1, i.cpus, n => n + (n > 1 ? T(" Kerne") : T(" Kern")), T("Prozessorkerne")), msg = make("p", "msg");
	const tor = i.tor !== false, wegwahl = Object.assign(make("select", ""), { ariaLabel: T("Weg ins Internet") });
	wegwahl.append(...[[true, T("über Tor (anonym, empfohlen)")], [false, T("direkt über den Glappa-Server (WAN, nicht anonym)")]].map(([w, text]) => Object.assign(make("option", "", text), { value: w ? "tor" : "direkt", selected: w === tor })));
	const teil = (titel, ...zeilen) => [make("h4", "", titel), make("dl", "", ...zeilen.flatMap(([k, ...v]) => [make("dt", "", k), make("dd", "", ...v)]))];
	const box = make("div", "vmdaten",
		...teil(T("Allgemein"),
			["Name", name], ["Logo", bildwahl, " ", bildchen], ["System", T("Ubuntu LTS mit dwm und LibreWolf")],
			[T("Zustand"), m?.mess ? T("an, seit ") + dauer(m.mess.seit) : i.an ? T("läuft auf dem Server, ohne Bildschirm hier") : T("aus")]),
		...teil("Hardware",
			[T("Arbeitsspeicher"), mem, klein(T` höchstens ${mb(i.maxmem)}, gilt sofort`)],
			[T("Prozessoren"), cpus, klein(T` höchstens ${i.maxcpus}, gilt sofort`)],
			[T("Dateien vom PC"), T("ins Fenster ziehen"), klein(T(" (landen in ~/Downloads, heraus mit: runterladen DATEI), je Datei bis 4 GB"))],
			[T("Zwischenablage"), T("gemeinsam mit dem PC"), klein(T(" Strg+C und Strg+V, im Terminal mit Umschalt. Die VM bekommt deinen Text nur, wenn du einfügst."))]),
		...teil(T("Netzwerk"),
			[T("Ins Internet"), wegwahl, klein(T(" Direkt sehen Webseiten die Adresse des Glappa-Servers, dafür gehen auch Seiten, die Tor sperren (etwa Outlook.com). Gilt sofort."))],
			[T("Anschluss"), T("nur über einen eigenen Container, der Server selbst und private Adressen bleiben gesperrt")], ["DNS", T("verschlüsselt (dnscrypt)")]),
		...teil(T("Speicherort"),
			[T("Wo"), T("auf dem Glappa-Server, hinter dem Passwort")],
			[T("Daten"), T("deine Dateien (~) bleiben immer"), klein(T(" Programme, die du nachinstallierst, auch, bis es eine neue Fassung der VM gibt."))],
			[T("Ausschalten"), T("von selbst, 10 Minuten nachdem du die Seite geschlossen hast")]));
	const speichern = async () => {
		if (!setname(c, name.value)) return name.focus();
		c.logo = bildwahl.value;
		keep(c);
		if (+mem.value !== i.mem || +cpus.value !== i.cpus) try { await server.stelle(+mem.value, +cpus.value); } catch (e) { msg.textContent = e.message; return; }
		if ((wegwahl.value === "tor") !== tor) try { await server.weg(c.id, wegwahl.value === "tor"); } catch (e) { msg.textContent = e.message; return; }
		draw();
		show(m ? c.id : null);
	};
	name.onkeydown = e => { if (e.key === "Enter") speichern(); };
	const neu = async () => {
		if (!confirm(T`„${c.name}“ neu aufsetzen? Alle Dateien und Programme darin werden endgültig gelöscht.`)) return;
		if (m) await stop(m);
		try { await server.neu(); } catch (e) { msg.textContent = e.message; return; }
		delete c.mb;
		keep(c);
		show(null);
		note(T`„${c.name}“ ist leer. Beim nächsten Einschalten fängt sie von vorn an.`);
	};
	sheet(T("BEARBEITEN"), T`„${c.name}“: was in ihr steckt und wo sie liegt.`, box, msg, button(T("Speichern"), speichern), button(T("Neu aufsetzen …"), neu, "leise"), button(T("Zurück"), () => show(m ? c.id : null), "leise"));
}
/* Auf diesem Geraet vergessen. Die VM und ihre Dateien bleiben auf dem Server. */
async function abmelden(c) {
	if (on.has(c.id)) await stop(on.get(c.id));
	await server.abmelden();
	mitserver();
	serverapps();
	show(null, !win?.offen);
	leer.fill();
	note(T("Abgemeldet. Über die Secret Page kommst du wieder hinein."));
}
/* Bearbeiten fuer schnelle VMs: Kerne und Speicher bis an die Grenzen des PCs, die Platte als Datei dort */
/* ── Warum die schnellen VMs gerade nicht gehen: eine Kennung, was es ist, woran es liegt, und Schritte mit Knopf oder Befehl.
 * i: Antwort des Hilfsprogramms (null: keine). null zurueck: alles in Ordnung. ── */
const WERKZEUGE = 45;                         /* so neu muss das Hilfsprogramm sein (vmturbo.py WERKZEUGE) */
const ANALYSE_AB = 22;                        /* die Analyse-VM, wie sie jetzt ist (Vorlage, Wegwerf-VM je Datei, getarnt) */
const analysevorher = new Map();               /* id -> die Datei der letzten Analyse (fuer "Nochmal analysieren" im Bericht) */
const ANALYSE_RAM = 16384;                    /* so viel Arbeitsspeicher bekommt jeder Lauf (Wunsch 2026-12-21: 16 GB) */
const analyseauftrag = new Map();             /* id -> die Datei (oder Adresse), die hinein soll, sobald ihr Lauf gestartet ist */
async function diagnose(i) {
	const win = /Windows/.test(navigator.userAgent), mac = /Mac OS X/.test(navigator.userAgent), war = turbo.war(), klein = t => make("small", "", t);
	/* Startet es gerade mit der neuen Fassung neu, ist es ein paar Sekunden weg: das ist kein Fehler (still: nur ein Hinweis) */
	if (!i && neustartet()) return { k: "H1", still: true, titel: T("Das Hilfsprogramm aktualisiert sich gerade."), ursache: T("Das dauert ein paar Sekunden, deine VMs laufen dabei weiter.") };
	const recht = i ? "granted" : await turbo.erlaubt();
	if (!i && recht === "denied") return { k: "H2", titel: T("Dein Browser verbietet dieser Seite den Zugriff auf das Hilfsprogramm"),
		ursache: T("Die Frage nach dem Zugriff auf Geräte im lokalen Netzwerk wurde einmal abgelehnt. Seitdem lässt der Browser die Seite nicht mehr hin."),
		schritte: [[T("Links neben der Adresse auf das Symbol klicken (Schloss oder Regler).")], [T("Bei „Lokales Netzwerk“ (Chrome, Edge) bzw. „Geräte im lokalen Netzwerk“ (Firefox) auf „Zulassen“ stellen.")],
			[T("Die Seite neu laden:"), button(T("Neu laden"), () => location.reload())]] };
	/* "prompt" heisst nur: gefragt hat der Browser noch nie. Das ist auch so, wenn es hier gar kein Hilfsprogramm gibt. War hier
	 * noch nie eins (war), ist das die Ursache (H0), die Frage des Browsers kommt erst, wenn es laeuft. */
	if (!i && recht === "prompt" && (war || turbo.eingerichtet())) return { k: "H2", titel: T("Dein Browser wartet auf deine Erlaubnis"),
		ursache: T("Das Hilfsprogramm läuft wohl, aber der Browser fragt erst, ob diese Seite es benutzen darf."),
		schritte: [[T("Links neben der Adresse ist eine Frage aufgegangen: auf „Zulassen“ klicken.")], [T("Keine Frage zu sehen? Auf das Symbol links neben der Adresse klicken, dort „Lokales Netzwerk“ (Chrome, Edge) bzw. „Geräte im lokalen Netzwerk“ (Firefox) zulassen.")],
			[T("Kommt gar keine Frage, läuft das Hilfsprogramm vielleicht nicht:"), button(T("Hilfsprogramm starten"), () => turbo.wecken(true), "leise"), klein(T(" oder im Terminal: ")), ...befehl(einbefehl(win, mac).start)]] };
	if (!i && turbo.fern()) return { k: "H4", titel: T("Das Hilfsprogramm auf dem anderen Rechner antwortet nicht"),
		ursache: T`Die Seite fragt ${turbo.helfer()}. Das ist ein SSH-Tunnel zum anderen Rechner: entweder steht er gerade nicht, oder dort läuft das Hilfsprogramm nicht.`,
		schritte: [[T("Den Tunnel auf diesem PC neu aufbauen (Benutzer und Rechner ersetzen):"), ...befehl(`ssh -N -L ${turbo.helfer().split(":").pop()}:localhost:8087 benutzer@rechner`)],
			[T("Auf dem anderen Rechner das Hilfsprogramm starten:"), ...befehl("python3 vmnetz.py")],
			[T("Oder wieder das Hilfsprogramm auf diesem PC benutzen:"), button(T("Dieser PC"), () => turbo.setzehelfer(""), "leise")]] };
	if (!i && !war) return { k: "H0", titel: T("Das Hilfsprogramm ist auf diesem PC noch nicht eingerichtet"),
		ursache: T("Schnelle VMs rechnen in QEMU auf deinem PC. Das startet ein kleines Programm, das hier noch fehlt. Eine Webseite darf es nicht selbst installieren, das geht nur einmal von Hand."),
		schritte: [[(win ? T("In PowerShell (Windows-Taste, „PowerShell“ tippen, Enter)") : mac ? T("Im Terminal") : T("Im Terminal")) + T(" einmal eingeben, das lädt es und richtet es ein:"), ...befehl(einbefehl(win, mac).alles)],
			[T`Dann fragt dein Browser einmal, ob diese Seite auf ${/Firefox/.test(navigator.userAgent) ? T("Geräte im lokalen Netzwerk") : T("Programme auf deinem Gerät")} zugreifen darf: „Zulassen“.`],
			[T("Danach startet es von selbst. Fehlt noch QEMU, steht hier, wie:"), button(T("Schritt für Schritt"), anleitung, "leise")]] };
	const neu = war?.befehl ? war.befehl.replace(/\s+--\S+/g, "") : (win ? "python" : "python3") + " vmnetz.py";
	if (!i) return { k: "H1", titel: T("Das Hilfsprogramm läuft nicht"),
		ursache: turbo.eingerichtet() ? T("Es ist eingerichtet, startet aber gerade nicht von selbst, oder es wurde beendet.") : T("Es ist gerade aus, meist weil der PC neu gestartet wurde. Von selbst startet es noch nicht."),
		schritte: [
			...(turbo.eingerichtet() ? [[T("Starten:"), button(T("Hilfsprogramm starten"), () => turbo.wecken(true)),
				klein(T(" Der Browser fragt beim ersten Mal, ob er „Glappa Hilfsprogramm“ öffnen darf: „Öffnen“ und am besten „Immer erlauben“."))]] : []),
			[(turbo.eingerichtet() ? T("Klappt das nicht: ") : "") + (win ? T("In PowerShell (Windows-Taste, „PowerShell“ tippen, Enter) eingeben:") : T("Im Terminal eingeben:")), ...befehl(neu)],
			...(turbo.eingerichtet() ? [] : [[T("Damit du das nie wieder brauchst, einmal: "), ...befehl(neu + " --einrichten"),
				klein(T(" Danach startet die Seite es selbst, sobald du eine schnelle VM benutzt, und es läuft ab der Anmeldung."))]])] };
	if (i.fehlt) {
		const kvm = /gesperrt/.test(i.hinweis || ""), cmd = (i.hinweis || "").match(/(wsl -u root usermod[^,.]*|sudo usermod -aG kvm \$USER)/)?.[1];
		return kvm ? { k: "K1", titel: T("KVM ist da, aber für dich gesperrt"), ursache: T("Dein Benutzer ist nicht in der Gruppe kvm. Ohne sie rechnet QEMU nachgemacht und sehr langsam."),
			schritte: [[T("Einmal eingeben:"), ...befehl(cmd || "sudo usermod -aG kvm $USER")], [win ? T("Dann WSL neu starten: wsl --shutdown, und das Hilfsprogramm neu starten.") : T("Dann einmal ab- und wieder anmelden.")]] }
			: { k: "Q1", titel: T("QEMU fehlt auf diesem Rechner"), ursache: T("Das Hilfsprogramm läuft, findet aber kein QEMU, mit dem es VMs starten könnte."),
				schritte: [[win ? T("In WSL (dort gibt es KVM, am schnellsten):") : mac ? T("Mit Homebrew:") : T("Installieren:"), ...befehl(win ? "wsl sudo apt install qemu-system-x86 qemu-utils ovmf swtpm" : mac ? "brew install qemu" : "sudo apt install qemu-system-x86 qemu-utils ovmf swtpm")],
					[T("Dann das Hilfsprogramm neu starten.")]] };
	}
	if ((i.werkzeuge || 0) < WERKZEUGE) {
		/* Aeltere Fassungen koennen sich nicht selbst aktualisieren, und neu starten hilft dort nicht: es startet wieder dieselbe Datei */
		if (!i.aktualisieren) return { k: "H3", titel: T("Das Hilfsprogramm ist veraltet"),
			ursache: T("Es läuft noch in einer älteren Fassung, die sich nicht selbst aktualisieren kann. Neu starten hilft nicht, es startet wieder dieselbe Datei."),
			schritte: [[T("Einmal die neue Fassung holen und einrichten, das ersetzt die alte, deine VMs laufen weiter. Danach hält es sich selbst auf dem neuesten Stand:"), ...befehl(einbefehl(win, mac).alles)]] };
		/* Es kann es: gleich anstossen, ohne dass jemand etwas tun muss. Solange es laeuft, ist das kein Fehler, nur ein Hinweis */
		aktualisiere();
		const hand = [T("Oder die neue Fassung von Hand holen, das ersetzt die alte:"), ...befehl(einbefehl(win, mac).alles)];
		if (neufassung.fehler) return { k: "H3", titel: T("Das Hilfsprogramm konnte sich nicht aktualisieren"), ursache: neufassung.fehler,
			schritte: [[T("Es versucht es in ein paar Minuten von selbst wieder. Gleich jetzt:"), button(T("Nochmal versuchen"), () => aktualisiere(true))], hand] };
		/* Geholt, aber nicht neu gestartet: so ging es unter Windows bis Fassung 10 (vmturbo.py neu_starten). Die neue liegt schon auf
		 * der Platte; ueber den Link gestartet, loest sie die alte ab (vmnetz.py aelteres_abloesen). Das geht nur nach einem Klick. */
		if (i.neustart || neufassung.ok && !neustartet()) return { k: "H3", titel: T("Das Hilfsprogramm muss einmal neu starten"),
			ursache: T("Die neue Fassung liegt schon auf deinem PC, aber das Hilfsprogramm läuft noch mit der alten: Ältere Fassungen konnten sich unter Windows nicht selbst neu starten. Deine VMs laufen dabei weiter.") + (i.neustart ? " (" + i.neustart + ")" : ""),
			schritte: [...(i.link && /^(wsl|windows)$/.test(i.system) && !turbo.fern() ? [[T("Ein Klick, dann löst die neue Fassung die alte ab:"),
				button(T("Jetzt neu starten"), () => { neufassung.seit = Date.now(); turbo.wecken(true); }),
				klein(T(" Fragt der Browser, ob er „Glappa Hilfsprogramm“ öffnen darf: „Öffnen“."))]] : []), hand] };
		return { k: "H3", still: true, titel: T("Das Hilfsprogramm aktualisiert sich gerade."), ursache: T("Das dauert ein paar Sekunden, deine VMs laufen dabei weiter.") };
	}
	neufassung.ok = false;
	neufassung.fehler = "";
	return null;
}
/* Ein veraltetes Hilfsprogramm, das es kann, holt sich die neue Fassung selbst (vmturbo.py selbst_aktualisieren) und startet damit
 * neu. Angestossen von diagnose(), hoechstens jede Minute, nach einem Fehler alle zehn (jetzt: sofort, der Knopf). Danach (ok) nicht
 * mehr von selbst: dann fehlt nur der Neustart. seit: wann er angestossen wurde, solange (neustartet) ist es kein Fehler, wenn es fehlt. */
const neufassung = { zuletzt: 0, ok: false, seit: 0, fehler: "" };
const neustartet = () => neufassung.ok && Date.now() - neufassung.seit < 25000;
function aktualisiere(jetzt) {
	if (!jetzt && (neufassung.ok || Date.now() - neufassung.zuletzt < (neufassung.fehler ? 600000 : 60000))) return;
	Object.assign(neufassung, { zuletzt: Date.now(), fehler: "" });
	turbo.schick("aktualisieren", { mindestens: WERKZEUGE }).then(r => {
		Object.assign(neufassung, r.fehler ? { ok: false, fehler: r.fehler } : { ok: true, seit: Date.now(), fehler: "" });
	});
}
/* Die Diagnose als Kasten. Sieht alle 2 Sekunden nach und ruft weiter(), sobald es geht. still: kein Fehler, nur eine Zeile, dass
 * gleich alles geht (das Hilfsprogramm aktualisiert sich) */
function hilfebox(d, weiter) {
	const box = d.still ? make("div", "hilfe still", make("p", "", make("b", "", d.titel), " ", d.ursache))
		: make("div", "hilfe", make("p", "kennung", T("Fehler ") + d.k), make("h4", "", d.titel), make("p", "", make("b", "", T("Woran es liegt: ")), d.ursache),
			make("p", "", make("b", "", T("So behebst du es:"))), make("ol", "", ...d.schritte.map(s => make("li", "", ...s))),
			make("p", "msg", T("Ich sehe alle paar Sekunden nach. Sobald es geht, geht es hier von selbst weiter.")));
	box.setAttribute("role", d.still ? "status" : "alert");
	(async () => {
		for (;;) {
			await new Promise(r => setTimeout(r, 2500));
			if (!box.isConnected) return;
			const neu = await diagnose(await turbo.frag());
			if (!box.isConnected) return;
			if (!neu) return weiter ? weiter() : box.remove();
			if (neu.k !== d.k || neu.titel !== d.titel) return box.replaceWith(hilfebox(neu, weiter));
		}
	})();
	return box;
}
/* Faengt startturbo ab: ein Fehler mit Diagnose statt nur Text */
const hilfefehler = d => Object.assign(new Error(T`Fehler ${d.k}: ${d.titel}`), { hilfe: d });

/* ── Nutzungsbedingungen: einmal zustimmen, bevor man VMs benutzt. Neue Fassung: nochmal ── */
const BEDINGUNGEN = "2026-12-16";
const zugestimmt = () => localStorage.getItem("glappaVmBedingungen") === BEDINGUNGEN;
function zustimmen(weiter) {
	const haken = Object.assign(make("input", ""), { type: "checkbox" }), punkt = t => make("li", "", t);
	const ja = button(T("Einverstanden"), () => {
		if (!haken.checked) { note(T("Erst den Haken setzen: dass du die Bedingungen gelesen hast und einverstanden bist.")); return haken.focus(); }
		localStorage.setItem("glappaVmBedingungen", BEDINGUNGEN);
		localStorage.setItem("glappaVmBedingungenAm", new Date().toISOString());
		weiter();
	});
	sheet(T("NUTZUNGSBEDINGUNGEN"), T("Bevor du VMs benutzt, das Wichtigste in Kürze:"),
		make("ul", "bedingungen",
			punkt(T("Kostenlos und ohne Gewähr: Es gibt keine Garantie, dass alles funktioniert oder immer verfügbar ist.")),
			punkt(T("Deine VMs und alles darin gehören dir, und du bist dafür verantwortlich. Benutzung auf eigenes Risiko, mach Sicherungen: Für kaputte VMs und verlorene Daten haften wir nicht, außer wo das Gesetz es zwingend vorschreibt (Vorsatz, grobe Fahrlässigkeit).")),
			punkt(T("Nur rechtmäßig benutzen. Für Betriebssysteme und Programme in den VMs brauchst du die nötigen Lizenzen (etwa für Windows).")),
			punkt(T("Das Hilfsprogramm läuft auf deinem PC. Einstellungen wie Grafikkarte durchreichen, CPU-Pinning oder das Freigabe-Skript ändern dein System: auf eigenes Risiko.")),
			punkt(T("Deine VMs liegen nur auf deinem PC, nicht bei uns."))),
		make("p", "", Object.assign(make("a", "", T("Die ganzen Nutzungsbedingungen lesen")), { href: "vm-bedingungen.html", target: "_blank", rel: "noopener" })),
		make("p", "", make("label", "haken", haken, T(" Ich habe die Nutzungsbedingungen gelesen und bin einverstanden."))),
		ja, button(T("Nicht jetzt"), () => show(null), "leise"));
	haken.focus();
}
/* ── CD-Laufwerk und Diskette einer schnellen VM (vmturbo.py laufwerk): was darin liegt, waehlt man vor dem Einschalten (c.iso,
 * c.diskette) oder im Betrieb, dann wechselt es sofort, wie mit dem Menue „Geräte“ von VirtualBox. Die Abbilder liegen beim
 * Hilfsprogramm, eins vom PC wird dorthin kopiert. ── */
const hatcd = c => turbine(c) && !fern(c) && !lv(c) && !privat(c) && !systems[c.os].analyse;
const hatdisk = c => hatcd(c) && !systems[c.os].basis && profil(c) !== "windows" && (c.hw?.chip || (/^alt/.test(profil(c)) ? "pc" : "q35")) === "pc";   /* nur der alte Chipsatz hat eins */
const LAUFWERK = { cd: { k: "iso", liste: i => i?.isos || [], nimmt: ".iso,.img" }, diskette: { k: "diskette", liste: i => i?.disketten || [], nimmt: ".img,.ima,.flp,.vfd" } };
const VOMPC = "Dateien vom PC";               /* so nennt das Hilfsprogramm, was man ins Fenster gezogen hat (vmturbo.py laufwerke) */
const voncd = new Set();                      /* id: startet dieses eine Mal von der CD */
/* name einlegen, "" wirft aus. Laeuft sie, sofort. Gemerkt wird es auf jeden Fall. Zurueck kommt, was jetzt in den Laufwerken liegt */
async function einlegen1(c, art, name) {
	const { k } = LAUFWERK[art], m = on.get(c.id);
	let da = null;
	if (m?.ready) {
		da = await turbo.schick("laufwerk", { id: c.id, was: name ? "ein" : "aus", art, name });
		if (da.fehler && (name || da[art] !== undefined)) note(da.fehler);
		if (da.fehler) da = null;
	}
	c[k] = name || undefined;
	keep(c);
	if (da) note(name ? T`„${name}“ liegt jetzt in „${c.name}“ im Laufwerk.` : T`Das Laufwerk von „${c.name}“ ist leer.`);
	return da;
}
/* Ein Abbild vom PC aussuchen und zum Hilfsprogramm kopieren. sag: Fortschritt, fertig(Name) */
function abbild(art, sag, fertig) {
	const f = Object.assign(make("input", ""), { type: "file", accept: LAUFWERK[art].nimmt });
	f.onchange = async () => {
		const file = f.files[0];
		if (!file) return;
		if (art === "diskette" && file.size > 2949120) return sag(T("Das ist zu groß für eine Diskette (höchstens 2,88 MB)."));
		try {
			const name = await turbo.hochladen(file, p => sag(T`„${file.name}“ kommt auf deinen PC … ${p}`));
			await turbo.frag();
			sag("");
			fertig(name);
		} catch (e) { sag(T("Das ging nicht: ") + e.message); }
	};
	f.click();
}
/* Die Zeile im Blatt Bearbeiten: Auswahl, „vom PC“, Auswerfen. Laeuft die VM, gilt es sofort, sonst mit Speichern (wert) */
function laufwerkzeile(c, art, i) {
	const m = on.get(c.id), { k, liste } = LAUFWERK[art], leer = art === "cd" ? T("keine CD") : T("keine Diskette");
	const s = Object.assign(make("select", ""), { ariaLabel: art === "cd" ? T("CD im Laufwerk") : T("Diskette im Laufwerk") }), msg = make("small", "msg");
	let jetzt = c[k] || "";
	const zeig = () => {
		const da = [...new Set([...liste(turbo.jetzt || i), ...(jetzt ? [jetzt] : [])])];
		s.replaceChildren(...["", ...da].map(n => Object.assign(make("option", "", !n ? leer : n === VOMPC ? T("Dateien vom PC") : n + (i.medien?.[n] ? ` (${mb(i.medien[n])})` : "")), { value: n, selected: n === jetzt })));
		raus.disabled = !jetzt;
	};
	const setze = async n => {
		const vorher = jetzt;
		jetzt = n;
		zeig();
		if (!m?.ready) return;
		s.disabled = raus.disabled = true;
		const da = await einlegen1(c, art, n);
		s.disabled = false;
		if (da) jetzt = da[art] ?? n; else if (stand?.[art] !== undefined) jetzt = vorher;
		zeig();
	};
	const raus = button(T("Auswerfen"), () => setze(""), "leise");
	s.onchange = () => setze(s.value);
	let stand = null;
	zeig();
	if (m?.ready) turbo.schick("laufwerk", { id: c.id, was: "stand" }).then(r => { if (r.fehler || !s.isConnected) return; stand = r; if (r[art] !== undefined) { jetzt = r[art]; zeig(); } });
	return { box: make("span", "laufwerk", s, " ", button(art === "cd" ? T("ISO vom PC …") : T("Abbild vom PC …"), () => abbild(art, t => { msg.textContent = t; }, setze), "leise"), " ", raus, " ", msg), wert: () => jetzt === VOMPC ? c[k] : jetzt || undefined };
}
/* Dasselbe als eigenes Blatt (Menue ⋮): Einlegen, Auswerfen und Abbilder loeschen, die keiner mehr braucht */
async function cdblatt(c) {
	if (!zugestimmt()) return zustimmen(() => cdblatt(c));
	const i = await turbo.frag(), d = await diagnose(i);
	if (d && d.k !== "H3") return sheet(T("CD-LAUFWERK"), T`An die Laufwerke von „${c.name}“ kommt die Seite gerade nicht.`, hilfebox(d, () => cdblatt(c)), button(T("Zurück"), () => show(null), "leise"));
	const m = on.get(c.id), stand = m?.ready ? await turbo.schick("laufwerk", { id: c.id, was: "stand" }) : {}, msg = make("p", "msg");
	const teil = art => {
		const { k, liste } = LAUFWERK[art], jetzt = stand[art] ?? c[k] ?? "", namen = liste(i);
		const nimm = async n => { msg.textContent = m?.ready ? T("Wechselt …") : ""; await einlegen1(c, art, n); if (msg.isConnected) cdblatt(c); };
		const zeile = n => make("div", "abbild" + (n === jetzt ? " an" : ""), make("b", "", n), make("small", "", i.medien?.[n] ? mb(i.medien[n]) : ""), make("span", "knoepfe",
			n === jetzt ? button(T("Auswerfen"), () => nimm(""), "leise") : button(T("Einlegen"), () => nimm(n), "leise"),
			Object.assign(button("✕", async () => {
				const bei = all.filter(x => x[k] === n).map(x => `„${x.name}“`);
				if (!confirm(T`„${n}“ vom PC löschen?` + (bei.length ? T` Eingelegt ist es bei ${bei.join(", ")}.` : "") + T(" Das ist die Kopie beim Hilfsprogramm, deine eigene Datei bleibt."))) return;
				const r = await turbo.schick("medium", { was: "weg", name: n });
				if (r.fehler) return void (msg.textContent = r.fehler);
				for (const x of all) if (x[k] === n) { delete x[k]; keep(x); }
				cdblatt(c);
			}, "leise"), { title: T("Diese Kopie löschen"), ariaLabel: T`„${n}“ löschen` })));
		return [make("h4", "", art === "cd" ? T("CD-Laufwerk") : T("Diskettenlaufwerk")),
			make("p", "drin", !jetzt ? T("Das Laufwerk ist leer.") : jetzt === VOMPC ? T("Darin liegt die CD mit deinen Dateien vom PC.") : T`Darin liegt „${jetzt}“.`, ...(jetzt === VOMPC ? [" ", button(T("Auswerfen"), () => nimm(""), "leise")] : [])),
			...(namen.length ? namen.map(zeile) : [make("small", "", art === "cd" ? T("Noch kein ISO auf dem PC des Hilfsprogramms.") : T("Noch kein Diskettenabbild auf dem PC des Hilfsprogramms."))]),
			button(art === "cd" ? T("ISO vom PC …") : T("Abbild vom PC …"), () => abbild(art, t => { msg.textContent = t; }, nimm))];
	};
	sheet(hatdisk(c) ? T("CD UND DISKETTE") : T("CD-LAUFWERK"), m?.ready && stand.cd === undefined && !stand.fehler ? T`„${c.name}“ läuft gerade ohne CD-Laufwerk. Was du einlegst, ist beim nächsten Einschalten da.`
		: m?.ready ? T`Was du hier einlegst, liegt sofort in „${c.name}“.` : T`Was du hier einlegst, liegt beim Einschalten von „${c.name}“ im Laufwerk.`,
		make("div", "medien", ...teil("cd"), ...(hatdisk(c) ? teil("diskette") : []), msg),
		make("div", "knoepfe", ...(!m && c.iso ? [button(T("Von der CD starten"), () => { voncd.add(c.id); open(c); })] : []), button(T("Startreihenfolge …"), () => editfast(c, "System"), "leise"), button(T("Zurück"), () => show(m ? c.id : null), "leise")));
}
/* Startreihenfolge als Liste mit Haken und Pfeilen, wie in VirtualBox. hw.boot: "platte" (erst die Platte) und "cd" (erst die CD) wie
 * frueher, alles andere als "cd,platte," (vmturbo.py startfolge): nur was dort steht, darf starten */
function startliste(hw, namen) {
	const alt = String(hw.boot || "platte"), alle = Object.keys(namen), box = make("div", "startliste");
	const an = alt.includes(",") ? alt.split(",").filter(x => alle.includes(x)) : [...new Set([alt === "cd" ? "cd" : "platte", ...alle])];
	const folge = [...an, ...alle.filter(x => !an.includes(x))].map(x => ({ x, an: an.includes(x) || !an.length }));
	const merk = () => {
		const l = folge.filter(f => f.an).map(f => f.x), voll = l.length === alle.length, rest = l.slice(1).join() === alle.filter(x => x !== l[0]).join();
		hw.boot = voll && rest && (l[0] === "platte" || l[0] === "cd") ? l[0] : l.join() + (l.length < 2 ? "," : "");
	};
	const zeig = (fokus, wo) => {
		box.replaceChildren(...folge.map((f, n) => {
			const b = Object.assign(make("input", ""), { type: "checkbox", checked: f.an, ariaLabel: namen[f.x] });
			b.onchange = () => { if (!b.checked && folge.filter(y => y.an).length < 2) { b.checked = true; return note(T("Eins muss übrig bleiben, von dem sie startet.")); } f.an = b.checked; merk(); };
			const schieb = r => Object.assign(button(r < 0 ? "▲" : "▼", () => { [folge[n], folge[n + r]] = [folge[n + r], f]; merk(); zeig(n + r, r); }, "leise"), { disabled: !folge[n + r], ariaLabel: (r < 0 ? T("Nach oben: ") : T("Nach unten: ")) + namen[f.x] });
			return make("div", "", make("label", "haken", b, `${n + 1}. ${namen[f.x]}`), schieb(-1), schieb(1));
		}));
		if (wo) { const k = [...box.children[fokus].querySelectorAll("button")]; (k[wo < 0 ? 0 : 1].disabled ? k[wo < 0 ? 1 : 0] : k[wo < 0 ? 0 : 1]).focus(); }
	};
	zeig();
	return box;
}
/* ── Bearbeiten einer schnellen VM: wie die Einstellungen von VirtualBox, links die Bereiche, rechts was darin steckt.
 * Die Hardware steht in c.hw (vmturbo.py anlaufen liest sie), nur was vom Profil abweicht. Gilt ab dem naechsten Einschalten,
 * Ports und Netzwerkkabel sofort. auf: welcher Bereich offen ist. ── */
const BEREICHE = ["Allgemein", "System", "Anzeige", "Massenspeicher", "Audio", "Netzwerk", "USB und Ordner", "Schnittstellen", "Schnappschüsse", "Speicherort"];   /* Namen, gezeigt per T() */
const zufallsmac = () => "52:54:00:" + [...crypto.getRandomValues(new Uint8Array(3))].map(b => b.toString(16).padStart(2, "0")).join(":");
async function editfast(c, auf = "Allgemein") {
	if (!zugestimmt()) return zustimmen(() => editfast(c, auf));
	if (!turbo.jetzt) turbo.wecken();             /* laeuft es nicht, gleich starten lassen (geht nur hier, direkt nach dem Klick) */
	const m = on.get(c.id), sys = systems[c.os], i = await turbo.frag(), d = await diagnose(i);
	if (d && d.k !== "H3") return sheet(T("BEARBEITEN"), T`„${c.name}“ lässt sich gerade nicht einstellen.`, hilfebox(d, () => editfast(c, auf)), button(T("Zurück"), () => show(null), "leise"));
	if (d && !d.still) note(T`Fehler ${d.k}: ${d.titel}. Unter Neue VM steht, wie du es neu startest.`);
	xpmerken(c, i);
	const art = profil(c), alt = art === "alt" || art === "alt64", kompat = art === "kompatibel" || art === "alt64", fenster = art === "windows", basis = !!sys.basis, xp = istxp(c.os), anon = privat(c), bleibt = !anon && !c.fluechtig;
	const wi = i.windows || {};                   /* was eine Windows-VM auf diesem PC bekommt (vmturbo.py windows) */
	/* Was ohne Einstellung gilt (dasselbe wie in vmturbo.py) */
	const STD = { chip: alt ? "pc" : "q35", bus: alt ? "ide" : kompat ? "sata" : "virtio", vga: alt || kompat ? "std" : "virtio", nic: art === "alt" ? "rtl8139" : kompat ? "e1000" : "virtio",
		usb: art === "alt" ? "uhci" : alt ? "ehci" : "xhci", maus: "tablet", soundkarte: alt ? "ac97" : "hda", uhr: kompat || fenster ? "ort" : "utc", boot: "platte", firmware: fenster ? "uefi" : "bios", cache: "writeback", hz: 0, pin: "", durch: "", tpm: true };
	const hw = { ...STD, ton: true, ordner: false, seriell: false, mac: "", lan: true, ...(c.hw || {}) };
	const klein = t => make("small", "", t), sep = i.wsl || /\\/.test(i.ordner) ? "\\" : "/";
	const nachher = m ? klein(T(" gilt ab dem nächsten Einschalten")) : "";
	const fest = (text, warum) => [text, klein(" " + warum)];
	/* Auswahl, an hw[k] gebunden. werte: [[Wert, Text, aus?], ...] */
	const auswahl = (k, werte, label, nach) => {
		const s = Object.assign(document.createElement("select"), { ariaLabel: label });
		s.dataset.k = k;
		for (const [v, t, aus] of werte) s.append(Object.assign(document.createElement("option"), { value: v, textContent: t, disabled: !!aus, selected: String(hw[k]) === String(v) }));
		s.onchange = () => { hw[k] = s.value; nach?.(); };
		return s;
	};
	const haken = (k, text, nach) => {
		const b = Object.assign(make("input", ""), { type: "checkbox", checked: !!hw[k] });
		b.dataset.k = k;
		b.onchange = () => { hw[k] = b.checked; nach?.(); };
		return make("label", "haken", b, " " + text);
	};
	const regler = (wert, min, max, schritt, text, label) => {
		const r = Object.assign(make("input", ""), { type: "range", min, max, step: schritt, value: Math.min(max, Math.max(min, wert)), ariaLabel: label });
		const o = make("output", "", text(+r.value));
		r.oninput = () => o.textContent = text(+r.value);
		return [r, o];
	};
	const teil = (titel, ...zeilen) => [make("h4", "", titel), make("dl", "", ...zeilen.filter(Boolean).flatMap(([k, ...v]) => [make("dt", "", k), make("dd", "", ...v)]))];

	/* Allgemein */
	const name = Object.assign(make("input", ""), { value: c.name, maxLength: 30, ariaLabel: T("Name der VM") });
	const notiz = Object.assign(make("textarea", "notiz"), { value: c.notiz || "", maxLength: 500, rows: 3, placeholder: T("wofür sie da ist, Passwörter nicht"), ariaLabel: T("Beschreibung") });
	const [bildwahl, bildchen] = logowahl(c);
	/* System */
	const maxram = Math.max(1024, i.ram - 1024);
	const [mem, memtext] = regler(c.mem || turbo.speicher(i), 512, maxram, 256, mb, T("Arbeitsspeicher"));
	const [cpus, cpustext] = regler(Math.min(c.cpus || turbo.kerne(i), i.kerne), 1, i.kerne, 1, n => n + (n > 1 ? T(" Kerne") : T(" Kern")), T("Prozessorkerne"));
	const pinart = auswahl("pinart", [["", T("aus, das System verteilt sie")], ["auto", T("automatisch: je Kern der VM ein fester des PCs")], ["liste", T("auf diese Kerne:")]], "CPU-Pinning", () => pinliste.hidden = hw.pinart !== "liste");
	hw.pinart = !hw.pin ? "" : hw.pin === "auto" ? "auto" : "liste";
	pinart.value = hw.pinart;
	const pinliste = Object.assign(make("input", "kurz"), { value: hw.pin && hw.pin !== "auto" ? hw.pin : "", placeholder: `z. B. 2-${Math.min(i.kerne - 1, 5)}`, maxLength: 40, hidden: hw.pinart !== "liste", ariaLabel: T("Kerne für das Pinning") });
	const pins = i.laufen[c.id]?.pins || [];
	/* Anzeige */
	const gpukann = !anon && (i.schnell || i.ladbar?.qemu);
	const gpu = Object.assign(make("input", ""), { type: "checkbox", checked: c.gpu !== false, disabled: !gpukann });
	const gpuzeile = make("label", "haken", gpu, T(" Die Grafikkarte dieses PCs zeichnet mit (OpenGL)"));
	const vgawahl = auswahl("vga", [["virtio", fenster ? T("virtio-vga: passt sich dem Fenster an, der Treiber kommt beim Setup mit") : T("virtio-vga: schnell, passt sich dem Fenster an")], ["std", fenster ? T("VGA (Standard): Windows bleibt bei 1280 × 800") : T("VGA (Standard): für alte Windows und alles ohne virtio")], ["cirrus", T("Cirrus Logic: sehr alt, Windows 95 und 98")], ["vmware", "VMware SVGA II"],
		["aus", T("keine: das Bild kommt nur am Anschluss der durchgereichten Karte"), !hw.durch]], T("Grafikkarte"),
		() => { gpu.disabled = !gpukann || hw.vga !== "virtio"; });
	gpu.disabled = !gpukann || hw.vga !== "virtio";
	/* Grafikkarte durchreichen: alle Karten dieses Rechners mit ihrem Zustand (vmturbo.py grafikkarten), waehlen kann man die bereiten */
	const g = i.grafik || { karten: [], iommu: false, memlock: 0 }, karten = g.karten || [];
	const STATUS = { bereit: T("bereit"), frei: T("frei, noch nicht freigegeben"), belegt: T("belegt"), gesperrt: T("IOMMU aus") };
	const durchwahl = auswahl("durch", [["", T("keine, die VM zeichnet über virtio")], ...karten.map(k => [k.adresse, `${k.name} (${k.adresse}): ${STATUS[k.status]}`, k.status !== "bereit" && k.adresse !== hw.durch])], T("Grafikkarte durchreichen"), () => {
		if (hw.durch && !hw.pinart) { hw.pinart = "auto"; pinart.value = "auto"; pinliste.hidden = true; note(T("Für die Grafikkarte steht das CPU-Pinning jetzt auf automatisch: die VM bekommt ganze Kerne für sich (System).")); }
		vgawahl.querySelector('option[value="aus"]').disabled = !hw.durch;          /* ohne Bild nur mit eigener Karte */
		if (!hw.durch && hw.vga === "aus") { hw.vga = STD.vga; vgawahl.value = STD.vga; }
	});
	durchwahl.disabled = !karten.some(k => k.status === "bereit") && !hw.durch;
	const skript = (i.skripte || "~/glappa-site/tools").replace(/\\/g, "/") + "/vfio-einrichten.sh";
	const knapp = g.memlock !== -1 && g.memlock < ((c.mem || turbo.speicher(i)) + 256) * 1024;
	const kartenliste = make("div", "karten", ...karten.map(k => make("div", "karte " + k.status, make("b", "", k.name), " ", make("code", "", k.adresse), " ", make("span", "zustand", STATUS[k.status]),
		make("br"), klein(k.grund + "."),
		...(k.status === "frei" ? [make("br"), klein(T("Einmal freigeben, als root auf diesem Rechner:")), ...befehl("sudo bash " + skript + " " + k.adresse)]
			: k.status === "bereit" ? [make("br"), klein(T("Dem System zurückgeben: ")), make("code", "", "sudo bash " + skript + " --zurueck " + k.adresse)]
			: k.status === "belegt" ? [make("br"), klein(T("Ein Rechner ohne Bildschirm (nur SSH) kann sie trotzdem abgeben: am Ende des Freigabe-Befehls --trotzdem. Sonst wird sein Bildschirm schwarz."))] : []))));
	/* Massenspeicher */
	const belegt = i.platten[c.id] || 0, gross = c.disk || 65536;
	const groessen = [16, 32, 64, 128, 256, 512, 1024, 2048].map(g => g * 1024).filter(g => g > gross);
	const neugross = Object.assign(document.createElement("select"), { ariaLabel: T("Neue Größe der Platte") });
	for (const g of groessen) neugross.append(Object.assign(document.createElement("option"), { value: g, textContent: mb(g) }));
	const vergroessern = button(T("Vergrößern"), async () => {
		if (!confirm(T`Die Platte von „${c.name}“ auf ${mb(+neugross.value)} vergrößern? Verkleinern geht danach nicht mehr.`)) return;
		const r = await mitpasswort(c, geheim => turbo.werkzeug(c.id, "groesse", { gb: +neugross.value >> 10, geheim }));
		if (r.fehler) return note(r.fehler);
		c.disk = r.ok * 1024; keep(c); note(T`Die Platte hat jetzt ${mb(c.disk)}. Die Partition darin vergrößert das System selbst (Linux: GParted, Windows: Datenträgerverwaltung).`);
		editfast(c, "Massenspeicher");
	}, "leise");
	vergroessern.disabled = !!m || !groessen.length || !bleibt;
	/* Weitere Platten (hw.platten): neue liegen bei der VM (platten/ID-NAME.qcow2), vorhandene bleiben, wo sie sind */
	const weitere = [...(Array.isArray(hw.platten) ? hw.platten : [])], weiterebox = make("div", ""), weiterwahl = make("div", "lvauswahl");
	const wgross = Object.assign(document.createElement("select"), { ariaLabel: T("Größe der neuen Platte") });
	for (const g of [8, 16, 32, 64, 128, 256, 512, 1024]) wgross.append(Object.assign(document.createElement("option"), { value: g, textContent: mb(g << 10), selected: g === 64 }));
	const wbus = Object.assign(document.createElement("select"), { ariaLabel: T("Controller der neuen Platte") });
	for (const [v, t] of [["virtio", "virtio"], ["sata", "SATA"]]) wbus.append(Object.assign(document.createElement("option"), { value: v, textContent: t, selected: v === (fenster ? "sata" : "virtio") }));
	const zeigeweitere = () => weiterebox.replaceChildren(...weitere.map((p, n) => make("div", "", make("b", "", `Platte ${n + 2}: `), p.pfad ? make("code", "", p.pfad) : `bis ${mb(p.gb << 10)}, liegt bei der VM`,
		` · ${p.bus === "sata" ? "SATA" : "virtio"} `, button("✕", () => { weitere.splice(n, 1); zeigeweitere(); }, "leise"))), ...(weitere.length ? [] : [klein(T("keine"))]));
	zeigeweitere();
	const plattendazu = (i.werkzeuge || 0) >= 6 && !i.wsl && i.system !== "windows" && bleibt && !basis;
	const cdlw = hatcd(c) && laufwerkzeile(c, "cd", i), disklw = hatdisk(c) && laufwerkzeile(c, "diskette", i);
	const startet = hatcd(c) && startliste(hw, { platte: basis ? T("Festplatte (ihr System)") : T("Festplatte"), cd: T("CD-Laufwerk"), ...(hatdisk(c) && { diskette: T("Diskette") }) });
	/* Netzwerk */
	const nicwahl = auswahl("nic", [["virtio", T("virtio-net: am schnellsten (Linux)")], ["e1000", T("Intel PRO/1000 (e1000): Windows, ältere Linux")], ["e1000e", T("Intel 82574L (e1000e): Windows ab 8")], ["rtl8139", T("Realtek RTL8139: sehr alte Systeme")], ["vmxnet3", "VMware vmxnet3"], ["aus", T("keine: die VM hat kein Netz")]], T("Netzwerkkarte"));
	const mac = Object.assign(make("input", "kurz"), { value: hw.mac, placeholder: T("52:54:00:12:34:56 (Vorgabe von QEMU)"), maxLength: 17, ariaLabel: T("MAC-Adresse") });
	const kabel = Object.assign(make("input", ""), { type: "checkbox", checked: !m?.netzaus, disabled: !m });
	/* Tor oder direkt (torschalte): gilt sofort, wenn sie laeuft, sonst beim naechsten Start */
	const torwahl = Object.assign(make("select", ""), { ariaLabel: T("Weg ins Internet") });
	torwahl.append(...[["wan", T("direkt über deinen PC (WAN)")], ["tor", T("alles über Tor (anonym)")]].map(([w, text]) => Object.assign(make("option", "", text), { value: w, selected: (w === "tor") === torist(c) })));
	torwahl.onchange = async () => {
		const an = torwahl.value === "tor";
		torwahl.disabled = true;
		const f = await torschalte(c, an);
		torwahl.disabled = false;
		if (f) { note(f); torwahl.value = torist(c) ? "tor" : "wan"; }
		else note(!on.get(c.id)?.ready ? T("Gilt beim nächsten Start.") : an ? T("Die VM geht jetzt nur noch über Tor ins Internet. Tor braucht ein paar Sekunden, bis es verbunden ist.") : T("Die VM geht jetzt wieder direkt über deinen PC ins Internet."));
	};
	kabel.onchange = async () => { try { await turbo.netz(c.id, kabel.checked); m.netzaus = !kabel.checked; note(kabel.checked ? T("Kabel steckt wieder.") : T("Kabel gezogen: die VM ist ohne Netz.")); } catch (e) { note(e.message); kabel.checked = !kabel.checked; } };
	const ports = Object.assign(make("input", ""), { value: (c.ports || []).join(", "), placeholder: T("keine, z. B. 22, 8000"), maxLength: 60, ariaLabel: T("Im lokalen Netz offene Ports") });
	const [lanip, ...offen] = (m?.lanline || "").split(" ");
	/* Aus dem Internet (Weiterleitung am Router, vmturbo.py ports und router): je offenem Port ein Port aussen. Standard aus. */
	const inet = Object.assign(make("input", ""), { type: "checkbox", checked: !!c.internet && Object.keys(c.internet).length > 0 });
	const inetbox = make("span", ""), aussenfeld = {}, inetinfo = make("span", "");
	const portliste = () => ports.value.split(/[^0-9]+/).filter(Boolean).map(Number).filter(p => p > 0 && p < 65536);
	const inetzeige = () => inetbox.replaceChildren(...(inet.checked ? portliste().flatMap((p, n) => {
		const f = aussenfeld[p] ||= Object.assign(make("input", "kurz"), { type: "number", min: 1, max: 65535, value: c.internet?.[p] || (p < 1024 ? 40000 + p : p), ariaLabel: T`Port außen für Port ${p} der VM` });
		return [...(n ? [make("br")] : []), "Port ", f, T` aus dem Internet → Port ${p} der VM`];
	}) : []));
	inet.onchange = ports.oninput = inetzeige;
	inetzeige();
	let lage = m?.inet;                           /* was der Router zuletzt sagte (oeffne) */
	const inetlage = () => {
		const ro = lage?.router || {}, tuer = Object.fromEntries(offen.map(x => x.split(":")));
		const handweise = !ro.art && (ro.grund || Object.values(lage?.internet || {}).some(x => x.fehler && !ro.art));
		inetinfo.replaceChildren(
			...(ro.ip ? [make("br"), T("Öffentliche Adresse "), make("code", "", ro.ip), klein(T` (Router per ${ro.art === "upnp" ? "UPnP" : "NAT-PMP"}${ro.name ? ": " + ro.name : ""})`)] : []),
			...(ro.nat ? [make("br"), make("span", "msg", T("Dein Router hat selbst keine öffentliche IPv4-Adresse (DS-Lite, CGNAT oder ein zweiter Router davor). Aus dem Internet kommt so nichts an."))] : []),
			...(ro.vpn ? [make("br"), make("span", "msg", T("Das Internet dieses PCs geht über ein VPN: Antworten an Besucher von außen nähmen den Weg durch den Tunnel und kämen nicht an. Dafür das VPN aus oder das lokale Netz daran vorbei."))] : []),
			...Object.entries(lage?.internet || {}).flatMap(([p, x]) => [make("br"), ...(x.fehler ? [make("span", "msg", `Port ${p}: ${x.fehler}`)]
				: [make("code", "", `${ro.ip || "?"}:${x.aussen}`), klein(T` → Port ${p} der VM`)])]),
			...(handweise ? [make("br"), klein(T("Kann der Router es nicht selbst, trag es dort von Hand ein (FRITZ!Box: Internet, Freigaben, Portfreigaben), Protokoll TCP:")),
				...Object.keys(c.internet || {}).flatMap(p => tuer[p] ? [make("br"), make("code", "", T`Port ${c.internet[p]} außen → ${lanip}, Port ${tuer[p]}`)] : [])] : []));
	};
	inetlage();
	const routerfragen = button(T("Router fragen"), async () => { inetinfo.replaceChildren(make("br"), klein(T("Frage den Router …"))); lage = { ...lage, router: await turbo.schick("router", { neu: true }) }; inetlage(); }, "leise");
	/* USB und Ordner */
	const ordnerpfad = i.ordner + sep + "geteilt" + sep + c.id;

	/* Rechner: dieser PC, oder ein anderer (etwa Linux mit KVM und Grafikkarte) ueber einen SSH-Tunnel (turbo.js helfer) */
	const tunnel = Object.assign(make("input", "kurz"), { value: turbo.fern() ? turbo.helfer() : "", placeholder: "http://localhost:8097", maxLength: 40, ariaLabel: T("Adresse des Hilfsprogramms") });
	const rechnerwahl = make("span", "", T("anderer Rechner: "), tunnel, " ", button(T("Verbinden"), () => {
		if (!turbo.setzehelfer(tunnel.value)) note(T("Nur http://localhost:PORT geht, mehr darf eine Seite aus dem Internet nicht. Ein SSH-Tunnel macht daraus einen anderen Rechner."));
	}, "leise"), ...(turbo.fern() ? [" ", button(T("Dieser PC"), () => turbo.setzehelfer(""), "leise")] : []), make("br"),
		klein(T("Etwa eine Linux-Maschine mit KVM und Grafikkarte: dort python3 vmnetz.py starten, auf diesem PC einen SSH-Tunnel aufbauen (ssh -N -L 8097:localhost:8087 benutzer@rechner) und http://localhost:8097 eintragen. Die Seite lädt dann neu und zeigt die VMs dort.")));
	/* Zwischenablage (einwegan): gilt sofort, das Bild fragt bei jedem Strg+V nach */
	const ablagewahl = Object.assign(make("select", ""), { ariaLabel: T("Zwischenablage") }), tastenwahl = Object.assign(make("select", ""), { ariaLabel: T("Tastatur der VM") }), ablagetext = make("span", "");
	ablagewahl.append(...[["gemeinsam", T("gemeinsam mit dem PC (braucht die Treiber in der VM)")], ["einweg", T("nur vom PC in die VM")]].map(([v, t]) => Object.assign(make("option", "", t), { value: v, selected: (v === "einweg") === einwegan(c) })));
	tastenwahl.append(...[["de", T("Deutsch (QWERTZ)")], ["us", "US (QWERTY)"]].map(([v, t]) => Object.assign(make("option", "", t), { value: v, selected: v === vmtasten(c) })));
	const ablagezeige = () => ablagetext.replaceChildren(...(ablagewahl.value === "einweg"
		? [klein(T("Strg+V tippt den Text vom PC in die VM, Taste für Taste. Heraus kommt nichts. Tastatur der VM: ")), tastenwahl]
		: [klein(T("Was du in der VM kopierst, landet auch auf dem PC."))]));
	ablagewahl.onchange = ablagezeige;
	ablagezeige();
	const bereiche = {
		Allgemein: teil(T("Allgemein"),
			["Name", name],
			["Logo", bildwahl, " ", bildchen],
			[T("Beschreibung"), notiz],
			["System", c.iso ? `${sys.name} (${c.iso})` : sys.name],
			["Emulator", T`QEMU auf deinem PC${i.wsl ? " (in WSL)" : ""}, beschleunigt mit ${turbo.BESCHLEUNIGT[i.accel]}`],
			[T("Zustand"), m ? (m.eis ? T("eingefroren") : T`an, seit ${dauer(Math.floor((Date.now() - m.seit) / 1000))}`) : i.laufen[c.id] ? T("läuft auf deinem PC, ohne Bildschirm hier") : T("aus")],
			anon || sys.analyse ? null : [T("Zwischenablage"), ablagewahl, make("br"), ablagetext],
			[T("Kennung"), c.id],
			[T("Rechner"), make("span", "", i.rechner || "?", klein(T` (${{ wsl: T("Windows mit WSL"), windows: "Windows", linux: "Linux", mac: "macOS" }[i.system] || "?"}, Hilfsprogramm unter ${turbo.helfer()})`)), make("br"), rechnerwahl]),
		System: teil(T("Hauptplatine und Prozessor"),
			[T("Arbeitsspeicher"), mem, " ", memtext, klein(T` von ${mb(i.ram)} deines PCs`), nachher],
			[T("Prozessoren"), cpus, " ", cpustext, klein(T` von ${i.kerne} Threads deines PCs, jeder ein echter Kern`), nachher],
			anon ? null : ["CPU-Pinning", pinart, " ", pinliste, make("br"), klein(i.wsl ? T("Feste Kerne für Spiele und Messungen. In WSL sind es die Kerne der WSL-VM, die Windows selbst weiterverteilt.") : T("Feste Kerne für Spiele und Messungen, die anderen Programme kommen ihnen dann weniger in die Quere.")),
				pins.length ? klein(T(" Jetzt: ") + pins.map(([v, k]) => T`Kern ${v} → ${k}`).join(", ")) : "", nachher],
			[T("Chipsatz"), ...(basis || anon ? fest("Q35", T("fest, ihr System ist darauf gebaut")) : fenster ? fest("Q35", T("fest, Secure Boot und durchgereichte Karten brauchen ihn"))
				: [auswahl("chip", [["q35", T("Q35: modern, PCI Express")], ["pc", T("i440FX: alt, PCI, für Systeme vor 2010")]], T("Chipsatz")), nachher])],
			["Firmware", ...(basis || anon ? fest(T("direkter Kernel-Start"), xp ? T("Mini-XP braucht kein BIOS") : T("Glappa-Linux braucht kein BIOS"))
				: fenster ? [auswahl("firmware", [["uefi", wi.sicher ? T("UEFI mit Secure Boot") + (wi.schluessel ? T(" (Schlüssel von Microsoft)") : "") : T("UEFI, ohne Secure Boot (Windows 11 überspringt die Prüfung)")], ["bios", T("BIOS (SeaBIOS): nur Windows 10, ohne Secure Boot")]], "Firmware"),
					klein(T(" Ein installiertes Windows startet nur mit der Firmware, mit der es installiert wurde.") + (wi.sicher || i.accel !== "kvm" ? "" : T(" Secure Boot: sudo apt install ovmf"))), nachher]
				: [auswahl("firmware", [["bios", "BIOS (SeaBIOS)"], ["uefi", "UEFI (EDK2)" + (i.uefi ? "" : T(", fehlt auf deinem PC")), !i.uefi]], "Firmware"),
				klein(T(" Ein installiertes System startet nur mit der Firmware, mit der es installiert wurde.")), nachher])],
			fenster && ["TPM 2.0", haken("tpm", T("eigener TPM-Chip für diese VM")), klein(wi.tpm ? T(" für Windows 11, BitLocker und Windows Hello. Sein Inhalt liegt neben der Platte.")
				: wi.swtpm ? T(" QEMU auf diesem PC kann keinen anschließen. Windows 11 installiert trotzdem, die Prüfung wird übersprungen.")
				: i.system === "windows" ? T(" geht mit QEMU unter Windows nicht. Windows 11 installiert trotzdem, die Prüfung wird übersprungen.") : T(" fehlt noch: sudo apt install swtpm. Bis dahin überspringt Windows 11 die Prüfung.")), nachher],
			fenster && ["Hyper-V", ...fest(i.accel === "kvm" ? T("an, KVM versteckt") : T("nur mit KVM"), T("Optimierungen für Windows wie im Virtual Machine Manager (Uhr, Interrupts, Spinlocks). Dass es eine VM ist, sehen Treiber und Anti-Cheat nicht so leicht."))],
			startet && [T("Startreihenfolge"), startet, klein(basis ? T("Steht die CD oben und liegt eine darin, startet sie statt des Systems der VM.") : T("Startet das Oberste nicht, kommt das Nächste dran. Esc beim Start: Auswahl.")), nachher],
			[T("Hardware-Uhr"), ...(anon ? fest("UTC", T("verrät keine Zeitzone")) : [auswahl("uhr", [["utc", "UTC (Linux, macOS)"], ["ort", T("Ortszeit (Windows)")]], T("Hardware-Uhr")), nachher])],
			[T("Zeigergerät"), auswahl("maus", [["tablet", T("USB-Tablet: die Maus folgt ohne Einfangen")], ["ps2", T("PS/2-Maus: für sehr alte Systeme")]], T("Zeigergerät")), nachher]),
		Anzeige: teil(T("Anzeige"),
			[T("Grafikkarte"), ...(basis || anon ? fest("virtio-vga", xp ? T("fest, folgt der Größe des Fensters oder dem, was du in Mini-XP einstellst (Eigenschaften von Anzeige)") : T("fest, folgt der Größe des Fensters")) : [vgawahl, nachher])],
			[T("3D-Beschleunigung"), gpuzeile, klein(gpukann ? T(" für Desktops mit Effekten, Spiele, Videos. Nur mit virtio-vga. Macht ein System damit Ärger, abschalten.") : T(" geht nur mit der schnellen Grafik von Glappa")), nachher],
			i.schnell ? [T("Bildwiederholrate"), auswahl("hz", [[0, T("wie dein Monitor")], ...[30, 60, 75, 120, 144, 165, 240].map(h => [h, h + " Hz"])], T("Bildwiederholrate")), klein(T(" so oft schickt die VM ein neues Bild")), nachher] : null,
			anon ? null : [T("Grafikkarte durchreichen"), durchwahl, nachher, make("br"),
				...(i.wsl || i.system === "windows" ? [klein(T("Geht auf diesem PC nicht: QEMU läuft ") + (i.wsl ? T("in WSL, und WSL") : T("unter Windows, und Windows")) + T(" reicht keine Grafikkarte an eine VM durch (keine IOMMU). Was hier geht: 3D-Beschleunigung, die Karte zeichnet mit. Hast du einen Linux-Rechner mit KVM, starte dort das Hilfsprogramm und stelle ihn unter Allgemein, Rechner, ein."))]
					: !g.iommu ? [klein(T("IOMMU ist aus. Im BIOS/UEFI VT-d (Intel) oder AMD-Vi einschalten, bei Intel dazu den Kernel-Parameter intel_iommu=on, dann neu starten."))]
					: [klein(T("Die Karte gehört dann ganz der VM, etwa für eine Spiele-VM. Ihr Bild kommt an ihrem eigenen Anschluss (Bildschirm dort anschließen oder per Streaming wie Sunshine/Moonlight), hier bleibt ein Bild daneben. Brauchst du das nicht, oben bei Grafikkarte „keine“: dann gibt es nur noch den Bildschirm an der Karte, Tastatur und Maus kommen weiter von hier. Am besten mit UEFI und Q35 (System).")),
						...(knapp && karten.some(k => k.status === "bereit") ? [make("br"), make("span", "msg", T`Fehler G3: QEMU darf nur ${Math.max(0, g.memlock >> 10)} MB festhalten, die VM braucht so viel wie ihr Arbeitsspeicher. Das Freigabe-Skript (neueste Fassung) stellt memlock ein, danach den PC einmal neu starten.`)] : [])]),
				kartenliste]),
		Massenspeicher: teil(T("Massenspeicher"),
			c.fluechtig ? [T("Festplatte"), anon ? T("keine, alles liegt im Arbeitsspeicher der VM") : T`${mb(gross)}, nur für diese Sitzung`, klein(T(" und ist beim Ausschalten weg"))]
				: [T("Festplatte"), T`${mb(gross)}, belegt ${mb(belegt)}`, klein(anon ? T(" (nur deine Dateien, das System ist jedes Mal frisch)") : hw.system ? T(" (vorhandene Platte, bleibt beim Löschen der VM liegen)") : T(" (qcow2, wächst mit dem Inhalt)")),
					...(hw.system ? [make("br"), make("code", "", hw.system)] : []),
					...(bleibt && groessen.length ? [make("br"), T("vergrößern auf "), neugross, " ", vergroessern, m ? klein(T(" geht nur, wenn sie aus ist")) : ""] : [])],
			plattendazu ? ["Weitere Platten", weiterebox, wgross, " ", button(T("Neue dazu"), () => { weitere.push({ name: Date.now().toString(36).slice(-6), gb: +wgross.value, bus: wbus.value }); zeigeweitere(); }, "leise"),
				" ", button(T("Vorhandene dazu …"), () => plattenwahl(weiterwahl, p => { weitere.push({ pfad: p.pfad, bus: wbus.value }); zeigeweitere(); }, [hw.system, ...weitere.map(p => p.pfad)].filter(Boolean), true), "leise"),
				" mit ", wbus, weiterwahl, make("br"), klein(T("Herausgenommene neue Platten bleiben liegen, bis du die VM löschst.")), nachher] : null,
			["Controller", ...(basis || anon ? fest("virtio-blk", T("fest, ihr Kernel startet davon")) : [auswahl("bus", [["virtio", fenster ? T("virtio-blk: am schnellsten (Treiber von der Treiber-CD)") : T("virtio-blk: am schnellsten (Linux)")], ["sata", T("SATA (AHCI): Windows ab Vista")], ["ide", T("IDE: sehr alte Systeme")]], T("Plattencontroller")),
				fenster ? klein(T(" Nach der Installation nicht mehr wechseln, sonst startet Windows nicht.")) : "", nachher])],
			bleibt ? ["Cache", auswahl("cache", [["writeback", T("Cache des PCs: schnell")], ["none", T("ohne Cache, direkt auf die Platte (wie im Virtual Machine Manager): für SSDs, übersteht Abstürze des PCs besser")]], T("Cache der Platte")), nachher] : null,
			fenster && [T("Treiber-CD"), wi.treiber ? T("virtio-win liegt im Laufwerk") : T("kommt beim nächsten Start"), klein(T(" Nach der Installation darauf virtio-win-guest-tools.exe starten: dann passt sich das Bild dem Fenster an, und die Zwischenablage geht."))],
			!c.fluechtig && [T("Verschlüsselung"), c.verschluesselt ? T("LUKS (AES-256) in der Platte, beim Einschalten fragt sie nach dem Passwort") : T("keine")],
			cdlw && [T("CD-Laufwerk"), cdlw.box, make("br"), klein(m ? basis && !xp && !c.iso ? T("Glappa-Linux bekommt das Laufwerk erst beim nächsten Einschalten.") : T("Wechselt sofort, wie bei einem echten Laufwerk.")
				: xp ? T("Liegt beim Einschalten im Laufwerk D:.") : T("Liegt beim Einschalten im Laufwerk. Davon starten: Startreihenfolge unter System."))],
			disklw && [T("Diskettenlaufwerk"), disklw.box, make("br"), klein(T("Laufwerk A:, schreibgeschützt. Etwa für Treiber beim Setup von Windows XP (F6) oder Startdisketten."))],
			[T("Dateien vom PC"), anon ? T("nimmt sie nicht an, damit nichts darin auf dich zeigt") : T("ins Fenster ziehen"), anon ? "" : klein(xp ? T(" (landen in Eigene Dateien)") : basis ? T(" (landen in ~/Downloads, heraus mit: runterladen DATEI)") : T(" (liegen dann auf einer CD im Laufwerk der VM)"))]),
		Audio: teil("Audio",
			[T("Ton"), haken("ton", T("Soundkarte einbauen")), nachher],
			anon ? null : [T("Soundkarte"), auswahl("soundkarte", [["hda", T("Intel HD Audio: modern")], ["ac97", T("AC'97: Windows XP und älter")], ["sb16", T("Sound Blaster 16: DOS, nur mit i440FX")]], T("Soundkarte")), nachher],
			[T("Ausgabe"), T("über diese Seite"), klein(T(" (der Ton kommt mit dem Bild, am PC selbst bleibt QEMU still)"))]),
		Netzwerk: teil(T("Netzwerk"),
			[T("Netzwerkkarte"), ...(anon ? fest("virtio-net", T("nur über Tor")) : [nicwahl, nachher])],
			anon ? null : [T("MAC-Adresse"), mac, " ", button(T("Neu"), () => { mac.value = zufallsmac(); }, "leise"), nachher],
			[T("Kabel eingesteckt"), make("label", "haken", kabel, m ? T(" gilt sofort") : T(" (geht, wenn sie läuft)"))],
			[T("Anschluss"), anon ? T("nur über Tor, eine Firewall sperrt alles andere") : T("über deinen PC (NAT), volles Internet")],
			!anon && [T("Weg ins Internet"), torwahl, klein(m ? T(" gilt sofort") : T(" gilt beim nächsten Start")), make("br"),
				klein(torselbst(c) ? T("Über Tor: Tor läuft in der VM, die Firewall lässt nur noch Tor hinaus.")
					: T("Über Tor: Das Hilfsprogramm startet für diese VM einen eigenen kleinen Tor-Router, durch den alles geht. In der VM braucht es nichts dafür. Was nicht über Tor geht (UDP, IPv6), ist gesperrt, offene Ports und der gemeinsame Ordner gehen dann nicht."))],
			[T("Abgeschottet"), T("an diesen PC und andere VMs kommt sie nicht"), klein(T(" (ein Filter vor QEMUs NAT, auch über 10.0.2.2 nicht)"))],
			[T("Lokales Netz"), ...(anon ? fest(T("gesperrt"), T("sie kommt nur ins Internet")) : [haken("lan", T("Geräte im lokalen Netz erreichbar (Router, NAS, Drucker)")), nachher])],
			[T("IP-Adresse"), "10.0.2.15/24", klein(T(" (per DHCP)"))],
			anon ? ["DNS", T("macht Tor, die VM selbst fragt niemanden")] : basis && !xp ? ["DNS", T("in der VM, verschlüsselt"), klein(T(" (unbound, per TLS an Quad9 und Mullvad)"))]
				: [T("Router und DNS"), T("10.0.2.2 und 10.0.2.3"), klein(T(" (QEMU spielt sie)"))],
			!anon && [T("Offene Ports"), ports, klein(T(" von allen Geräten im lokalen Netz zu erreichen, gilt sofort")),
				...offen.flatMap(p => [make("br"), make("code", "", `${lanip}:${p.split(":")[1]}`), klein(T` → Port ${p.split(":")[0]} der VM`)])],
			!anon && [T("Aus dem Internet"), make("label", "haken", inet, T(" offene Ports auch aus dem Internet erreichbar (Weiterleitung am Router)")), inetbox,
				make("br"), klein(T("Dann erreicht sie jeder im Internet, auch Angreifer, die ständig alle Adressen absuchen. Nur, was du wirklich teilen willst. SSH lässt das Hilfsprogramm nur hinaus, wenn es keine Passwörter annimmt (SSH-Schlüssel). Beim Ausschalten der VM ist die Weiterleitung weg. ")),
				routerfragen, inetinfo],
			!anon && !xp && [T("SSH-Schlüssel"), c.ssh?.length ? T`${c.ssh.length} eingetragen` : T("keiner"), klein(basis ? T(" (kommen bei jedem Start in die VM, dann geht SSH nur mit ihnen)") : art === "linux" ? T(" (in die VM bringt sie ein Befehl im Terminal)") : ""),
				" ", button(T("Einrichten …"), () => sshblatt(c), "leise")]),
		"USB und Ordner": teil(T("USB und gemeinsamer Ordner"),
			[T("USB-Controller"), auswahl("usb", [["xhci", "USB 3.0 (xHCI)"], ["ehci", "USB 2.0 (EHCI)"], ["uhci", "USB 1.1 (UHCI)"], ["aus", T("keiner (dann eine PS/2-Maus)")]], T("USB-Controller")), nachher],
			[T("USB-Geräte des PCs"), T("werden nicht durchgereicht"), klein(i.wsl ? T(" (WSL sieht die USB-Geräte von Windows nicht)") : "")],
			bleibt ? [T("Gemeinsamer Ordner"), haken("ordner", T("ein Ordner auf dem PC, den auch die VM sieht")), ...(i.smb ? [] : [klein(T(" (dafür fehlt Samba neben QEMU: sudo apt install samba)"))]),
				make("br"), make("code", "", ordnerpfad), " ", button(T("Öffnen"), async () => { const r = await turbo.werkzeug(c.id, "ordner"); if (r.fehler) note(r.fehler); }, "leise"),
				make("br"), klein(T("In der VM: Linux im Dateimanager smb://10.0.2.4/qemu, Windows \\\\10.0.2.4\\qemu. Braucht die Netzwerkkarte.")), nachher] : null),
		Schnittstellen: teil(T("Serielle Schnittstelle"),
			bleibt ? ["COM1", haken("seriell", T("in eine Datei schreiben")), make("br"), make("code", "", i.ordner + sep + c.id + ".seriell.log"),
				make("br"), klein(xp ? T("Was der Linux-Kern darunter meldet, gut zur Fehlersuche.") : basis ? T("Glappa-Linux schreibt dann seine Konsole hinein, gut zur Fehlersuche.") : T("Was das System auf COM1 (ttyS0) ausgibt, etwa mit console=ttyS0.")), nachher] : ["COM1", T("keine")]),
		Schnappschüsse: bleibt ? [make("h4", "", T("Schnappschüsse")), make("div", "bilder", klein(T("Frage das Hilfsprogramm …")))] : teil(T("Schnappschüsse"), ["", T("Diese VM behält nichts, also gibt es auch keine Schnappschüsse.")]),
		Speicherort: teil(T("Speicherort"),
			[T("Wo"), T("nur auf deinem PC")],
			!c.fluechtig && [T("Platte"), make("code", "", i.ordner + sep + c.id + ".qcow2")],
			c.iso && ["CD", make("code", "", i.ordner + sep + "iso" + sep + c.iso)],
			hw.firmware === "uefi" && ["UEFI-Variablen", make("code", "", i.ordner + sep + c.id + ".efivars")],
			fenster && hw.tpm && ["TPM-Chip", make("code", "", i.ordner + sep + c.id + ".tpm")],
			!c.fluechtig && [T("Logdatei"), make("code", "", i.ordner + sep + c.id + ".log")]),
	};
	const seiten = Object.fromEntries(BEREICHE.map(b => [b, make("div", "bereich", ...bereiche[b])]));
	const leiste = make("nav", "bereiche", ...BEREICHE.map(b => Object.assign(button(T(b), () => zeige(b)), { ariaLabel: T(b) })));
	function zeige(b) {
		for (const [k, el] of Object.entries(seiten)) el.hidden = k !== b;
		for (const x of leiste.children) x.classList.toggle("an", x.textContent === T(b));
		if (b === "Schnappschüsse" && bleibt) bilderliste(c, seiten[b].querySelector(".bilder"));
	}
	const box = make("div", "vmdaten vbox", leiste, make("div", "seiten", ...Object.values(seiten)));
	const speichern = () => {
		if (!setname(c, name.value)) { zeige("Allgemein"); return name.focus(); }
		const macneu = mac.value.trim().toLowerCase();
		if (macneu && !/^52:54:00(:[0-9a-f]{2}){3}$/.test(macneu)) { zeige("Netzwerk"); note(T("Die MAC-Adresse fängt mit 52:54:00 an, dann drei Paare wie ab, z. B. 52:54:00:1a:2b:3c.")); return mac.focus(); }
		const liste = pinliste.value.replace(/\s+/g, "");
		if (hw.pinart === "liste" && !/^\d+(-\d+)?(,\d+(-\d+)?)*$/.test(liste)) { zeige("System"); note(T("Kerne wie 2-5 oder 2,4,6.")); return pinliste.focus(); }
		hw.pin = hw.pinart === "auto" ? "auto" : hw.pinart === "liste" ? liste : "";
		hw.platten = weitere.length ? weitere : undefined;
		hw.mac = macneu;
		hw.hz = +hw.hz;
		const neu = {};
		if (hw.vga === "aus" && !hw.durch) hw.vga = STD.vga;
		for (const [k, v] of Object.entries(hw)) if (k !== "pinart" && v !== (k in STD ? STD[k] : { ton: true, ordner: false, seriell: false, mac: "", lan: true }[k])) neu[k] = v;
		Object.assign(c, { mem: +mem.value, cpus: +cpus.value, logo: bildwahl.value, gpu: gpu.checked, hw: neu, notiz: notiz.value.trim() });
		if (cdlw) c.iso = cdlw.wert();
		if (disklw) c.diskette = disklw.wert();
		if ((ablagewahl.value === "einweg") !== einwegan(c)) c.ablage = ablagewahl.value;
		if (tastenwahl.value !== vmtasten(c)) c.tasten = tastenwahl.value;
		if (!anon) {
			c.ports = portliste();
			const raus = inet.checked ? Object.fromEntries(c.ports.filter(p => aussenfeld[p]).map(p => [p, Math.round(+aussenfeld[p].value)]).filter(([, a]) => a > 0 && a < 65536)) : {};
			c.internet = Object.keys(raus).length ? raus : undefined;
			oeffne(m, c);
		}
		keep(c);
		draw();
		if (m) note(T`Gespeichert. Hardware gilt ab dem nächsten Einschalten von „${c.name}“, Ports und Kabel gleich.`);
		show(m ? c.id : null);
	};
	name.onkeydown = e => { if (e.key === "Enter") speichern(); };
	sheet(T("BEARBEITEN"), T`„${c.name}“: was in ihr steckt, wie bei einem echten PC.`, box,
		button(T("Speichern"), speichern), button(T("Zurück"), () => show(m ? c.id : null), "leise"));
	zeige(BEREICHE.includes(auf) ? auf : "Allgemein");
}
/* Fragt nach dem Passwort der Platte, wenn das Hilfsprogramm es braucht (verschluesselt und aus), und versucht es nochmal */
async function mitpasswort(c, fn) {
	let r = await fn(geheimnisse.get(c.id));
	for (let n = 0; r.passwort && n < 3; n++) {
		const p = await new Promise(ok => {
			const f = Object.assign(make("input", ""), { type: "password", placeholder: T("Passwort der Platte"), ariaLabel: T("Passwort der Platte") });
			const box = make("div", "pwfrage", make("p", "", (n ? T("Das stimmt nicht. ") : "") + T`Dafür braucht es das Passwort von „${c.name}“.`), f, button(T("Weiter"), () => { box.remove(); ok(f.value); }), button(T("Abbrechen"), () => { box.remove(); ok(null); }, "leise"));
			f.onkeydown = e => { if (e.key === "Enter") { box.remove(); ok(f.value); } };
			win.sheet.prepend(box);
			f.focus();
		});
		if (p === null) return { fehler: T("Abgebrochen.") };
		r = await fn(p);
		if (!r.passwort) geheimnisse.set(c.id, p);
	}
	return r;
}
/* Schnappschuesse: die Liste im Blatt Bearbeiten, mit Aufnehmen, Zurueckspringen und Loeschen */
async function bilderliste(c, box) {
	const r = await turbo.werkzeug(c.id, "bilder");
	if (!box.isConnected) return;
	if (r.fehler) return box.replaceChildren(make("p", "msg", r.fehler));
	const m = on.get(c.id), gpuan = !!turbo.jetzt?.laufen?.[c.id]?.gpu;
	const name = Object.assign(make("input", ""), { value: T("Stand vom ") + new Date().toLocaleString(ort(), { dateStyle: "short", timeStyle: "short" }).replace(/[^\w .,:+()-]/g, ""), maxLength: 40, ariaLabel: T("Name des Schnappschusses") });
	const zeit = s => new Date(s * 1000).toLocaleString(ort(), { dateStyle: "medium", timeStyle: "short" });
	box.replaceChildren(
		make("p", "erklaer", T("Ein Schnappschuss hält den Stand der VM fest, später springst du mit einem Klick dorthin zurück. ") +
			(m ? (gpuan ? T("Mit 3D-Beschleunigung nimmt QEMU nur die Platte auf, so als wäre der Strom weg gewesen. Ohne 3D kommt auch der Arbeitsspeicher mit.") : r.verschluesselt ? T("Ihre Platte ist verschlüsselt, darum nur die Platte, so als wäre der Strom weg gewesen. Speichere vorher, was offen ist.") : T("Weil sie läuft, kommt auch ihr Arbeitsspeicher mit: offene Programme laufen danach einfach weiter.")) : T("Sie ist aus, also nur die Platte."))),
		make("div", "neubild", name, " ", button(T("Jetzt aufnehmen"), () => schnapp(c, "aufnehmen", name.value.trim(), box))),
		...(r.bilder.length ? r.bilder.slice().reverse().map(b => make("div", "bild",
			make("b", "", b.name), make("small", "", ` ${zeit(b.zeit)} · ${b.ram ? T("mit Arbeitsspeicher (") + mb(Math.round(b.ram / 1048576)) + ")" : T("nur Platte")}`),
			make("span", "knoepfe", button(T("Zurückspringen"), () => schnapp(c, "zurueck", b.name, box)), button(T("Löschen"), () => schnapp(c, "loeschen", b.name, box), "leise"))))
			: [make("p", "", make("small", "", T("Noch keine.")))]));
	name.onkeydown = e => { if (e.key === "Enter") schnapp(c, "aufnehmen", name.value.trim(), box); };
}
async function schnapp(c, was, name, box) {
	const m = on.get(c.id);
	if (was === "zurueck" && !confirm(T`Zu „${name}“ zurückspringen? Was seitdem in „${c.name}“ passiert ist, ist dann weg.`)) return;
	if (was === "loeschen" && !confirm(T`Schnappschuss „${name}“ löschen?`)) return;
	if (was === "aufnehmen" && m?.ready && m.draht) await ctl(m, "sync", "synced");   /* Glappa-Linux: erst alles auf die Platte */
	box?.querySelectorAll("button").forEach(b => b.disabled = true);
	note({ aufnehmen: T("Nehme auf …"), zurueck: T("Springe zurück …"), loeschen: T("Lösche …") }[was]);
	const r = await mitpasswort(c, geheim => turbo.werkzeug(c.id, was, { name, geheim }));
	if (r.fehler) { note(r.fehler); if (box) bilderliste(c, box); return; }
	if (was === "aufnehmen") note(r.ram ? T`„${name}“ ist aufgenommen, mit Arbeitsspeicher.` : T`„${name}“ ist aufgenommen, nur die Platte${r.grund ? T(" (mit 3D-Beschleunigung geht es nicht anders)") : ""}.`);
	if (was === "loeschen") note(T`„${name}“ ist gelöscht.`);
	if (was === "zurueck") {
		if (r.neustart && m) { note(T`Zurück auf „${name}“, sie startet neu …`); await halt(m); await ending.get(c.id); open(c); return; }
		if (r.ok === "starten") { laden.set(c.id, r.laden); note(T`Zurück auf „${name}“, sie macht genau dort weiter …`); open(c); return; }
		note(T`Zurück auf „${name}“.`);
	}
	if (box?.isConnected) bilderliste(c, box);
}
/* Klonen: eine unabhaengige Kopie mit allem darin, sie steht danach gleich in der Uebersicht */
async function klonen(c) {
	if (on.has(c.id)) return note(T("Schalte sie zum Klonen erst aus."));
	note(T`Klone „${c.name}“, bei einer großen Platte dauert das etwas …`);
	const r = await turbo.werkzeug(c.id, "klonen", { name: newname((c.name + " (Kopie)").slice(0, 30)) });
	if (r.fehler) return note(T("Klonen ging nicht: ") + r.fehler);
	await pcfrag();
	const k = all.find(x => x.id === r.ok);
	if (k) { for (const n of ["mem", "cpus", "gpu", "logo", "iso", "diskette", "bit", "verschluesselt", "notiz"]) if (c[n] !== undefined) k[n] = c[n]; k.hw = { ...(c.hw || {}) }; delete k.hw.mac; keep(k); draw(); }
	note(T`„${k?.name || T("Die Kopie")}“ ist fertig.`);
}
/* ── Werkzeuge einer laufenden schnellen VM (Menue ⋮, Werkzeuge) ── */
async function werkzeug(m, was, gut) {
	const r = await turbo.werkzeug(m.c.id, was);
	note(r.fehler || gut);
	return r;
}
async function frieren(m) {
	const r = await turbo.werkzeug(m.c.id, m.eis ? "tauen" : "frieren");
	if (r.fehler) return note(r.fehler);
	m.eis = r.ok === "frieren";
	m.desk?.el.classList.toggle("eis", m.eis);
	zahlen(m.c);
	note(m.eis ? T`„${m.c.name}“ ist eingefroren: sie rechnet nichts mehr, alles bleibt so, wie es ist. Auftauen im Menü ⋮.` : T`„${m.c.name}“ läuft weiter.`);
}
/* Alpine Linux einfrieren: Ihr ganzer Speicher kommt neben ihre Platte im Browser (kern/rechner.js), dann ist sie aus. Beim
 * naechsten Einschalten geht es genau dort weiter, auch nach einem Neustart des PCs. */
async function vereise(m) {
	const { c } = m, n = m.welt?.zahl?.() || 0;
	if (!m.ready) return note(T("Dafür muss sie laufen."));
	if (m.friert || n && !confirm(T`„${c.name}“ einfrieren? Programme mit Fenster (${n}) und alles, was die Grafikkarte benutzt, gehen dabei zu, speichere dort vorher. Alles in der Shell läuft später weiter.`)) return;
	m.friert = true;
	m.el.classList.add("friert");
	say(m, T("friert ein …"));
	try {
		const mb = await m.q.einfrieren(n > 0);
		c.eis = true;
		keep(c);
		await halt(m);
		note(T`„${c.name}“ ist eingefroren (${mb} MB). Beim nächsten Einschalten geht es genau dort weiter.`);
	} catch (e) {
		console.warn("Einfrieren:", e);
		m.friert = false;
		m.el.classList.remove("friert");
		say(m, "");
		const hing = /, (\S+)\[\d+\]\S* did not park/.exec(e.message)?.[1];
		note(hing ? T`Einfrieren geht gerade nicht wegen „${hing}“. Ist es mit Strg+Z angehalten? Hol es mit „fg“ zurück oder beende es.` : /holds them|virtio|gpu/i.test(e.message) ? T("Einfrieren geht gerade nicht: Ein Programm zeichnet auf der Grafikkarte. Schließ es und versuch es nochmal.") : T("Einfrieren ging nicht, sie läuft weiter: ") + e.message);
	}
}
/* Den eingefrorenen Stand wegwerfen und normal hochfahren. Die Dateien bleiben */
async function auftauweg(c) {
	if (!confirm(T`„${c.name}“ neu starten? Was eingefroren war, ist dann weg, wie nach dem Ausschalten. Deine Dateien bleiben.`)) return;
	const d = await UserDisk.open(c.id);
	if (d.db) await d.eisweg();
	d.close();
	delete c.eis;
	keep(c);
	open(c);
}
async function fotografieren(m) {
	try {
		const b = await turbo.foto(m.c.id, m.rfb);
		save(b, `${m.c.name.replace(/[\\/:*?"<>|]/g, "_")} ${new Date().toLocaleString("sv").replace(/:/g, "-")}.png`);
		note(T("Bildschirmfoto gespeichert."));
	} catch (e) { note(T("Bildschirmfoto ging nicht: ") + e.message); }
}
/* Windows XP und Server 2003 haben keinen Treiber, der dem Fenster folgt. Ihr eigener kann aber jede Groesse, die im BIOS der Grafikkarte steht,
 * und das Hilfsprogramm schreibt beim Einschalten die hinein, die hier gebraucht werden (xpmodi, vmturbo.py vgabios). XP versteckt alles ueber
 * 1920 x 1080, weil der Monitor von QEMU sich kleiner beschreibt. aufl.exe (tools/aufl/aufl.c) hebt das auf und stellt die Groesse ein: Es kommt
 * einmal als CD hinein, die Seite oeffnet "Ausfuehren" und tippt den Aufruf. Mit "folgen" bleibt es unsichtbar da, und die Seite sagt ihm jede neue
 * Fenstergroesse mit Strg+Alt+Umschalt und neun Buchstaben (turbo.js ziffern). c.schirm: { folgt, zoom } */
const xpschirm = c => ["alt", "alt64"].includes(profil(c)) && (!!c.xp || winvm(c) && XPWIN.test(c.iso + " " + c.name)) && (c.hw?.vga || "std") === "std";
const AUFLEXE = was => `cmd /c for %d in (D E F G H I J K) do if exist %d:\\aufl.exe start %d:\\aufl.exe ${was}`;
const AUFLOESUNGEN = [[2560, 1600], [2560, 1440], [1920, 1200], [1920, 1080], [1680, 1050], [1600, 1200], [1600, 900], [1440, 900], [1280, 1024], [1280, 800], [1024, 768], [800, 600]];
/* So gross soll XP sein, damit es w x h (Punkte der Seite) fuellt. zoom 125: alles ein Viertel groesser, XP bekommt entsprechend weniger Platz */
const xpziel = (m, w, h, zoom = m.c.schirm?.zoom || 100) => {
	const [b, q] = schirmgroesse(m, w, h), f = Math.max(100 / zoom, 640 / b, 480 / q);        /* kleiner als 640 x 480 kann XP nicht: dann lieber etwas verkleinert als mit Rand */
	return [Math.floor(b * f / 8) * 8, Math.floor(q * f)];
};
/* Die Groessen fuer das BIOS: dieses Fenster, das Vollbild und die letzten Fenster, je in jeder Vergroesserung, die infrage kommt */
function xpmodi(m, w, h) {
	const z = m.c.schirm?.zoom || 100, l = [xpziel(m, w, h), xpziel(m, screen.width, screen.height), ...(m.c.schirm?.zuletzt || []), ...[100, 125, 150].filter(x => x !== z).map(x => xpziel(m, w, h, x))];
	return l.filter((a, i) => l.findIndex(b => b[0] === a[0] && b[1] === a[1]) === i).slice(0, 12);
}
const xpgenau = (r, [b, h]) => Math.abs(r._fbWidth - b) < 9 && Math.abs(r._fbHeight - h) < 3;
async function xpfolge(m, w, h, mal = 0) {
	const r = m.rfb, c = m.c, ziel = r && xpziel(m, w, h), nr = m.xpnr = (m.xpnr || 0) + 1;
	if (!r || !c.schirm?.folgt || xpgenau(r, ziel)) return;
	const war = r._fbWidth + "x" + r._fbHeight, wunsch = ziel.join("x");
	if (m.xpstand === wunsch + "=" + war) return;                                  /* darauf hat es schon die beste gewaehlt */
	await turbo.ziffern(r, turbo.pruefziffern(...ziel));
	await new Promise(ok => setTimeout(ok, 3500));
	if (nr !== m.xpnr || m.rfb !== r) return;
	if (r._fbWidth + "x" + r._fbHeight !== war || mal > 3) {
		m.xpstand = wunsch + "=" + r._fbWidth + "x" + r._fbHeight;
		const l = [ziel, ...(c.schirm.zuletzt || []).filter(a => a.join("x") !== wunsch)].slice(0, 6);
		c.schirm = { ...c.schirm, zuletzt: l };
		return keep(c);
	}
	setTimeout(() => nr === m.xpnr && m.rfb === r && xpfolge(m, w, h, mal + 1), 20000);   /* Windows faehrt vielleicht noch hoch */
}
/* Der Mauszeiger von Windows XP: aufl.exe ab Fassung 2 meldet ihn, die Seite zeichnet ihn selbst (turbo.js eigenermaus). Geht nur, wenn sie mit
 * Hilfsprogramm 36 eingeschaltet wurde. Ab Fassung 3 gibt es in Spielen auch die Mausschritte ein (vmturbo.py Zeigerdraht). Laeuft dort noch
 * eine alte Fassung, steht einmal da, wie man die neue bekommt */
const AUFLFASSUNG = 3;
function xpzeiger(m) {
	let kann;
	return async n => {
		kann ??= turbo.frag().then(i => !!i?.laufen?.[m.c.id]?.xpzeiger);
		if (!await kann) return { nie: true };
		const z = await turbo.zeiger(m.c.id, n), da = !z.form || z.form === "fort" ? 0 : z.maus ? 3 : 2;
		if (da && m.c.schirm?.fassung !== da) { m.c.schirm = { ...m.c.schirm, fassung: da }; keep(m.c); }
		const s = m.c.schirm;
		if (!n && !z.fehlt && !z.aus && s?.folgt && (s.fassung || 0) < AUFLFASSUNG && s.gesagt !== AUFLFASSUNG) {
			m.c.schirm = { ...s, gesagt: AUFLFASSUNG };
			keep(m.c);
			hinweis(T("Neu: In Spielen reagiert die Maus sofort, und kein Schwenk geht verloren. Einmal ⋮, Werkzeuge, „Auflösung …“, Umstellen, dann geht es."));
		}
		return z;
	};
}
/* XP so gross stellen wie das Fenster (es folgt ihm dann) oder fest auf [b, h]. eilig, der Knopf im Vollbild: laeuft aufl.exe dort schon, egal welche
 * Fassung, genuegt ihm die neue Groesse. Als PC bleibt das Vollbild, wie es ist */
async function xpstellen(m, { fest = null, zoom = m.c.schirm?.zoom || 100, kb = vmtasten(m.c), eilig = false } = {}) {
	const c = m.c, r = m.rfb, folgt = !fest, schon = folgt && (eilig ? c.schirm?.folgt || c.schirm?.fassung : c.schirm?.folgt && c.schirm.fassung === AUFLFASSUNG);
	if (!r) return;
	if (kb !== vmtasten(c)) c.tasten = kb;
	c.schirm = { ...c.schirm, folgt, zoom };
	keep(c);
	m.xpstand = "";
	if (!m.pc) { show(c.id); if (m.home != null) view(1 << m.home); }
	focus(m.desk || win);
	await new Promise(ok => setTimeout(ok, 500));
	const box = m.el.querySelector(".vnc") || m.el, ziel = fest || xpziel(m, box.clientWidth, box.clientHeight), war = r._fbWidth + "x" + r._fbHeight;
	const anders = () => r._fbWidth + "x" + r._fbHeight !== war || xpgenau(r, ziel), warte = async sek => { for (let i = 0; i < sek * 4 && !anders(); i++) await new Promise(ok => setTimeout(ok, 250)); return anders(); };
	const fertig = () => {
		m.xpstand = ziel.join("x") + "=" + r._fbWidth + "x" + r._fbHeight;
		if (!folgt) return hinweis(T`„${c.name}“ läuft jetzt mit ${r._fbWidth} × ${r._fbHeight}. In voller Größe siehst du das mit „Als PC benutzen (Vollbild)“.`);
		c.schirm = { ...c.schirm, zuletzt: [ziel, ...(c.schirm.zuletzt || []).filter(a => a.join("x") !== ziel.join("x"))].slice(0, 6) };
		keep(c);
		hinweis(!xpgenau(r, ziel) ? T`„${c.name}“ folgt jetzt dem Fenster, so gut es gerade geht. Ganz ohne Rand passt es, sobald du sie einmal ausschaltest und wieder einschaltest.`
			: m.pc ? T`Fertig. Das Bild ist jetzt so groß wie dein Bildschirm: ${r._fbWidth} × ${r._fbHeight}.` : T`„${c.name}“ folgt jetzt dem Fenster.`);
	};
	m.pc ? hinweis(T("Einen Moment, das Bild wird angepasst …")) : status("note", T`„${c.name}“ wird umgestellt …`);
	m.xpnr = (m.xpnr || 0) + 1;
	if (schon) { await turbo.ziffern(r, turbo.pruefziffern(...ziel)); if (await warte(4)) return fertig(); }   /* das Programm laeuft schon */
	let da = {};
	try {
		const f = await fetch("term/aufl.exe");
		if (f.ok) da = await wirt(c).gib(c.id, new File([await f.blob()], "aufl.exe"), 0, 1, () => {});
	} catch { /* unten */ }
	if (!da.ok) return hinweis(da.fehler || T("Das kleine Programm zum Umstellen ließ sich nicht in die VM geben."));
	await new Promise(ok => setTimeout(ok, 4000));                          /* bis Windows die CD bemerkt */
	turbo.loslassen(r);
	r.sendKey(0xFFEB, "MetaLeft", true); r.sendKey(0x72, "KeyR"); r.sendKey(0xFFEB, "MetaLeft", false);   /* Ausfuehren */
	await new Promise(ok => setTimeout(ok, 1200));
	await turbo.tippe(r, AUFLEXE((folgt ? "folgen " : "") + ziel.join(" ")) + "\n", kb, () => {}, { win: true });
	if (await warte(10)) return fertig();
	hinweis(T`„${c.name}“ steht noch auf ${r._fbWidth} × ${r._fbHeight}. Ist Windows angemeldet und der Desktop zu sehen? Dann bitte noch einmal.`);
}
/* Im Vollbild ist das Bild von XP kleiner als der Bildschirm: sagen, was los ist, und ein Knopf, der es richtet. Folgt es sonst dem Fenster und tut es
 * gerade nicht, bestimmt ein Spiel die Groesse */
function xpzuklein(m, ist, [w, h]) {
	const passend = () => xpstellen(m, { eilig: true });
	if (m.gefangen || m.c.schirm?.folgt) return hinweis(T`Das Bild ist nur ${ist}, dein Bildschirm kann ${w} × ${h}. Läuft gerade ein Spiel? Dann stell es im Spiel ein: Einstellungen, Video oder Grafik, Auflösung ${w} × ${h}.`,
		...(m.gefangen ? [] : [[T("Kein Spiel: Bild passend machen"), passend]]));
	hinweis(T`Das Bild ist kleiner als dein Bildschirm: Windows zeigt ${ist}, dein Bildschirm kann ${w} × ${h}. Ein Klick, und es passt.`, [T("Bild passend machen"), passend], [T("So lassen"), () => focus(m.desk || win)]);
}
function aufloesung(m) {
	const c = m.c, dpr = window.devicePixelRatio || 1, sb = Math.round(screen.width * dpr), sh = Math.round(screen.height * dpr);
	const liste = (name, werte, jetzt) => { const l = Object.assign(document.createElement("select"), { ariaLabel: name }); for (const [v, t] of werte) l.append(Object.assign(document.createElement("option"), { value: v, textContent: t, selected: String(v) === String(jetzt) })); return l; };
	const wahl = liste(T("Auflösung"), [["folgt", T("dem Fenster folgen (füllt es ganz)")], ...AUFLOESUNGEN.map(a => [a.join("x"), a.join(" × ") + (a[0] === sb && a[1] === sh ? T(" (dein Bildschirm)") : a[0] > sb || a[1] > sh ? T(" (größer als dein Bildschirm)") : "")])], "folgt");
	const zoom = liste(T("Vergrößerung"), [[100, "100 %"], [125, "125 %"], [150, "150 %"], [175, "175 %"], [200, "200 %"]], c.schirm?.zoom || 100);
	const kb = liste(T("Tastatur in der VM"), [["de", T("Deutsch (QWERTZ)")], ["us", "US (QWERTY)"]], vmtasten(c));
	const los = () => xpstellen(m, { fest: wahl.value === "folgt" ? null : wahl.value.split("x").map(Number), zoom: +zoom.value, kb: kb.value });
	wahl.onchange = () => { zoom.disabled = wahl.value !== "folgt"; };
	sheet(T("AUFLÖSUNG"), T`Stellt den Bildschirm von „${c.name}“ ein. Am besten folgt er dem Fenster: ohne schwarze Ränder, auch im Vollbild. Ist die Schrift zu klein, nimm eine Vergrößerung.`,
		make("div", "vmdaten", make("dl", "", make("dt", "", T("Auflösung")), make("dd", "", wahl), make("dt", "", T("Vergrößerung")), make("dd", "", zoom), make("dt", "", T("Tastatur der VM")), make("dd", "", kb)),
			make("p", "", make("small", "", T("Windows muss angemeldet sein. Beim ersten Mal legt die Seite eine CD mit einem kleinen Programm ein, öffnet „Ausführen“ und startet es.")))),
		button(T("Umstellen"), los), button(T("Zurück"), () => show(c.id), "leise"));
}
/* Bildschirm mitwachsen lassen: Mint, Ubuntu, Debian bekommen jede neue Fenstergroesse von QEMU als bevorzugte Aufloesung
 * gemeldet (turbo.js melden, virtio-gpu), Xfce und andere nehmen sie aber nicht von selbst. Ein kleiner Waechter in der VM ruft
 * dann xrandr --auto. Eingerichtet wird er mit einem Befehl, den die Seite ins Terminal der VM tippt (gepackt, base64), ohne
 * Passwort, nur fuer den Benutzer, er startet danach mit der Anmeldung. Abschalten in der VM:
 *   rm ~/.config/autostart/glappa-bildschirm.desktop ~/.local/bin/glappa-bildschirm; pkill -f bin/glappa-bildschirm */
const WAECHTER = `mkdir -p ~/.local/bin ~/.config/autostart
cat > ~/.local/bin/glappa-bildschirm <<'X'
#!/bin/sh
passe() { a=$(xrandr 2>/dev/null | awk '/ connected/ { print $1; exit }'); [ -n "$a" ] && xrandr --output "$a" --auto; }
passe
udevadm monitor --kernel --subsystem-match=drm 2>/dev/null | while read -r z; do case $z in *change*) sleep 0.3; passe ;; esac; done
X
chmod +x ~/.local/bin/glappa-bildschirm
printf '[Desktop Entry]\nType=Application\nName=Glappa Bildschirm\nExec=%s\nNoDisplay=true\n' "$HOME/.local/bin/glappa-bildschirm" > ~/.config/autostart/glappa-bildschirm.desktop
pkill -f bin/glappa-bildschirm
(setsid ~/.local/bin/glappa-bildschirm >/dev/null 2>&1 </dev/null &)
echo "Fertig: der Bildschirm folgt jetzt dem Fenster."
`;
async function waechterbefehl() {
	const z = new Uint8Array(await new Response(new Blob([WAECHTER]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer());
	let b = "";
	for (const x of z) b += String.fromCharCode(x);
	return ` echo ${btoa(b)} | base64 -d | gunzip | sh\n`;   /* mit Leerzeichen vorn: bleibt nicht in der Befehlsliste der Shell */
}
function mitwachsen(m) {
	if (profil(m.c) === "windows") return mitwachsenwin(m);
	const c = m.c, kb = Object.assign(document.createElement("select"), { ariaLabel: T("Tastatur in der VM") });
	for (const [v, t] of [["de", T("Deutsch (QWERTZ)")], ["us", "US (QWERTY)"]]) kb.append(Object.assign(document.createElement("option"), { value: v, textContent: t, selected: v === (tastatur() === "de" ? "de" : "us") }));
	const zeige = () => { show(c.id); if (m.home != null) view(1 << m.home); focus(m.desk || win); };
	const terminal = () => { const r = m.rfb; if (!r) return; zeige(); turbo.loslassen(r);
		r.sendKey(0xFFE3, "ControlLeft", true); r.sendKey(0xFFE9, "AltLeft", true); r.sendKey(0x74, "KeyT"); r.sendKey(0xFFE9, "AltLeft", false); r.sendKey(0xFFE3, "ControlLeft", false); };
	const los = async () => {
		if (!m.rfb) return;
		const befehl = await waechterbefehl();
		zeige();
		await new Promise(r => setTimeout(r, 400));
		const fehlt = await turbo.tippe(m.rfb, befehl, kb.value, p => status("note", T`Richte in „${c.name}“ ein … ${p} %`));
		note(fehlt ? T("Einige Zeichen gibt es auf dieser Tastatur nicht. Stimmt die Tastatur der VM?") : T`Eingerichtet: der Bildschirm von „${c.name}“ folgt jetzt ihrem Fenster, auch nach dem nächsten Start.`);
		setTimeout(() => m.rfb?.passend?.(), 1500);   /* die jetzige Groesse noch einmal melden */
	};
	sheet(T("BILDSCHIRM MITWACHSEN LASSEN"), T`„${c.name}“ bekommt jede neue Größe ihres Fensters gemeldet, übernimmt sie aber nicht von selbst. Ein kleiner Wächter in der VM erledigt das. Einmal einrichten genügt, ohne Passwort; danach startet er mit der Anmeldung.`,
		make("div", "vmdaten", make("dl", "",
			make("dt", "", "1."), make("dd", "", T("In der VM anmelden und ein Terminal öffnen: "), button(T("Terminal öffnen"), terminal, "leise"), make("small", "", " (Strg+Alt+T)")),
			make("dt", "", "2."), make("dd", "", T("Tastatur der VM: "), kb),
			make("dt", "", "3."), make("dd", "", button(T("Einrichten"), los), make("small", "", T(" tippt einen Befehl ins Terminal und drückt Enter")))),
			make("p", "", make("small", "", T("Abschalten in der VM: rm ~/.config/autostart/glappa-bildschirm.desktop")))),
		button(T("Zurück"), () => show(m ? c.id : null), "leise"));
}
/* Windows 10/11 fuehrt die Aufloesung selbst nach, sobald der Grafiktreiber von der Treiber-CD da ist: viogpudo fuer virtio-vga und sein
 * Dienst VioGpuSrv, der jede neue Groesse von QEMU (turbo.js melden) einstellt, den installiert das Paket nur mit ADDLOCAL=ALL.
 * Neue Windows-VMs bekommen beides schon beim Setup (vmturbo.py ANTWORT, TREIBER_SKRIPT). Ein Windows, das vorher installiert
 * wurde, holt es hier nach: die Seite oeffnet in der VM "Ausfuehren" (Windows+R) und tippt den Befehl, der das Treiberpaket von
 * der CD installiert. Windows fragt einmal nach (Administrator).
 * Welche Grafikkarte sie jetzt hat, sagt das Hilfsprogramm (laufen.vga, leer: weiss es nicht), welche sie bekommt, c.hw.vga. */
const WINTREIBER = "cmd /c for %d in (D E F G H I J K L M N) do @if exist %d:\\virtio-win-gt-x64.msi msiexec /i %d:\\virtio-win-gt-x64.msi ADDLOCAL=ALL /passive /norestart";
const winvga = c => ({ soll: c.hw?.vga || "virtio", ist: turbo.jetzt?.laufen?.[c.id]?.vga || "" });
function mitwachsenwin(m) {
	const c = m.c, { soll, ist } = winvga(c), kb = Object.assign(document.createElement("select"), { ariaLabel: T("Tastatur in der VM") });
	for (const [v, t] of [["de", T("Deutsch (QWERTZ)")], ["us", "US (QWERTY)"]]) kb.append(Object.assign(document.createElement("option"), { value: v, textContent: t, selected: v === (tastatur() === "de" ? "de" : "us") }));
	const zeige = () => { show(c.id); if (m.home != null) view(1 << m.home); focus(m.desk || win); };
	const los = async () => {
		const r = m.rfb;
		if (!r) return;
		zeige();
		await new Promise(ok => setTimeout(ok, 400));
		turbo.loslassen(r);
		r.sendKey(0xFFEB, "MetaLeft", true); r.sendKey(0x72, "KeyR"); r.sendKey(0xFFEB, "MetaLeft", false);   /* Ausfuehren */
		await new Promise(ok => setTimeout(ok, 1200));
		const fehlt = await turbo.tippe(r, WINTREIBER + "\n", kb.value, p => status("note", T`Tippe in „${c.name}“ … ${p} %`));
		note(fehlt ? T("Einige Zeichen gibt es auf dieser Tastatur nicht. Stimmt die Tastatur der VM?")
			: ist && ist !== "virtio" ? T`Getippt. Windows fragt gleich nach: „Ja“. Danach „${c.name}“ einmal ausschalten und wieder einschalten, dann bekommt sie virtio-vga.`
			: T`Getippt. Windows fragt gleich nach: „Ja“. Das Bild wird kurz schwarz, danach folgt es dem Fenster.`);
		for (const t of [20, 45, 90]) setTimeout(() => m.rfb?.passend?.(), t * 1000);   /* die jetzige Groesse nochmal melden, sobald der Treiber da ist */
	};
	const anzeige = button(T("Anzeige einstellen"), () => editfast(c, "Anzeige"), "leise");
	sheet(T("BILDSCHIRM MITWACHSEN LASSEN"), T`Windows passt sein Bild dem Fenster an, sobald der Grafiktreiber von der Treiber-CD installiert ist. Neue Windows-VMs bekommen ihn schon beim Setup, hier holst du ihn nach. Einmal genügt.`,
		make("div", "vmdaten",
			...(soll !== "virtio" ? [make("p", "msg", T("Unter Bearbeiten, Anzeige, ist eine andere Grafikkarte als virtio-vga eingestellt. Mit ihr bleibt Windows bei einer festen Größe. "), anzeige)]
				: ist && ist !== "virtio" ? [make("p", "msg", T`„${c.name}“ läuft noch mit der Grafikkarte von früher (VGA). Den Treiber kannst du schon installieren, mitwachsen tut das Bild nach dem nächsten Einschalten.`)] : []),
			make("dl", "",
				make("dt", "", "1."), make("dd", "", T("In Windows anmelden, bis der Desktop da ist.")),
				make("dt", "", "2."), make("dd", "", T("Tastatur der VM: "), kb),
				make("dt", "", "3."), make("dd", "", button(T("Treiber installieren"), los), make("small", "", T(" öffnet „Ausführen“ (Windows+R), tippt den Befehl und drückt Enter"))),
				make("dt", "", "4."), make("dd", "", T("Windows fragt, ob das Programm Änderungen vornehmen darf: „Ja“. Dass dort „Herausgeber: Unbekannt“ steht, ist bei diesem Paket so."))),
			make("p", "", make("small", "", T("Von Hand: im Explorer das Laufwerk „virtio-win“ öffnen und virtio-win-gt-x64.msi starten.")))),
		button(T("Zurück"), () => show(m ? c.id : null), "leise"));
}
/* SSH mit Schluessel statt Passwort (ssh.js): Schluessel erzeugen oder einfuegen, c.ssh merkt die oeffentlichen. Glappa-Linux (64-Bit)
 * bekommt sie sofort und bei jedem Start ueber den Draht (/etc/glappa/ssh), dropbear nimmt dann kein Passwort mehr. Mint, Ubuntu
 * und Debian haben keinen Draht: die Seite tippt einen Befehl ins Terminal der VM (ssh.befehl), der sie eintraegt und den
 * SSH-Server auf nur Schluessel stellt. Der private Schluessel bleibt nirgends liegen, nur in der Datei des Besuchers. */
function sshblatt(c) {
	const m = on.get(c.id), basis = !!systems[c.os].basis, linux = profil(c) === "linux" && !basis;
	const klein = t => make("small", "", t), liste = make("div", "platten"), geheim = make("div", "");
	const feld = Object.assign(make("textarea", "notiz"), { rows: 3, maxLength: 20000, placeholder: T("ssh-ed25519 AAAA… (der öffentliche Schlüssel, eine Zeile je Schlüssel)"), ariaLabel: T("Öffentliche Schlüssel") });
	const schluessel = [...(c.ssh || [])];
	const zeigen = async () => liste.replaceChildren(...(schluessel.length
		? await Promise.all(schluessel.map(async (k, n) => make("div", "platte", make("code", "", await ssh.fingerabdruck(k)), klein(k.split(" ")[2] || ""),
			button(T("Entfernen"), () => { schluessel.splice(n, 1); merken(); }, "leise"))))
		: [klein(T("Noch keiner: SSH nimmt Passwörter an."))]));
	const merken = () => {
		c.ssh = schluessel.slice(0, 20);
		keep(c);
		if (basis && m?.draht) ctl(m, ssh.draht(c.ssh));
		zeigen();
	};
	const erzeugen = async () => {
		if (!await ssh.kann()) return note(T("Dieser Browser kann noch keine Ed25519-Schlüssel erzeugen (Chrome ab 137, Firefox ab 129, Safari ab 17). Mach einen mit ssh-keygen -t ed25519 und füge den öffentlichen Teil (.pub) ein."));
		const p = await ssh.paar(c.name), datei = "id_ed25519_" + (ssh.sauber(c.name) || "glappa");
		schluessel.push(p.oeffentlich);
		merken();
		geheim.replaceChildren(make("p", "msg", T("Dein privater Schlüssel. Er ist nirgends gespeichert, auch nicht hier: jetzt herunterladen oder kopieren. Wer ihn hat, kommt in die VM.")),
			Object.assign(make("textarea", "notiz"), { rows: 8, readOnly: true, value: p.privat, ariaLabel: T("Privater Schlüssel") }),
			make("p", "", button(T("Herunterladen"), () => save(new Blob([p.privat], { type: "application/octet-stream" }), datei)), " ",
				button(T("Kopieren"), async () => { try { await navigator.clipboard.writeText(p.privat); note(T("Kopiert.")); } catch { note(T("Kopieren ging nicht: markieren und Strg+C.")); } }, "leise")),
			make("p", "", klein(T`Unter Linux und macOS danach: chmod 600 ${datei}`)));
	};
	const einfuegen = () => {
		const r = ssh.lies(feld.value);
		for (const k of r.gut) if (!schluessel.some(x => x.split(" ")[1] === k.split(" ")[1])) schluessel.push(k);
		if (r.schlecht.length) note(T`Das ist kein öffentlicher SSH-Schlüssel: ${r.schlecht.join(", ")}`);
		if (r.gut.length) { feld.value = ""; merken(); }
	};
	const [lanip, ...offen] = (m?.lanline || "").split(" ");
	const p22 = offen.find(x => x.startsWith("22:"))?.split(":")[1];
	const anmelden = p22 ? [make("p", "", T("Anmelden aus dem lokalen Netz: "), make("code", "", `ssh -i ${"id_ed25519_" + (ssh.sauber(c.name) || "glappa")} -p ${p22} BENUTZER@${lanip}`))]
		: [make("p", "", klein(T("Damit man von anderen Geräten hineinkommt: Port 22 öffnen (Bearbeiten, Netzwerk, Offene Ports)") + (basis ? T(" oder in der VM: netz ssh.") : ".")))];
	let wie;
	if (basis) wie = [make("p", "", klein(T("Glappa-Linux bekommt die Schlüssel sofort und bei jedem Start. Solange einer eingetragen ist, nimmt SSH (dropbear) kein Passwort an.")
		+ (m?.sshlage ? T` Die VM sagt: ${m.sshlage.split(" ")[0]} Schlüssel, SSH ${m.sshlage.split(" ")[1] === "an" ? T("läuft") : T("aus")}.` : "")))];
	else if (linux) {
		const kb = Object.assign(document.createElement("select"), { ariaLabel: T("Tastatur in der VM") });
		for (const [v, t] of [["de", T("Deutsch (QWERTZ)")], ["us", "US (QWERTY)"]]) kb.append(Object.assign(document.createElement("option"), { value: v, textContent: t, selected: v === (tastatur() === "de" ? "de" : "us") }));
		const zeige = () => { show(c.id); if (m.home != null) view(1 << m.home); focus(m.desk || win); };
		const terminal = () => { const r = m?.rfb; if (!r) return note(T("Die VM ist aus.")); zeige(); turbo.loslassen(r);
			r.sendKey(0xFFE3, "ControlLeft", true); r.sendKey(0xFFE9, "AltLeft", true); r.sendKey(0x74, "KeyT"); r.sendKey(0xFFE9, "AltLeft", false); r.sendKey(0xFFE3, "ControlLeft", false); };
		const eintragen = async () => {
			if (!m?.rfb) return note(T("Die VM ist aus. Erst einschalten, anmelden und ein Terminal öffnen."));
			if (!schluessel.length) return note(T("Erst einen Schlüssel erzeugen oder einfügen."));
			zeige();
			await new Promise(r => setTimeout(r, 400));
			const fehlt = await turbo.tippe(m.rfb, " " + ssh.befehl(schluessel), kb.value, p => status("note", T`Tippe in „${c.name}“ … ${p} %`));
			note(fehlt ? T("Einige Zeichen gibt es auf dieser Tastatur nicht. Stimmt die Tastatur der VM?") : T("Eingetippt. Die VM fragt jetzt nach deinem Passwort (sudo) und sagt am Ende, ob SSH nur noch Schlüssel annimmt."));
		};
		wie = [make("dl", "",
			make("dt", "", "1."), make("dd", "", T("In der VM anmelden und ein Terminal öffnen: "), button(T("Terminal öffnen"), terminal, "leise"), klein(" (Strg+Alt+T)")),
			make("dt", "", "2."), make("dd", "", T("Tastatur der VM: "), kb),
			make("dt", "", "3."), make("dd", "", button(T("In die VM eintragen"), eintragen), klein(T(" tippt einen Befehl: trägt die Schlüssel in ~/.ssh/authorized_keys ein, installiert den SSH-Server, wenn er fehlt, und stellt ihn auf nur Schlüssel. Fragt einmal nach deinem Passwort (sudo).")))),
			make("p", "", klein(T("Einen Schlüssel wieder herausnehmen: in der VM seine Zeile in ~/.ssh/authorized_keys löschen. Passwörter wieder erlauben: sudo rm /etc/ssh/sshd_config.d/00-glappa.conf")))];
	}
	else wie = [make("p", "", klein(profil(c) === "windows"
		? "Windows trägt die Seite nichts ein. Mit dem OpenSSH-Server von Windows gehören die Schlüssel von Administratoren nach C:\\ProgramData\\ssh\\administrators_authorized_keys, Passwörter schaltet dort PasswordAuthentication no in sshd_config ab."
		: T("Bei diesem System trägt die Seite nichts ein: den öffentlichen Schlüssel in der VM selbst nach ~/.ssh/authorized_keys schreiben.")))];
	zeigen();
	sheet(T("SSH-SCHLÜSSEL"), T`„${c.name}“: Anmeldung per SSH mit Schlüssel statt Passwort. Der öffentliche Teil kommt in die VM, den privaten behältst nur du.`,
		make("div", "vmdaten ganz",
			make("h4", "", T("Eingetragen")), liste,
			make("h4", "", T("Dazu")), make("p", "", button(T("Neues Schlüsselpaar erzeugen"), erzeugen), klein(T(" Ed25519, hier im Browser"))), geheim,
			feld, make("p", "", button(T("Einfügen"), einfuegen, "leise"), klein(T(" einen eigenen öffentlichen Schlüssel, etwa aus ~/.ssh/id_ed25519.pub"))),
			make("h4", "", T("In die VM")), ...wie, ...anmelden),
		button(T("Zurück"), () => editfast(c, "Netzwerk"), "leise"));
}
/* Text eintippen: fuer alles, wo die gemeinsame Zwischenablage nicht hinkommt (Installer, Konsole, Windows ohne Treiber) */
function tippen(m) {
	const c = m.c, feld = Object.assign(make("textarea", "notiz"), { rows: 6, maxLength: 20000, placeholder: T("Text hier hineinschreiben oder einfügen (Strg+V)"), ariaLabel: T("Text zum Eintippen") });
	const kb = Object.assign(document.createElement("select"), { ariaLabel: T("Tastatur in der VM") });
	for (const [v, t] of [["de", T("Deutsch (QWERTZ)")], ["us", "US (QWERTY)"]]) kb.append(Object.assign(document.createElement("option"), { value: v, textContent: t, selected: v === vmtasten(c) }));
	const enter = Object.assign(make("input", ""), { type: "checkbox" });
	const los = async () => {
		const text = feld.value + (enter.checked ? "\n" : "");
		if (!text || !m.rfb) return;
		show(c.id);
		if (m.home != null) view(1 << m.home);
		focus(m.desk || win);
		await new Promise(r => setTimeout(r, 300));
		if (kb.value !== vmtasten(c)) { c.tasten = kb.value; keep(c); }
		const fehlt = await turbo.tippe(m.rfb, text, kb.value, p => status("note", T`Tippe in „${c.name}“ … ${p} %`), { win: winvm(c) });
		note(fehlt ? T`Getippt. ${fehlt} Zeichen gibt es auf dieser Tastatur nicht, die fehlen.` : T`Getippt: ${[...text].length} Zeichen.`);
	};
	sheet(T("TEXT EINTIPPEN"), T`Tippt den Text in „${c.name}“, Taste für Taste, als hättest du ihn selbst getippt. Das geht überall, auch im Installer, auf der Konsole und im BIOS. Er landet dort, wo in der VM gerade der Cursor steht.`,
		make("div", "vmdaten", make("dl", "", make("dt", "", "Text"), make("dd", "", feld), make("dt", "", T("Tastatur der VM")), make("dd", "", kb),
			make("dt", "", T("Danach")), make("dd", "", make("label", "haken", enter, T(" Enter drücken"))))),
		button(T("Eintippen"), los), button(T("Zurück"), () => show(m ? c.id : null), "leise"));
	feld.focus();
}
/* ── Die Analyse-VM (wie any.run): ein Programm hinein, es laeuft in einem frischen Windows, und der Bericht zeigt alles, was es
 * getan hat (vmturbo.py analyse_los, ANALYSE_AGENT in der VM). Danach ist Windows wieder sauber (Schnappschuss "sauber").
 * Fuer das Programm sieht sie aus wie ein gewoehnlicher PC (vmturbo.py tarnung), der Bericht sagt, ob es nach einer VM gesucht hat. ── */
/* Gemessen beim Einrichten (2026-12-20): Windows kopiert sich in etwa 7 min auf die Platte (bis rund 18 GB), ist nach etwa 10 min
 * auf dem Desktop, der Agent meldet sich nach etwa 12 min, bereit ist sie, wenn Windows 15 min laeuft (etwa 24 min nach dem Start) */
const EINRICHTEN_MB = 18000;
/* Wie weit die Analyse-VM ist, in Worten (vmturbo.py analyse_wache): "" heisst bereit. seit: Sekunden seit dem Start */
function einrichtungstext(e, mb, seit) {
	if (!e || e.phase === "bereit") return "";
	const min = n => Math.max(1, Math.round(n));
	if (e.phase === "installiert" && mb < EINRICHTEN_MB) {
		const a = Math.min(0.99, mb / EINRICHTEN_MB);
		return T`Schritt 1 von 3: Windows kopiert sich auf die Platte (${Math.round(a * 100)} %) · bereit in etwa ${min((1 - a) * 7 + 17)} min`;
	}
	if (e.phase === "installiert" || e.phase === "startet" && e.frisch !== false && seit < 1500)
		return T`Schritt 2 von 3: Windows richtet sich ein (Neustarts, Konto, Werkzeuge) · bereit in etwa ${min(Math.max(14, 24 - seit / 60))} min`;
	if (e.phase === "startet") return T("Windows startet …");
	if (e.phase === "aktivieren") return e.versuche ? T`Schritt 3 von 3: aktiviert Windows mit deinem Schlüssel (Versuch ${e.versuche + 1} von 3, zuletzt: ${e.text || "?"})`
		: T("Schritt 3 von 3: aktiviert Windows mit deinem Schlüssel …");
	if (e.phase === "ausstatten") return e.was === "Agent" ? T("Bringt den Agent in Windows auf den neuen Stand …")
		: e.pause ? T`Schritt 3 von 3: Programme installieren pausiert, solange eine Analyse läuft (${e.nr || "?"} von ${e.von || "?"})`
		: e.rest ? T`Schritt 3 von 3: installiert Programme (${e.nr} von ${e.von}: ${e.was}) · noch etwa ${Math.max(1, Math.ceil(e.rest / 60))} min`
		: T`Schritt 3 von 3: installiert Programme und Einstellungen (Chrome, Firefox, Office …), gerade: ${e.was || "…"}`;
	if (e.phase === "wartet") return T`Schritt 3 von 3: Windows läuft sich warm (Programme prüfen, wie lange ein PC schon an ist) · bereit in ${min((e.noch || 0) / 60 + 0.5)} min`;
	if (e.phase === "aufnahme") return T("Merkt sich den sauberen Stand …");
	if (e.phase === "fertig") return T("Fertig eingerichtet: sie geht jetzt aus und startet erst wieder, wenn du eine Datei analysierst");
	return e.text || "";
}
/* Solange sie sich einrichtet: wie weit, oben in der Titelleiste ihres Fensters. Ist sie bereit, sagt es einmal Bescheid */
async function einrichtung(m) {
	const c = m.c;
	let war = null;
	for (;;) {
		await new Promise(r => setTimeout(r, 4000));
		if (on.get(c.id) !== m) return;
		const i = await turbo.frag();
		const e = i?.laufen?.[c.id]?.einrichtung;
		if (!e) continue;
		const t = einrichtungstext(e, i.platten?.[c.id] || 0, (Date.now() - m.seit) / 1000), titel = t ? `${c.name} · ${t}` : c.name;
		if (titel !== m.title) { m.title = titel; if (page === c.id) settitle(win, titel); if (m.desk) settitle(m.desk, titel); }   /* das Fenster der VM selbst */
		if (e.phase === "fertig") return note(T`„${c.name}“ ist eingerichtet und geht aus. Zum Analysieren: Datei auf ihre Karte ziehen oder sie anklicken. Jede Datei bekommt eine frische VM.`);
		if (!t && war) note(T`„${c.name}“ ist bereit: ⋮ → „Datei oder Link analysieren …“ (oder Alt+P vm-analysieren)`);
		if (!t) return;
		war = t;
	}
}
/* Vor dem Start: ist eine Programmdatei (.exe, .dll …) gar kein Windows-Programm (kein "MZ" am Anfang), startet Windows sie nicht.
 * Sieht der Anfang aus wie Zufall, ist sie vermutlich verschlüsselt oder beschaedigt. "" heisst: nichts aufgefallen */
async function dateiwarnung(d) {
	if (!/\.(exe|dll|scr|com|cpl|sys|ocx|efi)$/i.test(d.name || "")) return "";
	let b;
	try { b = new Uint8Array(await d.slice(0, 1 << 16).arrayBuffer()); } catch { return ""; }
	if (b.length < 2 || b[0] === 0x4D && b[1] === 0x5A) return "";
	const n = new Array(256).fill(0);
	for (const x of b) n[x]++;
	const e = -n.reduce((s, k) => k ? s + k / b.length * Math.log2(k / b.length) : s, 0);
	return T("Achtung: Das ist kein Windows-Programm, es beginnt nicht mit „MZ“. Windows wird es nicht starten.")
		+ (e > 7.9 ? " " + T("Der Inhalt sieht aus wie Zufall: vermutlich verschlüsselt oder beschädigt.") : "");
}
/* Klick auf die Karte der Analyse-VM: laeuft sie, ihr Fenster. Ist ihre Vorlage fertig (oder fehlt ihr nur ein neuer Agent: den
 * bekommt sie am Anfang der Analyse, eine Minute), gleich das Blatt fuer eine Analyse (die VM startet erst mit der Datei). Sonst richtet sie sich ein (ein Vorlage-Lauf: einmal rund 25 min, danach geht sie von selbst aus) */
function analysekarte(c) {
	const v = turbo.jetzt?.vorlagen?.[c.id];
	return on.has(c.id) || !(v?.bereit || v?.auffrischen) || v.vorlaeufig ? open(c) : analysieren(c);
}
/* ── Neue Analyse, wie "Deep analysis" bei any.run, im Look des Terminals ──
 * Oben: Tiefe Analyse oder Sicher surfen, Video, Hilfe. Links: Datei oder Adresse und wie sie startet, Dauer, Netz (HTTPS mitlesen,
 * vorgetaeuschtes Netz, Weg ueber Tor, eigenen Proxy, eigenes VPN), Voreinstellungen. Rechts: Windows (Benutzerkontensteuerung, Rechte,
 * Region, was installiert ist), Klicken von selbst, Privatsphaere, Start. "Einfach" zeigt nur das Noetigste, dann gelten fuer den Rest
 * die empfohlenen Werte. Ein Knopf: ist die VM aus, startet sie jetzt aus dem sauberen Stand (eine Wegwerf-VM nur fuer diese Datei) */
const ANALYSEVOR = { ort: "downloads", browser: "chrome", endung: true, verbergen: false, befehl: "", msi: true, sek: 0, netz: true, lesen: false, falsch: false, weg: "direkt", land: "", wegid: "",
	uac: true, admin: true, region: "", klick: false, maus: true, tage: 0, teilen: false };
const NUREINFACH = ["browser", "sek", "netz"];           /* was "Einfach" zeigt; alles andere steht dort auf ANALYSEVOR */
const DAUERN = [10, 15, 30, 45, 60, 120, 300, 600, 1800, 3600, 0];   /* Sekunden, 0: bis man beendet */
/* Laender mit mehreren Ausgaengen von Tor (onionoo.torproject.org, 2026-12-22: ab fuenf) */
const TORLAENDER = ["us", "nl", "de", "se", "at", "fr", "ro", "no", "ch", "pl", "sg", "fi", "dk", "it", "cz", "is", "ua", "bg", "hu", "gb", "za", "hk", "ca", "md", "lt"];
/* Regionen, die der Agent kennt (vmturbo.py $Regionen) */
const REGIONEN = ["de-DE", "de-AT", "de-CH", "en-US", "en-GB", "fr-FR", "es-ES", "it-IT", "nl-NL", "pl-PL", "pt-BR", "tr-TR", "uk-UA", "ru-RU", "ja-JP", "ko-KR", "zh-CN", "ar-SA", "hi-IN"];
const sprachname = k => { try { return new Intl.DisplayNames([ort()], { type: "language" }).of(k); } catch { return k; } };
const BEFEHLE = [["/S", T("still installieren (NSIS, viele Setups)")], ["/VERYSILENT /NORESTART", T("still installieren (Inno Setup)")], ["/quiet /norestart", T("still installieren (WiX, Microsoft)")],
	["/silent", T("still installieren (andere)")], ["/?", T("Hilfe des Programms zeigen")], ["DllRegisterServer", T("DLL: diese Funktion aufrufen")], ["#1", T("DLL: die erste Funktion aufrufen")]];
/* Was man zuletzt gewaehlt hat, und die Voreinstellungen (localStorage glappaAnalyse): {modus, sichern, aktiv, liste: {Name: Werte}}. "" ist
 * "Standard". Die Befehlszeile merkt sich nur, wer ausdruecklich speichert: sie passt meist nur zu der einen Datei */
const analysewahl = () => { let g = null; try { g = JSON.parse(localStorage.glappaAnalyse || "null"); } catch { /* kaputt: neu anfangen */ }
	return { modus: "pro", sichern: true, aktiv: "", ...g, liste: { "": {}, ...g?.liste } }; };
const dauerwort = n => !n ? "∞" : n < 120 ? n + " s" : n < 3600 ? n / 60 + " min" : n / 3600 + " h";
/* x: die VM (c) oder ihr Lauf (m); vorher: Datei oder Adresse, die schon feststeht; surf: gleich der Reiter "Sicher surfen" */
function analysieren(x, vorher, surf = false) {
	const c = x.c || x, m = on.get(c.id), wahlen = analysewahl();
	let E, datei = vorher instanceof Blob ? vorher : null, wege = [], surfen = surf;
	const wahl = (werte, titel) => { const s = make("select", ""); s.ariaLabel = titel; for (const [v, t] of werte) s.append(Object.assign(make("option", "", t), { value: v })); return s; };
	const kreuz = (text, art = "checkbox") => { const i = Object.assign(make("input", ""), { type: art }); return [i, make("label", "haken", i, " " + text)]; };
	const schalter = (text, titel) => { const i = Object.assign(make("input", "schalter"), { type: "checkbox", role: "switch" }), l = make("label", "schalterzeile", make("span", "", text), i); if (titel) l.title = titel; return [i, l]; };
	const kasten = (titel, ...zeilen) => make("div", "kasten", make("h4", "", ...[titel].flat()), ...zeilen);
	const feld = (k, ...v) => make("label", "feld", make("span", "", k), ...v);
	const pro = (e, ...mehr) => { for (const z of [e, ...mehr]) z.classList.add("nurpro"); return e; };
	/* ── Datei oder Adresse: ein Feld fuer beides ── */
	const auswahl = Object.assign(make("input", ""), { type: "file", hidden: true });
	const adresse = Object.assign(make("input", "adresse"), { type: "url", placeholder: T("https://… eintippen oder einfügen"), spellcheck: false, value: typeof vorher === "string" ? vorher : "", ariaLabel: T("Adresse") });
	const leeren = Object.assign(button("×", e => { e.stopPropagation(); datei = null; auswahl.value = ""; adresse.value = ""; zeigwas(); adresse.focus(); }, "leise weg"), { title: T("Leeren") });
	const dateiname = make("b", ""), dateitext = make("small", ""), dateiwarn = make("small", "warn");
	const suchen = button(T("Datei aussuchen …"), () => auswahl.click(), "leise");
	const dateizeile = make("div", "dateizeile", suchen, make("small", "", T("oder hierher ziehen: .exe, .msi, DLL, Dokument, Skript … bis 256 MB")));
	const was = make("div", "ablagefeld eingabe", leeren, adresse, dateizeile, dateiname, dateitext, dateiwarn);
	const zeigwas = async () => {
		const d = datei;
		adresse.hidden = dateizeile.hidden = !!d;
		if (surfen) dateizeile.hidden = true;
		dateiname.hidden = dateitext.hidden = !d;
		leeren.hidden = !d && !adresse.value;
		dateiwarn.hidden = true;
		gleich();
		if (!d) return;
		dateiname.textContent = d.name;
		dateitext.textContent = `${(d.size / 1e6).toFixed(2)} MB`;
		const w = await dateiwarnung(d);
		if (d === datei && w) { dateiwarn.textContent = w; dateiwarn.hidden = false; }
	};
	const nimm = d => { if (!d) return; datei = d; if (surfen) umreiter(false); zeigwas(); };
	auswahl.onchange = () => nimm(auswahl.files[0]);
	was.ondragover = e => { e.preventDefault(); was.classList.add("ueber"); };
	was.ondragleave = () => was.classList.remove("ueber");
	was.ondrop = e => { e.preventDefault(); was.classList.remove("ueber"); nimm(e.dataTransfer.files[0]); };
	adresse.oninput = () => { leeren.hidden = !adresse.value; gleich(); };
	adresse.onkeydown = e => { if (e.key === "Enter") los(); };
	const ortw = wahl([["downloads", T("Downloads (wie heruntergeladen)")], ["temp", T("Temp-Ordner")], ["desktop", T("Desktop")], ["dokumente", T("Dokumente")], ["benutzer", T("Benutzerordner")], ["appdata", "AppData"],
		["windows", "C:\\Windows"], ["c", "C:\\"]], T("Starten aus"));
	const browser = wahl([["chrome", "Google Chrome"], ["edge", "Microsoft Edge"], ["firefox", "Mozilla Firefox"]], T("Im Browser öffnen"));
	const [endung, endungL] = schalter(T("Endung passend machen"), T("Eine .exe ohne Endung startet sonst nicht: die Endung kommt aus dem Inhalt der Datei."));
	const [verbergen, verbergenL] = kreuz(T("Quelle verbergen"));
	verbergenL.title = T("Der Bericht nennt weder den Namen der Datei noch die Adresse, und in Windows heißt die Datei nichtssagend. Prüfsummen stehen trotzdem darin.");
	const befehl = Object.assign(make("input", ""), { placeholder: T("Eintippen oder aus der Liste wählen"), spellcheck: false, ariaLabel: T("Befehlszeile") });
	const liste = make("datalist", "", ...BEFEHLE.map(([v, t]) => Object.assign(make("option", "", t), { value: v })));
	liste.id = "analysebefehle";
	befehl.setAttribute("list", liste.id);
	const [msi, msiL] = kreuz(T("MSI-Paket still installieren (sonst wartet der Assistent auf „Weiter“)"));
	const ortF = feld(T("Starten aus"), ortw), browserF = feld(T("Im Browser öffnen"), browser), befehlF = feld(T("Befehlszeile"), befehl, liste);
	/* ── Dauer ── */
	const regler = Object.assign(make("input", ""), { type: "range", min: 0, max: DAUERN.length - 1, step: 1, ariaLabel: T("Dauer") }), reglerwert = make("b", "");
	const marken = make("div", "marken", ...DAUERN.map((n, i) => { const b = button(n ? n < 60 ? String(n) : dauerwort(n) : "∞", () => { regler.value = i; regler.dispatchEvent(new Event("change", { bubbles: true })); }, "leise"); b.tabIndex = -1; return b; }));
	regler.oninput = () => { const n = DAUERN[regler.value]; reglerwert.textContent = n ? dauerwort(n) : T("bis du beendest"); regler.setAttribute("aria-valuetext", reglerwert.textContent); };
	/* ── Netz ── */
	const [netz, netzL] = schalter(T("Verbunden"), T("Aus: ganz ohne Internet, wie ein gezogenes Kabel."));
	const [lesen, lesenL] = kreuz(T("HTTPS mitlesen (MITM)"));
	lesenL.title = T("Der Bericht zeigt auch, was in verschlüsselten Verbindungen steht: jede Adresse, Anfrage und Antwort. Dafür bekommt Windows ein Zertifikat, das nur für diesen Lauf gilt. Manche Programme merken das und lehnen ab, ihre Verbindung geht dann ungelesen durch.");
	const [falsch, falschL] = kreuz(T("Netz vortäuschen (Fake-Netz)"));
	falschL.title = T("Nichts geht hinaus. Jeder Name und jede Adresse antwortet trotzdem, HTTPS, HTTP und Mail nehmen alles an: so zeigt ein Programm, wohin es sich verbinden will und was es schickt, ohne dass jemand davon erfährt.");
	const [tor, torL] = kreuz(T("über Tor")), [proxy, proxyL] = kreuz(T("über Proxy")), [vpn, vpnL] = kreuz(T("über mein VPN"));
	proxyL.title = T("Ein eigener Proxy (SOCKS5 oder HTTP), auch der eines Anbieters für private Anschlüsse („Residential Proxy“).");
	vpnL.title = T("Ein eigenes VPN mit WireGuard: seine Konfiguration (.conf) bekommst du beim Anbieter.");
	const vpnzahl = make("small", "", "");
	vpnL.append(vpnzahl);
	const landw = wahl([["", T("schnellstes Land")], ...TORLAENDER.map(k => [k, land(k.toUpperCase())]).sort((a, z) => a[1].localeCompare(z[1]))], T("Land, in dem Tor herauskommt"));
	const wegw = { proxy: wahl([], T("Proxy")), vpn: wahl([], T("VPN")) };
	const plus = art => Object.assign(button("+", () => wegneu(art), "leise"), { title: art === "vpn" ? T("VPN hinzufügen") : T("Proxy hinzufügen") });
	const minus = art => Object.assign(button("×", async () => { const id = wegw[art].value; if (id) wegliste(await turbo.wege({ was: "weg", id }), art); }, "leise"), { title: T("Diesen Eintrag löschen") });
	const wegbox = make("div", "wegneu");
	wegbox.hidden = true;
	function wegliste(r, art, id) {
		if (r.fehler) return void (msg.textContent = schritttext(r.fehler));
		wege = r.wege || [];
		for (const a of ["proxy", "vpn"]) {
			const l = wege.filter(w => w.art === a), jetzt = a === art ? id || "" : wegw[a].value || (E.weg === a ? E.wegid : "");
			wegw[a].replaceChildren(...(l.length ? [] : [Object.assign(make("option", "", T("keiner angelegt")), { value: "" })]), ...l.map(w => Object.assign(make("option", "", w.name === w.ziel ? w.name : `${w.name} (${w.ziel})`), { value: w.id })));
			wegw[a].value = l.some(w => w.id === jetzt) ? jetzt : l[0]?.id || "";
		}
		vpnzahl.textContent = ` (${wege.filter(w => w.art === "vpn").length}/100)`;
		if (art && !wegw[art].value) ({ proxy, vpn })[art].checked = false;
		gleich();
	}
	function wegneu(art) {
		const name = Object.assign(make("input", ""), { placeholder: T("Name (frei wählbar)"), maxLength: 60, spellcheck: false });
		const text = art === "vpn" ? Object.assign(make("textarea", ""), { rows: 7, spellcheck: false, placeholder: "[Interface]\nPrivateKey = …\nAddress = …\n\n[Peer]\nPublicKey = …\nEndpoint = …\nAllowedIPs = 0.0.0.0/0" })
			: Object.assign(make("input", ""), { placeholder: "socks5://name:passwort@adresse:port", spellcheck: false, autocomplete: "off" });
		const conf = Object.assign(make("input", ""), { type: "file", accept: ".conf", hidden: true });
		conf.onchange = async () => { const f = conf.files[0]; if (!f || f.size > 20000) return; text.value = await f.text(); name.value ||= f.name.replace(/\.conf$/i, ""); };
		const hin = async () => {
			const r = await turbo.wege({ was: "dazu", art, name: name.value, text: text.value });
			if (r.fehler) return void (msg.textContent = schritttext(r.fehler));
			msg.textContent = "";
			wegbox.hidden = true;
			for (const k of [tor, proxy, vpn]) k.checked = false;
			({ proxy, vpn })[art].checked = true;
			wegliste(r, art, r.neu);
			sammeln();
		};
		text.onkeydown = e => { if (e.key === "Enter" && art === "proxy") hin(); };
		wegbox.replaceChildren(make("b", "", art === "vpn" ? T("VPN (WireGuard)") : T("Proxy (SOCKS5 oder HTTP)")), name, text, conf, make("div", "", button(T("Hinzufügen"), hin), ...(art === "vpn" ? [" ", button(T(".conf öffnen …"), () => conf.click(), "leise")] : []), " ",
			button(T("Abbrechen"), () => { wegbox.hidden = true; }, "leise")), make("small", "", T("Bleibt beim Hilfsprogramm auf deinem PC, nur für dein Konto lesbar. Diese Seite sieht danach nur Name und Ziel.")));
		wegbox.hidden = false;
		name.focus();
	}
	/* immer nur ein Weg */
	for (const [k, a] of [[tor, "tor"], [proxy, "proxy"], [vpn, "vpn"]]) k.addEventListener("change", () => {
		if (!k.checked) return;
		for (const z of [tor, proxy, vpn]) if (z !== k) z.checked = false;
		if (a !== "tor" && !wegw[a].value) { k.checked = false; wegneu(a); }
	});
	/* ── Windows ── */
	const vms = all.filter(v => systems[v.os]?.analyse), v = turbo.jetzt?.vorlagen?.[c.id];
	const edition = v => (v.edition === "pro" ? "Windows 11 Pro" : "Windows 11 Enterprise Evaluation") + " (64 Bit)";
	const system = wahl([...vms.map(v => [v.id, edition(v) + (vms.length > 1 ? ` · ${v.name}` : "")]), ["neu", T("+ anderes Windows anlegen …")]], T("Betriebssystem"));
	system.value = c.id;
	system.onchange = e => { e.stopPropagation(); if (system.value === "neu") return analyseanlegen(); const z = all.find(v => v.id === system.value); if (z && z.id !== c.id) analysieren(z, datei || adresse.value, surfen); };
	const [uac, uacL] = schalter(T("UAC bestätigen"), T("Fragt ein Programm nach Administratorrechten (Benutzerkontensteuerung), sagt Windows von selbst Ja. Aus: die Frage erscheint, und du antwortest in der VM."));
	const [admin, adminL] = schalter(T("Mit Adminrechten"), T("Das Programm startet gleich als Administrator. Aus: es startet wie nach einem Doppelklick, als gewöhnlicher Benutzer."));
	const soft = wahl([["alles", T("Vollständig")]], T("Programme"));
	const region = wahl([["", T("wie eingerichtet (de-DE)")], ...REGIONEN.filter(k => k !== "de-DE").map(k => [k, `${sprachname(k)} · ${k}`])], T("Region und Tastatur"));
	region.title = T("Datumsformat, Land, Uhrzeit und Tastatur: danach schauen Schadprogramme, um manche Länder auszulassen. Die Fenster von Windows bleiben deutsch.");
	const softreiter = make("div", "livereiter"), softliste = make("div", "softliste");
	const zeigsoft = (x, art) => {
		const arten = [["programme", T("Programme")], ["updates", T("Updates")], ["werkzeuge", T("Werkzeuge")]];
		softreiter.replaceChildren(...arten.map(([k, t]) => button(`${t} ${x[k]?.length ?? ""}`, () => zeigsoft(x, k), k === art ? "leise an" : "leise")));
		softliste.replaceChildren(...(x[art]?.length ? x[art].map(p => make("div", "", make("span", "", p.name), make("span", "", p.version || ""))) : [make("small", "", x.programme ? T("nichts") : T("Die Liste kommt, sobald sich die Vorlage das nächste Mal ihren sauberen Stand merkt."))]));
	};
	zeigsoft({}, "programme");
	/* ── Sonst ── */
	const [klick, klickL] = schalter(T("Von selbst durchklicken"), T("In jedem neuen Fenster: Lizenz annehmen, dann Weiter, Installieren, Ja, OK. Nie Abbrechen oder Zurück. Nach festen Regeln, keine KI. Jeder Klick steht im Bericht."));
	const [maus, mausL] = schalter(T("Maus bewegen wie von Hand"), T("Manche Schadprogramme warten auf Mausbewegungen, bevor sie etwas tun."));
	const [ich, ichL] = kreuz(T("nur ich"), "radio"), [teilen, teilenL] = kreuz(T("auch als Datei zum Weitergeben"), "radio");
	ich.name = teilen.name = "analyseprivat";
	ichL.title = T("Datei und Bericht bleiben auf diesem PC, nichts davon geht an Glappa oder andere.");
	teilenL.title = T("Am Ende speichert dein Browser den Bericht als eine HTML-Datei: die kannst du verschicken, wem du willst. Hochgeladen wird nichts.");
	const [loesch, loeschL] = kreuz(T("Bericht löschen nach")), tage = wahl([["1", T("1 Tag")], ["7", T("1 Woche")], ["14", T("2 Wochen")], ["30", T("1 Monat")], ["90", T("3 Monaten")]], T("Bericht löschen nach"));
	tage.value = "14";
	/* ── Voreinstellungen ── */
	const vorwahl = make("select", ""), [sichern, sichernL] = kreuz(T("Änderungen gleich merken"));
	vorwahl.ariaLabel = T("Voreinstellung");
	const vorzahl = make("small", ""), vorname = Object.assign(make("input", ""), { placeholder: T("Name der Voreinstellung"), maxLength: 40, hidden: true });
	const merken = () => { localStorage.glappaAnalyse = JSON.stringify(wahlen); };
	const zeigvor = () => {
		const l = Object.keys(wahlen.liste).filter(Boolean).sort((a, z) => a.localeCompare(z));
		vorwahl.replaceChildren(...["", ...l].map(n => Object.assign(make("option", "", n || T("Standard")), { value: n })));
		vorwahl.value = wahlen.aktiv in wahlen.liste ? wahlen.aktiv : "";
		vorzahl.textContent = ` (${l.length + 1}/100)`;
		vorweg.title = wahlen.aktiv ? T("Diese Voreinstellung löschen") : T("Auf die empfohlenen Werte zurücksetzen");
	};
	const vorneu = () => {
		if (vorname.hidden) { vorname.hidden = false; vorname.value = ""; return vorname.focus(); }
		const n = vorname.value.trim();
		if (n && (n in wahlen.liste || Object.keys(wahlen.liste).length < 100)) { wahlen.liste[n] = { ...E }; wahlen.aktiv = n; merken(); zeigvor(); }
		vorname.hidden = true;
	};
	vorname.onkeydown = e => { if (e.key === "Enter") vorneu(); if (e.key === "Escape") { e.stopPropagation(); vorname.hidden = true; } };
	const vorplus = Object.assign(button("+", vorneu, "leise"), { title: T("Diese Einstellungen unter einem neuen Namen speichern") });
	const vorsave = Object.assign(button(T("Speichern"), () => { wahlen.liste[wahlen.aktiv] = { ...E }; merken(); msg.textContent = T("Gespeichert."); }, "leise"), { title: T("Diese Einstellungen in der gewählten Voreinstellung speichern") });
	const vorweg = button("×", () => { if (wahlen.aktiv) delete wahlen.liste[wahlen.aktiv]; else wahlen.liste[""] = {}; wahlen.aktiv = ""; merken(); zeigvor(); setzen(wahlen.liste[""]); }, "leise");
	vorwahl.onchange = e => { e.stopPropagation(); wahlen.aktiv = vorwahl.value; merken(); zeigvor(); setzen(wahlen.liste[wahlen.aktiv]); };
	/* ── Werte in die Felder und zurueck ── */
	function setzen(w) {
		E = { ...ANALYSEVOR, ...w };
		for (const [k, f] of Object.entries({ ort: ortw, browser, befehl, land: landw, region })) f.value = E[k];
		for (const [k, f] of Object.entries({ endung, verbergen, msi, netz, lesen, falsch, uac, admin, klick, maus, teilen })) f.checked = E[k];
		ich.checked = !E.teilen;
		for (const [k, f] of Object.entries({ tor, proxy, vpn })) f.checked = E.weg === k;
		if (wegw[E.weg] && E.wegid) wegw[E.weg].value = E.wegid;
		loesch.checked = !!E.tage;
		if (E.tage) tage.value = String(E.tage);
		regler.value = Math.max(0, DAUERN.indexOf(E.sek));
		regler.oninput();
		gleich();
	}
	function sammeln() {
		const weg = tor.checked ? "tor" : proxy.checked ? "proxy" : vpn.checked ? "vpn" : "direkt";
		Object.assign(E, { ort: ortw.value, browser: browser.value, endung: endung.checked, verbergen: verbergen.checked, befehl: befehl.value, msi: msi.checked, sek: DAUERN[regler.value], netz: netz.checked, lesen: lesen.checked,
			falsch: falsch.checked, weg, land: landw.value, wegid: wegw[weg]?.value || "", uac: uac.checked, admin: admin.checked, region: region.value, klick: klick.checked, maus: maus.checked,
			tage: loesch.checked ? +tage.value : 0, teilen: teilen.checked });
		gleich();
		if (!wahlen.sichern) return;
		const { befehl: _, ...rest } = E;
		wahlen.liste[wahlen.aktiv] = { ...rest, ...(wahlen.liste[wahlen.aktiv]?.befehl ? { befehl: wahlen.liste[wahlen.aktiv].befehl } : {}) };
		merken();
	}
	/* Was gerade nichts bewirkt, ist grau */
	function gleich() {
		const link = surfen || !datei && !!adresse.value.trim(), an = (l, wenn) => { l.classList.toggle("grau", !wenn); for (const f of l.matches("input, select, button") ? [l] : l.querySelectorAll("input, select, button")) f.disabled = !wenn; };
		an(ortF, !link); an(endungL, !link); an(befehlF, !link); an(browserF, !datei);
		msiL.hidden = !/\.msi$/i.test(datei?.name || "");
		an(falschL, netz.checked); an(lesenL, netz.checked && !falsch.checked);
		for (const [l, k, ...f] of [[torL, tor, landw], [proxyL, proxy, wegw.proxy], [vpnL, vpn, wegw.vpn]]) { an(l, netz.checked && !falsch.checked); for (const z of f) an(z, netz.checked && !falsch.checked && k.checked); }
		an(uacL, !admin.checked); an(adminL, !link); an(tage, loesch.checked); an(klickL, !surfen); an(mausL, !surfen);
		lauf.textContent = surfen ? T("▶ Seite öffnen") : T("▶ Analyse starten");
	}
	/* ── Kopf: Reiter, Video, Hilfe, Schliessen ── */
	const tief = button(T("Tiefe Analyse"), () => umreiter(false), "leise"), sicher = button(T("Sicher surfen"), () => umreiter(true), "leise");
	sicher.title = T("Eine Seite in der VM öffnen und darin surfen, so lange du willst: Bild groß, die Maus gehört dir. Danach ist alles gelöscht.");
	const [video, videoL] = schalter(T("Video-Übertragung"), T("Bewegt sich in der VM viel, kommt das Bild als Video (H.264), flüssiger. Aus: immer Punkt für Punkt, schärfer, aber langsamer."));
	video.checked = localStorage.glappaVideo !== "0";
	video.onchange = e => { e.stopPropagation(); localStorage.glappaVideo = video.checked ? "1" : "0"; };
	const hilfe = make("div", "kasten nahilfe");
	hilfe.hidden = true;
	const zurueck = () => show(on.has(c.id) ? c.id : null);
	const kopf = make("div", "nakopf", tief, sicher, make("span", "luft"), videoL, Object.assign(button("?", () => {
		hilfe.replaceChildren(make("h4", "", T("Hilfe")), make("dl", "", ...[ [T("Vorsicht"), T("An deinen PC und dein Netz kommt die VM nicht (Filter, Käfig). Eine Garantie gegen jede Schadsoftware ist das nicht: nimm nichts, dessen Ausbruch aus einer VM du fürchten musst.")],
			[T("Tarnung"), T("Getarnt als gewöhnlicher PC: Hersteller, BIOS, Platte, Netzkarte, Rechner- und Benutzername wie echt, keine VM-Treiber. Sucht das Programm trotzdem nach einer VM, steht das im Bericht.")],
			...[endungL, verbergenL, lesenL, falschL, proxyL, vpnL, uacL, adminL, region, klickL, mausL, ichL, teilenL, sicher, videoL, autolos].map(l => [l === region ? T("Region und Tastatur") : l === autolos ? "Auto" : l.textContent.trim(), l.title]) ].flatMap(([k, t]) => [make("dt", "", k), make("dd", "", t)])));
		hilfe.hidden = !hilfe.hidden;
	}, "leise"), { title: T("Was bedeutet was?") }), Object.assign(button("×", zurueck, "leise"), { title: T("Schließen") }));
	const einfach = button(T("Einfach"), () => modus("einfach"), "leise"), proknopf = button("Pro", () => modus("pro"), "leise"), berichtzahl = button(T("Berichte …"), () => berichte(c), "leise");
	const box = make("div", "neueanalyse");
	let dauerK;
	function modus(k) { wahlen.modus = k; merken(); box.classList.toggle("einfach", k === "einfach"); einfach.classList.toggle("an", k === "einfach"); proknopf.classList.toggle("an", k !== "einfach"); }
	function umreiter(s) {
		surfen = s;
		tief.classList.toggle("an", !s); sicher.classList.toggle("an", s);
		if (s) { datei = null; auswahl.value = ""; }
		dauerK.hidden = autolos.hidden = s;     /* gesurft wird ohne Zeitgrenze, und von selbst klickt dabei nichts */
		zeigwas();
		if (s) adresse.focus();
	}
	/* ── Los ── */
	const e = turbo.jetzt?.laufen?.[c.id]?.einrichtung;
	const noch = m ? einrichtungstext(e, turbo.jetzt?.platten?.[c.id] || 0, (Date.now() - m.seit) / 1000) : v?.bereit ? "" : v?.auffrischen ? T("Windows bekommt zuerst eine neue Fassung des Agents (einmal, etwa eine Minute)") : T("Windows richtet sich zuerst ein (einmal, rund 25 min)");
	const msg = make("p", "msg", noch ? T("Noch nicht bereit: ") + noch + T(". Du kannst schon starten: die Analyse wartet dann, oder du drückst in der Live-Ansicht „Nicht warten“.") : "");
	msg.setAttribute("role", "status");
	const lauf = button("", () => los(), "analyselos"), autolos = Object.assign(button("✨ Auto", () => los(true), "leise analyseauto"), { title: T("Startet mit dem, was meistens am meisten zeigt: klickt sich von selbst durch, bewegt die Maus, liest HTTPS mit und hört von selbst auf (ohne eingestellte Dauer nach 2 Minuten). Alles andere bleibt, wie du es eingestellt hast.") });
	let laedt = false;
	async function los(auto = false) {
		const link = adresse.value.trim().replace(/^(?!https?:\/\/)(?=[\w-]+\.)/i, "https://"), mitlink = !datei;   /* "example.com" geht auch */
		if (laedt) return;
		if (mitlink && !link) return void (msg.textContent = surfen ? T("Gib eine Adresse ein, etwa https://example.com") : T("Such zuerst eine Datei aus oder gib eine Adresse ein."));
		if (mitlink && !/^https?:\/\/[^\s"<>\\]+$/i.test(link)) return void (msg.textContent = T("Gib eine Adresse ein, etwa https://example.com"));
		sammeln();
		let o = { ...E };
		if (wahlen.modus === "einfach") o = { ...ANALYSEVOR, ...Object.fromEntries(NUREINFACH.map(k => [k, E[k]])) };
		if (auto) o = { ...o, klick: true, maus: true, lesen: true, sek: o.sek || 120 };
		if (surfen) o = { ...o, klick: false, maus: false, sek: 0 };
		const weg = !o.netz ? "direkt" : o.falsch ? "falsch" : o.weg, mit = o.netz && !o.falsch && o.lesen;
		if ((weg !== "direkt" || mit) && !turbo.jetzt?.wegkann) {      /* der Router dafuer (einmal, rund 30 MB) */
			laedt = true;
			try {
				const da = await turbo.hole("torweg", t => { msg.textContent = T("Lädt den Router für diesen Weg ins Netz … ") + t; }, () => !msg.isConnected);
				if (!da) return;
				await turbo.frag(true);
			} catch (x) { return void (msg.textContent = x.message); } finally { laedt = false; }
			if (!turbo.jetzt?.wegkann) return void (msg.textContent = T("Dafür braucht es die neue Fassung des Hilfsprogramms (Neue VM, dort steht, wie)."));
		}
		const ja = x => x ? "ja" : "nein";
		if (!mitlink && o.msi && /\.msi$/i.test(datei.name)) o.admin = true;      /* still fragt ein MSI-Paket nichts, auch nicht nach Rechten: ohne sie braeche es ab */
		const auftrag = { datei: mitlink ? null : datei, sekunden: o.sek, netz: o.netz, msg, name: o.verbergen ? T("(Quelle verborgen)") : mitlink ? link : datei.name, vorher: mitlink ? link : datei, teilen: o.teilen, surfen,
			einstellungen: { ort: o.ort, endung: ja(o.endung), befehl: mitlink ? "" : o.befehl, rechte: o.admin && !mitlink ? "admin" : "benutzer", uac: ja(o.uac), maus: ja(o.maus), msi: o.msi ? "still" : "fenster", region: o.region, klick: ja(o.klick),
				verbergen: ja(o.verbergen), tage: o.tage, netz: ja(o.netz), weg, land: o.land, wegid: o.wegid, lesen: ja(mit), ...(mitlink ? { link, browser: o.browser, ...(surfen ? { surfen: "ja" } : {}) } : {}) } };
		const jetzt = on.get(c.id);
		if (jetzt?.rfb) return analyseschicken(jetzt, auftrag);
		if (jetzt) return void (msg.textContent = T("Sie startet gerade, gleich nochmal."));
		/* aus: jetzt einschalten, aus dem sauberen Stand. Sobald sie da ist, geht die Datei hinein (startturbo). Ihren Weg ins Netz
		 * waehlt der Lauf (vmturbo.py weg_setzen), nicht mehr der Schalter der VM */
		if (c.tor) { c.tor = false; keep(c); }
		analyseauftrag.set(c.id, auftrag);
		msg.textContent = T("Startet eine frische VM aus dem sauberen Stand …");
		open(c);
	}
	const reihe = (...k) => make("div", "reihe", ...k);
	box.append(
		make("div", "breit", kopf, make("div", "namodus", make("div", "zweier", einfach, proknopf), make("span", "luft"), make("small", "", T("Analysen: ∞, alle nur auf diesem PC")), berichtzahl)), hilfe,
		make("div", "spalte",
			kasten(T("Adresse oder Datei"), was, auswahl, reihe(pro(ortF), browserF), pro(reihe(endungL, verbergenL)), pro(befehlF), pro(msiL)),
			dauerK = kasten([T("Dauer"), reglerwert], regler, marken),
			kasten([T("Netz"), netzL], pro(reihe(lesenL, falschL)), pro(make("small", "", T("Verkehr leiten (wahlweise):"))),
				pro(make("div", "wege", torL, landw, make("span"), proxyL, wegw.proxy, make("span", "", plus("proxy"), minus("proxy")), vpnL, wegw.vpn, make("span", "", plus("vpn"), minus("vpn")))), pro(wegbox),
				pro(button(T("Whitelist und Sperrlisten …"), () => rufblatt(() => analysieren(c, datei || adresse.value, surfen)), "leise klein"))),
			pro(kasten([T("Voreinstellung"), vorzahl], make("div", "vorein", vorwahl, vorplus, vorsave, vorweg), vorname, sichernL))),
		make("div", "spalte",
			kasten(T("Betriebssystem"), system, pro(reihe(uacL, adminL)), pro(reihe(feld(T("Programme"), soft), feld(T("Region und Tastatur"), region))), pro(softreiter), pro(softliste)),
			pro(kasten(T("Wie ein Mensch"), klickL, mausL)),
			pro(kasten(T("Privatsphäre"), reihe(ichL, teilenL), make("div", "loeschen", loeschL, tage))),
			msg, make("div", "losreihe", lauf, autolos)));
	box.addEventListener("change", sammeln);
	befehl.addEventListener("input", () => { E.befehl = befehl.value; });
	sichern.checked = wahlen.sichern;
	sichern.onchange = e => { e.stopPropagation(); wahlen.sichern = sichern.checked; if (sichern.checked) sammeln(); else merken(); };
	zeigvor();
	/* Frueher galt der Schalter "ueber Tor" der VM auch fuer die Analyse: beim ersten Mal uebernehmen */
	setzen({ ...(localStorage.glappaAnalyse ? {} : { weg: c.tor ? "tor" : "direkt" }), ...wahlen.liste[wahlen.aktiv] });
	modus(wahlen.modus);
	sheet(T("NEUE ANALYSE"), T`Eine frische VM nur dafür, aus dem sauberen Stand von „${c.name}“. Du siehst live zu und kannst mitklicken. Danach ist die VM gelöscht, der Bericht bleibt.`, box);
	umreiter(surfen);
	turbo.wege({}).then(r => !r.fehler && wegliste(r));
	turbo.analysesoft(c.id).then(x => x.programme && zeigsoft(x, "programme"));
	turbo.analysen(c.id).then(r => { if (r.berichte?.length) berichtzahl.textContent = T`Berichte (${r.berichte.length}) …`; });
}
/* Die Datei (oder Adresse) in den laufenden Lauf a: Netz wie gewaehlt, hochladen, dann die Live-Ansicht. Den Weg ins Netz (Tor, Proxy,
 * VPN, HTTPS mitlesen) stellt das Hilfsprogramm her, bevor das Programm startet */
async function analyseschicken(m, a) {
	const c = m.c;
	/* Kam die VM eben erst hoch, steht die Live-Ansicht schon da und laedt (startturbo), sonst jetzt */
	if (!m.live?.laedt) liveansicht(m, a.name, a.vorher, { surfen: a.surfen });
	const start = m.live.start;
	show(c.id);
	if (m.home != null) view(1 << m.home);   /* zusehen, wie es laeuft */
	m.live.laedt(a.datei ? T("Lädt hoch") : T("Startet"), a.datei ? T("Die Datei geht in die VM.") : T("Die Adresse geht in die VM."), a.datei ? 0 : null);
	const r = await turbo.probe(c.id, a.datei, a.sekunden, p => m.live?.laedt?.(T("Lädt hoch"), T`Die Datei geht in die VM: ${p} %`, p / 100), a.einstellungen);
	if (on.get(c.id) !== m) return;
	if (r.fehler) return void (start.fehler = r.fehler);
	m.netzaus = !a.netz;      /* trennen tut es das Hilfsprogramm, wenn der Lauf dran ist (vmturbo.py weg_setzen) */
	m.teilen = a.teilen;
	start.fertig = true;
}
/* ── Der Baum der Prozesse, wie bei any.run (Live-Ansicht und Bericht) ──
 * Je Prozess eine Karte: links die PID im Kaestchen, das Symbol, der Name, PE (eine eigene Programmdatei, kein Teil von Windows) und
 * seine Argumente; darunter, was an ihm auffiel, und die Zaehler (Dateien, Registry, Netz) mit der Zeitleiste: wann er im Lauf da
 * war, gruen, solange er laeuft, rot, wenn er zu Ende ist. Der Rand links sagt, wie schlimm: rot boesartig, orange verdaechtig.
 * Wer andere gestartet hat, hat ein Dreieck: es klappt sie zu und wieder auf. Ein Klick auf die Karte oeffnet darunter (im Bericht
 * daneben) die Prozess-Details: Version, Benutzer, Befehlszeile, eine Bewertung und die Funde nach Schwere und Technik */
const ZEICHEN = {
	datei: '<path d="M3 1h6v4.2h4V15H3z"/><path d="M10 1l3 3.2h-3z"/>',
	registry: '<path d="M1 3h5v5H1zM1 9h5v5H1zM7 9h5v5H7zM11.4 .8L15 4.4 11.4 8 7.8 4.4z"/>',
	netz: '<path d="M4.6 2L1 5.4l3.6 3.4V6.6H13V4.2H4.6zM11.4 7.2v2.2H3v2.4h8.4V14L15 10.6z"/>',
	programm: '<path fill-rule="evenodd" d="M1 2h14v12H1zM2.4 5.4v7.2h11.2V5.4z"/>',
	konsole: '<path fill-rule="evenodd" d="M1 2h14v12H1zM2.4 3.4v9.2h11.2V3.4z"/><path d="M4 5l3.4 3L4 11V9.2L5.3 8 4 6.8zM8.4 9.8H12V11H8.4z"/>',
	browser: '<path fill-rule="evenodd" d="M8 1a7 7 0 1 0 0 14A7 7 0 0 0 8 1zM6 2.8A13 13 0 0 0 5 7.3H2.5A5.6 5.6 0 0 1 6 2.8zm4 0a5.6 5.6 0 0 1 3.5 4.5H11a13 13 0 0 0-1-4.500zM6.500 7.300C6.600 5 7.300 3.300 8 2.600c.7.7 1.400 2.400 1.500 4.700zM2.500 8.700H5a13 13 0 0 0 1 4.500 5.600 5.600 0 0 1-3.500-4.500zm4 0h3c-.1 2.300-.8 4-1.500 4.700-.7-.7-1.400-2.400-1.500-4.700zm4.500 0h2.500a5.600 5.600 0 0 1-3.500 4.500 13 13 0 0 0 1-4.500z"/>',
	schild: '<path fill-rule="evenodd" d="M8 1l6 2v5c0 3.600-2.600 6-6 7-3.400-1-6-3.400-6-7V3zM8 2.600v10.700c2.600-.9 4.500-2.700 4.500-5.300V4.100z"/>',
	gefahr: '<path fill-rule="evenodd" d="M8 1l7.500 14H.5zM7.200 6v4.500h1.600V6zm0 5.700v1.600h1.600v-1.600z"/>',
	start: '<path d="M7.100 1h1.800v7H7.100zM4.500 3.100l1.100 1.400a4.400 4.400 0 1 0 4.800 0l1.100-1.400a6.200 6.200 0 1 1-7 0z"/>',
	auge: '<path fill-rule="evenodd" d="M8 3c3.500 0 6 2.700 7.300 5-1.300 2.300-3.800 5-7.300 5S2 10.300.7 8C2 5.700 4.500 3 8 3zm0 1.800a3.200 3.200 0 1 0 0 6.400 3.200 3.200 0 0 0 0-6.400zm0 1.600a1.600 1.600 0 1 1 0 3.200 1.600 1.600 0 0 1 0-3.200z"/>',
	schluessel: '<path fill-rule="evenodd" d="M5 4a4 4 0 0 1 3.900 3.200H15v3h-1.600v-1.400H12v1.400h-1.600V8.800H8.900A4 4 0 1 1 5 4zm0 2.300a1.700 1.700 0 1 0 0 3.400 1.700 1.700 0 0 0 0-3.400z"/>',
	hinein: '<path d="M9 1h6v14H9v-1.600h4.400V2.600H9zM1 7.200h5.500V4.400L11 8l-4.500 3.600V8.800H1z"/>',
	schloss: '<path fill-rule="evenodd" d="M4 7V5a4 4 0 0 1 8 0v2h1.500v8h-11V7zm1.700 0h4.600V5a2.300 2.300 0 0 0-4.600 0z"/>',
	laden: '<path d="M7.100 1h1.800v6.200h2.900L8 11.200 4.200 7.200h2.900zM2 11h1.700v2.300h8.600V11H14v4H2z"/>',
	paket: '<path fill-rule="evenodd" d="M8 1l6.500 3v8L8 15l-6.500-3V4zM3 5.300v5.800l4.300 2V7.300zm10 0L8.700 7.300v5.800l4.300-2z"/>',
	bildschirm: '<path fill-rule="evenodd" d="M1 2h14v9.500H9V13h2.500v1.500h-7V13H7v-1.500H1zM2.500 3.500V10h11V3.500z"/>',
};
const winlogo = () => { const s = make("span", "winlogo"); s.innerHTML = '<svg viewBox="0 0 88 88" aria-hidden="true"><path d="M0 0h42v42H0zM46 0h42v42H46zM0 46h42v42H0zM46 46h42v42H46z"/></svg>'; return s; };
const zeichen = (name, cls = "", titel = "") => { const s = make("span", "sy " + cls); s.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true">${ZEICHEN[name]}</svg>`; if (titel) { s.title = titel; s.ariaLabel = titel; s.role = "img"; } return s; };
/* Welches Zeichen fuer welchen Fund steht (nach MITRE ATT&CK) */
const FUNDZEICHEN = [[/^T1(547|546|053|543)/, "start"], [/^T1(562|548|136)/, "schild"], [/^T1105/, "laden"], [/^T1(071|571|090|016|102|568|573|041|565)/, "netz"], [/^T1(555|005|552|003)/, "schluessel"],
	[/^T1(497|614|082|518)/, "auge"], [/^T1055/, "hinein"], [/^T1(486|490)/, "schloss"], [/^T1(027|036)/, "paket"], [/^T1(059|218)/, "konsole"]];
const exe = p => String(p || "").split("\\").pop();
const kurzpfad = p => p == null ? "" : String(p).replace(/^C:\\Users\\[^\\]+\\/i, "%USERPROFILE%\\").replace(/^HKU\\S-1-5-21-[\d-]+/i, "HKCU");
const kurzzahl = n => n < 1000 ? String(n) : n < 1e6 ? Math.floor(n / 1000) + "k" : Math.floor(n / 1e6) + "M";
/* Was den Prozess startete, wenn es nicht das Programm war: ein Dienst, WMI, COM */
const herkunft = p => p.eigen ? "" : /\\services\.exe$/i.test(p.eltern || "") ? "SER" : /\\wmiprvse\.exe$/i.test(p.eltern || "") ? "WMI" : /\\svchost\.exe$/i.test(p.eltern || "") ? "COM" : "";
const HERKUNFT = { SER: T("Ein Dienst: gestartet von der Dienstverwaltung (services.exe)"), WMI: T("Über WMI gestartet (WmiPrvSE.exe)"), COM: T("Von Windows gestartet (svchost.exe): COM, Aufgabenplanung und Ähnliches") };
const argumente = p => kurzpfad(p.befehl || "").replace(/^"[^"]*"\s*|^\S+\s*/, "");
const programmzeichen = p => /^(cmd|powershell|pwsh|wscript|cscript|conhost|wt|bash|python)\.exe$/i.test(exe(p.bild)) ? "konsole" : /^(chrome|msedge|firefox|iexplore|opera|brave|vivaldi)\.exe$/i.test(exe(p.bild)) ? "browser" : "programm";
const eigenedatei = p => !!p.bild && !/^(c:\\windows\\|system$|registry$)/i.test(p.bild);
/* Die Funde (verhalten) je Prozess: nach seiner Kennung, in alten Berichten nach dem Pfad, bei Process Monitor nach dem Namen. Je Fund
 * nur die Belege, die von ihm sind */
function fundeje(funde) {
	const je = new Map();
	for (const f of funde || []) for (const k of f.von || []) (je.get(k) || je.set(k, []).get(k)).push(f);
	return p => {
		const keys = new Set([p.g, p.bild, exe(p.bild).toLowerCase()].filter(Boolean));
		return [...new Set([...keys].flatMap(k => je.get(k) || []))].sort((a, b) => b.stufe - a.stufe).map(f => {
			const eigene = f.belege.filter((_, i) => keys.has(f.belegvon[i])), belege = eigene.length ? eigene : f.belege;
			return { stufe: f.stufe, was: f.art || f.was, mitre: f.mitre, belege };
		});
	};
}
/* Wie auffaellig ein Prozess ist, 0 bis 100, wie der Kreis bei any.run: jeder Fund legt etwas drauf, ein boesartiger viel */
const punkte = l => Math.round(100 * (1 - l.reduce((n, f) => n * (1 - [0, 0.02, 0.2, 0.6][f.stufe]), 1)));
/* Die Namen der Techniken bei MITRE ATT&CK (dort gibt es sie nur auf Englisch) */
const TECHNIK = { T1003: "OS Credential Dumping", "T1003.001": "LSASS Memory", T1005: "Data from Local System", T1016: "System Network Configuration Discovery", T1027: "Obfuscated Files or Information", "T1027.002": "Software Packing",
	T1036: "Masquerading", T1041: "Exfiltration Over C2 Channel", "T1053.005": "Scheduled Task", T1055: "Process Injection", "T1055.012": "Process Hollowing", T1059: "Command and Scripting Interpreter", "T1070.004": "File Deletion",
	T1071: "Application Layer Protocol", T1082: "System Information Discovery", T1090: "Proxy", T1102: "Web Service", T1105: "Ingress Tool Transfer", "T1136.001": "Create Account: Local Account", T1218: "System Binary Proxy Execution",
	T1486: "Data Encrypted for Impact", T1490: "Inhibit System Recovery", "T1497.001": "Virtualization/Sandbox Evasion: System Checks", T1518: "Software Discovery", "T1543.003": "Windows Service", "T1546.012": "Image File Execution Options Injection",
	"T1547.001": "Registry Run Keys / Startup Folder", "T1547.004": "Winlogon Helper DLL", "T1548.002": "Bypass User Account Control", "T1552.001": "Credentials In Files", "T1555.003": "Credentials from Web Browsers",
	"T1562.001": "Disable or Modify Tools", "T1562.004": "Disable or Modify System Firewall", "T1565.001": "Stored Data Manipulation", "T1568.002": "Domain Generation Algorithms", T1571: "Non-Standard Port", T1573: "Encrypted Channel", "T1614.001": "System Language Discovery" };
/* Die Zeichen dazu: je Zeichen einmal, in der Farbe des schlimmsten */
function fundzeichen(p, l) {
	const z = new Map();
	if (/^(High|System)$/i.test(p.stufe || "")) z.set("schild", { stufe: 0, texte: [/^System$/i.test(p.stufe) ? T("Läuft mit den Rechten von Windows selbst (SYSTEM)") : T("Läuft mit Administratorrechten")] });
	for (const f of l) {
		const n = FUNDZEICHEN.find(([r]) => r.test(f.mitre || ""))?.[1] || (f.stufe > 1 ? "gefahr" : "");
		if (!n) continue;
		const a = z.get(n) || z.set(n, { stufe: 0, texte: [] }).get(n);
		a.stufe = Math.max(a.stufe, f.stufe);
		a.texte.push(f.was + (f.mitre ? ` (${f.mitre})` : ""));
	}
	return z;
}
/* Wer unter wem steht. Eine Wurzel ist, wessen Eltern nicht in der Liste stehen, oder ein Prozess des Programms unter einem von
 * Windows (msiexec) */
function stammbaum(prozesse) {
	const da = new Map(prozesse.map(p => [p.g, p])), kinder = new Map();
	const wurzel = p => !da.has(p.pg) || p.pg === p.g || p.eigen && !da.get(p.pg).eigen;
	for (const p of prozesse) if (!wurzel(p)) (kinder.get(p.pg) || kinder.set(p.pg, []).get(p.pg)).push(p);
	const zahl = p => (kinder.get(p.g) || []).reduce((n, k) => n + 1 + zahl(k), 0);
	return { wurzel, kinder: p => kinder.get(p.g) || [], zahl };
}
/* In box stehen genau diese Elemente in dieser Reihenfolge. Was schon richtig steht, bleibt unberuehrt: die Live-Ansicht zeichnet alle
 * anderthalb Sekunden neu, ein Klick oder die Tastatur darauf gingen sonst verloren */
function abgleich(box, l) {
	l.forEach((e, i) => { if (box.children[i] !== e) box.insertBefore(e, box.children[i] || null); });
	while (box.children.length > l.length) box.lastElementChild.remove();
}
/* Die Prozess-Details, wie bei any.run: angedockt unter dem Baum (die Kopfzeile zieht sie groesser), im Bericht daneben */
function prozessdetails(schliessen) {
	const titel = make("b", "", T("Prozess-Details")), pid = make("span", "", ""), wort = make("span", "wort", ""), inhalt = make("div", "pdinhalt"), zuT = new Set();
	const kopf = make("div", "pdkopf", titel, pid, wort, make("span", "luft"), Object.assign(button("×", schliessen), { title: T("Schließen") })), el = make("div", "pdetails", kopf, inhalt);
	el.hidden = true;
	el.style.height = (+localStorage.glappaDetailhoehe || 300) + "px";
	kopf.title = T("Ziehen: höher oder niedriger");
	kopf.onpointerdown = e => {
		if (e.target.closest("button")) return;
		const y = e.clientY, h = el.offsetHeight;
		kopf.setPointerCapture(e.pointerId);
		kopf.onpointermove = e => { el.style.height = Math.max(90, Math.min(el.parentNode.offsetHeight - 120, h + y - e.clientY)) + "px"; };
		kopf.onpointerup = kopf.onpointercancel = () => { kopf.onpointermove = null; localStorage.glappaDetailhoehe = el.offsetHeight; };
	};
	let sig = "", wer = null;
	function zeichne(p, l, d) {
		el.hidden = !p;
		if (!p) return void (wer = null, sig = "");
		const neu = JSON.stringify([p, l]);
		if (neu === sig) return;
		sig = neu;
		const n = punkte(l), schlimm = Math.max(0, ...l.map(f => f.stufe)), sek = z => Math.max(0, Math.round((Date.parse(z) - d.von) / 100) / 10).toLocaleString(ort());
		pid.textContent = `PID ${p.pid ?? "?"}`;
		wort.textContent = { 3: T("Bösartig"), 2: T("Verdächtig") }[schlimm] || T("Kein Urteil");
		wort.className = "wort r" + schlimm;
		const z = fundzeichen(p, l), wert = (k, v) => v ? [make("div", "", make("b", "", k + ": "), v)] : [];
		const kreis = make("div", "pkreis r" + schlimm, make("b", "", String(n)), make("small", "", T("VON 100")));
		kreis.style.setProperty("--p", n + "%");
		kreis.title = T("Wie auffällig er ist: jeder Fund unten legt etwas drauf, ein bösartiger viel. Eine grobe Einschätzung, kein Virenscanner.");
		const kopie = Object.assign(button("⧉", () => navigator.clipboard.writeText(p.befehl || p.bild || "").then(() => { kopie.textContent = "✓"; setTimeout(() => { kopie.textContent = "⧉"; }, 1200); }, () => note(T("Kopieren ging nicht.")))), { title: T("Befehlszeile kopieren") });
		/* nach Schwere, darin nach Technik (mit Verweis zu MITRE), darin die Funde mit ihrem Beleg. Zugeklappt bleibt zugeklappt */
		const gruppen = [[3, T("Gefahr")], [2, T("Warnung")], [1, T("Sonstiges")]].flatMap(([s, t]) => {
			const f = l.filter(f => f.stufe === s), je = new Map();
			if (!f.length) return [];
			for (const x of f) (je.get(x.mitre || "") || je.set(x.mitre || "", []).get(x.mitre || "")).push(x);
			const punkt = x => make("div", "pfund", x.was + (x.belege.length > 1 ? T` (${x.belege.length} Mal)` : ""), ...x.belege.filter(Boolean).slice(0, 6).map(b => make("small", "", kurzpfad(b))), ...(x.belege.length > 6 ? [make("small", "", T`und ${x.belege.length - 6} weitere`)] : []));
			return [make("div", "pstufe s" + s, make("h5", "", t + " ", make("span", "", String(f.length))), ...[...je].map(([m, x]) => {
				if (!m) return make("div", "ptechnik", ...x.map(punkt));
				const a = Object.assign(make("a", "", m), { href: `https://attack.mitre.org/techniques/${m.replace(".", "/")}/`, target: "_blank", rel: "noopener noreferrer", title: T("Was das ist: bei MITRE ATT&CK nachlesen (neuer Tab)") });
				const t = make("details", "ptechnik", make("summary", "", a, ` ${TECHNIK[m] || ""} (${x.length})`), ...x.map(punkt));
				t.open = !zuT.has(s + m);
				t.ontoggle = () => { t.open ? zuT.delete(s + m) : zuT.add(s + m); allezu(); };
				return t;
			}))];
		});
		const falten = button("", () => { const l = [...inhalt.querySelectorAll("details.ptechnik")], auf = l.some(t => t.open); for (const t of l) t.open = !auf; }, "pfalten");
		const allezu = () => { const l = [...inhalt.querySelectorAll("details.ptechnik")]; falten.hidden = !l.length; falten.textContent = l.some(t => t.open) ? T("Alles zuklappen") : T("Alles aufklappen"); };
		const oben = inhalt.scrollTop, gleicher = wer === p.g;
		wer = p.g;
		inhalt.replaceChildren(
			make("div", "pdoben", make("div", "", make("h4", "", exe(p.bild) || "?"), ...[p.version, p.text].filter(Boolean).map(t => make("small", "", t)),
				...wert(T("Benutzer"), String(p.benutzer || "").split("\\").pop()), ...wert(T("Beginn"), `+${sek(p.z)} s` + (p.ende ? T`, Ende +${sek(p.ende)} s` : T(", läuft noch"))),
				...(z.size ? [make("div", "panzeichen", make("b", "", T("Anzeichen") + ": "), ...[...z].map(([n, x]) => zeichen(n, "s" + x.stufe, x.texte.join("\n"))))] : [])), kreis),
			make("b", "ptitel", T("Befehlszeile")), make("div", "pbefehl", make("code", "", p.befehl || p.bild || "?"), kopie),
			make("div", "pdreihe", button(T("Mehr Infos"), () => prozessblatt(p, l, d)), falten),
			...(gruppen.length ? gruppen : [make("p", "nichts", p.eigen ? T("Nichts Auffälliges an diesem Prozess.") : T("Nichts Auffälliges. Prozesse von Windows werden nur gezählt, nicht genau beobachtet."))]));
		allezu();
		inhalt.scrollTop = gleicher ? oben : 0;
	}
	return { el, zeichne };
}
/* "Mehr Infos": alles, was von diesem Prozess aufgezeichnet ist, in einem Fenster darueber */
function prozessblatt(p, l, d) {
	const dl = make("dialog", "webblatt pblatt"), x = d.ereignisse?.(p) || {}, uhr = z => { const s = (Date.parse(z) - d.von) / 1000; return isNaN(s) ? "" : `+${Math.max(0, s).toFixed(1)} s`; };
	const hash = Object.fromEntries(String(p.hashes || "").split(",").map(h => h.split("=")).filter(h => h[1]));
	const tab = (kopf, zeilen) => { const t = make("table", "bericht", make("tr", "", ...kopf.map(k => make("th", "", k)))); for (const z of zeilen.slice(0, 2000)) t.append(make("tr", "", ...z.map(v => make("td", "", v == null ? "" : String(v))))); return t; };
	const eltern = d.prozesse.find(q => q.g === p.pg), kinder = d.prozesse.filter(q => q.pg === p.g);
	const seiten = [[T("Allgemein"), null, make("dl", "", ...[[T("Datei"), p.bild], ["Version", p.version], [T("Beschreibung"), p.text], [T("Firma"), p.firma], [T("Befehlszeile"), p.befehl], [T("Benutzer"), p.benutzer],
		[T("Rechte"), { Low: T("eingeschränkt"), Medium: T("Benutzer"), High: "Administrator", System: "SYSTEM" }[p.stufe] || p.stufe], [T("Gestartet von"), eltern ? `${exe(eltern.bild)} (PID ${eltern.pid})` : p.eltern],
		[T("Hat gestartet"), kinder.map(k => `${exe(k.bild)} (PID ${k.pid})`).join(", ")], [T("Beginn"), uhr(p.z)], [T("Ende"), p.ende ? uhr(p.ende) : T("läuft noch")], ["SHA-256", hash.SHA256], ["MD5", hash.MD5],
		[T("Zugriffe"), `${T("Dateien")} ${p.dz || 0} · Registry ${p.rz || 0} · ${T("Netz")} ${p.nz || 0}`]].filter(([, v]) => typeof v === "string" ? v.trim() : v).flatMap(([k, v]) => [make("dt", "", k), make("dd", "", v)]))],
		[T("Dateien"), x.dateien, () => tab([T("Zeit"), T("Was"), T("Datei")], x.dateien.map(e => [uhr(e.z), e.art, kurzpfad(e.pfad)]))],
		["Registry", x.registry, () => tab([T("Zeit"), T("Was"), T("Schlüssel"), T("Wert")], x.registry.map(e => [uhr(e.z), e.art, kurzpfad(e.schluessel), e.wert]))],
		[T("Netz"), x.netz, () => tab([T("Zeit"), T("Protokoll"), T("Adresse"), "Port", T("Name")], x.netz.map(e => [uhr(e.z), e.protokoll, e.ziel, e.port, e.name]))],
		["DNS", x.dns, () => tab([T("Zeit"), T("Name"), T("Antwort")], x.dns.map(e => [uhr(e.z), e.frage, e.antwort]))],
		[T("Eingriffe"), x.eingriffe, () => tab([T("Zeit"), T("Was"), T("in")], x.eingriffe.map(e => [uhr(e.z), e.art, e.ziel]))]].filter(([, l]) => !l || l.length);
	const box = make("div", "pbseite"), leiste = make("div", "livereiter");
	const zeige = i => { [...leiste.children].forEach((b, k) => b.classList.toggle("an", k === i)); const s = seiten[i][2]; box.replaceChildren(typeof s === "function" ? s() : s); };
	leiste.append(...seiten.map(([t, l], i) => button(l ? `${t} ${l.length}` : t, () => zeige(i), "leise")));
	zeige(0);
	dl.append(make("div", "nakopf", make("b", "", `${exe(p.bild)} · PID ${p.pid ?? "?"}`), make("span", "luft"), Object.assign(button("×", () => dl.close(), "leise"), { title: T("Schließen") })), leiste, box,
		...((p.dz || 0) + (p.rz || 0) + (p.nz || 0) && seiten.length === 1 ? [make("small", "", T("Was er genau tat, wird nur beim Programm selbst aufgezeichnet, bei Prozessen von Windows nur gezählt."))] : []));
	dl.onclose = () => dl.remove();
	dl.onclick = e => { if (e.target === dl) dl.close(); };
	document.getElementById("wm").append(dl);      /* dort gelten die Farben des Terminals */
	dl.showModal();
}
/* Der Baum als Element, mit Filter darueber. zeichne({ prozesse: [{ g, pg, pid, bild, befehl, eltern, stufe, eigen, z, ende, dz, rz, nz }],
 * funde, von, bis (ms), leer, ereignisse(p) }) */
function prozessbaum() {
	const zu = new Set(), karten = new Map(), details = prozessdetails(() => waehle(null));
	let letzte = null, gewaehlt = null;
	const nochmal = () => letzte && zeichne(letzte);
	const suche = Object.assign(make("input", ""), { type: "search", placeholder: T("PID oder Name"), ariaLabel: T("Nach PID oder Name filtern"), spellcheck: false, oninput: nochmal });
	const nur = Object.assign(make("input", ""), { type: "checkbox", onchange: nochmal });
	const nurL = Object.assign(make("label", "haken", nur, " " + T("Nur Wichtiges")), { title: T("Nur, was auffiel, und wer es gestartet hat") });
	const alle = button("⊟", () => {
		if (!letzte) return;
		const b = stammbaum(letzte.prozesse), mit = letzte.prozesse.filter(p => b.kinder(p).length), auf = mit.some(p => !zu.has(p.g));
		for (const p of mit) auf ? zu.add(p.g) : zu.delete(p.g);
		nochmal();
	}, "leise");
	const gruppe = (cls, text, titel, auf) => {
		const zahl = make("small", "", ""), kopf = Object.assign(make("summary", "gruppe " + cls, make("span", "", text), zahl), { title: titel }), liste = make("div", "wurzeln");
		return { el: Object.assign(make("details", "", kopf, liste), { open: auf }), zahl, liste };
	};
	const vom = gruppe("eigen", T("★ Vom Programm"), T("Das Programm selbst und alles, was es startet"), true);
	const win = gruppe("", T("Windows im Hintergrund"), T("Neue Prozesse, die nicht vom Programm kommen: Dienste, WMI, Hintergrundaufgaben von Windows. Ihr Netz steht trotzdem in den Tabellen unten."), false);
	const leer = make("p", "nichts", ""), liste = make("div", "livebaum", vom.el, win.el);
	const el = make("div", "pbaum", make("div", "pfilter", suche, nurL, alle), liste, details.el);
	const waehle = g => { gewaehlt = g; nochmal(); if (g) karten.get(g)?.karte.scrollIntoView({ block: "nearest" }); };
	const klappe = g => { zu.has(g) ? zu.delete(g) : zu.add(g); nochmal(); };
	const neu = g => {
		const k = { tri: make("button", "tri"), karte: make("div", "proz"), zeit: make("i", ""), kinder: make("div", "kinder"), sig: "" };
		k.tri.type = "button";
		k.tri.onclick = () => klappe(g);
		k.karte.tabIndex = 0;
		k.karte.role = "button";
		k.karte.onclick = () => waehle(g);
		k.karte.onkeydown = e => {
			if (e.key === "Enter" || e.key === " ") { e.preventDefault(); waehle(g); }
			else if (!k.tri.hidden && (e.key === "ArrowLeft") !== zu.has(g) && /^Arrow(Left|Right)$/.test(e.key)) { e.preventDefault(); klappe(g); }
		};
		k.leiste = make("div", "pzeit", k.zeit);
		k.el = make("div", "ast", make("div", "zeile", k.tri, k.karte), k.kinder);
		karten.set(g, k);
		return k;
	};
	const zaehler = (n, name, titel) => Object.assign(make("span", "zahl" + (n ? "" : " null"), zeichen(name), kurzzahl(n)), { title: `${n.toLocaleString(ort())} ${titel}` });
	function zeichne(d) {
		letzte = d;
		const b = stammbaum(d.prozesse), je = fundeje(d.funde), q = suche.value.trim().toLowerCase(), funde = new Map(d.prozesse.map(p => [p.g, je(p)]));
		const rang = p => Math.max(0, ...funde.get(p.g).map(f => f.stufe));
		const passt = p => (!q || String(p.pid ?? "").startsWith(q) || exe(p.bild).toLowerCase().includes(q) || String(p.befehl || "").toLowerCase().includes(q)) && (!nur.checked || rang(p) > 1 || p.eigen && b.wurzel(p));
		const sicht = new Map(), sieht = p => { if (!sicht.has(p.g)) { sicht.set(p.g, false); sicht.set(p.g, [...b.kinder(p).map(sieht), passt(p)].some(Boolean)); } return sicht.get(p.g); };
		const filter = !!q || nur.checked, dauer = Math.max(1, d.bis - d.von), lage = t => Math.max(0, Math.min(100, (t - d.von) / dauer * 100));
		const zweig = p => {
			const k = karten.get(p.g) || neu(p.g), kinder = b.kinder(p).filter(sieht), istzu = zu.has(p.g) && !filter, r = rang(p), l = funde.get(p.g);
			k.tri.hidden = !kinder.length;
			k.el.classList.toggle("zu", istzu && !!kinder.length);
			k.tri.ariaExpanded = String(!istzu);
			k.tri.title = istzu ? T("Aufklappen: was er gestartet hat") : T("Zuklappen");
			k.tri.ariaLabel = `${k.tri.title} (${exe(p.bild)})`;
			k.kinder.hidden = istzu;
			abgleich(k.kinder, istzu ? [] : kinder.map(zweig));
			/* die Zeitleiste rueckt mit jeder Sekunde, die Karte selbst wird nur neu, wenn sich an ihr etwas aendert */
			const a = Date.parse(p.z) || d.von, e = p.ende ? Date.parse(p.ende) || d.bis : d.bis;
			k.zeit.style.left = Math.min(98.5, lage(a)) + "%";
			k.zeit.style.width = `max(3px, ${Math.max(0, lage(e) - lage(a))}%)`;
			k.zeit.className = p.ende ? "aus" : "an";
			k.leiste.title = T`Lief ab ${Math.max(0, Math.round((a - d.von) / 100) / 10)} s` + (p.ende ? T`, ${Math.max(0, Math.round((e - a) / 100) / 10)} s lang` : T(", läuft noch"));
			const sig = JSON.stringify([p.pid, p.bild, p.befehl, p.eltern, p.stufe, p.eigen, !!p.ende, p.dz, p.rz, p.nz, l.map(f => f.stufe + f.was), istzu && kinder.length && b.zahl(p), filter && !passt(p)]);
			k.karte.classList.toggle("gewaehlt", gewaehlt === p.g);
			k.karte.ariaPressed = String(gewaehlt === p.g);
			if (sig === k.sig) return k.el;
			k.sig = sig;
			const marke = herkunft(p), arg = argumente(p), z = fundzeichen(p, l);
			k.karte.className = `proz r${r}` + (gewaehlt === p.g ? " gewaehlt" : "") + (p.eigen ? " eigen" : "") + (p.ende ? " ende" : "") + (filter && !passt(p) ? " nurweg" : "");
			k.karte.title = [p.bild, p.befehl, p.ende ? T("beendet") : ""].filter(Boolean).join("\n");
			k.karte.replaceChildren(
				make("div", "z1", make("span", "pid", String(p.pid ?? "?")), marke ? Object.assign(make("span", "marke", marke), { title: HERKUNFT[marke] }) : "", zeichen(programmzeichen(p), "prog"), make("b", "", exe(p.bild) || "?"),
					eigenedatei(p) ? Object.assign(make("span", "pe", "PE"), { title: T("Eine eigene Programmdatei, kein Teil von Windows") }) : "", make("span", "befehl", arg.slice(0, 200)),
					istzu && kinder.length ? Object.assign(make("span", "plus", "+" + b.zahl(p)), { title: T`${b.zahl(p)} zugeklappt` }) : ""),
				make("div", "z2", make("span", "fz", ...[...z].map(([n, x]) => zeichen(n, "s" + x.stufe, x.texte.join("\n")))),
					make("div", "zahlen", zaehler(p.dz || 0, "datei", T("Zugriffe auf Dateien")), zaehler(p.rz || 0, "registry", T("Zugriffe auf die Registry")), zaehler(p.nz || 0, "netz", T("Verbindungen und DNS-Fragen")), k.leiste)));
			return k.el;
		};
		const wurzeln = d.prozesse.filter(b.wurzel), eigene = wurzeln.filter(p => p.eigen && sieht(p)), andere = wurzeln.filter(p => !p.eigen && sieht(p)), n = d.prozesse.filter(p => p.eigen).length;
		vom.zahl.textContent = String(n);
		win.zahl.textContent = String(d.prozesse.length - n);
		leer.textContent = filter && n ? T("Nichts, was zum Filter passt.") : d.leer || T("Das Programm hat keinen Prozess gestartet.");
		abgleich(vom.liste, eigene.length ? eigene.map(zweig) : [leer]);
		win.el.hidden = !andere.length;
		if (q && andere.length) win.el.open = true;
		abgleich(win.liste, andere.map(zweig));
		for (const g of karten.keys()) if (!d.prozesse.some(p => p.g === g)) { karten.delete(g); zu.delete(g); }
		/* der vorlaeufige Eintrag aus dem Start (start:PID) wird zum richtigen, sobald Sysmon ihn meldet: die Wahl zieht mit um */
		let p = d.prozesse.find(p => p.g === gewaehlt);
		if (gewaehlt && !p && /^start:/.test(gewaehlt)) { p = d.prozesse.find(p => p.eigen && `start:${p.pid}` === gewaehlt); if (p) { gewaehlt = p.g; karten.get(p.g)?.karte.classList.add("gewaehlt"); } }
		details.zeichne(p, p && funde.get(p.g), d);
		el.classList.toggle("mitdetails", !!p);
		const mit = d.prozesse.filter(p => b.kinder(p).length), auf = mit.some(p => !zu.has(p.g));
		alle.textContent = auf ? "⊟" : "⊞";
		alle.title = auf ? T("Alles zuklappen") : T("Alles aufklappen");
		alle.ariaLabel = alle.title;
		alle.disabled = !mit.length || filter;
	}
	return { el, liste, zeichne };
}
/* ── Die Live-Ansicht, wie bei any.run: im Fenster der VM links der Bildschirm (man kann mitklicken), darunter das Netz (HTTP,
 * Verbindungen, DNS, Dateien), rechts das Urteil, das sich mit jedem Fund aendert, die Zeit mit "+60 s" und "Stopp", CPU und RAM
 * und der Baum der Prozesse mit Zaehlern (Dateien, Registry, Netz). Unten der neueste Fund. Am Ende der ganze Bericht. ── */
/* Die Schritte bis zum Lauf und danach schickt das Hilfsprogramm auf Deutsch (vmturbo.py schritt): hier stehen sie, damit sie auch auf
 * Englisch gehen. {0}: was darin wechselt. Was hier fehlt, bleibt, wie es kam */
const SCHRITTE = ["Bereite vor …", "Wartet auf den Agent in Windows …", "Bringt den Agent in Windows auf den neuen Stand …", "Aktiviert Windows mit deinem Schlüssel …",
	"Wartet, bis Windows still ist (nur beim ersten Mal) …", "Merkt sich den sauberen Stand (nur beim ersten Mal) …", "Merkt sich einen vorläufigen sauberen Stand (den richtigen nimmt sie auf, wenn Windows fertig ist) …",
	"Windows wird noch ausgestattet ({0}) …", "Wartet, bis {0} fertig installiert ist, dann pausiert das Ausstatten …",
	"Windows soll vor dem ersten Lauf {0} Minuten laufen (Programme prüfen, wie lange der PC schon an ist): noch {1} min …",
	"Öffnet die Adresse im Browser in Windows …", "Gibt Windows das Programm …", "Gibt Windows das Programm … {0} %",
	"Windows öffnet das Programm, die Zeit läuft erst danach …", "Programm läuft: noch {0} s …", "Programm läuft, bis du beendest …", "Aufzeichnung endet, der Bericht entsteht in Windows (bei langen Läufen ein paar Minuten) …",
	"Holt den Bericht …", "Wertet den Netzwerkverkehr aus …", "Prüft den Ruf der Namen und Adressen (Whitelist, Sperrlisten, Land) …",
	"Stellt den Weg ins Netz her …", "Verbindet sich mit Tor … {0} %", "Der Weg ins Netz ging nicht auf: Tor kommt nicht zustande. Gibt es in diesem Land gerade keinen Ausgang?",
	"Der Weg ins Netz ging nicht auf: der Router antwortet nicht.", "Der Weg ins Netz ging nicht auf: Der Proxy antwortet nicht: {0}", "Der Weg ins Netz ging nicht auf: Der Proxy lässt uns nicht: {0}",
	"Der Weg ins Netz ging nicht auf: Das VPN antwortet nicht: {0}", "Der Weg ins Netz ging nicht auf: {0}", "Such erst einen Proxy aus (oder leg einen an).", "Such erst ein VPN aus (oder leg eins an).",
	"So sieht ein Proxy aus: socks5://name:passwort@adresse:port (oder http://…, Name und Passwort nur, wenn er sie verlangt).",
	"Einen Proxy auf diesem PC selbst erreicht die Analyse-VM nicht, sie ist von ihm abgeschottet.",
	"Das ist keine WireGuard-Konfiguration (Datei .conf mit [Interface] und [Peer], PrivateKey, Address, PublicKey, Endpoint).",
	"Die Konfiguration hat mehrere [Peer], es geht nur einer.",
	"Der Endpoint muss ein Name oder eine IPv4-Adresse mit Port sein.",
	"Diese Analyse läuft noch.",
	"Abgebrochen.", "Windows nimmt die Datei nicht an.", "Windows hat das Programm nicht angenommen.", "Windows konnte das Programm nicht ablegen: {0}"]
	.map(s => [s, new RegExp("^" + s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\\\{\d\\\}/g, "(.+)") + "$")]);
function schritttext(s) {
	for (const [t, r] of SCHRITTE) { const m = r.exec(s || ""); if (m) return T(t, ...m.slice(1)); }
	return s || "";
}
const LIVESTUFE = { 3: T("Bösartig"), 2: T("Verdächtig"), 1: T("Noch nichts Bösartiges") };
/* start: die VM kommt erst hoch oder bekommt gerade die Datei ({ surfen }). Bis start.fertig (oder start.fehler) steht die Ansicht
 * schon da, mit Windows-Logo und leeren Platzhaltern, und oben, was gerade passiert (m.live.laedt) */
async function liveansicht(m, name, vorher, start) {
	const c = m.c;
	if (m.live) m.live.weg();
	const zeit = s => (s >= 3600 ? Math.floor(s / 3600) + ":" : "") + `${String(Math.floor(s / 60) % (s >= 3600 ? 60 : 1e9)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
	const kurzbild = exe, kurz = kurzpfad;
	const st = { ab: 0, p: new Map(), d: [], r: [], n: [], q: [], x: [], w: [], k: [], last: [], gesagt: new Set(), start: Date.now(), rf: {}, rfl: false, rfnach: 0, lokal: false, tab: "HTTP" };
	/* rechts */
	const urteilz = make("div", "liveurteil u0 offen", T("Startet …"));
	const kopf = make("div", "livekopf", make("b", "", winlogo(), name || ""), make("small", "", ""));
	const uhr = make("b", "liveuhr", "--:--");
	/* Solange sie noch wartet (Windows wird ausgestattet, laeuft sich warm): wie weit, und auf Wunsch nicht weiter warten */
	const warte = make("div", "livewarte", make("progress", "laden"), make("small", "", ""),
		button(T("Nicht warten: Probe gleich starten"), () => turbo.steuer(c.id, "eilig").then(r => r.fehler && note(r.fehler)), "leise"));
	warte.hidden = true;
	/* Bild gross: die Tabellen unten weg, rechts schmaler. Das Fenster der VM waechst, und Windows nimmt eine groessere Aufloesung */
	const gross = Object.assign(button("⤢", () => m.el.classList.toggle("nurbild"), "leise"), { title: T("Bildschirm groß oder mit Tabellen") });
	const mehr = button(T("+60 s"), () => turbo.steuer(c.id, "mehr", 60).then(r => r.fehler && note(r.fehler)), "leise");
	/* Stopp geht immer: im Lauf wertet es gleich aus (zweimal: sofort), solange der Bericht entsteht (oder haengt), nimmt es, was die
	 * Live-Ansicht schon hat, vorher bricht es ab (vmturbo.py analysesteuer) */
	const halt = button(T("Beenden"), () => { halt.classList.add("gedrueckt"); if (start && !start.fertig) return void stop(m); turbo.steuer(c.id, "stopp").then(r => r.fehler && note(r.fehler)); }, "stopp");
	const wegzeile = make("div", "liveweg");              /* wie es ins Netz geht, und wo es herauskommt */
	/* Startete Windows das Programm nicht (Agent: t "start"), steht hier warum */
	const startfehler = make("div", "livefehler");
	startfehler.hidden = true;
	const last = make("div", "livelast");
	const pb = prozessbaum(), baum = pb.el;
	const reiter = make("div", "livereiter"), funde = make("ul", "verhalten livefunde");
	const zeigbaum = button(T("Prozesse"), () => { baum.hidden = false; funde.hidden = true; reiter.querySelectorAll("button").forEach((b, k) => b.classList.toggle("an", !k)); }, "leise");
	const zeigfunde = button(T("Verhalten"), () => { baum.hidden = true; funde.hidden = false; reiter.querySelectorAll("button").forEach((b, k) => b.classList.toggle("an", !!k)); }, "leise");
	reiter.append(zeigbaum, zeigfunde);
	funde.hidden = true;
	zeigbaum.classList.add("an");
	const knoepfe = make("div", "liveknoepfe");
	const rechts = make("div", "liverechts", urteilz, kopf, make("div", "livezeit", "⏳ ", uhr, mehr, halt, gross), wegzeile, startfehler, warte, last, reiter, baum, funde, knoepfe);
	/* unten */
	const tabs = {}, untenreiter = make("div", "livereiter"), untenbox = make("div", "livetabellen"), legende = make("div", "legende");
	/* Unter den Reitern, was die Tabelle zeigt, wie weit die Listen fuer den Ruf sind, und der Weg zur Whitelist */
	const LEGENDE = { HTTP: T("Jeder Aufruf einer Webseite in der VM. Rosa mit ★: vom Programm, grau: von Windows selbst."),
		[T("Verbindungen")]: T("Jede Verbindung der VM ins Internet. Gesendet und Empfangen: Nutzdaten in Bytes, ohne Kopfzeilen."),
		DNS: T("Nach welchen Namen gefragt wurde, und welche Adressen zurückkamen."),
		[T("Gefahren")]: T("Was auf einer Sperrliste steht (✖) oder auffällt (!). Geprüft wird hier auf dem PC, gegen frei verfügbare Listen."),
		[T("Dateien")]: T("Was das Programm an Dateien anlegt, ändert oder löscht."),
		[T("Klicks")]: T("Wo die Analyse von selbst geklickt hat (Lizenz annehmen, Weiter, Installieren …).") };
	const lokalhaken = Object.assign(make("input", ""), { type: "checkbox" });
	lokalhaken.onchange = () => { st.lokal = lokalhaken.checked; if (st.letzte) zeichne(st.letzte); };
	const lokalL = make("label", "haken", lokalhaken, " " + T("auch lokale"));
	lokalL.title = T("Auch Rundrufe im lokalen Netz und Pakete an das Netz der VM zeigen (geht nicht ins Internet)");
	const listenknopf = Object.assign(button(T("Whitelist …"), () => rufblatt(() => show(c.id)), "leise"), { title: T("Whitelist und Sperrlisten") });
	const zeiglegende = () => {
		const s = st.rfstand, netzreiter = ![T("Dateien"), T("Klicks")].includes(st.tab);
		legende.replaceChildren(make("span", "", LEGENDE[st.tab] || ""),
			...(netzreiter && s && !s.bereit ? [make("span", "rufstand", s.laedt ? T`Lädt die Listen für den Ruf … ${s.jetzt || ""}` : T("Die Listen für den Ruf fehlen") + (s.fehler ? ": " + s.fehler : "."))] : []),
			...([T("Verbindungen"), "DNS"].includes(st.tab) ? [lokalL] : []), ...(netzreiter ? [listenknopf] : []));
	};
	for (const k of ["HTTP", T("Verbindungen"), "DNS", T("Gefahren"), T("Dateien"), T("Klicks")]) {
		tabs[k] = { el: make("div", ""), knopf: button(k, () => { st.tab = k; for (const t of Object.values(tabs)) { t.el.hidden = t !== tabs[k]; t.knopf.classList.toggle("an", t === tabs[k]); } zeiglegende(); }, "leise") };
		untenreiter.append(tabs[k].knopf);
		untenbox.append(tabs[k].el);
	}
	tabs.HTTP.knopf.click();
	const statuszeile = make("div", "livestatus", T("Bereitet vor …"));
	const unten = make("div", "liveunten", untenreiter, legende, untenbox, statuszeile);
	/* Oben ueber dem Bild, wie bei any.run: was gerade ist (startet, laedt hoch, interaktiv, wertet aus). "Interaktiv" laesst sich
	 * wegklicken, der Rand um das Bild bleibt gruen, solange man die VM steuert */
	const hk = make("b", "", ""), ht = make("span", "", ""), hb = make("i", ""), hinweis = make("div", "livehinweis", make("span", "kreisel"), zeichen("bildschirm"), hk, ht,
		Object.assign(button("×", () => { hinweisweg = true; hinweis.hidden = true; }), { title: T("Schließen") }), make("div", "balken", hb));
	let hinweisweg = false, aus = false;
	const banner = (art, k, t, anteil = null) => {
		hinweis.className = "livehinweis " + art;
		hinweis.hidden = !art || art === "frei" && hinweisweg;
		hk.textContent = k || "";
		ht.textContent = t || "";
		hb.parentNode.hidden = anteil == null;
		hb.style.width = (anteil || 0) * 100 + "%";
	};
	banner("");
	/* Bis das Bild der VM da ist: das Logo. Bis das Programm laeuft: leere Karten und Zeilen, die schimmern */
	const wand = make("div", "livelogo", winlogo());
	wand.hidden = !!m.rfb;
	const karten = make("div", "geruest", ...[0, 1, 2, 2, 1, 0, 1].map((t, i) => { const k = make("div", "gkarte", make("i", ""), make("i", ""), make("i", "")); k.style.marginLeft = t * 22 + 16 + "px"; k.style.setProperty("--n", i); return k; }));
	const zeilen = make("div", "geruest", ...[0, 1, 2, 3, 4].map(i => { const z = make("div", "gzeile", ...[1, 2, 3, 4, 5].map(() => make("i", ""))); z.style.setProperty("--n", i); return z; }));
	baum.append(karten);
	untenbox.append(zeilen);
	const geladen = ja => { for (const x of [rechts, unten]) x.classList.toggle("laedt", !ja); };
	geladen(false);
	const hinein = bild => { m.el.classList.remove("card"); m.el.classList.add("live"); m.el.replaceChildren(...(bild ? [bild] : []), rechts, unten, hinweis, wand); };
	hinein(m.el.querySelector(":scope > .vnc"));
	if (start?.surfen) m.el.classList.add("nurbild");
	m.live = {
		/* Das Logo geht erst, wenn Windows zu sehen ist: vorher schickt QEMU ein kleines Bild "Guest has not initialized the display" */
		start, bild(n = 0) {
			if (aus || wand.hidden) return;
			if (n < 240 && !(m.el.querySelector(".vnc canvas")?.width > 800)) return void setTimeout(() => m.live?.bild(n + 1), 250);
			wand.classList.add("da");
			setTimeout(() => { wand.hidden = true; }, 500);
		},
		rein(bild) { hinein(bild); },          /* neu verbunden: das neue Bild an die Stelle des alten */
		/* Nur, solange sie laedt: danach (null) sagt es zeichne */
		laedt: start && ((k, t, anteil) => { banner("laedt", k, t, anteil); statuszeile.textContent = t; }),
		weg() { aus = true; m.el.classList.remove("live", "nurbild", "steuerbar"); for (const x of [rechts, unten, hinweis, wand]) x.remove(); m.live = null; },
	};
	const tabelle = (kopfz, zeilen, leer) => {
		if (!zeilen.length) return make("p", "nichts", leer);
		const t = make("table", "bericht");
		t.append(make("tr", "", ...kopfz.map(k => make("th", "", k))));
		for (const z of zeilen) t.append(make("tr", z.cls || "", ...z.map(x => x instanceof Node ? make("td", "", x) : make("td", "", x == null ? "" : String(x)))));
		return t;
	};
	const zeichne = r => {
		st.letzte = r;                       /* st.r sind die Registry-Ereignisse */
		const prozesse = [...st.p.values()];
		/* der Bericht bis hierher, fuer das Urteil (verhalten) */
		const b = { prozesse: prozesse.map(p => ({ ...p, vomprogramm: p.eigen, guid: p.g, elternguid: p.pg })), dateien: st.d, registry: st.r,
			verbindungen: st.n.map(x => ({ ...x, prozess: x.bild })), dns: st.q.map(x => ({ ...x, prozess: x.bild })), eingriffe: st.x, netz: r.netz, probe: { sha256: r.sha256, link: r.link }, ruf: st.rf };
		const l = verhalten(b), [stufe, wort] = l.length ? urteil(l) : [0, ""];
		/* solange es laeuft, ist es noch kein Urteil: gestreift, bis etwas Schlimmes da ist oder es zu Ende ist */
		urteilz.className = "liveurteil u" + stufe + (stufe < 2 && r.stand !== "fertig" ? " offen" : "");
		urteilz.textContent = r.laeuft || r.stand === "fertig" ? (stufe ? wort : LIVESTUFE[1]) : schritttext(r.schritt);
		kopf.lastChild.textContent = (r.link ? T`Link · ${r.einstellungen?.browser || ""}` : `MD5 ${r.md5 || ""}`) + ` · Windows 11 · ${new Date(r.seit * 1000).toLocaleTimeString()}`;
		/* die Zeit: im Lauf, was noch bleibt; danach, wie lange der Bericht schon entsteht */
		const ende = r.stand === "fertig" || r.stand === "fehler" || r.stand === "nichts";
		const offen = r.rest < 0;              /* ohne Grenze: die Uhr zaehlt, wie lange es schon laeuft */
		uhr.textContent = r.laeuft ? zeit(offen ? Math.max(0, Date.now() / 1000 - r.gestartet) : r.rest || 0) : ende ? (r.stand === "fertig" ? T("fertig") : "--:--")
			: r.auswertung ? T`Bericht ${zeit(Math.max(0, Date.now() / 1000 - r.auswertung))}` : r.sekunden ? zeit(r.sekunden) : "--:--";
		uhr.classList.toggle("noch", !r.laeuft && !ende);
		wegzeile.textContent = r.weg && (r.weg.modus !== "direkt" || r.weg.lesen) ? "🌐 " + wegtext(r.weg, r.ausgang, st.rf) : "";
		uhr.title = r.laeuft ? (offen ? T("So lange läuft es schon. Es läuft, bis du beendest.") : T("So lange läuft das Programm noch")) : r.auswertung && !ende ? T("So lange entsteht der Bericht schon. Beenden nimmt, was bis jetzt da ist.") : "";
		mehr.disabled = !r.laeuft;
		mehr.hidden = offen;
		halt.disabled = ende;
		halt.title = r.laeuft ? (r.stopp ? T("Noch einmal: sofort aufhören, ohne auf Windows zu warten") : T("Aufzeichnung beenden: der Bericht entsteht, danach ist die VM gelöscht"))
			: r.auswertung ? T("Nicht länger auf den Bericht warten: er kommt aus dem, was die Live-Ansicht schon hat") : T("Die Analyse abbrechen");
		if (!r.stopp && !r.abbruch) halt.classList.remove("gedrueckt");
		/* startete das Programm nicht: warum (und ob es ueberhaupt ein Windows-Programm ist) */
		const sf = st.los;
		startfehler.hidden = !sf || sf.ok;
		if (sf && !sf.ok) startfehler.replaceChildren(make("b", "", T("Windows hat es nicht gestartet.")), " " + (sf.fehler || ""),
			...(sf.mz === false ? [make("small", "", T("Die Datei ist kein Windows-Programm: sie beginnt nicht mit „MZ“, wie jedes Programm für Windows. Vermutlich ist sie verschlüsselt, beschädigt oder unvollständig heruntergeladen. Ein Abgleich der SHA-256 mit der Seite des Herstellers zeigt das."))] : []));
		warte.hidden = !r.wartet;
		if (r.wartet) {
			const f = r.fortschritt || {}, balken = warte.firstChild;
			if (r.wartet === "ausstatten" && f.von) Object.assign(balken, { max: f.von, value: Math.max(0, (f.nr || 1) - 1) }); else balken.removeAttribute("value");
			warte.children[1].textContent = r.wartet === "laufzeit" ? T("Windows läuft sich noch warm: manche Programme prüfen, wie lange ein PC schon an ist.")
				: f.rest ? T`Installiert Programm ${f.nr} von ${f.von}: ${f.was} · noch etwa ${Math.max(1, Math.ceil(f.rest / 60))} min` : f.was || "";
			warte.lastChild.disabled = !!r.eilig;
			warte.lastChild.textContent = r.eilig ? T("Gleich: sobald das Programm fertig installiert ist, das gerade dran ist …") : T("Nicht warten: Probe gleich starten");
		}
		/* CPU und RAM: wie Windows selbst sie sieht (Agent ab Fassung 11), sonst von aussen am QEMU-Prozess (der hat nach ein paar Minuten
		 * jeden Speicher einmal beruehrt und zeigt dann immer 100 %) */
		const x = r.gast ? { cpu: r.gast.cpu, ram: r.gast.ram, mem: 100 } : m.mess;
		const ram = x ? Math.min(100, Math.round(x.ram / x.mem * 100)) : 0;   /* QEMU braucht selbst etwas mehr, als die VM hat */
		if (x && !ende) { st.last.push([Math.round(x.cpu ?? 0), ram]); if (st.last.length > 200) st.last.shift(); }
		const verlauf = (k, i) => { const n = st.last.at(-1)[i]; return Object.assign(make("span", "", make("div", "", ...st.last.slice(-60).map(w => { const b = make("i", w[i] < 60 ? "" : w[i] < 85 ? "viel" : "voll"); b.style.height = Math.max(4, w[i]) + "%"; return b; })), `${k} ${n} %`), { title: T`${k}: jetzt ${n} %, der Verlauf links davon` }); };
		last.replaceChildren(...(st.last.length ? [verlauf("CPU", 0), verlauf("RAM", 1)] : []));
		/* der neueste Fund unten, wie bei any.run "Warning [7568] hamachi-2.exe Suspicious use of NETSH.EXE" */
		for (const f of l) f.belege.forEach((g, i) => { const was = f.art || f.was; if (!st.gesagt.has(was + g)) { st.gesagt.add(was + g); st.neu = { ...f, was, beleg: g, wer: st.p.get(f.belegvon[i]) }; } });
		if (st.neu) statuszeile.replaceChildren(make("b", "s" + st.neu.stufe, { 3: T("Gefahr"), 2: T("Warnung"), 1: "Info" }[st.neu.stufe]), ...(st.neu.wer ? [make("span", "wer", ` [${st.neu.wer.pid}] ${kurzbild(st.neu.wer.bild)}`)] : []), " " + st.neu.was + (st.neu.beleg ? " · " + kurz(st.neu.beleg).slice(0, 120) : ""));
		else if (st.los && !st.los.ok) statuszeile.replaceChildren(make("b", "s3", T("Fehler")), " " + T`Windows hat „${name}“ nicht gestartet: ${st.los.fehler || "?"}`);
		else statuszeile.textContent = schritttext(r.schritt);
		zeigfunde.textContent = T`Verhalten ${l.length}`;
		funde.replaceChildren(...l.map(f => make("li", "s" + f.stufe, make("b", "", { 3: "!!!", 2: "!!", 1: "i" }[f.stufe] + " "), f.was, f.mitre ? make("small", "mitre", " " + f.mitre) : "", f.beleg ? make("small", "beleg", kurz(f.beleg)) : "")));
		/* der Baum, in zwei Gruppen: vom Programm (es selbst und was es startet), und neue Prozesse von Windows (Dienste, WMI, COM) */
		const neeigen = prozesse.filter(p => p.eigen).length, nwin = prozesse.length - neeigen;
		pb.zeichne({ prozesse, funde: l, von: (r.gestartet || r.seit) * 1000, bis: (r.auswertung || (r.laeuft ? Date.now() / 1000 : r.seit)) * 1000,
			leer: st.los && !st.los.ok ? T("Es läuft nicht: Windows hat es nicht gestartet.") : T("Noch kein Prozess des Programms."),
			ereignisse: p => ({ dateien: st.d.filter(e => e.g === p.g), registry: st.r.filter(e => e.g === p.g), netz: st.n.filter(e => e.g === p.g), dns: st.q.filter(e => e.g === p.g), eingriffe: st.x.filter(e => e.g === p.g) }) });
		zeigbaum.textContent = T`Prozesse ${neeigen}`;
		zeigbaum.title = T`${neeigen} vom Programm, dazu ${nwin} neue von Windows`;
		/* unten: das Netz aus dem Mitschnitt, mit dem Prozess (Sysmon: vom Programm n und q, von Windows w) und dem Ruf (Hilfsprogramm) */
		const wer = wervon([...st.n, ...st.w.filter(w => w.ziel)], [...st.q, ...st.w.filter(w => w.frage)]);
		const nb = netzbild(r.netz, st.rf, wer, r.gestartet || r.seit);
		const fehlen = [...netzschluessel(nb, wer), ...(r.ausgang?.ip ? [r.ausgang.ip.toLowerCase()] : [])].filter(k => !st.rf[k] || st.rf[k].r === "pruefen");
		if (fehlen.length && !st.rfl && Date.now() >= st.rfnach) {   /* nur, was noch fehlt; laden die Listen noch, alle 3 s wieder */
			st.rfl = true;
			turbo.ruf(fehlen).then(x => {
				Object.assign(st.rf, x.ruf || {});
				st.rfstand = x.stand || st.rfstand;
				st.rfnach = Date.now() + (x.fehler ? 30000 : x.stand?.bereit ? 0 : 3000);
				st.rfl = false;
			});
		}
		const nt = netztabellen(nb, { lokal: st.lokal, danach: () => { st.rf = {}; }, zurueck: () => show(c.id) });
		tabs.HTTP.el.replaceChildren(nt.web);
		tabs[T("Verbindungen")].el.replaceChildren(nt.verb);
		tabs.DNS.el.replaceChildren(nt.dns);
		tabs[T("Gefahren")].el.replaceChildren(nt.gefahren);
		tabs[T("Dateien")].el.replaceChildren(tabelle([T("Zeit"), T("Was"), T("Datei"), T("Prozess")], st.d.slice(-300).map(d => [String(d.z || "").replace(/^.*T(\d\d:\d\d:\d\d).*$/, "$1"), d.art, kurz(d.pfad), kurzbild(d.bild)]), T("Noch keine Datei.")));
		for (const [k, n] of [["HTTP", nt.n.web], [T("Verbindungen"), nt.n.verb], ["DNS", nt.n.dns], [T("Gefahren"), nt.n.gefahren], [T("Dateien"), st.d.length], [T("Klicks"), st.k.length]]) tabs[k].knopf.textContent = `${k} ${n}`;
		tabs[T("Klicks")].knopf.hidden = r.einstellungen?.klick !== "ja";
		tabs[T("Klicks")].el.replaceChildren(tabelle([T("Zeit"), T("Knopf"), T("Fenster"), T("Prozess")], st.k.map(k => [String(k.z || "").replace(/^.*T(\d\d:\d\d:\d\d).*$/, "$1"), k.knopf, k.fenster, k.bild]), st.kf ? T("Das Klicken von selbst ging nicht: ") + st.kf : T("Noch kein Klick.")));
		tabs[T("Gefahren")].knopf.classList.toggle("warn", nb.gefahren.some(g => g.ruf.r === "boese"));
		zeiglegende();
		/* geladen ist, wenn es laeuft (oder zu Ende ist); steuern laesst sie sich, solange es laeuft */
		geladen(r.laeuft || r.auswertung || ende);
		m.el.classList.toggle("steuerbar", !!r.laeuft);
		if (r.laeuft) banner("frei", T("Interaktiv"), T("Du steuerst diese VM. Klick hinein und tippe."));
		else if (ende) banner("");
		else if (r.auswertung) banner("laedt", T("Wertet aus"), T("Der Bericht entsteht."));
		else { const p = /… (\d+) %$/.exec(r.schritt || ""); banner("laedt", T("Startet"), r.wartet ? schritttext(r.schritt) : p ? T`Windows nimmt die Datei an: ${p[1]} %` : T("Die VM lädt. Gleich steuerst du sie."), p ? p[1] / 100 : null); }
	};
	/* Was schiefging, als Blatt: mit dem Fenster der VM waere auch die Meldung darin weg */
	const gingnicht = r => sheet(T("ANALYSE GING NICHT"), schritttext(r.schritt), button(T("Nochmal"), () => analysieren(c, vorher)), button(T("Zurück"), () => show(null), "leise"));
	/* Erst muss die VM da und die Datei in ihr sein (analyseschicken) */
	if (start) {
		m.live.laedt(T("Startet"), T("Die VM lädt. Gleich steuerst du sie."));
		while (!start.fertig && !start.fehler) { await new Promise(r => setTimeout(r, 100)); if (aus || on.get(c.id) !== m) return; }
		if (start.fehler) { m.live.weg(); return gingnicht({ schritt: start.fehler }); }
		m.live.laedt = null;
	}
	for (let nr = 0; ; nr++) {
		await new Promise(r => setTimeout(r, nr < 20 ? 500 : 1500));      /* am Anfang tut sich viel */
		if (aus) return;
		if (on.get(c.id) !== m) {             /* ihr Fenster ist zu (die VM ist aus und geloescht): kommt der Bericht noch, ihn zeigen */
			for (let k = 0; k < 40 && st.nr; k++) {
				const r = await turbo.analyse(c.id);
				if (r.nr !== st.nr || r.stand === "nichts") return;
				if (r.stand === "fehler") return gingnicht(r);
				if (r.stand === "fertig") return void (r.bericht && bericht(c, r.bericht));
				await new Promise(z => setTimeout(z, 1500));
			}
			return;
		}
		const r = await turbo.analyse(c.id, st.ab);
		if (aus) return;
		if (r.stand === "keinkontakt") continue;   /* das Hilfsprogramm antwortet gerade nicht: gleich nochmal */
		st.nr ||= r.nr;
		for (const e of r.live || []) {
			if (e.t === "start") {        /* gestartet: das Programm gleich im Baum, bis Sysmon es meldet (dann mit allem) */
				st.los = e;
				if (e.ok && e.pid && e.name && ![...st.p.values()].some(p => p.eigen && +p.pid === +e.pid))
					st.p.set("start:" + e.pid, { t: "p", g: "start:" + e.pid, pid: e.pid, bild: e.name + ".exe", befehl: "", eigen: true, dz: 0, rz: 0, nz: 0 });
			}
			else if (e.t === "p") { if (e.eigen) st.p.delete("start:" + e.pid); st.p.set(e.g, { ...e, dz: 0, rz: 0, nz: 0, eigen: !!e.eigen }); }
			else if (e.t === "e") { const p = st.p.get(e.g); if (p) p.ende = e.z; }
			else if (e.t === "z") for (const [g, dz, rz, nz] of e.n || []) { const p = st.p.get(g); if (p) Object.assign(p, { dz, rz, nz }); }
			else if (e.t === "w") st.w.push(e);   /* Netz von Windows selbst: nur wer es war (PID, Prozess) */
			else if (e.t === "k") st.k.push(e);   /* von selbst geklickt */
			else if (e.t === "kf") st.kf = e.fehler;
			else if (st[e.t]) { const p = st.p.get(e.g); st[e.t].push({ ...e, pid: p?.pid, eigen: !!p?.eigen, prozess: e.bild, von: e.von || e.bild }); }
		}
		st.ab = r.n ?? st.ab;
		zeichne(r);
		if (r.stand === "nichts") {       /* das Hilfsprogramm weiss nichts mehr davon (neu gestartet): nicht ewig weiter warten */
			statuszeile.textContent = T("Die Analyse ist beim Hilfsprogramm nicht mehr da (wurde es neu gestartet?).");
			knoepfe.replaceChildren(button(T("Nochmal"), () => analysieren(c, vorher)), button(T("Schließen"), () => m.live?.weg(), "leise"));
			return;
		}
		if (r.stand === "fertig" || r.stand === "fehler") {
			if (r.stand === "fertig" && r.bericht) {
				const l = verhalten(r.bericht), [stufe, wort] = urteil(l), nie = r.bericht.probe?.gestartet === false && !r.bericht.probe?.link;
				urteilz.className = "liveurteil u" + (nie && stufe < 2 ? 0 : stufe);
				urteilz.textContent = nie && stufe < 2 ? T("Startete nicht") : wort;
				statuszeile.textContent = (r.bericht.abgebrochen ? r.bericht.abgebrochen + " " + T("Der Bericht kommt aus der Live-Ansicht.") : T("Fertig.") + " " + vmerkennung(r.bericht).fazit);
				knoepfe.replaceChildren(button(T("Ganzer Bericht"), () => bericht(c, r.bericht)), button(T("Als HTML speichern"), () => berichtspeichern(c, r.bericht), "leise"),
					button(T("Neue Analyse"), () => analysieren(c)), button(T("Schließen"), () => m.live?.weg(), "leise"));
				if (m.teilen) { m.teilen = false; berichtspeichern(c, r.bericht); }     /* Privatsphaere "auch als Datei" */
				m.vorher = vorher;
				m.geloescht = true;
				analysevorher.set(c.id, vorher);
				/* die VM ist gleich weg (das Hilfsprogramm schaltet sie aus und loescht ihre Platte): der Bericht kommt nach vorn */
				note(T("Die Analyse ist fertig. Die VM ist gelöscht, der Bericht bleibt (⋮ → Berichte …)."));
				/* erst, wenn ihr Fenster zu ist: das Ausschalten setzt die Uebersicht zurueck und nahm das Blatt sonst gleich wieder weg */
				(async () => { for (let k = 0; k < 60 && on.get(c.id) === m; k++) await new Promise(z => setTimeout(z, 500)); bericht(c, r.bericht); })();
			} else {
				statuszeile.textContent = T("Die Analyse ging nicht: ") + schritttext(r.schritt);
				knoepfe.replaceChildren(button(T("Nochmal"), () => analysieren(c, vorher)), button(T("Schließen"), () => m.live?.weg(), "leise"));
				(async () => { for (let k = 0; k < 60 && on.get(c.id) === m; k++) await new Promise(z => setTimeout(z, 500)); if (on.get(c.id) !== m) gingnicht(r); })();
			}
			return;
		}
	}
}
/* ── Das Netz wie bei any.run (Live-Ansicht und Bericht): zu jeder Zeile der Ruf (Whitelist, Sperrlisten), das Land mit Flagge,
 * der Netzbetreiber und der Prozess, der sie aufgebaut hat. Nachgeschlagen wird im Hilfsprogramm (vmturbo.py Ruf): es hat die
 * Listen ganz heruntergeladen, keine Adresse einer Analyse geht dafuer hinaus ── */
const RUFART = {
	weiss: ["✓", T("Whitelist: sehr bekannt oder von dir freigegeben")],
	unbekannt: ["?", T("Unbekannt: auf keiner Liste")],
	auffaellig: ["!", T("Auffällig: oft missbraucht oder auf einer Warnliste")],
	boese: ["✖", T("Bösartig: steht auf einer Sperrliste")],
	lokal: ["·", T("Lokal: geht nicht ins Internet")],
	pruefen: ["…", T("Wird gerade geprüft (die Listen laden noch)")],
};
const RUFHILFE = T("Ruf: ✓ Whitelist · ? auf keiner Liste · ! auffällig · ✖ auf einer Sperrliste. Ein Klick darauf setzt den Namen auf deine Whitelist oder Sperrliste.");
const istip = x => /^\d{1,3}(\.\d{1,3}){3}$/.test(x) || /^[0-9a-f]{0,4}(:[0-9a-f]{0,4}){2,7}$/i.test(x);
const flagge = cc => /^[A-Z]{2}$/.test(cc || "") ? String.fromCodePoint(...[...cc].map(z => 0x1F1A5 + z.charCodeAt(0))) : "";
const laendernamen = {};
function land(cc) { const o = ort(); try { return (laendernamen[o] ||= new Intl.DisplayNames([o], { type: "region" })).of(cc) || cc; } catch { return cc; } }
/* Flagge mit Kuerzel (lang: mit dem Namen des Landes), der ganze Name beim Zeigen darauf. Windows hat keine Flaggen-Emojis: die
 * Schrift "Flaggen" (term.css) bringt sie mit */
const landzelle = (cc, lang) => cc ? Object.assign(make("span", "flagge", make("b", "", flagge(cc)), " " + (lang ? land(cc) : cc)), { title: `${land(cc)} (${cc})` }) : "";
const bytezahl = n => !n ? "0 B" : n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(n < 10240 ? 1 : 0) + " kB" : (n / 1048576).toFixed(1) + " MB";
/* Der Ruf einer Zeile aus dem ihrer Namen und Adressen: das Schlechteste zaehlt, sonst reicht ein bekannter Name */
function rufaus(rf, ...keys) {
	keys = [...new Set(keys.filter(Boolean).map(k => String(k).toLowerCase()))];
	const l = keys.map(k => [k, rf?.[k]]).filter(([, i]) => i);
	/* Eine lokale Adresse (Rundruf, das Netz der VM) geht nicht ins Internet, welcher Name auch dabeisteht */
	const r = !l.length ? "pruefen" : l.some(([, i]) => i.r === "lokal") ? "lokal" : ["boese", "auffaellig", "weiss", "pruefen", "unbekannt"].find(r => l.some(([, i]) => i.r === r)) || "unbekannt";
	const ip = l.find(([, i]) => i.asn)?.[1] || {};
	return { r, cc: ip.cc || "", asn: ip.asn || 0, org: ip.org || "", art: l.map(([, i]) => i.art).find(Boolean) || "",
		/* warum: nur, was das Urteil traegt (bei einem bekannten Namen nicht noch "Adresse auf keiner Liste") */
		warum: (l.some(([, i]) => i.r === r) ? l.filter(([, i]) => i.r === r) : l).flatMap(([k, i]) => (i.warum || []).map(w => l.length > 1 ? `${k}: ${w}` : w)),
		name: keys.find(k => !istip(k)) || keys[0] || "" };
}
/* Das Zeichen in der Spalte Ruf: beim Zeigen darauf warum, ein Klick setzt den Namen auf die eigene Whitelist oder Sperrliste.
 * danach: wenn sich eine der Listen geaendert hat; zurueck: wohin "Zurück" im Blatt der Listen fuehrt */
function rufzelle(x, danach, zurueck) {
	const [zeichen, text] = RUFART[x.r] || RUFART.pruefen;
	const b = make("button", "ruf r-" + x.r, zeichen);
	b.title = [text, ...x.warum, x.asn ? `AS${x.asn} ${x.org}` : ""].filter(Boolean).join("\n");
	b.ariaLabel = text;
	b.onclick = e => {
		e.stopPropagation();
		const z = x.r === "lokal" ? "" : x.name;
		popmenu(z || text, [[text, null],
			...(z ? [[T`✓ „${z}“ auf meine Whitelist`, () => rufsetzen("weiss", z, danach)], [T`✖ „${z}“ auf meine Sperrliste`, () => rufsetzen("schwarz", z, danach)]] : []),
			[T("Whitelist und Sperrlisten …"), () => rufblatt(zurueck)]], e);
	};
	return b;
}
async function rufsetzen(liste, eintrag, danach) {
	const r = await turbo.rufaendern({ was: "dazu", liste, eintrag });
	if (r.fehler) return note(r.fehler);
	note(liste === "weiss" ? T`„${eintrag}“ steht jetzt auf deiner Whitelist.` : T`„${eintrag}“ steht jetzt auf deiner Sperrliste.`);
	danach?.();
}
/* Wer welche Verbindung hatte und nach welchem Namen fragte (Sysmon): n [{ziel, port, pid, bild, eigen}], q [{frage, antwort, pid, bild, eigen}].
 * Was vom Programm kam, geht vor */
function wervon(n, q) {
	const wer = { n: new Map(), q: new Map() };
	const name = x => String(x || "").split("\\").pop().toLowerCase();
	/* Was vom Programm kam, geht vor; fehlt ihm die PID (aus Process Monitor), kommt sie vom selben Programm bei Sysmon */
	const setz = (m, k, p) => {
		const a = m.get(k);
		if (!a) return void m.set(k, p);
		const pid = name(a.bild) === name(p.bild) ? a.pid || p.pid : "";
		if (p.eigen && !a.eigen) m.set(k, { ...p, pid: p.pid || pid });
		else if (a.eigen && !a.pid && pid) a.pid = pid;
	};
	for (const v of n) {
		if (!v.ziel) continue;
		const p = { pid: v.pid, bild: v.bild, eigen: !!v.eigen };
		setz(wer.n, v.ziel + ":" + v.port, p);
		setz(wer.n, v.ziel + ":", p);
	}
	for (const d of q) {
		const k = String(d.frage || "").toLowerCase();
		if (k) setz(wer.q, k, { pid: d.pid, bild: d.bild, eigen: !!d.eigen, antworten: String(d.antwort || "").split(";").map(a => a.trim().replace(/^::ffff:/, "")).filter(istip) });
	}
	return wer;
}
/* Die Zeilen der Netz-Tabellen aus dem Mitschnitt (netz), dem Ruf (rf) und Sysmon (wer). t0: Start in Sekunden (fuer "ms") */
function netzbild(netz, rf, wer, t0) {
	const ms = t => t == null || !t0 ? "" : Math.max(0, Math.round((t - t0) * 1000)) + " ms";
	const teil = z => { const s = String(z || ""), i = s.lastIndexOf(":"); return [s.slice(0, i), +s.slice(i + 1)]; };
	const ipname = new Map(), sni = new Map();
	for (const d of netz?.dns || []) for (const a of d.antworten || []) if (istip(a) && !ipname.has(a)) ipname.set(a, d.name);
	for (const [name, p] of wer.q) for (const a of p.antworten) if (!ipname.has(a)) ipname.set(a, name);
	for (const w of netz?.web || []) if (w.host && !istip(w.host)) sni.set(w.ziel, w.host);
	const proz = (ip, port) => wer.n.get(ip + ":" + port) || wer.n.get(ip + ":") || null;
	const web = (netz?.web || []).map(w => {
		const [ip, port] = teil(w.ziel), [methode, pfad] = String(w.anfrage || "").split(" ");
		/* offen: Anfrage und Antwort sind zu sehen (HTTP immer, HTTPS, wenn der Router es mitlas) */
		const offen = w.art === "HTTP" || !!methode, name = w.host || ip;
		return { zeit: w.zeit, t: ms(w.zeit), art: w.art, offen, methode: offen ? methode : "", status: offen ? w.antwort || "" : "", host: w.host, ip, port,
			url: offen ? `${w.art === "HTTP" ? "http" : "https"}://${name}${pfad || ""}` : w.art === "HTTPS" ? `https://${name}/` : `${w.art.toLowerCase()}://${name}:${port}`, p: proz(ip, port), ruf: rufaus(rf, w.host, ip), typ: w.typ, laenge: w.laenge,
			zert: w.zert || "", roh: w };
	});
	const verb = (netz?.verbindungen || []).map(v => {
		const domain = sni.get(v.ziel + ":" + v.port) || ipname.get(v.ziel) || "", ruf = rufaus(rf, domain, v.ziel);
		return { zeit: v.zeit, t: ms(v.zeit), protokoll: v.protokoll, ip: v.ziel, port: v.port, domain, p: proz(v.ziel, v.port), ruf, raus: v.raus, rein: v.rein, lokal: ruf.r === "lokal" };
	});
	const dns = (netz?.dns || []).map(d => ({ zeit: d.zeit, t: ms(d.zeit), name: d.name, antworten: d.antworten || [], p: wer.q.get(d.name) || null, ruf: rufaus(rf, d.name),
		lokal: /\.(local|arpa|lan|home|internal)$|^[^.]+$/i.test(d.name) }));
	/* Gefahren: was auf einer Sperrliste steht oder auffaellt, je Name einmal, mit allen Stellen */
	const gef = new Map();
	const merk = (x, name, wo, zeit, p) => {
		if (!["boese", "auffaellig"].includes(x.r) || !name) return;
		const g = gef.get(name) || gef.set(name, { name, zeit, ruf: x, wo: new Set(), p }).get(name);
		g.wo.add(wo);
		g.zeit = Math.min(g.zeit, zeit);
		g.p ||= p;
		if (x.r === "boese") g.ruf = x;
	};
	for (const d of dns) merk(d.ruf, d.name, "DNS", d.zeit, d.p);
	for (const w of web) merk(w.ruf, w.host || w.ip, w.art, w.zeit, w.p);
	for (const v of verb) merk(v.ruf, v.domain || v.ip, v.protokoll, v.zeit, v.p);
	const gefahren = [...gef.values()].map(g => ({ ...g, t: ms(g.zeit), wo: [...g.wo].join(", ") })).sort((a, x) => (x.ruf.r === "boese") - (a.ruf.r === "boese") || a.zeit - x.zeit);
	return { web, verb, dns, gefahren };
}
/* Was im Hilfsprogramm nachzuschlagen ist */
const netzschluessel = (nb, wer) => [...new Set([...nb.web.flatMap(w => [w.host, w.ip]), ...nb.verb.flatMap(v => [v.ip, v.domain]), ...nb.dns.flatMap(d => [d.name, ...d.antworten]),
	...wer.q.keys()].filter(k => k && String(k).length < 256).map(k => String(k).toLowerCase()))];
/* Die vier Tabellen (Webseiten, Verbindungen, DNS, Gefahren). lang: Laender mit Namen; lokal: auch Rundrufe und das Netz der VM;
 * danach: wenn sich die eigene Whitelist oder Sperrliste geaendert hat */
function netztabellen(nb, { lang = false, lokal = false, danach, zurueck } = {}) {
	const rz = x => rufzelle(x, danach, zurueck);
	const tab = (spalten, zeilen, leer) => {
		if (!zeilen.length) return make("p", "nichts", leer);
		const t = make("table", "bericht netz");
		t.append(make("tr", "", ...spalten.map(([k, tip, cls]) => Object.assign(make("th", cls || "", k), tip ? { title: tip } : {}))));
		for (const z of zeilen) t.append(make("tr", z.cls || "", ...z.map((x, i) => make("td", spalten[i]?.[2] || "", x instanceof Node ? x : x == null ? "" : String(x)))));
		return t;
	};
	const pz = p => [p?.pid ?? "", String(p?.bild || "").split("\\").pop()];
	const mit = (z, p) => Object.assign(z, { cls: p?.eigen ? "eigen" : "" });
	const zahl = n => Object.assign(make("span", "", bytezahl(n)), { title: T`${n || 0} Bytes` });
	const SP = { zeit: [T("Zeit"), T("Millisekunden seit dem Start des Programms")], ruf: [T("Ruf"), RUFHILFE, "rufsp"], pid: ["PID", T("Nummer des Prozesses in Windows"), "pid"],
		proz: [T("Prozess"), T("Wer es war. Rosa mit ★: das Programm oder einer seiner Prozesse, grau: Windows selbst"), "proz"],
		land: [T("Land"), T("Wo die Adresse steht (nach iptoasn.com)"), "land"] };
	const web = tab([SP.zeit, [T("Art"), T("HTTP: unverschlüsselt, Anfrage und Antwort sind zu sehen. HTTPS: verschlüsselt, zu sehen ist nur der Name der Seite, außer der Lauf liest HTTPS mit.")],
		[T("Anfrage"), T("Methode und Antwort des Servers: 2xx geklappt, 3xx weitergeleitet, 4xx und 5xx Fehler")], SP.ruf, SP.pid, SP.proz, SP.land, ["URL", "", "url"],
		[T("Inhalt"), T("Was der Server schickt: Art und Größe. Ein Klick zeigt Anfrage und Antwort (bei HTTPS nur, wenn der Lauf es mitliest).")]],
		nb.web.map(w => mit([w.t, w.art, w.offen ? make("span", "status " + (/^[23]/.test(w.status) ? "ok" : w.status ? "fehler" : "warte"), `${w.methode} ${w.status || T("wartet …")}`)
			: make("span", "status tls", w.roh.gelesen ? T("Daten") : T("verschlüsselt")), rz(w.ruf), ...pz(w.p), landzelle(w.ruf.cc, lang), w.url, inhaltzelle(w)], w.p)), T("Noch keine Anfrage."));
	const vz = nb.verb.filter(v => lokal || !v.lokal);
	const verb = tab([SP.zeit, [T("Protokoll"), T("TCP: eine Verbindung hin und zurück. UDP: einzelne Pakete (DNS, Zeit, Video, Spiele)")], SP.ruf, SP.pid, SP.proz, SP.land,
		[T("Adresse"), T("Die IP-Adresse des Servers")], ["Port", T("443 HTTPS, 80 HTTP, 53 DNS, 123 Zeit; andere sind ungewöhnlicher")], ["Domain", T("Der Name dazu (aus DNS oder dem TLS-Hallo)")],
		[T("Netzbetreiber"), T("Wem das Netz gehört: AS-Nummer und Name")], [T("Gesendet"), T("Bytes von der VM zum Server (nur Nutzdaten, ohne Kopfzeilen)"), "zahl"],
		[T("Empfangen"), T("Bytes vom Server zur VM (nur Nutzdaten, ohne Kopfzeilen)"), "zahl"]],
		vz.map(v => mit([v.t, make("span", "proto", v.protokoll), rz(v.ruf), ...pz(v.p), landzelle(v.ruf.cc, lang), v.ip, v.port, v.domain,
			v.ruf.asn ? `AS${v.ruf.asn} ${v.ruf.org}` : "", zahl(v.raus), zahl(v.rein)], v.p)), T("Noch keine Verbindung ins Internet."));
	const dz = nb.dns.filter(d => lokal || !d.lokal);
	const dns = tab([SP.zeit, [T("Antwort"), T("Ob der DNS-Server Adressen geliefert hat")], SP.ruf, ["Domain", T("Der Name, nach dem gefragt wurde")],
		[T("Adressen"), T("Was zurückkam (Adressen, Weiterleitungen)")], SP.pid, SP.proz],
		dz.map(d => mit([d.t, make("span", "status " + (d.antworten.length ? "ok" : "warte"), d.antworten.length ? T("beantwortet") : T("ohne Antwort")), rz(d.ruf), d.name,
			make("span", "adressen", ...d.antworten.slice(0, 12).map(a => make("span", "", a))), ...pz(d.p)], d.p)), T("Noch keine DNS-Frage."));
	const gefahren = tab([SP.zeit, SP.ruf, [T("Name oder Adresse")], [T("Wo"), T("Wo es auftauchte: DNS, HTTP, HTTPS, TCP, UDP")], SP.pid, SP.proz, [T("Warum"), T("Welche Liste es führt, oder warum es auffällt")]],
		nb.gefahren.map(g => mit([g.t, rz(g.ruf), g.name, g.wo, ...pz(g.p), g.ruf.warum.join(" · ")], g.p)), T("Nichts auf einer Sperrliste, nichts Auffälliges."));
	return { web, verb, dns, gefahren, n: { web: nb.web.length, verb: vz.length, dns: dz.length, gefahren: nb.gefahren.length, versteckt: nb.verb.length - vz.length + nb.dns.length - dz.length } };
}
/* Spalte Inhalt: Art und Groesse der Antwort; las der Router mit, oeffnet ein Klick Anfrage und Antwort. Dazu, ob das Zertifikat des
 * Servers nicht stimmt */
const ZERT = { selbst: T("selbst ausgestellt"), name: T("für einen anderen Namen"), abgelaufen: T("abgelaufen"), unbekannt: T("von keiner bekannten Stelle") };
function inhaltzelle(w) {
	const text = w.typ ? w.typ + (w.laenge != null ? " · " + bytezahl(w.laenge) : "") : w.roh.gesendet ? T`${bytezahl(w.roh.gesendet)} gesendet` : "", schlecht = ZERT[w.zert];
	return make("span", "", w.roh.gelesen && (w.offen || w.roh.rumpf) ? Object.assign(button(text || T("Ansehen"), e => { e.stopPropagation(); webblatt(w); }, "leise inhalt"), { title: T("Anfrage und Antwort ansehen") }) : text,
		...(schlecht ? [Object.assign(make("span", "zert", T("Zertifikat!")), { title: T("Das Zertifikat des Servers stimmt nicht: ") + schlecht })] : []));
}
/* Eine mitgelesene Anfrage im Ganzen, in einem Fenster ueber allem (die Tabelle darunter zeichnet sich alle anderthalb Sekunden neu) */
function webblatt(w) {
	const r = w.roh, d = make("dialog", "webblatt"), teil = (titel, text) => text ? [make("h4", "", titel), make("pre", "", text)] : [];
	d.append(make("div", "nakopf", make("b", "", `${w.methode || w.art} ${w.status}`), make("span", "luft"), Object.assign(button("×", () => d.close(), "leise"), { title: T("Schließen") })), make("p", "", w.url),
		make("small", "", [`${w.ip}:${w.port}`, r.proto, w.typ, w.laenge != null && bytezahl(w.laenge), ZERT[w.zert] && T("Zertifikat ") + ZERT[w.zert], r.falsch && T("die Antwort war vorgetäuscht")].filter(Boolean).join(" · ")),
		...teil(T("Kopf der Anfrage"), r.kopf), ...teil(T`Gesendet (${bytezahl(r.gesendet || 0)})`, r.rumpf), ...teil(T("Antwort"), r.inhalt),
		...(r.kopf || !r.gelesen ? [] : [make("small", "", T("Während es läuft, steht hier nur der Anfang. Der Bericht hat danach alles."))]));
	d.onclose = () => d.remove();
	d.onclick = e => { if (e.target === d) d.close(); };
	document.getElementById("wm").append(d);
	d.showModal();
}
/* Wie der Lauf ins Netz ging (Hilfsprogramm: weg {modus, land, lesen, name}, ausgang {ip, land}), in Worten */
function wegtext(g, aus, rf) {
	if (!g?.modus) return "";
	/* bei Tor mit gewaehltem Land steht es schon da (Listen ordnen manche Ausgaenge dem Land ihres Betreibers zu) */
	const cc = g.land ? "" : /^[A-Z]{2}$/.test(aus?.land || "") && aus.land !== "XX" ? aus.land : rf?.[aus?.ip]?.cc || "";
	return [{ aus: T("ohne Internet"), direkt: T("direkt, mit deiner Adresse"), tor: T("über Tor") + (g.land ? ` (${land(g.land.toUpperCase())})` : ""), proxy: T`über den Proxy „${g.name || ""}“`, vpn: T`über das VPN „${g.name || ""}“`,
		falsch: T("vorgetäuscht, nichts ging hinaus") }[g.modus], g.lesen && T("HTTPS mitgelesen"), aus?.ip && g.modus !== "falsch" && T`draußen zu sehen als ${aus.ip}${cc ? ", " + land(cc) : ""}`].filter(Boolean).join(" · ");
}
/* Whitelist und Sperrlisten: die eigenen Eintraege zum Bearbeiten, die Listen aus dem Netz mit Stand, die eingebauten heiklen Namen.
 * zurueck: wohin "Zurück" fuehrt */
async function rufblatt(zurueck) {
	const r = await turbo.rufliste();
	if (r.fehler) return note(r.fehler);
	zurueck ||= () => show(null);
	const feld = l => Object.assign(make("textarea", ""), { value: (l || []).join("\n"), spellcheck: false, rows: 8,
		placeholder: T("Je Zeile ein Eintrag: example.com (mit allen Unternamen), 1.2.3.4, 1.2.3.0/24 oder AS13335. Nach # steht ein Kommentar.") });
	const weiss = feld(r.eigene?.weiss), schwarz = feld(r.eigene?.schwarz);
	const msg = make("p", "msg", "");
	msg.setAttribute("role", "status");
	const alter = t => { if (!t) return T("noch nie"); const h = (Date.now() / 1000 - t) / 3600; return h < 1 ? T`vor ${Math.max(1, Math.round(h * 60))} min` : h < 48 ? T`vor ${Math.round(h)} h` : T`vor ${Math.round(h / 24)} Tagen`; };
	const ART = { 3: T("Sperrliste"), 2: T("Warnliste"), 0: T("Auskunft") };
	const quellen = make("div", "");
	const zeichne = x => quellen.replaceChildren(make("table", "bericht",
		make("tr", "", ...[T("Liste"), T("Wozu"), T("Gilt als"), T("Einträge"), T("Stand")].map(k => make("th", "", k))),
		...x.quellen.map(q => make("tr", "", make("td", "", Object.assign(make("a", "", q.name), { href: q.seite, target: "_blank", rel: "noopener noreferrer" })), make("td", "", q.wozu),
			make("td", "", q.k === "tranco" ? T`Whitelist (Top ${(x.top || 0).toLocaleString(ort())})` : ART[q.stufe]), make("td", "", q.eintraege != null ? q.eintraege.toLocaleString(ort()) : "–"),
			make("td", q.fehler ? "fehler" : "", alter(q.zeit) + (q.fehler ? " · " + T("Fehler: ") + q.fehler : "")))),
	), make("p", "", make("small", "", x.stand?.laedt ? T`Lädt gerade: ${x.stand.jetzt || T("liest die Listen ein")} …` : x.stand?.bereit ? T("Die Listen sind eingelesen.")
		: T("Eingelesen werden die Listen, sobald eine Analyse sie braucht (danach 20 Minuten lang, dann gibt das Hilfsprogramm den Speicher wieder frei)."))));
	zeichne(r);
	const warten = async () => { for (let i = 0; i < 200; i++) { await new Promise(z => setTimeout(z, 3000)); const x = await turbo.rufliste(); if (x.fehler || !quellen.isConnected) return; zeichne(x); if (!x.stand?.laedt) return; } };
	const heikel = make("details", "", make("summary", "", T("Bekannt, aber oft missbraucht (zählt als auffällig, auch wenn sehr bekannt)")),
		...(r.heikel || []).map(h => make("p", "", make("b", "", h.text), make("br"), make("small", "", h.namen.join(" · ")))));
	const speichern = async () => {
		const x = await turbo.rufaendern({ was: "eigen", weiss: weiss.value.split("\n"), schwarz: schwarz.value.split("\n") });
		if (x.fehler) return void (msg.textContent = x.fehler);
		weiss.value = x.eigene.weiss.join("\n");
		schwarz.value = x.eigene.schwarz.join("\n");
		msg.textContent = x.falsch?.length ? T("Gespeichert. Nicht verstanden und weggelassen: ") + x.falsch.join(", ") : T("Gespeichert. Gilt sofort, auch für alte Berichte.");
	};
	sheet(T("WHITELIST UND SPERRLISTEN"), T("Wie die Spalte „Rep“ bei any.run: Zu jedem Namen und jeder Adresse steht, ob sie sehr bekannt ist (✓), auffällt (!) oder auf einer Sperrliste steht (✖). Das Hilfsprogramm lädt die Listen ganz herunter und schlägt auf deinem PC nach: keine Adresse aus einer Analyse geht dafür hinaus."),
		make("div", "vmdaten rufblatt",
			make("h4", "", T("Meine Whitelist")), make("small", "", T("Was hier steht, gilt als vertrauenswürdig (✓), auch wenn eine Liste es sperrt.")), weiss,
			make("h4", "", T("Meine Sperrliste")), make("small", "", T("Was hier steht, gilt als bösartig (✖).")), schwarz,
			msg,
			make("h4", "", T("Listen aus dem Netz (frei, ohne Konto)")), quellen, heikel,
			make("p", "", make("small", "", T("Flaggen: Twemoji, CC-BY 4.0 (twitter/twemoji), als Schrift von country-flag-emoji-polyfill (MIT).")))),
		button(T("Speichern"), speichern), button(T("Listen jetzt neu holen"), async () => { const x = await turbo.rufaendern({ was: "neu" }); if (x.fehler) return note(x.fehler); zeichne(x); warten(); }, "leise"),
		button(T("Zurück"), zurueck, "leise"));
	if (r.stand?.laedt) warten();
}
/* Was ein Lauf zeigt, wie die Markierungen bei any.run: je Fund eine Stufe (3 boesartig, 2 verdaechtig, 1 Hinweis), ein Satz, die
 * Technik nach MITRE ATT&CK und ein Beleg. Nur aus dem, was aufgezeichnet wurde: ein Virenscanner ist das nicht. */
const HEIKEL = ["VirtualAllocEx", "WriteProcessMemory", "CreateRemoteThread", "NtUnmapViewOfSection", "ZwUnmapViewOfSection", "SetWindowsHookExA", "SetWindowsHookExW",
	"GetAsyncKeyState", "IsDebuggerPresent", "CheckRemoteDebuggerPresent", "URLDownloadToFileA", "URLDownloadToFileW", "CryptEncrypt", "AdjustTokenPrivileges", "QueueUserAPC", "SetThreadContext"];
function verhalten(b) {
	const out = [], text = x => String(x || ""), da = new Set();
	/* wer: der Prozess, an dem der Fund haengt (Kennung g, in alten Berichten sein Pfad; mehrere als Liste), fuer den Baum (fundeje) */
	let wer = "";
	const fund = (stufe, was, mitre, beleg) => { const k = was + "|" + beleg; if (!da.has(k)) { da.add(k); out.push({ stufe, was, mitre, beleg: text(beleg).slice(0, 400), von: [wer].flat().filter(Boolean) }); } };
	const prozesse = (b.prozesse || []).filter(p => p.vomprogramm), funde = b.funde || [], zahl = b.aufrufzahlen || {}, probe = text(b.probe?.pfad).toLowerCase();
	/* Bei einem Link ist der Browser selbst die Probe: dass er seine Daten liest (Cookies, Anmeldungen; beim ersten Start auch die eines
	 * anderen Browsers, zum Uebernehmen), Erweiterungen auspackt (Temp\scoped_dir…\CRX_INSTALL) und seine Verknuepfungen anlegt, ist
	 * normal. Das gilt nur fuer echte Browser an ihrem Ort: ein Programm, das sich nur so nennt oder woanders liegt, faellt weiter auf */
	const link = !!b.probe?.link;
	const echt = bild => link && /^[a-z]:\\program files( \(x86\))?\\(microsoft\\(edge|edgewebview|edgecore|edgeupdate)|google\\chrome|bravesoftware|mozilla firefox|vivaldi)\\|\\appdata\\local\\(programs\\opera|yandex\\yandexbrowser|vivaldi|bravesoftware|google\\chrome)\\/i.test(text(bild));
	const browsername = new Map();               /* Name -> sind alle Prozesse dieses Namens im Baum echte Browser? */
	for (const p of prozesse) { const n = text(p.bild).split("\\").pop().toLowerCase(); browsername.set(n, browsername.get(n) !== false && echt(p.bild)); }
	const vombrowser = name => link && browsername.get(text(name).split("\\").pop().toLowerCase()) === true;
	const browserintern = (pfad, bild) => echt(bild) && /\\(Temp\\scoped_dir\d+_\d+|Internet Explorer\\Quick Launch|User Data)\\/i.test(pfad);
	for (const r of b.registry || []) {
		const k = text(r.schluessel), w = k + (r.wert ? " = " + r.wert : "");
		wer = r.g || r.prozess;
		/* nur ein Eintrag darin: den Schluessel selbst oeffnen viele zum Nachsehen. Ein echter Browser (Link) traegt sich selbst ein, um nach
		 * dem Neustart weiterzumachen */
		if (/\\(Run|RunOnce|RunServices|RunOnceEx)\\./i.test(k)) fund(echt(r.prozess) ? 1 : 2, T("Trägt sich in den Autostart ein"), "T1547.001", w);
		else if (/\\Winlogon\\(Shell|Userinit)/i.test(k)) fund(3, T("Ändert, was Windows bei der Anmeldung startet (Winlogon)"), "T1547.004", w);
		else if (/Image File Execution Options/i.test(k)) fund(3, T("Hängt sich an andere Programme (Image File Execution Options)"), "T1546.012", w);
		else if (/\\Services\\[^\\]+\\(ImagePath|Start)$/i.test(k)) fund(2, T("Legt einen Dienst an oder ändert ihn"), "T1543.003", w);
		else if (/Windows Defender/i.test(k)) fund(3, T("Schaltet Windows Defender ab oder ändert ihn"), "T1562.001", w);
		else if (/\\Internet Settings\\(ProxyServer|ProxyEnable|AutoConfigURL)/i.test(k)) fund(2, T("Ändert den Proxy des Browsers"), "T1090", w);
		else if (/\\Policies\\System\\(EnableLUA|ConsentPromptBehaviorAdmin)/i.test(k)) fund(3, T("Schaltet die Benutzerkontensteuerung (UAC) ab"), "T1548.002", w);
	}
	for (const d of b.dateien || []) {
		const p = text(d.pfad);
		wer = d.g || d.prozess;
		if (/\\Start Menu\\Programs\\Startup\\/i.test(p)) fund(2, T("Legt etwas in den Autostart-Ordner"), "T1547.001", p);
		else if (/\\drivers\\etc\\hosts$/i.test(p)) fund(3, T("Ändert die hosts-Datei (leitet Namen um)"), "T1565.001", p);
		else if (browserintern(p, d.prozess)) { /* der Browser bei sich selbst (Link-Analyse): Erweiterungen, Profil, Verknuepfungen */ }
		else if (/angelegt|Programm abgelegt/.test(d.art) && /\.(exe|dll|scr|sys|com|pif)$/i.test(p)) fund(2, T("Legt ein Programm ab"), "T1105", p);
		else if (/\\__PSScriptPolicyTest_[^\\]*$/i.test(p)) { /* legt jede PowerShell beim Start an, um ihre eigenen Regeln zu pruefen */ }
		else if (d.art === "angelegt" && /\.(ps1|bat|cmd|vbs|vbe|js|jse|wsf|hta|lnk)$/i.test(p)) fund(2, T("Legt ein Skript oder eine Verknüpfung ab"), "T1059", p);
		if (/geloescht/.test(d.art) && p.toLowerCase() === probe) fund(2, T("Löscht sich selbst"), "T1070.004", p);
	}
	wer = "";
	for (const a of b.abgelegt || []) if (a.sha256 && a.sha256 === b.probe?.sha256) fund(2, T("Kopiert sich an einen anderen Ort"), "T1036", a.pfad);
	for (const p of prozesse) {
		const k = text(p.befehl), bild = text(p.bild).split("\\").pop().toLowerCase();
		wer = p.guid || p.bild;
		if (/schtasks(\.exe)?"?\s+\/create/i.test(k)) fund(2, T("Legt eine geplante Aufgabe an"), "T1053.005", k);
		if (/vssadmin.*delete|shadowcopy.*delete|bcdedit.*(recoveryenabled|bootstatuspolicy)|wbadmin.*delete/i.test(k)) fund(3, T("Löscht Schattenkopien oder die Wiederherstellung (typisch für Erpresser)"), "T1490", k);
		if (/\s-e(nc|ncodedcommand)?\s+[A-Za-z0-9+/=]{20,}/i.test(k)) fund(2, T("Startet PowerShell mit verstecktem (kodiertem) Befehl"), "T1027", k);
		if (/\bnet1?(\.exe)?"?\s+user\s+\S+\s+\S+\s+\/add|net1?(\.exe)?"?\s+localgroup\s+administrators/i.test(k)) fund(3, T("Legt ein Benutzerkonto an oder macht es zum Administrator"), "T1136.001", k);
		if (/\bsc(\.exe)?"?\s+(create|config)\b/i.test(k)) fund(2, T("Legt einen Dienst an"), "T1543.003", k);
		if (/netsh.*firewall.*(off|disable|add|delete)/i.test(k)) fund(2, T("Ändert die Firewall"), "T1562.004", k);
		if (/Set-MpPreference|Add-MpPreference|DisableRealtimeMonitoring/i.test(k)) fund(3, T("Schaltet Windows Defender ab oder nimmt sich davon aus"), "T1562.001", k);
		if (/Invoke-WebRequest|\biwr\b|DownloadString|DownloadFile|Start-BitsTransfer|certutil.*-urlcache|bitsadmin.*\/transfer|\bcurl(\.exe)?\s+http/i.test(k)) fund(2, T("Lädt etwas aus dem Internet nach"), "T1105", k);
		if (/^(systeminfo|ipconfig|whoami|hostname|tasklist|nltest|quser|arp|route|netstat|net|net1)\.exe$/.test(bild)) fund(1, T("Erkundet das System (wer, was läuft, welches Netz)"), "T1082", k);
		if (/^(mshta|regsvr32|rundll32|msiexec|installutil|regasm|regsvcs|cmstp|wmic|certutil|bitsadmin|odbcconf)\.exe$/.test(bild)) fund(2, T("Startet ein Windows-Programm, das gern für Schadcode benutzt wird"), "T1218", k);
		else if (/^(cmd|powershell|pwsh|wscript|cscript)\.exe$/.test(bild)) fund(1, T("Startet eine Befehlszeile oder ein Skript"), "T1059", k);
	}
	wer = "";
	if (prozesse.length > 1) fund(1, T`Startet ${prozesse.length - 1} weitere Prozesse`, "", [...new Set(prozesse.slice(1).map(p => text(p.bild).split("\\").pop()))].slice(0, 8).join(", "));
	for (const e of b.eingriffe || []) {
		wer = e.g || e.von;
		if (e.art === "Thread in fremdem Prozess") fund(3, T("Schleust Code in einen anderen Prozess ein"), "T1055", text(e.von).split("\\").pop() + " → " + text(e.ziel));
		else if (/lsass\.exe$/i.test(text(e.ziel))) fund(3, T("Greift auf lsass.exe zu (dort liegen Anmeldedaten)"), "T1003.001", text(e.von));
		else if (e.art === "Prozess manipuliert") fund(3, T("Verändert einen laufenden Prozess (Hollowing)"), "T1055.012", text(e.ziel));
	}
	const gruppe = k => funde.filter(f => f.k === k), belege = l => [...new Set(l.map(f => f.pfad))].slice(0, 4).join(" · ");
	const diebstahl = gruppe("stehlen.browser").filter(f => !vombrowser(f.prozess)), namenvon = l => [...new Set(l.map(f => text(f.prozess).toLowerCase()))];
	wer = namenvon(diebstahl);
	if (diebstahl.length) fund(3, T("Liest Passwörter, Cookies oder Formulardaten von Browsern"), "T1555.003", belege(diebstahl));
	wer = namenvon(gruppe("stehlen.geld"));
	if (gruppe("stehlen.geld").length) fund(3, T("Sucht nach Krypto-Geldbörsen"), "T1005", belege(gruppe("stehlen.geld")));
	wer = namenvon(gruppe("stehlen.zugang"));
	if (gruppe("stehlen.zugang").length) fund(3, T("Sucht Zugangsdaten anderer Programme (Mail, FTP, Messenger, Windows-Tresor)"), "T1552.001", belege(gruppe("stehlen.zugang")));
	const vm = funde.filter(f => /^(vm\.|sandbox|werkzeug|hardware)/.test(f.k));
	wer = namenvon(vm);
	if (vm.some(f => f.k !== "hardware")) fund(2, T("Sucht nach Spuren einer VM, Sandbox oder Analysewerkzeugen"), "T1497.001", belege(vm.filter(f => f.k !== "hardware")));
	else if (vm.length) fund(1, T("Liest die Hersteller-Angaben des PCs (Hersteller, BIOS, Platte)"), "T1497.001", belege(vm));
	wer = "";
	if (gruppe("info.sprache").length) fund(1, T("Prüft Sprache oder Tastatur (manche Schadprogramme verschonen bestimmte Länder)"), "T1614.001", belege(gruppe("info.sprache")));
	if (gruppe("info.rechner").length) fund(1, T("Liest Rechnernamen oder die Kennung des Rechners"), "T1082", belege(gruppe("info.rechner")));
	if (gruppe("info.programme").length) fund(1, T("Liest, welche Programme installiert sind"), "T1518", belege(gruppe("info.programme")));
	if ((zahl.SetRenameInformationFile || 0) > 50) fund(3, T`Benennt sehr viele Dateien um (${zahl.SetRenameInformationFile} Mal): so verschlüsseln Erpresser`, "T1486", "");
	/* Netz: nur, was das Programm selbst verbunden hat (Sysmon), nicht der Hintergrundverkehr von Windows im Mitschnitt */
	const namen = new Set([...(b.netz?.dns || []).flatMap(d => d.antworten || []), ...(b.dns || []).flatMap(d => text(d.antwort).split(";").map(a => a.trim().replace(/^::ffff:/, "")))]);
	/* Der Ruf (Hilfsprogramm: Whitelist, Sperrlisten, heikle Namen): was das Programm ansprach, und was sonst in der VM auf einer Sperrliste steht */
	const rf = b.ruf || {}, ipname = new Map();          /* der Name zu einer Adresse: aus dem TLS-Hallo, sonst aus DNS */
	for (const w of b.netz?.web || []) if (w.host && !istip(w.host)) ipname.set(String(w.ziel).replace(/:\d+$/, ""), w.host);
	for (const d of b.netz?.dns || []) for (const a of d.antworten || []) if (istip(a) && !ipname.has(a)) ipname.set(a, d.name);
	const ruffund = (x, beleg) => {
		const art = { ip: [2, T("Fragt die eigene öffentliche IP-Adresse ab (das tun Datendiebe, um zu sehen, wo der PC steht)"), "T1016"],
			ablage: [2, T("Holt etwas von einer Datei- oder Textablage (Pastebin, Discord, GitHub …), wie Schadprogramme ihren Nachschub"), "T1105"],
			bot: [2, T("Spricht mit der Schnittstelle eines Chat-Dienstes (Telegram, Discord): so lassen sich manche Schadprogramme steuern"), "T1102"],
			tunnel: [2, T("Nutzt einen dynamischen Namen oder Tunnel (DuckDNS, ngrok …), typisch für Fernsteuerungen"), "T1568.002"] }[x.art];
		if (x.r === "boese") fund(3, T("Spricht mit einer Adresse von einer Sperrliste"), "T1071", `${beleg} · ${x.warum.join(" · ")}`);
		else if (x.r === "auffaellig" && art) fund(...art, beleg);
		else if (x.r === "auffaellig") fund(2, T("Spricht mit einer Adresse von einer Warnliste"), "T1071", `${beleg} · ${x.warum.join(" · ")}`);
	};
	for (const d of b.dns || []) if (d.frage) wer = d.g || d.prozess, ruffund(rufaus(rf, d.frage), text(d.frage));
	/* Lokal auch am Namen: Process Monitor schreibt fuer Rundrufe den Namen (mdns.mcast.net statt 224.0.0.251), dazu Namen ohne Punkt
	 * (Rechner im lokalen Netz, wpad) und .local */
	const lokalname = n => /(^|\.)mcast\.net$|\.local$|^localhost$|^[^.:]+$/i.test(text(n));
	for (const v of b.verbindungen || []) {
		if (/^(10\.0\.2\.|127\.|::1|fe80|ff0|22[4-9]\.|23\d\.|255\.)/i.test(text(v.ziel)) || lokalname(v.ziel)) continue;     /* auch Rundrufe (mDNS, SSDP): die bleiben im lokalen Netz */
		const x = rufaus(rf, v.name, ipname.get(text(v.ziel)), v.ziel);
		if (x.r === "lokal") continue;
		wer = v.g || v.prozess;
		ruffund(x, `${ipname.get(text(v.ziel)) || v.name || v.ziel}:${v.port}`);
		if (!v.name && v.ziel && !namen.has(v.ziel) && x.r !== "weiss") fund(2, T("Verbindet sich direkt mit einer Adresse, ohne Namen"), "T1071", `${v.ziel}:${v.port}`);
		if (v.port && ![53, 80, 443].includes(+v.port)) fund(2, T("Spricht über einen ungewöhnlichen Port"), "T1571", `${v.name || v.ziel}:${v.port}`);
	}
	wer = "";
	const seine = new Set([...(b.verbindungen || []).map(v => text(v.ziel)), ...(b.dns || []).map(d => text(d.frage).toLowerCase())]);
	for (const d of b.netz?.dns || []) { const x = rufaus(rf, d.name); if (x.r === "boese" && !seine.has(d.name)) fund(2, T("Im Netz der VM: Frage nach einem Namen von einer Sperrliste (nicht sicher vom Programm)"), "T1071", `${d.name} · ${x.warum.join(" · ")}`); }
	for (const v of b.netz?.verbindungen || []) { const x = rufaus(rf, v.ziel); if (x.r === "boese" && !seine.has(v.ziel)) fund(2, T("Im Netz der VM: Verbindung zu einer Adresse von einer Sperrliste (nicht sicher vom Programm)"), "T1071", `${v.ziel}:${v.port} · ${x.warum.join(" · ")}`); }
	/* Mitgelesen (oder HTTP): nur, was zu einer Verbindung des Programms gehoert */
	const meine = new Map((b.verbindungen || []).filter(v => !browserintern(text(v.prozess), v.prozess)).map(v => [`${v.ziel}:${v.port}`, v.g || v.prozess]));
	for (const w of b.netz?.web || []) {
		if (!meine.has(w.ziel) || b.probe?.link) continue;
		const wo = `${w.host || w.ziel}${String(w.anfrage || "").split(" ")[1] || ""}`;
		wer = meine.get(w.ziel);
		if (w.programm) fund(2, T("Lädt ein Programm herunter (die Antwort beginnt mit „MZ“)"), "T1105", wo);
		if (ZERT[w.zert]) fund(2, T("Spricht HTTPS mit einem Server, dessen Zertifikat nicht stimmt"), "T1573", `${w.host || w.ziel}: ${ZERT[w.zert]}`);
		if (w.gelesen && /^(POST|PUT) /.test(w.anfrage || "") && w.gesendet > 200000) fund(2, T("Schickt viele Daten hinaus"), "T1041", `${wo} · ${bytezahl(w.gesendet)}`);
	}
	for (const p of b.netz?.pins || []) if (meine.has(p.ziel)) wer = meine.get(p.ziel), fund(1, T("Lehnt ein fremdes Zertifikat ab (eingebaute Prüfung): was hier verschlüsselt lief, ist nicht zu sehen"), "", p.host || p.ziel);
	const draussen = (b.verbindungen || []).filter(v => !/^(10\.0\.2\.|127\.|::1|fe80|22[4-9]\.|23\d\.)/.test(text(v.ziel)) && !lokalname(v.ziel));
	wer = [...new Set(draussen.map(v => v.g || v.prozess))];
	if (draussen.length) fund(1, T("Verbindet sich mit dem Internet"), "T1071", [...new Set(draussen.map(v => ipname.get(text(v.ziel)) || v.name || v.ziel))].slice(0, 8).join(", "));
	const pe = b.datei?.pe;
	wer = "";
	if (pe) {
		const imp = new Set((pe.importe || []).flatMap(i => i.funktionen));
		if ((pe.abschnitte || []).some(a => /^(UPX|\.aspack|\.adata|\.themida|\.vmp|\.MPRESS|\.petite|\.nsp)/i.test(a.name))) fund(2, T("Ist gepackt (ein bekannter Packer)"), "T1027.002", pe.abschnitte.map(a => a.name).join(" "));
		else if ((pe.abschnitte || []).some(a => a.rechte.includes("x") && a.entropie > 7.2)) fund(2, T("Der ausführbare Teil ist sehr dicht (gepackt oder verschlüsselt)"), "T1027.002", pe.abschnitte.map(a => `${a.name} ${a.entropie}`).join(", "));
		const heikel = HEIKEL.filter(f => imp.has(f));
		if (heikel.length) fund(1, T("Bindet Funktionen ein, die Schadprogramme oft brauchen"), "", heikel.join(", "));
	}
	if (b.defender?.length) fund(3, T("Windows Defender hat angeschlagen"), "", b.defender.map(d => d.text).join(" · "));
	/* Gleiches zusammen: ein Installer legt Hunderte Dateien ab, das ist ein Fund, nicht Hunderte. belege: alle, fuer die Live-Ansicht */
	const zusammen = new Map(), kurz = p => p.replace(/^C:\\Users\\[^\\]+\\/i, "%USERPROFILE%\\").replace(/^HKU\\S-1-5-21-[\d-]+/i, "HKCU");
	for (const f of out) {
		const g = zusammen.get(f.stufe + f.was) || zusammen.set(f.stufe + f.was, { ...f, von: new Set(), belege: [], belegvon: [] }).get(f.stufe + f.was);
		g.belege.push(f.beleg);
		g.belegvon.push(f.von[0]);          /* wer es war, zum Beleg an derselben Stelle (Statuszeile) */
		for (const v of f.von) g.von.add(v);
	}
	for (const g of zusammen.values()) if (g.belege.length > 1) {
		g.art = g.was;
		g.was += T` (${g.belege.length} Mal)`;
		g.beleg = g.belege.slice(0, 4).map(kurz).join(" · ") + (g.belege.length > 4 ? T` · und ${g.belege.length - 4} weitere` : "");
	}
	return [...zusammen.values()].sort((a, x) => x.stufe - a.stufe);
}
/* Das Urteil aus den Funden, wie bei any.run: boesartig, verdaechtig, oder nichts Boesartiges gesehen */
function urteil(l) {
	const n = s => l.filter(f => f.stufe === s).length;
	return n(3) ? [3, T("Bösartig")] : n(2) >= 2 ? [2, T("Verdächtig")] : n(2) ? [2, T("Etwas verdächtig")] : [1, T("Nichts Bösartiges gesehen")];
}
/* Die Ereignisse von Sysmon nach Nummer (fuer "Mehr" im Bericht) */
const SYSMONART = { 1: T("Prozess gestartet"), 2: T("Dateizeit geändert"), 3: T("Netzverbindung"), 4: T("Sysmon-Dienst"), 5: T("Prozess beendet"), 6: T("Treiber geladen"),
	8: T("Thread in fremdem Prozess"), 9: T("Rohzugriff auf Platte"), 10: T("Zugriff auf Prozess"), 11: T("Datei angelegt"), 12: T("Registry: Schlüssel"), 13: T("Registry: Wert"),
	14: T("Registry: umbenannt"), 15: T("Datenstrom"), 16: T("Sysmon-Einstellung"), 17: T("Pipe angelegt"), 18: T("Pipe verbunden"), 19: "WMI", 20: "WMI", 21: "WMI",
	22: T("DNS-Frage"), 23: T("Datei gelöscht"), 25: T("Prozess manipuliert"), 26: T("Datei gelöscht"), 29: T("Programm abgelegt") };
/* Hat das Programm nach einer VM gesucht, und hat es danach aufgehoert? (ANALYSE_AGENT: funde, aktiv) */
const VMART = { "vm.virtualbox": "VirtualBox", "vm.vmware": "VMware", "vm.qemu": "QEMU/KVM", "vm.hyperv": "Hyper-V", "vm.xen": "Xen/Parallels", sandbox: "Sandbox",
	werkzeug: T("Analysewerkzeug"), hardware: T("Hersteller-Angaben") };
function vmerkennung(b) {
	const vm = (b.funde || []).filter(f => f.k in VMART), ak = b.aktiv || {};
	const gefunden = vm.filter(f => f.k !== "hardware" && /^(SUCCESS|BUFFER OVERFLOW)$/.test(f.ergebnis));
	const fazit = !vm.length ? T("Keine Suche nach einer VM gesehen.")
		: gefunden.length ? T`Das Programm hat nach Spuren einer VM gesucht und ${gefunden.length} gefunden (unten mit ✓). Es kann also wissen, dass es in einer VM läuft.`
		: vm.every(f => f.k === "hardware") ? T("Das Programm hat die Hersteller-Angaben gelesen (Hersteller, BIOS, Platte). Es bekam die eines gewöhnlichen PCs.")
		: T`Das Programm hat ${vm.length} Mal nach Spuren einer VM, Sandbox oder Analysewerkzeugen gesucht und keine gefunden: die Tarnung hielt bei diesen Prüfungen.`;
	const still = (ak.schreiben || 0) < 5 && !(b.verbindungen || []).length;
	/* consent.exe: die Frage der Benutzerkontensteuerung. Lief danach nichts vom Programm als Administrator, sagte niemand Ja */
	const gefragt = b.einstellungen?.uac === "nein" && (b.prozesse || []).some(p => /\\consent\.exe$/i.test(p.bild || "")) && !(b.prozesse || []).some(p => p.vomprogramm && p.stufe === "High");
	const danach = gefragt && still ? T("Es verlangt Administratorrechte, und auf die Nachfrage von Windows (UAC) hat niemand Ja gesagt: darum lief es nicht weiter. Klick beim nächsten Mal in der VM auf Ja, oder schalte „UAC bestätigen“ ein.")
		: vm.length && ak.ende != null && ak.letztesuche != null && ak.ende - ak.letztesuche < 10 && (ak.nachsuche || 0) < 5
		? T`Gleich nach der Suche (nach ${Math.round(ak.ende)} s) hat es sich beendet, ohne noch etwas zu tun: vermutlich hat es die VM erkannt und sich versteckt.`
		: ak.ende != null && ak.ende < 20 && still ? T`Es hat sich nach ${Math.round(ak.ende)} s beendet und kaum etwas getan. Das kann heißen: Es hat die VM erkannt (auch mit Prüfungen, die man nicht sieht, etwa Zeitmessung), ihm fehlt etwas (Argumente, Internet, eine Eingabe), oder es ist harmlos.`
		: ak.ende == null && still ? T("Es lief bis zum Schluss, tat aber kaum etwas: Vielleicht wartet es (länger laufen lassen) oder hat die VM erkannt und tut deshalb nichts.") : "";
	return { vm, gefunden, fazit, danach };
}
/* Was fuer einen Lauf anders eingestellt war als ueblich, in einer Zeile */
function einstellungstext(b) {
	const e = b.einstellungen || {}, l = !!b.probe?.link;
	return [!l && (e.rechte === "admin" ? T("mit Adminrechten") : T("ohne Adminrechte")), !l && e.rechte !== "admin" && (e.uac === "nein" ? T("UAC fragt") : T("UAC sagt von selbst Ja")), e.befehl && T`Befehlszeile: ${e.befehl}`, e.region && T`Region ${e.region}`,
		e.klick === "ja" && T("klickt sich von selbst durch"), b.verborgen && T("Quelle verborgen")].filter(Boolean).join(" · ");
}
/* Die Schluessel der mitgelesenen Verbindungen: damit zeigt Wireshark das HTTPS im Mitschnitt */
const schluesselknopf = (c, nr) => Object.assign(button(T("TLS-Schlüssel"), async () => {
	const b = await turbo.analysedatei(c.id, nr, "schluessel.log");
	b ? save(b, `schluessel-${nr}.log`) : note(T("Zu diesem Lauf gibt es keine Schlüssel."));
}, "leise"), { title: T("Für Wireshark: Einstellungen, Protokolle, TLS, „(Pre)-Master-Secret log filename“. Dann zeigt es das HTTPS im Mitschnitt im Klartext.") });
/* Die Prozesse eines Berichts fuer den Baum (prozessbaum), mit ihren Zaehlern. Berichte bis Agent 18 sagen nur, welche Datei es war,
 * nicht welcher Prozess (g): dann zaehlt es beim ersten mit dieser Datei */
function berichtprozesse(b) {
	const l = (b.prozesse || []).map(p => ({ g: p.guid || `${p.pid} ${p.zeit}`, pg: p.elternguid, pid: p.pid, bild: p.bild, befehl: p.befehl, eltern: p.elternbild, stufe: p.stufe, eigen: !!p.vomprogramm, z: p.zeit, benutzer: p.benutzer, firma: p.firma, text: p.beschreibung, version: p.version, hashes: p.hashes, dz: 0, rz: 0, nz: 0 }));
	const je = new Map(l.map(p => [p.g, p])), datei = new Map();
	for (const p of l) if (p.eigen && !datei.has(p.bild)) datei.set(p.bild, p);
	for (const e of b.beendet || []) { const p = je.get(e.g) || l.find(p => p.pid === e.pid && !p.ende && p.z <= e.zeit); if (p) p.ende = e.zeit; }
	for (const [k, x] of [["dz", b.dateien], ["rz", b.registry], ["nz", b.verbindungen], ["nz", b.dns]]) for (const e of x || []) { const p = je.get(e.g) || datei.get(e.prozess); if (p) p[k]++; }
	return l;
}
/* Der Bericht: Uebersicht mit Urteil, Verhalten, VM-Erkennung, Datei, Prozesse als Baum, Dateien, Registry, Netz, Aufrufe, Bilder */
async function bericht(x, b) {
	const c = x.c || x;   /* die VM (c) oder ihr Lauf (m): der Lauf ist nach der Analyse weg */
	if (!b) {
		const r = await turbo.analyse(c.id);
		b = r.bericht;
		if (!b) return note(r.stand === "laeuft" ? T("Die Analyse läuft noch: ") + schritttext(r.schritt) : r.stand === "fehler" ? T("Die letzte Analyse ging nicht: ") + schritttext(r.schritt) : T("Noch kein Bericht: erst ein Programm analysieren."));
	}
	const tabelle = (kopf, zeilen, leer = T("nichts")) => {
		if (!zeilen.length) return make("p", "", leer);
		const t = make("table", "bericht");
		t.append(make("tr", "", ...kopf.map(k => make("th", "", k))));
		for (const z of zeilen) t.append(make("tr", "", ...z.map(x => make("td", "", x == null ? "" : String(x)))));
		return t;
	};
	const uhr = z => z ? String(z).replace(/^.*T(\d\d:\d\d:\d\d)(\.\d+)?.*$/, "$1") : "";
	const kurz = p => p == null ? "" : String(p).replace(/^C:\\Users\\[^\\]+\\/i, "%USERPROFILE%\\").replace(/^HKU\\S-1-5-21-[\d-]+/i, "HKCU");
	const dl = paare => make("dl", "", ...paare.filter(([, v]) => v != null && v !== "").flatMap(([k, v]) => [make("dt", "", k), make("dd", "", String(v))]));
	const pr = b.probe || {}, nz = b.netz || {}, alle = b.prozesse || [], eigene = alle.filter(p => p.vomprogramm), um = b.umgebung || {};
	/* Das Netz wie in der Live-Ansicht: wer es war (Sysmon: das Programm, sonst Windows), der Ruf (beim Lauf geprueft, beim Oeffnen
	 * neu gefragt: die eigene Whitelist kann sich seitdem geaendert haben) */
	const pidvon = bild => alle.find(p => p.vomprogramm && p.bild === bild)?.pid ?? "";
	const wer = wervon([...(b.verbindungen || []).map(v => ({ ziel: v.ziel, port: v.port, bild: v.prozess, pid: pidvon(v.prozess), eigen: true })), ...(b.fremdnetz || []).map(v => ({ ...v, bild: v.prozess }))],
		[...(b.dns || []).map(d => ({ ...d, bild: d.prozess, pid: pidvon(d.prozess), eigen: true })), ...(b.fremddns || []).map(d => ({ ...d, bild: d.prozess }))]);
	const t0 = Date.parse(b.start) / 1000 || 0;
	/* Gleich neu gefragt (hoechstens 1,5 s), damit auch Urteil und Verhalten die eigenen Listen von jetzt nehmen */
	const frisch = await Promise.race([turbo.ruf(netzschluessel(netzbild(nz, {}, wer, t0), wer)), new Promise(z => setTimeout(z, 1500, null))]);
	b = { ...b, ruf: { ...b.ruf } };
	for (const [k, v] of Object.entries(frisch?.ruf || {})) if (v.r !== "pruefen" || !b.ruf[k]) b.ruf[k] = v;
	let rf = b.ruf, lokal = false;
	const funde = verhalten(b), [stufe, wort] = urteil(funde), vme = vmerkennung(b), pb = prozessbaum();
	const bp = berichtprozesse(b), vonihm = (p, l) => (l || []).filter(e => e.g ? e.g === p.g : p.eigen && (e.prozess || e.von) === p.bild).map(e => ({ ...e, z: e.zeit }));
	pb.zeichne({ prozesse: bp, funde, von: Date.parse(b.start) || 0, bis: Date.parse(b.ende) || Date.now(), leer: T("Das Programm hat keinen Prozess gestartet."),
		ereignisse: p => ({ dateien: vonihm(p, b.dateien), registry: vonihm(p, b.registry), netz: vonihm(p, b.verbindungen), dns: vonihm(p, b.dns), eingriffe: vonihm(p, b.eingriffe) }) });
	const zahlen = [[T("Prozesse"), eigene.length], [T("Dateien"), (b.dateien || []).length], ["Registry", (b.registry || []).length],
		[T("Verbindungen"), (b.verbindungen || []).length], [T("DNS-Fragen"), (b.dns || []).length], [T("Aufrufe"), Object.values(b.aufrufzahlen || {}).reduce((a, x) => a + x, 0)],
		[T("Gefahren im Netz"), netzbild(nz, rf, wer, t0).gefahren.length]];
	const zeichen = { 3: "!!!", 2: "!!", 1: "i" };
	const liste = make("ul", "verhalten", ...funde.map(f => make("li", "s" + f.stufe, make("b", "", zeichen[f.stufe] + " "), f.was,
		f.mitre ? make("small", "mitre", " " + f.mitre) : "", f.beleg ? make("small", "beleg", kurz(f.beleg)) : "")));
	const pe = b.datei?.pe, bilder = make("div", "bilder");
	const netzbox = make("div", ""), lokalhaken = Object.assign(make("input", ""), { type: "checkbox" });
	const zeichnenetz = () => {
		const nb = netzbild(nz, rf, wer, t0), nt = netztabellen(nb, { lang: true, lokal, danach: neuruf, zurueck: () => bericht(c, b) });
		netzbox.replaceChildren(
			make("p", "", make("small", "", T("Mitgeschnitten wird die ganze VM, auch was Windows selbst im Hintergrund tut. Rosa mit ★: vom Programm (Sysmon). ") + RUFHILFE + " "),
				button(T("Whitelist und Sperrlisten …"), () => rufblatt(() => bericht(c, b)), "leise")),
			make("h4", "", T`Gefahren im Netz (${nt.n.gefahren})`), nt.gefahren,
			make("h4", "", T`Webseiten, HTTP und HTTPS (${nt.n.web})`), nt.web,
			make("h4", "", T`DNS-Fragen (${nt.n.dns})`), nt.dns,
			make("h4", "", T`Verbindungen ins Internet (${nt.n.verb})`), make("label", "haken", lokalhaken, " " + T`auch lokale zeigen (${nt.n.versteckt} ausgeblendet: Rundrufe, das Netz der VM)`), nt.verb,
			make("h4", "", T("Wer verbunden hat (Sysmon, nur das Programm)")), tabelle([T("Zeit"), T("Prozess"), T("Ziel"), "Port"], (b.verbindungen || []).map(v => [uhr(v.zeit), String(v.prozess || "").split("\\").pop(), v.name || v.ziel, v.port])),
			make("h4", "", T("Wer nach Namen gefragt hat (Sysmon, nur das Programm)")), tabelle([T("Zeit"), T("Prozess"), T("Name"), T("Antwort")], (b.dns || []).map(d => [uhr(d.zeit), String(d.prozess || "").split("\\").pop(), d.frage, d.antwort])),
			make("p", "", make("small", "", T`${nz.pakete || 0} Pakete mitgeschnitten. Der Mitschnitt liegt beim Hilfsprogramm unter analysen/${c.id}/${b.nr}/mitschnitt.pcap (für Wireshark).`)));
	};
	lokalhaken.onchange = () => { lokal = lokalhaken.checked; zeichnenetz(); };
	/* Beim Oeffnen und nach einer Aenderung der eigenen Listen: den Ruf neu fragen. Was noch geprueft wird, laesst den alten stehen */
	async function neuruf() {
		const x = await turbo.ruf(netzschluessel(netzbild(nz, {}, wer, t0), wer));
		if (!x.ruf) return;
		rf = { ...rf };
		for (const [k, v] of Object.entries(x.ruf)) if (v.r !== "pruefen" || !rf[k]) rf[k] = v;
		zeichnenetz();
		if (x.stand?.laedt && netzbox.isConnected) setTimeout(neuruf, 4000);
	}
	zeichnenetz();
	neuruf();
	const seiten = {
		[T("Übersicht")]: make("div", "",
			make("p", "urteil u" + stufe, make("b", "", wort), T`  ·  ${funde.filter(f => f.stufe === 3).length} bösartig, ${funde.filter(f => f.stufe === 2).length} verdächtig, ${funde.filter(f => f.stufe === 1).length} Hinweise`),
			b.abgebrochen ? make("p", "msg", b.abgebrochen + " " + T("Dieser Bericht kommt aus der Live-Ansicht: Process Monitor, Defender, Signatur und abgelegte Dateien fehlen.")) : "",
			dl([[pr.link ? "Link" : T("Datei"), pr.name], ["Browser", pr.browser], [T("Größe"), pr.link ? "" : pr.groesse + " Bytes"], ["SHA-256", pr.sha256], ["MD5", pr.md5], [T("Art"), pr.link ? T("Adresse im Browser") : b.datei?.art],
				[T("Signatur"), pr.link ? "" : pr.signiert ? `${pr.signiert} (${pr.signatur})` : pr.signatur === "NotSigned" ? T("nicht signiert") : pr.signatur],
				[T("Gestartet"), pr.gestartet ? (pr.pid ? T("ja, PID ") + pr.pid : T("ja")) : T("nein: ") + (pr.fehler || "")], [T("Lauf"), T`${b.sekunden} s, ${uhr(b.start)} bis ${uhr(b.ende)} (UTC)`],
				[T("Weg ins Netz"), wegtext(b.weg, b.weg?.ausgang, rf)], [T("Eingestellt"), einstellungstext(b)], [T("Bericht bis"), b.bis ? new Date(b.bis * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : ""]]),
			make("p", "", zahlen.map(([k, v]) => `${k}: ${v}`).join(" · ")),
			make("h4", "", T("Verhalten")), funde.length ? liste : make("p", "", T("Nichts von dem, worauf geachtet wird.")),
			make("h4", "", T("VM erkannt?")), make("p", "", vme.fazit), vme.danach ? make("p", "", make("b", "", vme.danach)) : "",
			make("p", "", make("small", "", T("Automatisch aus dem Aufgezeichneten, ohne Virenscanner: auch harmlose Programme tun manches davon, und was ein Programm nicht tut, solange es läuft, steht hier nicht.")))),
		[T("VM-Erkennung")]: make("div", "", make("p", "", vme.fazit), vme.danach ? make("p", "", make("b", "", vme.danach)) : "",
			tabelle([T("nach s"), T("Wonach"), T("Pfad"), T("Aufruf"), T("Ergebnis"), T("gefunden")], vme.vm.map(f => [f.nach, VMART[f.k], kurz(f.pfad), f.aufruf, f.ergebnis, vme.gefunden.includes(f) ? "✓" : ""]),
				T("Keine Zugriffe auf Spuren einer VM, Sandbox oder auf Analysewerkzeuge.")),
			make("h4", "", T("So sah der PC für das Programm aus")),
			dl([[T("Hersteller"), um.hersteller], [T("Rechner"), um.rechner], [T("Benutzer"), um.benutzer], [T("Bildschirm"), um.bildschirm], [T("läuft seit"), um.laufzeit != null ? Math.round(um.laufzeit / 60) + " min" : ""], ["Windows", b.windows]]),
			make("p", "", make("small", "", T("Getarnt sind: Hersteller, Brett und BIOS (SMBIOS, ACPI), Platte und Laufwerke, Netzkarte und MAC, Grafik, CPU ohne Hypervisor-Kennung, keine VM-Treiber, Rechner- und Benutzername, die Werkzeuge der Aufzeichnung (andere Namen, unsichtbarer Desktop), Laufzeit und Mausbewegung. Nicht verstecken lässt sich, was ein Programm mit CPU-Befehlen und Zeitmessung prüft, und QEMUs Chipsatz: das sieht man hier auch nicht, darum zählt, ob es danach still aufhört.")))),
		[pr.link ? "Link" : T("Datei")]: pr.link ? make("div", "", dl([["Link", pr.link], ["Browser", [pr.browser, pr.version].join(" ")], [T("Hersteller"), pr.firma]])) : make("div", "", dl([[T("Art"), b.datei?.art], [T("Entropie"), b.datei?.entropie != null ? b.datei.entropie + T(" von 8") : ""], ...(pe ? [[T("Maschine"), pe.maschine],
			[T("Erstellt"), pe.zeit ? new Date(pe.zeit * 1000).toISOString().replace("T", " ").slice(0, 19) + " UTC" : ""], [T("Oberfläche"), pe.oberflaeche + (pe.dll ? " (DLL)" : "")],
			[".NET", pe.dotnet ? T("ja") : T("nein")], [T("Signiert"), pe.signiert ? T("ja") : T("nein")], [T("Anhang"), pe.anhang ? pe.anhang + " Bytes" : ""]] : []),
			[T("Firma"), pr.firma], [T("Produkt"), pr.produkt], [T("Beschreibung"), pr.beschreibung], [T("Originalname"), pr.original], ["Version", pr.version]]),
			...(pe ? [make("h4", "", T("Abschnitte")), tabelle(["Name", T("Größe"), T("roh"), T("Rechte"), T("Entropie")], pe.abschnitte.map(a => [a.name, a.groesse, a.roh, a.rechte, a.entropie])),
				make("h4", "", T("Eingebundene Funktionen (Importe)")), tabelle(["DLL", T("Funktionen")], pe.importe.map(i => [i.dll, i.funktionen.map(f => HEIKEL.includes(f) ? "⚠" + f : f).join(", ")]))] : [])),
		[T("Prozesse")]: make("div", "", pb.el),
		[T("Dateien")]: make("div", "", tabelle([T("Zeit"), T("Was"), T("Datei"), T("Prozess")], (b.dateien || []).map(d => [uhr(d.zeit), d.art, kurz(d.pfad), String(d.prozess || "").split("\\").pop()])),
			make("h4", "", T("Abgelegt und noch da (mit SHA-256, zum Nachschlagen)")),
			tabelle([T("Datei"), T("Größe"), "SHA-256", T("Programm")], (b.abgelegt || []).map(a => [kurz(a.pfad), a.groesse, a.sha256, a.programm ? "✓" : ""]))),
		Registry: tabelle([T("Zeit"), T("Was"), T("Schlüssel"), T("Wert"), T("Prozess")], (b.registry || []).map(r => [uhr(r.zeit), r.art, kurz(r.schluessel), r.wert || r.neu || "", String(r.prozess || "").split("\\").pop()])),
		[T("Netzwerk")]: netzbox,
		[T("Aufrufe")]: make("div", "", make("p", "", Object.entries(b.aufrufzahlen || {}).sort((a, x) => x[1] - a[1]).map(([k, v]) => `${k} ${v}`).join(" · ")),
			tabelle([T("Zeit"), T("Prozess"), T("Aufruf"), T("Pfad"), T("Ergebnis"), T("Mehr")], (b.aufrufe || []).map(a => [String(a.zeit || "").slice(0, 12), a.prozess, a.aufruf, kurz(a.pfad), a.ergebnis, String(a.mehr || "").slice(0, 160)]),
				T("Keine aufgezeichnet.")),
			make("p", "", make("small", "", T("Jeder Aufruf ans System (Process Monitor) der Prozesse des Programms, die ersten 3000.")))),
		[T("Bilder")]: bilder,
		[T("Mehr")]: make("div", "", make("h4", "", T("Eingriffe in andere Prozesse")), tabelle([T("Zeit"), T("Was"), T("von"), T("in"), T("Rechte")], (b.eingriffe || []).map(e => [uhr(e.zeit), e.art, String(e.von || "").split("\\").pop(), e.ziel, e.rechte || e.startfunktion || ""])),
			make("h4", "", T("Von selbst geklickt")), tabelle([T("Zeit"), T("Knopf"), T("Fenster"), T("Prozess")], (b.klicks || []).map(k => [uhr(k.zeit), k.knopf, k.fenster, k.prozess]), b.einstellungen?.klick === "ja" ? T("Kein Fenster, in dem etwas zu klicken war.") : T("Für diesen Lauf ausgeschaltet.")),
			make("h4", "", T("Wonach es sonst gesucht hat")), tabelle([T("nach s"), T("Was"), T("Pfad"), T("Ergebnis")], (b.funde || []).filter(f => !(f.k in VMART)).map(f => [f.nach, f.k, kurz(f.pfad), f.ergebnis])),
			make("h4", "", "Windows Defender"), tabelle([T("Zeit"), T("Meldung")], (b.defender || []).map(d => [uhr(d.zeit), d.text]), T("Keine Meldung.")),
			make("h4", "", T("Was Sysmon aufgezeichnet hat (ganze VM, nach Ereignis)")),
			tabelle(["ID", T("Ereignis"), T("Anzahl")], Object.entries(b.ereignisarten || {}).map(([k, n]) => [k, SYSMONART[k] || "", n])),
			make("h4", "", T("Ausgestattet mit")), make("p", "", (b.ausstattung || []).join(" · ") || T("(noch nichts gemeldet)")),
			make("h4", "", "Named Pipes"), tabelle([T("Zeit"), "Pipe", T("Prozess")], (b.pipes || []).map(x => [uhr(x.zeit), x.pipe, String(x.prozess || "").split("\\").pop()])),
			make("h4", "", "WMI"), tabelle([T("Zeit"), T("Was"), "Name", T("Befehl")], (b.wmi || []).map(x => [uhr(x.zeit), x.art, x.name, x.befehl || x.ziel])),
			make("p", "", button(T("Bericht speichern (JSON)"), () => save(new Blob([JSON.stringify(b, null, 1)], { type: "application/json" }), `bericht-${pr.name || "probe"}-${b.nr}.json`), "leise"))),
	};
	const leiste = make("nav", "bereiche");    /* wie in den anderen Blaettern: senkrecht links (als Zeile nahm sie im Raster die ganze Breite) */
	const box = make("div", "seiten bericht", ...Object.values(seiten));
	const zeige = k => { for (const [n, e] of Object.entries(seiten)) e.hidden = n !== k; for (const x of leiste.children) x.classList.toggle("an", x.textContent === k); };
	leiste.append(...Object.keys(seiten).map(k => button(k, () => zeige(k), "leise")));
	zeige(T("Übersicht"));
	sheet(T("BERICHT"), T`${pr.name || ""} in „${c.name}“`, make("div", "vmdaten vbox", leiste, box), button(T("Nochmal analysieren"), () => analysieren(c, pr.link || analysevorher.get(c.id))), button(T("Als HTML speichern"), () => berichtspeichern(c, b), "leise"),
		button(T("Mitschnitt (pcap)"), () => mitschnitt(c, b.nr), "leise"), ...(b.weg?.lesen ? [schluesselknopf(c, b.nr)] : []), button(T("Alle Berichte"), () => berichte(c), "leise"), button(T("Zurück"), () => show(on.has(c.id) ? c.id : null), "leise"));
	for (let n = 0; n < (b.bilder || 0); n++) {           /* die Bildschirmfotos kommen nach und nach */
		const u = await turbo.analysebild(c.id, b.nr, n);
		if (u) bilder.append(Object.assign(make("img", ""), { src: u, alt: T`Bildschirm ${n + 1}`, title: T`Bild ${n + 1}`, loading: "lazy" }));
	}
}
/* Was von frueheren Laeufen geblieben ist (die VMs selbst sind geloescht): je Lauf der Bericht, als HTML und der Mitschnitt */
async function berichte(c) {
	const r = await turbo.analysen(c.id);
	if (r.fehler) return note(r.fehler);
	const l = r.berichte || [];
	const datum = z => { const d = new Date(z); return isNaN(d) ? "" : d.toLocaleString([], { dateStyle: "short", timeStyle: "short" }); };
	const dauer = s => s >= 3600 ? `${Math.floor(s / 3600)} h ${Math.round(s % 3600 / 60)} min` : s >= 120 ? `${Math.round(s / 60)} min` : `${s || 0} s`;
	const alt = async nr => { const x = await turbo.analysedatei(c.id, nr, "bericht.json"); try { return x && JSON.parse(await x.text()); } catch { return null; } };
	const oeffnen = async (nr, wie) => { const b = await alt(nr); if (!b) return note(T("Der Bericht ließ sich nicht laden.")); wie === "html" ? berichtspeichern(c, b) : bericht(c, b); };
	const loesch = (x, e) => popmenu(T`Bericht vom ${datum(x.start)}`, [[T("Mit Bildern und Mitschnitt löschen, das lässt sich nicht zurückholen"), null], [T("Ja, löschen"), async () => { const r = await turbo.berichtweg({ id: c.id, nr: x.nr }); r.fehler ? note(r.fehler) : berichte(c); }]], e);
	const t = make("table", "bericht laeufe", make("tr", "", ...[T("Wann"), T("Datei oder Link"), T("Dauer"), T("Weg ins Netz"), "", ""].map(k => make("th", "", k))),
		...l.map(x => make("tr", "", make("td", "", datum(x.start)), make("td", "", x.name || T("(Quelle verborgen)")), make("td", "", dauer(x.sekunden)),
			make("td", "", x.weg?.modus && x.weg.modus !== "direkt" || x.weg?.lesen ? wegtext(x.weg) : ""),
			make("td", "", [x.abgebrochen ? T("abgebrochen") : x.gestartet === false && !x.link ? T("startete nicht") : "", x.bis ? T`wird am ${datum(x.bis * 1000)} gelöscht` : ""].filter(Boolean).join(" · ")),
			make("td", "", button(T("Öffnen"), () => oeffnen(x.nr), "leise"), " ", button("HTML", () => oeffnen(x.nr, "html"), "leise"),
				...(x.pcap ? [" ", button("pcap", () => mitschnitt(c, x.nr), "leise")] : []), ...(x.schluessel ? [" ", schluesselknopf(c, x.nr)] : []), " ", button(T("Löschen"), e => loesch(x, e), "leise")))));
	sheet(T("BERICHTE"), T`Was von den Läufen in „${c.name}“ geblieben ist. Die VMs selbst sind gelöscht, der Bericht, die Bilder und der Mitschnitt bleiben.`,
		make("div", "vmdaten ganz", l.length ? t : make("p", "", T("Noch keiner: erst eine Datei analysieren."))),
		button(T("Neue Analyse"), () => analysieren(c)), button(T("Zurück"), () => show(on.has(c.id) ? c.id : null), "leise"));
}
/* Der Mitschnitt eines Laufs (pcap, fuer Wireshark) */
async function mitschnitt(c, nr) {
	const b = await turbo.analysedatei(c.id, nr, "mitschnitt.pcap");
	if (!b) return note(T("Zu diesem Lauf gibt es keinen Mitschnitt."));
	save(b, `mitschnitt-${c.name.replace(/[^\w.-]+/g, "_")}-${nr}.pcap`);
}
/* Der Bericht als eine HTML-Datei, die fuer sich steht (ohne diese Seite, ohne Netz): Urteil, Verhalten, VM-Erkennung, Datei,
 * Prozesse, Dateien, Registry, Netz mit Ruf und Land, Aufrufe, Defender, Sysmon und Bilder aus dem Lauf (hoechstens 24, eingebettet) */
async function berichtspeichern(c, b) {
	note(T("Baue den Bericht als HTML …"));
	const esc = x => String(x ?? "").replace(/[&<>"]/g, z => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[z]);
	const kurz = p => p == null ? "" : String(p).replace(/^C:\\Users\\[^\\]+\\/i, "%USERPROFILE%\\").replace(/^HKU\\S-1-5-21-[\d-]+/i, "HKCU");
	const uhr = z => z ? String(z).replace(/^.*T(\d\d:\d\d:\d\d)(\.\d+)?.*$/, "$1") : "";
	const name = p => String(p || "").split("\\").pop();
	const tab = (kopf, zeilen, leer = T("nichts")) => zeilen.length ? `<table><tr>${kopf.map(k => `<th>${esc(k)}</th>`).join("")}</tr>${zeilen.map(z =>
		`<tr${z.cls ? ` class="${z.cls}"` : ""}>${z.map(x => `<td>${esc(x)}</td>`).join("")}</tr>`).join("")}</table>` : `<p class="nichts">${esc(leer)}</p>`;
	const dl = paare => `<dl>${paare.filter(([, v]) => v != null && v !== "").map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>`;
	const pr = b.probe || {}, alle = b.prozesse || [], eigene = alle.filter(p => p.vomprogramm), funde = verhalten(b), [stufe, wort] = urteil(funde), vme = vmerkennung(b);
	const nie = pr.gestartet === false && !pr.link;
	/* das Netz wie im Bericht auf der Seite: wer es war (Sysmon) und der Ruf */
	const pidvon = bild => alle.find(p => p.vomprogramm && p.bild === bild)?.pid ?? "";
	const wer = wervon([...(b.verbindungen || []).map(v => ({ ziel: v.ziel, port: v.port, bild: v.prozess, pid: pidvon(v.prozess), eigen: true })), ...(b.fremdnetz || []).map(v => ({ ...v, bild: v.prozess }))],
		[...(b.dns || []).map(d => ({ ...d, bild: d.prozess, pid: pidvon(d.prozess), eigen: true })), ...(b.fremddns || []).map(d => ({ ...d, bild: d.prozess }))]);
	const nb = netzbild(b.netz || {}, b.ruf || {}, wer, Date.parse(b.start) / 1000 || 0);
	const ruf = x => `${(RUFART[x.r] || RUFART.pruefen)[0]} ${x.cc || ""}`;
	const mit = (z, p) => Object.assign(z, { cls: p?.eigen ? "eigen" : "" });
	/* der Baum der Prozesse, wie auf der Seite, zum Zuklappen auch ohne Skript (details) */
	const bp = berichtprozesse(b), sb = stammbaum(bp), je = fundeje(funde), t0 = Date.parse(b.start) || 0, nach = z => Math.max(0, Math.round((Date.parse(z) - t0) / 100) / 10);
	const ast = p => {
		const l = je(p), k = sb.kinder(p), marke = herkunft(p);
		const karte = `<span class="pid">${esc(p.pid)}</span>${marke ? ` <span class="marke">${marke}</span>` : ""} <b>${esc(exe(p.bild))}</b>${eigenedatei(p) ? ' <span class="pe">PE</span>' : ""} <span class="arg">${esc(argumente(p))}</span>
<small>${esc([T`ab ${nach(p.z)} s`, p.ende ? T`bis ${nach(p.ende)} s` : T("lief bis zum Schluss"), p.stufe, `${T("Dateien")} ${p.dz}`, `Registry ${p.rz}`, `${T("Netz")} ${p.nz}`].filter(Boolean).join(" · "))}${l.length ? "<br>" + esc(l.map(f => f.was).join(" · ")) : ""}</small>`;
		const cls = `proz r${Math.max(0, ...l.map(f => f.stufe))}`;
		return k.length ? `<details open><summary class="${cls}">${karte}</summary><div class="kinder">${k.map(ast).join("")}</div></details>` : `<div class="${cls}">${karte}</div>`;
	};
	const wurzeln = bp.filter(sb.wurzel);
	/* Bilder: hoechstens 24, gleichmaessig ueber den Lauf, eingebettet */
	const bilder = [], schritt = Math.max(1, Math.ceil((b.bilder || 0) / 24));
	for (let n = 0; n < (b.bilder || 0); n += schritt) {
		const u = await turbo.analysebild(c.id, b.nr, n);
		if (!u) continue;
		/* als JPEG, hoechstens 1024 Punkte breit: die PNG-Fotos haetten je rund 3 MB */
		const d = await new Promise(ok => { const im = new Image(); im.onload = () => { const k = Math.min(1, 1024 / im.naturalWidth), cv = document.createElement("canvas");
			cv.width = Math.round(im.naturalWidth * k); cv.height = Math.round(im.naturalHeight * k); cv.getContext("2d").drawImage(im, 0, 0, cv.width, cv.height); ok(cv.toDataURL("image/jpeg", 0.75)); };
			im.onerror = () => ok(""); im.src = u; });
		URL.revokeObjectURL(u);
		if (d) bilder.push(`<figure><img src="${d}" alt=""><figcaption>${esc(T`Bild ${n + 1}`)}</figcaption></figure>`);
	}
	const stile = `body{margin:0;padding:24px 32px;background:#050a05;color:#3f3;font:14px/1.45 "Cascadia Mono",Consolas,Menlo,monospace}
h1{margin:0 0 4px;color:#0ff;font-size:22px}h2{margin:30px 0 8px;padding-bottom:4px;color:#0ff;font-size:16px;border-bottom:1px solid #1f5f1f}
.urteil{padding:8px 12px;font-weight:bold;color:#000;background:#3f3}.u2{background:#ff9d00}.u3{background:#ff3355;color:#fff}.u0{background:#999}
.hinweis{padding:6px 10px;color:#ff0;border:1px solid #885}
table{width:100%;margin:6px 0;border-collapse:collapse;font-size:12px}th,td{padding:3px 6px;text-align:left;vertical-align:top;border:1px solid #1f3f1f;word-break:break-all}
th{color:#9f9;background:#0b1d0b}tr.eigen td{color:#ff6ad5}td:nth-child(2){white-space:pre-wrap}
dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 16px}dt{color:#9f9}dd{margin:0;word-break:break-all}
ul{list-style:none;padding:0}li{margin:3px 0;padding:3px 8px;border-left:4px solid #0ff;background:#0b130b}li.s2{border-color:#ff9d00}li.s3{border-color:#ff3355}
li small{display:block;color:#9a9}.nichts{color:#8a8}figure{display:inline-block;margin:6px;width:min(480px,45%)}img{width:100%;border:1px solid #1f5f1f}figcaption{color:#8a8;font-size:11px}
summary{cursor:pointer;word-break:break-all}pre{margin:2px 0 8px;padding:6px;white-space:pre-wrap;word-break:break-all;background:#0b130b;border:1px solid #1f3f1f}
.proz{margin:4px 0 4px 18px;padding:4px 8px;border-left:4px solid #2f6f2f;background:#0b130b;word-break:break-all}.proz.r2{border-color:#ff9d00}.proz.r3{border-color:#ff3355}.proz small{display:block;color:#8a8}
summary.proz{margin-left:0;cursor:pointer}.kinder{margin-left:22px;padding-left:6px;border-left:1px solid #1f5f1f}.pid{padding:0 6px;color:#9f9;background:#000}.pe{padding:0 5px;font-size:11px;color:#0ff;border:1px solid #0ff}.marke{padding:0 5px;font-size:11px;color:#000;background:#0ff}.arg{color:#8a8}
footer{margin-top:40px;color:#8a8;font-size:11px}`;
	/* was mitgelesen wurde, zum Aufklappen (hoechstens 200, damit die Datei klein bleibt) */
	const offene = nb.web.filter(w => w.roh.gelesen && (w.roh.kopf || w.roh.rumpf || w.roh.inhalt)).slice(0, 200);
	const mitgelesen = offene.length ? `<h2>${esc(T("Mitgelesene Anfragen"))}</h2>` + offene.map(w => `<details><summary>${esc(`${w.t} ${w.methode || w.art} ${w.status} ${w.url}`)}</summary>${[[T("Kopf der Anfrage"), w.roh.kopf],
		[T("Gesendet"), w.roh.rumpf], [T("Antwort"), w.roh.inhalt]].filter(x => x[1]).map(([k, t]) => `<b>${esc(k)}</b><pre>${esc(t)}</pre>`).join("")}</details>`).join("") : "";
	const klicks = b.klicks?.length ? `<h2>${esc(T("Von selbst geklickt"))}</h2>` + tab([T("Zeit"), T("Knopf"), T("Fenster"), T("Prozess")], b.klicks.map(k => [uhr(k.zeit), k.knopf, k.fenster, k.prozess])) : "";
	const html = `<!DOCTYPE html><html lang="${document.documentElement.lang || "de"}"><head><meta charset="utf-8"><title>${esc(T("Bericht") + ": " + (pr.name || ""))}</title><style>${stile}</style></head><body>
<h1>${esc(pr.name || "")}</h1>
<p class="urteil u${nie && stufe < 2 ? 0 : stufe}">${esc(nie && stufe < 2 ? T("Startete nicht") : wort)} · ${esc(T`${funde.filter(f => f.stufe === 3).length} bösartig, ${funde.filter(f => f.stufe === 2).length} verdächtig, ${funde.filter(f => f.stufe === 1).length} Hinweise`)}</p>
${b.abgebrochen ? `<p class="hinweis">${esc(b.abgebrochen + " " + T("Dieser Bericht kommt aus der Live-Ansicht: Process Monitor, Defender, Signatur und abgelegte Dateien fehlen."))}</p>` : ""}
${dl([[pr.link ? "Link" : T("Datei"), pr.name], ["SHA-256", pr.sha256], ["MD5", pr.md5], [T("Größe"), pr.link ? "" : pr.groesse + " Bytes"], [T("Art"), pr.link ? T("Adresse im Browser") : b.datei?.art],
	[T("Signatur"), pr.link ? "" : pr.signiert ? `${pr.signiert} (${pr.signatur})` : pr.signatur], [T("Gestartet"), pr.gestartet ? (pr.pid ? T("ja, PID ") + pr.pid : T("ja")) : T("nein: ") + (pr.fehler || "")],
	[T("Lauf"), T`${b.sekunden} s, ${uhr(b.start)} bis ${uhr(b.ende)} (UTC)`], [T("Weg ins Netz"), wegtext(b.verborgen || !b.weg ? b.weg : { ...b.weg, name: "" }, null, b.ruf)], [T("Eingestellt"), einstellungstext(b)], ["Windows", b.windows], [T("Rechner"), [b.umgebung?.hersteller, b.umgebung?.bildschirm].filter(Boolean).join(" · ")]])}
<h2>${esc(T("Verhalten"))}</h2>${funde.length ? `<ul>${funde.map(f => `<li class="s${f.stufe}">${esc({ 3: "!!!", 2: "!!", 1: "i" }[f.stufe] + " " + f.was + (f.mitre ? " · " + f.mitre : ""))}${f.beleg ? `<small>${esc(kurz(f.beleg))}</small>` : ""}</li>`).join("")}</ul>` : `<p class="nichts">${esc(T("Nichts von dem, worauf geachtet wird."))}</p>`}
<h2>${esc(T("VM erkannt?"))}</h2><p>${esc(vme.fazit)}</p>${vme.danach ? `<p><b>${esc(vme.danach)}</b></p>` : ""}
${klicks}<h2>${esc(T("Prozesse"))}</h2>${wurzeln.filter(p => p.eigen).map(ast).join("") || `<p class="nichts">${esc(T("Das Programm hat keinen Prozess gestartet."))}</p>`}
<h2>${esc(T("Andere neue Prozesse in der Zeit (Windows selbst, oder über Dienste gestartet)"))}</h2>${wurzeln.filter(p => !p.eigen).map(ast).join("") || `<p class="nichts">${esc(T("Keine."))}</p>`}
<h2>${esc(T("Dateien"))}</h2>${tab([T("Zeit"), T("Was"), T("Datei"), T("Prozess")], (b.dateien || []).map(d => [uhr(d.zeit), d.art, kurz(d.pfad), name(d.prozess)]))}
<h2>${esc(T("Abgelegt und noch da (mit SHA-256, zum Nachschlagen)"))}</h2>${tab([T("Datei"), T("Größe"), "SHA-256", T("Programm")], (b.abgelegt || []).map(x => [kurz(x.pfad), x.groesse, x.sha256, x.programm ? "✓" : ""]))}
<h2>Registry</h2>${tab([T("Zeit"), T("Was"), T("Schlüssel"), T("Wert"), T("Prozess")], (b.registry || []).map(r => [uhr(r.zeit), r.art, kurz(r.schluessel), r.wert || r.neu || "", name(r.prozess)]))}
<h2>${esc(T("Gefahren im Netz"))}</h2>${tab([T("Zeit"), T("Ruf"), T("Name oder Adresse"), T("Wo"), "PID", T("Prozess"), T("Warum")], nb.gefahren.map(g => mit([g.t, ruf(g.ruf), g.name, g.wo, g.p?.pid ?? "", name(g.p?.bild), g.ruf.warum.join(" · ")], g.p)), T("Nichts auf einer Sperrliste, nichts Auffälliges."))}
<h2>${esc(T("Webseiten, HTTP und HTTPS"))}</h2>${tab([T("Zeit"), T("Art"), T("Anfrage"), T("Ruf"), "PID", T("Prozess"), "URL", T("Inhalt")], nb.web.map(w => mit([w.t, w.art, w.offen ? `${w.methode} ${w.status}` : w.roh.gelesen ? T("Daten") : T("verschlüsselt"), ruf(w.ruf), w.p?.pid ?? "", name(w.p?.bild), w.url, w.typ ? w.typ + (w.laenge != null ? " · " + bytezahl(w.laenge) : "") : ""], w.p)))}
${mitgelesen}<h2>${esc(T("DNS-Fragen"))}</h2>${tab([T("Zeit"), T("Ruf"), "Domain", T("Adressen"), "PID", T("Prozess")], nb.dns.filter(d => !d.lokal).map(d => mit([d.t, ruf(d.ruf), d.name, d.antworten.slice(0, 12).join(" "), d.p?.pid ?? "", name(d.p?.bild)], d.p)))}
<h2>${esc(T("Verbindungen ins Internet"))}</h2>${tab([T("Zeit"), T("Protokoll"), T("Ruf"), "PID", T("Prozess"), T("Adresse"), "Port", "Domain", T("Netzbetreiber"), T("Gesendet"), T("Empfangen")], nb.verb.filter(v => !v.lokal).map(v => mit([v.t, v.protokoll, ruf(v.ruf), v.p?.pid ?? "", name(v.p?.bild), v.ip, v.port, v.domain, v.ruf.asn ? `AS${v.ruf.asn} ${v.ruf.org}` : "", bytezahl(v.raus), bytezahl(v.rein)], v.p)))}
<h2>${esc(T("Aufrufe"))}</h2><p>${esc(Object.entries(b.aufrufzahlen || {}).sort((a, x) => x[1] - a[1]).map(([k, v]) => `${k} ${v}`).join(" · ") || T("Keine aufgezeichnet."))}</p>
${tab([T("Zeit"), T("Prozess"), T("Aufruf"), T("Pfad"), T("Ergebnis")], (b.aufrufe || []).slice(0, 1000).map(x => [String(x.zeit || "").slice(0, 12), x.prozess, x.aufruf, kurz(x.pfad), x.ergebnis]), T("Keine aufgezeichnet."))}
<h2>Windows Defender</h2>${tab([T("Zeit"), T("Meldung")], (b.defender || []).map(d => [uhr(d.zeit), d.text]), T("Keine Meldung."))}
<h2>${esc(T("Was Sysmon aufgezeichnet hat (ganze VM, nach Ereignis)"))}</h2>${tab(["ID", T("Ereignis"), T("Anzahl")], Object.entries(b.ereignisarten || {}).map(([k, n]) => [k, SYSMONART[k] || "", n]))}
<h2>${esc(T("Bilder"))}</h2>${bilder.join("") || `<p class="nichts">${esc(T("Keine."))}</p>`}
<footer>${esc(T`Windows-Analyse · Lauf ${b.nr || ""} · erstellt ${new Date().toLocaleString()}. Automatisch aus dem Aufgezeichneten, ohne Virenscanner: auch harmlose Programme tun manches davon.`)}</footer>
</body></html>`;
	save(new Blob([html], { type: "text/html" }), `bericht-${String(pr.name || "probe").replace(/[^\w.-]+/g, "_").slice(0, 60)}-${b.nr || "lauf"}.html`);
}
/* Logo der VM: von selbst das ihres Systems (bilder.js), hier laesst es sich aendern */
const NAMEN = { glappa: "Glappa", ubuntu: "Ubuntu", debian: "Debian", arch: "Arch", alpine: "Alpine", tux: "Linux (Tux)", windows: "Windows", dos: "DOS",
	haiku: "Haiku", bsd: "BSD", cd: "CD", floppy: T("Diskette"), bombe: T("Bombe"), mint: "Linux Mint", fedora: "Fedora", huegel: T("Grüner Hügel") };
function logowahl(c) {
	const s = Object.assign(document.createElement("select"), { ariaLabel: "Logo" }), jetzt = c.logo || ({ alpine: "alpine", linux64: "alpine", eigenes: "cd" })[c.os] || systems[c.os].logo || "glappa";
	for (const n of LOGOS.filter(n => NAMEN[n])) s.append(Object.assign(document.createElement("option"), { value: n, textContent: wort(NAMEN[n]), selected: n === jetzt }));
	const bild = make("span", "", logo(c));
	s.onchange = () => bild.replaceChildren(logo({ logo: s.value }));
	return [s, bild];
}
async function edit(c) {
	const m = on.get(c.id);
	if (m) c = m.c;                           /* sonst schreibt das Ausschalten den alten Stand zurueck */
	if (fern(c)) return editfern(c);
	if (lv(c)) return editlibvirt(c);
	if (turbine(c)) return editfast(c);
	if (kern(c)) return editkern(c);
	const [bildwahl, bildchen] = c.bild ? [null, null] : logowahl(c);
	const sys = systems[c.os], q = !!sys.engine, own = c.os === "eigenes", fluechtig = !!c.fluechtig;
	const wahl = (werte, jetzt, text, label) => {
		const s = Object.assign(document.createElement("select"), { ariaLabel: label });
		for (const v of werte) s.append(Object.assign(document.createElement("option"), { value: v, textContent: text(v), selected: v === jetzt }));
		return s;
	};
	const klein = t => make("small", "", t);
	const name = Object.assign(make("input", ""), { value: c.name, maxLength: 30, ariaLabel: T("Name der VM") });
	const mem = wahl(ramwahl(c.os), ram(c), mb, T("Arbeitsspeicher"));
	const cpus = q && wahl([1, 2, 3, 4].filter(n => n <= maxkerne(c.os)), kerne(c), n => n + (n > 1 ? T(" Kerne") : T(" Kern")), T("Prozessorkerne"));
	const anteil = !q && wahl([100, 75, 50, 25], c.anteil || 100, p => p + " %", T("Rechenzeit"));
	if (anteil) anteil.onchange = () => { c.anteil = +anteil.value; keep(c); };   /* gilt sofort */
	const nachher = m ? klein(T(" gilt ab dem nächsten Einschalten")) : "";
	const [platz, dauerhaft] = await Promise.all([navigator.storage?.estimate?.().catch(() => null), navigator.storage?.persisted?.().catch(() => false)]);
	if (c.mb === undefined && !m && !fluechtig) await size(c);
	const mac = q ? MAC : m?.emu?.network_adapter?.vm_mac?.some(Boolean) ? [...m.emu.network_adapter.vm_mac].map(b => b.toString(16).padStart(2, "0")).join(":") : "";
	const [lanip, ...ports] = (m?.lanline || "").split(" ").filter(Boolean);
	const kb = tastatur();
	const teil = (titel, ...zeilen) => [make("h4", "", titel), make("dl", "", ...zeilen.filter(Boolean).flatMap(([k, ...v]) => [make("dt", "", k), make("dd", "", ...v)]))];
	const box = make("div", "vmdaten",
		...teil(T("Allgemein"),
			["Name", name],
			bildwahl && ["Logo", bildwahl, " ", bildchen],
			["System", sys.name],
			["Emulator", q ? T("QEMU 8.2 für x86_64 als WebAssembly, im eigenen Rahmen") : T("v86 für x86 (32 Bit) als WebAssembly")],
			[T("Zustand"), m ? T`an, seit ${dauer(Math.floor((Date.now() - m.seit) / 1000))}` : c.eis ? T("eingefroren") : T("aus")],
			[T("Kennung"), c.id || T("(die allererste VM)")]),
		...teil("Hardware",
			[T("Arbeitsspeicher"), mem, m?.ui?.ram?.textContent && !q ? klein(T(" belegt: ") + m.ui.ram.textContent.replace(/^RAM /, "")) : "", nachher],
			q ? [T("Prozessoren"), cpus, klein(T` von ${navigator.hardwareConcurrency || "?"} Threads dieses PCs`), nachher]
				: [T("Prozessor"), T("1 Kern (v86 rechnet mit einem)"), make("br"), T("Rechenzeit "), anteil, klein(T(" gilt sofort. Weniger lässt anderen VMs und der Seite mehr übrig."))],
			[T("Festplatte"), T`${mb(c.disk)}, belegt ${fluechtig ? "–" : mb(c.mb || 0)}`, klein(own ? T(" (dein Abbild)") : q ? " (ext4, vda)" : T(" (deine Dateien, sdb; das System liegt gemeinsam auf sda)"))],
			[T("Verschlüsselung"), fluechtig ? T("keine, sie liegt nur im Arbeitsspeicher") : c.key ? (c.offen ? T("Passwort gesetzt, verschlüsselt wird beim nächsten Start") : T("mit Passwort (AES-GCM)")) : T("keine")],
			[T("Bildschirm"), q ? T("keiner, nur die Konsole (ttyS0)") : m && m.home != null ? T`Desktop ${m.home + 1} (Alt+${m.home + 1}), 16 MB Grafikspeicher` : T("geht auf dem Desktop auf, auf dem du sie einschaltest")],
			own ? [T("CD / Diskette"), T("über das Menü ⋮ einlegen und auswerfen")] : !q && [T("Austausch-Ordner"), T("/mnt/austausch in der VM (Dateien ins Fenster ziehen)")],
			[T("Tastatur"), kb, klein(belegung ? T(" (sagt der Browser)") : gelernt ? T(" (erkannt an deinen Tasten)") : T(" (geschätzt aus Sprache und Zeitzone, tipp einmal Y oder Z)"))]),
		...teil(T("Netzwerk"),
			[T("Karte"), q ? "virtio-net (QEMU)" : own ? "NE2000" : "virtio-net"],
			[T("Anschluss"), m ? (m.lan ? T("voll: TCP überallhin, über vmnetz.py auf diesem PC") : T("nur HTTP über den Browser")) : T("beim Einschalten: voll, wenn vmnetz.py läuft, sonst nur HTTP")],
			[T("IP-Adresse"), own ? T("per DHCP, meist 192.168.86.100") : "192.168.86.100/24"],
			[T("Router und DNS"), "192.168.86.1", klein(T(" (die Webseite spielt ihn)"))],
			mac && [T("MAC-Adresse"), mac],
			lanip && [T("Im lokalen Netz"), lanip, ...(ports.length ? [klein(T(" Ports: ") + ports.map(p => p.replace(":", " → ")).join(", "))] : [])]),
		...teil(T("Speicherort"),
			[T("Wo"), fluechtig ? T("nirgends, nur im Arbeitsspeicher dieses Tabs") : T("nur im Browser auf diesem Gerät")],
			!fluechtig && [T("Datenbank"), T`IndexedDB „glappa-vm${c.id && "-" + c.id}“ von ${location.origin}`],
			!fluechtig && [T("Ordner"), make("code", "", ordner()), klein(T(" (üblicher Ort, <Profil> ist dein Browser-Profil)"))],
			!q && !own && [T("System-Abbild"), T("Cache „glappa-vm“, alle Glappa-VMs teilen es")],
			platz && [T("Browser insgesamt"), T`${mb(Math.round(platz.usage / 1048576))} von ${mb(Math.round(platz.quota / 1048576))} belegt`, klein(dauerhaft ? T(" (dauerhaft)") : T(" (der Browser darf es bei Platzmangel löschen)"))]));
	const speichern = () => {
		if (!setname(c, name.value)) return name.focus();
		if (bildwahl) { c.logo = bildwahl.value; keep(c); draw(); }
		c.mem = +mem.value;
		if (cpus) c.cpus = +cpus.value;
		keep(c);
		if (m) note(T`Arbeitsspeicher${cpus ? T(" und Kerne gelten") : T(" gilt")} ab dem nächsten Einschalten von „${c.name}“.`);
		show(m ? c.id : null);
	};
	name.onkeydown = e => { if (e.key === "Enter") speichern(); };
	sheet(T("BEARBEITEN"), T`„${c.name}“: was in ihr steckt und wo sie liegt.`, box,
		button(T("Speichern"), speichern), button(T("Zurück"), () => show(m ? c.id : null), "leise"));
}

/* Bearbeiten fuer Alpine Linux, aufgebaut wie bei den schnellen VMs (editfast): links die Bereiche, rechts was darin steckt. Hier steht
 * nur, was in ihr wirklich etwas tut. c.hw (kern/rechner.js): { gl, ton, zram, scharf }, nur was von der Vorgabe abweicht. */
const BEREICHE_KERN = ["Allgemein", "System", "Anzeige", "Massenspeicher", "Audio", "Netzwerk", "Einfrieren", "Speicherort"];
const TASTATUREN = { de: "Deutsch", "de(nodeadkeys)": "Deutsch (ohne Tottasten)", ch: "Schweiz (Deutsch)", "ch(fr)": "Schweiz (Französisch)", us: "Englisch (USA)", "us(intl)": "Englisch (USA, international)", gb: "Englisch (UK)", "us(dvorak)": "Dvorak", "us(colemak)": "Colemak",
	fr: "Französisch", be: "Belgisch", ca: "Französisch (Kanada)", nl: "Niederländisch", it: "Italienisch", es: "Spanisch", latam: "Spanisch (Lateinamerika)", pt: "Portugiesisch", br: "Portugiesisch (Brasilien)",
	se: "Schwedisch", no: "Norwegisch", dk: "Dänisch", fi: "Finnisch", pl: "Polnisch", cz: "Tschechisch", sk: "Slowakisch", hu: "Ungarisch", ro: "Rumänisch", tr: "Türkisch", gr: "Griechisch", ru: "Russisch", ua: "Ukrainisch" };
async function editkern(c, auf = "Allgemein") {
	const m = on.get(c.id), sys = systems[c.os], bleibt = !c.fluechtig, STD = { gl: true, ton: true, zram: false, scharf: true }, hw = { ...STD, ...c.hw };
	if (c.mb === undefined && !m && bleibt) await size(c);
	const [platz, dauerhaft] = await Promise.all([navigator.storage?.estimate?.().catch(() => null), navigator.storage?.persisted?.().catch(() => false)]);
	const klein = t => make("small", "", t), nachher = m ? klein(T(" gilt ab dem nächsten Einschalten")) : c.eis ? klein(T(" gilt erst nach einem Neustart, nicht beim Auftauen")) : "", sofort = klein(T(" gilt sofort"));
	const teil = (titel, ...zeilen) => [make("h4", "", titel), make("dl", "", ...zeilen.filter(Boolean).flatMap(([k, ...v]) => [make("dt", "", k), make("dd", "", ...v)]))];
	const wahl = (werte, jetzt, label) => {
		const s = Object.assign(make("select", ""), { ariaLabel: label });
		for (const [v, t] of werte) s.append(Object.assign(make("option", "", t), { value: v, selected: String(v) === String(jetzt) }));
		return s;
	};
	const haken = (an, text, tu) => { const b = Object.assign(make("input", ""), { type: "checkbox", checked: an }); b.onchange = () => tu(b.checked); return make("label", "haken", b, " " + text); };
	const regler = (wert, min, max, schritt, text, label) => {
		const r = Object.assign(make("input", ""), { type: "range", min, max, step: schritt, value: Math.min(max, Math.max(min, wert)), ariaLabel: label }), o = make("output", "", text(+r.value));
		r.oninput = () => o.textContent = text(+r.value);
		return [r, o];
	};
	const schalter = (k, text) => haken(hw[k], text, an => hw[k] = an);

	const name = Object.assign(make("input", ""), { value: c.name, maxLength: 30, ariaLabel: T("Name der VM") });
	const notiz = Object.assign(make("textarea", "notiz"), { value: c.notiz || "", maxLength: 500, rows: 3, placeholder: T("wofür sie da ist, Passwörter nicht"), ariaLabel: T("Beschreibung") });
	const [bildwahl, bildchen] = c.bild ? [null, null] : logowahl(c);
	const [mem, memtext] = regler(ram(c), 256, RAMKERN.at(-1), 256, mb, T("Arbeitsspeicher")), viele = maxkerne(c.os);
	const [cpus, cpustext] = regler(kerne(c), 1, viele, 1, n => n + (n > 1 ? T(" Kerne") : T(" Kern")), T("Prozessorkerne"));
	const auto = tastatur(), kb = wahl([["", T`von selbst (${T(TASTATUREN[auto] || auto)})`], ...Object.entries(TASTATUREN).map(([k, t]) => [k, T(t)])], c.kb || "", T("Tastatur"));
	const gross = haken(!!grossmerk(c), T("neue Fenster gleich ganz groß öffnen"), an => m ? grossmerken(m, an) : (c.ganzgross = an, keep(c)));
	/* Die Platte waechst nur: Das Dateisystem darin zieht beim naechsten Einschalten von selbst nach (unkernel) */
	const groessen = [8, 16, 32, 64, 128].map(g => g * 1024).filter(g => g > c.disk && (!platz || g < platz.quota / 1048576));
	const neugross = wahl(groessen.map(g => [g, mb(g)]), groessen[0], T("Neue Größe der Platte"));
	const vergroessern = button(T("Vergrößern"), () => {
		if (!confirm(T`Die Platte von „${c.name}“ auf ${mb(+neugross.value)} vergrößern? Verkleinern geht danach nicht mehr.`)) return;
		c.disk = +neugross.value;
		keep(c);
		note(T`Die Platte hat jetzt ${mb(c.disk)}.`);
		editkern(c, "Massenspeicher");
	}, "leise");
	vergroessern.disabled = !!m || !!c.eis;
	const kabel = haken(!m?.netzaus, m ? T(" gilt sofort") : T(" (geht, wenn sie läuft)"), an => { m.netzaus = !an; bar(); note(an ? T("Kabel steckt wieder.") : T("Kabel gezogen: die VM ist ohne Netz.")); });
	kabel.firstChild.disabled = !m;
	const stumm = m?.ton && haken(!m.ton.stumm, T("zu hören"), an => m.ton.stumm = !an), [lanip, ...ports] = (m?.lanline || "").split(" ").filter(Boolean);
	const bereiche = {
		Allgemein: teil(T("Allgemein"),
			["Name", name],
			bildwahl && ["Logo", bildwahl, " ", bildchen],
			[T("Beschreibung"), notiz],
			["System", T`${sys.name} (aarch64), Programme kommen mit apk`],
			["Emulator", T("keiner: Der Linux-Kern ist selbst WebAssembly (unkernel), nur die ARM-Programme werden übersetzt")],
			[T("Zustand"), m ? T`an, seit ${dauer(Math.floor((Date.now() - m.seit) / 1000))}` : c.eis ? T("eingefroren") : T("aus")],
			[T("Kennung"), c.id]),
		System: teil(T("Speicher und Prozessor"),
			[T("Arbeitsspeicher"), mem, " ", memtext, nachher, make("br"), klein(T("Für Firefox am besten 2 GB. Mehr als 4 GB kann WebAssembly nicht."))],
			[T("Prozessoren"), cpus, " ", cpustext, klein(T` von ${navigator.hardwareConcurrency || "?"} Threads dieses PCs`), nachher, make("br"), klein(T("Je Kern ein eigener Thread im Browser. Einer bleibt immer für diese Seite."))],
			[T("Speicher packen"), schalter("zram", T("zusammendrücken, was gerade nicht gebraucht wird (zram)")), nachher, klein(T(" So passt mehr hinein, als sie Arbeitsspeicher hat. Kostet etwas Tempo, sobald er knapp wird."))],
			[T("Tastatur"), kb, klein(m ? T(" gilt sofort") : ""), make("br"), klein(T("Für Programme mit Fenster. In der Shell gilt immer die des Browsers."))]),
		Anzeige: teil(T("Anzeige"),
			[T("Bildschirm"), T("keiner: Jedes Programm bekommt auf dieser Seite sein eigenes Fenster (Wayland, auch X11)")],
			[T("Offene Fenster"), String(m?.welt?.zahl?.() || 0)],
			[T("3D-Beschleunigung"), schalter("gl", T("Die Grafikkarte dieses PCs zeichnet mit (OpenGL und Vulkan)")), nachher, klein(T(" Für Spiele, Videos und Firefox. Macht ein Programm damit Ärger, abschalten: Dann zeichnet der Prozessor."))],
			[T("Neue Fenster"), gross, sofort],
			devicePixelRatio !== 1 && [T("Schärfe"), schalter("scharf", T`so fein wie dein Monitor (${Math.round(devicePixelRatio * 100)} %)`), nachher, klein(T(" Ohne ist die Schrift gröber, dafür zeichnen Programme schneller."))]),
		Massenspeicher: teil(T("Massenspeicher"),
			[T("Festplatte"), bleibt ? T`${mb(c.disk)}, belegt ${mb(m?.disk?.mb || c.mb || 0)}` : T`${mb(c.disk)}, nur für diese Sitzung`, klein(bleibt ? T(" (ext4, nur was sich vom System unterscheidet)") : T(" und ist beim Ausschalten weg")),
				...(bleibt && groessen.length ? [make("br"), T("vergrößern auf "), neugross, " ", vergroessern, m || c.eis ? klein(T(" geht nur, wenn sie aus ist")) : ""] : [])],
			bleibt && [T("Verschlüsselung"), c.key ? (c.offen ? T("Passwort gesetzt, verschlüsselt wird beim nächsten Start") : T("mit Passwort (AES-GCM)")) : T("keine"),
				...(crypto.subtle ? [" ", button(c.key ? T("Passwort ändern …") : T("Mit Passwort verschlüsseln …"), () => passwd(c), "leise")] : [])],
			bleibt && [T("Sicherung"), button(T("Sichern …"), () => backup(c), "leise"), klein(T(" eine Datei mit allem darin. Zurück geht es unter Neue VM, „Sicherung laden …“"))],
			[T("Dateien vom PC"), T("ins Fenster ziehen"), klein(T(" (landen in /home/user, heraus mit: runterladen DATEI)")), ...(m && nimmt(m) ? [" ", button(T("Dateien hineingeben …"), () => waehle1(m), "leise")] : [])]),
		Audio: teil("Audio",
			[T("Ton"), schalter("ton", T("Soundkarte einbauen")), nachher],
			stumm && [T("Ausgabe"), stumm, sofort],
			!stumm && [T("Ausgabe"), T("über diese Seite")]),
		Netzwerk: teil(T("Netzwerk"),
			[T("Netzwerkkarte"), "kwnet (unkernel)"],
			[T("MAC-Adresse"), MAC],
			[T("Kabel eingesteckt"), kabel],
			[T("Anschluss"), m ? (m.lan ? T("voll: TCP überallhin, über vmnetz.py auf diesem PC") : T("nur HTTP über den Browser")) : T("beim Einschalten: voll, wenn vmnetz.py läuft, sonst nur HTTP")],
			[T("IP-Adresse"), "192.168.86.100/24"],
			[T("Router und DNS"), "192.168.86.1", klein(T(" (die Webseite spielt ihn)"))],
			lanip && [T("Im lokalen Netz"), lanip, ...(ports.length ? [klein(T(" Ports: ") + ports.map(p => p.replace(":", " → ")).join(", "))] : [])]),
		Einfrieren: teil(T("Einfrieren"), ...(!bleibt ? [["", T("Diese VM behält nichts, also lässt sie sich auch nicht einfrieren.")]] : [
			[T("Zustand"), m ? T("läuft") : c.eis ? T("eingefroren: Beim Einschalten geht es genau dort weiter") : T("nicht eingefroren, sie fährt normal hoch"), " ",
				...(m ? [button(T("❄ Einfrieren"), () => vereise(m), "leise")] : c.eis ? [button(T("Auftauen"), () => open(c), "leise"), " ", button(T("Neu starten statt auftauen"), () => auftauweg(c), "leise")] : [])],
			[T("Was bleibt"), T("alles in der Shell, auch laufende Programme, auch nach einem Neustart des PCs"), klein(T(" (Programme mit Fenster gehen dabei zu)"))],
			[T("Platz"), T("so viel, wie sie gerade an Arbeitsspeicher benutzt")]])),
		Speicherort: teil(T("Speicherort"),
			[T("Wo"), bleibt ? T("nur im Browser auf diesem Gerät") : T("nirgends, nur im Arbeitsspeicher dieses Tabs")],
			bleibt && [T("Datenbank"), T`IndexedDB „glappa-vm${c.id && "-" + c.id}“ von ${location.origin}`],
			bleibt && [T("Ordner"), make("code", "", ordner()), klein(T(" (üblicher Ort, <Profil> ist dein Browser-Profil)"))],
			platz && [T("Browser insgesamt"), T`${mb(Math.round(platz.usage / 1048576))} von ${mb(Math.round(platz.quota / 1048576))} belegt`, klein(dauerhaft ? T(" (dauerhaft)") : T(" (der Browser darf es bei Platzmangel löschen)"))]),
	};
	const seiten = Object.fromEntries(BEREICHE_KERN.map(b => [b, make("div", "bereich", ...bereiche[b])]));
	const leiste = make("nav", "bereiche", ...BEREICHE_KERN.map(b => Object.assign(button(T(b), () => zeige(b)), { ariaLabel: T(b) })));
	function zeige(b) {
		for (const [k, el] of Object.entries(seiten)) el.hidden = k !== b;
		for (const x of leiste.children) x.classList.toggle("an", x.textContent === T(b));
	}
	const speichern = () => {
		if (!setname(c, name.value)) { zeige("Allgemein"); return name.focus(); }
		const war = JSON.stringify([ram(c), kerne(c), c.hw || {}]), neu = Object.fromEntries(Object.entries(hw).filter(([k, v]) => v !== STD[k]));
		Object.assign(c, { mem: +mem.value, cpus: +cpus.value, hw: Object.keys(neu).length ? neu : undefined, notiz: notiz.value.trim() || undefined, kb: kb.value || undefined, ...(bildwahl && { logo: bildwahl.value }) });
		keep(c);
		draw();
		if (m) { tasten(m); note(war === JSON.stringify([ram(c), kerne(c), c.hw || {}]) ? T("Gespeichert.") : T`Gespeichert. Hardware gilt ab dem nächsten Einschalten von „${c.name}“.`); }
		show(m ? c.id : null);
	};
	name.onkeydown = e => { if (e.key === "Enter") speichern(); };
	zeige(auf);
	sheet(T("BEARBEITEN"), T`„${c.name}“: was in ihr steckt und wo sie liegt.`, make("div", "vmdaten vbox", leiste, make("div", "seiten", ...Object.values(seiten))),
		button(T("Speichern"), speichern), button(T("Zurück"), () => show(m ? c.id : null), "leise"));
}

/* ── Karten: Startbild, Auswahl, Passwort ── */
function fill(box, head, text, ...more) {
	box.classList.add("card");
	box.replaceChildren(make("h3", "", head), make("p", "", text), ...more);
}
const card = (m, text, ...btns) => {
	if (m.live?.laedt && !btns.length) return m.live.laedt(T("Startet"), text === T("Startet …") ? T("Die VM lädt. Gleich steuerst du sie.") : text);    /* die Live-Ansicht der Analyse steht schon da: dort */
	if (m.live?.laedt) m.live.weg();
	fill(m.el, m.c.name.toUpperCase(), text, ...btns.map(b => button(...b)));
};
/* Laden mit Balken: was geladen wird, darunter wie weit (turbo.hole: Prozent, GB, Tempo, Restzeit), anteil 0 bis 1 (null: weiss
 * man noch nicht), nach: was danach kommt */
const ladekarte = (m, was, text, anteil, nach) => fill(m.el, m.c.name.toUpperCase(), was,
	Object.assign(make("progress", "laden"), anteil == null ? {} : { max: 1, value: anteil }), make("p", "msg", text || "…"), ...(nach ? [make("p", "", make("small", "", nach))] : []));
/* Ein Blatt ist eine Karte, die zu keiner laufenden VM gehoert */
function sheet(head, text, ...more) { show(BLATT); fill(win.sheet, head, text, ...more); focus(win); }

/* Neue VM: welches System? Eine Gruppe je Ort, an dem sie rechnet: die schnellen auf dem PC (64 Bit, echte
 * Kerne), die anderen im Browser. Ohne Hilfsprogramm steht oben, was gleich geht: die im Browser. Ein Klick fuehrt zum
 * Einrichten (einrichten), nur die Wegwerf-VM startet sofort. */
function choose() {
	if (!zugestimmt()) return zustimmen(choose);
	if (!turbo.jetzt) turbo.wecken();
	/* extra: was sich aendern kann, etwa ob das Abbild schon auf dem PC liegt: [Text, Klasse] */
	const karte = (id, s, fn, extra = []) => {
		const b = button("", fn, "os");
		b.append(logo({ logo: s.logo || id }), make("span", "", make("b", "", s.name), make("small", "", s.text),
			make("span", "merkmale", ...extra.map(([t, k]) => make("i", k, t)), ...(s.merkmal || []).map(t => make("i", "", t)))));
		return b;
	};
	const gruppe = (titel, mehr, ...kinder) => make("section", "gruppe", make("header", "", make("h4", "", titel), mehr), ...kinder);
	const raster = (...k) => make("div", "raster", ...k);
	const pc = make("div", "pcplatz"), stand = make("span", "stand"), wahl = make("div", "wahl");
	const eigen = karte("eigenes", systems.eigenes, () => eigenes());
	let alt;
	const zeige = i => {
		if (!i && neustartet()) return;       /* startet gerade mit der neuen Fassung neu: die Karten bleiben, wie sie sind */
		const da = i && !i.fehlt, neu = JSON.stringify(i && [i.fehlt, i.hinweis, i.accel, i.isos, i.basen, i.libvirt]), fokus = wahl.contains(document.activeElement);
		if (neu === alt) return;              /* die zweite Antwort sagt meist dasselbe */
		alt = neu;
		if (fokus) queueMicrotask(() => wahl.querySelector("button").focus());
		if (da) imbrowser.before(aufpc); else imbrowser.after(aufpc);
		stand.className = "stand" + (!da ? " aus" : i.accel === "tcg" ? " lahm" : "");
		stand.textContent = da ? T`${i.kerne} Kerne · ${mb(i.ram)} · ${i.accel === "tcg" ? T("ohne Beschleunigung") : i.accel.toUpperCase()}` : i ? T("QEMU fehlt") : turbo.war() ? T("gerade aus") : T("noch nicht eingerichtet");
		stand.title = da ? T("Das hat dein PC. Eine neue VM bekommt die Hälfte der Kerne und ein Viertel des Speichers, ändern kannst du es beim Einrichten und später unter „Bearbeiten …“.") : "";
		if (!da) {
			browserraster.append(eigen);
			return pc.replaceChildren(fehlt(i));
		}
		const { glappa64, privat64, iso64, win64, libvirt, winanalyse, ...rest } = Object.fromEntries(Object.entries(systems).filter(([id, s]) => s.engine === "turbo" && (!s.weg || id === "libvirt")));
		const bereit = s => i.isos.some(f => f.startsWith(s.iso)) ? [T("liegt bereit"), "da"] : [T`lädt einmal ${s.laden}`, "laedt"];
		const lade = n => i.basen?.[n] ? [] : [[i.ladbar?.[n] ? T`lädt einmal ${i.ladbar[n]} MB` : T("fehlt, Hilfsprogramm erneuern"), "laedt"]];
		const erste = karte("glappa64", glappa64, () => einrichten("glappa64"), [[T("Empfohlen"), "tipp"], ...lade("glappa64")]);
		const geheim = karte("privat64", privat64, () => einrichten("privat64"), lade("privat64"));
		for (const k of [erste, geheim]) k.classList.add("gross");
		const fenster = karte("win64", win64, () => windows(), [winisos(i).length ? [T("ISO liegt bereit"), "da"] : [T("dein ISO"), "laedt"]]);
		/* Erst die Wahl: Evaluation (laedt sich selbst) oder Pro mit eigenem Schluessel (analyseanlegen) */
		const sandbox = karte("winanalyse", winanalyse, analyseanlegen, [[T("Evaluation oder Pro"), "da"], [T("richtet sich in etwa 25 min ein"), "laedt"]]);
		/* Laeuft auf dem PC libvirt (Virtual Machine Manager), lassen sich dessen VMs uebernehmen */
		const vmm = i.libvirt ? [karte("libvirt", libvirt, () => uebernehmen())] : [];
		pc.replaceChildren(...(i.hinweis ? [make("p", "msg", i.hinweis)] : []), raster(erste, geheim,
			...Object.entries(rest).map(([id, s]) => karte(id, s, () => einrichten(id), [bereit(s)])), fenster, sandbox, ...vmm, eigen));
		if ((i.werkzeuge || 0) < WERKZEUGE) diagnose(i).then(d => d && pc.isConnected && pc.prepend(hilfebox(d)));   /* veraltet: geht, aber nicht alles */
	};
	const aufpc = gruppe(T("Schnell, auf deinem PC"), stand, pc);
	const browserraster = raster(...Object.entries(systems).filter(([id, s]) => !s.weg && s.engine !== "turbo" && id !== "eigenes")
		.map(([id, s]) => karte(id, s, () => id === "wegwerf" ? create(id) : einrichten(id), s.engine === "kern" && !KANN ? [[T("dein Browser ist zu alt dafür"), "laedt"]] : [])));
	const imbrowser = gruppe(T("Im Browser, ohne Installation"), "", browserraster);
	wahl.append(imbrowser, make("footer", "", T("Hast du eine gesicherte VM? "), button(T("Sicherung laden …"), restore, "leise")));
	zeige(turbo.jetzt);
	warten(wahl, zeige);
	sheet(T("NEUE VM"), T("Such dir ein System aus. Alles bleibt auf deinem Rechner."), wahl);
}
/* Solange dieses Blatt zu sehen ist, alle 2 s nach dem Hilfsprogramm sehen: startet man es, geht es von selbst weiter */
async function warten(box, fn) {
	for (;;) {
		const i = await turbo.frag();
		if (!box.isConnected) return;
		fn(i);
		await new Promise(r => setTimeout(r, 2000));
	}
}
/* Warum die schnellen VMs gerade nicht gehen. War das Hilfsprogramm hier schon einmal da, weiss die Seite, dass QEMU
 * installiert ist: dann fehlt nur der Start, und dafuer steht der Befehl gleich da. */
function fehlt(i) {
	const box = make("div", "fehlt");
	diagnose(i).then(d => {
		if (!d || d.k === "H0") return box.replaceChildren(...fehltbox(null, null).childNodes);
		box.replaceChildren(hilfebox(d));         /* geht es wieder, baut choose() die Karten selbst neu */
	});
	return box;
}
/* Laesst der Browser die Seite ueberhaupt mit dem Hilfsprogramm reden? Wenn nicht, was zu tun ist */
const darf = async () => ({ prompt: T("Läuft das Hilfsprogramm, fragt dein Browser links neben der Adresse, ob diese Seite auf Programme auf deinem Gerät zugreifen darf: Erlaube es. Hast du schon einmal abgelehnt, klick dort auf das Symbol und erlaube es. "),
	denied: T("Dein Browser verbietet dieser Seite, mit dem Hilfsprogramm zu reden. Klick links neben der Adresse auf das Symbol, erlaube den Zugriff auf dein Gerät und lade neu. ") })[await turbo.erlaubt()] || "";
function fehltbox(i, war) {
	if (i) return make("div", "fehlt", make("p", "", i.hinweis), button(T("So geht's"), anleitung));
	if (war) return make("div", "fehlt", make("p", "", make("b", "", T("QEMU ist auf deinem PC installiert, nur das Hilfsprogramm läuft gerade nicht. ")),
		T("Nach einem Neustart des PCs muss man es einmal starten, dann geht es hier von selbst weiter.")), ...befehl(war.befehl));
	return make("div", "fehlt", make("p", "", T("Glappa-Linux (64-Bit) mit Firefox, Linux Mint, Ubuntu, Debian oder dein eigenes System mit 64 Bit. Mit allen Kernen, fast so schnell wie dein PC. Dafür braucht es einmal ein kleines Programm.")), button(T("So geht's"), anleitung));
}
/* Das Hilfsprogramm mit einem Befehl holen und einrichten: vmnetz.py und vmturbo.py von dieser Seite (sonst von GitHub) in einen
 * festen Ordner, dann --einrichten (startet es auch gleich und ersetzt eine aeltere Fassung, die noch laeuft). Genauso kommt spaeter
 * eine neue Fassung. Eine Webseite darf nichts selbst installieren: dieser eine Befehl ist das Mindeste. { alles, start } */
function einbefehl(win, mac) {
	const von = /^(https:\/\/home\.glappa\.de|http:\/\/(localhost|127\.0\.0\.1):\d+)$/.test(location.origin) ? location.origin + "/tools/" : "https://raw.githubusercontent.com/glappa/glappa-site/main/tools/";
	if (win) return { alles: `$d="$env:LOCALAPPDATA\\GlappaHilfe"; md -Force $d >$null; "vmnetz.py","vmturbo.py" | % { iwr "${von}$_" -OutFile "$d\\$_" }; python "$d\\vmnetz.py" --einrichten`,
		start: `python "$env:LOCALAPPDATA\\GlappaHilfe\\vmnetz.py"` };
	const d = mac ? "~/glappa-hilfe" : "~/.local/share/glappa-hilfe";
	return { alles: `mkdir -p ${d} && cd ${d} && curl -fsS -O ${von}vmnetz.py -O ${von}vmturbo.py && python3 vmnetz.py${mac ? "" : " --einrichten"}`, start: `python3 ${d}/vmnetz.py` };
}
/* Ein Befehl zum Kopieren */
function befehl(text) {
	if (!text) return [button(T("So geht's"), anleitung)];
	const b = button(T("Kopieren"), () => navigator.clipboard.writeText(text).then(() => { b.textContent = T("Kopiert"); setTimeout(() => b.textContent = T("Kopieren"), 2000); }, () => getSelection().selectAllChildren(b.previousSibling)), "leise");
	return [make("div", "befehl", make("code", "", text), b)];
}
/* Neue VM im Browser. neu: was man beim Einrichten wollte */
async function create(os, password, neu = {}) {
	const c = os === "wegwerf" ? { id: newid(), name: newname("Wegwerf-VM"), os: "glappa", logo: "bombe", disk: DISK, fluechtig: true }
		: { id: newid(), name: newname(neu.name || systems[os].name), os, disk: DISK, ...(neu.mem && { mem: neu.mem }), ...(neu.cpus && { cpus: neu.cpus }), ...(neu.fluechtig && { fluechtig: true, logo: "bombe" }) };
	if (password && !c.fluechtig) await lockdisk(c, password);
	keep(c);
	return open(c);
}
async function lockdisk(c, password, k) { k ||= await newkey(); Object.assign(c, await wrap(password, k)); keys.set(c.id, k); }
apps["vm-wegwerf"] = hier(() => create("wegwerf"));

/* Passwortfeld. fn bekommt das Passwort und sagt false, wenn es nicht passt, oder gleich, was los ist. */
function lockform(label, fn) {
	const f = document.createElement("form");
	f.className = "lock";
	f.innerHTML = `<input type="password" aria-label="Passwort" autocomplete="off"> <button>${label}</button><p class="msg" role="status"></p>`;
	f.onsubmit = async e => {
		e.preventDefault();
		const i = f.querySelector("input"), out = f.querySelector(".msg"), p = i.value;
		i.value = "";
		out.textContent = T("Moment …");
		const r = p && await fn(p);
		if (p && r !== false && typeof r !== "string") return;
		out.textContent = r || (p ? T("Das Passwort passt nicht.") : T("Bitte ein Passwort eingeben."));
	};
	return f;
}
/* Aufschliessen geht beim Reiter der VM und auf ihrem Bildschirm (leer.fill) */
const unlock = m => new Promise(ok => {
	m.locked = ok;
	say(m, "verschlossen");
	card(m, T("Die Platte dieser VM ist verschlüsselt."));
	m.el.append(lockform(T("Aufschließen"), p => openup(m, p)));
	if (sel === win && page === m.c.id) focus(win);
	leer.fill();
});
const weiter = m => { const go = m.locked; m.locked = null; if (go) go(); };
/* Bei einer schnellen VM prueft erst QEMU das Passwort, beim Start (platteauf) */
const openup = (m, p) => fern(m.c) ? server.anmelden(p).then(fehler => fehler || weiter(m)) : m.c.verschluesselt ? (geheimnisse.set(m.c.id, p), weiter(m)) : unwrap(p, m.c).then(k => { keys.set(m.c.id, k); weiter(m); }, () => false);
const platteauf = (m, text, knopf = T("Aufschließen")) => new Promise(ok => {
	m.locked = ok;
	card(m, text || (m.falsch ? T("Das Passwort passt nicht, nochmal.") : T("Die Platte dieser VM ist verschlüsselt. Mit ihrem Passwort startet sie.")));
	m.el.append(lockform(knopf, p => openup(m, p)));
	m.el.querySelector("input").focus();
	leer.fill();
});

/* Passwort setzen oder aendern */
async function passwd(c) {
	if (c.fluechtig || !crypto.subtle) return note(T("Das geht bei dieser VM nicht"));
	if (on.has(c.id)) await stop(on.get(c.id));
	const set = k => sheet(T("PASSWORT"), T`Neues Passwort für „${c.name}“. Vergisst du es, kommt keiner mehr an die Daten, auch du nicht.`, lockform(T("Verschlüsseln"), async p => {
		if (!c.key) c.offen = true;
		await lockdisk(c, p, k);
		keep(c);
		open(c);
	}));
	if (c.key) sheet(T("PASSWORT"), T`Erst das alte Passwort von „${c.name}“.`, lockform(T("Weiter"), p => unwrap(p, c, true).then(set, () => false)));
	else set(await newkey());
}

/* ── Starten ── */
const ending = new Map();                     /* id -> Versprechen, dass sie ganz aus ist */
function start(c, at) {
	let m = on.get(c.id);
	if (m) return m;
	/* Sie kommt dorthin, wo man gerade ist, auch wenn dort schon etwas liegt. Glappa-Linux (32-Bit) belegt keinen
	 * Desktop: ihr Bildschirm zeigt sich erst mit dem ersten Fenster. */
	m = { c, os: c.os, home: imrahmen(c) ? null : at ?? jetzt(), title: c.name, text: "", waits: [], queue: [], shells: [], el: make("div", "maschine") };
	m.up = new Promise(r => m.isup = r);
	m.xup = new Promise(r => m.isx = r);
	m.seit = Date.now();
	m.el.hidden = true;
	on.set(c.id, m);
	if (fast(m)) makefast(m); else { bau(); if (!m.el.parentNode) win.body.append(m.el); }
	beschrifte();
	boot(m).catch(e => {
		console.error(e);
		if (on.get(c.id) !== m) return;
		m.error = e.message;
		m.live?.weg();
		say(m, T("startet nicht"));
		const again = async () => { const at = m.home; await halt(m); open(c, at); };
		if (e.hilfe) fill(m.el, c.name.toUpperCase(), "", hilfebox(e.hilfe, again), button(T("Nochmal versuchen"), again), button(T("Ausschalten"), () => halt(m), "leise"));
		else card(m, e.message, [T("Nochmal versuchen"), again], [T("Ausschalten"), () => halt(m)]);
		leer.fill();
	});
	draw();
	changed();
	return m;
}
async function boot(m) {
	const { c, os } = m, sys = systems[os], own = os === "eigenes";
	/* Waehrend des Wartens kann jemand ausgeschaltet haben */
	const gone = () => on.get(c.id) !== m;
	card(m, T("Startet …"));
	say(m, T("startet …"));
	await ending.get(c.id);
	/* Zwei Tabs auf derselben Platte wuerden sie zerstoeren. Kurz warten: eine Seite, die der
	 * Browser nach dem Wegnavigieren noch aufhebt, gibt die Sperre erst auf Nachfrage frei. */
	if (navigator.locks && !c.fluechtig && !await new Promise(r => {
		navigator.locks.request("glappa-vm" + (c.id && "-" + c.id), { signal: AbortSignal.timeout(3000) }, () => {
			r(true);
			return new Promise(free => gone() ? free() : m.unlock = free);
		}).catch(() => r(false));
	})) throw new Error(T("Diese VM läuft schon in einem anderen Tab. Dort ausschalten, dann hier nochmal versuchen."));
	if (gone()) return;
	if (c.key && !keys.has(c.id)) { await unlock(m); if (gone()) return; }
	const key = keys.get(c.id);
	if (c.offen) {
		const d = await UserDisk.open(c.id, c.disk, key);
		await d.sealall(x => card(m, T`Verschlüssele die Platte … ${Math.round(x * 100)} %`));
		d.close();
		if (gone()) return;
		delete c.offen;
		keep(c);
	}
	card(m, T("Startet …"));
	say(m, T("startet …"));
	leer.fill();
	if (sys.engine === "turbo") return startturbo(m);
	if (fern(c)) return startserver(m);
	if (sys.engine) return startqemu(m, key);
	const base = m.base = own ? null : await openbase();
	const [bios, vga, kernel, initrd, disk] = await Promise.all([
		grab("term/v86/seabios.bin"), grab("term/v86/vgabios.bin"),
		own || grab(DIR + "kernel.bin"), own || grab(DIR + "initrd.bin"),
		UserDisk.open(c.id, c.disk, key, c.fluechtig), v86(),
	]);
	if (gone()) return disk.close();
	if (navigator.storage && navigator.storage.persist) navigator.storage.persist();
	disk.say = text => say(m, text);
	m.disk = disk;
	makedesk(m);
	/* voller Netzanschluss, wenn auf dem PC das Hilfsprogramm laeuft */
	m.lan = await plug(text => { m.netz = text; if (live() === m) bar(); }, line => { m.lanline = line; if (m.ready) ctl(m, "lan " + line); });
	if (gone()) return m.lan && m.lan.close();
	const hw = {
		wasm_path: "term/v86/v86.wasm",
		memory_size: ram(c) << 20, vga_memory_size: 16 << 20,
		bios: { buffer: bios }, vga_bios: { buffer: vga },
		screen: { container: m.desk.box, use_graphical_text: true },
		net_device: { type: own ? "ne2k" : "virtio", relay_url: "fetch", ...m.lan?.device },
		autostart: true,
	};
	if (own) return startown(m, hw);

	const tar = sys.root && !disk.count && await fetchroot(m, sys, gone);
	if (gone()) return;
	m.el.classList.remove("card");
	const box = make("div", "konsole");
	m.info = make("div", "info");
	m.el.replaceChildren(box, m.info);
	infobar(m);
	m.term = await st(box, {
		data: s => m.emu && type(m, s),
		size: (w, h) => m.emu && m.emu.bus.send("virtio-console0-resize", [w, h]),
		title: t => { m.title = t || c.name; if (page === c.id) settitle(win, m.title); },
	});
	if (gone()) return m.term.close();
	m.term.write(`\x1b[96mGLAPPA BIOS v1.337\x1b[0m  ${c.name}: ${sys.name}, Speicher ${ram(c)} MB, Platte ${c.disk} MB\r\n`);

	const host = location.hostname, local = host === "localhost" || host === "127.0.0.1";
	const off = new Date().getTimezoneOffset();
	m.emu = new V86({
		...hw,
		bzimage: { buffer: kernel }, initrd: { buffer: initrd },
		hda: base, hdb: disk,
		cmdline: ["console=hvc0", "quiet", "video=" + mode(), "tsc=reliable", "mitigations=off", "random.trust_cpu=on",
			"glappa.kb=" + (tastatur()),
			"glappa.time=" + Math.floor(Date.now() / 1000),
			"glappa.tz=LOC" + (off < 0 ? "-" : "") + Math.floor(Math.abs(off) / 60) + ":" + String(Math.abs(off) % 60).padStart(2, "0"),
			"glappa.platte=" + (!disk.db ? "ram" : key ? "zu" : "offen"), "glappa.name=" + hostname(c), "glappa.tag=" + (m.home + 1),
			"glappa.netz=" + (m.lan ? "voll" : "browser"), "glappa.os=" + os, "glappa.mirror=" + (local ? location.port + ".external" : host)].join(" "),
		virtio_console: true, filesystem: {},
		autostart: !tar,
	});
	wire(m);
	if (tar) m.emu.add_listener("emulator-ready", async () => { await m.emu.create_file("/rootfs.tar", tar); m.emu.run(); });
	if (sel === win && page === c.id) focus(win);
}
/* Linux 64 Bit: QEMU im eigenen Rahmen. Der bringt sein Terminal mit und haelt die Platte selbst. Genauso Alpine mit
 * eigenem Kern (kern/vm.js), nur ist dort kein PC dazwischen. */
async function startqemu(m, key) {
	const { c } = m, kern = systems[m.os].engine === "kern", f = Object.assign(document.createElement("iframe"), { className: "qemu", title: c.name });
	if (kern && !KANN) throw new Error(T("Dein Browser kann das noch nicht. Nimm Chrome oder Edge ab 137, Firefox ab 153 oder Safari ab 27, oder leg stattdessen Glappa-Linux an."));
	f.src = kern ? "term/kern/vm.html" : "term/qemu/vm64.html?" + (JSON.parse(localStorage.getItem("glappaVmBase") || "{}").version || "");
	m.el.classList.remove("card");
	m.info = make("div", "info");
	m.el.replaceChildren(f, m.info);
	infobar(m);
	await new Promise(r => f.onload = r);
	if (on.get(c.id) !== m) return;
	const off = new Date().getTimezoneOffset(), host = location.hostname, local = host === "localhost" || host === "127.0.0.1";
	const tz = "LOC" + (off < 0 ? "-" : "") + Math.floor(Math.abs(off) / 60) + ":" + String(Math.abs(off) % 60).padStart(2, "0"), spiegel = local ? location.port + ".external" : host;
	m.q = f.contentWindow;
	m.term = { focus: () => m.q.fokus(), close() {}, write() {}, resend() {} };
	const nic = await net64(m);
	if (on.get(c.id) !== m) return;
	await m.q.start({ id: c.id, key, ram: c.fluechtig, mem: ram(c), cpus: kerne(c), hw: kern ? { ...c.hw } : undefined, font: getComputedStyle(m.el).fontFamily,
		frame: nic && (b => nic.send("net0-send", b)), mac: MAC, name: hostname(c), tz, voll: !!m.lan, spiegel, disk: c.disk, dateien: d => gib(m, d), gib: save, fenster: port => alpfenster(m, port),
		ton: () => on.get(c.id) === m && ton(m, { an: rein => m.q.ton(rein), aus: () => m.q.ton(null) }, 0.08),
		cmdline: ["glappa.name=" + hostname(c), "glappa.time=" + Math.floor(Date.now() / 1000), "glappa.tz=" + tz,
			"glappa.netz=" + (m.lan ? "voll" : "browser"), "glappa.mirror=" + spiegel].join(" "),
		zeile: t => t === "zu" ? on.get(c.id) === m && shellzu(m) : t === "aus" ? on.get(c.id) === m && stop(m) : t.startsWith("stat ") && stats(m, t.slice(5)),
		say: (text, mb) => { if (mb && mb !== c.mb && !c.fluechtig && on.get(c.id) === m) { c.mb = mb; keep(c); zahlen(c); } say(m, text); }, title: t => { m.title = t || c.name; if (page === c.id) settitle(win, m.title); },
		/* Tasten mit Alt gehoeren der Fensterverwaltung, auch wenn der Rahmen den Fokus hat */
		alt: e => !dispatchEvent(new KeyboardEvent("keydown", e)) });
	if (on.get(c.id) !== m) return;
	if (c.eis) { delete c.eis; keep(c); }
	m.ready = m.shell = true;
	m.isup();
	leer.fill();
	if (sel === win && page === c.id) focus(win);
}
/* ── Programme mit Fenster in Alpine Linux: Jedes bekommt hier sein eigenes Fenster (kern/fenster.js), auf dem Desktop, auf dem
 * man gerade ist. Hat man inzwischen woanders zu tun, geht es dort auf, wo die Shell ist, und draengelt sich nicht vor. ── */
async function alpfenster(m, port) {
	const { c } = m, da = () => on.get(c.id) === m;
	m.welt ??= import("./kern/fenster.js").then(({ fensterwelt }) => fensterwelt({
		m, vm: c, kb: c.kb || tastatur(), scharf: c.hw?.scharf, bilder: m.q.bilder, gross: () => grossmerk(c), merkgross: an => grossmerken(m, an), vorn: () => setcur(c),
		wohin() {
			const dabei = sel?.m === m || sel === win && page === c.id || !sel;
			return dabei || !win?.offen ? { tags: seen(), vorn: dabei } : { tags: win.tags, vorn: false };
		},
		neu() { gestartet(m); if (page === null) draw(); },
		weg(offen) { if (page === null) draw(); if (!offen && m.zu) setTimeout(() => da() && m.zu && !m.welt.zahl() && stop(m), 1500); },
	})).then(w => { if (!da()) w.zu(); return m.welt = w; });
	try { (await m.welt).anschluss(port); }
	catch (e) { console.error(e); m.welt = null; port.postMessage(null); if (da()) note(T("Das Fenster ging nicht auf: ") + e.message); }
}
/* exit in der Shell: Sind noch Fenster offen, laeuft sie weiter, bis das letzte zu ist */
function shellzu(m) {
	if (!m.welt?.zahl?.()) return stop(m);
	m.shell = false;
	m.zu = true;
	m.el.hidden = true;
	if (page === m.c.id) show(null, true); else draw();
	note(T`Die Shell von „${m.c.name}“ ist zu, ihre Fenster laufen weiter. In der VM-Übersicht (Rechtsklick auf den Hintergrund) öffnet ein Klick sie wieder.`);
}
/* foot, das Terminal mit Fenster, holt sich beim ersten Mal selbst */
const FOOT = "[ -x /usr/bin/foot ] || sudo -n apk add -q foot >&2 || exit; ";
/* Ein Programm darin starten, aus dem Menue (Alt+P) oder das Terminal (Alt+Umschalt+Enter) */
const gestartet = m => { if (!m.startet) return; clearTimeout(m.startzeit); m.startet = ""; status("desk", ""); };
async function alpstart(m, name, befehl = name) {
	gestartet(m);
	m.startet = name;
	status("desk", name + T(" startet …"));
	m.startzeit = setTimeout(gestartet, 60000, m);
	setcur(m.c);
	const { code, sagt } = await m.q.starte(befehl).catch(e => ({ code: 1, sagt: e.message }));
	if (code && m.startet === name && on.get(m.c.id) === m) { gestartet(m); note(T`${name} ging nicht auf. ${sagt || ""}`); }
}
/* ── Schnelle VM: echtes QEMU auf dem PC des Besuchers (turbo.js, tools/vmturbo.py) ──
 * Beim ersten Start holt das Hilfsprogramm ihr System, danach startet sie von ihrer Platte (die CD
 * bleibt drin). Ihr Bildschirm kommt per noVNC in den Reiter. */
async function startturbo(m) {
	const { c } = m, sys = systems[c.os], gone = () => on.get(c.id) !== m;
	m.rfb = null;
	card(m, T("Frage das Hilfsprogramm auf deinem PC …"));
	let info = await turbo.frag(true);
	if (gone()) return;
	let fehler = await diagnose(info);
	/* Es holt sich gerade seine neue Fassung: die paar Sekunden abwarten. Sonst startet die VM noch mit dem, was die alte kennt (dem alten
	 * QEMU, der alten Grundplatte), und das Neue waere erst beim naechsten Einschalten dran */
	for (let n = 0; n < 40 && fehler?.still && !info?.laufen?.[c.id]; n++) {
		if (!n) card(m, `${fehler.titel} ${fehler.ursache}`);
		await new Promise(r => setTimeout(r, 1000));
		const jetzt = await turbo.frag(true);
		if (gone()) return;
		info = jetzt || info;
		fehler = await diagnose(jetzt);
	}
	if (fehler && fehler.k !== "H3") throw hilfefehler(fehler);
	/* Die Analyse-VM braucht die Fassung, die sie kennt: ein aelteres Hilfsprogramm laedt nicht einmal ihr Windows (es kennt es nicht).
	 * Kann es sich selbst aktualisieren, tut es das jetzt (diagnose), und es geht von selbst weiter */
	if (sys.analyse && (info.werkzeuge || 0) < ANALYSE_AB) throw hilfefehler(fehler || { k: "H3", titel: T("Das Hilfsprogramm ist veraltet"), ursache: T("Für die Analyse-VM braucht es eine neuere Fassung."), schritte: [] });
	/* Die Analyse-VM bekommt 16 GB und bis zu 8 Kerne (einmal hochgestuft, danach gilt, was unter Bearbeiten steht). Ihr sauberer Stand
	 * passt dann nicht mehr: sie richtet ihn einmal neu ein (rund 15 min) */
	if (sys.analyse && !c.ram16) { c.mem = Math.max(c.mem || 0, Math.min(ANALYSE_RAM, Math.max(4096, (info.ram || 0) - 4096))); c.cpus = Math.max(c.cpus || 0, Math.min(8, Math.max(2, (info.kerne || 4) - 2))); c.ram16 = true; keep(c); }
	if (lv(c)) return startlibvirt(m, info);
	xpmerken(c, info);
	m.setup = profil(c) === "windows" && !c.hw?.system && !info.laufen[c.id] && !(info.platten?.[c.id] > 64);   /* Windows mit Antwort-CD: der Grafiktreiber kommt im Setup */
	if (sys.basis && !info.basen?.[sys.basis]) {
		if (!info.ladbar?.[sys.basis]) throw new Error(T`${sys.name} liegt noch nicht auf deinem PC, und dein Hilfsprogramm kann es nicht laden. Hol dir die neue Fassung (Neue VM, dort steht, wie es geht).`);
		if (!await turbo.hole(sys.basis, p => card(m, T`Lade ${sys.name} auf deinen PC, nur dieses eine Mal … ${p}`), gone)) return;
		info.basen = (await turbo.frag())?.basen || {};
		if (gone()) return;
	}
	let iso = c.iso;
	/* Pro: das eigene ISO muss da sein, die Evaluation passt nicht zu ihrer Antwortdatei (vmturbo.py analyse_antwort) */
	if (c.edition === "pro" && !(iso && info.isos.includes(iso)) && !(info.platten?.[c.id] > 64))
		throw new Error(T`Das ISO mit Windows 11 Pro (${iso || "?"}) liegt nicht mehr beim Hilfsprogramm. Leg die Analyse-VM neu an (Neue VM → Windows-Analyse → Pro).`);
	if (sys.quelle && !(iso && info.isos.includes(iso)) && !(c.id in info.platten)) {
		iso = await turbo.hole(sys.quelle, (p, a) => ladekarte(m, T`Lade ${sys.name} auf deinen PC, nur dieses eine Mal …`, p, a,
			sys.analyse ? T("Danach richtet sich Windows ganz allein ein, etwa 25 Minuten. Wie weit es ist, steht dann oben im Fenster.") : ""), gone);
		if (gone() || !iso) return;
		c.iso = iso;
		keep(c);
	}
	const alt = sys.basis && !c.fluechtig && !info.laufen[c.id] && info.fassungen?.[c.id], neuer = alt && info.basen[sys.basis] && alt !== info.basen[sys.basis];
	/* Eine Analyse wartet auf sie: die Live-Ansicht steht gleich da und laedt */
	if (analyseauftrag.has(c.id)) { const a = analyseauftrag.get(c.id); liveansicht(m, a.name, a.vorher, { surfen: a.surfen }); }
	card(m, info.laufen[c.id]?.geht ? T("Fährt noch herunter und startet dann neu …") : neuer ? T("Wird aktualisiert, das dauert ein paar Sekunden. Deine Dateien bleiben …") : T("Startet …"));
	/* Bildschirm so gross wie der Platz im Fenster, dann bleibt kein schwarzer Rand */
	/* Platz fuer den Bildschirm */
	const schirm = m.el.parentNode, platz = m.el.clientWidth ? [m.el.clientWidth, m.el.clientHeight] : [schirm.clientWidth - 4, schirm.clientHeight - 4];
	const bild = schirmgroesse(m, ...platz);
	/* Kann die Leiste hier das dwm in der VM steuern? Das haengt an der Grundplatte, auf der sie liegt. */
	/* Unser eigenes QEMU: zeichnet auf der Grafikkarte und schickt das Bild so oft, wie der Monitor es zeigt. Ohne es geht
	 * auch das gewoehnliche, nur langsamer. */
	if (info.ladbar?.qemu) {
		await turbo.hole("qemu", p => card(m, T`Lade die schnelle Grafik, nur dieses eine Mal … ${p}`), gone).catch(e => note(T("Die schnelle Grafik ließ sich nicht laden, es geht ohne: ") + e.message));
		if (gone()) return;
		card(m, T("Startet …"));
	}
	/* Windows: vor dem Installieren die Treiber-CD (virtio-win), ohne sie sieht das Setup die Platte nicht. Ist Windows schon
	 * installiert (die Platte ist nicht mehr leer), geht es auch ohne. */
	if (profil(c) === "windows" && !sys.analyse && info.ladbar?.virtio && !c.hw?.system && !(info.platten?.[c.id] > 64)) {
		if (!await turbo.hole("virtio", p => card(m, T`Lade die Treiber für Windows (virtio-win), nur dieses eine Mal … ${p}`), gone)) return;
		card(m, T("Startet …"));
	}
	/* Ueber Tor: der Tor-Router muss da sein, und das Hilfsprogramm muss ihn kennen. Sonst ginge sie ungewollt direkt hinaus */
	if (torhelfer(c) && c.tor) {
		if ((info.werkzeuge || 0) < 13) throw new Error(T("Diese VM geht über Tor, dafür braucht es die neue Fassung des Hilfsprogramms (Neue VM, dort steht, wie). Oder unter Bearbeiten, Netzwerk, WAN wählen."));
		if (!info.torweg) {
			if (!await turbo.hole("torweg", p => card(m, T`Lade den Tor-Router, nur dieses eine Mal … ${p}`), gone)) return;
			card(m, T("Startet …"));
		}
	}
	const takt = await turbo.hertz();          /* bei 240 Bildern reicht Glappa-Linux die Haelfte: das ist gleichmaessig und kostet weniger */
	const hz = m.hz = c.hw?.hz || (c.os === "glappa64" && c.gpu !== false && takt > 180 ? Math.round(takt / 2) : takt);
	let r;
	if (hatcd(c) && c.iso && !info.isos.includes(c.iso) && iso === c.iso) { note(T`„${c.iso}“ liegt nicht mehr beim Hilfsprogramm, „${c.name}“ startet ohne CD.`); iso = c.iso = undefined; keep(c); }
	const von = voncd.delete(c.id) ? "cd" : undefined, trotzdem = trotzvoll.delete(c.id) || undefined;
	for (;;) {                                /* verschluesselt: erst das Passwort, ist es falsch, nochmal */
		if (c.verschluesselt && !info.laufen[c.id] && !geheimnisse.has(c.id)) { await platteauf(m); if (gone()) return; card(m, T("Startet …")); }
		r = await turbo.schick("start", { id: c.id, mem: c.mem || turbo.speicher(info), cpus: c.cpus || turbo.kerne(info),
			platte: (c.disk || 65536) >> 10, iso, diskette: c.diskette, von, profil: profil(c) === "alt64" ? "kompatibel" : profil(c), bild, modi: xpschirm(c) ? xpmodi(m, ...platz) : undefined, hz, gpu: c.gpu !== false, basis: sys.basis, fluechtig: !!c.fluechtig && !privat(c), daten: privat(c) && !c.fluechtig,
			trotzdem, hw: profil(c) === "alt64" ? { ...XPHW, ...c.hw } : c.hw || {}, loadvm: laden.get(c.id), tor: torhelfer(c) && !!c.tor, analyse: !!systems[c.os].analyse, fuer_analyse: analyseauftrag.has(c.id),
			geheim: c.verschluesselt ? geheimnisse.get(c.id) : undefined, konto: erstkonto.get(c.id), karte: Object.fromEntries(KARTE.map(n => [n, c[n]])),
			cmdline: ["glappa.kb=" + (m.kb = tastatur()), ...(privat(c) ? [] : ["glappa.name=" + hostname(c),   /* die private erfaehrt weder Namen noch Zeitzone */
				"glappa.tz=" + Intl.DateTimeFormat().resolvedOptions().timeZone])].join(" ") });
		/* Waehrend sie startete, zugemacht (oder "Beenden" in der Analyse): sie waere jetzt da und liefe unsichtbar weiter, also gleich wieder aus */
		if (gone()) { if (r.ok === "gestartet" && !on.has(c.id)) { await turbo.schick("stopp", { id: c.id, hart: true }); setTimeout(() => turbo.frag().then(() => all.forEach(zahlen)), 5000); } return; }
		if (!r.passwort) break;
		geheimnisse.delete(c.id);
		m.falsch = !!c.verschluesselt;        /* von einem anderen Browser uebernommen: da wussten wir noch nicht, dass sie ein Passwort hat */
		c.verschluesselt = true;
		keep(c);
	}
	m.falsch = false;
	if (r.kennung === "R1") return speichervoll(m, r);
	laden.delete(c.id);
	/* Eine Analyse-VM aus der ersten Fassung (vor der Tarnung): mit diesem Hilfsprogramm redet ihr Agent nicht mehr. Neu einrichten:
	 * ihr Windows weg, beim Einschalten installiert es sich frisch (das ISO liegt schon da), Netz wieder normal */
	if (r.kennung === "A1") return card(m, T("Fehler A1: ") + r.fehler, [T("Windows neu einrichten"), async () => {
		const x = await turbo.analyseneu(c.id);
		if (x.fehler) return note(x.fehler);
		c.tor = false;
		keep(c);
		await halt(m);
		open(c);
	}], [T("Schließen"), () => halt(m)]);
	if (r.fehler) throw new Error((r.kennung ? T`Fehler ${r.kennung}: ` : "") + r.fehler);
	if (r.hinweis) note(T(r.hinweis));
	erstkonto.delete(c.id);                   /* der Benutzer ist in der VM, hier wird er nicht mehr gebraucht */
	m.turbo = r;
	if (r.ok !== "gestartet") m.kb = null;      /* lief schon: mit welcher Tastatur, weiss man nicht, tasten() stellt sie ein */
	/* Kann die Leiste hier das dwm in der VM steuern? Das haengt an dem Stand, den sie (jetzt) hat. */
	if (sys.basis) { const i = await turbo.frag() || info; if (gone()) return; m.kann = !!i.draht?.includes(i.fassungen?.[c.id] || i.basen[sys.basis]); m.alt = !c.fluechtig && !!i.fassungen?.[c.id] && i.fassungen[c.id] !== i.basen[sys.basis]; }
	m.netzaus = turbo.jetzt?.laufen?.[c.id]?.netz === false;
	m.eis = !!turbo.jetzt?.laufen?.[c.id]?.eis;   /* lief schon, eingefroren */
	if (info.accel === "tcg" && info.hinweis) note(info.hinweis);
	await verbinde(m, r.ok === "gestartet");
	if (gone()) return;
	if (m.kann) verdrahte(m); else if (c.ports?.length) oeffne(m);
	if (m.alt) veraltet(m);
	m.desk?.el.classList.toggle("eis", m.eis);
	m.ready = m.shell = true;
	m.isup();
	leer.fill();
	if (seen() & m.desk.tags) focus(m.desk);
	if (sys.analyse) {                        /* wie weit sie ist; die Datei hinein, fuer die sie gestartet ist; laeuft gerade eine Analyse (Seite neu geladen), gleich live dabei */
		einrichtung(m);
		const a = analyseauftrag.get(c.id);
		analyseauftrag.delete(c.id);
		if (a) analyseschicken(m, a);
		else turbo.analyse(c.id).then(r => r.stand === "laeuft" && on.get(c.id) === m && liveansicht(m, r.name));
	}
}
/* Der Arbeitsspeicher reicht nicht fuer noch eine VM (r: Antwort des Hilfsprogramms, Kennung R1). Liefen sie trotzdem, beendete Linux
 * irgendwann eine davon, ohne zu fragen. Einer Analyse-VM mit sauberem Stand nicht weniger anbieten: er passte dann nicht mehr. */
const trotzvoll = new Set();                  /* "Trotzdem starten": so oft fragt sie nicht noch einmal */
function speichervoll(m, r) {
	const { c } = m, g = n => zahl(n / 1024, n % 1024 ? 1 : 0), nochmal = async () => { const at = m.home; await halt(m); open(c, at); };
	const kleiner = !systems[c.os].analyse && turbo.RAM(turbo.jetzt || { ram: 0 }).filter(n => n <= r.passt && n >= (systems[c.os].mem || 1024) / 2).pop();
	const andere = r.laufende.map(x => T`„${all.find(v => v.id === x.id)?.name || x.id}“ (${g(x.mem)} GB)`).join(", ");
	card(m, T`Der Arbeitsspeicher reicht gerade nicht: „${c.name}“ braucht ${g(r.mem)} GB, frei sind noch etwa ${g(Math.floor(r.passt / 512) * 512)} GB.` + " " +
		(andere ? T`Es laufen schon: ${andere}. Schalte davon etwas aus, oder gib ihr weniger.` : T("Schließ andere Programme, oder gib ihr weniger.")) + " " +
		T("Wird er voll, beendet Linux mitten im Betrieb eine VM."),
		...(kleiner ? [[T`Mit ${g(kleiner)} GB starten`, () => { c.mem = kleiner; keep(c); nochmal(); }]] : []),
		[T("Nochmal versuchen"), nochmal], [T("Trotzdem starten"), () => { trotzvoll.add(c.id); nochmal(); }], [T("Schließen"), () => halt(m)]);
}
/* Das Bild einer VM auf diesem PC ist weg. Meist laeuft sie weiter (der PC war kurz ueberlastet, das Hilfsprogramm hat neu gestartet):
 * dann kommt es von selbst wieder, erst nach einer Sekunde, haelt es nicht, in immer groesseren Abstaenden. Ist sie aus, geht ihr Fenster zu. */
async function zurueckholen(m) {
	const { c } = m, nr = m.versuch, vorbei = () => on.get(c.id) !== m || m.versuch !== nr;
	const knoepfe = [[T("Neu verbinden"), () => verbinde(m)], [T("Ausschalten"), () => stop(m)]];
	const hielt = m.bildda ? Date.now() - m.bildda : 0;
	m.bildda = 0;
	m.abriss = hielt > 20000 ? 0 : (m.abriss ?? -1) + 1;
	card(m, T("Das Bild ist kurz weg, ich hole es zurück …"), ...knoepfe);
	for (let n = 0, stumm = 0; ; n++) {
		await new Promise(r => setTimeout(r, Math.min(10000, 600 * 2 ** m.abriss)));
		if (vorbei()) return;
		const i = await turbo.frag();
		if (vorbei()) return;
		if (!i || i.fehlt) {                  /* laeuft das Hilfsprogramm nicht, kann es auch nicht sagen, ob sie noch da ist */
			if (++stumm === 4) card(m, T("Das Hilfsprogramm auf deinem PC antwortet gerade nicht. Ich versuche es weiter, die VM läuft vielleicht noch …"), ...knoepfe);
			continue;
		}
		if (c.id in i.laufen) { if (n) return verbinde(m); continue; }     /* einmal mehr nachsehen: beim Ausschalten ist sie gleich weg */
		if (c.id in (i.beendet || {})) {
			m.el.classList.remove("eis");
			return card(m, T`Linux hat „${c.name}“ beendet, weil der Arbeitsspeicher voll war. Für sie war das, als hätte jemand den Stecker gezogen. Lass weniger VMs zugleich laufen, oder gib ihnen unter Bearbeiten weniger Arbeitsspeicher.`,
				[T("Wieder einschalten"), async () => { const at = m.home; await halt(m); open(c, at); }], [T("Schließen"), () => halt(m)]);
		}
		/* In der VM heruntergefahren (poweroff). Privat surfen geht aus, wenn der Tor Browser zu ist, ein Analyse-Lauf nach dem Bericht: das ist gewollt */
		if (!c.fluechtig && !m.geloescht) note(T`„${c.name}“ hat sich ausgeschaltet.`);
		return stop(m);
	}
}
/* Eine VM aus dem Virtual Machine Manager: libvirt startet sie, mit allem, was dort eingestellt ist. Hat sie ein Bild fuer diese
 * Seite (VNC auf 127.0.0.1), kommt es wie bei den anderen. Hat sie keins (Grafikkarte durchgereicht, Bild "keine"), steht hier,
 * wo sie zu sehen ist, und die Seite merkt, wenn sie in ihr ausgeschaltet wird. */
async function startlibvirt(m, info) {
	const { c } = m, gone = () => on.get(c.id) !== m;
	if ((info.werkzeuge || 0) < 6) throw new Error(T("Für VMs aus dem Virtual Machine Manager braucht es die neue Fassung des Hilfsprogramms. Unter Neue VM steht der Befehl dafür."));
	card(m, info.laufen[c.id] ? T("Läuft schon, verbinde …") : T("libvirt startet sie. Durchgereichte Geräte lösen sich dafür vom PC, das dauert ein paar Sekunden …"));
	const r = await turbo.schick("start", { id: c.id });
	if (gone()) return;
	if (r.fehler) throw new Error((r.kennung ? T`Fehler ${r.kennung}: ` : "") + r.fehler);
	m.turbo = r;
	m.eis = !!turbo.jetzt?.laufen?.[c.id]?.eis;
	if (r.bild && r.vga !== "aus") await verbinde(m, r.ok === "gestartet");
	else ohnebild(m, r);
	if (gone()) return;
	m.desk?.el.classList.toggle("eis", m.eis);
	m.ready = m.shell = true;
	m.isup();
	leer.fill();
	if (seen() & m.desk.tags) focus(m.desk);
}
function ohnebild(m, r) {
	const { c } = m;
	m.rfb = null;
	card(m, r.vga === "aus" ? T`„${c.name}“ läuft. Ihr Bild kommt am Bildschirm an ihrer Grafikkarte, nicht hier. Was an durchgereichten Anschlüssen hängt (USB-Controller mit Tastatur und Maus, Netzwerkkarte), gehört ihr, bis sie aus ist. Fährst du sie in ihr herunter, ist sie auch hier aus.`
		: T`„${c.name}“ läuft, hat aber kein Bild für diese Seite. Einschalten unter Bearbeiten, Anzeige: „Bild in dieser Seite“.`,
		...(r.bild ? [[T("Trotzdem verbinden (Tastatur und Maus von hier)"), () => verbinde(m)]] : []), [T("Bearbeiten …"), () => edit(c)], [T("Ausschalten"), () => stop(m)]);
	const wache = async () => {                 /* meist geht sie in ihr selbst aus: dann ist sie hier auch aus */
		if (on.get(c.id) !== m || m.rfb) return;
		const i = await turbo.frag();
		if (on.get(c.id) !== m || m.rfb) return;
		if (i && !i.fehlt && !(c.id in i.laufen)) { note(T`„${c.name}“ hat sich ausgeschaltet.`); return stop(m); }
		m.eis = !!i?.laufen?.[c.id]?.eis;
		setTimeout(wache, 4000);
	};
	setTimeout(wache, 4000);
}
/* ── Aus dem Virtual Machine Manager (libvirt) ──
 * Neue VM, "Aus dem Virtual Machine Manager": alle VMs, die libvirt auf diesem PC kennt, mit dem, was in ihnen steckt. Ein Klick
 * fuehrt zum Blatt wie bei Bearbeiten (editlibvirt), dort laesst sich vor dem Uebernehmen noch alles aendern. */
const LVZUSTAND = { running: "läuft", idle: "läuft", paused: "eingefroren", "shut off": "aus", "in shutdown": "fährt herunter", crashed: "abgestürzt", pmsuspended: "schläft", blocked: "läuft" };   /* gezeigt per T() */
const lvan = k => !["shut off", "crashed", ""].includes(k.zustand || "");
async function uebernehmen() {
	if (!zugestimmt()) return zustimmen(uebernehmen);
	const i = await turbo.frag(), d = i && await diagnose(i);
	const zurueck = button(T("Zurück"), choose, "leise");
	if (!i || i.fehlt || (i.werkzeuge || 0) < 6) return sheet(T("AUS DEM VIRTUAL MACHINE MANAGER"), T("Dafür braucht es das Hilfsprogramm in der neuesten Fassung."), ...(d ? [hilfebox(d, uebernehmen)] : [button(T("So geht's"), anleitung)]), zurueck);
	sheet(T("AUS DEM VIRTUAL MACHINE MANAGER"), T("Frage libvirt …"));
	const r = await turbo.schick("libvirt", { was: "liste" }).catch(e => ({ fehler: e.message }));
	if (r.fehler) return sheet(T("AUS DEM VIRTUAL MACHINE MANAGER"), (r.kennung ? T`Fehler ${r.kennung}: ` : "") + r.fehler, zurueck);
	const zeile = k => {
		const da = k.karte && all.find(c => c.id === k.karte);
		const b = button("", () => da ? (show(null), open(da)) : editlibvirt(null, "Allgemein", { vm: k, wirt: r }), "leise lvvm");
		b.append(logo({ logo: k.os === "windows" ? "windows" : "tux" }), make("span", "", make("b", "", k.titel || k.name),
			make("small", "", [LVZUSTAND[k.zustand] ? T(LVZUSTAND[k.zustand]) : k.zustand, mb(k.mem) + (k.hugepages ? " (Hugepages)" : ""), (k.cpus > 1 ? T`${k.cpus} Kerne` : T("1 Kern")) + (Object.keys(k.pins).length ? T(", fest") : ""),
				T`${k.platten.filter(p => p.art === "disk").length} Platte(n), ${mb(k.platten.reduce((n, p) => n + (p.mb || 0), 0))}`, k.firmware === "uefi" ? "UEFI" + (k.sicher ? T(" mit Secure Boot") : "") : "BIOS",
				...(k.tpm ? ["TPM"] : []), ...(k.pci.length ? [T`${k.pci.length} PCI-Gerät(e) durchgereicht`] : [])].join(" · ")),
			...(da ? [make("small", "da", T`steht schon in deiner Übersicht als „${da.name}“`)] : k.karte ? [make("small", "da", T("in einem anderen Browser schon übernommen"))] : [])));
		return b;
	};
	sheet(T("AUS DEM VIRTUAL MACHINE MANAGER"), T("Diese VMs kennt libvirt auf deinem PC. Such dir eine aus: Vor dem Übernehmen kannst du noch alles einstellen. Sie bleibt auch im Virtual Machine Manager, libvirt betreibt sie weiter, samt durchgereichter Grafikkarte, festen Kernen und Hooks."),
		...(r.vms.length ? [make("div", "abbilder lvliste", ...r.vms.map(zeile))] : [make("p", "", "libvirt kennt auf diesem PC noch keine VM.")]), make("div", "knoepfe", zurueck));
}
/* Bearbeiten fuer eine VM aus dem Virtual Machine Manager, und dasselbe Blatt vor dem Uebernehmen (neu: { vm, wirt } aus der Liste).
 * Was hier steht, liest das Hilfsprogramm aus ihrem XML (vmturbo.py lv_kurz). Gespeichert wird nur, was sich geaendert hat, als
 * aenderung (lv_aendern), vorher sichert es den alten Stand. Laeuft sie, gilt es ab dem naechsten Einschalten. */
const LVBEREICHE = ["Allgemein", "System", "Platten", "Geräte", "Anzeige", "Audio", "Netzwerk", "Speicherort"];   /* Namen, gezeigt per T() */
async function editlibvirt(c, auf = "Allgemein", neu = null) {   /* auf: deutscher Name des Bereichs (LVBEREICHE) */
	if (!zugestimmt()) return zustimmen(() => editlibvirt(c, auf, neu));
	const zurueck = () => neu ? uebernehmen() : show(on.has(c.id) ? c.id : null);
	let d;
	if (neu) d = { vm: neu.vm, ...neu.wirt };
	else {
		if (!turbo.jetzt) turbo.wecken();
		const i = await turbo.frag(), dg = i && await diagnose(i);
		if (!i || i.fehlt || dg && dg.k !== "H3" || (i.werkzeuge || 0) < 6)
			return sheet(T("BEARBEITEN"), T`„${c.name}“ lässt sich gerade nicht einstellen: dafür braucht es das Hilfsprogramm in der neuesten Fassung.`, ...(dg ? [hilfebox(dg, () => editlibvirt(c, auf))] : []), button(T("Zurück"), zurueck, "leise"));
		sheet(T("BEARBEITEN"), T`„${c.name}“: frage libvirt …`);
		d = await turbo.schick("libvirt", { was: "lesen", id: c.id }).catch(e => ({ fehler: e.message }));
		if (d.fehler) return sheet(T("BEARBEITEN"), (d.kennung ? T`Fehler ${d.kennung}: ` : "") + d.fehler, ...(d.kennung === "L3" ? [button(T("Aus der Übersicht entfernen …"), () => remove(c))] : []), button(T("Zurück"), zurueck, "leise"));
	}
	const k = d.vm, an = lvan(k), i = turbo.jetzt || {}, sep = "/";
	const klein = t => make("small", "", t), fest = (t, warum) => [t, klein(" " + warum)], nachher = an ? klein(T(" gilt ab dem nächsten Einschalten")) : "";
	const teil = (titel, ...zeilen) => [make("h4", "", titel), make("dl", "", ...zeilen.filter(Boolean).flatMap(([t, ...v]) => [make("dt", "", t), make("dd", "", ...v)]))];
	const wahl = (werte, jetzt, label, nach) => {
		const s = Object.assign(document.createElement("select"), { ariaLabel: label });
		if (!werte.some(([v]) => v === jetzt)) werte = [...werte, [jetzt, jetzt + " (so eingestellt)"]];
		for (const [v, t, aus] of werte) s.append(Object.assign(document.createElement("option"), { value: v, textContent: t, disabled: !!aus, selected: v === jetzt }));
		if (nach) s.onchange = nach;
		return s;
	};
	const haken = (an, text, aus) => { const b = Object.assign(make("input", ""), { type: "checkbox", checked: !!an, disabled: !!aus }); return [b, make("label", "haken", b, " " + text)]; };
	const regler = (wert, min, max, schritt, text, label) => {
		const r = Object.assign(make("input", ""), { type: "range", min, max, step: schritt, value: Math.min(max, Math.max(min, wert)), ariaLabel: label });
		const o = make("output", "", text(+r.value));
		r.oninput = () => o.textContent = text(+r.value);
		return [r, o];
	};
	/* Allgemein */
	const name = Object.assign(make("input", ""), { value: c?.name || newname(k.titel || k.name).slice(0, 30), maxLength: 30, ariaLabel: T("Name in deiner Übersicht") });
	const notiz = Object.assign(make("textarea", "notiz"), { value: c?.notiz || "", maxLength: 500, rows: 3, placeholder: T("wofür sie da ist, Passwörter nicht"), ariaLabel: T("Beschreibung") });
	const [bildwahl, bildchen] = logowahl({ os: "libvirt", logo: c?.logo || (k.os === "windows" ? "windows" : "tux") });
	const [auto, autoL] = haken(k.autostart, T("startet mit dem PC (libvirt)"));
	/* System */
	const ramhoch = Math.max(k.mem, (d.ram || 4096) - 1024);
	const [mem, memtext] = regler(k.mem, 512, ramhoch, 512, mb, T("Arbeitsspeicher"));
	const hp = d.hugepages || {};
	const [huge, hugeL] = haken(k.hugepages, T("aus Hugepages (2 MB-Seiten, schneller, fest reserviert)"));
	const [cpus, cpustext] = regler(k.cpus, 1, d.kerne || k.cpus, 1, n => n + (n > 1 ? T(" Kerne") : T(" Kern")), T("Prozessorkerne"));
	const pinwerte = Object.values(k.pins).map(Number).filter(n => !isNaN(n));
	const pinjetzt = pinwerte.length ? T`${bereiche(pinwerte)} fest` + (k.emulator ? T`, QEMU selbst auf ${k.emulator}` : "") : T("aus");
	const pinliste = Object.assign(make("input", "kurz"), { value: pinwerte.length ? bereiche(pinwerte) : "", placeholder: "z. B. 0-15", maxLength: 60, hidden: true, ariaLabel: T("Kerne für das Pinning") });
	const pinart = wahl([["lassen", T`so lassen (${pinjetzt})`], ["auto", T("automatisch: ganze Kerne, die schnellsten zuerst, QEMU selbst auf den übrigen")], ["aus", T("aus, das System verteilt sie")], ["liste", T("auf diese Kerne:")]], "lassen", "CPU-Pinning",
		() => { pinliste.hidden = pinart.value !== "liste"; });
	cpus.addEventListener("input", () => { if (+cpus.value !== k.cpus && pinwerte.length && pinart.value === "lassen") { pinart.value = "auto"; pinliste.hidden = true; } });
	/* Platten: die da sind (bleiben, Controller, Cache), dazu neue oder vorhandene */
	const platten = k.platten.filter(p => p.art === "disk").map(p => ({ ...p, raus: false, neubus: p.bus, neucache: p.cache }));
	const neue = [], plattenbox = make("div", "lvplatten");
	const busse = [["virtio", T("virtio (schnell, Windows braucht den Treiber)")], ["sata", T("SATA (geht überall)")]];
	const zeichnePlatten = () => plattenbox.replaceChildren(...platten.map(p => {
		const [raus, rausL] = haken(p.raus, T("herausnehmen (die Datei bleibt liegen)"));
		raus.onchange = () => { p.raus = raus.checked; };
		const bus = wahl(busse, p.neubus, "Controller", () => { p.neubus = bus.value; });
		const cache = wahl([["", "Vorgabe"], ["none", T("ohne Cache des PCs (für SSDs)")], ["writeback", T("mit Cache des PCs (schnell)")]], p.neucache, "Cache", () => { p.neucache = cache.value; });
		return make("div", "lvplatte", make("b", "", p.ziel), " ", make("code", "", p.datei), make("br"), klein(T`${p.mb ? mb(p.mb) : "?"}, belegt ${p.belegt !== undefined ? mb(p.belegt) : "?"}, ${p.format || "?"}${p.boot === 1 ? T(", startet davon") : ""}`),
			make("br"), bus, " ", cache, " ", rausL);
	}), ...neue.map((p, n) => make("div", "lvplatte neu", make("b", "", "neu"), " ", p.datei ? make("code", "", p.datei) : `leer, ${mb(p.gb * 1024)}`, " · ", busse.find(([v]) => v === p.bus)[0], " ",
		button("✕", () => { neue.splice(n, 1); zeichnePlatten(); }, "leise"))));
	zeichnePlatten();
	const groesse = wahl([16, 32, 64, 128, 256, 512, 1024, 2048].map(g => [String(g), mb(g * 1024)]), "128", T("Größe der neuen Platte"));
	const neubus = wahl(busse, "virtio", T("Controller der neuen Platte"));
	const auswahlbox = make("div", "lvauswahl");
	const vorhandene = button(T("Vorhandene Platte …"), () => plattenwahl(auswahlbox, p => { neue.push({ datei: p.pfad, bus: neubus.value }); zeichnePlatten(); }, k.platten.map(p => p.datei)), "leise");
	/* Geraete: PCI und USB, mit dem, was dem PC dann fehlt */
	const pcisoll = new Set(k.pci), usbsoll = new Set(k.usb);
	const ARTEN = ["Grafik", "Ton", "USB", "Netz", "Funk", "Speicher", "Sonstiges"];   /* wie art vom Hilfsprogramm, gezeigt per T() */
	const pcibox = make("div", "lvgeraete", ...ARTEN.flatMap(art => {
		const l = d.pci.filter(g => g.art === art);
		return l.length ? [make("h5", "", art === "USB" ? T("USB-Controller") : art === "Netz" ? T("Netzwerk") : T(art)), ...l.map(g => {
			const [b, bL] = haken(pcisoll.has(g.adresse), "", g.gesperrt && !pcisoll.has(g.adresse));
			b.onchange = () => {
				if (b.checked) pcisoll.add(g.adresse); else pcisoll.delete(g.adresse);
				for (const x of g.mitglieder) {                    /* dieselbe IOMMU-Gruppe geht nur zusammen */
					const y = pcibox.querySelector(`[data-adresse="${x}"] input`);
					if (y && y.checked !== b.checked && !y.disabled) { y.checked = b.checked; if (b.checked) pcisoll.add(x); else pcisoll.delete(x); }
				}
			};
			const z = make("div", "lvgeraet" + (g.gesperrt ? " gesperrt" : g.warnung ? " warnung" : ""), bL, make("b", "", g.name), " ", make("code", "", g.adresse),
				klein(` ${g.treiber || T("ohne Treiber")}, IOMMU-Gruppe ${g.gruppe || "?"}`), ...(g.warnung ? [make("br"), klein(g.warnung)] : []));
			z.dataset.adresse = g.adresse;
			return z;
		})] : [];
	}), ...k.pci.filter(a => !d.pci.some(g => g.adresse === a)).map(a => make("div", "lvgeraet warnung", haken(true, a)[1], klein(" steckt in der VM, fehlt aber am PC"))));
	const usbbox = make("div", "lvgeraete", ...d.usb.map(u => {
		const [b, bL] = haken(usbsoll.has(u.id), "");
		b.onchange = () => { if (b.checked) usbsoll.add(u.id); else usbsoll.delete(u.id); };
		return make("div", "lvgeraet", bL, make("b", "", u.name || u.id), " ", make("code", "", u.id), ...(k.pci.includes(u.pci) ? [klein(T` hängt am durchgereichten Controller ${u.pci}, gehört ihr so oder so`)] : []));
	}));
	/* Anzeige, Ton, Netz */
	const video = wahl([["none", T("keine: das Bild kommt nur an der durchgereichten Grafikkarte")], ["virtio", T("virtio (passt sich dem Fenster an, Windows: Treiber von virtio-win)")], ["qxl", "QXL (Spice)"], ["vga", "VGA"], ["bochs", "Bochs (UEFI)"], ["cirrus", T("Cirrus (sehr alt)")]], k.video || "none", T("Grafikkarte"));
	const [vnc, vncL] = haken(k.vnc, T("Bild in dieser Seite (VNC, nur auf diesem PC, 127.0.0.1)"));
	const ton = wahl([["ich9", "Intel HD Audio (ICH9)"], ["ich6", "Intel HD Audio (ICH6)"], ["ac97", "AC'97"], ["usb", "USB-Audio"], ["none", T("keine")]], k.ton[0] || "none", T("Soundkarte"));
	const netzsoll = new Set(k.netz.map(n => n.mac)), netzneu = [];
	const netzbox = make("div", "lvgeraete");
	const zeichneNetz = () => netzbox.replaceChildren(...k.netz.map(n => {
		const [b, bL] = haken(netzsoll.has(n.mac), "");
		b.onchange = () => { if (b.checked) netzsoll.add(n.mac); else netzsoll.delete(n.mac); };
		return make("div", "lvgeraet", bL, make("b", "", { network: "Netz", bridge: T("Brücke"), direct: "direkt", user: "QEMU-NAT" }[n.art] || n.art), " ", n.quelle, " · ", n.model || "?", " ", make("code", "", n.mac));
	}), ...netzneu.map((n, j) => make("div", "lvgeraet", make("b", "", "neu"), ` Netz ${n.quelle} · ${n.model} `, button("✕", () => { netzneu.splice(j, 1); zeichneNetz(); }, "leise"))));
	zeichneNetz();
	const netzwahl = wahl((d.netze || []).map(n => [n, n === "default" ? T("default (NAT über den PC)") : n]), (d.netze || []).includes("default") ? "default" : (d.netze || [])[0] || "default", "Netz");
	const netzmodel = wahl([["virtio", "virtio"], ["e1000e", T("Intel e1000e (Windows ohne Treiber)")]], "virtio", T("Netzwerkkarte"));
	const bereiche_ = {
		Allgemein: teil(T("Allgemein"),
			["Name", name, klein(T(" so heißt sie in deiner Übersicht"))],
			["Logo", bildwahl, " ", bildchen],
			[T("Beschreibung"), notiz],
			["Im Virtual Machine Manager", make("b", "", k.name), make("br"), klein("UUID " + k.uuid)],
			[T("Zustand"), (LVZUSTAND[k.zustand] ? T(LVZUSTAND[k.zustand]) : k.zustand || "?")],
			["Autostart", autoL],
			[T("Betrieb"), T("libvirt betreibt sie (qemu:///system)"), klein(T(" und macht dabei, was root braucht: durchgereichte Geräte vom PC lösen und zurückgeben, Hugepages, Hooks, Rechte an den Platten. Sie bleibt im Virtual Machine Manager, Änderungen hier landen in ihrem XML, vorher sichert das Hilfsprogramm den alten Stand."))]),
		System: teil(T("Hauptplatine und Prozessor"),
			[T("Arbeitsspeicher"), mem, " ", memtext, klein(T` von ${mb(d.ram || 0)} deines PCs`), nachher],
			["Hugepages", hugeL, make("br"), klein(T`Frei gerade: ${mb(hp.frei || 0)}. Sie müssen vor dem Start bereitstehen (vm.nr_hugepages, etwa per Hook in /etc/libvirt/hooks/qemu), sonst startet sie nicht.`), nachher],
			[T("Prozessoren"), cpus, " ", cpustext, klein(T` von ${d.kerne} Threads deines PCs`), nachher],
			["CPU-Pinning", pinart, " ", pinliste, make("br"), klein(T("Feste Kerne für Spiele: jeder Kern der VM auf einem eigenen des PCs (vcpupin), QEMU selbst auf den anderen (emulatorpin).")), nachher],
			["Topologie", T`1 Sockel, ${k.kerne || k.cpus} Kerne, ${k.threads} Thread(s) je Kern`, klein(T(" (folgt den Kernen und dem Pinning)"))],
			["CPU", ...fest(k.cpu || "Vorgabe", k.cpu === "host-passthrough" ? T("wie der Prozessor des PCs") : "")],
			[T("Chipsatz"), ...fest(k.maschine || "?", "fest")],
			["Firmware", ...fest(k.firmware === "uefi" ? "UEFI" + (k.sicher ? T(" mit Secure Boot") : "") : "BIOS", T("fest: ein installiertes System startet nur mit der Firmware, mit der es installiert wurde"))],
			["TPM 2.0", ...fest(k.tpm ? "ja" : "nein", k.tpm ? T("sein Inhalt (BitLocker, Windows Hello) liegt bei libvirt") : "")],
			["Hyper-V", ...fest(k.hyperv ? "an" : "aus", k.hyperv ? T("Optimierungen für Windows") : "")],
			["Watchdog", k.watchdog.join(", ") || "keiner"], ["Eingabe", k.eingaben.join(", ") || "–"]),
		Platten: teil("Platten",
			["Platten", plattenbox],
			[T("Neue Platte"), groesse, " ", neubus, " ", button(T("Hinzufügen"), () => { neue.push({ gb: +groesse.value, bus: neubus.value }); zeichnePlatten(); }, "leise"), make("br"),
				klein(T("Liegt dann im Speicher-Pool ihrer ersten Platte, wächst mit dem Inhalt. Windows richtet sie in der Datenträgerverwaltung ein.")), nachher],
			[T("Vorhandene Platte"), vorhandene, auswahlbox, nachher],
			...k.platten.filter(p => p.art !== "disk").map(p => [p.art === "cdrom" ? "CD-Laufwerk" : p.art, p.datei ? make("code", "", p.datei) : "leer", klein(` ${p.ziel} (${p.bus})`)])),
		Geräte: teil(T("Geräte durchreichen"),
			["PCI", klein(T("Ein Gerät gehört dann ganz der VM, solange sie läuft. libvirt löst es beim Start vom PC und gibt es danach zurück.")), pcibox, nachher],
			["USB", klein(T("Einzelne USB-Geräte. Ist ihr Controller durchgereicht, gehören sie ihr ohnehin.")), usbbox, nachher]),
		Anzeige: teil(T("Anzeige"),
			[T("Grafikkarte"), video, nachher],
			[T("In dieser Seite"), vncL, make("br"), klein(T("Die Spice-Anzeige für den Virtual Machine Manager bleibt daneben. Mit „keine“ Grafikkarte zeigt die Seite nur, wo die VM zu sehen ist.")), nachher],
			[T("Anzeigen jetzt"), k.grafik.join(", ") || T("keine")]),
		Audio: teil("Audio",
			[T("Soundkarte"), ton, nachher],
			[T("Ausgabe"), T("so, wie libvirt sie eingestellt hat"), klein(T(" (am PC selbst, nicht über diese Seite)"))]),
		Netzwerk: teil(T("Netzwerk"),
			["Netzwerkkarten", netzbox, ...(k.netz.length ? [] : [klein(T("Keine von QEMU. Steckt eine Netzwerkkarte des PCs in ihr (Geräte), hat sie darüber Netz."))])],
			[T("Hinzufügen"), netzwahl, " ", netzmodel, " ", button(T("Hinzufügen"), () => { netzneu.push({ quelle: netzwahl.value, model: netzmodel.value }); zeichneNetz(); }, "leise"), nachher]),
		Speicherort: teil(T("Speicherort"),
			...k.platten.map(p => [p.ziel, make("code", "", p.datei || "leer")]),
			["Sicherungen", make("code", "", (i.ordner || "~/glappa-vms") + sep + "libvirt"), make("br"), klein(T("Vor jeder Änderung der alte Stand ihres XML. Zurück damit: virsh -c qemu:///system define DATEI"))]),
	};
	const seiten = Object.fromEntries(LVBEREICHE.map(b => [b, make("div", "bereich", ...bereiche_[b])]));
	const leiste = make("nav", "bereiche", ...LVBEREICHE.map(b => Object.assign(button(T(b), () => zeige(b)), { ariaLabel: T(b) })));
	function zeige(b) {
		for (const [n, el] of Object.entries(seiten)) el.hidden = n !== b;
		for (const x of leiste.children) x.classList.toggle("an", x.textContent === T(b));
	}
	const msg = make("p", "msg");
	const los = button(neu ? T("Übernehmen") : T("Speichern"), async () => {
		const a = {}, sag = t => { msg.textContent = t; note(t); };
		if (+mem.value !== k.mem) a.mem = +mem.value;
		if (huge.checked !== k.hugepages) a.hugepages = huge.checked;
		if (+cpus.value !== k.cpus) a.cpus = +cpus.value;
		if (pinart.value === "liste") {
			const l = pinliste.value.replace(/\s+/g, "");
			if (!/^\d+(-\d+)?(,\d+(-\d+)?)*$/.test(l)) { zeige("System"); return sag(T("Kerne wie 0-15 oder 2,4,6.")); }
			a.pin = l;
		} else if (pinart.value !== "lassen") a.pin = pinart.value;
		if (platten.some(p => p.raus || p.neubus !== p.bus || p.neucache !== p.cache)) a.platten = platten.filter(p => !p.raus).map(p => ({ ziel: p.ziel, bus: p.neubus, cache: p.neucache }));
		if (neue.length) a.neu = neue;
		if (platten.every(p => p.raus) && !neue.length && platten.length) { zeige("Platten"); return sag(T("Ohne Platte startet sie nicht mehr.")); }
		const gleich = (x, y) => x.size === y.length && y.every(v => x.has(v));
		if (!gleich(pcisoll, k.pci)) a.pci = [...pcisoll];
		if (!gleich(usbsoll, k.usb)) a.usb = [...usbsoll];
		if (video.value !== (k.video || "none")) a.video = video.value;
		if (vnc.checked !== k.vnc) a.vnc = vnc.checked;
		if (ton.value !== (k.ton[0] || "none")) a.ton = ton.value;
		if (!gleich(netzsoll, k.netz.map(n => n.mac))) a.netz = [...netzsoll];
		if (netzneu.length) a.netzneu = netzneu;
		if (auto.checked !== k.autostart) a.autostart = auto.checked;
		const warn = [...pcisoll].filter(x => !k.pci.includes(x)).map(x => d.pci.find(g => g.adresse === x)).filter(g => g?.warnung).map(g => `${g.name}: ${g.warnung}`);
		if (warn.length && !confirm("Neu durchgereicht:\n\n" + warn.join("\n\n") + "\n\nTrotzdem?")) return;
		if (a.video === "none" && !pcisoll.size && !confirm(T("Ohne Grafikkarte und ohne durchgereichte Karte hat die VM gar kein Bild. Trotzdem?"))) return;
		los.disabled = true;
		sag(neu ? T("Übernehme …") : T("Speichere …"));
		const karte = { name: name.value.trim() || k.name, logo: bildwahl.value, notiz: notiz.value.trim() };
		const r = await turbo.schick("libvirt", neu ? { was: "uebernehmen", uuid: k.uuid, id: newid(), karte, aenderung: a } : { was: "aendern", id: c.id, aenderung: a, karte }).catch(e => ({ fehler: e.message }));
		los.disabled = false;
		if (r.fehler) return sag((r.kennung ? T`Fehler ${r.kennung}: ` : "") + r.fehler);
		msg.textContent = "";
		if (neu) {
			const x = { id: r.ok };
			for (const n of KARTE) if (r.karte[n] !== undefined) x[n] = r.karte[n];
			x.name = newname(String(x.name).slice(0, 30));
			keep(x);
			show(null);
			note(T`„${x.name}“ steht jetzt in deiner Übersicht. Ein Klick schaltet sie ein, libvirt macht den Rest.`);
		} else {
			for (const n of ["mem", "cpus", "disk", "logo", "notiz"]) if (r.karte?.[n] !== undefined) c[n] = r.karte[n];
			setname(c, karte.name);
			keep(c);
			show(on.has(c.id) ? c.id : null);
			note(r.an && r.geaendert ? T`Gespeichert. Die Hardware gilt ab dem nächsten Einschalten von „${c.name}“.` : "Gespeichert.");
		}
		draw();
	});
	const box = make("div", "vmdaten vbox", leiste, make("div", "seiten", ...Object.values(seiten)));
	sheet(neu ? T("ÜBERNEHMEN") : T("BEARBEITEN"), neu ? T`„${k.name}“ aus dem Virtual Machine Manager. Stell ein, was sich ändern soll, oder übernimm sie so, wie sie ist.` : T`„${c.name}“: was in ihr steckt, so wie im Virtual Machine Manager.`,
		box, msg, make("div", "knoepfe", los, button(T("Zurück"), zurueck, "leise")));
	zeige(LVBEREICHE.includes(auf) ? auf : "Allgemein");
}
/* [16, 17, 18, 19, 22] -> "16-19, 22" */
const bereiche = l => [...new Set(l)].sort((a, b) => a - b).reduce((o, n) => { const x = o.at(-1); if (x && n === x[1] + 1) x[1] = n; else o.push([n, n]); return o; }, []).map(([a, b]) => b > a ? `${a}-${b}` : String(a)).join(",");
/* Eine vorhandene Platte aussuchen: was das Hilfsprogramm auf dem PC findet (libvirt-Pools, eigener Ordner), oder ein Pfad.
 * box: wohin die Liste kommt, nimm(platte), aus: Pfade, die nicht in Frage kommen. lesbar: nur, was QEMU als dein Benutzer darf
 * (fuer die eigenen VMs, libvirt darf alles). */
async function plattenwahl(box, nimm, aus = [], lesbar = false) {
	box.replaceChildren(make("small", "", T("Suche Platten auf deinem PC …")));
	const r = await turbo.schick("platten", { was: "suchen" }).catch(e => ({ fehler: e.message }));
	if (r.fehler || !r.geht) return box.replaceChildren(make("small", "", r.fehler || T("Vorhandene Platten gehen nur, wo Linux selbst auf dem Rechner läuft.")));
	const pfad = Object.assign(make("input", ""), { placeholder: "/pfad/zur/platte.qcow2", ariaLabel: T("Pfad der Platte"), spellcheck: false });
	const liste = r.platten.filter(p => !aus.includes(p.pfad)).map(p => {
		const nein = lesbar && !p.lesbar;
		const b = button("", () => { box.replaceChildren(); nimm(p); }, "leise lvwahl");
		b.disabled = nein;
		b.append(make("code", "", p.pfad), make("small", "", ` ${mb(p.mb)}, belegt ${mb(p.belegt)}, ${p.format} · ${p.wo}` + (p.vm ? T` · steckt in „${p.vm}“` : "") +
			(nein ? T(" · gehört nicht dir: übernimm die ganze VM (Neue VM, „Aus dem Virtual Machine Manager“)") : "")));
		return b;
	});
	box.replaceChildren(...(liste.length ? liste : [make("small", "", T("Keine gefunden."))]),
		make("div", "felder", pfad, button(T("Diese nehmen"), () => { const p = pfad.value.trim(); if (!p.startsWith("/")) return note(T("Den ganzen Pfad, mit / vorn.")); box.replaceChildren(); nimm({ pfad: p }); }, "leise"), button(T("Abbrechen"), () => box.replaceChildren(), "leise")));
}
/* ── Die VM auf dem Glappa-Server (server.js) ── */
/* Sie ist mit einem Passkey gesichert: nach einem Klick fragt er nach PIN, Fingerabdruck oder Gesicht */
const mitschluessel = (m, text) => new Promise(ok => {
	m.locked = ok;
	card(m, text || T("Diese VM öffnet sich nur mit deinem Passkey."), [T("🔑 Mit Passkey öffnen"), async () => {
		const fehler = await schluessel();
		if (m.locked === ok) fehler ? (m.locked = null, mitschluessel(m, fehler).then(ok)) : weiter(m);
	}]);
	m.el.querySelector("button").focus();
	leer.fill();
});
async function startserver(m) {
	const { c } = m, gone = () => on.get(c.id) !== m;
	m.rfb = null;
	m.kann = true;
	while (!m.leitung) {
		card(m, T("Geht auf dem Server an …"));
		try {
			m.leitung = await server.an({
				wieder: steht => m.steht = steht,
				weg: text => { if (gone()) return; m.istaus = true; note(text || T`„${c.name}“ ist aus.`); stop(m); },
			});
		} catch (e) {
			if (gone()) return;
			if (!e.anmelden) throw e;
			if (await server.nur()) await mitschluessel(m);
			else await platteauf(m, T("Diese VM liegt auf dem Glappa-Server und braucht ihr Passwort. Dieses Gerät merkt sich die Anmeldung."), T("Anmelden"));
		}
		if (gone()) return m.leitung?.zu();
	}
	m.steht = true;
	m.netzaus = server.jetzt?.netz === false;
	zahlen(c);
	await verbinde(m);
	if (gone()) return;
	verdrahte(m);
	m.ready = m.shell = true;
	m.isup();
	leer.fill();
	if (seen() & m.desk.tags) focus(m.desk);
}
/* Der Bildschirm einer schnellen VM ist ein Fenster wie jedes andere, ab der 2. Erst liegt er ganz auf
 * einem Desktop. Haengt das dwm darin am Draht (Glappa-Linux (64-Bit)), zaehlen stattdessen seine Fenster:
 * jedes hat oben sein Schild und laesst sich auf einen anderen Desktop ziehen. */
function makefast(m) {
	const d = m.desk = { name: "vm-desktop", title: m.c.name, vm: m.c, m, el: m.el, box: m.el, grab: false, selbst: true, list: [], active: 0, now: 0, want: null,
		refit() {},
		strgw() { const r = m.rfb; if (!r) return; r.sendKey(0xFFE3, "ControlLeft", true); r.sendKey(0x77, "KeyW"); r.sendKey(0xFFE3, "ControlLeft", false); },
		/* eine Taste, die das Hilfsprogramm dem Browser abgefangen hat (fang.js) */
		taste(keysym, code, unten) { m.rfb?.sendKey(keysym, code, unten); },
		kill: () => stop(m),
		focus() {
			setcur(m.c);
			if (!m.rfb) return m.el.querySelector("input, button")?.focus();
			m.rfb.focus();
			tastentext(m);
		},
		blur() { if (m.rfb) { turbo.loslassen(m.rfb); m.rfb.blur(); } status("tasten", ""); },
		merkgross: an => grossmerken(m, an) };   /* ihr Fenster hier (wm.js) wurde gross gemacht oder wieder klein */
	if (grossmerk(m.c)) { gleichgross(d); m.ganzgross = true; }
	ganz(m);
	manage(d, true);
}
/* Ganz gross oder nicht: Was man zuletzt mit einem Fenster einer VM gemacht hat (Knopf, Doppelklick, Alt+Pfeil, an den
 * oberen Rand gezogen), gilt fuer alles, was danach in ihr aufgeht (hinsetzen), und beim naechsten Start fuer ihr Fenster.
 * Gemerkt je VM, und allgemein fuer die, die es noch nicht wissen: neue und Wegwerf-VMs wie das anonyme Linux. */
const grossmerk = c => c.ganzgross ?? localStorage.glappaGanzgross === "1";
/* Dieses Fenster soll ganz gross bleiben (hinsetzen holt es zurueck), oder nicht mehr: man hat es selbst anders hingesetzt */
const bleibtgross = (m, id, an) => (m.desk.ganz ||= new Set())[an ? "add" : "delete"](id);
function grossmerken(m, an) {
	m.ganzgross = an;
	localStorage.glappaGanzgross = an ? "1" : "0";
	if (m.c.ganzgross !== an && all.includes(m.c)) { m.c.ganzgross = an; keep(m.c); }
}
const tastentext = m => status("tasten", m.gefangen ? T("Das Spiel hat die Maus, Strg+Alt+G gibt sie frei") : m.desk.grab === "alles" ? T("Tasten gehen an die VM, Strg+Alt+G gibt sie frei") : "");
/* Die Tasten gehen an die VM, sobald ihr Bildschirm da ist. Alt+1 bis 9 gehoeren der Seite, ausser
 * ein dwm mit eigener Leiste braucht sie (aeltere Grundplatten). */
function griff(m) { m.desk.grab = m.rfb ? (systems[m.os].basis && !m.kann ? "alles" : true) : false; if (sel === m.desk) m.desk.focus(); }
/* Wie viele Punkte der Bildschirm einer schnellen VM hat, wenn hier w x h Platz ist. Im Fenster so viele wie die Seite,
 * das bleibt gut lesbar. Als PC so viele, wie der Monitor wirklich hat: dann ist es so scharf wie ein echter. Ab 200 %
 * Vergroesserung waere alles winzig, da bekommt jeder Punkt der VM mehrere ganze. */
function schirmgroesse(m, w, h) {
	if (privat(m.c)) return turbo.privatgroesse(w, h, 2 * (aussehen.dicke + aussehen.luecke));
	const d = devicePixelRatio, f = m.pc && d > 1 ? d / Math.floor(d >= 2 ? d : 1) : 1;
	return [Math.min(7680, Math.floor(w * f)), Math.min(4320, Math.floor(h * f))];
}
/* ── Eine VM als PC benutzen ──
 * Ein System mit eigenem Desktop (Mint, Ubuntu, Windows ...) bekommt den ganzen Monitor fuer sich allein. Glappa-Linux und
 * die Server-VM haben ihre Leiste hier auf der Seite, also kommt die mit ins Vollbild. Muss direkt aus einem Klick kommen,
 * sonst erlaubt der Browser das Vollbild nicht. Ist sie aus, geht sie gleich in der richtigen Groesse an. */
function pcmodus(c) {
	const m = on.get(c.id) || start(c), d = m.desk, eigen = !m.kann && !systems[c.os].basis && !fern(c) && !systems[c.os].dwm;
	setcur(c);
	if (!d || m.home == null) return note(T`„${c.name}“ hat keinen Bildschirm, nur eine Shell.`);
	view(1 << m.home);
	m.pc = true;
	const passt = () => { m.rfb?.passend(); m.passt?.(); if (m.emu) d.refit?.(); };
	alspc(eigen ? d : null, c.name, !eigen ? [] : [
		...(fast(m) ? [[() => m.ton?.stumm ? T("Ton an") : T("Ton aus"), () => { if (m.ton) m.ton.stumm = !m.ton.stumm; }]] : []),
		...(fast(m) ? [[T("Maus einfangen"), () => m.rfb?.mausfangen?.()]] : []),
		["Strg+Alt+Entf", () => m.rfb ? m.rfb.sendCtrlAltDel() : m.emu?.keyboard_send_scancodes([0x1D, 0x38, 0xE0, 0x53, 0xE0, 0xD3, 0xB8, 0x9D])],
		[T("Ausschalten"), () => { raus(); stop(m); }],
	], () => { m.pc = false; m.rfb?.mausfrei?.(); passt(); });
	passt();
	/* Manche Desktops (Xfce) stellen sich nicht auf eine neue Groesse um, waehrend sie laufen. Beim Einschalten nimmt sie jeder.
	 * Windows nicht: es braucht virtio-vga und den Grafiktreiber (mitwachsenwin), im Setup kommt er von selbst. */
	if (m.rfb && eigen) setTimeout(() => {
		const r = m.rfb, xp = xpschirm(c), [w, h] = (xp ? xpziel : schirmgroesse)(m, m.el.clientWidth, m.el.clientHeight);
		if (!m.pc || !r || (xp ? xpgenau(r, [w, h]) : Math.abs(r._fbWidth - w) <= 16)) return;
		const ist = `${r._fbWidth} × ${r._fbHeight}`, { soll, ist: karte } = winvga(c), klein = T`Das Bild ist kleiner als dein Bildschirm: „${c.name}“ zeigt ${ist}, dein Bildschirm kann ${w} × ${h}.`;
		if (xp) return xpzuklein(m, ist, [w, h]);
		if (profil(c) !== "windows") return hinweis(T`${klein} So passt es: einmal ausschalten und mit „Als PC starten“ wieder einschalten.`);
		if (soll === "aus") return;
		if (soll !== "virtio") return hinweis(T`${klein} So passt es: „Anzeige einstellen“ drücken und die Grafikkarte virtio-vga wählen.`, [T("Anzeige einstellen"), () => { raus(); editfast(c, "Anzeige"); }]);
		if (karte && karte !== "virtio") return hinweis(T`${klein} So passt es: einmal ausschalten und wieder einschalten.`);
		if (m.setup) return hinweis(T`Windows richtet sich noch ein. Danach wird das Bild von selbst so groß wie dein Bildschirm (${w} × ${h}). Du musst nichts tun.`);
		hinweis(T`${klein} Windows fehlt dafür noch ein Treiber.`, [T("Treiber installieren"), () => { raus(); mitwachsen(m); }]);
	}, 5000);
}
apps["vm-als-pc"] = () => { const c = cur(); if (c) pcmodus(c); else show(null); };
/* anpassen in der VM stellt jede neue Groesse mit 60 Bildern in der Sekunde ein, mehr zeichnet dann auch Firefox nicht. Zeigt der
 * Monitor mehr und zeichnet die Grafikkarte mit, kommt der Modus darum von hier. Er heisst wie bei anpassen g1234x567, sonst stellt
 * dessen Waechter ihn zurueck. */
const modus = (b, h, hz) => `sh -c 'o=$(xrandr | sed -n "s/ connected.*//p" | head -n 1); n=g${b}x${h}; xrandr --delmode $o $n; xrandr --rmmode $n; ` +
	`xrandr --newmode $n ${[((b + 48) * (h + 6) * hz / 1e6).toFixed(2), b, b + 8, b + 24, b + 48, h, h + 1, h + 3, h + 6].join(" ")}; xrandr --addmode $o $n; xrandr --output $o --mode $n || /etc/glappa/anpassen jetzt ${b} ${h}'`;
/* Draht zum dwm in der VM (/etc/glappa/draht). Reisst er ab, etwa weil das Hilfsprogramm neu
 * startet, kommt er von selbst wieder. */
function verdrahte(m) {
	const da = () => on.get(m.c.id) === m;
	m.draht = wirt(m.c).draht(m.c.id, (cmd, rest) => {
		if (!da()) return m.draht.zu();
		if (cmd === "bereit") {
			m.desk.plan = "";                     /* ihr dwm hat vielleicht neu angefangen und weiss den Platz fuer ein neues Fenster nicht mehr */
			/* rest: wie viele Tags das dwm hat. Bei neun ist seine 1 die 1 hier, aeltere fangen bei der 2 an */
			if (!m.eins) { m.eins = true; m.ab = +rest === 9 ? 0 : 1; if (m.home < m.ab) { m.home = Math.log2(freetag(m.ab)); beschrifte(); } fenster(m, m.ab + (+rest || 8) - 1); m.x = true; m.isx(); }
			const i = Math.log2(seen() & -seen()) - m.ab;
			m.desk.now = -1;
			m.desk.turn(seen() & m.desk.tags && i >= 0 ? i : m.home - m.ab);
			stilzeile(m);
			tasten(m);
			m.pfadezeit = Date.now();
			pfade(m);
			if (!privat(m.c) && !fern(m.c)) oeffne(m);
			if (Array.isArray(m.c.ssh) && !privat(m.c)) ctl(m, ssh.draht(m.c.ssh));
		}
		else if (cmd === "ssh") m.sshlage = rest;   /* /etc/glappa/ssh: wie viele Schluessel, ob dropbear laeuft */
		else if (cmd === "torweg") {                /* Glappa-Linux (64-Bit): geht alles ueber Tor? (torweg) */
			const erst = typeof m.torweg !== "boolean";
			if (rest === "an" || rest === "aus") m.torweg = rest === "an";
			const w = m.torwarte; m.torwarte = null; w?.(rest);
			/* Beim ersten Melden: was man fuer diese VM gewaehlt hat (c.tor, auch im Bearbeiten-Blatt), gilt; ohne Wahl bleibt ihre */
			if (erst && !w && typeof m.torweg === "boolean") { if (typeof m.c.tor !== "boolean") { m.c.tor = m.torweg; keep(m.c); } else if (m.c.tor !== m.torweg) torweg(m, m.c.tor); }
		}
		else if (cmd === "desk" && m.eins) desks(m, rest);
		else if (cmd === "lage" && m.eins) { m.desk.lage = rest.split(" "); ausschnitt(m); }
		/* Die Server-VM weiss nicht, ob ihr Ausgang gerade Tor oder direkt geht, und sagt immer "Tor an": hier richtigstellen */
		else if (cmd === "stat") { m.werte = fern(m.c) && server.jetzt?.tor === false ? rest.replace(/\bTor an\b/, T("WAN direkt")) : privat(m.c) ? torzeile(rest) : rest; werte(); }
		else if (cmd === "last") {                /* die Server-VM misst sich selbst */
			const [cpu, ram, seit, daten] = rest.split(" ").map(Number);
			m.mess = { cpu, ram, seit };
			if (daten && daten !== m.c.mb) { m.c.mb = daten; keep(m.c); }
			zahlen(m.c);
		}
		else if (cmd === "pfade" || cmd === "fenster") lies(m, cmd + " " + rest);
		else if (cmd === "datei") { const i = rest.indexOf(" "); wirt(m.c).nimm(m.c.id, rest.slice(0, i)).then(b => save(b, rest.slice(i + 1)), () => note(T("Der Download aus der VM ging nicht."))); }
		else if (cmd === "ports" && !privat(m.c)) {   /* netz auf, netz zu */
			const p = +rest.slice(1);
			m.c.ports = [...(m.c.ports || []).filter(x => x !== p), ...(rest[0] === "+" ? [p] : [])];
			oeffne(m);
		}
	});
	let warte;
	/* Genau die Groesse, die noVNC gleich auch QEMU sagt. So ist sie sofort da, QEMU braucht ueber eine Sekunde. */
	const passt = m.passt = () => {
		const r = m.el.querySelector(".vnc")?.getBoundingClientRect();
		if (!(r?.width > 99)) return;
		if (privat(m.c)) return ctl(m, "groesse");
		const [b, h] = schirmgroesse(m, r.width, r.height);
		ctl(m, m.hz > 75 && turbo.jetzt?.laufen?.[m.c.id]?.gpu ? "prog " + modus(b, h, m.hz) : `groesse ${b} ${h}`);
	};
	new ResizeObserver(() => { clearTimeout(warte); warte = setTimeout(passt, 90); }).observe(m.el);
}
/* Im lokalen Netz: c.ports sind die Ports der VM, die unter der Adresse dieses PCs offen sein sollen. Das
 * Hilfsprogramm macht sie auf, Glappa-Linux (64-Bit) erfaehrt es fuer seine Firewall und den Befehl netz. */
async function oeffne(m, c = m.c) {
	c.ports = [...new Set(c.ports)].filter(p => p > 0 && p < 65536).slice(0, 20).sort((a, b) => a - b);
	if (!c.fluechtig) keep(c);
	if (!m?.rfb) return;
	const r = await turbo.schick("ports", { id: c.id, name: c.name, ports: c.ports, internet: c.internet });
	if (on.get(c.id) !== m) return;
	m.lanline = r.ip ? [r.ip, ...Object.entries(r.ports || {}).map(([p, a]) => p + ":" + a)].join(" ") : "";
	m.inet = c.internet ? { internet: r.internet || {}, router: r.router } : null;
	if (m.kann) ctl(m, "lan " + (m.lanline || "-"));
	if (c.ports.some(p => !r.ports?.[p])) note(T("Nicht alle Ports ließen sich öffnen."));
	else if (Object.values(r.internet || {}).some(x => x.fehler))
		note(T("Aus dem Internet: ") + Object.entries(r.internet).filter(([, x]) => x.fehler).map(([p, x]) => `Port ${p}: ${x.fehler}`).join(" "));
}
/* Was die schnellen VMs gerade verbrauchen, von aussen gemessen (turbo.last), alle 3 s und nur, wenn man es sieht: in der
 * Uebersicht bei jeder, in der Leiste oben fuer die auf diesem Desktop, falls ihr System es nicht selbst sagt. */
async function messen() {
	const da = [...on.values()].filter(m => m.rfb && turbine(m.c));
	if (document.hidden || !da.length) return;   /* auch fuer das Internet-Symbol: was jede VM gerade an Daten bewegt */
	const l = await turbo.last(), gb = n => (n / 1024).toFixed(1);
	for (const m of da) {
		const x = l[m.c.id];
		if (!x || x.cpu === null) continue;
		m.mess = x;
		zahlen(m.c);
		if (!m.kann) m.werte = `CPU ${x.cpu} % | RAM ${gb(Math.min(x.ram, x.mem))}/${gb(x.mem)} GB`;
	}
	werte();
}
setInterval(messen, 3000);
/* Sie lief schon, als es einen neueren Stand gab. Aktualisieren geht nur, solange sie aus ist: das muss man
 * hier sehen, und ein Klick soll reichen. */
function veraltet(m) {
	const { c } = m, neu = async () => { const at = m.home; m.neuerung.remove(); await stop(m); open(c, at); };
	m.neuerung = make("div", "neuerung", make("b", "", m.kann || istxp(c.os) ? T("Es gibt eine neue Fassung für diese VM") : T("Diese VM hat noch ihre eigene, zweite Leiste")),
		make("p", "", (m.kann || istxp(c.os) ? "" : T("Nach der Aktualisierung gibt es nur noch die Leiste oben, und du kannst Firefox und jedes Terminal einzeln auf andere Desktops ziehen. ")) +
			T("Die VM startet dafür einmal neu, das dauert rund 20 Sekunden. Deine Dateien und Programme bleiben, offene Fenster gehen zu.")),
		button(T("Jetzt aktualisieren"), neu), button(T("Später"), () => { m.neuerung.remove(); m.desk.focus(); }, "leise"));
	m.el.append(m.neuerung);
}
/* Vom Bild der VM bleiben nur ihre Fenster ("lage BREITE HOEHE *X,Y,B,H,NR,FREI ..." aus aussehen.h, das
 * unterste zuerst). Dazwischen ist sie ausgeschnitten: man sieht den Hintergrund dieser Seite, und Klicks
 * dort gehoeren ihr. Schwebt ein Fenster, bekommt es hier seine Titelleiste (rahmen.js). */
const leinwand = m => m.emu ? m.desk.box.lastChild : m.el.querySelector(".vnc canvas");
function ausschnitt(m) {
	const c = leinwand(m), d = m.desk, feld = d.el;
	if (!c || !d.lage) return;
	if (!d.durchsichtig) {
		/* Schwebte ihr Fenster bisher (beim Booten), nimmt ihr erstes Fenster genau seinen Platz ein (hinsetzen). War es ganz
		 * gross, bleibt alles gross, was in ihr aufgeht (grossmerken). */
		if (d.fr && !feld.hidden && feld.offsetWidth > 99) {
			const gross = istgross(d);
			grossmerken(m, gross);
			d.erst = gross ? null : { x: feld.offsetLeft, y: feld.offsetTop, w: feld.offsetWidth, h: feld.offsetHeight };
		}
		d.durchsichtig = true;
		d.raender = new Map();                /* Nummer -> Rahmen */
		d.vor = new Map();                    /* Nummer -> Groesse vor dem Andocken oder Grossmachen */
		d.merk = new Map();                   /* Nummer -> wo es frei zuletzt lag */
		feld.classList.add("frei");
		new ResizeObserver(() => ausschnitt(m)).observe(c);
		changed();
	}
	if (!c.clientWidth) return;
	/* Solange die VM noch auf eine neue Groesse umstellt, ist ihr Bild kleiner als das Fenster und steht mittig */
	const s = d.s = c.clientWidth / c.width, z = x => +(x * s).toFixed(2), dick = aussehen.dicke, wo = c.getBoundingClientRect(), hier = feld.getBoundingClientRect();
	const dx = d.dx = wo.left - hier.left - feld.clientLeft, dy = d.dy = wo.top - hier.top - feld.clientTop;
	const alle = d.alle = d.lage.slice(2).map(r => {
		const art = /^\d/.test(r) ? "" : r[0], [x, y, w, h, id, f] = r.slice(art.length).split(",").map(Number), titel = !!f && art !== "+" && m.legt;
		return { art, vm: [x, y, w, h], x: z(x) + dx, y: z(y) + dy, w: z(w), h: z(h), id, titel, e: art && art !== "+" ? Math.min(aussehen.ecken, z(w) / 2, z(h) / 2) : 0 };
	});
	/* Zieht man gerade an seinem Rand, gilt fuer dieses Fenster die Groesse unter der Maus: so viel ist von ihm zu
	 * sehen, waehrend die VM es hinterher zieht (echt: wo es wirklich ist) */
	const gz = d.gross && alle.find(f => f.id === d.gross.id);
	if (gz) Object.assign(gz, { echt: { x: gz.x, y: gz.y, w: gz.w, h: gz.h } }, d.gross.p, { e: gz.e && Math.min(aussehen.ecken, d.gross.p.w / 2, d.gross.p.h / 2) });
	nachziehen(m);
	/* Das anonyme Linux schliesst "Tor verbindet" einen Moment, bevor der Tor Browser aufgeht. So lange bleibt der Rahmen
	 * stehen (hoechstens 5 s), statt dass alles verschwindet und gleich wiederkommt. Anfassen laesst er sich so lange nicht. */
	let zeig = alle;
	if (!privat(m.c) || m.torda) d.bruecke = null;
	else if (alle.some(f => f.id)) d.bruecke = { alle, bis: performance.now() + 5000 };
	else if (d.bruecke && performance.now() < d.bruecke.bis) {
		zeig = d.bruecke.alle.map(f => ({ ...f, warte: true }));
		clearTimeout(d.brueckezeit);
		d.brueckezeit = setTimeout(() => ausschnitt(m), d.bruecke.bis - performance.now() + 20);
	}
	const mitTitel = f => f.titel ? { x: f.x, y: f.y - TITEL, w: f.w, h: f.h + TITEL } : f;
	for (const [k, f] of zeig.entries()) {
		if (!f.id || f.id === d.fliegt) continue;
		if (!f.warte) hinsetzen(m, f);
		let r = d.raender.get(f.id);
		const rund = dick > 0 && (f.e > 0 || f.art !== "+" && aussehen.leuchten && aussehen.luecke > 0);   /* runde Ecken und Leuchten kann dwm nicht */
		if (!f.titel && !rund) { r?.weg(); d.raender.delete(f.id); continue; }
		if (r && r.titel !== f.titel) { r.weg(); r = null; }
		if (!r) { d.raender.set(f.id, r = rand(m, f.id)); r.titel = f.titel; feld.append(r.el); }
		const ganz = mitTitel(f), text = f.warte ? T("Tor Browser öffnet sich …") : d.list.find(w => w.id === f.id)?.title || "";
		r.el.style.zIndex = 2;
		r.el.classList.toggle("warte", !!f.warte);
		r.leg(f, { titel: f.titel, aktiv: f.art === "*", text, rund, vm: m.c });
		/* Nur, was nicht unter einem hoeheren Fenster liegt */
		const oben = zeig.slice(k + 1).map(mitTitel), teile = reste(ganz, oben);
		r.el.style.clipPath = teile.length === 1 && teile[0] === ganz ? "" : `path("M0 0${teile.map(t => `M${t.x - ganz.x} ${t.y - ganz.y}h${t.w}v${t.h}h${-t.w}z`).join("")}")`;
	}
	for (const [id, r] of d.raender) if (id !== d.fliegt && !zeig.some(f => f.id === id)) { r.weg(); d.raender.delete(id); }
	c.style.clipPath = `path("M0 0${zeig.filter(f => !f.id || f.id !== d.fliegt).map(({ x, y, w, h, e, titel }) => {
		x -= dx;
		y -= dy;
		const bogen = (dx, dy) => e ? `a${e} ${e} 0 0 1 ${dx} ${dy}` : "", o = titel ? 0 : e;   /* unter der Titelleiste eckig */
		return `M${x + o} ${y}h${w - 2 * o}${o ? bogen(e, e) : ""}v${h - e - o}${bogen(-e, e)}h${2 * e - w}${bogen(-e, -e)}v${e + o - h}${o ? bogen(e, -e) : ""}z`;
	}).join("")}")`;
	vorplanen(m);
	m.rfb?.video?.lege();
}
/* Stellt die VM ihre Groesse gerade noch um? Dann passen ihre Punkte noch nicht zu denen hier: Ihr Bild steht kleiner in der Mitte,
 * oder es ist noch auf die Groesse ihres Fensters beim Booten verkleinert, obwohl es schon so viele Punkte hat wie der Desktop
 * (dann waeren alle Fenster dort gelandet, wo sie mit dem falschen Massstab hinkommen, das erste etwa ueber den Rand hinaus).
 * Die im Browser zeigt ihr Bild mit der Lupe (Strg+Mausrad) auch vergroessert, das zaehlt nicht. */
const umstellen = (m, W) => { const d = m.desk; return m.emu ? +d.lage[0] !== W && Math.abs(d.lage[0] * d.s - W) > 16 : Math.abs(d.lage[0] * d.s - W) > 4; };
/* Frei hinsetzen, r in Punkten dieser Seite. vm: dasselbe in ihren */
function setze(m, id, { x, y, w, h }) {
	const { s, dx, dy } = m.desk, vm = [x - dx, y - dy, w, h].map(x => Math.round(x / s));
	ctl(m, `wm setz 0 ${id} ${vm.join(" ")}`);
	m.desk.merk.set(id, { x, y, w, h, vm });
}
/* Das Fenster hier oder der Bildschirm der VM hat eine andere Groesse bekommen: Was man hingesetzt hat, bleibt fuers Auge,
 * wo und wie gross es war, und was gross gemacht ist oder an einer Seite klebt, tut das weiter. */
function nachziehen(m) {
	const d = m.desk, W = d.el.clientWidth, H = d.el.clientHeight, mass = d.lage[0] + "x" + d.lage[1], alt = d.feld, g = aussehen.luecke;
	if (Math.abs(d.lage[0] * d.s - W) > (m.emu ? 16 : 4) || alt && alt.mass === mass && alt.W === W && alt.H === H) return;
	d.feld = { W, H, mass };
	if (alt && m.legt) for (const f of d.alle) {
		const r = f.titel && f.id !== d.fliegt && !f.echt && d.merk.get(f.id);
		if (!r || f.vm.some((x, i) => Math.abs(x - r.vm[i]) > 2)) continue;   /* in der VM selbst verschoben */
		const k = klebt(r, alt.W, alt.H, g);
		if (k || alt.mass !== mass) setze(m, f.id, k ? platz(k, W, H, g) : r);
	}
}
/* Ein Fenster, das gerade zu schweben anfaengt, bekommt seinen letzten freien Platz, sonst den naechsten in einer
 * Treppe. Und eins, dessen Titelleiste man nicht mehr greifen kann (oben oder seitlich hinaus, etwa weil es
 * verschoben wurde, waehrend die VM noch ihre Groesse umstellte, oder der Bildschirm kleiner wurde), kommt
 * so weit herein, dass man sie wieder hat (rahmen.js rein). */
function hinsetzen(m, f) {
	const d = m.desk, W = d.el.clientWidth, H = d.el.clientHeight, neu = d.einzeln?.delete(f.id);
	if (f.echt) return;                       /* man zieht gerade selbst an seiner Groesse */
	if (!d.gemeldet || umstellen(m, W)) return;   /* die VM stellt ihre Groesse gerade noch um */
	if (f.art === "+" || !m.legt || !neu && !f.titel) return;
	/* Der Tor Browser nimmt sich beim Start selbst eine Groesse, und der Bildschirm der anonymen stellt sich danach oft
	 * noch kleiner: Ist er groesser als der Bildschirm, passt er wieder hinein (hoechstens jede Sekunde, falls er sich wehrt).
	 * Nur die Groesse zaehlt, ein Stueck hinausgeschoben darf er sein. */
	const tor = privat(m.c) && torbrowser(m, d.list.find(w => w.id === f.id));
	if (tor && f.titel && (f.w > W + 2 || f.h + TITEL > H + 2)) {
		const t = performance.now(), frei = (d.reinzeit ||= {})[f.id] || 0;
		if (t > frei) { d.reinzeit[f.id] = t + 1000; d.gesetzt.add(f.id); return setze(m, f.id, platz("oben", W, H, aussehen.luecke)); }
	}
	/* Ganz gross gemacht (bleibtgross) bleibt ganz gross, auch wenn das Programm sich selbst eine andere Groesse nimmt: der Tor
	 * Browser tut das, sobald eine Seite geladen hat (dann ist um die Seite genau 1400 x 900). Hoechstens jede Sekunde. */
	if (f.titel && d.ganz?.has(f.id) && klebt(f, W, H, aussehen.luecke) !== "oben") {
		const t = performance.now(), frei = (d.reinzeit ||= {})[f.id] || 0;
		if (t > frei) { d.reinzeit[f.id] = t + 1000; return setze(m, f.id, platz("oben", W, H, aussehen.luecke)); }
		clearTimeout(d.reinwarte);
		d.reinwarte = setTimeout(() => ausschnitt(m), frei - t + 20);
		return;
	}
	const weg = f.titel && greifbar(f, W, H);
	if (!neu && d.gesetzt.has(f.id)) {
		const t = performance.now(), frei = (d.reinzeit ||= {})[f.id] || 0;   /* hoechstens jede Sekunde, falls die VM es anders will */
		if (weg && t > frei) { d.reinzeit[f.id] = t + 1000; setze(m, f.id, weg); }
		else if (weg) { clearTimeout(d.reinwarte); d.reinwarte = setTimeout(() => ausschnitt(m), frei - t + 20); }   /* dann eben gleich danach */
		return;
	}
	d.gesetzt.add(f.id);
	/* Zum ersten Mal hier: ganz auf den Bildschirm, samt Titelleiste. Nur nach unten schieben, bis man die Leiste greifen kann
	 * (rein), liess es unten hinausragen, und die letzte Zeile eines Terminals war halb weg. */
	if (d.art !== 1 && !neu) { const r = drin(f, W, H); return Math.abs(r.y - f.y) + Math.abs(r.x - f.x) + Math.abs(r.h - f.h) + Math.abs(r.w - f.w) > 2 && setze(m, f.id, r); }
	/* Das erste Fenster nach dem Booten bleibt, wo ihr Fenster beim Booten war, nichts verrutscht */
	const erst = d.art === 1 && f.titel && d.erst;
	if (erst) d.erst = null;
	const n = erst ? 0 : d.treppe = ((d.treppe ?? -1) + 1) % 7, frei = stufe(n, W, H), alt = d.merk.get(f.id);
	d.plan = "";                              /* das naechste neue bekommt einen neuen Platz (vorplanen) */
	/* Ganz gross fangen an: der Tor Browser (nur dann passt die Groesse hinein, die Webseiten bei den meisten sehen,
	 * privatgroesse), und jedes Fenster, solange man die der VM gross haben will (grossmerken): War ihr Fenster beim Booten
	 * gross, bleibt alles gross, was danach aufgeht. Zurueck geht es auf den Platz beim Booten oder die Treppe. */
	if (!alt && (tor || d.art === 1 && f.titel && m.ganzgross)) { d.vor.set(f.id, erst || frei); bleibtgross(m, f.id, m.ganzgross && f.titel); return hin(m, f, platz("oben", W, H, aussehen.luecke)); }
	if (erst) return hin(m, f, drin(erst, W, H));
	hin(m, f, alt && !rein(alt, W, H) ? alt : frei);
}
/* Die Titelleiste wieder greifbar machen (rein). Muss es dafuer nach unten und passte es vorher ganz auf den Bildschirm (etwa
 * ganz oben, weil es gekachelt war, als die Seite sich neu verbunden hat), wird es um so viel kuerzer, statt unten hinauszuragen */
function greifbar(f, W, H) {
	const r = rein(f, W, H);
	if (r && r.y > f.y && f.y + f.h <= H + 2) r.h = Math.min(r.h, H - r.y);
	return r;
}
/* Ganz auf den Bildschirm W x H, die Titelleiste darueber mitgerechnet: so gross wie hineinpasst, und nichts ragt hinaus */
function drin(r, W, H) {
	const w = Math.min(r.w, W), h = Math.min(r.h, H - TITEL);
	return { x: Math.max(0, Math.min(r.x, W - w)), y: Math.max(TITEL, Math.min(r.y, H - h)), w, h };
}
/* Die Treppe, auf der neue Fenster aufgehen: Stufe n (0 bis 6), Fenster gut halb so gross wie der Bildschirm */
function stufe(n, W, H) {
	const w = Math.round(Math.min(W - 40, Math.max(420, W * 0.6))), h = Math.round(Math.min(H - TITEL - 30, Math.max(260, H * 0.55)));
	return { x: Math.min(24 + n * 38, W - w - 6), y: Math.min(TITEL + 20 + n * 38, H - h - 6), w, h };
}
/* Ein neues Fenster an seinen Platz. Steht es schon dort, weil das dwm ihn vorher wusste (vorplanen), bleibt es so: dwm hat
 * seine Groesse hoechstens auf ganze Zeichen des Terminals abgerundet, nachsetzen braechte nur einen kleinen Ruck. */
function hin(m, f, r) {
	const dw = r.w - f.w, dh = r.h - f.h;
	if (Math.abs(f.x - r.x) < 3 && Math.abs(f.y - r.y) < 3 && dw > -3 && dw < 40 && dh > -3 && dh < 40) return m.desk.merk.set(f.id, { x: f.x, y: f.y, w: f.w, h: f.h, vm: f.vm });
	setze(m, f.id, r);
}
/* Wohin das naechste neue Fenster kommt, weiss das dwm in der VM schon vorher (wm platz, aussehen.h). Es geht gleich dort und
 * in dieser Groesse auf, statt erst in seiner eigenen und einen Moment spaeter dort, wo die Seite es hinsetzt (hinsetzen). Ein
 * Terminal (st) startet seine Shell erst, wenn sein Fenster zu sehen ist: so hat sie von Anfang an die richtige Breite, und
 * nichts springt. Gilt nur fuer das naechste Fenster, das kein Dialog ist. Beim Kacheln gibt es keinen Platz (sie gehen
 * gleich in ihrer Kachel auf), ausser man will das naechste schwebend ("Neues Terminal, schwebend", m.einzeln). Ein aelteres
 * dwm kennt den Befehl nicht und laesst ihn liegen. */
function vorplanen(m) {
	const d = m.desk, W = d.el.clientWidth, H = d.el.clientHeight;
	if (!m.legt || !d.gemeldet || !d.s || !d.alle || umstellen(m, W)) return;
	const r = d.art !== 1 ? m.einzeln && stufe(((d.treppe ?? -1) + 1) % 7, W, H) : d.erst ? drin(d.erst, W, H)
		: m.ganzgross ? platz("oben", W, H, aussehen.luecke) : stufe(((d.treppe ?? -1) + 1) % 7, W, H);
	const zeile = "wm platz 0 0 " + (r ? [r.x - d.dx, r.y - d.dy, r.w, r.h].map(x => Math.round(x / d.s)).join(" ") : "-");
	/* Neu sagen, sobald ein Fenster dazukam oder ging: vielleicht hat eins den Platz gerade verbraucht */
	const schluessel = r ? zeile + " " + d.alle.map(f => f.id).filter(Boolean).join(",") : zeile;
	if (d.plan === schluessel) return;
	d.plan = schluessel;
	ctl(m, zeile);
}
/* Rahmen eines VM-Fensters. Beim Ziehen fliegt ein Abbild davon mit der Maus, so folgt es ohne Verzoegerung.
 * Das echte liegt so lange neben dem Bildschirm, damit man sieht, was unter ihm war, und kommt beim Loslassen
 * an seinen neuen Platz. */
function rand(m, id) {
	const d = m.desk, f = () => d.alle.find(f => f.id === id), c = () => leinwand(m);
	let flug = null, zuletzt = 0, von = null;
	const r = rahmen({
		flaeche: () => d.el, lage: () => { const { x, y, w, h } = f(); return { x, y, w, h }; },
		vorher: () => { const v = d.vor.get(id); d.vor.delete(id); return v; },
		vorn() { focus(d); ctl(m, "wm fokus 0 " + id); },
		start(art) {
			focus(d);
			ctl(m, "wm fokus 0 " + id);
			r.el.style.clipPath = "";
			r.el.style.zIndex = 4;
			/* Groesse aendern: das Fenster bleibt zu sehen, die VM zieht es laufend nach (live, d.gross in ausschnitt) */
			if (art !== "zug") { const { x, y, w, h } = f(); d.gross = { id, p: { x, y, w, h } }; return; }
			d.fliegt = id;
			const s = d.s, g = x => Math.round(x / s), q = von = f(), x = g(q.x - d.dx), y = g(q.y - d.dy), bw = g(q.w), bh = g(q.h);
			flug = Object.assign(make("canvas", "fr-flug"), { width: bw, height: bh });
			/* Lag ein Teil ausserhalb des Bildschirms, hat die VM ihn nie gezeichnet. Dort kommt das Abbild hin, das
			 * beim Hinausschieben mitflog (da war es noch ganz zu sehen), sonst die Farbe des Fensters (von einem Punkt,
			 * den man sieht) statt Loechern. Darueber, was man sieht, frisch. Nach dem Loslassen zeichnet die VM neu. */
			const abbild = (d.abbild ||= new Map());
			for (const k of abbild.keys()) if (!d.alle.some(f => f.id === k)) abbild.delete(k);   /* zu gegangene vergessen */
			const alt = abbild.get(id);
			const male = bild => {
				const k = bild.getContext("2d"), q = c(), W = q.width, H = q.height;
				if (x < 0 || y < 0 || x + bw > W || y + bh > H) {
					if (alt && alt.width === bw && alt.height === bh) k.drawImage(alt, 0, 0);
					else {
						const [rot, gruen, blau] = q.getContext("2d").getImageData(Math.min(W - 1, Math.max(0, x + 2)), Math.min(H - 1, Math.max(0, y + bh - 3)), 1, 1).data;
						k.fillStyle = `rgb(${rot},${gruen},${blau})`;
						k.fillRect(0, 0, bw, bh);
					}
				}
				k.drawImage(q, x, y, bw, bh, 0, 0, bw, bh);   /* was ausserhalb liegt, schneidet drawImage selbst ab */
			};
			male(flug);
			r.el.append(flug);
			/* Lag es unter einem anderen, holt "wm fokus" es gerade erst nach vorn: kurz warten, dann nochmal abmalen */
			const bild = flug, frei = d.alle.at(-1) === q;
			setTimeout(() => {
				if (flug !== bild) return;
				if (!frei) male(bild);
				ctl(m, `wm setz 0 ${id} ${+d.lage[0] + 9} ${y} ${g(q.w)} ${g(q.h)}`);
			}, frei ? 0 : 130);
			ausschnitt(m);
		},
		live(p, art) {
			r.leg(p, { titel: true, aktiv: true, text: d.list.find(w => w.id === id)?.title || "", rund: aussehen.ecken && aussehen.dicke, vm: m.c });
			if (art === "zug") return;
			d.gross.p = p;
			ausschnitt(m);
			if (performance.now() - zuletzt > 40) { zuletzt = performance.now(); setze(m, id, p); }
		},
		ende(p, art, rand) {
			if (art !== "zug") {                  /* losgelassen: noch die letzte Groesse, dann gilt wieder, was die VM meldet */
				bleibtgross(m, id, false);
				d.gross.p = p;
				setze(m, id, p);
				const t = performance.now(), da = () => { const n = f()?.echt; return !n || Math.abs(n.w - p.w) < 6 && Math.abs(n.h - p.h) < 6; };
				return (function schau() { if (da() || performance.now() - t > 700) { d.gross = null; ausschnitt(m); } else setTimeout(schau, 16); })();
			}
			const q = von || f(), bild = flug, fertig = () => { bild?.remove(); d.fliegt = 0; ausschnitt(m); };
			flug = von = null;
			if (!p) { setze(m, id, q); return setTimeout(fertig, 150); }   /* auf der Leiste losgelassen: zieht auf einen anderen Desktop um */
			if (rand && !d.vor.has(id)) d.vor.set(id, { x: q.x, y: q.y, w: q.w, h: q.h });
			/* oben angedockt: ganz gross. Ein grosses weggezogen: nicht mehr */
			if (rand === "oben") grossmerken(m, true);
			else if (klebt(q, d.el.clientWidth, d.el.clientHeight, aussehen.luecke) === "oben") grossmerken(m, false);
			bleibtgross(m, id, rand === "oben");
			r.leg(p, { titel: true, aktiv: true, text: d.list.find(w => w.id === id)?.title || "", rund: aussehen.ecken && aussehen.dicke, vm: m.c });
			/* Landet es teilweise draussen, merken wir uns sein ganzes Abbild fuers Zurueckholen (siehe start) */
			const k = c(), g = v => Math.round(v / d.s), vx = g(p.x - d.dx), vy = g(p.y - d.dy);
			if (bild && k && (vx < 0 || vy < 0 || vx + g(p.w) > k.width || vy + g(p.h) > k.height)) d.abbild?.set(id, bild);
			else d.abbild?.delete(id);
			setze(m, id, p);
			/* Warten, bis das echte Fenster dort ist und sein Bild auch */
			const t = performance.now(), da = () => { const n = f(); return !n || Math.hypot(n.x - p.x, n.y - p.y) < 4 && Math.abs(n.w - p.w) < 6; };
			(function schau() { if (da()) setTimeout(fertig, bild ? 130 : 60); else if (performance.now() - t > 700) fertig(); else setTimeout(schau, 16); })();
		},
		gross() {
			const q = f(), v = d.vor.get(id);
			ctl(m, "wm fokus 0 " + id);
			if (v) d.vor.delete(id); else d.vor.set(id, { x: q.x, y: q.y, w: q.w, h: q.h });
			setze(m, id, v || platz("oben", d.el.clientWidth, d.el.clientHeight, aussehen.luecke));
			grossmerken(m, !v);
			bleibtgross(m, id, !v);
		},
		klein: d.kannmini ? () => d.klein(id) : null,
		rast: () => d.art === 1 ? anordnen(0) : ctl(m, "wm rast 0 " + id),
		zu: () => d.zu(id),
		menue: e => popmenu(d.list.find(w => w.id === id)?.title || T("Fenster"), d.options(d.list.find(w => w.id === id), fn => fn), e),
	}, () => aussehen.luecke);
	return r;
}
/* Farben, Abstaende und Schrift an das dwm in der VM (/etc/glappa/stil) */
function stilzeile(m) {
	const f = k => aussehen[k].slice(1);
	ctl(m, m.emu ? `wm stil ${f("ruhe")} ${f("rahmen")} ${aussehen.dicke} ${aussehen.luecke} ${f("grund")} ${f("akzent")}` : `stil akzent=${f("akzent")} zweit=${f("zweit")} rahmen=${f("rahmen")} ruhe=${f("ruhe")} text=${f("text")} grund=${f("grund")} dicke=${aussehen.dicke} luecke=${aussehen.luecke} schrift=${aussehen.schrift}`);
	ausschnitt(m);
}
let stilwarte;
addEventListener("wmstil", () => { clearTimeout(stilwarte); stilwarte = setTimeout(() => { for (const m of on.values()) if (m.legt) stilzeile(m); }, 120); });
/* CPU, Speicher, Netz fuer die Anzeige: von der VM, die man gerade sieht, sonst von irgendeiner, die laeuft */
/* "Privat surfen" schickt seine Zeile fertig auf Deutsch (etc/glappa/status), hier Teil fuer Teil uebersetzt */
const torzeile = z => z.split(" | ").map(x => { const w = []; return T(x.replace(/\d+|Outlook|YouTube/g, v => `{${w.push(v) - 1}}`), ...w); }).join(" | ");
function werte() { const l = [...on.values()].filter(m => m.werte); status("werte", (l.find(m => m.desk.tags & seen()) || l[0])?.werte || ""); }
async function verbinde(m, frisch) {
	const box = make("div", "vnc"), nr = m.versuch = (m.versuch || 0) + 1;
	m.el.classList.remove("card");
	m.desk.durchsichtig = false;              /* wieder verbunden: neues Bild, neue Rahmen (ausschnitt) */
	if (m.live) m.live.rein(box); else m.el.replaceChildren(box);
	if (systems[m.c.os].basis) box.dataset.start = T`„${m.c.name}“ startet …`, box.dataset.ende = T`„${m.c.name}“ schaltet sich aus oder startet neu …`;   /* steht da, solange nur das BIOS laeuft */
	m.rfb = await wirt(m.c).bild(box, m.c.id, {
		ruhe: frisch ? 15000 : 0,
		mass: (w, h) => schirmgroesse(m, w, h),
		/* Ist das Fenster vorn (ohne e) oder das unter der Maus ein Terminal? 0: nein. vor: dann kommt es nach vorn,
		 * die Zahl ist 1 + so viele ms, bis die VM das weiss */
		terminal(e, vor) {
			const d = m.desk;
			if (!e) return +!!d.terms?.has(d.active);
			const r = d.el.getBoundingClientRect(), x = e.clientX - r.left - d.el.clientLeft, y = e.clientY - r.top - d.el.clientTop;
			const f = d.alle?.findLast(f => f.id && x >= f.x && x < f.x + f.w && y >= f.y && y < f.y + f.h);
			if (!f || !d.terms?.has(f.id)) return 0;
			if (!vor || f.id === d.active) return 1;
			ctl(m, "wm fokus 0 " + f.id);
			return 121;
		},
		/* Das Video hat keinen Anfang mehr (turbo.js, videoweg): neu verbinden, die VM laeuft weiter */
		nochmal: () => { const r = m.rfb; if (on.get(m.c.id) !== m || !r) return; m.rfb = null; m.ton?.zu(); r.disconnect(); verbinde(m); },
		an: () => { m.bildda = Date.now(); m.live?.bild(); say(m, ""); queueMicrotask(() => griff(m)); ausschnitt(m); if (fern(m.c)) ton(m, server.ton(), 0.15);
			if (einwegan(m.c) && !m.c.einweggesagt) { m.c.einweggesagt = true; keep(m.c); hinweis(T("Neu: Strg+V fügt Text vom PC in diese VM ein. Aus der VM kommt nichts auf den PC.")); } },
		/* Die Analyse-VM hat keinen Gasttreiber fuer die Zwischenablage (er verriete die VM): sie geht ueber ihren Agent */
		...(systems[m.c.os].analyse ? { ablage: text => turbo.ablagerein(m.c.id, text), kopiert: n => turbo.kopiert(m.c.id, n), zeiger: n => turbo.zeiger(m.c.id, n), fehler: t => hinweis(t),
			groesse: (w, h) => turbo.bildgroesse(m.c.id, w, h) } : xpschirm(m.c) ? { groesse: (w, h) => xpfolge(m, w, h), xp: true, zeiger: xpzeiger(m) } : {}),   /* und ihre Aufloesung stellt Windows selbst ein, passend zum Fenster */
		/* Einbahnstrasse der Zwischenablage (einwegan). Der Text selbst steht nie in einer Meldung, er kann ein Passwort sein */
		einweg: () => einwegan(m.c) ? { kb: vmtasten(m.c), win: winvm(m.c) } : null,
		getippt({ prozent, zahl: n, fehlt, abgebrochen, zulang, max }) {
			if (prozent !== undefined) return status("note", T`Tippe in „${m.c.name}“ … ${prozent} %`);
			if (zulang) return hinweis(T`Der Text ist zu lang zum Eintippen (${zahl(zulang)} Zeichen, höchstens ${zahl(max)}). Als Datei ins Fenster gezogen kommt er ganz an.`);
			note(abgebrochen ? T("Eintippen abgebrochen.") : fehlt ? T`Getippt. ${fehlt} Zeichen gibt es auf dieser Tastatur nicht, die fehlen.` : T`Vom PC eingefügt: ${n} Zeichen.`);
		},
		/* Die Maus ist eingefangen oder wieder frei (turbo.js fangen) */
		maus(was) {
			if (was === "spiel") { if (!m.mausgesagt && sel === m.desk) { m.mausgesagt = true; hinweis(T("Braucht das Spiel die Maus für sich? Klick mit der rechten Maustaste oben auf das Fenster, dann „Maus einfangen“. Strg+Alt+G gibt sie wieder frei.")); } return; }
			if (was === "nochmal") return hinweis(T("Der Browser gibt die Maus gerade nicht her. Wähl „Maus einfangen“ gleich noch einmal."));
			if (was === "geht nicht") return hinweis(T("Diese VM kann die Maus gerade nicht einfangen. Hol dir das neue Hilfsprogramm, falls die Seite danach fragt, oder schalte die VM einmal aus und wieder ein."));
			m.gefangen = was === "an";
			if (m.gefangen) m.mausgesagt = true;
			if (sel === m.desk) tastentext(m);
		},
		weg: async () => {
			if (on.get(m.c.id) !== m || !m.rfb) return;
			if (m.torzu) return halt(m);          /* der Tor Browser ging zu, das anonyme Linux ist schon unterwegs nach aus */
			m.rfb = null;
			m.ton?.zu();
			griff(m);
			m.el.classList.remove("frei");
			if (fern(m.c)) {                      /* unterwegs reisst so eine Verbindung schon mal ab */
				card(m, T("Die Verbindung zum Server ist abgerissen, ich versuche es weiter …"), [T("Ausschalten"), () => stop(m)]);
				const nochmal = () => { if (on.get(m.c.id) === m && !m.rfb) m.steht ? verbinde(m) : setTimeout(nochmal, 1000); };
				return setTimeout(nochmal, 2000);
			}
			zurueckholen(m);
		},
	});
	/* Beim Zurueckholen: nimmt die VM die Verbindung an und schickt nichts, nochmal von vorn */
	if (m.abriss >= 0) { const r = m.rfb; setTimeout(() => { if (m.rfb === r && m.versuch === nr && !m.bildda) r.disconnect(); }, 15000); }
	if (m.turbo?.ton) m.rfb.addEventListener("ton", () => ton(m, m.rfb.ton, 0.1));
	m.term = { focus: () => m.rfb?.focus(), close() {}, write() {}, resend() {} };
	say(m, "");
	griff(m);
}
const ton = (m, weg, vorlauf) => { m.ton = quelle(m.c.id, m.c.name, weg, vorlauf); };
/* Tab zu oder neu geladen: die fluechtigen sofort ausschalten. (Das Hilfsprogramm merkt es sonst selbst.) */
addEventListener("pagehide", () => { for (const m of on.values()) if (fast(m) && m.c.fluechtig) turbo.beende(m.c.id); });
apps["privat surfen"] = hier(async () => {
	const i = turbo.jetzt || await turbo.frag();
	if (i?.basen?.privat64 || i?.ladbar?.privat64) createfast("privat64"); else choose();
});
/* Neue schnelle VM. iso: ein eigenes, schon auf den PC kopiertes Abbild. neu: was man beim Einrichten wollte */
function createfast(os, iso, face = {}, neu = {}) {
	/* Erst zustimmen, dann anlegen: sonst fragte open() im Blatt, und das Fenster ginge gleich unten wieder zu (Alt+P
	 * "privat surfen" nach einer neuen Fassung der Bedingungen: nichts zu sehen, nur eine ausgeschaltete VM mehr) */
	if (!zugestimmt()) return zustimmen(() => createfast(os, iso, face, neu));
	const i = turbo.jetzt, s = systems[os];
	const c = { id: neu.id || newid(), name: newname(neu.name || (iso ? iso.replace(/\.(iso|img|ima|flp|vfd)$/i, "").slice(0, 24) : s.name)), os, disk: neu.disk || 64 << 10,
		mem: neu.mem || (s.mem ? Math.min(s.mem, Math.max(1024, ...turbo.RAM(i))) : turbo.speicher(i)), cpus: Math.min(neu.cpus || s.cpus || turbo.kerne(i), i.kerne), ...((neu.fluechtig ?? s.fluechtig) && { fluechtig: true }),
		logo: iso ? face.logo || guess(iso) : s.logo, ...(iso && (neu.diskette ? { diskette: iso } : { iso })), ...(neu.bit && { bit: neu.diskette ? 32 : neu.bit }), ...(face.xp && neu.bit === 64 && { xp: true }), ...(neu.geheim && { verschluesselt: true }),
		...(Object.keys({ ...s.hw, ...neu.hw }).length && { hw: { ...s.hw, ...neu.hw } }), ...(neu.tor && { tor: true }), ...(neu.edition && { edition: neu.edition }) };
	if (neu.geheim) geheimnisse.set(c.id, neu.geheim);
	if (neu.konto) erstkonto.set(c.id, neu.konto);
	if (neu.diskette) c.hw = { ...c.hw, boot: "platte,diskette,cd" };
	keep(c);
	if (neu.erst) return editfast(c, iso ? "System" : "Massenspeicher");
	open(c);                                  /* sie geht auf dem Desktop auf, auf dem man gerade ist */
	if (page === BLATT || page === null) win?.weg();   /* das Einrichten ist fertig, sie bekommt den ganzen Platz */
}
/* Bevor eine VM entsteht: ein Blatt fuer alle, wie im Virtual Machine Manager. Name, ob die Daten bleiben oder beim
 * Ausschalten alles weg ist, ob die Platte ein Passwort bekommt, bei Glappa-Linux (64-Bit) der Benutzer (Name, Passwort,
 * sudo, Anmeldung), Arbeitsspeicher, Kerne, Plattengroesse. Bei einem eigenen System dazu: 32 oder 64 Bit (das
 * Abbild verraet es meist, bilder.js) und wo es laeuft. Das Passwort einer schnellen VM bleibt nur im Speicher dieser Seite
 * (geheimnisse), der Benutzer geht beim ersten Start in die VM (erstkonto) und ist hier dann vergessen.
 * eigen: { file } vom PC oder { iso } schon beim Hilfsprogramm, dazu face, das Bild davon */
function einrichten(os, eigen) {
	/* Ein Windows 10/11 als eigenes System: das bekommt die Einrichtung fuer Windows (TPM, Secure Boot, Treiber) */
	if (os === "eigenes" && eigen && schnell() && eigen.face?.logo === "windows" && eigen.face?.bit !== 32 && !eigen.face?.xp && !ALTWIN.test(eigen.iso || eigen.file.name) && /\.iso$/i.test(eigen.iso || eigen.file.name))
		return einrichten("win64", { ...eigen, face: { ...eigen.face, bit: 64 } });
	const s = systems[os], i = schnell() ? turbo.jetzt : null, glappa = os === "glappa64", tor = os === "privat64", msg = make("p", "msg"), face = eigen?.face || {};
	const fenster = os === "win64";               /* Windows: immer 64 Bit auf dem PC, dazu Grafikkarte und Pinning gleich hier */
	msg.setAttribute("role", "status");
	const feld = (type, text, value = "") => Object.assign(make("input", ""), { type, placeholder: text, ariaLabel: text, value, autocomplete: type === "password" ? "new-password" : "off", spellcheck: false });
	const haken = (text, an, name, mehr) => { const i = Object.assign(make("input", ""), { type: name ? "radio" : "checkbox", checked: an, name: name || "" }); return [i, make("label", "frage", i, make("span", "", text, mehr ? make("small", "", mehr) : ""))]; };
	const wahl = (text, werte, jetzt, zeig) => { const s = Object.assign(make("select", ""), { ariaLabel: text }); if (!werte.includes(jetzt)) werte = [...werte, jetzt].sort((a, b) => a - b); for (const v of werte) s.append(Object.assign(make("option", "", zeig(v)), { value: v, selected: v === jetzt })); return [s, make("label", "wert", make("span", "", text), s)]; };
	const teil = (titel, ...k) => make("fieldset", "", make("legend", "", titel), ...k);

	const vonplatte = !!eigen?.platte;            /* Windows ist schon installiert, auf einer Platte, die es gibt: kein ISO */
	const datei = eigen && (eigen.iso || eigen.file?.name), stamm = datei?.replace(/\.[^.]*$/, "").slice(0, 26).replace(/[-_. ]+(x86[-_]?6?4?|amd64)?$/i, "");
	const name = feld("text", "Name", newname(fenster ? (/win(dows)?[ _.-]?11|2[2-6]\d{3}\./i.test(datei || "") ? "Windows 11" : /win(dows)?[ _.-]?10|19\d{3}\./i.test(datei || "") ? "Windows 10" : "Windows")
		: stamm || (tor ? T("Anonymes Linux") : s.name)));
	name.maxLength = 30;
	/* Windows: Grafikkarte durchreichen und feste Kerne gleich hier (dasselbe wie unter Bearbeiten, System und Anzeige) */
	const g = i?.grafik || { karten: [] }, karten = g.karten || [], bereit = karten.some(k => k.status === "bereit");
	const kartewahl = Object.assign(make("select", ""), { ariaLabel: T("Grafikkarte durchreichen"), disabled: !bereit });
	for (const [v, t, aus] of [["", T("keine, Windows zeichnet über die Grafik von QEMU")], ...karten.map(k => [k.adresse, `${k.name}: ` + ({ bereit: T("bereit"), frei: T("noch nicht freigegeben"), belegt: T("zeigt das Bild dieses PCs"), gesperrt: T("IOMMU aus") }[k.status] || k.status), k.status !== "bereit"])])
		kartewahl.append(Object.assign(make("option", "", t), { value: v, disabled: !!aus }));
	const [pin, pinL] = haken(T("Feste Kerne (CPU-Pinning)"), false, "", T("Jeder Kern der VM bekommt einen eigenen des PCs: die schnellsten zuerst, mit Hyperthreading als Paare, so wie man es im Virtual Machine Manager von Hand einträgt. Gut für Spiele."));
	kartewahl.onchange = () => { if (kartewahl.value) pin.checked = true; };
	const kartenhinweis = make("small", "", !i ? "" : i.wsl || i.system === "windows" ? T("Eine eigene Grafikkarte geht nur, wo Linux selbst auf dem Rechner läuft (unter Windows und in WSL gibt es keine IOMMU). Feste Kerne gehen auch hier.")
		: !g.iommu ? T("Für eine eigene Grafikkarte muss die IOMMU an sein (VT-d oder AMD-Vi im BIOS, bei Intel dazu intel_iommu=on).")
		: bereit ? T("Die Karte gehört dann ganz der VM. Ihr Bild kommt an ihrem eigenen Anschluss, hier bleibt eins daneben, bis du es unter Bearbeiten, Anzeige abschaltest.")
		: karten.some(k => k.status === "frei") ? T("Eine Karte muss einmal freigegeben werden, als root auf diesem Rechner (danach den PC einmal neu starten):") : T("Keine Karte frei: die, die das Bild dieses PCs macht, kann keine VM bekommen."));
	const freigeben = i && g.iommu && !i.wsl && i.system !== "windows" && !bereit ? karten.filter(k => k.status === "frei")
		.flatMap(k => befehl(`sudo bash ${(i.skripte || "~/glappa-site/tools").replace(/\\/g, "/")}/vfio-einrichten.sh ${k.adresse}`)) : [];
	/* Eigenes System: wie viel Bit, und wo */
	const plattenbild = eigen?.file && !/\.iso$/i.test(datei) && eigen.file.size > 2949120, alt98 = /win(dows)?.?(3|9[58]|me\b)|dos/i.test(datei || "");
	const bit = face.bit || (i ? 64 : 32), [b64, b64L] = haken("64 Bit", bit === 64, "bit", face.bit === 64 ? "erkannt" : ""), [b32, b32L] = haken("32 Bit", bit === 32, "bit", face.bit === 32 ? "erkannt" : "");
	const hierpc = !!i && !plattenbild && !(bit === 32 && alt98);
	const [opc, opcL] = haken(T("Auf deinem PC"), hierpc, "ort", i ? T("schnell, mit allen Kernen") : T("dafür muss das Hilfsprogramm laufen")), [obr, obrL] = haken(T("Im Browser"), !hierpc, "ort", T("ohne Installation, nur 32 Bit"));
	const ortmsg = make("p", "msg");
	/* Daten */
	const [behalten, behaltenL] = haken(T("Behalten"), !tor, "daten", tor ? T("Dateien, Lesezeichen und Downloads liegen verschlüsselt auf deinem PC. Das System selbst bleibt unveränderlich und ist bei jedem Start frisch.") : T("Alles ist noch da, wenn du sie wieder einschaltest."));
	const [weg, wegL] = haken(T("Alles weg beim Ausschalten"), tor, "daten", tor ? T("Nichts davon berührt je eine Platte.") : T("Wie eine Wegwerf-VM: Tab zu oder ausschalten, und es war nie da."));
	const [zu, zuL] = haken(T("Platte mit Passwort verschlüsseln"), tor, ""), pw1 = feld("password", T("Passwort für die Platte")), pw2 = feld("password", T("Nochmal"));
	const tresor = make("div", "felder", pw1, pw2, make("small", "", T("Beim Einschalten fragt sie danach. Vergisst du es, kommt keiner mehr an die Daten, auch du nicht.")));
	/* Benutzer */
	const user = feld("text", T("Benutzername"), "user"), upw = feld("password", T("Passwort (freiwillig)"));
	const [sudo, sudoL] = haken(T("Darf Programme installieren und alles ändern (sudo)"), true), [anmelden, anmeldenL] = haken(T("Beim Start nach dem Passwort fragen"), false);
	upw.oninput = () => { anmelden.disabled = !upw.value; if (!upw.value) anmelden.checked = false; };
	/* Platten (nur auf dem PC): Windows waehlt seine Systemplatte, neu oder vorhanden (etwa aus VirtualBox, dann mit Controller
	 * und Firmware, mit denen es installiert ist). Dazu weitere Platten, neue (liegen bei der VM) oder vorhandene (bleiben, wo sie
	 * sind). Vorhandene sucht das Hilfsprogramm (plattenwahl), nehmen kann eine eigene VM nur, was QEMU als dein Benutzer darf. */
	const kannplatten = !!i && !i.wsl && i.system !== "windows" && (i.werkzeuge || 0) >= 6;
	const [sysneu, sysneuL] = haken(T("Neue Platte"), !vonplatte, "systemplatte"), [sysalt, sysaltL] = haken(T("Vorhandene Platte, Windows ist darauf schon installiert"), vonplatte, "systemplatte");
	const sysgross = wahl(T("Größe"), [32, 64, 128, 256, 512, 1024].map(g => g << 10), 128 << 10, v => "bis " + mb(v))[0];
	const SYSBUS = [["virtio", "virtio (aus einer KVM-VM)"], ["sata", T("SATA (aus VirtualBox, VMware, Hyper-V)")]];
	const sel = (werte, jetzt, label) => { const s = Object.assign(make("select", ""), { ariaLabel: label }); for (const [v, t] of werte) s.append(Object.assign(make("option", "", t), { value: v, selected: v === jetzt })); return s; };
	let system = null;                            /* { pfad, mb, format } */
	const sysbus = sel(SYSBUS, "virtio", T("Controller der Systemplatte")), sysfw = sel([["uefi", T("UEFI (Windows 11, neuere Windows 10)")], ["bios", T("BIOS (ältere Windows 10)")]], "uefi", "Firmware");
	const syswahl = make("div", "lvauswahl"), sysinfo = make("div", "platte");
	const sysbutton = button(T("Platte aussuchen …"), () => plattenwahl(syswahl, p => { system = p; sysbus.value = /vdi|vmdk|vhdx|vpc/.test(p.format || "") ? "sata" : "virtio"; plattenzeigen(); }, weitere.filter(p => p.pfad).map(p => p.pfad), true), "leise");
	const sysalle = make("div", "platten");
	const weitere = [], weiterebox = make("div", "platten"), weiterwahl = make("div", "lvauswahl");
	const wgross = wahl(T("Größe"), [8, 16, 32, 64, 128, 256, 512, 1024].map(g => g << 10), 64 << 10, v => mb(v))[0];
	const wbus = sel([["virtio", "virtio"], ["sata", "SATA"]], fenster ? "sata" : "virtio", "Controller");
	const plattenzeigen = () => {
		sysalle.replaceChildren(...(!fenster ? [] : sysneu.checked ? [make("div", "platte", sysgross, make("small", "", T("Die Platte belegt nur, was drin ist.")))]
			: [make("div", "platte", ...(system ? [make("code", "", system.pfad), make("small", "", T`${system.mb ? mb(system.mb) + ", " : ""}${system.format || ""}. Sie bleibt, wo sie ist, und bleibt auch beim Löschen der VM liegen.`)] : [make("small", "", T("Noch keine ausgesucht."))]),
				sysbutton, make("label", "wert", make("span", "", "Controller"), sysbus), make("label", "wert", make("span", "", "Firmware"), sysfw),
				make("small", "", T("So, wie Windows installiert wurde, sonst startet es nicht. Sie bekommt einen neuen TPM-Chip: war BitLocker an, fragt Windows einmal nach dem Wiederherstellungsschlüssel. Ist es eine VM im Virtual Machine Manager, übernimm sie besser dort: Neue VM, „Aus dem Virtual Machine Manager“."))), syswahl]));
		weiterebox.replaceChildren(...weitere.map((p, n) => make("div", "platte", make("b", "", `Platte ${n + 2}`), p.pfad ? make("code", "", p.pfad) : `neu, bis ${mb(p.gb << 10)}`, p.bus === "sata" ? "SATA" : "virtio",
			button("✕", () => { weitere.splice(n, 1); plattenzeigen(); }, "leise"))));
		kontoteil.hidden = !fenster || !sysneu.checked;
	};
	for (const x of [sysneu, sysalt]) x.onchange = () => { plattenzeigen(); lage(); };
	const plattenteil = kannplatten ? [teil("Platten", ...(fenster ? [make("div", "zeile", sysneuL, sysaltL), sysalle] : []), weiterebox,
		make("div", "zeile", make("label", "wert", make("span", "", "Weitere Platte"), wgross), make("label", "wert", make("span", "", "Controller"), wbus),
			button(T("Neue dazu"), () => { weitere.push({ name: Date.now().toString(36).slice(-6), gb: +wgross.value >> 10, bus: wbus.value }); plattenzeigen(); }, "leise"),
			button(T("Vorhandene dazu …"), () => plattenwahl(weiterwahl, p => { weitere.push({ pfad: p.pfad, bus: wbus.value }); plattenzeigen(); }, [system?.pfad, ...weitere.map(p => p.pfad)].filter(Boolean), true), "leise")),
		weiterwahl, make("small", "", fenster ? T("Weitere Platten richtet Windows in der Datenträgerverwaltung ein. Für virtio braucht es den Treiber von der Treiber-CD, SATA geht gleich.") : T("Weitere Platten richtest du im System ein (Linux: GParted oder Laufwerke).")))] : [];
	/* Windows: das Konto gleich hier, dann fragt das Setup nicht nach einem Microsoft-Konto */
	const [klokal, klokalL] = haken(T("Lokales Konto, gleich hier"), true, "konto", T("Das Setup fragt dann nicht nach einem Microsoft-Konto. Administrator auf dieser VM."));
	const [kms, kmsL] = haken(T("Im Setup selbst anlegen"), false, "konto", T("auch mit Microsoft-Konto (Windows 11 will dafür Internet)"));
	const kname = feld("text", T("Benutzername")), kpw = feld("password", T("Passwort (freiwillig)")), kpw2 = feld("password", T("Nochmal"));
	const krechner = feld("text", T("Name des PCs (freiwillig)"), "");
	kname.maxLength = 20; krechner.maxLength = 15;
	const [kauto, kautoL] = haken(T("Automatisch anmelden"), false);
	const kfelder = make("div", "felder", kname, kpw, kpw2, krechner);
	const kontoteil = teil("Dein Konto", klokalL, kfelder, kautoL, kmsL);
	for (const x of [klokal, kms]) x.onchange = () => { kfelder.hidden = kautoL.hidden = !klokal.checked; };
	kontoteil.hidden = !fenster || vonplatte;
	plattenzeigen();
	/* Hardware: haengt davon ab, wo sie laeuft */
	const geraet = make("div", "werte");
	let mem, cpus, disk, los;
	const hw = () => {
		const pc = aufpc(), klein = eigen && b32.checked, teile = [];
		mem = cpus = disk = null;
		if (pc) {
			[mem, teile[0]] = wahl(T("Arbeitsspeicher"), klein ? [64, 128, 256, 512, 1024, 2048, 3072] : turbo.RAM(i), klein ? (/win|dos/i.test(datei) ? 512 : 2048)
				: fenster || !eigen && s.mem ? Math.min(s.mem, Math.max(...turbo.RAM(i))) : turbo.speicher(i), mb);
			[cpus, teile[1]] = wahl(T("Kerne"), Array.from({ length: i.kerne }, (_, k) => k + 1), Math.min(i.kerne, klein ? (/win|dos/i.test(datei) ? 1 : 2) : s.cpus || turbo.kerne(i)), n => n + (n > 1 ? T(" Kerne") : T(" Kern")));
			if (!weg.checked && !fenster) [disk, teile[2]] = wahl(T("Platte"), [8, 16, 32, 64, 128, 256, 512].map(g => g << 10), tor ? 16 << 10 : 64 << 10, v => T("bis ") + mb(v));
		} else {
			const q = !!s.engine;
			[mem, teile[0]] = wahl(T("Arbeitsspeicher"), ramwahl(os), s.mem || 256, mb);
			if (q && maxkerne(os) > 1) [cpus, teile[1]] = wahl(T("Kerne"), Array.from({ length: maxkerne(os) }, (_, k) => k + 1), Math.min(s.cpus || 1, Math.max(1, navigator.hardwareConcurrency >> 1)), n => n + (n > 1 ? T(" Kerne") : T(" Kern")));
		}
		geraet.replaceChildren(...teile, make("small", "", pc ? T`Dein PC hat ${i.kerne} Kerne und ${mb(i.ram)}. ${weg.checked ? "" : T("Die Platte belegt nur, was drin ist. ")}Ändern kannst du es später unter „Bearbeiten …“.` : T("Im Browser rechnet sie langsamer. Die Platte fasst 4 GB und belegt nur, was drin ist.")));
	};
	const aufpc = () => eigen && !fenster ? opc.checked : s.engine === "turbo";
	const lage = () => {
		if (eigen && !fenster) {
			opc.disabled = !i;
			obr.disabled = b64.checked || !!eigen.iso;
			if (obr.disabled && obr.checked && i) opc.checked = true;
			ortmsg.textContent = b64.checked && !i ? (turbo.war() ? T("64 Bit geht nur auf deinem PC, und dort läuft gerade das Hilfsprogramm nicht.") : T("64 Bit geht nur auf deinem PC, dafür braucht es einmal ein kleines Programm."))
				: opc.checked && plattenbild ? T("Abbilder von Festplatten gehen auf deinem PC noch nicht, nur CDs (ISO) und Sticks (IMG) zum Starten.") : "";
			los.disabled = b64.checked && !i;
		}
		const kurz = weg.checked, krypto = aufpc() || !!crypto.subtle;   /* im Browser nur ueber https und localhost */
		const daist = fenster && sysalt.checked;  /* eine vorhandene Platte laesst sich nicht nachtraeglich verschluesseln */
		weg.disabled = !aufpc() && !!plattenbild;
		zuL.hidden = kurz || tor || !krypto || daist;
		tresor.hidden = kurz || !zu.checked || !krypto || daist;
		datenteil.hidden = daist;
		if (plattenteil[0]) plattenteil[0].hidden = !aufpc() || kurz;
		los.textContent = tor && kurz ? T("Starten") : T("VM erstellen");
		erst.hidden = !aufpc() || tor || kurz;
		erst.disabled = los.disabled;
		hw();
	};
	los = make("button", "", T("VM erstellen"));
	const erst = Object.assign(make("button", "leise", T("Erst einstellen …")), { title: T("Anlegen, aber noch nicht einschalten: CD, Startreihenfolge und Hardware vorher einstellen") });
	for (const x of [b64, b32, opc, obr, behalten, weg]) x.onchange = lage;
	zu.onchange = () => { lage(); if (zu.checked) pw1.focus(); };
	anmelden.disabled = true;
	const datenteil = teil(T("Deine Daten"), ...(fenster ? [] : [behaltenL, wegL]), zuL, tresor);
	const form = make("form", "einrichten",
		teil("Name", make("div", "felder", name)),
		...(eigen && !fenster ? [teil(T("Dein System"), make("div", "zeile", b64L, b32L), make("div", "zeile", opcL, obrL), ortmsg, ...(i ? [] : [button(T("Schnelle VMs einrichten"), anleitung, "leise")]))] : []),
		datenteil,
		...(glappa ? [teil(T("Dein Benutzer"), make("div", "felder", user, upw), sudoL, anmeldenL)] : []),
		...(fenster ? [kontoteil] : []),
		teil("Hardware", geraet),
		...(!tor ? plattenteil : []),
		...(fenster && i ? [teil(T("Leistung"), make("label", "wert", make("span", "", T("Grafikkarte")), kartewahl), kartenhinweis, ...freigeben, pinL)] : []),
		msg, make("div", "knoepfe", los, erst, button(T("Zurück"), choose, "leise")));
	form.onsubmit = async e => {
		e.preventDefault();
		const nurmal = e.submitter === erst;      /* anlegen und erst die Hardware, die CD, die Startreihenfolge einstellen */
		const sag = t => { msg.textContent = t; msg.scrollIntoView({ block: "nearest" }); }, geheim = !weg.checked && !tresor.hidden && pw1.value;
		if (!weg.checked && !tresor.hidden && !pw1.value) return sag(T("Bitte ein Passwort für die Platte."));
		if (geheim && pw1.value !== pw2.value) return sag(T("Die beiden Passwörter für die Platte sind nicht gleich."));
		if (glappa && !/^[a-z_][a-z0-9_-]{0,31}$/.test(user.value)) return sag(T("Der Benutzername: kleine Buchstaben, Ziffern, - und _, vorne ein Buchstabe."));
		const neu = { erst: nurmal, diskette: !!eigen && !/\.iso$/i.test(datei) && (eigen.file ? eigen.file.size <= 2949120 : !!i?.disketten?.includes(eigen.iso)), name: name.value.trim() || s.name, fluechtig: weg.checked, geheim, mem: +mem.value, cpus: cpus ? +cpus.value : undefined, disk: disk ? +disk.value : undefined, ...(eigen && { bit: b32.checked ? 32 : 64 }),
			konto: glappa && { name: user.value, passwort: upw.value, sudo: sudo.checked, anmelden: anmelden.checked } };
		if (fenster && sysalt.checked && !system) return sag(T("Such die Platte aus, auf der Windows ist (Platten, „Platte aussuchen …“)."));
		if (fenster && !kontoteil.hidden && klokal.checked) {
			const n = kname.value.trim();
			if (!/^[^"/\\[\]:;|=,+*?<>@%]{1,20}$/.test(n) || !n.replace(/[. ]/g, "")) return sag("Der Benutzername: bis 20 Zeichen, ohne \" / \\ [ ] : ; | = , + * ? < > @ %.");
			if (kpw.value !== kpw2.value) return sag(T("Die beiden Passwörter für das Konto sind nicht gleich."));
			if (krechner.value && (!/^[A-Za-z0-9-]{1,15}$/.test(krechner.value) || /^\d+$/.test(krechner.value))) return sag(T("Der Name des PCs: bis 15 Buchstaben, Ziffern und -, nicht nur Ziffern."));
			neu.konto = { name: n, passwort: kpw.value, anmelden: kauto.checked, rechner: krechner.value };
		}
		if (fenster) neu.disk = system ? system.mb || 65536 : +sysgross.value;
		const plattenhw = { ...(fenster && sysalt.checked && system && { system: system.pfad, bus: sysbus.value, firmware: sysfw.value, ...(system.format && system.format !== "qcow2" && { format: system.format }) }),
			...(weitere.length && !weg.checked && { platten: weitere }) };
		if (!eigen) return aufpc() ? createfast(os, undefined, {}, { ...neu, hw: plattenhw }) : create(os, geheim, neu);
		if (!aufpc()) return einlegen(eigen.file, neu, null, geheim);
		neu.hw = { ...plattenhw, ...(fenster && kartewahl.value && { durch: kartewahl.value }), ...(fenster && pin.checked && { pin: "auto" }) };
		los.disabled = true;
		try {
			createfast(fenster ? "win64" : "iso64", eigen.iso || (eigen.file ? await turbo.hochladen(eigen.file, p => sag(T`„${datei}“ kommt auf deinen PC … ${p}`)) : undefined), face, neu);
		} catch (e) { sag(T("Das ging nicht: ") + e.message); los.disabled = false; }
	};
	lage();
	sheet(fenster ? T("WINDOWS EINRICHTEN") : eigen ? T("EIGENES SYSTEM") : (tor ? T("PRIVAT SURFEN") : s.name.toUpperCase()) + T(" EINRICHTEN"),
		fenster ? (vonplatte ? T("Von einer Platte, auf der Windows schon installiert ist (etwa aus VirtualBox oder einer anderen VM). TPM 2.0 und Secure Boot bekommt sie wie jede Windows-VM hier.")
			: T`Von „${datei}“. TPM 2.0, Secure Boot und die Treiber richtet das Hilfsprogramm selbst ein, im Setup wählst du nur Sprache, Edition und Platte.`) : eigen ? T`Von „${datei}“.` : s.text, form);
	queueMicrotask(() => los.focus({ preventScroll: true }));
}
/* Eigenes System: ein Abbild aussuchen, vom PC oder eins, das das Hilfsprogramm schon hat */
async function eigenes() {
	const i = schnell() ? turbo.jetzt : null;
	const f = Object.assign(document.createElement("input"), { type: "file", accept: ".iso,.img,.ima,.flp,.vfd,.raw,.bin,.hdd" });
	f.onchange = async () => { const file = f.files[0]; if (file) einrichten("eigenes", { file, face: await look(file) }); };
	const waehlen = button(T("ISO oder Image aussuchen …"), () => f.click());
	if (!i?.isos.length) return f.click();
	sheet(T("EIGENES SYSTEM"), T("Von welchem Abbild soll es starten? Das hier liegt schon auf deinem PC:"), make("div", "abbilder", ...i.isos.map(n => button(n, () => einrichten("eigenes", { iso: n, face: i.xp?.[n] ? { logo: "windows", bit: i.xp[n], xp: true } : { logo: guess(n), bit: bits(n) } }), "leise"))),
		make("div", "knoepfe", waehlen, button(T("Zurück"), choose, "leise")));
}
/* Windows-ISOs, die schon beim Hilfsprogramm liegen: nach dem Namen (Win11_..., Windows 10 ..., oder wie Microsoft sie fuer
 * Firmen nennt: 26100.1742..._CLIENTCONSUMER_..., CCCOMA_...) */
const winisos = i => (i?.isos || []).filter(n => (guess(n) === "windows" || /cccoma|cpba|ccsa|client(consumer|business)|x64fre/i.test(n)) && !ALTWIN.test(n) && !i.xp?.[n] && /\.iso$/i.test(n));
/* Windows 10 und 11: das ISO laedt man selbst bei Microsoft (die Seite darf es nicht verteilen), dann geht es weiter wie bei
 * einem eigenen System, nur mit allem, was Windows braucht (einrichten("win64")). */
/* ── Die Analyse-VM anlegen: als Windows 11 Enterprise Evaluation (laedt sich selbst von Microsoft, ohne Schluessel, 90 Tage) oder
 * als Windows 11 Pro mit eigenem Schluessel (das ISO laedt man selbst bei Microsoft; aktiviert wird, bevor der saubere Stand
 * entsteht, vmturbo.py analysepro). Der Schluessel geht an das Hilfsprogramm und bleibt dort, die Seite merkt ihn sich nicht ── */
const ANALYSE_NEU = { hw: { firmware: "bios", tpm: false, bus: "sata" }, disk: 466 << 10 };   /* wie die SSD, die sie spielt (500 GB, waechst erst mit dem Inhalt) */
const PRO_AB = 17;                            /* so neu muss das Hilfsprogramm fuer Pro sein */
/* Ein Feld fuer den Product Key: tippt man ihn ohne Striche, kommen sie von selbst */
function schluesselfeld() {
	const f = Object.assign(make("input", "schluessel"), { placeholder: "XXXXX-XXXXX-XXXXX-XXXXX-XXXXX", spellcheck: false, autocomplete: "off", maxLength: 29, ariaLabel: "Product Key" });
	f.oninput = () => { f.value = (f.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 25).match(/.{1,5}/g) || []).join("-"); };
	return f;
}
const SPRACHEN_ISO = /English|French|Spanish|Italian|Polish|Dutch|Turkish|Russian|Portuguese|Brazilian|Japanese|Chinese|Korean|Arabic|Czech|Swedish|Danish|Finnish|Norwegian|Hungarian|Greek|Romanian|Ukrainian|Hebrew|Thai|Bulgarian|Croatian|Estonian|Latvian|Lithuanian|Serbian|Slovak|Slovenian/i;
/* Passt das ISO fuer Pro? null: ja, sonst warum nicht (am Namen und an der Groesse zu sehen) */
function proiso(name, bytes) {
	if (/eval|enterprise|ltsc|server/i.test(name)) return T("Das ist kein ISO mit Windows 11 Pro (Enterprise, Evaluation oder Server). Lade bei Microsoft „Windows 11 (multi-edition ISO)“.");
	if (!/German|Deutsch/i.test(name) && SPRACHEN_ISO.test(name)) return T("Das ISO ist nicht auf Deutsch (am Namen zu sehen). Die Analyse-VM richtet sich auf Deutsch ein: lade bei Microsoft die Sprache „Deutsch“.");
	if (bytes != null && bytes < 4e9) return T("Das ist zu klein für ein ISO mit Windows 11.");
	return null;
}
function analyseanlegen() {
	if (!zugestimmt()) return zustimmen(analyseanlegen);
	const i = turbo.jetzt || {}, isos = i.isos || [];
	const evalda = isos.some(f => f.startsWith("win11-enterprise-eval"));
	const vorhanden = isos.filter(f => /\.iso$/i.test(f) && /win(dows)?[ _-]?11/i.test(f) && !proiso(f));
	const kann = (i.werkzeuge || 0) >= PRO_AB;
	const schluessel = schluesselfeld();
	const isowahl = make("select", "");
	isowahl.ariaLabel = T("ISO mit Windows 11");
	for (const n of vorhanden) isowahl.append(Object.assign(make("option", "", n), { value: n }));
	isowahl.append(Object.assign(make("option", "", T("ISO von diesem PC aussuchen …")), { value: "" }));
	const datei = Object.assign(make("input", ""), { type: "file", accept: ".iso", hidden: true });
	let gewaehlt = null;
	isowahl.onchange = () => { if (!isowahl.value) datei.click(); };
	datei.onchange = () => {
		gewaehlt = datei.files[0] || gewaehlt;
		if (!gewaehlt) return;
		isowahl.querySelector("option.neu")?.remove();
		isowahl.prepend(Object.assign(make("option", "neu", T`${gewaehlt.name} (kommt auf deinen PC)`), { value: "\u0000" }));
		isowahl.value = "\u0000";
	};
	const msg = make("p", "msg", kann ? "" : T("Für Pro braucht es eine neuere Fassung des Hilfsprogramms (Neue VM, dort steht, wie es geht)."));
	msg.setAttribute("role", "status");
	const ms = Object.assign(make("a", "", "microsoft.com/software-download/windows11"), { href: "https://www.microsoft.com/de-de/software-download/windows11", target: "_blank", rel: "noopener" });
	const pro = async () => {
		const k = schluessel.value.trim(), datei = isowahl.value === "\u0000" ? gewaehlt : null, iso = datei ? null : isowahl.value;
		if (!/^[A-Z0-9]{5}(-[A-Z0-9]{5}){4}$/.test(k)) return void (msg.textContent = T("Gib deinen Product Key ein: XXXXX-XXXXX-XXXXX-XXXXX-XXXXX"));
		if (!datei && !iso) return void (msg.textContent = T("Such zuerst das ISO aus."));
		const falsch = proiso(datei ? datei.name : iso, datei ? datei.size : null);
		if (falsch) return void (msg.textContent = falsch);
		const id = newid();
		msg.textContent = T("Gibt den Schlüssel dem Hilfsprogramm …");
		const r = await turbo.analysepro({ id, was: "neu", schluessel: k });
		if (r.fehler) return void (msg.textContent = r.fehler);
		let name = iso;
		if (datei) {
			try { name = await turbo.hochladen(datei, p => { msg.textContent = T`„${datei.name}“ kommt auf deinen PC … ${p}`; }); }
			catch (e) { return void (msg.textContent = e.message); }
		}
		createfast("winanalyse", name, { logo: "windows" }, { ...ANALYSE_NEU, id, edition: "pro", name: "Windows-Analyse Pro" });
	};
	const kasten = (titel, ...k) => make("div", "kasten", make("h4", "", titel), ...k);
	const liste = (...p) => make("ul", "", ...p.map(x => make("li", "", x)));
	const zeile = (k, ...v) => make("div", "zeile", make("span", "", k), make("div", "", ...v));
	sheet(T("WINDOWS-ANALYSE"), T("Welches Windows soll sie haben? Beide richten sich ganz allein ein (etwa 25 Minuten) und sind getarnt wie ein gewöhnlicher PC."),
		make("div", "neueanalyse",
			kasten(T("Windows 11 Enterprise Evaluation"),
				liste(evalda ? T("das ISO liegt schon bereit") : T("lädt sich selbst von Microsoft (einmal 7,9 GB)"), T("ohne Schlüssel, kostet nichts"),
					T("läuft 90 Tage, dann „⋮ → Windows neu einrichten“ (geht von selbst, etwa 25 Minuten)"),
					T("Programme sehen „Evaluation“: manche Schadprogramme halten das für eine Sandbox")),
				button(T("Evaluation anlegen"), () => createfast("winanalyse", null, {}, ANALYSE_NEU))),
			kasten(T("Windows 11 Pro mit deinem Schlüssel"),
				liste(T("kein Ablaufdatum, aktiviert wie ein gewöhnlicher PC"),
					make("span", "", T("das ISO lädst du selbst: "), ms, T(" → „Windows 11 (multi-edition ISO für x64-Geräte)“, Sprache Deutsch")),
					T("ein eigener Product Key nur für diese VM: Jede Installation braucht ihre Lizenz, auch in einer VM. Der Schlüssel deines PCs passt meist nicht (an seine Hardware gebunden)."),
					make("b", "", T("In dieser VM läuft Schadsoftware, und Datendiebe lesen gern den Windows-Schlüssel aus: nimm keinen, den du anderswo brauchst."))),
				zeile("Product Key", schluessel), zeile("ISO", isowahl, datei),
				make("small", "", T("Der Schlüssel geht nur an das Hilfsprogramm auf deinem PC. Aktiviert wird, bevor sie sich den sauberen Stand merkt; über Tor klappt das manchmal nicht, dann unter ⋮ → „Windows-Lizenz …“ nochmal.")),
				Object.assign(button(T("Pro anlegen"), pro), { disabled: !kann }))),
		msg, button(T("Zurück"), choose, "leise"));
}
/* Die Analyse-VM frisch einrichten (abgelaufene Evaluation, verkorkstes Windows): ihr Windows samt sauberem Stand weg, beim
 * Einschalten installiert es sich neu. Das ISO liegt schon da, bei Pro auch der Schluessel (vmturbo.py analyseneu) */
async function neueinrichten(c) {
	if (!confirm(T`„${c.name}“ neu einrichten? Ihr Windows samt sauberem Stand wird gelöscht, dann installiert es sich frisch (etwa 25 Minuten). Die Berichte bleiben.`)) return;
	const m = on.get(c.id);
	if (m) await halt(m);
	let x = {};
	for (let k = 0; k < 20; k++) {               /* QEMU braucht nach dem Ausschalten noch einen Moment */
		x = await turbo.analyseneu(c.id);
		if (!/läuft noch/.test(x.fehler || "")) break;
		await new Promise(r => setTimeout(r, 2000));
	}
	if (x.fehler) return note(x.fehler);
	c.tor = false;
	keep(c);
	open(c);
}
/* Die Lizenz einer Pro-Analyse-VM: Stand, was Windows dazu sagt, und nochmal aktivieren (auf Wunsch mit einem anderen Schluessel) */
async function lizenzblatt(m) {
	const c = m.c, info = await turbo.frag(true), l = info?.laufen?.[c.id]?.lizenz;
	const schluessel = schluesselfeld(), msg = make("p", "msg", "");
	msg.setAttribute("role", "status");
	const stand = make("dd", "", ""), sagt = make("dd", "", ""), ende = make("dd", "", ""), wann = make("dd", "", "");
	const zeige = l => {
		stand.textContent = !l ? T("unbekannt (läuft sie?)") : l.aktiviert ? T("aktiviert ✓") : l.versuche ? T`nicht aktiviert (${l.versuche} Versuche)` : T("noch nicht aktiviert");
		sagt.textContent = l?.text || "–";
		ende.textContent = l?.ende || "–";
		wann.textContent = l?.zeit ? new Date(l.zeit * 1000).toLocaleString(ort()) : "–";
	};
	zeige(l);
	const los = async () => {
		msg.textContent = T("Aktiviert … (bis zu zwei Minuten)");
		const r = await turbo.analysepro({ id: c.id, was: "aktivieren", schluessel: schluessel.value.trim() });
		if (r.fehler) return void (msg.textContent = r.fehler);
		zeige(r.lizenz);
		msg.textContent = r.lizenz?.aktiviert ? T("Aktiviert. Sie merkt sich den sauberen Stand gleich neu, aktiviert.") : T("Nicht aktiviert. Was Windows sagt, steht oben. Über Tor geht es manchmal nicht: schalte das Netz kurz auf WAN.");
	};
	sheet(T("WINDOWS-LIZENZ"), T`„${c.name}“ ist ein Windows 11 Pro mit deinem Schlüssel.`,
		make("div", "vmdaten", make("dl", "", make("dt", "", T("Stand")), stand, make("dt", "", T("Windows sagt")), sagt, make("dt", "", T("Schlüssel")), ende, make("dt", "", T("Zuletzt versucht")), wann),
			make("h4", "", T("Nochmal aktivieren")), make("small", "", T("Mit demselben Schlüssel, oder trag hier einen anderen ein. Klappt es, merkt sie sich den sauberen Stand neu.")), make("p", "", schluessel), msg),
		Object.assign(button(T("Jetzt aktivieren"), los), { disabled: !info?.laufen?.[c.id] }), button(T("Zurück"), () => show(c.id), "leise"));
}
function windows() {
	const i = schnell() ? turbo.jetzt : null;
	if (!i) return anleitung();
	const f = Object.assign(document.createElement("input"), { type: "file", accept: ".iso" });
	f.onchange = async () => {
		const file = f.files[0];
		if (!file) return;
		const face = await look(file);
		if (face.bit === 32 || face.xp || ALTWIN.test(file.name)) { note(T("Das sieht nach einem älteren Windows aus. Das geht unter „Eigenes System …“, mit Hardware, die es kennt.")); return einrichten("eigenes", { file, face }); }
		einrichten("win64", { file, face: { ...face, logo: "windows", bit: 64 } });
	};
	const da = winisos(i), w = i.windows || {}, klein = t => make("small", "", t);
	const ms = Object.assign(make("a", "", "microsoft.com/software-download"), { href: "https://www.microsoft.com/de-de/software-download/windows11", target: "_blank", rel: "noopener" });
	sheet(T("WINDOWS"), T("Windows 10 oder 11, schnell auf deinem PC. Das ISO lädst du selbst bei Microsoft (Windows 11: Abschnitt „Datenträgerimage (ISO) herunterladen“), alles andere macht das Hilfsprogramm."),
		...(da.length ? [make("p", "", T("Das liegt schon auf deinem PC:")), make("div", "abbilder", ...da.map(n => button(n, () => einrichten("win64", { iso: n, face: { logo: "windows", bit: 64 } }), "leise")))] : []),
		make("p", "", T("Noch kein ISO? "), ms, klein(T(" Einen Product Key brauchst du erst später, ohne läuft Windows mit kleinen Einschränkungen."))),
		make("dl", "winstand", ...[
			["TPM 2.0", w.tpm ? T("ja, ein eigener Chip je VM") : w.swtpm ? T("QEMU kann keins anschließen, Windows 11 überspringt die Prüfung") : i.system === "windows" ? T("geht mit QEMU unter Windows nicht, Windows 11 überspringt die Prüfung") : T("fehlt (sudo apt install swtpm), bis dahin überspringt Windows 11 die Prüfung")],
			["Secure Boot", w.sicher ? (w.schluessel ? T("ja, mit den Schlüsseln von Microsoft") : T("ja")) : i.accel === "kvm" ? T("fehlt (sudo apt install ovmf), bis dahin überspringt Windows 11 die Prüfung") : T("geht nur mit KVM, Windows 11 überspringt die Prüfung")],
			[T("Treiber"), w.treiber ? T("virtio-win liegt bereit") : T`virtio-win kommt beim ersten Start, einmal ${i.ladbar?.virtio || 840} MB`],
			[T("Bild"), T("so groß wie das Fenster, im Vollbild wie der Monitor: der Grafiktreiber kommt beim Setup mit")],
			[T("Grafikkarte"), i.wsl || i.system === "windows" ? T("durchreichen geht nur, wo Linux selbst auf dem Rechner läuft") : T("durchreichen: beim Einrichten oder später unter Bearbeiten")],
			["CPU-Pinning", T("ja, feste Kerne, die schnellsten zuerst")]].flatMap(([k, v]) => [make("dt", "", k), make("dd", "", v)])),
		make("div", "knoepfe", button(da.length ? T("Anderes ISO aussuchen …") : T("ISO aussuchen …"), () => f.click()),
			...(i.system === "linux" && (i.werkzeuge || 0) >= 6 ? [button(T("Vorhandene Platte mit Windows …"), () => einrichten("win64", { platte: true, face: { logo: "windows", bit: 64 } }), "leise")] : []),
			...(i.libvirt ? [button(T("Aus dem Virtual Machine Manager …"), uebernehmen, "leise")] : []), button(T("Zurück"), choose, "leise")));
}
/* Was man fuer schnelle VMs braucht, Schritt fuer Schritt. Was schon da ist, bekommt einen Haken, und ist alles da, geht es
 * von selbst zurueck zur Auswahl. */
function anleitung() {
	const ua = navigator.userAgent, win = /Windows/.test(ua), mac = /Mac OS X/.test(ua), code = t => make("code", "", t), war = turbo.war();
	const z = (titel, ...k) => make("li", "", make("b", "", titel + " "), ...k);
	const qemu = z(T("QEMU installieren."), ...(win ? [T("In WSL (dort gibt es KVM, das ist am schnellsten): "), code("sudo apt install qemu-system-x86 qemu-utils ovmf swtpm"), T(" (ovmf und swtpm: Secure Boot und TPM für Windows 11) Oder QEMU für Windows von qemu.org, dann das Windows-Feature „Windows-Hypervisorplattform“ einschalten.")]
		: mac ? [code("brew install qemu")] : [code("sudo apt install qemu-system-x86 qemu-utils ovmf swtpm"), T(" (ovmf und swtpm: Secure Boot und TPM für Windows 11). Damit es schnell ist, musst du in der Gruppe kvm sein: "), code("sudo usermod -aG kvm $USER")]));
	const ein = einbefehl(win, mac);
	const hilfe = z(T("Das Hilfsprogramm holen und einrichten, ein Befehl") + (win ? T(" in PowerShell:") : T(" im Terminal:")), ...befehl(ein.alles),
		make("small", "", mac ? T(" Es nimmt nur Befehle von dieser Seite an. Auf dem Mac startet es noch nicht von selbst, dann wieder: ") + ein.start
			: T(" Fragt einmal nach deinem Einverständnis, startet es gleich und ab jetzt mit dem PC. Es nimmt nur Befehle von dieser Seite an. Neue Fassung: derselbe Befehl. Rückgängig: --entfernen")));
	const selbst = z(T("Im Browser einmal erlauben."), T`Sobald es läuft, fragt dein Browser links neben der Adresse, ob diese Seite auf ${/Firefox/.test(ua) ? T("Geräte im lokalen Netzwerk") : T("Programme auf deinem Gerät")} zugreifen darf: „Zulassen“.`);
	const stand = make("p", "msg", T("Sehe nach …")), liste = make("ol", "schritte", qemu, hilfe, selbst);
	stand.setAttribute("role", "status");
	localStorage.setItem("glappaNetz", "1");
	const zeige = async i => {
		const nicht = !i && await darf();
		qemu.classList.toggle("da", i ? !i.fehlt : !!war);
		hilfe.classList.toggle("da", !!i);
		stand.textContent = i && !i.fehlt ? T("Alles da.") : i ? i.hinweis : (war ? T("QEMU ist installiert, das Hilfsprogramm läuft noch nicht. ") : T("Noch antwortet kein Hilfsprogramm. ")) + (nicht || T("Sobald es läuft, geht es hier weiter."));
		if (i && !i.fehlt) choose();
	};
	sheet(T("SCHNELLE VMS"), T("Ein Browser darf die Virtualisierung deines Prozessors nicht benutzen, darum sind VMs darin langsam. Ein kleines Programm auf deinem PC darf es: Dann laufen echte 64-Bit-Systeme mit allen Kernen fast so schnell wie dein PC."),
		liste, stand, make("div", "knoepfe", button(T("Nochmal prüfen"), async () => { stand.textContent = T("Sehe nach …"); zeige(await turbo.frag(true)); }), button(T("Zurück"), choose, "leise")));
	warten(liste, i => zeige(i));
}
/* Steht im Prompt: user@glappa-2. So weiss man, in welcher VM man gerade tippt. */
const hostname = c => c.name.toLowerCase().replace(" (32-bit)", "").replace(/ \((\d+)-bit\)/, " $1").replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
	.replace(/^glappa-linux/, "glappa").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40) || "glappa";

/* Archiv von Ubuntu/Debian holen, pruefen und hier entpacken (viel schneller als in der VM) */
async function fetchroot(m, sys, gone) {
	const r = await fetch(sys.root).catch(() => null);
	if (!r || !r.ok) throw new Error(sys.name + T(" lässt sich gerade nicht laden. Später nochmal versuchen."));
	const size = +r.headers.get("Content-Length") || 28e6, parts = [], rd = r.body.getReader();
	for (let n = 0, x; !(x = await rd.read()).done;) {
		if (gone()) return rd.cancel();
		parts.push(x.value);
		n += x.value.length;
		card(m, T`Lade ${sys.name} … ${Math.min(100, Math.round(n / size * 100))} %`);
	}
	const z = await new Blob(parts).arrayBuffer();
	const sum = [...new Uint8Array(await crypto.subtle.digest("SHA-256", z))].map(b => b.toString(16).padStart(2, "0")).join("");
	if (sum !== sys.sha) throw new Error(T("Die Prüfsumme von ") + sys.name + T(" stimmt nicht, es wurde nichts installiert."));
	return new Uint8Array(await new Response(new Blob([z]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
}

/* ── Eigenes System im Browser: ISO ins CD-Laufwerk, Diskette ins A:, alles andere auf die Platte ──
 * insert: in diese VM einlegen. einlegen: file in VM c, ohne c wird eine neue daraus (neu: was man beim Einrichten wollte) */
function insert(password, c) {
	const f = document.createElement("input");
	f.type = "file";
	f.onchange = async () => {
		const file = f.files[0];
		if (!file) return;
		if (!c) return einrichten("eigenes", { file, face: await look(file) });
		if (bits(file.name) !== 64) return einlegen(file, {}, c);
		only32(file.name, [T("Als neue VM auf deinem PC"), async () => einrichten("eigenes", { file, face: await look(file) })],
			[T("Andere Datei"), () => insert(password, c)], [T("Trotzdem im Browser versuchen"), () => einlegen(file, {}, c)], [T("Zurück"), () => show(null)]);
	};
	f.click();
}
const scheiben = new Map();                   /* id -> { cdrom, fda }: CDs der VMs, die nichts speichern */
async function einlegen(file, neu, c, password) {
	const cd = /\.iso$/i.test(file.name), floppy = !cd && file.size <= 2949120;
	if (!cd && !floppy) c = null;             /* ein Abbild einer Platte ist immer eine neue VM */
	if (c && on.has(c.id)) await stop(on.get(c.id));
	const name = neu.name || file.name.replace(/\.[^.]*$/, "").slice(0, 24), fresh = !c, face = await look(file);
	delete face.bit;
	c ||= { id: newid(), name: newname(name), os: "eigenes", disk: cd || floppy ? DISK : Math.ceil(file.size / 1048576), ...(neu.mem && { mem: neu.mem }), ...(neu.fluechtig && (cd || floppy) && { fluechtig: true }) };
	if (fresh || face.bild || face.logo !== "cd") { delete c.bild; Object.assign(c, face); }
	if (c.fluechtig) { scheiben.set(c.id, { [cd ? "cdrom" : "fda"]: file }); keep(c); return open(c); }
	if (password && fresh) await lockdisk(c, password);
	const d = await UserDisk.open(c.id, c.disk, keys.get(c.id));
	if (!d.db) return sheet(T("NEUE VM"), T("Der Browser gibt den Speicher nicht her (privates Fenster?)."));
	try {
		if (cd || floppy) await done(d.store("readwrite", "cd").put(file, cd ? "cdrom" : "fda"));
		else for (let at = 0; at < file.size; at += 4 << 20) {
			sheet(T("NEUE VM"), T`Kopiere ${file.name} auf die Platte … ${Math.round(at / file.size * 100)} %`);
			const b = new Uint8Array(await file.slice(at, at + (4 << 20)).arrayBuffer()), blocks = [];
			for (let i = 0; i < b.length; i += BS) {
				const v = new Uint8Array(BS);
				v.set(b.subarray(i, i + BS));
				blocks.push([(at + i) / BS, v]);
			}
			await d.write(blocks);
		}
		d.close();
		keep(c);
		open(c);
	} catch (e) {
		if (fresh) await d.wipe();
		sheet(T("NEUE VM"), T("Das hat nicht geklappt: Der Browser-Speicher ist wohl voll."), button(T("Zurück"), choose));
	}
}
/* Laeuft das Hilfsprogramm mit QEMU? Dann gibt es die schnellen VMs (turbo.js). */
const schnell = () => turbo.jetzt && !turbo.jetzt.fehlt;
const only32 = (name, ...btns) => sheet(T("64 BIT"), T`„${name}“ ist ein 64-Bit-System. Der Emulator im Browser kann nur 32 Bit, hier startet es nicht. `
	+ (schnell() ? T("Auf deinem PC läuft es aber, schnell und mit allen Kernen: Es wird dorthin kopiert und startet als schnelle VM.")
		: T("Auf deinem PC liefe es schnell und mit allen Kernen, dafür braucht es ein kleines Programm (Schnelle VMs einrichten). Im Browser gehen nur Fassungen für i386 bis i686.")),
	...btns.map(b => button(...b)));
async function startown(m, hw) {
	const d = m.desk, da = scheiben.get(m.c.id), [cd, fda] = da ? [da.cdrom, da.fda] : await Promise.all(["cdrom", "fda"].map(n => done(m.disk.store("readonly", "cd").get(n)))), disc = cd || fda;
	if (on.get(m.c.id) !== m) return;
	d.box.classList.add("own");
	d.title = m.title = m.c.name + (disc ? " (" + disc.name + ")" : "");
	card(m, T`Diese VM hat keine Shell, nur ihren Bildschirm. Er ist oben auf der ${m.home + 1}.`, [T("Anzeigen"), () => view(1 << m.home)]);
	m.emu = new V86({ ...hw, hda: m.disk,
		...(cd && { cdrom: { buffer: cd, async: true } }), ...(fda && { fda: { buffer: await fda.arrayBuffer() } }),
		boot_order: cd ? 0x123 : fda ? 0x321 : 0x312 });
	m.emu.add_listener("screen-set-size", () => setTimeout(d.refit, 0));
	m.emu.add_listener("emulator-ready", () => {
		rechenzeit(m);
		const mx = m.emu.speaker_adapter?.mixer;   /* v86 spielt seinen Ton (Sound Blaster 16) selbst ab, hier nur der Regler */
		if (mx) m.ton = fremd(m.c.id, m.c.name, v => { mx.gain_left = mx.gain_right = v; mx.update(); });
		m.emu.keyboard_set_enabled(sel === d);
		if (m.lan) m.lan.attach(m.emu.network_adapter); else fixnet(m.emu.network_adapter);
		kabel(m, m.emu.network_adapter);
	});
	/* Systeme ohne VMware-Maus brauchen den eingefangenen Zeiger. Esc gibt ihn frei. */
	m.emu.add_listener("vmware-absolute-mouse", on => m.abs = on);
	d.box.addEventListener("click", () => { if (!m.abs) m.emu.lock_mouse(); });
	/* Steht es nicht im Namen, sagt es der Bildschirm */
	const peek = setInterval(async () => {
		if (on.get(m.c.id) !== m) return clearInterval(peek);
		const s = m.emu.screen_adapter.get_text_screen().join(" ");
		if (!/x86-64 CPU|support long mode|64-bit (kernel|cpu|processor)/i.test(s)) return;
		clearInterval(peek);
		await stop(m);
		only32(disc ? disc.name : m.c.name, [T("Andere Datei"), () => insert("", m.c)], [T("Diese VM löschen"), () => remove(m.c)], [T("Zurück"), () => show(null)]);
	}, 2000);
	m.disk.show();
	m.isup();
	opendesk(m);
	if (seen() & 1 << m.home) focus(d);
}
/* Faengt eine VM den Zeiger ein, duerfen die anderen ihn nicht mitbekommen */
document.addEventListener("pointerlockchange", () => { for (const m of on.values()) m.emu?.mouse_set_enabled(!document.pointerLockElement || sel === m.desk); });
async function eject(c) {
	if (on.has(c.id)) await stop(on.get(c.id));
	const d = await UserDisk.open(c.id);
	await done(d.store("readwrite", "cd").clear());
	d.close();
	open(c);
}

/* ── Noch eine Shell, wie Alt+Umschalt+Enter bei dwm: neben dem, was gerade zu sehen ist.
 * v86 hat vier Konsolen, hvc0 ist die Shell im Reiter der Uebersicht. ── */
const SHELLS = 4;
async function addshell(m) {
	await m.up;
	if (on.get(m.c.id) !== m) return;
	const n = [1, 2, 3].find(n => !m.shells[n]);
	if (!n) return note(T("Mehr als 4 Shells gehen nicht, auf dem Desktop aber beliebig viele"));
	const title = T`Shell ${n + 1} (${m.c.name})`;
	const s = m.shells[n] = { name: "vm-shell", title, m, el: document.createElement("div"),
		focus: () => { setcur(m.c); s.term?.focus(); },
		kill: () => ctl(m, "aus " + n),
		end() { delete m.shells[n]; s.term?.close(); unmanage(s); s.el.remove(); } };
	manage(s);
	const t = await st(s.el, { data: x => m.emu.bus.send(`virtio-console${n}-input-bytes`, new TextEncoder().encode(x)),
		size: (w, h) => m.emu.bus.send(`virtio-console${n}-resize`, [w, h]), title: x => settitle(s, x || title) });
	if (m.shells[n] !== s) return t.close();
	s.term = t;
	ctl(m, "shell " + n);
	setTimeout(() => t.resend(), 500);
	if (sel === s) focus(s);
}
apps["add-shell"] = () => {
	const c = cur(), m = live();
	if (!c) return show(null);
	if (m?.kann && m.ready) return apps["terminal"]();
	if (m?.ready && kern(c)) return alpstart(m, "foot", FOOT + "exec foot");
	if (c.os === "eigenes" || systems[c.os].engine || !m) return open(c);   /* die erste Shell ist der Reiter in der Uebersicht */
	return addshell(m);
};

/* Aufloesung des Desktops: passt 1:1 ins ganze Fenster */
function mode() {
	const s = document.getElementById("screen"), fit = (x, a, b) => Math.max(a, Math.min(b, x)) & ~7;
	return fit(s.clientWidth - 4, 640, 1600) + "x" + fit(s.clientHeight - 4, 480, 1200);
}

function wire(m) {
	const dec = new TextDecoder();
	let line = "";
	m.emu.add_listener("virtio-console0-output-bytes", b => m.term.write(dec.decode(b, { stream: true })));
	for (let n = 1; n < SHELLS; n++) m.emu.add_listener(`virtio-console${n}-output-bytes`, b => m.shells[n]?.term?.write(b));
	m.emu.add_listener("serial0-output-byte", b => {
		if (b !== 10) { line += String.fromCharCode(b); return; }
		const [cmd, ...rest] = line.trim().split(" ");
		line = "";
		heard(m, cmd, rest.join(" "));
	});
	m.emu.add_listener("screen-set-size", () => setTimeout(m.desk.refit, 0));
	/* Tasten nur, wenn der Desktop den Fokus hat */
	m.emu.add_listener("emulator-ready", () => {
		rechenzeit(m);
		m.emu.keyboard_set_enabled(sel === m.desk);
		m.term.resend();
		if (m.lan) m.lan.attach(m.emu.network_adapter); else fixnet(m.emu.network_adapter);
		kabel(m, m.emu.network_adapter);
	});
}

/* Eine Datei fuer die VM holen, auch ueber eine wacklige Leitung: Bricht sie ab oder kommt 15 s nichts, geht es an derselben Stelle
 * weiter (Range), hoechstens fuenfmal ohne Fortschritt. apk und apt versuchen es selbst kein zweites Mal: Ein einziges Paket, das so
 * fehlte, und Firefox startete nicht. Von Anfang an nichts: Beim Paketspiegel dieser Seite lohnt Warten, bei fremden Adressen
 * heisst es meist, dass sie der Browser nicht laesst, dann wirft es gleich, und v86 meldet der VM den Fehler. */
async function holfest(url, opts) {
	const get = !opts.method || /^get$/i.test(opts.method), kopf = new Headers(opts.headers), hier = new URL(url, location).host === location.host;
	let da = 0, versuch = 0, stopp, uhr;
	const geduld = () => get && versuch < (da || hier ? 5 : 0);
	const wach = () => { clearTimeout(uhr); if (get) uhr = setTimeout(() => stopp.abort(), 15000); }, ruhe = () => clearTimeout(uhr);
	const pause = () => new Promise(r => setTimeout(r, 300 * 2 ** versuch));
	const frag = async () => {
		for (;; versuch++) try {
			stopp = new AbortController();
			wach();
			const h = new Headers(kopf);
			if (da) h.set("range", `bytes=${da}-`);
			/* Ohne Cookies und Herkunft, und nichts davon im Cache des Browsers */
			const r = await fetch(url, { ...opts, headers: h, signal: stopp.signal, credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store" });
			if (geduld() && (r.status === 429 || r.status >= 500) || da && r.status !== 206) throw new Error("HTTP " + r.status);
			return r;
		} catch (e) {
			ruhe();
			if (!geduld()) throw e;
			await pause();
		}
	};
	const r = await frag(), n = +r.headers.get("content-length");
	let leser = r.body?.getReader();
	/* Laenge unbekannt (gepackt oder am Stueck) oder nichts Ganzes: erst alles holen, dann weitergeben, abgerissen von vorn */
	if (!get || r.status !== 200 || !n || !leser || r.headers.get("content-encoding") || kopf.has("range")) for (;;) try {
		const teile = [];
		for (let x; leser && !(x = await leser.read()).done;) { teile.push(x.value); wach(); }
		ruhe();
		return { r, b: await new Blob(teile).arrayBuffer() };
	} catch (e) {
		ruhe();
		if (!get || ++versuch >= 5) throw e;
		await pause();
		leser = (await frag()).body?.getReader();
	}
	return { r, n, body: new ReadableStream({
		async pull(raus) {
			for (;;) try {
				wach();
				const { value, done } = await leser.read();
				ruhe();
				if (value) { da += value.length; versuch = 0; raus.enqueue(value); }
				if (da >= n) return raus.close();
				if (done) throw new Error("abgerissen");
				return;
			} catch {
				ruhe();
				if (++versuch > 5) return raus.close();   /* zu kurz, das merkt das Programm in der VM */
				await pause();
				try { leser = (await frag()).body.getReader(); } catch { return raus.close(); }
			}
		},
		cancel() { ruhe(); stopp.abort(); },
	}) };
}
/* v86 streicht Content-Length aus den Antworten, apt haelt sie dann fuer leer. Also die Laenge wieder dazuschreiben. */
function fixnet(net) {
	const head = net.form_response_head.bind(net);
	net.fetch = async (url, opts) => {
		const { r, n, b, body } = await holfest(url, opts), h = new Headers(r.headers);
		h.set("x-length", n ?? b.byteLength);
		return { status: r.status, statusText: r.statusText, headers: h, redirected: r.redirected, url: r.url, body, arrayBuffer: async () => b };
	};
	net.form_response_head = (code, text, h) =>
		new TextEncoder().encode(new TextDecoder().decode(head(code, text, h)).replace("\r\nx-length:", "\r\ncontent-length:"));
}

/* libv86.js laden, einmal fuer alle VMs. Dabei kommt auch das Netz von v86 heraus (sein
 * FetchNetworkAdapter: Router, DHCP, DNS, TCP und HTTP ueber den Browser), das v86 sonst nicht
 * nach aussen gibt: Linux 64 Bit (QEMU) haengt sich daran. Heisst es in einer neuen Fassung von
 * v86 anders, laeuft alles weiter wie bisher, nur die 64-Bit-VM hat dann kein Netz. */
let lib;
function v86() {
	return lib ??= (async () => {
		const src = await fetch("term/v86/libv86.js").then(r => { if (!r.ok) throw new Error(T("libv86.js lädt nicht")); return r.text(); });
		const name = /"fetch"===\w+\?this\.network_adapter=new (\w+)\(/.exec(src)?.[1], end = src.lastIndexOf("}).call(this);");
		const url = URL.createObjectURL(new Blob([name && end > 0 ? src.slice(0, end) + `self.V86Netz=${name};` + src.slice(end) : src], { type: "text/javascript" }));
		await load(url).finally(() => URL.revokeObjectURL(url));
	})().catch(e => { lib = null; throw e; });
}

/* ── Netz fuer Linux 64 Bit: dasselbe wie bei den 32-Bit-VMs ──
 * QEMU reicht die rohen Rahmen seiner Netzwerkkarte heraus (qemu/vm64.js), hier nimmt sie das Netz
 * von v86 an wie von seiner eigenen Karte. Dazwischen haengt ein Bus wie der von v86. Laeuft auf
 * dem PC vmnetz.py, geht TCP ueberall hin, sonst nur HTTP ueber den Browser (fixnet). */
const MAC = "52:54:00:12:34:56";
function bus() {
	const end = () => ({ listeners: {}, pair: null,
		register(name, fn, self) { (this.listeners[name] ||= []).push({ fn, this_value: self }); },
		unregister(name, fn) { this.listeners[name] = (this.listeners[name] || []).filter(l => l.fn !== fn); },
		send(name, data) { for (const l of this.pair.listeners[name] || []) l.fn.call(l.this_value, data); },
		send_async(name, data) { setTimeout(() => this.send(name, data), 0); } });
	const a = end(), b = end();
	a.pair = b; b.pair = a;
	return [a, b];
}
async function net64(m) {
	if (!await v86().then(() => self.V86Netz, () => null)) return null;
	m.lan = await plug(text => { m.netz = text; if (live() === m) bar(); });
	if (on.get(m.c.id) !== m) { m.lan?.close(); m.lan = null; return null; }
	const [router, nic] = bus(), net = new self.V86Netz(router, { ...m.lan?.device });
	nic.register("net0-receive", b => { if (on.get(m.c.id) === m) m.q.netz(b); });
	nic.send("net0-mac", MAC);
	if (m.lan) m.lan.attach(net); else fixnet(net);
	kabel(m, net);
	return nic;
}

/* Was /etc/glappa/ctl sagt */
async function heard(m, cmd, rest) {
	if (on.get(m.c.id) !== m) return;
	if (cmd === "ready") {
		m.ready = true;
		leer.fill();
		m.term.resend();
		m.disk.show();
		m.isup();
		watch();
		if (m.lanline) ctl(m, "lan " + m.lanline);
		setTimeout(() => m.base.rest().catch(() => {}), 8000);   /* Rest nachladen, dann geht es offline */
	} else if (cmd === "shell") {             /* gleich steht der Prompt */
		m.shell = true;
		setTimeout(() => m.queue.splice(0).forEach(l => type(m, l)), 800);
	} else if (cmd === "gui") {
		if (rest === "start") ctl(m, "x");    /* startx ohne root: den Rest macht ctl */
		else { if (!m.desk.list.length) m.home = jetzt(); if (m.x) opendesk(m); view(1 << m.home); }
	} else if (cmd === "desktop") opendesk(m);
	else if (cmd === "desk") desks(m, rest);
	else if (cmd === "lage") { m.desk.lage = rest.split(" "); if (m.legt) ausschnitt(m); }
	else if (cmd === "ports") m.lan?.ports(rest.split(" ").filter(Boolean).map(Number));
	else if (cmd === "fehler") { if (m.starting) failed(m, rest); }
	else if (cmd === "zu") closetab(m);
	else if (cmd === "stat") stats(m, rest);
	else if (cmd === "neu") addshell(m);
	else if (cmd === "ende") m.shells[rest]?.end();
	else if (cmd === "get") save(await m.emu.read_file("/" + rest), rest);
	else if (cmd === "bye") halt(m);
	else m.waits = m.waits.filter(w => w[0] !== cmd || w[1]());
}
/* ── Anzeige unter der Shell, wie bei TermDeck: Name, CPU mit Verlauf, RAM, Netz, Laufzeit, Platte.
 * Die Werte schickt die VM selbst (/etc/glappa/stat), alle 2 Sekunden und nur, solange man
 * ihren Reiter sieht, sonst kostete das Messen Rechenzeit fuer nichts. ── */
function infobar(m) {
	const cell = (cls, title, text = "") => Object.assign(make("span", cls, text), { title });
	const u = m.ui = { hist: [], last: null,
		host: cell("host", T("Benutzer und Rechnername")), cpu: make("b", "", "  –"), ram: cell("ram", T("Arbeitsspeicher: belegt / gesamt"), "RAM –"),
		down: cell("ab", T("Netz: empfangen"), "↓ –"), up: cell("auf", T("Netz: gesendet"), "↑ –"), time: cell("zeit", T("Läuft seit"), "◷ –"),
		disk: cell("platte", T("Platte: belegt"), "/: –"), graph: Object.assign(document.createElement("canvas"), { width: 64, height: 14 }) };
	u.host.append(logo(m.c), make("b", "", "user@" + hostname(m.c)));
	m.info.replaceChildren(u.host, Object.assign(make("span", "cpu", "CPU", u.cpu, u.graph), { title: T("Prozessor, die letzte Minute") }), u.ram, u.down, u.up, u.time, u.disk);
	/* Zu schmal fuer alles? Dann schieben: Mausrad, Ziehen mit der Maus, Wischen. Die Raender zeigen, wo noch etwas kommt. */
	const el = m.info, more = () => el.scrollWidth > el.clientWidth + 1;
	u.edge = () => { el.classList.toggle("links", el.scrollLeft > 1); el.classList.toggle("rechts", el.scrollLeft + el.clientWidth < el.scrollWidth - 1); };
	el.addEventListener("scroll", u.edge, { passive: true });
	new ResizeObserver(u.edge).observe(el);
	el.addEventListener("wheel", e => {
		const d = (Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY) * (e.deltaMode === 1 ? 16 : 1);
		if (!d || !more()) return;
		el.scrollLeft += d;
		e.preventDefault();
	}, { passive: false });
	let drag = null;
	el.addEventListener("pointerdown", e => {
		if (e.button || e.pointerType === "touch" || !more()) return;
		drag = { x: e.clientX, at: el.scrollLeft };
		el.setPointerCapture(e.pointerId);
		el.classList.add("zieht");
	});
	el.addEventListener("pointermove", e => { if (drag) el.scrollLeft = drag.at - (e.clientX - drag.x); });
	const los = () => { drag = null; el.classList.remove("zieht"); };
	el.addEventListener("pointerup", los);
	el.addEventListener("pointercancel", los);
}
const zahl = (n, d = 0) => n.toLocaleString(ort(), { minimumFractionDigits: d, maximumFractionDigits: d });
const groesse = kb => kb >= 1048576 ? zahl(kb / 1048576, 2) + " GB" : zahl(kb / 1024) + " MB";
const rate = b => zahl(b / 1048576, 2) + " MB/s";
const dauer = s => s < 60 ? zahl(s) + " s" : s < 3600 ? zahl(s / 60) + " min" : s < 86400 ? zahl(s / 3600) + T(" Std") : zahl(s / 86400) + T(" Tage");
function stats(m, line) {
	const u = m.ui, [busy, all, used, total, rx, tx, up, du, dt] = line.split(" ").map(Number), host = line.split(" ").slice(9).join(" ");
	if (!u || !(all > 0)) return;
	const now = performance.now(), p = u.last;
	u.last = { busy, all, rx, tx, now };
	if (host) u.host.lastChild.textContent = "user@" + host;
	u.ram.textContent = `RAM ${groesse(used)} / ${groesse(total)}`;
	u.time.textContent = "◷ " + dauer(Math.floor(up));
	u.disk.textContent = "/: " + Math.round(du / dt * 100) + " %";
	if (!p) return;
	const t = (now - p.now) / 1000, cpu = Math.max(0, Math.min(100, Math.round((busy - p.busy) / Math.max(1, all - p.all) * 100)));
	u.cpu.textContent = String(cpu).padStart(3) + " %";
	m.mess = { cpu, ram: Math.round(used / 1024), seit: Math.floor(up) };
	if (page === null) zahlen(m.c);
	u.down.textContent = "↓ " + rate(Math.max(0, rx - p.rx) / t);
	u.up.textContent = "↑ " + rate(Math.max(0, tx - p.tx) / t);
	u.edge();                                 /* Texte sind breiter oder schmaler geworden */
	u.hist.push(cpu);
	if (u.hist.length > 30) u.hist.shift();
	const g = u.graph.getContext("2d"), w = u.graph.width, h = u.graph.height;
	g.clearRect(0, 0, w, h);
	g.fillStyle = "#00ff00";
	u.hist.forEach((v, i) => { const y = Math.round(v / 100 * (h - 1)); g.fillRect(w - (u.hist.length - i) * 2, h - 1 - y, 2, y + 1); });
}
/* Messen nur, solange der Reiter der VM zu sehen ist */
function watch() {
	for (const m of on.values()) {
		const want = !!(m.ready && m.ui && win && !win.el.hidden && (page === m.c.id || page === null) && !document.hidden);
		if (want === !!m.stat) continue;
		m.stat = want;
		if (m.ui) m.ui.last = null;       /* neu anfangen, sonst stimmen die Unterschiede nicht */
		ctl(m, "stat " + (want ? 1 : 0));
	}
}
document.addEventListener("visibilitychange", () => watch());

/* exit in der ersten Shell schliesst ihren Reiter. Hat die VM sonst nichts mehr offen (kein
 * Fenster, keine weitere Shell), geht sie ganz aus, wie wenn man das letzte Fenster schliesst. */
function closetab(m) {
	m.shell = false;
	if (!m.desk.list.length && !m.shells.some(Boolean) && !(m.x && !systems[m.os].dwm)) return stop(m);
	m.zu = true;
	m.el.hidden = true;
	if (page === m.c.id) show(null, true); else draw();
	note(T`Die Shell von „${m.c.name}“ ist zu, ihre Fenster laufen weiter. In der VM-Übersicht (Rechtsklick auf den Hintergrund) öffnet ein Klick sie wieder.`);
}
/* Zeile an ctl, auf Wunsch die Antwort abwarten */
function ctl(m, line, answer) {
	if (m.draht) m.draht.sag(line);
	if (!m.emu) return Promise.resolve();    /* Linux 64 Bit (QEMU) hat keinen Draht zu ctl */
	m.emu.serial0_send(line + "\n");
	return answer && Promise.race([new Promise(r => m.waits.push([answer, r])), new Promise(r => setTimeout(r, 4000))]);
}
const type = (m, s) => m.rfb !== undefined ? null : m.q ? m.q.tippe(s) : m.emu.bus.send("virtio-console0-input-bytes", new TextEncoder().encode(s));
/* Zeile in die Shell tippen, sobald es eine gibt */
function enter(m, line, end = "\r") {
	if (m.shell) type(m, line + end);
	else if (m.os !== "eigenes") m.queue.push(line + end);
}
/* fuer den Helfer: Befehl nur hinschreiben, Enter drueckt der Besucher */
export const system = () => cur()?.os || "";
let later = "";                               /* wartet, bis man sich eine VM ausgesucht hat */
export function put(line) {
	later = "\x15" + line.replace(/[\x00-\x1f\x7f]/g, "");   /* Strg+U leert die Zeile. Ohne Steuerzeichen, sonst koennte ein Zeilenende den Befehl starten. */
	const c = cur();
	if (c && (turbine(c) || fern(c))) {       /* dort tippt nur die echte Tastatur: kopieren, einfuegen macht der Mensch */
		later = "";
		if (on.has(c.id)) show(c.id);
		return navigator.clipboard.writeText(line).then(() => note(T`Kopiert. In „${c.name}“ fügt Strg+Umschalt+V es in die Shell ein.`),
			() => note(T`Gib in „${c.name}“ selbst ein: ${line}`));
	}
	if (c && c.os !== "eigenes") open(c);
	else if (all.some(c => c.os !== "eigenes")) { show(null); note(T("In welche VM soll der Befehl? Klick sie an.")); }
	else choose();
}

/* ── Ausschalten ── */
async function halt(m) {
	const { c } = m;
	if (on.get(c.id) !== m) return ending.get(c.id);
	on.delete(c.id);
	if (m.pc) raus();
	keys.delete(c.id);
	clearTimeout(m.waiting);
	clearTimeout(m.ende);
	if (m.locked) m.locked();                 /* wartet nicht mehr aufs Passwort */
	m.locked = null;
	if (m.starting) status("desk", "");
	if (m.term) m.term.close();
	m.ton?.zu();
	m.draht?.zu();
	if (m.desk) { unmanage(m.desk); m.desk.el.remove(); }
	m.shells.forEach(s => s.end());
	gestartet(m);
	m.welt?.zu?.();
	if (m.q || m.rfb !== undefined) m.el.hidden = true; else m.el.remove();   /* QEMU schreibt erst noch die Platte fertig */
	beschrifte();
	if (c.fluechtig) forget(c);
	if (page === c.id) show(null, true);
	changed();
	draw();
	bar();
	werte();
	leer.fill();
	const end = (async () => {
		if (fern(c)) {
			m.rfb?.disconnect();
			m.leitung?.zu();
			if (!m.istaus) await server.aus().catch(() => {});
			m.el.remove();
		}
		else if (m.rfb !== undefined) {          /* schnelle VM: wie der Ein-Aus-Knopf am PC */
			m.rfb?.disconnect();
			await turbo.schick("stopp", { id: c.id, ...((kiosk(c) || m.hart) && { hart: true }) });   /* in der fluechtigen anonymen gibt es nichts zu sichern, "Sofort aus" zieht den Stecker */
			m.el.remove();
			if (privat(c)) geheimnisse.delete(c.id);   /* die anonyme fragt jedes Mal */
			setTimeout(() => turbo.frag().then(() => all.forEach(zahlen)), 5000);   /* bis dahin ist sie heruntergefahren */
		}
		if (m.q) {
			const mb = await m.q.stop().catch(() => 0);
			m.el.remove();
			if (mb && !c.fluechtig) { c.mb = mb; keep(c); }
		}
		if (m.emu) {
			m.emu.keyboard_set_enabled(false);
			await m.emu.stop();
			await m.disk.flush();
			await m.emu.destroy();
			if (m.disk.db && !c.fluechtig) { await m.disk.zaehle(); c.mb = m.disk.mb; keep(c); }
		}
		if (m.disk) m.disk.close();
		if (m.lan) m.lan.close();
		if (m.unlock) m.unlock();
		ending.delete(c.id);
		draw();
	})();
	ending.set(c.id, end);
	return end;
}
async function stop(m) {
	if (m.ready) await ctl(m, "sync", "synced");
	await halt(m);
}
document.addEventListener("visibilitychange", () => { if (document.hidden) for (const m of on.values()) if (m.ready) ctl(m, "sync", "synced"); });

/* ── Bildschirm einer VM: der VGA-Schirm, darauf laeuft das echte dwm ── */
function makedesk(m) {
	const el = document.createElement("div"), box = document.createElement("div");
	box.className = "vga";
	box.append(document.createElement("div"), document.createElement("canvas"));
	box.lastChild.style.display = "none";
	el.append(box);
	el.tabIndex = -1;
	const last = 8;                           /* sein dwm hat neun Tags, das sind die Desktops hier */
	m.ab = 0;
	const d = m.desk = { name: "vm-desktop", title: m.c.name, vm: m.c, m, el, box, grab: true, list: [], active: 0, now: 0, want: null,
		focus() { setcur(m.c); el.focus(); m.emu?.keyboard_set_enabled(true); },
		/* Alt, Strg und Umschalt loslassen, sonst klemmen sie nach Alt+Ziffer in der VM */
		blur() { if (on.get(m.c.id) === m && m.emu) { m.emu.keyboard_send_scancodes([0xB8, 0x9D, 0xAA, 0xB6]); m.emu.keyboard_set_enabled(false); } },
		kill: () => stop(m) };
	glass(m, d, () => d.now);
	new ResizeObserver(() => fitx(m)).observe(el);
	/* Laesst man die Maustaste ausserhalb los, wuerde sie in der VM klemmen */
	box.addEventListener("pointerdown", () => m.held = true);
	ganz(m);
	if (systems[m.os].dwm) fenster(m, last);  /* sonst: eigene Leiste, liegt ganz auf einem Tag */
}
/* In der Leiste steht bei jedem Desktop, welche VM dort zu Hause ist */
function beschrifte() {
	for (let i = 0; i < 9; i++) {
		const [m, ...mehr] = [...on.values()].filter(m => m.emu ? m.desk?.list?.some(w => w.i === i) : m.home === i);
		nametag(i, m && m.c.name + (mehr.length ? " +" + mehr.length : ""), m && (() => logo(m.c)));
	}
	localStorage.glappaOrte = JSON.stringify(Object.fromEntries([...on.values()].map(m => [m.c.id, m.home])));
}
/* Was auf dem PC noch laeuft, holt sich die Seite nach F5 zurueck, dorthin, wo es war. Hat ein anderer Tab die
 * VM, bleibt sie dort. */
async function zurueck(orte) {
	const [i, s] = await Promise.all([pcfrag(), all.some(fern) && server.frag()]), weg = new Set((await navigator.locks?.query())?.held.map(l => l.name));
	for (const c of all) if ((fern(c) ? s?.an : i?.laufen?.[c.id] && !i.laufen[c.id].geht) && !on.has(c.id) && !weg.has("glappa-vm-" + c.id)) start(c, orte[c.id]);
}
setTimeout(zurueck, 0, JSON.parse(localStorage.glappaOrte || "{}"));
/* Der Bildschirm liegt als Ganzes auf einem Desktop */
function ganz(m) {
	const d = m.desk;
	d.holds = i => i === m.home;
	d.where = () => 1 << m.home;
	d.options = () => menu(m.c);
	d.move = (id, ui) => {                    /* der ganze Bildschirm zieht um */
		m.home = Math.log2(ui);
		beschrifte();
		changed();
		draw();
	};
}
/* Das dwm im Glappa-Linux hat keine Leiste, seine Tags SIND die hier (desktops.h): von m.ab bis last. Neue Fenster kommen auf den Tag der VM, von dort kann man sie auf andere ziehen. Wo
 * keins liegt, ist der Sternenhimmel der Seite zu sehen. */
function fenster(m, last) {
	const d = m.desk, ab = m.ab ??= 1;
	d.wins = i => d.list.filter(w => w.i === i).map(w => ({ ...w, active: w.id === d.active }));
	d.holds = i => !m.emu && i === m.home || d.wins(i).length > 0;   /* die im Browser nur, wo sie Fenster hat */
	d.bis = last;
	d.where = () => {
		let t = 0;
		for (let i = ab; i <= last; i++) if (d.holds(i)) t |= 1 << i;
		return t;
	};
	/* dwm zeigt in der VM immer den Tag, den man hier ansieht. Wartet ein Programm auf sein
	 * erstes Fenster, bleibt es bei dessen Tag, sonst ginge es woanders auf. */
	d.turn = i => { if (d.now !== i && m.x) { d.now = i; d.refit(); ctl(m, "wm tag " + i); } };
	d.on = ui => { d.turn(Math.log2(ui & -ui) - ab); werte(); };
	d.off = () => { d.turn(d.want ?? (m.emu ? jetzt() : m.home) - ab); werte(); };   /* aus der Shell der 32-Bit gestartet: auch das geht da auf, wo man ist */
	/* Der ganze Desktop zieht um (in der Leiste am Namen der VM gezogen): ihr Zuhause geht mit */
	d.umzug = (von, nach) => { if (m.home === von && nach >= ab) { m.home = nach; d.zieht = Date.now(); beschrifte(); changed(); draw(); } };
	/* Rechtsklick auf den Hintergrund: Programme dieser VM */
	if (m.kann) d.start = () => {
		const i = () => Math.log2(seen() & -seen()), p = (name, cmd) => [name, () => prog(m, name, cmd, i())];
		return kiosk(m.c) ? [] : fern(m.c) ? [p("LibreWolf", "web"), p(T("Dateien"), "terminal -e nnn")] : privat(m.c) ? [p(T("Neues Terminal"), "terminal"), p("Tor Browser", "tor-browser"), p(T("Dateien"), "terminal -e nnn")] : [[T("Neues Terminal, schwebend"), () => { m.einzeln = true; vorplanen(m); prog(m, "Terminal", "terminal", i()); }], p("Firefox", "web"), p(T("Dateien"), "terminal -e nnn")];   /* Programme der VM stehen im Menue Alt+P mit drin */
	};
	if (m.kann) folgt(m);                     /* die im Browser meldet sich erst, wenn ihr dwm laeuft (desks) */
	d.pick = id => ctl(m, "wm fokus 0 " + id);
	d.move = (id, ui) => {
		const i = Math.log2(ui) - ab;
		if (i < 0) return note(T`Fenster aus „${m.c.name}“ passen nur auf die Desktops 2 bis ${last + 1}.`);
		ctl(m, `wm nach ${i} ${id || d.active}`);
	};
	d.zu = id => ctl(m, "wm zu 0 " + id);
	d.klein = id => { if (id ||= d.alle?.some(f => f.id === d.active) && d.active) ctl(m, "wm mini 0 " + id); };
	d.options = (w, act) => [...(d.kannmini ? [w.mini ? [T("Wiederherstellen"), () => d.pick(w.id)] : [T("Minimieren"), () => d.klein(w.id)]] : []),
		[T("Schließen"), () => d.zu(w.id)], [T("Sofort beenden (kill)"), () => ctl(m, "wm kill 0 " + w.id)],
		!m.legt ? [w.floating ? T("Maximieren") : T("Schweben lassen"), act(() => ctl(m, "wm voll 0 " + w.id))]
			: w.floating ? [T("Einrasten (kacheln)"), () => ctl(m, "wm rast 0 " + w.id)] : [T("Schweben lassen"), () => { (d.einzeln ||= new Set()).add(w.id); ausschnitt(m); }]];
}
/* Ihr dwm macht bei der Anordnung hier mit: Alt+T, F, M und das Zeichen in der Leiste gelten auch fuer ihre Fenster, und
 * schweben sie, bekommen sie Titelleisten (ausschnitt) */
function folgt(m) {
	const d = m.desk;
	m.legt = true;
	d.lay = i => { d.art = i; d.gesetzt = new Set(); d.gelegt = Date.now(); ctl(m, "wm lay " + i); };
	d.lay(anordnung());
	/* Alt+Pfeil (wm.js andocken) fuer das Fenster, das in der VM vorn ist. Gekachelte schweben dafuer, Alt+runter legt sie
	 * zurueck, und schwebt ohnehin alles, minimiert es. */
	d.kante = pfeil => {
		const f = d.alle?.find(f => f.id === d.active);
		if (!f || f.art === "+") return;
		const k = kante(pfeil, f, f.titel ? d.vor.get(f.id) : null, d.el.clientWidth, d.el.clientHeight, aussehen.luecke);
		if (k) { if (k.vor && f.titel) d.vor.set(f.id, k.vor); else d.vor.delete(f.id); d.gesetzt.add(f.id); setze(m, f.id, k.r); const oben = klebt(k.r, d.el.clientWidth, d.el.clientHeight, aussehen.luecke) === "oben"; grossmerken(m, oben); bleibtgross(m, f.id, oben); }
		else if (pfeil === "unten" && f.titel) d.art !== 1 ? ctl(m, "wm rast 0 " + f.id) : d.kannmini && d.klein(f.id);
	};
}
addEventListener("pointerup", e => {
	for (const m of on.values()) if (m.held) { m.held = false; if (m.emu && !m.desk.box.contains(e.target)) m.emu.bus.send("mouse-click", [false, false, false]); }
});
/* Die VM, die Programme auf leeren Desktops startet: eine mit dem dwm aus dem Glappa-Linux */
const ours = m => !kiosk(m.c) && (m.eins || systems[m.os].dwm && m.ready && (m.os === "glappa" || m.x));
const lead = () => { const l = [...on.values()].filter(ours); return l.find(m => m.c.id === curid) || l[0]; };
function note(text) { status("note", text); clearTimeout(note.t); note.t = setTimeout(() => status("note", ""), 5000); }
/* Den Bildschirm so gross wie moeglich ins Fenster setzen, mal Lupe (Strg+Mausrad) */
function glass(m, c, key) {
	const { box } = m.desk;
	lupe(c, box, z => {
		const { width: w, height: h } = box.lastChild, s = Math.min(c.el.clientWidth / w, c.el.clientHeight / h) * z;
		box.style.width = w * s + "px";
		box.style.height = h * s + "px";
	}, key);
	new ResizeObserver(c.refit).observe(c.el);
}
/* Der Desktop laeuft: ab jetzt ist er auf seinem Tag zu sehen */
function opendesk(m) {
	m.x = true;
	m.isx();
	if (!m.desk.el.parentNode) {
		manage(m.desk, true);
		if (Date.now() - (m.vorn || 0) < 120000 && m.desk.tags & seen()) focus(m.desk);   /* gerade geoeffnet: vor die Uebersicht */
		m.vorn = 0;
	}
	m.desk.refit();
	changed();
	if (!fast(m)) fitx(m);                    /* bei den schnellen sagt noVNC der VM die Groesse */
}
/* Die Aufloesung des Desktops folgt dem Fenster (xrandr in der VM, ctl groesse), so fuellt dwm
 * immer alles aus, auch nach dem Wechsel ins Vollbild. Erst wenn die Groesse eine halbe Sekunde
 * stillhaelt, sonst stellt X beim Ziehen dauernd um. Mehr als der Grafikspeicher fasst, geht nicht. */
function fitx(m) {
	clearTimeout(m.fit);
	m.fit = setTimeout(() => {
		const el = m.desk.el, k = Math.min(1, Math.sqrt(3.8e6 / (el.clientWidth * el.clientHeight || 1)));
		const w = el.clientWidth * k & ~7, h = el.clientHeight * k & ~7;
		if (!m.x || m.os === "eigenes" || on.get(m.c.id) !== m || w < 320 || h < 240 || w === m.xw && h === m.xh) return;
		[m.xw, m.xh] = [w, h];
		ctl(m, `groesse ${w} ${h}`);
	}, 500);
}

/* "desk TAG FENSTER <Tab> FENSTER TAG ART TITEL <Tab> ..." vom dwm in der VM */
function desks(m, line) {
	const d = m.desk, [head, ...rest] = new TextDecoder().decode(Uint8Array.from(line, c => c.charCodeAt(0))).split("\t");
	const old = new Set(d.list.map(w => w.id));
	let art;
	[d.now, d.active, art, d.kannmini] = head.split(" ").map(Number);
	if (d.kannmini && !m.legt) { folgt(m); stilzeile(m); }   /* Glappa-Linux (32-Bit): sein dwm laeuft */
	/* Beim Verbinden (Seite neu geladen) bleibt liegen, was schon schwebt. Danach: in der VM umgeschaltet (Alt+F),
	 * ausser die Meldung war nur noch unterwegs, als man es hier tat. */
	if (m.legt && !d.gemeldet && art === 1 && d.art === 1) for (const r of rest) d.gesetzt.add(+r.split(" ", 1)[0]);
	else if (m.legt && !d.gemeldet && art !== d.art) ctl(m, "wm lay " + d.art), d.gelegt = Date.now();   /* ihr dwm faengt gerade erst an: es gilt, was hier eingestellt ist */
	else if (m.legt && d.gemeldet && art !== d.art && Date.now() - d.gelegt > 800) anordnen(art);
	d.list = rest.map(x => { const [id, i, kind, ...t] = x.split(" "); return { id: +id, i: +i + m.ab, floating: kind[0] === "~", mini: kind[1] === "_", title: t.join(" ") || T("Fenster") }; });
	/* Terminals heissen am Anfang und nach jedem Befehl "Terminal ~" (etc/glappa/bashrc), waehrend eines Befehls wie er.
	 * Einmal Terminal, immer Terminal: dort fuegen Strg+V und Rechtsklick ein (turbo.js ablage) */
	d.terms = new Set(d.list.filter(w => d.terms?.has(w.id) || /^Terminal\b/.test(w.title)).map(w => w.id));
	for (const id of d.ganz || []) if (!d.list.some(w => w.id === id)) d.ganz.delete(id);   /* zu gegangene vergessen */
	const neu = d.gemeldet && d.list.find(w => !old.has(w.id));   /* beim ersten Mal sind alle neu: dann nicht springen */
	d.gemeldet = true;
	zuhause(m);
	if (neu && m.einzeln) { m.einzeln = false; (d.einzeln ||= new Set()).add(neu.id); }   /* "Neues Terminal, schwebend" */
	ausschnitt(m);                            /* Titel und Nummern koennen neu sein */
	/* Was man startet, kommt auf den Desktop, auf dem man dabei war, auch wenn man inzwischen weitergeblaettert hat.
	 * Dann bleibt man auch, wo man ist. */
	const ziel = neu ? d.want : null;
	if (ziel !== null && ziel !== undefined && neu.i !== ziel + m.ab) { neu.i = ziel + m.ab; ctl(m, `wm nach ${ziel} ${neu.id}`); }
	if (neu) { clearTimeout(m.waiting); d.want = null; if (m.starting) { m.starting = ""; status("desk", ""); } }
	opendesk(m);
	if (m.emu) beschrifte();
	/* Ein neues Fenster holt seinen Desktop nach vorn, wenn man gerade bei dieser VM ist.
	 * Wer mit dem Helfer redet oder in einer anderen VM arbeitet, wird nicht weggerissen. */
	if (neu && (seen() & d.tags || win?.offen && win.tags & seen() && page === m.c.id)) { if (!(seen() & 1 << neu.i) && ziel === null) view(1 << neu.i); focus(d); }
	leer.fill();
}
/* Ist dieses Fenster (aus d.list) der Tor Browser? Erst am Titel erkannt, danach an seiner Nummer: dwm schickt nur die
 * ersten 60 Bytes des Titels (desktops.h). Bei einer Seite mit langem Titel fehlt hinten das "Tor Browser", und die
 * VM ging aus, als waere er zu (so bei outlook.com). */
function torbrowser(m, w) {
	const t = m.torfenster ||= new Set();
	if (w && /\bTor[ -]Browser/i.test(w.title)) t.add(w.id);
	return !!w && t.has(w.id);
}
/* exit im letzten Terminal eines Desktops: Hat die VM woanders noch Fenster, ist sie ab jetzt dort zu Hause
 * und dieser Desktop wieder frei. Ist gar nichts mehr offen, geht sie aus, still, wie ein Reiter beim letzten
 * exit. Nur einen Moment spaeter: vielleicht geht gleich noch etwas auf. */
function zuhause(m) {
	const d = m.desk;
	/* Das anonyme Linux ist nur fuer den Tor Browser da: geht er zu, geht die ganze VM gleich mit aus, ohne Zwischenbild.
	 * Ein kurzer Moment Geduld, falls er nur ein Fenster gegen ein neues tauscht (Neue Identitaet). */
	if (privat(m.c)) {
		const tor = d.list.some(w => torbrowser(m, w)), alt = m.torfenster ||= new Set();
		if (d.list.length) d.hatte = true;
		for (const id of alt) if (!d.list.some(w => w.id === id)) alt.delete(id);   /* zu gegangene vergessen */
		if (tor) { m.torda = true; clearTimeout(m.torzu); m.torzu = 0; }
		else if (m.torda && !m.torzu) m.torzu = setTimeout(() => {
			if (on.get(m.c.id) === m && !d.list.some(w => torbrowser(m, w))) kiosk(m.c) ? halt(m) : stop(m);
		}, 600);
		return;
	}
	if (!m.kann) return;
	if (d.list.length) {
		d.hatte = true;
		clearTimeout(m.ende);
		m.ende = 0;
		if (!d.wins(m.home).length && Date.now() - (d.zieht || 0) > 1500) { m.home = (d.list.find(w => w.id === d.active) || d.list[0]).i; beschrifte(); draw(); }
		return;
	}
	if (!d.hatte || m.ende || m.starting || kiosk(m.c)) return;
	m.ende = setTimeout(() => { m.ende = 0; if (on.get(m.c.id) === m && !d.list.length && !m.starting) stop(m); }, 1500);
}
/* Bis das erste Fenster da ist, dauert es einen Moment. Das muss man sehen, sonst wirkt es kaputt. */
function waits(m, name = T("Programm")) {
	m.starting = name;
	m.why = "";
	status("desk", name + T(" startet …"));
	clearTimeout(m.waiting);
	m.waiting = setTimeout(failed, 40000, m, T("Es kam kein Fenster."));
	leer.fill();
}
function failed(m, why) {
	m.why = T`${m.starting} ging nicht auf. ${why}`;
	m.starting = "";
	m.desk.want = null;
	clearTimeout(m.waiting);
	status("desk", m.why);
	setTimeout(() => status("desk", ""), 10000);
	leer.fill();
}
/* Ein leerer Desktop zeigt nur den Hintergrund. Eine Karte steht dort nur, wenn es etwas zu
 * sagen gibt: noch keine VM, verschlossen, sie startet, etwas ging schief.
 * Neu gebaut wird nur, wenn sich das aendert, sonst waere ein halb getipptes Passwort weg. */
leer.className = "leer card";
leer.fill = () => {
	if (leer.hidden) return;
	const i = Math.log2(seen() & -seen()), here = [...on.values()].find(m => m.emu ? m.desk?.tags & 1 << i : m.home === i), l = lead(), m = here || (l?.starting ? l : null);
	/* Das anonyme Linux zeigt nur den Tor Browser: bis er da ist, dass er kommt, danach nie eine Karte (auch nicht, wenn er zugeht) */
	const now = i + " " + (!all.length ? "keine" : !m ? "nichts" : m.c.id + (m.locked ? " zu" : m.error ? " kaputt" : privat(m.c) ? (m.desk?.hatte || m.torda ? " nichts" : " tor")
		: !m.ready && m.os !== "eigenes" ? " startet"
		: m.starting ? " gleich " + m.starting : m.why ? " fehler" : !ours(m) ? " ohne" : " nichts"));
	leer.classList.toggle("nichts", now.endsWith("nichts") || !all.length);   /* noch keine VM: nur der Hintergrund, das Menue gibt es per Rechtsklick */
	leer.classList.toggle("keine", !all.length);
	if (leer.dataset.now === now) { if (m && m.locked && document.activeElement === document.body) leer.querySelector("input")?.focus(); return; }
	leer.dataset.now = now;
	const put = (head, text, ...more) => fill(leer, head, text, ...more);
	if (now.endsWith("nichts") || !all.length) leer.replaceChildren();
	else if (m.locked) {
		put(T("🔒 VERSCHLOSSEN"), T`„${m.c.name}“ ist verschlüsselt. Ihr Bildschirm geht erst an, wenn du sie aufschließt.`, lockform(T("Aufschließen"), p => openup(m, p)));
		leer.querySelector("input").focus();
	}
	else if (m.error) put(T("DAS GING NICHT"), m.error, button("Zur VM", () => show(m.c.id)));
	else if (now.endsWith(" tor")) put(m.c.name.toUpperCase() + T(" STARTET …"), T("Gleich geht der Tor Browser auf."));
	else if (!m.ready && m.os !== "eigenes") put(m.c.name.toUpperCase() + T(" STARTET …"), T("Gleich geht hier ihr Bildschirm an."), button(T("Zur Shell"), () => show(m.c.id), "leise"));
	else if (m.starting) put(m.starting.toUpperCase() + T(" STARTET …"), T("Das erste Fenster braucht ein paar Sekunden, danach geht es schnell."));
	else if (m.why) put(T("DAS GING NICHT"), m.why, button(T("Zurück"), () => { m.why = ""; leer.fill(); }), button(T("Zur Shell"), () => show(m.c.id)));
	else put(m.c.name.toUpperCase(), T("Diese VM hat noch keinen Desktop. Ihn einzurichten dauert einmal ein paar Minuten, die Shell geht auch so."),
		button(T("Desktop einrichten"), () => { show(m.c.id); enter(m, "startx"); }), button(T("Zur Shell"), () => show(m.c.id), "leise"));
};
/* Programm mit Fenster auf Tag i starten (der, den man gerade ansieht) */
async function prog(m, name, cmd, i) {
	if (!m.ready) return;
	const d = m.desk;
	d.want = i - (m.ab ?? 1);
	if (d.want < 0 || i > (d.bis ?? 8)) { d.want = m.home - m.ab; view(1 << m.home); }   /* dort hat ihr dwm keinen Tag */
	waits(m, name);
	if (!m.x) await Promise.race([m.xup, new Promise(r => setTimeout(r, 20000))]);
	if (on.get(m.c.id) !== m || d.want === null) return;
	d.turn(d.want);
	ctl(m, "prog " + cmd);
}
/* Alt+P: ein Menue fuer alles, ueberall (wm.js). Zu dem der Seite kommen die Programme der laufenden Glappa-Linux,
 * wie ihr eigenes dmenu sie kennt: der 64-Bit (auf deren Desktop man ist, sonst der zuletzt benutzten) und der
 * 32-Bit im Browser. Was die 64-Bit hat, geht dort auf, sonst in der 32-Bit. Was man frei eintippt, ebenso.
 * Die 64-Bit schickt ihre Liste ueber den Draht ("pfade ..."), die 32-Bit legt sie in den Austausch-Ordner. */
const OK = p => /^[\w.+-]{1,60}$/.test(p);
/* Die VM sagt in zwei Zeilen, welche Programme sie hat ("pfade ...") und welche davon ein eigenes Fenster
 * aufmachen ("fenster ...": ihre .desktop-Eintraege ohne Terminal=true). Die anderen startet das Menue in einem
 * Terminal, das danach offen bleibt: htop, nnn, neofetch ...
 * Der Befehl muss EINE Zeile bleiben (beide VMs lesen ihren Draht zeilenweise): \n erst in der VM, per printf/tr. */
const LISTE = String.raw`printf "pfade %s\nfenster %s\n" "$( (dmenu_path 2>/dev/null || ls /usr/local/bin /usr/bin /bin) | tr "\n" " ")" "$(for d in /usr/share/applications/*.desktop; do grep -qi "^Terminal=true" "$d" || sed -n "s/^Exec=\([^ ]*\).*/\1/p" "$d" | head -n 1; done 2>/dev/null | sed "s#.*/##" | sort -u | tr "\n" " ")"`;
const GUI = new Set(["tor-browser", "web", "firefox", "firefox-esr", "anonym", "terminal", "st", "xterm", "foto", "dmenu_run"]);
const lies = (m, text) => { for (const z of text.split("\n")) { const [art, ...l] = z.split(" "); if (art === "pfade" || art === "fenster") m[art] = l.filter(OK); } };
async function pfade(m) {
	if (m.q) return m.q.liste(LISTE).then(t => { lies(m, t); m.pfade = [...new Set(["foot", ...m.pfade || []])]; }, () => {});
	if (!m.emu) return ctl(m, `prog sh -c '${LISTE} > /run/glappa/raus'`);
	/* Der Austausch-Ordner ist fuer alle beschreibbar; sonst doas (sudo gibt es in der 32-Bit nicht) */
	await ctl(m, `run sh -c '${LISTE} > /tmp/.pfade'; cp /tmp/.pfade /mnt/austausch/.pfade 2>/dev/null || doas cp /tmp/.pfade /mnt/austausch/.pfade`, "done");
	try { lies(m, new TextDecoder().decode(await m.emu.read_file("/.pfade"))); } catch { /* noch nicht so weit, beim naechsten Mal */ }
}
/* Ohne .desktop-Eintrag entscheidet die VM beim Start: steht im Programm eine Grafik-Bibliothek (X11, GTK, Qt,
 * SDL), geht es direkt auf (xcalc, xeyes ...), sonst in einem Terminal, das danach offen bleibt (htop, Skripte). */
const XBIB = "libX11|libxcb|libgtk-|libQt[0-9]|libSDL2|libwayland-client";
const starte = (m, befehl, name) => `sh -c 'f=$(command -v ${name}) && grep -qE "${XBIB}" "$f" && exec ${befehl}; exec ${m.emu ? "st" : "terminal"} -t ${name} -e sh -c "${befehl}; exec \\$SHELL"'`;
const waehle = l => { const i = Math.log2(seen() & -seen()); return l.find(m => m.desk?.tags & 1 << i) || l.find(m => m.c.id === curid) || l[0]; };
const vm64 = () => waehle([...on.values()].filter(m => m.kann && m.ready && m.eins && !kiosk(m.c)));
const vm32 = () => waehle([...on.values()].filter(m => m.emu && m.ready && ours(m)));
/* Neu installiert? Ist eine Liste aelter als 30 s, fragt das Menue nebenbei nochmal */
const frisch = m => { if (m && Date.now() - (m.pfadezeit || 0) > 30000) { m.pfadezeit = Date.now(); pfade(m); } return m?.pfade || []; };
const vmkern = () => { const l = [...on.values()].filter(m => m.q && m.ready && kern(m.c)); return l.find(m => m.c.id === curid) || l[0]; };
programme.liste = () => [...new Set([...frisch(vm64()), ...frisch(vm32()), ...frisch(vmkern())])];
programme.start = befehl => {
	const a = vm64(), b = vm32(), k = vmkern(), name = befehl.split(" ")[0], hat = m => m?.pfade?.includes(name);
	const m = hat(k) && (k.c.id === curid || !hat(a) && !hat(b)) ? k : hat(a) ? a : b || a || k;   /* hat die 64-Bit es nicht: die 32-Bit */
	if (!m) return hinweis(T`„${befehl}“ gibt es hier nicht, und es ist keine VM an, in der es laufen könnte.`, [T("VM-Übersicht"), () => spawn("vm-übersicht")]);
	if (!/^[\w.+\- \/=:,]{1,200}$/.test(befehl)) return hinweis(T("Das lässt sich so nicht starten: nur Buchstaben, Ziffern und . + - / = : , im Befehl."));
	const fenster = GUI.has(name) || m.fenster?.includes(name);
	if (m === k) return alpstart(k, name, name === "foot" ? FOOT + "exec " + befehl : fenster ? "exec " + befehl : `f=$(command -v ${name}) && grep -qE "${XBIB}" "$f" && exec ${befehl}; ${FOOT}exec foot -T ${name} sh -c "${befehl}; exec sh -l"`);
	prog(m, name, fenster ? befehl : starte(m, befehl, name), Math.log2(seen() & -seen()));
};
/* Alt+Umschalt+Enter auf einem Desktop: ein Terminal aus der VM, die dort zu sehen ist. Ist keine an, sagt es
 * das, statt still eine einzuschalten: ein Terminal laeuft immer in einer VM. */
apps["terminal"] = () => {
	const i = Math.log2(seen() & -seen()), vms = [...on.values()].filter(ours);
	const m = vms.find(m => m.desk.tags & 1 << i) || lead();
	const k = vmkern();
	if (k && (!m || k.c.id === curid && !(m.desk.tags & 1 << i))) return alpstart(k, "foot", FOOT + "exec foot");
	if (m) return prog(m, "Terminal", m.kann ? "terminal" : "st", i);
	if (![...on.values()].some(m => !kiosk(m.c))) return hinweis(T("Kein Terminal: Es ist keine VM an, und ein Terminal läuft immer in einer VM."), [T("VM-Übersicht"), () => spawn("vm-übersicht")]);
	return apps["add-shell"]();
};
/* Auf den Bildschirm der VM. Gibt es nur eine und ist sie aus, geht sie an. */
apps["vm-desktop"] = () => {
	const m = live();
	if (m && m.home != null) view(1 << m.home);
	else if (all.length === 1) open(all[0]);
	else apps["vm"]();
};

/* Im Menue (Alt+P) steht sie nur, wenn es sie hier gibt */
function serverapps() {
	const c = () => all.find(fern);
	if (!c()) return ["server", "server-ton", "server-abmelden"].forEach(n => delete apps[n]);
	apps["server"] = hier(() => c() && open(c()));
	apps["server-ton"] = () => { const m = on.get("server"); if (m?.ton) m.ton.stumm = !m.ton.stumm; else note(T("Ton gibt es, sobald die Server-VM an ist.")); };
	apps["server-abmelden"] = () => c() && abmelden(c());
}
serverapps();

/* ── Dateien rein und raus ── */
function save(data, name) {
	const a = document.createElement("a");
	a.href = URL.createObjectURL(data instanceof Blob ? data : new Blob([data]));
	a.download = name;
	a.click();
	setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
const quote = s => "'" + s.replace(/'/g, "'\\''") + "'";

/* Datei in das Home der VM legen. Der Austausch-Ordner ist der Umweg dahin. */
async function push(m, name, bytes) {
	name = name.replace(/[\x00-\x1f/]/g, "_");
	show(m.c.id);
	if (m.q) await m.q.nimm(name, bytes);
	else {
		await m.emu.create_file("/" + name, bytes);
		await ctl(m, "run cp /mnt/austausch/" + quote(name) + " ~/", "done");
	}
	enter(m, "ls -l " + quote(name));
}
/* Nimmt diese VM Dateien an? Im Browser Glappa-Linux (32-Bit) und Alpine Linux, auf dem PC alle ausser "Privat surfen". */
const nimmt = m => m.ready && !lv(m.c) && (m.rfb ? !privat(m.c) : m.q ? !!m.q.nimm : m.emu && m.os !== "eigenes");
async function gib(m, files) {
	files = [...files];
	let r = {};
	for (const [i, f] of files.entries()) {
		if (!m.rfb) { await push(m, f.name, new Uint8Array(await f.arrayBuffer())); continue; }
		const wie = files.length > 1 ? T` (${i + 1} von ${files.length})` : "", sag = p => status("datei", `${f.name}${wie} → ${m.c.name} ${p} %`);
		sag(0);
		r = await wirt(m.c).gib(m.c.id, f, i, files.length, sag);
		status("datei", "");
		if (r.fehler) return hinweis(T`„${f.name}“: ${r.fehler}`);
	}
	const was = files.length > 1 ? files.length + T(" Dateien liegen") : T`„${r.name || files[0].name}“ liegt`;
	if (r.ok && istxp(m.c.os)) return hinweis(r.ok === "cd" ? T`${was} in „${m.c.name}“ im Laufwerk D:.` : T`${was} in „${m.c.name}“ in Eigene Dateien.`);
	if (r.ok === "cd" && m.c.bit === 32 && /\.iso$/i.test(files[files.length - 1].name)) return hinweis(T`${was} in „${m.c.name}“ im CD-Laufwerk.`);
	if (r.ok) hinweis(r.ok === "cd" ? T`${was} in „${m.c.name}“ auf der CD „Vom PC“.` : T`${was} in „${m.c.name}“ im Ordner Downloads.`);
}
function waehle1(m) {
	const f = Object.assign(document.createElement("input"), { type: "file", multiple: true });
	f.onchange = () => gib(m, f.files);
	f.click();
}
/* Ueber welcher VM ist die Maus? Zwischen den Fenstern von Glappa-Linux sieht man den Hintergrund der Seite, auch
 * das zaehlt zu ihr. Daneben fallen gelassen tut nichts: sonst oeffnete der Browser die Datei statt der Seite. */
const under = e => {
	const w = e.target.closest?.(".win"), c = w?.client || [...on.values()].map(m => m.desk).find(d => d?.durchsichtig && d.tags & seen());
	return c && (c.m || c === win && on.get(page)) || null;
};
addEventListener("dragover", e => {
	if (e.defaultPrevented || !e.dataTransfer?.types.includes("Files")) return;
	e.preventDefault();
	const m = under(e);
	e.dataTransfer.dropEffect = m && (nimmt(m) || m.rfb) ? "copy" : "none";
});
addEventListener("drop", e => {
	if (e.defaultPrevented || !e.dataTransfer?.types.includes("Files")) return;
	e.preventDefault();
	const m = under(e), items = [...e.dataTransfer.items];
	if (!m) return;
	if (!nimmt(m)) return hinweis(privat(m.c) ? T("„Privat surfen“ nimmt keine Dateien von deinem PC an, damit nichts darin auf dich zeigt.") : T`„${m.c.name}“ nimmt keine Dateien an.`);
	if (items.some(i => i.webkitGetAsEntry?.()?.isDirectory)) return hinweis(T("Ordner gehen nicht einzeln hinein. Pack ihn vorher in eine Zip-Datei."));
	gib(m, e.dataTransfer.files);
});

/* Sicherung: "GLAPPAVM1\n", der Eintrag aus all als JSON-Zeile, dann je Block Nummer und Laenge
 * (je 4 Byte) und die Daten, alles gzip. Eine verschluesselte Platte bleibt darin verschluesselt. */
const MAGIC = "GLAPPAVM1\n";
async function backup(c) {
	const m = on.get(c.id);
	if (m?.q) await m.q.sichere?.();
	else if (m && m.ready) { await ctl(m, "sync", "synced"); await m.disk.flush(); }
	const d = await UserDisk.open(c.id), { id, mb, eis, ...conf } = c;   /* Eingefrorenes kommt nicht mit, die Platte ist auch so vollstaendig */
	if (!d.db) return alert(T("Der Browser gibt den Speicher nicht her (privates Fenster?)."));
	note(T`Sichere „${c.name}“ …`);
	const ks = await done(d.store().getAllKeys());
	const src = new ReadableStream({
		start(to) { to.enqueue(new TextEncoder().encode(MAGIC + JSON.stringify(conf) + "\n")); },
		async pull(to) {
			const part = ks.splice(0, 512);
			if (!part.length) return to.close();
			const vs = await done(d.store().getAll(IDBKeyRange.bound(part[0], part[part.length - 1])));
			const out = new Uint8Array(vs.reduce((n, v) => n + 8 + v.length, 0)), dv = new DataView(out.buffer);
			let p = 0;
			part.forEach((k, i) => { dv.setUint32(p, k); dv.setUint32(p + 4, vs[i].length); out.set(vs[i], p + 8); p += 8 + vs[i].length; });
			to.enqueue(out);
		},
	});
	save(await new Response(src.pipeThrough(new CompressionStream("gzip"))).blob(), hostname(c) + "-" + new Date().toISOString().slice(0, 10) + ".gz");
	d.close();
}
/* Eine Sicherung wird immer eine neue VM, ueberschrieben wird nichts */
function restore() {
	const f = document.createElement("input");
	f.type = "file";
	f.accept = ".gz";
	f.onchange = async () => {
		let c, d;
		try {
			sheet(T("SICHERUNG"), T`Lade „${f.files[0].name}“ …`);
			const b = new Uint8Array(await new Response(f.files[0].stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
			const text = (a, z) => new TextDecoder().decode(b.subarray(a, z)), at = MAGIC.length, end = b.indexOf(10, at);
			if (text(0, at) !== MAGIC) throw 0;
			c = JSON.parse(text(at, end));
			if (!systems[c.os]) throw 0;
			c = { ...c, id: newid(), name: newname(c.name || systems[c.os].name.replace(" …", "")) };
			delete c.mb;
			d = await UserDisk.open(c.id);
			if (!d.db) throw 0;
			const s = d.store("readwrite"), dv = new DataView(b.buffer);
			for (let i = end + 1, n; i + 8 <= b.length; i += 8 + n) { n = dv.getUint32(i + 4); s.put(b.slice(i + 8, i + 8 + n), dv.getUint32(i)); }
			await done(s.transaction);
			d.close();
			keep(c);
			open(c);
		} catch (e) {
			if (d && d.db) await d.wipe();
			sheet(T("SICHERUNG"), T("Das ist keine Glappa-Sicherung, oder der Browser-Speicher ist voll."), button(T("Zurück"), choose));
		}
	};
	f.click();
}
apps["vm-laden"] = restore;
async function remove(c) {
	if (lv(c)) {                              /* aus dem Virtual Machine Manager: nur hier weg, dort bleibt sie, mit Platten, und laeuft weiter */
		if (!confirm(T`„${c.name}“ aus dieser Übersicht nehmen? Im Virtual Machine Manager bleibt sie, mit allen Platten. Läuft sie, läuft sie weiter.`)) return;
		const m = on.get(c.id);
		if (m) { on.delete(c.id); m.rfb?.disconnect(); if (m.desk) { unmanage(m.desk); m.desk.el.remove(); } m.el.remove(); beschrifte(); changed(); }
		const r = await turbo.schick("weg", { id: c.id });
		if (r.fehler) return note(T("Entfernen ging nicht: ") + r.fehler);
		forget(c);
		show(null, !win?.offen);
		return leer.fill();
	}
	if (!confirm(T`„${c.name}“ samt allen Dateien darin endgültig löschen?`)) return;
	if (on.has(c.id)) await stop(on.get(c.id));
	await ending.get(c.id);
	if (systems[c.os].engine === "turbo") {
		await turbo.schick("stopp", { id: c.id, hart: true });   /* wird ohnehin geloescht: Stecker ziehen */
		let r;
		for (let k = 0; k < 10 && (r = await turbo.schick("weg", { id: c.id })).fehler === "läuft noch"; k++) await new Promise(x => setTimeout(x, 1000));
		if (r.fehler) return note(T("Löschen ging nicht: ") + r.fehler);
		forget(c);
	} else if (!c.fluechtig) {
		const d = await UserDisk.open(c.id);
		if (d.db) await d.wipe();
		forget(c);
	}
	show(null, !win?.offen);
	leer.fill();
}

/* Sprache umgestellt (sprache.js): Uebersicht, Reiter, Titel und leerer Desktop neu. Ein offenes Blatt (Bearbeiten,
 * Neue VM ...) bleibt, bis man es neu oeffnet, sonst waere das Eingetippte weg. */
addEventListener("glappasprache", () => {
	if (win) { draw(); const m = on.get(page); settitle(win, m ? m.title || m.c.name : page === BLATT ? T("Neue VM") : T("Übersicht")); }
	if (!leer.hidden) leer.fill();
});
