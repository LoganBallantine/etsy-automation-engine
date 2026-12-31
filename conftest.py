"""Skip tests that read files kept in the private repo (product source, playbook, banners, store site)."""
import pytest

PRIVATE = {
    "test_scaffold.py", "test_site.py", "test_monthly.py",
    "test_playbook_names_every_gate", "test_product_count_counts_modules_only",
    "test_build_stops_on_gate_failure", "test_manifest_draft_status",
    "test_product_workbook_has_no_placeholders_or_video_or_guide_lines", "test_cli_release_runs_release",
    "test_cli_publish_is_a_dry_run_unless_apply_is_given",
    "test_cli_publish_apply_calls_sync_draft_and_verify_once",
}


def pytest_collection_modifyitems(items):
    for item in items:
        if item.path.name in PRIVATE or item.name in PRIVATE:
            item.add_marker(pytest.mark.skip(reason="needs files kept in the private repo"))
