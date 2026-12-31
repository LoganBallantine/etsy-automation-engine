# Etsy automation engine

Python tooling behind a digital product business on Etsy: market research, product production, listing assets and publishing, with a human approval step before anything goes live.

## What is here

| Folder | Purpose |
|---|---|
| `intel/` | Shop and listing snapshots, sales estimates, keyword research, review gap analysis, duplicate detection |
| `engine/` | Proposes product specs, checks them against rules, and waits for approval over Telegram |
| `factory/` | Builds listing images, video, PDFs and SEO copy, then verifies and publishes |
| `extension/` | Chrome extension that shows estimates on Etsy pages from the local engine |
| `etsy/` | Etsy API client and OAuth login |

## Running the tests

```bash
python3 -m venv .venv && .venv/bin/pip install -e . pytest
.venv/bin/python -m pytest
node --test extension/test/lib.test.js
```

## What is left out

This is a public copy of a private repository. Product source files, research data, strategy notes and store assets are not included, so tests that need them are skipped or removed, and the factory needs a product module added before it can build.

Copyright Logan Ballantine. All rights reserved. Bundled fonts keep their own licences.
