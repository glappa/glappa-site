/* bilder.js - das Gesicht jeder VM: ein Logo aus icons.png oder das Icon aus ihrer ISO.
 * icons.png ist eine Reihe aus 16 x 16 Pixel grossen Bildern, pc.png der PC drumherum. */
export const sheet = ["glappa", "ubuntu", "debian", "arch", "alpine", "tux", "windows", "dos", "haiku", "bsd", "cd", "floppy", "bombe", "neu", "mint", "fedora", "huegel"];
/* Ohne eigenes Logo: das ihres Systems. Linux 64 Bit ist ein Alpine, kein Glappa-Linux. */
const vom = { alpine: "alpine", linux64: "alpine", eigenes: "cd", mint: "mint", ubuntu64: "ubuntu", debian64: "debian", iso64: "cd" };
const marks = [                               /* Name der Datei oder der CD -> Logo */
	[/mint/i, "mint"], [/fedora|nobara/i, "fedora"], [/ubuntu|kubuntu|xubuntu|pop.?os|zorin|elementary/i, "ubuntu"], [/debian|antix|knoppix|raspi|mx.?linux/i, "debian"],
	[/arch|manjaro|artix|endeavour|cachy/i, "arch"], [/alpine/i, "alpine"],
	[/windows|win ?(\d|nt|me|xp)|reactos/i, "windows"], [/haiku|beos/i, "haiku"], [/bsd/i, "bsd"], [/dos/i, "dos"],
	[/linux|tiny|core|puppy|slax|slack|gentoo|suse|dsl|nix/i, "tux"],
];
export const guess = (text, other = "cd") => (marks.find(m => m[0].test(text)) || [0, other])[1];

/* c: eine VM oder { logo: "name" } */
export function logo(c) {
	const i = document.createElement("i");
	i.className = "logo";
	if (c.bild) i.style.background = `url(${c.bild}) center / contain no-repeat`;
	else i.style.setProperty("--n", Math.max(0, sheet.indexOf(c.logo || vom[c.os] || c.os)));
	return i;
}
/* Das Logo auf dem Bildschirm eines alten PCs, an oder aus */
export function pc(c, on) {
	const s = document.createElement("span");
	s.className = "pc" + (on ? " an" : "");
	s.append(logo(c));
	return s;
}

/* 64 oder 32 Bit? Steht meistens im Namen, undefined: weiss man nicht */
export const bits = name => /x86.?64|amd64|x64|64.?bit|win(dows)?.?1[01]|aarch64|arm64/i.test(name) ? 64 : /i[3-6]86|\bx86\b|32.?bit|win(dows)?.?(3|9[58]|me\b|nt|2000|xp)|dos/i.test(name) ? 32 : undefined;
/* In eine CD hineinsehen (ISO 9660): ihr Name und ihr Icon. Windows hat es aus autorun.inf,
 * also steht es dort, sonst nehmen wir das erste .ico, das obenauf liegt. */
export async function look(file) {
	const view = async (at, n) => new DataView(await file.slice(at, at + n).arrayBuffer());
	const text = (d, at, n) => String.fromCharCode(...new Uint8Array(d.buffer, at, n)).trim();
	const head = await view(32768, 2048);
	if (head.byteLength < 2048 || text(head, 1, 5) !== "CD001") return { logo: guess(file.name, file.size <= 2949120 ? "floppy" : "cd"), bit: bits(file.name) };
	const out = { logo: guess(file.name + " " + text(head, 40, 32)), bit: bits(file.name + " " + text(head, 40, 32)) };
	const dir = async (at, n) => {
		const d = await view(at * 2048, Math.min(n, 1 << 20)), list = [];
		for (let p = 0, len; p < d.byteLength; p += len || 2048 - p % 2048) {
			if (!(len = d.getUint8(p))) continue;
			list.push({ name: text(d, p + 33, d.getUint8(p + 32)).replace(/\.?;\d+$/, "").toLowerCase(), at: d.getUint32(p + 2, true), n: d.getUint32(p + 10, true) });
		}
		return list;
	};
	try {
		const root = await dir(head.getUint32(158, true), head.getUint32(166, true)), run = root.find(f => f.name === "autorun.inf");
		/* Windows XP und Server 2003 (Kennung WIN51...), auch wenn die Datei anders heisst. Mit 64 Bit haben sie dazu den Ordner AMD64 */
		if (root.some(x => /^win5[12]/.test(x.name))) Object.assign(out, { logo: "windows", xp: true, bit: root.some(x => x.name === "amd64") ? 64 : 32 });
		/* Sagt der Name nichts, sagt es, womit sie startet: EFI/BOOT/BOOTX64.EFI haben nur Systeme mit 64 Bit */
		const ordner = async (wo, name) => { const o = wo?.find(x => x.name === name); return o && dir(o.at, o.n); };
		if (!out.bit && await ordner(await ordner(root, "efi"), "boot").then(b => b?.some(x => x.name === "bootx64.efi"))) out.bit = 64;
		const want = run && /^\s*icon\s*=\s*"?([^",\r\n]+\.ico)/im.exec(text(await view(run.at * 2048, run.n), 0, run.n));
		let f = null, list = root;
		if (want) for (const part of want[1].toLowerCase().split(/[\\/]/).filter(Boolean)) {
			if (f) list = await dir(f.at, f.n);
			if (!(f = list.find(x => x.name === part))) break;
		}
		f ||= root.find(x => x.name.endsWith(".ico"));
		if (!f) return out;
		const img = new Image(), url = URL.createObjectURL(file.slice(f.at * 2048, f.at * 2048 + f.n, "image/x-icon")), c = document.createElement("canvas");
		img.src = url;
		await img.decode();
		c.width = c.height = 32;
		c.getContext("2d").drawImage(img, 0, 0, 32, 32);
		URL.revokeObjectURL(url);
		out.bild = c.toDataURL();
	} catch (e) { /* krumme CD: dann eben das Logo */ }
	return out;
}
