"""Read-only DOM and accessibility probe for Phase 0 feasibility analysis.

Safety guarantees:
- Strictly inspects visible, rendered DOM nodes and accessibility metadata.
- Never reads cookies, localStorage, sessionStorage, IndexedDB, network logs,
  auth headers, or internal JS framework state.
- Never clicks buttons or modifies playlists/library state.
- Strips query strings and fragments from captured URLs before reporting.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from apple_music_organizer.extraction.selectors import CANDIDATE_ROW_QUERIES

_PROBE_SCRIPT = """
({ rowQueries, sampleSize }) => {
  const safePath = (rawHref) => {
    try {
      const parsed = new URL(rawHref, window.location.href);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.pathname;
      }
      return parsed.protocol + "//<local>";
    } catch {
      return "<invalid>";
    }
  };

  const cleanText = (el) => {
    const raw = (el.innerText || el.textContent || "").trim();
    return raw.split(/\\r?\\n/).map((line) => line.trim()).filter(Boolean).slice(0, 8);
  };

  const roleTargets = [
    ["main", "main, [role='main']"],
    ["list", "[role='list'], ul, ol"],
    ["listitem", "[role='listitem'], li"],
    ["table", "table, [role='table']"],
    ["rowgroup", "[role='rowgroup'], tbody"],
    ["row", "[role='row'], tr"],
    ["grid", "[role='grid']"],
    ["gridcell", "[role='gridcell'], td"],
    ["columnheader", "[role='columnheader'], th"],
    ["article", "article"],
  ];

  const roleCounts = {};
  for (const [name, selector] of roleTargets) {
    roleCounts[name] = document.querySelectorAll(selector).length;
  }

  const headings = Array.from(document.querySelectorAll("h1, h2, h3, [role='heading']"))
    .slice(0, 15)
    .map((el) => ({
      tag: el.tagName.toLowerCase(),
      role: el.getAttribute("role") || "",
      text: (el.innerText || el.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 120),
    }))
    .filter((h) => h.text.length > 0);

  const linkPrefixes = {};
  for (const anchor of document.querySelectorAll("a[href]")) {
    const p = safePath(anchor.getAttribute("href") || "");
    const parts = p.split("/").filter(Boolean);
    const prefix = parts.length >= 2 ? "/" + parts[0] + "/" + parts[1] + "/" : p;
    linkPrefixes[prefix] = (linkPrefixes[prefix] || 0) + 1;
  }

  const topLinkPrefixes = Object.entries(linkPrefixes)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 15)
    .map(([prefix, count]) => ({ prefix, count }));

  const scrollContainers = [];
  for (const el of document.querySelectorAll("*")) {
    if (scrollContainers.length >= 10) break;
    const style = window.getComputedStyle(el);
    const overflowY = style.overflowY || "";
    const isScrollable = overflowY === "auto" || overflowY === "scroll";
    if (isScrollable && el.scrollHeight > el.clientHeight + 20) {
      scrollContainers.push({
        tag: el.tagName.toLowerCase(),
        role: el.getAttribute("role") || "",
        ariaLabel: (el.getAttribute("aria-label") || "").slice(0, 80),
        clientHeight: Math.round(el.clientHeight),
        scrollHeight: Math.round(el.scrollHeight),
      });
    }
  }

  const rowSamplesByQuery = {};
  for (const query of rowQueries) {
    const nodes = Array.from(document.querySelectorAll(query));
    if (nodes.length === 0) continue;
    rowSamplesByQuery[query] = {
      count: nodes.length,
      samples: nodes.slice(0, sampleSize).map((node) => ({
        tag: node.tagName.toLowerCase(),
        role: node.getAttribute("role") || "",
        ariaLabel: (node.getAttribute("aria-label") || "").slice(0, 120),
        textLines: cleanText(node),
        linkPaths: Array.from(node.querySelectorAll("a[href]"))
          .slice(0, 6)
          .map((a) => safePath(a.getAttribute("href") || "")),
        testId: node.getAttribute("data-testid") || "",
      })),
    };
  }

  return {
    title: document.title || "",
    bodyScrollHeight: document.body ? document.body.scrollHeight : 0,
    viewportHeight: window.innerHeight || 0,
    roleCounts,
    headings,
    topLinkPrefixes,
    scrollContainers,
    rowSamplesByQuery,
  };
}
"""


@dataclass(frozen=True, slots=True)
class DomProbeReport:
    """Structured result of a read-only DOM/accessibility feasibility probe."""

    captured_at_utc: str
    sanitized_url: str
    page_title: str
    body_scroll_height: int
    viewport_height: int
    role_counts: dict[str, int]
    headings: list[dict[str, str]]
    top_link_prefixes: list[dict[str, Any]]
    scroll_containers: list[dict[str, Any]]
    row_samples_by_query: dict[str, dict[str, Any]]


def sanitize_url(raw_url: str) -> str:
    """Drop query parameters and fragments from a URL before logging/reporting."""
    parts = urlsplit(raw_url)
    if parts.scheme in {"http", "https"}:
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    if parts.scheme == "file":
        return "file://<local-fixture>"
    return f"{parts.scheme}://<redacted>"


def probe_page(page: Any, *, sample_size: int = 5) -> DomProbeReport:
    """Inspect a Playwright ``Page`` strictly via read-only rendered DOM queries."""
    if sample_size < 1:
        raise ValueError("sample_size must be at least 1")

    raw: dict[str, Any] = page.evaluate(
        _PROBE_SCRIPT,
        {"rowQueries": list(CANDIDATE_ROW_QUERIES), "sampleSize": sample_size},
    )
    return DomProbeReport(
        captured_at_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        sanitized_url=sanitize_url(str(page.url)),
        page_title=str(raw.get("title", "")),
        body_scroll_height=int(raw.get("bodyScrollHeight", 0)),
        viewport_height=int(raw.get("viewportHeight", 0)),
        role_counts={str(k): int(v) for k, v in dict(raw.get("roleCounts", {})).items()},
        headings=list(raw.get("headings", [])),
        top_link_prefixes=list(raw.get("topLinkPrefixes", [])),
        scroll_containers=list(raw.get("scrollContainers", [])),
        row_samples_by_query=dict(raw.get("rowSamplesByQuery", {})),
    )


def render_feasibility_markdown(report: DomProbeReport) -> str:
    """Format a ``DomProbeReport`` as a clean Markdown feasibility report."""
    lines: list[str] = [
        "# Phase 0 Feasibility Report (Read-Only DOM Probe)",
        "",
        "> **Privacy notice:** Generated locally and gitignored. Review carefully before "
        "sharing any excerpt publicly—row samples may contain song/artist names from your "
        "library.",
        "",
        f"- **Captured (UTC):** `{report.captured_at_utc}`",
        f"- **Sanitized URL:** `{report.sanitized_url}`",
        f"- **Page title:** `{report.page_title}`",
        f"- **Viewport height:** `{report.viewport_height}px`",
        f"- **Document scroll height:** `{report.body_scroll_height}px`",
        "",
        "## Structural Role & Element Counts",
        "",
        "| Element / Role | Count |",
        "|---|---:|",
    ]

    for role_name, count in report.role_counts.items():
        lines.append(f"| `{role_name}` | {count} |")

    lines.extend(["", "## Visible Headings", ""])
    if report.headings:
        for heading in report.headings:
            role_suffix = f" (role=`{heading['role']}`)" if heading.get("role") else ""
            lines.append(f"- `<{heading['tag']}>`{role_suffix}: {heading['text']}")
    else:
        lines.append("- None detected.")

    lines.extend(["", "## Top Visible Link Path Prefixes", ""])
    if report.top_link_prefixes:
        lines.append("| Path Prefix | Count |")
        lines.append("|---|---:|")
        for entry in report.top_link_prefixes:
            lines.append(f"| `{entry['prefix']}` | {entry['count']} |")
    else:
        lines.append("- None detected.")

    lines.extend(["", "## Scrollable Containers (Virtualization Check)", ""])
    if report.scroll_containers:
        for sc in report.scroll_containers:
            lines.append(
                f"- `<{sc['tag']}>` role=`{sc.get('role', '')}` "
                f"aria-label=`{sc.get('ariaLabel', '')}` "
                f"(client={sc['clientHeight']}px, scroll={sc['scrollHeight']}px)"
            )
    else:
        lines.append("- No nested scrollable containers larger than viewport detected.")

    lines.extend(["", "## Candidate Row Samples (Read-Only)", ""])
    if report.row_samples_by_query:
        for query, payload in report.row_samples_by_query.items():
            lines.append(f"### Query: `{query}` (total matched: {payload['count']})")
            lines.append("")
            for idx, sample in enumerate(payload.get("samples", []), start=1):
                joined_text = " | ".join(sample.get("textLines", [])) or "<empty>"
                link_paths = ", ".join(f"`{p}`" for p in sample.get("linkPaths", [])) or "none"
                test_id = sample.get("testId", "")
                test_id_note = f", data-testid=`{test_id}`" if test_id else ""
                lines.append(
                    f"{idx}. `<{sample['tag']}>` role=`{sample.get('role', '')}`"
                    f"{test_id_note} aria-label=`{sample.get('ariaLabel', '')}`"
                )
                lines.append(f"   - Visible text: {joined_text}")
                lines.append(f"   - Link paths: {link_paths}")
            lines.append("")
    else:
        lines.append("- No candidate row nodes matched.")

    lines.extend(
        [
            "## Phase 0 Manual Assessment Checklist",
            "",
            "- [ ] Confirmed page is the automatically maintained **Favourite Songs** collection",
            "- [ ] Virtualization / lazy-loading behavior documented",
            "- [ ] Track title reliably available via visible DOM",
            "- [ ] Stable track identifier (or URL) reliably available",
            "- [ ] Structured credited artist list available (not only a combined string)",
            "- [ ] Exact genre metadata visible in UI (list view, detail view, or unavailable)",
            "- [ ] Playlist creation & add-to-playlist feasible through supported visible UI",
            "",
            "## Exit Decision",
            "",
            "- Status: **PENDING USER REVIEW** (`GO` / `PARTIAL` / `NO-GO`)",
            "- Notes: _Complete after inspecting the live Favourite Songs view._",
            "",
        ]
    )

    return "\n".join(lines)


def write_feasibility_report(output_path: Path, report: DomProbeReport) -> Path:
    """Atomically write the rendered Markdown report to ``output_path``."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    content = render_feasibility_markdown(report)

    fd, tmp_name = tempfile.mkstemp(
        dir=output_path.parent,
        prefix=f".{output_path.stem}_",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        tmp_path.replace(output_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    return output_path
