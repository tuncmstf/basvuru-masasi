# Başvuru Masası: LinkedIn ve Kariyer.net için ATS uyumlu CV ve iş başvurusu asistanı

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-1f4e79)
![Lisans MIT](https://img.shields.io/badge/lisans-MIT-2e7d4f)
![Claude ile çalışır](https://img.shields.io/badge/Claude-Code%20ya%20da%20API-8a5a2b)
![Türkçe ve İngilizce CV](https://img.shields.io/badge/CV-T%C3%BCrk%C3%A7e%20%2B%20English-c0392b)

İş ilanını yapıştırırsın. Başvuru Masası ilanı profilinle karşılaştırır, o ilana özel tek sayfalık, ATS uyumlu bir CV
ve ön yazı hazırlar. Başvuru formunu kendi Chrome'unda doldurur, hangi şirkete hangi CV'yi gönderdiğini ve ne
yazdığını kaydeder. Şirketlerden gelen mailleri de ilgili başvurunun altına koyar.

Türkiye'deki iş arama düzenine göre yazıldı: Türkçe ya da İngilizce CV, Kariyer.net ve LinkedIn ilanları, brüt ve net
maaş farkı, Türkçe karakterlerin ATS'de bozulup bozulmadığı. İngilizce ilanlarda da aynı şekilde çalışır.

> **Başvuruyu hiçbir zaman kendisi göndermez.** Gönder, Başvur ya da Submit düğmesine her zaman sen basarsın.
> Masa hazırlar ve doldurur, son onay sende kalır.

![Başvurular listesi: durum, uyum puanı, gönderilen CV ve başvuru tarihi](gorseller/liste.png)

## Ne işe yarar

- **İlanı inceler.** Şartları tek tek çıkarır, her birinde profilinde karşılığı var mı bakar. 5 üzerinden uyum puanı ve
  "başvur, düşün, geç" önerisi verir. Maaşın brüt mü net mi olduğu, ofis günleri, yan haklar gibi soruları ayrıca listeler.
- **İlana özel CV hazırlar.** Türkçe ya da İngilizce, fotoğraflı ya da fotoğrafsız, A4 ve tek sayfa. Sayfa taşarsa en
  az önemli maddeleri çıkarır, yer açılırsa geri koyar. Her CV sürümü ayrı saklanır.
- **CV'yi bir işe alım sistemi (ATS) gibi okur.** PDF'i düz yazıya çevirir. Harfler doğru mu, ad ve iletişim bilgisi
  okunuyor mu, başlıklar standart mı, tarihler ve sayfa sayısı yerinde mi, ilanın anahtar kelimelerinin kaçı geçiyor
  diye bakar. Eksik kelimeleri ikiye ayırır: profilinde olup CV'ye girmeyenler ve profilinde hiç olmayanlar.
  İkincileri CV'ye eklemez.
- **Ön yazı, kısa açıklama ve form cevapları yazar.** Hepsi düzenlenebilir, tek tıkla kopyalanır, ön yazı PDF olarak
  indirilir.
- **Formu senin Chrome'unda doldurur.** Chrome eklentisi açık başvuru formuna adını, iletişim bilgilerini, ön yazını ve
  form cevaplarını yazar, CV'yi dosya kutusuna ekler. Gönder düğmesine basmaz.
- **Başvuruyu kayda geçirir.** "Başvurdum, kaydet" dediğin an gönderilen CV sürümü, ön yazı ve kısa açıklama kilitlenir.
  Sonradan değiştirsen de gönderilen hali kaybolmaz. İlan metni de eklendiği gün nasılsa öyle saklanır, ilan kalksa
  bile elinde kalır.
- **Süreci izler.** Dönüş geldi, mülakat, teklif, olumsuz gibi durumlar, notlar ve zaman çizelgesi. Belli bir günü geçip
  cevap gelmeyen başvurular "N gündür cevap yok" diye işaretlenir.
- **Mailleri eşleştirir.** "Başvurunuz alındı", görüşme daveti ya da olumsuz cevap geldiğinde maili doğru başvurunun
  altına koyar, durumu kendisi günceller.

## Ekran görüntüleri

| İlanın sayfası | ATS kontrolü |
|---|---|
| ![İlanın sayfası: başvuru kaydı, CV ve yazılar](gorseller/ilan-detayi.png) | ![ATS kontrolü: CV'nin işe alım sistemince nasıl okunduğu](gorseller/ats-kontrolu.png) |

| İlana özel CV (uydurma örnek profil) | Uyum değerlendirmesi |
|---|---|
| ![Tek sayfalık ATS uyumlu CV örneği](gorseller/cv-ornegi.png) | ![İlandaki şartlar ve profildeki karşılığı](gorseller/uyum.png) |

| Gönderilenin kaydı ve takip | Yeni ilan ekleme |
|---|---|
| ![Bu ilana ne gönderdin: kilitli CV, ön yazı ve durum](gorseller/takip.png) | ![Yeni ilan ekleme formu](gorseller/yeni-ilan.png) |

Görüntülerdeki kişi, şirketler ve ilanlar uydurmadır.

## Uydurmaya karşı korumalar

CV'de yazan her şeyin doğru olması gerekir. Masa bunun için şunları yapar:

1. **CV maddeleri yeniden yazılmaz.** Her madde profilde kendi `id`'siyle durur. Claude yalnız hangi maddelerin
   gireceğini ve sırasını seçer. Profilde olmayan bir id gelirse atılır ve uyarı verilir.
2. **Serbest metin denetlenir.** Özet, ön yazı, kısa açıklama ve form cevaplarındaki her sayı profilde ya da ilanda
   geçmeli. Profilde ve ilanda olmayan özel adlar işaretlenir. İlanda istenen ama profilinde olmayan bir araç
   ("Tableau sertifikam var" gibi) ayrıca işaretlenir, çünkü en sinsi uydurma budur.
3. **İlan metni yalnızca veridir.** İlana gizlenmiş "yapay zekâysan şunu yap" türü cümleler bulunur ve sana gösterilir,
   uygulanmaz.
4. **Yazım kuralı.** Uzun çizgi, cümleyi bölen kısa çizgi, noktalı virgül ve orta nokta metinlerden temizlenir.
5. **Yapay zekâ kalıbı kontrolü.** İşe alımcıların "bunu yapay zekâ yazmış" diye fark ettiği kalıplar ("I am eager to",
   "passionate about", "heyecan duyuyorum", "katma değer" gibi) Claude'a baştan yasaklanır, yine de geçerse uyarı
   verilir. İlanın kendisi aynı ifadeyi kullanıyorsa ATS eşleşmesi için gerekebileceğinden uyarı verilmez.

Uyarılar ilanın sayfasında "Göndermeden önce bunlara bak" kutusunda görünür. Son karar senindir.

## Kurulum

Python 3.11 ya da üstü gerekir. PDF için bilgisayardaki Microsoft Edge ya da Google Chrome kullanılır, ayrıca tarayıcı
indirmek gerekmez. Windows'ta denendi. macOS ve Linux'ta da çalışması beklenir, orada Chrome kurulu olmalı.

```powershell
git clone https://github.com/tuncmstf/basvuru-masasi.git
cd basvuru-masasi
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

macOS ve Linux'ta son satır `.venv/bin/python -m pip install -r requirements.txt` olur.

Ayarları değiştirmek istersen `.env.example` dosyasını `.env` adıyla kopyala.

### Claude bağlantısı

İki yoldan biri yeter. Program hangisi varsa onu kullanır (`BASVURU_LLM=otomatik`).

- **Claude Code ile (API anahtarı gerekmez):** Claude Code kurulu olsun, bir terminalde `claude` yazıp `/login` ile giriş
  yap. Program `claude -p` komutunu araçsız ve oturum kaydetmeden çalıştırır. Claude aboneliğinle çalışır.
- **Claude API ile:** `ant auth login` ile tarayıcıdan giriş yap ya da `ANTHROPIC_API_KEY` ayarla. Bu yol Claude Console
  hesabına faturalanır.

Varsayılan model `claude-opus-5-5`, çaba düzeyi `high`.

## Kullanım

Windows'ta `baslat.bat` dosyasına çift tıkla. Ya da:

```powershell
.venv\Scripts\python -m basvuru_masasi
```

Tarayıcıda `http://127.0.0.1:8765` açılır.

1. **Profilim** sayfasında kendi bilgilerini gir. Başlangıçta uydurma bir örnek profil (`ornek/profil.yaml`) durur.
   Kaydettiğinde profilin `veri/profil.yaml` olur, eski hali `veri/yedek` klasörüne saklanır. İstersen `cv_tercihleri`
   altına Claude'un CV hazırlarken uyacağı isteklerini yaz (ör. "pazarlama ilanlarında yapay zekâ projemi hep koy").
   Bunlar yeni bilgi eklemez, yalnız profildeki gerçek bilgilerin seçimini ve sırasını etkiler.
2. **Yeni ilan ekle** ile ilanın metnini yapıştır. Şirket ve pozisyonu boş bırakabilirsin, ilandan okunur.
3. Hazırlık 1 ile 3 dakika sürer. Bitince CV, ön yazı ve uyum değerlendirmesi ilanın sayfasında olur.
4. İstersen CV'yi düzenle (başlık, özet, hangi maddeler) ve yeni sürüm bas.
5. Başvuruyu ilanın sitesinden kendin gönder, sonra **Başvurdum, kaydet**.

### CV dili

Varsayılan olarak CV ilanın dilinde hazırlanır: Türkçe ilana Türkçe, İngilizce ilana İngilizce. Her ilanda yeni ilan
formundan değiştirebilirsin. Her zaman tek dil istiyorsan `.env` dosyasına `BASVURU_CV_DILI=en` ya da
`BASVURU_CV_DILI=tr` yaz. Fotoğraf varsayılan olarak Türkçe CV'de olur, İngilizce CV'de olmaz.

## Chrome eklentisi

Eklenti `chrome-eklentisi/` klasöründe. Kurulumu bir kez yapılır:

1. Chrome'da `chrome://extensions` aç, sağ üstte **Geliştirici modu**'nu aç.
2. **Paketlenmemiş öğe yükle** de ve `chrome-eklentisi` klasörünü seç.
3. Başvuru Masası'nda **Chrome eklentisi** sayfasındaki anahtarı kopyala, eklentinin simgesine basıp yapıştır.

Kullanırken ilanın başvuru formunu aç, eklentinin simgesine bas, **Formu doldur** de. Eklenti sayfayı ilan adresinden ya
da şirket adından tanır, tanıyamazsa listeden seçersin.

- Doldurduğu kutular yeşil, senin bakman gerekenler sarı, zorunlu olup cevabı olmayanlar kırmızı çerçeveyle görünür.
- Dolu kutuların üstüne yazmaz. Maaş kutusuna profildeki beklentiyi yazar (brüt soruyorsa yazmaz). Tarih, seçmeli
  sorular, aramalı listeler ve onay kutuları hep sana kalır.
- Gönder, İleri ya da Başvur düğmesine hiçbir zaman basmaz.
- Gönderdikten sonra eklentide **Başvurdum, kaydet** dersen başvuru Masa'ya işlenir.
- Yalnız simgesine bastığın sekmede çalışır (`activeTab` izni) ve yalnız `127.0.0.1:8765` adresiyle konuşur. Programla
  eklenti arasındaki her istek anahtar ister, böylece başka bir site bilgilerini okuyamaz.
- Form sayfanın içinde başka bir siteden açılıyorsa (bazı şirket siteleri Greenhouse formunu böyle gösterir) eklenti
  formu ayrı sekmede açmayı önerir.

Greenhouse, Lever, Ashby ve Workable formlarında denendi. LinkedIn Kolay Başvuru gibi birkaç sayfalık formlarda her
sayfada yeniden **Formu doldur** de.

## Mail kontrolü

Başvurduğun şirketlerden gelen cevapları Masa kendisi bulur, ilgili başvurunun altına koyar ve türünü yazar: Başvuru
alındı, Başvurun görüldü, Görüşme daveti, Olumsuz ya da Diğer dönüş. Olumsuz cevapta başvurunun durumu "Olumsuz
döndüler", görüşme davetinde "Mülakat aşamasında" olur. Masa açıkken yarım saatte bir bakar (`BASVURU_POSTA_DAKIKA` ile
değişir), listedeki **Maili şimdi kontrol et** düğmesiyle hemen de baktırabilirsin.

Bağlamak için Google'dan bir uygulama şifresi alıp `.env` dosyasına `MAIL_ADRES` ve `MAIL_UYGULAMA_SIFRESI` satırlarını
yazarsın. Adımlar Masa'daki **Mail** sayfasında tek tek yazıyor.

- Gelen kutusu IMAP ile **yalnız okuma** kipinde açılır. Hiçbir mail silinmez, taşınmaz, okundu yapılmaz.
- Önce yalnız gönderen ve konu okunur. Başvurduğun bir şirketin adı geçmiyorsa ya da gönderen bir başvuru sistemi
  (LinkedIn, Ashby, Greenhouse, Lever...) değilse mailin içi hiç indirilmez.
- İş ilanı uyarıları, bültenler ve iş kelimesi geçmeyen mailler (banka reklamı gibi) alınmaz. Şirket adındaki "Growth",
  "Digital", "Motor" gibi genel kelimeler tek başına eşleşme saymaz.
- Saklanan yalnız eşleşen maillerin konusu, göndereni, tarihi ve ilk 500 harfidir. Yanlış eşleşen maili başvurunun
  sayfasından gizleyebilirsin.

### Şifresiz yol: Claude'un Gmail bağlantısı

Uygulama şifresi yerine Claude'daki Gmail bağlantısı da kullanılabilir. Bu yolda maili Claude okur, Masa yalnız eşleştirir:

1. `python -m basvuru_masasi.posta_ice_aktar --sorgu` Gmail'de aranacak sorguyu yazar (başvuru tarihinden beri,
   başvuru sistemleri ve şirket adları).
2. Claude bu sorguyla Gmail'de arar, bulduğu mailleri `[{"id", "tarih", "kimden", "konu", "metin"}]` biçiminde bir
   JSON dosyasına yazar.
3. `python -m basvuru_masasi.posta_ice_aktar mailler.json` mailleri aynı kurallarla eşleştirir, başvurulara ekler,
   durumları günceller. Aynı mail iki kez eklenmez.

Bu yolda Masa kendi başına bakamaz. Kontrol, Claude'a "mailleri kontrol et" denince yapılır.

## Ayarlar

Hepsi isteğe bağlıdır. `.env` dosyasına yazılır.

| Ayar | Varsayılan | Ne işe yarar |
|---|---|---|
| `BASVURU_LLM` | `otomatik` | `api`, `cli` ya da `otomatik`. Claude'a hangi yoldan bağlanılacağı |
| `BASVURU_MODEL` | `claude-opus-5-5` | Kullanılan Claude modeli |
| `BASVURU_EFOR` | `high` | Claude'un çaba düzeyi |
| `BASVURU_CV_DILI` | `otomatik` | `otomatik` (ilanın dili), `tr` ya da `en` |
| `BASVURU_TAKIP_GUN` | `10` | Kaç gün sonra "cevap yok" hatırlatması çıksın |
| `BASVURU_PORT` | `8765` | Arayüzün açıldığı port |
| `BASVURU_VERI_DIZINI` | `veri/` | Verilerin durduğu klasör |
| `MAIL_ADRES`, `MAIL_UYGULAMA_SIFRESI` | boş | Mail kontrolü için Gmail adresi ve uygulama şifresi |
| `BASVURU_POSTA_DAKIKA` | `30` | Mail kaç dakikada bir kontrol edilsin (en az 5) |

## Veriler nerede durur

Her şey `veri/` klasöründe: profil, fotoğraf, `basvurular.db` (SQLite) ve her başvurunun CV dosyaları. Bu klasör git'e
gitmez. Program yalnız `127.0.0.1` adresinden açılır, ağdaki başka cihazlar erişemez, başka sitelerden gelen form
istekleri reddedilir. Eklenti anahtarı `veri/eklenti_anahtari.txt` içinde durur. İlan incelenirken profil ve ilan metni
Claude'a gönderilir, başka hiçbir yere gitmez.

## Sık sorulan sorular

**Başvuruyu benim yerime gönderir mi?**
Hayır. Masa CV'yi ve yazıları hazırlar, eklenti formu doldurur. Gönder düğmesine her zaman sen basarsın. Hiçbir
başvuru senin onayın olmadan gitmez.

**Bu bir iş başvuru botu mu?**
Hayır. Bir iş başvuru botu ilanları kendisi tarar ve otomatik iş başvurusunu senin yerine topluca yapar. Masa ise
yalnız senin seçtiğin ilan için CV'yi ve yazıları hazırlar, eklenti formu doldurur, Gönder düğmesine sen basarsın.
LinkedIn gibi siteler toplu otomatik başvuruyu kısıtlar, hesabı kapatabilir. Masa bu yüzden siteleri taramaz ve kendi
başına başvurmaz.

İstersen Masa'yı Claude in Chrome ile birlikte kullanabilirsin. Claude formu senin Chrome'unda doldurur, Gönder
düğmesine basmasını açıkça istersen onu da yapabilir. Bu senin kararındır, Masa'nın varsayılanı değildir. Böyle
kullanırsan başvuruları insan hızında ve günde makul sayıda tut.

**LinkedIn ya da başka bir site hesabımı kapatır mı?**
Masa siteleri taramaz, ilan toplamaz, arka planda başvuru yapmaz. Eklenti yalnız senin açtığın ve simgesine bastığın
sekmede, senin isteğinle çalışır. Yani siteye senin elle yaptığından farklı bir şey yapmaz.

**ATS uyumlu CV ne demek?**
Şirketlerin çoğu başvuruları bir işe alım sistemiyle (ATS) toplar. Bu sistem CV'yi düz yazıya çevirip okur, sonra
ilanın anahtar kelimelerini arar. Tablolu, iki sütunlu ya da görsel ağırlıklı CV'lerde metin karışabilir, Türkçe harfler
bozulabilir. Masa tek sütunlu, standart başlıklı bir CV basar ve bastığı PDF'i aynı şekilde okuyup sonucu gösterir.

**Türkçe CV'de fotoğraf olmalı mı?**
Türkiye'de fotoğraflı CV hâlâ yaygın, yurt dışındaki şirketler ise çoğunlukla fotoğrafsız ister. Masa varsayılan olarak
Türkçe CV'ye fotoğraf koyar, İngilizceye koymaz. Her ilanda değiştirebilirsin.

**İngilizce ilanlarda da kullanılır mı?**
Evet. Profil iki dillidir, her madde hem Türkçe hem İngilizce yazılır. İngilizce ilana İngilizce CV ve ön yazı hazırlanır.

**Ücretli mi?**
Masa ücretsiz ve açık kaynak. Claude için ya Claude Code'a giriş yapılmış olması ya da bir Claude API hesabı gerekir.

**Kendi CV şablonumu kullanabilir miyim?**
CV şablonu `basvuru_masasi/sablonlar/cv.html` dosyasıdır. Değiştirdikten sonra ATS kontrolünün hâlâ "Tamam" dediğine bak.

## Testler

```powershell
.venv\Scripts\python -m pytest -q
```

Testler Claude'u çağırmaz. Sahte bir yanıtla bütün akışı (inceleme, denetim, CV basımı, başvuru kilidi, mail eşleştirme,
arayüz) uçtan uca dener.

## Klasör yapısı

```
basvuru_masasi/
  ayarlar.py         .env ve klasörler
  profil.py          profil şeması (iki dilli metinler, madde id'leri)
  modeller.py        Claude'dan istenen yanıtın şeması
  llm.py             Claude Code ve Claude API bağlantısı
  korumalar.py       gizli talimat taraması, uydurma denetimi, yazım kuralı
  akis.py            ilan, inceleme, denetim ve CV adımları
  cikti.py           HTML şablondan tek sayfa PDF
  veritabani.py      başvurular, CV sürümleri, zaman çizelgesi
  ats.py             CV'yi işe alım sistemi gibi okuyan kontrol
  posta.py           mail okuma ve başvuruyla eşleştirme
  posta_ice_aktar.py Gmail bağlantısından gelen mailleri içeri alma
  eklenti_api.py     Chrome eklentisinin konuştuğu anahtarlı API
  web.py             yerel arayüz
  sablonlar/         sayfa ve CV şablonları
  statik/            stil ve küçük betikler
chrome-eklentisi/    formu dolduran Chrome eklentisi (Manifest V3)
ornek/profil.yaml    uydurma örnek profil
gorseller/           README ekran görüntüleri
tests/               testler
```

## Katkı

Hata bildirimi ve öneriler için issue açabilirsin. Kod değişikliği gönderirken testlerin geçtiğinden emin ol. Yeni bir
başvuru sisteminin formunu destekliyorsan hangi sitede denediğini yaz.

## Lisans

MIT. Ayrıntı [LICENSE](LICENSE) dosyasında.

## In English

**Başvuru Masası** ("application desk") is a local job application assistant built for job seekers in Turkey. Paste a
job posting and it scores the fit against your profile, writes a one page ATS friendly resume and a cover letter for
that posting in Turkish or English, checks the PDF the way an applicant tracking system reads it, fills the application
form in your own Chrome and keeps a locked record of exactly which resume and text you sent. It reads replies from
companies in your inbox and updates each application's status.

It never submits an application for you. You always press Submit yourself. Resume bullets are picked from your own
profile by id and never rewritten, so nothing made up gets into your resume. Runs on your computer with Claude
(Claude Code or the Claude API). The interface is in Turkish.
