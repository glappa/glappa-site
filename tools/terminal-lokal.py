"""Terminal lokal testen, nur auf diesem Rechner:  python tools/terminal-lokal.py
Oeffnet http://localhost:8088/terminal.html im Browser. Strg+C beendet.

Macht nach, was auf dem VPS der Apache tut (_docker/apache/home.glappa.de.conf): Seite
ausliefern, Paketspiegel durchreichen, Server-VM durchreichen. Aenderungen an den
Dateien sind nach F5 im Browser da, neu starten muss man dafuer nichts.

Die VM haengt dabei gleich am lokalen Netz (vmnetz.py). Die Server-VM laeuft dafuer im Docker dieses Rechners, unter Windows in WSL:
tools/server-vm-lokal.sh startet sie. Ohne Docker geht alles andere trotzdem.
Mit einer Portnummer dahinter bleibt der Browser zu und Docker unberuehrt."""
import http.server, os, pathlib, shutil, socket, ssl, subprocess, sys, threading, urllib.error, urllib.request, webbrowser
import vmnetz

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8088
URL = f'http://localhost:{PORT}/terminal.html'
ORIGINS = (f'http://localhost:{PORT}', f'http://127.0.0.1:{PORT}')
MIRROR = {'/alpine/': 'https://dl-cdn.alpinelinux.org/alpine/', '/ubuntu-base/': 'http://cdimage.ubuntu.com/ubuntu-base/',
          '/ubuntu/': 'http://archive.ubuntu.com/ubuntu/', '/debian/': 'http://deb.debian.org/debian/',
          '/debian-security/': 'http://deb.debian.org/debian-security/'}
SERVERVM = {'/api/shell/ws': (8765, '/'), '/api/shell/vnc': (8766, '/'), **{f'/api/shell/{p}': (8767, '/' + p) for p in ('anmelden', 'abmelden', 'ich', 'datei', 'schluessel-neu', 'schluessel-fertig', 'schluessel-weg', 'schluessel-frage', 'schluessel-auf')}}

# Nur die Wurzelzertifikate von Windows laden: im Zwischenspeicher daneben liegen oft
# abgelaufene, an denen Python bei gueltigen Seiten scheitert.
TLS = ssl.create_default_context()
if sys.platform == 'win32':
    TLS = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    for cert, kind, _ in ssl.enum_certificates('ROOT'):
        if kind == 'x509_asn':
            try:
                TLS.load_verify_locations(cadata=cert)
            except ssl.SSLError:
                pass


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      '.js': 'text/javascript', '.wasm': 'application/wasm', '.webmanifest': 'application/manifest+json'}

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        if self.path.startswith(('/terminal.html', '/term/')):   # wie im Apache: Threads fuer die KI
            self.send_header('Cross-Origin-Opener-Policy', 'same-origin')
            self.send_header('Cross-Origin-Embedder-Policy', 'require-corp')
        super().end_headers()

    def log_message(self, *args):
        pass

    def do_POST(self):
        vmnetz.handle(self, ORIGINS) or self.servervm() or self.send_error(404)

    def do_GET(self):
        vmnetz.handle(self, ORIGINS) or self.servervm() or self.mirror() or super().do_GET()

    def servervm(self):
        """Anfrage unveraendert an shellgate/displaygate, danach laufen Bytes in beide
        Richtungen, bis einer auflegt. Das reicht fuer WebSocket und normales HTTP.
        Ob die Seite darf, pruefen die beiden selbst (_docker/shellgate/zugang.py)."""
        path, _, query = self.path.partition('?')
        if path not in SERVERVM:
            return False
        self.close_connection = True
        port, target = SERVERVM[path]
        try:
            back = socket.create_connection(('127.0.0.1', port), 5)
        except OSError:
            self.send_error(503)
            return True
        back.settimeout(None)
        self.headers['X-Forwarded-For'] = '127.0.0.1'
        rest = int(self.headers.get('Content-Length', 0))
        head = [f'{self.command} {target}{"?" + query if query else ""} HTTP/1.1', *(f'{k}: {v}' for k, v in self.headers.items())]
        back.sendall('\r\n'.join(head + ['', '']).encode('latin1'))
        try:
            while rest and (data := self.rfile.read1(min(rest, 65536))):
                back.sendall(data)
                rest -= len(data)
        except OSError:                                 # sie hat schon geantwortet, etwa "zu gross"
            pass

        def pump(a, b):
            try:
                while data := a.recv(65536):
                    b.sendall(data)
            except OSError:
                pass
            for s in (a, b):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        threading.Thread(target=pump, args=(self.connection, back), daemon=True).start()
        pump(back, self.connection)
        back.close()
        return True

    def mirror(self):
        prefix = next((path for path in MIRROR if self.path.startswith(path)), None)
        if not prefix:
            return False
        try:
            with urllib.request.urlopen(MIRROR[prefix] + self.path[len(prefix):], timeout=60, context=TLS) as r:
                code, body = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, body = e.code, b''
        except OSError:
            code, body = 502, b''
        self.send_response(code)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return True


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = sys.platform != 'win32'   # Windows liesse sonst zwei auf denselben Port

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):   # Tab zugemacht: egal
            super().handle_error(request, client_address)


def start_servervm():
    win = sys.platform == 'win32'
    if not shutil.which('wsl' if win else 'docker'):
        return print('Server-VM: kein Docker gefunden, bleibt aus.', flush=True)
    print('Server-VM: startet, beim ersten Mal dauert das einige Minuten ...', flush=True)
    r = subprocess.run((['wsl', '--cd', os.getcwd(), '--'] if win else []) + ['sh', 'tools/server-vm-lokal.sh'],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode:
        return print(r.stdout.decode('utf-8', 'replace').replace('\0', '')[-1500:] + '\nServer-VM: Start fehlgeschlagen, der Rest geht.', flush=True)
    print('Server-VM: bereit (ueber die Secret Page). Passwort:', pathlib.Path('tools/server-vm-passwort.txt').read_text().strip(), flush=True)


os.chdir(pathlib.Path(__file__).resolve().parent.parent)
try:
    server = Server(('127.0.0.1', PORT), Handler)
except OSError:
    print(f'Auf Port {PORT} laeuft schon etwas, wahrscheinlich dieser Testserver: {URL}')
    webbrowser.open(URL)
    sys.exit(1)
print(f'Terminal: {URL}   (Strg+C beendet)', flush=True)
if len(sys.argv) < 2:
    threading.Thread(target=start_servervm, daemon=True).start()
    threading.Timer(1, webbrowser.open, [URL]).start()
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
