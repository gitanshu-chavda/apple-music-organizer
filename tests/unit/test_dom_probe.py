"""Unit tests for DOM probe sanitization and Markdown report rendering."""

from pathlib import Path

import pytest

from apple_music_organizer.extraction.dom_probe import (
    DomProbeReport,
    probe_page,
    sanitize_url,
    write_feasibility_report,
)


def test_sanitize_url_strips_query_and_fragment() -> None:
    url = "https://music.apple.com/library/playlist/p.synthetic?l=en-GB&token=secret#frag"
    assert sanitize_url(url) == "https://music.apple.com/library/playlist/p.synthetic"


def test_sanitize_url_redacts_file_and_unknown_schemes() -> None:
    assert sanitize_url("file:///C:/Users/example/fixture.html") == "file://<local-fixture>"
    assert sanitize_url("about:blank") == "about://<redacted>"


def test_probe_page_rejects_non_positive_sample_size() -> None:
    with pytest.raises(ValueError, match="sample_size must be at least 1"):
        probe_page(object(), sample_size=0)


def test_render_and_write_feasibility_report_atomically(tmp_path: Path) -> None:
    report = DomProbeReport(
        captured_at_utc="2026-12-25T18:00:00+00:00",
        sanitized_url="https://music.apple.com/library/playlist/p.example",
        page_title="Favourite Songs",
        body_scroll_height=1800,
        viewport_height=900,
        role_counts={"main": 1, "row": 5},
        headings=[{"tag": "h1", "role": "", "text": "Favourite Songs"}],
        top_link_prefixes=[{"prefix": "/song/syn-001/", "count": 1}],
        scroll_containers=[
            {
                "tag": "div",
                "role": "table",
                "ariaLabel": "Tracks",
                "clientHeight": 300,
                "scrollHeight": 1200,
            }
        ],
        row_samples_by_query={
            "[role='row']": {
                "count": 5,
                "samples": [
                    {
                        "tag": "div",
                        "role": "row",
                        "ariaLabel": "Neon Skyline by Aria Vance",
                        "textLines": ["Neon Skyline", "Aria Vance"],
                        "linkPaths": ["/song/syn-001"],
                        "testId": "",
                    }
                ],
            }
        },
    )

    output = tmp_path / "reports" / "feasibility.md"
    written_path = write_feasibility_report(output, report)

    assert written_path == output
    content = output.read_text(encoding="utf-8")
    assert "# Phase 0 Feasibility Report" in content
    assert "Favourite Songs" in content
    assert "Neon Skyline | Aria Vance" in content
    assert "PENDING USER REVIEW" in content
    # Ensure no leftover temp files remain.
    assert [p.name for p in output.parent.iterdir()] == ["feasibility.md"]
