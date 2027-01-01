"""Pure-Python stdlib PDF 1.4 report builder for prediction batch history.

Zero third-party dependencies. Generates a valid, paginated ``%PDF-1.4`` binary
with exact byte offsets in ``xref``, safe ASCII/printable sanitization, and
escaped PDF string literals so untrusted text cannot inject PDF operators or
control characters.
"""

from __future__ import annotations

import io
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

REPORT_FIELDS = (
    "batch_id",
    "recorded_at",
    "representation",
    "model_version",
    "preprocessing_id",
    "feature_schema_sha256",
    "threshold",
)
CSV_HEADERS = (*REPORT_FIELDS, "row", "label", "score", "detector_status")

DEFAULT_RELEASE = "v1.0.0"
DEFAULT_SPRINT = "Sprint 16"
DEFAULT_PROVENANCE = (
    "candidate_exploratory (M1 blocked at 92.5778% unarchived owner-host GPU / "
    "92.18% extended / 91.4311% committed GPU / 90.9467% CPU < 93%; official test unopened)"
)

# US Letter geometry (points) with Courier monospace metrics.
_PAGE_WIDTH = 612
_PAGE_HEIGHT = 792
_MARGIN_LEFT = 36
_MARGIN_TOP = 756
_MARGIN_BOTTOM = 42
_FONT_SIZE = 7.5
_TITLE_FONT_SIZE = 12
_LINE_HEIGHT = 10.5
_MAX_LINE_CHARS = 112


def sanitize_pdf_text(value: Any) -> str:
    """Convert any value to safe printable ASCII with control chars neutralized."""
    if value is None:
        return ""
    text = str(value)
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if ch in ("\r", "\n", "\t"):
            out.append(" ")
        elif 0x20 <= code <= 0x7E:
            out.append(ch)
        else:
            out.append("?")
    return "".join(out)


def escape_pdf_literal(value: Any) -> str:
    """Sanitize and escape a value for use inside a PDF literal string ``(...)``."""
    safe = sanitize_pdf_text(value)
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, width: int = _MAX_LINE_CHARS) -> list[str]:
    safe = sanitize_pdf_text(text)
    if len(safe) <= width:
        return [safe]
    lines: list[str] = []
    while len(safe) > width:
        split_at = safe.rfind(" ", 0, width + 1)
        if split_at <= 0:
            split_at = width
        lines.append(safe[:split_at].rstrip())
        safe = safe[split_at:].lstrip()
    if safe:
        lines.append(safe)
    return lines


def history_report_rows(batches: Sequence[Mapping[str, Any]]) -> list[tuple[Any, ...]]:
    """Build canonical prediction rows shared verbatim by CSV and PDF exports."""
    rows: list[tuple[Any, ...]] = []
    for batch in batches:
        detector_status = batch.get("detector_status") or "unavailable"
        for index, prediction in enumerate(batch.get("predictions", ()), 1):
            rows.append(
                (
                    *(batch.get(field) for field in REPORT_FIELDS),
                    index,
                    prediction["label"],
                    prediction["score"],
                    detector_status,
                )
            )
    return rows


def _collect_lines(
    batches: Sequence[Mapping[str, Any]],
    *,
    release: str,
    sprint: str,
    dataset: str,
    provenance: str,
    policy_sha256: str | None,
    generated_at: str,
) -> list[tuple[str, bool]]:
    """Return ``(line_text, is_heading)`` entries for pagination."""
    rows = history_report_rows(batches)
    model_versions = sorted(
        {sanitize_pdf_text(b.get("model_version")) for b in batches if b.get("model_version")}
    )
    prep_hashes = sorted(
        {sanitize_pdf_text(b.get("preprocessing_id")) for b in batches if b.get("preprocessing_id")}
    )
    schema_hashes = sorted(
        {
            sanitize_pdf_text(b.get("feature_schema_sha256"))
            for b in batches
            if b.get("feature_schema_sha256")
        }
    )
    detector_statuses = sorted(
        {sanitize_pdf_text(b.get("detector_status") or "unavailable") for b in batches}
    )

    lines: list[tuple[str, bool]] = [
        ("ARSM Prediction History Report", True),
        (f"Release: {sanitize_pdf_text(release)} | Sprint: {sanitize_pdf_text(sprint)}", False),
        (f"Generated at (UTC): {sanitize_pdf_text(generated_at)}", False),
        (f"Dataset: {sanitize_pdf_text(dataset)}", False),
    ]
    for wrapped in _wrap_text(f"Provenance: {provenance}"):
        lines.append((wrapped, False))
    lines.append(
        (
            f"Policy SHA-256: {sanitize_pdf_text(policy_sha256) if policy_sha256 else 'unavailable'}",
            False,
        )
    )
    lines.append(("-" * _MAX_LINE_CHARS, False))
    lines.append(("Batch Summary", True))
    lines.append(
        (
            f"Total batches: {len(batches)} | Total prediction rows: {len(rows)} | "
            f"Models: {', '.join(model_versions) if model_versions else 'none'}",
            False,
        )
    )
    lines.append(
        (
            "Detector statuses: "
            + (", ".join(detector_statuses) if detector_statuses else "unavailable"),
            False,
        )
    )
    lines.append(
        (
            "Note: Absent/unavailable detectors are always reported as 'unavailable' (never 'clean').",
            False,
        )
    )
    if prep_hashes:
        for h in prep_hashes:
            lines.append((f"Preprocessing SHA-256: {h}", False))
    else:
        lines.append(("Preprocessing SHA-256: unavailable", False))
    if schema_hashes:
        for h in schema_hashes:
            lines.append((f"Feature Schema SHA-256: {h}", False))
    else:
        lines.append(("Feature Schema SHA-256: unavailable", False))

    lines.append(("-" * _MAX_LINE_CHARS, False))
    lines.append(("Prediction Rows (verbatim CSV fields)", True))
    lines.append(
        (
            "batch_id | recorded_at | representation | model_version | threshold | "
            "row | label | score | detector_status",
            False,
        )
    )
    if not rows:
        lines.append(("No saved prediction batches.", False))
    else:
        for entry in rows:
            (
                batch_id,
                recorded_at,
                representation,
                model_version,
                preprocessing_id,
                feature_schema_sha256,
                threshold,
                row_num,
                label,
                score,
                detector_status,
            ) = entry
            primary = (
                f"{batch_id} | {recorded_at} | {representation} | {model_version} | "
                f"{threshold} | {row_num} | {label} | {score} | {detector_status}"
            )
            for wrapped in _wrap_text(primary):
                lines.append((wrapped, False))
            lines.append((f"  preprocessing_id={sanitize_pdf_text(preprocessing_id)}", False))
            lines.append(
                (f"  feature_schema_sha256={sanitize_pdf_text(feature_schema_sha256)}", False)
            )
    return lines


def _paginate(lines: list[tuple[str, bool]]) -> list[list[tuple[str, bool]]]:
    max_lines_per_page = int((_MARGIN_TOP - _MARGIN_BOTTOM - 16) // _LINE_HEIGHT)
    pages: list[list[tuple[str, bool]]] = []
    current: list[tuple[str, bool]] = []
    for item in lines:
        current.append(item)
        if len(current) >= max_lines_per_page:
            pages.append(current)
            current = []
    if current or not pages:
        pages.append(current)
    return pages


def _page_stream(page_lines: list[tuple[str, bool]], page_num: int, total_pages: int) -> bytes:
    cmds: list[str] = ["BT"]
    y = float(_MARGIN_TOP)
    for text, is_heading in page_lines:
        font = "/F2" if is_heading else "/F1"
        size = (
            _TITLE_FONT_SIZE
            if (is_heading and y == _MARGIN_TOP and page_num == 1)
            else (9.0 if is_heading else _FONT_SIZE)
        )
        cmds.append(f"{font} {size:.1f} Tf")
        cmds.append(f"1 0 0 1 {_MARGIN_LEFT} {y:.1f} Tm")
        cmds.append(f"({escape_pdf_literal(text)}) Tj")
        y -= _LINE_HEIGHT + (3.0 if is_heading else 0.0)
    footer = f"Page {page_num} of {total_pages} | ARSM defensive research report (no executables)"
    cmds.append(f"/F1 {_FONT_SIZE:.1f} Tf")
    cmds.append(f"1 0 0 1 {_MARGIN_LEFT} 24.0 Tm")
    cmds.append(f"({escape_pdf_literal(footer)}) Tj")
    cmds.append("ET")
    return ("\n".join(cmds) + "\n").encode("ascii")


def build_prediction_report_pdf(
    batches: Sequence[Mapping[str, Any]],
    *,
    release: str = DEFAULT_RELEASE,
    sprint: str = DEFAULT_SPRINT,
    dataset: str = "ember2018",
    provenance: str = DEFAULT_PROVENANCE,
    policy_sha256: str | None = None,
    generated_at: str | None = None,
) -> bytes:
    """Serialize prediction history batches into a valid ``%PDF-1.4`` document."""
    timestamp = generated_at or datetime.now(UTC).isoformat()
    lines = _collect_lines(
        batches,
        release=release,
        sprint=sprint,
        dataset=dataset,
        provenance=provenance,
        policy_sha256=policy_sha256,
        generated_at=timestamp,
    )
    pages = _paginate(lines)
    total_pages = len(pages)

    # Object allocation:
    # 1: Catalog, 2: Pages, 3: F1 Courier, 4: F2 Courier-Bold
    # For each page i: (5 + 2*i) = Page object, (6 + 2*i) = Content stream
    objects: list[bytes] = []
    page_obj_ids = [5 + 2 * i for i in range(total_pages)]
    kids_ref = " ".join(f"{pid} 0 R" for pid in page_obj_ids)

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids_ref}] /Count {total_pages} >>".encode("ascii"))
    objects.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>"
    )
    objects.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>"
    )

    for idx, page_lines in enumerate(pages):
        stream = _page_stream(page_lines, idx + 1, total_pages)
        page_id = 5 + 2 * idx
        content_id = page_id + 1
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_PAGE_WIDTH} {_PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
        content_obj = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream"
        )
        objects.append(page_dict)
        objects.append(content_obj)

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(buf.tell())
        buf.write(f"{obj_num} 0 obj\n".encode("ascii"))
        buf.write(body)
        buf.write(b"\nendobj\n")

    xref_offset = buf.tell()
    count = len(objects) + 1
    buf.write(f"xref\n0 {count}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))

    buf.write(
        (f"trailer\n<< /Size {count} /Root 1 0 R >>\n" f"startxref\n{xref_offset}\n%%EOF\n").encode(
            "ascii"
        )
    )
    return buf.getvalue()
