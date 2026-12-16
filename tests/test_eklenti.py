"""Chrome eklentisinin konuştuğu API: anahtar zorunlu, doğru veri, başvuru kaydı."""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from basvuru_masasi.akis import hazirla
from basvuru_masasi.eklenti_api import anahtar_al
from basvuru_masasi.llm import SahteCalistirici
from basvuru_masasi.web import uygulama_olustur
from tests.conftest import ILAN, sahte_yanit


@pytest.fixture()
def istemci(ayarlar, depo):
    bid = depo.basvuru_ekle(ilan_metni=ILAN, ilan_url="https://jobs.example.com/acme/4567891/apply")
    hazirla(depo, ayarlar, bid, SahteCalistirici(sahte_yanit()))
    c = TestClient(uygulama_olustur(ayarlar))
    c.bid = bid  # type: ignore[attr-defined]
    c.anahtar = anahtar_al(ayarlar)  # type: ignore[attr-defined]
    return c


def _baslik(c):
    return {"X-Basvuru-Anahtari": c.anahtar}


def test_anahtarsiz_ve_yanlis_anahtar_reddedilir(istemci):
    assert istemci.get("/api/eklenti/basvurular").status_code == 401
    assert istemci.get("/api/eklenti/basvurular", headers={"X-Basvuru-Anahtari": "yanlis"}).status_code == 401
    # Başka bir siteden gelen istek de anahtarsız geçemez
    r = istemci.post(f"/api/eklenti/basvuru/{istemci.bid}/basvurdum", json={},
                     headers={"Origin": "https://kotu.example"})
    assert r.status_code == 401


def test_liste_ve_doldurma_verisi(istemci):
    r = istemci.get("/api/eklenti/basvurular", headers=_baslik(istemci))
    assert r.status_code == 200
    b = r.json()[0]
    assert b["id"] == istemci.bid and b["cv"]["surum"] == 1
    assert "4567891" in b["izler"]

    v = istemci.get(f"/api/eklenti/basvuru/{istemci.bid}", headers=_baslik(istemci)).json()
    assert v["kisi"]["ad"] == "Deniz" and v["kisi"]["soyad"] == "Yılmaz"
    assert v["kisi"]["eposta"] and v["kisi"]["linkedin"].startswith("https://")
    assert v["on_yazi"] and v["form_cevaplari"]
    assert base64.b64decode(v["cv"]["base64"]).startswith(b"%PDF")
    assert v["cv"]["dosya_adi"].endswith(".pdf") and " " not in v["cv"]["dosya_adi"]
    assert v["basvuruldu"] is False

    oy = istemci.get(f"/api/eklenti/basvuru/{istemci.bid}/on-yazi", headers=_baslik(istemci)).json()
    assert base64.b64decode(oy["base64"]).startswith(b"%PDF")


def test_eklentiden_basvuru_kaydi_yazilari_kilitler(istemci, depo):
    cv_id = depo.cv_listesi(istemci.bid)[0]["id"]
    r = istemci.post(f"/api/eklenti/basvuru/{istemci.bid}/basvurdum", json={"cv_id": cv_id},
                     headers={**_baslik(istemci), "Origin": "chrome-extension://abcdef"})
    assert r.json()["tamam"] is True
    k = depo.basvuru(istemci.bid)
    assert k["durum"] == "basvuruldu" and k["gonderilen_cv_id"] == cv_id
    assert k["gonderilen_on_yazi"] == k["on_yazi"]
    # İkinci kez kaydedilmez
    r2 = istemci.post(f"/api/eklenti/basvuru/{istemci.bid}/basvurdum", json={}, headers=_baslik(istemci))
    assert r2.json()["tamam"] is False


def test_eklenti_sayfasi_ve_anahtar_yenileme(istemci):
    s = istemci.get("/eklenti")
    assert s.status_code == 200 and istemci.anahtar in s.text and "chrome-eklentisi" in s.text
    eski = istemci.anahtar
    istemci.post("/eklenti/yenile", headers={"Origin": "http://127.0.0.1:8765"})
    assert istemci.get("/api/eklenti/durum", headers={"X-Basvuru-Anahtari": eski}).status_code == 401


def test_maas_beklentisi_profilden_gelir(ayarlar, depo):
    yol = ayarlar.profil_yolu
    metin = yol.read_text(encoding="utf-8").replace('maas_beklentisi: ""', "maas_beklentisi: 45000")
    metin = metin.replace("ofis_sehirleri: []", "ofis_sehirleri: [Ankara]")
    yol.write_text(metin, encoding="utf-8")
    from basvuru_masasi.profil import profil_yukle

    profil = profil_yukle(yol)
    assert profil.kisi.maas_beklentisi == "45000"
    assert "MAAŞ BEKLENTİSİ: 45000" in profil.claude_icin("tr") and "Ankara" in profil.claude_icin("tr")

    bid = depo.basvuru_ekle(ilan_metni=ILAN, ilan_url="https://jobs.example.com/acme/1/apply")
    hazirla(depo, ayarlar, bid, SahteCalistirici(sahte_yanit()))
    c = TestClient(uygulama_olustur(ayarlar))
    v = c.get(f"/api/eklenti/basvuru/{bid}", headers={"X-Basvuru-Anahtari": anahtar_al(ayarlar)}).json()
    assert v["kisi"]["maas_beklentisi"] == "45000"
