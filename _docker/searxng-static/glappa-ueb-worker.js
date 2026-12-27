/* glappa-ueb-worker.js — Rechenarbeit fuer glappa-ueb.js.
 *
 * Uebersetzt mit Bergamot, dem Uebersetzer aus Firefox, komplett im Browser:
 * der Text verlaesst das Geraet nicht. Jedes Modell kann nur eine Richtung von
 * oder nach Englisch, Spanisch -> Deutsch laeuft also ueber zwei Modelle.
 */
"use strict";
var ORT = "/glappa-ocr/uebersetzer-1/", MODELLE = "/glappa-ueb/";
var einmal = {}, modelle = {}, reihe = Promise.resolve();

function holen(url) {
  return fetch(url).then(function (r) { if (!r.ok) throw new Error(url + ": " + r.status); return r; });
}
function liste() { return einmal.liste = einmal.liste || holen(ORT + "modelle.json").then(function (r) { return r.json(); }); }
function motor() {
  return einmal.motor = einmal.motor || holen(ORT + "bergamot.wasm").then(function (r) { return r.arrayBuffer(); }).then(function (wasm) {
    importScripts(ORT + "bergamot.js");
    return new Promise(function (ok, fehler) {
      var b = loadBergamot({
        INITIAL_MEMORY: 41943040, wasmBinary: wasm, print: function () {}, printErr: function () {},
        onAbort: function () { fehler(new Error("bergamot")); },
        onRuntimeInitialized: function () { Promise.resolve().then(function () { ok({ b: b, dienst: new b.BlockingService({ cacheSize: 0 }) }); }); }
      });
    });
  });
}

/* ── Sprache erkennen ────────────────────────────────────────────────── */
var TRADITIONELL = /[們這國說對來時會個學為開關門間車東長馬見語請讀寫買賣電話機場營業點鐘飯館廁號線禁煙內過還沒樣聽覺體發現頭醫藥]/g;
function anteil(t, re) { return (t.match(re) || []).length / (t.length || 1); }
function sprache(text, moeglich) {
  var t = text.replace(/[^\p{L}\p{M}]/gu, "");
  if (!t) return "";
  if (anteil(t, /[\u3040-\u30ff]/g) > 0.05) return "ja";
  if (anteil(t, /[\uac00-\ud7af]/g) > 0.3) return "ko";
  if (anteil(t, /[\u3400-\u9fff]/g) > 0.3) return anteil(t, TRADITIONELL) > 0.1 && !/[们这国说对来时会个学为开关门间车东长马见语请读写买卖电话机场营业点钟饭馆]/.test(t) ? "zh_hant" : "zh";
  if (anteil(t, /[\u0e00-\u0e7f]/g) > 0.3) return "th";
  if (anteil(t, /[\u0370-\u03ff]/g) > 0.3) return "el";
  if (anteil(t, /[\u0590-\u05ff]/g) > 0.3) return "he";
  if (!self.glappaSprache) importScripts(ORT + "sprache.js");
  var r = self.glappaSprache.detect(text.toLowerCase()), punkte = r.getScores(), s = r.language;
  if (s === "mr" && punkte.hi > 0.8 * punkte.mr) s = "hi";
  if (s === "no") s = "nb";
  if (s === "hr" || s === "sr" || s === "bs") s = "hbs";      /* ein Modell fuer alle drei */
  if (s === "en" || moeglich[s + "-en"]) return s;
  return anteil(t, /[\u0400-\u04ff]/g) > 0.5 ? "ru" : anteil(t, /[\u0600-\u06ff]/g) > 0.5 ? "ar" : anteil(t, /[\u0900-\u097f]/g) > 0.5 ? "hi" : "en";
}

/* ── Schildertafel ───────────────────────────────────────────────────────
 * Knappe Aufschriften uebersetzt das Modell oft falsch ("Tirez" -> "Schiessen",
 * "Défense de fumer" -> "Verteidigung des Rauchens"). Die ueblichen stehen
 * darum hier: Deutsch | Englisch | Sprache:Fassung/Fassung ... */
var TAFEL = `
Rauchen verboten|No smoking|en:no smoking|es:prohibido fumar/no fumar|fr:défense de fumer/interdiction de fumer/interdit de fumer/ne pas fumer|it:vietato fumare|pt:proibido fumar/não fumar|nl:verboden te roken/niet roken|pl:zakaz palenia/palenie wzbronione/nie palić|cs:zákaz kouření/kouření zakázáno|tr:sigara içilmez/sigara içmek yasaktır|ru:не курить/курить запрещено/курение запрещено|uk:не палити/палити заборонено/куріння заборонено|el:απαγορεύεται το κάπνισμα|ar:ممنوع التدخين|zh:禁止吸烟/请勿吸烟/禁止吸煙/請勿吸煙|ja:禁煙|ko:금연/흡연 금지
Kein Zutritt|No entry|en:no entry/do not enter/keep out/no trespassing|es:prohibido el paso/prohibida la entrada/prohibido entrar/no pasar|fr:défense d'entrer/entrée interdite/accès interdit/passage interdit|it:vietato l'ingresso/vietato entrare/divieto di accesso/ingresso vietato|pt:proibida a entrada/entrada proibida/proibido entrar|nl:verboden toegang/geen toegang|pl:wstęp wzbroniony/zakaz wstępu|cs:vstup zakázán/zákaz vstupu|tr:girilmez/giriş yasaktır/girmek yasaktır|ru:вход воспрещён/вход запрещён/посторонним вход воспрещён|uk:вхід заборонено/стороннім вхід заборонено|el:απαγορεύεται η είσοδος|ar:ممنوع الدخول|zh:禁止入内/禁止进入/请勿入内/禁止入內/禁止進入|ja:立入禁止/立ち入り禁止|ko:출입 금지/출입금지
Notausgang|Emergency exit|en:emergency exit/fire exit|es:salida de emergencia|fr:sortie de secours/issue de secours|it:uscita di emergenza/uscita di sicurezza|pt:saída de emergência|nl:nooduitgang|pl:wyjście ewakuacyjne/wyjście awaryjne|cs:nouzový východ/únikový východ|tr:acil çıkış/yangın çıkışı|ru:запасный выход/запасной выход/аварийный выход|uk:запасний вихід/аварійний вихід|el:έξοδος κινδύνου|ar:مخرج طوارئ/مخرج الطوارئ|zh:紧急出口/安全出口/緊急出口|ja:非常口|ko:비상구
Ausgang|Exit|en:exit/way out|es:salida|fr:sortie|it:uscita|pt:saída|nl:uitgang|pl:wyjście|cs:východ|tr:çıkış|ru:выход|uk:вихід|el:έξοδος|ar:خروج/مخرج|zh:出口|ja:出口|ko:출구/나가는 곳
Eingang|Entrance|en:entrance/way in|es:entrada|fr:entrée|it:entrata/ingresso|pt:entrada|nl:ingang|pl:wejście|cs:vchod/vstup|tr:giriş|ru:вход|uk:вхід|el:είσοδος|ar:دخول/مدخل|zh:入口|ja:入口/入り口|ko:입구
Drücken|Push|en:push|es:empuje/empujar|fr:poussez/pousser|it:spingere|pt:empurre/empurrar|nl:duwen|pl:pchać|cs:tlačit|tr:itiniz|ru:от себя|uk:від себе|el:ωθήσατε|ar:ادفع|zh:推|ja:押す/押|ko:미세요/미시오
Ziehen|Pull|en:pull|es:tire/tirar/jale|fr:tirez/tirer|it:tirare|pt:puxe/puxar|nl:trekken|pl:ciągnąć|cs:táhnout|tr:çekiniz|ru:на себя/к себе|uk:до себе/на себе|el:έλξατε|ar:اسحب|zh:拉|ja:引く/引|ko:당기세요/당기시오
Geöffnet|Open|en:open|es:abierto|fr:ouvert|it:aperto|pt:aberto|nl:open/geopend|pl:otwarte/czynne|cs:otevřeno|tr:açık|ru:открыто|uk:відчинено/відкрито|el:ανοιχτό/ανοικτό/ανοιχτά|ar:مفتوح|zh:营业中/營業中|ja:営業中|ko:영업중/영업 중
Geschlossen|Closed|en:closed|es:cerrado|fr:fermé|it:chiuso|pt:fechado/encerrado|nl:gesloten|pl:zamknięte/nieczynne|cs:zavřeno|tr:kapalı|ru:закрыто|uk:зачинено/закрито|el:κλειστό/κλειστά|ar:مغلق|zh:关门/暂停营业|ja:閉店/休業中/本日休業/準備中|ko:영업 종료/휴무
Toiletten|Toilets|en:toilets/toilet/restroom/restrooms|es:aseos/servicios/baños|fr:toilettes|it:servizi igienici/toilette|pt:casa de banho/banheiro/sanitários|nl:toiletten|pl:toalety/toaleta|cs:záchody/toalety|tr:tuvalet/tuvaletler|ru:туалет|uk:туалет|el:τουαλέτες/τουαλέτα|ar:دورات المياه/دورة مياه/حمام|zh:洗手间/卫生间/厕所/洗手間/廁所|ja:お手洗い/トイレ/便所|ko:화장실
Vorsicht, Rutschgefahr|Caution, slippery floor|en:wet floor/caution wet floor/slippery when wet|es:suelo mojado/peligro suelo mojado/cuidado suelo mojado/piso mojado/cuidado piso mojado|fr:sol glissant/attention sol glissant/sol mouillé|it:pavimento bagnato/attenzione pavimento bagnato|pt:piso molhado/cuidado piso molhado/piso escorregadio|nl:natte vloer/pas op natte vloer/gladde vloer|pl:śliska podłoga/uwaga śliska podłoga/mokra podłoga|cs:mokrá podlaha/pozor mokrá podlaha/kluzká podlaha|tr:kaygan zemin/dikkat kaygan zemin/ıslak zemin|ru:скользкий пол/осторожно скользкий пол/мокрый пол/осторожно мокрый пол|uk:слизька підлога/обережно слизька підлога/мокра підлога|el:ολισθηρό δάπεδο/προσοχή ολισθηρό δάπεδο|ar:أرضية زلقة/انتبه الأرض زلقة/احذر أرضية زلقة|zh:小心地滑/小心路滑|ja:スリップ注意/滑りやすいので注意|ko:미끄럼 주의/미끄럼주의
Vorsicht, bissiger Hund|Beware of the dog|en:beware of the dog/beware of dog|es:cuidado con el perro/perro peligroso|fr:attention au chien/chien méchant/attention chien méchant|it:attenti al cane|pt:cuidado com o cão/cão perigoso|nl:pas op voor de hond|pl:zły pies/uwaga zły pies/uwaga pies|cs:pozor pes/pozor zlý pes|tr:dikkat köpek var/dikkat köpek|ru:злая собака/осторожно злая собака|uk:злий собака/обережно злий собака/обережно злий пес|el:προσοχή σκύλος|ar:احذر الكلب|zh:小心恶犬/内有恶犬|ja:猛犬注意|ko:개조심/맹견 주의
Parken verboten|No parking|en:no parking|es:prohibido aparcar/prohibido estacionar/no aparcar/no estacionar|fr:stationnement interdit/défense de stationner|it:divieto di sosta/vietato parcheggiare/sosta vietata|pt:proibido estacionar/estacionamento proibido|nl:verboden te parkeren/niet parkeren|pl:zakaz parkowania/nie parkować|cs:zákaz parkování/neparkovat|tr:park yapılmaz/park etmek yasaktır|ru:парковка запрещена/стоянка запрещена/не парковаться|uk:паркування заборонено/не паркувати|el:απαγορεύεται η στάθμευση/απαγορεύεται το παρκάρισμα|ar:ممنوع الوقوف|zh:禁止停车/请勿停车/禁止停車|ja:駐車禁止|ko:주차 금지/주차금지
Nicht berühren|Do not touch|en:do not touch/please do not touch|es:no tocar/prohibido tocar|fr:ne pas toucher/défense de toucher/prière de ne pas toucher|it:non toccare/vietato toccare|pt:não tocar/não mexer|nl:niet aanraken|pl:nie dotykać/proszę nie dotykać|cs:nedotýkat se/nedotýkejte se|tr:dokunmayınız/lütfen dokunmayınız|ru:не трогать/руками не трогать|uk:не торкатися/не чіпати|el:μην αγγίζετε|ar:ممنوع اللمس|zh:请勿触摸/禁止触摸/請勿觸摸|ja:触らないでください/手を触れないでください|ko:만지지 마세요/손대지 마시오
Fotografieren verboten|No photography|en:no photography/no photos|es:prohibido hacer fotos/prohibido fotografiar|fr:photos interdites/interdiction de photographier|it:vietato fotografare|pt:proibido fotografar|nl:verboden te fotograferen|pl:zakaz fotografowania|cs:zákaz fotografování/nefotografovat|tr:fotoğraf çekmek yasaktır/fotoğraf çekilmez|ru:фотографировать запрещено/съёмка запрещена|uk:фотографувати заборонено|el:απαγορεύεται η φωτογράφιση|ar:ممنوع التصوير|zh:禁止拍照/请勿拍照|ja:撮影禁止|ko:촬영 금지/사진 촬영 금지
Vorsicht, Stufe|Mind the step|en:mind the step/watch your step|es:cuidado con el escalón|fr:attention à la marche|it:attenzione al gradino/attenti al gradino|pt:cuidado com o degrau|nl:pas op opstapje|pl:uwaga stopień|cs:pozor schod|tr:basamağa dikkat/dikkat basamak|ru:осторожно ступенька/осторожно ступеньки|uk:обережно сходинка|el:προσοχή σκαλοπάτι|zh:小心台阶|ja:段差注意/足元注意|ko:계단 주의
Achtung|Caution|en:caution/warning/attention|es:atención/cuidado/precaución|fr:attention|it:attenzione|pt:atenção/cuidado|nl:let op/pas op|pl:uwaga|cs:pozor|tr:dikkat|ru:внимание/осторожно|uk:увага/обережно|el:προσοχή|ar:انتبه/تحذير|zh:注意/小心|ja:注意|ko:주의
Gefahr|Danger|en:danger|es:peligro|fr:danger|it:pericolo|pt:perigo|nl:gevaar|pl:niebezpieczeństwo|cs:nebezpečí|tr:tehlike|ru:опасно/опасность|uk:небезпечно/небезпека|el:κίνδυνος|ar:خطر|zh:危险/危險|ja:危険|ko:위험
Zu verkaufen|For sale|en:for sale|es:se vende/en venta|fr:à vendre|it:vendesi/in vendita|pt:vende-se/à venda|nl:te koop|pl:na sprzedaż|cs:na prodej|tr:satılık|ru:продаётся|uk:продається|el:πωλείται|ar:للبيع|zh:出售|ko:매매
Zu vermieten|For rent|en:for rent/to let|es:se alquila/en alquiler/se renta|fr:à louer|it:affittasi/in affitto|pt:aluga-se|nl:te huur|pl:do wynajęcia|cs:k pronájmu|tr:kiralık|ru:сдаётся/аренда|uk:здається/оренда|el:ενοικιάζεται|ar:للإيجار|zh:出租/招租|ko:임대
Nur für Personal|Staff only|en:staff only/employees only/authorized personnel only/authorised personnel only|es:solo personal autorizado/sólo personal autorizado|fr:réservé au personnel|it:riservato al personale/solo personale autorizzato|pt:só pessoal autorizado|nl:alleen personeel/alleen voor personeel|pl:tylko dla personelu|cs:pouze pro personál|tr:sadece personel/personelden başkası giremez|ru:только для персонала|uk:тільки для персоналу|zh:员工专用/闲人免进|ja:関係者以外立入禁止/スタッフ専用|ko:관계자 외 출입금지/직원 전용
Außer Betrieb|Out of order|en:out of order/out of service|es:fuera de servicio/no funciona|fr:hors service/en panne|it:fuori servizio/guasto|pt:fora de serviço/avariado|nl:buiten gebruik/defect|pl:awaria/nie działa|cs:mimo provoz|tr:arızalı/hizmet dışı|ru:не работает|uk:не працює|el:εκτός λειτουργίας|zh:暂停使用/故障|ja:故障中|ko:고장
Öffnungszeiten|Opening hours|en:opening hours/business hours|es:horario/horario de apertura|fr:horaires/heures d'ouverture/horaires d'ouverture|it:orario/orario di apertura/orari di apertura|pt:horário/horário de funcionamento|nl:openingstijden/openingsuren|pl:godziny otwarcia|cs:otevírací doba/provozní doba|tr:çalışma saatleri|ru:часы работы/режим работы/время работы|uk:години роботи/графік роботи/час роботи|el:ώρες λειτουργίας/ωράριο|ar:ساعات العمل/أوقات العمل|zh:营业时间/營業時間|ja:営業時間|ko:영업시간/영업 시간
Kasse|Checkout|en:cash desk/checkout/cashier|es:caja|fr:caisse|it:cassa|pt:caixa|nl:kassa|pl:kasa|cs:pokladna|tr:kasa|ru:касса|uk:каса|el:ταμείο|zh:收银台/收銀台|ja:レジ/お会計|ko:계산대
Straße gesperrt|Road closed|en:road closed|es:carretera cortada/calle cortada|fr:route barrée/rue barrée|it:strada chiusa/strada interrotta|pt:estrada cortada/rua cortada|nl:weg afgesloten/straat afgesloten|pl:droga zamknięta|cs:silnice uzavřena|tr:yol kapalı|ru:проезд закрыт/дорога закрыта/проезда нет|uk:проїзд закрито/дорогу закрито|zh:道路封闭/禁止通行|ja:通行止め/通行止|ko:통행 금지
Bitte Tür schließen|Please close the door|en:please close the door/keep door closed|es:cierre la puerta/cierren la puerta por favor|fr:veuillez fermer la porte/fermez la porte svp|it:chiudere la porta/si prega di chiudere la porta|pt:feche a porta/por favor feche a porta|nl:deur sluiten/deur sluiten aub|pl:proszę zamykać drzwi|cs:zavírejte dveře/zavírejte prosím dveře|tr:lütfen kapıyı kapatınız/kapıyı kapatınız|ru:закрывайте дверь/пожалуйста закрывайте дверь|uk:зачиняйте двері/будь ласка зачиняйте двері|el:παρακαλώ κλείστε την πόρτα|zh:请随手关门|ko:문을 닫아주세요
Durchfahrt verboten|No through road|es:prohibido el paso de vehículos|fr:passage interdit aux véhicules|it:divieto di transito|nl:verboden in te rijden|pl:zakaz wjazdu|cs:zákaz vjezdu|tr:araç giremez|ru:въезд запрещён|uk:в'їзд заборонено|zh:禁止驶入|ja:車両進入禁止/進入禁止|ko:진입 금지
`;
/* Ohne Satzzeichen und Akzente vergleichen, die gehen beim Lesen am ehesten verloren. */
function kern(t) {
  return t.toLowerCase().replace(/ı/g, "i").normalize("NFD").replace(/\p{M}/gu, "").replace(/['’\p{P}\p{S}]/gu, " ").replace(/\s+/g, " ").trim();
}
function tafel() {
  if (einmal.tafel) return einmal.tafel;
  var t = einmal.tafel = {};
  TAFEL.trim().split("\n").forEach(function (z) {
    var teile = z.split("|");
    teile.slice(2).forEach(function (s) {
      var code = s.slice(0, 2);
      s.slice(3).split("/").forEach(function (f) { (t[code] = t[code] || {})[kern(f)] = { de: teile[0], en: teile[1] }; });
    });
  });
  t.zh_hant = t.zh;
  return t;
}
/* Ein angehaengtes "9:00 - 18:00" darf dabei stehen. */
function schild(text, von) {
  var m = /^(.*?\p{L})([\s:]*\d[\d\s:.,h–-]*)?$/u.exec(text.replace(/[\s.!。！]+$/, "")), t = tafel()[von];
  var treffer = m && t && t[kern(m[1])];
  return treffer ? { de: treffer.de, en: treffer.en, rest: m[2] ? " " + m[2].replace(/^[\s:]+/, "").trim() : "" } : null;
}
/* Kurze Schilder verwechselt die Spracherkennung leicht, die Tafel nicht. */
function spracheVon(texte, moeglich) {
  var s = sprache(texte.filter(istText).join(". "), moeglich) || "en", best = 0;
  function zahl(code) { return texte.filter(function (t) { return schild(t, code); }).length; }
  best = zahl(s);
  Object.keys(tafel()).forEach(function (code) { var n = zahl(code); if (n > best && code !== "zh_hant") { best = n; s = code; } });
  return s;
}

/* ── Modelle ─────────────────────────────────────────────────────────── */
/* Der Weg zu Mozillas Server haengt manchmal ganz ohne Fehler: kommt zehn
 * Sekunden lang nichts an, wird abgebrochen und neu gefragt, hoechstens dreimal. */
var STILLE = 10000, VERSUCHE = 3;
function laden(url, stand, versuch) {
  var ab = new AbortController(), uhr, da = 0;
  function wach() { clearTimeout(uhr); uhr = setTimeout(function () { ab.abort(); }, STILLE); }
  wach();
  return fetch(url, { signal: ab.signal }).then(function (r) {
    if (!r.ok) throw new Error(url + ": " + r.status);
    var leser = r.body.getReader(), teile = [];
    return (function weiter() {
      wach();
      return leser.read().then(function (x) {
        if (x.done) { clearTimeout(uhr); return new Blob(teile); }
        teile.push(x.value);
        da += x.value.length;
        stand(x.value.length);
        return weiter();
      });
    })();
  }).catch(function (e) {
    clearTimeout(uhr);
    if (versuch >= VERSUCHE) throw e;
    if (da) stand(-da);
    return new Promise(function (ok) { setTimeout(ok, 1000); }).then(function () { return laden(url, stand, versuch + 1); });
  });
}
function datei(url, stand) {
  return laden(url, stand, 1).then(function (blob) {
    return blob.slice(0, 2).arrayBuffer().then(function (k) {
      k = new Uint8Array(k);
      /* Packt der Server die Datei selbst schon aus, ist hier nichts zu tun. */
      if (k[0] !== 0x1f || k[1] !== 0x8b) return blob.arrayBuffer();
      return new Response(blob.stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
    });
  });
}
function hex(puffer) { return Array.from(new Uint8Array(puffer), function (b) { return b.toString(16).padStart(2, "0"); }).join(""); }

function modell(name, eintrag, stand) {
  return modelle[name] = modelle[name] || Promise.all([motor()].concat(eintrag.dateien.map(function (d) {
    return datei(MODELLE + eintrag.ordner + "/" + d, stand);
  }))).then(function (r) {
    var B = r[0].b;
    return crypto.subtle.digest("SHA-256", r[1]).then(function (h) {
      if (hex(h) !== eintrag.pruef) throw new Error(name + ": Pruefsumme");
      function speicher(puffer, raster) {
        var m = new B.AlignedMemory(puffer.byteLength, raster);
        m.getByteArrayView().set(new Uint8Array(puffer));
        return m;
      }
      var woerter = new B.AlignedMemoryList(), paar = name.split("-");
      r.slice(3).forEach(function (v) { woerter.push_back(speicher(v, 64)); });
      /* dieselben Einstellungen wie in Firefox */
      var einst = { "beam-size": 1, normalize: "1.0", "word-penalty": 0, "max-length-break": 128, "mini-batch-words": 1024, workspace: 128, "max-length-factor": "2.0", "skip-cost": true, "cpu-threads": 0, quiet: true, "quiet-translation": true, "gemm-precision": "int8shiftAlphaAll", alignment: "soft" };
      var text = "\n" + Object.keys(einst).map(function (k) { return "            " + k + ": " + einst[k] + "\n"; }).join("") + "            ";
      return new B.TranslationModel(paar[0], paar[1], text, speicher(r[1], 256), speicher(r[2], 64), woerter, null);
    });
  }).catch(function (e) { delete modelle[name]; throw e; });
}

/* ── Uebersetzen ─────────────────────────────────────────────────────── */
var ENDE = { ja: "。", zh: "。", zh_hant: "。", hi: "।", mr: "।", th: "" };

/* Was kein Text ist (Zahlen, Adressen, Pruefsummen, Kuerzel), bleibt stehen. */
function istText(t) {
  if (!/\p{L}{2}|[\u3400-\u9fff]/u.test(t)) return false;
  return /\s/.test(t) || !/[\d@/_\\]|\w\.\w|\w-\w+-\w|^\p{Lu}{1,2}$/u.test(t);
}
/* SCHILDER in normaler Schreibung und mit Punkt: so kennt das Modell Saetze. */
function vorbereiten(t, von) {
  if (/\p{Lu}{4}|\p{Lu}.*\s.*\p{Lu}/u.test(t) && !/\p{Ll}/u.test(t)) {
    t = t.toLocaleLowerCase(von.replace("_", "-"));
    t = t.replace(/\p{L}/u, function (b) { return b.toLocaleUpperCase(von.replace("_", "-")); });
  }
  var punkt = von in ENDE ? ENDE[von] : ".";
  return /[\p{L}\p{M}\d]$/u.test(t) && punkt ? { t: t + punkt, dazu: true } : { t: t, dazu: false };
}

function uebersetzen(a, melden) {
  return liste().then(function (alle) {
    var von = a.von || spracheVon(a.texte, alle), nach = a.nach;
    var kette = von === nach ? [] : von === "en" ? ["en-" + nach] : nach === "en" ? [von + "-en"] : [von + "-en", "en-" + nach];
    if (!kette.length) return { von: von, nach: nach, texte: a.texte };
    if (!kette.every(function (k) { return alle[k]; })) throw new Error("Diese Sprachen gehen leider nicht.");
    var gesamt = kette.reduce(function (s, k) { return s + (modelle[k] ? 0 : alle[k].groesse); }, 0), da = 0;
    function stand(n) {
      da += n;
      melden("Übersetzer wird geladen … " + Math.round(da / 1e6) + " von " + Math.round(gesamt / 1e6) + " MB (nur beim ersten Mal)");
    }
    return Promise.all([motor()].concat(kette.map(function (k) { return modell(k, alle[k], stand); }))).then(function (r) {
      melden("Text wird übersetzt …");
      var aus = a.texte.slice(), frei = [], fest = [];        /* [Nummer, Text, angehaengter Punkt, Rest] */
      a.texte.forEach(function (t, i) {
        /* Zweisprachige Schilder: was schon in der Zielsprache steht, bleibt. */
        if (!istText(t) || (t.length > 15 && /\s/.test(t) && sprache(t, alle) === nach)) return;
        var s = schild(t, von), v = vorbereiten(t, von);
        if (s && s[nach]) aus[i] = s[nach] + s.rest;
        else if (s) fest.push([i, s.en + ".", true, s.rest]);     /* von der englischen Fassung aus weiter */
        else frei.push([i, v.t, v.dazu, ""]);
      });
      function rechnen(liste, m1, m2) {
        if (!liste.length) return;
        var B = r[0].b, texte = new B.VectorString(), wahl = new B.VectorResponseOptions();
        liste.forEach(function (x) { texte.push_back(x[1]); wahl.push_back({ qualityScores: false, alignment: false, html: false }); });
        var antwort = m2 ? r[0].dienst.translateViaPivoting(m1, m2, texte, wahl) : r[0].dienst.translate(m1, texte, wahl);
        liste.forEach(function (x, n) {
          var u = antwort.get(n).getTranslatedText().trim();
          if (x[2]) u = u.replace(/[.。।]$/, "");
          u = u.replace(/^(.+?)[.!]? \1$/, "$1");        /* einzelne Woerter kommen manchmal doppelt */
          if (u) aus[x[0]] = u + x[3];
        });
        antwort.delete();
        texte.delete();
        wahl.delete();
      }
      rechnen(frei, r[1], r[2]);
      rechnen(fest, r[r.length - 1]);
      return { von: von, nach: nach, texte: aus };
    });
  });
}

self.onmessage = function (ev) {
  var a = ev.data;
  function melden(t) { self.postMessage({ nr: a.nr, stand: t }); }
  reihe = reihe.then(function () {
    if (a.art === "uebersetzen") return uebersetzen(a, melden);
    return liste().then(function (l) {
      if (a.art === "liste") return Object.keys(l);
      return a.texte.some(istText) ? spracheVon(a.texte, l) : "";          /* "sprache": ohne Modell, geht sofort */
    });
  }).then(function (wert) { self.postMessage({ nr: a.nr, wert: wert }); }, function (e) { self.postMessage({ nr: a.nr, fehler: String(e && e.message || e) }); });
};
