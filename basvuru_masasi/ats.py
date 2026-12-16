"""ATS kontrolü: CV'yi bir başvuru takip sisteminin okuyacağı gibi okur ve sorunları sade Türkçeyle söyler.

ATS'ler PDF'ten düz metin çıkarır, sonra ad, iletişim, bölümler, tarihler ve anahtar kelimeleri arar. Burada
aynı şey pypdf ile yapılır. Gerçek bir ATS'nin yerini tutmaz, ama metnin bozuk okunması, bölümlerin karışması
ya da ilanın kelimelerinin CV'de hiç geçmemesi gibi en sık sorunları yakalar.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader

from .profil import Dil, Profil

TAMAM, DIKKAT, SORUN = "tamam", "dikkat", "sorun"

# Her bölüm için ATS'lerin tanıdığı başlık adları (biri yeterli)
BEKLENEN_BASLIKLAR: dict[str, list[tuple[str, ...]]] = {
    "en": [("WORK EXPERIENCE", "EXPERIENCE", "PROFESSIONAL EXPERIENCE", "EMPLOYMENT", "WORK HISTORY"),
           ("EDUCATION",), ("SKILLS", "TECHNICAL SKILLS")],
    "tr": [("İŞ DENEYİMİ", "DENEYİM", "MESLEKİ DENEYİM", "İŞ TECRÜBESİ"), ("EĞİTİM",),
           ("BECERİLER", "YETENEKLER", "YETKİNLİKLER")],
}

# Bitişik harfler, özel kullanım alanı ve bozuk karakterler: ATS'de kelime aramasını bozar
_TUHAF = re.compile("[ﬀ-ﬆ-�]")

_ETKISIZ = {
    "and", "or", "the", "of", "for", "with", "to", "in", "on", "a", "an", "based", "skills", "experience",
    "ve", "ile", "için", "bir", "olan", "bilgisi", "deneyimi", "tecrübesi",
}


@dataclass
class Bulgu:
    ad: str
    durum: str
    aciklama: str


@dataclass
class AtsSonucu:
    bulgular: list[Bulgu]
    bulunan: list[str] = field(default_factory=list)
    eksik: list[str] = field(default_factory=list)
    eksik_profilde_var: list[str] = field(default_factory=list)  # CV'ye girebilir
    metin: str = ""

    @property
    def kapsam(self) -> int:
        toplam = len(self.bulunan) + len(self.eksik)
        return round(100 * len(self.bulunan) / toplam) if toplam else 0

    @property
    def ozet(self) -> str:
        sorun = sum(b.durum == SORUN for b in self.bulgular)
        dikkat = sum(b.durum == DIKKAT for b in self.bulgular)
        if sorun:
            return f"{sorun} sorun var, göndermeden önce düzelt"
        if dikkat:
            return f"ATS okuyabilir, {dikkat} noktaya dikkat"
        return "ATS sorunsuz okuyor"

    @property
    def genel_durum(self) -> str:
        if any(b.durum == SORUN for b in self.bulgular):
            return SORUN
        return DIKKAT if any(b.durum == DIKKAT for b in self.bulgular) else TAMAM


def _kucuk(metin: str) -> str:
    return unicodedata.normalize("NFKC", metin).replace("İ", "i").casefold()


def _kelimeler(metin: str) -> list[str]:
    return re.findall(r"[a-zçğıöşü0-9+#]+", _kucuk(metin))


def _kok(kelime: str) -> str:
    if len(kelime) > 3 and kelime.endswith("s") and not kelime.endswith("ss"):
        kelime = kelime[:-1]
    return kelime


def kelime_geciyor_mu(ifade: str, cv_kelimeleri: set[str]) -> bool:
    """İfadenin anlamlı her kelimesi CV'de (ek almış haliyle de olsa) geçiyor mu."""
    parcalar = [_kok(k) for k in _kelimeler(ifade) if k not in _ETKISIZ]
    if not parcalar:
        return True
    for p in parcalar:
        if len(p) < 4:
            if not any(_kok(k) == p for k in cv_kelimeleri):
                return False
        else:
            onek = p[: max(4, min(len(p), 7))]
            if not any(k.startswith(onek) for k in cv_kelimeleri):
                return False
    return True


def metni_oku(pdf: Path) -> tuple[str, int]:
    okuyucu = PdfReader(str(pdf))
    return "\n".join((s.extract_text() or "") for s in okuyucu.pages), len(okuyucu.pages)


def denetle(pdf: Path, profil: Profil, dil: Dil, anahtar_kelimeler: list[str], fotografli: bool) -> AtsSonucu:
    metin, sayfa = metni_oku(pdf)
    bulgular: list[Bulgu] = []
    kucuk = _kucuk(metin)

    # 1. Metin hiç okunuyor mu
    if len(metin.strip()) < 400:
        bulgular.append(Bulgu("Metin okunuyor mu", SORUN,
                              "PDF'ten neredeyse hiç yazı çıkmadı. ATS bu CV'yi boş görür."))
    else:
        bulgular.append(Bulgu("Metin okunuyor mu", TAMAM, f"PDF'ten {len(metin.split())} kelime okunuyor."))

    # 2. Harfler doğru mu
    tuhaf = sorted(set(_TUHAF.findall(metin)))
    ad_dogru = profil.kisi.ad in metin
    if tuhaf:
        bulgular.append(Bulgu("Harfler doğru okunuyor mu", SORUN,
                              "Bazı harfler bozuk okunuyor (" + " ".join(tuhaf) + "). ATS bu kelimeleri arayınca bulamaz."))
    elif not ad_dogru:
        bulgular.append(Bulgu("Harfler doğru okunuyor mu", SORUN,
                              f"Adın \"{profil.kisi.ad}\" olarak okunmuyor. Türkçe harfler bozuluyor olabilir."))
    else:
        bulgular.append(Bulgu("Harfler doğru okunuyor mu", TAMAM, "Türkçe harfler dahil bütün harfler düzgün okunuyor."))

    # 3. Ad ve iletişim
    eksik_iletisim = []
    if profil.kisi.ad and _kucuk(profil.kisi.ad) not in _kucuk(metin[:400]):
        eksik_iletisim.append("ad en üstte değil")
    if not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", metin):
        eksik_iletisim.append("e-posta yok")
    if not re.search(r"\+?\d[\d ()-]{8,}\d", metin):
        eksik_iletisim.append("telefon yok")
    bulgular.append(Bulgu("Ad ve iletişim bilgileri", SORUN if eksik_iletisim else TAMAM,
                          ("Eksik: " + ", ".join(eksik_iletisim) + ".") if eksik_iletisim
                          else "Ad en üstte, e-posta ve telefon okunuyor."))

    # 4. Bölüm başlıkları ve sırası (başlık kendi satırında durmalı)
    satirlar = [_kucuk(s.strip()) for s in metin.splitlines()]
    yerler, bulunan_basliklar, eksik_baslik = [], [], []
    for adlar in BEKLENEN_BASLIKLAR[dil]:
        yer = next((i for i, s in enumerate(satirlar) if s in {_kucuk(a) for a in adlar}), -1)
        if yer < 0:
            eksik_baslik.append(adlar[0])
        else:
            yerler.append(yer)
            bulunan_basliklar.append(metin.splitlines()[yer].strip())
    if eksik_baslik:
        bulgular.append(Bulgu("Bölüm başlıkları", DIKKAT,
                              "ATS'nin tanıdığı şu başlıklar bulunamadı: " + ", ".join(eksik_baslik) + "."))
    elif yerler != sorted(yerler):
        bulgular.append(Bulgu("Bölüm başlıkları", DIKKAT, "Başlıklar var ama metin karışık sırayla okunuyor."))
    else:
        bulgular.append(Bulgu("Bölüm başlıkları", TAMAM,
                              "Standart başlıklar (" + ", ".join(bulunan_basliklar) + ") doğru sırayla okunuyor."))

    # 5. Deneyimler ve tarihler
    sirketler = [d.sirket.al(dil) for d in profil.deneyim]
    konumlar = [kucuk.find(_kucuk(s)) for s in sirketler]
    tarih_yok = [d.tarih.al(dil) for d in profil.deneyim if _kucuk(d.tarih.al(dil)) not in kucuk]
    if any(k < 0 for k in konumlar):
        kayip = [s for s, k in zip(sirketler, konumlar) if k < 0]
        bulgular.append(Bulgu("Deneyimler ve tarihler", DIKKAT, "Şu iş yerleri metinde bulunamadı: " + ", ".join(kayip)))
    elif tarih_yok:
        bulgular.append(Bulgu("Deneyimler ve tarihler", DIKKAT, "Şu tarihler okunamadı: " + ", ".join(tarih_yok)))
    else:
        bulgular.append(Bulgu("Deneyimler ve tarihler", TAMAM,
                              f"{len(sirketler)} iş yeri ve tarihleri okunuyor, en yenisi üstte."))

    # 6. Sayfa ve dosya
    boyut_kb = pdf.stat().st_size // 1024
    if sayfa > 1:
        bulgular.append(Bulgu("Sayfa ve dosya", DIKKAT, f"CV {sayfa} sayfa. Junior başvurularda tek sayfa beklenir."))
    elif boyut_kb > 2048:
        bulgular.append(Bulgu("Sayfa ve dosya", DIKKAT, f"Dosya {boyut_kb} KB. Bazı formlar 2 MB üstünü kabul etmez."))
    else:
        bulgular.append(Bulgu("Sayfa ve dosya", TAMAM, f"Tek sayfa, {boyut_kb} KB, PDF."))

    # 8. Fotoğraf
    if fotografli and dil == "en":
        bulgular.append(Bulgu("Fotoğraf", DIKKAT,
                              "İngilizce CV'de fotoğraf var. Yurt dışı şirketleri ve çoğu ATS fotoğrafsız CV bekler."))
    elif fotografli:
        bulgular.append(Bulgu("Fotoğraf", TAMAM, "Türkçe CV'de fotoğraf yaygın. ATS fotoğrafı okumaz, metni etkilemez."))
    else:
        bulgular.append(Bulgu("Fotoğraf", TAMAM, "Fotoğraf yok."))

    # 9. Anahtar kelimeler
    cv_kelimeleri = set(_kelimeler(metin))
    bulunan = [k for k in anahtar_kelimeler if kelime_geciyor_mu(k, cv_kelimeleri)]
    eksik = [k for k in anahtar_kelimeler if k not in bulunan]
    profil_kelimeleri = set(_kelimeler(profil.kaynak_metni()))
    profilde_var = [k for k in eksik if kelime_geciyor_mu(k, profil_kelimeleri)]
    sonuc = AtsSonucu(bulgular, bulunan, eksik, profilde_var, metin)
    if anahtar_kelimeler:
        oran = sonuc.kapsam
        durum = TAMAM if oran >= 60 else DIKKAT if oran >= 40 else SORUN
        bulgular.append(Bulgu("İlanın anahtar kelimeleri", durum,
                              f"İlandaki {len(anahtar_kelimeler)} anahtar kelimenin {len(bulunan)} tanesi CV'de geçiyor "
                              f"(yüzde {oran})."))
    return sonuc


@lru_cache(maxsize=64)
def _onbellekli(pdf: str, degisme: float, profil_degisme: float, profil_yolu: str, dil: str,
                anahtarlar: tuple[str, ...], fotografli: bool) -> AtsSonucu:
    from .profil import profil_yukle

    return denetle(Path(pdf), profil_yukle(Path(profil_yolu)), dil, list(anahtarlar), fotografli)  # type: ignore[arg-type]


def denetle_onbellekli(pdf: Path, profil_yolu: Path, dil: str, anahtar_kelimeler: list[str],
                       fotografli: bool) -> AtsSonucu:
    return _onbellekli(str(pdf), pdf.stat().st_mtime, profil_yolu.stat().st_mtime, str(profil_yolu), dil,
                       tuple(anahtar_kelimeler), fotografli)
