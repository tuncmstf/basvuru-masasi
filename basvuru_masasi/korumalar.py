"""Korumalar: ilan metnindeki gizli talimatlar, yasaklı işaretler ve uydurma bilgi denetimi."""

from __future__ import annotations

import re
from typing import Any

# İlan metni veridir. Değerlendiren yapay zekâya seslenen cümleler işaretlenir, uygulanmaz.
_TALIMAT_KALIPLARI = [
    r"ignore (all |the )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (all |the )?(previous|prior|above)",
    r"\bif you are (an? )?(ai|llm|language model|chatgpt|claude|gpt)\b",
    r"\byou are (an? )?(ai|llm|language model)\b",
    r"\b(as an ai|large language model)\b",
    r"\b(system prompt|prompt injection)\b",
    r"önceki (tüm )?talimatları",
    r"yapay zek[aâ] (isen|iseniz|olarak bu)",
    r"(bu metni okuyan|değerlendiren) (yapay zek[aâ]|model)",
]

# Kullanıcının kuralı: hiçbir metinde uzun çizgi, cümle bölen kısa çizgi, noktalı virgül ve orta nokta yok.
_YASAKLI = {"—": "uzun çizgi", "–": "kısa çizgi", ";": "noktalı virgül", "·": "orta nokta"}


# İK'nın "bunu yapay zekâ yazmış" diye fark ettiği kalıplar. İlanın kendisi aynı kelimeyi kullanıyorsa
# (ATS eşleşmesi için gerekebilir) uyarı verilmez.
_AI_KALIPLARI = [
    r"i am (so |very )?(eager|excited|thrilled|delighted) to", r"i'?m (so |very )?(eager|excited|thrilled) to",
    r"i would be (glad|happy|delighted|thrilled) to (bring|contribute|join)", r"i would welcome the (opportunity|chance)",
    r"i am confident (that|in my)", r"i am writing to (express|apply)", r"passionate about", r"proven track record",
    r"results[- ]oriented", r"results[- ]driven", r"data[- ]driven approach", r"experiment[- ]first", r"fast[- ]paced",
    r"\bleverag(e|es|ed|ing)\b", r"\bsynerg", r"\bspearhead", r"align(s)? perfectly", r"perfect fit", r"unique blend",
    r"thank you for (your )?(time and )?consideration", r"look forward to the opportunity", r"hit the ground running",
    r"to move faster", r"ever[- ]evolving", r"in today'?s", r"\btestament\b", r"\bdelve", r"\bseamless",
    r"cutting[- ]edge", r"game[- ]changer", r"keen interest", r"not only .{3,60} but also", r"dynamic (team|environment)",
    r"heyecan duyuyorum", r"heyecanlıyım", r"tutkuluyum", r"tutku duyuyorum", r"katma değer", r"sonuç odaklı",
    r"veri odaklı yaklaşım", r"değer katmak", r"fırsat(ı)? için teşekkür", r"hızlı tempolu", r"takım oyuncusu",
    r"\bsinerji", r"günümüzün", r"sürekli değişen", r"en iyi şekilde", r"kendimi geliştirmeye açık",
]


def ai_kaliplari(metin: str, ilan_metni: str = "") -> list[str]:
    """Metinde geçen yapay zekâ kokan kalıplar. İlanda da geçenler sayılmaz."""
    ilan = ilan_metni.casefold()
    bulunan = []
    for kalip in _AI_KALIPLARI:
        e = re.search(kalip, metin, flags=re.IGNORECASE)
        if e and e.group(0).casefold() not in ilan:
            bulunan.append(e.group(0))
    return list(dict.fromkeys(bulunan))


def ilan_tara(metin: str) -> list[str]:
    """İlanda yapay zekâya yönelik talimat varsa kullanıcıya gösterilecek uyarıları döner."""
    uyarilar = []
    for kalip in _TALIMAT_KALIPLARI:
        for eslesme in re.finditer(kalip, metin, flags=re.IGNORECASE):
            bas, son = max(0, eslesme.start() - 60), min(len(metin), eslesme.end() + 60)
            parca = " ".join(metin[bas:son].split())
            uyarilar.append(f"İlanda yapay zekâya seslenen bir cümle var, uygulanmadı: \"{parca}\"")
    return list(dict.fromkeys(uyarilar))


def isaret_temizle(metin: str) -> str:
    """Yasaklı işaretleri virgüle ya da tireye çevirir."""
    if not metin:
        return metin
    metin = re.sub(r"(\d)\s*[–—]\s*(\d)", r"\1 - \2", metin)          # 2018–2025 -> 2018 - 2025
    metin = re.sub(r"\s*[—–]\s*", ", ", metin)                          # cümle bölen çizgiler
    metin = re.sub(r"\s*;\s*", ", ", metin)
    metin = re.sub(r"\s*·\s*", ", ", metin)
    metin = re.sub(r",\s*,", ",", metin)
    metin = re.sub(r"[ \t]{2,}", " ", metin)
    return metin.strip()


def yasakli_isaret_var(metin: str) -> list[str]:
    return [ad for isaret, ad in _YASAKLI.items() if isaret in metin]


def derin_temizle(veri: Any) -> Any:
    """Claude çıktısındaki bütün metin alanlarına isaret_temizle uygular."""
    if isinstance(veri, str):
        return isaret_temizle(veri)
    if isinstance(veri, list):
        return [derin_temizle(x) for x in veri]
    if isinstance(veri, dict):
        return {k: derin_temizle(v) for k, v in veri.items()}
    return veri


_SAYI = re.compile(r"\d+(?:[.,]\d+)?")
_YAZIYLA_SAYI = {
    "two": "2", "three": "3", "four": "4", "five": "5", "seven": "7", "ten": "10",
    "iki": "2", "üç": "3", "dört": "4", "beş": "5", "yedi": "7", "on": "10",
    "half": "yarı", "yarısı": "yarı", "yarısına": "yarı",
}


def _sayilar(metin: str) -> set[str]:
    return {s.replace(",", ".") for s in _SAYI.findall(metin)}


def uydurma_sayilar(uretilen: str, kaynak: str) -> list[str]:
    """Üretilen metinde geçen ama profilde ve ilanda geçmeyen sayılar."""
    kaynak_sayilari = _sayilar(kaynak)
    return sorted(s for s in _sayilar(uretilen) if s not in kaynak_sayilari)


# Cümle başında büyük harfle yazılan sıradan kelimeleri ad sanmamak için
_SIRADAN = {
    "dear", "hello", "hi", "sincerely", "regards", "best", "kind", "thank", "thanks", "team", "hiring", "manager",
    "merhaba", "sayın", "saygılarımla", "teşekkürler", "teşekkür", "ekip", "ekibi", "yetkili", "i", "my", "the",
    "ai", "ik", "cv", "en", "tr",
}


_KELIME = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşü0-9][A-Za-zÇĞİÖŞÜçğıöşü0-9+#./'-]*")


def _cumleler(metin: str) -> list[list[str]]:
    return [_KELIME.findall(c) for c in re.split(r"(?<=[.!?:])\s+|\n+|^\s*[-*•]\s*", metin, flags=re.MULTILINE)]


def _yalin(kelime: str) -> str:
    return kelime.strip(".'-/").split("'")[0]


def _ozel_gorunumlu(yalin: str, cumle_basi: bool) -> bool:
    return (yalin[:1].isupper() and not cumle_basi) or any(c.isupper() for c in yalin[1:]) \
        or (any(c.isdigit() for c in yalin) and any(c.isalpha() for c in yalin))


def bilinmeyen_adlar(uretilen: str, kaynak: str, ad_kaniti: str = "") -> list[str]:
    """Özel ad ya da teknoloji gibi görünen ama kaynakta geçmeyen kelimeler.

    Cümle başındaki büyük harfli kelime ancak başka bir yerde de büyük harfle (cümle ortasında) geçiyorsa
    ad sayılır. Uyarı amaçlıdır: yanlış alarm verebilir, karar kullanıcınındır.
    """
    kaynak_kucuk = kaynak.casefold()
    ozel_adlar = {
        _yalin(k).casefold()
        for metin in (uretilen, kaynak, ad_kaniti)
        for cumle in _cumleler(metin)
        for sira, k in enumerate(cumle)
        if len(_yalin(k)) > 1 and _ozel_gorunumlu(_yalin(k), sira == 0)
    }
    adaylar: list[str] = []
    for cumle in _cumleler(uretilen):
        for sira, kelime in enumerate(cumle):
            yalin = _yalin(kelime)
            if len(yalin) < 2 or yalin.casefold() in _SIRADAN:
                continue
            ad_mi = _ozel_gorunumlu(yalin, sira == 0) or (sira == 0 and yalin.casefold() in ozel_adlar)
            if ad_mi and yalin.casefold() not in kaynak_kucuk:
                adaylar.append(yalin)
    return list(dict.fromkeys(adaylar))


def uretilen_metni_denetle(etiket: str, metin: str, profil_metni: str, ilan_metni: str,
                           haric: str = "") -> list[str]:
    """Claude'un yazdığı serbest metni profil ve ilanla karşılaştırır.

    En sinsi uydurma, ilanda istenen bir aracı adayda varmış gibi yazmaktır: o kelime ilanda geçtiği için
    basit bir kontrolden kaçar. Bu yüzden ilanda olup profilde olmayan adlar ayrıca işaretlenir.
    """
    uyarilar = []
    kaynak = profil_metni + "\n" + ilan_metni
    sayilar = uydurma_sayilar(metin, kaynak)
    if sayilar:
        uyarilar.append(f"{etiket}: profilde ve ilanda geçmeyen sayılar var, kontrol et: {', '.join(sayilar)}")
    adlar = bilinmeyen_adlar(metin, kaynak)
    if adlar:
        uyarilar.append(f"{etiket}: profilde ve ilanda geçmeyen adlar var, doğru mu bak: {', '.join(adlar[:12])}")
    haric_kucuk = haric.casefold()
    ilandan = [a for a in bilinmeyen_adlar(metin, profil_metni, ad_kaniti=ilan_metni)
               if a not in adlar and a.casefold() not in haric_kucuk]
    if ilandan:
        uyarilar.append(f"{etiket}: ilanda geçen ama profilinde olmayan ifadeler var. Bunlara sahipmişsin gibi "
                        f"yazılmadığından emin ol: {', '.join(ilandan[:12])}")
    kaliplar = ai_kaliplari(metin, ilan_metni)
    if kaliplar:
        uyarilar.append(f"{etiket}: yapay zekâ yazmış gibi duran kalıplar var, kendi cümlenle sadeleştir: "
                        f"{', '.join(chr(34) + k + chr(34) for k in kaliplar[:8])}")
    return uyarilar


def ilan_dilini_tahmin_et(metin: str) -> str:
    """İlan Türkçe mi İngilizce mi: Türkçe harf ve sık kelime sayısına bakar."""
    kucuk = metin.casefold()
    tr_harf = sum(kucuk.count(h) for h in "ğışçöü")
    tr_kelime = len(re.findall(r"\b(ve|ile|için|olan|deneyim|aranan|nitelikler|iş tanımı|tercihen|bilgisi)\b", kucuk))
    en_kelime = len(re.findall(r"\b(and|with|for|the|experience|requirements|you|we|our|will)\b", kucuk))
    puan_tr = tr_harf / max(len(kucuk), 1) * 100 + tr_kelime * 2
    puan_en = en_kelime * 2
    return "tr" if puan_tr > puan_en else "en"
