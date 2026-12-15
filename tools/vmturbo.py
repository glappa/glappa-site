"""Schnelle VMs: echtes QEMU auf diesem PC statt eines Emulators im Browser. Gehoert zu vmnetz.py.

Eine Webseite kommt nicht an die Virtualisierung des Prozessors, dieses Programm schon. Es startet
QEMU mit KVM (Linux, unter Windows in WSL), WHPX (Windows) oder HVF (Intel-Mac). Dann rechnet die
VM mit echten Kernen und viel Arbeitsspeicher fast so schnell wie der PC selbst. terminal.html
zeigt ihren Bildschirm mit noVNC (term/turbo.js).

Alles unter /netz/turbo/, und nur fuer die Seiten, die vmnetz.handle durchlaesst:
  GET  last                       was jede laufende VM gerade an Prozessor und Arbeitsspeicher kostet
  GET  info                       was dieser PC kann, was laeuft, was gerade geladen wird
  POST laden  {"art"}             Betriebssystem holen (mint, ubuntu, debian) oder eine fertige Grundplatte
                                  (glappa64, privat64, von GitHub), geprueft mit SHA-256
  POST iso?name=...               eigenes ISO hochladen, der Rumpf ist die Datei
  POST start  {"id", "mem", "cpus", "platte", "iso", "profil", "bild", "basis", "cmdline", "fluechtig", "daten", "karte"}
                                  profil: linux (virtio), kompatibel (Windows) oder alt (alles mit 32 Bit: PC mit IDE),
                                  fluechtig: ihre Platte ist nach dem Ausschalten geloescht, bild: [breite, hoehe]
                                  des Fensters, so gross wird der Bildschirm. basis: eine Grundplatte aus
                                  ~/glappa-vms/basis (Glappa-Linux (64-Bit)), die VM bekommt darueber ihre eigene
                                  Platte, QEMU startet den Kernel daneben mit cmdline (nur glappa.*=...).
                                  privat64 (Privat surfen) bekommt keine: ihre Platte ist nur lesbar, alles
                                  liegt in ihrem Arbeitsspeicher, und sie endet, wenn keiner mehr zusieht. Mit daten
                                  bekommt sie eine zweite, verschluesselte Platte, nur fuer die Dateien des Benutzers.
                                  karte: Name und Einstellungen der VM, liegen dann als ID.karte neben ihrer Platte. So
                                  zeigt sie auch ein anderer Browser oder eine andere Adresse in der Uebersicht (info).
  POST stopp  {"id", "hart"}      wie der Ein-Aus-Knopf am PC, hart: Stecker ziehen
  POST weg    {"id"}              ihre Platte loeschen
  WS   bild?id=...                der Bildschirm (VNC) fuer noVNC
  WS   draht?id=...               Zeilen hin und her mit /etc/glappa/draht in der VM: damit steuert die Leiste
                                  der Webseite das dwm in Glappa-Linux (64-Bit) (ein Fenstermanager fuer alles)
  POST datei?id=&name=&nr=&von=   eine Datei in die VM legen (nr von: die wievielte von wie vielen), der Rumpf ist sie.
                                  Glappa-Linux (64-Bit) nimmt sie ueber seinen Anschluss glappa.post (~/Downloads),
                                  jedes andere System bekommt sie als CD ins Laufwerk, dafuer braucht es nichts
  GET  datei?id=&nr=              eine Datei, die die VM mit "runterladen" herausgibt
  POST netz   {"id", "an"}        ihr Netzwerkkabel ziehen und wieder stecken
  POST ports  {"id", "ports"}     genau diese Ports der VM unter der Adresse dieses PCs im lokalen Netz oeffnen
Liegt eine VM auf einer aelteren Grundplatte als der neuesten, bringt umzug() sie beim Einschalten auf deren
Stand (etc/glappa/umzug darin). Ihre Platte baut weiter auf der alten auf, ID.stand merkt sich den neuen.
Platten (qcow2) und ISOs liegen in ~/glappa-vms, unter Windows mit WSL dort in WSL. Grundplatten liegen
in basis/NAME-FASSUNG/ (glappa64.qcow2, vmlinuz, initramfs), die neueste Fassung steht in basis/NAME.aktuell,
welche eine VM benutzt, in ihrer ID.basis (die Module im System muessen zum Kernel passen).
QEMU bindet VNC und QMP nur an 127.0.0.1, an das Bild kommt man nur ueber diesen WebSocket."""
import gzip, hashlib, http.client, json, os, re, secrets, shutil, socket, struct, ssl, subprocess, sys, tarfile, threading, time, urllib.parse, urllib.request

WIN = sys.platform == 'win32'
BASEN, FLUECHTIG = ('glappa64', 'privat64'), ('privat64',)   # fluechtig: hinterlaesst auf diesem PC nichts
# Grundplatten zum Herunterladen, gebaut mit _docker/glappa-turbo und _docker/glappa-privat: Fassung, SHA-256 des Archivs, MB
FERTIG_VON = 'https://github.com/glappa/glappa-site/releases/download/grundplatten-2026-12-14/'
FERTIG = {'glappa64': ('338e6fc6722c', 'd3853efca54d684ad761e13f691d7c18d246d5af461c36e3ccefa20728033a0f', 418),
          'privat64': ('1a076dbbf72d', 'db8482935389982babdabc405cabb061eef617415870c56ea97ef814686461c4', 444),
          # unser QEMU (_docker/glappa-qemu): zeichnet auf der Grafikkarte, Bild bis 240 Hz, viel Bewegung als H.264
          'qemu': ('d05d13f2c96f', '9de80a59067989cab0c1089f1fc76454ecd4f8894d90383f2ab2a931342cf3c4', 24)}
ORDNER = 'glappa-vms'
TLS = ssl.create_default_context()
if WIN:                                  # nur die Wurzeln von Windows: daneben liegen oft abgelaufene
    TLS = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    for cert, kind, _ in ssl.enum_certificates('ROOT'):
        if kind == 'x509_asn':
            try:
                TLS.load_verify_locations(cadata=cert)
            except ssl.SSLError:
                pass


def lauf(argv, **kw):
    return subprocess.run(argv, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0, **kw)


def holen(url, timeout=30, ab=0):
    """ab: erst ab diesem Byte (ein abgebrochener Download geht dort weiter)"""
    kopf = {'User-Agent': 'glappa-vm', **({'Range': f'bytes={ab}-'} if ab else {})}
    return urllib.request.urlopen(urllib.request.Request(url, headers=kopf), timeout=timeout, context=TLS)


def lesen(url):
    """Eine kleine Textdatei. Manche Server packen sie mit gzip, auch ungefragt"""
    with holen(url, 15) as r:
        b = r.read()
    return (gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b).decode('utf-8', 'replace')


def ram_hier():
    """MB Arbeitsspeicher dieses Rechners"""
    if WIN:
        import ctypes

        class M(ctypes.Structure):
            _fields_ = [('l', ctypes.c_ulong), ('last', ctypes.c_ulong), ('ram', ctypes.c_ulonglong)] + [(f'x{i}', ctypes.c_ulonglong) for i in range(6)]
        m = M()
        m.l = ctypes.sizeof(M)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ram >> 20
    if sys.platform == 'darwin':
        return int(lauf(['sysctl', '-n', 'hw.memsize']).stdout or 0) >> 20
    return int(re.search(r'MemTotal:\s+(\d+)', open('/proc/meminfo').read())[1]) >> 10


class Wirt:
    """Wo QEMU laeuft: hier, oder unter Windows in WSL, weil es dort KVM gibt.
    ordner: wie Python ihn sieht, qordner: wie QEMU ihn sieht."""
    def __init__(self):
        self.wsl, self.qemu, self.img, self.accel, self.hinweis = False, None, None, None, ''
        self.kerne, self.ram = os.cpu_count() or 2, ram_hier()
        self.ordner = self.qordner = os.path.join(os.path.expanduser('~'), ORDNER)
        w = self.wsl_pruefen() if WIN else None
        exe = shutil.which('qemu-system-x86_64') or (WIN and next((p for p in (r'C:\Program Files\qemu\qemu-system-x86_64.exe',) if os.path.exists(p)), None))
        if w and w['kvm']:
            self.mit_wsl(w, 'kvm')
        elif exe and WIN and self.whpx(exe):
            self.qemu, self.img, self.accel = exe, os.path.join(os.path.dirname(exe), 'qemu-img.exe'), 'whpx'
        elif exe and not WIN:
            self.qemu, self.img = exe, shutil.which('qemu-img')
            self.accel = 'kvm' if os.access('/dev/kvm', os.R_OK | os.W_OK) else \
                'hvf' if sys.platform == 'darwin' and os.uname().machine == 'x86_64' else 'tcg'
            if self.accel == 'tcg' and os.path.exists('/dev/kvm'):
                self.hinweis = 'KVM ist da, aber gesperrt: sudo usermod -aG kvm $USER, dann neu anmelden.'
        elif w:
            self.mit_wsl(w, 'tcg')
            if w['dev']:
                self.hinweis = f'KVM ist in WSL da, aber gesperrt. Einmal in PowerShell: wsl -u root usermod -aG kvm {w["user"]}'
        elif exe:
            self.qemu, self.img, self.accel = exe, os.path.join(os.path.dirname(exe), 'qemu-img.exe'), 'tcg'
            self.hinweis = 'Ohne WHPX rechnet QEMU langsam. Windows-Feature „Windows-Hypervisorplattform“ einschalten.'
        if not self.qemu:
            self.hinweis = 'QEMU fehlt. Linux: Paket qemu-system-x86. Windows: QEMU von qemu.org oder in WSL. Mac: brew install qemu.'
        os.makedirs(os.path.join(self.ordner, 'iso'), exist_ok=True) if self.qemu and not self.wsl else None
        # gemeinsame Zwischenablage: kann QEMU ab 6.1, aber nicht jedes ist damit gebaut
        self.ablage = bool(self.qemu) and 'qemu-vdagent' in lauf(self.cmd([self.qemu, '-chardev', 'help']), timeout=20).stdout

    def wsl_pruefen(self):
        if not shutil.which('wsl.exe'):
            return None
        r = lauf(['wsl.exe', '-e', 'sh', '-c', 'command -v qemu-system-x86_64; command -v qemu-img; [ -w /dev/kvm ] && echo kvm; '
                  '[ -e /dev/kvm ] && echo dev; nproc; awk "/MemTotal/ { print int(\\$2 / 1024) }" /proc/meminfo; id -un; '
                  f'mkdir -p ~/{ORDNER}/iso && wslpath -w ~/{ORDNER} && echo ~/{ORDNER}'], timeout=30)
        z = r.stdout.split('\n')
        if r.returncode or not z[0].startswith('/'):
            return None
        kvm = 'kvm' in z
        rest = [x for x in z[2:] if x and x not in ('kvm', 'dev')]
        return {'qemu': z[0], 'img': z[1], 'kvm': kvm, 'dev': 'dev' in z, 'kerne': int(rest[0]), 'ram': int(rest[1]), 'user': rest[2],
                'ordner': rest[3], 'qordner': rest[4]}

    def mit_wsl(self, w, accel):
        self.wsl, self.qemu, self.img, self.accel = True, w['qemu'], w['img'], accel
        self.kerne, self.ram, self.ordner, self.qordner = w['kerne'], w['ram'], w['ordner'], w['qordner']

    def whpx(self, exe):
        """Laesst sich WHPX wirklich einschalten? Dafuer kurz eine leere Maschine starten."""
        try:
            r = lauf([exe, '-accel', 'whpx', '-machine', 'none', '-display', 'none', '-S', '-monitor', 'none'], timeout=4)
            return 'whpx' not in (r.stderr or '').lower()
        except subprocess.TimeoutExpired:
            return True                  # laeuft und wartet: geht

    def cmd(self, argv):
        return ['wsl.exe', '-e'] + argv if self.wsl else argv

    def q(self, *teile):
        return '/'.join((self.qordner,) + teile) if self.wsl or not WIN else os.path.join(self.qordner, *teile)

    def p(self, *teile):
        return os.path.join(self.ordner, *teile)


# ── Betriebssysteme: immer die neueste Fassung von der offiziellen Quelle, gegen ihre SHA-256 geprueft ──
# Je System: Server (der offizielle zuerst, dahinter Spiegel), Muster der Ordner je Fassung (None: es gibt nur die aktuelle),
# welche davon in Frage kommen, Datei mit den Pruefsummen, Name des Abbilds. Antwortet ein Server gerade nicht oder bricht
# mittendrin ab, geht es beim naechsten weiter, an derselben Stelle.
QUELLEN = {
    'mint': (['https://pub.linuxmint.io/stable/', 'https://mirrors.edge.kernel.org/linuxmint/stable/', 'https://ftp.fau.de/mint/iso/stable/',
              'https://mirror.netcologne.de/linuxmint/iso/stable/', 'https://mirrors.kernel.org/linuxmint/stable/'],
             r'href="(\d+(?:\.\d+)*)/"', None, 'sha256sum.txt', r'linuxmint-[\d.]+-xfce-64bit\.iso'),
    'ubuntu': (['https://releases.ubuntu.com/'], r'href="(\d\d\.04(?:\.\d+)?)/"', lambda v: int(v[:2]) % 2 == 0,   # nur LTS: gerades Jahr, April
               'SHA256SUMS', r'ubuntu-[\d.]+-desktop-amd64\.iso'),
    'debian': (['https://cdimage.debian.org/debian-cd/current-live/amd64/iso-hybrid/'], None, None, 'SHA256SUMS', r'debian-live-[\d.]+-amd64-xfce\.iso'),
}
nummern = lambda v: [int(x) for x in re.findall(r'\d+', v)]


def quelle(art):
    """([urls], sha256, dateiname) des Abbilds, die urls in der Reihenfolge, in der man es versucht"""
    if art in FERTIG:
        name = f'{art}-{FERTIG[art][0]}.tar'
        return [FERTIG_VON + name], FERTIG[art][1], name
    server, ordner, nur, summen, muster = QUELLEN[art]
    fehler = ValueError('nichts gefunden')
    for i, s in enumerate(server):
        try:
            v = max({v for v in re.findall(ordner, lesen(s)) if not nur or nur(v)}, key=nummern) + '/' if ordner else ''
            for z in lesen(s + v + summen).splitlines():
                m = re.fullmatch(r'([0-9a-f]{64})\s+\*?(' + muster + ')', z.strip())
                if m:
                    return [x + v + m[2] for x in server[i:] + server[:i]], m[1], m[2]
        except (OSError, ValueError, http.client.HTTPException) as e:     # dieser antwortet gerade nicht: der naechste
            fehler = e
    raise fehler


def cd_abbild(ziel, dateien):
    """Eine Daten-CD (ISO 9660 mit Joliet fuer die richtigen Namen) mit diesen Dateien im Hauptordner. dateien: [(name, pfad)]"""
    S = 2048
    auf = lambda n: -(-n // S)
    beide = lambda n, art: struct.pack('<' + art, n) + struct.pack('>' + art, n)   # ISO will Zahlen in beiden Reihenfolgen
    jetzt = time.gmtime()
    datum = struct.pack('BBBBBBb', jetzt.tm_year - 1900, *jetzt[1:6], 0)
    lang = time.strftime('%Y%m%d%H%M%S00', jetzt).encode() + b'\0'

    def eintrag(name, wo, n, ordner=False):
        z = struct.pack('BB', 33 + len(name) + (len(name) + 1) % 2, 0) + beide(wo, 'I') + beide(n, 'I') + datum + bytes([2 if ordner else 0, 0, 0]) + beide(1, 'H')
        return (z + bytes([len(name)]) + name).ljust(z[0], b'\0')

    def ordner(namen, wo, gross):          # ein Eintrag darf nicht ueber eine Sektorgrenze gehen
        out = eintrag(b'\0', wo, gross, True) + eintrag(b'\1', wo, gross, True)
        for name, (start, n) in sorted(zip(namen, orte)):
            e = eintrag(name, start, n)
            if len(out) % S + len(e) > S:
                out += bytes(S - len(out) % S)
            out += e
        return out + bytes(-len(out) % S)

    def kopf(art, name, wo, gross, pfade):
        utf = art == 2
        text = lambda t, n: t.encode('utf-16-be').ljust(n, b'\0')[:n] if utf else t.encode().ljust(n)[:n]
        return (bytes([art]) + b'CD001\1\0' + text('', 32) + text(name, 32) + bytes(8) + beide(alles, 'I') + (b'%/E' if utf else b'').ljust(32, b'\0') + beide(1, 'H') + beide(1, 'H') +
                beide(S, 'H') + beide(10, 'I') + struct.pack('<II', pfade, 0) + struct.pack('>II', pfade + 1, 0) + eintrag(b'\0', wo, gross, True) +
                text('', 128) * 4 + text('', 37) * 3 + lang * 2 + b'0' * 16 + b'\0' + lang + b'\1').ljust(S, b'\0')
    gross = [os.path.getsize(p) for _, p in dateien]
    iso = [b'D%07d.BIN;1' % i for i in range(len(dateien))]
    joliet = [n.encode('utf-16-be') + ';1'.encode('utf-16-be') for n, _ in dateien]
    orte = [(0, 0)] * len(dateien)
    laenge = [len(ordner(x, 0, 0)) for x in (iso, joliet)]
    wo = [23, 23 + laenge[0] // S]
    pos, orte = wo[1] + laenge[1] // S, []
    for n in gross:
        orte.append((pos, n))
        pos += max(1, auf(n))
    alles = pos
    with open(ziel, 'wb') as f:
        f.write(bytes(16 * S) + kopf(1, 'VOM_PC', wo[0], laenge[0], 19) + kopf(2, 'Vom PC', wo[1], laenge[1], 21) + (b'\xffCD001\1').ljust(S, b'\0'))
        for w in wo:
            for o in '<>':
                f.write((b'\1\0' + struct.pack(o + 'IH', w, 1) + b'\0\0').ljust(S, b'\0'))
        f.write(ordner(iso, wo[0], laenge[0]) + ordner(joliet, wo[1], laenge[1]))
        for (_, pfad), (start, n) in zip(dateien, orte):
            f.seek(start * S)
            with open(pfad, 'rb') as d:
                shutil.copyfileobj(d, f, 1 << 20)
        f.truncate(alles * S)


class Tuer:
    """Ein offener Port im lokalen Netz: was dort ankommt, geht weiter an QEMU (hostfwd, nur auf 127.0.0.1)"""
    def __init__(self, ip, port, innen, lebt):
        self.innen, self.lebt, self.sock = innen, lebt, None
        for aussen in (port, port + 10000, 0):       # belegt: 22 liegt dann auf 10022, wie bei den VMs im Browser
            t = socket.socket()
            try:
                t.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if WIN else socket.SO_REUSEADDR, 1)
                t.bind((ip, aussen if aussen < 65536 else 0))
                t.listen(16)
                self.sock = t
                break
            except OSError:
                t.close()
        if not self.sock:
            raise OSError('kein Port frei')
        self.aussen = self.sock.getsockname()[1]
        self.sock.settimeout(15)
        threading.Thread(target=self.warten, daemon=True).start()

    def warten(self):
        while True:
            try:
                a, _ = self.sock.accept()
            except socket.timeout:
                if self.lebt():
                    continue
                return self.zu()                     # die VM ist aus
            except OSError:
                return
            threading.Thread(target=self.reichen, args=(a,), daemon=True).start()

    def reichen(self, a):
        try:
            b = socket.create_connection(('127.0.0.1', self.innen), 5)
        except OSError:
            return a.close()

        def pumpe(x, y):
            try:
                while d := x.recv(1 << 16):
                    y.sendall(d)
                y.shutdown(socket.SHUT_WR)
            except OSError:
                for s in (x, y):
                    s.close()
        for s in (a, b):
            s.settimeout(None)
        t = threading.Thread(target=pumpe, args=(a, b), daemon=True)
        t.start()
        pumpe(b, a)
        t.join()
        a.close()
        b.close()

    def zu(self):
        self.sock.close()


class Turbo:
    def eigenes(self):
        """Unser eigenes QEMU (_docker/glappa-qemu), wie QEMUs Seite es sieht: zeichnet auf der Grafikkarte und schickt bis zu
        240 Bilder in der Sekunde. Nur fuer Linux und WSL, sonst das, was installiert ist."""
        w = self.wirt
        if not w or w.accel != 'kvm':
            return None
        try:
            v = open(w.p('qemu.aktuell')).read().strip()
        except OSError:
            return None
        return w.q(f'qemu-{v}', 'qemu') if re.fullmatch(r'[0-9a-f]{12}', v) and os.path.exists(w.p(f'qemu-{v}', 'qemu')) else None

    def karte(self):
        """Welche Grafikkarte zeichnet fuer die VMs, und klappt es hier ueberhaupt? Jeder PC ist anders, darum probiert es unser
        QEMU einmal aus, statt zu raten: {name, wahl (fuer GLAPPA_GPU), knoten} oder {} (dann rechnet der Prozessor die Bilder).
        Mehrere Karten: die staerkste zuerst, die eingebaute des Prozessors zuletzt. Gemerkt, solange sich nichts aendert."""
        eigen, w = self.eigenes(), self.wirt
        if not eigen:
            return {}
        if getattr(self, '_karte', (None,))[0] == eigen:
            return self._karte[1]
        rang = lambda n: next((i for i, m in enumerate((r'nvidia|geforce|quadro|rtx', r'radeon (rx|pro)|instinct', r'\barc\b', r'amd|radeon|ati ', r'intel')) if re.search(m, n.lower())), 9)
        proben = [({}, [])]
        if w.wsl:                                # Windows fragen, was im PC steckt. Mesa nimmt in WSL sonst die erstbeste.
            r = subprocess.run(['powershell', '-NoProfile', '-Command', '(Get-CimInstance Win32_VideoController).Name'], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            namen = sorted((n.strip() for n in (r.stdout or '').splitlines() if n.strip()), key=rang)
            proben = [({'wahl': n}, []) for n in namen if rang(n) < 9] + proben
        else:                                    # Linux: jede Karte hat ihren Renderknoten
            hersteller = {'0x10de': 'nvidia', '0x1002': 'radeon rx', '0x8086': 'intel'}
            knoten = []
            for k in sorted(os.listdir('/dev/dri')) if os.path.isdir('/dev/dri') else []:
                try:
                    if k.startswith('renderD'):
                        knoten.append((rang(hersteller.get(open(f'/sys/class/drm/{k}/device/vendor').read().strip(), '')), '/dev/dri/' + k))
                except OSError:
                    pass
            proben = [({'knoten': k}, [f'rendernode={k}']) for _, k in sorted(knoten)] + proben
        gefunden = {}
        for p, extra in proben:
            try:
                r = lauf(w.cmd(['env', *([f'GLAPPA_GPU={p["wahl"]}'] if 'wahl' in p else []), 'timeout', '15', eigen, '-M', 'none', '-nodefaults', '-display', ','.join(['egl-headless', *extra]),
                                '-monitor', 'stdio']), input='quit\n', timeout=20)
            except subprocess.TimeoutExpired:
                continue
            m = re.search(r'egl: (.+)', r.stderr or '')
            if r.returncode == 0 and m and not re.search(r'llvmpipe|softpipe|swrast|not |failed|no ', m[1]):
                name = re.sub(r'^D3D12 \((.*)\)$', r'\1', m[1]).split('/')[0].strip()
                gefunden = {**p, 'name': name}
                break
        self._karte = (eigen, gefunden)
        return gefunden

    def __init__(self):
        self.wirt, self.vms, self.laden, self.lock = None, {}, {}, threading.Lock()

    def w(self, neu=False):
        if neu or not self.wirt:
            self.wirt = Wirt()
            self.finden()
        return self.wirt

    # ── was laeuft ──
    def finden(self):
        """VMs, die schon liefen, bevor dieses Programm (neu) startete, wieder aufnehmen"""
        w = self.wirt
        if not w.qemu:
            return
        r = lauf(w.cmd(['ps', '-eo', 'args']) if w.wsl or not WIN else ['wmic', 'process', 'get', 'commandline'], timeout=20)
        hier = w.q('').replace('\\', '/')         # nur VMs aus dem eigenen Ordner: ein zweites Hilfsprogramm (anderer ORDNER) laesst fremde in Ruhe
        for z in (r.stdout or '').splitlines():
            m = re.search(r'-name glappa-([a-z0-9]+) .*-vnc 127\.0\.0\.1:(\d+)\S* .*-qmp tcp:127\.0\.0\.1:(\d+)', z)
            if m and m[1] not in self.vms and hier in z.replace('\\', '/'):
                self.vms[m[1]] = vm = {'n': int(m[2]), 'qmp': int(m[3]), 'proc': None, 'seit': time.time(), 'post': 'name=glappa.post' in z, 'cd': 'id=post' in z, 'ton': 'audiodev=ton' in z, 'gpu': 'egl-headless' in z}
                if any(f'/basis/{b}-' in z for b in FLUECHTIG):
                    vm['privat'] = True
                    self.zuschauen(vm, sanft=f'/{m[1]}.qcow2' in z)
                elif os.path.exists(w.p(f'{m[1]}.fluechtig')):
                    self.zuschauen(vm, i=m[1])
        for f in os.listdir(w.ordner) if os.path.isdir(w.ordner) else []:    # Reste von fluechtigen VMs, falls der PC dabei ausging
            if f.endswith('.fluechtig') and f[:-10] not in self.vms and time.time() - os.path.getmtime(w.p(f)) > 60:
                self.loeschen(f[:-10])

    def qmp(self, vm, *befehle):
        try:
            with socket.create_connection(('127.0.0.1', vm['qmp']), 3) as s:
                f = s.makefile('rwb')
                f.readline()
                out = None
                for b in ('qmp_capabilities',) + befehle:       # ein Name, oder (Name, Angaben)
                    f.write(json.dumps({'execute': b} if isinstance(b, str) else {'execute': b[0], 'arguments': b[1]}).encode() + b'\n')
                    f.flush()
                    while 'return' not in (out := json.loads(f.readline())) and 'error' not in out:
                        pass
                return out.get('return')
        except (OSError, ValueError):
            return None

    def lebt(self, vm):
        if vm.get('proc') and vm['proc'].poll() is not None:
            return False
        return self.qmp(vm, 'query-status') is not None or time.time() - vm['seit'] < 20

    def last(self):
        """Was jede laufende VM diesen PC gerade kostet: {id: {cpu (Prozent ihrer Kerne), ram (MB), kerne, mem, seit (s)}}. Gemessen von
        aussen am QEMU-Prozess, geht also mit jedem Betriebssystem darin. Nicht unter Windows ohne WSL und auf dem Mac."""
        w, out = self.wirt, {}
        if not w or not w.qemu or not self.vms or not (w.wsl or sys.platform.startswith('linux')):
            return out
        r = lauf(w.cmd(['sh', '-c', 'for p in $(pgrep -f "^[^ ]*(qemu-system-x86_64|ld-linux-x86-64.so.2) .*-name glappa-"); do '
                        'echo "$(cut -d. -f1 /proc/uptime) $(cut -d" " -f14,15,22,24 /proc/$p/stat) $(tr "\\0" " " < /proc/$p/cmdline | cut -c1-1500)"; done 2>/dev/null']), timeout=10)
        for z in (r.stdout or '').splitlines():
            m = re.match(r'(\d+) (\d+) (\d+) (\d+) (\d+) .*?-name glappa-([a-z0-9]+) .*-smp (\d+)\S* -m (\d+)', z)
            vm = m and self.vms.get(m[6])
            if not vm:
                continue
            t, ticks, (t0, ticks0, cpu) = time.time(), int(m[2]) + int(m[3]), vm.get('last', (0, 0, None))
            if t - t0 > 0.8:
                cpu = None if not t0 else max(0, min(100, round((ticks - ticks0) / (t - t0) / int(m[7]))))
                vm['last'] = (t, ticks, cpu)
            out[m[6]] = {'cpu': cpu, 'ram': int(m[5]) >> 8, 'kerne': int(m[7]), 'mem': int(m[8]), 'seit': int(m[1]) - int(m[4]) // 100}
        return out

    def info(self, neu):
        w = self.w(neu)
        with self.lock:
            for i in [i for i, vm in self.vms.items() if not self.lebt(vm)]:
                del self.vms[i]
        isos = sorted(f for f in os.listdir(w.p('iso')) if f.endswith(('.iso', '.img'))) if w.qemu and os.path.isdir(w.p('iso')) else []
        return {'qemu': bool(w.qemu), 'accel': w.accel, 'wsl': w.wsl, 'kerne': w.kerne, 'ram': w.ram, 'ordner': w.ordner, 'hinweis': w.hinweis, 'ablage': w.ablage, 'befehl': self.befehl(),
                'laufen': {i: {'seit': vm['seit'], 'geht': bool(vm.get('geht')), 'netz': vm.get('netz', True), 'gpu': bool(vm.get('gpu'))} for i, vm in self.vms.items()}, 'laden': self.laden, 'isos': isos,
                'platten': {f[:-6]: os.path.getsize(w.p(f)) >> 20 for f in os.listdir(w.ordner) if f.endswith('.qcow2')} if w.qemu and os.path.isdir(w.ordner) else {},
                'karten': self.karten(),
                'ladbar': {n: mb for n, (_, _, mb) in FERTIG.items() if not (self.fassung(n) if n in BASEN else self.eigenes() or w.accel != 'kvm' or os.path.exists(w.p('qemu.aus')))} if w.qemu else {},
                'schnell': bool(self.eigenes()), 'karte': self.karte().get('name', ''),
                'fassungen': {f[:-6]: open(w.p(f[:-6] + '.stand') if os.path.exists(w.p(f[:-6] + '.stand')) else w.p(f)).read().strip()
                              for f in os.listdir(w.ordner) if f.endswith('.basis')} if w.qemu and os.path.isdir(w.ordner) else {},
                'draht': [d.split('-')[1] for d in (os.listdir(w.p('basis')) if w.qemu and os.path.isdir(w.p('basis')) else [])
                          if '-' in d and os.path.exists(w.p('basis', d, 'draht'))],   # Grundplatten, deren dwm die Webseite steuern kann
                'basen': {n: self.fassung(n) for n in BASEN if self.fassung(n)} if w.qemu else {}}

    def karten(self):
        """{id: was die Seite ueber die VM wissen muss} fuer jede Platte hier, ausser den fluechtigen. Von vor den Karten
        (Dezember 2026) ist nur bekannt, ob es ein Glappa-Linux (64-Bit) ist."""
        w, out = self.wirt, {}
        for f in os.listdir(w.ordner) if w.qemu and os.path.isdir(w.ordner) else []:
            i = f[:-6]
            if not f.endswith('.qcow2') or os.path.exists(w.p(f'{i}.fluechtig')):
                continue
            try:
                with open(w.p(f'{i}.karte'), encoding='utf-8') as k:
                    out[i] = json.load(k)
            except (OSError, ValueError):
                if os.path.exists(w.p(f'{i}.basis')):
                    out[i] = {'os': 'glappa64'}
        return out

    def befehl(self):
        """Wie man dieses Programm hier startet. Die Seite merkt es sich und zeigt es, wenn es einmal nicht laeuft"""
        teile = ['python', os.path.abspath(sys.modules['__main__'].__file__), *sys.argv[1:]]
        return ' '.join(f'"{t}"' if ' ' in t else t for t in teile)

    def fassung(self, name, vm=None, platte=False):
        """Welche Grundplatte: die, deren Stand die VM schon hat, sonst die neueste. platte: worauf sie liegt"""
        for f in ([f'{vm}.basis'] if platte else [f'{vm}.stand', f'{vm}.basis'] if vm else []) + [os.path.join('basis', f'{name}.aktuell')]:
            try:
                v = open(self.wirt.p(f)).read().strip()
            except OSError:
                continue
            if re.fullmatch(r'[0-9a-f]{12}', v) and os.path.exists(self.wirt.p('basis', f'{name}-{v}', 'vmlinuz')):
                return v
        return None

    # ── Betriebssystem holen ──
    def holen_los(self, art):
        if art not in ('mint', 'ubuntu', 'debian', *FERTIG) or self.laden.get(art, {}).get('teil') is not None:
            return
        self.laden[art] = {'teil': 0, 'ganz': 0}
        threading.Thread(target=self.holen, args=(art,), daemon=True).start()

    def holen(self, art):
        z = self.laden[art]
        try:
            try:
                urls, sha, name = quelle(art)
            except (OSError, ValueError, http.client.HTTPException):
                # Kein Server antwortet: Liegt das System schon hier (geprueft, als es kam), reicht das, die neueste Fassung
                ordner, muster = self.wirt.p('iso'), QUELLEN.get(art, [None] * 5)[4]
                da = sorted((f for f in os.listdir(ordner) if re.fullmatch(muster, f)), key=nummern) if muster and os.path.isdir(ordner) else []
                if not da:
                    raise
                z.update(teil=None, fertig=da[-1])
                return
            ziel = self.wirt.p('basis' if art in BASEN else '' if art in FERTIG else 'iso', name)
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            if os.path.exists(ziel) or (self.fassung(art) if art in BASEN else art in FERTIG and self.eigenes()):
                z.update(teil=None, fertig=name)
                return
            h, teil = hashlib.sha256(), ziel + '.teil'
            if os.path.exists(teil):              # vom letzten Mal abgebrochen: es geht dort weiter
                with open(teil, 'rb') as f:
                    while b := f.read(1 << 20):
                        h.update(b)
            with open(teil, 'ab') as f:
                z['teil'], fehler = f.tell(), None
                for url in urls * 3:              # jeder Server bis zu dreimal, immer ab da, wo es abbrach
                    try:
                        with holen(url, 60, f.tell()) as r:
                            if f.tell() and r.status != 206:   # der kann nicht mittendrin anfangen: von vorn
                                f.seek(0)
                                f.truncate()
                                h, z['teil'] = hashlib.sha256(), 0
                            z['ganz'] = f.tell() + int(r.headers.get('Content-Length') or 0)
                            while b := r.read(1 << 20):
                                f.write(b)
                                h.update(b)
                                z['teil'] += len(b)
                        if f.tell() >= z['ganz']:
                            break
                        fehler = OSError('die Verbindung brach ab')
                    except (OSError, http.client.HTTPException) as e:   # auch: mittendrin abgerissen
                        if getattr(e, 'code', 0) == 416:   # schon alles da, die Pruefsumme sagt, ob es stimmt
                            break
                        fehler = e
                    time.sleep(2)
                else:
                    raise OSError(f'kein Server liefert es gerade, es geht beim nächsten Versuch weiter ({fehler})')
            if h.hexdigest() != sha:
                os.remove(teil)
                raise ValueError('Prüfsumme stimmt nicht, nichts übernommen')
            if art in FERTIG:
                self.auspacken(art, teil)
            else:
                os.replace(teil, ziel)
            z.update(teil=None, fertig=name)
        except Exception as e:           # noqa: BLE001 - jeder Fehler landet bei der Seite
            z.update(teil=None, fehler=str(e)[:200])

    def auspacken(self, name, archiv):
        """Eine Grundplatte an ihren Platz legen. Nur einfache Dateien, und erst ganz zum Schluss gilt sie (NAME.aktuell)"""
        v = FERTIG[name][0]
        if name == 'qemu':                       # viele Dateien mit Rechten: das packt Linux selbst aus
            ziel = self.wirt.q(f'qemu-{v}')
            r = lauf(self.wirt.cmd(['sh', '-c', 'rm -rf "$1.neu" && mkdir "$1.neu" && tar -xf "$2" -C "$1.neu" && rm -rf "$1" && mv "$1.neu" "$1" && "$1/qemu" --version', 'sh', ziel, self.wirt.q(os.path.basename(archiv))]), timeout=300)
            os.remove(archiv)
            if r.returncode:
                raise ValueError('läuft hier nicht: ' + (r.stderr or r.stdout)[-150:])
            with open(self.wirt.p('qemu.aktuell'), 'w') as f:
                f.write(v)
            return
        ordner = self.wirt.p('basis', f'{name}-{v}')
        os.makedirs(ordner, exist_ok=True)
        with tarfile.open(archiv) as t:
            for e in t:
                if e.isfile() and re.fullmatch(r'\w[\w.-]*', e.name):
                    with t.extractfile(e) as a, open(os.path.join(ordner, e.name), 'wb') as b:
                        shutil.copyfileobj(a, b, 1 << 20)
        with open(self.wirt.p('basis', f'{name}.aktuell'), 'w') as f:
            f.write(v)
        os.remove(archiv)

    def hochladen(self, h, name):
        name = re.sub(r'[^A-Za-z0-9._-]', '_', os.path.basename(name))[:80]
        if not name.lower().endswith(('.iso', '.img')):
            return {'fehler': 'Nur .iso oder .img'}
        n, ziel = int(h.headers.get('Content-Length', 0)), self.w().p('iso', name)
        with open(ziel + '.teil', 'wb') as f:
            while n > 0:
                b = h.rfile.read(min(n, 1 << 20))
                if not b:
                    break
                f.write(b)
                n -= len(b)
        if n:
            os.remove(ziel + '.teil')
            return {'fehler': 'abgebrochen'}
        os.replace(ziel + '.teil', ziel)
        return {'ok': name}

    # ── Starten und Stoppen ──
    def datei(self, i, art, text):
        """Eine Datei, die nur der eigene Benutzer lesen kann, fuer QEMU (Passwort der Platte, Konto). Unter Windows
        legt WSL sie an, dort gelten die Rechte. start() loescht sie, sobald QEMU sie gelesen hat. Liefert den Pfad fuer QEMU."""
        w = self.wirt
        if w.wsl:                            # als Bytes: im Textmodus machte Windows aus jedem \n ein \r\n
            subprocess.run(w.cmd(['sh', '-c', 'umask 077; cat > "$1"', 'sh', w.q(f'.{i}.{art}')]), input=text.encode('utf-8'), capture_output=True,
                           timeout=20, creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
        else:
            with os.fdopen(os.open(w.p(f'.{i}.{art}'), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
                f.write(text)
        return w.q(f'.{i}.{art}')

    def start(self, d):
        i = str(d.get('id', ''))
        try:
            return self.anlaufen(d, i)
        finally:                             # Passwort und Konto liegen nur so lange herum, bis QEMU sie gelesen hat
            for f in (f'.{i}.geheim', f'.{i}.konto'):
                try:
                    os.remove(self.wirt.p(f))
                except (OSError, AttributeError):
                    pass

    def anlaufen(self, d, i):
        """Die Platte kann verschluesselt sein (LUKS im qcow2, d['geheim'] ist dann ihr Passwort, beim allerersten Start
        wird sie damit angelegt). Beim ersten Start von Glappa-Linux kommt der Benutzer mit (d['konto'], ueber fw_cfg)."""
        w = self.w()
        if not w.qemu or not re.fullmatch(r'[a-z0-9]{1,16}', i):
            return {'fehler': w.hinweis or 'Falsche Kennung'}
        pw = d.get('geheim') if isinstance(d.get('geheim'), str) and 0 < len(d['geheim']) <= 512 else None
        geheim = pw and ['secret,id=geheim,file=' + self.datei(i, 'geheim', pw)]
        vorher = self.vms.get(i)             # faehrt sie gerade herunter, erst das Ende abwarten
        for _ in range(400):
            if not (vorher and vorher.get('geht') and self.lebt(vorher)):
                break
            time.sleep(0.25)
        if d.get('basis') in BASEN and d['basis'] not in FLUECHTIG and not (i in self.vms and self.lebt(self.vms[i])):
            self.umzug(i, d['basis'], geheim)
        with self.lock:
            if i in self.vms and self.lebt(self.vms[i]):
                return {'ok': 'läuft schon', 'ton': self.vms[i].get('ton')}
            cpus = max(1, min(int(d.get('cpus', 2)), w.kerne))
            alt = d.get('profil') == 'alt'          # 32 Bit: mehr als 3 GB sieht so ein System nicht
            mem = max(32 if alt else 512, min(int(d.get('mem', 2048)), 3072 if alt else 1 << 30, w.ram - 1024))
            platte, basis = w.q(f'{i}.qcow2'), d.get('basis')
            v = basis in BASEN and self.fassung(basis, i)
            weg = basis in FLUECHTIG                 # ihr System ist nur lesbar
            daten = weg and bool(d.get('daten'))     # dazu eine verschluesselte Platte fuer die Dateien
            if daten and not geheim:
                return {'fehler': 'Die Platte ist verschlüsselt.', 'passwort': True}
            if basis and not v:
                return {'fehler': 'Das Abbild liegt noch nicht auf diesem PC.'}
            if (not weg or daten) and not os.path.exists(w.p(f'{i}.qcow2')):
                gb = max(8, min(int(d.get('platte', 64)), 1024))
                unter = ['-F', 'qcow2', '-b', w.q('basis', f'{basis}-{v}', f'{basis}.qcow2')] if v and not weg else []
                if d.get('fluechtig'):
                    open(w.p(f'{i}.fluechtig'), 'w').close()
                zu = ['--object', geheim[0], '-o', 'encrypt.format=luks,encrypt.key-secret=geheim'] if geheim else []
                r = lauf(w.cmd([w.img, 'create', '-q', '-f', 'qcow2', *zu, *unter, platte, f'{gb}G']), timeout=60)
                if r.returncode:
                    return {'fehler': 'Platte: ' + (r.stderr or r.stdout)[-200:]}
                if v and not weg:
                    open(w.p(f'{i}.basis'), 'w').write(v)
            if isinstance(d.get('karte'), dict) and not d.get('fluechtig') and (not weg or daten):
                with open(w.p(f'{i}.karte'), 'w', encoding='utf-8') as f:
                    json.dump(d['karte'], f, ensure_ascii=False)
            belegt = {vm['n'] for vm in self.vms.values()}
            n = next(n for n in range(40, 99) if n not in belegt and frei(5900 + n) and frei(4400 + n) and frei(4300 + n) and frei(4200 + n))
            iso = d.get('iso') and os.path.basename(str(d['iso']))
            iso = iso if iso and os.path.exists(w.p('iso', iso)) else None
            hw = {'kvm': ['-accel', 'kvm', '-cpu', 'host'], 'hvf': ['-accel', 'hvf', '-cpu', 'host'], 'whpx': ['-accel', 'whpx'],
                  'tcg': ['-accel', 'tcg,thread=multi', '-cpu', 'max']}[w.accel]
            eigen = self.eigenes()
            gpu = self.karte() if eigen and d.get('gpu') and not weg and not alt and d.get('profil') != 'kompatibel' else {}
            # Linux kennt virtio und ist damit am schnellsten. Windows bringt dafuer keine Treiber mit:
            # dort SATA, eine Intel-Netzkarte und eine VGA-Karte, wie in einem gewoehnlichen PC.
            if geheim:
                platte += ',encrypt.key-secret=geheim'
            if alt:                         # 32 Bit: ein PC, wie ihn Systeme aus der Zeit kennen
                geraete = ['-drive', f'file={platte},if=ide,index=0,format=qcow2,discard=unmap,cache=writeback', '-vga', 'std', '-nic', 'user,id=netz,model=rtl8139']
            elif d.get('profil') == 'kompatibel':
                geraete = ['-drive', f'file={platte},if=none,id=platte,format=qcow2,discard=unmap,cache=writeback',
                           '-device', 'ide-hd,drive=platte,bus=ide.0', '-vga', 'std', '-nic', 'user,id=netz,model=e1000']
            else:                           # der Bildschirm so gross wie das Fenster: das meldet die Karte (EDID) als beste Aufloesung
                try:                        # auf den Punkt genau: meldet noVNC gleich danach eine andere, faellt Linux beim Booten auf 1024 x 768
                    bw, bh = (max(lo, min(int(v), hi)) for v, lo, hi in zip(d.get('bild') or (), (640, 480), (3840, 2160)))
                    karte = f'virtio-vga,xres={bw},yres={bh}'
                except (TypeError, ValueError):
                    karte = 'virtio-vga'
                if gpu:                     # 3D: die VM zeichnet auf der Grafikkarte dieses PCs (virgl)
                    karte = karte.replace('virtio-vga', 'virtio-vga-gl')
                eigene = ['-drive', f'file={platte},if=virtio,format=qcow2,discard=unmap,cache=writeback']
                geraete = [*(['-drive', f'file={w.q("basis", f"{basis}-{v}", f"{basis}.qcow2")},if=virtio,format=qcow2,readonly=on'] if weg else eigene), *(eigene if daten else []),
                           '-device', karte, '-nic', 'user,id=netz,model=virtio-net-pci']
                if w.ablage:                # in der VM spricht spice-vdagent darueber, Windows haette dafuer keinen Treiber
                    geraete += ['-device', 'virtio-serial-pci', '-chardev', 'qemu-vdagent,id=ablage,name=vdagent,clipboard=on,mouse=off',
                                '-device', 'virtserialport,chardev=ablage,name=com.redhat.spice.0']
            # Eine Soundkarte, ohne eigenen Regler (der stuende sonst auf null). Was sie spielt, holt sich die Webseite ueber VNC (turbo.js tonweg), am PC selbst bleibt es still.
            # Die anonyme VM bekommt keine: je weniger sie ueber ihre Hardware verraet, desto besser.
            if not weg:
                geraete += ['-audiodev', 'none,id=ton', *(['-device', 'AC97,audiodev=ton'] if alt else ['-device', 'ich9-intel-hda', '-device', 'hda-output,audiodev=ton,mixer=off'])]
            hz = max(30, min(int(d.get('hz') or 60), 500))
            argv = [*(['env', f'GLAPPA_HZ={hz}', *([f'GLAPPA_GPU={gpu["wahl"]}'] if 'wahl' in gpu else []), eigen] if eigen else [w.qemu]),
                    *(['-display', 'egl-headless' + (f',rendernode={gpu["knoten"]}' if 'knoten' in gpu else '')] if gpu else []), '-name', f'glappa-{i}', '-machine', 'pc' if alt else 'q35', *hw, '-smp', f'{cpus},sockets=1,cores={cpus},threads=1', '-m', str(mem), *(['-object', geheim[0]] if geheim else []), *geraete,
                    *(['-usb'] if alt else ['-device', 'qemu-xhci']), '-device', 'usb-tablet', '-rtc', 'base=localtime' if d.get('profil') == 'kompatibel' or d.get('uhr') == 'ort' else 'base=utc',
                    '-vnc', f'127.0.0.1:{n}' + ('' if weg else ',audiodev=ton'), '-qmp', f'tcp:127.0.0.1:{4400 + n},server=on,wait=off']
            if v:                           # Glappa-Linux (64-Bit): Kernel direkt, mit Name, Tastatur, Zeitzone der Seite
                k = w.q('basis', f'{basis}-{v}')
                extra = ' '.join(t for t in str(d.get('cmdline', '')).split() if re.fullmatch(r'glappa\.[a-z]+=[\w.:+/-]{1,40}', t))
                argv += ['-kernel', f'{k}/vmlinuz', '-initrd', f'{k}/initramfs',
                         '-append', f'root=/dev/vda {"ro overlaytmpfs=yes" if weg else "rw"} rootfstype=ext4 quiet net.ifnames=0 {extra}'.strip()]
                # der Grafiktreiber gleich als Erstes: dann laeuft schon das Hochfahren so gross wie das Fenster
                argv[-1] += ' modules=virtio_gpu'
                k = d.get('konto') if isinstance(d.get('konto'), dict) and not weg else None
                if k and re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}', str(k.get('name', ''))) and len(str(k.get('passwort', ''))) <= 256:
                    text = '\n'.join((k['name'], 'sudo' if k.get('sudo') else '-', 'anmelden' if k.get('anmelden') else '-', str(k.get('passwort', '')).replace('\n', ''))) + '\n'
                    argv += ['-fw_cfg', f'name=opt/glappa/konto,file={self.datei(i, "konto", text)}']
                if os.path.exists(w.p('basis', f'{basis}-{v}', 'draht')):
                    argv += ['-chardev', f'socket,id=draht,host=127.0.0.1,port={4300 + n},server=on,wait=off',
                             *([] if w.ablage else ['-device', 'virtio-serial-pci']), '-device', 'virtserialport,chardev=draht,name=glappa.draht']
                if os.path.exists(w.p('basis', f'{basis}-{v}', 'post')):
                    argv += ['-chardev', f'socket,id=post,host=127.0.0.1,port={4200 + n},server=on,wait=off', '-device', 'virtserialport,chardev=post,name=glappa.post']
                iso = None
            else:                           # ein leeres Laufwerk: darin kommen Dateien vom PC als CD
                argv += ['-drive', 'if=none,id=post,media=cdrom,readonly=on', '-device', 'ide-cd,drive=post,id=post,bus=' + ('ide.1,unit=1' if alt else 'ide.5')]
            if iso:                         # erst die Platte, ist dort noch nichts drauf, die CD (Esc im BIOS: Auswahl)
                argv += ['-drive', f'file={w.q("iso", iso)},media=cdrom,readonly=on', '-boot', 'order=cd,menu=on']
            log = subprocess.DEVNULL if weg and not daten else open(w.p(f'{i}.log'), 'w')
            p = subprocess.Popen(w.cmd(argv), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
            self.aufraeumen(i)
            self.vms[i] = {'n': n, 'qmp': 4400 + n, 'proc': p, 'seit': time.time(), 'post': any('name=glappa.post' in a for a in argv), 'cd': not v, 'ton': not weg, 'gpu': bool(gpu)}
            if weg:
                self.vms[i]['privat'] = True
                self.zuschauen(self.vms[i], sanft=daten)
            elif d.get('fluechtig'):
                self.zuschauen(self.vms[i], i=i)
        for _ in range(40):                  # bis VNC antwortet
            if p.poll() is not None:
                grund = 'startet nicht' if weg and not daten else open(w.p(f'{i}.log')).read()[-300:]
                if re.search(r'keyslot|key-secret|password', grund, re.I):
                    return {'fehler': 'Das Passwort der Platte stimmt nicht.' if geheim else 'Die Platte ist verschlüsselt.', 'passwort': True}
                if gpu:                      # ohne 3D geht es auf jeden Fall
                    return self.anlaufen({**d, 'gpu': False}, i)
                return {'fehler': 'QEMU: ' + grund}
            if not frei(5900 + n):
                return {'ok': 'gestartet', 'ton': not weg}
            time.sleep(0.25)
        return {'ok': 'gestartet', 'ton': not weg}

    def zuschauen(self, vm, i=None, sanft=False):
        """Eine fluechtige oder anonyme VM soll nicht unbemerkt weiterlaufen, wenn der Tab zu ist. Sieht ihr keiner mehr
        zu, geht sie gleich aus (die Seite sagt beim Schliessen auch selbst Bescheid, das kommt aber nicht immer an).
        sanft: sie hat etwas zu sichern und faehrt herunter, nach 25 s, so uebersteht sie ein Neuladen. i: ihre Platte ist
        danach geloescht."""
        sek = 25 if sanft else 5
        vm['schirme'], vm['gesehen'], vm['sanft'] = 0, time.time() + 20, sanft

        def waechter():
            while self.lebt(vm):
                if vm['schirme'] > 0:
                    vm['gesehen'] = time.time()
                elif time.time() - vm['gesehen'] > sek:
                    if sanft and not vm.get('geht'):
                        vm['geht'] = True
                        self.qmp(vm, 'system_powerdown')
                        threading.Thread(target=self.spaeter_aus, args=(vm,), daemon=True).start()
                    elif not sanft:
                        self.qmp(vm, 'quit')
                time.sleep(2)
            if i:
                time.sleep(0.5)
                self.loeschen(i)
        threading.Thread(target=waechter, daemon=True).start()

    def umzug(self, i, basis, geheim=None):
        """Eine VM auf den Stand der neuesten Grundplatte bringen. Vorher ein Schnappschuss ihrer Platte: geht
        etwas schief, ist alles wie vorher, und sie startet mit dem alten Stand. geheim: ist sie verschluesselt, ihr Schluessel"""
        w, neu = self.wirt, self.fassung(basis)
        if not os.path.exists(w.p(f'{i}.qcow2')) or self.fassung(basis, i) == neu or not os.path.exists(w.p('basis', f'{basis}-{neu}', 'umzug')):
            return
        platte, k, gut = w.q(f'{i}.qcow2'), w.q('basis', f'{basis}-{neu}'), False
        offen = ['--object', geheim[0], '--image-opts', f'driver=qcow2,file.filename={platte},encrypt.key-secret=geheim'] if geheim else [platte]
        bild = lambda *a: lauf(w.cmd([w.img, 'snapshot', *a, *offen]), timeout=120).returncode == 0
        if not bild('-c', 'vor-umzug'):
            return
        try:
            hw = {'kvm': ['-accel', 'kvm', '-cpu', 'host'], 'hvf': ['-accel', 'hvf', '-cpu', 'host'], 'whpx': ['-accel', 'whpx']}.get(w.accel, ['-accel', 'tcg', '-cpu', 'max'])
            r = lauf(w.cmd([w.qemu, '-name', 'glappa-umzug', '-machine', 'q35', *hw, '-smp', '2', '-m', '1024', '-display', 'none', '-serial', 'stdio',
                            '-monitor', 'none', '-nic', 'none', '-no-reboot', '-drive', f'file={k}/{basis}.qcow2,if=virtio,format=qcow2,readonly=on',
                            *(['-object', geheim[0]] if geheim else []), '-drive', f'file={platte},if=virtio,format=qcow2' + (',encrypt.key-secret=geheim' if geheim else ''),
                            '-kernel', f'{k}/vmlinuz', '-initrd', f'{k}/initramfs',
                            '-append', 'root=/dev/vda ro overlaytmpfs=yes rootfstype=ext4 quiet init=/etc/glappa/umzug']),
                     stdin=subprocess.DEVNULL, errors='replace', timeout=120 if w.accel != 'tcg' else 400)
            gut = 'UMZUG OK' in r.stdout
        except subprocess.TimeoutExpired:
            pass
        if gut:
            with open(w.p(f'{i}.stand'), 'w') as f:
                f.write(neu)
        else:
            bild('-a', 'vor-umzug')
        bild('-d', 'vor-umzug')

    def stopp(self, d):
        vm = self.vms.get(str(d.get('id', '')))
        if not vm:
            return {'ok': 'war aus'}
        vm['geht'] = True
        for t in vm.pop('tueren', {}).values():
            t.zu()
        if d.get('hart') or 'schirme' in vm and not vm['sanft']:  # fluechtig: es gibt nichts zu sichern
            self.qmp(vm, 'quit')
        else:
            self.qmp(vm, 'system_powerdown')
            threading.Thread(target=self.spaeter_aus, args=(vm,), daemon=True).start()
        return {'ok': 'aus'}

    def spaeter_aus(self, vm, sek=90):
        """Faehrt das System nicht von selbst herunter, wird es nach sek Sekunden ausgeschaltet"""
        for _ in range(sek):
            time.sleep(1)
            if not self.lebt(vm):
                return
        self.qmp(vm, 'quit')

    def weg(self, d):
        i = str(d.get('id', ''))
        if not re.fullmatch(r'[a-z0-9]{1,16}', i):
            return {'fehler': 'Falsche Kennung'}
        if i in self.vms:
            if self.lebt(self.vms[i]):
                return {'fehler': 'läuft noch'}
            del self.vms[i]
        self.loeschen(i)
        return {'ok': 'weg'}

    def loeschen(self, i):
        self.aufraeumen(i)
        for f in (f'{i}.qcow2', f'{i}.log', f'{i}.basis', f'{i}.stand', f'.{i}.geheim', f'.{i}.konto', f'{i}.karte', f'{i}.fluechtig'):   # das Merkmal zuletzt
            try:
                os.remove(self.wirt.p(f))
            except OSError:
                pass

    # ── Dateien ──
    def aufraeumen(self, i):
        """Was fuer die CD dieser VM herumliegt"""
        shutil.rmtree(self.wirt.p('post', i), ignore_errors=True)

    def auftrag(self, vm, zeile, senden=None):
        """Ein Auftrag an /etc/glappa/post in der VM. Liefert den Anschluss und seine Antwort, ohne die Marke"""
        marke = secrets.token_hex(8)
        s = socket.create_connection(('127.0.0.1', 4200 + vm['n']), 5)
        try:
            s.settimeout(60)
            s.sendall(zeile.replace('MARKE', marke, 1).encode() + b'\n')
            if senden:
                senden(s)
            f = s.makefile('rb')
            while z := f.readline(4096):             # davor kann noch der Rest eines abgebrochenen Downloads kommen
                if marke.encode() + b' ' in z:
                    return s, f, z.split(marke.encode() + b' ', 1)[1].decode('utf-8', 'replace').strip()
            raise ConnectionError
        except BaseException:
            s.close()
            raise

    def datei_rein(self, h, d):
        n, i, vm = int(h.headers.get('Content-Length', 0)), d.get('id', ''), self.vms.get(d.get('id', ''))
        name = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]', '_', d.get('name', '')).strip() or 'datei'
        stamm, endung = os.path.splitext(name)
        while len(name.encode('utf-16-be')) > 200 or len(name.encode()) > 180:   # zu lang fuer eine CD oder das Dateisystem
            stamm, endung = stamm[:-1], endung[:20]
            name = stamm + endung

        def rumpf(hin):
            rest = n
            while rest > 0:
                b = h.rfile.read(min(rest, 1 << 18))
                if not b:
                    raise ConnectionError            # im Browser abgebrochen
                hin(b)
                rest -= len(b)
        h.close_connection = True
        if not vm or not (vm.get('post') or vm.get('cd')):
            return {'fehler': 'Dafür muss die VM einmal aus- und wieder eingeschaltet werden.' if vm else 'Die VM ist aus.'}
        try:
            with vm.setdefault('postlock', threading.Lock()):
                if vm['post']:
                    s, f, r = self.auftrag(vm, f'rein MARKE {n} {name}', lambda s: rumpf(s.sendall))
                    f.close()
                    s.close()
                    return {'ok': 'vm', 'name': r[3:]} if r.startswith('da ') else {'fehler': 'Auf der Platte der VM ist kein Platz mehr.'}
                if n >= 1 << 32:
                    return {'fehler': 'Auf eine CD passen nur Dateien bis 4 GB.'}
                ort, nr, von = self.wirt.p('post', i), int(d.get('nr', 0)), int(d.get('von', 1))
                if nr == 0:
                    vm['dateien'] = []
                os.makedirs(ort, exist_ok=True)
                with open(os.path.join(ort, f'{nr}.datei'), 'wb') as f:
                    rumpf(f.write)
                vm['dateien'].append((name, os.path.join(ort, f'{nr}.datei')))
                if nr < von - 1:
                    return {'ok': 'weiter'}
                return self.cd_einlegen(i, vm)
        except (OSError, ConnectionError, ValueError, KeyError):
            return {'fehler': 'Die Datei kam nicht an. Ist die VM schon fertig gestartet?'}

    def cd_einlegen(self, i, vm):
        vm['cdnr'] = vm.get('cdnr', 0) + 1
        neu = f'{vm["cdnr"]}-{secrets.token_hex(3)}.iso'
        cd_abbild(self.wirt.p('post', i, neu), vm['dateien'])
        # Erst auswerfen (auch wenn das System darin die alte CD noch haelt), dann die neue hinein
        self.qmp(vm, ('blockdev-open-tray', {'id': 'post', 'force': True}))
        time.sleep(1.5)
        r = self.qmp(vm, ('blockdev-change-medium', {'id': 'post', 'filename': self.wirt.q('post', i, neu), 'format': 'raw', 'read-only-mode': 'read-only'}))
        for f in os.listdir(self.wirt.p('post', i)):
            if f != neu:
                try:
                    os.remove(self.wirt.p('post', i, f))
                except OSError:
                    pass
        vm['dateien'] = []
        return {'ok': 'cd'} if r is not None else {'fehler': 'Die CD ließ sich nicht einlegen.'}

    def datei_raus(self, h, d, kopf):
        """Was "runterladen" in der VM herausgibt, als Download. kopf(code, groesse) schreibt den Kopf der Antwort"""
        vm = self.vms.get(d.get('id', ''))
        h.close_connection = True
        if not vm or not vm.get('post') or not re.fullmatch(r'\d{1,12}', d.get('nr', '')):
            return kopf(404, 0)
        try:
            with vm.setdefault('postlock', threading.Lock()):
                s, f, r = self.auftrag(vm, f'raus MARKE {d["nr"]}')
                with s, f:
                    if not r.isdigit():
                        return kopf(404, 0)
                    rest, offen = int(r), True
                    kopf(200, rest)
                    while rest > 0 and (b := f.read(min(rest, 1 << 18))):
                        rest -= len(b)
                        try:
                            offen and h.wfile.write(b)
                        except OSError:          # im Browser abgebrochen: den Rest trotzdem abholen, sonst klemmt er in der VM
                            offen = False
        except OSError:
            pass

    def netz(self, d):
        vm, an = self.vms.get(str(d.get('id', ''))), bool(d.get('an'))
        if not vm or self.qmp(vm, ('set_link', {'name': 'netz', 'up': an})) is None:
            return {'fehler': 'Das geht bei dieser VM erst nach dem nächsten Einschalten.' if vm else 'Die VM ist aus.'}
        vm['netz'] = an
        return {'ok': an}

    # ── Im lokalen Netz ──
    def ports(self, d):
        vm = self.vms.get(str(d.get('id', '')))
        if not vm or vm.get('privat'):           # privat surfen: nie
            return {'fehler': 'Die VM ist aus.'}
        soll = {p for p in d.get('ports') or [] if isinstance(p, int) and 0 < p < 65536}
        import vmnetz
        offen = vm.setdefault('tueren', {})
        for p in [p for p, t in offen.items() if p not in soll or t.sock.fileno() < 0]:
            t = offen.pop(p)
            t.zu()
            self.qmp(vm, ('human-monitor-command', {'command-line': f'hostfwd_remove tcp:127.0.0.1:{t.innen}'}))
        if soll and not vm.get('ip'):
            vm['ip'] = vmnetz.lan_ip()
        for p in sorted(soll - set(offen)):
            innen = next(x for x in range(4500, 4999) if frei(x))
            if self.qmp(vm, ('human-monitor-command', {'command-line': f'hostfwd_add tcp:127.0.0.1:{innen}-:{p}'})) == '':
                try:
                    offen[p] = Tuer(vm['ip'], p, innen, lambda: self.lebt(vm))
                except OSError:
                    pass
        return {'ip': vm.get('ip', ''), 'ports': {p: t.aussen for p, t in sorted(offen.items())}}

    # ── Bildschirm und Draht: WebSocket <-> Anschluss von QEMU (ab: 5900 VNC, 4300 Draht) ──
    def bild(self, ws, i, ab=5900):
        vm = self.vms.get(i)
        if not vm:
            return
        try:
            vnc = socket.create_connection(('127.0.0.1', ab + vm['n']), 5)
        except OSError:
            return
        vnc.settimeout(None)
        vnc.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        if ab == 5900 and 'schirme' in vm:
            vm['schirme'] += 1

        def hoch():
            try:
                while b := vnc.recv(1 << 16):
                    ws.send(b)
            except OSError:
                pass
            try:
                ws.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        threading.Thread(target=hoch, daemon=True).start()
        try:
            while True:
                vnc.sendall(ws.recv())
        except (OSError, ConnectionError):
            pass
        if ab == 5900 and 'schirme' in vm:
            vm['schirme'] -= 1
        vnc.close()


def frei(port):
    try:
        socket.create_connection(('127.0.0.1', port), 0.3).close()
        return False
    except OSError:
        return True


TURBO = Turbo()


def handle(h, origin, websocket):
    """/netz/turbo/... fuer vmnetz.handle (Herkunft ist dort schon geprueft). websocket(h) -> WebSocket"""
    teile = urllib.parse.urlsplit(h.path)
    was, frage = teile.path[len('/netz/turbo/'):], dict(urllib.parse.parse_qsl(teile.query))
    if was in ('bild', 'draht') and h.headers.get('Upgrade', '').lower() == 'websocket':
        TURBO.bild(websocket(h), frage.get('id', ''), 5900 if was == 'bild' else 4300)
        return

    def kopf(code, n, art='application/octet-stream'):
        h.send_response(code)
        for k, v in (('Content-Type', art), ('Content-Length', str(n)), ('Cache-Control', 'no-store'),
                     ('Access-Control-Allow-Origin', origin or 'null'), ('Access-Control-Allow-Private-Network', 'true'),
                     ('Access-Control-Allow-Methods', 'GET, POST'), ('Access-Control-Allow-Headers', 'content-type'),
                     ('Cross-Origin-Resource-Policy', 'cross-origin')):
            h.send_header(k, v)
        h.end_headers()

    if h.command == 'OPTIONS':
        out = {}
    elif was == 'datei' and h.command == 'GET':
        return TURBO.datei_raus(h, frage, kopf)
    elif was == 'datei' and h.command == 'POST':
        out = TURBO.datei_rein(h, frage)
    elif was == 'last':
        out = TURBO.last()
    elif was == 'info':
        out = TURBO.info(frage.get('neu') == '1')
    elif was == 'iso' and h.command == 'POST':
        out = TURBO.hochladen(h, frage.get('name', 'eigen.iso'))
    elif h.command == 'POST' and was in ('laden', 'start', 'stopp', 'weg', 'ports', 'netz'):
        try:
            d = json.loads(h.rfile.read(min(int(h.headers.get('Content-Length', 0)), 16384)) or b'{}')
        except ValueError:
            d = {}
        out = {'ok': TURBO.holen_los(d.get('art'))} if was == 'laden' else getattr(TURBO, was)(d)
    else:
        h.send_error(404)
        return
    body = json.dumps(out).encode()
    kopf(200, len(body), 'application/json')
    h.wfile.write(body)
