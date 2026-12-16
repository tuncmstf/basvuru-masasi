from datetime import date

from basvuru_masasi.akis import hazirla
from basvuru_masasi.llm import SahteCalistirici
from basvuru_masasi.korumalar import yasakli_isaret_var

from .conftest import ILAN, sahte_yanit


def test_uctan_uca_sahte_claude(depo, ayarlar):
    bid = depo.basvuru_ekle(ILAN, kaynak="Kariyer.net", cv_dili="tr", fotografli=False)
    calistirici = SahteCalistirici(sahte_yanit())
    hazirla(depo, ayarlar, bid, calistirici)

    kayit = depo.basvuru(bid)
    assert kayit["durum"] == "hazir", kayit["hata"]
    assert kayit["sirket"] == "Örnek Lojistik A.Ş."
    assert kayit["puan"] == 4.3

    # Yasaklı işaretler temizlendi
    assert not yasakli_isaret_var(kayit["analiz"]["karar_gerekcesi"])
    assert not yasakli_isaret_var(kayit["analiz"]["cv_plani"]["ozet"])

    # Profilde olmayan madde id'si CV'ye giremez
    secilen = kayit["analiz"]["cv_plani"]["maddeler"][0]["madde_idleri"]
    assert "uydurma-id" not in secilen
    uyarilar = " ".join(kayit["uyarilar"])
    assert "uydurma-id" in uyarilar

    # Ön yazıdaki uydurma sayı ve ad yakalanır
    assert "40" in uyarilar
    # İlanda istenen ama profilde olmayan araç ("Tableau sertifikam var") yakalanır
    assert any("Ön yazı: ilanda geçen ama profilinde olmayan" in u and "Tableau" in u for u in kayit["uyarilar"])
    # Şirket adı uyarı sayılmaz
    assert not any("Lojistik" in u for u in kayit["uyarilar"])

    # İlan ve profil istemin içinde
    assert "Örnek Lojistik" in calistirici.son_istem and "op-pano" in calistirici.son_istem

    cvler = depo.cv_listesi(bid)
    assert len(cvler) == 1 and cvler[0]["sayfa"] == 1

    depo.guncelle(bid, on_yazi="ilk metin")
    depo.basvuruldu_isaretle(bid, cvler[0]["id"], date(2026, 12, 16))
    depo.guncelle(bid, on_yazi="sonradan değişti")
    kayit = depo.basvuru(bid)
    assert kayit["gonderilen_on_yazi"] == "ilk metin"
    assert kayit["durum"] == "basvuruldu" and kayit["basvuru_tarihi"] == "2026-12-16"


def test_claude_hatasi_kayda_yazilir(depo, ayarlar):
    from basvuru_masasi.llm import LLMHatasi

    class Bozuk:
        ad = "bozuk"

        def json_uret(self, *a):
            raise LLMHatasi("Claude Code'a giriş yapılmamış görünüyor.")

    bid = depo.basvuru_ekle(ILAN)
    hazirla(depo, ayarlar, bid, Bozuk())
    kayit = depo.basvuru(bid)
    assert kayit["durum"] == "hata" and "giriş" in kayit["hata"]


def test_cv_tercihleri_claudea_gider_ama_kaynak_sayilmaz(ayarlar):
    import yaml
    from basvuru_masasi.profil import profil_yukle

    veri = yaml.safe_load(ayarlar.profil_yolu.read_text(encoding="utf-8"))
    veri["cv_tercihleri"] = ["Raporlama ilanlarında Zebrafon projesini koy."]
    ayarlar.profil_yolu.write_text(yaml.safe_dump(veri, allow_unicode=True), encoding="utf-8")
    profil = profil_yukle(ayarlar.profil_yolu)

    assert "CV TERCİHLERİ: Raporlama ilanlarında Zebrafon projesini koy." in profil.claude_icin("tr")
    # Tercihteki kelime uydurma denetiminde profilden gelmiş sayılmamalı
    assert "Zebrafon" not in profil.kaynak_metni()
