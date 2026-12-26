#!/usr/bin/env python3
"""WordPad von Wine spricht wie das von Windows XP: wordpadtext.py wordpad.exe ZIEL. Alles bleibt gleich lang, sonst passen die Menues im Programm nicht mehr."""
import struct, sys
d = bytearray(open(sys.argv[1], 'rb').read())
def r(a, b):
    assert d.count(a) >= 1 and len(b) <= len(a), a
    d[:] = d.replace(a, b.ljust(len(a), b'\0'))
def w(a, b):
    a, b = a.encode('utf-16-le'), b.ljust(len(a)).encode('utf-16-le')
    assert a in d and len(a) == len(b), a
    d[:] = d.replace(a, b)
r(b'selection = %ld..%ld, line count=%Id\0', b'For Help, press F1\0')
w('&About Wine Wordpad', '&About WordPad')
w('Ü&ber Wine-Wordpad', 'I&nfo über WordPad')
for v in ('\0', ' - '): r((v + 'Wine Wordpad\0').encode('utf-16-le'), (v + 'WordPad\0').encode('utf-16-le'))      # Titel der Fragen
pe = struct.unpack_from('<I', d, 60)[0]; struct.pack_into('<I', d, pe + 24 + 64, 0)
open(sys.argv[2], 'wb').write(d); print('ok')
