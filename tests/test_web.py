import re
from datetime import date, timedelta

from fastapi.testclient import TestClient

from basvuru_masasi.akis import hazirla
from basvuru_masasi.llm import SahteCalistirici
from basvuru_masasi.web import uygulama_olustur

from .conftest import ILAN, sahte_yanit


def _hazir_basvuru(depo, ayarlar):
    bid = depo.basvuru_ekle(ILAN, kaynak="Kariyer.net", cv_dili="tr")
    hazirla(depo, ayarlar, bid, SahteCalistirici(sahte_yanit()))
    return bid


def test_bos_liste_ne_yapacagini_anlatir(ayarlar):
    istemci = TestClient(uygulama_olustur(ayarlar))
    sayfa = istemci.get("/").text
    assert "Henüz hiç ilan eklemedin" in sayfa and "Yeni ilan ekle" in sayfa


def test_kisa_ilan_reddedilir(ayarlar):
    istemci = TestClient(uygulama_olustur(ayarlar))
    yanit = istemci.post("/yeni", data={"ilan_metni": "kısa"})
    assert "İlan metni çok kısa" in yanit.text


def test_basvuru_akisi_ve_kilit(depo, ayarlar):
    bid = _hazir_basvuru(depo, ayarlar)
    istemci = TestClient(uygulama_olustur(ayarlar))

    detay = istemci.get(f"/basvuru/{bid}").text
    assert "Başvurunu yaptın mı" in detay and "Başvurdum, kaydet" in detay
    assert "Göndermeden önce bunlara bak" in detay
    assert "ATS kontrolü" in detay and "Harfler doğru okunuyor mu" in detay

    # Elle düzenleyip yeni sürüm bas: bir madde çıkar, özeti değiştir
    yanit = istemci.post(f"/basvuru/{bid}/cv-bas", data={
        "unvan": "Veri Analisti", "ozet": "Elle yazılmış özet; noktalı virgüllü.", "madde": ["op-pano"],
    })
    assert yanit.status_code == 200
    cvler = depo.cv_listesi(bid)
    assert [c["surum"] for c in cvler] == [2, 1]
    plan = cvler[0]["plan"]
    assert plan["maddeler"][0]["madde_idleri"] == ["op-pano"]
    assert ";" not in plan["ozet"] and not cvler[0]["fotografli"]

    # PDF açılır
    pdf = istemci.get(f"/cv/{cvler[0]['id']}.pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    # Başvurdum: sürüm 1 gönderildi
    istemci.post(f"/basvuru/{bid}/yazilar", data={"on_yazi": "Gönderilen ön yazı", "kisa_aciklama": "Kısa"})
    istemci.post(f"/basvuru/{bid}/basvurdum", data={"cv_id": cvler[1]["id"], "tarih": (date.today() - timedelta(days=15)).isoformat()})
    istemci.post(f"/basvuru/{bid}/yazilar", data={"on_yazi": "Sonradan değişti", "kisa_aciklama": "Yeni"})
    detay = istemci.get(f"/basvuru/{bid}").text
    assert "Bu ilana ne gönderdin" in detay and "Gönderilen ön yazı" in detay
    assert "Sürüm 1, Türkçe" in detay and "15 gündür cevap yok" in detay

    # Başvurulmuş ilan yeniden hazırlanamaz
    istemci.post(f"/basvuru/{bid}/yeniden-hazirla", data={"cv_dili": "en"})
    assert depo.basvuru(bid)["cv_dili"] == "tr"

    istemci.post(f"/basvuru/{bid}/durum", data={"durum": "mulakat", "not": "Pazartesi 10:00"})
    istemci.post(f"/basvuru/{bid}/not", data={"not": "İK aradı"})
    olaylar = " ".join(o["aciklama"] for o in depo.olaylar(bid))
    assert "Pazartesi 10:00" in olaylar and "İK aradı" in olaylar

    liste = istemci.get("/?suzgec=suruyor").text
    assert "Mülakat aşamasında" in liste and re.search(r"Sürüm 1", liste)

    istemci.post(f"/basvuru/{bid}/sil")
    assert depo.basvuru(bid) is None
    assert not (ayarlar.dosya_dizini / str(bid)).exists()


def test_baska_siteden_gelen_istek_reddedilir(depo, ayarlar):
    bid = _hazir_basvuru(depo, ayarlar)
    istemci = TestClient(uygulama_olustur(ayarlar))
    yanit = istemci.post(f"/basvuru/{bid}/sil", headers={"origin": "https://kotu-site.example"})
    assert yanit.status_code == 403 and depo.basvuru(bid) is not None


def test_bozuk_profil_kaydedilmez(ayarlar):
    istemci = TestClient(uygulama_olustur(ayarlar))
    once = ayarlar.profil_yolu.read_text(encoding="utf-8")
    yanit = istemci.post("/profil", data={"metin": "kisi:\n  ad: Eksik\n"})
    assert "Profil kaydedilmedi" in yanit.text
    assert ayarlar.profil_yolu.read_text(encoding="utf-8") == once
    yanit = istemci.post("/profil", data={"metin": once})
    assert "Profil kaydedildi" in yanit.text and list((ayarlar.veri_dizini / "yedek").iterdir())


def test_yarim_kalan_hazirlik_hataya_doner(depo, ayarlar):
    bid = depo.basvuru_ekle(ILAN)
    uygulama_olustur(ayarlar)
    assert depo.basvuru(bid)["durum"] == "hata"


def test_mail_sayfasi_ve_gelen_mailler(depo, ayarlar, monkeypatch):
    from datetime import date
    monkeypatch.delenv("MAIL_ADRES", raising=False)
    monkeypatch.delenv("MAIL_UYGULAMA_SIFRESI", raising=False)
    bid = _hazir_basvuru(depo, ayarlar)
    cv_id = depo.cv_listesi(bid)[0]["id"]
    depo.basvuruldu_isaretle(bid, cv_id, date.today())
    istemci = TestClient(uygulama_olustur(ayarlar))

    posta = istemci.get("/posta").text
    assert "Mail bağlı değil" in posta and "Uygulama şifresi oluştur" in posta
    assert "Maili bağla" in istemci.get("/").text
    assert "Mail bağlı değil, bu yüzden" in istemci.get(f"/basvuru/{bid}").text

    depo.posta_ekle(bid, mesaj_id="<1@x>", tarih="2026-12-18T10:00:00", kimden="İK <ik@ornek.com>",
                    konu="Görüşme daveti", tur="gorusme", ozet="Sizi mülakata davet ediyoruz.")
    detay = istemci.get(f"/basvuru/{bid}").text
    assert "Gelen mailler" in detay and "Görüşme daveti" in detay and "Mailin başını göster" in detay
    assert "Son mail: Görüşme daveti" in istemci.get("/").text

    pid = depo.postalar(bid)[0]["id"]
    yanit = istemci.post(f"/posta/{pid}/gizle", follow_redirects=False)
    assert yanit.headers["location"].startswith(f"/basvuru/{bid}?mesaj=") and yanit.headers["location"].endswith("#mailler")
    assert depo.postalar(bid) == []

    # Bağlı değilken kontrol düğmesi ne yapılacağını söyler
    yanit = istemci.post("/posta/kontrol", data={"geri": "/posta"})
    assert "Mail bağlı değil" in yanit.text
