/* Verbindet dwm mit der Leiste der Webseite. dwm bleibt, wie es ist: Fenster kacheln sich
 * auf dem Tag, den man gerade ansieht. Nur die Leiste sitzt aussen: die Tags hier sind dort die
 * Desktops ab 2. Was wo liegt, geht als Zeile an die Webseite (term/vm.js), im Browser ueber
 * ttyS0, in Glappa-Linux (64-Bit) ueber DRAHT (/etc/glappa/draht):
 *   desk TAG FENSTER ANORDNUNG 1 <Tab> FENSTER TAG ART TITEL <Tab> ...   (ART ~: schwebt, -: gekachelt, dahinter _:
 *                 minimiert. Die 1 sagt: dieses dwm kann das)
 * Befehle kommen als Zeilen ueber eine FIFO (aussehen.h, laufen) oder ueber den Namen des Wurzelfensters
 * (xsetroot -name), den liest updatestatus():
 *   tag N            Tag N zeigen
 *   nach N FENSTER   auf Tag N legen (dort gekachelt)     fokus 0 FENSTER   nach vorn holen
 *   zu 0 FENSTER     freundlich schliessen                kill 0 FENSTER    Verbindung kappen
 *   setz 0 FENSTER X Y B H   frei hinsetzen               rast 0 FENSTER    wieder in die Kacheln
 *   platz 0 0 X Y B H        so geht das naechste neue Fenster auf (aussehen.h vorgemerkt), "platz 0 0 -" vergisst es
 *   mini 0 FENSTER   minimieren: es liegt auf keinem Tag mehr, fokus und nach holen es wieder
 *   voll 0 FENSTER   schweben an/aus                      lay N            Anordnung: kacheln, frei, eins
 *   melde 0          alles noch einmal sagen (die Seite hat sich neu verbunden)
 * Eingebaut wird es im Dockerfile. */
#include <fcntl.h>
#ifndef DRAHT
#define DRAHT "/dev/ttyS0"
#endif

static char last[4096];

static void
report(Monitor *m)
{
	char buf[4096];
	unsigned int i, n, cur;
	Client *c;
	int fd;

	for (cur = 0; cur < LENGTH(tags) && !(m->tagset[m->seltags] & 1 << cur); cur++);
	n = snprintf(buf, sizeof buf, "desk %u %lu %d 1", cur, m->sel ? m->sel->win : 0, (int)(m->lt[m->sellt] - layouts));
	for (c = m->clients; c && n < sizeof buf - 120; c = c->next) {
		for (i = 0; i < LENGTH(tags) && !((c->tags | c->mini) & 1 << i); i++);
		n += snprintf(buf + n, 110, "\t%lu %u %c%s %.60s", c->win, i, c->isfloating ? '~' : '-', c->mini ? "_" : "", c->name);
	}
	if (!strcmp(buf, last))
		return;
	strcpy(last, buf);
	if ((fd = open(DRAHT, O_WRONLY | O_NOCTTY | O_NONBLOCK)) < 0)
		return;
	buf[n++] = '\n';
	if (write(fd, buf, n) < 0)
		last[0] = 0;
	close(fd);
}

static void
command(const char *s)
{
	char w[8];
	unsigned int n;
	unsigned long win = 0;
	Client *c;
	Monitor *m = selmon;

#ifdef DRAHT_STIL
	if (!strncmp(s, "stil ", 5)) {
		stil(s + 5);
		return;
	}
#endif
	if (sscanf(s, "%7s %u %lu", w, &n, &win) < 2 || n >= LENGTH(tags))
		return;
	if (!strcmp(w, "tag")) {
		view(&(Arg){ .ui = 1 << n });
		return;
	}
	if (!strcmp(w, "lay")) {
		if (n < LENGTH(layouts))
			setlayout(&(Arg){ .v = &layouts[n] });
		return;
	}
	if (!strcmp(w, "melde")) {
		last[0] = 0;
#ifdef DRAHT_STIL
		zuletzt[0] = 0;
#endif
		report(m);
		return;
	}
#ifdef DRAHT_STIL
	if (!strcmp(w, "platz")) {
		vormerken(s);
		return;
	}
#endif
	if (!(c = win ? wintoclient(win) : m->sel))
		return;
#ifdef DRAHT_STIL
	if (!strcmp(w, "setz")) {
		setz(c, s);
		return;
	}
	if (!strcmp(w, "mini")) {
		if (!c->mini) {
			c->mini = c->tags;
			c->tags = 0;
		}
		focus(NULL);
		arrange(m);
		return;
	}
	if (!strcmp(w, "rast")) {
		c->isfloating = c->isfixed;
		arrange(m);
		return;
	}
#endif
	if (!strcmp(w, "zu") || !strcmp(w, "kill")) {
		if (*w == 'z' && sendevent(c, wmatom[WMDelete]))
			return;
		XSetErrorHandler(xerrordummy);
		XKillClient(dpy, c->win);
		XSync(dpy, False);
		XSetErrorHandler(xerror);
	} else if (!strcmp(w, "nach")) {
		c->tags = 1 << n;
		c->mini = 0;
		c->isfloating = c->isfixed;
		focus(NULL);
		arrange(m);
	} else if (!strcmp(w, "fokus")) {
		if (c->mini) {
			c->tags = c->mini;
			c->mini = 0;
			arrange(m);
		}
		if (!ISVISIBLE(c))
			view(&(Arg){ .ui = c->tags });
		focus(c);
		restack(m);
	} else if (!strcmp(w, "voll")) {
		focus(c);
		togglefloating(NULL);
		if (c->isfloating)
			resize(c, m->ww / 5, m->wh / 5, m->ww * 3 / 5, m->wh * 3 / 5, 0);
	}
}
