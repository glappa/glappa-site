"""Haengt die VM aus terminal.html ans lokale Netz:  python vmnetz.py      (Strg+C beendet)

  python vmnetz.py --einrichten   einmal: danach startet die Seite es selbst (Link glappa-hilfe://) und es laeuft ab der Anmeldung
  python vmnetz.py --entfernen    das wieder rueckgaengig machen

Ein Browser darf weder lauschen noch rohe Verbindungen aufbauen. Das macht dieses Programm
fuer ihn, mehr nicht, und es braucht nur Python, keine Admin-Rechte:
  * Die VM kommt mit TCP ueberall hin: https, ssh, git, Geraete im eigenen Netz. Nur nicht an
    diesen PC selbst (gesperrt()): dort lauschen dieses Programm und QMP/VNC der schnellen VMs.
  * Jeder Port, auf dem in der VM jemand lauscht, ist unter der Adresse dieses PCs offen,
    auf allen Geraeten im lokalen Netz. Schliesst sich die VM, ist alles wieder zu.

Unter Windows faengt es ausserdem die Tasten ab, die der Browser sonst fuer sich behielte (Strg+W, Strg+T ...), solange
eine VM in terminal.html den Fokus hat, und gibt sie ihr (Tastenfang).

Wer darf: nur Seiten aus ERLAUBT. Andere Seiten im selben Browser werden abgewiesen, sonst
koennte jede Webseite ueber diesen PC ins lokale Netz. Gelauscht wird nur auf der Adresse im
lokalen Netz, nicht im VPN. GLAPPA_LAN_IP=... legt sie fest, falls die falsche erkannt wird.

Das Gegenstueck im Browser ist term/netz.js, dort steht auch der Aufbau der Rahmen.
Beim lokalen Testen steckt das hier schon in terminal-lokal.py."""
import atexit, base64, hashlib, http.client, http.server, ipaddress, json, os, queue, re, select, shutil, socket, struct, subprocess, sys, threading, time
import urllib.parse
import xml.etree.ElementTree as ET

PORT = 8087
WIN = sys.platform == 'win32'
LINK = 'glappa-hilfe'                    # glappa-hilfe://start: so startet die Seite dieses Programm (einrichten())
BEDINGUNGEN = 'https://home.glappa.de/vm-bedingungen.html'
ERLAUBT = {'https://home.glappa.de', 'https://glappa.de', 'https://www.glappa.de'}
ERLAUBT |= {o for o in os.environ.get('GLAPPA_ERLAUBT', '').split(',') if re.fullmatch(r'https?://[\w.-]+(:\d+)?', o)}   # zum Testen, etwa http://localhost:8078
OPEN, DATA, ACK, CLOSE, LISTEN, SHUT = 1, 2, 3, 4, 5, 6
VPN = re.compile(r'vpn|mullvad|wireguard|wintun|tap|tailscale|zerotier')
VIRTUELL = re.compile(r'vethernet|hyper-v|virtualbox|vmware|docker|veth|virbr')
FENSTER = 256 * 1024                     # so viel darf unterwegs sein, bis die VM nachkommt


def lan_ip():
    """Adresse im lokalen Netz: die mit einem Router dahinter, aber nicht die vom VPN."""
    if os.environ.get('GLAPPA_LAN_IP'):
        return os.environ['GLAPPA_LAN_IP']
    if sys.platform == 'win32':
        cmd = ("Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | "
               "ForEach-Object { $_.InterfaceAlias + '|' + $_.InterfaceDescription + '|' + @($_.IPv4Address)[0].IPAddress }")
        out = subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout
        found = [l.split('|') for l in out.splitlines() if l.count('|') == 2]
        real = [f for f in found if not VPN.search((f[0] + f[1]).lower()) and not VIRTUELL.search((f[0] + f[1]).lower())]
        if real or found:
            return (real or found)[0][2]
    if sys.platform.startswith('linux') and _standardweg():
        return _standardweg()[0]
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))      # schickt nichts, fragt nur nach dem Weg
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'


def _standardweg():
    """Linux: (eigene Adresse, Router) am Standard-Weg der Haupttabelle, ohne VPN und virtuelle Karten. Ein VPN (etwa
    mit wg-quick) lenkt das Internet per Regel in seine eigene Tabelle, der Weg zum Router bleibt hier stehen."""
    import fcntl
    wege = []
    try:
        for z in open('/proc/net/route').read().splitlines()[1:]:
            t = z.split()
            if len(t) > 7 and t[1] == t[7] == '00000000' and int(t[3], 16) & 2 and not VPN.search(t[0].lower()) and not VIRTUELL.search(t[0].lower()):
                wege.append((int(t[6]), t[0], socket.inet_ntoa(struct.pack('<I', int(t[2], 16)))))
        for _, karte, router in sorted(wege):
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                try:            # SIOCGIFADDR: die IPv4-Adresse der Karte
                    return socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, struct.pack('256s', karte[:15].encode()))[20:24]), router
                except OSError:
                    continue
    except (OSError, ValueError):
        pass
    return None


_anschluss = (0, None)


def anschluss():
    """Womit dieser PC gerade am Netz haengt, fuer das Symbol in der Leiste: {art: lan, wlan, mobil oder leer (offline), name,
    ip, tempo (Mbit/s), vpn}. Hoechstens alle 5 Sekunden neu nachgesehen."""
    global _anschluss
    if time.monotonic() - _anschluss[0] < 5 and _anschluss[1]:
        return _anschluss[1]
    karten = []                          # (Art, Name, Beschreibung, Mbit/s, hat einen Router, IP)
    if sys.platform == 'win32':
        cmd = ("[Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object { $_.OperationalStatus -eq 'Up' } | ForEach-Object { "
               "$p = $_.GetIPProperties(); $_.NetworkInterfaceType.ToString() + '|' + $_.Name + '|' + $_.Description + '|' + [int64]($_.Speed / 1e6) + '|' + "
               "@($p.GatewayAddresses).Count + '|' + ($p.UnicastAddresses | Where-Object { $_.Address.AddressFamily -eq 'InterNetwork' } | Select-Object -First 1).Address }")
        out = subprocess.run(['powershell', '-NoProfile', '-Command', '[Console]::OutputEncoding = [Text.Encoding]::UTF8; ' + cmd], capture_output=True,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout.decode('utf-8', 'replace')
        for z in out.splitlines():
            t = z.strip().split('|')
            if len(t) == 6 and t[0] != 'Loopback':
                karten.append(('wlan' if t[0] == 'Wireless80211' else 'mobil' if t[0].startswith('Wwan') else 'lan', t[1], t[2], int(t[3]), t[4] != '0', t[5]))
    elif sys.platform.startswith('linux'):
        wege = {z.split()[0] for z in open('/proc/net/route').read().splitlines()[1:] if z.split()[1] == '00000000'}
        for n in os.listdir('/sys/class/net'):
            lies = lambda f: open(f'/sys/class/net/{n}/{f}').read().strip()
            try:
                if n == 'lo' or lies('operstate') not in ('up', 'unknown'):
                    continue
                tempo = int(lies('speed')) if n.startswith('e') else 0
            except (OSError, ValueError):
                tempo = 0
            art = 'wlan' if os.path.isdir(f'/sys/class/net/{n}/wireless') else 'mobil' if n.startswith('ww') else 'lan'
            karten.append((art, n, 'vpn' if n.startswith(('tun', 'wg')) else n, max(0, tempo), n in wege, ''))
    else:
        dev = re.search(r'interface: (\S+)', subprocess.run(['route', '-n', 'get', 'default'], capture_output=True, text=True).stdout)
        ports = subprocess.run(['networksetup', '-listallhardwareports'], capture_output=True, text=True).stdout
        if dev:
            wlan = re.search(rf'Wi-Fi\nDevice: {dev[1]}\b', ports)
            karten.append(('wlan' if wlan else 'lan', dev[1], 'vpn' if dev[1].startswith('utun') else '', 0, True, ''))
    vpn = [k for k in karten if VPN.search((k[1] + ' ' + k[2]).lower())]
    echt = [k for k in karten if k not in vpn and k[4] and not VIRTUELL.search((k[1] + ' ' + k[2]).lower())]
    k = (echt or [('lan' if vpn else '', '', '', 0, True, '')])[0]
    _anschluss = time.monotonic(), {'art': k[0], 'name': k[1], 'tempo': k[3], 'ip': k[5] or lan_ip(), 'vpn': bool(vpn)}
    return _anschluss[1]


_eigen, _eigen_lock = (-1e9, frozenset(), ()), threading.Lock()


def eigen(lan):
    """Adressen dieses PCs und die Netze seiner virtuellen Karten (WSL, Docker, VirtualBox), ausser dem Netz, in dem lan
    liegt (haengt der PC ueber einen virtuellen Switch am Router). Hoechstens jede Minute neu nachgesehen."""
    global _eigen
    with _eigen_lock:
        if time.monotonic() - _eigen[0] < 60:
            return _eigen[1:]
        adr, netze = set(), []
        try:
            adr |= {ipaddress.ip_address(a[4][0].split('%')[0]) for a in socket.getaddrinfo(socket.gethostname(), None)}
        except (OSError, ValueError):
            pass
        if WIN:
            cmd = "Get-NetIPAddress | ForEach-Object { $_.InterfaceAlias + '|' + $_.IPAddress + '|' + $_.PrefixLength }"
            out = subprocess.run(['powershell', '-NoProfile', '-Command', '[Console]::OutputEncoding = [Text.Encoding]::UTF8; ' + cmd], capture_output=True,
                                 creationflags=subprocess.CREATE_NO_WINDOW).stdout.decode('utf-8', 'replace')
            for z in out.splitlines():
                t = z.strip().rsplit('|', 2)
                try:
                    a = ipaddress.ip_address(t[1].split('%')[0])
                    adr.add(a)
                    if VIRTUELL.search(t[0].lower()):
                        netze.append(ipaddress.ip_network(f'{a}/{t[2]}', strict=False))
                except (IndexError, ValueError):
                    pass
        elif sys.platform.startswith('linux'):
            try:
                ip = None
                for z in open('/proc/net/fib_trie'):
                    if '|--' in z:
                        ip = z.split()[-1]
                    elif '/32 host LOCAL' in z and ip:
                        adr.add(ipaddress.ip_address(ip))
                for z in open('/proc/net/route').read().splitlines()[1:]:
                    t = z.split()
                    if VIRTUELL.search(t[0]) or t[0].startswith('br-'):
                        ziel, maske = (ipaddress.ip_address(int.from_bytes(bytes.fromhex(x), 'little')) for x in (t[1], t[7]))
                        netze.append(ipaddress.ip_network(f'{ziel}/{maske}', strict=False))
                adr |= {ipaddress.ip_address(bytes.fromhex(z.split()[0])) for z in open('/proc/net/if_inet6')}
            except (OSError, ValueError, IndexError):
                pass
        try:
            netze = [n for n in netze if ipaddress.ip_address(lan) not in n]
        except ValueError:
            pass
        _eigen = (time.monotonic(), frozenset(adr), tuple(netze))
        return _eigen[1:]


def gesperrt(ip, lan):
    """Darf eine VM im Browser nicht hin? Gesperrt ist dieser PC selbst, also das, was nur er erreicht: 127.0.0.1 (dort lauschen
    dieses Programm und, weitergereicht von WSL, QMP und VNC der schnellen VMs: wer QMP hat, steuert den PC), seine Adressen,
    seine virtuellen Netze (WSL, Docker), dazu link-local und Multicast. Das lokale Netz bleibt offen."""
    try:
        a = ipaddress.ip_address(ip.split('%')[0])
    except ValueError:
        return True
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    if a.is_loopback or a.is_unspecified or a.is_link_local or a.is_multicast or a.is_reserved:
        return True
    adr, netze = eigen(lan)
    return a in adr or any(a in n for n in netze)


def dns(q):
    """Antwort auf eine DNS-Anfrage der VM. Gefragt wird das Betriebssystem dieses PCs."""
    end = 12
    while q[end]:
        end += q[end] + 1
    name = b'.'.join(_labels(q[12:end])).decode('ascii', 'replace')
    kind = struct.unpack('>H', q[end + 1:end + 3])[0]
    ips, code = [], 0
    if kind == 1:
        try:
            ips = list(dict.fromkeys(a[4][0] for a in socket.getaddrinfo(name, None, socket.AF_INET, socket.SOCK_STREAM)))[:8]
        except socket.gaierror:
            code = 3
    head = q[:2] + struct.pack('>HHHHH', 0x8180 | code, 1, len(ips), 0, 0)
    return head + q[12:end + 5] + b''.join(b'\xc0\x0c' + struct.pack('>HHIH', 1, 1, 60, 4) + socket.inet_aton(i) for i in ips)


def _labels(b):
    while b:
        yield b[1:b[0] + 1]
        b = b[b[0] + 1:]


class WebSocket:
    """Gerade genug WebSocket fuer einen Browser gegenueber."""
    def __init__(self, sock, rfile):
        self.sock, self.rfile, self.lock = sock, rfile, threading.Lock()

    def send(self, data, kind=2):
        n = len(data)
        head = bytes([0x80 | kind]) + (bytes([n]) if n < 126 else b'\x7e' + struct.pack('>H', n) if n < 65536 else b'\x7f' + struct.pack('>Q', n))
        with self.lock:
            self.sock.sendall(head + data)

    def read(self, n):
        b = self.rfile.read(n)
        if len(b) < n:
            raise ConnectionError
        return b

    def recv(self):
        whole = b''
        while True:
            a, b = self.read(2)
            n = b & 127
            if n > 125:
                n = struct.unpack('>H' if n == 126 else '>Q', self.read(2 if n == 126 else 8))[0]
            if n > 1 << 24 or not b & 128:
                raise ConnectionError
            mask, data = self.read(4), self.read(n)
            data = (int.from_bytes(data, 'big') ^ int.from_bytes((mask * (n // 4 + 1))[:n], 'big')).to_bytes(n, 'big')
            if a & 15 == 8:
                raise ConnectionError
            if a & 15 == 9:
                self.send(data, 10)
            elif a & 15 < 3:
                whole += data
                if a & 128:
                    return whole


class Strom:
    """Eine TCP-Verbindung. Senden und Empfangen laufen getrennt, damit sich nichts verklemmt."""
    def __init__(self, netz, nr):
        self.netz, self.nr, self.sock, self.out = netz, nr, None, queue.Queue()
        self.offen, self.platz = 0, threading.Condition()

    def start(self, sock):
        self.sock = sock
        sock.settimeout(None)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        threading.Thread(target=self.lesen, daemon=True).start()
        self.schreiben()

    def verbinden(self, host, port):
        """Zur ersten erlaubten Adresse des Ziels. Es wird nur einmal aufgeloest: geprueft wird, wohin es wirklich geht"""
        sock = None
        try:
            for a in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
                if gesperrt(a[4][0], self.netz.ip):
                    continue
                sock = socket.socket(a[0], a[1], a[2])
                sock.settimeout(15)
                try:
                    sock.connect(a[4])
                    break
                except OSError:
                    sock.close()
                    sock = None
        except (OSError, UnicodeError):
            sock = None
        if sock:
            self.start(sock)
        else:
            self.netz.zu(self.nr)

    def lesen(self):
        try:
            while data := self.sock.recv(32768):
                with self.platz:
                    self.platz.wait_for(lambda: self.offen < FENSTER or self.nr not in self.netz.stroeme)
                    self.offen += len(data)
                self.netz.frame(DATA, self.nr, data)
        except OSError:
            pass
        self.netz.zu(self.nr)

    def schreiben(self):
        try:
            while (data := self.out.get()) is not None:
                self.sock.sendall(data) if data else self.sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    def ack(self, n):
        with self.platz:
            self.offen -= n
            self.platz.notify()

    def ende(self):
        self.out.put(None)
        with self.platz:
            self.platz.notify()
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass


class Netz:
    """Eine VM, also ein WebSocket mit vielen Verbindungen darin."""
    def __init__(self, ws):
        self.ws, self.stroeme, self.tueren, self.nr, self.lock = ws, {}, {}, 0, threading.Lock()
        self.ip = lan_ip()

    def frame(self, kind, nr, data=b''):
        try:
            self.ws.send(struct.pack('<BI', kind, nr) + data)
        except OSError:
            pass

    def zu(self, nr):
        if s := self.stroeme.pop(nr, None):
            s.ende()
            self.frame(CLOSE, nr)

    def lauschen(self, ports):
        for p in set(self.tueren) - set(ports):
            self.tueren.pop(p).close()
        for p in sorted(set(ports) - set(self.tueren)):
            for aussen in (p, p + 10000, 0):     # belegt: 22 liegt dann auf 10022
                t = socket.socket()
                try:
                    if sys.platform == 'win32':
                        t.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                    else:
                        t.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    t.bind((self.ip, aussen if aussen < 65536 else 0))
                    t.listen(16)
                    self.tueren[p] = t
                    threading.Thread(target=self.tuer, args=(t, p), daemon=True).start()
                    break
                except OSError:
                    t.close()
        offen = {p: t.getsockname()[1] for p, t in self.tueren.items()}
        print('VM im Netz:', self.ip, ' '.join(f'{p}->{a}' for p, a in offen.items()) or '(kein Dienst)', flush=True)
        self.ws.send(json.dumps({'ip': self.ip, 'ports': offen}).encode(), 1)

    def tuer(self, t, port):
        while True:
            try:
                sock, _ = t.accept()
            except OSError:
                return
            with self.lock:
                self.nr += 2
                s = self.stroeme[self.nr] = Strom(self, self.nr)
            self.frame(OPEN, s.nr, struct.pack('<H', port))
            threading.Thread(target=s.start, args=(sock,), daemon=True).start()

    def laufen(self):
        try:
            while True:
                f = self.ws.recv()
                kind, nr = struct.unpack('<BI', f[:5])
                data, s = f[5:], self.stroeme.get(nr)
                if kind == OPEN and not s:
                    s = self.stroeme[nr] = Strom(self, nr)
                    threading.Thread(target=s.verbinden, args=(data[2:].decode(), struct.unpack('<H', data[:2])[0]), daemon=True).start()
                elif kind == LISTEN:
                    self.lauschen(struct.unpack(f'<{len(data) // 2}H', data))
                elif s and kind == DATA:
                    s.out.put(data)
                elif s and kind == ACK:
                    s.ack(struct.unpack('<I', data)[0])
                elif s and kind == SHUT:
                    s.out.put(b'')
                elif s and kind == CLOSE:
                    self.stroeme.pop(nr, None)
                    s.ende()
        except (OSError, struct.error):
            pass
        for t in self.tueren.values():
            t.close()
        for nr in list(self.stroeme):
            self.stroeme.pop(nr).ende()
        print('VM im Netz: getrennt', flush=True)


# ── Aus dem Internet: Port-Weiterleitung am Router ──
# Nur wer es ausdruecklich will (Bearbeiten, Netzwerk): der Router leitet einen Port seiner oeffentlichen Adresse an die Tuer auf
# diesem PC weiter (vmturbo.py Tuer), die an die VM. Erst UPnP-IGD (SSDP finden, SOAP AddPortMapping), sonst NAT-PMP (RFC 6886).
# Jede Weiterleitung gilt eine Stunde und wird alle 20 Minuten erneuert: endet dieses Programm unsauber, ist sie bald von selbst
# weg. Router, die nur unbefristete kennen (UPnP-Fehler 725), stehen in ROUTER_LISTE und werden beim naechsten Start abgebaut.
# GLAPPA_ROUTER=http://ROUTER:PORT/beschreibung.xml nimmt diesen statt zu suchen (zum Testen, oder wenn SSDP nicht durchkommt).
DAUER = 3600
ROUTER_LISTE = os.path.join(os.path.expanduser('~'), '.glappa-router.json')
IGD = ('urn:schemas-upnp-org:service:WANIPConnection:2', 'urn:schemas-upnp-org:service:WANIPConnection:1',
       'urn:schemas-upnp-org:service:WANPPPConnection:1')
NATPMP_FEHLER = {1: 'kennt diese Fassung nicht', 2: 'verbietet es', 3: 'hat gerade selbst kein Netz', 4: 'hat keine Ports mehr frei', 5: 'kann das nicht'}


class RouterFehler(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def router_ip():
    """Adresse des Routers im lokalen Netz, '' wenn keiner zu finden ist"""
    try:
        if WIN:
            cmd = ("Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | "
                   "ForEach-Object { $_.InterfaceAlias + '|' + $_.InterfaceDescription + '|' + @($_.IPv4DefaultGateway)[0].NextHop }")
            out = subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout
            gefunden = [z.split('|') for z in out.splitlines() if z.count('|') == 2]
            echt = [g for g in gefunden if not VPN.search((g[0] + g[1]).lower()) and not VIRTUELL.search((g[0] + g[1]).lower())]
            return (echt or gefunden or [['', '', '']])[0][2]
        if sys.platform.startswith('linux'):
            return (_standardweg() or ('', ''))[1]
        m = re.search(r'gateway: (\S+)', subprocess.run(['route', '-n', 'get', 'default'], capture_output=True, text=True).stdout)
        return m[1] if m else ''
    except (OSError, IndexError):
        return ''


def ueber_vpn(lan):
    """Geht der Weg ins Internet durch ein VPN statt ueber den Router? Dann gehen auch die Antworten an jemanden, der von
    aussen ueber den Router kommt, in den Tunnel, und die Verbindung kommt nie zustande."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))
        return s.getsockname()[0] != lan
    except OSError:
        return False
    finally:
        s.close()


def _http(url, body=None, kopf=None, zeit=4):
    u = urllib.parse.urlsplit(url)
    c = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=zeit)
    try:
        c.request('POST' if body is not None else 'GET', (u.path or '/') + ('?' + u.query if u.query else ''), body, kopf or {})
        r = c.getresponse()
        return r.status, r.read(256 * 1024)
    finally:
        c.close()


def _ohne_ns(t):
    return t.rsplit('}', 1)[-1]


def _ssdp(lan, router, warten=2.5):
    """Wo die Beschreibungen der Router im Netz liegen (LOCATION). Nur Adressen auf dem Geraet, das geantwortet hat."""
    orte = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(lan))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        s.bind((lan, 0))
        s.settimeout(0.3)
        for st in ('urn:schemas-upnp-org:device:InternetGatewayDevice:1', 'urn:schemas-upnp-org:device:InternetGatewayDevice:2', *IGD):
            frage = f'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: {st}\r\n\r\n'.encode()
            for ziel in ('239.255.255.250', router):    # manche antworten nur, wenn man sie direkt fragt
                if ziel:
                    try:
                        s.sendto(frage, (ziel, 1900))
                    except OSError:
                        pass
        ende = time.monotonic() + warten
        while time.monotonic() < ende:
            try:
                d, a = s.recvfrom(4096)
            except socket.timeout:
                continue
            m = re.search(rb'(?im)^location:\s*(http://\S+)', d)
            if m and urllib.parse.urlsplit(m[1].decode('latin-1')).hostname == a[0] and m[1].decode('latin-1') not in orte:
                orte.append(m[1].decode('latin-1'))
    except OSError:
        pass
    finally:
        s.close()
    return orte


def _dienste(ort):
    """Die WAN-Anschluesse in der Beschreibung eines Routers: [(serviceType, controlURL, Name)]"""
    status, d = _http(ort)
    if status != 200:
        return []
    wurzel = ET.fromstring(d)
    basis = next((e.text.strip() for e in wurzel.iter() if _ohne_ns(e.tag) == 'URLBase' and (e.text or '').strip()), ort)
    name = next((e.text.strip() for e in wurzel.iter() if _ohne_ns(e.tag) in ('friendlyName', 'modelName') and (e.text or '').strip()), '')
    gefunden = []
    for e in wurzel.iter():
        if _ohne_ns(e.tag) == 'service':
            k = {_ohne_ns(x.tag): (x.text or '').strip() for x in e}
            url = urllib.parse.urljoin(basis, k.get('controlURL', ''))
            if k.get('serviceType') in IGD and urllib.parse.urlsplit(url).hostname == urllib.parse.urlsplit(ort).hostname:
                gefunden.append((k['serviceType'], url, name))
    return sorted(gefunden, key=lambda g: IGD.index(g[0]))


def _soap(dienst, url, aktion, **werte):
    args = ''.join(f'<{k}>{xml_text(str(v))}</{k}>' for k, v in werte.items())
    body = ('<?xml version="1.0"?>\r\n<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{aktion} xmlns:u="{dienst}">{args}</u:{aktion}></s:Body></s:Envelope>\r\n').encode()
    status, d = _http(url, body, {'Content-Type': 'text/xml; charset="utf-8"', 'SOAPAction': f'"{dienst}#{aktion}"'})
    try:
        w = {_ohne_ns(e.tag): (e.text or '').strip() for e in ET.fromstring(d).iter()} if d.strip() else {}
    except ET.ParseError:
        w = {}
    if status != 200:
        raise RouterFehler(int(w.get('errorCode') or 0) if (w.get('errorCode') or '').isdigit() else 0, w.get('errorDescription') or f'HTTP {status}')
    return w


def _natpmp(router, paket):
    """Eine Frage an den Router per NAT-PMP (UDP 5351), mit Wiederholung wie in RFC 6886. Die Antwort oder None"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((router, 5351))
        warte = 0.25
        for _ in range(4):
            s.send(paket)
            s.settimeout(warte)
            try:
                d = s.recv(64)
                if len(d) >= 8 and d[0] == 0 and d[1] == 128 + paket[1]:
                    return d
            except socket.timeout:
                warte *= 2
    except OSError:
        pass
    finally:
        s.close()
    return None


def oeffentlich(ip):
    """Ist das eine Adresse, unter der man aus dem Internet ankommt? Sonst haengt der Router selbst hinter einem NAT"""
    try:
        a = ipaddress.ip_address(ip)
        return not (a.is_private or a in ipaddress.ip_network('100.64.0.0/10') or a.is_unspecified or a.is_reserved)
    except ValueError:
        return False


class Router:
    """Der Router dieses Netzes, eine Weiterleitung je aeusserem Port. Eine fuer alle VMs (router unten)."""
    def __init__(self):
        self.lock = threading.RLock()
        self.weg, self.wann, self.grund = None, -1e9, ''      # weg: {art: upnp|natpmp, ...}
        self.offen = {}                                       # aussen -> {innen, lan, name, dauer, erneuern, pruefen, fehler}
        self.faden = None

    def finden(self, neu=False):
        """Wie man den Router fragt, 5 Minuten gemerkt (gibt es keinen: 30 Sekunden)"""
        with self.lock:
            if not neu and time.monotonic() - self.wann < (300 if self.weg else 30):
                return self.weg
            lan, gw = lan_ip(), router_ip()
            weg, self.grund = None, ''
            orte = [os.environ['GLAPPA_ROUTER']] if os.environ.get('GLAPPA_ROUTER') else _ssdp(lan, gw)
            for ort in orte:
                try:
                    for dienst, url, name in _dienste(ort):
                        try:
                            ip = _soap(dienst, url, 'GetExternalIPAddress').get('NewExternalIPAddress', '')
                        except (RouterFehler, OSError, http.client.HTTPException):
                            continue
                        if ip or not weg:          # ein WAN-Anschluss mit Adresse ist der, der gerade verbunden ist
                            weg = {'art': 'upnp', 'dienst': dienst, 'url': url, 'name': name, 'ip': ip, 'router': urllib.parse.urlsplit(url).hostname}
                        if ip:
                            break
                except (OSError, ET.ParseError, http.client.HTTPException, ValueError):
                    continue
                if weg and weg['ip']:
                    break
            if not weg and gw and not os.environ.get('GLAPPA_ROUTER'):
                d = _natpmp(gw, b'\0\0')
                if d and len(d) >= 12 and struct.unpack('>H', d[2:4])[0] == 0:
                    weg = {'art': 'natpmp', 'name': '', 'ip': socket.inet_ntoa(d[8:12]), 'router': gw}
            if not weg:
                self.grund = ('Der Router antwortet weder auf UPnP noch auf NAT-PMP. Oft ist UPnP in seinen Einstellungen aus, '
                              'oder ein VPN oder eine Firewall auf diesem PC lässt die Frage nicht ins lokale Netz.')
            self.weg, self.wann, self.lan = weg, time.monotonic(), lan
            if weg:
                self._aufraeumen()
            return weg

    def lage(self):
        """Was die Seite zeigt: Router, oeffentliche Adresse, Warnungen, und was man sonst von Hand eintraegt"""
        w = self.finden()
        lan = lan_ip()
        r = {'lan': lan, 'router': (w or {}).get('router') or router_ip(), 'art': (w or {}).get('art', ''), 'name': (w or {}).get('name', ''),
             'ip': (w or {}).get('ip', ''), 'grund': self.grund, 'vpn': ueber_vpn(lan)}
        if w and w.get('ip') and not oeffentlich(w['ip']):
            r['nat'] = True       # der Router hat selbst keine oeffentliche IPv4-Adresse (DS-Lite, CGNAT, Router hinter Router)
        return r

    def oeffnen(self, innen, aussen, name, pruefen=None):
        """Port aussen am Router -> Port innen auf diesem PC. Gibt den aeusseren Port zurueck, den der Router wirklich nahm"""
        with self.lock:
            w = self.finden()
            if not w:
                raise RouterFehler(0, self.grund)
            lan = lan_ip()
            alt = self.offen.get(aussen)
            if alt and alt['innen'] == innen and alt['lan'] == lan and not alt.get('fehler'):
                alt['pruefen'] = pruefen
                return aussen
            if w['art'] == 'upnp':
                aussen, dauer = self._upnp(w, innen, aussen, lan, name)
            else:
                aussen, dauer = self._pmp(w, innen, aussen)
            self.offen[aussen] = {'innen': innen, 'lan': lan, 'name': name, 'dauer': dauer, 'erneuern': time.monotonic() + (dauer / 3 if dauer else 1e12),
                                  'pruefen': pruefen, 'fehler': ''}
            if not dauer:
                self._liste(aussen, True)
            if not self.faden:
                self.faden = threading.Thread(target=self._wache, daemon=True)
                self.faden.start()
            return aussen

    def _upnp(self, w, innen, aussen, lan, name, dauer=DAUER):
        werte = lambda a, d: dict(NewRemoteHost='', NewExternalPort=a, NewProtocol='TCP', NewInternalPort=innen, NewInternalClient=lan,
                                  NewEnabled=1, NewPortMappingDescription=name[:60], NewLeaseDuration=d)
        for _ in range(3):
            try:
                _soap(w['dienst'], w['url'], 'AddPortMapping', **werte(aussen, dauer))
                return aussen, dauer
            except RouterFehler as e:
                if e.code == 725 and dauer:            # nur unbefristet: dann bauen wir sie selbst ab
                    dauer = 0
                elif e.code == 724 and aussen != innen:  # aussen und innen muessen gleich sein
                    aussen = innen
                elif e.code == 718:
                    raise RouterFehler(718, f'Port {aussen} am Router ist schon an ein anderes Gerät weitergeleitet. Nimm einen anderen.')
                elif e.code in (606, 401, 729):
                    raise RouterFehler(e.code, 'Der Router lässt das per UPnP nicht zu. Bei der FRITZ!Box: Internet, Freigaben, Portfreigaben, dieses Gerät, '
                                               '„Selbstständige Portfreigaben für dieses Gerät erlauben“.')
                elif e.code == 716 or e.code == 727:
                    raise RouterFehler(e.code, f'Der Router nimmt Port {aussen} nicht, versuch einen über 1024.')
                else:
                    raise RouterFehler(e.code, f'Der Router lehnt ab: {e} ({e.code})')
            except (OSError, http.client.HTTPException) as e:
                raise RouterFehler(0, f'Der Router antwortet nicht mehr ({e}).')
        raise RouterFehler(0, 'Der Router lehnt ab.')

    def _pmp(self, w, innen, aussen, dauer=DAUER):
        d = _natpmp(w['router'], struct.pack('>BBHHHI', 0, 2, 0, innen, aussen, dauer))
        if not d or len(d) < 16:
            raise RouterFehler(0, 'Der Router antwortet nicht mehr auf NAT-PMP.')
        code, _, _, aussen, dauer = struct.unpack('>HIHHI', d[2:16])
        if code:
            raise RouterFehler(code, 'Der Router ' + NATPMP_FEHLER.get(code, f'lehnt ab ({code})') + '.')
        return aussen, dauer

    def schliessen(self, aussen):
        with self.lock:
            o = self.offen.pop(aussen, None)
            w = self.weg
            if not o or not w:
                return
            try:
                if w['art'] == 'upnp':
                    _soap(w['dienst'], w['url'], 'DeletePortMapping', NewRemoteHost='', NewExternalPort=aussen, NewProtocol='TCP')
                else:
                    _natpmp(w['router'], struct.pack('>BBHHHI', 0, 2, 0, o['innen'], 0, 0))
                self._liste(aussen, False)
            except (RouterFehler, OSError, http.client.HTTPException):
                pass                                # die Frist laeuft ab, unbefristete raeumt der naechste Start ab

    def alle_zu(self):
        for a in list(self.offen):
            self.schliessen(a)

    def _wache(self):
        """Jede Minute: was ablaeuft, erneuern; was nicht mehr darf (pruefen sagt warum), schliessen"""
        while True:
            time.sleep(60)
            for aussen, o in list(self.offen.items()):
                grund = o['pruefen']() if o.get('pruefen') else ''
                if grund:
                    self.schliessen(aussen)
                    o['fehler'] = grund
                    continue
                if time.monotonic() > o['erneuern']:
                    try:
                        with self.lock:
                            w = self.finden()
                            if w and w['art'] == 'upnp':
                                self._upnp(w, o['innen'], aussen, o['lan'], o['name'], o['dauer'])
                            elif w:
                                self._pmp(w, o['innen'], aussen, o['dauer'])
                        o['erneuern'], o['fehler'] = time.monotonic() + o['dauer'] / 3, ''
                    except RouterFehler as e:
                        o['fehler'], o['erneuern'] = str(e), time.monotonic() + 60

    def _liste(self, aussen, dazu):
        """Unbefristete Weiterleitungen, die dieses Programm angelegt hat (ROUTER_LISTE)"""
        try:
            with open(ROUTER_LISTE) as f:
                l = set(json.load(f))
        except (OSError, ValueError):
            l = set()
        l = (l | {aussen}) if dazu else (l - {aussen})
        try:
            if l:
                with open(ROUTER_LISTE, 'w') as f:
                    json.dump(sorted(l), f)
            elif os.path.exists(ROUTER_LISTE):
                os.remove(ROUTER_LISTE)
        except OSError:
            pass

    def _aufraeumen(self):
        """Unbefristete von einem frueheren Lauf abbauen, wenn sie noch auf diesen PC zeigen"""
        try:
            with open(ROUTER_LISTE) as f:
                liste = [a for a in json.load(f) if isinstance(a, int) and a not in self.offen]
        except (OSError, ValueError):
            return
        w = self.weg
        for a in liste:
            try:
                e = _soap(w['dienst'], w['url'], 'GetSpecificPortMappingEntry', NewRemoteHost='', NewExternalPort=a, NewProtocol='TCP') if w['art'] == 'upnp' else {}
                if e.get('NewInternalClient') == self.lan:
                    _soap(w['dienst'], w['url'], 'DeletePortMapping', NewRemoteHost='', NewExternalPort=a, NewProtocol='TCP')
                self._liste(a, False)
            except RouterFehler:
                self._liste(a, False)          # gibt es nicht mehr
            except (OSError, http.client.HTTPException):
                pass


def xml_text(t):
    return t.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


router = Router()
atexit.register(router.alle_zu)


# ── Tasten, die der Browser fuer sich behaelt, gehoeren der VM (Windows, und Linux mit X11: TastenfangX) ──
# Firefox laesst Strg+W, Strg+T, Strg+N, Strg+Tab ... keiner Seite (reserved="true"), auch nicht im Vollbild, Chrome und Edge nur
# im Vollbild (Keyboard Lock). Eine echte VM-Software faengt sie mit einem Tastatur-Haken von Windows ab, das macht dieses Programm
# fuer terminal.html (term/fang.js). Die Seite meldet ueber /netz/tasten alle paar hundert Millisekunden, ob bei ihr eine VM den
# Fokus hat ("fenster", im Vollbild "voll", sonst "aus") und wie ihr Tab heisst. Geschluckt wird nur, solange die Meldung
# hoechstens 3 s alt ist und das Fenster vorn mit diesem Titel anfaengt, also genau dieser Tab im Vordergrund ist. Die Taste geht
# dann an die Seite, und die gibt sie der VM. Der Haken haengt nur, solange eine Seite verbunden ist.
#   fenster: Strg+W, T, N, Tab, Bild auf, Bild ab, F4 und Strg+Umschalt+P, Q (AltGr ist Strg+Alt und zaehlt nicht)
#   voll:    dazu die Windows-Tasten, Alt+Tab, Alt+F4, Alt+Leertaste, Alt+Esc, Esc (auch mit Strg) und F11.
#            Esc 1,5 s gedrueckt halten gibt alles frei und verlaesst das Vollbild, wie in Chrome.
# Nie: was andere Programme einspielen (LLKHF_INJECTED), Strg+Alt+Entf, Windows+L, Strg+Umschalt+Esc (Task-Manager).
FANG_STRG = {0x57, 0x54, 0x4E, 0x09, 0x21, 0x22, 0x73}         # mit Strg: W T N Tab Bild-auf Bild-ab F4
FANG_UMSCHALT = {0x50, 0x51}                                    # mit Strg+Umschalt: P (privates Fenster) Q (beenden)
FANG_ALT = {0x09, 0x73, 0x20, 0x1B}                             # im Vollbild mit Alt: Tab F4 Leertaste Esc
FANG_VOLL = {0x5B, 0x5C, 0x1B, 0x7A}                            # im Vollbild immer: Windows links und rechts, Esc, F11
FANG_ALLE = FANG_STRG | FANG_UMSCHALT | FANG_ALT | FANG_VOLL
# Windows-Tastencode -> (KeyboardEvent.code, X-Keysym), so nimmt sie noVNC (rfb.sendKey)
TASTE = {0x57: ('KeyW', 0x77), 0x54: ('KeyT', 0x74), 0x4E: ('KeyN', 0x6E), 0x50: ('KeyP', 0x70), 0x51: ('KeyQ', 0x71),
         0x09: ('Tab', 0xFF09), 0x21: ('PageUp', 0xFF55), 0x22: ('PageDown', 0xFF56), 0x73: ('F4', 0xFFC1), 0x1B: ('Escape', 0xFF1B),
         0x7A: ('F11', 0xFFC8), 0x20: ('Space', 0x20), 0x5B: ('MetaLeft', 0xFFEB), 0x5C: ('MetaRight', 0xFFEC)}
ESC_HALTEN = 1.5
WM_AN, WM_AUS = 0x8001, 0x8002                                  # an den Faden des Hakens: (neu) einhaengen, aushaengen


class Tastenfang:
    def __init__(self):
        self.seiten, self.lock, self.post = {}, threading.Lock(), queue.Queue()
        self.geschluckt = {}         # vk -> (Seite, Keysym): ihr Druck gehoert der VM, also auch das Loslassen
        self.esc = 0.0               # seit wann Esc (geschluckt) gehalten wird
        self.esc_frei = False        # Esc wurde lange genug gehalten: bis zum Loslassen gehoert es wieder dem Browser
        self.faden, self.tid, self.u32, self.wach = None, 0, None, None
        self.test = os.environ.get('GLAPPA_TASTEN_TEST') == '1'     # auch eingespielte Tasten (SendInput): nur fuer Tests

    def seite(self, ws):
        """Eine Seite haengt sich an (/netz/tasten) und meldet, bis sie geht. Laeuft im Faden ihrer Anfrage"""
        if not self.starten():
            return
        with self.lock:
            self.seiten[ws] = {'art': 'aus', 'titel': '', 'zeit': 0.0, 'maus': False}
        try:
            while True:
                d = json.loads(ws.recv() or b'{}')
                art, titel = d.get('art'), str(d.get('titel') or '')[:200]
                neu = {'art': art if art in ('fenster', 'voll') else 'aus', 'titel': titel if len(titel) >= 3 else '', 'zeit': time.monotonic(), 'maus': d.get('maus') is True}
                with self.lock:
                    war = self.seiten.get(ws, {}).get('art')
                    self.seiten[ws] = neu
                if war == 'aus' and neu['art'] != 'aus' or self.wach:
                    self.melde(WM_AN)      # jedes Mal neu einhaengen: Windows wirft einen Haken still hinaus, der einmal zu langsam war
        except (ConnectionError, OSError, ValueError, AttributeError):
            pass
        finally:
            with self.lock:
                self.seiten.pop(ws, None)
                leer = not self.seiten
            if leer:
                self.melde(WM_AUS)

    def melde(self, was):
        if self.tid:
            self.u32.PostThreadMessageW(self.tid, was, 0, 0)

    def starten(self):
        with self.lock:
            if not self.faden:
                self.bereit = threading.Event()
                self.faden = threading.Thread(target=self.schleife, daemon=True)
                self.faden.start()
                threading.Thread(target=self.senden, daemon=True).start()
        return self.bereit.wait(5) and bool(self.tid)

    def senden(self):
        """Was der Haken geschluckt hat, an die Seite. Nicht im Haken selbst: der muss sofort zurueck"""
        while True:
            s, b = self.post.get()
            if s is None:                          # die Maskentaste (s. pruefe), nach dem Haken, nicht in ihm
                self.maske()
                continue
            try:
                s.send(b, 1)
            except OSError:
                pass

    def schick(self, s, keysym, code, unten):
        self.post.put((s, json.dumps({'k': keysym, 'c': code, 'd': 1 if unten else 0}).encode()))

    def wer(self):
        """(Seite, Art) der Seite, der gerade die Tasten gehoeren, sonst (None, None)"""
        jetzt, vorn = time.monotonic(), None
        for s, z in list(self.seiten.items()):
            if z['art'] == 'aus' or not z['titel'] or jetzt - z['zeit'] > 3:
                continue
            if vorn is None:
                vorn = self.vorn()
            if vorn.startswith(z['titel']):
                return s, z['art']
        return None, None

    def pruefe(self, vk, flags, unten):
        """Im Haken: gehoert dieser Tastendruck der VM? Dann geht er an die Seite und nicht an Windows. Muss schnell sein"""
        if flags & 0x10 and not self.test:                     # LLKHF_INJECTED: hat ein Programm eingespielt
            return False
        if vk == 0x1B and self.esc_frei:
            self.esc_frei = unten
            return False
        if vk in self.geschluckt:
            s, keysym = self.geschluckt[vk]
            if unten:                                           # gehalten: die VM wiederholt selbst
                if vk == 0x1B and self.esc and time.monotonic() - self.esc >= ESC_HALTEN:
                    del self.geschluckt[vk]
                    self.esc, self.esc_frei = 0.0, True
                    self.schick(s, keysym, 'Escape', False)
                    self.post.put((s, b'{"raus": 1}'))
                    return False                                # diese Wiederholung bekommt der Browser: er verlaesst das Vollbild
                return True
            del self.geschluckt[vk]
            if vk == 0x1B:
                self.esc = 0.0
            self.schick(s, keysym, TASTE[vk][0], False)
            return True
        if not unten or vk not in FANG_ALLE:
            return False
        s, art = self.wer()
        if s is None:
            return False
        strg, alt, umschalt = (bool(self.u32.GetAsyncKeyState(k) & 0x8000) for k in (0x11, 0x12, 0x10))
        if not (strg and not alt and (vk in FANG_STRG or umschalt and vk in FANG_UMSCHALT)
                or art == 'voll' and (vk in FANG_VOLL or alt and vk in FANG_ALT)):
            return False
        code, keysym = TASTE[vk]
        if umschalt and keysym < 0x100:
            keysym = ord(chr(keysym).upper())
        self.geschluckt[vk] = (s, keysym)
        if vk == 0x1B:
            self.esc = time.monotonic()
        self.schick(s, keysym, code, True)
        if alt:                                # sonst saehe Windows beim Loslassen ein Alt allein und schaltete das Fenster ins Menue
            self.post.put((None, b''))
        return True

    def schleife(self):
        """Der Faden mit dem Haken. Windows ruft ihn ueber die Nachrichtenschleife dieses Fadens auf"""
        try:
            import ctypes
            from ctypes import wintypes
            u32, k32 = ctypes.WinDLL('user32', use_last_error=True), ctypes.WinDLL('kernel32', use_last_error=True)
            ergebnis = ctypes.c_ssize_t
            HOOKPROC = ctypes.WINFUNCTYPE(ergebnis, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

            class KBD(ctypes.Structure):
                _fields_ = [('vk', wintypes.DWORD), ('scan', wintypes.DWORD), ('flags', wintypes.DWORD), ('zeit', wintypes.DWORD),
                            ('extra', ctypes.c_size_t)]
            u32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
            u32.SetWindowsHookExW.restype = wintypes.HHOOK
            u32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
            u32.CallNextHookEx.restype = ergebnis
            u32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
            u32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
            u32.PeekMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT)
            u32.PostThreadMessageW.argtypes = (wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            u32.GetForegroundWindow.restype = wintypes.HWND
            u32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
            u32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
            u32.GetAsyncKeyState.restype = ctypes.c_short
            k32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
            k32.GetModuleHandleW.restype = wintypes.HMODULE
            puffer = ctypes.create_unicode_buffer(512)
            self.vorn = lambda: puffer.value if u32.GetWindowTextW(u32.GetForegroundWindow(), puffer, 512) > 0 else ''

            class KI(ctypes.Structure):
                _fields_ = [('vk', wintypes.WORD), ('scan', wintypes.WORD), ('flags', wintypes.DWORD), ('zeit', wintypes.DWORD), ('extra', ctypes.c_size_t)]

            class MI(ctypes.Structure):                 # nur, damit die Eingabe so gross ist, wie Windows sie erwartet
                _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('daten', wintypes.DWORD), ('flags', wintypes.DWORD), ('zeit', wintypes.DWORD),
                            ('extra', ctypes.c_size_t)]

            class EINGABE(ctypes.Structure):
                class _U(ctypes.Union):
                    _fields_ = [('ki', KI), ('mi', MI)]
                _anonymous_ = ('u',)
                _fields_ = [('art', wintypes.DWORD), ('u', _U)]
            u32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(EINGABE), ctypes.c_int)
            # vkE8 ist keiner Taste zugeordnet (so macht es auch AutoHotkey): Druecken und Loslassen zwischen Alt und dem Loslassen
            # von Alt, und Windows haelt das nicht mehr fuer ein Alt allein. Der Browser bekommt eine Taste ohne Bedeutung.
            maske = (EINGABE * 2)(EINGABE(art=1, ki=KI(vk=0xE8)), EINGABE(art=1, ki=KI(vk=0xE8, flags=2)))
            self.maske = lambda: u32.SendInput(2, maske, ctypes.sizeof(EINGABE))

            def haken(n, w, l):
                try:
                    if n == 0:
                        k = ctypes.cast(l, ctypes.POINTER(KBD)).contents
                        if self.pruefe(k.vk, k.flags, w in (0x100, 0x104)):     # WM_KEYDOWN, WM_SYSKEYDOWN
                            return 1
                except Exception:          # noqa: BLE001 - ein Fehler hier darf nie die Tastatur festhalten
                    pass
                return u32.CallNextHookEx(None, n, w, l)
            self.proc, msg, da = HOOKPROC(haken), wintypes.MSG(), None
            u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)     # die Nachrichtenschlange anlegen, bevor jemand etwas schickt
            self.u32, self.tid = u32, k32.GetCurrentThreadId()
        except (ImportError, AttributeError, OSError):
            return
        finally:
            self.bereit.set()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message in (WM_AN, WM_AUS) and da:
                u32.UnhookWindowsHookEx(da)
                da = None
            if msg.message == WM_AUS:              # keine Seite mehr: was noch gehalten wird, laesst man bei Windows los
                self.geschluckt.clear()
                self.esc = 0.0
            if msg.message == WM_AN:
                da = u32.SetWindowsHookExW(13, self.proc, k32.GetModuleHandleW(None), 0)     # WH_KEYBOARD_LL


# Unter Linux (X11) gibt es keinen solchen Haken, aber der X-Server gibt einem Programm einzelne Tastenkombinationen ganz (XGrabKey): Sie
# kommen dann hier an und nicht beim Browser. Geholt werden sie nur, solange wer() eine Seite nennt, sonst gehoeren sie wieder allen.
# Es sind dieselben wie unter Windows im Fenster. Alt+Tab, Alt+F4 und die Windows-Taste hat dort schon die Fensterverwaltung.
# Dazu die Maustasten 4 und 5 (bei X 8 und 9), solange der Zeiger ueber der VM steht (maus): Firefox geht damit unter Linux eine Seite
# zurueck oder vor und sagt der Seite nichts davon. Die VM bekommt die Tasten "Zurueck" und "Vor", wie in turbo.js.
# Unter Wayland darf das kein Programm, dort bleibt es beim Browser (moeglich()).
X_UMSCHALT, X_FEST, X_STRG, X_NUM = 1, 2, 4, 16                 # ShiftMask, LockMask, ControlMask, Mod2Mask
X_MAUS = {8: (0x1008FF26, 'BrowserBack'), 9: (0x1008FF27, 'BrowserForward')}


class TastenfangX(Tastenfang):
    def __init__(self):
        super().__init__()
        self.wach, self.ruf = threading.Event(), socket.socketpair()
        self.ruf[0].setblocking(False)
        self.ruf[1].setblocking(False)

    @staticmethod
    def moeglich():
        return sys.platform.startswith('linux') and bool(os.environ.get('DISPLAY')) and os.environ.get('XDG_SESSION_TYPE') != 'wayland'

    def melde(self, was):
        self.wach.set()
        try:
            self.ruf[1].send(b'.')                 # weckt select in schleife
        except OSError:
            pass

    def schleife(self):
        try:
            import ctypes
            from ctypes import POINTER, byref, c_char_p, c_int, c_long, c_uint, c_ulong, c_void_p
            x = ctypes.CDLL('libX11.so.6')

            class TASTENDRUCK(ctypes.Structure):               # XKeyEvent
                _fields_ = [('art', c_int), ('nr', c_ulong), ('gesendet', c_int), ('d', c_void_p), ('fenster', c_ulong), ('wurzel', c_ulong),
                            ('unter', c_ulong), ('zeit', c_ulong), ('x', c_int), ('y', c_int), ('xw', c_int), ('yw', c_int),
                            ('stand', c_uint), ('taste', c_uint), ('gleich', c_int)]

            class EREIGNIS(ctypes.Union):                      # XEvent
                _fields_ = [('art', c_int), ('t', TASTENDRUCK), ('platz', c_long * 24)]
            for name, erg, *arg in (('XOpenDisplay', c_void_p, c_char_p), ('XDefaultRootWindow', c_ulong, c_void_p), ('XConnectionNumber', c_int, c_void_p),
                                    ('XPending', c_int, c_void_p), ('XNextEvent', c_int, c_void_p, POINTER(EREIGNIS)), ('XFlush', c_int, c_void_p),
                                    ('XSync', c_int, c_void_p, c_int), ('XSelectInput', c_int, c_void_p, c_ulong, c_long),
                                    ('XInternAtom', c_ulong, c_void_p, c_char_p, c_int), ('XKeysymToKeycode', ctypes.c_ubyte, c_void_p, c_ulong),
                                    ('XGrabKey', c_int, c_void_p, c_int, c_uint, c_ulong, c_int, c_int, c_int),
                                    ('XGrabButton', c_int, c_void_p, c_uint, c_uint, c_ulong, c_int, c_uint, c_int, c_int, c_ulong, c_ulong),
                                    ('XUngrabButton', c_int, c_void_p, c_uint, c_uint, c_ulong),
                                    ('XUngrabKey', c_int, c_void_p, c_int, c_uint, c_ulong), ('XUngrabKeyboard', c_int, c_void_p, c_ulong), ('XFree', c_int, c_void_p),
                                    ('XGetWindowProperty', c_int, c_void_p, c_ulong, c_ulong, c_long, c_long, c_int, c_ulong, POINTER(c_ulong), POINTER(c_int),
                                     POINTER(c_ulong), POINTER(c_ulong), POINTER(c_void_p)),
                                    ('XSetIOErrorExitHandler', None, c_void_p, c_void_p, c_void_p)):
                f = getattr(x, name)               # fehlt die letzte (libX11 vor 1.7), geht es nicht: Endet X, beendete Xlib sonst dieses Programm
                f.restype, f.argtypes = erg, arg
            d = x.XOpenDisplay(None)
            if not d:
                return
            weg = []                               # die Leitung zu X ist zu (abgemeldet)
            FEHLER, ENDE = ctypes.CFUNCTYPE(c_int, c_void_p, c_void_p), ctypes.CFUNCTYPE(None, c_void_p, c_void_p)
            self.proc = FEHLER(lambda d_, e: 0), ENDE(lambda d_, e: weg.append(1))     # eine Kombination hat schon jemand, ein Fenster ist gerade zu: macht nichts
            x.XSetErrorHandler(self.proc[0])
            x.XSetIOErrorExitHandler(d, self.proc[1], None)
            wurzel, aktiv, name, utf8 = x.XDefaultRootWindow(d), *(x.XInternAtom(d, n, 0) for n in (b'_NET_ACTIVE_WINDOW', b'_NET_WM_NAME', b'UTF8_STRING'))

            def lies(fenster, was, lang):
                typ, form, n, rest, p = c_ulong(), c_int(), c_ulong(), c_ulong(), c_void_p()
                if x.XGetWindowProperty(d, fenster, was, 0, lang, 0, 0, byref(typ), byref(form), byref(n), byref(rest), byref(p)) or not p:
                    return b''
                b = ctypes.string_at(p, n.value * (ctypes.sizeof(c_long) if form.value == 32 else form.value // 8))
                x.XFree(p)
                return b if typ.value == utf8 or form.value == 32 else b''

            def vorn():
                b = lies(wurzel, aktiv, 1)
                f = int.from_bytes(b[:ctypes.sizeof(c_long)], sys.byteorder)
                return lies(f, name, 256).decode('utf-8', 'replace') if f else ''
            self.vorn = vorn
            codes = {x.XKeysymToKeycode(d, TASTE[vk][1]): vk for vk in FANG_STRG | FANG_UMSCHALT}
            codes.pop(0, None)
            x.XSelectInput(d, wurzel, 1 << 22)     # PropertyChangeMask: ein anderes Fenster ist vorn
            self.tid = 1
        except (ImportError, AttributeError, OSError):
            return
        finally:
            self.bereit.set()
        e, haelt, maus, da = EREIGNIS(), False, False, None
        while not weg:
            if not self.seiten and not haelt and not maus:
                self.wach.wait()
            self.wach.clear()
            s, _ = self.wer()
            if haelt != (s is not None):
                haelt = s is not None
                for k, vk in codes.items() if haelt else ():
                    for m in (X_STRG, X_STRG | X_UMSCHALT) if vk in FANG_STRG else (X_STRG | X_UMSCHALT,):
                        for fest in (0, X_FEST, X_NUM, X_FEST | X_NUM):      # Feststell- und Num-Taste zaehlen fuer X mit
                            x.XGrabKey(d, k, m | fest, wurzel, 0, 1, 1)
                if not haelt:
                    x.XUngrabKey(d, 0, 1 << 15, wurzel)                      # AnyKey, AnyModifier
            if maus != bool(s and self.seiten.get(s, {}).get('maus')):
                maus = not maus
                for t in X_MAUS:                                             # ButtonPressMask | ButtonReleaseMask
                    x.XGrabButton(d, t, 1 << 15, wurzel, 0, 12, 1, 1, 0, 0) if maus else x.XUngrabButton(d, t, 1 << 15, wurzel)
            x.XFlush(d)
            if not weg and not x.XPending(d):
                select.select([x.XConnectionNumber(d), self.ruf[0]], [], [], 0.1)
                try:
                    self.ruf[0].recv(4096)
                except OSError:
                    pass
            while not weg and x.XPending(d):
                x.XNextEvent(d, byref(e))
                if e.art in (4, 5) and e.t.taste in X_MAUS:                  # ButtonPress, ButtonRelease: XButtonEvent ist gleich aufgebaut
                    if e.art == 4:
                        da = self.wer()[0]
                    if da is not None:
                        self.schick(da, *X_MAUS[e.t.taste], e.art == 4)
                elif e.art == 2 and e.t.taste in codes:                      # KeyPress
                    # Bis zum Loslassen bekaeme sonst nur dieses Programm alle Tasten: Der Browser saehe nicht, dass Strg losgelassen wird. Darum
                    # gleich wieder frei. Haelt man die Taste, meldet X sie immer neu, jedes Mal kommt sie hier an. Der Browser haelt sein
                    # Fenster dabei kurz fuer verlassen und laesst in der VM alles los, also sagt die Meldung dazu, was gehalten wird (m).
                    x.XUngrabKeyboard(d, 0)
                    x.XFlush(d)
                    s, _ = self.wer()
                    if s is not None:
                        code, keysym = TASTE[codes[e.t.taste]]
                        if e.t.stand & X_UMSCHALT and keysym < 0x100:
                            keysym = ord(chr(keysym).upper())
                        self.post.put((s, json.dumps({'k': keysym, 'c': code, 'd': 2, 'm': 3 if e.t.stand & X_UMSCHALT else 1}).encode()))
        self.tid, self.faden = 0, None                                       # die naechste Seite versucht es neu


TASTEN = TastenfangX() if TastenfangX.moeglich() else Tastenfang()


def upgrade(h):
    """Aus der HTTP-Anfrage einen WebSocket machen"""
    key = base64.b64encode(hashlib.sha1((h.headers['Sec-WebSocket-Key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest())
    h.connection.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ' + key + b'\r\n\r\n')
    h.close_connection = True
    return WebSocket(h.connection, h.rfile)


def handle(h, erlaubt):
    """Alles unter /netz/ fuer einen BaseHTTPRequestHandler. False: gehoert nicht hierher."""
    if not h.path.startswith('/netz/'):
        return False
    origin = h.headers.get('Origin')
    # Ohne Origin kommt nur die eigene Seite (GET auf denselben Server)
    if origin not in erlaubt and not (origin is None and h.headers.get('Sec-Fetch-Site') == 'same-origin'):
        h.close_connection = True
        h.send_error(403)
        return True
    if h.path == '/netz/tasten' and h.headers.get('Upgrade', '').lower() == 'websocket':
        if not WIN and not TastenfangX.moeglich():
            h.send_error(404)
            return True
        TASTEN.seite(upgrade(h))
        return True
    if h.path.startswith('/netz/turbo/'):        # schnelle VMs: echtes QEMU auf diesem PC (vmturbo.py daneben)
        try:
            import vmturbo
        except ImportError:
            h.send_error(404)
            return True
        vmturbo.handle(h, origin, upgrade)
        return True
    if h.path == '/netz/tcp' and h.headers.get('Upgrade', '').lower() == 'websocket':
        Netz(upgrade(h)).laufen()
        return True
    body = h.rfile.read(min(int(h.headers.get('Content-Length', 0)), 4096))
    if h.command == 'OPTIONS':
        out = b''
    elif h.path == '/netz/info':
        out = json.dumps({'netz': 1}).encode()
    elif h.path == '/netz/anschluss':
        out = json.dumps(anschluss()).encode()
    elif h.path == '/netz/dns' and len(body) > 16:
        try:
            out = dns(body)
        except (IndexError, struct.error):
            out = b''
    else:
        h.send_error(404)
        return True
    h.send_response(200)
    h.send_header('Content-Length', str(len(out)))
    h.send_header('Access-Control-Allow-Origin', origin or 'null')
    h.send_header('Access-Control-Allow-Private-Network', 'true')
    h.send_header('Cross-Origin-Resource-Policy', 'cross-origin')
    h.end_headers()
    h.wfile.write(out)
    return True


# ── Von selbst starten: der Link glappa-hilfe:// und die Anmeldung, nur fuer diesen Benutzer, ohne Admin ──
def selbst(link=False):
    """Wie dieses Programm ohne Fenster startet. Mit dem Python des Systems, nicht dem einer virtuellen Umgebung, aus der man es
    vielleicht gerade aufruft: verschwindet die, startete es sonst nicht mehr. Es braucht ohnehin nur die Standardbibliothek."""
    py = getattr(sys, '_base_executable', '') or sys.executable
    if WIN and os.path.exists(os.path.join(os.path.dirname(py), 'pythonw.exe')):
        py = os.path.join(os.path.dirname(py), 'pythonw.exe')
    return [py, os.path.abspath(__file__), *(['--vom-link'] if link else [])]


def orte():
    """Wo unter Linux was liegt"""
    h = os.path.expanduser('~')
    return {'link': os.path.join(h, '.local/share/applications', LINK + '.desktop'), 'dienst': os.path.join(h, '.config/systemd/user', LINK + '.service'),
            'autostart': os.path.join(h, '.config/autostart', LINK + '.desktop')}


def eingerichtet():
    """{link, anmeldung}: startet die Seite es selbst, startet es mit der Anmeldung?"""
    if WIN:
        import winreg
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf'Software\Classes\{LINK}\shell\open\command'))
            link = True
        except OSError:
            link = False
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Run') as k:
                winreg.QueryValueEx(k, 'GlappaHilfsprogramm')
            an = True
        except OSError:
            an = False
        return {'link': link, 'anmeldung': an}
    o = orte()
    return {'link': os.path.exists(o['link']), 'anmeldung': os.path.exists(o['dienst']) or os.path.exists(o['autostart'])}


def befehl(args):
    return ' '.join(f'"{a}"' if ' ' in a else a for a in args)


def einrichten(an=True):
    """--einrichten (an) und --entfernen. Windows: Registry unter HKCU (Link-Schema und Run), Linux: .desktop-Datei fuer das
    Schema und ein systemd-Benutzerdienst (sonst XDG-Autostart). Gibt zurueck, was es getan hat."""
    getan = []
    if WIN:
        import winreg
        if an:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf'Software\Classes\{LINK}') as k:
                winreg.SetValueEx(k, '', 0, winreg.REG_SZ, 'URL:Glappa Hilfsprogramm')
                winreg.SetValueEx(k, 'URL Protocol', 0, winreg.REG_SZ, '')
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf'Software\Classes\{LINK}\shell\open\command') as k:
                winreg.SetValueEx(k, '', 0, winreg.REG_SZ, befehl(selbst(True)) + ' "%1"')
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Run') as k:
                winreg.SetValueEx(k, 'GlappaHilfsprogramm', 0, winreg.REG_SZ, befehl(selbst()))
            getan += [f'Link {LINK}:// startet: ' + befehl(selbst(True)), 'startet mit der Anmeldung (Autostart, ohne Fenster)']
        else:
            for pfad in (rf'Software\Classes\{LINK}\shell\open\command', rf'Software\Classes\{LINK}\shell\open', rf'Software\Classes\{LINK}\shell', rf'Software\Classes\{LINK}'):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, pfad)
                except OSError:
                    pass
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Run', 0, winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, 'GlappaHilfsprogramm')
            except OSError:
                pass
            getan += ['Link und Autostart entfernt']
        return getan
    if sys.platform == 'darwin':
        return ['Auf dem Mac geht das noch nicht von selbst: python3 vmnetz.py in einem Terminal starten']
    o, py = orte(), [getattr(sys, '_base_executable', '') or sys.executable, os.path.abspath(__file__)]
    lauf = lambda *a: subprocess.run(a, capture_output=True, text=True)
    systemd = bool(shutil.which('systemctl')) and lauf('systemctl', '--user', 'show-environment').returncode == 0
    if an:
        os.makedirs(os.path.dirname(o['link']), exist_ok=True)
        with open(o['link'], 'w') as f:
            f.write(f'[Desktop Entry]\nType=Application\nName=Glappa Hilfsprogramm\nExec={befehl(py)} --vom-link %u\nMimeType=x-scheme-handler/{LINK};\nNoDisplay=true\nTerminal=false\n')
        if shutil.which('xdg-mime'):
            lauf('xdg-mime', 'default', LINK + '.desktop', 'x-scheme-handler/' + LINK)
        if shutil.which('update-desktop-database'):
            lauf('update-desktop-database', os.path.dirname(o['link']))
        getan.append(f'Link {LINK}:// startet es ({o["link"]})')
        dienst = False
        if systemd:                          # ein Benutzerdienst: startet mit der Anmeldung, mit linger schon beim Hochfahren
            os.makedirs(os.path.dirname(o['dienst']), exist_ok=True)
            with open(o['dienst'], 'w') as f:
                f.write(f'[Unit]\nDescription=Glappa Hilfsprogramm (schnelle VMs fuer terminal.html)\n\n[Service]\nExecStart={befehl(py)}\nRestart=on-failure\n\n[Install]\nWantedBy=default.target\n')
            lauf('systemctl', '--user', 'daemon-reload')
            r = lauf('systemctl', '--user', 'enable', LINK + '.service')
            if r.returncode == 0:                # restart: laeuft schon eine aeltere Fassung als Dienst, kommt jetzt diese
                r = lauf('systemctl', '--user', 'restart', LINK + '.service')
            dienst = r.returncode == 0
            if dienst:
                getan.append('Dienst ' + LINK + '.service laeuft und startet mit der Anmeldung')
                r = lauf('loginctl', 'enable-linger', os.environ.get('USER', ''))
                getan.append('laeuft auch ohne Anmeldung, gleich ab dem Hochfahren (linger)' if r.returncode == 0 else
                             'ab dem Hochfahren ohne Anmeldung ginge mit: sudo loginctl enable-linger ' + os.environ.get('USER', ''))
            else:
                os.remove(o['dienst'])
                getan.append('Benutzerdienst ging nicht (' + (r.stderr or r.stdout).strip()[-120:] + '), nehme den Autostart der Anmeldung')
        if not dienst:
            os.makedirs(os.path.dirname(o['autostart']), exist_ok=True)
            with open(o['autostart'], 'w') as f:
                f.write(f'[Desktop Entry]\nType=Application\nName=Glappa Hilfsprogramm\nExec={befehl(py)}\nNoDisplay=true\nTerminal=false\n')
            getan.append('startet mit der Anmeldung (' + o['autostart'] + ')')
    else:
        if systemd and os.path.exists(o['dienst']):
            lauf('systemctl', '--user', 'disable', '--now', LINK + '.service')
        for f in o.values():
            try:
                os.remove(f)
            except OSError:
                pass
        getan.append('Link und Autostart entfernt')
    return getan


def laeuft_schon():
    try:
        socket.create_connection(('127.0.0.1', PORT), 1).close()
        return True
    except OSError:
        return False


def abloesen():
    """Vor --einrichten: laeuft schon ein Hilfsprogramm (oft eine aeltere Fassung, von Hand oder als Dienst gestartet), beenden.
    Die VMs laufen weiter, das neue nimmt sie auf (vmturbo finden()). Der Dienst wird angehalten, nicht beendet: sonst kaeme er
    gleich wieder (oder gar nicht, wenn er sauber endete)."""
    if not laeuft_schon():
        return
    if not WIN and shutil.which('systemctl'):
        subprocess.run(['systemctl', '--user', 'stop', LINK + '.service'], capture_output=True)
    if laeuft_schon():
        try:
            import http.client
            c = http.client.HTTPConnection('127.0.0.1', PORT, timeout=5)
            c.request('POST', '/netz/turbo/beenden', body=b'{}', headers={'Origin': sorted(ERLAUBT)[0], 'Content-Type': 'text/plain'})
            c.getresponse().read()
        except OSError:
            pass
    for _ in range(40):
        if not laeuft_schon():
            return
        time.sleep(0.25)


def fassung_hier():
    """WERKZEUGE der vmturbo.py neben diesem Programm, ohne sie zu laden (0: keine)"""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vmturbo.py'), 'rb') as f:
            m = re.search(rb'^WERKZEUGE = (\d+)', f.read(8 << 20), re.M)
        return int(m[1]) if m else 0
    except OSError:
        return 0


def aelteres_abloesen():
    """Laeuft schon ein Hilfsprogramm, aber ein aelteres als dieses, beenden und selbst laufen. Unter Windows startete das
    Aktualisieren bis Fassung 10 nicht neu (sys.stdout war None): die neue Fassung lag schon auf der Platte, im Speicher lief die
    alte. Startet die Seite dann dieses hier ueber den Link, loest es das alte ab. True: der Port ist jetzt frei.
    Nur unter Windows: unter Linux startet es sich mit execv neu, und ein Dienst (systemd) bliebe sonst angehalten."""
    if not WIN:
        return False
    hier = fassung_hier()
    try:
        c = http.client.HTTPConnection('127.0.0.1', PORT, timeout=60)
        c.request('GET', '/netz/turbo/info', headers={'Origin': sorted(ERLAUBT)[0]})
        r = c.getresponse()
        alt = json.loads(r.read(1 << 20)) if r.status == 200 else {}
    except (OSError, ValueError, http.client.HTTPException):
        return False
    if not isinstance(alt.get('werkzeuge'), int) or alt['werkzeuge'] >= hier or not alt.get('beenden'):
        return False
    print(f'Es laeuft noch Fassung {alt["werkzeuge"]}, diese ist {hier}: loese sie ab.', flush=True)
    abloesen()
    return not laeuft_schon()


def loslaufen():
    """Nach --einrichten gleich starten, ohne Fenster und unabhaengig von diesem Aufruf (der Dienst unter Linux startet sich selbst)"""
    if laeuft_schon():
        return
    if WIN:
        subprocess.Popen(selbst(), creationflags=0x00000008 | 0x00000200 | 0x08000000, close_fds=True,   # DETACHED, NEW_GROUP, NO_WINDOW
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(selbst(), start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        if laeuft_schon():
            return
        time.sleep(0.25)


if __name__ == '__main__':
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def do_GET(self):
            handle(self, ERLAUBT) or self.send_error(404)

        do_POST = do_OPTIONS = do_GET

        def log_message(self, *args):
            pass

    if '--einrichten' in sys.argv or '--entfernen' in sys.argv:
        an = '--einrichten' in sys.argv
        if an and '--ja' not in sys.argv:
            print('Das Hilfsprogramm startet QEMU auf diesem Rechner fuer die schnellen VMs von terminal.html. Benutzung auf eigene Verantwortung,')
            print('ohne Gewaehr: fuer Daten in den VMs und fuer Schaeden durch Einstellungen (etwa GPU-Durchreichen) haften wir nur nach')
            print(f'den Nutzungsbedingungen: {BEDINGUNGEN}')
            if input('Einverstanden? (ja/nein) ').strip().lower() not in ('ja', 'j', 'yes', 'y'):
                sys.exit('Nichts geaendert.')
        if an:
            abloesen()
        for z in einrichten(an):
            print('  ' + z)
        if an:
            loslaufen()
        print('Fertig.' + ((' Es laeuft jetzt' if laeuft_schon() else ' Es laeuft noch nicht (python3 vmnetz.py startet es von Hand)') +
                           ', und die Seite startet es selbst, wenn sie es braucht.' if an else ''))
        sys.exit(0)
    if os.environ.pop('GLAPPA_NEUSTART', ''):    # vom alten gestartet (vmturbo.neu_starten unter Windows): warten, bis es weg ist
        for _ in range(80):
            if not laeuft_schon():
                break
            time.sleep(0.25)
    if laeuft_schon() and not aelteres_abloesen():   # schon da (der Link oder der Autostart kam doppelt): nichts zu tun
        print(f'Laeuft schon auf Port {PORT}.', flush=True)
        sys.exit(0)
    try:
        server = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError as e:
        sys.exit(f'Port {PORT} ist belegt: {e}')
    # erst lauschen, dann die (langsame) Adresse im Netz suchen: so antwortet es der Seite gleich
    threading.Thread(target=lambda: print(f'Bereit. VMs aus terminal.html haengen jetzt an diesem PC ({lan_ip()}). Strg+C beendet.', flush=True), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
