"""Haengt die VM aus terminal.html ans lokale Netz:  python vmnetz.py      (Strg+C beendet)

  python vmnetz.py --einrichten   einmal: danach startet die Seite es selbst (Link glappa-hilfe://) und es laeuft ab der Anmeldung
  python vmnetz.py --entfernen    das wieder rueckgaengig machen

Ein Browser darf weder lauschen noch rohe Verbindungen aufbauen. Das macht dieses Programm
fuer ihn, mehr nicht, und es braucht nur Python, keine Admin-Rechte:
  * Die VM kommt mit TCP ueberall hin: https, ssh, git, Geraete im eigenen Netz. Nur nicht an
    diesen PC selbst (gesperrt()): dort lauschen dieses Programm und QMP/VNC der schnellen VMs.
  * Jeder Port, auf dem in der VM jemand lauscht, ist unter der Adresse dieses PCs offen,
    auf allen Geraeten im lokalen Netz. Schliesst sich die VM, ist alles wieder zu.

Wer darf: nur Seiten aus ERLAUBT. Andere Seiten im selben Browser werden abgewiesen, sonst
koennte jede Webseite ueber diesen PC ins lokale Netz. Gelauscht wird nur auf der Adresse im
lokalen Netz, nicht im VPN. GLAPPA_LAN_IP=... legt sie fest, falls die falsche erkannt wird.

Das Gegenstueck im Browser ist term/netz.js, dort steht auch der Aufbau der Rahmen.
Beim lokalen Testen steckt das hier schon in terminal-lokal.py."""
import base64, hashlib, http.server, ipaddress, json, os, queue, re, shutil, socket, struct, subprocess, sys, threading, time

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
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))      # schickt nichts, fragt nur nach dem Weg
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'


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
    if laeuft_schon():                       # schon da (der Link oder der Autostart kam doppelt): nichts zu tun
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
