"""weiche.py - der Ausgang hinter privoxy: ueber Tor oder direkt, je nachdem, was in WEG steht ("tor" oder "direkt").

privoxy schickt jede Verbindung des Gastes als SOCKS5 hierher (forward-socks5t: der Name kommt mit, nicht die Adresse).
  tor     die Bytes gehen unveraendert an Tor (127.0.0.1:9050), den Namen loest erst Tor auf. Wie vorher ohne Weiche.
  direkt  hier aufloesen und nur zu oeffentlichen Adressen verbinden: nie zum Server selbst, zu seinen Docker-Netzen,
          localhost, link-local (169.254.169.254: Metadaten des Anbieters) oder privaten Netzen, sonst kaeme der Gast ueber
          diesen Umweg an Dienste, die er nicht sehen soll. Verbunden wird zu genau der geprueften Adresse (kein zweites
          Aufloesen, das eine andere liefern koennte). Port 25 bleibt zu, damit niemand Spam von der Adresse des Servers
          verschickt.
Wechselt der Weg, gehen alle offenen Verbindungen des anderen sofort zu: nach dem Umschalten auf Tor laeuft nichts mehr
direkt weiter. Fehlt die Datei: Tor. Den Weg schreibt shellgate (server.py: schreibe_weg).
Protokolliert wird kein Ziel, nur Start und Fehler.
"""
import ipaddress
import os
import socket
import struct
import sys
import threading
import time

WEG = os.environ.get('WEICHE_WEG', '/var/lib/glappa/weg')
TOR = ('127.0.0.1', 9050)
HIER = ('127.0.0.1', int(os.environ.get('WEICHE_PORT', '9060')))
HOECHSTENS = 512                      # Verbindungen zugleich
GESPERRT = [ipaddress.ip_network(n) for n in ('64:ff9b::/96', '64:ff9b:1::/48', '2002::/16')]   # NAT64, 6to4: koennten innen landen
PORTS_ZU = {25}

_offen: dict = {}                     # Socket -> Weg, unter dem er aufging
_sperre = threading.Lock()


_zuletzt = 'tor'


def weg() -> str:
    """Fehlt die Datei: Tor. Steht gerade nichts Ganzes darin (shellgate schreibt sie eben neu): wie zuletzt."""
    global _zuletzt
    try:
        with open(WEG) as f:
            inhalt = f.read().strip()
    except FileNotFoundError:
        inhalt = 'tor'
    except OSError:
        return _zuletzt
    if inhalt in ('tor', 'direkt'):
        _zuletzt = inhalt
    return _zuletzt


def oeffentlich(adresse: str) -> bool:
    try:
        a = ipaddress.ip_address(adresse.split('%')[0])
    except ValueError:
        return False
    if a.version == 6:
        if a.ipv4_mapped:
            a = a.ipv4_mapped
        elif any(a in n for n in GESPERRT):
            return False
    return a.is_global and not a.is_multicast


def lies(s: socket.socket, n: int) -> bytes:
    b = b''
    while len(b) < n:
        d = s.recv(n - len(b))
        if not d:
            raise ConnectionError('zu')
        b += d
    return b


def antwort(s: socket.socket, code: int) -> None:
    s.sendall(bytes([5, code, 0, 1, 0, 0, 0, 0, 0, 0]))


def direkt(c: socket.socket) -> socket.socket:
    """SOCKS5 wie privoxy es spricht: ohne Anmeldung, nur CONNECT. Liefert die Verbindung zum Ziel."""
    c.settimeout(30)
    version, n = lies(c, 2)
    if version != 5:
        raise ConnectionError('kein SOCKS5')
    if 0 not in lies(c, n):
        c.sendall(b'\x05\xff')
        raise ConnectionError('nur ohne Anmeldung')
    c.sendall(b'\x05\x00')
    version, befehl, _, art = lies(c, 4)
    if art == 1:
        ziel = socket.inet_ntop(socket.AF_INET, lies(c, 4))
    elif art == 3:
        ziel = lies(c, lies(c, 1)[0]).decode('ascii', 'replace')
    elif art == 4:
        ziel = socket.inet_ntop(socket.AF_INET6, lies(c, 16))
    else:
        antwort(c, 8)
        raise ConnectionError('Adressart')
    port = struct.unpack('>H', lies(c, 2))[0]
    if version != 5 or befehl != 1:
        antwort(c, 7)
        raise ConnectionError('nur CONNECT')
    if port in PORTS_ZU or not port:
        antwort(c, 2)
        raise ConnectionError('Port gesperrt')
    try:
        if not ziel or '�' in ziel:
            raise UnicodeError
        adressen = list(dict.fromkeys(a[4][0] for a in socket.getaddrinfo(ziel, port, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        antwort(c, 4)
        raise ConnectionError('unbekannt')
    gut = [a for a in adressen if oeffentlich(a)]
    if not gut:
        antwort(c, 2)
        raise ConnectionError('nicht oeffentlich')
    for a in gut:
        try:
            z = socket.create_connection((a, port), 15)
            break
        except OSError:
            z = None
    if z is None:
        antwort(c, 5)
        raise ConnectionError('Ziel antwortet nicht')
    antwort(c, 0)
    return z


def pumpe(von: socket.socket, nach: socket.socket) -> None:
    """Eine Richtung. Ist sie fertig, bekommt die andere Seite ein halbes Schliessen, die Gegenrichtung laeuft weiter."""
    try:
        while d := von.recv(1 << 16):
            nach.sendall(d)
        nach.shutdown(socket.SHUT_WR)
    except OSError:
        for s in (von, nach):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def bediene(c: socket.socket) -> None:
    w, z = weg(), None
    try:
        z = socket.create_connection(TOR, 10) if w == 'tor' else direkt(c)
        for s in (c, z):
            s.settimeout(None)
        with _sperre:
            _offen[c] = _offen[z] = w
        if weg() != w:                        # gerade umgeschaltet
            return
        gegen = threading.Thread(target=pumpe, args=(z, c), daemon=True)
        gegen.start()
        pumpe(c, z)
        gegen.join()
    except (OSError, ValueError):
        pass
    finally:
        with _sperre:
            _offen.pop(c, None)
            if z is not None:
                _offen.pop(z, None)
        for s in (c, z):
            if s is not None:
                s.close()


def waechter() -> None:
    jetzt = weg()
    while True:
        time.sleep(1)
        neu = weg()
        if neu == jetzt:
            continue
        print(f'[weiche] Weg jetzt: {neu}', flush=True)
        jetzt = neu
        with _sperre:
            alte = [s for s, w in _offen.items() if w != neu]
        for s in alte:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def main() -> None:
    server = socket.create_server(HIER, backlog=128)
    threading.Thread(target=waechter, daemon=True).start()
    print(f'[weiche] lauscht auf {HIER[0]}:{HIER[1]}, Weg: {weg()}', flush=True)
    while True:
        c, _ = server.accept()
        if len(_offen) >= 2 * HOECHSTENS:
            c.close()
            continue
        threading.Thread(target=bediene, args=(c,), daemon=True).start()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
