/* terminal-sw.js - damit terminal.html auch ohne Internet aufgeht.
 *
 * Immer zuerst das Netz, der Speicher springt nur ein, wenn es weg ist: so sieht
 * niemand eine alte Fassung. Die VM-Platte und das KI-Modell legt die Seite selbst
 * im Browser ab, hier geht es nur um ihre eigenen Dateien.
 */
const NAME = "glappa-terminal";
const eigen = url => url.origin === location.origin && !/^\/(api|netz|alpine|ubuntu|ubuntu-base|debian|debian-security)\//.test(url.pathname)
	&& !url.pathname.startsWith("/term/vm/");

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
/* Was vor dem ersten Einschalten schon geladen war, meldet die Seite nach */
self.addEventListener("message", e => e.waitUntil(caches.open(NAME).then(c =>
	Promise.all(e.data.filter(u => eigen(new URL(u))).map(u => c.add(u).catch(() => {}))))));
self.addEventListener("fetch", e => {
	if (e.request.method !== "GET" || !eigen(new URL(e.request.url))) return;
	e.respondWith((async () => {
		const c = await caches.open(NAME);
		try {
			const r = await fetch(e.request);
			if (r.status === 200) {           /* die alte Fassung derselben Datei (anderes ?...) gleich weg */
				const neu = r.clone();
				e.waitUntil(c.delete(e.request, { ignoreSearch: true }).then(() => c.put(e.request, neu)).catch(() => {}));
			}
			return r;
		} catch (err) {
			const r = await c.match(e.request, { ignoreSearch: e.request.mode === "navigate" });
			if (r) return r;
			throw err;
		}
	})());
});
