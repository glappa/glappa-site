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
/* Chinesisch oder Japanisch? Drei alte Zeichensaetze sagen, welche Schreibung
 * jeweils ueblich ist: GB2312 (kurz), Big5 (traditionell), Shift-JIS (Japan). */
function zeichensatz(name, vorn, hinten) {
  var b = [];
  vorn.forEach(function (v) { for (var i = v[0]; i <= v[1]; i++) hinten.forEach(function (h) { for (var j = h[0]; j <= h[1]; j++) b.push(i, j); }); });
  return new Set(new TextDecoder(name).decode(new Uint8Array(b)));
}
function hanSprache(text, haupt) {
  var s = einmal.han = einmal.han || {
    zh: zeichensatz("gbk", [[0xb0, 0xf7]], [[0xa1, 0xfe]]),
    zh_hant: zeichensatz("big5", [[0xa4, 0xc6], [0xc9, 0xf9]], [[0x40, 0x7e], [0xa1, 0xfe]]),
    ja: zeichensatz("shift_jis", [[0x88, 0x97]], [[0x40, 0x7e], [0x80, 0xfc]])
  };
  var han = text.match(/[\u3400-\u9fff]/g) || [], kana = (text.match(/[\u3041-\u30fa]/g) || []).length;
  if (kana > 0.1 * (kana + han.length)) return "ja";
  function fehlen(code) { return han.filter(function (z) { return !s[code].has(z); }).length; }
  return [haupt, "zh", "zh_hant", "ja"].filter(function (x) { return x in s; }).reduce(function (a, b) { return fehlen(b) < fehlen(a) ? b : a; });
}
function anteil(t, re) { return (t.match(re) || []).length / (t.length || 1); }
/* Adressen, Nummern und Kuerzel sagen nichts ueber die Sprache. */
function worte(t) { return t.split(/\s+/).filter(function (w) { return /^\P{L}*[\p{L}\p{M}]+(['’-][\p{L}\p{M}]+)*\P{L}*$/u.test(w) && !/[\d@/_#]|\p{Ll}\p{Lu}/u.test(w); }); }
function sprache(text, moeglich) {
  var t = text.replace(/[^\p{L}\p{M}]/gu, "");
  if (!t) return "";
  if (anteil(t, /[\uac00-\ud7af]/g) > 0.3) return "ko";
  if (anteil(t, /[\u3040-\u30ff\u3400-\u9fff]/g) > 0.3) return hanSprache(t);
  if (anteil(t, /[\u0e00-\u0e7f]/g) > 0.3) return "th";
  if (anteil(t, /[\u0370-\u03ff]/g) > 0.3) return "el";
  if (anteil(t, /[\u0590-\u05ff]/g) > 0.3) return "he";
  if (!self.glappaSprache) importScripts(ORT + "sprache.js");
  var r = self.glappaSprache.detect(worte(text).join(" ").toLowerCase()), punkte = r.getScores(), s = r.language;
  /* Kurzes in Kyrillisch liegt fast gleichauf: ukrainische Buchstaben entscheiden, sonst Russisch */
  if (!r.isReliable() && anteil(t, /[\u0400-\u04ff]/g) > 0.5) {
    if (/[іїєґ]/i.test(t)) s = "uk";
    else if (punkte.ru > punkte[s] - 0.03) s = "ru";
  }
  if (!r.isReliable() && !(punkte[s] > 0.6)) s = "";
  if (s === "mr" && punkte.hi > 0.8 * punkte.mr) s = "hi";
  if (s === "no") s = "nb";
  if (s === "hr" || s === "sr" || s === "bs") s = "hbs";      /* ein Modell fuer alle drei */
  if (s === "en" || moeglich[s + "-en"]) return s;
  return anteil(t, /[\u0400-\u04ff]/g) > 0.5 ? "ru" : anteil(t, /[\u0600-\u06ff]/g) > 0.5 ? "ar" : anteil(t, /[\u0900-\u097f]/g) > 0.5 ? "hi" : "en";
}

/* ── Schildertafel ───────────────────────────────────────────────────────
 * Knappe Aufschriften uebersetzt das Modell oft falsch ("Tirez" -> "Schiessen",
 * "Défense de fumer" -> "Verteidigung des Rauchens"). Die ueblichen stehen
 * darum hier, dazu Gruesse, wie sie in Sprechblasen vorkommen: Deutsch | Englisch | Sprache:Fassung/Fassung ... */
var TAFEL = `
Rauchen verboten|No smoking|en:no smoking|es:prohibido fumar/no fumar|fr:défense de fumer/interdiction de fumer/interdit de fumer/ne pas fumer|it:vietato fumare|pt:proibido fumar/não fumar|nl:verboden te roken/niet roken|pl:zakaz palenia/palenie wzbronione/nie palić|cs:zákaz kouření/kouření zakázáno|tr:sigara içilmez/sigara içmek yasaktır|ru:не курить/курить запрещено/курение запрещено|uk:не палити/палити заборонено/куріння заборонено|el:απαγορεύεται το κάπνισμα|ar:ممنوع التدخين|zh:禁止吸烟/请勿吸烟/禁止吸煙/請勿吸煙|ja:禁煙|ko:금연/흡연 금지|vi:cấm hút thuốc|th:ห้ามสูบบุหรี่|hi:धूम्रपान निषेध/धूम्रपान वर्जित
Kein Zutritt|No entry|en:no entry/do not enter/keep out/no trespassing|es:prohibido el paso/prohibida la entrada/prohibido entrar/no pasar/prohibido pasar|fr:défense d'entrer/entrée interdite/accès interdit/passage interdit|it:vietato l'ingresso/vietato entrare/divieto di accesso/ingresso vietato|pt:proibida a entrada/entrada proibida/proibido entrar|nl:verboden toegang/geen toegang|pl:wstęp wzbroniony/zakaz wstępu/wstęp surowo wzbroniony|cs:vstup zakázán/zákaz vstupu|tr:girilmez/giriş yasaktır/girmek yasaktır|ru:вход воспрещён/вход запрещён/посторонним вход воспрещён|uk:вхід заборонено/стороннім вхід заборонено|el:απαγορεύεται η είσοδος|ar:ممنوع الدخول|zh:禁止入内/禁止进入/请勿入内/禁止入內/禁止進入|ja:立入禁止/立ち入り禁止|ko:출입 금지/출입금지|vi:cấm vào/không vào|th:ห้ามเข้า|hi:प्रवेश निषेध/प्रवेश वर्जित
Notausgang|Emergency exit|en:emergency exit/fire exit|es:salida de emergencia|fr:sortie de secours/issue de secours|it:uscita di emergenza/uscita di sicurezza|pt:saída de emergência|nl:nooduitgang|pl:wyjście ewakuacyjne/wyjście awaryjne|cs:nouzový východ/únikový východ|tr:acil çıkış/yangın çıkışı|ru:запасный выход/запасной выход/аварийный выход|uk:запасний вихід/аварійний вихід|el:έξοδος κινδύνου|ar:مخرج طوارئ/مخرج الطوارئ|zh:紧急出口/安全出口/緊急出口|ja:非常口|ko:비상구|th:ทางออกฉุกเฉิน|vi:lối thoát hiểm|hi:आपातकालीन निकास
Ausgang|Exit|en:exit/way out|es:salida|fr:sortie|it:uscita|pt:saída|nl:uitgang|pl:wyjście|cs:východ|tr:çıkış|ru:выход|uk:вихід|el:έξοδος|ar:خروج/مخرج|zh:出口|ja:出口|ko:출구/나가는 곳|th:ทางออก|vi:lối ra|hi:निकास
Eingang|Entrance|en:entrance/way in|es:entrada|fr:entrée|it:entrata/ingresso|pt:entrada|nl:ingang|pl:wejście|cs:vchod/vstup|tr:giriş|ru:вход|uk:вхід|el:είσοδος|ar:دخول/مدخل|zh:入口|ja:入口/入り口|ko:입구|th:ทางเข้า|vi:lối vào|hi:प्रवेश/प्रवेश द्वार
Drücken|Push|en:push|es:empuje/empujar|fr:poussez/pousser|it:spingere|pt:empurre/empurrar|nl:duwen|pl:pchać|cs:tlačit|tr:itiniz|ru:от себя|uk:від себе|el:ωθήσατε|ar:ادفع|zh:推|ja:押す/押|ko:미세요/미시오
Ziehen|Pull|en:pull|es:tire/tirar/jale|fr:tirez/tirer|it:tirare|pt:puxe/puxar|nl:trekken|pl:ciągnąć|cs:táhnout|tr:çekiniz|ru:на себя/к себе|uk:до себе/на себе|el:έλξατε|ar:اسحب|zh:拉|ja:引く/引|ko:당기세요/당기시오
Geöffnet|Open|en:open|es:abierto|fr:ouvert|it:aperto|pt:aberto|nl:open/geopend|pl:otwarte/czynne|cs:otevřeno|tr:açık|ru:открыто|uk:відчинено/відкрито|el:ανοιχτό/ανοικτό/ανοιχτά|ar:مفتوح|zh:营业中/營業中|ja:営業中|ko:영업중/영업 중|th:เปิด|vi:mở cửa|hi:खुला है/खुला
Geschlossen|Closed|en:closed|es:cerrado|fr:fermé|it:chiuso|pt:fechado/encerrado|nl:gesloten|pl:zamknięte/nieczynne|cs:zavřeno|tr:kapalı|ru:закрыто|uk:зачинено/закрито|el:κλειστό/κλειστά|ar:مغلق|zh:关门/暂停营业|ja:閉店/休業中/本日休業/準備中|ko:영업 종료/휴무|th:ปิด|vi:đóng cửa|hi:बंद है/बंद
Toiletten|Toilets|en:toilets/toilet/restroom/restrooms|es:aseos/servicios/baños|fr:toilettes|it:servizi igienici/toilette|pt:casa de banho/banheiro/sanitários|nl:toiletten|pl:toalety/toaleta|cs:záchody/toalety|tr:tuvalet/tuvaletler|ru:туалет|uk:туалет|el:τουαλέτες/τουαλέτα|ar:دورات المياه/دورة مياه/حمام|zh:洗手间/卫生间/厕所/洗手間/廁所/盥洗室|ja:お手洗い/トイレ/便所|ko:화장실|th:ห้องน้ำ/สุขา|vi:nhà vệ sinh|hi:शौचालय
Vorsicht, Rutschgefahr|Caution, slippery floor|en:wet floor/caution wet floor/slippery when wet|es:suelo mojado/peligro suelo mojado/cuidado suelo mojado/piso mojado/cuidado piso mojado|fr:sol glissant/attention sol glissant/sol mouillé|it:pavimento bagnato/attenzione pavimento bagnato|pt:piso molhado/cuidado piso molhado/piso escorregadio|nl:natte vloer/pas op natte vloer/gladde vloer|pl:śliska podłoga/uwaga śliska podłoga/mokra podłoga|cs:mokrá podlaha/pozor mokrá podlaha/kluzká podlaha|tr:kaygan zemin/dikkat kaygan zemin/ıslak zemin|ru:скользкий пол/осторожно скользкий пол/мокрый пол/осторожно мокрый пол|uk:слизька підлога/обережно слизька підлога/мокра підлога|el:ολισθηρό δάπεδο/προσοχή ολισθηρό δάπεδο|ar:أرضية زلقة/انتبه الأرض زلقة/احذر أرضية زلقة|zh:小心地滑/小心路滑|ja:スリップ注意/滑りやすいので注意|ko:미끄럼 주의/미끄럼주의|th:ระวังพื้นลื่น|vi:coi chừng sàn trơn/cẩn thận sàn trơn
Vorsicht, bissiger Hund|Beware of the dog|en:beware of the dog/beware of dog|es:cuidado con el perro/perro peligroso|fr:attention au chien/chien méchant/attention chien méchant|it:attenti al cane|pt:cuidado com o cão/cão perigoso|nl:pas op voor de hond|pl:zły pies/uwaga zły pies/uwaga pies|cs:pozor pes/pozor zlý pes|tr:dikkat köpek var/dikkat köpek|ru:злая собака/осторожно злая собака|uk:злий собака/обережно злий собака/обережно злий пес|el:προσοχή σκύλος|ar:احذر الكلب|zh:小心恶犬/内有恶犬|ja:猛犬注意|ko:개조심/맹견 주의
Parken verboten|No parking|en:no parking/do not park|es:prohibido aparcar/prohibido estacionar/no aparcar/no estacionar|fr:stationnement interdit/défense de stationner|it:divieto di sosta/vietato parcheggiare/sosta vietata|pt:proibido estacionar/estacionamento proibido|nl:verboden te parkeren/niet parkeren|pl:zakaz parkowania/nie parkować|cs:zákaz parkování/neparkovat|tr:park yapılmaz/park etmek yasaktır|ru:парковка запрещена/стоянка запрещена/не парковаться|uk:паркування заборонено/не паркувати|el:απαγορεύεται η στάθμευση/απαγορεύεται το παρκάρισμα|ar:ممنوع الوقوف|zh:禁止停车/请勿停车/禁止停車/请勿泊车|ja:駐車禁止|ko:주차 금지/주차금지|th:ห้ามจอด/ห้ามจอดรถ|vi:cấm đỗ xe/cấm đậu xe|hi:गाड़ी खड़ी करना मना है
Nicht berühren|Do not touch|en:do not touch/please do not touch|es:no tocar/prohibido tocar|fr:ne pas toucher/défense de toucher/prière de ne pas toucher|it:non toccare/vietato toccare|pt:não tocar/não mexer|nl:niet aanraken|pl:nie dotykać/proszę nie dotykać|cs:nedotýkat se/nedotýkejte se|tr:dokunmayınız/lütfen dokunmayınız|ru:не трогать/руками не трогать|uk:не торкатися/не чіпати|el:μην αγγίζετε|ar:ممنوع اللمس|zh:请勿触摸/禁止触摸/請勿觸摸|ja:触らないでください/手を触れないでください|ko:만지지 마세요/손대지 마시오|th:ห้ามจับ/ห้ามแตะต้อง|vi:cấm sờ vào/không chạm vào
Fotografieren verboten|No photography|en:no photography/no photos/no pictures/no photography allowed|es:prohibido hacer fotos/prohibido fotografiar|fr:photos interdites/interdiction de photographier|it:vietato fotografare|pt:proibido fotografar|nl:verboden te fotograferen|pl:zakaz fotografowania|cs:zákaz fotografování/nefotografovat|tr:fotoğraf çekmek yasaktır/fotoğraf çekilmez|ru:фотографировать запрещено/съёмка запрещена|uk:фотографувати заборонено|el:απαγορεύεται η φωτογράφιση|ar:ممنوع التصوير|zh:禁止拍照/请勿拍照/请勿摄影/禁止摄影/請勿攝影|ja:撮影禁止/写真撮影禁止|ko:촬영 금지/사진 촬영 금지|th:ห้ามถ่ายรูป|vi:cấm chụp ảnh
Vorsicht, Stufe|Mind the step|en:mind the step/watch your step|es:cuidado con el escalón|fr:attention à la marche|it:attenzione al gradino/attenti al gradino|pt:cuidado com o degrau|nl:pas op opstapje|pl:uwaga stopień|cs:pozor schod|tr:basamağa dikkat/dikkat basamak|ru:осторожно ступенька/осторожно ступеньки|uk:обережно сходинка|el:προσοχή σκαλοπάτι/προσοχή στο σκαλοπάτι|zh:小心台阶|ja:段差注意/足元注意|ko:계단 주의
Achtung|Caution|en:caution/warning/attention|es:atención/cuidado/precaución|fr:attention|it:attenzione|pt:atenção/cuidado|nl:let op/pas op|pl:uwaga|cs:pozor|tr:dikkat|ru:внимание/осторожно|uk:увага/обережно|el:προσοχή|ar:انتبه/تحذير/إنتبه/احذر/حذر|zh:注意/小心/警告/当心|ja:注意|ko:주의|th:ระวัง/คำเตือน|vi:chú ý/cảnh báo|hi:सावधान/चेतावनी
Gefahr|Danger|en:danger|es:peligro|fr:danger|it:pericolo|pt:perigo|nl:gevaar|pl:niebezpieczeństwo|cs:nebezpečí|tr:tehlike|ru:опасно/опасность|uk:небезпечно/небезпека|el:κίνδυνος|ar:خطر|zh:危险/危險|ja:危険|ko:위험|th:อันตราย|vi:nguy hiểm|hi:खतरा
Zu verkaufen|For sale|en:for sale|es:se vende/en venta|fr:à vendre|it:vendesi/in vendita|pt:vende-se/à venda|nl:te koop|pl:na sprzedaż|cs:na prodej|tr:satılık|ru:продаётся|uk:продається|el:πωλείται|ar:للبيع|zh:出售|ko:매매
Zu vermieten|For rent|en:for rent/to let|es:se alquila/en alquiler/se renta|fr:à louer|it:affittasi/in affitto|pt:aluga-se|nl:te huur|pl:do wynajęcia|cs:k pronájmu|tr:kiralık|ru:сдаётся/аренда|uk:здається/оренда|el:ενοικιάζεται|ar:للإيجار|zh:出租/招租|ko:임대
Nur für Personal|Staff only|en:staff only/employees only|fr:réservé au personnel|it:riservato al personale|nl:alleen personeel/alleen voor personeel|pl:tylko dla personelu|cs:pouze pro personál|tr:sadece personel/personelden başkası giremez|ru:только для персонала|uk:тільки для персоналу|zh:员工专用|ja:スタッフ専用|ko:직원 전용
Zutritt nur für Befugte|Authorized persons only|en:authorized persons only/authorised persons only/authorized personnel only/authorised personnel only/no unauthorized entry|es:solo personal autorizado/sólo personal autorizado|fr:accès réservé aux personnes autorisées|it:solo personale autorizzato/vietato l'ingresso ai non addetti ai lavori|pt:só pessoal autorizado|pl:osobom nieupoważnionym wstęp wzbroniony/nieupoważnionym wstęp wzbroniony|cs:nepovolaným vstup zakázán|zh:闲人免进/非工作人员禁止入内/閒人免進|ja:関係者以外立入禁止/関係者以外立ち入り禁止|ko:관계자 외 출입금지/관계자외 출입금지|vi:không phận sự miễn vào/không phận sự cấm vào
Außer Betrieb|Out of order|en:out of order/out of service|es:fuera de servicio/no funciona|fr:hors service/en panne|it:fuori servizio/guasto|pt:fora de serviço/avariado|nl:buiten gebruik/defect|pl:awaria/nie działa|cs:mimo provoz|tr:arızalı/hizmet dışı|ru:не работает|uk:не працює|el:εκτός λειτουργίας|zh:暂停使用/故障|ja:故障中|ko:고장
Öffnungszeiten|Opening hours|en:opening hours/business hours|es:horario/horario de apertura|fr:horaires/heures d'ouverture/horaires d'ouverture|it:orario/orario di apertura/orari di apertura|pt:horário/horário de funcionamento|nl:openingstijden/openingsuren|pl:godziny otwarcia|cs:otevírací doba/provozní doba|tr:çalışma saatleri|ru:часы работы/режим работы/время работы|uk:години роботи/графік роботи/час роботи|el:ώρες λειτουργίας/ωράριο|ar:ساعات العمل/أوقات العمل|zh:营业时间/營業時間|ja:営業時間|ko:영업시간/영업 시간
Kasse|Checkout|en:cash desk/checkout/cashier|es:caja|fr:caisse|it:cassa|pt:caixa|nl:kassa|pl:kasa|cs:pokladna|tr:kasa|ru:касса|uk:каса|el:ταμείο|zh:收银台/收銀台|ja:レジ/お会計|ko:계산대
Straße gesperrt|Road closed|en:road closed|es:carretera cortada/calle cortada|fr:route barrée/rue barrée|it:strada chiusa/strada interrotta|pt:estrada cortada/rua cortada|nl:weg afgesloten/straat afgesloten|pl:droga zamknięta|cs:silnice uzavřena|tr:yol kapalı|ru:проезд закрыт/дорога закрыта/проезда нет|uk:проїзд закрито/дорогу закрито|zh:道路封闭/禁止通行|ja:通行止め/通行止|ko:통행 금지
Bitte Tür schließen|Please close the door|en:please close the door/keep door closed|es:cierre la puerta/cierren la puerta por favor|fr:veuillez fermer la porte/fermez la porte svp|it:chiudere la porta/si prega di chiudere la porta|pt:feche a porta/por favor feche a porta|nl:deur sluiten/deur sluiten aub|pl:proszę zamykać drzwi|cs:zavírejte dveře/zavírejte prosím dveře|tr:lütfen kapıyı kapatınız/kapıyı kapatınız|ru:закрывайте дверь/пожалуйста закрывайте дверь|uk:зачиняйте двері/будь ласка зачиняйте двері|el:παρακαλώ κλείστε την πόρτα|zh:请随手关门|ko:문을 닫아주세요
Durchfahrt verboten|No through road|es:prohibido el paso de vehículos/entrada prohibida a vehículos/prohibida la entrada a vehículos|fr:passage interdit aux véhicules|it:divieto di transito|nl:verboden in te rijden|pl:zakaz wjazdu|cs:zákaz vjezdu|tr:araç giremez|ru:въезд запрещён|uk:в'їзд заборонено|zh:禁止驶入|ja:車両進入禁止/進入禁止|ko:진입 금지
Stopp|Stop|en:stop|es:alto/pare|fr:arrêt|pt:pare|tr:dur|ru:стоп|uk:стоп|ar:قف|zh:停|ja:止まれ|ko:정지/멈춤|th:หยุด|vi:dừng lại
Einbahnstraße|One way|en:one way|es:sentido único|fr:sens unique|it:senso unico|zh:单行道/單行道|ja:一方通行|ko:일방통행
Kopf einziehen|Mind your head|en:mind the head/mind your head/watch your head|es:cuidado con la cabeza|fr:attention à la tête|it:attenzione alla testa|el:προσοχή χαμηλό σημείο|zh:小心碰头|ja:頭上注意|ko:머리 조심
Bauarbeiten|Construction work|en:under construction/men at work/men working|zh:正在施工/前方施工|ja:工事中|ko:공사 중/공사중|ru:ведутся работы|uk:ведуться роботи|ar:رجال يعملون|th:กำลังก่อสร้าง
Videoüberwachung|Video surveillance|en:cctv in operation|es:zona videovigilada|fr:sous vidéosurveillance|it:area videosorvegliata|pl:teren monitorowany/obiekt monitorowany|cs:objekt je monitorován|ru:ведётся видеонаблюдение|uk:ведеться відеоспостереження
Privatgelände|Private property|en:private property|es:propiedad privada|fr:propriété privée|it:proprietà privata|pt:propriedade privada|pl:teren prywatny|cs:soukromý pozemek|ru:частная территория|uk:приватна територія
Gebetsraum|Prayer room|en:prayer room/prayer rooms|ar:مصلى|tr:mescit
Vorsicht, Hochspannung|Danger, high voltage|en:high voltage/danger high voltage|es:alta tensión/alto voltaje|fr:haute tension|it:alta tensione|pl:wysokie napięcie|cs:vysoké napětí|tr:yüksek gerilim|ru:высокое напряжение|uk:висока напруга|zh:高压危险/高壓危險|ja:高電圧|ko:고전압|th:ไฟฟ้าแรงสูง
Vorsicht, Stromschlag|Danger, electric shock|zh:当心触电/小心触电/有电危险/當心觸電/小心觸電|ja:感電注意|ko:감전 주의/감전주의
Absturzgefahr|Danger of falling|zh:当心坠落/小心坠落/當心墜落|ja:墜落注意/転落注意|ko:추락 주의/추락주의
Raucherbereich|Smoking area|en:smoking area/smoking room|es:zona de fumadores|fr:zone fumeurs/espace fumeurs|it:area fumatori|zh:吸烟区/吸煙區/吸烟室|ja:喫煙所/喫煙室/喫煙コーナー|ko:흡연구역/흡연실
Nichtraucherbereich|Non-smoking area|en:non-smoking area/no smoking area|es:zona de no fumadores|fr:zone non fumeurs|it:area non fumatori|zh:无烟区/禁烟区/禁煙區|ja:禁煙エリア/禁煙席|ko:금연구역
Gefahrenbereich|Danger zone|en:danger zone|es:zona peligrosa|fr:zone dangereuse|it:zona pericolosa|pl:strefa niebezpieczna|ru:опасная зона|uk:небезпечна зона
Schwimmen verboten|No swimming|en:no swimming|es:prohibido bañarse/prohibido nadar|fr:baignade interdite|it:divieto di balneazione|pl:zakaz kąpieli|ru:купаться запрещено/купание запрещено|uk:купатися заборонено|zh:禁止游泳|ja:遊泳禁止|ko:수영 금지/수영금지|th:ห้ามว่ายน้ำ|vi:cấm bơi
Angeln verboten|No fishing|en:no fishing|es:prohibido pescar|fr:pêche interdite|it:divieto di pesca|zh:禁止捕鱼/禁止钓鱼/禁止釣魚|ja:釣り禁止|ko:낚시 금지/낚시금지
Hallo|Hello|en:hello|es:hola|it:ciao|pt:olá|pl:cześć|cs:ahoj|tr:merhaba|ru:привет/здравствуйте|uk:привіт|el:γεια/γεια σου|ar:مرحبا|hi:नमस्ते|zh:你好/您好|ja:こんにちは|ko:안녕/안녕하세요|th:สวัสดี/สวัสดีครับ/สวัสดีค่ะ|vi:xin chào
Danke|Thank you|en:thank you/thanks|es:gracias|fr:merci|it:grazie|pt:obrigado/obrigada|nl:dank je|pl:dziękuję|cs:děkuji|tr:teşekkürler/teşekkür ederim|ru:спасибо|uk:дякую|el:ευχαριστώ|ar:شكرا|hi:धन्यवाद|zh:谢谢/谢谢你/謝謝|ja:ありがとう/ありがとうございます|ko:고마워/고맙습니다/감사합니다|th:ขอบคุณ|vi:cảm ơn
Guten Morgen|Good morning|es:buenos días|it:buongiorno|pl:dzień dobry|ru:доброе утро|uk:доброго ранку|el:καλημέρα|ar:صباح الخير|hi:सुप्रभात|zh:早上好/早安|ja:おはよう/おはようございます|ko:좋은 아침|vi:chào buổi sáng
Gute Nacht|Good night|es:buenas noches|fr:bonne nuit|it:buonanotte|pl:dobranoc|ru:спокойной ночи|uk:на добраніч|el:καληνύχτα|ar:تصبح على خير|hi:शुभ रात्रि|zh:晚安|ja:おやすみ/おやすみなさい|ko:잘 자/안녕히 주무세요|th:ราตรีสวัสดิ์|vi:chúc ngủ ngon
Alles Gute zum Geburtstag|Happy birthday|en:happy birthday|es:feliz cumpleaños|fr:joyeux anniversaire|it:buon compleanno|pt:feliz aniversário|nl:gefeliciteerd met je verjaardag|pl:wszystkiego najlepszego z okazji urodzin|cs:všechno nejlepší k narozeninám|tr:doğum günün kutlu olsun|ru:с днём рождения|uk:з днем народження|el:χρόνια πολλά|ar:عيد ميلاد سعيد|hi:जन्मदिन मुबारक|zh:生日快乐/祝你生日快乐/生日快樂|ja:誕生日おめでとう/お誕生日おめでとう/お誕生日おめでとうございます|ko:생일 축하해/생일 축하합니다|th:สุขสันต์วันเกิด|vi:chúc mừng sinh nhật
Ich liebe dich|I love you|en:i love you|es:te amo/te quiero|fr:je t'aime|it:ti amo|pt:eu te amo/amo-te|nl:ik hou van jou|pl:kocham cię|cs:miluji tě|tr:seni seviyorum|ru:я тебя люблю/я люблю тебя|uk:я тебе кохаю/я кохаю тебе|el:σ'αγαπώ|ar:أحبك|hi:मैं तुमसे प्यार करता हूँ|zh:我爱你/我愛你|ja:愛してる/愛しています|ko:사랑해/사랑해요|th:ฉันรักคุณ|vi:anh yêu em/em yêu anh
Willkommen|Welcome|en:welcome|es:bienvenidos|fr:bienvenue|it:benvenuti|pt:bem-vindos|nl:welkom|pl:witamy|cs:vítejte|tr:hoş geldiniz|ru:добро пожаловать|uk:ласкаво просимо|el:καλώς ήρθατε|ar:أهلا وسهلا|zh:欢迎/欢迎光临/歡迎光臨|ja:ようこそ/いらっしゃいませ|ko:환영합니다/어서 오세요|th:ยินดีต้อนรับ|vi:chào mừng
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
  var m = /^(.*?[\p{L}\p{M}])([\s:]*\d[\d\s:.,h–-]*)?$/u.exec(text.replace(/[\s.!。！]+$/, "")), t = tafel()[von];
  var treffer = m && t && t[kern(m[1])];
  return treffer ? { de: treffer.de, en: treffer.en, rest: m[2] ? " " + m[2].replace(/^[\s:]+/, "").trim() : "" } : null;
}
/* ── Welcher Absatz ist in welcher Sprache? ──────────────────────────── */
var KLASSEN = { Hani: /[\u3040-\u30ff\u3400-\u9fff]/g, Hang: /[\uac00-\ud7af]/g, Cyrl: /[\u0400-\u052f]/g, Grek: /[\u0370-\u03ff\u1f00-\u1fff]/g, Arab: /[\u0600-\u06ff]/g, Hebr: /[\u0590-\u05ff]/g, Thai: /[\u0e00-\u0e7f]/g, Deva: /[\u0900-\u097f]/g, Latn: /\p{Script=Latin}/gu };
/* Ein chinesisches oder koreanisches Zeichen sagt so viel wie ein paar Buchstaben. */
function gewicht(t, k) { return (t.match(KLASSEN[k]) || []).length * (k === "Hani" || k === "Hang" ? 3 : 1); }
function klasse(t) { return Object.keys(KLASSEN).reduce(function (a, b) { return gewicht(t, b) > gewicht(t, a) ? b : a; }, "Latn"); }
function klasseVon(code) {
  if (code === "hbs") return "Latn";
  var s = new Intl.Locale(code.replace("_", "-")).maximize().script;
  return /^(Hans|Hant|Jpan)$/.test(s) ? "Hani" : s === "Kore" ? "Hang" : s;
}
/* Kurze Schilder verwechselt die Spracherkennung leicht, die Tafel nicht. */
function hauptsprache(texte, moeglich) {
  var s = sprache(texte.join(". "), moeglich) || "en", best = 0;
  function zahl(code) { return texte.filter(function (t) { return schild(t, code); }).length; }
  best = zahl(s);
  Object.keys(tafel()).forEach(function (code) { var n = zahl(code); if (n > best && n * 2 >= texte.length && code !== "zh_hant") { best = n; s = code; } });
  return s;
}
/* Weicht ein Absatz von der Hauptsprache ab? Das zaehlt bei bekannten Schildern
 * und ab einem kurzen Satz, einzelne Woerter erkennt keiner sicher. */
function eigene(t, haupt, moeglich) {
  if (schild(t, haupt)) return haupt;
  var k = klasseVon(haupt), tafeln = Object.keys(tafel()).filter(function (c) { return c !== "zh_hant" && klasseVon(c) === k && schild(t, c); });
  if (tafeln.length) return tafeln[0];
  if (k === "Hani") return hanSprache(t, haupt);
  if (worte(t).length < 4 || t.length < 16) return haupt;
  var s = sprache(t, moeglich);
  if (s === haupt || klasseVon(s) !== k) return haupt;
  var r = self.glappaSprache.detect(worte(t).join(" ").toLowerCase()), p = r.getScores();
  function punkte(code) { return Math.max.apply(0, (code === "hbs" ? ["hr", "sr", "bs"] : code === "nb" ? ["no"] : [code]).map(function (c) { return p[c] || 0; })); }
  return r.isReliable() && punkte(s) > punkte(haupt) + 0.05 ? s : haupt;
}
/* Je Text ein Kuerzel, "" = kein Text. fest: von Hand gewaehlt, gilt fuer alles
 * in dieser Schrift. bekannt: was im ganzen Bild vorkommt. */
function zuordnen(texte, fest, bekannt, moeglich) {
  var gruppen = {}, codes = texte.map(function () { return ""; });
  texte.forEach(function (t, i) { if (istText(t)) { var k = klasse(t); (gruppen[k] = gruppen[k] || []).push(i); } });
  Object.keys(gruppen).forEach(function (k) {
    var liste = gruppen[k], wahl = (bekannt || []).filter(function (c) { return klasseVon(c) === k; });
    var haupt = fest && klasseVon(fest) === k ? fest : wahl.length === 1 ? wahl[0] : "";
    if (haupt) { liste.forEach(function (i) { codes[i] = haupt; }); return; }
    haupt = hauptsprache(liste.map(function (i) { return texte[i]; }), moeglich);
    liste.forEach(function (i) {
      codes[i] = eigene(texte[i], haupt, moeglich);
      if (wahl.length && wahl.indexOf(codes[i]) < 0) codes[i] = wahl[0];
    });
  });
  return codes;
}
/* Die Sprachen darin, die haeufigste zuerst */
function rangliste(texte, codes) {
  var summe = {};
  codes.forEach(function (c, i) { if (c) summe[c] = (summe[c] || 0) + gewicht(texte[i], klasse(texte[i])); });
  return Object.keys(summe).sort(function (a, b) { return summe[b] - summe[a]; });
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
      var woerter = new B.AlignedMemoryList(), paar = name.split("-").map(function (x) { return x.replace("_", "-"); });       /* zh_hant heisst dort zh-hant */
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
  if (!/\p{L}\p{M}*\p{L}|[\u3400-\u9fff]/u.test(t)) return false;       /* Hindi setzt Zeichen zwischen die Buchstaben */
  if (anteil(t, /[\u3040-\u30ff\u3400-\u9fff\u0e00-\u0e7f]/g) >= 0.5) return true;       /* 13年… : diese Schriften haben keine Luecken */
  return /\s/.test(t) || !/[\d@/_\\]|\w\.\w|\w-\w+-\w|^\p{Lu}{1,2}$/u.test(t);
}
/* SCHILDER in normaler Schreibung und mit Punkt: so kennt das Modell Saetze.
 * Namen von Sprachen und Voelkern bleiben im Englischen gross, sonst wird aus
 * "I DON'T SPEAK MANDARIN" die Frucht. */
var EIGENNAMEN = /\b(i|mandarin|chinese|cantonese|japanese|korean|english|german|french|spanish|italian|portuguese|dutch|polish|russian|ukrainian|turkish|arabic|greek|hindi|thai|vietnamese|swedish|danish|norwegian|finnish|hungarian|romanian|czech|american|british|european|asian|african|indian)\b/g;
function vorbereiten(t, von) {
  if (/\p{Lu}{4}|\p{Lu}.*\s.*\p{Lu}/u.test(t) && !/\p{Ll}/u.test(t)) {
    t = t.toLocaleLowerCase(von.replace("_", "-"));
    t = t.replace(/\p{L}/u, function (b) { return b.toLocaleUpperCase(von.replace("_", "-")); });
    if (von === "en") t = t.replace(EIGENNAMEN, function (w) { return w.charAt(0).toUpperCase() + w.slice(1); });
  }
  var punkt = von in ENDE ? ENDE[von] : ".";
  return /[\p{L}\p{M}\d]$/u.test(t) && punkt ? { t: t + punkt, dazu: true } : { t: t, dazu: false };
}

function uebersetzen(a, melden) {
  return liste().then(function (alle) {
    var nach = a.nach, codes = zuordnen(a.texte, a.von, a.bekannt, alle), von = rangliste(a.texte, codes), aus = a.texte.slice(), fehlt = [];
    function kette(code) { return code === "en" ? ["en-" + nach] : nach === "en" ? [code + "-en"] : [code + "-en", "en-" + nach]; }
    var dran = von.filter(function (code) {
      if (code === nach) return false;
      if (kette(code).every(function (k) { return alle[k]; })) return true;
      fehlt.push(code);
      return false;
    });
    if (!dran.length && fehlt.length) throw new Error("Diese Sprachen gehen leider nicht.");
    var gebraucht = {}, da = 0, gesamt = 0, fehler = null;
    dran.forEach(function (code) { kette(code).forEach(function (k) { gebraucht[k] = (gebraucht[k] || 0) + 1; }); });
    Object.keys(gebraucht).forEach(function (k) { if (!modelle[k]) gesamt += alle[k].groesse; });
    function stand(n) {
      da += n;
      melden("Übersetzer wird geladen … " + Math.round(da / 1e6) + " von " + Math.round(gesamt / 1e6) + " MB (nur beim ersten Mal)");
    }
    /* Viele Sprachen braeuchten zu viel Speicher: hoechstens vier Modelle
     * zugleich, das aelteste gerade nicht gebrauchte geht zuerst. */
    function platz(weg) {
      var da = Object.keys(modelle), neu = weg.filter(function (k) { return !modelle[k]; }).length;
      return Promise.all(da.filter(function (k) { return weg.indexOf(k) < 0 && !gebraucht[k]; }).slice(0, Math.max(0, da.length + neu - 4)).map(function (k) {
        var m = modelle[k];
        delete modelle[k];
        return m.then(function (x) { x.delete(); });
      }));
    }
    function einzeln(code) {
      var weg = kette(code);
      return platz(weg).then(function () {
        return Promise.all([motor()].concat(weg.map(function (k) { return modell(k, alle[k], stand); })));
      }).then(function (r) {
        melden("Text wird übersetzt …");
        rechnen(r, code);
        weg.forEach(function (k) { gebraucht[k]--; });
      });
    }
    function rechnen(r, code) {
      var frei = [], fest = [];        /* [Nummer, Text, angehaengter Punkt, Rest] */
      a.texte.forEach(function (t, i) {
        if (codes[i] !== code) return;
        var s = schild(t, code), v = vorbereiten(t, code);
        if (s && s[nach]) aus[i] = s[nach] + s.rest;
        else if (s) fest.push([i, s.en + ".", true, s.rest]);     /* von der englischen Fassung aus weiter */
        else frei.push([i, v.t, v.dazu, ""]);
      });
      function lauf(liste, m1, m2) {
        if (!liste.length) return;
        var B = r[0].b, texte = new B.VectorString(), wahl = new B.VectorResponseOptions();
        liste.forEach(function (x) { texte.push_back(x[1]); wahl.push_back({ qualityScores: false, alignment: false, html: false }); });
        var antwort = m2 ? r[0].dienst.translateViaPivoting(m1, m2, texte, wahl) : r[0].dienst.translate(m1, texte, wahl);
        liste.forEach(function (x, n) {
          var u = antwort.get(n).getTranslatedText().trim();
          if (x[2]) u = u.replace(/[.。।]$/, "");
          u = u.replace(/^(.+?)[.!]? \1$/, "$1");        /* einzelne Woerter kommen manchmal doppelt */
          if (!/^in\b|:/i.test(x[1])) u = u.replace(/^In: /, "");       /* so faengt es manchmal bei Namen an */
          /* "Hue. Hue. Hue": da ist das Modell gescheitert, dann lieber das Original */
          if (/^(\S+)( \1){2,}$/.test(kern(u)) && !/(.+)\s*\1\s*\1/.test(kern(x[1]))) return;
          if (u) aus[x[0]] = u + x[3];
        });
        antwort.delete();
        texte.delete();
        wahl.delete();
      }
      lauf(frei, r[1], r[2]);
      lauf(fest, r[r.length - 1]);
    }
    /* Eine Sprache nach der anderen. Klappt eine nicht, kommen die anderen trotzdem. */
    return dran.reduce(function (p, code) {
      return p.then(function () { return einzeln(code); }).catch(function (e) {
        if (abgestuerzt(e)) throw e;
        fehler = e;
        fehlt.push(code);
      });
    }, Promise.resolve()).then(function () {
      if (fehler && dran.every(function (code) { return fehlt.indexOf(code) >= 0; })) throw fehler;
      return { von: von, nach: nach, texte: aus, fehlt: fehlt };
    });
  });
}

/* Etwa jede hundertste Uebersetzung stuerzt Bergamot ab ("memory access out of
 * bounds"), danach ist sein Speicher hin. glappa-ueb.js startet dann neu. */
function abgestuerzt(e) { return e instanceof WebAssembly.RuntimeError || /^bergamot$/.test(e && e.message); }

self.onmessage = function (ev) {
  var a = ev.data;
  function melden(t) { self.postMessage({ nr: a.nr, stand: t }); }
  reihe = reihe.then(function () {
    if (a.art === "uebersetzen") return uebersetzen(a, melden);
    return liste().then(function (l) {
      if (a.art === "liste") return Object.keys(l);
      return rangliste(a.texte, zuordnen(a.texte, "", [], l));          /* "sprache": ohne Modell, geht sofort */
    });
  }).then(function (wert) { self.postMessage({ nr: a.nr, wert: wert }); }, function (e) { self.postMessage({ nr: a.nr, fehler: String(e && e.message || e), kaputt: abgestuerzt(e) }); });
};
