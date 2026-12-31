// Pure helpers shared by the content script (browser) and node tests.
(function (root) {
  const listingIdFromUrl = (url) => {
    const m = /\/listing\/(\d{1,15})(?:[/?#]|$)/.exec(url);
    return m ? Number(m[1]) : null;
  };
  const shopFromUrl = (url) => {
    const m = /\/shop\/([A-Za-z0-9]{1,40})(?:[/?#]|$)/.exec(url);
    return m ? m[1] : null;
  };
  const listingIdsFromHrefs = (hrefs, cap = 100) => {
    const seen = [];
    for (const h of hrefs) {
      const id = listingIdFromUrl(h || "");
      if (id && !seen.includes(id)) seen.push(id);
      if (seen.length >= cap) break;
    }
    return seen;
  };
  const fmtMoney = (n) => (n == null ? "–" : "$" + Math.round(n).toLocaleString("en-US"));
  const fmtAge = (days) => (days >= 365 ? (days / 365).toFixed(1) + "y" : days + "d");
  const pace = (r) => (r.est_sales_month_recent > 0 ? r.est_sales_month_recent : r.est_sales_month);
  const badgeText = (r) => {
    const s = pace(r);
    const sales = s < 1 ? "<1" : "~" + Math.round(s);
    return `${sales} sales/mo est · ${fmtAge(r.age_days)}`;
  };
  // Only a down engine is worth retrying; Etsy/API errors must not loop on every DOM mutation.
  const shouldRetry = (r) => !!r && r.error === "offline";
  const nextIds = (ids, done, inflight, cap = 48) => ids.filter((i) => !done.has(i) && !inflight.has(i)).slice(0, cap);
  const api = { nextIds, pace, shouldRetry, listingIdFromUrl, shopFromUrl, listingIdsFromHrefs, fmtMoney, fmtAge, badgeText };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.IntelLib = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
