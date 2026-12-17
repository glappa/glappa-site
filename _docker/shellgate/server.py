"""
shellgate — schaltet die EINE Server-VM ein und aus (term/server.js, im Terminal ein Rechner wie jeder andere).

  Browser <--WebSocket--> shellgate --Docker-API (docker.sock)--> Gast-Container (shellvm/) und Egress-Proxy

Die VM ist ein dauerhafter Ubuntu-Container mit festem Namen. Bildschirm, Fenster und Dateien laufen NICHT hier
durch, sondern durch displaygate: das braucht den docker.sock nicht. Der ist praktisch "root auf dem Host", darum
ist dieser Dienst klein und macht nur das. Er nimmt auch keine Passwoerter an, nur den Ausweis, den displaygate
nach dem Passwort ausstellt (zugang.py).

Deine Dateien (/home/fallen) liegen in einem eigenen Volume. Aendert sich das Image, entsteht der Container neu,
und sie bleiben. Nur nachinstallierte Programme sind dann weg.

Protokoll (JSON-Textframes). Ohne gueltigen Ausweis legt der Server mit Code 4401 auf.
  Client -> Server:
    {"type":"an"}        einschalten. Solange diese Verbindung offen ist, bleibt die VM an.
    {"type":"info"}      nur nachsehen
    {"type":"aus"}       ausschalten, fuer alle
    {"type":"stelle", "mem":MB, "cpus":N}     Arbeitsspeicher und Kerne, gilt sofort
    {"type":"netz", "an":bool}   ihr Internet (den Egress-Proxy) anhalten und wieder starten
    {"type":"weg", "tor":bool}   ins Internet ueber Tor (Vorgabe) oder direkt ueber die Adresse des Servers (weiche.py)
    {"type":"neu"}       wegwerfen samt allen Dateien, das naechste "an" legt sie frisch an
  Server -> Client:
    {"type":"info",  "an":bool, "netz":bool, "tor":bool, "mem":MB, "cpus":N, "maxmem":MB, "maxcpus":N}
    {"type":"bereit", ...}                    wie info, nach "an"
    {"type":"aus"}       die VM ist aus (hier, auf einem anderen Geraet oder in ihr selbst)
    {"type":"fehler", "msg":"..."}
"""

import asyncio
import io
import ipaddress
import json
import logging
import os
import tarfile
import threading
import time

import docker
import websockets
from docker.errors import APIError, DockerException

import zugang

logging.basicConfig(level=logging.INFO, format='[shellgate] %(asctime)s %(message)s')
log = logging.getLogger('shellgate')

# ── Config (alles per env, kein Hardcoding von Geheimnissen im Code) ──
GUEST_IMAGE    = os.environ.get('SHELL_IMAGE', 'glappa-shellvm:latest')
GUEST_CONTAINER_NAME = os.environ.get('SHELL_CONTAINER_NAME', 'glappa-shell-persistent')
HOME_VOLUME    = os.environ.get('SHELL_HOME_VOLUME', 'glappa-shell-home')
HOME           = '/home/fallen'
ALT            = GUEST_CONTAINER_NAME + '-alt'
LISTEN_PORT    = int(os.environ.get('SHELL_PORT', '8765'))
SLEEP_AFTER    = int(os.environ.get('SHELL_SLEEP_AFTER', '600'))     # Sek. ohne Benutzer -> VM anhalten, 0 = nie
# Wie viel die VM vom Server bekommt, und wie viel man ihr auf der Seite hoechstens geben kann
MEM, MAX_MEM   = int(os.environ.get('SHELL_MEM', '1024')), int(os.environ.get('SHELL_MAX_MEM', '2048'))      # MB
CPUS, MAX_CPUS = int(os.environ.get('SHELL_CPUS', '1')), int(os.environ.get('SHELL_MAX_CPUS', '2'))

# ── Anti-Tracking-Netztopologie ("Ausgang nur ueber den Egress-Proxy") ──
# Der Gast haengt AUSSCHLIESSLICH am internen LAN (internal=True -> KEIN
# Internet-Gateway). Der einzige Weg nach draussen ist der Egress-Proxy-
# Container, der an beiden Netzen haengt:
#   LAN (internal)  -> Gast <-> Proxy; die tatsaechlich vom Docker vergebene
#                       IP des Proxys wird zur Laufzeit ausgelesen
#                       (egress_lan_ip()) und dem Gast als DNS-Server
#                       gesetzt — kein fest codiertes Subnetz mehr.
#   WAN (Bridge)    -> nur der Proxy, hat darueber Internet (NAT vom Host).
# Im Proxy: Tor (SOCKS) + privoxy (HTTP/HTTPS->Tor) + dnscrypt-proxy (DoH).
# Vorteil ggü. Firewall-Regeln im Gast: KEIN NET_ADMIN im Gast noetig, und
# es ist fail-closed (faellt der Proxy aus, kommt der Gast schlicht nicht
# mehr raus — nichts leakt an ISP/Tracker). Siehe _docker/shell-egress/.
LAN_NETWORK    = os.environ.get('SHELL_LAN_NETWORK', 'glappa-shell-lan')
WAN_NETWORK    = os.environ.get('SHELL_WAN_NETWORK', 'glappa-shell-wan')
EGRESS_IMAGE   = os.environ.get('SHELL_EGRESS_IMAGE', 'glappa-shell-egress:latest')
EGRESS_NAME    = os.environ.get('SHELL_EGRESS_CONTAINER', 'glappa-shell-egress')
PROXY_PORT     = int(os.environ.get('SHELL_PROXY_PORT', '8118'))
# Tor oder direkt: steht im Egress-Container, dort liest es die Weiche (shell-egress/weiche.py) jede Sekunde
WEG_DATEI      = '/var/lib/glappa/weg'
# Was der Gast an Docker-Standardrechten nicht braucht. NET_RAW (rohe Pakete, ARP) war Teil frueherer Ausbrueche aus
# Containern, MKNOD legt Geraetedateien an. Ein Gast ohne genau diese Liste entsteht beim naechsten Einschalten neu.
GAST_CAP_DROP  = ('MKNOD', 'NET_RAW')
# KEIN fest codiertes Subnetz mehr (siehe ensure_networks()) — ein hart
# codierter Wert (10.89.7.0/24) hat auf der VPS mit einem bereits
# existierenden Docker-Netz kollidiert ("Pool overlaps with other one on
# this address space"). Docker waehlt die Range selbst; INNERHALB der
# gewaehlten Range bekommt der Egress-Proxy aber eine GEPINNTE Position
# (letzte nutzbare Adresse, siehe pinned_egress_ip()) — sonst driftet seine
# IP unter der dauerhaft eingebrannten Proxy-Adresse des Gastes weg.

client = docker.from_env()

_offen: set = set()                   # Seiten, die die VM gerade anhaben (oder gerade einschalten)
_bereit: set = set()                  # davon die, bei denen sie schon laeuft
_last_used = time.monotonic()         # seit wann das keine mehr ist
_netz_aus = False                     # jemand hat ihr auf der Seite das Internet abgedreht, gilt bis zum Ausschalten
_guest_lock = threading.Lock()        # Wecken, Schlafenlegen und Umbauen nie gleichzeitig
_weg = None                           # 'tor' oder 'direkt', wie es im Egress steht. None: noch nicht gelesen


def ensure_networks() -> None:
    """Legt die beiden Docker-Netze an, falls noetig — OHNE eigenes
    Subnetz/Gateway anzugeben: Docker waehlt selbst eine freie Range aus
    seinem Standard-Pool. Ein frueher hier fest codiertes Subnetz
    (10.89.7.0/24) hat auf der VPS mit einem bereits existierenden Netz
    kollidiert ("Pool overlaps with other one on this address space") —
    Docker vermeidet solche Kollisionen selbststaendig, wenn man es nicht
    durch eine eigene Vorgabe daran hindert.
      - LAN_NETWORK (internal=True): der Gast haengt NUR hier -> KEIN
        direkter Internet-Zugang.
      - WAN_NETWORK (normaler Bridge): nur der Egress-Proxy haengt hier und
        hat darueber Internet (NAT vom Host)."""
    try:
        client.networks.get(LAN_NETWORK)
    except docker.errors.NotFound:
        log.info('lege internes Gast-Netz %s an (internal, Docker waehlt das Subnetz)', LAN_NETWORK)
        client.networks.create(LAN_NETWORK, driver='bridge', internal=True)
    try:
        client.networks.get(WAN_NETWORK)
    except docker.errors.NotFound:
        log.info('lege Egress-Netz %s an (mit Internet)', WAN_NETWORK)
        client.networks.create(WAN_NETWORK, driver='bridge')


def pinned_egress_ip() -> 'str | None':
    """Deterministische LAN-IP fuer den Egress-Proxy: die LETZTE nutzbare
    Adresse des Subnetzes, das Docker fuer das LAN gewaehlt hat (z.B.
    10.89.7.0/24 -> 10.89.7.254). WARUM eine feste IP, wo doch bewusst kein
    festes Subnetz mehr konfiguriert wird (s. ensure_networks())? Der Gast-
    Container ist DAUERHAFT, und seine Proxy-/DNS-Adresse wird beim Anlegen
    EINGEBRANNT (env + dns=[...] lassen sich an einem existierenden Container
    nicht mehr aendern). Bekommt der Egress-Proxy spaeter eine andere
    dynamische IP — live passiert, als displaygate als dritter Container ins
    LAN kam und der Proxy neu entstand —, zeigt der Gast fortan ins Leere:
    "Could not connect to 10.89.7.3:8118 ... Connection refused" bei apt UND
    LibreWolf. Die letzte Host-Adresse pinnen loest das, OHNE das Kollisions-
    problem von frueher zurueckzuholen: das Subnetz waehlt weiterhin Docker,
    nur die Position DARIN ist fest — und Docker vergibt dynamische IPs vom
    unteren Ende, das obere Ende ist praktisch immer frei."""
    try:
        lan = client.networks.get(LAN_NETWORK)
    except docker.errors.NotFound:
        return None
    for cfg in (lan.attrs.get('IPAM') or {}).get('Config') or []:
        try:
            net = ipaddress.ip_network(cfg.get('Subnet') or '', strict=False)
        except ValueError:
            continue
        if net.version != 4 or net.num_addresses < 8:
            continue
        ip = net.broadcast_address - 1
        # Gateway sitzt praktisch immer am unteren Ende (.1) — falls Docker
        # ihn doch mal ans obere legt, eine Adresse weiter runterruecken.
        if str(ip) == (cfg.get('Gateway') or '').split('/')[0]:
            ip = ip - 1
        return str(ip)
    log.warning('Subnetz von %s nicht bestimmbar — Egress-IP bleibt dynamisch (Drift moeglich)',
                LAN_NETWORK)
    return None


def _connect_egress_lan(c, pinned: 'str | None') -> None:
    """Haengt den Egress-Proxy ans interne LAN — mit der gepinnten IP, wenn
    bestimmbar. Ist die Adresse wider Erwarten belegt (Docker meldet das als
    APIError), lieber dynamisch verbinden als gar nicht: fail-closed bleibt
    fail-closed, nur die Drift-Heilung fehlt dann eben."""
    try:
        client.api.connect_container_to_network(c.id, LAN_NETWORK, ipv4_address=pinned)
    except APIError as e:
        if pinned is None:
            raise
        log.warning('feste Egress-IP %s nicht vergebbar (%s) — verbinde dynamisch', pinned, e)
        client.api.connect_container_to_network(c.id, LAN_NETWORK)


def _egress_listening(c) -> bool:
    """True, wenn IM Egress-Container tatsaechlich etwas auf dem Proxy-Port
    lauscht. Ein 'running' Container heisst naemlich nur: supervisord lebt —
    ob privoxy selbst laeuft oder in FATAL haengt, sieht man dem Status NICHT
    an. busybox-netstat ist im alpine-Image immer da, kein Extra-Paket."""
    try:
        res = c.exec_run(['sh', '-c', f'netstat -tln 2>/dev/null | grep -q ":{PROXY_PORT} "'])
        return res.exit_code == 0
    except (APIError, DockerException):
        return False


def _check_egress_listening(c) -> None:
    """Wartet kurz auf den Proxy-Port; haengt privoxy (FATAL o.ae.), einmal
    den ganzen Container durchstarten. Bewusst KEIN RuntimeError, wenn es
    danach immer noch klemmt: die Text-Shell soll benutzbar bleiben, der
    Ausgang ist ohnehin fail-closed — aber das Log sagt dann klar, wo man
    nachsehen muss."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if _egress_listening(c):
            return
        time.sleep(0.5)
    log.warning('Egress-Proxy %s laeuft, aber :%d lauscht nicht — starte ihn einmal neu',
                EGRESS_NAME, PROXY_PORT)
    try:
        c.restart(timeout=5)
    except (APIError, DockerException):
        log.exception('Egress-Neustart fehlgeschlagen')
        return
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if _egress_listening(c):
            return
        time.sleep(0.5)
    log.error('Egress-Proxy lauscht auch nach Neustart nicht auf :%d — '
              '`docker logs %s` ansehen (Gast bleibt fail-closed ohne Internet).',
              PROXY_PORT, EGRESS_NAME)


def lies_weg(c) -> 'str | None':
    """Tor oder direkt, wie es im Egress-Container steht. get_archive geht auch, wenn er gerade steht. Fehlt die Datei:
    Tor (die Vorgabe der Weiche). None: liess sich nicht lesen."""
    try:
        stuecke, _ = c.get_archive(WEG_DATEI)
        with tarfile.open(fileobj=io.BytesIO(b''.join(stuecke))) as t:
            f = t.extractfile(t.getmembers()[0])
            return 'direkt' if f and f.read().strip() == b'direkt' else 'tor'
    except docker.errors.NotFound:
        return 'tor'
    except (APIError, DockerException, tarfile.TarError, IndexError, OSError):
        log.exception('Weg ins Internet nicht lesbar')
        return None


def schreibe_weg(c, weg: str) -> None:
    """Stellt die Weiche im Egress um (auch, wenn er gerade steht). Sie merkt es binnen einer Sekunde und schliesst alle
    Verbindungen, die noch ueber den anderen Weg laufen."""
    inhalt = (weg + '\n').encode()
    puffer = io.BytesIO()
    with tarfile.open(fileobj=puffer, mode='w') as t:
        info = tarfile.TarInfo(os.path.basename(WEG_DATEI))
        info.size, info.mode, info.mtime = len(inhalt), 0o644, int(time.time())
        t.addfile(info, io.BytesIO(inhalt))
    try:
        ok = c.put_archive(os.path.dirname(WEG_DATEI), puffer.getvalue())
    except docker.errors.NotFound:
        ok = False
    if not ok:
        raise RuntimeError('Der Ausgang der VM kennt die Wahl Tor/direkt noch nicht. Auf dem Server einmal restart.sh --pull.')


def _weg_anwenden(c) -> None:
    """Der Egress soll den gewaehlten Weg haben, auch ein frisch angelegter. Weiss shellgate noch keinen (gerade
    gestartet), uebernimmt es den, der im Egress steht."""
    global _weg
    if _weg is None:
        _weg = lies_weg(c)
    elif lies_weg(c) != _weg:
        try:
            schreibe_weg(c, _weg)
        except (RuntimeError, APIError, DockerException) as e:
            log.warning('Weg %s nicht gesetzt: %s', _weg, e)


def _merke_weg(c) -> None:
    """Gleich wird dieser Egress weggeworfen: seinen Weg merken, damit der neue ihn bekommt."""
    global _weg
    if _weg is None:
        _weg = lies_weg(c)


def waehle_weg(tor: bool) -> None:
    global _weg
    with _guest_lock:
        neu = 'tor' if tor else 'direkt'
        schreibe_weg(client.containers.get(EGRESS_NAME), neu)
        _weg = neu
        log.info('Die VM geht jetzt %s ins Internet', 'ueber Tor' if tor else 'direkt')


def ensure_egress() -> 'docker.models.containers.Container':
    """Stellt sicher, dass der EINE dauerhafte Egress-Proxy laeuft, an BEIDEN
    Netzen haengt, im LAN auf der GEPINNTEN IP sitzt (s. pinned_egress_ip)
    und auf :8118 wirklich lauscht. Er ist der einzige Weg des Gastes nach
    draussen: Tor + privoxy (HTTP/HTTPS anonymisiert) + dnscrypt-proxy (DNS
    via DoH). Faellt er aus, kommt der Gast schlicht nicht mehr raus
    (fail-closed) — es leakt nichts an ISP/Tracker. Kein docker.sock, keine
    Host-Mounts."""
    ensure_networks()
    try:
        egress_image = client.images.get(EGRESS_IMAGE)
    except docker.errors.ImageNotFound:
        raise RuntimeError(
            f'Egress-Image {EGRESS_IMAGE} fehlt. Auf der VPS bauen mit:  '
            f'docker build -t {EGRESS_IMAGE} _docker/shell-egress   '
            f'(restart.sh --vps macht das automatisch).')

    pinned = pinned_egress_ip()

    try:
        c = client.containers.get(EGRESS_NAME)
        c.reload()
        nets = set((c.attrs.get('NetworkSettings', {}).get('Networks') or {}).keys())
        # Image-ID-Vergleich wie beim Gast (spawn_guest_container): restart.sh
        # baut das Egress-Image zwar bei jedem Deploy neu, aber der Proxy-
        # Container haengt nicht am Compose-Stack und blieb bisher FUER IMMER
        # auf dem Stand seiner Erst-Erzeugung. Live gesehen: der privoxy-
        # FATAL-Fix im Image kam nie an — shellgate startete nur immer wieder
        # den kaputten alten Container durch (:8118 lauschte nie). Dank der
        # gepinnten LAN-IP ist die Neuanlage fuer den Gast unsichtbar: die
        # eingebrannte Proxy-Adresse gilt weiter, der Gast bleibt stehen.
        if c.attrs.get('Image') != egress_image.id:
            log.warning('Egress-Proxy %s laeuft mit altem Image (%s, aktuell %s) — neu anlegen',
                        EGRESS_NAME, (c.attrs.get('Image') or '?')[:19], egress_image.id[:19])
            _merke_weg(c)
            c.remove(force=True)
        elif LAN_NETWORK not in nets or WAN_NETWORK not in nets:
            log.warning('Egress-Proxy %s haengt nicht an beiden Netzen (%s) — neu anlegen',
                        EGRESS_NAME, sorted(nets))
            _merke_weg(c)
            c.remove(force=True)
        else:
            if c.status != 'running':
                log.info('Egress-Proxy %s laeuft nicht (%s) — starte neu', EGRESS_NAME, c.status)
                c.start()
                c.reload()
            # IP-Drift heilen: sitzt der Proxy nicht auf der gepinnten
            # Adresse (Altbestand von vor dem Pinning, oder das Netz wurde
            # zwischendurch neu angelegt), im laufenden Betrieb umhaengen —
            # privoxy/dnscrypt binden 0.0.0.0, denen ist das neue Interface
            # egal, kein Neustart noetig.
            current = ((c.attrs.get('NetworkSettings', {}).get('Networks') or {})
                       .get(LAN_NETWORK) or {}).get('IPAddress')
            if pinned and current != pinned:
                log.warning('Egress-Proxy sitzt im LAN auf %s statt der festen %s — haenge um',
                            current, pinned)
                client.api.disconnect_container_from_network(c.id, LAN_NETWORK)
                _connect_egress_lan(c, pinned)
            _check_egress_listening(c)
            _weg_anwenden(c)
            return c
    except docker.errors.NotFound:
        pass

    log.info('lege Egress-Proxy %s an (Tor + privoxy + dnscrypt, LAN-IP %s)',
             EGRESS_NAME, pinned or 'dynamisch')
    # Erst nur ans WAN (normale Bridge, Internet fuer Tor/DoH) — das LAN kommt
    # direkt danach mit der GEPINNTEN IP dazu (containers.run() kann selbst
    # keine feste Adresse setzen, connect_container_to_network() schon).
    c = client.containers.run(
        EGRESS_IMAGE,
        name=EGRESS_NAME,
        hostname='egress',
        detach=True,
        network=WAN_NETWORK,
        restart_policy={'Name': 'unless-stopped'},
        mem_limit='256m',
        pids_limit=256,
        nano_cpus=1_000_000_000,
    )
    _connect_egress_lan(c, pinned)
    _check_egress_listening(c)
    _weg_anwenden(c)
    return c


def egress_lan_ip(container) -> str:
    """Liest die von Docker VERGEBENE IP des Egress-Proxys im internen LAN
    aus. Wird fuer dns=[...] im Gast gebraucht — das MUSS eine echte IP
    sein, kein Name (Dockers eingebauter Name-DNS ist im Gast ja gerade
    NICHT konfiguriert, dns=[...] ersetzt ihn vollstaendig, s.u.)."""
    container.reload()
    net = (container.attrs.get('NetworkSettings', {}).get('Networks') or {}).get(LAN_NETWORK) or {}
    ip = net.get('IPAddress')
    if not ip:
        raise RuntimeError(f'Egress-Proxy {EGRESS_NAME} hat (noch) keine IP im Netz {LAN_NETWORK}.')
    return ip


def wake_guest() -> 'docker.models.containers.Container':
    with _guest_lock:
        if _netz_aus:                         # laeuft sie, bleibt auch das so (spawn... wuerde den Proxy wieder starten)
            c = client.containers.get(GUEST_CONTAINER_NAME)
            if c.status == 'running':
                return c
        return spawn_guest_container()


def netz(an: bool) -> None:
    global _netz_aus
    with _guest_lock:
        if an:
            ensure_egress()
        else:
            client.containers.get(EGRESS_NAME).stop(timeout=5)
        _netz_aus = not an


def sleep_guest(egal: bool = False) -> None:
    """Haelt Gast und Egress-Proxy an, damit sie auf dem Server weder RAM noch
    CPU belegen. Platte und installierte Programme bleiben, das naechste
    Einschalten startet beides wieder (wake_guest). egal: auch wenn sie noch
    jemand offen hat."""
    global _netz_aus
    with _guest_lock:
        if _offen and not egal:
            return
        _netz_aus = False
        for name in (GUEST_CONTAINER_NAME, EGRESS_NAME):
            try:
                c = client.containers.get(name)
            except docker.errors.NotFound:
                continue
            if c.status != 'running':
                continue
            log.info('halte %s an', name)
            c.stop(timeout=10)


async def waechter() -> None:
    """Niemand mehr da: nach SLEEP_AFTER anhalten. Und ist die VM von selbst ausgegangen, es den Seiten sagen."""
    while True:
        await asyncio.sleep(5)
        try:
            if _bereit:
                if not (await asyncio.to_thread(auskunft))['an'] and not _guest_lock.locked():
                    await aus_melden()
            elif not _offen and SLEEP_AFTER and time.monotonic() - _last_used >= SLEEP_AFTER:
                await asyncio.to_thread(sleep_guest)
        except (APIError, DockerException):
            log.exception('Nachsehen fehlgeschlagen')


def grenzen(container) -> tuple[int, int]:
    h = container.attrs.get('HostConfig') or {}
    return (h.get('Memory') or MEM << 20) >> 20, round((h.get('NanoCpus') or CPUS * 10**9) / 1e9)


def auskunft() -> dict:
    try:
        c = client.containers.get(GUEST_CONTAINER_NAME)
        (mem, cpus), an = grenzen(c), c.status == 'running'
    except docker.errors.NotFound:
        mem, cpus, an = MEM, CPUS, False
    return {'type': 'info', 'an': an, 'netz': not _netz_aus, 'tor': _weg != 'direkt', 'mem': mem, 'cpus': cpus,
            'maxmem': MAX_MEM, 'maxcpus': MAX_CPUS}


def stelle(mem: int, cpus: int) -> None:
    """Geht im laufenden Betrieb. docker-py kennt NanoCpus beim Aendern nicht, also direkt."""
    mem, cpus = max(512, min(MAX_MEM, mem)), max(1, min(MAX_CPUS, cpus))
    with _guest_lock:
        c = client.containers.get(GUEST_CONTAINER_NAME)
        api = client.api
        api._raise_for_status(api._post_json(api._url('/containers/{0}/update', c.id), data={
            'Memory': mem << 20, 'MemorySwap': mem << 20, 'NanoCpus': cpus * 10**9}))


def wirf_weg() -> None:
    with _guest_lock:
        for art, name in (client.containers, GUEST_CONTAINER_NAME), (client.containers, ALT), (client.volumes, HOME_VOLUME):
            try:
                art.get(name).remove(force=True)
            except docker.errors.NotFound:
                pass
        log.info('Gast und seine Dateien geloescht')


def hole_dateien(container) -> None:
    """Bis Dezember 2026 lagen die Dateien im Container selbst. Gibt es den noch (ALT), kommen sie in das Volume des
    neuen. Er verschwindet erst, wenn alles drueben ist: geht etwas schief, klappt es beim naechsten Einschalten."""
    try:
        alt = client.containers.get(ALT)
    except docker.errors.NotFound:
        return
    log.info('hole die Dateien aus der alten VM')
    daten, _ = alt.get_archive(HOME, chunk_size=1 << 20)
    if not client.api.put_archive(container.id, os.path.dirname(HOME), daten):
        raise RuntimeError('Die Dateien der alten VM liessen sich nicht uebernehmen. Sie sind noch da.')
    alt.remove(force=True)


def spawn_guest_container() -> 'docker.models.containers.Container':
    """Gibt den EINEN dauerhaften Gast-Container zurueck — legt ihn beim
    allerersten Aufruf an, startet ihn bei jedem weiteren Aufruf nur neu,
    falls er gerade nicht laeuft. Installierte Pakete/Dateien bleiben ueber
    Sitzungen UND ueber restart.sh-Redeploys hinweg erhalten (shellgate wird
    neu gestartet, der Container selbst bleibt unberuehrt stehen)."""
    mem, cpus = MEM, CPUS
    # Egress-Proxy + Netze muessen stehen, BEVOR der Gast startet — seine DNS
    # (dns=[egress_ip]) und sein http(s)_proxy zeigen auf den Proxy. Laueft
    # der Proxy schon, ist das ein billiger get(); sonst wird er hier erzeugt.
    egress_ip = egress_lan_ip(ensure_egress())

    # Bewusst VORHER pruefen, ob das Gast-Image lokal existiert: sonst
    # versucht containers.run() es von Docker Hub zu ziehen (das Repo
    # gibt es dort nicht -> kryptisches "pull access denied"). Klarer
    # Hinweis auf den echten Fehler: das Image wurde nicht gebaut.
    try:
        guest_image = client.images.get(GUEST_IMAGE)
    except docker.errors.ImageNotFound:
        raise RuntimeError(
            f'Gast-Image {GUEST_IMAGE} fehlt. Auf der VPS bauen mit:  '
            f'docker build -t {GUEST_IMAGE} -f _docker/shellvm/Dockerfile _docker   '
            f'(restart.sh --vps macht das automatisch).')

    # Alles ins Netz laeuft ueber den Egress-Proxy: HTTP/HTTPS per Proxy-Env,
    # DNS per dns=[egress_ip].
    proxy_url = f'http://{egress_ip}:{PROXY_PORT}'
    guest_env = {
        'http_proxy':  proxy_url, 'https_proxy': proxy_url,
        'HTTP_PROXY':  proxy_url, 'HTTPS_PROXY': proxy_url,
        'no_proxy':    'localhost,127.0.0.1,::1',
        'NO_PROXY':    'localhost,127.0.0.1,::1',
    }

    try:
        container = client.containers.get(GUEST_CONTAINER_NAME)
        container.reload()
        nets = set((container.attrs.get('NetworkSettings', {}).get('Networks') or {}).keys())
        # "Aktuell" heisst: aus GENAU dem Image gebaut, das gerade als
        # glappa-shellvm:latest vorliegt, UND nur am internen Netz. Frueher
        # stand hier ein manuell hochgezaehlter Env-Marker (GLAPPA_EGRESS=
        # 1/2/3) — der hat live GELOGEN: er haengt am Container (wird beim
        # Anlegen gesetzt), nicht am Image-Inhalt. Schlug der shellvm-Build
        # fehl, waehrend der Gast trotzdem neu entstand, trug der Container
        # den neuesten Marker, aber den ALTEN Image-Stand ("firefox: command
        # not found") — und galt fortan fuer immer als aktuell. Der Image-ID-
        # Vergleich kann nicht luegen: identische Dockerfile/Kontext-Inputs
        # ergeben dank Build-Cache dieselbe ID (der Gast ueberlebt normale
        # Redeploys weiterhin), ein tatsaechlich geaendertes — oder erst
        # jetzt erfolgreich gebautes — Image ergibt eine neue ID, und der
        # Gast wird GENAU EINMAL daraus neu angelegt. (Kalter Build-Cache
        # zaehlt dabei als Aenderung: seltener, verschmerzbarer Neuaufbau
        # statt stillem Veralten.)
        #
        # ZUSAETZLICH muss die beim ANLEGEN eingebrannte Proxy-/DNS-Adresse
        # noch auf den Egress-Proxy zeigen (env und dns=[...] sind an einem
        # existierenden Container unveraenderbar). Genau das war 2026-07 live
        # kaputt: der Egress bekam nach einem Netz-Umbau eine neue IP, der
        # Gast zeigte mit http_proxy=...10.89.7.3:8118 ins Leere — apt und
        # LibreWolf liefen in "Connection refused", der Gast galt aber als
        # aktuell. Dank gepinnter Egress-IP (pinned_egress_ip) triggert
        # dieser Check kuenftig hoechstens einmal, nicht bei jedem Reboot.
        env_list = (container.attrs.get('Config') or {}).get('Env') or []
        egress_ok = (f'http_proxy={proxy_url}' in env_list
                     and ((container.attrs.get('HostConfig') or {}).get('Dns') or []) == [egress_ip])
        erreichbar = nets == {LAN_NETWORK} and egress_ok
        if erreichbar and container.status == 'running':
            return container              # gibt es ein neues Image, kommt es beim naechsten Einschalten dran, nicht mitten in der Arbeit
        rechte = sorted(x.upper().removeprefix('CAP_') for x in (container.attrs.get('HostConfig') or {}).get('CapDrop') or [])
        locked = container.attrs.get('Image') == guest_image.id and erreichbar and rechte == sorted(GAST_CAP_DROP)
        if not locked:
            # Installierte Pakete in der alten Kiste gehen beim Neuaufbau
            # verloren — bewusster Preis dafuer, dass Image-Aenderungen
            # wirklich ankommen. Die Dateien in /home ziehen mit um.
            log.warning('Gast-Container %s passt nicht zum aktuellen Stand '
                        '(Image %s, erwartet %s; Netze=%s; Egress-Adresse aktuell=%s; ohne Rechte %s) '
                        '— wird EINMALIG neu angelegt.',
                        GUEST_CONTAINER_NAME,
                        (container.attrs.get('Image') or '?')[:19],
                        guest_image.id[:19], sorted(nets), egress_ok, rechte)
            mem, cpus = grenzen(container)
            container.stop(timeout=10)
            if any(m.get('Name') == HOME_VOLUME for m in container.attrs.get('Mounts') or []):
                container.remove(force=True)
            else:                             # von vor dem Volume: hole_dateien() zieht sie um
                container.rename(ALT)
        else:
            log.info('starte %s', GUEST_CONTAINER_NAME)
            hole_dateien(container)           # falls es beim letzten Mal nicht bis zum Ende kam
            container.start()
            return container
    except docker.errors.NotFound:
        pass

    log.info('lege dauerhaften Gast-Container %s an — nur internes Netz %s, '
             'Ausgang ausschliesslich ueber Egress-Proxy %s',
             GUEST_CONTAINER_NAME, LAN_NETWORK, egress_ip)
    container = client.containers.create(
        GUEST_IMAGE,
        name=GUEST_CONTAINER_NAME,
        hostname='VIRT',
        # Das Image-eigene CMD (supervisord) haelt Xvnc und dwm am Leben.
        # Ein leeres Volume fuellt Docker beim ersten Mal mit dem, was im Image dort liegt
        volumes={HOME_VOLUME: {'bind': HOME, 'mode': 'rw'}},
        # NUR internes Netz (internal=True -> kein Internet-Gateway) + DNS auf
        # den Egress-Proxy + http(s)_proxy-Env. Damit kann der Gast NICHTS
        # direkt ins Netz schicken, nur ueber den Proxy (Tor/DoH).
        network=LAN_NETWORK,
        dns=[egress_ip],
        environment=guest_env,
        # Normale Docker-Standard-Capabilities (bewusst KEIN cap_drop=ALL
        # mehr): sudo braucht SETUID/SETGID/AUDIT_WRITE, apt/dpkg brauchen
        # DAC_OVERRIDE/FOWNER/CHOWN/SYS_CHROOT. Bleibt trotzdem OHNE
        # SYS_ADMIN/NET_ADMIN/SYS_PTRACE/--privileged und ohne jeden Host-
        # Mount — root IM Gast ist weiterhin kein Root auf dem Host. Die
        # Netz-Sperre kommt aus der Topologie (internes Netz), NICHT aus
        # Capabilities: der Gast braucht so gerade KEIN NET_ADMIN.
        # Zwei Standardrechte weniger (GAST_CAP_DROP): NET_RAW und MKNOD.
        cap_drop=list(GAST_CAP_DROP),
        pids_limit=1024,          # zaehlt Threads mit, LibreWolf allein braucht ein paar hundert
        shm_size='256m',          # ueber /dev/shm reden die Prozesse von LibreWolf, mit 64 MB stuerzen Tabs ab
        mem_limit=mem << 20,
        memswap_limit=mem << 20,
        nano_cpus=cpus * 10**9,
    )
    hole_dateien(container)
    container.start()
    return container


async def sende(ws, obj: dict) -> None:
    try:
        await ws.send(json.dumps(obj))
    except websockets.ConnectionClosed:
        pass


async def aus_melden() -> None:
    for ws in list(_bereit):
        _bereit.discard(ws)
        _offen.discard(ws)
        await sende(ws, {'type': 'aus'})


async def handle(ws) -> None:
    global _last_used
    if not zugang.darf(ws.request.headers):
        return await ws.close(4401, 'anmelden')
    try:
        async for raw in ws:
            try:
                msg = json.loads(raw)
                was = msg.get('type')
                if was == 'an':
                    _offen.add(ws)            # schon jetzt: sonst legt der Waechter sie gleich wieder schlafen
                    # Beim ersten Mal nach einem Update ziehen die Dateien um, das darf dauern
                    await asyncio.to_thread(wake_guest)
                    _bereit.add(ws)
                    await sende(ws, {**await asyncio.to_thread(auskunft), 'type': 'bereit'})
                elif was == 'aus':
                    await asyncio.to_thread(sleep_guest, True)
                    await aus_melden()
                    await sende(ws, await asyncio.to_thread(auskunft))
                elif was == 'neu':
                    await asyncio.to_thread(wirf_weg)
                    await aus_melden()
                    await sende(ws, await asyncio.to_thread(auskunft))
                elif was == 'stelle':
                    await asyncio.to_thread(stelle, int(msg['mem']), int(msg['cpus']))
                    await sende(ws, await asyncio.to_thread(auskunft))
                elif was == 'netz':
                    await asyncio.to_thread(netz, msg.get('an') is True)
                    await sende(ws, await asyncio.to_thread(auskunft))
                elif was == 'weg':                # alles ausser False heisst Tor: im Zweifel der sichere Weg
                    await asyncio.to_thread(waehle_weg, msg.get('tor') is not False)
                    await sende(ws, await asyncio.to_thread(auskunft))
                elif was == 'info':
                    await sende(ws, await asyncio.to_thread(auskunft))
                else:
                    raise ValueError(was)
            except (ValueError, KeyError, TypeError, AttributeError):
                await sende(ws, {'type': 'fehler', 'msg': 'Das habe ich nicht verstanden.'})
            except docker.errors.NotFound:
                await sende(ws, {'type': 'fehler', 'msg': 'Die VM gibt es noch nicht. Schalte sie einmal ein.'})
            except RuntimeError as e:         # z.B. Image fehlt: konkret genug, um das Deploy-Problem zu erkennen
                log.error('Start fehlgeschlagen: %s', e)
                _offen.discard(ws)
                await sende(ws, {'type': 'fehler', 'msg': str(e)})
            except (APIError, DockerException) as e:
                log.exception('Docker')
                _offen.discard(ws)
                await sende(ws, {'type': 'fehler', 'msg': f'Auf dem Server ging etwas schief ({e.__class__.__name__}).'})
    except websockets.ConnectionClosed:
        pass
    finally:
        _offen.discard(ws)
        _bereit.discard(ws)
        _last_used = time.monotonic()


async def main() -> None:
    ensure_networks()
    # Egress-Proxy schon beim Start hochziehen (nicht erst bei der ersten
    # Sitzung). Fehlt das Image noch, NICHT den Server abschiessen — die
    # Sitzung meldet den Fehler dann klar ueber ensure_egress()/RuntimeError.
    try:
        ensure_egress()
    except RuntimeError as e:
        log.warning('%s', e)
    except (APIError, DockerException):
        log.exception('Egress-Proxy-Start beim Boot fehlgeschlagen — wird bei der ersten Sitzung erneut versucht')
    # Bindet innerhalb des Containers auf allen Interfaces (0.0.0.0) - der
    # eigentliche Zugriffsschutz nach aussen kommt vom docker-compose
    # Port-Mapping (127.0.0.1:PORT:PORT, siehe docker-compose.vps.yml)
    # und danach von Apache/Passwort, nicht vom Bind hier.
    log.info('shellgate lauscht intern auf 0.0.0.0:%d', LISTEN_PORT)
    async with websockets.serve(handle, '0.0.0.0', LISTEN_PORT, max_size=10_000):
        await waechter()


if __name__ == '__main__':
    asyncio.run(main())
