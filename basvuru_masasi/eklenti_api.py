"""Chrome eklentisinin konuştuğu küçük API.

Eklenti senin Chrome'unda açık başvuru formunu doldurur, gönder düğmesine sen basarsın. Eklenti bu
programdan yalnız şunları alır: kişi bilgileri, seçili CV'nin PDF'i, ön yazı ve form cevapları.

Her istek `X-Basvuru-Anahtari` başlığı ister. Anahtar `veri/eklenti_anahtari.txt` içinde durur ve
programın "Chrome eklentisi" sayfasında görünür. Böylece bilgisayardaki başka bir web sayfası ya da
program bu bilgileri okuyamaz.
"""

from __future__ import annotations

import base64
import hmac
import re
import secrets
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .ayarlar import Ayarlar
from .cikti import on_yazi_pdf
from .profil import profil_yukle
from .veritabani import Depo

ONEK = "/api/eklenti/"
BASLIK = "x-basvuru-anahtari"
# Eklentide listelenen durumlar: başvurulmamış ya da süreci devam eden
LISTELENEN = ("hazir", "basvuruldu", "donus", "mulakat")


def anahtar_yolu(ayarlar: Ayarlar) -> Path:
    return ayarlar.veri_dizini / "eklenti_anahtari.txt"


def anahtar_al(ayarlar: Ayarlar) -> str:
    yol = anahtar_yolu(ayarlar)
    if not yol.exists():
        yol.write_text(secrets.token_urlsafe(24), encoding="utf-8")
    return yol.read_text(encoding="utf-8").strip()


def anahtar_yenile(ayarlar: Ayarlar) -> str:
    anahtar_yolu(ayarlar).write_text(secrets.token_urlsafe(24), encoding="utf-8")
    return anahtar_al(ayarlar)


def anahtar_dogru_mu(ayarlar: Ayarlar, gelen: str | None) -> bool:
    return bool(gelen) and hmac.compare_digest(gelen.strip(), anahtar_al(ayarlar))


def _tam_url(adres: str) -> str:
    adres = adres.strip()
    return "" if not adres else adres if adres.startswith("http") else f"https://{adres}"


def _ilan_izleri(url: str) -> list[str]:
    """İlan adresinden sayfayı tanımaya yarayan parçalar: ilan numarası gibi uzun parçalar."""
    if not url:
        return []
    yol = urlparse(url).path + "?" + (urlparse(url).query or "")
    return [p for p in re.findall(r"[A-Za-z0-9]{6,}", yol) if any(c.isdigit() for c in p)]


def _gecerli_cv(depo: Depo, kayit: dict[str, Any]) -> dict[str, Any] | None:
    if kayit.get("gonderilen_cv_id"):
        return depo.cv(kayit["gonderilen_cv_id"])
    cvler = depo.cv_listesi(kayit["id"])
    return cvler[0] if cvler else None


def eklenti_yollarini_ekle(app: FastAPI, depo: Depo, ayarlar: Ayarlar) -> None:

    def kayit_al(bid: int) -> dict[str, Any]:
        kayit = depo.basvuru(bid)
        if not kayit:
            raise HTTPException(404, "Bu başvuru bulunamadı.")
        return kayit

    @app.get(ONEK + "durum")
    def durum() -> JSONResponse:
        profil = profil_yukle(ayarlar.profil_yolu)
        return JSONResponse({"tamam": True, "ad": profil.kisi.ad, "ornek_profil": ayarlar.ornek_profil_mi})

    @app.get(ONEK + "basvurular")
    def basvurular() -> JSONResponse:
        sonuc = []
        for k in depo.basvurular():
            if k["durum"] not in LISTELENEN:
                continue
            cv = _gecerli_cv(depo, k)
            sonuc.append({
                "id": k["id"], "sirket": k["sirket"], "pozisyon": k["pozisyon"], "durum": k["durum"],
                "ilan_url": k["ilan_url"], "izler": _ilan_izleri(k["ilan_url"]),
                "basvuru_tarihi": k["basvuru_tarihi"],
                "cv": {"id": cv["id"], "surum": cv["surum"], "dil": cv["dil"], "fotografli": bool(cv["fotografli"])}
                if cv else None,
            })
        return JSONResponse(sonuc)

    @app.get(ONEK + "basvuru/{bid}")
    def doldurma_verisi(bid: int) -> JSONResponse:
        kayit = kayit_al(bid)
        cv = _gecerli_cv(depo, kayit)
        if not cv:
            raise HTTPException(409, "Bu başvurunun henüz CV'si yok.")
        profil = profil_yukle(ayarlar.profil_yolu)
        k = profil.kisi
        dil = kayit["cv_dili"]
        parcalar = k.ad.split()
        konum = k.konum.al(dil)
        sehir, _, ulke = konum.partition(",")
        plan = cv.get("plan") or {}
        ilk_is = profil.deneyim[0] if profil.deneyim else None
        harita = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
        dosya_ad = re.sub(r"[^A-Za-z0-9]+", "_", k.ad.translate(harita)).strip("_")
        sirket_ad = re.sub(r"[^A-Za-z0-9]+", "_", (kayit["sirket"] or "").translate(harita)).strip("_")[:30]
        gonderildi = bool(kayit["basvuru_tarihi"])
        return JSONResponse({
            "id": bid,
            "sirket": kayit["sirket"], "pozisyon": kayit["pozisyon"], "dil": dil, "kaynak": kayit["kaynak"] or "",
            "kisi": {
                "ad_soyad": k.ad, "ad": " ".join(parcalar[:-1]) or k.ad, "soyad": parcalar[-1] if len(parcalar) > 1 else "",
                "eposta": k.eposta, "telefon": k.telefon, "telefon_ulkesiz": re.sub(r"^\+\d{1,3}[\s-]*", "", k.telefon.strip()),
                "konum": konum, "sehir": sehir.strip(),
                "ulke": (ulke.strip() or "Türkiye"), "linkedin": _tam_url(k.linkedin), "github": _tam_url(k.github),
                "web": _tam_url(k.web), "unvan": plan.get("unvan") or k.unvan.al(dil),
                "su_anki_sirket": ilk_is.sirket.al(dil) if ilk_is else "",
                "su_anki_unvan": ilk_is.unvan.al(dil) if ilk_is else "",
                "maas_beklentisi": k.maas_beklentisi, "maas_notu": k.maas_notu.al("tr"),
            },
            "on_yazi": (kayit["gonderilen_on_yazi"] if gonderildi else kayit["on_yazi"]) or "",
            "kisa_aciklama": (kayit["gonderilen_kisa_aciklama"] if gonderildi else kayit["kisa_aciklama"]) or "",
            "form_cevaplari": kayit["form"] or [],
            "cv": {
                "id": cv["id"], "surum": cv["surum"], "dosya_adi": f"{dosya_ad}_CV{'_' + sirket_ad if sirket_ad else ''}.pdf",
                "base64": base64.b64encode(Path(cv["pdf_yolu"]).read_bytes()).decode(),
            },
            "on_yazi_dosya_adi": f"{dosya_ad}_Cover_Letter{'_' + sirket_ad if sirket_ad else ''}.pdf",
            "basvuruldu": gonderildi,
        })

    @app.get(ONEK + "basvuru/{bid}/on-yazi")
    async def on_yazi_dosyasi(bid: int) -> JSONResponse:
        kayit = kayit_al(bid)
        metin = (kayit["gonderilen_on_yazi"] if kayit["basvuru_tarihi"] else kayit["on_yazi"]) or ""
        if not metin.strip():
            raise HTTPException(409, "Ön yazı boş.")
        profil = profil_yukle(ayarlar.profil_yolu)
        yol = ayarlar.dosya_dizini / str(bid) / "on-yazi-eklenti.pdf"
        await run_in_threadpool(on_yazi_pdf, profil, metin, kayit["cv_dili"], kayit["sirket"], yol)
        return JSONResponse({"base64": base64.b64encode(yol.read_bytes()).decode()})

    @app.post(ONEK + "basvuru/{bid}/basvurdum")
    async def basvurdum(bid: int, request: Request) -> JSONResponse:
        kayit = kayit_al(bid)
        if kayit["basvuru_tarihi"]:
            return JSONResponse({"tamam": False, "mesaj": "Bu ilan zaten başvuruldu olarak kayıtlı."})
        veri = await request.json()
        cv = depo.cv(int(veri.get("cv_id") or 0)) or _gecerli_cv(depo, kayit)
        if not cv:
            return JSONResponse({"tamam": False, "mesaj": "Kaydedilecek CV bulunamadı."})
        depo.basvuruldu_isaretle(bid, cv["id"], date.today())
        depo.olay_ekle(bid, "not", "Başvuru Chrome eklentisinden kaydedildi.")
        return JSONResponse({"tamam": True, "mesaj": f"Kaydedildi. Gönderilen CV: sürüm {cv['surum']}."})
