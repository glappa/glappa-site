#!/bin/sh
# dwm, st und dmenu im Glappa-Look, mit ein paar Verbesserungen. Fuer Glappa-Linux (64-Bit) und die Server-VM
# (glappa-turbo/Dockerfile, shellvm/Dockerfile). Erwartet in /src: tasten.h, desktops.h, aussehen.h, einbau.sh. Ergebnis: /out
set -e
cd /src
wget -q https://dl.suckless.org/dwm/dwm-6.6.tar.gz https://dl.suckless.org/st/st-0.9.3.tar.gz https://dl.suckless.org/tools/dmenu-5.4.tar.gz \
    https://st.suckless.org/patches/scrollback/st-scrollback-0.9.2.diff https://st.suckless.org/patches/scrollback/st-scrollback-reflow-0.9.2.diff \
    https://st.suckless.org/patches/scrollback/st-scrollback-mouse-20220127-2c5edf2.diff
for f in *.tar.gz; do tar xzf "$f"; done

# dwm ohne eigene Leiste: die sitzt auf der Webseite, es gibt nur einen Fenstermanager (desktops.h).
# Der Tor Browser (Privat surfen) fuellt den Bildschirm wie jedes Fenster. Was Webseiten von seiner Groesse sehen,
# rundet er selbst (Letterboxing), sie erfahren nie die genaue.
# Seine neun Tags sind dort die Desktops 1 bis 9. Alt+b blendet die Leiste der Seite aus, darum hier nicht belegt.
# st bekommt ein eigenes Steuerzeichen (OSC 7770) dazu: die Schriftgroesse der offenen Terminals, von der Seite aus.
# Dazu: Alt+w Firefox, Alt+Umschalt+w Firefox ueber Tor, Alt+e Dateien (nnn), Druck Bildschirmfoto.
cd /src/dwm-6.6; cp config.def.h config.h
sed -i -e 's/"monospace:size=10"/"DejaVu Sans Mono:pixelsize=15"/g' \
    -e 's/^static const unsigned int borderpx.*/static const unsigned int borderpx = 1;/' \
    -e 's/^static const int resizehints .*/static const int resizehints = 0;/; s/^static const int showbar .*/static const int showbar = 0;/' \
    -e 's/^static const char \*tags\[\].*/static const char *tags[] = { "1", "2", "3", "4", "5", "6", "7", "8", "9" };/' \
    -e 's/col_gray1\[\] *= .*/col_gray1[] = "#000000";/' \
    -e 's/col_gray2\[\] *= .*/col_gray2[] = "#005500";/' \
    -e 's/col_gray3\[\] *= .*/col_gray3[] = "#00ff00";/' \
    -e 's/col_gray4\[\] *= .*/col_gray4[] = "#000000";/' \
    -e 's/col_cyan\[\] *= .*/col_cyan[] = "#00ff00";/' \
    -e 's/{ col_gray4, col_cyan, *col_cyan *}/{ col_gray4, col_cyan, "#ff00ff" }/' \
    -e '/"Firefox"/d; /XK_b, *togglebar/d' config.h; ! grep -q togglebar config.h
sed -i -e '/XK_Return, spawn, *{.v = termcmd } },/r /src/tasten.h' -e 's/^static const char \*termcmd\[\].*/static const char *termcmd[]  = { "terminal", NULL };/' config.h
sh /src/einbau.sh /src /run/glappa/raus /run/glappa/rein; grep -q '"8", "9" };' config.h
[ "$(grep -c 'SHCMD("web")\|SHCMD("anonym")\|SHCMD("foto' config.h)" = 4 ]
# st bricht beim Groesserziehen und Verkleinern neu um (scrollback-reflow), auch im Zurueckblaettern. Ohne das schnitt es
# jede Zeile ab, sobald sein Fenster einmal schmaler war (Firefox daneben gekachelt, gezogen), und holte sie nie zurueck.
# Der Patch ist fuer 0.9.2: vorher die drei Stellen, an denen 0.9.3 nur Kommentare und ein "> 1" geaendert hat, zurueck.
cd /src/st-0.9.3; patch -p1 -s < ../st-scrollback-0.9.2.diff
sed -i -e 's|^\t\t\tcase 47: /\* swap screen buffer \*/$|\t\t\tcase 47: /* swap screen */|' -e 's|^\t\t\tcase 1047: /\* swap screen buffer \*/$|\t\t\tcase 1047:|' \
    -e 's|^\t\t\tcase 1048: /\* save/restore cursor (like DECSC/DECRC) \*/$|\t\t\tcase 1048:|' -e '/^\t\tcase 1: \/\* above \*\/$/{n;s/^\t\t\tif (term.c.y > 0)$/\t\t\tif (term.c.y > 1)/}' st.c
for p in ../st-scrollback-reflow-0.9.2.diff ../st-scrollback-mouse-20220127-2c5edf2.diff; do patch -p1 -s < "$p"; done
grep -q 'treflow' st.c
cp config.def.h config.h
sed -i '/^static MouseShortcut mshortcuts\[\] = {/a\\t{ ControlMask, Button4, zoom, {.f = +1} },\n\t{ ControlMask, Button5, zoom, {.f = -1} },' config.h
sed -i 's|^\t\tcase 52: /\* manipulate selection data \*/$|\t\tcase 7770:\n\t\t\tif (narg > 1)\n\t\t\t\txschrift(atoi(strescseq.args[1]));\n\t\t\treturn;\n&|' st.c; grep -q 'xschrift(atoi' st.c
echo 'void xschrift(int);' >> win.h
printf 'void\nxschrift(int px)\n{\n\tif (px < 6 || px > 99)\n\t\treturn;\n\tzoomabs(&(Arg){.f = px});\n\tdefaultfontsize = usedfontsize;\n}\n' >> x.c
grep -A3 'mshortcuts\[\]' config.h | grep -c 'ControlMask.*zoom' | grep -qx 2
sed -i -e 's/^static char \*font = .*/static char *font = "DejaVu Sans Mono:pixelsize=15:antialias=true:autohint=true";/' \
    -e 's/"red3"/"#ff4444"/; s/"green3"/"#00ff00"/; s/"yellow3"/"#ffff00"/; s/"blue2"/"#6a9bff"/; s/"magenta3"/"#ff00ff"/; s/"cyan3"/"#00ffff"/' \
    -e 's/"gray90", \/\* default foreground/"#00ff00", \/* default foreground/' config.h
cd /src/dmenu-5.4; cp config.def.h config.h
sed -i -e 's/"monospace:size=10"/"DejaVu Sans Mono:pixelsize=15"/' \
    -e 's/\[SchemeNorm\] = { "#bbbbbb", "#222222" }/[SchemeNorm] = { "#00ff00", "#000000" }/' \
    -e 's/\[SchemeSel\] = { "#eeeeee", "#005577" }/[SchemeSel] = { "#000000", "#00ff00" }/' config.h
for d in dwm-6.6 st-0.9.3 dmenu-5.4; do make -C /src/$d PREFIX=/usr DESTDIR=/out CC='cc -O2' install >/dev/null; done
rm -rf /out/usr/share/man; strip /out/usr/bin/dwm /out/usr/bin/st /out/usr/bin/dmenu /out/usr/bin/stest; ls -l /out/usr/bin
