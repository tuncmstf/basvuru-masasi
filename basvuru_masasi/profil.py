"""Ana profil: adayın gerçek geçmişi. CV'deki her bilgi buradan gelir.

Profil YAML dosyasıdır. Metinler iki dillidir: `{en: ..., tr: ...}`. Tek dilde yazılan
metin iki dil için de kullanılır. CV maddelerinin her biri bir `id` taşır. Claude maddeleri
yeniden yazmaz, yalnız id'leriyle seçer ve sıralar. Böylece CV'ye profilde olmayan bir
cümle giremez.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

Dil = Literal["tr", "en"]


class Metin(BaseModel):
    en: str = ""
    tr: str = ""

    def al(self, dil: Dil) -> str:
        birincil = self.tr if dil == "tr" else self.en
        return (birincil or self.en or self.tr).strip()

    def __bool__(self) -> bool:
        return bool(self.en.strip() or self.tr.strip())


def _metne_cevir(deger: object) -> object:
    if deger is None:
        return Metin()
    if isinstance(deger, (str, int, float)):
        return Metin(en=str(deger), tr=str(deger))
    return deger


class _IkiDilli(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _metinler(cls, deger: object, bilgi) -> object:  # type: ignore[override]
        alan = cls.model_fields.get(bilgi.field_name)
        if alan is not None and alan.annotation is Metin:
            return _metne_cevir(deger)
        return deger


class Kisi(_IkiDilli):
    ad: str
    unvan: Metin = Field(default_factory=Metin)
    eposta: str = ""
    telefon: str = ""
    konum: Metin = Field(default_factory=Metin)
    linkedin: str = ""
    github: str = ""
    web: str = ""
    fotograf: str = ""  # profil dosyasına göre yol
    askerlik: Metin = Field(default_factory=Metin)  # yalnız Türkçe CV'de, doluysa gösterilir
    ehliyet: Metin = Field(default_factory=Metin)
    # Başvuru formları için tercihler. CV'de görünmez.
    maas_beklentisi: str = ""  # yalnız rakam, ör. "65000". Formdaki maaş kutusuna bu yazılır
    maas_notu: Metin = Field(default_factory=Metin)  # sorulursa ne anlama geldiği, ör. aylık net
    ofis_sehirleri: list[str] = Field(default_factory=list)  # bu şehirlerde ofisten çalışabilir

    @field_validator("maas_beklentisi", mode="before")
    @classmethod
    def _maas_rakam(cls, deger: object) -> str:
        return "" if deger is None else "".join(ch for ch in str(deger) if ch.isdigit())


class Madde(_IkiDilli):
    id: str
    en: str = ""
    tr: str = ""

    def al(self, dil: Dil) -> str:
        return ((self.tr if dil == "tr" else self.en) or self.en or self.tr).strip()


class Deneyim(_IkiDilli):
    id: str
    sirket: Metin
    unvan: Metin
    konum: Metin = Field(default_factory=Metin)
    tarih: Metin
    aciklama: Metin = Field(default_factory=Metin)
    maddeler: list[Madde] = Field(default_factory=list)


class Proje(_IkiDilli):
    id: str
    ad: str
    baglanti: str = ""
    rozet: Metin = Field(default_factory=Metin)
    teknoloji: str = ""
    en: str = ""
    tr: str = ""

    def al(self, dil: Dil) -> str:
        return ((self.tr if dil == "tr" else self.en) or self.en or self.tr).strip()


class Egitim(_IkiDilli):
    id: str
    derece: Metin
    okul: Metin
    konum: Metin = Field(default_factory=Metin)
    tarih: str = ""
    aciklama: Metin = Field(default_factory=Metin)


class Sertifika(_IkiDilli):
    id: str
    ad: Metin
    kurum: str = ""
    tarih: Metin = Field(default_factory=Metin)


class BeceriGrubu(_IkiDilli):
    id: str
    baslik: Metin
    ogeler: Metin


class Gonullu(_IkiDilli):
    id: str
    en: str = ""
    tr: str = ""

    def al(self, dil: Dil) -> str:
        return ((self.tr if dil == "tr" else self.en) or self.en or self.tr).strip()


class Profil(_IkiDilli):
    kisi: Kisi
    hedef_roller: list[str] = Field(default_factory=list)
    # Claude'a CV hazırlarken uyması için adayın kendi tercihleri (Türkçe cümleler). Olgu değildir.
    cv_tercihleri: list[str] = Field(default_factory=list)
    ozet: Metin = Field(default_factory=Metin)
    deneyim: list[Deneyim] = Field(default_factory=list)
    projeler: list[Proje] = Field(default_factory=list)
    egitim: list[Egitim] = Field(default_factory=list)
    sertifikalar: list[Sertifika] = Field(default_factory=list)
    beceriler: list[BeceriGrubu] = Field(default_factory=list)
    diller: Metin = Field(default_factory=Metin)
    gonulluluk: list[Gonullu] = Field(default_factory=list)

    @model_validator(mode="after")
    def _idler_tekil(self) -> "Profil":
        goruldu: set[str] = set()
        for kimlik in self.tum_idler():
            if kimlik in goruldu:
                raise ValueError(f"Profilde aynı id iki kez geçiyor: {kimlik}")
            goruldu.add(kimlik)
        return self

    # ------------------------------------------------------------------ yardımcılar

    def tum_idler(self) -> list[str]:
        idler: list[str] = []
        for d in self.deneyim:
            idler.append(d.id)
            idler.extend(m.id for m in d.maddeler)
        for grup in (self.projeler, self.egitim, self.sertifikalar, self.beceriler, self.gonulluluk):
            idler.extend(o.id for o in grup)
        return idler

    def madde_sahibi(self) -> dict[str, str]:
        """madde id -> deneyim id"""
        return {m.id: d.id for d in self.deneyim for m in d.maddeler}

    def kaynak_metni(self) -> str:
        """Uydurma denetimi için profildeki bütün metin (iki dil)."""
        # Tercihler olgu değil, uydurma denetiminde kaynak sayılmaz.
        return yaml.safe_dump(self.model_dump(exclude={"cv_tercihleri"}), allow_unicode=True, sort_keys=False)

    def claude_icin(self, dil: Dil) -> str:
        """Claude'a verilen, id'li ve tek dilli profil özeti."""
        k = self.kisi
        satirlar = [
            f"AD: {k.ad}",
            f"ŞU ANKİ BAŞLIK: {k.unvan.al(dil)}",
            f"KONUM: {k.konum.al(dil)}",
            f"MAAŞ BEKLENTİSİ: {k.maas_beklentisi + ' (' + k.maas_notu.al(dil) + ')' if k.maas_beklentisi else 'belirtilmemiş'}",
            f"OFİSTEN ÇALIŞABİLECEĞİ ŞEHİRLER: {', '.join(k.ofis_sehirleri) or 'belirtilmemiş'}",
            f"HEDEF ROLLER: {', '.join(self.hedef_roller) or 'belirtilmemiş'}",
            "CV TERCİHLERİ: " + (" ".join(self.cv_tercihleri) or "yok"),
            f"ÖZET: {self.ozet.al(dil)}",
            "",
            "DENEYİM (profildeki sırayla, en yeni üstte):",
        ]
        for d in self.deneyim:
            satirlar.append(f"[{d.id}] {d.sirket.al(dil)} | {d.unvan.al(dil)} | {d.tarih.al(dil)}")
            if d.aciklama:
                satirlar.append(f"    ({d.aciklama.al(dil)})")
            for m in d.maddeler:
                satirlar.append(f"    - [{m.id}] {m.al(dil)}")
        satirlar += ["", "PROJELER:"]
        for p in self.projeler:
            satirlar.append(f"[{p.id}] {p.ad} ({p.rozet.al(dil)}) {p.al(dil)} Teknoloji: {p.teknoloji}")
        satirlar += ["", "EĞİTİM:"]
        for e in self.egitim:
            satirlar.append(f"[{e.id}] {e.derece.al(dil)}, {e.okul.al(dil)}, {e.tarih}")
        satirlar += ["", "SERTİFİKALAR:"]
        for s in self.sertifikalar:
            satirlar.append(f"[{s.id}] {s.ad.al(dil)}, {s.kurum}, {s.tarih.al(dil)}")
        satirlar += ["", "BECERİ GRUPLARI:"]
        for b in self.beceriler:
            satirlar.append(f"[{b.id}] {b.baslik.al(dil)}: {b.ogeler.al(dil)}")
        satirlar += ["", f"DİLLER: {self.diller.al(dil)}", "", "GÖNÜLLÜLÜK VE ETKİNLİKLER:"]
        for g in self.gonulluluk:
            satirlar.append(f"[{g.id}] {g.al(dil)}")
        if dil == "tr" and k.askerlik:
            satirlar.append(f"ASKERLİK: {k.askerlik.al('tr')}")
        if k.ehliyet:
            satirlar.append(f"EHLİYET: {k.ehliyet.al(dil)}")
        return "\n".join(satirlar)

    def fotograf_yolu(self, profil_dosyasi: Path) -> Path | None:
        if not self.kisi.fotograf:
            return None
        yol = Path(self.kisi.fotograf)
        if not yol.is_absolute():
            yol = profil_dosyasi.parent / yol
        return yol if yol.is_file() else None


def profil_yukle(yol: Path) -> Profil:
    veri = yaml.safe_load(yol.read_text(encoding="utf-8")) or {}
    return Profil.model_validate(veri)


def profil_metnini_dogrula(metin: str) -> Profil:
    """Arayüzden kaydedilen YAML'ı kaydetmeden önce doğrular."""
    veri = yaml.safe_load(metin) or {}
    if not isinstance(veri, dict):
        raise ValueError("Profil en üstte 'kisi:', 'deneyim:' gibi başlıklardan oluşmalı.")
    profil = Profil.model_validate(veri)
    eksikler = []
    if not profil.kisi.ad.strip():
        eksikler.append("kisi altında ad")
    if not profil.kisi.eposta.strip():
        eksikler.append("kisi altında eposta")
    if not any(d.maddeler for d in profil.deneyim) and not profil.projeler:
        eksikler.append("en az bir deneyim maddesi ya da proje")
    if eksikler:
        raise ValueError("Profilde şunlar eksik: " + ", ".join(eksikler) + ".")
    return profil
