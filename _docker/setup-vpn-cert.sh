#!/usr/bin/env bash
# Eigenes Let's-Encrypt-Zertifikat fuer vpn.glappa.de holen und in den Apache-vhost eintragen.
#
#   sudo bash _docker/setup-vpn-cert.sh
#
# Warum eigenes Zertifikat: vpn stand frueher mit home + search in EINEM Zertifikat. Als vpn einmal auf einen
# anderen Rechner zeigte, scheiterte die Erneuerung fuer alle drei. Danach fehlte vpn, der vhost nutzte aber
# weiter das home-Zertifikat -> SSL_ERROR_BAD_CERT_DOMAIN. Getrennt kann keiner den anderen blockieren.
#
# Aendert nur die Zertifikatszeilen des VPN-vhosts (Sicherung daneben) und laedt Apache neu; der OpenVPN-Server
# und verbundene Geraete bleiben unberuehrt. Mehrfach ausfuehren schadet nicht.
set -euo pipefail

DOMAIN="vpn.glappa.de"
VHOST="${VHOST:-/etc/apache2/sites-available/$DOMAIN.conf}"
APACHE_DIR="${APACHE_DIR:-/etc/apache2/sites-enabled}"
LIVE="${LE_LIVE:-/etc/letsencrypt/live}/$DOMAIN"

fehler() { echo "FEHLER: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fehler "Bitte mit sudo starten: sudo bash $0"
[ -f "$VHOST" ] || fehler "$VHOST gibt es nicht."
grep -qE '^[[:space:]]*SSLCertificateFile[[:space:]]' "$VHOST" || fehler "In $VHOST steht keine Zeile SSLCertificateFile."
grep -qE '^[[:space:]]*SSLCertificateKeyFile[[:space:]]' "$VHOST" || fehler "In $VHOST steht keine Zeile SSLCertificateKeyFile."

echo "1) Ordner suchen, den http://$DOMAIN ausliefert"
# Fuer vpn gibt es keinen :80-vhost, es antwortet der Standard-vhost - dessen Ordner darf sich aendern, darum ausprobieren.
TOKEN="glappa-probe-$$"
WEBROOT=""
while IFS= read -r w; do
    [ -d "$w" ] || continue
    P="$w/.well-known/acme-challenge"
    mkdir -p "$P"
    echo "$TOKEN" > "$P/$TOKEN"
    chmod 644 "$P/$TOKEN"
    A="$(curl -s --max-time 10 "http://$DOMAIN/.well-known/acme-challenge/$TOKEN" || true)"
    rm -f "$P/$TOKEN"
    if [ "$A" = "$TOKEN" ]; then WEBROOT="$w"; break; fi
done < <({ echo /var/www/html; cat "$APACHE_DIR"/*.conf | sed -nE 's/^[[:space:]]*DocumentRoot[[:space:]]+"?([^"[:space:]]+)"?.*/\1/p'; } | sed 's#\(.\)/$#\1#' | sort -u)
[ -n "$WEBROOT" ] || fehler "http://$DOMAIN liefert keinen bekannten Ordner aus (zeigt die Adresse auf diesen Server?). Nichts geaendert."
echo "   $WEBROOT"

echo "2) Zertifikat holen (bleibt, wenn noch gueltig)"
certbot certonly --webroot -w "$WEBROOT" --cert-name "$DOMAIN" -d "$DOMAIN" \
    --non-interactive --agree-tos --register-unsafely-without-email --keep-until-expiring \
    --deploy-hook "systemctl reload apache2"
[ -s "$LIVE/fullchain.pem" ] && [ -s "$LIVE/privkey.pem" ] || fehler "Zertifikat liegt nicht unter $LIVE. Apache ist unveraendert."

echo "3) In den Apache-vhost eintragen"
BAK="$VHOST.bak-$(date +%Y%m%d-%H%M%S)"
cp -p "$VHOST" "$BAK"
sed -i -E \
    -e "s#^([[:space:]]*SSLCertificateFile[[:space:]]+).*#\1$LIVE/fullchain.pem#" \
    -e "s#^([[:space:]]*SSLCertificateKeyFile[[:space:]]+).*#\1$LIVE/privkey.pem#" \
    -e "s#^([[:space:]]*)(SSLCertificateChainFile[[:space:]].*)#\1\#\2#" "$VHOST"
if ! apache2ctl configtest; then
    cp -p "$BAK" "$VHOST"
    fehler "Apache mag die Einstellung nicht. Alte Fassung ist zurueckgespielt, nichts wurde neu geladen."
fi
systemctl reload apache2
sleep 2

echo "4) Pruefen"
if curl -sS --max-time 15 -o /dev/null "https://$DOMAIN/"; then
    echo "FERTIG: https://$DOMAIN hat ein gueltiges Zertifikat. Es erneuert sich automatisch."
else
    fehler "Noch kein gueltiges Zertifikat auf https://$DOMAIN. Alte Einstellung: $BAK"
fi
