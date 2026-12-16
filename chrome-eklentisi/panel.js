// Başvuru Masası Yardımcısı paneli.
// Bilgileri yerel Başvuru Masası'ndan (127.0.0.1) alır, açık sekmedeki formu doldurucu.js ile doldurur.
// Gönder düğmesine asla basmaz.
"use strict";

const ADRES = "http://127.0.0.1:8765";
const DURUM_YAZI = {
  hazir: "henüz başvurulmadı", basvuruldu: "başvuruldu", donus: "dönüş geldi", mulakat: "mülakat aşamasında",
};
const HARF = { "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u" };

let sekme = null;
let liste = [];
let secili = null;   // seçili başvurunun özeti
let veri = null;     // seçili başvurunun doldurma verisi
let cerceveAdresi = "";

const $ = (id) => document.getElementById(id);

function katla(s) {
  return (s || "").toLocaleLowerCase("tr").normalize("NFKC")
    .replace(/[çğıöşüâîû]/g, (c) => HARF[c]).replace(/[^a-z0-9]+/g, " ").trim();
}

function goster(bolum) {
  for (const id of ["yukleniyor", "kapali", "anahtar-bolumu", "ana", "hata-bolumu"]) $(id).hidden = id !== bolum;
}

function hataGoster(metin) {
  $("hata").textContent = metin;
  goster("hata-bolumu");
}

class ApiHatasi extends Error {
  constructor(tur, mesaj) { super(mesaj || tur); this.tur = tur; }
}

async function api(yol, secenek = {}) {
  const { anahtar } = await chrome.storage.local.get("anahtar");
  if (!anahtar) throw new ApiHatasi("anahtar_yok");
  let yanit;
  try {
    yanit = await fetch(`${ADRES}/api/eklenti/${yol}`, {
      ...secenek,
      headers: { "X-Basvuru-Anahtari": anahtar, "Content-Type": "application/json" },
    });
  } catch (e) {
    throw new ApiHatasi("kapali");
  }
  if (yanit.status === 401) throw new ApiHatasi("anahtar_yanlis");
  const govde = await yanit.json().catch(() => ({}));
  if (!yanit.ok) throw new ApiHatasi("hata", govde.detail || govde.mesaj || "Bir sorun çıktı, yeniden dene.");
  return govde;
}

function apiHatasiniGoster(e) {
  if (e.tur === "kapali") return goster("kapali");
  if (e.tur === "anahtar_yok" || e.tur === "anahtar_yanlis") {
    $("anahtar-baslik").textContent = e.tur === "anahtar_yok" ? "Eklentiyi bağla" : "Anahtar tutmadı";
    $("anahtar-aciklama").innerHTML = e.tur === "anahtar_yok"
      ? "Başvuru Masası'nda <strong>Chrome eklentisi</strong> sayfasındaki anahtarı kopyala ve buraya yapıştır."
      : "Anahtar değişmiş olabilir. <strong>Chrome eklentisi</strong> sayfasındaki güncel anahtarı yapıştır.";
    return goster("anahtar-bolumu");
  }
  hataGoster(e.message || "Bir sorun çıktı.");
}

// ------------------------------------------------------------------ sayfa ile ilan eşleştirme

function sayfaAnahtari(url) {
  try { const u = new URL(url); return u.host + u.pathname.replace(/\/$/, ""); } catch (e) { return url || ""; }
}

function eslestir(url, baslik) {
  let u = null;
  try { u = new URL(url); } catch (e) { /* adres yok */ }
  for (const b of liste) {
    if (!b.ilan_url) continue;
    try {
      const i = new URL(b.ilan_url);
      if (u && i.host === u.host && i.pathname.replace(/\/$/, "") === u.pathname.replace(/\/$/, "")) return { b, neden: "adres" };
    } catch (e) { /* geçersiz ilan adresi */ }
    if ((b.izler || []).some((iz) => url.includes(iz))) return { b, neden: "adres" };
  }
  const metin = " " + katla(`${baslik} ${u ? u.host.replace(/\./g, " ") : ""}`) + " ";
  const adaylar = liste.filter((b) => {
    const s = katla(b.sirket);
    if (!s) return false;
    const ilk = s.split(" ").find((k) => k.length >= 4);
    return metin.includes(` ${s} `) || (ilk && metin.includes(` ${ilk} `));
  });
  return adaylar.length === 1 ? { b: adaylar[0], neden: "sirket" } : null;
}

// ------------------------------------------------------------------ açılış

async function ac() {
  goster("yukleniyor");
  [sekme] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    await api("durum");
    liste = await api("basvurular");
  } catch (e) {
    return apiHatasiniGoster(e);
  }
  if (!liste.length) {
    return hataGoster("Başvuru Masası'nda hazır bir ilan yok. Önce ilanı Masa'ya ekle, CV hazırlansın, sonra buraya dön.");
  }

  const sec = $("ilan");
  sec.innerHTML = "";
  const bos = new Option("İlanı seç", "");
  sec.add(bos);
  for (const b of liste) {
    const yazi = `${b.sirket || "Şirket yok"}, ${b.pozisyon || "Pozisyon yok"} (${DURUM_YAZI[b.durum] || b.durum})`;
    sec.add(new Option(yazi, String(b.id)));
  }

  const { secimler = {} } = await chrome.storage.local.get("secimler");
  const kayitli = secimler[sayfaAnahtari(sekme.url)];
  const bulunan = eslestir(sekme.url || "", sekme.title || "");
  let id = "";
  if (kayitli && liste.some((b) => b.id === kayitli)) {
    id = String(kayitli);
    $("eslesme").textContent = "Bu sayfa için daha önce bu ilanı seçmiştin.";
  } else if (bulunan) {
    id = String(bulunan.b.id);
    $("eslesme").textContent = bulunan.neden === "adres"
      ? "Bu sayfayı ilan adresinden tanıdım."
      : "Bu sayfayı şirket adından tanıdım. Doğru değilse listeden değiştir.";
  } else {
    $("eslesme").textContent = "Bu sayfayı tanıyamadım. Hangi ilan için olduğunu listeden seç.";
  }
  sec.value = id;
  goster("ana");
  await ilanSecildi(false);
}

async function ilanSecildi(kaydet) {
  const id = Number($("ilan").value);
  secili = liste.find((b) => b.id === id) || null;
  veri = null;
  $("sonuc").hidden = true;
  $("mesaj").hidden = true;
  const var_ = !!secili;
  for (const d of ["doldur", "tara", "basvurdum", "kopyala-on-yazi", "kopyala-kisa", "cv-ac"]) $(d).disabled = !var_;
  if (!secili) {
    $("cv-bilgisi").textContent = "";
    $("zaten").hidden = true;
    return;
  }
  if (kaydet) {
    const { secimler = {} } = await chrome.storage.local.get("secimler");
    secimler[sayfaAnahtari(sekme.url)] = secili.id;
    await chrome.storage.local.set({ secimler });
    $("eslesme").textContent = "Seçimini hatırlayacağım.";
  }
  const cv = secili.cv;
  $("cv-bilgisi").textContent = cv
    ? `Eklenecek CV: sürüm ${cv.surum}, ${cv.dil === "tr" ? "Türkçe" : "İngilizce"}, ${cv.fotografli ? "fotoğraflı" : "fotoğrafsız"}`
    : "Bu ilanın henüz CV'si yok. Önce Başvuru Masası'nda hazırla.";
  if (!cv) $("doldur").disabled = $("tara").disabled = $("basvurdum").disabled = $("cv-ac").disabled = true;
  const zaten = !!secili.basvuru_tarihi;
  $("zaten").hidden = !zaten;
  $("zaten").textContent = zaten ? `Bu ilana ${tarihYazi(secili.basvuru_tarihi)} tarihinde başvurdun. Gönderdiğin CV ve yazılar kullanılır.` : "";
  $("kaydet-bolumu").hidden = zaten;
}

function tarihYazi(t) {
  const [y, a, g] = (t || "").slice(0, 10).split("-");
  const aylar = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
  return g ? `${Number(g)} ${aylar[Number(a) - 1]} ${y}` : t;
}

async function veriAl() {
  if (!veri) veri = await api(`basvuru/${secili.id}`);
  return veri;
}

// ------------------------------------------------------------------ doldurma

async function sayfadaCalistir(girdi, kip) {
  const hedefler = [{ tabId: sekme.id, allFrames: true }, { tabId: sekme.id }];
  let sonHata = null;
  for (const target of hedefler) {
    try {
      await chrome.scripting.executeScript({ target, files: ["doldurucu.js"] });
      const sonuclar = await chrome.scripting.executeScript({
        target,
        func: (v, k) => window.__basvuruMasasi.calistir(v, k),
        args: [girdi, kip],
      });
      return sonuclar.map((s) => s.result).filter(Boolean);
    } catch (e) {
      sonHata = e;
    }
  }
  throw new ApiHatasi("hata", sayfaHatasi(sonHata));
}

function sayfaHatasi(e) {
  const m = String((e && e.message) || "");
  if (/cannot access|cannot be scripted|chrome:\/\/|extensions gallery|webstore/i.test(m)) {
    return "Chrome bu sayfada eklentilerin çalışmasına izin vermiyor. İlanın başvuru formunu açtığın sekmede dene.";
  }
  return "Sayfaya ulaşamadım. Sayfayı yenileyip yeniden dene.";
}

function birlestir(raporlar) {
  const toplam = { alanlar: [], cv_eklendi: false, on_yazi_dosyasi_var: false, cerceveler: [] };
  for (const r of raporlar) {
    toplam.alanlar.push(...r.alanlar);
    toplam.cv_eklendi = toplam.cv_eklendi || r.cv_eklendi;
    toplam.on_yazi_dosyasi_var = toplam.on_yazi_dosyasi_var || r.on_yazi_dosyasi_var;
    toplam.cerceveler.push(...(r.cerceveler || []));
  }
  return toplam;
}

const DURUM_ROZET = {
  dolduruldu: ["yesil", "Dolduruldu"],
  doldurulacak: ["mavi", "Doldurulacak"],
  zaten_dolu: ["gri", "Zaten dolu"],
  sen: ["sari", "Sen bak"],
  bos: ["kirmizi", "Boş, zorunlu"],
};

function sonucuGoster(rapor, kip) {
  const ul = $("alanlar");
  ul.innerHTML = "";
  const sira = { bos: 0, sen: 1, dolduruldu: 2, doldurulacak: 2, zaten_dolu: 3 };
  rapor.alanlar.sort((a, b) => (sira[a.durum] ?? 9) - (sira[b.durum] ?? 9));
  for (const a of rapor.alanlar) {
    const [renk, yazi] = DURUM_ROZET[a.durum] || ["gri", a.durum];
    const li = document.createElement("li");
    const sol = document.createElement("span");
    sol.className = `durum ${a.not && a.durum === "dolduruldu" ? "sari" : renk}`;
    sol.innerHTML = "<i></i>";
    sol.append(a.not && a.durum === "dolduruldu" ? "Sen bak" : yazi);
    const sag = document.createElement("div");
    const ad = document.createElement("div");
    ad.className = "alan-ad";
    ad.textContent = a.alan || "Adsız kutu";
    sag.append(ad);
    if (a.not) {
      const n = document.createElement("div");
      n.className = "alan-not";
      n.textContent = a.not;
      sag.append(n);
    }
    li.append(sol, sag);
    ul.append(li);
  }

  const dolan = rapor.alanlar.filter((a) => a.durum === "dolduruldu").length;
  const bakilacak = rapor.alanlar.filter((a) => a.durum === "sen" || a.durum === "bos" || a.not).length;
  const olacak = rapor.alanlar.filter((a) => a.durum === "doldurulacak").length;
  const hicYok = rapor.alanlar.length === 0;

  if (kip === "doldur") {
    const hepsiDolu = !hicYok && dolan === 0 && rapor.alanlar.some((a) => a.durum === "zaten_dolu");
    $("sonuc-baslik").textContent = hicYok ? "Bu sayfada form bulamadım"
      : hepsiDolu ? "Doldurulacak boş kutu kalmadı" : "Form dolduruldu, şimdi kontrol et";
    $("sonuc-ozet").textContent = hicYok
      ? "Başvur ya da Apply düğmesine basıp formu açtıktan sonra yeniden dene."
      : hepsiDolu ? "Dolu kutulara dokunmadım. " +
        (bakilacak ? `${bakilacak} kutuya senin bakman gerekiyor, sayfada sarı çerçeveli.` : "Her şeye bir göz at, sonra gönder düğmesine sen bas.")
      : `${dolan} kutu dolduruldu${rapor.cv_eklendi ? ", CV eklendi" : ""}. ` +
        (bakilacak ? `${bakilacak} kutuya senin bakman gerekiyor, sayfada sarı çerçeveli.` : "Her şeye bir göz at.") +
        " Sonra gönder düğmesine sen bas.";
  } else {
    $("sonuc-baslik").textContent = hicYok ? "Bu sayfada form bulamadım" : "Doldurulacaklar";
    $("sonuc-ozet").textContent = hicYok
      ? "Başvur ya da Apply düğmesine basıp formu açtıktan sonra yeniden dene."
      : `${olacak} kutuyu doldururum. ${bakilacak} kutu sana kalır. Sayfada henüz hiçbir şeyi değiştirmedim.`;
  }
  cerceveAdresi = hicYok && rapor.cerceveler.length ? rapor.cerceveler[0] : "";
  $("cerceve").hidden = !cerceveAdresi;
  $("sonuc").hidden = false;
}

async function calistir(kip) {
  const dugme = $(kip === "doldur" ? "doldur" : "tara");
  const eski = dugme.textContent;
  dugme.disabled = true;
  dugme.textContent = kip === "doldur" ? "Dolduruyorum..." : "Bakıyorum...";
  try {
    const v = await veriAl();
    // Önce bak: ön yazı dosyası isteniyor mu, form başka çerçevede mi
    const hafif = { ...v, cv: { ...v.cv, base64: "" } };
    const tarama = birlestir(await sayfadaCalistir(hafif, "tara"));
    if (kip === "tara") return sonucuGoster(tarama, "tara");
    const girdi = { ...v };
    if (tarama.on_yazi_dosyasi_var && v.on_yazi) {
      try { girdi.on_yazi_pdf = (await api(`basvuru/${secili.id}/on-yazi`)).base64; } catch (e) { /* dosya kutusu sarı kalır */ }
    }
    sonucuGoster(birlestir(await sayfadaCalistir(girdi, "doldur")), "doldur");
  } catch (e) {
    apiHatasiniGoster(e);
  } finally {
    dugme.disabled = false;
    dugme.textContent = eski;
  }
}

// ------------------------------------------------------------------ düğmeler

async function kopyala(alan, dugme) {
  const v = await veriAl().catch((e) => { apiHatasiniGoster(e); return null; });
  if (!v) return;
  const metin = v[alan] || "";
  const eski = dugme.textContent;
  if (!metin.trim()) { dugme.textContent = "Boş"; setTimeout(() => (dugme.textContent = eski), 1500); return; }
  await navigator.clipboard.writeText(metin);
  dugme.textContent = "Kopyalandı";
  setTimeout(() => (dugme.textContent = eski), 1500);
}

$("ilan").addEventListener("change", () => ilanSecildi(true));
$("doldur").addEventListener("click", () => calistir("doldur"));
$("tara").addEventListener("click", () => calistir("tara"));
$("kopyala-on-yazi").addEventListener("click", (e) => kopyala("on_yazi", e.currentTarget));
$("kopyala-kisa").addEventListener("click", (e) => kopyala("kisa_aciklama", e.currentTarget));
$("cv-ac").addEventListener("click", () => secili && secili.cv && chrome.tabs.create({ url: `${ADRES}/cv/${secili.cv.id}.pdf` }));
$("cerceve-ac").addEventListener("click", () => cerceveAdresi && chrome.tabs.create({ url: cerceveAdresi }));
$("masayi-ac").addEventListener("click", (e) => {
  e.preventDefault();
  chrome.tabs.create({ url: secili ? `${ADRES}/basvuru/${secili.id}` : ADRES });
});
$("anahtar-sayfasi").addEventListener("click", (e) => { e.preventDefault(); chrome.tabs.create({ url: `${ADRES}/eklenti` }); });
$("yeniden-dene").addEventListener("click", ac);
$("anahtari-degistir").addEventListener("click", (e) => { e.preventDefault(); apiHatasiniGoster(new ApiHatasi("anahtar_yok")); });

$("anahtar-kaydet").addEventListener("click", async () => {
  const anahtar = $("anahtar").value.trim();
  $("anahtar-hata").hidden = true;
  if (!anahtar) { $("anahtar-hata").textContent = "Önce anahtarı yapıştır."; $("anahtar-hata").hidden = false; return; }
  await chrome.storage.local.set({ anahtar });
  try {
    await api("durum");
  } catch (e) {
    if (e.tur === "anahtar_yanlis") {
      $("anahtar-hata").textContent = "Bu anahtar tutmadı. Chrome eklentisi sayfasından yeniden kopyala.";
      $("anahtar-hata").hidden = false;
      return;
    }
    return apiHatasiniGoster(e);
  }
  $("anahtar").value = "";
  ac();
});

$("basvurdum").addEventListener("click", async (e) => {
  const d = e.currentTarget;
  if (!secili) return;
  if (!confirm(`${secili.sirket}, ${secili.pozisyon} ilanına başvurduğunu kaydedeyim mi? Gönderdiğin CV ve yazılar kilitlenir.`)) return;
  d.disabled = true;
  try {
    const s = await api(`basvuru/${secili.id}/basvurdum`, { method: "POST", body: JSON.stringify({ cv_id: secili.cv && secili.cv.id }) });
    $("mesaj").textContent = s.mesaj;
    $("mesaj").hidden = false;
    if (s.tamam) {
      liste = await api("basvurular");
      const id = secili.id;
      await ilanSecildi(false);
      secili = liste.find((b) => b.id === id) || secili;
      $("kaydet-bolumu").hidden = true;
    }
  } catch (err) {
    apiHatasiniGoster(err);
  } finally {
    d.disabled = false;
  }
});

ac();
