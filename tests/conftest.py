"""Ortak test hazırlıkları: örnek profil, geçici veri klasörü ve sahte Claude yanıtı."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from basvuru_masasi.ayarlar import ORNEK_PROFIL, Ayarlar
from basvuru_masasi.veritabani import Depo

ILAN = """Junior Data Analyst, Örnek Lojistik A.Ş., Ankara (hibrit)

Aranan nitelikler:
- İstatistik ya da ilgili bölüm mezunu
- SQL ve Python bilgisi
- Power BI ile pano deneyimi
- Tercihen Tableau bilgisi

Maaş: belirtilmemiş. Yemek kartı ve servis var.
"""


def sahte_yanit() -> dict:
    return {
        "ilan": {
            "sirket": "Örnek Lojistik A.Ş.", "pozisyon": "Junior Data Analyst", "konum": "Ankara",
            "calisma_sekli": "hibrit", "deneyim_beklentisi": "0-2 yıl", "maas": "", "maas_turu": "belirtilmemis",
            "ozel_sartlar": [], "yan_haklar": ["Yemek kartı", "Servis"],
            "kisa_ozet": "Raporlama ve pano işi yapacak junior veri analisti arıyorlar.",
        },
        "gereksinimler": [
            {"madde": "SQL ve Python", "onem": "sart", "uyum": "guclu", "kanit": "Python ile rapor otomasyonu",
             "kanit_idleri": ["op-rapor"]},
            {"madde": "Power BI", "onem": "sart", "uyum": "guclu", "kanit": "12 müdürlük pano",
             "kanit_idleri": ["op-pano"]},
            {"madde": "Tableau", "onem": "arti", "uyum": "yok", "kanit": "", "kanit_idleri": []},
        ],
        "puan": 4.3, "karar": "basvur", "karar_gerekcesi": "Şartların hepsi karşılanıyor — yalnız Tableau eksik.",
        "guclu_yanlar": ["Power BI pano deneyimi"],
        "eksikler": [{"eksik": "Tableau", "nasil_kapatilir": "Kısa bir ücretsiz eğitimle başlanabilir"}],
        "sorulacaklar": ["Maaş brüt mü net mi?"],
        "dikkat_edilecekler": [],
        "anahtar_kelimeler": ["SQL", "Python", "Power BI"],
        "cv_plani": {
            "unvan": "Junior Data Analyst", "ozet": "SQL ve Python ile pano kuran veri analisti; 12 müdür kullanıyor.",
            "yetkinlikler": ["SQL", "Power BI"],
            "maddeler": [{"deneyim_id": "ornek-perakende", "madde_idleri": ["op-pano", "op-rapor", "uydurma-id"]}],
            "proje_idleri": ["ornek-proje"], "beceri_sirasi": ["veri"], "gonulluluk_goster": False,
            "dusurme_sirasi": ["op-rapor"],
        },
        "on_yazi": "Sayın Yetkili,\n\nPower BI ile 12 mağaza müdürünün kullandığı panoyu kurdum. Tableau sertifikam da var, 40 rapor hazırladım.\n\nDeniz Yılmaz",
        "kisa_aciklama": "Raporlama işini seviyorum.",
        "form_cevaplari": [{"soru": "Neden biz?", "cevap": "Lojistik verisi ilgimi çekiyor."}],
    }


@pytest.fixture()
def ayarlar(tmp_path: Path) -> Ayarlar:
    veri = tmp_path / "veri"
    veri.mkdir()
    shutil.copy(ORNEK_PROFIL, veri / "profil.yaml")
    return Ayarlar(veri_dizini=veri, llm="cli", model="claude-opus-5-5", efor="high", claude_bin="claude", host="127.0.0.1",
                   port=8765, takip_gun=10)


@pytest.fixture()
def depo(ayarlar: Ayarlar) -> Depo:
    return Depo(ayarlar.db_yolu)
