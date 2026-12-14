// Firefox ueber Tor (anonym): alles ueber den SOCKS-Port von Tor, auch die Namensaufloesung.
user_pref("network.proxy.type", 1);
user_pref("network.proxy.socks", "127.0.0.1");
user_pref("network.proxy.socks_port", 9050);
user_pref("network.proxy.socks_version", 5);
user_pref("network.proxy.socks_remote_dns", true);
user_pref("network.proxy.no_proxies_on", "");
user_pref("network.proxy.allow_hijacking_localhost", true);
user_pref("privacy.resistFingerprinting", true);
user_pref("privacy.resistFingerprinting.letterboxing", true);
user_pref("browser.privatebrowsing.autostart", true);
user_pref("media.peerconnection.enabled", false);
user_pref("webgl.disabled", true);
user_pref("privacy.spoof_english", 2);   // Seiten sehen Englisch wie bei fast allen in Tor, nicht Deutsch
user_pref("geo.enabled", false);
user_pref("network.dns.disableIPv6", true);
user_pref("network.http.referer.XOriginPolicy", 2);
user_pref("browser.translations.automaticallyPopup", false);
user_pref("browser.startup.homepage", "https://check.torproject.org/");
