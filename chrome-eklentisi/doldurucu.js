// Başvuru Masası Yardımcısı: sayfadaki başvuru formunu tanır ve doldurur.
// Bu dosya başvuru sayfasına, yalnız eklentinin "Formu doldur" düğmesine basıldığında eklenir.
// Kural: gönder, ileri ya da başvur düğmesine ASLA basmaz. Onay kutularını ASLA işaretlemez.
(function () {
  "use strict";
  if (window.__basvuruMasasi) return;

  var YESIL = "#2e7d4f", SARI = "#b7791f", KIRMIZI = "#b3392b";
  var HARF = { "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u" };

  function katla(s) {
    return (s || "").toLocaleLowerCase("tr").normalize("NFKC")
      .replace(/[çğıöşüâîû]/g, function (c) { return HARF[c]; })
      .replace(/[_\-\[\]().:*?/|]+/g, " ").replace(/\s+/g, " ").trim();
  }

  function gorunur(el) {
    if (!el.isConnected) return false;
    var r = el.getBoundingClientRect();
    var st = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && st.visibility !== "hidden" && st.display !== "none" && st.opacity !== "0";
  }

  function kisalt(s, n) {
    s = (s || "").replace(/\s+/g, " ").trim();
    return s.length > n ? s.slice(0, n - 1) + "…" : s;
  }

  // Etiketi bağlanmamış kutular için: kutudan önce gelen en yakın etiket ya da soru yazısı
  function oncekiEtiket(el) {
    var p = el.parentElement;
    for (var k = 0; k < 5 && p; k++, p = p.parentElement) {
      var adaylar = p.querySelectorAll("label, legend, h3, h4, [class*='label' i], [class*='question' i]");
      var secilen = null;
      for (var j = 0; j < adaylar.length; j++) {
        var a = adaylar[j];
        if (a.contains(el)) continue;
        if (!(a.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)) continue;
        if (a.tagName === "LABEL" && a.htmlFor && a.htmlFor !== el.id) continue; // başka kutunun etiketi
        var y = (a.innerText || "").trim();
        if (y.length > 1 && y.length < 300) secilen = y;
      }
      if (secilen) return secilen;
    }
    return "";
  }

  // Bir form kutusunun ne sorduğunu anlatan bütün yazılar: etiket, yer tutucu, ad, yakındaki başlık
  function ipuclari(el) {
    var etiket = [];
    var teknik = [];
    if (el.labels) for (var i = 0; i < el.labels.length; i++) etiket.push(el.labels[i].innerText);
    var al = el.getAttribute("aria-label");
    if (al) etiket.push(al);
    var lb = el.getAttribute("aria-labelledby");
    if (lb) lb.split(/\s+/).forEach(function (id) {
      var x = document.getElementById(id);
      if (x) etiket.push(x.innerText);
    });
    var zayif = false;
    if (!etiket.join("").trim() && !el.placeholder) {
      var once = oncekiEtiket(el);
      if (once) { etiket.push(once); zayif = true; }
    }
    var yerTutucu = el.placeholder || "";
    ["name", "id", "autocomplete", "data-qa", "data-testid", "data-automation-id", "data-ui", "title"].forEach(function (ad) {
      var v = el.getAttribute(ad);
      if (v) { teknik.push(v); if (/[a-z][A-Z]/.test(v)) teknik.push(v.replace(/([a-z])([A-Z])/g, "$1 $2")); }
    });
    var gorunen = etiket.join(" | ").trim() || yerTutucu || (el.type === "file" ? "Dosya kutusu" : teknik.join(" "));
    return {
      gorunen: kisalt(gorunen, 70),
      etiketUzunlugu: etiket.join(" ").trim().length,
      metin: " " + katla(etiket.concat([yerTutucu], teknik).join(" | ")) + " ",
      teknik: " " + katla(teknik.join(" | ")) + " ",
      zayif: zayif,
    };
  }

  // Seçenek grubunun sorusu: radyo ve onay kutularında seçeneğin değil sorunun adı gösterilir
  function grupSorusu(el) {
    var alan = el.closest("fieldset");
    var leg = alan && alan.querySelector("legend");
    if (leg && leg.innerText.trim()) return leg.innerText.trim();
    var grup = el.closest("[role=radiogroup], [role=group]");
    if (grup) {
      var g = grup.getAttribute("aria-label") || "";
      var lb = grup.getAttribute("aria-labelledby");
      if (!g && lb) g = lb.split(/\s+/).map(function (id) { var x = document.getElementById(id); return x ? x.innerText : ""; }).join(" ");
      if (g.trim()) return g.trim();
    }
    if (el.name) {
      var kap = el.parentElement;
      var secici = 'input[name="' + (window.CSS && CSS.escape ? CSS.escape(el.name) : el.name) + '"]';
      for (var i = 0; i < 6 && kap && kap.querySelectorAll(secici).length < 2; i++) kap = kap.parentElement;
      if (kap) { var once = oncekiEtiket(kap); if (once) return once; }
    }
    return "";
  }

  function zorunlu(el, ip) {
    return el.required || el.getAttribute("aria-required") === "true" || /\*/.test(ip.gorunen);
  }

  var SEN_DOLDUR = /maas|salary|ucret|compensation|expected pay|beklenti|gross|brut|dogum|birth|cinsiyet|gender|uyruk|nationality|kimlik|identity|ssn|military|askerlik|ehliyet|driving|licen[cs]e|sponsor|visa|vize|notice|ihbar|start date|baslama|availability|musait|adres|address|referans|reference|engel|disab|veteran|race|ethnic|pronoun/;

  // Maaş kutusu: profildeki beklenti yazılır. Brüt soruyorsa rakam kullanıcıya kalır (beklenti aylık net)
  var MAAS = /maas|salary|ucret|compensation|expected pay/;
  var BRUT = /gross|brut/;

  var KAYNAK = /heard? about|how (did )?you (hear|heard|find|found)|nereden (duy|ogren)|referral source|basvuru kaynagi/;
  var LISTE_KUTUSU = function (el) {
    return el.getAttribute("role") === "combobox" || (el.getAttribute("aria-autocomplete") || "") === "list";
  };

  // Bir kutunun türü: hangi bilgiyle doldurulacağı ya da kullanıcıya mı kalacağı
  function tur(el, ip, tekDosya) {
    var tip = (el.type || "").toLowerCase();
    var t = ip.metin;
    if (tip === "file") {
      if (/cover|on yazi|onyazi|motivation|motivasyon|ust yazi/.test(t)) return "on_yazi_dosyasi";
      if (/resume|\bcv\b|ozgecmis|curriculum|vitae/.test(t) || tekDosya) return "cv_dosyasi";
      return "sen";
    }
    if (tip === "checkbox") {
      return /privacy|gizlilik|kvkk|gdpr|consent|onay|agree|kabul|terms|sartlar|aydinlatma|policy|politika/.test(t) ? "onay" : "secim";
    }
    if (el.tagName === "SELECT") {
      if (/country|ulke|ulke kodu|country code|dial/.test(t)) return "ulke_secimi";
      if (KAYNAK.test(t)) return "kaynak_secimi";
      return "secim";
    }
    if (tip === "radio") return "secim";
    if (tip === "number" && MAAS.test(t)) return BRUT.test(t) ? "sen" : "maas";
    if (["number", "date", "month", "week", "time", "datetime-local", "range", "color"].indexOf(tip) >= 0) return "sen";
    // Yazınca açılan listeler (ülke, şehir, seçmeli soru): yazı yazmak seçim yapmaz
    if (LISTE_KUTUSU(el)) return "liste";
    if (el.tagName === "TEXTAREA") {
      if (/cover|on yazi|onyazi|motivation letter|motivasyon mektubu|ust yazi/.test(t)) return "on_yazi";
      // Kısa etiketli çok satırlı kutu yine profil adresi isteyebilir (Workable "Github profile")
      if (ip.etiketUzunlugu <= 40) {
        var kisa = metindenTur(el, t);
        if (["linkedin", "github", "web", "kaynak"].indexOf(kisa) >= 0) return kisa;
      }
      return "soru";
    }
    // Uzun etiket bir sorudur, içinde LinkedIn ya da GitHub geçse bile
    if (ip.etiketUzunlugu > 70) return KAYNAK.test(t) ? "kaynak" : "soru";
    var bulunan = metindenTur(el, t);
    // Etiketi yoksa ve yalnız uzaktaki bir yazıdan tahmin edildiyse, teknik adı da aynı şeyi söylemeli
    if (ip.zayif && bulunan !== "sen") {
      var teknikten = metindenTur(el, ip.teknik);
      return teknikten === "soru" ? "belirsiz" : teknikten;
    }
    return bulunan;
  }

  function metindenTur(el, t) {
    var tip = (el.type || "").toLowerCase();
    var oto = (el.getAttribute("autocomplete") || "").toLowerCase();
    var otoHarita = {
      "given-name": "ad", "family-name": "soyad", "name": "ad_soyad", "email": "eposta", "tel": "telefon",
      "tel-national": "telefon", "address-level2": "sehir", "country-name": "ulke", "country": "ulke",
      "organization": "su_anki_sirket", "organization-title": "su_anki_unvan", "url": "web",
    };
    if (otoHarita[oto]) return otoHarita[oto];
    if (tip === "email") return "eposta";
    if (tip === "tel") return "telefon";
    if (MAAS.test(t)) return BRUT.test(t) ? "sen" : "maas";
    if (/beklenti|pronunc|okunus|telaffuz/.test(t)) return "sen";
    if (/pick (a )?date|select (a )?date|tarih sec|\bdd mm|\bmm dd|yyyy|gg aa/.test(t)) return "sen";
    if (/linkedin/.test(t)) return "linkedin";
    if (/github/.test(t)) return "github";
    if (/e ?mail|e ?posta|eposta/.test(t)) return "eposta";
    if (/phone|telefon|mobile|\bcep\b|\bgsm\b|\btel\b/.test(t)) return "telefon";
    if (KAYNAK.test(t)) return "kaynak";
    if (/preferred name|call you|tercih ettigin ad|hitap/.test(t)) return "ad";
    if (/full name|legal name|ad soyad|ad ve soyad|adi soyadi|adiniz soyadiniz|name surname|isim soyisim|your name|\bfullname\b/.test(t)) return "ad_soyad";
    if (/last name|lastname|surname|family name|soyad|soyisim/.test(t)) return "soyad";
    if (/first name|firstname|given name|\badiniz\b|\bad\b|\bisim\b|\bisminiz\b/.test(t)) return "ad";
    if (/cover|on yazi|onyazi|motivation|motivasyon|ust yazi/.test(t)) return "on_yazi";
    if (/portfolio|website|web site|web sitesi|personal site|kisisel site|\bblog\b|\burl\b/.test(t)) return "web";
    if (SEN_DOLDUR.test(t)) return "sen";
    if (/current company|company name|current employer|employer|isveren|calistigin sirket|sirket adi/.test(t)) return "su_anki_sirket";
    if (/current (job )?title|current role|job title|unvan|headline/.test(t)) return "su_anki_unvan";
    if (/country|ulke/.test(t)) return "ulke";
    if (/\bcity\b|sehir|\bil\b|ikamet/.test(t)) return "sehir";
    if (/location|konum|where are you based|nerede yasiyorsun/.test(t)) return "konum";
    if (/\bname\b|\bisim\b/.test(t)) return "ad_soyad";
    return "soru";
  }

  var ETKISIZ = { "the": 1, "and": 1, "you": 1, "your": 1, "for": 1, "this": 1, "what": 1, "are": 1, "with": 1, "our": 1,
    "ve": 1, "bir": 1, "bu": 1, "icin": 1, "neden": 0, "why": 0 };

  function kelimeler(s) {
    return katla(s).split(/[^a-z0-9]+/).filter(function (k) { return k.length > 2 && !ETKISIZ[k]; });
  }

  // Açık uçlu soruya hazır cevaplardan en uygununu bulur
  function cevapBul(ip, veri) {
    var soruK = kelimeler(ip.metin);
    var enIyi = null, enIyiPuan = 0;
    (veri.form_cevaplari || []).forEach(function (f) {
      var k = kelimeler(f.soru);
      if (!k.length || !soruK.length) return;
      var ortak = k.filter(function (x) { return soruK.some(function (y) { return y.slice(0, 5) === x.slice(0, 5); }); }).length;
      var puan = ortak / Math.min(k.length, soruK.length);
      if (puan > enIyiPuan) { enIyiPuan = puan; enIyi = f.cevap; }
    });
    if (enIyiPuan >= 0.5) return { metin: enIyi, not: "" };
    if (veri.kisa_aciklama && /why|neden|motivat|interest|ilgi|tell us|about you|kendinden|hakkinda|additional|ek bilgi|message|mesaj|hiring manager|anything else/.test(ip.metin)) {
      return { metin: veri.kisa_aciklama, not: "Kısa açıklamanı koydum. Soruya uyuyor mu oku." };
    }
    return null;
  }

  function degerAl(turAdi, ip, veri) {
    var k = veri.kisi || {};
    switch (turAdi) {
      case "ad": return k.ad; case "soyad": return k.soyad; case "ad_soyad": return k.ad_soyad;
      case "eposta": return k.eposta; case "linkedin": return k.linkedin;
      case "telefon": return veri._ulkeKoduAyri && k.telefon_ulkesiz ? k.telefon_ulkesiz : k.telefon;
      case "kaynak": return veri.kaynak;
      case "github": return k.github; case "web": return k.web || k.github; case "sehir": return k.sehir;
      case "ulke": return k.ulke; case "konum": return k.konum; case "su_anki_sirket": return k.su_anki_sirket;
      case "su_anki_unvan": return k.su_anki_unvan; case "on_yazi": return veri.on_yazi;
      case "soru": var c = cevapBul(ip, veri); return c ? c.metin : null;
    }
    return null;
  }

  function yaz(el, deger) {
    var proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    var ayarla = Object.getOwnPropertyDescriptor(proto, "value").set;
    // React gibi kütüphaneler değeri kendi tutar: yerel ayarlayıcı ve olaylar ikisini de günceller
    ayarla.call(el, deger);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.dispatchEvent(new Event("blur", { bubbles: true }));
  }

  function dosyaKoy(el, b64, ad) {
    var ikili = atob(b64);
    var bayt = new Uint8Array(ikili.length);
    for (var i = 0; i < ikili.length; i++) bayt[i] = ikili.charCodeAt(i);
    var dt = new DataTransfer();
    dt.items.add(new File([bayt], ad, { type: "application/pdf" }));
    el.files = dt.files;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  // Ülke ya da telefon ülke kodu listesinde Türkiye'yi bulur
  function turkiyeSecenegi(el) {
    for (var i = 0; i < el.options.length; i++) {
      var o = el.options[i];
      if (/\bturk(ey|iye)\b|\+90\b/.test(katla(o.text)) || /^(tr|tur|90|\+90)$/.test(katla(o.value))) return o;
    }
    return null;
  }

  function secenekYaz(el, secenek) {
    var ayarla = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
    ayarla.call(el, secenek.value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function pdfKabulEder(el) {
    var acc = (el.getAttribute("accept") || "").toLowerCase();
    return !acc || /pdf|\*\/\*|application\/\*/.test(acc);
  }

  function isaretle(el, renk) {
    var hedef = el;
    if (!gorunur(el)) {
      // Gizli dosya kutuları: görünen sürükle bırak alanını işaretle
      var p = el.parentElement;
      for (var i = 0; i < 4 && p && !gorunur(p); i++) p = p.parentElement;
      if (p) hedef = p;
    }
    hedef.style.setProperty("outline", "2px solid " + renk, "important");
    hedef.style.setProperty("outline-offset", "2px", "important");
    hedef.setAttribute("data-basvuru-masasi", renk === YESIL ? "dolduruldu" : "bak");
  }

  function alanlariBul() {
    var hepsi = Array.prototype.slice.call(document.querySelectorAll("input, textarea, select"));
    return hepsi.filter(function (el) {
      var tip = (el.type || "").toLowerCase();
      if (["hidden", "submit", "button", "reset", "image", "search", "password"].indexOf(tip) >= 0) return false;
      if (el.disabled || el.readOnly) return false;
      if (tip === "file") return true; // dosya kutuları çoğu zaman gizlidir
      if (el.closest("[aria-hidden='true']")) return false;
      return gorunur(el);
    });
  }

  function bannerGoster(ozet) {
    if (window !== window.top) return;
    var eski = document.getElementById("basvuru-masasi-serit");
    if (eski) eski.remove();
    var kap = document.createElement("div");
    kap.id = "basvuru-masasi-serit";
    kap.style.cssText = "position:fixed;top:12px;right:12px;z-index:2147483647;";
    var kok = kap.attachShadow({ mode: "open" });
    kok.innerHTML =
      "<style>div{font:14px/1.45 'Segoe UI',system-ui,sans-serif;background:#fff;color:#1f2328;border:1px solid #cfc9bb;" +
      "border-left:4px solid #1f4e79;border-radius:8px;padding:12px 14px;max-width:340px;box-shadow:0 4px 18px rgba(0,0,0,.12)}" +
      "b{display:block;margin-bottom:4px}button{margin-top:8px;font:inherit;border:1px solid #cfc9bb;background:#fff;" +
      "border-radius:8px;padding:4px 12px;cursor:pointer}i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}</style>" +
      "<div role='status'><b>Başvuru Masası formu doldurdu</b><span></span><br>" +
      "<i style='background:" + YESIL + "'></i>Dolduruldu &nbsp; <i style='background:" + SARI + "'></i>Sen bak<br>" +
      "Her şeyi kontrol et. Gönder düğmesine sen bas.<br><button type='button'>Kapat</button></div>";
    kok.querySelector("span").textContent = ozet;
    kok.querySelector("button").addEventListener("click", function () { kap.remove(); });
    document.documentElement.appendChild(kap);
  }

  // kip: "tara" (yalnız bak, hiçbir şeyi değiştirme) ya da "doldur"
  function calistir(veri, kip) {
    var alanlar = alanlariBul();
    var dosyaSayisi = alanlar.filter(function (el) { return el.type === "file"; }).length;
    var rapor = { sayfa: location.host + location.pathname, ust: window === window.top, alanlar: [],
      cv_eklendi: false, on_yazi_dosyasi_var: false, cerceveler: [] };
    var cvKonuldu = false;
    // Telefonun ülke kodu ayrı bir listede soruluyorsa numara ülke kodu olmadan yazılır
    if (veri) veri._ulkeKoduAyri = alanlar.some(function (el) {
      return el.tagName === "SELECT" && /phone|telefon|dial|country code|ulke kodu/.test(ipuclari(el).metin);
    });
    var gorulenGrup = {};

    alanlar.forEach(function (el) {
      var ip = ipuclari(el);
      var t = tur(el, ip, dosyaSayisi === 1);
      var satir = { alan: ip.gorunen || el.name || el.type, tur: t, durum: "atla", not: "" };

      // Radyo ve onay kutusu grupları tek soru olarak sayılır, adı grubun sorusudur
      if ((el.type === "radio" || el.type === "checkbox") && el.name) {
        if (gorulenGrup[el.name]) return;
        var grupKutulari = document.querySelectorAll('input[name="' + (window.CSS && CSS.escape ? CSS.escape(el.name) : el.name) + '"]');
        if (grupKutulari.length > 1) {
          gorulenGrup[el.name] = 1;
          var soru = grupSorusu(el);
          if (soru) { satir.alan = kisalt(soru, 70); ip = { gorunen: satir.alan, metin: " " + katla(soru) + " ", teknik: ip.teknik }; }
          if (el.type === "checkbox") t = satir.tur = /privacy|gizlilik|kvkk|gdpr|consent|agree|kabul|terms|aydinlatma|policy/.test(ip.metin) ? "onay" : "secim";
        }
      }
      if (t === "on_yazi_dosyasi") rapor.on_yazi_dosyasi_var = true;

      var dolu = el.type === "file" ? el.files && el.files.length > 0
        : (el.type === "checkbox" || el.type === "radio") ? false
        : el.tagName === "SELECT" ? el.selectedIndex > 0 : !!(el.value && el.value.trim());

      if (t === "ulke_secimi") {
        var tr = turkiyeSecenegi(el);
        if (dolu) satir.durum = "zaten_dolu";
        else if (tr) { satir.durum = "doldurulacak"; satir._secenek = tr; }
        else if (zorunlu(el, ip)) { satir.durum = "sen"; satir.not = "Listeden sen seç."; }
      } else if (t === "kaynak_secimi") {
        var ks = null;
        var kaynak = veri ? katla(veri.kaynak) : "";
        if (kaynak) for (var i = 0; i < el.options.length; i++) {
          if (katla(el.options[i].text).indexOf(kaynak) >= 0) { ks = el.options[i]; break; }
        }
        if (dolu) satir.durum = "zaten_dolu";
        else if (ks || (kip === "tara" && !veri)) { satir.durum = "doldurulacak"; satir._secenek = ks; }
        else { satir.durum = "sen"; satir.not = "Listeden sen seç."; }
      } else if (t === "liste") {
        if (dolu) satir.durum = "zaten_dolu";
        else if (zorunlu(el, ip) || /country|ulke|city|sehir|location|konum/.test(ip.metin)) {
          satir.durum = "sen"; satir.not = "Yazınca açılan listeden sen seç.";
        }
      } else if (t === "belirsiz") {
        if (!dolu && zorunlu(el, ip)) { satir.durum = "sen"; satir.not = "Bu kutunun ne sorduğunu anlayamadım, sen doldur."; }
      } else if (t === "onay") {
        satir.durum = "sen"; satir.not = "Onay kutusu. Okuyup kendin işaretle.";
      } else if (t === "secim") {
        if (el.type === "radio" || zorunlu(el, ip)) { satir.durum = "sen"; satir.not = "Seçmeli soru, sen seç."; }
      } else if (t === "maas") {
        var maas = veri && veri.kisi ? veri.kisi.maas_beklentisi : "";
        if (dolu) satir.durum = "zaten_dolu";
        else if (maas || (kip === "tara" && !veri)) {
          satir.durum = "doldurulacak"; satir._deger = maas;
        } else { satir.durum = "sen"; satir.not = "Maaş beklentisini sen yaz."; }
      } else if (t === "sen") {
        satir.durum = "sen";
        satir.not = BRUT.test(ip.metin) && MAAS.test(ip.metin) ? "Brüt maaş soruyor. Profildeki beklenti net, rakamı sen yaz."
          : /maas|salary|ucret|compensation|beklenti/.test(ip.metin) ? "Maaş beklentisini sen yaz." : "Bunu sen doldur.";
      } else if (dolu) {
        satir.durum = "zaten_dolu";
      } else if (t === "cv_dosyasi") {
        if (cvKonuldu) { satir.durum = "atla"; }
        else if (!pdfKabulEder(el)) { satir.durum = "sen"; satir.not = "Bu kutu PDF kabul etmiyor."; }
        else { satir.durum = "doldurulacak"; cvKonuldu = true; }
      } else if (t === "on_yazi_dosyasi") {
        satir.durum = veri && veri.on_yazi_pdf ? "doldurulacak" : (kip === "tara" ? "doldurulacak" : "sen");
        if (satir.durum === "sen") satir.not = "Ön yazı dosyası hazırlanamadı.";
      } else {
        var deger = veri ? degerAl(t, ip, veri) : "";
        if (deger || (kip === "tara" && t !== "soru")) {
          satir.durum = "doldurulacak";
          satir._deger = deger;
          if (t === "soru" && veri) { var cb = cevapBul(ip, veri); if (cb && cb.not) satir.not = cb.not; }
          if (deger && el.maxLength > 0 && deger.length > el.maxLength) {
            satir.not = "Bu kutu en fazla " + el.maxLength + " karakter alıyor, metni kısalt.";
          }
        } else if (zorunlu(el, ip)) {
          satir.durum = "bos"; satir.not = "Zorunlu ama hazır cevap yok.";
        }
      }

      if (kip === "doldur") {
        try {
          if (satir.durum === "doldurulacak") {
            if (t === "cv_dosyasi") { dosyaKoy(el, veri.cv.base64, veri.cv.dosya_adi); rapor.cv_eklendi = true; }
            else if (t === "on_yazi_dosyasi") dosyaKoy(el, veri.on_yazi_pdf, veri.on_yazi_dosya_adi);
            else if (t === "ulke_secimi" || t === "kaynak_secimi") secenekYaz(el, satir._secenek);
            else yaz(el, satir._deger);
            satir.durum = "dolduruldu";
            isaretle(el, satir.not ? SARI : YESIL);
          } else if (satir.durum === "sen") {
            isaretle(el, SARI);
          } else if (satir.durum === "bos") {
            isaretle(el, KIRMIZI);
          }
        } catch (e) {
          satir.durum = "sen"; satir.not = "Doldurulamadı, kendin doldur.";
          isaretle(el, SARI);
        }
      }
      delete satir._deger;
      delete satir._secenek;
      if (satir.durum !== "atla") rapor.alanlar.push(satir);
    });

    // Form başka bir siteden yükleniyorsa (Greenhouse, Lever gibi) çerçeve adresini bildir
    if (window === window.top) {
      Array.prototype.forEach.call(document.querySelectorAll("iframe[src]"), function (f) {
        try {
          var u = new URL(f.src, location.href);
          if (u.origin !== location.origin && gorunur(f) && f.getBoundingClientRect().height > 200) rapor.cerceveler.push(u.href);
        } catch (e) { /* geçersiz adres */ }
      });
    }

    if (kip === "doldur") {
      var n = rapor.alanlar.filter(function (a) { return a.durum === "dolduruldu"; }).length;
      var bak = rapor.alanlar.filter(function (a) { return a.durum === "sen" || a.durum === "bos" || a.not; }).length;
      if (n || bak) bannerGoster(n + " kutu dolduruldu" + (rapor.cv_eklendi ? ", CV eklendi" : "") + ". " +
        (bak ? bak + " kutuya senin bakman gerekiyor. " : ""));
    }
    return rapor;
  }

  window.__basvuruMasasi = { calistir: calistir, tur: tur, ipuclari: ipuclari, katla: katla };
})();
