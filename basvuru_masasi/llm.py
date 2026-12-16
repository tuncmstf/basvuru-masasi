"""Claude bağlantısı.

İki yol var:
- api: Anthropic Python SDK. Kimlik: ANTHROPIC_API_KEY ya da `ant auth login` girişi.
- cli: bilgisayardaki Claude Code (`claude -p`). Kendi Claude girişinle çalışır, API anahtarı gerekmez.

İkisi de JSON şemasına uyan tek bir yanıt döner. Çağıran yer şemayı pydantic ile yeniden doğrular.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Protocol

from .ayarlar import Ayarlar

IS_WINDOWS = sys.platform.startswith("win")


class LLMHatasi(RuntimeError):
    """Kullanıcıya olduğu gibi gösterilebilecek, Türkçe hata."""


class Calistirici(Protocol):
    ad: str

    def json_uret(self, sistem: str, istem: str, sema: dict[str, Any]) -> dict[str, Any]: ...


# ---------------------------------------------------------------------- Anthropic API


class ApiCalistirici:
    ad = "Anthropic API"

    def __init__(self, model: str, efor: str) -> None:
        import anthropic

        self._anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model
        self.efor = efor

    def json_uret(self, sistem: str, istem: str, sema: dict[str, Any]) -> dict[str, Any]:
        anthropic = self._anthropic
        try:
            # Uzun çıktı olabileceği için akış (stream) kullanılır, sonunda tam mesaj alınır.
            # Güvenlik sınıflandırıcısı reddederse istek sunucu tarafında yedek modelle yeniden çalışır.
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=64000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=sistem,
                messages=[{"role": "user", "content": istem}],
                output_config={"effort": self.efor, "format": {"type": "json_schema", "schema": sema}},
            ) as akis:
                yanit = akis.get_final_message()
        except anthropic.AuthenticationError as e:
            raise LLMHatasi("Claude API girişi geçersiz. `ant auth login` ile giriş yap ya da "
                            "ANTHROPIC_API_KEY değerini kontrol et.") from e
        except anthropic.PermissionDeniedError as e:
            raise LLMHatasi("Bu API hesabının bu modeli kullanma izni yok.") from e
        except anthropic.NotFoundError as e:
            raise LLMHatasi(f"Model bulunamadı: {self.model}. BASVURU_MODEL ayarını kontrol et.") from e
        except anthropic.RateLimitError as e:
            raise LLMHatasi("Claude API kullanım sınırına takıldı. Biraz sonra yeniden dene.") from e
        except anthropic.BadRequestError as e:
            raise LLMHatasi(f"Claude isteği kabul etmedi: {e.message}") from e
        except anthropic.APIStatusError as e:
            raise LLMHatasi(f"Claude API hatası ({e.status_code}). Biraz sonra yeniden dene.") from e
        except anthropic.APIConnectionError as e:
            raise LLMHatasi("Claude API'ye bağlanılamadı. İnternet bağlantını kontrol et.") from e

        if yanit.stop_reason == "refusal":
            raise LLMHatasi("Claude bu ilanı işlemeyi reddetti. İlan metninde olağan dışı bir şey olabilir.")
        if yanit.stop_reason == "max_tokens":
            raise LLMHatasi("Claude'un yanıtı yarıda kesildi. İlan çok uzun olabilir, yeniden dene.")
        metin = next((b.text for b in yanit.content if b.type == "text"), "")
        try:
            return json.loads(metin)
        except json.JSONDecodeError as e:
            raise LLMHatasi("Claude'un yanıtı okunamadı (JSON değil).") from e


# ---------------------------------------------------------------------- Claude Code CLI

_ENV_TUT = ("PATH", "HOME", "LANG", "TMPDIR", "TEMP", "TMP", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY",
            "USERPROFILE", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "APPDATA", "LOCALAPPDATA",
            "HOMEDRIVE", "HOMEPATH", "PROGRAMDATA", "PROGRAMFILES", "USERNAME", "CLAUDE_CONFIG_DIR",
            "CLAUDE_CODE_GIT_BASH_PATH")


def claude_komutu(ad: str) -> list[str] | None:
    """Claude Code'un çalıştırılabilir yolunu bulur.

    Windows'ta npm .cmd kabuğu cmd.exe üzerinden çalışır, uzun ve özel karakterli argümanları bozar.
    Bu yüzden kabuğun içindeki .exe ya da node + .js doğrudan çağrılır.
    """
    yol = shutil.which(ad) or (ad if os.path.isfile(ad) else None)
    if not yol:
        return None
    if IS_WINDOWS and yol.lower().endswith((".cmd", ".bat")):
        try:
            metin = Path(yol).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return [yol]
        exe = re.search(r'"%dp0%\\([^"]+?\.exe)"', metin, re.IGNORECASE)
        if exe and os.path.isfile(os.path.join(os.path.dirname(yol), exe.group(1))):
            return [os.path.join(os.path.dirname(yol), exe.group(1))]
        js = re.search(r'"%dp0%\\([^"]+?\.js)"', metin, re.IGNORECASE)
        node = shutil.which("node")
        if js and node and os.path.isfile(os.path.join(os.path.dirname(yol), js.group(1))):
            return [node, os.path.join(os.path.dirname(yol), js.group(1))]
    return [yol]


class CliCalistirici:
    ad = "Claude Code"

    def __init__(self, komut: list[str], model: str, efor: str, zaman_asimi: int = 900) -> None:
        self.komut = komut
        self.model = model
        self.efor = efor
        self.zaman_asimi = zaman_asimi

    def json_uret(self, sistem: str, istem: str, sema: dict[str, Any]) -> dict[str, Any]:
        cmd = self.komut + [
            "-p",
            "--output-format", "json",
            "--model", self.model,
            "--effort", self.efor,
            "--json-schema", json.dumps(sema, ensure_ascii=False),
            "--system-prompt", sistem,
            "--tools", "",
            "--max-turns", "4",
            "--no-session-persistence",
            "--setting-sources", "",
            "--strict-mcp-config",
            "--safe-mode",
        ]
        ortam = {k: os.environ[k] for k in _ENV_TUT if os.environ.get(k)}
        ortam["DISABLE_AUTOUPDATER"] = "1"
        ortam["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        # Boş bir klasörde çalışır: projedeki dosyalar ya da CLAUDE.md istemin içine karışmaz.
        with tempfile.TemporaryDirectory(prefix="basvuru-") as klasor:
            try:
                sonuc = subprocess.run(cmd, input=istem, capture_output=True, text=True, encoding="utf-8",
                                       errors="replace", cwd=klasor, env=ortam, timeout=self.zaman_asimi)
            except subprocess.TimeoutExpired as e:
                raise LLMHatasi("Claude Code zamanında yanıt vermedi. Yeniden dene.") from e
        cikti = (sonuc.stdout or "").strip()
        try:
            veri = json.loads(cikti.splitlines()[-1]) if cikti else {}
        except json.JSONDecodeError:
            veri = {}
        if sonuc.returncode != 0 or veri.get("is_error"):
            ayrinti = (veri.get("result") or sonuc.stderr or cikti or "").strip()[:400]
            if re.search(r"log ?in|auth|credential", ayrinti, re.IGNORECASE):
                raise LLMHatasi("Claude Code'a giriş yapılmamış görünüyor. Bir terminalde `claude` yazıp giriş yap.")
            raise LLMHatasi(f"Claude Code hata verdi: {ayrinti or 'ayrıntı yok'}")
        if isinstance(veri.get("structured_output"), dict):
            return veri["structured_output"]
        sonuc_metni = veri.get("result") or ""
        eslesme = re.search(r"\{.*\}", sonuc_metni, re.DOTALL)
        if eslesme:
            try:
                return json.loads(eslesme.group(0))
            except json.JSONDecodeError:
                pass
        raise LLMHatasi("Claude Code'un yanıtı okunamadı (beklenen JSON gelmedi).")


# ---------------------------------------------------------------------- testler için


class SahteCalistirici:
    ad = "Sahte (test)"

    def __init__(self, yanit: dict[str, Any]) -> None:
        self.yanit = yanit
        self.son_istem = ""

    def json_uret(self, sistem: str, istem: str, sema: dict[str, Any]) -> dict[str, Any]:
        self.son_istem = istem
        return json.loads(json.dumps(self.yanit))


# ---------------------------------------------------------------------- seçim


def _api_kimligi_var() -> bool:
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    profil_dizini = Path.home() / ".config" / "anthropic"
    return profil_dizini.is_dir() and any(profil_dizini.iterdir())


def calistirici_sec(ayarlar: Ayarlar) -> Calistirici:
    secim = ayarlar.llm
    if secim in ("api", "otomatik") and (secim == "api" or _api_kimligi_var()):
        return ApiCalistirici(ayarlar.model, ayarlar.efor)
    if secim in ("cli", "otomatik"):
        komut = claude_komutu(ayarlar.claude_bin)
        if komut:
            return CliCalistirici(komut, ayarlar.model, ayarlar.efor)
        if secim == "cli":
            raise LLMHatasi("Claude Code bulunamadı. Kur ya da BASVURU_LLM=api kullan.")
    raise LLMHatasi("Claude bağlantısı yok. `ant auth login` ile giriş yap, ANTHROPIC_API_KEY ayarla "
                    "ya da Claude Code'u kurup giriş yap.")


def baglanti_durumu(ayarlar: Ayarlar) -> str:
    """Arayüzde gösterilecek tek cümle."""
    try:
        return (f"Hazırlık {calistirici_sec(ayarlar).ad} ile yapılır ({ayarlar.model}). "
                "Giriş düşmüşse ilk hazırlıkta söylenir.")
    except LLMHatasi as e:
        return str(e)
