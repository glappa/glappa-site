/* st.js - ein Terminal (xterm.js) in ein Client-Fenster setzen.
 * st(el, { data(text), size(spalten, zeilen), title(text) }) -> { write, focus, close, term }
 */
import { font } from "./wm.js";
import { colors } from "./farben.js";
import { t } from "./sprache.js";

const size1 = el => el.client?.px || font;    /* eigene Groesse dieses Fensters (Strg+Mausrad) oder die allgemeine */


/* Skript einmal laden, erst wenn es gebraucht wird */
const loaded = {};
export function load(src) {
	return loaded[src] ??= new Promise((ok, bad) => {
		const s = document.createElement("script");
		s.src = src;
		s.onload = ok;
		s.onerror = () => { delete loaded[src]; bad(new Error(t`${src} lädt nicht`)); };
		document.head.append(s);
	});
}

export async function st(el, on) {
	if (!loaded.css) {
		loaded.css = true;
		const l = document.createElement("link");
		l.rel = "stylesheet"; l.href = "xterm/xterm.css";
		document.head.append(l);
	}
	await load("xterm/xterm.js");
	await load("xterm/addon-fit.js");
	const t = new Terminal({ cursorBlink: true, fontFamily: getComputedStyle(el).fontFamily, fontSize: size1(el), scrollback: 5000, theme: colors });
	const fit = new FitAddon.FitAddon();
	let open = false, size = "";
	t.loadAddon(fit);
	t.onData(on.data);
	if (on.title) t.onTitleChange(on.title);

	/* Strg+C kopiert, wenn etwas markiert ist; Strg+V fuegt ein (macht der Browser). */
	t.attachCustomKeyEventHandler(e => {
		if (e.type !== "keydown" || !e.ctrlKey || e.altKey) return true;
		const k = e.key.toLowerCase();
		if (k === "c" && (e.shiftKey || t.hasSelection())) {
			e.preventDefault();
			if (t.hasSelection()) { navigator.clipboard.writeText(t.getSelection()).catch(() => {}); t.clearSelection(); }
			return false;
		}
		return k !== "v";
	});

	/* Geoeffnet wird erst, wenn das Fenster zu sehen ist: xterm misst dabei die Schrift. */
	function resize() {
		if (!el.clientWidth || !el.clientHeight) return;
		if (!open) { open = true; t.open(el); }
		fit.fit();
		if (size === t.cols + "x" + t.rows) return;
		size = t.cols + "x" + t.rows;
		on.size(t.cols, t.rows);
	}
	const ro = new ResizeObserver(resize);
	const zoom = () => { t.options.fontSize = size1(el); resize(); };
	const faerben = () => t.options.theme = { ...colors };
	addEventListener("wmfont", zoom);
	addEventListener("wmstil", faerben);
	ro.observe(el);
	resize();
	return {
		term: t,
		write: s => t.write(s),
		focus: () => open && t.focus(),
		resend: () => on.size(t.cols, t.rows),    /* neue Gegenstelle kennt die Groesse noch nicht */
		close() { ro.disconnect(); removeEventListener("wmfont", zoom); removeEventListener("wmstil", faerben); t.dispose(); },
	};
}
