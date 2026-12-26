// durchlass: ein Weg zu Seiten, die Tor aussperren (Outlook.com und jedes Microsoft-Konto, YouTube), ohne Tor zu verlassen.
//
// Diese Dienste sperren nicht Tor, sondern die Adressen einzelner Ausgaenge. login.live.com laesst nur etwa jeden 25. durch
// (gemessen 2026-12-26: 3 von 84), da hilft "Neuer Kanal fuer diese Seite" (Strg+Umschalt+L) von Hand kaum. Darum steht dieses
// Programm zwischen dem Kaefig des Tor Browsers und Tor. Geht der Browser zu einer der Seiten unten, probiert es mehrere Wege
// durchs Tor-Netz zugleich und nimmt den ersten, den der Dienst durchlaesst. Alles andere reicht es unveraendert weiter.
//
// Was dabei gleich bleibt:
//   - Es geht alles ueber Tor. Dieses Programm hat selbst keinen Weg ins Netz (Firewall: nur Tor), es kennt nur den Socket zu Tor.
//     Faellt es aus, kommt der Browser nirgends hin.
//   - Die Wege wuerfelt Tor, wie immer. Verworfen werden nur die, die der Dienst selbst ablehnt. Kein ExitNodes, kein fremder Proxy.
//   - Der Tor Browser nennt Tor je Webseite einen Namen und einen Zufallswert (Benutzer und Passwort bei SOCKS), Tor gibt jedem
//     Paar einen eigenen Weg. Hier bekommt jedes Paar ebenfalls einen eigenen: zwei Webseiten teilen sich nie einen, und nach
//     Strg+Umschalt+L oder "Neue Identitaet" (neuer Zufallswert) wird neu gesucht.
//   - Was verschluesselt ist, bleibt es: dieses Programm sieht nur, zu welchem Rechner es geht, wie Tor auch.
package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/user"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
)

type dienst struct {
	name     string   // fuer die Leiste
	seite    string   // die Webseite, wie der Tor Browser sie Tor nennt (die Domain in der Adresszeile)
	proben   []string // diese Adressen zeigen, ob der Dienst den Ausgang durchlaesst, die strengste zuerst. Alle muessen gehen
	kekse    string
	nur      string // nur Rechner unter dieser Domain nehmen den gefundenen Weg, leer: alles, was die Webseite laedt
	zugleich int    // so viele Wege auf einmal: wer fast alle sperrt, braucht viele
	gut      func(code int, ort string, rumpf []byte) bool
}

var dienste = []*dienst{
	// Gesperrte Ausgaenge bekommen bei der Anmeldung ein leeres "400 Bad Request", manche andere beim Postfach "500".
	// Lehnt ein Ausgang eine Verbindung ab, nimmt Tor fuer dasselbe Paar still einen anderen. Darum die Anmeldung am Ende noch einmal,
	// und was die Seite sonst laedt (Bilder, Skripte von anderen Rechnern), geht den gewoehnlichen Weg und kann diesen nicht verschieben
	{name: "Outlook", seite: "live.com", proben: []string{"https://login.live.com/", "https://outlook.live.com/owa/", "https://login.live.com/"}, nur: "live.com", zugleich: 16,
		gut: func(code int, _ string, _ []byte) bool { return code >= 200 && code < 400 }},
	// Alles ueber einen Weg: die Videos kommen von googlevideo.com und gelten nur fuer die Adresse, die die Seite geholt hat.
	// Gesperrte Ausgaenge landen auf google.com/sorry (429) oder sollen sich fuer das Video anmelden. SOCS: sonst kommt aus Europa
	// zuerst die Frage nach den Cookies. Gibt es das Video einmal nicht mehr, zaehlt das nicht als Sperre
	{name: "YouTube", seite: "youtube.com", proben: []string{"https://www.youtube.com/watch?v=dQw4w9WgXcQ"}, kekse: "SOCS=CAI", zugleich: 4,
		gut: func(code int, ort string, rumpf []byte) bool {
			return code >= 200 && code < 400 && !strings.Contains(ort, "/sorry/") && !bytes.Contains(rumpf, []byte(`"playabilityStatus":{"status":"LOGIN_REQUIRED"`))
		}},
}

const (
	zeitProbe = 12 * time.Second
	zeitSuche = 60 * time.Second // laenger wartet der Browser nicht (90 s), dann zeigt er, was der Dienst sagt
	hoechst   = 200              // so viele Wege je Suche, mehr waere dem Tor-Netz gegenueber unhoeflich
	ruhe      = 5 * time.Minute  // so lange unbenutzt: Tor koennte den Weg abgebaut haben, also vorher nachsehen
	kennung   = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0"
)

var (
	tor     = "/run/glappa-tor/socks"
	hier    = "/run/durchlass/socks"
	anzeige = "/run/durchlass-stand/stand" // liest /etc/glappa/status
)

// ── Was Tor als Anmeldung bekommt: jedes Paar ein eigener Weg ──
type paar struct{ name, wert string }

func gewuerfelt() paar {
	b := make([]byte, 32)
	if _, err := rand.Read(b); err != nil {
		panic(err)
	}
	return paar{"durchlass-" + hex.EncodeToString(b[:16]), hex.EncodeToString(b[16:])}
}

// anTor oeffnet eine Verbindung zu Tor und meldet sich an. Danach erwartet Tor den Auftrag (wohin)
func anTor(ctx context.Context, p *paar) (*net.UnixConn, error) {
	c, err := (&net.Dialer{}).DialContext(ctx, "unix", tor)
	if err != nil {
		return nil, err
	}
	u := c.(*net.UnixConn)
	u.SetDeadline(time.Now().Add(10 * time.Second))
	gruss, will := []byte{5, 1, 0}, byte(0)
	if p != nil {
		gruss, will = []byte{5, 1, 2}, 2
	}
	b := make([]byte, 2)
	if _, err = u.Write(gruss); err == nil {
		_, err = io.ReadFull(u, b)
	}
	if err == nil && (b[0] != 5 || b[1] != will) {
		err = errors.New("Tor nimmt die Anmeldung nicht")
	}
	if err == nil && p != nil {
		a := append([]byte{1, byte(len(p.name))}, p.name...)
		a = append(append(a, byte(len(p.wert))), p.wert...)
		if _, err = u.Write(a); err == nil {
			_, err = io.ReadFull(u, b)
		}
		if err == nil && b[1] != 0 {
			err = errors.New("Tor nimmt die Anmeldung nicht")
		}
	}
	if err != nil {
		u.Close()
		return nil, err
	}
	u.SetDeadline(time.Time{})
	return u, nil
}

// verbinden: ueber den Weg p zu ziel (host:port), fuer die eigenen Proben
func verbinden(ctx context.Context, p *paar, ziel string) (net.Conn, error) {
	host, port, err := net.SplitHostPort(ziel)
	if err != nil {
		return nil, err
	}
	n, err := strconv.Atoi(port)
	if err != nil {
		return nil, err
	}
	u, err := anTor(ctx, p)
	if err != nil {
		return nil, err
	}
	weg := context.AfterFunc(ctx, func() { u.SetDeadline(time.Unix(1, 0)) })
	defer weg()
	a := append([]byte{5, 1, 0, 3, byte(len(host))}, host...)
	b := make([]byte, 4)
	if _, err = u.Write(append(a, byte(n>>8), byte(n))); err == nil {
		_, err = io.ReadFull(u, b)
	}
	if err == nil && b[1] != 0 {
		err = fmt.Errorf("Tor: %d", b[1])
	}
	if err == nil {
		rest := map[byte]int{1: 4, 4: 16}[b[3]] + 2
		if b[3] == 3 {
			if _, err = io.ReadFull(u, b[:1]); err == nil {
				rest = int(b[0]) + 2
			}
		}
		if err == nil {
			_, err = io.CopyN(io.Discard, u, int64(rest))
		}
	}
	if err != nil {
		u.Close()
		return nil, err
	}
	return u, nil
}

// pruefen: laesst der Dienst den Ausgang dieses Weges durch?
func (d *dienst) pruefen(ctx context.Context, p *paar) bool {
	for _, a := range d.proben {
		if !d.probe(ctx, p, a) {
			return false
		}
	}
	return true
}

func (d *dienst) probe(ctx context.Context, p *paar, adresse string) bool {
	ctx, halt := context.WithTimeout(ctx, zeitProbe)
	defer halt()
	t := &http.Transport{DisableKeepAlives: true, ForceAttemptHTTP2: true,
		DialContext: func(ctx context.Context, _, ziel string) (net.Conn, error) { return verbinden(ctx, p, ziel) }}
	k := &http.Client{Transport: t, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	q, err := http.NewRequestWithContext(ctx, "GET", adresse, nil)
	if err != nil {
		return false
	}
	q.Header.Set("User-Agent", kennung)
	q.Header.Set("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
	q.Header.Set("Accept-Language", "en-US,en;q=0.5")
	if d.kekse != "" {
		q.Header.Set("Cookie", d.kekse)
	}
	r, err := k.Do(q)
	if err != nil {
		return false
	}
	defer r.Body.Close()
	rumpf, _ := io.ReadAll(io.LimitReader(r.Body, 3<<20))
	return ctx.Err() == nil && d.gut(r.StatusCode, r.Header.Get("Location"), rumpf)
}

// suchen probiert zugleich mehrere Wege, bis einer durchkommt. nil: keiner in der Zeit
func (d *dienst) suchen() *paar {
	ctx, halt := context.WithTimeout(context.Background(), zeitSuche)
	defer halt()
	var probiert atomic.Int32
	da := make(chan *paar, d.zugleich)
	var alle sync.WaitGroup
	for range d.zugleich {
		alle.Add(1)
		go func() {
			defer alle.Done()
			for ctx.Err() == nil && probiert.Load() < hoechst {
				p := gewuerfelt()
				proben <- struct{}{}
				gut := d.pruefen(ctx, &p)
				<-proben
				if n := probiert.Add(1); ctx.Err() == nil {
					zeige(fmt.Sprintf("suche einen Weg zu %s (%d probiert)", d.name, n))
				}
				if gut {
					da <- &p
					return
				}
			}
		}()
	}
	fertig := make(chan struct{})
	go func() { alle.Wait(); close(fertig) }()
	select {
	case p := <-da:
		return p
	case <-fertig:
		select {
		case p := <-da:
			return p
		default:
			return nil
		}
	}
}

// ── Der Weg einer Webseite (Name und Zufallswert vom Tor Browser) zu ihrem Dienst ──
type weg struct {
	sync.Mutex
	p       *paar
	zuletzt time.Time
	umsonst time.Time // da war eine Suche vergeblich: die naechsten Sekunden nicht gleich wieder
	offen   int
}

var (
	wege    = map[paar]*weg{}
	wegeZu  sync.Mutex
	proben  = make(chan struct{}, 16) // so viele Wege baut Tor hoechstens zugleich dafuer, ueber alle Suchen (torrc: MaxClientCircuitsPending)
	sucht   = make(chan struct{}, 3)  // so viele Suchen laufen hoechstens zugleich
	leisteZ sync.Mutex
	leisteN int
)

func zeige(t string) {
	leisteZ.Lock()
	defer leisteZ.Unlock()
	leisteN++
	schreibe(t)
}

// zeigeKurz: steht da, bis etwas anderes kommt, laengstens so lange
func zeigeKurz(t string, dauer time.Duration) {
	leisteZ.Lock()
	leisteN++
	n := leisteN
	schreibe(t)
	leisteZ.Unlock()
	time.AfterFunc(dauer, func() {
		leisteZ.Lock()
		defer leisteZ.Unlock()
		if n == leisteN {
			schreibe("")
		}
	})
}

func schreibe(t string) {
	if os.WriteFile(anzeige+".neu", []byte(t+"\n"), 0o644) == nil {
		os.Rename(anzeige+".neu", anzeige)
	}
}

// dienstVon: der Dienst, wenn diese Webseite (p) mit dieser Verbindung (rechner) einen gesuchten Weg braucht, sonst nil
func dienstVon(p *paar, rechner string) *dienst {
	if p == nil {
		return nil
	}
	seite, _, _ := strings.Cut(p.name, ":") // "live.com:0", hinten die Nummer des Behaelters
	for _, d := range dienste {
		if seite == d.seite && (d.nur == "" || rechner == d.nur || strings.HasSuffix(rechner, "."+d.nur)) {
			return d
		}
	}
	return nil
}

func wegVon(p paar) *weg {
	wegeZu.Lock()
	defer wegeZu.Unlock()
	w := wege[p]
	if w == nil {
		for k, v := range wege { // lange nicht benutzte vergessen
			if v.TryLock() {
				if v.offen == 0 && time.Since(v.zuletzt) > time.Hour {
					delete(wege, k)
				}
				v.Unlock()
			}
		}
		w = &weg{zuletzt: time.Now()}
		wege[p] = w
	}
	return w
}

// nehmen: womit sich diese Verbindung bei Tor anmeldet. Beim ersten Mal wird gesucht, alle anderen derselben Seite warten so lange
func (w *weg) nehmen(d *dienst, p *paar) *paar {
	w.Lock()
	defer w.Unlock()
	if w.p != nil && w.offen == 0 && time.Since(w.zuletzt) > ruhe && !d.pruefen(context.Background(), w.p) {
		w.p = nil
	}
	if w.p == nil && time.Since(w.umsonst) > 20*time.Second {
		sucht <- struct{}{}
		zeige("suche einen Weg zu " + d.name)
		w.p = d.suchen()
		<-sucht
		if w.p == nil {
			w.umsonst = time.Now()
			zeigeKurz(d.name+" sperrt gerade alle Wege, Strg+Umschalt+L sucht weiter", 30*time.Second)
		} else {
			zeigeKurz("Weg zu "+d.name+" gefunden", 8*time.Second)
		}
	}
	w.zuletzt = time.Now()
	w.offen++
	if w.p == nil {
		return p // keiner gefunden: den Weg, den der Tor Browser wollte. Dann zeigt er, was der Dienst dazu sagt
	}
	return w.p
}

func (w *weg) zurueck() {
	w.Lock()
	w.offen--
	w.zuletzt = time.Now()
	w.Unlock()
}

// ── Eine Verbindung vom Tor Browser ──
func bedienen(c *net.UnixConn) {
	defer c.Close()
	c.SetDeadline(time.Now().Add(30 * time.Second))
	b := make([]byte, 262)
	lies := func(n int) []byte {
		if _, err := io.ReadFull(c, b[:n]); err != nil {
			return nil
		}
		return b[:n]
	}
	k := lies(2)
	if k == nil || k[0] != 5 {
		return
	}
	arten := lies(int(k[1]))
	var p *paar
	switch {
	case bytes.IndexByte(arten, 2) >= 0:
		c.Write([]byte{5, 2})
		if k = lies(2); k == nil || k[0] != 1 {
			return
		}
		name := string(lies(int(k[1])))
		if k = lies(1); k == nil {
			return
		}
		p = &paar{name, string(lies(int(k[0])))}
		c.Write([]byte{1, 0})
	case bytes.IndexByte(arten, 0) >= 0:
		c.Write([]byte{5, 0})
	default:
		c.Write([]byte{5, 0xff})
		return
	}
	k = lies(4)
	if k == nil || k[0] != 5 {
		return
	}
	auftrag := append([]byte{}, k...)
	n := map[byte]int{1: 4, 4: 16}[k[3]]
	if k[3] == 3 {
		if k = lies(1); k == nil {
			return
		}
		auftrag, n = append(auftrag, k[0]), int(k[0])
	}
	if n == 0 {
		return
	}
	if k = lies(n + 2); k == nil {
		return
	}
	auftrag = append(auftrag, k...)
	rechner := ""
	if auftrag[3] == 3 {
		rechner = strings.ToLower(string(k[:n]))
	}
	c.SetDeadline(time.Time{})

	if d := dienstVon(p, rechner); d != nil {
		w := wegVon(*p)
		p = w.nehmen(d, p)
		defer w.zurueck()
	}
	t, err := anTor(context.Background(), p)
	if err != nil {
		c.Write([]byte{5, 1, 0, 1, 0, 0, 0, 0, 0, 0})
		return
	}
	defer t.Close()
	if _, err = t.Write(auftrag); err != nil {
		return
	}
	// ab hier spricht der Browser mit Tor selbst, auch dessen Antwort auf den Auftrag kommt unveraendert an
	var beide sync.WaitGroup
	beide.Add(2)
	pumpe := func(nach, von *net.UnixConn) {
		defer beide.Done()
		io.Copy(nach, von)
		nach.CloseWrite()
		von.CloseRead()
	}
	go pumpe(t, c)
	go pumpe(c, t)
	beide.Wait()
}

// ── Start als root (inittab): Ordner anlegen, lauschen, dann nur noch der Benutzer durchlass ──
func main() {
	fehler := func(err error) {
		if err != nil {
			fmt.Fprintln(os.Stderr, "durchlass:", err)
			time.Sleep(time.Second) // init startet es wieder
			os.Exit(1)
		}
	}
	if len(os.Args) == 4 { // zum Testen: durchlass TOR-SOCKET EIGENER-SOCKET ANZEIGE, ohne root
		tor, hier, anzeige = os.Args[1], os.Args[2], os.Args[3]
	}
	os.Remove(hier)
	var uid, gid int
	if os.Getuid() == 0 {
		u, err := user.Lookup("durchlass")
		fehler(err)
		uid, _ = strconv.Atoi(u.Uid)
		gid, _ = strconv.Atoi(u.Gid)
		for _, o := range []string{hier, anzeige} {
			o = o[:strings.LastIndexByte(o, '/')]
			fehler(os.MkdirAll(o, 0o755))
			fehler(os.Chown(o, uid, gid))
		}
	}
	l, err := net.ListenUnix("unix", &net.UnixAddr{Name: hier, Net: "unix"})
	fehler(err)
	fehler(os.Chmod(hier, 0o666)) // der Browser laeuft als user
	if uid != 0 {
		fehler(syscall.Setgroups(nil))
		fehler(syscall.Setgid(gid))
		fehler(syscall.Setuid(uid))
	}
	schreibe("")
	for {
		c, err := l.AcceptUnix()
		if err != nil {
			time.Sleep(100 * time.Millisecond)
			continue
		}
		go bedienen(c)
	}
}
