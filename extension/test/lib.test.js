const test = require("node:test");
const assert = require("node:assert");
const lib = require("../lib.js");

test("listingIdFromUrl", () => {
  assert.strictEqual(lib.listingIdFromUrl("https://www.etsy.com/listing/1807934295/ultimate-annual-budget?ref=x"), 1807934295);
  assert.strictEqual(lib.listingIdFromUrl("https://www.etsy.com/nz/listing/42/foo"), 42);
  assert.strictEqual(lib.listingIdFromUrl("https://www.etsy.com/shop/Foo"), null);
});

test("shopFromUrl", () => {
  assert.strictEqual(lib.shopFromUrl("https://www.etsy.com/shop/ShopOne?ref=hdr"), "ShopOne");
  assert.strictEqual(lib.shopFromUrl("https://www.etsy.com/nz/shop/ShopTwo"), "ShopTwo");
  assert.strictEqual(lib.shopFromUrl("https://www.etsy.com/listing/1/x"), null);
});

test("listingIdsFromHrefs dedupes, keeps order, caps at 100", () => {
  const hrefs = ["/listing/5/a", "https://www.etsy.com/listing/7/b", "/listing/5/a?x", "/shop/Z"];
  assert.deepStrictEqual(lib.listingIdsFromHrefs(hrefs), [5, 7]);
  const many = Array.from({ length: 150 }, (_, i) => `/listing/${i + 1}/x`);
  assert.strictEqual(lib.listingIdsFromHrefs(many).length, 100);
});

test("fmtMoney and badgeText", () => {
  assert.strictEqual(lib.fmtMoney(1234.5), "$1,235");
  assert.strictEqual(lib.fmtMoney(null), "–");
  assert.strictEqual(lib.badgeText({ est_sales_month: 12.4, age_days: 400 }), "~12 sales/mo est · 1.1y");
  assert.strictEqual(lib.badgeText({ est_sales_month: 0.2, age_days: 20 }), "<1 sales/mo est · 20d");
});

test("shouldRetry only for offline", () => {
  assert.strictEqual(lib.shouldRetry({ error: "offline" }), true);
  assert.strictEqual(lib.shouldRetry({ error: "EtsyError" }), false);
  assert.strictEqual(lib.shouldRetry(undefined), false);
});

test("badgeText prefers the 30-day pace when present", () => {
  assert.strictEqual(lib.badgeText({ est_sales_month_recent: 45.2, est_sales_month: 10, age_days: 400 }), "~45 sales/mo est · 1.1y");
  assert.strictEqual(lib.badgeText({ est_sales_month_recent: 0, est_sales_month: 10, age_days: 400 }), "~10 sales/mo est · 1.1y");
});

test("nextIds: skips done and in-flight, caps batch", () => {
  const done = new Set([1, 2]);
  const inflight = new Set([3]);
  assert.deepStrictEqual(lib.nextIds([1, 2, 3, 4, 5, 6], done, inflight, 2), [4, 5]);
});
