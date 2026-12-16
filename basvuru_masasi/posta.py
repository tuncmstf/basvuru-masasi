"""Mail kontrolü: başvurulan şirketlerden gelen mailleri bulur, başvuruya bağlar ve türünü söyler.

Gmail'e IMAP ile yalnız okuma kipinde bağlanır (mail okundu olarak işaretlenmez, silinmez, taşınmaz).
Yalnız başvurulan bir şirketle eşleşen ve iş başvurusuyla ilgili görünen mailler kaydedilir. Diğer
maillerin yalnız başlığına bakılır, hiçbiri saklanmaz.

Bağlantı bilgisi proje kökündeki .env dosyasında durur (git'e gitmez):
    MAIL_ADRES=...@gmail.com
    MAIL_UYGULAMA_SIFRESI=Google'ın verdiği 16 harflik uygulama şifresi
"""

from __future__ import annotations

import email
import html
import imaplib
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from email.header import decode_header, make_header
from email.message import Message
from email.utils import parseaddr, parsedate_to_datetime
from typing import Iterable, Protocol
from urllib.parse import urlparse

from .veritabani import Depo

# tür kodu: (ekranda görünen ad, renk sınıfı)
POSTA_TURLERI: dict[str, tuple[str, str]] = {
    "alindi": ("Başvuru alındı", "mavi"),
    "goruldu": ("Başvurun görüldü", "mavi"),
    "gorusme": ("Görüşme daveti", "yesil"),
    "olumsuz": ("Olumsuz", "kirmizi"),
    "diger": ("Diğer dönüş", "mor"),
}

# Sırası önemli: olumsuz maillerde de "thank you for applying" ve "interview" geçebilir.
_TUR_KALIPLARI: list[tuple[str, list[str]]] = [
    ("olumsuz", [
        r"unfortunately", r"not (to )?(be )?mov(e|ing) forward", r"other candidates", r"we regret",
        r"decided to (proceed|pursue|move forward) with", r"no longer (available|considering)",
        r"position has been filled", r"not been successful", r"won'?t be (moving|progressing)",
        r"maalesef", r"olumsuz", r"değerlendirmeye alama", r"başka bir aday", r"uygun bulunma",
        r"süreci(ni)? (başka|diğer) aday", r"ilerleyeme", r"devam etmeme kararı",
    ]),
    ("gorusme", [
        r"invit\w* you (to|for) (an? )?(interview|call|chat|meeting)", r"interview invitation",
        r"schedule (a|an|the) (call|chat|meeting|interview)", r"your availability", r"phone screen",
        r"available (for|to) (a |an )?(call|chat|talk|meet|interview)", r"case study", r"calendly\.com",
        r"book a (time|slot)", r"mülakata? davet", r"görüşmeye davet", r"görüşme (planla|ayarla|için uygun)",
        r"uygun olduğunuz (gün|saat|zaman|tarih)", r"değerlendirme testi", r"\bödev\b",
    ]),
    ("goruldu", [
        r"was viewed", r"viewed your application", r"görüntülendi", r"başvurunuzu görüntüledi",
    ]),
    ("alindi", [
        r"application (was )?(sent|submitted|received)", r"received your application", r"thank(s| you) for applying",
        r"thank you for your (interest|application)", r"we have received", r"başvurunuz (alın|bize ulaş|iletil)",
        r"başvurunuz için teşekkür", r"başvurunuzu aldık", r"başvurunuz .{0,40}gönderildi",
    ]),
]

# Bir mailin iş başvurusuyla ilgili olduğunu gösteren kelimeler (banka reklamı gibi maillerden ayırmak için)
_IS_KELIMELERI = re.compile(
    r"\b(application|applied|applying|position|role|interview|candidate|candidacy|recruit\w*|hiring|talent|"
    r"vacancy|resume|cv|job|pozisyon\w*|aday\w*|mülakat\w*|görüşme\w*|işe alım|insan kaynakları|özgeçmiş\w*|"
    r"iş başvuru\w*|ilan\w*)\b",
    re.IGNORECASE,
)

# Şirket adında tek başına eşleşmeye yetmeyen genel kelimeler
_GENEL = {
    "growth", "digital", "dijital", "agency", "ajans", "group", "grup", "games", "game", "clinic", "klinik",
    "motor", "türkiye", "turkey", "ai", "teknoloji", "technology", "tech", "çelik", "yazılım", "software", "bank",
    "banka", "bankası", "holding", "global", "marketing", "pazarlama", "media", "medya", "the", "a.ş.", "a.ş",
    "aş", "ltd", "inc", "şti", "ve", "and", "&", "company", "co", "labs", "studio", "studios",
}

# Başvuru sistemleri: bunlardan gelen mailin göndereni şirketin kendisi değildir
_SISTEM_ALANLARI = ("linkedin.com", "ashbyhq.com", "careers-page.com", "greenhouse.io", "lever.co", "workable.com",
                    "kariyer.net", "smartrecruiters.com", "myworkday.com", "teamtailor.com", "breezy.hr",
                    "recruitee.com", "personio.de", "bamboohr.com", "jobvite.com", "icims.com")


# İş ilanı uyarıları ve bültenler: içinde şirket adı geçse de başvuruya dönüş değildir
_HARIC_GONDEREN = re.compile(r"^(jobalerts-noreply|jobs-listings|newsletters?|news|marketing|editors-noreply|"
                             r"notifications-noreply|messages-noreply|invitations)@", re.IGNORECASE)
_HARIC_KONU = re.compile(r"job alert|jobs? for you|is hiring|new jobs|iş ilanı uyarısı|sizin için (yeni )?ilan|"
                         r"önerilen ilan|recommended jobs", re.IGNORECASE)


class PostaHatasi(RuntimeError):
    pass


@dataclass
class Mail:
    mesaj_id: str
    tarih: datetime
    kimden: str          # "Ad <adres>"
    kimden_adres: str
    konu: str
    metin: str = ""      # gövdenin düz metni


class PostaKutusu(Protocol):
    def basliklar(self, baslangic: date) -> Iterable[tuple[str, bytes]]: ...
    def tam(self, uid: str) -> bytes: ...
    def kapat(self) -> None: ...


# ---------------------------------------------------------------------------- bağlantı

def posta_ayarlari() -> tuple[str, str, str]:
    adres = os.environ.get("MAIL_ADRES", "").strip()
    sifre = os.environ.get("MAIL_UYGULAMA_SIFRESI", "").replace(" ", "").strip()
    sunucu = os.environ.get("MAIL_IMAP_SUNUCU", "imap.gmail.com").strip()
    return adres, sifre, sunucu


def posta_bagli_mi() -> bool:
    adres, sifre, _ = posta_ayarlari()
    return bool(adres and sifre)


class ImapKutusu:
    """Gerçek Gmail bağlantısı. Kutu yalnız okuma kipinde açılır."""

    def __init__(self, adres: str, sifre: str, sunucu: str = "imap.gmail.com") -> None:
        try:
            self.imap = imaplib.IMAP4_SSL(sunucu, 993, timeout=30)
            self.imap.login(adres, sifre)
        except imaplib.IMAP4.error as e:
            raise PostaHatasi("Gmail girişi reddedildi. Uygulama şifresini ve mail adresini kontrol et.") from e
        except OSError as e:
            raise PostaHatasi(f"Gmail'e bağlanılamadı: {e}") from e
        durum, _ = self.imap.select("INBOX", readonly=True)
        if durum != "OK":
            raise PostaHatasi("Gelen kutusu açılamadı.")

    def basliklar(self, baslangic: date) -> Iterable[tuple[str, bytes]]:
        aylar = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        gun = f"{baslangic.day:02d}-{aylar[baslangic.month - 1]}-{baslangic.year}"
        durum, veri = self.imap.uid("SEARCH", None, "SINCE", gun)
        if durum != "OK":
            raise PostaHatasi("Mail araması yapılamadı.")
        uidler = veri[0].split()
        for i in range(0, len(uidler), 200):
            parca = b",".join(uidler[i:i + 200]).decode()
            durum, cevap = self.imap.uid(
                "FETCH", parca, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)])")
            if durum != "OK":
                continue
            for oge in cevap:
                if isinstance(oge, tuple):
                    eslesme = re.search(rb"UID (\d+)", oge[0])
                    if eslesme:
                        yield eslesme.group(1).decode(), oge[1]

    def tam(self, uid: str) -> bytes:
        durum, cevap = self.imap.uid("FETCH", uid, "(BODY.PEEK[])")
        if durum != "OK":
            return b""
        return next((oge[1] for oge in cevap if isinstance(oge, tuple)), b"")

    def kapat(self) -> None:
        try:
            self.imap.logout()
        except (imaplib.IMAP4.error, OSError):
            pass


# ---------------------------------------------------------------------------- mail okuma

def _coz(deger: str | None) -> str:
    if not deger:
        return ""
    try:
        return str(make_header(decode_header(deger))).strip()
    except (UnicodeDecodeError, LookupError, ValueError):
        return deger.strip()


def _duz_metin(mesaj: Message) -> str:
    duz, zengin = "", ""
    parcalar = mesaj.walk() if mesaj.is_multipart() else [mesaj]
    for parca in parcalar:
        tur = parca.get_content_type()
        if parca.get_filename() or tur not in ("text/plain", "text/html"):
            continue
        yuk = parca.get_payload(decode=True) or b""
        metin = yuk.decode(parca.get_content_charset() or "utf-8", errors="replace")
        if tur == "text/plain" and not duz:
            duz = metin
        elif tur == "text/html" and not zengin:
            zengin = metin
    if not duz and zengin:
        zengin = re.sub(r"(?is)<(script|style).*?</\1>", " ", zengin)
        zengin = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", zengin)
        duz = html.unescape(re.sub(r"<[^>]+>", " ", zengin))
    duz = re.sub(r"[ \t ]+", " ", duz)
    return re.sub(r"\n\s*\n+", "\n\n", duz).strip()


def mail_oku(ham: bytes, govde_de: bool = True) -> Mail | None:
    mesaj = email.message_from_bytes(ham)
    kimden = _coz(mesaj.get("From"))
    ad, adres = parseaddr(kimden)
    try:
        tarih = parsedate_to_datetime(mesaj.get("Date"))
        tarih = tarih.astimezone().replace(tzinfo=None) if tarih.tzinfo else tarih
    except (TypeError, ValueError, IndexError):
        return None
    mesaj_id = (mesaj.get("Message-ID") or "").strip() or f"{adres}|{tarih.isoformat()}|{_coz(mesaj.get('Subject'))}"
    return Mail(mesaj_id=mesaj_id, tarih=tarih, kimden=kimden, kimden_adres=adres.lower(),
                konu=_coz(mesaj.get("Subject")), metin=_duz_metin(mesaj) if govde_de else "")


# ---------------------------------------------------------------------------- eşleştirme ve tür

def _norm(metin: str) -> str:
    return metin.casefold().replace("ı", "i").replace("İ".casefold(), "i")


def sirket_anahtarlari(sirket: str, ilan_url: str = "") -> list[str]:
    """Bir şirketi mailde tanımak için aranacak ifadeler (küçük harf)."""
    anahtarlar = []
    tam = _norm(re.sub(r"\s+", " ", sirket)).strip()
    if tam:
        anahtarlar.append(tam)
    kelimeler = [k for k in re.split(r"[\s,.()]+", tam) if k]
    ozel = [k for k in kelimeler if k not in _GENEL and len(k) >= 3]
    if ozel:
        anahtarlar.append(ozel[0])
        if len(ozel) > 1:
            anahtarlar.append(" ".join(ozel))
    if ilan_url:
        u = urlparse(ilan_url)
        alan = (u.hostname or "").removeprefix("www.")
        if alan and not alan.endswith(_SISTEM_ALANLARI):
            anahtarlar.append(alan.split(".")[-2] if alan.count(".") >= 1 else alan)
        else:
            ilk = next((p for p in u.path.split("/") if p and p not in ("jobs", "job", "view", "careers")), "")
            if len(ilk) >= 4 and not ilk.isdigit():
                anahtarlar.append(_norm(ilk))
    return list(dict.fromkeys(a for a in anahtarlar if a))


def _iceriyor(metin: str, anahtar: str) -> bool:
    return re.search(rf"(?<![\w]){re.escape(anahtar)}(?![\w])", metin) is not None


def _tur_bul(metin: str) -> str | None:
    for tur, kaliplar in _TUR_KALIPLARI:
        if any(re.search(k, metin, flags=re.IGNORECASE) for k in kaliplar):
            return tur
    return None


def posta_turu(mail: Mail) -> str:
    """Önce konuya bakar (en güvenilir), konu bir şey söylemiyorsa gövdeye."""
    return _tur_bul(mail.konu) or _tur_bul(mail.metin[:4000]) or "diger"


def eslesen_basvuru(mail: Mail, basvurular: list[dict]) -> dict | None:
    """Maili başvurulardan biriyle eşleştirir. İş başvurusuyla ilgisi yoksa ya da şirket bulunmazsa None."""
    baslik = _norm(f"{mail.kimden} {mail.konu}")
    govde = _norm(mail.metin[:2500])
    adres_alani = mail.kimden_adres.split("@")[-1]
    if _HARIC_GONDEREN.search(mail.kimden_adres) or _HARIC_KONU.search(mail.konu):
        return None
    if not _IS_KELIMELERI.search(f"{mail.konu}\n{mail.metin[:2500]}"):
        return None
    en_iyi, en_puan = None, 0
    for k in basvurular:
        if not k.get("basvuru_tarihi"):
            continue
        if mail.tarih.date() < date.fromisoformat(k["basvuru_tarihi"][:10]) - timedelta(days=1):
            continue
        puan = 0
        for anahtar in sirket_anahtarlari(k["sirket"], k.get("ilan_url", "")):
            if _iceriyor(baslik, anahtar) or anahtar.replace(" ", "") in adres_alani.replace("-", ""):
                puan = max(puan, 3)
            elif _iceriyor(govde, anahtar):
                puan = max(puan, 2)
        if puan and k.get("pozisyon") and _norm(k["pozisyon"])[:25] in _norm(f"{mail.konu} {mail.metin[:2500]}"):
            puan += 1
        if puan > en_puan:
            en_iyi, en_puan = k, puan
    return en_iyi


# Mailin türü başvurunun durumunu nasıl değiştirir. Hiçbir zaman geri gitmez.
_SIRA = {"hazir": 0, "basvuruldu": 1, "donus": 2, "mulakat": 3, "teklif": 4}


def _yeni_durum(simdiki: str, tur: str) -> str | None:
    if simdiki in ("olumsuz", "vazgecildi", "teklif"):
        return None
    if tur == "olumsuz":
        return "olumsuz"
    hedef = {"gorusme": "mulakat", "diger": "donus"}.get(tur)
    if hedef and _SIRA.get(hedef, 0) > _SIRA.get(simdiki, 0):
        return hedef
    return None


@dataclass
class TaramaSonucu:
    bakilan: int = 0
    yeni: int = 0
    guncellenen: list[str] = field(default_factory=list)
    eklenenler: list[str] = field(default_factory=list)

    def mesaj(self) -> str:
        if not self.yeni:
            return f"Mail kontrol edildi, {self.bakilan} maile bakıldı. Başvurularla ilgili yeni mail yok"
        ek = f" {len(self.guncellenen)} başvurunun durumu güncellendi" if self.guncellenen else ""
        return f"{self.yeni} yeni mail bulundu ve başvurulara eklendi.{ek}"


def _isle(depo: Depo, mail: Mail, basvurulanlar: list[dict], bilinen: set[str], sonuc: TaramaSonucu) -> None:
    """Tek bir maili eşleştirir, kaydeder ve gerekirse başvurunun durumunu değiştirir."""
    if mail.mesaj_id in bilinen:
        return
    kayit = eslesen_basvuru(mail, basvurulanlar)
    if not kayit:
        return
    tur = posta_turu(mail)
    ozet = re.sub(r"\s+", " ", mail.metin)[:500]
    if not depo.posta_ekle(kayit["id"], mesaj_id=mail.mesaj_id, tarih=mail.tarih.isoformat(timespec="seconds"),
                           kimden=mail.kimden, konu=mail.konu, tur=tur, ozet=ozet):
        return
    bilinen.add(mail.mesaj_id)
    sonuc.yeni += 1
    sonuc.eklenenler.append(f"{kayit['sirket']}: {POSTA_TURLERI[tur][0]}, \"{mail.konu}\"")
    depo.olay_ekle(kayit["id"], "mail", f"Mail geldi ({POSTA_TURLERI[tur][0]}): {mail.konu}",
                   tarih=mail.tarih.isoformat(timespec="seconds"))
    guncel = depo.basvuru(kayit["id"])
    yeni = _yeni_durum(guncel["durum"], tur)
    if yeni:
        depo.durum_degistir(kayit["id"], yeni, f"Mailden otomatik: {mail.konu}")
        sonuc.guncellenen.append(f"{guncel['sirket']}: {yeni}")


def _basvurulanlar(depo: Depo) -> list[dict]:
    return [k for k in depo.basvurular() if k.get("basvuru_tarihi")]


def tara(depo: Depo, kutu: PostaKutusu) -> TaramaSonucu:
    basvurulanlar = _basvurulanlar(depo)
    sonuc = TaramaSonucu()
    if not basvurulanlar:
        return sonuc
    baslangic = min(date.fromisoformat(k["basvuru_tarihi"][:10]) for k in basvurulanlar) - timedelta(days=1)
    bilinen = depo.posta_kimlikleri()
    for uid, ham_baslik in kutu.basliklar(baslangic):
        sonuc.bakilan += 1
        baslik = mail_oku(ham_baslik, govde_de=False)
        if not baslik or baslik.mesaj_id in bilinen:
            continue
        # Önce başlığa bak: hiçbir şirket adı geçmiyorsa ve gönderen bir başvuru sistemi değilse gövdeyi indirme
        alan = baslik.kimden_adres.split("@")[-1]
        baslik_metni = _norm(f"{baslik.kimden} {baslik.konu}")
        aday_mi = alan.endswith(_SISTEM_ALANLARI) or any(
            _iceriyor(baslik_metni, a) or a.replace(" ", "") in alan.replace("-", "")
            for k in basvurulanlar for a in sirket_anahtarlari(k["sirket"], k.get("ilan_url", "")))
        if not aday_mi:
            continue
        mail = mail_oku(kutu.tam(uid))
        if mail:
            _isle(depo, mail, basvurulanlar, bilinen, sonuc)
    depo.kv_yaz("posta_son_kontrol", datetime.now().isoformat(timespec="seconds"))
    depo.kv_yaz("posta_yontem", "imap")
    return sonuc


# ---------------------------------------------------------------------------- Gmail bağlantısı (Claude)

def _tarih_coz(deger: object) -> datetime:
    if isinstance(deger, (int, float)) or (isinstance(deger, str) and deger.isdigit()):
        sayi = float(deger)
        return datetime.fromtimestamp(sayi / 1000 if sayi > 1e11 else sayi)
    metin = str(deger).strip()
    try:
        an = datetime.fromisoformat(metin.replace("Z", "+00:00"))
    except ValueError:
        an = parsedate_to_datetime(metin)
    return an.astimezone().replace(tzinfo=None) if an.tzinfo else an


def gmail_sorgusu(depo: Depo) -> str:
    """Claude'un Gmail bağlantısında arayacağı sorgu: başvuru tarihinden beri, başvuru sistemleri ve şirket adları."""
    basvurulanlar = _basvurulanlar(depo)
    if not basvurulanlar:
        return ""
    bas = min(date.fromisoformat(k["basvuru_tarihi"][:10]) for k in basvurulanlar) - timedelta(days=1)
    # LinkedIn'in yalnız başvuru ve işe alımcı mesajı gönderen adresleri (bildirim kalabalığı gelmesin)
    terimler = ["from:jobs-noreply@linkedin.com", "from:inmail-hit-reply@linkedin.com"]
    terimler += [f"from:{a}" for a in _SISTEM_ALANLARI if a != "linkedin.com"]
    for k in basvurulanlar:
        for a in sirket_anahtarlari(k["sirket"], k.get("ilan_url", "")):
            terimler.append(f'"{a}"')
    terimler = list(dict.fromkeys(terimler))
    return (f"after:{bas:%Y/%m/%d} ({' OR '.join(terimler)}) "
            "-from:jobalerts-noreply@linkedin.com -from:jobs-listings@linkedin.com")


def ice_aktar(depo: Depo, kayitlar: list[dict]) -> TaramaSonucu:
    """Claude'un Gmail bağlantısından getirdiği mailleri aynı kurallarla işler.

    Her kayıt: {"id", "tarih", "kimden", "konu", "metin"}. Tarih ISO, RFC 2822 ya da milisaniye olabilir.
    """
    basvurulanlar = _basvurulanlar(depo)
    sonuc = TaramaSonucu()
    bilinen = depo.posta_kimlikleri()
    for r in kayitlar:
        sonuc.bakilan += 1
        kimden = str(r.get("kimden", "")).strip()
        try:
            tarih = _tarih_coz(r.get("tarih", ""))
        except (TypeError, ValueError, IndexError, OverflowError):
            continue
        mail = Mail(mesaj_id=f"gmail:{r.get('id') or kimden + '|' + tarih.isoformat()}", tarih=tarih, kimden=kimden,
                    kimden_adres=parseaddr(kimden)[1].lower(), konu=str(r.get("konu", "")).strip(),
                    metin=re.sub(r"[ \t\u00a0]+", " ", str(r.get("metin", ""))).strip())
        _isle(depo, mail, basvurulanlar, bilinen, sonuc)
    depo.kv_yaz("posta_son_kontrol", datetime.now().isoformat(timespec="seconds"))
    depo.kv_yaz("posta_yontem", "gmail")
    return sonuc


def gmail_tara(depo: Depo) -> TaramaSonucu:
    adres, sifre, sunucu = posta_ayarlari()
    if not (adres and sifre):
        raise PostaHatasi("Mail bağlı değil. Mail sayfasındaki adımları izle.")
    kutu = ImapKutusu(adres, sifre, sunucu)
    try:
        return tara(depo, kutu)
    finally:
        kutu.kapat()
