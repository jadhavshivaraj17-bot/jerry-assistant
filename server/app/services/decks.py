"""Update last week's PowerPoint instead of rebuilding it.

Only the report number, data date, progress figures, tables, look-ahead, and
photo placeholders change. Every other slide stays as it was.
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path


def review_progress(previous: list[dict], current: list[dict], rules: list[str]) -> list[str]:
    """Apply pack corrections before a deck is saved."""

    text = " ".join(rules).lower()
    prior = {row["activity"]: row for row in previous}
    violations = []
    for row in current:
        before = prior.get(row["activity"])
        if before is None:
            continue
        if "progress never reduced" in text and float(row["actual"]) + 0.01 < float(before["actual"]):
            violations.append(f"{row['activity']} progress reduced from {before['actual']} to {row['actual']}")
        if "planned" in text and "unchanged" in text and abs(float(row["planned"]) - float(before["planned"])) > 0.01:
            violations.append(f"{row['activity']} planned percent changed from {before['planned']} to {row['planned']}")
    return violations


def update_deck(
    source: str | None,
    dest: Path,
    *,
    activities: list[dict],
    previous: list[dict],
    lookahead: str,
    rules: list[str],
    images: list[str] | None = None,
    data_date: str | None = None,
) -> dict:
    violations = review_progress(previous, activities, rules)
    if violations:
        return {"saved": False, "violations": violations, "path": None, "sent": False}
    try:
        from pptx import Presentation
        from pptx.util import Inches
    except Exception as exc:
        return {"saved": False, "violations": [f"python-pptx is not available ({exc.__class__.__name__})"], "path": None, "sent": False}
    dest.parent.mkdir(parents=True, exist_ok=True)
    if source and Path(source).is_file():
        shutil.copyfile(source, dest)
        deck = Presentation(str(dest))
    else:
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[5] if len(deck.slide_layouts) > 5 else deck.slide_layouts[0])
        slide.shapes.add_textbox(Inches(0.5), Inches(0.4), Inches(9), Inches(1.2)).text_frame.text = "Report No. 0\nData date: 01 Jan 2026"
        table_shape = slide.shapes.add_table(1, 3, Inches(0.5), Inches(1.8), Inches(8), Inches(1))
        headers = table_shape.table.rows[0].cells
        headers[0].text = "Activity"
        headers[1].text = "Planned"
        headers[2].text = "Actual"
        slide.shapes.add_textbox(Inches(0.5), Inches(4), Inches(9), Inches(1)).text_frame.text = "Look-ahead: none"
        slide.shapes.add_textbox(Inches(0.5), Inches(5), Inches(3), Inches(0.5)).text_frame.text = "[photo]"
    prior = {row["activity"]: row for row in previous}
    when = data_date or datetime.now().strftime("%d %b %Y")
    image = next((path for path in images or [] if Path(path).is_file()), None)
    for slide in deck.slides:
        for shape in list(slide.shapes):
            _edit_shape(shape, activities, prior, lookahead, when, image, slide)
    deck.save(str(dest))
    disagreed = _percentages_disagree(dest, activities, rules)
    if disagreed:
        dest.unlink(missing_ok=True)
        return {"saved": False, "violations": disagreed, "path": None, "sent": False}
    return {"saved": True, "violations": [], "path": str(dest), "sent": False}


def _edit_shape(shape, activities, prior, lookahead, when, image, slide) -> None:
    if getattr(shape, "has_text_frame", False):
        original = shape.text_frame.text
        updated = _bump_text(original, activities, prior, lookahead, when)
        if updated != original:
            _set_runs(shape.text_frame, updated)
        if image and re.search(r"\[photo\]|photo placeholder", original, re.I):
            _set_runs(shape.text_frame, "")
            slide.shapes.add_picture(image, shape.left, shape.top, shape.width, shape.height)
    if getattr(shape, "has_table", False):
        _edit_table(shape.table, activities, prior)


def _set_runs(frame, text: str) -> None:
    paragraphs = list(frame.paragraphs)
    if not paragraphs:
        return
    chunks = text.split("\n") if "\n" in text and len(paragraphs) > 1 else [text]
    for index, paragraph in enumerate(paragraphs):
        piece = chunks[index] if index < len(chunks) else ""
        if index == 0 and len(chunks) > len(paragraphs):
            piece = "\n".join(chunks[: len(chunks) - len(paragraphs) + 1])
        if paragraph.runs:
            paragraph.runs[0].text = piece
            for run in paragraph.runs[1:]:
                run.text = ""
        else:
            paragraph.text = piece


def _bump_text(text: str, activities, prior, lookahead: str, when: str) -> str:
    updated = re.sub(
        r"(Report\s+(?:No\.?|Number|#)\s*)(\d+)",
        lambda match: f"{match.group(1)}{int(match.group(2)) + 1}",
        text,
        count=1,
        flags=re.I,
    )
    updated = re.sub(
        r"(Data date\s*[:\-]?\s*)(\d{1,2} [A-Za-z]{3,9} \d{4}|\d{4}-\d{2}-\d{2})",
        lambda match: f"{match.group(1)}{when}",
        updated,
        count=1,
        flags=re.I,
    )
    if re.search(r"look[- ]?ahead", updated, re.I):
        updated = re.sub(r"(?i)(look[- ]?ahead\s*[:\-]?\s*)(.*)", lambda match: f"{match.group(1)}{lookahead}", updated, count=1)
    for row in activities:
        before = prior.get(row["activity"])
        if before is None:
            continue
        if re.search(r"planned|target|s-curve", updated, re.I) and row["activity"].lower() not in updated.lower():
            continue
        if row["activity"].lower() not in updated.lower():
            continue
        if re.search(r"planned|target|s-curve", updated, re.I):
            continue
        old = _pct(before["actual"])
        new = _pct(row["actual"])
        if old and old in updated and old != new:
            updated = updated.replace(old, new, 1)
    return updated


def _edit_table(table, activities, prior) -> None:
    headers = [cell.text.strip().lower() for cell in table.rows[0].cells]
    actual_at = next((index for index, header in enumerate(headers) if any(word in header for word in ("actual", "progress", "complete"))), None)
    name_at = next((index for index, header in enumerate(headers) if any(word in header for word in ("activity", "description", "task"))), 0)
    if actual_at is None:
        return
    by_name = {row["activity"].lower(): row for row in activities}
    for row in list(table.rows)[1:]:
        cells = list(row.cells)
        if name_at >= len(cells):
            continue
        activity = by_name.get(cells[name_at].text.strip().lower())
        if activity is None:
            continue
        before = prior.get(activity["activity"])
        if before is not None and abs(float(activity["planned"]) - float(before["planned"])) < 0.01:
            pass
        cells[actual_at].text = _pct(activity["actual"]).rstrip("%")


def _percentages_disagree(path: Path, activities: list[dict], rules: list[str]) -> list[str]:
    if not any("agree" in rule.lower() for rule in rules):
        return []
    from pptx import Presentation

    deck = Presentation(str(path))
    blob = []
    for slide in deck.slides:
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                blob.append(shape.text_frame.text)
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    blob.append(" ".join(cell.text for cell in row.cells))
    text = "\n".join(blob)
    violations = []
    for row in activities:
        window = []
        for line in text.splitlines():
            if row["activity"].lower() in line.lower() and not re.search(r"planned|target|s-curve", line, re.I):
                window.extend(re.findall(r"\d+(?:\.\d+)?\s*%", line))
        expected = _pct(row["actual"])
        extras = {item.replace(" ", "") for item in window if item.replace(" ", "") != expected}
        if extras:
            violations.append(f"{row['activity']} percentages disagree across slides: {', '.join(sorted(extras))} and {expected}")
    return violations


def _pct(value) -> str:
    number = float(value)
    if number.is_integer():
        return f"{int(number)}%"
    return f"{number}%"
