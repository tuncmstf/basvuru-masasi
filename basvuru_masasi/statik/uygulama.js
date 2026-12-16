// Başvuru Masası: küçük yardımcılar (kopyala, onay, durum izleme)
(function () {
  "use strict";

  // Kopyala düğmeleri: data-kopyala="hedef-id"
  document.querySelectorAll("[data-kopyala]").forEach(function (dugme) {
    dugme.addEventListener("click", function () {
      var hedef = document.getElementById(dugme.getAttribute("data-kopyala"));
      if (!hedef) return;
      var metin = "value" in hedef && hedef.tagName !== "DIV" ? hedef.value : hedef.innerText;
      var eski = dugme.textContent;
      var bitti = function (yazi) {
        dugme.textContent = yazi;
        setTimeout(function () { dugme.textContent = eski; }, 1600);
      };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(metin).then(function () { bitti("Kopyalandı"); }, function () { bitti("Kopyalanamadı"); });
      } else {
        var gecici = document.createElement("textarea");
        gecici.value = metin;
        document.body.appendChild(gecici);
        gecici.select();
        try { document.execCommand("copy"); bitti("Kopyalandı"); } catch (e) { bitti("Kopyalanamadı"); }
        document.body.removeChild(gecici);
      }
    });
  });

  // Silme gibi geri alınamayan işler için onay: data-onay="soru"
  document.querySelectorAll("form[data-onay]").forEach(function (form) {
    form.addEventListener("submit", function (olay) {
      if (!window.confirm(form.getAttribute("data-onay"))) olay.preventDefault();
    });
  });

  // Uzun süren gönderimlerde düğmeyi kilitle (iki kez basılmasın)
  document.querySelectorAll("form[data-gonderince-kilitle]").forEach(function (form) {
    form.addEventListener("submit", function () {
      form.querySelectorAll("button[type=submit]").forEach(function (d) {
        d.disabled = true;
        if (d.dataset.beklemeYazisi) d.textContent = d.dataset.beklemeYazisi;
      });
    });
  });

  // Satıra tıklayınca başvuruyu aç
  document.querySelectorAll("tr[data-href]").forEach(function (satir) {
    satir.addEventListener("click", function (olay) {
      if (olay.target.closest("a, button, input, select, textarea")) return;
      window.location.href = satir.getAttribute("data-href");
    });
  });

  // Ön yazının kelime sayısı
  document.querySelectorAll("[data-kelime-say]").forEach(function (yer) {
    var alan = document.getElementById(yer.getAttribute("data-kelime-say"));
    if (!alan) return;
    var guncelle = function () {
      var n = alan.value.trim() ? alan.value.trim().split(/\s+/).length : 0;
      yer.textContent = "(" + n + " kelime)";
    };
    alan.addEventListener("input", guncelle);
    guncelle();
  });

  // Hazırlanırken durumu izle, bitince sayfayı yenile
  var izlenen = document.querySelector("[data-durum-izle]");
  if (izlenen) {
    var bid = izlenen.getAttribute("data-durum-izle");
    var adim = document.getElementById("is-adimi");
    var sor = function () {
      fetch("/api/basvuru/" + bid + "/durum", { cache: "no-store" })
        .then(function (r) { return r.json(); })
        .then(function (v) {
          if (v.durum !== "hazirlaniyor") { window.location.reload(); return; }
          if (adim && v.is_adimi) adim.textContent = v.is_adimi;
          setTimeout(sor, 2500);
        })
        .catch(function () { setTimeout(sor, 5000); });
    };
    setTimeout(sor, 2500);
  }
})();
