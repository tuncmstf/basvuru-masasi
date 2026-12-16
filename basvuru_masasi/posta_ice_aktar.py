"""Gmail bağlantısından gelen mailleri Masa'ya aktarır.

    python -m basvuru_masasi.posta_ice_aktar --sorgu      Gmail'de aranacak sorguyu yazar
    python -m basvuru_masasi.posta_ice_aktar mailler.json  Mailleri eşleştirip başvurulara ekler

mailler.json: [{"id": "...", "tarih": "...", "kimden": "Ad <adres>", "konu": "...", "metin": "..."}]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .ayarlar import yukle
from .posta import gmail_sorgusu, ice_aktar
from .veritabani import Depo


def main() -> None:
    ayrac = argparse.ArgumentParser(prog="posta_ice_aktar")
    ayrac.add_argument("dosya", nargs="?", help="Mailleri içeren JSON dosyası")
    ayrac.add_argument("--sorgu", action="store_true", help="Gmail arama sorgusunu yaz")
    secim = ayrac.parse_args()
    depo = Depo(yukle().db_yolu)
    if secim.sorgu:
        print(gmail_sorgusu(depo))
        return
    if not secim.dosya:
        ayrac.error("JSON dosyası ya da --sorgu gerekli")
    kayitlar = json.loads(Path(secim.dosya).read_text(encoding="utf-8"))
    sonuc = ice_aktar(depo, kayitlar)
    print(sonuc.mesaj())
    for satir in sonuc.eklenenler:
        print("  +", satir)
    for satir in sonuc.guncellenen:
        print("  durum:", satir)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    main()
