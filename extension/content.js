// Renders estimates on Etsy pages. Builds DOM with textContent only (API data is untrusted).
(() => {
  const L = globalThis.IntelLib;
  // After the extension is reloaded, this old copy of the script loses its connection: stop quietly.
  let dead = false;
  const ask = (path) => new Promise((res) => {
    if (dead || !chrome.runtime?.id) { dead = true; return res({ error: "reloaded" }); }
    try {
      chrome.runtime.sendMessage({ path }, (r) => res(chrome.runtime.lastError ? { error: "reloaded" } : r));
    } catch (e) {
      dead = true;
      res({ error: "reloaded" });
    }
  });

  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = String(text);
    return e;
  };

  const ERRORS = {
    offline: "Engine not running. In Terminal: cd ~/Desktop/Folders/Etsy && .venv/bin/python -m intel serve",
    "no-token": "Paste the token in the extension Options (python -m intel token).",
    "bad-token": "Token rejected. Re-copy it from: python -m intel token",
    reloaded: "Extension was updated: refresh this page.",
  };

  function panel(title, rows, note) {
    document.querySelector(".ul-intel-panel")?.remove();
    const p = el("div", "ul-intel-panel");
    const x = el("button", "ul-x", "×");
    x.onclick = () => p.remove();
    p.append(x, el("h3", null, title));
    const t = el("table");
    for (const [k, v] of rows) {
      const tr = el("tr");
      tr.append(el("td", null, k), el("td", null, v));
      t.append(tr);
    }
    p.append(t);
    if (note) p.append(el("div", "ul-note", note));
    document.body.append(p);
  }

  const errPanel = (r) => panel("UntitledLedger Intel", [], ERRORS[r?.error] || `Error: ${r?.error || "unknown"}`);

  async function listingPage(id) {
    const r = await ask(`/listing/${id}`);
    if (!r || r.error) return errPanel(r);
    const pct = r.discount_pct ?? Math.round(100 * (1 - r.sale_price / r.price));
    const price = r.sale_price != null ? `${r.sale_price} ${r.currency} (${pct}% off ${r.price})` : `${r.price} ${r.currency}`;
    const n = (v) => (v == null ? "–" : v < 1 ? "<1" : Math.round(v));
    panel("Listing (estimates)", [
      ["Est sales / month (last 30 days)", n(r.est_sales_month_recent)],
      ["Est revenue / month, 30-day pace (USD)", L.fmtMoney(r.est_revenue_usd_month_recent)],
      ["Est sales / month (lifetime avg)", n(r.est_sales_month)],
      ["Est revenue / month, lifetime avg (USD)", L.fmtMoney(r.est_revenue_usd_month)],
      ["Price now", price],
      ["Age", L.fmtAge(r.age_days)],
      ["Reviews", r.reviews ?? "tracked"],
      ["Views / favourites", `${r.views ?? "–"} / ${r.favs ?? "–"}`],
      ["Est lifetime sales", r.est_lifetime_sales ?? "–"],
      ["Photos / video", `${r.images ?? "–"} / ${r.has_video ? "yes" : "no"}`],
      ["Shop", `${r.shop_name ?? "–"} (${(r.shop_lifetime_sales ?? 0).toLocaleString("en-US")} sales)`],
      ["Tags", (r.tags || []).join(", ")],
    ], `Basis: ${r.basis}. Estimates, not Etsy data. Revenue uses the current sale price.`);
  }

  async function shopPage(name) {
    const r = await ask(`/shop/${name}`);
    if (!r || r.error) return errPanel(r);
    const rows = [
      ["Lifetime sales (exact)", (r.lifetime_sales ?? 0).toLocaleString("en-US")],
      ["Reviews", (r.reviews ?? 0).toLocaleString("en-US")],
      ["Sales per review", r.sales_per_review],
      ["Listings", r.listing_count],
    ];
    if (r.tracked) {
      rows.push(["Est sales / month", Math.round(r.monthly_sales_est)], ["Est revenue / month (USD)", L.fmtMoney(r.revenue_est_usd_month)]);
      for (const t of r.top || []) rows.push([t.title.slice(0, 34), L.fmtMoney(t.revenue_est_usd_month) + "/mo"]);
    } else {
      rows.push(
        ["Est sales / month (30-day pace)", (r.est_sales_month ?? 0).toLocaleString("en-US")],
        ["Est revenue / month (USD)", L.fmtMoney(r.est_revenue_usd_month)],
        ["Median sale price (USD)", L.fmtMoney(r.median_realised_price_usd)],
        ["Lifetime avg sales / month", r.lifetime_avg_sales_month],
        ["Rating", r.rating ?? "–"],
        ["Shop age", `${r.shop_age_months} months`],
      );
    }
    panel(`${r.shop} ${r.tracked ? "(tracked)" : ""}`, rows, r.note || "Estimates labelled est. Exact = Etsy's own counter.");
  }

  // Badges: one request at a time; keep asking while the server reports ids still pending (per-request cap).
  const done = new Set();
  const inflight = new Set();
  let busy = false;

  function place(results) {
    const byId = new Map(results.map((x) => [x.listing_id, x]));
    for (const a of document.querySelectorAll('a[href*="/listing/"]')) {
      const x = byId.get(L.listingIdFromUrl(a.href));
      const card = a.closest("[data-listing-id]") || a.closest("li") || a.parentElement;
      if (!x || !card || card.querySelector(".ul-intel-badge")) continue;
      const b = el("div", "ul-intel-badge", L.badgeText(x));
      b.dataset.listingId = x.listing_id;
      card.append(b);
    }
  }

  async function badges() {
    if (busy) return;
    busy = true;
    try {
      for (;;) {
        const ids = L.nextIds(L.listingIdsFromHrefs([...document.querySelectorAll('a[href*="/listing/"]')].map((a) => a.href), 300), done, inflight);
        if (!ids.length) break;
        ids.forEach((i) => inflight.add(i));
        const r = await ask(`/listings?ids=${ids.join(",")}`);
        ids.forEach((i) => inflight.delete(i));
        if (!r || r.error) {
          if (!L.shouldRetry(r)) ids.forEach((i) => done.add(i)); // give up on these for this page view
          break;
        }
        place(r.results);
        const pending = new Set(r.pending || []);
        ids.filter((i) => !pending.has(i)).forEach((i) => done.add(i));
        if (!pending.size) continue;
      }
    } finally {
      busy = false;
    }
  }

  const url = location.href;
  const lid = L.listingIdFromUrl(url);
  const shop = L.shopFromUrl(url);
  if (lid && location.pathname.includes("/listing/")) listingPage(lid);
  else if (shop) shopPage(shop);
  // Every page: search, shop grids (incl. sort/category changes), and "more from this shop" on listing pages.
  badges();
  let t;
  const obs = new MutationObserver((muts) => {
    if (dead) return obs.disconnect();
    if (muts.every((m) => [...m.addedNodes].every((n) => n.classList?.contains("ul-intel-badge")))) return; // our own badges
    clearTimeout(t); t = setTimeout(badges, 800);
  });
  obs.observe(document.body, { childList: true, subtree: true });
})();
