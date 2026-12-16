/* schluessel.js - Passkeys fuer die Server-VM (WebAuthn): anlegen und damit oeffnen. Jeder Passkey geht: Windows Hello, das
 * Handy, ein USB-Schluessel, ein Passwort-Manager (KeePassXC, Bitwarden ...). Er fragt jedes Mal nach PIN, Fingerabdruck
 * oder Gesicht, das verlangt der Server (user verification). Der geheime Teil verlaesst ihn nie. Gegenstueck: _docker/displaygate/server.py. Auch die Secret Page benutzt diese Datei.
 * Beide Funktionen geben einen Satz, wenn es nicht ging, sonst "". */
import { t } from "./sprache.js";

const WEG = "/api/shell/schluessel-";
const b64 = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const roh = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
const ruf = (was, daten = {}) => fetch(WEG + was, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(daten) }).then(r => r.json())
	.catch(() => ({ ok: false, msg: t("Der Glappa-Server antwortet nicht.") }));
const kann = () => !!navigator.credentials?.get && !!window.PublicKeyCredential;
const OHNE = "Dein Browser kann keine Passkeys.", NICHT = "Es kam kein Passkey. Abgebrochen? Sonst fehlt dem Gerät eine PIN, ein Fingerabdruck oder Gesicht, oder der Passwort-Manager hat Passkeys ausgeschaltet.";   /* t() beim Zurueckgeben */

export async function anlegen(name) {
	if (!kann()) return t(OHNE);
	const o = await ruf("neu");
	if (!o.challenge) return o.msg;
	let c;
	try {
		c = await navigator.credentials.create({ publicKey: { ...o, challenge: roh(o.challenge), user: { ...o.user, id: roh(o.user.id) }, excludeCredentials: (o.excludeCredentials || []).map(k => ({ ...k, id: roh(k.id) })) } });
	} catch (e) { return e.name === "InvalidStateError" ? t("Auf diesem Gerät gibt es schon einen Passkey für die VM.") : t(NICHT); }
	if (!c) return NICHT;
	const d = await ruf("fertig", { name, antwort: { id: c.id, rawId: b64(c.rawId), type: c.type, response: { clientDataJSON: b64(c.response.clientDataJSON), attestationObject: b64(c.response.attestationObject) } } });
	return d.ok ? "" : d.msg;
}
export async function oeffnen() {
	if (!kann()) return t(OHNE);
	const o = await ruf("frage");
	if (!o.challenge) return o.msg;
	let c;
	try {
		c = await navigator.credentials.get({ publicKey: { ...o, challenge: roh(o.challenge), allowCredentials: (o.allowCredentials || []).map(k => ({ ...k, id: roh(k.id) })) } });
	} catch { return NICHT; }
	if (!c) return NICHT;
	const r = c.response, d = await ruf("auf", { antwort: { id: c.id, rawId: b64(c.rawId), type: c.type,
		response: { clientDataJSON: b64(r.clientDataJSON), authenticatorData: b64(r.authenticatorData), signature: b64(r.signature), userHandle: r.userHandle ? b64(r.userHandle) : null } } });
	return d.ok ? "" : d.msg;
}
/* Alle Schluessel loeschen: dann gilt wieder das Passwort */
export const weg = async () => { const d = await ruf("weg"); return d.ok ? "" : d.msg; };
