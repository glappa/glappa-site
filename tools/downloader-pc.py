"""YT.DL auf dem eigenen PC: dieselbe Seite wie home.glappa.de:8080, aber hier
laedt der PC direkt bei YouTube. Hilft, wenn YouTube den Server gerade blockt.

Start ueber tools/downloader-pc.bat (Doppelklick). Fenster zu = Downloader aus.
Nur dieser Rechner kommt dran (127.0.0.1). Kein Konto, keine Browser-Cookies.
Angelegt wird alles im Ordner der .bat: app (die Seite), pakete (yt-dlp),
dateien (Zwischenlager, leert sich nach 15 Minuten), log.txt."""
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

APP     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDNER  = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(APP)
PAKETE  = os.path.join(ORDNER, 'pakete')
STAND   = os.path.join(PAKETE, 'stand.txt')
PORT    = int(os.environ.get('DOWNLOADER_PORT') or 8095)
URL     = f'http://127.0.0.1:{PORT}/'


def ende(text: str):
    print('\n' + text)
    sys.exit(1)


def laeuft() -> bool:
    try:
        with urllib.request.urlopen(URL + 'healthz', timeout=2) as r:
            return 'uptime' in json.load(r)
    except Exception:
        return False


def pip(*was: str) -> bool:
    return subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '--upgrade',
                           '--disable-pip-version-check', '--only-binary', ':all:',
                           '--target', PAKETE, *was]).returncode == 0


def fassung(name: str) -> str:
    for d in importlib.metadata.distributions(name=name, path=[PAKETE]):
        return d.version
    return ''


def pakete_holen() -> None:
    """yt-dlp hoechstens einmal am Tag erneuern, den Rest nur, wenn er fehlt."""
    os.makedirs(PAKETE, exist_ok=True)
    heute = time.strftime('%Y-%m-%d')
    try:
        alt = open(STAND, encoding='utf-8').read().strip()
    except OSError:
        alt = ''
    if alt != heute or not fassung('yt-dlp'):
        print('Hole die aktuelle Fassung von yt-dlp (pypi.org, etwa 3 MB) ...')
        ok = pip('--no-deps', 'yt-dlp')
        if not fassung('yt-dlp'):
            ende('yt-dlp liess sich nicht laden. Ist das Internet an?')
        # yt-dlp schreibt genau vor, welche Fassung seines Zusatzpakets passt.
        dist = next(iter(importlib.metadata.distributions(name='yt-dlp', path=[PAKETE])))
        ejs = next((r.split(';')[0].strip() for r in dist.requires or []
                    if r.startswith('yt-dlp-ejs')), 'yt-dlp-ejs')
        if ejs.partition('==')[2] != fassung('yt-dlp-ejs'):
            ok = pip('--no-deps', ejs) and ok
        if ok:
            with open(STAND, 'w', encoding='utf-8') as fh:
                fh.write(heute)
    sys.path.insert(0, PAKETE)
    for modul in ('flask', 'requests'):
        try:
            __import__(modul)
        except ImportError:
            print(f'Hole {modul} (pypi.org, etwa 1 MB) ...')
            pip(modul)


def bilder_holen() -> None:
    """Aus dem grossen Repo nur die Dateien auschecken, die die Seite wirklich
    benutzt. Die Liste steht in app.py selbst, veraltet also nie."""
    if not os.path.isdir(os.path.join(APP, '.git')):
        return
    with open(os.path.join(APP, 'home', 'app.py'), encoding='utf-8') as fh:
        code = fh.read().replace('%20', ' ')
    bilder = set(re.findall(r'/(?:img|coursor)/[\w ./-]+\.(?:gif|png|jpg|ico|cur|woff)', code))
    subprocess.run(['git', '-C', APP, 'sparse-checkout', 'set', '--no-cone', '/home/app.py',
                    '/home/pinterest.py', '/tools/downloader-pc.py', '/favicon.ico', *sorted(bilder)],
                   check=False)


def node_neu_genug() -> bool:
    try:
        v = subprocess.run(['node', '--version'], capture_output=True, text=True, timeout=10).stdout
        return int(v.strip().lstrip('v').split('.')[0]) >= 22
    except Exception:
        return False


def main() -> None:
    if laeuft():
        print('Laeuft schon, ich oeffne nur die Seite.')
        webbrowser.open(URL)
        return
    if not shutil.which('ffmpeg'):
        ende('Es fehlt ffmpeg (macht aus Bild und Ton eine Datei). Einmal in PowerShell:\n'
             '  winget install Gyan.FFmpeg\nDanach dieses Programm neu starten.')
    bilder_holen()
    pakete_holen()
    env = {**os.environ,
           'PYTHONPATH': PAKETE, 'PYTHONUNBUFFERED': '1', 'PYTHONUTF8': '1',
           'DOWNLOADER_HOST': '127.0.0.1', 'DOWNLOADER_PORT': str(PORT),
           'DOWNLOAD_DIR': os.path.join(ORDNER, 'dateien'),
           'GLAPPA_BASE_URL': 'https://home.glappa.de',
           'YT_COOKIE_BROWSER': 'none'}
    if not shutil.which('deno') and not node_neu_genug():
        deno = os.path.join(PAKETE, 'bin')
        if not os.path.exists(os.path.join(deno, 'deno.exe')):
            print('Hole Deno, das braucht yt-dlp fuer YouTube (pypi.org, etwa 42 MB, nur einmal) ...')
            pip('deno')
        env['PATH'] = deno + os.pathsep + env['PATH']

    with open(os.path.join(ORDNER, 'log.txt'), 'w', encoding='utf-8') as log:
        dienst = subprocess.Popen([sys.executable, os.path.join(APP, 'home', 'app.py')],
                                  cwd=APP, env=env, stdout=log, stderr=log)
        try:
            for _ in range(60):
                if laeuft():
                    break
                if dienst.poll() is not None:
                    ende('Der Downloader ist nicht gestartet. Der Grund steht in log.txt.')
                time.sleep(0.5)
            print(f'\nyt-dlp {fassung("yt-dlp")}\nDer Downloader laeuft: {URL}\n'
                  'Dieses Fenster offen lassen. Fenster zu = Downloader aus.')
            if os.environ.get('OHNE_BROWSER') != '1':
                webbrowser.open(URL)
            dienst.wait()
        except KeyboardInterrupt:
            pass
        finally:
            dienst.terminate()


if __name__ == '__main__':
    main()
