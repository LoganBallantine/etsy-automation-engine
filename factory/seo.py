"""SEO pack from research data (v2).
Tags: ranked by what WINNING listings use (each listing weighted by its estimated sales), boosted by the
Google Trends 12-month trend, filtered to phrases that describe this product. Title: clear, but filled toward 140
characters with the top phrases. Description: the winners' structure, US English; /etsy-build runs humanizer."""
import json
import os
import statistics

from factory.lint import spelling_violations

TAGS, TAG_MAX, TITLE_MAX = 13, 20, 140
SALE = os.getenv("SALE_LABEL", "40% off storewide")


def _norm(t: str) -> str:
    return " ".join(str(t).lower().replace("&", "and").split())


def _relevant(product, t: str) -> bool:
    core = getattr(product, "TAG_CORE", None)
    blocked = any(w in t for w in getattr(product, "TAG_EXCLUDE", ()))
    return (not core or any(c in t for c in core)) and not blocked and not spelling_violations(t) and len(t) <= TAG_MAX


def _listing_weight(conn, row) -> float:
    """Estimated monthly sales from the engine's daily cache when we have it; else favorites per day of age."""
    hit = conn.execute("SELECT json FROM quick_cache WHERE key=? ORDER BY day DESC LIMIT 1", (f"listing:{row['listing_id']}",)).fetchone()
    if hit:
        d = json.loads(hit[0])
        est = d.get("est_sales_month_recent") or d.get("est_sales_month")
        if est:
            return float(est)
    import datetime as dt
    age = max((dt.date.fromisoformat(row["snap_date"]) - dt.date.fromtimestamp(row["created_ts"] or 0)).days, 30)
    return (row["num_favorers"] or 0) / age


def _trend_boost(conn, tag: str) -> float:
    """1.0 = flat. Up to 1.5 for strongly rising Google interest, down to 0.75 for falling. Cached data only."""
    row = conn.execute("SELECT json FROM trends_cache WHERE keyword=?", (tag,)).fetchone()
    if not row:
        return 1.0
    pts = [v for _d, v in json.loads(row[0])]
    if len(pts) < 104 or sum(1 for v in pts if v == 0) > len(pts) / 2:
        return 1.0
    prev, last = statistics.mean(pts[-104:-52]), statistics.mean(pts[-52:])
    if not prev:
        return 1.0
    return 1 + max(min(last / prev - 1, 1.0), -0.5) * 0.5


def scores(conn, product) -> dict[str, float]:
    s: dict[str, float] = {}
    for kw in product.KEYWORDS:
        d = conn.execute("SELECT max(snap_date) FROM keyword_results WHERE keyword=?", (kw,)).fetchone()[0]
        if d:
            for row in conn.execute("SELECT * FROM keyword_results WHERE keyword=? AND snap_date=? ORDER BY rank LIMIT 40", (kw, d)):
                w = _listing_weight(conn, row)
                for t in {_norm(x) for x in json.loads(row["tags"])}:
                    s[t] = s.get(t, 0) + w
        sug = conn.execute("SELECT json FROM google_suggest WHERE keyword=?", (kw,)).fetchone()
        if sug:
            top = max(s.values(), default=1)
            for t in json.loads(sug[0]):
                s[_norm(t)] = s.get(_norm(t), 0) + 0.1 * top  # real Google phrasing: small nudge
    top = max(s.values(), default=1)
    for kw in product.KEYWORDS:
        s[_norm(kw)] = s.get(_norm(kw), 0) + 2 * top  # the product's own main phrases always lead
    return {t: v * _trend_boost(conn, t) for t, v in s.items() if _relevant(product, t)}


def ranked_tags(conn, product) -> list[str]:
    sc = scores(conn, product)
    return sorted(sc, key=lambda t: (-sc[t], t))


def refresh_trends(conn, product, n: int = 25) -> None:
    """Online step (build time): fetch Google Trends for the top candidates so the ranking can use them."""
    from intel import trends
    for t in ranked_tags(conn, product)[:n]:
        trends.seasonality(conn, t)


def tags(conn, product) -> list[str]:
    return ranked_tags(conn, product)[:TAGS]


def title(conn, product) -> str:
    tail = "Excel & Google Sheets"
    out = product.KEYWORDS[0].title()
    used = set(out.lower().split())
    phrases = [out.lower()]  # never repeat a phrase already in the title
    for t in ranked_tags(conn, product):
        words = set(t.split())
        if words <= used or len(words) < 2 or any(ph in t for ph in phrases):
            continue
        cand = t.title()
        if len(out) + 2 + len(cand) + 2 + len(tail) <= TITLE_MAX:
            out += ", " + cand
            used |= words
            phrases.append(t)
    return out + ", " + tail


HEADING_EMOJI = {"BEFORE YOU BUY": "✅", "HOW IT WORKS": "⚙️", "WHY YOU'LL LOVE IT": "💚", "MAKE IT YOURS": "🎨", "WHAT'S INSIDE": "📂",
                 "FREE BONUSES": "🎁", "YOU WILL RECEIVE": "📥", "WORKS WITH": "💻", "QUESTIONS": "❓", "PLEASE NOTE": "📌"}


def _h(text: str) -> str:
    """A section heading with its emoji to the left."""
    return f"{HEADING_EMOJI[text.split(':')[0]]} {text}"


def _unique(items: list[str], cap: int) -> list[str]:
    seen, out = set(), []
    for x in items:
        key = "".join(ch for ch in x.lower() if ch.isalnum())
        if key not in seen:
            seen.add(key)
            out.append(x)
    return out[:cap]


def description(product) -> str:
    """Opens with outcome, proof and speed (the first lines are what shoppers read), then answers every buyer doubt (factory/sop.py)."""
    tabs = [t for t in product.TABS if not t.startswith("_")]
    sig = getattr(product, "SIGNATURE", {"sub": "", "bullets": []})
    lines = [f"{getattr(product, 'TITLE_EMOJI', '💰')} {product.TITLE.upper()} FOR EXCEL + GOOGLE SHEETS", "",
             f"{getattr(product, 'HERO_PROMISE', product.TITLE)}. {sig['sub']}",
             getattr(product, "PROOF_LINE", ""), getattr(product, "EFFORT_LINE", ""), "",
             f"Storewide sale now on: {SALE}.", "",
             _h("BEFORE YOU BUY"),
             "✓ Fully editable: change any bill, category, goal or name.",
             "✓ Works in Excel (Microsoft 365 or Excel 2021 or newer, on Mac and Windows) and in Google Sheets.",
             "✓ Google Sheets is free with a Google account. The Excel file needs no account.",
             "✓ Use it on your computer, tablet or phone.",
             "✓ No subscription, no add-ons, no macros. Pay once and keep it.",
             "✓ Your numbers stay in your own file. We never see them.",
             "✓ Instant download. Start minutes after you buy.",
             "✓ If anything isn't working, message us and we'll help you set it up, or make it right.", "",
             _h("HOW IT WORKS"),
             "1. Buy and download your files from Etsy.",
             "2. Open the PDF. Click the Google Sheets button to make your own copy, or download the Excel file.",
             "3. Follow the three steps on the Start Here tab.", "",
             _h("WHY YOU'LL LOVE IT")]
    feats = list(sig["bullets"])
    for c in list(getattr(product, "CALLOUTS", {}).values()) + list(getattr(product, "EXTRA_CALLOUTS", [])):
        feats += c["bullets"][:2]
    lines += [f"✓ {b}" for b in _unique(feats, 12)]
    if getattr(product, "PERSONALIZE", None):
        lines += ["", _h("MAKE IT YOURS")] + [f"✓ {x}" for x in product.PERSONALIZE]
    lines += ["", _h(f"WHAT'S INSIDE: {len(tabs)} TABS")] + [f"✓ {t}: {product.TAB_CAPTIONS.get(t, '')}".rstrip(": ") for t in tabs]
    if getattr(product, "BONUSES", None):
        lines += ["", _h("FREE BONUSES")] + [f"✓ {n}: {d}" for n, d, _k in product.BONUSES]
    lines += ["", _h("YOU WILL RECEIVE")] + [f"→ {x}" for x in product.INCLUDED]
    lines += ["", _h("WORKS WITH"),
              "→ Google Sheets, free with a Google account. Open it in any browser.",
              "→ Microsoft Excel: Microsoft 365 and Excel 2021 or newer, on Mac and Windows.",
              "No fonts to install, no add-ons, no macros.", ""]
    qa = list(getattr(product, "FAQ", [])) + list(getattr(product, "FAQ_MORE", []))
    if qa:
        lines += [_h("QUESTIONS")] + [f"Q: {q}\nA: {a}" for q, a in qa] + [""]
    lines += [_h("PLEASE NOTE"),
              "• This is a digital download. Nothing will be shipped.",
              "• The spreadsheet is in English.",
              "• Colors can look slightly different from screen to screen.",
              "• For personal use only. Please don't share or resell the files.",
              "• Because this is an instant digital download, returns aren't accepted. If anything isn't working, "
              "message us and we'll help you set it up, or make it right.",
              "• This template is a budgeting tool, not financial advice."]
    return "\n".join(l for i, l in enumerate(lines) if l != "" or (i and lines[i - 1] != ""))


def pack(conn, product) -> dict:
    t = tags(conn, product)
    return {"title": title(conn, product), "tags": t, "description": description(product),
            "status": "ok" if len(t) == TAGS else "check"}
