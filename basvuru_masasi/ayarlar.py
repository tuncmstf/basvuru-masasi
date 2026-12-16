"""Ayarlar: ortam değişkenlerinden ve proje kökündeki .env dosyasından okunur."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
ORNEK_PROFIL = KOK / "ornek" / "profil.yaml"


def _env_dosyasini_oku(yol: Path) -> None:
    """Basit .env okuyucu. Ortamda zaten olan değişkeni ezmez."""
    if not yol.is_file():
        return
    for satir in yol.read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        ad, deger = satir.split("=", 1)
        ad, deger = ad.strip(), deger.strip().strip('"').strip("'")
        if ad and ad not in os.environ:
            os.environ[ad] = deger


@dataclass(frozen=True)
class Ayarlar:
    veri_dizini: Path
    llm: str
    model: str
    efor: str
    claude_bin: str
    host: str
    port: int
    takip_gun: int
    cv_dili: str = "otomatik"  # otomatik (ilanın dili), tr ya da en

    @property
    def db_yolu(self) -> Path:
        return self.veri_dizini / "basvurular.db"

    @property
    def dosya_dizini(self) -> Path:
        return self.veri_dizini / "dosyalar"

    @property
    def profil_yolu(self) -> Path:
        """Kişisel profil veri/ altında durur. Yoksa örnek profil kullanılır."""
        kisisel = self.veri_dizini / "profil.yaml"
        return kisisel if kisisel.is_file() else ORNEK_PROFIL

    @property
    def ornek_profil_mi(self) -> bool:
        return self.profil_yolu == ORNEK_PROFIL


def yukle(veri_dizini: Path | None = None) -> Ayarlar:
    _env_dosyasini_oku(KOK / ".env")
    dizin = veri_dizini or Path(os.environ.get("BASVURU_VERI_DIZINI") or KOK / "veri")
    dizin.mkdir(parents=True, exist_ok=True)
    (dizin / "dosyalar").mkdir(exist_ok=True)
    return Ayarlar(
        veri_dizini=dizin,
        llm=os.environ.get("BASVURU_LLM", "otomatik").strip().lower(),
        model=os.environ.get("BASVURU_MODEL", "claude-opus-5-5").strip(),
        efor=os.environ.get("BASVURU_EFOR", "high").strip().lower(),
        claude_bin=os.environ.get("CLAUDE_BIN", "claude").strip(),
        host="127.0.0.1",  # yalnız bu bilgisayardan açılır
        port=int(os.environ.get("BASVURU_PORT", "8765")),
        takip_gun=int(os.environ.get("BASVURU_TAKIP_GUN", "10")),
        cv_dili=_cv_dili(os.environ.get("BASVURU_CV_DILI", "otomatik")),
    )


def _cv_dili(deger: str) -> str:
    deger = deger.strip().lower()
    return deger if deger in ("otomatik", "tr", "en") else "otomatik"
