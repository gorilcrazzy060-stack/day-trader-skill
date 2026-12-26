/* v0.23 — Canlı terminal efektleri (yalnızca görsel; veri ve karar mantığına dokunmaz). */
(() => {
  "use strict";
  const KEY = "gat_fx";
  const store = { get() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }, set(v) { try { localStorage.setItem(KEY, v); } catch (e) { /* yok say */ } } };
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let on = store.get() !== "off" && !reduce;
  const $ = (s) => document.querySelector(s);
  const apply = () => { document.body.classList.toggle("fx-on", on); const b = $("#fx-tog"); if (b) b.classList.toggle("off", !on); };

  // arka plan katmanları
  const bg = document.createElement("div"); bg.className = "fx-bg"; bg.setAttribute("aria-hidden", "true");
  const sc = document.createElement("div"); sc.className = "fx-scan"; sc.setAttribute("aria-hidden", "true");
  document.body.prepend(bg); document.body.append(sc);

  // açılış ekranı (oturum başına bir kez).
  const bootOnce = () => {
    let seen = false; try { seen = sessionStorage.getItem("gat_boot") === "1"; sessionStorage.setItem("gat_boot", "1"); } catch (e) { /* yok say */ }
    if (seen || !on) return;
    const el = document.createElement("div"); el.id = "fx-boot";
    el.innerHTML = `<img src="goril-mini.jpg" alt="" width="132" height="132"><b>CRAZZYGORİLLA</b>`; document.body.append(el);
    setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 350); }, 650);
  };

  // üst çubukta küçük durum rozeti (altta başka yüzen çubuklar olduğu için orada yer açmıyoruz)
  const dm = { v: "…" };
  const chipTxt = () => `<i></i><b class="ok">CANLI</b> · SANAL · veri: <b>${dm.v}</b> · 100 ajan`;
  fetch("/v1/terminal/health").then((r) => r.json()).then((h) => { dm.v = String(h.data_mode || "?").toUpperCase(); const c = $("#fx-chip"); if (c) c.innerHTML = chipTxt(); }).catch(() => { dm.v = "okunamadı"; });

  // açma/kapama düğmesi
  const addTog = () => {
    const top = $("#top-badges"); if (!top || $("#fx-tog")) return;
    const b = document.createElement("button"); b.id = "fx-tog"; b.className = "icon-btn fx-tog"; b.title = "Görsel efektleri aç/kapat"; b.setAttribute("aria-label", "Görsel efektleri aç/kapat"); b.textContent = "✦";
    b.onclick = () => { on = !on; store.set(on ? "on" : "off"); apply(); }; top.after(b); const c = document.createElement("span"); c.id = "fx-chip"; c.className = "fx-chip"; c.innerHTML = chipTxt(); b.after(c); apply();
  };

  // fiyat yanıp sönmesi: [data-px] değeri önceki sayıdan farklıysa yeşil/kırmızı parlar
  const last = new Map(), seen = new Set();
  const num = (t) => { const n = parseFloat(String(t).replace(/\./g, "").replace(",", ".").replace(/[^\d.\-]/g, "")); return isFinite(n) ? n : null; };
  let queued = false;
  const scan = () => {
    queued = false; if (!on) return;
    document.querySelectorAll("[data-px]").forEach((el) => {
      const k = el.dataset.px, v = num(el.textContent); if (v === null) return;
      const p = last.get(k); last.set(k, v);
      if (p !== undefined && p !== v) { el.classList.remove("fx-up", "fx-down"); void el.offsetWidth; el.classList.add(v > p ? "fx-up" : "fx-down"); }
    });
    // yeni gelen akış mesajları kayarak girer (aynı metin ikinci kez animasyon almaz)
    document.querySelectorAll(".dk-msg2,.nl-msg,.msg,.fl-msg").forEach((el) => {
      const t = el.textContent.trim().slice(0, 140); if (!t || seen.has(t)) return; seen.add(t); if (seen.size > 800) seen.clear(); el.classList.add("fx-in");
    });
  };
  const sched = () => { if (!queued) { queued = true; requestAnimationFrame(scan); } };
  const main = $("#main");
  if (main) new MutationObserver(sched).observe(main, { childList: true, subtree: true, characterData: true });

  // sayfa geçişi
  addEventListener("hashchange", () => { const m = $("#main"); if (!m || !on) return; m.classList.remove("fx-page"); void m.offsetWidth; m.classList.add("fx-page"); setTimeout(() => m.classList.remove("fx-page"), 700); });

  // giriş yapılınca (uygulama görünür olunca) başlat
  const start = () => { addTog(); apply(); bootOnce(); };
  const app = $("#app");
  if (app && !app.classList.contains("hidden")) start();
  else if (app) { const mo = new MutationObserver(() => { if (!app.classList.contains("hidden")) { mo.disconnect(); start(); } }); mo.observe(app, { attributes: true, attributeFilter: ["class"] }); }
  apply();
})();
