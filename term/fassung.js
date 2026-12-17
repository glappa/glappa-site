/* fassung.js - Lag diese Seite schon offen, als auf dem Server eine neue Fassung ankam (git pull), laeuft hier weiter der alte
 * Code, bis man neu laedt: ein Knopf tut dann scheinbar nichts oder das Alte. Darum fragt die Seite alle 10 Minuten und wenn man
 * zu ihrem Tab zurueckkommt per HEAD nach, ob sich ihre eigenen Dateien geaendert haben (ETag, Last-Modified: terminal.html und
 * alles unter term/, was sie geladen hat, nicht noVNC oder Bilder), und sagt es dann: oben in der Leiste, solange es gilt, und
 * hoechstens alle 30 Minuten als Hinweis mit Knopf. Neu laden holt wirklich die neue Fassung: der Service Worker (terminal-sw.js)
 * fragt immer zuerst das Netz, und HEAD laesst er ganz durch. pruefe() ist fuer Tests auch von aussen aufrufbar. */
import { hinweis, status } from "./wm.js";
import { t } from "./sprache.js";

const DATEI = /^\/(terminal\.html|term\/[\w-]+\.(js|css))$/;
const merk = new Map();                       /* Adresse -> Kennung beim ersten Nachsehen */
let neu = false, gesagt = 0, zuletzt = 0, laeuft = null;

/* Die eigenen Dateien, die diese Seite benutzt: die Seite selbst ohne #, die Skripte und Stile so, wie sie geladen wurden, auch
 * spaeter nachgeladene. Selbst gesammelt statt aus performance.getEntriesByType: dessen Liste ist begrenzt (meist 250) und laeuft
 * mit den Nachfragen hier (fetch) mit der Zeit voll, spaeter geladene Dateien staenden dann nicht mehr darin. */
const dateien = new Set([location.href.split("#")[0]]);
new PerformanceObserver(l => {
	for (const e of l.getEntries()) {
		if (e.initiatorType === "fetch") continue;
		try { const x = new URL(e.name); if (x.origin === location.origin && DATEI.test(x.pathname)) dateien.add(x.href); } catch { /* keine Adresse */ }
	}
}).observe({ type: "resource", buffered: true });
export const eigene = () => [...dateien];          /* auch fuer Tests */
/* Woran man eine Fassung erkennt, null: gerade nicht zu sagen (offline, Fehler) */
async function kennung(u) {
	try {
		const r = await fetch(u, { method: "HEAD", cache: "no-store" });
		const k = (r.headers.get("etag") || "") + "|" + (r.headers.get("last-modified") || "");
		return r.ok && k !== "|" ? k : null;
	} catch { return null; }
}
export function pruefe() {
	return laeuft ||= (async () => {
		zuletzt = Date.now();
		for (const u of eigene()) {
			if (neu) break;
			const k = await kennung(u);
			if (k === null) continue;
			if (!merk.has(u)) merk.set(u, k);   /* zum ersten Mal gesehen: das ist die Fassung, die hier laeuft */
			else if (merk.get(u) !== k) neu = true;
		}
		if (neu) melde();
		return neu;
	})().finally(() => laeuft = null);
}
function melde() {
	status("fassung", t("Neue Fassung: F5"));
	if (Date.now() - gesagt < 30 * 60000) return;
	gesagt = Date.now();
	hinweis(t("Auf dem Server liegt eine neue Fassung dieser Seite, hier läuft noch die alte. Neu laden holt sie. Schnelle VMs und die Server-VM laufen dabei weiter, Privat surfen und VMs im Browser gehen aus."),
		[t("Neu laden"), () => location.reload()]);
}
setTimeout(pruefe, 20000);                    /* erst, wenn die Seite in Ruhe geladen hat */
setInterval(() => document.visibilityState === "visible" && pruefe(), 10 * 60000);
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && Date.now() - zuletzt > 60000 && pruefe());
