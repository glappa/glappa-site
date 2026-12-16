/* Unser dwm laesst sich im Betrieb gestalten, und den Hintergrund zeichnet die Webseite (term/ansicht.js).
 * Damit sie weiss, wo Fenster liegen und wo man hindurchsieht, meldet dwm jede Aenderung (DRAHT):
 *   lage BREITE HOEHE *X,Y,B,H,FENSTER,FREI ...   alle sichtbaren Fenster samt Rahmen, das unterste zuerst:
 *                 * aktiv, - die anderen, + im Vollbild, ohne Zeichen und Nummer Menues von Programmen.
 *                 FREI 1: schwebt (dann gibt ihm die Seite eine Titelleiste, term/rahmen.js)
 * Sie schneidet den Rest des Bildes weg: dort laufen ihre Bilder, GIFs und Videos, und der Rechtsklick
 * gehoert ihr. Herein kommt (command() in desktops.h reicht es weiter):
 *   stil RUHE AKTIV DICKE LUECKE GRUND AKZENT       Farben als RRGGBB, Dicke und Luecke in Punkten
 * Eingebaut wird es im Dockerfile, vor desktops.h. */
#include <fcntl.h>
#include <poll.h>
#include <unistd.h>
#ifndef DRAHT
#define DRAHT "/dev/ttyS0"
#endif

#define DRAHT_STIL                        /* desktops.h: der Befehl stil geht */
static unsigned int luecke = 0;

/* Menues, Tooltips, dmenu: Fenster, um die sich dwm sonst nicht kuemmert (override_redirect) */
static struct { Window w; int x, y, b, h; } lose[32];
static unsigned int nlose = 0;

static char zuletzt[3072];
static void
lage(void)
{
	char buf[3072];
	unsigned int i, k, n, anz = 0;
	Monitor *m = selmon;
	Client *c;
	Window w, p, *kinder = NULL;
	int fd;

	n = snprintf(buf, sizeof buf, "lage %d %d", sw, sh);
	if (!XQueryTree(dpy, root, &w, &p, &kinder, &anz))
		return;
	for (k = 0; k < anz && n < sizeof buf - 80; k++)      /* von unten nach oben, wie sie wirklich liegen */
		if ((c = wintoclient(kinder[k]))) {
			if (ISVISIBLE(c))
				n += snprintf(buf + n, 70, " %c%d,%d,%d,%d,%lu,%d", c->isfullscreen ? '+' : c == m->sel ? '*' : '-',
					c->x, c->y, WIDTH(c), HEIGHT(c), c->win, c->isfloating || !m->lt[m->sellt]->arrange);
		} else
			for (i = 0; i < nlose; i++)
				if (lose[i].w == kinder[k])
					n += snprintf(buf + n, 50, " %d,%d,%d,%d", lose[i].x, lose[i].y, lose[i].b, lose[i].h);
	if (kinder)
		XFree(kinder);
	if (m->showbar)
		n += snprintf(buf + n, 50, " %d,%d,%d,%d", m->wx, m->by, m->ww, bh);
	if (!strcmp(buf, zuletzt))
		return;
	strcpy(zuletzt, buf);
	if ((fd = open(DRAHT, O_WRONLY | O_NOCTTY | O_NONBLOCK)) < 0)
		return;
	buf[n++] = '\n';
	if (write(fd, buf, n) < 0)
		zuletzt[0] = 0;
	close(fd);
}
static void
losweg(Window w)
{
	unsigned int i;

	for (i = 0; i < nlose && lose[i].w != w; i++);
	if (i < nlose)
		lose[i] = lose[--nlose];
}
static void
losda(Window w)
{
	XWindowAttributes a;
	unsigned int i;

	if (!XGetWindowAttributes(dpy, w, &a) || !a.override_redirect || a.map_state != IsViewable || a.class == InputOnly)
		return losweg(w);
	if (w == selmon->barwin || a.x + a.width <= 0 || a.y + a.height <= 0)
		return;
	for (i = 0; i < nlose && lose[i].w != w; i++);
	if (i == nlose && nlose++ == LENGTH(lose))
		return (void)(nlose = LENGTH(lose));
	lose[i].w = w;
	lose[i].x = a.x, lose[i].y = a.y, lose[i].b = a.width + 2 * a.border_width, lose[i].h = a.height + 2 * a.border_width;
}
void mapnotify(XEvent *e) { if (e->xmap.override_redirect) losda(e->xmap.window); }

/* Kacheln wie in dwm, nur mit Luecken */
static void
kacheln(Monitor *m)
{
	int i, n, g = luecke, h, mw, my = g, ty = g;
	Client *c;

	for (n = 0, c = nexttiled(m->clients); c; c = nexttiled(c->next), n++);
	if (!n)
		return;
	mw = n > m->nmaster ? (m->nmaster ? (m->ww - g) * m->mfact : 0) : m->ww - g;
	for (i = 0, c = nexttiled(m->clients); c; c = nexttiled(c->next), i++)
		if (i < m->nmaster) {
			h = (m->wh - my) / (MIN(n, m->nmaster) - i) - g;
			resize(c, m->wx + g, m->wy + my, mw - g - 2 * c->bw, h - 2 * c->bw, 0);
			my += HEIGHT(c) + g;
		} else {
			h = (m->wh - ty) / (n - i) - g;
			resize(c, m->wx + mw + g, m->wy + ty, m->ww - mw - 2 * g - 2 * c->bw, h - 2 * c->bw, 0);
			ty += HEIGHT(c) + g;
		}
}
static void
eins(Monitor *m)
{
	int g = luecke;
	Client *c;

	for (c = nexttiled(m->clients); c; c = nexttiled(c->next))
		resize(c, m->wx + g, m->wy + g, m->ww - 2 * g - 2 * c->bw, m->wh - 2 * g - 2 * c->bw, 0);
}

static void
stil(const char *s)
{
	char ruhe[7], aktiv[7], grund[7], akzent[7];
	unsigned int b, l, i;
	Monitor *m;
	Client *c;

	if (sscanf(s, "%6[0-9a-fA-F] %6[0-9a-fA-F] %u %u %6[0-9a-fA-F] %6[0-9a-fA-F]", ruhe, aktiv, &b, &l, grund, akzent) != 6
	|| strlen(ruhe) != 6 || strlen(aktiv) != 6 || strlen(grund) != 6 || strlen(akzent) != 6)
		return;
	snprintf(col_gray2, sizeof col_gray2, "#%s", ruhe);
	snprintf(col_rahmen, sizeof col_rahmen, "#%s", aktiv);
	snprintf(col_gray1, sizeof col_gray1, "#%s", grund);
	snprintf(col_gray4, sizeof col_gray4, "#%s", grund);
	snprintf(col_gray3, sizeof col_gray3, "#%s", akzent);
	snprintf(col_cyan, sizeof col_cyan, "#%s", akzent);
	for (i = 0; i < LENGTH(colors); i++) {
		free(scheme[i]);
		scheme[i] = drw_scm_create(drw, colors[i], 3);
	}
	borderpx = MIN(b, 20);
	luecke = MIN(l, 100);
	for (m = mons; m; m = m->next)
		for (c = m->clients; c; c = c->next) {
			XSetWindowBorder(dpy, c->win, scheme[c == selmon->sel ? SchemeSel : SchemeNorm][ColBorder].pixel);
			if (c->isfullscreen) {
				c->oldbw = borderpx;
				continue;
			}
			c->bw = borderpx;
			if (c->isfloating)
				resizeclient(c, c->x, c->y, c->w, c->h);
		}
	arrange(NULL);
	drawbars();
}

/* Wohin das naechste neue Fenster kommt (platz 0 0 X Y BREITE HOEHE samt Rahmen, "platz 0 0 -" vergisst es). Die Seite sagt
 * es vorher (term/vm.js vorplanen), dann geht es gleich dort und in dieser Groesse auf, statt erst in seiner eigenen und
 * einen Moment spaeter dort, wo die Seite es hinsetzt. st startet seine Shell erst, wenn sein Fenster zu sehen ist: so hat
 * sie von Anfang an die richtige Breite. Dialoge (transient), Fenster fester Groesse und Vollbild bekommen ihn nicht.
 * Eingebaut in manage() (einbau.sh), kurz bevor es zum ersten Mal hingesetzt wird. */
static struct { int x, y, b, h, da; } naechst;
static void
vormerken(const char *s)
{
	naechst.da = sscanf(s, "%*s %*u %*u %d %d %d %d", &naechst.x, &naechst.y, &naechst.b, &naechst.h) == 4 && naechst.b > 0 && naechst.h > 0;
}
static void
vorgemerkt(Client *c, Window trans)
{
	if (!naechst.da || trans != None || c->isfixed || c->isfullscreen)
		return;
	naechst.da = 0;
	c->x = naechst.x;
	c->y = naechst.y;
	c->w = MAX(naechst.b - 2 * c->bw, 40);
	c->h = MAX(naechst.h - 2 * c->bw, 24);
	if (c->mon->lt[c->mon->sellt]->arrange)   /* beim Kacheln schwebt es dann, wie nach setz */
		c->isfloating = 1;
}

/* Ein Fenster frei hinsetzen: X Y BREITE HOEHE samt Rahmen. War es gekachelt, schwebt es ab jetzt. */
static void
setz(Client *c, const char *s)
{
	int x, y, b, h, kachel = !c->isfloating && c->mon->lt[c->mon->sellt]->arrange;

	if (c->isfullscreen || sscanf(s, "%*s %*u %*u %d %d %d %d", &x, &y, &b, &h) != 4)
		return;
	if (kachel)
		c->isfloating = 1;
	resizeclient(c, x, y, MAX(b - 2 * c->bw, 40), MAX(h - 2 * c->bw, 24));
	if (kachel)
		arrange(c->mon);
}

/* Die Hauptschleife: Ereignisse von X, und Befehle der Webseite aus REIN (eine FIFO, eine Zeile je Befehl,
 * desktops.h). Ueber den Namen des Wurzelfensters gingen sie auch, aber langsamer, und zwei dicht
 * hintereinander verschluckte X. */
static void command(const char *s);
static void
laufen(void)
{
	static char buf[4096];
	struct pollfd p[2] = { { .events = POLLIN }, { .fd = -1, .events = POLLIN } };
	char *z;
	int n = 0, k;
	XEvent ev;

	p[0].fd = ConnectionNumber(dpy);
	while (running) {
		while (running && XPending(dpy)) {
			XNextEvent(dpy, &ev);
			if (handler[ev.type])
				handler[ev.type](&ev);
		}
		if (!running)
			return;
		lage();
#ifdef REIN
		if (p[1].fd < 0)
			p[1].fd = open(REIN, O_RDWR | O_NONBLOCK | O_CLOEXEC);
#endif
		if (XPending(dpy))
			continue;
		if (poll(p, 2, p[1].fd < 0 ? 1000 : -1) <= 0 || !(p[1].revents & POLLIN))
			continue;
		if ((k = read(p[1].fd, buf + n, sizeof buf - 1 - n)) <= 0)
			continue;
		buf[n += k] = 0;
		while ((z = strchr(buf, '\n'))) {
			*z++ = 0;
			command(buf);
			memmove(buf, z, strlen(z) + 1);
		}
		if ((n = strlen(buf)) >= (int)sizeof buf - 1)
			n = 0;
	}
}
