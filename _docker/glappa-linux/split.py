"""split.py QUELLE ZIEL: base.img -> ZIEL/base/PRUEFSUMME.bin (gzip) + ZIEL/base.json

Jedes Stueck heisst nach seinem Inhalt. Kommt eine neue Fassung auf den Server, waehrend
irgendwo noch eine VM mit der alten laeuft, kann sie so nie ein falsches Stueck bekommen."""
import gzip, hashlib, json, os, shutil, sys
CHUNK = 512 * 1024
src, dst = sys.argv[1:3]
shutil.rmtree(dst + '/base', ignore_errors=True)
os.makedirs(dst + '/base')
for f in ('kernel', 'initrd'):
    shutil.copy(f'{src}/{f}', f'{dst}/{f}.bin')
h, names, i, total = hashlib.sha256(), [], 0, 0
with open(src + '/base.img', 'rb') as f:
    while c := f.read(CHUNK):
        h.update(c)
        if c.strip(b'\0'):
            z = gzip.compress(c.ljust(CHUNK, b'\0'), 9, mtime=0)
            names.append(hashlib.sha256(c).hexdigest()[:16]); total += len(z)
            open(f'{dst}/base/{names[-1]}.bin', 'wb').write(z)
        else:
            names.append('')
        i += 1
for f in ('kernel', 'initrd'):
    h.update(open(f'{dst}/{f}.bin', 'rb').read())
json.dump({'version': h.hexdigest()[:12], 'chunk': CHUNK, 'size': i * CHUNK, 'names': names}, open(dst + '/base.json', 'w'))
print(f'{i} Stuecke, davon {len(set(names) - {""})} verschieden, {total / 1e6:.1f} MB gepackt')
