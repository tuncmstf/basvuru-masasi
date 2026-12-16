from datetime import date
from email.message import EmailMessage
from email.utils import format_datetime
from datetime import datetime

from basvuru_masasi.posta import eslesen_basvuru, mail_oku, posta_turu, sirket_anahtarlari, tara

ILAN = "Growth Specialist ilanı. " * 20


def _mail(kimden: str, konu: str, govde: str, gun: str = "2026-12-18 10:00", html: bool = False) -> bytes:
    m = EmailMessage()
    m["From"] = kimden
    m["To"] = "aday@example.com"
    m["Subject"] = konu
    m["Date"] = format_datetime(datetime.fromisoformat(gun))
    m["Message-ID"] = f"<{abs(hash((kimden, konu, gun)))}@test>"
    if html:
        m.set_content("<html><body><p>" + govde + "</p></body></html>", subtype="html")
    else:
        m.set_content(govde)
    return bytes(m)


class SahteKutu:
    def __init__(self, mailler: list[bytes]) -> None:
        self.mailler = {str(i): m for i, m in enumerate(mailler, 1)}
        self.govdesi_istenen: list[str] = []

    def basliklar(self, baslangic: date):
        for uid, ham in self.mailler.items():
            yield uid, ham.split(b"\n\n", 1)[0] + b"\n\n"

    def tam(self, uid: str) -> bytes:
        self.govdesi_istenen.append(uid)
        return self.mailler[uid]

    def kapat(self) -> None:
        pass


def _basvurulmus(depo, sirket, pozisyon, url, gun="2026-12-16"):
    bid = depo.basvuru_ekle(ILAN, sirket=sirket, pozisyon=pozisyon, ilan_url=url)
    cv_id = depo.cv_ekle(bid, dil="en", fotografli=False, plan={}, pdf_yolu="x.pdf", html_yolu="x.html",
                         sayfa=1, cikarilan=[])
    depo.basvuruldu_isaretle(bid, cv_id, date.fromisoformat(gun))
    return bid


def test_sirket_anahtarlari_genel_kelimeyle_eslesmez():
    assert "growth" not in sirket_anahtarlari("Growth Partners")
    assert "growth partners" in sirket_anahtarlari("Growth Partners", "https://www.careers-page.com/growth-partners/job/7Y")
    assert "mavi bank" in sirket_anahtarlari("Mavi Bank")
    assert "kuzeyoyun" in sirket_anahtarlari("Kuzey Oyun", "https://jobs.ashbyhq.com/kuzeyoyun/a1b2")
    assert "global" not in sirket_anahtarlari("Global Teknoloji")


def test_tur_once_konuya_bakar():
    alindi = mail_oku(_mail("LinkedIn <jobs-noreply@linkedin.com>", "Deniz, your application was sent to Mavi Bank",
                            "Next steps: the hiring team may contact you for an interview."))
    assert posta_turu(alindi) == "alindi"
    red = mail_oku(_mail("Kuzey Oyun <no-reply@ashbyhq.com>", "Your application to Kuzey Oyun",
                         "Thank you for applying. Unfortunately we decided to move forward with other candidates."))
    assert posta_turu(red) == "olumsuz"
    davet = mail_oku(_mail("Ayşe <ayse@laleklinik.example>", "SEO İçerik Uzmanı pozisyonu",
                           "Merhaba Deniz Bey, sizi mülakata davet etmek isteriz. Uygun olduğunuz gün ve saati yazar mısınız?"))
    assert posta_turu(davet) == "gorusme"
    goruldu = mail_oku(_mail("LinkedIn <jobs-noreply@linkedin.com>", "Your application was viewed by Global Teknoloji", "x"))
    assert posta_turu(goruldu) == "goruldu"


def test_banka_reklami_ve_ilan_uyarisi_eslesmez(depo):
    _basvurulmus(depo, "Mavi Bank", "Junior Data Analyst", "https://www.linkedin.com/jobs/view/1/")
    kayitlar = depo.basvurular()
    reklam = mail_oku(_mail("Mavi Bank <bilgi@mavibank.example>", "Kredi kartı başvurunuz onaylandı",
                            "Kartınız hazır, kampanyalardan yararlanın."))
    assert eslesen_basvuru(reklam, kayitlar) is None
    uyari = mail_oku(_mail("LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>", "Mavi Bank is hiring",
                           "New job: Junior Data Analyst at Mavi Bank. Apply now."))
    assert eslesen_basvuru(uyari, kayitlar) is None


def test_tarama_maili_dogru_basvuruya_baglar_ve_durumu_gunceller(depo):
    banka = _basvurulmus(depo, "Mavi Bank", "Junior Data Analyst", "https://www.linkedin.com/jobs/view/1/")
    oyun = _basvurulmus(depo, "Kuzey Oyun", "Growth Specialist",
                         "https://jobs.ashbyhq.com/kuzeyoyun/a1b2")
    growth = _basvurulmus(depo, "Growth Partners", "Performance Marketing Specialist",
                          "https://www.careers-page.com/growth-partners/job/7Y")
    kutu = SahteKutu([
        _mail("LinkedIn <jobs-noreply@linkedin.com>", "Deniz, your application was sent to Mavi Bank",
              "Your application was sent to Mavi Bank. Junior Data Analyst."),
        _mail("Kuzey Oyun <no-reply@ashbyhq.com>", "Update on your application",
              "Hi Deniz, thank you for applying to the Growth Specialist role. Unfortunately we "
              "decided to move forward with other candidates.", html=True),
        _mail("Annem <anne@example.com>", "Akşam yemeği", "Eve gelirken ekmek al."),
        _mail("Growth Hacking Weekly <news@growthweekly.com>", "10 growth tips", "Growth tips for your job."),
        # Başvurudan çok önceki mail sayılmaz
        _mail("LinkedIn <jobs-noreply@linkedin.com>", "Your application was sent to Mavi Bank", "eski",
              gun="2026-11-01 09:00"),
    ])
    sonuc = tara(depo, kutu)
    assert sonuc.yeni == 2
    assert [p["tur"] for p in depo.postalar(banka)] == ["alindi"]
    assert [p["tur"] for p in depo.postalar(oyun)] == ["olumsuz"]
    assert depo.postalar(growth) == []
    assert depo.basvuru(oyun)["durum"] == "olumsuz"
    assert depo.basvuru(banka)["durum"] == "basvuruldu"      # "alındı" durumu değiştirmez
    # Kişisel mailin gövdesi hiç indirilmez
    assert "3" not in kutu.govdesi_istenen
    # İkinci tarama aynı mailleri tekrar eklemez
    assert tara(depo, kutu).yeni == 0
    assert depo.kv_oku("posta_son_kontrol")


def test_gmail_baglantisindan_ice_aktarma(depo):
    from basvuru_masasi.posta import gmail_sorgusu, ice_aktar
    klinik = _basvurulmus(depo, "Lale Klinik", "SEO İçerik Uzmanı", "https://www.linkedin.com/jobs/view/2/")
    sorgu = gmail_sorgusu(depo)
    assert sorgu.startswith("after:2026/12/15 (") and '"lale klinik"' in sorgu and "from:jobs-noreply@linkedin.com" in sorgu
    kayitlar = [
        {"id": "a1", "tarih": "2026-12-18T09:30:00Z", "kimden": "Ayşe Yılmaz <ayse@laleklinik.example>",
         "konu": "SEO İçerik Uzmanı başvurunuz", "metin": "Merhaba, sizi görüşmeye davet etmek istiyoruz."},
        {"id": "a2", "tarih": "1797500000000", "kimden": "Kampanya <info@market.com>", "konu": "İndirim",
         "metin": "Yılbaşı indirimi."},
        {"id": "a3", "tarih": "bozuk tarih", "kimden": "x", "konu": "x", "metin": "x"},
    ]
    sonuc = ice_aktar(depo, kayitlar)
    assert sonuc.bakilan == 3 and sonuc.yeni == 1
    assert sonuc.eklenenler == ['Lale Klinik: Görüşme daveti, "SEO İçerik Uzmanı başvurunuz"']
    assert depo.basvuru(klinik)["durum"] == "mulakat"
    assert depo.kv_oku("posta_yontem") == "gmail"
    assert ice_aktar(depo, kayitlar).yeni == 0
