/* fenster.js - Programme mit Fenster aus Alpine Linux (Wayland): Jedes bekommt auf dieser Seite sein eigenes Fenster (wm.js),
 * mit Titelleiste, Schild oben in der Leiste, kachelbar, auf jeden Desktop zu ziehen, wie die Fenster aus Glappa-Linux.
 *
 * Das Relais in der VM reicht das Wayland-Protokoll heraus (rechner.js), wland (github.com/pithings/wland) macht daraus Bilder
 * und Eingaben. Wo ein Fenster liegt und wie gross es ist, bestimmt wm.js, wland sagt es dem Programm: Es bekommt den Platz im
 * Rahmen wie bei einem kachelnden Fenstermanager (setTiled), zeichnet dann ohne eigene Raender und fuellt ihn ganz.
 * Hier in der Seite und nicht im Rahmen der VM, weil ein Fenster aus einem iframe nicht herauskommt.
 *
 * fensterwelt(o) macht das fuer EINE VM. o: { m, vm, kb (Tastatur), scharf (so fein wie der Monitor), bilder (auf, lies, zu, gl:
 * liest die Bilder aus dem Speicher der VM), wohin() -> { tags, vorn }, gross() (neue Fenster ganz gross), merkgross(an),
 * vorn() (eins hat den Fokus bekommen), neu(c), weg(offen) } */
import { createWland, createStreamLink, ROLE_NONE, ROLE_POPUP, ROLE_TOPLEVEL } from "./wland/client.js";
import { KEYMAP_LAYOUTS, layoutKeymap } from "./wland/keymaps.js";
import { EVDEV } from "./wland/keymap.js";
import { focus, gleichgross, gross, klein, manage, sel, settitle, unmanage, vollbild } from "../wm.js";
import { TITEL } from "../rahmen.js";
import { t } from "../sprache.js";

const RUHE = 350;                             /* so lange hat ein Programm Zeit, eine neue Groesse zu zeichnen (ms) */
const schluessel = (conn, surface) => `c${conn}s${surface}`;
export const belegungen = KEYMAP_LAYOUTS;     /* { de: "German", ... } */

export async function fensterwelt(o) {
	const schirm = document.getElementById("screen"), box = Object.assign(document.createElement("div"), { className: "wlwelt" });
	const alle = new Map(), warten = [];
	let wl = null, wach = null, stufe = 0, aus = false;
	schirm.append(box);

	/* ── Der Draht: Jede Verbindung des Relais ist ein Anschluss. wland will daraus einen Strom ── */
	const quelle = { [Symbol.asyncIterator]: () => ({ next: async () => { while (!warten.length) await new Promise(r => wach = r); return { value: warten.shift(), done: false }; } }), close() {} };
	function strom(port) {
		let rein;
		const readable = new ReadableStream({ start: c => rein = c }), ende = () => port.postMessage(null);
		port.onmessage = ({ data }) => { try { data ? rein.enqueue(data) : rein.close(); } catch { /* schon zu */ } };
		return { readable, writable: new WritableStream({ write: b => port.postMessage(b), close: ende, abort: ende }), close: ende };
	}

	/* ── Groesse und Lage ── */
	const rand = c => parseFloat(getComputedStyle(c.el).borderLeftWidth) || 0;
	/* Wo sein Bild im Rahmen liegt: oben links, und in der Mitte, wenn es den Platz nicht fuellen kann. Dem Programm sagen, wo
	 * das auf dem Bildschirm ist: Danach richtet es seine Menues, damit sie nicht hinausragen. */
	function lege(c) {
		if (!c.da || !c.g) return;
		const mitte = !c.voll && (c.fest || c.ruht), x = mitte ? Math.max(0, c.el.clientWidth - c.g.w >> 1) : 0, y = mitte ? Math.max(0, c.el.clientHeight - c.g.h >> 1) : 0;
		c.e.style.left = x + "px";
		c.e.style.top = y + "px";
		const r = rand(c), dort = [c.el.offsetLeft + r + x, c.el.offsetTop + r + y];
		if (dort.join() !== c.dort) { c.dort = dort.join(); wl.engine.setWindowPosition(c.conn, c.surface, ...dort); }
	}
	/* Beim Ziehen am Rand kaeme fuer jeden Punkt eine neue Groesse: immer erst die naechste, wenn die letzte gezeichnet ist */
	function schick(c) {
		if (c.offen) return void (c.nochmal = true);
		c.nochmal = c.ruht = false;
		c.offen = setTimeout(weiter, 150, c);
		clearTimeout(c.ruhe);
		c.ruhe = setTimeout(() => { c.ruht = true; c.e.style.visibility = ""; lege(c); }, RUHE);
		wl.engine.setTiled(c.conn, c.surface, 15, c.tw, c.th);
	}
	function weiter(c) { clearTimeout(c.offen); c.offen = 0; if (c.nochmal && c.da) schick(c); }
	function passe(c) {
		const w = c.el.clientWidth, h = c.el.clientHeight;
		if (!c.da || !w || !h) return;
		if (!c.voll && !c.fest && (w !== c.tw || h !== c.th)) { c.tw = w; c.th = h; schick(c); }
		lege(c);
	}

	/* ── Ein Fenster kommt, geht, kommt wieder ── */
	const info = c => wl.view.window(c.conn, c.surface);
	const name = c => { const w = info(c); return w && w.title !== w.key && w.title || w?.appId || t("Programm"); };
	function mount(win) {
		const { conn, surface, element: e } = win, el = document.createElement("div"), ruf = fn => (...a) => { if (!aus) fn(...a); };
		const taste = (code, unten) => wl.engine.key(conn, performance.now() >>> 0, code, unten);
		const c = { name: "vm-fenster", title: "", vm: o.vm, m: o.m, el, e, conn, surface, tasten: box, selbst: true, menues: new Set(), teile: new Map(),
			focus: ruf(() => { o.vorn(); wl.input.focus(conn, surface); }),
			blur: ruf(() => wl.input.blur()),
			kill: ruf(() => wl.engine.close(conn, surface)),
			on: ruf(() => sicht(true)), off: ruf(() => sicht(false)),
			/* Ein aufgeklapptes Menue behaelt den Fokus, auch wenn die Maus ueber ein anderes Fenster faehrt (wm.js) */
			haelt: () => c.el.classList.contains("auf"),
			bewegt: () => lege(c), merkgross: o.merkgross,
			strgw: ruf(() => { taste(29, true); taste(17, true); taste(17, false); taste(29, false); }),
			taste: ruf((_, code, unten) => { if (EVDEV[code] !== undefined) taste(EVDEV[code], unten); }) };
		const sicht = an => { if (an !== c.zusehen) wl.engine.setVisible(conn, surface, c.zusehen = an); };   /* was keiner sieht, muss es nicht zeichnen */
		c.zu = c.kill;
		el.className = "wlf";
		el.append(e);
		/* Angeklickt, waehrend etwas anderes auf der Seite die Tasten hatte: wm.js meint, es habe den Fokus schon */
		el.addEventListener("pointerdown", () => { if (c === sel && document.activeElement !== box.firstElementChild) c.focus(); });
		c.mass = new ResizeObserver(() => passe(c));
		alle.set(win.key, c);
	}
	/* Zum ersten Mal ein Bild: Jetzt weiss man, wie gross es sein will. Feste Groesse, oder kleiner als das Fenster desselben
	 * Programms, das schon da ist: ein Dialog, der schwebt in der Mitte. Alles andere kommt dahin, wohin wm.js neue Fenster legt. */
	function auf(c) {
		const w = info(c), W = schirm.clientWidth, H = schirm.clientHeight, war = sel;
		c.app = w.appId;
		c.fest = w.minW > 0 && w.minH > 0 && w.minW === w.maxW && w.minH === w.maxH;
		const haupt = [...alle.values()].filter(x => x !== c && x.da && x.conn === c.conn && x.app === c.app).at(-1);
		const dialog = c.fest || !!haupt && c.g.w < haupt.el.clientWidth - 30 && c.g.h < haupt.el.clientHeight - 30;
		c.el.hidden = true;
		c.el.classList.add("win");
		schirm.append(c.el);
		const r = 2 * rand(c), b = Math.min(Math.max(240, c.g.w + r), W - 8), h = Math.min(c.g.h + r, H - TITEL - 8);
		const n = stufe++ % 7, um = dialog && haupt?.el.offsetWidth ? haupt.el : null;
		const lage = dialog ? { x: um ? um.offsetLeft + (um.offsetWidth - b >> 1) : W - b >> 1, y: um ? um.offsetTop + (um.offsetHeight - h >> 1) : H + TITEL - h >> 1 }
			: { x: Math.min(24 + n * 38, W - b - 4), y: Math.min(TITEL + 20 + n * 38, H - h - 4) };
		if (c.w === undefined) Object.assign(c, { w: b, h, x: Math.max(4, lage.x), y: Math.max(TITEL + 4, lage.y) });
		if (dialog) c.floating = true;
		const { tags, vorn } = um ? { tags: haupt.tags, vorn: war === haupt || war?.m === o.m } : o.wohin();
		if (!dialog && (o.gross() || w.maximized)) { const vor = { x: c.x, y: c.y, w: c.w, h: c.h }; gleichgross(c); c.vor = vor; }
		if (!dialog && war?.max && vorn) c.max = true;   /* sonst laege es unter dem, was gerade alles fuellt */
		if (w.maximized) wl.engine.setMaximized(c.conn, c.surface, false);
		c.tags = tags;
		c.title = name(c);
		c.da = true;
		c.e.style.visibility = "hidden";          /* bis es die Groesse hat, die es hier bekommt: sonst zuckt es */
		manage(c, !vorn);
		c.mass.observe(c.el);
		passe(c);
		o.neu(c);
	}
	function weg(c) {
		if (!c.da) return;
		c.da = false;
		clearTimeout(c.offen);
		clearTimeout(c.ruhe);
		c.offen = c.tw = c.th = 0;
		c.voll = false;
		c.mass.disconnect();
		unmanage(c);
		o.weg([...alle.values()].filter(x => x.da).length);
	}
	const unmount = win => { const c = alle.get(win.key); if (!c) return; weg(c); alle.delete(win.key); c.el.remove(); };
	/* Ragt etwas ueber seinen Rand, darf es das nur, wenn es soll: ein Menue immer, ein anderes Stueck, das wirklich danebenliegt, auch
	 * (die Auswahllisten von Firefox). Sonst schneidet der Rahmen ab, was beim Ziehen am Rand noch zu gross ist. */
	function ragt(c) {
		let an = c.menues.size > 0;
		if (!an && c.teile.size) {
			const r = c.el.getBoundingClientRect();
			for (const id of c.teile.keys()) { const t = wl.view.canvas(c.conn, id)?.getBoundingClientRect(); an ||= !!t?.width && (t.left < r.left - 2 || t.top < r.top - 2 || t.right > r.right + 2 || t.bottom > r.bottom + 2) && t.width < r.width * 0.9; }
		}
		c.el.classList.toggle("auf", an);
	}
	const menue = (c, id, da) => { c.menues[da ? "add" : "delete"](id); ragt(c); };
	/* id: ein Stueck darin (Subsurface). mass: neu oder anders gross, null: weg */
	const stueck = (c, id, mass) => { if (mass === c.teile.get(id)) return; mass ? c.teile.set(id, mass) : c.teile.delete(id); requestAnimationFrame(() => c.da && ragt(c)); };

	function ereignis(ev) {
		const c = alle.get(schluessel(ev.conn, ev.surface));
		if (ev.type === "commit") {
			const traegt = ev.surface !== ev.root && alle.get(schluessel(ev.conn, ev.root));
			if (traegt) ev.role === ROLE_POPUP ? menue(traegt, ev.surface, true) : stueck(traegt, ev.surface, ev.logicalWidth + "x" + ev.logicalHeight);
			if (ev.role !== ROLE_TOPLEVEL || !c) return;
			const g = ev.geometry, w = g.width || ev.logicalWidth, h = g.height || ev.logicalHeight, anders = w !== c.g?.w || h !== c.g?.h;
			c.g = { w, h };
			if (!c.da) auf(c);
			if (!!ev.fullscreen !== !!c.voll) voll(c, ev.fullscreen);
			if (anders) { weiter(c); lege(c); }
			if (c.e.style.visibility && (c.fest || c.voll || Math.abs(w - c.el.clientWidth) + Math.abs(h - c.el.clientHeight) < 3)) c.e.style.visibility = "";
		}
		else if (ev.type === "surface" || ev.type === "destroy") {
			for (const x of alle.values()) if (x.conn === ev.conn) { if (ev.role !== ROLE_POPUP && x.menues.has(ev.surface)) menue(x, ev.surface, false); if (ev.type === "destroy" || ev.role === ROLE_NONE) stueck(x, ev.surface, undefined); }
			if (c && ev.type === "surface" && ev.role !== ROLE_TOPLEVEL) weg(c);   /* versteckt, vielleicht kommt es wieder */
		}
		else if (!c?.da) return;
		else if (ev.type === "title" || ev.type === "app-id") settitle(c, name(c));
		/* Gross, klein und Vollbild will das Programm selbst (ein Knopf darin, F11): das macht hier das Fenster der Seite. Fuer
		 * das Programm bleibt es gekachelt, sonst naehme es an, es laege ueber dem ganzen Bildschirm. */
		else if (ev.type === "maximize" && ev.maximized) { wl.engine.setMaximized(c.conn, c.surface, false); gross(c); }
		else if (ev.type === "minimize" && ev.minimized) { wl.engine.setMinimized(c.conn, c.surface, false); klein(c); }
		else if (ev.type === "fullscreen") voll(c, ev.fullscreen);
	}
	function voll(c, an) {
		if (!!c.voll === !!an) return;
		c.tw = c.th = 0;
		vollbild(c, !!an);
		passe(c);
	}
	/* Das Programm will, dass man es an dieser Stelle zieht (die leere Stelle neben den Tabs von Firefox): wie an der Titelleiste */
	function ziehen(ev, druck) {
		const c = alle.get(schluessel(ev.conn, ev.surface)), k = ev.edges || 0;
		if (!c?.fr || c.voll) return true;
		wl.input.grab(druck.pointerId);
		c.fr.fass(druck, ev.type === "move" ? "zug" : (k & 1 ? "n" : k & 2 ? "s" : "") + (k & 4 ? "w" : k & 8 ? "o" : ""));
		return true;
	}

	wl = await createWland({
		container: box, link: createStreamLink(quelle), mount, unmount, onEvent: ev => { if (wl && !aus) ereignis(ev); },
		decorations: "server", manageDisplay: false, autoFocus: false, dnd: false, shortcuts: { keys: false, drag: false }, interactive: ziehen,
		scale: o.scharf === false ? 1 : undefined, keymap: layoutKeymap(KEYMAP_LAYOUTS[o.kb] ? o.kb : "us"),
		buffers: {
			open: async h => { await o.bilder.auf(h.id); return h.id; },
			readv: async (id, lese) => { const teile = await o.bilder.lies(id, lese.map(l => [l.offset, l.dst.length])); teile.forEach((b, i) => lese[i].dst.set(b)); },
			read: async (id, offset, dst) => { const [b] = await o.bilder.lies(id, [[offset, dst.length]]); dst.set(b); },
			close: id => o.bilder.zu(id),
		},
		/* OpenGL-Programme zeichnen auf der Grafikkarte (WebGL im Worker), ihr Bild kommt fertig von dort. Ohne Deckkraft: XR24, XB24 */
		gpu: {
			resolve: r => r.offset ? null : o.bilder.gl(r.resource, { width: r.width, height: r.height, opaque: r.format === 0x34325258 || r.format === 0x34324258, flipY: !!(r.flags & 1) }).catch(() => null),
			release: b => b?.close?.(),
		},
	});
	return {
		wl,
		/* port kommt aus dem Rahmen der VM: hier neu ausgepackt, damit seine Daten zu dieser Seite gehoeren (instanceof) */
		anschluss(port) { warten.push(strom(structuredClone(port, { transfer: [port] }))); wach?.(); },
		tastatur: kb => wl.engine.setKeymap(layoutKeymap(KEYMAP_LAYOUTS[kb] ? kb : "us")),
		zahl: () => [...alle.values()].filter(c => c.da).length,
		zu() { if (aus) return; aus = true; for (const c of [...alle.values()]) weg(c); wl.dispose(); for (const c of alle.values()) c.el.remove(); alle.clear(); box.remove(); if (!sel) focus(null); },
	};
}
