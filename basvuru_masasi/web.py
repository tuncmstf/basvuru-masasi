"""Yerel web arayüzü (yalnız bu bilgisayardan açılır: 127.0.0.1)."""

from __future__ import annotations

import re
import shutil
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from pydantic import ValidationError

from . import __version__
from .akis import arka_planda_hazirla, cv_bas
from .ats import denetle_onbellekli
from .eklenti_api import BASLIK, ONEK, anahtar_al, anahtar_dogru_mu, anahtar_yenile, eklenti_yollarini_ekle
from .ayarlar import Ayarlar, yukle
from .cikti import on_yazi_pdf
from .korumalar import ilan_dilini_tahmin_et, isaret_temizle
from .llm import baglanti_durumu
from .posta import POSTA_TURLERI, PostaHatasi, gmail_tara, posta_ayarlari, posta_bagli_mi
from .modeller import KARAR_YAZILARI, ONEM_YAZILARI, UYUM_YAZILARI, CvPlani, MaddeSecimi
from .profil import profil_metnini_dogrula, profil_yukle
from .veritabani import DURUMLAR, SONRAKI_DURUMLAR, Depo

PAKET = Path(__file__).parent
KAYNAKLAR = ["LinkedIn", "Kariyer.net", "Yenibiris", "Secretcv", "Eleman.net", "Indeed", "Şirketin sitesi",
             "Tavsiye", "Diğer"]

# Liste sayfasındaki süzgeçler: (kod, yazı, kapsadığı durumlar)
SUZGECLER: list[tuple[str, str, tuple[str, ...]]] = [
    ("hepsi", "Hepsi", tuple(DURUMLAR)),
    ("hazir", "Hazır, başvurulmadı", ("hazir",)),
    ("bekliyor", "Cevap bekleniyor", ("basvuruldu",)),
    ("suruyor", "Süreç devam ediyor", ("donus", "mulakat", "teklif")),
    ("kapandi", "Kapananlar", ("olumsuz", "vazgecildi")),
    ("sorunlu", "Hazırlanıyor ya da hata", ("hazirlaniyor", "hata")),
]


def _tarih_yazi(deger: str | None, saat: bool = False) -> str:
    if not deger:
        return ""
    try:
        an = datetime.fromisoformat(deger)
    except ValueError:
        return deger
    aylar = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
    metin = f"{an.day} {aylar[an.month - 1]} {an.year}"
    return f"{metin}, {an:%H:%M}" if saat else metin


def _puan_yazi(puan: float | None) -> str:
    return "" if puan is None else f"{puan:.1f}".replace(".", ",")


def _gun_farki(deger: str | None) -> int | None:
    if not deger:
        return None
    try:
        return (date.today() - date.fromisoformat(deger[:10])).days
    except ValueError:
        return None


def uygulama_olustur(ayarlar: Ayarlar | None = None) -> FastAPI:
    ayarlar = ayarlar or yukle()
    depo = Depo(ayarlar.db_yolu)

    # Program hazırlık sırasında kapandıysa yarım kalan işler "hata" olur, kullanıcı yeniden başlatır.
    for k in depo.basvurular():
        if k["durum"] == "hazirlaniyor":
            depo.guncelle(k["id"], durum="hata", is_adimi="",
                          hata="Program kapandığı için hazırlık yarıda kaldı. Yeniden hazırla düğmesine bas.")

    app = FastAPI(title="Başvuru Masası", docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/statik", StaticFiles(directory=PAKET / "statik"), name="statik")
    sablon = Jinja2Templates(directory=PAKET / "sablonlar")
    sablon.env.filters["tarih"] = _tarih_yazi
    sablon.env.filters["tarih_saat"] = lambda d: _tarih_yazi(d, saat=True)
    sablon.env.filters["puan"] = _puan_yazi
    sablon.env.globals.update(
        DURUMLAR=DURUMLAR, SONRAKI_DURUMLAR=SONRAKI_DURUMLAR, KARAR_YAZILARI=KARAR_YAZILARI,
        ONEM_YAZILARI=ONEM_YAZILARI, UYUM_YAZILARI=UYUM_YAZILARI, POSTA_TURLERI=POSTA_TURLERI, surum=__version__,
    )

    @app.middleware("http")
    async def baska_siteden_istegi_engelle(request: Request, call_next):  # type: ignore[no-untyped-def]
        """Açık bir web sitesi tarayıcı üzerinden bu programa form gönderemesin.

        Eklenti yolları başka bir kökenden (chrome-extension://) gelir, onlar anahtarla korunur.
        """
        if request.url.path.startswith(ONEK):
            if not anahtar_dogru_mu(ayarlar, request.headers.get(BASLIK)):
                return JSONResponse({"tamam": False, "mesaj": "Eklenti anahtarı yanlış ya da eksik."}, status_code=401)
            return await call_next(request)
        if request.method == "POST":
            kaynak = request.headers.get("origin") or request.headers.get("referer") or ""
            if kaynak and urlparse(kaynak).hostname not in ("127.0.0.1", "localhost", "testserver"):
                return Response("Bu istek başka bir siteden geldiği için reddedildi.", status_code=403)
        return await call_next(request)

    def sayfa(request: Request, ad: str, **veri: Any) -> HTMLResponse:
        veri.setdefault("ornek_profil", ayarlar.ornek_profil_mi)
        veri.setdefault("cv_dili_ayari", ayarlar.cv_dili)
        return sablon.TemplateResponse(request, ad, veri)

    def kayit_al(bid: int) -> dict[str, Any]:
        kayit = depo.basvuru(bid)
        if not kayit:
            raise HTTPException(404, "Bu başvuru bulunamadı. Silinmiş olabilir.")
        return kayit

    def git(yol: str, mesaj: str = "") -> RedirectResponse:
        if mesaj:
            yol, _, parca = yol.partition("#")
            yol += ("&" if "?" in yol else "?") + "mesaj=" + quote(mesaj)
            if parca:
                yol += "#" + parca
        return RedirectResponse(yol, status_code=303)

    # ------------------------------------------------------------------ liste

    @app.get("/", response_class=HTMLResponse)
    def liste(request: Request, suzgec: str = "hepsi", ara: str = "") -> HTMLResponse:
        hepsi = depo.basvurular()
        for k in hepsi:
            k["gun"] = _gun_farki(k["basvuru_tarihi"])
            k["takip_gerek"] = k["durum"] == "basvuruldu" and (k["gun"] or 0) >= ayarlar.takip_gun
        sayilar = {kod: sum(1 for k in hepsi if k["durum"] in kapsam) for kod, _, kapsam in SUZGECLER}
        kapsam = next((s[2] for s in SUZGECLER if s[0] == suzgec), SUZGECLER[0][2])
        gorunen = [k for k in hepsi if k["durum"] in kapsam]
        if ara.strip():
            aranan = ara.strip().casefold()
            gorunen = [k for k in gorunen if aranan in f"{k['sirket']} {k['pozisyon']} {k['kaynak']}".casefold()]
        return sayfa(request, "liste.html", basvurular=gorunen, toplam=len(hepsi), sayilar=sayilar,
                     suzgecler=SUZGECLER, suzgec=suzgec, ara=ara, takip_gun=ayarlar.takip_gun,
                     takip_sayisi=sum(1 for k in hepsi if k["takip_gerek"]),
                     baglanti=baglanti_durumu(ayarlar), son_postalar=depo.son_postalar(),
                     posta_bagli=posta_bagli_mi(), posta_son=depo.kv_oku("posta_son_kontrol"),
                     posta_yontem=depo.kv_oku("posta_yontem"))

    # ------------------------------------------------------------------ yeni ilan

    @app.get("/yeni", response_class=HTMLResponse)
    def yeni_form(request: Request) -> HTMLResponse:
        return sayfa(request, "yeni.html", kaynaklar=KAYNAKLAR, baglanti=baglanti_durumu(ayarlar), hata="", f={})

    @app.post("/yeni")
    def yeni_kaydet(request: Request, ilan_metni: str = Form(""), ilan_url: str = Form(""), sirket: str = Form(""),
                    pozisyon: str = Form(""), kaynak: str = Form(""), cv_dili: str = Form(""),
                    fotograf: str = Form("otomatik")) -> Response:
        cv_dili = cv_dili or ayarlar.cv_dili
        f = dict(ilan_metni=ilan_metni, ilan_url=ilan_url, sirket=sirket, pozisyon=pozisyon, kaynak=kaynak,
                 cv_dili=cv_dili, fotograf=fotograf)
        if len(ilan_metni.strip()) < 200:
            return sayfa(request, "yeni.html", kaynaklar=KAYNAKLAR, baglanti=baglanti_durumu(ayarlar), f=f,
                         hata="İlan metni çok kısa. İlan sayfasındaki yazının tamamını kopyalayıp yapıştır.")
        dil = ilan_dilini_tahmin_et(ilan_metni) if cv_dili == "otomatik" else ("tr" if cv_dili == "tr" else "en")
        fotografli = dil == "tr" if fotograf == "otomatik" else fotograf == "evet"
        bid = depo.basvuru_ekle(ilan_metni.strip(), sirket=sirket.strip(), pozisyon=pozisyon.strip(),
                                kaynak=kaynak.strip(), ilan_url=ilan_url.strip(), cv_dili=dil, fotografli=fotografli)
        arka_planda_hazirla(depo, ayarlar, bid)
        return git(f"/basvuru/{bid}")

    # ------------------------------------------------------------------ detay

    @app.get("/basvuru/{bid}", response_class=HTMLResponse)
    def detay(request: Request, bid: int, mesaj: str = "", cv: int = 0) -> HTMLResponse:
        kayit = kayit_al(bid)
        cvler = depo.cv_listesi(bid)
        gonderilen_cv = depo.cv(kayit["gonderilen_cv_id"]) if kayit["gonderilen_cv_id"] else None
        gosterilen = next((c for c in cvler if c["id"] == cv), None) or gonderilen_cv or (cvler[0] if cvler else None)
        profil = None
        profil_hatasi = ""
        try:
            profil = profil_yukle(ayarlar.profil_yolu)
        except (ValidationError, OSError, ValueError) as e:
            profil_hatasi = str(e)[:300]
        plan = (cvler[0]["plan"] if cvler else (kayit["analiz"] or {}).get("cv_plani")) or {}
        secili = {i for s in plan.get("maddeler", []) for i in s["madde_idleri"]}
        gun = _gun_farki(kayit["basvuru_tarihi"])
        ats = None
        if gosterilen and profil:
            try:
                ats = denetle_onbellekli(Path(gosterilen["pdf_yolu"]), ayarlar.profil_yolu, gosterilen["dil"],
                                         (kayit["analiz"] or {}).get("anahtar_kelimeler", []),
                                         bool(gosterilen["fotografli"]))
            except (OSError, ValueError):
                ats = None
        return sayfa(request, "detay.html", ats=ats, k=kayit, a=kayit["analiz"] or {}, cvler=cvler,
                     postalar=depo.postalar(bid), posta_bagli=posta_bagli_mi() or bool(depo.kv_oku("posta_son_kontrol")),
                     gonderilen_cv=gonderilen_cv, gosterilen=gosterilen, olaylar=list(reversed(depo.olaylar(bid))), plan=plan,
                     secili=secili, profil=profil, profil_hatasi=profil_hatasi,
                     dil=kayit["cv_dili"], bugun=date.today().isoformat(), mesaj=mesaj, gun=gun,
                     takip_gerek=kayit["durum"] == "basvuruldu" and (gun or 0) >= ayarlar.takip_gun)

    @app.get("/api/basvuru/{bid}/durum")
    def durum_api(bid: int) -> JSONResponse:
        k = kayit_al(bid)
        return JSONResponse({"durum": k["durum"], "is_adimi": k["is_adimi"], "hata": k["hata"]})

    @app.post("/basvuru/{bid}/yazilar")
    def yazilari_kaydet(bid: int, on_yazi: str = Form(""), kisa_aciklama: str = Form("")) -> Response:
        kayit_al(bid)
        depo.guncelle(bid, on_yazi=isaret_temizle(on_yazi.replace("\r\n", "\n")),
                      kisa_aciklama=isaret_temizle(kisa_aciklama.replace("\r\n", "\n")))
        return git(f"/basvuru/{bid}#yazilar", "Yazılar kaydedildi")

    @app.post("/basvuru/{bid}/cv-bas")
    async def cv_yeni_surum(bid: int, request: Request) -> Response:
        kayit = kayit_al(bid)
        if not kayit["analiz"]:
            return git(f"/basvuru/{bid}", "Önce ilanın hazırlanması gerekiyor")
        form = await request.form()
        cvler = depo.cv_listesi(bid)
        eski = CvPlani.model_validate(cvler[0]["plan"] if cvler else kayit["analiz"]["cv_plani"])
        isaretli = set(form.getlist("madde"))
        profil = profil_yukle(ayarlar.profil_yolu)
        maddeler = []
        for d in profil.deneyim:
            onceki = next((s.madde_idleri for s in eski.maddeler if s.deneyim_id == d.id), [])
            sirali = [i for i in onceki if i in isaretli] + \
                     [m.id for m in d.maddeler if m.id in isaretli and m.id not in onceki]
            maddeler.append({"deneyim_id": d.id, "madde_idleri": sirali})
        yeni = eski.model_copy(update={
            "unvan": isaret_temizle(str(form.get("unvan", eski.unvan))).strip() or eski.unvan,
            "ozet": isaret_temizle(str(form.get("ozet", eski.ozet)).replace("\r\n", "\n")).strip(),
            "maddeler": [MaddeSecimi.model_validate(m) for m in maddeler],
            "gonulluluk_goster": form.get("gonulluluk") == "evet",
        })
        fotografli = form.get("fotograf") == "evet"
        try:
            # PDF basımı tarayıcı açar, bekleme döngüsünü kilitlemesin diye ayrı iş parçacığında çalışır
            cv_id = await run_in_threadpool(cv_bas, depo, ayarlar, bid, yeni, kayit["cv_dili"], fotografli)
        except RuntimeError as e:
            return git(f"/basvuru/{bid}#cv", f"CV basılamadı: {e}")
        cv = depo.cv(cv_id)
        depo.olay_ekle(bid, "cv", f"CV sürüm {cv['surum']} basıldı (elle düzenlendi).")
        return git(f"/basvuru/{bid}#cv", f"CV sürüm {cv['surum']} hazır")

    @app.post("/basvuru/{bid}/yeniden-hazirla")
    def yeniden_hazirla(bid: int, cv_dili: str = Form("")) -> Response:
        kayit = kayit_al(bid)
        if kayit["durum"] == "hazirlaniyor":
            return git(f"/basvuru/{bid}")
        if kayit["basvuru_tarihi"]:
            return git(f"/basvuru/{bid}", "Başvurulmuş bir ilan yeniden hazırlanamaz, gönderilen hali korunuyor")
        if cv_dili in ("tr", "en") and cv_dili != kayit["cv_dili"]:
            depo.guncelle(bid, cv_dili=cv_dili, fotografli=int(cv_dili == "tr"))
        depo.olay_ekle(bid, "yeniden", "Yeniden hazırlama başlatıldı")
        depo.guncelle(bid, durum="hazirlaniyor", hata="", is_adimi="Sıraya alındı")
        arka_planda_hazirla(depo, ayarlar, bid)
        return git(f"/basvuru/{bid}")

    @app.post("/basvuru/{bid}/basvurdum")
    def basvurdum(bid: int, cv_id: int = Form(...), tarih: str = Form("")) -> Response:
        kayit = kayit_al(bid)
        if kayit["basvuru_tarihi"]:
            return git(f"/basvuru/{bid}", "Bu ilan zaten başvuruldu olarak kayıtlı")
        try:
            gun = date.fromisoformat(tarih) if tarih else date.today()
            depo.basvuruldu_isaretle(bid, cv_id, gun)
        except ValueError as e:
            return git(f"/basvuru/{bid}", str(e))
        return git(f"/basvuru/{bid}", "Kaydedildi. Gönderilen CV ve yazılar artık kilitli")

    @app.post("/basvuru/{bid}/durum")
    def durum_degistir(bid: int, durum: str = Form(...), not_: str = Form("", alias="not")) -> Response:
        kayit_al(bid)
        if durum not in DURUMLAR or durum in ("hazirlaniyor", "hata"):
            raise HTTPException(400, "Geçersiz durum")
        depo.durum_degistir(bid, durum, isaret_temizle(not_.strip()))
        return git(f"/basvuru/{bid}", "Durum güncellendi")

    @app.post("/basvuru/{bid}/not")
    def not_ekle(bid: int, not_: str = Form("", alias="not")) -> Response:
        kayit_al(bid)
        if not_.strip():
            depo.olay_ekle(bid, "not", isaret_temizle(not_.strip()))
        return git(f"/basvuru/{bid}#gecmis", "Not eklendi")

    @app.post("/basvuru/{bid}/bilgiler")
    def bilgileri_kaydet(bid: int, sirket: str = Form(""), pozisyon: str = Form(""), kaynak: str = Form(""),
                         ilan_url: str = Form("")) -> Response:
        kayit_al(bid)
        depo.guncelle(bid, sirket=sirket.strip(), pozisyon=pozisyon.strip(), kaynak=kaynak.strip(),
                      ilan_url=ilan_url.strip())
        return git(f"/basvuru/{bid}", "Bilgiler kaydedildi")

    @app.post("/basvuru/{bid}/sil")
    def sil(bid: int) -> Response:
        kayit_al(bid)
        depo.sil(bid)
        klasor = ayarlar.dosya_dizini / str(bid)
        if klasor.is_dir():
            shutil.rmtree(klasor, ignore_errors=True)
        return git("/", "Başvuru silindi")

    # ------------------------------------------------------------------ dosyalar

    def _guvenli_yol(yol: str) -> Path:
        p = Path(yol).resolve()
        if ayarlar.dosya_dizini.resolve() not in p.parents or not p.is_file():
            raise HTTPException(404, "Dosya bulunamadı")
        return p

    def _indirme_adi(kayit: dict[str, Any], tur: str) -> str:
        profil = profil_yukle(ayarlar.profil_yolu)
        harita = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
        ad = re.sub(r"[^A-Za-z0-9]+", "_", profil.kisi.ad.translate(harita)).strip("_")
        sirket = re.sub(r"[^A-Za-z0-9]+", "_", (kayit["sirket"] or "").translate(harita)).strip("_")[:30]
        return f"{ad}_{tur}{'_' + sirket if sirket else ''}.pdf"

    @app.get("/cv/{cv_id}.pdf")
    def cv_pdf(cv_id: int, indir: int = 0) -> FileResponse:
        cv = depo.cv(cv_id)
        if not cv:
            raise HTTPException(404, "CV bulunamadı")
        kayit = kayit_al(cv["basvuru_id"])
        ad = _indirme_adi(kayit, "CV")
        return FileResponse(_guvenli_yol(cv["pdf_yolu"]), media_type="application/pdf", filename=ad,
                            content_disposition_type="attachment" if indir else "inline")

    @app.get("/basvuru/{bid}/on-yazi.pdf")
    def on_yazi_indir(bid: int, gonderilen: int = 0) -> FileResponse:
        kayit = kayit_al(bid)
        metin = kayit["gonderilen_on_yazi"] if gonderilen and kayit["gonderilen_on_yazi"] else kayit["on_yazi"]
        if not metin.strip():
            raise HTTPException(404, "Ön yazı boş")
        profil = profil_yukle(ayarlar.profil_yolu)
        yol = ayarlar.dosya_dizini / str(bid) / ("on-yazi-gonderilen.pdf" if gonderilen else "on-yazi.pdf")
        try:
            on_yazi_pdf(profil, metin, kayit["cv_dili"], kayit["sirket"], yol)
        except RuntimeError as e:
            raise HTTPException(500, str(e)) from e
        return FileResponse(yol, media_type="application/pdf", filename=_indirme_adi(kayit, "On_Yazi"))

    # ------------------------------------------------------------------ mail kontrolü

    @app.get("/posta", response_class=HTMLResponse)
    def posta_sayfasi(request: Request, mesaj: str = "") -> HTMLResponse:
        adres, _, _ = posta_ayarlari()
        return sayfa(request, "posta.html", posta_bagli=posta_bagli_mi(), adres=adres, mesaj=mesaj,
                     posta_son=depo.kv_oku("posta_son_kontrol"), posta_yontem=depo.kv_oku("posta_yontem"),
                     env_yolu=str((PAKET.parent / ".env").resolve()))

    @app.post("/posta/kontrol")
    async def posta_kontrol(geri: str = Form("/posta")) -> Response:
        hedef = geri if geri.startswith("/") and not geri.startswith("//") else "/posta"
        try:
            sonuc = await run_in_threadpool(gmail_tara, depo)
        except PostaHatasi as e:
            return git(hedef, str(e))
        return git(hedef, sonuc.mesaj())

    @app.post("/posta/{pid}/gizle")
    def posta_gizle(pid: int) -> Response:
        bid = depo.posta_gizle(pid)
        if bid is None:
            raise HTTPException(404, "Mail bulunamadı")
        depo.olay_ekle(bid, "not", "Bir mail ilgisiz diye gizlendi.")
        return git(f"/basvuru/{bid}#mailler", "Mail gizlendi")

    # ------------------------------------------------------------------ Chrome eklentisi

    eklenti_yollarini_ekle(app, depo, ayarlar)

    @app.get("/eklenti", response_class=HTMLResponse)
    def eklenti_sayfasi(request: Request, mesaj: str = "") -> HTMLResponse:
        return sayfa(request, "eklenti.html", anahtar=anahtar_al(ayarlar), mesaj=mesaj,
                     klasor=str((PAKET.parent / "chrome-eklentisi").resolve()))

    @app.post("/eklenti/yenile")
    def eklenti_anahtari_yenile() -> Response:
        anahtar_yenile(ayarlar)
        return git("/eklenti", "Yeni anahtar oluşturuldu. Eklentiye yeniden yapıştır")

    # ------------------------------------------------------------------ profil

    @app.get("/profil", response_class=HTMLResponse)
    def profil_sayfasi(request: Request, mesaj: str = "") -> HTMLResponse:
        metin = ayarlar.profil_yolu.read_text(encoding="utf-8")
        foto = None
        try:
            foto = profil_yukle(ayarlar.profil_yolu).fotograf_yolu(ayarlar.profil_yolu)
        except (ValidationError, ValueError, OSError):
            pass
        return sayfa(request, "profil.html", metin=metin, hata="", mesaj=mesaj, foto_var=bool(foto))

    @app.post("/profil")
    def profil_kaydet(request: Request, metin: str = Form("")) -> Response:
        metin = metin.replace("\r\n", "\n")
        try:
            profil = profil_metnini_dogrula(metin)
        except (ValidationError, ValueError) as e:
            ilk = str(e).splitlines()
            return sayfa(request, "profil.html", metin=metin, mesaj="", foto_var=False,
                         hata="Profil kaydedilmedi, şu hatayı düzelt: " + " ".join(ilk[:6])[:600])
        except Exception as e:  # noqa: BLE001 - YAML yazım hatası
            return sayfa(request, "profil.html", metin=metin, mesaj="", foto_var=False,
                         hata=f"Profil kaydedilmedi. YAML yazımında hata var: {str(e)[:400]}")
        hedef = ayarlar.veri_dizini / "profil.yaml"
        if hedef.exists():
            yedek = ayarlar.veri_dizini / "yedek"
            yedek.mkdir(exist_ok=True)
            shutil.copy(hedef, yedek / f"profil-{datetime.now():%Y%m%d-%H%M%S}.yaml")
        hedef.write_text(metin, encoding="utf-8")
        madde = sum(len(d.maddeler) for d in profil.deneyim)
        return git("/profil", f"Profil kaydedildi ({len(profil.deneyim)} deneyim, {madde} madde)")

    @app.post("/profil/foto")
    async def foto_yukle(dosya: UploadFile) -> Response:
        uzanti = Path(dosya.filename or "").suffix.lower()
        if uzanti not in (".jpg", ".jpeg", ".png"):
            return git("/profil", "Fotoğraf JPG ya da PNG olmalı")
        icerik = await dosya.read()
        if len(icerik) > 5 * 1024 * 1024:
            return git("/profil", "Fotoğraf 5 MB'tan küçük olmalı")
        ad = "foto.png" if uzanti == ".png" else "foto.jpg"
        (ayarlar.veri_dizini / ad).write_bytes(icerik)
        return git("/profil", f"Fotoğraf kaydedildi. Profilde fotograf: {ad} yazdığından emin ol")

    @app.get("/profil/foto")
    def foto_goster() -> FileResponse:
        foto = profil_yukle(ayarlar.profil_yolu).fotograf_yolu(ayarlar.profil_yolu)
        if not foto:
            raise HTTPException(404, "Fotoğraf yok")
        return FileResponse(foto)

    return app

