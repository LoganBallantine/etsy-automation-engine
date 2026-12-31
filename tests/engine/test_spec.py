import re
from pathlib import Path

import pytest

from engine import spec

GOOD = """# Task Tracker: spec (task-tracker)

## Case
Why.

## Demand
units/month: 170

| Competitor listing | Est. revenue US$/mo | Price US$ | Reviews |
|---|---|---|---|
| a | 2500 | 8 | 100 |
| b | 2200 | 9 | 80 |
| c | 2100 | 7 | 60 |

## Buyer gaps
- no mobile view (6 mentions): "cannot use it on my phone"

## Teardown
Good: x

## Keep-Fix-Add
| a | b | c |

## Tabs and formulas
| a | b | c | high |

## SEO pack
Title: Task Tracker Spreadsheet for Excel and Google Sheets, Weekly Planner
Tags: """ + ", ".join(f"tag number {i}" for i in range(13)) + """
Description plan: outcome first.

## Hesitation plan
Each doubt answered.

## Price
US$7.50 (NZ$13.83) after the 40% sale; list NZ$23.05.

## Theme
Theme: slate
"""


def w(tmp_path, text):
    p = tmp_path / "s.md"; p.write_text(text); return p


def test_valid_spec_passes(tmp_path):
    assert spec.validate(w(tmp_path, GOOD), index=1) == []


def test_missing_demand_units_fails(tmp_path):
    assert spec.validate(w(tmp_path, GOOD.replace("units/month: 170", "")), index=1)


def test_title_over_140_or_tag_count_wrong_fails(tmp_path):
    long = GOOD.replace("Task Tracker Spreadsheet for Excel and Google Sheets, Weekly Planner", "x" * 141)
    assert any("140" in p for p in spec.validate(w(tmp_path, long), index=1))
    assert any("13 tags" in p for p in spec.validate(w(tmp_path, GOOD.replace("tag number 12", "").replace(", \n", "\n")), index=1))
    assert any("20" in p for p in spec.validate(w(tmp_path, GOOD.replace("tag number 3", "t" * 21)), index=1))


def test_theme_must_match_alternation(tmp_path):
    assert any("theme" in p.lower() for p in spec.validate(w(tmp_path, GOOD), index=0))


def test_price_without_nzd_fails(tmp_path):
    assert spec.validate(w(tmp_path, GOOD.replace(" (NZ$13.83)", "")), index=1)


def test_preview_under_limit(tmp_path):
    assert len(spec.preview(w(tmp_path, GOOD))) < 3500
