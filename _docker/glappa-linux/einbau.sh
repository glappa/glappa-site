#!/bin/sh
# Baut desktops.h und aussehen.h in dwm ein. Aufruf im Ordner von dwm, config.h liegt schon da.
#   einbau.sh ORDNER [DRAHT REIN]      DRAHT: wohin dwm meldet, sonst /dev/ttyS0. REIN: FIFO mit Befehlen
set -e
[ "$2" ] && echo "#define DRAHT \"$2\"" >> config.h
[ "$3" ] && echo "#define REIN \"$3\"" >> config.h
# Fokus folgt der Maus nur beim Kacheln. Schwebt ein Fenster (oder alle), waehlt es erst ein Klick, wie bei
# Windows: sonst springt beim Drueberfahren eins nach vorn und verdeckt das, in dem man gerade ist.
# Minimiert (desktops.h) liegt ein Fenster auf keinem Tag, mini merkt sich, auf welchem es war. Ein Dialog, den es dann
# aufmacht, kommt auf den, den man gerade sieht.
# Farben, Rahmen und Anordnung sollen sich im Betrieb aendern lassen. Ein neues Fenster geht dort auf, wo die Seite es
# vorher gesagt hat (vorgemerkt, aussehen.h), kurz bevor manage() es zum ersten Mal hinsetzt.
sed -i -e 's/^static const char col_/static char col_/; s/^static const unsigned int borderpx/static unsigned int borderpx/' \
	-e 's/^\(static char col_cyan.*\)$/\1\nstatic char col_rahmen[] = "#ff00ff";/; s/{ col_gray4, col_cyan, "#ff00ff" }/{ col_gray4, col_cyan, col_rahmen }/' \
	-e 's/^static const Layout layouts\[\] = {/static void kacheln(Monitor *m);\nstatic void eins(Monitor *m);\n&/' \
	-e 's/\(\[\]=".*\)tile }/\1kacheln }/; s/\(\[M\]".*\)monocle }/\1eins }/' config.h
cat "$1/aussehen.h" "$1/desktops.h" >> config.h
sed -i -e '/^drawbar(Monitor \*m)$/,/^}/s/^\tif (!m->showbar)$/\treport(m);\n&/' \
	-e '/^updatestatus(void)$/,/^}/s/^\tdrawbar(selmon);$/\telse\n\t\tcommand(stext);\n&/' \
	-e 's/^\tif (c->isfloating)$/\tvorgemerkt(c, trans);\n\tif (c->isfloating \&\& !c->x \&\& !c->y) {\n\t\tc->x = (c->mon->ww - WIDTH(c)) \/ 2;\n\t\tc->y = (c->mon->wh - HEIGHT(c)) \/ 2;\n\t}\n&/' \
	-e '/^struct Client {$/,/^};/s/^\tunsigned int tags;$/&\n\tunsigned int mini;/' -e 's/^\t\tc->tags = t->tags;$/\t\tc->tags = t->tags ? t->tags : t->mon->tagset[t->mon->seltags];/' \
	-e 's/^static void maprequest(XEvent \*e);/static void mapnotify(XEvent *e);\n&/; s/^\t\[MapRequest\] = maprequest,/\t[MapNotify] = mapnotify,\n&/' \
	-e '/^configurenotify(XEvent \*e)$/,/^}/s/^\tif (ev->window == root) {$/\tif (ev->override_redirect)\n\t\tlosda(ev->window);\n&/' \
	-e '/^unmapnotify(XEvent \*e)$/,/^}/s/^\tif ((c = wintoclient(ev->window))) {$/\tlosweg(ev->window);\n&/' \
	-e '/^destroynotify(XEvent \*e)$/,/^}/s/^\tif ((c = wintoclient(ev->window)))$/\tlosweg(ev->window);\n&/' \
	-e '/^movemouse(const/,/^}/s/^\t\t\t\tresize(c, nx, ny, c->w, c->h, 1);$/&\n\t\t\tlage();/' \
	-e '/^resizemouse(const/,/^}/s/^\t\t\t\tresize(c, c->x, c->y, nw, nh, 1);$/&\n\t\t\tlage();/' \
	-e '/^enternotify(XEvent \*e)$/,/^}/s/^\tfocus(c);$/\tif (c \&\& (c->isfloating || !m->lt[m->sellt]->arrange))\n\t\treturn;\n&/' \
	-e '/^run(void)$/,/^}/{/^\tXEvent ev;$/d; s/^\twhile (running.*$/\tlaufen();/; /^\t\tif (handler\[ev.type\])$/d; /^\t\t\thandler\[ev.type\](&ev);.*$/d}' dwm.c
for x in '^	unsigned int mini;' '^	vorgemerkt(c, trans);' 't->tags ? t->tags :' 'c->isfloating || !m->lt\[m->sellt\]->arrange' 'report(m);' 'command(stext);' 'c->mon->ww - WIDTH(c)) / 2;' '\[MapNotify\] = mapnotify' 'losda(ev->window);' '^	laufen();'; do
	[ "$(grep -c "$x" dwm.c)" = 1 ] || { echo "Einbau passt nicht: $x"; exit 1; }
done
[ "$(grep -c 'losweg(ev->window);' dwm.c)" = 2 ]; [ "$(grep -c '^			lage();' dwm.c)" = 2 ]; [ "$(grep -c 'kacheln }\|eins }' config.h)" = 2 ]; grep -q 'col_cyan, col_rahmen }' config.h
