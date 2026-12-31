import json
import textwrap

import pytest

from factory.products import _scaffold, contract, pick, REGISTRY
from engine.spec import sections

SPEC = textwrap.dedent("""\
    # Task Tracker: spec (task-tracker)
    ## SEO pack
    Title: Task Tracker Spreadsheet for Excel and Google Sheets
    Tags: task tracker, to do list, weekly planner, task list, productivity, project tracker, daily planner, habit tracker, goal tracker, excel template, google sheets, planner template, work tracker
    ## Price
    US$7.50 (NZ$13.83) after the 40% sale; list NZ$23.05.
    ## Theme
    Theme: slate
    """)


@pytest.fixture
def scaffolded(tmp_path, monkeypatch):
    spec = tmp_path / "task-tracker.md"; spec.write_text(SPEC)
    out = _scaffold.new("task-tracker", spec, dest=tmp_path)
    return out


def test_scaffold_writes_module_with_spec_values(scaffolded):
    src = scaffolded.read_text()
    assert 'SLUG = "task-tracker"' in src and 'COVER_WALL = "slate"' in src and "PRICE_NZD_LIST = 23.05" in src and "PRICE_NZD_SALE = 13.83" in src and "USD_TARGET_AFTER_SALE = 7.50" in src
    assert 'TITLE = "Task Tracker' in src and "TODO(spec)" in src and "task tracker" in src


def test_scaffold_fails_contract_only_on_todo_marker(scaffolded):
    import importlib.util
    spec = importlib.util.spec_from_file_location("task_tracker", scaffolded)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    probs = contract.check(m)
    assert probs and all("TODO(spec)" in p for p in probs)


def test_scaffold_refuses_existing_module(scaffolded, tmp_path):
    with pytest.raises(FileExistsError):
        _scaffold.new("task-tracker", tmp_path / "task-tracker.md", dest=tmp_path)


def test_pick_uses_product_argument_and_removes_it():
    argv = ["x.py", "--product", "paycheck-budget-simple", "--other"]
    assert pick(argv).SLUG == "paycheck-budget-simple" and argv == ["x.py", "--other"]
