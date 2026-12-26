/* echt KATALOG... -- DATEI...   prueft Dateien einer Windows-XP-CD gegen die von Microsoft signierten Kataloge (NT5.CAT, SP2.CAT ...).
 * Ein Katalog gilt nur, wenn seine Signatur stimmt und die Kette bei "Microsoft Root Authority" oder "Microsoft Root Certificate Authority"
 * endet (Fingerabdruecke unten). Seine Eintraege sind SHA-1-Summen: bei Programmen ohne Pruefsumme und Signatur (Authenticode), sonst
 * ueber die ganze Datei. Ausgabe je Datei: "gut NAME" oder "fremd NAME". Ende 0: Katalog echt, 1: keiner echt, 2: Aufruf falsch.
 * Nichts davon geht ins Netz. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/evp.h>
#include <openssl/pkcs7.h>
#include <openssl/provider.h>
#include <openssl/x509.h>
#include <openssl/x509v3.h>

static const char *wurzel[] = { "a43489159a520f0d93d032ccaf37e7fe20a8b419", "cdd4eeae6000ac7f40c3802c171e30148030c072" };
static unsigned char (*summe)[20];
static size_t n, platz;

static unsigned char *lies(const char *p, size_t *g)
{
	FILE *f = fopen(p, "rb"); unsigned char *b; long l;
	if (!f) return 0;
	fseek(f, 0, SEEK_END), l = ftell(f), rewind(f);
	if (l <= 0 || l > 64 << 20 || !(b = malloc(l))) { fclose(f); return 0; }
	*g = fread(b, 1, l, f), fclose(f);
	return b;
}
static int ist_wurzel(X509 *x)            /* die von 1997 traegt noch kein Kennzeichen als Zertifizierungsstelle, sie zaehlt nur wegen ihres Fingerabdrucks */
{
	unsigned char d[20]; unsigned l; char t[41]; int i;
	if (!X509_digest(x, EVP_sha1(), d, &l) || l != 20) return 0;
	for (i = 0; i < 20; i++) sprintf(t + 2 * i, "%02x", d[i]);
	return !strcmp(t, wurzel[0]) || !strcmp(t, wurzel[1]);
}
/* Unterschrieben hat der Herausgeber von Windows, nicht etwa die Treiberpruefung ("Microsoft Windows XP Publisher", "... Component Publisher") */
static int herausgeber(X509 *x) { char t[128] = ""; X509_NAME_get_text_by_NID(X509_get_subject_name(x), NID_commonName, t, sizeof t); return !strncmp(t, "Microsoft Windows", 17) && strstr(t, "Publisher") && !strstr(t, "Hardware"); }
/* Vom Unterzeichner bis zur Wurzel: jede Unterschrift nachrechnen. Laufzeiten zaehlen nicht, die CD ist von damals */
static int kette(X509 *x, STACK_OF(X509) *alle)
{
	int i, tiefe;
	for (tiefe = 0; tiefe < 6; tiefe++) {
		if (ist_wurzel(x)) return tiefe > 0;
		X509 *von = 0;
		for (i = 0; i < sk_X509_num(alle) && !von; i++) {
			X509 *k = sk_X509_value(alle, i);
			if (k != x && (X509_check_ca(k) || ist_wurzel(k)) && !X509_NAME_cmp(X509_get_subject_name(k), X509_get_issuer_name(x)) && X509_verify(x, X509_get0_pubkey(k)) == 1) von = k;
		}
		if (!von) return 0;
		x = von;
	}
	return 0;
}
static int der(const unsigned char **p, const unsigned char *e, int *t, size_t *l)     /* Kopf eines ASN.1-Stuecks */
{
	const unsigned char *q = *p; int k;
	if (e - q < 2) return 0;
	*t = *q++, *l = *q++;
	if (*l & 128) { k = *l & 127; if (k < 1 || k > 4 || e - q < k) return 0; for (*l = 0; k--;) *l = *l << 8 | *q++; }
	if ((size_t)(e - q) < *l) return 0;
	*p = q;
	return 1;
}
/* Alle Eintraege: SpcIndirectData = { ..., DigestInfo { AlgorithmIdentifier sha1, OCTET STRING 20 } } */
static void sammle(const unsigned char *p, const unsigned char *e, int tiefe)
{
	static const unsigned char sha1[] = { 6, 5, 0x2b, 14, 3, 2, 26 };
	int t; size_t l;
	while (p < e && der(&p, e, &t, &l)) {
		const unsigned char *q = p, *z = p + l;
		if (t == 0x30 && l >= 31 && q[0] == 0x30 && q[1] >= 7 && q[1] < 12 && !memcmp(q + 2, sha1, 7) && q + 2 + q[1] + 22 == z && z[-22] == 4 && z[-21] == 20) {
			if (n == platz) summe = realloc(summe, (platz = platz ? platz * 2 : 8192) * 20);
			if (!summe) exit(2);
			memcpy(summe[n++], z - 20, 20);
		} else if (t & 0x20 && tiefe < 24) sammle(q, z, tiefe + 1);
		p = z;
	}
}
static int katalog(const char *pf)
{
	size_t g; unsigned char *b = lies(pf, &g), d[EVP_MAX_MD_SIZE]; const unsigned char *p = b, *in, *e; int gut = 0, t; size_t l; unsigned dl;
	PKCS7 *k = b ? d2i_PKCS7(0, &p, g) : 0;
	if (k && PKCS7_type_is_signed(k) && k->d.sign->contents->d.other) {
		ASN1_TYPE *o = k->d.sign->contents->d.other;
		STACK_OF(PKCS7_SIGNER_INFO) *s = PKCS7_get_signer_info(k);
		STACK_OF(X509) *c = k->d.sign->cert;
		if (o->type == V_ASN1_SEQUENCE && c && sk_PKCS7_SIGNER_INFO_num(s) == 1) {
			PKCS7_SIGNER_INFO *si = sk_PKCS7_SIGNER_INFO_value(s, 0);
			X509 *x = PKCS7_cert_from_signer_info(k, si);
			ASN1_OCTET_STRING *md = PKCS7_digest_from_attributes(si->auth_attr);
			const EVP_MD *art = EVP_get_digestbyobj(si->digest_alg->algorithm);
			in = o->value.sequence->data, e = in + o->value.sequence->length;
			if (x && art && der(&in, e, &t, &l) && EVP_Digest(in, l, d, &dl, art, 0) && md && md->length == (int)dl && !memcmp(md->data, d, dl)) {
				unsigned char *a = 0; int al = ASN1_item_i2d((ASN1_VALUE *)si->auth_attr, &a, ASN1_ITEM_rptr(PKCS7_ATTR_SIGN));
				EVP_MD_CTX *m = EVP_MD_CTX_new();
				gut = al > 0 && EVP_VerifyInit(m, art) && EVP_VerifyUpdate(m, a, al) && EVP_VerifyFinal(m, si->enc_digest->data, si->enc_digest->length, X509_get0_pubkey(x)) == 1 && herausgeber(x) && kette(x, c);
				EVP_MD_CTX_free(m), OPENSSL_free(a);
				if (gut) sammle(in, in + l, 0);
			}
		}
	}
	PKCS7_free(k), free(b);
	return gut;
}
static unsigned le(const unsigned char *p) { return p[0] | p[1] << 8 | p[2] << 16 | (unsigned)p[3] << 24; }
static int vgl(const void *a, const void *b) { return memcmp(a, b, 20); }
static int datei(const char *pf)
{
	size_t g; unsigned char *b = lies(pf, &g), d[20]; int ok = 0;
	if (!b) return 0;
	EVP_Digest(b, g, d, 0, EVP_sha1(), 0), ok = !!bsearch(d, summe, n, 20, vgl);
	if (!ok && g > 512 && b[0] == 'M' && b[1] == 'Z') {
		unsigned h = le(b + 60), c = h + 88, s;
		if (h < g - 256 && !memcmp(b + h, "PE\0\0", 4) && b[h + 24] == 11 && b[h + 25] == 1) {
			unsigned ende; EVP_MD_CTX *m = EVP_MD_CTX_new(); static const unsigned char null[8];
			s = h + 24 + 96 + 4 * 8, ende = le(b + s) ? le(b + s) : g;
			if (ende <= g && ende > s + 8) {
				EVP_DigestInit(m, EVP_sha1()), EVP_DigestUpdate(m, b, c), EVP_DigestUpdate(m, b + c + 4, s - c - 4), EVP_DigestUpdate(m, b + s + 8, ende - s - 8);
				if (ende % 8) EVP_DigestUpdate(m, null, 8 - ende % 8);
				EVP_DigestFinal(m, d, 0), ok = !!bsearch(d, summe, n, 20, vgl);
			}
			EVP_MD_CTX_free(m);
		}
	}
	free(b);
	return ok;
}
int main(int c, char **v)
{
	int i, gut = 0;
	OSSL_PROVIDER_load(0, "default"), OSSL_PROVIDER_load(0, "legacy");
	for (i = 1; i < c && strcmp(v[i], "--"); i++) if (katalog(v[i])) gut++, fprintf(stderr, "Katalog echt: %s\n", v[i]); else fprintf(stderr, "Katalog NICHT echt: %s\n", v[i]);
	if (i == 1) return 2;
	if (!gut) return 1;
	qsort(summe, n, 20, vgl);
	fprintf(stderr, "%zu Summen\n", n);
	for (i++; i < c; i++) printf("%s %s\n", datei(v[i]) ? "gut" : "fremd", v[i]);
	return 0;
}
