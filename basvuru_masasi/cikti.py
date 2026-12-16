"""CV çıktısı: plan + profil -> HTML -> tek sayfa A4 PDF.

PDF, bilgisayardaki Microsoft Edge (yoksa Chrome) ile Playwright üzerinden basılır, ayrıca tarayıcı
indirmek gerekmez. Sayfa taşarsa Claude'un verdiği düşürme sırasıyla madde çıkarılır ve yeniden basılır.
"""

from __future__ import annotations

import base64
import mimetypes
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from pypdf import PdfReader

from .korumalar import isaret_temizle
from .modeller import CvPlani
from .profil import Dil, Profil

SABLON_DIZINI = Path(__file__).parent / "sablonlar"

BASLIKLAR: dict[str, dict[str, str]] = {
    "tr": {
        "ozet": "Özet", "yetkinlik": "Öne çıkan yetkinlikler", "deneyim": "İş Deneyimi", "projeler": "Projeler",
        "egitim": "Eğitim", "sertifikalar": "Sertifikalar", "beceriler": "Beceriler", "diller": "Diller",
        "gonulluluk": "Gönüllülük ve Etkinlikler", "askerlik": "Askerlik durumu", "ehliyet": "Ehliyet",
        "kisisel": "Kişisel Bilgiler",
    },
    "en": {
        "ozet": "Professional Summary", "yetkinlik": "Core competencies", "deneyim": "Work Experience",
        "projeler": "Projects", "egitim": "Education", "sertifikalar": "Certifications", "beceriler": "Skills",
        "diller": "Languages", "gonulluluk": "Volunteering and Activities", "askerlik": "Military service",
        "ehliyet": "Driving licence", "kisisel": "Personal Details",
    },
}

_ortam = Environment(loader=FileSystemLoader(SABLON_DIZINI), autoescape=select_autoescape(["html"]))


@dataclass
class CvSecenekleri:
    yetkinlik_goster: bool = True
    gonulluluk_goster: bool = True
    cikarilan_maddeler: list[str] = field(default_factory=list)
    cikarilan_beceriler: list[str] = field(default_factory=list)  # yer açmak için çıkarılan beceri grupları


def _foto_data_url(yol: Path | None) -> str:
    if not yol:
        return ""
    tur = mimetypes.guess_type(yol.name)[0] or "image/jpeg"
    return f"data:{tur};base64,{base64.b64encode(yol.read_bytes()).decode()}"


def _baglanti(adres: str) -> dict[str, str]:
    adres = adres.strip()
    if not adres:
        return {}
    gorunen = re.sub(r"^https?://(www\.)?", "", adres).rstrip("/")
    tam = adres if adres.startswith("http") else f"https://{adres}"
    return {"adres": tam, "gorunen": gorunen}


def cv_verisi(profil: Profil, plan: CvPlani, dil: Dil, foto: Path | None, sec: CvSecenekleri) -> dict[str, Any]:
    k = profil.kisi
    secim = {s.deneyim_id: s.madde_idleri for s in plan.maddeler}
    cikan = set(sec.cikarilan_maddeler)
    deneyimler = []
    for d in profil.deneyim:  # profil sırası korunur: en yeni üstte, kronoloji bozulmaz
        maddeler_by_id = {m.id: m for m in d.maddeler}
        maddeler = [maddeler_by_id[i].al(dil) for i in secim.get(d.id, []) if i in maddeler_by_id and i not in cikan]
        deneyimler.append({
            "sirket": d.sirket.al(dil), "unvan": d.unvan.al(dil),
            "konum": d.konum.al(dil) if d.konum.al(dil) != k.konum.al(dil) else "",
            "tarih": d.tarih.al(dil), "aciklama": d.aciklama.al(dil) if d.aciklama else "", "maddeler": maddeler,
        })
    projeler_by_id = {p.id: p for p in profil.projeler}
    projeler = [{
        "ad": p.ad, "baglanti": _baglanti(p.baglanti), "rozet": p.rozet.al(dil), "teknoloji": p.teknoloji,
        "metin": p.al(dil),
    } for p in (projeler_by_id[i] for i in plan.proje_idleri if i in projeler_by_id)]
    beceri_by_id = {b.id: b for b in profil.beceriler}
    # Claude ilana uyan beceri gruplarını seçer. Hiç seçmediyse hepsi gösterilir.
    beceri_sirasi = [i for i in plan.beceri_sirasi if i in beceri_by_id] or [b.id for b in profil.beceriler]
    kisisel = []
    if dil == "tr" and k.askerlik:
        kisisel.append((BASLIKLAR[dil]["askerlik"], k.askerlik.al("tr")))
    if k.ehliyet:
        kisisel.append((BASLIKLAR[dil]["ehliyet"], k.ehliyet.al(dil)))
    iletisim = [x for x in (k.konum.al(dil), k.telefon, k.eposta) if x]
    baglantilar = [b for b in (_baglanti(k.linkedin), _baglanti(k.github), _baglanti(k.web)) if b]
    return {
        "dil": dil,
        "b": BASLIKLAR[dil],
        "ad": k.ad,
        "unvan": isaret_temizle(plan.unvan) or k.unvan.al(dil),
        "foto": _foto_data_url(foto),
        "iletisim": iletisim,
        "eposta": k.eposta,
        "baglantilar": baglantilar,
        "ozet": isaret_temizle(plan.ozet),
        "yetkinlikler": [isaret_temizle(y) for y in plan.yetkinlikler] if sec.yetkinlik_goster else [],
        "deneyimler": deneyimler,
        "projeler": projeler,
        "egitim": [{"derece": e.derece.al(dil), "okul": e.okul.al(dil), "konum": e.konum.al(dil), "tarih": e.tarih,
                    "aciklama": e.aciklama.al(dil) if e.aciklama else ""} for e in profil.egitim],
        "sertifikalar": [{"ad": s.ad.al(dil), "kurum": s.kurum, "tarih": s.tarih.al(dil)} for s in profil.sertifikalar],
        "beceriler": [{"baslik": beceri_by_id[i].baslik.al(dil), "ogeler": beceri_by_id[i].ogeler.al(dil)}
                      for i in beceri_sirasi if i not in sec.cikarilan_beceriler],
        "diller": profil.diller.al(dil),
        "gonulluluk": [g.al(dil) for g in profil.gonulluluk] if sec.gonulluluk_goster else [],
        "kisisel": kisisel,
    }


def cv_html(veri: dict[str, Any]) -> str:
    return _ortam.get_template("cv.html").render(**veri)


class PdfYazici:
    """Tek tarayıcıyı açık tutup art arda PDF basar."""

    def __enter__(self) -> "PdfYazici":
        from playwright.sync_api import Error as PwHata
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._tarayici = None
        hatalar = []
        for kanal in ("msedge", "chrome", None):
            try:
                self._tarayici = self._pw.chromium.launch(channel=kanal) if kanal else self._pw.chromium.launch()
                break
            except PwHata as e:
                hatalar.append(f"{kanal or 'chromium'}: {str(e).splitlines()[0]}")
        if self._tarayici is None:
            self._pw.stop()
            raise RuntimeError("PDF için tarayıcı açılamadı. Edge ya da Chrome kur, veya "
                               "`python -m playwright install chromium` çalıştır. " + " | ".join(hatalar))
        self._sayfa = self._tarayici.new_page()
        return self

    def yaz(self, html: str, yol: Path) -> int:
        self._sayfa.set_content(html, wait_until="load")
        self._sayfa.pdf(path=str(yol), format="A4", print_background=True, prefer_css_page_size=True)
        return len(PdfReader(str(yol)).pages)

    def __exit__(self, *_: object) -> None:
        self._tarayici.close()
        self._pw.stop()


@dataclass
class CvSonucu:
    pdf_yolu: Path
    html_yolu: Path
    sayfa: int
    cikarilanlar: list[str]  # kullanıcıya gösterilecek açıklamalar
    plan: CvPlani  # sayfaya gerçekten basılan hali (çıkarılan maddeler düşülmüş)


def cv_uret(profil: Profil, profil_dosyasi: Path, plan: CvPlani, dil: Dil, fotografli: bool,
            hedef: Path, ad: str) -> CvSonucu:
    """Tek sayfaya sığana kadar düşürerek CV basar."""
    hedef.mkdir(parents=True, exist_ok=True)
    pdf_yolu, html_yolu = hedef / f"{ad}.pdf", hedef / f"{ad}.html"
    foto = profil.fotograf_yolu(profil_dosyasi) if fotografli else None
    sec = CvSecenekleri(gonulluluk_goster=plan.gonulluluk_goster)

    secili = [i for s in plan.maddeler for i in s.madde_idleri]
    sira = [i for i in plan.dusurme_sirasi if i in secili]
    sira += [i for i in reversed(secili) if i not in sira]  # yedek: en alttaki maddeden başla
    madde_metni = {m.id: m.al(dil) for d in profil.deneyim for m in d.maddeler}
    beceri_adlari = {b.id: b.baslik.al(dil) for b in profil.beceriler}
    # Beceri grupları Claude'un sırasıyla, sondaki en az ilgili olandır. İlk ikisi hep kalır.
    beceri_sirasi = [i for i in plan.beceri_sirasi if i in beceri_adlari] or list(beceri_adlari)
    aciklamalar: list[str] = []

    # Her çıkarma adımı (tür, madde id'si) olarak tutulur ki sonradan geri konabilsin
    adimlar: list[tuple[str, str]] = []

    def uygula(adim: tuple[str, str], cikar: bool) -> None:
        tur, mid = adim
        if tur == "madde":
            if cikar:
                sec.cikarilan_maddeler.append(mid)
            else:
                sec.cikarilan_maddeler.remove(mid)
        elif tur == "beceri":
            if cikar:
                sec.cikarilan_beceriler.append(mid)
            else:
                sec.cikarilan_beceriler.remove(mid)
        elif tur == "gonulluluk":
            sec.gonulluluk_goster = not cikar
        else:
            sec.yetkinlik_goster = not cikar

    def bas(yazici: PdfYazici) -> tuple[str, int]:
        html_ = cv_html(cv_verisi(profil, plan, dil, foto, sec))
        return html_, yazici.yaz(html_, pdf_yolu)

    sigmadi = False
    with PdfYazici() as yazici:
        html, sayfa = bas(yazici)
        while sayfa > 1:
            kalan = [i for i in sira if i not in sec.cikarilan_maddeler]
            aktif = len(secili) - len(sec.cikarilan_maddeler)
            # Önce Claude'un en az önemli dediği maddeler gider (7 madde kalana kadar), sonra gönüllülük,
            # sonra yine maddeler (5'e kadar). Yetkinlik satırı ilanın kelimelerini taşıdığı için (ATS bunları
            # arar) en son gider. En sonda 3 maddeye kadar inilir.
            if kalan and aktif > 7:
                adim = ("madde", kalan[0])
            elif sec.gonulluluk_goster:
                adim = ("gonulluluk", "")
            elif kalan and aktif > 5:
                adim = ("madde", kalan[0])
            elif len([i for i in beceri_sirasi if i not in sec.cikarilan_beceriler]) > 2:
                adim = ("beceri", [i for i in beceri_sirasi if i not in sec.cikarilan_beceriler][-1])
            elif sec.yetkinlik_goster and plan.yetkinlikler:
                adim = ("yetkinlik", "")
            elif kalan and aktif > 3:
                adim = ("madde", kalan[0])
            else:
                sigmadi = True
                break
            uygula(adim, cikar=True)
            adimlar.append(adim)
            html, sayfa = bas(yazici)

        # Sonraki çıkarmalar yer açmış olabilir: çıkarılanları önemliden başlayarak geri koymayı dene.
        # Yetkinlik satırı önce denenir, ilanın ATS'nin aradığı kelimeleri o satırda.
        if not sigmadi and len(adimlar) > 1:
            geri = sorted(reversed(adimlar[:-1]), key=lambda a: a[0] != "yetkinlik")
            for adim in geri:
                uygula(adim, cikar=False)
                deneme, deneme_sayfa = bas(yazici)
                if deneme_sayfa <= 1:
                    adimlar.remove(adim)
                else:
                    uygula(adim, cikar=True)
        # Satır hâlâ dışarıdaysa en az önemli bir ya da iki maddeyi onun yerine çıkarmayı dene (en az 5 madde kalır)
        if not sigmadi and ("yetkinlik", "") in adimlar:
            kalan = [i for i in sira if i not in sec.cikarilan_maddeler]
            aktif = len(secili) - len(sec.cikarilan_maddeler)
            for n in (1, 2):
                if len(kalan) < n or aktif - n < 5:
                    break
                takaslar = [("madde", i) for i in kalan[:n]]
                for tk in takaslar:
                    uygula(tk, cikar=True)
                uygula(("yetkinlik", ""), cikar=False)
                deneme, deneme_sayfa = bas(yazici)
                if deneme_sayfa <= 1:
                    adimlar.remove(("yetkinlik", ""))
                    adimlar.extend(takaslar)
                    break
                uygula(("yetkinlik", ""), cikar=True)
                for tk in takaslar:
                    uygula(tk, cikar=False)
        html, sayfa = bas(yazici)

    for tur, mid in adimlar:
        if tur == "madde":
            aciklamalar.append(f"Madde çıkarıldı: {madde_metni.get(mid, mid)[:90]}")
        elif tur == "gonulluluk":
            aciklamalar.append("Gönüllülük bölümü çıkarıldı")
        elif tur == "beceri":
            aciklamalar.append(f"Beceri grubu çıkarıldı: {beceri_adlari.get(mid, mid)}")
        else:
            aciklamalar.append("Öne çıkan yetkinlikler satırı çıkarıldı")
    if sigmadi:
        aciklamalar.append("CV bir sayfaya sığmadı, iki sayfa kaldı")
    html_yolu.write_text(html, encoding="utf-8")
    basilan = plan.model_copy(update={
        "maddeler": [s.model_copy(update={"madde_idleri": [i for i in s.madde_idleri
                                                            if i not in sec.cikarilan_maddeler]})
                     for s in plan.maddeler],
        "dusurme_sirasi": [i for i in plan.dusurme_sirasi if i not in sec.cikarilan_maddeler],
        "gonulluluk_goster": sec.gonulluluk_goster,
        "yetkinlikler": plan.yetkinlikler if sec.yetkinlik_goster else [],
        "beceri_sirasi": [i for i in beceri_sirasi if i not in sec.cikarilan_beceriler],
    })
    return CvSonucu(pdf_yolu, html_yolu, sayfa, aciklamalar, basilan)


_AYLAR_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
             "Kasım", "Aralık"]
_AYLAR_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]


def on_yazi_pdf(profil: Profil, metin: str, dil: Dil, sirket: str, yol: Path) -> Path:
    """Ön yazıyı antetli tek sayfalık PDF yapar (yükleme isteyen formlar için)."""
    from datetime import date

    bugun = date.today()
    tarih = (f"{bugun.day} {_AYLAR_TR[bugun.month - 1]} {bugun.year}" if dil == "tr"
             else f"{bugun.day} {_AYLAR_EN[bugun.month - 1]} {bugun.year}")
    k = profil.kisi
    html = _ortam.get_template("on_yazi.html").render(
        dil=dil, ad=k.ad, iletisim=[x for x in (k.konum.al(dil), k.telefon, k.eposta, k.linkedin) if x],
        tarih=tarih, sirket=sirket,
        paragraflar=[p.strip() for p in re.split(r"\n\s*\n", isaret_temizle(metin)) if p.strip()],
    )
    yol.parent.mkdir(parents=True, exist_ok=True)
    with PdfYazici() as yazici:
        yazici.yaz(html, yol)
    return yol
