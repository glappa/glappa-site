// Nur die Sprache der Bedienung. Webseiten sehen weiter Englisch, wie bei allen (so macht es der Tor Browser
// selbst, wenn man seine Frage danach mit Ja beantwortet). Sonst bleibt er genau, wie er ist.
user_pref("intl.locale.requested", "de");
user_pref("privacy.spoof_english", 2);
// Das Aussehen von glappa.de fuer Leisten, Menues und seine eigenen Seiten (chrome/userChrome.css, userContent.css).
// Webseiten sehen davon nichts: die Regeln greifen nur bei chrome:// und seinen about:-Seiten.
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
// Webseiten bekommen immer genau 1400 x 900, die Groesse der meisten Tor-Nutzer, auch wenn das Fenster groesser ist:
// er fuellt es mit seinen Leisten, um die Seite liegt ein Rand (Letterboxing). Die Seite der VM macht den Bildschirm
// dafuer gross genug (term/turbo.js privatgroesse).
user_pref("privacy.resistFingerprinting.letterboxing.dimensions", "1400x900");
