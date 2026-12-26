/* feuer: ein Firefox von heute in einem Fenster von Mini-XP. Firefox laeuft als gewoehnliches Programm unter Linux, seinen Rahmen, den
   Knopf in der Taskleiste und den Platz bekommt er von Mini-XP (quelle/feuer.h). Dazwischen steht dieses Programm, als Fensterverwalter:
   Will Firefox ein Fenster zeigen, legt es  <nr>.neu  in den Ordner (Zeile 1: Art Breite Hoehe Vollbild, Zeile 2: Titel). Mini-XP macht ein
   Fenster dafuer auf und schreibt  <nr>.ort  (Fenster von Wine, x y Breite Hoehe, schliessen). Dort haengt feuer das von Firefox hinein.
   Verschwindet <nr>.neu, macht Mini-XP sein Fenster zu. Die Tastatur behaelt immer das Fenster von Wine, sonst hielte Wine es fuer
   verlassen: feuer reicht Tasten und Fokus weiter, so wie es GTK von eingebetteten Fenstern kennt (XEmbed).
   los.txt: Firefox starten, mit der Adresse darin */
#define _GNU_SOURCE
#include <X11/Xlib.h>
#include <X11/Xatom.h>
#include <X11/Xutil.h>
#include <dirent.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/inotify.h>
#include <sys/wait.h>
#include <unistd.h>
typedef struct { Window f, wirt; int art, x, y, b, h, voll, fokus, drin; char titel[400]; } Fen;
static Display *d;
static Window root, wache;
static Fen fe[64];
static const char *ordner;
static Atom A_DEL, A_FOKUS, A_PROT, A_STATE, A_NAME, A_UTF8, A_NSTATE, A_VOLL, A_AKTIV, A_TYP, A_DIALOG, A_SUPP, A_CHECK;
static int besetzt;                                                    /* noch ein anderer Fensterverwalter da */
static int fehler(Display *x, XErrorEvent *e) { char t[80]; besetzt |= e->error_code == BadAccess && e->resourceid == root; if (getenv("FEUER_LOG")) XGetErrorText(x, e->error_code, t, 80), fprintf(stderr, "%s %d %lx\n", t, e->request_code, e->resourceid); return 0; }
static Fen *von(Window w) { int i; if (w) for (i = 0; i < 64; i++) if (fe[i].f == w) return fe + i; return 0; }
static Fen *vom_wirt(Window w) { int i; if (w) for (i = 0; i < 64; i++) if (fe[i].f && fe[i].wirt == w) return fe + i; return 0; }
static void datei(char *z, Fen *f, const char *art) { snprintf(z, 600, "%s/%lu.%s", ordner, f->f, art); }
static void melden(Fen *f)
{
	char p[600], q[620];
	FILE *a;
	datei(p, f, "neu"), snprintf(q, sizeof q, "%s_", p);
	if (!(a = fopen(q, "w"))) return;
	fprintf(a, "%d %d %d %d\n%s\n", f->art, f->b, f->h, f->voll, f->titel), fclose(a), rename(q, p);
}
static unsigned long *wert(Window w, Atom a, Atom typ, unsigned long *n)
{
	Atom t;
	int fo;
	unsigned long rest;
	unsigned char *p = 0;
	*n = 0;
	if (XGetWindowProperty(d, w, a, 0, 256, 0, typ, &t, &fo, n, &rest, &p) != Success) return 0;
	return (unsigned long *)p;
}
static void titel(Fen *f)
{
	unsigned long n;
	char *t = (char *)wert(f->f, A_NAME, A_UTF8, &n), *p;
	if (!t || !*t) { if (t) XFree(t); t = (char *)wert(f->f, XA_WM_NAME, AnyPropertyType, &n); }
	snprintf(f->titel, sizeof f->titel, "%s", t ? t : "");
	for (p = f->titel; *p; p++) if (*p == '\n' || *p == '\r') *p = ' ';
	if (t) XFree(t);
}
static int ist_firefox(Window w)
{
	XClassHint k = { 0 };
	int ja;
	if (!XGetClassHint(d, w, &k)) return 0;
	ja = (k.res_class && strcasestr(k.res_class, "firefox")) || (k.res_name && (strcasestr(k.res_name, "firefox") || !strcmp(k.res_name, "Navigator")));
	if (k.res_class) XFree(k.res_class);
	if (k.res_name) XFree(k.res_name);
	return ja;
}
static void koennen(void)                                              /* sagt Firefox, dass es Vollbild gibt. Erst jetzt: Wine soll beim Start keinen Fensterverwalter sehen */
{
	Atom a[] = { A_NSTATE, A_VOLL, A_AKTIV, A_NAME };
	if (wache) return;
	wache = XCreateSimpleWindow(d, root, -10, -10, 1, 1, 0, 0, 0);
	XChangeProperty(d, wache, A_CHECK, XA_WINDOW, 32, PropModeReplace, (unsigned char *)&wache, 1);
	XChangeProperty(d, wache, A_NAME, A_UTF8, 8, PropModeReplace, (unsigned char *)"feuer", 5);
	XChangeProperty(d, root, A_CHECK, XA_WINDOW, 32, PropModeReplace, (unsigned char *)&wache, 1);
	XChangeProperty(d, root, A_SUPP, XA_ATOM, 32, PropModeReplace, (unsigned char *)a, 4);
}
static void neu(Window w)
{
	XWindowAttributes a;
	Fen *f = von(w);
	Window herr = 0;
	unsigned long n, *t;
	long st[2] = { 1, 0 };
	int i;
	if (!f) for (i = 0; i < 64 && !f; i++) if (!fe[i].f) f = fe + i;
	if (!f || !XGetWindowAttributes(d, w, &a)) { XMapWindow(d, w); return; }
	memset(f, 0, sizeof *f), f->f = w, f->b = a.width, f->h = a.height;
	XGetTransientForHint(d, w, &herr), f->art = herr != 0;
	if ((t = wert(w, A_TYP, XA_ATOM, &n)) != 0) { if (n && t[0] == A_DIALOG) f->art = 1; XFree(t); }
	if ((t = wert(w, A_NSTATE, XA_ATOM, &n)) != 0) { while (n) if (t[--n] == A_VOLL) f->voll = 1; XFree(t); }
	XSelectInput(d, w, PropertyChangeMask | StructureNotifyMask), XAddToSaveSet(d, w);
	XChangeProperty(d, w, A_STATE, A_STATE, 32, PropModeReplace, (unsigned char *)st, 2);
	for (i = 1; i <= 3; i++) XGrabButton(d, i, AnyModifier, w, True, ButtonPressMask, GrabModeSync, GrabModeAsync, None, None);      /* ein Klick hinein holt das Fenster nach vorn */
	titel(f), melden(f);
}
static void weg(Fen *f)
{
	char p[600];
	datei(p, f, "neu"), unlink(p), datei(p, f, "ort"), unlink(p), memset(f, 0, sizeof *f);
}
static void botschaft(Window w, Atom a, long b)
{
	XEvent e = { 0 };
	e.xclient.type = ClientMessage, e.xclient.window = w, e.xclient.message_type = A_PROT, e.xclient.format = 32, e.xclient.data.l[0] = a, e.xclient.data.l[1] = b;
	XSendEvent(d, w, False, 0, &e);
}
static void wo(Fen *f)                                                 /* wo es auf dem Schirm steht: danach legt Firefox seine Menues */
{
	XEvent e = { 0 };
	Window k;
	int x = 0, y = 0;
	if (!f->wirt || !XTranslateCoordinates(d, f->wirt, root, f->x, f->y, &x, &y, &k)) return;
	e.xconfigure.type = ConfigureNotify, e.xconfigure.event = e.xconfigure.window = f->f, e.xconfigure.x = x, e.xconfigure.y = y, e.xconfigure.width = f->b, e.xconfigure.height = f->h;
	XSendEvent(d, f->f, False, StructureNotifyMask, &e);
}
static void fokus(Fen *f, int an)
{
	XEvent e = { 0 };
	if (f->fokus == an) return;
	f->fokus = an, e.xfocus.type = an ? FocusIn : FocusOut, e.xfocus.window = f->f, e.xfocus.mode = NotifyNormal, e.xfocus.detail = NotifyNonlinear;
	XSendEvent(d, f->f, False, 0, &e);
}
static void ort(const char *name)
{
	char p[600], t[200];
	unsigned long nr = strtoul(name, 0, 10), wirt;
	int x, y, b, h, n, r, neu_da;
	Fen *f = von(nr);
	if (!f) return;
	if (strstr(name, ".zu")) { datei(p, f, "zu"), unlink(p), botschaft(f->f, A_DEL, CurrentTime); return; }
	datei(p, f, "ort");
	if ((r = open(p, O_RDONLY)) < 0) return;
	n = read(r, t, sizeof t - 1), close(r), t[n > 0 ? n : 0] = 0;
	if (sscanf(t, "%lu %d %d %d %d", &wirt, &x, &y, &b, &h) != 5 || !wirt || b < 1 || h < 1) return;
	neu_da = f->wirt != wirt, f->wirt = wirt, f->x = x, f->y = y, f->b = b, f->h = h;
	if (neu_da) {
		Window w;
		int k;
		XSelectInput(d, wirt, KeyPressMask | KeyReleaseMask | FocusChangeMask | StructureNotifyMask);
		XResizeWindow(d, f->f, b, h), XReparentWindow(d, f->f, wirt, x, y), XRaiseWindow(d, f->f), XMapWindow(d, f->f), f->drin = 1, f->fokus = -1;
		XGetInputFocus(d, &w, &k), fokus(f, w == wirt);
	} else XMoveResizeWindow(d, f->f, x, y, b, h);
	if (f->voll && !x && !y) XRaiseWindow(d, wirt);      /* ein Video im Vollbild: ueber die Taskleiste */
	wo(f);
}
static void los(void)                                                  /* Firefox starten. Laeuft es schon, macht es dort ein neues Fenster oder einen Tab auf */
{
	char p[600], t[2100];
	int r, n;
	snprintf(p, sizeof p, "%s/los.txt", ordner);
	if ((r = open(p, O_RDONLY)) < 0) return;
	n = read(r, t, sizeof t - 1), close(r), unlink(p), t[n > 0 ? n : 0] = 0, t[strcspn(t, "\r\n")] = 0;
	if (n <= 0) return;
	if (!fork()) { setsid(), close(ConnectionNumber(d)), execl("/etc/glappa/browser", "browser", t, (char *)0), _exit(1); }
}
static void ereignis(XEvent *e)
{
	Fen *f;
	XWindowAttributes a;
	if (getenv("FEUER_LOG")) fprintf(stderr, "%d %lx\n", e->type, e->xany.window);
	switch (e->type) {
	case MapRequest: if (ist_firefox(e->xmaprequest.window)) koennen(), neu(e->xmaprequest.window); else XMapWindow(d, e->xmaprequest.window); break;
	case ConfigureRequest: {
		XConfigureRequestEvent *c = &e->xconfigurerequest;
		XWindowChanges w = { c->x, c->y, c->width, c->height, c->border_width, c->above, c->detail };
		XConfigureWindow(d, c->window, c->value_mask, &w);
		if ((f = von(c->window)) != 0 && !f->wirt && c->value_mask & (CWWidth | CWHeight)) { if (c->value_mask & CWWidth) f->b = c->width; if (c->value_mask & CWHeight) f->h = c->height; melden(f); }
		break; }
	case DestroyNotify: if ((f = von(e->xdestroywindow.window)) != 0) weg(f); else if ((f = vom_wirt(e->xdestroywindow.window)) != 0) f->wirt = 0; break;
	case UnmapNotify:                                                  /* Firefox hat es versteckt: heraus aus dem Fenster von Mini-XP, das geht gleich zu */
		if ((f = von(e->xunmap.window)) != 0 && e->xunmap.event == f->f && f->drin) XReparentWindow(d, f->f, root, 0, 0), weg(f);
		break;
	case ConfigureNotify:
		if ((f = vom_wirt(e->xconfigure.window)) != 0) wo(f);
		else if (!e->xconfigure.send_event && (f = von(e->xconfigure.window)) != 0 && f->drin && (e->xconfigure.width != f->b || e->xconfigure.height != f->h || e->xconfigure.x != f->x || e->xconfigure.y != f->y)) {
			if (XGetWindowAttributes(d, f->f, &a) && (a.width != f->b || a.height != f->h || a.x != f->x || a.y != f->y)) XMoveResizeWindow(d, f->f, f->x, f->y, f->b, f->h), wo(f);
		}
		break;
	case PropertyNotify: if ((f = von(e->xproperty.window)) != 0 && (e->xproperty.atom == A_NAME || e->xproperty.atom == XA_WM_NAME)) { char alt[400]; strcpy(alt, f->titel), titel(f); if (strcmp(alt, f->titel)) melden(f); } break;
	case FocusIn: case FocusOut: if (e->xfocus.detail != NotifyPointer && e->xfocus.mode != NotifyGrab && e->xfocus.mode != NotifyUngrab && (f = vom_wirt(e->xfocus.window)) != 0) fokus(f, e->type == FocusIn); break;
	case KeyPress: case KeyRelease: if ((f = vom_wirt(e->xkey.window)) != 0) e->xkey.window = f->f, e->xkey.subwindow = None, XSendEvent(d, f->f, False, 0, e); break;
	case ButtonPress: if ((f = von(e->xbutton.window)) != 0 && f->wirt && f->fokus != 1) botschaft(f->wirt, A_FOKUS, e->xbutton.time); XAllowEvents(d, ReplayPointer, e->xbutton.time); break;
	case ClientMessage:
		if (!(f = von(e->xclient.window))) break;
		if (e->xclient.message_type == A_AKTIV && f->wirt) botschaft(f->wirt, A_FOKUS, CurrentTime);
		if (e->xclient.message_type == A_NSTATE && ((Atom)e->xclient.data.l[1] == A_VOLL || (Atom)e->xclient.data.l[2] == A_VOLL)) {
			f->voll = e->xclient.data.l[0] == 2 ? !f->voll : e->xclient.data.l[0] == 1;
			XChangeProperty(d, f->f, A_NSTATE, XA_ATOM, 32, PropModeReplace, (unsigned char *)&A_VOLL, f->voll), melden(f);
		}
		break;
	}
}
int main(int n, char **a)
{
	int in, i;
	char b[8192];
	struct pollfd p[2];
	DIR *o;
	struct dirent *z;
	if (n < 2 || !(d = XOpenDisplay(0))) return 1;
	ordner = a[1], root = DefaultRootWindow(d), signal(SIGCHLD, SIG_IGN), XSetErrorHandler(fehler);
	if ((o = opendir(ordner)) != 0) { while ((z = readdir(o)) != 0) if (z->d_name[0] != '.') snprintf(b, sizeof b, "%s/%s", ordner, z->d_name), unlink(b); closedir(o); }      /* von frueher */
	A_DEL = XInternAtom(d, "WM_DELETE_WINDOW", 0), A_FOKUS = XInternAtom(d, "WM_TAKE_FOCUS", 0), A_PROT = XInternAtom(d, "WM_PROTOCOLS", 0), A_STATE = XInternAtom(d, "WM_STATE", 0), A_NAME = XInternAtom(d, "_NET_WM_NAME", 0),
	A_UTF8 = XInternAtom(d, "UTF8_STRING", 0), A_NSTATE = XInternAtom(d, "_NET_WM_STATE", 0), A_VOLL = XInternAtom(d, "_NET_WM_STATE_FULLSCREEN", 0), A_AKTIV = XInternAtom(d, "_NET_ACTIVE_WINDOW", 0),
	A_TYP = XInternAtom(d, "_NET_WM_WINDOW_TYPE", 0), A_DIALOG = XInternAtom(d, "_NET_WM_WINDOW_TYPE_DIALOG", 0), A_SUPP = XInternAtom(d, "_NET_SUPPORTED", 0), A_CHECK = XInternAtom(d, "_NET_SUPPORTING_WM_CHECK", 0);
	for (i = 0; i < 50; i++) {
		besetzt = 0, XSelectInput(d, root, SubstructureRedirectMask | SubstructureNotifyMask), XSync(d, 0);
		if (!besetzt) break;
		usleep(100000);
	}
	in = inotify_init1(IN_NONBLOCK | IN_CLOEXEC), inotify_add_watch(in, ordner, IN_CLOSE_WRITE | IN_MOVED_TO);
	p[0].fd = ConnectionNumber(d), p[1].fd = in, p[0].events = p[1].events = POLLIN;
	for (;;) {
		while (XPending(d)) { XEvent e; XNextEvent(d, &e); if (e.type == ConfigureNotify) while (XCheckTypedWindowEvent(d, e.xconfigure.window, ConfigureNotify, &e)); ereignis(&e); }
		XFlush(d);
		if (poll(p, 2, -1) < 0) continue;
		if (p[0].revents & (POLLHUP | POLLERR)) return 0;
		if (p[1].revents) while ((i = read(in, b, sizeof b)) > 0) {
			char *q = b;
			while (q < b + i) { struct inotify_event *e = (struct inotify_event *)q; if (e->len && (strstr(e->name, ".ort") || strstr(e->name, ".zu"))) ort(e->name); else if (e->len && !strcmp(e->name, "los.txt")) los(); q += sizeof *e + e->len; }
		}
	}
}
