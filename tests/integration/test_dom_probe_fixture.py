"""Safe integration tests running the read-only DOM probe on a synthetic HTML fixture.

Never connects to Apple Music or mutates any external account.
"""

from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

from apple_music_organizer.extraction.dom_probe import (  # noqa: E402
    probe_page,
    render_feasibility_markdown,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[2] / "fixtures" / "synthetic" / "sample_collection.html"
)


@pytest.mark.browser
def test_dom_probe_reads_synthetic_collection_fixture() -> None:
    assert FIXTURE_PATH.exists(), f"Missing synthetic fixture: {FIXTURE_PATH}"

    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto(FIXTURE_PATH.as_uri(), wait_until="domcontentloaded")
            report = probe_page(page, sample_size=3)
        finally:
            browser.close()

    assert report.sanitized_url == "file://<local-fixture>"
    assert report.page_title == "Synthetic Music Collection Fixture"
    assert report.role_counts["main"] == 1
    assert report.role_counts["row"] == 5
    assert any("Favourite Songs" in h["text"] for h in report.headings)
    assert len(report.scroll_containers) == 1

    row_payload = report.row_samples_by_query["[role='row']"]
    assert row_payload["count"] == 5
    assert len(row_payload["samples"]) == 3
    first_sample = row_payload["samples"][0]
    assert any("Neon Skyline" in line for line in first_sample["textLines"])
    assert "/song/syn-001" in first_sample["linkPaths"]
    # Verify query token was stripped from captured URL path.
    assert all("token=" not in link for link in first_sample["linkPaths"])

    markdown = render_feasibility_markdown(report)
    assert "should-be-stripped" not in markdown
    assert "Neon Skyline" in markdown
