"""Claude'dan istenen yapılandırılmış çıktı (JSON şeması bu sınıflardan üretilir)."""

from __future__ import annotations

import copy
from typing import Any, Literal

from pydantic import BaseModel


class IlanBilgisi(BaseModel):
    sirket: str
    pozisyon: str
    konum: str
    calisma_sekli: Literal["ofiste", "hibrit", "uzaktan", "belirtilmemis"]
    deneyim_beklentisi: str
    maas: str
    maas_turu: Literal["brut", "net", "belirtilmemis"]
    ozel_sartlar: list[str]
    yan_haklar: list[str]
    kisa_ozet: str


class Gereksinim(BaseModel):
    madde: str
    onem: Literal["sart", "onemli", "arti"]
    uyum: Literal["guclu", "kismi", "yok"]
    kanit: str
    kanit_idleri: list[str]


class Eksik(BaseModel):
    eksik: str
    nasil_kapatilir: str


class MaddeSecimi(BaseModel):
    deneyim_id: str
    madde_idleri: list[str]


class CvPlani(BaseModel):
    unvan: str
    ozet: str
    yetkinlikler: list[str]
    maddeler: list[MaddeSecimi]
    proje_idleri: list[str]
    beceri_sirasi: list[str]
    gonulluluk_goster: bool
    dusurme_sirasi: list[str]


class FormCevabi(BaseModel):
    soru: str
    cevap: str


class Degerlendirme(BaseModel):
    ilan: IlanBilgisi
    gereksinimler: list[Gereksinim]
    puan: float
    karar: Literal["basvur", "dusun", "gecme"]
    karar_gerekcesi: str
    guclu_yanlar: list[str]
    eksikler: list[Eksik]
    sorulacaklar: list[str]
    dikkat_edilecekler: list[str]
    anahtar_kelimeler: list[str]
    cv_plani: CvPlani
    on_yazi: str
    kisa_aciklama: str
    form_cevaplari: list[FormCevabi]


KARAR_YAZILARI = {
    "basvur": "Başvur",
    "dusun": "Düşün, belki",
    "gecme": "Geç, uygun değil",
}

UYUM_YAZILARI = {"guclu": "Güçlü", "kismi": "Kısmen", "yok": "Yok"}
ONEM_YAZILARI = {"sart": "Şart", "onemli": "Önemli", "arti": "Artı"}

_DESTEKLENMEYEN = {"title", "default", "description", "examples", "minimum", "maximum", "minLength",
                   "maxLength", "minItems", "maxItems", "pattern", "format"}


def kati_sema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic şemasını yapılandırılmış çıktının istediği biçime getirir.

    $ref'ler açılır, her nesne `additionalProperties: false` olur ve bütün alanlar zorunlu olur.
    """
    ham = model.model_json_schema()
    tanimlar = ham.pop("$defs", {})

    def ac(dugum: Any) -> Any:
        if isinstance(dugum, dict):
            if "$ref" in dugum:
                ad = dugum["$ref"].split("/")[-1]
                return ac(copy.deepcopy(tanimlar[ad]))
            yeni = {k: ac(v) for k, v in dugum.items() if k not in _DESTEKLENMEYEN}
            if yeni.get("type") == "object" and "properties" in yeni:
                yeni["additionalProperties"] = False
                yeni["required"] = list(yeni["properties"].keys())
            return yeni
        if isinstance(dugum, list):
            return [ac(x) for x in dugum]
        return dugum

    return ac(ham)
