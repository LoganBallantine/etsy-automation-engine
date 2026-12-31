import argparse
import sys

from intel import config


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="intel")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("auth", help="one-time Etsy browser login (stores refresh token in Keychain)")
    sub.add_parser("spike", help="check which fields/endpoints the dev app can see")
    sub.add_parser("snapshot", help="snapshot tracked shops into tracker.db")
    s = sub.add_parser("shop", help="shop totals: exact sales + est revenue")
    s.add_argument("name"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("top", help="per-listing est sales/revenue")
    s.add_argument("name"); s.add_argument("--by", choices=["sales", "revenue", "age", "favs"], default="revenue")
    s.add_argument("-n", type=int, default=20); s.add_argument("--json", action="store_true")
    s = sub.add_parser("deltas", help="exact shop daily sales + top est movers")
    s.add_argument("name"); s.add_argument("--days", type=int, default=7); s.add_argument("--json", action="store_true")
    s = sub.add_parser("keywords", help="scan keywords (live) then rank by opportunity_est")
    s.add_argument("--file"); s.add_argument("--no-scan", action="store_true"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("tags", help="top tags among a keyword's results")
    s.add_argument("keyword"); s.add_argument("--json", action="store_true")
    sub.add_parser("daily", help="scheduled job: refresh token, snapshot, weekly keywords+reviews; alerts on failure")
    sub.add_parser("catchup", help="run `daily` if no ok snapshot in the last 20h (wake/login)")
    s = sub.add_parser("gaps", help="review sentences showing what buyers say is missing / wished for")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--shop"); g.add_argument("--keyword")
    s.add_argument("--limit", type=int, default=200); s.add_argument("--json", action="store_true")
    s = sub.add_parser("dupes", help="cluster reskinned/duplicate listings: N listings -> M unique templates")
    s.add_argument("name"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("sellers", help="top sellers (exact lifetime sales) holding a keyword's top-100 results")
    s.add_argument("keyword"); s.add_argument("-n", type=int, default=20); s.add_argument("--json", action="store_true")
    s = sub.add_parser("longtail", help="long-tail phrases + tag pairs used together by top results")
    s.add_argument("keyword"); s.add_argument("-n", type=int, default=30); s.add_argument("--json", action="store_true")
    s = sub.add_parser("audit", help="check a title/tags against what a keyword's top results use")
    s.add_argument("--keyword", required=True); s.add_argument("--title", required=True)
    s.add_argument("--tags", required=True, help="comma-separated"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("rank", help="approx position of a listing for a keyword (top 100, API relevance sort)")
    s.add_argument("listing_id", type=int); s.add_argument("keyword"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("season", help="seasonality + 12-month trend from Google Trends (unofficial; may be unavailable)")
    s.add_argument("keyword"); s.add_argument("--geo", default="US"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("niche", help="who takes the sales for a keyword, what their listings do, and their buyers' complaints")
    s.add_argument("keyword"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("gsuggest", help="Google autocomplete: what people actually type around a keyword (free)")
    s.add_argument("keyword"); s.add_argument("--gl", default="us"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("gvolume-import", help="import a Google Keyword Planner export (CSV) of monthly searches")
    s.add_argument("csv")
    sub.add_parser("gvolume-list", help="print all research keywords, one per line, to paste into Keyword Planner")
    s = sub.add_parser("serve", help="local engine for the Chrome extension (127.0.0.1 only, token required)")
    s.add_argument("--port", type=int, default=8765)
    sub.add_parser("token", help="print (create once) the extension token")
    a = p.parse_args(argv)
    cfg = config.load()

    if a.cmd == "auth":
        from etsy import auth
        auth.login(cfg.keystring)
        print("Etsy refresh token saved to Keychain.")
    elif a.cmd == "spike":
        from intel import spike
        spike.run(cfg)
    elif a.cmd == "snapshot":
        from intel import snapshot
        res = snapshot.run(_conn(cfg), _api(cfg, user_auth=True), cfg.tracked_shops, _today())
        print(f"snapshot run {res.run_id} ok" + (f"; failed shops: {res.failed}" if res.failed else ""))
    elif a.cmd in ("shop", "top", "deltas"):
        from intel import report
        conn = _conn(cfg)
        if a.cmd == "shop":
            out = report.shop_report(conn, a.name)
            text = "\n".join(f"{k:24} {v}" for k, v in out.items())
        elif a.cmd == "top":
            out = report.top(conn, a.name, a.by, a.n)
            text = report.table(out)
        else:
            out = report.deltas(conn, a.name, a.days)
            text = ("Exact shop daily sales\n" + report.table(out["daily_exact"])
                    + "\n\nTop movers (est)\n" + report.table(out["top_movers_est"]))
        _emit(out, text, a.json)
    elif a.cmd == "keywords":
        from pathlib import Path
        from intel import keywords as K, report
        conn, path = _conn(cfg), Path(a.file) if a.file else K.KEYWORDS_FILE
        if not a.no_scan:
            K.scan_all(conn, _api(cfg), _today(), path)
        rows = []
        for kw in K.active(path):
            try:
                sm = K.summary(conn, kw)
            except LookupError:
                continue  # never scanned
            gv = conn.execute("SELECT avg_monthly FROM google_volume WHERE keyword=?", (kw.lower(),)).fetchone()
            rows.append({"keyword": kw, "etsy_listings": sm.total_results, "median_price_usd": round(sm.median_price_usd, 2),
                         "google_monthly_searches": gv[0] if gv else "-",
                         "demand_est": round(sm.demand_est, 2), "opportunity_est": round(sm.opportunity_est, 2)})
        rows.sort(key=lambda r: r["opportunity_est"], reverse=True)
        _emit(rows, report.table(rows), a.json)
    elif a.cmd == "tags":
        from intel import keywords as K, report
        out = [{"tag": t, "count": c} for t, c in K.summary(_conn(cfg), a.keyword).top_tags]
        _emit(out, report.table(out), a.json)
    elif a.cmd in ("daily", "catchup"):
        import datetime
        from intel import catchup, notify
        conn = _conn(cfg)
        if a.cmd == "catchup" and not catchup.due(conn, datetime.datetime.now()):
            print("not due")
            return 0
        return catchup.run_daily(conn, _api(cfg, user_auth=True), cfg.keystring, cfg.tracked_shops, datetime.date.today(), notify.alert)
    elif a.cmd == "gaps":
        from intel import gaps, report
        conn = _conn(cfg)
        sid = report.shop_id(conn, a.shop) if a.shop else None
        out = [vars(s) for s in gaps.snippets(conn, shop_id=sid, keyword=a.keyword, limit=a.limit)]
        _emit(out, "\n".join(f"[{s['rating']}*] {s['title'][:40]}: {s['sentence']}" for s in out) or "(none)", a.json)
    elif a.cmd == "dupes":
        from intel import dupes, report
        conn = _conn(cfg)
        sid = report.shop_id(conn, a.name)
        cl = dupes.clusters(conn, sid)
        titles = dict(conn.execute("SELECT listing_id, title FROM listings WHERE shop_id=?", (sid,)).fetchall())
        out = {"listings": sum(map(len, cl)), "unique_templates": len(cl),
               "clusters": [[{"listing_id": l, "title": titles[l]} for l in c] for c in cl]}
        lines = [f"{out['listings']} listings -> {out['unique_templates']} unique templates", ""]
        for i, c in enumerate(out["clusters"], 1):
            if len(c) > 1:
                lines += [f"Cluster {i} ({len(c)} listings)"] + [f"  - {x['title'][:90]}" for x in c]
        _emit(out, "\n".join(lines), a.json)
    elif a.cmd in ("sellers", "longtail", "audit", "rank"):
        from intel import market, report
        conn = _conn(cfg)
        if a.cmd == "sellers":
            out = market.top_sellers(conn, _api(cfg, user_auth=True), a.keyword, _today(), a.n)
            _emit(out, report.table(out), a.json)
        elif a.cmd == "longtail":
            out = market.longtail(conn, a.keyword, a.n)
            _emit(out, report.table(out), a.json)
        elif a.cmd == "audit":
            out = market.audit(conn, a.keyword, a.title, [t.strip() for t in a.tags.split(",") if t.strip()])
            _emit(out, "\n".join(f"{k:24} {v}" for k, v in out.items()), a.json)
        else:
            pos = market.rank(_api(cfg, user_auth=True), a.listing_id, a.keyword)
            out = {"listing_id": a.listing_id, "keyword": a.keyword, "position_approx": pos}
            _emit(out, f"approx position: {pos if pos else 'not in top 100'} (API relevance sort; real search is personalised)", a.json)
    elif a.cmd == "season":
        from intel import trends
        out = trends.seasonality(_conn(cfg), a.keyword, a.geo)
        if out is None:
            _emit({"keyword": a.keyword, "available": False}, "Google Trends unavailable right now (unofficial API); try later.", a.json)
        else:
            months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
            bars = "\n".join(f"{months[m - 1]}  {'#' * round(v / 4):25} {v:.0f}" for m, v in out["by_month"].items())
            warn = (f"\nWARNING: too little Google search volume for a real pattern. Try: intel season \"{out['broader']}\""
                    if out["sparse"] else "")
            _emit(out, f"{a.keyword} ({a.geo}) peak: {[months[m - 1] for m in out['peak_months']]}, "
                       f"12-mo trend: {out['trend_12m_pct']}%{warn}\n{bars}", a.json)
    elif a.cmd == "niche":
        from intel import gaps, market, report
        conn, api = _conn(cfg), _api(cfg, user_auth=True)
        n = market.niche(conn, api, a.keyword, _today())
        d = conn.execute("SELECT max(snap_date) FROM keyword_results WHERE keyword=?", (a.keyword,)).fetchone()[0]
        gaps.fetch_keyword_reviews(conn, api, a.keyword, d)
        n["gaps"] = [vars(s) for s in gaps.snippets(conn, keyword=a.keyword, limit=60)]
        text = (f"{a.keyword}: top {n['top_n']} listings ~{n['est_sales_month_top']} sales/mo est; "
                f"{n['pct_with_video']}% have video; median {n['median_images']} photos\n\nSales share (est)\n"
                + report.table(n["shops"][:10]) + "\n\nTop listings\n"
                + report.table([{k: v for k, v in l.items() if k != "tags"} for l in n["listings"][:10]])
                + "\n\nBuyer complaints / wishes\n" + "\n".join(f"[{g['rating']}*] {g['sentence'][:150]}" for g in n["gaps"][:25]))
        _emit(n, text, a.json)
    elif a.cmd == "gsuggest":
        from intel import google
        out = google.suggest(_conn(cfg), a.keyword, a.gl)
        _emit(out, "\n".join(out) or "(no suggestions / Google unavailable)", a.json)
    elif a.cmd == "gvolume-import":
        from intel import google
        print(f"imported {google.import_keyword_planner(_conn(cfg), a.csv)} keywords")
    elif a.cmd == "gvolume-list":
        from intel import keywords as K
        print("\n".join(K.active()))
    elif a.cmd == "serve":
        from intel import server
        server.serve(cfg, a.port)
    elif a.cmd == "token":
        from intel import server
        print(server.token())
    return 0


def _emit(obj, text: str, as_json: bool) -> None:
    import json
    print(json.dumps(obj, indent=2, default=str) if as_json else text)


def _conn(cfg):
    from intel.db import connect
    return connect(cfg.db_path)


def _api(cfg, user_auth=False):
    from etsy.client import Etsy
    return Etsy(cfg.keystring, user_auth=user_auth, api_key_format=cfg.api_key_format)


def _today() -> str:
    import datetime
    return datetime.date.today().isoformat()


if __name__ == "__main__":
    sys.exit(main())
