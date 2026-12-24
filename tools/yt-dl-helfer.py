"""YT.DL ueber die eigene Leitung: der Helfer auf dem PC des Besuchers.

YouTube blockt oft den Server, aber nicht die Besucher. Eine Webseite darf die
Videodaten von YouTube nicht lesen, dieses Programm schon. Es ist dieselbe App
wie auf dem Server (home/app.py), nur laeuft sie hier und hoert nur auf diese
eine Webseite. Die Seite schickt den Link her, YouTube sieht die Leitung des
Besuchers, und der Browser holt die fertige Datei von 127.0.0.1 ab.

Eingerichtet wird es einmal mit tools/yt-dl-einrichten.cmd (bekommt man auf der
Seite). Alles liegt in %LOCALAPPDATA%\\GlappaDownloader, ohne Admin:
  python      Python von nuget.org          pakete  Flask, Requests, ffmpeg, Deno
  yt-dlp-...  yt-dlp, haelt sich aktuell    app     home/app.py aus dem Repo
  dateien     fertige Downloads, bis zu 3 Stunden, dann leer      log.txt

  helfer.py --einrichten   holt, was fehlt, meldet Autostart und Link an, startet
  helfer.py                startet den Dienst ohne Fenster (Autostart, glappa-dl://)
  helfer.py --dienst       der Dienst selbst
  helfer.py --entfernen    nimmt alles wieder heraus (geht auch auf der Seite)

Wer darf: nur Seiten aus ERLAUBT, nur YouTube-Links, nur von diesem PC. Kein
Konto, keine Cookies aus dem Browser."""
import importlib.metadata
import json
import msvcrt
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import winreg

HIER    = os.path.dirname(os.path.abspath(__file__))
PAKETE  = os.path.join(HIER, 'pakete')
BIN     = os.path.join(PAKETE, 'bin')
APP     = os.path.join(HIER, 'app', 'home')
DATEIEN = os.path.join(HIER, 'dateien')
PYTHON  = os.path.join(os.path.dirname(sys.executable), 'python.exe')
PYTHONW = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
PORT    = int(os.environ.get('GLAPPA_DL_PORT') or 8095)
QUELLE  = os.environ.get('GLAPPA_QUELLE') or 'https://raw.githubusercontent.com/glappa/glappa-site/main'
SEITE   = 'https://home.glappa.de:8080'
ERLAUBT = {SEITE} | set(filter(None, os.environ.get('GLAPPA_ERLAUBT', '').split(',')))   # zum Testen
NAME    = 'GlappaDownloader'
LINK    = 'glappa-dl'                   # glappa-dl://start: so weckt die Seite den Dienst, falls er nicht laeuft
RUN     = r'Software\Microsoft\Windows\CurrentVersion\Run'
FEST    = ('flask==3.1.3', 'requests==2.34.2', 'imageio-ffmpeg==0.8.2', 'deno==2.9.10')
YOUTUBE = re.compile(r'https?://([\w-]+\.)?(youtube\.com|youtu\.be)/', re.I)
TAG     = 24 * 3600


# ── Holen und aktuell halten ──────────────────────────────────────
def pip(ziel: str, *was: str) -> None:
    subprocess.run([PYTHON, '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check',
                    '--no-cache-dir', '--no-warn-script-location', '--only-binary', ':all:',
                    '--target', ziel, *was], check=True)


def pakete_holen() -> None:
    """Was sich nicht aendert: einmal, die geprueften Fassungen."""
    fertig = os.path.join(PAKETE, 'fertig.txt')
    try:
        if open(fertig, encoding='utf-8').read().split() == list(FEST):
            return
    except OSError:
        pass
    shutil.rmtree(PAKETE, ignore_errors=True)
    pip(PAKETE, *FEST)
    ordner = os.path.join(PAKETE, 'imageio_ffmpeg', 'binaries')
    exe = next(f for f in os.listdir(ordner) if f.startswith('ffmpeg') and f.endswith('.exe'))
    os.makedirs(BIN, exist_ok=True)
    os.replace(os.path.join(ordner, exe), os.path.join(BIN, 'ffmpeg.exe'))
    with open(fertig, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(FEST))


def ytdlp_ordner() -> list:
    """Alle fertigen yt-dlp-Ordner, der neueste zuerst."""
    da = [o for o in os.listdir(HIER) if re.fullmatch(r'yt-dlp-[\d.]+', o)]
    return sorted(da, key=lambda o: [int(z) for z in re.findall(r'\d+', o)], reverse=True)


def ytdlp_holen() -> None:
    """Jede Fassung bekommt ihren eigenen Ordner und ist erst da, wenn sie ganz
    da ist. Bricht das Holen ab, laeuft die alte einfach weiter."""
    with urllib.request.urlopen('https://pypi.org/pypi/yt-dlp/json', timeout=15) as r:
        neu = json.load(r)['info']['version']
    ordner = os.path.join(HIER, 'yt-dlp-' + neu)
    if not os.path.isdir(ordner):
        halb = os.path.join(HIER, 'halb')
        shutil.rmtree(halb, ignore_errors=True)
        pip(halb, '--no-deps', 'yt-dlp==' + neu)
        # yt-dlp schreibt genau vor, welche Fassung seines Zusatzpakets passt.
        dist = next(iter(importlib.metadata.distributions(name='yt-dlp', path=[halb])))
        ejs  = next(r.split(';')[0].strip() for r in dist.requires if r.startswith('yt-dlp-ejs'))
        pip(halb, '--no-deps', ejs)
        os.rename(halb, ordner)
    for alt in ytdlp_ordner():
        if alt != os.path.basename(ordner):
            shutil.rmtree(os.path.join(HIER, alt), ignore_errors=True)


def app_holen() -> None:
    """Die App und dieses Programm aus dem Repo. Nur ganze, gueltige Dateien."""
    os.makedirs(APP, exist_ok=True)
    for von, nach in (('home/app.py', os.path.join(APP, 'app.py')),
                      ('home/pinterest.py', os.path.join(APP, 'pinterest.py')),
                      ('tools/yt-dl-helfer.py', os.path.abspath(__file__))):
        with urllib.request.urlopen(f'{QUELLE}/{von}', timeout=20) as r:
            inhalt = r.read()
        compile(inhalt, von, 'exec')
        with open(nach + '.neu', 'wb') as fh:
            fh.write(inhalt)
        os.replace(nach + '.neu', nach)


def aktualisieren() -> bool:
    ok = True
    for teil in (app_holen, ytdlp_holen):
        try:
            teil()
        except Exception as e:
            ok = False
            print(f'[helfer] {teil.__name__}: {e}', flush=True)
    return ok


# ── Anmelden, starten, entfernen ──────────────────────────────────
def frage(pfad: str, methode: str = 'GET'):
    """Antwort des laufenden Dienstes oder None."""
    try:
        r = urllib.request.Request(f'http://127.0.0.1:{PORT}{pfad}', method=methode,
                                   headers={'Origin': SEITE})
        with urllib.request.urlopen(r, timeout=3) as a:
            return json.load(a)
    except Exception:
        return None


def belegt() -> bool:
    """Lauscht auf dem Port schon jemand? Windows liesse sonst zwei zugleich zu."""
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(('127.0.0.1', PORT)) == 0


def warte_bis(bedingung, sekunden: float) -> bool:
    bis = time.time() + sekunden
    while not bedingung():
        if time.time() > bis:
            return False
        time.sleep(0.3)
    return True


def allein() -> bool:
    """Nur ein Dienst zur selben Zeit. Die Sperre haelt, bis er endet, egal wie.
    Startet er sich gerade neu, wartet der neue hier auf das Ende des alten."""
    global SPERRE
    SPERRE = open(os.path.join(HIER, 'dienst.sperre'), 'w')

    def frei() -> bool:
        try:
            msvcrt.locking(SPERRE.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    return warte_bis(frei, 10)


def anmelden() -> None:
    start = f'"{PYTHONW}" "{os.path.abspath(__file__)}"'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
        winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, start)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf'Software\Classes\{LINK}') as k:
        winreg.SetValueEx(k, '', 0, winreg.REG_SZ, 'URL:YT.DL')
        winreg.SetValueEx(k, 'URL Protocol', 0, winreg.REG_SZ, '')
    # Ohne "%1": Was im Link steht, geht das Programm nichts an.
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf'Software\Classes\{LINK}\shell\open\command') as k:
        winreg.SetValueEx(k, '', 0, winreg.REG_SZ, start)


def abmelden() -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, NAME)
    except OSError:
        pass
    for pfad in (r'\shell\open\command', r'\shell\open', r'\shell', ''):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf'Software\Classes\{LINK}{pfad}')
        except OSError:
            pass


def starten() -> None:
    """Der Dienst bekommt eine Konsole, die niemand sieht (CREATE_NO_WINDOW).
    ffmpeg und Deno erben sie, darum blitzt auch bei ihnen kein Fenster auf."""
    with open(os.path.join(HIER, 'log.txt'), 'a', encoding='utf-8') as log:
        subprocess.Popen([PYTHON, os.path.abspath(__file__), '--dienst'], cwd=HIER, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)


def ordner_loeschen() -> None:
    """Loescht den eigenen Ordner, sobald dieses Programm zu Ende ist."""
    if os.path.basename(HIER) == NAME:
        subprocess.Popen(f'cmd /c ping -n 4 127.0.0.1 >nul & rmdir /s /q "{HIER}"',
                         cwd=os.path.dirname(HIER), creationflags=subprocess.CREATE_NO_WINDOW,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def einrichten() -> None:
    frage('/beenden', 'POST')           # ein aelterer Dienst macht Platz
    if not warte_bis(lambda: not belegt(), 10):
        raise SystemExit(f'Port {PORT} ist von einem anderen Programm belegt.')
    print('[2/3] ffmpeg und Deno, etwa 85 MB ...', flush=True)
    pakete_holen()
    print('[3/3] yt-dlp, etwa 3 MB ...', flush=True)
    app_holen()
    ytdlp_holen()
    anmelden()
    starten()
    if not warte_bis(lambda: frage('/healthz'), 40):
        raise SystemExit('Der Dienst antwortet nicht. Der Grund steht in log.txt.')
    print('\nFertig. Geh zurueck auf die Webseite, dort geht es von selbst weiter.')


# ── Der Dienst ────────────────────────────────────────────────────
def dienst() -> None:
    if not allein():
        return                          # laeuft schon
    if belegt():
        print(f'[helfer] Port {PORT} ist von einem anderen Programm belegt.', flush=True)
        return
    log = os.path.join(HIER, 'log.txt')
    if os.path.getsize(log) > 1_000_000:
        sys.stdout.truncate(0)
    gut = aktualisieren()
    os.makedirs(DATEIEN, exist_ok=True)
    for f in os.listdir(DATEIEN):       # Reste vom letzten Mal
        try:
            os.remove(os.path.join(DATEIEN, f))
        except OSError:
            pass
    os.environ.update(PATH=BIN + os.pathsep + os.environ['PATH'], DOWNLOAD_DIR=DATEIEN,
                      YT_COOKIE_BROWSER='none', GLAPPA_BASE_URL='https://home.glappa.de')
    os.environ.pop('YT_COOKIE_FILE', None)
    sys.path[:0] = [APP, os.path.join(HIER, ytdlp_ordner()[0]), PAKETE]
    import app                          # home/app.py
    from flask import jsonify, request
    seite = app.Downloader
    zuletzt = time.time()

    def sauber_enden(neu: bool) -> None:
        time.sleep(0.5)                 # die Antwort noch hinauslassen
        if neu:
            starten()
        os._exit(0)

    @seite.before_request
    def waechter():
        nonlocal zuletzt
        zuletzt = time.time()
        # Host: ein fremder Name, der auf 127.0.0.1 zeigt, kommt nicht herein.
        if request.host != f'127.0.0.1:{PORT}':
            return 'Nein.', 403
        # Die fertige Datei holt der Browser ohne Origin. Ihre Kennung ist
        # zufaellig und steht nur auf der Seite, die sie bestellt hat.
        if request.method == 'GET' and request.path.startswith('/file/'):
            return None
        if request.headers.get('Origin') not in ERLAUBT:
            return 'Nein.', 403
        if request.method == 'OPTIONS':
            return '', 204
        if request.path in ('/info', '/start'):
            if not YOUTUBE.match(str((request.get_json(force=True, silent=True) or {}).get('url'))):
                return jsonify({'error': 'Hier gehen nur YouTube-Links.'}), 400
        elif not re.match(r'/(healthz|beenden|entfernen|progress/|cancel/)', request.path):
            return 'Nein.', 403
        return None

    @seite.after_request
    def erlaubnis(antwort):
        origin = request.headers.get('Origin')
        if origin in ERLAUBT:
            antwort.headers.update({'Access-Control-Allow-Origin': origin, 'Vary': 'Origin',
                                    'Access-Control-Allow-Methods': 'GET, POST',
                                    'Access-Control-Allow-Headers': 'content-type',
                                    'Access-Control-Allow-Private-Network': 'true'})
        return antwort

    @seite.route('/beenden', methods=['POST'])
    def beenden():
        threading.Thread(target=sauber_enden, args=(False,)).start()
        return jsonify({'ok': True})

    @seite.route('/entfernen', methods=['POST'])
    def entfernen():
        abmelden()
        ordner_loeschen()
        threading.Thread(target=sauber_enden, args=(False,)).start()
        return jsonify({'ok': True})

    def taeglich_neu():
        """Einmal am Tag neu starten, dabei holt er sich die neuen Fassungen.
        War beim Start noch kein Internet da, schon nach zehn Minuten."""
        faellig = time.time() + (TAG if gut else 600)
        while True:
            time.sleep(60)
            with app.JOBS_LOCK:
                laeuft = any(not j.get('filename') and time.time() - j['born'] < 3600
                             for j in app.JOBS.values())
            if time.time() > faellig and time.time() - zuletzt > 1800 and not laeuft:
                sauber_enden(True)

    threading.Thread(target=taeglich_neu, daemon=True).start()
    print(f'[helfer] {time.strftime("%Y-%m-%d %H:%M")} laeuft auf Port {PORT}, '
          f'{ytdlp_ordner()[0]}', flush=True)
    seite.run(host='127.0.0.1', port=PORT, threaded=True, debug=False)


if __name__ == '__main__':
    if '--einrichten' in sys.argv:
        einrichten()
    elif '--entfernen' in sys.argv:
        frage('/beenden', 'POST')
        abmelden()
        ordner_loeschen()
        print('Entfernt.')
    elif '--dienst' in sys.argv:
        dienst()
    else:
        starten()
