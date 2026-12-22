// Der Weg ins Netz, den der Router (init) einer VM gibt, wenn das Hilfsprogramm (tools/vmturbo.py, tor_router) einen waehlt:
//
//	direkt  wie ohne Router (nur zusammen mit "lesen")
//	tor     alles ueber Tor, auf Wunsch mit Ausgang in einem Land
//	proxy   alles ueber einen eigenen Proxy (SOCKS5 oder HTTP), DNS darin ueber HTTPS
//	vpn     alles ueber ein eigenes VPN (WireGuard)
//	falsch  gar nicht hinaus: DNS, HTTP, HTTPS, SMTP bekommen eine erfundene Antwort, damit ein Programm trotzdem weitermacht
//
// lesen: HTTPS mitlesen. Das Zertifikat dafuer entsteht hier bei jedem Start neu, sein Schluessel verlaesst diese VM nie. Das
// Hilfsprogramm bekommt nur das Zertifikat und legt es in das Windows dieses einen Laufs. Wer ein fremdes Zertifikat ablehnt
// (fest eingebaute Pruefung), dessen Verbindung geht beim naechsten Mal ungelesen durch, damit das Programm weiterlaeuft.
//
// Einstellungen: JSON in fw_cfg (opt/glappa/weg). Meldungen: "WEG BEREIT", "WEG FEHLER ..." auf der ersten seriellen
// Schnittstelle; auf der zweiten je Zeile ein JSON: ca (Zertifikat), web (eine Anfrage), key (fuer Wireshark), pin, ausgang.
package main

import (
	"bufio"
	"bytes"
	"compress/gzip"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/base64"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
	"unicode/utf8"
)

const (
	einstellungen = "/sys/firmware/qemu_fw_cfg/by_name/opt/glappa/weg/raw"
	tcpPort       = 9041
	dnsPort       = 9054
	qemuDNS       = "10.99.0.3:53"
	grenze        = 6000 // so viele Anfragen kommen hoechstens ins Protokoll
)

var ein struct {
	Modus string `json:"modus"`
	Land  string `json:"land"`
	Lesen bool   `json:"lesen"`
	Proxy string `json:"proxy"`
	Vpn   string `json:"vpn"`
}

func sag(f string, a ...any) { fmt.Printf(f+"\n", a...) }
func ende(f string, a ...any) {
	sag("WEG FEHLER "+f, a...)
	time.Sleep(3 * time.Second)
	exec.Command("poweroff", "-f").Run()
	select {}
}

// ── Protokoll auf der zweiten seriellen Schnittstelle ──
var (
	draht   *os.File
	drahtMu sync.Mutex
	zahl    atomic.Int64
)

func melde(x map[string]any) {
	b, err := json.Marshal(x)
	if err != nil || draht == nil {
		return
	}
	drahtMu.Lock()
	draht.Write(append(b, '\n'))
	drahtMu.Unlock()
}

type schluessel struct{}

func (schluessel) Write(b []byte) (int, error) {
	if zahl.Load() < grenze {
		melde(map[string]any{"t": "key", "z": strings.TrimSpace(string(b))})
	}
	return len(b), nil
}

func lauf(name string, a ...string) error {
	b, err := exec.Command(name, a...).CombinedOutput()
	if err != nil {
		return fmt.Errorf("%s %s: %v %s", name, strings.Join(a, " "), err, strings.TrimSpace(string(b)))
	}
	return nil
}

func main() {
	if len(os.Args) < 3 {
		ende("Aufruf: glappa-weg <lan> <wan>")
	}
	lan, wan := os.Args[1], os.Args[2]
	draht, _ = os.OpenFile("/dev/ttyS1", os.O_WRONLY, 0)
	b, err := os.ReadFile(einstellungen)
	if err == nil {
		err = json.Unmarshal(b, &ein)
	}
	if err != nil {
		ende("Einstellungen: %v", err)
	}
	if ein.Lesen || ein.Modus == "falsch" {
		caBauen()
	}
	aus, extra := wan, "" // die Karte, ueber die es hinausgeht, und was auf wan sonst noch darf
	switch ein.Modus {
	case "direkt":
		waehle = direkt
		dns = weiterUDP(qemuDNS)
		extra = "oifname \"" + wan + "\" ip daddr 10.99.0.3 udp dport 53 accept\n"
	case "tor":
		waehle = ueberSocks("127.0.0.1:9050", nil)
		tor()
	case "proxy":
		u, err := url.Parse(ein.Proxy)
		if err != nil || u.Host == "" {
			ende("Die Adresse des Proxys stimmt nicht.")
		}
		ip := aufloesen(u.Hostname())
		if ip == "" {
			ende("Den Proxy %s gibt es nicht (DNS).", u.Hostname())
		}
		port := u.Port()
		if port == "" {
			port = map[string]string{"http": "8080"}[u.Scheme]
			if port == "" {
				port = "1080"
			}
		}
		if u.Scheme == "http" {
			waehle = ueberHTTP(net.JoinHostPort(ip, port), u.User)
		} else {
			waehle = ueberSocks(net.JoinHostPort(ip, port), u.User)
		}
		dns = ueberDoH
		extra = "oifname \"" + wan + "\" ip daddr " + ip + " tcp dport " + port + " accept\noifname \"" + wan + "\" drop\n"
	case "vpn":
		waehle = direkt
		var endpunkt, server string
		if endpunkt, server, err = wireguard(wan); err != nil {
			ende("VPN: %v", err)
		}
		dns = weiterUDP(net.JoinHostPort(server, "53"))
		h, p, _ := net.SplitHostPort(endpunkt)
		extra = "oifname \"" + wan + "\" ip daddr " + h + " udp dport " + p + " accept\noifname \"" + wan + "\" drop\n"
		aus = "wg0"
	case "falsch":
		dns = falschDNS
		extra = "oifname \"" + wan + "\" drop\n"
	default:
		ende("Den Weg %q gibt es nicht.", ein.Modus)
	}
	if err := mauer(lan, wan, aus, extra); err != nil {
		ende("Firewall: %v", err)
	}
	for _, p := range []string{"ipv4/ip_forward", "ipv6/conf/all/forwarding"} { // jetzt erst: auch was die Firewall abweist, geht hier durch
		os.WriteFile("/proc/sys/net/"+p, []byte("1"), 0o644)
	}
	go lauscheTCP()
	if ein.Modus != "tor" {
		go lauscheDNS()
		go lauscheDNSTCP()
	}
	go bereit()
	select {}
}

// Die Firewall des Routers fuer diesen Weg. Fuer Tor ohne Mitlesen bleibt es bei torweg.nft (TransPort)
func mauer(lan, wan, aus, extra string) error {
	if ein.Modus == "tor" {
		b, err := os.ReadFile("/etc/glappa/torweg.nft")
		if err != nil {
			return err
		}
		t := strings.NewReplacer("@LAN@", lan, "@WAN@", wan).Replace(string(b))
		if ein.Lesen {
			t = strings.ReplaceAll(t, ":9040", ":9041")
			t = strings.ReplaceAll(t, "tcp dport 9040", "tcp dport 9041")
		}
		return nft(t)
	}
	tcp, weiter := "", ""
	if ein.Lesen || ein.Modus == "proxy" || ein.Modus == "falsch" {
		tcp = "iifname \"" + lan + "\" meta nfproto ipv4 meta l4proto tcp redirect to :9041\n"
	}
	if ein.Modus == "direkt" || ein.Modus == "vpn" { // UDP geht durch, QUIC (HTTP/3) nicht: dann nimmt der Browser TCP, und das laesst sich lesen
		if ein.Lesen {
			weiter = "iifname \"" + lan + "\" udp dport 443 reject\n"
		}
		weiter += "iifname \"" + lan + "\" oifname \"" + aus + "\" tcp flags syn tcp option maxseg size set rt mtu\n"
		weiter += "iifname \"" + lan + "\" oifname \"" + aus + "\" meta nfproto ipv4 accept\n"
	}
	return nft(`table inet weg {
	chain umlenken {
		type nat hook prerouting priority dstnat; policy accept;
		iifname "` + lan + `" udp dport 53 redirect to :9054
		iifname "` + lan + `" tcp dport 53 redirect to :9054
		` + tcp + `
	}
	chain nachher {
		type nat hook postrouting priority srcnat; policy accept;
		oifname "` + aus + `" masquerade
	}
	chain herein {
		type filter hook input priority filter; policy drop;
		iif lo accept
		ct state established,related accept
		iifname "` + lan + `" tcp dport { 9041, 9054 } accept
		iifname "` + lan + `" udp dport { 67, 9054 } accept
		iifname "` + lan + `" icmp type echo-request accept
		iifname "` + lan + `" icmpv6 type { nd-neighbor-solicit, nd-neighbor-advert, nd-router-solicit, echo-request } accept
		iifname "` + lan + `" meta l4proto tcp reject with tcp reset
		iifname "` + lan + `" reject
	}
	chain weiter {
		type filter hook forward priority filter; policy drop;
		ct state established,related accept
		oifname "` + wan + `" ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16, 224.0.0.0/3 } reject
		` + weiter + `
		iifname "` + lan + `" meta l4proto tcp reject with tcp reset
		iifname "` + lan + `" reject
	}
	chain hinaus {
		type filter hook output priority filter; policy accept;
		oifname "` + wan + `" udp dport 67 accept
		ct state established,related accept
		` + extra + `
		oifname "` + wan + `" ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16, 224.0.0.0/3 } drop
		oifname "` + wan + `" meta nfproto ipv6 drop
	}
}
`)
}

func nft(t string) error {
	c := exec.Command("nft", "-f", "-")
	c.Stdin = strings.NewReader(t)
	b, err := c.CombinedOutput()
	if err != nil {
		return fmt.Errorf("%v %s", err, strings.TrimSpace(string(b)))
	}
	return nil
}

func tor() {
	t, err := os.ReadFile("/etc/tor/torrc")
	if err != nil {
		ende("torrc: %v", err)
	}
	s := strings.Replace(string(t), "SocksPort 0", "SocksPort 127.0.0.1:9050", 1)
	if len(ein.Land) == 2 { // nur Ausgaenge in diesem Land
		s += "\nExitNodes {" + strings.ToLower(ein.Land) + "}\nStrictNodes 1\nGeoIPExcludeUnknown 1\n"
	}
	if err := os.WriteFile("/run/torrc", []byte(s), 0o644); err != nil {
		ende("torrc: %v", err)
	}
	c := exec.Command("tor", "-f", "/run/torrc")
	c.Stdout, c.Stderr = os.Stdout, os.Stderr
	if err := c.Start(); err != nil {
		ende("Tor: %v", err)
	}
	go func() { c.Wait(); sag("TORWEG FEHLER Tor ist beendet"); ende("Tor ist beendet.") }()
}

func aufloesen(host string) string {
	if ip := net.ParseIP(host); ip != nil {
		return host
	}
	l, _ := net.LookupIP(host)
	for _, ip := range l {
		if v := ip.To4(); v != nil {
			return v.String()
		}
	}
	return ""
}

// WireGuard aus der Konfiguration des Anbieters. Liefert Endpunkt (IP:Port) und DNS-Server im Tunnel
func wireguard(wan string) (string, string, error) {
	var conf strings.Builder
	var adressen, netze []string
	server, endpunkt, mtu, teil := "1.1.1.1", "", "1420", ""
	for _, z := range strings.Split(strings.ReplaceAll(ein.Vpn, "\r", ""), "\n") {
		if i := strings.IndexAny(z, "#;"); i >= 0 {
			z = z[:i]
		}
		z = strings.TrimSpace(z)
		if z == "" {
			continue
		}
		if z[0] == '[' {
			teil = strings.ToLower(z)
			conf.WriteString(z + "\n")
			continue
		}
		k, v, ok := strings.Cut(z, "=")
		if !ok {
			continue
		}
		k, v = strings.ToLower(strings.TrimSpace(k)), strings.TrimSpace(v)
		switch k {
		case "address":
			for _, a := range strings.Split(v, ",") {
				if a = strings.TrimSpace(a); !strings.Contains(a, ":") {
					adressen = append(adressen, a)
				}
			}
		case "dns":
			for _, a := range strings.Split(v, ",") {
				if ip := net.ParseIP(strings.TrimSpace(a)); ip != nil && ip.To4() != nil {
					server = ip.String()
					break
				}
			}
		case "mtu":
			if n, err := strconv.Atoi(v); err == nil && n >= 576 && n <= 1500 {
				mtu = v
			}
		case "endpoint":
			h, p, err := net.SplitHostPort(v)
			if err != nil {
				return "", "", errors.New("Endpoint stimmt nicht")
			}
			ip := aufloesen(strings.Trim(h, "[]"))
			if ip == "" || strings.Contains(ip, ":") {
				return "", "", fmt.Errorf("den Server %s gibt es nicht (DNS)", h)
			}
			endpunkt = net.JoinHostPort(ip, p)
			conf.WriteString("Endpoint = " + endpunkt + "\n")
		case "allowedips":
			for _, a := range strings.Split(v, ",") {
				if a = strings.TrimSpace(a); a != "" && !strings.Contains(a, ":") {
					netze = append(netze, a)
				}
			}
			if len(netze) > 0 {
				conf.WriteString("AllowedIPs = " + strings.Join(netze, ", ") + "\n")
			}
		case "privatekey", "listenport", "publickey", "presharedkey", "persistentkeepalive":
			conf.WriteString(k + " = " + v + "\n")
		}
	}
	if teil != "[peer]" || endpunkt == "" || len(adressen) == 0 {
		return "", "", errors.New("in der Konfiguration fehlt etwas (Address, Endpoint)")
	}
	if err := os.WriteFile("/run/wg.conf", []byte(conf.String()), 0o600); err != nil {
		return "", "", err
	}
	exec.Command("modprobe", "-q", "wireguard").Run()
	if err := lauf("ip", "link", "add", "wg0", "type", "wireguard"); err != nil {
		return "", "", err
	}
	if err := lauf("wg", "setconf", "wg0", "/run/wg.conf"); err != nil {
		return "", "", err
	}
	os.Remove("/run/wg.conf")
	for _, a := range adressen {
		if err := lauf("ip", "addr", "add", a, "dev", "wg0"); err != nil {
			return "", "", err
		}
	}
	if err := lauf("ip", "link", "set", "wg0", "mtu", mtu, "up"); err != nil {
		return "", "", err
	}
	h, _, _ := net.SplitHostPort(endpunkt)
	lauf("ip", "route", "add", h+"/32", "via", "10.99.0.2", "dev", wan)
	for _, n := range netze {
		l := []string{n}
		if n == "0.0.0.0/0" {
			l = []string{"0.0.0.0/1", "128.0.0.0/1"}
		}
		for _, x := range l {
			lauf("ip", "route", "replace", x, "dev", "wg0")
		}
	}
	return endpunkt, server, nil
}

// Steht der Weg? Einmal hindurch fragen, wo er herauskommt (Cloudflare sagt Adresse und Land)
func bereit() {
	if ein.Modus == "falsch" || ein.Modus == "direkt" {
		sag("WEG BEREIT")
		return
	}
	var err error
	frist := time.Now().Add(map[string]time.Duration{"tor": 150 * time.Second}[ein.Modus] + 25*time.Second)
	for time.Now().Before(frist) {
		for _, h := range []string{"1.1.1.1", "1.0.0.1"} {
			var ip, land string
			if ip, land, err = ausgang(h); err == nil {
				melde(map[string]any{"t": "ausgang", "ip": ip, "land": land})
				sag("WEG BEREIT")
				return
			}
			for _, e := range []error{errFalsch, errAnmeldung} {
				if errors.Is(err, e) {
					ende("Der Proxy lässt uns nicht: %v", e)
				}
			}
		}
		time.Sleep(time.Second)
	}
	if ein.Modus == "tor" { // Tor steht vielleicht, nur diese Auskunft nicht: das Hilfsprogramm sieht "Bootstrapped 100%"
		return
	}
	for { // nur der Kern der Meldung
		e := errors.Unwrap(err)
		if e == nil {
			break
		}
		err = e
	}
	ende("%s: %v", map[string]string{"proxy": "Der Proxy antwortet nicht", "vpn": "Das VPN antwortet nicht"}[ein.Modus], err)
}

func ausgang(h string) (string, string, error) {
	c := http.Client{Timeout: 12 * time.Second, Transport: &http.Transport{DialTLS: func(_, adr string) (net.Conn, error) {
		r, err := waehle(adr)
		if err != nil {
			return nil, err
		}
		t := tls.Client(r, &tls.Config{ServerName: h})
		t.SetDeadline(time.Now().Add(12 * time.Second))
		return t, t.Handshake()
	}, DisableKeepAlives: true}}
	r, err := c.Get("https://" + h + "/cdn-cgi/trace")
	if err != nil {
		return "", "", err
	}
	defer r.Body.Close()
	b, _ := io.ReadAll(io.LimitReader(r.Body, 4096))
	m := map[string]string{}
	for _, z := range strings.Split(string(b), "\n") {
		k, v, _ := strings.Cut(z, "=")
		m[k] = v
	}
	if m["ip"] == "" {
		return "", "", errors.New("keine Antwort")
	}
	return m["ip"], m["loc"], nil
}

// ── Hinaus: wie eine Verbindung zu ip:port zustande kommt ──
var waehle func(ziel string) (net.Conn, error)

func direkt(ziel string) (net.Conn, error) { return net.DialTimeout("tcp4", ziel, 15*time.Second) }

func ueberSocks(proxy string, wer *url.Userinfo) func(string) (net.Conn, error) {
	return func(ziel string) (net.Conn, error) {
		c, err := net.DialTimeout("tcp4", proxy, 15*time.Second)
		if err != nil {
			return nil, err
		}
		c.SetDeadline(time.Now().Add(45 * time.Second))
		if err := socks(c, ziel, wer); err != nil {
			c.Close()
			return nil, err
		}
		c.SetDeadline(time.Time{})
		return c, nil
	}
}

func socks(c net.Conn, ziel string, wer *url.Userinfo) error {
	art := []byte{5, 1, 0}
	if wer != nil {
		art = []byte{5, 2, 0, 2}
	}
	c.Write(art)
	b := make([]byte, 262)
	if _, err := io.ReadFull(c, b[:2]); err != nil {
		return err
	}
	if b[1] == 2 && wer != nil {
		p, _ := wer.Password()
		n := wer.Username()
		if len(n) > 255 || len(p) > 255 {
			return errors.New("Name oder Passwort des Proxys zu lang")
		}
		c.Write(append(append(append([]byte{1, byte(len(n))}, n...), byte(len(p))), p...))
		if _, err := io.ReadFull(c, b[:2]); err != nil {
			return err
		}
		if b[1] != 0 {
			return errFalsch
		}
	} else if b[1] != 0 {
		return errAnmeldung
	}
	h, p, _ := net.SplitHostPort(ziel)
	n, _ := strconv.Atoi(p)
	c.Write(append(append([]byte{5, 1, 0, 1}, net.ParseIP(h).To4()...), byte(n>>8), byte(n)))
	if _, err := io.ReadFull(c, b[:4]); err != nil {
		return err
	}
	if b[1] != 0 {
		return fmt.Errorf("SOCKS-Fehler %d", b[1])
	}
	l := 4
	if b[3] == 4 {
		l = 16
	} else if b[3] == 3 {
		if _, err := io.ReadFull(c, b[:1]); err != nil {
			return err
		}
		l = int(b[0])
	}
	_, err := io.ReadFull(c, b[:l+2])
	return err
}

// Daran aendert auch ein zweiter Versuch nichts
var errFalsch, errAnmeldung = errors.New("Name oder Passwort stimmt nicht"), errors.New("er verlangt Name und Passwort")

type gepuffert struct {
	net.Conn
	r *bufio.Reader
}

func (g gepuffert) Read(b []byte) (int, error) { return g.r.Read(b) }

func ueberHTTP(proxy string, wer *url.Userinfo) func(string) (net.Conn, error) {
	return func(ziel string) (net.Conn, error) {
		c, err := net.DialTimeout("tcp4", proxy, 15*time.Second)
		if err != nil {
			return nil, err
		}
		c.SetDeadline(time.Now().Add(45 * time.Second))
		s := "CONNECT " + ziel + " HTTP/1.1\r\nHost: " + ziel + "\r\n"
		if wer != nil {
			p, _ := wer.Password()
			s += "Proxy-Authorization: Basic " + base64.StdEncoding.EncodeToString([]byte(wer.Username()+":"+p)) + "\r\n"
		}
		io.WriteString(c, s+"\r\n")
		br := bufio.NewReader(c)
		r, err := http.ReadResponse(br, &http.Request{Method: "CONNECT"})
		if err == nil && r.StatusCode == 407 {
			err = errFalsch
		} else if err == nil && r.StatusCode/100 != 2 {
			err = errors.New("der Proxy sagt " + r.Status)
		}
		if err != nil {
			c.Close()
			return nil, err
		}
		c.SetDeadline(time.Time{})
		return gepuffert{c, br}, nil
	}
}

// ── DNS ──
var dns func(frage []byte) []byte

// Name und Typ der (ersten) Frage, und wo sie aufhoert
func dnsFrage(b []byte) (string, uint16, int) {
	if len(b) < 17 || binary.BigEndian.Uint16(b[4:]) != 1 {
		return "", 0, 0
	}
	var n []string
	i := 12
	for i < len(b) && b[i] != 0 {
		l := int(b[i])
		if l > 63 || i+1+l >= len(b) {
			return "", 0, 0
		}
		n = append(n, string(b[i+1:i+1+l]))
		i += 1 + l
	}
	if i+5 > len(b) {
		return "", 0, 0
	}
	return strings.ToLower(strings.Join(n, ".")), binary.BigEndian.Uint16(b[i+1:]), i + 5
}

func dnsAntwort(frage []byte, ende int, daten ...[]byte) []byte {
	a := append([]byte{}, frage[:ende]...)
	a[2], a[3] = 0x81, 0x80
	binary.BigEndian.PutUint16(a[6:], uint16(len(daten)))
	binary.BigEndian.PutUint32(a[8:], 0)
	for _, d := range daten {
		a = append(a, 0xc0, 12, 0, 1, 0, 1, 0, 0, 0, 60, 0, byte(len(d)))
		a = append(a, d...)
	}
	return a
}

// IPv6 gibt es auf diesen Wegen nicht, und in HTTPS-Eintraegen (Typ 65) stehen die Schluessel, mit denen ein Browser den Namen
// der Seite verschluesselt: beides leer beantworten
func dnsEinfach(b []byte) []byte {
	_, typ, i := dnsFrage(b)
	if i == 0 {
		return nil
	}
	if typ == 28 || typ == 65 || typ == 64 {
		return dnsAntwort(b, i)
	}
	return dns(b)
}

func weiterUDP(server string) func([]byte) []byte {
	return func(b []byte) []byte {
		c, err := net.DialTimeout("udp4", server, 5*time.Second)
		if err != nil {
			return nil
		}
		defer c.Close()
		for range 2 {
			c.SetDeadline(time.Now().Add(4 * time.Second))
			c.Write(b)
			p := make([]byte, 4096)
			if n, err := c.Read(p); err == nil {
				return p[:n]
			}
		}
		return nil
	}
}

var doh = &http.Client{Timeout: 20 * time.Second, Transport: &http.Transport{DialTLS: func(_, adr string) (net.Conn, error) {
	r, err := waehle(adr)
	if err != nil {
		return nil, err
	}
	h, _, _ := net.SplitHostPort(adr)
	t := tls.Client(r, &tls.Config{ServerName: h})
	t.SetDeadline(time.Now().Add(15 * time.Second))
	err = t.Handshake()
	t.SetDeadline(time.Time{})
	return t, err
}, MaxIdleConns: 4, IdleConnTimeout: 30 * time.Second}}

func ueberDoH(b []byte) []byte {
	for _, h := range []string{"1.1.1.1", "9.9.9.9"} {
		r, err := doh.Post("https://"+h+"/dns-query", "application/dns-message", bytes.NewReader(b))
		if err != nil {
			continue
		}
		p, err := io.ReadAll(io.LimitReader(r.Body, 65535))
		r.Body.Close()
		if err == nil && r.StatusCode == 200 && len(p) >= 12 {
			copy(p, b[:2])
			return p
		}
	}
	return nil
}

// Erfundene Adressen fuer das vorgetaeuschte Netz: aus den Netzen, die fuer Beispiele reserviert sind (RFC 5737). So steht im
// Bericht nie eine echte fremde Adresse, mit der gar niemand sprach
var (
	falschMu  sync.Mutex
	falschIP  = map[string][]byte{}
	falschVon = map[string]string{}
)

func falschDNS(b []byte) []byte {
	name, typ, i := dnsFrage(b)
	if typ != 1 {
		return dnsAntwort(b, i)
	}
	if name == "dns.msftncsi.com" { // daran merkt Windows, ob es online ist
		return dnsAntwort(b, i, []byte{131, 107, 255, 255})
	}
	falschMu.Lock()
	defer falschMu.Unlock()
	ip := falschIP[name]
	if ip == nil {
		n := len(falschIP) % 750
		ip = append([]byte{}, [][]byte{{203, 0, 113}, {198, 51, 100}, {192, 0, 2}}[n/250]...)
		ip = append(ip, byte(n%250+2))
		falschIP[name] = ip
		falschVon[net.IP(ip).String()] = name
	}
	return dnsAntwort(b, i, ip)
}

func lauscheDNS() {
	c, err := net.ListenPacket("udp4", fmt.Sprintf(":%d", dnsPort))
	if err != nil {
		ende("DNS: %v", err)
	}
	for {
		b := make([]byte, 2048)
		n, von, err := c.ReadFrom(b)
		if err != nil {
			continue
		}
		go func() {
			if a := dnsEinfach(b[:n]); a != nil {
				if len(a) > 1232 { // zu gross fuer ein Paket: nochmal ueber TCP fragen
					if _, _, i := dnsFrage(a); i > 0 {
						a = dnsAntwort(b[:n], i)
						a[2] |= 2
					}
				}
				c.WriteTo(a, von)
			}
		}()
	}
}

func lauscheDNSTCP() {
	l, err := net.Listen("tcp4", fmt.Sprintf(":%d", dnsPort))
	if err != nil {
		return
	}
	for {
		c, err := l.Accept()
		if err != nil {
			continue
		}
		go func() {
			defer c.Close()
			for {
				c.SetDeadline(time.Now().Add(20 * time.Second))
				k := make([]byte, 2)
				if _, err := io.ReadFull(c, k); err != nil {
					return
				}
				b := make([]byte, binary.BigEndian.Uint16(k))
				if _, err := io.ReadFull(c, b); err != nil {
					return
				}
				a := dnsEinfach(b)
				if a == nil {
					return
				}
				c.Write(append(binary.BigEndian.AppendUint16(nil, uint16(len(a))), a...))
			}
		}()
	}
}

// ── TCP der VM ──
func lauscheTCP() {
	l, err := net.Listen("tcp4", fmt.Sprintf(":%d", tcpPort))
	if err != nil {
		ende("Anschluss: %v", err)
	}
	for {
		c, err := l.Accept()
		if err != nil {
			continue
		}
		go func() {
			defer c.Close()
			if z := wohin(c.(*net.TCPConn)); z != "" {
				if ein.Modus == "falsch" {
					falsch(c, z)
				} else {
					verbinde(c, z)
				}
			}
		}()
	}
}

// Wohin die VM eigentlich wollte, bevor die Firewall die Verbindung hierher lenkte (SO_ORIGINAL_DST)
func wohin(c *net.TCPConn) string {
	z := ""
	if r, err := c.SyscallConn(); err == nil {
		r.Control(func(fd uintptr) {
			if a, err := syscall.GetsockoptIPv6Mreq(int(fd), syscall.IPPROTO_IP, 80); err == nil {
				b := a.Multiaddr
				z = fmt.Sprintf("%d.%d.%d.%d:%d", b[4], b[5], b[6], b[7], int(b[2])<<8|int(b[3]))
			}
		})
	}
	return z
}

func rohr(a, b net.Conn) {
	var w sync.WaitGroup
	w.Add(2)
	kopiere := func(ziel, von net.Conn) {
		defer w.Done()
		io.Copy(ziel, von)
		if t, ok := ziel.(interface{ CloseWrite() error }); ok {
			t.CloseWrite()
		} else {
			ziel.Close()
		}
	}
	go kopiere(a, b)
	go kopiere(b, a)
	w.Wait()
}

var (
	durchMu sync.Mutex
	durch   = map[string]*urteil{} // Seite und Programm (an seinem TLS-Hallo erkannt) -> nimmt es unser Zertifikat?
)

// Wie ein Programm zu unserem Zertifikat fuer eine Seite steht. Lehnt es ausdruecklich ab, geht das naechste Mal ungelesen durch. Legt
// es nur wortlos auf, zaehlt das erst beim zweiten Mal mit Abstand: Chrome macht auf Vorrat Verbindungen auf und wirft sie beim Start
// wieder weg, danach blieb die Seite sonst ungelesen. Je Programm fuer sich: lehnt Windows ab, sagt das nichts ueber ein anderes
type urteil struct {
	nein  int
	ja    bool
	zuvor time.Time
}

// Der Handschlag ging nicht. true: jetzt (gerade eben) gilt es als abgelehnt
func (u *urteil) abgelehnt(err error) bool {
	war := u.nein > 1
	if t := err.Error(); strings.Contains(t, "remote error") || strings.Contains(t, "bad record") { // "bad record": so lehnt OpenSSL ab
		u.nein = 2
	} else if !u.ja && time.Since(u.zuvor) > 1500*time.Millisecond {
		u.nein++
		u.zuvor = time.Now()
	}
	return u.nein > 1 && !war
}

func verbinde(c net.Conn, ziel string) {
	aus, err := waehle(ziel)
	if err != nil {
		if t, ok := c.(*net.TCPConn); ok {
			t.SetLinger(0) // abgelehnt sieht fuer das Programm auch hier wie abgelehnt aus
		}
		return
	}
	defer aus.Close()
	if !ein.Lesen {
		rohr(c, aus)
		return
	}
	// Spricht zuerst die VM (HTTP, TLS) oder der Server (SMTP, FTP, SSH)? Kommt von der VM kurz nichts, geht alles ungelesen durch
	br := bufio.NewReaderSize(c, 32<<10)
	_, port, _ := net.SplitHostPort(ziel)
	warte := 800 * time.Millisecond
	if port == "443" || port == "80" {
		warte = 20 * time.Second
	}
	c.SetReadDeadline(time.Now().Add(warte))
	kopf, err := br.Peek(3)
	c.SetReadDeadline(time.Time{})
	k := gepuffert{c, br}
	if err != nil && len(kopf) == 0 {
		if n, ok := err.(net.Error); ok && n.Timeout() {
			rohr(k, aus)
		}
		return
	}
	if len(kopf) < 3 || kopf[0] != 0x16 || kopf[1] != 3 {
		rohr(k, aus) // unverschluesselt: das steht alles schon im Mitschnitt des Hilfsprogramms
		return
	}
	name, protos, art, ok := hallo(br, c)
	schl := name + "|" + art
	if name == "" {
		schl = ziel + "|" + art
	}
	durchMu.Lock()
	u := durch[schl]
	if u == nil {
		u = &urteil{}
		durch[schl] = u
	}
	nein := u.nein > 1
	durchMu.Unlock()
	if !ok || nein {
		rohr(k, aus)
		return
	}
	// Erst zum Server: sein Zertifikat ist das Vorbild fuer unseres
	var ohne []string
	for _, p := range protos {
		if p != "h2" && p != "h3" {
			ohne = append(ohne, p)
		}
	}
	if len(ohne) == 0 { // nur HTTP/2 (gRPC): das liest hier keiner mit, sonst HTTP/1.1
		ohne = protos
	}
	s := tls.Client(aus, &tls.Config{ServerName: name, InsecureSkipVerify: true, NextProtos: ohne, MinVersion: tls.VersionTLS10, CipherSuites: alleVerfahren(),
		Renegotiation: tls.RenegotiateFreelyAsClient})
	aus.SetDeadline(time.Now().Add(20 * time.Second))
	if err := s.Handshake(); err != nil { // etwas, das wir nicht koennen: von vorn, ungelesen
		aus.Close()
		if aus, err = waehle(ziel); err == nil {
			rohr(k, aus)
			aus.Close()
		}
		return
	}
	aus.SetDeadline(time.Time{})
	st := s.ConnectionState()
	zert := pruefen(st, name)
	proto := st.NegotiatedProtocol
	h := &tls.Config{Certificates: []tls.Certificate{blatt(name, ziel, st.PeerCertificates[0])}, MinVersion: tls.VersionTLS10, CipherSuites: alleVerfahren(), KeyLogWriter: schluessel{}}
	if proto != "" {
		h.NextProtos = []string{proto}
	}
	in := tls.Server(k, h)
	c.SetDeadline(time.Now().Add(20 * time.Second))
	if err := in.Handshake(); err != nil {
		durchMu.Lock()
		neu := u.abgelehnt(err)
		durchMu.Unlock()
		if neu {
			melde(map[string]any{"t": "pin", "zeit": zeit(), "host": name, "ziel": ziel, "grund": err.Error()})
		}
		return
	}
	durchMu.Lock()
	u.ja, u.nein = true, 0
	durchMu.Unlock()
	c.SetDeadline(time.Time{})
	if proto == "h2" {
		melde(map[string]any{"t": "web", "art": "HTTPS", "zeit": zeit(), "host": name, "sni": name, "ziel": ziel, "anfrage": "", "zert": zert, "proto": "h2"})
		rohr(in, s)
		return
	}
	mitlesen(in, s, eintrag{ziel: ziel, host: name, zert: zert})
}

func zeit() float64 { return float64(time.Now().UnixMilli()) / 1000 }

func alleVerfahren() (l []uint16) {
	for _, c := range append(tls.CipherSuites(), tls.InsecureCipherSuites()...) {
		l = append(l, c.ID)
	}
	return
}

// Der Name (SNI), die Protokolle und woran man das Programm erkennt (seine Verfahren) aus dem TLS-Hallo, ohne etwas davon zu verbrauchen
type nurLesen struct{ r io.Reader }

func (n nurLesen) Read(b []byte) (int, error)     { return n.r.Read(b) }
func (nurLesen) Write(b []byte) (int, error)      { return len(b), nil }
func (nurLesen) Close() error                     { return nil }
func (nurLesen) LocalAddr() net.Addr              { return &net.TCPAddr{} }
func (nurLesen) RemoteAddr() net.Addr             { return &net.TCPAddr{} }
func (nurLesen) SetDeadline(time.Time) error      { return nil }
func (nurLesen) SetReadDeadline(time.Time) error  { return nil }
func (nurLesen) SetWriteDeadline(time.Time) error { return nil }

func hallo(br *bufio.Reader, c net.Conn) (name string, protos []string, art string, ok bool) {
	c.SetReadDeadline(time.Now().Add(10 * time.Second))
	defer c.SetReadDeadline(time.Time{})
	n := 5
	for range 6 { // das Hallo kann auf mehrere Saetze verteilt sein (grosse Schluessel): so weit lesen, bis es verstanden ist
		b, err := br.Peek(n)
		if err != nil {
			return
		}
		n += int(binary.BigEndian.Uint16(b[n-2:]))
		if n > 31<<10 {
			return
		}
		if b, err = br.Peek(n); err != nil {
			return
		}
		tls.Server(nurLesen{bytes.NewReader(b)}, &tls.Config{MinVersion: tls.VersionTLS10, GetConfigForClient: func(h *tls.ClientHelloInfo) (*tls.Config, error) {
			name, protos, ok = strings.ToLower(h.ServerName), h.SupportedProtos, true
			for _, v := range h.CipherSuites {
				if v&0x0f0f != 0x0a0a { // die Fuellwerte (GREASE) wuerfelt der Browser jedes Mal neu
					art += strconv.FormatUint(uint64(v), 36) + "."
				}
			}
			return nil, errors.New("genug")
		}}).Handshake()
		if ok {
			return
		}
		n += 5
	}
	return
}

// Haette ein Browser dem Zertifikat des Servers geglaubt? "" heisst ja
func pruefen(st tls.ConnectionState, name string) string {
	z := x509.NewCertPool()
	for _, c := range st.PeerCertificates[1:] {
		z.AddCert(c)
	}
	_, err := st.PeerCertificates[0].Verify(x509.VerifyOptions{DNSName: name, Intermediates: z})
	if err == nil {
		return ""
	}
	var h x509.HostnameError
	var i x509.CertificateInvalidError
	c := st.PeerCertificates[0]
	switch {
	case bytes.Equal(c.RawIssuer, c.RawSubject):
		return "selbst"
	case errors.As(err, &h):
		return "name"
	case errors.As(err, &i) && i.Reason == x509.Expired:
		return "abgelaufen"
	}
	return "unbekannt"
}

// ── Das Zertifikat fuer das Mitlesen ──
var (
	caKey  *ecdsa.PrivateKey
	caCert *x509.Certificate
	blKey  *ecdsa.PrivateKey
	blMu   sync.Mutex
	bl     = map[string]tls.Certificate{}
)

func nummer() *big.Int {
	n, _ := rand.Int(rand.Reader, new(big.Int).Lsh(big.NewInt(1), 126))
	return n
}

func caBauen() {
	caKey, _ = ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	blKey, _ = ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	v := &x509.Certificate{SerialNumber: nummer(), Subject: pkix.Name{CommonName: "Network Services Root CA", Organization: []string{"Network Services"}},
		NotBefore: time.Now().AddDate(-2, 0, 0), NotAfter: time.Now().AddDate(8, 0, 0), IsCA: true, BasicConstraintsValid: true,
		KeyUsage: x509.KeyUsageCertSign | x509.KeyUsageCRLSign}
	b, err := x509.CreateCertificate(rand.Reader, v, v, &caKey.PublicKey, caKey)
	if err != nil {
		ende("Zertifikat: %v", err)
	}
	caCert, _ = x509.ParseCertificate(b)
	melde(map[string]any{"t": "ca", "pem": string(pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: b}))})
}

func blatt(name, ziel string, vorbild *x509.Certificate) tls.Certificate {
	schl := name + "|" + ziel
	blMu.Lock()
	defer blMu.Unlock()
	if c, ok := bl[schl]; ok {
		return c
	}
	ip, _, _ := net.SplitHostPort(ziel)
	v := &x509.Certificate{SerialNumber: nummer(), Subject: pkix.Name{CommonName: name}, NotBefore: time.Now().AddDate(0, -2, 0), NotAfter: time.Now().AddDate(0, 6, 0),
		KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}, IPAddresses: []net.IP{net.ParseIP(ip)}}
	if vorbild != nil {
		v.Subject = vorbild.Subject
		v.DNSNames = append(v.DNSNames, vorbild.DNSNames...)
		if len(v.DNSNames) > 100 {
			v.DNSNames = v.DNSNames[:100]
		}
	}
	if name != "" {
		v.DNSNames = append(v.DNSNames, name)
	}
	b, err := x509.CreateCertificate(rand.Reader, v, caCert, &blKey.PublicKey, caKey)
	if err != nil { // das Vorbild hat etwas, das sich nicht nachmachen laesst: nur der Name
		v.Subject, v.DNSNames = pkix.Name{CommonName: "server"}, nil
		if name != "" {
			v.DNSNames = []string{name}
		}
		b, _ = x509.CreateCertificate(rand.Reader, v, caCert, &blKey.PublicKey, caKey)
	}
	c := tls.Certificate{Certificate: [][]byte{b, caCert.Raw}, PrivateKey: blKey}
	bl[schl] = c
	return c
}

// ── HTTP mitlesen: die Verbindung laeuft unveraendert durch, eine Kopie davon wird hier gelesen ──
type eintrag struct {
	ziel, host, zert string
	falsch           bool
}

type anfrage struct {
	r     *http.Request
	zeit  float64
	kopf  string
	rumpf []byte
	n     int64
	da    chan struct{}
}

func istHTTP(b []byte) bool {
	for _, m := range []string{"GET ", "POST", "HEAD", "PUT ", "DELE", "OPTI", "PATC", "CONN", "PROP", "TRAC"} {
		if bytes.HasPrefix(b, []byte(m)) {
			return true
		}
	}
	return false
}

func mitlesen(vm, server net.Conn, e eintrag) {
	hinR, hinW := io.Pipe()
	herR, herW := io.Pipe()
	fragen := make(chan *anfrage, 200)
	var w sync.WaitGroup
	w.Add(4)
	kopiere := func(ziel net.Conn, von net.Conn, kopie *io.PipeWriter) {
		defer w.Done()
		io.Copy(io.MultiWriter(ziel, kopie), von)
		kopie.Close()
		if t, ok := ziel.(interface{ CloseWrite() error }); ok {
			t.CloseWrite()
		}
	}
	go kopiere(server, vm, hinW)
	go kopiere(vm, server, herW)
	go func() {
		defer w.Done()
		defer close(fragen)
		br := bufio.NewReader(hinR)
		if b, _ := br.Peek(4); !istHTTP(b) { // etwas anderes in TLS: der Anfang davon
			if len(b) > 0 {
				roh := make([]byte, 2000)
				n, _ := br.Read(roh)
				schreib(e, &anfrage{zeit: zeit(), rumpf: roh[:n], n: int64(n)}, nil, nil, 0)
			}
			io.Copy(io.Discard, br)
			return
		}
		for {
			r, err := http.ReadRequest(br)
			if err != nil {
				io.Copy(io.Discard, br)
				return
			}
			a := &anfrage{r: r, zeit: zeit(), kopf: kopfzeilen(r.Header), da: make(chan struct{})}
			select {
			case fragen <- a:
			default:
			}
			a.rumpf, _ = io.ReadAll(io.LimitReader(r.Body, 8192))
			rest, _ := io.Copy(io.Discard, r.Body)
			a.n = int64(len(a.rumpf)) + rest
			close(a.da)
		}
	}()
	go func() {
		defer w.Done()
		br := bufio.NewReader(herR)
		defer io.Copy(io.Discard, br)
		for a := range fragen {
			var r *http.Response
			var err error
			for r, err = http.ReadResponse(br, a.r); err == nil && r.StatusCode < 200 && r.StatusCode != 101; {
				r, err = http.ReadResponse(br, a.r)
			}
			if err != nil {
				schreib(e, a, nil, nil, 0)
				for a := range fragen {
					schreib(e, a, nil, nil, 0)
				}
				return
			}
			if r.StatusCode == 101 { // WebSocket: ab hier kein HTTP mehr
				schreib(e, a, r, nil, 0)
				for range fragen {
				}
				return
			}
			b, _ := io.ReadAll(io.LimitReader(r.Body, 16<<10))
			if r.ContentLength > int64(len(b)) { // gross: gleich melden, nicht erst, wenn alles da ist
				schreib(e, a, r, b, r.ContentLength)
				io.Copy(io.Discard, r.Body)
				continue
			}
			rest, _ := io.Copy(io.Discard, r.Body)
			schreib(e, a, r, b, int64(len(b))+rest)
		}
	}()
	w.Wait()
}

func kopfzeilen(h http.Header) string {
	var b strings.Builder
	for k, l := range h {
		for _, v := range l {
			if b.Len() < 4000 {
				b.WriteString(k + ": " + kurz(v, 600) + "\n")
			}
		}
	}
	return b.String()
}

func kurz(s string, n int) string {
	if len(s) > n {
		s = strings.ToValidUTF8(s[:n], "") + "…"
	}
	return s
}

// Der Anfang eines Rumpfs als Text (auch aus gzip), was keiner ist, als Hexzahlen
func lesbar(b []byte, kodierung string, n int) string {
	if strings.Contains(kodierung, "gzip") {
		if g, err := gzip.NewReader(bytes.NewReader(b)); err == nil {
			b, _ = io.ReadAll(io.LimitReader(g, 8192))
		}
	} else if kodierung != "" && kodierung != "identity" {
		return ""
	}
	if len(b) == 0 {
		return ""
	}
	t := b[:min(len(b), n)]
	for range 3 { // nicht mitten in einem Zeichen aufhoeren
		if len(t) > 0 && len(t) < len(b) && !utf8.Valid(t) {
			t = t[:len(t)-1]
		}
	}
	if utf8.Valid(t) && !bytes.ContainsFunc(t, func(r rune) bool { return r < 32 && r != '\n' && r != '\r' && r != '\t' }) {
		return string(t)
	}
	t = b[:min(len(b), n)] // fast nur lesbare Zeichen: Text in der alten Kodierung von Windows (mit Umlauten)
	gut, roh := 0, make([]rune, len(t))
	for i, z := range t {
		if roh[i] = rune(z); z >= 32 && z < 127 || z == '\n' || z == '\r' || z == '\t' {
			gut++
		} else if z < 128 {
			gut = -len(t)
		}
	}
	if len(t) > 7 && gut*100 >= 85*len(t) {
		return string(roh)
	}
	return "hex:" + hex.EncodeToString(b[:min(len(b), 256)])
}

func schreib(e eintrag, a *anfrage, r *http.Response, b []byte, laenge int64) {
	if zahl.Add(1) > grenze {
		return
	}
	x := map[string]any{"t": "web", "art": "HTTPS", "zeit": a.zeit, "host": e.host, "sni": e.host, "ziel": e.ziel, "gelesen": true}
	if e.zert != "" {
		x["zert"] = e.zert
	}
	if e.falsch {
		x["falsch"] = true
	}
	if a.da != nil {
		select {
		case <-a.da:
			x["gesendet"] = a.n
		case <-time.After(1500 * time.Millisecond): // laedt noch hoch
			x["gesendet"] = -1
			a = &anfrage{r: a.r, kopf: a.kopf}
		}
	}
	if a.r != nil {
		x["anfrage"] = kurz(a.r.Method+" "+a.r.URL.RequestURI(), 2000)
		if a.r.Host != "" {
			x["host"] = a.r.Host
		}
		x["agent"] = kurz(a.r.UserAgent(), 200)
		x["kopf"] = a.kopf
		if t := lesbar(a.rumpf, a.r.Header.Get("Content-Encoding"), 2000); t != "" {
			x["rumpf"] = t
		}
	} else {
		x["art"], x["anfrage"], x["gesendet"] = "TLS", "", a.n
		if e.falsch {
			x["art"] = "TCP"
		}
		x["rumpf"] = lesbar(a.rumpf, "", 2000)
	}
	if r != nil {
		x["antwort"] = kurz(r.Status, 60)
		x["typ"] = kurz(strings.TrimSpace(strings.Split(r.Header.Get("Content-Type"), ";")[0]), 60)
		x["laenge"] = laenge
		if t := lesbar(b, r.Header.Get("Content-Encoding"), 1000); t != "" && (strings.HasPrefix(x["typ"].(string), "text/") || strings.Contains(x["typ"].(string), "json") ||
			strings.Contains(x["typ"].(string), "xml") || x["typ"] == "" || strings.HasPrefix(t, "hex:4d5a")) {
			x["inhalt"] = t
		}
		if len(b) > 1 && b[0] == 'M' && b[1] == 'Z' {
			x["programm"] = true
		}
	}
	melde(x)
}

// ── Das vorgetaeuschte Netz: niemand draussen erfaehrt etwas, das Programm glaubt, es sei verbunden ──
var bildchen, _ = base64.StdEncoding.DecodeString("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")

func falsch(c net.Conn, ziel string) {
	ip, port, _ := net.SplitHostPort(ziel)
	falschMu.Lock()
	name := falschVon[ip]
	falschMu.Unlock()
	if port == "25" || port == "587" || port == "2525" {
		falschSMTP(c, ziel, name)
		return
	}
	br := bufio.NewReaderSize(c, 32<<10)
	c.SetReadDeadline(time.Now().Add(120 * time.Second))
	kopf, err := br.Peek(3)
	if err != nil && len(kopf) == 0 {
		return
	}
	if len(kopf) == 3 && kopf[0] == 0x16 && kopf[1] == 3 {
		sni, _, _, ok := hallo(br, c)
		if !ok {
			return
		}
		if sni != "" {
			name = sni
		}
		t := tls.Server(gepuffert{c, br}, &tls.Config{Certificates: []tls.Certificate{blatt(name, ziel, nil)}, MinVersion: tls.VersionTLS10, CipherSuites: alleVerfahren(),
			NextProtos: []string{"http/1.1"}, KeyLogWriter: schluessel{}})
		c.SetDeadline(time.Now().Add(20 * time.Second))
		if err := t.Handshake(); err != nil {
			if !strings.Contains(err.Error(), "EOF") {
				melde(map[string]any{"t": "pin", "zeit": zeit(), "host": name, "ziel": ziel, "grund": err.Error()})
			}
			return
		}
		falschAntwort(t, bufio.NewReader(t), ziel, name, true)
		return
	}
	falschAntwort(c, br, ziel, name, false)
}

func falschAntwort(c net.Conn, br *bufio.Reader, ziel, name string, tlsDa bool) {
	c.SetDeadline(time.Now().Add(120 * time.Second))
	e := eintrag{ziel: ziel, host: name, falsch: true}
	if b, _ := br.Peek(4); !istHTTP(b) {
		if len(b) > 0 { // kein HTTP: der Anfang ins Protokoll, dann nur noch zuhoeren
			roh := make([]byte, 4000)
			n, _ := br.Read(roh)
			schreib(e, &anfrage{zeit: zeit(), rumpf: roh[:n], n: int64(n)}, nil, nil, 0)
			io.Copy(io.Discard, io.LimitReader(br, 32<<20))
		}
		return
	}
	for {
		c.SetDeadline(time.Now().Add(120 * time.Second))
		r, err := http.ReadRequest(br)
		if err != nil {
			return
		}
		a := &anfrage{r: r, zeit: zeit(), kopf: kopfzeilen(r.Header), da: make(chan struct{})}
		close(a.da)
		a.rumpf, _ = io.ReadAll(io.LimitReader(r.Body, 8192))
		rest, _ := io.Copy(io.Discard, r.Body)
		a.n = int64(len(a.rumpf)) + rest
		typ, b := "text/html; charset=utf-8", []byte("<!doctype html><html><head><title>OK</title></head><body>OK</body></html>")
		p := strings.ToLower(r.URL.Path)
		hat := func(l ...string) bool {
			for _, x := range l {
				if strings.HasSuffix(p, x) {
					return true
				}
			}
			return false
		}
		switch {
		case p == "/connecttest.txt": // so prueft Windows, ob es Internet hat
			typ, b = "text/plain", []byte("Microsoft Connect Test")
		case p == "/ncsi.txt":
			typ, b = "text/plain", []byte("Microsoft NCSI")
		case hat(".gif", ".png", ".jpg", ".jpeg", ".ico", ".webp"):
			typ, b = "image/gif", bildchen
		case hat(".json") || strings.Contains(r.Header.Get("Accept"), "json"):
			typ, b = "application/json", []byte("{}")
		case hat(".txt"):
			typ, b = "text/plain", []byte("OK")
		case hat(".js"):
			typ, b = "text/javascript", []byte("")
		case hat(".css"):
			typ, b = "text/css", []byte("")
		}
		x := &http.Response{Status: "200 OK", StatusCode: 200, ProtoMajor: 1, ProtoMinor: 1, Request: r, ContentLength: int64(len(b)), Body: io.NopCloser(bytes.NewReader(b)),
			Header: http.Header{"Content-Type": {typ}, "Date": {time.Now().UTC().Format(http.TimeFormat)}, "Server": {"nginx"}}}
		if x.Write(c) != nil {
			return
		}
		if tlsDa { // unverschluesseltes liest das Hilfsprogramm aus dem Mitschnitt
			schreib(e, a, x, b, int64(len(b)))
		}
		if r.Close {
			return
		}
	}
}

// Ein Mailserver, der alles annimmt und nichts verschickt: was ein Programm (etwa ein Keylogger) mailen wollte, steht im Bericht
func falschSMTP(c net.Conn, ziel, name string) {
	br := bufio.NewReader(c)
	var alles bytes.Buffer
	t0 := zeit()
	defer func() {
		if alles.Len() > 0 {
			melde(map[string]any{"t": "web", "art": "SMTP", "zeit": t0, "host": name, "ziel": ziel, "anfrage": "", "falsch": true, "gelesen": true, "gesendet": alles.Len(), "rumpf": lesbar(alles.Bytes(), "", 6000)})
		}
	}()
	s := func(z string) { io.WriteString(c, z+"\r\n") }
	s("220 mail ESMTP")
	auth, daten := 0, false
	for {
		c.SetDeadline(time.Now().Add(60 * time.Second))
		z, err := br.ReadString('\n')
		if alles.Len() < 64<<10 {
			alles.WriteString(z)
		}
		if err != nil {
			return
		}
		z = strings.TrimRight(z, "\r\n")
		g := strings.ToUpper(z)
		switch {
		case daten:
			if z == "." {
				daten = false
				s("250 OK queued")
			}
		case auth > 0:
			if auth--; auth > 0 {
				s("334 UGFzc3dvcmQ6")
			} else {
				s("235 Authentication successful")
			}
		case strings.HasPrefix(g, "EHLO"):
			s("250-mail\r\n250-AUTH LOGIN PLAIN\r\n250 SIZE 35882577")
		case strings.HasPrefix(g, "AUTH LOGIN"):
			auth = 2
			if len(strings.Fields(z)) > 2 {
				auth = 1
				s("334 UGFzc3dvcmQ6")
			} else {
				s("334 VXNlcm5hbWU6")
			}
		case g == "AUTH PLAIN":
			auth = 1
			s("334 ")
		case strings.HasPrefix(g, "AUTH"):
			s("235 Authentication successful")
		case strings.HasPrefix(g, "DATA"):
			daten = true
			s("354 End data with <CR><LF>.<CR><LF>")
		case strings.HasPrefix(g, "QUIT"):
			s("221 Bye")
			return
		default:
			s("250 OK")
		}
	}
}

