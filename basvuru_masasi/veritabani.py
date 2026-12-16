"""SQLite deposu: başvurular, CV sürümleri ve durum geçmişi.

Her işlem kendi bağlantısını açar. Arka plandaki hazırlama işi ile web isteği aynı anda
yazabildiği için bağlantılar kısa tutulur ve WAL kipi açılır.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

# durum kodu: (ekranda görünen ad, renk sınıfı)
DURUMLAR: dict[str, tuple[str, str]] = {
    "hazirlaniyor": ("Hazırlanıyor", "gri"),
    "hata": ("Hazırlanamadı", "kirmizi"),
    "hazir": ("Hazır, henüz başvurulmadı", "mavi"),
    "basvuruldu": ("Başvuruldu, cevap bekleniyor", "sari"),
    "donus": ("Dönüş geldi", "mor"),
    "mulakat": ("Mülakat aşamasında", "mor"),
    "teklif": ("Teklif geldi", "yesil"),
    "olumsuz": ("Olumsuz döndüler", "kirmizi"),
    "vazgecildi": ("Başvurmaktan vazgeçtim", "gri"),
}

# Başvurudan sonra seçilebilen durumlar (buton yazısıyla birlikte)
SONRAKI_DURUMLAR: list[tuple[str, str]] = [
    ("donus", "Dönüş geldi"),
    ("mulakat", "Mülakata çağrıldım"),
    ("teklif", "Teklif aldım"),
    ("olumsuz", "Olumsuz döndüler"),
    ("vazgecildi", "Vazgeçtim"),
]

SEMA = """
CREATE TABLE IF NOT EXISTS basvurular (
    id INTEGER PRIMARY KEY,
    olusturma TEXT NOT NULL,
    guncelleme TEXT NOT NULL,
    sirket TEXT NOT NULL DEFAULT '',
    pozisyon TEXT NOT NULL DEFAULT '',
    konum TEXT NOT NULL DEFAULT '',
    kaynak TEXT NOT NULL DEFAULT '',
    ilan_url TEXT NOT NULL DEFAULT '',
    ilan_metni TEXT NOT NULL,
    cv_dili TEXT NOT NULL DEFAULT 'en',
    fotografli INTEGER NOT NULL DEFAULT 0,
    analiz_json TEXT,
    uyarilar_json TEXT,
    puan REAL,
    karar TEXT,
    durum TEXT NOT NULL DEFAULT 'hazirlaniyor',
    is_adimi TEXT NOT NULL DEFAULT '',
    hata TEXT NOT NULL DEFAULT '',
    on_yazi TEXT NOT NULL DEFAULT '',
    kisa_aciklama TEXT NOT NULL DEFAULT '',
    form_json TEXT,
    basvuru_tarihi TEXT,
    gonderilen_cv_id INTEGER,
    gonderilen_on_yazi TEXT,
    gonderilen_kisa_aciklama TEXT,
    notlar TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS cv_surumleri (
    id INTEGER PRIMARY KEY,
    basvuru_id INTEGER NOT NULL REFERENCES basvurular(id) ON DELETE CASCADE,
    surum INTEGER NOT NULL,
    dil TEXT NOT NULL,
    fotografli INTEGER NOT NULL DEFAULT 0,
    plan_json TEXT NOT NULL,
    pdf_yolu TEXT NOT NULL,
    html_yolu TEXT NOT NULL,
    sayfa INTEGER NOT NULL,
    cikarilan_json TEXT,
    olusturma TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS olaylar (
    id INTEGER PRIMARY KEY,
    basvuru_id INTEGER NOT NULL REFERENCES basvurular(id) ON DELETE CASCADE,
    tarih TEXT NOT NULL,
    tur TEXT NOT NULL,
    aciklama TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS postalar (
    id INTEGER PRIMARY KEY,
    basvuru_id INTEGER NOT NULL REFERENCES basvurular(id) ON DELETE CASCADE,
    mesaj_id TEXT NOT NULL UNIQUE,
    tarih TEXT NOT NULL,
    kimden TEXT NOT NULL,
    konu TEXT NOT NULL,
    tur TEXT NOT NULL,
    ozet TEXT NOT NULL DEFAULT '',
    gizli INTEGER NOT NULL DEFAULT 0,
    eklenme TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (
    ad TEXT PRIMARY KEY,
    deger TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_posta_basvuru ON postalar(basvuru_id);
CREATE INDEX IF NOT EXISTS ix_cv_basvuru ON cv_surumleri(basvuru_id);
CREATE INDEX IF NOT EXISTS ix_olay_basvuru ON olaylar(basvuru_id);
"""

GUNCELLENEBILIR = {
    "sirket", "pozisyon", "konum", "kaynak", "ilan_url", "cv_dili", "fotografli",
    "analiz_json", "uyarilar_json", "puan", "karar", "durum", "is_adimi", "hata",
    "on_yazi", "kisa_aciklama", "form_json", "notlar",
}


def simdi() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Depo:
    def __init__(self, yol: Path) -> None:
        self.yol = yol
        with self._baglanti() as b:
            b.executescript(SEMA)

    @contextmanager
    def _baglanti(self) -> Iterator[sqlite3.Connection]:
        b = sqlite3.connect(self.yol, timeout=15)
        b.row_factory = sqlite3.Row
        b.execute("PRAGMA foreign_keys = ON")
        b.execute("PRAGMA journal_mode = WAL")
        try:
            yield b
            b.commit()
        finally:
            b.close()

    # ------------------------------------------------------------------ başvurular

    def basvuru_ekle(self, ilan_metni: str, *, sirket: str = "", pozisyon: str = "", kaynak: str = "",
                     ilan_url: str = "", cv_dili: str = "en", fotografli: bool = False) -> int:
        an = simdi()
        with self._baglanti() as b:
            imlec = b.execute(
                "INSERT INTO basvurular (olusturma, guncelleme, sirket, pozisyon, kaynak, ilan_url, ilan_metni,"
                " cv_dili, fotografli) VALUES (?,?,?,?,?,?,?,?,?)",
                (an, an, sirket, pozisyon, kaynak, ilan_url, ilan_metni, cv_dili, int(fotografli)),
            )
            bid = int(imlec.lastrowid)
            b.execute("INSERT INTO olaylar (basvuru_id, tarih, tur, aciklama) VALUES (?,?,?,?)",
                      (bid, an, "eklendi", "İlan eklendi"))
        return bid

    def basvuru(self, bid: int) -> dict[str, Any] | None:
        with self._baglanti() as b:
            satir = b.execute("SELECT * FROM basvurular WHERE id = ?", (bid,)).fetchone()
        return _sozluk(satir) if satir else None

    def basvurular(self) -> list[dict[str, Any]]:
        with self._baglanti() as b:
            satirlar = b.execute(
                "SELECT b.*, g.surum AS gonderilen_surum, g.dil AS gonderilen_dil, g.fotografli AS gonderilen_foto,"
                " (SELECT COUNT(*) FROM cv_surumleri c WHERE c.basvuru_id = b.id) AS cv_sayisi"
                " FROM basvurular b LEFT JOIN cv_surumleri g ON g.id = b.gonderilen_cv_id"
                " ORDER BY b.olusturma DESC, b.id DESC"
            ).fetchall()
        return [_sozluk(s) for s in satirlar]

    def guncelle(self, bid: int, **alanlar: Any) -> None:
        bilinmeyen = set(alanlar) - GUNCELLENEBILIR
        if bilinmeyen:
            raise ValueError(f"Güncellenemeyen alan: {', '.join(sorted(bilinmeyen))}")
        if not alanlar:
            return
        alanlar["guncelleme"] = simdi()
        sutunlar = ", ".join(f"{ad} = ?" for ad in alanlar)
        with self._baglanti() as b:
            b.execute(f"UPDATE basvurular SET {sutunlar} WHERE id = ?", (*alanlar.values(), bid))

    def sil(self, bid: int) -> None:
        with self._baglanti() as b:
            b.execute("DELETE FROM basvurular WHERE id = ?", (bid,))

    # ------------------------------------------------------------------ olaylar

    def olay_ekle(self, bid: int, tur: str, aciklama: str, tarih: str | None = None) -> None:
        with self._baglanti() as b:
            b.execute("INSERT INTO olaylar (basvuru_id, tarih, tur, aciklama) VALUES (?,?,?,?)",
                      (bid, tarih or simdi(), tur, aciklama))

    def olaylar(self, bid: int) -> list[dict[str, Any]]:
        with self._baglanti() as b:
            satirlar = b.execute("SELECT * FROM olaylar WHERE basvuru_id = ? ORDER BY tarih, id", (bid,)).fetchall()
        return [_sozluk(s) for s in satirlar]

    # ------------------------------------------------------------------ CV sürümleri

    def cv_ekle(self, bid: int, *, dil: str, fotografli: bool, plan: dict, pdf_yolu: str, html_yolu: str,
                sayfa: int, cikarilan: list[str]) -> int:
        with self._baglanti() as b:
            son = b.execute("SELECT COALESCE(MAX(surum), 0) FROM cv_surumleri WHERE basvuru_id = ?", (bid,)).fetchone()[0]
            imlec = b.execute(
                "INSERT INTO cv_surumleri (basvuru_id, surum, dil, fotografli, plan_json, pdf_yolu, html_yolu, sayfa,"
                " cikarilan_json, olusturma) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (bid, son + 1, dil, int(fotografli), json.dumps(plan, ensure_ascii=False), pdf_yolu, html_yolu,
                 sayfa, json.dumps(cikarilan, ensure_ascii=False), simdi()),
            )
            return int(imlec.lastrowid)

    def sonraki_surum(self, bid: int) -> int:
        with self._baglanti() as b:
            return int(b.execute("SELECT COALESCE(MAX(surum), 0) FROM cv_surumleri WHERE basvuru_id = ?",
                                 (bid,)).fetchone()[0]) + 1

    def cv(self, cv_id: int) -> dict[str, Any] | None:
        with self._baglanti() as b:
            satir = b.execute("SELECT * FROM cv_surumleri WHERE id = ?", (cv_id,)).fetchone()
        return _sozluk(satir) if satir else None

    def cv_listesi(self, bid: int) -> list[dict[str, Any]]:
        with self._baglanti() as b:
            satirlar = b.execute("SELECT * FROM cv_surumleri WHERE basvuru_id = ? ORDER BY surum DESC", (bid,)).fetchall()
        return [_sozluk(s) for s in satirlar]

    # ------------------------------------------------------------------ başvuru anı

    def basvuruldu_isaretle(self, bid: int, cv_id: int, tarih: date) -> None:
        """Gönderilen CV ve yazıları kilitler. Sonradan düzenleme gönderileni değiştirmez."""
        kayit = self.basvuru(bid)
        cv = self.cv(cv_id)
        if not kayit or not cv or cv["basvuru_id"] != bid:
            raise ValueError("Bu başvuruya ait olmayan bir CV seçildi.")
        with self._baglanti() as b:
            b.execute(
                "UPDATE basvurular SET durum = 'basvuruldu', basvuru_tarihi = ?, gonderilen_cv_id = ?,"
                " gonderilen_on_yazi = ?, gonderilen_kisa_aciklama = ?, guncelleme = ? WHERE id = ?",
                (tarih.isoformat(), cv_id, kayit["on_yazi"], kayit["kisa_aciklama"], simdi(), bid),
            )
        self.olay_ekle(bid, "basvuruldu", f"Başvuruldu. Gönderilen CV: sürüm {cv['surum']}.",
                       tarih=f"{tarih.isoformat()}T{datetime.now():%H:%M:%S}")

    def durum_degistir(self, bid: int, yeni: str, not_: str = "") -> None:
        if yeni not in DURUMLAR:
            raise ValueError(f"Bilinmeyen durum: {yeni}")
        self.guncelle(bid, durum=yeni)
        aciklama = DURUMLAR[yeni][0] + (f". Not: {not_}" if not_ else "")
        self.olay_ekle(bid, yeni, aciklama)

    # ------------------------------------------------------------------ mailler

    def posta_ekle(self, bid: int, *, mesaj_id: str, tarih: str, kimden: str, konu: str, tur: str,
                   ozet: str) -> bool:
        """Yeni mail eklendiyse True. Aynı mail ikinci kez eklenmez."""
        with self._baglanti() as b:
            imlec = b.execute(
                "INSERT OR IGNORE INTO postalar (basvuru_id, mesaj_id, tarih, kimden, konu, tur, ozet, eklenme)"
                " VALUES (?,?,?,?,?,?,?,?)", (bid, mesaj_id, tarih, kimden, konu, tur, ozet, simdi()))
            return imlec.rowcount == 1

    def posta_kimlikleri(self) -> set[str]:
        with self._baglanti() as b:
            return {r[0] for r in b.execute("SELECT mesaj_id FROM postalar").fetchall()}

    def postalar(self, bid: int) -> list[dict[str, Any]]:
        with self._baglanti() as b:
            satirlar = b.execute("SELECT * FROM postalar WHERE basvuru_id = ? AND gizli = 0 ORDER BY tarih DESC",
                                 (bid,)).fetchall()
        return [_sozluk(s) for s in satirlar]

    def son_postalar(self) -> dict[int, dict[str, Any]]:
        """Her başvurunun en son gelen (gizlenmemiş) maili."""
        with self._baglanti() as b:
            satirlar = b.execute(
                "SELECT p.* FROM postalar p WHERE p.gizli = 0 AND p.tarih = (SELECT MAX(tarih) FROM postalar q"
                " WHERE q.basvuru_id = p.basvuru_id AND q.gizli = 0)").fetchall()
        return {s["basvuru_id"]: _sozluk(s) for s in satirlar}

    def posta_gizle(self, pid: int) -> int | None:
        with self._baglanti() as b:
            satir = b.execute("SELECT basvuru_id FROM postalar WHERE id = ?", (pid,)).fetchone()
            b.execute("UPDATE postalar SET gizli = 1 WHERE id = ?", (pid,))
        return satir["basvuru_id"] if satir else None

    # ------------------------------------------------------------------ küçük ayarlar

    def kv_yaz(self, ad: str, deger: str) -> None:
        with self._baglanti() as b:
            b.execute("INSERT INTO kv (ad, deger) VALUES (?, ?) ON CONFLICT(ad) DO UPDATE SET deger = excluded.deger",
                      (ad, deger))

    def kv_oku(self, ad: str) -> str | None:
        with self._baglanti() as b:
            satir = b.execute("SELECT deger FROM kv WHERE ad = ?", (ad,)).fetchone()
        return satir[0] if satir else None


def _sozluk(satir: sqlite3.Row) -> dict[str, Any]:
    d = dict(satir)
    for alan in ("analiz_json", "uyarilar_json", "form_json", "plan_json", "cikarilan_json"):
        if alan in d:
            d[alan.removesuffix("_json")] = json.loads(d[alan]) if d[alan] else None
    return d
