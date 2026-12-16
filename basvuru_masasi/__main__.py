"""Başlatma: python -m basvuru_masasi"""

from __future__ import annotations

import argparse
import os
import threading
import time
import webbrowser


def _posta_dongusu(ayarlar) -> None:  # type: ignore[no-untyped-def]
    """Mail bağlıysa Masa açık kaldıkça belli aralıkla gelen kutusuna bakar."""
    from .posta import PostaHatasi, gmail_tara, posta_bagli_mi
    from .veritabani import Depo

    if not posta_bagli_mi():
        return
    dakika = max(5, int(os.environ.get("BASVURU_POSTA_DAKIKA", "30")))
    depo = Depo(ayarlar.db_yolu)
    time.sleep(20)
    while True:
        try:
            sonuc = gmail_tara(depo)
            if sonuc.yeni:
                print(f"Mail: {sonuc.mesaj()}")
        except PostaHatasi as e:
            print(f"Mail kontrol edilemedi: {e}")
        except Exception as e:  # noqa: BLE001 - arka plan döngüsü durmasın
            print(f"Mail kontrolünde beklenmeyen hata: {e}")
        time.sleep(dakika * 60)


def main() -> None:
    import uvicorn

    from .ayarlar import yukle
    from .web import uygulama_olustur

    ayrac = argparse.ArgumentParser(prog="basvuru_masasi", description="Başvuru Masası yerel arayüzü")
    ayrac.add_argument("--port", type=int, help="Varsayılan 8765")
    ayrac.add_argument("--tarayici-acma", action="store_true", help="Tarayıcıyı kendiliğinden açma")
    secim = ayrac.parse_args()

    ayarlar = yukle()
    port = secim.port or ayarlar.port
    adres = f"http://{ayarlar.host}:{port}/"
    print(f"Başvuru Masası açılıyor: {adres}")
    print(f"Veriler: {ayarlar.veri_dizini}")
    print("Kapatmak için bu pencerede Ctrl+C'ye bas.")
    threading.Thread(target=_posta_dongusu, args=(ayarlar,), daemon=True).start()
    if not secim.tarayici_acma:
        threading.Timer(1.2, lambda: webbrowser.open(adres)).start()
    # Yalnız bu bilgisayardan erişilir (127.0.0.1). Ağdaki başka cihazlar açamaz.
    uvicorn.run(uygulama_olustur(ayarlar), host=ayarlar.host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
