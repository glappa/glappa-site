/* ssh.js - SSH mit Schluessel statt Passwort, fuer die schnellen VMs (vm.js, Bearbeiten, Netzwerk).
 *
 * Ein Schluesselpaar entsteht hier im Browser (WebCrypto, Ed25519). Der private Teil geht nur als Datei oder in die
 * Zwischenablage an den Besucher, gespeichert wird er nirgends, auch nicht im Browser. Die VM bekommt nur den
 * oeffentlichen: Glappa-Linux (64-Bit) ueber den Draht (/etc/glappa/ssh), Mint, Ubuntu und Debian ueber einen Befehl,
 * den die Seite ins Terminal der VM tippt (befehl()). Danach nimmt der SSH-Server dort keine Passwoerter mehr an. */

const enc = new TextEncoder();
const ARTEN = /^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com)$/;
const b64 = u => btoa(String.fromCharCode(...u));
const vonb64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const vonurl = s => vonb64(s.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat(-s.length & 3));
const zahl = n => new Uint8Array([n >>> 24, n >>> 16 & 255, n >>> 8 & 255, n & 255]);
const text = x => { const b = typeof x === "string" ? enc.encode(x) : x; return [zahl(b.length), b]; };   /* SSH "string": Laenge, dann die Bytes */
const zusammen = teile => { const out = new Uint8Array(teile.reduce((n, t) => n + t.length, 0)); let i = 0; for (const t of teile) { out.set(t, i); i += t.length; } return out; };

/* Kommentar am Ende der Zeile: nur, was in jedem Terminal und jeder Shell harmlos ist */
export const sauber = k => (k || "").normalize("NFKD").replace(/[^\w@.-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);

/* Kann dieser Browser Ed25519 erzeugen? (Chrome ab 137, Firefox ab 129, Safari ab 17) */
export async function kann() {
	try { await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]); return true; } catch { return false; }
}

/* Ein neues Paar: { oeffentlich: "ssh-ed25519 AAAA... kommentar", privat: Inhalt der Datei im Format von OpenSSH } */
export async function paar(kommentar) {
	const k = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
	const jwk = await crypto.subtle.exportKey("jwk", k.privateKey), pub = vonurl(jwk.x), seed = vonurl(jwk.d);
	const name = sauber(kommentar) || "glappa";
	const blob = zusammen([...text("ssh-ed25519"), ...text(pub)]);
	const pruef = crypto.getRandomValues(new Uint8Array(4));
	let geheim = zusammen([pruef, pruef, ...text("ssh-ed25519"), ...text(pub), ...text(zusammen([seed, pub])), ...text(name)]);
	geheim = zusammen([geheim, Uint8Array.from({ length: -geheim.length & 7 }, (_, i) => i + 1)]);   /* auffuellen 1, 2, 3 ... auf 8 */
	const datei = zusammen([enc.encode("openssh-key-v1\0"), ...text("none"), ...text("none"), ...text(""), zahl(1), ...text(blob), ...text(geheim)]);
	seed.fill(0);
	return {
		oeffentlich: `ssh-ed25519 ${b64(blob)} ${name}`,
		privat: "-----BEGIN OPENSSH PRIVATE KEY-----\n" + b64(datei).match(/.{1,70}/g).join("\n") + "\n-----END OPENSSH PRIVATE KEY-----\n",
	};
}

/* Eingefuegte oeffentliche Schluessel pruefen: { gut: [Zeilen], schlecht: [Zeilen] }. Nimmt auch "ssh-ed25519 AAAA..." ohne
 * Kommentar und die Zeilen aus einer authorized_keys mit Optionen davor nicht (die gehoeren nicht hierher). */
export function lies(eingabe) {
	const gut = [], schlecht = [];
	for (const z of (eingabe || "").split(/\r?\n/).map(z => z.trim()).filter(z => z && !z.startsWith("#"))) {
		const [art, daten, ...rest] = z.split(/\s+/);
		let ok = ARTEN.test(art) && /^[A-Za-z0-9+/]+={0,3}$/.test(daten || "");
		if (ok) try { const b = vonb64(daten), n = (b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3]) >>> 0; ok = new TextDecoder().decode(b.slice(4, 4 + n)) === art; } catch { ok = false; }
		if (z.includes("PRIVATE KEY")) ok = false;
		(ok ? gut : schlecht).push(ok ? [art, daten, sauber(rest.join(" "))].filter(Boolean).join(" ") : z.slice(0, 40));
	}
	return { gut: [...new Set(gut)], schlecht };
}

/* SHA256:... wie ssh-keygen -l es zeigt, zum Vergleichen */
export async function fingerabdruck(zeile) {
	const h = new Uint8Array(await crypto.subtle.digest("SHA-256", vonb64(zeile.split(" ")[1])));
	return "SHA256:" + b64(h).replace(/=+$/, "");
}

/* Fuer Glappa-Linux (64-Bit): die Zeile an /etc/glappa/draht, "ssh -" heisst keiner */
export const draht = schluessel => "ssh " + (schluessel.length ? b64(enc.encode(schluessel.join("\n"))) : "-");

/* Fuer Mint, Ubuntu und Debian: ein Befehl fuers Terminal der VM. Traegt die Schluessel ein, installiert den SSH-Server, wenn er
 * fehlt, und stellt ihn auf nur Schluessel (00- vor allen anderen Dateien in sshd_config.d, dort gilt der erste Wert). Fragt einmal
 * nach dem Passwort fuer sudo. Am Ende sagt sshd -T, was jetzt gilt. Nur ASCII: die Seite tippt ihn Taste fuer Taste. */
export function befehl(schluessel) {
	const keys = schluessel.map(k => `'${k.replace(/[^\w@.+/= -]/g, "")}'`).join(" ");
	return `for k in ${keys}; do mkdir -p ~/.ssh && chmod 700 ~/.ssh && touch ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && { grep -qxF "$k" ~/.ssh/authorized_keys || echo "$k" >> ~/.ssh/authorized_keys; }; done && sudo sh -c '`
		+ `command -v sshd >/dev/null || { apt-get update -q && apt-get install -y -q openssh-server; }; mkdir -p /etc/ssh/sshd_config.d; `
		+ `printf "PasswordAuthentication no\\nChallengeResponseAuthentication no\\nAuthenticationMethods publickey\\nPermitRootLogin prohibit-password\\n" > /etc/ssh/sshd_config.d/00-glappa.conf; `
		+ `if systemctl is-enabled -q ssh.socket 2>/dev/null; then systemctl start ssh.socket; systemctl try-restart ssh; else systemctl enable -q --now ssh; systemctl restart ssh; fi; `
		+ `mkdir -p /run/sshd; sshd -T 2>/dev/null | grep -qx "authenticationmethods publickey" && echo "SSH: nur noch mit Schluessel." || echo "ACHTUNG: sshd nimmt noch Passwoerter an."'\n`;
}
