"""ATS kontrolü: üretilen CV'yi bir işe alım sistemi gibi düz yazıya çevirip okur."""

from __future__ import annotations

from pathlib import Path

from basvuru_masasi.akis import hazirla
from basvuru_masasi.ats import SORUN, TAMAM, _kelimeler, denetle, kelime_geciyor_mu, metni_oku
from basvuru_masasi.llm import SahteCalistirici
from basvuru_masasi.profil import profil_yukle
from tests.conftest import ILAN, sahte_yanit


def test_kelime_eslestirme():
    cv = set(_kelimeler("Built dashboards with SQL and Python. Automated weekly reporting workflows."))
    assert kelime_geciyor_mu("SQL", cv)
    assert kelime_geciyor_mu("dashboard", cv)          # çoğul ve tekil aynı kök
    assert kelime_geciyor_mu("automation", cv)          # automated ile aynı kök
    assert kelime_geciyor_mu("Python and SQL", cv)      # bağlaçlar sayılmaz
    assert not kelime_geciyor_mu("Tableau", cv)
    assert not kelime_geciyor_mu("Kubernetes", cv)


def test_uretilen_cv_ats_tarafindan_okunur(ayarlar, depo):
    bid = depo.basvuru_ekle(ilan_metni=ILAN)
    hazirla(depo, ayarlar, bid, SahteCalistirici(sahte_yanit()))
    cv = depo.cv_listesi(bid)[0]
    profil = profil_yukle(ayarlar.profil_yolu)
    sonuc = denetle(Path(cv["pdf_yolu"]), profil, cv["dil"], ["SQL", "Python", "Power BI"], bool(cv["fotografli"]))
    durumlar = {b.ad: b.durum for b in sonuc.bulgular}
    # Bitişik harf (ﬁ ﬂ) yok, ad ve iletişim okunuyor, başlıklar standart, tek sayfa
    assert durumlar["Harfler doğru okunuyor mu"] == TAMAM
    assert durumlar["Ad ve iletişim bilgileri"] == TAMAM
    assert durumlar["Bölüm başlıkları"] == TAMAM
    assert durumlar["Sayfa ve dosya"] == TAMAM
    metin, _ = metni_oku(Path(cv["pdf_yolu"]))
    assert not any(c in metin for c in "ﬀﬁﬂﬃﬄ")
    assert sonuc.kapsam >= 60


def test_eksik_anahtar_kelime_profilde_yoksa_eklenmez_der(ayarlar, depo):
    bid = depo.basvuru_ekle(ilan_metni=ILAN)
    hazirla(depo, ayarlar, bid, SahteCalistirici(sahte_yanit()))
    cv = depo.cv_listesi(bid)[0]
    profil = profil_yukle(ayarlar.profil_yolu)
    sonuc = denetle(Path(cv["pdf_yolu"]), profil, "en", ["Kubernetes", "Terraform", "Go", "Rust", "SQL"], False)
    assert "Kubernetes" in sonuc.eksik and "Kubernetes" not in sonuc.eksik_profilde_var
    assert next(b for b in sonuc.bulgular if b.ad == "İlanın anahtar kelimeleri").durum == SORUN
